"""Aufruf im Workflow «Website» (.github/workflows/deploy.yml), siehe docs/betrieb.md:

… | uv run python -m deploy select                 Releases für die Website (stdin: alle Tags)
uv run python -m deploy fingerprint <Tag> … --tree <Git-Baum> …
uv run python -m deploy csp <dist>                  Hashes der Inline-Skripte in dist/.htaccess
uv run python -m deploy shells <dist>               Kopien von index.html entfernen
uv run python -m deploy redaktion <dist> <editor> <zugang>  Redaktionszugang nach dist/redaktion/
uv run python -m deploy check-release <Tag> <Ordner> Inhalt passt zum Rat im Tag
uv run python -m deploy status <Tag> … --out <Datei> --commit … --fingerprint … --trigger …
uv run python -m deploy abruf <Ordner> … --out <Datei>  data/abruf.json (laufende Sessionen)
… | python3 -m deploy from-main                     Tags aus main (stdin: «Tag Ziel»)
python3 -m deploy prune-releases --releases <Datei> --tags <Datei> --live <status.json>
                                                    Releases und Tags zum Löschen (zeitplan.yml)
python3 -m deploy assets <Liste> <Verzeichnis> <assets> --out <Datei>
                                                    alte Dateien in assets/ (upload.sh)
python3 -m deploy freshness --status <status.json> --abruf <abruf.json>
                                                    Frische pro Rat (ueberwachung.yml)

Die Unterbefehle assets (Job «upload») und freshness (Überwachung) laufen nur mit deploy/
(freshness dazu config/) und python3 ohne uv: deploy/ braucht darum nur die Standardbibliothek.
"""

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from .site import (
    SCHEDULE,
    abruf,
    add_redaktion,
    apply_csp,
    check_release,
    fingerprint,
    from_main,
    live_releases,
    prune_assets,
    prune_releases,
    prune_shells,
    prune_tags,
    read_reports,
    release_keep_hours,
    select_releases,
    status,
)


