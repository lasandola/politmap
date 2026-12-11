"""Schneller Modus von checks verify (--latest-session): nur der neuste Sessionsbericht pro Rat.

Für den Pre-commit-Hook: wenige Sekunden ohne Rohdaten statt der ganzen Legislatur.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_checks_schema import example

from checks.config import load_rules
from checks.findings import Findings
from checks.heads import DROPPED
from checks.verify import latest_session_files, run

# Befunde, die mehrere Berichte brauchen: im schnellen Modus nie Fehler, wenn Berichte fehlen
CROSS_REPORT = {"head_orphan", "head_missing", "index_mismatch", "scope_sum", "no_reports"}


def _write(folder: Path, name: str, doc: object) -> None:
    (folder / name).write_text(json.dumps(doc), encoding="utf-8")


def _report(folder: Path, rid: str, kind: str = "session", head: bool = True) -> dict:
    doc = example(kind, rid)
    _write(folder, f"{rid}.json", doc)
    if head:
        _write(folder, f"{rid}.head.json", {k: v for k, v in doc.items() if k not in DROPPED})
    return doc


def _index(council: str, reports: list[dict], legislature: str) -> dict:
    """Index, dessen Angaben zu den Sessionen den Berichten gleichen."""
    rules = load_rules()
    index = example("index")
    index.update(council=council, minVotes=rules.min_counted_votes,
                 minGroupSize=rules.min_members(council.upper()))  # fmt: skip
    leg = index["legislatures"][0]
    leg["id"] = legislature
    keys = ("id", "council", "title", "start", "end", "status", "legislature", "sessionType")
    leg["sessions"] = [
        {**{k: r[k] for k in keys}, "axisBasis": r["axisBasis"],
         "counted": sum(not v["filtered"] for v in r["votes"])}
        for r in reports
    ]  # fmt: skip
    return index


@pytest.fixture
def export(tmp_path: Path) -> Path:
    sessions = [_report(tmp_path, rid) for rid in ("nr-5214", "nr-5215", "nr-5216")]
    _report(tmp_path, "sr-5215")
    _report(tmp_path, "nr-leg52", "legislature")
    _report(tmp_path, "nr-leg52-t1", "topic", head=False)
    _write(tmp_path, "index-nr.json", _index("nr", sessions, "nr-leg52"))
    _write(tmp_path, "index.json", {"sessions": []})
    return tmp_path


def test_selects_newest_session_per_council(export):
    f = Findings()
    chosen = [p.name for p in latest_session_files([export], f)]
    assert chosen == ["nr-5216.json", "nr-5216.head.json", "index-nr.json", "sr-5215.json",
                      "sr-5215.head.json"]  # fmt: skip
    hint = next(x for x in f.items if x.code == "latest_session_only")
    assert hint.severity == "info"
    assert "übersprungen 2 ältere Sessionen, 3 weitere Berichte" in hint.message


def test_single_files_stay(export):
    files = [export / "nr-leg52.json", export / "nr-5214.json"]
    assert latest_session_files(files, Findings()) == files


def test_missing_reports_only_hints(export):
    findings, meta = run([export], None, None, latest_session=True)
    assert not CROSS_REPORT & findings.codes("error"), [
        x for x in findings.errors() if x.code in CROSS_REPORT
    ]
    assert {"latest_session_only", "index_not_checked"} <= findings.codes("info")
    assert sorted(r["id"] for r in meta["reports"]) == ["nr-5216", "sr-5215"]
    assert meta["latest_session"] is True


def test_mutation_in_latest_session_is_red(export):
    """Mutationsprobe: ein Fehler im neusten Bericht fällt auch im schnellen Modus auf."""
    doc = json.loads((export / "nr-5216.json").read_text(encoding="utf-8"))
    doc["groups"][0]["lastName"] = "X"  # nur im Bericht, nicht im Kopf
    _write(export, "nr-5216.json", doc)
    findings, _ = run([export], None, None, latest_session=True)
    assert {"schema_person_key", "head_mismatch"} <= findings.codes("error")


def test_skipped_reports_are_not_read(export):
    """Legislatur und Sachbereiche liest der schnelle Modus nicht, auch kaputte nicht."""
    (export / "nr-leg52.json").write_text("{kein JSON", encoding="utf-8")
    (export / "nr-leg52-t1.json").write_text("{kein JSON", encoding="utf-8")
    findings, _ = run([export], None, None, latest_session=True)
    assert "latest_session_only" in findings.codes("info")


@pytest.mark.parametrize("extra", [{"raw_root": Path(".")}, {"tag": "daten-nr-5216-x"}])
def test_only_without_raw_and_tag(export, extra):
    with pytest.raises(ValueError):
        run([export], extra.get("raw_root"), None, tag=extra.get("tag"), latest_session=True)


def test_cli_rejects_raw(export):
    cmd = [sys.executable, "-m", "checks", "verify", "--export", str(export), "--latest-session"]
    p = subprocess.run([*cmd, "--raw", str(export)], capture_output=True, text=True)
    assert p.returncode == 2
    assert "--latest-session" in p.stderr
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert "latest_session_only" in p.stdout
