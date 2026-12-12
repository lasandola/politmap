"""Begriffsliste mit amtlichen Übersetzungen (docs/texte.md, Begriffsliste).

Ohne Netz und ohne Sprachmodell: Die Rohdaten nennen pro Sprache die amtlichen Namen und
Abkürzungen von Geschäftstyp, Antrag des Bundesrats, Kommissionen, Räten, Departementen,
Ämtern und Urheberschaft (source.official_terms). Gleiche Schlüssel in de, fr und it ergeben
einen Eintrag, über alle Geschäfte der geladenen Snapshots. Dazu kommen die Einträge aus
config/glossary.yaml. Ein Geschäft bekommt nur Einträge, die zu ihm gehören (for_source).
Die Rohdaten bleiben unverändert.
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


def config_entries(cfg: dict, langs: list[str]) -> list[dict]:
    """Einträge aus config/glossary.yaml, nur mit Namen in allen Sprachen."""
    out = []
    for e in cfg.get("entries") or []:
        entry = {"field": CONFIG_FIELD, "key": str(e["key"]), "version": version(cfg)}
        for lang in langs:
            term = e.get(lang) or {}
            name = " ".join(str(term.get("name") or "").split())
            if not name:
                break
            entry[lang] = {"name": name}
            if abbr := " ".join(str(term.get("abbreviation") or "").split()):
                entry[lang]["abbreviation"] = abbr
        else:
            out.append(entry)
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


def mentions(text: str, term: dict, base: bool, min_abbr: int) -> bool:
    """Kommt der Begriff im Text vor? Ganze Wörter nach der Vereinheitlichung der Zitate
    (source.normalize). Namen ohne Gross-/Kleinschreibung, Abkürzungen genau. In der
    Ausgangssprache (base, Deutsch) darf ein Name auf s, es, n oder en enden («des
    Bundesrates»)."""
    plain = normalize(text or "")
    for form, is_abbr in _forms(term, base, min_abbr):
        f = normalize(form)
        if not f:
            continue
        suffix = r"(?:e?s|e?n)?" if base and not is_abbr and f[-1].isalpha() else ""
        flags = 0 if is_abbr else re.IGNORECASE
        if re.search(rf"(?<!\w){re.escape(f)}{suffix}(?!\w)", plain, flags):
            return True
    return False


def _order(entry: dict, base: str) -> tuple:
    field = entry["field"]
    rank = FIELD_ORDER.index(field) if field in FIELD_ORDER else len(FIELD_ORDER)
    return (rank, entry[base]["name"].casefold(), entry["key"])


def for_source(
    src: BusinessSource, entries: Iterable[dict], langs: list[str], min_abbr: int
) -> list[dict]:
    """Einträge für ein Geschäft: eigene amtliche Angaben (gleicher Schlüssel in den
    Rohdaten des Geschäfts) und Einträge, deren deutscher Name oder Abkürzung in der
    deutschen Quelle steht (alle Quellfelder samt Titel). Pro deutschem Namen nur ein
    Eintrag (der erste in der Reihenfolge FIELD_ORDER, Rohdaten vor config)."""
    base = langs[0]
    own = set(src.terms.get(base, {}))
    text = "\n".join(v for v in src.fields.get(base, {}).values() if v)
    chosen, names = [], set()
    for e in sorted(entries, key=lambda x: _order(x, base)):
        if (e["field"], e["key"]) not in own and not mentions(text, e[base], True, min_abbr):
            continue
        name = e[base]["name"].casefold()
        if name in names:
            continue
        names.add(name)
        chosen.append({k: (dict(v) if isinstance(v, dict) else v) for k, v in e.items()})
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
    entries = list(merge(sorted(rows, key=lambda r: r[0]), langs).values())
    entries += config_entries(cfg, langs)
    limit = min_abbreviation_chars(cfg)
    for src in sources.values():
        src.glossary = for_source(src, entries, langs, limit)


def show(term: dict) -> str:
    abbr = term.get("abbreviation")
    name = term["name"]
    return f"{name} ({abbr})" if abbr and not name.endswith(f"({abbr})") else name


def prompt_block(entries: list[dict], langs: list[str]) -> str:
    """Begriffsliste für einen Auftrag, eine Zeile pro Eintrag, z. B.
    «- de: Bundesamt für Gesundheit (BAG) | fr: Office fédéral de la santé publique (OFSP)»."""
    lines = []
    for e in entries:
        parts = [f"{lang}: {show(e[lang])}" for lang in langs if e.get(lang)]
        if len(parts) == len(langs):
            lines.append("- " + " | ".join(parts))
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
        item |= {k: dict(v) for k, v in e.items() if isinstance(v, dict)}
        out.append(item)
    return out
