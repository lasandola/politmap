"""Entscheide der Workflows, die mehr als eine einfache Bedingung sind (M9.12):
`python3 -m deploy entscheid …`.

- website: Was macht «Website»? skip (nichts), status (nur data/status.json) oder full.
- rollback: Ist rollback_run ein erfolgreicher Website-Lauf auf main?
- termin: Hat ein anderer Zeitplan-Lauf diesen Termin schon abgerufen (BM2)?
- verpasst: Lief seit dem letzten Wochen- oder Schlusslauf ein Datenlauf? Wenn nicht, holt der
  Zeitplan ihn nach.
- pruefen, zeitplan-start: Darf «Prüfen» abfragen und danach den Zeitplan starten?

Starten, laden und hochladen bleibt im Workflow; hier fällt nur der Entscheid. Gelesen wird mit
`gh api` (deploy/releases.py). Nur Standardbibliothek.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .releases import STOP, ApiError, gh_json, published, since
from .site import fingerprint

ZEITPLAN_RUNS = "actions/workflows/zeitplan.yml/runs"
# Titel (run-name in zeitplan.yml) eines Zeitplans, den «Prüfen» bzw. ein Mensch gestartet hat
FROM_CHECK = "Zeitplan (Prüfen)"
BY_HAND = "Zeitplan (von Hand)"
# Teile von main, aus denen die Website entsteht (Kennung des Stands). content/businesses/ für
# das Dashboard KI-Texte: Ein Commit nur dort ergibt einen Upload, ändert aber nicht die Texte
# der Website (die kommen aus den Releases).
TREES = ("web", "deploy", "content/businesses")


def data_jobs(jobs: list[dict]) -> int:
    """Erfolgreiche Datenläufe unter den Jobs eines Zeitplan-Laufs (Name «… / run»)."""
    return sum(
        str(j.get("name")).endswith(" / run") and j.get("conclusion") == "success" for j in jobs
    )


def run_data_jobs(run_id, get=gh_json) -> int:
    return data_jobs(get(f"actions/runs/{run_id}/jobs?per_page=100").get("jobs") or [])


# --- Website -----------------------------------------------------------------------------------


@dataclass
class Website:
    """Entscheid für «Website». live: status.json online, nur bei mode status mit neuem
    checkedAt zum Hochladen."""

    mode: str
    message: str
    outputs: dict[str, str] = field(default_factory=dict)
    live: dict | None = None


def website(
    tags: list[str],
    *,
    event: str,
    force: bool,
    has_host: bool,
    source: str,
    source_result: str,
    source_started: str,
    source_data_jobs: Callable[[], int],
    trees: Callable[[], list[str]],
    live: Callable[[], dict],
) -> Website:
    if not tags:
        return Website("skip", "Noch kein Legislatur-Release aus main: nichts zu tun.")
    if not has_host and event != "workflow_dispatch":
        return Website(
            "skip", "Hosting noch nicht eingerichtet (Secret METANET_HOST): nichts zu tun."
        )
    # Zeitplan: zählt nur, wenn ein Datenlauf stattfand (sonst war keine Session fällig).
    # Scheitert ein Rat, kann der andere trotzdem neue Releases haben: darum weiter, aber
    # checkedAt nur, wenn der ganze Lauf grün war.
    checked = ""
    if source == "Zeitplan":
        if source_data_jobs() == 0:
            return Website("skip", "Zeitplan-Lauf ohne erfolgreichen Datenlauf: nichts zu tun.")
        if source_result == "success":
            checked = source_started
    fresh = bool(checked)
    fp = fingerprint(tags, trees())
    online = live()
    # Ohne neuen Zeitplan-Lauf bleibt checkedAt, wie es online steht.
    checked = checked or " ".join(str(online.get("checkedAt") or "").split())
    outputs = {"fingerprint": fp, "checked_at": checked}
    if force or online.get("fingerprint") != fp:
        return Website("full", f"Neuer Stand {fp}: bauen und prüfen.", outputs)
    if fresh:
        text = f"Keine Änderung, nur checkedAt erneuert ({checked})."
        return Website("status", text, outputs, {**online, "checkedAt": checked})
    return Website("skip", f"Keine Änderung gegenüber dem Stand online ({fp}).", outputs)


def _trees() -> list[str]:
    command = ["git", "rev-parse", *(f"HEAD:{t}" for t in TREES)]
    return subprocess.run(command, stdout=subprocess.PIPE, check=True, text=True).stdout.split()


def _live(site_url: str) -> dict:
    """status.json online; {} ohne Adresse, nicht erreichbar oder unlesbar."""
    if not site_url:
        return {}
    url = site_url.removesuffix("/") + "/data/status.json"
    run = subprocess.run(
        ["curl", "-fsS", "--max-time", "30", url], stdout=subprocess.PIPE, check=False
    )
    try:
        data = json.loads(run.stdout) if run.returncode == 0 else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


# --- Rollback ----------------------------------------------------------------------------------


def rollback_problem(run_id: str, get=gh_json) -> str:
    """Warum rollback_run nicht gilt; leer, wenn er ein erfolgreicher Website-Lauf auf main ist
    (Supervision AP2: nie ein Lauf von einem anderen Branch)."""
    if not re.fullmatch(r"[0-9]+", run_id):
        return f"Run-ID ist keine Zahl: {run_id}"
    try:
        run = get(f"actions/runs/{run_id}")
    except ApiError:
        return f"Lauf {run_id} nicht lesbar"
    path, branch, result = (str(run.get(k)) for k in ("path", "head_branch", "conclusion"))
    if path.startswith(".github/workflows/deploy.yml") and branch == "main" and result == "success":
        return ""
    return f"Lauf {run_id} ist kein erfolgreicher Website-Lauf auf main ({path} {branch} {result})"


# --- Zeitplan und Prüfen -----------------------------------------------------------------------


def slot_done_by(planned: str, own_run: str, get=gh_json) -> str:
    """ID eines anderen Laufs, der seit dem Termin grün abgerufen hat; sonst leer. Der Auslöser
    startet denselben Termin womöglich zweimal (Supervision BM2)."""
    runs = get(f"{ZEITPLAN_RUNS}?created=>={planned}&status=success&per_page=20")
    for run in runs.get("workflow_runs") or []:
        if str(run["id"]) != own_run and run_data_jobs(run["id"], get):
            return str(run["id"])
    return ""


def data_run_since(start: str, own_run: str, get=gh_json) -> str:
    """ID des ersten anderen Zeitplan-Laufs seit start (UTC) mit einem Datenlauf, grün oder rot;
    sonst leer: Der Abruf ist ausgefallen (Schnittstelle abgeschaltet). Ein roter oder am
    Zeitlimit abgebrochener Datenlauf zählt mit, sonst liefe er bis zum nächsten Montag dreimal am
    Tag wieder in denselben Fehler. Läufe von Hand zählen nicht: Vielleicht waren sie ohne publish,
    und die API nennt die Eingaben nicht."""
    runs = get(f"{ZEITPLAN_RUNS}?created=>={start}&branch=main&per_page=100")
    for run in sorted(runs.get("workflow_runs") or [], key=lambda r: r["id"]):
        if str(run["id"]) == own_run or run.get("display_title") == BY_HAND:
            continue
        jobs = get(f"actions/runs/{run['id']}/jobs?per_page=100").get("jobs") or []
        if any(
            str(j.get("name")).endswith(" / run") and j.get("conclusion") not in (None, "skipped")
            for j in jobs
        ):
            return str(run["id"])
    return ""


def _active(get) -> int:
    runs = get(f"{ZEITPLAN_RUNS}?per_page=20").get("workflow_runs") or []
    return sum(r.get("status") != "completed" for r in runs)


def pruefen_stop(get=gh_json) -> str:
    """Warum «Prüfen» jetzt nichts abfragt; leer, wenn es weitergeht."""
    try:
        # (1) Läuft oder wartet ein Zeitplan, holt der ohnehin alles.
        if _active(get):
            return "Zeitplan läuft oder wartet: nichts zu tun."
        # (2) Letzter Zeitplan von «Prüfen» gestartet und rot, oder grün ohne neuen Release
        # (Vorabfrage und Abruf sind sich uneinig): nicht wieder starten, bis ein fester Termin
        # gelaufen ist. Begrenzt Fehler-Mails und Leerläufe.
        runs = get(f"{ZEITPLAN_RUNS}?status=completed&per_page=1").get("workflow_runs")
    except ApiError:
        return "Läufe des Zeitplans nicht lesbar: nichts geprüft."
    last = runs[0] if runs else {}
    if last.get("display_title") != FROM_CHECK:
        return ""
    if last.get("conclusion") == "failure":
        return (
            "Letzter Zeitplan aus «Prüfen» war rot: nichts gestartet, der nächste feste Termin "
            "versucht es wieder."
        )
    if last.get("conclusion") == "success":
        try:
            found = any(since(published(get), last.get("run_started_at") or "-"))
        except ApiError:
            return "Releases nicht lesbar: nichts geprüft."
        if not found:
            return (
                "Letzter Zeitplan aus «Prüfen» brachte keinen neuen Release: nichts gestartet "
                "bis zum nächsten festen Termin."
            )
    return ""


def start_stop(ref: str, get=gh_json) -> str:
    """Warum «Prüfen» trotz neuer Abstimmungen keinen Zeitplan startet; leer: starten."""
    if ref != "refs/heads/main":
        return "Neue Abstimmungen, aber nicht auf main: Zeitplan nicht gestartet."
    try:
        # Seit dem ersten Blick kann ein fester Termin begonnen haben: dann holt der alles.
        if _active(get):
            return "Neue Abstimmungen, aber ein Zeitplan läuft oder wartet schon: nicht gestartet."
    except ApiError:
        return "Neue Abstimmungen, aber Läufe des Zeitplans nicht lesbar: nicht gestartet."
    return ""


# --- Aufruf ------------------------------------------------------------------------------------


def add_parser(sub) -> None:
    p = sub.add_parser("entscheid", help="Entscheide der Workflows (M9.12)")
    modes = p.add_subparsers(dest="mode", required=True)
    w = modes.add_parser("website", help="Was «Website» macht (Angaben aus der Umgebung)")
    w.add_argument("tags", nargs="*", help="Releases für die Website")
    w.add_argument("--status-out", type=Path, required=True, help="status.json bei mode status")
    r = modes.add_parser("rollback", help="Exit 1, wenn rollback_run nicht gilt")
    r.add_argument("--run", required=True)
    t = modes.add_parser("termin", help="Lauf, der den Termin schon abgerufen hat (sonst leer)")
    t.add_argument("--planned", required=True)
    t.add_argument("--run", required=True)
    v = modes.add_parser("verpasst", help="Erster Datenlauf seit einem Termin (sonst leer)")
    v.add_argument("--since", required=True)
    v.add_argument("--run", required=True)
    modes.add_parser("pruefen", help="Ausgabe go=true|false: Vorabfrage jetzt?")
    modes.add_parser("zeitplan-start", help=f"Exit {STOP}: «Prüfen» startet keinen Zeitplan")


def main(args, append: Callable[[str, str], None]) -> int:
    """append(Variable, Text) schreibt in GITHUB_OUTPUT und GITHUB_STEP_SUMMARY."""
    env = os.environ.get

    def say(text: str) -> None:
        print(text)
        append("GITHUB_STEP_SUMMARY", text)

    try:
        if args.mode == "website":
            source_run = env("SOURCE_RUN", "")
            result = website(
                args.tags,
                event=env("EVENT", ""),
                force=env("FORCE") == "true",
                has_host=env("HAS_HOST") == "true",
                source=env("SOURCE", ""),
                source_result=env("SOURCE_RESULT", ""),
                source_started=env("SOURCE_STARTED", ""),
                source_data_jobs=lambda: run_data_jobs(source_run),
                trees=_trees,
                live=lambda: _live(env("SITE_URL", "")),
            )
            if result.live is not None:
                args.status_out.parent.mkdir(parents=True, exist_ok=True)
                text = json.dumps(result.live, indent=2, ensure_ascii=False) + "\n"
                args.status_out.write_text(text, "utf-8")
            for key, value in {**result.outputs, "mode": result.mode}.items():
                append("GITHUB_OUTPUT", f"{key}={value}")
            say(result.message)
        elif args.mode == "rollback":
            if problem := rollback_problem(args.run):
                print(f"::error::{problem}")
                return 1
        elif args.mode == "termin":
            if other := slot_done_by(args.planned, args.run):
                print(other)
        elif args.mode == "verpasst":
            if other := data_run_since(args.since, args.run):
                print(other)
        elif args.mode == "pruefen":
            say(f"Prüftermin {env('SLOT') or 'von Hand'}")
            stop = pruefen_stop()
            if stop:
                say(stop)
            append("GITHUB_OUTPUT", f"go={'false' if stop else 'true'}")
        elif stop := start_stop(env("GITHUB_REF", "")):
            say(stop)
            return STOP
    except ApiError as error:
        print(f"::error::{error} nicht lesbar", file=sys.stderr)
        return 1
    return 0
