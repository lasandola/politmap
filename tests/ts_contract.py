"""Vergleich zwischen web/src/data/types.ts und dem Schema des Exports, auf jeder Ebene.

Beide Seiten werden in dieselbe Form (Shape) gebracht und Feld für Feld verglichen: Feldnamen,
Pflicht oder optional, Grundtyp. Der Leser versteht nur die Teilmenge von TypeScript, die types.ts
braucht; alles andere bricht mit TsError ab, statt still zu fehlen. Bewusst ohne den Compiler:
Die CI für checks/ hat kein web/node_modules, und die API von TypeScript 7 ist nicht stabil.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from checks.export_schema import ExportSchema

SCALARS = ("string", "number", "boolean", "null")
_TOKEN = re.compile(
    r"(?P<skip>\s+|//[^\n]*|/\*.*?\*/)|(?P<str>'[^'\n]*')|(?P<tpl>`[^`\n]*`)"
    r"|(?P<name>[A-Za-z_]\w*)|(?P<op>[{}()\[\]<>|&?:;,=])",
    re.S,
)
_BROAD = re.compile(r"^`([a-z_]+)\$\{string\}`$")


class TsError(ValueError):
    pass


# Gemeinsame Form ---------------------------------------------------------------------------


@dataclass
class Obj:
    fields: dict[str, tuple[bool, Shape]] = field(default_factory=dict)  # Name -> (Pflicht, Typ)
    prefixes: dict[str, Shape] = field(default_factory=dict)  # Schlüssel nach Anfang («broad_»)
    values: Shape | None = None  # Zuordnung mit beliebigen Schlüsseln
    record: bool = False  # Record mit festen Schlüsseln (Räte, Sprachen, Fraktionen)
    owners: dict[str, str] = field(default_factory=dict)  # Schema: Objekt, das ein Feld nennt
    name: str = ""


@dataclass
class Shape:
    """Vereinigung von Grundtypen; höchstens eine Listen- und eine Objektform (zusammengeführt)."""

    scalars: set[str] = field(default_factory=set)
    literals: set[str] = field(default_factory=set)
    array: Shape | None = None
    obj: Obj | None = None

    def bases(self) -> set[str]:
        return (
            self.scalars
            | ({"array"} if self.array is not None else set())
            | ({"object"} if self.obj is not None else set())
        )


def _join_names(names: Iterable[str]) -> str:
    return "|".join(sorted({n for n in names if n}))


def _union_obj(a: Obj, b: Obj) -> Obj:
    """Varianten eines Objekts: Pflicht ist, was in jeder Variante Pflicht ist. Welche Variante
    ein Feld hat, geht dabei verloren; object_unions und variant_fields decken das ab."""
    if (a.values is None) != (b.values is None):
        raise TsError("Zuordnung und Objekt mit festen Feldern in derselben Vereinigung")
    fields = {}
    for key in [*a.fields, *(k for k in b.fields if k not in a.fields)]:
        both = [o.fields[key] for o in (a, b) if key in o.fields]
        fields[key] = (len(both) == 2 and all(r for r, _ in both), union(s for _, s in both))
    prefixes = {
        p: union(o.prefixes[p] for o in (a, b) if p in o.prefixes)
        for p in {**a.prefixes, **b.prefixes}
    }
    values = None if a.values is None or b.values is None else union([a.values, b.values])
    owners = {
        k: _join_names([*a.owners.get(k, "").split("|"), *b.owners.get(k, "").split("|")])
        for k in {**a.owners, **b.owners}
    }
    return Obj(fields, prefixes, values, a.record and b.record, owners,
               _join_names([a.name, b.name]))  # fmt: skip


def union(shapes: Iterable[Shape]) -> Shape:
    out = Shape()
    for s in shapes:
        out.scalars |= s.scalars
        out.literals |= s.literals
        if s.array is not None:
            out.array = s.array if out.array is None else union([out.array, s.array])
        if s.obj is not None:
            out.obj = s.obj if out.obj is None else _union_obj(out.obj, s.obj)
    return out


# types.ts ----------------------------------------------------------------------------------


class TsTypes:
    """Exportierte Typen einer Datei. visited: Namen, die beim Auflösen gebraucht wurden."""

    def __init__(self, text: str) -> None:
        self.toks: list[tuple[str, str, bool]] = []  # Art, Text, am Anfang einer Zeile
        pos, newline = 0, True
        while pos < len(text):
            m = _TOKEN.match(text, pos)
            if m is None:
                line = text.count("\n", 0, pos) + 1
                raise TsError(f"types.ts Zeile {line}: {text[pos : pos + 20]!r} nicht verstanden")
            pos = m.end()
            if m.lastgroup == "skip":
                newline = newline or "\n" in m.group()
                continue
            self.toks.append((str(m.lastgroup), m.group(), newline))
            newline = False
        self.i = 0
        self.decls: dict[str, tuple] = {}
        self.visited: set[str] = set()
        self.object_unions: list[tuple] = []  # aufgelöste Vereinigungen mit mehreren Objekten
        self.tuples: list[tuple] = []  # aufgelöste Tupel
        self._cache: dict[str, Shape] = {}
        self._open: list[str] = []  # Namen, die gerade aufgelöst werden
        while self.i < len(self.toks):
            self._declaration()

    # Lesen
    def _peek(self) -> str:
        return self.toks[self.i][1] if self.i < len(self.toks) else ""

    def _next(self, *expected: str) -> str:
        tok = self._peek()
        if not tok or (expected and tok not in expected):
            raise TsError(f"types.ts: {expected or 'Typ'} erwartet, gefunden {tok!r}")
        self.i += 1
        return tok

    def _accept(self, tok: str) -> bool:
        if self._peek() == tok:
            self.i += 1
            return True
        return False

    def _name(self) -> str:
        if self.i >= len(self.toks) or self.toks[self.i][0] != "name":
            raise TsError(f"types.ts: Name erwartet, gefunden {self._peek()!r}")
        return self._next()

    def _declaration(self) -> None:
        self._next("export")
        kind, name = self._next("interface", "type"), self._name()
        if name in self.decls:
            raise TsError(f"types.ts: {name} doppelt")
        if kind == "type":
            self._next("=")
            self.decls[name] = self._type()
            return
        base = self._type() if self._accept("extends") else None
        self._next("{")
        body = self._members()
        self.decls[name] = ("extends", base, body) if base else body

    def _type(self) -> tuple:
        self._accept("|")
        alts = [self._intersection()]
        while self._accept("|"):
            alts.append(self._intersection())
        return alts[0] if len(alts) == 1 else ("union", alts)

    def _intersection(self) -> tuple:
        parts = [self._postfix()]
        while self._accept("&"):
            parts.append(self._postfix())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def _postfix(self) -> tuple:
        node = self._primary()
        # «[» am Zeilenanfang gehört zum nächsten Feld (Indexsignatur)
        while self._peek() == "[" and not self.toks[self.i][2]:
            self._next("[")
            if self._accept("]"):
                node = ("array", node)
                continue
            node = ("index", node, self._string())
            self._next("]")
        return node

    def _string(self) -> str:
        if self.i >= len(self.toks) or self.toks[self.i][0] != "str":
            raise TsError(f"types.ts: Text erwartet, gefunden {self._peek()!r}")
        return self._next()[1:-1]

    def _list(self, end: str) -> list[tuple]:
        items = [self._type()]
        while self._accept(","):
            items.append(self._type())
        self._next(end)
        return items

    def _primary(self) -> tuple:
        if self._accept("("):
            node = self._type()
            self._next(")")
            return node
        if self._accept("{"):
            return self._members()
        if self._accept("["):
            return ("tuple", self._list("]"))
        if self.i < len(self.toks) and self.toks[self.i][0] == "str":
            return ("literal", self._string())
        name = self._name()
        return ("name", name, self._list(">") if self._accept("<") else [])

    def _members(self) -> tuple:
        fields: dict[str, tuple[bool, tuple]] = {}
        prefixes: dict[str, tuple] = {}
        while not self._accept("}"):
            if self._accept("["):
                self._name()
                self._next(":")
                m = _BROAD.match(self._next())
                if m is None:
                    raise TsError("types.ts: nur Indexsignaturen der Form `anfang_${string}`")
                self._next("]")
                self._next(":")
                prefixes[m.group(1)] = self._type()
            else:
                key = self._name()
                if key in fields:
                    raise TsError(f"types.ts: Feld {key} doppelt")
                required = not self._accept("?")
                self._next(":")
                fields[key] = (required, self._type())
            if not (self._accept(";") or self._accept(",") or self._peek() == "}"):
                if self.i < len(self.toks) and not self.toks[self.i][2]:
                    raise TsError(f"types.ts: Trennzeichen erwartet vor {self._peek()!r}")
        return ("object", fields, prefixes)

    # Auflösen
    def shape(self, name: str) -> Shape:
        if name not in self.decls:
            raise TsError(f"types.ts: Typ {name} fehlt")
        self.visited.add(name)
        if name in self._open:
            raise TsError(f"types.ts: Typ {name} ist rekursiv")
        if name not in self._cache:
            self._open.append(name)
            self._cache[name] = self._eval(self.decls[name])
            self._open.pop()
        return self._cache[name]

    def variants(self, name: str) -> dict[str, Shape]:
        """Name -> Form jeder Variante einer Vereinigung aus benannten Typen."""
        node = self.decls.get(name, ("fehlt",))
        if node[0] != "union" or any(n[0] != "name" or n[2] for n in node[1]):
            raise TsError(f"types.ts: {name} ist keine Vereinigung benannter Typen")
        return {n[1]: self.shape(n[1]) for n in node[1]}

    def columns(self, name: str) -> list[Shape]:
        """Form jeder Stelle eines Tupels."""
        node = self.decls.get(name, ("fehlt",))
        if node[0] != "tuple":
            raise TsError(f"types.ts: {name} ist kein Tupel")
        return [self._eval(n) for n in node[1]]

    def _object(self, node: tuple) -> Obj:
        s = self._eval(node)
        if s.obj is None or s.bases() != {"object"}:
            raise TsError(f"types.ts: Objekt erwartet, gefunden {sorted(s.bases())}")
        return s.obj

    def _keys(self, node: tuple) -> set[str]:
        s = self._eval(node)
        if s.bases() != {"string"} or not s.literals:
            raise TsError("types.ts: Liste fester Schlüssel erwartet")
        return s.literals

    def _eval(self, node: tuple) -> Shape:
        kind = node[0]
        if kind == "literal":
            return Shape({"string"}, {node[1]})
        if kind == "array":
            return Shape(array=self._eval(node[1]))
        if kind == "tuple":
            self.tuples.append(node)
            return Shape(array=union(self._eval(n) for n in node[1]))
        if kind == "union":
            alts = [self._eval(n) for n in node[1]]
            if sum(s.obj is not None for s in alts) > 1:
                self.object_unions.append(node)
            return union(alts)
        if kind == "object":
            fields = {k: (required, self._eval(t)) for k, (required, t) in node[1].items()}
            prefixes = {k: self._without_undefined(t) for k, t in node[2].items()}
            return Shape(obj=Obj(fields, prefixes))
        if kind in ("extends", "and"):
            parts = [self._object(n) for n in (node[1:] if kind == "extends" else node[1])]
            out = Obj()
            for p in parts:  # extends: eigene Felder ersetzen die geerbten
                if p.values is not None or (kind == "and" and set(out.fields) & set(p.fields)):
                    raise TsError("types.ts: Zusammenführung nicht eindeutig")
                out.fields.update(p.fields)
                out.prefixes.update(p.prefixes)
            return Shape(obj=out)
        if kind == "index":
            fields = self._object(node[1]).fields
            if node[2] not in fields:
                raise TsError(f"types.ts: Feld {node[2]} fehlt in {node[1][1]}")
            return fields[node[2]][1]
        return self._named(node[1], node[2])

    def _without_undefined(self, node: tuple) -> Shape:
        alts = node[1] if node[0] == "union" else [node]
        return union(self._eval(n) for n in alts if n != ("name", "undefined", []))

    def _named(self, name: str, args: list[tuple]) -> Shape:
        if not args:
            if name in SCALARS:
                return Shape({name})
            if name in ("true", "false"):
                return Shape({"boolean"})
            return Shape({"any"}) if name == "unknown" else self.shape(name)
        if name == "Partial" and len(args) == 1:
            o = self._object(args[0])
            fields = {k: (False, s) for k, (_, s) in o.fields.items()}
            return Shape(obj=Obj(fields, o.prefixes, o.values, o.record))
        if len(args) == 2:
            if name == "Omit":
                o, drop = self._object(args[0]), self._keys(args[1])
                if drop - set(o.fields):
                    raise TsError(f"types.ts: Omit nennt unbekannte Felder {drop - set(o.fields)}")
                fields = {k: v for k, v in o.fields.items() if k not in drop}
                return Shape(obj=Obj(fields, o.prefixes, o.values, o.record))
            if name == "Exclude":
                return Shape({"string"}, self._keys(args[0]) - self._keys(args[1]))
            if name == "Record":
                value = self._eval(args[1])
                if args[0] == ("name", "string", []):
                    return Shape(obj=Obj(values=value))
                keys = sorted(self._keys(args[0]))
                return Shape(obj=Obj({k: (True, value) for k in keys}, record=True))
        raise TsError(f"types.ts: {name}<…> nicht verstanden")


# Schema ------------------------------------------------------------------------------------


class SchemaShapes:
    def __init__(self, schema: ExportSchema) -> None:
        self.schema = schema
        self.visited: set[str] = set()

    def _owners(self, name: str) -> dict[str, str]:
        d = self.schema.raw["objects"][name]
        self.visited.add(name)
        base = self._owners(d["extends"]) if "extends" in d else {}
        return {**base, **{k: name for part in ("required", "optional") for k in d.get(part, {})}}

    def shape(self, name: str, head: bool = False) -> Shape:
        o = self.schema.head_object(name) if head else self.schema.objects[name]
        if o.variants is not None:
            # Varianten nach einem Feld (Karte nach type, dann scope): wie eine Vereinigung in
            # types.ts, Pflicht ist, was in jeder Variante Pflicht ist
            self.visited.add(name)
            return union(self.shape(n) for n in dict.fromkeys(o.variants[1].values()))
        fields = {k: (k in o.required, self._spec(s)) for k, s in o.keys.items()}
        prefixes = {}
        for rx, spec in o.patterns:
            m = re.match(r"^\^([a-z_]+)", rx.pattern)
            if m is None:
                raise ValueError(f"Muster {rx.pattern} ohne festen Anfang")
            prefixes[m.group(1)] = self._spec(spec)
        return Shape(obj=Obj(fields, prefixes, owners=self._owners(name), name=name))

    def _spec(self, spec: tuple) -> Shape:
        kind, arg = spec
        if kind == "ref":
            return self.shape(arg)
        if kind == "union":
            return union(self._spec(a) for a in arg)
        if kind == "array":
            return Shape(array=self._spec(arg))
        if kind == "map":
            return Shape(obj=Obj(values=self._spec(arg)))
        if arg == "object":
            return Shape(obj=Obj(values=Shape({"any"})))
        return Shape(array=Shape({"any"})) if arg == "array" else Shape({arg})


# Vergleich ---------------------------------------------------------------------------------


def variant_fields(shape: Shape, nested: Iterable[str]) -> dict[str, str]:
    """Feldliste einer Variante, optionale Felder mit «?»: "" für das Objekt selbst, dazu die
    Objekte in den Feldern nested (Liste oder Zuordnung), soweit die Variante sie hat."""

    def names(s: Shape | None) -> str:
        if s is None or s.obj is None or s.obj.values is not None or s.obj.prefixes:
            raise TsError("types.ts: Objekt mit festen Feldern erwartet")
        return " ".join(sorted(k if req else f"{k}?" for k, (req, _) in s.obj.fields.items()))

    out = {"": names(shape)}
    assert shape.obj is not None
    for key in nested:
        if key not in shape.obj.fields:
            continue
        s = shape.obj.fields[key][1]
        if s.obj is not None and s.obj.values is not None:
            s = s.obj.values
        elif s.obj is not None and s.obj.record:
            s = union(v for _, v in s.obj.fields.values())
        out[key] = names(s.array if s.array is not None else s)
    return out


NOT_IN_SCHEMA = "fehlt im Schema"
NOT_IN_TYPES = "fehlt in types.ts"
ONLY_TYPES_OPTIONAL = "nur in types.ts optional"
ONLY_SCHEMA_OPTIONAL = "nur im Schema optional"
TYPE = "Typ"


def compare(ts: Shape, schema: Shape, where: str) -> set[tuple[str, str]]:
    """Abweichungen als (Art, Ort). Ort = Objekt des Schemas und Feld, z. B. «Headline.tiedWith»."""
    out: set[tuple[str, str]] = set()
    if ts.bases() != schema.bases():
        have = "|".join(sorted(ts.bases())), "|".join(sorted(schema.bases()))
        out.add((TYPE, f"{where} (types.ts {have[0]}, Schema {have[1]})"))
    if ts.array is not None and schema.array is not None:
        out |= compare(ts.array, schema.array, f"{where}[]")
    a, b = ts.obj, schema.obj
    if a is None or b is None:
        return out
    if b.values is not None:
        if a.values is not None:
            return out | compare(a.values, b.values, f"{where}{{}}")
        if not a.record or any(required for required, _ in a.fields.values()):
            return out | {(TYPE, f"{where} (types.ts feste Felder, Schema Zuordnung)")}
        return out | compare(union(s for _, s in a.fields.values()), b.values, f"{where}{{}}")
    if a.values is not None:
        return out | {(TYPE, f"{where} (types.ts Zuordnung, Schema feste Felder)")}

    def at(key: str) -> str:
        return f"{b.owners.get(key) or b.name}.{key}"

    out |= {(NOT_IN_SCHEMA, at(k)) for k in a.fields.keys() - b.fields.keys()}
    out |= {(NOT_IN_TYPES, at(k)) for k in b.fields.keys() - a.fields.keys()}
    for key in a.fields.keys() & b.fields.keys():
        (req_ts, s_ts), (req_schema, s_schema) = a.fields[key], b.fields[key]
        if req_ts != req_schema:
            out.add((ONLY_SCHEMA_OPTIONAL if req_ts else ONLY_TYPES_OPTIONAL, at(key)))
        out |= compare(s_ts, s_schema, at(key))
    out |= {(NOT_IN_SCHEMA, at(f"{p}*")) for p in a.prefixes.keys() - b.prefixes.keys()}
    out |= {(NOT_IN_TYPES, at(f"{p}*")) for p in b.prefixes.keys() - a.prefixes.keys()}
    for p in a.prefixes.keys() & b.prefixes.keys():
        out |= compare(a.prefixes[p], b.prefixes[p], at(f"{p}*"))
    return out
