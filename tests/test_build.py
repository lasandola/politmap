"""Auswertung einer Legislatur: gemeinsame Achse, Sessionen, Sachbereiche, Index."""

import json
from datetime import date

import polars as pl
import pytest
from test_metrics import PATTERNS, RULES, _ballots, _report_tables, _vote

from pipeline import build
from pipeline.councils import council
from pipeline.metrics.coalitions import analyze

NR = council("NR")
SESSIONS = [
    {"id": 5215, "name": "Herbstsession 2026", "legislature": 52, "start": "2026-09-07",
     "end": "2026-09-25"},
    {"id": 5216, "name": "Wintersession 2026", "legislature": 52, "start": "2026-11-30",
     "end": "2026-12-18"},
    # liegt in der Zukunft: wird nicht geladen
    {"id": 5217, "name": "Frühjahrssession 2027", "legislature": 52, "start": "2027-03-01",
     "end": "2027-03-19"},
]  # fmt: skip
TOPICS = {1: ["1"], 2: ["1", "2"]}  # Geschäft -> Sachbereiche


def _business_tables(bid: int) -> dict[str, pl.DataFrame]:
    langs = ("de", "fr", "it")
    return {
        "businesses": pl.DataFrame(
            [
                {
                    "business_id": bid,
                    "number": f"26.00{bid}",
                    "type_key": "1",
                    "status_key": "1",
                    "author_kind": "federal_council",
                    "author_council": None,
                    "author_group": None,
                }
            ],
            schema_overrides={"author_council": pl.String, "author_group": pl.String},
        ),
        "business_texts": pl.DataFrame(
            [
                {
                    "business_id": bid,
                    "lang": lang,
                    "title": f"Geschäft {bid}",
                    "type_name": "Geschäft des Bundesrates",
                    "type_abbr": "BRG",
                    "status_name": "Im Rat",
                    "summary_html": "<p>Amtlich</p>",
                    "authority": "EDI",
                    "message_url": None,
                    "author_label": None,
                }
                for lang in langs
            ],
            schema_overrides={"message_url": pl.String, "author_label": pl.String},
        ),
        "business_topics": pl.DataFrame(
            [{"business_id": bid, "topic_key": t} for t in TOPICS[bid]]
        ),
        "topic_names": pl.DataFrame(
            [
                {"topic_key": t, "lang": lang, "name": f"Thema {t}"}
                for t in ("1", "2")
                for lang in langs
            ]
        ),
        "business_committees": pl.DataFrame(
            schema={
                "business_id": pl.Int64,
                "lang": pl.String,
                "council": pl.String,
                "name": pl.String,
                "abbreviation": pl.String,
                "organ_id": pl.Int64,
                "role": pl.String,
                "ended": pl.Boolean,
            }
        ),
    }


def _session_tables(meta: dict, patterns: list[dict], offset: int, bid: int) -> dict:
    ballots, votes = [], []
    for i, pattern in enumerate(patterns, start=1 + offset):
        b = _ballots(i, pattern)
        ballots += b
        votes.append(_vote(i, b))
    tables = _report_tables((pl.DataFrame(votes), pl.DataFrame(ballots)))
    tables["votes"] = tables["votes"].with_columns(
        session_id=pl.lit(meta["id"]), business_id=pl.lit(bid)
    )
    tables["session"] = pl.DataFrame(
        [
            {
                "id": meta["id"],
                "name": meta["name"],
                "legislature": 52,
                "start": meta["start"],
                "end": meta["end"],
                "council": "NR",
                "type": "1",
            }
        ]
    )
    tables["session_titles"] = pl.DataFrame(
        [{"lang": lang, "title": meta["name"]} for lang in ("de", "fr", "it")]
    )
    return tables | _business_tables(bid)


