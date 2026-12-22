"""Workflow «KI-Texte» (texte.yml): Regeländerung während eines Laufs (17.12.2026), Neuprüfung.

Ein Lauf rechnet mit dem Code von main beim Start. Hat main bis zum Ende von «erzeugen» etwas unter
TEXTE_REGELN geändert, rechnet «erzeugen» die Befunde der geänderten Dateien mit dem Code des
neusten main nach (hier mit einem nachgebauten `uv`), danach prüft «KI-Texte mit checks prüfen»
die endgültigen Dateien mit demselben Code (Review R5). «uebernehmen» bringt den Patch nur auf ein
main, das unter TEXTE_REGELN gleich ist wie dieser Code; «pull-request» öffnet den Pull Request
trotzdem, mit dem Hinweis zum Nachrechnen zuoberst (Review R3). Dazu die Eingaben der Neuprüfung
(force recheck). Läuft gegen ein lokales main (file://) wie tests/test_inhalte_workflow.py.
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from tests.test_inhalte_workflow import ROOT, TEXTE, Origin

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None, reason="bash oder git fehlt"
)
A, B, C = (f"content/businesses/{n}.yaml" for n in (1, 2, 3))
RULES = "config/texts.yaml"
REGELN = TEXTE["env"]["TEXTE_REGELN"]


def erzeugen_step(name: str) -> dict:
    return next(s for s in TEXTE["jobs"]["erzeugen"]["steps"] if s.get("name") == name)


def job_step(job: str, name: str) -> dict:
    return next(s for s in TEXTE["jobs"][job]["steps"] if s.get("name") == name)


# Nachgebautes uv: `check --files` schreibt in jede Datei den Stand von config/texts.yaml des
# Arbeitsbaums, in dem es läuft (wie Befunde nach dessen Regeln); pytest hält die Argumente fest.
FAKE_UV = r"""#!/usr/bin/env bash
set -e
cmd=$1; shift
[ "$cmd" = sync ] && exit 0
[ "$cmd" = run ] || exit 2
tool=$1; shift
if [ "$tool" = pytest ]; then printf '%s\n' "$@" > "$UV_LOG"; exit "${FAKE_PYTEST_EXIT:-0}"; fi
if [ "$tool $1 $2 $3" = "python -m checks texts" ]; then
  # checks texts: Arbeitsordner und Argumente festhalten; FAKE_FINDING = Befund im Geschäft
  shift 3
  { pwd; printf '%s\n' "$@"; echo --; } >> "$UV_CHECKS_LOG"
  json=""
  while [ $# -gt 0 ]; do [ "$1" != --json ] || json=$2; shift; done
  if [ -n "$FAKE_FINDING" ] && [[ "$json" == *nachher* ]]; then
    printf '[{"id": %s, "kind": "summary", "lang": "de", "code": "person_name"}]\n' \
      "$FAKE_FINDING" > "$json"
    exit 1
  fi
  echo '[]' > "$json"
  exit 0
fi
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
        ["bash", "-eo", "pipefail", "-c", script],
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


def covered(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in REGELN.split())


def test_rule_paths_are_exactly_what_findings_depend_on():
    # Review R3: genau Code und Regeln der Befunde, nicht ganz pipeline/ und config/
    assert REGELN.split() == [
        "pipeline/texts",
        "pipeline/paths.py",
        "config/texts.yaml",
        "config/prompts",
        "config/glossary.yaml",
        "config/topics.yaml",
        "tests/test_texts_content.py",
        "pyproject.toml",
        "uv.lock",
    ]
    for p in REGELN.split():
        assert (ROOT / p).exists(), p
    for p in ("pipeline/metrics", "pipeline/export", "config/rules.yaml", "config/schedule.yaml"):
        assert not covered(p), p
    # Was pipeline/texts aus pipeline/ importiert und unter config/ liest, steht in der Liste.
    # Schlägt der Test an: TEXTE_REGELN in texte.yml (und docs/betrieb.md) nachführen.
    deps: set[str] = set()
    for py in sorted((ROOT / "pipeline" / "texts").glob("*.py")):
        text = py.read_text("utf-8")
        mods = re.findall(r"^\s*from\s+(?:\.\.|pipeline\.)([a-z_]+)\b", text, re.M)
        mods += re.findall(r"^\s*import\s+pipeline\.([a-z_]+)\b", text, re.M)
        mods += [
            m.strip()
            for names in re.findall(
                r"^\s*from\s+(?:\.\.|pipeline)\s+import\s+([\w, ]+)", text, re.M
            )
            for m in names.split(",")
        ]
        for mod in mods:
            if mod == "texts":
                continue
            deps.add(
                f"pipeline/{mod}.py"
                if (ROOT / "pipeline" / f"{mod}.py").exists()
                else f"pipeline/{mod}"
            )
        deps |= {f"config/{name}" for name in re.findall(r'CONFIG\s*/\s*"([^"]+)"', text)}
    content_test = (ROOT / "tests" / "test_texts_content.py").read_text("utf-8")
    for mod in re.findall(r"^\s*(?:from|import)\s+pipeline\.([a-z_]+)", content_test, re.M):
        if mod != "texts":
            deps.add(f"pipeline/{mod}")
    assert deps, "keine Abhängigkeiten gefunden (Muster veraltet?)"
    assert {"pipeline/paths.py", "config/texts.yaml", "config/glossary.yaml"} <= deps
    assert [d for d in sorted(deps) if not covered(d)] == []
    # pipeline/__init__.py lädt jeder Import von pipeline.texts mit (Nach-Review R15): Sie darf
    # nur einen Docstring enthalten, sonst gehört sie unter TEXTE_REGELN.
    init = ast.parse((ROOT / "pipeline" / "__init__.py").read_text("utf-8"))
    assert all(
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) for node in init.body
    ), "pipeline/__init__.py enthält Code: in TEXTE_REGELN aufnehmen"


