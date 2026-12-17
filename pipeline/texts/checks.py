"""Regelbasierte Prüfungen der KI-Texte. Unabhängig vom Modell, ohne Sprachmodell.

Ein Befund hat eine Stufe aus config/texts.yaml: fail (seine Textart erscheint nicht, Befunde
ohne Textart sperren das ganze Geschäft; einen weichen Befund hebt eine gültige Freigabe von
Hand in seiner Sprache auf, einen harten nur eine, die ihn ausdrücklich übersteuert,
release_state) oder warn (Hinweis für das Review).
Zitate, Personennamen, deutsche Wörter, die Schreibweise amtlicher Bezeichnungen in fr und it
und die Form der Bundesstellen brauchen die Rohdaten (SOURCE_CHECKS), alles andere prüft
nur die Datei selbst und läuft deshalb auch in CI.
"""

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache

from . import glossary as gloss
from .markers import marker_pattern
from .settings import TEXT_KINDS, TextSettings
from .source import BusinessSource, member_name_sets, normalize

SOURCE_CHECKS = {"quote_not_found", "person_name", "german_word", "glossary_form", "office_form"}
PERSON_NAME = "person_name"
AI_OUTDATED = "ai_check_outdated"
# Grund einer Sperre (review.reasons): Übersetzung älter als die Bearbeitung in de (0.19.5)
TRANSLATION_STALE = "translation_stale"
# Fehler eines Geschäfts mit zu wenig geprüften Fakten (facts.min), meist zu wenig amtlicher
# Text (Petitionen mit nur einem Titel). Einzige Quelle für Schreiben (generate_record), Lesen
# (facts_error_count: decide, too_few_facts, Dashboard) und Doku (docs/texte.md, error).
FACTS_ERROR = "nur {n} geprüfte Fakten"
_FACTS_ERROR = re.compile(re.escape(FACTS_ERROR).replace(re.escape("{n}"), r"(\d+)"))


def facts_error_count(error: str | None) -> int | None:
    """Anzahl Fakten, wenn error genau FACTS_ERROR mit einer ganzen Zahl ist, sonst None."""
    m = _FACTS_ERROR.fullmatch(str(error or ""))
    return int(m.group(1)) if m else None


# Tausendertrenner: Apostrophe, Leerzeichen und jede Art von festem oder schmalem
# Leerzeichen (U+00A0, U+2000 bis U+200A, U+202F), wie sie in amtlichen Texten vorkommen.
# Seit 0.19.1 gilt eine Gruppe nach einem Trenner nur, wenn die Ziffern davor 1 bis 3 sind
# (ohne Ziffer davor) und jede Gruppe genau 3 Ziffern hat: «1 200 000» ist eine Zahl, «bis
# 2030 200 Stellen» sind zwei (Fehleranalyse vom 16.12.2026: 25.4111, 25.4608).
_GROUP = "\u2019' \u00a0\u2000-\u200a\u202f"
_NUMBER = re.compile(rf"(?<!\d)(?:\d{{1,3}}(?:[{_GROUP}]\d{{3}}(?!\d))+|\d+)(?:[.,]\d+)*")
# Datum in Ziffern (T.M.JJJJ), in Vergleichsform ohne führende Nullen
_NUMERIC_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_LETTERS = re.compile(r"[^\W\d_]+")
_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")
_VOWELS = {
    "de": "aeiouyäöü",
    "fr": "aeiouyàâäéèêëîïôöùûüœæ",
    "it": "aeiouàèéìíòóùú",
}
_ABBREVIATIONS = set(
    "art abs bst ziff lit nr mio mrd bzw ca vgl kt iv mo po pa dr prof al etc cf let cpv lett "
    "cap ecc vol fr chf ch no mme mm st".split()
)
_BREAK = re.compile(r"([.!?])\s+([A-ZÄÖÜÀ-Ý«\"][^\W\d_]*)")


def several_sentences(text: str, months: Iterable[str] = ()) -> bool:
    """Grobe Erkennung mehrerer Sätze in einem Satzobjekt (Abkürzungen, Daten ausgenommen).
    months: Monatsnamen aller Sprachen (numbers.months), «5. Juni» beendet keinen Satz."""
    months = {m.casefold() for m in months}
    for m in _BREAK.finditer(text):
        if m.group(1) == ".":
            prev = re.search(r"([^\W_]+)$", text[: m.start()])
            token = prev.group(1).lower() if prev else ""
            if token in _ABBREVIATIONS or len(token) == 1:
                continue
            if token.isdigit() and m.group(2).casefold() in months:
                continue
        return True
    return False


def language_of(text: str, settings: TextSettings) -> str | None:
    """Sprache nach häufigen, eindeutigen Funktionswörtern (settings.language_words): jedes
    Wort des Texts in der Liste einer Sprache ist ein Treffer. Erkannt ist die Sprache mit
    den meisten Treffern, wenn sie mindestens wrong_language.min_lead mehr hat als jede andere,
    sonst None (knappe Lage, kein Befund)."""
    vocab = settings.language_words
    if not vocab:
        return None
    tokens = [w.lower() for w in words(text)]
    hits = {lang: sum(t in listed for t in tokens) for lang, listed in vocab.items()}
    best = max(hits, key=hits.get)
    runner_up = max((n for lang, n in hits.items() if lang != best), default=0)
    if hits[best] - runner_up < settings.language_min_lead:
        return None
    return best


def number_set(text: str) -> set[str]:
    """Zahlen in Vergleichsform: ohne Tausendertrennzeichen, Komma als Punkt, ohne führende
    Nullen; ein Datum T.M.JJJJ (Tag 1 bis 31, Monat 1 bis 12) auch ohne führende Nullen im
    Monat (seit 0.19.1: «05.06.2026» wird 5.6.2026)."""
    out = set()
    for raw in _NUMBER.findall(text):
        n = re.sub(f"[{_GROUP}]", "", raw).replace(",", ".")
        date = _NUMERIC_DATE.fullmatch(n)
        if date and 1 <= int(date[1]) <= 31 and 1 <= int(date[2]) <= 12:
            out.add(f"{int(date[1])}.{int(date[2])}.{date[3]}")
            continue
        head, _, tail = n.partition(".")
        out.add((head.lstrip("0") or "0") + (f".{tail}" if tail else ""))
    return out


@lru_cache(maxsize=16)
def _names_pattern(names: tuple[str, ...]) -> re.Pattern | None:
    if not names:
        return None
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(rf"(?<![^\W_])(?:{alternation})(?![^\W_])", re.IGNORECASE)


@lru_cache(maxsize=16)
def _month_date_pattern(months: tuple[str, ...]) -> re.Pattern:
    alternation = "|".join(re.escape(m) for m in sorted(months, key=len, reverse=True))
    return re.compile(
        rf"(?<![\d.,])(\d{{1,2}})(?:\.|er|°|º)?\s+({alternation})\s+(\d{{4}})(?!\d)",
        re.IGNORECASE,
    )


def number_text(text: str, lang: str | None, settings: TextSettings | None) -> str:
    """Text, aus dem die Zahlenregeln Zahlen lesen (docs/texte.md, «Zahlen lesen», seit
    0.19.1). Ohne settings unverändert. Sonst: Jeder Name aus numbers.names (ganzes Wort,
    ohne Gross-/Kleinschreibung, «COVID-19») wird Leerzeichen; jedes Datum mit Monatsname aus
    numbers.months der Sprache wird T.M.JJJJ: Tag mit 1 oder 2 Ziffern (ohne Ziffer, Punkt
    oder Komma davor, Wert 1 bis 31), danach ohne Abstand «.», «er», «°» oder «º» oder nichts,
    Leerraum, Monatsname, Leerraum, Jahr mit 4 Ziffern (ohne Ziffer danach). «1. Januar 2027»,
    «1er janvier 2027» und «1° gennaio 2027» werden 1.1.2027."""
    if settings is None:
        return text
    names = _names_pattern(tuple(settings.number_names))
    if names is not None:
        text = names.sub(" ", text)
    months = settings.month_numbers.get(lang or "")
    if not months:
        return text

    def numeric(m: re.Match) -> str:
        if not 1 <= int(m[1]) <= 31:
            return m[0]
        return f"{int(m[1])}.{months[m[2].casefold()]}.{m[3]}"

    return _month_date_pattern(tuple(months)).sub(numeric, text)


def word_numbers(text: str, lang: str | None, settings: TextSettings | None) -> set[str]:
    """Zahlen aus Zahlwörtern der Sprache (numbers.words): jedes Wort aus Buchstaben (ohne
    Ziffern, Apostroph und Bindestrich trennen) ohne Gross-/Kleinschreibung. Sie belegen eine
    Ziffer, lösen aber keinen Befund aus (seit 0.19.1)."""
    table = settings.number_words.get(lang or "") if settings else None
    if not table:
        return set()
    return {table[w.casefold()] for w in _LETTERS.findall(text) if w.casefold() in table}


def sentence_numbers(text: str, lang: str | None, settings: TextSettings | None) -> set[str]:
    """Zahlen eines Satzes für number_not_in_quotes: number_set nach number_text."""
    return number_set(number_text(text, lang, settings))


_YEAR = r"(?:19|20)\d\d"
_DASHES = "\\-\u2010-\u2014"
_YEAR_RANGE = re.compile(rf"(?<![\d.])({_YEAR})\s?[{_DASHES}]\s?({_YEAR})(?![\d.]?\d)")
# «2027 bis 2029», «von 2027 bis 2029», «de 2027 à 2029», «dal 2027 al 2029»; mit «und»,
# «et», «e», «a» nur nach «zwischen», «entre», «tra», «fra», «da»
_YEAR_RANGE_WORDS = re.compile(
    rf"(?:\b(?:von|vom|de|du|dal|dall'|da)\s+(?:il\s+|l')?)?({_YEAR})\s+"
    rf"(?:bis|à|au|al|jusqu'en)\s+(?:il\s+|l')?({_YEAR})(?!\d)"
    rf"|\b(?:zwischen|entre|tra|fra|da)\s+(?:il\s+|l')?({_YEAR})\s+(?:und|et|e|a)\s+"
    rf"(?:il\s+|l')?({_YEAR})(?!\d)",
    re.IGNORECASE,
)
_YEAR_ALONE = re.compile(rf"(?<![\d.,'\u2019])({_YEAR})(?![\d]|[.,]\d)")


def year_intervals(text: str) -> set[str]:
    """Jahre und Jahresspannen als Abschnitte, für den Vergleich der Sprachen. Eine Spanne
    («2029-2031», «von 2029 bis 2031», «de 2029 à 2031») ist ein Abschnitt, ein einzelnes
    Jahr auch. Nur direkt anschliessende Abschnitte werden zusammengelegt: «2028 sowie
    2029–2031» gleicht «2028–2031»; ein Jahr innerhalb einer Spanne bleibt eigens stehen,
    damit «ab 2030, 2028–2031» nicht «dès 2029, 2028–2031» gleicht."""
    return _years(text)[0]


