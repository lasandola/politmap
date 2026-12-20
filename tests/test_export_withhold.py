"""Zurückgehalten von checks (--withhold-texts, docs/texte.md «Zurückgehalten von checks»).

Meldet die unabhängige Prüfung nur Befunde in Texten, lässt ein zweiter Export genau diese
Textarten weg und vermerkt sie; sonst ändert sich nichts. Dazu der wiederholte Export einer
Legislatur mit den Snapshots des ersten Laufs (--snapshots-from).
"""

import json
from datetime import date

import httpx
import pytest
from test_build import NR, SESSIONS, built  # noqa: F401
from test_export_texts import SOURCE, _checked, _record
from test_metrics import RULES

from pipeline import build
from pipeline.export import texts as export_texts
from pipeline.export.texts import (
    BusinessTexts,
    WithholdError,
    export_record,
    held_by_checks,
    load_withhold,
)
from pipeline.sources import parl_ws
from pipeline.texts import store


def _write(tmp_path, data, name="withhold.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_load_withhold_groups_and_sorts(tmp_path):
    path = _write(
        tmp_path,
        [
            {"business": 7, "kind": "summaryEasy", "code": "text_quote_not_found"},
            {"business": 7, "kind": "summary", "lang": "fr", "code": "person_name"},
            {"business": 7, "kind": "summary", "lang": None, "code": "person_name"},
            {"business": 3, "kind": "teaser", "lang": "de", "code": "text_quote_not_found"},
            {"business": 7, "kind": "summary", "lang": "de", "code": "text_quote_not_found"},
        ],
    )
    assert load_withhold(path) == {
        3: {"teaser": ["text_quote_not_found"]},
        7: {
            "summary": ["person_name", "text_quote_not_found"],
            "summaryEasy": ["text_quote_not_found"],
        },
    }
    assert list(load_withhold(path)) == [3, 7]
    assert load_withhold(_write(tmp_path, [])) == {}


@pytest.mark.parametrize(
    "data",
    [
        {"business": 1, "kind": "summary", "code": "x"},  # keine Liste
        ["summary"],
        [{"business": "26.502", "kind": "summary", "code": "x"}],  # Nummer statt ID
        [{"business": True, "kind": "summary", "code": "x"}],
        [{"business": 0, "kind": "summary", "code": "x"}],
        [{"business": 1, "kind": "title", "code": "x"}],
        [{"business": 1, "code": "x"}],
        [{"business": 1, "kind": "summary", "lang": "en", "code": "x"}],
        [{"business": 1, "kind": "summary"}],
        [{"business": 1, "kind": "summary", "code": "Name mit Leerzeichen"}],
        [{"business": 1, "kind": "summary", "code": "x", "where": "nr-5216"}],
    ],
)
def test_load_withhold_rejects_other_forms(tmp_path, data):
    with pytest.raises(WithholdError):
        load_withhold(_write(tmp_path, data))


def test_load_withhold_rejects_unreadable_file(tmp_path):
    with pytest.raises(WithholdError):
        load_withhold(tmp_path / "fehlt.json")
    bad = tmp_path / "kaputt.json"
    bad.write_text("[{", encoding="utf-8")
    with pytest.raises(WithholdError):
        load_withhold(bad)


def test_held_summary_is_withheld_and_noted():
    """Eine beanstandete Zusammenfassung ist in allen Sprachen leer, steht unter withheld und
    mit ihren Codes unter withheldByChecks; alles andere bleibt wie ohne Befund."""
    base, _ = export_record(_record(), SOURCE)
    held = held_by_checks(base, {"summary": ["text_quote_not_found"]})
    assert held == {"summary": ["text_quote_not_found"]}
    out, reason = export_record(_record(), SOURCE, held=held)
    assert reason == ""
    assert out["summary"] == {"de": [], "fr": [], "it": []}
    assert out["checks"]["withheld"] == ["summary"]
    assert out["checks"]["withheldByChecks"] == {"summary": ["text_quote_not_found"]}
    assert out["checks"]["status"] == "warn"
    # Teaser, einfache Sprache und alle übrigen Felder unverändert
    for key in ("teaser", "summaryEasy", "review", "generated", "source"):
        assert out[key] == base[key]
    rest = {k: v for k, v in out["checks"].items() if k not in ("withheld", "withheldByChecks")}
    assert rest == {**base["checks"], "status": "warn"}
    # ohne held kein Feld withheldByChecks
    assert "withheldByChecks" not in base["checks"]


def test_held_teaser_withholds_the_whole_business():
    out, reason = export_record(_record(), SOURCE, held={"teaser": ["person_name"]})
    assert (out, reason) == (None, "von checks zurückgehalten")


def test_kind_already_withheld_is_not_held_by_checks():
    """Sperrt die Pipeline die Textart schon selbst, bleibt sie nur unter withheld."""
    base, _ = export_record(_checked(), SOURCE)
    assert base["checks"]["withheld"] == ["summaryEasy"]
    assert held_by_checks(base, {"summaryEasy": ["text_quote_not_found"]}) == {}
    held = held_by_checks(base, {"summaryEasy": ["a"], "summary": ["b"]})
    assert held == {"summary": ["b"]}
    out, _ = export_record(_checked(), SOURCE, held=held)
    assert out["checks"]["withheld"] == ["summary", "summaryEasy"]
    assert out["checks"]["withheldByChecks"] == {"summary": ["b"]}


def test_held_summary_applies_position_rule():
    """Vorstoss: Hält checks die Zusammenfassung zurück, gilt die Antragsregel wie bei jeder
    Sperre. Die einfache Sprache ohne Antrag des Bundesrats fällt mit weg, steht aber nicht
    unter withheldByChecks (checks hat sie nicht beanstandet)."""
    record = _record()
    record["source"]["fields"].append("responseProposal")
    out, _ = export_record(record, SOURCE, held={"summary": ["person_name"]})
    assert out["checks"]["withheld"] == ["summary", "summaryEasy"]
    assert out["checks"]["withheldByChecks"] == {"summary": ["person_name"]}
    assert out["summaryEasy"] == {"de": [], "fr": [], "it": []}


def test_held_without_per_kind_release_withholds_everything(monkeypatch):
    from pipeline.texts.settings import load_text_settings

    settings = load_text_settings()
    monkeypatch.setitem(settings.raw, "release", {"per_kind": False})
    assert export_record(_record(), SOURCE, settings=settings)[0] is not None
    out, reason = export_record(_record(), SOURCE, settings=settings, held={"summary": ["x"]})
    assert out is None and reason


@pytest.fixture
def loaded(tmp_path, monkeypatch):
    """BusinessTexts.load mit drei Dateien: 1 frei, 2 frei, 3 ohne Quelle."""
    content = tmp_path / "content"
    for bid in (1, 2, 3):
        store.write(_record(id=bid), content)
    sources = {1: SOURCE, 2: SOURCE}
    monkeypatch.setattr(export_texts, "load_sources", lambda *a, **k: sources)

    def load(withhold=None):
        return BusinessTexts.load([], content, withhold=withhold)

    return load


def test_load_and_attach_with_withhold(loaded, capsys):
    plain = loaded()
    texts = loaded(
        {
            1: {"summary": ["text_quote_not_found"]},
            2: {"summaryEasy": ["person_name"], "teaser": ["person_name"]},
            3: {"summary": ["x"]},
            9: {"teaser": ["x"]},
        }
    )
    assert "--withhold-texts: 4 Geschäfte, 2 davon zurückgehalten, 2 ohne Wirkung" in (
        capsys.readouterr().out
    )
    assert texts.held == {
        1: {"summary": ["text_quote_not_found"]},
        2: {"teaser": ["person_name"], "summaryEasy": ["person_name"]},
    }
    assert texts.skipped[2] == "von checks zurückgehalten"
    assert texts.held_ignored == {
        3: "ohnehin ohne KI-Text (nicht in den Rohdaten)",
        9: "keine Datei in content/businesses",
    }
    for compact in (False, True):
        report = {"businesses": {str(b): {"id": b} for b in (1, 2, 3, 9)}}
        texts.attach(report, compact=compact)
        one, two = report["businesses"]["1"], report["businesses"]["2"]
        assert one["texts"]["checks"]["withheldByChecks"] == {"summary": ["text_quote_not_found"]}
        assert "textsWithheldByChecks" not in one
        assert "texts" not in two
        assert two["textsWithheldByChecks"] == {
            "teaser": ["person_name"],
            "summaryEasy": ["person_name"],
        }
        assert report["businesses"]["3"] == {"id": 3}
        assert report["businesses"]["9"] == {"id": 9}
    texts.log(report)
    log = capsys.readouterr().out
    assert "von checks zurückgehalten 1: summary (text_quote_not_found)" in log
    assert "von checks zurückgehalten 2: teaser (person_name); summaryEasy (person_name)" in log
    assert "--withhold-texts ohne Wirkung 3" in log
    # Ohne Liste und mit leerer Liste genau wie bisher
    empty = loaded({})
    assert empty.texts == plain.texts and not empty.held and not plain.held
    assert set(plain.texts) == {1, 2}
    assert texts.texts[1]["teaser"] == plain.texts[1]["teaser"]


def test_cli_rejects_invalid_withhold_file(tmp_path, monkeypatch):
    from pipeline import cli

    bad = _write(tmp_path, [{"business": 1, "kind": "teaser"}])
    argv = ["monitor", "analyze", "--session-id", "1", "--withhold-texts", str(bad)]
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit, match="--withhold-texts"):
        cli.main()


