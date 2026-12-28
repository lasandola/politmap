"""Schnittstelle der Parlamentsdienste abgeschaltet: Pause und Nachholen (deploy/parlament.py)."""

import json
import os
import subprocess
import sys
from argparse import Namespace
from datetime import UTC, datetime
from http.client import RemoteDisconnected
from pathlib import Path

import pytest
import yaml

from deploy import entscheid
from deploy import parlament as pl
from deploy import stoerung as st
from deploy.releases import ApiError
from pipeline import cli
from pipeline.schedule import last_due, weekly_slot

ROOT = Path(__file__).resolve().parent.parent
CFG = st.load_config()
NOTICE = "<h1>Besten Dank</h1><p>Wir sind im 2027 wieder erreichbar.</p>"
RUN = st.Run("zeitplan.yml", 7, "https://example.org/7", 1, datetime(2026, 12, 28, 12, tzinfo=UTC))


def answers(*items):
    left = list(items)

    def get(url, timeout):
        item = left.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return get


@pytest.mark.parametrize(
    ("items", "expected", "waits"),
    [
        ([(200, "{}")], pl.ON, 0),
        ([(200, NOTICE)], pl.ON, 0),  # nur eine Ablehnung zählt als Hinweisseite
        ([(401, '{"error":"key"}')], pl.ON, 0),
        ([(403, "Access Denied")], pl.ON, 0),  # Sperre: der Abruf danach wird rot
        ([(403, NOTICE)], pl.OFF, 0),
        ([(503, NOTICE)], pl.OFF, 0),
        ([(502, ""), TimeoutError(), (401, "")], pl.ON, 2),
        ([(502, ""), OSError(), RemoteDisconnected()], pl.DOWN, 2),
    ],
)
def test_state(items, expected, waits):
    slept = []
    assert pl.state(CFG, answers(*items), slept.append) == expected
    assert len(slept) == waits


class Api:
    def __init__(self, issues=()):
        self.issues = {i["number"]: i for i in issues}
        self.comments = []

    def open_issues(self, label):
        return [i for i in self.issues.values() if i["state"] == "open"]

    def ensure_label(self, *args):
        pass

    def create_issue(self, title, body, labels):
        number = len(self.issues) + 1
        self.issues[number] = {"number": number, "title": title, "body": body, "state": "open"}
        return number

    def update_issue(self, number, **fields):
        self.issues[number].update(fields)

    def comment(self, number, text):
        self.comments.append(text)


def observe(tmp_path, result, workflow, jobs, pause=""):
    for i, b in enumerate(pl.befunde(result, pause)):
        st.write_befund(tmp_path, f"b{i}", b)
    return st.observe(CFG, workflow, jobs, st.read_befunde(tmp_path, CFG))


def job(name):
    return {"name": name, "status": "completed", "conclusion": "success", "steps": []}


@pytest.mark.parametrize("off", [pl.OFF, pl.DOWN])
def test_one_hint_while_off_closed_when_back(tmp_path, off):
    api = Api()
    for _ in range(3):
        st.report(CFG, api, observe(tmp_path, off, "zeitplan.yml", [job("plan")]), RUN)
    (issue,) = api.issues.values()
    assert issue["title"] == f"Hinweis: Parlamentsdienste {pl.LABELS[off]}"
    assert "sobald die Schnittstelle wieder antwortet" in issue["body"]
    assert "Metanet" not in issue["body"] and api.comments == []
    st.report(CFG, api, observe(tmp_path, pl.ON, "zeitplan.yml", [job("plan")]), RUN)
    assert issue["state"] == "closed"


def test_skipped_recheck_leaves_its_issue_open(tmp_path):
    body = '<!-- stoerung {"key": "nachkontrolle-nr:A", "count": 1} -->'
    api = Api([{"number": 1, "title": "x", "body": body, "state": "open"}])
    obs = observe(
        tmp_path, pl.OFF, "nachkontrolle.yml", [job("Nachkontrolle nr")], "nachkontrolle-nr"
    )
    st.schedule_retries(CFG, api, obs, RUN, None)
    st.report(CFG, api, obs, RUN)
    assert api.issues[1]["state"] == "open"
    assert len(api.issues) == 2  # dazu nur der Hinweis


