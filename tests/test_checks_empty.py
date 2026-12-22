"""Leere Ausschnitte (docs/methode.md, «Leere Ausschnitte») und Vorlegislatur im Lauf eines Rats.

Gebaut mit der Pipeline aus erfundenen Rohdaten: eine Session, in der jede Abstimmung fast
einstimmig ist (0 gezählte), und eine neue Legislatur, die das Band der Vorlegislatur braucht. Der
unveränderte Export muss grün sein, jede erfundene Angabe rot (Mutationsprobe pro Zeile der
Tabelle).
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

import checks_fixtures
import pytest
from checks_fixtures import SESSION, write_snapshot

from checks.__main__ import main
from checks.config import load_rules
from checks.empty import check_empty
from checks.findings import Findings
from checks.index import check_index
from checks.verify import run

FETCHED = "20261206T160000Z"


def _session(sid: int, leg: int, start: str, end: str) -> dict:
    return {**SESSION, "id": sid, "legislature": leg, "name": f"S{sid}", "start": start, "end": end}


def _build(root: Path, out: Path, leg: int, sessions: list[tuple[dict, int, bool]]) -> Path:
    """Legislatur in den Ordner out bauen, Rohdaten unter root/raw. sessions: (Session, Anzahl
    Abstimmungen, alle einstimmig)."""
    from pipeline import build
    from pipeline.config import load_rules as pipeline_rules
    from pipeline.councils import council

    raw = root / "raw" / "parl_ws"
    folders = {}
    with pytest.MonkeyPatch.context() as mp:
        for i, (s, n, unanimous) in enumerate(sessions):
            with pytest.MonkeyPatch.context() as inner:
                if unanimous:
                    inner.setattr(checks_fixtures, "special", lambda vid, votes, subject: (
                        [("+" if t in "+-" else t, g) for t, g in votes], subject))  # fmt: skip
                folders[s["id"]] = write_snapshot(raw, n, FETCHED, s, vid_offset=1000 * i)
        mp.setattr(build, "RAW", raw.parent)
        mp.setattr(build, "today", lambda: date(2026, 12, 6))
        mp.setattr(build.parl_ws, "list_sessions", lambda _: [s for s, *_ in sessions])
        mp.setattr(build, "snapshot_for", lambda c, s, **_: folders[s["id"]])
        mp.setattr(build.transform, "write_clean", lambda *a: None)
        build.build_legislature(council("NR"), leg, pipeline_rules(), out)
    return raw


def _load(folder: Path, name: str) -> dict:
    return json.loads((folder / f"{name}.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def with_empty(tmp_path_factory):
    root = tmp_path_factory.mktemp("leer")
    sessions = [
        (_session(9997, 52, "2026-06-01", "2026-06-19"), 12, True),
        (_session(9998, 52, "2026-09-07", "2026-09-25"), 40, False),
    ]
    raw = _build(root, root / "web", 52, sessions)
    return raw, root / "web"


def test_empty_session_passes_with_raw_data(with_empty):
    raw, folder = with_empty
    rep = _load(folder, "nr-9997")
    assert rep["totals"] == {"votes": 12, "counted": 0, "filtered": 12}
    findings, meta = run([folder], raw, None)
    assert findings.ok, findings.errors()[:5]
    assert "nr-9997" in {r["id"] for r in meta["reports"]}


def _set(*path, value):
    def fn(doc):
        for key in path[:-1]:
            doc = doc[key]
        doc[path[-1]] = value

    return fn


SHARE = {"count": 0, "share": 0.0}
MUTATIONS = {
    "totals": _set("totals", "filtered", value=11),
    "belowMinimum": _set("belowMinimum", value=False),
    "votes.pattern": _set("votes", 3, "pattern", value=0),
    "votes.filterReason": _set("votes", 3, "filterReason", value=None),
    "votes.filtered": _set("votes", 3, "filtered", value=False),
    "coalitionTypes": _set("coalitionTypes", 0, "share", value=0.0),
    "alternativeDefinitions": _set("alternativeDefinitions", "center_both_sides", value=SHARE),
    "byVoteType": _set("byVoteType", "detail", value={"votes": 0, "cross": 0, "share": None}),
    "sensitivity": _set("sensitivity", "0.10", "main", value={"count": 0, "share": None}),
    "sideShareSensitivity": _set("sideShareSensitivity", "0.60", "main", "count", value=1),
    "perBusinessEqual": _set("perBusinessEqual", value={"businesses": 0, "share": None}),
    "coalitions": lambda d: d["coalitions"].append({"majority": [], "count": 0}),
    "agreementMatrix": _set("agreementMatrix", 0, "share", value=1.0),
    "agreementMatrix.n": _set("agreementMatrix", 0, "n", value=1),
    "agreementMatrix.pair": lambda d: d["agreementMatrix"].pop(),
    "cohesion": _set("cohesion", 0, "median", value=1.0),
    "cohesion.values": _set("cohesion", 0, "values", value=[1.0]),
    "majorityShare": _set("majorityShare", 0, "share", value=0.0),
    "unity": _set("unity", 0, "unanimous", value=12),
    "groupCombinations": _set("groupCombinations", 0, "together", value=1),
    "exampleVote": _set("exampleVote", value={"voteId": "1", "count": 0}),
    "headline": _set("headline", value={"first": 0, "second": None, "close": None, "tie": False,
                                        "tiedWith": [], "coverage": None}),
    "topBusiness": _set("topBusiness", value={"businessId": 1, "counted": 0, "tiedWith": []}),
    "crossCampScale": _set("crossCampScale", value={"value": 0.0}),
    "majoritySide": _set("majoritySide", "even", "share", value=1.0),
    "patterns.items": _set("patterns", "items", 0, "scale", value={"value": 0.0}),
    "patterns.other": _set("patterns", "other", "combinations", value=1),
    "patterns.coverage": _set("patterns", "coverage", "share", value=0.0),
    "patterns.perBusinessEqual": _set("patterns", "perBusinessEqual", "coverage", value=0.0),
    "topicFieldStats": _set("topicFieldStats", 0, "counted", value=1),
}  # fmt: skip


@pytest.mark.parametrize("name", MUTATIONS)
def test_every_field_of_the_table_is_checked(with_empty, name):
    """Jede Zeile der Tabelle, ohne Rohdaten."""
    rep = _load(with_empty[1], "nr-9997")
    clean = Findings()
    check_empty(rep, clean)
    assert clean.items == []
    MUTATIONS[name](rep)
    f = Findings()
    check_empty(rep, f)
    assert f.codes("error") == {"empty_scope"}
    assert any(name.split(".")[0] in x.where for x in f.items), [x.where for x in f.items]


@pytest.mark.parametrize(
    "name",
    ["perBusinessEqual", "alternativeDefinitions", "byVoteType", "sensitivity", "exampleVote",
     "headline", "topBusiness", "crossCampScale", "patterns.coverage", "agreementMatrix.n"],
)  # fmt: skip
def test_recomputation_finds_invented_values_too(with_empty, tmp_path, name):
    """Dieselbe Angabe auch in P2, unabhängig von der Tabelle in empty.py."""
    raw, folder = with_empty
    for rid in ("nr-9997", "nr-9998", "nr-leg52"):
        doc = _load(folder, rid)
        if rid == "nr-9997":
            MUTATIONS[name](doc)
        (tmp_path / f"{rid}.json").write_text(json.dumps(doc), encoding="utf-8")
    findings, _ = run([tmp_path], raw, None)
    assert [x for x in findings.errors() if x.check == "P2" and x.where.startswith("nr-9997")]


def test_threshold_without_votes_in_a_counted_report(with_empty):
    """{votes: 0} gilt in jedem Ausschnitt, auch wenn andere Schwellen Abstimmungen haben."""
    rep = _load(with_empty[1], "nr-9998")
    rep["sensitivity"]["0.20"] = {"votes": 0}
    f = Findings()
    check_empty(rep, f)
    assert f.items == []
    rep["sensitivity"]["0.20"] = {"votes": 0, "main": {"count": 0, "share": None}}
    check_empty(rep, f)
    assert f.codes("error") == {"empty_scope"}


def test_reports_that_must_not_exist(with_empty):
    """Ohne Abstimmungen kein Bericht; ohne gezählte keine eigene Achse."""
    rep = _load(with_empty[1], "nr-9997")
    own = {**rep, "axisBasis": rep["id"]}
    legislature = {**rep, "kind": "legislature"}
    nothing = {**rep, "votes": [], "totals": {"votes": 0, "counted": 0, "filtered": 0}}
    for doc, where in ((own, "totals"), (legislature, "totals"), (nothing, "votes")):
        f = Findings()
        check_empty(doc, f)
        assert any(x.where == f"nr-9997: {where}" or x.where == f"nr-9997: {where}.counted"
                   for x in f.errors())  # fmt: skip


def test_index_and_per_session_of_empty_session(with_empty):
    _, folder = with_empty
    reports = {n: _load(folder, n) for n in ("nr-9997", "nr-9998", "nr-leg52")}
    index = _load(folder, "index-nr")

    def errors(doc: dict) -> list[str]:
        f = Findings()
        check_index("index-nr.json", doc, reports, load_rules(), f)
        return [x.where for x in f.errors()]

    assert errors(index) == []
    entry = next(e for e in reports["nr-leg52"]["perSession"] if e["sessionId"] == "nr-9997")
    assert entry["counted"] == 0 and entry["belowMinimum"] and entry["crossCamp"]["share"] is None
    # Eine 0 pro Sachbereich steht nie im Index, ebenso kein leerer Sachbereich
    bad = copy.deepcopy(index)
    bad["topics"][0]["counts"]["nr-9997"] = 0
    assert any("counts[nr-9997]" in w for w in errors(bad))
    bad = copy.deepcopy(index)
    bad["topics"].append({**bad["topics"][0], "id": "99", "counts": {}})
    assert any("topics[99]" in w for w in errors(bad))
    # Die Session mit 0 gezählten darf nicht fehlen
    bad = copy.deepcopy(index)
    sessions = bad["legislatures"][0]["sessions"]
    bad["legislatures"][0]["sessions"] = [s for s in sessions if s["id"] != "nr-9997"]
    assert any("sessions[nr-9997]" in w for w in errors(bad))


def test_session_without_votes_must_not_be_listed(with_empty, tmp_path):
    """Session ohne Abstimmungen in axisSessions: Fehler, kein Abbruch."""
    raw, folder = with_empty
    copy_raw = tmp_path / "raw"
    copy_raw.mkdir()
    (copy_raw / "nr").mkdir()
    for s in (raw / "nr").iterdir():
        (copy_raw / "nr" / s.name).symlink_to(s.resolve())
    # später als alle: Sitze und Fraktionen kommen weiter aus der letzten mit Einzelstimmen
    late = _session(9999, 52, "2026-11-02", "2026-11-05")
    write_snapshot(copy_raw, 0, FETCHED, late)
    leg = _load(folder, "nr-leg52")
    leg["axisSessions"].append("nr-9999")
    leg["source"]["snapshots"]["nr-9999"] = FETCHED
    path = tmp_path / "nr-leg52.json"
    path.write_text(json.dumps(leg), encoding="utf-8")
    findings, _ = run([path], copy_raw, None)
    assert {x.code for x in findings.errors()} == {"empty_session"}


# Vorlegislatur -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def two_legislatures(tmp_path_factory):
    """52 mit vier abgeschlossenen Sessionen, 53 mit einer, im selben Ausgabeordner. Rohdaten
    der beiden Legislaturen getrennt: Der Lauf eines Rats hat nur die der neuen."""
    root = tmp_path_factory.mktemp("vorlegislatur")
    old = [
        (_session(9201 + i, 52, f"2025-{m:02d}-03", f"2025-{m:02d}-20"), 40 + i, False)
        for i, m in enumerate((3, 6, 9, 11))
    ]
    out = root / "web"
    _build(root / "alt", out, 52, old)
    new = [(_session(9301, 53, "2026-09-07", "2026-09-25"), 45, False)]
    return _build(root / "neu", out, 53, new), out, root / "alt" / "raw" / "parl_ws"


def _copy(folder: Path, target: Path, *names: str) -> Path:
    target.mkdir(exist_ok=True)
    # Zu jedem Legislaturbericht gehört die Datei der offenen Geschäfte
    for n in [*names, *(f"{n}-open" for n in names if n.startswith("nr-leg"))]:
        (target / f"{n}.json").write_text(json.dumps(_load(folder, n)), encoding="utf-8")
    return target


PREVIOUS = [f"nr-{i}" for i in range(9201, 9205)]


def test_single_council_run_needs_only_session_reports(two_legislatures, tmp_path):
    """Ordner nach der Methode: Sessionsberichte der 52., ohne Rohdaten und Legislaturbericht."""
    raw, folder, _ = two_legislatures
    assert _load(folder, "nr-9301")["crossCampScale"]["basis"] == "previous_legislature"
    export = _copy(folder, tmp_path / "e", "nr-9301", "nr-leg53", *PREVIOUS)
    findings, meta = run([export], raw, None)
    assert findings.ok, findings.errors()[:5]
    assert "previous_not_recomputed" in findings.codes("warning")
    assert "nr-9301" in {r["id"] for r in meta["reports"]}

    # Falsches Band: rot
    path = export / "nr-9301.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["crossCampScale"]["max"] = 0.99
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert "pattern_scale" in run([export], raw, None)[0].codes("error")


def test_require_raw_makes_missing_raw_data_an_error(two_legislatures, tmp_path):
    """--require-raw (deploy.yml): frühere Legislatur ohne Rohdaten rot, genau dieser Befund."""
    raw, folder, _ = two_legislatures
    names = ("nr-9301", "nr-leg53", "nr-leg52", *PREVIOUS)
    export = _copy(folder, tmp_path / "e", *names)
    findings, _ = run([export], raw, None, require_raw=True)
    assert [(x.code, x.where, x.actual) for x in findings.errors()] == [
        (
            "previous_not_recomputed",
            "NR Legislatur 52",
            "keine Rohdaten dieser Legislatur unter --raw",
        )
    ]
    assert run([export], raw, None)[0].ok
    with pytest.raises(ValueError, match="--raw"):
        run([export], None, None, require_raw=True)


@pytest.mark.parametrize(("extra", "code"), [((), 0), (("--require-raw",), 1)])
def test_require_raw_on_the_command_line(two_legislatures, tmp_path, monkeypatch, extra, code):
    raw, folder, _ = two_legislatures
    export = _copy(folder, tmp_path / "e", "nr-9301", "nr-leg53", "nr-leg52", *PREVIOUS)
    args = ["checks", "verify", "--export", str(export)]
    monkeypatch.setattr(sys, "argv", [*args, "--raw", str(raw), *extra])
    assert main() == code
    if extra:
        monkeypatch.setattr(sys, "argv", [*args, *extra])
        with pytest.raises(SystemExit) as stop:
            main()
        assert stop.value.code == 2


def test_previous_legislature_with_older_rules_passes(two_legislatures, tmp_path):
    """Die 52. behält ihre Regeln: ohne --allow-old-rules nur eine Warnung."""
    raw, folder, _ = two_legislatures
    export = _copy(folder, tmp_path / "e", "nr-9301", "nr-leg53", *PREVIOUS)
    for name in PREVIOUS:
        path = export / f"{name}.json"
        doc = json.loads(path.read_text("utf-8"))
        doc["source"]["rulesVersion"] = doc["source"]["rules"]["version"] = "0.18.0"
        path.write_text(json.dumps(doc), encoding="utf-8")
    findings, _ = run([export], raw, None)
    assert findings.ok, findings.errors()[:5]
    assert "rules_version_old" in findings.codes("warning")


def test_previous_reports_missing_is_error(two_legislatures, tmp_path):
    raw, folder, _ = two_legislatures
    export = _copy(folder, tmp_path / "keine", "nr-9301", "nr-leg53")
    assert run([export], raw, None)[0].codes("error") == {"pattern_scale_unverified"}
    export = _copy(folder, tmp_path / "eine", "nr-9301", "nr-leg53", "nr-leg52", *PREVIOUS[1:])
    hits = [x for x in run([export], raw, None)[0].errors() if x.code == "pattern_scale_unverified"]
    assert [x.expected for x in hits] == [["nr-9201"]]


def test_previous_legislature_with_raw_data_is_recomputed(two_legislatures, tmp_path):
    """Mit Rohdaten beider Legislaturen wird auch die frühere nachgerechnet; fehlt nur ein
    Snapshot, ist das wie bisher ein Fehler."""
    raw, folder, old_raw = two_legislatures
    both = tmp_path / "raw"
    (both / "nr").mkdir(parents=True)
    for source in (raw, old_raw):
        for s in (source / "nr").iterdir():
            (both / "nr" / s.name).symlink_to(s.resolve())
    export = _copy(folder, tmp_path / "e", "nr-9301", "nr-leg53", "nr-leg52", *PREVIOUS)
    findings, meta = run([export], both, None, require_raw=True)
    assert findings.ok, findings.errors()[:5]
    assert "previous_not_recomputed" not in findings.codes()
    assert {"nr-9201", "nr-leg52"} <= {r["id"] for r in meta["reports"]}
    (both / "nr" / "session_9202").unlink()
    assert "snapshot_missing" in run([export], both, None)[0].codes("error")
