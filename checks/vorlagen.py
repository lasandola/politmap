"""Kurzbeschriebe zu Vorlagen im Export (P4, mit Rohdaten P1).

Grundlage allein docs/texte.md, «Kurzbeschriebe zu Vorlagen» (Freigabe, Ablage, Export), dazu
«Zahlen lesen», config/texts.yaml (vorlagen_probe mit levels und release, models, numbers) und
checks/schema/export.json (BusinessVorlagen). Die Sätze ändern keine Kennzahl, stehen aber auf
der Seite. Geprüft wird:

- Ort: `businesses[<id>].vorlagen` nur in Bilanzen der Sessionen (die Schalen businesses/<k>.json
  übernehmen den Eintrag des jüngsten Berichts, das prüft combined.py Feld für Feld).
- Wiedergabe: Ist `fileHash` der Hash von content/vorlagen/<id>.yaml, wird das Feld aus der
  Datei nach den Regeln 1 bis 8 des Exports ein zweites Mal gebaut und Feld für Feld verglichen.
  Die Stufe jedes Befunds kommt aus der heutigen Konfiguration (levels, release), nicht aus der
  gespeicherten Stufe.
- Abstimmungen: jede Referenz eines Artikels zeigt auf eine Abstimmung des Geschäfts im Bericht
  dieser Session und dieses Rats (Export) und, mit Rohdaten, im Snapshot (Nummer und Geschäft).
- Debatten (source.bulletin): council und date nur zusammen und nur gültig (Regel 7); dazu eine
  Plausibilität als Warnung: der Tag liegt in einer Session, in der dieser Rat zum Geschäft
  abgestimmt hat (start bis end des Berichts).
- Datei: Form und Status nach «Ablage».
- Sätze: Marke «[Name]», gleiche Zahlen in de und der Übersetzung, Typografie in fr.
- Zurückgehalten von checks (Entscheid E1, config/checks.yaml 1.3.0): Jeder Fehler hier, der
  einem Geschäft gehört, trägt das Ziel TextTarget(<id>, "vorlagen"); ob er nur das Feld sperrt,
  entscheidet text_findings. vorlagen_scope und Schemabefunde bleiben hart. Der Vermerk
  businesses[<id>].vorlagenWithheldByChecks (Codes alphabetisch, ohne Wiederholung, nie neben
  vorlagen, nur in Bilanzen der Sessionen) wird hier auf Form geprüft, die Deckung durch die
  Liste in withhold.py. Für ein zurückgehaltenes Geschäft (Vermerk oder Eintrag der Liste)
  sind Befunde der Datei nur Warnungen: Die Datei erreicht die Seite nicht.

Nicht prüfbar ohne Abruf: ob ein Belegzitat wörtlich in Bulletin, Entwurf oder Botschaft steht
(die Quellen liegen nicht in den Rohdaten von ws.parl.ch, checks/CLAUDE.md).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from functools import cache
from pathlib import Path

import yaml

from .combined import _Out, diff
from .config import CONFIG, council_slugs
from .files import parse_yaml
from .findings import Findings, TextTarget
from .texts import FILE_HASH, FINDING_CODE, business_id, file_hash

LANGS = ("de", "fr", "it")
TRANSLATIONS = ("fr", "it")
# docs/texte.md, Ablage: Schlüssel der Datei in dieser Folge, review.status aus vier Werten
FILE_KEYS = ("id", "number", "title", "review", "drafts", "sources", "generated")
FILE_REVIEW_STATUSES = ("unreviewed", "reviewed", "rejected", "source_changed")
VOTE_KEYS = ("council", "session", "voteNumber", "voteId")
LEVELS = ("ok", "warn", "fail")
# docs/texte.md, Export Regel 7: Rat und Tag einer Debatte
DEBATE_COUNCILS = ("nr", "sr")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
AI_CHECKS = ("ai_contradiction", "ai_new_fact")
SENTENCE_STATUSES = ("ok", "warn")
# Textart des Ziels eines Befunds zu den Kurzbeschrieben (Eintrag der Liste --withhold-texts)
TARGET_KIND = "vorlagen"
WITHHELD_FIELD = "vorlagenWithheldByChecks"


def target(bid: int) -> TextTarget:
    return TextTarget(bid, TARGET_KIND)


# Konfiguration ------------------------------------------------------------------------------


@cache
def _text_config() -> dict:
    return yaml.safe_load((CONFIG / "texts.yaml").read_text(encoding="utf-8")) or {}


def _probe(cfg: dict) -> dict:
    return cfg.get("vorlagen_probe") or {}


def content_folder(cfg: dict) -> Path:
    """vorlagen_probe.content.folder, relativ zum Repo (Standard content/vorlagen)."""
    folder = (_probe(cfg).get("content") or {}).get("folder") or "content/vorlagen"
    return CONFIG.parent / folder


def _mask(cfg: dict) -> str:
    return str((_probe(cfg).get("names") or {}).get("mask") or "[Name]")


def finding_level(f: object, cfg: dict) -> str:
    """Freigabe: ai_contradiction und ai_new_fact fail, wenn das Urteil in blocking_kinds und
    lang (ohne: de) in blocking_languages steht, sonst warn; jede andere Regel levels.<Regel>,
    ohne Eintrag fail."""
    probe = _probe(cfg)
    check = f.get("check") if isinstance(f, dict) else None
    if check in AI_CHECKS:
        release = probe.get("release") or {}
        lang = f.get("lang") or "de"
        kinds = release.get("blocking_kinds") or []
        langs = release.get("blocking_languages") or []
        return "fail" if check[3:] in kinds and lang in langs else "warn"
    return str((probe.get("levels") or {}).get(check, "fail"))


def _findings(sentence: dict) -> list:
    out = sentence.get("findings")
    return out if isinstance(out, list) else []


def appears(sentence: object, cfg: dict) -> bool:
    """Ein Satz erscheint, wenn er ein Objekt mit texts ist, de, fr und it nicht leere Texte
    ohne die Marke sind und kein Befund nach der heutigen Konfiguration fail ist."""
    if not isinstance(sentence, dict) or not isinstance(sentence.get("texts"), dict):
        return False
    mask = _mask(cfg)
    for lang in LANGS:
        text = sentence["texts"].get(lang)
        if not isinstance(text, str) or not text.strip() or mask in text:
            return False
    return not any(finding_level(f, cfg) == "fail" for f in _findings(sentence))


def _text(value: object) -> object:
    """Datum aus YAML (date, datetime oder Text) als Text, wie es im Export steht."""
    return value.isoformat() if isinstance(value, dt.date) else value


def valid_day(value: object) -> bool:
    """Gültiges Datum genau in der Form JJJJ-MM-TT."""
    if not isinstance(value, str) or not DAY.fullmatch(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def debate_fields(entry: dict) -> dict:
    """Regel 7: council und date einer Debatte nur zusammen und nur gültig, sonst keines."""
    council, date = entry.get("council"), _text(entry.get("date"))
    if council in DEBATE_COUNCILS and valid_day(date):
        return {"council": council, "date": date}
    return {}


# Export aus der Datei ----------------------------------------------------------------------


def export_sentence(sentence: dict, cfg: dict) -> dict:
    """Regel 3: Texte ohne Leerraum am Rand, quotes aus der Datei, status warn bei einem Befund
    der Stufe warn, sonst ok."""
    texts = sentence["texts"]
    quotes = sentence.get("quotes") or []
    warn = any(finding_level(f, cfg) == "warn" for f in _findings(sentence))
    return {
        **{lang: texts[lang].strip() for lang in LANGS},
        "quotes": [{"text": q.get("text"), "source": q.get("source")} for q in quotes],
        "status": "warn" if warn else "ok",
    }


def _label(entry: object, cfg: dict) -> object:
    entry = entry if isinstance(entry, dict) else {}
    model = (cfg.get("models") or {}).get(entry.get("key")) or {}
    return model.get("label") or entry.get("model")


def _fedlex(kind: str, draft: object, item: object) -> dict | None:
    if not isinstance(item, dict) or not item.get("url"):
        return None
    return {
        "kind": kind,
        "draft": draft,
        "bbl": item.get("bbl"),
        "url": item.get("url"),
        "downloadedAt": _text(item.get("downloadedAt")),
    }


def expected_vorlagen(doc: dict, hash_: str, cfg: dict) -> dict | None:
    """businesses[<id>].vorlagen nach docs/texte.md, Export, Regeln 1 bis 8. None: das Feld
    fehlt (review.status nicht freigegeben, oder keine Vorlage mit erscheinendem Satz)."""
    release = _probe(cfg).get("release") or {}
    review = doc.get("review") or {}
    if review.get("status") not in (release.get("review_statuses") or []):
        return None
    drafts, shown_numbers = [], []
    for d in doc.get("drafts") or []:
        sentence = d.get("sentence")
        shown = export_sentence(sentence, cfg) if appears(sentence, cfg) else None
        articles = [
            {
                "key": a.get("key"),
                "heading": a.get("heading"),
                "votes": [{k: v.get(k) for k in VOTE_KEYS} for v in a.get("votes") or []],
                "bulletin": list(a.get("bulletin") or []),
                "sentence": export_sentence(a["sentence"], cfg),
            }
            for a in d.get("articles") or []
            if appears(a.get("sentence"), cfg)
        ]
        if shown is None and not articles:
            continue
        title = d.get("title") if isinstance(d.get("title"), dict) else {}
        drafts.append(
            {
                "number": d.get("number"),
                "title": {lang: title.get(lang) for lang in LANGS},
                "sentence": shown,
                "articles": articles,
            }
        )
        shown_numbers.append(d)
    if not drafts:
        return None
    gen = doc.get("generated") or {}
    writer = gen.get("writer") if isinstance(gen.get("writer"), dict) else {}
    sources = doc.get("sources") or {}
    business = sources.get("business") or {}
    fedlex = [_fedlex("botschaft", None, sources.get("botschaft"))]
    fedlex += [_fedlex("entwurf", d.get("number"), d.get("fedlex")) for d in shown_numbers]
    source = {
        "business": {
            "url": business.get("url"),
            "downloadedAt": _text(business.get("downloadedAt")),
        },
        "bulletin": [
            {
                "url": b.get("url"),
                "downloadedAt": _text(b.get("downloadedAt")),
                **debate_fields(b),
            }
            for b in sources.get("bulletin") or []
        ],
        "fedlex": [f for f in fedlex if f is not None],
    }
    return {
        "ai": True,
        "drafts": drafts,
        "review": {
            "status": review.get("status"),
            "date": _text(review.get("date")),
            "languages": list(review.get("languages") or []),
        },
        "generated": {
            "date": _text(gen.get("date")),
            "model": writer.get("model"),
            "label": _label(writer, cfg),
            "family": writer.get("family"),
            "checker": _label(gen.get("checker"), cfg),
            "configVersion": gen.get("configVersion"),
            "promptVersion": gen.get("promptVersion"),
        },
        "source": {"downloadedAt": latest_download(source), **source},
        "fileHash": hash_,
    }


def latest_download(source: dict) -> str | None:
    """Regel 7: das späteste Downloaddatum von Business, Bulletin und Fedlex, als Text."""
    dates = [(source.get("business") or {}).get("downloadedAt")]
    dates += [b.get("downloadedAt") for b in source.get("bulletin") or [] if isinstance(b, dict)]
    dates += [f.get("downloadedAt") for f in source.get("fedlex") or [] if isinstance(f, dict)]
    dates = [d for d in dates if isinstance(d, str) and d]
    return max(dates) if dates else None


# Zahlen lesen (docs/texte.md, «Zahlen lesen», Schritte 1 bis 4) -------------------------------

SEPARATORS = "’' \u00a0\u2000-\u200a\u202f"
NUMBER = re.compile(rf"(?<!\d)(?:\d{{1,3}}(?:[{SEPARATORS}]\d{{3}}(?!\d))+|\d+)(?:[.,]\d+)*")
DATE_FORM = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
WORD = re.compile(r"[^\W\d_]+")


def _numbers_cfg(cfg: dict) -> dict:
    return cfg.get("numbers") or {}


def _prepare(text: str, lang: str, cfg: dict) -> str:
    """Schritte 1 und 2: Namen mit Ziffern als Leerzeichen, Datum mit Monatsname als T.M.JJJJ."""
    ncfg = _numbers_cfg(cfg)
    for name in ncfg.get("names") or []:
        text = re.sub(rf"(?<![^\W_]){re.escape(str(name))}(?![^\W_])", " ", text, flags=re.I)
    months = [str(m) for m in (ncfg.get("months") or {}).get(lang) or []]
    if months:
        names = "|".join(re.escape(m) for m in months)
        pattern = re.compile(
            rf"(?<![\d.,])(\d{{1,2}})(?:\.|er|°|º)?\s+({names})\s+(\d{{4}})(?!\d)", re.I
        )

        def date(m: re.Match) -> str:
            day = int(m[1])
            if not 1 <= day <= 31:
                return m[0]
            month = [x.casefold() for x in months].index(m[2].casefold()) + 1
            return f"{day}.{month}.{m[3]}"

        text = pattern.sub(date, text)
    return text


def comparable_number(raw: str) -> str:
    """Vergleichsform: Trenner weg, Komma als Punkt, ohne führende Nullen vor dem ersten Punkt;
    Tag.Monat.Jahr mit Tag und Monat ohne führende Null."""
    value = re.sub(rf"[{SEPARATORS}]", "", raw).replace(",", ".")
    head, dot, rest = value.partition(".")
    value = (head.lstrip("0") or "0") + dot + rest
    m = DATE_FORM.fullmatch(value)
    if m and 1 <= int(m[1]) <= 31 and 1 <= int(m[2]) <= 12:
        value = f"{int(m[1])}.{int(m[2])}.{m[3]}"
    return value


def numbers(text: str, lang: str, cfg: dict) -> set[str]:
    """Zahlen eines Texts nach den Schritten 1 bis 3, in Vergleichsform."""
    return {comparable_number(m[0]) for m in NUMBER.finditer(_prepare(text, lang, cfg))}


def word_numbers(text: str, lang: str, cfg: dict) -> set[str]:
    """Schritt 4: Zahlen der Zahlwörter (numbers.words der Sprache), ohne Gross/klein."""
    words = (_numbers_cfg(cfg).get("words") or {}).get(lang) or {}
    lookup = {str(w).casefold(): str(n) for n, ws in words.items() for w in ws or []}
    return {lookup[w.casefold()] for w in WORD.findall(text) if w.casefold() in lookup}


def numbers_differ(de: str, other: str, lang: str, cfg: dict) -> str | None:
    """numbers_differ_between_languages der Kurzbeschriebe: A − B − W(Übersetzung) oder
    B − A − W(de) nicht leer. Rückgabe das Detail «nur de: […], nur <lang>: […]», sonst None."""
    a, b = numbers(de, "de", cfg), numbers(other, lang, cfg)
    only_de = a - b - word_numbers(other, lang, cfg)
    only_other = b - a - word_numbers(de, "de", cfg)
    if not only_de and not only_other:
        return None
    return f"nur de: {sorted(only_de)}, nur {lang}: {sorted(only_other)}"


# Französische Typografie (docs/texte.md, Übersetzung der Kurzbeschriebe) ---------------------

NARROW = "\u202f"
SPACE_RUN = "[ \u00a0\u202f]*"


def french_typography(text: str) -> str:
    """Leerraum zusammengefasst, dann U+202F nach «, vor », vor ; ! ? (nach einem Zeichen ausser
    Leerraum) und vor einem Doppelpunkt, auf den Leerraum oder das Textende folgt. Vorhandener
    Leerraum dort (Leerzeichen, U+00A0, U+202F) wird ersetzt."""
    text = " ".join(text.split())
    text = re.sub(rf"«{SPACE_RUN}", "«" + NARROW, text)
    text = re.sub(rf"{SPACE_RUN}»", NARROW + "»", text)
    text = re.sub(rf"(\S){SPACE_RUN}([;!?])", rf"\1{NARROW}\2", text)
    text = re.sub(rf"(\S){SPACE_RUN}:(?=\s|$)", rf"\1{NARROW}:", text)
    return text


# Prüfung ------------------------------------------------------------------------------------


class _Stored:
    """content/vorlagen/<id>.yaml: Hash der Bytes und Inhalt (None: Datei fehlt)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.exists = path.is_file()
        self.hash: str | None = None
        self.doc: object = None
        self.problem: str | None = None
        if self.exists:
            data = path.read_bytes()
            self.hash = file_hash(data)
            try:
                self.doc = parse_yaml(data.decode("utf-8"))
            except (UnicodeDecodeError, yaml.YAMLError) as e:
                self.problem = f"{type(e).__name__}"