def _years(text: str) -> tuple[set[str], list[tuple[int, int]]]:
    """Abschnitte und die Stellen im Text, an denen Jahre stehen."""
    parts: list[tuple[int, int]] = []
    taken: list[tuple[int, int]] = []
    for pattern in (_YEAR_RANGE_WORDS, _YEAR_RANGE):
        for m in pattern.finditer(text):
            if any(a <= m.start() < b for a, b in taken):
                continue
            years = [g for g in m.groups() if g]
            first, last = int(years[0]), int(years[1])
            if 0 < last - first <= 30:
                parts.append((first, last))
                taken.append(m.span())
    for m in _YEAR_ALONE.finditer(text):
        if not any(a <= m.start() < b for a, b in taken):
            year = int(m.group(1))
            parts.append((year, year))
            taken.append(m.span())
    merged: list[tuple[int, int]] = []
    for first, last in sorted(set(parts)):
        if merged and first == merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], last)
        else:
            merged.append((first, last))
    return {str(a) if a == b else f"{a}\u2013{b}" for a, b in merged}, taken


def numbers_for_comparison(text: str, units: dict[str, str]) -> set[str]:
    """Zahlen eines Textes für numbers_differ_between_languages: Jahre als Abschnitte
    (year_intervals), die übrigen Zahlen wie number_set, dazu Zahl samt Einheit."""
    intervals, spans = _years(text)
    rest = text
    for a, b in spans:
        rest = rest[:a] + " " * (b - a) + rest[b:]
    return number_set(rest) | unit_pairs(text, units) | intervals


def _number_parts(text: str) -> set[str]:
    """Zahlen und ihre Teile (Daten wie 05.06.2026 auch als 5, 6, 2026)."""
    out = set()
    for n in number_set(text):
        out.add(n)
        out |= {p.lstrip("0") or "0" for p in n.split(".")}
    return out


def _evidence(record: dict, settings: TextSettings | None) -> list[tuple[str, str]]:
    """Belegtexte mit Sprache: Zitate der Belegliste (Sprache des Fakts, sonst die erste
    Sprache) und der amtliche Titel in jeder Sprache."""
    base = settings.languages[0] if settings else "de"
    out = [(x.get("quote", "") or "", x.get("lang") or base) for x in record.get("facts") or []]
    out += [(t or "", lang) for lang, t in (record.get("title") or {}).items()]
    return out


def quote_numbers(record: dict, settings: TextSettings | None = None) -> set[str]:
    """Belegte Zahlen: aus allen Zitaten der Belegliste und dem amtlichen Titel, mit settings
    nach number_text gelesen und mit den Zahlwörtern ihrer Sprache (word_numbers)."""
    out: set[str] = set()
    for text, lang in _evidence(record, settings):
        out |= _number_parts(number_text(text, lang, settings))
        out |= word_numbers(text, lang, settings)
    return out


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def _syllables(word: str, lang: str) -> int:
    w = word.lower()
    groups = len(re.findall(f"[{_VOWELS[lang]}]+", w))
    if lang == "fr" and groups > 1 and re.search(r"[^aeiouy]e(s|nt)?$", w):
        groups -= 1  # stummes e
    return max(groups, 1)


def readability(text: str, lang: str, sentences: int) -> float | None:
    """de: Amstad, fr: Kandel und Moles, it: Gulpease. Höher = leichter."""
    ws = words(text)
    if not ws or not sentences:
        return None
    asl = len(ws) / sentences
    if lang == "it":
        letters = sum(len(re.sub(r"[^\w]", "", w)) for w in ws)
        return round(89 + (300 * sentences - 10 * letters) / len(ws), 1)
    asw = sum(_syllables(w, lang) for w in ws) / len(ws)
    if lang == "de":
        return round(180 - asl - 58.5 * asw, 1)
    if lang == "fr":
        return round(207 - 1.015 * asl - 73.6 * asw, 1)
    return None


# Herkunft eines Satzes in content/businesses/<id>.yaml (seit config/texts.yaml 0.20.2): Den
# Text hat die Redaktion geschrieben (apply-draft, docs/texte.md «Herkunft eines Satzes»). Zählt
# in keinem Hash: Er ändert weder Text noch Beleg.
HAND_KEY = "hand"


def _without_hand(texts: dict) -> dict:
    """texts ohne die Herkunft der Sätze (HAND_KEY), sonst unverändert: Dateien ohne Herkunft
    ergeben dasselbe JSON wie bisher."""
    out: dict = {}
    for lang, kinds in texts.items():
        if not isinstance(kinds, dict):
            out[lang] = kinds
            continue
        out[lang] = {
            kind: [
                {k: v for k, v in s.items() if k != HAND_KEY} if isinstance(s, dict) else s
                for s in sentences
            ]
            if isinstance(sentences, list)
            else sentences
            for kind, sentences in kinds.items()
        }
    return out


def texts_hash(record: dict) -> str:
    """Hash aller Texte (checks.ai.textsHash), ohne die Herkunft der Sätze (hand)."""
    texts = _without_hand(record.get("texts") or {})
    raw = json.dumps(texts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def machine_sentence(sentence: dict) -> dict:
    """Kopie eines Satzes ohne Herkunft von Hand: für Sätze, die ein Modell schreibt oder
    übersetzt (Übersetzung, Korrektur, Neuschreiben)."""
    return {k: v for k, v in sentence.items() if k != HAND_KEY}


def written_languages(record: dict, kind: str, hand: list[str]) -> list[str]:
    """Sprachen aus hand (H(K), gültig von Hand freigegeben, in dieser Folge), in denen die
    Textart Sätze hat und jeder Satz hand: true trägt («von Menschen geschrieben», Export
    review.kinds[K].written, docs/texte.md «Für den Export»)."""
    out = []
    for lang in hand:
        sentences = _sentences(record, lang, kind)
        if sentences and all(isinstance(s, dict) and s.get(HAND_KEY) is True for s in sentences):
            out.append(lang)
    return out


def last_translation(record: dict, kind: str) -> dict | None:
    """Letzter Eintrag translated der Textart in review.history (Folge der Liste), nach dem kein
    Eintrag regenerated mehr folgt; None ohne solchen. Grundlage von review.kinds[K].translator
    im Export (docs/texte.md «Für den Export»)."""
    found = None
    for x in (record.get("review") or {}).get("history") or []:
        if not isinstance(x, dict):
            continue
        if x.get("action") == "regenerated":
            found = None
        elif x.get("kind") == kind and x.get("action") == "translated":
            found = x
    return found


def _plain_sentences(sentences: list[dict] | None) -> list[dict]:
    """Sätze für die Hashes: nur Text und Belege, unverändert (docs/texte.md, Freigabe von
    Hand)."""
    return [
        {"text": s.get("text", ""), "facts": [str(i) for i in s.get("facts") or []]}
        for s in sentences or []
    ]


def lang_hash(record: dict, kind: str, lang: str) -> str:
    """Hash der Sätze einer Textart in einer Sprache (Text und Belege), für review.kinds
    (hashes): SHA-256 über json.dumps der Liste [{"text", "facts"}] mit sort_keys und
    ensure_ascii=False, die ersten 12 Hex-Zeichen. Ohne Sätze die Liste []."""
    raw = json.dumps(
        _plain_sentences(_sentences(record, lang, kind)), ensure_ascii=False, sort_keys=True
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def kind_hash(record: dict, kind: str, languages: list[str]) -> str:
    """Hash einer Textart über alle Sprachen (checks.ai.kindHashes): wie lang_hash, über das
    Objekt {Sprache: Liste der Sätze} aller Sprachen der Konfiguration."""
    payload = {lang: _plain_sentences(_sentences(record, lang, kind)) for lang in languages}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def kind_hashes(record: dict, settings: TextSettings) -> dict[str, str]:
    return {k: kind_hash(record, k, settings.languages) for k in TEXT_KINDS}


def ai_current(record: dict, kind: str, settings: TextSettings) -> bool:
    """Passt die KI-Prüfung zur Textart? Mit checks.ai.kindHashes (seit 0.17.0) pro Textart,
    ältere Prüfungen über checks.ai.textsHash (alle Texte)."""
    ai = (record.get("checks") or {}).get("ai") or {}
    if not ai:
        return False
    hashes = ai.get("kindHashes")
    # Auch ein leeres kindHashes gilt pro Textart (wie die Nachrechnung in checks/)
    if isinstance(hashes, dict):
        return hashes.get(kind) == kind_hash(record, kind, settings.languages)
    return ai.get("textsHash") == texts_hash(record)


def intervened_kinds(record: dict) -> set[str]:
    """Textarten mit Eingriff von Hand (review.kinds approved oder rejected). Kein Modell
    ändert sie (docs/texte.md, Freigabe von Hand)."""
    kinds = (record.get("review") or {}).get("kinds") or {}
    return {
        k
        for k, v in kinds.items()
        if k in TEXT_KINDS and (v or {}).get("status") in ("approved", "rejected")
    }


def hand_languages(record: dict, kind: str, settings: TextSettings) -> list[str]:
    """Sprachen, in denen die Textart gültig von Hand freigegeben ist: review.kinds[kind] hat
    Status approved, nennt die Sprache unter languages, und hashes[Sprache] gleicht dem Hash
    der heutigen Sätze (lang_hash). Ändert sich der Text, verfällt die Freigabe."""
    entry = ((record.get("review") or {}).get("kinds") or {}).get(kind) or {}
    if entry.get("status") != "approved":
        return []
    hashes = entry.get("hashes") or {}
    listed = set(entry.get("languages") or [])
    return [
        lang
        for lang in settings.languages
        if lang in listed and hashes.get(lang) == lang_hash(record, kind, lang)
    ]


def hand_edited_languages(record: dict, kind: str, settings: TextSettings) -> list[str]:
    """Übersetzungen, die eine neue Übersetzung auf Klick (--translate, seit 0.19.4) stehen
    lässt: Sprachen ausser der Ausgangssprache, in denen die Textart gültig von Hand
    freigegeben ist (hand_languages) und die review.history nach der letzten Übersetzung
    dieser Textart in dieser Sprache (Eintrag translated) als bearbeitet führt (Eintrag edited
    mit dieser Textart und Sprache). Reihenfolge wie in der Konfiguration."""
    base = settings.base_language
    hand = set(hand_languages(record, kind, settings))
    history = (record.get("review") or {}).get("history") or []
    out = []
    for lang in settings.languages:
        if lang == base or lang not in hand:
            continue
        edited = False
        for x in history:
            if not isinstance(x, dict) or x.get("kind") != kind:
                continue
            if lang not in (x.get("languages") or []):
                continue
            if x.get("action") == "edited":
                edited = True
            elif x.get("action") == "translated":
                edited = False
        if edited:
            out.append(lang)
    return out


def stale_languages(record: dict, kind: str, settings: TextSettings) -> list[str]:
    """Übersetzungen der Textart, die älter sind als die letzte Bearbeitung der Ausgangssprache
    (seit 0.19.4, Lauf mit --translate): Sprachen ausser der Ausgangssprache B, für die
    review.history (in der Folge der Liste) nach dem letzten Eintrag edited mit dieser Textart
    und B unter languages keinen Eintrag translated mit dieser Textart und dieser Sprache hat.
    Ein Eintrag regenerated (Geschäft von Grund auf neu, mit neuer Übersetzung) setzt zurück.
    Ohne Bearbeitung von B keine. Reihenfolge wie in der Konfiguration."""
    base = settings.base_language
    others = [lang for lang in settings.languages if lang != base]
    stale: set[str] = set()
    history = (record.get("review") or {}).get("history")
    # Nur Listen zählen (wie die Nachrechnung in checks/): kein Teilwort aus einem Text
    for x in history if isinstance(history, list) else []:
        if not isinstance(x, dict):
            continue
        action = x.get("action")
        if action == "regenerated":
            stale = set()
            continue
        if x.get("kind") != kind:
            continue
        langs = x.get("languages")
        langs = langs if isinstance(langs, list) else []
        if action == "edited" and base in langs:
            stale = set(others)
        elif action == "translated":
            stale -= {lang for lang in others if lang in langs}
    return [lang for lang in others if lang in stale]


def translate_targets(
    record: dict, settings: TextSettings, kinds: Iterable[str]
) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, str]]:
    """Was --translate neu übersetzt (seit 0.19.4), eine Quelle für Lauf und Dashboard
    (translate_due). Ergebnis (targets, kept, skipped), je in der Folge von TEXT_KINDS:
    targets Textart -> Sprachen ohne die Ausgangssprache, die aus der heutigen deutschen
    Fassung neu übersetzt werden: älter als die letzte Bearbeitung in de (stale_languages) und
    nicht von Hand behalten; kept Textart -> Sprachen, die als Bearbeitung von Hand stehen
    bleiben (hand_edited_languages); skipped Textart -> Grund, warum die Textart nichts
    übersetzt: de nicht gültig von Hand freigegeben (auch abgelehnt), ohne Sätze in de, jede
    Übersetzung von Hand bearbeitet, oder nichts fällig (schon aus der heutigen Fassung
    übersetzt)."""
    base = settings.base_language
    others = [lang for lang in settings.languages if lang != base]
    texts = record.get("texts") or {}
    targets: dict[str, list[str]] = {}
    kept: dict[str, list[str]] = {}
    skipped: dict[str, str] = {}
    wanted = set(kinds)
    for kind in TEXT_KINDS:
        if kind not in wanted:
            continue
        if base not in hand_languages(record, kind, settings):
            skipped[kind] = f"{base} nicht gültig von Hand freigegeben"
            continue
        if not (texts.get(base) or {}).get(kind):
            skipped[kind] = f"ohne Sätze in {base}"
            continue
        stay = hand_edited_languages(record, kind, settings)
        stale = stale_languages(record, kind, settings)
        langs = [x for x in stale if x not in stay]
        if stay:
            kept[kind] = stay
        if langs:
            targets[kind] = langs
        elif all(x in stay for x in others):
            skipped[kind] = "jede Übersetzung von Hand bearbeitet"
        elif stay:
            skipped[kind] = (
                "nichts fällig: von Hand bearbeitet oder schon aus der heutigen deutschen "
                "Fassung übersetzt"
            )
        else:
            skipped[kind] = "nichts fällig: schon aus der heutigen deutschen Fassung übersetzt"
    return targets, kept, skipped


