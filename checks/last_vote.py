"""Zeitpunkt der letzten Abstimmung (lastVoteAt, Regeln ab 0.16.0) unabhängig nachrechnen.

Grundlage ist allein docs/methode.md, Abschnitt «Grundsätze», Punkt «Zeitpunkt der letzten
Abstimmung»: Beginn der Abstimmung mit dem grössten `start` (als Text verglichen), bei gleichem
`start` mit der grössten `id` als Zahl, gefiltert oder nicht, mit oder ohne Geschäft. Wert = die
ersten 19 Zeichen von `start` plus der Offset von Europe/Zurich zu dieser Ortszeit. Bei einer
doppelten Ortszeit gilt die frühere (Sommerzeit), bei einer fehlenden der Offset vor der
Umstellung. Genau das tut `fold=0` (PEP 495). Nur Sessionsberichte (`kind` = `session`) und
ihre Kopfdateien (die vergleicht heads.py mit dem Bericht).

P4 rechnet aus `votes` des Exports, P2 aus den Abstimmungen des Rohdaten-Snapshots der Session.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .findings import Findings

FIELD = "lastVoteAt"
AFTER = "sittingDays"
FIRST_VERSION = (0, 16, 0)
ZURICH = ZoneInfo("Europe/Zurich")


def _version(value: object) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(value).split("."))
    except ValueError:
        return ()


def required_for(rep: dict) -> bool:
    """Pflicht im Sessionsbericht ab Regeln 0.16.0 (source.rulesVersion des Exports)."""
    return _version((rep.get("source") or {}).get("rulesVersion")) >= FIRST_VERSION


class OffsetInStart(ValueError):
    """`start` trägt selbst einen Offset: Die Methode lässt die Pipeline dann abbrechen."""


def zurich_time(start: str) -> str:
    """`JJJJ-MM-TTThh:mm:ss` aus `start` (ohne Runden) mit dem Offset von Europe/Zurich."""
    if datetime.fromisoformat(start).tzinfo is not None:
        raise OffsetInStart(start)
    local = datetime.fromisoformat(start[:19]).replace(tzinfo=ZURICH, fold=0)
    return local.isoformat()


def last_vote(votes: list[tuple[str, str]]) -> tuple[str, str] | None:
    """(start, id) der letzten Abstimmung: grösstes `start` als Text, dann grösste `id`."""
    if not votes:
        return None
    return max(votes, key=lambda v: (v[0], int(v[1])))


def expected_last_vote_at(votes: list[tuple[str, str]]) -> str | None:
    last = last_vote(votes)
    return None if last is None else zurich_time(last[0])


def _compare(rep: dict, votes: list[tuple[str, str]], check: str, findings: Findings) -> None:
    rid = str(rep.get("id", "?"))
    try:
        expected = expected_last_vote_at(votes)
    except OffsetInStart as e:
        findings.error(
            check,
            "last_vote_at_offset",
            f"{rid}: {FIELD}",
            "start der letzten Abstimmung hat einen Offset, die Methode verlangt Ortszeit ohne",
            expected="ohne Offset",
            actual=str(e),
        )
        return
    except ValueError as e:
        findings.error(
            check,
            "last_vote_at_input",
            f"{rid}: {FIELD}",
            "start oder id einer Abstimmung nicht lesbar, Zeitpunkt nicht nachrechenbar",
            expected="start JJJJ-MM-TTThh:mm:ss, id als Zahl",
            actual=str(e)[:80],
        )
        return
    actual = rep.get(FIELD)
    if actual != expected:
        findings.error(
            check,
            "last_vote_at_mismatch",
            f"{rid}: {FIELD}",
            "Zeitpunkt der letzten Abstimmung weicht von der Nachrechnung ab"
            + (" (Rohdaten)" if check == "P2" else " (votes des Exports)"),
            expected=expected,
            actual=actual,
        )


def check_last_vote_at(rep: dict, findings: Findings) -> None:
    """P4 ohne Rohdaten: lastVoteAt gegen `votes` des Exports, Stelle direkt nach sittingDays.

    Fehlt das Feld bei Regeln ab 0.16.0, ist das ein Fehler (missing_field), bei älterem
    Regelstand ein Hinweis (not_in_export). Legislatur und Sachbereich haben das Feld nicht:
    Dort meldet es das Schema (schema_unknown_key)."""
    if rep.get("kind", "session") != "session":
        return
    rid = str(rep.get("id", "?"))
    if FIELD not in rep:
        if required_for(rep):
            findings.error(
                "P4",
                "missing_field",
                f"{rid}: {FIELD}",
                "Feld fehlt im Export, obwohl er mit Regeln ab 0.16.0 gerechnet ist",
                expected="vorhanden",
                actual="fehlt",
            )
        else:
            findings.info(
                "P4",
                "not_in_export",
                f"{rid}: {FIELD}",
                "Feld fehlt im Export (Regelstand vor 0.16.0), nicht geprüft",
            )
        return
    keys = list(rep)
    if AFTER in rep and keys.index(FIELD) != keys.index(AFTER) + 1:
        findings.error(
            "P4",
            "last_vote_at_position",
            f"{rid}: {FIELD}",
            f"Feld steht nicht direkt nach {AFTER}",
            expected=f"nach {AFTER}",
            actual=f"nach {keys[keys.index(FIELD) - 1]}" if keys.index(FIELD) else "zuerst",
        )
    votes = rep.get("votes")
    if not isinstance(votes, list):
        return  # meldet das Schema
    pairs = [
        (v["start"], v["id"])
        for v in votes
        if isinstance(v, dict) and isinstance(v.get("start"), str) and "id" in v
    ]
    _compare(rep, pairs, "P4", findings)


def check_last_vote_at_raw(rep: dict, raw_votes: list, findings: Findings) -> None:
    """P2: lastVoteAt gegen die Abstimmungen des Rohdaten-Snapshots der Session."""
    if rep.get("kind", "session") != "session" or FIELD not in rep:
        return  # fehlendes Feld meldet check_last_vote_at
    _compare(rep, [(v.start, v.id) for v in raw_votes], "P2", findings)
