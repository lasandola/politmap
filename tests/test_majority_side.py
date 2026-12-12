"""Seite der Mehrheit (Regeln 0.13.0, pipeline/export/majority_side.py)."""

import dataclasses

import pytest

from pipeline.config import load_rules
from pipeline.export.majority_side import majority_side, vote_side

RULES = load_rules()
ORDER = ["G", "S", "GL", "M-E", "RL", "V"]
# Sitze wie im Nationalrat der 52. Legislatur: links 75, Zentrum 31, rechts 93
GROUPS = [
    ("S", 41, "left"),
    ("G", 23, "left"),
    ("GL", 11, "left"),
    ("M-E", 31, "center"),
    ("RL", 27, "right"),
    ("V", 66, "right"),
]


def _report(majorities, *, groups=GROUPS, filtered=(), below=False, compact=False) -> dict:
    """Bericht wie aus build_report: groups mit seats und side, gezählte und gefilterte votes."""
    codes = [g[0] for g in groups]
    votes = []
    for i, majority in enumerate(list(majorities) + list(filtered)):
        vote = {"id": str(i), "filtered": i >= len(majorities)}
        if compact:
            vote["majority"] = [g for g in codes if g in majority]
        else:
            vote["groups"] = [{"group": g, "inMajority": g in majority} for g in codes]
        votes.append(vote)
    return {
        "id": "nr-9999",
        "displayOrder": ORDER,
        "groups": [{"code": c, "seats": n, "side": s} for c, n, s in groups],
        "votes": votes,
        "totals": {"counted": len(majorities)},
        "belowMinimum": below,
    }


LEFT = {"G", "S", "GL", "M-E"}
RIGHT = {"M-E", "RL", "V"}
ALL = {"G", "S", "GL", "M-E", "RL", "V"}


def test_left_right_even():
    votes = [LEFT] * 20 + [RIGHT] * 9 + [ALL]  # 30 gezählte, genau die Mindestzahl
    out = majority_side(_report(votes, filtered=[RIGHT] * 5), RULES)
    assert out == {
        "counted": 30,
        "left": {"groups": ["G", "S", "GL"], "count": 20, "share": 0.6667},
        "right": {"groups": ["RL", "V"], "count": 9, "share": 0.3},
        "even": {"count": 1, "share": 0.0333},
    }


def test_compact_votes_same_result():
    votes = [LEFT] * 12 + [RIGHT] * 15 + [{"GL", "M-E", "RL"}] * 3
    assert majority_side(_report(votes), RULES) == majority_side(
        _report(votes, compact=True), RULES
    )


def test_exact_comparison_and_even():
    groups = [("A", 10, "left"), ("B", 10, "left"), ("C", 15, "right"), ("D", 15, "right")]
    left = {"A": 10, "B": 10}
    right = {"C": 15, "D": 15}
    assert vote_side({"A", "C"}, left, right) == "even"  # 10/20 = 15/30
    assert vote_side({"A", "B", "C"}, left, right) == "left"
    assert vote_side({"C", "D", "A"}, left, right) == "right"
    assert vote_side(set(), left, right) == "even"  # keine Seite bei der Mehrheit
    out = majority_side(_report([{"A", "C"}], groups=groups), RULES)
    assert out["even"]["count"] == 1


def test_center_counts_for_no_side():
    # Kleiner Teil links, grosses Zentrum, niemand rechts: links setzt sich durch
    assert vote_side({"GL", "M-E"}, {"S": 41, "G": 23, "GL": 11}, {"RL": 27, "V": 66}) == "left"
    # Zentrum allein: ausgeglichen, auch mit allen Sitzen des Zentrums
    out = majority_side(_report([{"M-E"}] * 30), RULES)
    assert out["even"]["count"] == 30 and out["left"]["count"] == out["right"]["count"] == 0
    assert "M-E" not in out["left"]["groups"] + out["right"]["groups"]


def test_excluded_group_does_not_count():
    # Fraktionen unter der Mindestgrösse stehen nicht in groups; ein Code in der Mehrheit
    # ohne Eintrag in groups verschiebt keinen Anteil.
    sr = [("S", 7, "left"), ("G", 3, "left"), ("M-E", 15, "center"), ("RL", 12, "right"),
          ("V", 6, "right")]  # fmt: skip
    report = _report([{"G", "M-E", "RL"}], groups=sr, compact=True)
    report["votes"][0]["majority"].append("GL")
    out = majority_side(report, RULES)
    assert out["left"]["groups"] == ["G", "S"] and out["right"]["groups"] == ["RL", "V"]
    # links 3/10 = 0.3, rechts 12/18: rechts, mit oder ohne GL
    assert out["right"]["count"] == 1


def test_below_minimum_only_counts():
    out = majority_side(_report([LEFT] * 3 + [RIGHT], below=True), RULES)
    assert out["counted"] == 4
    assert [out[k]["count"] for k in ("left", "right", "even")] == [3, 1, 0]
    assert all(out[k]["share"] is None for k in ("left", "right", "even"))


def test_share_round_half_up():
    out = majority_side(_report([LEFT] + [RIGHT] * 31), RULES)
    assert out["left"]["share"] == 0.0313  # 1/32 = 0.03125, kaufmännisch aufgerundet
    assert out["right"]["share"] == 0.9688  # 31/32 = 0.96875


def test_side_without_groups_is_none():
    groups = [("S", 41, "left"), ("M-E", 31, "center")]
    assert majority_side(_report([{"S"}], groups=groups), RULES) is None


def test_counted_must_match_totals():
    report = _report([LEFT, RIGHT])
    report["totals"]["counted"] = 3
    with pytest.raises(ValueError, match="totals.counted"):
        majority_side(report, RULES)


@pytest.mark.parametrize(("key", "value"), [("basis", "votes"), ("tie", "left")])
def test_unknown_rule_values_rejected(key, value):
    raw = {**RULES.raw, "majority_side": {**RULES.raw["majority_side"], key: value}}
    with pytest.raises(ValueError, match=f"majority_side.{key}"):
        majority_side(_report([LEFT]), dataclasses.replace(RULES, raw=raw))
