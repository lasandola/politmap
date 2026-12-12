"""checks/majority_side.py: Seite der Mehrheit (majoritySide, Regeln ab 0.13.0).

Grundlage ist allein docs/methode.md, Abschnitt «Seite der Mehrheit». Regeln einzeln (Seiten,
Sitzanteile exakt, ausgeglichen, Rundung, null), Prüfung ohne Rohdaten gegen den Export mit
Mutationsproben (jede falsche Zahl muss rot werden) und Index gegen den Legislaturbericht.
"""

import copy
from fractions import Fraction

import pytest

from checks.config import load_rules
from checks.findings import Findings
from checks.majority_side import (
    check_index_majority_side,
    check_majority_side,
    check_majority_side_scopes,
    expected_majority_side,
)

TOL = 0.0001
ORDER = ["G", "S", "GL", "M-E", "RL", "V"]
# L = 23 + 41 + 10 = 74, R = 27 + 66 = 93; Mitte im Zentrum
GROUPS = [
    {"code": "S", "seats": 41, "side": "left"},
    {"code": "G", "seats": 23, "side": "left"},
    {"code": "GL", "seats": 10, "side": "left"},
    {"code": "M-E", "seats": 32, "side": "center"},
    {"code": "RL", "seats": 27, "side": "right"},
    {"code": "V", "seats": 66, "side": "right"},
]


def _compact(i, majority, filtered=False):
    return {"id": str(i), "filtered": filtered, "majority": list(majority)}


def _full(i, majority, filtered=False):
    groups = [{"group": g["code"], "inMajority": g["code"] in majority} for g in GROUPS]
    return {"id": str(i), "filtered": filtered, "groups": groups}


def _sides(votes, groups=GROUPS, below=False):
    return expected_majority_side(groups, votes, ORDER, below)


# --- Regeln einzeln -------------------------------------------------------------------------


def test_sides_and_counts():
    votes = [
        _compact(1, ["S", "G", "GL", "M-E"]),  # links 74/74 gegen rechts 0
        _compact(2, ["M-E", "RL", "V"]),  # rechts
        _compact(3, ["GL", "M-E", "RL", "V"]),  # 10/74 gegen 93/93: rechts
        _compact(4, ["S", "G", "M-E", "RL"]),  # 64/74 = 0,865 gegen 27/93 = 0,29: links
        _compact(5, ["M-E"]),  # Zentrum allein: keine Seite, ausgeglichen
        _compact(6, ["S", "G"], filtered=True),  # fast einstimmig: zählt nicht
    ]
    exp = _sides(votes, below=True)
    assert exp == {
        "counted": 5,
        "left": {"groups": ["G", "S", "GL"], "count": 2, "share": None},
        "right": {"groups": ["RL", "V"], "count": 2, "share": None},
        "even": {"count": 1, "share": None},
    }  # unter der Mindestzahl stehen nur Anzahlen
    exp = _sides(votes, below=False)
    assert exp["left"]["share"] == Fraction(4, 10)


def test_session_votes_use_in_majority():
    """Sessionsbericht: Mehrheit aus groups[].inMajority, gleiche Menge wie majority."""
    majorities = [["S", "G", "GL"], ["RL", "V"], ["M-E"], ["S", "V"]]
    full = _sides([_full(i, m) for i, m in enumerate(majorities)])
    compact = _sides([_compact(i, m) for i, m in enumerate(majorities)])
    assert full == compact
    assert (full["left"]["count"], full["right"]["count"], full["even"]["count"]) == (1, 2, 1)


def test_exact_tie_is_even():
    """Gleiche Anteile, exakt verglichen (l × R gegen r × L): 2/6 = 3/9 ist ausgeglichen."""
    groups = [
        {"code": "A", "seats": 2, "side": "left"},
        {"code": "B", "seats": 4, "side": "left"},
        {"code": "C", "seats": 3, "side": "right"},
        {"code": "D", "seats": 6, "side": "right"},
    ]
    exp = expected_majority_side(groups, [_compact(1, ["A", "C"])], ["A", "B", "C", "D"], False)
    assert exp["even"]["count"] == 1
    # Knapp daneben: 2/6 gegen 3/9 + ein Sitz rechts mehr ergibt nicht mehr Gleichstand
    groups[3]["seats"] = 7  # R = 10: 3/10 < 2/6
    exp = expected_majority_side(groups, [_compact(1, ["A", "C"])], ["A", "B", "C", "D"], False)
    assert (exp["left"]["count"], exp["even"]["count"]) == (1, 0)


