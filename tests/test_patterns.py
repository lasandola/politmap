"""Muster und Massstab (Vision PR 1, pipeline/export/patterns.py)."""

from pipeline.config import load_rules
from pipeline.export.patterns import (
    add_patterns,
    per_session,
    ranking_change,
    top_patterns,
    values,
)

ORDER = ["G", "S", "GL", "M-E", "RL", "V"]
A = ["G", "S", "GL", "M-E", "RL"]  # gegen V
B = ["GL", "M-E", "RL", "V"]  # gegen G, S
C = ["M-E", "RL", "V"]
D = ["G", "S", "GL", "M-E"]
E = ["S", "G", "V"]


def report(
    rid: str,
    counts: dict[tuple, int],
    *,
    status: str = "final",
    start: str = "2024-03-01",
    end: str = "2024-03-20",
    session_type: str = "1861001",
    below: bool = False,
    businesses: dict[str, int] | None = None,
) -> dict:
    """Bericht wie aus build_report: coalitions mit voteIds, votes mit businessId."""
    coalitions, votes, vid = [], [], 0
    for majority, n in counts.items():
        ids = []
        for _ in range(n):
            vid += 1
            ids.append(f"{rid}-{vid}")
        coalitions.append(
            {
                "majority": list(majority),
                "minority": [],
                "split": [],
                "type": "one_camp" if set(majority) in ({*C}, {*D}) else "cross_camp",
                "count": n,
                "voteIds": ids,
            }
        )
        votes += [{"id": i, "filtered": False, "businessId": None} for i in ids]
    # Geschäfte der Reihe nach zuweisen
    i = 0
    for bid, n in (businesses or {}).items():
        for v in votes[i : i + n]:
            v["businessId"] = int(bid)
        i += n
    votes.append({"id": f"{rid}-f", "filtered": True, "businessId": 1})
    counted = sum(counts.values())
    cross = sum(c["count"] for c in coalitions if c["type"] == "cross_camp")
    return {
        "id": rid,
        "kind": "session",
        "status": status,
        "start": start,
        "end": end,
        "sessionType": session_type,
        "displayOrder": ORDER,
        "groups": [{"code": g} for g in ORDER],
        "totals": {"counted": counted},
        "belowMinimum": below,
        "coalitionTypes": [
            {"type": "cross_camp", "count": cross},
            {"type": "one_camp", "count": counted - cross},
        ],
        "coalitions": coalitions,
        "votes": votes,
    }


def test_top_patterns_by_count_then_fixed_order():
    r = report("x", {tuple(C): 5, tuple(A): 5, tuple(B): 7, tuple(E): 1})
    pats = top_patterns(r, 3)
    # B zuerst (7), dann A vor C: A beginnt mit G (Position 0), C mit M-E (3)
    assert pats == [frozenset(B), frozenset(A), frozenset(C)]


def test_add_patterns_counts_other_coverage_and_votes():
    rules = load_rules()
    r = report("nr-5216", {tuple(A): 38, tuple(B): 33, tuple(C): 36, tuple(D): 22, tuple(E): 11})
    pats = [frozenset(A), frozenset(B), frozenset(C), frozenset(D)]
    add_patterns(r, pats, "nr-leg52", rules)
    p = r["patterns"]
    assert [i["count"] for i in p["items"]] == [38, 33, 36, 22]
    assert p["items"][0]["majority"] == A and p["items"][0]["others"] == ["V"]
    assert p["items"][1]["others"] == ["G", "S"]
    assert p["items"][2]["type"] == "one_camp"
    assert p["items"][0]["share"] == 0.2714
    assert p["other"] == {"count": 11, "combinations": 1, "maxCount": 11}
    assert p["coverage"]["count"] == 129 and p["coverage"]["share"] == 0.9214
    assert p["items"][0]["scale"] is None  # ohne Pool kein Band
    assert r["headline"] == {
        "first": 0,
        "second": 2,
        "close": True,
        "tie": False,
        "tiedWith": [],
        "coverage": {"count": 74, "share": 0.5286},  # 74 / 140
    }  # 38 - 36 = 2 <= 4.2
    by_id = {v["id"]: v.get("pattern") for v in r["votes"]}
    assert by_id["nr-5216-1"] == 0
    assert by_id["nr-5216-f"] is None  # gefiltert
    assert list(by_id.values()).count(None) == 12  # 11 übrige + 1 gefiltert


