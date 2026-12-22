"""Einzelne Regeln der Nachrechnung in checks/, unabhängig von pipeline/."""

import ast
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from checks.config import Rules, load_rules, load_tolerances
from checks.findings import CONSOLE_VALUE_CHARS, Finding, Findings, console_line
from checks.raw import RawVote
from checks.recompute import (
    agreement_index,
    build_basis,
    classical_mds,
    classify,
    group_members,
    group_position,
    seats_at_last_vote,
    vote_type,
)
from checks.reference import check_cases, load_cases

RULES = load_rules()


def test_checks_never_import_pipeline():
    """Unabhängigkeit: Eine Nachrechnung mit demselben Code würde dieselben Fehler wiederholen."""
    for path in Path("checks").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            assert not any(n.split(".")[0] == "pipeline" for n in names), path


@pytest.mark.parametrize(
    ("yes", "no", "abstain", "share", "position"),
    [
        (15, 12, 3, 0.5, "yes"),  # genau 50 % reichen (Entscheid)
        (13, 13, 0, 0.5, "split"),  # Gleichstand der zwei stärksten Optionen
        (13, 12, 2, 0.5, "split"),  # unter 50 %
        (0, 0, 22, 0.5, "abstain"),
        (0, 0, 0, 0.5, "split"),  # niemand anwesend
        (6, 4, 0, 0.67, "split"),  # Spannweite 67 %
    ],
)
def test_group_position(yes, no, abstain, share, position):
    assert group_position(yes, no, abstain, share)[0] == position


def test_agreement_index():
    assert agreement_index(10, 0, 0) == 1.0
    assert agreement_index(5, 5, 0) == pytest.approx(0.25)
    assert agreement_index(0, 0, 0) is None


def test_classical_mds_recovers_order():
    pos = np.array([0.0, 0.1, 0.5, 0.9, 1.0])
    agree = 1 - np.abs(pos[:, None] - pos[None, :])
    x, explained = classical_mds(agree)
    assert list(np.argsort(x)) in ([0, 1, 2, 3, 4], [4, 3, 2, 1, 0])
    assert explained > 0.9


@pytest.mark.parametrize(
    ("subject", "kind"),
    [
        ("Schlussabstimmung", "final"),
        ("Vote sur l'ensemble", "overall"),
        ("Rückweisungsantrag (gilt auch für die Entwürfe 2 und 3)", "entry"),
        ("Ordnungsantrag Muster", "procedural"),
        ("Art. 1", "detail"),
        (None, "detail"),
    ],
)
def test_vote_type(subject, kind):
    assert vote_type(subject, RULES) == kind


@pytest.mark.parametrize(
    ("subject", "business_type", "kind"),
    [
        # Schritt 1: Gegenstand, ohne Leerzeichen am Rand und klein (auch Ä -> ä)
        ("Abstimmung über das Eintreten", "BRG", "entry"),
        ("Abstimmung zum Eintreten", None, "entry"),
        ("Abstimmung über die Rückweisung an den Bundesrat", "BRG", "entry"),
        ("ÄBSTIMMUNG ÜBER DAS EINTRETEN", None, "entry"),
        ("Entrer en matière", "BRG", "entry"),
        ("Proposition de renvoi", "BRG", "entry"),
        ("Premier vote sur le renvoi", "BRG", "entry"),
        ("  Schlussabstimmung", "BRG", "final"),
        # Muster vor Geschäftstyp
        ("Schlussabstimmung", "Mo.", "final"),
        ("Ordnungsantrag", "Po.", "procedural"),
        # Schritt 2: Geschäftstyp, genau verglichen
        (None, "Mo.", "proposal"),
        ("", "Po.", "proposal"),
        ("Abstimmung über Ziffer 1 der Motion", "Mo.", "proposal"),
        ("Art. 1", "Pet.", "proposal"),
        ("Art. 1", "Kt.Iv.", "proposal"),
        ("Art. 1", "pa. Iv.", "detail"),  # parlamentarische Initiative bewusst nicht
        ("Art. 1", "mo.", "detail"),  # Gross/klein zählt
        ("Art. 1", "Mo. ", "detail"),  # Leerzeichen zählen
        ("Art. 1", "BRG", "detail"),
        (None, None, "detail"),  # ohne Geschäft oder Typ gilt Schritt 2 nicht
        # «Art. 1 Abstimmung über …» ist kein Eintreten (Muster am Anfang verankert)
        ("Art. 1 Abstimmung über das Lösen der Ausgabenbremse", "BRG", "detail"),
    ],
)
def test_vote_type_017(subject, business_type, kind):
    """Abstimmungstyp ab Regeln 0.17.0 (methode.md «Keine Gewichte»), drei Schritte."""
    assert tuple(map(int, RULES.version.split("."))) >= (0, 17, 0)
    assert vote_type(subject, RULES, business_type) == kind


