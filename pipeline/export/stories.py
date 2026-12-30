"""Session-Stories: Kartenstapel pro Sitzungstag, Woche und Session aus den Sessionsberichten
beider Räte.

Regeln: docs/methode.md, Abschnitt «Session-Stories». Teil von `monitor combine`: Die Datei
`stories-<sessionId>.json` liest nur die Sessionsberichte `<rat>-<sessionId>.json` und die
Regeln der Berichte (`source.rules`: `stories`, `scale.digits`). Seit Regeln 0.15.0 zeigen
die Karten amtliche Entscheide pro Entwurf (businesses[<id>].drafts im Bericht), ersatzweise das
Ergebnis der massgeblichen Abstimmung samt ihrer Ja-Bedeutung. Pro Karte nur Daten und ein
Kartentyp; die Sätze baut die Website aus festen Vorlagen. Bedeutungstexte (meaningYes) dienen nur
der Ja-Bedeutung (Feld yesMeans) und erscheinen nie im Export; keine Angaben zu einzelnen
Ratsmitgliedern, keine Stimmen von Sitzen ohne ausgewertete Fraktion. Gleiche Eingabe gibt
Byte für Byte dieselbe Ausgabe.

Zwei Formate, je nach den Regeln der Berichte: Steht `stories.max_week_decisions` im Block (ab
Regeln 0.20.0), entstehen Tages-, Wochen- und Sessionsstapel; sonst das Format bis 0.19.0 mit
`max_also` und der Karte `sessionDecisions` (methode.md, «Format bis Regeln 0.19.0»). Nur im
Format ab 0.20.0: Ein Kandidat nach Abstimmung, dessen massgebliche Abstimmung einem anderen
Entwurf gilt, entfällt, wenn dieser Entwurf selbst Kandidat ist; der Tagesstapel hat die Karte
`finals`; Beschlüsse zu einer Volksinitiative tragen `initiativeDecree`.
"""

import re
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction

from .combine import (
    CombineError,
    ReportRules,
    _business_entry,
    _council_order,
    _field_list,
    _same,
    _source,
    _topic_version,
    load_block,
    report_rules,
)
from .patterns import _round

STORIES_PREFIX = "stories-"
SCOPE_DAY = "day"
SCOPE_WEEK = "week"
SCOPE_SOFAR = "sofar"
WEEK_PREFIX = "week-"
# Ergebnis eines Schlussentscheids über beide Räte (Karte finals)
FINAL_RESULTS = ("adopted", "rejected", "pending")
# Abstimmungstypen, die einen Entwurf als Ganzes entscheiden
OVERALL_TYPES = ("overall", "final")
# Ja-Bedeutung der massgeblichen Abstimmung: Text der letzten Klammer am Ende von meaningYes
PAREN_END = re.compile(r"\(([^()]*)\)\s*$")
SPACES = re.compile(r"\s+")
MEANING_LANGS = ("de", "fr")
# Sprachen der Titel eines Entwurfs (Beschluss zu einer Volksinitiative)
TITLE_LANGS = ("de", "fr", "it")
# Anteile im Export wie überall: 4 Stellen
SHARE_DIGITS = 4
RESULT_KEYS = ("yes", "no", "abstain", "absent", "president", "outcome", "qualifiedMajority")
GROUP_VOTE_KEYS = ("yes", "no", "abstain", "absent")
AGAINST = {"accepted": "no", "rejected": "yes"}


def _vid(v: dict) -> int:
    vid = str(v["id"])
    return int(vid) if vid.isdigit() else 0


def _day(v: dict) -> str:
    """Tag einer Abstimmung: die ersten 10 Zeichen von `start` (Zürcher Zeit ohne Zone)."""
    return str(v["start"])[:10]


def _monday(d: str) -> date:
    x = date.fromisoformat(d)
    return x - timedelta(days=x.weekday())


def _week(day: str, start: str) -> int:
    return (_monday(day) - _monday(start)).days // 7 + 1


def _order_codes(codes, display_order: list[str], report_codes: list[str]) -> list[str]:
    """Codes in der festen Fraktionsfolge, Codes ausserhalb dahinter in der Folge des Berichts."""

    def rank(code: str) -> tuple[int, int]:
        if code in display_order:
            return (display_order.index(code), 0)
        return (len(display_order), report_codes.index(code) if code in report_codes else 0)

    return sorted(set(codes), key=rank)


