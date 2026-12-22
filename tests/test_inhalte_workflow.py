"""Workflow «Inhalte» (.github/workflows/inhalte.yml): Übersetzungen nach einer Bearbeitung in de.

Prüft ohne GitHub die Prüfung der Liste aus `pipeline.texts apply-draft --translate-out` (Job
«pruefen») und den Schritt «fr und it neu übersetzen» (Job «uebernehmen») mit einem
nachgebauten `gh`: jeder Wert geprüft, nur Geschäfte des Commits, ein Lauf pro Session und
Textarten. Dazu aus texte.yml die eigene Warteschlange jeder Übersetzung (concurrency) und der
Schritt «Nach main übernehmen» gegen ein lokales main: nur Dateien, die main seit dem Start nicht
geändert hat, Änderungsliste nur der übernommenen, mehrere Versuche beim Push. Ebenso der Schritt
«Nur Inhaltsdateien übernehmen» aus inhalte.yml: Abbruch, wenn main die Prüfregeln seit dem
Auslösen geändert hat. Zuletzt der Start der CI nach einem Commit aus Actions (deploy/ci-start.sh).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "inhalte.yml").read_text("utf-8"))
TEXTE = yaml.safe_load((ROOT / ".github" / "workflows" / "texte.yml").read_text("utf-8"))
pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("jq") is None, reason="bash oder jq fehlt"
)


def step(job: str, name: str) -> dict:
    return next(s for s in WORKFLOW["jobs"][job]["steps"] if s.get("name") == name)


def validator() -> str:
    """jq-Programm, mit dem «pruefen» die Liste der Übersetzungen prüft."""
    script = step("pruefen", "KI-Texte übernehmen und prüfen")["run"]
    m = re.search(r"jq -c --argjson max \"\$MAX_TRANSLATE\" '(.*?)' \"\$RUNNER_TEMP", script, re.S)
    assert m, "Prüfung der Übersetzungen nicht gefunden"
    return m.group(1)


def check_list(value) -> bool:
    result = subprocess.run(
        ["jq", "-c", "--argjson", "max", str(WORKFLOW["env"]["MAX_TRANSLATE"]), validator()],
        input=json.dumps(value),
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def test_limits_match_redaktion():
    lib = (ROOT / "deploy" / "redaktion" / "lib.php").read_text("utf-8")
    model = (ROOT / "web" / "src" / "editor" / "kiModel.ts").read_text("utf-8")
    n = WORKFLOW["env"]["MAX_TRANSLATE"]
    assert f"const MAX_TRANSLATE = {n};" in lib
    assert f"export const MAX_TRANSLATE = {n}\n" in model
    job = WORKFLOW["jobs"]["uebernehmen"]
    # actions: write nur im Job «uebernehmen», der Workflow sonst nur lesend
    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert "permissions" not in WORKFLOW["jobs"]["pruefen"]
    assert job["permissions"] == {"contents": "write", "actions": "write"}
    # Übersetzung nur nach dem Commit, ohne Ausdrücke im Skript
    translate = step("uebernehmen", "fr und it neu übersetzen")
    assert "steps.commit.outcome == 'success'" in translate["if"]
    assert "${{" not in translate["run"]
    assert step("uebernehmen", "Nur Inhaltsdateien übernehmen")["id"] == "commit"


def test_list_checked_before_commit():
    ok = {"number": "24.472", "session": 5216, "kinds": ["summary"]}
    assert check_list([])
    assert check_list([ok, {"number": "20254111", "session": 5215, "kinds": ["teaser", "summary"]}])
    bad = [
        {},
        "24.472",
        [{**ok, "number": 24.472}],
        [{**ok, "number": "24.472; rm -rf /"}],
        [{**ok, "number": "24.472\n"}],
        [{**ok, "session": "5216"}],
        [{**ok, "session": 999}],
        [{**ok, "session": 10000}],
        [{**ok, "session": 5216.5}],
        [{**ok, "kinds": []}],
        [{**ok, "kinds": "summary"}],
        [{**ok, "kinds": ["summary", "summary"]}],
        [{**ok, "kinds": ["title"]}],
        [{**ok, "text": "Satz"}],
        [ok, ok],
        [{**ok, "number": str(i)} for i in range(WORKFLOW["env"]["MAX_TRANSLATE"] + 1)],
    ]
    for value in bad:
        assert not check_list(value), value


FAKE_GH = r"""#!/usr/bin/env python3
# Nachgebautes gh: hält jeden Start von `gh workflow run` in state.json fest.
import json, os, sys
state_file = os.environ["FAKE_STATE"]
state = json.load(open(state_file))
args = sys.argv[1:]
if args[:2] != ["workflow", "run"]:
    sys.exit(2)
