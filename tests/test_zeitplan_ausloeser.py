"""Auslöser auf dem Hosting (deploy/zeitplan-ausloeser.php): feste Termine und Prüftermine.

Lädt nur die Funktionen des Skripts (Konstante ZEITPLAN_AUSLOESER_TEST) und ruft sie mit festen
Zeitpunkten auf; nichts geht an GitHub. Ohne PHP übersprungen.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "deploy" / "zeitplan-ausloeser.php"
PHP = shutil.which("php")

pytestmark = pytest.mark.skipif(PHP is None, reason="php fehlt")

CHECKS = {"intervalMinutes": 15, "from": "08:00", "until": "23:00", "nightGraceMinutes": 90}


def _abruf(last_vote: str | None = "2026-12-15T13:15:23", **checks) -> dict:
    return {
        "generated": "2026-12-15T12:30:00+00:00",
        "timezone": "Europe/Zurich",
        "sessionTimes": ["07:00", "13:30", "20:30"],
        "checks": {**CHECKS, **checks},
        "sessions": [
            {
                "council": "nr",
                "id": "5216",
                "start": "2026-11-30",
                "end": "2026-12-18",
                "lastVote": last_vote,
            }
        ],
    }


def _php(code: str) -> subprocess.CompletedProcess:
    prelude = f"define('ZEITPLAN_AUSLOESER_TEST', true); require {json.dumps(str(SCRIPT))};"
    return subprocess.run([PHP, "-r", prelude + code], capture_output=True, text=True, timeout=30)


def _due(now: str, abruf: dict) -> dict:
    """due_slot und due_check für einen Zürcher Zeitpunkt «YYYY-MM-DD HH:MM»."""
    code = (
        f"$now = new DateTimeImmutable({json.dumps(now)}, new DateTimeZone('Europe/Zurich'));"
        f"$abruf = json_decode({json.dumps(json.dumps(abruf))}, true);"
        "echo json_encode(['slot' => due_slot($now), 'check' => due_check($now, $abruf)]);"
    )
    run = _php(code)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@pytest.mark.parametrize(
    ("now", "last_vote", "slot", "check"),
    [
        # Sessionstag im Fenster: Prüfung zur Viertelstunde
        ("2026-12-15 10:00", "2026-12-15T09:40:00", None, "10:00"),
        ("2026-12-15 10:14", "2026-12-15T09:40:00", None, "10:00"),
        ("2026-12-15 22:59", "2026-12-15T09:40:00", None, "22:45"),
        # Fester Termin hat Vorrang
        ("2026-12-15 13:30", "2026-12-15T13:15:23", "13:30", None),
        ("2026-12-15 13:44", "2026-12-15T13:15:23", "13:30", None),
        ("2026-12-15 20:30", "2026-12-15T20:10:00", "20:30", None),
        # Nachlauf nach dem Fenster
        ("2026-12-15 23:30", "2026-12-15T23:10:00", None, "23:30"),
        ("2026-12-15 23:30", "2026-12-15T21:00:00", None, None),
        ("2026-12-16 01:15", "2026-12-16T00:50:00", None, "01:15"),
        ("2026-12-16 03:00", "2026-12-16T00:50:00", None, None),
        # Ohne Abstimmung kein Nachlauf; vor dem Fenster am Sessionstag nichts
        ("2026-12-15 23:30", None, None, None),
        ("2026-12-15 07:45", "2026-12-14T21:00:00", None, None),
        # Tag ohne Session
        ("2026-12-21 10:00", "2026-12-18T12:00:00", None, None),
        ("2026-11-29 10:00", None, None, None),
        # Tag nach dem letzten Sessionstag: nur der Nachlauf in der Nacht
        ("2026-12-19 00:30", "2026-12-19T00:10:00", None, "00:30"),
        ("2026-12-19 10:00", "2026-12-18T12:00:00", None, None),
    ],
)
def test_due_check(now, last_vote, slot, check):
    assert _due(now, _abruf(last_vote)) == {"slot": slot, "check": check}


def test_interval_30_checks_every_second_quarter():
    abruf = _abruf(intervalMinutes=30)
    assert _due("2026-12-15 10:00", abruf)["check"] == "10:00"
    assert _due("2026-12-15 10:15", abruf)["check"] is None
    assert _due("2026-12-15 10:30", abruf)["check"] == "10:30"


def test_summer_time_uses_zurich_clock():
    """Sommerzeit (UTC+2): Termine und Fenster gelten in Zürcher Ortszeit."""
    abruf = _abruf("2027-06-07T22:50:00")
    abruf["sessions"][0].update(start="2027-05-31", end="2027-06-18")
    assert _due("2027-06-07 08:00", abruf) == {"slot": None, "check": "08:00"}
    assert _due("2027-06-07 07:05", abruf) == {"slot": "07:00", "check": None}
    # Gleicher Zeitpunkt in UTC angegeben
    assert _due("2027-06-07T21:15:00+00:00", abruf) == {"slot": None, "check": "23:15"}


@pytest.mark.parametrize(
    "content",
    [
        None,  # Datei fehlt
        "kein json",
        json.dumps({"sessions": []}),  # Release mit älterem Code: checks fehlt
        json.dumps({**_abruf(), "checks": {**CHECKS, "intervalMinutes": 20}}),
        json.dumps({**_abruf(), "checks": {**CHECKS, "nightGraceMinutes": 0}}),  # wie checks/
    ],
)
def test_missing_or_invalid_abruf_does_nothing(tmp_path, content):
    """Kein fester Termin, abruf.json fehlt oder ist ungültig: eine Zeile, Exit 0, kein Start."""
    source = tmp_path / "abruf.json"
    if content is not None:
        source.write_text(content, "utf-8")
    code = (
        "$now = new DateTimeImmutable('2026-12-15 10:00', new DateTimeZone('Europe/Zurich'));"
        f"exit(main(['x'], $now, {json.dumps(str(source))}));"
    )
    run = _php(code)
    assert run.returncode == 0, run.stderr
    assert run.stderr == ""
    assert len(run.stdout.strip().splitlines()) == 1
    assert "gestartet" not in run.stdout


def test_no_check_due_is_silent(tmp_path):
    source = tmp_path / "abruf.json"
    source.write_text(json.dumps(_abruf()), "utf-8")
    code = (
        "$now = new DateTimeImmutable('2026-12-21 10:00', new DateTimeZone('Europe/Zurich'));"
        f"exit(main(['x'], $now, {json.dumps(str(source))}));"
    )
    run = _php(code)
    assert (run.returncode, run.stdout, run.stderr) == (0, "", "")


def _main_with_failing_dispatch(tmp_path, now: str) -> subprocess.CompletedProcess:
    source = tmp_path / "abruf.json"
    source.write_text(json.dumps(_abruf()), "utf-8")
    code = (
        f"$now = new DateTimeImmutable({json.dumps(now)}, new DateTimeZone('Europe/Zurich'));"
        "$fail = fn($w, $b) => ['HTTP/1.1 500 Internal Server Error', \"kaputt\\nzweite Zeile\"];"
        f"exit(main(['x'], $now, {json.dumps(str(source))}, $fail));"
    )
    return _php(code)


def test_failed_check_start_is_one_quiet_line(tmp_path):
    """Start von «Prüfen» gescheitert: eine Zeile auf stdout, Exit 0 (keine Mail alle 15 Min.)."""
    run = _main_with_failing_dispatch(tmp_path, "2026-12-15 10:00")
    assert (run.returncode, run.stderr) == (0, "")
    assert run.stdout.count("\n") == 1 and "Prüfung 10:00 fehlgeschlagen" in run.stdout


def test_failed_fixed_slot_start_still_fails(tmp_path):
    run = _main_with_failing_dispatch(tmp_path, "2026-12-15 13:35")
    assert run.returncode == 1
    assert "Abruf 13:30 fehlgeschlagen" in run.stderr and run.stdout == ""


def test_script_has_no_token_output_and_fixed_numbers():
    """Token nie ausgeben; Fenster, Takt und Nachlauf kommen aus abruf.json, nicht fest."""
    text = SCRIPT.read_text("utf-8")
    assert "echo $token" not in text and "$token\\n" not in text
    for value in ("'08:00'", "'23:00'", "90"):
        assert value not in text
    assert "const ABRUF_URL = 'https://politmap.ch/data/abruf.json';" in text
    assert "'timeout' => 10" in text