class _Council:
    """Ein Sessionsbericht mit den gezählten Abstimmungen pro Tag."""

    def __init__(self, code: str, report: dict):
        self.code = code
        self.report = report
        self.days = list(report.get("sittingDays") or [])
        self.display = list(report.get("displayOrder") or [])
        self.codes = [g["code"] for g in report["groups"]]
        self.min_votes = report.get("minVotes")
        # Abstimmungen ohne Geschäft zählen nirgends (wie in den übrigen combine-Dateien)
        votes = [v for v in report["votes"] if v.get("businessId") is not None]
        for v in votes:
            if _day(v) not in self.days:
                raise CombineError(f"{report['id']}: Abstimmung {v['id']} an keinem Sitzungstag")
            _business_entry(report, int(v["businessId"]), v)
        # alle Abstimmungen mit Geschäft (Entscheide), davon gezählte (Muster, Knappste)
        self.all = sorted(votes, key=lambda v: (v["start"], _vid(v)))
        self.counted = [v for v in self.all if not v["filtered"]]

    def on_day(self, day: str) -> list[dict]:
        return [v for v in self.all if _day(v) == day]

    def entry(self, bid: int) -> dict:
        return (self.report.get("businesses") or {}).get(str(bid)) or {}

    def drafts(self, bid: int) -> list[dict]:
        """Entwürfe im Bericht (ältere Berichte ohne das Feld: keine Entscheide)."""
        drafts = self.entry(bid).get("drafts")
        return drafts if isinstance(drafts, list) else []

    def scope(self, day: str, scope: str) -> list[dict]:
        if scope == SCOPE_DAY:
            return [v for v in self.counted if _day(v) == day]
        return [v for v in self.counted if _day(v) <= day]

    def sat(self, day: str, scope: str) -> bool:
        if scope == SCOPE_DAY:
            return day in self.days
        return any(d <= day for d in self.days)

    def fields(self, bid: int) -> list[str]:
        entry = (self.report.get("businesses") or {}).get(str(bid)) or {}
        return list(entry.get("topicFields") or [])


def _regular(c: _Council, day: str, scope: str, quiet_below: int) -> bool:
    return c.sat(day, scope) and len(c.scope(day, scope)) >= quiet_below


def _vote(c: _Council, v: dict) -> dict:
    """Eine Abstimmung für die Karten: amtliche Texte, Resultat, Stimmen je ausgewerteter
    Fraktion in der festen Folge, Sitze ohne ausgewertete Fraktion nur als Anzahl."""
    bid = int(v["businessId"])
    entry = _business_entry(c.report, bid, v)
    by_code = {g["group"]: g for g in v["groups"] if g["group"] in c.codes}
    groups = [
        {"group": code}
        | {k: int(by_code[code].get(k) or 0) for k in GROUP_VOTE_KEYS}
        | {"position": by_code[code].get("position")}
        for code in _order_codes(by_code, c.display, c.codes)
    ]
    r = v["result"]
    present = sum(int(r.get(k) or 0) for k in GROUP_VOTE_KEYS)
    in_groups = sum(g[k] for g in groups for k in GROUP_VOTE_KEYS)
    against = AGAINST.get(r.get("outcome"))
    draft = v.get("draft")
    return {
        "id": v["id"],
        "start": v["start"],
        "businessId": bid,
        "number": entry.get("number"),
        "title": entry.get("title"),
        "voteType": v.get("voteType"),
        "subject": v.get("subject"),
        "draft": None
        if draft is None
        else {"number": draft.get("number"), "title": draft.get("title")},
        "result": {k: r.get(k) for k in RESULT_KEYS},
        "groups": groups,
        "seatsWithoutGroup": present - in_groups,
        "groupSumsMatch": sum(g["yes"] for g in groups) == int(r.get("yes") or 0)
        and sum(g["no"] for g in groups) == int(r.get("no") or 0),
        "against": [g["group"] for g in groups if against and g["position"] == against],
    }


def _margin(v: dict) -> Fraction | None:
    yes, no = int(v["result"].get("yes") or 0), int(v["result"].get("no") or 0)
    if yes + no == 0 or v["result"].get("outcome") not in AGAINST:
        return None
    return Fraction(abs(yes - no), yes + no)


class _Params:
    """Werte aus den Regeln (`stories`, `scale.digits`), keine Zahl im Code."""

    def __init__(self, rules):
        st = rules.get("stories")
        self.quiet = int(st["quiet_below"])
        self.digits = int(rules.get("scale", "digits"))
        self.classes = {
            str(key): cls for cls, keys in st["decision_classes"].items() for key in keys
        }
        self.motion_types = set(st["motion_types"])
        self.adopt = {_fold(w) for w in st["yes_means_adopt"]}
        self.reject = {_fold(w) for w in st["yes_means_reject"]}
        self.adopt_text = {_fold(w) for w in st["yes_means_adopt_text"]}
        self.reject_text = {_fold(w) for w in st["yes_means_reject_text"]}
        self.kind_weights = {k: Fraction(str(v)) for k, v in st["kind_weights"].items()}
        self.effort_weight = Fraction(str(st["effort_weight"]))
        self.effort_cap = int(st["effort_cap"])
        self.contested_weight = Fraction(str(st["contested_weight"]))
        self.max_decisions = int(st["max_decisions"])
        # Format: Wochenstapel ab Regeln 0.20.0; Berichte mit älteren Regeln behalten ihr Format
        self.legacy = "max_week_decisions" not in st
        self.max_also = int(st["max_also"]) if self.legacy else None
        self.max_week = None if self.legacy else int(st["max_week_decisions"])
        self.max_session = int(st["max_session_decisions"])
        # Beschluss zu einer Volksinitiative: Muster am Anfang des Titels eines Entwurfs
        self.decree_patterns = (
            None
            if self.legacy
            else [re.compile(str(p), re.IGNORECASE) for p in st["initiative_decree_patterns"]]
        )

    def export(self) -> dict:
        limits = {"maxAlso": self.max_also} if self.legacy else {"maxWeekDecisions": self.max_week}
        return {
            "quietBelow": self.quiet,
            "scaleDigits": self.digits,
            "maxDecisions": self.max_decisions,
            **limits,
            "maxSessionDecisions": self.max_session,
            "kindWeights": {k: _num(v) for k, v in self.kind_weights.items()},
            "effortWeight": _num(self.effort_weight),
            "effortCap": self.effort_cap,
            "contestedWeight": _num(self.contested_weight),
        }