@pytest.fixture
def built(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    tables, folders = {}, {}
    # Zweite Session nur mit einem Teil der Muster: Eigene Achse wiche ab.
    specs = {5215: (PATTERNS, 0, 1), 5216: (PATTERNS[:4], 100, 2)}
    for s in SESSIONS[:2]:
        folder = raw / "parl_ws" / "nr" / f"session_{s['id']}" / f"2026120{s['id'] % 10}T160000Z"
        folder.mkdir(parents=True)
        folders[s["id"]] = folder
        tables[folder] = _session_tables(s, *specs[s["id"]])
    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(build, "today", lambda: date(2026, 12, 6))
    monkeypatch.setattr(build.parl_ws, "list_sessions", lambda leg: SESSIONS)
    monkeypatch.setattr(build, "snapshot_for", lambda c, s, **_: folders[s["id"]])
    monkeypatch.setattr(build.transform, "load_session", lambda folder, c: tables[folder])
    monkeypatch.setattr(build.transform, "write_clean", lambda *a: None)
    out = tmp_path / "web"
    previous = tmp_path / "previous"
    previous.mkdir()
    # Letzter Lauf: Abstimmung 1 war anders eingeordnet, Zentrum war RL.
    old = {"id": "nr-5215", "groups": [], "axis": {"centerGroup": "RL"}, "votes": [
        {"id": "1", "coalitionType": "undetermined"}, {"id": "999", "coalitionType": "one_camp"}
    ]}  # fmt: skip
    (previous / "nr-5215.json").write_text(json.dumps(old), encoding="utf-8")
    meta = build.build_legislature(NR, 52, RULES, out, previous)
    reports = {
        f.stem: json.loads(f.read_text(encoding="utf-8"))
        for f in out.glob("nr-*.json")
        if not f.name.endswith((".head.json", "-open.json"))
    }
    return meta, reports, out, tables


def test_build_writes_all_scopes(built):
    meta, reports, _, _ = built
    assert set(reports) == {"nr-5215", "nr-5216", "nr-leg52", "nr-leg52-t1", "nr-leg52-t2"}
    assert meta["report_id"] == "nr-leg52"
    assert meta["snapshots"] == [
        "nr/session_5215/20261205T160000Z",
        "nr/session_5216/20261206T160000Z",
    ]
    leg = reports["nr-leg52"]
    assert leg["kind"] == "legislature" and leg["sessions"] == ["nr-5215", "nr-5216"]
    # Laufende Legislatur ist vorläufig, auch wenn eine Session abgeschlossen ist.
    assert leg["status"] == "provisional"
    assert reports["nr-5215"]["status"] == "final"
    assert leg["source"]["snapshots"] == {
        "nr-5215": "20261205T160000Z",
        "nr-5216": "20261206T160000Z",
    }


def test_build_exports_open_businesses(built, tmp_path):
    """Datei pro Rat für combine, auch ohne Snapshot, im Release (reports) und im Vergleich.
    Mit Snapshot stammt die Kennung des Release aus dem neusten Abruf, und er wird gepackt."""
    meta, _, out, _ = built
    assert "nr-leg52-open.json" in meta["reports"]
    assert json.loads((out / "nr-leg52-open.json").read_text("utf-8"))["businesses"] == {}

    snap = tmp_path / "raw" / "parl_ws" / "nr" / "businesses_leg52" / "20261207T060500Z"
    (snap / "businesses").mkdir(parents=True)
    for lang in ("de", "fr", "it"):
        env = {
            "downloaded_at": "2026-12-07T06:05:00+00:00",
            "payload": {"id": 1, "currentStatus": {"name": "Erledigt"}, "drafts": []},
        }
        (snap / "businesses" / f"1_{lang}.json").write_text(json.dumps(env), encoding="utf-8")
    again = build.build_legislature(NR, 52, RULES, out)
    assert again["snapshots"] == [*meta["snapshots"], f"nr/businesses_leg52/{snap.name}"]
    assert again["snapshot"] == snap.name
    leg = json.loads((out / "nr-leg52.json").read_text("utf-8"))
    assert leg["source"]["snapshot"] == snap.name
    assert set(leg["source"]["snapshots"]) == {"nr-5215", "nr-5216"}
    data = json.loads((out / "nr-leg52-open.json").read_text("utf-8"))
    assert data["businesses"]["1"]["status"]["de"] == "Erledigt"
    # Sessionsberichte bleiben, wie sie sind
    report = json.loads((out / "nr-5215.json").read_text("utf-8"))
    assert report["businesses"]["1"]["status"]["de"] == "Im Rat"


def test_open_businesses_loaded_only_with_refresh(tmp_path, monkeypatch):
    """Geladen wird nur, wenn der Lauf Sessionen neu lädt; schon neu Geladenes zählt als frisch."""
    calls = []
    monkeypatch.setattr(
        build.open_businesses, "update", lambda *a: calls.append((a[3], a[5])) or (None, {})
    )
    reports = [{"businesses": {"1": {}}}, {"businesses": {"2": {}}}]
    folders = [tmp_path / "20261205T060000Z", tmp_path / "20261221T060001Z"]
    for fetch in (False, True):
        build._open_businesses(
            NR, 52, RULES, reports, folders, "20261221T060000Z", fetch=fetch, reuse=None
        )
    assert [c[0] for c in calls] == [{2}, {2}]
    assert calls[0][1] is None and calls[1][1]["enabled"] is True


def test_build_adds_patterns_from_legislature(built):
    """Vision PR 1: Sessionen zählen die Muster der Legislatur, Verlauf im Legislaturexport."""
    _, reports, _, _ = built
    leg = reports["nr-leg52"]
    items = leg["patterns"]["items"]
    assert leg["patterns"]["basis"] == "nr-leg52" and 0 < len(items) <= 4
    for sid in ("nr-5215", "nr-5216"):
        p = reports[sid]["patterns"]
        assert [i["majority"] for i in p["items"]] == [i["majority"] for i in items]
        counted = reports[sid]["totals"]["counted"]
        assert sum(i["count"] for i in p["items"]) + p["other"]["count"] == counted
        # zwei Sessionen: kein Band (mindestens drei frühere nötig)
        assert reports[sid]["crossCampScale"] is None
    for i in items:
        assert i["count"] == sum(reports[s]["patterns"]["items"][i["index"]]["count"]
                                 for s in ("nr-5215", "nr-5216"))  # fmt: skip
    assert [p["sessionId"] for p in leg["perSession"]] == ["nr-5215", "nr-5216"]
    assert reports["nr-leg52-t1"]["patterns"]["basis"] == "nr-leg52"


def test_changes_against_previous_run_are_listed(built):
    meta, reports, _, _ = built
    assert set(meta["changes"]) == {"nr-5215"}
    diff = meta["changes"]["nr-5215"]
    after = next(v["coalitionType"] for v in reports["nr-5215"]["votes"] if v["id"] == "1")
    assert diff["votes"] == [{"id": "1", "before": "undetermined", "after": after}]
    assert diff["center"] == {"before": "RL", "after": "M-E"}
    assert diff["order"]["before"] == []


def test_no_changes_without_difference(built):
    _, reports, _, _ = built
    same = reports["nr-5216"]
    assert build.classification_changes(same, same) is None
    assert build.classification_changes(None, same) is None


def test_sessions_use_legislature_axis(built):
    _, reports, _, _ = built
    for r in reports.values():
        assert r["axisSessions"] == ["nr-5215", "nr-5216"]
    leg = reports["nr-leg52"]
    positions = {g["code"]: g["axisPosition"] for g in leg["groups"]}
    for sid in ("nr-5215", "nr-5216", "nr-leg52-t1", "nr-leg52-t2"):
        r = reports[sid]
        assert r["axisBasis"] == "nr-leg52"
        assert {g["code"]: g["axisPosition"] for g in r["groups"]} == positions
        assert r["axis"]["centerGroup"] == leg["axis"]["centerGroup"]


def test_session_axis_alone_would_differ(built):
    """Kontrolle des Testaufbaus: Ohne Basis ergäbe die zweite Session eine andere Achse."""
    _, reports, _, tables = built
    t = next(t for t in tables.values() if t["session"]["id"][0] == 5216)
    own = analyze(t["votes"], t["ballots"], RULES)
    shared = {g["code"]: g["axisPosition"] for g in reports["nr-5216"]["groups"]}
    assert {g: round(own.coords[g], 4) for g in own.groups} != shared


def test_counts_add_up_across_scopes(built):
    _, reports, _, _ = built
    leg = reports["nr-leg52"]
    sessions = [reports["nr-5215"], reports["nr-5216"]]
    for key in ("votes", "counted", "filtered"):
        assert leg["totals"][key] == sum(s["totals"][key] for s in sessions)
    # Jede Abstimmung ist in Session und Legislatur gleich eingeordnet.
    by_id = {v["id"]: v["coalitionType"] for s in sessions for v in s["votes"]}
    assert {v["id"]: v["coalitionType"] for v in leg["votes"]} == by_id
    assert reports["nr-leg52-t1"]["totals"]["votes"] == leg["totals"]["votes"]
    assert reports["nr-leg52-t2"]["totals"]["votes"] == reports["nr-5216"]["totals"]["votes"]
    assert reports["nr-leg52-t2"]["topicId"] == "2"


def test_aggregates_are_compact(built):
    _, reports, _, _ = built
    for rid in ("nr-leg52", "nr-leg52-t1"):
        r = reports[rid]
        assert "sittingDays" not in r and r["source"]["snapshotUrl"] is None
        assert "lastVoteAt" not in r
        assert all("groups" not in v and v["sessionId"].startswith("nr-52") for v in r["votes"])
        assert all("values" not in c for c in r["cohesion"])
        assert all("officialSummaryHtml" not in b for b in r["businesses"].values())
    session = reports["nr-5215"]
    assert session["sittingDays"] and all("groups" in v for v in session["votes"])
    last = max(session["votes"], key=lambda v: (v["start"], int(v["id"])))
    assert session["lastVoteAt"].startswith(last["start"][:19])
    assert session["lastVoteAt"][19:] in ("+01:00", "+02:00")
    assert session["businesses"]["1"]["officialSummaryHtml"]["de"] == "<p>Amtlich</p>"


def test_council_index_with_legislature(built):
    _, _, out, _ = built
    index = json.loads((out / "index-nr.json").read_text(encoding="utf-8"))
    (leg,) = index["legislatures"]
    assert leg["id"] == "nr-leg52" and leg["status"] == "provisional"
    assert [s["id"] for s in leg["sessions"]] == ["nr-5215", "nr-5216"]
    assert {s["axisBasis"] for s in leg["sessions"]} == {"nr-leg52"}
    assert leg["counted"] == sum(s["counted"] for s in leg["sessions"])
    # Muster und Verlauf aus dem Legislaturexport, ohne Massstab (Vision PR 3)
    report = json.loads((out / "nr-leg52.json").read_text(encoding="utf-8"))
    items = report["patterns"]["items"]
    assert leg["patterns"]["items"] == [{k: v for k, v in i.items() if k != "scale"} for i in items]
    assert leg["patterns"]["coverage"] == {
        k: report["patterns"]["coverage"][k] for k in ("count", "share")
    }
    assert leg["patterns"]["other"] == report["patterns"]["other"]
    assert leg["headline"] == report["headline"]
    assert leg["perSession"] == report["perSession"]
    # Seite der Mehrheit als Kopie für die Startseite (Regeln 0.13.0)
    assert report["majoritySide"] is not None
    assert leg["majoritySide"] == report["majoritySide"]
    topics = {t["id"]: t["counts"] for t in index["topics"]}
    # Sachbereichsberichte zählen nicht selbst, nur Sessionen und Legislatur.
    assert set(topics["1"]) == {"nr-5215", "nr-5216", "nr-leg52"}
    assert set(topics["2"]) == {"nr-5216", "nr-leg52"}
    # Die alte Sessionsliste enthält nur Sessionen.
    legacy = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in legacy["sessions"]] == ["nr-5215", "nr-5216"]


