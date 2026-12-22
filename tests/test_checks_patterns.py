"""checks/patterns.py: Muster und Massstab unabhängig nachrechnen (Vision PR 1).

Drei Ebenen: Regeln einzeln (Rundung, Rang, Band, Schlagzeile), Vergleich mit der Pipeline
auf zufälligen Sessionen (auch Band der Vorlegislatur), echte Pipeline-Ausgabe einer
Legislatur mit vier Sessionen und Negativtests (jede Abweichung muss auffallen).
"""

import copy
import json
import random
from datetime import date
from fractions import Fraction

import pytest
from checks_fixtures import SESSION, write_snapshot

from checks.config import load_rules as checks_rules
from checks.findings import Findings
from checks.patterns import (
    PatternBasis,
    PatternChecker,
    ScopeFacts,
    check_headline_coverage,
    eligible,
    expected_headline,
    expected_headline_coverage,
    expected_top_business,
    in_display_order,
    pattern_rules,
    rank_patterns,
    round_half_up,
    session_status,
)
from checks.verify import run
from pipeline.config import load_rules
from pipeline.export.patterns import add_patterns, values

ORDER = ("G", "S", "GL", "M-E", "RL", "V")
SIDE = {"G": "left", "S": "left", "GL": "center", "M-E": "center", "RL": "right", "V": "right"}
PR = pattern_rules(checks_rules())


def _facts(sid, counted, *, status="final", start="2024-03-01", end="2024-03-20", leg=52):
    """counted: Liste (Mehrheit, Geschäft) pro gezählter Abstimmung."""
    rows = [(f"{sid}-{i}", frozenset(m), b) for i, (m, b) in enumerate(counted)]
    cross = sum(_cross(m) for _, m, _ in rows)
    return ScopeFacts(
        id=sid,
        status=status,
        session_type="1861001",
        start=start,
        end=end,
        below=len(rows) < 30,
        counted=rows,
        cross=cross,
        vote_ids={r[0] for r in rows},
        legislature=leg,
    )


def _cross(m) -> bool:
    sides = {SIDE[g] for g in m}
    return "left" in sides and "right" in sides


# --- Regeln einzeln -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("x", "digits", "expected"),
    [
        (Fraction(675, 1000), 2, Fraction(68, 100)),  # float(0.675) läge darunter
        (Fraction(1, 8), 2, Fraction(13, 100)),
        (Fraction(124999, 1000000), 2, Fraction(12, 100)),
        (Fraction(2, 3), 4, Fraction(6667, 10000)),
        (Fraction(0), 2, Fraction(0)),
        (Fraction(1), 2, Fraction(1)),
    ],
)
def test_round_half_up(x, digits, expected):
    assert round_half_up(x, digits) == expected


def test_rank_ties_by_display_order():
    counts = {
        frozenset({"RL", "V"}): 5,
        frozenset({"G", "S"}): 5,
        frozenset({"G", "S", "X"}): 5,  # Fraktion ausserhalb der Folge kommt hinten
        frozenset({"G", "V"}): 5,
        frozenset({"M-E"}): 9,
    }
    ranked = rank_patterns(counts, ORDER, 4)
    assert ranked == [
        frozenset({"M-E"}),
        frozenset({"G", "S"}),
        frozenset({"G", "S", "X"}),
        frozenset({"G", "V"}),
    ]
    assert in_display_order({"V", "X", "G", "M-E"}, ORDER) == ["G", "M-E", "V", "X"]


def test_eligible_sessions():
    cur = _facts("nr-5", [({"G"}, 1)] * 40, status="provisional", start="2024-09-01")
    pool = [
        _facts("nr-1", [({"G"}, 1)] * 40, start="2024-03-01", end="2024-03-20"),
        _facts("nr-2", [({"G"}, 1)] * 20, start="2024-05-01", end="2024-05-03"),  # unter 30
        _facts("nr-3", [({"G"}, 1)] * 40, status="provisional", end="2024-06-20"),
        _facts("nr-4", [({"G"}, 1)] * 40, start="2024-08-20", end="2024-09-01"),  # endet am Start
        cur,
    ]
    assert [s.id for s in eligible(pool, cur, PR, span=False)] == ["nr-1"]
    # Spannweite der Legislatur: auch spätere, nie die laufende
    leg = _facts("nr-leg", [], start="2024-01-01")
    assert [s.id for s in eligible(pool, leg, PR, span=True)] == ["nr-1", "nr-4"]


def test_session_status_by_zurich_date():
    # 23:30 UTC am 20.3. ist in Zürich schon der 21.3.: abgeschlossen
    assert session_status("2024-03-20T23:30:00+00:00", "2024-03-20") == "final"
    assert session_status("2024-03-20T22:30:00+00:00", "2024-03-20") == "provisional"
    assert session_status(None, "2024-03-20") == "provisional"