SESSION_LIST = [{"id": 5215, "legislature": 52, "start": "2026-09-07", "end": "2026-09-25"}]


def _snapshot_meta(tmp_path, monkeypatch, entries, **extra):
    monkeypatch.setattr(build.parl_ws, "RAW", tmp_path / "raw")
    path = tmp_path / "last_run.json"
    meta = {"snapshots": entries, "session_list": SESSION_LIST, "as_of": "2026-12-06", **extra}
    path.write_text(json.dumps(meta), encoding="utf-8")
    return path


def test_reused_run(tmp_path, monkeypatch):
    path = _snapshot_meta(
        tmp_path, monkeypatch, ["nr/session_5215/20261205T160000Z", "nr/session_5216/x"]
    )
    for entry in ("nr/session_5215/20261205T160000Z", "nr/session_5216/x"):
        folder = tmp_path / "raw" / "parl_ws" / entry
        folder.mkdir(parents=True)
        (folder / "session.json").write_text("{}", encoding="utf-8")
    reuse = build.reused_run(path, NR)
    assert reuse.snapshots == {
        5215: tmp_path / "raw" / "parl_ws" / "nr" / "session_5215" / "20261205T160000Z",
        5216: tmp_path / "raw" / "parl_ws" / "nr" / "session_5216" / "x",
    }
    assert reuse.sessions == SESSION_LIST and reuse.as_of == date(2026, 12, 6)