def test_combine_rejects_duplicate_votes(built):
    _, _, _, tables = built
    t = next(iter(tables.values()))
    with pytest.raises(ValueError, match="mehreren Sessionen"):
        build.combine([t, t])


@pytest.mark.parametrize(("downloaded", "reused"), [("2026-09-26", True), ("2026-09-25", False)])
def test_closed_session_snapshot_is_reused(tmp_path, monkeypatch, downloaded, reused):
    snap = tmp_path / "20260926T060000Z"
    snap.mkdir()
    payload = {"downloaded_at": f"{downloaded}T06:00:00+00:00"}
    (snap / "session.json").write_text(json.dumps(payload), encoding="utf-8")
    fresh = tmp_path / "neu"
    monkeypatch.setattr(build.parl_ws, "latest_snapshot", lambda c, sid: snap)
    monkeypatch.setattr(build.parl_ws, "fetch_session_record", lambda c, s: fresh)
    assert build.snapshot_for(NR, SESSIONS[0]) == (snap if reused else fresh)
    # Zeitplan: fällige Sessionen immer neu laden (Supervision AN1)
    assert build.snapshot_for(NR, SESSIONS[0], refresh=True) == fresh


def test_without_previous_run_no_comparison(built, tmp_path, capsys):
    meta, _, _, _ = built
    assert meta["changes"] is not None
    meta = build.build_legislature(NR, 52, RULES, tmp_path / "neu")
    assert meta["changes"] is None
    assert "Kein Vergleich" in capsys.readouterr().out


