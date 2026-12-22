"""Session-Stories stories-<sessionId>.json (P4), abgeleitet aus den Sessionsberichten.

Grundlage ist allein docs/methode.md, Abschnitt «Beide Räte zusammen», Unterabschnitte
«Entwürfe und Ratsbeschlüsse im Sessionsbericht» und «Session-Stories» (Regeln ab 0.15.0),
dazu die Blöcke `stories` und `scale` der Regeln, mit denen die Berichte dieser Legislatur
gerechnet sind («Regelversion der Dateien», leg_rules.py). Die Prüfung rechnet jede Datei aus den
Sessionsberichten `<rat>-<sessionId>.json` desselben Ordners ein zweites Mal aus: Kopf, Räte,
Stapel und jede Karte mit Kandidaten, Klassen, Punkten, Auswahl, Reihenfolge und Zahlen.
Verglichen wird Wert für Wert (Typen streng), dazu die Reihenfolge der Schlüssel und das
Format. Bedeutungstexte und Schlüssel mit Personenbezug sind an jeder Stelle ein Fehler.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

from .combined import Derived, Rep, _inputs, _Out, _short, diff, folder_rules
from .config import Rules, council_slugs, load_rules
from .export_schema import ExportSchema, json_type, normalize_key
from .findings import Findings
from .leg_rules import LegislatureRules, legislature_rules

RESULT_KEYS = ("yes", "no", "abstain", "absent", "president", "outcome", "qualifiedMajority")
COUNT_KEYS = ("yes", "no", "abstain", "absent")
DECIDED = ("accepted", "rejected")
AGAINST = {"accepted": "no", "rejected": "yes"}
OVERALL_TYPES = ("overall", "final")
SOURCE_KEYS = ("name", "downloadedAt", "rulesVersion")
# Nie in der Datei (methode.md «Abstimmungsobjekt»): Bedeutungstexte, dazu personKeys des Schemas
FORBIDDEN = ("meaningyes", "meaningno")
# Ja-Bedeutung: Text in der letzten Klammer am Ende von meaningYes (de, fr), ersatzweise bei
# Gesamt- und Schlussabstimmungen der Text davor (der ganze Text ohne Klammer)
LAST_BRACKET = re.compile(r"\(([^()]*)\)\s*$")
SPACES = re.compile(r"\s+")
MEANING_LANGS = ("de", "fr")
YES_LISTS = (
    "yes_means_adopt",
    "yes_means_reject",
    "yes_means_adopt_text",
    "yes_means_reject_text",
)


def round_half_up(num: int, den: int, digits: int) -> float:
    """num/den auf digits Stellen kaufmännisch (ROUND_HALF_UP aus dem exakten Bruch)."""
    m = 10**digits
    return ((2 * num * m + den) // (2 * den)) / m


def _day(v: dict) -> str:
    return str(v.get("start"))[:10]


def _key(v: dict) -> tuple:
    # Ordnung der Stories: start als Text, dann id als Zahl
    return (str(v.get("start")), int(v["id"]))


def _monday(d: str) -> date:
    x = date.fromisoformat(d)
    return x - timedelta(days=x.weekday())


def _week(d: str, start: str) -> int:
    return (_monday(d) - _monday(start)).days // 7 + 1


def _exact(value: object) -> Fraction:
    """Dezimalzahl aus der Regeldatei exakt als Bruch (0.2 = 1/5)."""
    return Fraction(str(value))


def _plain(value: object) -> object:
    """Ganze Zahlen als Zahl ohne Nachkomma."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


@dataclass
class StoryRules:
    quiet_below: int
    scale_digits: int
    max_decisions: int
    max_also: int
    max_session_decisions: int
    kind_weights: dict
    effort_weight: object
    effort_cap: int
    contested_weight: object
    classes: dict[str, str]  # decision.key -> Klasse
    motion_types: set[str]
    yes_adopt: set[str]
    yes_reject: set[str]
    yes_adopt_text: set[str]
    yes_reject_text: set[str]

    def head(self) -> dict:
        return {
            "quietBelow": self.quiet_below,
            "scaleDigits": self.scale_digits,
            "maxDecisions": self.max_decisions,
            "maxAlso": self.max_also,
            "maxSessionDecisions": self.max_session_decisions,
            "kindWeights": {k: _plain(v) for k, v in self.kind_weights.items()},
            "effortWeight": _plain(self.effort_weight),
            "effortCap": self.effort_cap,
            "contestedWeight": _plain(self.contested_weight),
        }


def _fold(text: object) -> str:
    """Vergleichsform: Leerraumfolgen als ein Leerzeichen, ohne Rand, Unicode casefold."""
    return SPACES.sub(" ", str(text)).strip().casefold()


