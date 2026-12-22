"""Siegerkoalitionen und Einordnung als lagerübergreifend.

Entscheid (6.12.2026): Die sitzgewichtete Median-Fraktion auf der Achse ist das
Zentrum und bildet allein keine Seite. Lagerübergreifend heisst: Auf der Siegerseite
steht mindestens eine Fraktion links und eine rechts des Zentrums. Alternative
Definitionen werden für den Methodenteil mitgerechnet.
"""

from dataclasses import dataclass

import numpy as np
import polars as pl

from ..config import Rules
from . import axis
from .groups import group_positions, group_seats
from .outcome import vote_outcomes

OPPOSITE = {"yes": "no", "no": "yes"}
CROSS_KEYS = ("main", "center_both_sides", "center_counts_left", "center_counts_right")


def last_vote_seats(ballots: pl.DataFrame, votes: pl.DataFrame) -> dict[str, int]:
    """Sitze pro Fraktion in der letzten Abstimmung dieser Einzelstimmen (wie checks/).

    Verschiedene Mitglieder über eine ganze Session gezählt ergäben bei einem Wechsel
    innerhalb der Session (Rücktritt, Nachfolge, Fraktionswechsel) zu viele Sitze. Fraktionen
    ohne Mitglied in der letzten Abstimmung bleiben mit 0 Sitzen dabei.
    """
    ids = ballots["vote_id"].unique()
    # Zeitpunkt der Abstimmung; konstruierte Testdaten ohne Datum: Reihenfolge der IDs.
    order = ["date", "vote_id"] if "date" in votes.columns else ["vote_id"]
    last = votes.filter(pl.col("vote_id").is_in(ids)).sort(order).tail(1)["vote_id"].item()
    in_last = dict(group_seats(ballots.filter(pl.col("vote_id") == last)).iter_rows())
    return {g: in_last.get(g, 0) for g in group_seats(ballots)["group_code"].to_list()}


def broad_center(
    coords: dict[str, float], seats: dict[str, int], share_of_span: float
) -> tuple[set[str], float]:
    """Breites Zentrum (Variante der Supervision): alle Fraktionen, deren Position höchstens
    share_of_span × Spannweite der Achse von der sitzgewichteten Achsenmitte entfernt ist."""
    total = sum(seats.values())
    mid = sum(coords[g] * seats[g] for g in coords) / total
    span = max(coords.values()) - min(coords.values())
    return {g for g, x in coords.items() if abs(x - mid) <= share_of_span * span}, mid


def is_cross_camp_broad(winners: set[str], block: set[str], mid: float, coords) -> bool:
    left = any(coords[g] < mid and g not in block for g in winners)
    right = any(coords[g] > mid and g not in block for g in winners)
    return left and right


def is_cross_camp(winners: set[str], center: str, coords: dict[str, float]) -> dict[str, bool]:
    """Einordnung nach der festgelegten Definition und nach den Alternativen.

    Fraktionen mit derselben Koordinate wie das Zentrum stehen auf keiner Seite, sie gehören
    zum Zentrum (docs/methode.md, «Leere Ausschnitte»).
    """
    c = coords[center]
    left = any(coords[g] < c for g in winners)
    right = any(coords[g] > c for g in winners)
    has_center = any(coords[g] == c for g in winners)
    return {
        "main": left and right,
        "center_both_sides": has_center or (left and right),
        "center_counts_left": (left or has_center) and right,
        "center_counts_right": left and (right or has_center),
    }


@dataclass
class SessionAnalysis:
    outcomes: pl.DataFrame
    positions: pl.DataFrame
    votes: pl.DataFrame  # pro Abstimmung inkl. winners, losers, cross_camp
    seats: dict[str, int]
    excluded_groups: dict[str, int]  # unter der Mindestgrösse: Code -> Mitglieder
    groups: list[str]  # nach Achse geordnet, links nach rechts
    coords: dict[str, float]
    explained: float
    center: str
    center_bootstrap: dict[str, float]
    order_stability: dict[str, float]
    agreement: list[list[float]]
    summary: dict
    log: list[str]