def check_vorlagen(
    reports: dict[str, dict],
    findings: Findings,
    snapshots: dict | None = None,
    content: Path | None = None,
    cfg: dict | None = None,
    listed: set[int] | None = None,
) -> None:
    """Alle Berichte des Laufs. snapshots: geladene Rohdaten (Verifier.snapshots, Schlüssel
    (Rat, Session, Name)), für die Nummer jeder Abstimmung. listed: Geschäfte mit kind vorlagen in
    der Liste --withhold-texts (zweiter Lauf). content, cfg nur für Tests."""
    cfg = _text_config() if cfg is None else cfg
    folder = content_folder(cfg) if content is None else content
    files: dict[int, _Stored] = {}
    seen: set[tuple[int, str]] = set()
    index = _export_votes(reports)
    raw = _raw_votes(reports, snapshots or {})
    spans = _session_spans(reports)
    withheld = set(listed or ()) | _withheld_ids(reports)
    for rid in sorted(reports):
        rep = reports[rid]
        session = rep.get("kind", "session") == "session"
        for key, b in sorted((rep.get("businesses") or {}).items()):
            if not isinstance(b, dict):
                continue
            base = f"{rid}: businesses[{b.get('number') or key}]"
            where = f"{base}.vorlagen"
            if not session:
                for field in ("vorlagen", WITHHELD_FIELD):
                    if field in b:
                        findings.error(
                            "P4",
                            "vorlagen_scope",
                            f"{base}.{field}",
                            "Kurzbeschriebe zu Vorlagen und ihr Vermerk nur in Bilanzen der "
                            "Sessionen, nicht in Legislatur- oder Sachbereichsberichten",
                            expected="fehlt",
                            actual=rep.get("kind"),
                        )
                continue
            if WITHHELD_FIELD in b:
                check_withheld_form(b, f"{base}.{WITHHELD_FIELD}", findings)
            bid = _business_id(key, b)
            if bid is None:
                continue
            # Ziel nur mit eindeutiger ID (Schlüssel gleich id), sonst bleibt jeder Befund hart
            tgt = target(bid) if business_id(key, b) == bid else None
            if bid not in files:
                files[bid] = _Stored(folder / f"{bid}.yaml")
                if files[bid].exists:
                    check_file(files[bid], findings, cfg, tgt, bid in withheld)
            stored = files[bid]
            if "vorlagen" not in b:
                if bid not in withheld:
                    _check_absent(stored, where, findings, cfg)
                continue
            value = b["vorlagen"]
            if not isinstance(value, dict):
                findings.error("P4", "vorlagen_form", where, "Kein Objekt", expected="object",
                               actual=type(value).__name__, target=tgt)  # fmt: skip
                continue
            # Derselbe Eintrag steht in jedem Sessionsbericht mit dem Geschäft: einmal prüfen
            seen_key = (bid, json.dumps(value, sort_keys=True, ensure_ascii=False))
            if seen_key in seen:
                continue
            seen.add(seen_key)
            _check_export(value, stored, where, findings, cfg, tgt)
            _check_votes(value, bid, where, findings, index, raw, tgt)
            _check_debate_days(value, bid, where, findings, index, spans)