def story_rules(rules: Rules) -> StoryRules:
    s = rules.raw.get("stories")
    if not isinstance(s, dict):
        raise StoriesInputError(f"{rules.source}: Block stories ohne Felder")
    lists = ("decision_classes", "motion_types", *YES_LISTS)
    if absent := [k for k in lists if k not in s]:
        # Unvollständiger Block (z. B. vor 0.15.0): nie einzelne Werte ergänzen
        raise StoriesInputError(f"{rules.source}: Block stories unvollständig, ohne {absent}")
    classes: dict[str, str] = {}
    for cls, keys in (s.get("decision_classes") or {}).items():
        for k in keys or []:
            if str(k) in classes:
                raise StoriesInputError(f"stories.decision_classes: Schlüssel {k} doppelt")
            classes[str(k)] = str(cls)
    return StoryRules(
        quiet_below=int(s["quiet_below"]),
        scale_digits=int(rules.raw["scale"]["digits"]),
        max_decisions=int(s["max_decisions"]),
        max_also=int(s["max_also"]),
        max_session_decisions=int(s["max_session_decisions"]),
        kind_weights=dict(s["kind_weights"]),
        effort_weight=s["effort_weight"],
        effort_cap=int(s["effort_cap"]),
        contested_weight=s["contested_weight"],
        classes=classes,
        motion_types={str(x) for x in s.get("motion_types") or []},
        yes_adopt={_fold(x) for x in s.get("yes_means_adopt") or []},
        yes_reject={_fold(x) for x in s.get("yes_means_reject") or []},
        yes_adopt_text={_fold(x) for x in s.get("yes_means_adopt_text") or []},
        yes_reject_text={_fold(x) for x in s.get("yes_means_reject_text") or []},
    )


def stories_rules(rules: Rules) -> dict:
    """`rules` im Kopf der Datei."""
    return story_rules(rules).head()


class Council:
    """Ein Sessionsbericht mit den Angaben, die die Stories brauchen."""

    def __init__(self, rep: Rep, rank: int) -> None:
        self.rep = rep
        self.doc = rep.doc
        self.council = rep.council
        self.upper = str(self.doc.get("council") or rep.council).upper()
        self.rank = rank
        self.sitting_days = list(self.doc.get("sittingDays") or [])
        groups = self.doc.get("groups") or []
        self.evaluated = [g.get("code") for g in groups]
        display = list(self.doc.get("displayOrder") or [])
        # Fraktionsfolge: displayOrder, Codes ausserhalb dahinter in der Folge von groups
        self.order = display + [c for c in self.evaluated if c not in display]
        self.fields = [f.get("id") for f in self.rep.fields()]
        # «Alle Abstimmungen» = mit Geschäft, gefiltert oder nicht; «gezählt» = filtered false
        self.all = sorted(
            (v for v in self.doc.get("votes") or [] if v.get("businessId") is not None), key=_key
        )
        self.counted = [v for v in self.all if v.get("filtered") is False]
        self.days_of: dict[int, set[str]] = {}
        for v in self.all:
            self.days_of.setdefault(int(v["businessId"]), set()).add(_day(v))

    def sort_codes(self, codes: list[str]) -> list[str]:
        pos = {c: i for i, c in enumerate(self.order)}
        return sorted(codes, key=lambda c: pos.get(c, len(pos)))

    def votes(self, d: str, scope: str) -> list[dict]:
        """Gezählte Abstimmungen am Tag d bzw. bis d."""
        if scope == "day":
            return [v for v in self.counted if _day(v) == d]
        return [v for v in self.counted if _day(v) <= d]

    def day_votes(self, d: str) -> list[dict]:
        """Alle Abstimmungen am Tag d."""
        return [v for v in self.all if _day(v) == d]

    def sits(self, d: str, scope: str) -> bool:
        if scope == "day":
            return d in self.sitting_days
        return any(x <= d for x in self.sitting_days)

    def regular(self, d: str, quiet_below: int) -> bool:
        return self.sits(d, "day") and len(self.votes(d, "day")) >= quiet_below

    def entry(self, bid: object) -> dict:
        return self.rep.entry(int(bid)) or {}

    def drafts(self, bid: object) -> list[dict]:
        drafts = self.entry(bid).get("drafts")
        return list(drafts) if isinstance(drafts, list) else []

    def is_motion(self, bid: object, motion_types: set[str]) -> bool:
        t = self.entry(bid).get("type")
        return isinstance(t, dict) and t.get("code") in motion_types

    def debate_day(self, bid: object, d: str) -> int:
        return sum(1 for x in self.days_of.get(int(bid), ()) if x <= d)

    def vote_object(self, v: dict) -> dict:
        entry = self.entry(v["businessId"])
        result = v.get("result") or {}
        evaluated = set(self.evaluated)
        groups = {g.get("group"): g for g in v.get("groups") or [] if g.get("group") in evaluated}
        rows = [
            {
                "group": code,
                **{k: groups[code].get(k) or 0 for k in COUNT_KEYS},
                "position": groups[code].get("position"),
            }
            for code in self.sort_codes(list(groups))
        ]
        draft = v.get("draft")
        against = AGAINST.get(result.get("outcome"))
        return {
            "id": v.get("id"),
            "start": v.get("start"),
            "businessId": v.get("businessId"),
            "number": entry.get("number"),
            "title": entry.get("title"),
            "voteType": v.get("voteType"),
            "subject": v.get("subject"),
            "draft": None
            if not isinstance(draft, dict)
            else {"number": draft.get("number"), "title": draft.get("title")},
            "result": {k: result.get(k) for k in RESULT_KEYS},
            "groups": rows,
            "seatsWithoutGroup": sum(result.get(k) or 0 for k in COUNT_KEYS)
            - sum(r[k] for r in rows for k in COUNT_KEYS),
            "groupSumsMatch": sum(r["yes"] for r in rows) == result.get("yes")
            and sum(r["no"] for r in rows) == result.get("no"),
            "against": [r["group"] for r in rows if against and r["position"] == against],
        }


