"""Zeitpunkt der letzten Abstimmung (checks/last_vote.py, lastVoteAt ab Regeln 0.16.0).

Die erwarteten Werte stehen von Hand nach docs/methode.md, Abschnitt «Grundsätze», Punkt
«Zeitpunkt der letzten Abstimmung», nicht aus dem Code. Jede Prüfung hat eine Mutationsprobe.
"""

from __future__ import annotations

import pytest

from checks.findings import Findings
from checks.last_vote import (
    check_last_vote_at,
    check_last_vote_at_raw,
    expected_last_vote_at,
    zurich_time,
)
from checks.raw import RawVote

CURRENT = "0.16.0"


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        ("2026-12-15T13:15:23", "2026-12-15T13:15:23+01:00"),  # Winterzeit
        ("2026-06-10T09:00:00", "2026-06-10T09:00:00+02:00"),  # Sommerzeit
        ("2026-12-15T13:15:42.987", "2026-12-15T13:15:42+01:00"),  # abschneiden, nicht runden
        ("2026-10-25T02:30:00", "2026-10-25T02:30:00+02:00"),  # doppelt: die frühere
        ("2026-03-29T02:30:00", "2026-03-29T02:30:00+01:00"),  # fehlt: Offset vor Umstellung
    ],
)
def test_zurich_time_by_hand(start, expected):
    assert zurich_time(start) == expected


def test_last_vote_by_hand():
    # grösstes start als Text, bei gleichem start die grössere id als Zahl (10 vor 9)
    votes = [("2026-12-15T13:15:23", "9"), ("2026-12-15T13:15:23", "10"),
             ("2026-12-14T18:00:00", "99")]  # fmt: skip
    assert expected_last_vote_at(votes) == "2026-12-15T13:15:23+01:00"
    assert expected_last_vote_at([]) is None


def _vote(vid: str, start: str, filtered: bool = False, bid: int | None = 1) -> dict:
    return {"id": vid, "start": start, "filtered": filtered, "businessId": bid}


def _report(last: str | None = "2026-12-15T13:15:23+01:00", version: str = CURRENT) -> dict:
    rep = {
        "id": "nr-5216",
        "kind": "session",
        "source": {"rulesVersion": version},
        "sittingDays": ["2026-12-14", "2026-12-15"],
    }
    if last is not None:
        rep["lastVoteAt"] = last
    rep["votes"] = [
        _vote("5", "2026-12-14T09:00:00"),
        # die letzte ist gefiltert und ohne Geschäft: zählt trotzdem
        _vote("7", "2026-12-15T13:15:23.400", filtered=True, bid=None),
        _vote("6", "2026-12-15T13:15:23"),
    ]
    return rep


def _codes(rep: dict, raw: list | None = None) -> dict[str, str]:
    f = Findings()
    check_last_vote_at(rep, f)
    if raw is not None:
        check_last_vote_at_raw(rep, raw, f)
    return {x.code: x.severity for x in f.items}


def test_clean_report_passes():
    assert _codes(_report()) == {}


@pytest.mark.parametrize(
    "wrong",
    [
        "2026-12-15T13:15:23+02:00",  # falscher Offset
        "2026-12-15T13:15:23",  # ohne Offset
        "2026-12-14T09:00:00+01:00",  # nicht die letzte
        "2026-12-15T13:15:23.400+01:00",  # Bruchteile nicht abgeschnitten
        None,
    ],
)
def test_mutation_turns_red(wrong):
    rep = _report()
    rep["lastVoteAt"] = wrong
    f = Findings()
    check_last_vote_at(rep, f)
    hit = [x for x in f.errors() if x.code == "last_vote_at_mismatch"]
    assert hit and hit[0].expected == "2026-12-15T13:15:23+01:00" and hit[0].actual == wrong


def test_missing_field_current_and_older_rules():
    assert _codes(_report(last=None)) == {"missing_field": "error"}
    assert _codes(_report(last=None, version="0.15.0")) == {"not_in_export": "info"}


def test_only_session_reports():
    rep = _report(last=None)
    rep["kind"] = "legislature"
    assert _codes(rep) == {}


def test_position_after_sitting_days():
    rep = _report()
    rep = {"lastVoteAt": rep.pop("lastVoteAt"), **rep}
    assert _codes(rep) == {"last_vote_at_position": "error"}


def test_offset_in_start_is_error():
    rep = _report()
    rep["votes"][1]["start"] = "2026-12-15T13:15:23+01:00"
    assert _codes(rep) == {"last_vote_at_offset": "error"}


def test_unreadable_start_no_abort():
    rep = _report()
    rep["votes"][0]["start"] = "x"
    assert _codes(rep) == {"last_vote_at_input": "error"}


def _raw(vid: str, start: str) -> RawVote:
    return RawVote(vid, 5216, start, None, None, None, {})


def test_raw_recompute():
    raw = [_raw("5", "2026-12-14T09:00:00"), _raw("7", "2026-12-15T13:15:23.400"),
           _raw("6", "2026-12-15T13:15:23")]  # fmt: skip
    assert _codes(_report(), raw) == {}
    # Mutationsprobe P2: in den Rohdaten liegt eine spätere Abstimmung als im Export
    f = Findings()
    check_last_vote_at_raw(_report(), [*raw, _raw("8", "2026-12-15T15:00:00")], f)
    hit = [x for x in f.errors() if x.code == "last_vote_at_mismatch"]
    assert hit and hit[0].check == "P2" and hit[0].expected == "2026-12-15T15:00:00+01:00"


def test_schema_knows_field_only_in_session_reports():
    from test_checks_schema import _hits, example

    session = example("session")
    assert "lastVoteAt" in session and _hits(session) == {}
    session["lastVoteAt"] = 1
    assert "lastVoteAt" in _hits(session).get("schema_type", set())
    leg = example("legislature")
    leg["lastVoteAt"] = "2026-12-15T13:15:23+01:00"
    assert "lastVoteAt" in _hits(leg, "legislature").get("schema_unknown_key", set())
