"""monitor combine: Sessionen beider Räte und Geschäfte über Räte und Sessionen."""

import json

import pytest

from pipeline.export.combine import (
    SEARCH_COLUMNS,
    SEARCH_LANGS,
    SHARDS,
    CombineError,
    combine,
    opposed,
    shard_of,
    write_combined,
)

TITLE = {
    "de": "Herbstsession 2026",
    "fr": "Session d'automne 2026",
    "it": "Sessione autunnale 2026",
}
FIELDS = [
    {"id": "social", "label": {"de": "Sozialstaat", "fr": "Social", "it": "Sociale"}},
    {"id": "health", "label": {"de": "Gesundheit", "fr": "Santé", "it": "Sanità"}},
    {"id": "finance", "label": {"de": "Finanzen", "fr": "Finances", "it": "Finanze"}},
]
GROUPS = {"nr": ["S", "M-E", "V"], "sr": ["S", "M-E"]}


def _vote(vid, bid, start, *, vote_type="detail", draft="1", outcome="accepted", pos=None,
          filtered=False, council="nr"):  # fmt: skip
    pos = pos or {g: "yes" for g in GROUPS[council]}
    v = {
        "id": str(vid),
        "businessId": bid,
        "business": None
        if bid is None
        else {"number": f"26.{bid % 10000:03d}", "title": {"de": f"Geschäft {bid}"}},
        "subject": {"de": "Schlussabstimmung" if vote_type == "final" else "Antrag"},
        "start": start,
        "voteType": vote_type,
        "result": {"yes": 10, "no": 5, "abstain": 1, "absent": 0, "outcome": outcome},
        "groups": [{"group": g, "position": p, "inMajority": True} for g, p in pos.items()],
        "coalitionType": None if filtered else "cross_camp",
        "filtered": filtered,
        "pattern": None if filtered else 0,
    }
    if draft is not None:
        v["draft"] = {"number": draft, "title": {"de": f"Erlass {draft}"}}
    if filtered:
        v["filterReason"] = "near_unanimous"
    return v


def _business(bid, fields, title=None):
    return {
        "id": bid,
        "number": f"26.{bid % 10000:03d}",
        "title": {"de": title or f"Geschäft {bid}"},
        "type": {"code": "BRG", "label": {"de": "Geschäft des Bundesrats"}},
        "topicFields": fields,
        "texts": {"teaser": {"de": [{"text": "Kurz."}]}},
    }


def _report(council, sid, votes, businesses, *, downloaded="2026-10-05T08:00:00+00:00",
            status="final", title=TITLE, start="2026-09-14", end="2026-10-02"):  # fmt: skip
    return {
        "id": f"{council}-{sid}",
        "kind": "session",
        "council": council.upper(),
        "title": title,
        "legislature": 52,
        "sessionType": "1861001",
        "start": start,
        "end": end,
        "status": status,
        "source": {
            "name": "Parlamentsdienste",
            "downloadedAt": downloaded,
            "rulesVersion": "0.11.0",
        },
        "groups": [
            {"code": g, "abbr": {"de": g}, "name": {"de": g}, "seats": 5, "axisOrder": i}
            for i, g in enumerate(reversed(GROUPS[council]))
        ],
        "displayOrder": ["S", "GL", "M-E", "V"],
        "totals": {"votes": len(votes), "counted": sum(not v["filtered"] for v in votes)},
        "votes": votes,
        "businesses": {str(b["id"]): b for b in businesses},
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "minVotes": 30,
        "belowMinimum": True,
        "patterns": {
            "items": [
                {
                    "index": 0,
                    "majority": ["S"],
                    "others": ["V"],
                    "type": "one_camp",
                    "count": 1,
                    "share": None,
                    "scale": None,
                }
            ],
            "other": {"count": 0, "combinations": 0, "maxCount": 0},
            "coverage": {"count": 1, "share": None, "scale": None},
        },  # fmt: skip
        "headline": {
            "first": 0,
            "second": None,
            "close": False,
            "tie": False,
            "tiedWith": [],
            "coverage": None,
        },
        "topBusiness": {"businessId": businesses[0]["id"], "counted": 1, "tiedWith": []}
        if businesses
        else None,
    }


def _write(folder, *reports):
    for r in reports:
        (folder / f"{r['id']}.json").write_text(json.dumps(r), encoding="utf-8")
    return folder