def test_headline_close_exact_boundary():
    rules = load_rules()  # close_within 0.03
    pats = [frozenset(A), frozenset(B)]
    # 100 gezählt: Abstand 3 ist knapp (≤ 3), Abstand 4 nicht
    r = report("a", {tuple(A): 40, tuple(B): 37, tuple(E): 23})
    assert add_patterns(r, pats, "b", rules)["headline"]["close"] is True
    r = report("a", {tuple(A): 40, tuple(B): 36, tuple(E): 24})
    assert add_patterns(r, pats, "b", rules)["headline"]["close"] is False
    # unter der Mindestzahl: nur Anzahlen, close null
    r = report("a", {tuple(A): 5, tuple(B): 4}, below=True)
    out = add_patterns(r, pats, "b", rules)
    assert out["headline"] == {
        "first": 0,
        "second": 1,
        "close": None,
        "tie": False,
        "tiedWith": [],
        "coverage": {"count": 9, "share": None},  # unter der Mindestzahl nur die Anzahl
    }
    # Gleichstand unter der Mindestzahl (SR Winter 2026: zwei Muster mit je 9)
    r = report("a", {tuple(A): 4, tuple(B): 9, tuple(C): 9}, below=True)
    pats3 = [frozenset(A), frozenset(B), frozenset(C)]
    assert add_patterns(r, pats3, "b", rules)["headline"] == {
        "first": 1,
        "second": 2,
        "close": None,
        "tie": True,
        "tiedWith": [2],
        "coverage": {"count": 18, "share": None},
    }
    # drei gleichauf (kurze SR-Session, 9/9/9): alle weiteren nach Rang
    r = report("a", {tuple(A): 9, tuple(B): 9, tuple(C): 9}, below=True)
    out3 = add_patterns(r, pats3, "b", rules)["headline"]
    assert (out3["first"], out3["second"], out3["tiedWith"]) == (0, 1, [1, 2])
    # tiedWith zählt nicht mit: nur first und second, wie die Schlagzeile sie nennt
    assert out3["coverage"] == {"count": 18, "share": None}
    assert out["patterns"]["items"][0]["share"] is None
    # nur ein Muster mit Abstimmungen
    r = report("a", {tuple(A): 5})
    assert add_patterns(r, pats, "b", rules)["headline"] == {
        "first": 0,
        "second": None,
        "close": None,
        "tie": False,
        "tiedWith": [],
        "coverage": None,
    }


def test_headline_coverage_share_and_rounding():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B), frozenset(C)]
    # drei gleichauf über der Mindestzahl: nur die zwei genannten, 2/3 auf 4 Stellen
    r = report("a", {tuple(A): 20, tuple(B): 20, tuple(C): 20})
    h = add_patterns(r, pats, "b", rules)["headline"]
    assert h["tiedWith"] == [1, 2]
    assert h["coverage"] == {"count": 40, "share": 0.6667}
    # kaufmännisch auf 4 Stellen: 25 / 160 = 0.15625 -> 0.1563
    r = report("a", {tuple(A): 15, tuple(B): 10, tuple(E): 135})
    h = add_patterns(r, pats, "b", rules)["headline"]
    assert h["coverage"] == {"count": 25, "share": 0.1563}


def _pool(pats, rules):
    sessions = [
        report("s1", {tuple(A): 50, tuple(B): 50}, start="2024-01-01", end="2024-01-20"),
        report("s2", {tuple(A): 60, tuple(B): 40}, start="2024-03-01", end="2024-03-20"),
        report(
            "s3",
            {tuple(A): 70, tuple(B): 30},
            start="2024-04-01",
            end="2024-04-03",
            session_type="1861003",
        ),
        report(
            "s4", {tuple(A): 10, tuple(B): 10}, start="2024-05-01", end="2024-05-20", below=True
        ),
        report("s5", {tuple(A): 90, tuple(B): 10}, start="2024-09-01", end="2024-09-20"),
    ]
    return sessions, [values(r, pats) for r in sessions]


def test_scale_only_earlier_with_special_sessions_and_inclusive_bounds():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    _, pool = _pool(pats, rules)
    # Session nach s3, vor s5: Band aus s1, s2, s3 (Sondersession zählt, s4 unter Minimum)
    cur = report(
        "s6",
        {tuple(A): 70, tuple(B): 30},
        status="provisional",
        start="2024-06-01",
        end="2024-06-20",
    )
    add_patterns(cur, pats, "leg", rules, pool)
    sc = cur["patterns"]["items"][0]["scale"]
    assert sc["sessions"] == ["s1", "s2", "s3"]
    assert (sc["min"], sc["max"], sc["median"]) == (0.5, 0.7, 0.6)
    assert sc["basis"] == "legislature"
    assert sc["value"] == 0.7 and sc["position"] == "within"  # Grenze eingeschlossen
    # höher als jede: 71 %
    cur = report("s6", {tuple(A): 71, tuple(B): 29}, start="2024-06-01", end="2024-06-20")
    add_patterns(cur, pats, "leg", rules, pool)
    assert cur["patterns"]["items"][0]["scale"]["position"] == "above"
    assert cur["patterns"]["items"][1]["scale"]["position"] == "below"