def main() -> int:
    parser = argparse.ArgumentParser(prog="deploy", description="Website für das Hosting")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("select", help="Releases für die Website wählen (Tags über stdin)")
    f = sub.add_parser("fingerprint", help="Kennung des Stands ausgeben")
    f.add_argument("tags", nargs="+")
    f.add_argument("--tree", action="append", default=[], help="Git-Baum (git rev-parse)")
    c = sub.add_parser("csp", help="Hashes der Inline-Skripte in .htaccess eintragen")
    c.add_argument("dist", type=Path)
    r = sub.add_parser("check-release", help="Inhalt eines Releases gegen den Rat im Tag prüfen")
    r.add_argument("tag")
    r.add_argument("folder", type=Path)
    h = sub.add_parser("shells", help="Byte-gleiche Kopien von index.html entfernen")
    h.add_argument("dist", type=Path)
    e = sub.add_parser("redaktion", help="Redaktionszugang nach dist/redaktion/ legen")
    e.add_argument("dist", type=Path)
    e.add_argument("editor", type=Path, help="Build von npm run build:editor")
    e.add_argument("access", type=Path, help="deploy/redaktion/")
    s = sub.add_parser("status", help="data/status.json schreiben")
    s.add_argument("tags", nargs="+")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--commit", required=True)
    s.add_argument("--fingerprint", required=True)
    s.add_argument("--trigger", required=True)
    s.add_argument("--checked-at", default=None)
    b = sub.add_parser("abruf", help="data/abruf.json für den Auslöser schreiben")
    b.add_argument("folders", nargs="+", type=Path, help="ausgepackte berichte.tar.gz")
    b.add_argument("--out", type=Path, required=True)
    sub.add_parser("from-main", help="Tags aus main ausgeben (stdin: «Tag Ziel» pro Zeile)")
    p = sub.add_parser("prune-releases", help="Alte Zwischenstände und verwaiste Tags bestimmen")
    p.add_argument("--releases", type=Path, required=True, help="«ID Tag Ziel Entwurf» pro Zeile")
    p.add_argument("--tags", type=Path, required=True, help="alle Tags des Repos, einer pro Zeile")
    p.add_argument("--live", type=Path, required=True, help="data/status.json der Website")
    p.add_argument("--schedule", type=Path, default=SCHEDULE, help="config/schedule.yaml")
    p.add_argument("--now", default=None, help="UTC-Zeit ISO (Standard: jetzt), für Tests")
    a = sub.add_parser("assets", help="Alte Dateien in assets/ bestimmen (Namen auf stdout)")
    a.add_argument("listing", type=Path, help="Ausgabe von cls -1 in assets/ auf dem Server")
    a.add_argument("index", type=Path, help="bisheriges Verzeichnis .politmap-assets")
    a.add_argument("assets", type=Path, help="assets/ des aktuellen Stands")
    a.add_argument("--out", type=Path, required=True, help="neues Verzeichnis")
    a.add_argument("--now", type=int, default=None, help="Unix-Zeit (Standard: jetzt)")
    w = sub.add_parser("freshness", help="Frische pro Rat: letzter fester Termin online?")
    w.add_argument("--status", type=Path, required=True, help="data/status.json der Website")
    w.add_argument("--abruf", type=Path, required=True, help="data/abruf.json der Website")
    w.add_argument("--schedule", type=Path, default=SCHEDULE, help="config/schedule.yaml")
    w.add_argument("--now", default=None, help="UTC-Zeit ISO (Standard: jetzt), für Tests")
    args = parser.parse_args()

    if args.command == "select":
        chosen = select_releases(sys.stdin.read().split())
        print("\n".join(chosen))
    elif args.command == "fingerprint":
        print(fingerprint(args.tags, args.tree))
    elif args.command == "csp":
        hashes = apply_csp(args.dist)
        print(f"CSP: {len(hashes)} Inline-Skript(e) erlaubt", file=sys.stderr)
    elif args.command == "check-release":
        errors = check_release(args.tag, args.folder)
        for error in errors:
            print(f"::error::{error}", file=sys.stderr)
        return 1 if errors else 0
    elif args.command == "shells":
        removed = prune_shells(args.dist)
        print(f"Adress-Hüllen: {removed} Kopien von index.html entfernt", file=sys.stderr)
    elif args.command == "redaktion":
        files = add_redaktion(args.dist, args.editor, args.access)
        print(f"Redaktion: {len(files)} Dateien ({', '.join(files)})", file=sys.stderr)
    elif args.command == "status":
        data = status(
            args.tags, args.commit, args.fingerprint, args.trigger, args.checked_at or None
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
    elif args.command == "abruf":
        data = abruf(read_reports(args.folders))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")
    elif args.command == "from-main":
        # Gleiche Regel für Website (deploy.yml) und Aufräumen (zeitplan.yml).
        for line in sys.stdin.read().splitlines():
            row = line.split()
            if len(row) >= 2 and from_main(row[1]):
                print(row[0])
    elif args.command == "prune-releases":
        # Ausgabe: «release <ID> <Tag>» und «tag <Tag>». Zählen und gelöscht werden nur
        # veröffentlichte Releases aus main; andere Branches und Entwürfe nie. Ist der Stand
        # online oder keep_hours nicht lesbar, Exit 1 und nichts ausgegeben.
        now = datetime.fromisoformat(args.now) if args.now else datetime.now(UTC)
        if now.tzinfo is None:
            parser.error("--now braucht eine Zeitzone, z. B. 2026-12-16T12:00:00+00:00")
        try:
            live = live_releases(args.live.read_text("utf-8"))
            keep_hours = release_keep_hours(args.schedule)
            rows = [line.split() for line in args.releases.read_text("utf-8").splitlines()]
            tags = args.tags.read_text("utf-8").split()
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"deploy prune-releases: {error}", file=sys.stderr)
            return 1
        # Jede Zeile mit Tag zählt als Release (kein verwaistes Tag), auch eine unvollständige.
        release_tags = {r[1] for r in rows if len(r) >= 2}
        rows = [r for r in rows if len(r) == 4 and r[0].isdigit()]
        published = [r for r in rows if r[3] == "false"]
        main_rows = [r for r in published if from_main(r[2])]
        delete = set(prune_releases([r[1] for r in main_rows], now, keep_hours, live))
        for row in main_rows:
            if row[1] in delete:
                print("release", row[0], row[1])
        # Tags der gelöschten Releases löscht der Workflow mit dem Release.
        for tag in prune_tags(tags, release_tags, now, keep_hours, live):
            print("tag", tag)
    elif args.command == "assets":
        # Strenges Lesen: Ein unlesbares Verzeichnis bricht ab, upload.sh löscht dann nichts.
        try:
            listing = args.listing.read_bytes().decode("utf-8").splitlines()
            index = args.index.read_bytes().decode("utf-8")
            local = [p.name for p in args.assets.iterdir() if p.is_file()]
            now = int(time.time()) if args.now is None else args.now
            text, delete, skipped = prune_assets(listing, index, local, now)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"deploy assets: {error}", file=sys.stderr)
            return 1
        for line in skipped:
            print(f"::warning::.politmap-assets: Zeile übergangen: {line[:80]!r}", file=sys.stderr)
        args.out.write_text(text, encoding="utf-8")
        if delete:
            print("\n".join(delete))
    elif args.command == "freshness":
        return _freshness(args, parser)
    return 0


def _freshness(args, parser) -> int:
    """Frische pro Rat (deploy/freshness.py). API über GH_TOKEN und GITHUB_REPOSITORY.

    Ausgabe: eine Zeile pro Rat (für die Zusammenfassung), Befunde als ::error, Exit 1.
    """
    from .freshness import GitHub, check, load_settings

    now = datetime.fromisoformat(args.now) if args.now else datetime.now(UTC)
    if now.tzinfo is None:
        parser.error("--now braucht eine Zeitzone, z. B. 2026-12-16T12:00:00+00:00")
    try:
        settings = load_settings(args.schedule)
        status = json.loads(args.status.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"::error title=Frische::{error}")
        return 1
    try:
        abruf = json.loads(args.abruf.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        abruf = None
    if not isinstance(status, dict) or not isinstance(abruf, dict):
        what = "status.json" if not isinstance(status, dict) else "abruf.json"
        print(f"::error title=Frische::{what} der Website nicht lesbar: Frische pro Rat unbekannt")
        return 1
    api = GitHub(
        os.environ.get("GITHUB_REPOSITORY", ""),
        os.environ.get("GH_TOKEN", ""),
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
    result = check(status, abruf, settings, now, api)
    for line in result.lines:
        print(line)
    for warning in result.warnings:
        print(f"::warning title=Frische::{warning}")
    for error in result.errors:
        print(f"::error title=Frische::{error}")
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
