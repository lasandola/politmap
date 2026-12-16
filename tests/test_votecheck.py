"""Kurze Prüfung an Sessionstagen (15./16.12.2026): monitor check, due --after-check und
abstimmungen.json. ws.parl.ch ist hier nicht erreichbar: Schnittstelle über httpx.MockTransport."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline import cli, votecheck
from pipeline.councils import council, councils
from pipeline.schedule import after_check, changed_vote_ids, export_info, load_schedule
from pipeline.sources import parl_ws

WINTER = {
    "id": 5216,
    "name": "Wintersession 2026",
    "legislature": 52,
    "start": "2026-11-30T00:00:00",
    "end": "2026-12-18T00:00:00",
}
AUTUMN = {**WINTER, "id": 5215, "name": "Herbstsession 2026", "start": "2026-09-07"}
AUTUMN["end"] = "2026-09-25"
FROM = "08:00"


def _zurich(y, m, d, hh, mm) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=votecheck.ZURICH)


# --- Zeitplan ---------------------------------------------------------------------------------


def test_schedule_checks_block():
    sched = load_schedule()
    checks = sched["checks"]
    assert checks["interval_minutes"] % 15 == 0 and checks["interval_minutes"] > 0
    for key in ("from", "until"):
        datetime.strptime(checks[key], "%H:%M")
    assert checks["from"] < checks["until"]
    assert checks["night_grace_minutes"] > 0
    assert export_info(sched)["checks"] == {
        "intervalMinutes": checks["interval_minutes"],
        "from": checks["from"],
        "until": checks["until"],
        "nightGraceMinutes": checks["night_grace_minutes"],
    }


def test_running_sessions_without_day_after():
    names = lambda now: [s["id"] for s in votecheck.running_sessions([AUTUMN, WINTER], now, FROM)]  # noqa: E731
    assert names(_zurich(2026, 11, 30, 9, 0)) == [5216]
    assert names(_zurich(2026, 12, 18, 22, 45)) == [5216]
    # Tag nach dem Ende: tagsüber keine Prüfung (der volle Schlusslauf genügt)
    assert names(_zurich(2026, 12, 19, 9, 0)) == []
    # Nach Mitternacht zählt der Vortag (Nachtsitzung), bis zum Beginn des Fensters
    assert names(_zurich(2026, 12, 19, 0, 30)) == [5216]
    assert names(_zurich(2026, 12, 19, 7, 59)) == [5216]
    assert names(_zurich(2026, 11, 30, 0, 30)) == [5216]  # erster Tag selbst
    assert names(_zurich(2026, 11, 29, 23, 0)) == []


def test_after_check():
    sessions = [AUTUMN, WINTER]
    due, reason = after_check(sessions, _zurich(2026, 12, 15, 10, 15), FROM)
    assert [s["id"] for s in due] == [5216] and reason == "neue Abstimmungen (Prüfen)"
    assert after_check(sessions, _zurich(2026, 12, 19, 10, 15), FROM)[0] == []
    assert [s["id"] for s in after_check(sessions, _zurich(2026, 12, 19, 0, 15), FROM)[0]] == [5216]
    assert after_check(sessions, _zurich(2027, 1, 5, 10, 0), FROM) == (
        [],
        "keine laufende Session (Prüfen)",
    )


def test_due_after_check_cli(monkeypatch, capsys):
    from pipeline import schedule

    today = datetime.now(schedule.ZURICH).date()
    running = {**WINTER, "start": str(today - timedelta(days=1)), "end": str(today)}
    monkeypatch.setattr(parl_ws, "sessions_from", lambda min_id: [running])
    monkeypatch.setattr("sys.argv", ["monitor", "due", "--after-check"])
    cli.main()
    out = capsys.readouterr()
    lines = out.out.splitlines()
    assert lines[0] == "planned="  # kein Termin, kein Überspringen (BM2)
    jobs = json.loads(lines[-1])
    assert {j["council"] for j in jobs} >= {"nr"}
    assert all(j["refresh"] == "5216" for j in jobs)
    assert "neue Abstimmungen (Prüfen)" in out.err


def test_due_after_check_excludes_slot(monkeypatch):
    monkeypatch.setattr("sys.argv", ["monitor", "due", "--after-check", "--slot", "13:30"])
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 2


# --- Vergleich -----------------------------------------------------------------------------


def test_compare():
    names = {"5216": "Wintersession 2026"}
    lines, new = votecheck.compare("nr", names, {"5216": [1, 2, 3]}, {"5216": [1, 2, 3]})
    assert not new and lines == [
        "nr Wintersession 2026 (5216): keine neuen Abstimmungen (3 bekannt)"
    ]
    lines, new = votecheck.compare("nr", names, {"5216": [1, 2, 4, 5]}, {"5216": [1, 2, 3]})
    assert new and lines == [
        "nr Wintersession 2026 (5216): 2 neue Abstimmungen",
        "nr Wintersession 2026 (5216): 1 entfallene Abstimmungen (Korrektur)",
    ]
    _, new = votecheck.compare("nr", names, {"5216": [1, 2]}, {"5216": [1, 2, 3]})
    assert new  # nur entfallen: auch neu (Korrektur)
    lines, new = votecheck.compare("nr", names, {"5216": [7]}, None)
    assert new and lines[0] == "nr: kein abstimmungen.json im letzten Release"
    lines, new = votecheck.compare("nr", names, {"5216": [7]}, {"5215": [1]})
    assert new and "Session nicht im letzten Release" in lines[0]
    # Rat ohne Abstimmungen in der Session: nichts abzurufen, kein Fehler
    lines, new = votecheck.compare("sr", names, {"5216": []}, None)
    assert not new and lines[-1].endswith("keine neuen Abstimmungen (0 bekannt)")


def test_read_rejects_other_council(tmp_path):
    path = votecheck.write(tmp_path / "abstimmungen-nr.json", "sr", "S", {5216: [1]})
    with pytest.raises(ValueError, match="Rat"):
        votecheck.read(path, "nr")
    assert votecheck.read(tmp_path / "fehlt.json", "nr") is None


def test_record_is_sorted():
    rec = votecheck.record("nr", "20261215T120000Z", {5216: [3, 1, 2], 5101: [9]})
    assert list(rec["sessions"]) == ["5101", "5216"]
    assert rec["sessions"]["5216"] == [1, 2, 3]


def test_changed_vote_ids(tmp_path):
    cur = votecheck.write(tmp_path / "cur.json", "nr", "S2", {5216: [1, 2]})
    same = votecheck.write(tmp_path / "same.json", "nr", "S1", {5215: [9], 5216: [1, 2]})
    other = votecheck.write(tmp_path / "other.json", "nr", "S1", {5216: [1]})
    assert changed_vote_ids(None, cur) == (True, "abstimmungen.json fehlt im letzten Release")
    assert changed_vote_ids(same, cur) == (False, "abstimmungen.json unverändert")
    assert changed_vote_ids(other, cur) == (True, "andere Kennungen in abstimmungen.json: 5216")


# --- Vorabfrage gegen eine nachgebildete Schnittstelle ------------------------------------------


def _page(content: list[dict]) -> dict:
    return {"content": content, "page": {"hasNext": False, "totalElements": len(content)}}


def _api(sessions: list[dict], nc: dict[int, list[int]], cs: list[dict], calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        path = request.url.path
        if path == "/api/v1/sessions":
            return httpx.Response(200, json=_page(sessions))
        if path.endswith("/votes-nc"):
            assert request.url.params["include"] == "id"
            sid = int(path.split("/")[-2])
            return httpx.Response(200, json=_page([{"id": i} for i in nc.get(sid, [])]))
        if path == "/api/v1/votes-cs":
            assert request.url.params["include"] == "id,start"
            return httpx.Response(200, json=_page(cs))
        return httpx.Response(404)

    return httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(handler))


CS_INDEX = [
    {"id": 900, "start": "2026-09-10T09:00:00"},
    {"id": 1001, "start": "2026-12-15T10:00:00"},
    {"id": 1002, "start": "2026-12-16T10:00:00"},
]


@pytest.fixture
def no_raw(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("monitor check darf keine Rohdaten schreiben")

    monkeypatch.setattr(parl_ws, "store_raw", forbidden)


def test_run_check_nr_and_sr(tmp_path, no_raw):
    calls: list[httpx.Request] = []
    client = _api([AUTUMN, WINTER], {5216: [11, 12, 13]}, CS_INDEX, calls)
    votecheck.write(tmp_path / "abstimmungen-nr.json", "nr", "S", {5216: [11, 12, 13]})
    votecheck.write(tmp_path / "abstimmungen-sr.json", "sr", "S", {5216: [1001]})
    now = _zurich(2026, 12, 16, 11, 0)
    lines, new = votecheck.run_check(client, councils(), tmp_path, now, load_schedule())
    assert new
    assert "nr Wintersession 2026 (5216): keine neuen Abstimmungen (3 bekannt)" in lines
    assert "sr Wintersession 2026 (5216): 1 neue Abstimmungen" in lines
    # Nur Kennungen: kein Abruf von Einzelstimmen oder Geschäften
    assert not any("votings" in r.url.path or "businesses" in r.url.path for r in calls)


def test_run_check_nothing_new(tmp_path, no_raw):
    client = _api([WINTER], {5216: [11]}, CS_INDEX, [])
    votecheck.write(tmp_path / "abstimmungen-nr.json", "nr", "S", {5216: [11]})
    votecheck.write(tmp_path / "abstimmungen-sr.json", "sr", "S", {5216: [1001, 1002]})
    now = _zurich(2026, 12, 16, 11, 0)
    lines, new = votecheck.run_check(client, councils(), tmp_path, now, load_schedule())
    assert not new, lines


def test_run_check_outside_session(tmp_path, no_raw):
    client = _api([AUTUMN, WINTER], {}, [], [])
    now = _zurich(2026, 12, 19, 11, 0)
    assert votecheck.run_check(client, councils(), tmp_path, now, load_schedule()) == (
        ["keine laufende Session"],
        False,
    )


def test_check_cli_output_and_errors(tmp_path, monkeypatch, capsys, no_raw):
    today = datetime.now(votecheck.ZURICH).date()
    running = {**WINTER, "start": str(today - timedelta(days=1)), "end": str(today + timedelta(1))}
    stamp = f"{today}T10:00:00"
    client = _api([running], {5216: [11, 12]}, [{"id": 1001, "start": stamp}], [])
    votecheck.write(tmp_path / "abstimmungen-nr.json", "nr", "S", {5216: [11, 12]})
    votecheck.write(tmp_path / "abstimmungen-sr.json", "sr", "S", {5216: [1001]})
    timeouts = []
    monkeypatch.setattr(parl_ws, "client", lambda timeout=120: timeouts.append(timeout) or client)
    monkeypatch.setattr("sys.argv", ["monitor", "check", "--previous-dir", str(tmp_path)])
    cli.main()
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == "new=false"
    assert timeouts == [20]  # kurzes Client-Timeout nur für die Vorabfrage
    assert "nr Wintersession 2026 (5216): keine neuen Abstimmungen (2 bekannt)" in out

    def broken(request):
        return httpx.Response(503)

    bad = httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(broken))
    monkeypatch.setattr(parl_ws, "client", lambda timeout=120: bad)
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 1
    captured = capsys.readouterr()
    assert "new=" not in captured.out and "check: HTTPStatusError" in captured.err


# --- abstimmungen.json aus den Rohdaten --------------------------------------------------------


def _env(payload) -> str:
    return json.dumps(
        {"url": "u", "downloaded_at": "2026-12-16T10:00:00+00:00", "payload": payload}
    )


def test_snapshot_vote_ids(tmp_path):
    nr = tmp_path / "nr"
    nr.mkdir()
    (nr / "votes_de_p000.json").write_text(_env(_page([{"id": 12}, {"id": 11}])))
    (nr / "votes_de_p001.json").write_text(_env(_page([{"id": 13}])))
    (nr / "votes_fr_p000.json").write_text(_env(_page([{"id": 99}])))
    assert parl_ws.snapshot_vote_ids(council("nr"), nr) == [11, 12, 13]
    sr = tmp_path / "sr"
    sr.mkdir()
    (sr / "session.json").write_text(_env(WINTER))
    (sr / "index_p000.json").write_text(_env(_page(CS_INDEX)))
    assert parl_ws.snapshot_vote_ids(council("sr"), sr) == [1001, 1002]


def test_build_lists_only_fresh_sessions(tmp_path, monkeypatch):
    """Nur im Lauf neu geladene Sessionen; ohne Abstimmungen eine leere Liste."""
    from test_sparse_sessions import _build

    from pipeline import build

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 3, 2, 11, 0, tzinfo=UTC).astimezone(tz)

    # Snapshots im Test: 20270302T120000Z, also nach dem Beginn des Laufs um 11:00 UTC
    monkeypatch.setattr(build, "datetime", Clock)
    monkeypatch.setattr(build.parl_ws, "snapshot_vote_ids", lambda c, f: [int(f.parent.name[-4:])])
    meta, *_ = _build(tmp_path / "a", monkeypatch, None)
    assert meta["vote_ids"] == {5215: [5215], 5216: [5216], 5217: []}

    class Later(Clock):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 3, 2, 13, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(build, "datetime", Later)  # Snapshots älter: wiederverwendet
    meta, *_ = _build(tmp_path / "b", monkeypatch, None)
    assert meta["vote_ids"] == {5217: []}


# --- Workflow --------------------------------------------------------------------------------


def test_release_contains_vote_ids():
    wf = yaml.safe_load(Path(".github/workflows/pipeline.yml").read_text(encoding="utf-8"))
    run = {s.get("name", ""): s for s in wf["jobs"]["run"]["steps"]}
    assert "cp data/abstimmungen.json abstimmungen.json" in run["Snapshot packen"]["run"]
    handover = next(s for s in wf["jobs"]["run"]["steps"] if s.get("id") == "handover")
    assert "abstimmungen.json" in handover["with"]["path"]
    release = {s.get("name", ""): s for s in wf["jobs"]["release"]["steps"]}
    assert "abstimmungen.json fehlt" in release["Inhalt gegen Tag prüfen"]["run"]
    assert "abstimmungen.json" in release["Release anlegen"]["run"]