# Kandidaten --------------------------------------------------------------------------------


def draft_of_vote(v: dict, drafts: list[dict]) -> int | None:
    """Stelle i des Entwurfs einer Abstimmung (methode.md «Entwurf einer Abstimmung»)."""
    draft = v.get("draft")
    number = draft.get("number") if isinstance(draft, dict) else None
    if number is not None:
        return next((i for i, x in enumerate(drafts) if str(x.get("number")) == str(number)), None)
    return 0 if len(drafts) == 1 else None


def _meaning_of(text: str, whole: bool, sr: StoryRules) -> str | None:
    """Ja-Bedeutung eines Texts: Schritt 1 (Klammer), mit whole auch Schritt 2 (Kopf)."""
    m = LAST_BRACKET.search(text)
    if m:
        k = _fold(m.group(1))
        if k in sr.yes_adopt:
            return "adopt"
        if k in sr.yes_reject:
            return "reject"
    if not whole:
        return None
    head = _fold(text[: m.start()] if m else text)
    if head in sr.yes_adopt_text:
        return "adopt"
    if head in sr.yes_reject_text:
        return "reject"
    return None


def yes_meaning(v: dict | None, sr: StoryRules) -> str | None:
    """«adopt» oder «reject», wenn de und fr zusammen genau eine Bedeutung ergeben."""
    if v is None:
        return None
    meaning = v.get("meaningYes")
    whole = v.get("voteType") in OVERALL_TYPES
    found: set[str] = set()
    for lang in MEANING_LANGS:
        text = meaning.get(lang) if isinstance(meaning, dict) else None
        # fehlende Sprache = leerer Text
        hit = _meaning_of(text if isinstance(text, str) else "", whole, sr)
        if hit is not None:
            found.add(hit)
    return next(iter(found)) if len(found) == 1 else None


@dataclass
class Candidate:
    c: Council
    day: str
    bid: int
    i: int
    draft: dict
    effort: int
    vote: dict | None
    obj: dict | None
    basis: str
    cls: str
    yes_means: str | None
    next_step: str | None
    motion: bool
    points: Fraction

    @property
    def number(self) -> object:
        return self.c.entry(self.bid).get("number")

    def rank_key(self) -> tuple:
        return (-self.points, self.c.rank, str(self.number), self.i)

    def draft_out(self) -> dict:
        return {"number": self.draft.get("number"), "title": self.draft.get("title")}

    def base(self) -> dict:
        entry = self.c.entry(self.bid)
        return {
            "council": self.c.council,
            "businessId": self.bid,
            "number": entry.get("number"),
            "title": entry.get("title"),
            "draft": self.draft_out(),
            "businessType": entry.get("type"),
        }


def _official_class(draft: dict, council: str, d: str, sr: StoryRules) -> str | None:
    hits = [
        sr.classes[str(x.get("key"))]
        for x in draft.get("decisions") or []
        if x.get("council") == council and x.get("date") == d and str(x.get("key")) in sr.classes
    ]
    return hits[-1] if hits else None


def _next_step(cls: str, draft: dict, council: str, d: str, sr: StoryRules) -> str | None:
    if cls == "agreed":
        return "agreed"
    if cls == "difference":
        return "backToOther"
    if cls == "adopted":
        other = any(
            x.get("council") != council
            and str(x.get("key")) in sr.classes
            and str(x.get("date")) <= d
            for x in draft.get("decisions") or []
        )
        return None if other else "otherCouncil"
    return None


