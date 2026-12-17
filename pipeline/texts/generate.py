"""Erzeugt die KI-Texte eines Geschäfts (docs/texte.md, Ablauf).

1. Belegliste: Fakten mit wörtlichen Zitaten aus der deutschen Quelle. Der Code prüft
   jedes Zitat gegen das Quellfeld; Fakten ohne gefundenes Zitat fallen weg.
2. Deutsche Texte aus der geprüften Belegliste. Jeder Satz nennt seine Fakten. Danach die
   regelbasierten Prüfungen (checks.py); Befunde fail korrigiert das schreibende Modell
   einmal (correct_record).
3. Übersetzung der deutschen Fassung nach fr und it, Satz für Satz (translate_record).
   Anzahl Sätze und Fakten übernimmt der Code aus der deutschen Fassung. Regelbefunde fail
   in fr oder it lösen einmal eine neue Übersetzung der betroffenen Sätze aus.
4. KI-Prüfung mit einem Modell einer anderen Familie (ai_check), mit Nachfrage für Sätze
   ohne Urteil (mit ai_check.confirm auch einer zweiten Meinung zu jedem Befund). Die
   Befunde korrigiert review_record einmal, danach Regeln und KI-Prüfung noch einmal.
"""

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from ..paths import DATA
from . import glossary as gloss
from .checks import (
    FACTS_ERROR,
    ai_current,
    apply_rule_checks,
    facts_error_count,
    fail_findings,
    hand_languages,
    intervened_kinds,
    kind_hash,
    kind_hashes,
    machine_sentence,
    quote_numbers,
    released_kinds,
    sentence_numbers,
    stale_languages,
    texts_hash,
    translate_targets,
    unchecked_translations,
)
from .llm import AnswerPending, EndpointError, LlmClient, ModelError, Usage
from .markers import clean_sentences, marker_pattern
from .reasons import (
    UNCLEAR,
    UNCLEAR_CHECK,
    UNQUOTED,
    as_dismissed,
    as_unclear,
    ok_sentence,
    reason_outcome,
)
from .settings import TEXT_KINDS, TRANSLATION_KINDS, Model, TextSettings, render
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
# Befunde der KI-Prüfung (seit 0.12.0 eine enge Frage pro Satz, Messung 12.12.2026):
# contradiction widerspricht den Zitaten (fr, it: dem deutschen Satz), new_fact behauptet eine
# Tatsache, die dort nicht steht. Gespeichert als ai_contradiction, ai_new_fact. Die übrigen
# Namen stehen in Dateien früherer Prüfungen (bis 0.11.0).
VERDICTS = ("ok", "contradiction", "new_fact")
ISSUES = (
    "contradiction",
    "new_fact",
    "unsupported",
    "number",
    "unattributed",
    "evaluative",
    "person_name",
    "decision",
    "translation",
    "other",
)


def check_schema(ids: list[str], kinds: bool = False) -> dict:
    """Schema der KI-Prüfung: genau ein Urteil pro Satz, mit den IDs der zu prüfenden Sätze.
    «ok» heisst: kein Befund, auch mit words oder reason. de (ohne kinds): id, reason,
    verdict, words, damit das Modell zuerst begründet (seit texts.yaml 0.19.6,
    check_messages). kinds: fr und it wie bisher id, verdict, kind, words, reason, mit der Art
    der Abweichung (TRANSLATION_KINDS, bei «ok» "none"). Die Antwort wird nach Namen gelesen,
    die Reihenfolge der Felder in ihr spielt keine Rolle."""
    item: dict = {"id": {"type": "string", "enum": list(ids)}}
    if not kinds:
        item["reason"] = {"type": "string"}
    item["verdict"] = {"type": "string", "enum": list(VERDICTS)}
    if kinds:
        item["kind"] = {"type": "string", "enum": ["none", *TRANSLATION_KINDS]}
    item["words"] = {"type": "string"}
    if kinds:
        item["reason"] = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": item,
                    "required": list(item),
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


def _check_validator(ids: list[str], kinds: bool = False):
    """Prüft die Antwort der KI-Prüfung: keine fremden IDs, jedes Urteil vollständig, mit
    kinds bei einem Befund eine Art aus TRANSLATION_KINDS. Fehlende Urteile sind kein Fehler
    der Antwort: Für sie folgt eine Nachfrage (ai_check)."""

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
                raise ValueError(f"{x['id']}: verdict muss ok, contradiction oder new_fact sein")
            for key in ("words", "reason"):
                if not isinstance(x.get(key, ""), str):
                    raise ValueError(f"{x['id']}: {key} ist kein Text")
            if kinds and x["verdict"] != "ok" and x.get("kind") not in TRANSLATION_KINDS:
                raise ValueError(
                    f"{x['id']}: kind muss bei einem Befund eines von "
                    f"{', '.join(TRANSLATION_KINDS)} sein"
                )

    return validate


def _as_findings(x: dict, settings: TextSettings) -> dict:
    """Urteil der engen Prüfung in der inneren Form (verdict ok/problem, findings). Seit
    texts.yaml 0.20.4 mit der Begründung ausgewertet (reasons.py): Ist der letzte Satz von
    reason nur ein Urteil ok (ok_sentence), gilt ok, und der Befund steht unter dismissed (mit
    dem Satz unter okSentence); zeigt reason eine Selbstkorrektur (reason_outcome), trägt der
    Befund unclear (später ai_unclear, ohne Nachfrage). reason bleibt unverändert."""
    if x["verdict"] == "ok":
        return {"id": x["id"], "verdict": "ok", "findings": []}
    reason = (x.get("reason") or "").strip()
    finding = {"issue": x["verdict"], "words": x.get("words") or "", "explanation": reason}
    if x.get("kind") in TRANSLATION_KINDS:
        finding["kind"] = x["kind"]
    sentence = ok_sentence(reason, settings)
    if sentence is not None:
        return {
            "id": x["id"],
            "verdict": "ok",
            "findings": [],
            "dismissed": [{**finding, "okSentence": sentence}],
        }
    if reason_outcome(reason, settings) == UNCLEAR:
        finding["unclear"] = True
    return {"id": x["id"], "verdict": "problem", "findings": [finding]}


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
    if src.authority.get(lang):
        lines.append(f"Zuständige Behörde (amtlich): {src.authority[lang]}")
    return "\n".join(lines)


def _glossary_block(src: BusinessSource, langs: list[str], rules: bool = False) -> str:
    """Begriffsliste des Geschäfts für einen Auftrag, leer ohne Einträge. rules: mit den
    Merkmalen der Bundesstellen für Aufträge zum Schreiben, Übersetzen und Korrigieren
    (glossary.prompt_block); den alten Namen mit dem heutigen nennt jeder Auftrag."""
    lines = gloss.prompt_block(src.glossary, langs, rules)
    if not lines:
        return ""
    return f"\n\nBegriffsliste (amtliche Bezeichnungen der Parlamentsdienste):\n{lines}"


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


NAME_IN_FACT = "Zitat oder Aussage nennt ein Ratsmitglied, wähle eine Stelle ohne Namen"


def too_few_facts(record: dict | None, settings: TextSettings) -> int | None:
    """Anzahl geprüfter Fakten, wenn record["error"] genau FACTS_ERROR (checks.py) ist und die
    Zahl unter facts.min liegt, sonst None (seit texts.yaml 0.20.3, K44)."""
    n = facts_error_count((record or {}).get("error"))
    if n is None or n >= settings.raw["facts"]["min"]:
        return None
    return n


def verify_facts(
    facts: list[dict], src: BusinessSource, settings: TextSettings, names=None
) -> tuple[list[dict], list[dict]]:
    """Teilt die Fakten in geprüfte und verworfene. Geprüft = Zitat steht wörtlich im Feld
    und nennt (mit names) kein Ratsmitglied: Die Website zeigt das Zitat beim Satz, und Namen
    einzelner Ratsmitglieder erscheinen nicht im Export (12.12.2026, 25.3246)."""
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
        named = names is not None and bool(names.search(quote) or names.search(x["statement"]))
        if named and not reason:
            reason = NAME_IN_FACT
        item = {
            "id": x["id"],
            "field": x["field"],
            "lang": "de",
            "statement": x["statement"].strip(),
            "quote": quote,
        }
        if named:
            # Ohne Zitat und Aussage gespeichert, was auch immer der Grund ist: Die Datei ist
            # öffentlich
            rejected.append({**item, "statement": "", "quote": "", "reason": reason})
        elif reason:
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
        lines += [
            f"- {x['id']} (Feld {x['field']}): {x['reason']}"
            if x["reason"] == NAME_IN_FACT or not x["quote"]
            else f"- {x['id']}: {x['reason']}: «{x['quote']}»"
            for x in rejected
        ]
        lines.append("Zitiere Zeichen für Zeichen aus dem genannten Feld.")
    if needs_position(src) and not any(x["field"] in POSITION_FIELDS for x in facts):
        lines.append(
            "Es fehlt ein Fakt zum Antrag des Bundesrats. Nimm einen Fakt aus dem Feld "
            "responseProposal oder response auf."
        )
    return "\n".join(lines)


