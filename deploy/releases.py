"""Suche nach dem richtigen Daten- oder Website-Release (`python3 -m deploy releases …`, M9.12).

Eine Stelle für alle Workflows. Gemeinsam gilt: Die Liste wird über alle Seiten gelesen (GitHub
sortiert sie nach created_at, dem Datum des Commits; `website-…` kann die ersten 100 füllen),
Entwürfe zählen nie, Vorabversionen zählen (vorläufige Stände sind welche). «Neuster» heisst
zuletzt veröffentlicht (published_at). Gewollte Unterschiede:

- website: Stand der Website, nur Code aus main (from_main, braucht den Git-Verlauf), pro Rat und
  Legislatur der neuste nach dem Abruf (Zeitstempel im Tag, select_releases). «Website» und
  «Nachkontrolle»; mit --only von Hand gewählte Tags.
- neuster: neuster Release mit diesem Präfix, auch von anderen Branches. «Pipeline» vergleicht mit
  dem letzten Stand derselben Legislatur, «Prüfbericht» prüft, was zuletzt veröffentlicht wurde.
- vorabfrage: pro Rat der neuste der neusten Legislatur, dazu, ob abstimmungen.json dabei ist.
  Ohne main-Filter wie «Pipeline»; «Prüfen» hat keinen Git-Verlauf.
- dieser-lauf: Releases, die ein Lauf des Zeitplans angelegt hat (sein Commit, veröffentlicht
  nach seinem Start).
- pakete: Pakete website-<UTC>, neuste zuerst (Zeitstempel im Tag).

Gelesen wird mit `gh api`, damit Anmeldung und Fehlertexte gleich bleiben (`deploy klasse` ordnet
sie ein). Nur Standardbibliothek: Die Jobs haben deploy/ und python3, aber kein uv.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator

from .paket import WEBSITE_TAG
from .site import LEG_TAG, from_main, select_releases

# GitHub nennt höchstens 1000 Releases, also 10 Seiten zu 100.
MAX_PAGES = 10
COUNCILS = ("nr", "sr")
VOTES_FILE = "abstimmungen.json"
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


# Exit-Code für «hier aufhören, kein Fehler». Nicht 1 oder 2: So enden Programmfehler und falsche
# Argumente, und die sollen den Schritt rot machen.
STOP = 3


class ApiError(Exception):
    """GitHub-API nicht lesbar; die Meldung von gh steht schon auf stderr."""


class Unreadable(Exception):
    """Releases eines Laufs nicht bestimmbar; der Text nennt den Grund."""


def gh_json(path: str):
    """Antwort von `gh api repos/<Repo>/<path>`."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run = subprocess.run(
        ["gh", "api", f"repos/{repo}/{path}"], stdout=subprocess.PIPE, check=False, text=True
    )
    if run.returncode:
        raise ApiError(path.split("?")[0])
    try:
        return json.loads(run.stdout)
    except ValueError:
        raise ApiError(f"{path.split('?')[0]} (kein JSON)") from None


def published(get=gh_json) -> Iterator[dict]:
    """Alle Releases ohne Entwürfe, Seite um Seite (die nächste erst bei Bedarf)."""
    for page in range(1, MAX_PAGES + 1):
        items = get(f"releases?per_page=100&page={page}")
        if not items:
            return
        yield from (r for r in items if not r.get("draft"))


def _at(release: dict) -> str:
    return release.get("published_at") or release.get("created_at") or ""


def website(releases: Iterable[dict], only: str = "", is_main=from_main) -> list[str]:
    """Tags für die Website in der Reihenfolge von select_releases (zuletzt die neuste
    Legislatur). only: von Hand gewählte Tags; fehlt einer oder stammt er nicht aus main:
    ValueError."""
    chosen = only.split()
    wanted = set(chosen)
    tags = [
        r["tag_name"]
        for r in releases
        if (r["tag_name"] in wanted if wanted else LEG_TAG.match(r["tag_name"]))
        and is_main(r.get("target_commitish") or "")
    ]
    for tag in chosen:
        if tag not in tags:
            raise ValueError(f"{tag} fehlt oder stammt nicht aus main")
    return select_releases(tags)


def newest(releases: Iterable[dict], prefix: str) -> str:
    """Zuletzt veröffentlichter Release mit diesem Präfix; leer, wenn es keinen gibt."""
    found = sorted((r for r in releases if r["tag_name"].startswith(prefix)), key=_at)
    return found[-1]["tag_name"] if found else ""