@pytest.fixture
def folder(tmp_path):
    nr = _report(
        "nr",
        5215,
        [
            _vote(2, 20260001, "2026-09-15T10:00:00", vote_type="final"),
            _vote(1, 20260001, "2026-09-15T09:00:00"),
            _vote(3, 20260002, "2026-09-16T09:00:00", filtered=True),
            _vote(4, None, "2026-09-16T10:00:00", vote_type="final"),
            _vote(
                5,
                20260003,
                "2026-10-02T09:00:00",
                vote_type="final",
                draft=None,
                pos={"S": "yes", "M-E": "split", "V": "abstain"},
            ),
        ],  # fmt: skip
        [
            _business(20260001, ["social", "health"]),
            _business(20260002, []),
            _business(20260003, ["finance"]),
        ],
    )
    sr = _report(
        "sr",
        5215,
        [
            # gleiche ID wie im NR: IDs sind nur innerhalb eines Rats eindeutig
            _vote(
                1,
                20260001,
                "2026-09-20T09:00:00",
                vote_type="final",
                council="sr",
                pos={"S": "yes", "M-E": "no"},
            ),
            _vote(2, 20260004, "2026-09-21T09:00:00", council="sr"),
        ],  # fmt: skip
        [
            _business(20260001, ["health", "finance"], title="Neuer Titel"),
            _business(20260004, ["health"]),
        ],
        downloaded="2026-10-06T08:00:00+00:00",
    )
    # Legislatur nur für legislature-52.json; Kopfdatei und Sachbereich werden nicht gelesen
    leg = _report("nr", 5299, [], []) | {"id": "nr-leg52", "kind": "legislature"}
    (tmp_path / "nr-leg52.json").write_text(json.dumps(leg), encoding="utf-8")
    (tmp_path / "nr-5215.head.json").write_text("{}", encoding="utf-8")
    return _write(tmp_path, nr, sr)


def test_session_counts_and_topics(folder):
    s = combine(folder)["session-5215.json"]
    assert s["id"] == "session-5215" and s["kind"] == "sessionBoth"
    assert s["reports"] == {"nr": "nr-5215", "sr": "sr-5215"}
    assert s["businesses"] == {"total": 4, "both": 1}
    assert s["councils"]["nr"]["businesses"] == 3  # gefiltert zählt, ohne Geschäft nicht
    assert s["councils"]["sr"]["businesses"] == 2
    assert s["councils"]["nr"]["topBusiness"]["number"] == "26.001"
    assert "scale" not in s["councils"]["nr"]["patterns"]["items"][0]
    by_id = {f["id"]: f for f in s["topicFields"]}
    assert [f["id"] for f in s["topicFields"]] == ["social", "health", "finance"]
    # Vereinigung der Felder beider Berichte, jedes Geschäft einmal pro Feld
    assert by_id["health"]["items"] == [20260001, 20260004]
    assert by_id["finance"]["items"] == [20260001, 20260003]
    # pro Rat: Felder des eigenen Berichts (wie topicFieldStats)
    assert (by_id["finance"]["nr"], by_id["finance"]["sr"]) == (1, 1)
    assert (by_id["social"]["nr"], by_id["social"]["sr"]) == (1, 0)
    assert s["withoutField"] == 1
    assert sum(f["businesses"] for f in s["topicFields"]) > s["businesses"]["total"]
    assert "businessList" not in s
    # Titel aus dem jüngsten Abruf (SR) auch in den Schlussabstimmungen
    assert s["finals"][0]["title"] == {"de": "Neuer Titel"}


def test_finals_pairing_and_opposed(folder):
    s = combine(folder)["session-5215.json"]
    finals = s["finals"]
    assert [(e["businessId"], e["draft"] and e["draft"]["number"]) for e in finals] == [
        (20260001, "1"),
        (20260003, None),
    ]
    pair = finals[0]
    assert pair["votes"]["nr"][0]["id"] == "2" and pair["votes"]["sr"][0]["id"] == "1"
    assert pair["votes"]["nr"][0]["opposed"] is False
    assert pair["votes"]["sr"][0]["opposed"] is True  # M-E Nein bei angenommen
    assert pair["opposed"] is True
    assert finals[1]["draft"] is None and "sr" not in finals[1]["votes"]
    assert finals[1]["opposed"] is False  # gespalten und Enthaltung zählen nicht
    assert s["finalsSummary"] == {"entries": 2, "opposed": 1, "nr": 2, "sr": 1}
    # Muster und Filter unverändert aus dem Bericht
    assert pair["votes"]["nr"][0]["pattern"] == 0 and pair["votes"]["nr"][0]["filtered"] is False
    assert list(pair["votes"]["nr"][0]) == [
        "id", "start", "result", "groups", "opposed", "pattern", "filtered"
    ]  # fmt: skip


def test_finals_pattern_copied(tmp_path):
    votes = [
        _vote(1, 20260001, "2026-09-15T08:00:00", vote_type="final", filtered=True),
        _vote(2, 20260001, "2026-09-15T08:05:00", vote_type="final"),
    ]
    votes[1]["pattern"] = 3
    del votes[0]["pattern"]  # ältere Berichte ohne Muster: null
    _write(tmp_path, _report("nr", 5215, votes, [_business(20260001, [])]))
    nr = combine(tmp_path)["session-5215.json"]["finals"][0]["votes"]["nr"]
    assert [(v["pattern"], v["filtered"]) for v in nr] == [(None, True), (3, False)]


def test_opposed_rule():
    v = _vote(1, 1, "t", outcome="rejected", pos={"S": "no", "M-E": "abstain", "V": "split"})
    assert not opposed(v)
    v["groups"][0]["position"] = "yes"
    assert opposed(v)
    v["result"]["outcome"] = "undetermined"
    assert not opposed(v)