@pytest.mark.parametrize(
    ("subject", "business_type", "draft_number", "kind"),
    [
        # Schritt 2 nur ohne Entwurf mit eigener Nummer (draft.number null oder 0)
        ("Art. 1", "Kt.Iv.", 1, "detail"),  # Artikel eines Entwurfs zu einer Standesinitiative
        ("Art. 1", "Kt.Iv.", 2, "detail"),
        (None, "Mo.", 1, "detail"),
        (None, "Mo.", 0, "proposal"),  # Abstimmung über das Geschäft selbst
        (None, "Mo.", None, "proposal"),  # draft fehlt oder ohne Nummer
        ("Art. 1", "Kt.Iv.", 0, "proposal"),
        ("Art. 1", "BRG", 0, "detail"),
        # Muster aus Schritt 1 gehen dem Entwurf vor
        ("Abstimmung zum Eintreten", "Kt.Iv.", 1, "entry"),
        ("Schlussabstimmung", "Mo.", 1, "final"),
    ],
)
def test_vote_type_017_draft(subject, business_type, draft_number, kind):
    """Abstimmungstyp ab 0.17.0: Entwurf mit Nummer 1 oder höher bleibt «detail»."""
    assert vote_type(subject, RULES, business_type, draft_number) == kind


def test_classify_uses_draft_number():
    v = _raw({"+": 120, "-": 70})
    v.subject, v.business_type, v.draft_number = "Art. 1", "Kt.Iv.", 1
    assert classify(v, RULES, "NR", []).vote_type == "detail"
    v.business_type, v.draft_number = "Mo.", 0
    assert classify(v, RULES, "NR", []).vote_type == "proposal"


def test_vote_type_without_business_types_before_017():
    """Regeln vor 0.17.0 haben vote_types_by_business_type nicht: Vorstösse sind «detail»."""
    raw = {k: v for k, v in RULES.raw.items() if k != "vote_types_by_business_type"}
    old = Rules(raw, "alt")
    assert old.vote_types_by_business_type == {}
    assert vote_type(None, old, "Mo.") == "detail"
    assert "proposal" not in old.vote_type_names and "proposal" in RULES.vote_type_names


def test_vote_type_first_business_list_wins():
    raw = {**RULES.raw, "vote_types_by_business_type": {"a": ["Mo."], "b": ["Mo.", "Po."]}}
    rules = Rules(raw, "test")
    assert (vote_type(None, rules, "Mo."), vote_type(None, rules, "Po.")) == ("a", "b")


def test_classify_uses_business_type():
    v = _raw({"+": 120, "-": 70})
    v.subject, v.business_type = None, "Mo."
    assert classify(v, RULES, "NR", []).vote_type == "proposal"
    v.business_type = "BRG"
    assert classify(v, RULES, "NR", []).vote_type == "detail"


def _raw(tally, subject="Art. 1", groups=None):
    v = RawVote("1", 1, "2026-12-01T10:00:00", subject, None, None, dict(tally), Counter(tally))
    v.groups = {g: Counter(c) for g, c in (groups or {}).items()}
    return v


def test_tie_is_undetermined_and_filtered():
    v = classify(_raw({"+": 98, "-": 98, "0": 4}), RULES, "NR", [])
    assert v.outcome == "undetermined"
    assert v.filter_reason(RULES.min_minority_share) == "tie"


