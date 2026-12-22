"""Qualifiziertes Mehr (Regeln 0.18.0) und Hinweis zur Dringlichkeit über beide Räte.

Erwartete Werte von Hand nach docs/methode.md «Ergebnis einer Abstimmung» und
config/checks.yaml urgency_hint, nicht aus dem Code. Jede Prüfung mit Mutationsprobe.
"""

from __future__ import annotations

import copy
from collections import Counter

import pytest

from checks.config import Rules, load_rules, urgency_patterns
from checks.findings import Findings, console_line
from checks.raw import RawVote
from checks.recompute import classify, subject_matches
from checks.reference import check_cases, load_cases
from checks.urgency import check_urgency

RULES = load_rules()
SR_10530 = "Abstimmung über die Dringlichkeit (Art. 4)"
NR_33667 = (
    "Entwurf 2 Bundegesetz über die Stromversorgung (Dringliche Überbrückungshilfen für Eisen-, "
    "Stahl-, und Leichtmetallgiessereien von strategischer Bedeutung) Gesamtabstimmung"
)


def _rules_0170() -> Rules:
    """Kopie der Regeln mit den Mustern von 0.17.0 (nur im Speicher, nicht im Repo)."""
    raw = copy.deepcopy(RULES.raw)
    patterns = [
        p for p in raw["outcome"]["qualified_patterns"] if "über die dringlichkeit" not in p
    ]
    raw["outcome"]["qualified_patterns"] = [
        "frein aux d[ée]penses" if p.startswith("f(r?ei") else p for p in patterns
    ]
    raw["version"] = "0.17.0"
    return Rules(raw, "Kopie 0.17.0")


@pytest.mark.parametrize(
    ("subject", "qualified"),
    [
        (SR_10530, True),
        ("  Abstimmung über die Dringlichkeit (Art. 4)", True),  # Rand bleibt, \s* am Anfang
        ("ABSTIMMUNG ÜBER DIE DRINGLICHKEIT", True),  # Gross/Klein egal, auch Ü
        ("Art. 4 Abstimmung über die Dringlichkeit", False),  # nur am Anfang (^)
        ("unter Vorbehalt des Beschlusses über Dringlichkeit", False),
        (NR_33667, False),
        ("Dringlichkeitsklausel", True),
        ("Art. 3 Frein au dépenses", True),
        ("frain aux dépenses", True),
        ("Fein aux dépenses", True),
        ("Vote sur l'ensemble", False),
        (None, False),  # fehlt: leerer Text
        ("", False),
    ],
)
def test_qualified_patterns_0180(subject, qualified):
    assert subject_matches(subject, RULES.qualified_patterns) is qualified


def _raw(subject: str | None, yes: int, no: int) -> RawVote:
    tally = Counter({"+": yes, "-": no})
    return RawVote("1", 0, "2025-06-12T12:52:59", subject, None, None, dict(tally), tally)


def test_classify_sr_10530_quorum():
    """SR 10530: 34 Ja ≥ 24 angenommen; Mutationsprobe 23 Ja abgelehnt (trotz 0 Nein)."""
    v = classify(_raw(SR_10530, 34, 0), RULES, "SR", [])
    assert (v.qualified, v.required, v.outcome) == (True, 24, "accepted")
    v = classify(_raw(SR_10530, 23, 0), RULES, "SR", [])
    assert (v.qualified, v.required, v.outcome) == (True, 24, "rejected")
    # mit den Mustern von 0.17.0 nicht erkannt: einfaches Mehr
    v = classify(_raw(SR_10530, 23, 0), _rules_0170(), "SR", [])
    assert (v.qualified, v.required, v.outcome) == (False, None, "accepted")


def test_reference_cases_r12_r13():
    cases = {c["id"]: c for c in load_cases()["cases"]}
    assert (cases["R12"]["council"], cases["R12"]["vote"], cases["R12"]["subject"]) == (
        "SR",
        "10530",
        SR_10530,
    )
    assert cases["R12"]["expect"]["qualified"] is True
    assert cases["R13"]["subject"] == NR_33667 and cases["R13"]["expect"]["qualified"] is False
    f = Findings()
    check_cases(RULES, f, {})
    assert f.ok, f.errors()
    # Mutationsprobe: mit 0.17.0 ist R12 nicht qualifiziert, der Fall wird rot
    f = Findings()
    check_cases(_rules_0170(), f, {})
    bad = [x.where for x in f.errors() if x.code == "case_rule"]
    assert bad and all(w.startswith("R12 ") for w in bad)