def _num(x: Fraction) -> int | float:
    return int(x) if x.denominator == 1 else float(x)


def _cls(params: _Params, decision: dict) -> str | None:
    return params.classes.get(str(decision.get("key")))


def _fold(text) -> str:
    """Vergleichsform: Leerzeichenfolgen zu einem, ohne Rand, Unicode casefold."""
    return SPACES.sub(" ", str(text)).strip().casefold()


def _initiative_decree(params: _Params, motion: bool, draft: dict) -> bool | None:
    """Der Entwurf ist der Beschluss des Parlaments zu einer Volksinitiative (Empfehlung), nicht
    die Initiative selbst: Ein Muster passt am Anfang seines Titels in einer Sprache. Vorstösse
    nie. None im Format bis Regeln 0.19.0 (kein Feld)."""
    if params.decree_patterns is None:
        return None
    if motion:
        return False
    title = draft.get("title")
    title = title if isinstance(title, dict) else {}
    texts = [_fold(t) for lang in TITLE_LANGS if isinstance(t := title.get(lang), str)]
    return any(p.match(t) for p in params.decree_patterns for t in texts)


def _yes_means(params: _Params, vote: dict | None) -> str | None:
    """Ja-Bedeutung der Abstimmung aus meaningYes (de, fr): `adopt`, `reject` oder None (nicht
    in den Listen oder de und fr widersprechen sich). Zuerst der Klammertext am Ende; bei
    Gesamt- und Schlussabstimmungen ersatzweise der Text ohne diese Klammer. Der Text erscheint
    nie im Export."""
    if vote is None:
        return None
    whole = vote.get("voteType") in OVERALL_TYPES
    found = set()
    for lang in MEANING_LANGS:
        text = (vote.get("meaningYes") or {}).get(lang) or ""
        m = PAREN_END.search(text)
        word = _fold(m.group(1)) if m else None
        if word is not None and word in params.adopt:
            found.add("adopt")
        elif word is not None and word in params.reject:
            found.add("reject")
        elif whole:
            head = _fold(text[: m.start()] if m else text)
            if head in params.adopt_text:
                found.add("adopt")
            elif head in params.reject_text:
                found.add("reject")
    return found.pop() if len(found) == 1 else None


def _vote_class(means: str | None, vote: dict) -> str | None:
    """Klasse nach Abstimmung (Schritt 4): angenommen, wenn Ja Annahme heisst und die Abstimmung
    angenommen ist oder Ja Ablehnung heisst und sie abgelehnt ist. None ohne Ja-Bedeutung oder
    ohne Ergebnis."""
    outcome = vote["result"].get("outcome")
    if outcome not in AGAINST or means is None:
        return None
    return "adopted" if (means == "adopt") == (outcome == "accepted") else "rejected"


def _draft_index(v: dict, drafts: list[dict]) -> int | None:
    """Stelle des Entwurfs einer Abstimmung: über draft.number (als Text verglichen), ohne
    Nummer nur bei einem einzigen Entwurf."""
    number = (v.get("draft") or {}).get("number")
    if number is None:
        return 0 if len(drafts) == 1 else None
    for i, d in enumerate(drafts):
        if d.get("number") is not None and str(d["number"]) == str(number):
            return i
    return None


class _Cand:
    """Entscheid eines Tages: Geschäft und Entwurf in einem Rat."""

    def __init__(self, c, bid, pos, basis, cls, vote, effort, motion, next_step, params):
        self.c, self.bid, self.pos = c, bid, pos
        self.basis, self.cls, self.vote, self.effort = basis, cls, vote, effort
        self.motion, self.next_step = motion, next_step
        self.yes_means = _yes_means(params, vote)
        self.entry = c.entry(bid)
        self.draft = c.drafts(bid)[pos]
        # Die massgebliche Abstimmung gilt einem anderen Entwurf des Geschäfts (bei Vorstössen mit
        # mehreren Entwürfen zählt die letzte Abstimmung des Tages für jeden Entwurf)
        own = _draft_index(vote, c.drafts(bid)) if vote is not None else None
        self.foreign_vote = own is not None and own != pos
        self.vote_pos = own
        self.decree = _initiative_decree(params, motion, self.draft)
        self.shown = _vote(c, vote) if vote is not None else None
        self.contested = bool(self.shown and self.shown["against"])
        vt = vote.get("voteType") if vote is not None else None
        if vt == "final":
            self.kind = "final"
        elif vt == "overall" and not motion:
            self.kind = "overall"
        elif motion:
            self.kind = "motion"
        else:
            self.kind = "other"
        self.points = (
            params.kind_weights[self.kind]
            + params.effort_weight * min(effort, params.effort_cap)
            + (params.contested_weight if self.contested else 0)
        )

    def key(self, order: list[str]) -> tuple:
        return (-self.points, order.index(self.c.code), str(self.entry.get("number")), self.pos)

    def draft_obj(self) -> dict:
        return {"number": self.draft.get("number"), "title": self.draft.get("title")}

    def type_fields(self) -> dict:
        """Geschäftstyp, ab Regeln 0.20.0 danach das Kennzeichen «Beschluss zu einer
        Volksinitiative»."""
        fields = {"businessType": self.entry.get("type")}
        if self.decree is not None:
            fields["initiativeDecree"] = self.decree
        return fields

    def short_vote(self) -> dict | None:
        """Resultat der massgeblichen Abstimmung in Kurzform (alsoDecided, finals)."""
        if self.shown is None:
            return None
        return {
            "yes": self.shown["result"]["yes"],
            "no": self.shown["result"]["no"],
            "outcome": self.shown["result"]["outcome"],
            "against": self.shown["against"],
        }


