"""Referenzfälle (REF): Grenzfälle der Regeln an echten Abstimmungen."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml

from .config import Rules
from .findings import Findings
from .raw import NO_GROUP, RawVote
from .recompute import classify

CASES = Path(__file__).resolve().parent / "reference" / "cases.yaml"


def load_cases(path: Path = CASES) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def raw_from_case(case: dict) -> RawVote:
    """Abstimmung aus den Anzahlen des Falls (ohne Einzelstimmen)."""
    result = {k: int(v) for k, v in case["result"].items()}
    vote = RawVote(
        id=str(case["vote"]),
        session_id=0,
        start=case["time"].replace(" ", "T"),
        subject=case.get("subject"),
        business_id=None,
        business_number=case.get("business"),
        result=result,
        tally=Counter({k: v for k, v in result.items() if v}),
        business_type=case.get("business_type"),
        draft_number=case.get("draft_number"),
    )
    for g, counts in (case.get("groups") or {}).items():
        code = None if g == NO_GROUP else g
        vote.groups[code] = Counter({k: int(v) for k, v in counts.items()})
    return vote


def evaluate(case: dict, raw: RawVote, rules: Rules, members: dict[str, int]) -> list[str]:
    """Abweichungen zwischen Regeln (Nachrechnung) und erwartetem Ergebnis, als Text."""
    council = case["council"]
    expect = case["expect"]
    min_members = rules.min_members(council)
    eligible = [g for g in members if g != NO_GROUP and members[g] >= min_members]
    v = classify(raw, rules, council, eligible)
    problems = []

    def check(name: str, want: object, got: object) -> None:
        if want != got:
            problems.append(f"{name}: erwartet {want!r}, gerechnet {got!r}")

    check("outcome", expect["outcome"], v.outcome)
    if "qualified" in expect:
        check("qualified", expect["qualified"], v.qualified)
    if "required" in expect:
        check("required", expect["required"], v.required)
    if "vote_type" in expect:
        check("vote_type", expect["vote_type"], v.vote_type)
    if "filter" in expect:
        check("filter", expect["filter"], v.filter_reason(rules.min_minority_share))
    for g, pos in (expect.get("positions") or {}).items():
        check(f"position {g}", pos, v.groups[g].position if g in v.groups else None)
    for g in expect.get("narrow") or []:
        gv = v.groups.get(g)
        narrow = gv is not None and gv.top_share is not None and gv.top_share < rules.narrow_below
        check(f"narrow {g}", True, narrow)
    for g, want in (expect.get("in_majority") or {}).items():
        check(f"inMajority {g}", want, v.in_majority(g) if g in v.groups else "fehlt")
    for g, cls in (expect.get("unity") or {}).items():
        gv = v.groups[g]
        present = gv.yes + gv.no + gv.abstain
        got = (
            "notPresent"
            if present == 0
            else "split"
            if gv.position == "split"
            else "unanimous"
            if max(gv.yes, gv.no, gv.abstain) == present
            else "deviations"
        )
        check(f"unity {g}", cls, got)
    for g in expect.get("excluded") or []:
        check(f"ausgeschlossen {g}", True, g not in v.groups)
    return problems


def check_cases(
    rules: Rules, findings: Findings, raw_votes: dict[tuple[str, str], tuple[RawVote, dict]]
) -> None:
    """Fälle gegen die Regeln rechnen und, wo Rohdaten vorliegen, deren Zahlen abgleichen.

    raw_votes: (Rat, Abstimmungs-ID) -> (Abstimmung, Mitglieder pro Fraktion in der Session)
    """
    data = load_cases()
    for case in data["cases"]:
        where = f"{case['id']} {case['council']} {case['vote']}"
        key = (case["council"], str(case["vote"]))
        groups = case.get("groups") or {}
        if key in raw_votes:
            raw, members = raw_votes[key]
            if {k: v for k, v in case["result"].items() if v} != dict(raw.tally):
                findings.error(
                    "REF",
                    "case_result",
                    where,
                    "Resultat im Fall ≠ Rohdaten",
                    expected=case["result"],
                    actual=dict(raw.tally),
                )
            if "business_type" in case and case["business_type"] != raw.business_type:
                findings.error(
                    "REF",
                    "case_business_type",
                    where,
                    "Geschäftstyp im Fall ≠ Rohdaten",
                    expected=case["business_type"],
                    actual=raw.business_type,
                )
            if "draft_number" in case and case["draft_number"] != raw.draft_number:
                findings.error(
                    "REF",
                    "case_draft_number",
                    where,
                    "Entwurfsnummer im Fall ≠ Rohdaten",
                    expected=case["draft_number"],
                    actual=raw.draft_number,
                )
            for g, counts in groups.items():
                code = None if g == NO_GROUP else g
                if dict(raw.groups.get(code, Counter())) != counts:
                    findings.error(
                        "REF",
                        "case_group",
                        where,
                        f"Fraktion {g} im Fall ≠ Rohdaten",
                        expected=counts,
                        actual=dict(raw.groups.get(code, {})),
                    )
        else:
            raw = raw_from_case(case)
            members = {
                g: (1 if g in (case["expect"].get("excluded") or []) else 99) for g in groups
            }
        problems = evaluate(case, raw, rules, members)
        for p in problems:
            findings.error("REF", "case_rule", where, f"{case['what']}: {p}")
        if not case.get("checked_by"):
            findings.warning(
                "REF",
                "case_unchecked",
                where,
                "Noch nicht von Hand gegen das amtliche Protokoll geprüft",
            )
