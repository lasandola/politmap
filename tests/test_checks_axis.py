"""Achse nachrechnen (docs/methode.md, «Achse nachrechnen», «Bootstrap», «Nicht bestimmbar»).

Koordinaten von Hand: Zwei Fraktionen, die nie gleich stimmen, liegen bei −0,5 und 0,5. Stimmen
zwei immer gleich und eine dritte immer anders, liegen die ersten bei −1/3, die dritte bei 2/3.
"""

from __future__ import annotations

import copy
from collections import Counter

import numpy as np
import pytest

from checks.config import Rules, load_rules
from checks.invariants import _check_axis
from checks.majority_side import expected_majority_side
from checks.raw import RawVote
from checks.recompute import build_basis, expected_report, is_cross, last_with_ballots

SEATS = {"G": 10, "S": 10, "V": 15}
UNEVEN = {"G": 12, "S": 10, "V": 15}  # G gegen S ohne V ist kein Gleichstand
Y, N, A, X = "+", "-", "=", "0"


def _rules(order=("G", "S", "GL", "M-E", "RL", "V"), positive="V", samples=200) -> Rules:
    raw = copy.deepcopy(load_rules().raw)
    raw["display"]["group_order"] = list(order)
    raw["axis"].update(positive_group=positive, bootstrap_samples=samples)
    raw["group_position"]["min_members"] = 1
    return Rules(raw, "Test")


def _raw(vid: int, seats: dict[str, int] = SEATS, start: str = "2026-01-01T10:00:00", **tokens):
    """Abstimmung, in der jede Fraktion geschlossen stimmt (Token als Name der Fraktion)."""
    tokens = {k.replace("_", "-"): t for k, t in tokens.items()}
    ids = iter(range(1, 1000))
    vote = RawVote(str(vid), 1, start, "Detail", 1, "26.001", {})
    for g, t in tokens.items():
        vote.groups[g] = Counter({t: seats[g]})
        vote.members[g] = {next(ids) for _ in range(seats[g])}
        vote.tally[t] += seats[g]
    return vote


def _basis(raws, rules=None):
    return build_basis("nr-1", "NR", raws, rules or _rules(), raws)


def test_two_groups_by_hand():
    b, _ = _basis([_raw(i, S=Y, V=N) for i in range(1, 4)])
    assert b.coords == {"S": -0.5, "V": 0.5} and b.explained == pytest.approx(1)
    assert (b.center, b.side) == ("V", {"S": "left", "V": "center"})
    assert b.center_bootstrap == {"V": 1.0} and b.order_stability == {"S<V": 1.0}


def test_groups_at_the_same_place():
    """G und S stimmen immer gleich: feste Folge, zwei Zentren, Stabilität 0, linke Seite leer."""
    b, votes = _basis([_raw(i, V=N, S=Y, G=Y) for i in range(1, 5)])
    assert b.groups == ["G", "S", "V"]
    assert b.coords == {"G": -0.333333333, "S": -0.333333333, "V": 0.666666667}
    # Sitze 10, 20 von 35: S erreicht die Hälfte, G liegt am selben Ort
    assert b.center == "S" and b.side == {"G": "center", "S": "center", "V": "right"}
    assert b.order_stability == {"G<S": 0.0, "S<V": 1.0}
    assert b.center_bootstrap == {"S": 1.0}
    other, _ = _basis([_raw(i, V=N, S=Y, G=Y) for i in range(1, 5)], _rules(("S", "G", "V")))
    assert other.groups == ["S", "G", "V"] and other.center == "G"
    # z der Methode zählt jede Fraktion mit side center, nicht nur centerGroup
    assert is_cross(["G", "V"], b, "center_counts_left") and not is_cross(["G", "V"], b)
    assert is_cross(["G"], b, "center_both_sides")
    groups = [{"code": g, "seats": b.seats[g], "side": b.side[g]} for g in b.groups]
    entries = expected_report(votes, b, _rules())["votes"]
    assert expected_majority_side(groups, entries, b.groups, True) is None


def test_two_centers_count_for_no_side():
    """Zentrum zu zweit in der Mitte: Beide zählen zu keiner Seite der Mehrheit."""
    seats = {"S": 10, "M-E": 6, "RL": 6, "V": 10}
    raws = [_raw(1, seats, S=Y, M_E=Y, RL=Y, V=N), _raw(2, seats, S=Y, M_E=N, RL=N, V=N)]
    b, votes = _basis(raws)
    assert b.side == {"S": "left", "M-E": "center", "RL": "center", "V": "right"}
    assert b.coords["M-E"] == b.coords["RL"] and b.center == "M-E"
    groups = [{"code": g, "seats": b.seats[g], "side": b.side[g]} for g in b.groups]
    got = expected_majority_side(groups, expected_report(votes, b, _rules())["votes"], b.groups, 1)
    assert got["left"] == {"groups": ["S"], "count": 1, "share": None}
    assert got["right"] == {"groups": ["V"], "count": 1, "share": None}


