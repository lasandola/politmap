"""Nachkontrolle abgeschlossener Sessionen (M10, Schwachstelle D2, 17.12.2026).

Eine abgeschlossene Session wird im Zeitplan nie neu abgerufen (build nimmt den Snapshot nach
Sessionsende aus dem Cache). Korrigieren die Parlamentsdienste später eine Abstimmung, bliebe
online der alte Stand. `monitor recheck` ruft die abgeschlossenen Sessionen einer Legislatur
neu ab, mit denselben Anfragen wie jeder Abruf, aber in einen eigenen Ordner (nie in data/raw
und nie in den Vergleichsstand), und vergleicht mit dem Vergleichsstand (Rohdaten des letzten
Release oder Cache). Er meldet nur: kein Export, kein Release, kein Cache. Die Übernahme ist
ein eigener, bewusster Schritt (docs/architektur.md, «Nachkontrolle»).

Verglichen wird pro Session, nur aus den Rohdaten, ohne Werte im Bericht:
- votes: Kennungen der Abstimmungen der Session (wie parl_ws.snapshot_vote_ids), neue und
  entfallene; pro gemeinsamer Abstimmung die geänderten Felder je Sprache (de, fr, it).
- ballots: Einzelstimmen pro Abstimmung, über die Kennung des Ratsmitglieds zugeordnet. Nur
  Anzahlen (anders, neu, entfallen), die geänderten Felder und die Wechsel der Stimmcodes
  («+>-»), nie Kennungen oder Namen von Ratsmitgliedern.
- businesses: Geschäfte der Session (businesses/<id>_<lang>.json), neue, entfallene, geänderte
  Felder je Sprache.
- session, topics: Sessionsangaben und Sachbereiche, geänderte Felder je Sprache.
Nicht verglichen: groupnames_* (Einzelstimmen der ersten Abstimmung in fr und it, nur für die
Fraktionsnamen) und Seitenangaben der Schnittstelle (page).
"""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .councils import Council
from .sources.parl_ws import LANGS, snapshot_vote_ids

ZURICH = ZoneInfo("Europe/Zurich")
CATEGORIES = ("votes", "ballots", "businesses", "session", "topics")
LABELS = {
    "votes": "Abstimmungen",
    "ballots": "Einzelstimmen",
    "businesses": "Geschäfte",
    "session": "Sessionsangaben",
    "topics": "Sachbereiche",
}


def today() -> date:
    return datetime.now(ZURICH).date()


# --- Einstellungen (config/schedule.yaml, Block recheck) -------------------------------------


@dataclass(frozen=True)
class Settings:
    min_days_since_end: int
    max_days_since_end: int | None
    ignore_fields: dict[str, tuple[str, ...]]
    exit_on: tuple[str, ...]

    def ignored(self, category: str) -> tuple[str, ...]:
        return self.ignore_fields.get("all", ()) + self.ignore_fields.get(category, ())

    def record(self) -> dict:
        return {
            "minDaysSinceEnd": self.min_days_since_end,
            "maxDaysSinceEnd": self.max_days_since_end,
            "ignoreFields": {k: list(v) for k, v in sorted(self.ignore_fields.items())},
            "exitOn": list(self.exit_on),
        }


def settings(schedule: dict) -> Settings:
    """Block recheck aus config/schedule.yaml; ungültig = ValueError."""
    block = schedule.get("recheck")
    if not isinstance(block, dict):
        raise ValueError("schedule.yaml: Block recheck fehlt")
    low, high = block.get("min_days_since_end"), block.get("max_days_since_end")
    if not isinstance(low, int) or isinstance(low, bool) or low < 1:
        raise ValueError("recheck.min_days_since_end: ganze Zahl >= 1")
    if high is not None and (not isinstance(high, int) or isinstance(high, bool) or high < low):
        raise ValueError("recheck.max_days_since_end: null oder ganze Zahl >= min_days_since_end")
    ignore = block.get("ignore_fields") or {}
    if not isinstance(ignore, dict) or not set(ignore) <= {"all", *CATEGORIES}:
        raise ValueError(f"recheck.ignore_fields: Schlüssel nur all, {', '.join(CATEGORIES)}")
    for paths in ignore.values():
        if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
            raise ValueError("recheck.ignore_fields: Listen von Feldpfaden")
    exit_on = block.get("exit_on")
    if not isinstance(exit_on, list) or not set(exit_on) <= set(CATEGORIES):
        raise ValueError(f"recheck.exit_on: Liste aus {', '.join(CATEGORIES)}")
    return Settings(
        min_days_since_end=low,
        max_days_since_end=high,
        ignore_fields={k: tuple(v) for k, v in ignore.items()},
        exit_on=tuple(c for c in CATEGORIES if c in exit_on),
    )


