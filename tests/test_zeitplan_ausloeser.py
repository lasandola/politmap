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
        f"exit(main(['x'], $now, {json.dumps(str(source))}, null, {json.dumps(str(tmp_path))}));"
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
        f"exit(main(['x'], $now, {json.dumps(str(source))}, null, {json.dumps(str(tmp_path))}));"
    )
    run = _php(code)
    assert (run.returncode, run.stdout, run.stderr) == (0, "", "")


def _main_with_failing_dispatch(tmp_path, now: str) -> subprocess.CompletedProcess:
    source = tmp_path / "abruf.json"
    source.write_text(json.dumps(_abruf()), "utf-8")
    code = (
        f"$now = new DateTimeImmutable({json.dumps(now)}, new DateTimeZone('Europe/Zurich'));"
        "$fail = fn($w, $b) => ['HTTP/1.1 500 Internal Server Error', \"kaputt\\nzweite Zeile\"];"
        f"exit(main(['x'], $now, {json.dumps(str(source))}, $fail, {json.dumps(str(tmp_path))}));"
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


def _run(tmp_path, now: str, status: str | None, site_dir=True, abruf=None):
    """main mit einem Dispatch, der `status` zurückgibt (None: Dispatch darf nicht laufen)."""
    source = tmp_path / "abruf.json"
    source.write_text(json.dumps(abruf or _abruf()), "utf-8")
    site = tmp_path / "site"
    site.mkdir(exist_ok=True)
    if status is None:
        fake = "$d = function($w, $b) { throw new RuntimeException('kein Start erwartet'); };"
    else:
        fake = f"$d = fn($w, $b) => [{json.dumps(status)}, ''];"
    target = json.dumps(str(site)) if site_dir else "null"
    code = (
        f"$now = new DateTimeImmutable({json.dumps(now)}, new DateTimeZone('Europe/Zurich'));"
        + fake
        + f"exit(main(['x'], $now, {json.dumps(str(source))}, $d, {target}));"
    )
    return _php(code), site / "pruefung.json"


def _status(path: Path) -> dict:
    return json.loads(path.read_text("utf-8"))


def test_status_after_accepted_check(tmp_path):
    run, path = _run(tmp_path, "2026-12-15 10:00", "HTTP/1.1 204 No Content")
    assert run.returncode == 0, run.stderr
    assert _status(path) == {
        "version": 1,
        "runAt": "2026-12-15T10:00:00+01:00",
        "lastCheckAt": "2026-12-15T10:00:00+01:00",
        "lastCheckOk": True,
        "lastFullAt": None,
    }
    assert oct(path.stat().st_mode & 0o777) == "0o644"
    # Keine Temporärdatei bleibt liegen
    assert sorted(p.name for p in path.parent.iterdir()) == ["pruefung.json"]


def test_status_carries_over_and_records_failures(tmp_path):
    """Läufe ohne Start übernehmen die Werte; gescheiterter Start: lastCheckOk false."""
    _run(tmp_path, "2026-12-15 13:30", "HTTP/1.1 204 No Content")  # fester Termin
    run, path = _run(tmp_path, "2026-12-15 13:45", "HTTP/1.1 204 No Content")  # Prüfung
    assert run.returncode == 0, run.stderr
    run, path = _run(tmp_path, "2026-12-15 14:00", "HTTP/1.1 500 Internal Server Error")
    assert run.returncode == 0 and "Prüfung 14:00 fehlgeschlagen" in run.stdout
    assert _status(path) == {
        "version": 1,
        "runAt": "2026-12-15T14:00:00+01:00",
        "lastCheckAt": "2026-12-15T14:00:00+01:00",
        "lastCheckOk": False,
        "lastFullAt": "2026-12-15T13:30:00+01:00",
    }
    # Tag ohne Session: nichts fällig, nur runAt ändert sich
    run, path = _run(tmp_path, "2026-12-21 10:00", None)
    assert (run.returncode, run.stdout, run.stderr) == (0, "", "")
    assert _status(path) == {
        "version": 1,
        "runAt": "2026-12-21T10:00:00+01:00",
        "lastCheckAt": "2026-12-15T14:00:00+01:00",
        "lastCheckOk": False,
        "lastFullAt": "2026-12-15T13:30:00+01:00",
    }


def test_status_summer_time_and_failed_fixed_slot(tmp_path):
    """Sommerzeit: Offset +02:00. Gescheiterter fester Termin ändert lastFullAt nicht."""
    run, path = _run(tmp_path, "2027-06-07 07:00", "HTTP/1.1 500 Internal Server Error")
    assert run.returncode == 1 and run.stdout == ""
    assert _status(path)["runAt"] == "2027-06-07T07:00:00+02:00"
    assert _status(path)["lastFullAt"] is None and _status(path)["lastCheckOk"] is None


@pytest.mark.parametrize(
    ("now", "full"),
    [
        ("2026-11-30 07:00", True),  # erster Sessionstag
        ("2026-12-13 13:30", True),  # Sonntag in der Session
        ("2026-12-18 20:30", True),  # letzter Sessionstag
        ("2026-12-19 07:00", True),  # Tag nach dem Ende: Schlusslauf
        ("2026-12-19 20:30", True),
        ("2026-12-20 07:00", False),  # zwei Tage danach: der Workflow ruft nichts ab
        ("2026-11-29 20:30", False),  # Tag vor der Session
    ],
)
def test_full_run_day(now, full):
    code = (
        f"$now = new DateTimeImmutable({json.dumps(now)}, new DateTimeZone('Europe/Zurich'));"
        f"$abruf = json_decode({json.dumps(json.dumps(_abruf()))}, true);"
        "echo json_encode(full_run_day($now, $abruf));"
    )
    run = _php(code)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) is full


