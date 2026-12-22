"""Ablage der KI-Texte: eine YAML-Datei pro Geschäft in content/businesses/<id>.yaml.

Die Dateien sind für das Review im Pull Request gedacht: oben Status und Texte, darunter
Belege, Prüfungen und Herkunft. Geprüfte Texte werden nie automatisch überschrieben.
"""

import hashlib
from pathlib import Path
from typing import Any

import yaml

from ..paths import ROOT

CONTENT = ROOT / "content" / "businesses"
REVIEW_STATUSES = ("unreviewed", "reviewed", "rejected", "source_changed")
ORDER = (
    "id",
    "number",
    "title",
    "review",
    "texts",
    "facts",
    "checks",
    "rejectedFacts",
    "error",
    "source",
    "generated",
)


# libyaml liest viel schneller als der reine Python-Loader und liefert dasselbe;
# ohne libyaml (PyYAML aus den Quellen gebaut) geht es mit SafeLoader weiter.
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def load_yaml(text: str) -> Any:
    """Wie yaml.safe_load, mit libyaml, wenn vorhanden."""
    return yaml.load(text, Loader=_Loader)


class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, value: str):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


def _list(dumper: yaml.SafeDumper, value: list):
    flow = all(isinstance(v, str) and len(v) < 40 for v in value)
    return dumper.represent_sequence("tag:yaml.org,2002:seq", value, flow_style=flow)


_Dumper.add_representer(str, _str)
_Dumper.add_representer(list, _list)


def header(record: dict) -> str:
    return (
        f"# KI-Texte zu Geschäft {record.get('number') or record['id']}, "
        "erzeugt mit `monitor texts generate`.\n"
        "# Review: Texte lesen, bei Bedarf korrigieren, dann review.status auf reviewed setzen\n"
        "# und `uv run monitor texts check` laufen lassen. Anleitung: docs/texte-lokal.md\n"
    )


def dump(record: dict) -> str:
    ordered = {k: record[k] for k in ORDER if k in record}
    ordered |= {k: v for k, v in record.items() if k not in ordered}
    body = yaml.dump(ordered, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=100_000)
    return header(record) + body


def path_for(business_id: int, folder: Path = CONTENT) -> Path:
    return folder / f"{business_id}.yaml"


def write(record: dict, folder: Path = CONTENT) -> Path:
    target = path_for(record["id"], folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(dump(record), encoding="utf-8")
    return target


def read(path: Path) -> dict:
    return load_yaml(path.read_text(encoding="utf-8"))


def load(business_id: int, folder: Path = CONTENT) -> dict | None:
    path = path_for(business_id, folder)
    return read(path) if path.exists() else None


def all_records(folder: Path = CONTENT) -> list[tuple[Path, dict]]:
    return [(p, read(p)) for p in sorted(folder.glob("*.yaml"))]


def file_hash(path: Path) -> str:
    """SHA-256 der Datei (Hex), Basis eines Entwurfs aus dem Dashboard (fileHash, base)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def all_records_hashed(folder: Path = CONTENT) -> list[tuple[dict, str]]:
    """Wie all_records, dazu der SHA-256 (Hex) derselben Bytes, aus denen gelesen wurde. Der
    Export nennt dessen Anfang (texts.fileHash, docs/texte.md «Für den Export»)."""
    out = []
    for path in sorted(folder.glob("*.yaml")):
        data = path.read_bytes()
        out.append((load_yaml(data.decode("utf-8")), hashlib.sha256(data).hexdigest()))
    return out


def new_review() -> dict:
    return {"status": "unreviewed", "date": None, "languages": [], "note": None}