# --- Nachholen ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-28T06:00:03", "2026-12-28T06:00"),  # Montag 07:00 Zürich
        ("2026-12-28T05:59:00", "2026-12-21T06:00"),
        ("2027-01-03T19:30:00", "2026-12-28T06:00"),
        ("2027-03-29T10:00:00", "2027-03-29T05:00"),  # Sommerzeit
        ("2027-03-28T10:00:00", "2027-03-22T06:00"),  # Umstellung in dieser Woche
    ],
)
def test_weekly_slot(now, expected):
    slot = weekly_slot(datetime.fromisoformat(now).replace(tzinfo=UTC), "07:00", 1)
    assert slot == datetime.fromisoformat(expected).replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-20T06:00:03", "2026-12-19T06:00"),  # Sonntag: Schlusslauf vom Samstag
        ("2026-12-21T06:00:03", "2026-12-21T06:00"),
        ("2027-01-02T12:30:03", "2026-12-28T06:00"),
    ],
)
def test_last_due_knows_closing_run(now, expected):
    now = datetime.fromisoformat(now).replace(tzinfo=UTC)
    slot = last_due(SESSIONS, now, ["07:00", "13:30", "20:30"], "07:00", 1)
    assert slot == datetime.fromisoformat(expected).replace(tzinfo=UTC)


def test_data_run_since():
    def get(path):
        if path.startswith(entscheid.ZEITPLAN_RUNS):
            return {"workflow_runs": [{"id": i, "display_title": titles.get(i)} for i in ids]}
        return {"jobs": jobs[int(path.split("/")[2])]}

    run = {"name": "nr Legislatur 52 / run", "conclusion": "success"}
    jobs = {
        1: [{"name": "plan", "conclusion": "failure"}],
        2: [{**run, "conclusion": "skipped"}],
        3: [{**run, "conclusion": "failure"}],
        9: [run],
    }
    titles = {4: "Zeitplan (von Hand)"}
    ids = [9, 4, 2, 1]
    assert entscheid.data_run_since("x", "9", get) == ""
    ids = [9, 3, 2, 1]
    assert entscheid.data_run_since("x", "9", get) == "3"  # roter Datenlauf zählt mit


SESSIONS = [
    {
        "id": 5216,
        "name": "Wintersession 2026",
        "legislature": 52,
        "start": "2026-11-30",
        "end": "2026-12-18",
    }
]


def due_lines(monkeypatch, capsys, now, slot):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(now).replace(tzinfo=UTC)

    monkeypatch.setattr("datetime.datetime", Clock)
    monkeypatch.setattr(cli.parl_ws, "sessions_from", lambda min_id: iter(SESSIONS))
    cli._due(Namespace(after_check=False, cron=None, slot=slot))
    return capsys.readouterr().out.splitlines()


def test_due_names_missed_weekly_run(monkeypatch, capsys):
    lines = due_lines(monkeypatch, capsys, "2027-01-02T12:30:03", "13:30")
    assert lines[1] == "last_due=2026-12-28T06:00:00Z" and lines[-1] == "[]"
    assert [j["refresh"] for j in json.loads(lines[2].removeprefix("catchup="))] == ["5216"] * 2


@pytest.mark.parametrize("now", ["2026-12-28T06:00:03", "2026-12-15T06:00:03"])
def test_due_without_catchup_when_something_is_due(monkeypatch, capsys, now):
    lines = due_lines(monkeypatch, capsys, now, "07:00")
    assert len(lines) == 2 and json.loads(lines[-1])


# --- Workflows ---------------------------------------------------------------------------------


def steps(name, job_id):
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text("utf-8"))
    return wf["jobs"][job_id]["steps"]


