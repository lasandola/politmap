"""Überwachung: Frische pro Rat (deploy/freshness.py, M8)."""

import json
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from deploy.freshness import (
    ApiError,
    Settings,
    check,
    last_slot,
    load_settings,
    schedule_int,
    session_days,
)

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = Settings("Europe/Zurich", ("07:00", "13:30", "20:30"), 90)
# Wintersession (Testdaten): 1. bis 18.12.2026, beide Räte
SESSIONS = [
    {"council": "nr", "id": "5216", "start": "2026-12-01", "end": "2026-12-18", "lastVote": None},
    {"council": "sr", "id": "5216", "start": "2026-12-01", "end": "2026-12-18", "lastVote": None},
]
ABRUF = {"sessions": SESSIONS}
SHA = "a" * 40


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def tag(council: str, when: str, leg: int = 52) -> str:
    return f"daten-{council}-leg{leg}-{utc(when):%Y%m%dT%H%M%SZ}"


class FakeApi:
    def __init__(self, runs=(), jobs=None, releases=(), fail=False):
        self._runs, self._jobs, self._releases, self.fail = list(runs), jobs or {}, releases, fail
        self.calls: list[str] = []

    def runs(self, since):
        self.calls.append(f"runs {since:%Y-%m-%dT%H:%M}")
        if self.fail:
            raise ApiError("nicht erreichbar")
        return [r for r in self._runs if utc(r["created_at"][:-1]) >= since]

    def jobs(self, run_id):
        self.calls.append(f"jobs {run_id}")
        return [{"name": n, "conclusion": c} for n, c in self._jobs.get(run_id, {}).items()]

    def releases(self):
        self.calls.append("releases")
        return list(self._releases)


def run(run_id: int, created: str, sha: str = SHA) -> dict:
    return {"id": run_id, "created_at": created + "Z", "head_sha": sha}


def release(name: str, published: str, sha: str = SHA) -> dict:
    return {
        "tag_name": name,
        "published_at": published + "Z",
        "target_commitish": sha,
        "draft": False,
    }


def test_settings_match_yaml_reader(tmp_path):
    """deploy/ liest schedule.yaml ohne YAML-Bibliothek; Werte wie beim YAML-Leser."""
    import yaml

    path = ROOT / "config" / "schedule.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    settings = load_settings(path)
    assert settings.timezone == data["timezone"]
    assert list(settings.session_times) == data["session_times"]
    assert settings.online_delay_minutes == data["monitoring"]["online_delay_minutes"]
    # Block monitoring seit 1.2.0 (M8); spätere Versionen ergänzen andere Blöcke (1.3.0: recheck)
    assert tuple(int(x) for x in data["version"].split(".")) >= (1, 2, 0)
    other = tmp_path / "s.yaml"
    other.write_text("releases:\n  online_delay_minutes: 5\nmonitoring:\n  # x\n  x: 1\n")
    with pytest.raises(ValueError):
        schedule_int("monitoring", "online_delay_minutes", other)
    other.write_text('timezone: Europe/Zurich\nsession_times: ["7:00"]\n')
    with pytest.raises(ValueError):
        load_settings(other)


def test_monitoring_tolerance_not_in_export():
    from pipeline.schedule import export_info, load_schedule

    assert "online_delay" not in json.dumps(export_info(load_schedule()))


def test_session_days_match_pipeline_schedule():
    """Sessionstage wie der Zeitplan (pipeline/schedule.py due_sessions), auch der Tag danach."""
    from pipeline.schedule import due_sessions

    sessions = [{"council": "nr", "start": "2026-12-01", "end": "2026-12-03"}]
    days = session_days(sessions, "nr")
    for offset in range(-2, 7):
        day = date(2026, 12, 1) + timedelta(days=offset)
        assert (day in days) == bool(due_sessions(sessions, day)), day
    assert session_days(sessions, "sr") == set()


def test_last_slot_respects_delay_and_session_days():
    days = session_days(SESSIONS, "sr")
    # 13:40 Zürich (12:40 UTC): 13:30 ist noch nicht fällig, also 07:00
    assert last_slot(days, SETTINGS, utc("2026-12-16T12:40")) == utc("2026-12-16T06:00")
    # 15:00 Zürich: 13:30 fällig
    assert last_slot(days, SETTINGS, utc("2026-12-16T14:00")) == utc("2026-12-16T12:30")
    # 07:10 Zürich: der Abend davor (20:30)
    assert last_slot(days, SETTINGS, utc("2026-12-17T06:10")) == utc("2026-12-16T19:30")
    # Erster Sessionstag vor 08:30: noch kein fälliger Termin
    assert last_slot(days, SETTINGS, utc("2026-12-01T06:30")) is None
    # Tag nach Sessionsende (Schlusslauf) zählt, der Tag danach nicht mehr
    assert last_slot(days, SETTINGS, utc("2026-12-19T21:00")) == utc("2026-12-19T19:30")
    assert last_slot(days, SETTINGS, utc("2026-12-21T12:00")) is None