def test_headline_close_tie():
    # 3 von 100 = genau close_within: knapp dahinter (Grenze eingeschlossen)
    assert expected_headline([40, 37, 1, 0], 100, False, PR) == {
        "first": 0, "second": 1, "close": True, "tie": False, "tiedWith": [],
    }  # fmt: skip
    assert expected_headline([40, 36, 1, 0], 100, False, PR)["close"] is False
    # Gleichstand: kleinerer Index zuerst, tie auch unter der Mindestzahl, close dort null
    assert expected_headline([9, 2, 9, 3], 23, True, PR) == {
        "first": 0, "second": 2, "close": None, "tie": True, "tiedWith": [2],
    }  # fmt: skip
    assert expected_headline([0, 5, 0, 0], 5, True, PR) == {
        "first": 1, "second": None, "close": None, "tie": False, "tiedWith": [],
    }  # fmt: skip
    # Drei gleichauf (Supervision, Prüfung 95): alle nach Rang
    assert expected_headline([9, 9, 4, 9], 31, False, PR)["tiedWith"] == [1, 3]
    assert expected_headline([0, 0, 0, 0], 3, True, PR) is None


def test_headline_coverage():
    """headline.coverage (Regeln 0.12.0): first + second, nie tiedWith, Anteil kaufmännisch."""
    head = expected_headline([40, 37, 1, 0], 100, False, PR)
    assert expected_headline_coverage(head, [40, 37, 1, 0], 100, False) == {
        "count": 77, "share": Fraction(77, 100),
    }  # fmt: skip
    # Drei gleichauf: nur die zwei genannten zählen (9 + 9, nicht 27)
    counts = [9, 9, 4, 9]
    head = expected_headline(counts, 31, False, PR)
    assert head["tiedWith"] == [1, 3]
    assert expected_headline_coverage(head, counts, 31, False) == {
        "count": 18, "share": Fraction(5806, 10000),
    }  # fmt: skip
    # 5 von 160 = 0,03125: kaufmännisch 0,0313 (nicht 0,0312 wie bei gerader Rundung)
    head = expected_headline([3, 2, 0, 0], 160, False, PR)
    assert expected_headline_coverage(head, [3, 2, 0, 0], 160, False)["share"] == Fraction(
        313, 10000
    )
    # Unter der Mindestzahl nur die Anzahl, ohne zweites Muster oder Schlagzeile null
    head = expected_headline([9, 2, 9, 3], 23, True, PR)
    assert expected_headline_coverage(head, [9, 2, 9, 3], 23, True) == {"count": 18, "share": None}
    head = expected_headline([0, 5, 0, 0], 5, True, PR)
    assert expected_headline_coverage(head, [0, 5, 0, 0], 5, True) is None
    assert expected_headline_coverage(None, [0, 0, 0, 0], 3, True) is None


@pytest.mark.parametrize(("strict", "severity", "code"), [
    (True, "error", "missing_field"),
    (False, "info", "not_in_export"),
])  # fmt: skip
def test_headline_coverage_missing(strict, severity, code):
    """Fehlt headline.coverage: beim aktuellen Regelstand Fehler, bei älterem nur Hinweis."""
    f = Findings()
    check_headline_coverage(_coverage_report(), strict, f, 0.0001)
    assert f.ok
    rep = _coverage_report()
    rep["headline"].pop("coverage")
    check_headline_coverage(rep, strict, f, 0.0001)
    assert [(x.check, x.severity, x.code, x.where) for x in f.items] == [
        ("P4", severity, code, "nr-1: headline.coverage")
    ]
    if strict:
        assert f.items[0].expected == {"count": 77, "share": 0.77}


def _coverage_report(below: bool = False) -> dict:
    items = [{"index": i, "count": n} for i, n in enumerate([40, 37, 1, 0])]
    head = expected_headline([40, 37, 1, 0], 100, below, PR)
    head["coverage"] = {"count": 77, "share": None if below else 0.77}
    return {
        "id": "nr-1",
        "belowMinimum": below,
        "totals": {"counted": 100},
        "patterns": {"items": items},
        "headline": head,
    }


@pytest.mark.parametrize(("change", "path"), [
    (lambda r: r["headline"]["coverage"].update(count=78), "headline.coverage.count"),
    (lambda r: r["headline"]["coverage"].update(count=78.0 + 0.5), "headline.coverage.count"),
    (lambda r: r["headline"]["coverage"].update(count=True), "headline.coverage.count"),
    (lambda r: r["headline"]["coverage"].update(share=0.7702), "headline.coverage.share"),
    (lambda r: r["headline"]["coverage"].update(share=None), "headline.coverage.share"),
    (lambda r: r["headline"]["coverage"].update(share="0.77"), "headline.coverage.share"),
    (lambda r: r["headline"].update(coverage=None), "headline.coverage"),
    (lambda r: r["headline"].update(coverage=77), "headline.coverage"),
    # Unter der Mindestzahl kein Anteil
    (lambda r: r.update(belowMinimum=True), "headline.coverage.share"),
    # Ohne zweites Muster kein Anteil der zwei
    (lambda r: r["headline"].update(second=None), "headline.coverage"),
    # Anderes zweites Muster: andere Summe
    (lambda r: r["headline"].update(second=2), "headline.coverage.count"),
])  # fmt: skip
def test_headline_coverage_without_raw_data(change, path):
    """P4: coverage gleich Summe der Anzahlen von first und second (methode.md)."""
    rep = _coverage_report()
    change(rep)
    f = Findings()
    check_headline_coverage(rep, True, f, 0.0001)
    hits = [x for x in f.errors() if x.code == "headline_coverage_sum"]
    assert f"nr-1: {path}" in [x.where for x in hits], [(x.code, x.where) for x in f.items]
    assert hits[0].expected is not None or hits[0].actual is not None
    below = _coverage_report(below=True)
    f = Findings()
    check_headline_coverage(below, True, f, 0.0001)
    assert f.ok