# --- Auswahl der Sessionen --------------------------------------------------------------------


def _end(session: dict) -> date:
    return date.fromisoformat(str(session["end"])[:10])


def select_sessions(
    sessions: list[dict],
    council: Council,
    legislature: int,
    day: date,
    cfg: Settings,
    only: list[int] | None = None,
) -> list[dict]:
    """Abgeschlossene Sessionen der Legislatur mit vollständigen Namenslisten, nach Beginn.

    Abgeschlossen: letzter Tag mindestens min_days_since_end Tage vor `day`. Ohne `only` gilt
    dazu das Fenster max_days_since_end. `only` (--sessions) ersetzt das Fenster; jede Session
    daraus muss abgeschlossen sein und zur Legislatur gehören, sonst ValueError.
    """
    closed = [
        s
        for s in sessions
        if s["legislature"] == legislature
        and s["id"] >= council.first_complete_session
        and (day - _end(s)).days >= cfg.min_days_since_end
    ]
    if only:
        known = {int(s["id"]) for s in closed}
        if missing := sorted(set(only) - known):
            raise ValueError(
                f"Sessionen {missing} nicht abgeschlossen oder nicht in Legislatur {legislature} "
                f"({council.code})"
            )
        picked = [s for s in closed if int(s["id"]) in set(only)]
    else:
        high = cfg.max_days_since_end
        picked = [s for s in closed if high is None or (day - _end(s)).days <= high]
    return sorted(picked, key=lambda s: (str(s["start"]), int(s["id"])))


# --- Snapshots lesen --------------------------------------------------------------------------


def _payload(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))["payload"]


def _member_key(ballot: dict) -> str:
    """Zuordnung einer Einzelstimme: Ratsmitglied, sonst der Eintrag selbst. Nie im Bericht."""
    member = ballot.get("assemblyMember") or {}
    if member.get("id") is not None:
        return f"m{member['id']}"
    return f"v{ballot.get('id')}"


@dataclass
class Snapshot:
    """Was die Nachkontrolle aus einem Snapshot vergleicht (leer = kein Snapshot)."""

    name: str | None = None
    downloaded_at: str | None = None
    vote_ids: list[int] = field(default_factory=list)
    session: dict[str, dict] = field(default_factory=dict)  # Sprache -> Session
    votes: dict[str, dict[int, dict]] = field(default_factory=dict)  # Sprache -> id -> Abst.
    ballots: dict[int, dict[str, dict]] = field(default_factory=dict)  # id -> Mitglied -> Stimme
    businesses: dict[int, dict[str, dict]] = field(default_factory=dict)  # id -> Sprache -> G.
    topics: dict[str, dict[str, dict]] = field(default_factory=dict)  # Sprache -> key -> Sb.


def load_snapshot(council: Council, folder: Path) -> Snapshot:
    """Liest einen Snapshot (Ordner <Zeitstempel> einer Session) für den Vergleich."""
    env = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    snap = Snapshot(name=folder.name, downloaded_at=env.get("downloaded_at"))
    snap.session["de"] = env["payload"]
    for lang in LANGS[1:]:
        path = folder / f"session_{lang}.json"
        if path.exists():
            snap.session[lang] = _payload(path)
    snap.vote_ids = snapshot_vote_ids(council, folder)
    wanted = set(snap.vote_ids)
    for lang in LANGS:
        snap.votes[lang] = {
            v["id"]: v
            for f in sorted(folder.glob(f"votes_{lang}_p*.json"))
            for v in _payload(f)["content"]
            if v["id"] in wanted
        }
    for vid in snap.vote_ids:
        snap.ballots[vid] = {
            _member_key(b): b
            for f in sorted((folder / "votings").glob(f"{vid}_p*.json"))
            for b in _payload(f)["content"]
        }
    for f in sorted((folder / "businesses").glob("*_*.json")):
        bid, lang = f.stem.rsplit("_", 1)
        if bid.isdigit():
            snap.businesses.setdefault(int(bid), {})[lang] = _payload(f)
    for lang in LANGS:
        path = folder / f"topics_{lang}.json"
        if path.exists():
            snap.topics[lang] = {str(t.get("key")): t for t in _payload(path)["content"]}
    return snap