def _business_id(key: object, b: dict) -> int | None:
    try:
        bid = int(b.get("id") or key)
    except (TypeError, ValueError):
        return None
    return bid if bid > 0 else None


def _withheld_ids(reports: dict[str, dict]) -> set[int]:
    """Geschäfte mit Vermerk vorlagenWithheldByChecks in einer Bilanz einer Session."""
    out = set()
    for rep in reports.values():
        if rep.get("kind", "session") != "session":
            continue
        for key, b in (rep.get("businesses") or {}).items():
            if isinstance(b, dict) and WITHHELD_FIELD in b:
                bid = _business_id(key, b)
                if bid is not None:
                    out.add(bid)
    return out


def withheld_form(value: object) -> list[tuple[str, object, object]]:
    """Form des Vermerks: nicht leere Liste von Codes (FINDING_CODE), alphabetisch, ohne
    Wiederholung. Ergebnis (Meldung, erwartet, im Export) je Befund."""
    ok = (
        isinstance(value, list)
        and value
        and all(isinstance(c, str) and FINDING_CODE.fullmatch(c) for c in value)
    )
    if not ok:
        return [("Keine nicht leere Liste von Codes (a-z, 0-9, _, mit Buchstaben am Anfang, "
                 "höchstens 64 Zeichen)", "[Codes]", value)]  # fmt: skip
    if value != sorted(set(value)):
        return [("Codes nicht alphabetisch oder doppelt", sorted(set(value)), value)]
    return []