def test_finals_several_votes_last_counts(tmp_path):
    votes = [
        _vote(9, 20260001, "2026-09-15T08:28:00", vote_type="final", draft="2"),
        _vote(8, 20260001, "2026-09-15T08:24:00", vote_type="final", draft="2",
              pos={"S": "no", "M-E": "yes", "V": "yes"}),
        _vote(7, 20260001, "2026-09-15T08:20:00", vote_type="final", draft="1"),
    ]  # fmt: skip
    _write(tmp_path, _report("nr", 5204, votes, [_business(20260001, [])]))
    s = combine(tmp_path)["session-5204.json"]
    assert [e["draft"]["number"] for e in s["finals"]] == ["1", "2"]
    two = s["finals"][1]
    assert [v["id"] for v in two["votes"]["nr"]] == ["8", "9"]  # nach Beginn, nicht nach ID
    assert two["votes"]["nr"][0]["opposed"] is True
    assert two["opposed"] is False  # massgeblich ist die letzte
    assert list(s["councils"]) == ["nr"] and s["businesses"]["both"] == 0


def test_finals_natural_order(tmp_path):
    b1, b2 = _business(20251000, []), _business(20250082, [])
    b1["number"], b2["number"] = "25.1000", "25.082"
    votes = [
        _vote(1, 20251000, "2026-09-15T08:00:00", vote_type="final", draft="10"),
        _vote(2, 20250082, "2026-09-15T08:01:00", vote_type="final", draft="10"),
        _vote(3, 20250082, "2026-09-15T08:02:00", vote_type="final", draft="9"),
    ]
    _write(tmp_path, _report("nr", 5215, votes, [b1, b2]))
    finals = combine(tmp_path)["session-5215.json"]["finals"]
    assert [(e["number"], e["draft"]["number"]) for e in finals] == [
        ("25.082", "9"),
        ("25.082", "10"),
        ("25.1000", "10"),
    ]


def test_council_missing_and_status(tmp_path):
    nr = _report("nr", 5203, [_vote(1, 20260001, "2024-04-15T09:00:00")],
                 [_business(20260001, [])], status="provisional")  # fmt: skip
    _write(tmp_path, nr)
    s = combine(tmp_path)["session-5203.json"]
    assert list(s["councils"]) == ["nr"] and list(s["source"]) == ["nr"]
    assert s["status"] == "provisional"


def test_status_final_only_if_all_final(folder):
    sr = json.loads((folder / "sr-5215.json").read_text(encoding="utf-8"))
    assert combine(folder)["session-5215.json"]["status"] == "final"
    _write(folder, sr | {"status": "provisional"})
    assert combine(folder)["session-5215.json"]["status"] == "provisional"


def test_title_conflict_fails(folder):
    sr = json.loads((folder / "sr-5215.json").read_text(encoding="utf-8"))
    _write(folder, sr | {"title": {"de": "Wintersession 2026"}})
    with pytest.raises(CombineError, match="title"):
        combine(folder)


def test_duplicate_report_fails(folder):
    sr = (folder / "sr-5215.json").read_text(encoding="utf-8")
    (folder / "sr-5216.json").write_text(sr, encoding="utf-8")
    with pytest.raises(CombineError, match="doppelt"):
        combine(folder)


def _business_of(files, bid):
    shard = files[f"businesses/{bid % SHARDS}.json"]
    return shard["businesses"][str(bid)]


def test_shards(folder):
    files = combine(folder)
    names = sorted(k for k in files if k.startswith("businesses/"))
    assert names == sorted(f"businesses/{k}.json" for k in range(SHARDS))
    assert "businesses/index.json" not in files
    for k in range(SHARDS):
        shard = files[f"businesses/{k}.json"]
        assert shard["id"] == f"businesses-{k}" and shard["kind"] == "businessShard"
        assert (shard["shard"], shard["shards"]) == (k, SHARDS)
        ids = list(shard["businesses"])
        assert ids == sorted(ids, key=int)
        assert all(shard_of(int(b)) == k for b in ids)
    total = sum(len(files[n]["businesses"]) for n in names)
    assert total == 4  # jedes Geschäft genau einmal, leere Schalen trotzdem da
    assert any(not files[n]["businesses"] for n in names)


def test_shard_order_numeric(tmp_path):
    # 64 und 640: gleiche Schale, Schlüssel als Zahl geordnet (nicht als Text «640» < «64»)
    votes = [
        _vote(1, 640, "2026-09-15T08:00:00"),
        _vote(2, 64, "2026-09-15T08:01:00"),
        _vote(3, 1024, "2026-09-15T08:02:00"),
    ]
    entries = [_business(640, []), _business(64, []), _business(1024, [])]
    _write(tmp_path, _report("nr", 5215, votes, entries))
    assert list(combine(tmp_path)["businesses/0.json"]["businesses"]) == ["64", "640", "1024"]


def test_station_groups_only_final_and_overall(tmp_path):
    votes = [
        _vote(1, 20260001, "2026-09-15T08:00:00", vote_type="detail", filtered=True),
        _vote(2, 20260001, "2026-09-15T08:01:00", vote_type="overall"),
        _vote(3, 20260001, "2026-09-15T08:02:00", vote_type="final"),
    ]
    _write(tmp_path, _report("nr", 5215, votes, [_business(20260001, [])]))
    station = _business_of(combine(tmp_path), 20260001)["stations"][0]
    assert [("groups" in v) for v in station["votes"]] == [False, True, True]
    assert station["votes"][2]["groups"][0] == {"group": "S", "position": "yes"}
    assert "filterReason" not in station["votes"][0] and "rulesVersion" not in station
    assert station["downloadedAt"] == "2026-10-05T08:00:00+00:00"