def latest_snapshot(baseline: Path, council: Council, session_id: int) -> Path | None:
    """Neuster Snapshot einer Session im Vergleichsstand (<rat>/session_<id>/<Zeitstempel>)."""
    folder = baseline / council.slug / f"session_{session_id}"
    snaps = sorted(p for p in folder.glob("*") if (p / "session.json").is_file())
    return snaps[-1] if snaps else None


# --- Vergleich --------------------------------------------------------------------------------


def _ignored(path: str, ignore: tuple[str, ...]) -> bool:
    plain = path.replace("[]", "")
    return any(plain == p or plain.endswith("." + p) for p in ignore)


def diff_paths(a, b, ignore: tuple[str, ...] = (), path: str = "") -> set[str]:
    """Feldpfade, in denen sich a und b unterscheiden (Punkte, «[]» für Listenelemente).

    Objekte werden Schlüssel für Schlüssel verglichen, Listen gleicher Länge Element für
    Element, sonst als Ganzes. Ein fehlender Schlüssel zählt als Unterschied. Pfade aus
    `ignore` (auch als Endstück nach einem Punkt) zählen nie. Gleich = leere Menge.
    """
    if path and _ignored(path, ignore):
        return set()
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for key in sorted(set(a) | set(b), key=str):
            sub = f"{path}.{key}" if path else str(key)
            if key in a and key in b:
                out |= diff_paths(a[key], b[key], ignore, sub)
            elif not _ignored(sub, ignore):
                out.add(sub)
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = set()
        for x, y in zip(a, b, strict=True):
            out |= diff_paths(x, y, ignore, f"{path}[]")
        return out
    return set() if a == b else {path or "."}


def _by_lang(old: dict[str, object], new: dict[str, object], ignore) -> dict[str, list[str]]:
    """Geänderte Felder -> Sprachen. Fehlt eine Sprache auf einer Seite: Pfad «.»."""
    fields: dict[str, set[str]] = {}
    for lang in LANGS:
        a, b = old.get(lang), new.get(lang)
        if a is None and b is None:
            continue
        paths = {"."} if a is None or b is None else diff_paths(a, b, ignore)
        for p in paths:
            fields.setdefault(p, set()).add(lang)
    return {p: [x for x in LANGS if x in langs] for p, langs in sorted(fields.items())}


def _token(ballot: dict) -> str:
    return str((ballot.get("decision") or {}).get("token"))


def compare_ballots(old: dict[str, dict], new: dict[str, dict], ignore) -> dict:
    """Einzelstimmen einer Abstimmung: Anzahlen, Felder, Wechsel der Stimmcodes, ohne Personen."""
    common = sorted(set(old) & set(new))
    fields: set[str] = set()
    decisions: Counter[str] = Counter()
    changed = 0
    for key in common:
        paths = diff_paths(old[key], new[key], ignore)
        if paths:
            changed += 1
            fields |= paths
            if _token(old[key]) != _token(new[key]):
                decisions[f"{_token(old[key])}>{_token(new[key])}"] += 1
    return {
        "changed": changed,
        "added": len(set(new) - set(old)),
        "removed": len(set(old) - set(new)),
        "fields": sorted(fields),
        "decisions": dict(sorted(decisions.items())),
    }