def _next_step(cls: str | None, council, done: list[dict]) -> str | None:
    """Nächster Schritt nach einem Beschluss der Klasse cls im Rat council (wie im Bericht,
    gross). done: Beschlüsse des Entwurfs mit Klasse bis zum massgeblichen Tag."""
    if cls == "agreed":
        return "agreed"
    if cls == "difference":
        return "backToOther"
    if cls == "adopted" and not any(x.get("council") != council for x in done):
        return "otherCouncil"
    return None


def _classed(params: _Params, draft: dict, day: str) -> list[dict]:
    """Beschlüsse eines Entwurfs mit Klasse und Datum bis day, in der Folge des Berichts (ein
    Beschluss ohne Datum gilt als früher als jeder Tag)."""
    return [
        x for x in draft.get("decisions") or [] if _cls(params, x) and (x.get("date") or "") <= day
    ]


def _candidates(c, day: str, params: _Params) -> list[_Cand]:
    """Kandidaten eines Rats an einem Tag (methode.md «Entscheide eines Tages»)."""
    per: dict[int, list[dict]] = {}
    for v in c.on_day(day):
        per.setdefault(int(v["businessId"]), []).append(v)
    council = c.code.upper()
    out = []
    for bid, votes in per.items():
        drafts = c.drafts(bid)
        if not drafts:
            continue
        found = []
        motion = (c.entry(bid).get("type") or {}).get("code") in params.motion_types
        has_overall = any(v.get("voteType") in OVERALL_TYPES for v in votes)
        for pos, draft in enumerate(drafts):
            mine = [v for v in votes if _draft_index(v, drafts) == pos]
            vote = next((v for v in reversed(mine) if v.get("voteType") == "final"), None)
            if vote is None:
                vote = next((v for v in reversed(mine) if v.get("voteType") == "overall"), None)
            if vote is None and motion:
                vote = votes[-1]
            official = [
                x
                for x in draft.get("decisions") or []
                if x.get("council") == council and x.get("date") == day and _cls(params, x)
            ]
            next_step = None
            if official:
                basis, cls = "official", _cls(params, official[-1])
                next_step = _next_step(cls, council, _classed(params, draft, day))
            elif (vote is not None and vote.get("voteType") in OVERALL_TYPES) or (
                motion and not has_overall and len(drafts) == 1
            ):
                basis, cls = "vote", _vote_class(_yes_means(params, vote), vote)
                if cls is None:
                    continue
            else:
                continue
            found.append(
                _Cand(c, bid, pos, basis, cls, vote, len(votes), motion, next_step, params)
            )
        if not params.legacy:
            # Ab Regeln 0.20.0: Gilt die massgebliche Abstimmung einem anderen Entwurf, der selbst
            # Kandidat ist, stünde dieselbe Abstimmung zweimal da. Amtliche Beschlüsse bleiben.
            have = {x.pos for x in found}
            found = [
                x
                for x in found
                if not (x.basis == "vote" and x.foreign_vote and x.vote_pos in have)
            ]
        out.extend(found)
    return out


def _headlines(cands: list[_Cand], params: _Params, order: list[str]):
    """Hauptentscheide (höchstens max_decisions, keine Vorstösse, ein Entwurf pro Geschäft und
    Rat, Rat wechselt ab) und die übrigen Kandidaten in Punktefolge."""
    ranked = sorted(cands, key=lambda x: x.key(order))
    best, seen = [], set()
    for x in ranked:
        if not x.motion and (x.c.code, x.bid) not in seen:
            seen.add((x.c.code, x.bid))
            best.append(x)
    picked: list[_Cand] = []
    while best and len(picked) < params.max_decisions:
        nxt = best[0]
        if picked:
            other = [x for x in best if x.c.code != picked[-1].c.code]
            nxt = other[0] if other else best[0]
        picked.append(nxt)
        best.remove(nxt)
    rest = [x for x in ranked if x not in picked]
    return picked, rest


def _debate_day(c, bid: int, day: str) -> tuple[int, int]:
    """(Stelle von d unter den Tagen mit Abstimmungen des Rats zum Geschäft, Anzahl dieser Tage
    im ganzen Bericht)."""
    days = sorted({_day(v) for v in c.all if int(v["businessId"]) == bid})
    return sum(1 for d in days if d <= day), len(days)