def test_qualified_majority_needs_absolute_majority():
    subject = "Art. 4 - Abstimmung über die Ausgabenbremse"
    v = classify(_raw({"+": 100, "-": 60}, subject), RULES, "NR", [])
    assert (v.qualified, v.required, v.outcome) == (True, 101, "rejected")
    v = classify(_raw({"+": 24, "-": 10}, "Dringlichkeitsklausel"), RULES, "SR", [])
    assert (v.required, v.outcome) == (24, "accepted")


def test_token_x_counts_as_absent():
    v = classify(_raw({"+": 120, "-": 70, "X": 2}, groups={"S": {"+": 10, "X": 2}}),
                 RULES, "NR", ["S"])  # fmt: skip
    assert (v.groups["S"].absent, v.groups["S"].position) == (2, "yes")


def test_reference_cases_follow_the_rules():
    """Referenzfälle aus echten Abstimmungen, auch ohne Rohdaten (Anzahlen im Fall)."""
    findings = Findings()
    check_cases(RULES, findings, {})
    assert findings.ok, findings.errors()
    ids = [c["id"] for c in load_cases()["cases"]]
    assert len(ids) == len(set(ids))


def test_tolerances_are_versioned():
    tol = load_tolerances()
    assert tol.version and 0 < tol.share <= 0.001 and tol.close_vote_margin == 5


def test_example_vote_tie_break():
    """Zwei Mehrheiten gleich häufig: ohne tie_break Warnung, mit latest_vote die jüngste."""
    from checks.config import Rules
    from checks.raw import RawVote
    from checks.recompute import Vote, _example_vote

    def vote(vid: str, start: str) -> Vote:
        return Vote(
            RawVote(vid, 1, start, None, None, None, {}), "final", "accepted", False, None, 0.4
        )

    counted = [
        vote("1", "2026-12-01T10:00:00"),
        vote("2", "2026-12-02T10:00:00"),
        vote("3", "2026-12-03T10:00:00"),
        vote("4", "2026-12-01T11:00:00"),
    ]
    winners = {"1": ["S", "G"], "2": ["RL", "V"], "3": ["S", "G"], "4": ["RL", "V"]}
    base = {"vote_types": ["final", "overall"], "fallback_any_type": True}
    old = Rules({"version": "0.9.0", "example_vote": base}, "t")
    assert "ambiguous" in _example_vote(counted, winners, old)
    rules = Rules({"version": "0.9.1", "example_vote": {**base, "tie_break": "latest_vote"}}, "t")
    chosen = _example_vote(counted, winners, rules)
    assert chosen["majority"] == ["S", "G"] and chosen["voteId"] == "3"
    assert chosen["tiedWith"] == [["RL", "V"]]


def test_example_vote_by_constellation():
    """count_by: constellation zählt die Beispielabstimmung wie coalitions (Regeln 0.9.2)."""
    from checks.config import Rules
    from checks.recompute import Vote, _example_vote

    def vote(vid: str) -> Vote:
        start = f"2026-12-0{vid}T10:00:00"
        return Vote(
            RawVote(vid, 1, start, None, None, None, {}), "final", "accepted", False, None, 0.4
        )

    counted = [vote(str(i)) for i in range(1, 6)]
    winners = {
        "1": ["S", "G"],
        "2": ["S", "G"],
        "3": ["S", "G"],
        "4": ["RL", "V"],
        "5": ["RL", "V"],
    }
    constellations = {
        "1": (("S", "G"), ("RL", "V"), ()),
        "2": (("S", "G"), ("RL",), ("V",)),
        "3": (("S", "G"), ("V",), ("RL",)),
        "4": (("RL", "V"), ("S", "G"), ()),
        "5": (("RL", "V"), ("S", "G"), ()),
    }
    base = {"vote_types": ["final"], "fallback_any_type": True, "tie_break": "latest_vote"}
    by_majority = _example_vote(
        counted, winners, Rules({"version": "0.9.1", "example_vote": base}, "t"), constellations
    )
    assert by_majority["majority"] == ["S", "G"] and by_majority["count"] == 3
    assert "minority" not in by_majority
    rules = Rules({"version": "0.9.2", "example_vote": {**base, "count_by": "constellation"}}, "t")
    chosen = _example_vote(counted, winners, rules, constellations)
    assert chosen["majority"] == ["RL", "V"] and chosen["minority"] == ["S", "G"]
    assert chosen["split"] == [] and chosen["count"] == 2 and chosen["voteId"] == "5"
    assert chosen["tiedWith"] == []
    # Gleichstand zweier Konstellationen: die jüngste gewinnt, tiedWith nennt die andere ganz
    tie = {**constellations, "3": (("S", "G"), ("RL", "V"), ())}
    tied = _example_vote(counted, winners, rules, tie)
    assert tied["majority"] == ["RL", "V"] and tied["count"] == 2
    assert tied["tiedWith"] == [{"majority": ["S", "G"], "minority": ["RL", "V"], "split": []}]
    # Unbekannte Zählweise: Fehler statt stiller Annahme
    unknown = Rules({"version": "0.9.2", "example_vote": {**base, "count_by": "x"}}, "t")
    with pytest.raises(ValueError):
        _example_vote(counted, winners, unknown, constellations)