def day_candidates(c: Council, d: str, sr: StoryRules) -> list[Candidate]:
    """Kandidaten eines Tages (Rat r, Tag d) nach methode.md, ungeordnet."""
    by_business: dict[int, list[dict]] = {}
    for v in c.day_votes(d):
        by_business.setdefault(int(v["businessId"]), []).append(v)
    out = []
    for bid, votes in by_business.items():
        drafts = c.drafts(bid)
        motion = c.is_motion(bid, sr.motion_types)
        has_overall = any(v.get("voteType") in OVERALL_TYPES for v in votes)
        for i, draft in enumerate(drafts):
            own = [v for v in votes if draft_of_vote(v, drafts) == i]
            vote = next((v for v in reversed(own) if v.get("voteType") == "final"), None)
            if vote is None:
                vote = next((v for v in reversed(own) if v.get("voteType") == "overall"), None)
            if vote is None and motion:
                vote = votes[-1]
            meaning = yes_meaning(vote, sr)
            cls = _official_class(draft, c.upper, d, sr)
            basis = "official"
            if cls is None:
                basis = "vote"
                outcome = (vote.get("result") or {}).get("outcome") if vote else None
                by_vote = vote is not None and (
                    vote.get("voteType") in OVERALL_TYPES
                    or (motion and not has_overall and len(drafts) == 1)
                )
                if by_vote and meaning is not None and outcome in DECIDED:
                    adopt = (meaning == "adopt") == (outcome == "accepted")
                    cls = "adopted" if adopt else "rejected"
                if cls is None:
                    continue
            next_step = _next_step(cls, draft, c.upper, d, sr) if basis == "official" else None
            obj = c.vote_object(vote) if vote is not None else None
            contested = obj is not None and bool(obj["against"])
            vt = vote.get("voteType") if vote is not None else None
            if vt == "final":
                kind = "final"
            elif vt == "overall" and not motion:
                kind = "overall"
            elif motion:
                kind = "motion"
            else:
                kind = "other"
            points = (
                _exact(sr.kind_weights[kind])
                + _exact(sr.effort_weight) * min(len(votes), sr.effort_cap)
                + (_exact(sr.contested_weight) if contested else 0)
            )
            out.append(
                Candidate(
                    c,
                    d,
                    bid,
                    i,
                    draft,
                    len(votes),
                    vote,
                    obj,
                    basis,
                    cls,
                    meaning,
                    next_step,
                    motion,
                    points,
                )  # fmt: skip
            )
    return out


def main_decisions(ranked: list[Candidate], max_n: int) -> list[Candidate]:
    """Hauptentscheide in Wahlfolge: wählbar, dann abwechselnd der Rat, wo möglich."""
    seen: set[tuple] = set()
    eligible = []
    for x in ranked:
        k = (x.c.council, x.bid)
        if k in seen:
            continue
        seen.add(k)
        if not x.motion:
            eligible.append(x)
    chosen: list[Candidate] = []
    while len(chosen) < max_n:
        rest = [x for x in eligible if not any(x is y for y in chosen)]
        if not rest:
            break
        if chosen:
            other = [x for x in rest if x.c.council != chosen[-1].c.council]
            chosen.append((other or rest)[0])
        else:
            chosen.append(rest[0])
    return chosen


# Karten ------------------------------------------------------------------------------------


def _overview(cs: list[Council], days: list[str], start: str, end: str, d: str, scope: str):
    return {
        "type": "overview",
        "scope": scope,
        "sittingDay": days.index(d) + 1,
        "week": _week(d, start),
        "weeks": _week(end, start),
        "councils": {c.council: {"sitting": c.sits(d, scope)} for c in cs},
    }


def _decision_card(x: Candidate) -> dict:
    return {
        "type": "decision",
        "scope": "day",
        **x.base(),
        "basis": x.basis,
        "class": x.cls,
        "yesMeans": x.yes_means,
        "nextStep": x.next_step,
        "effort": x.effort,
        "debateDay": x.c.debate_day(x.bid, x.day),
        "topicFields": x.c.entry(x.bid).get("topicFields"),
        "vote": x.obj,
    }


def _closest(c: Council, d: str, bid: int) -> dict | None:
    cands = []
    for v in c.votes(d, "day"):
        if int(v["businessId"]) != bid:
            continue
        r = v.get("result") or {}
        yes, no = r.get("yes") or 0, r.get("no") or 0
        if r.get("outcome") not in DECIDED or yes + no <= 0:
            continue
        cands.append((Fraction(abs(yes - no), yes + no), str(v.get("start")), int(v["id"]), v))
    if not cands:
        return None
    return c.vote_object(min(cands, key=lambda x: x[:3])[3])


def _whole_day(cs: list[Council], d: str, chosen: list[Candidate], sr: StoryRules):
    with_main = {x.c.council for x in chosen}
    councils = {}
    for c in cs:
        if c.council in with_main or not c.regular(d, sr.quiet_below):
            continue
        tally: dict[int, int] = {}
        first: dict[int, tuple] = {}
        for v in c.day_votes(d):
            bid = int(v["businessId"])
            tally[bid] = tally.get(bid, 0) + 1
            first.setdefault(bid, _key(v))
        bid = min(tally, key=lambda b: (-tally[b], first[b]))
        entry = c.entry(bid)
        councils[c.council] = {
            "businessId": bid,
            "number": entry.get("number"),
            "title": entry.get("title"),
            "votes": tally[bid],
            "debateDay": c.debate_day(bid, d),
            "debateDays": len(c.days_of.get(bid, ())),
            "closest": _closest(c, d, bid),
        }
    return {"type": "wholeDay", "scope": "day", "councils": councils} if councils else None


