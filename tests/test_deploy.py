"""Workflow «Website»: Auswahl der Releases, CSP-Hashes, Statusdatei (deploy/)."""

import base64
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from deploy.site import (
    ASSET_KEEP_DAYS,
    CSP_PLACEHOLDER,
    add_redaktion,
    apply_csp,
    check_release,
    fingerprint,
    inline_script_hashes,
    prune_assets,
    prune_shells,
    select_releases,
    status,
)

ROOT = Path(__file__).resolve().parent.parent


def test_select_newest_legislature_release_per_council():
    tags = [
        "daten-nr-leg52-20261207T060000Z",
        "daten-nr-leg52-20261207T123000Z",
        "daten-sr-leg52-20261207T060000Z",
        "daten-nr-leg51-20261101T000000Z",
        # Session-Release aus run (eigene Achse) zählt nie
        "daten-nr-5216-20261207T200000Z",
        "irgendwas",
    ]
    assert select_releases(tags) == [
        "daten-nr-leg51-20261101T000000Z",
        "daten-nr-leg52-20261207T123000Z",
        "daten-sr-leg52-20261207T060000Z",
    ]


def test_select_without_legislature_release_is_empty():
    assert select_releases(["daten-nr-5216-20261206T232700Z"]) == []


def test_fingerprint_depends_on_releases_and_code_only():
    a = fingerprint(["daten-sr-leg52-1", "daten-nr-leg52-1"], ["tree1"])
    assert a == fingerprint(["daten-nr-leg52-1", "daten-sr-leg52-1"], ["tree1"])
    assert a != fingerprint(["daten-nr-leg52-2", "daten-sr-leg52-1"], ["tree1"])
    assert a != fingerprint(["daten-nr-leg52-1", "daten-sr-leg52-1"], ["tree2"])


def test_inline_script_hash_matches_csp_rule():
    body = "\n  console.log('a')\n"
    html = f'<script>{body}</script><script type="module" src="/assets/x.js"></script>'
    digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
    assert inline_script_hashes(html) == [f"'sha256-{digest}'"]


def test_inline_script_hash_skips_only_json_ld():
    ld = '<script type="application/ld+json">{"@type":"WebSite"}</script>'
    assert inline_script_hashes(ld) == []
    unquoted = ld.replace('"application', "application").replace('json"', "json")
    assert inline_script_hashes(unquoted) == []
    # Alles andere bekommt einen Hash, auch ähnlich aussehende Typen
    for attrs in [
        'type="application/ld+json" data-x="1"',
        'type="application/ld+jsonx"',
        'type="module"',
        'data-type="application/ld+json"',
    ]:
        assert len(inline_script_hashes(f"<script {attrs}>x()</script>")) == 1, attrs


def test_apply_csp_replaces_placeholder(tmp_path):
    (tmp_path / "index.html").write_text("<script>a()</script>", encoding="utf-8")
    (tmp_path / "de").mkdir()
    (tmp_path / "de" / "index.html").write_text("<script>a()</script>", encoding="utf-8")
    (tmp_path / ".htaccess").write_text(f"script-src 'self' {CSP_PLACEHOLDER};", "utf-8")
    hashes = apply_csp(tmp_path)
    assert len(hashes) == 1  # gleiche Kopie pro Adresse, ein Hash
    text = (tmp_path / ".htaccess").read_text("utf-8")
    assert CSP_PLACEHOLDER not in text and hashes[0] in text


def test_apply_csp_fails_without_placeholder(tmp_path):
    (tmp_path / "index.html").write_text("<script>a()</script>", encoding="utf-8")
    (tmp_path / ".htaccess").write_text("script-src 'self';", "utf-8")
    with pytest.raises(ValueError, match="Platzhalter"):
        apply_csp(tmp_path)


def test_htaccess_and_index_stay_in_sync():
    """Die CSP erlaubt nur gehashte Inline-Skripte: Platzhalter genau einmal, ein Skript."""
    htaccess = (ROOT / "web" / "public" / ".htaccess").read_text("utf-8")
    csp = [line for line in htaccess.splitlines() if "Content-Security-Policy" in line]
    assert len(csp) == 1 and csp[0].count(CSP_PLACEHOLDER) == 1
    # Nur eigene Dateien, ausdrücklich genannte https-Quellen (Matomo) und gehashte Skripte
    assert re.search(r"script-src 'self'( https://[^ ;]+)* " + CSP_PLACEHOLDER + ";", csp[0])
    assert "'unsafe-inline'" not in csp[0].split("script-src")[1].split(";")[0]
    assert len(inline_script_hashes((ROOT / "web" / "index.html").read_text("utf-8"))) == 1


