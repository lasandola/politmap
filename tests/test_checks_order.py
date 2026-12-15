"""Feste Fraktionsfolge und Fraktionscodes nur aus config/ (Supervision M4.4).

`display.group_order` führt auch frühere Codes (BD, C, CE, M-CEB). Fraktionen der Folge, die
in einem Bericht nicht vorkommen, dürfen keinen Befund auslösen; die Prüfung kennt keine
festen Codes ausser den Fraktionslosen der Schnittstelle (methode.md, Daten).
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest
import yaml

from checks.config import CONFIG, Rules, load_rules, load_tolerances
from checks.findings import Findings
from checks.invariants import check_report
from checks.majority_side import expected_majority_side
from checks.patterns import in_display_order, rank_patterns
from checks.raw import NO_GROUP
from checks.verify import run

RULES = load_rules()
ORDER = list(RULES.raw["display"]["group_order"])
GROUPS_YAML = yaml.safe_load((CONFIG / "groups.yaml").read_text(encoding="utf-8"))
CODES = {k for k, v in GROUPS_YAML.items() if isinstance(v, dict)}
DISPLAY_CODES = {"display_order_rule", "display_order_missing", "display_order_sides"}
EXPORTS = Path("web/public/data/sessions")


def test_group_codes_only_from_config():
    """Kein Fraktionscode als Text im Prüfcode: Folge aus rules.yaml, Codes aus den Daten."""
    known = CODES | set(ORDER) | {RULES.positive_group}
    hits = []
    for f in sorted(Path("checks").glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and node.value in known:
                hits.append(f"{f.name}:{node.lineno} {node.value!r}")
    assert hits == []
    assert NO_GROUP not in known  # Fraktionslose sind kein Fraktionscode


def test_every_code_of_groups_yaml_in_display_order():
    """rules.yaml display.group_order: «Jeder Code aus config/groups.yaml muss hier stehen»."""
    assert sorted(CODES - set(ORDER)) == []
    assert len(ORDER) == len(set(ORDER))


# Sechs Fraktionen wie in Legislatur 52: Codes der Folge ohne Fraktion im Bericht
PRESENT = [
    ("S", -0.4, "left", 41), ("G", -0.35, "left", 23), ("GL", -0.1, "left", 10),
    ("M-E", 0.1, "center", 31), ("RL", 0.3, "right", 28), ("V", 0.6, "right", 67),
]  # fmt: skip


def _report(order: list[str]) -> dict:
    groups = [
        {"code": c, "seats": s, "axisPosition": x, "axisOrder": i, "side": side}
        for i, (c, x, side, s) in enumerate(PRESENT)
    ]
    return {
        "id": "nr-5216", "kind": "session", "council": "NR", "groups": groups,
        "displayOrder": order, "axis": {"centerGroup": "M-E"}, "votes": [],
        "totals": {"votes": 0, "counted": 0, "filtered": 0}, "minVotes": RULES.min_counted_votes,
        "source": {"name": "Parlamentsdienste", "downloadedAt": "2026-12-14T19:00:00+00:00",
                   "snapshot": "x", "rulesVersion": RULES.version},
    }  # fmt: skip


def _display_findings(rep: dict, rules: Rules = RULES) -> set[tuple[str, str]]:
    f = Findings()
    check_report(rep, rules, load_tolerances(), 200, f)
    return {(x.severity, x.code) for x in f.items if x.code in DISPLAY_CODES}


def test_codes_of_the_order_absent_from_report_are_fine():
    assert set(ORDER) - {c for c, *_ in PRESENT}  # die Folge hat Codes ohne Fraktion
    assert _display_findings(_report(ORDER)) == set()


@pytest.mark.parametrize(
    ("order", "codes"),
    [
        ([c for c in ORDER if c != "RL"], {"display_order_rule", "display_order_missing"}),
        ([c for c in ORDER if c in {g for g, *_ in PRESENT}], {"display_order_rule"}),
        (list(reversed(ORDER)), {"display_order_rule"}),
    ],
)
def test_display_order_mutation_is_red(order, codes):
    assert {c for s, c in _display_findings(_report(order)) if s == "error"} == codes


def test_display_order_sides_with_absent_codes():
    """Seiten laufen entlang der Folge nur über die vorhandenen Fraktionen: GL rechts der
    Mitte, aber in der Folge davor, ergibt die Warnung (Codes ohne Fraktion stören nicht)."""
    rep = _report(ORDER)
    gl = next(g for g in rep["groups"] if g["code"] == "GL")
    gl.update(axisPosition=0.2, side="right")
    for i, g in enumerate(sorted(rep["groups"], key=lambda g: g["axisPosition"])):
        g["axisOrder"] = i
    assert _display_findings(rep) == {("warning", "display_order_sides")}


def test_order_of_groups_with_earlier_codes():
    """Muster und Seiten der Mehrheit ordnen nach der ganzen Folge aus rules.yaml."""
    order = tuple(ORDER)
    assert in_display_order({"V", "M-CEB", "S", "BD"}, order) == ["S", "BD", "M-CEB", "V"]
    assert in_display_order({"V", "XY", "G"}, order) == ["G", "V", "XY"]
    counts = {frozenset({"BD", "V"}): 3, frozenset({"M-CEB", "V"}): 3}
    assert rank_patterns(counts, order, 2) == [frozenset({"BD", "V"}), frozenset({"M-CEB", "V"})]
    groups = [{"code": c, "seats": s, "side": side} for c, _, side, s in PRESENT]
    ms = expected_majority_side(groups, [], ORDER, True)
    assert ms["left"]["groups"] == ["G", "S", "GL"] and ms["right"]["groups"] == ["RL", "V"]


def test_real_report_with_full_order_passes(tmp_path):
    """Echter Bericht mit der ganzen Folge (frühere Codes ohne Fraktion): kein Fehler, auch
    nicht in Mustern, Seite der Mehrheit und Themenfeldern. Nur mit lokalen Exporten."""
    files = sorted(EXPORTS.glob("sr-[0-9]*.json"))
    files = [f for f in files if not f.name.endswith(".head.json")]
    if not files:
        pytest.skip("keine lokalen Exporte (cd web && npm run fetch-data)")
    rep = json.loads(max(files, key=lambda f: int(f.stem.split("-")[1])).read_text())
    doc = copy.deepcopy(rep)
    doc["displayOrder"] = ORDER
    doc["source"]["rules"]["display"]["group_order"] = ORDER
    path = tmp_path / f"{doc['id']}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    findings, _ = run([path], None, None, rules_from_exports=True)
    assert findings.errors() == []
    assert not {x.code for x in findings.items} & DISPLAY_CODES