COMMITTEE_LANGS = ("de", "fr", "it")


def _organ(lang, oid, role, council="1311000", ended=False):
    from checks.raw import Organ

    return Organ(lang, oid, role, ended, council, f"K{oid} {lang}")


def _committee_findings(organs, exported):
    """Kommission eines Geschäfts im Nationalrat prüfen: exported = organ.id, Namen oder None."""
    from checks.businesses import check_committees

    f = Findings()
    business = {"id": 1, "number": "26.001"}
    if isinstance(exported, list):  # committees (AS1), committee = erste
        listed = [{lang: f"K{oid} {lang}" for lang in COMMITTEE_LANGS} for oid in exported]
        business["committees"] = listed
        if listed:
            business["committee"] = listed[0]
    elif isinstance(exported, int):
        business["committee"] = {lang: f"K{exported} {lang}" for lang in COMMITTEE_LANGS}
    elif exported is not None:
        business["committee"] = exported
    check_committees({"council": "NR", "businesses": {"1": business}}, {1: organs}, f, "nr-1")
    return {(x.severity, x.code) for x in f.items}


def test_committee_without_roles():
    """Ältere Daten ohne Rolle: nur prüfen, dass alle Sprachen dieselbe Kommission nennen."""
    organs = [_organ(lang, oid, None) for lang in COMMITTEE_LANGS for oid in (1, 2)]
    assert _committee_findings(organs, 2) == set()
    mixed = {"de": "K1 de", "fr": "K2 fr", "it": "K1 it"}
    assert _committee_findings(organs, mixed) == {("error", "committee_languages_differ")}


def test_committee_ambiguous_and_only_co_reports():
    two_leads = [_organ(lang, oid, "1281001") for lang in COMMITTEE_LANGS for oid in (1, 2)]
    assert _committee_findings(two_leads, 1) == {("warning", "committee_ambiguous")}
    only_co = [_organ(lang, 1, "1281002") for lang in COMMITTEE_LANGS]
    assert _committee_findings(only_co, 1) == {("error", "committee_not_lead")}
    assert _committee_findings(only_co, None) == set()
    # Federführend nur im anderen Rat: die gilt dann (wie die Pipeline)
    other = [_organ(lang, 3, "1281001", council="1311001") for lang in COMMITTEE_LANGS]
    assert _committee_findings(other, 3) == set()