def compare_snapshots(old: Snapshot, new: Snapshot, cfg: Settings) -> dict:
    """Unterschiede zweier Snapshots einer Session, deterministisch (alles sortiert)."""
    old_ids, new_ids = set(old.vote_ids), set(new.vote_ids)
    vote_ignore, ballot_ignore = cfg.ignored("votes"), cfg.ignored("ballots")
    changed_votes = []
    ballots_total = 0
    for vid in sorted(old_ids & new_ids):
        fields = _by_lang(
            {lang: old.votes.get(lang, {}).get(vid) for lang in LANGS},
            {lang: new.votes.get(lang, {}).get(vid) for lang in LANGS},
            vote_ignore,
        )
        ballots = compare_ballots(old.ballots.get(vid, {}), new.ballots.get(vid, {}), ballot_ignore)
        n_ballots = ballots["changed"] + ballots["added"] + ballots["removed"]
        ballots_total += n_ballots
        if fields or n_ballots:
            entry: dict = {"id": vid}
            if fields:
                entry["fields"] = fields
            if n_ballots:
                entry["ballots"] = ballots
            changed_votes.append(entry)
    votes = {
        "compared": len(old_ids & new_ids),
        "added": sorted(new_ids - old_ids),
        "removed": sorted(old_ids - new_ids),
        "changed": changed_votes,
    }
    biz_ignore = cfg.ignored("businesses")
    biz_changed = []
    for bid in sorted(set(old.businesses) & set(new.businesses)):
        fields = _by_lang(old.businesses[bid], new.businesses[bid], biz_ignore)
        if fields:
            biz_changed.append({"id": bid, "fields": fields})
    businesses = {
        "added": sorted(set(new.businesses) - set(old.businesses)),
        "removed": sorted(set(old.businesses) - set(new.businesses)),
        "changed": biz_changed,
    }
    session = {"fields": _by_lang(old.session, new.session, cfg.ignored("session"))}
    topics = {"fields": _by_lang(old.topics, new.topics, cfg.ignored("topics"))}
    totals = {
        "votes": len(votes["added"])
        + len(votes["removed"])
        + sum(1 for v in changed_votes if "fields" in v),
        "ballots": ballots_total,
        "businesses": len(businesses["added"]) + len(businesses["removed"]) + len(biz_changed),
        "session": len(session["fields"]),
        "topics": len(topics["fields"]),
    }
    return {
        "totals": totals,
        "votes": votes,
        "businesses": businesses,
        "session": session,
        "topics": topics,
    }


# --- Lauf -------------------------------------------------------------------------------------


def _after_end(downloaded_at: str | None, session: dict) -> bool | None:
    if not downloaded_at:
        return None
    return datetime.fromisoformat(downloaded_at).astimezone(ZURICH).date() > _end(session)


def _validate(council: Council, folder: Path) -> str:
    """Würde der neue Snapshot die Prüfung des Abrufs bestehen (Einzelstimmen = Resultat)?"""
    from .transform import parl_ws as transform

    try:
        transform.load_session(folder, council)
    except transform.NoVotes:
        return "ok"
    except Exception as e:  # nur Hinweis im Bericht, die Übernahme prüft ohnehin
        first = (str(e).splitlines() or [""])[0]
        return f"{type(e).__name__}: {first[:300]}"
    return "ok"


def check_session(
    council: Council, session: dict, fresh: Path | None, baseline: Path, cfg: Settings
) -> dict:
    """Ein Session-Eintrag des Berichts. fresh: neuer Snapshot, None ohne Abstimmungen."""
    base_folder = latest_snapshot(baseline, council, int(session["id"]))
    old = load_snapshot(council, base_folder) if base_folder else Snapshot()
    new = load_snapshot(council, fresh) if fresh else Snapshot()
    entry: dict = {
        "id": int(session["id"]),
        "name": session["name"],
        "end": str(session["end"])[:10],
        "baseline": old.name,
        "baselineAfterEnd": _after_end(old.downloaded_at, session),
        "recheck": new.name,
        "validation": _validate(council, fresh) if fresh else None,
    }
    return entry | compare_snapshots(old, new, cfg)


def _different(totals: dict, cfg: Settings) -> bool:
    return any(totals.get(c, 0) for c in cfg.exit_on)


def finish(
    council: Council,
    legislature: int,
    entries: list[dict],
    cfg: Settings,
    schedule_version: str,
    baseline: Path,
    out: Path,
    error: str | None = None,
) -> dict:
    """Ganzer Bericht. differences: Unterschied in einer Art aus exit_on."""
    totals = {c: sum(e.get("totals", {}).get(c, 0) for e in entries) for c in CATEGORIES}
    errors = sum(1 for e in entries if "error" in e) + (error is not None)
    report = {
        "council": council.slug,
        "legislature": legislature,
        "checkedAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scheduleVersion": schedule_version,
        "settings": cfg.record(),
        "baseline": str(baseline),
        "recheck": str(out),
        "sessions": entries,
        "totals": totals,
        "differences": _different(totals, cfg),
        "errors": errors,
    }
    if error is not None:
        report["error"] = error
    return report


def exit_code(report: dict) -> int:
    """2 bei Abruf- oder Lesefehler, sonst 1 mit Unterschied, 0 ohne."""
    if report["errors"]:
        return 2
    return 1 if report["differences"] else 0


# --- Ausgabe ohne Personenangaben -------------------------------------------------------------


def _fields_text(fields: dict[str, list[str]]) -> str:
    return ", ".join(f"{p} [{' '.join(langs)}]" for p, langs in fields.items())


