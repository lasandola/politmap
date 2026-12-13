"""Aufruf im Workflow «Website» (.github/workflows/deploy.yml), siehe docs/betrieb.md:

… | uv run python -m deploy select                 Releases für die Website (stdin: alle Tags)
uv run python -m deploy fingerprint <Tag> … --tree <Git-Baum> …
uv run python -m deploy csp <dist>                  Hashes der Inline-Skripte in dist/.htaccess
uv run python -m deploy shells <dist>               Kopien von index.html entfernen
uv run python -m deploy redaktion <dist> <editor> <zugang>  Redaktionszugang nach dist/redaktion/
uv run python -m deploy check-release <Tag> <Ordner> Inhalt passt zum Rat im Tag
uv run python -m deploy status <Tag> … --out <Datei> --commit … --fingerprint … --trigger …
python3 -m deploy assets <Liste> <Verzeichnis> <assets> --out <Datei>
                                                    alte Dateien in assets/ (upload.sh)

Der Unterbefehl assets läuft im Job «upload» nur mit dem Ordner deploy/ und python3 ohne uv:
deploy/ braucht darum nur die Standardbibliothek.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .site import (
    add_redaktion,
    apply_csp,
    check_release,
    fingerprint,
    prune_assets,
    prune_shells,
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
    a = sub.add_parser("assets", help="Alte Dateien in assets/ bestimmen (Namen auf stdout)")
    a.add_argument("listing", type=Path, help="Ausgabe von cls -1 in assets/ auf dem Server")
    a.add_argument("index", type=Path, help="bisheriges Verzeichnis .politmap-assets")
    a.add_argument("assets", type=Path, help="assets/ des aktuellen Stands")
    a.add_argument("--out", type=Path, required=True, help="neues Verzeichnis")
    a.add_argument("--now", type=int, default=None, help="Unix-Zeit (Standard: jetzt)")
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
