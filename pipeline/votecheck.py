"""Kurze Prüfung an Sessionstagen (Entscheid 15./16.12.2026).

Der Workflow «Prüfen» fragt im Takt aus config/schedule.yaml (Block checks) nur die Kennungen
der Abstimmungen der laufenden Sessionen ab (`monitor check`) und vergleicht sie mit
`abstimmungen.json` des letzten Release. Nur bei neuen oder entfallenen Kennungen startet er
den vollen Lauf. Die Datei entsteht bei jedem Lauf aus den Rohdaten (nicht aus dem Export),
für jede im Lauf neu geladene Session.

Format von abstimmungen.json:
    {"council": "nr", "snapshot": "<neuster Snapshot>", "sessions": {"5216": [<ids>], ...}}
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .councils import Council

ZURICH = ZoneInfo("Europe/Zurich")
FILE = "abstimmungen.json"


def record(council: str, snapshot: str, sessions: dict[int | str, list[int]]) -> dict:
    """Inhalt von abstimmungen.json, deterministisch (Sessionen und Kennungen sortiert)."""
    return {
        "council": council,
        "snapshot": snapshot,
        "sessions": {
            str(sid): sorted({int(i) for i in ids})
            for sid, ids in sorted(sessions.items(), key=lambda kv: int(kv[0]))
        },
    }


def write(path: Path, council: str, snapshot: str, sessions: dict[int | str, list[int]]) -> Path:
    path.write_text(
        json.dumps(record(council, snapshot, sessions), ensure_ascii=False), encoding="utf-8"
    )
    return path


def read(path: Path, council: str) -> dict[str, list[int]] | None:
    """Kennungen pro Session aus der Datei des letzten Release, None ohne Datei.

    Eine Datei eines anderen Rats oder in anderer Form ist ein Fehler (ValueError), kein «neu»:
    Sonst startete jede Prüfung einen vollen Lauf.
    """
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("council") != council:
        raise ValueError(f"{path.name}: Rat {data.get('council')!r} statt {council!r}")
    sessions = data.get("sessions")
    if not isinstance(sessions, dict) or not all(
        isinstance(ids, list) and all(isinstance(i, int) for i in ids) for ids in sessions.values()
    ):
        raise ValueError(f"{path.name}: sessions ist keine Zuordnung Session -> Kennungen")
    return {str(k): list(v) for k, v in sessions.items()}


def _day(value) -> date:
    return date.fromisoformat(str(value)[:10])


def running_sessions(sessions: list[dict], now: datetime, day_start: str) -> list[dict]:
    """Sessionen, deren Sessionstag heute (Zürich) ist, vom ersten bis zum letzten Tag.

    Anders als due_sessions ohne den Tag nach dem Ende. Vor `day_start` (Beginn des Fensters
    der Prüfungen, «HH:MM») zählt auch der Vortag, wenn er ein Sessionstag war: So sind
    Nachtsitzungen nach Mitternacht dabei.
    """
    local = now.astimezone(ZURICH)
    days = {local.date()}
    if local.strftime("%H:%M") < day_start:
        days.add(local.date() - timedelta(days=1))
    return [s for s in sessions if any(_day(s["start"]) <= d <= _day(s["end"]) for d in days)]


def compare(
    council: str,
    names: dict[str, str],
    live: dict[str, list[int]],
    previous: dict[str, list[int]] | None,
) -> tuple[list[str], bool]:
    """Begründungszeilen und ob es neue Abstimmungen gibt.

    Neu ist jede Kennung der Schnittstelle, die in der Datei fehlt. Entfallene Kennungen
    zählen auch als neu (Korrektur der Parlamentsdienste), mit eigener Zeile. Fehlt die Datei
    oder die Session darin, sind alle Kennungen der Schnittstelle neu; ohne Abstimmungen gibt es
    dann nichts abzurufen (ein Rat ohne Abstimmungen in der Session ist kein Fehler).
    """
    lines: list[str] = []
    new = False
    if previous is None:
        lines.append(f"{council}: kein {FILE} im letzten Release")
    for sid in sorted(live, key=int):
        ids = set(live[sid])
        label = f"{council} {names.get(sid, sid)} ({sid})"
        known = None if previous is None else previous.get(sid)
        if known is None and previous is not None:
            lines.append(f"{label}: Session nicht im letzten Release")
        added = ids - set(known or [])
        gone = set(known or []) - ids
        if added:
            new = True
            lines.append(f"{label}: {len(added)} neue Abstimmungen")
        if gone:
            new = True
            lines.append(f"{label}: {len(gone)} entfallene Abstimmungen (Korrektur)")
        if not added and not gone:
            lines.append(f"{label}: keine neuen Abstimmungen ({len(ids)} bekannt)")
    return lines, new


def run_check(
    client, councils: dict[str, Council], previous_dir: Path, now: datetime, schedule: dict
) -> tuple[list[str], bool]:
    """Vorabfrage für alle Räte. Liest nur Kennungen, speichert keine Rohdaten.

    client: httpx.Client der Schnittstelle (in Tests mit MockTransport).
    """
    from .sources import parl_ws

    min_id = min(c.first_complete_session for c in councils.values())
    running = running_sessions(
        parl_ws.sessions_from(min_id, client), now, str(schedule["checks"]["from"])
    )
    if not running:
        return ["keine laufende Session"], False
    lines: list[str] = []
    new = False
    for code, c in sorted(councils.items(), key=lambda kv: kv[0].lower()):
        slug = code.lower()
        mine = [s for s in running if s["id"] >= c.first_complete_session]
        if not mine:
            lines.append(f"{slug}: keine laufende Session mit vollständigen Daten")
            continue
        live = parl_ws.live_vote_ids(client, c, mine)
        previous = read(previous_dir / f"abstimmungen-{slug}.json", slug)
        names = {str(s["id"]): str(s["name"]) for s in mine}
        more, is_new = compare(slug, names, live, previous)
        lines += more
        new = new or is_new
    return lines, new