if state.get("fail_dispatch"):
    sys.exit(1)
inputs = dict(a.split("=", 1) for a in args[args.index("-f") :] if "=" in a)
state["dispatches"].append({"workflow": args[2], "inputs": inputs})
json.dump(state, open(state_file, "w"))
"""


def run_step(tmp_path: Path, translate, committed: list[str], **extra):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH, "utf-8")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    temp = tmp_path / "temp"
    temp.mkdir(exist_ok=True)
    (temp / "uebernommen.txt").write_text("".join(f"{x}\n" for x in committed), "utf-8")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"dispatches": [], **extra}), "utf-8")
    summary = tmp_path / "summary.md"
    script = step("uebernehmen", "fr und it neu übersetzen")["run"]
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_STATE": str(state),
        "GH_TOKEN": "x",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_STEP_SUMMARY": str(summary),
        "RUNNER_TEMP": str(temp),
        "TRANSLATE": translate if isinstance(translate, str) else json.dumps(translate),
        "MAX_TRANSLATE": str(WORKFLOW["env"]["MAX_TRANSLATE"]),
    }
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    data = json.loads(state.read_text("utf-8"))
    text = summary.read_text("utf-8") if summary.exists() else ""
    return result, data["dispatches"], text


def entry(number: str, session: int = 5216, kinds=("summary",)) -> dict:
    return {"number": number, "session": session, "kinds": list(kinds)}


def test_one_dispatch_per_session_and_kinds(tmp_path):
    result, dispatches, summary = run_step(
        tmp_path,
        [
            entry("24.472"),
            entry("20254111", 5215, ("teaser", "summaryEasy")),
            entry("24.473"),
            entry("24.480", 5216, ("teaser", "summary")),
        ],
        ["20244472", "24.472", "20254111", "24.473", "24.480"],
    )
    assert result.returncode == 0, result.stdout + result.stderr
    base = {"mode": "run", "publish": "direct", "force": "translate"}
    assert dispatches == [
        {
            "workflow": "texte.yml",
            "inputs": {**base, "session": "5215", "ids": "20254111", "kinds": "summaryEasy,teaser"},
        },
        {
            "workflow": "texte.yml",
            "inputs": {**base, "session": "5216", "ids": "24.472,24.473", "kinds": "summary"},
        },
        {
            "workflow": "texte.yml",
            "inputs": {**base, "session": "5216", "ids": "24.480", "kinds": "summary,teaser"},
        },
    ]
    assert "Session 5216, summary: 24.472, 24.473: Lauf «KI-Texte» gestartet" in summary


def test_only_valid_entries_of_this_commit(tmp_path):
    bad = [
        {"number": "24.472;id", "session": 5216, "kinds": ["summary"]},
        {"number": "24.474", "session": 52160, "kinds": ["summary"]},
        {"number": "24.475", "session": 5216, "kinds": ["summary", "summary"]},
        {"number": "24.476", "session": 5216, "kinds": ["summary $(id)"]},
        {"number": "24.477", "session": 5216, "kinds": "summary"},
        entry("24.478"),
        entry("24.479"),
        entry("24.479"),
    ]
    result, dispatches, summary = run_step(tmp_path, bad, ["24.479"])
    assert result.returncode != 0
    assert [d["inputs"]["ids"] for d in dispatches] == ["24.479"]
    assert summary.count("ein Auftrag ungültig") == 5
    assert "24.478 (Session 5216, summary): nicht in diesem Commit" in summary
    assert "doppelt" in summary
    assert "$(id)" not in summary and ";id" not in summary


def test_list_limit_and_form(tmp_path):
    many = [entry(f"24.{n}") for n in range(WORKFLOW["env"]["MAX_TRANSLATE"] + 1)]
    result, dispatches, _ = run_step(tmp_path, many, [e["number"] for e in many])
    assert result.returncode != 0 and dispatches == []
    result, dispatches, _ = run_step(tmp_path, '{"number": "24.472"}', ["24.472"])
    assert result.returncode != 0 and dispatches == []


def test_failed_dispatch_is_reported(tmp_path):
    result, dispatches, summary = run_step(
        tmp_path, [entry("24.472")], ["24.472"], fail_dispatch=True
    )
    assert result.returncode != 0 and dispatches == []
    assert "Start fehlgeschlagen" in summary


def test_each_translation_has_its_own_queue():
    # Kein Lauf verdrängt eine wartende Übersetzung (eine gemeinsame Gruppe hielte nur einen
    # wartenden Lauf), und eine Übersetzung verdrängt keinen Lauf des Zeitplans.
    group = TEXTE["concurrency"]["group"]
    assert "inputs.force == 'translate'" in group
    assert "format('texte-translate-{0}', github.run_id)" in group
    assert group.endswith("|| 'texte' }}")
    assert TEXTE["concurrency"]["cancel-in-progress"] is False


def take_over_script() -> str:
    script = next(
        s["run"]
        for s in TEXTE["jobs"]["uebernehmen"]["steps"]
        if s.get("name") == "Nach main übernehmen"
    )
    pause = "sleep $((RANDOM % 16 + 5))"
    assert pause in script
    return script.replace(pause, "true")


class Origin:
    """main als lokales Repo (file://), dazu ein Klon wie im Job «uebernehmen»."""

    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.bare = tmp_path / "origin.git"
        self.work = tmp_path / "work"
        self.temp = tmp_path / "temp"
        (self.temp / "texte").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.bare)], check=True)
        self.seed = tmp_path / "seed"
        self._git(None, "clone", "-q", self.url, str(self.seed))
        self._config(self.seed)

    @property
    def url(self) -> str:
        return self.bare.as_uri()

    def _git(self, cwd, *args) -> str:
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
        ).stdout

    def _config(self, repo: Path):
        self._git(repo, "config", "user.email", "t@example.org")
        self._git(repo, "config", "user.name", "t")

    def commit(self, files: dict[str, str], message: str = "main"):
        """Dateien auf main schreiben (über den Klon seed) und pushen."""
        if self.has_main():
            self._git(self.seed, "pull", "-q", "origin", "main")
        for name, text in files.items():
            path = self.seed / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf-8")
        self._git(self.seed, "add", "-A")
        self._git(self.seed, "commit", "-q", "-m", message)
        self._git(self.seed, "push", "-q", "origin", "HEAD:main")

    def has_main(self) -> bool:
        return bool(self._git(self.bare, "branch", "--list", "main").strip())

    def patch(self, files: dict[str, str]):
        """Patch wie «erzeugen» (git diff --cached --binary) gegen den heutigen Stand von main."""
        start = self.tmp / "start"
        if start.exists():
            shutil.rmtree(start)
        self._git(None, "clone", "-q", self.url, str(start))
        rows = []
        for name, text in files.items():
            path = start / name
            code = "M" if path.exists() else "A"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf-8")
            what = "neu" if code == "A" else "geändert"
            rows.append(f"{name}\t- {Path(name).stem}: {what}, Prüfung pass\n")
        self._git(start, "add", "-A")
        diff = self._git(start, "diff", "--cached", "--binary")
        # Ausgabe code von «erzeugen»: Stand, mit dessen Code die Befunde gerechnet sind
        self.code = self._git(start, "rev-parse", "HEAD").strip()
        (self.temp / "texte" / "texte.patch").write_text(diff, "utf-8")
        (self.temp / "texte" / "aenderungen.tsv").write_text("".join(rows), "utf-8")
        (self.temp / "texte" / "zurueckgehalten.md").write_text("", "utf-8")
        (self.temp / "texte" / "nachgerechnet.md").write_text("", "utf-8")

    def run(self, script: str, before=None, **env):
        """Ein Skript eines Schritts in einem frischen Klon von main ausführen."""
        if self.work.exists():
            shutil.rmtree(self.work)
        self._git(None, "clone", "-q", "--depth=1", self.url, str(self.work))
        if before:
            before()
        summary = self.tmp / "summary.md"
        output = self.tmp / "output.txt"
        for f in (summary, output):
            f.unlink(missing_ok=True)
        result = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", script],
            cwd=self.work,
            env={
                **os.environ,
                "GH_TOKEN": "x",
                "RUN_URL": "https://example.org/run",
                "RUNNER_TEMP": str(self.temp),
                "GITHUB_STEP_SUMMARY": str(summary),
                "GITHUB_OUTPUT": str(output),
                **env,
            },
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.summary = summary.read_text("utf-8") if summary.exists() else ""
        self.output = output.read_text("utf-8") if output.exists() else ""
        return result

    def take_over(self, before_push=None, force: str = "", **env):
        """Schritt «Nach main übernehmen» aus texte.yml."""
        result = self.run(
            take_over_script(),
            before=before_push,
            LABEL="Session 5216",
            SLUG="5216",
            FAILED="false",
            FORCE=force,
            CODE=self.code,
            TEXTE_REGELN=TEXTE["env"]["TEXTE_REGELN"],
            **env,
        )
        return result, self.summary

    def main_file(self, name: str) -> str | None:
        try:
            return self._git(self.bare, "show", f"main:{name}")
        except subprocess.CalledProcessError:
            return None

    def main_message(self) -> str:
        return self._git(self.bare, "log", "-1", "--format=%B", "main")


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt")
A, B, C = (f"content/businesses/{n}.yaml" for n in (1, 2, 3))