def test_changes_record(tmp_path):
    """Änderungsliste für den Release: Basis und Regelstand beider Seiten (Supervision AK1)."""
    import json

    from pipeline.cli import _changes_record
    from pipeline.config import load_rules

    meta = {"report_id": "nr-leg52", "changes": None, "comparedWith": None}
    rec = _changes_record(meta, tmp_path)
    assert rec["comparedWith"] is None and rec["rulesVersion"]["comparedWith"] is None
    old = {"source": {"rulesVersion": "0.9.2"}}
    (tmp_path / "nr-leg52.json").write_text(json.dumps(old), encoding="utf-8")
    meta = {"report_id": "nr-leg52", "changes": {"nr-5216": {}}, "comparedWith": "daten-x"}
    rec = _changes_record(meta, tmp_path)
    assert rec["rulesVersion"] == {"current": load_rules().version, "comparedWith": "0.9.2"}
    assert rec["changes"] == {"nr-5216": {}}


def test_index_patterns_without_patterns():
    # Ältere Legislaturexporte ohne Muster: Index bleibt wie bisher.
    from pipeline.export.session import _index_patterns

    assert _index_patterns({"id": "nr-leg52"}) == {}


def test_majority_side_sessions_add_up(built):
    # Gemeinsame Achse: Seiten in Session und Legislatur gleich, Anzahlen ergeben zusammen
    # die Legislatur (Regeln 0.13.0)
    _, reports, _, _ = built
    leg = reports["nr-leg52"]["majoritySide"]
    sessions = [reports[s]["majoritySide"] for s in ("nr-5215", "nr-5216")]
    assert leg["counted"] == reports["nr-leg52"]["totals"]["counted"]
    for key in ("left", "right", "even"):
        assert leg[key]["count"] == sum(s[key]["count"] for s in sessions)
    for key in ("left", "right"):
        assert all(s[key]["groups"] == leg[key]["groups"] for s in sessions)
        assert leg[key]["groups"]
    assert "majoritySide" in reports["nr-leg52-t1"]


def test_heads_are_reports_without_lists(built):
    # Kopfdateien für Startseite und Legislaturbilanz: Bericht ohne votes und businesses
    meta, reports, out, _ = built
    assert meta["heads"] == ["nr-5215.head.json", "nr-5216.head.json", "nr-leg52.head.json"]
    assert not set(meta["heads"]) & set(meta["reports"])
    for name in meta["heads"]:
        head = json.loads((out / name).read_text(encoding="utf-8"))
        full = reports[name.removesuffix(".head.json")]
        assert head == {k: v for k, v in full.items() if k not in ("votes", "businesses")}
        assert "votes" in full and "businesses" in full


def test_heads_do_not_count_as_changed_reports(built, tmp_path):
    # Ein früherer Release mit Kopfdateien gilt nicht als «entfallene Berichte».
    import shutil

    from pipeline.schedule import changed_reports

    meta, _, out, _ = built
    previous = tmp_path / "release"
    previous.mkdir()
    for name in meta["reports"] + meta["heads"]:  # wie berichte.tar.gz
        shutil.copy(out / name, previous / name)
    assert changed_reports(previous, out, meta["reports"])[0] is False
