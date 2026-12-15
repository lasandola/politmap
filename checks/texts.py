"""KI-Texte im Export prüfen (P4 ohne, P1 mit Rohdaten).

Die Texte zu den Geschäften (Zusammenfassung, Teaser, einfache Sprache) ändern keine Kennzahl,
stehen aber auf der Seite. Im MVP prüft kein zweites Modell (Entscheide E-K10, E-K11):
umso wichtiger, dass die Kennzeichnung stimmt und jedes Zitat, auf das sich ein Satz stützt,
wörtlich im amtlichen Text steht.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

import yaml

from .config import CONFIG
from .findings import Findings

LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
# Was die Seite zeigen darf: fail wird nie exportiert (docs/texte.md)
EXPORTABLE_STATUS = {"ok", "warn"}
REVIEW_STATUS = {"unreviewed", "reviewed"}


def source_fields(path: Path = CONFIG / "texts.yaml") -> dict[str, str]:
    """Quellfeld -> Pfad in der Antwort der Schnittstelle (config/texts.yaml source.fields)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data["source"]["fields"].items()}


# Tags, die einen Absatz oder eine Zeile beenden. Andere Tags (strong, em, a) trennen nichts.
BLOCK_TAGS = {"p", "br", "div", "li", "ul", "ol", "tr", "td", "th", "table", "blockquote"}
BLOCK_TAGS |= {f"h{i}" for i in range(1, 7)}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag, attrs) -> None:
        if tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag) -> None:
        if tag in BLOCK_TAGS:
            self.parts.append(" ")


def plain(value: str) -> str:
    """Amtliches HTML als Text, ohne Markup."""
    parser = _Text()
    parser.feed(value)
    parser.close()
    return html.unescape("".join(parser.parts))


