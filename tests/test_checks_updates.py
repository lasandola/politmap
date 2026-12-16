"""Zeitplan im Export: updates.checks (config/schedule.yaml, Block checks).

Schema (checks/schema/export.json, Objekt UpdateChecks) und Werte (checks/invariants.py,
updates_checks). Jede Prüfung hat eine Mutationsprobe: Ein absichtlich falscher Wert wird rot.
"""

from __future__ import annotations

import copy

import pytest
import yaml

from checks.config import CONFIG, load_rules, load_tolerances
from checks.export_schema import ExportSchema
from checks.findings import Findings
from checks.invariants import check_report

SCHEMA = ExportSchema()
RULES = load_rules()
SCHEDULE = yaml.safe_load((CONFIG / "schedule.yaml").read_text(encoding="utf-8"))
# Werte aus config/schedule.yaml, Schlüssel wie im Export
CHECKS = {
    "intervalMinutes": SCHEDULE["checks"]["interval_minutes"],
    "from": SCHEDULE["checks"]["from"],
    "until": SCHEDULE["checks"]["until"],
    "nightGraceMinutes": SCHEDULE["checks"]["night_grace_minutes"],
}
UPDATES = {
    "timezone": SCHEDULE["timezone"],
    "duringSession": list(SCHEDULE["session_times"]),
    "afterSessionEnd": True,
    "outsideSession": {"isoWeekday": SCHEDULE["weekly"]["weekday"],
                       "time": SCHEDULE["weekly"]["time"]},
    "onlyWithPassedChecks": True,
    "scheduleVersion": str(SCHEDULE["version"]),
}  # fmt: skip


def _schema_hits(updates: dict) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for code, path in SCHEMA.validate(updates, SCHEMA.objects["Updates"]).items:
        out.setdefault(code, set()).add(path)
    return out


def test_schema_without_checks_passes():
    """Optional: ältere Exporte und Exporte ohne Block checks bleiben gültig."""
    assert _schema_hits(copy.deepcopy(UPDATES)) == {}


def test_schema_with_checks_passes():
    assert _schema_hits({**UPDATES, "checks": dict(CHECKS)}) == {}


@pytest.mark.parametrize("key", list(CHECKS))
def test_schema_missing_key(key):
    block = dict(CHECKS)
    block.pop(key)
    assert _schema_hits({**UPDATES, "checks": block}) == {"schema_missing_key": {f"checks.{key}"}}


@pytest.mark.parametrize(
    ("key", "value"),
    [("intervalMinutes", "15"), ("nightGraceMinutes", None), ("from", 8), ("until", ["23:00"])],
)
def test_schema_wrong_type(key, value):
    block = {**CHECKS, key: value}
    assert _schema_hits({**UPDATES, "checks": block}) == {"schema_type": {f"checks.{key}"}}


def test_schema_checks_not_an_object():
    assert _schema_hits({**UPDATES, "checks": 15}) == {"schema_type": {"checks"}}


def test_schema_unknown_key_in_checks():
    block = {**CHECKS, "weekdays": [1, 2]}
    assert _schema_hits({**UPDATES, "checks": block}) == {"schema_unknown_key": {"checks.weekdays"}}


# Werte: ganze Minuten > 0, Uhrzeit HH:MM ---------------------------------------------------


def _report(updates: dict | None) -> dict:
    rep = {
        "id": "nr-5216", "kind": "session", "council": "NR", "groups": [], "votes": [],
        "totals": {"votes": 0, "counted": 0, "filtered": 0}, "minVotes": RULES.min_counted_votes,
        "source": {"name": "Parlamentsdienste", "downloadedAt": "2026-12-14T19:00:00+00:00",
                   "snapshot": "x", "rulesVersion": RULES.version},
    }  # fmt: skip
    if updates is not None:
        rep["updates"] = updates
    return rep


def _value_findings(updates: dict | None) -> list:
    f = Findings()
    check_report(_report(updates), RULES, load_tolerances(), 200, f)
    return [x for x in f.items if x.code == "updates_checks"]


def test_values_from_schedule_pass():
    assert _value_findings({**UPDATES, "checks": dict(CHECKS)}) == []
    assert _value_findings(dict(UPDATES)) == []
    assert _value_findings(None) == []


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("intervalMinutes", 0),
        ("intervalMinutes", -15),
        ("intervalMinutes", 15.5),
        ("intervalMinutes", True),
        ("nightGraceMinutes", 0),
        ("nightGraceMinutes", 90.0),
        ("from", "8:00"),
        ("from", "24:00"),
        ("until", "23:60"),
        ("until", "23:00:00"),
        ("until", " 23:00"),
    ],
)
def test_values_mutation(key, value):
    hits = _value_findings({**UPDATES, "checks": {**CHECKS, key: value}})
    assert [(x.severity, x.where) for x in hits] == [("error", f"nr-5216: updates.checks.{key}")]
    assert hits[0].actual == value
    assert hits[0].expected == ("HH:MM" if key in ("from", "until") else "ganze Zahl > 0")


def test_values_wrong_type_left_to_schema():
    """Fehlender Schlüssel meldet nur das Schema; ein Text als Minuten auch die Werteprüfung."""
    block = dict(CHECKS)
    block.pop("from")
    assert _value_findings({**UPDATES, "checks": block}) == []
    hits = _value_findings({**UPDATES, "checks": {**CHECKS, "intervalMinutes": "15"}})
    assert [x.where for x in hits] == ["nr-5216: updates.checks.intervalMinutes"]
