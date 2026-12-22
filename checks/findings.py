"""Befunde und Prüfbericht."""

from __future__ import annotations

import json
import traceback
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .files import Unreadable, report_unreadable

# P1 Rohdaten, P2 zweite Nachrechnung, P4 Invarianten (Nummern wie im Prüfkonzept)
CHECKS = {
    "P1": "Rohdaten",
    "P2": "Zweite Nachrechnung",
    "P4": "Invarianten",
    "REF": "Referenzfälle",
}
SEVERITIES = ("error", "warning", "info")
# Fehler, die eine Prüfung wirft, wenn eine Datei eine unerwartete Struktur hat (Typ falsch,
# Feld fehlt). Sie werden zum Befund check_aborted, statt den Lauf abzubrechen.
STRUCTURE_ERRORS = (TypeError, KeyError, AttributeError, ValueError, IndexError, ArithmeticError)


@dataclass(frozen=True)
class TextTarget:
    """Der KI-Text, den ein Befund betrifft (docs/texte.md, Zurückgehalten von checks):
    Geschäft als ID (ganze Zahl > 0, Schlüssel unter businesses, nicht die Geschäftsnummer),
    Textart und Sprache (None: alle oder unbekannt). Grundlage von --text-findings."""

    business: int
    kind: str
    lang: str | None = None


@dataclass
class Finding:
    check: str
    severity: str
    code: str
    where: str
    message: str
    expected: object = None
    actual: object = None
    # Nur an Befunden, die checks einem KI-Text zuordnet (Geschäft und Textart); ob sie als
    # Textbefund gelten, entscheidet zusätzlich config/checks.yaml text_findings (text_targets.py)
    target: TextTarget | None = None

    def __post_init__(self) -> None:
        if self.check not in CHECKS:
            raise ValueError(f"Unbekannte Prüfung {self.check}")
        if self.severity not in SEVERITIES:
            raise ValueError(f"Unbekannte Schwere {self.severity}")


@dataclass
class Findings:
    items: list[Finding] = field(default_factory=list)

    def add(self, check: str, severity: str, code: str, where: str, message: str, **kw) -> None:
        self.items.append(Finding(check, severity, code, where, message, **kw))

    def error(self, check: str, code: str, where: str, message: str, **kw) -> None:
        self.add(check, "error", code, where, message, **kw)

    def warning(self, check: str, code: str, where: str, message: str, **kw) -> None:
        self.add(check, "warning", code, where, message, **kw)

    def info(self, check: str, code: str, where: str, message: str, **kw) -> None:
        self.add(check, "info", code, where, message, **kw)

    def guard(self, check: str, where: str, what: str, fn: Callable, *args, **kw) -> object:
        """fn(*args, **kw) ausführen. Bricht die Prüfung an einer unerwarteten Struktur ab,
        wird das ein Fehler (check_aborted) mit Ort im Prüfcode, nie ein Traceback: Der
        Prüfbericht bleibt rot und die übrigen Dateien werden weiter geprüft. Eine unlesbare
        Datei (files.py) wird file_unreadable."""
        try:
            return fn(*args, **kw)
        except Unreadable as e:
            report_unreadable(e, check, self)
            return None
        except STRUCTURE_ERRORS as e:
            frame = traceback.extract_tb(e.__traceback__)[-1]
            self.error(
                check,
                "check_aborted",
                where,
                f"{what} abgebrochen ({type(e).__name__} in {Path(frame.filename).name}:"
                f"{frame.lineno}): unerwartete Struktur in dieser oder einer zugehörigen Datei",
                expected="Struktur nach Schema des Exports",
                actual=str(e)[:200],
            )
            return None

    def extend(self, other: Findings) -> None:
        self.items.extend(other.items)

    def errors(self) -> list[Finding]:
        return [f for f in self.items if f.severity == "error"]

    def codes(self, severity: str | None = None) -> set[str]:
        return {f.code for f in self.items if severity is None or f.severity == severity}

    @property
    def ok(self) -> bool:
        return not self.errors()


CONSOLE_VALUE_CHARS = 60  # längere Werte nur im Prüfbericht, das Log bleibt lesbar


def _short(value: object) -> str:
    text = str(value)
    return text if len(text) <= CONSOLE_VALUE_CHARS else text[: CONSOLE_VALUE_CHARS - 1] + "…"


def console_line(f: Finding, actual_in: str = "im Export") -> str:
    """Eine Zeile fürs Log, mit Soll und Ist, damit ein Fehler ohne Artefakt lesbar ist.
    actual_in: wo das Ist steht (`checks texts` prüft Dateien: «in der Datei»)."""
    line = f"{f.severity:7} {f.check} {f.code}: {f.where}: {f.message}"
    if f.expected is None and f.actual is None:
        return line
    return f"{line} (erwartet {_short(f.expected)}, {actual_in} {_short(f.actual)})"