def test_status_file_content():
    now = datetime(2026, 12, 7, 12, 31, 7, 123, tzinfo=UTC)
    data = status(["daten-sr-leg52-1", "daten-nr-leg52-1"], "abc", "fp", "push", None, now)
    assert data == {
        "deployedAt": "2026-12-07T12:31:07+00:00",
        "checkedAt": None,
        "trigger": "push",
        "commit": "abc",
        "fingerprint": "fp",
        "releases": ["daten-nr-leg52-1", "daten-sr-leg52-1"],
    }
    json.dumps(data)


def test_prune_shells_keeps_root_data_and_different_pages(tmp_path):
    shell = b"<html>app</html>"
    (tmp_path / "index.html").write_bytes(shell)
    for rel in ["de/index.html", "de/nr/5216/votes/1/index.html", "fr/index.html"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(shell)
    (tmp_path / "it/method").mkdir(parents=True)
    (tmp_path / "it/method/index.html").write_bytes(b"<html>vorgerendert</html>")
    (tmp_path / "data/sessions").mkdir(parents=True)
    (tmp_path / "data/sessions/nr-5216.json").write_text("{}")
    (tmp_path / "data/index.html").write_bytes(shell)

    assert prune_shells(tmp_path) == 3
    left = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file())
    assert left == [
        "data/index.html",
        "data/sessions/nr-5216.json",
        "index.html",
        "it/method/index.html",
    ]
    assert not (tmp_path / "de").exists() and not (tmp_path / "fr").exists()


def _release(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    for name, council in files.items():
        (folder / name).write_text(json.dumps({"council": council} if council else {}))
    return folder


def test_check_release_accepts_matching_council(tmp_path):
    folder = _release(
        tmp_path, {"index-nr.json": None, "nr-5216.json": "NR", "nr-leg52.json": "NR"}
    )
    assert check_release("daten-nr-leg52-20261207T091528Z", folder) == []


def test_check_release_rejects_other_council(tmp_path):
    # So sah der fehlerhafte Release vom 7.12.2026 aus: NR-Tag, Ständeratsdaten
    folder = _release(tmp_path, {"index-sr.json": None, "sr-5216.json": "SR"})
    errors = check_release("daten-nr-leg52-20261207T111344Z", folder)
    assert any("index-nr.json fehlt" in e for e in errors)
    assert any("sr-5216.json" in e for e in errors)
    assert any("keine Berichte" in e for e in errors)


def test_check_release_rejects_wrong_council_field(tmp_path):
    folder = _release(tmp_path, {"index-nr.json": None, "nr-5216.json": "SR"})
    errors = check_release("daten-nr-leg52-20261207T091528Z", folder)
    assert errors == ["daten-nr-leg52-20261207T091528Z: nr-5216.json nennt Rat SR, erwartet NR"]


def test_matomo_origin_in_csp_matches_deploy_build():
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8")
    url = re.search(r"VITE_MATOMO_URL:\s*(\S+)", workflow).group(1)
    origin = re.match(r"https://[^/]+", url).group(0)
    htaccess = (ROOT / "web" / "public" / ".htaccess").read_text("utf-8")
    csp = next(line for line in htaccess.splitlines() if "Content-Security-Policy" in line)
    for directive in ("script-src", "connect-src", "img-src"):
        part = re.search(rf"{directive} ([^;]+);", csp).group(1)
        assert origin in part.split(), f"{origin} fehlt in {directive}"


def _editor_build(
    tmp_path, html='<script type="module" src="/redaktion/assets/editor-a.js"></script>'
):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "font-x.woff2").write_bytes(b"schrift")
    editor = tmp_path / "dist-editor"
    (editor / "assets").mkdir(parents=True)
    (editor / "editor.html").write_text(html, "utf-8")
    (editor / "assets" / "font-x.woff2").write_bytes(b"schrift")
    (editor / "assets" / "editor-a.js").write_text("x()", "utf-8")
    return dist, editor


