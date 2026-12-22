"""Aufruf: uv run python -m checks verify --export <Datei oder Ordner> [--raw <Ordner>] ...

Textbefunde (Entscheid E1): verify ... --text-findings <liste.json> schreibt die Liste für
--withhold-texts der Pipeline; Exit 3, wenn der Lauf rot ist und jeder Fehler ein Textbefund.

KI-Texte ohne Export: uv run python -m checks texts --raw <Ordner> [--files ...] [--json ...]

Kennungen der Befunde mit Bedeutung: uv run python -m checks codes [Anfang ...]
"""

import argparse
import sys
from pathlib import Path

from .codes import listing
from .files import Unreadable
from .findings import combined_line, console_line
from .verify import run
from .withhold import (
    ONLY_TEXTS_EXIT,
    TextFindings,
    text_findings_line,
    write_text_findings,
)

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
    v.add_argument(
        "--require-raw",
        action="store_true",
        help="Frühere Legislatur ohne Rohdaten oder Legislaturbericht als Fehler melden statt "
        "als Warnung (vor dem Upload der Website, nur mit --raw)",
    )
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
    v.add_argument(
        "--text-findings",
        type=Path,
        help="Textbefunde als JSON-Liste im Format von --withhold-texts der Pipeline schreiben; "
        f"Exit {ONLY_TEXTS_EXIT}, wenn der Lauf rot ist und jeder Fehler ein Textbefund",
    )
    v.add_argument(
        "--withhold-texts",
        type=Path,
        help="Liste, mit der der Export --withhold-texts lief (zweiter Lauf): keine genannte "
        "Textart darf im Export Sätze haben, jeder Vermerk withheldByChecks muss in der Liste "
        "stehen",
    )
    t = sub.add_parser(
        "texts",
        help="KI-Texte (content/businesses) ohne Export gegen die Rohdaten (Zitate, Namen)",
    )
    t.add_argument(
        "--raw",
        nargs="+",
        required=True,
        type=Path,
        help="Ordner mit Rohdaten-Snapshots (Pipeline-Ablage oder entpackte rohdaten.tar.gz)",
    )
    t.add_argument(
        "--files",
        nargs="+",
        type=Path,
        help="Textdateien oder Ordner (Standard: alle unter content/businesses/)",
    )
    t.add_argument("--json", type=Path, help="Befunde als JSON-Liste für den Workflow")
    c = sub.add_parser("codes", help="Kennungen der Befunde mit Schweregrad und Bedeutung")
    c.add_argument("prefix", nargs="*", help="Nur Kennungen mit diesem Anfang, z. B. vorlagen_")
    args = parser.parse_args()
    if args.command == "codes":
        lines = listing(args.prefix)
        if not lines:
            print(f"Keine Kennung mit dem Anfang {', '.join(args.prefix)}", file=sys.stderr)
            return 1
        print("\n".join(lines))
        return 0
    if args.command == "texts":
        return texts_main(parser, args)
    if args.latest_session and (args.raw or args.tag):
        parser.error("--latest-session prüft ohne Rohdaten und ohne Release-Tag (--raw, --tag)")
    if args.require_raw and args.raw is None:
        parser.error("--require-raw braucht die Rohdaten (--raw)")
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
        args.withhold_texts,
        args.require_raw,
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
    if args.text_findings is not None:
        tf = meta["text_findings"]
        result = TextFindings(tf["items"], tf["onlyTexts"], tf["hardErrors"])
        write_text_findings(result, args.text_findings)
        print(text_findings_line(result, counts["error"]))
        if not findings.ok and result.only_texts:
            return ONLY_TEXTS_EXIT
    return 0 if findings.ok else 1


def texts_main(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """checks texts: Exit 0 ohne Fehler, 1 mit Fehlern, 2 ohne Snapshot oder mit
    Rohdaten, die unlesbar sind oder eine falsche Form haben (nicht prüfbar). Warnungen
    (Namen von Ratsmitgliedern, seit config/texts.yaml 0.22.0) ändern den Exit-Code nicht."""
    from .findings import STRUCTURE_ERRORS
    from .text_files import run_texts, write_json

    for root in args.raw:
        if not root.is_dir():
            parser.error(f"--raw: kein Ordner: {root}")
    missing = [str(p) for p in args.files or [] if not p.exists()]
    if missing:
        parser.error(f"--files: nicht gefunden: {', '.join(missing)}")
    try:
        result, raw = run_texts(args.files, args.raw)
    except Unreadable as e:
        parser.error(f"--raw: Rohdatei nicht lesbar, nichts prüfbar: {e}")
    except STRUCTURE_ERRORS as e:
        # Sonst Exit 1 ohne JSON, und das gälte in den Workflows als «kein Befund»
        parser.error(f"--raw: Rohdaten mit falscher Form, nichts prüfbar: {type(e).__name__}")
    if not raw.folders:
        parser.error("--raw: kein Snapshot (session.json) gefunden, nichts prüfbar")
    for f in result.findings:
        print(f.line())
    if not raw.has_names:
        print(
            "info    P4 text_names_unchecked: keine Einzelstimmen (votings/*.json) unter --raw, "
            "Namen nicht gesucht und Zitate nicht ausgegeben"
        )
    if result.unchecked:
        print(
            f"info    P1 text_business_not_in_raw: {len(result.unchecked)} Geschäfte in keinem "
            f"Snapshot, Zitate nicht geprüft (erscheinen mit diesen Rohdaten in keinem "
            f"Bericht): {', '.join(result.unchecked[:20])}"
            + (" …" if len(result.unchecked) > 20 else "")
        )
    if args.json:
        write_json(result, args.json)
    businesses = len({f.business for f in result.errors})
    print(
        f"Ergebnis: {'bestanden' if result.ok else 'NICHT bestanden'} "
        f"({len(result.errors)} Befunde in {businesses} Geschäften, "
        f"{len(result.warnings)} Warnungen, {result.files} Dateien, {len(raw.folders)} Snapshots)"
    )
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