def check_withheld_form(b: dict, where: str, findings: Findings) -> None:
    """Vermerk vorlagenWithheldByChecks: Form, und das Geschäft hat kein vorlagen."""
    for message, expected, actual in withheld_form(b.get(WITHHELD_FIELD)):
        findings.error("P4", "vorlagen_withheld_by_checks", where, message, expected=expected,
                       actual=actual)  # fmt: skip
    if "vorlagen" in b:
        value = b.get("vorlagen")
        drafts = value.get("drafts") if isinstance(value, dict) else None
        count = len(drafts) if isinstance(drafts, list) else 0
        findings.error("P4", "vorlagen_withheld_by_checks", where,
                       "Von checks zurückgehalten vermerkt, das Geschäft hat trotzdem vorlagen",
                       expected="kein vorlagen", actual=f"{count} Vorlagen")  # fmt: skip


def _check_absent(stored: _Stored, where: str, findings: Findings, cfg: dict) -> None:
    """Datei da, aber kein Feld: Fehler wäre falsch, wenn die Datei neuer ist als der Export
    (ohne fileHash ist das nicht zu entscheiden). Darum eine Warnung."""
    if not stored.exists or not isinstance(stored.doc, dict):
        return
    try:
        expected = expected_vorlagen(stored.doc, stored.hash or "", cfg)
    except (TypeError, KeyError, AttributeError, ValueError):
        return  # Form meldet check_file
    if expected is not None:
        findings.warning(
            "P4",
            "vorlagen_missing",
            where,
            "content/vorlagen hat erscheinende Sätze, der Export kein Feld vorlagen "
            "(Datei neuer als der Export?)",
            expected=f"{len(expected['drafts'])} Vorlagen",
            actual="fehlt",
        )


