"""Liest aus dem Quelltext von checks/, welche Kennungen mit welchem Schweregrad gemeldet werden.

Für tests/test_checks_codes.py. Der Leser folgt den Hilfsfunktionen der Module: Jede Funktion mit
einem Parameter code reicht ihn an Findings weiter. Findet er zu einem Aufruf keine feste
Kennung, landet der Aufruf in unresolved, und der Test wird rot statt still lückenhaft. Dasselbe
gilt für jeden unbekannten Aufruf mit einer Prüfung (P1, P2, P4, REF) als erstem Argument, z. B. an
einem Findings-Objekt mit anderem Namen, und für ein direkt gebautes Finding.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from checks.findings import CHECKS

CHECKS_DIR = Path(__file__).parents[1] / "checks"
METHODS = {"error": 1, "warning": 1, "info": 1, "add": 2}  # Stelle von code in Findings
RECEIVERS = {"findings", "f", "got"}  # so heissen Findings im Prüfcode
# guard nimmt eine Prüfung, aber keine Kennung (meldet selbst check_aborted), _overridden die Regel
# einer Textdatei
NO_FINDING = {"guard", "_overridden"}
# Zeilen, die __main__.py ohne Finding druckt: «info    P4 text_names_unchecked: …»
PRINTED = re.compile(r"^(error|warning|info) +(?:P\d|REF) ([a-z][a-z0-9_]*):")
# Kein Aufruf mit fester Kennung, sondern Weitergabe eines schon gelesenen Befunds
PASS_THROUGH = {"code", "f.code", "self.code"}
MORE = "f'{code}_more'"  # Sammelzeile, siehe checks/codes.py
# export_schema.py sammelt in _Hits, report() meldet: streng als Fehler, sonst als Hinweis
SCHEMA_HITS = {"error", "info"}
ALWAYS_ERROR = {"schema_person_key"}


@dataclass
class Scan:
    used: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    unresolved: list[str] = field(default_factory=list)


@dataclass
class _Function:
    node: ast.FunctionDef
    params: list[str]


def _functions(tree: ast.AST) -> dict[str, _Function]:
    """Funktionen eines Moduls nach Name, Parameter ohne self."""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            params = [a.arg for a in (*node.args.args, *node.args.kwonlyargs) if a.arg != "self"]
            out[node.name] = _Function(node, params)
    return out


def _literals(expr: ast.expr, scope: ast.AST | None) -> set[str] | None:
    """Feste Werte eines Ausdrucks: Text, «a if x else b», oder eine lokale Variable davon."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return {expr.value}
    if isinstance(expr, ast.IfExp):
        a, b = _literals(expr.body, scope), _literals(expr.orelse, scope)
        return a | b if a and b else None
    if isinstance(expr, ast.Name) and scope is not None:
        found: set[str] = set()
        for value in _bindings(expr.id, scope):
            # Ein einziger nicht lesbarer Zweig macht den ganzen Ausdruck unlesbar
            if value is None or (codes := _literals(value, None)) is None:
                return None
            found |= codes
        return found or None
    return None


def _bindings(name: str, scope: ast.AST, passed: bool = True) -> list[ast.expr | None]:
    """Alle Werte, die scope der Variablen zuweist; None, wo der Wert nicht einzeln dasteht
    (Parameter, Schleife, +=, Entpacken eines Aufrufs). passed=False lässt Parameter und Schleifen
    weg."""
    out: list[ast.expr | None] = []
    paired: set[ast.AST] = set()
    for node in ast.walk(scope):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr) and node.value is not None:
            targets = [node.target]
        else:
            targets = []
        for target in targets:
            pairs = [(target, node.value)]
            if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                pairs = list(zip(target.elts, node.value.elts, strict=True))
            for t, value in pairs:
                if isinstance(t, ast.Name) and t.id == name:
                    out.append(value)
                    paired.add(t)
        if not passed and isinstance(node, ast.For | ast.comprehension):
            paired |= set(ast.walk(node.target))
    for node in ast.walk(scope):
        stored = isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
        param = passed and isinstance(node, ast.arg) and node.arg == name
        if param or (stored and node.id == name and node not in paired):
            out.append(None)
    return out


def _argument(call: ast.Call, position: int, name: str) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return call.args[position] if position < len(call.args) else None


