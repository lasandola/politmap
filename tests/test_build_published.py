"""Eine veröffentlichte Session verschwindet nie still (docs/methode.md, «Leere Ausschnitte»)."""

import json
import shutil
from datetime import date

import pytest
from test_build import NR, SESSIONS, _session_tables
from test_metrics import PATTERNS, RULES

from pipeline import build, cli
from pipeline.transform.parl_ws import NoVotes

LISTED = [*SESSIONS, {**SESSIONS[2], "id": 5301, "legislature": 53, "start": "2027-12-06"}]


class Source:
    """Quelle zum Verändern: Sessionsliste, Sessionen ohne Snapshot, leere Snapshots."""

    def __init__(self, tmp_path):
        self.sessions = LISTED
        self.no_snapshot: set[int] = set()
        self.empty_snapshot: set[int] = set()
        self.out = tmp_path / "web"
        self.previous = tmp_path / "previous"

    def build(self, previous=None, **kwargs):
        return build.build_legislature(NR, 52, RULES, self.out, previous, **kwargs)

    def publish(self):
        """Ein guter Lauf als letzter Release, Ausgabeordner danach leer (wie in CI)."""
        meta = self.build()
        shutil.move(self.out, self.previous)
        return meta


@pytest.fixture
def source(tmp_path, monkeypatch):
    src = Source(tmp_path)
    raw = tmp_path / "raw"
    tables, folders = {}, {}
    specs = {5215: (PATTERNS, 0, 1), 5216: (PATTERNS[:4], 100, 2)}
    for s in SESSIONS[:2]:
        folder = raw / "parl_ws" / "nr" / f"session_{s['id']}" / "20261205T160000Z"
        folder.mkdir(parents=True)
        (folder / "session.json").write_text("{}", encoding="utf-8")
        folders[s["id"]] = folder
        tables[folder] = _session_tables(s, *specs[s["id"]])

    def load(folder, c):
        if int(folder.parent.name.removeprefix("session_")) in src.empty_snapshot:
            raise NoVotes("leer")
        return tables[folder]

    monkeypatch.setattr(build, "RAW", raw)
    monkeypatch.setattr(build, "today", lambda: date(2026, 12, 6))
    monkeypatch.setattr(build.parl_ws, "RAW", raw)
    monkeypatch.setattr(build.parl_ws, "list_sessions", lambda leg: src.sessions)
    monkeypatch.setattr(
        build, "snapshot_for",
        lambda c, s, **_: None if s["id"] in src.no_snapshot else folders.get(s["id"]),
    )  # fmt: skip
    monkeypatch.setattr(build.transform, "load_session", load)
    monkeypatch.setattr(build.transform, "write_clean", lambda *a: None)
    monkeypatch.setattr(build.open_businesses, "update", lambda *a: (None, {}))
    return src


@pytest.mark.parametrize("kind", ["no_snapshot", "empty_snapshot"])
@pytest.mark.parametrize("sid", [5215, 5216])
def test_published_session_now_empty_fails(source, kind, sid):
    source.publish()
    getattr(source, kind).add(sid)
    with pytest.raises(build.BuildError, match=f"nr-{sid} ohne Abstimmungen"):
        source.build(source.previous, refresh=frozenset({sid}))
    assert not source.out.exists()


def test_report_in_output_folder_counts(source):
    source.build()
    before = {p.name: p.read_bytes() for p in source.out.iterdir() if p.is_file()}
    source.no_snapshot.add(5216)
    with pytest.raises(build.BuildError, match="nr-5216 ohne Abstimmungen"):
        source.build()
    assert {p.name: p.read_bytes() for p in source.out.iterdir() if p.is_file()} == before


def test_all_sessions_empty_without_legislature_report_fails(source):
    """Nur ein Sessionsbericht (monitor run) im Ordner: Fehler, nicht «nichts zu rechnen»."""
    source.publish()
    (source.previous / "nr-leg52.json").unlink()
    source.no_snapshot |= {5215, 5216}
    with pytest.raises(build.BuildError, match="nr-5215, nr-5216 ohne Abstimmungen"):
        source.build(source.previous)


