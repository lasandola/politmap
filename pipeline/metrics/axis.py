"""Lage der Fraktionen auf einer Achse aus dem gemeinsamen Stimmverhalten.

Klassische multidimensionale Skalierung (MDS) auf der Distanz 1 − Übereinstimmung.
Übereinstimmung zweier Fraktionen = Anteil der Abstimmungen mit gleicher Position,
gezählt über alle Abstimmungen, in denen beide eine Position haben (nicht «split»).
"""

import numpy as np
import polars as pl

CODES = {"yes": 1, "no": 2, "abstain": 3}  # 0 = keine Position (split oder fehlend)


def position_matrix(positions: pl.DataFrame, groups: list[str]) -> np.ndarray:
    """Matrix Abstimmungen × Fraktionen mit Positionscodes."""
    wide = (
        positions.with_columns(code=pl.col("position").replace_strict(CODES, default=0))
        .pivot(on="group_code", index="vote_id", values="code")
        .sort("vote_id")
    )
    missing = [g for g in groups if g not in wide.columns]
    if missing:
        raise ValueError(f"Fraktionen ohne Positionen: {missing}")
    return wide.select(groups).fill_null(0).to_numpy()


def agreement_matrix(codes: np.ndarray) -> np.ndarray:
    m = codes.shape[1]
    a = np.ones((m, m))
    for i in range(m):
        for j in range(i + 1, m):
            both = (codes[:, i] > 0) & (codes[:, j] > 0)
            if not both.any():
                raise ValueError(f"Keine gemeinsamen Abstimmungen für Spalten {i} und {j}")
            a[i, j] = a[j, i] = float((codes[both, i] == codes[both, j]).mean())
    return a


def classical_mds(distance: np.ndarray) -> tuple[np.ndarray, float]:
    """Erste Dimension der klassischen MDS und ihr Anteil an der positiven Varianz."""
    m = distance.shape[0]
    j = np.eye(m) - np.ones((m, m)) / m
    b = -0.5 * j @ (distance**2) @ j
    values, vectors = np.linalg.eigh(b)
    order = np.argsort(values)[::-1]
    values, vectors = values[order], vectors[:, order]
    positive = values[values > 0]
    coords = vectors[:, 0] * np.sqrt(max(values[0], 0.0))
    explained = float(values[0] / positive.sum()) if positive.size else 0.0
    return coords, explained


def fit_axis(codes: np.ndarray, groups: list[str], positive_group: str):
    """Koordinaten pro Fraktion (positive_group liegt positiv) und erklärter Anteil."""
    coords, explained = classical_mds(1.0 - agreement_matrix(codes))
    if coords[groups.index(positive_group)] < 0:
        coords = -coords
    return dict(zip(groups, coords.tolist(), strict=True)), explained


def seat_weighted_median(coords: dict[str, float], seats: dict[str, int]) -> str:
    """Fraktion, bei der entlang der Achse die Hälfte der Fraktionssitze erreicht wird."""
    ordered = sorted(coords, key=coords.get)
    total = sum(seats[g] for g in ordered)
    cumulative = 0
    for g in ordered:
        cumulative += seats[g]
        if cumulative >= total / 2:
            return g
    raise AssertionError("unreachable")


def bootstrap_centers(
    codes: np.ndarray,
    groups: list[str],
    seats: dict[str, int],
    positive_group: str,
    samples: int,
    seed: int,
) -> dict[str, float]:
    """Anteil der Stichproben, in denen eine Fraktion Zentrum ist (Abstimmungen gezogen)."""
    centers, _ = bootstrap(codes, groups, seats, positive_group, samples, seed)
    return centers


def bootstrap(
    codes: np.ndarray,
    groups: list[str],
    seats: dict[str, int],
    positive_group: str,
    samples: int,
    seed: int,
) -> tuple[dict[str, float], dict[str, float]]:
    """Bootstrap über Abstimmungen.

    Gibt zurück: Anteil der Stichproben pro Zentrumsfraktion und, für jedes in der
    Hauptschätzung benachbarte Fraktionspaar «A<B», den Anteil, in dem A links von B liegt.
    """
    main, _ = fit_axis(codes, groups, positive_group)
    order = sorted(groups, key=main.get)
    pairs = list(zip(order, order[1:], strict=False))
    rng = np.random.default_rng(seed)
    n = codes.shape[0]
    centers: dict[str, int] = {}
    kept = dict.fromkeys(pairs, 0)
    done = 0
    for _ in range(samples):
        sample = codes[rng.integers(0, n, size=n)]
        try:
            coords, _ = fit_axis(sample, groups, positive_group)
        except ValueError:
            continue
        done += 1
        center = seat_weighted_median(coords, seats)
        centers[center] = centers.get(center, 0) + 1
        for a, b in pairs:
            kept[(a, b)] += coords[a] < coords[b]
    if not done:
        return {}, {}
    return (
        {g: c / done for g, c in sorted(centers.items())},
        {f"{a}<{b}": kept[(a, b)] / done for a, b in pairs},
    )
