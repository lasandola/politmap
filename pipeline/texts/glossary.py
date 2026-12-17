"""Begriffsliste mit amtlichen Übersetzungen (docs/texte.md, Begriffsliste).

Ohne Netz und ohne Sprachmodell: Die Rohdaten nennen pro Sprache die amtlichen Namen und
Abkürzungen von Geschäftstyp, Antrag des Bundesrats, Kommissionen, Räten, Departementen,
Ämtern und Urheberschaft (source.official_terms). Gleiche Schlüssel in de, fr und it ergeben
einen Eintrag, über alle Geschäfte der geladenen Snapshots. Dazu kommen die Einträge aus
config/glossary.yaml. Ein Geschäft bekommt nur Einträge, die zu ihm gehören (for_source).
Die Rohdaten bleiben unverändert.

Bundesstellen (seit config/glossary.yaml 0.2.0, Entscheide der Redaktion vom 17.12.2026, K40
und K41): Einträge mit Merkmal kind, aus entries (Stellen aus amtlichen Texten) und aus offices
(Merkmale für Stellen aus den Feldern der Rohdaten, deren Namen aus den Rohdaten kommen). Im
Eintrag stehen die Merkmale als kind, former (Schlüssel des Nachfolgers), abbreviationAsName
und ambiguousAbbreviation (Sprachen), so auch unter generated.glossary.
"""

import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

import yaml

from ..paths import CONFIG
from .source import BusinessSource, normalize

GLOSSARY = CONFIG / "glossary.yaml"
CONFIG_FIELD = "config/glossary.yaml"
# Reihenfolge der Einträge pro Geschäft: nach Feld, dann nach deutschem Namen
FIELD_ORDER = (
    "type",
    "subType",
    "response.proposal",
    "authors.canton",
    "authors.organ",
    "drafts.competentOrgans.organ",
    "organ.council",
    "drafts.competentAuthorities.authority",
    "drafts.competentOffices.office",
    CONFIG_FIELD,
)


@lru_cache
def load_config(path: Path = GLOSSARY) -> dict:
    """config/glossary.yaml (Version, Schwelle für Abkürzungen, eigene Einträge)."""
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def version(cfg: dict | None = None) -> str:
    return str((cfg or load_config()).get("version", ""))


def min_abbreviation_chars(cfg: dict | None = None) -> int:
    return int(((cfg or load_config()).get("match") or {}).get("min_abbreviation_chars") or 0)


# Merkmale einer Bundesstelle: Schlüssel in config/glossary.yaml -> Schlüssel im Eintrag
OFFICE_KEYS = (
    ("kind", "kind"),
    ("former", "former"),
    ("abbreviation_as_name", "abbreviationAsName"),
    ("ambiguous_abbreviation", "ambiguousAbbreviation"),
)


def _term(raw: dict | None) -> dict | None:
    """Begriff aus der Datei: Name (Leerraum zusammengefasst) und Abkürzung, falls angegeben."""
    term = raw or {}
    name = " ".join(str(term.get("name") or "").split())
    if not name:
        return None
    out = {"name": name}
    if abbr := " ".join(str(term.get("abbreviation") or "").split()):
        out["abbreviation"] = abbr
    return out


def office_traits(item: dict) -> dict:
    """Merkmale einer Bundesstelle aus einem Eintrag der Datei (entries oder offices), leer
    ohne kind. former als Text, abbreviationAsName nur wenn wahr, ambiguousAbbreviation als
    Liste der Sprachen (nur wenn nicht leer)."""
    if not item.get("kind"):
        return {}
    out: dict = {"kind": str(item["kind"])}
    if item.get("former"):
        out["former"] = str(item["former"])
    if item.get("abbreviation_as_name"):
        out["abbreviationAsName"] = True
    if langs := [str(x) for x in item.get("ambiguous_abbreviation") or []]:
        out["ambiguousAbbreviation"] = langs
    return out


def config_entries(cfg: dict, langs: list[str]) -> list[dict]:
    """Einträge aus config/glossary.yaml (entries), nur mit Namen in allen Sprachen, mit den
    Merkmalen einer Bundesstelle (office_traits)."""
    out = []
    for e in cfg.get("entries") or []:
        entry = {"field": CONFIG_FIELD, "key": str(e["key"]), "version": version(cfg)}
        for lang in langs:
            term = _term(e.get(lang))
            if term is None:
                break
            entry[lang] = term
        else:
            out.append(entry | office_traits(e))
    return out


