"""Testexporte mit wenigen oder keinen Abstimmungen, abgeleitet aus einem echten Sessionsbericht.

Grundlage ist allein `docs/methode.md`: Aus einem Sessionsbericht mit Legislaturachse bleiben
nur die Abstimmungen mit den gewählten IDs. Achse, Zentrum, Seiten, Sitze, ausgeschlossene
Fraktionen und Muster gehören zur Achsengrundlage (Legislatur) und bleiben gleich; alle Anzahlen
des Ausschnitts werden aus den übrigen Abstimmungen neu gezählt, Anteile unter der Mindestzahl
null, ohne Band. Nicht für Exporte mit eigener Achse (`axisBasis` = eigene ID).
"""

from __future__ import annotations

import copy
import statistics
from collections import Counter
from datetime import datetime
from fractions import Fraction
from itertools import combinations
from zoneinfo import ZoneInfo

from checks.config import Rules

SIDES = ("left", "right")


def _half_up(n: int, of: int, digits: int = 4) -> float:
    x = Fraction(n, of) * 10**digits
    return float(Fraction(int(x + Fraction(1, 2)), 10**digits))


def _position(g: dict, min_share: float) -> str:
    present = g["yes"] + g["no"] + g["abstain"]
    if not present:
        return "split"
    ranked = sorted((g["yes"], g["no"], g["abstain"]), reverse=True)
    top = ranked[0]
    if top == ranked[1] or top / present < min_share:
        return "split"
    return {g["yes"]: "yes", g["no"]: "no", g["abstain"]: "abstain"}[top]


def _minority(v: dict) -> float:
    yes, no = v["result"]["yes"], v["result"]["no"]
    return min(yes, no) / (yes + no) if yes + no else 0.0


def _zurich_iso(start: str) -> str:
    """Erste 19 Zeichen von start plus Offset von Europe/Zurich (frühere bei doppelter Ortszeit)."""
    local = datetime.fromisoformat(start[:19]).replace(tzinfo=ZoneInfo("Europe/Zurich"), fold=0)
    return start[:19] + local.strftime("%z")[:3] + ":" + local.strftime("%z")[3:]