def test_top_business_ties():
    facts = _facts("nr-1", [({"G"}, 7), ({"G"}, 3), ({"G"}, 7), ({"G"}, 3), ({"G"}, None)])
    assert expected_top_business(facts) == {"businessId": 3, "counted": 2, "tiedWith": [7]}


# --- Vergleich mit der Pipeline auf zufälligen Sessionen -------------------------------------

SETS = [
    ("G", "S", "GL", "M-E", "RL"),
    ("GL", "M-E", "RL", "V"),
    ("M-E", "RL", "V"),
    ("G", "S", "GL", "M-E"),
    ("S", "G", "V"),
    ("G", "S", "GL", "M-E", "RL", "V"),
    ("RL", "V"),
]


def _synthetic(sid: str, leg: int, start: str, end: str, status: str, rng: random.Random):
    """Session als Export-Ausschnitt (für die Pipeline) und als Fakten (für checks)."""
    n = rng.choice([12, 31, 45, 60, 77])
    weights = [rng.randint(1, 9) for _ in SETS]
    counted = [(rng.choices(SETS, weights)[0], rng.choice([None, 1, 2, 3, 4])) for _ in range(n)]
    facts = _facts(sid, counted, status=status, start=start, end=end, leg=leg)
    coalitions: dict[frozenset, dict] = {}
    for vid, m, _ in facts.counted:
        c = coalitions.setdefault(
            m,
            {
                "majority": in_display_order(m, ORDER),
                "count": 0,
                "voteIds": [],
                "type": "cross_camp" if _cross(m) else "one_camp",
            },
        )
        c["count"] += 1
        c["voteIds"].append(vid)
    report = {
        "id": sid,
        "kind": "session",
        "council": "NR",
        "legislature": leg,
        "status": status,
        "sessionType": "1861001",
        "start": start,
        "end": end,
        "totals": {"counted": facts.n},
        "belowMinimum": facts.below,
        "coalitions": sorted(coalitions.values(), key=lambda c: -c["count"]),
        "coalitionTypes": [
            {"type": "cross_camp", "count": facts.cross},
            {"type": "one_camp", "count": facts.n - facts.cross},
        ],
        "votes": [{"id": vid, "filtered": False, "businessId": b} for vid, _, b in facts.counted],
        "groups": [{"code": g} for g in ORDER],
        "displayOrder": list(ORDER),
        "legislatureStart": None,
    }
    return report, facts


def _legislature(leg: int, n: int, year: int, rng: random.Random, last_provisional: bool):
    out = []
    for i in range(n):
        month = 1 + i * 11 // max(n, 1)
        start, end = f"{year}-{month:02d}-02", f"{year}-{month:02d}-20"
        status = "provisional" if last_provisional and i == n - 1 else "final"
        out.append(_synthetic(f"nr-{leg}{i + 1:02d}", leg, start, end, status, rng))
    return out


@pytest.mark.parametrize("seed", range(40))
def test_agrees_with_pipeline(seed):
    """Zwei unabhängige Rechnungen, dieselben Felder: Band, Einordnung, Vorlegislatur."""
    rng = random.Random(seed)
    rules = load_rules()
    # Ohne Berichte davor nur die erste aufgenommene Legislatur (52), sonst wäre es ein Fehler
    before = rng.choice([0, 2, 4])
    leg = 53 if before else 52
    previous = _legislature(leg - 1, before, 2023, rng, False)
    current = _legislature(leg, rng.choice([2, 3, 5, 7]), 2024, rng, rng.random() < 0.5)
    counts: dict[frozenset, int] = {}
    for _, f in current:
        for m, c in f.counts().items():
            counts[m] = counts.get(m, 0) + c
    patterns = rank_patterns(counts, ORDER, PR.count)
    types = {p: "cross_camp" if _cross(p) else "one_camp" for p in patterns}
    pool = [values(r, patterns) for r, _ in current]
    prev_pool = [values(r, patterns) for r, _ in previous]
    checker = PatternChecker(Findings(), 0.0001)
    for _, f in previous:
        checker.remember(f)
    basis = PatternBasis("nr-leg52", patterns, types, list(ORDER), [f for _, f in current])
    for report, facts in current:
        exported = add_patterns(
            copy.deepcopy(report), patterns, "nr-leg52", rules, pool, prev_pool, types
        )
        exported = json.loads(json.dumps(exported))  # wie aus der Datei
        checker.check(exported, facts, basis, PR, with_scale=True)
    assert checker.f.ok, [x for x in checker.f.errors()][:3]


