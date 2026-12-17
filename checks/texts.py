"""KI-Texte im Export prüfen (P4 ohne, P1 mit Rohdaten).

Die Texte zu den Geschäften (Zusammenfassung, Teaser, einfache Sprache) ändern keine Kennzahl,
stehen aber auf der Seite. Im MVP prüft kein zweites Modell (Entscheide E-K10, E-K11):
umso wichtiger, dass die Kennzeichnung stimmt und jedes Zitat, auf das sich ein Satz stützt,
wörtlich im amtlichen Text steht.

Freigabe pro Textart und Freigabe von Hand (config/texts.yaml ab 0.17.0, übersteuerte harte
Regeln review.kinds[K].overrides ab 0.19.0): Grundlage ist allein docs/texte.md («Für den
Export», «Freigabe pro Textart» mit «Nachrechnung», «Freigabe von Hand», «KI-Prüfung pro
Textart»). Die Hashes der Sätze und der Datei (texts.fileHash) rechnet diese Datei selbst nach
der Doku.

Voller Name (seit 0.19.0, nur mit Rohdaten): V(K) nach «Freigabe pro Textart», die Namen in
der Form von raw.full_names aus denselben Einzelstimmen wie die Namensprüfung in invariants.py,
nur im Speicher. Eine Textart aus V(K) ist gesperrt wie mit einem harten Befund person_name,
den nichts aufhebt; ihre Sperre braucht dann keine KI-Prüfung.

KI-Prüfung nur, wo sie sperren kann (seit 0.19.5, Entscheid K37): A(K) und S(K) nach «Freigabe
pro Textart». Ist jede Sprache aus ai_check.blocking_languages in K gültig von Hand freigegeben,
braucht K bei Datei fail keine aktuelle KI-Prüfung, und ai_check_outdated (an K oder ohne
Textart) sperrt K nicht; dafür sperrt jede fällige Zielsprache ohne Freigabe von Hand, die
S(K) aus review.history der Datei nachrechnet.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import unicodedata
from collections.abc import Iterable
from functools import cache, lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

import yaml

from .config import CONFIG
from .findings import Findings, TextTarget

LANGS = ("de", "fr", "it")
KINDS = ("teaser", "summary", "summaryEasy")
# Was die Seite zeigen darf: fail wird nie exportiert (docs/texte.md)
EXPORTABLE_STATUS = {"ok", "warn"}
REVIEW_STATUS = {"unreviewed", "reviewed"}
# Code eines Befunds in withheldByChecks und in der Liste für --withhold-texts (docs/texte.md,
# Zurückgehalten von checks): a-z, 0-9 und _, beginnend mit einem Buchstaben, höchstens 64
FINDING_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}")
BUSINESS_KEY = re.compile(r"[1-9][0-9]*")
# Pfad eines Satzes in einem Bericht (invariants._walk): businesses.<id>.texts.<Textart>.<L>[i]
TEXT_PATH = re.compile(
    r"businesses\.([^.\[]+)\.texts\.(" + "|".join(KINDS) + r")\.(" + "|".join(LANGS) + r")\["
)


def business_id(key: object, b: object) -> int | None:
    """ID eines Geschäfts, wie --withhold-texts sie verlangt: der Schlüssel unter businesses als
    ganze Zahl > 0 (docs/texte.md, Zurückgehalten von checks; nicht die Geschäftsnummer). Führt
    der Eintrag eine id, muss sie dieselbe sein. None: nicht eindeutig zuzuordnen."""
    if not BUSINESS_KEY.fullmatch(str(key)):
        return None
    bid = int(str(key))
    own = b.get("id") if isinstance(b, dict) else None
    if own is not None and (isinstance(own, bool) or own != bid):
        return None
    return bid


def text_target(key: object, b: object, kind: object, lang: object = None) -> TextTarget | None:
    """Ziel eines Befunds an einem KI-Text (Geschäft, Textart, Sprache), None ohne eindeutiges
    Geschäft oder ohne bekannte Textart: Ein solcher Befund ist nie ein Textbefund."""
    bid = business_id(key, b)
    if bid is None or kind not in KINDS:
        return None
    return TextTarget(bid, str(kind), lang if lang in LANGS else None)


def target_for_path(rep: dict, path: str) -> TextTarget | None:
    """Ziel eines Befunds im ganzen Bericht nach seinem Pfad (person_name in invariants.py):
    nur ein Satz einer Textart (Text oder Beleg), sonst None."""
    m = TEXT_PATH.match(path)
    if m is None:
        return None
    b = (rep.get("businesses") or {}).get(m[1])
    return text_target(m[1], b, m[2], m[3]) if isinstance(b, dict) else None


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


def _any_of(words: set[str]) -> re.Pattern | None:
    """Ausdruck, der findet, ob einer der Teilstrings vorkommt (Gross/klein zählt), als Trie
    statt als lange Liste von Alternativen. Ein Wort mit einem kürzeren Wort als Anfang fällt
    weg: Gesucht wird nur, ob einer vorkommt. None ohne Wörter."""
    end = ""  # Ende eines Worts (ein Zeichen ist nie leer)
    trie: dict = {}
    for word in sorted(words, key=len):
        node = trie
        for ch in word:
            if end in node:
                break
            node = node.setdefault(ch, {})
        else:
            node.clear()
            node[end] = {}

    def build(node: dict) -> str:
        if end in node:
            return ""
        alts = [re.escape(ch) + build(child) for ch, child in sorted(node.items())]
        return alts[0] if len(alts) == 1 else "(?:" + "|".join(alts) + ")"

    return re.compile(build(trie)) if trie else None


class FullNames:
    """Form (b) unter «Namen von Ratsmitgliedern» (docs/texte.md): ein voller Name als
    Teilstring (auch mitten in einem Wort, Gross/klein zählt) oder die Vergleichsform des Namens
    in der Vergleichsform des Texts (comparable, wie bei den Zitaten). Die Namen stehen nur im
    Speicher und nie in einer Meldung. Ein Name, dessen Vergleichsform leer ist, zählt dort nicht
    (die Doku sagt dazu nichts; leer stünde in jedem Text)."""

    def __init__(self, names: Iterable[str]) -> None:
        given = {n for n in names if isinstance(n, str) and n}
        self._raw = _any_of(given)
        self._comparable = _any_of({c for c in map(comparable, given) if c})

    def found(self, text: object) -> bool:
        if not isinstance(text, str):
            return False
        if self._raw is not None and self._raw.search(text):
            return True
        return self._comparable is not None and bool(self._comparable.search(comparable(text)))


@lru_cache(maxsize=4)
def full_names_matcher(names: frozenset[str]) -> FullNames:
    """Ein Abgleich pro Namensmenge (die Berichte eines Laufs teilen meist dieselbe)."""
    return FullNames(names)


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


def _per_kind_release(cfg: dict | None = None) -> bool:
    """config/texts.yaml release.per_kind: Darf eine Textart allein gesperrt sein?"""
    cfg = _text_config() if cfg is None else cfg
    return bool((cfg.get("release") or {}).get("per_kind", False))


def _languages(cfg: dict) -> tuple[str, ...]:
    """Sprachen L der Freigaberegel (config/texts.yaml languages), Reihenfolge der Datei."""
    return tuple(str(x) for x in cfg.get("languages") or LANGS)


def _hard_checks(cfg: dict) -> set[str] | None:
    """review.hard_checks: Befunde, die eine Freigabe von Hand nur aufhebt, wenn sie ihre Regel
    ausdrücklich übersteuert (seit 0.19.0). None: Der Eintrag fehlt, dann ist jeder Befund hart
    (docs/texte.md, Freigabe von Hand)."""
    hard = (cfg.get("review") or {}).get("hard_checks")
    return None if hard is None else {str(x) for x in hard}


# docs/texte.md, Freigabe von Hand («Nie übersteuerbar»): fehlt review.not_overridable in
# config/texts.yaml, ist nur missing_text nie übersteuerbar (ohne Satz nichts freizugeben).
NOT_OVERRIDABLE_DEFAULT = frozenset({"missing_text"})


def not_overridable(cfg: dict) -> frozenset[str]:
    """N: die nie übersteuerbaren Regeln, review.not_overridable in config/texts.yaml (seit
    0.19.0). Fehlt der Eintrag, nur missing_text (docs/texte.md, Freigabe pro Textart)."""
    never = (cfg.get("review") or {}).get("not_overridable")
    return NOT_OVERRIDABLE_DEFAULT if never is None else frozenset(str(x) for x in never)


# Gespeicherte Texte mit ihren Befunden (docs/texte.md, «Ablage und Status»)
CONTENT = CONFIG.parent / "content" / "businesses"
# texts.fileHash: die ersten 12 Hex-Zeichen, klein (docs/texte.md, Für den Export)
FILE_HASH = re.compile(r"[0-9a-f]{12}")


class StoredFile(NamedTuple):
    """content/businesses/<id>.yaml: Hash der Bytes (wie texts.fileHash) und Inhalt."""

    file_hash: str
    doc: dict


def file_hash(data: bytes) -> str:
    """docs/texte.md, fileHash: SHA-256 über die Bytes der Datei, die ersten 12 Hex-Zeichen."""
    return hashlib.sha256(data).hexdigest()[:12]


@cache
def _stored(business_id: int, folder: Path | None = None) -> StoredFile | None:
    path = (CONTENT if folder is None else folder) / f"{business_id}.yaml"
    if not path.is_file():
        return None
    data = path.read_bytes()
    return StoredFile(file_hash(data), yaml.safe_load(data.decode("utf-8")) or {})


# Vergleich mit der Datei nach texts.fileHash (docs/texte.md, Freigabe pro Textart, Nachrechnung)
FULL, LIMITED, NONE = "voll", "eingeschränkt", "keiner"


def compare_mode(exported: object, loaded: StoredFile | None) -> str:
    """FULL: fileHash gleich der Datei. LIMITED: fileHash fehlt (Export vor 0.17.0), auch ohne
    Datei. NONE: fileHash weicht ab (Datei neuer als der Export) oder die Datei fehlt."""
    if exported is None:
        return LIMITED
    if loaded is not None and exported == loaded.file_hash:
        return FULL
    return NONE


def _short_hash(value: object) -> str:
    """docs/texte.md, Hash der Sätze: json.dumps mit ensure_ascii=False und sort_keys=True
    (Trennzeichen ", " und ": "), UTF-8, SHA-256, die ersten 12 Zeichen hexadezimal klein."""
    data = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:12]


def hash_sentences(stored: dict, kind: str, lang: str) -> list[dict]:
    """Sätze texts[L][K] der Datei, jeder nur als {"text": <wie gespeichert>, "facts": [IDs als
    Text]}; fehlt die Textart, die leere Liste."""
    out = []
    for s in ((stored.get("texts") or {}).get(lang) or {}).get(kind) or []:
        s = s if isinstance(s, dict) else {}
        out.append({"text": s.get("text"), "facts": [str(f) for f in s.get("facts") or []]})
    return out


def lang_hash(stored: dict, kind: str, lang: str) -> str:
    """Hash der Sätze einer Textart in einer Sprache (Freigabe von Hand, review.kinds.hashes)."""
    return _short_hash(hash_sentences(stored, kind, lang))


def kind_hash(stored: dict, kind: str, langs: tuple[str, ...]) -> str:
    """Hash von {L: [Sätze]} über alle Sprachen (KI-Prüfung pro Textart, checks.ai.kindHashes)."""
    return _short_hash({lang: hash_sentences(stored, kind, lang) for lang in langs})


def hand_released(stored: dict, langs: tuple[str, ...]) -> dict[str, list[str]]:
    """H(K): pro Textart die Sprachen mit gültiger Freigabe von Hand, Reihenfolge wie langs.

    Gültig ist eine Freigabe von K in L, wenn review.kinds[K].status approved ist, L unter
    languages steht und hashes[L] dem Hash der heutigen Sätze gleicht.
    """
    entries = (stored.get("review") or {}).get("kinds") or {}
    out: dict[str, list[str]] = {}
    for kind in KINDS:
        entry = entries.get(kind) if isinstance(entries, dict) else None
        if not isinstance(entry, dict) or entry.get("status") != "approved":
            out[kind] = []
            continue
        approved = entry.get("languages") or []
        hashes = entry.get("hashes") or {}
        out[kind] = [
            lang
            for lang in langs
            if lang in approved
            and isinstance(hashes, dict)
            and hashes.get(lang) == lang_hash(stored, kind, lang)
        ]
    return out


def overridden_rules(
    stored: dict,
    released: dict[str, list[str]],
    langs: tuple[str, ...],
    never: frozenset[str] | set[str],
) -> dict[str, dict[str, set[str]]]:
    """O(K, L) seit config/texts.yaml 0.19.0 (docs/texte.md, Freigabe pro Textart): pro Textart
    und Sprache die Einträge der Liste review.kinds[K].overrides[L], die Text sind und nicht in
    N (never, not_overridable) stehen, wenn review.kinds[K].status approved ist und L in H(K)
    steht (released). Sonst leer, auch wenn overrides fehlt, kein Objekt ist oder overrides[L]
    keine Liste ist. Eine Regel aus N hebt so nie etwas auf, auch unter overrides."""
    entries = (stored.get("review") or {}).get("kinds") or {}
    out: dict[str, dict[str, set[str]]] = {}
    for kind in KINDS:
        entry = entries.get(kind) if isinstance(entries, dict) else None
        ok = isinstance(entry, dict) and entry.get("status") == "approved"
        given = entry.get("overrides") if ok else None
        given = given if isinstance(given, dict) else {}
        out[kind] = {}
        for lang in langs:
            rules = given.get(lang)
            valid = lang in (released.get(kind) or []) and isinstance(rules, list)
            out[kind][lang] = (
                {x for x in rules if isinstance(x, str) and x not in never} if valid else set()
            )
    return out


def _overridden(code: object, rules: set[str]) -> bool:
    """Ein harter Befund ist übersteuert für (K, L), wenn sein check in O(K, L) steht."""
    return isinstance(code, str) and code in rules


def _rejected(stored: dict, kind: str) -> bool:
    entries = (stored.get("review") or {}).get("kinds") or {}
    entry = entries.get(kind) if isinstance(entries, dict) else None
    return isinstance(entry, dict) and entry.get("status") == "rejected"


def _date_text(value: object) -> object:
    """Datum aus YAML (date oder Text) so, wie es im Export steht: ISO-Text."""
    return value.isoformat() if isinstance(value, dt.date) else value


# Seit config/texts.yaml 0.20.2 (docs/texte.md, Für den Export): Schlüssel eines Eintrags
# review.kinds[K] im Export in dieser Reihenfolge, translator mit genau diesen Schlüsseln.
KIND_ENTRY_KEYS = ("date", "languages", "written", "translator")
TRANSLATOR_KEYS = ("model", "label", "date")
# Datum der Form JJJJ-MM-TT (nur die Form, Ziffern 0-9)
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _day(value: object) -> str | None:
    """Datum der Form JJJJ-MM-TT: ein Text dieser Form oder ein Datum, wie YAML es ohne
    Anführungszeichen liest (dann als JJJJ-MM-TT). Ein Zeitpunkt (Datum mit Uhrzeit) ist kein
    Datum dieser Form; die Doku nennt ihn nicht. None: kein solches Datum."""
    if isinstance(value, dt.datetime):
        return None
    if isinstance(value, dt.date):
        return value.isoformat()
    return value if isinstance(value, str) and DAY.fullmatch(value) else None


def written_languages(stored: dict, kind: str, released: list[str]) -> list[str]:
    """written seit config/texts.yaml 0.20.2 (docs/texte.md, Für den Export, Herkunft eines
    Satzes): die Sprachen L aus H(K), in derselben Reihenfolge, in denen texts[L][K] der Datei
    mindestens einen Satz hat und jeder Satz hand: true trägt (andere Werte als true gelten wie
    ein fehlender Schlüssel). Leer: Das Feld fehlt."""
    texts = stored.get("texts")
    texts = texts if isinstance(texts, dict) else {}
    out = []
    for lang in released:
        per_kind = texts.get(lang)
        sents = per_kind.get(kind) if isinstance(per_kind, dict) else None
        if (
            isinstance(sents, list)
            and sents
            and all(isinstance(s, dict) and s.get("hand") is True for s in sents)
        ):
            out.append(lang)
    return out


def translator_entry(stored: dict, kind: str, cfg: dict) -> dict | None:
    """translator seit config/texts.yaml 0.20.2 (docs/texte.md, Für den Export), ohne die
    Bedingung an written: E = der letzte Eintrag in review.history (Folge der Liste, nur
    Objekte) mit kind K und action translated, nach dem kein Eintrag mit action regenerated
    (gleich welche Textart) mehr folgt. None ohne E, ohne E.model als nicht leeren Text oder
    ohne E.date als Datum der Form JJJJ-MM-TT. label aus models.<E.writer>.label in
    config/texts.yaml, wenn E.writer ein Text ist und das Modell dort einen label (nicht
    leeren Text) hat, sonst E.model. Ein Verlauf, der keine Liste ist, gilt wie ohne Verlauf."""
    history = (stored.get("review") or {}).get("history")
    if not isinstance(history, list):
        return None
    last = None
    for entry in history:
        if not isinstance(entry, dict):
            continue
        if entry.get("action") == "regenerated":
            last = None
        elif entry.get("action") == "translated" and entry.get("kind") == kind:
            last = entry
    model = last.get("model") if last is not None else None
    if not isinstance(model, str) or not model:
        return None
    day = _day(last.get("date"))
    if day is None:
        return None
    writer, models = last.get("writer"), cfg.get("models")
    spec = models.get(writer) if isinstance(writer, str) and isinstance(models, dict) else None
    label = spec.get("label") if isinstance(spec, dict) else None
    label = label if isinstance(label, str) and label else model
    return {"model": model, "label": label, "date": day}


def expected_review_kinds(
    stored: dict,
    shown: list[str],
    released: dict[str, list[str]],
    langs: tuple[str, ...] = LANGS,
    cfg: dict | None = None,
) -> dict | None:
    """review.kinds im Export: erschienene Textarten mit mindestens einer gültig freigegebenen
    Sprache, mit date aus der Datei und den Sprachen H(K). None: Das Feld fehlt.

    Seit config/texts.yaml 0.20.2 dazu written (written_languages, fehlt wenn leer) und
    translator (translator_entry), dieser nur mit B (der ersten Sprache) in written und
    mindestens einer Sprache ausserhalb von written. Schlüssel in der Reihenfolge
    KIND_ENTRY_KEYS."""
    cfg = _text_config() if cfg is None else cfg
    entries = (stored.get("review") or {}).get("kinds") or {}
    out = {}
    for kind in KINDS:
        if kind not in shown or not released.get(kind):
            continue
        entry = {"date": _date_text(entries[kind].get("date")), "languages": released[kind]}
        written = written_languages(stored, kind, released[kind])
        if written:
            entry["written"] = written
        if langs and langs[0] in written and not set(langs) <= set(written):
            translator = translator_entry(stored, kind, cfg)
            if translator is not None:
                entry["translator"] = translator
        out[kind] = entry
    return out or None


def _key_order(kinds: object) -> dict[str, list[str]]:
    """Schlüssel jedes Eintrags von review.kinds in ihrer Folge, nur die aus KIND_ENTRY_KEYS
    (weitere meldet das Schema)."""
    if not isinstance(kinds, dict):
        return {}
    return {
        str(kind): [k for k in entry if k in KIND_ENTRY_KEYS]
        for kind, entry in kinds.items()
        if isinstance(entry, dict)
    }


def fail_findings(stored: dict, cfg: dict) -> list[dict]:
    """Befunde fail F: checks.rules mit level fail und checks.ai.findings, wenn
    checks.levels.ai_finding fail ist (checks.ai.notes nie)."""
    checks = stored.get("checks") or {}
    out = [x for x in checks.get("rules") or [] if isinstance(x, dict) and x.get("level") == "fail"]
    levels = (cfg.get("checks") or {}).get("levels") or {}
    if levels.get("ai_finding", "fail") == "fail":
        ai = checks.get("ai") or {}
        out += [x for x in ai.get("findings") or [] if isinstance(x, dict)]
    return out


# Regel «KI-Prüfung ist älter als die Texte» (docs/texte.md, KI-Prüfung pro Textart)
AI_OUTDATED = "ai_check_outdated"


def _outdated_without_kind(findings: list[dict]) -> bool:
    """Ein Befund fail ai_check_outdated ohne Textart (ältere Prüfung ohne kindHashes)."""
    return any(x.get("check") == AI_OUTDATED and x.get("text") not in KINDS for x in findings)


def _ai_shortfall(
    stored: dict, kind: str, langs: tuple[str, ...], findings: list[dict]
) -> str | None:
    """Bedingung von Schritt 5 der Freigaberegel: Was der KI-Prüfung für K fehlt, None wenn
    nichts. Geprüft in der Folge der Doku: fehlt, nicht aktuell, gleiche oder unbekannte Familie.

    Ohne kindHashes gilt die Prüfung als aktuell, wenn checks.ai.textsHash zu allen Texten
    passt. Wie textsHash gebildet wird, beschreibt die Doku nicht; passt er nicht, steht in der
    Datei der Befund ai_check_outdated ohne Textart (findings: Befunde fail F der Datei).
    """
    checks = stored.get("checks") or {}
    ai = checks.get("ai")
    if not isinstance(ai, dict) or not ai:
        return "ohne KI-Prüfung (checks.ai)"
    hashes = ai.get("kindHashes")
    if hashes is not None and (
        not isinstance(hashes, dict) or hashes.get(kind) != kind_hash(stored, kind, langs)
    ):
        return "KI-Prüfung für diese Textart nicht aktuell (checks.ai.kindHashes)"
    if hashes is None and _outdated_without_kind(findings):
        return "KI-Prüfung nicht aktuell (ohne kindHashes, ai_check_outdated ohne Textart)"
    family = (ai.get("model") or {}).get("family")
    writer = ((stored.get("generated") or {}).get("writer") or {}).get("family")
    if not family:
        return "Modellfamilie der KI-Prüfung unbekannt"
    if family == writer:
        return "KI-Prüfung aus derselben Modellfamilie wie der Schreiber"
    return None


def _blocking_languages(cfg: dict) -> tuple[str, ...]:
    """ai_check.blocking_languages: Sprachen, in denen ein Befund der KI sperren kann. Fehlt der
    Eintrag, alle Sprachen; eine leere Liste bleibt leer (docs/texte.md, A(K))."""
    given = (cfg.get("ai_check") or {}).get("blocking_languages")
    return _languages(cfg) if given is None else tuple(str(x) for x in given)


def needs_no_ai(cfg: dict, released: dict[str, list[str]], kind: str) -> bool:
    """A(K) seit config/texts.yaml 0.19.5 (docs/texte.md, Freigabe pro Textart, Entscheid K37):
    release.per_kind ist wahr und jede Sprache unter ai_check.blocking_languages steht in H(K).
    Bei einer leeren Liste gilt A(K) für jede Textart."""
    mine = set(released.get(kind) or [])
    return _per_kind_release(cfg) and set(_blocking_languages(cfg)) <= mine


def stale_translations(
    stored: dict, kind: str, langs: tuple[str, ...], released: dict[str, list[str]]
) -> list[str]:
    """S(K) seit config/texts.yaml 0.19.5 (docs/texte.md, Freigabe pro Textart): die fälligen
    Zielsprachen von K ohne gültige Freigabe von Hand, in der Folge der Konfiguration.

    Zielsprachen: alle ausser B, der ersten Sprache. review.history in der Folge der Liste, mit
    «fällig» leer: regenerated (gleich welche Textart) leert «fällig»; kind K, edited mit B unter
    languages setzt «fällig» auf alle Zielsprachen; kind K, translated nimmt seine languages aus
    «fällig»; alles andere (auch ein Eintrag, der kein Objekt ist) ändert nichts. Ohne
    review.history leer.
    """
    history = (stored.get("review") or {}).get("history")
    if not langs or not isinstance(history, list):
        # Die Doku nennt nur «ohne review.history»; ein Verlauf, der keine Liste ist, gilt so
        return []
    base, targets = langs[0], langs[1:]
    due: set[str] = set()
    for entry in history:
        if not isinstance(entry, dict):
            continue
        action = entry.get("action")
        if action == "regenerated":
            due = set()
            continue
        if entry.get("kind") != kind:
            continue
        given = entry.get("languages")
        given = {x for x in given if isinstance(x, str)} if isinstance(given, list) else set()
        if action == "edited" and base in given:
            due = set(targets)
        elif action == "translated":
            due -= given
    mine = released.get(kind) or []
    return [lang for lang in targets if lang in due and lang not in mine]


RESPONSE_FIELDS = ("responseProposal", "response")


def rule8_blocks_easy(stored: dict, withheld: list[str], langs: tuple[str, ...]) -> list[str]:
    """Regel 8 nach der Nachrechnung (docs/texte.md): Sprachen, in denen die einfache Sprache
    der Datei keinen Satz mit einem Fakt aus responseProposal oder response hat, wenn die
    Zusammenfassung unter checks.withheld und responseProposal unter source.fields der Datei
    steht. Leer: Regel 8 sperrt die einfache Sprache nicht."""
    fields = (stored.get("source") or {}).get("fields") or []
    if "summary" not in withheld or "responseProposal" not in fields:
        return []
    ids = {
        str(f.get("id"))
        for f in stored.get("facts") or []
        if isinstance(f, dict) and f.get("field") in RESPONSE_FIELDS
    }
    texts = stored.get("texts") or {}
    missing = []
    for lang in langs:
        cited = [
            {str(x) for x in s.get("facts") or []} if isinstance(s, dict) else set()
            for s in (texts.get(lang) or {}).get("summaryEasy") or []
        ]
        if not any(ids & c for c in cited):
            missing.append(lang)
    return missing


def facts_by_id(stored: dict) -> dict[str, list[dict]]:
    """Fakten der Datei (facts) nach ihrer ID als Text; nur Einträge, die Objekte sind."""
    facts: dict[str, list[dict]] = {}
    for f in stored.get("facts") or []:
        if isinstance(f, dict):
            facts.setdefault(str(f.get("id")), []).append(f)
    return facts


def full_name_places(stored: dict, kind: str, lang: str, names: FullNames) -> list[str]:
    """Stellen von K in L mit vollem Namen, ohne den Namen: «[i]» für Satz i, «[i].facts[<id>]»
    für Zitat oder Aussage (quote, statement) eines Fakts, den Satz i unter facts nennt."""
    facts = facts_by_id(stored)
    out = []
    for i, s in enumerate(((stored.get("texts") or {}).get(lang) or {}).get(kind) or []):
        if not isinstance(s, dict):
            continue
        if names.found(s.get("text")):
            out.append(f"[{i}]")
        for fid in s.get("facts") or []:
            if any(
                names.found(f.get("quote")) or names.found(f.get("statement"))
                for f in facts.get(str(fid), [])
            ):
                out.append(f"[{i}].facts[{fid}]")
    return list(dict.fromkeys(out))


def full_name_languages(
    stored: dict, kind: str, langs: tuple[str, ...], names: FullNames
) -> list[str]:
    """V(K) seit config/texts.yaml 0.19.0 (docs/texte.md, Freigabe pro Textart): die Sprachen L,
    in denen ein Satz von K in L oder Zitat oder Aussage (quote, statement; Form der Belegliste
    in config/prompts/facts.md) eines Fakts aus facts, dessen ID ein Satz von K in L unter facts
    nennt, einen vollen Namen enthält. Ein Fakt, den kein Satz nennt, zählt nicht."""
    return [lang for lang in langs if full_name_places(stored, kind, lang, names)]


def named_kinds(stored: dict, langs: tuple[str, ...], names: FullNames) -> dict[str, list[str]]:
    """V(K) für jede Textart K der Datei."""
    return {kind: full_name_languages(stored, kind, langs, names) for kind in KINDS}


def finding_blocks(stored: dict, kind: str, released: dict[str, list[str]], cfg: dict) -> list[str]:
    """Erster Punkt der Nachrechnung: Befunde fail an K oder ohne Textart, die die Regel nicht
    aufhebt, und bei Datei fail die KI-Prüfung nach Schritt 5. Ohne Satztext und Detail.

    Schritt 3 und 4 der Freigaberegel: Ein weicher Befund an K ist in L aufgehoben, wenn L in
    H(K) steht; ein harter, wenn sein check in O(K, L) steht (seit 0.19.0), ohne lang in jeder
    Sprache. Ohne Textart braucht ein weicher K voll freigegeben, ein harter zusätzlich seinen
    check in O(K, L) jeder Sprache (die Sprache des Befunds zählt dafür nicht).

    Seit 0.19.5 (K37): Gilt A(K), zählt ai_check_outdated an K und ohne Textart nicht (weich
    oder hart), und Schritt 5 verlangt keine KI-Prüfung; ist ihre Bedingung nicht erfüllt,
    sperrt stattdessen jede Sprache aus S(K) (translation_stale).
    """
    langs = _languages(cfg)
    reasons: list[str] = []
    status = (stored.get("checks") or {}).get("status")
    findings = fail_findings(stored, cfg)
    if not _per_kind_release(cfg):
        # Wie vor 0.15.0: fail sperrt alles, eine Freigabe von Hand zählt nicht
        if findings or status == "fail":
            reasons.append("Befund fail ohne release.per_kind")
        return reasons
    hard = _hard_checks(cfg)
    mine = released.get(kind) or []
    full = set(langs) <= set(mine)
    no_ai = needs_no_ai(cfg, released, kind)
    rules = overridden_rules(stored, released, langs, not_overridable(cfg))[kind]
    for x in findings:
        code = x.get("check")
        if code == AI_OUTDATED and no_ai:
            # Schritt 3 und 4: an K oder ohne Textart aufgehoben (an einer anderen Textart
            # betrifft er K ohnehin nicht)
            continue
        is_hard = hard is None or code in hard
        target = x.get("text")
        if target in KINDS:
            if target != kind:
                continue
            applies = [x["lang"]] if x.get("lang") else list(langs)
            applies = [lang for lang in applies if lang in langs]
            if not applies:
                continue
            if is_hard:
                left = [lang for lang in applies if not _overridden(code, rules[lang])]
                if left:
                    reasons.append(f"{code} ({', '.join(left)}, hart, nicht übersteuert)")
            elif not set(applies) <= set(mine):
                missing = [lang for lang in applies if lang not in mine]
                reasons.append(f"{code} ({', '.join(missing)}, weich, ohne gültige Freigabe)")
        elif is_hard:
            left = [lang for lang in langs if not _overridden(code, rules[lang])]
            if not full:
                reasons.append(f"{code} (ohne Textart, hart, Textart nicht voll freigegeben)")
            elif left:
                reasons.append(
                    f"{code} (ohne Textart, hart, nicht übersteuert in {', '.join(left)})"
                )
        elif not full:
            reasons.append(f"{code} (ohne Textart, weich, Textart nicht voll freigegeben)")
    if status == "fail" and not full:
        short = _ai_shortfall(stored, kind, langs, findings)
        if short and no_ai:
            # Ausnahme von Schritt 5: nur die fälligen Zielsprachen ohne Freigabe von Hand
            stale = stale_translations(stored, kind, langs, released)
            if stale:
                reasons.append(
                    f"translation_stale ({', '.join(stale)}, Übersetzung älter als die "
                    f"Bearbeitung in {langs[0]}, ohne Freigabe von Hand; {short})"
                )
        elif short:
            reasons.append(short)
    return list(dict.fromkeys(reasons))


def release_blocks(
    stored: dict,
    kind: str,
    released: dict[str, list[str]],
    cfg: dict,
    withheld=(),
    named: dict[str, list[str]] | None = None,
) -> list[str]:
    """Gründe, aus denen K nach der Freigaberegel (docs/texte.md, Freigabe pro Textart) nicht
    erscheinen darf; leer: Die Datei erlaubt K. withheld: checks.withheld des Exports (für
    Regel 8). named: V(K) jeder Textart (nur mit Rohdaten, sonst None). Ohne Satztext, ohne
    Namen und ohne Detail der Befunde."""
    reasons: list[str] = []
    if named:
        # Schritt 3, Voller Name: gesperrt wie mit einem harten Befund person_name an K in L,
        # den weder Freigabe noch Übersteuern aufheben; ohne release.per_kind nichts
        if not _per_kind_release(cfg):
            if any(named.values()):
                reasons.append("voller Name eines Ratsmitglieds (V(K)) ohne release.per_kind")
        elif named.get(kind):
            reasons.append(
                f"voller Name eines Ratsmitglieds ({', '.join(named[kind])}, V(K), "
                "nicht übersteuerbar)"
            )
    status = (stored.get("checks") or {}).get("status")
    if status is not None and status not in ("ok", "warn", "fail"):
        # Ohne Eintrag (unvollständige Datei) folgt aus dem Status nichts
        reasons.append(f"checks.status {status} in der Datei")
    if status == "fail" and not fail_findings(stored, cfg):
        reasons.append("checks.status fail ohne Befund fail")
    if _per_kind_release(cfg) and _rejected(stored, kind):
        reasons.append("abgelehnt (review.kinds)")
    reasons += finding_blocks(stored, kind, released, cfg)
    if _per_kind_release(cfg) and kind == "summaryEasy":
        missing = rule8_blocks_easy(stored, list(withheld), _languages(cfg))
        if missing:
            reasons.append(
                "Regel 8: Zusammenfassung gesperrt, einfache Sprache ohne Antrag des "
                f"Bundesrats ({', '.join(missing)})"
            )
    return list(dict.fromkeys(reasons))


class SentenceMismatch(NamedTuple):
    """Textart und Sprache, deren Sätze im Export nicht die der Datei sind, ohne Satztext."""

    kind: str
    lang: str
    in_file: int  # Anzahl Sätze der Datei
    in_export: int  # Anzahl Sätze im Export
    first: int  # erster abweichender Satz (Index ab 0)


def sentence_mismatches(stored: dict, t: dict, kinds: list[str]) -> list[SentenceMismatch]:
    """Wo die Sätze des Exports nicht die der gespeicherten Datei sind (docs/texte.md,
    Nachrechnung: Text ohne Leerraum am Rand, jede Textart in jeder Sprache dieselbe Folge).
    Leer: Der Export gibt die Sätze der Datei wieder."""
    texts = stored.get("texts") or {}
    out = []
    for kind in kinds:
        for lang in LANGS:
            mine = [
                str(x.get("text") or "").strip() if isinstance(x, dict) else ""
                for x in (texts.get(lang) or {}).get(kind) or []
            ]
            theirs = [
                str(x.get("text") or "") if isinstance(x, dict) else ""
                for x in (t.get(kind) or {}).get(lang) or []
            ]
            if mine != theirs:
                pairs = enumerate(zip(mine, theirs, strict=False))
                first = next((i for i, (a, b) in pairs if a != b), min(len(mine), len(theirs)))
                out.append(SentenceMismatch(kind, lang, len(mine), len(theirs), first))
    return out


def _same_sentences(stored: dict, t: dict, kinds: list[str]) -> bool:
    """Export ohne fileHash: Hat er dieselben Sätze wie die gespeicherte Datei?"""
    return not sentence_mismatches(stored, t, kinds)


def _check_review_kinds_form(kinds: object, shown: list[str], langs: tuple[str, ...], err) -> None:
    """review.kinds im Export ohne Datei: nur erschienene Textarten, Datum als Text, Sprachen
    nicht leer, bekannt, je einmal und in der Reihenfolge de, fr, it."""
    if not isinstance(kinds, dict) or not kinds:
        err(
            "text_review_kinds",
            "review.kinds",
            "review.kinds leer oder kein Objekt (fehlt, wenn leer)",
            expected="fehlt oder {Textart: {date, languages}}",
            actual=kinds,
        )
        return
    for kind, entry in kinds.items():
        if kind not in shown:
            err(
                "text_review_kinds",
                f"review.kinds.{kind}",
                "Freigabe von Hand für eine Textart, die nicht erschienen ist",
                expected=shown,
                actual=kind,
            )
            continue
        entry = entry if isinstance(entry, dict) else {}
        languages = entry.get("languages")
        order = [lang for lang in langs if isinstance(languages, list) and lang in languages]
        if not isinstance(languages, list) or not languages or languages != order:
            err(
                "text_review_kinds",
                f"review.kinds.{kind}.languages",
                "Sprachen leer, unbekannt, doppelt oder nicht in der Reihenfolge der Konfiguration",
                expected=order or list(langs),
                actual=languages,
            )
        if not isinstance(entry.get("date"), str) or not entry.get("date"):
            err(
                "text_review_kinds",
                f"review.kinds.{kind}.date",
                "Freigabe von Hand ohne Datum",
                expected="Datum als Text",
                actual=entry.get("date"),
            )
        _check_written_form(kind, entry, languages, langs, err)
    _check_key_order(kinds, err)


def _check_written_form(
    kind: str, entry: dict, languages: object, langs: tuple[str, ...], err
) -> None:
    """Form von written und translator seit config/texts.yaml 0.20.2, ohne Datei prüfbar
    (docs/texte.md, Für den Export): written eine nicht leere Liste ohne Doppel, jede Sprache
    darin unter languages, in derselben Reihenfolge; translator nur mit B (der ersten Sprache)
    in written und mindestens einer Sprache ausserhalb von written, mit genau den Schlüsseln
    model, label, date, alle nicht leere Texte, date in der Form JJJJ-MM-TT. Beide dürfen
    fehlen (Exporte bis 0.20.1)."""
    given = languages if isinstance(languages, list) else []
    written = entry.get("written")
    if "written" in entry:
        order = [x for x in given if isinstance(written, list) and x in written]
        if (
            not isinstance(written, list)
            or not written
            or len(set(map(str, written))) != len(written)
            or written != order
        ):
            err(
                "text_review_kinds",
                f"review.kinds.{kind}.written",
                "written leer, doppelt, ausserhalb von languages oder in anderer Reihenfolge "
                "(fehlt, wenn leer)",
                expected=order or "fehlt",
                actual=written,
            )
    if "translator" not in entry:
        return
    mine = [x for x in written if isinstance(x, str)] if isinstance(written, list) else []
    if not (langs and langs[0] in mine and not set(langs) <= set(mine)):
        err(
            "text_review_kinds",
            f"review.kinds.{kind}.translator",
            f"translator nur mit {langs[0] if langs else 'de'} in written und mindestens einer "
            "Sprache ausserhalb von written",
            expected="fehlt",
            actual=written,
        )
    translator = entry.get("translator")
    keys = list(translator) if isinstance(translator, dict) else None
    if keys is None or set(keys) != set(TRANSLATOR_KEYS):
        err(
            "text_review_kinds",
            f"review.kinds.{kind}.translator",
            "translator ohne genau die Schlüssel model, label, date",
            expected=list(TRANSLATOR_KEYS),
            actual=keys if keys is not None else translator,
        )
        return
    for key in TRANSLATOR_KEYS:
        value = translator[key]
        ok = isinstance(value, str) and bool(value)
        if ok and key == "date":
            ok = bool(DAY.fullmatch(value))
        if not ok:
            want = "Datum der Form JJJJ-MM-TT" if key == "date" else "nicht leerer Text"
            err(
                "text_review_kinds",
                f"review.kinds.{kind}.translator.{key}",
                f"translator.{key} kein {want}",
                expected=want,
                actual=value,
            )


def _check_key_order(kinds: object, err) -> None:
    """Schlüssel jedes Eintrags von review.kinds in der Reihenfolge date, languages, written,
    translator (seit config/texts.yaml 0.20.2, docs/texte.md, Für den Export)."""
    for kind, keys in _key_order(kinds).items():
        expected = [k for k in KIND_ENTRY_KEYS if k in keys]
        if keys != expected:
            err(
                "text_review_kinds",
                f"review.kinds.{kind}",
                "Schlüssel nicht in der Reihenfolge " + ", ".join(KIND_ENTRY_KEYS),
                expected=expected,
                actual=keys,
            )


def _check_shown(
    stored: dict, released, withheld, shown, cfg, err, blocks, named=None, target=None
) -> None:
    """Jede erschienene Textart gegen die Freigaberegel der Datei (blocks: release_blocks oder
    nur finding_blocks; named: V(K) oder None). target: Textart -> Ziel des Befunds (Geschäft
    und Textart, für --text-findings) oder None."""
    for kind in shown:
        reasons = blocks(stored, kind, released, cfg, withheld, named)
        if reasons:
            err(
                "text_withheld",
                kind,
                "Erschienene Textart ist nach der Freigaberegel und content/businesses gesperrt: "
                + "; ".join(reasons),
                expected="kein Text zum Geschäft"
                if kind == "teaser"
                else f"{kind} unter checks.withheld",
                actual=withheld,
                target=None if target is None else target(kind),
            )


def _compare_file(
    t: dict,
    loaded: StoredFile | None,
    withheld: list[str],
    shown: list[str],
    cfg: dict,
    err,
    findings: Findings,
    where: str,
    names: FullNames | None = None,
    by_checks=(),
    target=None,
) -> None:
    """Export gegen content/businesses/<id>.yaml, je nach texts.fileHash (docs/texte.md,
    Freigabe pro Textart, Nachrechnung): voll, eingeschränkt oder gar nicht. names: volle Namen
    aus den Rohdaten (None: ohne Rohdaten, V(K) nicht nachrechenbar). by_checks: Textarten
    unter checks.withheldByChecks (von checks zurückgehalten, seit texts.yaml 0.20.0). target:
    Textart -> Ziel eines Befunds (für --text-findings)."""
    langs = _languages(cfg)
    checks = t.get("checks") or {}
    review = t.get("review") or {}
    exported = t.get("fileHash")
    if exported is not None and not (isinstance(exported, str) and FILE_HASH.fullmatch(exported)):
        err(
            "text_file_hash",
            "fileHash",
            "fileHash nicht in der Form der Doku (die ersten 12 Hex-Zeichen, klein, des SHA-256)",
            expected="12 Zeichen 0-9a-f",
            actual=exported,
        )
    mode = compare_mode(exported, loaded)
    stored = loaded.doc if loaded is not None else None
    no_ai = bool(withheld) and checks.get("aiCheck") is not True
    if mode == FULL:
        # Der Export stammt aus dieser Datei: Er muss ihre Sätze wiedergeben
        for m in sentence_mismatches(stored, t, shown):
            err(
                "text_file_mismatch",
                f"{m.kind}.{m.lang}",
                "Sätze geben content/businesses nicht wieder (Text ohne Leerraum am Rand, "
                f"dieselbe Folge), erster abweichender Satz [{m.first}]",
                expected=f"{m.in_file} Sätze",
                actual=f"{m.in_export} Sätze",
            )
        released = hand_released(stored, langs)
        named = None if names is None else named_kinds(stored, langs, names)
        if no_ai:
            # Ohne KI-Prüfung darf eine Textart nur gesperrt sein, wenn sie abgelehnt ist, Regel
            # 8 die einfache Sprache sperrt oder sie einen vollen Namen nennt (V(K), nur mit
            # Rohdaten), checks sie zurückhielt (withheldByChecks, seit 0.20.0; Regel 8 mit
            # zurückgehaltener Zusammenfassung zählt oben mit), oder jede erschienene voll von
            # Hand freigegeben ist oder A(K) mit leerem S(K) erfüllt (seit 0.19.5; sie braucht
            # dann keine).
            unexplained = [
                kind
                for kind in withheld
                if not (
                    kind in by_checks
                    or _rejected(stored, kind)
                    or (kind == "summaryEasy" and rule8_blocks_easy(stored, withheld, langs))
                    or (named is not None and named.get(kind))
                )
            ]
            excused = all(
                set(langs) <= set(released.get(kind) or [])
                or (
                    needs_no_ai(cfg, released, kind)
                    and not stale_translations(stored, kind, langs, released)
                )
                for kind in shown
            )
            if unexplained and not excused and named is None:
                # Ohne Rohdaten bleibt offen, ob ein voller Name sie sperrt: nur ein Hinweis,
                # entschieden wird mit Rohdaten (Datenlauf und Website-Bau prüfen mit --raw)
                findings.warning(
                    "P4",
                    "text_withheld_unverified",
                    f"{where}.checks.aiCheck",
                    "Gesperrte Textart ohne KI-Prüfung, weder abgelehnt noch nach Regel 8 "
                    "gesperrt, und nicht jede erschienene voll von Hand freigegeben oder mit "
                    "A(K) und leerem S(K): ohne Rohdaten nicht entscheidbar, ob ein voller "
                    "Name (V(K)) sie sperrt",
                    expected="Ausnahme mit Rohdaten nachgerechnet (--raw)",
                    actual=unexplained,
                )
            elif unexplained and not excused:
                err(
                    "text_withheld",
                    "checks.aiCheck",
                    "Gesperrte Textart ohne KI-Prüfung, weder abgelehnt noch nach Regel 8 "
                    "gesperrt noch mit vollem Namen (V(K)), und nicht jede erschienene voll von "
                    "Hand freigegeben oder mit A(K) und leerem S(K) (content/businesses; "
                    f"{', '.join(unexplained)})",
                    expected=True,
                    actual=checks.get("aiCheck"),
                )
        _check_shown(stored, released, withheld, shown, cfg, err, release_blocks, named, target)
        file_status = (stored.get("checks") or {}).get("status")
        expected_status = "warn" if withheld or file_status == "fail" else file_status
        if file_status is not None and checks.get("status") != expected_status:
            err(
                "text_status",
                "checks.status",
                "Prüfstatus passt nicht zu content/businesses (warn mit gesperrter Textart "
                "oder Datei fail, sonst der Status der Datei)",
                expected=expected_status,
                actual=checks.get("status"),
            )
        expected_kinds = expected_review_kinds(stored, shown, released, langs, cfg)
        if review.get("kinds") != expected_kinds:
            err(
                "text_review_kinds",
                "review.kinds",
                "Freigabe von Hand im Export weicht von content/businesses ab (H(K): "
                "erschienene Textarten mit gültig freigegebenen Sprachen, seit 0.20.2 mit "
                "written aus hand der Sätze und translator aus review.history)",
                expected=expected_kinds,
                actual=review.get("kinds"),
            )
        else:
            # Gleicher Inhalt, die Folge der Schlüssel jedes Eintrags zählt mit (0.20.2)
            _check_key_order(review.get("kinds"), err)
        return
    if "kinds" in review:
        _check_review_kinds_form(review.get("kinds"), shown, langs, err)
    if mode == NONE:
        # Datei neuer als der Export (oder fehlt): nichts vergleichen, nur vermerken
        findings.info(
            "P4",
            "text_file_not_compared",
            f"{where}.fileHash",
            "Nicht mit content/businesses verglichen: "
            + ("Datei fehlt" if loaded is None else "Datei neuer als der Export"),
            expected=None if loaded is None else loaded.file_hash,
            actual=exported,
        )
        return
    # LIMITED: Export ohne fileHash (vor 0.17.0)
    if no_ai:
        err(
            "text_withheld",
            "checks.aiCheck",
            "Gesperrte Textart ohne KI-Prüfung in einem Export ohne fileHash (vor 0.17.0 "
            "ohne Grund)",
            expected=True,
            actual=checks.get("aiCheck"),
        )
    if stored is not None and _same_sentences(stored, t, shown):
        released = hand_released(stored, langs)
        _check_shown(
            stored, released, withheld, shown, cfg, err, _finding_blocks_only, target=target
        )


def _finding_blocks_only(
    stored: dict, kind: str, released, cfg: dict, withheld, named=None
) -> list[str]:
    """Export ohne fileHash (vor 0.17.0): nur Befunde fail, V(K) gab es noch nicht."""
    return finding_blocks(stored, kind, released, cfg)


def check_texts(
    rep: dict,
    findings: Findings,
    content: Path | None = None,
    cfg: dict | None = None,
    member_names: Iterable[str] | None = None,
) -> None:
    """Kennzeichnung und Form der KI-Texte, gegen content/businesses.

    content: Ordner der gespeicherten Texte (Standard content/businesses), cfg: Inhalt von
    config/texts.yaml (Standard die Datei). Beides nur für Tests. member_names: volle Namen aus
    den Einzelstimmen der Rohdaten des Berichts (raw.full_names, dieselben wie für die
    Namensprüfung in invariants.py); None ohne Rohdaten, dann ist V(K) nicht nachrechenbar.
    """
    cfg = _text_config() if cfg is None else cfg
    names = None if member_names is None else full_names_matcher(frozenset(member_names))
    rid = rep.get("id", "?")
    for key, b in sorted((rep.get("businesses") or {}).items()):
        t = b.get("texts")
        if "textsWithheldByChecks" in b:
            _check_texts_withheld_by_checks(
                b, f"{rid}: businesses[{b.get('number') or key}]", findings
            )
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
                expected=sorted(EXPORTABLE_STATUS),
                actual=status,
            )
        if checks.get("aiCheck") is not True:
            # E-K10: ohne zweite Prüfung nur Warnung, und so gekennzeichnet
            if status == "ok" or "ai_check_missing" not in (checks.get("warnings") or []):
                err(
                    "text_ai_check_label",
                    "checks",
                    "Ohne KI-Prüfung, aber nicht als ungeprüft (warn, ai_check_missing) markiert",
                    expected="status warn mit ai_check_missing",
                    actual=checks,
                )
        review = t.get("review") or {}
        if review.get("status") not in REVIEW_STATUS:
            err(
                "text_review_status",
                "review.status",
                "Unbekannter Review-Status",
                expected=sorted(REVIEW_STATUS),
                actual=review.get("status"),
            )
        languages = review.get("languages") or []
        if not set(languages) <= set(LANGS):
            err(
                "text_review_languages",
                "review.languages",
                "Unbekannte Sprache",
                expected=list(LANGS),
                actual=languages,
            )
        if review.get("status") == "reviewed" and (not review.get("date") or not languages):
            # Supervision AH6: «geprüft» ohne Datum oder Sprachen ist eine leere Angabe
            err(
                "text_review_incomplete",
                "review",
                "Als geprüft markiert, aber ohne Datum oder geprüfte Sprachen",
                expected="date und languages",
                actual=review,
            )
        if review.get("status") == "unreviewed" and languages:
            err(
                "text_review_incomplete",
                "review",
                "Ungeprüft, nennt aber geprüfte Sprachen",
                expected=[],
                actual=review,
            )
        # Freigabe pro Textart (docs/texte.md, config/texts.yaml release.per_kind): Eine
        # gesperrte Textart steht unter checks.withheld und ist in allen Sprachen leer. Den
        # Teaser sperrt nie nur die Textart, und mit gesperrter Textart ist der Status warn.
        withheld = checks.get("withheld") or []
        if withheld and not _per_kind_release(cfg):
            err(
                "text_withheld",
                "checks.withheld",
                "Gesperrte Textart ohne release.per_kind",
                expected=[],
                actual=withheld,
            )
        if not set(withheld) <= set(KINDS) - {"teaser"} or len(set(withheld)) != len(withheld):
            err(
                "text_withheld",
                "checks.withheld",
                "Nur summary oder summaryEasy, je einmal",
                expected=["summary", "summaryEasy"],
                actual=withheld,
            )
        if withheld and status != "warn":
            err(
                "text_withheld",
                "checks.status",
                "Gesperrte Textart, aber nicht warn",
                expected="warn",
                actual=status,
            )
        shown = [kind for kind in KINDS if kind not in withheld]
        # Von checks zurückgehalten (texts.yaml 0.20.0, docs/texte.md, Zurückgehalten von
        # checks): Form streng, Schlüssel unter checks.withheld, nie der Teaser, ohne Sätze. Ob
        # dazu ein Befund vorlag, prüft nur der Abgleich mit der Liste (--withhold-texts,
        # withhold.check_withheld_covered); der Befund lag im ersten Lauf vor.
        by_checks: list[str] = []
        if "withheldByChecks" in checks:
            value = checks.get("withheldByChecks")
            for field, message, expected, actual in withheld_by_checks_form(
                value, teaser=False, withheld=withheld
            ):
                err(
                    "text_withheld_by_checks",
                    f"checks.withheldByChecks{field}",
                    message,
                    expected=expected,
                    actual=actual,
                )
            named = [k for k in KINDS if isinstance(value, dict) and k in value]
            for kind in named:
                filled = [lang for lang in LANGS if (t.get(kind) or {}).get(lang)]
                if kind not in withheld and filled:
                    # Unter checks.withheld meldet das text_withheld (gesperrt mit Sätzen)
                    err(
                        "text_withheld_by_checks",
                        kind,
                        "Von checks zurückgehaltene Textart steht mit Sätzen im Export",
                        expected=[],
                        actual=filled,
                    )
            by_checks = [k for k in named if k in withheld]
        # Vergleich mit content/businesses/<id>.yaml nach texts.fileHash (docs/texte.md,
        # Freigabe pro Textart, Nachrechnung)
        bid = int(b.get("id") or key)
        loaded = _stored(bid) if content is None else _stored(bid, content)
        _compare_file(
            t,
            loaded,
            withheld,
            shown,
            cfg,
            err,
            findings,
            where,
            names,
            by_checks,
            lambda kind, k=key, e=b: text_target(k, e, kind),
        )
        for kind in KINDS:
            per_lang = t.get(kind) or {}
            if kind in withheld:
                filled = [lang for lang in LANGS if per_lang.get(lang)]
                if filled:
                    err(
                        "text_withheld",
                        kind,
                        "Gesperrte Textart mit Sätzen",
                        expected=[],
                        actual=filled,
                    )
                continue
            missing = [lang for lang in LANGS if not per_lang.get(lang)]
            if missing:
                err(
                    "text_language_missing",
                    kind,
                    "Textart fehlt in einer Sprache",
                    expected=list(LANGS),
                    actual=missing,
                )
            for lang in LANGS:
                for i, s in enumerate(per_lang.get(lang) or []):
                    if not str(s.get("text") or "").strip():
                        err(
                            "text_empty",
                            f"{kind}.{lang}[{i}]",
                            "Leerer Satz",
                            expected="Satz mit Text",
                            actual=s.get("text"),
                        )
        url = (t.get("source") or {}).get("url")
        if url and url != (b.get("urls") or {}).get("curiaVista"):
            err(
                "text_source_url",
                "source.url",
                "Quelle zeigt auf ein anderes Geschäft",
                expected=(b.get("urls") or {}).get("curiaVista"),
                actual=url,
            )


def withheld_by_checks_form(
    value: object, teaser: bool, withheld: list | None = None
) -> list[tuple[str, str, object, object]]:
    """Form von checks.withheldByChecks (teaser False) bzw. businesses[<id>].textsWithheldByChecks
    (teaser True) nach docs/texte.md, Zurückgehalten von checks: nicht leeres Objekt, Schlüssel
    nur Textarten in der Folge teaser, summary, summaryEasy, je eine nicht leere Liste von Codes
    (FINDING_CODE), alphabetisch ohne Wiederholung. withheldByChecks nennt nie den Teaser, seine
    Schlüssel stehen unter checks.withheld; textsWithheldByChecks nennt immer den Teaser.
    Ergebnis: (Pfad unter dem Feld, Meldung, erwartet, im Export) je Befund, leer: Form stimmt."""
    out: list[tuple[str, str, object, object]] = []
    if not isinstance(value, dict) or not value:
        out.append(
            (
                "",
                "Kein Objekt oder leer (das Feld fehlt, wenn nichts zurückgehalten ist)",
                "{Textart: [Codes]}",
                value,
            )
        )
        return out
    keys = list(value)
    unknown = [k for k in keys if k not in KINDS]
    if unknown:
        out.append(("", "Unbekannte Textart", list(KINDS), unknown))
    known = [k for k in keys if k in KINDS]
    if known != [k for k in KINDS if k in known]:
        out.append(
            (
                "",
                "Textarten nicht in der Folge teaser, summary, summaryEasy",
                [k for k in KINDS if k in known],
                known,
            )
        )
    if teaser and "teaser" not in value:
        out.append(
            (
                "",
                "Ohne Teaser: dann steht der Vermerk unter texts.checks.withheldByChecks",
                "teaser unter den Schlüsseln",
                known,
            )
        )
    if not teaser and "teaser" in value:
        out.append(
            (
                ".teaser",
                "Teaser zurückgehalten, aber texts im Export (dann fehlt texts, "
                "Vermerk unter textsWithheldByChecks)",
                "kein teaser",
                known,
            )
        )
    if not teaser:
        outside = [k for k in known if k != "teaser" and k not in (withheld or [])]
        if outside:
            out.append(("", "Textart nicht unter checks.withheld", withheld or [], outside))
    for kind in known:
        codes = value[kind]
        ok = (
            isinstance(codes, list)
            and codes
            and all(isinstance(c, str) and FINDING_CODE.fullmatch(c) for c in codes)
        )
        if not ok:
            out.append(
                (
                    f".{kind}",
                    "Keine nicht leere Liste von Codes (a-z, 0-9, _, mit "
                    "Buchstaben am Anfang, höchstens 64 Zeichen)",
                    "[Codes]",
                    codes,
                )
            )
        elif codes != sorted(set(codes)):
            out.append(
                (f".{kind}", "Codes nicht alphabetisch oder doppelt", sorted(set(codes)), codes)
            )
    return out


def _check_texts_withheld_by_checks(b: dict, where: str, findings: Findings) -> None:
    """businesses[<id>].textsWithheldByChecks: Form wie oben (mit Teaser), und das Geschäft hat
    kein texts: Mit dem Teaser hielt checks den ganzen Text zurück."""
    for field, message, expected, actual in withheld_by_checks_form(
        b.get("textsWithheldByChecks"), teaser=True
    ):
        findings.error(
            "P4",
            "text_withheld_by_checks",
            f"{where}.textsWithheldByChecks{field}",
            message,
            expected=expected,
            actual=actual,
        )
    if "texts" in b:
        t = b.get("texts")
        filled = [k for k in KINDS if isinstance(t, dict) and any((t.get(k) or {}).values())]
        findings.error(
            "P4",
            "text_withheld_by_checks",
            f"{where}.texts",
            "Teaser von checks zurückgehalten, aber texts im Export (dann fehlt texts)",
            expected="kein texts",
            actual=filled or "texts ohne Sätze",
        )


def payload_reader(snapshot_dirs: list[Path]):
    """(Geschäft, Sprache) -> amtliche Antworten (payload von businesses/<id>_<lang>.json) aus
    den Snapshots, in deren Reihenfolge; leer, wenn keiner das Geschäft in der Sprache führt."""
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

    return payloads


def check_quotes(
    rep: dict, snapshot_dirs: list[Path], findings: Findings, fields: dict[str, str] | None = None
) -> None:
    """Jedes Zitat (facts[].quote) steht wörtlich im genannten amtlichen Feld (P1).

    Gesucht wird in den Snapshots des Exports; ein Zitat gilt als gefunden, wenn es in einem
    davon steht (Legislatur: mehrere Abrufe). Legislatur und Sachbereich führen keine Zitate.
    """
    fields = fields if fields is not None else source_fields()
    rid = rep.get("id", "?")
    payloads = payload_reader(snapshot_dirs)
    for key, b in sorted((rep.get("businesses") or {}).items()):
        t = b.get("texts")
        if not t:
            continue
        bid = int(b.get("id", key))
        where = f"{rid}: businesses[{b.get('number') or key}].texts"
        for kind in KINDS:
            for lang, sentences in sorted((t.get(kind) or {}).items()):
                # Ziel für --text-findings: Geschäft (ID), Textart und Sprache des Satzes
                target = text_target(key, b, kind, lang)
                for i, s in enumerate(sentences or []):
                    for fact in s.get("facts") or []:
                        check_fact(
                            fact,
                            bid,
                            payloads,
                            fields,
                            findings,
                            f"{where}.{kind}.{lang}[{i}].facts[{fact.get('id')}]",
                            target,
                        )


def check_fact(
    fact: dict,
    bid: int,
    payloads,
    fields,
    findings: Findings,
    where: str,
    target: TextTarget | None = None,
) -> None:
    """Ein Beleg {field, lang, quote}: Feld bekannt, Geschäft in der Sprache in den Rohdaten,
    Zitat wörtlich im Feld (Vergleichsform ohne Markup). Auch für `checks texts`. target: der
    KI-Text, zu dem der Beleg gehört (Befunde mit Ziel können Textbefunde sein)."""
    name, lang, quote = fact.get("field"), fact.get("lang"), fact.get("quote") or ""
    if name != "title" and name not in fields:
        findings.error(
            "P1", "text_quote_field", where, "Unbekanntes Quellfeld", actual=name, target=target
        )
        return
    sources = payloads(bid, lang)
    if not sources:
        findings.error(
            "P1",
            "text_quote_no_source",
            where,
            "Geschäft in dieser Sprache nicht in den Rohdaten",
            actual=lang,
            target=target,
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
        target=target,
    )
