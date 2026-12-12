"""Session-Stories (monitor combine, export/stories.py, methode.md «Session-Stories»)."""

import json

from pipeline.export.combine import combine, write_combined
from pipeline.export.stories import combine_stories

TITLE = {"de": "Wintersession 2026", "fr": "Session d'hiver 2026", "it": "Sessione invernale 2026"}
FIELDS = [
    {"id": "social", "label": {"de": "Sozialstaat"}},
    {"id": "health", "label": {"de": "Gesundheit"}},
    {"id": "finance", "label": {"de": "Finanzen"}},
]
# Reihenfolge im Bericht absichtlich nicht die Anzeigefolge
GROUPS = {"nr": [("S", 40), ("G", 20), ("V", 60)], "sr": [("S", 8), ("M-E", 15), ("V", 7)]}
SEATS = {"nr": 200, "sr": 46}
DISPLAY = ["G", "S", "GL", "M-E", "RL", "V"]


def _vote(vid, bid, start, yes, no, *, council="nr", vote_type="detail", filtered=False,
          groups=None, pattern=0):  # fmt: skip
    """groups: Code -> (Ja, Nein); Position aus der Mehrheit der Stimmen."""
    codes = [g for g, _ in GROUPS[council]]
    groups = groups or {codes[0]: (yes, 0), codes[-1]: (0, no)}
    outcome = "accepted" if yes > no else "rejected"
    win = "yes" if yes > no else "no"
    gs = []
    for code in codes:
        y, n = groups.get(code, (0, 0))
        pos = "yes" if y > n else "no" if n > y else "split"
        gs.append(
            {
                "group": code,
                "yes": y,
                "no": n,
                "abstain": 0,
                "absent": 0,
                "position": pos,
                "inMajority": pos == win,
            }  # fmt: skip
        )
    return {
        "id": str(vid),
        "businessId": bid,
        "subject": {"de": f"Antrag {vid}"},
        "start": start,
        "voteType": vote_type,
        "result": {
            "yes": yes,
            "no": no,
            "abstain": 0,
            "absent": 0,
            "president": 1,
            "outcome": outcome,
            "qualifiedMajority": False,
        },  # fmt: skip
        "groups": gs,
        "filtered": filtered,
        "pattern": None if filtered else pattern,
        "draft": {"number": "1", "title": {"de": "Erlass"}},
        "meaningYes": {"de": "Antrag einer Kommission"},
        "meaningNo": {"de": "Antrag einer Minderheit"},
    }


def _report(council, votes, days, fields_by_business, *, patterns=None, min_votes=30):
    return {
        "id": f"{council}-5216",
        "kind": "session",
        "council": council.upper(),
        "title": TITLE,
        "legislature": 52,
        "sessionType": "1861001",
        "start": "2026-11-30",
        "end": "2026-12-18",
        "status": "provisional",
        "sittingDays": days,
        "source": {
            "name": "Parlamentsdienste",
            "downloadedAt": "2026-12-12T12:00:00+00:00",
            "rulesVersion": "0.13.0",
        },  # fmt: skip
        "groups": [
            {"code": c, "abbr": {"de": c}, "name": {"de": c}, "seats": s}
            for c, s in GROUPS[council]
        ],
        "displayOrder": DISPLAY,
        "excludedGroups": [],
        "councilSeats": {"total": SEATS[council]},
        "votes": votes,
        "businesses": {
            str(b): {
                "id": b,
                "number": f"26.{b:03d}",
                "title": {"de": f"Geschäft {b}"},
                "topicFields": f,
            }  # fmt: skip
            for b, f in fields_by_business.items()
        },
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "minVotes": min_votes,
        "patterns": patterns or {"items": []},
        "totals": {"votes": len(votes), "counted": sum(not v["filtered"] for v in votes)},
        "belowMinimum": True,
        "headline": None,
        "topBusiness": None,
    }


def _many(prefix, bid, day, n, *, council="nr", start_id=0):
    """n gezählte Abstimmungen mit 120:80 (NR) bzw. 30:10 (SR)."""
    yes, no = (120, 80) if council == "nr" else (30, 10)
    return [
        _vote(start_id + i, bid, f"{day}T{prefix}:{i:02d}:00", yes, no, council=council)
        for i in range(n)
    ]


def _cards(stack):
    return [(c["type"], c["scope"], c.get("council")) for c in stack["cards"]]


def _stack(doc, sid):
    return next(s for s in doc["stacks"] if s["id"] == sid)