@pytest.mark.parametrize("known_by", ["nr-5215.json", "nr-leg52.json"])
def test_published_session_missing_in_list_fails(source, known_by):
    """Erkannt am Sessionsbericht oder am Legislaturbericht, je für sich allein."""
    source.publish()
    for p in source.previous.iterdir():
        if p.is_file() and p.name != known_by:
            p.unlink()
    source.sessions = LISTED[1:]
    with pytest.raises(build.BuildError, match="nr-5215 fehlt unter den begonnenen"):
        source.build(source.previous)
    assert not source.out.exists()


def test_published_session_moved_to_other_legislature_fails(source):
    source.publish()
    source.sessions = [{**LISTED[0], "legislature": 53}, *LISTED[1:]]
    with pytest.raises(build.BuildError, match="nr-5215 fehlt"):
        source.build(source.previous)


def test_reports_of_others_do_not_count(source):
    """Berichte einer anderen Legislatur oder des anderen Rats im Ausgabeordner stören nicht."""
    source.out.mkdir()
    for name, leg in (("nr-5101", 51), ("sr-5101", 52), ("sr-5214", 52)):
        doc = {"id": name, "kind": "other", "legislature": leg}
        (source.out / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")
    listed = {5215, 5216, 5217}
    assert build._published_sessions(NR, 52, listed, [None, source.out]) == set()


def test_never_published_empty_session_is_allowed(source, capsys):
    """Session beginnt heute oder nur der andere Rat stimmt ab: grün, auch als Refresh-ID."""
    source.no_snapshot.add(5216)
    source.publish()
    source.build(source.previous, refresh=frozenset({5216}))
    assert "Wintersession 2026: keine Abstimmungen, kein Bericht" in capsys.readouterr().out
    assert not (source.out / "nr-5216.json").exists()


@pytest.mark.parametrize("sid", [9999, 5301])
def test_refresh_outside_legislature_fails(source, sid):
    with pytest.raises(build.BuildError, match=f"--refresh {sid} gehört nicht"):
        source.build(refresh=frozenset({5216, sid}))
    assert not source.out.exists()


def test_refresh_of_future_session_is_reported(source, capsys):
    source.build(refresh=frozenset({5217}))
    assert "--refresh 5217 ohne Wirkung" in capsys.readouterr().out


def test_snapshots_from_keeps_published_sessions(source, tmp_path):
    """Wiederholter Export: gleiche Eingaben gehen, eine weggefallene Session nicht."""
    meta = source.build()
    last_run = tmp_path / "last_run.json"
    last_run.write_text(json.dumps(meta), encoding="utf-8")
    source.build(reuse=build.reused_run(last_run, NR))
    meta["snapshots"] = meta["snapshots"][:1]
    last_run.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(build.BuildError, match="nr-5216 ohne Abstimmungen"):
        source.build(reuse=build.reused_run(last_run, NR))


def test_cli_exits_1(source, tmp_path, monkeypatch, capsys):
    source.publish()
    (tmp_path / "data" / "previous").mkdir(parents=True)
    shutil.move(source.previous, tmp_path / "data" / "previous" / "nr")
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    monkeypatch.setattr(cli, "WEB_DATA", source.out)
    source.no_snapshot.add(5216)
    args = ["monitor", "build", "--council", "nr", "--legislature", "52", "--refresh", "5216"]
    monkeypatch.setattr("sys.argv", args)
    with pytest.raises(SystemExit) as e:
        cli.main()
    # Text als Code: Python gibt ihn aus und endet mit 1
    assert "nr-5216 ohne Abstimmungen" in str(e.value.code)
    assert not (tmp_path / "data" / "last_run.json").exists() and not source.out.exists()
