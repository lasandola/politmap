"""Neuprüfung gesperrter Geschäfte (`run --recheck`, config/texts.yaml 0.20.4, docs/texte.md
«Neuprüfung»): nur KI-Prüfung für Geschäfte, die in de durch einen KI-Befund gesperrt sind,
ohne Eingriff von Hand und mit älterer Prompt-Version; nie Texte schreiben oder korrigieren."""

import json

import pytest

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.__main__ import main
from pipeline.texts.checks import kind_hashes, status, texts_hash
from pipeline.texts.llm import ChatClient
from tests.test_texts_reasons import (
    CHECKER,
    CLEAN_FINDING,
    RUN_CHECKER,
    SETTINGS,
    WRITER,
    check_server,
    record,  # noqa: F401 (Fixture)
)

NOTE_FR = {
    "check": "ai_new_fact",
    "lang": "fr",
    "text": "summary",
    "sentence": 1,
    "detail": "«d'ici 2028»: Der deutsche Satz nennt kein Jahr.",
    "kind": "addition",
}


def stored(rec: dict, findings: list[dict], prompt_version: str | None = "11") -> dict:
    rec = json.loads(json.dumps(rec))
    ai = {
        "model": CHECKER.describe(),
        "date": "2026-12-16",
        "textsHash": texts_hash(rec),
        "kindHashes": kind_hashes(rec, SETTINGS),
        "sentences": 15,
        "findings": findings,
    }
    if prompt_version is not None:
        ai["promptVersion"] = prompt_version
    rec["checks"]["ai"] = ai
    rec["checks"]["status"] = status(rec, SETTINGS)
    return rec


def test_hand_intervention():
    base = {"review": {"status": "unreviewed", "history": []}, "texts": {"de": {"teaser": []}}}
    assert not runner.hand_intervened(base)
    changes = [
        {"review": {"status": "reviewed"}},
        {"review": {"status": "unreviewed", "kinds": {"summary": {"status": "approved"}}}},
        {"review": {"status": "unreviewed", "history": [{"action": "edited"}]}},
        {"review": {"status": "unreviewed", "history": [{"action": "hand_text"}]}},
        {"texts": {"de": {"teaser": [{"text": "x", "facts": [], "hand": True}]}}},
        {
            "review": {
                "status": "unreviewed",
                "history": [{"action": "regenerated"}, {"action": "reset"}],
            }
        },
    ]
    for change in changes:
        assert runner.hand_intervened({**base, **change}), change
    # Ein Eingriff vor dem letzten Neuschreiben von Grund auf zählt nicht mehr
    regenerated = [{"action": "edited"}, {"action": "regenerated"}]
    assert not runner.hand_intervened({**base, "review": {"history": regenerated}})


def test_recheck_due(record):  # noqa: F811
    _, rec = record
    de = {**CLEAN_FINDING, "text": "summary"}
    assert runner.recheck_due(stored(rec, [de]), SETTINGS)
    assert runner.recheck_due(stored(rec, [de], prompt_version=None), SETTINGS)
    assert runner.recheck_due(stored(rec, [de], prompt_version="9"), SETTINGS)  # als Zahl
    assert not runner.recheck_due(
        stored(rec, [de], prompt_version=SETTINGS.prompt_version), SETTINGS
    )
    assert not runner.recheck_due(stored(rec, []), SETTINGS)
    assert not runner.recheck_due(stored(rec, [NOTE_FR]), SETTINGS)  # nur de zählt
    approved = stored(rec, [de])
    approved["review"]["kinds"] = {"teaser": {"status": "approved", "languages": ["de"]}}
    assert not runner.recheck_due(approved, SETTINGS)
    assert not runner.recheck_due(None, SETTINGS)
    assert not runner.recheck_due(rec, SETTINGS)  # ohne KI-Prüfung


@pytest.fixture
def due(record, tmp_path, monkeypatch):  # noqa: F811
    """Ein fälliges Geschäft (Befund in de, Prompts 11) in einem eigenen Ordner, dazu die
    Auswahl der Session und das Protokoll der Prüfaufträge."""
    src, rec = record
    content = tmp_path / "content"
    store.write(stored(rec, [{**CLEAN_FINDING, "text": "summary", "sentence": 2}]), content)
    raw = tmp_path / "raw" / "parl_ws" / "nr" / "session_5216"
    snapshots = sorted(p for p in raw.iterdir())
    sel = runner.select(SETTINGS, snapshots, session=5216)
    state = {"verdicts": {}, "log": []}

    def make(endpoint):
        return ChatClient(endpoint, transport=check_server(state["verdicts"], state["log"]))

    monkeypatch.setattr(runner, "make_client", make)
    return content, sel, state


