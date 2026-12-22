"""Fehlerklassen und Störungen pro Ursache (deploy/stoerung.py, config/stoerungen.yaml, M6, M7)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from deploy import stoerung as st

ROOT = Path(__file__).resolve().parent.parent
CFG = st.load_config()
NOW = datetime(2026, 12, 17, 7, 30, tzinfo=UTC)


class FakeGitHub:
    """Nachgebaute API: Issues, Kommentare, Label, Jobs, Starts von Workflows."""

    def __init__(self, jobs=None, fail_dispatch=False):
        self.issues: dict[int, dict] = {}
        self.comments: list[tuple[int, str]] = []
        self.labels: set[str] = set()
        self.jobs = jobs or []
        self.dispatches: list[tuple[str, str, dict]] = []
        self.fail_dispatch = fail_dispatch
        self.next = 100

    def open_issues(self, label):
        return [
            dict(i) for i in self.issues.values() if i["state"] == "open" and label in i["labels"]
        ]

    def ensure_label(self, name, color, description):
        self.labels.add(name)

    def create_issue(self, title, body, labels):
        self.next += 1
        self.issues[self.next] = {
            "number": self.next,
            "title": title,
            "body": body,
            "labels": labels,
            "state": "open",
        }
        return self.next

    def comment(self, number, body):
        self.comments.append((number, body))

    def update_issue(self, number, **fields):
        self.issues[number].update(fields)

    def run_jobs(self, run_id):
        return self.jobs

    def dispatch(self, workflow, ref, inputs):
        if self.fail_dispatch:
            raise st.ApiError("HTTP 500", 500)
        self.dispatches.append((workflow, ref, inputs))


def run(workflow="deploy.yml", run_id=1, attempt=1, now=NOW):
    return st.Run(workflow, run_id, f"https://github.com/o/r/actions/runs/{run_id}", attempt, now)


def job(name, conclusion, failed_step=None):
    steps = [{"name": failed_step, "conclusion": "failure"}] if failed_step else []
    return {"name": name, "status": "completed", "conclusion": conclusion, "steps": steps}


# --- Konfiguration ---------------------------------------------------------------------------


def test_config_is_json_and_yaml_alike():
    path = ROOT / "config" / "stoerungen.yaml"
    assert yaml.safe_load(path.read_text("utf-8")) == st.load_config(path)
    assert CFG["version"] and CFG["retry_minutes"] == 30


def test_config_texts_carry_no_addresses_or_mentions():
    """Issues sind öffentlich: feste Texte ohne Adressen, Hostnamen oder Erwähnungen."""
    for reason in CFG["reasons"].values():
        for text in (reason["text"], reason["action"]):
            assert "@" not in text and "://" not in text
            assert "metanet.ch" not in text and "sario" not in text


def test_every_scope_target_and_area_is_known():
    targets = {s["retry"] for s in CFG["scopes"].values() if "retry" in s}
    assert targets == {"deploy.yml", "ueberwachung.yml", "texte.yml", "nachkontrolle.yml"}
    for target in targets:
        assert (ROOT / ".github" / "workflows" / target).exists()
        assert "retry" in CFG["workflows"][target]
    wf = yaml.safe_load((ROOT / ".github/workflows/nachversuch.yml").read_text("utf-8"))
    assert set(wf[True]["workflow_dispatch"]["inputs"]["workflow"]["options"]) == targets
    for name in CFG["workflows"]:
        assert (ROOT / ".github" / "workflows" / name).exists(), name
    for step, reason in CFG["steps"].items():
        assert reason in CFG["reasons"], step


def test_retry_inputs_exist_in_target_workflows():
    for target, spec in CFG["workflows"].items():
        if "retry" not in spec:
            continue
        wf = yaml.safe_load((ROOT / ".github" / "workflows" / target).read_text("utf-8"))
        inputs = set(wf[True]["workflow_dispatch"]["inputs"])
        assert "attempt" in inputs, target
        wanted = set(spec["retry"].get("keep", [])) | set(spec["retry"].get("set", {}))
        assert wanted <= inputs, target


# --- Klassen ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("area", "text", "code", "reason"),
    [
        ("upload", "Diagnose: TCP-Port 21 nicht erreichbar\nZielordner nicht lesbar: /", None,
         "hosting"),
        ("upload", "Diagnose:  1 Login incorrect\nZielordner nicht lesbar: /", None, "zugang"),
        ("upload", "::error::Erster Upload in /: Dort liegen Dateien", None, "ziel"),
        ("upload", "irgendetwas anderes", None, "fehler"),
        ("rauchtest", "curl: (7) Failed to connect\n::error title=Rauchtest::x nicht erreichbar",
         None, "hosting"),
        ("rauchtest", "curl: (22) The requested URL returned error: 404", None, "rauchtest"),
        ("rauchtest", "::error title=Rauchtest::https://x/data/a.json weicht vom Build ab", None,
         "fehler"),
        ("ueberwachung-erreichbar", "https://x/data/status.json nicht erreichbar", None, "hosting"),
        ("ueberwachung-erreichbar", "Datenstand seit 9 Tagen nicht erneuert", None, "anzeige"),
        ("ueberwachung-browser", "page.goto: net::ERR_CONNECTION_REFUSED at https://x/de/", None,
         "hosting"),
        ("ueberwachung-browser", "::error title=Anzeige::/de/: keine Kennzahlen sichtbar", None,
         "anzeige"),
        # R5: Anzeigefehler neben einem Ausfall bleibt A; Folgen eines Ausfalls bleiben B
        ("ueberwachung-browser", "::error title=Anzeige::https://x/de/: CSP blockiert script-src "
         "https://y/a.js\n::error title=Anzeige::/fr/: Status 503", None, "anzeige"),
        ("ueberwachung-browser", "::error title=Anzeige::https://x/fr/: Programmfehler: x is not "
         "defined\npage.goto: Timeout 60000ms exceeded.", None, "anzeige"),
        ("ueberwachung-browser", "::error title=Anzeige::/de/: Status 503\n::error title=Anzeige::"
         "/de/: App nicht gestartet, nur vorgerenderter Inhalt", None, "hosting"),
        ("ueberwachung-browser", "::error title=Anzeige::/de/: Status 502", None, "hosting"),
        ("rollback", "", None, "rollback"),
        ("ki-texte", "**Abbruch wegen eines technischen Fehlers:** EndpointError: 503", None,
         "anbieter"),
        ("ki-texte", "**Abbruch …:** SetupError: Modell fehlt", None, "vorabprobe"),
        ("ki-texte", "**Abbruch …:** KeyError (Einzelheiten im Log des Laufs)", None, "fehler"),
        ("push", "::error::Texte passen nicht mehr auf main (dieselben Dateien geändert).", None,
         "main_bewegt"),
        ("github", "", None, "github"),
        ("nachkontrolle", "", 2, "abruf"),
        ("nachkontrolle", "", 1, "nachkontrolle"),
    ],
)  # fmt: skip
def test_classify(area, text, code, reason):
    assert st.classify(CFG, area, text, code)[0] == reason


def test_unknown_area_is_an_error():
    with pytest.raises(ValueError, match="Prüfstelle"):
        st.classify(CFG, "gibt-es-nicht", "")


def test_klasse_b_first_attempt_is_green_with_retry():
    befund, lines, code = st.klasse(CFG, "website-upload", "upload", 1, "Zielordner nicht lesbar",
                                    None, [], {})  # fmt: skip
    assert code == 0 and befund["state"] == "retry" and befund["reason"] == "hosting"
    assert lines[0].startswith("::warning") and "30 Minuten" in lines[0]
    befund, lines, code = st.klasse(CFG, "website-upload", "upload", 2, "Zielordner nicht lesbar",
                                    None, [], {})  # fmt: skip
    assert code == 1 and befund["state"] == "fail" and lines[0].startswith("::error")


def test_klasse_a_is_always_red():
    for attempt in (1, 2):
        befund, lines, code = st.klasse(CFG, "website-upload", "upload", attempt, "Login failed",
                                        None, [], {})  # fmt: skip
        assert code == 1 and befund["state"] == "fail" and "Klasse A" in lines[0]


def test_klasse_cli_writes_befund_and_outputs(tmp_path):
    log = tmp_path / "upload.log"
    log.write_text("Diagnose: TCP-Port 21 nicht erreichbar\n", "utf-8")
    out, summary = tmp_path / "out.txt", tmp_path / "summary.md"
    env = {**os.environ, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary)}
    args = [sys.executable, "-m", "deploy", "klasse", "--scope", "website-upload", "--area",
            "upload", "--log", str(log), "--out", str(tmp_path / "befunde")]  # fmt: skip
    first = subprocess.run([*args, "--attempt", "1"], cwd=ROOT, env=env, capture_output=True,
                           text=True)  # fmt: skip
    assert first.returncode == 0, first.stderr
    assert "retry=true" in out.read_text() and "reason=hosting" in out.read_text()
    (befund,) = (tmp_path / "befunde").glob("*.json")
    assert json.loads(befund.read_text())["state"] == "retry"
    assert "TCP-Port" not in befund.read_text()  # nie die Logzeile
    second = subprocess.run([*args, "--attempt", "2"], cwd=ROOT, env=env, capture_output=True,
                            text=True)  # fmt: skip
    assert second.returncode == 1 and "retry=false" in out.read_text()
    # Leere Eingabe (Push, workflow_run) zählt als erster Versuch
    empty = subprocess.run([*args, "--attempt", ""], cwd=ROOT, env=env, capture_output=True,
                           text=True)  # fmt: skip
    assert empty.returncode == 0


def test_recheck_details_only_ids_and_counts():
    report = {
        "sessions": [
            {"id": 5215, "name": "x", "totals": {"votes": 0, "ballots": 3, "businesses": 2}},
            {"id": 5214, "name": "y", "totals": {"votes": 0, "ballots": 0}},
            {"id": 5213, "name": "z", "error": "HTTPError 503 bei https://ws.parl.ch/…"},
        ]
    }
    assert st.recheck_details(report) == [
        "Session 5215: Einzelstimmen 3, Geschäfte 2",
        "Session 5213: Abruf oder Lesen gescheitert",
    ]


# --- Bereiche --------------------------------------------------------------------------------


def test_observe_zeitplan_jobs_and_withheld_texts():
    jobs = [
        job("plan", "success"),
        job("nr Legislatur 52 / run", "success"),
        job("nr Legislatur 52 / release", "skipped"),
        job("sr Legislatur 52 / run", "failure", "Export prüfen"),
        job("Störungen / melden", None) | {"status": "in_progress"},
        job("ueberwachung / site", "skipped"),
    ]
    befunde = [
        {"scope": "texte-zurueckgehalten-nr", "state": "fail", "reason": "texte_zurueckgehalten",
         "label": "", "details": ["- 25.4413 summary (de): text_quote_not_found"],
         "retry_inputs": {}},
    ]  # fmt: skip
    obs = {o.scope: o for o in st.observe(CFG, "zeitplan.yml", jobs, befunde)}
    assert obs["zeitplan-plan"].state == "ok"
    assert obs["zeitplan-nr"].state == "ok"
    assert (obs["zeitplan-sr"].state, obs["zeitplan-sr"].reason) == ("fail", "pruefung")
    assert obs["zeitplan-sr"].key(CFG) == "zeitplan-sr:A"
    assert obs["texte-zurueckgehalten-nr"].state == "fail"
    assert obs["texte-zurueckgehalten-nr"].key(CFG) == "texte-zurueckgehalten-nr:A"
    assert obs["ueberwachung"].state == "skip"  # Klasse C: übersprungen


def test_job_time_limit_is_reported():
    """GitHub meldet timeout-minutes eines Jobs als cancelled (Upload vom 22.12.2026)."""
    late = {"name": "upload", "status": "completed", "conclusion": "cancelled",
            "steps": [{"name": "Hochladen", "conclusion": "success"},
                      {"name": "Rauchtest", "conclusion": "cancelled"}]}  # fmt: skip
    (obs,) = st.observe(CFG, "deploy.yml", [late], [])
    assert (obs.state, obs.reason, obs.label) == ("fail", "zeitlimit", "Schritt «Rauchtest»")
    api = FakeGitHub()
    st.report(CFG, api, [obs], run())
    (issue,) = api.issues.values()
    assert issue["title"] == "Störung: Website, Upload (Job am Zeitlimit abgebrochen)"
    # Ausdrücklich timed_out ebenso; nie gestartet (kein Schritt) oder übersprungen: keine Meldung
    (obs,) = st.observe(CFG, "deploy.yml", [job("build", "timed_out")], [])
    assert (obs.state, obs.reason) == ("fail", "zeitlimit")
    for conclusion in ("cancelled", "skipped"):
        (obs,) = st.observe(CFG, "deploy.yml", [job("build", conclusion)], [])
        assert obs.state == "skip"
    # Ein roter Job desselben Bereichs geht vor
    red = job("build", "failure", "Daten prüfen")
    (obs,) = st.observe(CFG, "deploy.yml", [{**late, "name": "decide"}, red], [])
    assert obs.reason == "pruefung"


def test_observe_retry_only_without_red_job():
    befunde = [{"scope": "website-upload", "state": "retry", "reason": "hosting", "label": "",
                "details": [], "retry_inputs": {}}]  # fmt: skip
    (o,) = [x for x in st.observe(CFG, "deploy.yml", [job("upload", "success")], befunde)]
    assert o.state == "retry" and o.key(CFG) == "website-upload:B"
    obs = st.observe(CFG, "deploy.yml", [job("upload", "failure", "Rauchtest einordnen")], befunde)
    assert obs[0].state == "fail"


def test_read_befunde_drops_invalid(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps([
        {"scope": "ok-scope", "state": "ok"},
        {"scope": "Böse Scope", "state": "fail"},
        {"scope": "x", "state": "kaputt"},
        {"scope": "y", "state": "fail", "reason": "erfunden", "details": ["a@b"],
         "retry_inputs": {"rat": "nr", "BAD": "x"}},
    ]), "utf-8")  # fmt: skip
    (tmp_path / "b.json").write_text("kein json", "utf-8")
    got = st.read_befunde(tmp_path, CFG)
    assert [b["scope"] for b in got] == ["ok-scope", "y"]
    assert got[1]["reason"] == "fehler" and got[1]["details"] == ["a(at)b"]
    assert got[1]["retry_inputs"] == {"rat": "nr"}


# --- Issues ----------------------------------------------------------------------------------


def fail_obs(scope="website-upload", reason="hosting", details=()):
    return st.Observation(scope, "fail", reason, "", list(details))


def test_first_failure_opens_issue_with_label_and_marker():
    api = FakeGitHub()
    lines = st.report(CFG, api, [fail_obs()], run())
    (issue,) = api.issues.values()
    assert issue["title"] == "Störung: Website, Upload (Hosting nicht erreichbar)"
    assert issue["labels"] == ["Störung"] and api.labels == {"Störung"}
    data = st.marker(issue["body"])
    assert data["key"] == "website-upload:B" and data["count"] == 1
    body = issue["body"]
    assert "**Was:**" in body and "**Seit:**" in body and "**Nächste Aktion:**" in body
    assert "actions/runs/1" in body and "17.12.2026 08:30" in body  # Zürcher Zeit
    assert "geöffnet" in lines[0]


def test_further_runs_comment_rate_limited_and_once_per_run():
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs()], run(run_id=1))
    # Derselbe Lauf noch einmal: nichts
    st.report(CFG, api, [fail_obs()], run(run_id=1))
    assert api.comments == []
    # Neuer Lauf kurz danach, gleiche Ursache: nur der Text oben, kein Kommentar (keine Mail)
    st.report(CFG, api, [fail_obs()], run(run_id=2, now=NOW + timedelta(hours=1)))
    assert api.comments == []
    (issue,) = api.issues.values()
    assert st.marker(issue["body"])["count"] == 2 and "Lauf 2" in issue["body"]
    # Neue Einzelheiten: Kommentar
    st.report(CFG, api, [fail_obs(details=["Session 5216"])], run(run_id=3,
              now=NOW + timedelta(hours=2)))  # fmt: skip
    assert len(api.comments) == 1 and "Lauf 3" in api.comments[0][1]
    # Nach comment_min_hours: Kommentar, auch ohne Änderung
    later = NOW + timedelta(hours=2 + CFG["comment_min_hours"])
    st.report(CFG, api, [fail_obs(details=["Session 5216"])], run(run_id=4, now=later))
    assert len(api.comments) == 2 and st.marker(issue["body"])["count"] == 4
    assert len(api.issues) == 1


def test_green_run_closes_all_issues_of_scope():
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs(), fail_obs("zeitplan-nr", "pruefung")], run())
    st.report(CFG, api, [fail_obs(reason="zugang")], run(run_id=2))  # Klasse A, eigenes Issue
    assert len(api.issues) == 3
    lines = st.report(CFG, api, [st.Observation("website-upload", "ok")], run(run_id=5))
    states = {st.marker(i["body"])["key"]: i["state"] for i in api.issues.values()}
    assert states == {"website-upload:B": "closed", "website-upload:A": "closed",
                      "zeitplan-nr:A": "open"}  # fmt: skip
    assert sum("Behoben" in c for _, c in api.comments) == 2
    assert all("geschlossen" in x for x in lines)


def test_skip_and_retry_without_issue_open_nothing():
    api = FakeGitHub()
    st.report(CFG, api, [st.Observation("website-upload", "skip")], run())
    st.report(CFG, api, [st.Observation("website-upload", "retry", "hosting")], run())
    assert api.issues == {}


def test_retry_with_open_issue_updates_it():
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs()], run(run_id=1))
    st.report(CFG, api, [st.Observation("website-upload", "retry", "hosting")],
              run(run_id=2, now=NOW + timedelta(hours=7)))  # fmt: skip
    assert len(api.issues) == 1 and "zweiter Versuch" in api.comments[-1][1]


def test_duplicate_from_parallel_run_is_closed():
    api = FakeGitHub()
    original = api.open_issues

    def racing(label):
        found = original(label)
        if len(api.issues) == 1 and not getattr(api, "raced", False):
            api.raced = True
            return []  # der andere Lauf legt gleichzeitig an
        return found

    body = '<!-- stoerung {"key": "website-upload:B", "count": 1} -->'
    api.issues[50] = {"number": 50, "title": "t", "labels": ["Störung"], "state": "open",
                      "body": body}  # fmt: skip
    api.open_issues = racing
    st.report(CFG, api, [fail_obs()], run())
    states = {n: i["state"] for n, i in api.issues.items()}
    assert states[50] == "open" and list(states.values()).count("closed") == 1


def test_issue_text_never_contains_log_or_mentions():
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs(details=st.clean_lines(["Hinweis @someone <!-- x -->"]))], run())
    (issue,) = api.issues.values()
    assert "@someone" not in issue["body"] and "<!-- x" not in issue["body"]


# --- Nachversuch -------------------------------------------------------------------------------


def test_schedule_retry_once_per_target_with_filtered_inputs():
    api = FakeGitHub()
    obs = [st.Observation("website-upload", "retry", "hosting"),
           st.Observation("ueberwachung", "retry", "hosting")]  # fmt: skip
    caller = {"upload": True, "force": False, "releases": "", "rollback_run": "", "ziel_leeren":
              False, "attempt": "1"}  # fmt: skip
    st.schedule_retries(CFG, api, obs, run(), caller)
    targets = {d[2]["workflow"]: json.loads(d[2]["eingaben"]) for d in api.dispatches}
    assert {d[0] for d in api.dispatches} == {"nachversuch.yml"}
    assert targets["deploy.yml"] == {"upload": "true", "force": "true", "releases": "",
                                     "rollback_run": ""}  # fmt: skip
    assert targets["ueberwachung.yml"] == {}
    assert all(o.state == "retry" for o in obs)


def test_no_retry_on_second_attempt_or_ziel_leeren_or_failed_start():
    for attempt, caller, api in (
        (2, {}, FakeGitHub()),
        (1, {"ziel_leeren": True}, FakeGitHub()),
        (1, {}, FakeGitHub(fail_dispatch=True)),
    ):
        obs = [st.Observation("website-upload", "retry", "hosting")]
        st.schedule_retries(CFG, api, obs, run(attempt=attempt), caller)
        assert obs[0].state == "fail" and api.dispatches == []
        st.report(CFG, api, obs, run(attempt=attempt))
        assert len(api.issues) == 1  # dann sofort gemeldet


def test_texte_retry_keeps_inputs_but_never_compare():
    obs = [st.Observation("ki-texte", "retry", "anbieter")]
    api = FakeGitHub()
    caller = {"session": "5216", "mode": "run", "publish": "direct", "max_new": "10", "n": "20"}
    st.schedule_retries(CFG, api, obs, run("texte.yml"), caller)
    assert json.loads(api.dispatches[0][2]["eingaben"])["session"] == "5216"
    obs = [st.Observation("ki-texte", "retry", "anbieter")]
    st.schedule_retries(CFG, FakeGitHub(), obs, run("texte.yml"), {"mode": "compare"})
    assert obs[0].state == "fail"


def test_nachversuch_waits_validates_and_starts_attempt_two():
    api, slept = FakeGitHub(), []
    code, msg = st.nachversuch(CFG, api, "deploy.yml", '{"upload": "true", "force": "true"}',
                               False, slept.append)  # fmt: skip
    assert code == 0 and slept == [CFG["retry_minutes"] * 60]
    assert api.dispatches == [("deploy.yml", "main", {"upload": "true", "force": "true",
                                                      "attempt": "2"})]  # fmt: skip
    # Pause, nur warten, ungültig
    api = FakeGitHub()
    assert st.nachversuch(CFG, api, "deploy.yml", "{}", True, lambda s: None)[0] == 0
    assert st.nachversuch(CFG, api, "ueberwachung.yml", "{}", False, lambda s: None)[0] == 0
    assert api.dispatches == []
    for workflow, text in (("zeitplan.yml", "{}"), ("deploy.yml", '{"ziel_leeren": "true"}'),
                           ("deploy.yml", "[1]"), ("texte.yml", '{"mode": {"x": 1}}')):  # fmt: skip
        assert st.nachversuch(CFG, api, workflow, text, False, lambda s: None)[0] == 1
    assert api.dispatches == []


# --- HTTP ------------------------------------------------------------------------------------


def test_github_client_requests(monkeypatch):
    calls = []

    class Response:
        def __init__(self, data):
            self.data = data

        def read(self):
            return json.dumps(self.data).encode() if self.data is not None else b""

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(request, timeout):
        calls.append((request.get_method(), request.full_url, request.data))
        if "labels/" in request.full_url:
            raise st.urllib.error.HTTPError(request.full_url, 404, "nf", {}, None)
        if request.full_url.endswith("issues") and request.get_method() == "POST":
            return Response({"number": 7})
        if request.full_url.endswith("&page=1"):
            return Response([{"number": 1}])
        return Response([])

    monkeypatch.setattr(st.urllib.request, "urlopen", urlopen)
    api = st.GitHub("o/r", "t")
    assert api.open_issues("Störung") == [{"number": 1}]
    assert "labels=St%C3%B6rung" in calls[0][1]
    api.ensure_label("Störung", "b60205", "d")
    assert calls[-1][0] == "POST" and calls[-1][1].endswith("/labels")
    assert api.create_issue("t", "b", ["Störung"]) == 7
    api.dispatch("nachversuch.yml", "main", {"workflow": "deploy.yml"})
    assert json.loads(calls[-1][2]) == {"ref": "main", "inputs": {"workflow": "deploy.yml"}}


def test_stoerung_cli_off_main_does_nothing(tmp_path):
    env = {**os.environ, "GITHUB_REF": "refs/heads/claude/test"}
    result = subprocess.run(
        [sys.executable, "-m", "deploy", "stoerung", "--workflow", "deploy.yml"],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert result.returncode == 0 and "nur auf main" in result.stdout


# --- Befunde des Reviews (R3, R5, R7, R8, R10, R12) ----------------------------------------------


def test_rollback_artifact_is_class_a_without_retry():
    """R7: Stand eines Rollback-Laufs nicht ladbar (abgelaufen): sofort rot, kein Nachversuch."""
    for attempt in (1, 2):
        befund, lines, code = st.klasse(CFG, "website-upload", "rollback", attempt, "", None, [],
                                        {})  # fmt: skip
        assert (befund["state"], befund["reason"], code) == ("fail", "rollback", 1)
        assert "Klasse A" in lines[0]


def test_no_retry_issue_names_reason_instead_of_second_attempt():
    """R7: Ohne Nachversuch (ziel_leeren) behauptet das Issue keinen gescheiterten zweiten
    Versuch; nach einem echten zweiten Versuch sagt es das."""
    api = FakeGitHub()
    obs = [st.Observation("website-upload", "retry", "hosting")]
    lines = st.schedule_retries(CFG, api, obs, run(), {"ziel_leeren": True})
    assert obs[0].state == "fail" and obs[0].no_retry == "Lauf mit ziel_leeren"
    assert "kein Nachversuch (Lauf mit ziel_leeren)" in lines[0]
    st.report(CFG, api, obs, run())
    (issue,) = api.issues.values()
    assert "**Nachversuch:** keiner (Lauf mit ziel_leeren)." in issue["body"]
    assert "zweite Versuch" not in issue["body"] and "ebenfalls" not in issue["body"]
    # Echter zweiter Versuch (attempt 2): Befund fail aus deploy klasse
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs()], run(attempt=2))
    (issue,) = api.issues.values()
    assert "Auch der zweite Versuch nach rund 30 Minuten scheiterte" in issue["body"]
    # Klasse A nennt keinen Nachversuch
    api = FakeGitHub()
    st.report(CFG, api, [fail_obs(reason="zugang")], run(attempt=2))
    assert "Nachversuch" not in next(iter(api.issues.values()))["body"]
    # Start gescheitert: Grund im Issue
    api = FakeGitHub(fail_dispatch=True)
    obs = [st.Observation("website-upload", "retry", "hosting")]
    st.schedule_retries(CFG, api, obs, run(), {})
    assert obs[0].no_retry.startswith("Start gescheitert")


def test_retry_of_both_councils_merges_to_beide():
    """R3: Nachkontrolle NR und SR mit Klasse B: ein Nachversuch mit rat beide, beide Bereiche
    bleiben retry (vorher nur rat=nr, SR ohne Nachversuch und ohne Issue)."""
    api = FakeGitHub()
    obs = [
        st.Observation("nachkontrolle-nr", "retry", "abruf", retry_inputs={"rat": "nr"}),
        st.Observation("nachkontrolle-sr", "retry", "abruf", retry_inputs={"rat": "sr"}),
    ]
    caller = {"rat": "beide", "sessions": "5214", "attempt": "1"}  # fmt: skip
    lines = st.schedule_retries(CFG, api, obs, run("nachkontrolle.yml"), caller)
    (dispatch,) = api.dispatches
    assert dispatch[2]["workflow"] == "nachkontrolle.yml"
    assert json.loads(dispatch[2]["eingaben"]) == {"rat": "beide", "sessions": "5214"}
    assert [o.state for o in obs] == ["retry", "retry"]
    assert all("rat=beide" in line for line in lines) and len(lines) == 2
    # Nur ein Rat: nur dieser
    api = FakeGitHub()
    one = [st.Observation("nachkontrolle-sr", "retry", "abruf", retry_inputs={"rat": "sr"})]
    st.schedule_retries(CFG, api, one, run("nachkontrolle.yml"), caller)
    assert json.loads(api.dispatches[0][2]["eingaben"])["rat"] == "sr"


def test_merge_retries_without_merge_rule_starts_one_per_input_set():
    a, b = st.Observation("x", "retry"), st.Observation("y", "retry")
    same = st.merge_retries(CFG, "deploy.yml", [(a, {"releases": "t1"}), (b, {"releases": "t1"})])
    assert same == [({"releases": "t1"}, [a, b])]
    split = st.merge_retries(CFG, "deploy.yml", [(a, {"releases": "t1"}), (b, {"releases": "t2"})])
    assert split == [({"releases": "t1"}, [a]), ({"releases": "t2"}, [b])]


def test_merge_only_for_kept_inputs(tmp_path):
    path = tmp_path / "stoerungen.yaml"
    cfg = json.loads(json.dumps(CFG))
    cfg["workflows"]["nachkontrolle.yml"]["retry"]["merge"] = {"council": "beide"}
    path.write_text(json.dumps(cfg), "utf-8")
    with pytest.raises(ValueError, match="merge"):
        st.load_config(path)
    cfg = json.loads(json.dumps(CFG))
    cfg["workflows"]["texte.yml"]["steps"] = {"x": "gibt-es-nicht"}
    path.write_text(json.dumps(cfg), "utf-8")
    with pytest.raises(ValueError, match="steps"):
        st.load_config(path)


def test_red_checks_step_means_unreadable_in_texte_but_new_finding_in_inhalte():
    """R8: «KI-Texte mit checks prüfen» scheitert in texte.yml nur ohne Rohdaten (Exit 2)."""
    red = [job("erzeugen", "failure", "KI-Texte mit checks prüfen")]
    (texte,) = st.observe(CFG, "texte.yml", red, [])
    assert (texte.state, texte.reason) == ("fail", "texte_nicht_pruefbar")
    assert st.reason_class(CFG, texte.reason) == "A"
    red = [job("pruefen", "failure", "KI-Texte mit checks prüfen")]
    (inhalte,) = st.observe(CFG, "inhalte.yml", red, [])
    assert inhalte.reason == "texte_befund"


def test_texte_retry_drops_force_and_kinds():
    """R12: Ein Nachversuch schreibt erzwungene Texte nicht noch einmal (doppelte Kosten)."""
    api = FakeGitHub()
    obs = [st.Observation("ki-texte", "retry", "anbieter")]
    caller = {"session": "5216", "ids": "20264413", "mode": "run", "force": "regenerate",
              "kinds": "summary", "publish": "direct"}  # fmt: skip
    st.schedule_retries(CFG, api, obs, run("texte.yml"), caller)
    sent = json.loads(api.dispatches[0][2]["eingaben"])
    assert sent == {"session": "5216", "ids": "20264413", "mode": "run", "publish": "direct"}
    for key in ("force", "kinds"):
        with pytest.raises(ValueError, match="nicht erlaubt"):
            st.validate_inputs(CFG, "texte.yml", json.dumps({key: "x"}))


def test_withheld_texts_of_two_legislatures_do_not_overwrite(tmp_path):
    """R10: Zwei Einträge desselben Rats (Legislaturwechsel): zwei Befunde, ein Bereich; ein
    Befund in einer Legislatur bleibt fail, auch wenn die andere grün ist."""
    befunde = tmp_path / "befunde"
    for leg, entries in (("52", [{"business": 9, "kind": "summary", "lang": "de",
                                  "code": "text_quote_not_found"}]), ("53", [])):  # fmt: skip
        liste = tmp_path / f"liste-{leg}.json"
        liste.write_text(json.dumps(entries), "utf-8")
        result = subprocess.run(
            [sys.executable, "-m", "deploy", "textbefunde", "zurueckgehalten", str(liste),
             "--content", str(tmp_path), "--scope", "texte-zurueckgehalten-nr", "--befund",
             str(befunde), "--legislature", leg],
            cwd=ROOT, env={**os.environ, "GITHUB_STEP_SUMMARY": str(tmp_path / "s.md")},
            capture_output=True, text=True,
        )  # fmt: skip
        assert result.returncode == 0, result.stderr
    names = sorted(x.name for x in befunde.glob("*.json"))
    assert names == ["texte-zurueckgehalten-nr-leg52.json", "texte-zurueckgehalten-nr-leg53.json"]
    (obs,) = st.observe(CFG, "pipeline.yml", [], st.read_befunde(befunde, CFG))
    assert (obs.scope, obs.state) == ("texte-zurueckgehalten-nr", "fail")
    assert obs.details == ["- 9 summary (de): text_quote_not_found"]


def test_wait_seconds_rejects_impossible_date():
    """Review M17 R3: gültiges Muster, unmögliches Datum: ValueError statt TypeError, und der
    Nachversuch endet mit einer klaren Meldung (Exit 1), ohne zu warten oder zu starten."""
    for until in ("2026-02-30T10:00:00Z", "2026-12-17T25:00:00Z", "0000-01-01T00:00:00Z"):
        with pytest.raises(ValueError, match="warten_bis: kein Zeitpunkt"):
            st.wait_seconds(CFG, until, NOW)
    api, slept = FakeGitHub(), []
    code, message = st.nachversuch(
        CFG, api, "deploy.yml", "{}", False, sleep=slept.append, until="2026-02-30T10:00:00Z"
    )
    assert code == 1 and "warten_bis" in message and slept == [] and api.dispatches == []


# --- Verdrängte Läufe (M9.14) ------------------------------------------------------------------

DISPATCH, SCHEDULE_RUN = "workflow_dispatch", "workflow_run"
ROLLBACK = "Website Rollback auf Lauf 9"
SLOT = "Website nach Zeitplan 07:00, Lauf 500"
DATA_JOB = {"name": "nr Legislatur 52 / run", "status": "completed", "conclusion": "success"}
REPORTED = {"name": st.REPORT_JOB, "status": "completed", "conclusion": "success"}


def web_run(run_id, conclusion="success", title="Web: etwas", event="push", minute=None, **kw):
    when = f"2026-12-22T11:{run_id if minute is None else minute:02d}:00Z"
    return {
        "id": run_id,
        "display_title": title,
        "event": event,
        "conclusion": conclusion,
        "created_at": when,
        "run_started_at": when,
        "run_attempt": 1,
        **kw,
    }


class QueueApi(FakeGitHub):
    def __init__(self, runs, jobs=None):
        super().__init__()
        self.runs, self.by_run, self.reads = runs, jobs or {}, 0

    def workflow_runs(self, workflow):
        return self.runs

    def run_jobs(self, run_id, attempt=None):
        """Ohne Angabe hat jeder nicht abgebrochene Lauf (auch ein früherer Versuch) berichtet."""
        self.reads += 1
        ended = {r["id"] for r in self.runs if r["conclusion"] != "cancelled"}
        jobs = self.by_run.get((run_id, attempt) if attempt else run_id,
                               [REPORTED] if run_id in ended else [])  # fmt: skip
        if jobs is None:
            raise st.ApiError("HTTP 502", 502)
        return jobs


def lost(runs, own=20, jobs=None, states=None, paused=False):
    states = states or {"website-bau": "ok"}
    seen = [st.Observation(k, v) for k, v in states.items()]
    found = st.displaced(CFG, QueueApi(runs, jobs), run(run_id=own), seen, paused)
    return {o.scope: o for o in found}


def test_displaced_push_is_silent_and_rollback_reported_once():
    """Wie am 22.12.2026: 10 läuft, 11 und 12 warten nacheinander und werden verdrängt."""
    runs = [
        web_run(20, None),
        web_run(12, "cancelled", ROLLBACK, DISPATCH),
        web_run(11, "cancelled"),
        web_run(10),
        web_run(8, "cancelled", ROLLBACK, DISPATCH),  # davor: hat Lauf 10 gemeldet
    ]
    found = lost(runs)
    assert set(found) == {"website-rollback"}
    assert found["website-rollback"].state == "fail"
    assert found["website-rollback"].details == [f"{ROLLBACK}: Lauf 12 vom 22.12.2026 12:12"]
    assert lost([web_run(20, None), web_run(12, "cancelled"), web_run(10)]) == {}
    # Der nächste Lauf meldet nicht noch einmal
    assert lost([web_run(21, None), *runs[1:], web_run(20)], own=21) == {}
    # Commit mit gleichem Titel ist kein Rollback; älterer Datenstand von Hand schon
    assert lost([web_run(20, None), web_run(12, "cancelled", ROLLBACK)]) == {}
    chosen = web_run(12, "cancelled", "Website Datenstand von Hand", DISPATCH)
    assert set(lost([web_run(20, None), chosen])) == {"website-rollback"}


def test_displaced_slot_only_with_data():
    runs = [web_run(20, None), web_run(12, "cancelled", SLOT, SCHEDULE_RUN), web_run(10)]
    assert set(lost(runs, jobs={500: [DATA_JOB]})) == {"website-termin"}
    assert lost(runs, jobs={500: [{**DATA_JOB, "name": "plan"}]}) == {}  # keine Session fällig
    assert set(lost(runs, jobs={500: None})) == {"website-termin"}  # unlesbar: melden
    check = web_run(12, "cancelled", "Website nach Zeitplan (Prüfen), Lauf 500", SCHEDULE_RUN)
    assert lost([runs[0], check], jobs={500: [DATA_JOB]}) == {}


def test_displaced_walks_past_runs_cancelled_before_reporting():
    runs = [
        web_run(20, None),
        web_run(13, "cancelled"),
        web_run(12, "cancelled", ROLLBACK, DISPATCH),
        web_run(10),
    ]
    by_hand = {13: [{"name": "build", "conclusion": "cancelled"}]}
    assert set(lost(runs, jobs=by_hand)) == {"website-rollback"}
    # Zeitlimit: GitHub nennt den Lauf cancelled, sein Job «Störungen» hat aber nachgesehen
    assert lost(runs, jobs={13: [*by_hand[13], REPORTED]}) == {}


def test_displaced_rerun_reports_only_since_first_attempt():
    own = web_run(11, None, run_attempt=2, run_started_at="2026-12-22T11:40:00Z")
    before = web_run(10, "cancelled", ROLLBACK, DISPATCH)
    assert lost([own, before], own=11) == {}
    after = web_run(12, "cancelled", ROLLBACK, DISPATCH)
    assert set(lost([own, after, before], own=11)) == {"website-rollback"}
    # Neu gestarteter Rollback, der wieder verdrängt wird: zählt nach seinem neuen Start
    again = {**before, "run_started_at": "2026-12-22T11:15:00Z"}
    assert set(lost([web_run(20, None), web_run(16), again])) == set()
    assert set(lost([web_run(20, None), again, web_run(14)])) == {"website-rollback"}


def test_displaced_walks_past_failed_report_only():
    """continue-on-error: Der Lauf ist success, sein Job «Störungen / melden» failure."""
    runs = [web_run(20, None), web_run(13), web_run(12, "cancelled", ROLLBACK, DISPATCH)]
    failed = [{**DATA_JOB, "name": "build"}, {**REPORTED, "conclusion": "failure"}]
    assert set(lost(runs, jobs={13: failed})) == {"website-rollback"}
    assert lost(runs) == {}
    # anderer Branch: nur der übersprungene Aufruf
    skipped = [{"name": "Störungen", "conclusion": "skipped"}]
    assert set(lost(runs, jobs={13: skipped})) == {"website-rollback"}
    # Lauf von vor der Einführung: keine alten Meldungen
    assert lost(runs, jobs={13: [{**DATA_JOB, "name": "build"}]}) == {}


def test_displaced_search_is_limited():
    old = web_run(2, "cancelled", ROLLBACK, DISPATCH)
    api = QueueApi([web_run(40, None), *(web_run(i, "cancelled") for i in range(39, 2, -1)), old])
    assert st.displaced(CFG, api, run(run_id=40), []) == []
    assert api.reads == st.MAX_LOOKBACK == 10


def test_displaced_rerun_after_failed_report_looks_further_back():
    own = web_run(11, None, run_attempt=3, run_started_at="2026-12-22T11:40:00Z")
    before = web_run(10, "cancelled", ROLLBACK, DISPATCH)
    failed = [{**REPORTED, "conclusion": "failure"}]
    jobs = {(11, 1): failed, (11, 2): failed}
    assert set(lost([own, before], own=11, jobs=jobs)) == {"website-rollback"}
    assert lost([own, before], own=11, jobs={(11, 2): failed}) == {}


def test_displaced_slot_silent_while_paused_but_rollback_reported():
    runs = [
        web_run(20, None),
        web_run(13, "cancelled", SLOT, SCHEDULE_RUN),
        web_run(12, "cancelled", ROLLBACK, DISPATCH),
    ]
    jobs = {500: [DATA_JOB]}
    assert set(lost(runs, jobs=jobs)) == {"website-termin", "website-rollback"}
    assert set(lost(runs, jobs=jobs, paused=True)) == {"website-rollback"}


def test_displaced_slot_covered_by_upload_of_newest_releases():
    slot = web_run(12, "cancelled", SLOT, SCHEDULE_RUN)
    jobs, up = {500: [DATA_JOB]}, {"website-bau": "ok", "website-upload": "ok"}
    found = lost([web_run(20, None), slot], jobs=jobs, states=up)
    assert found["website-termin"].state == "ok"  # schliesst auch eine offene Meldung
    for state in ("fail", "retry", "pause", "skip"):
        found = lost([web_run(20, None), slot], jobs=jobs, states={**up, "website-upload": state})
        assert found["website-termin"].state == "fail", state
    # Rollback und gewählter Datenstand zeigen nicht die neusten Releases
    for title in (ROLLBACK, "Website Datenstand von Hand"):
        found = lost([web_run(20, None, title, DISPATCH), slot], jobs=jobs, states=up)
        assert found["website-termin"].state == "fail", title
    # Re-run mit den Releases des ersten Versuchs: später Verdrängtes fehlt noch
    own = web_run(11, None, run_attempt=2, run_started_at="2026-12-22T11:40:00Z")
    assert lost([own, slot], own=11, jobs=jobs, states=up)["website-termin"].state == "fail"
    # Ein Rollback bleibt verloren, auch wenn der neuere Lauf hochlädt
    gone = web_run(12, "cancelled", ROLLBACK, DISPATCH)
    assert lost([web_run(20, None), gone], states=up)["website-rollback"].state == "fail"


def test_run_jobs_of_an_earlier_attempt(monkeypatch):
    api, paths = st.GitHub("o/r", "t", "https://api.github.com"), []
    monkeypatch.setattr(api, "_request", lambda method, path, *a, **k: paths.append(path) or {})
    api.run_jobs(7)
    api.run_jobs(7, 2)
    assert paths == ["actions/runs/7/jobs", "actions/runs/7/attempts/2/jobs"]


def test_displaced_closed_by_success_and_not_by_failure():
    own = web_run(20, None, ROLLBACK, DISPATCH)
    lost_one = web_run(12, "cancelled", ROLLBACK, DISPATCH)
    found = lost([own, lost_one, web_run(10)], states={"website-upload": "ok"})
    assert found["website-rollback"].state == "ok"  # neuerer Rollback ersetzt den alten
    for state in ("fail", "retry", "pause", "skip"):
        found = lost([own, lost_one], states={"website-upload": state})
        assert found["website-rollback"].state == "fail", state
    own = web_run(20, None, SLOT, SCHEDULE_RUN)
    assert lost([own], jobs={500: [DATA_JOB]})["website-termin"].state == "ok"
    assert lost([own], jobs={500: []}) == {}


def test_displaced_issue_opens_and_closes():
    api = QueueApi([web_run(20, None), web_run(12, "cancelled", ROLLBACK, DISPATCH), web_run(10)])
    st.report(CFG, api, st.displaced(CFG, api, run(run_id=20), []), run(run_id=20))
    (issue,) = api.issues.values()
    assert issue["title"].startswith("Störung: Website, Rollback (Lauf nicht ausgeführt")
    assert "Lauf 12 vom" in issue["body"] and "**Nachversuch:** keiner" in issue["body"]
    assert "Klasse B" in issue["body"]
    api.runs = [web_run(21, None, ROLLBACK, DISPATCH), web_run(20)]
    ok = [st.Observation("website-upload", "ok")]
    st.report(CFG, api, st.displaced(CFG, api, run(run_id=21), ok), run(run_id=21))
    assert issue["state"] == "closed"


def test_displaced_only_for_website_and_unknown_own_run_is_an_error():
    assert st.displaced(CFG, QueueApi([]), run("zeitplan.yml"), []) == []
    with pytest.raises(st.ApiError):
        st.displaced(CFG, QueueApi([web_run(3)]), run(run_id=20), [])


def test_displaced_titles_match_run_name_and_report_job():
    """Titel (run-name in deploy.yml), Jobname und Bedingung, an denen die Meldung hängt."""
    wf = yaml.safe_load((ROOT / ".github/workflows/deploy.yml").read_text("utf-8"))
    name = wf["run-name"]
    for text in ("'Website Rollback auf Lauf {0}'", "'Website Datenstand von Hand'",
                 "'Website nach {0}, Lauf {1}'", "|| '' }}"):  # fmt: skip
        assert text in name
    zeitplan = yaml.safe_load((ROOT / ".github/workflows/zeitplan.yml").read_text("utf-8"))
    assert "format('Zeitplan {0}', inputs.slot)" in zeitplan["run-name"]
    # auch bei übersprungenem decide (DEPLOY_PAUSED): sonst bliebe ein Rollback unbemerkt
    assert wf["jobs"]["stoerung"]["if"] == "${{ !cancelled() && github.ref == 'refs/heads/main' }}"
    inner = yaml.safe_load((ROOT / ".github/workflows/stoerung.yml").read_text("utf-8"))
    assert (
        inner["jobs"]["melden"]["steps"][-1]["env"]["DEPLOY_PAUSED"] == "${{ vars.DEPLOY_PAUSED }}"
    )
    assert f"{wf['jobs']['stoerung']['name']} / {next(iter(inner['jobs']))}" == st.REPORT_JOB