def translate_blocked(
    record: dict | None,
    settings: TextSettings,
    source_hash: str | None = None,
    checker_family: str | None = None,
) -> str | None:
    """Warum --translate bei einem Geschäft gar nichts tut (seit 0.19.4), None = Textarten
    prüfen (translate_targets): no_text (keine Datei, keine Texte oder error), source_changed
    (mit source_hash: Quelle seit dem Text geändert), review_status (review.status weder
    unreviewed noch reviewed), same_family (die Datei hat eine KI-Prüfung, und das schreibende
    Modell der Datei gehört zur Familie checker_family des Prüfers)."""
    if not record or record.get("error") or not record.get("texts"):
        return "no_text"
    if source_hash is not None and (record.get("source") or {}).get("hash") != source_hash:
        return "source_changed"
    if (record.get("review") or {}).get("status", "unreviewed") not in PUBLISHED_REVIEW:
        return "review_status"
    family = ((record.get("generated") or {}).get("writer") or {}).get("family")
    if checker_family and (record.get("checks") or {}).get("ai") and family == checker_family:
        return "same_family"
    return None


def translate_due(
    record: dict | None,
    settings: TextSettings,
    kind: str,
    source_hash: str | None = None,
    checker_family: str | None = None,
) -> list[str]:
    """Sprachen, die ein Lauf `run --translate <kind>` für dieses Geschäft jetzt neu übersetzen
    würde (Dashboard kinds[K].translateDue): leer, wenn translate_blocked einen Grund nennt,
    sonst targets[kind] aus translate_targets. Leer heisst: Der Lauf ruft kein Modell auf."""
    if translate_blocked(record, settings, source_hash, checker_family):
        return []
    return translate_targets(record, settings, (kind,))[0].get(kind, [])


def unchecked_translations(record: dict, settings: TextSettings) -> dict[str, list[str]]:
    """Übersetzungen auf Klick ohne KI-Prüfung (checks.ai.unchecked, seit 0.19.4): Textart ->
    Sprachen, deren neu übersetzte Sätze die KI-Prüfung nicht bekamen (keine gültige Antwort
    oder Abbruch). Nur Textarten, deren Prüfung nicht aktuell ist (ai_current), nur Sprachen
    ausser der Ausgangssprache mit Sätzen, die nicht gültig von Hand freigegeben sind; Folge
    von TEXT_KINDS und der Konfiguration. Ein normaler Lauf holt ihre Prüfung nach."""
    ai = (record.get("checks") or {}).get("ai") or {}
    stored = ai.get("unchecked")
    if not isinstance(stored, dict):
        return {}
    base = settings.base_language
    out = {}
    for kind in TEXT_KINDS:
        langs = stored.get(kind)
        if not isinstance(langs, list) or ai_current(record, kind, settings):
            continue
        hand = hand_languages(record, kind, settings)
        mine = [
            lang
            for lang in settings.languages
            if lang != base
            and lang in langs
            and lang not in hand
            and _sentences(record, lang, kind)
        ]
        if mine:
            out[kind] = mine
    return out


def ai_check_needed(
    record: dict, kind: str, settings: TextSettings, hand: list[str] | None = None
) -> bool:
    """Braucht die Textart eine KI-Prüfung, damit sie bei checks.status fail erscheint (seit
    0.19.5, Entscheid der Redaktion vom 17.12.2026, K37)? Nein, wenn release.per_kind gilt und
    jede Sprache aus ai_check.blocking_languages in der Textart gültig von Hand freigegeben ist
    (hand_languages): Nur dort kann ein Befund der KI sperren, und eine Fassung von Hand prüft
    keine KI. Ist die Liste leer, braucht keine Textart eine. Ohne release.per_kind immer ja."""
    if not settings.release_per_kind:
        return True
    hand = hand_languages(record, kind, settings) if hand is None else hand
    return not settings.check_blocking_languages <= set(hand)


def stale_unapproved(
    record: dict, kind: str, settings: TextSettings, hand: list[str] | None = None
) -> list[str]:
    """Zielsprachen der Textart, die älter sind als die letzte Bearbeitung in der
    Ausgangssprache (stale_languages, «fällig» wie beim Lauf mit --translate) und nicht gültig
    von Hand freigegeben (hand_languages), in der Folge der Konfiguration. Braucht die Textart
    keine KI-Prüfung (ai_check_needed), sperren diese Sprachen sie an Stelle der fehlenden oder
    veralteten Prüfung (release_state, seit 0.19.5): Eine Übersetzung der früheren deutschen
    Fassung erscheint nie neben der Bearbeitung von Hand."""
    hand = hand_languages(record, kind, settings) if hand is None else hand
    return [lang for lang in stale_languages(record, kind, settings) if lang not in hand]


def ai_waived(
    record: dict, kind: str, settings: TextSettings, hand: list[str] | None = None
) -> bool:
    """Hält eine fehlende oder veraltete KI-Prüfung die Textart nicht zurück (seit 0.19.5)?
    Wahr, wenn sie keine KI-Prüfung braucht (ai_check_needed) und keine fällige Zielsprache
    ohne Freigabe von Hand hat (stale_unapproved). So rechnet release_state Schritt 5, und
    die Freigabeliste K18 (run.publish_reasons) lässt ai_check_outdated einer solchen Textart
    nicht mehr zurückhalten."""
    hand = hand_languages(record, kind, settings) if hand is None else hand
    return not ai_check_needed(record, kind, settings, hand) and not stale_unapproved(
        record, kind, settings, hand
    )


def hand_overrides(
    record: dict,
    kind: str,
    settings: TextSettings,
    hand: list[str] | None = None,
    names=None,
) -> dict[str, list[str]]:
    """Gültig übersteuerte harte Regeln O(K, L) (seit 0.19.0): review.kinds[kind].overrides[L]
    für jede Sprache L, in der die Textart gültig von Hand freigegeben ist (hand_languages).
    Verfällt die Freigabe einer Sprache (Text geändert), verfällt auch ihr Übersteuern. Nur
    Sprachen mit mindestens einer Regel, Regeln wie gespeichert (Texte, keine anderen Werte),
    ohne die Regeln unter review.not_overridable: Die hebt keine Datei auf, auch eine alte oder
    von Hand geänderte nicht. Mit names (Namen aus den Rohdaten) ohne person_name in jeder
    Sprache, in der ein Satz der Textart oder ein Beleg dieser Sätze einen vollen Namen enthält
    (full_name_kinds): Ein voller Name lässt sich nie übersteuern."""
    entry = ((record.get("review") or {}).get("kinds") or {}).get(kind) or {}
    stored = entry.get("overrides") if entry.get("status") == "approved" else None
    if not isinstance(stored, dict) or not stored:
        return {}
    hand = hand_languages(record, kind, settings) if hand is None else hand
    fixed = settings.not_overridable
    named = {lang for _, lang in full_name_kinds(record, settings, names, (kind,))}
    out = {}
    for lang in hand:
        checks = stored.get(lang)
        if not isinstance(checks, list):
            continue
        rules = [x for x in checks if isinstance(x, str) and x not in fixed]
        if lang in named:
            rules = [x for x in rules if x != PERSON_NAME]
        if rules:
            out[lang] = rules
    return out


def _lifted(finding: dict, langs: list[str], over: dict[str, list[str]]) -> bool:
    """Steht der check des Befunds in O(K, L) jeder der Sprachen langs?"""
    check = finding.get("check")
    return bool(langs) and all(check in over.get(lang, ()) for lang in langs)


def finding_overridden(record: dict, finding: dict, settings: TextSettings, names=None) -> bool:
    """Ist ein harter Befund fail überall, wo er gilt, von Hand übersteuert (Dashboard)? An einer
    Textart K: in jeder Sprache, für die er gilt (seine oder ohne lang alle), steht sein check
    in O(K, L). Ohne Textart: Jede nicht abgelehnte Textart ist voll von Hand freigegeben und
    hat den check in O(K, L) jeder Sprache, und es gibt mindestens eine solche Textart. Weiche
    Befunde, Hinweise und Regeln unter review.not_overridable: nie (eine Freigabe hebt weiche
    ohne Übersteuern auf, die nie übersteuerbaren stehen nicht in O(K, L)). names wie bei
    hand_overrides (ohne person_name, wo ein voller Name steht)."""
    if finding.get("level") != "fail" or not settings.can_override(finding.get("check", "")):
        return False
    if not settings.release_per_kind:
        return False
    langs = settings.languages
    kind = finding.get("text")
    if kind in TEXT_KINDS:
        applies = [finding["lang"]] if finding.get("lang") else list(langs)
        return _lifted(finding, applies, hand_overrides(record, kind, settings, names=names))
    entries = (record.get("review") or {}).get("kinds") or {}
    open_kinds = [k for k in TEXT_KINDS if (entries.get(k) or {}).get("status") != "rejected"]
    return bool(open_kinds) and all(
        _lifted(finding, langs, hand_overrides(record, k, settings, names=names))
        for k in open_kinds
    )


