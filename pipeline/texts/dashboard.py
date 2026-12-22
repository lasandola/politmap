"""Daten für das Dashboard KI-Texte der Redaktion (docs/texte.md, «Dashboard-Daten»).

`python -m pipeline.texts dashboard --export <Ordner> --out <Datei> [--raw <Rohdaten>]` liest
content/businesses/, die Exporte der Sessionen (<rat>-<session>.json) und auf Wunsch die
Rohdaten. Es schreibt eine JSON-Datei, die nur hinter dem Login der Redaktion liegt: Sie
enthält alle Sätze, auch gesperrte, damit man sie bearbeiten kann.
Kein Sprachmodell, keine Kennzahl. Ausgang pro Textart und Sprache aus release_state, wie im
Export. Von Hand übersteuerte harte Regeln (seit 0.19.0) stehen pro Textart und Sprache unter
kinds[K].overridden, ein übersteuerter Befund hat overridden true und behält hard. Die Regeln
unter review.not_overridable stehen oben unter notOverridable und gelten nie als übersteuert.
Namen von Ratsmitgliedern sperren seit 0.22.0 nicht mehr (person_name ist ein Hinweis); das Feld
kinds[K].fullName (bis 0.21.0) entfällt.
Seit 0.19.4 nennt kinds[K].handLanguages die gültig von Hand freigegebenen Sprachen
(checks.hand_languages) und kinds[K].translateDue die Sprachen, die ein Lauf mit
--translate K jetzt neu übersetzen würde (checks.translate_due, dieselbe Regel wie der Lauf).

Seit 0.20.1 schreibt --sources <Ordner> (nur mit --raw) zusätzlich den amtlichen Text zum
Markieren von Belegen: pro Session <session>.json mit generatedAt, fieldLabels und businesses
(ID -> Feld -> Text aus source.fields["de"], wie ihn quote_not_found prüft). Nur Geschäfte mit
Datei, jedes einmal in seiner neusten Session (max(sessions) des Eintrags), Felder in der Folge
title und source.fields, leere weg. Die Quellen lädt build ohnehin (load_sources), einmal.

Mit --details <Ordner> (M9.15) teilt split die Daten: Die Datei --out ist nur noch die Übersicht
(alles für Liste, Filter und Zählung, unter overview statt businesses), die ganzen Einträge liegen
pro Session in <session>.json, jedes Geschäft einmal in seiner neusten Session. Das Dashboard
lädt eine Session erst, wenn ein Geschäft daraus offen ist. Ohne --details bleibt alles in --out.
"""

import json
import re
import subprocess
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ..paths import ROOT
from . import store
from .checks import (
    BLOCKED,
    HAND,
    MISSING,
    REJECTED,
    RELEASED,
    TRANSLATION_STALE,
    KindRelease,
    ai_findings_as_rules,
    facts_error_count,
    finding_overridden,
    hand_languages,
    hand_overrides,
    release_state,
    translate_due,
)
from .settings import TEXT_KINDS, TextSettings
from .source import (
    BUSINESS_URL,
    BusinessSource,
    business_ids,
    find_snapshots,
    load_sources,
    snapshot_session,
)

STATES = {
    RELEASED: "freigegeben",
    HAND: "hand",
    BLOCKED: "gesperrt",
    MISSING: "fehlt",
    REJECTED: "abgelehnt",
}
# Felder eines Eintrags, die nur in der Datei seiner Session stehen (split); Liste, Filter und
# Zählung im Dashboard kommen ohne sie aus (web/src/editor/kiModel.ts)
DETAIL_FIELDS = ("texts", "facts", "findings", "history", "previous")
# Reihenfolge im Dashboard: zuerst, was Arbeit braucht
ORDER = {"nichts": 0, "ohne": 1, "quelle": 2, "abgelehnt": 3, "teil": 4, "ganz": 5, "offen": 6}
EXPORT_FILE = re.compile(r"(nr|sr)-(\d{4})\.json")
HISTORY = {
    "approved": "freigegeben",
    "edited": "bearbeitet",
    "rejected": "abgelehnt",
    "reset": "Eingriff aufgehoben",
    "regenerated": "von Grund auf neu geschrieben",
    "translated": "neu übersetzt",
    "hand_text": "von Hand geschrieben",
}


