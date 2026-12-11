"""Themenfelder: feste Zuordnung der amtlichen Sachbereiche (config/topics.yaml).

Regelbasiert, ohne Sprachmodell. Für den Export und die Themenwahl im Frontend:
fields_for() liefert die Themenfelder eines Geschäfts aus seinen amtlichen Sachbereichen.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from ..paths import CONFIG


@dataclass(frozen=True)
class TopicFields:
    version: str
    labels: dict[str, dict[str, str]]  # Themenfeld -> Sprache -> Bezeichnung
    official_to_field: dict[str, str]  # amtlicher Sachbereich -> Themenfeld

    def fields_for(self, official_keys: list[str] | set[str]) -> list[str]:
        """Themenfelder in der Reihenfolge von topics.yaml. Unbekannte Schlüssel fallen weg."""
        hit = {self.official_to_field[k] for k in official_keys if k in self.official_to_field}
        return [f for f in self.labels if f in hit]

    def unknown(self, official_keys: list[str] | set[str]) -> list[str]:
        """Sachbereiche aus den Daten, die in topics.yaml fehlen (neuer Sachbereich?)."""
        return sorted(k for k in official_keys if k not in self.official_to_field)


def load_topic_fields(path: Path = CONFIG / "topics.yaml") -> TopicFields:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    labels: dict[str, dict[str, str]] = {}
    mapping: dict[str, str] = {}
    for field, spec in raw["fields"].items():
        labels[field] = dict(spec["label"])
        for key in spec["official"]:
            key = str(key)
            if key in mapping:
                raise ValueError(f"Sachbereich {key} steht in {mapping[key]} und in {field}")
            mapping[key] = field
    return TopicFields(
        version=str(raw["version"]),
        labels=labels,
        official_to_field=mapping,
    )