@pytest.mark.parametrize(
    ("entries", "extra"),
    [
        ([], {}),
        (["sr/session_5216/x"], {}),  # anderer Rat
        (["nr/session_5216"], {}),
        (["nr/session_abc/x"], {}),
        (["nr/session_5216/fehlt"], {}),
        (["nr/session_5216/x"], {"session_list": []}),
        (["nr/session_5216/x"], {"session_list": [{"id": 5216}]}),
        (["nr/session_5216/x"], {"as_of": "6.12.2026"}),
    ],
)
def test_reused_run_rejects(tmp_path, monkeypatch, entries, extra):
    folder = tmp_path / "raw" / "parl_ws" / "nr" / "session_5216" / "x"
    folder.mkdir(parents=True)
    (folder / "session.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError):
        build.reused_run(_snapshot_meta(tmp_path, monkeypatch, entries, **extra), NR)
    with pytest.raises(RuntimeError):
        build.reused_run(tmp_path / "fehlt.json", NR)


def test_rebuild_from_reused_snapshots_is_identical(built, tmp_path, monkeypatch):  # noqa: F811
    """Zweiter Export mit den Eingaben des ersten: nichts geladen, dieselben Dateien Byte für
    Byte, keine neuen Kennungen der Abstimmungen."""
    meta, _, out, tables = built
    folders = {int(f.parent.name.removeprefix("session_")): f for f in tables}

    def no_fetch(*a, **k):
        raise AssertionError("im wiederholten Export wird nichts geladen")

    monkeypatch.setattr(build, "snapshot_for", no_fetch)
    monkeypatch.setattr(build.parl_ws, "list_sessions", no_fetch)
    first = {f.name: f.read_bytes() for f in out.glob("*.json")}
    again = tmp_path / "again"
    reuse = build.ReusedRun(folders, meta["session_list"], date.fromisoformat(meta["as_of"]))
    meta2 = build.build_legislature(NR, 52, RULES, again, None, reuse=reuse)
    assert {f.name: f.read_bytes() for f in again.glob("*.json")} == first
    assert meta2["reports"] == meta["reports"] and meta2["snapshots"] == meta["snapshots"]
    assert meta2["session_list"] == SESSIONS and meta2["as_of"] == "2026-12-06"
    assert all(v == [] for v in meta2["vote_ids"].values())
    # Eine Session, die nicht zur Legislatur gehört, bricht ab
    with pytest.raises(RuntimeError, match="nicht in der Legislatur"):
        other = build.ReusedRun({9999: tmp_path}, SESSIONS, date(2026, 12, 6))
        build.build_legislature(NR, 52, RULES, again, None, reuse=other)
    assert SESSIONS[2]["id"] not in folders


# Zweiter Export im Zeitplan (pipeline.yml, «Export prüfen»): ohne Netz und ohne PARL_API_KEY.
# Bewusst mit dem echten list_sessions und snapshot_for: Ein Aufruf der Schnittstelle fiele
# hier auf, statt von einem Ersatz verdeckt zu werden.
REAL_LIST_SESSIONS = parl_ws.list_sessions
REAL_SNAPSHOT_FOR = build.snapshot_for


@pytest.fixture
def offline(monkeypatch):
    """Kein Schlüssel in der Umgebung, jeder Aufruf von parl_ws.client und jede Anfrage über
    httpx wird festgehalten und scheitert."""
    monkeypatch.delenv("PARL_API_KEY", raising=False)
    calls: list[str] = []
    real_client = parl_ws.client

    def client(*a, **k):
        calls.append("parl_ws.client")
        return real_client(*a, **k)  # scheitert ohne PARL_API_KEY

    def request(self, req):
        calls.append(str(req.url))
        raise AssertionError(f"Netzaufruf im wiederholten Export: {req.url}")

    monkeypatch.setattr(parl_ws, "client", client)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", request)
    return calls


@pytest.fixture
def cli_env(built, tmp_path, monkeypatch):  # noqa: F811
    """CLI mit den Daten aus test_build: Ablage, Export und Regeln unter tmp_path."""
    from pipeline import cli

    _, _, _, tables = built
    for folder in tables:
        (folder / "session.json").write_text("{}", encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(cli, "DATA", data)
    monkeypatch.setattr(cli, "WEB_DATA", tmp_path / "export")
    monkeypatch.setattr(cli, "RAW", build.RAW)
    monkeypatch.setattr(cli, "load_rules", lambda: RULES)
    monkeypatch.setattr(parl_ws, "RAW", build.RAW)
    withhold = _write(tmp_path, [{"business": 1, "kind": "summary", "code": "number"}])

    def main(*argv):
        monkeypatch.setattr("sys.argv", ["monitor", *argv])
        cli.main()

    return main, data, tmp_path / "export", withhold


def _files(folder):
    return {f.name: f.read_bytes() for f in sorted(folder.glob("*.json"))}


def _snapshot_folders(raw):
    return sorted(p for p in (raw / "parl_ws" / "nr").glob("session_*/*") if p.is_dir())


def test_second_build_needs_no_api(cli_env, offline, monkeypatch):
    """Wie im Zeitplan: erster build (mit Schnittstelle), dann build --snapshots-from
    --withhold-texts ohne Schlüssel und ohne Netz; dieselben Zahlen, dieselbe Uhrzeit egal."""
    main, data, export, withhold = cli_env
    main("build", "--council", "nr", "--legislature", "52")
    first, meta = _files(export), json.loads((data / "last_run.json").read_text("utf-8"))
    votes = (data / "abstimmungen.json").read_bytes()
    assert meta["session_list"] == SESSIONS and meta["as_of"] == "2026-12-06"
    assert offline == []  # list_sessions ersetzt (test_build), sonst Schnittstelle

    (data / "last_run.json").rename(data / "last_run_textbefunde.json")
    monkeypatch.setattr(parl_ws, "list_sessions", REAL_LIST_SESSIONS)
    monkeypatch.setattr(build, "snapshot_for", REAL_SNAPSHOT_FOR)

    def no_clock():
        raise AssertionError("Stichtag kommt aus last_run.json")

    monkeypatch.setattr(build, "today", no_clock)
    main(
        "build", "--council", "nr", "--legislature", "52",
        "--snapshots-from", str(data / "last_run_textbefunde.json"),
        "--withhold-texts", str(withhold),
    )  # fmt: skip
    assert offline == []
    assert _files(export) == first
    assert (data / "abstimmungen.json").read_bytes() == votes
    meta2 = json.loads((data / "last_run.json").read_text("utf-8"))
    for key in ("snapshots", "reports", "heads", "session_list", "as_of", "snapshot"):
        assert meta2[key] == meta[key], key


def test_guard_sees_api_call(cli_env, offline, monkeypatch):
    """Gegenprobe: Ohne --snapshots-from fragt build die Schnittstelle, die Sperre greift."""
    main, *_ = cli_env
    monkeypatch.setattr(parl_ws, "list_sessions", REAL_LIST_SESSIONS)
    with pytest.raises(RuntimeError, match="PARL_API_KEY fehlt"):
        main("build", "--council", "nr", "--legislature", "52")
    assert offline == ["parl_ws.client"]


def test_older_last_run_fails_without_api(cli_env, offline, monkeypatch):
    """Ältere last_run.json ohne Sessionsliste: klarer Abbruch, kein Aufruf der Schnittstelle."""
    main, data, _, withhold = cli_env
    monkeypatch.setattr(parl_ws, "list_sessions", REAL_LIST_SESSIONS)
    old = data / "last_run_alt.json"
    snapshots = [str(f.relative_to(build.RAW / "parl_ws")) for f in _snapshot_folders(build.RAW)]
    old.write_text(json.dumps({"report_id": "nr-leg52", "snapshots": snapshots}), "utf-8")
    with pytest.raises(SystemExit, match="ohne Sessionsliste und Stichtag"):
        main(
            "build", "--council", "nr", "--legislature", "52",
            "--snapshots-from", str(old), "--withhold-texts", str(withhold),
        )  # fmt: skip
    assert offline == []


def test_second_analyze_needs_no_api(cli_env, offline):
    """Weg über monitor run: Der zweite Export ist monitor analyze --withhold-texts auf dem
    vorhandenen Snapshot, ebenfalls ohne Schlüssel und ohne Netz."""
    main, data, export, withhold = cli_env
    main("analyze", "--council", "nr", "--session-id", "5216")
    first = _files(export)
    main("analyze", "--council", "nr", "--session-id", "5216", "--withhold-texts", str(withhold))
    assert offline == []
    assert _files(export) == first
    meta = json.loads((data / "last_run.json").read_text("utf-8"))
    assert meta["snapshots"] == ["nr/session_5216/20261206T160000Z"]


def test_load_withhold_accepts_vorlagen(tmp_path):
    """kind «vorlagen» (Schema 1.15.0): Codes pro Geschäft, sortiert, ohne Doppel, zuletzt."""
    path = _write(
        tmp_path,
        [
            {"business": 7, "kind": "vorlagen", "code": "vorlage_quote_not_found"},
            {"business": 7, "kind": "summary", "code": "person_name"},
            {"business": 7, "kind": "vorlagen", "lang": "fr", "code": "a_code"},
            {"business": 7, "kind": "vorlagen", "code": "a_code"},
        ],
    )
    loaded = load_withhold(path)
    assert loaded == {
        7: {"summary": ["person_name"], "vorlagen": ["a_code", "vorlage_quote_not_found"]}
    }
    assert list(loaded[7]) == ["summary", "vorlagen"]


def test_withhold_vorlagen(loaded, monkeypatch, capsys):
    """Kurzbeschriebe von checks zurückgehalten: kein vorlagen, dafür vorlagenWithheldByChecks
    (nur in Bilanzen der Sessionen); texts unberührt; ohne Kurzbeschrieb ohne Wirkung."""
    drafts = {1: {"ai": True, "drafts": []}, 2: {"ai": True, "drafts": []}}
    monkeypatch.setattr(
        export_texts, "load_vorlagen", lambda *a, **k: (dict(drafts), {3: "Review rejected"})
    )
    plain = loaded()
    texts = loaded(
        {
            1: {"vorlagen": ["b", "a"]},
            3: {"vorlagen": ["x"]},
            9: {"vorlagen": ["x"]},
        }
    )
    out = capsys.readouterr().out
    assert "--withhold-texts (vorlagen): 3 Geschäfte, 1 davon zurückgehalten, 2 ohne Wirkung" in out
    assert "--withhold-texts: " not in out  # keine Textart betroffen
    assert texts.texts == plain.texts and not texts.held and not texts.held_ignored
    assert texts.vorlagen_held == {1: ["b", "a"]}
    assert texts.vorlagen_held_ignored == {
        3: "Review rejected",
        9: "keine Datei in content/vorlagen",
    }
    report = {"businesses": {str(b): {"id": b} for b in (1, 2, 3, 9)}}
    texts.attach(report)
    one, two = report["businesses"]["1"], report["businesses"]["2"]
    assert "vorlagen" not in one and one["vorlagenWithheldByChecks"] == ["b", "a"]
    assert one["texts"] == plain.texts[1]
    assert two["vorlagen"] == drafts[2] and "vorlagenWithheldByChecks" not in two
    assert "vorlagenWithheldByChecks" not in report["businesses"]["3"]
    compact = {"businesses": {"1": {"id": 1}}}
    texts.attach(compact, compact=True)
    assert set(compact["businesses"]["1"]) == {"id", "texts"}
    texts.log(report)
    log = capsys.readouterr().out
    assert "Kurzbeschriebe von checks zurückgehalten 1: b, a" in log
    assert "--withhold-texts (vorlagen) ohne Wirkung 3: Review rejected" in log


def test_withhold_vorlagen_in_schema():
    """Neues Exportfeld steht im Schema (sonst sperrt schema_unknown_key den Zeitplan)."""
    from checks.export_schema import ExportSchema, spec_text

    schema = ExportSchema()
    for name in ("Business", "ShardBusinessEntry"):
        spec = schema.objects[name].optional["vorlagenWithheldByChecks"]
        assert spec_text(spec) == "[]string"