@dataclass
class Catalog:
    """Sessionen der gewählten Legislaturen und ihre Geschäfte, aus Export und Rohdaten."""

    sessions: dict[int, str] = field(default_factory=dict)
    members: dict[int, set[int]] = field(default_factory=dict)
    info: dict[int, dict] = field(default_factory=dict)  # number, title, url
    # online: Textarten mit Text im Export der neusten Session des Geschäfts
    online: dict[int, tuple[int, set[str]]] = field(default_factory=dict)


def _legislature_of(session: int) -> int:
    return session // 100


def read_exports(folder: Path, legislatures: Collection[int] | None, catalog: Catalog) -> None:
    """Sessionen, Geschäfte, Titel und was online ist, aus den Exporten <rat>-<session>.json.
    Nur Sessionen der Legislaturen (None: alle); andere Dateien werden nicht gelesen."""
    files = sorted(
        (int(m.group(2)), m.group(1), p)
        for p in folder.glob("*.json")
        if (m := EXPORT_FILE.fullmatch(p.name))
    )
    for session, _, path in files:
        if legislatures is not None and _legislature_of(session) not in legislatures:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        name = (report.get("title") or {}).get("de")
        if name:
            catalog.sessions.setdefault(session, name)
        for key, b in (report.get("businesses") or {}).items():
            bid = int(key)
            catalog.members.setdefault(bid, set()).add(session)
            info = catalog.info.setdefault(bid, {})
            info.setdefault("number", b.get("number"))
            info.setdefault("title", (b.get("title") or {}).get("de"))
            info.setdefault("url", (b.get("urls") or {}).get("curiaVista"))
            texts = b.get("texts")
            shown = (
                {
                    k
                    for k in TEXT_KINDS
                    if k not in ((texts.get("checks") or {}).get("withheld") or [])
                }
                if texts
                else set()
            )
            seen, before = catalog.online.get(bid, (0, set()))
            if session > seen:
                catalog.online[bid] = (session, shown)
            elif session == seen:
                catalog.online[bid] = (session, before | shown)


def _session_name(folder: Path) -> tuple[str | None, int | None]:
    path = folder / "session.json"
    if not path.is_file():
        return None, None
    payload = json.loads(path.read_text(encoding="utf-8")).get("payload")
    payload = payload[0] if isinstance(payload, list) and payload else payload
    if not isinstance(payload, dict):
        return None, None
    return payload.get("name"), payload.get("legislature")


def read_raw(snapshots: list[Path], legislatures: Collection[int] | None, catalog: Catalog) -> None:
    """Sessionen und Geschäfte aus den Rohdaten (Geschäfte mit Abstimmungen, beide Räte), nur
    Sessionen der Legislaturen (None: alle)."""
    for folder in snapshots:
        session = snapshot_session(folder)
        if session is None:
            continue
        name, leg = _session_name(folder)
        if legislatures is not None and (leg or _legislature_of(session)) not in legislatures:
            continue
        if name:
            catalog.sessions.setdefault(session, name)
        for bid in business_ids(folder):
            catalog.members.setdefault(bid, set()).add(session)
            info = catalog.info.setdefault(bid, {})
            if info.get("title") is None:
                path = folder / "businesses" / f"{bid}_de.json"
                payload = json.loads(path.read_text(encoding="utf-8")).get("payload") or {}
                info["number"] = info.get("number") or payload.get("number")
                info["title"] = payload.get("title")


