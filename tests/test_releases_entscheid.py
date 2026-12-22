"""Suche nach dem richtigen Release und Entscheide der Workflows (deploy/releases.py,
deploy/entscheid.py, M9.12), mit nachgestellten Antworten der GitHub-API."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from deploy import entscheid as en
from deploy import releases as rel

ROOT = Path(__file__).resolve().parent.parent
SHA = "a" * 40


def release(tag, published, target="main", draft=False, assets=(), created="2026-12-01T00:00:00Z"):
    return {
        "tag_name": tag,
        "published_at": published,
        "created_at": created,
        "target_commitish": target,
        "draft": draft,
        "prerelease": True,
        "assets": [{"name": a} for a in assets],
    }


OLD = release("daten-nr-leg52-20261216T060000Z", "2026-12-18T09:00:00Z")  # spät veröffentlicht
NEW = release("daten-nr-leg52-20261217T060000Z", "2026-12-17T06:10:00Z", SHA)
BRANCH = release("daten-nr-leg52-20261218T060000Z", "2026-12-18T10:00:00Z", "claude/x")
LEG51 = release("daten-nr-leg51-20261219T060000Z", "2026-12-19T06:00:00Z")
SESSION = release("daten-nr-5216-20261219T070000Z", "2026-12-19T07:00:00Z")
SR = release(
    "daten-sr-leg52-20261217T060100Z", "2026-12-17T06:11:00Z", SHA, assets=[rel.VOTES_FILE]
)
DRAFT = release("daten-sr-leg52-20261220T060000Z", None, draft=True, created="2026-12-20T06:00:00Z")
SITE = [release(f"website-2026121{d}T080000Z", f"2026-12-1{d}T08:00:00Z") for d in (3, 5, 4)]
ALL = [OLD, NEW, BRANCH, LEG51, SESSION, SR, *SITE]


def is_main(target):
    return target in ("main", SHA)


def api(answers):
    """get wie gh_json; ohne passende Antwort ApiError. calls: gelesene Pfade."""

    def get(path):
        get.calls.append(path)
        if path not in answers:
            raise rel.ApiError(path)
        return answers[path]

    get.calls = []
    return get


def pages(*lists):
    return {f"releases?per_page=100&page={i}": x for i, x in enumerate([*lists, []], 1)}


# --- Suche -----------------------------------------------------------------------------------


def test_published_reads_pages_on_demand_without_drafts():
    get = api(pages([DRAFT, SESSION], [OLD]))
    assert list(rel.published(get)) == [SESSION, OLD]
    assert len(get.calls) == 3
    get = api(pages([SESSION], [OLD]))
    assert next(rel.published(get)) == SESSION
    assert len(get.calls) == 1
    with pytest.raises(rel.ApiError):
        list(rel.published(api({"releases?per_page=100&page=1": [OLD]})))


def test_website_newest_per_legislature_by_tag_only_from_main():
    # nach dem Abruf (Tag), nicht nach published_at; BRANCH wäre neuer, stammt aber nicht aus main
    tags = [LEG51["tag_name"], NEW["tag_name"], SR["tag_name"]]
    assert rel.website(ALL, is_main=is_main) == tags


def test_website_only_chosen_tags():
    assert rel.website(ALL, f"{SR['tag_name']} {OLD['tag_name']}", is_main) == [
        OLD["tag_name"],
        SR["tag_name"],
    ]
    for bad in (BRANCH["tag_name"], "daten-nr-leg52-2026.*", "gibt-es-nicht"):
        with pytest.raises(ValueError, match="fehlt oder stammt nicht aus main"):
            rel.website(ALL, bad, is_main)


def test_newest_is_last_published_also_from_branches():
    assert rel.newest(ALL, "daten-nr-leg52-") == BRANCH["tag_name"]
    assert rel.newest([OLD, NEW], "daten-nr-leg52-") == OLD["tag_name"]
    assert rel.newest(ALL, "daten-nr-") == SESSION["tag_name"]
    assert rel.newest(ALL, "daten-nr-leg5-") == ""


def test_precheck_newest_legislature_then_published():
    assert rel.precheck(ALL) == [("nr", BRANCH["tag_name"], False), ("sr", SR["tag_name"], True)]
    assert rel.precheck([]) == [("nr", "", False), ("sr", "", False)]


def test_releases_of_a_run_need_its_commit_and_start():
    get = api({"actions/runs/7": {"run_started_at": "2026-12-17T06:00:00Z"}, **pages(ALL)})
    assert rel.of_run("7", SHA, get) == [NEW["tag_name"], SR["tag_name"]]
    late = api({"actions/runs/7": {"run_started_at": "2026-12-17T06:10:30Z"}, **pages(ALL)})
    assert rel.of_run("7", SHA, late) == [SR["tag_name"]]
    for answers, reason in (
        ({"actions/runs/7": {"run_started_at": None}}, "Startzeit"),
        ({"actions/runs/7": {"run_started_at": "2026-12-17T06:00:00Z"}}, "^Releases nicht"),
        (pages(ALL), "^Dieser Lauf nicht"),
    ):
        with pytest.raises(rel.Unreadable, match=reason):
            rel.of_run("7", SHA, api(answers))


def test_packages_newest_first():
    assert rel.packages([*ALL, release("website-x", "2027-01-01T00:00:00Z")], 2) == [
        "website-20261215T080000Z",
        "website-20261214T080000Z",
    ]


# --- Website -----------------------------------------------------------------------------------

TAGS = [NEW["tag_name"], SR["tag_name"]]
FP = en.fingerprint(TAGS, ["t"])
START = "2026-12-22T06:00:00Z"


def website(tags=TAGS, live=None, data_jobs=1, **kw):
    args = {
        "event": "push",
        "force": False,
        "has_host": True,
        "source": "",
        "source_result": "",
        "source_started": "",
        "source_data_jobs": lambda: data_jobs,
        "trees": lambda: ["t"],
        "live": lambda: live or {},
    }
    return en.website(tags, **{**args, **kw})


ONLINE = {"deployedAt": "x", "checkedAt": "alt", "fingerprint": FP, "releases": TAGS}
ZEITPLAN = {
    "event": "workflow_run",
    "source": "Zeitplan",
    "source_result": "success",
    "source_started": START,
}


def test_website_skips_without_release_host_or_data():
    assert website([]).mode == "skip"
    assert website(has_host=False).mode == "skip"
    assert website(has_host=False, event="workflow_dispatch").mode == "full"
    result = website(live={"fingerprint": "alt"}, data_jobs=0, **ZEITPLAN)
    assert (result.mode, result.outputs) == ("skip", {})


def test_website_new_state_is_built():
    result = website(live={"fingerprint": "alt", "checkedAt": "gestern"})
    assert (result.mode, result.outputs) == (
        "full",
        {"fingerprint": FP, "checked_at": "gestern"},
    )
    assert website().outputs["checked_at"] == ""  # Website nicht lesbar: bauen
    assert website(live=ONLINE, force=True).mode == "full"


def test_website_same_state_refreshes_checked_at_only_after_green_schedule():
    assert website(live=ONLINE).mode == "skip"
    result = website(live=ONLINE, **ZEITPLAN)
    assert result.mode == "status"
    assert result.live == {**ONLINE, "checkedAt": START}
    assert list(result.live) == list(ONLINE)
    # Ein Rat rot: neue Releases des anderen zählen, checkedAt bleibt
    red = {**ZEITPLAN, "source_result": "failure"}
    assert website(live=ONLINE, **red).mode == "skip"
    assert website(live={**ONLINE, "fingerprint": "alt"}, **red).outputs["checked_at"] == "alt"


def test_data_jobs_counts_green_runs_only():
    jobs = [
        {"name": "nr Legislatur 52 / run", "conclusion": "success"},
        {"name": "sr Legislatur 52 / run", "conclusion": "failure"},
        {"name": "nr Legislatur 52 / release", "conclusion": "success"},
        {"name": "Störungen / melden", "conclusion": "success"},
    ]
    assert en.data_jobs(jobs) == 1


# --- Rollback, Termin, Prüfen ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "ok"),
    [
        ({}, True),
        ({"path": ".github/workflows/deploy.yml@refs/heads/main"}, True),
        ({"path": ".github/workflows/ci.yml"}, False),
        ({"head_branch": "claude/x"}, False),
        ({"conclusion": "cancelled"}, False),
        ({"conclusion": None}, False),
    ],
)
def test_rollback_only_green_website_run_on_main(change, ok):
    run = {"path": ".github/workflows/deploy.yml", "head_branch": "main", "conclusion": "success"}
    assert (en.rollback_problem("12", api({"actions/runs/12": {**run, **change}})) == "") is ok


def test_rollback_rejects_text_and_unknown_run():
    get = api({})
    for bad in ("", "12 ", "12/jobs", "-1", "x"):
        assert "keine Zahl" in en.rollback_problem(bad, get)
    assert get.calls == []
    assert "nicht lesbar" in en.rollback_problem("12", get)


def _jobs(name, conclusion="success"):
    return {"jobs": [{"name": name, "conclusion": conclusion}]}


def test_slot_done_by_other_run_with_data():
    path = f"{en.ZEITPLAN_RUNS}?created=>=2026-12-22T06:00:00Z&status=success&per_page=20"
    jobs = "actions/runs/{}/jobs?per_page=100"
    answers = {
        path: {"workflow_runs": [{"id": 3}, {"id": 2}, {"id": 1}]},
        jobs.format(2): _jobs("plan"),
        jobs.format(1): _jobs("nr Legislatur 52 / run"),
    }
    assert en.slot_done_by("2026-12-22T06:00:00Z", "3", api(answers)) == "1"
    answers[jobs.format(1)] = _jobs("nr Legislatur 52 / run", "failure")
    assert en.slot_done_by("2026-12-22T06:00:00Z", "3", api(answers)) == ""
    with pytest.raises(rel.ApiError):  # unlesbar: der Schritt wird rot, wie bisher
        en.slot_done_by("2026-12-22T06:00:00Z", "3", api({}))


def _pruefen(last=None, active=(), releases=()):
    runs = [{"status": s} for s in ("completed", *active)]
    return api(
        {
            f"{en.ZEITPLAN_RUNS}?per_page=20": {"workflow_runs": runs},
            f"{en.ZEITPLAN_RUNS}?status=completed&per_page=1": {
                "workflow_runs": [last] if last else []
            },
            **pages(list(releases)),
        }
    )


def test_pruefen_stops_while_schedule_runs_or_after_futile_start():
    last = {
        "display_title": en.FROM_CHECK,
        "conclusion": "success",
        "run_started_at": "2026-12-19T06:30:00Z",
    }
    assert en.pruefen_stop(_pruefen()) == ""
    assert "läuft oder wartet" in en.pruefen_stop(_pruefen(active=["queued"]))
    assert "war rot" in en.pruefen_stop(_pruefen({**last, "conclusion": "failure"}))
    assert en.pruefen_stop(_pruefen({**last, "conclusion": "cancelled"})) == ""
    assert en.pruefen_stop(_pruefen({**last, "display_title": "Zeitplan 07:00"})) == ""
    assert "keinen neuen Release" in en.pruefen_stop(_pruefen(last, releases=[LEG51, *SITE]))
    assert en.pruefen_stop(_pruefen(last, releases=[LEG51, SESSION])) == ""
    assert "nichts geprüft" in en.pruefen_stop(api({}))


def test_pruefen_starts_schedule_only_on_main_and_when_free():
    main = "refs/heads/main"
    assert en.start_stop(main, _pruefen()) == ""
    assert "nicht auf main" in en.start_stop("refs/heads/x", api({}))
    assert "läuft oder wartet" in en.start_stop(main, _pruefen(active=["in_progress"]))
    assert "nicht lesbar" in en.start_stop(main, api({}))


# --- Aufruf wie im Workflow --------------------------------------------------------------------


def cli(tmp_path, answers, *args, **env):
    """python3 -m deploy … ohne Pakete, mit einem gh, das aus answers.json antwortet."""
    (tmp_path / "answers.json").write_text(json.dumps(answers))
    gh = tmp_path / "gh"
    gh.write_text(
        f"#!{sys.executable}\nimport json, sys\n"
        f"a = json.load(open({str(tmp_path / 'answers.json')!r}))\n"
        "key = sys.argv[2].removeprefix('repos/o/r/')\n"
        "if key not in a: sys.exit('gh: Server Error (HTTP 502)')\n"
        "print(json.dumps(a[key]))\n"
    )
    gh.chmod(0o755)
    out, summary = tmp_path / "out", tmp_path / "summary"
    out.write_text("")
    summary.write_text("")
    run = subprocess.run(
        [sys.executable, "-S", "-m", "deploy", *args],
        cwd=ROOT,
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "GITHUB_REPOSITORY": "o/r",
            "GITHUB_OUTPUT": str(out),
            "GITHUB_STEP_SUMMARY": str(summary),
            **env,
        },
        capture_output=True,
        text=True,
        check=False,
    )
    return run, out.read_text(), summary.read_text()


def test_cli_releases(tmp_path):
    answers = {**pages(ALL), "actions/runs/7": {"run_started_at": "2026-12-17T06:00:00Z"}}
    run, _, _ = cli(tmp_path, answers, "releases", "neuster", "--prefix", "daten-sr-")
    assert run.stdout == SR["tag_name"] + "\n"
    run, _, _ = cli(tmp_path, answers, "releases", "neuster", "--prefix", "daten-x-")
    assert (run.returncode, run.stdout) == (0, "")
    run, _, _ = cli(tmp_path, answers, "releases", "vorabfrage")
    assert run.stdout == f"nr|{BRANCH['tag_name']}|false\nsr|{SR['tag_name']}|true\n"
    run, _, _ = cli(tmp_path, answers, "releases", "website", "--council", "nr", "--only=")
    assert run.stdout == OLD["tag_name"] + "\n"  # NEW: git kennt den Commit nicht
    run, _, _ = cli(tmp_path, answers, "releases", "dieser-lauf", "--run", "7", "--commit", SHA)
    assert run.stdout == f"{NEW['tag_name']} {SR['tag_name']}\n"
    # API gestört: Exit 1, nichts auf stdout, Meldung von gh für `deploy klasse` im Log
    run, _, _ = cli(tmp_path, {}, "releases", "website")
    assert (run.returncode, run.stdout) == (1, "")
    assert "HTTP 502" in run.stderr
    run, _, _ = cli(tmp_path, {}, "releases", "dieser-lauf", "--run", "7", "--commit", SHA)
    assert (run.returncode, run.stdout) == (rel.STOP, "Dieser Lauf nicht lesbar\n")
    run, _, _ = cli(tmp_path, {}, "releases", "vorabfrage")
    assert (run.returncode, run.stdout) == (rel.STOP, "")


def test_cli_entscheid(tmp_path):
    args = ("entscheid", "website", "--status-out", str(tmp_path / "s" / "status.json"))
    run, out, summary = cli(tmp_path, {}, *args, *TAGS, EVENT="push", HAS_HOST="false")
    assert run.returncode == 0 and out == "mode=skip\n" and "METANET_HOST" in summary
    run, out, _ = cli(tmp_path, {}, *args, *TAGS, EVENT="push", HAS_HOST="true")
    assert out.startswith("fingerprint=") and out.endswith("\nchecked_at=\nmode=full\n")
    run, out, _ = cli(
        tmp_path, {}, *args, *TAGS, HAS_HOST="true", SOURCE="Zeitplan", SOURCE_RUN="5"
    )
    assert (run.returncode, out) == (1, "")  # Jobs nicht lesbar: rot, wie bisher
    run, _, _ = cli(tmp_path, {}, "entscheid", "rollback", "--run=x")
    assert run.returncode == 1 and run.stdout.startswith("::error::")
    run, out, summary = cli(tmp_path, {}, "entscheid", "pruefen", SLOT="09:15")
    assert (run.returncode, out) == (0, "go=false\n") and "Prüftermin 09:15" in summary
    run, _, _ = cli(tmp_path, {}, "entscheid", "zeitplan-start", GITHUB_REF="refs/heads/x")
    assert run.returncode == rel.STOP == 3


@pytest.mark.parametrize(
    ("workflow", "job", "step", "before"),
    [
        ("pruefen.yml", "pruefen", "Letzten Stand laden", "while IFS"),
        ("pruefen.yml", "pruefen", "Zeitplan starten", "if gh workflow"),
        ("zeitplan.yml", "texte", "Neue Daten, KI-Texte starten", 'if [ -z "$new"'),
        ("zeitplan.yml", "website", "Neuer Release, Website starten", 'if [ -z "$new"'),
    ],
)
def test_step_is_green_only_for_a_decision(tmp_path, workflow, job, step, before):
    """Der Schritt bis zum Entscheid mit einem python3, das mit dem Code endet: 3 grün und fertig,
    0 weiter, 1 (Traceback) und 2 (Argumente) rot."""
    wf = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text("utf-8"))
    script = next(s["run"] for s in wf["jobs"][job]["steps"] if s.get("name") == step)
    script = script[: script.index(before)] + "echo WEITER\n"
    fake = tmp_path / "python3"
    for code, expected in ((0, (0, True)), (1, (1, False)), (2, (2, False)), (3, (0, False))):
        fake.write_text(f"#!/bin/sh\nexit {code}\n")
        fake.chmod(0o755)
        env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "HAS_SECRETS": "true", "MAX_NEW": "10",
               "PUBLISH": "direct", "GITHUB_STEP_SUMMARY": str(tmp_path / "sum")}  # fmt: skip
        run = subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env,
                             capture_output=True, text=True, check=False)  # fmt: skip
        assert (run.returncode, "WEITER" in run.stdout) == expected, (code, run.stderr)
