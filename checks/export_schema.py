"""Schema des Exports (P4): erlaubte Schlüssel, Pflichtfelder und Typen jeder Exportdatei.

Das Schema steht in checks/schema/export.json (eigene Version, Syntax dort beschrieben). Es
gilt für Session-, Legislatur- und Sachbereichsberichte, Kopfdateien <id>.head.json, den Index
pro Rat index-<rat>.json, die Sessionsliste index.json und die Dateien beider Räte. Ein
Schlüssel, der nicht im Schema steht, ist neu und muss zuerst begründet ins Schema (Allowlist
der Exportschlüssel). Schlüssel, die auf Einzelpersonen deuten, sind an jeder Stelle verboten,
auch in Zuordnungen und in source.rules.

Ein Objekt des Schemas kann Varianten nach dem Wert eines Felds haben (variants: by, of), auch
verschachtelt: Stapel der Stories nach kind, Karten nach type und scope. Ein unbekannter Wert ist
schema_variant; das Objekt wird dann nicht weiter geprüft.

Bei Exporten mit dem Regelstand von config/rules.yaml sind Abweichungen Fehler, bei älteren
Regelständen Hinweise (wie missing_field): Ältere Releases dürfen Felder noch nicht haben.
Schlüssel mit Personenbezug sind immer Fehler.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .findings import Findings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema" / "export.json"
BASIC = ("string", "number", "boolean", "null", "object", "array", "any")
SAMPLES = 3  # konkrete Fundstellen pro Meldung
# Arten, die keine Berichte sind: eigener Weg durch check_export_schema
COMBINED_KINDS = (
    "sessionBoth",
    "legislatureBoth",
    "businessShard",
    "search",
    "stories",
    "stand",
    "openBusinesses",  # Eingabe von combine, kein Bericht
)
OTHER_KINDS = ("index", "sessionIndex", *COMBINED_KINDS)
# Felder, ohne die keine Rechen- oder Invariantenprüfung einer Datei laufen kann. Fehlt eines
# oder hat es den falschen Typ, wird die Datei übersprungen, auch bei älterem Regelstand
# (dort sind die Schemabefunde nur Hinweise, der Hinweis auf das Überspringen ist dann ein
# Fehler). Bei aktuellem Regelstand führt jeder schema_type-Befund zum Überspringen.
CORE = {
    "report": ("id", "kind", "council", "source", "votes", "totals", "groups"),
    "index": ("council", "legislatures", "topics"),
}


def load_schema(path: Path = SCHEMA_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


_TYPES = {type(None): "null", bool: "boolean", int: "number", float: "number", str: "string",
          list: "array", dict: "object"}  # fmt: skip


def json_type(value: object) -> str:
    known = _TYPES.get(type(value))
    if known is not None:
        return known
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object" if isinstance(value, dict) else type(value).__name__


def normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


# Typangaben: ("basic", name) | ("ref", name) | ("array", spec) | ("map", spec) | ("union", [..])
def parse_spec(text: str) -> tuple:
    text = text.strip()
    alts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "|" and depth == 0:
            alts.append(text[start:i])
            start = i + 1
    alts.append(text[start:])
    if len(alts) > 1:
        return ("union", [parse_spec(a) for a in alts])
    if text.startswith("(") and text.endswith(")"):
        return parse_spec(text[1:-1])
    if text.startswith("[]"):
        return ("array", parse_spec(text[2:]))
    if text.startswith("{}"):
        return ("map", parse_spec(text[2:]))
    if text.startswith("#"):
        return ("ref", text[1:])
    if text not in BASIC:
        raise ValueError(f"Unbekannter Typ im Schema: {text}")
    return ("basic", text)


def spec_text(spec: tuple) -> str:
    kind, arg = spec
    if kind == "basic":
        return arg
    if kind == "ref":
        return f"#{arg}"
    if kind == "union":
        return "|".join(spec_text(a) for a in arg)
    inner = spec_text(arg)
    inner = f"({inner})" if arg[0] == "union" else inner
    return ("[]" if kind == "array" else "{}") + inner


def _top_type(spec: tuple) -> str:
    kind, arg = spec
    if kind == "basic":
        return arg
    return "array" if kind == "array" else "object"


@dataclass
class ObjectSpec:
    required: dict[str, tuple]
    optional: dict[str, tuple]
    patterns: list[tuple[re.Pattern, tuple]]
    keys: dict[str, tuple] = field(init=False)  # Pflicht und erlaubt zusammen
    # Varianten: (Feld, Wert des Felds -> Objekt). Das Objekt hat dann selbst keine Felder; es
    # gilt das Objekt zum Wert, das wieder Varianten haben kann (Karte nach type, dann scope).
    variants: tuple[str, dict[str, str]] | None = None

    def __post_init__(self) -> None:
        self.keys = {**self.required, **self.optional}


@dataclass
class _Hits:
    """Befunde einer Datei, zusammengefasst pro Code und Schema-Pfad (votes[].groups[] …)."""

    items: dict[tuple[str, str], list] = field(default_factory=dict)

    def add(self, code: str, path: str, expected: object, actual: object) -> None:
        entry = self.items.setdefault((code, path), [0, expected, actual])
        entry[0] += 1


class ExportSchema:
    def __init__(self, raw: dict | None = None) -> None:
        self.raw = raw if raw is not None else load_schema()
        self.version = str(self.raw["version"])
        self.files = dict(self.raw["files"])
        self.head_without = list(self.raw["heads"]["without"])
        person = self.raw["personKeys"]
        self.person_patterns = [re.compile(p) for p in person["patterns"]]
        self._person_cache: dict[str, bool] = {}
        self.person_allowed = set(person["allowed"])
        self.objects: dict[str, ObjectSpec] = {}
        for name in self.raw["objects"]:
            self.objects[name] = self._resolve(name)
        for name, obj in self.objects.items():
            for spec in [*obj.keys.values(), *(s for _, s in obj.patterns)]:
                self._check_refs(spec)
            for target in obj.variants[1].values() if obj.variants else ():
                if target not in self.objects:
                    raise ValueError(
                        f"Variante von {name} verweist auf unbekanntes Objekt {target}"
                    )
        for name in self.files.values():
            if name not in self.objects:
                raise ValueError(f"Datei verweist auf unbekanntes Objekt {name}")

    def _resolve(self, name: str) -> ObjectSpec:
        d = self.raw["objects"][name]
        if "variants" in d:
            if set(d) != {"variants"} or set(d["variants"]) != {"by", "of"}:
                raise ValueError(f"{name}: Varianten nur als {{variants: {{by, of}}}}")
            return ObjectSpec({}, {}, [], (str(d["variants"]["by"]), dict(d["variants"]["of"])))
        base = self._resolve(d["extends"]) if "extends" in d else ObjectSpec({}, {}, [])
        required = {**base.required, **{k: parse_spec(v) for k, v in d.get("required", {}).items()}}
        optional = {**base.optional, **{k: parse_spec(v) for k, v in d.get("optional", {}).items()}}
        patterns = base.patterns + [
            (re.compile(p), parse_spec(v)) for p, v in d.get("patterns", {}).items()
        ]
        return ObjectSpec(required, optional, patterns)

    def _check_refs(self, spec: tuple) -> None:
        kind, arg = spec
        if kind == "ref" and arg not in self.raw["objects"]:
            raise ValueError(f"Unbekanntes Objekt im Schema: #{arg}")
        if kind in ("array", "map"):
            self._check_refs(arg)
        if kind == "union":
            for a in arg:
                self._check_refs(a)

    def head_object(self, name: str) -> ObjectSpec:
        obj = self.objects[name]
        drop = set(self.head_without)
        return ObjectSpec(
            {k: v for k, v in obj.required.items() if k not in drop},
            {k: v for k, v in obj.optional.items() if k not in drop},
            obj.patterns,
        )

    def is_person_key(self, key: str) -> bool:
        hit = self._person_cache.get(key)
        if hit is None:  # dieselben Schlüssel kommen tausendfach vor
            norm = normalize_key(key)
            hit = self._person_cache[key] = any(p.search(norm) for p in self.person_patterns)
        return hit

    # Prüfung -----------------------------------------------------------------------------

    def validate(self, doc: object, obj: ObjectSpec) -> _Hits:
        hits = _Hits()
        self._object(doc, obj, "", hits)
        return hits

    def _child(self, path: str, key: str) -> str:
        return f"{path}.{key}" if path else str(key)

    def _person(self, key: str, path: str, hits: _Hits) -> bool:
        if self.is_person_key(key) and path not in self.person_allowed:
            hits.add("schema_person_key", path, "kein Personenbezug", key)
            return True
        return False

    def _variant(self, value: dict, obj: ObjectSpec, path: str, hits: _Hits):
        """Objekt zum Wert des Unterscheidungsfelds und der Pfad mit diesem Wert
        (`cards[]` wird `cards[decision/week]`); None, wenn der Wert fehlt oder unbekannt ist."""
        tags = []
        while obj.variants is not None:
            key, of = obj.variants
            tag = value.get(key)
            if key not in value:
                hits.add("schema_missing_key", self._child(path, key), "vorhanden", "fehlt")
            elif not isinstance(tag, str) or tag not in of:
                actual = tag if isinstance(tag, str) else json_type(tag)
                hits.add("schema_variant", self._child(path, key), "|".join(of), actual)
            else:
                tags.append(tag)
                obj = self.objects[of[tag]]
                continue
            self._free(value, path, hits)
            return None
        if tags and path.endswith("[]"):
            path = f"{path[:-2]}[{'/'.join(tags)}]"
        return obj, path

    def _object(self, value: dict, obj: ObjectSpec, path: str, hits: _Hits) -> None:
        if obj.variants is not None:
            found = self._variant(value, obj, path, hits)
            if found is None:
                return
            obj, path = found
        for key in obj.required:
            if key not in value:
                hits.add("schema_missing_key", self._child(path, key), "vorhanden", "fehlt")
        keys = obj.keys
        for key, item in value.items():
            p = self._child(path, key)
            person = self._person(key, p, hits)
            spec = keys.get(key)
            if spec is None:
                spec = next((s for rx, s in obj.patterns if rx.search(key)), None)
            if spec is None:
                if not person:
                    hits.add("schema_unknown_key", p, "nur Felder aus dem Schema", key)
                self._free(item, p, hits)
                continue
            self._value(item, spec, p, hits)

    def _value(self, value: object, spec: tuple, path: str, hits: _Hits) -> None:
        kind, arg = spec
        if kind == "union":
            actual = json_type(value)
            match = next(
                (a for a in arg if _top_type(a) in (actual, "any")),
                None,
            )
            if match is None:
                hits.add("schema_type", path, spec_text(spec), actual)
                self._free(value, path, hits)
                return
            spec = match
            kind, arg = spec
        actual = json_type(value)
        expected = _top_type(spec)
        if expected != "any" and expected != actual:
            hits.add("schema_type", path, spec_text(spec), actual)
            self._free(value, path, hits)
            return
        if kind == "ref":
            self._object(value, self.objects[arg], path, hits)
        elif kind == "array":
            item_path = f"{path}[]"
            for item in value:
                self._value(item, arg, item_path, hits)
        elif kind == "map":
            item_path = f"{path}{{}}"
            for key, item in value.items():
                self._person(key, item_path, hits)
                self._value(item, arg, item_path, hits)
        else:
            self._free(value, path, hits)  # object, array, any: nur Personenbezug prüfen

    def _free(self, value: object, path: str, hits: _Hits) -> None:
        """Freie Werte (z. B. source.rules): kein Schema, aber keine Schlüssel mit Personenbezug."""
        if isinstance(value, dict):
            for key, item in value.items():
                p = self._child(path, key)
                self._person(key, p, hits)
                self._free(item, p, hits)
        elif isinstance(value, list):
            for item in value:
                self._free(item, f"{path}[]", hits)


MESSAGES = {
    "schema_missing_key": "Pflichtfeld fehlt",
    "schema_unknown_key": "Feld steht nicht im Schema des Exports",
    "schema_type": "Typ weicht vom Schema ab",
    "schema_variant": "Wert des Unterscheidungsfelds nicht im Schema (Art des Stapels, Kartentyp)",
    "schema_person_key": "Schlüssel mit Personenbezug im Export",
}


def report(label: str, hits: _Hits, strict: bool, findings: Findings, schema_version: str) -> None:
    for (code, path), (count, expected, actual) in sorted(hits.items.items()):
        severity = "error" if strict or code == "schema_person_key" else "info"
        where = f"{label}: {path or '(Datei)'}" + (f" ({count}×)" if count > 1 else "")
        message = MESSAGES[code]
        if severity == "info":
            message += " (älterer Regelstand)"
        findings.add(
            "P4",
            severity,
            code,
            where,
            f"{message}, Schema {schema_version}",
            expected=expected,
            actual=actual,
        )


@dataclass
class Blocked:
    """Schemabefunde, wegen derer die Rechenprüfungen einer Datei nicht laufen können:
    (Pfad, erwarteter Typ, Typ im Export) und ob sie als Fehler gemeldet wurden."""

    hits: list[tuple[str, object, object]]
    strict: bool


@dataclass
class SchemaBlocks:
    """Übersprungene Dateien nach Art: Berichte nach ID, Index nach Dateiname."""

    reports: dict[str, Blocked] = field(default_factory=dict)
    indexes: dict[str, Blocked] = field(default_factory=dict)


def _blocking(hits: _Hits, strict: bool, core: tuple[str, ...]) -> list[tuple]:
    out = []
    for (code, path), (_, expected, actual) in sorted(hits.items.items()):
        if code == "schema_type" and (strict or path in core):
            out.append((path, expected, actual))
        elif code == "schema_missing_key" and path in core:
            out.append((path, "vorhanden", "fehlt"))
    return out


def check_file(
    label: str,
    doc: object,
    obj: ObjectSpec,
    schema: ExportSchema,
    strict: bool,
    findings: Findings,
    core: tuple[str, ...] = (),
) -> list[tuple]:
    """Datei gegen das Schema; gibt die Befunde zurück, die die Rechenprüfungen sperren."""
    if not isinstance(doc, dict):
        severity = "error" if strict else "info"
        findings.add("P4", severity, "schema_type", label, "Datei ist kein Objekt",
                     expected="object", actual=json_type(doc))  # fmt: skip
        return [("(Datei)", "object", json_type(doc))]
    hits = schema.validate(doc, obj)
    report(label, hits, strict, findings, schema.version)
    return _blocking(hits, strict, core)


def _rules_version(doc: object) -> object:
    src = doc.get("source") if isinstance(doc, dict) else None
    return src.get("rulesVersion") if isinstance(src, dict) else None


def _kind_object(
    label: str, doc: dict, schema: ExportSchema, strict: bool, findings: Findings, head: bool
) -> ObjectSpec | None:
    """Objekt des Schemas zur Art des Berichts (kind), für Kopfdateien ohne heads.without."""
    kind = doc.get("kind", "session") if isinstance(doc, dict) else None
    name = schema.files.get(kind) if isinstance(kind, str) and kind not in OTHER_KINDS else None
    if name is None:
        kinds = sorted(k for k in schema.files if k not in OTHER_KINDS)
        findings.add("P4", "error" if strict else "info", "schema_type", f"{label}: kind",
                     "Art des Berichts nicht im Schema", expected=kinds,
                     actual=kind)  # fmt: skip
        return None
    return schema.head_object(name) if head else schema.objects[name]


def check_export_schema(
    reports: dict[str, dict],
    heads: dict[str, tuple[Path, object]],
    indexes: dict[str, dict],
    current_version: str,
    findings: Findings,
    schema: ExportSchema | None = None,
    combined: list[tuple[str, object, bool]] | None = None,
    blocks: SchemaBlocks | None = None,
    session_indexes: list[tuple[str, object, bool]] | None = None,
) -> str:
    """Alle geprüften Dateien gegen das Schema. Gibt die Version des Schemas zurück.

    combined: abgeleitete Dateien beider Räte (Name, Inhalt, streng).
    session_indexes: index.json je Ordner (Name, Inhalt, streng); die Datei trägt keine Art.
    blocks: erhält die Berichte und Indexe, deren Rechenprüfungen nicht laufen können."""
    schema = schema or ExportSchema()
    blocks = blocks if blocks is not None else SchemaBlocks()
    for rid, rep in sorted(reports.items()):
        strict = _rules_version(rep) == current_version
        if not isinstance(rep, dict):
            hits = check_file(rid, rep, schema.objects["ReportBase"], schema, strict, findings)
        else:
            obj = _kind_object(rid, rep, schema, strict, findings, head=False)
            if obj is None:
                kind = rep.get("kind", "session")
                hits = [("kind", sorted(k for k in schema.files if k not in OTHER_KINDS), kind)]
            else:
                hits = check_file(rid, rep, obj, schema, strict, findings, CORE["report"])
        if hits:
            blocks.reports[rid] = Blocked(hits, strict)
    for _, (path, head) in sorted(heads.items()):
        strict = _rules_version(head) == current_version
        if not isinstance(head, dict):
            check_file(path.name, head, schema.objects["ReportBase"], schema, strict, findings)
            continue
        obj = _kind_object(path.name, head, schema, strict, findings, head=True)
        if obj is not None:
            check_file(path.name, head, obj, schema, strict, findings)
    index_obj = schema.objects[schema.files["index"]]
    for name, index in sorted(indexes.items()):
        # Der Index trägt keinen Regelstand: streng, wenn ein mitgeprüfter Bericht desselben
        # Rats mit den aktuellen Regeln rechnet (der Index entsteht im selben Lauf).
        council = name.removeprefix("index-").removesuffix(".json").upper()
        strict = any(
            isinstance(r, dict)
            and r.get("council") == council
            and _rules_version(r) == current_version
            for r in reports.values()
        )
        hits = check_file(name, index, index_obj, schema, strict, findings, CORE["index"])
        if hits:
            blocks.indexes[name] = Blocked(hits, strict)
    for name, doc, strict in combined or []:
        kind = doc.get("kind") if isinstance(doc, dict) else None
        if kind not in COMBINED_KINDS:
            findings.add("P4", "error" if strict else "info", "schema_type", f"{name}: kind",
                         "Art der Datei beider Räte nicht im Schema",
                         expected=list(COMBINED_KINDS), actual=kind)  # fmt: skip
            continue
        check_file(name, doc, schema.objects[schema.files[kind]], schema, strict, findings)
    for name, doc, strict in session_indexes or []:
        check_file(
            name, doc, schema.objects[schema.files["sessionIndex"]], schema, strict, findings
        )
    return schema.version