def newest_legislature(export: Path | None, snapshots: list[Path]) -> int | None:
    found = [
        _legislature_of(int(m.group(2)))
        for p in (export.glob("*.json") if export else [])
        if (m := EXPORT_FILE.fullmatch(p.name))
    ]
    found += [_legislature_of(s) for f in snapshots if (s := snapshot_session(f)) is not None]
    return max(found) if found else None


def text_legislatures(records: Iterable[dict]) -> set[int]:
    """Legislaturen der Geschäfte mit Datei: die der Session ihres Abrufs (source.snapshot,
    parl_ws/<rat>/session_<id>/<Abruf>), ohne Exporte oder Rohdaten zu lesen."""
    found = set()
    for record in records:
        snapshot = (record.get("source") or {}).get("snapshot")
        if isinstance(snapshot, str) and (s := snapshot_session(Path(snapshot))) is not None:
            found.add(_legislature_of(s))
    return found


def legislatures_for(
    legislature: int | None, newest: int | None, records: Iterable[dict]
) -> list[int] | None:
    """Legislaturen des Dashboards (docs/texte.md, «Dashboard-Daten»): mit --legislature nur
    diese; sonst von der ersten mit einer Datei unter content/businesses/ bis zur neusten in
    Export und Rohdaten, ohne Datei nur die neuste. None ohne Exporte und Rohdaten."""
    if legislature:
        return [legislature]
    if newest is None:
        return None
    first = min(text_legislatures(records), default=newest)
    return list(range(min(first, newest), newest + 1))


def _error_text(error: str | None, settings: TextSettings) -> str | None:
    if not error:
        return None
    n = facts_error_count(error)
    if n is None:
        return error
    key = "too_few_facts_one" if n == 1 else "too_few_facts"
    return settings.review_text("reasons", key).format(n=n, min=settings.raw["facts"]["min"])


def _why(record: dict, kind: str, kr: KindRelease, settings: TextSettings) -> list[str]:
    """Gründe einer Sperre, deutsch: Befunde (review.labels) und weitere Gründe, beide aus
    release_state. Ein Befund ai_check_outdated einer Textart, die keine KI-Prüfung braucht
    (seit 0.19.5), sperrt nicht und fehlt darum; an seiner Stelle steht bei fälliger
    Übersetzung translation_stale mit den Sprachen."""
    texts = record.get("texts") or {}
    base = settings.base_language
    missing = [lang for lang in settings.languages if not (texts.get(lang) or {}).get(kind)]
    translation = bool(missing) and base not in missing
    labels = sorted(
        {
            settings.review_text("labels", x["check"])
            for x in kr.findings
            if not (x["check"] == "missing_text" and (translation or kr.state == MISSING))
        }
    )
    reasons = [
        settings.review_text("reasons", code).format(languages=", ".join(kr.stale))
        if code == TRANSLATION_STALE
        else settings.review_text("reasons", code)
        for code in kr.reasons
    ]
    if translation and kr.state == BLOCKED:
        reasons.append(
            settings.review_text("reasons", "translation_missing").format(
                languages=", ".join(missing)
            )
        )
    return labels + [r for r in reasons if r not in labels]


def _findings(record: dict, settings: TextSettings) -> list[dict]:
    """Befunde fail und warn aus Regeln und KI-Prüfung, mit Bezeichnung, «hard» und
    «overridden» (harter Befund überall, wo er gilt, von Hand übersteuert). Das Detail nennt
    keine Namen (der Hinweis person_name speichert nur «nennt ein Ratsmitglied»); mit
    shortDetail (ai_unclear, seit 0.20.4) steht dieser kurze Text statt der Begründung."""
    checks = record.get("checks") or {}
    out = []
    for source, items in (
        ("regel", checks.get("rules") or []),
        ("ki", ai_findings_as_rules(record, settings)),
    ):
        for x in items:
            level = x.get("level")
            if level not in ("fail", "warn"):
                continue
            check = x.get("check", "")
            out.append(
                {
                    "check": check,
                    "label": settings.review_text("labels", check),
                    "level": level,
                    "hard": level == "fail" and settings.is_hard(check),
                    "overridden": finding_overridden(record, x, settings),
                    "source": source,
                    "lang": x.get("lang"),
                    "kind": x.get("text"),
                    "sentence": x.get("sentence"),
                    # ai_unclear: kurzer Anzeigetext, die Begründung bleibt in der Datei
                    "detail": x.get("shortDetail") or x.get("detail") or "",
                }
            )
    return out


