import argparse
import json
import sys
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import polars as pl

from .config import load_rules
from .councils import Council, council, councils
from .export.patterns import add_patterns, top_patterns
from .export.session import build_report, write_council_index, write_report
from .export.texts import BusinessTexts, WithholdError, load_withhold
from .metrics.axis import AxisUndetermined
from .metrics.coalitions import analyze
from .paths import CLEAN, DATA, DB, RAW, WEB_DATA
from .sources import parl_ws
from .texts import cli as texts_cli
from .transform import parl_ws as transform_parl_ws

# Exit-Code «nichts zu rechnen»: kein Fehler, aber auch kein Export (docs/methode.md, «Leere
# Ausschnitte»). 1 = Fehler, 2 = Aufruf ungültig (argparse) bzw. Fehler in recheck, 3 = in checks
# «nur Textbefunde», in deploy «Stopp».
EXIT_NOTHING = 4


@contextmanager
def _nothing_exits(allow_empty: bool = False):
    """Leere Session oder Legislatur: Meldung und EXIT_NOTHING (mit --allow-empty 0). Nur diese
    drei Arten; Netz- und Datenfehler gehen durch und enden mit 1."""
    from .build import NothingToCompute

    nothing = (parl_ws.NoVotesError, transform_parl_ws.NoVotes, AxisUndetermined, NothingToCompute)
    try:
        yield
    except nothing as e:
        reason = f"Achse nicht bestimmbar ({e})" if isinstance(e, AxisUndetermined) else str(e)
        print(f"Nichts zu rechnen: {reason}, kein Export")
        raise SystemExit(0 if allow_empty else EXIT_NOTHING) from None


def _fetch(c: Council, session: str) -> tuple[Path, dict[str, pl.DataFrame]]:
    folder = parl_ws.fetch_session(c, session)
    tables = transform_parl_ws.load_session(folder, c)
    transform_parl_ws.write_clean(tables, CLEAN / c.slug / folder.parent.name, DB)
    print("Prüfung gegen die Resultate der Schnittstelle: bestanden")
    print("Stimm-Tokens und Texte der Schnittstelle:")
    print(tables["token_texts"])
    print("Fraktionen (Mitglieder in der Session):")
    print(transform_parl_ws.group_seats(tables["ballots"]))
    votes = tables["votes"]
    first, last = votes["date"].min(), votes["date"].max()
    print(f"Abstimmungen: {votes.height}, Zeitraum {first} bis {last}")
    drafts = votes.filter(pl.col("draft_title").is_not_null())
    print(f"Abstimmungen mit Entwurf (Vorlage): {drafts.height} von {votes.height}")
    sample = drafts.filter(pl.col("subject") == "Gesamtabstimmung").head(10)
    for r in sample.select("vote_id", "business_number", "draft_number", "draft_title").rows():
        print("  ", *r)
    return folder, tables


def _changes_record(meta: dict, previous: Path) -> dict:
    """Geänderte Einordnungen gegenüber dem letzten veröffentlichten Stand, für den Release."""
    old = previous / f"{meta['report_id']}.json"
    old_rules = None
    if meta.get("comparedWith") and old.exists():
        old_rules = json.loads(old.read_text(encoding="utf-8"))["source"]["rulesVersion"]
    return {
        "reportId": meta["report_id"],
        "comparedWith": meta.get("comparedWith"),
        "rulesVersion": {"current": load_rules().version, "comparedWith": old_rules},
        "changes": meta["changes"],
    }


def _withhold(path: Path | None) -> dict[int, dict[str, list[str]]] | None:
    """--withhold-texts: Textbefunde von checks lesen; ungültig = Abbruch vor jedem Export."""
    if path is None:
        return None
    try:
        return load_withhold(path)
    except WithholdError as e:
        raise SystemExit(f"--withhold-texts: {e}") from None