def _needs_previous(leg: int = 53):
    """Zweite Session einer Legislatur: zu wenige eigene Sessionen, Band aus der Vorlegislatur.
    Gibt (Export mit Band, Export ohne Band, Aufruf der Prüfung, Vorlegislatur) zurück."""
    rng = random.Random(2)
    rules = load_rules()
    previous = _legislature(leg - 1, 6, 2023, rng, False)
    current = _legislature(leg, 2, 2024, rng, False)
    patterns = [frozenset(SETS[0]), frozenset(SETS[1])]
    types = {p: "cross_camp" if _cross(p) else "one_camp" for p in patterns}
    pool = [values(r, patterns) for r, _ in current]
    report, facts = current[1]
    assert not facts.below and sum(not f.below for _, f in previous) >= PR.min_sessions
    basis = PatternBasis(f"nr-leg{leg}", patterns, types, list(ORDER), [f for _, f in current])

    def export(before: list) -> dict:
        prev_pool = [values(r, patterns) for r, _ in before]
        args = (copy.deepcopy(report), patterns, basis.id, rules, pool, prev_pool, types)
        return json.loads(json.dumps(add_patterns(*args)))

    def check(exported: dict, known: list, reports: dict | None = None) -> Findings:
        checker = PatternChecker(Findings(), 0.0001)
        for _, f in known:
            checker.remember(f)
        checker.reports = reports or {}
        checker.check(exported, facts, basis, PR, with_scale=True)
        return checker.f

    return export(previous), export([]), check, previous


def test_previous_legislature_band_passes():
    exported, _, check, previous = _needs_previous()
    assert exported["crossCampScale"]["basis"] == "previous_legislature"
    assert check(exported, previous).items == []


@pytest.mark.parametrize("with_band", [True, False])
def test_previous_legislature_reports_missing_is_error(with_band):
    """Berichte der Vorlegislatur fehlen: Fehler, ob der Export ein Band zeigt oder keines."""
    exported, without, check, _ = _needs_previous()
    f = check(exported if with_band else without, [])
    assert f.codes("error") == {"pattern_scale_unverified"} and not f.codes("warning")


def test_previous_legislature_band_missing_is_error():
    _, without, check, previous = _needs_previous()
    f = check(without, previous)
    assert {"pattern_scale_previous_missing", "pattern_scale"} == f.codes("error")


def test_previous_legislature_wrong_band_is_error():
    exported, _, check, previous = _needs_previous()
    exported["crossCampScale"]["min"] = round(exported["crossCampScale"]["min"] - 0.01, 2)
    assert check(exported, previous).codes("error") == {"pattern_scale"}


def test_first_legislature_needs_no_previous():
    """Vor first_legislature gibt es keine Vorlegislatur: kein Band ist richtig, eines falsch."""
    exported, without, check, previous = _needs_previous(leg=52)
    assert check(without, []).items == []
    assert check(without, previous).items == []
    assert check(exported, previous).codes("error") == {"pattern_scale"}


def test_previous_legislature_too_few_usable_is_no_error():
    """Berichte da, aber zu wenige taugen fürs Band: kein Band, kein Fehler."""
    _, without, check, previous = _needs_previous()
    few = [(r, f) for r, f in previous if not f.below][: PR.min_sessions - 1]
    assert few and check(without, few).items == []


def _as_report(report: dict, facts) -> dict:
    """Sessionsbericht der Vorlegislatur mit Mehrheiten pro Abstimmung, wie im Ordner."""
    votes = [
        {
            "id": vid,
            "filtered": False,
            "businessId": b,
            "coalitionType": "cross_camp" if _cross(m) else "one_camp",
            "groups": [{"group": g, "inMajority": g in m} for g in ORDER],
        }
        for vid, m, b in facts.counted
    ]
    return {**report, "votes": votes, "minVotes": 30}


def test_previous_legislature_from_reports_only():
    """Lauf eines Rats: Die Sessionsberichte genügen, ohne Rohdaten und Legislaturbericht. Der
    andere Rat zählt nicht, und fehlt einer, den der Legislaturbericht nennt, ist es ein Fehler."""
    exported, without, check, previous = _needs_previous()
    reports = {f.id: _as_report(r, f) for r, f in previous}
    assert check(exported, [], reports).items == []
    other = {f"sr-{k[3:]}": {**r, "id": f"sr-{k[3:]}", "council": "SR"} for k, r in reports.items()}
    assert check(exported, [], reports | other).items == []
    assert check(without, [], other).codes("error") == {"pattern_scale_unverified"}
    leg = {"id": "nr-leg52", "kind": "legislature", "legislature": 52, "sessions": list(reports)}
    assert check(exported, [], reports | {"nr-leg52": leg}).items == []
    gone = next(iter(reports))
    fewer = {k: r for k, r in reports.items() if k != gone}
    f = check(without, [], fewer | {"nr-leg52": leg})
    hit = next(x for x in f.items if x.code == "pattern_scale_unverified")
    assert hit.severity == "error" and hit.expected == [gone]
    # Auch mit Rohdaten zählt nur, was als Bericht im Ordner liegt
    assert "pattern_scale_unverified" in check(without, previous, fewer | {"nr-leg52": leg}).codes(
        "error"
    )