@needs_git
def test_take_over_skips_files_changed_on_main(tmp_path):
    origin = Origin(tmp_path)
    lines = "".join(f"z{i}: 0\n" for i in range(12))
    origin.commit({A: "a: 1\n", B: lines})
    # Der Lauf ändert 1.yaml, die letzte Zeile von 2.yaml und legt 3.yaml neu an
    origin.patch({A: "a: 2\n", B: lines.replace("z11: 0", "z11: 2"), C: "c: 1\n"})
    # Inzwischen auf main: die erste Zeile von 2.yaml (überschneidet sich nicht mit dem Lauf)
    origin.commit({B: lines.replace("z0: 0", "z0: 3")})
    result, summary = origin.take_over()
    assert result.returncode == 0, result.stdout + result.stderr
    assert origin.main_file(A) == "a: 2\n"
    assert origin.main_file(C) == "c: 1\n"
    # 2.yaml bleibt ganz wie auf main, auch ohne Überschneidung
    assert origin.main_file(B) == lines.replace("z0: 0", "z0: 3")
    message = origin.main_message()
    assert "2 Dateien, erzeugt und geprüft" in message
    head, _, rest = message.partition("Nicht übernommen")
    assert "- 1: geändert" in head and "- 3: neu" in head and "- 2:" not in head
    assert "- 2: geändert" in rest
    assert "Nicht übernommen, auf main seit dem Start geändert (1)" in summary


