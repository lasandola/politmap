"""Release-Tag gegen den Inhalt (checks/release.py).

Anlass: Release daten-nr-leg52-20261207T111344Z enthielt Daten des Ständerats. Die
Nachrechnung war grün, weil der Inhalt in sich stimmte.
"""

import json
from pathlib import Path

import pytest

from checks.findings import Findings
from checks.release import check_council_ids, check_release_tag
from checks.verify import run

TAG = "daten-nr-leg52-20261207T111344Z"


def _rep(rid: str, council: str, snapshot: str = "20261207T111344Z") -> dict:
    return {"id": rid, "council": council, "source": {"snapshot": snapshot}}


def _reports(*reps: dict) -> dict[str, dict]:
    return {r["id"]: r for r in reps}


def _codes(tag: str, reports: dict, folder: Path | None = None) -> set[str]:
    f = Findings()
    check_release_tag(tag, reports, folder, f)
    return f.codes("error")


def test_matching_release_passes(tmp_path):
    reports = _reports(_rep("nr-leg52", "NR"), _rep("nr-5216", "NR", "20261207T111000Z"))
    (tmp_path / "bilanz.json").write_text(json.dumps(reports["nr-leg52"]))
    (tmp_path / "index-nr.json").write_text(json.dumps({"council": "nr", "sessions": []}))
    assert _codes(TAG, reports, tmp_path) == set()


def test_other_council_under_tag():
    """Der Fall vom 7.12.2026: SR-Berichte unter einem NR-Tag."""
    reports = _reports(_rep("sr-leg52", "SR", "20261207T111320Z"), _rep("sr-5216", "SR"))
    assert _codes(TAG, reports) == {"tag_council", "tag_report_missing"}


@pytest.mark.parametrize(
    ("snapshot", "codes"),
    [("20261207T111344Z", set()), ("20261207T090601Z", {"tag_snapshot"})],
)
def test_snapshot_from_tag(snapshot, codes):
    assert _codes(TAG, _reports(_rep("nr-leg52", "NR", snapshot))) == codes


def test_session_tag():
    rep = _rep("nr-5216", "NR", "20261206T174601Z")
    assert _codes("daten-nr-5216-20261206T174601Z", _reports(rep)) == set()


@pytest.mark.parametrize(
    "tag", ["nr-leg52-20261207T111344Z", "daten-nr-leg52", "daten-nr-leg52-2026-12-07"]
)
def test_tag_format(tag):
    assert _codes(tag, _reports(_rep("nr-leg52", "NR"))) == {"tag_format"}


def test_release_files(tmp_path):
    reports = _reports(_rep("nr-leg52", "NR"))
    (tmp_path / "bilanz.json").write_text(json.dumps(_rep("sr-leg52", "SR")))
    (tmp_path / "index-sr.json").write_text(json.dumps({"council": "sr"}))
    assert _codes(TAG, reports, tmp_path) == {"tag_bilanz", "tag_index"}


def test_index_content_other_council(tmp_path):
    (tmp_path / "index-nr.json").write_text(json.dumps({"council": "sr"}))
    assert _codes(TAG, _reports(_rep("nr-leg52", "NR")), tmp_path) == {"tag_index"}


def test_council_id():
    f = Findings()
    check_council_ids(_reports(_rep("nr-5216", "NR"), _rep("sr-5216", "NR")), f)
    assert [x.where for x in f.errors()] == ["sr-5216"]


def test_run_with_tag(tmp_path):
    """Über run() und ohne Rohdaten: Der Tag-Befund steht im Prüfbericht."""
    export = Path("web/public/data/sessions/sr-5216.json")
    if not export.exists():
        pytest.skip("Kein lokaler Export")
    rep = json.loads(export.read_text(encoding="utf-8"))
    tag = f"daten-{rep['id']}-{rep['source']['snapshot']}"
    findings, meta = run([export], None, None, tag=tag)
    assert not {c for c in findings.codes("error") if c.startswith("tag_")}
    assert meta["tag"] == tag
    other = tag.replace("daten-sr-", "daten-nr-")
    findings, _ = run([export], None, None, tag=other)
    assert {"tag_council", "tag_report_missing"} <= findings.codes("error")