def test_scale_rounding_decides_position():
    """69,6 % wird als 70 % gezeigt und liegt damit im Band bis 70 % (Supervision BR5)."""
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    _, pool = _pool(pats, rules)
    cur = report("s6", {tuple(A): 696, tuple(B): 304}, start="2024-06-01", end="2024-06-20")
    add_patterns(cur, pats, "leg", rules, pool)
    sc = cur["patterns"]["items"][0]["scale"]
    assert sc["value"] == 0.7 and sc["position"] == "within"
    cur = report("s6", {tuple(A): 705, tuple(B): 295}, start="2024-06-01", end="2024-06-20")
    add_patterns(cur, pats, "leg", rules, pool)
    assert cur["patterns"]["items"][0]["scale"]["value"] == 0.71  # 70,5 % aufgerundet
    assert cur["patterns"]["items"][0]["scale"]["position"] == "above"


def test_scale_needs_three_earlier_sessions_else_previous_legislature():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    _, pool = _pool(pats, rules)
    early = report("s2", {tuple(A): 60, tuple(B): 40}, start="2024-03-01", end="2024-03-20")
    add_patterns(early, pats, "leg", rules, pool)
    assert early["crossCampScale"] is None  # nur s1 davor
    prev = [
        values(report(f"p{i}", {tuple(A): 40 + i, tuple(B): 60 - i}, end="2023-09-01"), pats)
        for i in range(3)
    ]
    add_patterns(early, pats, "leg", rules, pool, prev)
    assert early["patterns"]["items"][0]["scale"]["basis"] == "previous_legislature"
    assert early["patterns"]["items"][0]["scale"]["sessions"] == ["p0", "p1", "p2"]


def test_no_scale_below_minimum():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    _, pool = _pool(pats, rules)
    cur = report("s6", {tuple(A): 7, tuple(B): 3}, start="2024-06-01", below=True)
    add_patterns(cur, pats, "leg", rules, pool)
    assert cur["patterns"]["items"][0]["scale"] is None
    assert cur["patterns"]["coverage"]["scale"] is None


def test_legislature_span_without_position_and_per_session():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    _, pool = _pool(pats, rules)
    leg = report("leg", {tuple(A): 280, tuple(B): 140}, status="provisional")
    add_patterns(leg, pats, "leg", rules, pool, span=True)
    sc = leg["patterns"]["items"][0]["scale"]
    assert sc["sessions"] == ["s1", "s2", "s3", "s5"]  # alle abgeschlossenen über Minimum
    assert (sc["min"], sc["max"]) == (0.5, 0.9) and sc["position"] is None
    series = per_session(pool)
    assert [p["sessionId"] for p in series] == ["s1", "s2", "s3", "s4", "s5"]
    assert series[3]["patterns"][0] == {"count": 10, "share": None}  # unter Minimum
    assert series[0]["patterns"][0] == {"count": 50, "share": 0.5}


def test_top_business_and_per_business_equal():
    rules = load_rules()
    pats = [frozenset(A), frozenset(B)]
    r = report("x", {tuple(A): 6, tuple(B): 4}, businesses={"30": 3, "20": 3, "10": 2})
    add_patterns(r, pats, "x", rules)
    assert r["topBusiness"] == {"businessId": 20, "counted": 3, "tiedWith": [30]}
    pbe = r["patterns"]["perBusinessEqual"]
    assert pbe["businesses"] == 3 and pbe["votesWithoutBusiness"] == 2
    assert pbe["patterns"] == [None, None]  # unter 30 Geschäften nur Anzahl
    # 30 Geschäfte mit je einer Abstimmung: gleich gewichtet = Anteil
    r = report("y", {tuple(A): 20, tuple(B): 10}, businesses={str(i): 1 for i in range(30)})
    add_patterns(r, pats, "y", rules)
    assert r["patterns"]["perBusinessEqual"]["patterns"] == [0.6667, 0.3333]
    assert r["patterns"]["perBusinessEqual"]["coverage"] == 1.0


def test_ranking_change():
    old = {"patterns": {"items": [{"majority": A}, {"majority": B}]}}
    new = {"patterns": {"items": [{"majority": B}, {"majority": A}]}}
    assert ranking_change(old, new) == {"before": [A, B], "after": [B, A]}
    assert ranking_change(old, old) is None
    assert ranking_change({}, new) is None  # älterer Export ohne Muster
