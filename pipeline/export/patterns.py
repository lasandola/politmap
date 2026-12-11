"""Muster und Massstab (Vision, Entscheide 7.12.2026, A30 bis A41).

Ein Muster ist die Menge der Fraktionen in der Mehrheit einer gezählten Abstimmung, egal ob
die übrigen dagegen, gespalten oder abwesend waren («nicht in der Mehrheit»). Die k
häufigsten Muster bestimmt die Legislatur (axisBasis); jeder Export zählt dieselben Muster
nach. Der Massstab zeigt für jede Kernzahl das Band abgeschlossener Sessionen. Alles nur
strukturiert: Sätze baut die Website aus Vorlagen.

Arbeitet auf fertigen Berichten (dict), damit Sessionen ihre Legislatur und ihre
Nachbarsessionen kennen. Schwellen aus config/rules.yaml (patterns, scale). Jede Wahl bei
Gleichstand, Rundung und Grenze ist eindeutig, damit checks/ genau nachrechnen kann:

- Rang der Muster: Schlüssel (-count, sortierte Indizes der Fraktionen in
  display.group_order), Fraktionen ausserhalb der Folge hinten (nach Kürzel).
- Anteile im Export auf 4 Stellen. Band und Einordnung auf scale.digits Stellen, exakt aus
  dem Bruch mit ROUND_HALF_UP (wie die Seite sie zeigt), Grenzen eingeschlossen.
- «knapp dahinter»: (count1 - count2) <= close_within * counted, exakt als Bruch.
- headline.coverage: count1 + count2 und Anteil an totals.counted (4 Stellen), nur first
  und second, auch bei tiedWith.
"""

from __future__ import annotations

from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from ..config import Rules

DIGITS = 4


def majority_counts(report: dict) -> Counter[frozenset[str]]:
    """Gezählte Abstimmungen pro Mehrheitsmenge (aus coalitions, Summe = totals.counted)."""
    counts: Counter[frozenset[str]] = Counter()
    for c in report.get("coalitions") or []:
        counts[frozenset(c["majority"])] += c["count"]
    return counts


def _rank(groups, order: list[str]) -> tuple:
    pos = {g: i for i, g in enumerate(order)}
    return tuple(sorted((pos.get(g, len(order)), "" if g in pos else g) for g in groups))


def _ordered(groups, order: list[str]) -> list[str]:
    pos = {g: i for i, g in enumerate(order)}
    return sorted(groups, key=lambda g: (pos.get(g, len(order)), g))


def pattern_types(report: dict) -> dict[frozenset[str], str]:
    """Art jeder Mehrheitsmenge (cross_camp, one_camp) aus coalitions. Sie hängt nur von
    der Mehrheit und der Achse ab, ist also innerhalb einer Legislatur fest."""
    return {frozenset(c["majority"]): c["type"] for c in report.get("coalitions") or []}


def top_patterns(report: dict, k: int) -> list[frozenset[str]]:
    """Höchstens k häufigste Mehrheitsmengen, bei Gleichstand in der festen Fraktionsfolge."""
    order = report.get("displayOrder") or []
    counts = majority_counts(report)
    ranked = sorted(counts, key=lambda m: (-counts[m], _rank(m, order)))
    return ranked[:k]


def _round(x: Fraction, digits: int) -> float:
    q = Decimal(1).scaleb(-digits)
    return float((Decimal(x.numerator) / Decimal(x.denominator)).quantize(q, ROUND_HALF_UP))


def _share(count: int, counted: int) -> float | None:
    return _round(Fraction(count, counted), DIGITS) if counted else None


def values(report: dict, patterns: list[frozenset[str]]) -> dict:
    """Zahlen eines Berichts für Band und Verlauf (Anteile als exakte Brüche)."""
    counted = report["totals"]["counted"]
    counts = majority_counts(report)
    cross = next((c["count"] for c in report["coalitionTypes"] if c["type"] == "cross_camp"), 0)
    per_pattern = [counts.get(p, 0) for p in patterns]
    covered = sum(per_pattern)

    def frac(n: int) -> Fraction | None:
        return Fraction(n, counted) if counted else None

    return {
        "id": report["id"],
        "status": report.get("status"),
        "sessionType": report.get("sessionType"),
        "start": report.get("start"),
        "end": report.get("end"),
        "counted": counted,
        "belowMinimum": bool(report.get("belowMinimum")),
        "crossCamp": cross,
        "patterns": per_pattern,
        "coverage": covered,
        "exact": {
            "crossCamp": frac(cross),
            "patterns": [frac(n) for n in per_pattern],
            "coverage": frac(covered),
        },
    }