class _Module:
    def __init__(self, path: Path, shared: dict[str, _Function]) -> None:
        self.name = path.name
        self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.functions = _functions(self.tree)
        self.shared = shared  # Hilfsfunktionen anderer Module (search.py nutzt combined._Out)
        self.scope: dict[ast.AST, ast.FunctionDef] = {}
        for node in ast.walk(self.tree):  # von aussen nach innen: die äusserste Funktion gilt
            if isinstance(node, ast.FunctionDef):
                for child in ast.walk(node):
                    self.scope.setdefault(child, node)

    def severities(self, call: ast.Call) -> tuple[ast.expr | None, set[str] | None] | None:
        """(Ausdruck der Kennung, Schweregrade), None: kein Aufruf, der einen Befund meldet."""
        fn = call.func
        if isinstance(fn, ast.Attribute) and ast.unparse(fn.value) == "parser":
            return None  # argparse
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
        scope = self.scope.get(call)
        if name in METHODS and isinstance(fn, ast.Attribute):
            receiver = fn.value
            last = receiver.attr if isinstance(receiver, ast.Attribute) else None
            if (last or getattr(receiver, "id", "")) in RECEIVERS:
                expr = _argument(call, METHODS[name], "code")
                if name != "add":
                    return expr, {name}
                severity = _argument(call, 1, "severity")
                return expr, _literals(severity, scope) if severity is not None else None
            if last is None and getattr(receiver, "id", "") == "hits":
                return _argument(call, 0, "code"), SCHEMA_HITS
        if name == "Finding":  # nur findings.py und text_files.py reichen so einen Befund weiter
            return _argument(call, 2, "code"), None
        if name == "TextFinding":  # text_files.py: Schweregrad aus WARNINGS
            return _argument(call, 5, "code"), {"text_files"}
        helper = self.functions.get(name) or self.shared.get(name)
        if helper is None or "code" not in helper.params:
            check = _argument(call, 0, "check")
            known = isinstance(check, ast.Constant) and check.value in CHECKS
            return (check, None) if known and name not in NO_FINDING else None
        if self.name == "text_files.py":
            return _argument(call, helper.params.index("code"), "code"), {"text_files"}
        if name in NO_FINDING:
            return None
        # Hilfsfunktionen melden nur Fehler; reicht eine code milder weiter, ist das unresolved
        return _argument(call, helper.params.index("code"), "code"), {"error"}


def scan(folder: Path = CHECKS_DIR, warnings: frozenset[str] = frozenset()) -> Scan:
    """warnings: text_files.WARNINGS, dort nur Warnung statt Fehler."""
    paths = [p for p in sorted(folder.glob("*.py")) if p.name != "codes.py"]
    shared: dict[str, _Function] = {}
    for path in paths:
        if path.name == "combined.py":
            shared = {
                n: f for n, f in _functions(ast.parse(path.read_text(encoding="utf-8"))).items()
                if "code" in f.params
            }  # fmt: skip
    out = Scan()
    for path in paths:
        module = _Module(path, shared)
        for node in ast.walk(module.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if m := PRINTED.match(node.value):
                    out.used[m[2]].add(m[1])
            if not isinstance(node, ast.Call) or (hit := module.severities(node)) is None:
                continue
            expr, severities = hit
            text = ast.unparse(expr) if expr is not None else "(fehlt)"
            codes = _literals(expr, module.scope.get(node)) if expr is not None else None
            if codes is None and text in PASS_THROUGH | {MORE}:
                known = path.name in ("findings.py", "export_schema.py", "text_files.py")
                if severities != {"error"} and not known:
                    out.unresolved.append(f"{path.name}:{node.lineno}: {text} nicht als Fehler")
                # Sammelzeilen laufen über schon gemeldete Kennungen, eine Zuweisung ist neu
                elif text == "code" and _bindings(
                    "code", module.scope.get(node, module.tree), False
                ):
                    out.unresolved.append(f"{path.name}:{node.lineno}: code nicht fest")
                continue
            if codes is None or severities is None or codes & set(CHECKS):
                out.unresolved.append(f"{path.name}:{node.lineno}: {text}")
                continue
            for code in codes:
                if severities == {"text_files"}:
                    out.used[code].add("warning" if code in warnings else "error")
                elif code in ALWAYS_ERROR:
                    out.used[code].add("error")
                else:
                    out.used[code] |= severities
    return out