def test_rule_paths_cover_code_rules_and_test():
    paths = REGELN.split()
    assert {"pipeline/texts", "config/texts.yaml", "tests/test_texts_content.py", "uv.lock"} <= set(
        paths
    )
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
    # Der Arbeitsbaum bleibt für checks texts (Ausgabe dir), im Checkout nur die Texte geändert
    assert outputs(origin) == {"dir": str(origin.temp / "neu")}
    assert (origin.temp / "neu" / RULES).read_text("utf-8") == "v2\n"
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


def test_change_outside_rule_paths_keeps_start_and_take_over(tmp_path):
    # Review R3: Kennzahlen, Zeitplan, übrige Pipeline: kein Nachrechnen, keine Sperre
    other = {
        "config/rules.yaml": "neu\n",
        "config/schedule.yaml": "neu\n",
        "pipeline/metrics/x.py": "neu\n",
        "pipeline/cli.py": "neu\n",
        "tests/test_metrics.py": "neu\n",
    }
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", RULES: "v1\n"})
    start_run(origin, {A: "a: 2\nbefund: v1\n"})
    start = origin._git(origin.work, "rev-parse", "HEAD").strip()
    origin.commit(other)
    out, result = recompute(origin, tmp_path)
    assert result is None
    assert out == {"code": start}
    # Übernahme auf das weitere main geht durch
    origin.patch({A: "a: 2\n"})
    origin.commit({k: v.replace("neu", "neuer") for k, v in other.items()})
    result, _ = origin.take_over()
    assert result.returncode == 0, result.stdout + result.stderr
    assert origin.main_file(A) == "a: 2\n"


@pytest.mark.parametrize(
    "path",
    [
        RULES,
        "pipeline/texts/checks.py",
        "pipeline/paths.py",
        "config/prompts/check.md",
        "config/glossary.yaml",
        "tests/test_texts_content.py",
        "uv.lock",
    ],
)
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


def test_ci_starts_only_after_a_push_to_main():
    # Das Skript selbst prüft tests/test_inhalte_workflow.py
    ci = job_step("uebernehmen", "CI auf main starten")
    assert ci["if"] == "${{ !cancelled() && steps.take.outputs.pushed == 'true' }}"
    assert "deploy/ci-start.sh ci.yml" in ci["run"] and "ci-web" not in ci["run"]
    assert TEXTE["jobs"]["uebernehmen"]["permissions"]["actions"] == "write"
    # «pushed» steht erst nach dem gelungenen Push
    take = job_step("uebernehmen", "Nach main übernehmen")["run"]
    assert take.index('[ "$pushed" = true ]') < take.index('echo "pushed=true"')


# --- Review R5: checks texts sieht die endgültigen Dateien -----------------------------------