def scale_pool(
    own: list[dict], previous: list[dict], current: dict, rules: Rules, span: bool = False
) -> tuple[list[dict], str] | None:
    """Sessionen für das Band: abgeschlossen, über der Mindestzahl, nicht die eigene, nur die
    Sessionsarten aus scale.session_types und (scale.only_earlier) nur vor dieser Session zu
    Ende gegangene. Reichen sie nicht (scale.min_sessions), die Vorlegislatur.

    span: Spannweite aller abgeschlossenen Sessionen (Legislaturexport), ohne Einordnung.
    """
    # Im Export steht sessionType als Text, in rules.yaml als Zahl
    types = {str(t) for t in rules.get("scale", "session_types") or []}
    only_earlier = rules.get("scale", "only_earlier")

    def eligible(pool: list[dict]) -> list[dict]:
        out = [
            v
            for v in pool
            if v["id"] != current["id"]
            and v["status"] == "final"
            and not v["belowMinimum"]
            and (not types or str(v["sessionType"]) in types)
            and (span or not only_earlier or str(v["end"]) < str(current["start"]))
        ]
        return sorted(out, key=lambda v: str(v["start"]))

    need = rules.get("scale", "min_sessions")
    if len(mine := eligible(own)) >= need:
        return mine, "legislature"
    if span:
        return None
    if len(prev := eligible(previous)) >= need:
        return prev, "previous_legislature"
    return None


def _band(
    value: Fraction | None, pool, pick, digits: int, provisional: bool, span: bool = False
) -> dict | None:
    if value is None or pool is None:
        return None
    sessions, basis = pool
    xs = sorted(pick(v) for v in sessions)
    n = len(xs)
    mid = xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
    lo, hi, shown = _round(xs[0], digits), _round(xs[-1], digits), _round(value, digits)
    position = "above" if shown > hi else "below" if shown < lo else "within"
    return {
        "value": shown,
        "min": lo,
        "max": hi,
        "median": _round(mid, digits),
        "sessions": [v["id"] for v in sessions],
        "basis": basis,
        # Laufende Session nur mit scale.position_while_provisional (Supervision BR3);
        # Spannweite der Legislatur ohne Einordnung
        "position": None if provisional or span else position,
    }


def top_business(report: dict) -> dict | None:
    """Geschäft mit den meisten gezählten Abstimmungen (Gleichstand: kleinste ID zuerst)."""
    counts = Counter(
        v["businessId"]
        for v in report.get("votes") or []
        if not v.get("filtered") and v.get("businessId") is not None
    )
    if not counts:
        return None
    best = max(counts.values())
    tied = sorted(b for b, n in counts.items() if n == best)
    return {"businessId": tied[0], "counted": best, "tiedWith": tied[1:]}


def add_patterns(
    report: dict,
    patterns: list[frozenset[str]],
    basis: str,
    rules: Rules,
    own_pool: list[dict] | None = None,
    previous_pool: list[dict] | None = None,
    types: dict[frozenset[str], str] | None = None,
    span: bool = False,
) -> dict:
    """Muster, Abdeckung, Massstab, Schlagzeilen-Daten und Geschäft in den Bericht schreiben.

    own_pool/previous_pool: values() der Sessionen dieser und der Vorlegislatur. Ohne Pool
    (Legislatur, Themen, einzelner Lauf) gibt es kein Band. types: Art der Muster aus dem
    Bericht der Basis (fehlt ein Muster in diesem Ausschnitt, kennt er die Art nicht).
    span: Legislaturexport, das Band ist die Spannweite aller abgeschlossenen Sessionen.
    """
    types = {**pattern_types(report), **(types or {})}
    order = report.get("displayOrder") or []
    groups = [g["code"] for g in report.get("groups") or []]
    v = values(report, patterns)
    counted = v["counted"]
    below = v["belowMinimum"]
    digits = rules.get("scale", "digits")
    provisional = report.get("status") != "final" and not rules.get(
        "scale", "position_while_provisional"
    )
    pool = None
    if own_pool is not None and not below and counted:
        pool = scale_pool(own_pool, previous_pool or [], v, rules, span)

    def band(value, pick) -> dict | None:
        return _band(value, pool, pick, digits, provisional, span)

    items = []
    for i, p in enumerate(patterns):
        n = v["patterns"][i]
        items.append(
            {
                "index": i,
                "majority": _ordered(p, order),
                "others": _ordered([g for g in groups if g not in p], order),
                "type": types.get(p),
                "count": n,
                "share": None if below else _share(n, counted),
                "scale": band(v["exact"]["patterns"][i], lambda x, i=i: x["exact"]["patterns"][i]),
            }
        )
    counts = majority_counts(report)
    rest = {m: n for m, n in counts.items() if m not in set(patterns)}
    report["patterns"] = {
        "basis": basis,
        "items": items,
        # maxCount: häufigste übrige Zusammensetzung. Ist sie so häufig wie das erste Muster,
        # darf die Seite nicht «am häufigsten» schreiben (Konzeptprüfung K2).
        "other": {
            "count": sum(rest.values()),
            "combinations": len(rest),
            "maxCount": max(rest.values(), default=0),
        },
        "coverage": {
            "count": v["coverage"],
            "share": None if below else _share(v["coverage"], counted),
            "scale": band(v["exact"]["coverage"], lambda x: x["exact"]["coverage"]),
        },
    }
    report["crossCampScale"] = band(v["exact"]["crossCamp"], lambda x: x["exact"]["crossCamp"])
    report["headline"] = _headline(v["patterns"], counted, below, rules)
    report["topBusiness"] = top_business(report)
    by_vote = {}
    for c in report.get("coalitions") or []:
        m = frozenset(c["majority"])
        idx = patterns.index(m) if m in patterns else None
        for vid in c.get("voteIds") or []:
            by_vote[vid] = idx
    for vote in report.get("votes") or []:
        vote["pattern"] = by_vote.get(vote["id"])
    _per_business_equal(report, len(patterns), rules)
    return report