def _decision_card(x: _Cand, day: str) -> dict:
    return {
        "type": "decision",
        "scope": SCOPE_DAY,
        "council": x.c.code,
        "businessId": x.bid,
        "number": x.entry.get("number"),
        "title": x.entry.get("title"),
        "draft": x.draft_obj(),
        **x.type_fields(),
        "basis": x.basis,
        "class": x.cls,
        "yesMeans": x.yes_means,
        "nextStep": x.next_step,
        "effort": x.effort,
        "debateDay": _debate_day(x.c, x.bid, day)[0],
        "topicFields": x.c.fields(x.bid),
        "vote": x.shown,
    }


def _also_item(x: _Cand) -> dict:
    return {
        "council": x.c.code,
        "businessId": x.bid,
        "number": x.entry.get("number"),
        "title": x.entry.get("title"),
        "draft": x.draft_obj(),
        **x.type_fields(),
        "basis": x.basis,
        "class": x.cls,
        "yesMeans": x.yes_means,
        "vote": x.short_vote(),
    }


def _also_card(rest: list[_Cand], params: _Params, order: list[str]) -> dict | None:
    """Übrige Kandidaten des Tages: alle (ab Regeln 0.20.0), im Format bis 0.19.0 die ersten
    max_also der Rangfolge; danach NR vor SR, im Rat in Rangfolge."""
    chosen = rest[: params.max_also] if params.legacy else rest
    if not chosen:
        return None
    chosen = sorted(chosen, key=lambda x: (order.index(x.c.code), x.key(order)))
    return {
        "type": "alsoDecided",
        "scope": SCOPE_DAY,
        "items": [_also_item(x) for x in chosen],
    }


def _whole_day_card(cs: list, day: str, params: _Params, decided: set[str]) -> dict | None:
    """Pro regulärem Rat ohne Hauptentscheid am Tag ein Eintrag (auch wenn der andere Rat
    Hauptentscheide hat)."""
    councils = {}
    for c in cs:
        if c.code in decided or not _regular(c, day, SCOPE_DAY, params.quiet):
            continue
        per: dict[int, list[dict]] = {}
        for v in c.on_day(day):
            per.setdefault(int(v["businessId"]), []).append(v)
        if not per:
            continue
        # meiste Abstimmungen, bei Gleichstand das Geschäft mit der früheren ersten Abstimmung
        bid = max(per, key=lambda b: (len(per[b]), -list(per).index(b)))
        entry = c.entry(bid)
        n, total = _debate_day(c, bid, day)
        counted = [v for v in c.scope(day, SCOPE_DAY) if int(v["businessId"]) == bid]
        close = [(m, v["start"], _vid(v), v) for v in counted if (m := _margin(v)) is not None]
        councils[c.code] = {
            "businessId": bid,
            "number": entry.get("number"),
            "title": entry.get("title"),
            "votes": len(per[bid]),
            "debateDay": n,
            "debateDays": total,
            "closest": _vote(c, min(close, key=lambda t: t[:3])[3]) if close else None,
        }
    if not councils:
        return None
    return {"type": "wholeDay", "scope": SCOPE_DAY, "councils": councils}


def _pattern_card(cs: list[_Council], day: str, digits: int) -> dict | None:
    councils = {}
    for c in cs:
        votes = c.scope(day, SCOPE_SOFAR)
        if not votes:
            continue
        counted = len(votes)
        below = c.min_votes is not None and counted < c.min_votes
        items = (c.report.get("patterns") or {}).get("items") or []
        counts = Counter(v.get("pattern") for v in votes)
        others = Counter(
            tuple(
                _order_codes(
                    [
                        g["group"]
                        for g in v["groups"]
                        if g.get("inMajority") and g["group"] in c.codes
                    ],
                    c.display,
                    c.codes,
                )
            )
            for v in votes
            if v.get("pattern") is None
        )
        top = None
        if items:
            best = min(items, key=lambda it: (-counts.get(it["index"], 0), it["index"]))
            n = counts.get(best["index"], 0)
            if n > 0:
                share = None if below else _round(Fraction(n, counted), SHARE_DIGITS)
                band = best.get("scale")
                scale = None
                if band is not None and not below:
                    shown = _round(Fraction(n, counted), digits)
                    pos = band.get("position")
                    if pos is not None:
                        pos = (
                            "above"
                            if shown > band["max"]
                            else "below"
                            if shown < band["min"]
                            else "within"
                        )
                    scale = {
                        "value": shown,
                        "min": band["min"],
                        "max": band["max"],
                        "median": band["median"],
                        "sessions": len(band.get("sessions") or []),
                        "basis": band.get("basis"),
                        "position": pos,
                    }
                top = {
                    "index": best["index"],
                    "majority": list(best["majority"]),
                    "others": list(best["others"]),
                    "count": n,
                    "share": share,
                    "tie": any(counts.get(it["index"], 0) == n for it in items if it is not best),
                    "scale": scale,
                }
        councils[c.code] = {
            "counted": counted,
            "minVotes": c.min_votes,
            "belowMinimum": below,
            "top": top,
            "other": {
                "count": sum(others.values()),
                "maxCount": max(others.values(), default=0),
            },
        }
    if not councils:
        return None
    return {"type": "pattern", "scope": SCOPE_SOFAR, "councils": councils}


