"""Unlesbare Dateien (checks/files.py): harter Befund statt Traceback.

Je Dateiart eine abgeschnittene Datei: file_unreadable mit Datei und Grund, Exit 1, Prüfbericht
und Textbefunde geschrieben, onlyTexts falsch. Mutationsprobe: Derselbe Export ohne den Schaden
ergibt keinen dieser Befunde.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from checks_fixtures import write_snapshot
from test_checks_combined import _leg_reports, _write
from test_checks_open import SNAP
from test_checks_open import data as open_data  # noqa: F401  (Fixture)
from test_checks_schema import example
from test_checks_stories import _folder as stories_folder
from test_checks_stories import _reports as stories_reports
from test_checks_text_files import save, snapshot, stored

from checks import __main__ as cli
from checks import files
from checks.config import load_rules
from checks.files import JsonFiles, Unreadable, read_json
from checks.findings import Findings
from checks.heads import DROPPED
from checks.verify import run
from checks.withhold import read_withhold_list

ROOT = Path(__file__).resolve().parents[1]
RAW_SNAP = "20261206T160000Z"


def cut(path: Path) -> None:
    """Datei in der Mitte abschneiden, wie nach einem abgebrochenen Schreiben."""
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])


def _main(monkeypatch, tmp_path: Path, *args: str) -> tuple[int, dict, list]:
    """Befehl wie im Zeitplan, mit Prüfbericht und Textbefunden."""
    out, texts = tmp_path / "out", tmp_path / "texte.json"
    argv = ["checks", "verify", *args, "--out", str(out), "--text-findings", str(texts)]
    monkeypatch.setattr(sys, "argv", argv)
    code = cli.main()
    assert (out / "pruefbericht.md").is_file()
    return (
        code,
        json.loads((out / "pruefbericht.json").read_text("utf-8")),
        json.loads(texts.read_text("utf-8")),
    )


def _hard(report: dict, name: str) -> list[dict]:
    """Der harte Befund zur Datei, genau einmal, ohne Ziel."""
    hits = [f for f in report["findings"] if f["code"] == "file_unreadable"]
    assert [Path(f["where"]).name for f in hits] == [Path(name).name]
    assert hits[0]["severity"] == "error" and hits[0]["expected"] and hits[0]["actual"]
    assert "target" not in hits[0]
    assert report["ok"] is False
    assert report["text_findings"]["onlyTexts"] is False
    return hits


# Ohne Schema und Rechnung der (minimalen) Berichte: hier zählt, was mit den Dateien geschieht


@pytest.fixture
def green(tmp_path: Path, monkeypatch) -> Path:
    """Ordner mit jeder Dateiart, ohne jeden Fehler."""
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    monkeypatch.setattr("checks.verify.check_export_schema", lambda *a, **kw: "x")
    folder = stories_folder(tmp_path / "export", stories_reports())
    for f in sorted(folder.glob("*-5216.json")):
        if f.name.startswith(("nr-", "sr-")):
            doc = json.loads(f.read_text("utf-8"))
            _write(folder / f"{f.stem}.head.json",
                   {k: v for k, v in doc.items() if k not in DROPPED})  # fmt: skip
    rules = load_rules()
    nr = json.loads((folder / "nr-5216.json").read_text("utf-8"))
    _write(folder / "index-nr.json",
           {"council": "nr", "minVotes": rules.min_counted_votes,
            "minGroupSize": rules.min_members("NR"), "topics": [],
            "legislatures": [{"number": 52, "sessions": [
                {"id": "nr-5216", "status": nr["status"],
                 "counted": sum(not v["filtered"] for v in nr["votes"])}]}]})  # fmt: skip
    return folder


def _errors(report: dict) -> list[tuple]:
    return [(f["code"], f["where"]) for f in report["findings"] if f["severity"] == "error"]


def test_undamaged_export_is_green(green, tmp_path, monkeypatch):
    code, report, texts = _main(monkeypatch, tmp_path, "--export", str(green))
    assert _errors(report) == []
    assert (code, report["ok"], texts) == (0, True, [])


@pytest.mark.parametrize(
    "name",
    ["nr-5216.json", "nr-5216.head.json", "index-nr.json", "session-5216.json",
     "stories-5216.json", "stand-5216.json", "search-de.json", "businesses/36.json"],
)  # fmt: skip
def test_truncated_export_file(green, tmp_path, monkeypatch, name):
    cut(green / name)
    code, report, texts = _main(monkeypatch, tmp_path, "--export", str(green))
    assert code == 1 and texts == []
    _hard(report, name)
    # kein falscher Folgefehler (fehlt, verwaist, weicht ab): nur die unlesbare Datei ist rot
    assert _errors(report) == [("file_unreadable", str(green / name))]


def test_other_files_are_still_checked(green, tmp_path, monkeypatch):
    """Mutationsprobe: Ein falscher Wert in einer anderen Datei fällt trotzdem auf."""
    cut(green / "search-de.json")
    path = green / "session-5216.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["title"] = {"de": "falsch"}
    _write(path, doc)
    _, report, _ = _main(monkeypatch, tmp_path, "--export", str(green))
    assert {"file_unreadable", "session_both_mismatch"} <= {c for c, _ in _errors(report)}


def test_missing_file_is_still_missing(green, tmp_path, monkeypatch):
    """Nur die unlesbare Datei gilt nicht als fehlend, eine andere fehlende bleibt ein Fehler."""
    cut(green / "businesses" / "36.json")
    (green / "businesses" / "37.json").unlink()
    _, report, _ = _main(monkeypatch, tmp_path, "--export", str(green))
    assert [Path(w).name for c, w in _errors(report) if c == "combined_missing"] == ["37.json"]


@pytest.mark.parametrize("name", ["legislature-52.json", "nr-leg52.json"])
def test_truncated_legislature(tmp_path, monkeypatch, name):
    from test_checks_combined import write_derived

    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    monkeypatch.setattr("checks.verify.check_export_schema", lambda *a, **kw: "x")
    folder = tmp_path / "export"
    for rid, rep in _leg_reports().items():
        _write(folder / f"{rid}.json", rep)
    write_derived(folder)
    before = {c for c, _ in _errors(_main(monkeypatch, tmp_path, "--export", str(folder))[1])}
    assert "file_unreadable" not in before
    cut(folder / name)
    code, report, _ = _main(monkeypatch, tmp_path, "--export", str(folder))
    assert code == 1
    _hard(report, name)
    assert {c for c, _ in _errors(report)} <= before | {"file_unreadable"}


def test_truncated_open_businesses(open_data, tmp_path, monkeypatch):  # noqa: F811
    """Neuere Fassungen: Ohne sie wären status, drafts und stand der Schalen falsch gerechnet."""
    from test_checks_combined import write_derived

    export, raw = open_data
    write_derived(export)
    cut(export / "nr-leg52-open.json")
    args = ("--export", str(export), "--raw", str(raw))
    code, report, _ = _main(monkeypatch, tmp_path, *args)
    assert code == 1
    _hard(report, "nr-leg52-open.json")
    others = {c for c, _ in _errors(report) if not c.startswith("schema_")}
    assert others == {"file_unreadable"}
    skipped = [f for f in report["findings"] if f["code"] == "checks_skipped"]
    assert ["nr-leg52-open.json"] in [f["actual"] for f in skipped]


def test_truncated_open_raw_follows_the_method(open_data):  # noqa: F811
    """docs/methode.md: Ein Geschäft mit unlesbarer Rohdatei fehlt in der Datei. Steht es trotzdem
    darin, ist das ein Fehler, sonst der Hinweis open_unreadable."""
    export, raw = open_data
    cut(raw / "nr" / "businesses_leg52" / SNAP / "businesses" / "100_de.json")
    findings, _ = run([export], raw, None)
    assert "open_unreadable" in findings.codes("info")
    assert "open_mismatch" in findings.codes("error")


# Rohdaten -----------------------------------------------------------------------------------


@pytest.fixture
def with_raw(tmp_path: Path) -> tuple[Path, Path]:
    export, raw = tmp_path / "export", tmp_path / "raw"
    folder = write_snapshot(raw, n_votes=5)
    doc = example("session", "nr-9999")
    doc["source"].update(snapshot=RAW_SNAP, snapshots={"nr-9999": RAW_SNAP})
    doc.update(council="NR", axisBasis="nr-9999", axisSessions=["nr-9999"])
    _write(export / "nr-9999.json", doc)
    return export, folder


def _p2(report: dict) -> list[dict]:
    return [f for f in report["findings"] if f["check"] == "P2" and f["severity"] == "error"]


@pytest.mark.parametrize(
    "name",
    ["session.json", "votes_de_p000.json", "votings/3_p000.json", "businesses/1_de.json",
     "businesses/2_fr.json", "votes_fr_p000.json"],
)  # fmt: skip
def test_truncated_raw_file(with_raw, tmp_path, monkeypatch, name):
    """Kein Rechnen mit einem Teil der Rohdaten: kein P2-Fehler, der Snapshot ist nicht prüfbar.
    businesses/ ist auch die Quelle der Entwürfe (drafts) und Zitate."""
    export, folder = with_raw
    args = ("--export", str(export), "--raw", str(tmp_path / "raw"))
    _, report, _ = _main(monkeypatch, tmp_path, *args)
    codes = {f["code"] for f in report["findings"]}
    assert _p2(report) and not {"file_unreadable", "snapshot_unreadable"} & codes  # wird gerechnet
    cut(folder / name)
    code, report, _ = _main(monkeypatch, tmp_path, *args)
    assert code == 1
    _hard(report, name)
    assert _p2(report) == []
    snaps = [f for f in report["findings"] if f["code"] == "snapshot_unreadable"]
    assert [(f["severity"], f["actual"]) for f in snaps] == [("error", "1 nicht lesbar")]
    skipped = [f for f in report["findings"] if f["code"] == "checks_skipped"]
    assert ("nr-9999", RAW_SNAP) in [(f["where"], f["actual"]) for f in skipped]
    assert "drafts_mismatch" not in {f["code"] for f in report["findings"]}
    assert report["raw_files"] == {}
    # der Bericht selbst wird weiter geprüft (Invarianten)
    assert "totals_sum" in {c for c, _ in _errors(report)}


def test_snapshot_is_reported_once_with_every_file(with_raw, tmp_path):
    export, folder = with_raw
    doc = json.loads((export / "nr-9999.json").read_text("utf-8"))
    _write(export / "nr-leg52-t1.json", {**doc, "id": "nr-leg52-t1"})
    for name in ("votings/1_p000.json", "votings/2_p000.json"):
        cut(folder / name)
    findings, _ = run([export], tmp_path / "raw", None)
    codes = [f.code for f in findings.errors()]
    assert codes.count("snapshot_unreadable") == 1 and codes.count("file_unreadable") == 2


# Release, Liste, Lader ----------------------------------------------------------------------


def test_truncated_release_files(tmp_path, monkeypatch):
    rel = tmp_path / "rel"
    _write(rel / "bilanz.json", example("session", "nr-5216"))
    _write(rel / "index-nr.json", example("index"))
    cut(rel / "bilanz.json")
    cut(rel / "index-nr.json")
    code, report, _ = _main(
        monkeypatch, tmp_path, "--export", str(rel / "bilanz.json"), "--release-dir", str(rel),
        "--tag", f"daten-nr-5216-{RAW_SNAP}",
    )  # fmt: skip
    assert code == 1 and report["text_findings"]["onlyTexts"] is False
    # jede Datei einmal, auch wenn mehrere Prüfungen sie lesen
    names = [Path(w).name for c, w in _errors(report) if c == "file_unreadable"]
    assert sorted(names) == ["bilanz.json", "index-nr.json"]
    assert "no_reports" in {c for c, _ in _errors(report)}


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"", "leere Datei"),
        (b" \n", "leere Datei"),
        (b'{"name": "Geheim', "kein gültiges JSON (Zeile 1, Spalte 10)"),
        (b'{"name": "Geheim\xff"}', "kein UTF-8 (Byte 16)"),
        (b"[" * 200_000, "kein gültiges JSON (RecursionError)"),
        (b"9" * 5000, "kein gültiges JSON (ValueError)"),
    ],
)
def test_reasons_without_content(tmp_path, data, reason):
    path = tmp_path / "x.json"
    path.write_bytes(data)
    f = Findings()
    loader = JsonFiles(f)
    assert loader.read(path) is None and loader.read(path) is None
    assert [(x.code, x.where, x.actual) for x in f.items] == [
        ("file_unreadable", str(path), reason)
    ]
    assert "Geheim" not in str(f.items)


def test_read_error_and_guard(tmp_path):
    folder = tmp_path / "x.json"
    folder.mkdir()
    for path, name in ((folder, "IsADirectoryError"), (tmp_path / "y.json", "FileNotFoundError")):
        with pytest.raises(Unreadable, match=name):
            read_json(path)
    f = Findings()
    assert f.guard("P1", "x", "Probe", read_json, folder) is None
    assert f.codes("error") == {"file_unreadable"}


def test_truncated_withhold_list(tmp_path):
    path = tmp_path / "liste.json"
    path.write_text('[{"business": 1', encoding="utf-8")
    items, problems = read_withhold_list(path)
    assert items == [] and len(problems) == 1 and problems[0].startswith("nicht lesbar: kein")


# checks texts -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["businesses/20260001_de.json", "votings/7_p000.json"])
def test_texts_with_truncated_raw_is_not_checkable(tmp_path, name):
    """Exit 1 hiesse Befund am Text (der Workflow hielte das Geschäft zurück), darum 2."""
    folder = snapshot(tmp_path / "raw")
    path = save(tmp_path / "content", stored())
    out = tmp_path / "befunde.json"
    cmd = [sys.executable, "-m", "checks", "texts", "--raw", str(tmp_path / "raw"),
           "--files", str(path), "--json", str(out)]  # fmt: skip
    assert subprocess.run(cmd, capture_output=True, cwd=ROOT).returncode == 0
    out.unlink()
    cut(folder / name)
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 2 and not out.exists()
    assert Path(name).name in r.stderr and "Traceback" not in r.stderr
    assert "Muster" not in r.stderr


@pytest.mark.parametrize("content", ["[]", '{"payload": [1]}'], ids=["liste", "zahl"])
def test_texts_with_malformed_raw_is_not_checkable(tmp_path, content):
    """Lesbares JSON mit falscher Form: Exit 1 ohne JSON gälte im Workflow als «kein Befund»."""
    folder = snapshot(tmp_path / "raw")
    path = save(tmp_path / "content", stored())
    out = tmp_path / "befunde.json"
    for f in (folder / "votings").glob("*.json"):
        f.write_text(content, encoding="utf-8")
    cmd = [sys.executable, "-m", "checks", "texts", "--raw", str(tmp_path / "raw"),
           "--files", str(path), "--json", str(out)]  # fmt: skip
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 2 and not out.exists()
    assert "Traceback" not in r.stderr


def test_yaml_loader_same_result():
    assert issubclass(files.YAML_LOADER, (yaml.SafeLoader, getattr(yaml, "CSafeLoader", object)))
    text = "a: 2026-12-22\nb: [1, 0x1F, 1.5, ja, null, 'é «x»']\nc: |\n  Zeile\n"
    assert files.parse_yaml(text) == yaml.safe_load(text)
    with pytest.raises(yaml.YAMLError):
        files.parse_yaml("a: !!python/object:os.system {}")
