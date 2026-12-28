"""Fehlerklassen und Störungsmeldungen pro Ursache (M6, M7; Entscheid E3 vom 17.12.2026).

Regeln, Muster und Texte stehen in config/stoerungen.yaml (eigene Version), der Ablauf in
docs/betrieb.md, «Fehlerklassen und Störungen». Drei Teile:

- `klasse` (Schritt in einem Job): Ein Schritt mit `continue-on-error` ist gescheitert. Seine
  Ausgabe (Datei) oder sein Exit-Code ergibt nach den Regeln der Prüfstelle (areas) eine Ursache
  (reasons) mit Klasse. Klasse B im ersten Versuch: Hinweis (::warning::), Exit 0 und Ausgabe
  retry=true, die folgenden Schritte lassen den Rest aus. Sonst ::error:: und Exit 1, der Job
  ist rot wie bisher. In beiden Fällen ein Befund (JSON) für die Meldung, ohne Logzeilen.
- `stoerung` (letzter Job eines Workflows, stoerung.yml): Jobs dieses Laufs aus der API und die
  Befunde ergeben pro Bereich (scopes) ok, fail, retry oder skip. fail öffnet das Issue
  «Störung: …» des Schlüssels <Bereich>:<Klasse> oder ergänzt es (höchstens ein Kommentar pro
  Lauf, und nur nach comment_min_hours oder bei neuer Ursache; der Text oben im Issue wird immer
  nachgeführt). ok schliesst die offenen Issues des Bereichs mit Kommentar. retry startet den
  Workflow «Nachversuch» (nachversuch.yml): ein Lauf pro Ziel und Eingabesatz; verschiedene
  Werte derselben Eingabe führt retry.merge zusammen (Nachkontrolle: rat beide). Ein zweiter
  Versuch (attempt 2) plant nie einen weiteren. Gibt es keinen Nachversuch (Start gescheitert,
  ziel_leeren, mode compare), gilt der Bereich als fail, und das Issue nennt den Grund statt
  eines gescheiterten zweiten Versuchs.
- `nachversuch` (nachversuch.yml): wartet retry_minutes (oder bis warten_bis, höchstens
  metanet.max_wait_hours) und startet den Ziel-Workflow mit attempt=2 und den übernommenen
  Eingaben (nur die aus config, nichts anderes).

Statusseite von Metanet (M17, deploy/metanet.py): Ein Befund «pause» (Lauf wegen einer gemeldeten
Störung oder Wartung verschoben) ändert kein Issue, ausser die Pause dauert schon länger als
metanet.pause_issue_hours (since): dann ein Issue der Klasse B wie bei einem Fehlversuch, das der
erste grüne Lauf schliesst. Mit wait_until startet ein Nachversuch, der bis
dahin wartet (gemeldetes Ende), sonst holt es der nächste feste Termin nach. Ein Befund «hint»
(Klasse C: Wartung in einem festen Termin; Schnittstelle der Parlamentsdienste nicht in Betrieb,
deploy/parlament.py) öffnet einmal ein Issue «Hinweis: …» ohne Kommentare; ok schliesst es.
`klasse` ordnet einen Fehler des Hostings als Ursache metanet (B) ein, wenn die Statusseite
zur selben Zeit eine Störung oder Wartung meldet.

Verdrängte Läufe (M9.14, displaced): In einer Warteschlange (concurrency) wartet höchstens ein
Lauf; ein neuerer ersetzt ihn, und er endet still als cancelled ohne Jobs. Der Job «Störungen» des
nächsten Laufs sieht nach und meldet, was sonst fehlen würde (Website: Rollback, fester Termin).

Issues sind öffentlich: Sie enthalten nur feste Texte aus der Konfiguration, Schrittnamen,
Nummern von Geschäften und Sessionen, Zeiten und den Link zum Lauf; nie Logzeilen, Adressen,
Hostnamen oder Namen. Der Schlüssel steht als unsichtbarer Marker im Text des Issues.

Nur Standardbibliothek: Die Jobs haben deploy/ und config/ und python3, aber kein uv.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .entscheid import data_jobs

CONFIG = Path(__file__).resolve().parent.parent / "config" / "stoerungen.yaml"
ZONE = ZoneInfo("Europe/Zurich")
STATES = ("ok", "fail", "retry", "pause", "hint")
SCOPE = re.compile(r"^[a-z0-9-]{1,60}$")
INPUT_KEY = re.compile(r"^[a-z_]{1,30}$")
MARKER = re.compile(r"<!-- stoerung (\{.*?\}) -->")
MAX_PAGES = 10
CLASS_TEXT = {"A": "Datenfehler oder unbekannt", "B": "Betrieb", "C": "Hinweis, kein Fehler"}
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


class ApiError(Exception):
    """GitHub-API nicht lesbar oder Aufruf abgelehnt."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


# --- Konfiguration ---------------------------------------------------------------------------


