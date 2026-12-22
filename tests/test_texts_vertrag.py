"""Vertragsdatei der KI-Texte (deploy/redaktion/ki-vertrag.json, docs/inhalte.md): passt zu
config/texts.yaml, und die Stellen, die sie nicht lesen können, nennen dieselben Werte."""

import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from deploy import paket, textbefunde
from deploy.site import REDAKTION_FILES
from pipeline.export import texts as export_texts
from pipeline.texts import vertrag
from pipeline.texts.settings import TextSettings, load_text_settings

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = load_text_settings()
CONTRACT = json.loads(vertrag.CONTRACT.read_text("utf-8"))


def _workflow(name: str) -> str:
    return (ROOT / ".github" / "workflows" / name).read_text("utf-8")


def test_file_matches_config():
    """Rot: `uv run monitor texts vertrag` ausführen und die Datei mit einchecken."""
    assert vertrag.CONTRACT.read_text("utf-8") == vertrag.render(SETTINGS)


def test_values_come_from_config():
    """Unabhängig vom Erzeugen: jeder Wert steht so in config/texts.yaml."""
    config = yaml.safe_load((ROOT / "config" / "texts.yaml").read_text("utf-8"))
    review, facts, source = config["review"], config["facts"], config["source"]
    assert {k: v for k, v in CONTRACT.items() if k != "note"} == {
        "kinds": list(config["limits"]),
        "languages": config["languages"],
        "hardChecks": review["hard_checks"],
        "notOverridable": review["not_overridable"],
        "maxSentenceChars": review["max_sentence_chars"],
        "maxNewFacts": review["max_new_facts"],
        "maxTranslate": review["max_translate"],
        "quoteMinChars": facts["quote_min_chars"],
        "quoteMaxChars": facts["quote_max_chars"],
        "sourceFields": source["field_labels"],
    }
    assert list(CONTRACT["sourceFields"]) == ["title", *source["fields"]]


def test_write_only_when_changed(tmp_path):
    path = tmp_path / "ki-vertrag.json"
    assert vertrag.write(SETTINGS, path) is True
    assert vertrag.write(SETTINGS, path) is False
    raw = copy.deepcopy(SETTINGS.raw)
    raw["review"]["max_translate"] = 21
    assert vertrag.write(TextSettings(raw=raw, prompts=SETTINGS.prompts), path) is True
    assert json.loads(path.read_text("utf-8"))["maxTranslate"] == 21


@pytest.mark.parametrize(
    ("section", "key"), [("review", "max_translate"), ("facts", "quote_max_chars")]
)
def test_missing_value_stops(section, key):
    raw = copy.deepcopy(SETTINGS.raw)
    del raw[section][key]
    with pytest.raises(SystemExit, match=key):
        vertrag.contract(TextSettings(raw=raw, prompts=SETTINGS.prompts))


def test_workflows_name_the_same_values():
    """inhalte.yml und texte.yml nennen Grenze und Textarten im Text (YAML liest kein JSON)."""
    inhalte, texte = _workflow("inhalte.yml"), _workflow("texte.yml")
    assert yaml.safe_load(inhalte)["env"]["MAX_TRANSLATE"] == CONTRACT["maxTranslate"]
    kinds = CONTRACT["kinds"]
    for text in (inhalte, texte):
        assert re.findall(r"kind='\(([^)]+)\)'", text) == ["|".join(kinds)]
    assert " or ".join(f'. == "{k}"' for k in kinds) in inhalte
    assert f"^$kind(,$kind){{0,{len(kinds) - 1}}}$" in inhalte
    assert f"aus {', '.join(kinds)}" in texte


def test_python_lists_match():
    kinds = CONTRACT["kinds"]
    assert list(export_texts.KINDS) == kinds
    assert list(textbefunde.KINDS) == [*kinds, "vorlagen"]
    assert list(textbefunde.LANGS) == CONTRACT["languages"]


def test_file_goes_to_hosting():
    """Mit dem Zugang aufs Hosting (REDAKTION_FILES) und ins signierte Paket, nicht «omitted»."""
    assert vertrag.CONTRACT.name in REDAKTION_FILES
    path = f"redaktion/{vertrag.CONTRACT.name}"
    assert not paket.PRIVATE.search(path) and not paket.RESERVED.search(path)


def test_no_own_values_in_readers():
    """Zugang, Editor und apply-draft.mjs nennen die Werte nicht wieder selbst."""
    names = "MAX_TRANSLATE|MAX_NEW_FACTS|MAX_QUOTE_CHARS|MAX_SENTENCE_CHARS|QUOTE_MIN|QUOTE_MAX"
    lists = "KINDS|LANGS|HARD_CHECKS|NOT_OVERRIDABLE|NO_OVERRIDE|SOURCE_FIELDS|FIELD_LABELS"
    own = re.compile(rf"\bconst (?:(?:{names})\b[^=\n]*= *\d|(?:{lists})\b[^=\n]*= *[\[{{])")
    for file in (
        "deploy/redaktion/lib.php",
        "web/src/editor/kiModel.ts",
        "web/scripts/apply-draft.mjs",
    ):
        text = (ROOT / file).read_text("utf-8")
        assert "ki-vertrag.json" in text, file
        assert not own.search(text), (file, own.search(text))
