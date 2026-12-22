"""Modelle und Eingriffe von Hand (config/texts.yaml 0.17.0, docs/texte.md): Kein Modell ändert
eine Textart mit Eingriff; erzwungene Läufe --rewrite und --regenerate. Nur Attrappen, keine
Aufrufe nach aussen."""

import copy

import pytest

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.__main__ import main
from pipeline.texts.checks import kind_hashes, lang_hash
from pipeline.texts.generate import retranslate_fails, review_record
from pipeline.texts.llm import ChatClient, Usage
from tests.test_texts_rewrite import (
    CHECKER,
    NO_REWRITE,
    SETTINGS,
    WRITER,
    _run,
    _server,
    _summary_finding,
)
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import TODAY

pytestmark = pytest.mark.usefixtures("fixed_today")
BID = 20260001


def _approve(record: dict, kind: str, langs=("de", "fr", "it"), status="approved") -> dict:
    record["review"].setdefault("kinds", {})[kind] = {
        "status": status,
        "date": "2026-12-16",
        "languages": list(langs) if status == "approved" else [],
        "hashes": {x: lang_hash(record, kind, x) for x in langs} if status == "approved" else {},
        "edited": [],
    }
    return record


def _blocked(api, raw, content, settings=NO_REWRITE):  # noqa: F811
    """Ein Text mit Befund in der Zusammenfassung, der bleibt (jede Prüfung meldet ihn)."""
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()])
    result = _run(settings, raw, content)
    assert result.error is None
    return log, result


