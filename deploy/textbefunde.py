"""Textbefunde von checks in den Workflows (M1, M2): vergleichen, zusammenfassen, zurückhalten.

- `textbefunde neu` (KI-Texte, Inhalte, M1): Befunde von `checks texts` nach dem Lauf gegen die
  Befunde derselben Dateien auf main (vorher). Neu ist ein Befund, den es für Geschäft, Textart,
  Sprache und Code vorher nicht (oder seltener) gab. Neue Befunde halten das Geschäft zurück
  (Liste der IDs für den Workflow); vorher schon vorhandene stehen nur als Hinweis da: Ein Lauf
  macht sie nicht schlimmer, und ein Text von Hand wird nicht wegen eines alten Befunds gesperrt.
- `textbefunde zurueckgehalten` (Zeitplan, M2): Liste aus `checks verify --text-findings`, mit
  der der Export die Texte weglässt. Zusammenfassung und Befund für die Störung «KI-Text
  zurückgehalten» (deploy/stoerung.py).

Ausgegeben werden nur Geschäftsnummer, Textart, Sprache und Code, nie Satztext, Zitat oder Name.
Nur Standardbibliothek.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

KINDS = ("teaser", "summary", "summaryEasy", "vorlagen")
LANGS = ("de", "fr", "it")
NUMBER = re.compile(r"^number: *['\"]?([0-9][0-9.]*)['\"]? *$", re.MULTILINE)
CODE = re.compile(r"^[a-z][a-z0-9_]{0,60}$")


def load(path: Path | None) -> list[dict]:
    """JSON-Liste von Befunden; fehlende Datei = keine Befunde. Ungültiges: ValueError."""
    if path is None or not path.exists():
        return []
    data = json.loads(path.read_text("utf-8"))
    if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
        raise ValueError(f"{path.name}: keine Liste von Befunden")
    return data


def _id(item: dict) -> int | None:
    for key in ("id", "business"):
        value = item.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return None


def _key(item: dict) -> tuple:
    return (_id(item), item.get("kind"), item.get("lang"), str(item.get("code")))


def new_findings(before: list[dict], after: list[dict]) -> list[dict]:
    """Befunde aus after, die es in before (gleicher Schlüssel) nicht so oft gab."""
    left = Counter(_key(x) for x in before)
    out = []
    for item in after:
        key = _key(item)
        if left[key] > 0:
            left[key] -= 1
        else:
            out.append(item)
    return out


def lines(items: list[dict], numbers: dict[int, str] | None = None) -> list[str]:
    """«- <Nummer> <Textart> (<Sprachen>): <Code>», je Geschäft, Textart und Code eine Zeile."""
    numbers = numbers or {}
    groups: dict[tuple, set] = {}
    for item in items:
        bid = _id(item)
        number = str(item.get("business") or "") if "id" in item else ""
        if not re.fullmatch(r"[0-9][0-9.]*", number):
            number = numbers.get(bid, str(bid))
        kind = item.get("kind") if item.get("kind") in KINDS else "Geschäft"
        code = str(item.get("code"))
        code = code if CODE.match(code) else "unbekannt"
        lang = item.get("lang") if item.get("lang") in LANGS else None
        groups.setdefault((number, kind, code), set()).update({lang} if lang else set())
    out = []
    for (number, kind, code), langs in sorted(groups.items()):
        where = f" ({', '.join(x for x in LANGS if x in langs)})" if langs else ""
        out.append(f"- {number} {kind}{where}: {code}")
    return out


def held_ids(items: list[dict]) -> list[int]:
    return sorted({bid for x in items if (bid := _id(x)) is not None})


def numbers_from_content(ids: list[int], content: Path) -> dict[int, str]:
    """Geschäftsnummer aus content/businesses/<id>.yaml (Zeile number:), sonst die ID."""
    out = {}
    for bid in ids:
        try:
            m = NUMBER.search((content / f"{int(bid)}.yaml").read_text("utf-8"))
        except (OSError, UnicodeDecodeError):
            m = None
        out[bid] = m[1] if m else str(bid)
    return out


def withheld_entries(items: list[dict]) -> list[dict]:
    """Einträge der Liste --withhold-texts (business = ID)."""
    out = []
    for x in items:
        if _id(x) is not None:
            out.append(
                {
                    "id": _id(x),
                    "kind": x.get("kind"),
                    "lang": x.get("lang"),
                    "code": x.get("code"),
                }
            )
    return out