def test_business_file(folder):
    files = combine(folder)
    b = _business_of(files, 20260001)
    assert "id" not in b and "kind" not in b and b["businessId"] == 20260001
    # jüngster Abruf: SR-Bericht, mit Texten so wie im Bericht
    assert b["business"]["title"] == {"de": "Neuer Titel"}
    assert b["business"]["texts"] == {"teaser": {"de": [{"text": "Kurz."}]}}
    assert [f["id"] for f in b["topicFields"]] == ["health", "finance"]
    assert [(s["report"], [v["id"] for v in s["votes"]]) for s in b["stations"]] == [
        ("nr-5215", ["1", "2"]),
        ("sr-5215", ["1"]),
    ]
    assert b["totals"] == {"nr": {"votes": 2, "counted": 2}, "sr": {"votes": 1, "counted": 1}}
    assert [g["code"] for g in b["groups"]["nr"]] == ["S", "M-E", "V"]  # Anzeigefolge
    only_nr = _business_of(files, 20260002)
    assert list(only_nr["totals"]) == ["nr"] and only_nr["totals"]["nr"]["counted"] == 0
    assert only_nr["stations"][0]["votes"][0]["filtered"] is True


def test_latest_tie_prefers_nr(folder):
    sr = json.loads((folder / "sr-5215.json").read_text(encoding="utf-8"))
    sr["source"]["downloadedAt"] = "2026-10-05T10:00:00+02:00"  # gleich wie NR in UTC
    _write(folder, sr)
    b = _business_of(combine(folder), 20260001)
    assert b["business"]["title"] == {"de": "Geschäft 20260001"}


def test_station_order_by_first_vote(folder):
    early = _report("sr", 5214, [_vote(1, 20260001, "2026-06-02T09:00:00", council="sr")],
                    [_business(20260001, [])], start="2026-06-01", end="2026-06-19",
                    title={"de": "Sommersession 2026"})  # fmt: skip
    _write(folder, early)
    b = _business_of(combine(folder), 20260001)
    assert [s["report"] for s in b["stations"]] == ["sr-5214", "nr-5215", "sr-5215"]
    assert b["totals"]["sr"]["votes"] == 2


def test_write_deterministic_and_removes_old(folder):
    (folder / "session-5100.json").write_text("{}", encoding="utf-8")
    (folder / "businesses").mkdir()
    (folder / "businesses" / "20260001.json").write_text("{}", encoding="utf-8")
    (folder / "businesses" / "index.json").write_text("{}", encoding="utf-8")
    write_combined(folder)
    assert not (folder / "session-5100.json").exists()
    assert not (folder / "businesses" / "20260001.json").exists()
    assert not (folder / "businesses" / "index.json").exists()
    assert len(list((folder / "businesses").glob("*.json"))) == SHARDS

    def snapshot():
        out = {}
        for p in sorted(folder.rglob("*.json")):
            if p.name.startswith(("session-", "search-")) or p.parent.name == "businesses":
                out[str(p.relative_to(folder))] = p.read_bytes()
        return out

    first = snapshot()
    write_combined(folder)
    assert snapshot() == first
    text = first["session-5215.json"].decode("utf-8")
    assert "Santé" in text and not text.endswith("\n")
    assert sorted(k for k in first if not k.startswith("businesses")) == [
        "search-de.json",
        "search-fr.json",
        "search-it.json",
        "session-5215.json",
    ]
    assert (folder / "legislature-52.json").exists()


def test_failure_writes_nothing(folder):
    write_combined(folder)
    sr = json.loads((folder / "sr-5215.json").read_text(encoding="utf-8"))
    _write(folder, sr | {"legislature": 51})
    with pytest.raises(CombineError):
        write_combined(folder)
    assert (folder / "session-5215.json").exists()  # alter Stand bleibt bei Fehler


def test_missing_entry_aborts(tmp_path):
    # Abstimmung zu einem Geschäft ohne Eintrag in businesses: Abbruch statt Ersatzwerten
    votes = [_vote(1, 20260001, "2026-09-15T08:00:00")]
    _write(tmp_path, _report("nr", 5215, votes, []))
    with pytest.raises(CombineError, match="keinen Eintrag"):
        combine(tmp_path)


def test_unknown_topic_field_aborts(tmp_path):
    votes = [_vote(1, 20260001, "2026-09-15T08:00:00")]
    _write(tmp_path, _report("nr", 5215, votes, [_business(20260001, ["nofield"])]))
    with pytest.raises(CombineError, match="unbekanntem Themenfeld"):
        combine(tmp_path)


# Legislatur beider Räte (legislature-<n>.json)
LEG_TITLE = {"de": "52. Legislatur", "fr": "52e législature", "it": "52a legislatura"}


def _leg(council, votes, businesses, **kw):
    r = _report(council, 0, votes, businesses, title=LEG_TITLE, **kw)
    return r | {
        "id": f"{council}-leg52",
        "kind": "legislature",
        "sessionType": None,
        "sessions": [],
    }