def _also(rest: list[Candidate], sr: StoryRules) -> dict | None:
    if not rest:
        return None
    first = rest[: sr.max_also]
    picked = sorted(range(len(first)), key=lambda k: (first[k].c.rank, k))
    items = []
    for k in picked:
        x = first[k]
        obj = x.obj
        items.append(
            {
                **x.base(),
                "basis": x.basis,
                "class": x.cls,
                "yesMeans": x.yes_means,
                "vote": None
                if obj is None
                else {
                    "yes": obj["result"]["yes"],
                    "no": obj["result"]["no"],
                    "outcome": obj["result"]["outcome"],
                    "against": obj["against"],
                },
            }
        )
    return {"type": "alsoDecided", "scope": "day", "items": items}


def _pattern_council(c: Council, votes: list[dict], digits: int) -> dict:
    counted = len(votes)
    min_votes = c.doc.get("minVotes")
    below = counted < min_votes
    patterns = c.doc.get("patterns") or {}
    items = list(patterns.get("items") or [])
    tally: dict[object, int] = {}
    others: dict[frozenset, int] = {}
    evaluated = set(c.evaluated)
    for v in votes:
        p = v.get("pattern")
        tally[p] = tally.get(p, 0) + 1
        if p is None:
            key = frozenset(
                g.get("group")
                for g in v.get("groups") or []
                if g.get("group") in evaluated and g.get("inMajority") is True
            )
            others[key] = others.get(key, 0) + 1
    top = None
    if items:
        counts = [(tally.get(i.get("index"), 0), i) for i in items]
        best_n = max(n for n, _ in counts)
        if best_n > 0:
            n, item = min((x for x in counts if x[0] == best_n), key=lambda x: x[1].get("index"))
            scale = item.get("scale")
            scale_out = None
            if not below and isinstance(scale, dict):
                value = round_half_up(n, counted, digits)
                position = None
                if scale.get("position") is not None:
                    position = (
                        "above"
                        if value > scale.get("max")
                        else "below"
                        if value < scale.get("min")
                        else "within"
                    )
                scale_out = {
                    "value": value,
                    "min": scale.get("min"),
                    "max": scale.get("max"),
                    "median": scale.get("median"),
                    "sessions": len(scale.get("sessions") or []),
                    "basis": scale.get("basis"),
                    "position": position,
                }
            top = {
                "index": item.get("index"),
                "majority": item.get("majority"),
                "others": item.get("others"),
                "count": n,
                "share": None if below else round_half_up(n, counted, 4),
                "tie": sum(1 for m, _ in counts if m == n) > 1,
                "scale": scale_out,
            }
    return {
        "counted": counted,
        "minVotes": min_votes,
        "belowMinimum": below,
        "top": top,
        "other": {"count": tally.get(None, 0), "maxCount": max(others.values(), default=0)},
    }


def _pattern(cs: list[Council], d: str, digits: int) -> dict | None:
    councils = {
        c.council: _pattern_council(c, c.votes(d, "sofar"), digits)
        for c in cs
        if c.votes(d, "sofar")
    }
    return {"type": "pattern", "scope": "sofar", "councils": councils} if councils else None


def _status(x: Candidate, last: str, sr: StoryRules) -> dict | None:
    hits = [
        y
        for y in x.draft.get("decisions") or []
        if str(y.get("key")) in sr.classes and str(y.get("date")) <= last
    ]
    if not hits:
        return None
    y = hits[-1]
    council = y.get("council")
    return {
        "class": sr.classes[str(y.get("key"))],
        "council": str(council).lower() if council is not None else None,
        "date": y.get("date"),
    }


def _session_decisions(mains: list[Candidate], last: str, sr: StoryRules) -> dict | None:
    pool = [x for x in mains if x.day <= last]
    if not pool:
        return None
    best: dict[tuple, Candidate] = {}
    for x in pool:
        k = (x.bid, x.i)
        y = best.get(k)
        # meiste Punkte, dann späterer Tag, dann NR vor SR
        if y is None or (x.points, x.day, -x.c.rank) > (y.points, y.day, -y.c.rank):
            best[k] = x
    order = sorted(
        best.values(), key=lambda x: (-x.points, _neg_day(x.day), x.c.rank, str(x.number), x.i)
    )
    items = []
    for x in order[: sr.max_session_decisions]:
        base = x.base()
        items.append(
            {
                "council": base["council"],
                "date": x.day,
                **{k: v for k, v in base.items() if k != "council"},
                "basis": x.basis,
                "class": x.cls,
                "status": _status(x, last, sr),
            }
        )
    return {"type": "sessionDecisions", "scope": "sofar", "items": items}


def _neg_day(d: str) -> int:
    return -date.fromisoformat(d).toordinal()


