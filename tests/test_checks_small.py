"""Sessionen ohne oder mit wenigen gezählten Abstimmungen (Supervision M0.8).

Nach `docs/methode.md`: unter der Mindestzahl (`filter.min_counted_votes`) nur Anzahlen, kein
Anteil und kein Band; ohne Abstimmung alle Anzahlen 0. Die Prüfung darf daran nicht abbrechen
und keinen Fehlalarm geben, eine absichtlich falsche Zahl muss rot werden (Mutationsprobe).

Die Tests mit echten Berichten leiten die Testexporte aus den lokalen Exporten ab
(`tests/checks_derive.py`) und laufen nur, wenn diese da sind (nicht in CI); die Tests der
Nachrechnung laufen überall mit den synthetischen Rohdaten aus `checks_fixtures.py`.
"""

from __future__ import annotations

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest
from checks_derive import derive_session
from checks_fixtures import write_snapshot

from checks.config import load_rules, rules_from_export
from checks.findings import Findings
from checks.raw import load_snapshot
from checks.recompute import build_basis, expected_report
from checks.verify import run

RULES = load_rules()
EXPORTS = Path("web/public/data/sessions")
RAW = Path("data/raw/parl_ws")
# Hinweise und Warnungen echter Daten, die mit wenigen Abstimmungen nichts zu tun haben
NOISE = {"case_unchecked", "vacancy", "not_recomputed", "rules_version_old"}