def _check_export(
    value: dict,
    stored: _Stored,
    where: str,
    findings: Findings,
    cfg: dict,
    tgt: TextTarget | None,
) -> None:
    exported = value.get("fileHash")
    if not (isinstance(exported, str) and FILE_HASH.fullmatch(exported)):
        findings.error(
            "P4",
            "vorlagen_file_hash",
            f"{where}.fileHash",
            "fileHash fehlt oder nicht in der Form der Doku (die ersten 12 Hex-Zeichen, klein, "
            "des SHA-256 der Datei)",
            expected="12 Zeichen 0-9a-f",
            actual=exported,
            target=tgt,
        )
    full = (
        stored.exists
        and exported == stored.hash
        and isinstance(stored.doc, dict)
        and stored.problem is None
    )
    if full:
        out = _Out(findings, where, tgt)
        try:
            expected = expected_vorlagen(stored.doc, stored.hash, cfg)
        except (TypeError, KeyError, AttributeError, ValueError) as e:
            out.error("vorlagen_file_mismatch", "", "Datei nicht nachrechenbar (Form)",
                      expected="Form nach docs/texte.md, Ablage",
                      actual=f"{type(e).__name__}: {e}"[:200])  # fmt: skip
            return
        if expected is None:
            out.error(
                "vorlagen_file_mismatch",
                "",
                "Feld im Export, nach content/vorlagen erscheint nichts (review.status nicht in "
                "release.review_statuses oder kein Satz frei)",
                expected="fehlt",
                actual=f"{len(value.get('drafts') or [])} Vorlagen",
            )
        items: list = []
        if expected is not None:
            diff(expected, value, "", items, set())
        for path, message, exp, act in items:
            message = f"Export gibt content/vorlagen nicht wieder: {message}"
            out.error("vorlagen_file_mismatch", path, message, exp, act)
        out.close()
    elif exported is not None:
        findings.info(
            "P4",
            "vorlagen_file_not_compared",
            f"{where}.fileHash",
            "Nicht mit content/vorlagen verglichen: "
            + ("Datei fehlt" if not stored.exists else "Datei neuer als der Export oder unlesbar"),
            expected=stored.hash,
            actual=exported,
        )
    _check_export_alone(value, where, findings, cfg, tgt)


def _debates(value: dict) -> list:
    source = value.get("source")
    out = source.get("bulletin") if isinstance(source, dict) else None
    return out if isinstance(out, list) else []


def _sentences(value: dict):
    """(Ort, Satz) jedes Satzes im Export."""
    for i, d in enumerate(value.get("drafts") or []):
        if not isinstance(d, dict):
            continue
        if d.get("sentence") is not None:
            yield f"drafts[{i}].sentence", d.get("sentence")
        for j, a in enumerate(d.get("articles") or []):
            if isinstance(a, dict):
                yield f"drafts[{i}].articles[{j}].sentence", a.get("sentence")