def session_line(council: Council, entry: dict) -> str:
    head = f"{council.slug} {entry['name']} ({entry['id']})"
    if "error" in entry:
        return f"{head}: Fehler: {entry['error']}"
    if entry["baseline"] is None and entry["recheck"] is None:
        return f"{head}: keine Abstimmungen, weder im Vergleichsstand noch neu"
    t = entry["totals"]
    parts = []
    v = entry["votes"]
    if v["added"] or v["removed"]:
        parts.append(f"{len(v['added'])} neue, {len(v['removed'])} entfallene Abstimmungen")
    n_fields = sum(1 for x in v["changed"] if "fields" in x)
    if n_fields:
        parts.append(f"{n_fields} Abstimmungen mit geänderten Angaben")
    if t["ballots"]:
        n = sum(1 for x in v["changed"] if "ballots" in x)
        parts.append(f"{t['ballots']} Einzelstimmen anders in {n} Abstimmungen")
    if t["businesses"]:
        parts.append(f"{t['businesses']} Geschäfte geändert, neu oder entfallen")
    for key in ("session", "topics"):
        if t[key]:
            parts.append(f"{LABELS[key]}: {_fields_text(entry[key]['fields'])}")
    if entry["baseline"] is None:
        parts.insert(0, "kein Snapshot im Vergleichsstand")
    if not parts:
        return f"{head}: keine Unterschiede ({v['compared']} Abstimmungen)"
    return f"{head}: " + "; ".join(parts)


def detail_lines(entry: dict) -> list[str]:
    """Abstimmungen und Geschäfte mit Unterschied: Kennungen, Felder und Anzahlen."""
    lines = []
    for v in entry.get("votes", {}).get("changed", []):
        parts = []
        if "fields" in v:
            parts.append("Felder " + _fields_text(v["fields"]))
        if b := v.get("ballots"):
            moved = ", ".join(f"{k} {n}" for k, n in b["decisions"].items())
            parts.append(
                f"Einzelstimmen {b['changed']} anders, {b['added']} neu, {b['removed']} entfallen"
                + (f" (Stimmcodes {moved})" if moved else "")
                + (f", Felder {', '.join(b['fields'])}" if b["fields"] else "")
            )
        lines.append(f"  Abstimmung {v['id']}: " + "; ".join(parts))
    biz = entry.get("businesses", {})
    for b in biz.get("changed", []):
        lines.append(f"  Geschäft {b['id']}: Felder {_fields_text(b['fields'])}")
    for key, label in (("added", "neu"), ("removed", "entfallen")):
        if biz.get(key):
            lines.append(f"  Geschäfte {label}: {', '.join(str(i) for i in biz[key])}")
    return lines


def summary_markdown(council: Council, report: dict) -> str:
    """Zusammenfassung für den Lauf (GITHUB_STEP_SUMMARY), ohne Namen von Ratsmitgliedern."""
    t = report["totals"]
    head = (
        f"### Nachkontrolle {council.code}, Legislatur {report['legislature']}\n\n"
        f"{len(report['sessions'])} Sessionen neu abgerufen und verglichen. "
        + ("**Unterschiede gefunden.**" if report["differences"] else "Keine Unterschiede.")
        + (f" **Fehler: {report['errors']}.**" if report["errors"] else "")
        + "\n\n"
    )
    rows = [
        "| Session | Vergleichsstand | Abstimmungen | Einzelstimmen | Geschäfte | Weitere |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for e in report["sessions"]:
        if "error" in e:
            rows.append(f"| {e['name']} ({e['id']}) | – | Fehler: {e['error']} | | | |")
            continue
        s = e["totals"]
        other = ", ".join(LABELS[k] for k in ("session", "topics") if s[k]) or "–"
        rows.append(
            f"| {e['name']} ({e['id']}) | {e['baseline'] or 'fehlt'} | {s['votes']} | "
            f"{s['ballots']} | {s['businesses']} | {other} |"
        )
    details = []
    for e in report["sessions"]:
        if lines := detail_lines(e):
            details += [f"{e['name']} ({e['id']}):", *lines]
    body = "\n".join(rows) + "\n"
    if details:
        body += "\n```\n" + "\n".join(details) + "\n```\n"
    totals = ", ".join(f"{LABELS[c]} {t[c]}" for c in CATEGORIES)
    return head + body + f"\nSumme: {totals}. Exit-Code {exit_code(report)}.\n"