def test_exactly_half_of_the_seats_is_enough():
    seats = {"G": 10, "S": 10, "V": 20}
    b, _ = _basis([_raw(1, seats, G=Y, S=Y, V=N), _raw(2, seats, G=Y, S=N, V=N)])
    assert b.groups == ["G", "S", "V"] and b.center == "S" and b.center_ambiguous


def test_orientation_without_positive_group_or_at_zero():
    """V genau in der Mitte: Die erste Fraktion der festen Folge mit Koordinate ≠ 0 ist links."""
    raws = [_raw(1, G=Y, V=Y, S=N), _raw(2, G=Y, V=N, S=N)]
    b, _ = _basis(raws)
    assert b.coords == {"G": -0.5, "V": 0.0, "S": 0.5}
    turned, _ = _basis(raws, _rules(("S", "G", "V")))
    assert turned.coords == {"S": -0.5, "V": 0.0, "G": 0.5}
    missing, _ = _basis(raws, _rules(("S", "G", "V"), positive="UDC"))
    assert missing.coords == turned.coords
    right, _ = _basis(raws, _rules(positive="G"))
    assert right.coords["G"] == 0.5


@pytest.mark.parametrize(
    ("raws", "reason"),
    [
        ([], "keine umstrittene"),
        ([_raw(1, G=Y, S=Y, V=Y)], "keine umstrittene"),
        ([_raw(1, S=Y, V=N, G=Y), _raw(2, S=Y, V=N, G=X)][1:] * 2, "zwei Fraktionen ohne"),
        # G stimmt nur mit S gemeinsam ab, nie mit V
        ([_raw(1, G=Y, S=N, V=X), _raw(2, G=X, S=Y, V=N)], "zwei Fraktionen ohne"),
        # Alle drei Positionen verschieden: drei gleich weit entfernte Fraktionen
        ([_raw(1, UNEVEN, G=Y, S=N, V=A)], "grössten Eigenwerte"),
    ],
)
def test_undetermined_axis(raws, reason):
    b, _ = _basis(raws)
    assert reason in b.undetermined
    assert b.center_bootstrap == {} and b.order_stability == {}


def test_all_distances_zero_is_undetermined():
    """Umstritten nur wegen der Stimmen ausserhalb der ausgewerteten Fraktionen."""
    raw = _raw(1, G=Y, S=Y, V=Y)
    raw.tally[N] = 30
    b, _ = _basis([raw])
    assert b.undetermined == "alle Distanzen 0"


def test_bootstrap_by_hand():
    """Zwei Abstimmungen: G und S trennt nur die zweite, S und V nur die erste. Die Anteile
    folgen aus den gezogenen Paaren; die Folge der Abstimmungen ist die der id, nicht start."""
    first = _raw(2, start="2026-01-01T10:00:00", G=Y, S=Y, V=N)
    second = _raw(10, start="2025-01-01T10:00:00", G=Y, S=N, V=N)
    b, _ = _basis([second, first])
    rng = np.random.default_rng(load_rules().bootstrap_seed)
    draws = [set(rng.integers(0, 2, size=2)) for _ in range(200)]
    assert b.order_stability == {
        "G<S": sum(d != {0} for d in draws) / 200,
        "S<V": sum(d != {1} for d in draws) / 200,
    }
    assert b.order_stability["G<S"] != b.order_stability["S<V"]


def test_bootstrap_drops_undetermined_samples():
    """Nur die erste Abstimmung gezogen: drei gleich weit entfernte Fraktionen, fällt weg."""
    b, _ = _basis([_raw(1, UNEVEN, G=Y, S=N, V=A), _raw(2, UNEVEN, G=Y, S=Y, V=N)])
    rng = np.random.default_rng(load_rules().bootstrap_seed)
    kept = [d for d in (set(rng.integers(0, 2, size=2)) for _ in range(200)) if d != {0}]
    assert 0 < len(kept) < 200
    assert sum(b.center_bootstrap.values()) == pytest.approx(1)
    # Ganze Grundlage und gemischte Stichproben: G und S einmal gleich, einmal verschieden, V nie
    # gleich mit einer der beiden, also gleich weit von G wie von S: G und S liegen gleich
    assert b.groups == ["G", "S", "V"] and b.order_stability == {"G<S": 0.0, "S<V": 1.0}