def _belegliste(facts: list[dict]) -> str:
    """Belegliste für einen Auftrag. Ein Beleg von Hand (seit 0.20.1, Stelle im amtlichen Text
    markiert) hat keine Aussage: dann nur Feld und Zitat."""
    return "\n".join(
        f"- {x['id']} (Feld {x['field']}): {x['statement']} (Zitat: «{x['quote']}»)"
        if x.get("statement")
        else f"- {x['id']} (Feld {x['field']}): Zitat «{x['quote']}»"
        for x in facts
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
    user += _glossary_block(src, [lang], rules=True)
    if lang != settings.base_language:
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
    """Belegliste, deutsche Texte und Übersetzungen für ein Geschäft, mit regelbasierten
    Prüfungen und höchstens einer Korrektur der deutschen Fassung und einer neuen
    Übersetzung der Sätze mit Regelbefund (docs/texte.md, Ablauf)."""
    usage = Usage()
    base = settings.base_language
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
            "fields": src.field_names(base),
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
    if src.glossary:
        # Begriffsliste dieses Geschäfts mit Herkunft (P8); Grundlage von glossary_term
        record["generated"]["glossaryVersion"] = gloss.version()
        record["generated"]["glossary"] = gloss.record_entries(src.glossary)
    try:
        system, user = facts_messages(src, settings)
        data, u = client.complete_json(writer, system, user, FACTS_SCHEMA, "facts", _validate_facts)
        usage.add(u)
        facts, rejected = verify_facts(data["facts"], src, settings, names)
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
            facts, rejected = verify_facts(data["facts"], src, settings, names)
        record["facts"] = facts
        if rejected:
            record["rejectedFacts"] = rejected
        if len(facts) < settings.raw["facts"]["min"]:
            raise ModelError(FACTS_ERROR.format(n=len(facts)))
        fields = ["title", *settings.source_fields]
        markers = {"removed": 0, "split": 0}
        system, user = write_messages(src, facts, base, settings)
        data, u = client.complete_json(writer, system, user, TEXTS_SCHEMA, "texts", _validate_texts)
        usage.add(u)
        record["texts"][base] = {}
        for kind in TEXT_KINDS:
            items = [
                {"text": s["text"].strip(), "facts": [str(i) for i in s["facts"]]}
                for s in data[kind]
            ]
            # Belegmarken im Text (docs/texte.md, Belegmarken)
            items, stats = clean_sentences(items, fields, settings.abbreviations(base))
            record["texts"][base][kind] = items
            for key in markers:
                markers[key] += stats[key]
        if markers["removed"]:
            record["generated"]["markers"] = markers
    except ModelError as e:
        usage.add(e.usage)  # Verbrauch der gescheiterten Versuche zählt zum Kostendeckel
        record["error"] = str(e)
    record["generated"]["usage"] = usage.as_dict(writer.price)
    apply_rule_checks(record, settings, src, names)
    if record.get("error"):
        return record
    # Korrektur der deutschen Fassung, dann Übersetzung; der Verbrauch zählt zum Schreiben
    correct_record(src, record, settings, writer, client, names, usage, langs=[base])
    held = untranslated_reason(record, settings)
    if held:
        # Deutsche Fassung bleibt gesperrt: keine Übersetzung, keine KI-Prüfung (Kosten)
        record["generated"]["translation"] = {"from": base, "languages": [], "skipped": held}
        record["generated"]["usage"] = usage.as_dict(writer.price)
        apply_rule_checks(record, settings, src, names)
        return record
    try:
        translate_record(src, record, settings, writer, client, usage)
    except ModelError as e:
        usage.add(e.usage)
        record["error"] = str(e)
    else:
        apply_rule_checks(record, settings, src, names)
        retranslate_fails(src, record, settings, writer, client, names, usage)
    record["generated"]["usage"] = usage.as_dict(writer.price)
    apply_rule_checks(record, settings, src, names)
    return record


# Übersetzung (docs/texte.md, Übersetzung)


def untranslated_reason(record: dict, settings: TextSettings) -> str | None:
    """Grund, die Übersetzung auszulassen: Mit Korrektur (correction.enabled) hat die deutsche
    Fassung nach der Regelkorrektur noch Befunde fail (Regeln, Sprache de). Mit Freigabe pro
    Textart (release.per_kind) nur, wenn sie das ganze Geschäft sperren (released_kinds: ein
    Befund im Teaser oder ohne Textart): Sonst würde eine fehlerfreie Textart ohne Übersetzung
    nie frei. Übersetzung und KI-Prüfung würden nur kosten. None = übersetzen."""
    if not settings.correction_rounds:
        return None
    base = settings.base_language
    fails = [x for x in rule_fails(record) if x.get("lang") == base]
    if not fails:
        return None
    blocked = {x.get("text") for x in fails}
    if settings.release_per_kind and None not in blocked and "teaser" not in blocked:
        return None
    checks = sorted({x["check"] for x in fails})
    return f"deutsche Fassung nach der Korrektur mit Befund fail: {', '.join(checks)}"


def translation_resumable(record: dict | None, settings: TextSettings, writer_key: str) -> bool:
    """Übersetzung nachholen (seit texts.yaml 0.20.3, Entscheid der Redaktion vom 17.12.2026,
    K43)? Wahr, wenn die Übersetzung ausgelassen wurde (generated.translation.skipped), die
    Datei kein error hat, deutsche Sätze, review.status unreviewed, keinen Eingriff von Hand
    (review.kinds approved oder rejected) und das Schreibmodell writer_key, wenn kein
    Fehlversuch mit den heutigen Prompts festgehalten ist (translation.resumeFailed.promptHash
    gleich settings.prompt_hash) und wenn untranslated_reason mit den heutigen Regeln keinen
    Grund mehr nennt. Die Befunde in checks.rules müssen vorher mit den heutigen Regeln
    gerechnet sein (apply_rule_checks)."""
    if not record:
        return False
    gen = record.get("generated") or {}
    translation = gen.get("translation") or {}
    if not translation.get("skipped") or record.get("error"):
        return False
    if (translation.get("resumeFailed") or {}).get("promptHash") == settings.prompt_hash:
        return False
    if not any((record.get("texts") or {}).get(settings.base_language, {}).values()):
        return False
    if (record.get("review") or {}).get("status", "unreviewed") != "unreviewed":
        return False
    if intervened_kinds(record) or (gen.get("writer") or {}).get("key") != writer_key:
        return False
    return untranslated_reason(record, settings) is None


def resume_translation(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    names=None,
    writer_info: dict | None = None,
    today: str | None = None,
) -> dict:
    """Holt eine ausgelassene Übersetzung nach (translation_resumable) und gibt die neue Fassung
    zurück: Alle Textarten werden übersetzt wie nach dem Schreiben (translate_record, danach
    Regeln und einmal neue Übersetzung bei Regelbefunden), translation.skipped und ein früherer
    translation.resumeFailed fallen weg.

    generated.translation.resumed hält den Auftrag fest wie generated das Schreiben (P8): date,
    skipped (der frühere Grund), writer (Modell wie generated.writer), configVersion,
    promptVersion, promptHash, glossaryVersion, glossary (die heutige Begriffsliste des
    Geschäfts, mit der übersetzt wurde, auch leer) und usage. Die übrigen Angaben unter
    generated bleiben die des Schreibens. Die Regeln, die fr und it mit dem deutschen Satz
    vergleichen, nehmen danach resumed.glossary (checks.rule_glossary). generated.usage zählt
    den Verbrauch dazu. Die KI-Prüfung folgt im Lauf wie bei jedem ungeprüften Text.

    Liefert die Übersetzung keine gültige Antwort, geht der ModelError mit dem ganzen
    Verbrauch (e.usage) an den Aufrufer, und die übergebene Datei bleibt, wie sie war
    (gearbeitet wird an einer Kopie; den Fehlversuch hält resume_failed fest); ebenso
    AnswerPending im Ablauf «chat»."""
    record = copy.deepcopy(record)
    usage = Usage()
    previous = record["generated"]["translation"].get("skipped")
    old_usage = record["generated"].get("usage")
    try:
        translate_record(src, record, settings, writer, client, usage)
    except ModelError as e:
        usage.add(e.usage)
        raise ModelError(str(e), usage) from e
    resumed = {
        "date": today or date.today().isoformat(),
        "skipped": previous,
        "writer": writer_info or writer.describe(),
        "configVersion": settings.version,
        "promptVersion": settings.prompt_version,
        "promptHash": settings.prompt_hash,
        "glossaryVersion": gloss.version(),
        "glossary": gloss.record_entries(src.glossary),
    }
    record["generated"]["translation"]["resumed"] = resumed
    apply_rule_checks(record, settings, src, names)
    retranslate_fails(src, record, settings, writer, client, names, usage)
    resumed["usage"] = usage.as_dict(writer.price)
    record["generated"]["usage"] = _merge_usage(old_usage, usage.as_dict(), writer.price)
    return apply_rule_checks(record, settings, src, names)


def resume_failed(
    record: dict,
    settings: TextSettings,
    writer: Model,
    error: ModelError,
    today: str | None = None,
) -> dict:
    """Fehlversuch beim Nachholen der Übersetzung (resume_translation ohne gültige Antwort,
    seit 0.20.3): Kopie der Datei mit generated.translation.resumeFailed {date, promptHash,
    error, usage}; skipped bleibt, Texte und Prüfungen bleiben, generated.usage zählt den
    Verbrauch dazu. Mit demselben promptHash versucht kein Lauf es wieder
    (translation_resumable), erst nach einer Änderung der Prompts."""
    record = copy.deepcopy(record)
    gen = record["generated"]
    gen["translation"]["resumeFailed"] = {
        "date": today or date.today().isoformat(),
        "promptHash": settings.prompt_hash,
        "error": str(error),
        "usage": error.usage.as_dict(writer.price),
    }
    gen["usage"] = _merge_usage(gen.get("usage"), error.usage.as_dict(), writer.price)
    return record


def translation_schema(ids: list[str]) -> dict:
    """Schema der Übersetzung: pro ID genau ein Text. Fakten und Anzahl Sätze übernimmt der
    Code aus der deutschen Fassung."""
    return {
        "type": "object",
        "properties": {
            "sentences": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "enum": list(ids)},
                        "text": {"type": "string"},
                    },
                    "required": ["id", "text"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["sentences"],
        "additionalProperties": False,
    }


def _translation_validator(ids: list[str]):
    """Jede ID genau einmal, keine fremde, jeder Text nicht leer."""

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
                raise ValueError(f"unbekannte Satz-ID {sid!r}")
            if sid in seen:
                raise ValueError(f"{sid} doppelt")
            if not isinstance(x.get("text"), str) or not x["text"].strip():
                raise ValueError(f"{sid}: Satz ohne Text")
            seen.add(sid)
        missing = [i for i in ids if i not in seen]
        if missing:
            raise ValueError(f"ohne Übersetzung: {', '.join(missing)}")

    return validate


def _base_id(sid: str, base: str) -> str:
    """ID des deutschen Satzes zu einer Satz-ID der Übersetzung (fr.summary.2 -> de.summary.2)."""
    return base + sid[sid.index(".") :]


def _attribution_note(sentence: dict, record: dict, settings: TextSettings, lang: str) -> str:
    """Hinweis im Übersetzungsauftrag, wenn der Satz eine Zuschreibung braucht."""
    fields = set((settings.raw.get("attribution") or {}).get("fields") or [])
    facts = {x["id"]: x for x in record.get("facts") or []}
    if not any((facts.get(i) or {}).get("field") in fields for i in sentence.get("facts") or []):
        return ""
    phrases = (settings.raw.get("attribution") or {}).get("phrases") or []
    example = next((p.get(lang) for p in phrases if p.get(lang)), None)
    return f", Zuschreibung erhalten{f' («{example}»)' if example else ''}"


def translation_messages(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    lang: str,
    ids: list[str],
    hints: dict[str, list[str]] | None = None,
) -> tuple[str, str]:
    """Auftrag zur Übersetzung der deutschen Sätze ids (IDs der Zielsprache) nach lang: amtliche
    Angaben und amtlicher Text in der Zielsprache, Begriffsliste, jeder deutsche Satz mit ID.
    hints: Befunde zu einer früheren Übersetzung eines Satzes (neue Übersetzung)."""
    base = settings.base_language
    rules = settings.raw["language_rules"][lang]
    attribution = settings.raw.get("attribution") or {}
    terms = settings.banned_terms(lang) + settings.loaded_terms(lang)
    banned = "; ".join(
        f"«{_readable(t['term'])}» ({t['instead']})" for t in terms if t.get("instead")
    )
    phrases = "; ".join(
        f"«{p[base]}» -> «{p[lang]}»"
        for p in attribution.get("phrases") or []
        if p.get(base) and p.get(lang)
    )
    system = render(
        settings.prompts["translate"],
        language=rules["name"],
        language_rules=rules["rules"],
        teaser_max_chars=settings.limit("teaser", "max_chars"),
        summary_max_chars=settings.limit("summary", "max_chars"),
        easy_max_chars=settings.limit("summaryEasy", "max_chars"),
        easy_max_words=settings.limit("summaryEasy", "max_words_per_sentence"),
        attribution_phrases=phrases or "keine",
        attribution_markers=", ".join((attribution.get("markers") or {}).get(lang) or [])
        or "keine",
        banned_terms=banned or "keine",
    )
    where = sentence_ids(record, settings)
    lines = []
    for sid in ids:
        _, kind, n = where[_base_id(sid, base)]
        s = record["texts"][base][kind][n - 1]
        lines.append(f"[{sid}] ({kind}{_attribution_note(s, record, settings, lang)}) {s['text']}")
    limit = settings.raw["source"]["max_chars_per_field"]
    user = f"{_official(src, lang)}" + _glossary_block(src, [base, lang], rules=True)
    block = _source_block(src, lang, limit, with_title=False)
    if block:
        user += (
            f"\n\nAmtlicher Text in der Zielsprache, nur für Begriffe und Bezeichnungen:\n\n{block}"
        )
    user += "\n\nDeutsche Sätze:\n" + "\n".join(lines)
    if hints:
        user += "\n\nBefunde zur bisherigen Übersetzung dieser Sätze:\n" + "\n".join(
            f"- {sid}: {h}" for sid in ids for h in hints.get(sid, [])
        )
    user += f"\n\nZu übersetzen: {', '.join(ids)}"
    return system, user


def _translate(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    usage: Usage,
    lang: str,
    ids: list[str],
    hints: dict[str, list[str]] | None = None,
) -> dict[str, str]:
    """Ein Übersetzungsauftrag: ID der Zielsprache -> Text. Der Verbrauch zählt zu usage,
    auch bei einem Fehler (ModelError mit dem Verbrauch aller Versuche)."""
    system, user = translation_messages(src, record, settings, lang, ids, hints)
    try:
        data, u = client.complete_json(
            writer,
            system,
            user,
            translation_schema(ids),
            "translation",
            _translation_validator(ids),
        )
    except ModelError as e:
        usage.add(e.usage)
        e.usage = Usage()  # schon gezählt
        raise
    usage.add(u)
    return {x["id"]: x["text"].strip() for x in data["sentences"]}


def _set_translation(record: dict, settings: TextSettings, sid: str, text: str) -> None:
    """Setzt einen übersetzten Satz; die Fakten kommen aus dem deutschen Satz."""
    lang, kind, n = sid.split(".")
    base_sentence = record["texts"][settings.base_language][kind][int(n) - 1]
    record["texts"][lang][kind][int(n) - 1] = {
        "text": text,
        "facts": list(base_sentence.get("facts") or []),
    }


def translate_record(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    usage: Usage,
) -> None:
    """Übersetzt die deutsche Fassung in jede weitere Sprache, ein Auftrag pro Sprache, Satz
    für Satz. Anzahl Sätze und Fakten wie in der deutschen Fassung. Ablauf «chat»: fehlende
    Antworten aller Sprachen auf einmal (AnswerPending)."""
    base = settings.base_language
    pending: list = []
    for lang in settings.languages[1:]:
        ids = [
            f"{lang}.{kind}.{n}"
            for kind in TEXT_KINDS
            for n, _ in enumerate(record["texts"][base].get(kind) or [], start=1)
        ]
        try:
            texts = _translate(src, record, settings, writer, client, usage, lang, ids)
        except AnswerPending as e:
            pending.extend(e.paths)
            continue
        record["texts"][lang] = {
            kind: [machine_sentence(s) for s in record["texts"][base].get(kind) or []]
            for kind in TEXT_KINDS
        }
        for sid, text in texts.items():
            _set_translation(record, settings, sid, text)
    if pending:
        raise AnswerPending(pending)
    record["generated"]["translation"] = {"from": base, "languages": settings.languages[1:]}


# Regeln, die eine neue Übersetzung nicht beheben kann: Sie kommen aus der deutschen Fassung
# (Anzahl Sätze, Fakten) oder betreffen keinen Satz.
NOT_BY_TRANSLATION = {
    "missing_text",
    "sentence_count",
    "sentence_without_fact",
    "unknown_fact",
    "federal_council_position_missing",
    "quote_not_found",
}


def _hint(x: dict, settings: TextSettings) -> str:
    detail = x.get("detail", "")
    hint = _term_hint(settings, x.get("lang"), detail)
    return f"{x['check']} ({detail}{hint})"


def retranslate_fails(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    names,
    usage: Usage,
) -> None:
    """Regelbefunde fail in einer Übersetzung: einmal neu übersetzen, nur die betroffenen
    Sätze (ein Befund zu einem ganzen Text gibt alle seine Sätze frei), mit den Befunden als
    Hinweis. Festgehalten in generated.translation.correction (P8)."""
    if not settings.correction_rounds:
        return
    base = settings.base_language
    # Textarten mit Eingriff von Hand ändert kein Modell (docs/texte.md, Freigabe von Hand)
    held = intervened_kinds(record)
    fails = [
        x
        for x in rule_fails(record)
        if x.get("lang") not in (None, base)
        and x["check"] not in NOT_BY_TRANSLATION
        and x.get("text") not in held
    ]
    if not fails:
        return
    where = sentence_ids(record, settings)
    targets: dict[str, list[str]] = {}
    hints: dict[str, list[str]] = {}
    for lang in settings.languages[1:]:
        own = [x for x in fails if x.get("lang") == lang]
        ids = correction_targets(own, where)
        for x in own:
            scope = correction_targets([x], where)
            for sid in scope:
                hints.setdefault(sid, []).append(_hint(x, settings))
        if ids:
            targets[lang] = ids
    if not targets:
        return
    log: dict = {"before": [dict(x) for x in fails], "sentences": [], "changedSentences": 0}
    for lang, ids in targets.items():
        previous = {sid: record["texts"][lang][where[sid][1]][where[sid][2] - 1] for sid in ids}
        try:
            texts = _translate(src, record, settings, writer, client, usage, lang, ids, hints)
        except ModelError as e:
            log["error"] = str(e)
            break
        for sid, text in texts.items():
            _set_translation(record, settings, sid, text)
            log["sentences"].append(sid)
            log["changedSentences"] += text != previous[sid].get("text")
    record["generated"].setdefault("translation", {})["correction"] = log
    apply_rule_checks(record, settings, src, names)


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


def _correction_validator(
    ids: list[str], fact_ids: list[str], must_change: dict[str, dict] | None = None
):
    """Erzwingt im Code, was der Auftrag verlangt: nur freigegebene Sätze, jeder genau
    einmal, jeder neue Satz mit Text und mindestens einem Fakt aus der Belegliste.
    must_change: Sätze mit eigenem Befund (ID -> {"text": bisher, "numbers": Zahlen ohne
    Beleg}). Sie dürfen nicht unverändert zurückkommen, und keine der Zahlen ohne Beleg darf
    in den neuen Sätzen stehen. Sonst folgt eine Nachfrage mit dem Grund."""
    must_change = must_change or {}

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
            if sid in must_change:
                _check_changed(sid, x["replacement"], must_change[sid])
            seen.add(sid)
        missing = [i for i in ids if i not in seen]
        if missing:
            raise ValueError(f"ohne Eintrag: {', '.join(missing)}")

    return validate


def _check_changed(sid: str, replacement: list[dict], wanted: dict) -> None:
    """Ein Satz mit eigenem Befund muss sich ändern (Text oder Fakten; Belegmarken zählen
    nicht); eine Zahl ohne Beleg darf nur bleiben, wenn sie nun in einem Zitat oder im
    amtlichen Titel steht (wie die Regel number_not_in_quotes)."""
    strip = wanted.get("strip")

    def clean(text: str) -> str:
        return strip.sub(" ", text) if strip else text

    texts = [clean(s["text"]) for s in replacement]
    same_facts = len(replacement) == 1 and sorted(replacement[0].get("facts") or []) == sorted(
        wanted.get("facts") or []
    )
    if same_facts and normalize(texts[0]) == normalize(clean(wanted["text"])):
        raise ValueError(f"{sid}: unverändert, der Befund verlangt eine Änderung")
    found = set().union(
        *(sentence_numbers(t, wanted.get("lang"), wanted.get("settings")) for t in texts)
    )
    left = sorted(found & set(wanted.get("numbers") or []) - set(wanted.get("allowed") or []))
    if left:
        raise ValueError(f"{sid}: Zahl ohne Beleg steht noch im Satz: {', '.join(left)}")


# Klarer Auftrag pro Regel: was die Korrektur tun muss (docs/texte.md, Korrektur)
FIX_HINTS = {
    "number_not_in_quotes": (
        "Nimm diese Zahl aus dem Satz oder ersetze sie durch eine Zahl, die wörtlich in den "
        "Zitaten seiner Fakten steht."
    ),
    "unit_not_in_quotes": (
        "Nimm diese Angabe aus dem Satz oder schreibe sie genau so, wie sie in den Zitaten "
        "seiner Fakten steht."
    ),
    "missing_attribution": (
        "Der Satz muss sagen, wer das sagt, mit einem der Wörter zur Zuschreibung, z. B. "
        "«Laut Begründung …». Ist der Satz zu lang, kürze anderswo, nie die Zuschreibung."
    ),
}


def _sentence_numbers(x: dict) -> list[str]:
    """Zahlen eines Befunds number_not_in_quotes («Zahl ohne Beleg: 2020, 2023»)."""
    if x.get("check") != "number_not_in_quotes":
        return []
    return [n.strip() for n in x.get("detail", "").partition(":")[2].split(",") if n.strip()]


def must_change(
    record: dict, fails: list[dict], targets: list[str], settings: TextSettings | None = None
) -> dict[str, dict]:
    """Freigegebene Sätze mit eigenem Befund (nicht nur einem Befund zum ganzen Text): Text und
    Fakten bisher, Zahlen ohne Beleg, die belegten Zahlen (Zitate, amtlicher Titel) und mit
    settings das Muster der Belegmarken."""
    out: dict[str, dict] = {}
    allowed = sorted(quote_numbers(record, settings))
    strip = marker_pattern(["title", *settings.source_fields]) if settings else None
    for x in fails:
        if x.get("sentence") is None or not x.get("lang") or not x.get("text"):
            continue
        sid = f"{x['lang']}.{x['text']}.{x['sentence']}"
        if sid not in targets:
            continue
        sentence = record["texts"][x["lang"]][x["text"]][x["sentence"] - 1]
        item = out.setdefault(
            sid,
            {
                "text": sentence["text"],
                "facts": list(sentence.get("facts") or []),
                "numbers": [],
                "allowed": allowed,
                "strip": strip,
                "lang": x["lang"],
                "settings": settings,
            },
        )
        item["numbers"] += _sentence_numbers(x)
    return out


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
    ai: bool = False,
) -> tuple[str, str]:
    """Auftrag an den Schreiber: Belegliste, alle eigenen deutschen Sätze (alle Fassungen,
    damit sie übereinstimmen), die Befunde und die IDs der Sätze, die er ändern darf.
    ai: Befunde der KI-Prüfung; dann stehen unter jedem freigegebenen Satz die
    Zitate seiner Fakten."""
    base = settings.base_language
    attribution = settings.raw.get("attribution") or {}
    rules = settings.raw["language_rules"][base]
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
        attribution_markers=", ".join((attribution.get("markers") or {}).get(base) or [])
        or "keine",
        language_rules=f"- {rules['name']}: {rules['rules']}",
    )
    facts = {x["id"]: x for x in record["facts"]}
    lines = []
    for sid, (lang, kind, n) in sentence_ids(record, settings).items():
        if lang != base:
            continue
        s = record["texts"][lang][kind][n - 1]
        lines.append(f"[{sid}] {s['text']}")
        lines.append(f"    Fakten: {', '.join(s.get('facts') or []) or 'keine'}")
        if ai and sid in targets:
            for i in s.get("facts") or []:
                x = facts.get(i)
                cited = f"Feld {x['field']}: «{x['quote']}»" if x else "nicht in der Belegliste"
                lines.append(f"      {i}: {cited}")
    problems = []
    for x in fails:
        where = ".".join(str(x[k]) for k in ("lang", "text", "sentence") if x.get(k) is not None)
        if x.get("sentence") is None:
            where += " (ganzer Text)"
        hint = _term_hint(settings, x.get("lang"), x.get("detail", ""))
        confirmed = f"; zweite Meinung: {x['confirmation']}" if x.get("confirmation") else ""
        todo = f" Auftrag: {FIX_HINTS[x['check']]}" if x["check"] in FIX_HINTS else ""
        if x["check"] in ("banned_term", "loaded_term") and hint:
            problems.append(f"- {where}: {x['check']} ({x.get('detail', '')}{hint})")
        else:
            problems.append(f"- {where}: {x['check']} ({x.get('detail', '')}{confirmed}){todo}")
    heading = "Befunde der KI-Prüfung" if ai else "Befunde der Regelprüfung"
    user = (
        f"{_official(src, base)}\n\nBelegliste (geprüft):\n{_belegliste(record['facts'])}"
        + _glossary_block(src, [base], rules=True)
        + "\n\nDeine Sätze:\n"
        + "\n".join(lines)
        + f"\n\n{heading}:\n"
        + "\n".join(problems)
        + f"\n\nÄndern darfst du nur diese Sätze: {', '.join(targets)}"
    )
    return system, user


