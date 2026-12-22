"""Regeln der Dateien beider Räte: pro Legislatur aus den Berichten (P4).

Grundlage ist allein docs/methode.md, «Regelversion der Dateien»: Stories rechnen mit den Regeln
der Legislatur ihrer Session, der Stand mit denen der neusten Legislatur im Ordner. Fehlt dort ein
ganzer Block (stories, scale, stand), gilt für diesen Block die aktuelle config/rules.yaml.
Innerhalb einer Legislatur müssen Version und Inhalt in allen Sessions- und Legislaturberichten
beider Räte gleich sein, sonst bricht combine ab: hier ein Befund, nie ein Abbruch.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import Rules

BLOCKS = ("stories", "scale", "stand")
INPUT_KINDS = ("session", "legislature")


@dataclass(frozen=True)
class RuleProblem:
    where: str
    message: str
    expected: object
    actual: object


@dataclass
class LegislatureRules:
    """Regeln pro Legislatur eines Ordners, current = aktuelle config/rules.yaml."""

    current: Rules
    by_leg: dict[int, tuple[str, dict]] = field(default_factory=dict)  # Version, source.rules
    problems: list[RuleProblem] = field(default_factory=list)

    def _block(self, leg: object, name: str) -> tuple[object, str]:
        """Block und die Version, aus der er stammt. Entscheidend ist der Schlüssel: Ein leerer
        oder unvollständiger Block wird nicht ersetzt (combine bricht dann ab)."""
        version, rules = self.by_leg.get(leg, (self.current.version, {}))
        if name in rules:
            return rules[name], version
        return self.current.raw.get(name), self.current.version

    def stories(self, leg: object) -> Rules:
        """Blöcke stories und scale; version ist die des Blocks stories."""
        block, version = self._block(leg, "stories")
        raw = {"version": version, "stories": block, "scale": self._block(leg, "scale")[0]}
        return Rules(raw, f"Regeln der Legislatur {leg}")

    @property
    def newest(self) -> int | None:
        return max(self.by_leg, default=None)

    def stand(self) -> Rules:
        """Block stand der neusten Legislatur, für alle Geschäfte und Sessionen derselbe."""
        block, version = self._block(self.newest, "stand")
        return Rules({"version": version, "stand": block}, f"Regeln der Legislatur {self.newest}")


def _canonical(rules: object) -> str:
    """Inhalt als JSON: Schlüsselfolge egal, Listenfolge zählt. Fehlend und leer sind gleich."""
    return json.dumps(rules or {}, sort_keys=True, ensure_ascii=False)


def _first_difference(a: object, b: object, path: str = "rules") -> tuple[str, object, object]:
    """Erste abweichende Stelle für die Meldung."""
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted({*a, *b}, key=str):
            if _canonical_value(a.get(key)) != _canonical_value(b.get(key)) or (
                (key in a) != (key in b)
            ):
                return _first_difference(a.get(key), b.get(key), f"{path}.{key}")
    return path, _brief(a), _brief(b)


def _canonical_value(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _brief(value: object) -> object:
    text = value if isinstance(value, str) else _canonical_value(value)
    return text if len(text) <= 120 else text[:117] + "…"


def is_input(folder: Path, path: Path, doc: object, patterns: tuple) -> bool:
    """Sessions- oder Legislaturbericht des Ordners (nicht Sachbereich, Kopfdatei, Index)."""
    return (
        path.parent == folder
        and isinstance(doc, dict)
        and any(p.match(path.name) for p in patterns)
        and doc.get("kind", "session") in INPUT_KINDS
    )


def legislature_rules(docs: dict[str, dict], current: Rules) -> LegislatureRules:
    """docs: alle Sessions- und Legislaturberichte eines Ordners nach Dateiname.

    Bei einem Widerspruch gelten für die weitere Nachrechnung die Regeln des ersten Berichts
    nach Dateiname; der Befund sperrt in jedem Fall."""
    out = LegislatureRules(current)
    first: dict[int, str] = {}
    for name, doc in sorted(docs.items()):
        source = doc.get("source") if isinstance(doc.get("source"), dict) else {}
        version = str(source.get("rulesVersion"))
        rules = source.get("rules") if isinstance(source.get("rules"), dict) else {}
        if rules and str(rules.get("version")) != version:
            out.problems.append(
                RuleProblem(f"{name}: source.rules.version", "Version der Regeln doppelt und "
                            "verschieden", version, rules.get("version"))
            )  # fmt: skip
        leg = doc.get("legislature")
        if not isinstance(leg, int) or isinstance(leg, bool):
            out.problems.append(
                RuleProblem(f"{name}: legislature", "Bericht ohne Legislatur", "Zahl", leg)
            )
            continue
        if leg not in out.by_leg:
            out.by_leg[leg], first[leg] = (version, rules), name
            continue
        want_version, want = out.by_leg[leg]
        if version != want_version:
            out.problems.append(
                RuleProblem(f"{name}: source.rulesVersion", f"Verschiedene Regelversion in "
                            f"Legislatur {leg}, verglichen mit {first[leg]}",
                            want_version, version)
            )  # fmt: skip
        elif _canonical(rules) != _canonical(want):
            path, e, a = _first_difference(want, rules)
            out.problems.append(
                RuleProblem(f"{name}: source.{path}", f"Gleiche Regelversion, anderer Inhalt in "
                            f"Legislatur {leg}, verglichen mit {first[leg]}", e, a)
            )  # fmt: skip
    return out