def test_excluded_groups_do_not_count():
    """Ausgeschlossene Fraktionen und Fraktionslose stehen nicht in groups: kein Gewicht."""
    exp = _sides([_compact(1, ["M-E", "GLP-SR", "FRAKTIONSLOS"])])
    assert exp["even"]["count"] == 1


def test_share_rounded_half_up():
    """1/32 = 0,03125 kaufmännisch auf 4 Stellen ist 0,0313 (nicht 0,0312)."""
    votes = [_compact(0, ["S", "G"])] + [_compact(i, ["RL", "V"]) for i in range(1, 32)]
    exp = _sides(votes)
    assert exp["left"]["share"] == Fraction(313, 10000)
    assert exp["right"]["share"] == Fraction(9688, 10000)  # 31/32 = 0,96875


@pytest.mark.parametrize(
    "change",
    [
        lambda gs: [g for g in gs if g["side"] != "right"],  # keine rechte Fraktion
        lambda gs: [{**g, "seats": 0} if g["side"] == "left" else g for g in gs],  # L = 0
    ],
)
def test_null_without_side(change):
    assert _sides([_compact(1, ["S"])], groups=change(copy.deepcopy(GROUPS))) is None


def test_groups_in_display_order():
    """groups in der festen Folge (displayOrder), nicht in Achsen- oder Dateifolge."""
    exp = _sides([], groups=list(reversed(GROUPS)))
    assert exp["left"]["groups"] == ["G", "S", "GL"] and exp["right"]["groups"] == ["RL", "V"]
    assert exp["counted"] == 0 and exp["left"]["share"] is None


# --- Prüfung ohne Rohdaten (P4) ---------------------------------------------------------------

MAJORITIES = [["S", "G", "GL", "M-E"]] * 14 + [["M-E", "RL", "V"]] * 15 + [["M-E"]] * 2


def _report(version="0.13.0", below=False, kind="session"):
    votes = [(_full if kind == "session" else _compact)(i, m) for i, m in enumerate(MAJORITIES)]
    votes.append((_full if kind == "session" else _compact)(99, ["S"], filtered=True))
    rep = {
        "id": "nr-9999" if kind == "session" else "nr-leg52",
        "kind": kind,
        "source": {"rulesVersion": version},
        "groups": copy.deepcopy(GROUPS),
        "displayOrder": ORDER,
        "totals": {"votes": len(votes), "counted": len(MAJORITIES), "filtered": 1},
        "belowMinimum": below,
        "votes": votes,
    }
    rep["majoritySide"] = expected_majority_side(rep["groups"], votes, ORDER, below)
    for part in ("left", "right", "even"):
        share = rep["majoritySide"][part]["share"]
        rep["majoritySide"][part]["share"] = None if share is None else float(share)
    return rep


def _check(rep):
    f = Findings()
    check_majority_side(rep, load_rules(), f, TOL)
    return f


def test_report_passes():
    rep = _report()
    assert rep["majoritySide"]["counted"] == 31
    assert rep["majoritySide"]["left"]["share"] == 0.4516  # 14/31 = 0,451612…
    for r in (rep, _report(below=True), _report(kind="legislature")):
        f = _check(r)
        assert f.ok and not f.items, [(x.code, x.where) for x in f.items]


def _side(r, part):
    return r["majoritySide"][part]