def test_single_group_is_undetermined():
    raw = _raw(1, S=Y)
    raw.tally[N] = 5
    assert "weniger als zwei" in _basis([raw])[0].undetermined


def test_seats_come_from_last_session_with_ballots():
    old, new = [_raw(1, S=Y, V=N)], [_raw(2, G=Y, V=N)]
    empty = RawVote("3", 3, "2026-03-01T10:00:00", None, 1, None, {})
    sessions = [("2026-02-01", new), ("2026-01-01", old), ("2026-03-01", [empty]), ("2026-04", [])]
    assert last_with_ballots(sessions) is new
    assert last_with_ballots([("2026-04", [])]) == []


# Ohne Rohdaten (P4) --------------------------------------------------------------------------


def _report() -> dict:
    """M-E und RL gleich liegend; G zeigt gerundet dieselbe Lage wie S."""
    rows = [("S", -0.4, "left", 30), ("G", -0.4, "left", 10), ("M-E", 0.1, "center", 20),
            ("RL", 0.1, "center", 20), ("V", 0.5, "right", 30)]  # fmt: skip
    return {
        "groups": [
            {"code": c, "axisPosition": x, "axisOrder": i, "side": s, "seats": n}
            for i, (c, x, s, n) in enumerate(rows)
        ],
        "axis": {"centerGroup": "M-E", "center": 0.1, "centerBootstrap": {"M-E": 0.98, "V": 0.02}},
        "orderStability": {"S<G": 0.6, "G<M-E": 1.0, "M-E<RL": 0.0, "RL<V": 1.0},
    }


def _axis_codes(rep: dict, rules: Rules | None = None) -> set[str]:
    codes: set[str] = set()

    def err(code, where, message, **values):
        assert values.keys() == {"expected", "actual"}
        codes.add(code)

    _check_axis(rep, rules or _rules(), err)
    return codes


def test_axis_invariants_pass_with_two_centers():
    assert _axis_codes(_report()) == set()
    rep = _report()
    rep["orderStability"], rep["axis"]["centerBootstrap"] = {}, {}  # N = 0
    assert _axis_codes(rep) == set()


def _group(i: int, **values):
    return lambda r: r["groups"][i].update(values)


def _swap(i: int, j: int):
    def fn(r):
        g = r["groups"]
        g[i]["axisOrder"], g[j]["axisOrder"] = g[j]["axisOrder"], g[i]["axisOrder"]
        g[i], g[j] = g[j], g[i]

    return fn


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (_group(0, axisOrder=1), "axis_order"),
        (_group(0, axisPosition=-0.3), "axis_order"),
        (_swap(2, 3), "axis_order"),  # gleich liegende gegen die feste Folge
        (lambda r: r["axis"].update(centerGroup="RL"), "center"),
        (lambda r: r["axis"].update(centerGroup=None), "center"),
        (lambda r: r["axis"].update(center=0.2), "center"),
        (_group(1, side="center"), "center"),
        (_group(1, side="right"), "side"),
        (_group(3, side="left"), "side"),
        (_group(4, side=None), "side"),
        (_group(0, seats=300), "center"),
        (_group(4, axisPosition=-0.5), "axis_orientation"),
        (lambda r: r["orderStability"].pop("S<G"), "bootstrap"),
        (lambda r: r["orderStability"].update({"S<G": 1.2}), "bootstrap"),
        (lambda r: r.update(orderStability={}), "bootstrap"),
        (lambda r: r["axis"]["centerBootstrap"].update(V=0.2), "bootstrap"),
        (lambda r: r["axis"].update(centerBootstrap={"V": 0.02, "M-E": 0.98}), "bootstrap"),
        (lambda r: r["axis"].update(centerBootstrap={"M-E": 0.98, "XX": 0.02}), "bootstrap"),
    ],
)
def test_axis_invariant_mutations_are_red(change, code):
    rep = _report()
    change(rep)
    assert code in _axis_codes(rep)


def test_axis_invariant_orientation_without_positive_group():
    rep = _report()
    rules = _rules(("V", "RL", "M-E", "G", "S"), positive="UDC")
    rep["groups"][2:4] = [
        {**rep["groups"][3], "axisOrder": 2},
        {**rep["groups"][2], "axisOrder": 3},
    ]
    assert "axis_orientation" in _axis_codes(rep, rules)