def analyze(
    votes: pl.DataFrame,
    ballots: pl.DataFrame,
    rules: Rules,
    base: "SessionAnalysis | None" = None,
    seat_ballots: pl.DataFrame | None = None,
) -> SessionAnalysis:
    """Wertet einen Ausschnitt aus (Session, Legislatur, Sachbereich).

    base: Achse, Zentrum, Sitze und ausgeschlossene Fraktionen eines grösseren Ausschnitts
    übernehmen (z. B. der Legislatur), statt sie aus diesem Ausschnitt zu schätzen. So
    zählt jede Abstimmung in jedem Ausschnitt gleich, und kleine Ausschnitte bekommen
    eine stabile Achse.
    seat_ballots: Einzelstimmen, aus denen die Sitze gezählt werden (Standard: ballots).
    Bei einer Legislatur die letzte Session; gezählt wird deren letzte Abstimmung.
    Ohne base bricht die Auswertung mit AxisUndetermined ab, wenn keine Achse bestimmbar ist.
    """
    log: list[str] = []
    outcomes = vote_outcomes(votes, rules)
    for row in outcomes.filter(pl.col("outcome") == "undetermined").iter_rows(named=True):
        log.append(f"Abstimmung {row['vote_id']}: Gleichstand ohne Stichentscheid, ausgeschlossen")
    subjects = dict(votes.select("vote_id", "subject").iter_rows())
    for row in outcomes.filter(pl.col("qualified")).iter_rows(named=True):
        log.append(
            f"Abstimmung {row['vote_id']}: qualifiziertes Mehr ({subjects[row['vote_id']]}), "
            f"{row['yes']} Ja -> {row['outcome']}"
        )

    councils = votes["council"].unique().to_list()
    if len(councils) != 1:
        raise ValueError(f"Auswertung braucht genau einen Rat, erhalten: {councils}")
    if base is not None:
        excluded = base.excluded_groups
    else:
        min_members = rules.get("group_position", "min_members")[councils[0]]
        counted_from = ballots if seat_ballots is None else seat_ballots
        all_seats = dict(group_seats(counted_from).iter_rows())
        excluded = {g: n for g, n in all_seats.items() if n < min_members}
        for g, n in sorted(excluded.items()):
            log.append(f"Fraktion {g}: {n} Mitglieder, unter {min_members}, nicht ausgewertet")
    # Kleine Fraktionen wie Fraktionslose behandeln: Ihre Stimmen zählen fürs Resultat,
    # aber nie als Fraktion (keine Auswertung einzelner Personen).
    ballots = ballots.with_columns(
        in_group=pl.col("in_group") & ~pl.col("group_code").is_in(list(excluded))
    )
    positions = group_positions(ballots, rules.get("group_position", "min_share_for_side"))

    if base is not None:
        seats, coords, center = base.seats, base.coords, base.center
        explained, ordered = base.explained, base.groups
        center_bootstrap, order_stability = base.center_bootstrap, base.order_stability
        a = np.array(base.agreement)
    else:
        if seat_ballots is not None:
            seat_ballots = seat_ballots.with_columns(
                in_group=pl.col("in_group") & ~pl.col("group_code").is_in(list(excluded))
            )
        seats = last_vote_seats(ballots if seat_ballots is None else seat_ballots, votes)
        fixed = {g: i for i, g in enumerate(rules.get("display", "group_order"))}
        groups = sorted(seats, key=lambda g: (fixed.get(g, len(fixed)), g))
        contested_ids = outcomes.filter(pl.col("contested"))["vote_id"]
        if contested_ids.len() == 0:
            raise axis.AxisUndetermined("keine umstrittene Abstimmung")
        codes = axis.position_matrix(
            positions.filter(pl.col("vote_id").is_in(contested_ids.to_list())), groups
        )
        positive = rules.get("axis", "positive_group")
        coords, explained = axis.fit_axis(codes, groups, positive)
        center = axis.seat_weighted_median(coords, seats)
        center_bootstrap, order_stability = axis.bootstrap(
            codes,
            groups,
            seats,
            positive,
            rules.get("axis", "bootstrap_samples"),
            rules.get("axis", "bootstrap_seed"),
        )
        ordered = axis.axis_order(coords)
        a = axis.agreement_matrix(
            axis.position_matrix(
                positions.filter(pl.col("vote_id").is_in(contested_ids.to_list())), ordered
            )
        )

    # Fraktionen ohne Achsenposition (nicht im grossen Ausschnitt oder nicht in der Session, aus
    # der die Sitze stammen) stehen auf keiner Seite.
    positions = positions.filter(pl.col("group_code").is_in(ordered))

    broad_shares = rules.get("camps", "broad_center_shares")
    broad_blocks = {f"{d:.2f}": sorted(broad_center(coords, seats, d)[0]) for d in broad_shares}
    rows = []
    pos_by_vote = positions.partition_by("vote_id", as_dict=True)
    for o in outcomes.iter_rows(named=True):
        side = o["winning_side"]
        p = pos_by_vote.get((o["vote_id"],))
        pos = dict(zip(p["group_code"], p["position"], strict=True)) if p is not None else {}
        winners = {g for g, x in pos.items() if side and x == side}
        losers = {g for g, x in pos.items() if side and x == OPPOSITE[side]}
        cross = is_cross_camp(winners, center, coords) if side else dict.fromkeys(CROSS_KEYS)
        for d in broad_shares:
            block, mid = broad_center(coords, seats, d)
            cross[f"broad_{d:.2f}"] = (
                is_cross_camp_broad(winners, block, mid, coords) if side else None
            )
        rows.append(
            {
                "vote_id": o["vote_id"],
                # Folge der Achse; gleich liegende wie in ordered (feste Folge), nie die des Sets
                "winners": [g for g in ordered if g in winners],
                "losers": [g for g in ordered if g in losers],
                **{f"cross_{k}": v for k, v in cross.items()},
            }
        )
    # Feste Typen: Hat jede Abstimmung des Ausschnitts leere Sieger (z. B. nur Gleichstände in
    # einer neuen Session), erkennte Polars sonst list[null] statt list[str].
    types = {"winners": pl.List(pl.String), "losers": pl.List(pl.String)}
    types |= {k: pl.Boolean for k in rows[0] if k.startswith("cross_")} if rows else {}
    per_vote = outcomes.join(pl.DataFrame(rows, schema_overrides=types), on="vote_id")
    side_sensitivity = {}
    for threshold in rules.get("group_position", "side_share_sensitivity"):
        alt = group_positions(ballots, threshold).filter(pl.col("group_code").is_in(ordered))
        side_sensitivity[f"{threshold:.2f}"] = _cross_main_counts(outcomes, alt, center, coords)
    if "business_id" in votes.columns:
        per_vote = per_vote.join(votes.select("vote_id", "business_id"), on="vote_id")
    summary = summarize(per_vote, rules)
    summary["broad_center_blocks"] = broad_blocks
    summary["side_share_sensitivity"] = side_sensitivity
    return SessionAnalysis(
        outcomes=outcomes,
        positions=positions,
        votes=per_vote,
        seats=seats,
        excluded_groups=excluded,
        groups=ordered,
        coords=coords,
        explained=explained,
        center=center,
        center_bootstrap=center_bootstrap,
        order_stability=order_stability,
        agreement=a.round(4).tolist(),
        summary=summary,
        log=log,
    )