@needs_git
def test_take_over_retries_when_main_moves(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", B: "b: 1\n"})
    origin.patch({A: "a: 2\n"})
    # main bewegt sich nach dem Klon des Jobs (andere Übersetzung, andere Datei): der erste
    # Push scheitert, der zweite Versuch auf dem neusten Stand bringt 1.yaml nach main.
    result, _ = origin.take_over(before_push=lambda: origin.commit({B: "b: 2\n"}))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Versuch 2" in result.stdout + result.stderr
    assert origin.main_file(A) == "a: 2\n"
    assert origin.main_file(B) == "b: 2\n"


@needs_git
def test_take_over_fails_when_nothing_fits(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n"})
    origin.patch({A: "a: 2\n", B: "b: 1\n"})
    origin.commit({A: "a: 3\n", B: "b: 3\n"})
    result, _ = origin.take_over()
    assert result.returncode != 0
    assert "alle Dateien seit dem Start geändert" in result.stdout
    assert origin.main_file(A) == "a: 3\n"


@needs_git
def test_take_over_of_translation_ends_red_when_a_file_is_skipped(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "a: 1\n", B: "b: 1\n"})
    origin.patch({A: "a: 2\n", B: "b: 2\n"})
    origin.commit({B: "b: 3\n"})
    result, summary = origin.take_over(force="translate")
    # 1.yaml ist auf main, der Lauf endet trotzdem rot: die Übersetzung von 2.yaml fehlt
    assert result.returncode != 0
    assert "Übersetzungen nicht übernommen" in result.stdout
    assert origin.main_file(A) == "a: 2\n"
    assert "pushed=true" in origin.output
    assert "Übersetzung auf Klick" in origin.main_message()
    # Die Website wird trotzdem gebaut (Dashboard frisch)
    site = next(
        s
        for s in TEXTE["jobs"]["uebernehmen"]["steps"]
        if s.get("name") == "Website bauen (Dashboard KI-Texte)"
    )
    assert "steps.take.outputs.pushed == 'true'" in site["if"]


def draft_script() -> str:
    script = step("uebernehmen", "Nur Inhaltsdateien übernehmen")["run"]
    pause = "sleep $((RANDOM % 16 + 5))"
    assert pause in script
    return script.replace(pause, "true")


def draft_patch(origin: Origin, files: dict[str, str]):
    """Patch eines Entwurfs wie «pruefen» (nur geänderte Dateien) gegen den Stand von main."""
    start = origin.tmp / "start"
    if start.exists():
        shutil.rmtree(start)
    origin._git(None, "clone", "-q", origin.url, str(start))
    for name, text in files.items():
        (start / name).write_text(text, "utf-8")
    folder = origin.temp / "inhalte"
    folder.mkdir(exist_ok=True)
    (folder / "inhalte.patch").write_text(origin._git(start, "diff"), "utf-8")
    ids = sorted(Path(n).stem for n in files if n.startswith("content/businesses/"))
    # Commit beim Auslösen (github.sha): mit diesem Stand hat «pruefen» gerechnet
    origin.code = origin._git(start, "rev-parse", "HEAD").strip()
    (folder / "ids.txt").write_text("".join(f"{i}\n" for i in ids), "utf-8")
    (folder / "aenderungen.md").write_text("- Änderung\n", "utf-8")


def take_draft(origin: Origin, before=None):
    """Schritt «Nur Inhaltsdateien übernehmen» aus inhalte.yml."""
    env = WORKFLOW["env"]
    return origin.run(
        draft_script(),
        before=before,
        ENTWURF="e1",
        CODE=origin.code,
        TEXTE_REGELN=env["TEXTE_REGELN"],
        SEITEN_REGELN=env["SEITEN_REGELN"],
        CHECKS_REGELN=env["CHECKS_REGELN"],
    )


@needs_git
def test_draft_is_reapplied_when_main_moves_elsewhere(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "number: '24.1'\na: 1\n", B: "b: 1\n"})
    draft_patch(origin, {A: "number: '24.1'\na: 2\n"})
    # Inzwischen bringt eine Übersetzung 2.yaml nach main
    result = take_draft(origin, before=lambda: origin.commit({B: "b: 2\n"}))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Versuch 2" in result.stdout + result.stderr
    assert origin.main_file(A) == "number: '24.1'\na: 2\n"
    assert origin.main_file(B) == "b: 2\n"