def test_committees_list():
    """committees (AS1): genau die aktiven federführenden des eigenen Rats, nach organ.id."""
    leads = [_organ(lang, oid, "1281001") for lang in COMMITTEE_LANGS for oid in (1, 2)]
    co = [_organ(lang, 3, "1281002") for lang in COMMITTEE_LANGS]
    ended = [_organ(lang, 4, "1281001", ended=True) for lang in COMMITTEE_LANGS]
    other = [_organ(lang, 5, "1281001", council="1311001") for lang in COMMITTEE_LANGS]
    organs = leads + co + ended + other
    assert _committee_findings(organs, [1, 2]) == set()
    assert _committee_findings(organs, [1]) == {("error", "committees_incomplete")}
    assert _committee_findings(organs, [2, 1]) == {("error", "committees_order")}
    assert _committee_findings(organs, [1, 1, 2]) == {("error", "committees_order")}
    assert _committee_findings(organs, [1, 2, 3]) == {("error", "committee_not_lead")}
    assert _committee_findings(organs, [1, 2, 4]) == {("error", "committee_not_lead")}
    assert _committee_findings(organs, [1, 2, 5]) == {("error", "committee_not_lead")}
    # committee muss die erste aus committees sein
    from checks.businesses import check_committees

    f = Findings()
    names = [{lang: f"K{oid} {lang}" for lang in COMMITTEE_LANGS} for oid in (1, 2)]
    business = {"id": 1, "committees": names, "committee": names[1]}
    check_committees({"council": "NR", "businesses": {"1": business}}, {1: organs}, f, "nr-1")
    assert {x.code for x in f.errors()} == {"committee_not_first"}
    # Ohne das veraltete committee: nur committees zählt
    f = Findings()
    business = {"id": 1, "committees": names}
    check_committees({"council": "NR", "businesses": {"1": business}}, {1: organs}, f, "nr-1")
    assert not f.items
    # Nur Mitberichte: keine zuständige; nur im anderen Rat federführend: die gelten
    assert _committee_findings(co, [3]) == {("error", "committee_not_lead")}
    assert _committee_findings(other, [5]) == set()
    # Ohne Rolle (ältere Daten): nur Sprachen und Reihenfolge
    no_role = [_organ(lang, oid, None) for lang in COMMITTEE_LANGS for oid in (1, 2)]
    assert _committee_findings(no_role, [1, 2]) == set()
    assert _committee_findings(no_role, [2, 1]) == {("error", "committees_order")}


def _seat_vote(vid, start, members):
    """Abstimmung mit Fraktion -> Mitglieder-IDs (alle stimmen Ja)."""
    v = RawVote(vid, 1, start, None, None, None, {})
    v.members = {g: set(ids) for g, ids in members.items()}
    v.groups = {g: Counter({"+": len(ids)}) for g, ids in members.items()}
    return v


def test_seats_successor_within_session_counts_once():
    """Nachfolge mitten in der Session (7.12.2026, FDP-Fraktion NR): Sitze wie in der letzten
    Abstimmung, nicht Ausgeschiedene und Nachfolge zusammen (methode.md, Sitze)."""
    rl_before = set(range(1, 28))
    rl_after = (rl_before - {1}) | {999}
    early = _seat_vote("1", "2026-12-03T09:00:00", {"RL": rl_before, "GL": set(range(100, 110))})
    late = _seat_vote("2", "2026-12-07T15:00:00", {"RL": rl_after, "GL": set(range(100, 110))})
    assert len(rl_before | rl_after) == 28  # so zählte die Pipeline bis PR 98
    for seats_from in ([early, late], [late, early]):  # Reihenfolge der Liste egal
        assert seats_at_last_vote(seats_from, ["GL", "RL"]) == {"GL": 10, "RL": 27}


def test_seats_group_switch_counts_in_new_group_only():
    early = _seat_vote("1", "2026-12-01T09:00:00", {"RL": set(range(1, 28)), "GL": {100, 101}})
    late = _seat_vote("2", "2026-12-02T09:00:00", {"RL": set(range(2, 28)), "GL": {1, 100, 101}})
    assert seats_at_last_vote([early, late], ["GL", "RL"]) == {"GL": 3, "RL": 26}


def test_seats_vacancy_in_last_vote_and_missing_group():
    early = _seat_vote("1", "2026-12-01T09:00:00", {"RL": set(range(1, 28))})
    late = _seat_vote("2", "2026-12-02T09:00:00", {"RL": set(range(2, 28))})
    assert seats_at_last_vote([early, late], ["GL", "RL"]) == {"GL": 0, "RL": 26}


def test_seats_same_start_largest_numeric_id():
    """Zwei Abstimmungen mit demselben Beginn: massgeblich ist die grösste id als Zahl
    (methode.md, Sitze aus der letzten Abstimmung). Als Text wäre «9» grösser als «10»."""
    nine = _seat_vote("9", "2026-12-18T08:00:00", {"RL": set(range(1, 28))})
    ten = _seat_vote("10", "2026-12-18T08:00:00", {"RL": set(range(1, 27))})
    early = _seat_vote("99", "2026-12-17T08:00:00", {"RL": set(range(1, 29))})
    for seats_from in ([nine, ten, early], [ten, early, nine], [early, nine, ten]):
        assert seats_at_last_vote(seats_from, ["RL"]) == {"RL": 26}