def _replace(
    record: dict, lang: str, replace: dict[str, list[dict]], settings: TextSettings
) -> tuple[int, dict[str, int], dict[str, list[int | None]]]:
    """Ersetzt in einer Sprache jeden Satz aus replace (nach der Bereinigung der Belegmarken).
    Ergebnis: Anzahl geänderter Sätze, entfernte Belegmarken und pro Text die Herkunft jedes
    neuen Satzes (Nummer des alten Satzes, None für einen neuen oder geänderten)."""
    fields = ["title", *settings.source_fields]
    changed = 0
    markers = {"removed": 0, "split": 0}
    origins: dict[str, list[int | None]] = {}
    for kind in TEXT_KINDS:
        old = record["texts"].get(lang, {}).get(kind)
        if not old:
            continue
        new, origin = [], []
        for n, s in enumerate(old, start=1):
            sid = f"{lang}.{kind}.{n}"
            if sid not in replace:
                new.append(s)
                origin.append(n)
                continue
            items, stats = clean_sentences(replace[sid], fields, settings.abbreviations(lang))
            for key in markers:
                markers[key] += stats[key]
            if items != [machine_sentence(s)]:
                changed += 1
                origin += [None] * len(items)
                new.extend(items)
            else:
                # Unverändert: Der Satz bleibt mit seiner Herkunft (hand)
                origin.append(n)
                new.append(s)
        record["texts"][lang][kind] = new
        origins[kind] = origin
    return changed, markers, origins


def _replacements(data: dict) -> dict[str, list[dict]]:
    return {
        x["id"]: [
            {"text": s["text"].strip(), "facts": list(dict.fromkeys(str(i) for i in s["facts"]))}
            for s in x["replacement"]
        ]
        for x in data["sentences"]
    }


