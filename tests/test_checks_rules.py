"""Regeln der Dateien beider Räte pro Legislatur (docs/methode.md, «Regelversion der Dateien»)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from test_checks_stories import _folder, _reports, _write_stories
from test_checks_stories import _load as _load_stories

from checks.combined import check_combined, folder_rules, load_derived
from checks.config import Rules, load_rules
from checks.findings import Findings
from checks.leg_rules import legislature_rules
from checks.stories import check_stories
from checks.verify import _combined_documents, load_exports

NOW = load_rules()


def _source(version: str, rules: dict | None) -> dict:
    source = {"rulesVersion": version}
    if rules is not None:
        source["rules"] = {"version": version, **rules}
    return source


def _doc(leg: object, version: str = "0.18.0", rules: dict | None = None) -> dict:
    return {"legislature": leg, "source": _source(version, {} if rules is None else rules)}


BLOCKS = {"stories": {"quiet_below": 9}, "scale": {"digits": 1}, "stand": {"x": 1}}


def test_example_a_missing_block_from_current_rules():
    """Nur Legislatur 52 mit 0.17.0, ohne Block stand: Stories 0.17.0, Stand aktuell."""
    rules = {k: v for k, v in BLOCKS.items() if k != "stand"}
    got = legislature_rules({"nr-5216.json": _doc(52, "0.17.0", rules)}, NOW)
    assert got.problems == []
    stories, stand = got.stories(52), got.stand()
    assert (stories.version, stories.raw["stories"]) == ("0.17.0", BLOCKS["stories"])
    assert stories.raw["scale"] == BLOCKS["scale"]
    assert (stand.version, stand.raw["stand"]) == (NOW.version, NOW.raw["stand"])


def test_missing_scale_alone_keeps_stories_version():
    rules = {"stories": BLOCKS["stories"]}
    stories = legislature_rules({"nr-1.json": _doc(52, "0.17.0", rules)}, NOW).stories(52)
    assert stories.version == "0.17.0" and stories.raw["scale"] == NOW.raw["scale"]


def test_example_b_two_legislatures():
    """52 mit 0.18.0, 53 mit 0.19.0: Stories je Legislatur, Stand überall aus der neusten."""
    docs = {
        "nr-5216.json": _doc(52, "0.18.0", BLOCKS),
        "sr-5301.json": _doc(53, "0.19.0", {**BLOCKS, "stand": {"x": 2}}),
        "nr-leg52.json": _doc(52, "0.18.0", BLOCKS),
    }
    got = legislature_rules(docs, NOW)
    assert got.problems == [] and got.newest == 53
    assert (got.stories(52).version, got.stories(53).version) == ("0.18.0", "0.19.0")
    assert (got.stand().version, got.stand().raw["stand"]) == ("0.19.0", {"x": 2})


def test_same_version_other_content_between_legislatures_is_allowed():
    docs = {"nr-5216.json": _doc(52), "nr-5301.json": _doc(53, rules=BLOCKS)}
    assert legislature_rules(docs, NOW).problems == []


@pytest.mark.parametrize(
    ("other", "where"),
    [
        (_doc(52, "0.19.0", BLOCKS), "sr-5216.json: source.rulesVersion"),  # Beispiel (c)
        (_doc(52, "0.18.0", {**BLOCKS, "scale": {"digits": 2}}),
         "sr-5216.json: source.rules.scale.digits"),
        (_doc(52, "0.18.0", {**BLOCKS, "stand": {"x": 1, "y": None}}),
         "sr-5216.json: source.rules.stand.y"),
        ({"legislature": 52, "source": {"rulesVersion": "0.18.0"}}, "sr-5216.json: source.rules"),
        ({"legislature": 52, "source": {"rulesVersion": "0.18.0", "rules": {}}},
         "sr-5216.json: source.rules"),
        (_doc(None, "0.18.0", BLOCKS), "sr-5216.json: legislature"),
        ({"legislature": 53, "source": {"rulesVersion": "0.18.0", "rules": {"version": "0.1.0"}}},
         "sr-5216.json: source.rules.version"),
    ],
)  # fmt: skip
def test_contradictions_are_problems(other, where):
    docs = {"nr-5216.json": _doc(52, "0.18.0", BLOCKS), "sr-5216.json": other}
    problems = legislature_rules(docs, NOW).problems
    assert [p.where.startswith(where) for p in problems] == [True], problems


def test_key_order_is_no_difference_but_list_order_is():
    a = {"stories": {"a": 1, "b": [1, 2]}}
    same = {"stories": {"b": [1, 2], "a": 1}}
    lists = {"stories": {"a": 1, "b": [2, 1]}}
    docs = {"nr-1.json": _doc(52, rules=a)}
    assert legislature_rules({**docs, "sr-1.json": _doc(52, rules=same)}, NOW).problems == []
    assert len(legislature_rules({**docs, "sr-1.json": _doc(52, rules=lists)}, NOW).problems) == 1


# Mit Dateien ---------------------------------------------------------------------------------


def _old_rules(quiet_below: int = 1) -> dict:
    """Regeln eines Berichts mit 0.17.0: eigene Werte für die Stories, ohne Block stand. Der
    Block stories hat das Format bis 0.19.0 (max_also, ohne max_week_decisions)."""
    raw = copy.deepcopy(NOW.raw)
    raw.pop("stand")
    raw["version"] = "0.17.0"
    raw["stories"].pop("max_week_decisions")
    raw["stories"].update(quiet_below=quiet_below, max_also=8, max_session_decisions=8)
    return raw


@pytest.fixture
def export(tmp_path: Path) -> Path:
    reports = _reports()
    for r in reports.values():
        r["source"].update(rulesVersion="0.17.0", rules=_old_rules())
    return _folder(tmp_path, reports)


def _check(folder: Path) -> Findings:
    by_path: dict[Path, dict] = {}
    load_exports([folder], by_path)
    f = Findings()
    for d in load_derived([folder]):
        reps = check_combined(d, by_path, f)
        check_stories(d, reps, f, folder_rules(folder, by_path))
    return f


def _edit(path: Path, fn) -> None:
    doc = json.loads(path.read_text("utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def test_stories_use_rules_of_the_reports(export):
    doc = _load_stories(export)
    assert (doc["rulesVersion"], doc["rules"]["quietBelow"]) == ("0.17.0", 1)
    codes = _check(export).codes("error")
    assert not {c for c in codes if c.startswith("stories") or c == "combined_rules"}
    # Mit der aktuellen rules.yaml gerechnet (wie combine vor dem 22.12.2026): rot
    path = export / "stories-5216.json"
    _edit(path, lambda d: d.update(rulesVersion=NOW.version))
    assert "stories_mismatch" in _check(export).codes("error")
    _edit(path, lambda d: d.update(rulesVersion="0.17.0"))
    _edit(path, lambda d: d["rules"].update(quietBelow=NOW.raw["stories"]["quiet_below"]))
    assert "stories_mismatch" in _check(export).codes("error")


def test_example_d_old_block_keeps_old_format(export):
    """Code mit 0.20.0, Legislatur 52 mit älteren Regeln: Stories im Format bis 0.19.0, bis
    beide Räte neu gerechnet sind; danach mit denselben Berichten im neuen Format."""
    doc = _load_stories(export)
    assert "max_week_decisions" in NOW.raw["stories"]
    assert doc["rules"]["maxAlso"] == 8 and "maxWeekDecisions" not in doc["rules"]
    assert [s["kind"] for s in doc["stacks"]] == ["day"] * 4 + ["sofar"]
    assert [c["type"] for c in doc["stacks"][-1]["cards"]] == [
        "overview", "sessionDecisions", "pattern"]  # fmt: skip
    assert not {c for c in _check(export).codes("error") if c.startswith("stories")}
    # neu gerechnet: Regeln der Berichte mit max_week_decisions, die alte Datei ist rot
    for name in ("nr-5216.json", "sr-5216.json"):
        _edit(export / name, lambda d: d["source"].update(rulesVersion=NOW.version,
                                                          rules=NOW.raw))  # fmt: skip
    assert "stories_layout" in _check(export).codes("error")
    _write_stories(export)
    doc = _load_stories(export)
    assert doc["rulesVersion"] == NOW.version and "maxAlso" not in doc["rules"]
    assert [s["kind"] for s in doc["stacks"]] == ["day"] * 4 + ["week"] * 2 + ["sofar"]
    assert not {c for c in _check(export).codes("error") if c.startswith("stories")}


def test_conflict_within_legislature_is_error_without_traceback(export):
    def newer(doc):
        doc["source"].update(rulesVersion=NOW.version, rules=NOW.raw)

    _edit(export / "sr-5216.json", newer)
    f = _check(export)
    hit = next(x for x in f.items if x.code == "combined_rules")
    assert (hit.severity, hit.expected, hit.actual) == ("error", "0.17.0", NOW.version)

    def other(doc):
        doc["source"].update(rulesVersion="0.17.0", rules=_old_rules(quiet_below=2))

    _edit(export / "sr-5216.json", other)
    hit = next(x for x in _check(export).items if x.code == "combined_rules")
    assert hit.where.endswith("sr-5216.json: source.rules.stories.quiet_below")
    assert (hit.expected, hit.actual) == ("1", "2")


def test_conflict_without_derived_files_is_warning(export):
    for p in export.iterdir():
        if p.is_file() and not p.name.startswith(("nr-", "sr-")):
            p.unlink()
    for p in (export / "businesses").glob("*"):
        p.unlink()
    _edit(export / "sr-5216.json", lambda d: d["source"].update(rulesVersion="0.1.0", rules={}))
    f = _check(export)
    assert "combined_rules" in f.codes("warning") and f.ok


# max_also: Ohne max_week_decisions braucht der Block max_also, fehlen beide, bricht combine ab
@pytest.mark.parametrize("missing", ["decision_classes", "yes_means_adopt_text", "max_also"])
def test_incomplete_stories_block_is_error(export, missing):
    for name in ("nr-5216.json", "sr-5216.json"):
        _edit(export / name, lambda d: d["source"]["rules"]["stories"].pop(missing))
    assert "stories_input" in _check(export).codes("error")


def test_incomplete_stand_block_is_error(export):
    for name in ("nr-5216.json", "sr-5216.json"):
        _edit(export / name, lambda d: d["source"]["rules"].update(stand={"settled_status": []}))
    assert "stand_rules" in _check(export).codes("error")


def test_schema_stays_strict_for_older_rules(export):
    """rulesVersion der Stories ist oft älter als rules.yaml: Das Schema gilt trotzdem streng."""
    _write_stories(export)
    by_path: dict[Path, dict] = {}
    load_exports([export], by_path)
    docs = _combined_documents(load_derived([export]), by_path, NOW.version)
    strict = {name: s for name, _, s in docs}
    assert strict["stories-5216.json"] is True


def test_display_order_from_rules_of_the_report():
    from checks.invariants import _check_display_order

    old = copy.deepcopy(NOW.raw)
    old["version"], old["display"]["group_order"] = "0.17.0", ["S", "V"]
    rep = {"source": {"rulesVersion": "0.17.0", "rules": old}, "displayOrder": ["S", "V"]}
    codes: list[str] = []

    def check(rep: dict, rules: Rules) -> list[str]:
        codes.clear()
        _check_display_order(rep, {"S": {}, "V": {}}, rules, "nr-1", Findings(),
                             lambda code, *a, **kw: codes.append(code))  # fmt: skip
        return list(codes)

    assert check(rep, NOW) == []
    assert check({**rep, "displayOrder": NOW.group_order}, NOW) == ["display_order_rule"]