# --- Echte Pipeline-Ausgabe: Legislatur mit vier Sessionen -----------------------------------

SESSIONS = [
    # (Session, Anzahl Abstimmungen, ID-Versatz, Geschäfte)
    ({**SESSION, "id": 9995, "name": "Frühjahr", "start": "2026-03-02", "end": "2026-03-20"},
     36, 3000, 2),
    ({**SESSION, "id": 9996, "name": "Sommer", "start": "2026-06-01", "end": "2026-06-19"},
     47, 2000, 2),
    ({**SESSION, "id": 9998, "name": "Herbst", "start": "2026-09-07", "end": "2026-09-25"},
     52, 1000, 2),
    (SESSION, 70, 0, 31),  # laufend (Abruf 6.12., Ende 18.12.), 31 Geschäfte
]  # fmt: skip


@pytest.fixture(scope="module")
def legislature(tmp_path_factory):
    from pipeline import build
    from pipeline.councils import council

    root = tmp_path_factory.mktemp("muster")
    raw = root / "raw" / "parl_ws"
    folders = {
        s["id"]: write_snapshot(raw, n, "20261206T160000Z", s, vid_offset=off, n_businesses=nb)
        for s, n, off, nb in SESSIONS
    }
    mp = pytest.MonkeyPatch()
    mp.setattr(build, "RAW", raw.parent)
    mp.setattr(build, "today", lambda: date(2026, 12, 6))
    mp.setattr(build.parl_ws, "list_sessions", lambda leg: [s for s, *_ in SESSIONS])
    mp.setattr(build, "snapshot_for", lambda c, s, **_: folders[s["id"]])
    mp.setattr(build.transform, "write_clean", lambda *a: None)
    out = root / "web"
    try:
        build.build_legislature(council("NR"), 52, load_rules(), out)
    finally:
        mp.undo()
    # Kopfdateien (<id>.head.json) sind keine Berichte: sonst wären sie hier als eigene Berichte
    # dabei und widersprächen jedem absichtlich veränderten Bericht.
    reports = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in out.glob("nr-*.json")
        if not p.name.endswith(".head.json")
    }
    index = json.loads((out / "index-nr.json").read_text(encoding="utf-8"))
    return raw, reports, index


def _verify(tmp_path, raw, reports, index=None):
    export = tmp_path / "export"
    export.mkdir(exist_ok=True)
    for rid, rep in reports.items():
        (export / f"{rid}.json").write_text(json.dumps(rep), encoding="utf-8")
    if index is not None:
        (export / "index-nr.json").write_text(json.dumps(index), encoding="utf-8")
    findings, _ = run([export], raw, None)
    return findings


def test_legislature_patterns_pass(legislature, tmp_path):
    raw, reports, _ = legislature
    winter, autumn, leg = reports["nr-9999"], reports["nr-9998"], reports["nr-leg52"]
    # Grenzfälle sind wirklich in den Daten
    assert winter["status"] == "provisional" and autumn["status"] == "final"
    assert winter["crossCampScale"]["sessions"] == ["nr-9995", "nr-9996", "nr-9998"]
    assert winter["crossCampScale"]["basis"] == "legislature"
    assert autumn["crossCampScale"] is None  # nur zwei frühere Sessionen
    assert leg["crossCampScale"]["position"] is None and len(leg["perSession"]) == 4
    assert winter["patterns"]["perBusinessEqual"]["coverage"] is not None
    assert winter["patterns"]["other"]["count"] > 0
    findings = _verify(tmp_path, raw, reports)
    assert findings.ok, [f for f in findings.errors()][:5]
    assert not {"pattern_scale_unverified", "pattern_field_unchecked"} & findings.codes()
    fields = ("patterns", "crossCampScale", "headline", "topBusiness", "perSession")
    unknown = [f.where for f in findings.items if f.code == "not_recomputed"]
    assert not [w for w in unknown if w.endswith(fields)], unknown


def _item(r, i=0):
    return r["patterns"]["items"][i]


def _pattern_vote(r):
    return next(v for v in r["votes"] if v.get("pattern") is not None)


