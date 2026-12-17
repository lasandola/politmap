"""Workflow «KI-Texte» (texte.yml): Regeländerung während eines Laufs (17.12.2026).

Ein Lauf rechnet mit dem Code von main beim Start. Hat main bis zum Ende von «erzeugen» etwas unter
TEXTE_REGELN geändert, rechnet «erzeugen» die Befunde der geänderten Dateien mit dem Code des
neusten main nach (hier mit einem nachgebauten `uv`), und «uebernehmen» bringt den Patch nur auf
ein main, das unter TEXTE_REGELN gleich ist wie dieser Code. Läuft gegen ein lokales main
(file://) wie tests/test_inhalte_workflow.py.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from tests.test_inhalte_workflow import TEXTE, Origin

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None, reason="bash oder git fehlt"
)
A, B, C = (f"content/businesses/{n}.yaml" for n in (1, 2, 3))
RULES = "config/texts.yaml"
REGELN = TEXTE["env"]["TEXTE_REGELN"]


def erzeugen_step(name: str) -> dict:
    return next(s for s in TEXTE["jobs"]["erzeugen"]["steps"] if s.get("name") == name)


# Nachgebautes uv: `check --files` schreibt in jede Datei den Stand von config/texts.yaml des
# Arbeitsbaums, in dem es läuft (wie Befunde nach dessen Regeln); pytest hält die Argumente fest.
FAKE_UV = r"""#!/usr/bin/env bash
set -e
cmd=$1; shift
[ "$cmd" = sync ] && exit 0
[ "$cmd" = run ] || exit 2
tool=$1; shift
if [ "$tool" = pytest ]; then printf '%s\n' "$@" > "$UV_LOG"; exit "${FAKE_PYTEST_EXIT:-0}"; fi
[ "$tool $1 $2 $3 $4" = "python -m pipeline.texts check --files" ] || exit 2
shift 4
files=()
while [ $# -gt 0 ] && [ "$1" != --summary ]; do files+=("$1"); shift; done
rule=$(tr -d '\n' < config/texts.yaml)
for f in "${files[@]}"; do sed -i "s/^befund: .*/befund: $rule/" "$f"; done
echo "- nachgerechnet" > "$2"
[ -z "$FAKE_OTHER" ] || echo x > "$FAKE_OTHER"
"""


def fake_uv(tmp_path: Path) -> str:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    uv = bin_dir / "uv"
    uv.write_text(FAKE_UV, "utf-8")
    uv.chmod(uv.stat().st_mode | stat.S_IEXEC)
    return f"{bin_dir}{os.pathsep}{os.environ['PATH']}"


def bash(origin: Origin, script: str, **env) -> subprocess.CompletedProcess:
    """Skript im Arbeitsbaum origin.work (Checkout von «erzeugen») ausführen."""
    for f in (origin.tmp / "summary.md", origin.tmp / "output.txt"):
        f.unlink(missing_ok=True)
    return subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=origin.work,
        env={
            **os.environ,
            "GH_TOKEN": "x",
            "RUNNER_TEMP": str(origin.temp),
            "GITHUB_STEP_SUMMARY": str(origin.tmp / "summary.md"),
            "GITHUB_OUTPUT": str(origin.tmp / "output.txt"),
            "TEXTE_REGELN": REGELN,
            **env,
        },
        capture_output=True,
        text=True,
        timeout=120,
    )


def outputs(origin: Origin) -> dict[str, str]:
    path = origin.tmp / "output.txt"
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    return dict(line.split("=", 1) for line in lines)


def start_run(origin: Origin, files: dict[str, str]):
    """Checkout von main wie «erzeugen», danach die geschriebenen Texte im Arbeitsbaum."""
    if origin.work.exists():
        shutil.rmtree(origin.work)
    origin._git(None, "clone", "-q", "--depth=1", origin.url, str(origin.work))
    for name, text in files.items():
        path = origin.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")


def recompute(origin: Origin, tmp_path: Path, **env):
    """Schritte «Stand von main holen» und «Befunde mit dem Code des neusten main nachrechnen»."""
    stand = bash(origin, erzeugen_step("Stand von main holen")["run"])
    assert stand.returncode == 0, stand.stdout + stand.stderr
    out = outputs(origin)
    if out.get("nachrechnen") != "true":
        return out, None
    step = erzeugen_step("Befunde mit dem Code des neusten main nachrechnen")
    result = bash(
        origin,
        step["run"],
        CODE=out["code"],
        PATH=fake_uv(tmp_path),
        UV_LOG=str(tmp_path / "uv.log"),
        **env,
    )
    return out, result


def test_rule_paths_cover_code_rules_and_test():
    paths = REGELN.split()
    assert {"pipeline", "config", "tests/test_texts_content.py", "uv.lock"} <= set(paths)
    # Alle drei Jobs, die den Patch anwenden oder rechnen, lesen dieselbe Liste
    for job, name in (
        ("erzeugen", "Stand von main holen"),
        ("uebernehmen", "Nach main übernehmen"),
        ("pull-request", "Branch pushen und Pull Request öffnen"),
    ):
        step = next(s for s in TEXTE["jobs"][job]["steps"] if s.get("name") == name)
        assert "TEXTE_REGELN" in step["run"], job
    assert TEXTE["jobs"]["erzeugen"]["outputs"]["code"] == "${{ steps.stand.outputs.code }}"
    for job in ("uebernehmen", "pull-request"):
        step = next(s for s in TEXTE["jobs"][job]["steps"] if "CODE" in (s.get("env") or {}))
        assert step["env"]["CODE"] == "${{ needs.erzeugen.outputs.code }}", job
    # Nachrechnen nur im Job ohne Schreibrecht; die Jobs mit Schreibrecht führen kein uv aus
    assert TEXTE["jobs"]["erzeugen"]["permissions"]["contents"] == "read"
    for job in ("uebernehmen", "pull-request"):
        for s in TEXTE["jobs"][job]["steps"]:
            assert "setup-uv" not in s.get("uses", ""), job
            assert not re.search(r"(^|\n)\s*(uv|uvx) ", s.get("run", "")), (job, s.get("name"))
    # Die Datei mit dem Vermerk geht mit dem Patch an die Jobs danach
    upload = next(
        s
        for s in TEXTE["jobs"]["erzeugen"]["steps"]
        if (s.get("with") or {}).get("name") == "texte"
    )
    assert "nachgerechnet.md" in upload["with"]["path"]


def test_no_rule_change_keeps_start(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", RULES: "v1\n"})
    start_run(origin, {A: "a: 2\nbefund: v1\n"})
    start = origin._git(origin.work, "rev-parse", "HEAD").strip()
    # main bewegt sich, aber nicht unter TEXTE_REGELN
    origin.commit({B: "b: 1\n", "docs/x.md": "x\n"})
    out, result = recompute(origin, tmp_path)
    assert result is None
    assert out == {"code": start}
    assert (origin.work / A).read_text("utf-8") == "a: 2\nbefund: v1\n"


def test_rule_change_recomputes_changed_files_with_newest_main(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", B: "b: 1\nbefund: v1\n", RULES: "v1\n"})
    start_run(origin, {A: "a: 2\nbefund: v1\n", C: "c: 1\nbefund: v1\n"})
    # Während des Laufs: Regeländerung auf main (wie PR 90 am 17.12.2026)
    origin.commit({RULES: "v2\n"})
    new = origin._git(origin.bare, "rev-parse", "main").strip()
    out, result = recompute(origin, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert out == {"code": new, "nachrechnen": "true"}
    # Nur die geänderten Dateien, mit den Regeln des neusten main; B bleibt wie beim Start
    assert (origin.work / A).read_text("utf-8") == "a: 2\nbefund: v2\n"
    assert (origin.work / C).read_text("utf-8") == "c: 1\nbefund: v2\n"
    assert (origin.work / B).read_text("utf-8") == "b: 1\nbefund: v1\n"
    assert (origin.work / RULES).read_text("utf-8") == "v1\n"  # Code des Laufs unverändert
    # Gleicher Test wie die CI, nur für diese Dateien
    nodes = (tmp_path / "uv.log").read_text("utf-8").split()
    assert nodes == [
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/test_texts_content.py::test_content_file[1.yaml]",
        "tests/test_texts_content.py::test_content_file[3.yaml]",
    ]
    note = (origin.temp / "nachgerechnet.md").read_text("utf-8")
    assert f"Befunde mit dem Code von {new[:12]} nachgerechnet" in note
    assert "Befunde nachgerechnet" in (tmp_path / "summary.md").read_text("utf-8")
    # Arbeitsbaum wieder weg, im Checkout nur die Texte geändert
    assert not (origin.temp / "neu").exists()
    status = origin._git(origin.work, "status", "--porcelain", "--untracked-files=all")
    assert sorted(line[3:] for line in status.splitlines()) == [A, C]


def test_recompute_stops_when_other_files_change(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", RULES: "v1\n"})
    start_run(origin, {A: "a: 2\nbefund: v1\n"})
    origin.commit({RULES: "v2\n"})
    out, result = recompute(origin, tmp_path, FAKE_OTHER="content/businesses/9.yaml")
    assert result.returncode != 0
    assert "Nachrechnen ändert andere Dateien" in result.stdout
    assert (origin.work / A).read_text("utf-8") == "a: 2\nbefund: v1\n"


def test_recompute_stops_when_test_fails(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", RULES: "v1\n"})
    start_run(origin, {A: "a: 2\nbefund: v1\n"})
    origin.commit({RULES: "v2\n"})
    out, result = recompute(origin, tmp_path, FAKE_PYTEST_EXIT="1")
    assert result.returncode != 0
    assert (origin.work / A).read_text("utf-8") == "a: 2\nbefund: v1\n"


@pytest.mark.parametrize("path", [RULES, "pipeline/texts/checks.py", "uv.lock"])
def test_take_over_stops_when_rules_changed_after_computing(tmp_path, path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", B: "b: 1\n", RULES: "v1\n"})
    origin.patch({A: "a: 2\n"})
    origin.commit({path: "neu\n"})
    result, _ = origin.take_over()
    assert result.returncode != 0
    assert "Regeln oder Code der Befunde auf main seit dem Rechnen geändert" in result.stdout
    assert origin.main_file(A) == "a: 1\n"


def test_take_over_stops_when_rules_change_before_the_second_attempt(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", RULES: "v1\n"})
    origin.patch({A: "a: 2\n"})
    # Nach dem Klon des Jobs: Regeländerung, der erste Push scheitert, der zweite Versuch prüft
    result, _ = origin.take_over(before_push=lambda: origin.commit({RULES: "v2\n"}))
    assert result.returncode != 0
    assert "Versuch 2" in result.stdout + result.stderr
    assert "Regeln oder Code der Befunde auf main seit dem Rechnen geändert" in result.stdout
    assert origin.main_file(A) == "a: 1\n"


def test_take_over_with_code_of_newest_main_and_note_in_commit(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", RULES: "v1\n"})
    origin.patch({A: "a: 2\n"})
    # «erzeugen» hat mit dem Code eines neueren main gerechnet (Ausgabe code): passt
    origin.commit({RULES: "v2\n", "docs/x.md": "x\n"})
    origin.code = origin._git(origin.bare, "rev-parse", "main").strip()
    note = "Regeln oder Code auf main seit dem Start des Laufs geändert: Befunde nachgerechnet.\n"
    (origin.temp / "texte" / "nachgerechnet.md").write_text(note, "utf-8")
    result, summary = origin.take_over()
    assert result.returncode == 0, result.stdout + result.stderr
    assert origin.main_file(A) == "a: 2\n"
    assert note.strip() in origin.main_message()
    assert note.strip() in summary


def test_take_over_without_code_stops():
    script = next(
        s["run"]
        for s in TEXTE["jobs"]["uebernehmen"]["steps"]
        if s.get("name") == "Nach main übernehmen"
    )
    guard = '[[ "$CODE" =~ ^[0-9a-f]{40}$ ]]'
    assert guard in script
    assert script.index(guard) < script.index("commit_all\n")
    pr = next(
        s["run"]
        for s in TEXTE["jobs"]["pull-request"]["steps"]
        if s.get("name") == "Branch pushen und Pull Request öffnen"
    )
    assert pr.index("TEXTE_REGELN") < pr.index('git apply --index "$patch"')
