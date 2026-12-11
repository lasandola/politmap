"""Prüft die committeten KI-Texte in content/businesses/ (läuft in CI, ohne Rohdaten).

Wer Texte von Hand ändert, muss danach `uv run monitor texts check` laufen lassen.
Sonst passen die gespeicherten Befunde nicht mehr zu den Texten.
"""

import pytest

from pipeline.texts import store
from pipeline.texts.checks import SOURCE_CHECKS, rule_findings, status
from pipeline.texts.settings import TEXT_KINDS, load_text_settings

SETTINGS = load_text_settings()
RECORDS = store.all_records()


def _key(x):
    return (x["check"], x.get("lang"), x.get("text"), x.get("sentence"), x["detail"])


@pytest.mark.parametrize("path,record", RECORDS, ids=[p.name for p, _ in RECORDS])
def test_content_file(path, record):
    assert path.stem == str(record["id"])
    assert record["review"]["status"] in store.REVIEW_STATUSES
    for lang, texts in (record.get("texts") or {}).items():
        assert lang in SETTINGS.languages
        assert set(texts) <= set(TEXT_KINDS)
    stored = sorted(_key(x) for x in record["checks"]["rules"] if x["check"] not in SOURCE_CHECKS)
    fresh = sorted(_key(x) for x in rule_findings(record, SETTINGS))
    assert stored == fresh, "Befunde veraltet: `uv run monitor texts check` ausführen"
    assert record["checks"]["status"] == status(record, SETTINGS)