def test_add_redaktion_copies_access_and_new_assets_only(tmp_path):
    dist, editor = _editor_build(tmp_path)
    files = add_redaktion(dist, editor, ROOT / "deploy" / "redaktion")
    assert files == [
        ".htaccess",
        "index.php",
        "lib.php",
        "zugang.css",
        "editor.html",
        "assets/editor-a.js",
    ]
    assert not (dist / "redaktion" / "assets" / "font-x.woff2").exists()
    assert len(files) < 10  # Deploy: wenige Dateien wegen FTP


def test_add_redaktion_refuses_changed_shared_asset_and_inline_script(tmp_path):
    dist, editor = _editor_build(tmp_path)
    (editor / "assets" / "font-x.woff2").write_bytes(b"andere schrift")
    with pytest.raises(ValueError, match="unterscheidet sich"):
        add_redaktion(dist, editor, ROOT / "deploy" / "redaktion")
    dist, editor = _editor_build(tmp_path / "b", "<script>alert(1)</script>")
    with pytest.raises(ValueError, match="Inline-Skript"):
        add_redaktion(dist, editor, ROOT / "deploy" / "redaktion")


def test_apply_csp_ignores_redaktion(tmp_path):
    (tmp_path / "index.html").write_text("<script>a()</script>", encoding="utf-8")
    (tmp_path / "redaktion").mkdir()
    (tmp_path / "redaktion" / "editor.html").write_text("<script>b()</script>", encoding="utf-8")
    (tmp_path / ".htaccess").write_text(f"script-src 'self' {CSP_PLACEHOLDER};", "utf-8")
    assert len(apply_csp(tmp_path)) == 1


def test_redaktion_htaccess_is_strict():
    """Eigene CSP ohne Inline-Skripte, keine Einbettung, nicht in Suchmaschinen, kein Cache."""
    text = (ROOT / "deploy" / "redaktion" / ".htaccess").read_text("utf-8")
    csp = next(line for line in text.splitlines() if "Content-Security-Policy" in line)
    script = csp.split("script-src")[1].split(";")[0]
    assert script.strip() == "'self'"
    assert "frame-ancestors 'none'" in csp
    for header in ('X-Frame-Options "DENY"', 'X-Robots-Tag "noindex', 'Cache-Control "no-store"'):
        assert header in text
    # lib.php und editor.html nur über index.php (Anmeldung)
    assert "RewriteRule ^ index.php [L]" in text


def test_redaktion_htaccess_sends_dashboard_through_index():
    """ki-texte.json (Dashboard KI-Texte) nie direkt, nur über index.php nach der Anmeldung."""
    text = (ROOT / "deploy" / "redaktion" / ".htaccess").read_text("utf-8")
    rules = [line.split() for line in text.splitlines() if line.startswith("RewriteRule ")]
    assert rules[-1] == ["RewriteRule", "^", "index.php", "[L]"]
    # Alle Regeln mit eigenem Muster (Durchreichen, data/, assets/, Punktdateien) lassen die
    # Datei aus; «^» ist die Umleitung auf HTTPS und die letzte Regel nach index.php.
    for rule in rules:
        if rule[1] != "^":
            assert not re.search(rule[1], "ki-texte.json"), rule
    passthrough = next(r for r in rules if r[2] == "-" and r[3] == "[L]")
    assert re.search(passthrough[1], "zugang.css") and re.search(passthrough[1], "index.php")


def test_website_rebuilds_for_business_texts():
    """Ändert sich nur content/businesses/, baut deploy.yml neu (Dashboard KI-Texte)."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8"))
    assert "content/businesses/**" in wf[True]["push"]["paths"]  # «on» liest YAML als True
    steps = {s.get("name", ""): s for s in wf["jobs"]["decide"]["steps"]}
    assert (
        '--tree "$(git rev-parse HEAD:content/businesses)"'
        in steps["Entscheiden, was zu tun ist"]["run"]
    )
    build = {s.get("name", ""): s for s in wf["jobs"]["build"]["steps"]}
    run = build["Redaktion"]["run"]
    assert run.index("python -m deploy redaktion") < run.index("pipeline.texts dashboard")
    assert "web/dist/redaktion/ki-texte.json" in run
    # Pushes mit GITHUB_TOKEN lösen nichts aus: texte.yml startet deploy.yml selbst, nur der
    # Job «uebernehmen» hat dafür actions: write.
    texte = yaml.safe_load((ROOT / ".github" / "workflows" / "texte.yml").read_text("utf-8"))
    for name, job in texte["jobs"].items():
        rights = job.get("permissions") or {}
        assert (rights.get("actions") == "write") == (name == "uebernehmen"), name
    last = texte["jobs"]["uebernehmen"]["steps"][-1]
    assert "gh workflow run deploy.yml" in last["run"] and "DEPLOY_PAUSED" in str(last["env"])


def test_schedule_publish_without_ai_texts():
    """«Jetzt veröffentlichen»: Zeitplan mit publish, ohne slot und mit texte aus (keine KI)."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "zeitplan.yml").read_text("utf-8"))
    inputs = wf[True]["workflow_dispatch"]["inputs"]
    assert inputs["texte"]["type"] == "boolean" and inputs["texte"]["default"] is True
    assert "inputs.texte" in wf["jobs"]["texte"]["if"]
    php = (ROOT / "deploy" / "zeitplan-ausloeser.php").read_text("utf-8")
    assert "'texte'" not in php  # der Auslöser startet wie bisher mit KI-Texten