def apply_correction(
    record: dict, data: dict, settings: TextSettings
) -> tuple[int, dict[str, int]]:
    """Setzt die Antwort ein: Jeder freigegebene Satz wird durch seine Sätze ersetzt (nach
    der Bereinigung der Belegmarken), alle übrigen bleiben unverändert. Ergebnis: Anzahl
    geänderter Sätze und entfernte Belegmarken."""
    replace = _replacements(data)
    changed = 0
    markers = {"removed": 0, "split": 0}
    for lang in settings.languages:
        n, stats, _ = _replace(record, lang, replace, settings)
        changed += n
        for key in markers:
            markers[key] += stats[key]
    return changed, markers


def correct_record(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    names,
    usage: Usage,
    langs: list[str] | None = None,
) -> None:
    """Korrekturrunde: Hat der Text Befunde der Regeln mit Stufe fail, korrigiert das
    schreibende Modell die betroffenen Sätze, höchstens correction.max_rounds Mal. Danach
    laufen alle Regeln neu. Festgehalten in generated.correction (P8); der Text vor der
    Korrektur wird nicht gespeichert, die Befunde reichen. Scheitert der Auftrag, bleibt der
    Text unverändert (und gesperrt), der Verbrauch zählt. langs: nur Befunde dieser Sprachen
    (Standard: die deutsche Fassung, vor der Übersetzung)."""
    langs = langs or [settings.base_language]
    rounds = changed = 0
    before: list[dict] | None = None
    error = None
    markers = {"removed": 0, "split": 0}
    for _ in range(settings.correction_rounds):
        fails = [x for x in rule_fails(record) if x.get("lang") in langs]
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
                _correction_validator(
                    targets, fact_ids, must_change(record, fails, targets, settings)
                ),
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


def _field_label(settings: TextSettings, name: str) -> str:
    """Deutsche Bezeichnung eines Quellfelds (source.field_labels), sonst der Feldname."""
    labels = settings.raw["source"].get("field_labels") or {}
    return str(labels.get(name, name))


def _official_check(src: BusinessSource, settings: TextSettings, lang: str) -> str:
    """Amtliche Angaben für die KI-Prüfung de: wie _official, dazu der Antrag des Bundesrats
    aus den Rohdaten (Feld responseProposal), wenn es einen gibt."""
    text = _official(src, lang)
    proposal = (src.fields.get(lang) or {}).get("responseProposal")
    if proposal:
        text += f"\n{_field_label(settings, 'responseProposal')} (amtlich): {proposal}"
    return text


def check_messages(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    only: list[str] | None = None,
    lang: str | None = None,
    candidate: str | None = None,
) -> tuple[str, str]:
    """Auftrag an die KI-Prüfung für eine Sprache (Standard: die deutsche Fassung), eine enge
    Frage pro Satz: Widerspruch oder neue Tatsache?

    de (config/prompts/check.md, seit texts.yaml 0.19.6 der Kandidat 2 der Messung vom
    17.12.2026): amtliche Angaben mit dem Antrag des Bundesrats, die Begriffsliste und jeder
    deutsche Satz mit seiner ID und den wörtlichen Zitaten seiner Fakten, jedes mit dem
    deutschen Namen seines Felds (source.field_labels), ohne die ganze Quelle. fr, it
    (check_translation.md): amtliche Angaben dieser Sprache, Begriffsliste und jeder Satz mit
    ID und darunter dem deutschen Satz. only: nur diese Sätze (Nachfrage).

    candidate: anderer Auftrag für de statt check.md, nur in der Messung (Einstellung
    kandidat, evaluate.load_prompts); die Nachricht bleibt dieselbe. Für fr und it ohne
    Wirkung."""
    base = settings.base_language
    lang = lang or base
    facts = {x["id"]: x for x in record["facts"]}
    where = sentence_ids(record, settings)
    lines = []
    for sid, (la, kind, n) in where.items():
        if la != lang or (only is not None and sid not in only):
            continue
        s = record["texts"][la][kind][n - 1]
        lines.append(f"[{sid}] {s['text']}")
        if lang == base:
            for i in s["facts"]:
                x = facts.get(i)
                if not x:
                    lines.append(f"    {i}: kein Zitat")
                    continue
                lines.append(f"    Zitat ({_field_label(settings, x['field'])}): «{x['quote']}»")
        else:
            german = (record["texts"].get(base) or {}).get(kind) or []
            de = german[n - 1]["text"] if n <= len(german) else "(fehlt)"
            lines.append(f"    Deutscher Satz: {de}")
    if lang == base:
        user = f"Amtliche Angaben:\n{_official_check(src, settings, base)}"
        user += _glossary_block(src, [base])
        user += "\n\nSätze:\n" + "\n".join(lines)
        return candidate or settings.prompts["check"], user
    rules = settings.raw["language_rules"][lang]
    system = render(settings.prompts["check_translation"], language=rules["name"], lang=lang)
    user = f"Amtliche Angaben:\n{_official(src, lang)}"
    user += _glossary_block(src, [base, lang])
    user += "\n\nSätze:\n" + "\n".join(lines)
    return system, user