def _per_business_equal(report: dict, k: int, rules: Rules) -> None:
    """Kontrolle «jedes Geschäft gleich» für Muster und Abdeckung (wie perBusinessEqual):
    pro Geschäft der Anteil seiner gezählten Abstimmungen im Muster, gemittelt über die
    Geschäfte. Unter filter.min_businesses Geschäften nur die Anzahl (Entscheid DI-B2).
    """
    per: dict[int, list[int | None]] = {}
    without = 0
    for vote in report.get("votes") or []:
        if vote.get("filtered"):
            continue
        if vote.get("businessId") is None:
            without += 1
            continue
        per.setdefault(vote["businessId"], []).append(vote.get("pattern"))
    n = len(per)
    enough = n >= rules.get("filter", "min_businesses") and not report.get("belowMinimum")

    def mean(hit) -> float | None:
        if not enough:
            return None
        total = sum(Fraction(sum(1 for p in ps if hit(p)), len(ps)) for ps in per.values())
        return _round(total / n, DIGITS)

    report["patterns"]["perBusinessEqual"] = {
        "businesses": n,
        "votesWithoutBusiness": without,
        "patterns": [mean(lambda p, i=i: p == i) for i in range(k)],
        "coverage": mean(lambda p: p is not None),
    }


def _headline(counts: list[int], counted: int, below: bool, rules: Rules) -> dict | None:
    """Häufigstes und zweithäufigstes Muster dieses Exports (Gleichstand: kleinerer Index).

    Nur Anzahlen, darum auch unter minVotes; dort sind «knapp dahinter» (close) und der
    Anteil in coverage null. coverage: beide Muster zusammen, null ohne zweites Muster.
    """
    ranked = [i for i in sorted(range(len(counts)), key=lambda i: (-counts[i], i)) if counts[i]]
    if not counted or not ranked:
        return None
    first = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    close = None
    if second is not None and not below:
        limit = Fraction(str(rules.get("patterns", "close_within")))
        close = counts[first] - counts[second] <= limit * counted
    # Gleich viele Abstimmungen: die Seite nennt beide gleichrangig (Supervision BS2)
    tie = second is not None and counts[first] == counts[second]
    # Alle weiteren Muster gleichauf mit dem ersten, nach Rang (z. B. 9/9/9), damit die Seite
    # keines weglässt (Supervision, Prüfung 95). Wie topBusiness.tiedWith.
    tied = [i for i in ranked[1:] if counts[i] == counts[first]]
    # Anteil der zwei genannten Muster zusammen (Regeln 0.12.0). Nur first und second, auch
    # bei tiedWith; Anteil wie patterns.coverage erst ab der Mindestzahl.
    coverage = None
    if second is not None:
        both = counts[first] + counts[second]
        coverage = {"count": both, "share": None if below else _share(both, counted)}
    return {
        "first": first,
        "second": second,
        "close": close,
        "tie": tie,
        "tiedWith": tied,
        "coverage": coverage,
    }


def per_session(pool: list[dict]) -> list[dict]:
    """Verlauf für den Legislaturexport: alle Sessionen nach Beginn, Anzahlen und Anteile."""
    out = []
    for v in sorted(pool, key=lambda v: str(v["start"])):
        below = v["belowMinimum"]
        counted = v["counted"]

        def item(n: int, below=below, counted=counted) -> dict:
            return {"count": n, "share": None if below else _share(n, counted)}

        out.append(
            {
                "sessionId": v["id"],
                "status": v["status"],
                "counted": counted,
                "belowMinimum": below,
                "crossCamp": item(v["crossCamp"]),
                "patterns": [item(n) for n in v["patterns"]],
                "coverage": item(v["coverage"]),
            }
        )
    return out


def ranking_change(old: dict | None, new: dict) -> dict | None:
    """Andere Muster oder andere Reihenfolge als im letzten Export (Supervision BR4)."""
    before = [p["majority"] for p in ((old or {}).get("patterns") or {}).get("items", [])]
    after = [p["majority"] for p in (new.get("patterns") or {}).get("items", [])]
    if old is None or not before or before == after:
        return None
    return {"before": before, "after": after}