def test_release_after_slot_online_is_fresh():
    status = {"releases": [tag("nr", "2026-12-16T12:34"), tag("sr", "2026-12-16T12:33")]}
    api = FakeApi(releases=[release(status["releases"][0], "2026-12-16T12:40")])
    result = check(status, ABRUF, SETTINGS, utc("2026-12-16T14:30"), api)
    assert result.errors == [] and len(result.lines) == 2
    assert all("online (Release vom 16.12. 13:3" in line for line in result.lines)
    assert not any(c.startswith("jobs") for c in api.calls)  # Jobs nur, wenn nötig


def test_council_standing_still_is_reported():
    """Ständerat seit dem Vorabend ohne grünen Abruf (Befund sperrt): rot, Nationalrat grün."""
    status = {"releases": [tag("nr", "2026-12-17T06:03"), tag("sr", "2026-12-16T19:31")]}
    runs = [run(7, "2026-12-17T06:00:03"), run(8, "2026-12-17T12:30:02")]
    jobs = {
        7: {"nr Legislatur 52 / run": "success", "sr Legislatur 52 / run": "failure"},
        8: {"nr Legislatur 52 / run": "success", "sr Legislatur 52 / run": "failure"},
    }
    result = check(status, ABRUF, SETTINGS, utc("2026-12-17T14:00"), FakeApi(runs, jobs))
    (error,) = result.errors
    assert error.startswith("Rat sr, Termin 17.12. 13:30 nicht online")
    assert "16.12. 20:31" in error
    assert result.lines == ["Rat nr, Termin 17.12. 13:30: online (Lauf 8 grün, Daten "
                            "unverändert seit dem Release online)"]  # fmt: skip


def test_green_run_without_new_votes_counts():
    """Ohne neue Abstimmungen entsteht kein Release: der grüne Job belegt den Termin."""
    status = {"releases": [tag("nr", "2026-12-16T12:34"), tag("sr", "2026-12-16T12:33")]}
    runs = [run(5, "2026-12-16T19:30:03")]
    jobs = {5: {"nr Legislatur 52 / run": "success", "sr Legislatur 52 / run": "success",
                "nr Legislatur 52 / release": "skipped"}}  # fmt: skip
    result = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(runs, jobs))
    assert result.errors == []


def test_failed_release_job_does_not_count():
    status = {"releases": [tag("nr", "2026-12-16T12:34"), tag("sr", "2026-12-16T19:33")]}
    runs = [run(5, "2026-12-16T19:30:03")]
    jobs = {5: {"nr Legislatur 52 / run": "success", "nr Legislatur 52 / release": "failure",
                "sr Legislatur 52 / run": "success"}}  # fmt: skip
    result = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(runs, jobs))
    (error,) = result.errors
    assert error.startswith("Rat nr, Termin 16.12. 20:30 nicht online")


def test_published_release_missing_online_is_reported_after_delay():
    """Release veröffentlicht, Website nicht hochgeladen: rot erst nach der Toleranz."""
    old = tag("sr", "2026-12-16T12:33")
    new = tag("sr", "2026-12-16T19:33")
    status = {"releases": [tag("nr", "2026-12-16T19:34"), old]}
    runs = [run(5, "2026-12-16T19:30:03")]
    jobs = {5: {"sr Legislatur 52 / run": "success", "sr Legislatur 52 / release": "success"}}
    rels = [release(new, "2026-12-16T19:34")]
    late = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(runs, jobs, rels))
    (error,) = late.errors
    assert error == f"Rat sr, Termin 16.12. 20:30: Release {new} veröffentlicht, aber nicht online"
    # Release aus einem anderen Lauf (Branch, anderer Commit) zählt nicht
    other = [release(new, "2026-12-16T19:34", sha="b" * 40)]
    fine = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(runs, jobs, other))
    assert fine.errors == []
    # Release jünger als die Toleranz (Upload läuft noch): nicht melden
    fresh = [release(tag("sr", "2026-12-17T05:33"), "2026-12-17T05:34")]
    runs.append(run(6, "2026-12-17T05:30:03"))
    soon = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(runs, jobs, fresh))
    assert soon.errors == []