def test_seats_without_votes_are_zero():
    assert seats_at_last_vote([], ["RL", "V"]) == {"RL": 0, "V": 0}


# Vier Fraktionen mit klarer Achse, dazu GL (3 verschiedene Mitglieder über die Legislatur,
# 2 in der letzten Session) und BD (nur in der ersten Session).
_YES_SETS = [{"S", "M-E"}, {"M-E", "RL", "V"}, {"S", "M-E", "RL"}, {"RL", "V"}, {"S"}]
_CORE = {"S": range(1, 11), "M-E": range(11, 21), "RL": range(21, 31), "V": range(31, 51)}


def _basis_vote(vid: int, start: str, extra: dict[str, set[int]]) -> RawVote:
    yes = _YES_SETS[vid % len(_YES_SETS)]
    v = RawVote(str(vid), 1, start, "Art. 1", None, None, {})
    for g, ids in [*((g, set(r)) for g, r in _CORE.items()), *extra.items()]:
        token = "+" if g in yes else "-"
        v.members[g] = set(ids)
        v.groups[g] = Counter({token: len(ids)})
        v.tally[token] += len(ids)
    v.result = dict(v.tally)
    return v


def _two_sessions():
    first = [
        _basis_vote(i, f"2026-09-{10 + i // 10:02d}T09:{i % 10:02d}:00",
                    {"GL": {101, 102}, "BD": {201, 202, 203}})
        for i in range(20)
    ]  # fmt: skip
    last = [
        _basis_vote(i, f"2026-12-{10 + i // 30:02d}T09:{i % 30:02d}:00", {"GL": {102, 103}})
        for i in range(20, 50)
    ]
    return first, last


def test_min_members_counted_in_last_session_of_basis():
    """Mindestgrösse aus der letzten Session der Achsengrundlage (methode.md, Daten): GL hat
    über die Legislatur 3 verschiedene Mitglieder, in der letzten Session 2 und ist darum
    ausgeschlossen. BD ohne Einzelstimme in der letzten Session steht nicht in excludedGroups."""
    first, last = _two_sessions()
    assert group_members(first + last)["GL"] == 3
    assert group_members(last) == {"S": 10, "M-E": 10, "RL": 10, "V": 20, "GL": 2}
    rules = Rules({**RULES.raw, "axis": {**RULES.raw["axis"], "bootstrap_samples": 0}}, "test")
    basis, votes = build_basis("nr-leg52", "NR", first + last, rules, last)
    assert basis.excluded == {"GL": 2}
    assert sorted(basis.groups) == ["M-E", "RL", "S", "V"]
    assert "BD" not in basis.seats and "GL" not in basis.seats
    assert len(votes) == 50
    assert all(set(v.groups) == set(basis.groups) for v in votes)


def test_console_line_shows_expected_and_actual():
    """Soll und Ist im Log, damit ein roter Lauf ohne Artefakt lesbar ist (NR, 7.12.2026)."""
    f = Finding("P2", "error", "mismatch", "nr-5201: groups[RL].seats", "Wert weicht ab", 27, 28)
    assert console_line(f) == (
        "error   P2 mismatch: nr-5201: groups[RL].seats: Wert weicht ab (erwartet 27, im Export 28)"
    )
    plain = Finding("P4", "warning", "open_format", "nr-5201", "Hinweis")
    assert console_line(plain) == "warning P4 open_format: nr-5201: Hinweis"
    zero = Finding("P2", "error", "mismatch", "a", "Wert weicht ab", 0, None)
    assert console_line(zero).endswith("(erwartet 0, im Export None)")
    long = Finding("P2", "error", "mismatch", "a", "b", list(range(100)), "x")
    shown = console_line(long).split("(erwartet ")[1].split(", im Export")[0]
    assert len(shown) == CONSOLE_VALUE_CHARS and shown.endswith("…")


def test_raw_vote_reads_business_type(tmp_path):
    """Abkürzung des Geschäftstyps aus der deutschen Antwort, unverändert (fixture: BRG)."""
    from checks_fixtures import write_snapshot

    from checks.raw import load_snapshot

    snap = load_snapshot(write_snapshot(tmp_path, n_votes=3), "NR", 200, Findings())
    assert [v.business_type for v in snap.votes] == ["BRG"] * 3


