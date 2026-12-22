"""Kopfdateien <id>.head.json: derselbe Bericht ohne votes und businesses.

Startseite und Legislaturbilanz laden nur den Kopf, damit die Seite schneller steht. Jede Zahl
darin muss genau die des geprüften Berichts sein: Der Kopf wird nicht nachgerechnet, sondern
Schlüssel für Schlüssel mit dem Bericht verglichen.
"""

from __future__ import annotations

from pathlib import Path

from .files import JsonFiles
from .findings import Findings

HEAD_SUFFIX = ".head.json"
DROPPED = ("votes", "businesses")  # fehlen im Kopf, alles andere ist gleich
HEAD_KINDS = ("session", "legislature")  # nur diese Berichte haben einen Kopf
LIMIT = 5  # abweichende Schlüssel pro Kopf in der Meldung


def is_head(path: Path) -> bool:
    return path.name.endswith(HEAD_SUFFIX)


def load_heads(
    paths: list[Path], loader: JsonFiles | None = None
) -> dict[str, tuple[Path, object]]:
    """Kopfdateien aus den Exportordnern (oder als Datei angegeben), nach Berichts-ID."""
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob(f"*{HEAD_SUFFIX}")) if p.is_dir() else ([p] if is_head(p) else [])
    loader = loader or JsonFiles()
    return {
        f.name[: -len(HEAD_SUFFIX)]: (f, got[0])
        for f in files
        if (got := loader.read(f)) is not None
    }


def expected_head(report: dict) -> dict:
    return {k: v for k, v in report.items() if k not in DROPPED}


def check_heads(
    paths: list[Path],
    reports: dict[str, dict],
    findings: Findings,
    heads: dict[str, tuple[Path, object]] | None = None,
    skipped: set[str] | frozenset[str] = frozenset(),
) -> None:
    """skipped: Berichte, deren Prüfungen wegen eines Schemabefunds nicht laufen; ihre
    Kopfdateien werden nicht verglichen (das meldet der Hinweis checks_skipped des Berichts).
    Ebenso Berichte, bei denen Bericht oder Kopfdatei nicht lesbar ist (file_unreadable)."""
    heads = load_heads(paths) if heads is None else heads
    if not heads:
        return  # Export ohne Kopfdateien (älterer Stand): die Website lädt den ganzen Bericht
    for rid, (path, head) in sorted(heads.items()):
        if rid in skipped:
            continue
        rep = reports.get(rid)
        if rep is None:
            findings.error(
                "P4", "head_orphan", path.name, "Kopfdatei ohne gleichnamigen Bericht im Export"
            )
            continue
        exp = expected_head(rep)
        if head == exp:
            continue
        if not isinstance(head, dict):
            findings.error("P4", "head_mismatch", path.name, "Kopfdatei ist kein Objekt")
            continue
        keys = sorted(set(head) | set(exp))
        diff = [k for k in keys if head.get(k, ...) != exp.get(k, ...)]
        for k in diff[:LIMIT]:
            what = (
                "fehlt im Kopf"
                if k not in head
                else "zu viel im Kopf"
                if k not in exp
                else "Wert weicht vom Bericht ab"
            )
            findings.error("P4", "head_mismatch", f"{path.name}: {k}", what)
        if len(diff) > LIMIT:
            findings.error(
                "P4",
                "head_mismatch",
                path.name,
                f"{len(diff) - LIMIT} weitere Schlüssel weichen ab",
            )
    for rid, rep in sorted(reports.items()):
        if rep.get("kind") in HEAD_KINDS and rid not in heads and rid not in skipped:
            findings.error(
                "P4",
                "head_missing",
                rid,
                "Bericht ohne Kopfdatei, obwohl der Export Kopfdateien hat",
            )