def _sentences(record: dict, lang: str, kind: str) -> list[dict]:
    return ((record.get("texts") or {}).get(lang) or {}).get(kind) or []


def _finding(settings: TextSettings, check: str, detail: str, **where) -> dict:
    out = {"check": check, "level": settings.level(check)}
    out |= {k: v for k, v in where.items() if v is not None}
    out["detail"] = detail
    return out


def _term_hits(patterns: list[str], text: str, title: str) -> list[str]:
    hits = []
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m and not re.search(p, title, flags=re.IGNORECASE):
            hits.append(m.group(0))
    return hits


def _whole_words(text: str, start: int, end: int) -> str:
    """Der Treffer start:end, an beiden Enden bis zum ganzen Wort erweitert."""
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    while end < len(text) and (text[end].isalnum() or text[end] == "_"):
        end += 1
    return text[start:end]


def _in_quotes(word: str, quotes: list[str]) -> bool:
    """Steht das Wort (oder die Wortfolge) als ganze Wörter in einem der Zitate? Nach der
    Vereinheitlichung (source.normalize), ohne Gross-/Kleinschreibung (str.lower)."""
    w = normalize(word).lower()
    if not w:
        return False
    rx = re.compile(rf"(?<!\w){re.escape(w)}(?!\w)")
    return any(rx.search(normalize(q).lower()) for q in quotes)


def _banned_hits(
    terms: list[dict], text: str, title: str, quotes: list[str], attributed: bool
) -> list[str]:
    """banned_term (seit 0.20.3, Entscheid der Redaktion vom 17.12.2026, K42): wie
    _term_hits, aber ein Treffer ist erlaubt, wenn der Satz zuschreibt (attributed,
    saying_pattern) und das ganze Wort des Treffers wörtlich in einem Zitat eines Belegs des
    Satzes steht (quotes). Nie bei einem Muster mit from_quote false (Rechtschreibung, «ß»).
    Gemeldet wird pro Muster der erste Treffer, der nicht erlaubt ist."""
    hits = []
    for t in terms:
        p = t["term"]
        if re.search(p, title, flags=re.IGNORECASE):
            continue
        exempt = attributed and t.get("from_quote", True) is not False
        for m in re.finditer(p, text, flags=re.IGNORECASE):
            if exempt and _in_quotes(_whole_words(text, m.start(), m.end()), quotes):
                continue
            hits.append(m.group(0))
            break
    return hits


def saying_pattern(words_: Iterable[str]) -> re.Pattern | None:
    """Wörter des Sagens und Forderns (attribution.saying_words, seit 0.20.3, K42) als ganze
    Wörter: ohne Buchstabe, Ziffer oder _ davor und danach, ohne Gross-/Kleinschreibung, für
    den Satz nach der Vereinheitlichung der Zitate (source.normalize). «laut» trifft «lautet»
    nicht. None ohne Wörter."""
    forms = sorted({normalize(str(w)) for w in words_ if str(w).strip()}, key=len, reverse=True)
    if not forms:
        return None
    alternatives = "|".join(re.escape(w) for w in forms)
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.IGNORECASE)


def _without(text: str, phrases: list[str]) -> str:
    """Amtliche Wendungen (z. B. «loi fédérale déclarée urgente») vor der Begriffsprüfung
    entfernen.

    Hat ein Muster eine Gruppe «allowed», fällt nur diese weg, der Kontext davor bleibt in
    der Prüfung (Supervision T9). Wiederholt, bis nichts mehr passt, damit auch ein zweites
    Vorkommen im selben Satz erfasst wird."""

    def blank(m: re.Match) -> str:
        if "allowed" not in m.re.groupindex or m.group("allowed") is None:
            return " "
        start, end = m.span("allowed")
        return m.string[m.start() : start] + " " + m.string[end : m.end()]

    for p in phrases:
        rx = re.compile(p, flags=re.IGNORECASE)
        for _ in range(len(text) + 1):
            new = rx.sub(blank, text)
            if new == text:
                break
            text = new
    return text


def unit_pairs(text: str, units: dict[str, str]) -> set[str]:
    """Zahlen mit Einheit in Vergleichsform, z. B. «2,5 Mrd.» und «2,5 milliards» -> 2.5 billion."""
    out = set()
    for name, pattern in units.items():
        rx = re.compile(rf"({_NUMBER.pattern})\s?(?:{pattern})(?![^\W\d_])", flags=re.IGNORECASE)
        for m in rx.finditer(text):
            out |= {f"{n} {name}" for n in number_set(m.group(1))}
    return out


def name_pattern(names: set[str], ignore: list[str] | None = None) -> re.Pattern | None:
    names = {n for n in names if n not in set(ignore or [])}
    if not names:
        return None
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    # Auch mit Genitiv-s («des …s»). Volle Namen sucht MemberNames, wie checks/ als Teilstring
    # und ohne person_name_ignore.
    return re.compile(rf"(?<![\w])(?:{alternation})s?(?![\w])")


def _literals(texts: Iterable[str]) -> re.Pattern | None:
    """Muster, das trifft, wenn einer der Texte als Teilstring vorkommt (wie `in`)."""
    items = sorted({t for t in texts if t}, key=lambda t: (-len(t), t))
    return re.compile("|".join(re.escape(t) for t in items)) if items else None


class MemberNames:
    """Namen der Ratsmitglieder für die Regel person_name, nur im Speicher (nie gespeichert).

    search: Nachname (name_pattern: als Wort, auch mit Genitiv-s, ohne person_name_ignore) oder
    voller Name. full_name: nur voller Name, «Vorname Nachname» oder «Nachname Vorname»
    (source.member_name_sets) als Teilstring, Gross/klein zählt, so wie die unabhängige
    Nachrechnung sie im ganzen Export sucht; zusätzlich die Vergleichsform des Namens in der
    Vergleichsform des Texts (normalize, wie bei Zitaten), damit auch ein festes Leerzeichen im
    Namen auffällt. person_name_ignore gilt für volle Namen nicht: Ein Nachname, der auch ein
    gewöhnliches Wort ist, macht den vollen Namen nicht harmlos (docs/texte.md).
    """

    def __init__(self, last: re.Pattern | None, full: Iterable[str]):
        full = list(full)
        self.last = last
        self._full = _literals(full)
        self._plain = _literals(normalize(n) for n in full)

    def full_name(self, text: str | None) -> bool:
        if not text or self._full is None:
            return False
        if self._full.search(text):
            return True
        return self._plain is not None and bool(self._plain.search(normalize(text)))

    def search(self, text: str | None) -> bool:
        if not text:
            return False
        return bool(self.last is not None and self.last.search(text)) or self.full_name(text)


# Zusatz zum Detail eines Befunds person_name bei vollem Namen (ohne den Namen). In einem Fakt
# ist er nur dort nicht übersteuerbar, wo ein Satz den Fakt nennt (full_name_kinds).
# Zusatz eines Treffers banned_term in fr oder it, dessen deutscher Satz keinen hat: dann nur
# Hinweis unter caution_term (seit 0.20.3, K42, Fehleranalyse M3)
BANNED_SOFTENED = "Wertungswort, deutscher Satz ohne Treffer"
FULL_NAME_DETAIL = " mit Vor- und Nachnamen (nicht übersteuerbar)"
FULL_NAME_FACT_DETAIL = " mit Vor- und Nachnamen (nicht übersteuerbar, wo ein Satz ihn nennt)"


def _full_detail(names, text: str | None, suffix: str = FULL_NAME_DETAIL) -> str:
    """suffix bei vollem Namen im Text, sonst leer."""
    check = getattr(names, "full_name", None)
    return suffix if check is not None and check(text) else ""


def member_matcher(
    last: set[str], full: set[str], ignore: list[str] | None = None
) -> MemberNames | None:
    """Namensprüfung aus den Namen der Rohdaten (source.member_name_sets); None ohne Namen."""
    pattern = name_pattern(last, ignore)
    if pattern is None and not full:
        return None
    return MemberNames(pattern, full)


def names_for(snapshots: Iterable, settings: TextSettings) -> MemberNames | None:
    """Namensprüfung aus den Einzelstimmen der Snapshots, mit person_name_ignore."""
    last, full = member_name_sets(snapshots)
    return member_matcher(last, full, settings.raw.get("person_name_ignore") or [])


def full_name_kinds(
    record: dict, settings: TextSettings, names, kinds: Iterable[str] = TEXT_KINDS
) -> set[tuple[str, str]]:
    """(Textart, Sprache), in denen ein voller Name eines Ratsmitglieds steht: in einem Satz der
    Textart in dieser Sprache oder in Zitat oder Aussage eines Fakts der Belegliste (facts), den
    einer dieser Sätze nennt. So zeigt ihn der Export (Satz und Zitat des Belegs). Leer ohne
    names oder mit einem Muster, das nur Nachnamen kennt."""
    if getattr(names, "full_name", None) is None:
        return set()
    facts = {x["id"]: x for x in record.get("facts") or [] if isinstance(x, dict) and "id" in x}
    seen: dict[str, bool] = {}  # Belege kommen in vielen Sätzen vor

    def named(text: str) -> bool:
        if text not in seen:
            seen[text] = names.full_name(text)
        return seen[text]

    out: set[tuple[str, str]] = set()
    for kind in kinds:
        for lang in settings.languages:
            for s in _sentences(record, lang, kind):
                ids = [i for i in s.get("facts") or [] if isinstance(i, str)]
                cited = [facts[i] for i in ids if i in facts]
                texts = [str(s.get("text") or "")]
                texts += [str(x.get(k) or "") for x in cited for k in ("quote", "statement")]
                if any(named(t) for t in texts):
                    out.add((kind, lang))
                    break
    return out