def test_fixed_slot_without_session_keeps_last_full(tmp_path):
    """Angenommener fester Termin an einem Tag ohne Session: lastFullAt bleibt."""
    _run(tmp_path, "2026-12-18 20:30", "HTTP/1.1 204 No Content")
    run, path = _run(tmp_path, "2026-12-19 07:00", "HTTP/1.1 204 No Content")  # Schlusslauf
    assert run.returncode == 0, run.stderr
    assert _status(path)["lastFullAt"] == "2026-12-19T07:00:00+01:00"
    run, path = _run(tmp_path, "2026-12-21 07:00", "HTTP/1.1 204 No Content")
    assert run.returncode == 0 and "Abruf 07:00 gestartet" in run.stdout
    assert _status(path)["runAt"] == "2026-12-21T07:00:00+01:00"
    assert _status(path)["lastFullAt"] == "2026-12-19T07:00:00+01:00"
    # Ohne Sessionen in abruf.json (ausserhalb der Session) ebenso
    run, path = _run(
        tmp_path, "2027-01-11 07:00", "HTTP/1.1 204 No Content", abruf={**_abruf(), "sessions": []}
    )
    assert _status(path)["lastFullAt"] == "2026-12-19T07:00:00+01:00"


def test_fixed_slot_with_unreadable_abruf_keeps_last_full(tmp_path):
    _run(tmp_path, "2026-12-15 13:30", "HTTP/1.1 204 No Content")
    (tmp_path / "abruf.json").write_text("kein json", "utf-8")
    site = tmp_path / "site"
    source = json.dumps(str(tmp_path / "abruf.json"))
    code = (
        "$now = new DateTimeImmutable('2026-12-15 20:30', new DateTimeZone('Europe/Zurich'));"
        "$d = fn($w, $b) => ['HTTP/1.1 204 No Content', ''];"
        f"exit(main(['x'], $now, {source}, $d, {json.dumps(str(site))}));"
    )
    run = _php(code)
    assert run.returncode == 0, run.stderr
    assert _status(site / "pruefung.json")["lastFullAt"] == "2026-12-15T13:30:00+01:00"


