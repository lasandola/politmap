"""Gemeinsames Lesen von JSON (Export, Rohdaten) und YAML (KI-Texte).

Eine abgeschnittene oder kaputte Datei darf den Lauf nicht mit einem Traceback beenden: Ohne
Prüfbericht ist nicht zu sehen, was fehlt. read_json wirft Unreadable mit Datei und Grund, nie mit
Dateiinhalt. JsonFiles macht daraus den harten Befund file_unreadable (nie ein Textbefund, ohne
target) und lässt die Datei weg; der Lauf prüft den Rest und bleibt rot.

Eigene Schema- und Konfigurationsdateien (config/, checks/schema) liest dieses Modul nicht: Sind
sie kaputt, bricht der Lauf ab.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from .findings import Findings

# libyaml, wo vorhanden (viel schneller, gleiches Ergebnis), sonst der Lader in Python
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class Unreadable(ValueError):
    """Datei nicht lesbar. ValueError, damit Findings.guard sie nie als Traceback durchlässt."""

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason


def read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as e:
        raise Unreadable(path, f"Lesefehler ({type(e).__name__})") from e


def read_json_text(path: Path) -> tuple[object, str]:
    """Inhalt und Text einer JSON-Datei (UTF-8)."""
    data = read_bytes(path)
    if not data.strip():
        raise Unreadable(path, "leere Datei")
    try:
        # wie read_text: Zeilenumbrüche vereinheitlicht (Formatprüfungen vergleichen den Text)
        text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as e:
        raise Unreadable(path, f"kein UTF-8 (Byte {e.start})") from e
    try:
        return json.loads(text), text
    except json.JSONDecodeError as e:
        raise Unreadable(path, f"kein gültiges JSON (Zeile {e.lineno}, Spalte {e.colno})") from e
    except (ValueError, RecursionError) as e:  # Zahl zu lang, zu tief verschachtelt
        raise Unreadable(path, f"kein gültiges JSON ({type(e).__name__})") from e


def read_json(path: Path) -> object:
    return read_json_text(path)[0]


def parse_yaml(text: str) -> object:
    """Wie yaml.safe_load, mit libyaml, wo vorhanden."""
    return yaml.load(text, Loader=YAML_LOADER)


def report_unreadable(e: Unreadable, check: str, findings: Findings) -> None:
    findings.error(
        check,
        "file_unreadable",
        str(e.path),
        "Datei nicht lesbar, nicht geprüft",
        expected="lesbare Datei (UTF-8)",
        actual=e.reason,
    )


class JsonFiles:
    """Lader des Exports: Eine unlesbare Datei wird einmal gemeldet und dann ausgelassen (None).
    Ohne findings wirft er Unreadable."""

    def __init__(self, findings: Findings | None = None) -> None:
        self.findings = findings
        self.unreadable: set[Path] = set()

    def read(self, path: Path) -> tuple[object, str] | None:
        try:
            return read_json_text(path)
        except Unreadable as e:
            if self.findings is None:
                raise
            if path not in self.unreadable:
                self.unreadable.add(path)
                report_unreadable(e, "P4", self.findings)
            return None