def _vote(vid: str, bid: int, subject: str | None) -> dict:
    return {
        "id": vid,
        "businessId": bid,
        "business": {"number": "25.062"},
        "subject": {"de": subject, "fr": subject, "it": subject},
    }


def _report(council: str, sid: int, votes: list[dict], leg: int = 52) -> dict:
    return {
        "id": f"{council.lower()}-{sid}",
        "kind": "session",
        "council": council,
        "legislature": leg,
        "votes": votes,
    }


def _reports(sr_subject: str, sr_leg: int = 52) -> dict[str, dict]:
    nr = _report("NR", 5209, [_vote("34501", 20250062, "Gesamtabstimmung"),
                              _vote("34513", 20250062, "Dringlichkeitsklausel")])  # fmt: skip
    sr = _report("SR", 5209, [_vote("10484", 20250062, "Gesamtabstimmung"),
                              _vote("10530", 20250062, sr_subject)], sr_leg)  # fmt: skip
    return {r["id"]: r for r in (nr, sr)}


def test_urgency_patterns_from_config():
    patterns = urgency_patterns()
    assert "dringlichkeitsklausel" in patterns and "ausgabenbremse" not in patterns
    # jedes Muster der Dringlichkeit ist ein Muster des qualifizierten Mehrs der Regeln
    assert set(patterns) <= set(RULES.qualified_patterns)


def test_urgency_both_councils_no_warning():
    f = Findings()
    assert check_urgency(_reports(SR_10530), RULES, urgency_patterns(), f) == 0
    assert not f.items


def test_urgency_mutation_rules_0170_warns_for_25062():
    """Mutationsprobe: mit den Mustern von 0.17.0 fehlt SR 10530, der Hinweis kommt."""
    f = Findings()
    assert check_urgency(_reports(SR_10530), _rules_0170(), urgency_patterns(), f) == 1
    (x,) = f.items
    assert (x.severity, x.check, x.code) == ("warning", "P4", "urgency_other_council")
    assert "25.062" in x.where and "NR" in x.where and "SR" in x.where
    assert "34513" in x.message
    assert f.ok  # Warnung, kein Fehler: sperrt nichts
    line = console_line(x)
    assert "(erwartet " in line and ", im Export SR: keine unter 2 Abstimmungen)" in line


def test_urgency_unknown_wording_warns():
    """Anderer Wortlaut im SR (nicht erkannt) ergibt den Hinweis auch mit 0.18.0."""
    f = Findings()
    assert check_urgency(_reports("Art. 4 Dringlichkeit"), RULES, urgency_patterns(), f) == 1


def test_urgency_needs_votes_in_same_legislature():
    f = Findings()
    assert check_urgency(_reports("Art. 4 Dringlichkeit", sr_leg=51), RULES,
                         urgency_patterns(), f) == 0  # fmt: skip
    nr_only = {k: v for k, v in _reports(SR_10530).items() if v["council"] == "NR"}
    assert check_urgency(nr_only, RULES, urgency_patterns(), f) == 0
    assert not f.items


def test_urgency_needs_qualified_detection():
    """Muster der Dringlichkeit allein genügt nicht: die Abstimmung muss nach den Regeln das
    qualifizierte Mehr verlangen (hier eine Regel ohne Muster der Dringlichkeit)."""
    raw = copy.deepcopy(RULES.raw)
    raw["outcome"]["qualified_patterns"] = ["ausgabenbremse"]
    f = Findings()
    assert check_urgency(_reports("Gesamtabstimmung"), Rules(raw, "Kopie"),
                         urgency_patterns(), f) == 0  # fmt: skip
    assert check_urgency(_reports("Gesamtabstimmung"), RULES, [], f) == 0
    assert not f.items


def test_urgency_rules_from_export():
    """rules None (--rules-from-export): Muster aus source.rules jedes Berichts."""
    reports = _reports(SR_10530)
    for rep in reports.values():
        rep["source"] = {"rules": _rules_0170().raw}
    f = Findings()
    assert check_urgency(reports, None, urgency_patterns(), f) == 1