# Erwartete Datei ---------------------------------------------------------------------------


class StoriesInputError(ValueError):
    """combine schreibt keine Datei (Abbruch nach methode.md)."""


def has_stories(reps: list[Rep]) -> bool:
    """Datei nur, wenn jeder Bericht sittingDays (Liste) und councilSeats.total hat."""
    return all(
        isinstance(r.doc.get("sittingDays"), list)
        and isinstance(r.doc.get("councilSeats"), dict)
        and "total" in r.doc["councilSeats"]
        for r in reps
    )


def _inputs_ok(cs: list[Council]) -> None:
    for c in cs:
        days = set(c.sitting_days)
        for v in c.doc.get("votes") or []:
            bid = v.get("businessId")
            if bid is None:
                continue
            if _day(v) not in days:
                raise StoriesInputError(
                    f"{c.rep.id}: Abstimmung {v.get('id')} am {_day(v)} nicht in sittingDays"
                )
            entry = c.rep.entry(int(bid))
            if entry is None or entry.get("number") is None:
                raise StoriesInputError(f"{c.rep.id}: Geschäft {bid} ohne Eintrag mit Nummer")
            unknown = set(entry.get("topicFields") or []) - set(c.fields)
            if unknown:
                raise StoriesInputError(
                    f"{c.rep.id}: Geschäft {bid} mit unbekanntem Themenfeld {sorted(unknown)}"
                )


def expected_stories(sid: int, reps: list[Rep], rules: Rules, councils: list[str]) -> dict:
    """stories-<sid>.json nach methode.md. StoriesInputError, wenn combine abbricht."""
    ranks = {c: i for i, c in enumerate(councils)}
    cs = [Council(r, ranks[r.council]) for r in sorted(reps, key=lambda r: ranks[r.council])]
    _inputs_ok(cs)
    sr = story_rules(rules)
    docs = [c.doc for c in cs]
    base = docs[0]
    start = min(str(d.get("start")) for d in docs)
    end = max(str(d.get("end")) for d in docs)
    days = sorted({x for c in cs for x in c.sitting_days})
    with_fields = next((c for c in cs if c.rep.fields()), None)
    topic_fields = (
        [{"id": f.get("id"), "label": f.get("label")} for f in with_fields.rep.fields()]
        if with_fields
        else []
    )
    head = {
        "id": f"stories-{sid}",
        "kind": "stories",
        "sessionId": sid,
        "title": base.get("title"),
        "legislature": base.get("legislature"),
        "sessionType": base.get("sessionType"),
        "start": start,
        "end": end,
        "status": "final" if all(d.get("status") == "final" for d in docs) else "provisional",
        "reports": {c.council: c.rep.id for c in cs},
        "source": {
            c.council: {k: (c.doc.get("source") or {}).get(k) for k in SOURCE_KEYS} for c in cs
        },
        "rulesVersion": rules.version,
        "rules": sr.head(),
        "topicFieldsVersion": (base.get("topicFields") or {}).get("version"),
        "topicFields": topic_fields,
        "sittingDays": days,
    }
    councils_out = {}
    for c in cs:
        by_code = {g.get("code"): g for g in c.doc.get("groups") or []}
        seat_groups = [
            {"code": code, "abbr": by_code[code].get("abbr"), "seats": by_code[code].get("seats")}
            for code in c.sort_codes(list(by_code))
        ]
        total = c.doc["councilSeats"]["total"]
        councils_out[c.council] = {
            "report": c.rep.id,
            "status": c.doc.get("status"),
            "sittingDays": c.doc.get("sittingDays"),
            "displayOrder": c.doc.get("displayOrder"),
            "minVotes": c.doc.get("minVotes"),
            "seats": {
                "total": total,
                "groups": seat_groups,
                "other": total - sum(g["seats"] or 0 for g in seat_groups),
            },
        }
    stacks = []
    mains: list[Candidate] = []
    for d in reversed(days):
        cards, chosen = _day_cards(cs, days, start, end, d, sr)
        mains += chosen
        stacks.append({"id": d, "kind": "day", "date": d, "cards": cards})
    if days:
        last = days[-1]
        sofar = [
            _overview(cs, days, start, end, last, "sofar"),
            _session_decisions(mains, last, sr),
            _pattern(cs, last, sr.scale_digits),
        ]
        stacks.append(
            {"id": "sofar", "kind": "sofar", "date": last, "cards": [x for x in sofar if x]}
        )
    return {**head, "councils": councils_out, "stacks": stacks}


def ranking(cs: list[Council], d: str, sr: StoryRules) -> list[Candidate]:
    """Rangfolge der Kandidaten eines Tages über beide Räte."""
    cands = [x for c in cs for x in day_candidates(c, d, sr)]
    return sorted(cands, key=Candidate.rank_key)