@pytest.fixture
def leg_folder(folder):
    """Session 5215 aus `folder`, dazu Session 5214 (nur SR) und beide Legislaturberichte."""
    sr14 = _report(
        "sr",
        5214,
        [
            _vote(
                1,
                20260005,
                "2026-06-10T09:00:00",
                vote_type="final",
                council="sr",
                pos={"S": "no", "M-E": "yes"},
            ),
        ],  # fmt: skip
        [_business(20260005, ["social"])],
        title={
            "de": "Sommersession 2026",
            "fr": "Session d'été 2026",
            "it": "Sessione estiva 2026",
        },
        start="2026-06-01",
        end="2026-06-19",
    )
    other = _report("nr", 5101, [], [], title=TITLE) | {"legislature": 51}
    nr = _leg(
        "nr",
        [
            _vote(1, 20260001, "2026-09-15T09:00:00"),
            _vote(2, 20260002, "2026-09-16T09:00:00", filtered=True),
            _vote(3, None, "2026-09-16T10:00:00"),
        ],
        [_business(20260001, ["social", "health"]), _business(20260002, [])],
        start="2023-12-04",
        end="2026-10-02",
    )
    sr = _leg(
        "sr",
        [
            _vote(1, 20260001, "2026-09-20T09:00:00", council="sr"),
            _vote(2, 20260004, "2026-09-21T09:00:00", council="sr"),
        ],
        [_business(20260001, ["finance"]), _business(20260004, ["health"])],
        status="provisional",
        start="2023-12-05",
        end="2026-10-01",
    )
    # Sachbereich der Legislatur und Kopfdatei bleiben aussen vor
    (folder / "sr-leg52-t1231000.json").write_text(json.dumps(sr), encoding="utf-8")
    (folder / "sr-leg52.head.json").write_text("{}", encoding="utf-8")
    return _write(folder, sr14, other, nr, sr)


def test_legislature_head_and_councils(leg_folder):
    files = combine(leg_folder)
    assert sorted(k for k in files if k.startswith("legislature-")) == ["legislature-52.json"]
    d = files["legislature-52.json"]
    assert (d["id"], d["kind"], d["legislature"]) == ("legislature-52", "legislatureBoth", 52)
    assert d["title"] == LEG_TITLE
    assert (d["start"], d["end"], d["status"]) == ("2023-12-04", "2026-10-02", "provisional")
    assert d["reports"] == {"nr": "nr-leg52", "sr": "sr-leg52"}
    assert list(d["source"]) == ["nr", "sr"] and d["topicFieldsVersion"] == "0.2.0"
    assert d["councils"]["nr"]["businesses"] == 2  # gefiltert zählt, ohne Geschäft nicht
    assert d["councils"]["sr"]["businesses"] == 2
    assert d["councils"]["nr"]["topBusiness"]["number"] == "26.001"


def test_legislature_counts_once_and_topics(leg_folder):
    d = combine(leg_folder)["legislature-52.json"]
    # 20260001 in beiden Räten zählt einmal
    assert d["businesses"] == {"total": 3, "both": 1}
    by_id = {f["id"]: f for f in d["topicFields"]}
    assert [f["id"] for f in d["topicFields"]] == ["social", "health", "finance"]
    assert all("items" not in f for f in d["topicFields"])
    assert (by_id["health"]["businesses"], by_id["health"]["nr"], by_id["health"]["sr"]) == (
        2,
        1,
        1,
    )
    assert (by_id["finance"]["businesses"], by_id["finance"]["nr"], by_id["finance"]["sr"]) == (
        1,
        0,
        1,
    )
    assert d["withoutField"] == 1


def test_legislature_sessions_and_finals(leg_folder):
    files = combine(leg_folder)
    d = files["legislature-52.json"]
    # nur Sessionen der Legislatur 52, nach sessionId
    assert [s["sessionId"] for s in d["sessions"]] == [5214, 5215]
    s14, s15 = d["sessions"]
    assert s14["councils"] == ["sr"] and s15["councils"] == ["nr", "sr"]
    session = files["session-5215.json"]
    assert s15["businesses"] == session["businesses"]["total"]
    assert s15["finals"] == session["finalsSummary"]
    assert s15["opposed"] == [e["opposed"] for e in session["finals"]]
    # finalVotes: pro Paar wie opposed, je Rat alle Schlussabstimmungen mit Muster und Filter
    assert s15["finalVotes"] == [
        {
            c: [{"id": v["id"], "pattern": v["pattern"], "filtered": v["filtered"]} for v in vs]
            for c, vs in e["votes"].items()
        }
        for e in session["finals"]
    ]
    assert s14["finalVotes"] == [{"sr": [{"id": "1", "pattern": 0, "filtered": False}]}]
    assert list(s15) == [
        "sessionId", "title", "sessionType", "start", "end", "status", "councils",
        "businesses", "finals", "opposed", "finalVotes",
    ]  # fmt: skip
    assert s14["finals"] == {"entries": 1, "opposed": 1, "sr": 1}
    assert d["finalsSummary"] == {
        "entries": s14["finals"]["entries"] + s15["finals"]["entries"],
        "opposed": s14["finals"]["opposed"] + s15["finals"]["opposed"],
        "nr": s15["finals"]["nr"],
        "sr": s14["finals"]["sr"] + s15["finals"]["sr"],
    }


