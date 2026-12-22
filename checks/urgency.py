"""Dringlichkeit in beiden Räten (P4, Warnung, config/checks.yaml urgency_hint ab 1.4.0).

Hat ein Geschäft in einem Rat eine Abstimmung, die das qualifizierte Mehr verlangt (Muster aus
`outcome.qualified_patterns`, docs/methode.md «Ergebnis einer Abstimmung») und deren Gegenstand
auf Dringlichkeit hinweist (`urgency_hint.patterns`), und im anderen Rat in derselben Legislatur
Abstimmungen, aber keine solche, ist das eine Warnung: Vermutlich hat die Dringlichkeitsklausel
im anderen Rat einen Wortlaut, den die Muster nicht erkennen (so SR 10530 zu 25.062 vor Regeln
0.18.0). Ändert keine Zahl und sperrt nichts.

Grundlage sind die Sessionsberichte (Art `session`) im Lauf: `council`, `legislature`, je
Abstimmung `businessId` und `subject.de` (der Gegenstand der deutschen Antwort, unverändert; P2
gleicht ihn mit Rohdaten ab). Das qualifizierte Mehr rechnet die Prüfung selbst aus den
Regeln, nicht aus `qualifiedMajority` des Exports. Nur im vollen Lauf: Mit einzelnen Sessionen
fehlen die Abstimmungen anderer Sessionen.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .config import Rules, rules_from_export
from .findings import Findings
from .recompute import subject_matches


@dataclass
class _Side:
    votes: int = 0
    urgent: list[str] = field(default_factory=list)


def _subject(v: dict) -> str | None:
    """Gegenstand der deutschen Antwort: subject.de, in älteren Exporten ein Text."""
    s = v.get("subject")
    return s.get("de") if isinstance(s, dict) else s


def _number(v: dict, report: dict, bid: object) -> object:
    number = (v.get("business") or {}).get("number")
    if number is None:
        number = ((report.get("businesses") or {}).get(str(bid)) or {}).get("number")
    return number


def check_urgency(
    reports: dict[str, dict],
    rules: Rules | None,
    patterns: list[str],
    findings: Findings,
) -> int:
    """Warnung urgency_other_council pro Geschäft, Legislatur und Rat ohne erkannte
    Dringlichkeit. rules None: Regeln aus jedem Export (--rules-from-export). Gibt die Anzahl
    der Befunde zurück."""
    if not patterns:
        return 0
    sides: dict[tuple[int, int], dict[str, _Side]] = defaultdict(dict)
    numbers: dict[tuple[int, int], object] = {}
    for _rid, rep in sorted(reports.items()):
        if rep.get("kind") != "session":
            continue
        council, leg = rep.get("council"), rep.get("legislature")
        if not isinstance(council, str) or not isinstance(leg, int):
            continue
        qualified = (rules or rules_from_export(rep)).qualified_patterns
        for v in rep.get("votes") or []:
            bid = v.get("businessId")
            if not isinstance(bid, int):
                continue
            key = (leg, bid)
            side = sides[key].setdefault(council, _Side())
            side.votes += 1
            if numbers.get(key) is None:
                numbers[key] = _number(v, rep, bid)
            subject = _subject(v)
            if subject_matches(subject, qualified) and subject_matches(subject, patterns):
                side.urgent.append(str(v.get("id")))
    count = 0
    for (leg, bid), by_council in sorted(sides.items()):
        found = sorted(c for c, s in by_council.items() if s.urgent)
        if not found:
            continue
        for other in sorted(c for c, s in by_council.items() if s.votes and not s.urgent):
            seen = "; ".join(f"{c} {', '.join(by_council[c].urgent)}" for c in found)
            findings.warning(
                "P4",
                "urgency_other_council",
                f"Geschäft {numbers.get((leg, bid)) or bid} Legislatur {leg} {'/'.join(found)}"
                f" und {other}",
                f"Dringlichkeit mit qualifiziertem Mehr nur in {', '.join(found)} erkannt "
                f"(Abstimmung {seen}), in {other} nicht: Wortlaut der Dringlichkeitsklausel "
                f"in {other} von Hand prüfen",
                expected=f"Abstimmung zur Dringlichkeit mit qualifiziertem Mehr auch in {other}",
                actual=f"{other}: keine unter {by_council[other].votes} Abstimmungen",
            )
            count += 1
    return count