def test_api_unreadable_falls_back_to_status():
    status = {"releases": [tag("nr", "2026-12-16T12:34"), tag("sr", "2026-12-16T12:33")]}
    ok = check(status, ABRUF, SETTINGS, utc("2026-12-16T14:30"), FakeApi(fail=True))
    assert ok.errors == [] and len(ok.warnings) == 1 and "nicht lesbar" in ok.warnings[0]
    stale = check(status, ABRUF, SETTINGS, utc("2026-12-17T06:10"), FakeApi(fail=True))
    assert len(stale.errors) == 2


def test_only_councils_with_session_and_outside_sessions_nothing():
    status = {"releases": [tag("nr", "2026-12-16T12:34"), tag("sr", "2026-11-01T06:03")]}
    nr_only = {"sessions": [SESSIONS[0]]}
    result = check(status, nr_only, SETTINGS, utc("2026-12-16T14:30"), FakeApi())
    assert result.errors == [] and [line[:6] for line in result.lines] == ["Rat nr"]
    none = check(status, {"sessions": []}, SETTINGS, utc("2026-12-16T14:30"), FakeApi())
    assert none.errors == [] and "Keine laufende Session" in none.lines[0]
    broken = check(status, {}, SETTINGS, utc("2026-12-16T14:30"), FakeApi())
    assert broken.errors and "abruf.json" in broken.errors[0]
    empty = check({"releases": []}, ABRUF, SETTINGS, utc("2026-12-16T14:30"), FakeApi())
    assert empty.errors == ["status.json nennt keinen Legislatur-Release"]


def test_cli_runs_with_deploy_and_config_only(tmp_path):
    """Überwachung: nur deploy/ und config/, python3 ohne uv und ohne Netz (API nicht lesbar)."""
    for path in (ROOT / "deploy").glob("*.py"):
        (tmp_path / "deploy").mkdir(exist_ok=True)
        (tmp_path / "deploy" / path.name).write_bytes(path.read_bytes())
    (tmp_path / "config").mkdir()
    schedule = (ROOT / "config" / "schedule.yaml").read_bytes()
    (tmp_path / "config" / "schedule.yaml").write_bytes(schedule)
    status = tmp_path / "status.json"
    abruf = tmp_path / "abruf.json"
    status.write_text(json.dumps({"releases": [tag("nr", "2026-12-16T12:34")]}), "utf-8")
    abruf.write_text(json.dumps({"sessions": [SESSIONS[0]]}), "utf-8")
    env = {"PATH": "/usr/bin:/bin", "GITHUB_API_URL": "http://127.0.0.1:9", "GH_TOKEN": "x",
           "GITHUB_REPOSITORY": "o/r"}  # fmt: skip
    cmd = [sys.executable, "-S", "-m", "deploy", "freshness", "--status", str(status)]
    cmd += ["--abruf", str(abruf), "--now", "2026-12-16T14:30:00+00:00"]
    ok = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "::warning title=Frische::GitHub-API nicht lesbar" in ok.stdout
    late = [*cmd[:-1], "2026-12-17T06:10:00+00:00"]
    bad = subprocess.run(late, cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert bad.returncode == 1 and "::error title=Frische::Rat nr" in bad.stdout
    abruf.write_text("<html>", "utf-8")
    broken = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert broken.returncode == 1 and "abruf.json der Website nicht lesbar" in broken.stdout


def test_monitoring_workflow_checks_freshness_after_every_fixed_slot():
    import yaml

    def load(name):
        return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text("utf-8"))

    mon = load("ueberwachung.yml")
    job = mon["jobs"]["site"]
    assert job["permissions"] == {"contents": "read", "actions": "read"}
    assert set(job["steps"][0]["with"]["sparse-checkout"].split()) == {"deploy", "config"}
    step = next(s for s in job["steps"] if s.get("name") == "Frische pro Rat")
    assert "python3 -m deploy freshness" in step["run"] and "abruf.json" in step["run"]
    assert "DEPLOY_PAUSED" in str(step["env"])
    zeitplan = load("zeitplan.yml")["jobs"]["ueberwachung"]
    assert zeitplan["permissions"] == {"contents": "read", "actions": "read"}
    # Im Zeitplan nur 07:00 (R4); jeden festen Termin prüft check in deploy.yml nach dem Upload
    assert zeitplan["if"] == "always() && inputs.slot == '07:00'"
    check_job = load("deploy.yml")["jobs"]["check"]
    assert check_job["permissions"] == {"contents": "read", "actions": "read"}
    assert "run_started_at" in check_job["with"]["schedule_start"]


