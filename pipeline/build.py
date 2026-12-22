"""Alle Ausschnitte einer Legislatur: Sessionen, Legislatur und Sachbereiche.

Achse, Zentrum und Sitze werden einmal für die Legislatur bestimmt und für jede Session
und jeden Sachbereich übernommen (axisBasis). So ist dieselbe Abstimmung in jedem
Ausschnitt gleich eingeordnet, und die Zahlen der Ausschnitte passen zusammen.

Geschlossene Sessionen werden nur einmal geladen: Liegt ein Snapshot vor, der nach dem
letzten Sessionstag abgerufen wurde, wird er wiederverwendet. Ihre noch offenen Geschäfte lädt der
erste Lauf des Tages neu, der Sessionen neu lädt (open_businesses, Export <rat>-leg<n>-open.json).

Export wiederholen (--snapshots-from, zusammen mit --withhold-texts im Zeitplan): genau die
Eingaben eines früheren Laufs (data/last_run.json: Snapshots, Sessionsliste, Stichtag), nichts
laden, kein Netz, kein API-Schlüssel. So rechnet der zweite Export dieselben Zahlen wie der
geprüfte erste (docs/texte.md, «Zurückgehalten von checks»).
"""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl

from . import open_businesses
from .config import Rules
from .councils import Council
from .export.patterns import (
    add_patterns,
    pattern_types,
    per_session,
    ranking_change,
    top_patterns,
)
from .export.patterns import values as pattern_values
from .export.session import (
    build_report,
    is_head,
    session_scope,
    session_slug,
    write_council_index,
    write_head,
    write_report,
)
from .export.texts import BusinessTexts
from .metrics.coalitions import SessionAnalysis, analyze
from .paths import CLEAN, DB, RAW
from .schedule import load_schedule
from .sources import parl_ws
from .transform import parl_ws as transform

ZURICH = ZoneInfo("Europe/Zurich")
LEGISLATURE_TITLE = {"de": "{n}. Legislatur", "fr": "{n}e législature", "it": "{n}a legislatura"}


def today() -> date:
    return datetime.now(ZURICH).date()


def legislature_slug(council: Council, legislature: int) -> str:
    return f"{council.slug}-leg{legislature}"


def topic_slug(council: Council, legislature: int, topic: str) -> str:
    return f"{legislature_slug(council, legislature)}-t{topic}"


def _fetched_after_end(snapshot: Path, session: dict) -> bool:
    env = json.loads((snapshot / "session.json").read_text(encoding="utf-8"))
    fetched = datetime.fromisoformat(env["downloaded_at"]).astimezone(ZURICH).date()
    return fetched > date.fromisoformat(str(session["end"])[:10])


def snapshot_for(council: Council, session: dict, refresh: bool = False) -> Path | None:
    """Vorhandenen, abgeschlossenen Snapshot nehmen, sonst neu laden.

    refresh: immer neu laden, z. B. im Wochenlauf für die zuletzt beendete Session, damit
    Geschäftsstände und späte Korrekturen nachkommen (Supervision AN1).
    None, wenn der Rat in dieser Session nicht abgestimmt hat.
    """
    try:
        latest = parl_ws.latest_snapshot(council, session["id"])
    except RuntimeError:
        latest = None
    if latest is not None and not refresh and _fetched_after_end(latest, session):
        print(f"{council.code} {session['name']}: Snapshot {latest.name} wiederverwendet")
        return latest
    try:
        return parl_ws.fetch_session_record(council, session)
    except parl_ws.NoVotesError as err:
        print(f"{err}, übersprungen")
        return None


@dataclass(frozen=True)
class ReusedRun:
    """Eingaben eines früheren Laufs (--snapshots-from): alles, was build sonst von der
    Schnittstelle oder der Uhr nähme."""

    snapshots: dict[int, Path]  # Session-ID -> Snapshot-Ordner
    sessions: list[dict]  # Sessionsliste, wie list_sessions sie dem früheren Lauf lieferte
    as_of: date  # Stichtag des früheren Laufs (Zürcher Datum)
    open_snapshot: Path | None = None  # Snapshot offener Geschäfte, None = keiner


