"""Zurückgehalten von checks (--withhold-texts, docs/texte.md «Zurückgehalten von checks»).

Meldet die unabhängige Prüfung nur Befunde in Texten, lässt ein zweiter Export genau diese
Textarten weg und vermerkt sie; sonst ändert sich nichts. Dazu der wiederholte Export einer
Legislatur mit den Snapshots des ersten Laufs (--snapshots-from).
"""

import json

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
    monkeypatch.setattr(export_texts, "names_for", lambda *a: None)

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


def _snapshot_meta(tmp_path, monkeypatch, entries):
    monkeypatch.setattr(build.parl_ws, "RAW", tmp_path / "raw")
    path = tmp_path / "last_run.json"
    path.write_text(json.dumps({"snapshots": entries}), encoding="utf-8")
    return path


def test_reused_snapshots(tmp_path, monkeypatch):
    path = _snapshot_meta(
        tmp_path, monkeypatch, ["nr/session_5215/20261205T160000Z", "nr/session_5216/x"]
    )
    for entry in ("nr/session_5215/20261205T160000Z", "nr/session_5216/x"):
        folder = tmp_path / "raw" / "parl_ws" / entry
        folder.mkdir(parents=True)
        (folder / "session.json").write_text("{}", encoding="utf-8")
    assert build.reused_snapshots(path, NR) == {
        5215: tmp_path / "raw" / "parl_ws" / "nr" / "session_5215" / "20261205T160000Z",
        5216: tmp_path / "raw" / "parl_ws" / "nr" / "session_5216" / "x",
    }


@pytest.mark.parametrize(
    "entries",
    [
        [],
        ["sr/session_5216/x"],  # anderer Rat
        ["nr/session_5216"],
        ["nr/session_abc/x"],
        ["nr/session_5216/fehlt"],
    ],
)
def test_reused_snapshots_rejects(tmp_path, monkeypatch, entries):
    folder = tmp_path / "raw" / "parl_ws" / "nr" / "session_5216" / "x"
    folder.mkdir(parents=True)
    (folder / "session.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError):
        build.reused_snapshots(_snapshot_meta(tmp_path, monkeypatch, entries), NR)
    with pytest.raises(RuntimeError):
        build.reused_snapshots(tmp_path / "fehlt.json", NR)


def test_rebuild_from_reused_snapshots_is_identical(built, tmp_path, monkeypatch):  # noqa: F811
    """Zweiter Export mit den Snapshots des ersten: nichts geladen, dieselben Dateien Byte für
    Byte, keine neuen Kennungen der Abstimmungen."""
    meta, _, out, tables = built
    folders = {int(f.parent.name.removeprefix("session_")): f for f in tables}

    def no_fetch(*a, **k):
        raise AssertionError("im wiederholten Export wird nichts geladen")

    monkeypatch.setattr(build, "snapshot_for", no_fetch)
    first = {f.name: f.read_bytes() for f in out.glob("*.json")}
    again = tmp_path / "again"
    meta2 = build.build_legislature(NR, 52, RULES, again, None, reuse=folders)
    assert {f.name: f.read_bytes() for f in again.glob("*.json")} == first
    assert meta2["reports"] == meta["reports"] and meta2["snapshots"] == meta["snapshots"]
    assert all(v == [] for v in meta2["vote_ids"].values())
    # Eine Session, die nicht zur Legislatur gehört, bricht ab
    with pytest.raises(RuntimeError, match="nicht in der Legislatur"):
        build.build_legislature(NR, 52, RULES, again, None, reuse={9999: tmp_path})
    assert SESSIONS[2]["id"] not in folders