MANIPULATIONS = {
    "count": ("nr-9999", lambda r: _item(r).update(count=_item(r)["count"] + 1), "patterns"),
    "rank": ("nr-leg52", lambda r: r["patterns"]["items"].reverse(), "patterns"),
    "type": (
        "nr-9998",
        lambda r: _item(r).update(
            type="one_camp" if _item(r)["type"] == "cross_camp" else "cross_camp"
        ),
        "patterns",
    ),
    "others": ("nr-9999", lambda r: _item(r)["others"].reverse(), "patterns"),
    "share": ("nr-9999", lambda r: _item(r, 1).update(share=_item(r, 1)["share"] + 0.01),
              "patterns"),
    "max_count": ("nr-9999", lambda r: r["patterns"]["other"].update(maxCount=0), "patterns"),
    "coverage": ("nr-9998", lambda r: r["patterns"]["coverage"].update(count=0), "patterns"),
    "position": ("nr-9999", lambda r: r["crossCampScale"].update(
        position="above" if r["crossCampScale"]["position"] != "above" else "within"),
        "pattern_scale"),
    "band_min": ("nr-9999", lambda r: r["patterns"]["coverage"]["scale"].update(
        min=r["patterns"]["coverage"]["scale"]["min"] - 0.01), "pattern_scale"),
    "band_sessions": ("nr-9999", lambda r: _item(r, 2)["scale"]["sessions"].pop(),
                      "pattern_scale"),
    "band_missing": ("nr-9999", lambda r: r.update(crossCampScale=None), "pattern_scale"),
    "band_too_early": ("nr-9998", lambda r: r.update(crossCampScale={
        "value": 0.5, "min": 0.4, "max": 0.6, "median": 0.5, "sessions": ["nr-9995"],
        "basis": "legislature", "position": "within"}), "pattern_scale"),
    "headline": ("nr-9999", lambda r: r["headline"].update(first=r["headline"]["second"]),
                 "headline"),
    "tie": ("nr-9999", lambda r: r["headline"].update(tie=not r["headline"]["tie"]),
            "headline"),
    "tied_with": ("nr-9999", lambda r: r["headline"].update(tiedWith=[3]), "headline"),
    "close": ("nr-leg52", lambda r: r["headline"].update(close=not r["headline"]["close"]),
              "headline"),
    "headline_coverage_count": ("nr-9999", lambda r: r["headline"]["coverage"].update(
        count=r["headline"]["coverage"]["count"] + 1), "headline_coverage"),
    "headline_coverage_share": ("nr-leg52", lambda r: r["headline"]["coverage"].update(
        share=r["headline"]["coverage"]["share"] + 0.01), "headline_coverage"),
    "headline_coverage_share_null": ("nr-9996", lambda r: r["headline"]["coverage"].update(
        share=None), "headline_coverage"),
    "headline_coverage_null": ("nr-leg52-t2", lambda r: r["headline"].update(coverage=None),
                               "headline_coverage"),
    "headline_coverage_tied": ("nr-9998", lambda r: r["headline"]["coverage"].update(
        count=sum(i["count"] for i in r["patterns"]["items"][:3])), "headline_coverage"),
    "headline_coverage_missing": ("nr-leg52-t1", lambda r: r["headline"].pop("coverage"),
                                  "missing_field"),
    "top_business": ("nr-9996", lambda r: r["topBusiness"].update(businessId=99),
                     "top_business"),
    "vote_pattern": ("nr-9999", lambda r: _pattern_vote(r).update(
        pattern=(_pattern_vote(r)["pattern"] + 1) % 4), "vote_pattern"),
    "per_business": ("nr-9999", lambda r: r["patterns"]["perBusinessEqual"].update(
        coverage=r["patterns"]["perBusinessEqual"]["coverage"] - 0.02),
        "pattern_per_business"),
    "per_business_below": ("nr-9998", lambda r: r["patterns"]["perBusinessEqual"].update(
        coverage=0.9), "pattern_per_business"),
    "per_session": ("nr-leg52", lambda r: r["perSession"][0].update(
        counted=r["perSession"][0]["counted"] - 1), "per_session"),
    "per_session_share": ("nr-leg52", lambda r: r["perSession"][2]["patterns"][1].update(
        share=0.0), "per_session"),
    "status": ("nr-9998", lambda r: r.update(status="provisional"), "session_status"),
    "missing": ("nr-leg52-t1", lambda r: r.pop("headline"), "missing_field"),
    "missing_vote_pattern": ("nr-9996", lambda r: r["votes"][0].pop("pattern"),
                             "missing_field"),
}  # fmt: skip


def test_headline_coverage_without_raw_run(legislature, tmp_path):
    """Ohne Rohdaten (Hook, --latest-session): headline.coverage gegen die Muster im Export."""
    _, reports, _ = legislature
    findings = _verify(tmp_path, None, reports)
    assert findings.ok, [f for f in findings.errors()][:5]
    bad = copy.deepcopy(reports)
    bad["nr-9999"]["headline"]["coverage"]["count"] += 1
    bad["nr-leg52-t2"]["headline"].pop("coverage")
    findings = _verify(tmp_path, None, bad)
    assert {(f.code, f.where) for f in findings.errors()} == {
        ("headline_coverage_sum", "nr-9999: headline.coverage.count"),
        ("missing_field", "nr-leg52-t2: headline.coverage"),
        ("schema_missing_key", "nr-leg52-t2: headline.coverage"),
    }


@pytest.mark.parametrize("name", sorted(MANIPULATIONS))
def test_manipulated_patterns_fail(legislature, tmp_path, name):
    raw, reports, _ = legislature
    rid, change, code = MANIPULATIONS[name]
    bad = copy.deepcopy(reports)
    change(bad[rid])
    findings = _verify(tmp_path, raw, bad)
    hits = [f for f in findings.errors() if f.code == code and rid in f.where]
    assert hits, [(f.code, f.where) for f in findings.errors()][:5]


