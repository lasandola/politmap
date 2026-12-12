"""Session-Stories stories-<sessionId>.json (checks/stories.py).

Synthetische Berichte beider Räte. Die erwarteten Werte stehen von Hand nach docs/methode.md,
Unterabschnitt «Session-Stories», nicht aus dem Code. Jeder Befundcode hat eine Mutationsprobe.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_checks_combined import _materialize, _t, _write, write_derived

from checks.combined import load_derived
from checks.config import CONFIG
from checks.export_schema import check_export_schema
from checks.findings import Findings
from checks.stories import check_stories, dump, expected_stories_files, round_half_up
from checks.verify import load_exports, run

RULES = yaml.safe_load((CONFIG / "rules.yaml").read_text(encoding="utf-8"))
SID = 5216
NAME = f"stories-{SID}.json"


def _vote(vid, bid, start, result, groups, vote_type="detail", pattern=None, filtered=False):
    """result = (yes, no, abstain, absent, outcome); groups = (code, yes, no, position, inMaj)."""
    yes, no, abstain, absent, outcome = result
    return {
        "id": str(vid),
        "businessId": bid,
        "business": None,
        "subject": _t(f"Gegenstand {vid}"),
        "start": start,
        "sittingDay": 1,
        "voteType": vote_type,
        "result": {
            "yes": yes,
            "no": no,
            "abstain": abstain,
            "absent": absent,
            "president": 1,
            "outcome": outcome,
            "qualifiedMajority": False,
        },  # fmt: skip
        "groups": [
            {
                "group": g,
                "yes": y,
                "no": n,
                "abstain": 0,
                "absent": 0,
                "position": p,
                "agreementIndex": 1.0,
                "inMajority": m,
            }  # fmt: skip
            for g, y, n, p, m in groups
        ],
        "coalitionType": "one_camp",
        "filtered": filtered,
        "draft": {"number": "1", "title": _t("Erlass 1")},
        "meaningYes": _t("Bedeutung Ja"),
        "meaningNo": _t("Bedeutung Nein"),
        "pattern": None if filtered else pattern,
    }


def _entry(bid: int, fields: list[str]) -> dict:
    return {"id": bid, "number": f"26.{bid}", "title": _t(f"Geschäft {bid}"),
            "type": {"code": "MOTION", "label": _t("Motion")}, "officialTopics": [],
            "topicFields": fields}  # fmt: skip


FIELDS = [{"id": "social", "label": _t("Sozial")}, {"id": "health", "label": _t("Gesundheit")}]
SCALE = {"value": 0.4, "min": 0.2, "max": 0.5, "median": 0.3,
         "sessions": ["nr-5213", "nr-5214", "nr-5215"], "basis": "legislature",
         "position": "within"}  # fmt: skip
NR_G = [("S", 50, 0, "yes", True), ("M", 40, 0, "yes", True), ("V", 0, 60, "no", False)]
SR_G = [("S", 10, 0, "yes", True), ("V", 0, 20, "no", False)]


def _report(council, votes, businesses, groups, display, total, sitting, min_votes, patterns):
    counted = sum(not v["filtered"] for v in votes)
    return {
        "id": f"{council}-{SID}",
        "kind": "session",
        "council": council.upper(),
        "title": _t("Wintersession 2026"),
        "legislature": 52,
        "sessionType": "1861001",
        "start": "2026-11-30",
        "end": "2026-12-18",
        "status": "provisional",
        "sittingDays": sitting,
        "source": {
            "name": "Quelle",
            "downloadedAt": "2026-12-11T10:00:00+00:00",
            "rulesVersion": "0.0.1",
            "snapshot": "s",
        },  # fmt: skip
        "groups": [
            {"code": c, "abbr": _t(c), "name": _t(f"Fraktion {c}"), "seats": s, "axisPosition": 0}
            for c, s in groups
        ],  # fmt: skip
        "displayOrder": display,
        "councilSeats": {"total": total, "absoluteMajority": total // 2 + 1},
        "totals": {"votes": len(votes), "counted": counted, "filtered": len(votes) - counted},
        "minVotes": min_votes,
        "belowMinimum": counted < min_votes,
        "headline": None,
        "patterns": patterns,
        "topBusiness": None,
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "businesses": businesses,
        "votes": votes,
    }


def _reports() -> dict[str, dict]:
    d1, d2, d3 = "2026-11-30T09:0", "2026-12-01T09:00:00", "2026-12-07T09:00:00"
    nr_votes = [
        _vote(1, 100, d1 + "0:00", (100, 90, 0, 10, "accepted"), NR_G, pattern=0),
        _vote(2, 100, d1 + "1:00", (120, 60, 0, 20, "accepted"), NR_G, pattern=0),
        # Schlussabstimmung mit V dagegen: Kandidat, aber SR hat die jüngere
        _vote(3, 101, d1 + "2:00", (150, 40, 0, 10, "accepted"), NR_G, "final", pattern=1),
        # Gesamtabstimmung ohne Fraktion dagegen: kein Kandidat
        _vote(
            4,
            101,
            d1 + "3:00",
            (140, 50, 0, 10, "accepted"),
            [("S", 50, 0, "yes", True), ("M", 40, 0, "yes", True), ("V", 40, 0, "split", None)],
            "overall",
        ),  # fmt: skip
        # gleicher Abstand wie 1, später: 1 gewinnt
        _vote(5, 100, d1 + "4:00", (100, 90, 0, 10, "accepted"), NR_G, pattern=0),
        _vote(6, 101, d1 + "5:00", (80, 110, 0, 10, "rejected"), NR_G, pattern=1),
        _vote(7, 101, d1 + "6:00", (190, 0, 0, 10, "accepted"), NR_G, filtered=True),
        # ohne Geschäft: zählt nirgends
        _vote(8, None, d1 + "7:00", (100, 99, 0, 1, "accepted"), NR_G, pattern=0),
        _vote(9, 102, d2, (100, 95, 0, 5, "accepted"), NR_G, pattern=0),
        _vote(10, 101, d3, (190, 0, 0, 10, "accepted"), NR_G, filtered=True),
    ]
    nr_patterns = {
        "basis": "nr-leg52",
        "items": [
            {
                "index": 0,
                "majority": ["S", "M"],
                "others": ["V"],
                "type": "one_camp",
                "count": 4,
                "share": None,
                "scale": SCALE,
            },  # fmt: skip
            {
                "index": 1,
                "majority": ["M", "V"],
                "others": ["S"],
                "type": "one_camp",
                "count": 2,
                "share": None,
                "scale": None,
            },  # fmt: skip
        ],
        "coverage": {"count": 6, "share": None, "scale": None},
        "other": {"count": 1, "combinations": 1, "maxCount": 1},
        "perBusinessEqual": {},
    }
    nr = _report(
        "nr", nr_votes,
        {"100": _entry(100, ["social"]), "101": _entry(101, ["health"]),
         "102": _entry(102, ["health"])},
        [("V", 60), ("S", 50), ("M", 40)], ["S", "V"], 200,
        ["2026-11-30", "2026-12-01", "2026-12-07"], 5, nr_patterns,
    )  # fmt: skip
    s1, s2 = "2026-11-30T09:3", "2026-12-02T09:0"
    sr_votes = [
        _vote(11, 100, s1 + "0:00", (21, 20, 0, 4, "accepted"), SR_G),
        _vote(12, 103, s1 + "1:00", (30, 10, 0, 5, "accepted"), SR_G, "final"),
        _vote(13, 103, s1 + "2:00", (25, 15, 0, 5, "accepted"), SR_G),
        _vote(14, 103, s1 + "3:00", (25, 15, 0, 5, "accepted"), SR_G),
        _vote(15, 103, s1 + "4:00", (25, 15, 0, 5, "accepted"), SR_G),
        _vote(16, 104, s2 + "0:00", (25, 15, 0, 5, "accepted"), SR_G),
        _vote(17, 104, s2 + "1:00", (24, 16, 0, 5, "accepted"), SR_G),
    ]
    sr = _report(
        "sr", sr_votes,
        {"100": _entry(100, ["social"]), "103": _entry(103, ["health", "social"]),
         "104": _entry(104, [])},
        [("S", 10), ("V", 20)], ["S", "V"], 46, ["2026-11-30", "2026-12-02"], 30, None,
    )  # fmt: skip
    return {r["id"]: r for r in (nr, sr)}


def _by_path(folder: Path) -> dict[Path, dict]:
    by_path: dict[Path, dict] = {}
    load_exports([folder], by_path)
    return by_path


def _write_stories(folder: Path) -> None:
    for name, doc in expected_stories_files(folder, _by_path(folder)).items():
        (folder / name).write_text(dump(_materialize(doc)), encoding="utf-8")


def _folder(tmp_path: Path, reports: dict[str, dict]) -> Path:
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    _write_stories(tmp_path)
    return tmp_path


@pytest.fixture
def export(tmp_path: Path) -> Path:
    return _folder(tmp_path, _reports())


def _load(folder: Path) -> dict:
    return json.loads((folder / NAME).read_text(encoding="utf-8"))


def _save(folder: Path, doc: dict) -> None:
    (folder / NAME).write_text(dump(doc), encoding="utf-8")


def check(folder: Path) -> Findings:
    from checks.combined import _inputs, _Out

    by_path = _by_path(folder)
    f = Findings()
    for d in load_derived([folder]):
        check_stories(d, _inputs(folder, by_path, _Out(Findings(), str(folder))), f)
    return f


def _stack(doc: dict, sid: str) -> dict:
    return next(s for s in doc["stacks"] if s["id"] == sid)


def _cards(doc: dict, sid: str) -> list[str]:
    return [f"{c['type']}/{c['scope']}" + (f"/{c['council']}" if "council" in c else "")
            for c in _stack(doc, sid)["cards"]]  # fmt: skip


def _card(doc: dict, sid: str, kind: str, scope: str = "day") -> dict:
    return next(c for c in _stack(doc, sid)["cards"] if c["type"] == kind and c["scope"] == scope)


# Regeln von Hand -----------------------------------------------------------------------------


def test_round_half_up():
    assert round_half_up(1, 8, 2) == 0.13  # 0,125 kaufmännisch nach oben
    assert round_half_up(3, 6, 4) == 0.5
    assert round_half_up(2, 3, 4) == 0.6667


def test_head_by_hand(export):
    s = _load(export)
    assert list(s)[:6] == ["id", "kind", "sessionId", "title", "legislature", "sessionType"]
    assert s["id"] == NAME[:-5] and s["kind"] == "stories" and s["sessionId"] == SID
    assert s["reports"] == {"nr": "nr-5216", "sr": "sr-5216"}
    assert s["rulesVersion"] == RULES["version"]
    assert s["rules"] == {"quietBelow": RULES["stories"]["quiet_below"],
                          "minDayCards": RULES["stories"]["min_day_cards"],
                          "scaleDigits": RULES["scale"]["digits"]}  # fmt: skip
    assert s["sittingDays"] == ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-07"]
    # Fraktionsfolge: displayOrder, M ausserhalb dahinter; other = total − Fraktionssitze
    nr = s["councils"]["nr"]["seats"]
    assert [g["code"] for g in nr["groups"]] == ["S", "V", "M"] and nr["other"] == 50
    assert s["councils"]["sr"]["seats"]["other"] == 16
    assert [st["id"] for st in s["stacks"]] == [
        "2026-12-07", "2026-12-02", "2026-12-01", "2026-11-30", "sofar"]  # fmt: skip


def test_cards_by_hand(export):
    s = _load(export)
    assert RULES["stories"]["quiet_below"] == 5 and RULES["stories"]["min_day_cards"] == 3
    # 30.11.: beide regulär, SR-Schlussabstimmung jünger, closest wechselt den Rat
    assert _cards(s, "2026-11-30") == [
        "overview/day",
        "topics/day",
        "topicBoth/day",
        "votes/day",
        "closest/day/nr",
        "overallVote/day/sr",
        "pattern/sofar",
    ]
    ov = _card(s, "2026-11-30", "overview")
    assert (ov["sittingDay"], ov["week"], ov["weeks"]) == (1, 1, 3)
    assert _card(s, "2026-11-30", "topics")["councils"] == {
        "nr": ["social", "health"], "sr": ["social", "health"]}  # fmt: skip
    tb = _card(s, "2026-11-30", "topicBoth")
    assert tb["field"] == "social" and tb["councils"] == {"nr": 1, "sr": 2}
    votes = _card(s, "2026-11-30", "votes")["councils"]
    assert votes["nr"] == {"votes": 6, "businesses": 2, "perBusiness": [
        {"businessId": 100, "votes": 3}, {"businessId": 101, "votes": 3}]}  # fmt: skip
    assert votes["sr"]["perBusiness"][0] == {"businessId": 100, "votes": 1}
    closest = _card(s, "2026-11-30", "closest")["vote"]
    assert closest["id"] == "1"  # SR 21:20 wäre knapper, aber Rat wechselt ab; 1 vor 5
    assert closest["groups"] == [
        {"group": "S", "yes": 50, "no": 0, "abstain": 0, "absent": 0, "position": "yes"},
        {"group": "V", "yes": 0, "no": 60, "abstain": 0, "absent": 0, "position": "no"},
        {"group": "M", "yes": 40, "no": 0, "abstain": 0, "absent": 0, "position": "yes"},
    ]
    assert closest["seatsWithoutGroup"] == 50 and closest["groupSumsMatch"] is False
    assert closest["number"] == "26.100" and "meaningYes" not in closest
    overall = _card(s, "2026-11-30", "overallVote")["vote"]
    assert overall["id"] == "12" and overall["against"] == ["V"]
    pat = _card(s, "2026-11-30", "pattern", "sofar")["councils"]
    assert pat["nr"] == {
        "counted": 6, "minVotes": 5, "belowMinimum": False,
        "top": {"index": 0, "majority": ["S", "M"], "others": ["V"], "count": 3, "share": 0.5,
                "tie": False, "scale": {"value": 0.5, "min": 0.2, "max": 0.5, "median": 0.3,
                                        "sessions": 3, "basis": "legislature",
                                        "position": "within"}},
        "other": {"count": 1, "maxCount": 1},
    }  # fmt: skip
    assert pat["sr"] == {"counted": 5, "minVotes": 30, "belowMinimum": True, "top": None,
                         "other": {"count": 5, "maxCount": 5}}  # fmt: skip
    # 1.12.: NR mit genau einer Abstimmung, SR tagt nicht: Auffüllen mit allen Räten
    assert _cards(s, "2026-12-01") == [
        "overview/day",
        "topics/day",
        "onlyVote/day/nr",
        "topics/sofar",
        "pattern/sofar",
    ]
    assert _card(s, "2026-12-01", "topics", "sofar")["councils"] == {
        "nr": ["social", "health"], "sr": ["social", "health"]}  # fmt: skip
    # 2.12.: SR tagt kaum (2), NR tagt nicht; Geschäft ohne Feld: topics ohne Karte
    assert _cards(s, "2026-12-02") == ["overview/day", "votes/day", "topics/sofar", "pattern/sofar"]
    assert _card(s, "2026-12-02", "votes")["councils"] == {
        "sr": {"votes": 2, "businesses": 1, "perBusiness": [{"businessId": 104, "votes": 2}]}
    }
    ov = _card(s, "2026-12-02", "overview")
    assert ov["councils"] == {"nr": {"sitting": False}, "sr": {"sitting": True}}
    # 7.12.: NR tagt ohne gezählte Abstimmung: Woche 2
    assert _cards(s, "2026-12-07") == ["overview/day", "topics/sofar", "pattern/sofar"]
    assert _card(s, "2026-12-07", "overview")["week"] == 2
    # bisher: d = 7.12., beide regulär, ohne Gesamtabstimmung: SR 21:20 ist knappste
    assert _cards(s, "sofar") == [
        "overview/sofar",
        "topics/sofar",
        "topicBoth/sofar",
        "votes/sofar",
        "closest/sofar/sr",
        "pattern/sofar",
    ]
    assert _card(s, "sofar", "overview", "sofar")["sittingDay"] == 4
    assert _card(s, "sofar", "closest", "sofar")["vote"]["id"] == "11"
    top = _card(s, "sofar", "pattern", "sofar")["councils"]["nr"]["top"]
    assert (top["count"], top["share"]) == (4, round_half_up(4, 7, 4))


def test_clean_stories_pass(export, monkeypatch):
    f = check(export)
    assert not f.errors(), [x.message for x in f.errors()]
    # Die minimalen Berichte taugen nicht für P4 der Berichte: hier nur die Einbindung
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    result, meta = run([export], None, None)
    assert not {c for c in result.codes("error") if not c.startswith("schema_")}
    assert not [x for x in result.errors() if x.where.startswith(NAME)]
    assert meta["combined"][0]["stories"] == [NAME]
    doc = _load(export)
    _card(doc, "2026-11-30", "votes")["councils"]["nr"]["votes"] = 7
    _save(export, doc)
    result, _ = run([export], None, None)
    assert "stories_mismatch" in result.codes("error")


# Mutationsproben -----------------------------------------------------------------------------


def _set_votes(doc):
    _card(doc, "2026-11-30", "votes")["councils"]["nr"]["votes"] = 7


def _set_closest(doc):
    _card(doc, "2026-11-30", "closest")["vote"]["id"] = "5"


def _set_group_sums(doc):
    _card(doc, "2026-11-30", "closest")["vote"]["groupSumsMatch"] = True


def _set_field(doc):
    _card(doc, "2026-11-30", "topicBoth")["field"] = "health"


def _set_week(doc):
    _card(doc, "2026-12-07", "overview")["week"] = 1


def _set_share(doc):
    _card(doc, "2026-11-30", "pattern", "sofar")["councils"]["nr"]["top"]["share"] = 0.5001


def _drop_fill(doc):
    _stack(doc, "2026-12-01")["cards"].pop(3)


def _swap_cards(doc):
    cards = _stack(doc, "2026-11-30")["cards"]
    cards[4], cards[5] = cards[5], cards[4]


def _swap_stacks(doc):
    doc["stacks"][0], doc["stacks"][1] = doc["stacks"][1], doc["stacks"][0]


def _swap_keys(doc):
    card = _card(doc, "2026-11-30", "overview")
    week = card.pop("week")
    card["week"] = week


def _meaning(doc):
    _card(doc, "2026-11-30", "overallVote")["vote"]["meaningNo"] = _t("x")


MUTATIONS = [
    ("votes", _set_votes, "stories_mismatch"),
    ("closest", _set_closest, "stories_mismatch"),
    ("groupSumsMatch", _set_group_sums, "stories_mismatch"),
    ("topicBoth", _set_field, "stories_mismatch"),
    ("week", _set_week, "stories_mismatch"),
    ("share", _set_share, "stories_mismatch"),
    ("fill", _drop_fill, "stories_cards"),
    ("card order", _swap_cards, "stories_cards"),
    ("stacks", _swap_stacks, "stories_stacks"),
    ("key order", _swap_keys, "stories_order"),
    ("meaningNo", _meaning, "stories_forbidden"),
]


@pytest.mark.parametrize(("name", "fn", "code"), MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_turns_red(export, name, fn, code):
    doc = _load(export)
    fn(doc)
    _save(export, doc)
    f = check(export)
    assert code in f.codes("error"), (name, [(x.code, x.message) for x in f.items])
    assert all(x.expected is not None and x.actual is not None for x in f.errors())


def test_format(export):
    text = (export / NAME).read_text(encoding="utf-8")
    (export / NAME).write_text(text + "\n", encoding="utf-8")
    assert "stories_format" in check(export).codes("error")


def test_missing_and_orphan(export):
    (export / NAME).unlink()
    (export / "stories-9999.json").write_text(dump({"id": "stories-9999"}), encoding="utf-8")
    codes = check(export).codes("error")
    assert {"combined_missing", "combined_orphan"} <= codes


def test_no_file_without_sitting_days(tmp_path):
    reports = _reports()
    del reports["sr-5216"]["sittingDays"]
    folder = _folder(tmp_path, reports)
    assert not (folder / NAME).exists()
    assert not check(folder).errors()
    # Datei trotzdem da: combine hätte keine geschrieben
    _write_stories_from(folder, _reports())
    assert "combined_orphan" in check(folder).codes("error")


def _write_stories_from(folder: Path, reports: dict) -> None:
    other = folder / "other"
    other.mkdir()
    for rid, rep in reports.items():
        _write(other / f"{rid}.json", rep)
    for name, doc in expected_stories_files(other, _by_path(other)).items():
        (folder / name).write_text(dump(_materialize(doc)), encoding="utf-8")


def test_vote_outside_sitting_days(export):
    rep = json.loads((export / "nr-5216.json").read_text(encoding="utf-8"))
    rep["votes"][0]["start"] = "2026-12-03T09:00:00"
    _write(export / "nr-5216.json", rep)
    assert "stories_input" in check(export).codes("error")


def test_schema_stories(export):
    doc = _load(export)
    f = Findings()
    check_export_schema({}, {}, {}, RULES["version"], f, combined=[(NAME, doc, True)])
    assert not f.items, [(x.code, x.where) for x in f.items]
    _card(doc, "2026-11-30", "overview")["extra"] = 1
    f = Findings()
    check_export_schema({}, {}, {}, RULES["version"], f, combined=[(NAME, doc, True)])
    assert "schema_unknown_key" in f.codes("error")