def test_raw_vote_reads_draft_number(tmp_path):
    """draft.number der deutschen Antwort, unverändert (fixture: Entwurf 1); ohne draft None."""
    import json

    from checks_fixtures import write_snapshot

    from checks.raw import load_snapshot

    folder = write_snapshot(tmp_path, n_votes=3)
    snap = load_snapshot(folder, "NR", 200, Findings())
    assert [v.draft_number for v in snap.votes] == [1] * 3
    for page in folder.glob("votes_de_p*.json"):
        env = json.loads(page.read_text(encoding="utf-8"))
        for v in env["payload"]["content"]:
            v["draft"] = None
        page.write_text(json.dumps(env), encoding="utf-8")
    snap = load_snapshot(folder, "NR", 200, Findings())
    assert [v.draft_number for v in snap.votes] == [None] * 3


def test_snapshot_of_the_own_council(tmp_path):
    """Beide Räte mit derselben Session und demselben Zeitstempel: jeder liest seine Rohdaten.
    Fehlt der eigene Ordner, gilt der Snapshot als nicht gefunden."""
    import shutil

    from checks_fixtures import SESSION, write_snapshot

    from checks.raw import find_snapshot
    from checks.verify import Verifier

    sid = SESSION["id"]
    nr = write_snapshot(tmp_path / "vorlage", n_votes=1)
    name, raw = nr.name, tmp_path / "raw"
    want = {c: raw / c.lower() / f"session_{sid}" / name for c in ("NR", "SR")}
    shutil.copytree(nr, want["NR"])
    shutil.copytree(write_snapshot(tmp_path / "vorlage2", n_votes=3), want["SR"])
    for council, folder in want.items():
        for root in (raw, tmp_path / "raw" / council.lower(), folder.parent):
            assert find_snapshot(root, name, sid, council) == folder
    verifier = Verifier(raw, RULES, load_tolerances(), Findings())
    got = {c: verifier.snapshot(c, sid, name) for c in want}
    assert {c: len(s.votes) for c, s in got.items()} == {"NR": 1, "SR": 3}
    shutil.rmtree(raw / "sr")
    verifier = Verifier(raw, RULES, load_tolerances(), Findings())
    assert verifier.snapshot("SR", sid, name) is None
    assert verifier.f.codes("error") == {"snapshot_missing"}


def test_reference_case_draft_number_against_raw():
    """Mutationsprobe: Entwurfsnummer im Fall ≠ Rohdaten wird rot (R11: Kt.Iv., Entwurf 1)."""
    case = next(c for c in load_cases()["cases"] if c.get("business_type") == "Kt.Iv.")
    assert (case["draft_number"], case["expect"]["vote_type"]) == (1, "detail")
    raw = _raw({k: v for k, v in case["result"].items() if v}, case["subject"])
    raw.groups = {g: Counter(c) for g, c in case["groups"].items()}
    raw.business_type, raw.draft_number = "Kt.Iv.", 1
    key = (case["council"], str(case["vote"]))
    f = Findings()
    check_cases(RULES, f, {key: (raw, {"S": 7})})
    assert not {"case_draft_number", "case_rule", "case_business_type"} & f.codes("error")
    raw.draft_number = 0
    f = Findings()
    check_cases(RULES, f, {key: (raw, {"S": 7})})
    assert {"case_draft_number", "case_rule"} <= f.codes("error")
    msg = next(x for x in f.items if x.code == "case_draft_number")
    assert (msg.expected, msg.actual) == (1, 0)


def test_reference_case_business_type_against_raw():
    """Mutationsprobe: Geschäftstyp im Fall ≠ Rohdaten wird rot."""
    case = next(c for c in load_cases()["cases"] if c.get("business_type") == "Mo.")
    raw = _raw({k: v for k, v in case["result"].items() if v}, case["subject"])
    raw.groups = {g: Counter(c) for g, c in case["groups"].items()}
    raw.business_type = "Mo."
    key = (case["council"], str(case["vote"]))
    f = Findings()
    check_cases(RULES, f, {key: (raw, {"GL": 1})})
    assert "case_business_type" not in f.codes("error") and "case_rule" not in f.codes("error")
    raw.business_type = "BRG"
    f = Findings()
    check_cases(RULES, f, {key: (raw, {"GL": 1})})
    assert {"case_business_type", "case_rule"} <= f.codes("error")