def _check_export_alone(
    value: dict, where: str, findings: Findings, cfg: dict, tgt: TextTarget | None
) -> None:
    """Was der Export ohne Datei erfüllen muss: Kennzeichnung, Freigabe, Sätze, Quellen."""
    out = _Out(findings, where, tgt)
    if value.get("ai") is not True:
        out.error("vorlagen_label", "ai", "Sätze eines Sprachmodells nicht gekennzeichnet",
                  True, value.get("ai"))  # fmt: skip
    statuses = (_probe(cfg).get("release") or {}).get("review_statuses") or []
    review = value.get("review") if isinstance(value.get("review"), dict) else {}
    if review.get("status") not in statuses:
        out.error("vorlagen_review", "review.status",
                  "Datei mit diesem Status erscheint nicht (release.review_statuses)",
                  list(statuses), review.get("status"))  # fmt: skip
    languages = review.get("languages")
    if not isinstance(languages, list) or not set(languages) <= set(LANGS):
        out.error("vorlagen_review", "review.languages", "Unbekannte Sprache", list(LANGS),
                  languages)  # fmt: skip
    if not value.get("drafts"):
        out.error("vorlagen_form", "drafts", "Feld ohne Vorlage (fehlt dann ganz)",
                  "mindestens eine Vorlage", value.get("drafts"))  # fmt: skip
    source = value.get("source") if isinstance(value.get("source"), dict) else {}
    latest = latest_download(source)
    if source.get("downloadedAt") != latest:
        out.error("vorlagen_source", "source.downloadedAt",
                  "Nicht das späteste Downloaddatum von Business, Bulletin und Fedlex",
                  latest, source.get("downloadedAt"))  # fmt: skip
    for i, b in enumerate(_debates(value)):
        if not isinstance(b, dict) or not {"council", "date"} & set(b):
            continue
        if b.get("council") not in DEBATE_COUNCILS or not valid_day(b.get("date")):
            out.error("vorlagen_source", f"source.bulletin[{i}]",
                      "Rat und Tag der Debatte nur zusammen und nur gültig, sonst fehlen beide",
                      f"council aus {list(DEBATE_COUNCILS)} und date JJJJ-MM-TT, oder keines",
                      {k: b[k] for k in ("council", "date") if k in b})  # fmt: skip
    mask = _mask(cfg)
    for path, s in _sentences(value):
        if not isinstance(s, dict):
            out.error("vorlagen_form", path, "Satz ist kein Objekt", "object", s)
            continue
        if s.get("status") not in SENTENCE_STATUSES:
            out.error("vorlagen_sentence", f"{path}.status", "Status eines erschienenen Satzes",
                      list(SENTENCE_STATUSES), s.get("status"))  # fmt: skip
        for lang in LANGS:
            text = s.get(lang)
            if not isinstance(text, str) or not text.strip():
                out.error("vorlagen_sentence", f"{path}.{lang}", "Satz fehlt in einer Sprache",
                          "Satz mit Text", text)  # fmt: skip
            elif mask in text:
                out.error("vorlagen_name_mask", f"{path}.{lang}", "Marke im Satz",
                          f"kein {mask}", "Marke")  # fmt: skip
            elif text != text.strip():
                out.error("vorlagen_sentence", f"{path}.{lang}", "Leerraum am Rand",
                          text.strip(), text)  # fmt: skip
        for k, q in enumerate(s.get("quotes") or []):
            if isinstance(q, dict) and mask in str(q.get("text") or ""):
                out.error("vorlagen_name_mask", f"{path}.quotes[{k}]", "Marke im Belegzitat",
                          f"kein {mask}", "Marke")  # fmt: skip
        de = s.get("de")
        if not isinstance(de, str):
            continue
        for lang in TRANSLATIONS:
            other = s.get(lang)
            if not isinstance(other, str):
                continue
            detail = numbers_differ(de, other, lang, cfg)
            if detail is not None:
                out.error(
                    "vorlagen_numbers_differ",
                    f"{path}.{lang}",
                    "Zahlen anders als im deutschen Satz (numbers_differ_between_languages, "
                    "fail): Satz dürfte nicht erscheinen",
                    "dieselben Zahlen",
                    detail,
                )
        fr = s.get("fr")
        if isinstance(fr, str) and french_typography(fr) != fr:
            findings.warning(
                "P4",
                "vorlagen_typography",
                f"{where}: {path}.fr",
                "Französische Typografie: U+202F nach «, vor », ; ! ? und vor einem Doppelpunkt",
                expected=french_typography(fr).replace(NARROW, "\\u202f"),
                actual=fr.replace(NARROW, "\\u202f"),
            )
    out.close()


# Abstimmungen ---------------------------------------------------------------------------------


def _export_votes(reports: dict[str, dict]) -> dict[tuple[str, int], dict[str, object]]:
    """(Rat klein, Session) -> Abstimmungs-ID -> businessId, aus den Sessionsberichten."""
    out: dict[tuple[str, int], dict[str, object]] = {}
    for rid, rep in reports.items():
        if rep.get("kind", "session") != "session" or "-" not in str(rid):
            continue
        council, _, sid = str(rid).partition("-")
        if not sid.isdigit():
            continue
        votes = {
            str(v.get("id")): v.get("businessId")
            for v in rep.get("votes") or []
            if isinstance(v, dict)
        }
        out[(council.lower(), int(sid))] = votes
    return out


def _raw_votes(reports: dict[str, dict], snapshots: dict) -> dict[tuple[str, int], list]:
    """(Rat klein, Session) -> Abstimmungen des Snapshots: der des Berichts, wenn er im Lauf
    ist, sonst der letzte Name."""
    named = {}
    for rid, rep in reports.items():
        if rep.get("kind", "session") == "session" and "-" in str(rid):
            council, _, sid = str(rid).partition("-")
            if sid.isdigit():
                named[(council.lower(), int(sid))] = (rep.get("source") or {}).get("snapshot")
    by_key: dict[tuple[str, int], list] = {}
    for (_, sid, name), snap in sorted(snapshots.items(), key=lambda x: (x[0][1], str(x[0][2]))):
        key = (str(snap.council).lower(), int(sid))
        if named.get(key) in (None, name) or key not in by_key:
            by_key[key] = snap.votes
    return by_key


def _check_votes(
    value: dict,
    bid: int,
    where: str,
    findings: Findings,
    index: dict[tuple[str, int], dict[str, object]],
    raw: dict[tuple[str, int], list],
    tgt: TextTarget | None = None,
) -> None:
    councils = council_slugs()
    out = _Out(findings, where, tgt)
    unchecked = 0
    for i, d in enumerate(value.get("drafts") or []):
        for j, a in enumerate((d or {}).get("articles") or []):
            for k, ref in enumerate((a or {}).get("votes") or []):
                path = f"drafts[{i}].articles[{j}].votes[{k}]"
                if not isinstance(ref, dict):
                    continue
                council, session = ref.get("council"), ref.get("session")
                vote_id, number = ref.get("voteId"), ref.get("voteNumber")
                if (
                    council not in councils
                    or not isinstance(session, int)
                    or not isinstance(number, int)
                ):
                    out.error("vorlagen_vote", path, "Rat, Session oder Nummer ungültig",
                              f"Rat aus {councils}, Session und voteNumber als Zahl",
                              f"{council}, {session}, {number}")  # fmt: skip
                    continue
                key = (council, session)
                checked = False
                if key in index and vote_id is not None:
                    checked = True
                    votes = index[key]
                    rid = f"{council}-{session}"
                    if str(vote_id) not in votes:
                        out.error("vorlagen_vote", path,
                                  f"Abstimmung nicht im Bericht {rid}",
                                  f"Abstimmung des Geschäfts {bid} in {rid}",
                                  vote_id)  # fmt: skip
                    elif votes[str(vote_id)] != bid:
                        out.error("vorlagen_vote", path,
                                  f"Abstimmung gehört im Bericht {rid} zu einem anderen Geschäft",
                                  bid, votes[str(vote_id)])  # fmt: skip
                if key in raw:
                    checked = True
                    _check_raw_vote(raw[key], ref, bid, f"{where}: {path}", findings, tgt)
                unchecked += not checked
    out.close()
    if unchecked:
        findings.info(
            "P4",
            "vorlagen_vote_unchecked",
            where,
            f"{unchecked} Abstimmungen ohne Bericht und ohne Rohdaten ihrer Session im Lauf: "
            "nicht geprüft",
            expected="Bericht oder Snapshot der Session",
            actual=unchecked,
        )