def rule_findings(
    record: dict,
    settings: TextSettings,
    source: BusinessSource | None = None,
    names: re.Pattern | None = None,
) -> list[dict]:
    """Alle regelbasierten Befunde. Ohne source und names fehlen SOURCE_CHECKS."""
    f: list[dict] = []
    facts = {x["id"]: x for x in record.get("facts") or []}
    allowed_numbers = quote_numbers(record, settings)
    units = settings.units
    allowed_units: set[str] = set()
    for text, text_lang in _evidence(record, settings):
        allowed_units |= unit_pairs(number_text(text, text_lang, settings), units)
    months = set().union(*settings.month_numbers.values())
    position_facts = {
        i for i, x in facts.items() if x.get("field") in ("responseProposal", "response")
    }
    needs_position = "responseProposal" in ((record.get("source") or {}).get("fields") or [])
    attribution = settings.raw.get("attribution") or {}
    claim_facts = {
        i for i, x in facts.items() if x.get("field") in (attribution.get("fields") or [])
    }
    markers = {
        lang: re.compile(r"(?<!\w)(" + "|".join(re.escape(m) for m in words_) + r")", re.IGNORECASE)
        for lang, words_ in (attribution.get("markers") or {}).items()
        if words_
    }
    # Zuschreibung für die Ausnahme bei banned_term: nur Wörter des Sagens und Forderns, als
    # ganze Wörter (seit 0.20.3, K42); missing_attribution nutzt weiter markers
    saying = {
        lang: saying_pattern(words_)
        for lang, words_ in (attribution.get("saying_words") or {}).items()
    }

    # Belegmarken, die nach dem Schreiben im Text blieben (markers.py): eigener Befund,
    # ohne Folgebefunde aus den Ziffern («f1») oder Wörtern der Marke.
    marker_rx = marker_pattern(["title", *settings.source_fields])

    def unmarked(text: str) -> str:
        return marker_rx.sub(" ", text)

    # Sätze der Ausgangssprache mit Befund banned_term (Textart, Nummer): In fr und it sperrt
    # banned_term nur, wenn auch der deutsche Satz derselben Nummer einen hat (seit 0.20.3, K42)
    banned_base: set[tuple[str, int]] = set()
    numbers_by_kind: dict[str, dict[str, set[str]]] = {k: {} for k in TEXT_KINDS}
    words_by_kind: dict[str, dict[str, set[str]]] = {k: {} for k in TEXT_KINDS}
    facts_by_kind: dict[str, dict[str, set[str]]] = {k: {} for k in TEXT_KINDS}
    for lang in settings.languages:
        title = (record.get("title") or {}).get(lang, "")
        for kind in TEXT_KINDS:
            sentences = _sentences(record, lang, kind)
            if not sentences:
                f.append(_finding(settings, "missing_text", "Text fehlt", lang=lang, text=kind))
                continue
            joined = " ".join(s.get("text", "") for s in sentences)
            detected = language_of(joined, settings)
            if detected and detected != lang:
                f.append(
                    _finding(
                        settings, "wrong_language", f"Text ist {detected}", lang=lang, text=kind
                    )
                )
            plain_joined = unmarked(joined)
            numbers_by_kind[kind][lang] = numbers_for_comparison(
                number_text(plain_joined, lang, settings), units
            )
            words_by_kind[kind][lang] = word_numbers(plain_joined, lang, settings)
            facts_by_kind[kind][lang] = {i for s in sentences for i in s.get("facts") or []}
            max_chars = settings.limit(kind, "max_chars")
            limit_chars = settings.limit(kind, "limit_chars", max_chars)
            if limit_chars and len(joined) > limit_chars:
                f.append(
                    _finding(
                        settings,
                        "too_long",
                        f"{len(joined)} Zeichen, höchstens {limit_chars} (Ziel {max_chars})",
                        lang=lang,
                        text=kind,
                    )
                )
            elif max_chars and len(joined) > max_chars:
                f.append(
                    _finding(
                        settings,
                        "over_target",
                        f"{len(joined)} Zeichen, Ziel {max_chars}",
                        lang=lang,
                        text=kind,
                    )
                )
            lo, hi = settings.limit(kind, "min_sentences"), settings.limit(kind, "max_sentences")
            if (lo and len(sentences) < lo) or (hi and len(sentences) > hi):
                f.append(
                    _finding(
                        settings,
                        "sentence_count",
                        f"{len(sentences)} Sätze, erlaubt {lo} bis {hi}",
                        lang=lang,
                        text=kind,
                    )
                )
            max_words = settings.limit(kind, "max_words_per_sentence")
            limit_words = settings.limit(kind, "limit_words_per_sentence", max_words)
            for n, s in enumerate(sentences, start=1):
                raw = s.get("text", "")
                text = unmarked(raw)
                where = {"lang": lang, "text": kind, "sentence": n}
                if found_markers := marker_rx.findall(raw):
                    f.append(
                        _finding(
                            settings,
                            "fact_marker",
                            f"Belegmarke im Text: {', '.join(found_markers)}",
                            **where,
                        )
                    )
                ids = s.get("facts") or []
                if not ids:
                    f.append(_finding(settings, "sentence_without_fact", "kein Beleg", **where))
                unknown = [i for i in ids if i not in facts]
                if unknown:
                    f.append(
                        _finding(
                            settings,
                            "unknown_fact",
                            f"unbekannte Fakten {', '.join(unknown)}",
                            **where,
                        )
                    )
                missing = sorted(sentence_numbers(text, lang, settings) - allowed_numbers)
                if missing:
                    f.append(
                        _finding(
                            settings,
                            "number_not_in_quotes",
                            f"Zahl ohne Beleg: {', '.join(missing)}",
                            **where,
                        )
                    )
                wrong_units = sorted(
                    unit_pairs(number_text(text, lang, settings), units) - allowed_units
                )
                if wrong_units:
                    f.append(
                        _finding(
                            settings,
                            "unit_not_in_quotes",
                            f"Zahl mit Einheit ohne Beleg: {', '.join(wrong_units)}",
                            **where,
                        )
                    )
                n_words = len(words(text))
                if limit_words and n_words > limit_words:
                    f.append(
                        _finding(
                            settings,
                            "sentence_too_long",
                            f"{n_words} Wörter, höchstens {limit_words} (Ziel {max_words})",
                            **where,
                        )
                    )
                elif max_words and n_words > max_words:
                    f.append(
                        _finding(
                            settings,
                            "sentence_over_target",
                            f"{n_words} Wörter, Ziel {max_words}",
                            **where,
                        )
                    )
                marker = markers.get(lang)
                if marker and claim_facts & set(ids) and not marker.search(text):
                    f.append(
                        _finding(
                            settings,
                            "missing_attribution",
                            "stützt sich auf die Begründung, nennt aber nicht, wer das sagt",
                            **where,
                        )
                    )
                if several_sentences(text, months):
                    f.append(
                        _finding(settings, "several_sentences", "vermutlich mehrere Sätze", **where)
                    )
                allowed = settings.allowed_phrases(lang)
                plain, plain_title = _without(text, allowed), _without(title, allowed)
                banned = settings.banned_terms(lang)
                quotes = [facts[i].get("quote") or "" for i in ids if i in facts]
                says = saying.get(lang)
                attributed = bool(says and says.search(normalize(text)))
                softened: list[str] = []
                if hits := _banned_hits(banned, plain, plain_title, quotes, attributed):
                    if lang == settings.languages[0] or (kind, n) in banned_base:
                        f.append(_finding(settings, "banned_term", ", ".join(hits), **where))
                        banned_base.add((kind, n))
                    else:
                        softened = [f"{h} ({BANNED_SOFTENED})" for h in hits]
                loaded = [t["term"] for t in settings.loaded_terms(lang)]
                if hits := _term_hits(loaded, plain, plain_title):
                    f.append(_finding(settings, "loaded_term", ", ".join(hits), **where))
                hits = _term_hits(settings.caution_terms(lang), plain, plain_title) + softened
                if hits:
                    f.append(_finding(settings, "caution_term", ", ".join(hits), **where))
                if names is not None and names.search(text):
                    # Ohne den Namen im Detail: Die Datei ist öffentlich. Ein voller Name lässt
                    # sich nie übersteuern (full_name_kinds), das Detail sagt es.
                    detail = "Satz nennt ein Ratsmitglied" + _full_detail(names, text)
                    f.append(_finding(settings, "person_name", detail, **where))
            if kind == "summary" and needs_position:
                cited = {i for s in sentences for i in s.get("facts") or []}
                if not cited & position_facts:
                    f.append(
                        _finding(
                            settings,
                            "federal_council_position_missing",
                            "Antrag des Bundesrats fehlt (Fakt aus responseProposal oder response)",
                            lang=lang,
                            text=kind,
                        )
                    )
            if kind == "summaryEasy":
                minimum = (settings.raw.get("readability") or {}).get("summaryEasy_min", {})
                score = readability(plain_joined, lang, len(sentences))
                if score is not None and lang in minimum and score < minimum[lang]:
                    f.append(
                        _finding(
                            settings,
                            "readability",
                            f"Lesbarkeit {score}, Richtwert {minimum[lang]}",
                            lang=lang,
                            text=kind,
                        )
                    )

    base = settings.languages[0]
    for kind in TEXT_KINDS:
        for lang in settings.languages[1:]:
            # Eine Zahl der einen Sprache fehlt in der anderen, wenn sie dort weder als Ziffer
            # noch als Zahlwort steht (seit 0.19.1)
            a, b = numbers_by_kind[kind].get(base), numbers_by_kind[kind].get(lang)
            if a is not None and b is not None:
                only_a = a - b - words_by_kind[kind][lang]
                only_b = b - a - words_by_kind[kind][base]
                if only_a or only_b:
                    f.append(
                        _finding(
                            settings,
                            "numbers_differ_between_languages",
                            f"nur {base}: {sorted(only_a)}, nur {lang}: {sorted(only_b)}",
                            lang=lang,
                            text=kind,
                        )
                    )
            a, b = facts_by_kind[kind].get(base), facts_by_kind[kind].get(lang)
            if a is not None and b is not None and a != b:
                f.append(
                    _finding(
                        settings,
                        "facts_differ_between_languages",
                        f"{base}: {sorted(a)}, {lang}: {sorted(b)}",
                        lang=lang,
                        text=kind,
                    )
                )

    f += glossary_findings(record, settings)

    if names is not None:
        # Auch in Zitat und Aussage eines Fakts (die Website zeigt das Zitat beim Satz) und
        # eines verworfenen Fakts (rejectedFacts, in der öffentlichen Datei)
        for x in [*facts.values(), *(record.get("rejectedFacts") or [])]:
            quote, statement = x.get("quote", ""), x.get("statement", "")
            if names.search(quote) or names.search(statement):
                full = _full_detail(names, quote, FULL_NAME_FACT_DETAIL) or _full_detail(
                    names, statement, FULL_NAME_FACT_DETAIL
                )
                f.append(
                    _finding(
                        settings,
                        "person_name",
                        f"Fakt {x['id']} nennt ein Ratsmitglied{full}",
                        lang=x.get("lang"),
                    )
                )

    if source is not None:
        for x in facts.values():
            field_text = (source.fields.get(x.get("lang", "de")) or {}).get(x.get("field"), "")
            if normalize(x.get("quote", "")) not in normalize(field_text) or not x.get("quote"):
                f.append(
                    _finding(
                        settings,
                        "quote_not_found",
                        f"Zitat von {x['id']} steht nicht in {x.get('field')}",
                        lang=x.get("lang"),
                    )
                )
        f += german_word_findings(record, settings, source)
        f += glossary_form_findings(record, settings, source)
        f += office_form_findings(record, settings, source)

    ai = (record.get("checks") or {}).get("ai")
    if ai and ai.get("kindHashes"):
        # Seit 0.17.0 pro Textart: Eine Bearbeitung sperrt nur die bearbeitete Textart
        for kind in TEXT_KINDS:
            if not ai_current(record, kind, settings):
                f.append(
                    _finding(
                        settings,
                        "ai_check_outdated",
                        "Textart nach der KI-Prüfung geändert",
                        text=kind,
                    )
                )
    elif ai and ai.get("textsHash") != texts_hash(record):
        f.append(_finding(settings, "ai_check_outdated", "Texte nach der KI-Prüfung geändert"))
    elif not ai and record.get("texts"):
        f.append(_finding(settings, "ai_check_missing", "KI-Prüfung fehlt: monitor texts check-ai"))
    return f


def rule_glossary(record: dict) -> list[dict]:
    """Begriffsliste der Regeln, die fr und it mit dem deutschen Satz vergleichen
    (glossary_term, glossary_form, german_word): die Liste, mit der übersetzt wurde. Nach einer
    nachgeholten Übersetzung (seit 0.20.3, K43) generated.translation.resumed.glossary, sonst
    generated.glossary (die Liste beim Schreiben)."""
    gen = record.get("generated") or {}
    resumed = (gen.get("translation") or {}).get("resumed") or {}
    if "glossary" in resumed:
        return list(resumed.get("glossary") or [])
    return list(gen.get("glossary") or [])