def _history(record: dict, settings: TextSettings) -> list[dict]:
    """Verlauf: Schreiben und Prüfen (generated, checks.ai), dann Eingriffe von Hand
    (review.history), nach Datum (stabil)."""
    labels = {k: m.get("label") for k, m in settings.raw["models"].items()}
    gen = record.get("generated") or {}
    ai = (record.get("checks") or {}).get("ai") or {}
    first = gen.get("firstDate") or gen.get("date")
    writer = gen.get("writer") or {}
    out = [
        {
            "what": "geschrieben",
            "date": first,
            "detail": labels.get(writer.get("key")) or writer.get("model") or "",
        }
    ]
    if corr := gen.get("correction"):
        detail = f"{corr.get('changedSentences', 0)} Sätze geändert"
        out.append(
            {
                "what": "Regelkorrektur",
                "date": first,
                "detail": detail + (" · ungültige Antwort" if corr.get("error") else ""),
            }
        )
    if (gen.get("translation") or {}).get("skipped"):
        out.append(
            {"what": "nicht übersetzt", "date": first, "detail": "deutsche Fassung gesperrt"}
        )
    if ai:
        model = ai.get("model") or {}
        out.append(
            {
                "what": "KI-Prüfung",
                "date": ai.get("date"),
                "detail": labels.get(model.get("key")) or model.get("model") or "",
            }
        )
    if aic := gen.get("aiCorrection"):
        detail = f"{aic.get('changedSentences', 0)} Sätze geändert"
        out.append(
            {
                "what": "KI-Korrektur",
                "date": ai.get("date") or first,
                "detail": detail + (" · ungültige Antwort" if aic.get("error") else ""),
            }
        )
    if rw := gen.get("rewrite"):
        parts = [
            "übernommen" if rw.get("accepted") else "verworfen",
            ", ".join(rw.get("kinds") or []),
        ]
        if rw.get("forced"):
            parts.append("auf Klick")
        if note := rw.get("stopped") or rw.get("error"):
            parts.append(str(note))
        out.append({"what": "neu geschrieben", "date": rw.get("date"), "detail": " · ".join(parts)})
    word = settings.review_text("labels", "overridden")
    for x in (record.get("review") or {}).get("history") or []:
        kind = x.get("kind")
        detail = settings.review_text("kind_labels", kind) if kind else ""
        if x.get("languages"):
            detail += f": {', '.join(x['languages'])}"
        if x.get("sentences"):
            detail += f", Satz {', '.join(str(n) for n in x['sentences'])}"
        # Neue Belege einer Bearbeitung (seit 0.20.1, Stelle im amtlichen Text markiert)
        new_facts = x.get("facts")
        if isinstance(new_facts, list) and new_facts:
            n = len(new_facts)
            detail += f" · {n} {'neuer Beleg' if n == 1 else 'neue Belege'} von Hand markiert"
        # Nie übersteuerbare Regeln (review.not_overridable) nennt der Verlauf nicht: Sie hatten
        # keine Wirkung, auch wenn eine alte oder von Hand geänderte Datei sie aufführt
        over = x.get("overridden")
        parts = []
        for lang, checks in over.items() if isinstance(over, dict) else ():
            listed = checks if isinstance(checks, list) else []
            shown = [
                settings.review_text("labels", c)
                for c in listed
                if isinstance(c, str) and c not in settings.not_overridable
            ]
            if shown:
                parts.append(f"{lang} {', '.join(shown)}")
        if parts:
            detail += f" · {word}: {'; '.join(parts)}"
        out.append(
            {
                "what": HISTORY.get(x.get("action"), str(x.get("action"))),
                "date": x.get("date"),
                "detail": detail,
            }
        )
    return sorted(out, key=lambda x: str(x.get("date") or ""))