def load_config(path: Path = CONFIG) -> dict:
    """config/stoerungen.yaml: JSON-Schreibweise, Kommentare nur als ganze Zeilen."""
    lines = [
        line for line in path.read_text("utf-8").splitlines() if not line.lstrip().startswith("#")
    ]
    cfg = json.loads("\n".join(lines))
    for key in ("version", "reasons", "areas", "scopes", "workflows", "retry_minutes"):
        if key not in cfg:
            raise ValueError(f"{path.name}: {key} fehlt")
    if "fehler" not in cfg["reasons"]:
        raise ValueError(f"{path.name}: Ursache fehler fehlt")
    for name, reason in cfg["reasons"].items():
        if reason.get("class") not in CLASS_TEXT:
            raise ValueError(f"{path.name}: reasons.{name}.class muss A, B oder C sein")
        if reason["class"] == "C" and not reason.get("closing"):
            raise ValueError(f"{path.name}: reasons.{name}.closing fehlt (Klasse C)")
    for area, rules in cfg["areas"].items():
        for rule in rules:
            if rule.get("reason") not in cfg["reasons"]:
                raise ValueError(f"{path.name}: areas.{area}: unbekannte Ursache")
            if reason_class(cfg, rule["reason"]) == "C":
                raise ValueError(f"{path.name}: areas.{area}: Klasse C nur als Hinweis")
            for p in rule.get("patterns") or []:
                re.compile(p)
    for name, spec in cfg["workflows"].items():
        for reason in (spec.get("steps") or {}).values():
            if reason not in cfg["reasons"]:
                raise ValueError(f"{path.name}: workflows.{name}.steps: unbekannte Ursache")
        retry = spec.get("retry") or {}
        if not set(retry.get("merge") or {}) <= set(retry.get("keep") or []):
            raise ValueError(f"{path.name}: workflows.{name}.retry.merge nur für keep")
        lost = spec.get("displaced") or {"rules": [], "done": []}
        for rule in lost["rules"]:
            re.compile(rule["title"])
            if rule["scope"] not in cfg["scopes"] or rule["reason"] not in cfg["reasons"]:
                raise ValueError(f"{path.name}: workflows.{name}.displaced: Bereich oder Ursache")
            if not set(rule.get("covered_by") or []) <= set(cfg["scopes"]):
                raise ValueError(f"{path.name}: workflows.{name}.displaced.covered_by: Bereich")
        if not set(lost["done"]) <= set(cfg["scopes"]):
            raise ValueError(f"{path.name}: workflows.{name}.displaced.done: unbekannter Bereich")
    from .metanet import validate

    validate(cfg, path.name)
    return cfg


def reason_class(cfg: dict, reason: str) -> str:
    return cfg["reasons"].get(reason, cfg["reasons"]["fehler"])["class"]


def classify(cfg: dict, area: str, text: str, exit_code: int | None = None) -> tuple[str, str]:
    """(Ursache, Bezeichnung) nach der ersten passenden Regel der Prüfstelle; sonst fehler."""
    if area not in cfg["areas"]:
        raise ValueError(f"unbekannte Prüfstelle {area!r}")
    for rule in cfg["areas"][area]:
        patterns = rule.get("patterns")
        codes = rule.get("exit")
        if patterns and not any(re.search(p, text, re.MULTILINE) for p in patterns):
            continue
        if codes and exit_code not in codes:
            continue
        return rule["reason"], str(rule.get("label") or "")
    return "fehler", ""


def recheck_details(report: dict) -> list[str]:
    """Sessionen der Nachkontrolle mit Unterschied oder Fehler: nur Kennungen und Anzahlen."""
    labels = {
        "votes": "Abstimmungen",
        "ballots": "Einzelstimmen",
        "businesses": "Geschäfte",
        "session": "Session",
        "topics": "Sachbereiche",
    }
    out = []
    for entry in report.get("sessions") or []:
        sid = entry.get("id")
        if not isinstance(sid, int):
            continue
        if "error" in entry:
            out.append(f"Session {sid}: Abruf oder Lesen gescheitert")
            continue
        totals = entry.get("totals") or {}
        parts = [
            f"{labels[k]} {totals[k]}"
            for k in labels
            if isinstance(totals.get(k), int) and totals[k]
        ]
        if parts:
            out.append(f"Session {sid}: " + ", ".join(parts))
    return out


# --- Befunde ---------------------------------------------------------------------------------


def clean_lines(lines: list[str], limit: int = 40) -> list[str]:
    """Zeilen für ein öffentliches Issue: kurz, ohne Marker, ohne Erwähnungen."""
    out = []
    for line in lines[:limit]:
        text = str(line).replace("<!--", "").replace("-->", "").replace("@", "(at)")
        text = " ".join(text.split())[:200]
        if text:
            out.append(text)
    if len(lines) > limit:
        out.append(f"… und {len(lines) - limit} weitere")
    return out