def test_legislature_single_council(tmp_path):
    votes = [_vote(1, 20260001, "2026-09-15T09:00:00")]
    _write(tmp_path, _leg("nr", votes, [_business(20260001, [])]))
    d = combine(tmp_path)["legislature-52.json"]
    assert d["reports"] == {"nr": "nr-leg52"} and list(d["councils"]) == ["nr"]
    assert d["businesses"] == {"total": 1, "both": 0}
    assert d["sessions"] == [] and d["status"] == "final"
    assert d["finalsSummary"] == {"entries": 0, "opposed": 0}


def test_no_legislature_without_report(tmp_path):
    _write(tmp_path, _report("nr", 5215, [], []))
    assert not any(k.startswith("legislature-") for k in combine(tmp_path))


def test_legislature_title_conflict_fails(leg_folder):
    sr = json.loads((leg_folder / "sr-leg52.json").read_text(encoding="utf-8"))
    _write(leg_folder, sr | {"title": {**LEG_TITLE, "it": "Altro"}})
    with pytest.raises(CombineError, match="Legislatur 52: title"):
        combine(leg_folder)


def test_legislature_topic_version_conflict_fails(leg_folder):
    sr = json.loads((leg_folder / "sr-leg52.json").read_text(encoding="utf-8"))
    _write(leg_folder, sr | {"topicFields": {"version": "0.3.0", "fields": FIELDS}})
    with pytest.raises(CombineError, match="Legislatur 52: Themenfelder"):
        combine(leg_folder)


def test_legislature_name_mismatch_fails(leg_folder):
    nr = json.loads((leg_folder / "nr-leg52.json").read_text(encoding="utf-8"))
    (leg_folder / "nr-leg52.json").write_text(json.dumps(nr | {"legislature": 51}), "utf-8")
    with pytest.raises(CombineError, match="passt nicht zum Namen"):
        combine(leg_folder)


def test_legislature_missing_entry_fails(tmp_path):
    _write(tmp_path, _leg("sr", [_vote(1, 20260009, "2026-09-15T09:00:00", council="sr")], []))
    with pytest.raises(CombineError, match="keinen Eintrag"):
        combine(tmp_path)


def test_legislature_write_deterministic_and_removes_old(leg_folder):
    keep = leg_folder / "legislature-52-notes.json"
    keep.write_text("{}", encoding="utf-8")
    (leg_folder / "legislature-49.json").write_text("{}", encoding="utf-8")
    write_combined(leg_folder)
    assert not (leg_folder / "legislature-49.json").exists()
    assert keep.exists()  # passt nicht zum Muster, bleibt
    first = (leg_folder / "legislature-52.json").read_bytes()
    write_combined(leg_folder)
    assert (leg_folder / "legislature-52.json").read_bytes() == first
    text = first.decode("utf-8")
    assert "législature" in text and not text.endswith("\n")


def test_legislature_failure_writes_nothing(leg_folder):
    write_combined(leg_folder)
    before = (leg_folder / "legislature-52.json").read_bytes()
    sr = json.loads((leg_folder / "sr-leg52.json").read_text(encoding="utf-8"))
    _write(leg_folder, sr | {"title": {"de": "Andere"}})
    with pytest.raises(CombineError):
        write_combined(leg_folder)
    assert (leg_folder / "legislature-52.json").read_bytes() == before


# Suchindex search-<lang>.json ------------------------------------------------------------


def _rows(doc):
    return {row[0]: dict(zip(doc["columns"], row, strict=True)) for row in doc["businesses"]}


def _multilingual(folder):
    """NR 5214 und 5215 mit Titeln und Typen in drei Sprachen und einem Urheber."""
    title = {"de": "Steuern  ", "fr": "Impôts", "it": "Imposte"}
    label = {"de": "Motion", "fr": "Motion", "it": "Mozione"}
    b = _business(20260001, ["health", "social"]) | {
        "title": title,
        "type": {"code": "MOTION", "label": label},
        "author": {"de": "Mitglied Nationalrat"},
        "urls": {"curiaVista": "https://example.org/x"},
        "officialSummaryHtml": {"de": "<p>Zusammenfassung</p>"},
    }
    votes = [_vote(9, 20260001, "2026-06-02T09:00:00")]
    summer = TITLE | {"de": "Sommer"}
    old = _report("nr", 5214, votes, [b], downloaded="2026-06-20T08:00:00+00:00", title=summer)
    _write(folder, old)
    return title, label


def test_search_files_and_head(folder):
    files = combine(folder)
    assert sorted(k for k in files if k.startswith("search-")) == [
        f"search-{lang}.json" for lang in SEARCH_LANGS
    ]
    doc = files["search-fr.json"]
    assert (doc["id"], doc["kind"], doc["lang"]) == ("search-fr", "search", "fr")
    assert doc["columns"] == list(SEARCH_COLUMNS)
    assert doc["sessions"] == {"nr": [5215], "sr": [5215]}
    assert doc["source"]["sr"] == {
        "name": "Parlamentsdienste",
        "downloadedAt": "2026-10-06T08:00:00+00:00",
        "rulesVersion": "0.11.0",
    }
    assert doc["topicFieldsVersion"] == "0.2.0"
    assert doc["topicFields"][1] == {"id": "health", "label": "Santé"}
    # Geschäfte mit Abstimmung (auch gefilterte), aufsteigend nach ID; ohne Geschäft nicht
    assert [row[0] for row in doc["businesses"]] == [20260001, 20260002, 20260003, 20260004]


