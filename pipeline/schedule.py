"""Automatischer Abruf während der Sessionen (Entscheid 7.12.2026).

Entscheid: Daten während der Sessionen mehrmals täglich beziehen, ausserhalb einmal pro Woche.
Der Zeitplan im Workflow startet zu festen UTC-Zeiten; hier wird entschieden, ob der Lauf
zu einer der Zürcher Uhrzeiten gehört (Sommer- und Winterzeit) und welche Sessionen fällig
sind: jeder Tag vom ersten bis zum letzten Sessionstag und der Tag danach (Schlusslauf,
damit die Bilanz «abgeschlossen» wird). Sondersessionen sind so ohne Kalender dabei.
"""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .paths import CONFIG

ZURICH = ZoneInfo("Europe/Zurich")


def load_schedule(path: Path = CONFIG / "schedule.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def export_info(schedule: dict) -> dict:
    """Für die Website: wann neue Daten kommen können (Anzeige «nächste Aktualisierung»)."""
    return {
        "timezone": schedule["timezone"],
        "duringSession": list(schedule["session_times"]),
        "afterSessionEnd": True,
        "outsideSession": {
            "isoWeekday": schedule["weekly"]["weekday"],
            "time": schedule["weekly"]["time"],
        },
        "onlyWithPassedChecks": True,
        "scheduleVersion": str(schedule["version"]),
    }


def scheduled_time(cron: str, now: datetime) -> datetime:
    """Geplanter Startzeitpunkt (UTC) eines Laufs aus seinem Cron-Ausdruck «M H * * *».

    GitHub startet geplante Läufe oft verspätet; massgebend ist die geplante Zeit, damit
    eine Verspätung nicht zu einem doppelten oder fehlenden Lauf führt.
    """
    minute, hour = (int(x) for x in cron.split()[:2])
    planned = now.astimezone(UTC).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if planned > now:  # Lauf ist über Mitternacht UTC verspätet
        planned -= timedelta(days=1)
    return planned


def local_slot(cron: str, now: datetime) -> str:
    """Zürcher Uhrzeit «HH:MM» des geplanten Laufs (Sommer- und Winterzeit)."""
    return scheduled_time(cron, now).astimezone(ZURICH).strftime("%H:%M")


def planned_time(cron: str | None, slot: str | None, now: datetime) -> datetime | None:
    """Geplanter Termin (UTC) eines Laufs: aus cron oder aus der Zürcher Uhrzeit `slot`.

    Ohne beides (Start von Hand) gibt es keinen Termin. Der Termin dient dazu, einen zweiten
    Lauf für denselben Termin zu überspringen (GitHub und Hosting lösen beide aus, BM2).
    """
    if cron:
        return scheduled_time(cron, now)
    if not slot:
        return None
    hour, minute = (int(x) for x in slot.split(":"))
    local = now.astimezone(ZURICH)
    planned = datetime(local.year, local.month, local.day, hour, minute, tzinfo=ZURICH)
    if planned > now:
        planned -= timedelta(days=1)
    return planned.astimezone(UTC)


def plan(
    sessions: list[dict],
    now: datetime,
    cron: str | None,
    times: list[str],
    weekly: str | None,
    weekly_day: int = 1,
    slot: str | None = None,
) -> tuple[list[dict], str]:
    """Welche Sessionen dieser Lauf abruft, und warum.

    Während einer Session (und am Tag danach) zu den Uhrzeiten `times`. Ausserhalb der
    Sessionen einmal pro Woche (ISO-Wochentag `weekly_day`, 1 = Montag, Uhrzeit `weekly`) die
    zuletzt beendete Session, damit neue Geschäftsstände und KI-Texte auf die Seite kommen
    (7.12.2026). Ohne cron (manueller Start): wie zu einer der Uhrzeiten.

    `slot` («HH:MM», Zürcher Zeit) gilt für Starts von aussen ohne cron, z. B. den Auslöser auf
    dem Hosting (deploy/zeitplan-ausloeser.php), weil GitHub geplante Läufe unter Last verwirft
    (7.12.2026). Er wird wie die Uhrzeit eines geplanten Laufs behandelt.
    """
    # Tag aus der geplanten Zeit: ein über Mitternacht verspäteter 20:30-Lauf gehört zum
    # Vortag (sonst fiele der Schlusslauf am Abend nach Sessionsende weg, Supervision AM2).
    planned = scheduled_time(cron, now) if cron else now
    today = planned.astimezone(ZURICH).date()
    slot = local_slot(cron, now) if cron else slot
    running = due_sessions(sessions, today)
    if running:
        if slot is None or slot in times:
            return running, f"Session läuft ({slot or 'manuell'})"
        return [], f"{slot} gehört nicht zu {times}"
    if slot is None or (slot == weekly and today.isoweekday() == weekly_day):
        ended = [s for s in sessions if date.fromisoformat(str(s["end"])[:10]) < today]
        last = max(ended, key=lambda s: str(s["end"]), default=None)
        if last is not None:
            return [last], f"Wochenlauf ausserhalb der Session ({slot or 'manuell'})"
    return [], f"keine Session, {slot} ist kein Wochenlauf"


def build_jobs(sessions: list[dict], first_complete: dict[str, int]) -> list[dict]:
    """Ein build pro Rat und Legislatur (Supervision AN3), mit den neu zu ladenden Sessionen.

    first_complete: erste Session mit vollständigen Namenslisten pro Rat (nr, sr).
    """
    jobs: dict[tuple[str, int], list[int]] = {}
    for s in sessions:
        for council, first in first_complete.items():
            if s["id"] >= first:
                jobs.setdefault((council, int(s["legislature"])), []).append(int(s["id"]))
    return [
        {
            "council": council,
            "legislature": str(leg),
            "refresh": " ".join(str(i) for i in sorted(ids)),
        }
        for (council, leg), ids in sorted(jobs.items())
    ]


def due_sessions(sessions: list[dict], today: date) -> list[dict]:
    """Sessionen, die heute abgerufen werden: laufend oder gestern zu Ende gegangen."""
    due = []
    for s in sessions:
        start = date.fromisoformat(str(s["start"])[:10])
        end = date.fromisoformat(str(s["end"])[:10])
        if start <= today <= end + timedelta(days=1):
            due.append(s)
    return due


def changed(previous: dict | None, current: dict) -> tuple[bool, str]:
    """Hat sich die Bilanz gegenüber dem letzten Release inhaltlich geändert?

    Verglichen wird der ganze Export ohne die Angaben, die sich bei jedem Abruf ändern
    (VOLATILE). So kommen auch Korrekturen der Parlamentsdienste an bestehenden Abstimmungen
    und neue Regeln auf die Seite (Supervision AM1). Ohne Änderung bleibt die Website auf
    dem Stand des letzten Release, damit der Link auf die Rohdaten (snapshotUrl) immer zu
    einem Release führt. Der Grund steht im Log.
    """
    if previous is None:
        return True, "kein früherer Release"
    if previous.get("status") != current.get("status"):
        return True, f"Status {previous.get('status')} -> {current.get('status')}"
    old = {v["id"] for v in previous.get("votes", [])}
    new = {v["id"] for v in current.get("votes", [])}
    if old != new:
        return True, f"{len(new - old)} neue, {len(old - new)} entfallene Abstimmungen"
    if _business_view(previous) != _business_view(current):
        return True, "Geschäftsangaben oder KI-Texte geändert"
    before, after = _content(previous), _content(current)
    if before != after:
        keys = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        return True, "andere Inhalte bei gleichen Abstimmungen: " + ", ".join(keys)
    return False, "keine neuen Abstimmungen, Inhalte unverändert"


def changed_reports(previous: Path | None, current: Path, names: list[str]) -> tuple[bool, str]:
    """Wie changed(), für alle Berichte eines Legislatur-Laufs (build).

    Verglichen wird jeder Bericht mit dem gleichnamigen im letzten Release (berichte.tar.gz):
    Sessionen, Legislatur und Sachbereiche. So fällt auch eine Korrektur in einer früheren
    Session der Legislatur auf.
    """
    if previous is None or not previous.is_dir():
        return True, "kein früherer Release"
    # Kopfdateien sind Teilmengen der Berichte und werden nicht eigens verglichen.
    before = {
        p.name
        for p in previous.glob("*.json")
        if not p.name.startswith("index-") and not p.name.endswith(".head.json")
    }
    gone = sorted(before - set(names))
    if gone:
        return True, "entfallene Berichte: " + ", ".join(n.removesuffix(".json") for n in gone)
    for name in sorted(names):
        is_changed, reason = changed(read_report(previous / name), read_report(current / name))
        if is_changed:
            return True, f"{name.removesuffix('.json')}: {reason}"
    return False, f"{len(names)} Berichte, keine neuen Abstimmungen, Inhalte unverändert"


# Ändern sich bei jedem Abruf, ohne dass sich der Inhalt ändert: Zeitpunkt und Kennung des
# Abrufs, Codestand, Zeitplan (reine Anzeige). Gilt auf jeder Ebene, auch in den Quellen
# der KI-Texte.
VOLATILE = frozenset({"downloadedAt", "snapshot", "snapshotUrl", "snapshots", "codeVersion"})
VOLATILE_TOP = frozenset({"updates"})


def _content(report: dict) -> dict:
    return {k: _strip(v) for k, v in report.items() if k not in VOLATILE_TOP | VOLATILE}


def _strip(value):
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def _business_view(report: dict) -> dict:
    """Was sich an den Geschäften ausserhalb der Sessionen ändern kann."""
    keys = ("status", "committees", "texts", "officialSummaryHtml")
    return {
        k: {f: _strip(b.get(f)) for f in keys} for k, b in (report.get("businesses") or {}).items()
    }


def read_report(path: Path | None) -> dict | None:
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
