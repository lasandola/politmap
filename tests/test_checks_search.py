"""Suchindex search-<lang>.json (checks/search.py).

Dieselben synthetischen Berichte wie in test_checks_combined.py. Die erwarteten Werte stehen von
Hand nach docs/methode.md, Unterabschnitt «Suchindex», nicht aus dem Code. Jeder Befundcode hat
eine Mutationsprobe.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from test_checks_combined import (
    _load,
    _mutate,
    _reports,
    _set,
    _t,
    _write,
    check,
    write_derived,
)

from checks.export_schema import check_export_schema
from checks.findings import Findings
from checks.verify import run

COLUMNS = ["id", "number", "title", "type", "topicFields", "votes", "last"]


def _rows(doc: dict) -> dict[int, dict]:
    return {r[0]: dict(zip(COLUMNS, r, strict=True)) for r in doc["businesses"]}


def _folder(tmp_path: Path, reports: dict[str, dict]) -> Path:
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    return tmp_path


@pytest.fixture
def export(tmp_path: Path) -> Path:
    return _folder(tmp_path, _reports())


# Regeln von Hand -----------------------------------------------------------------------------


def test_search_by_hand(export):
    raw = (export / "search-de.json").read_text(encoding="utf-8")
    assert raw.startswith('{"id":"search-de","kind":"search","lang":"de","source":{"nr":')
    assert "\n" not in raw and ": " not in raw
    s = json.loads(raw)
    assert list(s) == ["id", "kind", "lang", "source", "sessions", "topicFieldsVersion",
                       "topicFields", "columns", "businesses"]  # fmt: skip
    assert s["source"] == {
        "nr": {
            "name": "Quelle",
            "downloadedAt": "2026-12-11T10:00:00+00:00",
            "rulesVersion": "0.0.1",
        },
        "sr": {"name": "Quelle", "downloadedAt": "2026-12-11T10:00:00Z", "rulesVersion": "0.0.1"},
    }
    assert s["sessions"] == {"nr": [5215, 5216], "sr": [5216]}
    assert s["topicFieldsVersion"] == "0.2.0"
    assert s["topicFields"] == [{"id": "social", "label": "Sozial"},
                                {"id": "health", "label": "Gesundheit"}]  # fmt: skip
    assert s["columns"] == COLUMNS
    assert [r[0] for r in s["businesses"]] == [100, 101, 102, 164]
    rows = _rows(s)
    # gleicher Abruf NR und SR: NR gewinnt; über alle Sessionen
    assert rows[100] == {
        "id": 100,
        "number": "24.500",
        "title": "neu NR",
        "type": "Motion",
        "topicFields": ["social"],
        "votes": {"nr-5215": 1, "nr-5216": 2, "sr-5216": 4},
        "last": 5216,
    }
    assert list(rows[100]["votes"]) == ["nr-5215", "nr-5216", "sr-5216"]
    assert rows[102]["votes"] == {"nr-5216": 2}  # gefilterte Abstimmung zählt mit
    assert rows[102]["topicFields"] == ["health", "social"]  # Reihenfolge des Eintrags
    assert rows[164]["votes"] == {"sr-5216": 1}
    assert "author" not in raw
    fr = _load(export, "search-fr.json")
    assert fr["id"] == "search-fr" and fr["lang"] == "fr"


def test_youngest_report_over_sessions(tmp_path):
    reports = _reports()
    # älterer Bericht mit jüngerem Abruf: er liefert Quelle, Felder und Angaben zum Geschäft
    reports["nr-5215"]["source"]["downloadedAt"] = "2026-12-12T00:00:00+00:00"
    reports["nr-5215"]["topicFields"]["fields"] = reports["nr-5215"]["topicFields"]["fields"][::-1]
    s = _load(_folder(tmp_path, reports), "search-it.json")
    assert s["source"]["nr"]["downloadedAt"] == "2026-12-12T00:00:00+00:00"
    assert [f["id"] for f in s["topicFields"]] == ["health", "social"]
    assert _rows(s)[100]["title"] == "alt" and _rows(s)[100]["last"] == 5216
    assert check(tmp_path).ok


def test_source_tie_higher_session(tmp_path):
    reports = _reports()
    reports["nr-5215"]["source"]["downloadedAt"] = "2026-12-11T10:00:00+00:00"
    reports["nr-5215"]["source"]["name"] = "Ältere Session"
    s = _load(_folder(tmp_path, reports), "search-de.json")
    assert s["source"]["nr"]["name"] == "Quelle"  # Gleichstand: höhere Session-ID


def test_missing_language_is_null(tmp_path):
    reports = _reports()
    entry = reports["nr-5216"]["businesses"]["102"]
    entry["title"] = {"de": "Zweiundachtzig", "fr": "Quatre-vingt-deux"}
    entry["type"] = None
    reports["nr-5216"]["topicFields"]["fields"][0]["label"] = {"de": "Sozial"}
    folder = _folder(tmp_path, reports)
    it = _load(folder, "search-it.json")
    assert _rows(it)[102]["title"] is None and _rows(it)[102]["type"] is None
    assert it["topicFields"][0]["label"] is None
    assert check(folder).ok
    _mutate(folder, "search-it.json", lambda d: d["businesses"][2].__setitem__(2, "Zweiundachtzig"))
    assert "search_mismatch" in check(folder).codes(
        "error"
    )  # kein Ersatz aus einer anderen Sprache


def test_clean_search_passes(export):
    f = check(export)
    assert f.ok and not f.items, [(x.code, x.where, x.message) for x in f.items]


# Mutationsproben -----------------------------------------------------------------------------


def _row(i: int, col: str, value):
    return lambda d: d["businesses"][i].__setitem__(COLUMNS.index(col), value)


def _dump_indented(folder: Path, name: str) -> None:
    doc = _load(folder, name)
    (folder / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


MUTATIONS = [
    (
        "search-de.json",
        _row(0, "votes", {"nr-5215": 1, "nr-5216": 2, "sr-5216": 5}),
        "search_mismatch",
    ),
    (
        "search-de.json",
        _row(0, "votes", {"nr-5215": 1, "nr-5216": 2, "sr-5216": 4, "sr-5215": 0}),
        "search_mismatch",
    ),
    ("search-de.json", _row(0, "title", "neu SR"), "search_mismatch"),
    ("search-de.json", _row(0, "number", 24.5), "search_mismatch"),
    ("search-de.json", _row(1, "type", None), "search_mismatch"),
    ("search-de.json", _row(2, "topicFields", ["social", "health"]), "search_mismatch"),
    ("search-de.json", _row(0, "last", 5215), "search_mismatch"),
    ("search-de.json", _row(0, "id", 100.0), "search_rows"),
    ("search-de.json", lambda d: d["businesses"][0].append("Urheber"), "search_mismatch"),
    ("search-de.json", _set(["sessions", "sr"], [5215, 5216]), "search_mismatch"),
    (
        "search-de.json",
        _set(["source", "nr", "downloadedAt"], "2026-10-01T08:00:00+00:00"),
        "search_mismatch",
    ),
    ("search-de.json", _set(["topicFieldsVersion"], None), "search_mismatch"),
    ("search-de.json", _set(["topicFields", 0, "label"], _t("Sozial")), "search_mismatch"),
    ("search-fr.json", _set(["lang"], "de"), "search_mismatch"),
    ("search-de.json", _set(["columns"], COLUMNS[::-1]), "search_mismatch"),
    ("search-de.json", lambda d: d.update(author="x"), "search_mismatch"),
    ("search-de.json", lambda d: d["businesses"].pop(1), "search_rows"),
    ("search-de.json", lambda d: d["businesses"].reverse(), "search_rows"),
    ("search-de.json", lambda d: d["businesses"].append(list(d["businesses"][0])), "search_rows"),
    (
        "search-de.json",
        lambda d: d["businesses"].append([999, None, None, None, [], {}, 0]),
        "search_rows",
    ),
    (
        "search-de.json",
        _row(0, "votes", {"sr-5216": 4, "nr-5215": 1, "nr-5216": 2}),
        "search_order",
    ),
    ("search-de.json", _set(["source"], None), "search_mismatch"),
    (
        "search-de.json",
        lambda d: d.update(source=dict(reversed(d["source"].items()))),
        "search_order",
    ),
    ("search-de.json", lambda d: d.update(kind=d.pop("kind")), "search_order"),
    # Schale und Suchindex stimmen nicht überein (Schale verfälscht)
    (
        "businesses/36.json",
        _set(["businesses", "100", "totals", "sr", "votes"], 5),
        "search_totals",
    ),
]


@pytest.mark.parametrize(("name", "fn", "code"), MUTATIONS)
def test_mutation_turns_red(export, name, fn, code):
    _mutate(export, name, fn)
    f = check(export)
    assert code in f.codes("error"), [(x.code, x.where) for x in f.items]
    hit = next(x for x in f.items if x.code == code)
    assert hit.expected is not None or hit.actual is not None


def test_votes_plus_one_also_breaks_sum(export):
    _mutate(export, "search-de.json", _row(0, "votes", {"nr-5215": 1, "nr-5216": 3, "sr-5216": 4}))
    codes = check(export).codes("error")
    assert {"search_mismatch", "search_totals"} <= codes


@pytest.mark.parametrize(
    "fn",
    [
        lambda folder, name: _dump_indented(folder, name),
        lambda folder, name: (folder / name).write_text(
            (folder / name).read_text(encoding="utf-8") + "\n", encoding="utf-8"
        ),
        lambda folder, name: (folder / name).write_text(
            json.dumps(_load(folder, name), separators=(",", ":")), encoding="utf-8"
        ),  # Umlaute als \\u-Folge
    ],
)
def test_format(tmp_path, fn):
    reports = _reports()
    reports["nr-5216"]["businesses"]["101"]["title"] = _t("Höhere Schulen")
    folder = _folder(tmp_path, reports)
    assert check(folder).ok
    fn(folder, "search-de.json")
    f = check(folder)
    assert f.codes("error") == {"search_format"}, [(x.code, x.where) for x in f.items]


def test_missing_and_orphan_languages(export):
    (export / "search-it.json").unlink()
    _write(export / "search-en.json", _load(export, "search-de.json"))
    f = check(export)
    assert {"search_missing", "search_orphan"} <= f.codes("error")
    assert next(x for x in f.items if x.code == "search_missing").where.endswith("search-it.json")


def test_only_search_counts_as_derived(tmp_path):
    reports = _reports()
    _folder(tmp_path, reports)
    for p in [*tmp_path.glob("session-*.json"), *(tmp_path / "businesses").iterdir()]:
        p.unlink()
    f = check(tmp_path)
    assert "combined_missing" in f.codes("error")  # Suchindex da: alle Dateien Pflicht
    assert not {c for c in f.codes("error") if c.startswith("search_") and c != "search_totals"}


def test_without_any_derived_file_no_search_error(tmp_path):
    reports = _reports()
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    f = check(tmp_path)
    assert f.ok and f.codes("info") == {"combined_absent"}


def test_empty_folder_index(tmp_path):
    folder = _folder(tmp_path, {})
    s = _load(folder, "search-de.json")
    assert s["source"] == {} and s["sessions"] == {} and s["businesses"] == []
    assert s["topicFieldsVersion"] is None and s["topicFields"] == []
    assert check(folder).ok


def test_topic_field_versions_differ(tmp_path):
    reports = _reports()
    reports["nr-5215"]["topicFields"]["version"] = "0.1.0"  # andere Session, andere Version
    folder = _folder(tmp_path, reports)
    assert "combined_input" in check(folder).codes("error")


# Schema und Einbindung -----------------------------------------------------------------------


def test_schema_search(export):
    doc = _load(export, "search-de.json")
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=[("search-de.json", doc, True)])
    assert not f.items, [(x.code, x.where) for x in f.items]
    bad = copy.deepcopy(doc)
    bad["author"] = "x"
    bad["businesses"][0][5]["memberId"] = 1
    bad["topicFields"][0]["label"] = _t("Sozial")
    del bad["columns"]
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=[("search-de.json", bad, True)])
    assert {"schema_unknown_key", "schema_person_key", "schema_type",
            "schema_missing_key"} <= f.codes("error")  # fmt: skip


def test_run_reports_search_files(export, monkeypatch):
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    findings, meta = run([export], None, None)
    assert not {c for c in findings.codes("error") if not c.startswith("schema_")}
    assert meta["combined"][0]["search"] == ["search-de.json", "search-fr.json", "search-it.json"]
    _mutate(export, "search-fr.json", _row(0, "last", 1))
    findings, _ = run([export], None, None)
    assert "search_mismatch" in findings.codes("error")


def test_single_search_file_only_hint(export, monkeypatch):
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    findings, _ = run([export / "search-de.json", export / "nr-5216.json"], None, None)
    assert "combined_not_checked" in findings.codes("info")
    assert not {c for c in findings.codes("error") if c.startswith("search_")}