def test_status_written_when_abruf_missing(tmp_path):
    source = tmp_path / "fehlt.json"
    code = (
        "$now = new DateTimeImmutable('2026-12-15 10:00', new DateTimeZone('Europe/Zurich'));"
        f"exit(main(['x'], $now, {json.dumps(str(source))}, null, {json.dumps(str(tmp_path))}));"
    )
    run = _php(code)
    assert run.returncode == 0, run.stderr
    assert _status(tmp_path / "pruefung.json")["runAt"] == "2026-12-15T10:00:00+01:00"


def test_broken_previous_file_is_replaced(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "pruefung.json").write_text('{"lastCheckAt": 5, "lastCheckOk": "ja"', "utf-8")
    run, path = _run(tmp_path, "2026-12-21 10:00", None)
    assert run.returncode == 0, run.stderr
    assert _status(path) == {
        "version": 1,
        "runAt": "2026-12-21T10:00:00+01:00",
        "lastCheckAt": None,
        "lastCheckOk": None,
        "lastFullAt": None,
    }


def test_unset_site_dir_logs_and_still_dispatches(tmp_path):
    run, path = _run(tmp_path, "2026-12-15 10:00", "HTTP/1.1 204 No Content", site_dir=False)
    assert (run.returncode, run.stderr) == (0, "")
    lines = run.stdout.splitlines()
    assert lines[0].startswith("Prüfung 10:00 gestartet")
    assert lines[1].startswith("pruefung.json nicht geschrieben: Web-Ordner nicht gesetzt")
    assert not path.exists()


def test_unwritable_site_dir_logs_and_keeps_exit_code(tmp_path):
    missing = tmp_path / "gibt-es-nicht"
    source = tmp_path / "abruf.json"
    source.write_text(json.dumps(_abruf()), "utf-8")
    code = (
        "$now = new DateTimeImmutable('2026-12-15 13:30', new DateTimeZone('Europe/Zurich'));"
        "$d = fn($w, $b) => ['HTTP/1.1 500 Internal Server Error', ''];"
        f"exit(main(['x'], $now, {json.dumps(str(source))}, $d, {json.dumps(str(missing))}));"
    )
    run = _php(code)
    assert run.returncode == 1
    assert "nicht beschreibbar" in run.stdout and "Abruf 13:30 fehlgeschlagen" in run.stderr


def test_site_dir_from_env_or_file(tmp_path):
    code = "echo json_encode(site_dir());"
    prelude = f"define('ZEITPLAN_AUSLOESER_TEST', true); require {json.dumps(str(SCRIPT))};"
    env = {"PATH": "/usr/bin:/bin", "POLITMAP_SITE_DIR": f"{tmp_path}/"}
    run = subprocess.run(
        [PHP, "-r", prelude + code], capture_output=True, text=True, timeout=30, env=env
    )
    assert json.loads(run.stdout) == str(tmp_path)
    # Ohne Variable: Datei neben dem Skript (im Repo nie vorhanden) -> null
    assert not (SCRIPT.parent / ".politmap-site-dir").exists()
    env.pop("POLITMAP_SITE_DIR")
    run = subprocess.run(
        [PHP, "-r", prelude + code], capture_output=True, text=True, timeout=30, env=env
    )
    assert json.loads(run.stdout) is None


def test_upload_never_deletes_status_file():
    text = (ROOT / "deploy" / "upload.sh").read_text("utf-8")
    assert 'keep="$keep --exclude ^\\.?pruefung\\.json"' in text
    assert 'keep_upload="$keep ' in text


def test_script_has_no_token_output_and_fixed_numbers():
    """Token nie ausgeben; Fenster, Takt und Nachlauf kommen aus abruf.json, nicht fest."""
    text = SCRIPT.read_text("utf-8")
    assert "echo $token" not in text and "$token\\n" not in text
    for value in ("'08:00'", "'23:00'", "90"):
        assert value not in text
    assert "const ABRUF_URL = 'https://politmap.ch/data/abruf.json';" in text
    assert "'timeout' => 10" in text