def _day_cards(cs, days, start, end, d, sr: StoryRules) -> tuple[list[dict], list[Candidate]]:
    ranked = ranking(cs, d, sr)
    chosen = main_decisions(ranked, sr.max_decisions)
    rest = [x for x in ranked if not any(x is y for y in chosen)]
    overview = _overview(cs, days, start, end, d, "day")
    overview["headlines"] = [
        {
            "council": x.c.council,
            "businessId": x.bid,
            "draft": x.draft.get("number"),
            "class": x.cls,
        }  # fmt: skip
        for x in chosen
    ]
    cards = [
        overview,
        *(_decision_card(x) for x in chosen),
        _whole_day(cs, d, chosen, sr),
        _also(rest, sr),
        _pattern(cs, d, sr.scale_digits),
    ]
    return [x for x in cards if x is not None], chosen


def expected_stories_files(folder: Path, by_path: dict[Path, dict], rules: Rules | None = None):
    """Alle stories-<id>.json eines Ordners (Name -> Inhalt), für Tests."""
    leg_rules = folder_rules(folder, by_path, rules)
    reps = _inputs(folder, by_path, _Out(Findings(), str(folder)))
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    councils = council_slugs()
    return {
        f"stories-{sid}.json": expected_stories(
            sid, group, leg_rules.stories(group[0].doc.get("legislature")), councils
        )
        for sid, group in sorted(by_session.items())
        if has_stories(group)
    }


def dump(doc: object) -> str:
    """Format wie session-<id>.json: Einrückung ein Leerzeichen, Umlaute unverändert."""
    return json.dumps(doc, ensure_ascii=False, indent=1)


# Vergleich ---------------------------------------------------------------------------------


def _order(exp: object, act: object, path: str, out: list) -> None:
    """Reihenfolge der Schlüssel in jedem Objekt wie in der Methode (nur gemeinsame)."""
    if isinstance(exp, dict) and isinstance(act, dict):
        e = [k for k in exp if k in act]
        a = [k for k in act if k in exp]
        if e != a:
            out.append((path or "(Datei)", "Reihenfolge der Schlüssel", _short(e), _short(a)))
        for k in e:
            _order(exp[k], act[k], f"{path}.{k}" if path else k, out)
    elif isinstance(exp, list) and isinstance(act, list) and len(exp) == len(act):
        for i, (x, y) in enumerate(zip(exp, act, strict=True)):
            _order(x, y, f"{path}[{i}]", out)


def _forbidden(value: object, path: str, schema: ExportSchema, out: _Out) -> None:
    if isinstance(value, dict):
        for k, item in value.items():
            p = f"{path}.{k}" if path else str(k)
            if normalize_key(k) in FORBIDDEN or schema.is_person_key(k):
                out.error("stories_forbidden", p,
                          "Bedeutungstext, Einzelstimme oder Personenbezug in den Stories",
                          expected="kein solches Feld", actual=k)  # fmt: skip
            _forbidden(item, p, schema, out)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _forbidden(item, f"{path}[{i}]", schema, out)


def _card_key(card: object) -> tuple:
    """Typ, Ausschnitt, Rat; bei decision dazu Geschäft und Entwurf (mehrere pro Stapel)."""
    if not isinstance(card, dict):
        return ("?", json_type(card), None, None, None)
    draft = card.get("draft")
    return (
        card.get("type"),
        card.get("scope"),
        card.get("council"),
        card.get("businessId"),
        draft.get("number") if isinstance(draft, dict) else None,
    )


def _card_label(key: tuple) -> str:
    t, s, *rest = key
    return "/".join([f"{t}/{s}", *(str(x) for x in rest if x is not None)])


def _null(items: list) -> list:
    """null als Text, damit jede Meldung «(erwartet X, im Export Y)» nennt."""
    return [(p, m, "null" if e is None else e, "null" if a is None else a) for p, m, e, a in items]


def _compare_stack(exp: dict, act: object, path: str, out: _Out, councils: set) -> None:
    if not isinstance(act, dict):
        out.error("stories_stacks", path, "Stapel ist kein Objekt", "object", json_type(act))
        return
    items: list = []
    diff({k: v for k, v in exp.items() if k != "cards"},
         {k: v for k, v in act.items() if k != "cards"}, path, items, councils)  # fmt: skip
    out.diffs("stories_mismatch", _null(items))
    cards = act.get("cards")
    if not isinstance(cards, list):
        out.error("stories_cards", f"{path}.cards", "Keine Liste", "array", json_type(cards))
        return
    exp_keys = [_card_key(c) for c in exp["cards"]]
    act_keys = [_card_key(c) for c in cards]
    if exp_keys != act_keys:
        out.error("stories_cards", f"{path}.cards",
                  "Auswahl oder Reihenfolge der Karten weicht ab",
                  expected=[_card_label(k) for k in exp_keys],
                  actual=[_card_label(k) for k in act_keys])  # fmt: skip
    found: dict[tuple, dict] = {}
    for k, c in zip(act_keys, cards, strict=True):
        found.setdefault(k, c)
    items, order = [], []
    for k, card in zip(exp_keys, exp["cards"], strict=True):
        if k in found:
            p = f"{path}.cards[{_card_label(k)}]"
            diff(card, found[k], p, items, councils)
            _order(card, found[k], p, order)
    out.diffs("stories_mismatch", _null(items))
    out.diffs("stories_order", order)


