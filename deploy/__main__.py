"""Aufruf im Workflow «Website» (.github/workflows/deploy.yml), siehe docs/betrieb.md:

python3 -m deploy releases website|neuster|vorabfrage|dieser-lauf|pakete …
                                                    Release suchen (deploy/releases.py)
python3 -m deploy entscheid website|rollback|termin|verpasst|pruefen|zeitplan-start …
                                                    Entscheide der Workflows (deploy/entscheid.py)
uv run python -m deploy fingerprint <Tag> … --tree <Git-Baum> …
uv run python -m deploy csp <dist>                  Hashes der Inline-Skripte in dist/.htaccess
uv run python -m deploy shells <dist>               Kopien von index.html entfernen
uv run python -m deploy topics <dist>               Berichte der Sachbereiche entfernen (D33)
uv run python -m deploy redaktion <dist> <editor> <zugang>  Redaktionszugang nach dist/redaktion/
uv run python -m deploy check-release <Tag> <Ordner> Inhalt passt zum Rat im Tag
uv run python -m deploy check-rules <Ordner> <Tag> …
                                                    Beide Räte mit denselben Regeln gerechnet?
uv run python -m deploy status <Tag> … --out <Datei> --commit … --fingerprint … --trigger …
uv run python -m deploy abruf <Ordner> … --out <Datei>  data/abruf.json (laufende Sessionen)
python3 -m deploy prune-releases --releases <Datei> --tags <Datei> --live <status.json>
                                                    Releases und Tags zum Löschen (zeitplan.yml)
python3 -m deploy assets <Liste> <Verzeichnis> <assets> --out <Datei>
                                                    alte Dateien in assets/ (upload.sh)
python3 -m deploy freshness --status <status.json> --abruf <abruf.json> [--schedule-start <ISO>]
                                                    Frische pro Rat (ueberwachung.yml)
python3 -m deploy klasse --scope <Bereich> --area <Prüfstelle> --attempt <n> [--log <Datei>]
                                                    Fehlerklasse eines Schritts (M6)
python3 -m deploy stoerung --workflow <Datei> --attempt <n> --befunde <Ordner>
                                                    Störungen als Issues, Nachversuch (M7)
python3 -m deploy nachversuch --workflow <Datei> --inputs <JSON>  warten, Versuch 2 starten
python3 -m deploy textbefunde neu|zurueckgehalten …  Textbefunde von checks (M1, M2)
python3 -m deploy metanet abfragen --out <Datei> [--gate <Bereich> --attempt <n>]
                                                    Statusseite von Metanet (M17)
python3 -m deploy metanet termine --metanet <Datei> --abruf <abruf.json>
                                                    Wartung in einem festen Termin (Hinweis)
python3 -m deploy parlament [--befunde <Ordner>] [--pause <Bereich>]
                                                    Schnittstelle der Parlamentsdienste an?
python3 -m deploy paket bauen <dist> --out <Ordner> --tag … --commit … --run … --fingerprint …
python3 -m deploy paket signieren <Ordner>          (Secret in WEBSITE_SIGN_KEY)
python3 -m deploy paket aufraeumen --releases <Datei>  Releases website-… zum Löschen
                                                    Upload ohne FTP (deploy/paket.py)

Die Unterbefehle releases, entscheid, assets (Job «upload»), freshness (Überwachung), klasse,
stoerung, nachversuch, textbefunde, metanet, parlament und paket laufen nur mit deploy/ (dazu
config/) und python3 ohne uv: deploy/ braucht darum nur die Standardbibliothek.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from . import entscheid, releases
from .site import (
    SCHEDULE,
    abruf,
    add_redaktion,
    apply_csp,
    check_release,
    check_rules,
    fingerprint,
    from_main,
    live_releases,
    prune_assets,
    prune_releases,
    prune_shells,
    prune_tags,
    prune_topics,
    read_reports,
    release_keep_hours,
    status,
)


def main() -> int:
    parser = argparse.ArgumentParser(prog="deploy", description="Website für das Hosting")
    sub = parser.add_subparsers(dest="command", required=True)
    releases.add_parser(sub)
    entscheid.add_parser(sub)
    f = sub.add_parser("fingerprint", help="Kennung des Stands ausgeben")
    f.add_argument("tags", nargs="+")
    f.add_argument("--tree", action="append", default=[], help="Git-Baum (git rev-parse)")
    c = sub.add_parser("csp", help="Hashes der Inline-Skripte in .htaccess eintragen")
    c.add_argument("dist", type=Path)
    r = sub.add_parser("check-release", help="Inhalt eines Releases gegen den Rat im Tag prüfen")
    r.add_argument("tag")
    r.add_argument("folder", type=Path)
    cr = sub.add_parser("check-rules", help="Regeln der Releases beider Räte vergleichen (M9.20)")
    cr.add_argument("folder", type=Path, help="Ordner mit <Tag>/berichte/ pro Release")
    cr.add_argument("tags", nargs="+")
    h = sub.add_parser("shells", help="Byte-gleiche Kopien von index.html entfernen")
    h.add_argument("dist", type=Path)
    tp = sub.add_parser("topics", help="Berichte der Sachbereiche entfernen, keine Seite lädt sie")
    tp.add_argument("dist", type=Path)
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
    w.add_argument(
        "--schedule-start",
        default="",
        help="Start des Zeitplan-Laufs, dessen Stand eben hochgeladen wurde (ISO, UTC): "
        "massgebend ist der letzte Termin bis dahin (Job check in deploy.yml)",
    )
    k = sub.add_parser("klasse", help="Fehlerklasse eines gescheiterten Schritts (M6)")
    k.add_argument("--scope", required=True, help="Bereich aus config/stoerungen.yaml")
    k.add_argument("--area", required=True, help="Prüfstelle (areas) aus config/stoerungen.yaml")
    k.add_argument("--attempt", default="1", help="Versuch (2 = Nachversuch)")
    k.add_argument("--log", type=Path, action="append", default=[], help="Ausgabe des Schritts")
    k.add_argument("--exit-code", type=int, default=None)
    k.add_argument("--out", type=Path, default=Path("stoerung-befunde"), help="Ordner der Befunde")
    k.add_argument("--recheck-report", type=Path, help="Bericht von monitor recheck (Einzelheiten)")
    k.add_argument("--retry-input", action="append", default=[], help="Eingabe k=v für Versuch 2")
    k.add_argument(
        "--metanet",
        type=Path,
        default=None,
        help="Datei von «metanet abfragen»; mit METANET_STATUS_URL und METANET_SERVER in der "
        "Umgebung vorher neu abgefragt (Störung bei Metanet zur selben Zeit: Klasse B)",
    )
    m = sub.add_parser("stoerung", help="Störungen dieses Laufs als Issues melden (M7)")
    m.add_argument("--workflow", required=True, help="Datei des Workflows, z. B. deploy.yml")
    m.add_argument("--attempt", default="1")
    m.add_argument("--befunde", type=Path, default=None, help="Ordner mit Befunden (Artefakte)")
    m.add_argument(
        "--retry-inputs", default="", help="Eingaben des Laufs als JSON (toJSON(inputs))"
    )
    n = sub.add_parser("nachversuch", help="Warten, dann den Workflow mit attempt=2 starten")
    n.add_argument("--workflow", required=True)
    n.add_argument("--inputs", default="{}", help="Eingaben als JSON")
    n.add_argument("--until", default="", help="Nicht vor diesem Zeitpunkt (ISO, UTC; Metanet)")
    mn = sub.add_parser("metanet", help="Statusseite von Metanet (M17)")
    msub = mn.add_subparsers(dest="mode", required=True)
    ma = msub.add_parser("abfragen", help="Stand lesen und bereinigt schreiben")
    ma.add_argument("--out", type=Path, required=True, help="Bereinigte Datei (Artefakt)")
    ma.add_argument("--gate", default="", help="Bereich: bei Störung oder Wartung verschieben")
    ma.add_argument("--attempt", default="1")
    ma.add_argument(
        "--manual",
        default="false",
        help="true: von Hand gestartet (Rollback, Upload wiederholen): nur anzeigen",
    )
    ma.add_argument("--befunde", type=Path, default=Path("stoerung-befunde"))
    mt = msub.add_parser("termine", help="Angekündigte Wartung in einem festen Termin?")
    mt.add_argument("--metanet", type=Path, required=True, help="Datei von «metanet abfragen»")
    mt.add_argument("--abruf", type=Path, required=True, help="data/abruf.json der Website")
    mt.add_argument("--befunde", type=Path, default=Path("stoerung-befunde"))
    pl = sub.add_parser("parlament", help="Schnittstelle der Parlamentsdienste in Betrieb?")
    pl.add_argument("--befunde", type=Path, default=None, help="Ordner für die Befunde")
    pl.add_argument("--pause", default="", help="Bereich, dessen Lauf sonst ausfällt")
    pk = sub.add_parser("paket", help="Website als signiertes Paket (Upload ohne FTP)")
    pksub = pk.add_subparsers(dest="paket_command", required=True)
    pb = pksub.add_parser("bauen", help="website.tar.gz und manifest.json schreiben")
    pb.add_argument("dist", type=Path)
    pb.add_argument("--out", type=Path, required=True)
    pb.add_argument("--tag", required=True, help="website-<JJJJMMTT>T<hhmmss>Z (UTC)")
    pb.add_argument("--commit", required=True)
    pb.add_argument("--run", required=True)
    pb.add_argument("--fingerprint", required=True)
    pb.add_argument(
        "--base", type=Path, default=None, help="manifest.json des entpackten Pakets (nur status)"
    )
    ps = pksub.add_parser("signieren", help="manifest.sig schreiben (Secret in WEBSITE_SIGN_KEY)")
    ps.add_argument("folder", type=Path)
    pu = pksub.add_parser("auspacken", help="Paket prüfen und entpacken (Lauf nur mit status)")
    pu.add_argument("folder", type=Path, help="Ordner mit website.tar.gz und manifest.json")
    pu.add_argument("--dest", type=Path, required=True)
    pa = pksub.add_parser("aufraeumen", help="Releases website-… zum Löschen («ID Tag»)")
    pa.add_argument("--releases", type=Path, required=True, help="Zeilen «<ID> <Tag>»")
    t = sub.add_parser("textbefunde", help="Textbefunde von checks (M1, M2)")
    tsub = t.add_subparsers(dest="mode", required=True)
    tn = tsub.add_parser("neu", help="Neue Befunde gegenüber main: Geschäfte zurückhalten")
    tn.add_argument("--nachher", type=Path, required=True, help="checks texts --json nach dem Lauf")
    tn.add_argument("--vorher", type=Path, default=None, help="… derselben Dateien auf main")
    tn.add_argument("--hold", type=Path, help="IDs der zurückgehaltenen Geschäfte (eine pro Zeile)")
    tn.add_argument("--markdown", type=Path, help="Liste für Commit und Pull Request")
    tn.add_argument("--fail", action="store_true", help="Exit 1 bei neuen Befunden (Inhalte)")
    tz = tsub.add_parser("zurueckgehalten", help="Texte, die der Export weglässt (M2)")
    tz.add_argument("liste", type=Path, help="checks verify --text-findings")
    tz.add_argument("--content", type=Path, default=Path("content/businesses"))
    tz.add_argument("--scope", default=None, help="Bereich für den Befund der Störung")
    tz.add_argument(
        "--legislature",
        default="",
        help="Legislatur im Dateinamen des Befunds (zwei Einträge desselben Rats im Zeitplan)",
    )
    tz.add_argument("--befund", type=Path, default=None, help="Ordner der Befunde")
    args = parser.parse_args()

    if args.command == "releases":
        return releases.main(args)
    if args.command == "entscheid":
        return entscheid.main(args, _append)
    if args.command == "fingerprint":
        print(fingerprint(args.tags, args.tree))
    elif args.command == "csp":
        hashes = apply_csp(args.dist)
        print(f"CSP: {len(hashes)} Inline-Skript(e) erlaubt", file=sys.stderr)
    elif args.command == "check-release":
        errors = check_release(args.tag, args.folder)
        for error in errors:
            print(f"::error::{error}", file=sys.stderr)
        return 1 if errors else 0
    elif args.command == "check-rules":
        return _check_rules(args)
    elif args.command == "shells":
        removed = prune_shells(args.dist)
        print(f"Adress-Hüllen: {removed} Kopien von index.html entfernt", file=sys.stderr)
    elif args.command == "topics":
        try:
            count, size = prune_topics(args.dist)
        except ValueError as error:
            print(f"::error title=Sachbereiche::{error}; nichts entfernt", file=sys.stderr)
            return 1
        print(f"Sachbereiche: {count} Dateien entfernt, {size / 1e6:.0f} MB (bleiben im Release)")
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
    elif args.command == "klasse":
        return _klasse(args)
    elif args.command == "stoerung":
        return _stoerung(args)
    elif args.command == "nachversuch":
        return _nachversuch(args)
    elif args.command == "paket":
        return _paket(args)
    elif args.command == "textbefunde":
        return _textbefunde(args)
    elif args.command == "metanet":
        return _metanet(args)
    elif args.command == "parlament":
        return _parlament(args)
    return 0


def _attempt(text: str) -> int:
    """Versuch aus der Eingabe attempt; leer oder unlesbar = 1 (erster Versuch)."""
    return int(text) if str(text).strip().isdigit() and int(text) > 0 else 1


def _append(env: str, text: str) -> None:
    path = os.environ.get(env)
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text if text.endswith("\n") else text + "\n")


# Was bei verschiedenen Regeln zu tun ist (docs/betrieb.md, Notfall)
RULES_ACTION = (
    "Nichts hochgeladen, online bleibt der letzte gute Stand. Zu tun: den Rat mit den älteren "
    "Regeln mit denselben Regeln neu rechnen. Ist sein Datenlauf rot, zuerst die Ursache beheben; "
    "danach Actions → Zeitplan → Run workflow mit publish (rechnet beide Räte) oder den nächsten "
    "Termin abwarten. Einzelheiten: docs/betrieb.md, Notfall, «Verschiedene Regeln»."
)


def _check_rules(args) -> int:
    lines, errors = check_rules({tag: args.folder / tag / "berichte" for tag in args.tags})
    print("\n".join(lines))
    for error in errors:
        print(f"::error title=Regelversion::{error}. {RULES_ACTION}")
    if errors:
        text = "\n".join(f"- {e}" for e in errors)
        _append("GITHUB_STEP_SUMMARY", f"## Regelversion\n\n{text}\n\n{RULES_ACTION}")
    return 1 if errors else 0


def _klasse(args) -> int:
    """Gescheiterten Schritt einordnen (deploy/stoerung.py). Exit 0 nur bei Klasse B im ersten
    Versuch (Hinweis, Nachversuch); sonst 1 wie der Schritt."""
    from .stoerung import INPUT_KEY, SCOPE, klasse, load_config, recheck_details, write_befund

    cfg = load_config()
    if not SCOPE.match(args.scope):
        print(f"::error::Bereich ungültig: {args.scope[:60]!r}")
        return 1
    text = ""
    for path in args.log:
        try:
            text += path.read_text("utf-8", errors="replace") + "\n"
        except OSError:
            pass
    details: list[str] = []
    if args.recheck_report:
        try:
            details = recheck_details(json.loads(args.recheck_report.read_text("utf-8")))
        except (OSError, UnicodeDecodeError, ValueError):
            details = ["Bericht der Nachkontrolle nicht lesbar"]
    extra = {}
    for item in args.retry_input:
        key, _, value = item.partition("=")
        if INPUT_KEY.match(key):
            extra[key] = value[:200]
    active = _metanet_active(cfg, args.metanet) if args.metanet else None
    try:
        befund, lines, code = klasse(
            cfg,
            args.scope,
            args.area,
            _attempt(args.attempt),
            text,
            args.exit_code,
            details,
            extra,
            metanet=active,
        )
    except ValueError as error:
        print(f"::error::{error}")
        return 1
    write_befund(args.out, f"{args.scope}--{args.area}", befund)
    for line in lines:
        print(line)
    retry = befund["state"] == "retry"
    _append("GITHUB_OUTPUT", f"retry={'true' if retry else 'false'}\nreason={befund['reason']}")
    head = "Erster Fehlversuch, Nachversuch geplant" if retry else "Fehler"
    what = cfg["reasons"][befund["reason"]]["text"]
    _append(
        "GITHUB_STEP_SUMMARY",
        f"\n**Störung ({head}):** {what}"
        + (f" ({befund['label']})" if befund["label"] else "")
        + "\n",
    )
    return code


def _stoerung(args) -> int:
    """Störungen melden (deploy/stoerung.py). Fehler der API: Warnung, Exit 1 (der Job hat
    continue-on-error, der Lauf bleibt, wie er ist)."""
    from .stoerung import (
        ApiError,
        Run,
        displaced,
        github_from_env,
        load_config,
        observe,
        read_befunde,
        report,
        schedule_retries,
    )

    ref = os.environ.get("GITHUB_REF", "refs/heads/main")
    if ref != "refs/heads/main":
        print(f"Störungen nur auf main (hier {ref[:60]}): nichts gemeldet.")
        return 0
    cfg = load_config()
    if args.workflow not in cfg["workflows"]:
        print(f"::error::{args.workflow[:60]} fehlt in config/stoerungen.yaml (workflows)")
        return 1
    run_id = int(os.environ.get("GITHUB_RUN_ID") or 0)
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    run = Run(
        args.workflow,
        run_id,
        f"{server}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{run_id}",
        _attempt(args.attempt),
        datetime.now(UTC),
    )
    try:
        caller = json.loads(args.retry_inputs) if args.retry_inputs.strip() else None
    except ValueError:
        caller = None
    api = github_from_env()
    lines: list[str] = []
    rc = 0
    try:
        jobs = api.run_jobs(run_id)
    except ApiError as error:
        print(f"::warning title=Störungen::Jobs des Laufs nicht lesbar ({error}), nur Befunde")
        jobs, rc = [], 1
    observations = observe(cfg, args.workflow, jobs, read_befunde(args.befunde, cfg))
    lines += schedule_retries(cfg, api, observations, run, caller)
    try:
        observations += displaced(
            cfg, api, run, observations, paused=os.environ.get("DEPLOY_PAUSED") == "true"
        )
    except ApiError as error:
        print(f"::warning title=Störungen::Verdrängte Läufe nicht geprüft ({error})")
        rc = 1
    try:
        lines += report(cfg, api, observations, run)
    except ApiError as error:
        print(f"::warning title=Störungen::Issues nicht nachgeführt ({error})")
        rc = 1
    for line in lines:
        print(line)
    _append("GITHUB_STEP_SUMMARY", "\n### Störungen\n" + "\n".join(f"- {x}" for x in lines))
    return rc


def _parlament(args) -> int:
    """Stand der Schnittstelle: letzte Zeile und Ausgabe `api`. Nie rot."""
    from .parlament import MESSAGES, ON, befunde, state
    from .stoerung import load_config, write_befund

    result = state(load_config())
    message = MESSAGES[result]
    print(message if result == ON else f"::notice title=Parlamentsdienste::{message}")
    if args.befunde:
        if result != ON:
            _append("GITHUB_STEP_SUMMARY", message)
        for befund in befunde(result, args.pause):
            write_befund(args.befunde, f"{befund['scope']}-{args.pause}", befund)
    _append("GITHUB_OUTPUT", f"api={result}")
    print(result)
    return 0


def _nachversuch(args) -> int:
    from .stoerung import github_from_env, load_config, nachversuch

    code, message = nachversuch(
        load_config(),
        github_from_env(),
        args.workflow,
        args.inputs,
        os.environ.get("DEPLOY_PAUSED") == "true",
        until=args.until.strip(),
    )
    print(message)
    _append("GITHUB_STEP_SUMMARY", message.split("::")[-1])
    return code


def _metanet_active(cfg: dict, path: Path) -> dict | None:
    """Laufende Störung oder Wartung bei Metanet für `klasse`: mit den Secrets in der Umgebung
    frisch abgefragt (höchstens timeout_seconds), sonst aus der Datei (höchstens 60 Minuten alt).
    Jeder Fehler, auch ein unerwarteter: None, also Einordnung wie ohne Statusseite."""
    from . import metanet as mn

    if "metanet" not in cfg:
        return None
    url, server = mn.secrets_from_env()
    for line in mn.mask_lines(url, server):
        print(line, flush=True)
    try:
        return _metanet_fresh(cfg, path, url, server)
    except Exception:  # noqa: BLE001 - die Statusseite hält nie etwas auf (Review R2)
        print("Statusseite von Metanet: nicht lesbar, Einordnung wie ohne sie.")
        return None


def _metanet_fresh(cfg: dict, path: Path, url: str, server: str) -> dict | None:
    from . import metanet as mn

    s = mn.settings(cfg)
    now = datetime.now(UTC)
    status = None
    if url and server:
        status = mn.read(url, server, s, now)
        if status["readable"]:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(status, ensure_ascii=False, indent=1) + "\n", "utf-8")
            except OSError:
                pass
        else:
            status = None
    return mn.active_now(status or mn.load(path), s, now)


def _metanet(args) -> int:
    """Statusseite von Metanet (deploy/metanet.py). Immer Exit 0: Sie darf nie etwas aufhalten,
    auch nicht mit einem unerwarteten Fehler (dann läuft alles wie ohne sie)."""
    from . import metanet as mn

    url, server = mn.secrets_from_env()
    for line in mn.mask_lines(url, server):
        print(line, flush=True)
    try:
        return _metanet_run(args, url, server)
    except Exception as error:  # noqa: BLE001
        print(
            f"::warning title=Metanet::Statusseite nicht ausgewertet ({type(error).__name__}); "
            "alles läuft wie ohne sie."
        )
        return 0


def _metanet_run(args, url: str, server: str) -> int:
    from dataclasses import replace

    from . import metanet as mn
    from .stoerung import SCOPE, load_config, write_befund

    cfg = load_config()
    s = mn.settings(cfg)
    now = datetime.now(UTC)
    if args.mode == "termine":
        befund = mn.termine(mn.load(args.metanet), _read_json(args.abruf), s, now)
        if befund is None:
            print("Wartung in festen Terminen: kein lesbarer Stand von Metanet oder abruf.json.")
            return 0
        write_befund(args.befunde, "metanet-termin", befund)
        text = (
            "Wartung in festen Terminen: " + "; ".join(befund["details"])
            if befund["state"] == "hint"
            else "Keine angekündigte Wartung in einem festen Termin."
        )
        print(text)
        _append("GITHUB_STEP_SUMMARY", f"\n{text}\n")
        _append("GITHUB_OUTPUT", f"termin={befund['state']}")
        return 0
    mode, notes = mn.mode_override()
    for x in notes:
        print(x)
    if mode:
        s = replace(s, mode=mode)
    status = mn.read(url, server, s, now)
    configured = status["problem"] != "nicht_eingerichtet"
    if configured:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(status, ensure_ascii=False, indent=1) + "\n", "utf-8")
    line = mn.describe(status)
    print(line)
    _append("GITHUB_STEP_SUMMARY", f"\n{line}\n")
    _append("GITHUB_OUTPUT", f"configured={'true' if configured else 'false'}")
    if args.gate:
        if not SCOPE.match(args.gate):
            print(f"::warning title=Metanet::Bereich ungültig: {args.gate[:60]!r}")
            return 0
        manual = str(args.manual).strip().lower() == "true"
        befund, lines = mn.gate(status, s, args.gate, _attempt(args.attempt), now, manual=manual)
        for x in lines:
            print(x)
        if lines and not befund:
            _append("GITHUB_STEP_SUMMARY", "\n" + lines[0].split("::")[-1] + "\n")
        if befund:
            write_befund(args.befunde, f"{args.gate}--metanet", befund)
            _append("GITHUB_STEP_SUMMARY", "\n**Verschoben:** " + lines[0].split("::")[-1])
            # Wie Klasse B im ersten Versuch: die folgenden Schritte lassen den Rest aus
            _append("GITHUB_OUTPUT", "retry=true")
    return 0


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _textbefunde(args) -> int:
    from .stoerung import write_befund
    from .textbefunde import (
        held_ids,
        lines,
        load,
        new_findings,
        numbers_from_content,
        withheld_entries,
    )

    if args.mode == "neu":
        try:
            after = load(args.nachher)
            before = load(args.vorher)
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"::error::Befunde von checks nicht lesbar ({error})")
            return 1
        new = new_findings(before, after)
        new_keys = {id(x) for x in new}
        old = [x for x in after if id(x) not in new_keys]
        held = held_ids(new)
        if args.hold:
            args.hold.write_text("".join(f"{x}\n" for x in held), "utf-8")
        out = []
        if new:
            out += [
                f"Zurückgehalten von checks (neue Befunde, {len(held)} Geschäfte):",
                *lines(new),
            ]
        if old:
            out += [
                "Befunde von checks schon auf main (Hinweis, nicht zurückgehalten):",
                *lines(old),
            ]
        if args.markdown:
            args.markdown.write_text("\n".join(out) + ("\n" if out else ""), "utf-8")
        if out:
            _append("GITHUB_STEP_SUMMARY", "\n### checks texts (M1)\n" + "\n".join(out))
            print("\n".join(out))
        else:
            print("checks texts: keine Befunde in den geänderten Dateien.")
        if new:
            numbers = ", ".join(line.split(" ")[1] for line in lines(new))
            level = "error" if args.fail else "warning"
            what = "Entwurf nicht übernommen" if args.fail else "Geschäfte zurückgehalten"
            print(
                f"::{level} title=checks texts::{what}: neuer Befund in {numbers}. "
                "Zitat oder Name ändern (docs/texte.md, Regelbasierte Prüfungen)."
            )
            return 1 if args.fail else 0
        return 0
    # zurueckgehalten
    try:
        entries = withheld_entries(load(args.liste))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"::error::{args.liste.name} nicht lesbar ({error})")
        return 1
    found = lines(entries, numbers_from_content(held_ids(entries), args.content))
    if args.scope and args.befund:
        state = "fail" if entries else "ok"
        befund = {
            "scope": args.scope,
            "state": state,
            "reason": "texte_zurueckgehalten",
            "label": "",
            "details": found,
        }
        name = args.scope
        if args.legislature.isdigit():
            name += f"-leg{args.legislature}"
        write_befund(args.befund, name, befund)
    if entries:
        text = (
            f"{len(entries)} Texte von checks zurückgehalten (E1), Daten trotzdem veröffentlicht:"
        )
        print(f"::warning title=KI-Texte zurückgehalten::{text} {'; '.join(found)}")
        _append("GITHUB_STEP_SUMMARY", "\n### " + text + "\n" + "\n".join(found))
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
    start = None
    if args.schedule_start:
        try:
            start = datetime.fromisoformat(args.schedule_start.replace("Z", "+00:00"))
        except ValueError:
            start = None
        if start is None or start.tzinfo is None:
            print("::warning title=Frische::Start des Zeitplan-Laufs unlesbar, Termin mit Toleranz")
            start = None
        else:
            print(f"Nach dem Upload des Zeitplan-Laufs von {start.astimezone(UTC):%Y-%m-%dT%H:%MZ}")
    result = check(status, abruf, settings, now, api, start)
    for line in result.lines:
        print(line)
    for warning in result.warnings:
        print(f"::warning title=Frische::{warning}")
    for error in result.errors:
        print(f"::error title=Frische::{error}")
    return 1 if result.errors else 0


def _paket(args: argparse.Namespace) -> int:
    from . import paket

    if args.paket_command == "bauen":
        match = paket.WEBSITE_TAG.match(args.tag)
        if not match:
            print(f"::error::Tag ungültig: {args.tag}")
            return 1
        created = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        try:
            manifest = paket.build(
                args.dist,
                args.out,
                tag=args.tag,
                commit=args.commit,
                run=args.run,
                fingerprint=args.fingerprint,
                created=created,
                base=json.loads(args.base.read_bytes()) if args.base else None,
            )
        except ValueError as err:
            print(f"::error::Paket nicht gebaut: {err}")
            return 1
        mb = manifest["archive"]["size"] / 1_048_576
        print(f"Paket {args.tag}: {manifest['count']} Dateien, {mb:.1f} MB gepackt")
        if manifest["omitted"]:
            print(f"Nicht im Paket (nur angemeldet): {len(manifest['omitted'])} Datei(en)")
        return 0
    if args.paket_command == "auspacken":
        try:
            manifest = paket.unpack(args.folder, args.dest)
        except (ValueError, KeyError, OSError) as err:
            print(f"::error::Paket nicht entpackt: {err}")
            return 1
        print(f"Paket {manifest['tag']} entpackt: {manifest['count']} Dateien")
        return 0
    if args.paket_command == "signieren":
        try:
            public = paket.sign(args.folder, os.environ.get("WEBSITE_SIGN_KEY", ""))
        except (ValueError, OSError, subprocess.CalledProcessError) as err:
            # Meldung ohne den Wert des Secrets (seed_from_secret nennt ihn nie); openssl schreibt
            # nur Fehlertexte, nie den Schlüssel.
            detail = ""
            if isinstance(err, subprocess.CalledProcessError) and err.stderr:
                detail = " (" + err.stderr.decode(errors="replace").strip()[:300] + ")"
            print(f"::error::Paket nicht signiert: {type(err).__name__}: {err}{detail}")
            return 1
        print(f"Signiert. Öffentlicher Schlüssel (muss zum Hosting passen): {public}")
        return 0
    lines = args.releases.read_text("utf-8").splitlines()
    for line in paket.prune(lines):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
