"""Redaktionszugang (deploy/redaktion/): Einrichtung, Anmeldung mit App-Code, Veröffentlichen.

Startet index.php im eingebauten PHP-Server und eine nachgebaute GitHub-API. Ohne PHP
übersprungen. Die Bausteine (RFC 6238 usw.) prüft tests/redaktion_test.php.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
PHP = shutil.which("php")
pytestmark = pytest.mark.skipif(PHP is None, reason="PHP fehlt")


def test_lib():
    result = subprocess.run(
        [PHP, str(ROOT / "tests" / "redaktion_test.php")], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_hard_checks_as_config():
    """Die harten Regeln, die der Zugang beim Übersteuern annimmt (HARD_CHECKS in lib.php), sind
    genau review.hard_checks ohne review.not_overridable aus config/texts.yaml, in derselben
    Folge; NOT_OVERRIDABLE ist genau review.not_overridable (Zugang lehnt sie ab)."""
    lib = ROOT / "deploy" / "redaktion" / "lib.php"
    code = f"require {json.dumps(str(lib))}; echo json_encode([HARD_CHECKS, NOT_OVERRIDABLE]);"
    result = subprocess.run([PHP, "-r", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    config = yaml.safe_load((ROOT / "config" / "texts.yaml").read_text(encoding="utf-8"))
    review = config["review"]
    never = review["not_overridable"]
    overridable, not_overridable = json.loads(result.stdout)
    assert overridable == [c for c in review["hard_checks"] if c not in never]
    assert not_overridable == never
    assert set(never) <= set(review["hard_checks"])


def test_new_facts_as_config():
    """Neue Belege im Entwurf (lib.php): Zitatlänge wie facts.quote_max_chars, Felder wie
    source.fields plus title (die Schlüssel von source.field_labels)."""
    lib = ROOT / "deploy" / "redaktion" / "lib.php"
    code = f"require {json.dumps(str(lib))}; echo json_encode([MAX_QUOTE_CHARS, SOURCE_FIELDS]);"
    result = subprocess.run([PHP, "-r", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    config = yaml.safe_load((ROOT / "config" / "texts.yaml").read_text(encoding="utf-8"))
    max_quote, fields = json.loads(result.stdout)
    assert max_quote == config["facts"]["quote_max_chars"]
    assert fields == ["title", *config["source"]["fields"]]
    assert sorted(fields) == sorted(config["source"]["field_labels"])


def totp(secret: str, at: float | None = None) -> str:
    key = base64.b32decode(secret.replace(" ", ""))
    step = int((at or time.time()) // 30)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


WORKFLOWS = (
    "inhalte.yml",
    "texte.yml",
    "zeitplan.yml",
    "deploy.yml",
    "pruefen.yml",
    "nachkontrolle.yml",
    "audit.yml",
)
WORKFLOW = re.compile(r"/actions/workflows/([a-z]+\.yml)(/runs|/dispatches)?(\?.*)?$")
RUN = re.compile(r"/actions/runs/(\d+)(/jobs|/rerun-failed-jobs)?(\?.*)?$")


class FakeGitHub(BaseHTTPRequestHandler):
    dispatches: list[dict] = []  # Rumpf plus «workflow»
    runs: dict[str, list[dict]] = {}  # Läufe pro Workflow
    # Seite Status: alle Läufe (api/actions/runs), Jobs pro Lauf, Issues, Artefakte, Referenzfälle
    all_runs: list[dict] = []
    jobs: dict[int, list[dict]] = {}
    issues: list[dict] = []
    artifacts: list[dict] = []
    cases = ""
    stoerungen = ""  # Inhalt von config/stoerungen.yaml
    timelines: dict[int, list[dict]] = {}  # Verlauf pro Issue
    broken: set[str] = set()  # Teile, die mit 500 antworten («issues», «artifacts» …)
    run_id: int | None = None  # ID des gestarteten Laufs (return_run_details); None: Antwort 204
    reruns: list[int] = []
    gets: list[str] = []  # alle GET-Pfade (Zwischenspeicher)
    # Artefakte als Zip (Seite Status, Metanet): Kennung -> Bytes; die API leitet auf /blob/ um
    zips: dict[int, bytes] = {}
    blob_auth: list[str | None] = []  # Authorization beim Speicher (soll fehlen)
    token = "gut"

    def log_message(self, *args):
        pass

    def _ok_token(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {self.token}"

    def _workflow(self) -> tuple[str | None, str | None]:
        m = WORKFLOW.search(self.path)
        return (m.group(1), m.group(2) or "") if m and m.group(1) in WORKFLOWS else (None, None)

    def _send(self, status: int, body: bytes = b""):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        FakeGitHub.gets.append(self.path)
        if m := re.fullmatch(r"/blob/(\d+)", self.path):
            FakeGitHub.blob_auth.append(self.headers.get("Authorization"))
            data = FakeGitHub.zips.get(int(m.group(1)))
            self.send_response(200 if data else 404)
            self.send_header("Content-Type", "application/zip")
            self.end_headers()
            self.wfile.write(data or b"")
            return
        if not self._ok_token():
            self.send_response(401)
            self.end_headers()
            return
        workflow, rest = self._workflow()
        path = urllib.parse.urlsplit(self.path).path
        run = RUN.search(path)
        part = next((p for p in FakeGitHub.broken if f"/{p}" in path), None)
        if part:
            self._send(500)
            return
        if workflow and rest == "":
            body = b'{"state":"active"}'
        elif workflow and rest == "/runs":
            body = json.dumps({"workflow_runs": FakeGitHub.runs.get(workflow, [])}).encode()
        elif path.endswith("/actions/runs"):
            body = json.dumps({"workflow_runs": FakeGitHub.all_runs}).encode()
        elif run and run.group(2) == "/jobs":
            body = json.dumps({"jobs": FakeGitHub.jobs.get(int(run.group(1)), [])}).encode()
        elif run and not run.group(2):
            found = [
                r
                for r in [*FakeGitHub.all_runs, *sum(FakeGitHub.runs.values(), [])]
                if r.get("id") == int(run.group(1))
            ]
            if not found:
                self._send(404, b"{}")
                return
            body = json.dumps(found[0]).encode()
        elif path.endswith("/issues"):
            body = json.dumps(FakeGitHub.issues).encode()
        elif m := re.search(r"/issues/(\d+)/timeline$", path):
            body = json.dumps(FakeGitHub.timelines.get(int(m.group(1)), [])).encode()
        elif path.endswith("/actions/artifacts"):
            body = json.dumps({"artifacts": FakeGitHub.artifacts}).encode()
        elif m := re.search(r"/actions/artifacts/(\d+)/zip$", path):
            self.send_response(302)
            port = self.server.server_address[1]
            self.send_header("Location", f"http://127.0.0.1:{port}/blob/{m.group(1)}")
            self.end_headers()
            return
        elif path.endswith(
            ("/contents/checks/reference/cases.yaml", "/contents/config/stoerungen.yaml")
        ):
            text = FakeGitHub.cases if path.endswith("cases.yaml") else FakeGitHub.stoerungen
            content = base64.b64encode(text.encode()).decode()
            body = json.dumps(
                {"content": "\n".join(content[i : i + 60] for i in range(0, len(content), 60))}
            ).encode()
        else:
            self.send_response(404)
            self.end_headers()
            return
        self._send(200, body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        workflow, rest = self._workflow()
        run = RUN.search(self.path)
        if self._ok_token() and run and run.group(2) == "/rerun-failed-jobs":
            FakeGitHub.reruns.append(int(run.group(1)))
            self._send(201, b"{}")
            return
        if not self._ok_token() or rest != "/dispatches":
            self.send_response(401)
            self.end_headers()
            return
        FakeGitHub.dispatches.append({"workflow": workflow, **body})
        if FakeGitHub.run_id and body.get("return_run_details"):
            self._send(200, json.dumps({"workflow_run_id": FakeGitHub.run_id}).encode())
            return
        self.send_response(204)
        self.end_headers()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_php(web: Path, env: dict) -> tuple[subprocess.Popen, int]:
    """PHP-Server auf einem freien Port. Zwischen free_port und dem Start kann ein anderer
    Prozess (pytest -n) den Port nehmen: Dann beendet sich PHP, und es geht mit einem neuen
    Port weiter. Bereit ist er erst, wenn PHP selbst den Start meldet, sonst antwortete
    vielleicht der Server eines anderen Tests."""
    log = web.parent / "php.log"
    for _ in range(5):
        port = free_port()
        with log.open("wb") as out:
            server = subprocess.Popen(
                [PHP, "-S", f"127.0.0.1:{port}", "-t", str(web), web / "redaktion" / "index.php"],
                env=env,
                stdout=out,
                stderr=out,
            )
        end = time.monotonic() + 30
        while server.poll() is None and time.monotonic() < end:
            if b") started" in log.read_bytes():
                return server, port
            time.sleep(0.05)
        server.kill()
        server.wait()
    pytest.fail(f"PHP-Server startet nicht: {log.read_text('utf-8', 'replace')[-500:]}")


@pytest.fixture
def site(tmp_path):
    github = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=github.serve_forever, daemon=True).start()
    FakeGitHub.dispatches, FakeGitHub.run_id = [], None
    FakeGitHub.runs = {}
    FakeGitHub.all_runs, FakeGitHub.jobs, FakeGitHub.issues, FakeGitHub.artifacts = [], {}, [], []
    FakeGitHub.cases, FakeGitHub.broken, FakeGitHub.reruns, FakeGitHub.gets = "", set(), [], []
    FakeGitHub.stoerungen, FakeGitHub.timelines = "", {}
    FakeGitHub.zips, FakeGitHub.blob_auth = {}, []
    web = tmp_path / "httpdocs"
    shutil.copytree(ROOT / "deploy" / "redaktion", web / "redaktion")
    (web / "redaktion" / "editor.html").write_text("<!doctype html><title>Editor</title>", "utf-8")
    data = tmp_path / "redaktion-daten"
    data.mkdir()
    env = {
        **os.environ,
        "REDAKTION_TEST": "1",
        "REDAKTION_DATEN": str(data),
        "REDAKTION_GITHUB_API": f"http://127.0.0.1:{github.server_port}",
    }
    server, port = start_php(web, env)
    base = f"http://127.0.0.1:{port}"
    yield base, data
    server.terminate()
    server.wait()
    github.shutdown()


class Client:
    def __init__(self, base: str):
        self.base = base
        self.jar = CookieJar()

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None

        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar), NoRedirect
        )

    def request(self, path, data=None, headers=None, method=None):
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
        req = urllib.request.Request(
            self.base + path, data=body, headers=headers or {}, method=method
        )
        try:
            with self.opener.open(req) as res:
                return res.status, dict(res.headers), res.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode()

    def csrf(self, path="/redaktion/"):
        _, _, html = self.request(path)
        return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def set_up(base: str, data: Path) -> tuple[Client, str]:
    (data / "einrichtung.txt").write_text("einrichtungscode-123\n", "utf-8")
    c = Client(base)
    csrf = c.csrf()
    form = {
        "csrf": csrf,
        "step": "1",
        "code": "einrichtungscode-123",
        "password": "ein langes passwort",
        "password2": "ein langes passwort",
        "token": "gut",
    }
    assert c.request("/redaktion/einrichten", form)[0] == 303
    _, _, html = c.request("/redaktion/")
    secret = re.search(r'class="secret">([A-Z2-7 ]+)<', html).group(1)
    status, _, html = c.request(
        "/redaktion/einrichten", {"csrf": csrf, "step": "2", "totp": totp(secret)}
    )
    assert status == 200 and "Notfallcodes" in html, html
    codes = re.findall(r"<code>([a-z2-9]{5}-[a-z2-9]{5})</code>", html)
    return c, secret, codes


def test_setup_needs_folder_and_code(site, tmp_path):
    base, data = site
    c = Client(base)
    status, headers, html = c.request("/redaktion/de/")
    assert status == 200 and "einrichtung.txt" in html
    assert headers["X-Robots-Tag"] == "noindex, nofollow"
    (data / "einrichtung.txt").write_text("einrichtungscode-123", "utf-8")
    csrf = c.csrf()
    form = {
        "csrf": csrf,
        "step": "1",
        "code": "falsch-falsch-falsch",
        "password": "ein langes passwort",
        "password2": "ein langes passwort",
        "token": "gut",
    }
    c.request("/redaktion/einrichten", form)
    assert "stimmt nicht mit einrichtung.txt" in c.request("/redaktion/")[2]
    form |= {"code": "einrichtungscode-123", "token": "schlecht"}
    c.request("/redaktion/einrichten", form)
    assert "lehnt das Token ab" in c.request("/redaktion/")[2]
    assert not (data / "zustand.json").exists()


def test_full_flow(site):
    base, data = site
    c, secret, codes = set_up(base, data)
    assert len(codes) == 8
    assert not (data / "einrichtung.txt").exists()
    state = json.loads((data / "zustand.json").read_text())
    assert state["password"].startswith("$") and "ein langes" not in json.dumps(state)
    assert (data / "github-token").stat().st_mode & 0o077 == 0
    assert (data / "zustand.json").stat().st_mode & 0o077 == 0

    # Angemeldet: Editor und Sitzung
    status, _, html = c.request("/redaktion/de/about/")
    assert status == 200 and "<title>Editor</title>" in html
    status, _, body = c.request("/redaktion/api/session")
    session = json.loads(body)
    assert session["mode"] == "server" and len(session["csrf"]) == 64

    # Veröffentlichen ohne CSRF-Token oder mit fremder Seite: abgelehnt
    files = {
        "files": {"about": {"title": {"de": "Über uns", "fr": "À propos", "it": "Chi siamo"}}},
        "base": {"about": "a" * 64},
    }
    payload = json.dumps(files).encode()
    jh = {"Content-Type": "application/json"}
    assert c.request("/redaktion/api/publish", payload, jh)[0] == 403
    bad = json.dumps({"files": {"../../zustand": {}}}).encode()
    assert (
        c.request("/redaktion/api/publish", bad, jh | {"X-CSRF-Token": session["csrf"]})[0] == 400
    )
    assert (
        c.request(
            "/redaktion/api/publish",
            payload,
            jh | {"X-CSRF-Token": session["csrf"], "Origin": "https://evil.example"},
        )[0]
        == 403
    )
    assert FakeGitHub.dispatches == []

    status, _, body = c.request(
        "/redaktion/api/publish", payload, jh | {"X-CSRF-Token": session["csrf"]}
    )
    assert status == 200, body
    assert len(FakeGitHub.dispatches) == 1
    dispatch = FakeGitHub.dispatches[0]
    assert dispatch["ref"] == "main"
    draft_id = dispatch["inputs"]["entwurf"]
    assert re.fullmatch(r"[0-9a-f]{32}", draft_id)
    # GitHub nennt den Lauf nicht (204): ohne ID; mit 200 kommt sie zum Editor
    assert json.loads(body)["run"] is None
    FakeGitHub.run_id = 4711
    status, _, body = c.request(
        "/redaktion/api/publish", payload, jh | {"X-CSRF-Token": session["csrf"]}
    )
    assert status == 200 and json.loads(body)["run"] == 4711
    FakeGitHub.run_id = None

    # Abruf durch den Workflow: ohne Anmeldung, nur mit der Nummer
    status, _, body = Client(base).request(f"/redaktion/api/entwurf/{draft_id}")
    assert status == 200 and json.loads(body)["files"] == files["files"]
    assert json.loads(body)["base"] == files["base"]
    assert Client(base).request("/redaktion/api/entwurf/" + "0" * 32)[0] == 404
    assert Client(base).request("/redaktion/api/entwurf/..%2Fzustand")[0] == 404

    # Konto-Seite und Abmelden
    status, _, html = c.request("/redaktion/konto")
    assert status == 200 and "Noch 8 gültig" in html
    assert c.request("/redaktion/abmelden", {"csrf": c.csrf("/redaktion/konto")})[0] == 303
    assert c.request("/redaktion/api/session")[0] == 401
    assert "Anmelden" in c.request("/redaktion/de/")[2]


def api(c: Client, session: dict, path: str, body: dict | None = None, csrf: bool = True):
    headers = {"Content-Type": "application/json"}
    if csrf:
        headers["X-CSRF-Token"] = session["csrf"]
    data = None if body is None else json.dumps(body).encode()
    status, _, text = c.request(path, data, headers if body is not None else None)
    return status, json.loads(text) if text.startswith("{") else text


def test_ki_dashboard(site):
    base, data = site
    web = data.parent / "httpdocs" / "redaktion"
    c, _, _ = set_up(base, data)
    session = json.loads(c.request("/redaktion/api/session")[2])

    # Adresse der Ansicht (mit Bindestrich) liefert den Editor, auch als Ziel nach der Anmeldung
    status, _, html = c.request("/redaktion/de/ki-texte/")
    assert status == 200 and "<title>Editor</title>" in html
    status, _, html = Client(base).request("/redaktion/de/ki-texte/")
    assert 'name="next" value="/redaktion/de/ki-texte/"' in html

    # Daten nur angemeldet, 404 ohne Datei, nie direkt als Datei
    status, body = api(c, session, "/redaktion/api/ki-texte")
    assert status == 404 and "Website-Lauf" in body["error"]
    dashboard = {"generatedAt": "2026-12-16T10:58:00Z", "businesses": [], "marker": "ki-geheim"}
    (web / "ki-texte.json").write_text(json.dumps(dashboard), "utf-8")
    assert api(c, session, "/redaktion/api/ki-texte") == (200, dashboard)
    assert Client(base).request("/redaktion/api/ki-texte")[0] == 401
    for client in (c, Client(base)):
        assert "ki-geheim" not in client.request("/redaktion/ki-texte.json")[2]

    # Amtlicher Text pro Session (Belege markieren): wie ki-texte.json nur angemeldet, 404 mit
    # Meldung ohne Datei, Session genau vier Ziffern, nie direkt als Datei
    status, body = api(c, session, "/redaktion/api/quelle/5216")
    assert status == 404 and "5216" in body["error"] and "Website-Lauf" in body["error"]
    source = {
        "generatedAt": "2026-12-17T08:00:00Z",
        "businesses": {"20264904": {"title": "quelle-geheim"}},
    }
    (web / "quellen").mkdir()
    (web / "quellen" / "5216.json").write_text(json.dumps(source), "utf-8")
    (web / "quellen" / "52160.json").write_text(json.dumps(source), "utf-8")
    status, headers, text = c.request("/redaktion/api/quelle/5216")
    assert status == 200 and json.loads(text) == source
    assert headers["Content-Type"].startswith("application/json")
    assert "no-store" in headers["Cache-Control"]
    assert Client(base).request("/redaktion/api/quelle/5216")[0] == 401
    assert (
        c.request("/redaktion/api/quelle/5216", b"{}", {"X-CSRF-Token": session["csrf"]})[0] == 405
    )
    for wrong in ("52160", "521", "abcd", "5216.json", "..%2F5216", "5216/x"):
        status, _, text = c.request(f"/redaktion/api/quelle/{wrong}")
        assert status == 404 and "quelle-geheim" not in text, wrong
    for client in (c, Client(base)):
        assert "quelle-geheim" not in client.request("/redaktion/quellen/5216.json")[2]

    # Sätze und Befunde pro Session (quellen/ki-texte/): gleich geschützt
    path = "/redaktion/api/ki-texte/5216"
    status, body = api(c, session, path)
    assert status == 404 and "5216" in body["error"]
    detail = {"generatedAt": "2026-12-17T08:00:00Z", "businesses": [{"title": "detail-geheim"}]}
    (web / "quellen" / "ki-texte").mkdir()
    (web / "quellen" / "ki-texte" / "5216.json").write_text(json.dumps(detail), "utf-8")
    status, headers, text = c.request(path)
    assert status == 200 and json.loads(text) == detail
    assert headers["Content-Type"].startswith("application/json")
    assert "no-store" in headers["Cache-Control"]
    assert Client(base).request(path)[0] == 401
    assert c.request(path, b"{}", {"X-CSRF-Token": session["csrf"]})[0] == 405
    for wrong in ("52160", "521", "abcd", "5216.json", "..%2F5216", "5216/x"):
        status, _, text = c.request(f"/redaktion/api/ki-texte/{wrong}")
        assert status == 404 and "geheim" not in text, wrong
    assert c.request("/redaktion/api/quelle/ki-texte/5216")[0] == 404
    for client in (c, Client(base)):
        assert "geheim" not in client.request("/redaktion/quellen/ki-texte/5216.json")[2]

    # Entwurf mit KI-Texten: geprüft, abgelegt, Workflow «Inhalte» gestartet
    h = "b" * 64
    draft = {
        "businesses": {
            "20254111": {
                "base": h,
                "actions": [
                    {
                        "kind": "summary",
                        "action": "approve",
                        "languages": ["de", "fr"],
                        "override": {"de": ["sentence_without_fact", "fact_marker"]},
                    }
                ],
                "edits": [
                    {
                        "kind": "summary",
                        "lang": "de",
                        "sentence": 2,
                        "text": "Ein Satz.",
                        "facts": ["f1", "n1"],
                    },
                    {"kind": "teaser", "lang": "it", "sentence": 1, "delete": True},
                ],
                # neuer Beleg, im amtlichen Text markiert
                "facts": [
                    {
                        "ref": "n1",
                        "field": "submittedText",
                        "quote": "Der Bundesrat wird beauftragt.",
                    }
                ],
                # fr und it danach neu übersetzen (Häkchen im Dashboard)
                "translate": {"session": 5216, "kinds": ["summary"]},
            }
        }
    }
    assert api(c, session, "/redaktion/api/publish", draft, csrf=False)[0] == 403
    bad = {"businesses": {"20254111": {"base": h, "actions": [{"kind": "x", "action": "reject"}]}}}
    status, body = api(c, session, "/redaktion/api/publish", bad)
    assert status == 400 and "Aktion" in body["error"]
    assert FakeGitHub.dispatches == []
    # Übersteuern nur mit harter Regel und für eine freigegebene Sprache
    for override in (
        {"it": ["fact_marker"]},
        {"de": ["number_not_in_quotes"]},
        {"de": ["person_name"]},  # seit config/texts.yaml 0.22.0 ein Hinweis
        {"de": []},
        {"de": ["quote_not_found"]},
        {"de": ["missing_text"]},
    ):
        action = {"kind": "summary", "action": "approve", "languages": ["de"], "override": override}
        wrong = {"businesses": {"20254111": {"base": h, "actions": [action]}}}
        status, body = api(c, session, "/redaktion/api/publish", wrong)
        assert status == 400 and "Übersteuern" in body["error"], body
    assert FakeGitHub.dispatches == []
    # Neue Belege nur mit Nennung durch einen Satz, Meldung ohne Zitat
    wrong = json.loads(json.dumps(draft))
    wrong["businesses"]["20254111"]["edits"][0]["facts"] = ["f1"]
    status, body = api(c, session, "/redaktion/api/publish", wrong)
    assert status == 400 and "keinem Satz" in body["error"], body
    assert "Bundesrat" not in body["error"]
    assert FakeGitHub.dispatches == []
    # Übersetzen nur für Textarten mit Bearbeitung in de (teaser hat nur eine in it)
    wrong = json.loads(json.dumps(draft))
    wrong["businesses"]["20254111"]["translate"] = {"session": 5216, "kinds": ["teaser"]}
    status, body = api(c, session, "/redaktion/api/publish", wrong)
    assert status == 400 and "Übersetzen" in body["error"], body
    assert FakeGitHub.dispatches == []
    status, body = api(c, session, "/redaktion/api/publish", draft)
    assert status == 200 and "KI-Texte von 1 Geschäft" in body["message"], body
    assert "übersetzt die KI fr und it von 1 Geschäft neu" in body["message"], body
    assert "Seitentexte" not in body["message"]
    [dispatch] = FakeGitHub.dispatches
    assert dispatch["workflow"] == "inhalte.yml"
    draft_id = dispatch["inputs"]["entwurf"]
    status, _, text = Client(base).request(f"/redaktion/api/entwurf/{draft_id}")
    fetched = json.loads(text)
    assert status == 200 and fetched["businesses"] == draft["businesses"]
    assert fetched["files"] == {} and fetched["base"] == {}

    # Wartet schon eine Übernahme «Inhalte», wird nichts abgelegt und nichts gestartet: Ein
    # neuer Start verdrängte den wartenden Entwurf still (docs/betrieb.md, Warteschlange)
    FakeGitHub.dispatches = []
    drafts = sorted(p.name for p in (data / "entwuerfe").iterdir())
    FakeGitHub.runs = {"inhalte.yml": [{"status": "queued"}, {"status": "in_progress"}]}
    status, body = api(c, session, "/redaktion/api/publish", draft)
    assert status == 409 and "wartet schon eine Übernahme" in body["error"], body
    assert "nichts übermittelt" in body["error"]
    assert FakeGitHub.dispatches == []
    assert sorted(p.name for p in (data / "entwuerfe").iterdir()) == drafts
    # Läuft nur eine, beginnt die neue danach
    FakeGitHub.runs = {"inhalte.yml": [{"status": "in_progress"}]}
    status, body = api(c, session, "/redaktion/api/publish", draft)
    assert status == 200 and "beginnt danach" in body["message"], body
    assert len(FakeGitHub.dispatches) == 1
    FakeGitHub.runs = {}

    # Laufknöpfe: Eingaben für texte.yml, Datenlauf, CSRF, Prüfung der Form
    FakeGitHub.dispatches = []
    rewrite = {
        "type": "texte",
        "session": 5215,
        "ids": ["25.4111"],
        "kinds": ["summary"],
        "force": "rewrite",
    }
    assert api(c, session, "/redaktion/api/lauf", rewrite, csrf=False)[0] == 403
    status, body = api(c, session, "/redaktion/api/lauf", {**rewrite, "force": "alles"})
    assert status == 400
    status, body = api(c, session, "/redaktion/api/lauf", rewrite)
    assert status == 200 and "25.4111" in body["message"], body
    assert FakeGitHub.dispatches == [
        {
            "workflow": "texte.yml",
            "ref": "main",
            "inputs": {
                "session": "5215",
                "ids": "25.4111",
                "mode": "run",
                "publish": "direct",
                "force": "rewrite",
                "kinds": "summary",
            },
        }
    ]
    status, body = api(c, session, "/redaktion/api/lauf", {"type": "veroeffentlichen"})
    assert status == 200
    assert FakeGitHub.dispatches[-1] == {
        "workflow": "zeitplan.yml",
        "ref": "main",
        "inputs": {"publish": True, "texte": False},
    }

    # «fr und it neu übersetzen» pro Textart: force translate wie rewrite mit kinds, nur ein
    # Geschäft; eigene Warteschlange in texte.yml, wartet nicht hinter einem laufenden Lauf
    FakeGitHub.dispatches = []
    FakeGitHub.runs = {"texte.yml": [{"status": "in_progress"}]}
    translate = {
        "type": "texte",
        "session": 5216,
        "ids": ["24.472"],
        "kinds": ["summary"],
        "force": "translate",
    }
    for bad in (
        {**translate, "kinds": []},
        {k: v for k, v in translate.items() if k != "kinds"},
        {**translate, "ids": ["24.472", "24.473"]},
        {**translate, "ids": []},
        {k: v for k, v in translate.items() if k != "session"},
    ):
        assert api(c, session, "/redaktion/api/lauf", bad)[0] == 400, bad
    assert FakeGitHub.dispatches == []
    status, body = api(c, session, "/redaktion/api/lauf", translate)
    assert status == 200 and "fr und it neu übersetzen" in body["message"], body
    assert "beginnt, sobald" not in body["message"]
    assert FakeGitHub.dispatches == [
        {
            "workflow": "texte.yml",
            "ref": "main",
            "inputs": {
                "session": "5216",
                "ids": "24.472",
                "mode": "run",
                "publish": "direct",
                "force": "translate",
                "kinds": "summary",
            },
        }
    ]
    # rewrite dagegen reiht sich hinter den laufenden ein und sagt es
    status, body = api(c, session, "/redaktion/api/lauf", rewrite)
    assert status == 200 and "beginnt, sobald" in body["message"], body
    FakeGitHub.runs = {}

    # Wartet schon ein Lauf derselben Gruppe, startet nichts (ein neuer verdrängte ihn)
    FakeGitHub.dispatches = []
    FakeGitHub.runs = {
        "texte.yml": [
            {
                "status": "queued",
                "created_at": "2026-12-16T10:00:00Z",
                "html_url": "https://github.com/x/y/actions/runs/2",
            },
            {
                "status": "in_progress",
                "created_at": "2026-12-16T09:00:00Z",
                "html_url": "https://github.com/x/y/actions/runs/1",
            },
        ],
        "inhalte.yml": [
            {
                "id": 3,
                "status": "completed",
                "conclusion": "success",
                "created_at": "2026-12-16T09:30:00Z",
                "html_url": "https://github.com/x/y/actions/runs/3",
            }
        ],
    }
    status, body = api(c, session, "/redaktion/api/lauf", rewrite)
    assert status == 409 and "wartet schon" in body["error"]
    assert FakeGitHub.dispatches == []

    # Letzte Läufe, neuste zuerst, mit Status in Worten
    status, body = api(c, session, "/redaktion/api/laeufe")
    assert status == 200 and body["errors"] == []
    assert [(r["label"], r["state"]) for r in body["runs"]] == [
        ("KI-Texte", "wartet"),
        ("Inhalte", "erfolgreich"),
        ("KI-Texte", "läuft"),
    ]
    assert [r["id"] for r in body["runs"]] == [None, 3, None]
    assert body["asked"] == [] and body["absent"] == []
    assert Client(base).request("/redaktion/api/laeufe")[0] == 401

    # Läufe gesendeter Entwürfe, die nicht unter den letzten sind: einzeln, nur von «Inhalte»
    FakeGitHub.all_runs = [
        gh_run(41, "inhalte.yml", conclusion="failure"),
        gh_run(42, "texte.yml"),
    ]
    FakeGitHub.gets = []
    status, body = api(c, session, "/redaktion/api/laeufe?inhalte=3,41,42,43")
    assert status == 200 and body["errors"] == []
    assert [(r["id"], r["label"], r["state"]) for r in body["asked"]] == [
        (41, "Inhalte", "fehlgeschlagen")
    ]
    assert body["absent"] == [42, 43]
    assert not any(p.endswith("/runs/3") for p in FakeGitHub.gets)
    # Ein Fehler bei GitHub heisst nie «gibt es nicht»
    FakeGitHub.broken = {"runs/41"}
    status, body = api(c, session, "/redaktion/api/laeufe?inhalte=41")
    assert status == 200 and body["asked"] == [] and body["absent"] == []
    assert len(body["errors"]) == 1
    FakeGitHub.broken, FakeGitHub.all_runs = set(), []
    for bad in ("0", "1,", "..%2F1", "1%0A", "1/jobs"):
        assert api(c, session, f"/redaktion/api/laeufe?inhalte={bad}")[0] == 400
    assert Client(base).request("/redaktion/api/laeufe?inhalte=41")[0] == 401


def gh_run(run_id, workflow, conclusion="success", created="2026-12-17T07:00:00Z", **extra):
    """Lauf im Format der API: Felder, die der Zugang liest, und Fremdes zum Wegschneiden."""
    status = extra.pop("status", "completed")
    return {
        "id": run_id,
        "name": extra.pop("name", workflow.removesuffix(".yml").capitalize()),
        "display_title": extra.pop("title", "Lauf"),
        "path": f".github/workflows/{workflow}",
        "event": extra.pop("event", "workflow_dispatch"),
        "head_branch": extra.pop("branch", "main"),
        "status": status,
        "conclusion": conclusion if status == "completed" else None,
        "created_at": created,
        "run_started_at": created,
        "updated_at": created,
        "run_attempt": 1,
        "html_url": f"https://github.com/lasandola/politmap/actions/runs/{run_id}",
        "head_repository": extra.pop("head_repository", {"full_name": "lasandola/politmap"}),
        "head_commit": {"message": "Commit-Text", "author": {"name": "Jemand", "email": "a@b"}},
        "actor": {"login": "jemand"},
        **extra,
    }


def clean_upload() -> list[dict]:
    """Jobs eines Website-Laufs mit sauberem Upload (hochgeladen, Rauchtest ohne Einordnung)."""
    steps = [
        ("Hochladen", "success"),
        ("Upload einordnen", "skipped"),
        ("Rauchtest", "success"),
        ("Rauchtest einordnen", "skipped"),
    ]
    return [
        {"name": "build", "status": "completed", "conclusion": "success"},
        {
            "name": "upload",
            "status": "completed",
            "conclusion": "success",
            "steps": [{"name": n, "conclusion": c} for n, c in steps],
        },
    ]


def status_fixture(web: Path) -> None:
    """Dateien der Website und GitHub für die Statusseite (erfundene Werte)."""
    (web / "data").mkdir(exist_ok=True)
    status = {
        "deployedAt": "2026-12-17T07:14:00+00:00",  # Build von Lauf 2009 (Artefakt 07:15)
        "checkedAt": "2026-12-17T06:00:05+00:00",
        "trigger": "workflow_run",
        "commit": "abc",
        "fingerprint": "f",
        "releases": ["daten-nr-leg52-20261217T062800Z", "daten-sr-leg52-20261216T193100Z"],
    }
    abruf = {
        "generated": "2026-12-17T07:25:00+00:00",
        "timezone": "Europe/Zurich",
        "sessionTimes": ["07:00", "13:30", "20:30"],
        "weekly": {"isoWeekday": 1, "time": "07:00"},
        "checks": None,
        "sessions": [
            {
                "council": "nr",
                "id": "5216",
                "start": "2026-11-30",
                "end": "2026-12-18",
                "lastVote": None,
            }
        ],
    }
    pruefung = {"version": 1, "runAt": "2026-12-17T09:00:02+01:00", "lastCheckAt": None}
    (web / "data" / "status.json").write_text(json.dumps(status), "utf-8")
    (web / "data" / "abruf.json").write_text(json.dumps(abruf), "utf-8")
    (web / "pruefung.json").write_text(json.dumps(pruefung), "utf-8")
    zeitplan = [
        gh_run(1002, "zeitplan.yml", "failure", "2026-12-17T07:00:40Z", title="Zeitplan (Prüfen)"),
        gh_run(1001, "zeitplan.yml", "success", "2026-12-17T06:00:05Z"),
    ]
    deploy = [
        gh_run(2010, "deploy.yml", "failure", "2026-12-17T07:16:00Z", name="Website"),
        gh_run(2009, "deploy.yml", "success", "2026-12-17T07:09:00Z", name="Website"),
        gh_run(2007, "deploy.yml", "success", "2026-12-17T06:12:00Z", name="Website"),
        gh_run(2001, "deploy.yml", "success", "2026-12-17T00:56:00Z", name="Website"),
    ]
    FakeGitHub.runs = {
        "zeitplan.yml": zeitplan,
        "deploy.yml": deploy,
        "audit.yml": [],
        "texte.yml": [],
    }
    FakeGitHub.all_runs = [*zeitplan, *deploy, gh_run(5001, "ci.yml", "failure", branch="feature")]
    FakeGitHub.jobs = {
        1002: [{"name": "sr Legislatur 52 / run", "status": "completed", "conclusion": "failure"}],
        1001: [
            {"name": "nr Legislatur 52 / run", "status": "completed", "conclusion": "success"},
            {"name": "sr Legislatur 52 / run", "status": "completed", "conclusion": "success"},
        ],
        2010: [
            {
                "name": "upload",
                "status": "completed",
                "conclusion": "failure",
                "steps": [{"name": "Hochladen", "conclusion": "failure", "number": 7}],
            }
        ],
        **{run_id: clean_upload() for run_id in (2009, 2007, 2001)},
    }
    FakeGitHub.stoerungen = (ROOT / "config" / "stoerungen.yaml").read_text("utf-8")
    FakeGitHub.timelines = {
        80: [
            {"event": "commented", "actor": {"login": "jemand"}},
            {
                "event": "cross-referenced",
                "actor": {"login": "jemand"},
                "source": {
                    "issue": {
                        "number": 76,
                        "html_url": "https://github.com/lasandola/politmap/pull/76",
                        "user": {"login": "jemand"},
                        "repository": {"full_name": "lasandola/politmap"},
                        "pull_request": {"merged_at": "2026-12-17T07:40:00Z"},
                    }
                },
            },
        ]
    }
    marker = {"key": "zeitplan-sr:A", "since": "2026-12-17T07:20:00Z", "count": 2, "last_run": 1002}
    FakeGitHub.issues = [
        {
            "number": 80,
            "title": "Störung: Zeitplan, Ständerat (Prüfbericht rot, nichts veröffentlicht)",
            "body": "**Was:** Prüfbericht rot, nichts veröffentlicht. Klasse A (Datenfehler oder "
            "unbekannt).\n**Nächste Aktion:** Prüfbericht lesen.\n"
            f"<!-- stoerung {json.dumps(marker)} -->",
            "html_url": "https://github.com/lasandola/politmap/issues/80",
            "comments": 1,
            "created_at": "2026-12-17T07:21:00Z",
            "updated_at": "2026-12-17T07:21:00Z",
            "user": {"login": "github-actions[bot]"},
        },
        {"number": 79, "title": "PR", "pull_request": {}, "body": ""},
    ]
    FakeGitHub.artifacts = [
        {
            "name": "website",
            "expired": False,
            "created_at": created,
            "workflow_run": {"id": run_id, "head_branch": "main"},
        }
        for run_id, created in (
            (2009, "2026-12-17T07:15:00Z"),
            (2007, "2026-12-17T06:18:00Z"),
            (2001, "2026-12-17T01:02:00Z"),
        )
    ]
    FakeGitHub.cases = "cases:\n  - id: R1\n    checked_by: null\n  - id: R2\n    checked_by: x\n"


def test_status_page(site):
    """Seite Status (M18): ein Endpunkt, eine Minute zwischengespeichert, Teile einzeln
    «nicht abrufbar»; Aktionen nur als POST mit CSRF und fest verdrahteten Eingaben."""
    base, data = site
    web = data.parent / "httpdocs"
    c, _, _ = set_up(base, data)
    session = json.loads(c.request("/redaktion/api/session")[2])

    # Adresse der Ansicht liefert den Editor, ohne Anmeldung die Anmeldung mit Ziel
    status, _, html = c.request("/redaktion/de/status/")
    assert status == 200 and "<title>Editor</title>" in html
    assert (
        'name="next" value="/redaktion/de/status/"'
        in Client(base).request("/redaktion/de/status/")[2]
    )
    assert Client(base).request("/redaktion/api/status")[0] == 401

    status_fixture(web)
    FakeGitHub.gets = []
    status, body = api(c, session, "/redaktion/api/status")
    assert status == 200, body
    assert body["errors"] == {} and body["repo"] == "lasandola/politmap"
    assert body["site"]["status"]["releases"][1] == "daten-sr-leg52-20261216T193100Z"
    assert body["site"]["abruf"]["weekly"] == {"isoWeekday": 1, "time": "07:00"}
    assert body["site"]["pruefung"]["runAt"] == "2026-12-17T08:00:02Z"
    # Läufe heute mit Filter auf den Zürcher Tag; nur zugeschnittene Felder, keine Personen
    today = [p for p in FakeGitHub.gets if urllib.parse.urlsplit(p).path.endswith("/actions/runs")]
    assert today and "created=%3E%3D" in today[0]
    assert [r["id"] for r in body["runs"]][:2] == [1002, 1001]
    text = json.dumps(body, ensure_ascii=False)
    for secret in ("Commit-Text", "Jemand", "a@b", "jemand", "github-actions"):
        assert secret not in text
    assert body["recent"]["texte.yml"] == [] and "pruefen.yml" in body["recent"]
    # Jobs: Zeitplan bis beide Räte, Website alle fertigen der letzten Läufe
    assert set(body["jobs"]) == {"1002", "1001", "2010", "2009", "2007", "2001"}
    assert body["jobs"]["2010"][0]["steps"] == [{"name": "Hochladen", "conclusion": "failure"}]
    [issue] = body["issues"]
    assert (issue["scope"], issue["klass"], issue["count"], issue["lastRun"]) == (
        "zeitplan-sr",
        "A",
        2,
        1002,
    )
    assert issue["what"].startswith("Prüfbericht rot") and issue["action"] == "Prüfbericht lesen."
    # Gemergter Pull Request aus dem Verlauf, ohne Konto
    assert issue["fix"] == {
        "number": 76,
        "merged": "2026-12-17T07:40:00Z",
        "url": "https://github.com/lasandola/politmap/pull/76",
    }
    # Bereiche und Nachversuch aus config/stoerungen.yaml auf main
    scopes = body["stoerungen"]["scopes"]
    assert scopes["website-upload"] == {"title": "Website, Upload", "retry": "deploy.yml"}
    assert scopes["zeitplan-sr"]["retry"] is None and body["stoerungen"]["retryMinutes"] > 0
    assert body["reference"] == {"total": 2, "confirmed": 1}
    # Stand online aus deployedAt der status.json; frühere Stände ohne ihn
    assert body["online"] == 2009
    assert [r["id"] for r in body["rollback"]] == [2007, 2001]
    assert body["rerun"]["id"] == 2010  # neuster roter Lauf auf main (CI auf feature zählt nicht)

    # Zwischenspeicher: eine Minute lang keine Abfrage bei GitHub
    calls = len(FakeGitHub.gets)
    assert api(c, session, "/redaktion/api/status")[1] == body
    assert len(FakeGitHub.gets) == calls
    cache = data / "status-cache.json"
    stored = json.loads(cache.read_text("utf-8"))
    assert cache.stat().st_mode & 0o777 == 0o600
    assert (data / "status-cache.json.lock").stat().st_mode & 0o777 == 0o600
    # Älter als eine Minute: neu fragen; ein Teil fällt aus, nur er fehlt
    stored["at"] -= 61
    cache.write_text(json.dumps(stored), "utf-8")
    FakeGitHub.broken = {"issues"}
    status, body = api(c, session, "/redaktion/api/status")
    assert status == 200 and len(FakeGitHub.gets) > calls
    assert body["issues"] is None and "500" in body["errors"]["issues"]
    assert body["runs"] and body["reference"] and set(body["errors"]) == {"issues"}
    FakeGitHub.broken = set()
    cache.unlink()
    # Zwischenspeicher nicht schreibbar: Antwort trotzdem, ohne Speicher
    cache.mkdir()
    status, body = api(c, session, "/redaktion/api/status")
    assert status == 200 and body["errors"] == {} and body["online"] == 2009
    cache.rmdir()

    # Aktionen: nur POST mit JSON, CSRF und eigener Herkunft
    assert api(c, session, "/redaktion/api/aktion", {"type": "upload"}, csrf=False)[0] == 403
    status, _, _ = c.request(
        "/redaktion/api/aktion",
        json.dumps({"type": "upload"}).encode(),
        {
            "Content-Type": "application/json",
            "X-CSRF-Token": session["csrf"],
            "Origin": "https://fremd.example",
        },
    )
    assert status == 403
    assert c.request("/redaktion/api/aktion", method="GET")[0] == 405
    for bad in ({"type": "ziel_leeren"}, {"type": "upload", "force": False}, {"type": "rerun"}):
        assert api(c, session, "/redaktion/api/aktion", bad)[0] == 400
    assert FakeGitHub.dispatches == [] and FakeGitHub.reruns == []
    assert (
        Client(base).request("/redaktion/api/aktion", b"{}", {"Content-Type": "application/json"})[
            0
        ]
        == 401
    )

    # Upload wiederholen und Jetzt veröffentlichen: feste Eingaben, Zwischenspeicher geleert
    api(c, session, "/redaktion/api/status")
    assert cache.exists()
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "upload"})
    assert status == 200 and "Läufe heute" in body["message"], body
    assert FakeGitHub.dispatches[-1] == {
        "workflow": "deploy.yml",
        "ref": "main",
        "inputs": {"upload": True, "force": True},
    }
    assert not cache.exists()
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "veroeffentlichen"})
    assert status == 200
    assert FakeGitHub.dispatches[-1] == {
        "workflow": "zeitplan.yml",
        "ref": "main",
        "inputs": {"publish": True, "texte": False},
    }

    # Früheren Stand holen: nur ein früherer Stand aus den Artefakten, nicht der Stand online
    FakeGitHub.dispatches = []
    for wrong in (2009, 2010, 1234):
        status, body = api(c, session, "/redaktion/api/aktion", {"type": "rollback", "run": wrong})
        assert status == 409, (wrong, body)
    # Lauf ohne sauberen Upload (nur gebaut) ist kein früherer Stand
    FakeGitHub.jobs[2001] = [{"name": "upload", "status": "completed", "conclusion": "skipped"}]
    assert api(c, session, "/redaktion/api/aktion", {"type": "rollback", "run": 2001})[0] == 409
    FakeGitHub.jobs[2001] = clean_upload()
    assert FakeGitHub.dispatches == []
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "rollback", "run": 2007})
    assert status == 200 and "2007" in body["message"]
    assert FakeGitHub.dispatches == [
        {"workflow": "deploy.yml", "ref": "main", "inputs": {"rollback_run": "2007"}}
    ]

    # Rote Schritte neu starten: nur der neuste Lauf seines Workflows, fertig und rot, nie aus
    # Pull Requests (pull_request_target) oder mit Code aus einem Fork
    FakeGitHub.runs["texte.yml"] = [
        gh_run(3002, "texte.yml", "failure", "2026-12-17T07:30:00Z", event="pull_request_target"),
    ]
    FakeGitHub.runs["inhalte.yml"] = [
        gh_run(
            3003,
            "inhalte.yml",
            "failure",
            "2026-12-17T07:31:00Z",
            event="push",
            head_repository={"full_name": "fremd/politmap"},
        ),
    ]
    for wrong in (1001, 5001, 999, 3002, 3003):
        status, body = api(c, session, "/redaktion/api/aktion", {"type": "rerun", "run": wrong})
        assert status in (404, 409), (wrong, body)
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "rerun", "run": 1002})
    assert status == 200 and "Zeitplan" in body["message"], body
    assert FakeGitHub.reruns == [1002]
    # Wartet schon ein Lauf derselben Gruppe, startet nichts
    FakeGitHub.runs["zeitplan.yml"].insert(0, gh_run(1003, "zeitplan.yml", status="queued"))
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "veroeffentlichen"})
    assert status == 409 and "wartet schon" in body["error"]
    FakeGitHub.runs["deploy.yml"].insert(0, gh_run(2011, "deploy.yml", status="queued"))
    for action in ({"type": "upload"}, {"type": "rollback", "run": 2007}):
        assert api(c, session, "/redaktion/api/aktion", action)[0] == 409
    status, body = api(c, session, "/redaktion/api/aktion", {"type": "rerun", "run": 2010})
    assert status == 409  # nicht mehr der neuste Lauf
    assert FakeGitHub.reruns == [1002] and len(FakeGitHub.dispatches) == 1


def test_login_totp_recovery_and_lock(site):
    base, data = site
    # Einrichtung und erster Login müssen im selben 30-s-Fenster liegen, sonst ist der Code beim
    # Login schon der nächste, unbenutzte und wird zu Recht angenommen (CI PR 138)
    if 30 - time.time() % 30 < 8:
        time.sleep(30 - time.time() % 30 + 0.5)
    _, secret, codes = set_up(base, data)
    # Der Code der Einrichtung gilt nicht noch einmal; der nächste (Toleranz +30 s) schon
    c = Client(base)
    d = Client(base)
    form = {
        "csrf": c.csrf(),
        "password": "ein langes passwort",
        "totp": totp(secret, time.time() + 30),
    }
    d.request("/redaktion/anmelden", {**form, "csrf": d.csrf(), "totp": totp(secret)})
    assert d.request("/redaktion/api/session")[0] == 401
    form["next"] = "/redaktion/fr/about/"
    status, headers, _ = c.request("/redaktion/anmelden", form)
    assert status == 303 and headers["Location"] == "/redaktion/fr/about/"
    assert c.request("/redaktion/api/session")[0] == 200

    # Derselbe Code ein zweites Mal: abgelehnt
    d.request(
        "/redaktion/anmelden", {"csrf": d.csrf()} | {k: v for k, v in form.items() if k != "csrf"}
    )
    assert d.request("/redaktion/api/session")[0] == 401

    # Notfallcode statt App-Code, gilt einmal
    e = Client(base)
    e.request(
        "/redaktion/anmelden",
        {"csrf": e.csrf(), "password": "ein langes passwort", "totp": codes[0]},
    )
    assert e.request("/redaktion/api/session")[0] == 200
    assert len(json.loads((data / "zustand.json").read_text())["recovery"]) == 7

    # Fünf Fehlversuche sperren, auch für das richtige Passwort
    f = Client(base)
    for _ in range(4):
        f.request("/redaktion/anmelden", {"csrf": f.csrf(), "password": "falsch", "totp": "000000"})
    status, _, html = f.request("/redaktion/")
    assert status == 200 and "Zu viele" not in html
    f.request("/redaktion/anmelden", {"csrf": f.csrf(), "password": "falsch", "totp": "000000"})
    status, _, html = f.request("/redaktion/")
    assert status == 429 and "Zu viele Fehlversuche" in html
    f.request(
        "/redaktion/anmelden",
        {"csrf": f.csrf(), "password": "ein langes passwort", "totp": codes[1]},
    )
    assert f.request("/redaktion/api/session")[0] == 401


@pytest.mark.parametrize("content", [None, "{}"])
def test_without_contract_nothing_works(site, content):
    """Fehlt die Vertragsdatei der KI-Texte oder ist sie ungültig, antwortet jede Adresse mit 503
    und klarer Meldung: kein Entwurf entsteht, kein Lauf startet."""
    base, data = site
    c, _, _ = set_up(base, data)
    session = json.loads(c.request("/redaktion/api/session")[2])
    file = data.parent / "httpdocs" / "redaktion" / "ki-vertrag.json"
    good = file.read_text("utf-8")
    if content is None:
        file.unlink()
    else:
        file.write_text(content, "utf-8")
    page = json.loads((ROOT / "web/src/content/seiten/about.json").read_text("utf-8"))
    body = json.dumps({"files": {"about": page}, "base": {"about": "a" * 64}}).encode()
    headers = {"Content-Type": "application/json", "X-CSRF-Token": session["csrf"]}
    status, _, text = c.request("/redaktion/api/publish", body, headers)
    assert status == 503 and "ki-vertrag.json" in json.loads(text)["error"]
    status, _, html = c.request("/redaktion/")
    assert status == 503 and "nichts wurde gespeichert" in html
    assert str(data.parent) not in text + html
    assert FakeGitHub.dispatches == [] and not list(data.glob("entwuerfe/*"))
    # Gegenprobe: Mit der Datei geht derselbe Entwurf durch
    file.write_text(good, "utf-8")
    assert c.request("/redaktion/api/publish", body, headers)[0] == 200


def test_missing_folder_is_reported(tmp_path):
    env = {
        **os.environ,
        "REDAKTION_TEST": "1",
        "REDAKTION_DATEN": str(tmp_path / "fehlt"),
        "REQUEST_URI": "/redaktion/",
        "REQUEST_METHOD": "GET",
    }
    result = subprocess.run(
        [PHP, "-r", f"require '{ROOT / 'deploy' / 'redaktion' / 'index.php'}';"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert "Der Ordner redaktion-daten fehlt" in result.stdout
    assert str(tmp_path) not in result.stdout  # keine Pfade öffentlich (CK4)


# ---------------------------------------------------------------- Passkeys (WebAuthn)
# Ohne Browser: tests/passkey_authenticator.php spielt das Gerät (ES256, Attestierung «none») und
# erzeugt auch fehlerhafte Antworten. WebAuthn verlangt einen Domainnamen als RP-ID, darum laufen
# diese Tests über «localhost» statt 127.0.0.1. Im Browser: test_passkey_browser.

AUTHENTICATOR = ROOT / "tests" / "passkey_authenticator.php"
PASSWORD = "ein langes passwort"


def authenticator(job: dict) -> dict:
    result = subprocess.run(
        [PHP, str(AUTHENTICATOR)], input=json.dumps(job), capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def passkey_api(c: Client, path: str, body: dict, csrf: str, headers: dict | None = None):
    h = {"Content-Type": "application/json", "X-CSRF-Token": csrf} | (headers or {})
    status, _, text = c.request("/redaktion/api/passkey/" + path, json.dumps(body).encode(), h)
    return status, json.loads(text) if text.startswith("{") else text


def session_csrf(c: Client) -> str:
    return json.loads(c.request("/redaktion/api/session")[2])["csrf"]


def confirm(c: Client, secret: str, password: str = PASSWORD) -> str:
    # Nächster Code (+30 s): der Code der Einrichtung gilt nicht noch einmal
    form = {"csrf": c.csrf("/redaktion/konto"), "action": "bestaetigen", "password": password}
    return c.request("/redaktion/konto", form | {"totp": totp(secret, time.time() + 30)})[2]


def add_passkey(c: Client, origin: str, name: str = "Laptop", **job) -> tuple[int, dict, dict]:
    csrf = session_csrf(c)
    status, options = passkey_api(c, "hinzufuegen-start", {}, csrf)
    assert status == 200, options
    cred = authenticator({"op": "create", "options": options["publicKey"], "origin": origin} | job)
    fields = {k: cred[k] for k in ("id", "clientDataJSON", "attestationObject")}
    status, body = passkey_api(c, "hinzufuegen", fields | {"name": name}, csrf)
    return status, body, cred


def passkey_login(base: str, cred: dict, origin: str, next_: str = "", **job):
    d = Client(base)
    csrf = d.csrf()
    status, options = passkey_api(d, "anmelden-start", {}, csrf)
    if status != 200:
        return status, options, d, None
    answer = authenticator(
        {"op": "get", "options": options["publicKey"], "origin": origin}
        | {"key": cred["key"], "id": cred["id"], "user": cred["user"]}
        | job
    )
    status, body = passkey_api(d, "anmelden", answer | {"next": next_}, csrf)
    return status, body, d, answer


def state_of(data: Path) -> dict:
    return json.loads((data / "zustand.json").read_text())


@pytest.fixture
def local(site):
    base, data = site
    # Bestätigung und Anmeldung im Browser nehmen den nächsten Code (+30 s): Er ist immer neuer als
    # der der Einrichtung und liegt in der Toleranz, ohne Warten auf ein neues Zeitfenster
    local = base.replace("127.0.0.1", "localhost")
    c, secret, codes = set_up(local, data)
    return local, data, c, secret, codes


def test_passkey_add_needs_fresh_confirmation(local):
    base, data, c, secret, _ = local
    origin = base
    # Nach der Einrichtung keine frische Bestätigung: kein Knopf, Start abgelehnt
    html = c.request("/redaktion/konto")[2]
    assert "<h3>Bestätigen</h3>" in html and "data-passkey" not in html
    # Code ohne pattern: der Zugang entfernt Leerzeichen selbst, wie bei der Anmeldung
    assert "kein Notfallcode, kein Passkey" in html and 'pattern="' not in html
    status, body = passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))
    assert status == 403 and "zuerst unter «Konto»" in body["error"]
    status, body = passkey_api(c, "hinzufuegen", {}, session_csrf(c))
    assert status == 403
    # Falsches Passwort zählt als Fehlversuch
    assert "stimmt nicht" in confirm(c, secret, "falsch")
    assert state_of(data)["failures"] == 1
    html = confirm(c, secret)
    assert "Bestätigt" in html and 'data-passkey="hinzufuegen"' in html
    assert "<h3>Bestätigen</h3>" not in html
    assert '<script src="/redaktion/passkey.js" defer></script>' in html
    assert 'role="status"' in html and 'role="alert"' in html
    assert state_of(data)["failures"] == 0

    # Optionen: RP-ID vom Host, Nutzerprüfung und auffindbarer Schlüssel verlangt
    csrf = session_csrf(c)
    status, options = passkey_api(c, "hinzufuegen-start", {}, csrf)
    pk = options["publicKey"]
    assert status == 200 and pk["rp"]["id"] == "localhost"
    assert pk["authenticatorSelection"]["userVerification"] == "required"
    assert pk["authenticatorSelection"]["residentKey"] == "required"
    assert len(pk["challenge"]) == 43 and pk["excludeCredentials"] == []
    assert "extensions" not in pk and pk["attestation"] == "none"

    # Fremde Herkunft in den Client-Daten: abgelehnt, die Challenge ist danach verbraucht
    good = authenticator({"op": "create", "options": pk, "origin": origin})
    bad = authenticator({"op": "create", "options": pk, "origin": "https://evil.example"})
    fields = ("id", "clientDataJSON", "attestationObject")
    assert passkey_api(c, "hinzufuegen", {k: bad[k] for k in fields}, csrf)[0] == 400
    assert passkey_api(c, "hinzufuegen", {k: good[k] for k in fields}, csrf)[0] == 400
    # Alte Challenge (eine neuere wurde geholt), Typ get, fremde RP-ID, ohne Nutzerprüfung
    _, old = passkey_api(c, "hinzufuegen-start", {}, csrf)
    passkey_api(c, "hinzufuegen-start", {}, csrf)
    stale = authenticator({"op": "create", "options": old["publicKey"], "origin": origin})
    assert passkey_api(c, "hinzufuegen", {k: stale[k] for k in fields}, csrf)[0] == 400
    for job in ({"type": "webauthn.get"}, {"rpId": "evil.example"}, {"flags": 0x01}):
        assert add_passkey(c, origin, **job)[0] == 400, job
    assert "passkeys" not in state_of(data) and "rp_id" not in state_of(data)

    # Gültig: gespeichert mit Host als RP-ID, Name nur als Text ausgegeben
    status, body, cred = add_passkey(c, origin, name="  <b>Laptop</b>​\n" + "x" * 50)
    assert status == 200, body
    state = state_of(data)
    [saved] = state["passkeys"]
    assert state["rp_id"] == "localhost" and saved["id"] == cred["id"]
    assert saved["public_key"].startswith("-----BEGIN PUBLIC KEY-----")
    assert saved["sign_count"] == 0 and saved["last_used"] is None
    assert saved["name"] == ("<b>Laptop</b> " + "x" * 50)[:40]
    html = c.request("/redaktion/konto")[2]
    assert "&lt;b&gt;Laptop&lt;/b&gt;" in html and "<b>Laptop" not in html
    # Danach steht er in excludeCredentials
    _, options = passkey_api(c, "hinzufuegen-start", {}, csrf)
    assert [x["id"] for x in options["publicKey"]["excludeCredentials"]] == [cred["id"]]

    # Ohne angemeldete Sitzung kein Hinzufügen
    other = Client(base)
    assert passkey_api(other, "hinzufuegen-start", {}, other.csrf())[0] == 401


def test_passkey_login_and_failures(local):
    base, data, c, secret, codes = local
    origin = base
    confirm(c, secret)
    status, _, cred = add_passkey(c, origin)
    assert status == 200

    # Anmeldeseite: Knopf vor dem Formular, Skript, kein Autofokus im Passwortfeld
    html = Client(base).request("/redaktion/de/about/")[2]
    assert html.index('data-passkey="anmelden"') < html.index('action="/redaktion/anmelden"')
    assert "Mit Passkey anmelden" in html and 'data-next="/redaktion/de/about/"' in html
    assert "autofocus" not in html and "passkey.js" in html

    # Anmelden: Ziel wie beim Passwort geprüft, Sitzung mit neuem CSRF-Token
    status, body, d, answer = passkey_login(base, cred, origin, "/redaktion/fr/about/", signCount=0)
    assert (status, body) == (200, {"next": "/redaktion/fr/about/"})
    session = json.loads(d.request("/redaktion/api/session")[2])
    assert session["mode"] == "server"
    assert state_of(data)["passkeys"][0]["last_used"] is not None
    # Anmeldung mit Passkey ist keine frische Bestätigung (Entscheid 16.12.2026)
    assert passkey_api(d, "hinzufuegen-start", {}, session["csrf"])[0] == 403
    # Dieselbe Antwort noch einmal: Challenge verbraucht
    replay = Client(base)
    rcsrf = replay.csrf()
    assert passkey_api(replay, "anmelden-start", {}, rcsrf)[0] == 200
    assert passkey_api(replay, "anmelden", answer, rcsrf)[0] == 403
    assert passkey_login(base, cred, origin, "https://evil.example/")[1] == {
        "next": "/redaktion/de/"
    }

    # Fehlfälle (je höchstens vier, dann ein Erfolg: fünf sperren die Adresse)
    other = {**cred, "user": "AAAAAAAAAAAAAAAAAAAAAA"}
    failures = [
        (cred, {"origin": "https://evil.example"}),
        (cred, {"origin": "https://sub.localhost"}),
        (cred, {"type": "webauthn.create"}),
        (cred, {"rpId": "evil.example"}),
        (cred, {"flags": 0x01}),  # ohne Nutzerprüfung
        (cred, {"badSignature": True}),
        (other, {}),  # andere Benutzerkennung
        (cred, {"challenge": "A" * 43}),
    ]
    for n, (who, job) in enumerate(failures):
        origin_ = job.pop("origin", origin)
        status, body, d, _ = passkey_login(base, who, origin_, **job)
        assert status == 403 and "nicht angenommen" in body["error"], (job, body)
        assert d.request("/redaktion/api/session")[0] == 401
        if n % 4 == 3:
            assert passkey_login(base, cred, origin)[0] == 200

    # Anderer Host: kein Knopf, keine Challenge (Passwort und App-Code gehen weiter)
    d = Client(base)
    csrf = d.csrf()
    host = {"Host": "andere.example"}
    assert "data-passkey" not in d.request("/redaktion/", headers=host)[2]
    assert passkey_api(d, "anmelden-start", {}, csrf, host)[0] == 404
    # Fremde Seite (Origin): wie alle POST abgelehnt
    assert passkey_api(d, "anmelden-start", {}, csrf, {"Origin": "https://evil.example"})[0] == 403
    # Hinzufügen unter anderem Host abgelehnt
    status, body = passkey_api(c, "hinzufuegen-start", {}, session_csrf(c), host)
    assert status == 403 and "nur unter der Adresse" in body["error"]

    # Umbenennen und löschen (CSRF wie die übrigen Formulare); c ist noch frisch bestätigt
    konto = {"csrf": c.csrf("/redaktion/konto"), "id": cred["id"]}
    for action in ("passkey-loeschen", "passkey-loeschen-frage"):
        assert c.request("/redaktion/konto", konto | {"action": action, "csrf": "x"})[0] == 403
    html = c.request("/redaktion/konto", konto | {"action": "passkey-umbenennen", "name": "Neu"})[2]
    assert "umbenannt in «Neu»" in html and state_of(data)["passkeys"][0]["name"] == "Neu"
    # Zwischenschritt: eigene Seite mit zweitem Formular, ohne Skript, löscht noch nichts
    status, _, html = c.request("/redaktion/konto", konto | {"action": "passkey-loeschen-frage"})
    assert status == 200 and "«Neu» wirklich löschen?" in html and "<script" not in html
    assert 'value="passkey-loeschen"' in html and "Ja, «Neu» löschen" in html
    assert 'href="/redaktion/konto">Abbrechen' in html
    assert len(state_of(data)["passkeys"]) == 1
    html = c.request("/redaktion/konto", konto | {"action": "passkey-loeschen"})[2]
    assert "gelöscht" in html and state_of(data)["passkeys"] == []
    assert "rp_id" not in state_of(data)
    # Gelöschter Passkey: kein Knopf mehr, Anmeldung abgelehnt
    assert "data-passkey" not in Client(base).request("/redaktion/")[2]
    assert passkey_login(base, cred, origin)[0] == 404


def test_passkey_failures_count_into_lock(local):
    base, data, c, secret, codes = local
    confirm(c, secret)
    _, _, cred = add_passkey(c, base)
    # Passkey, den der Zugang nicht kennt
    unknown = {**cred, "id": "B" * 43}
    for _ in range(5):  # MAX_FAILURES in lib.php
        status, body, _, _ = passkey_login(base, unknown, base)
    assert status == 429 and "Zu viele Fehlversuche" in body["error"]
    # Gesperrt: auch der richtige Passkey und Passwort mit Notfallcode
    assert passkey_login(base, cred, base)[0] == 429
    f = Client(base)
    f.request("/redaktion/anmelden", {"csrf": f.csrf(), "password": PASSWORD, "totp": codes[0]})
    assert f.request("/redaktion/api/session")[0] == 401


def test_passkey_limit(local):
    base, data, c, secret, _ = local
    confirm(c, secret)
    for _ in range(10):
        assert add_passkey(c, base, name="")[0] == 200
    assert [p["name"] for p in state_of(data)["passkeys"]][-1] == "Passkey 10"
    status, body = passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))
    assert status == 403 and "Höchstens 10" in body["error"]


def session_file(c: Client, data: Path) -> Path:
    [sid] = [k.value for k in c.jar if k.name == "redaktion"]
    return data / "sitzungen" / f"sess_{sid}"


def age_session(c: Client, data: Path, key: str, seconds: int) -> None:
    """Zeit vorstellen ohne Testschalter im Zugang: verschiebt in der Sitzungsdatei (Format
    session.serialize_handler=php) den Zeitpunkt «fresh» oder «at» der Challenge «key» zurück."""
    path = session_file(c, data)
    text = path.read_text()
    if key == "fresh":
        pattern = rf"(\b{key}\|i:)(\d+)"
    else:
        pattern = rf'(\b{key}\|a:\d+:{{[^}}]*?s:2:"at";i:)(\d+)'
    text, n = re.subn(pattern, lambda m: m.group(1) + str(int(m.group(2)) - seconds), text)
    assert n == 1, (key, text)
    path.write_text(text)


def set_fresh(c: Client, data: Path) -> None:
    """Sitzung als frisch bestätigt markieren (wie nach «Bestätigen»), ohne zweiten App-Code."""
    path = session_file(c, data)
    text = re.sub(r"\bfresh\|i:\d+;", "", path.read_text())
    path.write_text(text + f"fresh|i:{int(time.time())};")


def test_passkey_endpoints_need_json_and_csrf(local):
    base, data, c, secret, _ = local
    confirm(c, secret)
    _, _, cred = add_passkey(c, base)
    csrf = session_csrf(c)
    paths = ("anmelden-start", "anmelden", "hinzufuegen-start", "hinzufuegen")
    d = Client(base)
    dcsrf = d.csrf()
    for path in paths:
        url = "/redaktion/api/passkey/" + path
        for client, token in ((c, csrf), (d, dcsrf)):
            if client is d and path.startswith("hinzufuegen"):
                assert passkey_api(d, path, {}, dcsrf)[0] == 401  # nur angemeldet
                continue
            # Falscher Content-Type und GET: 405, auch mit gültigem Token
            for ctype in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
                assert passkey_api(client, path, {}, token, {"Content-Type": ctype})[0] == 405, path
            assert client.request(url, headers={"X-CSRF-Token": token})[0] == 405, path
            # Fehlendes, leeres oder falsches X-CSRF-Token: 403
            status, _, text = client.request(url, b"{}", {"Content-Type": "application/json"})
            assert status == 403 and "Sitzung abgelaufen" in text, path
            for bad in ("", "x", token[:-1] + ("0" if token[-1] != "0" else "1")):
                assert passkey_api(client, path, {}, bad)[0] == 403, (path, bad)
            # Das Token einer anderen Sitzung gilt nicht
            other = dcsrf if client is c else csrf
            assert passkey_api(client, path, {}, other)[0] == 403, path
    # Nichts davon zählt als Fehlversuch oder ändert die Passkeys
    state = state_of(data)
    assert state["failures"] == 0 and [p["id"] for p in state["passkeys"]] == [cred["id"]]


def test_passkey_session_and_freshness(local):
    base, data, c, secret, codes = local
    confirm(c, secret)
    _, _, cred = add_passkey(c, base)
    assert passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))[0] == 200

    # Anmeldung mit Passkey in einer frisch bestätigten Sitzung: neue Sitzungs-ID, alte Datei weg,
    # neues CSRF-Token, und die Bestätigung gilt danach nicht mehr
    before = session_file(c, data)
    old_csrf = session_csrf(c)
    _, options = passkey_api(c, "anmelden-start", {}, old_csrf)
    job = {"op": "get", "options": options["publicKey"], "origin": base}
    answer = authenticator(job | {k: cred[k] for k in ("key", "id", "user")})
    assert passkey_api(c, "anmelden", answer, old_csrf)[0] == 200
    after = session_file(c, data)
    assert after != before and after.exists() and not before.exists()
    assert session_csrf(c) != old_csrf
    assert passkey_api(c, "hinzufuegen-start", {}, old_csrf)[0] == 403  # altes Token
    status, body = passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))
    assert status == 403 and "bestätigen" in body["error"]
    html = c.request("/redaktion/konto")[2]
    assert "<h3>Bestätigen</h3>" in html and "data-passkey" not in html

    # Ohne frische Bestätigung: Umbenennen geht, Löschen nicht (weder Frage noch Löschen)
    konto = {"csrf": c.csrf("/redaktion/konto"), "id": cred["id"]}
    rename = konto | {"action": "passkey-umbenennen", "name": "Ohne"}
    assert "umbenannt in «Ohne»" in c.request("/redaktion/konto", rename)[2]
    for action in ("passkey-loeschen-frage", "passkey-loeschen"):
        html = c.request("/redaktion/konto", konto | {"action": action})[2]
        assert "Zum Löschen zuerst" in html and "wirklich löschen" not in html, action
    assert [p["name"] for p in state_of(data)["passkeys"]] == ["Ohne"]

    # Anmeldung mit Notfallcode in einer frisch bestätigten Sitzung: gilt nicht als frisch
    set_fresh(c, data)
    assert passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))[0] == 200
    form = {"csrf": c.csrf("/redaktion/konto"), "password": PASSWORD, "totp": codes[0]}
    assert c.request("/redaktion/anmelden", form)[0] == 303
    assert passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))[0] == 403
    konto["csrf"] = c.csrf("/redaktion/konto")  # neue Sitzung, neues Token
    # … und in einer neuen Sitzung ebenso
    e = Client(base)
    e.request("/redaktion/anmelden", {"csrf": e.csrf(), "password": PASSWORD, "totp": codes[1]})
    assert e.request("/redaktion/api/session")[0] == 200
    assert passkey_api(e, "hinzufuegen-start", {}, session_csrf(e))[0] == 403
    assert "<h3>Bestätigen</h3>" in e.request("/redaktion/konto")[2]

    # Bestätigung gilt 5 Minuten (FRESH_SECONDS): kurz davor ja, danach nein, mit Hinweis
    set_fresh(c, data)
    age_session(c, data, "fresh", 290)
    assert passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))[0] == 200
    age_session(c, data, "fresh", 11)
    status, body = passkey_api(c, "hinzufuegen-start", {}, session_csrf(c))
    assert status == 403 and "abgelaufen" in body["error"] and "neu laden" in body["error"]
    html = c.request("/redaktion/konto")[2]
    assert "<h3>Bestätigen</h3>" in html and "data-passkey" not in html
    html = c.request("/redaktion/konto", konto | {"action": "passkey-loeschen-frage"})[2]
    assert "Die Bestätigung ist abgelaufen" in html and "wirklich löschen" not in html

    # Abgelaufen zwischen Frage und Löschen: nichts gelöscht
    set_fresh(c, data)
    html = c.request("/redaktion/konto", konto | {"action": "passkey-loeschen-frage"})[2]
    assert "wirklich löschen?" in html
    age_session(c, data, "fresh", 301)
    html = c.request("/redaktion/konto", konto | {"action": "passkey-loeschen"})[2]
    assert "Die Bestätigung ist abgelaufen" in html and len(state_of(data)["passkeys"]) == 1

    # Challenge zum Hinzufügen gilt 5 Minuten (CHALLENGE_TTL)
    set_fresh(c, data)
    csrf = session_csrf(c)
    fields = ("id", "clientDataJSON", "attestationObject")
    for seconds, expected in ((290, 200), (301, 400)):
        _, options = passkey_api(c, "hinzufuegen-start", {}, csrf)
        new = authenticator({"op": "create", "options": options["publicKey"], "origin": base})
        age_session(c, data, "passkey_create", seconds)
        status, body = passkey_api(c, "hinzufuegen", {k: new[k] for k in fields}, csrf)
        assert status == expected, (seconds, body)
    assert "abgelaufen" in body["error"] and len(state_of(data)["passkeys"]) == 2

    # Challenge zur Anmeldung ebenso; abgelaufen zählt als Fehlversuch
    for seconds, expected in ((290, 200), (301, 403)):
        d = Client(base)
        dcsrf = d.csrf()
        _, options = passkey_api(d, "anmelden-start", {}, dcsrf)
        job = {"op": "get", "options": options["publicKey"], "origin": base}
        answer = authenticator(job | {k: cred[k] for k in ("key", "id", "user")})
        age_session(d, data, "passkey_get", seconds)
        assert passkey_api(d, "anmelden", answer, dcsrf)[0] == expected, seconds
    assert state_of(data)["failures"] == 1


def test_passkey_sign_count(local):
    # WebAuthn §7.2 Schritt 17: beide 0 gilt (Gerät ohne Zähler), sonst muss der neue grösser sein
    base, data, c, secret, _ = local
    confirm(c, secret)
    _, _, cred = add_passkey(c, base)
    count = lambda: state_of(data)["passkeys"][0]["sign_count"]  # noqa: E731
    assert passkey_login(base, cred, base, signCount=0)[0] == 200 and count() == 0
    assert passkey_login(base, cred, base, signCount=0)[0] == 200
    assert passkey_login(base, cred, base, signCount=3)[0] == 200 and count() == 3
    assert passkey_login(base, cred, base, signCount=0)[0] == 403  # kein Rückschritt auf 0
    assert passkey_login(base, cred, base, signCount=3)[0] == 403
    assert passkey_login(base, cred, base, signCount=2)[0] == 403
    assert count() == 3 and state_of(data)["failures"] == 3
    assert passkey_login(base, cred, base, signCount=4)[0] == 200 and count() == 4


def test_konto_recovery_locked_and_counted(local):
    base, data, c, secret, _ = local
    confirm(c, secret)
    add_passkey(c, base)
    form = {"csrf": c.csrf("/redaktion/konto"), "action": "recovery"}
    html = c.request("/redaktion/konto", form | {"password": "falsch"})[2]
    assert "Passwort stimmt nicht" in html and state_of(data)["failures"] == 1
    html = c.request("/redaktion/konto", form | {"password": PASSWORD})[2]
    assert "Neue Notfallcodes" in html
    state = state_of(data)
    # Neu gelesen unter der Sperre: Passkeys und last_step bleiben
    assert len(state["recovery"]) == 8 and len(state["passkeys"]) == 1 and state["last_step"] > 0


BROWSER_TEST = ROOT / "tests" / "redaktion_passkey_browser.cjs"
NODE = shutil.which("node")


def test_passkey_browser(local):
    """Echter Browser mit virtuellem Authenticator. Ohne Node, Playwright oder Browser (CI)
    übersprungen; die Prüfungen des Zugangs decken die Tests oben ohne Browser ab."""
    if NODE is None:
        pytest.skip("Node fehlt")
    base, data, _, secret, _ = local
    result = subprocess.run(
        [NODE, str(BROWSER_TEST), base, PASSWORD, secret],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode == 77:
        pytest.skip(result.stdout.strip() or "Browser-Test nicht möglich")
    assert result.returncode == 0, result.stdout + result.stderr
    [passkey] = state_of(data)["passkeys"]
    assert passkey["name"] == "Virtuell" and passkey["last_used"] is not None


def test_status_page_metanet_from_artifact(site):
    """M17: Stand der Statusseite von Metanet aus dem neusten Artefakt metanet-status von main.
    Die API leitet auf den Speicher um; dorthin geht kein Token. Ohne Artefakt kein Fehler."""
    import io
    import zipfile

    base, data = site
    web = data.parent / "httpdocs"
    c, _, _ = set_up(base, data)
    session = json.loads(c.request("/redaktion/api/session")[2])
    status_fixture(web)
    status, body = api(c, session, "/redaktion/api/status")
    assert status == 200 and body["metanet"] is None and body["metanetPage"] is None
    assert "metanet" not in body["errors"]

    state = {
        "schema": 1, "fetchedAt": "2026-12-17T08:05:00Z", "readable": True, "problem": None,
        "mode": "verschieben", "server": "ok", "network": "ok", "dns": "ok", "pause": None,
        "maintenance": [{"kind": "wartung", "title": "Kurzfristige Wartungsarbeiten",
                         "start": "2026-12-18T19:00:00Z", "end": "2026-12-19T05:00:00Z",
                         "phase": "angekuendigt", "affects": ["server"]}],
        "messages": [], "komponente": "geheim",
    }  # fmt: skip
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("metanet.json", json.dumps(state))
    FakeGitHub.zips = {902: buffer.getvalue()}
    meta = [
        {
            "id": run_id,
            "name": "metanet-status",
            "expired": False,
            "created_at": created,
            "workflow_run": {"id": run_id - 900, "head_branch": branch},
        }
        for run_id, created, branch in (
            (901, "2026-12-17T07:00:00Z", "main"),
            (902, "2026-12-17T08:05:10Z", "main"),
            (903, "2026-12-17T08:30:00Z", "feature"),
        )
    ]
    FakeGitHub.artifacts = [*FakeGitHub.artifacts, *meta]
    (data / "metanet-statusseite.txt").write_text("https://status.example.org/\n", "utf-8")
    (data / "status-cache.json").unlink()
    status, body = api(c, session, "/redaktion/api/status")
    assert status == 200 and "metanet" not in body["errors"], body["errors"]
    assert body["metanet"]["maintenance"][0]["title"] == "Kurzfristige Wartungsarbeiten"
    assert body["metanet"]["artifactAt"] == "2026-12-17T08:05:10Z"
    assert "komponente" not in body["metanet"] and "geheim" not in json.dumps(body)
    assert body["metanetPage"] == "https://status.example.org/"
    assert FakeGitHub.blob_auth == [None]  # kein Token an den Speicher
    assert body["online"] == 2009  # Artefakte website unverändert

    # Zip kaputt: nur dieser Teil «nicht lesbar»
    FakeGitHub.zips = {902: b"kein zip"}
    (data / "status-cache.json").unlink()
    status, body = api(c, session, "/redaktion/api/status")
    assert body["metanet"] is None and set(body["errors"]) == {"metanet"}
