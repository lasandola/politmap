"""Frische pro Rat (Überwachung, M8): Ist an Sessionstagen pro Rat der letzte feste Termin online?

Die Überwachung prüfte bis 17.12.2026 nur, ob checkedAt höchstens 8 Tage alt ist. Steht ein Rat
still (z. B. ein Befund sperrt seinen Release), fiel das nicht auf. Diese Prüfung schaut pro Rat:

- Sessionstage wie im Zeitplan (pipeline/schedule.py, due_sessions): erster bis letzter Tag einer
  Session und der Tag danach (Schlusslauf). Die Sessionen stehen in data/abruf.json der Website
  (nur laufende, Status vorläufig).
- Massgebender Termin T: die letzte Uhrzeit aus session_times an einem Sessionstag des Rats, die
  mindestens monitoring.online_delay_minutes zurückliegt (config/schedule.yaml). Abruf, Prüfung
  und Upload brauchen Zeit; die Überwachung im Zeitplan (07:00) läuft vor dem Upload ihres
  eigenen Termins und prüft so den vorherigen.
- Nach dem Upload eines Zeitplan-Laufs (Job check in deploy.yml) ist dessen Start bekannt
  (schedule_start): T ist dann der letzte Termin bis zu diesem Start, ohne Toleranz. Der Stand
  dieses Termins ist gerade hochgeladen, so wird jeder feste Termin direkt nach seinem Upload
  geprüft, ohne den Zeitplan selbst aufzuhalten (Review R4).
- T gilt als online, wenn ein Release des Rats online ist (status.json), dessen Abruf nach T
  begann (Zeitstempel im Tag), oder wenn ein Zeitplan-Lauf auf main seit T den Rat grün
  abgerufen hat (Job «<rat> Legislatur <n> / run» grün, «… / release» nicht rot). Ohne neue
  Abstimmungen entsteht kein Release; der grüne Job belegt dann, dass der Stand gilt.
- Zusätzlich muss jeder Release des Rats aus einem Zeitplan-Lauf auf main seit T online sein,
  sobald er länger als online_delay_minutes veröffentlicht ist (nichts bleibt hängen).

Nur Standardbibliothek: Der Job der Überwachung hat deploy/ und config/, aber kein uv.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .site import LEG_TAG, SCHEDULE

# Workflow des Zeitplans; seine Datenläufe heissen «<rat> Legislatur <n> / run» (deploy zählt sie).
ZEITPLAN = "zeitplan.yml"
RUN_JOB = re.compile(r"^(nr|sr) Legislatur (\d+) / run$")
# Höchstens so viele Seiten der Listen (je 100), wie in den Workflows.
MAX_PAGES = 10
# Höchstens so viele Läufe seit T nach einem grünen Job durchsuchen (je ein Aufruf).
MAX_RUNS = 30

_TIMES = re.compile(r"^session_times:\s*(\[.*\])\s*(#.*)?$")
_TIMEZONE = re.compile(r"^timezone:\s*([\w/+-]+)\s*(#.*)?$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ApiError(Exception):
    """GitHub-API nicht lesbar."""


@dataclass(frozen=True)
class Settings:
    """Werte aus config/schedule.yaml (gelesen ohne YAML-Bibliothek, ein Test vergleicht)."""

    timezone: str
    session_times: tuple[str, ...]
    online_delay_minutes: int


@dataclass
class Result:
    lines: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def schedule_int(block: str, key: str, path: Path = SCHEDULE) -> int:
    """Ganze Zahl > 0 unter `block:` / `  key:` in Blockschreibweise. Sonst ValueError."""
    pattern = re.compile(rf"^\s+{re.escape(key)}:\s*(\d+)\s*(#.*)?$")
    inside = False
    for line in path.read_text("utf-8").splitlines():
        if line.strip() == "" or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            inside = line.split("#")[0].strip() == f"{block}:"
            continue
        m = pattern.match(line) if inside else None
        if m and int(m[1]) > 0:
            return int(m[1])
    raise ValueError(f"{path.name}: {block}.{key} fehlt oder ist nicht > 0")


def load_settings(path: Path = SCHEDULE) -> Settings:
    timezone = times = None
    for line in path.read_text("utf-8").splitlines():
        if m := _TIMEZONE.match(line):
            timezone = m[1]
        elif m := _TIMES.match(line):
            times = json.loads(m[1])
    if not timezone or not isinstance(times, list) or not times:
        raise ValueError(f"{path.name}: timezone oder session_times fehlt")
    if not all(isinstance(t, str) and _TIME.match(t) for t in times):
        raise ValueError(f"{path.name}: session_times nicht im Format HH:MM")
    delay = schedule_int("monitoring", "online_delay_minutes", path)
    return Settings(timezone, tuple(times), delay)


def session_days(sessions: list[dict], council: str) -> set[date]:
    """Tage, an denen der Zeitplan die Sessionen des Rats abruft (wie due_sessions)."""
    days: set[date] = set()
    for s in sessions:
        if s.get("council") != council:
            continue
        start = date.fromisoformat(str(s["start"])[:10])
        end = date.fromisoformat(str(s["end"])[:10]) + timedelta(days=1)
        if end < start:
            continue
        days |= {start + timedelta(days=i) for i in range((end - start).days + 1)}
    return days


def last_slot(
    days: set[date], settings: Settings, now: datetime, schedule_start: datetime | None = None
) -> datetime | None:
    """Letzter fester Termin (UTC) an einem dieser Tage, der online_delay_minutes zurückliegt;
    mit schedule_start (Start des Zeitplan-Laufs, dessen Stand gerade hochgeladen wurde) der
    letzte Termin bis zu diesem Start.

    Gesucht wird am Tag von now bzw. schedule_start und am Tag davor (Zeitzone des Zeitplans;
    nachts gilt der Abend davor), sonst None.
    """
    zone = ZoneInfo(settings.timezone)
    if schedule_start is not None:
        latest = min(schedule_start, now)
        today = latest.astimezone(zone).date()
    else:
        latest = now - timedelta(minutes=settings.online_delay_minutes)
        today = now.astimezone(zone).date()
    best = None
    for back in range(2):
        day = today - timedelta(days=back)
        if day not in days:
            continue
        for text in settings.session_times:
            hour, minute = (int(x) for x in text.split(":"))
            slot = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
            slot = slot.astimezone(UTC)
            if slot <= latest and (best is None or slot > best):
                best = slot
    return best


def tag_stamp(tag: str) -> tuple[str, int, datetime] | None:
    m = LEG_TAG.match(tag)
    if not m:
        return None
    try:
        stamp = datetime.strptime(m[3], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None
    return m[1], int(m[2]), stamp


def online_stamps(status: dict) -> dict[tuple[str, int], datetime]:
    """Zeitstempel des Abrufs pro Rat und Legislatur der Releases online (status.json)."""
    out: dict[tuple[str, int], datetime] = {}
    for tag in status.get("releases") or []:
        parsed = tag_stamp(str(tag))
        if parsed:
            key = (parsed[0], parsed[1])
            out[key] = max(out.get(key, parsed[2]), parsed[2])
    return out


def _time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def fmt(when: datetime, settings: Settings) -> str:
    return when.astimezone(ZoneInfo(settings.timezone)).strftime("%d.%m. %H:%M")


def green_since(council: str, runs: list[dict], since: datetime, api) -> int | None:
    """ID eines Zeitplan-Laufs seit `since` mit grünem Datenlauf des Rats, sonst None.

    Grün: Job «<rat> Legislatur <n> / run» success, und «… / release» derselben Legislatur
    fehlt, ist übersprungen oder grün (ein roter Release-Job hätte nichts veröffentlicht).
    """
    recent = [r for r in runs if (_time(r.get("created_at")) or since) >= since]
    recent.sort(key=lambda r: str(r.get("created_at")), reverse=True)
    for run in recent[:MAX_RUNS]:
        jobs = {str(j.get("name")): j.get("conclusion") for j in api.jobs(run["id"])}
        for name, conclusion in jobs.items():
            m = RUN_JOB.match(name)
            if not m or m[1] != council or conclusion != "success":
                continue
            release = jobs.get(f"{m[1]} Legislatur {m[2]} / release", "skipped")
            if release in ("success", "skipped"):
                return int(run["id"])
    return None


def check(
    status: dict,
    abruf: dict,
    settings: Settings,
    now: datetime,
    api,
    schedule_start: datetime | None = None,
) -> Result:
    """Frische pro Rat. api: runs(since), jobs(run_id), releases(); Fehler als ApiError.

    schedule_start: Start des Zeitplan-Laufs, dessen Stand eben hochgeladen wurde (last_slot).
    """
    result = Result()
    stamps = online_stamps(status)
    if not stamps:
        result.errors.append("status.json nennt keinen Legislatur-Release")
        return result
    sessions = abruf.get("sessions")
    if not isinstance(sessions, list):
        result.errors.append("abruf.json ohne Liste sessions: Sessionstage unbekannt")
        return result
    slots: dict[str, datetime] = {}
    for council in sorted({str(s.get("council")) for s in sessions}):
        slot = last_slot(session_days(sessions, council), settings, now, schedule_start)
        if slot is None:
            result.lines.append(f"Rat {council}: noch kein fälliger Termin dieser Session")
        else:
            slots[council] = slot
    if not slots:
        if not sessions:
            result.lines.append("Keine laufende Session: Frische pro Rat nicht nötig")
        return result

    since = min(slots.values())
    try:
        runs = api.runs(since)
        releases = api.releases()
    except ApiError as error:
        runs = releases = None
        result.warnings.append(f"GitHub-API nicht lesbar ({error}): nur status.json geprüft")
    shas = {str(r.get("head_sha")) for r in runs or []}
    latest = now - timedelta(minutes=settings.online_delay_minutes)

    for council, slot in sorted(slots.items()):
        online = max((t for (c, _), t in stamps.items() if c == council), default=None)
        label = f"Rat {council}, Termin {fmt(slot, settings)}"
        ok = online is not None and online >= slot
        how = f"Release vom {fmt(online, settings)} online" if ok and online else ""
        if not ok and runs is not None:
            try:
                run_id = green_since(council, runs, slot, api)
            except ApiError as error:
                result.warnings.append(f"{label}: Jobs nicht lesbar ({error})")
                run_id = None
            if run_id is not None:
                ok = True
                how = f"Lauf {run_id} grün, Daten unverändert seit dem Release online"
        if not ok:
            seen = fmt(online, settings) if online else "keiner"
            result.errors.append(
                f"{label} nicht online: kein grüner Abruf seit dem Termin (Release online: {seen})"
            )
            continue
        # Releases aus Zeitplan-Läufen auf main seit T, länger als die Toleranz veröffentlicht
        missing = []
        for rel in releases or []:
            parsed = tag_stamp(str(rel.get("tag_name")))
            published = _time(rel.get("published_at"))
            if (
                not parsed
                or parsed[0] != council
                or rel.get("draft")
                or published is None
                or not (since <= published <= latest)
                or str(rel.get("target_commitish")) not in shas
            ):
                continue
            have = stamps.get((parsed[0], parsed[1]))
            if have is None or parsed[2] > have:
                missing.append(str(rel["tag_name"]))
        if missing:
            result.errors.append(
                f"{label}: Release {', '.join(sorted(missing))} veröffentlicht, aber nicht online"
            )
        else:
            result.lines.append(f"{label}: online ({how})")
    return result


class GitHub:
    """Lesender Zugriff auf die API (GITHUB_TOKEN mit contents: read und actions: read)."""

    def __init__(self, repo: str, token: str, api_url: str = "https://api.github.com"):
        self.repo, self.token, self.api_url = repo, token, api_url.rstrip("/")

    def _get(self, path: str, params: dict) -> dict | list:
        url = f"{self.api_url}/repos/{self.repo}/{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except (OSError, ValueError) as error:  # URLError, HTTPError, Zeitüberschreitung, JSON
            raise ApiError(f"{path}: {type(error).__name__}") from None

    def runs(self, since: datetime) -> list[dict]:
        out: list[dict] = []
        created = ">=" + since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        for page in range(1, MAX_PAGES + 1):
            data = self._get(
                f"actions/workflows/{ZEITPLAN}/runs",
                {"branch": "main", "created": created, "per_page": 100, "page": page},
            )
            items = data.get("workflow_runs") if isinstance(data, dict) else None
            if not items:
                return out
            out += items
        raise ApiError("zu viele Zeitplan-Läufe")

    def jobs(self, run_id: int) -> list[dict]:
        data = self._get(f"actions/runs/{int(run_id)}/jobs", {"per_page": 100})
        return list(data.get("jobs") or []) if isinstance(data, dict) else []

    def releases(self) -> list[dict]:
        out: list[dict] = []
        for page in range(1, MAX_PAGES + 1):
            data = self._get("releases", {"per_page": 100, "page": page})
            if not isinstance(data, list) or not data:
                return out
            out += data
        return out
