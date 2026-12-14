"""Aufruf: uv run python -m checks verify --export <Datei oder Ordner> [--raw <Ordner>] ..."""

import argparse
import sys
from pathlib import Path

from .findings import combined_line, console_line
from .verify import run

# Hinweise, die auch in die Konsole gehören: was nicht geprüft wurde, steht so im Job-Log
CONSOLE_INFOS = ("latest_session_only", "checks_skipped")


def main() -> int:
    parser = argparse.ArgumentParser(prog="checks", description="Prüfungen gegen Falschangaben")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("verify", help="Rohdaten (P1), Nachrechnung (P2) und Invarianten (P4)")
    v.add_argument(
        "--export",
        nargs="+",
        required=True,
        type=Path,
        help="Bilanz-Dateien oder Ordner mit Bilanzen (JSON)",
    )
    v.add_argument("--raw", type=Path, help="Ordner mit Rohdaten-Snapshots (ohne: nur P4)")
    v.add_argument("--out", type=Path, help="Ordner für pruefbericht.json und .md")
    v.add_argument("--rules", type=Path, help="Andere rules.yaml (Standard: config/rules.yaml)")
    v.add_argument(
        "--rules-from-export",
        action="store_true",
        help="Mit den Regeln rechnen, die im Export stehen (ältere Releases)",
    )
    v.add_argument(
        "--allow-old-rules",
        action="store_true",
        help="Anderen Regelstand im Export nur als Warnung melden",
    )
    v.add_argument(
        "--tag",
        help="Release-Tag (daten-<rat>-<bericht>-<snapshot>): Rat, Bericht und Snapshot prüfen",
    )
    v.add_argument(
        "--release-dir",
        type=Path,
        help="Ordner mit den Release-Dateien (bilanz.json, index-<rat>.json) für --tag",
    )
    v.add_argument(
        "--latest-session",
        action="store_true",
        help="Schneller Modus: aus Ordnern nur den neusten Sessionsbericht pro Rat mit Kopf "
        "und Index prüfen (ohne --raw und --tag, z. B. vor dem Commit)",
    )
    args = parser.parse_args()
    if args.latest_session and (args.raw or args.tag):
        parser.error("--latest-session prüft ohne Rohdaten und ohne Release-Tag (--raw, --tag)")
    findings, meta = run(
        args.export,
        args.raw,
        args.out,
        args.rules_from_export,
        args.allow_old_rules,
        args.rules,
        args.tag,
        args.release_dir,
        args.latest_session,
    )
    counts = {s: sum(f.severity == s for f in findings.items) for s in ("error", "warning")}
    for f in findings.items:
        if f.severity != "info" or f.code in CONSOLE_INFOS:
            print(console_line(f))
    for c in meta.get("combined", []):
        print(combined_line(c))
    print(
        f"Ergebnis: {'bestanden' if findings.ok else 'NICHT bestanden'} "
        f"({counts['error']} Fehler, {counts['warning']} Warnungen)"
    )
    return 0 if findings.ok else 1


if __name__ == "__main__":
    sys.exit(main())
