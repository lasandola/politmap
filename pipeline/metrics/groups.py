"""Fraktionsposition und Geschlossenheit pro Abstimmung.

Eingabe: Einzelstimmen (clean) mit vote_id, group_code, in_group, decision.
Nur Mitglieder einer Fraktion (in_group) und nur abgegebene Stimmen (Ja, Nein,
Enthaltung) zählen. Fraktionslose und Abwesende fallen hier weg.
"""

import polars as pl

OPTIONS = ("yes", "no", "abstain")


def group_positions(ballots: pl.DataFrame, min_share_for_side: float) -> pl.DataFrame:
    """Position = Option mit den meisten Stimmen, wenn sie min_share_for_side erreicht.

    Nenner sind die anwesenden Mitglieder inklusive Enthaltungen. Bei Gleichstand der
    stärksten Optionen oder unter der Schwelle gilt die Fraktion als gespalten («split»).

    Agreement-Index nach Hix, Noury und Roland: (max − 0.5 × (n − max)) / n mit
    Ja, Nein und Enthaltung als Optionen. 1 = geschlossen, 0 = maximal gespalten.
    """
    present = ballots.filter(pl.col("in_group") & pl.col("decision").is_in(OPTIONS))
    counts = present.group_by(["vote_id", "group_code"]).agg(
        yes=(pl.col("decision") == "yes").sum(),
        no=(pl.col("decision") == "no").sum(),
        abstain=(pl.col("decision") == "abstain").sum(),
    )
    n = pl.col("yes") + pl.col("no") + pl.col("abstain")
    top = pl.max_horizontal(OPTIONS)
    n_top = (
        (pl.col("yes") == top).cast(pl.Int8)
        + (pl.col("no") == top).cast(pl.Int8)
        + (pl.col("abstain") == top).cast(pl.Int8)
    )
    leader = (
        pl.when(pl.col("yes") == top)
        .then(pl.lit("yes"))
        .when(pl.col("no") == top)
        .then(pl.lit("no"))
        .otherwise(pl.lit("abstain"))
    )
    return (
        counts.with_columns(present=n, top_share=top / n, n_top=n_top, leader=leader)
        .with_columns(
            position=pl.when((pl.col("n_top") == 1) & (pl.col("top_share") >= min_share_for_side))
            .then(pl.col("leader"))
            .otherwise(pl.lit("split")),
            agreement=(top - 0.5 * (n - top)) / n,
        )
        .drop("n_top", "leader")
        .sort(["vote_id", "group_code"])
    )


def group_seats(ballots: pl.DataFrame) -> pl.DataFrame:
    """Sitze pro Fraktion in der Session (verschiedene Mitglieder, nur in_group)."""
    return (
        ballots.filter(pl.col("in_group"))
        .group_by("group_code")
        .agg(seats=pl.col("member_id").n_unique())
        .sort("group_code")
    )