def precheck(releases: Iterable[dict]) -> list[tuple[str, str, bool]]:
    """(Rat, Tag, hat abstimmungen.json) pro Rat: neuste Legislatur, davon der zuletzt
    veröffentlichte Release. Ohne Release: Tag leer."""
    best: dict[str, tuple[int, str, dict]] = {}
    for release in releases:
        m = LEG_TAG.match(release["tag_name"])
        if m:
            key = (int(m[2]), _at(release))
            if m[1] not in best or best[m[1]][:2] <= key:
                best[m[1]] = (*key, release)
    out = []
    for council in COUNCILS:
        release = best[council][2] if council in best else {"tag_name": ""}
        assets = [a.get("name") for a in release.get("assets") or []]
        out.append((council, release["tag_name"], VOTES_FILE in assets))
    return out


def since(releases: Iterable[dict], start: str, commit: str = "") -> Iterator[str]:
    """Daten-Releases, veröffentlicht ab start (ISO, UTC); mit commit nur solche mit genau diesem
    Code. published_at, nicht created_at: created_at liegt meist vor dem Start des Laufs."""
    for r in releases:
        if (
            r["tag_name"].startswith("daten-")
            and (r.get("published_at") or "") >= start
            and (not commit or r.get("target_commitish") == commit)
        ):
            yield r["tag_name"]


def of_run(run_id: str, commit: str, get=gh_json) -> list[str]:
    """Releases eines Laufs; Unreadable mit dem Grund, wenn der Lauf oder die Liste fehlt."""
    try:
        start = get(f"actions/runs/{run_id}").get("run_started_at") or "null"
    except ApiError:
        raise Unreadable("Dieser Lauf nicht lesbar") from None
    if not _TIME.fullmatch(start):
        raise Unreadable(f"Startzeit dieses Laufs unlesbar ({start[:40]})")
    try:
        return list(since(published(get), start, commit))
    except ApiError:
        raise Unreadable("Releases nicht lesbar") from None


def packages(releases: Iterable[dict], limit: int) -> list[str]:
    """Die neusten Pakete website-<UTC>, neuste zuerst."""
    tags = (r["tag_name"] for r in releases)
    return sorted((t for t in tags if WEBSITE_TAG.match(t)), reverse=True)[:limit]


def add_parser(sub) -> None:
    p = sub.add_parser("releases", help="Den richtigen Release suchen (M9.12)")
    modes = p.add_subparsers(dest="mode", required=True)
    w = modes.add_parser("website", help="Stand der Website: neuster pro Rat und Legislatur")
    w.add_argument("--only", default="", help="nur diese Tags (mit Leerschlag getrennt)")
    w.add_argument("--council", default="", help="nur die neuste Legislatur dieses Rats")
    n = modes.add_parser("neuster", help="zuletzt veröffentlichter mit diesem Präfix")
    n.add_argument("--prefix", required=True)
    modes.add_parser("vorabfrage", help="«<rat>|<Tag>|<true|false>» pro Rat (Prüfen)")
    r = modes.add_parser("dieser-lauf", help="Releases eines Laufs, mit Leerschlag getrennt")
    r.add_argument("--run", required=True)
    r.add_argument("--commit", required=True)
    k = modes.add_parser("pakete", help="Pakete website-…, neuste zuerst")
    k.add_argument("--limit", type=int, default=5)


def main(args) -> int:
    """Ergebnis auf stdout. Fehler: Exit 1. Exit STOP, wo der Workflow bei einer gestörten API mit
    Hinweis grün aufhört: vorabfrage, dieser-lauf (Grund auf stdout, für die Zusammenfassung)."""
    try:
        if args.mode == "website":
            tags = website(published(), args.only)
            if args.council:
                tags = [t for t in tags if t.startswith(f"daten-{args.council}-leg")][-1:]
            lines = tags
        elif args.mode == "neuster":
            lines = [newest(published(), args.prefix)]
        elif args.mode == "vorabfrage":
            lines = [f"{c}|{tag}|{str(has).lower()}" for c, tag, has in precheck(published())]
        elif args.mode == "dieser-lauf":
            lines = [" ".join(of_run(args.run, args.commit))]
        else:
            lines = packages(published(), args.limit)
    except Unreadable as reason:
        print(reason)
        return STOP
    except ApiError as error:
        print(f"::error::{error} nicht lesbar", file=sys.stderr)
        return STOP if args.mode == "vorabfrage" else 1
    except ValueError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    if any(lines):
        print("\n".join(lines))
    return 0