def test_new_ai_check_writes_kind_hashes(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(log, lambda n: [])
    content = tmp_path / "content"
    _run(SETTINGS, raw, content)
    record = store.load(BID, content)
    assert record["checks"]["ai"]["kindHashes"] == kind_hashes(record, SETTINGS)
    assert set(record["checks"]["ai"]["kindHashes"]) == {"teaser", "summary", "summaryEasy"}


def test_no_automatic_rewrite_of_a_kind_with_intervention(api, raw, tmp_path):  # noqa: F811
    content = tmp_path / "content"
    log, _ = _blocked(api, raw, content)
    record = store.load(BID, content)
    assert record["checks"]["status"] == "fail" and "rewrite" not in record["generated"]
    store.write(_approve(record, "summary", ["de"]), content)
    before = store.load(BID, content)
    log.clear()
    result = _run(SETTINGS, raw, content)
    assert log == []  # kein Neuschreiben, keine neue Prüfung
    assert result.checked[BID] == "current" and BID not in result.rewritten
    after = store.load(BID, content)
    assert after["texts"] == before["texts"]
    assert after["review"]["kinds"] == before["review"]["kinds"]


def test_ai_correction_leaves_kinds_with_intervention(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(log, lambda n: [])
    content = tmp_path / "content"
    _run(NO_REWRITE, raw, content)
    clean = store.load(BID, content)
    src = runner.select(SETTINGS, raw, ids=str(BID)).sources[BID]

    def review(record: dict) -> tuple[dict, list]:
        calls: list = []
        client = ChatClient(
            CHECKER.endpoint,
            transport=_server(calls, lambda n: [_summary_finding()]),
            retry_wait=0,
        )
        out = review_record(src, record, SETTINGS, CHECKER, client, None, WRITER, client)
        return out, _systems(calls)

    out, calls = review(_approve(copy.deepcopy(clean), "summary", ["de"]))
    assert "correct" not in calls and "aiCorrection" not in out["generated"]
    assert out["texts"]["de"]["summary"] == clean["texts"]["de"]["summary"]
    # ohne Eingriff korrigiert der Schreiber die Zusammenfassung
    out, calls = review(copy.deepcopy(clean))
    assert "correct" in calls and out["generated"]["aiCorrection"]["changedSentences"] == 1


def test_retranslation_leaves_kinds_with_intervention(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(log, lambda n: [])
    content = tmp_path / "content"
    _run(NO_REWRITE, raw, content)
    record = store.load(BID, content)
    record["checks"]["rules"].append(
        {
            "check": "german_word",
            "level": "fail",
            "lang": "fr",
            "text": "summary",
            "sentence": 1,
            "detail": "Deutsches Wort in der Übersetzung: x",
        }
    )
    src = runner.select(SETTINGS, raw, ids=str(BID)).sources[BID]

    def retranslate(r: dict) -> list:
        calls: list = []
        client = ChatClient(WRITER.endpoint, transport=_server(calls, lambda n: []), retry_wait=0)
        retranslate_fails(src, r, SETTINGS, WRITER, client, None, Usage())
        return _systems(calls)

    assert retranslate(_approve(copy.deepcopy(record), "summary", ["fr"])) == []
    assert retranslate(copy.deepcopy(record)) == ["translate"]


def test_forced_rewrite_runs_again_and_only_blocked_kinds(api, raw, tmp_path):  # noqa: F811
    content = tmp_path / "content"
    log, result = _blocked(api, raw, content, settings=SETTINGS)
    assert result.rewritten[BID] == "rejected"  # automatisch einmal, ohne Erfolg
    log.clear()
    _run(SETTINGS, raw, content)
    assert log == []  # nur einmal pro Geschäft
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(
        SETTINGS,
        sel,
        WRITER,
        CHECKER,
        no_lms=True,
        content=content,
        rewrite=("summary", "summaryEasy"),
    )
    assert result.error is None
    assert _systems(log) == ["texts", "translate", "translate", "check", "check", "check"]
    rewrite = store.load(BID, content)["generated"]["rewrite"]
    # summaryEasy ist frei und wird nicht neu geschrieben
    assert rewrite["forced"] is True and rewrite["kinds"] == ["summary"]
    assert result.rewritten[BID] == "rejected"
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Neuschreiben gesperrter Textarten: verworfen (nicht mehr frei als vorher) 1" in md


def test_forced_rewrite_skips_kinds_with_intervention(api, raw, tmp_path):  # noqa: F811
    content = tmp_path / "content"
    log, _ = _blocked(api, raw, content)
    store.write(_approve(store.load(BID, content), "summary", status="rejected"), content)
    log.clear()
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(
        SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content, rewrite=("summary",)
    )
    assert log == [] and result.rewritten[BID] == "skipped"
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "nicht neu geschrieben (nicht gesperrt, mit Eingriff" in md


def test_regenerate_starts_over_and_keeps_history(api, raw, tmp_path):  # noqa: F811
    content = tmp_path / "content"
    log, _ = _blocked(api, raw, content)
    record = _approve(store.load(BID, content), "summary", ["de"])
    record["review"]["status"] = "reviewed"
    record["review"]["history"] = [
        {"date": "2026-12-16", "kind": "summary", "action": "approved", "languages": ["de"]}
    ]
    store.write(record, content)
    log.clear()
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content)
    assert log == []  # ohne --regenerate bleibt ein geprüfter Text mit Eingriff stehen
    result = runner.run(
        SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content, regenerate=True
    )
    assert result.error is None and result.generated[BID] == "generated"
    assert _systems(log)[:2] == ["facts", "texts"]
    after = store.load(BID, content)
    assert after["review"]["status"] == "unreviewed" and "kinds" not in after["review"]
    assert after["review"]["history"] == [
        *record["review"]["history"],
        {"date": TODAY, "action": "regenerated"},
    ]


def test_source_change_with_intervention_marks_source_changed(api, raw, tmp_path):  # noqa: F811
    content = tmp_path / "content"
    log, _ = _blocked(api, raw, content)
    record = _approve(store.load(BID, content), "summary", ["de"])
    record["source"]["hash"] = "sha256:alt"  # Quelle seither geändert
    store.write(record, content)
    log.clear()
    result = _run(SETTINGS, raw, content)
    assert log == [] and result.generated[BID] == "source_changed"
    after = store.load(BID, content)
    assert after["review"]["status"] == "source_changed"
    assert after["texts"] == record["texts"]


def test_cli_checks_forced_options(capsys):
    with pytest.raises(SystemExit, match="nur zusammen mit --ids"):
        main(["run", "--session", "5216", "--rewrite", "summary"])
    with pytest.raises(SystemExit, match="--rewrite: Textarten"):
        main(["run", "--ids", "26.001", "--rewrite", "summery"])
    with pytest.raises(SystemExit) as e:
        main(["run", "--ids", "26.001", "--rewrite", "summary", "--regenerate"])
    assert e.value.code == 2  # argparse: schliessen sich aus
    assert "not allowed with argument" in capsys.readouterr().err


def test_rewrite_needs_run_without_lm_studio_batch(raw):  # noqa: F811
    lms_writer, lms_checker = SETTINGS.model("qwen-27b"), SETTINGS.model("apertus-8b")
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    with pytest.raises(SystemExit, match="--no-lms"):
        runner.run(SETTINGS, sel, lms_writer, lms_checker, rewrite=("summary",))