CONFIRM_SCHEMA = {
    "type": "object",
    "properties": {
        "confirmed": {"type": "boolean"},
        "words": {"type": "string"},
        "evidence": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["confirmed", "words", "evidence", "reason"],
    "additionalProperties": False,
}


_ELLIPSIS = re.compile(r"\s*(?:…|\.\.\.|\[…\])\s*")


def _evidence_found(evidence: str, corpus: list[str], min_words: int = 1) -> bool:
    """Steht die Stelle wörtlich in einem Stück der Grundlage? Verglichen werden ganze Wörter
    in ihrer Reihenfolge wie bei words (ohne Gross-/Kleinschreibung und Satzzeichen).
    Auslassungspunkte trennen Teile, jeder Teil muss vorkommen; zusammen mindestens
    min_words Wörter (ai_check.min_evidence_words)."""
    pool = [f" {_norm_words(c)} " for c in corpus if c]
    parts = [_norm_words(p) for p in _ELLIPSIS.split(evidence.strip())]
    parts = [p for p in parts if p]
    if not parts or sum(len(p.split()) for p in parts) < max(min_words, 1):
        return False
    return all(any(f" {p} " in c for c in pool) for p in parts)


def _confirm_validator(sentence: str, corpus: list[str] | None = None, min_words: int = 1):
    """Antwort der zweiten Meinung: Ein bestätigter Befund zitiert Wörter aus dem Satz
    (Zitatpflicht wie bei der KI-Prüfung). Ein verworfener Befund nennt in evidence die
    Stelle, die den Satz deckt, wörtlich aus der Grundlage (confirm_evidence). Fehlt sie oder
    steht sie dort nicht, folgt eine Nachfrage; danach bleibt der Befund (P8)."""

    def validate(data: dict) -> None:
        if not isinstance(data.get("confirmed"), bool):
            raise ValueError("confirmed muss true oder false sein")
        for key in ("words", "evidence", "reason"):
            if not isinstance(data.get(key, ""), str):
                raise ValueError(f"{key} muss Text sein")
        if not (data.get("reason") or "").strip():
            raise ValueError("reason ist leer")
        if data["confirmed"] and not quoted_in_sentence(data["words"], sentence):
            raise ValueError("words steht nicht wörtlich im Satz")
        if not data["confirmed"] and corpus is not None:
            if not _evidence_found(data.get("evidence") or "", corpus, min_words):
                raise ValueError(
                    f"evidence (mindestens {min_words} Wörter) steht nicht wörtlich in den "
                    "Zitaten, den amtlichen Angaben, der Quelle, der Begriffsliste oder im "
                    "deutschen Satz"
                )

    return validate


def confirm_evidence(
    src: BusinessSource, record: dict, settings: TextSettings, finding: dict
) -> list[str]:
    """Grundlage, aus der eine Verwerfung zitieren darf, so wie sie im Auftrag steht: Zitate
    der Fakten des Satzes, amtliche Angaben (de, bei fr oder it auch diese Sprache), bei fr
    oder it der deutsche Satz, dazu Quellfelder (gekürzt wie im Auftrag) und Begriffsliste.
    Bei «unsupported» (Beleg passt nicht) nur Zitate, amtliche Angaben und deutscher Satz:
    Eine Stelle aus einem anderen Feld ist genau das, was der Befund beanstandet. Nicht dazu
    gehören der beurteilte Satz und der Befund."""
    base = settings.base_language
    limit = settings.raw["source"]["max_chars_per_field"]
    lang, kind, n = finding["lang"], finding["text"], finding["sentence"]
    sentence = record["texts"][lang][kind][n - 1]
    facts = {x["id"]: x for x in record["facts"]}
    langs = list(dict.fromkeys([base, lang]))
    corpus = [facts[i]["quote"] for i in sentence.get("facts") or [] if i in facts]
    corpus += [_official(src, la) for la in langs]
    german = (record["texts"].get(base) or {}).get(kind) or []
    if lang != base and n <= len(german):
        corpus.append(german[n - 1]["text"])
    if finding.get("check") not in ("ai_unsupported", "ai_new_fact"):
        for la in langs:
            corpus += [t[:limit] for t in src.fields.get(la, {}).values() if t]
        corpus.append(gloss.prompt_block(src.glossary, settings.languages) or "")
    return [c for c in corpus if c]


def confirm_messages(
    src: BusinessSource, record: dict, settings: TextSettings, finding: dict
) -> tuple[str, str]:
    """Auftrag für die zweite Meinung zu einem Befund: Quelle (de, bei fr oder it auch in
    dieser Sprache), Begriffsliste, der Satz mit den Zitaten seiner Fakten, bei fr oder it
    die deutsche Fassung desselben Satzes, der Befund."""
    base = settings.base_language
    limit = settings.raw["source"]["max_chars_per_field"]
    lang, kind, n = finding["lang"], finding["text"], finding["sentence"]
    sentence = record["texts"][lang][kind][n - 1]
    facts = {x["id"]: x for x in record["facts"]}
    user = f"{_official(src, base)}\n\nAmtliche Quelle:\n\n{_source_block(src, base, limit)}"
    if lang != base:
        user += f"\n\nAmtliche Angaben {lang}:\n{_official(src, lang)}"
        if block := _source_block(src, lang, limit):
            user += f"\n\nAmtlicher Text {lang}:\n\n{block}"
    user += _glossary_block(src, settings.languages)
    user += f"\n\nZu beurteilender Satz {lang}.{kind}.{n}: {sentence['text']}"
    for i in sentence.get("facts") or []:
        x = facts.get(i)
        cited = f"Feld {x['field']}: «{x['quote']}»" if x else "nicht in der Belegliste"
        user += f"\n    {i}: {cited}"
    german = (record["texts"].get(base) or {}).get(kind) or []
    if lang != base and n <= len(german):
        user += f"\n\nDeutsche Fassung desselben Satzes {base}.{kind}.{n}: {german[n - 1]['text']}"
    issue = finding["check"].removeprefix("ai_")
    user += f"\n\nBefund der ersten Prüfung: {issue}: {finding.get('detail', '')}"
    return settings.prompts["confirm"], user


def _confirm(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient,
    findings: list[dict],
    usage: Usage,
) -> tuple[list[dict], list[dict], dict]:
    """Zweite Meinung zu jedem Befund (ai_check.confirm). Ergebnis: bestätigte Befunde (mit
    «confirmation»), verworfene (mit «reason») und Zählung. Ohne gültige Antwort bleibt ein
    Befund bestehen (er sperrt), gekennzeichnet. Nicht gefragt wird zu Befunden ohne
    Prüfgegenstand (Zitat nicht im Satz, Urteil «problem» ohne Befund) und über
    ai_check.max_confirm hinaus: Diese Befunde bleiben und sperren (P8), gekennzeichnet."""
    kept, dismissed = [], []
    stats = {"asked": 0, "confirmed": 0, "dismissed": 0, "failed": 0}
    limit = settings.check_max_confirm
    for f in findings:
        if f.get("check") == UNCLEAR_CHECK:
            # Begründung widersprüchlich (reasons.py): keine Folgeabfrage, bleibt für die Redaktion
            stats["notAsked"] = stats.get("notAsked", 0) + 1
            kept.append({**f, "confirmation": f"nicht gestellt ({UNCLEAR_NOT_ASKED})"})
            continue
        if f.get("unconfirmable"):
            stats["notAsked"] = stats.get("notAsked", 0) + 1
            kept.append({**f, "confirmation": f"nicht gestellt ({f['unconfirmable']})"})
            continue
        if limit is not None and stats["asked"] >= limit:
            stats["overLimit"] = stats.get("overLimit", 0) + 1
            kept.append({**f, "confirmation": "nicht gestellt (ai_check.max_confirm erreicht)"})
            continue
        stats["asked"] += 1
        text = record["texts"][f["lang"]][f["text"]][f["sentence"] - 1]["text"]
        system, user = confirm_messages(src, record, settings, f)
        corpus = confirm_evidence(src, record, settings, f)
        validator = _confirm_validator(text, corpus, settings.check_min_evidence_words)
        try:
            data, u = client.complete_json(
                checker, system, user, CONFIRM_SCHEMA, "confirm", validator
            )
        except ModelError as e:
            usage.add(e.usage)
            stats["failed"] += 1
            kept.append({**f, "confirmation": "zweite Meinung ohne gültige Antwort"})
            continue
        usage.add(u)
        reason = data["reason"].strip()
        if data["confirmed"]:
            stats["confirmed"] += 1
            kept.append({**f, "confirmation": f"«{data['words'].strip()}»: {reason}"})
        else:
            stats["dismissed"] += 1
            dismissed.append({**f, "reason": reason, "evidence": data["evidence"].strip()})
    return kept, dismissed, stats


# Befunde ohne Prüfgegenstand: keine zweite Meinung, sie sperren direkt (P8)
# UNQUOTED kommt aus reasons.py (derselbe Text vor der Erklärung, ai-tidy erkennt ihn)
NO_FINDING = "Urteil «problem» ohne Angabe eines Befunds"
# Befund ai_unclear: keine zweite Meinung (reasons.py, Review vom 17.12.2026)
UNCLEAR_NOT_ASKED = "KI-Begründung widersprüchlich"


def _take_verdict(x: dict, text: str, found: dict, problem: set) -> None:
    """Übernimmt ein Urteil; Befunde, deren Wörter nicht im Satz stehen, gekennzeichnet."""
    for y in x["findings"]:
        if not quoted_in_sentence(y.get("words"), text):
            y["explanation"] = f"{UNQUOTED}. " + y.get("explanation", "")
            y["unconfirmable"] = UNQUOTED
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

    Ein Auftrag pro Sprache mit einer engen Frage (Widerspruch oder neue Tatsache?): die deutschen
    Sätze gegen die Zitate ihrer Fakten und die amtlichen Angaben, fr und it je gegen den deutschen
    Satz (check_messages). Jeder Satz bekommt ein Urteil. Fehlen in der Antwort Urteile oder nennt
    ein Befund in words Wörter, die nicht im Satz stehen (dieses Urteil wird verworfen), folgen
    höchstens ai_check.follow_up_rounds Nachfragen nur mit diesen Sätzen; die Urteile werden
    zusammengeführt. In der letzten Runde bleibt ein Befund mit falschem Zitat stehen,
    gekennzeichnet; ebenso ein verworfenes Urteil, zu dem die Nachfrage keines mehr liefert. Fehlen
    danach noch Urteile, gilt das Geschäft als nicht geprüft (ModelError, der Verbrauch aller
    Aufrufe zählt). Gespeichert werden die Urteile contradiction und new_fact als Befunde
    (ai_contradiction, ai_new_fact); ein Urteil ok ist kein Befund, auch mit Wörtern oder Grund.
    Seit 0.20.4 zählt die Begründung (reasons.py): Ist ihr letzter Satz nur ein Urteil ok, ist
    es keiner, der Befund steht unverändert unter dismissed (dismissedBy reason_ok); zeigt sie
    eine Selbstkorrektur, heisst er ai_unclear (shortDetail, originalCheck) und sperrt wie jeder
    Befund seiner Sprache, ohne Nachfrage und ohne zweite Meinung. Mit
    ai_check.confirm folgt zu jedem Befund eine zweite Meinung desselben Modells, höchstens
    ai_check.max_confirm Aufrufe. Verwerfen darf sie nur mit einer wörtlichen Stelle aus Quelle oder
    Belegen, die der Code nachprüft (_confirm_validator); verworfene Befunde stehen unter
    checks.ai.dismissed und sperren nicht. Befunde mit Zitat, das nicht im Satz steht, und ai_other
    ohne Befund gehen nicht in die zweite Meinung, sie sperren direkt.

    Seit 0.19.4 ohne die deutschen Sätze einer Textart, die in de gültig von Hand freigegeben
    ist (judge_sentences): Sie haben danach keinen Befund der KI-Prüfung, und die Prüfung gilt
    trotzdem für ihre Textart (kindHashes), denn de ist von Hand freigegeben."""
    writer_family = (record.get("generated") or {}).get("writer", {}).get("family")
    if writer_family and writer_family == checker.family:
        raise ValueError(f"{checker.key} gehört zur selben Familie wie das schreibende Modell")
    part = judge_sentences(src, record, settings, checker, client)
    record.setdefault("checks", {})["ai"] = {
        "model": checker_info or checker.describe(),
        "date": date.today().isoformat(),
        "promptVersion": settings.prompt_version,
        "textsHash": texts_hash(record),
        # Seit 0.17.0 pro Textart: Eine Bearbeitung von Hand macht nur ihre Textart veraltet
        "kindHashes": kind_hashes(record, settings),
        "sentences": part["sentences"],
        "findings": part["findings"],
        "usage": part["usage"].as_dict(checker.price),
    }
    for key in ("notes", "dismissed", "confirm", "followUp"):
        if part.get(key):
            record["checks"]["ai"][key] = part[key]
    return apply_rule_checks(record, settings, src)


def judge_sentences(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient,
    only: set[str] | None = None,
) -> dict:
    """Urteile der KI-Prüfung (ai_check) für alle Sätze oder nur die Satz-IDs only (Übersetzung
    auf Klick, translate_after_edit). Ergebnis: sentences (Anzahl), findings (sperrende
    Befunde), notes (Hinweise), dismissed, confirm, followUp (nur wenn nicht leer) und usage
    (Usage). Ohne vollständiges Urteil ModelError mit dem Verbrauch aller Aufrufe.

    Nie beurteilt (seit 0.19.4): die Sätze der Ausgangssprache einer Textart, die dort gültig
    von Hand freigegeben ist (hand_languages). Was die Redaktion in de schreibt oder freigibt,
    prüft keine KI; diese Sätze kosten nichts und bekommen keinen Befund. Als deutscher Satz
    unter fr und it stehen sie weiter im Auftrag."""
    base = settings.base_language
    hand_base = {k for k in TEXT_KINDS if base in hand_languages(record, k, settings)}
    where = sentence_ids(record, settings)
    ids = [
        i
        for i in where
        if (only is None or i in only) and not (where[i][0] == base and where[i][1] in hand_base)
    ]
    found: dict[str, list[dict]] = {i: [] for i in ids}
    # Urteil ok im letzten Satz der Begründung (reasons.ok_sentence): Befund nach dismissed
    reason_ok: dict[str, list[dict]] = {i: [] for i in ids}
    problem: set[str] = set()
    usage = Usage()
    follow_up = {"rounds": 0, "sentences": 0}
    unquoted_total = 0
    rounds = 1 + settings.check_follow_up_rounds
    # Ein Auftrag pro Sprache: de gegen die Quelle, fr und it gegen den deutschen Satz
    for lang in settings.languages:
        asked = [i for i in ids if where[i][0] == lang]
        if not asked:
            continue
        held: dict[str, dict] = {}  # verworfene Urteile, falls die Nachfrage keines liefert
        for attempt in range(rounds):
            if attempt:
                follow_up["rounds"] += 1
                follow_up["sentences"] += len(asked)
                system, user = check_messages(src, record, settings, only=asked, lang=lang)
                user += (
                    "\n\nNachfrage: In der ersten Antwort fehlte für diese Sätze ein Urteil, "
                    "oder ein Befund nannte in words Wörter, die nicht im Satz stehen. Gib für "
                    "jeden Satz genau ein Urteil ab. Zitiere in words nur Wörter, die wörtlich "
                    "im Satz stehen."
                )
            else:
                # Nur die Sätze dieser Runde (ohne die deutschen Sätze von Hand, oben); mit
                # allen Sätzen der Sprache gleich wie ohne only
                system, user = check_messages(src, record, settings, only=asked, lang=lang)
            kinds = lang != settings.base_language
            try:
                data, u = client.complete_json(
                    checker,
                    system,
                    user,
                    check_schema(asked, kinds),
                    "check",
                    _check_validator(asked, kinds),
                )
            except ModelError as e:
                usage.add(e.usage)
                e.usage = usage  # alle Aufrufe dieses Geschäfts zählen zum Kostendeckel
                raise
            usage.add(u)
            last = attempt == rounds - 1
            retry: set[str] = set()
            for x in (_as_findings(y, settings) for y in data["sentences"]):
                la, kind, n = where[x["id"]]
                text = record["texts"][la][kind][n - 1]["text"]
                # Ein Befund mit widersprüchlicher Begründung (unclear) bekommt keine Nachfrage
                # (reasons.py): Er bleibt, wie er ist, für die Redaktion stehen.
                unquoted = [
                    y
                    for y in x["findings"]
                    if not y.get("unclear") and not quoted_in_sentence(y.get("words"), text)
                ]
                if unquoted and not last:
                    # Befund mit Wörtern, die nicht im Satz stehen: Urteil verwerfen und
                    # nachfragen. In der letzten Runde bleibt er stehen und sperrt (P8).
                    retry.add(x["id"])
                    held[x["id"]] = x
                    unquoted_total += len(unquoted)
                    continue
                _take_verdict(x, text, found, problem)
                reason_ok[x["id"]] += x.get("dismissed") or []
                held.pop(x["id"], None)
            judged = {x["id"] for x in data["sentences"]} - retry
            asked = [i for i in asked if i not in judged]
            if not asked:
                break
        for sid in [i for i in asked if i in held]:
            la, kind, n = where[sid]
            _take_verdict(held[sid], record["texts"][la][kind][n - 1]["text"], found, problem)
            asked.remove(sid)
        if asked:
            # Ohne vollständiges Urteil gilt das Geschäft als nicht geprüft: weitere
            # Sprachen nicht mehr prüfen (Kosten)
            raise ModelError(f"{checker.key}: ohne Urteil: {', '.join(asked)}", usage)

    def item_for(x: dict, lang: str, kind: str, n: int) -> dict:
        words = (x.get("words") or "").strip()
        detail = x["explanation"].strip()
        item = {
            "check": f"ai_{x['issue']}" if x.get("issue") in ISSUES else "ai_other",
            "lang": lang,
            "text": kind,
            "sentence": n,
            "detail": f"«{words}»: {detail}" if words else detail,
        }
        if x.get("kind"):
            item["kind"] = x["kind"]
        if x.get("unconfirmable"):
            item["unconfirmable"] = x["unconfirmable"]
        return as_unclear(item, settings) if x.get("unclear") else item

    findings = []
    dismissed_by_reason = []
    for sid in ids:
        lang, kind, n = where[sid]
        items = found[sid] or (
            [{"issue": "other", "explanation": NO_FINDING, "unconfirmable": NO_FINDING}]
            if sid in problem
            else []
        )
        findings += [item_for(x, lang, kind, n) for x in items]
        dismissed_by_reason += [
            as_dismissed(item_for(x, lang, kind, n), x["okSentence"], settings)
            for x in reason_ok[sid]
        ]
    # Sprachen ausserhalb von ai_check.blocking_languages: jeder Befund ist ein Hinweis (seit
    # 0.14.0 fr und it, Messlauf 4 vom 12.12.2026). Sperrt fr oder it, dann nur Sachfehler
    # (ai_check.blocking_kinds); Wortwahl und Auslassungen sind Hinweise. Dort immer sperren:
    # ein Befund new_fact (neue Tatsache, P8) und ein Befund mit Zitat, das nicht im Satz steht.
    blocking = settings.check_blocking_kinds
    blocking_langs = settings.check_blocking_languages
    base = settings.base_language

    def is_note(x: dict) -> bool:
        # ai_unclear (seit 0.20.4) wie der Befund, der er war (originalCheck): in de sperrend
        if x["lang"] not in blocking_langs:
            return True
        return (
            x["lang"] != base
            and x.get("originalCheck", x["check"]) == "ai_contradiction"
            and bool(x.get("kind"))
            and x["kind"] not in blocking
            and not x.get("unconfirmable")
        )

    notes = [x for x in findings if is_note(x)]
    findings = [x for x in findings if not is_note(x)]
    dismissed: list[dict] = []
    confirm = None
    if findings and settings.check_confirm:
        findings, dismissed, confirm = _confirm(
            src, record, settings, checker, client, findings, usage
        )
    # Kennzeichnung nur für die zweite Meinung, nicht gespeichert
    findings = [{k: v for k, v in x.items() if k != "unconfirmable"} for x in findings]
    if unquoted_total:
        follow_up["unquoted"] = unquoted_total
    return {
        "sentences": len(ids),
        "findings": findings,
        "notes": notes,
        # Verworfen nach der Begründung (dismissedBy reason_ok) und von der zweiten Meinung
        "dismissed": sorted(dismissed_by_reason + dismissed, key=_finding_order(settings)),
        "confirm": confirm,
        "followUp": follow_up if follow_up["rounds"] else None,
        "usage": usage,
    }


# Korrektur der Befunde der KI-Prüfung (docs/texte.md, Korrektur)


def _merge_usage(a: dict | None, b: dict | None, price) -> dict:
    total = Usage.from_dict(a)
    total.add(Usage.from_dict(b))
    return total.as_dict(price)


def _correct_ai(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client: LlmClient,
    findings: list[dict],
    usage: Usage,
) -> dict:
    """Ein Korrekturauftrag für die Befunde der KI-Prüfung: deutsche Sätze mit Befund korrigiert der
    Schreiber (Zitate des Satzes, Befund, nichts Neues), danach werden die zugehörigen
    Sätze in fr und it neu übersetzt; ein Befund nur in fr oder it gibt nur diesen Satz zur
    neuen Übersetzung frei. Ergebnis: Protokoll (vorher: Texte der betroffenen Sätze)."""
    base = settings.base_language
    where = sentence_ids(record, settings)
    flagged = [x for x in findings if x.get("lang") and x.get("text") and x.get("sentence")]
    base_targets = correction_targets([x for x in flagged if x["lang"] == base], where)
    log: dict = {"previous": {}, "changedSentences": 0, "retranslated": []}
    for sid in base_targets:
        lang, kind, n = where[sid]
        log["previous"][sid] = record["texts"][lang][kind][n - 1]["text"]
    origins = {
        kind: list(range(1, len(record["texts"][base].get(kind) or []) + 1)) for kind in TEXT_KINDS
    }
    if base_targets:
        fact_ids = [x["id"] for x in record["facts"]]
        fails = [x for x in flagged if x["lang"] == base]
        system, user = correction_messages(src, record, settings, fails, base_targets, ai=True)
        data, u = client.complete_json(
            writer,
            system,
            user,
            correction_schema(base_targets, fact_ids),
            "correction",
            _correction_validator(
                base_targets, fact_ids, must_change(record, fails, base_targets, settings)
            ),
        )
        usage.add(u)
        changed, markers, new_origins = _replace(record, base, _replacements(data), settings)
        origins |= new_origins
        log["changedSentences"] = changed
        if markers["removed"]:
            old = record["generated"].get("markers") or {"removed": 0, "split": 0}
            record["generated"]["markers"] = {k: old.get(k, 0) + markers[k] for k in markers}
    hints: dict[str, list[str]] = {}
    for lang in settings.languages[1:]:
        own = {(x["text"], x["sentence"]): x for x in flagged if x["lang"] == lang}
        ids = []
        for kind in TEXT_KINDS:
            old = record["texts"].get(lang, {}).get(kind) or []
            new = []
            for i, origin in enumerate(origins.get(kind) or [], start=1):
                sid = f"{lang}.{kind}.{i}"
                if origin is None or origin > len(old):
                    new.append({"text": "", "facts": []})
                    ids.append(sid)
                    continue
                new.append(old[origin - 1])
                if (kind, origin) in own:
                    x = own[(kind, origin)]
                    ids.append(sid)
                    log["previous"][sid] = old[origin - 1]["text"]
                    second = (
                        f"; zweite Meinung: {x['confirmation']}" if x.get("confirmation") else ""
                    )
                    detail = x.get("detail", "")
                    hints.setdefault(sid, []).append(f"{x['check']} ({detail}{second})")
            record["texts"].setdefault(lang, {})[kind] = new
        if ids:
            texts = _translate(src, record, settings, writer, client, usage, lang, ids, hints)
            for sid, text in texts.items():
                _set_translation(record, settings, sid, text)
            log["retranslated"] += ids
    return log


def review_record(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    checker_client: LlmClient,
    checker_info: dict | None = None,
    writer: Model | None = None,
    writer_client: LlmClient | None = None,
    names=None,
) -> dict:
    """KI-Prüfung (mit ai_check.confirm samt zweiter Meinung) und höchstens einer Korrektur
    der Befunde (correction.ai_rounds). Ohne schreibendes Modell (writer) nur die Prüfung.
    Korrigiert und neu übersetzt wird nur bei review.status unreviewed: Einen von Menschen
    geprüften oder abgelehnten Text ändert kein Modell (wie decide). Befunde in Textarten mit
    Eingriff von Hand (review.kinds) und Befunde ai_unclear (widersprüchliche Begründung,
    reasons.py) gehen nicht an die Korrektur.

    Nach der Korrektur laufen Regeln und die ganze KI-Prüfung noch einmal (nicht, wenn die
    Korrektur nichts geändert hat); was dann an Befunden bleibt, sperrt. Scheitert der
    Korrekturauftrag oder liefert die zweite Prüfung kein gültiges Ergebnis, gelten wieder
    die Texte und die Prüfung vor der Korrektur, mit dem Fehler in generated.aiCorrection.
    Der Verbrauch des Schreibers zählt zu generated.usage, der des Prüfers (beide Prüfungen)
    zu checks.ai.usage. ModelError der ersten Prüfung
    geht an den Aufrufer."""
    record = ai_check(src, record, settings, checker, checker_client, checker_info)
    apply_rule_checks(record, settings, src, names)
    first = record["checks"]["ai"]
    gen = record.get("generated") or {}
    held = intervened_kinds(record)
    # ai_unclear geht nie an die Korrektur (reasons.py): Er bleibt für die Redaktion stehen
    fixable = [
        x
        for x in first["findings"]
        if x.get("text") not in held and x.get("check") != UNCLEAR_CHECK
    ]
    if (
        not fixable
        or (record.get("review") or {}).get("status", "unreviewed") != "unreviewed"
        or writer is None
        or writer_client is None
        or not settings.ai_correction_rounds
        or gen.get("aiCorrection")
        or record.get("error")
    ):
        return record
    saved = copy.deepcopy(record["texts"])
    saved_markers = copy.deepcopy(gen.get("markers"))
    usage = Usage.from_dict(gen.get("usage"))
    log: dict = {"rounds": 1, "before": [dict(x) for x in fixable]}

    def restore() -> None:
        record["texts"] = saved
        if saved_markers is None:
            record["generated"].pop("markers", None)
        else:
            record["generated"]["markers"] = saved_markers

    try:
        log |= _correct_ai(src, record, settings, writer, writer_client, fixable, usage)
    except ModelError as e:
        usage.add(e.usage)
        restore()
        log["error"] = str(e)
        record["generated"]["usage"] = usage.as_dict(writer.price)
        record["generated"]["aiCorrection"] = log
        return apply_rule_checks(record, settings, src, names)
    record["generated"]["usage"] = usage.as_dict(writer.price)
    record["generated"]["aiCorrection"] = log
    if texts_hash(record) == first["textsHash"]:
        # Nichts geändert: Die erste Prüfung gilt weiter, keine zweite
        return apply_rule_checks(record, settings, src, names)
    apply_rule_checks(record, settings, src, names)
    try:
        record = ai_check(src, record, settings, checker, checker_client, checker_info)
    except ModelError as e:
        restore()
        log["error"] = f"zweite KI-Prüfung: {e}"
        first["usage"] = _merge_usage(first["usage"], e.usage.as_dict(), checker.price)
        record["checks"]["ai"] = first
        return apply_rule_checks(record, settings, src, names)
    second = record["checks"]["ai"]
    second["usage"] = _merge_usage(first["usage"], second["usage"], checker.price)
    second["rounds"] = 2
    return apply_rule_checks(record, settings, src, names)


# Neuschreiben gesperrter Textarten (docs/texte.md, Neuschreiben)

# Lesbare Namen der Befunde der KI-Prüfung im Auftrag an den Schreiber
AI_CHECK_NAMES = {
    "ai_contradiction": "widerspricht den Zitaten oder den amtlichen Angaben",
    "ai_new_fact": "nennt eine Tatsache, die nicht in den Zitaten steht",
}


class _Unchanged(Exception):
    """Neuschreiben ohne Aussicht auf mehr freie Textarten: abbrechen, Stand von vorher."""


def rewrite_kinds(
    record: dict, settings: TextSettings, forced: tuple[str, ...] | None = None
) -> tuple[str, ...]:
    """Textarten, die das Neuschreiben (correction.rewrite) neu schreibt, sonst leer.

    Nur einmal pro Geschäft (generated.rewrite), nur bei review.status unreviewed, ohne
    Fehler, mit übersetzter Fassung und aktueller KI-Prüfung aus einer anderen Modellfamilie,
    und nur, wenn jeder Befund fail an einer Textart hängt (wie bei der Freigabe pro Textart).
    Ein Befund ohne Textart, etwa ein Zitat, das nicht in der Quelle steht, lässt sich durch
    neues Schreiben nicht beheben. Nie eine Textart mit Eingriff von Hand (review.kinds); die
    KI-Prüfung muss für alle Textarten ohne Eingriff aktuell sein (ai_current). Ein Befund
    ai_unclear (widersprüchliche Begründung, reasons.py) ist kein Grund zum Neuschreiben: Er
    bleibt für die Redaktion stehen.

    Nicht übersetzt (untranslated_reason, die deutsche Fassung war gesperrt): Es gibt weder
    Übersetzung noch KI-Prüfung. Neu geschrieben werden die Textarten mit Regelbefund fail in
    de; die Familie des Prüfers prüft der Lauf (run).

    forced (Lauf mit --rewrite, ein Klick im Dashboard): diese Textarten, soweit sie gesperrt
    sind, auch wenn das Neuschreiben schon lief oder correction.rewrite aus ist."""
    gen = record.get("generated") or {}
    checks = record.get("checks") or {}
    ai = checks.get("ai") or {}
    writer = (gen.get("writer") or {}).get("family")
    checker = (ai.get("model") or {}).get("family")
    if forced is None and (not settings.rewrite_rounds or gen.get("rewrite")):
        return ()
    if (
        checks.get("status") != "fail"
        or (record.get("review") or {}).get("status", "unreviewed") != "unreviewed"
        or record.get("error")
        or not writer
    ):
        return ()
    held = intervened_kinds(record)
    free = [k for k in TEXT_KINDS if k not in held]
    if (gen.get("translation") or {}).get("skipped"):
        base = settings.base_language
        failing = [x for x in rule_fails(record) if x.get("lang") == base]
        blocked = {x.get("text") for x in failing}
        if ai or not failing or not blocked <= set(TEXT_KINDS):
            return ()
        wanted = blocked if forced is None else set(forced)
        return tuple(k for k in free if k in wanted)
    if not ai or not checker or writer == checker:
        return ()
    if not all(ai_current(record, k, settings) for k in free):
        return ()
    failing = fail_findings(record, settings)
    if not failing or not {x.get("text") for x in failing} <= set(TEXT_KINDS):
        return ()
    blocked = {x.get("text") for x in failing if x.get("check") != UNCLEAR_CHECK}
    if forced is None:
        wanted = blocked
    else:
        wanted = set(forced) - set(released_kinds(record, settings)[0])
    return tuple(k for k in free if k in wanted)


def rewrite_hint(record: dict, settings: TextSettings, kinds, findings: list[dict]) -> str:
    """Hinweis an den Schreiber: welche Textarten gesperrt sind und warum, mit dem Satz."""
    lines = []
    for x in findings:
        lang, kind, n = x.get("lang") or settings.base_language, x.get("text"), x.get("sentence")
        sentences = (record["texts"].get(lang) or {}).get(kind) or []
        where = f"{kind}, Satz {n}" if n else kind
        said = f" «{sentences[n - 1]['text']}»" if n and 0 < n <= len(sentences) else ""
        what = AI_CHECK_NAMES.get(x["check"], f"Regel {x['check']}")
        detail = f": {x['detail']}" if x.get("detail") else ""
        lines.append(f"- {where} ({lang}){said} {what}{detail}")
    return (
        f"Hinweis: Ein erster Text wurde beanstandet und erscheint nicht ({', '.join(kinds)}). "
        "Befunde:\n" + "\n".join(lines) + "\nSchreibe die Texte neu, nur aus der Belegliste. "
        "Übernimm keine beanstandete Aussage."
    )


def rewrite_record(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    writer_client: LlmClient,
    checker: Model,
    checker_client: LlmClient,
    checker_info: dict | None = None,
    names=None,
    forced: tuple[str, ...] | None = None,
) -> dict:
    """Schreibt die gesperrten Textarten einmal neu (rewrite_kinds), nach der KI-Korrektur.
    forced: nur diese Textarten, auch wenn das Neuschreiben schon lief (Lauf mit --rewrite).

    Der Schreiber bekommt Belegliste und Auftrag wie beim ersten Text, dazu die Befunde
    (rewrite_hint). Übernommen werden nur die gesperrten Textarten, in fr und it neu übersetzt
    (Regelbefunde der Übersetzung einmal neu übersetzt). Danach Regeln und die ganze
    KI-Prüfung noch einmal, ohne weitere Korrektur. Das Ergebnis gilt nur, wenn danach mehr
    Textarten frei sind als vorher und keine bisher freie gesperrt ist (released_kinds);
    sonst bleiben Texte und Prüfung von vorher. Protokoll in generated.rewrite, auch bei einem
    Fehler, damit kein zweiter Versuch folgt. Der Verbrauch zählt immer: Schreiber zu
    generated.usage, Prüfer zu checks.ai.usage (ohne frühere Prüfung nur in rewrite.usage).

    War die deutsche Fassung gesperrt und darum nicht übersetzt (untranslated_reason), werden
    die gesperrten Textarten neu geschrieben und danach alle Textarten übersetzt und geprüft;
    so werden auch die schon fehlerfreien frei. Ende ohne Übersetzung, wenn danach ein
    Regelbefund in de noch das ganze Geschäft sperrt (untranslated_reason)."""
    kinds = rewrite_kinds(record, settings, forced)
    if not kinds:
        return record
    base = settings.base_language
    # Nicht übersetzt: neu geschrieben werden die gesperrten Textarten, übersetzt alle
    untranslated = bool((record["generated"].get("translation") or {}).get("skipped"))
    if (record["generated"].get("writer") or {}).get("family") == checker.family:
        # Bei übersetzten Texten schliesst rewrite_kinds das aus, run bricht vorher ab
        raise SystemExit(
            "Neuschreiben: Prüfung braucht eine andere Modellfamilie als das Schreiben"
        )
    before = copy.deepcopy(record)
    released = set(released_kinds(record, settings)[0])
    findings = [
        x
        for x in fail_findings(record, settings)
        if x.get("text") in kinds and (not untranslated or x.get("lang") == base)
    ]
    # Sätze mit einem Namen (person_name) nicht ins Protokoll übernehmen: Die Datei ist öffentlich
    named = {(x["text"], x.get("sentence")) for x in findings if x["check"] == "person_name"}
    log: dict = {
        "date": date.today().isoformat(),
        **({"forced": True} if forced is not None else {}),
        "kinds": list(kinds),
        "before": [
            {k: x[k] for k in ("check", "lang", "text", "sentence") if k in x} for x in findings
        ],
        "previous": {
            k: [
                "" if (k, n) in named or (k, None) in named else s["text"]
                for n, s in enumerate(record["texts"][base].get(k) or [], start=1)
            ]
            for k in kinds
        },
    }
    written, checked = Usage(), Usage()
    stage = "write"
    try:
        system, user = write_messages(src, record["facts"], base, settings)
        # Hinweis ohne ai_unclear: Die Begründung ist nicht belastbar (reasons.py)
        hint = [x for x in findings if x.get("check") != UNCLEAR_CHECK]
        user += "\n\n" + rewrite_hint(record, settings, kinds, hint)
        data, u = writer_client.complete_json(
            writer, system, user, TEXTS_SCHEMA, "texts", _validate_texts
        )
        written.add(u)
        fields = ["title", *settings.source_fields]
        markers = {"removed": 0, "split": 0}
        for kind in kinds:
            items = [
                {"text": s["text"].strip(), "facts": [str(i) for i in s["facts"]]}
                for s in data[kind]
            ]
            items, stats = clean_sentences(items, fields, settings.abbreviations(base))
            record["texts"][base][kind] = items
            for key in markers:
                markers[key] += stats[key]
        if markers["removed"]:
            old = record["generated"].get("markers") or {"removed": 0, "split": 0}
            record["generated"]["markers"] = {k: old.get(k, 0) + markers[k] for k in markers}
        apply_rule_checks(record, settings, src, names)
        still = {x.get("text") for x in rule_fails(record) if x.get("lang") == base}
        # Hat jede neue Textart schon in de einen Regelbefund, oder sperrt einer das ganze
        # Geschäft (untranslated_reason), würden Übersetzung und Prüfung nur kosten
        if untranslated_reason(record, settings) or not untranslated and set(kinds) <= still:
            blocking = [k for k in TEXT_KINDS if k in still] or list(kinds)
            raise _Unchanged(f"deutsche Fassung mit Befund fail in {', '.join(blocking)}")
        for lang in settings.languages[1:]:
            ids = []
            for kind in TEXT_KINDS if untranslated else kinds:
                new = record["texts"][base][kind]
                record["texts"].setdefault(lang, {})[kind] = [machine_sentence(s) for s in new]
                ids += [f"{lang}.{kind}.{n}" for n in range(1, len(new) + 1)]
            texts = _translate(src, record, settings, writer, writer_client, written, lang, ids)
            for sid, text in texts.items():
                _set_translation(record, settings, sid, text)
        if untranslated:
            record["generated"]["translation"] = {"from": base, "languages": settings.languages[1:]}
        apply_rule_checks(record, settings, src, names)
        translation = record["generated"].setdefault("translation", {})
        first_correction = translation.pop("correction", None)
        retranslate_fails(src, record, settings, writer, writer_client, names, written)
        if again := translation.pop("correction", None):
            log["translationCorrection"] = again
        if first_correction:
            translation["correction"] = first_correction
        stage = "check"
        record = ai_check(src, record, settings, checker, checker_client, checker_info)
        checked = Usage.from_dict(record["checks"]["ai"]["usage"])
        apply_rule_checks(record, settings, src, names)
    except ModelError as e:
        (checked if stage == "check" else written).add(e.usage)
        log["error"] = f"{'KI-Prüfung' if stage == 'check' else 'Schreiben'}: {e}"
    except _Unchanged as e:
        log["stopped"] = str(e)
    after = set(released_kinds(record, settings)[0]) if "error" not in log else set()
    after = set() if "stopped" in log else after
    log["accepted"] = after > released
    log["released"] = [k for k in TEXT_KINDS if k in (after if log["accepted"] else released)]
    old_written = before["generated"].get("usage")
    old_checked = (before["checks"].get("ai") or {}).get("usage")
    if log["accepted"]:
        # Die Website nennt das Datum des Texts (generated.date), erstes Schreiben in firstDate
        record["generated"].setdefault("firstDate", record["generated"].get("date"))
        record["generated"]["date"] = log["date"]
        record["generated"]["configVersion"] = settings.version
    else:
        # Mehr frei als vorher oder gar nicht: Texte und Prüfung von vorher
        record = before
    record["generated"]["usage"] = _merge_usage(old_written, written.as_dict(), writer.price)
    if record["checks"].get("ai"):
        # Verworfen ohne frühere Prüfung (nicht übersetzt): Verbrauch nur in rewrite.usage
        record["checks"]["ai"]["usage"] = _merge_usage(
            old_checked, checked.as_dict(), checker.price
        )
    log["usage"] = {
        "writer": written.as_dict(writer.price),
        "checker": checked.as_dict(checker.price),
    }
    record["generated"]["rewrite"] = log
    return apply_rule_checks(record, settings, src, names)


# Übersetzung auf Klick nach einer Bearbeitung von Hand in de (seit 0.19.4, docs/texte.md
# «Erzwungene Läufe»). Welche Sprachen fällig sind, rechnet checks.translate_targets (eine
# Quelle für Lauf und Dashboard).


class TranslationStopped(Exception):
    """Technischer Fehler (EndpointError) mitten in translate_after_edit: record und log halten
    fest, was fertig ist (zum Speichern, bezahlte Übersetzungen gehen nicht verloren), cause ist
    der Fehler, mit dem der Lauf danach abbricht."""

    def __init__(self, record: dict, log: dict, cause: EndpointError):
        super().__init__(str(cause))
        self.record = record
        self.log = log
        self.cause = cause


def _finding_order(settings: TextSettings):
    """Sortierschlüssel für Befunde der KI-Prüfung: Sprache, Textart, Satz (wie ai_check)."""
    langs = list(settings.languages)

    def key(x: dict) -> tuple:
        lang, kind = x.get("lang"), x.get("text")
        return (
            langs.index(lang) if lang in langs else len(langs),
            TEXT_KINDS.index(kind) if kind in TEXT_KINDS else len(TEXT_KINDS),
            int(x.get("sentence") or 0),
        )

    return key


def _judge_translations(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient | None,
    ids_by_lang: dict[str, list[str]],
    usage: Usage,
    errors: dict[str, str],
) -> tuple[dict[str, dict], EndpointError | None]:
    """KI-Prüfung der Satz-IDs pro Sprache, ein Auftrag pro Sprache (judge_sentences). Ergebnis:
    Urteile der geprüften Sprachen und ein technischer Fehler, nach dem nichts mehr geprüft
    wurde. Eine Sprache ohne gültiges Urteil (ModelError) bleibt ungeprüft, mit dem Fehler
    unter errors; der Verbrauch aller Aufrufe zählt zu usage."""
    parts: dict[str, dict] = {}
    for lang, ids in ids_by_lang.items():
        try:
            part = judge_sentences(src, record, settings, checker, client, set(ids))
        except ModelError as e:
            usage.add(e.usage)
            errors[lang] = f"KI-Prüfung: {e}"
            continue
        except EndpointError as e:
            # Meldung nur im Log des Laufs: Sie kann die Adresse des Servers nennen
            errors[lang] = "KI-Prüfung: technischer Fehler (EndpointError)"
            return parts, e
        usage.add(part["usage"])
        parts[lang] = part
    return parts, None


def _merge_translation_check(
    record: dict,
    settings: TextSettings,
    ai: dict,
    replaced: set[tuple[str, str]],
    parts: dict[str, dict],
    checked: set[tuple[str, str]],
    usage: Usage,
    checker: Model,
    kinds: Iterable[str],
) -> None:
    """Ergebnis einer Prüfung nur einzelner Paare (Sprache, Textart) in checks.ai zusammenführen
    (Übersetzung auf Klick und ihr Nachholen im normalen Lauf).

    findings, notes, dismissed: Einträge der Paare replaced (neu übersetzt oder geprüft)
    fallen weg, die Urteile aus parts kommen dazu, sortiert (Sprache, Textart, Satz); die
    übrigen bleiben. unchecked (Textart -> Sprachen): bisherige und neu übersetzte Paare ohne
    Prüfung, ohne die Paare checked und ohne Sprachen, die in der Textart gültig von Hand
    freigegeben sind; fehlt, wenn leer. kindHashes[K] für K aus kinds neu, wenn
    de in K gültig von Hand freigegeben ist und jede weitere Sprache von K von Hand freigegeben
    ist oder aus der heutigen deutschen Fassung übersetzt (stale_languages) und nicht unter
    unchecked steht; textsHash neu, wenn danach jede Textart aktuell ist. Verbrauch zu usage."""
    base = settings.base_language
    order = _finding_order(settings)
    for name in ("findings", "notes", "dismissed") if replaced else ():
        items = [x for x in ai.get(name) or [] if (x.get("lang"), x.get("text")) not in replaced]
        items = sorted(items + [x for p in parts.values() for x in p[name]], key=order)
        if items or name == "findings":
            ai[name] = items
        else:
            ai.pop(name, None)
    old = ai.get("unchecked") if isinstance(ai.get("unchecked"), dict) else {}
    pending: dict[str, list[str]] = {}
    for k in TEXT_KINDS:
        before = old.get(k) if isinstance(old.get(k), list) else []
        # Von Hand freigegeben zählt als geprüft (Freigabe von Hand), der Eintrag fällt weg
        hand = hand_languages(record, k, settings)
        langs = [
            lang
            for lang in settings.languages
            if (lang in before or (lang, k) in replaced)
            and (lang, k) not in checked
            and lang not in hand
        ]
        if langs:
            pending[k] = langs
    if pending:
        ai["unchecked"] = pending
    else:
        ai.pop("unchecked", None)
    fresh = {}
    for k in TEXT_KINDS:
        if k not in kinds:
            continue
        hand = hand_languages(record, k, settings)
        stale = stale_languages(record, k, settings)
        ready = base in hand and all(
            lang in hand or (lang not in stale and lang not in pending.get(k, []))
            for lang in settings.languages
            if lang != base
        )
        if ready:
            fresh[k] = kind_hash(record, k, settings.languages)
    if fresh:
        hashes = (ai.get("kindHashes") or {}) | fresh
        ai["kindHashes"] = {k: hashes[k] for k in TEXT_KINDS if k in hashes}
    if ai.get("kindHashes") and all(ai_current(record, k, settings) for k in TEXT_KINDS):
        ai["textsHash"] = texts_hash(record)
    if usage.calls:
        ai["usage"] = _merge_usage(ai.get("usage"), usage.as_dict(), checker.price)


def _follow_up_totals(parts: dict[str, dict]) -> dict[str, int]:
    follow = [p["followUp"] for p in parts.values() if p.get("followUp")]
    totals = {
        key: sum(int(x.get(key) or 0) for x in follow)
        for key in ("rounds", "sentences", "unquoted")
    }
    return {k: v for k, v in totals.items() if v}


def translate_after_edit(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    writer_client: LlmClient,
    checker: Model,
    checker_client: LlmClient | None,
    names=None,
    kinds: tuple[str, ...] = (),
    today: str | None = None,
) -> tuple[dict, dict]:
    """fr und it der Textarten kinds aus der heutigen deutschen Fassung neu übersetzen (Lauf mit
    --translate, Häkchen beim Speichern im Dashboard). Arbeitet auf einer Kopie; Ergebnis: neuer
    Stand und Protokoll (generated.retranslation). Ohne Ziel (translate_targets) unverändert
    und ohne Aufruf eines Modells.

    de bleibt Wort für Wort (Text von Hand, keine KI-Prüfung in de). Pro Sprache ein Auftrag
    über alle ihre Textarten, Satz für Satz wie translate_record: Anzahl Sätze und Belege aus
    de. Danach die Regeln und, wenn die Datei eine KI-Prüfung hat, die KI-Prüfung nur der neu
    übersetzten Sätze, ein Auftrag pro Sprache (judge_sentences; in fr und it Hinweise, solange
    ai_check.blocking_languages sie nicht nennt). Scheitert die Übersetzung einer Sprache
    (ModelError), gilt für sie der Stand von vorher. Scheitert nur ihre KI-Prüfung, bleibt die
    bezahlte Übersetzung; die Prüfung fehlt dann (checks.ai.unchecked, kindHashes der Textart
    alt, also ai_check_outdated), und ein normaler Lauf holt sie nach (check_unchecked). Ein
    technischer Fehler (EndpointError) beendet die Arbeit: Was fertig ist, kommt mit
    TranslationStopped zurück und wird gespeichert, der Lauf bricht danach ab.

    Zusammenführen in checks.ai (_merge_translation_check): Befunde, Hinweise und verworfene
    Befunde der neu übersetzten Paare (Sprache, Textart) fallen weg, die neuen Urteile kommen
    dazu, die übrigen bleiben; Modell, Datum und Prompt-Version der bisherigen Prüfung bleiben,
    der Verbrauch kommt dazu. Verlauf: pro Textart ein Eintrag translated mit den übernommenen
    (übersetzten) Sprachen und seit 0.20.2 dem Modell, das übersetzt hat (writer = Schlüssel,
    model = Kennung). Die neuen Sätze tragen kein hand. Der Verbrauch zählt immer
    (generated.usage, checks.ai.usage, Protokoll)."""
    record = copy.deepcopy(record)
    base = settings.base_language
    today = today or date.today().isoformat()
    targets, kept, skipped = translate_targets(record, settings, kinds)
    if not targets:
        return record, {}
    ai = (record.get("checks") or {}).get("ai") or None
    writer_family = ((record.get("generated") or {}).get("writer") or {}).get("family")
    if ai and writer_family and writer_family == checker.family:
        raise ValueError(f"{checker.key} gehört zur selben Familie wie das schreibende Modell")
    if ai and not ai.get("kindHashes") and ai.get("textsHash") == texts_hash(record):
        # Ältere Prüfung ohne kindHashes, passend zu den Texten vor der Übersetzung: gilt für
        # die übrigen Textarten weiter (wie beim Übernehmen eines Entwurfs)
        ai["kindHashes"] = kind_hashes(record, settings)
    by_lang = {
        lang: [k for k in TEXT_KINDS if lang in targets.get(k, [])]
        for lang in settings.languages
        if lang != base
    }
    written, checked = Usage(), Usage()
    errors: dict[str, str] = {}
    done: dict[str, list[str]] = {}
    pending: list = []
    stop: EndpointError | None = None
    german = record["texts"][base]
    for lang, lang_kinds in by_lang.items():
        if not lang_kinds:
            continue
        ids = [f"{lang}.{k}.{n}" for k in lang_kinds for n in range(1, len(german[k]) + 1)]
        try:
            texts = _translate(src, record, settings, writer, writer_client, written, lang, ids)
        except AnswerPending as e:
            pending.extend(e.paths)
            continue
        except ModelError as e:
            errors[lang] = f"Übersetzung: {e}"
            continue
        except EndpointError as e:
            # Meldung nur im Log des Laufs: Sie kann die Adresse des Servers nennen
            errors[lang] = "Übersetzung: technischer Fehler (EndpointError)"
            stop = e
            break
        current = record["texts"].setdefault(lang, {})
        for k in lang_kinds:
            current[k] = [machine_sentence(s) for s in german[k]]
        for sid, text in texts.items():
            _set_translation(record, settings, sid, text)
        done[lang] = ids
    if pending:
        # Ablauf «chat»: erst mit allen Antworten (der Aufrufer schreibt nichts)
        raise AnswerPending(pending)
    taken = {k: [lang for lang in langs if lang in done] for k, langs in targets.items()}
    taken = {k: v for k, v in taken.items() if v}
    history = record.setdefault("review", new_review()).setdefault("history", [])
    for k, langs in taken.items():
        # Seit 0.20.2 mit dem Modell, das übersetzt hat (Export review.kinds[K].translator)
        history.append(
            {
                "date": today,
                "kind": k,
                "action": "translated",
                "languages": langs,
                "writer": writer.key,
                "model": writer.model,
            }
        )
    apply_rule_checks(record, settings, src, names)
    parts: dict[str, dict] = {}
    checked_pairs: set[tuple[str, str]] = set()
    if ai:
        if stop is None:
            parts, stop = _judge_translations(
                src, record, settings, checker, checker_client, done, checked, errors
            )
        replaced = {(lang, k) for lang in done for k in by_lang[lang]}
        checked_pairs = {(lang, k) for lang in parts for k in by_lang[lang]}
        _merge_translation_check(
            record, settings, ai, replaced, parts, checked_pairs, checked, checker, targets
        )
    log: dict = {
        "date": today,
        "kinds": [k for k in TEXT_KINDS if k in kinds],
        "languages": taken,
        "writer": writer.key,
    }
    if ai:
        log["checker"] = checker.key
        if totals := _follow_up_totals(parts):
            log["followUp"] = totals
        unchecked = {
            k: [lang for lang in langs if (lang, k) not in checked_pairs]
            for k, langs in taken.items()
        }
        if unchecked := {k: v for k, v in unchecked.items() if v}:
            log["unchecked"] = unchecked
    if kept:
        log["kept"] = kept
    if skipped:
        log["skipped"] = skipped
    if errors:
        log["error"] = "; ".join(f"{lang}: {errors[lang]}" for lang in by_lang if lang in errors)
    log["usage"] = {
        "writer": written.as_dict(writer.price),
        "checker": checked.as_dict(checker.price),
    }
    gen = record.setdefault("generated", {})
    gen["usage"] = _merge_usage(gen.get("usage"), written.as_dict(), writer.price)
    gen["retranslation"] = log
    apply_rule_checks(record, settings, src, names)
    if stop is not None:
        raise TranslationStopped(record, log, stop)
    return record, log


def check_unchecked(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client: LlmClient,
    names=None,
) -> tuple[dict, Usage]:
    """KI-Prüfung nachholen, die nach einer Übersetzung auf Klick fehlt (normaler Lauf, seit
    0.19.4): nur die Sätze der Paare aus unchecked_translations, ein Auftrag pro Sprache, dann
    zusammenführen wie translate_after_edit (_merge_translation_check). Arbeitet auf einer
    Kopie; Ergebnis: neuer Stand und Verbrauch. Ohne gültiges Urteil in jeder dieser Sprachen
    ModelError mit dem Verbrauch aller Aufrufe (Stand unverändert); eine Sprache ohne Urteil
    bleibt sonst unter unchecked. Ein technischer Fehler geht an den Aufrufer."""
    record = copy.deepcopy(record)
    ai = record["checks"]["ai"]
    wanted = unchecked_translations(record, settings)
    ids_by_lang = {}
    for lang in settings.languages:
        lang_kinds = [k for k in TEXT_KINDS if lang in wanted.get(k, [])]
        ids = [
            f"{lang}.{k}.{n}"
            for k in lang_kinds
            for n in range(1, len(record["texts"][lang][k]) + 1)
        ]
        if ids:
            ids_by_lang[lang] = ids
    usage = Usage()
    errors: dict[str, str] = {}
    parts, stop = _judge_translations(
        src, record, settings, checker, client, ids_by_lang, usage, errors
    )
    if stop is not None:
        raise stop
    if not parts:
        message = "; ".join(f"{lang}: {errors[lang]}" for lang in ids_by_lang if lang in errors)
        raise ModelError(message, usage)
    checked = {(lang, k) for lang in parts for k in wanted if lang in wanted[k]}
    _merge_translation_check(record, settings, ai, checked, parts, checked, usage, checker, wanted)
    apply_rule_checks(record, settings, src, names)
    return record, usage


def decide(
    existing: dict | None,
    src: BusinessSource,
    writer: Model,
    settings,
    force: bool,
    replace_other_writer: bool = True,
    regenerate: bool = False,
) -> str:
    """generate, skip, thin_source oder source_changed. Geprüfte Texte werden nie
    überschrieben, ebenso Texte mit Eingriff von Hand (review.kinds): Ändert sich ihre Quelle,
    source_changed.

    thin_source (seit texts.yaml 0.20.3, Entscheid der Redaktion vom 17.12.2026, K44): Die
    Datei hat error mit zu wenig geprüften Fakten (too_few_facts) und dieselbe Quelle
    (source.hash): kein neuer Auftrag, bis sich die Quelle ändert; die Redaktion schaut solche
    Geschäfte von Hand an (Text von Hand, seit 0.20.1). force und regenerate schreiben trotzdem.

    replace_other_writer=False (Lauf `monitor texts run`): Ein fehlerfreier Text eines
    anderen Modells mit gleicher Quelle und Prompt-Version bleibt stehen. Neu schreiben
    ist dann ein eigener Schritt.
    regenerate (Lauf mit --regenerate, ein Klick im Dashboard): immer neu schreiben, von
    Grund auf, auch geprüfte, abgelehnte und Texte mit Eingriff.
    Mit regenerate.on_prompt_change false (config/texts.yaml) löst eine ältere
    Prompt-Version allein kein Neuschreiben aus.
    """
    if existing is None or regenerate:
        return "generate"
    review = (existing.get("review") or {}).get("status", "unreviewed")
    changed = (existing.get("source") or {}).get("hash") != src.hash()
    if review in ("reviewed", "rejected", "source_changed") or intervened_kinds(existing):
        return "source_changed" if changed and review != "source_changed" else "skip"
    if not changed and not force and too_few_facts(existing, settings) is not None:
        return "thin_source"
    gen = existing.get("generated") or {}
    same_writer = (gen.get("writer") or {}).get("key") == writer.key
    same = (
        not changed
        and (same_writer or not replace_other_writer)
        and (
            gen.get("promptVersion") == settings.prompt_version
            or not settings.regenerate_on_prompt_change
        )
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