def _overview(cs: list, day: str, scope: str, all_days: list[str], start, end) -> dict:
    return {
        "type": "overview",
        "scope": scope,
        "sittingDay": all_days.index(day) + 1,
        "week": _week(day, start),
        "weeks": _week(end, start),
        "councils": {c.code: {"sitting": c.sat(day, scope)} for c in cs},
    }


def _day_stack(cs, day, all_days, start, end, params: _Params):
    """Tagesstapel, seine Hauptentscheide und seine übrigen Kandidaten (für die Stapel über
    Woche und Session; ungefiltert, auch wenn ihr Entwurf in der Karte finals des Tages steht)."""
    order = _council_order()
    cands = [x for c in cs for x in _candidates(c, day, params)]
    picked, rest = _headlines(cands, params, order)
    overview = _overview(cs, day, SCOPE_DAY, all_days, start, end)
    overview["headlines"] = [
        {"council": x.c.code, "businessId": x.bid, "draft": x.draft.get("number"), "class": x.cls}
        for x in picked
    ]
    cards = [overview] + [_decision_card(x, day) for x in picked]
    if whole := _whole_day_card(cs, day, params, {x.c.code for x in picked}):
        cards.append(whole)
    # Ab Regeln 0.20.0: Schlussentscheide des Tages über beide Räte; ihre Entwürfe stehen nicht
    # noch einmal in «ebenfalls entschieden». Die Hauptentscheide und die übrigen Kandidaten für
    # Woche und Session bleiben, wie sie sind.
    finals = [] if params.legacy else _finals([(day, x) for x in cands], order)
    if finals:
        cards.append(_finals_card(finals, SCOPE_DAY))
    final_keys = {k for k, _ in finals}
    listed = [x for x in rest if (x.bid, x.pos) not in final_keys]
    if also := _also_card(listed, params, order):
        cards.append(also)
    if pattern := _pattern_card(cs, day, params.digits):
        cards.append(pattern)
    return {"id": day, "kind": SCOPE_DAY, "date": day, "cards": cards}, picked, rest


def _status(x: _Cand, day: str, params: _Params) -> dict | None:
    """Stand: letzter amtlicher Beschluss mit Klasse zum Entwurf über beide Räte bis day (aus
    dem Bericht des Rats des Kandidaten). Ab Regeln 0.20.0 mit dem nächsten Schritt aus Sicht
    des Rats dieses Beschlusses."""
    done = _classed(params, x.draft, day)
    if not done:
        return None
    last = done[-1]
    council = str(last.get("council") or "").lower() or None
    status = {"class": _cls(params, last), "council": council, "date": last.get("date")}
    if not params.legacy:
        status["nextStep"] = (
            None if council is None else _next_step(status["class"], last.get("council"), done)
        )
    return status


def _period_key(day: str, x: _Cand, order: list[str]) -> tuple:
    """Ordnung über mehrere Tage: Punkte absteigend, Tag absteigend, NR vor SR, Geschäftsnummer
    (Text), Stelle des Entwurfs."""
    return (
        -x.points,
        -date.fromisoformat(day).toordinal(),
        order.index(x.c.code),
        str(x.entry.get("number")),
        x.pos,
    )


def _latest(cands: list[tuple], order: list[str], skip=frozenset()) -> dict[tuple, tuple]:
    """Je (Geschäft, Entwurf) der Kandidat des spätesten Tages als (Tag, Kandidat), bei gleichem
    Tag der mit mehr Punkten, dann NR vor SR. Ohne die Entwürfe in skip."""
    best: dict[tuple, tuple] = {}
    for d, x in cands:
        rank = (d, x.points, -order.index(x.c.code))
        k = (x.bid, x.pos)
        if k not in skip and (k not in best or rank > best[k][0]):
            best[k] = (rank, d, x)
    return {k: (d, x) for k, (_, d, x) in best.items()}


def _period_headlines(
    heads: list[tuple], cands: list[tuple], order: list[str], limit: int
) -> list[tuple]:
    """Hauptentscheide eines Zeitraums als (Tag, Kandidat). Auswahl: die Hauptentscheide der
    Tagesstapel in der Ordnung des Zeitraums, je Geschäft nur der erste, davon die ersten limit;
    er bestimmt Entwurf und Platz der Karte. Gezeigt wird zu diesem Entwurf der Kandidat des
    spätesten Tages im Zeitraum (Hauptentscheid oder übriger) unter jenen mit massgeblicher
    Abstimmung: Ein Rückblick nennt die jüngste Abstimmung zum Entwurf, nicht den Tag mit den
    meisten Abstimmungen und keinen Beschluss ohne Abstimmung zum Entwurf. Hat kein Kandidat des
    Entwurfs eine massgebliche Abstimmung, gilt der des spätesten Tages."""
    chosen, seen = [], set()
    for _, x in sorted(heads, key=lambda t: _period_key(*t, order)):
        if x.bid not in seen:
            seen.add(x.bid)
            chosen.append((x.bid, x.pos))
    voted = _latest([(d, x) for d, x in cands if x.vote is not None], order)
    latest = _latest(cands, order)
    return [voted.get(k) or latest[k] for k in chosen[:limit]]