def combined_line(c: dict) -> str:
    """Geprüfte Dateien beider Räte eines Ordners, eine Zeile für Log und Bericht."""
    search = ", ".join(c.get("search") or []) or "kein Suchindex"
    return (
        f"Dateien beider Räte in {c['folder']}: {c['sessions']} Sessionen, "
        f"{c['shards']} Schalen, {search}"
        + (f", {len(c['stories'])} Session-Stories" if c.get("stories") else "")
        + (f", {c['stands']} Dateien zum Stand" if c.get("stands") else "")
        + (f", {c['open']} Dateien offener Geschäfte" if c.get("open") else "")
    )


def _finding_dict(f: Finding) -> dict:
    """Befund für pruefbericht.json; target nur, wenn der Befund einem KI-Text gilt."""
    out = asdict(f)
    if out["target"] is None:
        del out["target"]
    return out


def write_report(findings: Findings, meta: dict, out_dir: Path) -> tuple[Path, Path]:
    """Prüfbericht als JSON (maschinenlesbar) und Markdown (für Menschen) schreiben."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data = {
        **meta,
        "ok": findings.ok,
        "counts": {s: sum(f.severity == s for f in findings.items) for s in SEVERITIES},
        "findings": [_finding_dict(f) for f in findings.items],
    }
    json_path = out_dir / "pruefbericht.json"
    json_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    md_path = out_dir / "pruefbericht.md"
    md_path.write_text(render_markdown(data), encoding="utf-8")
    return json_path, md_path


def _cell(value: object) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("|", "\\|").replace("\n", " ")
    return text if len(text) <= 160 else text[:157] + "…"


def render_markdown(data: dict) -> str:
    status = "bestanden" if data["ok"] else "NICHT bestanden"
    lines = [
        "# Prüfbericht",
        "",
        f"**Ergebnis: {status}** ({data['counts']['error']} Fehler, "
        f"{data['counts']['warning']} Warnungen, {data['counts']['info']} Hinweise)",
        "",
    ]
    for key, label in (
        ("checked_at", "Geprüft"),
        ("commit", "Commit"),
        ("rules_version", "Regelversion der Prüfung"),
        ("rules_source", "Regeln gelesen aus"),
        ("tolerances_version", "Toleranzen"),
        ("schema_version", "Schema des Exports"),
    ):
        if data.get(key):
            lines.append(f"- {label}: {data[key]}")
    if data.get("latest_session"):
        lines.append("- Schneller Modus: nur der neuste Sessionsbericht pro Rat")
    tf = data.get("text_findings") or {}
    if tf.get("items") or tf.get("onlyTexts"):
        items = tf.get("items") or []
        lines.append(
            f"- Textbefunde (config/checks.yaml text_findings): {len(items)} Einträge in "
            f"{len({x['business'] for x in items})} Geschäften; "
            + (
                "alle Fehler sind Textbefunde (zweiter Export mit --withhold-texts möglich)"
                if tf.get("onlyTexts")
                else f"{tf.get('hardErrors')} Fehler ausserhalb der Texte (harte Sperre)"
            )
        )
    for c in data.get("combined", []):
        lines.append(f"- {combined_line(c)}")
    for rep in data.get("reports", []):
        lines.append(
            f"- Bilanz {rep['id']}: Snapshot {rep.get('snapshot')}, "
            f"Abruf {rep.get('downloadedAt')}, Regeln {rep.get('rulesVersion')}, "
            f"Abstimmungen {rep.get('votes')}, "
            f"gezählt {rep.get('counted')}"
        )
        if rep.get("largestBusiness"):
            lb = rep["largestBusiness"]
            lines.append(
                f"  - Grösstes Geschäft: {lb['number']} mit {lb['counted']} von "
                f"{rep.get('counted')} gezählten Abstimmungen ({lb['share']:.0%})"
            )
    lines.append("")
    for check, label in CHECKS.items():
        items = [f for f in data["findings"] if f["check"] == check]
        errors = sum(f["severity"] == "error" for f in items)
        lines.append(f"## {check} {label}: {'bestanden' if not errors else f'{errors} Fehler'}")
        lines.append("")
        shown = [f for f in items if f["severity"] != "info"] + [
            f for f in items if f["severity"] == "info"
        ][:50]
        if not shown:
            lines.append("Keine Befunde.")
        else:
            lines.append("| Schwere | Code | Ort | Befund | erwartet | im Export |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for f in shown:
                lines.append(
                    f"| {f['severity']} | {f['code']} | {_cell(f['where'])} "
                    f"| {_cell(f['message'])} | {_cell(f['expected'])} | {_cell(f['actual'])} |"
                )
        lines.append("")
    return "\n".join(lines)