def _cross_main_counts(
    outcomes: pl.DataFrame, positions: pl.DataFrame, center: str, coords: dict[str, float]
) -> dict:
    """Kernzahl über die umstrittenen Abstimmungen mit anderen Fraktionspositionen.

    Achse und Zentrum bleiben gleich, nur die Schwelle für eine Seite ändert sich.
    """
    pos_by_vote = positions.partition_by("vote_id", as_dict=True)
    contested = outcomes.filter(pl.col("contested") & pl.col("winning_side").is_not_null())
    count = 0
    for o in contested.iter_rows(named=True):
        p = pos_by_vote.get((o["vote_id"],))
        pos = dict(zip(p["group_code"], p["position"], strict=True)) if p is not None else {}
        winners = {g for g, x in pos.items() if x == o["winning_side"]}
        count += bool(is_cross_camp(winners, center, coords)["main"])
    n = contested.height
    return {"votes": n, "main": {"count": count, "share": count / n if n else None}}


def _shares(df: pl.DataFrame) -> dict:
    n = df.height
    if n == 0:
        return {"votes": 0}
    out = {"votes": n}
    for col in [c.removeprefix("cross_") for c in df.columns if c.startswith("cross_")]:
        count = int(df[f"cross_{col}"].cast(pl.Boolean).sum())
        out[col] = {"count": count, "share": count / n}
    return out