def apply_offices(entries: list[dict], cfg: dict, langs: list[str]) -> list[dict]:
    """Bundesstellen aus den Feldern der Rohdaten (offices in config/glossary.yaml): Ein
    Eintrag mit demselben Feld und Schlüssel bekommt die Merkmale (office_traits); legt die
    Datei für eine Sprache Name und Kürzel fest, gilt dieser Begriff statt der Rohdaten, und
    fromConfig nennt diese Sprachen. Die übrigen Einträge bleiben unverändert."""
    offices = {(str(o["field"]), str(o["key"])): o for o in cfg.get("offices") or []}
    out = []
    for e in entries:
        item = offices.get((e["field"], e["key"]))
        if item is None:
            out.append(e)
            continue
        e = dict(e) | office_traits(item)
        fixed = [lang for lang in langs if _term(item.get(lang)) is not None]
        for lang in fixed:
            e[lang] = _term(item.get(lang))
        if fixed:
            e["fromConfig"] = fixed
            e["version"] = version(cfg)
        out.append(e)
    return out


def merge(
    businesses: Iterable[tuple[int, str, dict[str, dict[tuple[str, str], dict]]]],
    langs: list[str],
) -> dict[tuple[str, str], dict]:
    """Einträge über alle Geschäfte: (Feld, Schlüssel) mit Namen in jeder Sprache.

    businesses: (ID, Downloaddatum, Begriffe pro Sprache). Nennen Geschäfte denselben
    Schlüssel verschieden, gilt das Geschäft mit dem neusten Abruf, bei Gleichstand die
    höhere ID (deterministisch)."""
    best: dict[tuple[str, str], tuple[tuple[str, int], dict]] = {}
    for bid, stamp, terms in businesses:
        keys = set().union(*(set(terms.get(lang, {})) for lang in langs)) if langs else set()
        for key in keys:
            if not all(key in terms.get(lang, {}) for lang in langs):
                continue
            rank = (stamp or "", bid)
            if key in best and best[key][0] >= rank:
                continue
            entry = {"field": key[0], "key": key[1], "business": bid}
            entry |= {lang: dict(terms[lang][key]) for lang in langs}
            best[key] = (rank, entry)
    return {k: v[1] for k, v in sorted(best.items())}


def _forms(term: dict, base: bool, min_abbr: int) -> list[tuple[str, bool]]:
    """Suchformen eines Begriffs: Name, Name ohne Klammer am Ende («… (EFD)»), Abkürzung.
    In der Ausgangssprache (base) zählt eine Abkürzung erst ab min_abbr Zeichen."""
    name = term.get("name") or ""
    forms = [(name, False)] if name else []
    if m := re.fullmatch(r"(.+?)\s*\([^()]*\)", name):
        forms.append((m.group(1), False))
    abbr = term.get("abbreviation")
    if abbr and (not base or len(abbr) >= min_abbr):
        forms.append((abbr, True))
    return forms


# Gebeugte Adjektive in deutschen Namen: «Eidgenössisches», «Eidgenössische»,
# «Schweizerischer» … (Stamm auf «isch» und eine dieser Endungen)
_ADJECTIVE = re.compile(r"(.+isch)(?:e|es|er|en|em)")


def _word_pattern(word: str, last: bool) -> str:
    """Muster eines Worts eines deutschen Namens (seit config/glossary.yaml 0.2.0): Ein Wort,
    das gross beginnt, und das letzte Wort, beide mit Buchstabe am Ende, dürfen gebeugt
    stehen. Endet es auf «isch» mit e, es, er, en oder em, steht der Stamm mit einer dieser
    Endungen («des Eidgenössischen Departements»), sonst das Wort mit s, es, n oder en dahinter
    («des Bundesamts für Gesundheit»). Endet das letzte Wort auf «er», steht es
    auch schwach gebeugt, mit e oder en statt er («des Eidgenössischen Datenschutz- und
    Öffentlichkeitsbeauftragten»). Übrige Wörter genau so («für», «des»)."""
    if not word[-1].isalpha() or not (word[0].isupper() or last):
        return re.escape(word)
    if m := _ADJECTIVE.fullmatch(word):
        return re.escape(m.group(1)) + "(?:e|es|er|en|em)"
    if last and len(word) > 2 and word.endswith("er"):
        return f"(?:{re.escape(word)}(?:e?s|e?n)?|{re.escape(word[:-2])}en?)"
    return re.escape(word) + "(?:e?s|e?n)?"


