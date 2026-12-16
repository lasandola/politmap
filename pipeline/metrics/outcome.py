"""Ergebnis, Abstimmungstyp und Filter pro Abstimmung.

Die Schnittstelle liefert pro Abstimmung nur die Stimmenzahlen (result), kein Feld
«angenommen» oder «abgelehnt». Das Ergebnis wird deshalb regelbasiert bestimmt.
"""

import json
import re

import polars as pl

from ..config import Rules


def _matches(patterns: list[str], *texts: str | None) -> bool:
    joined = " ".join(t for t in texts if t).lower()
    return any(re.search(p, joined) for p in patterns)


def vote_type(
    subject: str | None,
    business_type: str | None,
    rules: Rules,
    draft_number: str | None = None,
) -> str:
    """Typ einer Abstimmung (docs/methode.md, «Keine Gewichte»): zuerst die Muster des
    Gegenstands (`vote_types`, erste passende gilt), dann der Geschäftstyp
    (`vote_types_by_business_type`, Abkürzung genau verglichen), nur wenn die Abstimmung
    keinem Entwurf mit eigener Nummer gilt (Entwurf fehlt oder Nummer 0), sonst «detail»."""
    text = (subject or "").strip().lower()
    for name, pattern in rules.get("vote_types").items():
        if re.search(pattern, text):
            return name
    if draft_number not in (None, "0"):
        return "detail"
    for name, types in rules.get("vote_types_by_business_type").items():
        if business_type is not None and business_type in types:
            return name
    return "detail"


def vote_outcomes(votes: pl.DataFrame, rules: Rules) -> pl.DataFrame:
    """Pro Abstimmung: Stimmen, Ergebnis, Siegerseite, Typ und Filterstatus."""
    patterns = rules.get("outcome", "qualified_patterns")
    quorums = rules.get("outcome", "qualified_majority_yes")
    min_share = rules.get("filter", "min_minority_share")
    rows = []
    for v in votes.iter_rows(named=True):
        result = json.loads(v["result"])
        yes, no, abstain = result.get("+", 0), result.get("-", 0), result.get("=", 0)
        # Nur der Gegenstand: Bedeutungstexte erwähnen die Ausgabenbremse auch, wenn
        # gar nicht über ihre Lösung abgestimmt wird.
        qualified = _matches(patterns, v["subject"])
        if qualified:
            outcome = "accepted" if yes >= quorums[v["council"]] else "rejected"
        elif yes > no:
            outcome = "accepted"
        elif no > yes:
            outcome = "rejected"
        else:
            outcome = "undetermined"
        valid = yes + no
        minority_share = min(yes, no) / valid if valid else 0.0
        vtype = vote_type(v["subject"], v.get("business_type"), rules, v.get("draft_number"))
        rows.append(
            {
                "vote_id": v["vote_id"],
                "yes": yes,
                "no": no,
                "abstain": abstain,
                "qualified": qualified,
                "outcome": outcome,
                "winning_side": {"accepted": "yes", "rejected": "no"}.get(outcome),
                "minority_share": minority_share,
                "contested": outcome != "undetermined" and minority_share >= min_share,
                "vote_type": vtype,
            }
        )
    return pl.DataFrame(rows)