def _compare(exp: dict, act: dict, out: _Out, councils: set) -> None:
    items: list = []
    diff({k: v for k, v in exp.items() if k != "stacks"},
         {k: v for k, v in act.items() if k != "stacks"}, "", items, councils)  # fmt: skip
    out.diffs("stories_mismatch", _null(items))
    order: list = []
    _order({k: v for k, v in exp.items() if k != "stacks"} | {"stacks": None},
           {k: (None if k == "stacks" else v) for k, v in act.items()}, "", order)  # fmt: skip
    out.diffs("stories_order", order)
    stacks = act.get("stacks")
    if not isinstance(stacks, list):
        out.error("stories_stacks", "stacks", "Keine Liste", "array", json_type(stacks))
        return
    exp_ids = [s["id"] for s in exp["stacks"]]
    act_ids = [s.get("id") if isinstance(s, dict) else None for s in stacks]
    if exp_ids != act_ids:
        out.error("stories_stacks", "stacks",
                  "Stapel (ein Tag pro Sitzungstag, neuster zuerst, dann «bisher») weichen ab",
                  expected=_short(exp_ids), actual=_short(act_ids))  # fmt: skip
    found = {s.get("id"): s for s in stacks if isinstance(s, dict)}
    for s in exp["stacks"]:
        if s["id"] in found:
            _compare_stack(s, found[s["id"]], f"stacks[{s['id']}]", out, councils)


def check_stories(
    derived: Derived,
    reps: list[Rep],
    findings: Findings,
    leg_rules: LegislatureRules | None = None,
) -> list[str]:
    """Session-Stories eines Ordners prüfen. Gibt die geprüften Dateien zurück.

    leg_rules: Regeln pro Legislatur des Ordners (combined.folder_rules, mit den
    Legislaturberichten); ohne Angabe nur aus den Sessionsberichten."""
    if derived.empty:
        return []
    leg_rules = leg_rules or legislature_rules({r.path.name: r.doc for r in reps}, load_rules())
    councils = council_slugs()
    schema = ExportSchema()
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    expected = {sid: g for sid, g in by_session.items() if has_stories(g)}
    folder = derived.folder
    for sid in sorted(set(expected) - set(derived.stories)):
        if derived.unreadable_file(f"stories-{sid}.json"):
            continue
        findings.error("P4", "combined_missing", f"{folder}/stories-{sid}.json",
                       "Session mit Berichten (mit sittingDays und councilSeats) ohne Stories",
                       expected=sorted(r.id for r in expected[sid]), actual="fehlt")  # fmt: skip
    for sid in sorted(set(derived.stories) - set(expected)):
        path = derived.stories[sid][0]
        why = "kein Bericht" if sid not in by_session else "Bericht ohne sittingDays/councilSeats"
        findings.error("P4", "combined_orphan", str(path),
                       "Stories ohne passende Sessionsberichte im Ordner",
                       expected=why, actual=path.name)  # fmt: skip
    checked = []
    for sid in sorted(set(expected) & set(derived.stories)):
        path, doc, text = derived.stories[sid]
        out = _Out(findings, path.name)
        checked.append(path.name)
        _forbidden(doc, "", schema, out)
        if not isinstance(doc, dict):
            out.error("stories_mismatch", "", "Datei ist kein Objekt", "object", json_type(doc))
            out.close()
            continue
        try:
            rules = leg_rules.stories(expected[sid][0].doc.get("legislature"))
            exp = expected_stories(sid, expected[sid], rules, councils)
        except StoriesInputError as exc:
            out.error("stories_input", "", "combine bricht ab, es dürfte keine Datei geben",
                      expected="keine Datei", actual=str(exc))  # fmt: skip
            out.close()
            continue
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            out.error("stories_input", "", "Regeln oder Berichte nicht lesbar für die Stories",
                      expected="vollständige Regeln, lesbare Berichte",
                      actual=f"{type(exc).__name__}: {exc}")  # fmt: skip
            out.close()
            continue
        _compare(exp, doc, out, set(councils))
        want = dump(doc)
        if text != want:
            pairs = enumerate(zip(text, want, strict=False))
            i = next((i for i, (a, b) in pairs if a != b), min(len(text), len(want)))
            out.error("stories_format", f"Zeichen {i}",
                      "Format weicht ab (Einrückung ein Leerzeichen, Umlaute unverändert, "
                      "ohne Zeilenumbruch am Ende)",
                      expected=want[max(0, i - 20) : i + 20],
                      actual=text[max(0, i - 20) : i + 20])  # fmt: skip
        out.close()
    return checked