def test_checks_texts_runs_after_k18_and_recompute():
    names = [s.get("name") for s in TEXTE["jobs"]["erzeugen"]["steps"]]
    order = [
        "Prüfen wie die CI (Befunde der Texte)",
        # vor dem Nachrechnen: ihr Hash hielte jede nachgerechnete Datei zurück
        "Direkt nur Geschäfte der Freigabeliste (K18)",
        "Stand von main holen",
        "Befunde mit dem Code des neusten main nachrechnen",
        "KI-Texte mit checks prüfen",
        "Änderungen als Patch",
    ]
    assert [names.index(n) for n in order] == sorted(names.index(n) for n in order)
    m1 = erzeugen_step("KI-Texte mit checks prüfen")
    assert m1["env"]["NEU"] == "${{ steps.nachrechnen.outputs.dir }}"
    assert erzeugen_step("Befunde mit dem Code des neusten main nachrechnen")["id"] == "nachrechnen"
    # Jeder Aufruf von checks texts im Code desselben Stands (vorher und nachher)
    assert m1["run"].count("checks_texts --raw") == 2
    assert "uv run python -m checks texts" in m1["run"].split("checks_texts()")[1].split("\n")[0]


def m1_env(tmp_path: Path, **env) -> dict:
    return {
        "PATH": fake_uv(tmp_path),
        "UV_LOG": str(tmp_path / "uv.log"),
        "UV_CHECKS_LOG": str(tmp_path / "checks.log"),
        "PYTHONPATH": str(ROOT),  # python3 -m deploy textbefunde (nur Standardbibliothek)
        **env,
    }


def checks_calls(tmp_path: Path) -> list[list[str]]:
    text = (tmp_path / "checks.log").read_text("utf-8")
    return [block.strip("\n").split("\n") for block in text.split("--\n") if block.strip()]