def _all_kinds_rejected(review: dict) -> bool:
    """Alle Textarten von Hand abgelehnt (review.kinds, «Ganzes Geschäft ablehnen» im Dashboard):
    zählt im Dashboard als «abgelehnt», nicht als «nichts». Nur der Zustand fürs Dashboard, die
    Freigabe rechnet release_state wie bisher."""
    kinds = review.get("kinds")
    if not isinstance(kinds, dict):
        return False
    return all(
        isinstance(kinds.get(kind), dict) and kinds[kind].get("status") == "rejected"
        for kind in TEXT_KINDS
    )


def _checker_family(settings: TextSettings) -> str | None:
    """Familie des Prüfmodells (defaults.checker), wie im Lauf mit --translate."""
    model = settings.raw.get("models", {}).get(settings.default("checker")) or {}
    return model.get("family")


def business_entry(
    record: dict,
    path: Path,
    sessions: list[int],
    settings: TextSettings,
    online: set[str],
    source_hash: str | None,
    url: str | None,
) -> dict:
    """Eintrag eines Geschäfts mit Datei. source_hash: Fingerabdruck der Quelle aus den
    Rohdaten, sonst None (dann zählt für translateDue nur review.status)."""
    review = record.get("review") or {}
    family = _checker_family(settings)
    rel = release_state(record, settings, source_hash)
    changed = source_hash is not None and (record.get("source") or {}).get("hash") != source_hash
    if record.get("error"):
        state = "ohne"
    elif review.get("status") == "rejected":
        state = "abgelehnt"
    elif review.get("status") == "source_changed" or changed:
        state = "quelle"
    elif _all_kinds_rejected(review):
        state = "abgelehnt"
    elif len(rel.released) == len(TEXT_KINDS):
        state = "ganz"
    else:
        state = "teil" if rel.released else "nichts"
    kinds = {}
    for kind in TEXT_KINDS:
        kr = rel.kinds[kind]
        kind_state = {"ohne": "ohne", "abgelehnt": "abgelehnt"}.get(state, STATES[kr.state])
        over = hand_overrides(record, kind, settings) if settings.release_per_kind else {}
        kinds[kind] = {
            "state": kind_state,
            "online": kind in online,
            "why": [] if state == "ohne" else _why(record, kind, kr, settings),
            "langs": {} if state == "ohne" else {k: STATES[v] for k, v in kr.langs.items()},
            "overridden": {} if state == "ohne" else over,
            "handLanguages": [] if state == "ohne" else hand_languages(record, kind, settings),
            "translateDue": (
                []
                if state == "ohne"
                else translate_due(record, settings, kind, source_hash, family)
            ),
        }
    texts = record.get("texts") or {}
    rewrite = (record.get("generated") or {}).get("rewrite") or {}
    return {
        "id": int(record["id"]),
        "number": record.get("number"),
        "title": (record.get("title") or {}).get("de"),
        "sessions": sessions,
        "url": (record.get("source") or {}).get("url") or url or BUSINESS_URL.format(record["id"]),
        "file": _rel(path),
        "fileHash": store.file_hash(path),
        "state": state,
        "error": _error_text(record.get("error"), settings),
        "kinds": kinds,
        "texts": {
            lang: {
                kind: [
                    {"text": s.get("text", ""), "facts": list(s.get("facts") or [])}
                    for s in (texts.get(lang) or {}).get(kind) or []
                ]
                for kind in TEXT_KINDS
            }
            for lang in settings.languages
            if lang in texts
        },
        "facts": {
            x["id"]: {"quote": x.get("quote", ""), "field": x.get("field"), "lang": x.get("lang")}
            for x in record.get("facts") or []
        },
        "findings": _findings(record, settings),
        "review": review,
        "history": _history(record, settings),
        "previous": {
            kind: [{"text": t} for t in items]
            for kind, items in (rewrite.get("previous") or {}).items()
        },
    }


