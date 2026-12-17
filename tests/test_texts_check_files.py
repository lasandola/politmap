"""`python -m pipeline.texts check --files` (Workflow «KI-Texte», Regeländerung während des Laufs,
17.12.2026): Regelbefunde genau dieser Dateien neu, ohne Rohdaten. Danach gilt für sie dieselbe
Bedingung wie in tests/test_texts_content.py; eine Datei mit aktuellen Befunden bleibt byte-gleich,
auch wenn die Befunde in anderer Reihenfolge stehen."""

import copy
from pathlib import Path

import pytest

from pipeline.texts import __main__ as texts_main
from pipeline.texts import store
from pipeline.texts.checks import SOURCE_CHECKS, rule_findings, status
from pipeline.texts.settings import load_text_settings

SETTINGS = load_text_settings()
CONTENT = store.CONTENT  # vor monkeypatch


def _sample() -> dict:
    """Eine Datei aus content/businesses/ mit Texten und gespeicherten Befunden."""
    for path in sorted(CONTENT.glob("*.yaml")):
        record = store.read(path)
        if record.get("texts") and (record.get("checks") or {}).get("rules"):
            return record
    pytest.skip("keine Datei mit Texten und Befunden")


def _key(x):
    return (x["check"], x.get("lang"), x.get("text"), x.get("sentence"), x["detail"])


def _current(record: dict) -> bool:
    """Bedingung von tests/test_texts_content.py für eine Datei."""
    stored = sorted(_key(x) for x in record["checks"]["rules"] if x["check"] not in SOURCE_CHECKS)
    fresh = sorted(_key(x) for x in rule_findings(record, SETTINGS))
    return stored == fresh and record["checks"]["status"] == status(record, SETTINGS)


@pytest.fixture
def content(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "content" / "businesses"
    folder.mkdir(parents=True)
    monkeypatch.setattr(store, "CONTENT", folder)
    return folder


def _write(record: dict, folder: Path) -> Path:
    return store.write(record, folder)


def test_current_file_stays_byte_identical(content, tmp_path):
    record = _sample()
    assert _current(record)
    # Andere Reihenfolge der Befunde (ohne Rohdaten stehen die aus dem letzten Lauf vorne)
    record["checks"]["rules"] = list(reversed(record["checks"]["rules"]))
    path = _write(record, content)
    before = path.read_bytes()
    summary = tmp_path / "summary.md"
    texts_main.main(["check", "--files", str(path), "--summary", str(summary)])
    assert path.read_bytes() == before
    assert summary.read_text("utf-8").startswith(
        "Befunde aktuell, keine Datei geändert (1 geprüft)"
    )


def test_stale_findings_are_recomputed_and_source_findings_kept(content, tmp_path):
    record = _sample()
    stale = copy.deepcopy(record)
    bogus = {"check": "too_long", "level": "fail", "lang": "de", "text": "teaser", "detail": "alt"}
    quote = {"check": "quote_not_found", "level": "fail", "lang": "de", "detail": "aus dem Lauf"}
    stale["checks"]["rules"] = [bogus, quote, *stale["checks"]["rules"]]
    stale["checks"]["status"] = "ok"
    assert not _current(stale)
    path = _write(stale, content)
    summary = tmp_path / "summary.md"
    texts_main.main(["check", "--files", str(path), "--summary", str(summary)])
    after = store.read(path)
    assert _current(after)
    assert bogus not in after["checks"]["rules"]
    # Ohne Rohdaten bleibt ein Befund der Quelle aus dem letzten Lauf stehen (wie `check`)
    assert quote in after["checks"]["rules"]
    assert after["checks"]["status"] == "fail"
    text = summary.read_text("utf-8")
    assert text.startswith("Befunde nachgeführt in 1 von 1 Dateien (ohne Rohdaten):")
    assert f"- {record.get('number') or record['id']}: Prüfung ok → fail" in text
    # Texte und alles andere ausser den Prüfungen bleiben
    assert after["texts"] == record["texts"]
    assert {k: v for k, v in after.items() if k != "checks"} == {
        k: v for k, v in record.items() if k != "checks"
    }


def test_only_valid_paths_and_nothing_written_otherwise(content, tmp_path):
    record = _sample()
    stale = copy.deepcopy(record)
    stale["checks"]["status"] = "ok" if record["checks"]["status"] != "ok" else "fail"
    path = _write(stale, content)
    before = path.read_bytes()
    other = tmp_path / "other"
    outside = store.write(stale, other)
    named = content / "abc.yaml"
    named.write_bytes(before)
    wrong_id = content / "1.yaml"
    wrong_id.write_bytes(before)
    for bad in (outside, named, wrong_id, content / "2.yaml"):
        with pytest.raises(SystemExit):
            texts_main.main(["check", "--files", str(path), str(bad)])
        assert path.read_bytes() == before, bad


def test_files_not_with_a_selection():
    with pytest.raises(SystemExit, match="--files nicht zusammen"):
        texts_main.main(["check", "--files", "x.yaml", "--session", "5216"])
    with pytest.raises(SystemExit, match="--summary nur mit --files"):
        texts_main.main(["check", "--session", "5216", "--summary", "x.md"])