def test_regular_day_order_and_alternation():
    """Beide Räte tagen normal: Reihenfolge der Karten, Knappste aus dem anderen Rat als die
    Gesamtabstimmung, auch wenn der Rat der Gesamtabstimmung knapper abstimmte."""
    day = "2026-12-10"
    nr = _many("09", 1, day, 6) + [_vote(50, 1, f"{day}T10:00:00", 101, 99)]
    sr = _many("08", 2, day, 5, council="sr", start_id=100) + [
        _vote(
            200,
            3,
            f"{day}T11:00:00",
            21,
            20,
            council="sr",
            vote_type="overall",
            groups={"S": (8, 0), "M-E": (13, 2), "V": (0, 7)},
        ),  # fmt: skip
    ]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [day], {1: ["health", "finance"]}),
            "sr": _report("sr", sr, [day], {2: ["social", "finance"], 3: ["finance"]}),
        },
    )
    s = _stack(doc, day)
    assert _cards(s) == [
        ("overview", "day", None),
        ("topics", "day", None),
        ("topicBoth", "day", None),
        ("votes", "day", None),
        ("closest", "day", "nr"),
        ("overallVote", "day", "sr"),
        ("pattern", "sofar", None),
    ]
    topics, both, votes, closest, overall = s["cards"][1:6]
    assert topics["councils"] == {"nr": ["health", "finance"], "sr": ["social", "finance"]}
    assert both["field"] == "finance" and both["councils"] == {"nr": 1, "sr": 2}
    assert votes["councils"]["sr"]["perBusiness"] == [
        {"businessId": 2, "votes": 5},
        {"businessId": 3, "votes": 1},
    ]
    assert closest["vote"]["id"] == "50"
    assert overall["vote"]["against"] == ["V"]
    # Fraktionen in der festen Folge, nur ausgewertete
    assert [g["group"] for g in overall["vote"]["groups"]] == ["S", "M-E", "V"]
    assert [g["group"] for g in closest["vote"]["groups"]] == ["G", "S", "V"]
    assert [s["id"] for s in doc["stacks"]] == [day, "sofar"]


def test_topic_both_tie_takes_first_field():
    day = "2026-12-10"
    nr = _many("09", 1, day, 5)
    sr = _many("09", 2, day, 5, council="sr")
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [day], {1: ["finance", "health"]}),
            "sr": _report("sr", sr, [day], {2: ["health", "finance"]}),
        },
    )
    both = next(c for c in _stack(doc, day)["cards"] if c["type"] == "topicBoth")
    assert both["field"] == "health"  # gleich viele Geschäfte: erstes in topicFields


def test_quiet_council_only_vote_and_topics_so_far():
    """NR mit genau einer gezählten Abstimmung: Einzige Abstimmung statt Anzahlkarte, kein
    gemeinsames Thema, Themen bisher für den NR, Knappste aus dem SR."""
    d1, d2 = "2026-12-07", "2026-12-08"
    nr = _many("09", 1, d1, 8) + [_vote(90, 2, f"{d2}T09:00:00", 125, 65)]
    nr.append(_vote(91, 2, f"{d2}T09:30:00", 190, 2, filtered=True))
    sr = _many("09", 3, d2, 6, council="sr") + [_vote(300, 3, f"{d2}T12:00:00", 22, 21,
                                                      council="sr")]  # fmt: skip
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2], {1: ["social"], 2: ["finance"]}),
            "sr": _report("sr", sr, [d2], {3: ["finance"]}),
        },
    )
    s = _stack(doc, d2)
    assert _cards(s) == [
        ("overview", "day", None),
        ("topics", "day", None),
        ("onlyVote", "day", "nr"),
        ("closest", "day", "sr"),
        ("topics", "sofar", None),
        ("pattern", "sofar", None),
    ]
    assert s["cards"][2]["vote"]["id"] == "90"
    assert s["cards"][3]["vote"]["id"] == "300"
    assert s["cards"][4]["councils"] == {"nr": ["social", "finance"]}
    assert s["cards"][0]["sittingDay"] == 2


def test_council_without_sitting_and_fill():
    """SR tagt nicht: im Überblick ohne Sitzung, fehlt in Anzahl und Themen; unter drei
    Tageskarten wird mit Themen bisher aufgefüllt (alle Räte mit gezählten Abstimmungen)."""
    d1, d2 = "2026-12-03", "2026-12-07"
    nr = _many("09", 1, d1, 3) + _many("10", 2, d2, 3, start_id=10)
    sr = _many("09", 3, d1, 6, council="sr", start_id=100)
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2], {1: ["social"], 2: ["health"]}),
            "sr": _report("sr", sr, [d1], {3: ["finance"]}),
        },
    )
    s = _stack(doc, d2)
    assert s["cards"][0]["councils"] == {"nr": {"sitting": True}, "sr": {"sitting": False}}
    assert s["cards"][0]["week"] == 2 and s["cards"][0]["weeks"] == 3
    assert _cards(s) == [
        ("overview", "day", None),
        ("topics", "day", None),
        ("votes", "day", None),
        ("topics", "sofar", None),
        ("pattern", "sofar", None),
    ]
    assert list(s["cards"][2]["councils"]) == ["nr"]
    assert s["cards"][3]["councils"] == {"nr": ["social", "health"], "sr": ["finance"]}
    # Woche 1 am Donnerstag der ersten Woche
    assert _stack(doc, d1)["cards"][0]["week"] == 1