def test_unknown_field_warns_and_schema_blocks(legislature, tmp_path):
    """Neues Feld ohne Nachrechnung: sichtbar als Warnung. Gesperrt wird es vom Schema des
    Exports (Allowlist der Schlüssel): Ein neues Feld muss zuerst in checks/schema/export.json."""
    raw, reports, _ = legislature
    bad = copy.deepcopy(reports)
    bad["nr-9999"]["headline"]["neu"] = 1
    bad["nr-9999"]["patterns"]["items"][0]["neu"] = 1
    findings = _verify(tmp_path, raw, bad)
    assert {(f.code, f.where) for f in findings.errors()} == {
        ("schema_unknown_key", "nr-9999: headline.neu"),
        ("schema_unknown_key", "nr-9999: patterns.items[].neu"),
    }
    hits = [f.where for f in findings.items if f.code == "pattern_field_unchecked"]
    assert sorted(hits) == ["nr-9999: headline.neu", "nr-9999: patterns.items[0].neu"]


# --- Index pro Rat gegen die Berichte (Supervision BV1) --------------------------------------


def _leg(index):
    return index["legislatures"][0]


def _ref(index, rid):
    return next(s for s in _leg(index)["sessions"] if s["id"] == rid)


def test_index_passes(legislature, tmp_path):
    raw, reports, index = legislature
    leg = _leg(index)
    # Muster, Schlagzeile und Verlauf stehen wirklich im Index
    assert leg["patterns"]["other"]["maxCount"] >= 0 and "tie" in leg["headline"]
    assert len(leg["perSession"]) == 4
    findings = _verify(tmp_path, raw, reports, index)
    assert findings.ok, [f for f in findings.errors()][:5]
    assert not {"index_not_checked", "index_patterns_missing"} & findings.codes()


INDEX_MANIPULATIONS = {
    "session_counted": lambda i: _ref(i, "nr-9998").update(
        counted=_ref(i, "nr-9998")["counted"] + 1
    ),
    "session_status": lambda i: _ref(i, "nr-9998").update(status="provisional"),
    "session_end": lambda i: _ref(i, "nr-9996").update(end="2026-06-20"),
    "leg_counted": lambda i: _leg(i).update(counted=0),
    "item_count": lambda i: _leg(i)["patterns"]["items"][0].update(count=1),
    "item_rank": lambda i: _leg(i)["patterns"]["items"].reverse(),
    "coverage": lambda i: _leg(i)["patterns"]["coverage"].update(share=0.5),
    "max_count": lambda i: _leg(i)["patterns"]["other"].update(maxCount=999),
    "max_count_missing": lambda i: _leg(i)["patterns"]["other"].pop("maxCount"),
    "tie": lambda i: _leg(i)["headline"].update(tie=not _leg(i)["headline"]["tie"]),
    "headline_missing": lambda i: _leg(i).pop("headline"),
    "per_session": lambda i: _leg(i)["perSession"][1].update(counted=1),
    "topic_count": lambda i: i["topics"][0]["counts"].update(
        {"nr-9999": i["topics"][0]["counts"]["nr-9999"] + 1}
    ),
    "min_votes": lambda i: i.update(minVotes=10),
    "council": lambda i: i.update(council="sr"),
}


@pytest.mark.parametrize("name", sorted(INDEX_MANIPULATIONS))
def test_manipulated_index_fails(legislature, tmp_path, name):
    raw, reports, index = legislature
    bad = copy.deepcopy(index)
    INDEX_MANIPULATIONS[name](bad)
    findings = _verify(tmp_path, raw, reports, bad)
    assert "index_mismatch" in findings.codes("error"), [f.code for f in findings.errors()][:5]


def test_index_without_patterns_is_warning(legislature, tmp_path):
    """Älterer Index ohne Muster: Startseite blendet aus, keine Falschangabe."""
    raw, reports, index = legislature
    old = copy.deepcopy(index)
    for key in ("patterns", "headline", "perSession"):
        _leg(old).pop(key)
    findings = _verify(tmp_path, raw, reports, old)
    assert findings.ok, [f for f in findings.errors()][:5]
    assert "index_patterns_missing" in findings.codes("warning")


def test_index_with_single_report(legislature, tmp_path):
    """Session-Release mit nur einem Bericht: übrige Einträge als Hinweis übersprungen."""
    raw, reports, index = legislature
    findings = _verify(tmp_path, raw, {"nr-9999": reports["nr-9999"]}, index)
    assert "index_mismatch" not in findings.codes()
    assert "index_not_checked" in findings.codes("info")


# --- Seite der Mehrheit (majoritySide, Regeln ab 0.13.0) auf der Ausgabe der Pipeline ---------


def _ms_findings(findings):
    return {(f.check, f.code, f.where) for f in findings.errors()}