@lru_cache(maxsize=8192)
def _form_regex(form: str, base: bool, is_abbr: bool) -> re.Pattern:
    """Suchmuster einer Form (schon vereinheitlicht): ganze Wörter, Abkürzungen genau, Namen
    ohne Gross-/Kleinschreibung, in der Ausgangssprache gebeugt (_word_pattern)."""
    if is_abbr:
        return re.compile(rf"(?<!\w){re.escape(form)}(?!\w)")
    if base:
        words = form.split(" ")
        body = " ".join(_word_pattern(w, i == len(words) - 1) for i, w in enumerate(words))
    else:
        body = re.escape(form)
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def find(
    text: str, term: dict, base: bool, min_abbr: int, abbreviation: bool = True
) -> list[tuple[int, int, bool]]:
    """Stellen des Begriffs im vereinheitlichten Text (source.normalize): (Anfang, Ende, ist
    Abkürzung), nach Anfang geordnet. Regeln wie mentions; abbreviation False: ohne Abkürzung
    (mehrdeutige Kürzel, ambiguousAbbreviation)."""
    plain = normalize(text or "")
    spans = set()
    for form, is_abbr in _forms(term, base, min_abbr):
        if is_abbr and not abbreviation:
            continue
        f = normalize(form)
        if not f:
            continue
        spans |= {
            (m.start(), m.end(), is_abbr) for m in _form_regex(f, base, is_abbr).finditer(plain)
        }
    return sorted(spans)


def mentions(text: str, term: dict, base: bool, min_abbr: int, abbreviation: bool = True) -> bool:
    """Kommt der Begriff im Text vor? Ganze Wörter nach der Vereinheitlichung der Zitate
    (source.normalize). Namen ohne Gross-/Kleinschreibung, Abkürzungen genau. In der
    Ausgangssprache (base, Deutsch) darf ein Name gebeugt stehen: seit config/glossary.yaml
    0.2.0 jedes Wort, das gross beginnt, und das letzte Wort (_word_pattern: «des Bundesamts
    für Gesundheit», «des Staatssekretariats für Migration», «dem Eidgenössischen
    Finanzdepartement»), bis 0.1.0 nur das Ende des ganzen Namens. abbreviation False: die
    Abkürzung zählt nicht."""
    return bool(find(text, term, base, min_abbr, abbreviation))


def _order(entry: dict, base: str) -> tuple:
    field = entry["field"]
    rank = FIELD_ORDER.index(field) if field in FIELD_ORDER else len(FIELD_ORDER)
    return (rank, entry[base]["name"].casefold(), entry["key"])


def _copy(e: dict) -> dict:
    return {
        k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
        for k, v in e.items()
    }


def for_source(
    src: BusinessSource, entries: Iterable[dict], langs: list[str], min_abbr: int
) -> list[dict]:
    """Einträge für ein Geschäft: eigene amtliche Angaben (gleicher Schlüssel in den
    Rohdaten des Geschäfts) und Einträge, deren deutscher Name oder Abkürzung in der
    deutschen Quelle steht (alle Quellfelder samt Titel; eine mehrdeutige deutsche Abkürzung
    zählt nicht, ambiguousAbbreviation). Pro deutschem Namen nur ein Eintrag (der erste in der
    Reihenfolge FIELD_ORDER, Rohdaten vor config). Hat ein gewählter Eintrag einen Nachfolger
    (former), gehört auch der Nachfolger dazu, damit Schreiber und Prüfer den heutigen Namen
    aus der Liste kennen (seit 0.2.0, K41)."""
    base = langs[0]
    own = set(src.terms.get(base, {}))
    text = "\n".join(v for v in src.fields.get(base, {}).values() if v)
    ordered = sorted(entries, key=lambda x: _order(x, base))
    offices = {e["key"]: e for e in ordered if e.get("kind")}
    wanted = set()
    for i, e in enumerate(ordered):
        whole = base not in (e.get("ambiguousAbbreviation") or [])
        if (e["field"], e["key"]) in own or mentions(text, e[base], True, min_abbr, whole):
            wanted.add(i)
    position = {id(e): i for i, e in enumerate(ordered)}
    todo = list(wanted)
    while todo:
        successor = offices.get(ordered[todo.pop()].get("former") or "")
        if successor is not None and position[id(successor)] not in wanted:
            wanted.add(position[id(successor)])
            todo.append(position[id(successor)])
    chosen, names = [], set()
    for i, e in enumerate(ordered):
        if i not in wanted:
            continue
        name = e[base]["name"].casefold()
        if name in names:
            continue
        names.add(name)
        chosen.append(_copy(e))
    return chosen


