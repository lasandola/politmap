"""Seite der Mehrheit (Regel majority_side in config/rules.yaml, ab Regeln 0.13.0).

Für jeden Ausschnitt: Wie oft setzte sich die linke, wie oft die rechte Seite durch? Die
Seiten heissen nur nach ihren Fraktionen (keine Etiketten); das Zentrum gehört zu keiner
Seite. Regel in docs/methode.md, Abschnitt «Seite der Mehrheit»:

- Gezählt werden die gezählten Abstimmungen (filtered = false), dieselbe Menge wie
  totals.counted und die Muster.
- Seiten aus groups[].side des Berichts (Achse der axisBasis): links = side «left», rechts =
  side «right». Das Zentrum und ausgeschlossene Fraktionen (nicht in groups) zählen nicht.
- Pro Abstimmung der Sitzanteil jeder Seite bei der Mehrheit: Sitze ihrer Fraktionen in der
  Mehrheit / Sitze aller ihrer Fraktionen (groups[].seats). Grösserer Anteil = diese Seite,
  gleicher Anteil = ausgeglichen. Verglichen wird exakt über Kreuz (keine Rundung).
- Anteile wie die übrigen im Export: 4 Stellen, ROUND_HALF_UP aus dem exakten Bruch, unter
  der Mindestzahl (belowMinimum) null.

Arbeitet auf dem fertigen Bericht (dict), Abstimmungen voll (groups[].inMajority) oder
kompakt (majority), damit dieselbe Rechnung auf jedem Export läuft.
"""

from __future__ import annotations

from ..config import Rules
from .patterns import _ordered, _share

BASES = ("seat_share",)
TIES = ("even",)


def _majority_of(vote: dict) -> set[str]:
    if "majority" in vote:
        return set(vote["majority"])
    return {gi["group"] for gi in vote.get("groups") or [] if gi.get("inMajority") is True}


def vote_side(majority: set[str], left: dict[str, int], right: dict[str, int]) -> str:
    """«left», «right» oder «even» für eine Abstimmung. left/right: Code → Sitze."""
    total_left, total_right = sum(left.values()), sum(right.values())
    won_left = sum(n for g, n in left.items() if g in majority)
    won_right = sum(n for g, n in right.items() if g in majority)
    # won_left / total_left gegen won_right / total_right, über Kreuz in ganzen Zahlen
    a, b = won_left * total_right, won_right * total_left
    return "left" if a > b else ("right" if b > a else "even")


def majority_side(report: dict, rules: Rules) -> dict | None:
    """Feld majoritySide eines Berichts, None wenn eine Seite keine Fraktion mit Sitzen hat."""
    cfg = rules.get("majority_side")
    if cfg.get("basis") not in BASES:
        raise ValueError(f"majority_side.basis nicht unterstützt: {cfg.get('basis')}")
    if cfg.get("tie") not in TIES:
        raise ValueError(f"majority_side.tie nicht unterstützt: {cfg.get('tie')}")
    order = report.get("displayOrder") or []
    groups = report.get("groups") or []
    left = {g["code"]: g["seats"] for g in groups if g.get("side") == "left"}
    right = {g["code"]: g["seats"] for g in groups if g.get("side") == "right"}
    if not sum(left.values()) or not sum(right.values()):
        return None
    counts = {"left": 0, "right": 0, "even": 0}
    for vote in report.get("votes") or []:
        if not vote["filtered"]:
            counts[vote_side(_majority_of(vote), left, right)] += 1
    counted = report["totals"]["counted"]
    if sum(counts.values()) != counted:
        raise ValueError(
            f"{report.get('id')}: {sum(counts.values())} gezählte Abstimmungen, "
            f"totals.counted = {counted}"
        )
    below = bool(report.get("belowMinimum"))

    def item(key: str, members: dict[str, int] | None = None) -> dict:
        share = None if below else _share(counts[key], counted)
        out = {"groups": _ordered(members, order)} if members is not None else {}
        return out | {"count": counts[key], "share": share}

    return {
        "counted": counted,
        "left": item("left", left),
        "right": item("right", right),
        "even": item("even"),
    }
