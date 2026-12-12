"""Session-Stories: Kartenstapel pro Sitzungstag aus den Sessionsberichten beider Räte.

Regeln: docs/methode.md, Abschnitt «Session-Stories». Teil von `monitor combine`: Die Datei
`stories-<sessionId>.json` liest nur die Sessionsberichte `<rat>-<sessionId>.json` und die
Schwellen aus config/rules.yaml (`stories`, `scale.digits`). Sie enthält pro Karte nur Daten und
einen Kartentyp; die Sätze baut die Website aus festen Vorlagen. Keine Bedeutungstexte
(meaningYes/meaningNo), keine Angaben zu einzelnen Ratsmitgliedern, keine Stimmen von Sitzen
ohne ausgewertete Fraktion. Gleiche Eingabe gibt Byte für Byte dieselbe Ausgabe.
"""

from collections import Counter
from datetime import date, timedelta
from fractions import Fraction

from ..config import load_rules
from .combine import (
    CombineError,
    _business_entry,
    _council_order,
    _field_list,
    _same,
    _source,
    _topic_version,
)
from .patterns import _round

STORIES_PREFIX = "stories-"
SCOPE_DAY = "day"
SCOPE_SOFAR = "sofar"
# Abstimmungstypen der Karte «Gesamt- oder Schlussabstimmung»
OVERALL_TYPES = ("overall", "final")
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
        self.counted = sorted(
            (v for v in votes if not v["filtered"]), key=lambda v: (v["start"], _vid(v))
        )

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


def _topics(cs: list[_Council], day: str, scope: str, field_ids: list[str]) -> dict:
    out = {}
    for c in cs:
        have = {f for v in c.scope(day, scope) for f in c.fields(int(v["businessId"]))}
        fields = [f for f in field_ids if f in have]
        if fields:
            out[c.code] = fields
    return out


def _field_counts(c: _Council, day: str, scope: str, field: str) -> int:
    return len({int(v["businessId"]) for v in c.scope(day, scope)} & _with_field(c, field))


def _with_field(c: _Council, field: str) -> set[int]:
    return {
        int(b)
        for b, e in (c.report.get("businesses") or {}).items()
        if field in (e.get("topicFields") or [])
    }


def _topic_both(cs: list[_Council], day: str, scope: str, field_ids: list[str], quiet: int):
    if len(cs) < 2 or not all(_regular(c, day, scope, quiet) for c in cs):
        return None
    best = None
    for f in field_ids:
        counts = {c.code: _field_counts(c, day, scope, f) for c in cs}
        if all(n >= 1 for n in counts.values()):
            total = sum(counts.values())
            if best is None or total > best[0]:
                best = (total, f, counts)
    if best is None:
        return None
    return {"type": "topicBoth", "scope": scope, "field": best[1], "councils": best[2]}


def _votes_card(cs: list[_Council], day: str, scope: str) -> dict | None:
    sat = [c for c in cs if c.sat(day, scope)]
    if not sat or sum(len(c.scope(day, scope)) for c in sat) == 0:
        return None
    if any(len(c.scope(day, scope)) == 1 for c in sat):
        return None
    councils = {}
    for c in sat:
        votes = c.scope(day, scope)
        per: dict[int, int] = {}
        for v in votes:
            bid = int(v["businessId"])
            per[bid] = per.get(bid, 0) + 1
        councils[c.code] = {
            "votes": len(votes),
            "businesses": len(per),
            "perBusiness": [{"businessId": b, "votes": n} for b, n in per.items()],
        }
    return {"type": "votes", "scope": scope, "councils": councils}


def _overall_card(cs: list[_Council], day: str, quiet: int) -> tuple[dict, str, dict] | None:
    order = _council_order()
    cands = []
    for c in cs:
        if not _regular(c, day, SCOPE_DAY, quiet):
            continue
        for v in c.scope(day, SCOPE_DAY):
            if v.get("voteType") in OVERALL_TYPES and v["result"].get("outcome") in AGAINST:
                shown = _vote(c, v)
                if shown["against"]:
                    cands.append((c, v, shown))
    if not cands:
        return None
    # jüngste: grösstes start, bei gleichem start NR vor SR, dann grössere ID
    c, v, shown = max(cands, key=lambda x: (x[1]["start"], -order.index(x[0].code), _vid(x[1])))
    return {"type": "overallVote", "scope": SCOPE_DAY, "council": c.code, "vote": shown}, c.code, v