def open_entry(bid: int, info: dict, sessions: list[int]) -> dict:
    """Eintrag eines Geschäfts ohne Datei (noch ohne Text)."""
    return {
        "id": bid,
        "number": info.get("number"),
        "title": info.get("title"),
        "sessions": sessions,
        "url": info.get("url") or BUSINESS_URL.format(bid),
        "file": None,
        "fileHash": None,
        "state": "offen",
        "error": None,
        "kinds": {
            k: {
                "state": "offen",
                "online": False,
                "why": [],
                "langs": {},
                "overridden": {},
                "handLanguages": [],
                "translateDue": [],
            }
            for k in TEXT_KINDS
        },
        "texts": {},
        "facts": {},
        "findings": [],
        "review": None,
        "history": [],
        "previous": {},
    }


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return f"content/businesses/{path.name}"


def _number_key(number: str | None) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", number or ""))


def git_commit() -> str | None:
    """Kurzer Hash des ausgecheckten Commits (Stand von main im Workflow), None ohne git."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def build(
    settings: TextSettings,
    export: Path | None,
    raw: Path | None = None,
    content: Path | None = None,
    legislature: int | None = None,
    commit: str | None = None,
    now: datetime | None = None,
) -> dict:
    """Inhalt der Dashboard-Datei (docs/texte.md, «Dashboard-Daten»)."""
    return build_with_sources(settings, export, raw, content, legislature, commit, now)[0]


def source_files(
    businesses: list[dict], sources: dict[int, BusinessSource], settings: TextSettings, stamp: str
) -> dict[int, dict]:
    """Amtlicher Text für das Markieren von Belegen (seit 0.20.1, --sources): Session -> Inhalt
    von <session>.json. Nur Einträge mit Datei (file) und Quelle aus den Rohdaten, jeder in
    seiner neusten Session (max(sessions)), nach ID; pro Geschäft die Felder aus
    source.fields["de"] in der Folge title und source.fields, unverändert (das ganze Feld), leere
    weg. fieldLabels: deutsche Bezeichnungen (source.field_labels, sonst der Schlüssel)."""
    names = ["title", *settings.source_fields]
    labels = {name: settings.field_label(name) for name in names}
    out: dict[int, dict] = {}
    for b in sorted(businesses, key=lambda x: x["id"]):
        src = sources.get(b["id"])
        if not b.get("file") or src is None or not b.get("sessions"):
            continue
        texts = src.fields.get("de") or {}
        fields = {name: texts[name] for name in names if texts.get(name)}
        if not fields:
            continue
        session = max(b["sessions"])
        item = out.setdefault(
            session, {"generatedAt": stamp, "fieldLabels": labels, "businesses": {}}
        )
        item["businesses"][str(b["id"])] = fields
    return dict(sorted(out.items()))


def split(data: dict) -> tuple[dict, dict[int, dict]]:
    """Dashboard-Daten aus build geteilt: Übersicht und Session -> Inhalt von <session>.json.

    Übersicht: wie data, aber die Geschäfte unter overview statt businesses (ein Editor von vor
    der Teilung lehnt sie so ab, statt Geschäfte ohne Sätze zu zeigen). Ein Eintrag mit Datei
    verliert DETAIL_FIELDS und nennt unter details die Session seiner Datei, max(sessions);
    einer ohne Datei hat nichts nachzuladen und bleibt ganz. Session-Datei: generatedAt, commit
    und die ganzen Einträge, damit Sätze und fileHash immer aus demselben Stand kommen."""
    overview, files = [], {}
    for b in data["businesses"]:
        if not b["file"]:
            overview.append(b)
            continue
        session = max(b["sessions"])
        overview.append(
            {k: v for k, v in b.items() if k not in DETAIL_FIELDS} | {"details": session}
        )
        stamp = {"generatedAt": data["generatedAt"], "commit": data["commit"]}
        files.setdefault(session, stamp | {"businesses": []})["businesses"].append(b)
    head = {k: v for k, v in data.items() if k != "businesses"}
    return head | {"overview": overview}, dict(sorted(files.items()))


def write_sources(files: dict[int, dict], folder: Path) -> list[Path]:
    """Schreibt <Ordner>/<session>.json je Session (kompakt, UTF-8), für --sources und --details."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for session, data in sorted(files.items()):
        path = folder / f"{session}.json"
        write(data, path)
        paths.append(path)
    return paths


