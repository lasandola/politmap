"""Zweite Nachrechnung (P2): Bilanz aus Rohdaten und Regelbeschreibung, ohne pipeline/.

Geschrieben nach `docs/methode.md` und `config/rules.yaml`, nicht nach dem Pipeline-Code.
Ergebnis ist ein Wörterbuch in der Form des Exports (`web/src/data/types.ts`), damit der
Vergleich Feld für Feld laufen kann.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np

from .config import Rules
from .raw import RawVote

YES, NO, ABSTAIN, SPLIT = "yes", "no", "abstain", "split"
OPTION = {"+": YES, "-": NO, "=": ABSTAIN}
CODE = {SPLIT: 0, YES: 1, NO: 2, ABSTAIN: 3}


def group_position(yes: int, no: int, abstain: int, min_share: float) -> tuple[str, float | None]:
    """Stärkste Option unter den Anwesenden; unter der Schwelle oder bei Gleichstand gespalten."""
    present = yes + no + abstain
    if present == 0:
        return SPLIT, None
    ranked = sorted(((yes, YES), (no, NO), (abstain, ABSTAIN)), key=lambda t: -t[0])
    top_share = ranked[0][0] / present
    if ranked[0][0] == ranked[1][0] or top_share < min_share:
        return SPLIT, top_share
    return ranked[0][1], top_share


def agreement_index(yes: int, no: int, abstain: int) -> float | None:
    """Agreement-Index nach Hix, Noury und Roland: (max − 0,5 × (n − max)) / n."""
    n = yes + no + abstain
    if n == 0:
        return None
    top = max(yes, no, abstain)
    return (top - 0.5 * (n - top)) / n


@dataclass
class GroupVote:
    yes: int
    no: int
    abstain: int
    absent: int
    position: str
    top_share: float | None
    agreement: float | None

    def position_at(self, min_share: float) -> str:
        return group_position(self.yes, self.no, self.abstain, min_share)[0]


@dataclass
class Vote:
    raw: RawVote
    vote_type: str
    outcome: str
    qualified: bool
    required: int | None
    minority_share: float
    groups: dict[str, GroupVote] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.raw.id

    def filter_reason(self, threshold: float) -> str | None:
        if self.outcome == "undetermined":
            return "tie"
        if self.minority_share < threshold:
            return "near_unanimous"
        return None

    @property
    def winner(self) -> str | None:
        return {"accepted": YES, "rejected": NO}.get(self.outcome)

    def in_majority(self, group: str, min_share: float | None = None) -> bool | None:
        g = self.groups[group]
        pos = g.position if min_share is None else g.position_at(min_share)
        if self.winner is None or pos not in (YES, NO):
            return None
        return pos == self.winner


def has_own_draft(draft_number: object) -> bool:
    """Gilt die Abstimmung einem Entwurf mit eigener Nummer (draft.number weder null noch 0)?"""
    return draft_number is not None and draft_number != 0


def vote_type(
    subject: str | None,
    rules: Rules,
    business_type: str | None = None,
    draft_number: object = None,
) -> str:
    """Abstimmungstyp nach methode.md «Keine Gewichte», das Erste, was zutrifft, gilt.

    1. Gegenstand ohne Leerzeichen am Rand und klein (str.lower), Muster aus vote_types in der
       Reihenfolge der Datei mit re.search ohne weitere Optionen.
    2. Nur ohne Entwurf mit eigener Nummer (draft fehlt oder null, draft.number null oder 0):
       Abkürzung des Geschäftstyps, genau verglichen, in einer Liste von
       vote_types_by_business_type (ab Regeln 0.17.0; ältere Regeln haben den Block nicht).
    3. Sonst «detail» (auch Abstimmungen zu einem Entwurf mit Nummer 1 oder höher).
    """
    text = (subject or "").strip().lower()
    for key, pattern in rules.vote_types.items():
        if re.search(pattern, text):
            return key
    if business_type is not None and not has_own_draft(draft_number):
        for key, abbreviations in rules.vote_types_by_business_type.items():
            if business_type in abbreviations:
                return key
    return "detail"


def subject_matches(subject: str | None, patterns: list[str]) -> bool:
    """Kommt eines der Muster im Gegenstand vor? Nach methode.md «Ergebnis einer Abstimmung»:
    `subject` der deutschen Antwort unverändert (Leerzeichen am Rand bleiben, fehlt er, gilt der
    leere Text), re.search mit re.IGNORECASE (gleichwertig zu re.search auf str.lower)."""
    text = subject or ""
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def classify(raw: RawVote, rules: Rules, council: str, groups: list[str]) -> Vote:
    yes, no = raw.tally.get("+", 0), raw.tally.get("-", 0)
    qualified = subject_matches(raw.subject, rules.qualified_patterns)
    required = rules.qualified_yes(council) if qualified else None
    if qualified:
        outcome = "accepted" if yes >= required else "rejected"
    elif yes > no:
        outcome = "accepted"
    elif no > yes:
        outcome = "rejected"
    else:
        outcome = "undetermined"
    vote = Vote(
        raw=raw,
        vote_type=vote_type(raw.subject, rules, raw.business_type, raw.draft_number),
        outcome=outcome,
        qualified=qualified,
        required=required,
        minority_share=min(yes, no) / (yes + no) if yes + no else 0.0,
    )
    for g in groups:
        c = raw.groups.get(g, Counter())
        y, n, a = c.get("+", 0), c.get("-", 0), c.get("=", 0)
        pos, top = group_position(y, n, a, rules.min_share_for_side)
        vote.groups[g] = GroupVote(
            yes=y,
            no=n,
            abstain=a,
            absent=c.get("0", 0) + c.get("E", 0) + c.get("X", 0),
            position=pos,
            top_share=top,
            agreement=agreement_index(y, n, a),
        )
    return vote


# Rechengenauigkeit der Koordinaten und Abstand der zwei grössten Eigenwerte, beide fest in
# methode.md «Achse nachrechnen» (keine Schwellen)
COORD_DIGITS = 9
EIGEN_GAP = 1e-9


def fixed_order(groups, display: list[str] | tuple[str, ...]) -> list[str]:
    """Feste Folge: display.group_order, Codes ausserhalb davon dahinter, nach Code."""
    pos = {g: i for i, g in enumerate(display)}
    return sorted(groups, key=lambda g: (pos.get(g, len(pos)), g))


def classical_mds(agree: np.ndarray) -> tuple[np.ndarray, float] | str:
    """Schritte 3 und 4 von «Achse nachrechnen»: Koordinaten (auf 9 Stellen, −0 als 0) und
    erklärter Anteil, oder der Grund, warum die Achse nicht bestimmbar ist."""
    m = agree.shape[0]
    if m < 2:
        return "weniger als zwei ausgewertete Fraktionen"
    off = ~np.eye(m, dtype=bool)
    if np.isnan(agree[off]).any():
        return "zwei Fraktionen ohne gemeinsame umstrittene Abstimmung mit Position"
    if (agree[off] == 1.0).all():
        return "alle Distanzen 0"
    d2 = (1.0 - agree) ** 2
    np.fill_diagonal(d2, 0.0)
    j = np.eye(m) - np.ones((m, m)) / m
    w, v = np.linalg.eigh(-0.5 * j @ d2 @ j)
    if w[-1] - w[-2] <= EIGEN_GAP * w[-1]:
        return "die zwei grössten Eigenwerte sind gleich"
    # «+ 0.0» macht aus −0 eine 0
    x = np.array([round(float(c), COORD_DIGITS) + 0.0 for c in v[:, -1] * np.sqrt(w[-1])])
    return x, float(w[-1] / w[w > 0].sum())


@dataclass
class Basis:
    """Achse, Zentrum, Sitze und Fraktionen eines Ausschnitts (Session oder Legislatur)."""

    id: str
    council: str
    groups: list[str]  # in Achsenreihenfolge, links zuerst
    excluded: dict[str, int]
    coords: dict[str, float]
    explained: float
    seats: dict[str, int]
    center: str | None  # None ohne Fraktion
    center_ambiguous: bool
    side: dict[str, str]
    center_bootstrap: dict[str, float]
    order_stability: dict[str, float]
    broad_blocks: dict[str, list[str]]
    broad_mid: float
    # Grund, warum die Achse nicht bestimmbar ist (methode.md «Nicht bestimmbar»): Dann gibt es
    # keinen Bericht, und die Koordinaten oben sind alle 0
    undetermined: str | None = None


def _positions_matrix(votes: list[Vote], groups: list[str]) -> np.ndarray:
    rows = [[CODE[v.groups[g].position] for g in groups] for v in votes]
    # Auch ohne Abstimmung zweidimensional (0 × Fraktionen), sonst bricht die Matrix ab
    return np.array(rows, dtype=np.int8).reshape(len(votes), len(groups))


def _agreement_from(pos: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    valid = (pos[:, :, None] != 0) & (pos[:, None, :] != 0)
    same = valid & (pos[:, :, None] == pos[:, None, :])
    w = np.ones(pos.shape[0]) if weights is None else weights
    tot = np.tensordot(w, valid, axes=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.tensordot(w, same, axes=1) / tot


def _oriented(x: np.ndarray, groups: list[str], positive: str) -> np.ndarray:
    """Schritt 5. groups: feste Folge. Liegt axis.positive_group nicht bei 0, wird sie positiv;
    sonst wird die erste Fraktion mit einer Koordinate ungleich 0 negativ."""
    at = x[groups.index(positive)] if positive in groups else 0.0
    if at == 0:
        first = next((c for c in x if c != 0), 0.0)
        flip = first > 0
    else:
        flip = at < 0
    return -x + 0.0 if flip else x


def _median_group(order: list[str], seats: dict[str, int]) -> tuple[str | None, bool]:
    """Schritt 7, dazu ob die Summe genau die Hälfte trifft."""
    if not order:
        return None, False  # keine Fraktion, kein Zentrum
    total = sum(seats[g] for g in order)
    acc = 0
    for g in order:
        acc += seats[g]
        if acc * 2 >= total:
            return g, acc * 2 == total
    return order[-1], False


def _axis(
    pos: np.ndarray, groups: list[str], positive: str, weights: np.ndarray | None = None
) -> tuple[dict[str, float], float] | str:
    """Schritte 2 bis 5 für eine Grundlage oder eine Stichprobe (weights = Ziehungen)."""
    if not len(pos):
        return "keine umstrittene Abstimmung"
    got = classical_mds(_agreement_from(pos, weights))
    if isinstance(got, str):
        return got
    x = _oriented(got[0], groups, positive)
    return dict(zip(groups, (float(c) for c in x), strict=True)), got[1]


def _bootstrap(
    votes: list[Vote], groups: list[str], pairs: list[tuple[str, str]], seats: dict, rules: Rules
) -> tuple[dict[str, float], dict[str, float]]:
    """centerBootstrap und orderStability nach methode.md «Bootstrap», ungerundet.

    votes: umstrittene Abstimmungen, groups: feste Folge, pairs: Nachbarn der Reihenfolge."""
    took_part = [
        v
        for v in sorted(votes, key=lambda v: int(v.id))
        if any(g.yes + g.no + g.abstain for g in v.groups.values())
    ]
    n, pos = len(took_part), _positions_matrix(took_part, groups)
    center: Counter = Counter()
    before: Counter = Counter()
    usable = 0
    rng = np.random.default_rng(rules.bootstrap_seed)
    for _ in range(rules.bootstrap_samples if n else 0):
        # Auch eine Stichprobe, die danach wegfällt, verbraucht ihre Zufallszahlen
        drawn = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(float)
        got = _axis(pos, groups, rules.positive_group, drawn)
        if isinstance(got, str):
            continue
        usable += 1
        cs = got[0]
        center[_median_group(sorted(groups, key=cs.__getitem__), seats)[0]] += 1
        for a, b in pairs:
            before[a, b] += cs[a] < cs[b]
    if not usable:
        return {}, {}
    return (
        {g: center[g] / usable for g in sorted(center)},
        {f"{a}<{b}": before[a, b] / usable for a, b in pairs},
    )


def vote_order(r: RawVote) -> tuple[str, int]:
    """Ordnung der Abstimmungen eines Rats (methode.md): `start`, dann `id` als Zahl."""
    return (r.start, int(r.id))


def seats_at_last_vote(seats_from: list[RawVote], order: list[str]) -> dict[str, int]:
    """Sitze = Fraktionsmitglieder in der letzten Abstimmung (Einzelstimmen pro Fraktion).

    Letzte Abstimmung: grösstes `start`, bei gleichem Beginn die grösste `id` als Zahl.
    Nicht verschiedene Mitglieder über eine Session zählen: Bei einer Nachfolge mitten in der
    Session (7.12.2026 in der FDP-Fraktion des Nationalrats) kämen sonst beide hinzu, bei einem
    Fraktionswechsel zählte die Person in zwei Fraktionen. Ohne Abstimmung (Session ohne
    Abstimmungen) hat keine Fraktion einen Sitz.
    """
    if not seats_from:
        return dict.fromkeys(order, 0)
    last = max(seats_from, key=vote_order)
    return {g: sum(last.groups.get(g, Counter()).values()) for g in order}


def group_members(members_from: list[RawVote]) -> dict[str, int]:
    """Verschiedene Mitglieder pro Fraktion in den Einzelstimmen (ohne Fraktionslose).

    Grundlage ist die letzte Session der Achsengrundlage, nicht die ganze Legislatur: Sonst
    kämen Nachfolgerinnen und Nachfolger zu den Ausgeschiedenen hinzu (methode.md, Daten).
    Fraktionen ohne Einzelstimme in dieser Session fehlen ganz, auch in `excludedGroups`.
    """
    members: dict[str, set[int]] = {}
    for r in members_from:
        for g, ids in r.members.items():
            if g is not None:
                members.setdefault(g, set()).update(ids)
    return {g: len(ids) for g, ids in members.items()}


def build_basis(
    basis_id: str, council: str, raws: list[RawVote], rules: Rules, seats_from: list[RawVote]
) -> tuple[Basis, list[Vote]]:
    """Achsengrundlage. raws: alle Abstimmungen der Grundlage (Achse, Zentrum); seats_from:
    die Abstimmungen ihrer letzten Session (Mindestgrösse der Fraktionen und Sitze)."""
    members = group_members(seats_from)
    min_members = rules.min_members(council)
    # Schritt 1: feste Folge, sie entscheidet bei gleich liegenden Fraktionen
    eligible = fixed_order((g for g, n in members.items() if n >= min_members), rules.group_order)
    excluded = {g: n for g, n in members.items() if n < min_members}

    votes = [classify(r, rules, council, eligible) for r in raws]
    counted = [v for v in votes if v.filter_reason(rules.min_minority_share) is None]
    got = _axis(_positions_matrix(counted, eligible), eligible, rules.positive_group)
    undetermined = got if isinstance(got, str) else None
    coords, explained = (dict.fromkeys(eligible, 0.0), 0.0) if undetermined else got
    order = sorted(eligible, key=coords.__getitem__)  # stabil: gleich liegende in fester Folge

    seats = seats_at_last_vote(seats_from, order)
    center, ambiguous = _median_group(order, seats)
    side = {
        g: "center"
        if coords[g] == coords[center]
        else ("left" if coords[g] < coords[center] else "right")
        for g in order
    }

    total = sum(seats.values()) or 1
    mid = sum(coords[g] * seats[g] for g in order) / total
    span = max(coords.values()) - min(coords.values()) if coords else 0.0
    blocks = {
        f"{s:.2f}": sorted(g for g in order if abs(coords[g] - mid) <= s * span)
        for s in rules.broad_center_shares
    }

    pairs = list(zip(order, order[1:], strict=False))
    center_bs, stability = (
        ({}, {}) if undetermined else _bootstrap(counted, eligible, pairs, seats, rules)
    )
    basis = Basis(
        id=basis_id,
        council=council,
        groups=order,
        excluded=excluded,
        coords=coords,
        explained=explained,
        seats=seats,
        center=center,
        center_ambiguous=ambiguous,
        side=side,
        center_bootstrap=center_bs,
        order_stability=stability,
        broad_blocks=blocks,
        broad_mid=mid,
        undetermined=undetermined,
    )
    return basis, votes


def _winners(vote: Vote, groups: list[str], min_share: float | None = None) -> list[str]:
    return [g for g in groups if vote.in_majority(g, min_share) is True]


def is_cross(winners: list[str], basis: Basis, definition: str = "main") -> bool:
    side = basis.side
    left = any(side[g] == "left" for g in winners)
    right = any(side[g] == "right" for g in winners)
    # z der Methode: jede Fraktion mit side center, nicht nur centerGroup
    has_center = any(side[g] == "center" for g in winners)
    if definition == "main":
        return left and right
    if definition == "center_both_sides":
        return (left or has_center) and (right or has_center)
    if definition == "center_counts_left":
        return (left or has_center) and right
    if definition == "center_counts_right":
        return left and (right or has_center)
    if definition.startswith("broad_"):
        block = set(basis.broad_blocks[definition.removeprefix("broad_")])
        outside = [g for g in winners if g not in block]
        return any(basis.coords[g] < basis.broad_mid for g in outside) and any(
            basis.coords[g] > basis.broad_mid for g in outside
        )
    raise ValueError(definition)


def _definitions(basis: Basis) -> list[str]:
    return ["center_both_sides", "center_counts_left", "center_counts_right"] + [
        f"broad_{k}" for k in basis.broad_blocks
    ]


def _share(count: int, of: int, minimum: int, below: bool) -> float | None:
    if below or of < minimum or of == 0:
        return None
    return count / of


def last_with_ballots(sessions: list[tuple[str, list[RawVote]]]) -> list[RawVote]:
    """Abstimmungen der letzten Session (nach Beginn) mit Einzelstimmen: daraus kommen Sitze und
    Mindestgrösse der Fraktionen. Spätere ohne Abstimmungen oder ohne Einzelstimmen zählen
    nicht (methode.md «Ausschnitte»)."""
    usable = [(start, votes) for start, votes in sessions if any(v.members for v in votes)]
    return max(usable, key=lambda s: s[0])[1] if usable else []


def expected_report(
    scope_votes: list[Vote], basis: Basis, rules: Rules, compact: bool = False
) -> dict:
    """Kennzahlen eines Ausschnitts in der Form des Exports."""
    groups = basis.groups
    minimum = rules.min_counted_votes
    main = rules.min_minority_share
    scope_votes = sorted(scope_votes, key=lambda v: vote_order(v.raw))
    counted = [v for v in scope_votes if v.filter_reason(main) is None]
    below = len(counted) < minimum
    winners = {v.id: _winners(v, groups) for v in scope_votes}
    cross = {v.id: is_cross(winners[v.id], basis) for v in counted}
    n_cross = sum(cross.values())

    def share(count: int, of: int) -> float | None:
        return _share(count, of, minimum, below)

    report: dict = {
        "totals": {
            "votes": len(scope_votes),
            "counted": len(counted),
            "filtered": len(scope_votes) - len(counted),
        },
        "minVotes": minimum,
        "belowMinimum": below,
        "coalitionTypes": [
            {"type": "cross_camp", "count": n_cross, "share": share(n_cross, len(counted))},
            {
                "type": "one_camp",
                "count": len(counted) - n_cross,
                "share": share(len(counted) - n_cross, len(counted)),
            },
        ],
    }
    alt = {}
    for d in _definitions(basis) if counted else []:  # ohne gezählte: leeres Objekt
        c = sum(is_cross(winners[v.id], basis, d) for v in counted)
        alt[d] = {"count": c, "share": share(c, len(counted))}
    report["alternativeDefinitions"] = alt
    report["broadCenterBlocks"] = basis.broad_blocks

    by_type: dict[str, dict] = {}
    for v in counted:
        e = by_type.setdefault(v.vote_type, {"votes": 0, "cross": 0})
        e["votes"] += 1
        e["cross"] += cross[v.id]
    for e in by_type.values():
        e["share"] = share(e["cross"], e["votes"])
    report["byVoteType"] = by_type

    per_business: dict[int, list[bool]] = {}
    for v in counted:
        if v.raw.business_id is not None:
            per_business.setdefault(v.raw.business_id, []).append(cross[v.id])
    report["perBusinessEqual"] = (
        None
        if not counted
        else {
            "businesses": len(per_business),
            "votesWithoutBusiness": sum(v.raw.business_id is None for v in counted),
            "share": None
            if below or not per_business
            else sum(sum(x) / len(x) for x in per_business.values()) / len(per_business),
        }
    )

    sens = {}
    for t in rules.sensitivity_shares:
        kept = [v for v in scope_votes if v.filter_reason(t) is None]
        entry: dict = {"votes": len(kept)}
        sens[f"{t:.2f}"] = entry
        if not kept:
            continue  # nur {votes: 0}, in jedem Ausschnitt (methode.md «Leere Ausschnitte»)
        c = sum(is_cross(winners[v.id], basis) for v in kept)
        entry["main"] = {"count": c, "share": _share(c, len(kept), minimum, below)}
        for d in _definitions(basis):
            c = sum(is_cross(winners[v.id], basis, d) for v in kept)
            entry[d] = {"count": c, "share": _share(c, len(kept), minimum, below)}
    report["sensitivity"] = sens

    side_sens = {}
    for s in rules.side_share_sensitivity:
        c = sum(is_cross(_winners(v, groups, s), basis) for v in counted)
        side_sens[f"{s:.2f}"] = {
            "votes": len(counted),
            "main": {"count": c, "share": share(c, len(counted))},
        }
    report["sideShareSensitivity"] = side_sens

    coalitions: dict[tuple, dict] = {}
    constellations: dict[str, tuple] = {}
    for v in counted:
        maj = winners[v.id]
        mino = [g for g in groups if v.in_majority(g) is False]
        split = [g for g in groups if v.in_majority(g) is None]
        key = (tuple(maj), tuple(mino), tuple(split))
        constellations[v.id] = key
        e = coalitions.setdefault(
            key,
            {
                "majority": maj,
                "minority": mino,
                "split": split,
                "type": "cross_camp" if cross[v.id] else "one_camp",
                "count": 0,
                "voteIds": [],
            },
        )
        e["count"] += 1
        e["voteIds"].append(v.id)
    for e in coalitions.values():
        e["share"] = share(e["count"], len(counted))
    report["coalitions"] = sorted(coalitions.values(), key=lambda e: -e["count"])

    matrix = []
    for a, b in combinations(groups, 2):
        both = [
            v for v in counted if v.groups[a].position != SPLIT and v.groups[b].position != SPLIT
        ]
        same = sum(v.groups[a].position == v.groups[b].position for v in both)
        matrix.append({"a": a, "b": b, "share": share(same, len(both)), "n": len(both)})
    report["agreementMatrix"] = matrix

    cohesion = []
    for g in groups:
        values = [v.groups[g].agreement for v in counted]
        present = [x for x in values if x is not None]
        entry = {"group": g, "median": statistics.median(present) if present else None}
        if not compact:
            entry["values"] = values
        cohesion.append(entry)
    report["cohesion"] = cohesion

    report["majorityShare"] = [
        {
            "group": g,
            "count": sum(v.in_majority(g) is True for v in counted),
            "share": share(sum(v.in_majority(g) is True for v in counted), len(counted)),
            "of": len(counted),
        }
        for g in groups
    ]

    unity = []
    for g in groups:
        u = Counter()
        for v in counted:
            gv = v.groups[g]
            present = gv.yes + gv.no + gv.abstain
            if present == 0:
                u["notPresent"] += 1
            elif gv.position == SPLIT:
                u["split"] += 1
            elif max(gv.yes, gv.no, gv.abstain) == present:
                u["unanimous"] += 1
            else:
                u["deviations"] += 1
        unity.append(
            {
                "group": g,
                "unanimous": u["unanimous"],
                "deviations": u["deviations"],
                "split": u["split"],
                "notPresent": u["notPresent"],
                "of": len(counted),
            }
        )
    report["unity"] = unity

    report["exampleVote"] = _example_vote(counted, winners, rules, constellations)
    report["groupCombinations"] = [
        {
            "groups": list(combo),
            "seats": sum(basis.seats[g] for g in combo),
            "together": sum(all(g in winners[v.id] for g in combo) for v in counted),
        }
        for k in range(2, len(groups) + 1)
        for combo in combinations(groups, k)
    ]

    report["votes"] = [_vote_entry(v, basis, rules, winners[v.id], compact) for v in scope_votes]
    if not compact:
        days = sorted({v.raw.day for v in scope_votes})
        report["sittingDays"] = days
        for entry, v in zip(report["votes"], scope_votes, strict=True):
            entry["sittingDay"] = days.index(v.raw.day) + 1
    return report


def example_count_by(rules: Rules) -> str:
    """Wonach die Beispielabstimmung zählt (rules.yaml example_vote.count_by).

    majority: nur die Fraktionen bei der Mehrheit (Standard, bis Regeln 0.9.1).
    constellation: Mehrheit, Minderheit und ohne Seite, gleich gezählt wie coalitions.
    """
    return str((rules.example_vote or {}).get("count_by") or "majority")


def _break_tie(tops: list[tuple], latest: dict[tuple, str], tie_break: str | None) -> tuple | None:
    """Gleich häufige Konstellationen nach rules.yaml example_vote.tie_break ordnen.

    latest_vote: die mit der jüngsten Abstimmung. Ohne Regel (vor 0.9.1) oder bei
    unbekanntem Wert: None, der Vergleich meldet dann eine Warnung.
    """
    if tie_break != "latest_vote":
        return None
    newest = max(latest[k] for k in tops)
    best = [k for k in tops if latest[k] == newest]
    return best[0] if len(best) == 1 else None


def _example_vote(
    counted: list[Vote],
    winners: dict[str, list[str]],
    rules: Rules,
    constellations: dict[str, tuple] | None = None,
) -> dict | None:
    rule = rules.example_vote
    if rule is None:
        return None
    by = example_count_by(rules)
    if by not in ("majority", "constellation"):
        raise ValueError(f"example_vote.count_by unbekannt: {by}")

    def key(v: Vote) -> tuple:
        if by == "constellation" and constellations is not None:
            return constellations[v.id]
        return (tuple(winners[v.id]),)

    eligible = [v for v in counted if winners[v.id]]
    freq = Counter(key(v) for v in eligible)
    if not freq:
        return None
    latest: dict[tuple, str] = {}
    for v in eligible:
        latest[key(v)] = max(latest.get(key(v), v.raw.start), v.raw.start)
    top_count = max(freq.values())
    tops = [k for k, n in freq.items() if n == top_count]
    best = _break_tie(tops, latest, rule.get("tie_break")) if len(tops) > 1 else tops[0]
    if best is None:
        # Gleich häufig, und die Regel legt keine Reihenfolge fest (DI-B6).
        return {"ambiguous": [list(t[0]) for t in tops], "count": top_count}
    matching = sorted((v for v in eligible if key(v) == best), key=lambda v: vote_order(v.raw))
    preferred = [v for v in matching if v.vote_type in rule.get("vote_types", [])]
    fallback = not preferred
    if fallback and not rule.get("fallback_any_type"):
        return None
    chosen = (preferred or matching)[-1]
    out = {
        "voteId": chosen.id,
        "sessionId": None,  # wird beim Vergleich gesetzt
        "majority": list(best[0]),
        "count": top_count,
        "fallback": fallback,
        # andere, gleich häufige Mehrheiten (Export ab Regeln 0.9.1)
        "tiedWith": [list(k[0]) for k in sorted(k for k in tops if k != best)],
    }
    if by == "constellation":
        # ab 0.9.2: ganze Konstellationen, die mit der jüngsten Abstimmung zuerst
        out["minority"] = list(best[1])
        out["split"] = list(best[2])
        others = sorted((k for k in tops if k != best), key=lambda k: latest[k], reverse=True)
        out["tiedWith"] = [
            {"majority": list(k[0]), "minority": list(k[1]), "split": list(k[2])} for k in others
        ]
    return out


def _vote_entry(v: Vote, basis: Basis, rules: Rules, winners: list[str], compact: bool) -> dict:
    reason = v.filter_reason(rules.min_minority_share)
    entry: dict = {
        "id": v.id,
        "businessId": v.raw.business_id,
        "voteType": v.vote_type,
        "filtered": reason is not None,
    }
    if reason:
        entry["filterReason"] = reason
    # Auch nicht gezählte Abstimmungen werden eingeordnet, nur ein offenes Ergebnis nicht.
    cross = v.winner is not None and is_cross(winners, basis)
    entry["coalitionType"] = (
        "undetermined" if v.winner is None else ("cross_camp" if cross else "one_camp")
    )
    if cross:
        because = {
            "left": [g for g in winners if basis.side[g] == "left"],
            "right": [g for g in winners if basis.side[g] == "right"],
        }
        narrow_below = rules.narrow_below
        if narrow_below is not None:
            narrow = [
                g
                for g in because["left"] + because["right"]
                if (v.groups[g].top_share or 1.0) < narrow_below
            ]
            if narrow:
                because["narrow"] = sorted(narrow, key=basis.groups.index)
        entry["crossCampBecause"] = because
    if compact:
        entry["outcome"] = v.outcome
        entry["majority"] = winners
        return entry
    t = v.raw.tally
    entry["result"] = {
        "yes": t.get("+", 0),
        "no": t.get("-", 0),
        "abstain": t.get("=", 0),
        "absent": t.get("0", 0) + t.get("E", 0) + t.get("X", 0),
        "president": t.get("P", 0),
        "outcome": v.outcome,
        "qualifiedMajority": v.qualified,
    }
    if v.required is not None:
        entry["result"]["required"] = v.required
    groups = []
    for g in basis.groups:
        gv = v.groups[g]
        item = {
            "group": g,
            "yes": gv.yes,
            "no": gv.no,
            "abstain": gv.abstain,
            "absent": gv.absent,
            "position": gv.position,
            "agreementIndex": gv.agreement,
            "inMajority": v.in_majority(g),
        }
        if (
            rules.narrow_below is not None
            and gv.position in (YES, NO, ABSTAIN)
            and gv.top_share is not None
            and gv.top_share < rules.narrow_below
        ):
            item["narrow"] = True
        groups.append(item)
    entry["groups"] = groups
    return entry
