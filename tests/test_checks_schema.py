"""Schema des Exports (checks/schema/export.json, checks/export_schema.py).

Jede Prüfung hat eine Mutationsprobe: Ein absichtlich falscher Export muss rot werden.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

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
from checks.verify import run

TYPES_TS = Path("web/src/data/types.ts")
SCHEMA = ExportSchema()
CURRENT = load_rules().version
CODES = {"schema_missing_key", "schema_unknown_key", "schema_type", "schema_person_key"}


# Datenvertrag aus types.ts (Textvergleich der Interface-Felder auf oberster Ebene) ----------


def _interface(name: str) -> tuple[dict[str, bool], str]:
    """Felder eines Interface (Name -> optional) und seine Kopfzeile bis zur Klammer."""
    text = TYPES_TS.read_text(encoding="utf-8")
    m = re.search(rf"^export interface {name}\b(?P<head>[^{{]*)\{{\n(?P<body>.*?)^\}}", text,
                  re.S | re.M)  # fmt: skip
    assert m, name
    fields = {
        f.group(1): bool(f.group(2)) for f in re.finditer(r"^  (\w+)(\?)?:", m.group("body"), re.M)
    }
    return fields, m.group("head")


def _omitted(head: str) -> set[str]:
    m = re.search(r"Omit<\w+,\s*([^>]*)>", head)
    return set(re.findall(r"'(\w+)'", m.group(1))) if m else set()


def _contract() -> dict[str, dict[str, bool]]:
    session, _ = _interface("SessionReport")
    aggregate, head = _interface("AggregateReport")
    inherited = {k: v for k, v in session.items() if k not in _omitted(head)}
    index, _ = _interface("ScopeIndex")
    return {
        "session": session,
        "legislature": {**inherited, **aggregate},
        "topic": {**inherited, **aggregate},
        "index": index,
    }


@pytest.mark.parametrize("kind", ["session", "legislature", "topic", "index"])
def test_types_ts_fields_in_schema(kind):
    """Jedes Pflichtfeld aus types.ts ist im Schema Pflicht, jedes andere Feld erlaubt."""
    obj = SCHEMA.objects[SCHEMA.files[kind]]
    fields = _contract()[kind]
    required = {k for k, optional in fields.items() if not optional}
    assert required - set(obj.required) == set()
    # AggregateReport deckt Legislatur und Sachbereich ab (topicId nur Sachbereich,
    # perSession nur Legislatur): erlaubt in mindestens einer der beiden Arten
    kinds = ("legislature", "topic") if kind in ("legislature", "topic") else (kind,)
    allowed = set().union(*(SCHEMA.objects[SCHEMA.files[k]].keys for k in kinds))
    assert set(fields) - allowed == set()


def test_heads_drop_what_types_ts_drops():
    text = TYPES_TS.read_text(encoding="utf-8")
    m = re.search(r"export type SessionHead = (Omit<SessionReport, [^>]*>)", text)
    assert m
    assert set(SCHEMA.head_without) == _omitted(m.group(1)) == set(DROPPED)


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


def test_local_export_matches_schema():
    folder = Path("web/public/data/sessions")
    if not any(folder.glob("*-*.json")):
        pytest.skip("Kein lokaler Export")
    findings, _ = run([folder], None, None, allow_old_rules=True)
    assert not CODES & findings.codes("error")