def _analyze(
    tables: dict[str, pl.DataFrame],
    folder: Path,
    withhold: dict[int, dict[str, list[str]]] | None = None,
) -> Path:
    snapshot = folder.name
    rules = load_rules()
    result = analyze(tables["votes"], tables["ballots"], rules)
    titles = dict(tables["session_titles"].iter_rows())
    report = build_report(tables, result, rules, titles, snapshot)
    texts = BusinessTexts.load([folder], withhold=withhold)
    texts.attach(report)
    # Einzelner Lauf ohne Legislatur: Muster der Session selbst, kein Massstab (Vision PR 1)
    add_patterns(report, top_patterns(report, rules.get("patterns", "count")), report["id"], rules)
    path = write_report(report, WEB_DATA)
    write_council_index(WEB_DATA, report["council"], rules)
    # Für den Release-Schritt im Workflow: welche Rohdaten zu welcher Bilanz gehören.
    meta = {
        "report_id": report["id"],
        "snapshot": snapshot,
        "status": report["status"],
        "snapshots": [str(folder.relative_to(RAW / parl_ws.SOURCE))],
    }
    (DATA / "last_run.json").write_text(json.dumps(meta), encoding="utf-8")

    texts.log(report)
    print(f"Regeln Version {rules.version}")
    print("Achse (links nach rechts):")
    for g in result.groups:
        print(f"  {g:4} {result.coords[g]:+.3f}  Sitze {result.seats[g]}")
    print(f"Erklärter Anteil erste Dimension: {result.explained:.1%}")
    print(f"Zentrum: {result.center}, Bootstrap: {result.center_bootstrap}")
    if result.excluded_groups:
        print("Nicht ausgewertet (unter Mindestgrösse):", result.excluded_groups)
    for line in result.log:
        print("Protokoll:", line)
    t = report["totals"]
    print(f"Abstimmungen {t['votes']}, gezählt {t['counted']}, gefiltert {t['filtered']}")
    for c in report["coalitionTypes"]:
        share = (
            "keine Anteile, unter der Mindestzahl" if c["share"] is None else f"{c['share']:.1%}"
        )
        print(f"  {c['type']}: {c['count']} ({share})")
    print("Reihenfolge stabil (Bootstrap):", result.order_stability)
    print("Hauptdefinition:", result.summary["contested"].get("main"))
    for k, v in report["alternativeDefinitions"].items():
        block = report["broadCenterBlocks"].get(k.removeprefix("broad_"))
        print(f"Alternative {k}: {v}" + (f" Zentrum {block}" if block else ""))
    print("Nach Abstimmungstyp:", report["byVoteType"])
    print("Nach Schwelle für eine Fraktionsposition:", report["sideShareSensitivity"])
    print("Geschlossenheit (ohne Abweichung/mit Abweichungen/gespalten/nicht anwesend):")
    for u in report["unity"]:
        print(f"  {u['group']:4} {u['unanimous']}/{u['deviations']}/{u['split']}/{u['notPresent']}")
    print("Beispielabstimmung:", report["exampleVote"])
    combos = {"+".join(c["groups"]): c for c in report["groupCombinations"]}
    for key in ("S+G+GL+M-E", "M-E+RL+V", "S+G+M-E", "M-E+V"):
        if key in combos:
            print(f"  {key}: {combos[key]['seats']} Sitze, gemeinsam {combos[key]['together']}")
    print("Jedes Geschäft gleich:", report["perBusinessEqual"])
    print(
        "Sensitivität Filter:",
        {k: (v.get("main") or {}).get("share") for k, v in report["sensitivity"].items()},
    )
    print("Häufigste Konstellationen:")
    for c in report["coalitions"][:8]:
        print(
            f"  {c['count']:3}  {'+'.join(c['majority'])}  gegen  {'+'.join(c['minority'])}"
            f"  [{c['type']}]"
        )
    b = report["businesses"]
    print(
        f"Geschäfte: {len(b)}, Sachbereich {sum(1 for x in b.values() if x['officialTopics'])}, "
        f"Departement {sum(1 for x in b.values() if 'authority' in x)}, "
        f"Kommission {sum(1 for x in b.values() if 'committees' in x)}, "
        f"Botschaft {sum(1 for x in b.values() if 'message' in x['urls'])}, "
        f"Urheber {dict(Counter((x.get('author') or {}).get('kind') for x in b.values()))}"
    )
    types = Counter(v["voteType"] for v in report["votes"])
    print(
        "Abstimmungstypen:",
        dict(types),
        "ohne Gegenstand:",
        sum(not v["subject"] for v in report["votes"]),
    )
    print(f"Export: {path}")
    return path