def _closest_card(
    cs: list[_Council], day: str, scope: str, quiet: int, avoid: str | None, skip: dict | None
) -> dict | None:
    order = _council_order()
    cands = []
    for c in cs:
        if not _regular(c, day, scope, quiet):
            continue
        for v in c.scope(day, scope):
            if skip is not None and c.code == avoid and v is skip:
                continue
            m = _margin(v)
            if m is not None:
                cands.append((m, v["start"], order.index(c.code), _vid(v), c, v))
    if not cands:
        return None
    other = [x for x in cands if x[4].code != avoid]
    pool = other if avoid is not None and other else cands
    _, _, _, _, c, v = min(pool, key=lambda x: x[:4])
    return {"type": "closest", "scope": scope, "council": c.code, "vote": _vote(c, v)}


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


def _overview(cs: list[_Council], day: str, scope: str, all_days: list[str], start, end) -> dict:
    return {
        "type": "overview",
        "scope": scope,
        "sittingDay": all_days.index(day) + 1,
        "week": _week(day, start),
        "weeks": _week(end, start),
        "councils": {c.code: {"sitting": c.sat(day, scope)} for c in cs},
    }


def _day_stack(cs, day, all_days, start, end, field_ids, rules) -> dict:
    quiet, min_cards, digits = rules
    cards = [_overview(cs, day, SCOPE_DAY, all_days, start, end)]
    day_cards = []
    if topics := _topics(cs, day, SCOPE_DAY, field_ids):
        day_cards.append({"type": "topics", "scope": SCOPE_DAY, "councils": topics})
    if both := _topic_both(cs, day, SCOPE_DAY, field_ids, quiet):
        day_cards.append(both)
    if votes := _votes_card(cs, day, SCOPE_DAY):
        day_cards.append(votes)
    for c in cs:
        only = c.scope(day, SCOPE_DAY)
        if c.sat(day, SCOPE_DAY) and len(only) == 1:
            day_cards.append(
                {
                    "type": "onlyVote",
                    "scope": SCOPE_DAY,
                    "council": c.code,
                    "vote": _vote(c, only[0]),
                }
            )
    overall = _overall_card(cs, day, quiet)
    avoid, skip = (overall[1], overall[2]) if overall else (None, None)
    if closest := _closest_card(cs, day, SCOPE_DAY, quiet, avoid, skip):
        day_cards.append(closest)
    if overall:
        day_cards.append(overall[0])
    cards += day_cards

    fill = len(day_cards) < min_cards
    sofar = _topics(cs, day, SCOPE_SOFAR, field_ids)
    want = [c.code for c in cs if fill or not _regular(c, day, SCOPE_DAY, quiet)]
    sofar = {k: v for k, v in sofar.items() if k in want}
    if sofar:
        cards.append({"type": "topics", "scope": SCOPE_SOFAR, "councils": sofar})
    if pattern := _pattern_card(cs, day, digits):
        cards.append(pattern)
    return {"id": day, "kind": SCOPE_DAY, "date": day, "cards": cards}


def _sofar_stack(cs, day, all_days, start, end, field_ids, rules) -> dict:
    quiet, _, digits = rules
    cards = [_overview(cs, day, SCOPE_SOFAR, all_days, start, end)]
    if topics := _topics(cs, day, SCOPE_SOFAR, field_ids):
        cards.append({"type": "topics", "scope": SCOPE_SOFAR, "councils": topics})
    if both := _topic_both(cs, day, SCOPE_SOFAR, field_ids, quiet):
        cards.append(both)
    if votes := _votes_card(cs, day, SCOPE_SOFAR):
        cards.append(votes)
    for c in cs:
        only = c.scope(day, SCOPE_SOFAR)
        if c.sat(day, SCOPE_SOFAR) and len(only) == 1:
            cards.append(
                {
                    "type": "onlyVote",
                    "scope": SCOPE_SOFAR,
                    "council": c.code,
                    "vote": _vote(c, only[0]),
                }
            )
    if closest := _closest_card(cs, day, SCOPE_SOFAR, quiet, None, None):
        cards.append(closest)
    if pattern := _pattern_card(cs, day, digits):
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


def combine_stories(sid: int, reports: dict[str, dict], rules=None) -> dict | None:
    """Stories einer Session. reports: Rat (klein) -> Sessionsbericht (Rat ohne Bericht fehlt).

    None, wenn ein Bericht keine Sitzungstage oder keine Sitzzahl hat."""
    if not reports or not all(has_stories(r) for r in reports.values()):
        return None
    rules = rules or load_rules()
    st = rules.get("stories")
    params = (int(st["quiet_below"]), int(st["min_day_cards"]), int(rules.get("scale", "digits")))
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
    field_ids = [f["id"] for f in fields]
    all_days = sorted({d for c in cs for d in c.days})

    stacks = [
        _day_stack(cs, d, all_days, start, end, field_ids, params) for d in reversed(all_days)
    ]
    if all_days:
        stacks.append(_sofar_stack(cs, all_days[-1], all_days, start, end, field_ids, params))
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
        "rules": {"quietBelow": params[0], "minDayCards": params[1], "scaleDigits": params[2]},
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