def derive_session(rep: dict, keep: list[str], rules: Rules) -> dict:
    """Sessionsbericht mit nur den Abstimmungen keep, Summen nach der Methode angepasst."""
    out = copy.deepcopy(rep)
    keep_set = set(keep)
    votes = [v for v in out["votes"] if v["id"] in keep_set]
    out["votes"] = votes
    if "lastVoteAt" in out:
        # Zeit der letzten Abstimmung aus den behaltenen Abstimmungen (docs/methode.md)
        last = max(votes, key=lambda v: (v["start"], int(v["id"])), default=None)
        out["lastVoteAt"] = _zurich_iso(last["start"]) if last else None
    minimum = rules.min_counted_votes
    counted = [v for v in votes if not v["filtered"]]
    n = len(counted)
    below = n < minimum

    def share(c: int, of: int) -> float | None:
        return None if below or of < minimum or not of else c / of

    def share4(c: int, of: int) -> float | None:
        return None if below or not of else _half_up(c, of)

    groups = [g["code"] for g in out["groups"]]
    side = {g["code"]: g["side"] for g in out["groups"]}
    seats = {g["code"]: g["seats"] for g in out["groups"]}
    coords = {g["code"]: g["axisPosition"] for g in out["groups"]}

    def winners(v: dict, min_share: float | None = None) -> list[str]:
        win = {"accepted": "yes", "rejected": "no"}.get(v["result"]["outcome"])
        res = []
        for g in v["groups"]:
            pos = g["position"] if min_share is None else _position(g, min_share)
            if win and pos == win:
                res.append(g["group"])
        return res

    def cross(w: list[str], definition: str = "main") -> bool:
        left = any(side[g] == "left" for g in w)
        right = any(side[g] == "right" for g in w)
        c = any(side[g] == "center" for g in w)
        if definition == "main":
            return left and right
        if definition == "center_both_sides":
            return (left or c) and (right or c)
        if definition == "center_counts_left":
            return (left or c) and right
        if definition == "center_counts_right":
            return left and (right or c)
        block = set(out["broadCenterBlocks"][definition.removeprefix("broad_")])
        total = sum(seats.values()) or 1
        mid = sum(coords[g] * seats[g] for g in groups) / total
        rest = [g for g in w if g not in block]
        return any(coords[g] < mid for g in rest) and any(coords[g] > mid for g in rest)

    # Sitzungstage und Summen
    days = sorted({v["start"][:10] for v in votes})
    out["sittingDays"] = days
    # lastSittingDay steht nicht in der Methode (types.ts: optional, nur vorläufig); ohne
    # Sitzungstag fehlt es.
    if days and "lastSittingDay" in out:
        out["lastSittingDay"] = days[-1]
    else:
        out.pop("lastSittingDay", None)
    for v in votes:
        v["sittingDay"] = days.index(v["start"][:10]) + 1
    out["totals"] = {"votes": len(votes), "counted": n, "filtered": len(votes) - n}
    out["belowMinimum"] = below
    n_cross = sum(v["coalitionType"] == "cross_camp" for v in counted)
    out["coalitionTypes"] = [
        {"type": "cross_camp", "count": n_cross, "share": share4(n_cross, n)},
        {"type": "one_camp", "count": n - n_cross, "share": share4(n - n_cross, n)},
    ]
    defs = list(out["alternativeDefinitions"])
    out["alternativeDefinitions"] = {}
    for d in defs if n else []:
        c = sum(cross(winners(v), d) for v in counted)
        out["alternativeDefinitions"][d] = {"count": c, "share": share(c, n)}
    by_type: dict[str, dict] = {}
    for v in counted:
        e = by_type.setdefault(v["voteType"], {"votes": 0, "cross": 0})
        e["votes"] += 1
        e["cross"] += v["coalitionType"] == "cross_camp"
    for e in by_type.values():
        e["share"] = share4(e["cross"], e["votes"]) if e["votes"] >= minimum else None
    out["byVoteType"] = by_type
    with_business = Counter(v["businessId"] for v in counted if v["businessId"] is not None)
    without_business = sum(v["businessId"] is None for v in counted)
    out["perBusinessEqual"] = (
        None
        if not n
        else {
            "businesses": len(with_business),
            "share": None,
            "votesWithoutBusiness": without_business,
        }
    )

    sens = {}
    for key in out["sensitivity"]:
        t = float(key)
        kept = [v for v in votes if v["result"]["outcome"] != "undetermined" and _minority(v) >= t]
        entry: dict = {"votes": len(kept)}
        sens[key] = entry
        if not kept:
            continue
        c = sum(cross(winners(v)) for v in kept)
        entry["main"] = {"count": c, "share": share(c, len(kept))}
        for d in defs:
            c = sum(cross(winners(v), d) for v in kept)
            entry[d] = {"count": c, "share": share(c, len(kept))}
    out["sensitivity"] = sens
    out["sideShareSensitivity"] = {
        key: {
            "votes": n,
            "main": {
                "count": (c := sum(cross(winners(v, float(key))) for v in counted)),
                "share": share(c, n),
            },
        }
        for key in out["sideShareSensitivity"]
    }

    coalitions: dict[tuple, dict] = {}
    for v in counted:
        gv = {g["group"]: g for g in v["groups"]}
        maj = [g for g in groups if gv[g]["inMajority"] is True]
        mino = [g for g in groups if gv[g]["inMajority"] is False]
        split = [g for g in groups if gv[g]["inMajority"] is None]
        e = coalitions.setdefault(
            (tuple(maj), tuple(mino), tuple(split)),
            {"majority": maj, "minority": mino, "split": split,
             "type": v["coalitionType"], "count": 0, "voteIds": []},
        )  # fmt: skip
        e["count"] += 1
        e["voteIds"].append(v["id"])
    for e in coalitions.values():
        e["share"] = share4(e["count"], n)
    out["coalitions"] = sorted(coalitions.values(), key=lambda e: -e["count"])

    def pos(v: dict, g: str) -> str:
        return next(x["position"] for x in v["groups"] if x["group"] == g)

    matrix = []
    for a, b in combinations(groups, 2):
        both = [v for v in counted if pos(v, a) != "split" and pos(v, b) != "split"]
        same = sum(pos(v, a) == pos(v, b) for v in both)
        matrix.append({"a": a, "b": b, "share": share4(same, len(both)), "n": len(both)})
    out["agreementMatrix"] = matrix

    def gv(v: dict, g: str) -> dict:
        return next(x for x in v["groups"] if x["group"] == g)

    cohesion = []
    for g in groups:
        values = [gv(v, g)["agreementIndex"] for v in counted]
        present = [x for x in values if x is not None]
        cohesion.append(
            {"group": g, "median": statistics.median(present) if present else None,
             "values": values}
        )  # fmt: skip
    out["cohesion"] = cohesion
    out["majorityShare"] = [
        {"group": g, "count": (c := sum(gv(v, g)["inMajority"] is True for v in counted)),
         "share": share4(c, n), "of": n}
        for g in groups
    ]  # fmt: skip
    unity = []
    for g in groups:
        u = Counter()
        for v in counted:
            x = gv(v, g)
            present = x["yes"] + x["no"] + x["abstain"]
            if not present:
                u["notPresent"] += 1
            elif x["position"] == "split":
                u["split"] += 1
            elif max(x["yes"], x["no"], x["abstain"]) == present:
                u["unanimous"] += 1
            else:
                u["deviations"] += 1
        unity.append({"group": g, **{k: u[k] for k in
                      ("unanimous", "deviations", "split", "notPresent")}, "of": n})  # fmt: skip
    out["unity"] = unity
    out["groupCombinations"] = [
        {"groups": list(combo), "seats": sum(seats[g] for g in combo),
         "together": sum(all(g in winners(v) for g in combo) for v in counted)}
        for k in range(2, len(groups) + 1)
        for combo in combinations(groups, k)
    ]  # fmt: skip

    # Beispielabstimmung: jüngste Gesamt- oder Schlussabstimmung der häufigsten Konstellation
    out["exampleVote"] = None
    tops = [e for e in out["coalitions"] if e["majority"]]
    if tops:
        best_n = max(e["count"] for e in tops)
        cands = [e for e in tops if e["count"] == best_n]
        by_id = {v["id"]: v for v in counted}
        latest = {id(e): max(by_id[i]["start"] for i in e["voteIds"]) for e in cands}
        cands.sort(key=lambda e: latest[id(e)], reverse=True)
        best = cands[0]
        matching = sorted(
            (by_id[i] for i in best["voteIds"]), key=lambda v: (v["start"], int(v["id"]))
        )
        rule = rules.example_vote or {}
        preferred = [v for v in matching if v["voteType"] in rule.get("vote_types", [])]
        chosen = (preferred or matching)[-1]
        out["exampleVote"] = {
            "voteId": chosen["id"], "sessionId": out["id"], "majority": best["majority"],
            "minority": best["minority"], "split": best["split"], "count": best_n,
            "fallback": not preferred,
            "tiedWith": [{"majority": e["majority"], "minority": e["minority"],
                          "split": e["split"]} for e in cands[1:]],
        }  # fmt: skip

    # Geschäfte und Themenfelder
    voted = {v["businessId"] for v in votes if v["businessId"] is not None}
    out["businesses"] = {k: b for k, b in out["businesses"].items() if int(k) in voted}
    by_business = Counter(v["businessId"] for v in counted if v["businessId"] is not None)
    stats = []
    for f in out["topicFieldStats"]:
        items = [
            {"businessId": int(k), "counted": by_business.get(int(k), 0)}
            for k, b in sorted(out["businesses"].items(), key=lambda kv: int(kv[0]))
            if f["id"] in (b.get("topicFields") or [])
        ]
        counted_f = sum(i["counted"] for i in items)
        stats.append(
            {"id": f["id"], "businesses": len(items), "counted": counted_f, "byBusiness": items}
        )
    out["topicFieldStats"] = stats

    # Seite der Mehrheit
    total = {s: sum(seats[g] for g in groups if side[g] == s) for s in SIDES}
    tally = Counter()
    for v in counted:
        maj = set(winners(v))
        lft, rgt = (sum(seats[g] for g in groups if side[g] == s and g in maj) for s in SIDES)
        a, b = lft * total["right"], rgt * total["left"]
        tally["left" if a > b else "right" if b > a else "even"] += 1
    ms = out["majoritySide"]
    out["majoritySide"] = {
        "counted": n,
        "left": {"groups": ms["left"]["groups"], "count": tally["left"],
                 "share": share4(tally["left"], n)},
        "right": {"groups": ms["right"]["groups"], "count": tally["right"],
                  "share": share4(tally["right"], n)},
        "even": {"count": tally["even"], "share": share4(tally["even"], n)},
    }  # fmt: skip

    # Muster: dieselben der Legislatur, Anzahlen aus votes[].pattern
    p = out["patterns"]
    per = [sum(v["pattern"] == i for v in counted) for i in range(len(p["items"]))]
    for item, c in zip(p["items"], per, strict=True):
        item["count"] = c
        item["share"] = share4(c, n)
        item["scale"] = None
    rest = Counter(
        frozenset(g for g in groups if gv(v, g)["inMajority"] is True)
        for v in counted
        if v["pattern"] is None
    )
    p["other"] = {"count": sum(rest.values()), "combinations": len(rest),
                  "maxCount": max(rest.values(), default=0)}  # fmt: skip
    p["coverage"] = {"count": sum(per), "share": share4(sum(per), n), "scale": None}
    p["perBusinessEqual"] = {
        "businesses": len(with_business),
        "votesWithoutBusiness": without_business,
        "patterns": [None] * len(per),
        "coverage": None,
    }
    out["crossCampScale"] = None
    ranked = sorted((i for i, c in enumerate(per) if c > 0), key=lambda i: (-per[i], i))
    if ranked:
        first = ranked[0]
        second = ranked[1] if len(ranked) > 1 else None
        out["headline"] = {
            "first": first,
            "second": second,
            "close": None,
            "tie": second is not None and per[first] == per[second],
            "tiedWith": [i for i in ranked[1:] if per[i] == per[first]],
            "coverage": None
            if second is None
            else {"count": per[first] + per[second], "share": None},
        }
    else:
        out["headline"] = None
    if by_business:
        best = max(by_business.values())
        tied = sorted(b for b, c in by_business.items() if c == best)
        out["topBusiness"] = {"businessId": tied[0], "counted": best, "tiedWith": tied[1:]}
    else:
        out["topBusiness"] = None
    return out
