"""Erzeugt die KI-Texte eines Geschäfts in drei Schritten.

1. Belegliste: Fakten mit wörtlichen Zitaten aus der deutschen Quelle. Der Code prüft
   jedes Zitat gegen das Quellfeld; Fakten ohne gefundenes Zitat fallen weg.
2. Texte pro Sprache (de, fr, it) aus derselben geprüften Belegliste. Jeder Satz nennt
   seine Fakten.
3. KI-Prüfung mit einem Modell einer anderen Familie (separat, siehe ai_check).
Danach laufen die regelbasierten Prüfungen (checks.py).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

from ..paths import DATA
from .checks import apply_rule_checks, texts_hash
from .llm import AnswerPending, LlmClient, ModelError, Usage
from .markers import clean_sentences
from .settings import TEXT_KINDS, Model, TextSettings, render
from .source import BusinessSource, normalize
from .store import new_review

FINGERPRINTS = DATA / "texts" / "fingerprints.json"

_SENTENCES = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "facts": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["text", "facts"],
        "additionalProperties": False,
    },
}
FACTS_SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "field": {"type": "string"},
                    "statement": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["id", "field", "statement", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["facts"],
    "additionalProperties": False,
}
TEXTS_SCHEMA = {
    "type": "object",
    "properties": {kind: _SENTENCES for kind in TEXT_KINDS},
    "required": list(TEXT_KINDS),
    "additionalProperties": False,
}
ISSUES = (
    "unsupported",
    "number",
    "unattributed",
    "evaluative",
    "person_name",
    "decision",
    "translation",
    "other",
)
VERDICTS = ("ok", "problem")


def check_schema(ids: list[str]) -> dict:
    """Schema der KI-Prüfung: ein Urteil pro Satz, mit den IDs der zu prüfenden Sätze.

    «ok» mit leerer Liste heisst: kein Befund. So muss das Modell keinen Befund erfinden,
    um einen Satz zu beurteilen (erster Lauf 11.12.2026: Befunde mit «Der Satz ist korrekt»).
    """
    finding = {
        "type": "object",
        "properties": {
            "issue": {"type": "string", "enum": list(ISSUES)},
            "explanation": {"type": "string"},
        },
        "required": ["issue", "explanation"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "enum": list(ids)},
                        "verdict": {"type": "string", "enum": list(VERDICTS)},
                        "findings": {"type": "array", "items": finding},
                    },
                    "required": ["id", "verdict", "findings"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["sentences"],
        "additionalProperties": False,
    }


def _validate_facts(data: dict) -> None:
    facts = data["facts"]
    if not isinstance(facts, list) or not facts:
        raise ValueError("facts ist leer")
    for x in facts:
        if not isinstance(x, dict):
            raise ValueError("Fakt ist kein Objekt")
        for key in ("id", "field", "statement", "quote"):
            if not isinstance(x.get(key), str) or not x[key].strip():
                raise ValueError(f"Fakt ohne {key}")


def _validate_texts(data: dict) -> None:
    for kind in TEXT_KINDS:
        items = data[kind]
        if not isinstance(items, list) or not items:
            raise ValueError(f"{kind} fehlt")
        for s in items:
            if not isinstance(s, dict):
                raise ValueError(f"{kind}: Satz ist kein Objekt")
            if not isinstance(s.get("text"), str) or not s["text"].strip():
                raise ValueError(f"{kind}: Satz ohne Text")
            if not isinstance(s.get("facts"), list):
                raise ValueError(f"{kind}: Satz ohne facts-Liste")


def _check_validator(ids: list[str]):
    """Prüft die Antwort der KI-Prüfung: jeder Satz mindestens einmal, keine fremden IDs."""

    def validate(data: dict) -> None:
        items = data["sentences"]
        if not isinstance(items, list):
            raise ValueError("sentences ist keine Liste")
        seen = set()
        for x in items:
            # Kein Objekt: ValueError, damit der Rückfall greift und der Verbrauch zählt
            if not isinstance(x, dict):
                raise ValueError("Eintrag in sentences ist kein Objekt")
            if x.get("id") not in ids:
                raise ValueError(f"unbekannte Satz-ID {x.get('id')!r}")
            if x.get("verdict") not in VERDICTS:
                raise ValueError(f"{x['id']}: verdict muss ok oder problem sein")
            if not isinstance(x.get("findings"), list):
                raise ValueError(f"{x['id']}: findings ist keine Liste")
            for y in x["findings"]:
                if not isinstance(y, dict):
                    raise ValueError(f"{x['id']}: Eintrag in findings ist kein Objekt")
                if not isinstance(y.get("issue"), str) or not isinstance(y.get("explanation"), str):
                    raise ValueError(f"{x['id']}: Befund ohne issue oder explanation")
            seen.add(x["id"])
        missing = [i for i in ids if i not in seen]
        if missing:
            raise ValueError(f"ohne Urteil: {', '.join(missing)}")

    return validate


def _source_block(src: BusinessSource, lang: str, limit: int, with_title: bool = True) -> str:
    parts = []
    for name, text in src.fields.get(lang, {}).items():
        if not text or (name == "title" and not with_title):
            continue
        clipped = text if len(text) <= limit else text[:limit] + "\n[… gekürzt]"
        parts.append(f"### Feld: {name}\n{clipped}")
    return "\n\n".join(parts)


def _official(src: BusinessSource, lang: str) -> str:
    lines = [
        f"Geschäft: {src.number or src.id}",
        f"Amtlicher Titel: {src.title.get(lang, '')}",
        f"Geschäftstyp: {src.type_name.get(lang, '')}",
    ]
    if src.author.get(lang):
        lines.append(f"Urheberschaft (amtlich): {src.author[lang]}")
    return "\n".join(lines)


def facts_messages(src: BusinessSource, settings: TextSettings) -> tuple[str, str]:
    f = settings.raw["facts"]
    system = render(
        settings.prompts["facts"],
        quote_min_chars=f["quote_min_chars"],
        quote_max_chars=f["quote_max_chars"],
        facts_min=f["min"],
        facts_max=f["max"],
    )
    limit = settings.raw["source"]["max_chars_per_field"]
    user = (
        f"{_official(src, 'de')}\n\n"
        "Quelltexte (Parlamentsdienste der Bundesversammlung, Bern):\n\n"
        f"{_source_block(src, 'de', limit)}"
    )
    return system, user


def verify_facts(
    facts: list[dict], src: BusinessSource, settings: TextSettings
) -> tuple[list[dict], list[dict]]:
    """Teilt die Fakten in geprüfte und verworfene. Geprüft = Zitat steht wörtlich im Feld."""
    cfg = settings.raw["facts"]
    ok, rejected = [], []
    seen: set[str] = set()
    for x in facts:
        quote = x["quote"].strip()
        field_text = src.fields.get("de", {}).get(x["field"], "")
        reason = None
        if not field_text:
            reason = f"Feld {x['field']} gibt es nicht"
        elif normalize(quote) not in normalize(field_text):
            reason = "Zitat steht nicht wörtlich im Feld"
        elif len(quote) > cfg["quote_max_chars"] or (
            # Kürzer als quote_min_chars nur, wenn das Zitat das ganze Feld ist (z. B. der
            # Antrag des Bundesrats «Ablehnung» in responseProposal).
            len(quote) < cfg["quote_min_chars"] and normalize(quote) != normalize(field_text)
        ):
            reason = f"Zitat hat {len(quote)} Zeichen"
        elif x["id"] in seen:
            reason = "ID doppelt"
        item = {
            "id": x["id"],
            "field": x["field"],
            "lang": "de",
            "statement": x["statement"].strip(),
            "quote": quote,
        }
        if reason:
            rejected.append({**item, "reason": reason})
        else:
            seen.add(x["id"])
            ok.append(item)
    return ok[: cfg["max"]], rejected


def _readable(term: str) -> str:
    """Begriff aus der Liste ohne Regex-Zeichen, für den Prompt."""
    return re.sub(r"\\b|[?()]", "", term).replace("|", " / ")


POSITION_FIELDS = ("responseProposal", "response")


def needs_position(src: BusinessSource) -> bool:
    """Vorstoss mit Antrag des Bundesrats: Die Zusammenfassung muss ihn nennen (T4)."""
    return bool(src.fields.get("de", {}).get("responseProposal"))


def _facts_problems(
    facts: list[dict], rejected: list[dict], src: BusinessSource, settings: TextSettings
) -> str:
    """Gründe für einen zweiten Versuch der Belegliste, leer wenn alles passt."""
    lines = []
    if len(facts) < settings.raw["facts"]["min"] and rejected:
        lines.append("Diese Zitate wurden verworfen:")
        lines += [f"- {x['id']}: {x['reason']}: «{x['quote']}»" for x in rejected]
        lines.append("Zitiere Zeichen für Zeichen aus dem genannten Feld.")
    if needs_position(src) and not any(x["field"] in POSITION_FIELDS for x in facts):
        lines.append(
            "Es fehlt ein Fakt zum Antrag des Bundesrats. Nimm einen Fakt aus dem Feld "
            "responseProposal oder response auf."
        )
    return "\n".join(lines)


def _belegliste(facts: list[dict]) -> str:
    return "\n".join(
        f"- {x['id']} (Feld {x['field']}): {x['statement']} (Zitat: «{x['quote']}»)" for x in facts
    )


def write_messages(
    src: BusinessSource, facts: list[dict], lang: str, settings: TextSettings
) -> tuple[str, str]:
    rules = settings.raw["language_rules"][lang]
    terms = settings.banned_terms(lang) + settings.loaded_terms(lang)
    banned = "; ".join(
        f"«{_readable(t['term'])}» ({t['instead']})" for t in terms if t.get("instead")
    )
    system = render(
        settings.prompts["write"],
        language=rules["name"],
        language_rules=rules["rules"],
        teaser_max_chars=settings.limit("teaser", "max_chars"),
        summary_min_sentences=settings.limit("summary", "min_sentences"),
        summary_max_sentences=settings.limit("summary", "max_sentences"),
        summary_max_chars=settings.limit("summary", "max_chars"),
        easy_max_chars=settings.limit("summaryEasy", "max_chars"),
        easy_max_words=settings.limit("summaryEasy", "max_words_per_sentence"),
        pattern=settings.pattern(src.type_key, lang),
        banned_terms=banned or "keine",
        position_rule=(
            "- Die Zusammenfassung (summary) nennt den Antrag des Bundesrats, gestützt auf "
            "einen Fakt der Belegliste aus dem Feld responseProposal oder response "
            "(in «facts» dessen ID)."
            if needs_position(src)
            else ""
        ),
    )
    user = f"{_official(src, lang)}\n\nBelegliste (geprüft):\n{_belegliste(facts)}"
    if lang != "de":
        limit = settings.raw["source"]["max_chars_per_field"]
        user += (
            f"\n\nAmtlicher Text in dieser Sprache, nur für Begriffe und Bezeichnungen:\n\n"
            f"{_source_block(src, lang, limit, with_title=False)}"
        )
    return system, user


def generate_record(
    src: BusinessSource,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    names=None,
    writer_info: dict | None = None,
) -> dict:
    """Belegliste und Texte für ein Geschäft, mit regelbasierten Prüfungen."""
    usage = Usage()
    record: dict = {
        "id": src.id,
        "number": src.number,
        "title": dict(src.title),
        "review": new_review(),
        "texts": {},
        "facts": [],
        "checks": {"status": None, "rules": [], "ai": None},
        "source": {
            "snapshot": src.snapshot,
            "downloadedAt": src.downloaded_at,
            "fields": src.field_names("de"),
            "hash": src.hash(),
            "url": src.url,
        },
        "generated": {
            "date": date.today().isoformat(),
            "writer": writer_info or writer.describe(),
            "configVersion": settings.version,
            "promptVersion": settings.prompt_version,
            "promptHash": settings.prompt_hash,
        },
    }
    try:
        system, user = facts_messages(src, settings)
        data, u = client.complete_json(writer, system, user, FACTS_SCHEMA, "facts", _validate_facts)
        usage.add(u)
        facts, rejected = verify_facts(data["facts"], src, settings)
        problems = _facts_problems(facts, rejected, src, settings)
        if problems:
            data, u = client.complete_json(
                writer,
                system,
                f"{user}\n\nHinweis aus dem ersten Versuch:\n{problems}",
                FACTS_SCHEMA,
                "facts",
                _validate_facts,
            )
            usage.add(u)
            facts, rejected = verify_facts(data["facts"], src, settings)
        record["facts"] = facts
        if rejected:
            record["rejectedFacts"] = rejected
        if len(facts) < settings.raw["facts"]["min"]:
            raise ModelError(f"nur {len(facts)} geprüfte Fakten")
        pending: list = []
        fields = ["title", *settings.source_fields]
        markers = {"removed": 0, "split": 0}
        for lang in settings.languages:
            system, user = write_messages(src, facts, lang, settings)
            try:
                data, u = client.complete_json(
                    writer, system, user, TEXTS_SCHEMA, "texts", _validate_texts
                )
            except AnswerPending as e:
                # Ablauf «chat»: alle Sprachen auf einmal beauftragen
                pending.extend(e.paths)
                continue
            usage.add(u)
            record["texts"][lang] = {}
            for kind in TEXT_KINDS:
                items = [
                    {"text": s["text"].strip(), "facts": [str(i) for i in s["facts"]]}
                    for s in data[kind]
                ]
                # Belegmarken im Text (docs/texte.md, Belegmarken)
                items, stats = clean_sentences(items, fields, settings.abbreviations(lang))
                record["texts"][lang][kind] = items
                for key in markers:
                    markers[key] += stats[key]
        if pending:
            raise AnswerPending(pending)
        if markers["removed"]:
            record["generated"]["markers"] = markers
    except ModelError as e:
        usage.add(e.usage)  # Verbrauch der gescheiterten Versuche zählt zum Kostendeckel
        record["error"] = str(e)
    record["generated"]["usage"] = usage.as_dict(writer.price)
    return apply_rule_checks(record, settings, src, names)


def sentence_ids(record: dict, settings: TextSettings) -> dict[str, tuple[str, str, int]]:
    """ID jedes zu prüfenden Satzes (Sprache.Text.Nummer, ab 1) -> (Sprache, Text, Nummer)."""
    out = {}
    for lang in settings.languages:
        for kind in TEXT_KINDS:
            for n, _ in enumerate(record["texts"].get(lang, {}).get(kind, []), start=1):
                out[f"{lang}.{kind}.{n}"] = (lang, kind, n)
    return out


def check_messages(src: BusinessSource, record: dict, settings: TextSettings) -> tuple[str, str]:
    """Auftrag an die KI-Prüfung: ganze deutsche Quelle (alle Felder), Belegliste und jeder
    Satz mit seiner ID und den Zitaten seiner Fakten."""
    limit = settings.raw["source"]["max_chars_per_field"]
    facts = {x["id"]: x for x in record["facts"]}
    texts = []
    for sid, (lang, kind, n) in sentence_ids(record, settings).items():
        s = record["texts"][lang][kind][n - 1]
        texts.append(f"[{sid}] {s['text']}")
        for i in s["facts"]:
            x = facts.get(i)
            cited = f"Feld {x['field']}: «{x['quote']}»" if x else "nicht in der Belegliste"
            texts.append(f"    {i}: {cited}")
    user = (
        f"{_official(src, 'de')}\n\nAmtliche Quelle:\n\n{_source_block(src, 'de', limit)}\n\n"
        f"Belegliste:\n{_belegliste(record['facts'])}\n\n"
        "Zu prüfende Sätze, jeder mit den Zitaten seiner Fakten:\n" + "\n".join(texts)
    )
    return settings.prompts["check"], user


def ai_check(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient,
    checker_info: dict | None = None,
) -> dict:
    """KI-Prüfung mit einem Modell einer anderen Familie als das schreibende.

    Jeder Satz bekommt ein Urteil. Gespeichert werden die Befunde; ein Urteil «problem»
    ohne Befund wird als ai_other festgehalten, Befunde bei «ok» bleiben (P8)."""
    writer_family = (record.get("generated") or {}).get("writer", {}).get("family")
    if writer_family and writer_family == checker.family:
        raise ValueError(f"{checker.key} gehört zur selben Familie wie das schreibende Modell")
    system, user = check_messages(src, record, settings)
    where = sentence_ids(record, settings)
    ids = list(where)
    data, usage = client.complete_json(
        checker, system, user, check_schema(ids), "check", _check_validator(ids)
    )
    found: dict[str, list[dict]] = {i: [] for i in ids}
    problem: set[str] = set()
    for x in data["sentences"]:
        found[x["id"]] += x["findings"]
        if x["verdict"] == "problem":
            problem.add(x["id"])
    findings = []
    for sid in ids:
        lang, kind, n = where[sid]
        items = found[sid] or (
            [{"issue": "other", "explanation": "Urteil «problem» ohne Angabe eines Befunds"}]
            if sid in problem
            else []
        )
        for x in items:
            findings.append(
                {
                    "check": f"ai_{x['issue']}" if x.get("issue") in ISSUES else "ai_other",
                    "lang": lang,
                    "text": kind,
                    "sentence": n,
                    "detail": x["explanation"].strip(),
                }
            )
    record.setdefault("checks", {})["ai"] = {
        "model": checker_info or checker.describe(),
        "date": date.today().isoformat(),
        "promptVersion": settings.prompt_version,
        "textsHash": texts_hash(record),
        "sentences": len(ids),
        "findings": findings,
        "usage": usage.as_dict(checker.price),
    }
    return apply_rule_checks(record, settings, src)


def decide(
    existing: dict | None,
    src: BusinessSource,
    writer: Model,
    settings,
    force: bool,
    replace_other_writer: bool = True,
) -> str:
    """generate, skip oder source_changed. Geprüfte Texte werden nie überschrieben.

    replace_other_writer=False (Lauf `monitor texts run`): Ein fehlerfreier Text eines
    anderen Modells mit gleicher Quelle und Prompt-Version bleibt stehen. Neu schreiben
    ist dann ein eigener Schritt.
    """
    if existing is None:
        return "generate"
    review = (existing.get("review") or {}).get("status", "unreviewed")
    changed = (existing.get("source") or {}).get("hash") != src.hash()
    if review in ("reviewed", "rejected", "source_changed"):
        return "source_changed" if changed and review != "source_changed" else "skip"
    gen = existing.get("generated") or {}
    same_writer = (gen.get("writer") or {}).get("key") == writer.key
    same = (
        not changed
        and (same_writer or not replace_other_writer)
        and gen.get("promptVersion") == settings.prompt_version
        and not existing.get("error")
    )
    return "skip" if same and not force else "generate"


def lms_key(download: str, listing: str | None = None) -> str:
    """Modellschlüssel in LM Studio zum Ordner `download` (z. B. owner/repo-mlx-4bit).

    Neuere Versionen von `lms load` nehmen nur den Schlüssel aus `lms ls`, nicht den Pfad.
    Ohne Treffer bleibt es beim Pfad.
    """
    if listing is None:
        res = subprocess.run(["lms", "ls", "--json"], check=False, capture_output=True, text=True)
        listing = res.stdout
    try:
        entries = json.loads(listing)
    except json.JSONDecodeError:
        return download
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("path") == download and entry.get("modelKey"):
            return entry["modelKey"]
    return download


def lms_load(model: Model) -> None:
    """Lädt ein Modell in LM Studio (CLI `lms`), damit nur eines im Speicher liegt.

    Nur für den Endpunkt lmstudio und wenn `lms` installiert ist. Scheitert das Laden,
    bricht der Lauf mit dem Befehl zum Selbermachen ab.
    """
    if model.endpoint.name != "lmstudio" or not shutil.which("lms"):
        return
    key = lms_key(model.download) if model.download else model.model
    cmd = [
        "lms",
        "load",
        key,
        "--yes",
        "--identifier",
        model.model,
        "--context-length",
        str(model.endpoint.context_length),
    ]
    subprocess.run(["lms", "unload", "--all"], check=False, capture_output=True)
    print(f"LM Studio: lade {key} als {model.model} …")
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(
            f"Laden in LM Studio fehlgeschlagen:\n{res.stderr or res.stdout}\n"
            f"Von Hand: {' '.join(cmd)}\nDann mit --no-lms erneut starten."
        )


def _model_dirs() -> list[Path]:
    dirs = [os.environ.get("LMSTUDIO_MODELS_DIR")]
    dirs += [Path.home() / ".lmstudio" / "models", Path.home() / ".cache" / "lm-studio" / "models"]
    return [Path(d) for d in dirs if d]


def weights_fingerprint(model: Model, dirs: list[Path] | None = None) -> str | None:
    """Fingerabdruck der lokalen Gewichte (SHA-256 über alle Gewichtsdateien).

    Hält fest, welche Gewichte einen Text geschrieben haben, auch wenn die Datei von einer
    Drittperson stammt und keine Revision bekannt ist (Supervision T6). Nur für Modelle in
    LM Studio; das Ergebnis wird pro Datei, Grösse und Änderungszeit zwischengespeichert.
    """
    if model.endpoint.name != "lmstudio" or not model.download:
        return None
    folder = next(
        (d / model.download for d in (dirs or _model_dirs()) if (d / model.download).is_dir()),
        None,
    )
    if folder is None:
        return None
    files = sorted(p for p in folder.rglob("*") if p.suffix in (".safetensors", ".gguf"))
    if not files:
        return None
    cache = json.loads(FINGERPRINTS.read_text()) if FINGERPRINTS.exists() else {}
    key = json.dumps([[str(p), p.stat().st_size, p.stat().st_mtime] for p in files])
    if key not in cache:
        print(f"Fingerabdruck der Gewichte von {model.download} (einmalig, dauert kurz) …")
        h = hashlib.sha256()
        for p in files:
            with p.open("rb") as fh:
                while chunk := fh.read(1 << 24):
                    h.update(chunk)
        cache[key] = "sha256:" + h.hexdigest()[:16]
        FINGERPRINTS.parent.mkdir(parents=True, exist_ok=True)
        FINGERPRINTS.write_text(json.dumps(cache, indent=1))
    return cache[key]


def model_info(model: Model) -> dict:
    """Angaben zum Modell für die Dateien, mit Fingerabdruck der Gewichte, falls lokal."""
    info = model.describe()
    if fingerprint := weights_fingerprint(model):
        info["weights"] = fingerprint
    return info