@needs_git
def test_draft_stops_when_main_changed_its_file(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: "number: '24.1'\na: 1\n", B: "b: 1\n"})
    draft_patch(origin, {A: "number: '24.1'\na: 2\n"})
    # Inzwischen ändert main dieselbe Datei weiter unten (der Patch passte noch)
    result = take_draft(origin, before=lambda: origin.commit({A: "number: '24.1'\na: 1\nz: 1\n"}))
    assert result.returncode != 0
    assert "bitte Editor neu laden" in result.stdout
    assert origin.main_file(A) == "number: '24.1'\na: 1\nz: 1\n"


PAGE = "web/src/content/seiten/about.json"
KI_RULE, PAGE_RULE = "config/texts.yaml", "web/src/content/rules.ts"
OLD_KI, NEW_KI = "number: '24.1'\na: 1\n", "number: '24.1'\na: 2\n"


def test_rule_paths_of_drafts():
    env = WORKFLOW["env"]
    # Eine Liste für KI-Texte: ändert sie sich in texte.yml, hier nachführen
    assert env["TEXTE_REGELN"].split() == TEXTE["env"]["TEXTE_REGELN"].split()
    # Der Schritt «KI-Texte mit checks prüfen» rechnet mit diesem Code und dieser Datei
    assert env["CHECKS_REGELN"].split() == ["checks", "config/checks.yaml"]
    pages = env["SEITEN_REGELN"].split()
    for p in pages:
        assert (ROOT / p).is_file(), p
    # Genau das Prüfskript, was es importiert und was es ausser den Seiten liest
    script = (ROOT / "web" / "scripts" / "check-content.mjs").read_text("utf-8")
    imports = re.findall(r"from '\.\./(src/[^']+)'", script)
    assert imports == ["src/content/rules.ts"]
    assert re.findall(r"join\(dir, '([^']+)'", script) == ["schema.json", "seiten", "seiten"]
    assert set(pages) == {
        "web/scripts/check-content.mjs",
        "web/src/content/schema.json",
        *(f"web/{i}" for i in imports),
    }
    rules = (ROOT / "web" / "src" / "content" / "rules.ts").read_text("utf-8")
    assert not re.search(r"^\s*(import\b|export .* from )", rules, re.M), "SEITEN_REGELN nachführen"