def _slot(value: str) -> str:
    """Uhrzeit «HH:MM» prüfen (kommt von aussen über workflow_dispatch)."""
    import re

    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise argparse.ArgumentTypeError(f"Uhrzeit HH:MM erwartet, nicht {value!r}")
    return value


def _due(args) -> None:
    """Gibt [{council, session, legislature}] der fälligen Abrufe aus (letzte Zeile, JSON).

    Davor steht `planned=<UTC>` (leer bei Start von Hand): der Termin des Laufs, damit der
    Workflow einen zweiten Lauf für denselben Termin überspringen kann (BM2).

    Ist an einem festen Termin nichts fällig, stehen davor auch `last_due=<UTC>` (letzter
    Termin mit Abruf: Wochenlauf oder Schlusslauf) und `catchup=<JSON>` (seine Abrufe): Lief
    seither kein Datenlauf, weil die Schnittstelle abgeschaltet war, holt der Workflow sie nach.
    """
    from datetime import UTC, datetime

    from .schedule import after_check, build_jobs, last_due, load_schedule, plan, planned_time

    sched = load_schedule()
    now = datetime.now(UTC)
    min_id = min(c.first_complete_session for c in councils().values())
    known = list(parl_ws.sessions_from(min_id))
    weekly, weekly_day = sched["weekly"]["time"], sched["weekly"]["weekday"]
    if args.after_check:
        sessions, reason = after_check(known, now, str(sched["checks"]["from"]))
    else:
        sessions, reason = plan(
            known, now, args.cron, sched["session_times"], weekly, weekly_day, args.slot
        )
    # Sessionen verwenden die Achse ihrer Legislatur (Entscheid 6.12.2026): darum
    # rechnet der Zeitplan die ganze Legislatur (build), nicht die Session allein (run).
    # Ein Lauf pro Rat und Legislatur; die fälligen Sessionen werden neu geladen.
    first = {code.lower(): c.first_complete_session for code, c in councils().items()}
    jobs = build_jobs(sessions, first)
    print(f"{reason}: {[s['name'] for s in sessions] or 'nichts'}", file=sys.stderr)
    # Nach «Prüfen» kein Termin: Der Lauf darf nicht als doppelt übersprungen werden (BM2).
    planned = None if args.after_check else planned_time(args.cron, args.slot, now)
    print(f"planned={planned.strftime('%Y-%m-%dT%H:%M:%SZ') if planned else ''}")
    if args.slot and not args.after_check and not jobs:
        # wie von Hand: ausserhalb der Session die zuletzt beendete; während einer Session ist an
        # einer Uhrzeit aus session_times immer etwas fällig
        missed, _ = plan(known, now, None, sched["session_times"], weekly, weekly_day)
        since = last_due(known, now, sched["session_times"], weekly, weekly_day)
        print(f"last_due={since:%Y-%m-%dT%H:%M:%SZ}")
        print(f"catchup={json.dumps(build_jobs(missed, first), ensure_ascii=False)}")
    print(json.dumps(jobs, ensure_ascii=False))


