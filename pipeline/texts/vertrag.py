"""Vertragsdatei der KI-Texte: Grenzen und harte Regeln aus config/texts.yaml als JSON.

Der Redaktionszugang (PHP), der Editor (TypeScript) und web/scripts/apply-draft.mjs lesen kein YAML.
Sie nehmen ihre Werte aus deploy/redaktion/ki-vertrag.json, erzeugt mit `monitor texts vertrag` und
eingecheckt. Die Datei liegt beim Zugang, weil sie mit ihm aufs Hosting geht. Sie nennt nur Werte,
die dort jemand liest; ein Test (tests/test_texts_vertrag.py) wird rot, wenn sie nicht zu
config/texts.yaml passt. Beschreibung: docs/inhalte.md, «Vertragsdatei».
"""

import json
from pathlib import Path

from ..paths import ROOT
from .settings import TEXT_KINDS, TextSettings

CONTRACT = ROOT / "deploy" / "redaktion" / "ki-vertrag.json"
NOTE = (
    "Erzeugt aus config/texts.yaml mit «uv run monitor texts vertrag». Nicht von Hand ändern "
    "(docs/inhalte.md, Vertragsdatei)."
)


def contract(settings: TextSettings) -> dict:
    """Werte der Vertragsdatei. Ohne Ersatzwerte: Fehlt ein Eintrag in config/texts.yaml, bricht
    das Erzeugen ab, statt still eine andere Grenze zu schreiben."""
    raw = settings.raw
    try:
        review, facts, source = raw["review"], raw["facts"], raw["source"]
        fields = ["title", *source["fields"]]
        labels = source["field_labels"]
        out = {
            "note": NOTE,
            "kinds": list(TEXT_KINDS),
            "languages": list(raw["languages"]),
            "hardChecks": list(review["hard_checks"]),
            "notOverridable": list(review["not_overridable"]),
            "maxSentenceChars": review["max_sentence_chars"],
            "maxNewFacts": review["max_new_facts"],
            "maxTranslate": review["max_translate"],
            "quoteMinChars": facts["quote_min_chars"],
            "quoteMaxChars": facts["quote_max_chars"],
            # Feld -> deutsche Bezeichnung, in der Folge der Anzeige
            "sourceFields": {name: labels[name] for name in fields},
        }
    except KeyError as e:
        raise SystemExit(f"config/texts.yaml: {e.args[0]} fehlt (Vertragsdatei)") from e
    if set(raw["limits"]) != set(TEXT_KINDS):
        raise SystemExit("config/texts.yaml: limits nennt andere Textarten als TEXT_KINDS")
    if set(labels) != set(fields):
        raise SystemExit("config/texts.yaml: source.field_labels passt nicht zu source.fields")
    if not set(out["notOverridable"]) <= set(out["hardChecks"]):
        raise SystemExit("config/texts.yaml: review.not_overridable nennt eine nicht harte Regel")
    return out


def render(settings: TextSettings) -> str:
    return json.dumps(contract(settings), ensure_ascii=False, indent=2) + "\n"


def write(settings: TextSettings, path: Path = CONTRACT) -> bool:
    """Schreibt die Datei, wenn sie abweicht. Ergebnis: ob sie geändert wurde."""
    text = render(settings)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True
