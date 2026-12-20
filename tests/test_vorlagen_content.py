"""Form der Kurzbeschriebe zu Vorlagen in content/vorlagen/ (config/texts.yaml 0.23.0,
docs/texte.md «Kurzbeschriebe zu Vorlagen»). Läuft in CI und im Workflow «Probelauf Vorlagen»
vor dem Pull Request. Ohne Rohdaten und ohne Modell."""

import pytest
import yaml

from pipeline.texts import vorlagen as V
from pipeline.texts.settings import load_text_settings

CFG = V.probe_config(load_text_settings())
FILES = sorted(V.CONTENT.glob("*.yaml"))


@pytest.mark.parametrize("path", FILES, ids=[p.name for p in FILES])
def test_content_file(path):
    record = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert V.content_problems(record, CFG, path.name) == []


def test_content_problems_detects_form():
    sentence = {"status": "ok", "texts": {"de": "a", "fr": "b", "it": "c"}, "findings": []}
    record = {
        "id": 1,
        "number": "26.999",
        "title": {},
        "review": V.new_review(),
        "drafts": [{"number": 1, "sentence": sentence, "articles": []}],
        "sources": {},
        "generated": {},
    }
    assert V.content_problems(record, CFG, "1.yaml") == []
    assert V.content_problems(record, CFG, "2.yaml") == ["2.yaml: id passt nicht zum Dateinamen"]
    sentence["findings"] = [{"check": "too_long", "level": "warn", "lang": "de"}]
    assert V.content_problems(record, CFG, "1.yaml") == [
        "1.yaml: Vorlage 1: status passt nicht zu den Befunden"
    ]
