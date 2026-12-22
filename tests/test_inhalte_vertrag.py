"""Vertragstest «Inhalte» (Konzept M4): Editor, Redaktionszugang und inhalte.yml passen zusammen.

Am 16.12.2026 scheiterte «Inhalte» dreimal mit «Entwurf: unbekannte Angabe created»: Der Zugang
lieferte ein Feld, das die Prüfung nicht kannte. Hier läuft jeder Entwurf durch echten Code:

1. Editor: tests/inhalte_editor.mjs baut den Rumpf von POST api/publish mit web/src/editor
   (model.ts, kiModel.ts auf Daten von `monitor texts dashboard`, draft.ts).
2. Zugang: deploy/redaktion/index.php im PHP-Server nimmt ihn an, legt ihn ab und startet
   (nachgebaut) GitHub; GET api/entwurf/<id> liefert ihn wie dem Workflow.
3. Workflow: die run-Skripte des Jobs «pruefen» aus .github/workflows/inhalte.yml, unverändert in
   einer Kopie des Repos. Ohne Netz: Den Schritt «Rohdaten der KI-Texte laden» ersetzen die
   Testdaten in data/raw; von «Prüfen wie die CI» läuft `npm run check-content`, npm test und
   Build prüft CI Web am selben Stand. `uv` ist ein Stellvertreter für die laufende Umgebung.

Kommt im Editor oder im Zugang ein Feld dazu oder fällt eins weg, wird der Test rot: der Zugang
oder die Prüfung lehnt ab, der Zugang reicht nicht alles unverändert weiter, oder der Editor
erzeugt nicht mehr genau die Felder in FORMS. Ohne node, php, jq, curl oder git übersprungen,
in der CI (Variable CI) nie.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest
import yaml

from pipeline.texts import dashboard, store
from tests.test_redaktion import Client, FakeGitHub, set_up, site  # noqa: F401
from tests.test_texts_apply_draft import stored  # noqa: F401
from tests.test_texts_dashboard import NOW, export  # noqa: F401
from tests.test_texts_rewrite import SETTINGS
from tests.test_texts_run import api, raw  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "inhalte.yml"
TOOLS = {t: shutil.which(t) for t in ("node", "npm", "php", "jq", "curl", "git")}
MISSING = [t for t, path in TOOLS.items() if path is None]
pytestmark = pytest.mark.skipif(
    bool(MISSING) and not os.environ.get("CI"), reason=f"fehlt: {', '.join(MISSING)}"
)

# Felder, die der Editor erzeugt (Ebene -> Feldnamen pro Form). Ändert sich der Editor, hier und
# in deploy/redaktion/lib.php (validate_draft), web/scripts/apply-draft.mjs und
# pipeline/texts/review.py (parse) nachführen.
FORMS = {
    "draft": [{"files", "base"}, {"businesses"}],
    "business": [
        {"base", "actions", "edits"},
        {"base", "actions", "edits", "translate"},
    ],  # translate seit texts.yaml 0.19.4
    "action": [
        {"kind", "action"},
        {"kind", "action", "languages"},
        {"kind", "action", "languages", "override"},
    ],
    "edit": [{"kind", "lang", "sentence", "text", "facts"}, {"kind", "lang", "sentence", "delete"}],
}
ACTIONS = {"approve", "reject", "reset"}

# Schritte von «pruefen», die hier nicht laufen (alle anderen mit run müssen laufen): Sie
# brauchen das Netz. Rohdaten: Testdaten liegen schon in data/raw; npm ci: nur für npm test und
# Build, die CI Web prüft
NETWORK = {"Rohdaten der KI-Texte laden", "npm ci"}
CI_STEP = "Prüfen wie die CI (Inhalte, Tests, Build)"  # nur die Inhaltsprüfung, Rest in CI Web

B1, B2 = 20260001, 20260002
NEW_DE = "Der Bundesrat will das Testgesetz in einem Punkt ändern."
NEW_FR = "Le Conseil fédéral veut changer la loi sur les tests."


@pytest.fixture
def tools():
    assert not MISSING, f"Für den Vertragstest fehlt: {', '.join(MISSING)}"
    return TOOLS


# ---------------------------------------------------------------- Editor


def editor(order: dict, tmp_path: Path) -> dict:
    """Rümpfe von POST api/publish aus dem Code des Editors."""
    file = tmp_path / "auftrag.json"
    file.write_text(json.dumps(order), encoding="utf-8")
    result = subprocess.run(
        [
            TOOLS["node"],
            "--experimental-strip-types",
            "--no-warnings",
            str(ROOT / "tests" / "inhalte_editor.mjs"),
            str(file),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def forms(body: dict) -> dict[str, set[frozenset]]:
    """Formen (Feldnamen) eines Rumpfs pro Ebene, wie FORMS."""
    out: dict[str, set[frozenset]] = {k: set() for k in FORMS}
    out["draft"].add(frozenset(body))
    for item in (body.get("businesses") or {}).values():
        out["business"].add(frozenset(item))
        out["action"] |= {frozenset(a) for a in item["actions"]}
        out["edit"] |= {frozenset(e) for e in item["edits"]}
    return out


# ---------------------------------------------------------------- Zugang


def logged_in(base: str, data: Path) -> Client:
    c, _, _ = set_up(base, data)
    return c


def publish(c: Client, body: dict) -> tuple[str, dict]:
    """Entwurf über den Zugang einreichen. Gibt die Nummer aus dem Start von inhalte.yml und den
    Entwurf zurück, wie GET api/entwurf/<id> ihn dem Workflow liefert."""
    session = json.loads(c.request("/redaktion/api/session")[2])
    status, _, text = c.request(
        "/redaktion/api/publish",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "X-CSRF-Token": session["csrf"]},
    )
    assert status == 200, text
    dispatch = FakeGitHub.dispatches[-1]
    assert dispatch["workflow"] == "inhalte.yml" and dispatch["ref"] == "main"
    draft_id = dispatch["inputs"]["entwurf"]
    with urllib.request.urlopen(f"{c.base}/redaktion/api/entwurf/{draft_id}") as res:
        assert res.status == 200
        return draft_id, json.loads(res.read())


# ---------------------------------------------------------------- Workflow


def workflow_env() -> dict[str, str]:
    """env auf Ebene des Workflows (z. B. MAX_TRANSLATE), gilt für jeden Schritt."""
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in (wf.get("env") or {}).items()}


def pruefen_steps() -> list[dict]:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"]["pruefen"]["steps"]


EXPR = re.compile(r"\$\{\{\s*([^}]+?)\s*\}\}")
CONDITION = re.compile(r"steps\.(\w+)\.outputs\.(\w+) (==|!=) '([^']*)'")


def value(expr: str, context: dict, outputs: dict) -> str:
    m = re.fullmatch(r"steps\.(\w+)\.outputs\.(\w+)", expr)
    if m:
        return outputs.get(m.group(1), {}).get(m.group(2), "")
    assert expr in context, f"Ausdruck {expr!r} in inhalte.yml: im Vertragstest ergänzen"
    return context[expr]


def runs(condition: str | None, outputs: dict) -> bool:
    if condition is None:
        return True
    if condition == "github.ref == 'refs/heads/main'":
        return True
    m = CONDITION.fullmatch(condition.strip())
    assert m, f"Bedingung {condition!r} in inhalte.yml: im Vertragstest ergänzen"
    got = outputs.get(m.group(1), {}).get(m.group(2), "")
    return (got == m.group(4)) == (m.group(3) == "==")


@pytest.fixture
def checkout(tmp_path, stored):  # noqa: F811
    """Kopie des Repos, soweit der Job «pruefen» sie liest, mit den Testdaten als
    content/businesses/ und data/raw/, als Git-Stand (für «Nur erlaubte Dateien»)."""
    tree = tmp_path / "checkout"
    skip_names = ("__pycache__", "node_modules", "redaktion")
    skip = shutil.ignore_patterns("__pycache__", "node_modules")
    for d in ("pipeline", "checks", "config", "web/src/content"):
        shutil.copytree(ROOT / d, tree / d, ignore=skip)
    # deploy/ ohne den Redaktionszugang: textbefunde (M1) läuft mit python3 ohne uv
    shutil.copytree(ROOT / "deploy", tree / "deploy", ignore=shutil.ignore_patterns(*skip_names))
    for f in (
        "deploy/redaktion/ki-vertrag.json",  # liest apply-draft.mjs
        "pyproject.toml",
        ".gitignore",
        "tests/test_texts_content.py",
        "web/package.json",
        "web/scripts/apply-draft.mjs",
        "web/scripts/check-content.mjs",
    ):
        (tree / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, tree / f)
    shutil.copytree(stored["content"], tree / "content" / "businesses")
    shutil.copytree(stored["raw"][0].parents[3], tree / "data" / "raw")
    # Echte Snapshots haben session.json (checks texts erkennt sie daran); die Testdaten der
    # KI-Texte brauchen sie sonst nicht.
    for folder in (tree / "data" / "raw").glob("parl_ws/*/session_*/*/"):
        (folder / "session.json").write_text("{}", encoding="utf-8")
    git = [TOOLS["git"], "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "Stand"]):
        subprocess.run([*git, *args], cwd=tree, check=True)
    # uv: Stellvertreter, der die laufende Umgebung nimmt (uv sync ist hier schon geschehen)
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "uv").write_text(
        '#!/bin/sh\ncase "$1" in\n  sync) exit 0 ;;\n  run) shift; exec "$@" ;;\nesac\nexit 2\n',
        encoding="utf-8",
    )
    (shim / "uv").chmod(0o755)
    path = os.pathsep.join([str(shim), str(Path(sys.executable).parent), os.environ["PATH"]])
    return {"tree": tree, "path": path, "tmp": tmp_path}


def run_pruefen(checkout: dict, base: str, draft_id: str) -> dict:
    """Job «pruefen» mit den run-Skripten aus inhalte.yml. Gibt Ausgaben der Schritte, die
    Zusammenfassung, die gelaufenen Schritte und den Ordner RUNNER_TEMP zurück."""
    tree, temp = checkout["tree"], checkout["tmp"] / f"runner-{draft_id[:8]}"
    temp.mkdir()
    summary = temp / "summary.md"
    context = {
        "inputs.entwurf": draft_id,
        "vars.SITE_URL": base,
        "vars.SITE_URL != ''": "true",  # Vorabprobe (M4)
        "github.token": "kein-token",
        "github.repository": "test/politmap",
    }
    outputs: dict[str, dict[str, str]] = {}
    ran: list[str] = []
    for i, step in enumerate(pruefen_steps()):
        if "run" not in step:
            assert "uses" in step
            continue
        name = step_name(step)
        if name in NETWORK or not runs(step.get("if"), outputs):
            continue
        script = step["run"]
        if name == CI_STEP:
            # npm test und Build prüft CI Web am selben Stand (brauchen npm ci)
            assert script.splitlines() == ["npm run check-content", "npm test", "npm run build"]
            script = "npm run check-content\n"
        out = temp / f"output-{i}"
        out.touch()
        env = {
            "PATH": checkout["path"],
            "HOME": os.environ.get("HOME", str(temp)),
            "RUNNER_TEMP": str(temp),
            "GITHUB_OUTPUT": str(out),
            "GITHUB_STEP_SUMMARY": str(summary),
            "CI": "true",
            **workflow_env(),
        }
        for key, raw_value in (step.get("env") or {}).items():
            env[key] = EXPR.sub(lambda m: value(m.group(1), context, outputs), str(raw_value))
        assert "${{" not in script, f"Ausdruck im Skript von «{name}»: über env übergeben"
        cwd = tree / step.get("working-directory", ".")
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"Schritt «{name}»:\n{result.stdout}\n{result.stderr}"
        ran.append(name)
        if "id" in step:
            pairs = [line.split("=", 1) for line in out.read_text().splitlines() if "=" in line]
            outputs[step["id"]] = dict(pairs)
    return {
        "outputs": outputs,
        "summary": summary.read_text(encoding="utf-8") if summary.exists() else "",
        "ran": ran,
        "temp": temp,
    }


def step_name(step: dict) -> str:
    """Name des Schritts, ohne Namen die erste Zeile des Skripts (z. B. «npm ci»)."""
    return step.get("name") or step["run"].splitlines()[0]


def run_steps() -> set[str]:
    return {step_name(s) for s in pruefen_steps() if "run" in s}


def passed_through(body: dict, fetched: dict) -> None:
    """Der Zugang reicht den Entwurf unverändert weiter, dazu nur created (Sekunden)."""
    assert isinstance(fetched.pop("created"), int)
    expected = {"files": body.get("files", {}), "base": body.get("base", {})}
    if "businesses" in body:
        expected["businesses"] = body["businesses"]
    assert fetched == expected


# ---------------------------------------------------------------- Tests


def test_page_pages_match_redaktion():
    """Seiten, die der Zugang annimmt (PAGES in lib.php), sind genau die Seiten im Schema, die
    der Editor lädt und apply-draft.mjs schreibt."""
    if TOOLS["php"] is None:
        pytest.fail("php fehlt")
    lib = ROOT / "deploy" / "redaktion" / "lib.php"
    code = f"require {json.dumps(str(lib))}; echo json_encode(PAGES);"
    result = subprocess.run([TOOLS["php"], "-r", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    schema = json.loads((ROOT / "web" / "src" / "content" / "schema.json").read_text("utf-8"))
    assert sorted(json.loads(result.stdout)) == sorted(schema["pages"])


def test_page_texts_from_editor_pass_inhalte(tools, site, checkout, tmp_path):  # noqa: F811
    base, data = site
    c = logged_in(base, data)
    about = json.loads((ROOT / "web/src/content/seiten/about.json").read_text("utf-8"))
    title = about["title"]
    first = about["principles"]["items"][0]["id"]
    body = editor(
        {
            "pages": [
                {
                    "op": "setText",
                    "page": "about",
                    "path": "title",
                    "lang": "de",
                    "text": f"{title['de']} neu",
                },
                {
                    "op": "setText",
                    "page": "about",
                    "path": "title",
                    "lang": "fr",
                    "text": f"{title['fr']} nouveau",
                },
                {
                    "op": "setText",
                    "page": "about",
                    "path": "title",
                    "lang": "it",
                    "text": f"{title['it']} nuovo",
                },
                {
                    "op": "moveItem",
                    "page": "about",
                    "list": "principles.items",
                    "id": first,
                    "by": 1,
                },
            ]
        },
        tmp_path,
    )["pages"]
    assert set(body["files"]) == {"about"} and set(body["base"]) == {"about"}
    assert {k: v for k, v in forms(body).items() if v} == {"draft": {frozenset(FORMS["draft"][0])}}

    draft_id, fetched = publish(c, body)
    passed_through(body, dict(fetched))

    result = run_pruefen(checkout, base, draft_id)
    ai_only = {"KI-Texte übernehmen und prüfen", "KI-Texte mit checks prüfen"}
    assert set(result["ran"]) == run_steps() - NETWORK - ai_only, (
        "neuer Schritt in inhalte.yml: im Vertragstest einordnen"
    )
    assert result["outputs"]["apply"]["ids"] == ""
    assert result["outputs"]["patch"] == {"changed": "true", "pages": "true"}
    written = (checkout["tree"] / "web/src/content/seiten/about.json").read_text("utf-8")
    assert written == json.dumps(body["files"]["about"], indent=2, ensure_ascii=False) + "\n"
    assert (
        "| title.de |" in result["summary"]
        and "principles.items (Reihenfolge)" in (result["summary"])
    )
    patch = (result["temp"] / "inhalte.patch").read_text("utf-8")
    assert "web/src/content/seiten/about.json" in patch and "content/businesses" not in patch


def test_ai_texts_from_dashboard_pass_inhalte(tools, site, checkout, stored, export, tmp_path):  # noqa: F811
    """Alle Formen aus dem Dashboard KI-Texte: freigeben mit und ohne Übersteuern, ablehnen,
    Eingriff aufheben, Satz bearbeiten und löschen, zwei Geschäfte in einem Entwurf."""
    base, data = site
    c = logged_in(base, data)
    board = dashboard.build(
        SETTINGS,
        export,
        raw=stored["raw"][0].parents[3],
        content=stored["content"],
        commit="abc1234",
        now=NOW,
    )
    board_file = tmp_path / "ki-texte.json"
    dashboard.write(board, board_file)
    steps = [
        # Satz ohne Beleg: harter Befund sentence_without_fact, direkt übersteuert
        {
            "op": "setEdit",
            "id": B1,
            "edit": {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW_DE, "facts": []},
        },
        {
            "op": "setEditOverride",
            "id": B1,
            "kind": "summary",
            "lang": "de",
            "checks": ["sentence_without_fact"],
            "on": True,
        },
        {
            "op": "setAction",
            "id": B1,
            "action": {
                "kind": "summary",
                "action": "approve",
                "languages": ["de", "fr", "it"],
                "override": {"de": ["sentence_without_fact"]},
            },
        },
        {"op": "setAction", "id": B1, "action": {"kind": "teaser", "action": "reject"}},
        {
            "op": "setEdit",
            "id": B1,
            "edit": {"kind": "summaryEasy", "lang": "it", "sentence": 2, "delete": True},
        },
        {"op": "setAction", "id": B2, "action": {"kind": "teaser", "action": "reset"}},
        {
            "op": "setEdit",
            "id": B2,
            "edit": {
                "kind": "summaryEasy",
                "lang": "fr",
                "sentence": 1,
                "text": NEW_FR,
                "facts": ["f1"],
            },
        },
        {
            "op": "setAction",
            "id": B2,
            "action": {"kind": "summary", "action": "approve", "languages": ["fr"]},
        },
    ]
    body = editor({"dashboard": str(board_file), "businesses": steps}, tmp_path)["businesses"]
    assert sorted(body["businesses"]) == [str(B1), str(B2)]
    got = forms(body)
    assert got["draft"] == {frozenset(FORMS["draft"][1])}
    for level in ("business", "action", "edit"):
        assert got[level] == {frozenset(f) for f in FORMS[level]}, level
    used = {a["action"] for item in body["businesses"].values() for a in item["actions"]}
    assert used == ACTIONS

    draft_id, fetched = publish(c, body)
    passed_through(body, dict(fetched))

    before = {bid: store.load(bid, checkout["tree"] / "content" / "businesses") for bid in (B1, B2)}
    result = run_pruefen(checkout, base, draft_id)
    assert set(result["ran"]) == run_steps() - NETWORK - {CI_STEP}, (
        "neuer Schritt in inhalte.yml: im Vertragstest einordnen"
    )
    assert result["outputs"]["apply"]["ids"] == f"{B1} {B2}"
    assert result["outputs"]["patch"] == {"changed": "true"}
    assert (result["temp"] / "ids.txt").read_text() == f"{B1}\n{B2}\n"
    assert "## KI-Texte" in result["summary"] and "sentence_without_fact" in result["summary"]
    assert NEW_DE not in result["summary"]  # nie Satztext

    after = {bid: store.load(bid, checkout["tree"] / "content" / "businesses") for bid in (B1, B2)}
    kinds = after[B1]["review"]["kinds"]
    assert kinds["summary"]["status"] == "approved" and kinds["summary"]["edited"] == ["de"]
    assert kinds["teaser"]["status"] == "rejected"
    assert after[B1]["texts"]["de"]["summary"][0]["text"] == NEW_DE
    assert len(after[B1]["texts"]["it"]["summaryEasy"]) == (
        len(before[B1]["texts"]["it"]["summaryEasy"]) - 1
    )
    # Von Hand geänderter Text trägt die Herkunft hand (docs/texte.md «Herkunft eines Satzes»)
    assert after[B2]["texts"]["fr"]["summaryEasy"][0] == {
        "text": NEW_FR,
        "facts": ["f1"],
        "hand": True,
    }
    assert after[B1]["texts"]["de"]["summary"][0].get("hand") is True
    assert after[B2]["review"]["kinds"]["summary"]["languages"] == ["fr"]
