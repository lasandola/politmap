"""Schema des Exports (checks/schema/export.json, checks/export_schema.py).

Jede Prüfung hat eine Mutationsprobe: Ein absichtlich falscher Export muss rot werden.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_checks_stories import _folder, _load, _reports
from ts_contract import (
    NOT_IN_SCHEMA,
    NOT_IN_TYPES,
    ONLY_SCHEMA_OPTIONAL,
    ONLY_TYPES_OPTIONAL,
    TYPE,
    SchemaShapes,
    TsError,
    TsTypes,
    compare,
    union,
    variant_fields,
)

from checks.config import load_rules
from checks.export_schema import (
    SCHEMA_PATH,
    ExportSchema,
    check_export_schema,
    load_schema,
    parse_spec,
)
from checks.findings import Findings
from checks.heads import DROPPED
from checks.search import COLUMNS
from checks.verify import run

TYPES_TS = Path("web/src/data/types.ts")
SCHEMA = ExportSchema()
CURRENT = load_rules().version
CODES = {"schema_missing_key", "schema_unknown_key", "schema_type", "schema_person_key"}


# Datenvertrag aus types.ts: jede Dateiart, jede Ebene (tests/ts_contract.py) ---------------

# Typ in types.ts -> Arten im Schema (files). AggregateReport deckt zwei Arten ab: Pflicht ist
# dort, was in beiden Pflicht ist (topicId nur Sachbereich, perSession nur Legislatur).
FILE_TYPES = {
    "SessionReport": ("session",),
    "AggregateReport": ("legislature", "topic"),
    "ScopeIndex": ("index",),
    "SessionIndex": ("sessionIndex",),
    "SessionBoth": ("sessionBoth",),
    "LegislatureBoth": ("legislatureBoth",),
    "BusinessShard": ("businessShard",),
    "SearchIndex": ("search",),
    "Stories": ("stories",),
    "StandFile": ("stand",),
}
HEAD_TYPES = {"SessionHead": ("session",), "AggregateHead": ("legislature", "topic")}
# Arten ohne Typ in types.ts: Die Website liest sie nicht (Eingabe von monitor combine)
KINDS_WITHOUT_TYPE = {"openBusinesses"}
# Typen, die in keiner Datei vorkommen: Sammelnamen der Website
TYPES_WITHOUT_FILE = {"Report", "ReportHead", "ReportKind"}

# Begründete Abweichungen. Der Vergleich ist genau: Eine neue Abweichung macht den Test rot, ein
# Eintrag, der nicht mehr zutrifft, auch.
# In types.ts optional, weil ältere Exporte das Feld nicht haben; beim aktuellen Regelstand Pflicht
OPTIONAL_FOR_OLDER_EXPORTS = {
    "BothFinalVote": "filtered pattern",
    "Business": "topicFields",
    "CompactVote": "pattern",
    "Headline": "coverage",
    "LegislatureBothSession": "finalVotes",
    "ReportBase": "crossCampScale displayOrder headline majoritySide patterns topBusiness "
    "topicFieldStats topicFields updates",
    "SessionReport": "lastVoteAt",
    "ShardBusiness": "stand standAsOf",
    "ShardBusinessEntry": "topicFields",
    "StoriesRules": "contestedWeight effortCap effortWeight kindWeights maxAlso maxDecisions "
    "maxSessionDecisions",
    "Vote": "pattern",
}
KNOWN = {
    (ONLY_TYPES_OPTIONAL, f"{obj}.{key}")
    for obj, keys in OPTIONAL_FOR_OLDER_EXPORTS.items()
    for key in keys.split()
} | {
    # erlaubt, aber im Export nicht geschrieben (Stand Regeln 0.19.0)
    (NOT_IN_TYPES, "IndexLegislature.topBusiness"),
    # Karten bis Regeln 0.14.0, die Website blendet solche Dateien aus (lib/stories.ts)
    (NOT_IN_TYPES, "StoriesCard.field"),
    (NOT_IN_TYPES, "StoriesCardCouncil.businesses"),
    (NOT_IN_TYPES, "StoriesCardCouncil.perBusiness"),
    (TYPE, "StoriesCard.councils{} (types.ts object, Schema array|number|object)"),
}


def _differences(text: str, schema: ExportSchema) -> tuple[set, TsTypes, SchemaShapes]:
    ts, shapes = TsTypes(text), SchemaShapes(schema)
    out = set()
    for types, head in ((FILE_TYPES, False), (HEAD_TYPES, True)):
        for name, kinds in types.items():
            both = union(shapes.shape(schema.files[k], head) for k in kinds)
            out |= compare(ts.shape(name), both, name)
    return out, ts, shapes


def test_types_ts_matches_schema_on_every_level():
    """Feldnamen, Pflicht oder optional und Grundtyp jeder Dateiart, auch verschachtelt."""
    out, ts, shapes = _differences(TYPES_TS.read_text(encoding="utf-8"), SCHEMA)
    assert out - KNOWN == set(), "neue Abweichung zwischen types.ts und export.json"
    assert KNOWN - out == set(), "Ausnahme trifft nicht mehr zu, aus der Liste nehmen"
    # Nichts bleibt unverglichen: jede Art, jeder Typ, jedes Objekt des Schemas
    kinds = {k for ks in FILE_TYPES.values() for k in ks}
    assert kinds | KINDS_WITHOUT_TYPE == set(SCHEMA.files)
    assert set(ts.decls) - ts.visited == TYPES_WITHOUT_FILE
    for kind in KINDS_WITHOUT_TYPE:
        shapes.shape(SCHEMA.files[kind])
    assert set(SCHEMA.objects) == shapes.visited


def test_types_ts_kind_matches_file_kind():
    """Der Wert von kind in types.ts ist die Art im Schema (index und index.json ohne kind)."""
    ts = TsTypes(TYPES_TS.read_text(encoding="utf-8"))
    for name, kinds in {**FILE_TYPES, **HEAD_TYPES}.items():
        obj = ts.shape(name).obj
        assert obj is not None
        if name in ("ScopeIndex", "SessionIndex"):
            assert "kind" not in obj.fields
        else:
            assert obj.fields["kind"][1].literals == set(kinds), name


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        # tief verschachtelt: Feld fehlt, heisst anders, ist neu
        ("    agreementIndex: number | null\n", "", (NOT_IN_TYPES, "VoteGroup.agreementIndex")),
        ("  rejectedBy?:", "  refusedBy?:", (NOT_IN_SCHEMA, "StandEntry.refusedBy")),
        ("{ sitting: boolean }>>", "{ sitting: boolean; closed: boolean }>>",
         (NOT_IN_SCHEMA, "StoriesCardCouncil.closed")),
        ("  minGroupSize: number\n", "  minGroupSize: number\n  extra?: string\n",
         (NOT_IN_SCHEMA, "ScopeIndex.extra")),
        # Pflicht und optional
        ("; standAsOf: string }>", "; standAsOf?: string }>",
         (ONLY_TYPES_OPTIONAL, "StandBusiness.standAsOf")),
        ("  facts: AiFact[]", "  facts?: AiFact[]", (ONLY_TYPES_OPTIONAL, "AiSentence.facts")),
        ("  fileHash?: string // Datei", "  fileHash: string // Datei",
         (ONLY_SCHEMA_OPTIONAL, "BusinessTexts.fileHash")),
        # Grundtyp, auch null, Listen und Zuordnungen
        ("  shards: number", "  shards: string",
         (TYPE, "BusinessShard.shards (types.ts string, Schema number)")),
        ("  opposed: boolean[]", "  opposed: boolean",
         (TYPE, "LegislatureBothSession.opposed (types.ts boolean, Schema array)")),
        ("counts: Record<string, number>", "counts: Record<string, string>",
         (TYPE, "IndexTopic.counts{} (types.ts string, Schema number)")),
        ("  snapshotUrl: string | null", "  snapshotUrl: string",
         (TYPE, "Source.snapshotUrl (types.ts string, Schema null|string)")),
        ("Record<string, number>, number]", "Record<string, number>, boolean]",
         None),  # Spalten einer Zeile: siehe expected unten
        ("  status: Status\n}\n\nexport interface SourceInfo",
         "  status: number\n}\n\nexport interface SourceInfo",
         (TYPE, "SessionRef.status (types.ts number, Schema string)")),
    ],
)  # fmt: skip
def test_types_ts_mutation(old, new, expected):
    text = TYPES_TS.read_text(encoding="utf-8")
    assert old in text
    out, *_ = _differences(text.replace(old, new, 1), SCHEMA)
    expected = expected or (TYPE, "SearchIndex.businesses[][] (types.ts array|boolean|null|number"
                            "|object|string, Schema array|null|number|object|string)")  # fmt: skip
    assert expected in out - KNOWN


# Karten der Stories: Das Schema führt ein gemeinsames Objekt (StoriesCard, StoriesCardCouncil,
# StoriesItem). Welche Karte welche Felder hat, steht hier; «?» heisst optional. "" ist die Karte
# selbst, councils und items sind die Objekte darin.
_ITEM = "council businessId number title draft businessType basis class"
CARD_FIELDS = {
    "StoryOverview": {
        "": "type scope sittingDay week weeks councils headlines?",
        "councils": "sitting",
    },
    "StoryDecision": {
        "": f"type scope {_ITEM} nextStep yesMeans? effort debateDay topicFields vote",
    },
    "StoryAlsoDecided": {"": "type scope items", "items": f"{_ITEM} vote yesMeans?"},
    "StoryWholeDay": {
        "": "type scope councils",
        "councils": "businessId number title votes debateDay debateDays closest",
    },
    "StorySessionDecisions": {"": "type scope items", "items": f"{_ITEM} date status"},
    "StoryPattern": {
        "": "type scope councils",
        "councils": "counted minVotes belowMinimum top other",
    },
}
NESTED = ("councils", "items")
# Zeile im Suchindex: Spalte -> Typ in der Schreibweise des Schemas, die Website liest nach Position
SEARCH_COLUMNS = {
    "id": "number",
    "number": "string|null",
    "title": "string|null",
    "type": "string|null",
    "topicFields": "[]string",
    "votes": "{}number",
    "last": "number",
}


def _card_differences(text: str) -> set[tuple[str, str]]:
    """Abweichungen der Karten von CARD_FIELDS (Karte, Feld) und ihrer Typen vom Schema."""
    ts, out = TsTypes(text), set()
    schema = SchemaShapes(SCHEMA).shape("StoriesCard")
    cards = ts.variants("StoryCard")
    for name in cards.keys() | CARD_FIELDS.keys():
        have = variant_fields(cards[name], NESTED) if name in cards else {}
        want = CARD_FIELDS.get(name, {})
        for part in have.keys() | want.keys():
            fields = set(have.get(part, "").split()) ^ set(want.get(part, "").split())
            out |= {(f"{name}.{part}".rstrip("."), f) for f in fields}
        if name in cards:
            types = compare(cards[name], schema, name) - KNOWN
            out |= {(name, where) for kind, where in types if kind == TYPE}
    return out


def _column_differences(text: str) -> list[str]:
    ts, shapes = TsTypes(text), SchemaShapes(SCHEMA)
    have = ts.columns("SearchRow")
    if len(have) != len(SEARCH_COLUMNS):
        return [f"{len(have)} Spalten"]
    return [
        col
        for shape, (col, spec) in zip(have, SEARCH_COLUMNS.items(), strict=True)
        if compare(shape, shapes._spec(parse_spec(spec)), col)
    ]


def test_story_cards_match_types_ts():
    text = TYPES_TS.read_text(encoding="utf-8")
    assert _card_differences(text) == set()
    # Keine andere Vereinigung von Objekten und kein anderes Tupel bleibt ungenau verglichen
    _, ts, _ = _differences(text, SCHEMA)
    assert ts.object_unions == [ts.decls["StoryCard"]]
    assert ts.tuples == [ts.decls["SearchRow"]]


def test_story_cards_match_recomputed_cards(tmp_path):
    """CARD_FIELDS gegen die Karten, die checks/stories.py nachrechnet: jede Karte kommt vor, mit
    allen Pflichtfeldern und ohne weitere; jedes optionale Feld kommt mindestens einmal vor."""
    ts = TsTypes(TYPES_TS.read_text(encoding="utf-8"))
    names = {}
    for name, shape in ts.variants("StoryCard").items():
        assert shape.obj is not None
        (card_type,) = shape.obj.fields["type"][1].literals
        names[card_type] = name
    seen: dict[tuple[str, str], list[set]] = {}
    for stack in _load(_folder(tmp_path, _reports()))["stacks"]:
        for card in stack["cards"]:
            name = names[card["type"]]
            seen.setdefault((name, ""), []).append(set(card))
            for part in NESTED:
                values = card.get(part) or []
                for v in values.values() if isinstance(values, dict) else values:
                    seen.setdefault((name, part), []).append(set(v))
    assert set(seen) == {(n, part) for n, parts in CARD_FIELDS.items() for part in parts}
    for (name, part), keys in seen.items():
        fields = CARD_FIELDS[name][part].split()
        required = {f for f in fields if not f.endswith("?")}
        assert set.union(*keys) == {f.rstrip("?") for f in fields}, (name, part)
        assert required <= set.intersection(*keys), (name, part)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("  effort: number // Abst", "  effort?: number // Abst", ("StoryDecision", "effort?")),
        # Feld, das eine andere Karte kennt
        ("  type: 'pattern'\n", "  type: 'pattern'\n  week: number\n", ("StoryPattern", "week")),
        ("  belowMinimum: boolean\n  top: {", "  belowMinimum: boolean\n  votes: number\n  top: {",
         ("StoryPattern.councils", "votes")),
        ("    date: string // Tag des Haupt", "    date?: string // Tag des Haupt",
         ("StorySessionDecisions.items", "date?")),
        ("  | StoryWholeDay\n", "", ("StoryWholeDay.councils", "closest")),
        # Typ nur in einer Karte enger, die Vereinigung bleibt gleich
        ("  businessType: { code: string; label: LocalizedText } | null\n  basis: DecisionBasis\n"
         "  class: DecisionClass\n  nextStep",
         "  businessType: { code: string; label: LocalizedText }\n  basis: DecisionBasis\n"
         "  class: DecisionClass\n  nextStep",
         ("StoryDecision", "StoriesCard.businessType (types.ts object, Schema null|object)")),
    ],
)  # fmt: skip
def test_story_card_mutation(old, new, expected):
    text = TYPES_TS.read_text(encoding="utf-8")
    assert text.count(old) == 1
    assert expected in _card_differences(text.replace(old, new))


def test_search_columns_match_types_ts():
    assert list(SEARCH_COLUMNS) == COLUMNS
    assert _column_differences(TYPES_TS.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("SearchRow = [number, string | null, ", "SearchRow = [number, ", ["6 Spalten"]),
        ("Record<string, number>, number]", "Record<string, number>, number, number]",
         ["8 Spalten"]),
        ("string[], Record<string, number>, number]", "Record<string, number>, string[], number]",
         ["topicFields", "votes"]),
        ("SearchRow = [number, string | null,", "SearchRow = [number, string,", ["number"]),
        ("Record<string, number>, number]", "Record<string, number>, string]", ["last"]),
    ],
)  # fmt: skip
def test_search_columns_mutation(old, new, expected):
    text = TYPES_TS.read_text(encoding="utf-8")
    assert text.count(old) == 1
    assert _column_differences(text.replace(old, new)) == expected


@pytest.mark.parametrize(
    ("obj", "part", "key", "spec", "expected"),
    [
        ("StoriesScale", "required", "digits", "number", (NOT_IN_TYPES, "StoriesScale.digits")),
        ("VorlagenDebate", "optional", "date", "number",
         (TYPE, "VorlagenDebate.date (types.ts string, Schema number)")),
        ("BothPatternItem", "required", "share", None, (NOT_IN_SCHEMA, "BothPatternItem.share")),
        ("SessionBoth", "required", "reports", "[]string",
         (TYPE, "SessionBoth.reports (types.ts object, Schema array)")),
    ],
)  # fmt: skip
def test_schema_mutation(obj, part, key, spec, expected):
    raw = load_schema()
    raw["objects"][obj][part].pop(key, None)
    if spec is not None:
        raw["objects"][obj][part][key] = spec
    out, *_ = _differences(TYPES_TS.read_text(encoding="utf-8"), ExportSchema(raw))
    assert expected in out - KNOWN


@pytest.mark.parametrize(
    "text",
    [
        "export type A = Readonly<B>",
        "export type A = keyof B",
        "export interface A { [key: string]: number }",
        "export interface A { a: number b: string }",
        "export interface A { a: number; a: string }",
        "export type A = Omit<B, 'x'>\nexport interface B { a: number }",
        "export type A = Fehlt",
        "export type A = B['x']\nexport interface B { a: number }",
        "export type A = A[]",
        "export interface A { b: B | null }\nexport interface B { a?: A }",
        "export const a = 1",
    ],
)
def test_unknown_typescript_is_an_error(text):
    """Was der Leser nicht versteht, bricht ab, statt unverglichen zu bleiben."""
    with pytest.raises(TsError):
        TsTypes(text).shape("A")


def test_heads_drop_the_same_fields():
    assert set(SCHEMA.head_without) == set(DROPPED)


def test_schema_is_versioned_and_complete():
    raw = load_schema()
    assert re.fullmatch(r"\d+\.\d+\.\d+", raw["version"])
    assert SCHEMA_PATH.name == "export.json"
    for spec in ("[](number|null)", "#Scale|null", "{}[]string", "string|null"):
        parse_spec(spec)
    with pytest.raises(ValueError):
        ExportSchema({**raw, "objects": {**raw["objects"], "X": {"required": {"a": "#Fehlt"}}}})


# Personenbezug ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "key",
    ["lastName", "last_name", "LAST-NAME", "firstname", "memberId", "personIds", "assemblyMember",
     "councillor", "Councillors", "vorname", "birthDate", "canton", "ballots"],
)  # fmt: skip
def test_person_keys(key):
    assert SCHEMA.is_person_key(key)


@pytest.mark.parametrize(
    "key",
    ["name", "abbr", "group", "groups", "excludedGroups", "council", "councilSeats",
     "minGroupSize", "majority", "author", "label", "parliamentaryGroup", "sessionType"],
)  # fmt: skip
def test_group_names_are_not_person_keys(key):
    assert not SCHEMA.is_person_key(key)


def test_schema_declares_person_keys_only_where_allowed():
    allowed_tails = {p.rsplit(".", 1)[-1] for p in SCHEMA.person_allowed}
    for name, obj in SCHEMA.objects.items():
        for key in obj.keys:
            if SCHEMA.is_person_key(key):
                assert key in allowed_tails, f"{name}.{key}"


# Beispiel aus dem Schema und Mutationsproben -----------------------------------------------


def _example(spec: tuple) -> object:
    kind, arg = spec
    if kind == "union":
        return _example(arg[0])
    if kind == "ref":
        return {k: _example(s) for k, s in SCHEMA.objects[arg].required.items()}
    if kind == "array":
        return [_example(arg)]
    if kind == "map":
        return {"k1": _example(arg)}
    return {"string": "x", "number": 1, "boolean": False, "null": None, "object": {},
            "array": [], "any": None}[arg]  # fmt: skip


def example(kind: str, rid: str = "nr-5216", version: str = CURRENT) -> dict:
    doc = _example(("ref", SCHEMA.files[kind]))
    if kind != "index":
        doc.update(id=rid, kind=kind, council=rid[:2].upper())
        doc["source"]["rulesVersion"] = version
    return doc


def _hits(doc: dict, kind: str = "session") -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    hits = SCHEMA.validate(doc, SCHEMA.objects[SCHEMA.files[kind]])
    for code, path in hits.items:
        out.setdefault(code, set()).add(path)
    return out


@pytest.mark.parametrize("kind", ["session", "legislature", "topic", "index"])
def test_example_passes(kind):
    assert _hits(example(kind), kind) == {}


def _set_group_key(doc: dict, key: str, value: object) -> None:
    doc["votes"][0]["groups"][0][key] = value


@pytest.mark.parametrize(
    ("mutate", "code", "path"),
    [
        (lambda d: d.pop("headline"), "schema_missing_key", "headline"),
        (lambda d: d["votes"][0]["result"].pop("yes"), "schema_missing_key", "votes[].result.yes"),
        (lambda d: d.__setitem__("debugInfo", 1), "schema_unknown_key", "debugInfo"),
        (lambda d: d["patterns"]["items"][0].__setitem__("extra", 1), "schema_unknown_key",
         "patterns.items[].extra"),
        (lambda d: d["totals"].__setitem__("votes", "1"), "schema_type", "totals.votes"),
        (lambda d: d.__setitem__("headline", []), "schema_type", "headline"),
        (lambda d: d["headline"].pop("coverage"), "schema_missing_key", "headline.coverage"),
        (lambda d: d["headline"]["coverage"].__setitem__("share", "0.5"), "schema_type",
         "headline.coverage.share"),
        (lambda d: d["headline"]["coverage"].__setitem__("tiedWith", []), "schema_unknown_key",
         "headline.coverage.tiedWith"),
        (lambda d: d["cohesion"][0]["values"].append("x"), "schema_type", "cohesion[].values[]"),
        (lambda d: _set_group_key(d, "lastName", "X"), "schema_person_key",
         "votes[].groups[].lastName"),
        # Anzahl als Wert: die ältere Prüfung person_key lässt das durch, das Schema nicht
        (lambda d: d["businesses"]["k1"].__setitem__("memberCount", 3), "schema_person_key",
         "businesses{}.memberCount"),
        (lambda d: d["source"]["rules"].__setitem__("persons", {"a": 1}), "schema_person_key",
         "source.rules.persons"),
        (lambda d: d["topics"].__setitem__("Vorname", d["topics"]["k1"]), "schema_person_key",
         "topics{}"),
    ],
)  # fmt: skip
def test_mutation(mutate, code, path):
    doc = example("session")
    mutate(doc)
    hits = _hits(doc)
    assert path in hits.get(code, set()), hits
    # ein Schlüssel mit Personenbezug zählt nicht zusätzlich als unbekannt
    if code == "schema_person_key":
        assert "schema_unknown_key" not in hits


def test_allowed_counts_and_group_names_pass():
    doc = example("session")
    doc["excludedGroups"][0]["members"] = 1
    doc["source"]["rules"] = {"group_position": {"min_members": {"NR": 3, "SR": 2}}}
    doc["groups"][0]["name"] = {"de": "Fraktion", "fr": "Groupe", "it": "Gruppo"}
    assert _hits(doc) == {}


def test_sensitivity_broad_keys_by_pattern():
    doc = example("session")
    doc["sensitivity"]["k1"]["broad_0.25"] = {"count": 1, "share": None}
    assert _hits(doc) == {}
    doc["sensitivity"]["k1"]["broad_x"] = {"count": 1, "share": None}
    assert _hits(doc) == {"schema_unknown_key": {"sensitivity{}.broad_x"}}


def test_review_kinds_in_texts():
    """review.kinds (texts.yaml 0.17.0): optional, nur Textarten als Schlüssel, je date und
    languages. Mutationsprobe: weitere Schlüssel (etwa die Hashes der Datei) sind unbekannt."""
    doc = example("session")
    texts = _example(("ref", "BusinessTexts"))
    doc["businesses"]["k1"]["texts"] = texts
    assert _hits(doc) == {}
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de", "fr"]}}
    texts["review"]["kinds"] = kinds
    assert _hits(doc) == {}
    path = "businesses{}.texts.review.kinds"
    kinds["summary"]["hashes"] = {"de": "1a2b3c4d5e6f"}
    kinds["other"] = {"date": "2026-12-16", "languages": ["de"]}
    assert _hits(doc) == {"schema_unknown_key": {f"{path}.summary.hashes", f"{path}.other"}}
    texts["review"]["kinds"] = {"teaser": {"date": None, "languages": "de"}}
    assert _hits(doc) == {"schema_type": {f"{path}.teaser.date", f"{path}.teaser.languages"}}


def test_review_kinds_written_and_translator():
    """review.kinds[K].written und translator (texts.yaml 0.20.2): beide optional, translator
    mit genau model, label, date als Text. Mutationsprobe: fehlender, weiterer oder falsch
    getypter Schlüssel. Inhalt und Form (Reihenfolge, Bedingungen) prüft checks/texts.py."""
    doc = example("session")
    texts = _example(("ref", "BusinessTexts"))
    doc["businesses"]["k1"]["texts"] = texts
    translator = {"model": "org/modell", "label": "Modell (Anbieter)", "date": "2026-12-17"}
    entry = {"date": "2026-12-17", "languages": ["de"], "written": ["de"], "translator": translator}
    texts["review"]["kinds"] = {"teaser": entry}
    assert _hits(doc) == {}
    path = "businesses{}.texts.review.kinds.teaser"
    del translator["label"]
    translator["family"] = "familie"
    entry["written"] = "de"
    assert _hits(doc) == {
        "schema_missing_key": {f"{path}.translator.label"},
        "schema_unknown_key": {f"{path}.translator.family"},
        "schema_type": {f"{path}.written"},
    }
    entry["written"] = ["de"]
    entry["translator"] = "org/modell"
    assert _hits(doc) == {"schema_type": {f"{path}.translator"}}


def test_debate_council_and_date_optional():
    """source.bulletin[] der Kurzbeschriebe (Schema 1.16.0): council und date erlaubt, nicht
    Pflicht (ältere Exporte). Mutationsprobe: null und ein weiterer Schlüssel."""
    doc = example("session")
    vorlagen = _example(("ref", "BusinessVorlagen"))
    doc["businesses"]["k1"]["vorlagen"] = vorlagen
    assert _hits(doc) == {}
    debate = vorlagen["source"]["bulletin"][0]
    debate.update(council="nr", date="2026-12-10")
    assert _hits(doc) == {}
    path = "businesses{}.vorlagen.source.bulletin[]"
    debate.update(date=None, subjectId=1)
    assert _hits(doc) == {
        "schema_type": {f"{path}.date"},
        "schema_unknown_key": {f"{path}.subjectId"},
    }


def _check(reports=None, heads=None, indexes=None) -> Findings:
    f = Findings()
    check_export_schema(reports or {}, heads or {}, indexes or {}, CURRENT, f)
    return f


def test_current_rules_errors_older_rules_infos():
    new = example("session", "nr-5216")
    old = example("session", "nr-5215", version="0.0.1")
    for doc in (new, old):
        doc.pop("headline")
        _set_group_key(doc, "personId", 1)
    f = _check({"nr-5216": new, "nr-5215": old})
    errors = {(x.code, x.where.split(":")[0]) for x in f.errors()}
    infos = {(x.code, x.where.split(":")[0]) for x in f.items if x.severity == "info"}
    assert errors == {
        ("schema_missing_key", "nr-5216"),
        ("schema_person_key", "nr-5216"),
        ("schema_person_key", "nr-5215"),  # Personenbezug ist immer ein Fehler
    }
    assert infos == {("schema_missing_key", "nr-5215")}


def test_repeated_hits_are_counted_once():
    doc = example("session")
    doc["votes"] = [dict(doc["votes"][0], extra=1) for _ in range(4)]
    f = _check({"nr-5216": doc})
    assert [x.where for x in f.errors()] == ["nr-5216: votes[].extra (4×)"]


def test_heads_and_index():
    rep = example("session")
    head = {k: v for k, v in rep.items() if k not in DROPPED}
    assert not _check({"nr-5216": rep}, {"nr-5216": (Path("nr-5216.head.json"), head)}).items
    head["votes"] = []
    f = _check({"nr-5216": rep}, {"nr-5216": (Path("nr-5216.head.json"), head)})
    assert {(x.code, x.where) for x in f.errors()} == {
        ("schema_unknown_key", "nr-5216.head.json: votes")
    }
    index = example("index")
    index["legislatures"][0]["councillors"] = []
    index["legislatures"][0].pop("from")
    # streng, weil ein Bericht desselben Rats mit den aktuellen Regeln rechnet
    f = _check({"nr-5216": rep}, indexes={"index-nr.json": index})
    assert {x.code for x in f.errors()} == {"schema_person_key", "schema_missing_key"}
    f = _check(indexes={"index-nr.json": index})
    assert {x.code for x in f.errors()} == {"schema_person_key"}


def test_unknown_kind():
    doc = example("session")
    doc["kind"] = "party"
    assert {x.code for x in _check({"nr-5216": doc}).errors()} == {"schema_type"}


def test_run_reports_schema(tmp_path):
    """Über run(): Befunde mit Kennung P4 und Version des Schemas im Prüfbericht."""
    doc = example("session")
    doc["debugInfo"] = 1
    (tmp_path / "nr-5216.json").write_text(json.dumps(doc), encoding="utf-8")
    findings, meta = run([tmp_path], None, tmp_path / "out")
    assert "schema_unknown_key" in findings.codes("error")
    assert all(f.check == "P4" for f in findings.items if f.code in CODES)
    assert meta["schema_version"] == SCHEMA.version
    assert "Schema des Exports" in (tmp_path / "out" / "pruefbericht.md").read_text("utf-8")


def test_run_checks_session_index(tmp_path):
    """index.json (Sessionsliste): Platzhalter grün, falsches Feld rot, ältere Regeln Hinweis."""
    ref = _example(("ref", "SessionRef"))

    def codes(doc: object, version: str = CURRENT) -> tuple[set, set]:
        report = example("session", version=version)
        (tmp_path / "nr-5216.json").write_text(json.dumps(report), encoding="utf-8")
        (tmp_path / "index.json").write_text(json.dumps(doc), encoding="utf-8")
        items = [
            x for x in run([tmp_path], None, None)[0].items if x.where.startswith("index.json")
        ]
        return ({(x.code, x.where) for x in items if x.severity == "error"},
                {x.code for x in items if x.severity == "info"})  # fmt: skip

    assert codes({"sessions": []}) == codes({"sessions": [ref]}) == (set(), set())
    bad = {"sessions": [{**{k: v for k, v in ref.items() if k != "status"}, "start": 1, "x": 1}]}
    assert codes(bad)[0] == {
        ("schema_missing_key", "index.json: sessions[].status"),
        ("schema_type", "index.json: sessions[].start"),
        ("schema_unknown_key", "index.json: sessions[].x"),
    }
    assert codes(bad, "0.0.1") == (
        set(),
        {"schema_missing_key", "schema_type", "schema_unknown_key"},
    )


def test_local_export_matches_schema():
    folder = Path("web/public/data/sessions")
    if not any(folder.glob("*-*.json")):
        pytest.skip("Kein lokaler Export")
    findings, _ = run([folder], None, None, allow_old_rules=True)
    assert not CODES & findings.codes("error")