def test_draft_compares_with_the_commit_pruefen_used():
    def checkout(job: str) -> dict:
        steps = WORKFLOW["jobs"][job]["steps"]
        return next(s for s in steps if s.get("uses", "").startswith("actions/checkout@"))["with"]

    # «pruefen» rechnet mit dem Commit beim Auslösen, «uebernehmen» beginnt auf dem neusten main
    assert "ref" not in checkout("pruefen")
    assert checkout("uebernehmen")["ref"] == "refs/heads/main"
    take = step("uebernehmen", "Nur Inhaltsdateien übernehmen")
    assert take["env"]["CODE"] == "${{ github.sha }}"
    assert "${{" not in take["run"]


@needs_git
@pytest.mark.parametrize("second_attempt", [False, True])
@pytest.mark.parametrize(
    ("file", "old", "new", "rule"),
    [
        (A, OLD_KI, NEW_KI, KI_RULE),
        (A, OLD_KI, NEW_KI, "pipeline/texts/checks.py"),
        (A, OLD_KI, NEW_KI, "checks/text_files.py"),
        (PAGE, "{}\n", '{"a": 1}\n', PAGE_RULE),
        (PAGE, "{}\n", '{"a": 1}\n', "web/src/content/schema.json"),
    ],
)
def test_draft_stops_when_rules_changed(tmp_path, file, old, new, rule, second_attempt):
    origin = Origin(tmp_path)
    origin.commit({file: old, KI_RULE: "v1\n", PAGE_RULE: "v1\n"})
    draft_patch(origin, {file: new})

    def change():
        origin.commit({rule: "v2\n"})

    if not second_attempt:
        change()
    result = take_draft(origin, before=change if second_attempt else None)
    assert result.returncode != 0
    assert ("Versuch 2" in result.stdout) is second_attempt
    assert "Die Prüfregeln auf main haben sich seit dem Start geändert" in result.stdout
    assert "bitte noch einmal veröffentlichen" in result.stdout
    assert origin.main_file(file) == old