def german_word_findings(
    record: dict, settings: TextSettings, source: BusinessSource
) -> list[dict]:
    """german_word: Ein Wort aus dem deutschen Satz steht unübersetzt in der fr- oder
    it-Fassung desselben Satzes (Messlauf 3 vom 12.12.2026: «prüfen», «il Bund»). Gezählt
    wird ein Wort mit mindestens german_word.min_chars Buchstaben, das in beiden Sätzen
    steht (ohne Gross-/Kleinschreibung), nicht in den Rohdaten dieser Sprache (Titel und
    Felder), nicht in der Begriffsliste des Geschäfts in dieser Sprache und nicht unter
    german_word.ignore, und das deutsch aussieht: mit ä, ö, ü oder ß, oder in beiden Sätzen
    gross geschrieben, nicht am Satzanfang, und ohne eine Endung aus german_word.endings (ein
    gross geschriebenes Nomen mitten im Satz ist in fr und it ein Name, und Namen stehen in
    den Rohdaten). Nur bei gleich vielen Sätzen."""
    cfg = settings.raw.get("german_word") or {}
    min_chars = int(cfg.get("min_chars", 3))
    endings = tuple(str(x).casefold() for x in cfg.get("endings") or [])
    ignore = cfg.get("ignore") or {}
    entries = rule_glossary(record)
    base = settings.languages[0]
    out = []
    for lang in settings.languages[1:]:
        official = [source.title, source.type_name, source.author, source.authority]
        known = " ".join(
            [x.get(lang, "") for x in official]
            + list((source.fields.get(lang) or {}).values())
            + [gloss.show(e[lang]) for e in entries if e.get(lang)]
        )
        # Auch die Teile von «l'Ukraine» oder «COVID-19» gelten als bekannt
        known_words = {
            part.casefold()
            for w in _WORD.findall(normalize(known))
            for part in [w, *re.split(r"['’-]", w)]
            if part
        }
        known_words |= {str(w).casefold() for w in ignore.get(lang) or []}
        for kind in TEXT_KINDS:
            german, other = _sentences(record, base, kind), _sentences(record, lang, kind)
            if not german or len(german) != len(other):
                continue
            for n, (a, b) in enumerate(zip(german, other, strict=True), start=1):
                de_words = _WORD.findall(normalize(a.get("text", "")))
                umlaut, nouns = set(), set()
                for i, w in enumerate(de_words):
                    c = w.casefold()
                    if len(c) < min_chars or not c.isalpha() or c in known_words:
                        continue
                    if any(ch in c for ch in "äöüß"):
                        umlaut.add(c)
                    elif i and w[0].isupper() and not c.endswith(endings):
                        nouns.add(c)
                found = sorted(
                    {
                        w
                        for i, w in enumerate(_WORD.findall(normalize(b.get("text", ""))))
                        if w.casefold() in umlaut
                        or (i and w[0].isupper() and w.casefold() in nouns)
                    }
                )
                if found:
                    out.append(
                        _finding(
                            settings,
                            "german_word",
                            f"Deutsches Wort in der Übersetzung: {', '.join(found)}",
                            lang=lang,
                            text=kind,
                            sentence=n,
                        )
                    )
    return out


# Satzanfang für glossary_form: Textanfang oder direkt nach diesen Zeichen (ohne Leerraum)
_OPENING = '.!?«‹"“„(['


def _inner(text: str, start: int) -> bool:
    """Steht die Stelle mitten im Satz (nicht am Anfang, nicht nach «, ( oder Satzende)?"""
    before = text[:start].rstrip()
    return bool(before) and before[-1] not in _OPENING


def _next_word(text: str, end: int) -> str:
    m = re.match(r"\s+([^\W_]+)", text[end:])
    return m.group(1) if m else ""


def _exact(text: str, word: str) -> list[re.Match]:
    """Vorkommen als ganzes Wort, genau so geschrieben (mit Gross-/Kleinschreibung)."""
    return list(re.finditer(rf"(?<!\w){re.escape(word)}(?!\w)", text))


def glossary_form_findings(
    record: dict, settings: TextSettings, source: BusinessSource
) -> list[dict]:
    """glossary_form (0.18.0): Bezeichnung der Begriffsliste in fr oder it abgekürzt oder ein
    Gattungswort gross geschrieben (Audit vom 16.12.2026: «Une Mo. demande», «au Parl», «le
    Rejet de la Motion»). Für jede Zielsprache und jeden Text mit gleich vielen Sätzen in de
    und der Zielsprache, Satz Nummer n, Einträge aus rule_glossary:
    - Abkürzung: Die Abkürzung eines Eintrags in der Zielsprache steht im Satz (ganzes Wort,
      genau so geschrieben, nicht direkt in Klammern wie «Berne (BE)»), und der deutsche Satz
      Nummer n enthält die deutsche Abkürzung desselben Eintrags nicht (hat der Eintrag keine
      deutsche Abkürzung, zählt jedes Vorkommen).
    - Gross geschrieben: Das erste Wort des Namens in der Zielsprache eines Eintrags aus den
      Feldern glossary_form.generic_fields (Gattungswörter: Geschäftstyp, Antrag), sofern es
      dort gross beginnt, steht genau so mitten im Satz: nicht am Textanfang und nicht direkt
      nach einem Zeichen aus _OPENING. Ausnahme als Teil eines Namens: Dasselbe Wort mit
      demselben nächsten Wort steht so mitten in einem Satz der Rohdaten der Zielsprache
      (amtlicher Titel, Geschäftstyp, Urheberschaft, Behörde, Quellfelder).
    Ein Befund pro Satz, Abkürzungen und Wörter in der Reihenfolge der Begriffsliste."""
    entries = rule_glossary(record)
    if not entries:
        return []
    generic = set((settings.raw.get("glossary_form") or {}).get("generic_fields") or [])
    base = settings.languages[0]
    out = []
    for lang in settings.languages[1:]:
        words = []
        for e in entries:
            name = (e.get(lang) or {}).get("name") or ""
            parts = normalize(name).split()
            first = parts[0] if parts else ""
            if e.get("field") in generic and first[:1].isupper() and first not in words:
                words.append(first)
        official = [source.title, source.type_name, source.author, source.authority]
        known = [normalize(x.get(lang) or "") for x in official]
        known += [normalize(v) for v in (source.fields.get(lang) or {}).values() if v]
        names = {
            (w, _next_word(t, m.end()))
            for w in words
            for t in known
            for m in _exact(t, w)
            if _inner(t, m.start())
        }
        for kind in TEXT_KINDS:
            german, other = _sentences(record, base, kind), _sentences(record, lang, kind)
            if not german or len(german) != len(other):
                continue
            for n, (a, b) in enumerate(zip(german, other, strict=True), start=1):
                de_text, text = normalize(a.get("text", "")), normalize(b.get("text", ""))
                found = []
                for e in entries:
                    abbr = normalize((e.get(lang) or {}).get("abbreviation") or "")
                    de_abbr = normalize((e.get(base) or {}).get("abbreviation") or "")
                    label = f"Abkürzung «{abbr}»"
                    if not abbr or label in found or (de_abbr and _exact(de_text, de_abbr)):
                        continue
                    if any(
                        not (text[: m.start()].endswith("(") and text[m.end() :].startswith(")"))
                        for m in _exact(text, abbr)
                    ):
                        found.append(label)
                for w in words:
                    if any(
                        _inner(text, m.start()) and (w, _next_word(text, m.end())) not in names
                        for m in _exact(text, w)
                    ):
                        found.append(f"gross «{w}»")
                if found:
                    out.append(
                        _finding(
                            settings,
                            "glossary_form",
                            f"Amtliche Bezeichnung abgekürzt oder gross: {', '.join(found)}",
                            lang=lang,
                            text=kind,
                            sentence=n,
                        )
                    )
    return out


# Textarten, in denen eine Bundesstelle nur mit dem Vollnamen steht (K40); in summary zuerst
# «Vollname (Kürzel)», danach das Kürzel
NAME_ONLY_KINDS = ("teaser", "summaryEasy")


def _office_spans(text: str, entries: list[dict], lang: str, base: bool) -> list[tuple]:
    """Stellen der Bundesstellen im vereinheitlichten Satz: (Anfang, Ende, Index, ist Kürzel),
    ohne Stellen, die ganz in einer längeren Stelle eines anderen Eintrags liegen («VBS» in
    «GS-VBS»). Jede Abkürzung zählt, auch eine kurze (min_abbr 0)."""
    spans = [
        (a, b, i, abbr)
        for i, e in enumerate(entries)
        for a, b, abbr in gloss.find(text, e[lang], base, 0)
    ]
    return sorted(
        x
        for x in spans
        if not any(
            y[2] != x[2] and y[0] <= x[0] and x[1] <= y[1] and y[1] - y[0] > x[1] - x[0]
            for y in spans
        )
    )


def _abbreviation_place(text: str, span: tuple, spans: list[tuple]) -> str | None:
    """Wo steht ein Kürzel? «inside»: Teil des Namens desselben Eintrags; «after»: als
    «Vollname (Kürzel» direkt nach dem Namen desselben Eintrags (zwischen Namen und Kürzel nur
    Leerraum und eine öffnende Klammer); sonst None (allein)."""
    a, b, i, _ = span
    place = None
    for c, d, j, abbr in spans:
        if j != i or abbr:
            continue
        if c <= a and b <= d:
            return "inside"
        if d <= a and re.fullmatch(r"\s*\(\s*", text[d:a]):
            place = "after"
    return place