def attach(
    sources: dict[int, BusinessSource],
    others: dict[int, tuple[str, dict]],
    langs: list[str],
    cfg: dict | None = None,
) -> None:
    """Begriffsliste aus den gewählten Geschäften (sources) und den übrigen der Snapshots
    (others: ID -> Downloaddatum, Begriffe), dazu config/glossary.yaml; setzt src.glossary."""
    cfg = cfg if cfg is not None else load_config()
    rows = [(bid, s.downloaded_at, s.terms) for bid, s in sources.items()]
    rows += [(bid, stamp, terms) for bid, (stamp, terms) in others.items() if bid not in sources]
    entries = apply_offices(
        list(merge(sorted(rows, key=lambda r: r[0]), langs).values()), cfg, langs
    )
    entries += config_entries(cfg, langs)
    limit = min_abbreviation_chars(cfg)
    for src in sources.values():
        src.glossary = for_source(src, entries, langs, limit)


def show(term: dict) -> str:
    abbr = term.get("abbreviation")
    name = term["name"]
    return f"{name} ({abbr})" if abbr and not name.endswith(f"({abbr})") else name


def successor(entry: dict, entries: Iterable[dict]) -> dict | None:
    """Nachfolger einer Bundesstelle (former) unter den Einträgen, sonst None."""
    key = entry.get("former")
    if not key:
        return None
    return next((e for e in entries if e.get("kind") and e["key"] == key), None)


def _notes(e: dict, entries: list[dict], langs: list[str], rules: bool) -> list[str]:
    notes = []
    if rules and e.get("kind"):
        notes.append(f"Bundesstelle: {e['kind']}")
        if e.get("abbreviationAsName"):
            notes.append("Kürzel darf allein stehen")
        if set(e.get("ambiguousAbbreviation") or []) & set(langs):
            notes.append("Kürzel mehrdeutig, nur der Name")
    after = successor(e, entries)
    if after is not None and all(after.get(lang) for lang in langs):
        today = " | ".join(f"{lang}: {show(after[lang])}" for lang in langs)
        notes.append(f"alter Name, heute: {today}")
    return notes


def prompt_block(entries: list[dict], langs: list[str], rules: bool = False) -> str:
    """Begriffsliste für einen Auftrag, eine Zeile pro Eintrag, z. B.
    «- de: Bundesamt für Gesundheit (BAG) | fr: Office fédéral de la santé publique (OFSP)».

    Seit config/glossary.yaml 0.2.0: Hat eine Bundesstelle einen Nachfolger in der Liste,
    folgt in eckigen Klammern «alter Name, heute: de: … | fr: …» (in jedem Auftrag, auch in der
    KI-Prüfung). rules (Aufträge zum Schreiben, Übersetzen und Korrigieren): davor
    «Bundesstelle: <kind>», «Kürzel darf allein stehen» (abbreviationAsName) und «Kürzel
    mehrdeutig, nur der Name» (ambiguousAbbreviation in einer der Sprachen), mit «; »
    getrennt."""
    lines = []
    for e in entries:
        parts = [f"{lang}: {show(e[lang])}" for lang in langs if e.get(lang)]
        if len(parts) == len(langs):
            notes = _notes(e, entries, langs, rules)
            lines.append("- " + " | ".join(parts) + (f" [{'; '.join(notes)}]" if notes else ""))
    return "\n".join(lines)


def record_entries(entries: list[dict]) -> list[dict]:
    """Einträge für generated.glossary (P8): Herkunft und Begriffe, feste Reihenfolge der
    Schlüssel."""
    out = []
    for e in entries:
        item = {"field": e["field"], "key": e["key"]}
        if "business" in e:
            item["business"] = e["business"]
        if "version" in e:
            item["version"] = e["version"]
        for key in ("fromConfig", *(k for _, k in OFFICE_KEYS)):
            if key in e:
                item[key] = list(e[key]) if isinstance(e[key], list) else e[key]
        item |= {k: dict(v) for k, v in e.items() if isinstance(v, dict)}
        out.append(item)
    return out
