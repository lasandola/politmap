"""Dateien beider Räte (checks/combined.py): session-<id>.json und businesses/<k>.json.

Kleine synthetische Berichte. Die erwarteten Werte stehen von Hand nach docs/methode.md,
Abschnitt «Beide Räte zusammen», nicht aus dem Code. Jede Prüfung hat eine Mutationsprobe.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from checks.combined import (
    SKIP,
    expected_files,
    load_derived,
    natural,
    vote_opposed,
)
from checks.combined import (
    check_combined as _check_combined,
)
from checks.export_schema import check_export_schema
from checks.findings import Findings
from checks.search import check_search, compact, expected_search_files
from checks.verify import latest_session_files, load_exports, run

OLD = "0.0.1"  # älterer Regelstand: Schema der Berichte nur als Hinweis (Berichte sind minimal)
LABEL = {"de": "x", "fr": "x", "it": "x"}


def _t(text: str) -> dict:
    return {"de": text, "fr": text, "it": text}


def _vote(vid, bid, start, vote_type="detail", draft="1", outcome="accepted", groups=None,
          filtered=False, number=None, pattern=0):  # fmt: skip
    groups = groups or [("S", "yes"), ("V", "no")]
    v = {
        "id": str(vid),
        "businessId": bid,
        "business": {
            "number": number,
            "title": _t(f"Titel {bid}"),
            "type": _t("Motion"),
            "url": None,
        },  # fmt: skip
        "subject": _t("Gegenstand"),
        "start": start,
        "voteType": vote_type,
        "result": {
            "yes": 10,
            "no": 5,
            "abstain": 1,
            "absent": 0,
            "president": 0,
            "outcome": outcome,
            "qualifiedMajority": False,
        },  # fmt: skip
        "groups": [
            {"group": g, "position": p, "yes": 1, "no": 0, "abstain": 0, "absent": 0}
            for g, p in groups
        ],  # fmt: skip
        "coalitionType": "one_camp",
        "filtered": filtered,
        "pattern": None if filtered else pattern,
    }
    if draft is not None:
        v["draft"] = {"number": draft, "title": _t(f"Erlass {draft}")}
    return v


def _entry(bid: int, number: str, title: str, fields: list[str]) -> dict:
    return {"id": bid, "number": number, "title": _t(title),
            "type": {"code": "MOTION", "label": _t("Motion")}, "officialTopics": [],
            "topicFields": fields, "urls": {"curiaVista": "u"}}  # fmt: skip


FIELDS = [{"id": "social", "label": _t("Sozial")}, {"id": "health", "label": _t("Gesundheit")}]


def _report(council: str, sid: int, votes: list, businesses: dict, downloaded: str,
            status: str = "provisional", start: str = "2026-11-30",
            end: str = "2026-12-18") -> dict:  # fmt: skip
    groups = [
        {"code": c, "abbr": _t(c), "name": _t(f"Fraktion {c}"), "seats": 10, "axisPosition": 0}
        for c in ("V", "S", "X")
    ]
    counted = sum(not v["filtered"] for v in votes)
    return {
        "id": f"{council}-{sid}",
        "kind": "session",
        "council": council.upper(),
        "title": _t(f"Session {sid}"),
        "legislature": 52,
        "sessionType": "1861001",
        "start": start,
        "end": end,
        "status": status,
        "source": {
            "name": "Quelle",
            "downloadedAt": downloaded,
            "rulesVersion": OLD,
            "snapshot": "s",
        },  # fmt: skip
        "groups": groups,
        "displayOrder": ["S", "V"],
        "totals": {"votes": len(votes), "counted": counted, "filtered": len(votes) - counted},
        "minVotes": 30,
        "belowMinimum": True,
        "headline": None,
        "patterns": {
            "basis": "b",
            "items": [
                {
                    "index": 0,
                    "majority": ["S"],
                    "others": ["V"],
                    "type": "one_camp",
                    "count": counted,
                    "share": 1.0,
                    "scale": None,
                }
            ],  # fmt: skip
            "coverage": {"count": counted, "share": 1.0, "scale": None},
            "other": {"count": 0, "combinations": 0, "maxCount": 0},
            "perBusinessEqual": {},
        },
        "topBusiness": {"businessId": 100, "counted": 1, "tiedWith": []},
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "businesses": businesses,
        "votes": votes,
    }


def _reports() -> dict[str, dict]:
    nr15 = _report(
        "nr", 5215,
        [_vote(1, 100, "2026-09-10T09:00:00", number="24.500")],
        {"100": _entry(100, "24.500", "alt", ["social"])},
        "2026-10-01T08:00:00+00:00", status="final", start="2026-09-08", end="2026-09-26",
    )  # fmt: skip
    nr16 = _report(
        "nr", 5216,
        [
            # Geschäft 100: Detail, dann Schlussabstimmung Erlass 1 (Fraktion V dagegen)
            _vote(20, 100, "2026-12-01T09:00:00", number="24.500"),
            _vote(21, 100, "2026-12-18T09:00:00", "final", number="24.500"),
            # 25.1000 und 25.082: natürliche Folge 25.082 vor 25.1000
            _vote(22, 101, "2026-12-18T09:05:00", "final", groups=[("S", "yes"), ("V", "split")],
                  number="25.1000"),
            _vote(23, 102, "2026-12-18T09:10:00", "final", outcome="rejected",
                  groups=[("S", "yes"), ("V", "no")], number="25.082"),
            # Gesamtabstimmung und gefilterte Abstimmung
            _vote(24, 102, "2026-12-02T09:00:00", "overall", filtered=True, number="25.082"),
            # ohne Geschäft: zählt nirgends
            _vote(25, None, "2026-12-18T09:15:00", "final"),
        ],
        {"100": _entry(100, "24.500", "neu NR", ["social"]),
         "101": _entry(101, "25.1000", "Hunderttausend", []),
         "102": _entry(102, "25.082", "Zweiundachtzig", ["health", "social"])},
        "2026-12-11T10:00:00+00:00",
    )  # fmt: skip
    sr16 = _report(
        "sr", 5216,
        [
            # gleicher Beginn und gleiche ID wie die erste NR-Abstimmung: NR vor SR
            _vote(20, 100, "2026-12-01T09:00:00", number="24.500"),
            _vote(31, 100, "2026-12-17T09:00:00", "final", draft="10", number="24.500"),
            _vote(32, 100, "2026-12-17T08:00:00", "final", draft="9", number="24.500"),
            # übrige Zusammensetzung: pattern null
            _vote(33, 100, "2026-12-18T08:00:00", "final", groups=[("S", "yes"), ("V", "abstain")],
                  number="24.500", pattern=None),
            # Geschäft ohne Eintrag in businesses, Schlussabstimmung ohne draft
            _vote(34, 164, "2026-12-03T09:00:00", "final", draft=None, outcome="undetermined",
                  number="26.001"),
        ],
        {"100": _entry(100, "24.500", "neu SR", ["health"])},
        "2026-12-11T10:00:00Z",  # gleicher Zeitpunkt wie NR, anders geschrieben
    )  # fmt: skip
    return {r["id"]: r for r in (nr15, nr16, sr16)}


def _materialize(value):
    """SKIP (von der Methode offen) für die Testdatei durch einen festen Wert ersetzen."""
    open_values = {"type": {"code": "offen", "label": LABEL}, "stand": [],
                   "source": {"name": "Quelle", "report": "offen"}}  # fmt: skip
    if isinstance(value, dict):
        return {k: (open_values.get(k, "offen") if v is SKIP else _materialize(v))
                for k, v in value.items()}  # fmt: skip
    if isinstance(value, list):  # Zeilen des Suchindex: offene Spalte als null
        return [None if v is SKIP else _materialize(v) for v in value]
    return value


def _write(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.name.startswith(("search-", "stand-")):  # ohne Einrückung (methode.md)
        path.write_text(compact(doc), encoding="utf-8")
    else:
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def write_derived(folder: Path) -> None:
    """Alle abgeleiteten Dateien (beide Räte, Suchindex) aus den Berichten im Ordner."""
    by_path: dict[Path, dict] = {}
    load_exports([folder], by_path)
    files = {**expected_files(folder, by_path), **expected_search_files(folder, by_path)}
    for name, doc in files.items():
        _write(folder / name, _materialize(doc))


@pytest.fixture
def export(tmp_path: Path) -> Path:
    for rid, rep in _reports().items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    return tmp_path


def _load(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding="utf-8"))


def check(folder: Path) -> Findings:
    by_path: dict[Path, dict] = {}
    load_exports([folder], by_path)
    f = Findings()
    for d in load_derived([folder]):
        check_search(d, _check_combined(d, by_path, f), f)
    return f


# Regeln von Hand -----------------------------------------------------------------------------


def test_natural_order():
    assert natural("25.082") < natural("25.1000")
    assert natural("9") < natural("10")
    assert natural("1a") < natural("1b") and natural("1") < natural("1a")
    assert natural("2") < natural("a")  # Ziffern vor Text an derselben Stelle


@pytest.mark.parametrize(
    ("outcome", "position", "opposed"),
    [("accepted", "no", True), ("accepted", "yes", False), ("rejected", "yes", True),
     ("rejected", "no", False), ("accepted", "split", False), ("accepted", "abstain", False),
     ("undetermined", "no", False), ("undetermined", "yes", False)],
)  # fmt: skip
def test_opposed(outcome, position, opposed):
    v = {"result": {"outcome": outcome}, "groups": [{"group": "S", "position": position}]}
    assert vote_opposed(v) is opposed


def test_session_by_hand(export):
    s = _load(export, "session-5216.json")
    assert s["reports"] == {"nr": "nr-5216", "sr": "sr-5216"}
    assert list(s["councils"]) == ["nr", "sr"]
    assert s["status"] == "provisional"
    assert s["businesses"] == {"total": 4, "both": 1}  # 100, 101, 102, 164; nur 100 in beiden
    assert s["councils"]["nr"]["businesses"] == 3 and s["councils"]["sr"]["businesses"] == 2
    assert s["councils"]["nr"]["topBusiness"]["title"] == _t("neu NR")
    social, health = s["topicFields"]
    assert (social["businesses"], social["nr"], social["sr"], social["items"]) == (
        2,
        2,
        0,
        [100, 102],
    )
    assert (health["businesses"], health["nr"], health["sr"], health["items"]) == (
        2,
        1,
        1,
        [100, 102],
    )
    assert s["withoutField"] == 2  # 101 und 164
    keys = [(f["businessId"], (f["draft"] or {}).get("number")) for f in s["finals"]]
    assert keys == [(100, "1"), (100, "9"), (100, "10"), (102, "1"), (101, "1"), (164, None)]
    first = s["finals"][0]
    # jüngster Bericht: gleicher Abruf, NR vor SR
    assert first["title"] == _t("neu NR") and first["topicFields"] == ["social", "health"]
    assert [v["id"] for v in first["votes"]["nr"]] == ["21"]
    assert first["votes"]["nr"][0]["opposed"] is True
    assert first["votes"]["sr"][0]["opposed"] is False  # Enthaltung zählt nicht
    assert first["opposed"] is True
    # pattern und filtered: Kopien aus dem Bericht, Schlüssel in der Folge der Methode
    assert list(first["votes"]["nr"][0]) == [
        "id", "start", "result", "groups", "opposed", "pattern", "filtered"
    ]  # fmt: skip
    assert (first["votes"]["nr"][0]["pattern"], first["votes"]["nr"][0]["filtered"]) == (0, False)
    assert first["votes"]["sr"][0]["pattern"] is None  # übrige Zusammensetzung
    assert s["finals"][3]["opposed"] is True  # abgelehnt, S dafür
    assert s["finals"][4]["opposed"] is False  # gespalten zählt nicht
    fallback = s["finals"][5]
    assert fallback["type"] == {"code": None, "label": _t("Motion")} and fallback["draft"] is None
    assert fallback["number"] == "26.001" and "nr" not in fallback["votes"]
    # opposed: 100/1, 100/9, 100/10 (je V dagegen) und 102; nicht 101 (split) und 164
    assert s["finalsSummary"] == {"entries": 6, "opposed": 4, "nr": 3, "sr": 4}


def test_shard_by_hand(export):
    shard = _load(export, "businesses/36.json")  # 100 und 164 mod 64 = 36
    assert list(shard["businesses"]) == ["100", "164"]
    b = shard["businesses"]["100"]
    assert b["source"] == {"name": "Quelle", "report": "nr-5216"}
    assert b["business"]["title"] == _t("neu NR")
    assert [s["report"] for s in b["stations"]] == ["nr-5215", "nr-5216", "sr-5216"]
    sr = b["stations"][2]
    assert [v["id"] for v in sr["votes"]] == ["20", "32", "31", "33"]
    assert "groups" not in sr["votes"][0] and "groups" in sr["votes"][1]
    assert b["groups"]["nr"] == [{"code": "S", "abbr": _t("S")}, {"code": "V", "abbr": _t("V")},
                                 {"code": "X", "abbr": _t("X")}]  # fmt: skip
    assert b["totals"] == {"nr": {"votes": 3, "counted": 3}, "sr": {"votes": 4, "counted": 4}}
    assert _load(export, "businesses/38.json")["businesses"]["102"]["totals"] == {
        "nr": {"votes": 2, "counted": 1}
    }
    assert all((export / f"businesses/{k}.json").exists() for k in range(64))


def test_clean_export_passes(export):
    f = check(export)
    assert f.ok, [(x.code, x.where, x.message) for x in f.items]
    assert not f.items


# Mutationsproben -----------------------------------------------------------------------------


def _mutate(folder: Path, name: str, fn) -> None:
    doc = _load(folder, name)
    fn(doc)
    _write(folder / name, doc)


def _set(path: list, value):
    def fn(doc):
        obj = doc
        for p in path[:-1]:
            obj = obj[p]
        obj[path[-1]] = value(obj[path[-1]]) if callable(value) else value

    return fn


MUTATIONS = [
    ("session-5216.json", _set(["businesses", "total"], lambda x: x + 1), "session_both_mismatch"),
    ("session-5216.json", _set(["businesses", "both"], 0), "session_both_mismatch"),
    ("session-5216.json", _set(["councils", "nr", "businesses"], 4), "session_both_mismatch"),
    (
        "session-5216.json",
        _set(["councils", "sr", "totals", "counted"], 0),
        "session_both_mismatch",
    ),
    ("session-5216.json", _set(["councils", "nr", "belowMinimum"], 1), "session_both_mismatch"),
    ("session-5216.json", _set(["topicFields", 0, "items"], [100]), "session_both_mismatch"),
    ("session-5216.json", _set(["topicFields", 1, "sr"], 2), "session_both_mismatch"),
    ("session-5216.json", _set(["withoutField"], 1), "session_both_mismatch"),
    ("session-5216.json", _set(["status"], "final"), "session_both_mismatch"),
    ("session-5216.json", _set(["start"], "2026-12-01"), "session_both_mismatch"),
    ("session-5216.json", _set(["source", "sr", "downloadedAt"], "x"), "session_both_mismatch"),
    (
        "session-5216.json",
        _set(["reports"], {"sr": "sr-5216", "nr": "nr-5216"}),
        "session_both_mismatch",
    ),
    (
        "session-5216.json",
        _set(["finals", 0, "votes", "sr", 0, "opposed"], True),
        "session_both_mismatch",
    ),
    ("session-5216.json", _set(["finals", 4, "opposed"], True), "session_both_mismatch"),
    # pattern und filtered der Schlussabstimmungen (ab Regeln 0.16.0)
    (
        "session-5216.json",
        _set(["finals", 0, "votes", "nr", 0, "pattern"], 1),
        "session_both_mismatch",
    ),
    (
        "session-5216.json",
        _set(["finals", 0, "votes", "sr", 0, "pattern"], 0),
        "session_both_mismatch",
    ),
    (
        "session-5216.json",
        _set(["finals", 0, "votes", "nr", 0, "filtered"], 0),
        "session_both_mismatch",
    ),
    (
        "session-5216.json",
        lambda d: d["finals"][0]["votes"]["nr"][0].pop("pattern"),
        "session_both_mismatch",
    ),
    (
        "session-5216.json",
        lambda d: d["finals"][0]["votes"]["nr"].__setitem__(
            0, dict(reversed(d["finals"][0]["votes"]["nr"][0].items()))
        ),
        "session_both_mismatch",
    ),
    ("session-5216.json", _set(["finals", 0, "title"], _t("neu SR")), "session_both_mismatch"),
    ("session-5216.json", _set(["finalsSummary", "sr"], 3), "session_both_mismatch"),
    ("session-5216.json", lambda d: d["finals"].reverse(), "session_both_finals"),
    ("session-5216.json", lambda d: d["finals"].pop(), "session_both_finals"),
    (
        "businesses/36.json",
        _set(["businesses", "100", "source", "report"], "sr-5216"),
        "business_shard_mismatch",
    ),
    (
        "businesses/36.json",
        _set(["businesses", "100", "totals", "sr", "counted"], 3),
        "business_shard_mismatch",
    ),
    (
        "businesses/36.json",
        lambda d: d["businesses"]["100"]["stations"].reverse(),
        "business_shard_stations",
    ),
    (
        "businesses/36.json",
        lambda d: d["businesses"]["100"]["stations"][2]["votes"].reverse(),
        "business_shard_mismatch",
    ),
    (
        "businesses/36.json",
        _set(["businesses", "100", "stations", 0, "votes", 0, "groups"], []),
        "business_shard_mismatch",
    ),
    (
        "businesses/36.json",
        lambda d: d["businesses"]["100"]["groups"]["nr"].reverse(),
        "business_shard_mismatch",
    ),
    (
        "businesses/36.json",
        _set(["businesses", "100", "topicFields", 0, "label"], LABEL),
        "business_shard_mismatch",
    ),
    ("businesses/36.json", _set(["shards"], 32), "business_shard_mismatch"),
    (
        "businesses/36.json",
        lambda d: d.update(businesses=dict(reversed(d["businesses"].items()))),
        "business_shard_assignment",
    ),
    ("businesses/36.json", lambda d: d["businesses"].pop("164"), "business_shard_assignment"),
    (
        "businesses/37.json",
        lambda d: d["businesses"].update({"100": {}}),
        "business_shard_assignment",
    ),
    (
        "businesses/37.json",
        lambda d: d["businesses"].update({"165": {}}),
        "business_shard_assignment",
    ),
]


@pytest.mark.parametrize(("name", "fn", "code"), MUTATIONS)
def test_mutation_turns_red(export, name, fn, code):
    _mutate(export, name, fn)
    f = check(export)
    assert code in f.codes("error"), [(x.code, x.where) for x in f.items]
    hit = next(x for x in f.items if x.code == code)
    assert hit.expected is not None or hit.actual is not None


def test_missing_and_orphan_files(export):
    (export / "session-5215.json").unlink()
    (export / "businesses" / "7.json").unlink()
    _write(export / "session-5299.json", _load(export, "session-5216.json"))
    _write(export / "businesses" / "index.json", {})
    _write(export / "businesses" / "100.json", {})
    f = check(export)
    missing = {x.where for x in f.items if x.code == "combined_missing"}
    orphan = {Path(x.where).name for x in f.items if x.code == "combined_orphan"}
    assert {Path(w).name for w in missing} == {"session-5215.json", "7.json"}
    assert orphan == {"session-5299.json", "index.json", "100.json"}


def test_inconsistent_reports(export):
    _mutate(export, "sr-5216.json", _set(["legislature"], 51))
    assert "combined_input" in check(export).codes("error")


def test_without_derived_files_no_error(tmp_path):
    reports = _reports()
    _write(tmp_path / "nr-5216.json", reports["nr-5216"])
    assert not check(tmp_path).items  # ein Rat ohne combine: kein Befund
    _write(tmp_path / "sr-5216.json", reports["sr-5216"])
    f = check(tmp_path)
    assert f.ok and f.codes("info") == {"combined_absent"}


# Einbindung in verify ------------------------------------------------------------------------


def test_derived_files_are_not_reports(export):
    by_path: dict[Path, dict] = {}
    reports = load_exports([export], by_path)
    assert sorted(reports) == ["nr-5215", "nr-5216", "sr-5216"]
    assert all(p.parent == export for p in by_path)


def test_latest_session_ignores_session_files(export):
    f = Findings()
    chosen = [p.name for p in latest_session_files([export], f)]
    assert chosen == ["nr-5216.json", "sr-5216.json"]
    hint = next(x for x in f.items if x.code == "latest_session_only")
    assert "2 Sessionen beider Räte und die Schalen businesses/" in hint.message


def test_run_checks_derived_files(export, monkeypatch):
    # Die minimalen Berichte taugen nicht für P4 der Berichte: hier nur die Einbindung
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    findings, _ = run([export], None, None)
    assert not {c for c in findings.codes("error") if not c.startswith("schema_")}
    _mutate(export, "businesses/36.json", _set(["businesses", "100", "totals", "nr", "votes"], 9))
    findings, _ = run([export], None, None)
    assert "business_shard_mismatch" in findings.codes("error")


def test_schema_accepts_derived_files(export):
    docs = [(n, _load(export, n), True) for n in ("session-5216.json", "businesses/36.json")]
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=docs)
    assert not f.items, [(x.code, x.where) for x in f.items]
    bad = copy.deepcopy(docs[0][1])
    bad["finals"][0]["votes"]["nr"][0]["lastName"] = "x"
    bad["extra"] = 1
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=[("session-5216.json", bad, True)])
    assert {"schema_unknown_key", "schema_person_key"} <= f.codes("error")
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=[("session-1.json", {"kind": "x"}, True)])
    assert f.codes("error") == {"schema_type"}


def test_single_derived_file_only_hint(export, monkeypatch):
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    findings, _ = run([export / "session-5216.json", export / "nr-5216.json"], None, None)
    assert "combined_not_checked" in findings.codes("info")


def test_unreadable_report(export):
    _mutate(export, "sr-5216.json", lambda d: d["votes"][0].update(start="kein Datum"))
    f = check(export)
    assert "combined_input" in f.codes("error")


HEADLINE = {
    "first": 0, "second": 1, "close": False, "tie": False, "tiedWith": [],
    "coverage": {"count": 1, "share": None},
}  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [
        lambda h: h["coverage"].update(count=2),
        lambda h: h["coverage"].update(share=0.5),
        lambda h: h.update(coverage=None),
        lambda h: h.pop("coverage"),
    ],
)
def test_headline_coverage_copied(tmp_path, change):
    """headline.coverage (Regeln 0.12.0) steht als Kopie in councils.<rat>.headline."""
    reports = _reports()
    reports["nr-5216"]["headline"] = copy.deepcopy(HEADLINE)
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    assert _load(tmp_path, "session-5216.json")["councils"]["nr"]["headline"] == HEADLINE
    assert check(tmp_path).ok
    f = Findings()
    doc = _load(tmp_path, "session-5216.json")
    check_export_schema({}, {}, {}, "x", f, combined=[("session-5216.json", doc, True)])
    assert not f.items, [(x.code, x.where) for x in f.items]
    _mutate(tmp_path, "session-5216.json", lambda d: change(d["councils"]["nr"]["headline"]))
    f = check(tmp_path)
    hits = [x for x in f.errors() if x.code == "session_both_mismatch" and "headline" in x.where]
    assert hits, [(x.code, x.where) for x in f.items]


# Legislatur beider Räte (legislature-<n>.json) -----------------------------------------------


def _leg_report(council: str, reports: list[dict], businesses: dict, downloaded: str,
                status: str = "provisional") -> dict:  # fmt: skip
    """Legislaturbericht aus Sessionsberichten desselben Rats (nur Felder, die combine liest)."""
    rep = _report(council, 0, [v for r in reports for v in r["votes"]], businesses, downloaded,
                  status=status, start=min(r["start"] for r in reports),
                  end=max(r["end"] for r in reports))  # fmt: skip
    rep.update(id=f"{council}-leg52", kind="legislature", title=_t("52. Legislatur"))
    rep["sessions"] = [r["id"] for r in reports]
    rep.pop("sessionType")
    return rep


def _leg_reports() -> dict[str, dict]:
    reports = _reports()
    nr = _leg_report(
        "nr", [reports["nr-5215"], reports["nr-5216"]],
        {"100": _entry(100, "24.500", "Legislatur NR", ["social"]),
         "101": _entry(101, "25.1000", "Hunderttausend", []),
         "102": _entry(102, "25.082", "Zweiundachtzig", ["health", "social"])},
        "2026-12-11T10:00:00+00:00", status="final",
    )  # fmt: skip
    sr = _leg_report(
        "sr", [reports["sr-5216"]],
        {"100": _entry(100, "24.500", "Legislatur SR", ["health"]),
         "164": _entry(164, "26.001", "Ohne Feld", [])},
        "2026-12-11T09:00:00+00:00",
    )  # fmt: skip
    return {**reports, nr["id"]: nr, sr["id"]: sr}


@pytest.fixture
def leg_export(tmp_path: Path) -> Path:
    for rid, rep in _leg_reports().items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    return tmp_path


def test_legislature_by_hand(leg_export):
    d = _load(leg_export, "legislature-52.json")
    assert (d["id"], d["kind"], d["legislature"]) == ("legislature-52", "legislatureBoth", 52)
    assert "sessionType" not in d
    assert d["title"] == _t("52. Legislatur")
    assert (d["start"], d["end"]) == ("2026-09-08", "2026-12-18")
    assert d["status"] == "provisional"  # SR-Bericht vorläufig
    assert d["reports"] == {"nr": "nr-leg52", "sr": "sr-leg52"}
    assert d["source"]["sr"]["downloadedAt"] == "2026-12-11T09:00:00+00:00"
    assert d["topicFieldsVersion"] == "0.2.0"
    assert list(d["councils"]) == ["nr", "sr"]
    assert d["councils"]["nr"]["businesses"] == 3 and d["councils"]["sr"]["businesses"] == 2
    assert d["councils"]["nr"]["report"] == "nr-leg52"
    assert d["councils"]["nr"]["topBusiness"]["title"] == _t("Legislatur NR")
    # 100, 101, 102, 164; nur 100 in beiden Räten: total = 3 + 2 - 1
    assert d["businesses"] == {"total": 4, "both": 1}
    social, health = d["topicFields"]
    assert social == {"id": "social", "label": _t("Sozial"), "businesses": 2, "nr": 2, "sr": 0}
    assert health == {"id": "health", "label": _t("Gesundheit"), "businesses": 2, "nr": 1,
                      "sr": 1}  # fmt: skip
    assert d["withoutField"] == 2  # 101 und 164
    assert [s["sessionId"] for s in d["sessions"]] == [5215, 5216]
    s15, s16 = d["sessions"]
    assert s15["councils"] == ["nr"] and s16["councils"] == ["nr", "sr"]
    assert s15["finals"] == {"entries": 0, "opposed": 0, "nr": 0}
    assert s16["finals"] == {"entries": 6, "opposed": 4, "nr": 3, "sr": 4}
    assert s16["opposed"] == [True, True, True, True, False, False]
    # finalVotes: gleiche Folge wie opposed, je Rat id, pattern, filtered der Session-Datei
    assert s15["finalVotes"] == []
    assert s16["finalVotes"][0] == {
        "nr": [{"id": "21", "pattern": 0, "filtered": False}],
        "sr": [{"id": "33", "pattern": None, "filtered": False}],
    }
    assert s16["finalVotes"][5] == {"sr": [{"id": "34", "pattern": 0, "filtered": False}]}
    assert list(s16)[-2:] == ["opposed", "finalVotes"]
    assert s16["businesses"] == 4 and s15["businesses"] == 1
    assert s16["status"] == "provisional" and s15["status"] == "final"
    assert d["finalsSummary"] == {"entries": 6, "opposed": 4, "nr": 3, "sr": 4}


def test_legislature_clean_passes(leg_export):
    f = check(leg_export)
    assert f.ok and not f.items, [(x.code, x.where, x.message) for x in f.items]


LEG_MUTATIONS = [
    (_set(["businesses", "total"], 5), "legislature_both_mismatch"),
    (_set(["businesses", "both"], 0), "legislature_both_mismatch"),
    (_set(["legislature"], "52"), "legislature_both_mismatch"),
    (_set(["status"], "final"), "legislature_both_mismatch"),
    (_set(["end"], "2026-12-17"), "legislature_both_mismatch"),
    (_set(["reports"], {"sr": "sr-leg52", "nr": "nr-leg52"}), "legislature_both_mismatch"),
    (_set(["source", "nr", "rulesVersion"], "9.9.9"), "legislature_both_mismatch"),
    (_set(["topicFieldsVersion"], None), "legislature_both_mismatch"),
    (_set(["councils", "sr", "businesses"], 3), "legislature_both_mismatch"),
    (_set(["councils", "nr", "totals", "counted"], 0), "legislature_both_mismatch"),
    (_set(["councils", "nr", "patterns", "other", "maxCount"], 1), "legislature_both_mismatch"),
    (_set(["councils", "nr", "topBusiness", "title"], _t("x")), "legislature_both_mismatch"),
    (lambda d: d["councils"].pop("sr"), "legislature_both_mismatch"),
    (_set(["topicFields", 1, "businesses"], 3), "legislature_both_mismatch"),
    (_set(["topicFields", 0, "sr"], 1), "legislature_both_mismatch"),
    (_set(["topicFields", 0, "items"], [100, 102]), "legislature_both_mismatch"),
    (_set(["withoutField"], 1), "legislature_both_mismatch"),
    (lambda d: d.update(sessionType="1861001"), "legislature_both_mismatch"),
    (_set(["sessions", 1, "businesses"], 3), "legislature_both_mismatch"),
    (_set(["sessions", 1, "councils"], ["sr", "nr"]), "legislature_both_mismatch"),
    (_set(["sessions", 1, "finals", "opposed"], 3), "legislature_both_mismatch"),
    (lambda d: d["sessions"][0]["finals"].pop("nr"), "legislature_both_mismatch"),
    (_set(["sessions", 1, "opposed", 4], True), "legislature_both_mismatch"),
    (lambda d: d["sessions"][1]["opposed"].pop(), "legislature_both_mismatch"),
    # finalVotes (ab Regeln 0.16.0)
    (_set(["sessions", 1, "finalVotes", 0, "sr", 0, "pattern"], 0), "legislature_both_mismatch"),
    (
        _set(["sessions", 1, "finalVotes", 0, "nr", 0, "filtered"], True),
        "legislature_both_mismatch",
    ),
    (_set(["sessions", 1, "finalVotes", 0, "nr", 0, "id"], "20"), "legislature_both_mismatch"),
    (lambda d: d["sessions"][1]["finalVotes"].reverse(), "legislature_both_mismatch"),
    (
        lambda d: d["sessions"][1]["finalVotes"][0]["sr"].append(
            {"id": "31", "pattern": 0, "filtered": False}
        ),
        "legislature_both_mismatch",
    ),
    (lambda d: d["sessions"][1].pop("finalVotes"), "legislature_both_mismatch"),
    (
        lambda d: d["sessions"].__setitem__(
            1, {"finalVotes": d["sessions"][1].pop("finalVotes"), **d["sessions"][1]}
        ),
        "legislature_both_mismatch",
    ),
    (_set(["sessions", 0, "status"], "provisional"), "legislature_both_mismatch"),
    (_set(["finalsSummary", "entries"], 7), "legislature_both_mismatch"),
    (_set(["finalsSummary", "sr"], 3), "legislature_both_mismatch"),
    (lambda d: d["sessions"].reverse(), "legislature_both_sessions"),
    (lambda d: d["sessions"].pop(0), "legislature_both_sessions"),
    (lambda d: d.pop("sessions"), "legislature_both_sessions"),
]


@pytest.mark.parametrize(("fn", "code"), LEG_MUTATIONS)
def test_legislature_mutation_turns_red(leg_export, fn, code):
    _mutate(leg_export, "legislature-52.json", fn)
    f = check(leg_export)
    assert code in f.codes("error"), [(x.code, x.where) for x in f.items]
    hit = next(x for x in f.items if x.code == code)
    assert hit.expected is not None or hit.actual is not None


def test_legislature_one_council(tmp_path):
    """Nur ein Legislaturbericht: both = 0, nur dieser Rat; Sessionen beider Räte bleiben."""
    reports = _leg_reports()
    reports.pop("sr-leg52")
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    d = _load(tmp_path, "legislature-52.json")
    assert d["businesses"] == {"total": 3, "both": 0} and list(d["councils"]) == ["nr"]
    assert list(d["source"]) == ["nr"] and "sr" not in d["topicFields"][0]
    assert d["finalsSummary"] == {"entries": 6, "opposed": 4, "nr": 3, "sr": 4}
    assert check(tmp_path).ok


def test_legislature_sessions_by_report_field(leg_export):
    """Massgeblich ist legislature der Sessionsberichte, nicht sessions der Legislaturberichte."""
    _mutate(leg_export, "nr-5215.json", _set(["legislature"], 51))
    f = check(leg_export)
    hits = [x for x in f.errors() if x.code == "legislature_both_sessions"]
    assert hits and (hits[0].expected, hits[0].actual) == ("[5216]", "[5215, 5216]")


def test_legislature_missing_and_orphan(leg_export):
    (leg_export / "legislature-52.json").rename(leg_export / "legislature-53.json")
    f = check(leg_export)
    assert {Path(x.where).name for x in f.items if x.code == "combined_missing"} == {
        "legislature-52.json"
    }
    assert {Path(x.where).name for x in f.items if x.code == "combined_orphan"} == {
        "legislature-53.json"
    }


def test_legislature_without_leg_report_no_file(export):
    """Ohne Legislaturbericht keine Datei, auch mit Sessionsberichten der Legislatur."""
    assert not (export / "legislature-52.json").exists()
    _write(export / "legislature-52.json", {})
    assert "combined_orphan" in check(export).codes("error")


@pytest.mark.parametrize(
    ("name", "fn"),
    [
        ("sr-leg52.json", _set(["title"], _t("andere"))),
        ("sr-leg52.json", _set(["topicFields", "version"], "0.1.0")),
        ("sr-leg52.json", _set(["legislature"], 51)),
        ("sr-leg52.json", _set(["id"], "sr-leg53")),
        ("sr-leg52.json", _set(["council"], "NR")),
        ("nr-leg52.json", lambda d: d["votes"][0].update(start="kein Datum")),
    ],
)
def test_legislature_inputs(leg_export, name, fn):
    _mutate(leg_export, name, fn)
    assert "combined_input" in check(leg_export).codes("error")


def test_legislature_file_not_a_report(leg_export):
    by_path: dict[Path, dict] = {}
    reports = load_exports([leg_export], by_path)
    assert "legislature-52" not in reports
    f = Findings()
    latest_session_files([leg_export], f)
    hint = next(x for x in f.items if x.code == "latest_session_only")
    assert "2 Sessionen beider Räte, 1 Legislaturen beider Räte" in hint.message


def test_schema_accepts_legislature_file(leg_export):
    doc = _load(leg_export, "legislature-52.json")
    f = Findings()
    check_export_schema({}, {}, {}, "x", f, combined=[("legislature-52.json", doc, True)])
    assert not f.items, [(x.code, x.where) for x in f.items]
    for change, code in [
        (lambda d: d.update(extra=1), "schema_unknown_key"),
        (lambda d: d["topicFields"][0].update(items=[100]), "schema_unknown_key"),
        (lambda d: d["sessions"][0].update(memberId=1), "schema_person_key"),
        (lambda d: d.pop("sessions"), "schema_missing_key"),
        (lambda d: d["sessions"][1]["opposed"].__setitem__(0, 1), "schema_type"),
    ]:
        bad = copy.deepcopy(doc)
        change(bad)
        f = Findings()
        check_export_schema({}, {}, {}, "x", f, combined=[("legislature-52.json", bad, True)])
        assert code in f.codes("error"), code
