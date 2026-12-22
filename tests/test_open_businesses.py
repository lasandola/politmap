"""Offene Geschäfte früherer Sessionen: Abruf, Wiederverwendung, Export."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline import build, open_businesses
from pipeline.config import load_rules
from pipeline.councils import council
from pipeline.export.combine import load_open_businesses
from pipeline.transform.businesses import business_state

NR = council("NR")
ROOT = Path(__file__).resolve().parent.parent
SETTINGS = {"enabled": True, "time": "07:00", "timeout_seconds": 5, "max_failures": 2,
            "max_minutes": 15}  # fmt: skip
NOW = datetime(2026, 12, 21, 6, 5, tzinfo=UTC)  # 07:05 in Zürich
OLD = "2026-12-11T15:00:00+00:00"


def _payload(bid, lang="de", *, keys=("1101015",), status="In Kommission"):
    council_key = {"key": "1311000", "abbreviation": "NR"}
    return {
        "id": bid,
        "number": f"26.{bid}",
        "currentStatus": {"key": "X", "name": status if lang == "de" else f"{status} {lang}"},
        "drafts": [
            {
                "number": 0,
                "title": f"Titel {lang}",
                "firstCouncil": {"name": "n"},
                "decisions": [
                    {"type": "COUNCIL", "date": "2026-06-01", "council": council_key,
                     "decision": {"key": k, "name": f"Beschluss {lang}"}}
                    for k in keys
                ],
            }
        ],
    }  # fmt: skip


def _entry(bid, keys=("1101015",), status="In Kommission"):
    return {
        "id": bid,
        "number": f"26.{bid}",
        "type": {"code": "MOTION", "label": {"de": "Motion"}},
        "title": {"de": "Motion"},
        "status": {"de": status},
        "drafts": [
            {"number": 0, "title": None, "firstCouncil": "NR",
             "decisions": [{"date": "2026-06-01", "council": "NR", "key": k} for k in keys]}
        ],
    }  # fmt: skip


def _report(sid, entries, at=OLD):
    return {
        "id": f"nr-{sid}",
        "source": {"downloadedAt": at},
        "businesses": {str(e["id"]): e for e in entries},
    }


@pytest.fixture
def api(monkeypatch):
    """Schnittstelle ohne Netz: status je Geschäft (200, 500), geladene Adressen in calls."""
    state = {"payload": {}, "fail": set(), "gone": set(), "calls": []}

    def handler(request):
        bid = int(request.url.path.rsplit("/", 1)[1])
        lang = request.url.params["lang"]
        state["calls"].append((bid, lang))
        if bid in state["fail"] and lang == "it":  # scheitert erst bei der letzten Sprache
            return httpx.Response(500)
        if bid in state["gone"]:
            return httpx.Response(404)
        return httpx.Response(200, json=_payload(bid, lang, **state["payload"].get(bid, {})))

    def client(timeout=120):
        return httpx.Client(base_url="https://example.org", transport=httpx.MockTransport(handler))

    monkeypatch.setattr(open_businesses.parl_ws, "client", client)
    return state


def _update(root, reports, *, fresh=(), settings=SETTINGS, now=NOW):
    return open_businesses.update(NR, 52, reports, set(fresh), load_rules(), settings, root, now)


def test_due_once_a_day(tmp_path):
    due = open_businesses.due
    assert due(SETTINGS, NOW, None)
    assert not due(SETTINGS | {"enabled": False}, NOW, None)
    assert not due(SETTINGS, datetime(2026, 12, 21, 5, 59, tzinfo=UTC), None)  # 06:59
    assert due(SETTINGS, NOW, Path("20261220T060200Z"))
    assert not due(SETTINGS, datetime(2026, 12, 21, 19, 30, tzinfo=UTC), Path("20261221T060200Z"))
    # Ausgefallener erster Termin: der nächste Lauf des Tages holt nach
    assert due(SETTINGS, datetime(2026, 12, 21, 12, 30, tzinfo=UTC), Path("20261220T060200Z"))
    # Sommerzeit: 07:00 = 05:00 UTC
    assert due(SETTINGS, datetime(2026, 6, 1, 5, 1, tzinfo=UTC), None)


def test_time_is_first_slot():
    s = yaml.safe_load((ROOT / "config" / "schedule.yaml").read_text("utf-8"))
    assert s["open_businesses"]["time"] == s["session_times"][0] == s["weekly"]["time"]


def test_fetch_only_open_and_unchanged(tmp_path, api):
    reports = [
        _report(5215, [_entry(1), _entry(2, ("1101002",)), _entry(3, status="Erledigt")]),
        _report(5216, [_entry(4)], NOW.isoformat()),
    ]
    folder, states = _update(tmp_path, reports, fresh={4})
    assert {b for b, _ in api["calls"]} == {1}
    assert [lang for _, lang in api["calls"]] == ["de", "fr", "it"]
    assert folder.parent == tmp_path / "parl_ws" / "nr" / "businesses_leg52"
    env = json.loads((folder / "businesses" / "1_fr.json").read_text("utf-8"))
    assert env["payload"] == _payload(1, "fr")  # unverändert, mit URL und Zeitpunkt
    assert "lang=fr" in env["url"] and env["downloaded_at"]
    assert states[1]["status"] == {"de": "In Kommission", "fr": "In Kommission fr",
                                   "it": "In Kommission it"}  # fmt: skip
    assert states[1]["drafts"][0]["decisions"][0]["key"] == "1101015"


def test_no_fetch_without_settings(tmp_path, api):
    assert _update(tmp_path, [_report(5215, [_entry(1)])], settings=None) == (None, {})
    assert api["calls"] == []


def _snapshot(root, stamp, bids, **extra):
    folder = root / "parl_ws" / "nr" / "businesses_leg52" / stamp / "businesses"
    folder.mkdir(parents=True)
    for bid in bids:
        for lang in ("de", "fr", "it"):
            env = {"url": "u", "downloaded_at": "2026-12-14T06:05:00+00:00",
                   "payload": _payload(bid, lang, **extra)}  # fmt: skip
            (folder / f"{bid}_{lang}.json").write_text(json.dumps(env), encoding="utf-8")
    return folder.parent


def test_failed_business_keeps_old_state(tmp_path, api, capsys):
    old = _snapshot(tmp_path, "20261214T060500Z", [1, 2])
    before = (old / "businesses" / "1_de.json").read_bytes()
    api["fail"] = {1}
    api["payload"] = {2: {"keys": ("1101015", "1101002"), "status": "Erledigt"}}
    reports = [_report(5215, [_entry(1), _entry(2)])]
    folder, states = _update(tmp_path, reports)
    assert folder != old
    assert "Geschäft 1 nicht neu geladen" in capsys.readouterr().out
    # alter Stand unverändert übernommen, neuer daneben, alter Snapshot unberührt
    assert (folder / "businesses" / "1_de.json").read_bytes() == before
    assert (old / "businesses" / "1_de.json").read_bytes() == before
    assert states[1]["downloadedAt"].startswith("2026-12-14")
    assert states[2]["status"]["de"] == "Erledigt"
    # Erledigtes wird nicht mehr geladen, seine neuere Fassung bleibt aber erhalten
    api["calls"].clear()
    api["fail"] = set()
    entries = open_businesses.newest_entries(reports)
    assert open_businesses.to_fetch(entries, states, set(), load_rules()) == [1]


def test_newer_session_replaces_carried_state(tmp_path):
    _snapshot(tmp_path, "20261214T060500Z", [1])
    newer = _report(5216, [_entry(1)], "2026-12-21T06:01:00+00:00")
    _, states = _update(tmp_path, [_report(5215, [_entry(1)]), newer], settings=None)
    assert states == {}


def test_api_down_stops_early(tmp_path, api, capsys):
    api["fail"] = {1, 2, 3, 4}
    old = _snapshot(tmp_path, "20261214T060500Z", [1])
    reports = [_report(5215, [_entry(i) for i in (1, 2, 3, 4)])]
    folder, states = _update(tmp_path, reports)
    assert folder == old and set(states) == {1}
    # max_failures hintereinander, ältester Stand zuerst
    assert {b for b, _ in api["calls"]} == {2, 3}
    assert "abgebrochen" in capsys.readouterr().out
    assert [p.name for p in old.parent.iterdir()] == [old.name]  # nichts Halbes bleibt


def test_deleted_businesses_do_not_stop_the_run(tmp_path, api):
    """404 ist keine Störung: Gelöschte Geschäfte halten die übrigen nicht auf."""
    api["gone"] = {1, 2, 3}
    _, states = _update(tmp_path, [_report(5215, [_entry(i) for i in (1, 2, 3, 4)])])
    assert set(states) == {4}


def test_time_limit_and_oldest_first(tmp_path, api, monkeypatch, capsys):
    """Nach max_minutes bleibt der Rest beim alten Stand und kommt beim nächsten Mal zuerst."""
    clock = iter(range(0, 10_000, 400))  # Sekunden: Beginn, dann vor jedem Geschäft
    monkeypatch.setattr(open_businesses, "monotonic", lambda: next(clock))
    _snapshot(tmp_path, "20261214T060500Z", [1])  # jünger als der Sessionsbericht
    reports = [_report(5215, [_entry(i) for i in (1, 2, 3, 4)])]
    folder, states = _update(tmp_path, reports)
    assert [b for b, lang in api["calls"] if lang == "de"] == [2, 3]
    assert "Zeitlimit erreicht, 2 offene" in capsys.readouterr().out
    assert set(states) == {1, 2, 3} and states[1]["downloadedAt"].startswith("2026-12-14")
    entries = open_businesses.newest_entries(reports)
    assert open_businesses.to_fetch(entries, states, set(), load_rules()) == [4, 1, 2, 3]


@pytest.mark.parametrize(
    "content", ["{", "{}", "[]", '{"downloaded_at": "x", "payload": {}}', None]
)
def test_unreadable_snapshot_never_fails(tmp_path, api, capsys, content):
    old = _snapshot(tmp_path, "20261214T060500Z", [1, 2])
    bad = old / "businesses" / "1_de.json"
    if content is None:  # Zeitpunkt ohne Zeitzone
        bad.write_text(bad.read_text("utf-8").replace("+00:00", ""), encoding="utf-8")
    else:
        bad.write_text(content, encoding="utf-8")
    (old / "businesses" / "x_de.json").write_text("{}")
    reports = [_report(5215, [_entry(1), _entry(2)])]
    assert set(_update(tmp_path, reports, settings=None)[1]) == {2}
    assert "Geschäft 1 in 20261214T060500Z nicht lesbar" in capsys.readouterr().out
    api["fail"] = {1}  # auch neu nicht ladbar: Unlesbares wird nicht übernommen
    folder, states = _update(tmp_path, reports)
    assert folder != old and set(states) == {2}
    assert not list((folder / "businesses").glob("1_*"))


def test_invalid_or_unstorable_answer_keeps_old_state(tmp_path, api, monkeypatch):
    """ValidationError und OSError gelten als nicht ladbar, nichts Halbes bleibt liegen."""
    original = open_businesses.store_raw

    def store(source, name, *args):
        if name.endswith("/1_it"):
            raise OSError("voll")
        return original(source, name, *args)

    def state(folder, bid):
        if bid == 2:
            raise open_businesses.ValidationError("andere ID")
        return business_state(folder, bid)

    monkeypatch.setattr(open_businesses, "store_raw", store)
    monkeypatch.setattr(open_businesses, "business_state", state)
    folder, states = _update(tmp_path, [_report(5215, [_entry(i) for i in (1, 2, 3)])])
    assert set(states) == {3}
    assert {p.name.split("_")[0] for p in (folder / "businesses").iterdir()} == {"3"}


def test_missing_key_is_only_a_warning(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("PARL_API_KEY", raising=False)
    assert _update(tmp_path, [_report(5215, [_entry(1)])]) == (None, {})
    assert "PARL_API_KEY" in capsys.readouterr().out


def test_unfinished_snapshot_is_ignored(tmp_path):
    base = tmp_path / "parl_ws" / "nr" / "businesses_leg52"
    (base / ".20261221T060500Z" / "businesses").mkdir(parents=True)
    assert open_businesses.latest(NR, 52, tmp_path) is None


def test_export_file(tmp_path):
    snap = _snapshot(tmp_path, "20261214T060500Z", [2, 1])
    states = open_businesses.load(snap)
    path = open_businesses.write_export(NR, 52, snap, states, tmp_path)
    data = json.loads(path.read_text("utf-8"))
    assert path.name == "nr-leg52-open.json"
    assert (data["id"], data["kind"], data["council"]) == ("nr-leg52-open", "openBusinesses", "NR")
    assert list(data["businesses"]) == ["1", "2"]
    assert data["source"]["snapshot"] == snap.name
    assert set(data["businesses"]["1"]) == {"downloadedAt", "status", "drafts"}
    assert load_open_businesses(tmp_path) == [data]
    first = path.read_bytes()
    open_businesses.write_export(NR, 52, snap, states, tmp_path)
    assert path.read_bytes() == first
    # ohne Snapshot: Datei trotzdem da, leer
    path = open_businesses.write_export(NR, 52, None, {}, tmp_path)
    assert json.loads(path.read_text("utf-8"))["businesses"] == {}


def test_state_equals_session_report(tmp_path):
    """Gleiche Form wie im Sessionsbericht; fehlt der Name einer Sprache, gilt der deutsche."""
    snap = _snapshot(tmp_path, "20261214T060500Z", [1])
    f = snap / "businesses" / "1_it.json"
    env = json.loads(f.read_text("utf-8"))
    env["payload"]["currentStatus"] = None
    f.write_text(json.dumps(env), encoding="utf-8")
    assert business_state(snap, 1)["status"]["it"] == "In Kommission"


def test_reused_run_takes_open_snapshot(tmp_path, monkeypatch):
    """--snapshots-from: genau der Snapshot des früheren Laufs, nicht der neuste."""
    monkeypatch.setattr(build.parl_ws, "RAW", tmp_path)
    session = tmp_path / "parl_ws" / "nr" / "session_5216" / "20261221T060000Z"
    session.mkdir(parents=True)
    (session / "session.json").write_text("{}")
    used = _snapshot(tmp_path, "20261214T060500Z", [1])
    _snapshot(tmp_path, "20261221T060500Z", [1])
    meta = {
        "snapshots": ["nr/session_5216/20261221T060000Z", "nr/businesses_leg52/20261214T060500Z"],
        "session_list": [{"id": 5216, "legislature": 52, "start": "2026-11-30",
                          "end": "2026-12-18"}],
        "as_of": "2026-12-21",
    }  # fmt: skip
    path = tmp_path / "last_run.json"
    path.write_text(json.dumps(meta))
    reuse = build.reused_run(path, NR)
    assert reuse.open_snapshot == used and set(reuse.snapshots) == {5216}
    path.write_text(json.dumps(meta | {"snapshots": meta["snapshots"][:1]}))
    assert build.reused_run(path, NR).open_snapshot is None
    path.write_text(json.dumps(meta | {"snapshots": ["nr/businesses_leg52/20200101T000000Z"]}))
    with pytest.raises(RuntimeError, match="nicht vorhanden"):
        build.reused_run(path, NR)