def test_majority_side_pipeline_output_passes(legislature, tmp_path):
    """Jeder Bericht und der Index tragen majoritySide; die Nachrechnung (P2 aus den
    Rohdaten, P4 aus dem Export) stimmt überein, Legislatur gleich Summe der Sessionen."""
    raw, reports, index = legislature
    # Neuere Fassungen offener Geschäfte (Regeln 0.18.0) sind kein Bericht, bleiben aber im Export
    no_report = {rid for rid, rep in reports.items() if rep.get("kind") == "openBusinesses"}
    assert no_report == {"nr-leg52-open"}
    for rid, rep in ((r, x) for r, x in reports.items() if r not in no_report):
        ms = rep["majoritySide"]
        assert ms is not None and ms["counted"] == rep["totals"]["counted"], rid
    assert _leg(index)["majoritySide"] == reports["nr-leg52"]["majoritySide"]
    findings = _verify(tmp_path, raw, reports, index)
    assert findings.ok, [f for f in findings.errors()][:5]
    unknown = [f.where for f in findings.items if f.code == "not_recomputed"]
    assert not [w for w in unknown if w.endswith("majoritySide")], unknown


MAJORITY_SIDE_MANIPULATIONS = {
    # (Bericht, Änderung, erwartete Befunde (Prüfung, Kennung, Pfad))
    "count": ("nr-9999", lambda r: r["majoritySide"]["left"].update(
        count=r["majoritySide"]["left"]["count"] + 1), {
        ("P2", "majority_side_mismatch", "nr-9999: majoritySide.left.count"),
        ("P4", "majority_side_mismatch", "nr-9999: majoritySide.left.count"),
        ("P4", "majority_side_sum", "nr-9999: majoritySide.counted"),
        ("P4", "scope_sum", "nr-leg52: majoritySide.left.count"),
        ("P4", "head_mismatch", "nr-9999.head.json: majoritySide")}),
    "groups": ("nr-leg52", lambda r: r["majoritySide"]["right"]["groups"].reverse(), {
        ("P2", "majority_side_mismatch", "nr-leg52: majoritySide.right.groups"),
        ("P4", "majority_side_mismatch", "nr-leg52: majoritySide.right.groups"),
        ("P4", "majority_side_index",
         "index-nr.json: legislatures[52].majoritySide.right.groups"),
        ("P4", "head_mismatch", "nr-leg52.head.json: majoritySide")}),
    "share": ("nr-leg52-t1", lambda r: r["majoritySide"]["even"].update(share=0.5), {
        ("P2", "majority_side_mismatch", "nr-leg52-t1: majoritySide.even.share"),
        ("P4", "majority_side_mismatch", "nr-leg52-t1: majoritySide.even.share")}),
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(MAJORITY_SIDE_MANIPULATIONS))
def test_majority_side_manipulated_fails(legislature, tmp_path, name):
    raw, reports, index = legislature
    rid, change, expected = MAJORITY_SIDE_MANIPULATIONS[name]
    bad = copy.deepcopy(reports)
    change(bad[rid])
    export = tmp_path / "export"
    export.mkdir()
    for r, rep in bad.items():
        (export / f"{r}.json").write_text(json.dumps(rep), encoding="utf-8")
        if rep["kind"] in ("session", "legislature"):  # Kopie des echten Berichts
            head = {k: v for k, v in reports[r].items() if k not in ("votes", "businesses")}
            (export / f"{r}.head.json").write_text(json.dumps(head), encoding="utf-8")
    (export / "index-nr.json").write_text(json.dumps(index), encoding="utf-8")
    findings, _ = run([export], raw, None)
    assert _ms_findings(findings) == expected


def test_majority_side_p2_from_raw(legislature, tmp_path):
    """Export in sich stimmig, aber das Zentrum steht links: nur die Nachrechnung aus den
    Rohdaten (P2) sieht, dass auch majoritySide nicht stimmt."""
    from checks.majority_side import expected_majority_side

    raw, reports, _ = legislature
    bad = copy.deepcopy(reports)
    rep = bad["nr-9999"]
    next(g for g in rep["groups"] if g["side"] == "center")["side"] = "left"
    ms = expected_majority_side(rep["groups"], rep["votes"], rep["displayOrder"], False)
    for part in ("left", "right", "even"):
        ms[part]["share"] = float(ms[part]["share"])
    rep["majoritySide"] = ms
    findings = _verify(tmp_path, raw, bad)
    codes = {(f.check, f.code) for f in findings.errors() if "majoritySide" in f.where}
    assert ("P2", "majority_side_mismatch") in codes
    assert ("P4", "majority_side_mismatch") not in codes


def test_majority_side_without_raw_run(legislature, tmp_path):
    """Ohne Rohdaten (Hook): gegen den Export; fehlt das Feld bei Regeln 0.13.0, Fehler."""
    _, reports, _ = legislature
    findings = _verify(tmp_path, None, reports)
    assert findings.ok, [f for f in findings.errors()][:5]
    bad = copy.deepcopy(reports)
    bad["nr-9998"]["majoritySide"]["right"]["count"] -= 1
    bad["nr-leg52-t2"].pop("majoritySide")
    findings = _verify(tmp_path, None, bad)
    assert _ms_findings(findings) == {
        ("P4", "majority_side_mismatch", "nr-9998: majoritySide.right.count"),
        ("P4", "majority_side_sum", "nr-9998: majoritySide.counted"),
        ("P4", "scope_sum", "nr-leg52: majoritySide.right.count"),
        ("P4", "missing_field", "nr-leg52-t2: majoritySide"),
        ("P4", "schema_missing_key", "nr-leg52-t2: majoritySide"),
    }