def _session_spans(reports: dict[str, dict]) -> dict[tuple[str, int], tuple[str, str]]:
    """(Rat klein, Session) -> erster und letzter Tag der Session (start, end des Berichts)."""
    out = {}
    for rid, rep in reports.items():
        council, _, sid = str(rid).partition("-")
        if rep.get("kind", "session") != "session" or not sid.isdigit():
            continue
        first, last = str(rep.get("start") or "")[:10], str(rep.get("end") or "")[:10]
        if valid_day(first) and valid_day(last):
            out[(council.lower(), int(sid))] = (first, last)
    return out


def _check_debate_days(
    value: dict,
    bid: int,
    where: str,
    findings: Findings,
    index: dict[tuple[str, int], dict[str, object]],
    spans: dict[tuple[str, int], tuple[str, str]],
) -> None:
    """Plausibilität, nur Warnung: Der Tag einer Debatte liegt in einer Session, in der dieser
    Rat zum Geschäft abgestimmt hat (Referenzen der Artikel und Abstimmungen der Berichte).
    Ist der Zeitraum einer dieser Sessionen im Lauf unbekannt (kein Bericht), ist ein Tag
    ausserhalb der bekannten nicht entscheidbar und wird nicht gemeldet."""
    sessions = {key for key, votes in index.items() if bid in votes.values()}
    for d in value.get("drafts") or []:
        for a in (d or {}).get("articles") or []:
            for ref in (a or {}).get("votes") or []:
                if isinstance(ref, dict) and isinstance(ref.get("session"), int):
                    sessions.add((str(ref.get("council")), ref["session"]))
    for i, b in enumerate(_debates(value)):
        fields = debate_fields(b) if isinstance(b, dict) else {}
        if not fields:
            continue
        council, day = fields["council"], fields["date"]
        own = sorted(key for key in sessions if key[0] == council)
        if not own or any(key not in spans for key in own):
            continue
        if not any(spans[key][0] <= day <= spans[key][1] for key in own):
            findings.warning(
                "P4",
                "vorlagen_debate_day",
                f"{where}: source.bulletin[{i}].date",
                "Tag der Debatte in keiner Session, in der dieser Rat zum Geschäft abstimmte",
                expected=", ".join(
                    f"{c}-{s} ({spans[(c, s)][0]} bis {spans[(c, s)][1]})" for c, s in own
                ),
                actual=f"{council} {day}",
            )


def _check_raw_vote(
    votes: list,
    ref: dict,
    bid: int,
    where: str,
    findings: Findings,
    tgt: TextTarget | None = None,
) -> None:
    """Mit Rohdaten: Abstimmung voteId (ohne voteId: die mit voteNumber) im Snapshot, mit
    vote.number = voteNumber und dem Geschäft."""
    vote_id, number = ref.get("voteId"), ref.get("voteNumber")
    if vote_id is not None:
        found = [v for v in votes if v.id == str(vote_id)]
    else:
        found = [v for v in votes if v.number == number and v.business_id == bid]
    if len(found) != 1:
        findings.error(
            "P1",
            "vorlagen_vote_raw",
            where,
            "Abstimmung nicht eindeutig in den Rohdaten der Session",
            expected=f"genau eine Abstimmung {vote_id if vote_id is not None else number}",
            actual=len(found),
            target=tgt,
        )
        return
    v = found[0]
    if v.number != number:
        findings.error("P1", "vorlagen_vote_raw", where,
                       "voteNumber ist nicht vote.number der Rohdaten",
                       expected=v.number, actual=number, target=tgt)  # fmt: skip
    if v.business_id != bid:
        findings.error("P1", "vorlagen_vote_raw", where,
                       "Abstimmung gehört in den Rohdaten zu einem anderen Geschäft",
                       expected=bid, actual=v.business_id, target=tgt)  # fmt: skip


# Datei ----------------------------------------------------------------------------------------


