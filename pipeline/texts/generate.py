"""Erzeugt die KI-Texte eines Geschäfts in drei Schritten.

1. Belegliste: Fakten mit wörtlichen Zitaten aus der deutschen Quelle. Der Code prüft
   jedes Zitat gegen das Quellfeld; Fakten ohne gefundenes Zitat fallen weg.
2. Texte pro Sprache (de, fr, it) aus derselben geprüften Belegliste. Jeder Satz nennt
   seine Fakten.
Danach laufen die regelbasierten Prüfungen (checks.py). Hat ein Text Befunde der Stufe
fail, korrigiert das schreibende Modell einmal die betroffenen Sätze (correct_record), dann
laufen alle Regeln neu.
3. KI-Prüfung mit einem Modell einer anderen Familie (separat, siehe ai_check), mit einer
   Nachfrage für Sätze ohne Urteil.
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
            "words": {"type": "string"},
            "explanation": {"type": "string"},
        },
        "required": ["issue", "words", "explanation"],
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
    """Prüft die Antwort der KI-Prüfung: keine fremden IDs, jedes Urteil vollständig.
    Fehlende Urteile sind kein Fehler der Antwort: Für sie folgt eine Nachfrage (ai_check)."""

    def validate(data: dict) -> None:
        items = data["sentences"]
        if not isinstance(items, list):
            raise ValueError("sentences ist keine Liste")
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
                if not isinstance(y.get("words", ""), str):
                    raise ValueError(f"{x['id']}: words ist kein Text")

    return validate


def _norm_words(text: str) -> str:
    # Vereinheitlichung wie bei den Belegzitaten, dann ohne Gross-/Kleinschreibung und
    # Satzzeichen: Verglichen werden nur Wörter und Zahlen, mit Wortgrenzen.
    t = normalize(text).casefold()
    return " ".join(re.findall(r"\w+", t))


def quoted_in_sentence(words: str | None, sentence: str) -> bool:
    """Steht das Zitat eines Befunds (words) im geprüften Satz? Verglichen werden die Wörter
    in ihrer Reihenfolge, ohne Gross-/Kleinschreibung, Leerraum und Satzzeichen, nur ganze
    Wörter («ab» steht nicht in «Ablehnung»). Leer oder fehlend: nein."""
    w = _norm_words(words or "")
    return bool(w) and f" {w} " in f" {_norm_words(sentence)} "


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
    apply_rule_checks(record, settings, src, names)
    if not record.get("error"):
        correct_record(src, record, settings, writer, client, names, usage)
        # Der Korrekturauftrag zählt zum Verbrauch des Schreibens (Kostendeckel)
        record["generated"]["usage"] = usage.as_dict(writer.price)
    return record


# Korrekturrunde (docs/texte.md, Korrektur)


def rule_fails(record: dict) -> list[dict]:
    """Befunde der Regeln mit Stufe fail, ohne Befunde zur KI-Prüfung (ai_*)."""
    return [
        x
        for x in (record.get("checks") or {}).get("rules") or []
        if x.get("level") == "fail" and not str(x.get("check", "")).startswith("ai_")
    ]


def correction_targets(fails: list[dict], where: dict[str, tuple[str, str, int]]) -> list[str]:
    """Satz-IDs, die der Schreiber ändern darf, in der Reihenfolge der Texte.

    Ein Befund zu einem Satz gibt diesen Satz frei, ein Befund zu einem ganzen Text (z. B.
    too_long) alle Sätze dieses Texts. Leer, wenn ein Befund keinen Satz betrifft (z. B.
    quote_not_found, missing_text): Den kann eine Korrektur der Sätze nicht beheben.
    """
    wanted: set[str] = set()
    for x in fails:
        lang, kind = x.get("lang"), x.get("text")
        ids = [i for i, (la, ki, _) in where.items() if (la, ki) == (lang, kind)]
        if x.get("sentence") is not None:
            ids = [i for i in ids if where[i][2] == x["sentence"]]
        if not lang or not kind or not ids:
            return []
        wanted |= set(ids)
    return [i for i in where if i in wanted]


def correction_schema(ids: list[str], fact_ids: list[str]) -> dict:
    """Schema des Korrekturauftrags: pro freigegebenem Satz die Sätze, die an seine Stelle
    treten, mit Fakten nur aus der Belegliste."""
    sentence = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "facts": {"type": "array", "items": {"type": "string", "enum": list(fact_ids)}},
        },
        "required": ["text", "facts"],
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
                        "replacement": {"type": "array", "items": sentence},
                    },
                    "required": ["id", "replacement"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["sentences"],
        "additionalProperties": False,
    }


def _correction_validator(ids: list[str], fact_ids: list[str]):
    """Erzwingt im Code, was der Auftrag verlangt: nur freigegebene Sätze, jeder genau
    einmal, jeder neue Satz mit Text und mindestens einem Fakt aus der Belegliste."""

    def validate(data: dict) -> None:
        items = data["sentences"]
        if not isinstance(items, list):
            raise ValueError("sentences ist keine Liste")
        seen: set[str] = set()
        for x in items:
            if not isinstance(x, dict):
                raise ValueError("Eintrag in sentences ist kein Objekt")
            sid = x.get("id")
            if sid not in ids:
                raise ValueError(f"Satz {sid!r} darf nicht geändert werden")
            if sid in seen:
                raise ValueError(f"{sid} doppelt")
            if not isinstance(x.get("replacement"), list):
                raise ValueError(f"{sid}: replacement ist keine Liste")
            for s in x["replacement"]:
                if not isinstance(s, dict):
                    raise ValueError(f"{sid}: Satz ist kein Objekt")
                if not isinstance(s.get("text"), str) or not s["text"].strip():
                    raise ValueError(f"{sid}: Satz ohne Text")
                facts = s.get("facts")
                if not isinstance(facts, list) or not facts:
                    raise ValueError(f"{sid}: Satz ohne Fakten")
                unknown = [str(i) for i in facts if i not in fact_ids]
                if unknown:
                    raise ValueError(f"{sid}: Fakten nicht in der Belegliste: {', '.join(unknown)}")
            seen.add(sid)
        missing = [i for i in ids if i not in seen]
        if missing:
            raise ValueError(f"ohne Eintrag: {', '.join(missing)}")

    return validate


def _term_hint(settings: TextSettings, lang: str | None, detail: str) -> str:
    """Neutrale Alternative aus config/texts.yaml zu einem gefundenen Begriff."""
    for t in settings.banned_terms(lang or "") + settings.loaded_terms(lang or ""):
        if t.get("instead") and re.search(t["term"], detail, flags=re.IGNORECASE):
            return f", stattdessen: {t['instead']}"
    return ""


def correction_messages(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    fails: list[dict],
    targets: list[str],
) -> tuple[str, str]:
    """Auftrag an den Schreiber: Belegliste, alle eigenen Sätze (alle Sprachen und Fassungen,
    damit sie übereinstimmen), die Befunde und die IDs der Sätze, die er ändern darf."""
    attribution = settings.raw.get("attribution") or {}
    system = render(
        settings.prompts["correct"],
        teaser_max_chars=settings.limit("teaser", "max_chars"),
        summary_min_sentences=settings.limit("summary", "min_sentences"),
        summary_max_sentences=settings.limit("summary", "max_sentences"),
        summary_max_chars=settings.limit("summary", "max_chars"),
        easy_min_sentences=settings.limit("summaryEasy", "min_sentences"),
        easy_max_sentences=settings.limit("summaryEasy", "max_sentences"),
        easy_max_chars=settings.limit("summaryEasy", "max_chars"),
        easy_max_words=settings.limit("summaryEasy", "max_words_per_sentence"),
        attribution_fields=", ".join(attribution.get("fields") or []) or "keines",
        attribution_markers="; ".join(
            f"{lang}: {', '.join(words)}"
            for lang, words in (attribution.get("markers") or {}).items()
        )
        or "keine",
        language_rules="\n".join(
            f"- {settings.raw['language_rules'][lang]['name']}: "
            f"{settings.raw['language_rules'][lang]['rules']}"
            for lang in settings.languages
        ),
    )
    lines = []
    for sid, (lang, kind, n) in sentence_ids(record, settings).items():
        s = record["texts"][lang][kind][n - 1]
        lines.append(f"[{sid}] {s['text']}")
        lines.append(f"    Fakten: {', '.join(s.get('facts') or []) or 'keine'}")
    problems = []
    for x in fails:
        where = ".".join(str(x[k]) for k in ("lang", "text", "sentence") if x.get(k) is not None)
        if x.get("sentence") is None:
            where += " (ganzer Text)"
        hint = _term_hint(settings, x.get("lang"), x.get("detail", ""))
        if x["check"] in ("banned_term", "loaded_term") and hint:
            problems.append(f"- {where}: {x['check']} ({x.get('detail', '')}{hint})")
        else:
            problems.append(f"- {where}: {x['check']} ({x.get('detail', '')})")
    user = (
        f"{_official(src, 'de')}\n\nBelegliste (geprüft):\n{_belegliste(record['facts'])}\n\n"
        "Deine Sätze:\n"
        + "\n".join(lines)
        + "\n\nBefunde der Regelprüfung:\n"
        + "\n".join(problems)
        + f"\n\nÄndern darfst du nur diese Sätze: {', '.join(targets)}"
    )
    return system, user


def apply_correction(
    record: dict, data: dict, settings: TextSettings
) -> tuple[int, dict[str, int]]:
    """Setzt die Antwort ein: Jeder freigegebene Satz wird durch seine Sätze ersetzt (nach
    der Bereinigung der Belegmarken), alle übrigen bleiben unverändert. Ergebnis: Anzahl
    geänderter Sätze und entfernte Belegmarken."""
    replace = {
        x["id"]: [
            {"text": s["text"].strip(), "facts": list(dict.fromkeys(str(i) for i in s["facts"]))}
            for s in x["replacement"]
        ]
        for x in data["sentences"]
    }
    fields = ["title", *settings.source_fields]
    changed = 0
    markers = {"removed": 0, "split": 0}
    for lang in settings.languages:
        for kind in TEXT_KINDS:
            old = record["texts"].get(lang, {}).get(kind)
            if not old:
                continue
            new = []
            for n, s in enumerate(old, start=1):
                sid = f"{lang}.{kind}.{n}"
                if sid not in replace:
                    new.append(s)
                    continue
                items, stats = clean_sentences(replace[sid], fields, settings.abbreviations(lang))
                for key in markers:
                    markers[key] += stats[key]
                if items != [s]:
                    changed += 1
                new.extend(items)
            record["texts"][lang][kind] = new
    return changed, markers


def correct_record(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    names,
    usage: Usage,
) -> None:
    """Korrekturrunde: Hat der Text Befunde der Regeln mit Stufe fail, korrigiert das
    schreibende Modell die betroffenen Sätze, höchstens correction.max_rounds Mal. Danach
    laufen alle Regeln neu. Festgehalten in generated.correction (P8); der Text vor der
    Korrektur wird nicht gespeichert, die Befunde reichen. Scheitert der Auftrag, bleibt der
    Text unverändert (und gesperrt), der Verbrauch zählt."""
    rounds = changed = 0
    before: list[dict] | None = None
    error = None
    markers = {"removed": 0, "split": 0}
    for _ in range(settings.correction_rounds):
        fails = rule_fails(record)
        targets = correction_targets(fails, sentence_ids(record, settings))
        if not fails or not targets:
            break
        if before is None:
            before = [dict(x) for x in fails]
        fact_ids = [x["id"] for x in record["facts"]]
        system, user = correction_messages(src, record, settings, fails, targets)
        rounds += 1
        try:
            data, u = client.complete_json(
                writer,
                system,
                user,
                correction_schema(targets, fact_ids),
                "correction",
                _correction_validator(targets, fact_ids),
            )
        except ModelError as e:
            usage.add(e.usage)
            error = str(e)
            break
        usage.add(u)
        n, stats = apply_correction(record, data, settings)
        changed += n
        for key in markers:
            markers[key] += stats[key]
        apply_rule_checks(record, settings, src, names)
    if not rounds:
        return
    if markers["removed"]:
        old = record["generated"].get("markers") or {"removed": 0, "split": 0}
        record["generated"]["markers"] = {k: old.get(k, 0) + markers[k] for k in markers}
    record["generated"]["correction"] = {
        "rounds": rounds,
        "before": before,
        "changedSentences": changed,
    }
    if error:
        record["generated"]["correction"]["error"] = error


def sentence_ids(record: dict, settings: TextSettings) -> dict[str, tuple[str, str, int]]:
    """ID jedes zu prüfenden Satzes (Sprache.Text.Nummer, ab 1) -> (Sprache, Text, Nummer)."""
    out = {}
    for lang in settings.languages:
        for kind in TEXT_KINDS:
            for n, _ in enumerate(record["texts"].get(lang, {}).get(kind, []), start=1):
                out[f"{lang}.{kind}.{n}"] = (lang, kind, n)
    return out


def check_messages(
    src: BusinessSource, record: dict, settings: TextSettings, only: list[str] | None = None
) -> tuple[str, str]:
    """Auftrag an die KI-Prüfung: ganze deutsche Quelle (alle Felder), Belegliste und jeder
    Satz mit seiner ID und den Zitaten seiner Fakten. only: nur diese Sätze (Nachfrage)."""
    limit = settings.raw["source"]["max_chars_per_field"]
    facts = {x["id"]: x for x in record["facts"]}
    texts = []
    for sid, (lang, kind, n) in sentence_ids(record, settings).items():
        if only is not None and sid not in only:
            continue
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


def _take_verdict(x: dict, text: str, found: dict, problem: set) -> None:
    """Übernimmt ein Urteil; Befunde, deren Wörter nicht im Satz stehen, gekennzeichnet."""
    for y in x["findings"]:
        if not quoted_in_sentence(y.get("words"), text):
            y["explanation"] = "Zitat steht nicht im Satz. " + y.get("explanation", "")
    found[x["id"]] += x["findings"]
    if x["verdict"] == "problem":
        problem.add(x["id"])


def ai_check(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient,
    checker_info: dict | None = None,
) -> dict:
    """KI-Prüfung mit einem Modell einer anderen Familie als das schreibende.

    Jeder Satz bekommt ein Urteil. Fehlen in der Antwort Urteile oder nennt ein Befund in
    words Wörter, die nicht im Satz stehen (dieses Urteil wird verworfen), folgen höchstens
    ai_check.follow_up_rounds Nachfragen nur mit diesen Sätzen; die Urteile werden
    zusammengeführt. In der letzten Runde bleibt ein Befund mit falschem Zitat stehen,
    gekennzeichnet; ebenso ein verworfenes Urteil, zu dem die Nachfrage keines mehr liefert.
    Fehlen danach noch Urteile, gilt das Geschäft als nicht geprüft
    (ModelError, der Verbrauch aller Aufrufe zählt). Gespeichert werden die Befunde; ein
    Urteil «problem» ohne Befund wird als ai_other festgehalten, Befunde bei «ok» bleiben (P8)."""
    writer_family = (record.get("generated") or {}).get("writer", {}).get("family")
    if writer_family and writer_family == checker.family:
        raise ValueError(f"{checker.key} gehört zur selben Familie wie das schreibende Modell")
    where = sentence_ids(record, settings)
    ids = list(where)
    found: dict[str, list[dict]] = {i: [] for i in ids}
    problem: set[str] = set()
    usage = Usage()
    asked = ids
    follow_up = {"rounds": 0, "sentences": 0}
    unquoted_total = 0
    held: dict[str, dict] = {}  # verworfene Urteile, falls die Nachfrage keines liefert
    rounds = 1 + settings.check_follow_up_rounds
    for attempt in range(rounds):
        if attempt:
            follow_up["rounds"] += 1
            follow_up["sentences"] += len(asked)
            system, user = check_messages(src, record, settings, only=asked)
            user += (
                "\n\nNachfrage: In der ersten Antwort fehlte für diese Sätze ein Urteil, oder "
                "ein Befund nannte in words Wörter, die nicht im Satz stehen. Gib für jeden Satz "
                "genau ein Urteil ab. Zitiere in words nur Wörter, die wörtlich im Satz stehen."
            )
        else:
            system, user = check_messages(src, record, settings)
        try:
            data, u = client.complete_json(
                checker, system, user, check_schema(asked), "check", _check_validator(asked)
            )
        except ModelError as e:
            usage.add(e.usage)
            e.usage = usage  # alle Aufrufe dieses Geschäfts zählen zum Kostendeckel
            raise
        usage.add(u)
        last = attempt == rounds - 1
        retry: set[str] = set()
        for x in data["sentences"]:
            lang, kind, n = where[x["id"]]
            text = record["texts"][lang][kind][n - 1]["text"]
            unquoted = [y for y in x["findings"] if not quoted_in_sentence(y.get("words"), text)]
            if unquoted and not last:
                # Befund mit Wörtern, die nicht im Satz stehen: Urteil verwerfen und nachfragen.
                # In der letzten Runde bleibt er stehen und sperrt (P8), gekennzeichnet.
                retry.add(x["id"])
                held[x["id"]] = x
                unquoted_total += len(unquoted)
                continue
            _take_verdict(x, text, found, problem)
            held.pop(x["id"], None)
        judged = {x["id"] for x in data["sentences"]} - retry
        asked = [i for i in asked if i not in judged]
        if not asked:
            break
    for sid in [i for i in asked if i in held]:
        lang, kind, n = where[sid]
        _take_verdict(held[sid], record["texts"][lang][kind][n - 1]["text"], found, problem)
        asked.remove(sid)
    if asked:
        raise ModelError(f"{checker.key}: ohne Urteil: {', '.join(asked)}", usage)
    findings = []
    for sid in ids:
        lang, kind, n = where[sid]
        items = found[sid] or (
            [{"issue": "other", "explanation": "Urteil «problem» ohne Angabe eines Befunds"}]
            if sid in problem
            else []
        )
        for x in items:
            words = (x.get("words") or "").strip()
            detail = x["explanation"].strip()
            findings.append(
                {
                    "check": f"ai_{x['issue']}" if x.get("issue") in ISSUES else "ai_other",
                    "lang": lang,
                    "text": kind,
                    "sentence": n,
                    "detail": f"«{words}»: {detail}" if words else detail,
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
    if unquoted_total:
        follow_up["unquoted"] = unquoted_total
    if follow_up["rounds"]:
        record["checks"]["ai"]["followUp"] = follow_up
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