def test_group_sums_differ_from_result():
    """Eine Ja-Stimme ohne ausgewertete Fraktion: Kennzeichen, nur Anzahl der Sitze."""
    day = "2026-12-08"
    sr = _many("09", 1, day, 5, council="sr") + [
        _vote(
            9,
            1,
            f"{day}T12:00:00",
            22,
            21,
            council="sr",
            groups={"S": (8, 0), "M-E": (13, 14), "V": (0, 7)},
        ),  # fmt: skip
    ]
    doc = combine_stories(5216, {"sr": _report("sr", sr, [day], {1: ["finance"]})})
    closest = next(c for c in _stack(doc, day)["cards"] if c["type"] == "closest")
    v = closest["vote"]
    assert v["groupSumsMatch"] is False
    assert sum(g["yes"] for g in v["groups"]) == 21 and v["result"]["yes"] == 22
    assert v["seatsWithoutGroup"] == 1
    assert "meaningYes" not in json.dumps(doc) and "Minderheit" not in json.dumps(doc)


def test_closest_tie_takes_earlier_vote():
    day = "2026-12-10"
    nr = _many("09", 1, day, 4) + [
        _vote(70, 1, f"{day}T15:00:00", 100, 90),
        _vote(60, 1, f"{day}T14:00:00", 50, 45),  # gleicher Abstand relativ (10/190 = 5/95)
    ]
    doc = combine_stories(5216, {"nr": _report("nr", nr, [day], {1: []})})
    closest = next(c for c in _stack(doc, day)["cards"] if c["type"] == "closest")
    assert closest["vote"]["id"] == "60"


def _patterns():
    band = {"min": 0.2, "max": 0.4, "median": 0.3, "sessions": ["nr-5214", "nr-5215"],
            "basis": "legislature", "position": "within"}  # fmt: skip
    return {
        "items": [
            {"index": 0, "majority": ["S", "G"], "others": ["V"], "scale": band},
            {"index": 1, "majority": ["V"], "others": ["G", "S"], "scale": band},
        ]
    }


def test_pattern_so_far_minimum_tie_and_band():
    d1, d2 = "2026-12-01", "2026-12-02"
    nr = [_vote(i, 1, f"{d1}T09:{i:02d}:00", 120, 80, pattern=i % 2) for i in range(4)] + [
        _vote(100 + i, 1, f"{d2}T09:{i:02d}:00", 120, 80, pattern=1) for i in range(6)
    ]
    doc = combine_stories(
        5216,
        {"nr": _report("nr", nr, [d1, d2], {1: []}, patterns=_patterns(), min_votes=10)},
    )
    early = next(c for c in _stack(doc, d1)["cards"] if c["type"] == "pattern")["councils"]["nr"]
    assert early["counted"] == 4 and early["belowMinimum"] is True
    assert early["top"]["index"] == 0 and early["top"]["tie"] is True
    assert early["top"]["share"] is None and early["top"]["scale"] is None
    late = next(c for c in _stack(doc, d2)["cards"] if c["type"] == "pattern")["councils"]["nr"]
    assert late["top"]["index"] == 1 and late["top"]["count"] == 8
    assert late["top"]["share"] == 0.8
    assert late["top"]["scale"]["value"] == 0.8 and late["top"]["scale"]["position"] == "above"
    assert late["top"]["scale"]["sessions"] == 2


def test_sofar_stack_cards():
    day = "2026-12-10"
    nr = _many("09", 1, day, 6)
    sr = _many("09", 2, day, 6, council="sr") + [
        _vote(9, 2, f"{day}T12:00:00", 30, 12, council="sr", vote_type="overall"),
    ]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [day], {1: ["finance"]}),
            "sr": _report("sr", sr, [day], {2: ["finance"]}),
        },
    )
    s = _stack(doc, "sofar")
    assert s["date"] == day
    assert [t for t, _, _ in _cards(s)] == [
        "overview", "topics", "topicBoth", "votes", "closest", "pattern"
    ]  # fmt: skip
    assert all(sc == "sofar" for _, sc, _ in _cards(s))


def test_written_deterministic_and_old_removed(tmp_path):
    day = "2026-12-10"
    nr = _report("nr", _many("09", 1, day, 5), [day], {1: ["finance"]})
    (tmp_path / "nr-5216.json").write_text(json.dumps(nr), encoding="utf-8")
    (tmp_path / "stories-5100.json").write_text("{}", encoding="utf-8")
    (tmp_path / "stories-notes.json").write_text("{}", encoding="utf-8")
    write_combined(tmp_path)
    first = (tmp_path / "stories-5216.json").read_bytes()
    assert not (tmp_path / "stories-5100.json").exists()
    assert (tmp_path / "stories-notes.json").exists()
    write_combined(tmp_path)
    assert (tmp_path / "stories-5216.json").read_bytes() == first
    doc = json.loads(first)
    assert doc["kind"] == "stories" and doc["rules"]["quietBelow"] == 5
    assert doc["councils"]["nr"]["seats"]["other"] == 80


def test_no_stories_without_sitting_days(tmp_path):
    day = "2026-12-10"
    nr = _report("nr", _many("09", 1, day, 5), [day], {1: []})
    del nr["sittingDays"]
    (tmp_path / "nr-5216.json").write_text(json.dumps(nr), encoding="utf-8")
    assert "stories-5216.json" not in combine(tmp_path)