def test_search_counts_per_report(folder):
    _multilingual(folder)
    rows = _rows(combine(folder)["search-de.json"])
    # Reihenfolge der Schlüssel: Session, dann NR vor SR; alle Abstimmungen, auch gefilterte
    assert list(rows[20260001]["votes"].items()) == [("nr-5214", 1), ("nr-5215", 2), ("sr-5215", 1)]
    assert rows[20260002]["votes"] == {"nr-5215": 1}  # gefiltert zählt
    assert rows[20260004]["votes"] == {"sr-5215": 1}
    assert rows[20260001]["last"] == 5215
    assert all(n > 0 for r in rows.values() for n in r["votes"].values())
    # Summe je Geschäft wie totals.votes der Schale
    shard = _business_of(combine(folder), 20260001)
    assert sum(rows[20260001]["votes"].values()) == sum(
        t["votes"] for t in shard["totals"].values()
    )


def test_search_entry_from_latest_report(folder):
    rows = _rows(combine(folder)["search-de.json"])
    # SR hat den jüngeren Abruf: Titel und Felder von dort, wie in businesses/<k>.json
    assert rows[20260001]["title"] == "Neuer Titel"
    assert rows[20260001]["topicFields"] == ["health", "finance"]
    assert rows[20260001]["type"] == "Geschäft des Bundesrats"
    assert rows[20260001]["number"] == "26.001"
    # Sprache fehlt im Eintrag: null, kein Ersatz aus einer anderen Sprache
    assert _rows(combine(folder)["search-it.json"])[20260001]["title"] is None


def test_search_languages_unchanged_and_no_names(tmp_path):
    title, label = _multilingual(tmp_path)
    files = combine(tmp_path)
    for lang in SEARCH_LANGS:
        doc = files[f"search-{lang}.json"]
        row = _rows(doc)[20260001]
        assert row["title"] == title[lang]  # amtlich, unverändert (auch Leerzeichen)
        assert row["type"] == label[lang]
        assert row["last"] == 5214
        text = json.dumps(doc, ensure_ascii=False)
        assert "Mitglied" not in text and "author" not in text
        assert "http" not in text and "Zusammenfassung" not in text


def test_search_written_compact_and_replaced(folder):
    (folder / "search-en.json").write_text("{}", encoding="utf-8")
    (folder / "search-notes.json").write_text("{}", encoding="utf-8")
    write_combined(folder)
    assert not (folder / "search-en.json").exists()
    assert (folder / "search-notes.json").exists()  # fremde Datei bleibt
    text = (folder / "search-de.json").read_text(encoding="utf-8")
    assert "\n" not in text and ", " not in text and not text.endswith("\n")
    assert json.loads(text) == combine(folder)["search-de.json"]


def test_search_topic_versions_conflict(folder):
    old = _report("nr", 5214, [_vote(9, 20260001, "2026-06-02T09:00:00")],
                  [_business(20260001, [])], title=TITLE | {"de": "Sommer"})  # fmt: skip
    old["topicFields"] = {"version": "0.1.0", "fields": FIELDS}
    _write(folder, old)
    with pytest.raises(CombineError, match="Suchindex"):
        combine(folder)


# Stand heute (Regeln 0.18.0) --------------------------------------------------------------------


def _drafts(*keys):
    return [
        {
            "number": 1,
            "title": {"de": "Bundesbeschluss über den Kredit", "fr": None, "it": None},
            "firstCouncil": "NR",
            "decisions": [
                {"date": f"2026-09-{15 + i}", "council": c, "key": k, "name": {}}
                for i, (c, k) in enumerate(keys)
            ],
        }
    ]


OPEN = _drafts(("NR", "1101029"))
AGREED = _drafts(("NR", "1101029"), ("SR", "1101065"))


@pytest.fixture
def stand_folder(folder):
    """20260001 in beiden Räten, der SR-Bericht ist jünger."""
    for name in ("nr-5215.json", "sr-5215.json"):
        r = json.loads((folder / name).read_text(encoding="utf-8"))
        for b in r["businesses"].values():
            b["type"]["code"] = "GESCHAEFTDESBUNDESRA"
            b["status"] = {"de": "In Kommission"}
            b["drafts"] = OPEN
        (folder / name).write_text(json.dumps(r), encoding="utf-8")
    return folder


def _open_file(folder, council, bid, at, drafts=AGREED, status="Erledigt"):
    data = {
        "id": f"{council}-leg52-open",
        "kind": "openBusinesses",
        "council": council.upper(),
        "legislature": 52,
        "source": {"name": "Parlamentsdienste", "downloadedAt": at, "snapshot": "x"},
        "businesses": {str(bid): {"downloadedAt": at, "status": {"de": status}, "drafts": drafts}},
    }
    (folder / f"{council}-leg52-open.json").write_text(json.dumps(data), encoding="utf-8")


