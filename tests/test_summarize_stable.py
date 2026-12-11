"""Gleiche Abstimmungen geben gleiche Zusammenfassung, unabhängig von der Zeilenfolge (BP1).

Sonst meldet `monitor changed` bei jedem Abruf eine Änderung, und jeder Termin legt einen
Release an.
"""

import random

import polars as pl

from pipeline.config import load_rules
from pipeline.metrics.coalitions import summarize


def _per_vote() -> pl.DataFrame:
    rng = random.Random(7)
    rows = []
    vote_id = 0
    # Viele Geschäfte mit Anteilen wie 1/3, 2/7, die sich in Gleitkomma nicht exakt summieren.
    for business in range(160):
        n = rng.randint(1, 7)
        for _ in range(n):
            vote_id += 1
            cross = rng.random() < 0.4
            rows.append(
                {
                    "vote_id": vote_id,
                    "business_id": 20260000 + business,
                    "vote_type": rng.choice(["final", "detail", "motion"]),
                    "winning_side": "yes",
                    "contested": True,
                    "minority_share": 0.3,
                    # gleich häufige Konstellationen, damit die Reihenfolge zählt
                    "winners": rng.choice([["G", "S"], ["RL", "V"], ["M-E", "S"], ["G", "M-E"]]),
                    "cross_main": cross,
                }
            )
    return pl.DataFrame(rows)


def test_summarize_independent_of_row_order():
    rules = load_rules()
    df = _per_vote()
    expected = summarize(df, rules)
    for seed in range(15):
        shuffled = df.sample(fraction=1.0, shuffle=True, seed=seed)
        assert summarize(shuffled, rules) == expected