@needs_git
@pytest.mark.parametrize("second_attempt", [False, True])
@pytest.mark.parametrize(
    ("file", "old", "new", "others"),
    [
        # Regeln der jeweils anderen Texte und übriger Code halten den Entwurf nicht auf
        (A, OLD_KI, NEW_KI, [PAGE_RULE, "config/rules.yaml", "pipeline/metrics/x.py"]),
        (PAGE, "{}\n", '{"a": 1}\n', [KI_RULE, "web/src/App.tsx", "web/src/content/seiten/x.json"]),
    ],
)
def test_draft_passes_when_other_files_changed(tmp_path, file, old, new, others, second_attempt):
    origin = Origin(tmp_path)
    origin.commit({file: old, KI_RULE: "v1\n", PAGE_RULE: "v1\n"})
    draft_patch(origin, {file: new})

    def change():
        origin.commit(dict.fromkeys(others, "v2\n"))

    if not second_attempt:
        change()
    result = take_draft(origin, before=change if second_attempt else None)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ("Versuch 2" in result.stdout) is second_attempt
    assert origin.main_file(file) == new
    assert origin.main_file(others[0]) == "v2\n"
    # CI Web startet nur bei Seitentexten
    assert ("pages=true" in origin.output) is (file == PAGE)


@needs_git
def test_draft_with_both_kinds_needs_both_rules(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: OLD_KI, PAGE: "{}\n", KI_RULE: "v1\n", PAGE_RULE: "v1\n"})
    draft_patch(origin, {A: NEW_KI, PAGE: '{"a": 1}\n'})
    origin.commit({PAGE_RULE: "v2\n"})
    assert take_draft(origin).returncode != 0
    assert origin.main_file(A) == OLD_KI and origin.main_file(PAGE) == "{}\n"


@needs_git
def test_draft_stops_when_its_file_changed_before_the_first_push(tmp_path):
    origin = Origin(tmp_path)
    origin.commit({A: OLD_KI})
    draft_patch(origin, {A: NEW_KI})
    origin.commit({A: OLD_KI + "x: 0\ny: 0\nz: 1\n"})
    result = take_draft(origin)
    assert result.returncode != 0
    assert "bitte Editor neu laden" in result.stdout
    assert origin.main_file(A) == OLD_KI + "x: 0\ny: 0\nz: 1\n"


# --- CI nach einem Commit aus Actions (deploy/ci-start.sh) -------------------------------------

# Nachgebautes gh: `gh api …/runs?head_sha=…` filtert state.json mit dem echten jq-Programm,
# `gh workflow run` hält den Start fest und legt wie GitHub einen wartenden Lauf an.
FAKE_CI_GH = r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys
state_file = os.environ["FAKE_STATE"]
state = json.load(open(state_file))
args = sys.argv[1:]
if args[0] == "api":
    if state.get("fail_api"):
        sys.exit(1)
    pattern = r"/workflows/([^/]+)/runs\?head_sha=([0-9a-f]{40})&"
    workflow, sha = re.search(pattern, args[1]).groups()
    runs = [r for r in state["runs"] if r["workflow"] == workflow and r["head_sha"] == sha]
    data = json.dumps({"workflow_runs": runs})
    program = args[args.index("--jq") + 1]
    sys.exit(subprocess.run(["jq", "-r", program], input=data, text=True).returncode)
assert args[:2] == ["workflow", "run"] and args[3:] == ["--repo", "owner/repo", "--ref", "main"]
if args[2] in state.get("fail_dispatch", []):
    sys.exit(1)
state["started"].append(args[2])
state["runs"].append({"workflow": args[2], "head_sha": state["main"], "event": "workflow_dispatch",
                      "status": "queued", "conclusion": None})