def _finals(cands: list[tuple], order: list[str]) -> list[tuple]:
    """Schlussentscheide eines Zeitraums als (Schlüssel, Eintrag): Kandidaten der Art final je
    (Geschäft, Entwurf), pro Rat der des spätesten Tages. Ohne Kandidaten, deren Schlussabstimmung
    einem anderen Entwurf gilt: Sonst stünde ein Vorstoss mit zwei Entwürfen zweimal da (nach
    Abstimmung entfallen sie schon als Kandidaten, mit amtlichem Beschluss bleiben sie). Die Klasse
    je Rat kommt immer aus der Schlussabstimmung (None, wenn sie sich daraus nicht bestimmen
    lässt), auch wenn der Entwurf am selben Tag einen amtlichen Beschluss mit Klasse hat: Sonst
    stünde «Zustimmung» vom Tag der Schlussabstimmung da und das Ergebnis bliebe offen."""
    groups: dict[tuple, dict[str, tuple]] = {}
    for d, x in cands:
        if x.kind != "final" or x.foreign_vote:
            continue
        per = groups.setdefault((x.bid, x.pos), {})
        if x.c.code not in per or d > per[x.c.code][0]:
            per[x.c.code] = (d, x)
    out = []
    for k, per in groups.items():
        first = next(per[c][1] for c in order if c in per)
        classes = {c: _vote_class(x.yes_means, x.vote) for c, (_, x) in per.items()}
        if "rejected" in classes.values():
            result = "rejected"
        elif all(classes.get(c) == "adopted" for c in order):
            result = "adopted"
        else:
            result = "pending"
        item = {
            "businessId": first.bid,
            "number": first.entry.get("number"),
            "title": first.entry.get("title"),
            "draft": first.draft_obj(),
            **first.type_fields(),
            "councils": {
                c: {
                    "date": per[c][0],
                    "basis": "vote",
                    "class": classes[c],
                    "vote": per[c][1].short_vote(),
                }
                for c in order
                if c in per
            },
            "result": result,
        }
        top = max(x.points for _, x in per.values())
        out.append(((-top, str(item["number"]), first.pos), k, item))
    out.sort(key=lambda t: t[0])
    return [(k, item) for _, k, item in out]


def _finals_card(finals: list[tuple], scope: str) -> dict:
    items = [item for _, item in finals]
    counts = Counter(item["result"] for item in items)
    return {
        "type": "finals",
        "scope": scope,
        "items": items,
        "summary": {r: counts.get(r, 0) for r in FINAL_RESULTS},
    }


def _period_stack(cs, days, scope, all_days, start, end, params: _Params, per_day, limit) -> list:
    """Karten eines Stapels über mehrere Tage (Woche, Session). days: Sitzungstage des Zeitraums
    aufsteigend; per_day: Tag -> (Hauptentscheide, übrige Kandidaten) der Tagesstapel."""
    order = _council_order()
    last, inside = days[-1], set(days)
    cands = [(d, x) for d in days for part in per_day[d] for x in part]
    heads = _period_headlines([(d, x) for d in days for x in per_day[d][0]], cands, order, limit)
    overview = {
        "type": "overview",
        "scope": scope,
        "sittingDay": all_days.index(last) + 1,
        "week": _week(last, start),
        "weeks": _week(end, start),
        "days": len(days),
        "from": days[0],
        "decided": len({(x.bid, x.pos) for _, x in cands}),
        "councils": {
            c.code: {
                "sitting": any(d in inside for d in c.days),
                "days": sum(1 for d in c.days if d in inside),
                "votes": sum(1 for v in c.all if _day(v) in inside),
            }
            for c in cs
        },
        "headlines": [
            {
                "council": x.c.code,
                "businessId": x.bid,
                "draft": x.draft.get("number"),
                "class": x.cls,
            }
            for _, x in heads
        ],
    }
    cards = [overview]
    for d, x in heads:
        card = _decision_card(x, d) | {"scope": scope, "date": d}
        card["status"] = _status(x, last, params)
        cards.append(card)
    finals = _finals(cands, order)
    if finals:
        cards.append(_finals_card(finals, scope))
    # übrige: je (Geschäft, Entwurf) der Kandidat des spätesten Tages, dann mehr Punkte, NR vor SR
    shown = {(x.bid, x.pos) for _, x in heads} | {k for k, _ in finals}
    also = sorted(_latest(cands, order, shown).values(), key=lambda t: _period_key(*t, order))
    if also:
        cards.append(
            {
                "type": "alsoDecided",
                "scope": scope,
                "items": [
                    _also_item(x) | {"date": d, "status": _status(x, last, params)} for d, x in also
                ],
            }
        )
    if scope == SCOPE_SOFAR and (pattern := _pattern_card(cs, last, params.digits)):
        cards.append(pattern)
    return cards