def _shard_entry(files, bid):
    return files[f"businesses/{shard_of(bid)}.json"]["businesses"][str(bid)]


def test_stand_without_open_files(stand_folder):
    """Ältere Releases ohne <rat>-leg<n>-open.json: Stand aus dem jüngsten Bericht."""
    files = combine(stand_folder)
    e = _shard_entry(files, 20260001)
    assert e["stand"] == [
        {"number": 1, "state": "open", "reason": "acceptedOnce", "next": "SR",
         "date": "2026-09-15"}
    ]  # fmt: skip
    assert e["standAsOf"] == "2026-10-06T08:00:00+00:00"
    s = files["stand-5215.json"]
    assert (s["id"], s["kind"], s["sessionId"]) == ("stand-5215", "stand", 5215)
    assert list(s["businesses"]) == ["20260001", "20260002", "20260003", "20260004"]
    assert s["businesses"]["20260001"] == {k: e[k] for k in ("stand", "standAsOf")}


def test_stand_without_drafts(folder):
    """Berichte vor Regeln 0.15.0 führen keine Entwürfe: leere Liste, kein Abbruch."""
    assert _shard_entry(combine(folder), 20260001)["stand"] == []


def test_stand_uses_newest_state(stand_folder):
    before = combine(stand_folder)
    _open_file(stand_folder, "nr", 20260001, "2026-12-21T06:05:00+00:00")
    _open_file(stand_folder, "sr", 20260001, "2026-12-20T06:05:00+00:00", OPEN, "Im Rat")
    files = combine(stand_folder)
    e = _shard_entry(files, 20260001)
    assert [x["state"] for x in e["stand"]] == ["decided"]
    assert e["standAsOf"] == "2026-12-21T06:05:00+00:00"
    assert e["business"]["status"] == {"de": "Erledigt"} and e["business"]["drafts"] == AGREED
    # nur Status und Entwürfe: übrige Angaben, Sessionsdateien und Stories bleiben gleich
    old = _shard_entry(before, 20260001)
    assert {k: v for k, v in e["business"].items() if k not in ("status", "drafts")} == {
        k: v for k, v in old["business"].items() if k not in ("status", "drafts")
    }
    assert list(e["business"]) == list(old["business"])
    assert e["source"] == old["source"]
    changed = {k for k in files if files[k] != before[k]}
    assert changed == {f"businesses/{shard_of(20260001)}.json", "stand-5215.json"}


def test_stand_closed_after_newer_state(stand_folder):
    """Überwiesenes Postulat, seither abgeschrieben: closed in Schale und stand-<id>.json."""
    for name in ("nr-5215.json", "sr-5215.json"):
        r = json.loads((stand_folder / name).read_text(encoding="utf-8"))
        for b in r["businesses"].values():
            b["type"]["code"] = "POSTULAT"
        (stand_folder / name).write_text(json.dumps(r), encoding="utf-8")
    accepted = _drafts(("NR", "1101015"))
    _open_file(stand_folder, "nr", 20260001, "2026-12-20T06:05:00+00:00", accepted, "Überwiesen")
    assert _shard_entry(combine(stand_folder), 20260001)["stand"][0]["state"] == "mandate"
    written_off = _drafts(("NR", "1101015"), ("NR", "1101010"))
    _open_file(stand_folder, "nr", 20260001, "2026-12-21T06:05:00+00:00", written_off)
    files = combine(stand_folder)
    expected = [{"number": 1, "state": "closed", "reason": "writtenOff", "next": None,
                 "date": "2026-09-16"}]  # fmt: skip
    assert _shard_entry(files, 20260001)["stand"] == expected
    assert files["stand-5215.json"]["businesses"]["20260001"]["stand"] == expected


def test_stand_ignores_older_state(stand_folder):
    _open_file(stand_folder, "nr", 20260001, "2026-10-05T09:00:00+00:00")  # älter als SR-Bericht
    e = _shard_entry(combine(stand_folder), 20260001)
    assert e["stand"][0]["state"] == "open"
    assert e["standAsOf"] == "2026-10-06T08:00:00+00:00"


def test_stand_contradiction_is_logged(stand_folder, capsys):
    _open_file(stand_folder, "nr", 20260001, "2026-12-21T06:05:00+00:00", OPEN)
    assert _shard_entry(combine(stand_folder), 20260001)["stand"] == []
    assert "1 Geschäfte nach den Beschlüssen offen" in capsys.readouterr().out


def test_stand_files_are_replaced_and_stable(stand_folder):
    (stand_folder / "stand-4999.json").write_text("{}", encoding="utf-8")
    write_combined(stand_folder)
    assert not (stand_folder / "stand-4999.json").exists()
    first = (stand_folder / "stand-5215.json").read_bytes()
    assert b"\n" not in first
    write_combined(stand_folder)
    assert (stand_folder / "stand-5215.json").read_bytes() == first


def test_open_file_must_match_its_name(stand_folder):
    _open_file(stand_folder, "nr", 20260001, "2026-12-21T06:05:00+00:00")
    (stand_folder / "nr-leg52-open.json").rename(stand_folder / "sr-leg52-open.json")
    with pytest.raises(CombineError, match="passt nicht"):
        combine(stand_folder)
