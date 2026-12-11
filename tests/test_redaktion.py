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

ROOT = Path(__file__).resolve().parent.parent
PHP = shutil.which("php")
pytestmark = pytest.mark.skipif(PHP is None, reason="PHP fehlt")


def test_lib():
    result = subprocess.run(
        [PHP, str(ROOT / "tests" / "redaktion_test.php")], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def totp(secret: str, at: float | None = None) -> str:
    key = base64.b32decode(secret.replace(" ", ""))
    step = int((at or time.time()) // 30)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


class FakeGitHub(BaseHTTPRequestHandler):
    dispatches: list[dict] = []
    token = "gut"

    def log_message(self, *args):
        pass

    def _ok_token(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {self.token}"

    def do_GET(self):
        if not self._ok_token():
            self.send_response(401)
            self.end_headers()
            return
        if self.path.endswith("/actions/workflows/inhalte.yml"):
            body = b'{"state":"active"}'
        elif "/actions/workflows/inhalte.yml/runs" in self.path:
            body = json.dumps({"workflow_runs": []}).encode()
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if not self._ok_token() or not self.path.endswith(
            "/actions/workflows/inhalte.yml/dispatches"
        ):
            self.send_response(401)
            self.end_headers()
            return
        FakeGitHub.dispatches.append(body)
        self.send_response(204)
        self.end_headers()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def site(tmp_path):
    github = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=github.serve_forever, daemon=True).start()
    FakeGitHub.dispatches = []
    web = tmp_path / "httpdocs"
    shutil.copytree(ROOT / "deploy" / "redaktion", web / "redaktion")
    (web / "redaktion" / "editor.html").write_text("<!doctype html><title>Editor</title>", "utf-8")
    data = tmp_path / "redaktion-daten"
    data.mkdir()
    port = free_port()
    env = {
        **os.environ,
        "REDAKTION_TEST": "1",
        "REDAKTION_DATEN": str(data),
        "REDAKTION_GITHUB_API": f"http://127.0.0.1:{github.server_port}",
    }
    server = subprocess.Popen(
        [PHP, "-S", f"127.0.0.1:{port}", "-t", str(web), str(web / "redaktion" / "index.php")],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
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