def _sofar_legacy(cs, day, all_days, start, end, params: _Params, headlines) -> dict:
    """Stapel «bisher» im Format bis Regeln 0.19.0 (Karte sessionDecisions)."""
    order = _council_order()
    cards = [_overview(cs, day, SCOPE_SOFAR, all_days, start, end)]
    # je Entwurf ein Eintrag: meiste Punkte, dann späterer Tag, dann NR vor SR
    best: dict[tuple, tuple] = {}
    for d, x in headlines:
        rank = (x.points, d, -order.index(x.c.code))
        k = (x.bid, x.pos)
        if k not in best or rank > best[k][0]:
            best[k] = (rank, d, x)
    chosen = list(best.values())
    chosen.sort(key=lambda t: (str(t[2].entry.get("number")), t[2].pos))
    chosen.sort(key=lambda t: order.index(t[2].c.code))
    chosen.sort(key=lambda t: t[1], reverse=True)
    chosen.sort(key=lambda t: -t[2].points)
    chosen = chosen[: params.max_session]
    if chosen:
        cards.append(
            {
                "type": "sessionDecisions",
                "scope": SCOPE_SOFAR,
                "items": [
                    {
                        "council": x.c.code,
                        "date": d,
                        "businessId": x.bid,
                        "number": x.entry.get("number"),
                        "title": x.entry.get("title"),
                        "draft": x.draft_obj(),
                        "businessType": x.entry.get("type"),
                        "basis": x.basis,
                        "class": x.cls,
                        "status": _status(x, day, params),
                    }
                    for _, d, x in chosen
                ],
            }
        )
    if pattern := _pattern_card(cs, day, params.digits):
        cards.append(pattern)
    return {"id": SCOPE_SOFAR, "kind": SCOPE_SOFAR, "date": day, "cards": cards}


def _seats(c: _Council) -> dict:
    groups = {g["code"]: g for g in c.report["groups"]}
    ordered = _order_codes(groups, c.display, c.codes)
    total = int(c.report["councilSeats"]["total"])
    in_groups = sum(int(groups[code].get("seats") or 0) for code in ordered)
    return {
        "total": total,
        "groups": [
            {"code": code, "abbr": groups[code].get("abbr"), "seats": groups[code].get("seats")}
            for code in ordered
        ],
        "other": total - in_groups,
    }


def has_stories(report: dict) -> bool:
    """Nur Berichte mit Sitzungstagen und Sitzzahl des Rats taugen für Stories (ältere Formate
    ohne diese Felder: keine Datei, keine Ersatzwerte)."""
    return isinstance(report.get("sittingDays"), list) and bool(
        (report.get("councilSeats") or {}).get("total")
    )


def combine_stories(
    sid: int, reports: dict[str, dict], source: ReportRules | None = None
) -> dict | None:
    """Stories einer Session. reports: Rat (klein) -> Sessionsbericht (Rat ohne Bericht fehlt).

    source: Regeln der Berichte (Standard: aus diesen Berichten). None, wenn ein Bericht keine
    Sitzungstage oder keine Sitzzahl hat."""
    if not reports or not all(has_stories(r) for r in reports.values()):
        return None
    rules = (source or report_rules(reports.values())).of("stories", "scale")
    params = load_block(_Params, rules, "stories")
    order = [c for c in _council_order() if c in reports]
    reports = {c: reports[c] for c in order}
    title = _same(reports, "title", sid)
    legislature = _same(reports, "legislature", sid)
    session_type = _same(reports, "sessionType", sid)
    topic_version = _topic_version(reports, sid)
    cs = [_Council(c, reports[c]) for c in order]
    start = min(r["start"] for r in reports.values())
    end = max(r["end"] for r in reports.values())
    fields = _field_list(reports)
    all_days = sorted({d for c in cs for d in c.days})

    stacks, per_day = [], {}
    for d in reversed(all_days):
        stack, picked, rest = _day_stack(cs, d, all_days, start, end, params)
        stacks.append(stack)
        per_day[d] = (picked, rest)
    if all_days and params.legacy:
        headlines = [(d, x) for d in all_days for x in per_day[d][0]]
        stacks.append(_sofar_legacy(cs, all_days[-1], all_days, start, end, params, headlines))
    elif all_days:
        weeks: dict[int, list[str]] = {}
        for d in all_days:
            weeks.setdefault(_week(d, start), []).append(d)
        scope_args = (all_days, start, end, params, per_day)
        for n in sorted(weeks, reverse=True):
            cards = _period_stack(cs, weeks[n], SCOPE_WEEK, *scope_args, params.max_week)
            stacks.append(
                {
                    "id": f"{WEEK_PREFIX}{n}",
                    "kind": SCOPE_WEEK,
                    "date": weeks[n][-1],
                    "week": n,
                    "cards": cards,
                }
            )
        cards = _period_stack(cs, all_days, SCOPE_SOFAR, *scope_args, params.max_session)
        stacks.append(
            {"id": SCOPE_SOFAR, "kind": SCOPE_SOFAR, "date": all_days[-1], "cards": cards}
        )
    return {
        "id": f"{STORIES_PREFIX}{sid}",
        "kind": "stories",
        "sessionId": sid,
        "title": title,
        "legislature": legislature,
        "sessionType": session_type,
        "start": start,
        "end": end,
        "status": "final"
        if all(r["status"] == "final" for r in reports.values())
        else "provisional",
        "reports": {c: r["id"] for c, r in reports.items()},
        "source": {c: _source(r) for c, r in reports.items()},
        "rulesVersion": rules.version,
        "rules": params.export(),
        "topicFieldsVersion": topic_version,
        "topicFields": fields,
        "sittingDays": all_days,
        "councils": {
            c.code: {
                "report": c.report["id"],
                "status": c.report["status"],
                "sittingDays": c.days,
                "displayOrder": c.display,
                "minVotes": c.min_votes,
                "seats": _seats(c),
            }
            for c in cs
        },
        "stacks": stacks,
    }
