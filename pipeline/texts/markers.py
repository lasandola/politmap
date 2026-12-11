"""Belegmarken wie «[f1]» oder «(f2, f3)» im Text eines Satzes.

Manche Modelle setzen die IDs der Fakten zusätzlich in den Text, obwohl sie ins Feld
«facts» gehören, und fassen dabei mehrere Sätze in ein Satzobjekt (erster Lauf über
Infomaniak, 11.12.2026). Regel (docs/texte.md, Belegmarken):

- Nennt jede Marke eines Satzobjekts nur Fakten aus dessen «facts», ist sie eine Doppelung
  und fällt weg. Endet jeder Satz des Objekts mit einer Marke und decken die Marken
  zusammen genau «facts» ab, wird das Objekt an diesen Satzenden geteilt; jeder Teil
  erhält die Fakten seiner Marken. Ein Satzende zählt nur, wenn danach Textende oder ein
  Satzanfang (Grossbuchstabe) folgt und der Punkt zu keiner Abkürzung gehört. Der Wortlaut
  bleibt sonst unverändert, auch der Leerraum vor «?», «!», «:», «;».
- Nennt eine Marke einen Fakt, der nicht in «facts» steht, oder einen Feldnamen
  (z. B. «[responseProposal]»), bleibt das Satzobjekt unverändert. Die Regelprüfung meldet
  die Marke dann als Befund (fact_marker), weil sie auf einen Belegfehler hinweisen kann.
"""

import re

_ID = r"[fF]\d+"
_SEP = r"\s*[,;/]\s*"
# Marke nur aus Fakt-IDs, z. B. [f1], [f1, f2], (f3)
FACT_MARKER = rf"[\[(]\s*{_ID}(?:{_SEP}{_ID})*\s*[\])]"
_FACT_MARKER = re.compile(FACT_MARKER)
_END = r"[.!?]"
# Leerraum vor «?», «!», «:», «;» (Französisch U+202F oder U+00A0) gehört zum Satzzeichen
_HARD_SPACE = "\u202f\u00a0"
_DROP = re.compile(rf"(\s*)({FACT_MARKER})(?=(\s*)([?!:;])?)")
# Satzanfang: Grossbuchstabe, davor höchstens öffnende Anführungszeichen
_OPENING_QUOTES = "«‹„“\"'‘"


def marker_pattern(field_names: list[str]) -> re.Pattern:
    """Jede Belegmarke: Fakt-IDs oder Namen der Quellfelder in eckigen oder runden Klammern."""
    names = "|".join(re.escape(n) for n in sorted(field_names, key=len, reverse=True))
    token = rf"(?:{_ID}|{names})" if names else _ID
    return re.compile(rf"[\[(]\s*{token}(?:{_SEP}{token})*\s*[\])]")


def _ids(marker: str) -> list[str]:
    return [m.lower() for m in re.findall(_ID, marker)]


def _drop(m: re.Match) -> str:
    """Marke samt Leerraum davor weg. Ausnahme: geschützter Leerraum direkt vor «?», «!», «:»,
    «;» bleibt («vrai\u202f[f1]?» wird «vrai\u202f?»)."""
    lead, gap, punct = m.group(1), m.group(3), m.group(4)
    if punct and not gap and any(c in _HARD_SPACE for c in lead):
        return lead
    return ""


def _plain(text: str) -> str:
    """Text ohne Fakt-Marken (samt Leerraum davor)."""
    return re.sub(r"[ \t]{2,}", " ", _DROP.sub(_drop, text)).strip()


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _abbreviation_pattern(abbreviations: list[str]) -> re.Pattern | None:
    """Text, der mit einer der Abkürzungen endet (Leerzeichen darin optional)."""
    forms = sorted({a.strip() for a in abbreviations if a.strip()}, key=len, reverse=True)
    if not forms:
        return None
    alts = "|".join(r"\s*".join(re.escape(part) for part in a.split()) for a in forms)
    return re.compile(rf"(?:^|(?<=[\s(«‹„“\"'‘/]))(?:{alts})$", re.IGNORECASE)


def _sentence_starts(rest: str) -> bool:
    """Folgt nach einer Grenze Textende oder ein Satzanfang?"""
    rest = rest.lstrip().lstrip(_OPENING_QUOTES)
    return not rest.strip() or rest[0].isupper()


def _split(text: str, abbreviations: list[str] = ()) -> list[tuple[str, list[str]]] | None:
    """Teile an Satzenden mit Marke, je mit den IDs ihrer Marken. None, wenn ein Satz ohne
    Marke endet (dann ist die Zuordnung der Fakten nicht eindeutig).

    Eine Grenze gilt nur, wenn danach Textende oder ein Satzanfang folgt und der Punkt
    nicht zu einer Abkürzung gehört («5 Mio. [f1] Franken», «z. B. [f1] Gemeinden»)."""
    # «Satz [f1].» wie «Satz. [f1]» behandeln: Marken vor dem Satzzeichen dahinter setzen,
    # Leerraum direkt vor dem Satzzeichen bleibt («vrai [f1]\u202f?» wird «vrai\u202f? [f1]»)
    text = re.sub(
        rf"((?:\s*{FACT_MARKER})+)(\s*)({_END})(?=\s|$)",
        lambda m: m.group(2) + m.group(3) + " " + m.group(1).strip(),
        text,
    )
    abbreviation = _abbreviation_pattern(list(abbreviations))
    boundary = re.compile(rf"({_END})((?:\s*{FACT_MARKER})+)(?=\s|$)")
    parts: list[tuple[str, list[str]]] = []
    start = 0
    for m in boundary.finditer(text):
        if not _sentence_starts(text[m.end() :]):
            continue
        if m.group(1) == "." and abbreviation and abbreviation.search(text[start : m.end(1)]):
            continue
        segment = text[start : m.end()]
        parts.append((_plain(segment), _unique(_ids(" ".join(_FACT_MARKER.findall(segment))))))
        start = m.end()
    if text[start:].strip():
        return None
    return parts


def clean_sentences(
    items: list[dict], field_names: list[str], abbreviations: list[str] = ()
) -> tuple[list[dict], dict[str, int]]:
    """Satzobjekte ohne überzählige Belegmarken, nach der Regel oben.

    field_names: Namen der Quellfelder; eine Marke mit Feldnamen lässt das Satzobjekt
    unverändert. abbreviations: Abkürzungen der Sprache (config/texts.yaml,
    markers.abbreviations), nach denen ein Punkt kein Satzende ist. Ergebnis: neue Liste
    und Zähler {"removed": entfernte Marken, "split": geteilte Satzobjekte}."""
    every = marker_pattern(field_names)
    out: list[dict] = []
    stats = {"removed": 0, "split": 0}
    for item in items:
        text, facts = item["text"], list(item["facts"])
        markers = _FACT_MARKER.findall(text)
        cited = [i for m in markers for i in _ids(m)]
        foreign = len(every.findall(text)) != len(markers)
        if not markers or foreign or any(i not in facts for i in cited):
            out.append(item)
            continue
        stats["removed"] += len(markers)
        parts = _split(text, abbreviations)
        if (
            parts
            and len(parts) > 1
            and all(p and ids for p, ids in parts)
            and {i for _, ids in parts for i in ids} == set(facts)
        ):
            out += [{"text": p, "facts": ids} for p, ids in parts]
            stats["split"] += 1
        else:
            out.append({"text": _plain(text), "facts": facts})
    return out, stats