def _check(args) -> None:
    """Vorabfrage an Sessionstagen: gibt es Abstimmungen, die der letzte Release nicht hat?

    Stdout: Begründungszeilen, als letzte Zeile `new=true|false`. Fehler der Schnittstelle oder
    eine ungültige Vergleichsdatei: Meldung auf stderr, Exit 1. Speichert keine Rohdaten.
    """
    from datetime import UTC, datetime

    import httpx

    from .schedule import load_schedule
    from .votecheck import run_check

    try:
        with parl_ws.client(timeout=args.timeout) as c:
            lines, new = run_check(
                c, councils(), args.previous_dir, datetime.now(UTC), load_schedule()
            )
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError) as e:
        print(f"check: {type(e).__name__}: {e}", file=sys.stderr)
        raise SystemExit(1) from None
    for line in lines:
        print(line)
    print(f"new={'true' if new else 'false'}")


def _overlaps(a: Path, b: Path) -> bool:
    a, b = a.resolve(), b.resolve()
    return a == b or a in b.parents or b in a.parents


def _recheck(args) -> int:
    """Nachkontrolle (M10): abgeschlossene Sessionen neu abrufen und vergleichen.

    Schreibt den Bericht (--report), optional eine Zusammenfassung in Markdown (--summary,
    angehängt), und gibt den Exit-Code zurück: 0 ohne Unterschied, 1 mit, 2 bei Fehler.
    Neue Rohdaten nur unter --out/parl_ws; nie in data/raw oder in den Vergleichsstand.
    """
    import httpx

    from . import recheck
    from .schedule import load_schedule

    c = council(args.council)
    sched = load_schedule()
    try:
        cfg = recheck.settings(sched)
    except ValueError as e:
        raise SystemExit(f"recheck: {e}") from None
    target = args.out / parl_ws.SOURCE
    for other, label in ((RAW, "data/raw"), (args.baseline, "dem Vergleichsstand")):
        if _overlaps(target, other):
            raise SystemExit(f"recheck: --out {args.out} überschneidet sich mit {label}")
    if not (args.baseline / c.slug).is_dir():
        print(f"recheck: Vergleichsstand {args.baseline}/{c.slug} fehlt", file=sys.stderr)
    entries: list[dict] = []
    error = None
    fetch_errors = (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, OSError)
    try:
        with parl_ws.client() as client_:
            sessions_all = parl_ws.sessions_from(c.first_complete_session, client_)
            try:
                chosen = recheck.select_sessions(
                    sessions_all, c, args.legislature, recheck.today(), cfg, args.sessions
                )
            except ValueError as e:
                raise SystemExit(f"recheck: {e}") from None
            print(
                f"Nachkontrolle {c.code} Legislatur {args.legislature}: {len(chosen)} Sessionen "
                f"({', '.join(str(s['id']) for s in chosen) or 'keine'})"
            )
            for s in chosen:
                try:
                    try:
                        fresh = parl_ws.fetch_snapshot_into(client_, c, s, args.out)
                    except parl_ws.NoVotesError:
                        fresh = None
                    entry = recheck.check_session(c, s, fresh, args.baseline, cfg)
                except fetch_errors as e:
                    entry = {
                        "id": int(s["id"]),
                        "name": s["name"],
                        "end": str(s["end"])[:10],
                        "error": f"{type(e).__name__}: {e}",
                    }
                entries.append(entry)
                print(recheck.session_line(c, entry))
                for line in recheck.detail_lines(entry):
                    print(line)
    except fetch_errors as e:
        error = f"{type(e).__name__}: {e}"
        print(f"recheck: {error}", file=sys.stderr)
    report = recheck.finish(
        c, args.legislature, entries, cfg, str(sched["version"]), args.baseline, args.out, error
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(recheck.summary_markdown(c, report))
    print(f"Bericht: {args.report}")
    print(f"differences={'true' if report['differences'] else 'false'}")
    return recheck.exit_code(report)


def _write_vote_ids(council_code: str, snapshot: str, vote_ids: dict) -> None:
    """data/abstimmungen.json für den Release (Vergleich der Vorabfrage, monitor check)."""
    from .votecheck import FILE, write

    write(DATA / FILE, council_code, snapshot, vote_ids)
    print(f"{FILE}: {len(vote_ids)} Sessionen, {sum(len(v) for v in vote_ids.values())} Kennungen")


def _combine(folder: Path) -> None:
    """Abgeleitete Dateien beider Räte (docs/methode.md, «Beide Räte zusammen»)."""
    from .export.combine import CombineError, write_combined

    if not folder.is_dir():
        raise SystemExit(f"combine: Ordner {folder} fehlt")
    try:
        files = write_combined(folder)
    except CombineError as e:
        raise SystemExit(f"combine: {e}") from None
    sessions = sum(1 for k in files if k.startswith("session-"))
    legislatures = sum(1 for k in files if k.startswith("legislature-"))
    searches = sum(1 for k in files if k.startswith("search-"))
    stories = sum(1 for k in files if k.startswith("stories-"))
    stands = sum(1 for k in files if k.startswith("stand-"))
    shards = [v for k, v in files.items() if k.startswith("businesses/")]
    businesses = sum(len(v["businesses"]) for v in shards)
    print(
        f"combine: {sessions} Sessionen, {legislatures} Legislaturen, {businesses} Geschäfte, "
        f"{len(shards)} Schalen, {searches} Suchindexe, {stories} Stories, {stands} Stände, "
        f"{folder}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="monitor", description="Kompromiss-Monitor Pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch-spec", help="OpenAPI-Spezifikation von ws.parl.ch laden")
    fetch = sub.add_parser("fetch", help="Session laden, prüfen und ins Datenmodell überführen")
    run = sub.add_parser("run", help="Laden, prüfen, auswerten und exportieren")
    an = sub.add_parser("analyze", help="Vorhandene Rohdaten einer Session auswerten")
    an.add_argument("--session-id", required=True, type=int)
    for p in (fetch, run):
        p.add_argument("--session", required=True, help="Name, z. B. «Wintersession 2026»")
    for p in (fetch, run, an):
        p.add_argument("--council", default="nr", choices=[c.lower() for c in councils()])
    build = sub.add_parser(
        "build", help="Alle Sessionen einer Legislatur laden, Legislatur und Sachbereiche"
    )
    build.add_argument("--council", default="nr", choices=[c.lower() for c in councils()])
    build.add_argument("--legislature", required=True, type=int)
    build.add_argument(
        "--refresh",
        type=int,
        nargs="*",
        default=[],
        help="Session-IDs neu laden, auch wenn ein Snapshot nach Sessionsende vorliegt",
    )
    run.add_argument(
        "--allow-empty",
        action="store_true",
        help=f"Ohne Abstimmungen oder ohne Achse mit Exit 0 enden statt mit {EXIT_NOTHING}",
    )
    for p in (run, an, build):
        p.add_argument(
            "--withhold-texts",
            type=Path,
            help=(
                "JSON-Liste der Textbefunde von checks ({business, kind, lang, code}): diese "
                "Textarten (kind vorlagen: Kurzbeschriebe zu Vorlagen) weglassen und vermerken "
                "(docs/texte.md, «Zurückgehalten von checks»)"
            ),
        )
    build.add_argument(
        "--snapshots-from",
        type=Path,
        help=(
            "data/last_run.json eines früheren Laufs: genau dessen Snapshots, Sessionsliste "
            "und Stichtag nehmen, nichts laden, kein API-Schlüssel (Export wiederholen, z. B. "
            "mit --withhold-texts)"
        ),
    )
    due = sub.add_parser("due", help="Zeitplan: heute fällige Sessionen als JSON (stdout)")
    when = due.add_mutually_exclusive_group()
    when.add_argument("--cron", help="Cron-Ausdruck des geplanten Laufs (github.event.schedule)")
    when.add_argument(
        "--slot",
        type=_slot,
        help="Zürcher Uhrzeit HH:MM eines Starts von aussen (Auslöser auf dem Hosting)",
    )
    when.add_argument(
        "--after-check",
        action="store_true",
        help="Start durch den Workflow «Prüfen»: fällige Sessionen, wenn heute eine läuft",
    )
    check_ = sub.add_parser(
        "check", help="Vorabfrage: neue Abstimmungen gegenüber dem letzten Release? (new=…)"
    )
    check_.add_argument(
        "--previous-dir",
        type=Path,
        required=True,
        help="Ordner mit abstimmungen-<rat>.json der letzten Releases",
    )
    check_.add_argument(
        "--timeout",
        type=float,
        default=20,
        help="Sekunden pro Anfrage (Standard 20; der Workflow «Prüfen» hat nur wenige Minuten)",
    )
    recheck_ = sub.add_parser(
        "recheck",
        help=(
            "Nachkontrolle: abgeschlossene Sessionen neu abrufen und mit dem Vergleichsstand "
            "vergleichen (Exit 0 gleich, 1 Unterschied, 2 Fehler); veröffentlicht nichts"
        ),
    )
    recheck_.add_argument("--council", required=True, choices=[c.lower() for c in councils()])
    recheck_.add_argument("--legislature", required=True, type=int)
    recheck_.add_argument(
        "--sessions",
        type=int,
        nargs="*",
        default=None,
        help="Nur diese Session-IDs (statt des Fensters aus config/schedule.yaml, recheck)",
    )
    recheck_.add_argument(
        "--baseline",
        type=Path,
        default=RAW / parl_ws.SOURCE,
        help=(
            "Vergleichsstand <rat>/session_<id>/<Zeitstempel>: entpacktes rohdaten.tar.gz des "
            "letzten Release oder der Cache (Standard data/raw/parl_ws); wird nur gelesen"
        ),
    )
    recheck_.add_argument(
        "--out",
        type=Path,
        default=DATA / "recheck",
        help="Ordner für die neuen Rohdaten (unter <out>/parl_ws), nie data/raw",
    )
    recheck_.add_argument("--report", type=Path, required=True, help="Bericht als JSON")
    recheck_.add_argument(
        "--summary", type=Path, help="Zusammenfassung in Markdown anhängen (GITHUB_STEP_SUMMARY)"
    )
    changed_ = sub.add_parser("changed", help="Bilanz gegen den letzten Release vergleichen")
    changed_.add_argument("--previous", type=Path, help="bilanz.json des letzten Release")
    changed_.add_argument(
        "--current", type=Path, required=True, help="Bericht, mit --reports-from Ordner"
    )
    changed_.add_argument("--previous-dir", type=Path, help="Berichte des letzten Release (build)")
    changed_.add_argument(
        "--reports-from",
        type=Path,
        help="data/last_run.json eines build: alle Berichte vergleichen",
    )
    changed_.add_argument(
        "--votes-previous", type=Path, help="abstimmungen.json des letzten Release (Vorabfrage)"
    )
    changed_.add_argument(
        "--votes-current", type=Path, help="abstimmungen.json dieses Laufs (Vorabfrage)"
    )
    combine_ = sub.add_parser(
        "combine",
        help=(
            "Beide Räte zusammenfassen: session-<id>.json, legislature-<n>.json, businesses/, "
            "search-<lang>.json, stories-<id>.json, stand-<id>.json"
        ),
    )
    combine_.add_argument(
        "--export", type=Path, default=WEB_DATA, help="Ordner mit den Sessionsberichten"
    )
    sub.add_parser("rules", help="Aktive Regeln anzeigen")
    texts_cli.register(sub)
    args = parser.parse_args()

    if args.command == "fetch-spec":
        parl_ws.fetch_spec()
    elif args.command == "fetch":
        with _nothing_exits():
            _fetch(council(args.council), args.session)
    elif args.command == "run":
        withhold = _withhold(args.withhold_texts)
        with _nothing_exits(args.allow_empty):
            folder, tables = _fetch(council(args.council), args.session)
            _analyze(tables, folder, withhold)
        c = council(args.council)
        sid = int(folder.parent.name.removeprefix("session_"))
        _write_vote_ids(c.slug, folder.name, {sid: parl_ws.snapshot_vote_ids(c, folder)})
    elif args.command == "due":
        _due(args)
    elif args.command == "check":
        _check(args)
    elif args.command == "recheck":
        raise SystemExit(_recheck(args))
    elif args.command == "changed":
        from .schedule import changed, changed_reports, changed_vote_ids, read_report

        if args.reports_from:
            names = json.loads(args.reports_from.read_text(encoding="utf-8"))["reports"]
            is_changed, reason = changed_reports(args.previous_dir, args.current, names)
        else:
            is_changed, reason = changed(read_report(args.previous), read_report(args.current))
        if not is_changed and args.votes_current:
            is_changed, why = changed_vote_ids(args.votes_previous, args.votes_current)
            reason = why if is_changed else reason
        print(f"Gegenüber dem letzten Release: {reason}")
        print(f"changed={'true' if is_changed else 'false'}")
    elif args.command == "analyze":
        c = council(args.council)
        withhold = _withhold(args.withhold_texts)
        folder = parl_ws.latest_snapshot(c, args.session_id)
        with _nothing_exits():
            _analyze(transform_parl_ws.load_session(folder, c), folder, withhold)
    elif args.command == "build":
        from .build import BuildError, build_legislature, reused_run

        c = council(args.council)
        withhold = _withhold(args.withhold_texts)
        reuse = None
        if args.snapshots_from:
            if args.refresh:
                raise SystemExit("--snapshots-from und --refresh schliessen sich aus")
            try:
                reuse = reused_run(args.snapshots_from, c)
            except RuntimeError as e:
                raise SystemExit(str(e)) from None
        # Export des letzten veröffentlichten Stands (im Workflow aus dem letzten Release der
        # Legislatur, Supervision L4), um geänderte Einordnungen auszuweisen.
        previous = DATA / "previous" / c.slug
        try:
            with _nothing_exits():
                meta = build_legislature(
                    c,
                    args.legislature,
                    load_rules(),
                    WEB_DATA,
                    previous if previous.is_dir() else None,
                    refresh=frozenset(args.refresh),
                    withhold=withhold,
                    reuse=reuse,
                )
        except BuildError as e:
            raise SystemExit(f"build: {e}") from None
        release = previous / "RELEASE"
        meta["comparedWith"] = (
            release.read_text(encoding="utf-8").strip() if release.exists() else None
        )
        if meta["comparedWith"]:
            print(f"Vergleichsbasis: Release {meta['comparedWith']}")
        # Änderungsliste für den Release (Supervision AK1): Job-Logs laufen ab, der Release
        # bleibt. Regelstand beider Seiten, damit neue Regeln von neuen Sessionen trennbar sind.
        (DATA / "aenderungen.json").write_text(
            json.dumps(_changes_record(meta, previous), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        vote_ids = meta.pop("vote_ids")
        if reuse is None:
            _write_vote_ids(c.slug, meta["snapshot"], vote_ids)
        else:
            # Nichts neu geladen: abstimmungen.json des früheren Laufs gilt weiter
            print("abstimmungen.json: unverändert aus dem früheren Lauf (--snapshots-from)")
        (DATA / "last_run.json").write_text(json.dumps(meta), encoding="utf-8")
        print(f"Export: {len(meta['reports'])} Dateien, Status {meta['status']}")
        if meta["changes"] is None:
            print(
                "Anders eingeordnet als im letzten veröffentlichten Stand: kein Vergleich möglich"
            )
        else:
            print(
                "Anders eingeordnet als im letzten veröffentlichten Stand: "
                f"{len(meta['changes'])} Ausschnitte"
            )
    elif args.command == "combine":
        _combine(args.export)
    elif args.command == "rules":
        print(load_rules().raw)
    elif args.command == "texts":
        texts_cli.run(args)


if __name__ == "__main__":
    main()