def office_form_findings(
    record: dict, settings: TextSettings, source: BusinessSource
) -> list[dict]:
    """office_form (seit 0.20.3, Entscheide der Redaktion vom 17.12.2026, K40 und K41): Form
    einer Bundesstelle. Nur Hinweis (warn), sperrt nie. Einträge: Bundesstellen (mit kind) der
    Begriffsliste des Geschäfts aus den Rohdaten (source.glossary, die aktuelle Liste), mit
    Namen in der Sprache des Texts. Für jede Sprache und Textart Satz für Satz in der
    Reihenfolge des Texts, Stellen nach _office_spans (de mit gebeugten Namen wie
    glossary.mentions), nach Anfang geordnet. Teile pro Satz:
    - «alter Name «N» ohne heutigen»: Eine Stelle mit Nachfolger (former) in der Liste steht
      zum ersten Mal in der Textart im Satz, der Nachfolger nicht (spätere Vorkommen zählen
      nicht).
    - «mehrdeutiges Kürzel «X»»: Kürzel eines Eintrags, der in dieser Sprache als mehrdeutig
      gilt (ambiguousAbbreviation), wo immer es steht.
    - Sonst gilt ein Kürzel nie bei abbreviationAsName und nie als Teil des Namens desselben
      Eintrags. teaser und summaryEasy: «Kürzel «X» statt Vollname». summary: erlaubt als
      «Vollname (Kürzel» (_abbreviation_place «after»), danach im ganzen Text; erlaubt auch das
      Kürzel eines Nachfolgers in einem Satz, der eine seiner alten Stellen nennt («die
      Eidgenössische Zollverwaltung (EZV, heute BAZG)»); sonst «Kürzel «X» ohne Vollname davor».
    - Danach, pro Eintrag in der Reihenfolge der Liste: «Kürzel einer anderen Sprache «X»»,
      wenn das Kürzel des Eintrags in einer anderen Sprache als ganzes Wort genau so im Satz
      steht, nicht innerhalb einer Stelle, und weder in dieser Sprache das Kürzel eines
      Eintrags der Begriffsliste des Geschäfts ist (auch «SECO» in allen Sprachen).
    Ein Befund pro Satz, gleiche Teile nur einmal."""
    entries = [e for e in source.glossary if e.get("kind")]
    if not entries:
        return []
    langs = settings.languages
    # Belegmarken weg wie bei den übrigen Satzregeln (seit 0.20.3): «Bundesamt für Gesundheit
    # [f1] (BAG)» ist «Vollname (Kürzel)»
    marker_rx = marker_pattern(["title", *settings.source_fields])
    out = []
    for lang in langs:
        listed = [e for e in entries if e.get(lang)]
        if not listed:
            continue
        keys = {e["key"]: i for i, e in enumerate(listed)}
        successor = {i: keys.get(e.get("former") or "") for i, e in enumerate(listed)}
        former_of: dict[int, set[int]] = {}
        for i, after in successor.items():
            if after is not None:
                former_of.setdefault(after, set()).add(i)
        own_abbrs = {
            normalize(e[lang]["abbreviation"])
            for e in source.glossary
            if (e.get(lang) or {}).get("abbreviation")
        }
        for kind in TEXT_KINDS:
            introduced: set[int] = set()
            seen_old: set[int] = set()
            for n, s in enumerate(_sentences(record, lang, kind), start=1):
                text = normalize(marker_rx.sub(" ", s.get("text", "")))
                spans = _office_spans(text, listed, lang, lang == langs[0])
                named = {x[2] for x in spans}
                parts: list[str] = []
                for span in spans:
                    a, b, i, abbr = span
                    e = listed[i]
                    if successor[i] is not None and i not in seen_old:
                        # Nur das erste Vorkommen der alten Stelle in der Textart zählt
                        seen_old.add(i)
                        if successor[i] not in named:
                            parts.append(f"alter Name «{e[lang]['name']}» ohne heutigen")
                    if not abbr:
                        continue
                    label = text[a:b]
                    place = _abbreviation_place(text, span, spans)
                    if lang in (e.get("ambiguousAbbreviation") or []):
                        parts.append(f"mehrdeutiges Kürzel «{label}»")
                    elif e.get("abbreviationAsName") or place == "inside":
                        continue
                    elif kind in NAME_ONLY_KINDS:
                        parts.append(f"Kürzel «{label}» statt Vollname")
                    elif place == "after":
                        introduced.add(i)
                    elif i not in introduced and not former_of.get(i, set()) & named:
                        parts.append(f"Kürzel «{label}» ohne Vollname davor")
                for e in listed:
                    for other in langs:
                        foreign = normalize((e.get(other) or {}).get("abbreviation") or "")
                        if other == lang or not foreign or foreign in own_abbrs:
                            continue
                        if any(
                            not any(c <= m.start() and m.end() <= d for c, d, *_ in spans)
                            for m in _exact(text, foreign)
                        ):
                            parts.append(f"Kürzel einer anderen Sprache «{foreign}»")
                parts = list(dict.fromkeys(parts))
                if parts:
                    out.append(
                        _finding(
                            settings,
                            "office_form",
                            f"Form einer Bundesstelle: {', '.join(parts)}",
                            lang=lang,
                            text=kind,
                            sentence=n,
                        )
                    )
    return out


def glossary_findings(record: dict, settings: TextSettings) -> list[dict]:
    """glossary_term: Ein Begriff der Begriffsliste des Geschäfts (rule_glossary) steht
    im deutschen Satz, aber die fr- oder it-Fassung desselben Satzes (gleicher Text, gleiche
    Nummer) nennt weder den amtlichen Namen noch die amtliche Abkürzung. Nur wenn beide
    Fassungen gleich viele Sätze haben. Ein Befund pro Satz und Eintrag."""
    entries = rule_glossary(record)
    if not entries:
        return []
    base = settings.languages[0]
    limit = gloss.min_abbreviation_chars()
    out = []
    for lang in settings.languages[1:]:
        for kind in TEXT_KINDS:
            german, other = _sentences(record, base, kind), _sentences(record, lang, kind)
            if not german or len(german) != len(other):
                continue
            for n, (a, b) in enumerate(zip(german, other, strict=True), start=1):
                for e in entries:
                    if not e.get(base) or not e.get(lang):
                        continue
                    if not gloss.mentions(a.get("text", ""), e[base], True, limit):
                        continue
                    if gloss.mentions(b.get("text", ""), e[lang], False, limit):
                        continue
                    out.append(
                        _finding(
                            settings,
                            "glossary_term",
                            f"«{gloss.show(e[base])}»: amtlich «{gloss.show(e[lang])}»",
                            lang=lang,
                            text=kind,
                            sentence=n,
                        )
                    )
    return out


def ai_findings_as_rules(record: dict, settings: TextSettings) -> list[dict]:
    """Befunde der KI-Prüfung (ai_finding) und Hinweise (ai_note: Sprache ohne Sperre,
    ai_check.blocking_languages, oder Art ohne Sperre, ai_check.blocking_kinds) mit ihrer
    Stufe."""
    ai = (record.get("checks") or {}).get("ai") or {}
    out = [{**x, "level": settings.level("ai_finding")} for x in ai.get("findings") or []]
    return out + [{**x, "level": settings.level("ai_note")} for x in ai.get("notes") or []]


def status(record: dict, settings: TextSettings) -> str:
    """fail, warn oder ok aus regelbasierten Befunden und Befunden der KI-Prüfung."""
    levels = {x["level"] for x in (record.get("checks") or {}).get("rules") or []}
    levels |= {x["level"] for x in ai_findings_as_rules(record, settings)}
    if "fail" in levels:
        return "fail"
    return "warn" if "warn" in levels else "ok"


def fail_findings(record: dict, settings: TextSettings) -> list[dict]:
    """Alle Befunde fail: Regeln und KI-Prüfung (mit Stufe), Textart unter «text»."""
    rules = [x for x in (record.get("checks") or {}).get("rules") or [] if x.get("level") == "fail"]
    return rules + [x for x in ai_findings_as_rules(record, settings) if x["level"] == "fail"]


# Freigabe pro Textart und Sprache (docs/texte.md, «Freigabe pro Textart» und «Freigabe von
# Hand»). Ausgang pro Textart und Sprache: released (automatisch), hand (gültig von Hand
# freigegeben, auch mit übersteuerten harten Befunden), blocked (gesperrt), missing (kein Satz),
# rejected (von Hand abgelehnt).
RELEASED, HAND, BLOCKED, MISSING, REJECTED = "released", "hand", "blocked", "missing", "rejected"
# Grund einer Sperre durch die unabhängige Prüfung (release_state mit held, nur Export)
CHECKS_WITHHELD = "checks_withheld"
CHECKS_WITHHELD_REASON = "von checks zurückgehalten"
PUBLISHED_REVIEW = ("unreviewed", "reviewed")


@dataclass
class KindRelease:
    """Ausgang einer Textart: state und langs (pro Sprache) wie oben. findings: die Befunde
    fail, die sie sperren (mit «hard»), auch solche ohne Textart. reasons: weitere Gründe
    (Codes aus review.reasons). hand: gültig von Hand freigegebene Sprachen. overrides: gültig
    übersteuerte harte Regeln pro Sprache (hand_overrides). stale: Zielsprachen, die mit dem
    Grund translation_stale gesperrt sind (stale_unapproved, seit 0.19.5)."""

    state: str
    langs: dict[str, str]
    findings: list[dict] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    hand: list[str] = field(default_factory=list)
    overrides: dict[str, list[str]] = field(default_factory=dict)
    stale: list[str] = field(default_factory=list)


@dataclass
class Release:
    kinds: dict[str, KindRelease]
    released: tuple[str, ...]
    reason: str  # leer, wenn etwas erscheint


def _ai_problem(record: dict, kind: str, settings: TextSettings) -> str | None:
    """Warum die KI-Prüfung für die Textart nicht genügt (wie K18), None = genügt. Ob die
    Textart sie überhaupt braucht, entscheidet release_state (ai_check_needed)."""
    ai = (record.get("checks") or {}).get("ai") or {}
    if not ai:
        return "ai_check_missing"
    if not ai_current(record, kind, settings):
        return "ai_check_outdated"
    writer = ((record.get("generated") or {}).get("writer") or {}).get("family")
    checker = (ai.get("model") or {}).get("family")
    if not writer or not checker or checker == writer:
        return "ai_check_same_family"
    return None


_AI_REASONS = {
    "ai_check_missing": "Prüfung fail, KI-Prüfung fehlt oder ist veraltet",
    "ai_check_outdated": "Prüfung fail, KI-Prüfung fehlt oder ist veraltet",
    "ai_check_same_family": "Prüfung fail, KI-Prüfung aus derselben oder unbekannter Modellfamilie",
}


def _nothing(
    settings: TextSettings,
    record: dict,
    reason: str,
    code: str | None,
    findings: list[dict] | None = None,
) -> Release:
    kinds = {}
    for kind in TEXT_KINDS:
        langs = {
            lang: BLOCKED if _sentences(record, lang, kind) else MISSING
            for lang in settings.languages
        }
        own = [x for x in findings or [] if x.get("text") == kind]
        kinds[kind] = KindRelease(BLOCKED, langs, own, [code] if code else [])
    return Release(kinds, (), reason)


def _full_name_finding(kind: str, lang: str) -> dict:
    """Sperre wegen eines vollen Namens (release_state mit names): wie ein harter Befund
    person_name an der Textart in dieser Sprache, den nichts aufhebt. Nicht gespeichert."""
    return {
        "check": PERSON_NAME,
        "level": "fail",
        "text": kind,
        "lang": lang,
        "detail": "Satz oder Beleg nennt ein Ratsmitglied" + FULL_NAME_DETAIL,
        "hard": True,
    }