json.dump(state, open(state_file, "w"))
"""


class CiStart:
    """Schritt «CI auf main starten» eines der beiden Workflows gegen ein lokales main."""

    def __init__(self, tmp_path: Path):
        self.origin = Origin(tmp_path)
        script = (ROOT / "deploy" / "ci-start.sh").read_text("utf-8")
        self.origin.commit({"deploy/ci-start.sh": script})
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_CI_GH, "utf-8")
        (bin_dir / "gh").chmod(0o755)
        self.path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        self.file = tmp_path / "state.json"
        self.runs: list[dict] = []

    @property
    def main(self) -> str:
        return self.origin._git(self.origin.bare, "rev-parse", "main").strip()

    def run(self, workflow: dict = WORKFLOW, pages: str = "", **state):
        steps = workflow["jobs"]["uebernehmen"]["steps"]
        ci = next(s for s in steps if s.get("name") == "CI auf main starten")
        data = {"main": self.main, "runs": self.runs, "started": [], **state}
        self.file.write_text(json.dumps(data), "utf-8")
        result = self.origin.run(
            ci["run"],
            PATH=self.path,
            FAKE_STATE=str(self.file),
            GITHUB_REPOSITORY="owner/repo",
            PAGES=pages,
        )
        data = json.loads(self.file.read_text("utf-8"))
        self.runs = data["runs"]
        # Nie rot, auch bei einem Fehler
        assert result.returncode == 0, result.stdout + result.stderr
        return data["started"], result.stdout


@needs_git
def test_ci_starts_after_commit(tmp_path):
    ci = CiStart(tmp_path)
    assert ci.run(TEXTE)[0] == ["ci.yml"]
    assert "ci.yml auf main gestartet" in ci.origin.summary
    ci.runs = []
    assert ci.run()[0] == ["ci.yml"]
    ci.runs = []
    assert ci.run(pages="true")[0] == ["ci.yml", "ci-web.yml"]


@needs_git
def test_ci_start_failure_is_only_a_warning(tmp_path):
    ci = CiStart(tmp_path)
    started, out = ci.run(pages="true", fail_dispatch=["ci.yml"])
    # Der zweite Workflow startet trotzdem
    assert started == ["ci-web.yml"]
    assert "::warning title=CI nicht gestartet::ci.yml" in out
    assert "::error" not in out
    assert "ci.yml auf main nicht gestartet" in ci.origin.summary


@needs_git
def test_ci_starts_once_per_state_of_main(tmp_path):
    ci = CiStart(tmp_path)
    assert ci.run(TEXTE)[0] == ["ci.yml"]
    # Zweiter Lauf zum selben Stand: nichts Neues zu prüfen
    started, out = ci.run(TEXTE)
    assert started == [] and "nicht noch einmal gestartet" in out
    # main bewegt sich: der jüngste Stand wird geprüft
    ci.origin.commit({A: "a: 2\n"})
    assert ci.run(TEXTE)[0] == ["ci.yml"]
    assert ci.runs[-1]["head_sha"] == ci.main


@needs_git
@pytest.mark.parametrize(
    ("event", "status", "conclusion", "starts"),
    [
        ("push", "in_progress", None, False),
        ("push", "completed", "success", False),
        ("push", "completed", "failure", False),
        ("push", "completed", "cancelled", True),
        ("pull_request", "completed", "success", True),
    ],
)
def test_ci_start_counts_only_real_runs_on_main(tmp_path, event, status, conclusion, starts):
    ci = CiStart(tmp_path)
    run = {"event": event, "status": status, "conclusion": conclusion}
    ci.runs = [{"workflow": "ci.yml", "head_sha": ci.main, **run}]
    assert bool(ci.run(TEXTE)[0]) is starts


@needs_git
def test_ci_starts_when_runs_are_unreadable(tmp_path):
    assert CiStart(tmp_path).run(TEXTE, fail_api=True)[0] == ["ci.yml"]


def test_ci_can_be_started_and_keeps_the_newest_state():
    for name in ("ci", "ci-web"):
        text = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text("utf-8")
        wf = yaml.safe_load(text)
        assert "workflow_dispatch" in wf[True], name  # YAML 1.1 liest «on» als True
        # Eine Gruppe für Pushes und Starts auf main: einer läuft fertig, der neuste wartet
        group = wf["concurrency"]
        assert group["group"] == f"{name}-${{{{ github.event.pull_request.number || github.ref }}}}"
        assert group["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"
        assert wf["permissions"] == {"contents": "read"}
    # Kein Workflow reagiert auf den Abschluss der CI
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        on = yaml.safe_load(path.read_text("utf-8"))[True]
        after = (on.get("workflow_run") or {}) if isinstance(on, dict) else {}
        assert not {"CI", "CI Web"} & set(after.get("workflows", [])), path.name
    # Nur nach einem erfolgreichen Push, auch wenn ein Schritt danach scheitert
    ci = step("uebernehmen", "CI auf main starten")
    assert ci["if"] == "${{ !cancelled() && steps.commit.outcome == 'success' }}"
    assert ci["env"]["PAGES"] == "${{ steps.commit.outputs.pages }}"
