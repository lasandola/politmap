"""Kaputte Dateien überspringen statt abstürzen (checks/verify.py, checks/export_schema.py).

Findet das Schema in einer Datei einen Typfehler (oder fehlt ein Feld, ohne das keine
Rechenprüfung laufen kann), fallen die Rechen- und Invariantenprüfungen genau dieser Datei weg:
Der Schemafehler bleibt ein Fehler, ein Hinweis checks_skipped nennt, was nicht lief, und die
übrigen Dateien werden voll geprüft. Mutationsprobe: Ohne das Überspringen bricht run() hier mit
TypeError, KeyError oder AttributeError ab.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_checks_schema import example

from checks.findings import Findings
from checks.heads import DROPPED
from checks.verify import run

SCHEMA_CODES = {"schema_missing_key", "schema_unknown_key", "schema_type", "schema_person_key"}
OWN = SCHEMA_CODES | {"checks_skipped"}  # die einzigen Befunde einer übersprungenen Datei


def _write(folder: Path, name: str, doc: object) -> None:
    (folder / name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _about(findings: Findings, label: str) -> list:
    return [f for f in findings.items if f.where == label or f.where.startswith(f"{label}: ")]


def _votes_as_object(doc: dict) -> None:
    doc["votes"] = {"v1": doc["votes"][0]}


def _seats_null(doc: dict) -> None:
    doc["groups"][0]["seats"] = None


def _counted_text(doc: dict) -> None:
    doc["totals"]["counted"] = str(doc["totals"]["counted"])


BROKEN = {
    "session_counted_text": ("session", "nr-5216", _counted_text, "totals.counted", "string"),
    "session_votes_object": ("session", "nr-5216", _votes_as_object, "votes", "object"),
    "session_seats_null": ("session", "nr-5216", _seats_null, "groups[].seats", "null"),
    "legislature_counted_text": ("legislature", "nr-leg52", _counted_text, "totals.counted",
                                 "string"),
    "legislature_votes_object": ("legislature", "nr-leg52", _votes_as_object, "votes", "object"),
    "legislature_seats_null": ("legislature", "nr-leg52", _seats_null, "groups[].seats", "null"),
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_broken_report_is_skipped(tmp_path, name):
    kind, rid, mutate, path, actual = BROKEN[name]
    doc = example(kind, rid)
    mutate(doc)
    _write(tmp_path, f"{rid}.json", doc)
    # Kopfdatei des kaputten Berichts: kein head_orphan, kein head_mismatch
    _write(tmp_path, f"{rid}.head.json", {k: v for k, v in doc.items() if k not in DROPPED})
    _write(tmp_path, "nr-5215.json", example("session", "nr-5215"))
    findings, _ = run([tmp_path], None, tmp_path / "out")  # kein Traceback
    assert not findings.ok
    schema = [f for f in _about(findings, rid) if f.code == "schema_type"]
    assert [(f.severity, f.where, f.actual) for f in schema] == [
        ("error", f"{rid}: {path}", actual)
    ]
    skipped = [f for f in findings.items if f.code == "checks_skipped"]
    assert [(f.severity, f.where, f.actual) for f in skipped] == [
        ("info", f"{rid}: {path}", actual)
    ]
    assert "Nachrechnung" in skipped[0].message and skipped[0].expected
    # vom kaputten Bericht nur Schema und Hinweis, keine Folgefehler der Rechenprüfungen
    assert {f.code for f in _about(findings, rid)} == {"schema_type", "checks_skipped"}
    # die Kopfdatei prüft nur das Schema (sie trägt denselben Typfehler), kein Vergleich
    head = {f.code for f in findings.items if f.where.startswith(f"{rid}.head.json")}
    assert head <= SCHEMA_CODES and not {"head_orphan", "head_mismatch"} & findings.codes()
    assert "check_aborted" not in findings.codes()
    # der andere Bericht wird voll geprüft (Invarianten aus invariants.py)
    assert "totals_sum" in {f.code for f in _about(findings, "nr-5215")}
    report = json.loads((tmp_path / "out" / "pruefbericht.json").read_text("utf-8"))
    assert report["ok"] is False


@pytest.mark.parametrize(
    ("mutate", "path", "actual"),
    [
        (lambda i: i["legislatures"][0].__setitem__("sessions", {"x": {}}),
         "legislatures[].sessions", "object"),
        (lambda i: i.__setitem__("topics", "x"), "topics", "string"),
        (lambda i: i["legislatures"].__setitem__(0, "x"), "legislatures[]", "string"),
    ],
)  # fmt: skip
def test_broken_index_is_skipped(tmp_path, mutate, path, actual):
    index = example("index")
    mutate(index)
    _write(tmp_path, "index-nr.json", index)
    _write(tmp_path, "index-sr.json", example("index"))
    _write(tmp_path, "nr-5216.json", example("session", "nr-5216"))
    _write(tmp_path, "sr-5216.json", example("session", "sr-5216"))
    findings, _ = run([tmp_path], None, None)
    assert not findings.ok
    assert {(f.code, f.where) for f in _about(findings, "index-nr.json")} == {
        ("schema_type", f"index-nr.json: {path}"),
        ("checks_skipped", f"index-nr.json: {path}"),
    }
    # der andere Index und die Berichte werden geprüft
    assert "index_mismatch" in {f.code for f in _about(findings, "index-sr.json")}
    assert "totals_sum" in {f.code for f in _about(findings, "nr-5216")}


def test_index_with_skipped_report(tmp_path):
    """Index gegen einen übersprungenen Bericht: Hinweis index_not_checked, kein Absturz."""
    rep = example("session", "nr-5216")
    rep["votes"] = "x"
    index = example("index")
    index["council"] = "nr"
    index["legislatures"][0]["sessions"][0]["id"] = "nr-5216"
    _write(tmp_path, "nr-5216.json", rep)
    _write(tmp_path, "index-nr.json", index)
    findings, _ = run([tmp_path], None, None)
    assert "index_not_checked" in findings.codes("info")
    assert {f.code for f in _about(findings, "nr-5216")} == {"schema_type", "checks_skipped"}


def test_combined_folder_skipped_with_broken_report(tmp_path):
    """Dateien beider Räte aus unvollständigen Berichten: nicht nachgerechnet, mit Hinweis."""
    rep = example("session", "nr-5216")
    _seats_null(rep)
    _write(tmp_path, "nr-5216.json", rep)
    _write(tmp_path, "sr-5216.json", example("session", "sr-5216"))
    _write(tmp_path, "session-5216.json", example("sessionBoth"))
    findings, meta = run([tmp_path], None, None)
    folder = [f for f in findings.items if f.where == str(tmp_path)]
    assert [(f.severity, f.code, f.actual) for f in folder] == [
        ("info", "checks_skipped", ["nr-5216.json"])
    ]
    assert meta["combined"] == []
    assert not {c for c in findings.codes() if c.startswith(("session_both", "combined_"))}


def test_missing_core_field_is_skipped(tmp_path):
    """Ohne id oder council läuft keine Rechenprüfung: übersprungen, Bericht unter Dateinamen."""
    no_id = example("session", "nr-5216")
    no_id.pop("id")
    no_council = example("session", "nr-5215")
    no_council.pop("council")
    _write(tmp_path, "nr-5216.json", no_id)
    _write(tmp_path, "nr-5216.head.json", {k: v for k, v in no_id.items() if k not in DROPPED})
    _write(tmp_path, "nr-5215.json", no_council)
    findings, _ = run([tmp_path], None, None)
    skipped = {(f.severity, f.where) for f in findings.items if f.code == "checks_skipped"}
    assert skipped == {("info", "nr-5216: id"), ("info", "nr-5215: council")}
    assert {(f.code, f.where) for f in findings.errors()} == {
        ("schema_missing_key", "nr-5216: id"),
        ("schema_missing_key", "nr-5216.head.json: id"),  # Kopf: nur das Schema
        ("schema_missing_key", "nr-5215: council"),
    }


def test_report_named_file_without_votes_is_not_dropped(tmp_path):
    """Datei mit Berichtsnamen, aber kein Bericht: früher still übergangen, jetzt gemeldet."""
    doc = example("session", "nr-5216")
    doc.pop("votes")
    _write(tmp_path, "nr-5216.json", doc)
    _write(tmp_path, "nr-5215.json", [])
    findings, _ = run([tmp_path], None, None)
    errors = {(f.code, f.where) for f in findings.errors()}
    assert ("schema_missing_key", "nr-5216: votes") in errors
    skipped = {(f.severity, f.where) for f in findings.items if f.code == "checks_skipped"}
    # [] hat keinen Regelstand: Schema nur Hinweis, darum das Überspringen ein Fehler
    assert skipped == {("info", "nr-5216: votes"), ("error", "nr-5215: (Datei)")}


def test_older_rules_skip_is_an_error(tmp_path):
    """Älterer Regelstand: Schemabefunde nur Hinweise. Fällt die Datei weg, ist das ein Fehler,
    sonst würde der Bericht durch das Überspringen grün."""
    doc = example("session", "nr-5216", version="0.0.1")
    doc["totals"] = "x"
    _write(tmp_path, "nr-5216.json", doc)
    findings, _ = run([tmp_path], None, None, allow_old_rules=True)
    assert not findings.ok
    assert [(f.code, f.where, f.expected, f.actual) for f in findings.errors()] == [
        ("checks_skipped", "nr-5216: totals", "#Totals", "string")
    ]
    assert ("schema_type", "nr-5216: totals") in {
        (f.code, f.where) for f in findings.items if f.severity == "info"
    }


def test_older_rules_crash_is_an_error(tmp_path):
    """Älterer Regelstand, Typfehler ausserhalb der Kernfelder: Die Prüfung läuft und bricht
    ab. Das wird ein Fehler check_aborted mit Ort im Prüfcode, der andere Bericht läuft weiter."""
    doc = example("session", "nr-5216", version="0.0.1")
    _seats_null(doc)
    _write(tmp_path, "nr-5216.json", doc)
    _write(tmp_path, "nr-5215.json", example("session", "nr-5215"))
    findings, _ = run([tmp_path], None, None, allow_old_rules=True)
    aborted = [f for f in findings.errors() if f.code == "check_aborted"]
    assert [f.where for f in aborted] == ["nr-5216"]
    assert "TypeError in invariants.py" in aborted[0].message
    assert "totals_sum" in {f.code for f in _about(findings, "nr-5215")}


def test_guard_only_catches_structure_errors():
    f = Findings()
    assert f.guard("P4", "x", "Probe", lambda: 1) == 1
    assert f.guard("P4", "x", "Probe", lambda: {}["a"]) is None
    assert [(x.code, x.where, x.actual) for x in f.errors()] == [("check_aborted", "x", "'a'")]
    with pytest.raises(OSError):
        f.guard("P4", "x", "Probe", lambda: (_ for _ in ()).throw(OSError("disk")))