def comparable(text: str) -> str:
    """Vergleichsform: Leerraum, unsichtbare Zeichen, Anführungszeichen, Apostrophe, Striche.

    Buchstaben, Zahlen und übrige Satzzeichen bleiben, wie sie sind.
    """
    s = unicodedata.normalize("NFC", text)
    s = re.sub(r"[­​‌‍⁠﻿]", "", s)
    s = re.sub(r"[     ]", " ", s)
    s = re.sub(r"[’‘`´]", "'", s)
    s = re.sub(r"[«»“”„‹›]", '"', s)
    s = re.sub(r"[‐‑‒–—]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def _get(data: dict, path: str):
    value = data
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


@cache
def _text_config(path: Path = CONFIG / "texts.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _per_kind_release() -> bool:
    """config/texts.yaml release.per_kind: Darf eine Textart allein gesperrt sein?"""
    return bool((_text_config().get("release") or {}).get("per_kind", False))


# Gespeicherte Texte mit ihren Befunden (docs/texte.md, «Ablage und Status»)
CONTENT = CONFIG.parent / "content" / "businesses"


@cache
def _stored(business_id: int) -> dict | None:
    path = CONTENT / f"{business_id}.yaml"
    if not path.is_file():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _failing_kinds(stored: dict) -> set:
    """Textarten mit einem Befund fail in der gespeicherten Datei, None für einen Befund ohne
    Textart. Regeln tragen ihre Stufe, Befunde der KI-Prüfung haben die Stufe ai_finding aus
    config/texts.yaml (docs/texte.md, Freigabe pro Textart)."""
    checks = stored.get("checks") or {}
    out = {x.get("text") for x in checks.get("rules") or [] if x.get("level") == "fail"}
    levels = (_text_config().get("checks") or {}).get("levels") or {}
    if levels.get("ai_finding", "fail") == "fail":
        out |= {x.get("text") for x in (checks.get("ai") or {}).get("findings") or []}
    return out


def _same_sentences(stored: dict, t: dict, kinds: list[str]) -> bool:
    """Hat der Export dieselben Sätze wie die gespeicherte Datei (also wurde er aus ihr
    gebaut)? Der Export entfernt Leerzeichen am Rand."""
    texts = stored.get("texts") or {}
    for kind in kinds:
        for lang in LANGS:
            mine = [
                str(x.get("text") or "").strip() for x in (texts.get(lang) or {}).get(kind) or []
            ]
            theirs = [str(x.get("text") or "") for x in (t.get(kind) or {}).get(lang) or []]
            if mine != theirs:
                return False
    return True


def check_texts(rep: dict, findings: Findings) -> None:
    """Kennzeichnung und Form der KI-Texte (ohne Rohdaten)."""
    rid = rep.get("id", "?")
    for key, b in sorted((rep.get("businesses") or {}).items()):
        t = b.get("texts")
        if not t:
            continue
        where = f"{rid}: businesses[{b.get('number') or key}].texts"

        def err(code: str, field: str, message: str, w=where, **kw) -> None:
            findings.error("P4", code, f"{w}.{field}", message, **kw)

        checks = t.get("checks") or {}
        status = checks.get("status")
        if status not in EXPORTABLE_STATUS:
            err(
                "text_check_failed",
                "checks.status",
                "Text mit Prüfstatus fail im Export",
                actual=status,
            )
        if checks.get("aiCheck") is not True:
            # E-K10: ohne zweite Prüfung nur Warnung, und so gekennzeichnet
            if status == "ok" or "ai_check_missing" not in (checks.get("warnings") or []):
                err(
                    "text_ai_check_label",
                    "checks",
                    "Ohne KI-Prüfung, aber nicht als ungeprüft (warn, ai_check_missing) markiert",
                    actual=checks,
                )
        review = t.get("review") or {}
        if review.get("status") not in REVIEW_STATUS:
            err(
                "text_review_status",
                "review.status",
                "Unbekannter Review-Status",
                actual=review.get("status"),
            )
        languages = review.get("languages") or []
        if not set(languages) <= set(LANGS):
            err("text_review_languages", "review.languages", "Unbekannte Sprache", actual=languages)
        if review.get("status") == "reviewed" and (not review.get("date") or not languages):
            # Supervision AH6: «geprüft» ohne Datum oder Sprachen ist eine leere Angabe
            err(
                "text_review_incomplete",
                "review",
                "Als geprüft markiert, aber ohne Datum oder geprüfte Sprachen",
                actual=review,
            )
        if review.get("status") == "unreviewed" and languages:
            err(
                "text_review_incomplete",
                "review",
                "Ungeprüft, nennt aber geprüfte Sprachen",
                actual=review,
            )
        # Freigabe pro Textart (docs/texte.md, config/texts.yaml release.per_kind): Eine
        # gesperrte Textart steht unter checks.withheld und ist in allen Sprachen leer. Den
        # Teaser sperrt nie nur die Textart, und mit gesperrter Textart ist der Status warn.
        withheld = checks.get("withheld") or []
        if withheld and not _per_kind_release():
            err("text_withheld", "checks.withheld", "Gesperrte Textart ohne release.per_kind")
        if not set(withheld) <= set(KINDS) - {"teaser"} or len(set(withheld)) != len(withheld):
            err(
                "text_withheld",
                "checks.withheld",
                "Nur summary oder summaryEasy, je einmal",
                actual=withheld,
            )
        if withheld and status != "warn":
            err(
                "text_withheld",
                "checks.status",
                "Gesperrte Textart, aber nicht warn",
                actual=status,
            )
        if withheld and checks.get("aiCheck") is not True:
            err("text_withheld", "checks.aiCheck", "Gesperrte Textart ohne KI-Prüfung")
        shown = [kind for kind in KINDS if kind not in withheld]
        stored = _stored(int(b.get("id") or key))
        if stored is not None and _same_sentences(stored, t, shown):
            failing = _failing_kinds(stored)
            if not failing <= set(KINDS):
                err(
                    "text_withheld",
                    "checks",
                    "Befund fail ohne Textart in content/businesses, Text dürfte nicht erscheinen",
                )
            elif failing & set(shown):
                err(
                    "text_withheld",
                    "checks.withheld",
                    "Erschienene Textart mit Befund fail in content/businesses",
                    expected=sorted(failing),
                    actual=withheld,
                )
        for kind in KINDS:
            per_lang = t.get(kind) or {}
            if kind in withheld:
                shown = [lang for lang in LANGS if per_lang.get(lang)]
                if shown:
                    err("text_withheld", kind, "Gesperrte Textart mit Sätzen", actual=shown)
                continue
            missing = [lang for lang in LANGS if not per_lang.get(lang)]
            if missing:
                err("text_language_missing", kind, "Textart fehlt in einer Sprache", actual=missing)
            for lang in LANGS:
                for i, s in enumerate(per_lang.get(lang) or []):
                    if not str(s.get("text") or "").strip():
                        err("text_empty", f"{kind}.{lang}[{i}]", "Leerer Satz")
        url = (t.get("source") or {}).get("url")
        if url and url != (b.get("urls") or {}).get("curiaVista"):
            err(
                "text_source_url",
                "source.url",
                "Quelle zeigt auf ein anderes Geschäft",
                expected=(b.get("urls") or {}).get("curiaVista"),
                actual=url,
            )


def check_quotes(
    rep: dict, snapshot_dirs: list[Path], findings: Findings, fields: dict[str, str] | None = None
) -> None:
    """Jedes Zitat (facts[].quote) steht wörtlich im genannten amtlichen Feld (P1).

    Gesucht wird in den Snapshots des Exports; ein Zitat gilt als gefunden, wenn es in einem
    davon steht (Legislatur: mehrere Abrufe). Legislatur und Sachbereich führen keine Zitate.
    """
    fields = fields if fields is not None else source_fields()
    rid = rep.get("id", "?")
    cache: dict[tuple[int, str], list[dict]] = {}

    def payloads(bid: int, lang: str) -> list[dict]:
        if (bid, lang) not in cache:
            found = []
            for folder in snapshot_dirs:
                f = folder / "businesses" / f"{bid}_{lang}.json"
                if f.exists():
                    found.append(json.loads(f.read_text(encoding="utf-8"))["payload"])
            cache[(bid, lang)] = found
        return cache[(bid, lang)]

    for key, b in sorted((rep.get("businesses") or {}).items()):
        t = b.get("texts")
        if not t:
            continue
        bid = int(b.get("id", key))
        where = f"{rid}: businesses[{b.get('number') or key}].texts"
        for kind in KINDS:
            for lang, sentences in sorted((t.get(kind) or {}).items()):
                for i, s in enumerate(sentences or []):
                    for fact in s.get("facts") or []:
                        _check_fact(
                            fact,
                            bid,
                            payloads,
                            fields,
                            findings,
                            f"{where}.{kind}.{lang}[{i}].facts[{fact.get('id')}]",
                        )


def _check_fact(fact: dict, bid: int, payloads, fields, findings: Findings, where: str) -> None:
    name, lang, quote = fact.get("field"), fact.get("lang"), fact.get("quote") or ""
    if name != "title" and name not in fields:
        findings.error("P1", "text_quote_field", where, "Unbekanntes Quellfeld", actual=name)
        return
    sources = payloads(bid, lang)
    if not sources:
        findings.error(
            "P1",
            "text_quote_no_source",
            where,
            "Geschäft in dieser Sprache nicht in den Rohdaten",
            actual=lang,
        )
        return
    wanted = comparable(quote)
    for payload in sources:
        value = payload.get("title") if name == "title" else _get(payload, fields[name])
        if wanted and isinstance(value, str) and wanted in comparable(plain(value)):
            return
    findings.error(
        "P1",
        "text_quote_not_found",
        where,
        "Zitat steht nicht im amtlichen Text",
        actual=quote[:200],
    )