def _shares(obj: object, path: str = ""):
    """Alle Werte unter einem Schlüssel «share» (auch in Listen), mit Pfad."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if k == "share":
                yield p, v
            yield from _shares(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _shares(v, f"{path}[{i}]")


# Nachrechnung mit synthetischen Rohdaten (läuft auch in CI) --------------------------------


def test_snapshot_without_votes_loads(tmp_path):
    f = Findings()
    snap = load_snapshot(write_snapshot(tmp_path, n_votes=0), "NR", 200, f)
    assert snap.votes == []  # Abruf der leeren Liste zählt für den Status
    assert not f.errors()


def test_own_axis_without_votes_does_not_crash(tmp_path):
    """Eigene Achse ohne Einzelstimmen: keine Fraktion, nicht bestimmbar, alle Anzahlen 0.
    Einen Bericht darf es dann nicht geben (axis_undetermined)."""
    basis, votes = build_basis("nr-9999", "NR", [], RULES, [])
    assert (basis.groups, basis.center, basis.seats, basis.excluded) == ([], None, {}, {})
    rep = expected_report(votes, basis, RULES)
    assert rep["totals"] == {"votes": 0, "counted": 0, "filtered": 0}
    assert rep["belowMinimum"] is True
    assert rep["coalitions"] == [] and rep["exampleVote"] is None
    assert all(v is None for _, v in _shares(rep))


def test_last_session_without_votes_has_no_groups(tmp_path):
    """Ohne eine Session mit Einzelstimmen bleibt keine Fraktion. Welche Session zählt, wählt
    last_with_ballots (tests/test_checks_axis.py)."""
    snap = load_snapshot(write_snapshot(tmp_path, n_votes=40), "NR", 200, Findings())
    basis, votes = build_basis("nr-leg52", "NR", snap.votes, RULES, [])
    assert basis.groups == [] and basis.excluded == {}
    assert expected_report(votes, basis, RULES)["totals"]["votes"] == 40


@pytest.mark.parametrize("n", [0, 1, 5, 29])
def test_session_scope_below_minimum(tmp_path, n):
    """Session mit Legislaturachse und 0 bis 29 Abstimmungen: Anzahlen ja, Anteile nie."""
    snap = load_snapshot(write_snapshot(tmp_path, n_votes=40), "NR", 200, Findings())
    basis, votes = build_basis("nr-leg52", "NR", snap.votes, RULES, snap.votes)
    assert basis.groups
    rep = expected_report(votes[:n], basis, RULES)
    assert rep["totals"]["votes"] == n
    assert rep["belowMinimum"] is (rep["totals"]["counted"] < RULES.min_counted_votes)
    assert rep["belowMinimum"]
    assert all(v is None for _, v in _shares(rep)), [p for p, v in _shares(rep) if v is not None]
    assert sum(c["count"] for c in rep["coalitionTypes"]) == rep["totals"]["counted"]
    assert all(u["of"] == rep["totals"]["counted"] for u in rep["unity"])


# Abgeleitete echte Berichte (nur mit lokalen Exporten) -------------------------------------


def _latest(council: str) -> dict:
    files = sorted(
        (f for f in EXPORTS.glob(f"{council}-[0-9]*.json") if not f.name.endswith(".head.json")),
        key=lambda f: int(f.stem.split("-")[1]),
    )
    if not files:
        pytest.skip("keine lokalen Exporte (cd web && npm run fetch-data)")
    rep = json.loads(files[-1].read_text(encoding="utf-8"))
    if rep.get("axisBasis") == rep["id"]:
        pytest.skip("neuster Bericht ohne Legislaturachse")
    return rep


def _write(folder: Path, doc: dict) -> Path:
    path = folder / f"{doc['id']}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def _derived(council: str, n: int) -> dict:
    """Mit den Regeln des Exports (lokale Exporte können einen älteren Regelstand haben)."""
    rep = _latest(council)
    return derive_session(rep, [v["id"] for v in rep["votes"]][:n], rules_from_export(rep))


def _run(files: list[Path], raw: Path | None = None) -> Findings:
    return run(files, raw, None, rules_from_exports=True)[0]


def _problems(findings: Findings, where: str | None = None) -> list:
    return [
        (x.severity, x.code, x.where, x.expected, x.actual)
        for x in findings.items
        if x.code not in NOISE
        and x.severity != "info"
        and (where is None or x.where.split(":")[0] == where)
    ]


@pytest.mark.parametrize("council", ["nr", "sr"])
@pytest.mark.parametrize("n", [1, 12])
def test_derived_report_passes(tmp_path, council, n):
    """Ohne Rohdaten (P4 mit Schema, Muster, Seite der Mehrheit): kein Abbruch, kein Fehler."""
    doc = _derived(council, n)
    assert doc["belowMinimum"] and doc["totals"]["votes"] == n
    findings = _run([_write(tmp_path, doc)])
    assert _problems(findings) == []


def test_report_without_votes_must_not_exist(tmp_path):
    """Ohne Abstimmungen gibt es keinen Bericht (methode.md «Leere Ausschnitte»)."""
    findings = _run([_write(tmp_path, _derived("sr", 0))])
    assert "empty_scope" in findings.codes("error")


def _set(doc: dict, path: str, value: object) -> None:
    *head, last = path.split(".")
    for key in head:
        doc = doc[int(key)] if isinstance(doc, list) else doc[key]
    doc[int(last) if isinstance(doc, list) else last] = value


MUTATIONS = [
    ("totals.counted", 1, "totals_counted"),
    ("totals.votes", 3, "totals_votes"),
    ("coalitionTypes.0.share", 0.5, "share_below_minimum"),
    ("majoritySide.even.count", 1, "majority_side_sum"),
    ("belowMinimum", False, "below_minimum"),
    ("patterns.coverage.share", 0.5, "share_below_minimum"),
]


@pytest.mark.parametrize("n", [0, 12])
@pytest.mark.parametrize(("path", "value", "code"), MUTATIONS)
def test_derived_report_mutation_is_red(tmp_path, n, path, value, code):
    doc = _derived("sr", n)
    if path.startswith("totals.") and n:
        value = doc["totals"][path.split(".")[1]] + value
    _set(doc, path, value)
    findings = _run([_write(tmp_path, doc)])
    assert code in findings.codes("error"), _problems(findings)
    assert not findings.codes("error") & {"check_aborted", "checks_skipped"}


def test_derived_headline_of_few_votes_is_checked(tmp_path):
    """Wenige Abstimmungen: Schlagzeile ohne Anteil, Anzahl gleich Summe der zwei Muster."""
    doc = _derived("sr", 12)
    if not (doc["headline"] or {}).get("coverage"):
        pytest.skip("Schlagzeile ohne zweites Muster")
    doc["headline"]["coverage"]["count"] += 1
    findings = _run([_write(tmp_path, doc)])
    assert "headline_coverage_sum" in findings.codes("error")


def _gap_session(council: str) -> tuple[int, dict, Path, Path] | None:
    """Session-ID zwischen zwei Sessionen mit Rohdaten, für die der Rat keine hat (wie eine
    Sondersession ohne Abstimmungen des Ständerats), mit Daten zwischen den beiden."""
    folders = sorted(
        (p for p in (RAW / council).glob("session_*") if p.name[8:].isdigit()),
        key=lambda p: int(p.name[8:]),
    )
    for a, b in zip(folders, folders[1:], strict=False):
        ia, ib = int(a.name[8:]), int(b.name[8:])
        if ib - ia < 2:
            continue
        sa = json.loads(next(iter(sorted(a.iterdir()))).joinpath("session.json").read_text())
        sb = json.loads(next(iter(sorted(b.iterdir()))).joinpath("session.json").read_text())
        start = date.fromisoformat(sa["payload"]["end"][:10]) + timedelta(days=1)
        end = start + timedelta(days=2)
        if end < date.fromisoformat(sb["payload"]["start"][:10]):
            return ia + 1, {"start": start, "end": end}, a, b
    return None


def test_raw_session_without_votes(tmp_path):
    """Mit Rohdaten (P2): Session der Legislatur ohne Abstimmung dieses Rats (nicht die
    letzte), Achse der Legislatur. Seit 22.12.2026 gibt es dafür keinen Bericht: genau dieser
    Befund, die Zahlen (alles 0) lösen keinen weiteren aus. Ständerat (rund 5 s); Mutationsprobe
    mit einer gezählten Abstimmung zu viel."""
    rep = _latest("sr")
    leg_file = EXPORTS / f"{rep['axisBasis']}.json"
    gap = _gap_session("sr") if RAW.is_dir() else None
    if gap is None or not leg_file.exists():
        pytest.skip("keine lokalen Rohdaten mit einer Lücke zwischen zwei Sessionen")
    sid, dates, before, _ = gap
    raw = tmp_path / "raw" / "sr"
    raw.mkdir(parents=True)
    for s in (RAW / "sr").iterdir():
        (raw / s.name).symlink_to(s.resolve())
    snap = "20990101T000000Z"
    fake = raw / f"session_{sid}" / snap
    fake.mkdir(parents=True)
    env = json.loads(next(iter(sorted(before.iterdir()))).joinpath("session.json").read_text())
    session = {
        **env["payload"],
        "id": sid,
        "start": dates["start"].isoformat(),
        "end": dates["end"].isoformat(),
        "name": "Testsession ohne Abstimmungen",
    }
    for name in ("session", "session_fr", "session_it"):
        (fake / f"{name}.json").write_text(json.dumps({**env, "payload": session}))
    page = {"content": [], "page": {"hasNext": False, "number": 0, "size": 1000}}
    (fake / "votes_de_p000.json").write_text(json.dumps({**env, "payload": page}))

    doc = derive_session(rep, [], rules_from_export(rep))
    rid = f"sr-{sid}"
    doc.update(
        id=rid,
        start=session["start"],
        end=session["end"],
        status="final",  # Abruf der Sessionsdaten nach dem letzten Tag (Datum aus der Hülle)
        axisSessions=sorted([*rep["axisSessions"], rid]),
    )
    doc["source"]["snapshot"] = snap
    exports = tmp_path / "export"
    exports.mkdir()
    shutil.copy(leg_file, exports / leg_file.name)
    findings = _run([_write(exports, doc), exports / leg_file.name], tmp_path / "raw")
    assert {(p[1], p[2]) for p in _problems(findings, rid)} == {("empty_scope", f"{rid}: votes")}
    assert "empty_session" in findings.codes("error")
    assert "basis_snapshot_unknown" not in findings.codes("error")

    doc["totals"]["counted"] = 1
    doc["totals"]["filtered"] = -1
    findings = _run([_write(exports, doc), exports / leg_file.name], tmp_path / "raw")
    red = {(x.code, x.where) for x in findings.errors()}
    assert ("mismatch", f"{rid}: totals.counted") in red or any(
        w.startswith(f"{rid}: totals.counted") for _, w in red
    ), red