def test_after_upload_the_uploaded_slot_counts():
    """R4: Nach dem Upload des Zeitplans von 13:30 (check in deploy.yml, 13:50) zählt 13:30, nicht
    07:00: Ein Rat, dessen Abruf um 13:30 scheiterte, ist sofort gemeldet."""
    days = session_days(SESSIONS, "sr")
    now, start = utc("2026-12-17T12:50"), utc("2026-12-17T12:30:04")
    assert last_slot(days, SETTINGS, now) == utc("2026-12-17T06:00")  # mit Toleranz
    assert last_slot(days, SETTINGS, now, start) == utc("2026-12-17T12:30")
    # Lauf aus «Prüfen» um 15:45: letzter Termin davor (13:30); nachts der Abend davor
    later = utc("2026-12-17T15:00")
    assert last_slot(days, SETTINGS, later, utc("2026-12-17T14:45")) == utc("2026-12-17T12:30")
    assert last_slot(days, SETTINGS, utc("2026-12-17T23:20"), utc("2026-12-17T23:05")) == utc(
        "2026-12-17T19:30"
    )
    # Start in der Zukunft (Uhr des Runners): höchstens jetzt
    assert last_slot(days, SETTINGS, now, utc("2026-12-17T19:40")) == utc("2026-12-17T12:30")
    # Erster Sessionstag, Lauf von 07:00: 07:00 zählt sofort
    first = session_days(SESSIONS, "nr")
    assert last_slot(first, SETTINGS, utc("2026-12-01T06:20"), utc("2026-12-01T06:00:03")) == (
        utc("2026-12-01T06:00")
    )

    status = {"releases": [tag("nr", "2026-12-17T12:30:10"), tag("sr", "2026-12-17T06:00:09")]}
    runs = [run(7, "2026-12-17T06:00:03"), run(8, "2026-12-17T12:30:04")]
    jobs = {
        7: {"nr Legislatur 52 / run": "success", "sr Legislatur 52 / run": "success"},
        8: {"nr Legislatur 52 / run": "success", "nr Legislatur 52 / release": "success",
            "sr Legislatur 52 / run": "failure"},
    }  # fmt: skip
    rels = [release(status["releases"][0], "2026-12-17T12:45")]
    after = check(status, ABRUF, SETTINGS, now, FakeApi(runs, jobs, rels), start)
    (error,) = after.errors
    assert error.startswith("Rat sr, Termin 17.12. 13:30 nicht online")
    assert after.lines == ["Rat nr, Termin 17.12. 13:30: online (Release vom 17.12. 13:30 online)"]
    # Ohne Start (Toleranz): erst 07:00 geprüft, der Ausfall fiele erst um 20:30 auf
    assert check(status, ABRUF, SETTINGS, now, FakeApi(runs, jobs, rels)).errors == []
    # Ohne neue Abstimmungen (grüner Job, kein Release): auch nach dem Upload online
    jobs[8]["sr Legislatur 52 / run"] = "success"
    fine = check(status, ABRUF, SETTINGS, now, FakeApi(runs, jobs, rels), start)
    assert fine.errors == []


def test_cli_schedule_start(tmp_path):
    status, abruf = tmp_path / "status.json", tmp_path / "abruf.json"
    status.write_text(json.dumps({"releases": [tag("nr", "2026-12-17T06:00:09")]}), "utf-8")
    abruf.write_text(json.dumps({"sessions": [SESSIONS[0]]}), "utf-8")
    env = {"PATH": "/usr/bin:/bin", "GITHUB_API_URL": "http://127.0.0.1:9", "GH_TOKEN": "x",
           "GITHUB_REPOSITORY": "o/r"}  # fmt: skip
    cmd = [sys.executable, "-m", "deploy", "freshness", "--status", str(status), "--abruf",
           str(abruf), "--now", "2026-12-17T12:50:00+00:00"]  # fmt: skip

    def call(*extra):
        return subprocess.run([*cmd, *extra], cwd=ROOT, env=env, capture_output=True, text=True)

    assert call().returncode == 0  # 07:00 mit Toleranz: Release online
    late = call("--schedule-start", "2026-12-17T12:30:04Z")
    assert late.returncode == 1 and "Termin 17.12. 13:30 nicht online" in late.stdout
    assert "Nach dem Upload des Zeitplan-Laufs von 2026-12-17T12:30Z" in late.stdout
    empty = call("--schedule-start", "")  # Push, von Hand: wie ohne
    assert empty.returncode == 0 and "Nach dem Upload" not in empty.stdout
    bad = call("--schedule-start", "gestern")
    assert bad.returncode == 0 and "::warning title=Frische::Start des Zeitplan-Laufs" in bad.stdout