def _texts(content):
    rec = store.load(20269999, content)
    return rec["texts"], rec["generated"]


def test_recheck_releases_and_is_idempotent(due):
    content, sel, state = due
    texts, generated = _texts(content)
    chosen = runner.select_recheck(sel, SETTINGS, content)
    assert list(chosen.sources) == [20269999] and "Neuprüfung: 1 von 1" in chosen.label
    result = runner.run(
        SETTINGS, chosen, WRITER, RUN_CHECKER, no_lms=True, content=content, recheck=True
    )
    assert result.error is None
    assert result.checked == {20269999: "checked"} and result.rechecked == {20269999: "released"}
    assert result.generated == {} and result.rewritten == {}
    after = store.load(20269999, content)
    ai = after["checks"]["ai"]
    assert ai["promptVersion"] == SETTINGS.prompt_version and ai["findings"] == []
    assert ai["model"]["key"] == RUN_CHECKER.key
    assert (after["texts"], after["generated"]) == (texts, generated)  # nichts geschrieben
    assert len(state["log"]) == len(SETTINGS.languages)  # ein Prüfauftrag pro Sprache
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Neu geprüft: 1, danach freigegeben: 1, weiter gesperrt: 0" in md
    assert "Korrekturrunde" not in md and "Neuschreiben" not in md
    assert "Direkt veröffentlichbar (K18): 1 von 1" in md

    # Zweiter Lauf: nicht mehr fällig, kein Aufruf
    again = runner.select_recheck(sel, SETTINGS, content)
    assert again.sources == {}
    result = runner.run(
        SETTINGS, sel, WRITER, RUN_CHECKER, no_lms=True, content=content, recheck=True
    )
    assert result.checked == {20269999: "not_due"} and len(state["log"]) == len(SETTINGS.languages)


def test_recheck_keeps_blocked_without_correction(due):
    content, sel, state = due
    texts, generated = _texts(content)
    state["verdicts"]["de.summary.2"] = {
        "verdict": "contradiction",
        "reason": "Das Zitat nennt 1500 Franken.",
    }
    chosen = runner.select_recheck(sel, SETTINGS, content)
    result = runner.run(
        SETTINGS, chosen, WRITER, RUN_CHECKER, no_lms=True, content=content, recheck=True
    )
    assert result.rechecked == {20269999: "blocked"} and result.rewritten == {}
    after = store.load(20269999, content)
    assert [x["check"] for x in after["checks"]["ai"]["findings"]] == ["ai_contradiction"]
    assert (after["texts"], after["generated"]) == (texts, generated)  # keine KI-Korrektur
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Neu geprüft: 1, danach freigegeben: 0, weiter gesperrt: 1" in md


def test_recheck_options(due, tmp_path, monkeypatch):
    content, sel, _ = due
    with pytest.raises(SystemExit, match="--recheck nicht zusammen"):
        runner.run(SETTINGS, sel, WRITER, RUN_CHECKER, content=content, recheck=True, force=True)
    monkeypatch.setattr(store, "CONTENT", content)
    snaps = [x for f in sel.snapshots for x in ("--snapshot", str(f))]
    for extra in (["--rewrite", "summary", "--ids", "20269999"], ["--regenerate"], ["--force"]):
        with pytest.raises(SystemExit, match="--recheck nicht zusammen"):
            main(["run", "--session", "5216", "--recheck", "--no-lms", *extra, *snaps])
    with pytest.raises(SystemExit, match="--recheck nicht zusammen"):
        main(["run", "--set", "pruefsatz", "--recheck", "--no-lms"])

    # Über die Kommandozeile: Freigabeliste nur mit den fälligen Geschäften
    listing = tmp_path / "direkt.json"
    summary = tmp_path / "lauf.md"
    main(
        [
            "run",
            "--session",
            "5216",
            "--recheck",
            "--no-lms",
            "--checker",
            RUN_CHECKER.key,
            "--writer",
            WRITER.key,
            "--summary",
            str(summary),
            "--publishable",
            str(listing),
            *snaps,
        ]
    )
    data = json.loads(listing.read_text(encoding="utf-8"))
    assert [x["id"] for x in data["publishable"]] == [20269999] and data["withheld"] == []
    assert "Neuprüfung: 1 von 1" in data["selection"]
    assert "Neu geprüft: 1, danach freigegeben: 1" in summary.read_text(encoding="utf-8")
