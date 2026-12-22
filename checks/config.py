"""Regeln, Räte und Toleranzen lesen, ohne Code aus pipeline/."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"


@dataclass(frozen=True)
class Rules:
    raw: dict
    source: str  # Datei oder «Export <id>», für den Prüfbericht

    @property
    def version(self) -> str:
        return str(self.raw["version"])

    def qualified_yes(self, council: str) -> int:
        return int(self.raw["outcome"]["qualified_majority_yes"][council])

    @property
    def qualified_patterns(self) -> list[str]:
        return list(self.raw["outcome"]["qualified_patterns"])

    @property
    def min_minority_share(self) -> float:
        return float(self.raw["filter"]["min_minority_share"])

    @property
    def sensitivity_shares(self) -> list[float]:
        return [float(x) for x in self.raw["filter"].get("sensitivity_shares", [])]

    @property
    def min_counted_votes(self) -> int:
        return int(self.raw["filter"]["min_counted_votes"])

    @property
    def min_share_for_side(self) -> float:
        return float(self.raw["group_position"]["min_share_for_side"])

    @property
    def narrow_below(self) -> float | None:
        value = self.raw["group_position"].get("narrow_below")
        return None if value is None else float(value)

    @property
    def side_share_sensitivity(self) -> list[float]:
        return [float(x) for x in self.raw["group_position"].get("side_share_sensitivity", [])]

    def min_members(self, council: str) -> int:
        value = self.raw["group_position"].get("min_members", 1)
        return int(value[council] if isinstance(value, dict) else value)

    @property
    def vote_types(self) -> dict[str, str]:
        return dict(self.raw.get("vote_types") or {})

    @property
    def vote_types_by_business_type(self) -> dict[str, list[str]]:
        """Typ -> Abkürzungen des Geschäftstyps (ab Regeln 0.17.0, sonst leer)."""
        value = self.raw.get("vote_types_by_business_type") or {}
        return {str(k): list(v or []) for k, v in value.items()}

    @property
    def vote_type_names(self) -> set[str]:
        """Mögliche Werte von voteType: Muster, Geschäftstypen und «detail» (methode.md)."""
        return {*self.vote_types, *self.vote_types_by_business_type, "detail"}

    @property
    def positive_group(self) -> str:
        return str(self.raw["axis"]["positive_group"])

    @property
    def bootstrap_samples(self) -> int:
        return int(self.raw["axis"].get("bootstrap_samples", 0))

    @property
    def bootstrap_seed(self) -> int:
        return int(self.raw["axis"].get("bootstrap_seed", 0))

    @property
    def bootstrap_decimals(self) -> int | None:
        value = self.raw["axis"].get("bootstrap_decimals")
        return None if value is None else int(value)

    @property
    def group_order(self) -> list[str]:
        """Feste Folge der Fraktionen (display.group_order, ab Regeln 0.10.0)."""
        return [str(g) for g in (self.raw.get("display") or {}).get("group_order") or []]

    @property
    def broad_center_shares(self) -> list[float]:
        return [float(x) for x in self.raw.get("camps", {}).get("broad_center_shares", [])]

    @property
    def example_vote(self) -> dict | None:
        return self.raw.get("example_vote")


def load_rules(path: Path = CONFIG / "rules.yaml") -> Rules:
    return Rules(yaml.safe_load(path.read_text(encoding="utf-8")), str(path.name))


def rules_from_export(report: dict) -> Rules:
    """Regeln, mit denen der Export gerechnet wurde (für ältere Releases)."""
    return Rules(report["source"]["rules"], f"Export {report['id']}")


@dataclass(frozen=True)
class Tolerances:
    version: str
    share: float
    axis: float
    bootstrap: float
    close_vote_margin: int


def load_tolerances(path: Path = CONFIG / "checks.yaml") -> Tolerances:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    t = data["tolerances"]
    return Tolerances(
        version=str(data["version"]),
        share=float(t["share"]),
        axis=float(t["axis"]),
        bootstrap=float(t["bootstrap"]),
        close_vote_margin=int(t["close_vote_margin"]),
    )


def text_finding_codes(path: Path = CONFIG / "checks.yaml") -> frozenset[str]:
    """Codes der Textbefunde (config/checks.yaml text_findings, ab 1.1.0): Sie sperren nur den
    KI-Text, dem checks sie zuordnet. Fehlt der Eintrag, ist kein Fehler ein Textbefund."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return frozenset(str(x) for x in data.get("text_findings") or [])


def urgency_patterns(path: Path = CONFIG / "checks.yaml") -> list[str]:
    """Muster der Dringlichkeit für den Hinweis über beide Räte (config/checks.yaml
    urgency_hint.patterns, ab 1.4.0). Fehlt der Eintrag, ist die Liste leer (keine Prüfung)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [str(x) for x in ((data.get("urgency_hint") or {}).get("patterns") or [])]


def council_seats(council: str, path: Path = CONFIG / "councils.yaml") -> int:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return int(data[council]["seats"])


def first_legislature(council: str, path: Path = CONFIG / "councils.yaml") -> int:
    """Erste aufgenommene Legislatur des Rats: Davor gibt es keine Vorlegislatur."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return int(data[council]["first_legislature"])


def council_keys(path: Path = CONFIG / "councils.yaml") -> dict[str, str]:
    """Stammdaten-Schlüssel -> Rat (NR, SR). Sprachunabhängig, anders als die Abkürzung."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {str(v["key"]): k for k, v in data.items()}


def council_slugs(path: Path = CONFIG / "councils.yaml") -> list[str]:
    """Räte klein wie in den Dateinamen (nr, sr), in der Reihenfolge der Datei (NR vor SR)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [str(k).lower() for k in data]


@dataclass(frozen=True)
class TopicFieldMap:
    """Themenfelder aus config/topics.yaml, unabhängig von pipeline/ gelesen."""

    version: str
    order: list[str]  # Themenfelder in der Reihenfolge der Datei
    labels: dict[str, dict[str, str]]
    official: dict[str, list[str]]  # Themenfeld -> amtliche Sachbereiche

    def fields_for(self, official_keys: list[str] | set[str]) -> list[str]:
        """Jedes Feld, dessen official-Liste einen der Sachbereiche enthält, in Dateifolge."""
        keys = {str(k) for k in official_keys}
        return [f for f in self.order if keys & set(self.official[f])]


def topic_fields(path: Path = CONFIG / "topics.yaml") -> TopicFieldMap:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    fields = raw.get("fields") or {}
    return TopicFieldMap(
        version=str(raw["version"]),
        order=[str(f) for f in fields],
        labels={str(f): dict(spec.get("label") or {}) for f, spec in fields.items()},
        official={
            str(f): [str(k) for k in spec.get("official") or []] for f, spec in fields.items()
        },
    )
