"""Session-Stories stories-<sessionId>.json (P4), abgeleitet aus den Sessionsberichten.

Grundlage ist allein docs/methode.md, Abschnitt «Beide Räte zusammen», Unterabschnitt
«Session-Stories», dazu config/rules.yaml (`stories`, `scale.digits`). Die Prüfung rechnet jede
Datei aus den Sessionsberichten `<rat>-<sessionId>.json` desselben Ordners ein zweites Mal aus:
Kopf, Räte, Stapel und jede Karte mit Auswahl, Reihenfolge und Zahlen. Verglichen wird Wert für
Wert (Typen streng), dazu die Reihenfolge der Schlüssel und das Format. Bedeutungstexte und
Schlüssel mit Personenbezug sind an jeder Stelle ein Fehler.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

from .combined import Derived, Rep, _inputs, _Out, _short, _vote_key, diff
from .config import Rules, council_slugs, load_rules
from .export_schema import ExportSchema, json_type, normalize_key
from .findings import Findings

RESULT_KEYS = ("yes", "no", "abstain", "absent", "president", "outcome", "qualifiedMajority")
COUNT_KEYS = ("yes", "no", "abstain", "absent")
DECIDED = ("accepted", "rejected")
AGAINST = {"accepted": "no", "rejected": "yes"}
OVERALL_TYPES = ("overall", "final")
SOURCE_KEYS = ("name", "downloadedAt", "rulesVersion")
# Nie in der Datei (methode.md «Abstimmungsobjekt»): Bedeutungstexte, dazu personKeys des Schemas
FORBIDDEN = ("meaningyes", "meaningno")


def round_half_up(num: int, den: int, digits: int) -> float:
    """num/den auf digits Stellen kaufmännisch (ROUND_HALF_UP aus dem exakten Bruch)."""
    m = 10**digits
    return ((2 * num * m + den) // (2 * den)) / m


def _day(v: dict) -> str:
    return str(v.get("start"))[:10]


def _monday(d: str) -> date:
    x = date.fromisoformat(d)
    return x - timedelta(days=x.weekday())


def _week(d: str, start: str) -> int:
    return (_monday(d) - _monday(start)).days // 7 + 1


class Council:
    """Ein Sessionsbericht mit den Angaben, die die Stories brauchen."""

    def __init__(self, rep: Rep, rank: int) -> None:
        self.rep = rep
        self.doc = rep.doc
        self.council = rep.council
        self.rank = rank
        self.sitting_days = list(self.doc.get("sittingDays") or [])
        groups = self.doc.get("groups") or []
        self.evaluated = [g.get("code") for g in groups]
        display = list(self.doc.get("displayOrder") or [])
        # Fraktionsfolge: displayOrder, Codes ausserhalb dahinter in der Folge von groups
        self.order = display + [c for c in self.evaluated if c not in display]
        self.fields = [f.get("id") for f in self.rep.fields()]
        votes = [v for v in self.doc.get("votes") or [] if v.get("businessId") is not None]
        self.counted = sorted((v for v in votes if v.get("filtered") is False), key=_vote_key)

    def sort_codes(self, codes: list[str]) -> list[str]:
        pos = {c: i for i, c in enumerate(self.order)}
        return sorted(codes, key=lambda c: pos.get(c, len(pos)))

    def votes(self, d: str, scope: str) -> list[dict]:
        if scope == "day":
            return [v for v in self.counted if _day(v) == d]
        return [v for v in self.counted if _day(v) <= d]

    def sits(self, d: str, scope: str) -> bool:
        if scope == "day":
            return d in self.sitting_days
        return any(x <= d for x in self.sitting_days)

    def regular(self, d: str, scope: str, quiet_below: int) -> bool:
        return self.sits(d, scope) and len(self.votes(d, scope)) >= quiet_below

    def entry(self, bid: object) -> dict:
        return self.rep.entry(int(bid)) or {}

    def topic_ids(self, votes: list[dict]) -> list[str]:
        have: set[str] = set()
        for bid in {v["businessId"] for v in votes}:
            have.update(self.entry(bid).get("topicFields") or [])
        return [f for f in self.fields if f in have]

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


def _topics(cs: list[Council], d: str, scope: str, data_scope: str) -> dict | None:
    councils = {}
    for c in cs:
        ids = c.topic_ids(c.votes(d, data_scope))
        if ids:
            councils[c.council] = ids
    return {"type": "topics", "scope": scope, "councils": councils} if councils else None


def _topic_both(cs: list[Council], d: str, scope: str, field_order: list[str], quiet: int):
    if len(cs) != 2 or not all(c.regular(d, scope, quiet) for c in cs):
        return None
    counts: dict[str, dict[str, int]] = {}
    for c in cs:
        for bid in {v["businessId"] for v in c.votes(d, scope)}:
            for f in c.entry(bid).get("topicFields") or []:
                counts.setdefault(f, {}).setdefault(c.council, 0)
                counts[f][c.council] += 1
    candidates = [f for f in field_order if len(counts.get(f, {})) == len(cs)]
    if not candidates:  # methode.md nennt keine Karte ohne gemeinsames Feld
        return None
    best = max(candidates, key=lambda f: (sum(counts[f].values()), -field_order.index(f)))
    return {
        "type": "topicBoth",
        "scope": scope,
        "field": best,
        "councils": {c.council: counts[best][c.council] for c in cs},
    }


def _votes_card(cs: list[Council], d: str, scope: str) -> dict | None:
    sitting = [c for c in cs if c.sits(d, scope)]
    lists = {c.council: c.votes(d, scope) for c in sitting}
    if not any(lists.values()) or any(len(x) == 1 for x in lists.values()):
        return None
    councils = {}
    for c in sitting:
        per: dict[int, int] = {}
        for v in lists[c.council]:
            per[v["businessId"]] = per.get(v["businessId"], 0) + 1
        councils[c.council] = {
            "votes": len(lists[c.council]),
            "businesses": len(per),
            "perBusiness": [{"businessId": b, "votes": n} for b, n in per.items()],
        }
    return {"type": "votes", "scope": scope, "councils": councils}


def _only_votes(cs: list[Council], d: str, scope: str) -> list[dict]:
    out = []
    for c in cs:
        votes = c.votes(d, scope)
        if c.sits(d, scope) and len(votes) == 1:
            out.append(
                {
                    "type": "onlyVote",
                    "scope": scope,
                    "council": c.council,
                    "vote": c.vote_object(votes[0]),
                }  # fmt: skip
            )
    return out


def _result(v: dict) -> dict:
    return v.get("result") or {}


def _overall_vote(regular: list[Council], d: str, scope: str):
    cands = []
    for c in regular:
        for v in c.votes(d, scope):
            if v.get("voteType") in OVERALL_TYPES and _result(v).get("outcome") in DECIDED:
                obj = c.vote_object(v)
                if obj["against"]:
                    cands.append((c, v, obj))
    if not cands:
        return None
    # jüngste: grösstes start als Text, dann NR vor SR, dann grössere id als Zahl
    c, v, obj = max(cands, key=lambda x: (str(x[1].get("start")), -x[0].rank, int(x[1]["id"])))
    return c, v, {"type": "overallVote", "scope": scope, "council": c.council, "vote": obj}


def _closest(regular: list[Council], d: str, scope: str, overall) -> dict | None:
    cands = []
    for c in regular:
        for v in c.votes(d, scope):
            r = _result(v)
            yes, no = r.get("yes") or 0, r.get("no") or 0
            if r.get("outcome") not in DECIDED or yes + no <= 0:
                continue
            if overall is not None and overall[0] is c and overall[1] is v:
                continue
            cands.append((Fraction(abs(yes - no), yes + no), c, v))
    if overall is not None and any(c is not overall[0] for _, c, _ in cands):
        cands = [x for x in cands if x[1] is not overall[0]]  # Rat wechselt ab
    if not cands:
        return None
    _, c, v = min(cands, key=lambda x: (x[0], str(x[2].get("start")), x[1].rank, int(x[2]["id"])))
    return {"type": "closest", "scope": scope, "council": c.council, "vote": c.vote_object(v)}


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


def stories_rules(rules: Rules) -> dict:
    s = rules.raw.get("stories")
    if not isinstance(s, dict):
        raise StoriesInputError("config/rules.yaml ohne Abschnitt stories")
    return {
        "quietBelow": int(s["quiet_below"]),
        "minDayCards": int(s["min_day_cards"]),
        "scaleDigits": int(rules.raw["scale"]["digits"]),
    }


def expected_stories(sid: int, reps: list[Rep], rules: Rules, councils: list[str]) -> dict:
    """stories-<sid>.json nach methode.md. StoriesInputError, wenn combine abbricht."""
    ranks = {c: i for i, c in enumerate(councils)}
    cs = [Council(r, ranks[r.council]) for r in sorted(reps, key=lambda r: ranks[r.council])]
    _inputs_ok(cs)
    params = stories_rules(rules)
    quiet, min_cards, digits = params["quietBelow"], params["minDayCards"], params["scaleDigits"]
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
    field_order = [f["id"] for f in topic_fields]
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
        "rules": params,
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
    stacks = [
        {
            "id": d,
            "kind": "day",
            "date": d,
            "cards": _day_cards(cs, days, start, end, d, field_order, quiet, min_cards, digits),
        }  # fmt: skip
        for d in reversed(days)
    ]
    if days:
        last = days[-1]
        stacks.append(
            {
                "id": "sofar",
                "kind": "sofar",
                "date": last,
                "cards": _sofar_cards(cs, days, start, end, last, field_order, quiet, digits),
            }
        )
    return {**head, "councils": councils_out, "stacks": stacks}


def _day_cards(cs, days, start, end, d, field_order, quiet, min_cards, digits) -> list[dict]:
    cards = [_overview(cs, days, start, end, d, "day")]
    regular = [c for c in cs if c.regular(d, "day", quiet)]
    day_cards = [
        _topics(cs, d, "day", "day"),
        _topic_both(cs, d, "day", field_order, quiet),
        _votes_card(cs, d, "day"),
    ]
    day_cards += _only_votes(cs, d, "day")
    overall = _overall_vote(regular, d, "day")
    day_cards.append(_closest(regular, d, "day", overall))
    day_cards.append(overall[2] if overall else None)
    day_cards = [x for x in day_cards if x is not None]
    cards += day_cards
    fill = cs if len(day_cards) < min_cards else [c for c in cs if c not in regular]
    cards.append(_topics(fill, d, "sofar", "sofar"))
    cards.append(_pattern(cs, d, digits))
    return [x for x in cards if x is not None]


def _sofar_cards(cs, days, start, end, d, field_order, quiet, digits) -> list[dict]:
    regular = [c for c in cs if c.regular(d, "sofar", quiet)]
    cards = [
        _overview(cs, days, start, end, d, "sofar"),
        _topics(cs, d, "sofar", "sofar"),
        _topic_both(cs, d, "sofar", field_order, quiet),
        _votes_card(cs, d, "sofar"),
        *_only_votes(cs, d, "sofar"),
        _closest(regular, d, "sofar", None),
        _pattern(cs, d, digits),
    ]
    return [x for x in cards if x is not None]


def expected_stories_files(folder: Path, by_path: dict[Path, dict], rules: Rules | None = None):
    """Alle stories-<id>.json eines Ordners (Name -> Inhalt), für Tests."""
    rules = rules or load_rules()
    reps = _inputs(folder, by_path, _Out(Findings(), str(folder)))
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    councils = council_slugs()
    return {
        f"stories-{sid}.json": expected_stories(sid, group, rules, councils)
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
    if not isinstance(card, dict):
        return ("?", json_type(card), None)
    return (card.get("type"), card.get("scope"), card.get("council"))


def _card_label(key: tuple) -> str:
    t, s, c = key
    return f"{t}/{s}" + (f"/{c}" if c else "")


def _compare_stack(exp: dict, act: object, path: str, out: _Out, councils: set) -> None:
    if not isinstance(act, dict):
        out.error("stories_stacks", path, "Stapel ist kein Objekt", "object", json_type(act))
        return
    items: list = []
    diff({k: v for k, v in exp.items() if k != "cards"},
         {k: v for k, v in act.items() if k != "cards"}, path, items, councils)  # fmt: skip
    out.diffs("stories_mismatch", items)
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
    out.diffs("stories_mismatch", items)
    out.diffs("stories_order", order)


def _compare(exp: dict, act: dict, out: _Out, councils: set) -> None:
    items: list = []
    diff({k: v for k, v in exp.items() if k != "stacks"},
         {k: v for k, v in act.items() if k != "stacks"}, "", items, councils)  # fmt: skip
    out.diffs("stories_mismatch", items)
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
    derived: Derived, reps: list[Rep], findings: Findings, rules: Rules | None = None
) -> list[str]:
    """Session-Stories eines Ordners prüfen. Gibt die geprüften Dateien zurück."""
    if derived.empty:
        return []
    rules = rules or load_rules()
    councils = council_slugs()
    schema = ExportSchema()
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    expected = {sid: g for sid, g in by_session.items() if has_stories(g)}
    folder = derived.folder
    for sid in sorted(set(expected) - set(derived.stories)):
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
            exp = expected_stories(sid, expected[sid], rules, councils)
        except StoriesInputError as exc:
            out.error("stories_input", "", "combine bricht ab, es dürfte keine Datei geben",
                      expected="keine Datei", actual=str(exc))  # fmt: skip
            out.close()
            continue
        except (KeyError, TypeError, ValueError) as exc:
            out.error("stories_input", "", "Berichte nicht lesbar für die Stories",
                      expected="lesbare Berichte",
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