def release_state(
    record: dict,
    settings: TextSettings,
    source_hash: str | None = None,
    names=None,
    held: Iterable[str] = (),
) -> Release:
    """Was von einem Text erscheinen darf, pro Textart und Sprache, mit den Gründen. Grundlage
    für Export, Lauf (Neuschreiben) und Dashboard (docs/texte.md, «Freigabe pro Textart» und
    «Freigabe von Hand»).

    Ganzes Geschäft: review.status muss unreviewed oder reviewed sein, mit source_hash muss die
    Quelle gleich sein. checks.status ok oder warn: alle Textarten ausser den abgelehnten.
    Ohne release.per_kind sonst nichts (Freigabe von Hand gilt dann nicht).

    Mit release.per_kind gilt für jede Textart K und Sprache L: K ist nicht abgelehnt
    (review.kinds), L hat Sätze, kein harter Befund fail (review.hard_checks) an K in L oder
    ohne Sprache, ausser K ist in L gültig von Hand freigegeben und übersteuert seinen check
    (hand_overrides, seit 0.19.0), kein weicher Befund fail an K in L oder ohne Sprache, ausser
    K ist in L gültig von Hand freigegeben (hand_languages). Ein Befund fail ohne Textart sperrt
    jede Textart, die nicht in allen Sprachen gültig von Hand freigegeben ist; ist er hart,
    auch eine voll freigegebene, ausser sie übersteuert seinen check in jeder Sprache. Ohne
    Satz in L hilft keine Freigabe (missing_text), und die Regeln unter review.not_overridable
    hebt nichts auf (hand_overrides). Bei checks.status fail muss die KI-Prüfung für K aktuell
    sein (ai_current) und aus einer anderen, bekannten Modellfamilie stammen, ausser K ist in
    allen Sprachen gültig von Hand freigegeben. Seit 0.19.5 (Entscheid der Redaktion vom
    17.12.2026, K37) entfällt das auch, wenn K keine KI-Prüfung braucht (ai_check_needed: jede
    Sprache aus ai_check.blocking_languages gültig von Hand freigegeben); dann sperrt auch ein
    Befund ai_check_outdated (an K oder ohne Textart) K nicht, und an Stelle der Prüfung ist K
    nur in jeder fälligen Zielsprache ohne Freigabe von Hand gesperrt (stale_unapproved, Grund
    translation_stale). K erscheint, wenn das für alle Sprachen gilt.
    Danach: Ist der Teaser nicht frei, erscheint nichts; ist die Zusammenfassung nicht frei,
    erscheint die einfache Sprache nur, wenn sie den Antrag des Bundesrats in jeder Sprache
    nennt.

    names (Namen der Ratsmitglieder aus den Rohdaten, MemberNames; Export und Dashboard mit
    Rohdaten): Steht in einem Satz von K in L oder in einem Beleg dieser Sätze ein voller Name
    (full_name_kinds), ist K in L gesperrt wie mit einem harten Befund person_name, den weder
    Freigabe noch Übersteuern aufheben, auch wenn die gespeicherten Befunde ihn nicht kennen
    (ältere Rohdaten). Ohne release.per_kind erscheint dann nichts. So trägt der Export nie
    einen vollen Namen, den die Nachrechnung als Fehler meldet. Ohne names wie bisher nur
    nach den gespeicherten Befunden.

    held (nur Export, --withhold-texts): Textarten, die die unabhängige Prüfung (checks/)
    beanstandet hat. Eine sonst freie Textart daraus ist in jeder Sprache gesperrt (Grund
    checks_withheld), danach gelten Teaser- und Antragsregel wie sonst. Ohne release.per_kind
    erscheint dann nichts (docs/texte.md, «Zurückgehalten von checks»)."""
    langs = settings.languages
    checks = record.get("checks") or {}
    state = checks.get("status")
    review = record.get("review") or {}
    if review.get("status", "unreviewed") not in PUBLISHED_REVIEW:
        code = "review_rejected" if review.get("status") == "rejected" else "source_changed"
        return _nothing(settings, record, f"Review {review.get('status')}", code)
    if source_hash is not None and (record.get("source") or {}).get("hash") != source_hash:
        return _nothing(settings, record, "Quelle geändert", "source_changed")
    if state not in ("ok", "warn", "fail") or (state == "fail" and not settings.release_per_kind):
        return _nothing(settings, record, f"Prüfung {state}", "status_fail")
    per_kind = settings.release_per_kind
    entries = (review.get("kinds") or {}) if per_kind else {}
    failing = [
        {**x, "hard": settings.is_hard(x.get("check", ""))} for x in fail_findings(record, settings)
    ]
    if state == "fail" and not failing:
        return _nothing(settings, record, "Prüfung fail", "status_fail")
    named = full_name_kinds(record, settings, names)
    if named and not per_kind:
        # Ohne Freigabe pro Textart ganz oder gar nicht, wie bei einem Befund fail
        found = [_full_name_finding(k, lang) for k, lang in sorted(named)]
        return _nothing(settings, record, "Prüfung fail", None, found)
    kinds: dict[str, KindRelease] = {}
    for kind in TEXT_KINDS:
        if (entries.get(kind) or {}).get("status") == "rejected":
            kinds[kind] = KindRelease(
                REJECTED, dict.fromkeys(langs, REJECTED), reasons=["rejected"]
            )
            continue
        hand = hand_languages(record, kind, settings) if per_kind else []
        over = hand_overrides(record, kind, settings, hand, names) if per_kind else {}
        full = set(hand) >= set(langs)
        # Seit 0.19.5 (K37): Braucht K keine KI-Prüfung (jede Sprache aus
        # ai_check.blocking_languages von Hand freigegeben), sperrt ai_check_outdated K nicht
        needless = not ai_check_needed(record, kind, settings, hand)
        counted = [x for x in failing if not (needless and x.get("check") == AI_OUTDATED)]
        # Befund ohne Textart: weich sperrt er jede Textart ohne volle Freigabe, hart auch eine
        # voll freigegebene, ausser sie übersteuert ihn in jeder Sprache
        whole_block = [
            x
            for x in counted
            if x.get("text") not in TEXT_KINDS
            and (not full or (x["hard"] and not _lifted(x, list(langs), over)))
        ]
        blocking = list(whole_block)
        reasons = []
        stale: list[str] = []
        ai_blocked: set[str] = set()
        if state == "fail" and not full and (code := _ai_problem(record, kind, settings)):
            if needless:
                # An Stelle der Prüfung: keine Übersetzung der früheren deutschen Fassung
                stale = stale_unapproved(record, kind, settings, hand)
                if stale:
                    reasons.append(TRANSLATION_STALE)
                ai_blocked = set(stale)
            else:
                reasons.append(code)
                ai_blocked = set(langs)
        own = [x for x in counted if x.get("text") == kind]
        lang_state = {}
        for lang in langs:
            # hart: gesperrt, ausser in L übersteuert (dann ist L auch gültig freigegeben);
            # weich: gesperrt, ausser in L gültig von Hand freigegeben
            mine = [
                x
                for x in own
                if x.get("lang") in (lang, None)
                and (
                    (x["hard"] and x.get("check") not in over.get(lang, ()))
                    or (not x["hard"] and lang not in hand)
                )
            ]
            # Voller Name: sperrt immer, auch ohne gespeicherten Befund und mit Freigabe
            if (kind, lang) in named and not any(x.get("check") == PERSON_NAME for x in mine):
                mine.append(_full_name_finding(kind, lang))
            blocking += [x for x in mine if x not in blocking]
            if not _sentences(record, lang, kind):
                lang_state[lang] = MISSING
            elif mine or whole_block or lang in ai_blocked:
                lang_state[lang] = BLOCKED
            else:
                lang_state[lang] = HAND if lang in hand else RELEASED
        if all(v == MISSING for v in lang_state.values()):
            kind_state = MISSING
        elif all(v in (RELEASED, HAND) for v in lang_state.values()):
            kind_state = HAND if full else RELEASED
        else:
            kind_state = BLOCKED
        kinds[kind] = KindRelease(kind_state, lang_state, blocking, reasons, hand, over, stale)

    def free(kind: str) -> bool:
        return kinds[kind].state in (RELEASED, HAND)

    # Zurückgehalten von checks: vor Teaser- und Antragsregel, damit beide wie bei jeder
    # anderen Sperre greifen. Ohne Freigabe pro Textart ganz oder gar nicht.
    held = {k for k in held if k in kinds}
    if any(free(k) for k in held):
        for kind in TEXT_KINDS if not per_kind else sorted(held, key=TEXT_KINDS.index):
            if free(kind):
                kinds[kind].state = BLOCKED
                kinds[kind].langs = {
                    lang: BLOCKED if v in (RELEASED, HAND) else v
                    for lang, v in kinds[kind].langs.items()
                }
                kinds[kind].reasons.append(CHECKS_WITHHELD)
    if not free("teaser"):
        for kind in TEXT_KINDS[1:]:
            if free(kind):
                kinds[kind].state = BLOCKED
                kinds[kind].reasons.append("teaser_blocked")
    # Vorstoss: Den Antrag des Bundesrats verlangt federal_council_position_missing nur in der
    # Zusammenfassung. Ist sie nicht frei, muss die einfache Sprache ihn in jeder Sprache nennen.
    if (
        not free("summary")
        and free("summaryEasy")
        and not _cites_position(record, "summaryEasy", settings)
    ):
        kinds["summaryEasy"].state = BLOCKED
        kinds["summaryEasy"].reasons.append("position_missing")
    released = tuple(k for k in TEXT_KINDS if free(k))
    reason = ""
    if not released:
        teaser = kinds["teaser"]
        if CHECKS_WITHHELD in teaser.reasons:
            reason = CHECKS_WITHHELD_REASON
        elif any(x.get("text") not in TEXT_KINDS for x in teaser.findings):
            reason = "Prüfung fail"
        elif teaser.findings:
            reason = "Prüfung fail im Teaser"
        elif teaser.reasons and teaser.reasons[0] in _AI_REASONS:
            reason = _AI_REASONS[teaser.reasons[0]]
        elif TRANSLATION_STALE in teaser.reasons:
            reason = (
                "Prüfung fail, Übersetzung älter als die Bearbeitung in "
                f"{settings.base_language} ({', '.join(teaser.stale)})"
            )
        elif teaser.state == REJECTED:
            reason = "Teaser abgelehnt"
        else:
            reason = "Sprache oder Textart fehlt"
    return Release(kinds, released, reason)


def released_kinds(record: dict, settings: TextSettings) -> tuple[tuple[str, ...], str]:
    """Textarten, die erscheinen dürfen, sonst leer mit dem Grund (release_state)."""
    state = release_state(record, settings)
    return state.released, state.reason


def _cites_position(record: dict, kind: str, settings: TextSettings) -> bool:
    """Nennt die Textart in jeder Sprache einen Fakt aus dem Antrag oder der Antwort des
    Bundesrats? Immer wahr, wenn das Geschäft keinen Antrag hat (wie
    federal_council_position_missing)."""
    if "responseProposal" not in ((record.get("source") or {}).get("fields") or []):
        return True
    position = {
        x["id"]
        for x in record.get("facts") or []
        if x.get("field") in ("responseProposal", "response")
    }
    return all(
        any(set(s.get("facts") or []) & position for s in _sentences(record, lang, kind))
        for lang in settings.languages
    )


def apply_rule_checks(
    record: dict,
    settings: TextSettings,
    source: BusinessSource | None = None,
    names: re.Pattern | None = None,
) -> dict:
    """Schreibt die Befunde in record["checks"]. Ohne Rohdaten bleiben die Befunde der
    SOURCE_CHECKS aus dem letzten Lauf stehen."""
    checks = record.setdefault("checks", {})
    previous = checks.get("rules") or []
    found = rule_findings(record, settings, source, names)
    kept = []
    if source is None:
        kept += [x for x in previous if x["check"] in SOURCE_CHECKS - {"person_name"}]
    if names is None:
        kept += [x for x in previous if x["check"] == "person_name"]
    checks["rules"] = kept + found
    checks.setdefault("ai", None)
    # Befunde früherer Läufe in Sprachen ohne Sperre (ai_check.blocking_languages, seit 0.14.0
    # fr und it) werden Hinweise, wie im Lauf (generate.ai_check). Nur, wenn das heutige
    # Prüfmodell (defaults.checker) geprüft hat: Die deutsche Prüfung eines früheren Modells
    # war schwächer (Messung vom 12.12.2026), solche Texte bleiben gesperrt bis zur neuen
    # Prüfung (P8).
    ai = checks.get("ai") or {}
    langs = settings.check_blocking_languages
    current = (ai.get("model") or {}).get("key") == settings.default("checker")
    moved = [
        x for x in ai.get("findings") or [] if current and x.get("lang") and x["lang"] not in langs
    ]
    if moved:
        ai["findings"] = [x for x in ai["findings"] if x not in moved]
        ai["notes"] = (ai.get("notes") or []) + moved
    checks["status"] = status(record, settings)
    return record