def build_with_sources(
    settings: TextSettings,
    export: Path | None,
    raw: Path | None = None,
    content: Path | None = None,
    legislature: int | None = None,
    commit: str | None = None,
    now: datetime | None = None,
) -> tuple[dict, dict[int, dict]]:
    """Dashboard-Datei (build) und amtlicher Text pro Session (source_files), aus denselben
    einmal geladenen Quellen. Ohne Rohdaten ist der zweite Teil leer."""
    content = content or store.CONTENT
    snapshots = find_snapshots(raw) if raw is not None else []
    records = {int(r["id"]): (p, r) for p, r in store.all_records(content)}
    newest = newest_legislature(export, snapshots)
    legislatures = legislatures_for(legislature, newest, (r for _, r in records.values()))
    catalog = Catalog()
    if export is not None:
        read_exports(export, legislatures, catalog)
    read_raw(snapshots, legislatures, catalog)
    sources = (
        load_sources(
            snapshots,
            settings.languages,
            settings.source_fields,
            set(records) & set(catalog.members),
            glossary=False,
        )
        if snapshots
        else {}
    )
    businesses = []
    for bid in sorted(catalog.members):
        sessions = sorted(catalog.members[bid])
        info = catalog.info.get(bid, {})
        if bid not in records:
            businesses.append(open_entry(bid, info, sessions))
            continue
        path, record = records[bid]
        src = sources.get(bid)
        online = catalog.online.get(bid, (0, set()))[1]
        businesses.append(
            business_entry(
                record,
                path,
                sessions,
                settings,
                online,
                src.hash() if src else None,
                info.get("url"),
            )
        )
    businesses.sort(
        key=lambda x: (ORDER[x["state"]], -max(x["sessions"]), _number_key(x["number"]), x["id"])
    )
    stamp = (now or datetime.now(UTC)).replace(microsecond=0)
    generated = stamp.isoformat().replace("+00:00", "Z")
    data = {
        "generatedAt": generated,
        "commit": commit if commit is not None else git_commit(),
        "configVersion": settings.version,
        "sessions": {str(k): v for k, v in sorted(catalog.sessions.items())},
        "labels": dict((settings.raw.get("review") or {}).get("labels") or {}),
        "hard": list((settings.raw.get("review") or {}).get("hard_checks") or []),
        "notOverridable": list(settings.not_overridable),
        "businesses": businesses,
    }
    return data, source_files(businesses, sources, settings, generated)


def write(data: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    out.write_text(text + "\n", encoding="utf-8")


def summary_line(data: dict) -> str:
    counts: dict[str, int] = {}
    for b in data["businesses"]:
        counts[b["state"]] = counts.get(b["state"], 0) + 1
    states = ", ".join(f"{k} {counts[k]}" for k in ORDER if counts.get(k))
    return (
        f"Dashboard KI-Texte: {len(data['businesses'])} Geschäfte in {len(data['sessions'])} "
        f"Sessionen ({states or 'keine'})"
    )