def write_befund(out_dir: Path, name: str, befund: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-") or "befund"
    path = out_dir / f"{safe}.json"
    path.write_text(json.dumps(befund, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return path


def read_befunde(folder: Path | None, cfg: dict) -> list[dict]:
    """Befunde (JSON-Objekte oder Listen davon) aus einem Ordner; Ungültiges wird übergangen."""
    out: list[dict] = []
    if folder is None or not folder.is_dir():
        return out
    for path in sorted(folder.rglob("*.json")):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict):
                continue
            scope, state = item.get("scope"), item.get("state")
            if not isinstance(scope, str) or not SCOPE.match(scope) or state not in STATES:
                continue
            reason = item.get("reason") if item.get("reason") in cfg["reasons"] else "fehler"
            details = item.get("details") if isinstance(item.get("details"), list) else []
            extra = item.get("retry_inputs") if isinstance(item.get("retry_inputs"), dict) else {}
            wait = str(item.get("wait_until") or "")
            since = str(item.get("since") or "")
            out.append(
                {
                    "scope": scope,
                    "state": state,
                    "reason": reason,
                    "label": str(item.get("label") or "")[:120],
                    "details": clean_lines([str(x) for x in details]),
                    "retry_inputs": {
                        k: str(v)[:200]
                        for k, v in extra.items()
                        if INPUT_KEY.match(str(k)) and isinstance(v, (str, int))
                    },
                    # Statusseite von Metanet: Nachversuch nicht vor diesem Zeitpunkt (UTC)
                    "wait_until": wait if ISO.match(wait) else "",
                    "no_retry": " ".join(str(item.get("no_retry") or "").split())[:200],
                    # Beginn der Pause (ISO, UTC), sonst leer
                    "since": since if ISO.match(since) and _time(since) else "",
                }
            )
    return out


def klasse(
    cfg: dict,
    scope: str,
    area: str,
    attempt: int,
    text: str,
    exit_code: int | None,
    details: list[str],
    retry_inputs: dict[str, str],
    metanet: dict | None = None,
    now: datetime | None = None,
) -> tuple[dict, list[str], int]:
    """Befund, Ausgabezeilen (Annotationen) und Exit-Code für einen gescheiterten Schritt.

    metanet: laufende Störung oder Wartung laut Statusseite (deploy/metanet.py, active_now). Gilt
    die Prüfstelle (metanet.areas) und passt die Ursache (metanet.override), wird daraus Ursache
    metanet (Klasse B); der Nachversuch wartet dann bis nach dem gemeldeten Ende, wenn es nahe ist.
    """
    reason, label = classify(cfg, area, text, exit_code)
    wait_until = ""
    if metanet and "metanet" in cfg:
        from .metanet import settings

        s = settings(cfg)
        if area in s.areas and reason in s.override:
            reason = "metanet"
            label = ("Wartung" if metanet.get("kind") == "wartung" else "Störung") + " gemeldet"
            until = _time(metanet.get("until")) if metanet.get("until") else None
            now = now or datetime.now(UTC)
            if until and until - now <= timedelta(hours=s.max_wait_hours):
                wait_until = (max(until, now) + timedelta(minutes=s.after_end_minutes)).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
    cls = reason_class(cfg, reason)
    retry = cls == "B" and attempt < 2
    what = cfg["reasons"][reason]["text"] + (f" ({label})" if label else "")
    befund = {
        "scope": scope,
        "state": "retry" if retry else "fail",
        "reason": reason,
        "label": label,
        "details": clean_lines(details),
        "retry_inputs": retry_inputs,
    }
    if wait_until:
        befund["wait_until"] = wait_until
    minutes = int(cfg["retry_minutes"])
    if retry:
        lines = [
            f"::warning title=Störung Klasse B::{what}. Erster Fehlversuch: der Lauf endet grün, "
            + (
                "ein zweiter Versuch startet nach dem gemeldeten Ende von selbst."
                if wait_until
                else f"ein zweiter Versuch startet in rund {minutes} Minuten von selbst."
            )
        ]
        code = 0
    elif cls == "B":
        lines = [
            f"::error title=Störung Klasse B::{what}. Auch der zweite Versuch scheiterte; "
            "die Störung wird als Issue gemeldet."
        ]
        code = 1
    else:
        lines = [f"::error title=Störung Klasse A::{what}."]
        code = 1
    return befund, lines, code


# --- Bereiche eines Laufs ----------------------------------------------------------------------


@dataclass
class Observation:
    scope: str
    state: str  # ok, fail, retry, skip
    reason: str = "fehler"
    label: str = ""
    details: list[str] = field(default_factory=list)
    retry_inputs: dict[str, str] = field(default_factory=dict)
    # Klasse B ohne Nachversuch (schedule_retries): Grund für das Issue; bei pause der Grund
    # aus dem Befund (Ende zu weit, zweiter Versuch)
    no_retry: str = ""
    # Nachversuch nicht vor diesem Zeitpunkt (ISO, UTC; Statusseite von Metanet)
    wait_until: str = ""
    # pause: Beginn der gemeldeten Störung oder Wartung (ISO, UTC), sonst leer
    since: str = ""

    def klass(self, cfg: dict) -> str:
        if self.state in ("retry", "pause"):
            return "B"
        return reason_class(cfg, self.reason)

    def key(self, cfg: dict) -> str:
        return f"{self.scope}:{self.klass(cfg)}"


def job_scope(cfg: dict, workflow: str, name: str) -> str | None:
    for rule in (cfg["workflows"].get(workflow) or {}).get("jobs") or []:
        m = re.search(rule["match"], name)
        if m:
            return rule["scope"].format(**m.groupdict())
    return None


def stopped_step(job: dict) -> str:
    """Bezeichnung des Schritts, in dem ein Job abgebrochen wurde; leer, wenn keiner lief."""
    for step in job.get("steps") or []:
        if step.get("conclusion") in ("cancelled", "timed_out"):
            return f"Schritt «{str(step.get('name') or '')[:80]}»"
    return ""


def timed_out(job: dict) -> bool:
    """Hat das Zeitlimit (timeout-minutes) diesen Job abgebrochen?

    GitHub meldet das als cancelled, nicht als failure (gemessen am 22.12.2026, Job «upload»). Der
    Job «Störungen» läuft nur, wenn nicht der ganze Lauf abgebrochen wurde (!cancelled()), und
    einzelne Jobs lassen sich nicht abbrechen: Ein mitten in einem Schritt abgebrochener Job ist
    hier darum ein Zeitlimit. Das Limit eines Schritts dagegen macht den Job rot (failure).
    """
    end = job.get("conclusion")
    return end == "timed_out" or (end == "cancelled" and bool(stopped_step(job)))


def observe(cfg: dict, workflow: str, jobs: list[dict], befunde: list[dict]) -> list[Observation]:
    """Zustand pro Bereich aus den Jobs (nur abgeschlossene) und den Befunden des Laufs.

    Ein Befund fail oder ein roter Job ergibt fail (Ursache aus dem Befund, sonst aus dem roten
    Schritt, sonst fehler), sonst ein Befund retry den Nachversuch, sonst ein grüner Job oder ein
    Befund ok ergibt ok. Übersprungen (Klasse C): skip, keine Meldung.
    Zeitlimit eines Jobs (timed_out): fail mit Ursache zeitlimit, nach einem roten Job.
    Statusseite von Metanet: ein Befund pause (verschoben) geht vor ok, ein Befund hint (Klasse C)
    vor ok; beide nach fail und retry.
    """
    scopes: dict[str, dict] = {}
    steps = {
        **(cfg.get("steps") or {}),
        **((cfg["workflows"].get(workflow) or {}).get("steps") or {}),
    }

    def slot(scope: str) -> dict:
        return scopes.setdefault(scope, {"jobs": [], "befunde": []})

    for job in jobs:
        if job.get("status") != "completed":
            continue
        scope = job_scope(cfg, workflow, str(job.get("name") or ""))
        if scope:
            slot(scope)["jobs"].append(job)
    for b in befunde:
        slot(b["scope"])["befunde"].append(b)

    out = []
    for scope in sorted(scopes):
        jobs_, befunde_ = scopes[scope]["jobs"], scopes[scope]["befunde"]
        fails = [b for b in befunde_ if b["state"] == "fail"]
        red = [j for j in jobs_ if j.get("conclusion") == "failure"]
        retries = [b for b in befunde_ if b["state"] == "retry"]
        if fails:
            b = fails[0]
            details = [d for x in fails for d in x["details"]]
            out.append(Observation(scope, "fail", b["reason"], b["label"], details))
        elif red:
            reason, label = "fehler", ""
            for job in red:
                for step in job.get("steps") or []:
                    if step.get("conclusion") == "failure":
                        name = str(step.get("name") or "")
                        reason = steps.get(name, "fehler")
                        label = f"Schritt «{name[:80]}»"
                        break
                if label:
                    break
            out.append(Observation(scope, "fail", reason, label))
        elif late := [j for j in jobs_ if timed_out(j)]:
            out.append(Observation(scope, "fail", "zeitlimit", stopped_step(late[0])))
        elif retries:
            b = retries[0]
            extra: dict[str, str] = {}
            for x in retries:
                extra.update(x["retry_inputs"])
            wait = max((x.get("wait_until") or "" for x in retries), default="")
            out.append(
                Observation(
                    scope, "retry", b["reason"], b["label"], b["details"], extra, wait_until=wait
                )
            )
        elif pauses := [b for b in befunde_ if b["state"] == "pause"]:
            b = pauses[0]
            wait = max((x.get("wait_until") or "" for x in pauses), default="")
            no_retry = "" if wait else b.get("no_retry") or "nächster fester Termin"
            since = min((x["since"] for x in pauses if x.get("since")), default="")
            out.append(
                Observation(
                    scope,
                    "pause",
                    b["reason"],
                    b["label"],
                    [],
                    no_retry=no_retry,
                    wait_until=wait,
                    since=since,
                )
            )
        elif hints := [b for b in befunde_ if b["state"] == "hint"]:
            b = hints[0]
            details = [d for x in hints for d in x["details"]]
            out.append(Observation(scope, "hint", b["reason"], b["label"], details))
        elif any(j.get("conclusion") == "success" for j in jobs_) or any(
            b["state"] == "ok" for b in befunde_
        ):
            out.append(Observation(scope, "ok"))
        else:
            out.append(Observation(scope, "skip"))
    return out


# Job des Bausteins stoerung.yml, der verdrängte Läufe meldet; in Läufen von anderen Branches steht
# nur der aufrufende Job da (übersprungen).
REPORT_JOB = "Störungen / melden"
REPORT_CALLER = REPORT_JOB.split(" / ")[0]
# So viele Joblisten liest die Suche höchstens (längste Reihe bis 22.12.2026: 5 verdrängte Läufe)
MAX_LOOKBACK = 10


def _begin(r: dict) -> tuple[str, int]:
    return str(r.get("run_started_at") or r.get("created_at") or ""), int(r["id"])


def _reported(jobs: list[dict]) -> bool:
    """Hat der Job «Störungen» nachgesehen? Ein gescheiterter Job mit continue-on-error heisst in
    der API failure, auch wenn der Lauf success ist (gemessen am 22.12.2026)."""
    return any(j.get("name") == REPORT_JOB and j.get("conclusion") == "success" for j in jobs)


def _displaced_before(api, own: dict, runs: list[dict]) -> list[dict]:
    """Läufe, die seit dem letzten berichtenden Lauf verdrängt wurden, neuste zuerst.

    Verdrängt: cancelled ohne einen einzigen Job (gemessen am 22.12.2026). Von Hand abgebrochen,
    solange er wartete, sieht gleich aus und zählt mit. Rückwärts bis zum ersten Lauf, der selbst
    nachgesehen hat (_reported), höchstens MAX_LOOKBACK Läufe. Ein zu Ende gelaufener Lauf ganz ohne
    Job «Störungen» ist älter als dieser: Auch dort ist Schluss.
    """
    # Neu gestartet (Re-run): Was vor dem ersten Versuch lag, ist gemeldet, wenn einer der früheren
    # Versuche nachgesehen hat.
    first = ""
    for attempt in range(int(own.get("run_attempt") or 1) - 1, 0, -1)[:MAX_LOOKBACK]:
        if _reported(api.run_jobs(own["id"], attempt)):
            first = str(own.get("created_at") or "")
            break
    before = [r for r in runs if (first, 0) <= _begin(r) < _begin(own)]
    out = []
    for r in sorted(before, key=_begin, reverse=True)[:MAX_LOOKBACK]:
        jobs = api.run_jobs(r["id"])
        cancelled = r.get("conclusion") == "cancelled"
        if cancelled and not jobs:
            out.append(r)
        elif _reported(jobs):
            break
        elif not cancelled and not any(
            str(j.get("name")).split(" / ")[0] == REPORT_CALLER for j in jobs
        ):
            break
    return out


def displaced(
    cfg: dict, api, run: Run, observations: list[Observation], paused: bool = False
) -> list[Observation]:
    """Verdrängte Läufe als Beobachtungen: fail pro Bereich mit einem verlorenen Lauf, ok, wenn
    dieser Lauf das Verlorene nachgeholt hat. ApiError, wenn die Läufe nicht lesbar sind.

    paused (DEPLOY_PAUSED): Regeln mit unless_paused melden nichts, der Lauf hätte nichts getan.
    covered_by: Sind diese Bereiche grün, hat dieser Lauf die neusten Releases hochgeladen und damit
    auch die Daten des verdrängten; nicht, wenn er selbst einen gewählten Stand zeigt (Regel ohne
    covered_by: Rollback, Datenstand von Hand).
    """
    spec = (cfg["workflows"].get(run.workflow) or {}).get("displaced")
    if not spec:
        return []
    runs = api.workflow_runs(run.workflow)
    own = next((r for r in runs if r.get("id") == run.run_id), None)
    if own is None:
        raise ApiError("dieser Lauf fehlt in der Liste der Läufe")

    def titled(rule: dict, r: dict) -> re.Match | None:
        m = re.search(rule["title"], str(r.get("display_title") or ""))
        return m if r.get("event") == rule["event"] else None

    def fits(rule: dict, r: dict, unknown: bool) -> bool:
        """Passt die Regel? Zeitplan ohne Datenlauf (keine Session fällig): nein. Dessen Jobs nicht
        lesbar: unknown."""
        m = titled(rule, r)
        if not m:
            return False
        source = m.groupdict().get("source")
        if not source:
            return True
        try:
            return data_jobs(api.run_jobs(int(source))) > 0
        except ApiError:
            return unknown

    lost = _displaced_before(api, own, runs)
    states = {o.state for o in observations if o.scope in spec["done"]}
    done = "ok" in states and states <= {"ok", "skip"}
    green = {o.scope for o in observations if o.state == "ok"}
    chosen = any(titled(rule, own) for rule in spec["rules"] if not rule.get("covered_by"))
    out = []
    for rule in spec["rules"]:
        if done and fits(rule, own, unknown=False):
            out.append(Observation(rule["scope"], "ok"))
            continue
        missing = lost
        covers = rule.get("covered_by") and set(rule["covered_by"]) <= green and not chosen
        if covers:
            # Nur was vor diesem Lauf lag: Ein Re-run wählt die Releases womöglich nicht neu.
            missing = [r for r in lost if _begin(r)[0] > str(own.get("created_at") or "")]
        if paused and rule.get("unless_paused"):
            missing = []
        details = [
            f"{r['display_title']}: Lauf {r['id']} vom {_zurich(when) if when else 'unbekannt'}"
            for r in missing
            if fits(rule, r, unknown=True)
            for when in [_time(r.get("created_at"))]
        ]
        if details:
            why = "ein verdrängter Lauf startet nicht von selbst neu"
            out.append(
                Observation(
                    rule["scope"],
                    "fail",
                    rule["reason"],
                    details=clean_lines(details),
                    no_retry=why,
                )
            )
        elif covers:
            out.append(Observation(rule["scope"], "ok"))
    return out


def retry_inputs(
    cfg: dict, workflow: str, target: str, caller_inputs: dict | None, extra: dict[str, str]
) -> tuple[dict[str, str] | None, str]:
    """Eingaben für den Nachversuch von target, sonst (None, Grund für das Issue)."""
    spec = (cfg["workflows"].get(target) or {}).get("retry")
    if spec is None:
        return None, f"{target} hat keinen Nachversuch"
    allowed = set(spec.get("keep") or []) | set(spec.get("set") or {})
    out: dict[str, str] = {}
    if target == workflow:
        given = caller_inputs if isinstance(caller_inputs, dict) else {}
        for key, value in (spec.get("never_if") or {}).items():
            if _text(given.get(key)) == value:
                return None, f"Lauf mit {key}" + ("" if value == "true" else f" {value}")
        for key in spec.get("keep") or []:
            if key in given and given[key] is not None:
                out[key] = _text(given[key])
    out.update({k: str(v) for k, v in (spec.get("set") or {}).items()})
    out.update({k: v for k, v in extra.items() if k in allowed})
    return out, ""


def merge_retries(
    cfg: dict, target: str, items: list[tuple[Observation, dict[str, str]]]
) -> list[tuple[dict[str, str], list[Observation]]]:
    """Nachversuche eines Ziels: gleiche Eingaben ein Lauf; verschiedene Werte nur in Eingaben
    mit retry.merge ergeben einen Lauf mit dem Wert aus merge (rat nr und sr: beide). Sonst
    ein Lauf pro Eingabesatz (heute in keinem Ziel nötig)."""
    sets: list[tuple[dict[str, str], list[Observation]]] = []
    for obs, inputs in items:
        for known, members in sets:
            if known == inputs:
                members.append(obs)
                break
        else:
            sets.append((dict(inputs), [obs]))
    if len(sets) <= 1:
        return sets
    merge = ((cfg["workflows"].get(target) or {}).get("retry") or {}).get("merge") or {}
    merged: dict[str, str] = {}
    for key in sorted({k for inputs, _ in sets for k in inputs}):
        values = {inputs.get(key) for inputs, _ in sets}
        if len(values) == 1:
            merged[key] = str(values.pop())
        elif key in merge:
            merged[key] = str(merge[key])
        else:
            return sets
    return [(merged, [obs for _, members in sets for obs in members])]


def _text(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


# --- Issues ------------------------------------------------------------------------------------


@dataclass
class Run:
    workflow: str
    run_id: int
    url: str
    attempt: int
    now: datetime


def _zurich(when: datetime) -> str:
    return when.astimezone(ZONE).strftime("%d.%m.%Y %H:%M")


def _time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def marker(body: str | None) -> dict | None:
    m = MARKER.search(body or "")
    if not m:
        return None
    try:
        data = json.loads(m[1])
    except ValueError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("key"), str) else None


def _digest(obs: Observation) -> str:
    return hashlib.sha256("\n".join([obs.reason, obs.label, *obs.details]).encode()).hexdigest()[
        :16
    ]


def long_pause(cfg: dict, obs: Observation, now: datetime) -> bool:
    """Verschoben wegen Metanet, und die gemeldete Störung oder Wartung begann vor mehr als
    metanet.pause_issue_hours: dann meldet der Job «Störungen» sie als Issue (Review R1)."""
    hours = (cfg.get("metanet") or {}).get("pause_issue_hours")
    since = _time(obs.since) if obs.since else None
    return (
        obs.state == "pause"
        and bool(hours)
        and since is not None
        and (now - since >= timedelta(hours=float(hours)))
    )


def issue_title(cfg: dict, obs: Observation, title: str) -> str:
    """Titel eines Issues: «Störung: <Bereich> (<Ursache>)». Ein Hinweis mit label (bei Metanet
    das Zeitfenster der Wartung) heisst «Hinweis: <Bereich> <label>»."""
    if obs.state == "hint":
        if obs.label:
            return f"Hinweis: {title} {obs.label}"
        return f"Hinweis: {title} ({cfg['reasons'][obs.reason]['text']})"
    return f"Störung: {title} ({cfg['reasons'][obs.reason]['text']})"


def render_body(cfg: dict, state: dict, obs: Observation, run: Run) -> str:
    reason = cfg["reasons"][obs.reason]
    cls = obs.klass(cfg)
    since = _time(state["since"]) or run.now
    hint_details = obs.state == "hint" and bool(obs.details)
    if hint_details:
        # Hinweis: die Einzelheiten (betroffene Termine) gehören in «Was», das Dashboard zeigt es
        what = f"{reason['text']}: {'; '.join(obs.details)}"
    else:
        what = reason["text"] + (f" ({obs.label})" if obs.label else "")
    lines = [f"**Was:** {what}. Klasse {cls} ({CLASS_TEXT[cls]})."]
    if obs.state == "pause" and obs.since and _time(obs.since):
        cap = (cfg.get("metanet") or {}).get("max_pause_hours", 0)
        lines.append(
            f"**Verschoben:** Metanet meldet die Störung oder Wartung seit "
            f"{_zurich(_time(obs.since))} (Zürcher Zeit); die Läufe warten. Ab {float(cap):g} "
            "Stunden nach dem Beginn laufen sie wie ohne Statusseite."
        )
    if cls == "B" and obs.state == "fail":
        if obs.no_retry:
            lines.append(f"**Nachversuch:** keiner ({obs.no_retry}).")
        elif run.attempt >= 2:
            lines.append(
                f"**Nachversuch:** Auch der zweite Versuch nach rund {cfg['retry_minutes']} "
                "Minuten scheiterte."
            )
    if cls == "C":
        lines += [
            f"**Seit:** {_zurich(since)} (Zürcher Zeit)",
            f"**Zuletzt:** {_zurich(run.now)}, [Lauf {run.run_id}]({run.url})",
            f"**Nächste Aktion:** {reason['action']}",
        ]
    else:
        lines += [
            f"**Seit:** {_zurich(since)} (Zürcher Zeit)",
            f"**Zuletzt:** {_zurich(run.now)}, [Lauf {run.run_id}]({run.url}); "
            f"Fehlläufe bisher: {state['count']}",
            f"**Nächste Aktion:** {reason['action']}",
        ]
    if obs.details and not hint_details:
        lines += ["", "Einzelheiten:", *[f"- {d}" for d in obs.details]]
    lines += [
        "",
        (
            f"Dieser Hinweis kommt einmal und ohne weitere Kommentare; {reason['closing']}"
            if cls == "C"
            else "Diese Meldung pflegt der Workflow selbst (docs/betrieb.md, «Fehlerklassen und "
            "Störungen»): Weitere Läufe derselben Ursache ergänzen sie, der erste grüne Lauf "
            "dieses Bereichs schliesst sie."
        ),
        f"<!-- stoerung {json.dumps(state, ensure_ascii=False, sort_keys=True)} -->",
    ]
    return "\n".join(lines)


def _mine(issues: list[dict]) -> list[tuple[dict, dict]]:
    out = []
    for issue in issues:
        if issue.get("pull_request"):
            continue
        data = marker(issue.get("body"))
        if data:
            out.append((issue, data))
    return sorted(out, key=lambda x: int(x[0]["number"]))


def report(cfg: dict, api, observations: list[Observation], run: Run) -> list[str]:
    """Issues zu den Bereichen nachführen. Gibt Zeilen für die Zusammenfassung zurück."""
    label = cfg["label"]["name"]
    lines: list[str] = []
    active = [o for o in observations if o.state != "skip"]
    if not active:
        return ["Keine Bereiche mit Ergebnis in diesem Lauf."]
    issues = _mine(api.open_issues(label))
    label_ready = False
    min_gap = timedelta(hours=float(cfg.get("comment_min_hours", 0)))

    for obs in active:
        title = cfg["scopes"].get(obs.scope, {}).get("title", obs.scope)
        if obs.state == "pause":
            then = (
                f"Nachversuch nach {_zurich(_time(obs.wait_until))} geplant"
                if obs.wait_until and obs.no_retry == ""
                else f"kein Nachversuch ({obs.no_retry or 'nächster fester Termin'})"
            )
            what = obs.label or "Metanet meldet eine Störung"
            lines.append(f"{title}: verschoben, {what}; {then}.")
            if not long_pause(cfg, obs, run.now):
                continue
            # Länger als pause_issue_hours: als Störung (Klasse B) melden, unten wie fail
        if obs.state == "ok":
            for issue, data in issues:
                if data["key"].split(":")[0] != obs.scope or issue.get("state") == "closed":
                    continue
                since = _time(data.get("since"))
                if data["key"].endswith(":C"):
                    text = (
                        f"Erledigt: Laut [Lauf {run.run_id}]({run.url}) ({_zurich(run.now)}) "
                        f"gilt «{title}» nicht mehr."
                    )
                else:
                    text = (
                        f"Behoben: [Lauf {run.run_id}]({run.url}) ist für «{title}» grün "
                        f"({_zurich(run.now)})."
                        + (f" Gestört seit {_zurich(since)}" if since else "")
                        + f", {data.get('count', 1)} Fehlläufe."
                    )
                api.comment(issue["number"], text)
                api.update_issue(issue["number"], state="closed", state_reason="completed")
                issue["state"] = "closed"
                lines.append(f"{title}: grün, Störung #{issue['number']} geschlossen.")
            continue

        key = obs.key(cfg)
        found = [(i, d) for i, d in issues if d["key"] == key and i.get("state") != "closed"]
        if not found and obs.state == "retry":
            lines.append(f"{title}: erster Fehlversuch (Klasse B), Nachversuch geplant.")
            continue
        if not found:
            if not label_ready:
                api.ensure_label(label, cfg["label"]["color"], cfg["label"]["description"])
                label_ready = True
            state = {
                "key": key,
                "since": run.now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "count": 1,
                "last_run": run.run_id,
                "commented": run.now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "digest": _digest(obs),
            }
            reason_text = cfg["reasons"][obs.reason]["text"]
            head = "Hinweis" if obs.state == "hint" else "Störung"
            number = api.create_issue(
                issue_title(cfg, obs, title), render_body(cfg, state, obs, run), [label]
            )
            lines.append(f"{title}: {head} #{number} geöffnet ({reason_text}).")
            # Zwei Läufe gleichzeitig: das ältere Issue gilt, das neuere wird geschlossen.
            twins = [
                (i, d)
                for i, d in _mine(api.open_issues(label))
                if d["key"] == key and i.get("state") != "closed"
            ]
            if len(twins) > 1 and int(twins[0][0]["number"]) != int(number):
                api.comment(number, f"Doppelt, siehe #{twins[0][0]['number']}.")
                api.update_issue(number, state="closed", state_reason="not_planned")
                lines.append(f"{title}: doppelt, #{number} geschlossen.")
                number = twins[0][0]["number"]
            issues.append(({"number": number, "state": "open"}, state))
            continue

        issue, data = found[0]
        if obs.state == "hint":
            # Hinweis: einmal, ohne Kommentare (keine Mails); Text nur bei neuen Terminen
            if data.get("digest") != _digest(obs):
                state = {**data, "last_run": run.run_id, "digest": _digest(obs)}
                api.update_issue(
                    issue["number"],
                    title=issue_title(cfg, obs, title),
                    body=render_body(cfg, state, obs, run),
                )
                issues = [x if x[0] is not issue else (issue, state) for x in issues]
                lines.append(f"{title}: Hinweis #{issue['number']} nachgeführt (ohne Kommentar).")
            else:
                lines.append(f"{title}: Hinweis #{issue['number']} offen, unverändert.")
            continue
        if data.get("last_run") == run.run_id:
            lines.append(f"{title}: Störung #{issue['number']} in diesem Lauf schon nachgeführt.")
            continue
        state = dict(data)
        state["count"] = int(data.get("count") or 1) + 1
        state["last_run"] = run.run_id
        last = _time(data.get("commented"))
        changed = data.get("digest") != _digest(obs)
        state["digest"] = _digest(obs)
        if changed or last is None or run.now - last >= min_gap:
            note = {
                "retry": " Erster Fehlversuch dieses Laufs; ein zweiter Versuch folgt von selbst.",
                "pause": " Der Lauf ist weiter verschoben (Statusseite von Metanet).",
            }.get(obs.state, "")
            what = cfg["reasons"][obs.reason]["text"] + (f" ({obs.label})" if obs.label else "")
            api.comment(
                issue["number"],
                f"Erneut in [Lauf {run.run_id}]({run.url}) ({_zurich(run.now)}): {what}. "
                f"Fehlläufe bisher: {state['count']}.{note}",
            )
            state["commented"] = run.now.strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(f"{title}: Störung #{issue['number']} kommentiert.")
        else:
            lines.append(f"{title}: Störung #{issue['number']} nachgeführt (ohne Kommentar).")
        api.update_issue(issue["number"], body=render_body(cfg, state, obs, run))
        issue_state = (issue, state)
        issues = [x if x[0] is not issue else issue_state for x in issues]
    return lines


def schedule_retries(
    cfg: dict, api, observations: list[Observation], run: Run, caller_inputs: dict | None
) -> list[str]:
    """Nachversuche starten: ein Lauf pro Ziel und Eingabesatz (merge_retries). Ohne
    Nachversuch wird der Bereich fail, mit Grund (no_retry) für das Issue."""
    lines: list[str] = []
    groups: dict[str, list[tuple[Observation, dict[str, str]]]] = {}

    def title(obs: Observation) -> str:
        return cfg["scopes"].get(obs.scope, {}).get("title", obs.scope)

    def give_up(obs: Observation, why: str) -> None:
        obs.state, obs.no_retry = "fail", why
        lines.append(f"{title(obs)}: kein Nachversuch ({why}), als Störung gemeldet.")

    for obs in observations:
        if obs.state == "pause":
            # Verschoben wegen Metanet: nie ein Issue; Nachversuch nur mit wait_until
            target = cfg["scopes"].get(obs.scope, {}).get("retry")
            if not obs.wait_until or not target or run.attempt >= 2:
                obs.no_retry = obs.no_retry or "nächster fester Termin"
                continue
            inputs, why = retry_inputs(cfg, run.workflow, target, caller_inputs, {})
            if inputs is None:
                obs.no_retry = why
                continue
            groups.setdefault(target, []).append((obs, inputs))
            continue
        if obs.state != "retry":
            continue
        target = cfg["scopes"].get(obs.scope, {}).get("retry")
        if not target:
            give_up(obs, "Bereich ohne Nachversuch")
            continue
        if run.attempt >= 2:
            give_up(obs, "schon der zweite Versuch")
            continue
        inputs, why = retry_inputs(cfg, run.workflow, target, caller_inputs, obs.retry_inputs)
        if inputs is None:
            give_up(obs, why)
            continue
        groups.setdefault(target, []).append((obs, inputs))

    for target, items in groups.items():
        for inputs, members in merge_retries(cfg, target, items):
            wait = max((o.wait_until for o in members), default="")
            body = {
                "workflow": target,
                "eingaben": json.dumps(inputs, sort_keys=True),
                "failed_run": str(run.run_id),
            }
            if wait:
                body["warten_bis"] = wait
            try:
                api.dispatch("nachversuch.yml", "main", body)
            except ApiError as error:
                for obs in members:
                    if obs.state == "pause":
                        obs.no_retry = "Start des Nachversuchs gescheitert; nächster fester Termin"
                        lines.append(f"{title(obs)}: Nachversuch nicht gestartet ({error}).")
                    else:
                        give_up(obs, f"Start gescheitert, {error}")
                continue
            shown = ", ".join(f"{k}={v}" for k, v in sorted(inputs.items()) if v)
            when = (
                f"nach {_zurich(_time(wait))}"
                if wait
                else f"in rund {cfg['retry_minutes']} Minuten"
            )
            for obs in members:
                lines.append(
                    f"{title(obs)}: Nachversuch von {target} {when} geplant (Workflow «Nachversuch»"
                    + (f", {shown}" if shown else "")
                    + ")."
                )
    return lines


def validate_inputs(cfg: dict, workflow: str, text: str) -> dict[str, str]:
    """Eingaben eines Nachversuchs: JSON-Objekt, nur Schlüssel aus keep und set des Ziels."""
    spec = (cfg["workflows"].get(workflow) or {}).get("retry")
    if spec is None:
        raise ValueError(f"{workflow}: kein Ziel eines Nachversuchs")
    allowed = set(spec.get("keep") or []) | set(spec.get("set") or {})
    data = json.loads(text or "{}")
    if not isinstance(data, dict):
        raise ValueError("inputs: kein JSON-Objekt")
    out = {}
    for key, value in data.items():
        if key not in allowed or not INPUT_KEY.match(key):
            raise ValueError(f"inputs: Eingabe {key[:30]!r} nicht erlaubt")
        if not isinstance(value, (str, int, bool)) or len(_text(value)) > 200:
            raise ValueError(f"inputs: Wert von {key} ungültig")
        out[key] = _text(value)
    return out


def wait_seconds(cfg: dict, until: str, now: datetime) -> int:
    """Wartezeit des Nachversuchs: retry_minutes, mit until (Statusseite von Metanet: gemeldetes
    Ende plus Puffer) bis dahin, mindestens 1 Minute, höchstens metanet.max_wait_hours (dazu
    passt timeout-minutes in nachversuch.yml)."""
    default = int(cfg["retry_minutes"]) * 60
    if not until:
        return default
    target = _time(until) if ISO.match(until) else None
    if target is None:  # auch gültiges Muster mit unmöglichem Datum (Review R3)
        raise ValueError("warten_bis: kein Zeitpunkt (YYYY-MM-DDTHH:MM:SSZ)")
    cap = float((cfg.get("metanet") or {}).get("max_wait_hours", 0)) * 3600
    left = (target - now).total_seconds()
    return int(max(60, min(left, cap or default)))


def nachversuch(
    cfg: dict,
    api,
    workflow: str,
    inputs_text: str,
    paused: bool,
    sleep=time.sleep,
    until: str = "",
    now: datetime | None = None,
) -> tuple[int, str]:
    """Warten, dann workflow mit attempt=2 starten. ueberwachung.yml läuft als Job von
    nachversuch.yml (hier nur warten). Exit 1 nur bei ungültigem Auftrag oder Startfehler."""
    try:
        inputs = validate_inputs(cfg, workflow, inputs_text)
        seconds = wait_seconds(cfg, until, now or datetime.now(UTC))
    except ValueError as error:
        return 1, f"::error title=Nachversuch::{error}"
    minutes = round(seconds / 60)
    sleep(seconds)
    if workflow == "ueberwachung.yml":
        return 0, f"Nach {minutes} Minuten: Überwachung läuft als nächster Job (Versuch 2)."
    if workflow == "deploy.yml" and paused:
        return 0, "DEPLOY_PAUSED ist gesetzt: kein Nachversuch der Website."
    inputs["attempt"] = "2"
    try:
        api.dispatch(workflow, "main", inputs)
    except ApiError as error:
        return 1, f"::error title=Nachversuch::{workflow} nicht gestartet ({error})"
    return 0, f"Nach {minutes} Minuten: {workflow} mit attempt=2 gestartet."


# --- GitHub ------------------------------------------------------------------------------------


class GitHub:
    """API mit GITHUB_TOKEN (issues: write, actions: write im Job «Störungen»)."""

    def __init__(self, repo: str, token: str, api_url: str = "https://api.github.com"):
        self.repo, self.token, self.api_url = repo, token, api_url.rstrip("/")

    def _request(self, method: str, path: str, params: dict | None = None, body=None):
        url = f"{self.api_url}/repos/{self.repo}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            raise ApiError(
                f"{method} {path.split('?')[0]}: HTTP {error.code}", error.code
            ) from None
        except (OSError, ValueError) as error:
            raise ApiError(f"{method} {path.split('?')[0]}: {type(error).__name__}") from None
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            raise ApiError(f"{method} {path}: Antwort kein JSON") from None

    def open_issues(self, label: str) -> list[dict]:
        out: list[dict] = []
        for page in range(1, MAX_PAGES + 1):
            data = self._request(
                "GET", "issues", {"state": "open", "labels": label, "per_page": 100, "page": page}
            )
            if not isinstance(data, list) or not data:
                return out
            out += data
        return out

    def ensure_label(self, name: str, color: str, description: str) -> None:
        try:
            self._request("GET", f"labels/{urllib.parse.quote(name)}")
        except ApiError as error:
            if error.status != 404:
                raise
            self._request(
                "POST", "labels", body={"name": name, "color": color, "description": description}
            )

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        data = self._request(
            "POST", "issues", body={"title": title, "body": body, "labels": labels}
        )
        return int(data["number"])

    def comment(self, number: int, body: str) -> None:
        self._request("POST", f"issues/{int(number)}/comments", body={"body": body})

    def update_issue(self, number: int, **fields) -> None:
        self._request("PATCH", f"issues/{int(number)}", body=fields)

    def run_jobs(self, run_id: int, attempt: int | None = None) -> list[dict]:
        """Jobs des letzten Versuchs eines Laufs, mit attempt die eines früheren."""
        path = f"actions/runs/{int(run_id)}" + (f"/attempts/{int(attempt)}" if attempt else "")
        out: list[dict] = []
        for page in range(1, MAX_PAGES + 1):
            data = self._request(
                "GET",
                f"{path}/jobs",
                {"filter": "latest", "per_page": 100, "page": page},
            )
            jobs = data.get("jobs") if isinstance(data, dict) else None
            if not jobs:
                return out
            out += jobs
        return out

    def workflow_runs(self, workflow: str) -> list[dict]:
        """Die neusten 100 Läufe auf main."""
        data = self._request(
            "GET",
            f"actions/workflows/{urllib.parse.quote(workflow)}/runs",
            {"branch": "main", "per_page": 100},
        )
        return list(data.get("workflow_runs") or []) if isinstance(data, dict) else []

    def dispatch(self, workflow: str, ref: str, inputs: dict[str, str]) -> None:
        self._request(
            "POST",
            f"actions/workflows/{urllib.parse.quote(workflow)}/dispatches",
            body={"ref": ref, "inputs": inputs},
        )


def github_from_env() -> GitHub:
    return GitHub(
        os.environ.get("GITHUB_REPOSITORY", ""),
        os.environ.get("GH_TOKEN", ""),
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