def reused_run(last_run: Path, council: Council) -> ReusedRun:
    """Eingaben eines früheren Laufs aus data/last_run.json.

    snapshots: Pfade unter data/raw/parl_ws wie «nr/session_5216/20261217T060000Z», dazu
    höchstens einer mit offenen Geschäften («nr/businesses_leg52/20261217T060000Z»).
    session_list: Sessionsliste des früheren Laufs, as_of: dessen Stichtag (JJJJ-MM-TT).
    Bricht ab, wenn die Datei fehlt, einen anderen Rat nennt, eine Session doppelt führt, ein
    Ordner fehlt oder Sessionsliste bzw. Stichtag fehlen (ältere Datei): Ein Export mit anderen
    Eingaben als der geprüfte wäre ein anderer, und nachladen darf der Export nicht.
    """
    try:
        meta = json.loads(last_run.read_text(encoding="utf-8"))
        entries = meta["snapshots"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(
            f"--snapshots-from {last_run}: nicht lesbar ({type(e).__name__})"
        ) from None
    if not isinstance(entries, list) or not entries:
        raise RuntimeError(f"--snapshots-from {last_run}: keine Snapshots")
    if "session_list" not in meta or "as_of" not in meta:
        raise RuntimeError(
            f"--snapshots-from {last_run}: ohne Sessionsliste und Stichtag (session_list, "
            "as_of), aus einem älteren Lauf. Nichts wird nachgeladen: build ohne "
            "--snapshots-from neu starten"
        )
    sessions = meta["session_list"]
    if not (
        isinstance(sessions, list)
        and sessions
        and all(
            isinstance(x, dict) and {"id", "legislature", "start", "end"} <= set(x)
            for x in sessions
        )
    ):
        raise RuntimeError(f"--snapshots-from {last_run}: Sessionsliste ungültig")
    try:
        as_of = date.fromisoformat(str(meta["as_of"]))
    except ValueError:
        raise RuntimeError(f"--snapshots-from {last_run}: Stichtag ungültig") from None
    out: dict[int, Path] = {}
    open_snapshot: Path | None = None
    for entry in entries:
        parts = Path(str(entry)).parts
        if len(parts) == 3 and parts[0] == council.slug:
            if m := open_businesses.FOLDER.match(parts[1]):
                folder = parl_ws.raw_folder(council, 0).parent / m[0] / parts[2]
                if open_snapshot is not None or not (folder / "businesses").is_dir():
                    raise RuntimeError(f"--snapshots-from: {entry} doppelt oder nicht vorhanden")
                open_snapshot = folder
                continue
        sid = parts[1].removeprefix("session_") if len(parts) == 3 else ""
        if parts[0] != council.slug or not sid.isdigit():
            raise RuntimeError(f"--snapshots-from: {entry} gehört nicht zu {council.code}")
        folder = parl_ws.raw_folder(council, int(sid)) / parts[2]
        if int(sid) in out or not (folder / "session.json").is_file():
            raise RuntimeError(f"--snapshots-from: {entry} doppelt oder nicht vorhanden")
        out[int(sid)] = folder
    if not out:
        raise RuntimeError(f"--snapshots-from {last_run}: keine Session")
    return ReusedRun(out, sessions, as_of, open_snapshot)


def combine(parts: list[dict[str, pl.DataFrame]]) -> dict[str, pl.DataFrame]:
    """Tabellen mehrerer Sessionen zusammenlegen. Stammdaten ohne Doppel."""
    out: dict[str, pl.DataFrame] = {}
    for key in parts[0]:
        frames = [p[key] for p in parts if key in p and not p[key].is_empty()]
        if not frames:
            out[key] = parts[0][key]
            continue
        df = pl.concat(frames, how="diagonal_relaxed")
        if key not in ("votes", "ballots", "vote_texts"):
            df = df.unique(maintain_order=True)
        out[key] = df
    if out["votes"]["vote_id"].is_duplicated().any():
        raise ValueError("Abstimmung in mehreren Sessionen")
    return out


def _localized_titles(df: pl.DataFrame) -> dict[str, str]:
    return dict(df.select("lang", "title").iter_rows())


def classification_changes(old: dict | None, new: dict) -> dict | None:
    """Was sich gegenüber dem letzten Export desselben Ausschnitts geändert hat.

    Solange eine Legislatur läuft, kann jede neue Session Achse oder Zentrum verschieben
    und Abstimmungen früherer Sessionen anders einordnen (Supervision L1). Das geschieht
    nie still: build listet die Änderungen im Log und in data/last_run.json.
    """
    if old is None:
        return None
    out: dict = {}
    order_old = [g["code"] for g in old.get("groups", [])]
    order_new = [g["code"] for g in new["groups"]]
    if order_old != order_new:
        out["order"] = {"before": order_old, "after": order_new}
    center_old = (old.get("axis") or {}).get("centerGroup")
    if center_old != new["axis"]["centerGroup"]:
        out["center"] = {"before": center_old, "after": new["axis"]["centerGroup"]}
    before = {v["id"]: v["coalitionType"] for v in old.get("votes", [])}
    votes = [
        {"id": v["id"], "before": before[v["id"]], "after": v["coalitionType"]}
        for v in new["votes"]
        if v["id"] in before and before[v["id"]] != v["coalitionType"]
    ]
    if votes:
        out["votes"] = votes
    if patterns := ranking_change(old, new):
        out["patterns"] = patterns
    return out or None


def _previous(previous_dir: Path | None, report_id: str) -> dict | None:
    path = previous_dir / f"{report_id}.json" if previous_dir else None
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _previous_legislature_pool(
    council: Council, legislature: int, out_dir: Path, patterns: list[frozenset[str]]
) -> list[dict]:
    """Sessionsberichte der Vorlegislatur im Ausgabeordner, für den Massstab zu Beginn einer
    Legislatur (weniger als scale.min_sessions abgeschlossene Sessionen). Fehlen sie, gibt es
    dann kein Band."""
    pool = []
    for path in sorted(out_dir.glob(f"{council.slug}-*.json")):
        if is_head(path.name):
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if report.get("kind") == "session" and report.get("legislature") == legislature - 1:
            pool.append(pattern_values(report, patterns))
    return pool


def build_legislature(
    council: Council,
    legislature: int,
    rules: Rules,
    out_dir: Path,
    previous_dir: Path | None = None,
    refresh: frozenset[int] = frozenset(),
    withhold: dict[int, dict[str, list[str]]] | None = None,
    reuse: ReusedRun | None = None,
) -> dict[str, object]:
    """previous_dir: Export des letzten veröffentlichten Stands (Release), um geänderte
    Einordnungen auszuweisen. refresh: Session-IDs, die neu geladen werden (Zeitplan).
    withhold: Textbefunde von checks (export.texts.load_withhold), diese Textarten fehlen.
    reuse: Eingaben eines früheren Laufs (reused_run); dann gelten dessen Sessionsliste und
    Stichtag, nichts wird geladen (kein Aufruf der Schnittstelle), refresh gilt nicht, und jede
    Session aus reuse muss zur Legislatur gehören."""
    if reuse is None:
        sessions_all = parl_ws.list_sessions(legislature)
        as_of = today()
    else:
        sessions_all, as_of = reuse.sessions, reuse.as_of
    closed = any(s["legislature"] > legislature for s in sessions_all) and all(
        date.fromisoformat(str(s["end"])[:10]) < as_of
        for s in sessions_all
        if s["legislature"] == legislature
    )
    sessions = [
        s
        for s in sessions_all
        if s["legislature"] == legislature
        and s["id"] >= council.first_complete_session
        and date.fromisoformat(str(s["start"])[:10]) <= as_of
    ]
    if not sessions:
        raise RuntimeError(f"{council.code}: keine Sessionen mit Daten in Legislatur {legislature}")

    parts: list[tuple[dict, Path, dict[str, pl.DataFrame]]] = []
    # abstimmungen.json (Vorabfrage, votecheck): Kennungen jeder in diesem Lauf neu geladenen
    # Session aus den Rohdaten. Neu geladen = Snapshot nicht älter als der Beginn des Laufs
    # (Snapshot-Namen sind UTC-Zeitstempel); ohne Abstimmungen eine leere Liste.
    started = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    vote_ids: dict[int, list[int]] = {}
    if reuse is not None and (extra := set(reuse.snapshots) - {int(s["id"]) for s in sessions}):
        raise RuntimeError(f"--snapshots-from: Sessionen {sorted(extra)} nicht in der Legislatur")
    for s in sessions:
        if reuse is not None:
            # Wie im früheren Lauf: ohne Snapshot dort (keine Abstimmungen) auch hier keiner
            folder = reuse.snapshots.get(int(s["id"]))
            if folder is not None:
                print(f"{council.code} {s['name']}: Snapshot {folder.name} aus dem früheren Lauf")
        else:
            folder = snapshot_for(council, s, refresh=s["id"] in refresh)
        if folder is None:
            vote_ids[int(s["id"])] = []
            continue
        if folder.name >= started:
            vote_ids[int(s["id"])] = parl_ws.snapshot_vote_ids(council, folder)
        tables = transform.load_session(folder, council)
        transform.write_clean(tables, CLEAN / council.slug / folder.parent.name, DB)
        parts.append((s, folder, tables))
        print(f"{council.code} {s['name']}: {tables['votes'].height} Abstimmungen geprüft")
        _log_present(tables)

    if not parts:
        raise RuntimeError(f"{council.code}: keine Abstimmungen in Legislatur {legislature}")
    leg_id = legislature_slug(council, legislature)
    combined = combine([t for _, _, t in parts])
    # Sitze aus der letzten Session: Über die ganze Legislatur gezählt, kämen Nachfolger
    # zu den Ausgeschiedenen hinzu.
    leg = analyze(
        combined["votes"], combined["ballots"], rules, seat_ballots=parts[-1][2]["ballots"]
    )

    # Die Achse der laufenden Legislatur beruht auf diesen Sessionen (Supervision L1).
    axis_sessions = [session_slug(council.code, s["id"]) for s, _, _ in parts]
    written: list[Path] = []
    heads: list[Path] = []  # Kopfdateien (ohne votes/businesses), nicht im Vergleich
    statuses = []
    changes: dict[str, dict] = {}
    if previous_dir is None:
        # Ohne Vergleichsbasis nicht schweigen (Supervision L4).
        print("Kein Vergleich möglich: kein veröffentlichter Stand dieser Legislatur (Release)")

    def track(report: dict) -> None:
        if diff := classification_changes(_previous(previous_dir, report["id"]), report):
            changes[report["id"]] = diff
            n = len(diff.get("votes", []))
            extra = {k: v for k, v in diff.items() if k != "votes"}
            print(f"ÄNDERUNG {report['id']}: {n} Abstimmungen anders eingeordnet {extra}")

    texts = BusinessTexts.load([f for _, f, _ in parts], withhold=withhold)
    session_reports: list[dict] = []
    for _, folder, tables in parts:
        a = analyze(tables["votes"], tables["ballots"], rules, base=leg)
        scope = session_scope(tables, _localized_titles(tables["session_titles"]), folder.name)
        scope["axisBasis"] = leg_id
        scope["axisSessions"] = axis_sessions
        statuses.append(scope["status"])
        report = texts.attach(build_report(tables, a, rules, scope=scope))
        session_reports.append(report)
        cross = next(c for c in report["coalitionTypes"] if c["type"] == "cross_camp")
        print(
            f"{scope['id']}: gezählt {report['totals']['counted']}, lagerübergreifend "
            f"{cross['count']} ({cross['share']}), Zentrum {report['axis']['centerGroup']}"
        )

    open_folder, open_states = _open_businesses(
        council, legislature, rules, session_reports, [f for _, f, _ in parts], started,
        fetch=bool(refresh), reuse=reuse,
    )  # fmt: skip
    snapshots = {session_slug(council.code, s["id"]): f.name for s, f, _ in parts}
    base_scope = {
        "council": council.code,
        "legislature": legislature,
        "start": str(parts[0][0]["start"])[:10],
        "end": str(parts[-1][0]["end"])[:10],
        "status": "final" if closed and all(x == "final" for x in statuses) else "provisional",
        # Kennung des Release: neuster Abruf, auch wenn nur offene Geschäfte neu geladen wurden
        "snapshot": max([*snapshots.values(), *([open_folder.name] if open_folder else [])]),
        "snapshots": snapshots,
        "sessions": list(snapshots),
        "axisBasis": leg_id,
        "axisSessions": axis_sessions,
    }
    leg_title = {lang: t.format(n=legislature) for lang, t in LEGISLATURE_TITLE.items()}
    leg_scope = {**base_scope, "id": leg_id, "kind": "legislature", "title": leg_title}
    leg_report = texts.attach(build_report(combined, leg, rules, scope=leg_scope), compact=True)
    texts.log(leg_report)

    # Muster der Legislatur, Massstab aus den abgeschlossenen Sessionen (Vision, PR 1).
    patterns = top_patterns(leg_report, rules.get("patterns", "count"))
    types = pattern_types(leg_report)
    pool = [pattern_values(r, patterns) for r in session_reports]
    previous_pool = _previous_legislature_pool(council, legislature, out_dir, patterns)
    for report in session_reports:
        add_patterns(report, patterns, leg_id, rules, pool, previous_pool, types)
        track(report)
        written.append(write_report(report, out_dir))
        heads.append(write_head(report, out_dir))
    add_patterns(leg_report, patterns, leg_id, rules, pool, types=types, span=True)
    leg_report["perSession"] = per_session(pool)
    track(leg_report)
    written.append(write_report(leg_report, out_dir))
    heads.append(write_head(leg_report, out_dir))

    topics = combined["business_topics"]
    for key in sorted(set(topics["topic_key"])):
        business_ids = topics.filter(pl.col("topic_key") == key)["business_id"].to_list()
        votes = combined["votes"].filter(pl.col("business_id").is_in(business_ids))
        if votes.is_empty():
            continue
        ids = votes["vote_id"].to_list()
        subset = {
            **combined,
            "votes": votes,
            "ballots": combined["ballots"].filter(pl.col("vote_id").is_in(ids)),
            "vote_texts": combined["vote_texts"].filter(pl.col("vote_id").is_in(ids)),
        }
        a = analyze(votes, subset["ballots"], rules, base=leg)
        # Ohne amtlichen Namen in einer Sprache: Schlüssel statt leerem Titel
        title = leg_report["topics"].get(key) or {lang: key for lang in LEGISLATURE_TITLE}
        scope = {
            **base_scope,
            "id": topic_slug(council, legislature, key),
            "kind": "topic",
            "title": title,
            "topicId": key,
        }
        topic_report = texts.attach(build_report(subset, a, rules, scope=scope), compact=True)
        add_patterns(topic_report, patterns, leg_id, rules, types=types)
        written.append(write_report(topic_report, out_dir))

    written.append(
        open_businesses.write_export(council, legislature, open_folder, open_states, out_dir)
    )
    write_council_index(out_dir, council.code, rules)
    _log_summary(leg, leg_report)
    return {
        "report_id": leg_id,
        "snapshot": base_scope["snapshot"],
        "status": base_scope["status"],
        "snapshots": [
            str(f.relative_to(RAW / parl_ws.SOURCE))
            for f in [*(f for _, f, _ in parts), *([open_folder] if open_folder else [])]
        ],
        "reports": [p.name for p in written],
        "heads": [p.name for p in heads],
        "changes": changes if previous_dir is not None else None,
        "vote_ids": vote_ids,
        # Eingaben für einen wiederholten Export (--snapshots-from): Sessionsliste und
        # Stichtag dieses Laufs, damit der zweite Export weder Netz noch Schlüssel braucht.
        "session_list": sessions_all,
        "as_of": as_of.isoformat(),
    }


def _open_businesses(
    council: Council,
    legislature: int,
    rules: Rules,
    reports: list[dict],
    folders: list[Path],
    started: str,
    fetch: bool,
    reuse: ReusedRun | None,
) -> tuple[Path | None, dict[int, dict]]:
    """Neuere Fassungen offener Geschäfte: beim wiederholten Export genau die des früheren
    Laufs, sonst der neuste Snapshot; laden nur, wenn dieser Lauf Sessionen neu lädt (refresh)."""
    if reuse is not None:
        folder = reuse.open_snapshot
        if folder is not None and folder.parent.name != open_businesses.folder_name(legislature):
            raise RuntimeError(f"--snapshots-from: {folder.parent.name} gehört nicht dazu")
        entries = open_businesses.newest_entries(reports)
        return folder, open_businesses.relevant(open_businesses.load(folder), entries)
    # Geschäfte, die dieser Lauf mit ihrer Session schon neu geladen hat
    fresh = {
        int(bid)
        for r, f in zip(reports, folders, strict=True)
        if f.name >= started
        for bid in r["businesses"]
    }
    settings = load_schedule()["open_businesses"] if fetch else None
    return open_businesses.update(
        council, legislature, reports, fresh, rules, settings, RAW, datetime.now(UTC)
    )


def _log_present(tables: dict[str, pl.DataFrame]) -> None:
    """Stimmen «anwesend, ohne Stimme» (Token X) ausweisen, damit sie nachprüfbar bleiben."""
    present = tables["ballots"].filter(pl.col("token") == "X")
    if present.is_empty():
        return
    per_vote = present.group_by("vote_id").len().sort("vote_id")
    print(f"  Token X (anwesend, ohne Stimme): {present.height} in {per_vote.height} Abstimmungen")
    texts = tables["vote_texts"].filter(pl.col("lang") == "de")
    for vid, n in per_vote.head(10).iter_rows():
        subject = texts.filter(pl.col("vote_id") == vid)["subject"].to_list()
        print(f"    {vid}: {n} × X, {subject[0] if subject else ''}")


def _log_summary(leg: SessionAnalysis, report: dict) -> None:
    print("Achse der Legislatur (links nach rechts):")
    for g in leg.groups:
        print(f"  {g:4} {leg.coords[g]:+.3f}  Sitze {leg.seats[g]}")
    print(f"Erklärter Anteil erste Dimension: {leg.explained:.1%}")
    print(f"Zentrum: {leg.center}, Bootstrap: {leg.center_bootstrap}")
    print("Reihenfolge stabil (Bootstrap):", leg.order_stability)
    if leg.excluded_groups:
        print("Nicht ausgewertet (unter Mindestgrösse):", leg.excluded_groups)
    t = report["totals"]
    print(f"Legislatur: Abstimmungen {t['votes']}, gezählt {t['counted']}")
    for c in report["coalitionTypes"]:
        print(f"  {c['type']}: {c['count']} ({c['share']})")
    print("Nach Abstimmungstyp:", report["byVoteType"])
    print("Nach Schwelle für eine Fraktionsposition:", report["sideShareSensitivity"])