def summarize(per_vote: pl.DataFrame, rules: Rules) -> dict:
    determined = per_vote.filter(pl.col("winning_side").is_not_null())
    contested = per_vote.filter(pl.col("contested"))
    sensitivity = {}
    for share in rules.get("filter", "sensitivity_shares"):
        subset = determined.filter(pl.col("minority_share") >= share)
        sensitivity[f"{share:.2f}"] = _shares(subset)
    constellations = (
        contested.with_columns(key=pl.col("winners").list.join("+"))
        .group_by("key")
        .agg(count=pl.len(), vote_ids=pl.col("vote_id").sort())
        # Gleich häufige Konstellationen nach Schlüssel, sonst wechselt ihre Reihenfolge von
        # Lauf zu Lauf (group_by ordnet zufällig) und jeder Abruf gälte als Änderung (BP1).
        .sort(["count", "key"], descending=[True, False])
    )
    by_type = {
        t: {
            "votes": g.height,
            "cross": int(g["cross_main"].sum()),
            "share": float(g["cross_main"].sum() / g.height),
        }
        for (t,), g in sorted(contested.partition_by("vote_type", as_dict=True).items())
    }
    per_business_equal = None
    if "business_id" in contested.columns and contested.height:
        # Nur Abstimmungen mit Geschäft (Supervision Q1): ohne ID wären sie zusammen ein
        # «Geschäft». Geschäfte ohne bestimmte Einordnung zählen nicht als Geschäft.
        business = (
            contested.filter(pl.col("business_id").is_not_null())
            .group_by("business_id")
            .agg(share=pl.col("cross_main").cast(pl.Float64).mean())
            .filter(pl.col("share").is_not_null())
            # Feste Reihenfolge vor dem Mittelwert: Gleitkomma-Summen hängen von der
            # Reihenfolge ab, group_by ordnet zufällig (Supervision BP1).
            .sort("business_id")
        )
        per_business_equal = {
            "businesses": business.height,
            "share": float(business["share"].mean()) if business.height else None,
            "votesWithoutBusiness": contested.filter(pl.col("business_id").is_null()).height,
        }
    return {
        "by_vote_type": by_type,
        "per_business_equal": per_business_equal,
        "votes_total": per_vote.height,
        "votes_undetermined": per_vote.filter(pl.col("winning_side").is_null()).height,
        "votes_not_contested": determined.height - contested.height,
        "contested": _shares(contested),
        "sensitivity_min_minority_share": sensitivity,
        "constellations": [
            {
                "groups": r["key"].split("+") if r["key"] else [],
                "count": r["count"],
                "vote_ids": r["vote_ids"],
            }
            for r in constellations.iter_rows(named=True)
        ],
    }