def test_checks_texts_after_recompute_uses_code_of_newest_main(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\nbefund: v1\n", RULES: "v1\n", "checks/__init__.py": ""})
    start_run(origin, {A: "a: 2\nbefund: v1\n", C: "c: 1\nbefund: v1\n"})
    origin.commit({RULES: "v2\n"})
    out, result = recompute(origin, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    neu = outputs(origin)["dir"]
    # Neuer Befund in 1.yaml (gab es auf main nicht): Geschäft zurückgehalten
    m1 = bash(
        origin,
        erzeugen_step("KI-Texte mit checks prüfen")["run"],
        NEU=neu,
        FAKE_FINDING="1",
        **m1_env(tmp_path),
    )
    assert m1.returncode == 0, m1.stdout + m1.stderr
    calls = checks_calls(tmp_path)
    assert len(calls) == 2  # nachher, dann dieselben Dateien auf main
    for call in calls:
        assert Path(call[0]).resolve() == Path(neu).resolve()
    after = calls[0]
    files = after[after.index("--files") + 1 : after.index("--json")]
    # Die endgültigen Dateien des Checkouts (nachgerechnet), nicht die Kopien im Arbeitsbaum
    assert files == [str(origin.work / A), str(origin.work / C)]
    assert after[after.index("--raw") + 1] == str(origin.work / "data" / "raw")
    assert (origin.work / A).read_text("utf-8") == "a: 1\nbefund: v1\n"  # wie auf main
    assert (origin.work / C).read_text("utf-8") == "c: 1\nbefund: v2\n"  # nachgerechnet
    assert "person_name" in (origin.temp / "zurueckgehalten-checks.md").read_text("utf-8")
    assert not Path(neu).exists()  # Arbeitsbaum danach weg


def test_checks_texts_without_recompute_uses_checkout(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n"})
    start_run(origin, {A: "a: 2\n"})
    m1 = bash(
        origin, erzeugen_step("KI-Texte mit checks prüfen")["run"], NEU="", **m1_env(tmp_path)
    )
    assert m1.returncode == 0, m1.stdout + m1.stderr
    (call,) = checks_calls(tmp_path)
    assert Path(call[0]).resolve() == origin.work.resolve()
    assert (origin.work / A).read_text("utf-8") == "a: 2\n"


def test_checks_texts_stops_without_worktree(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n"})
    start_run(origin, {A: "a: 2\n"})
    script = erzeugen_step("KI-Texte mit checks prüfen")["run"]
    m1 = bash(origin, script, NEU=str(origin.temp / "neu"), **m1_env(tmp_path))
    assert m1.returncode != 0
    assert "Arbeitsbaum des Nachrechnens fehlt" in m1.stdout
    assert not (tmp_path / "checks.log").exists()


# --- Review R3: Pull Request trotz Regeländerung, Hinweis zuoberst ----------------------------

FAKE_GH = r"""#!/usr/bin/env bash
# Nachgebautes gh: nur «gh api --method POST …/pulls», Text des Pull Requests nach FAKE_BODY
for a in "$@"; do case "$a" in body=@*) cp "${a#body=@}" "$FAKE_BODY" ;; esac; done
echo "https://example.org/pull/1"
"""


def open_pr(origin: Origin, tmp_path: Path, force: str = ""):
    """Schritt «Branch pushen und Pull Request öffnen» gegen das lokale main."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH, "utf-8")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    (origin.temp / "texte" / "zusammenfassung.md").write_text("## KI-Texte Session 5216\n", "utf-8")
    result = origin.run(
        job_step("pull-request", "Branch pushen und Pull Request öffnen")["run"],
        LABEL="Session 5216",
        SLUG="5216",
        FAILED="false",
        FORCE=force,
        CODE=origin.code,
        TEXTE_REGELN=REGELN,
        GITHUB_REPOSITORY="owner/repo",
        GITHUB_SERVER_URL="https://example.org",
        FAKE_BODY=str(tmp_path / "body.md"),
        PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
    )
    body = (tmp_path / "body.md").read_text("utf-8") if (tmp_path / "body.md").exists() else ""
    return result, body


def pushed_branch(origin: Origin) -> str:
    refs = origin._git(origin.bare, "for-each-ref", "--format=%(refname:short)", "refs/heads/texte")
    (branch,) = refs.split()
    return branch


def test_pull_request_opens_with_hint_on_top_when_rules_moved(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", RULES: "v1\n"})
    origin.patch({A: "a: 2\n"})
    origin.commit({RULES: "v2\n", "config/prompts/check.md": "neu\n"})
    result, body = open_pr(origin, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (
        "::warning::Regeln oder Code der Befunde auf main seit dem Rechnen geändert"
        in result.stdout
    )
    # Der bestehende Hinweis steht zuoberst, als Warnung, mit den geänderten Dateien
    first = body.split("\n\n")[0]
    assert first.startswith("> [!WARNING]\n> **Vor dem Merge nachrechnen.**")
    assert "`config/prompts/check.md`, `config/texts.yaml`" in first
    assert "**Vor dem Merge:** Hat main seit diesem Lauf" in first
    assert "pipeline.texts check --files" in first
    assert body.count("**Vor dem Merge:**") == 1
    branch = pushed_branch(origin)
    assert origin._git(origin.bare, "show", f"{branch}:{A}") == "a: 2\n"
    message = origin._git(origin.bare, "log", "-1", "--format=%B", branch)
    assert "vor dem Merge nachrechnen" in message
    assert "Hinweis zuoberst im Pull Request" in origin.summary


def test_pull_request_without_rule_change_keeps_hint_below(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", RULES: "v1\n"})
    origin.patch({A: "a: 2\n"})
    origin.commit({B: "b: 1\n", "config/rules.yaml": "neu\n"})  # ausserhalb TEXTE_REGELN
    result, body = open_pr(origin, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "::warning::" not in result.stdout
    assert body.startswith("**Merge nur mit Freigabe.**")
    assert "[!WARNING]" not in body
    assert "**Vor dem Merge:** Hat main seit diesem Lauf" in body
    assert "vor dem Merge nachrechnen" not in origin._git(
        origin.bare, "log", "-1", "--format=%B", pushed_branch(origin)
    )


def test_pull_request_with_unreadable_code_warns_on_top(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n"})
    origin.patch({A: "a: 2\n"})
    origin.code = "f" * 40  # Stand der Befunde nicht lesbar
    result, body = open_pr(origin, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert body.startswith("> [!WARNING]")
    assert "nicht feststellbar" in body.split("\n\n")[0]


def test_pull_request_step_never_stops_for_rules():
    script = job_step("pull-request", "Branch pushen und Pull Request öffnen")["run"]
    assert "kein Pull Request. Lauf neu starten" not in script
    # «uebernehmen» bricht weiter ab (Klasse B, Muster in config/stoerungen.yaml)
    take = job_step("uebernehmen", "Nach main übernehmen")["run"]
    assert "Regeln oder Code der Befunde auf main seit dem Rechnen geändert" in take


# --- Neuprüfung (force recheck) ----------------------------------------------------------------


def check_inputs(tmp_path: Path, **given) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    """Schritt «Eingaben prüfen» mit den Eingaben des Workflows (Standardwerte wie dort)."""
    env = {
        "SESSION": "",
        "IDS": "",
        "LIMIT": "",
        "MAX_NEW": "",
        "SET": "",
        "MODE": "run",
        "PUBLISH": "direct",
        "MODELS": "",
        "N": "20",
        "KINDS": "",
        "FORCE": "",
        **given,
    }
    output = tmp_path / "inputs.txt"
    output.unlink(missing_ok=True)
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", erzeugen_step("Eingaben prüfen")["run"]],
        env={**os.environ, **env, "GITHUB_OUTPUT": str(output)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    lines = output.read_text("utf-8").splitlines() if output.exists() else []
    return result, dict(line.split("=", 1) for line in lines)


@pytest.mark.parametrize(
    "given",
    [
        {"SESSION": "5215,5216"},
        {"SESSION": "5214 5215 5216", "PUBLISH": "pr"},
        {"SESSION": "5216", "IDS": "26.046,20260047"},
        {"SESSION": "5216", "LIMIT": "5"},
    ],
)
def test_recheck_allowed(tmp_path, given):
    result, out = check_inputs(tmp_path, FORCE="recheck", **given)
    assert result.returncode == 0, result.stdout + result.stderr
    assert out["force"] == "recheck"
    assert out["kinds"] == ""


@pytest.mark.parametrize(
    "given, error",
    [
        ({"SESSION": "5215,5216", "IDS": "26.046"}, "ids und limit nur mit einer Session"),
        ({"SESSION": "5216", "KINDS": "summary"}, "kinds nur mit force rewrite oder translate"),
        ({"SESSION": "5216", "MAX_NEW": "10"}, "nicht zusammen mit set oder max_new"),
        ({"SET": "pruefsatz", "PUBLISH": "pr"}, "nicht zusammen mit set oder max_new"),
        ({"SESSION": "5216", "MODE": "compare"}, "kinds und force nur mit mode run"),
        ({"SESSION": ""}, "session fehlt"),
    ],
)
def test_recheck_refused(tmp_path, given, error):
    result, _ = check_inputs(tmp_path, FORCE="recheck", **given)
    assert result.returncode != 0
    assert error in result.stdout


def test_other_forces_still_need_ids_and_one_session(tmp_path):
    for force, kinds in (("rewrite", "summary"), ("regenerate", ""), ("translate", "teaser")):
        result, _ = check_inputs(tmp_path, FORCE=force, KINDS=kinds, SESSION="5215,5216")
        assert result.returncode != 0, force
        assert "nur mit ids und einer Session" in result.stdout
    result, _ = check_inputs(tmp_path, FORCE="nachpruefen", SESSION="5216", IDS="26.046")
    assert result.returncode != 0
    assert "recheck" in result.stdout


def test_recheck_run_and_queue():
    script = erzeugen_step("Texte schreiben und prüfen (Infomaniak)")["run"]
    assert '[ "$FORCE" != recheck ] || args+=(--recheck)' in script
    # --recheck kommt in den Aufruf pro Session, nicht in den Prüfsatz
    assert script.index("args+=(--recheck)") > script.index('args=(run --session "$session"')
    # Ein Lauf nach dem anderen (Entscheid vom 17.12.2026): Neuprüfung in der Gruppe «texte»
    group = " ".join(TEXTE["concurrency"]["group"].split())
    assert "recheck" not in group and group.endswith("|| 'texte' }}")
    assert TEXTE["concurrency"]["cancel-in-progress"] is False
    trigger = TEXTE.get("on", TEXTE.get(True))  # PyYAML liest «on» als True
    assert "recheck" in trigger["workflow_dispatch"]["inputs"]["force"]["description"]


def test_recheck_noted_in_commit_and_pull_request(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n"})
    origin.patch({A: "a: 2\n"})
    result, _ = origin.take_over(force="recheck")
    assert result.returncode == 0, result.stdout + result.stderr
    message = origin.main_message()
    assert "Neuprüfung (force recheck)" in message
    assert "Nur Geschäfte der Freigabeliste (K18" in message
    origin.patch({B: "b: 1\n"})
    result, body = open_pr(origin, tmp_path, force="recheck")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Neuprüfung (`force: recheck`)" in body


def test_recheck_never_retried():
    """Ohne force liefe ein Nachversuch der Neuprüfung als normaler Lauf und schriebe Texte."""
    from deploy import stoerung as st

    cfg = st.load_config()
    inputs = {"session": "5215 5216", "mode": "run", "publish": "direct", "force": "recheck"}
    out, reason = st.retry_inputs(cfg, "texte.yml", "texte.yml", inputs, {})
    assert out is None and "recheck" in reason
    out, _ = st.retry_inputs(cfg, "texte.yml", "texte.yml", {**inputs, "force": ""}, {})
    assert out is not None and "force" not in out
