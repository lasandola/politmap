"""Statusseite des Hostings (M17, Metanet bei hund.io): Stand lesen, bereinigen, danach handeln.

Ablauf und Einstellungen in docs/betrieb.md, «Statusseite von Metanet»; Regeln und Schwellen in
config/stoerungen.yaml unter metanet (eigene Version). Drei Teile:

- `abfragen` (Überwachung, Upload, Prüfen): liest den Ereignisstrom der Statusseite
  (Server-Sent Events, `<Statusseite>/live/v2/status_page`), nimmt das erste Ereignis mit dem
  ganzen Stand (init_event, JSON) und schreibt eine bereinigte Datei (Artefakt metanet-status):
  Zustand unseres Servers, Netzwerk, DNS, laufende und angekündigte Wartungen der nächsten
  horizon_days Tage, die letzten Meldungen, Abrufzeit, lesbar ja oder nein. Mit --gate entscheidet
  er zudem, ob der Lauf wegen einer gemeldeten Störung oder Wartung verschoben wird (Befund
  «pause» für den Job «Störungen», der den Nachversuch auf das gemeldete Ende plant).
- `aktiv` (für `deploy klasse`): Meldet die Statusseite gerade eine Störung oder Wartung an
  unserem Server oder am Netzwerk? Dann ist ein gescheiterter Upload Klasse B «metanet».
- `termine` (Überwachung): Fällt eine angekündigte Wartung in einen festen Termin einer laufenden
  Session (data/abruf.json), gibt es einmal ein Hinweis-Issue (Klasse C, Bereich metanet-termin).

Die Statusseite darf nie etwas blockieren: höchstens timeout_seconds (auch hart: der Abruf läuft
in einem eigenen Thread), jeder Fehler und jede unbekannte Form ergeben «nicht lesbar», und dann
läuft alles wie ohne sie. Auch eine Pause ist begrenzt (Entscheid E6 vom 17.12.2026: verschieben
bis zum gemeldeten Ende): eine Meldung zählt nur bis max_pause_hours nach ihrem Beginn; ohne
bekannten Beginn (Meldung ohne Zeit, Zustand einer Komponente) verschiebt sie nur den ersten
Versuch, der Nachversuch läuft wie ohne Statusseite. Das Format des
Ereignisstroms ist nicht dokumentiert. Der Parser liest darum nur erwartete Felder, sucht
Komponenten, Gruppen und Meldungen unter bekannten Schlüsseln (auch in Hüllen {"data": […]}) und
nimmt nur, was er sicher deuten kann; Annahmen in docs/betrieb.md.

Geheim: Der Name unserer Komponente (Secret METANET_SERVER) und die Adresse der Statusseite
(Secret METANET_STATUS_URL) kommen nur über die Umgebung, nie als Argument. Sie werden zu Beginn
maskiert (::add-mask::, auch Teile davon), stehen nie in Ausgabe, Datei oder Befund, und in
Titeln von Meldungen werden sie durch «unser Server» bzw. «Statusseite», andere Hostnamen durch
«Server» ersetzt. Artefakte öffentlicher Repos sind öffentlich: Die Datei enthält nur Zustände,
Zeiten und bereinigte Titel, keine Namen von Komponenten und keine Kennungen.

Nur Standardbibliothek: Die Jobs haben deploy/ und config/ und python3, aber kein uv.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SCHEMA = 1
ZONE = ZoneInfo("Europe/Zurich")
MAX_BYTES = 4_000_000  # ganzer Stand einer Statusseite mit einigen hundert Diensten
MAX_NODES = 100_000
MAX_DEPTH = 10
STATES = ("ok", "eingeschraenkt", "ausfall", "wartung", "unbekannt")
STATE_TEXT = {
    "ok": "funktionsbereit",
    "eingeschraenkt": "eingeschränkt",
    "ausfall": "Ausfall",
    "wartung": "in Wartung",
    "unbekannt": "unbekannt",
}
ROLES = ("server", "network", "dns")
ROLE_TEXT = {"server": "Server", "network": "Netzwerk", "dns": "DNS"}
MODES = ("verschieben", "anzeigen")
PROBLEMS = ("nicht_eingerichtet", "nicht_erreichbar", "nicht_lesbar", "komponente_fehlt")
PROBLEM_TEXT = {
    "nicht_eingerichtet": "nicht eingerichtet (Secrets METANET_STATUS_URL, METANET_SERVER)",
    "nicht_erreichbar": "nicht erreichbar",
    "nicht_lesbar": "Antwort in unbekannter Form",
    "komponente_fehlt": "unser Server steht nicht auf der Statusseite",
}

# Schlüssel, unter denen Listen stehen (klein geschrieben)
COMPONENT_KEYS = {"components"}
GROUP_KEYS = {"groups", "component_groups", "sections"}
ISSUE_KEYS = {
    "issues",
    "incidents",
    "maintenances",
    "scheduled_maintenances",
    "ongoing",
    "upcoming",
    "scheduled",
    "recent",
    "past",
    "resolved",
    "ongoing_issues",
    "upcoming_issues",
    "scheduled_issues",
    "recent_issues",
    "past_issues",
    "resolved_issues",
    "active_issues",
}
ONGOING_KEYS = {"ongoing", "ongoing_issues", "active_issues"}
UPCOMING_KEYS = {"upcoming", "scheduled", "upcoming_issues", "scheduled_issues"}
MAINTENANCE_KEYS = {"maintenances", "scheduled_maintenances"} | UPCOMING_KEYS
PAST_KEYS = {"recent", "past", "resolved", "recent_issues", "past_issues", "resolved_issues"}

STATE_WORDS = {
    "ok": {"operational", "up", "ok", "online", "available", "normal", "funktionsbereit", "1"},
    "eingeschraenkt": {
        "degraded",
        "degraded_performance",
        "partial",
        "partial_outage",
        "eingeschränkt",
        "0",
    },
    "ausfall": {"outage", "major_outage", "down", "offline", "major", "ausfall", "-1"},
    "wartung": {"maintenance", "under_maintenance", "in_maintenance", "wartung"},
    "unbekannt": {"pending", "unknown", "unbekannt"},
}
START_KEYS = ("starts_at", "began_at", "begins_at", "started_at", "start", "scheduled_for")
END_KEYS = ("ends_at", "ended_at", "end", "resolved_at", "scheduled_until", "completed_at")
REF_KEYS = ("components", "component_ids", "affected_components", "affected", "affects")
DONE_FLAGS = ("resolved", "ended", "closed", "is_resolved", "completed")
HOST = re.compile(r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\b", re.IGNORECASE)
URL = re.compile(r"\b(?:https?|ftps?)://\S+", re.IGNORECASE)
MAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
CONTROL = re.compile(r"[\x00-\x1f\x7f<>]")
NOT_LETTER_BEFORE = r"(?<![^\W\d_])"  # davor kein Buchstabe (Ziffer, Bindestrich, Punkt erlaubt)
NOT_LETTER_AFTER = r"(?![^\W\d_])"
LINE_BYTES = 65_536  # höchstens so viel pro readline: lange Zeilen kommen in Stücken


@dataclass(frozen=True)
class Settings:
    mode: str
    timeout: float
    max_wait_hours: float
    after_end_minutes: int
    max_pause_hours: float
    pause_issue_hours: float
    horizon_days: int
    slot_minutes: int
    messages: int
    title_max: int
    pause_states: tuple[str, ...]
    network: tuple[str, ...]
    dns: tuple[str, ...]
    areas: tuple[str, ...]
    override: tuple[str, ...]
    retry_minutes: int


def settings(cfg: dict) -> Settings:
    """Werte aus config/stoerungen.yaml (metanet); geprüft in stoerung.load_config."""
    m = cfg["metanet"]
    return Settings(
        mode=m["mode"],
        timeout=float(m["timeout_seconds"]),
        max_wait_hours=float(m["max_wait_hours"]),
        after_end_minutes=int(m["after_end_minutes"]),
        max_pause_hours=float(m["max_pause_hours"]),
        pause_issue_hours=float(m["pause_issue_hours"]),
        horizon_days=int(m["horizon_days"]),
        slot_minutes=int(m["slot_minutes"]),
        messages=int(m["messages"]),
        title_max=int(m["title_max"]),
        pause_states=tuple(m["pause_states"]),
        network=tuple(m["network"]),
        dns=tuple(m["dns"]),
        areas=tuple(m["areas"]),
        override=tuple(m["override"]),
        retry_minutes=int(cfg["retry_minutes"]),
    )


def validate(cfg: dict, name: str) -> None:
    """Block metanet in config/stoerungen.yaml prüfen (ValueError)."""
    m = cfg.get("metanet")
    if m is None:
        return
    if m.get("mode") not in MODES:
        raise ValueError(f"{name}: metanet.mode muss verschieben oder anzeigen sein")
    for key in (
        "timeout_seconds",
        "max_wait_hours",
        "after_end_minutes",
        "max_pause_hours",
        "pause_issue_hours",
        "horizon_days",
        "slot_minutes",
        "messages",
        "title_max",
    ):
        value = m.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"{name}: metanet.{key} muss eine Zahl > 0 sein")
    if m["timeout_seconds"] > 10:
        raise ValueError(f"{name}: metanet.timeout_seconds höchstens 10")
    if m["pause_issue_hours"] > m["max_pause_hours"]:
        raise ValueError(f"{name}: metanet.pause_issue_hours höchstens max_pause_hours")
    for key in ("pause_states", "network", "dns", "areas", "override"):
        if not isinstance(m.get(key), list) or not all(isinstance(x, str) for x in m[key]):
            raise ValueError(f"{name}: metanet.{key} muss eine Liste von Texten sein")
    if not set(m["pause_states"]) <= set(STATES):
        raise ValueError(f"{name}: metanet.pause_states: unbekannter Zustand")
    for p in m["network"] + m["dns"]:
        re.compile(p)
    if not set(m["areas"]) <= set(cfg["areas"]):
        raise ValueError(f"{name}: metanet.areas: unbekannte Prüfstelle")
    if not set(m["override"]) <= set(cfg["reasons"]):
        raise ValueError(f"{name}: metanet.override: unbekannte Ursache")
    for reason in ("metanet", "metanet_termin"):
        if reason not in cfg["reasons"]:
            raise ValueError(f"{name}: Ursache {reason} fehlt")
    if "metanet-termin" not in cfg["scopes"]:
        raise ValueError(f"{name}: Bereich metanet-termin fehlt")


# --- Geheimnisse -------------------------------------------------------------------------------


def secrets_from_env(env=os.environ) -> tuple[str, str]:
    return str(env.get("METANET_STATUS_URL") or "").strip(), str(
        env.get("METANET_SERVER") or ""
    ).strip()


def secret_parts(url: str, server: str) -> list[str]:
    """Alles, was maskiert und aus Titeln entfernt wird: Werte, Host, erste Teile der Namen."""
    parts = []
    host = urllib.parse.urlsplit(url).hostname or "" if url else ""
    for value in (url, url.rstrip("/"), host, server):
        if value and len(value) >= 3:
            parts.append(value)
    for value in (host, server):
        label = value.split(".")[0] if "." in value else ""
        if len(label) >= 4 and label.lower() not in {"status", "www"}:
            parts.append(label)
    return sorted(set(parts), key=len, reverse=True)


def mask_lines(url: str, server: str) -> list[str]:
    """::add-mask:: für jeden geheimen Teil (Zeile für Zeile, ein Wert pro Befehl)."""
    out = []
    for part in secret_parts(url, server):
        for line in part.splitlines():
            # Sehr kurze Stücke nicht: sie maskierten jedes Vorkommen im ganzen Log
            if len(line.strip()) >= 3:
                out.append(f"::add-mask::{line.strip()}")
    return out


def _secret_pattern(part: str) -> str:
    return NOT_LETTER_BEFORE + re.escape(part) + NOT_LETTER_AFTER


def clean_title(text: object, url: str, server: str, limit: int) -> str:
    """Titel einer Meldung für Artefakt und Dashboard: ohne unseren Servernamen, ohne die Adresse
    der Statusseite, ohne andere Hostnamen, Adressen und Steuerzeichen, gekürzt."""
    t = str(text or "")
    t = URL.sub("", t)
    t = MAIL.sub("", t)
    host = urllib.parse.urlsplit(url).hostname or "" if url else ""
    # Wortgrenze nur Buchstaben: auch in «srv1-ssd» oder «srv12» ersetzen (lieber zu viel)
    for part in secret_parts("", server):
        t = re.sub(_secret_pattern(part), "unser Server", t, flags=re.I)
    for part in secret_parts(url, "") if host else []:
        t = re.sub(_secret_pattern(part), "Statusseite", t, flags=re.I)
    t = HOST.sub("Server", t)
    t = CONTROL.sub(" ", t)
    t = " ".join(t.split())
    if len(t) > limit:
        t = t[: limit - 1].rstrip() + "…"
    return t


# --- Abruf -------------------------------------------------------------------------------------


class FetchError(Exception):
    """Statusseite nicht erreichbar (ohne Adresse in der Meldung)."""


def stream_url(url: str) -> str:
    """Adresse des Ereignisstroms: eine Basis (https://<Statusseite>) bekommt
    /live/v2/status_page; eine volle Adresse mit /live/ bleibt (z. B. eine einzelne Komponente)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise FetchError("Adresse ungültig (nur https)")
    if "/live/" in parts.path:
        return url
    return url.rstrip("/") + "/live/v2/status_page"


def read_events(lines, deadline: float, clock=time.monotonic) -> str | None:
    """Erstes Ereignis mit dem ganzen Stand aus einem Ereignisstrom (Zeilen als bytes, auch in
    Stücken ohne Zeilenende, siehe LINE_BYTES): event init_event (oder ohne Namen) mit Daten, die
    mit { beginnen. Eine Antwort, die direkt mit { beginnt, gilt als JSON ohne Ereignisstrom."""
    event, data, size, plain, piece = "", [], 0, None, b""
    for chunk in lines:
        size += len(chunk)
        if size > MAX_BYTES or clock() > deadline:
            return None
        piece += chunk
        if not piece.endswith(b"\n"):
            continue  # Zeile noch nicht fertig (readline mit Grenze)
        raw, piece = piece, b""
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if plain is not None:
            plain.append(line)
            continue
        if not event and not data and line.lstrip().startswith(("{", "[")):
            plain = [line]
            continue
        if line == "":
            text = "\n".join(data)
            if text.lstrip().startswith("{") and (not event or "init" in event.lower()):
                return text
            event, data = "", []
            continue
        if line.startswith(":"):
            continue
        field_name, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field_name == "event":
            event = value.strip()
        elif field_name == "data":
            data.append(value)
    if piece:  # letzte Zeile ohne Zeilenende
        line = piece.decode("utf-8", errors="replace").rstrip("\r")
        if plain is not None:
            plain.append(line)
        elif line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif not event and not data and line.lstrip().startswith(("{", "[")):
            plain = [line]
    if plain is not None:
        return "\n".join(plain)
    text = "\n".join(data)
    if text.lstrip().startswith("{") and (not event or "init" in event.lower()):
        return text
    return None


def fetch(url: str, timeout: float, opener=urllib.request.urlopen) -> str:
    """Ganzer Stand als JSON-Text, höchstens timeout Sekunden. FetchError ohne Adresse."""
    target = stream_url(url)
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(
        target,
        headers={
            "Accept": "text/event-stream, application/json",
            "Cache-Control": "no-cache",
            "User-Agent": "politmap-ueberwachung",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            text = read_events(iter(lambda: response.readline(LINE_BYTES), b""), deadline)
    except urllib.error.HTTPError as error:
        raise FetchError(f"HTTP {error.code}") from None
    except TimeoutError:
        raise FetchError("Zeitlimit") from None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as error:
        # HTTPException: z. B. IncompleteRead, abgebrochene Antwort
        raise FetchError(type(getattr(error, "reason", error)).__name__) from None
    if text is None:
        raise FetchError("kein Stand im Ereignisstrom (Zeitlimit oder Form)")
    return text


def bounded(fetcher, url: str, timeout: float) -> str:
    """fetcher höchstens timeout plus 2 Sekunden, auch wenn eine Gegenstelle Byte um Byte tröpfelt
    (das Zeitlimit von urlopen gilt pro Lesen). Der Thread bleibt dann liegen (daemon) und endet
    mit dem Prozess. Jede Ausnahme des Abrufs wird FetchError."""
    box: dict = {}

    def work():
        try:
            box["text"] = fetcher(url, timeout)
        except BaseException as error:  # noqa: BLE001 - jede Ausnahme heisst «nicht erreichbar»
            box["error"] = error

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(timeout + 2)
    if worker.is_alive():
        raise FetchError("Zeitlimit")
    if "error" in box:
        if isinstance(box["error"], FetchError):
            raise box["error"]
        raise FetchError(type(box["error"]).__name__)
    if not isinstance(box.get("text"), str):
        raise FetchError("keine Antwort")
    return box["text"]


# --- Deuten ------------------------------------------------------------------------------------


def _when(value) -> datetime | None:
    """Zeitpunkt aus ISO-Text oder Unix-Zeit (Sekunden oder Millisekunden)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        seconds = value / 1000 if value > 1e11 else value
        if not 1e9 <= seconds <= 4e9:
            return None
        return datetime.fromtimestamp(seconds, UTC)
    if isinstance(value, str) and value.strip():
        text = value.strip()
        if re.fullmatch(r"\d{10}(\d{3})?", text):
            return _when(int(text))
        try:
            when = datetime.fromisoformat(text.replace("Z", "+00:00"))
            # Ohne Zeitzone weiss niemand, was gemeint ist (UTC, Zürich?): verwerfen
            if when.tzinfo is None or when.utcoffset() is None:
                return None
            return when.astimezone(UTC)
        except (ValueError, OverflowError):  # z. B. Jahr 0001 mit Offset
            return None
    return None


def _iso(when: datetime | None) -> str | None:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if when else None


def state_of(value) -> str:
    """Zustand einer Komponente: Zahl (1, 0, -1 wie hund.io), Text oder Objekt mit state."""
    if isinstance(value, dict):
        for key in ("state", "status", "name", "value"):
            if key in value:
                return state_of(value[key])
        return "unbekannt"
    if isinstance(value, bool) or value is None:
        return "unbekannt"
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value != int(value):
            return "unbekannt"
        return {1: "ok", 0: "eingeschraenkt", -1: "ausfall"}.get(int(value), "unbekannt")
    word = str(value).strip().lower().replace(" ", "_")
    for state, words in STATE_WORDS.items():
        if word in words:
            return state
    return "unbekannt"


def _id(item: dict) -> str | None:
    for key in ("_id", "id", "uuid"):
        value = item.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value):
            return str(value)
    return None


def _name(item: dict) -> str | None:
    for key in ("name", "title", "label"):
        if isinstance(item.get(key), str) and item[key].strip():
            return item[key].strip()
    return None


@dataclass
class Found:
    components: list[dict]
    groups: list[dict]
    issues: list[tuple[str, dict]]
    nodes: int = 0


def collect(data, found: Found | None = None, depth: int = 0) -> Found:
    """Komponenten, Gruppen und Meldungen unter bekannten Schlüsseln, auch in Hüllen {"data": …}."""
    found = found or Found([], [], [])
    found.nodes += 1
    if depth > MAX_DEPTH or found.nodes > MAX_NODES:
        return found
    if isinstance(data, dict):
        for key, value in data.items():
            k = str(key).lower()
            if isinstance(value, dict) and isinstance(value.get("data"), list):
                value = value["data"]
            if isinstance(value, list):
                items = [x for x in value if isinstance(x, dict)]
                if k in COMPONENT_KEYS:
                    found.components += items
                elif k in GROUP_KEYS:
                    found.groups += items
                elif k in ISSUE_KEYS:
                    found.issues += [(k, x) for x in items]
            if isinstance(value, (dict, list)):
                collect(value, found, depth + 1)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                collect(item, found, depth + 1)
    return found


@dataclass
class Component:
    key: str  # Kennung oder Name (nur intern, nie in der Ausgabe)
    name: str
    state: str
    groups: set[str]


def components(found: Found) -> dict[str, Component]:
    """Komponenten mit Namen und Zustand (ohne Zustand zählt ein Eintrag nicht: Verweise in
    Meldungen), dazu die Namen ihrer Gruppen."""
    out: dict[str, Component] = {}
    for item in found.components:
        name = _name(item)
        if not name or not any(k in item for k in ("state", "status", "current_state")):
            continue
        raw = item.get("state", item.get("status", item.get("current_state")))
        key = _id(item) or f"name:{name.lower()}"
        if key not in out:
            out[key] = Component(key, name, state_of(raw), set())
        group = item.get("group")
        if isinstance(group, dict) and _name(group):
            out[key].groups.add(_name(group))
    by_name = {c.name.lower(): c for c in out.values()}
    for group in found.groups:
        gname = _name(group)
        refs = group.get("components")
        if isinstance(refs, dict) and isinstance(refs.get("data"), list):
            refs = refs["data"]
        if not gname or not isinstance(refs, list):
            continue
        for ref in refs:
            target = None
            if isinstance(ref, (str, int)) and not isinstance(ref, bool):
                target = out.get(str(ref))
            elif isinstance(ref, dict):
                target = out.get(_id(ref) or "") or by_name.get((_name(ref) or "").lower())
            if target:
                target.groups.add(gname)
    # Gruppe als Kennung in der Komponente (hund.io: "group": "<id>")
    ids = {_id(g): _name(g) for g in found.groups if _id(g) and _name(g)}
    for item in found.components:
        key = _id(item) or f"name:{(_name(item) or '').lower()}"
        group = item.get("group")
        if key in out and isinstance(group, (str, int)) and str(group) in ids:
            out[key].groups.add(ids[str(group)])
    return out


def _same_server(name: str, server: str) -> bool:
    a, b = name.strip().lower(), server.strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    first_a, first_b = a.split(".")[0], b.split(".")[0]
    return len(min(first_a, first_b, key=len)) >= 4 and first_a == first_b


def roles(comps: dict[str, Component], server: str, s: Settings) -> dict[str, set[str]]:
    """Kennungen pro Rolle: unser Server (Name aus dem Secret), Netzwerk und DNS (Muster gegen
    Komponente oder Gruppe). Unser Server zählt nie zugleich als Netzwerk oder DNS."""
    out: dict[str, set[str]] = {r: set() for r in ROLES}
    for c in comps.values():
        if _same_server(c.name, server):
            out["server"].add(c.key)
            continue
        names = [c.name, *c.groups]
        if any(re.search(p, n, re.I) for p in s.network for n in names):
            out["network"].add(c.key)
        if any(re.search(p, n, re.I) for p in s.dns for n in names):
            out["dns"].add(c.key)
    return out


def worst(states: list[str]) -> str | None:
    if not states:
        return None
    rank = {"ausfall": 0, "wartung": 1, "eingeschraenkt": 2, "unbekannt": 3, "ok": 4}
    return min(states, key=lambda x: rank[x])


@dataclass
class Issue:
    title: str
    kind: str  # wartung, stoerung
    phase: str  # laufend, angekuendigt, vorbei
    start: datetime | None
    end: datetime | None
    affects: set[str]
    standing: bool


def issue_of(key: str, item: dict, comps: dict[str, Component], by_role: dict, now: datetime):
    """Eine Meldung: Titel, Art, Phase, Zeiten, betroffene Rollen. None: unbrauchbar oder
    abgesagt."""
    title = next(
        (item[k] for k in ("title", "name", "subject") if isinstance(item.get(k), str)), ""
    )
    if not title.strip() or item.get("cancelled") is True or item.get("canceled") is True:
        return None
    start = next((w for k in START_KEYS if (w := _when(item.get(k)))), None)
    if start is None and key not in UPCOMING_KEYS:
        start = _when(item.get("created_at"))
    end = next((w for k in END_KEYS if (w := _when(item.get(k)))), None)
    schedule = item.get("schedule")
    if isinstance(schedule, dict):
        start = start or next((w for k in START_KEYS if (w := _when(schedule.get(k)))), None)
        end = end or next((w for k in END_KEYS if (w := _when(schedule.get(k)))), None)
    words = " ".join(
        str(item.get(k) or "") for k in ("type", "kind", "label", "category", "impact")
    ).lower()
    scheduled = item.get("scheduled") is True or key in MAINTENANCE_KEYS or "maint" in words
    done = any(item.get(k) is True for k in DONE_FLAGS)
    if done or key in PAST_KEYS:
        phase = "vorbei"  # unter recent, past, resolved: nie laufend, auch ohne Ende
    elif start and start > now:
        phase = "angekuendigt"
    elif end and end <= now:
        phase = "vorbei"
    elif start:
        phase = "laufend"
    elif key in ONGOING_KEYS:
        phase = "laufend"
    elif key in UPCOMING_KEYS:
        phase = "angekuendigt"
    else:
        phase = "vorbei"  # ohne Zeit und ohne Hinweis: nie als laufend werten
    by_name = {c.name.lower(): c.key for c in comps.values()}
    keys: set[str] = set()
    for rk in REF_KEYS:
        refs = item.get(rk)
        if isinstance(refs, dict) and isinstance(refs.get("data"), list):
            refs = refs["data"]
        for ref in refs if isinstance(refs, list) else []:
            if isinstance(ref, (str, int)) and not isinstance(ref, bool):
                keys.add(str(ref))
                if str(ref).lower() in by_name:
                    keys.add(by_name[str(ref).lower()])
            elif isinstance(ref, dict):
                if _id(ref):
                    keys.add(_id(ref))
                if (_name(ref) or "").lower() in by_name:
                    keys.add(by_name[_name(ref).lower()])
    affects = {r for r in ROLES if keys & by_role[r]}
    return Issue(
        title, "wartung" if scheduled else "stoerung", phase, start, end, affects,
        item.get("standing") is True,
    )  # fmt: skip


@dataclass
class Reading:
    """Ergebnis eines Abrufs (vor dem Schreiben)."""

    readable: bool
    problem: str | None
    states: dict[str, str | None]
    issues: list[Issue]


def _no_constant(name: str):
    raise ValueError(f"{name} ist kein JSON")


def interpret(text: str, server: str, s: Settings, now: datetime) -> Reading:
    try:
        data = json.loads(text, parse_constant=_no_constant)  # NaN, Infinity: unbekannte Form
    except ValueError:
        return Reading(False, "nicht_lesbar", {}, [])
    if not isinstance(data, dict):
        return Reading(False, "nicht_lesbar", {}, [])
    found = collect(data)
    comps = components(found)
    if not comps:
        return Reading(False, "nicht_lesbar", {}, [])
    by_role = roles(comps, server, s)
    if not by_role["server"]:
        return Reading(False, "komponente_fehlt", {}, [])
    states = {r: worst([comps[k].state for k in by_role[r]]) for r in ROLES}
    seen: set[tuple] = set()
    issues = []
    for key, item in found.issues:
        issue = issue_of(key, item, comps, by_role, now)
        if issue is None:
            continue
        mark = (_id(item) or issue.title, _iso(issue.start))
        if mark in seen:
            continue
        seen.add(mark)
        issues.append(issue)
    return Reading(True, None, states, issues)


def _active(issue: Issue, s: Settings, now: datetime) -> bool:
    """Laufende Meldung, die einen Lauf aufhält: an unserem Server oder am Netzwerk, Wartung oder
    Störung, nicht dauerhaft (standing), und nur bis max_pause_hours nach ihrem Beginn (alte,
    offen gelassene Meldungen und lange Wartungen halten nicht länger auf). Ohne Beginn zählt sie
    (pause_of: dann ohne since, gate verschiebt nur den ersten Versuch)."""
    if issue.phase != "laufend" or not issue.affects & {"server", "network"} or issue.standing:
        return False
    if issue.start:
        return now - issue.start <= timedelta(hours=s.max_pause_hours)
    return True


def pause_of(reading: Reading, s: Settings, now: datetime) -> dict | None:
    """Laufende Störung oder Wartung an unserem Server oder am Netzwerk: Art, Ende (falls bei
    allen Meldungen bekannt), betroffene Rollen und Beginn (since: frühester Beginn der Meldungen
    mit Zeit; None, wenn keine Meldung einen Beginn hat). Ein Zustand aus pause_states wirkt
    genauso, hat aber nie einen Beginn (die Statusseite nennt keinen)."""
    if not reading.readable:
        return None
    active = [i for i in reading.issues if _active(i, s, now)]
    states = [r for r in ("server", "network") if reading.states.get(r) in s.pause_states]
    if not active and not states:
        return None
    ends = [i.end for i in active]
    until = max(ends) if active and all(ends) and not states else None
    starts = [i.start for i in active if i.start]
    since = min(starts) if starts else None
    maintenance = any(i.kind == "wartung" for i in active) or any(
        reading.states.get(r) == "wartung" for r in states
    )
    affects = sorted({r for i in active for r in i.affects & {"server", "network"}} | set(states))
    kind = "wartung" if maintenance else "stoerung"
    return {"kind": kind, "until": _iso(until), "affects": affects, "since": _iso(since)}


def _entry(issue: Issue, url: str, server: str, s: Settings) -> dict:
    return {
        "kind": issue.kind,
        "title": clean_title(issue.title, url, server, s.title_max),
        "start": _iso(issue.start),
        "end": _iso(issue.end),
        "phase": issue.phase,
        "affects": sorted(issue.affects),
    }


def summary(reading: Reading, url: str, server: str, s: Settings, now: datetime) -> dict:
    """Bereinigte Datei (Artefakt metanet-status, Dashboard): nur Zustände, Zeiten, Titel."""
    out = {
        "schema": SCHEMA,
        "fetchedAt": _iso(now),
        "readable": reading.readable,
        "problem": reading.problem,
        "mode": s.mode,
        "server": None,
        "network": None,
        "dns": None,
        "maintenance": [],
        "messages": [],
        "pause": None,
    }
    if not reading.readable:
        return out
    out.update({r: reading.states.get(r) for r in ROLES})
    relevant = [i for i in reading.issues if i.affects]
    horizon = now + timedelta(days=s.horizon_days)
    maint = [
        i
        for i in relevant
        if i.kind == "wartung"
        and i.phase in ("laufend", "angekuendigt")
        and (i.start is None or i.start <= horizon)
    ]
    maint.sort(key=lambda i: (i.phase != "laufend", i.start or now))
    out["maintenance"] = [_entry(i, url, server, s) for i in maint[:5]]
    told = [i for i in relevant if i.phase in ("laufend", "vorbei")]
    told.sort(key=lambda i: (i.phase != "laufend", -(i.start or now).timestamp()))
    out["messages"] = [_entry(i, url, server, s) for i in told[: s.messages]]
    out["pause"] = pause_of(reading, s, now)
    return out


def read(url: str, server: str, s: Settings, now: datetime, fetcher=fetch) -> dict:
    """Abruf und Deutung; nie eine Ausnahme: jeder Fehler ergibt readable false mit Grund
    (auch unerwartete wie OverflowError oder IncompleteRead, Review R2)."""
    if not url or not server:
        return summary(Reading(False, "nicht_eingerichtet", {}, []), url, server, s, now)
    try:
        text = bounded(fetcher, url, s.timeout)
    except Exception:  # noqa: BLE001 - die Statusseite hält nie etwas auf
        return summary(Reading(False, "nicht_erreichbar", {}, []), url, server, s, now)
    try:
        return summary(interpret(text, server, s, now), url, server, s, now)
    except Exception:  # noqa: BLE001
        return summary(Reading(False, "nicht_lesbar", {}, []), url, server, s, now)


# --- Datei lesen (andere Schritte, Dashboard-Probe) ---------------------------------------------


def load(path: Path | None) -> dict | None:
    """Datei von `abfragen`; None, wenn sie fehlt oder nicht passt."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return None
    if not isinstance(data.get("readable"), bool) or not _when(data.get("fetchedAt")):
        return None
    return data


def zurich(iso: str | None, with_day: bool = True) -> str:
    when = _when(iso)
    if not when:
        return "unbekannt"
    return when.astimezone(ZONE).strftime("%d.%m. %H:%M" if with_day else "%H:%M")


def describe(status: dict) -> str:
    """Eine Zeile für Log und Zusammenfassung (ohne Namen und Titel)."""
    if not status.get("readable"):
        return (
            "Statusseite von Metanet: "
            + PROBLEM_TEXT.get(str(status.get("problem")), "nicht lesbar")
            + ". Alles läuft wie ohne sie."
        )
    parts = [
        f"{ROLE_TEXT[r]} {STATE_TEXT.get(str(status.get(r)), 'nicht gefunden')}"
        if status.get(r)
        else f"{ROLE_TEXT[r]} nicht gefunden"
        for r in ROLES
    ]
    maint = status.get("maintenance") or []
    if maint:
        m = maint[0]
        head = "Wartung läuft" if m.get("phase") == "laufend" else "nächste Wartung"
        parts.append(f"{head} {zurich(m.get('start'))} bis {zurich(m.get('end'))}")
    else:
        parts.append("keine Wartung angekündigt")
    return "Statusseite von Metanet: " + ", ".join(parts) + "."


# --- Verschieben (Gate) -------------------------------------------------------------------------


def mode_override(env=os.environ) -> tuple[str | None, list[str]]:
    """Notschalter: Variable METANET_MODE (verschieben, anzeigen) übersteuert metanet.mode; leer
    gilt die Einstellung. Unbekannter Wert: Warnung, Einstellung gilt."""
    value = str(env.get("METANET_MODE") or "").strip().lower()
    if not value:
        return None, []
    if value in MODES:
        return value, [f"Statusseite von Metanet: METANET_MODE={value} gilt statt metanet.mode."]
    return None, ["::warning title=Metanet::METANET_MODE unbekannt, es gilt metanet.mode."]


def gate(
    status: dict,
    s: Settings,
    scope: str,
    attempt: int,
    now: datetime,
    manual: bool = False,
) -> tuple[dict | None, list[str]]:
    """Läuft eine Störung oder Wartung an unserem Server oder am Netzwerk und gilt mode
    verschieben: Befund «pause» für den Job «Störungen» und Zeilen fürs Log. Sonst (None, Zeilen).

    Nicht verschoben wird ein Start von Hand (manual: Rollback, «Upload wiederholen», Run
    workflow) und ein zweiter Versuch, wenn die Pause keinen bekannten Beginn hat (Zustand einer
    Komponente oder Meldung ohne Zeit): sonst hielte ein hängender Zustand jeden Lauf auf."""
    pause = status.get("pause") if status.get("readable") else None
    if not pause or s.mode != "verschieben":
        return None, []
    kind = "Wartung" if pause.get("kind") == "wartung" else "Störung"
    until = _when(pause.get("until"))
    since = _when(pause.get("since"))
    label = f"{kind} bei Metanet" + (f" bis {zurich(pause.get('until'))}" if until else "")
    if manual:
        return None, [
            f"::notice title=Metanet::{label} gemeldet. Von Hand gestartet: nur angezeigt, "
            "der Lauf versucht es trotzdem."
        ]
    if since is None and attempt >= 2:
        return None, [
            f"::notice title=Metanet::{label} gemeldet, ohne bekannten Beginn. Der zweite Versuch "
            "läuft wie ohne Statusseite."
        ]
    wait_until, no_retry = None, ""
    if attempt >= 2:
        no_retry = "schon der zweite Versuch; der nächste feste Termin holt es nach"
    elif until is None:
        wait_until = now + timedelta(minutes=s.retry_minutes)
    elif until - now <= timedelta(hours=s.max_wait_hours):
        wait_until = max(until, now) + timedelta(minutes=s.after_end_minutes)
    else:
        no_retry = (
            f"Ende in mehr als {s.max_wait_hours:g} Stunden; der nächste feste Termin holt es nach"
        )
    befund = {
        "scope": scope,
        "state": "pause",
        "reason": "metanet",
        "label": label,
        "details": [],
        "retry_inputs": {},
        "wait_until": _iso(wait_until) or "",
        "no_retry": no_retry,
        # Beginn der Pause (Meldung mit Zeit): der Job «Störungen» meldet sie nach
        # pause_issue_hours als Issue; leer ohne bekannten Beginn
        "since": _iso(since) or "",
    }
    then = (
        f"Nachversuch nach {zurich(_iso(wait_until))} (Zürcher Zeit)." if wait_until else no_retry
    )
    lines = [
        f"::warning title=Metanet::{label} gemeldet: dieser Lauf versucht nichts und endet grün. "
        + then[0].upper()
        + then[1:]
        + ("" if then.endswith(".") else ".")
    ]
    return befund, lines


def active_now(status: dict | None, s: Settings, now: datetime) -> dict | None:
    """Für `deploy klasse`: laufende Störung oder Wartung laut einer höchstens 60 Minuten alten
    Datei (beide Modi)."""
    if not status or not status.get("readable") or not status.get("pause"):
        return None
    fetched = _when(status.get("fetchedAt"))
    if not fetched or now - fetched > timedelta(minutes=60):
        return None
    return status["pause"]


# --- Hinweis: Wartung in einem festen Termin ----------------------------------------------------


def slots(abruf: dict, now: datetime, days_ahead: int) -> list[tuple[datetime, list[str]]]:
    """Feste Termine (UTC) laufender Sessionen ab heute: Sessionstage wie im Zeitplan (erster
    bis letzter Tag und der Tag danach), Uhrzeiten aus abruf.json (sessionTimes)."""
    times = [
        t for t in abruf.get("sessionTimes") or [] if isinstance(t, str) and re.fullmatch(
            r"([01]\d|2[0-3]):[0-5]\d", t)
    ]  # fmt: skip
    per_day: dict[date, set[str]] = {}
    for session in abruf.get("sessions") or []:
        if not isinstance(session, dict) or session.get("council") not in ("nr", "sr"):
            continue
        try:
            start = date.fromisoformat(str(session["start"])[:10])
            end = date.fromisoformat(str(session["end"])[:10]) + timedelta(days=1)
        except (KeyError, ValueError):
            continue
        day = start
        while day <= end:
            per_day.setdefault(day, set()).add(session["council"])
            day += timedelta(days=1)
    today = now.astimezone(ZONE).date()
    out = []
    for day in sorted(per_day):
        if not today <= day <= today + timedelta(days=days_ahead):
            continue
        for text in times:
            hour, minute = (int(x) for x in text.split(":"))
            slot = datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)
            out.append((slot.astimezone(UTC), sorted(per_day[day])))
    return sorted(out)


COUNCIL_TEXT = {"nr": "Nationalrat", "sr": "Ständerat"}


def termine(status: dict | None, abruf: dict | None, s: Settings, now: datetime) -> dict | None:
    """Befund für den Bereich metanet-termin: hint mit den betroffenen Terminen, ok ohne, None
    ohne lesbaren Stand oder ohne abruf.json (dann bleibt ein offenes Issue, wie es ist)."""
    if not status or not status.get("readable") or not isinstance(abruf, dict):
        return None
    window = timedelta(minutes=s.slot_minutes)
    hits: list[str] = []
    windows: list[str] = []
    for slot, councils in slots(abruf, now, s.horizon_days):
        if slot + window <= now:
            continue
        for m in status.get("maintenance") or []:
            if not set(m.get("affects") or []) & {"server", "network"}:
                continue
            start, end = _when(m.get("start")), _when(m.get("end"))
            if start is None or (end is not None and end <= slot) or start >= slot + window:
                continue
            day = slot.astimezone(ZONE).strftime("%d.%m., %H:%M")
            who = ", ".join(COUNCIL_TEXT[c] for c in councils)
            hits.append(f"{day} Uhr ({who})")
            text = window_text(start, end)
            if text not in windows:
                windows.append(text)
            break
    label = " und ".join(windows[:2]) + (" und weitere" if len(windows) > 2 else "")
    return {
        "scope": "metanet-termin",
        "state": "hint" if hits else "ok",
        "reason": "metanet_termin",
        "label": label,
        "details": hits[:10],
        "retry_inputs": {},
    }


def window_text(start: datetime, end: datetime | None) -> str:
    """Zeitfenster einer Wartung in Zürcher Zeit für den Titel des Hinweises:
    «am 17.12., 20:00–23:00 Uhr», über Mitternacht «vom 17.12., 23:00 bis 18.12., 02:00 Uhr»,
    ohne Ende «am 17.12. ab 20:00 Uhr»."""
    s = start.astimezone(ZONE)
    if end is None:
        return f"am {s:%d.%m.} ab {s:%H:%M} Uhr"
    e = end.astimezone(ZONE)
    if s.date() == e.date():
        return f"am {s:%d.%m.}, {s:%H:%M}–{e:%H:%M} Uhr"
    return f"vom {s:%d.%m.}, {s:%H:%M} bis {e:%d.%m.}, {e:%H:%M} Uhr"