def _smoke_site(tmp_path, exposed: bool):
    """Gebauter Stand und ein kleiner Server, der ihn so ausliefert wie das Hosting."""
    import http.server
    import threading

    site = tmp_path / "site"
    (site / "data" / "sessions").mkdir(parents=True)
    (site / "redaktion").mkdir()
    (site / "index.html").write_text('<script src="/assets/index-a.js"></script>', "utf-8")
    (site / "data" / "status.json").write_text("{}", "utf-8")
    (site / "data" / "sessions" / "nr-1.json").write_text("{}", "utf-8")
    (site / "redaktion" / "ki-texte.json").write_text('{"businesses": []}', "utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = self.path
            if path.startswith("/redir/"):
                self.send_response(301)
                self.send_header("Location", "https://example.invalid" + path[6:])
                self.end_headers()
                return
            if path == "/de/":
                body = (site / "index.html").read_bytes()
            elif path == "/assets/index-a.js":
                body = b"x()"
            elif path.startswith("/data/"):
                body = (site / path.lstrip("/")).read_bytes()
            elif path == "/redaktion/ki-texte.json" and exposed:
                body = (site / "redaktion" / "ki-texte.json").read_bytes()
            else:
                self.send_response(401 if path.startswith("/redaktion/") else 404)
                self.end_headers()
                return
            self.send_response(200)
            for header in ("Strict-Transport-Security", "Content-Security-Policy"):
                self.send_header(header, "x")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return site, server


@pytest.mark.parametrize("exposed", [False, True])
def test_smoke_fails_when_dashboard_is_public(tmp_path, exposed):
    import shutil

    if not shutil.which("curl") or not shutil.which("bash"):
        pytest.skip("curl oder bash fehlt")
    site, server = _smoke_site(tmp_path, exposed)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        run = subprocess.run(
            ["bash", str(ROOT / "deploy" / "smoke.sh"), str(site), url],
            env={"PATH": "/usr/bin:/bin", "HTTP_URL": f"{url}/redir"},
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        server.shutdown()
    if exposed:
        assert run.returncode == 1
        assert "Dashboard KI-Texte ohne Anmeldung" in run.stderr
    else:
        assert run.returncode == 0, run.stderr
        assert "Dashboard KI-Texte: ohne Anmeldung nicht abrufbar" in run.stdout


NOW = 1_800_000_000
DAY = 86400


def _index(text: str) -> dict[str, int]:
    return {name: int(t) for t, name in (line.split(" ") for line in text.splitlines())}


def test_prune_assets_keeps_current_and_recent_deletes_old():
    listing = ["index-new.js", "page-new.js", "page-recent.js", "page-old.js", "index-cur.css"]
    index = (
        f"{NOW - 30 * DAY} index-cur.css\n"
        f"{NOW - (ASSET_KEEP_DAYS - 1) * DAY} page-recent.js\n"
        f"{NOW - (ASSET_KEEP_DAYS + 1) * DAY} page-old.js\n"
    )
    local = ["index-new.js", "page-new.js", "index-cur.css"]
    text, delete, skipped = prune_assets(listing, index, local, NOW)
    assert delete == ["page-old.js"]
    assert skipped == []
    # Aktueller Stand bekommt jetzt, auch wenn er früher schon einmal dabei war
    assert _index(text) == {
        "index-cur.css": NOW,
        "index-new.js": NOW,
        "page-new.js": NOW,
        "page-recent.js": NOW - (ASSET_KEEP_DAYS - 1) * DAY,
    }


def test_prune_assets_unknown_server_files_start_now():
    """Ohne Eintrag (erster Lauf mit Verzeichnis) zählt eine Datei erst ab heute."""
    text, delete, _ = prune_assets(["a-1.js", "b-2.js"], "", ["b-2.js"], NOW)
    assert delete == []
    assert _index(text) == {"a-1.js": NOW, "b-2.js": NOW}
    # Nach Ablauf der Frist ohne neuen Stand, der a-1.js enthält: weg
    later = NOW + (ASSET_KEEP_DAYS + 1) * DAY
    text, delete, _ = prune_assets(["a-1.js", "b-2.js"], text, ["b-2.js"], later)
    assert delete == ["a-1.js"]
    assert _index(text) == {"b-2.js": later}


def test_prune_assets_never_touches_folders_dotfiles_or_odd_names():
    old = NOW - 100 * DAY
    odd = [
        "sub/",
        ".",
        "..",
        ".in.x.js.",
        ".htaccess",
        "a b.js",
        "x;rm.js",
        "ü.js",
        "'q'.js",
        "-r",
        "--x.js",
    ]
    index = "".join(f"{old} {name}\n" for name in odd)
    text, delete, skipped = prune_assets(odd + ["ok.js"], index, ["ok.js"], NOW)
    assert delete == []
    assert _index(text) == {"ok.js": NOW}
    assert len(skipped) == len(odd)


def test_prune_assets_skips_broken_index_lines_and_keeps_longer():
    """Kaputte Zeilen zählen nicht; die Datei bekommt jetzt und bleibt, nie kürzer."""
    old = NOW - 100 * DAY
    index = f"kaputt\n{old}\nabc old.js\n{old} old.js extra\n\n{old} gone.js\n"
    text, delete, skipped = prune_assets(["old.js", "cur.js"], index, ["cur.js"], NOW)
    assert delete == []
    assert _index(text) == {"cur.js": NOW, "old.js": NOW}
    assert len(skipped) == 4
    # Eintrag für eine Datei, die nicht mehr auf dem Server liegt, fällt weg (gone.js)


def test_prune_assets_future_stamp_counts_as_now_and_empty_stand_refuses():
    text, delete, _ = prune_assets(["a.js", "b.js"], f"{NOW + 999 * DAY} a.js\n", ["b.js"], NOW)
    assert delete == []
    assert _index(text)["a.js"] == NOW
    with pytest.raises(ValueError, match="leer"):
        prune_assets(["a.js"], "", [], NOW)


def test_deploy_assets_cli_runs_with_deploy_folder_only(tmp_path):
    """Im Job «upload» gibt es nur deploy/ und python3 ohne uv (sparse-checkout).

    -S: ohne site-packages, also nur Standardbibliothek und der kopierte Ordner deploy/.
    """
    sparse = tmp_path / "repo"
    sparse.mkdir()
    for path in (ROOT / "deploy").glob("*.py"):
        (sparse / "deploy").mkdir(exist_ok=True)
        (sparse / "deploy" / path.name).write_bytes(path.read_bytes())
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "new.js").write_text("x", "utf-8")
    (tmp_path / "listing").write_text("new.js\nold.js\nsub/\n", "utf-8")
    (tmp_path / "old").write_text(f"{NOW - 30 * DAY} old.js\n", "utf-8")
    out = tmp_path / "new"
    args = [str(tmp_path / n) for n in ("listing", "old")] + [str(assets), "--out", str(out)]
    run = subprocess.run(
        [sys.executable, "-S", "-m", "deploy", "assets", *args, "--now", str(NOW)],
        cwd=sparse,
        capture_output=True,
        text=True,
        check=True,
    )
    assert run.stdout == "old.js\n"
    assert out.read_text("utf-8") == f"{NOW} new.js\n"
    # Unlesbares Verzeichnis: Abbruch, upload.sh löscht dann nichts
    (tmp_path / "old").write_bytes(b"\xff\xfe")
    run = subprocess.run(
        [sys.executable, "-S", "-m", "deploy", "assets", *args],
        cwd=sparse,
        capture_output=True,
        text=True,
    )
    assert run.returncode != 0
    assert run.stdout == ""