def _typed_report(types: dict[str, tuple[str, bool, str]], by_type: dict) -> dict:
    """Bericht mit Abstimmungen (ID -> Typ, gefiltert, Lager) und byVoteType."""
    votes = [
        {"id": vid, "voteType": t, "filtered": filt, "coalitionType": ct}
        for vid, (t, filt, ct) in types.items()
    ]
    counted = sum(not filt for _, filt, _ in types.values())
    return {
        "id": "nr-5216", "kind": "session", "council": "NR", "groups": [], "votes": votes,
        "totals": {"votes": len(votes), "counted": counted, "filtered": len(votes) - counted},
        "byVoteType": by_type, "minVotes": RULES.min_counted_votes,
    }  # fmt: skip


VOTE_TYPE_CODES = {"vote_type_value", "by_type_votes", "by_type_sum"}


def _type_findings(rep: dict, rules: Rules = RULES) -> set[str]:
    from checks.invariants import check_report

    f = Findings()
    check_report(rep, rules, load_tolerances(), 200, f, allow_old_rules=True)
    return {x.code for x in f.items if x.code in VOTE_TYPE_CODES}


TYPED = {
    "1": ("proposal", False, "cross_camp"),
    "2": ("proposal", False, "one_camp"),
    "3": ("final", False, "cross_camp"),
    "4": ("entry", True, "one_camp"),  # gefiltert: zählt nicht in byVoteType
}
BY_TYPE = {
    "proposal": {"votes": 2, "cross": 1, "share": None},
    "final": {"votes": 1, "cross": 1, "share": None},
}


def test_by_vote_type_matches_votes():
    assert _type_findings(_typed_report(TYPED, BY_TYPE)) == set()


@pytest.mark.parametrize(
    ("mutate", "codes"),
    [
        # falsche Anzahl lagerübergreifend
        (lambda t, b: b["proposal"].update(cross=2), {"by_type_votes"}),
        # Typ verschoben, Summe bleibt gleich
        (lambda t, b: (b["proposal"].update(votes=1), b["final"].update(votes=2)),
         {"by_type_votes"}),
        # Typ ohne gezählte Abstimmung im Export
        (lambda t, b: b.update(entry={"votes": 0, "cross": 0, "share": None}), {"by_type_votes"}),
        # Typ, den die Regeln nicht kennen
        (lambda t, b: t.update({"5": ("motion", True, "one_camp")}), {"vote_type_value"}),
    ],
)  # fmt: skip
def test_by_vote_type_mutations_turn_red(mutate, codes):
    """Mutationsprobe: absichtlich falsche Typen oder Anzahlen werden rot."""
    import copy

    t, b = dict(TYPED), copy.deepcopy(BY_TYPE)
    mutate(t, b)
    assert _type_findings(_typed_report(t, b)) == codes


def test_proposal_unknown_before_017():
    """Mit Regeln vor 0.17.0 (ohne vote_types_by_business_type) ist «proposal» kein Typ."""
    raw = {k: v for k, v in RULES.raw.items() if k != "vote_types_by_business_type"}
    assert _type_findings(_typed_report(TYPED, BY_TYPE), Rules(raw, "alt")) == {"vote_type_value"}


@pytest.mark.parametrize(
    ("kind", "with_groups"),
    [("final", True), ("overall", True), ("proposal", True), ("entry", False),
     ("procedural", False), ("detail", False)],
)  # fmt: skip
def test_station_groups_only_for_final_overall_proposal(kind, with_groups):
    """Stationen: groups nur bei final, overall und (ab Regeln 0.17.0) proposal."""
    from checks.combined import _station_vote

    v = {"id": "1", "voteType": kind, "result": {"outcome": "accepted"},
         "groups": [{"group": "S", "position": "yes", "yes": 3}]}  # fmt: skip
    out = _station_vote(v)
    assert ("groups" in out) is with_groups
    if with_groups:
        assert out["groups"] == [{"group": "S", "position": "yes"}]