# Mutationsproben: jede falsche Angabe muss rot werden, mit Kennung und Pfad
MUTATIONS = {
    "left_count": (
        lambda r: _side(r, "left").update(count=15),
        {("majority_side_mismatch", "majoritySide.left.count"),
         ("majority_side_sum", "majoritySide.counted")},
    ),
    "shift_count": (  # Summe bleibt, nur die Zuordnung ist falsch
        lambda r: (_side(r, "left").update(count=15), _side(r, "right").update(count=14)),
        {("majority_side_mismatch", "majoritySide.left.count"),
         ("majority_side_mismatch", "majoritySide.right.count")},
    ),
    "even_count": (
        lambda r: _side(r, "even").update(count=3),
        {("majority_side_mismatch", "majoritySide.even.count"),
         ("majority_side_sum", "majoritySide.counted")},
    ),
    "counted": (
        lambda r: r["majoritySide"].update(counted=32),
        {("majority_side_mismatch", "majoritySide.counted"),
         ("majority_side_sum", "majoritySide.counted")},
    ),
    "share": (
        lambda r: _side(r, "right").update(share=_side(r, "right")["share"] + 0.01),
        {("majority_side_mismatch", "majoritySide.right.share")},
    ),
    "share_null": (
        lambda r: _side(r, "even").update(share=None),
        {("majority_side_mismatch", "majoritySide.even.share")},
    ),
    "groups_center": (
        lambda r: _side(r, "left")["groups"].append("M-E"),
        {("majority_side_mismatch", "majoritySide.left.groups")},
    ),
    "groups_order": (
        lambda r: _side(r, "right")["groups"].reverse(),
        {("majority_side_mismatch", "majoritySide.right.groups")},
    ),
    "groups_missing": (
        lambda r: _side(r, "left")["groups"].remove("GL"),
        {("majority_side_mismatch", "majoritySide.left.groups")},
    ),
    "null": (
        lambda r: r.update(majoritySide=None),
        {("majority_side_mismatch", "majoritySide")},
    ),
    "vote_moved": (  # Mehrheit anders (GL und RL: 10/74 < 27/93), Seite nicht nachgeführt
        lambda r: [r["votes"][0]["groups"][i].update(inMajority=i in (2, 4)) for i in range(6)],
        {("majority_side_mismatch", "majoritySide.left.count"),
         ("majority_side_mismatch", "majoritySide.right.count"),
         ("majority_side_mismatch", "majoritySide.left.share"),
         ("majority_side_mismatch", "majoritySide.right.share")},
    ),
    "side": (  # Seite einer Fraktion anders, Liste nicht nachgeführt
        lambda r: r["groups"][2].update(side="center"),
        {("majority_side_mismatch", "majoritySide.left.groups")},
    ),
    "seats": (  # Sitze anders: Zentrum allein bleibt ausgeglichen, aber L = 0 ergibt null
        lambda r: [g.update(seats=0) for g in r["groups"] if g["side"] == "left"],
        {("majority_side_mismatch", "majoritySide")},
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_mutation_fails(name):
    change, expected = MUTATIONS[name]
    rep = _report()
    change(rep)
    f = _check(rep)
    got = {(x.code, x.where.split(": ", 1)[1]) for x in f.errors()}
    assert got == expected, got
    assert all(x.check == "P4" for x in f.errors())


def test_message_names_expected_and_actual():
    rep = _report()
    _side(rep, "left").update(count=15)
    hit = next(x for x in _check(rep).errors() if x.code == "majority_side_mismatch")
    assert (hit.expected, hit.actual) == (14, 15)


def test_counted_differs_from_totals():
    rep = _report()
    rep["totals"]["counted"] = 30
    got = {(x.code, x.expected, x.actual) for x in _check(rep).errors()}
    assert got == {("majority_side_sum", 30, 31)}


@pytest.mark.parametrize(
    ("version", "severity", "code"),
    [
        ("0.13.0", "error", "missing_field"),
        ("0.14.0", "error", "missing_field"),
        ("0.12.0", "info", "not_in_export"),
        ("0.11.0", "info", "not_in_export"),
    ],
)
def test_missing_field(version, severity, code):
    rep = _report(version=version)
    rep.pop("majoritySide")
    f = _check(rep)
    assert [(x.severity, x.code, x.where) for x in f.items] == [
        (severity, code, "nr-9999: majoritySide")
    ]


def test_unknown_rule_blocks():
    """Andere Regel als in methode.md (z. B. tie anders): nicht nachrechenbar, Fehler."""
    rules = load_rules()
    raw = copy.deepcopy(rules.raw)
    raw["majority_side"]["tie"] = "left"
    f = Findings()
    check_majority_side(_report(), type(rules)(raw, "test"), f, TOL)
    assert f.codes("error") == {"majority_side_rule"}


def test_missing_rule_key_blocks():
    """Abschnitt majority_side ohne tie: nicht nachrechenbar, Fehler (die Pipeline bricht ab)."""
    rules = load_rules()
    raw = copy.deepcopy(rules.raw)
    del raw["majority_side"]["tie"]
    f = Findings()
    check_majority_side(_report(), type(rules)(raw, "test"), f, TOL)
    assert f.codes("error") == {"majority_side_rule"}


# --- Legislatur gleich Summe der Sessionen ----------------------------------------------------


def _scopes():
    a, b = _report(), _report()
    a["id"], b["id"] = "nr-9998", "nr-9999"
    leg = _report(kind="legislature")
    for r in (a, b):
        r["axisBasis"] = "nr-leg52"
    leg["sessions"] = ["nr-9998", "nr-9999"]
    for part in ("left", "right", "even"):
        _side(leg, part)["count"] = _side(a, part)["count"] + _side(b, part)["count"]
    return {r["id"]: r for r in (a, b, leg)}


def test_scopes_sum():
    f = Findings()
    check_majority_side_scopes(_scopes(), f)
    assert f.ok and not f.items
    reports = _scopes()
    _side(reports["nr-9999"], "right")["count"] += 1
    f = Findings()
    check_majority_side_scopes(reports, f)
    assert [(x.code, x.where, x.expected, x.actual) for x in f.errors()] == [
        ("scope_sum", "nr-leg52: majoritySide.right.count", 31, 30)
    ]


# --- Index pro Rat ----------------------------------------------------------------------------


def _index_check(leg, rep):
    f = Findings()
    check_index_majority_side("index-nr.json", leg, rep, f)
    return f


def test_index_copy():
    rep = _report(kind="legislature")
    leg = {"number": 52, "id": "nr-leg52", "majoritySide": copy.deepcopy(rep["majoritySide"])}
    assert not _index_check(leg, rep).items
    # Älterer Stand: weder Bericht noch Index haben das Feld
    old = {k: v for k, v in rep.items() if k != "majoritySide"}
    assert not _index_check({"number": 52, "id": "nr-leg52"}, old).items
    # Bericht nicht mitgeprüft: meldet index_not_checked, hier nichts
    assert not _index_check(leg, None).items


INDEX_MUTATIONS = {
    # Änderung, Pfad der Meldung unter majoritySide
    "count": (lambda leg, rep: leg["majoritySide"]["left"].update(count=0), ".left.count"),
    "counted_bool": (lambda leg, rep: leg["majoritySide"].update(counted=True), ".counted"),
    "groups": (lambda leg, rep: leg["majoritySide"]["right"]["groups"].pop(), ".right.groups"),
    "extra": (lambda leg, rep: leg["majoritySide"]["even"].update(groups=[]), ".even.groups"),
    "missing": (lambda leg, rep: leg.pop("majoritySide"), ""),
    "null": (lambda leg, rep: leg.update(majoritySide=None), ""),
    "not_in_report": (lambda leg, rep: rep.pop("majoritySide"), ""),
    "without_report": (lambda leg, rep: leg.pop("id"), ""),
}


@pytest.mark.parametrize("name", sorted(INDEX_MUTATIONS))
def test_index_mutation_fails(name):
    rep = _report(kind="legislature")
    leg = {"number": 52, "id": "nr-leg52", "majoritySide": copy.deepcopy(rep["majoritySide"])}
    change, path = INDEX_MUTATIONS[name]
    change(leg, rep)
    f = _index_check(leg, rep)
    where = "index-nr.json: legislatures[52].majoritySide"
    assert [(x.code, x.where) for x in f.errors()] == [("majority_side_index", where + path)]
