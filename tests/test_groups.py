import polars as pl
import pytest

from pipeline.metrics.groups import group_positions


def _ballots(group_decisions):
    return pl.DataFrame(
        [
            {"vote_id": "v1", "group_code": g, "in_group": True, "decision": d}
            for g, decisions in group_decisions.items()
            for d in decisions
        ]
    )


def test_position_and_agreement():
    out = group_positions(_ballots({"A": ["yes"] * 3 + ["no"], "B": ["no", "abstain"]}), 0.5)
    a, b = out.to_dicts()
    assert a["position"] == "yes"
    assert a["agreement"] == pytest.approx((3 - 0.5 * 1) / 4)
    assert b["position"] == "split"  # Gleichstand Nein/Enthaltung
    assert b["agreement"] == pytest.approx(0.25)


def test_tie_is_split():
    assert group_positions(_ballots({"A": ["yes", "no"]}), 0.5)["position"][0] == "split"