def file_problems(doc: object, name: str, cfg: dict) -> list[tuple[str, str, object, object]]:
    """Form und Status von content/vorlagen/<id>.yaml nach docs/texte.md, Ablage:
    (Ort, Befund, erwartet, in der Datei)."""
    out: list[tuple[str, str, object, object]] = []
    if not isinstance(doc, dict):
        return [("", "Datei ist kein Objekt", "object", type(doc).__name__)]
    stem = Path(name).stem
    if str(doc.get("id")) != stem:
        out.append(("id", "id passt nicht zum Dateinamen", stem, doc.get("id")))
    present = [k for k in doc if k in FILE_KEYS]
    missing = [k for k in FILE_KEYS if k not in doc]
    if missing:
        out.append(("", "Schlüssel fehlen", list(FILE_KEYS), missing))
    elif present != list(FILE_KEYS):
        out.append(("", "Folge der Schlüssel", list(FILE_KEYS), present))
    review = doc.get("review")
    status = review.get("status") if isinstance(review, dict) else None
    if status not in FILE_REVIEW_STATUSES:
        out.append(("review.status", "Unbekannter Review-Status", list(FILE_REVIEW_STATUSES),
                    status))  # fmt: skip
    drafts = doc.get("drafts")
    if not isinstance(drafts, list):
        out.append(("drafts", "Keine Liste", "array", type(drafts).__name__))
        return out
    mask = _mask(cfg)
    for i, d in enumerate(drafts):
        if not isinstance(d, dict):
            out.append((f"drafts[{i}]", "Kein Objekt", "object", type(d).__name__))
            continue
        places = [(f"drafts[{i}].sentence", d.get("sentence"), True)]
        articles = d.get("articles")
        if not isinstance(articles, list):
            out.append((f"drafts[{i}].articles", "Keine Liste", "array",
                        type(articles).__name__))  # fmt: skip
            articles = []
        for j, a in enumerate(articles):
            if not isinstance(a, dict):
                out.append((f"drafts[{i}].articles[{j}]", "Kein Objekt", "object",
                            type(a).__name__))  # fmt: skip
                continue
            places.append((f"drafts[{i}].articles[{j}].sentence", a.get("sentence"), False))
            for k, v in enumerate(a.get("votes") or []):
                keys = list(v) if isinstance(v, dict) else None
                if keys is None or sorted(keys) != sorted(VOTE_KEYS):
                    out.append((f"drafts[{i}].articles[{j}].votes[{k}]",
                                "Abstimmung nicht genau mit council, session, voteNumber, voteId",
                                list(VOTE_KEYS), keys))  # fmt: skip
        for path, s, nullable in places:
            if s is None and nullable:
                continue
            if not isinstance(s, dict):
                out.append((path, "Satz ist kein Objekt", "object", type(s).__name__))
                continue
            levels = [f.get("level") if isinstance(f, dict) else None for f in _findings(s)]
            if not set(levels) <= set(LEVELS):
                out.append((f"{path}.findings", "Unbekannte Stufe", list(LEVELS), levels))
                continue
            highest = max(levels, key=LEVELS.index, default="ok")
            if s.get("status") != highest:
                out.append((f"{path}.status",
                            "Status nicht die höchste gespeicherte Stufe der Befunde",
                            highest, s.get("status")))  # fmt: skip
            # Marke: erscheint ein Satz nach der Freigabe, darf auch kein Zitat sie tragen
            if appears(s, cfg):
                for k, q in enumerate(s.get("quotes") or []):
                    if isinstance(q, dict) and mask in str(q.get("text") or ""):
                        out.append((f"{path}.quotes[{k}]",
                                    "Marke im Zitat eines Satzes, der erscheint (name_mask fehlt)",
                                    f"kein {mask}", "Marke"))  # fmt: skip
            texts = s.get("texts") if isinstance(s.get("texts"), dict) else {}
            if any(mask in str(texts.get(lang) or "") for lang in LANGS) and not any(
                isinstance(f, dict) and f.get("check") == "name_mask" for f in _findings(s)
            ):
                out.append((path, "Marke im Satz ohne Befund name_mask", "name_mask",
                            "kein Befund"))  # fmt: skip
            if appears(s, cfg):
                out += _sentence_rules(s, path, cfg)
    return out


def _sentence_rules(s: dict, path: str, cfg: dict) -> list[tuple[str, str, object, object]]:
    """Regeln der Übersetzung, die checks nachrechnet, an einem Satz, der erscheint: gleiche
    Zahlen wie de (sonst fehlt der Befund fail) und Typografie in fr."""
    out = []
    texts = s["texts"]
    for lang in TRANSLATIONS:
        detail = numbers_differ(texts["de"], texts[lang], lang, cfg)
        if detail is not None:
            out.append((f"{path}.texts.{lang}",
                        "Zahlen anders als de, aber kein Befund numbers_differ_between_languages",
                        "dieselben Zahlen", detail))  # fmt: skip
    return out


def check_file(
    stored: _Stored,
    findings: Findings,
    cfg: dict,
    tgt: TextTarget | None = None,
    withheld: bool = False,
) -> None:
    """Form der Datei. Fehler mit Ziel tgt; für ein zurückgehaltenes Geschäft (withheld) nur
    Warnungen, weil die Datei die Seite nicht erreicht (sonst bliebe der zweite Lauf rot)."""
    where = f"content/vorlagen/{stored.path.name}"
    severity = "warning" if withheld else "error"
    note = " (zurückgehalten, erreicht die Seite nicht)" if withheld else ""
    kw = {} if withheld else {"target": tgt}

    def emit(loc: str, message: str, expected: object, actual: object) -> None:
        findings.add("P4", severity, "vorlagen_file_form", loc, message + note,
                     expected=expected, actual=actual, **kw)  # fmt: skip

    if stored.problem is not None:
        emit(where, "Datei nicht lesbar", "YAML in UTF-8", stored.problem)
        return
    problems = file_problems(stored.doc, stored.path.name, cfg)
    for path, message, expected, actual in problems[:20]:
        emit(f"{where}: {path}" if path else where, message, expected, actual)
    if len(problems) > 20:
        emit(where, f"{len(problems) - 20} weitere", 0, len(problems))