@pytest.mark.parametrize(
    ("missed", "expected", "text"),
    [
        ("echo", '[{"council": "nr"}]', "jetzt nachgeholt"),
        ("echo 5", "[]", "fällig: []"),
        ("exit 1", "[]", "::warning::Frühere Läufe nicht lesbar"),
    ],
)
def test_plan_step_catches_up(tmp_path, missed, expected, text):
    """Der Schritt des Zeitplans mit gestellten Antworten von monitor due und deploy entscheid."""
    (script,) = (s["run"] for s in steps("zeitplan.yml", "plan") if s.get("id") == "due")
    uv = "\n".join(
        [
            "planned=2027-01-02T12:30:00Z",
            "last_due=2026-12-28T06:00:00Z",
            'catchup=[{"council": "nr"}]',
            "[]",
        ]
    )
    fakes = {
        "uv": f"cat <<'X'\n{uv}\nX",
        "python3": f'case "$*" in *verpasst*) {missed} ;; *) echo ;; esac',
    }
    for name, body in fakes.items():
        (tmp_path / name).write_text(f"#!/bin/bash\n{body}\n")
        (tmp_path / name).chmod(0o755)
    out = tmp_path / "out"
    env = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "GITHUB_OUTPUT": str(out),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "TRIGGER": "",
        "SLOT": "13:30",
        "RUN_ID": "9",
    }
    run = subprocess.run(
        ["bash", "-e", "-c", script], env=env, capture_output=True, text=True, check=False
    )
    assert run.returncode == 0, run.stderr
    assert out.read_text() == f"jobs={expected}\n"
    assert text in run.stdout


@pytest.mark.parametrize(
    ("name", "job_id", "guarded"), [("zeitplan.yml", "plan", 3), ("nachkontrolle.yml", "rat", 3)]
)
def test_workflows_ask_first_without_key(name, job_id, guarded):
    all_steps = steps(name, job_id)
    index = next(i for i, s in enumerate(all_steps) if s.get("id") == "parlament")
    assert "env" not in all_steps[index] or "PARL_API_KEY" not in all_steps[index]["env"]
    on = "steps.parlament.outputs.api == 'an'"
    assert sum(s.get("if") == on for s in all_steps) == guarded
    before = all_steps[:index]
    assert all("PARL_API_KEY" not in (s.get("env") or {}) for s in before)


@pytest.mark.parametrize(
    ("api", "fresh", "red"),
    [
        (pl.OFF, "false", False),
        (pl.DOWN, "false", True),
        (pl.ON, "false", True),
        (pl.ON, "true", False),  # Rückkehr um 07:00: Abruf grün, Upload folgt
    ],
)
def test_monitoring_accepts_old_data_only_with_reason(tmp_path, api, fresh, red):
    (script,) = (s["run"] for s in steps("ueberwachung.yml", "site") if s.get("id") == "erreichbar")
    fakes = {
        "curl": """echo '{"deployedAt": "2020-01-01T00:00:00+00:00"}'""",
        "python3": f"echo Meldung; echo {api}",
    }
    for name, body in fakes.items():
        (tmp_path / name).write_text(f"#!/bin/bash\n{body}\n")
        (tmp_path / name).chmod(0o755)
    env = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "SITE_URL": "https://example.org",
        "MAX_AGE_DAYS": "8",
        "DATA_FRESH": fresh,
    }
    run = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, check=False)
    assert (run.returncode != 0) is red


def test_cli_never_fails(tmp_path, monkeypatch, capsys):
    from deploy.__main__ import main

    monkeypatch.setattr(pl, "state", lambda cfg: pl.OFF)
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    folder = tmp_path / "b"
    monkeypatch.setattr(sys, "argv", ["deploy", "parlament", "--befunde", str(folder)])
    assert main() == 0
    assert out.read_text() == "api=abgeschaltet\n"
    assert capsys.readouterr().out.splitlines()[-1] == "abgeschaltet"
    assert [b["state"] for b in st.read_befunde(folder, CFG)] == ["hint"]
    # Zwei Räte im selben Ordner (Artefakte zusammengeführt): kein Befund überschreibt den anderen
    for rat in ("nr", "sr"):
        monkeypatch.setattr(sys, "argv", [*sys.argv[:4], "--pause", f"nachkontrolle-{rat}"])
        assert main() == 0
    assert len(list(folder.glob("*.json"))) == 5


def test_verpasst_unreadable_is_an_error(monkeypatch):
    def fail(*_):
        raise ApiError("x")

    monkeypatch.setattr(entscheid, "data_run_since", fail)
    args = Namespace(mode="verpasst", since="x", run="1")
    assert entscheid.main(args, lambda *_: None) == 1
