"""Workflow «Website»: Auswahl der Releases, CSP-Hashes, Statusdatei (deploy/)."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from deploy.entscheid import FROM_CHECK, TREES
from deploy.site import (
    ASSET_KEEP_DAYS,
    CSP_PLACEHOLDER,
    REDAKTION_FILES,
    abruf,
    add_redaktion,
    apply_csp,
    check_release,
    check_rules,
    fingerprint,
    from_main,
    inline_script_hashes,
    live_releases,
    prune_assets,
    prune_releases,
    prune_shells,
    prune_tags,
    prune_topics,
    read_reports,
    release_keep_hours,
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


def _topics_dist(tmp_path):
    folder = tmp_path / "data/sessions"
    (folder / "businesses").mkdir(parents=True)
    reports = {
        "nr-5216": "session",
        "nr-leg52": "legislature",
        "nr-leg52-t1231004": "topic",
        "nr-leg52-t4": "topic",
        "sr-leg52": "legislature",
        "sr-leg52-t4": "topic",
    }
    for rid, kind in reports.items():
        body = json.dumps({"id": rid, "kind": kind, "patterns": {"basis": rid.split("-t")[0]}})
        (folder / f"{rid}.json").write_text(body)
        (folder / f"{rid}.head.json").write_text(body)
    index = {
        "legislatures": [{"id": "nr-leg52"}],
        "topics": [{"id": "4", "counts": {"nr-5216": 1}}],
    }
    for name in ("index-nr", "index-sr", "nr-leg52-open", "session-5216", "businesses/4"):
        (folder / f"{name}.json").write_text(json.dumps(index))
    return folder


def _names(folder):
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*.json")}


def test_prune_topics_removes_only_topic_reports(tmp_path):
    folder = _topics_dist(tmp_path)
    before = _names(folder)
    size = sum(p.stat().st_size for p in folder.glob("*-t[0-9]*.json"))
    assert prune_topics(tmp_path) == (6, size)
    gone = {f"{r}{e}" for r in ("nr-leg52-t1231004", "nr-leg52-t4", "sr-leg52-t4")
            for e in (".json", ".head.json")}  # fmt: skip
    assert before - _names(folder) == gone
    assert prune_topics(tmp_path) == (0, 0)  # zweiter Aufruf: nichts mehr da


@pytest.mark.parametrize("name", ["index-nr", "nr-leg52", "nr-5216.head", "businesses/4"])
def test_prune_topics_refuses_when_remaining_file_refers_to_one(tmp_path, name):
    folder = _topics_dist(tmp_path)
    (folder / f"{name}.json").write_text(json.dumps({"next": "nr-leg52-t4"}))
    before = _names(folder)
    with pytest.raises(ValueError, match="verweist auf nr-leg52-t4"):
        prune_topics(tmp_path)
    assert _names(folder) == before


@pytest.mark.parametrize(
    "report", [{"id": "nr-leg52", "kind": "legislature"}, {"id": "nr-leg52-t5", "kind": "topic"}]
)
def test_prune_topics_checks_content_not_only_name(tmp_path, report):
    folder = _topics_dist(tmp_path)
    (folder / "nr-leg52-t4.json").write_text(json.dumps(report))
    before = _names(folder)
    with pytest.raises(ValueError, match="kein Bericht des Sachbereichs"):
        prune_topics(tmp_path)
    assert _names(folder) == before


def test_prune_topics_cli_fails_without_index(tmp_path):
    folder = _topics_dist(tmp_path)
    args = [sys.executable, "-m", "deploy", "topics", str(tmp_path)]
    (folder / "index-sr.json").rename(tmp_path / "weg")
    bad = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    assert bad.returncode == 1 and "index-sr.json fehlt" in bad.stderr
    assert (folder / "sr-leg52-t4.json").exists()
    (tmp_path / "weg").rename(folder / "index-sr.json")
    good = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    assert good.returncode == 0 and "6 Dateien entfernt" in good.stdout


def test_deploy_drops_topics_after_checks_and_before_prerender():
    names = [
        s.get("name") or s.get("run") for s in _workflow("deploy.yml")["jobs"]["build"]["steps"]
    ]
    order = ["Daten prüfen", "npm run build", "Sachbereiche weglassen", "Kernseiten vorrendern"]
    assert [n for n in names if n in order] == order


def test_deploy_check_requires_raw_data_of_every_legislature():
    steps = _workflow("deploy.yml")["jobs"]["build"]["steps"]
    command = next(s["run"] for s in steps if s.get("name") == "Daten prüfen").split()
    assert command[command.index("--raw") + 1] == "rel/raw"
    assert "--require-raw" in command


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


NR, SR = "daten-nr-leg52-20261222T064214Z", "daten-sr-leg52-20261222T064125Z"
NR53 = "daten-nr-leg53-20271206T064214Z"


def _ruled(root, tag, version="0.17.0", **rules):
    """Ausgepackter Release mit Regeln: Session, Kopfdatei, Legislatur, dazu Dateien ohne Regeln."""
    council, leg = tag.split("-")[1:3]
    folder = root / tag / "berichte"
    folder.mkdir(parents=True)
    source = {"rulesVersion": version, "rules": {"version": version, "a": 1, **rules}}
    for name in (f"{council}-5216", f"{council}-5216.head", f"{council}-{leg}"):
        (folder / f"{name}.json").write_text(json.dumps({"source": source}), "utf-8")
    for name in (f"index-{council}", f"{council}-{leg}-open", f"{council}-{leg}-t1231000"):
        (folder / f"{name}.json").write_text("{}", "utf-8")
    return folder


def _rules(root, *tags):
    return check_rules({t: root / t / "berichte" for t in tags})


def test_check_rules_accepts_equal_rules(tmp_path):
    _ruled(tmp_path, NR, b=2, c=3)
    _ruled(tmp_path, SR, c=3, b=2)  # Reihenfolge der Schlüssel zählt nicht
    assert _rules(tmp_path, NR, SR) == ([f"{NR}: Regeln 0.17.0", f"{SR}: Regeln 0.17.0"], [])
    assert _rules(tmp_path, NR)[1] == []  # nur ein Rat (Beginn einer Legislatur)


def test_check_rules_names_tag_and_version_of_both(tmp_path):
    _ruled(tmp_path, NR, "0.18.0")
    _ruled(tmp_path, SR)
    (error,) = _rules(tmp_path, NR, SR)[1]
    assert f"{NR} mit Regeln 0.18.0" in error and f"{SR} mit Regeln 0.17.0" in error


def test_check_rules_same_version_other_content(tmp_path):
    _ruled(tmp_path, NR, b=2)
    _ruled(tmp_path, SR, b=3)
    (error,) = _rules(tmp_path, NR, SR)[1]
    assert "gleiche Version, anderer Inhalt" in error


def test_check_rules_only_within_a_legislature(tmp_path):
    """Die abgeschlossene Legislatur wird nicht mehr gerechnet und darf nie dauerhaft sperren."""
    _ruled(tmp_path, NR)
    _ruled(tmp_path, SR)
    _ruled(tmp_path, NR53, "0.18.0")
    assert _rules(tmp_path, NR, NR53, SR)[1] == []


def test_check_rules_rejects_mixed_or_missing_rules(tmp_path):
    folder = _ruled(tmp_path, NR)
    other = {"source": {"rulesVersion": "0.16.0", "rules": {"a": 1}}}
    (folder / "nr-5215.json").write_text(json.dumps(other), "utf-8")
    assert "verschiedenen Regeln" in _rules(tmp_path, NR)[1][0]
    (folder / "nr-5215.json").write_text('{"source": {"rulesVersion": "0.17.0"}}', "utf-8")
    assert "nr-5215.json ohne source.rulesVersion und rules" in _rules(tmp_path, NR)[1][0]
    assert _rules(tmp_path, SR)[1] == [f"{SR}: keine Berichte"]
    assert _rules(tmp_path, "daten-nr-5216-20261222T064214Z")[1]


def test_check_rules_command_runs_with_plain_python(tmp_path):
    _ruled(tmp_path, NR, "0.18.0")
    _ruled(tmp_path, SR)
    summary = tmp_path / "summary.md"
    args = [sys.executable, "-m", "deploy", "check-rules", str(tmp_path)]
    env = {**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}
    bad = subprocess.run([*args, NR, SR], cwd=ROOT, env=env, capture_output=True, text=True)
    assert bad.returncode == 1 and bad.stdout.count("::error") == 1
    for part in (NR, SR, "0.18.0", "0.17.0", "Zeitplan", "letzte gute Stand"):
        assert part in bad.stdout and part in summary.read_text("utf-8")
    good = subprocess.run([*args, SR], cwd=ROOT, env=env, capture_output=True, text=True)
    assert good.returncode == 0 and "::error" not in good.stdout


def test_deploy_checks_rules_before_combine_as_class_a_without_retry():
    from deploy.stoerung import load_config, observe

    steps = _workflow("deploy.yml")["jobs"]["build"]["steps"]
    names = [s.get("name") for s in steps]
    name = "Regelversion der Releases prüfen"
    assert names.index("Releases laden") < names.index(name)
    assert names.index(name) + 1 == names.index("Beide Räte zusammenfassen")
    assert "deploy check-rules rel $TAGS" in steps[names.index(name)]["run"]
    job = {"name": "build", "status": "completed", "conclusion": "failure",
           "steps": [{"name": name, "conclusion": "failure"}]}  # fmt: skip
    cfg = load_config()
    (obs,) = observe(cfg, "deploy.yml", [job], [])
    assert (obs.scope, obs.state, obs.reason) == ("website-bau", "fail", "regelversion")
    assert cfg["reasons"]["regelversion"]["class"] == "A"
    assert "retry" not in cfg["scopes"]["website-bau"]


def test_matomo_paths_in_csp_match_deploy_build():
    """M15: Die CSP erlaubt von Matomo nur matomo.js (Skript) und matomo.php (Zählung, Bild),
    genau unter der Adresse des Builds (web/src/lib/analytics.ts hängt die Namen an)."""
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8")
    url = re.search(r"VITE_MATOMO_URL:\s*(\S+)", workflow).group(1)
    base = url if url.endswith("/") else url + "/"
    origin = re.match(r"https://[^/]+", url).group(0)
    htaccess = (ROOT / "web" / "public" / ".htaccess").read_text("utf-8")
    csp = next(line for line in htaccess.splitlines() if "Content-Security-Policy" in line)
    want = {
        "script-src": {base + "matomo.js"},
        "connect-src": {base + "matomo.php"},
        "img-src": {base + "matomo.php"},
    }
    for directive in re.findall(r"([a-z-]+-src) ([^;]+)", csp):
        name, sources = directive[0], set(directive[1].split())
        matomo = {s for s in sources if s.startswith(origin)}
        assert matomo == want.get(name, set()), f"{name}: {matomo}"
    analytics = (ROOT / "web" / "src" / "lib" / "analytics.ts").read_text("utf-8")
    assert "${cfg.url}matomo.php" in analytics and "${cfg.url}matomo.js" in analytics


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
    (editor / "assets" / "editor-a.css").write_text("a{}", "utf-8")
    return dist, editor


def test_add_redaktion_copies_access_and_new_assets_only(tmp_path):
    dist, editor = _editor_build(tmp_path)
    access = ROOT / "deploy" / "redaktion"
    files = add_redaktion(dist, editor, access)
    assert files == [
        ".htaccess",
        "index.php",
        "lib.php",
        "ki-vertrag.json",
        "zugang.css",
        "passkey.js",
        "passkeys/WebAuthn.php",
        "passkeys/WebAuthnException.php",
        "passkeys/Binary/ByteBuffer.php",
        "passkeys/CBOR/CborDecoder.php",
        "passkeys/Attestation/AttestationObject.php",
        "passkeys/Attestation/AuthenticatorData.php",
        "passkeys/LICENSE",
        "editor.html",
        "assets/editor-a.css",
        "assets/editor-a.js",
    ]
    for name in REDAKTION_FILES:
        assert (dist / "redaktion" / name).read_bytes() == (access / name).read_bytes(), name
    assert not (dist / "redaktion" / "assets" / "font-x.woff2").exists()
    # Nur im Repo, nicht auf dem Hosting (Herkunft und Pflege der Bibliothek)
    for name in ("passkeys/README.md", "passkeys/NOTICE.md"):
        assert not (dist / "redaktion" / name).exists()
    # Deploy: wenige Dateien wegen FTP (je rund 1 s). Der Build hier entspricht dem echten
    # (Schriften aus /assets/, dazu ein JS und ein CSS): 16 Dateien, mit ki-texte.json 17
    # (docs/betrieb.md, Redaktion). Mehr nur nach Absprache mit Betrieb.
    assert len(files) <= 16


def test_redaktion_files_cover_access_folder():
    """Jede Datei in deploy/redaktion/ kommt mit, ausser den Hinweisen zur Bibliothek.

    Eine neue Datei (etwa nach einem Update der Bibliothek) ohne Eintrag in REDAKTION_FILES
    fehlte sonst erst auf dem Hosting (require scheitert, Anmeldung mit Passkey kaputt).
    """
    access = ROOT / "deploy" / "redaktion"
    present = {p.relative_to(access).as_posix() for p in access.rglob("*") if p.is_file()}
    assert present - {"passkeys/README.md", "passkeys/NOTICE.md"} == set(REDAKTION_FILES)
    library = (access / "passkeys" / "WebAuthn.php").read_text("utf-8")
    for required in re.findall(r"require_once '([^']+)'", library):
        assert f"passkeys/{required}" in REDAKTION_FILES, required


def test_add_redaktion_refuses_missing_access_file(tmp_path):
    """Fehlt eine Datei des Zugangs, bricht der Bau ab, und dist/redaktion/ entsteht nicht."""
    import shutil

    access = tmp_path / "zugang"
    shutil.copytree(ROOT / "deploy" / "redaktion", access)
    (access / "passkeys" / "CBOR" / "CborDecoder.php").unlink()
    dist, editor = _editor_build(tmp_path)
    with pytest.raises(ValueError, match="passkeys/CBOR/CborDecoder.php fehlt"):
        add_redaktion(dist, editor, access)
    assert not (dist / "redaktion").exists()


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
    """ki-texte.json und quellen/ (Dashboard KI-Texte) und passkeys/ nie direkt, nur über
    index.php."""
    text = (ROOT / "deploy" / "redaktion" / ".htaccess").read_text("utf-8")
    rules = [line.split() for line in text.splitlines() if line.startswith("RewriteRule ")]
    assert rules[-1] == ["RewriteRule", "^", "index.php", "[L]"]
    # Alle Regeln mit eigenem Muster (Durchreichen, data/, assets/, Punktdateien) lassen die
    # Datei aus; «^» ist die Umleitung auf HTTPS und die letzte Regel nach index.php.
    # Die Bibliothek passkeys/ ebenso: Ihre PHP-Dateien führt der Server so nie direkt aus,
    # sie laufen nur per require aus index.php.
    hidden = ["ki-texte.json", "quellen/5216.json", "quellen/ki-texte/5216.json"]
    hidden += ["lib.php", "editor.html"]
    hidden.append("ki-vertrag.json")
    hidden += [name for name in REDAKTION_FILES if name.startswith("passkeys/")]
    assert "passkeys/WebAuthn.php" in hidden
    for rule in rules:
        if rule[1] != "^":
            for name in hidden:
                assert not re.search(rule[1], name), (rule, name)
    passthrough = next(r for r in rules if r[2] == "-" and r[3] == "[L]")
    for name in ("zugang.css", "index.php", "passkey.js"):
        assert re.search(passthrough[1], name), name


def test_website_rebuilds_for_business_texts():
    """Ändert sich nur content/businesses/, baut deploy.yml neu (Dashboard KI-Texte)."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8"))
    assert "content/businesses/**" in wf[True]["push"]["paths"]  # «on» liest YAML als True
    steps = {s.get("name", ""): s for s in wf["jobs"]["decide"]["steps"]}
    assert "deploy entscheid website $TAGS" in steps["Entscheiden, was zu tun ist"]["run"]
    assert TREES == ("web", "deploy", "content/businesses")
    build = {s.get("name", ""): s for s in wf["jobs"]["build"]["steps"]}
    run = build["Redaktion"]["run"]
    assert run.index("python -m deploy redaktion") < run.index("pipeline.texts dashboard")
    assert "web/dist/redaktion/ki-texte.json" in run
    # Amtlicher Text zum Markieren von Belegen; ein Fehler nimmt ihn mit dem Dashboard weg
    assert "--sources web/dist/redaktion/quellen" in run
    assert "--details web/dist/redaktion/quellen/ki-texte" in run
    assert 'rm -rf "$out" web/dist/redaktion/quellen' in run
    # Pushes mit GITHUB_TOKEN lösen nichts aus: texte.yml startet deploy.yml selbst, nur der
    # Job «uebernehmen» hat dafür actions: write.
    texte = yaml.safe_load((ROOT / ".github" / "workflows" / "texte.yml").read_text("utf-8"))
    for name, job in texte["jobs"].items():
        rights = job.get("permissions") or {}
        if name == "stoerung":  # Baustein Störungen: startet nur «Nachversuch» (M6)
            assert job["uses"] == "./.github/workflows/stoerung.yml"
            continue
        assert (rights.get("actions") == "write") == (name == "uebernehmen"), name
    take = {s.get("name", ""): s for s in texte["jobs"]["uebernehmen"]["steps"]}
    site = take["Website bauen (Dashboard KI-Texte)"]
    assert "gh workflow run deploy.yml" in site["run"] and "DEPLOY_PAUSED" in str(site["env"])


def test_schedule_publish_without_ai_texts():
    """«Jetzt veröffentlichen»: Zeitplan mit publish, ohne slot und mit texte aus (keine KI)."""
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "zeitplan.yml").read_text("utf-8"))
    inputs = wf[True]["workflow_dispatch"]["inputs"]
    assert inputs["texte"]["type"] == "boolean" and inputs["texte"]["default"] is True
    assert "inputs.texte" in wf["jobs"]["texte"]["if"]
    php = (ROOT / "deploy" / "zeitplan-ausloeser.php").read_text("utf-8")
    assert "'texte'" not in php  # der Auslöser startet wie bisher mit KI-Texten


def _smoke_site(tmp_path, exposed: str | None):
    """Gebauter Stand und ein kleiner Server, der ihn so ausliefert wie das Hosting.

    exposed: «details» und «detail» liefern die KI-Texte einer Session (direkt oder über
    api/ki-texte), «dashboard», «quellen», «quelle» bzw. «library» liefert ki-texte.json, die Datei
    unter quellen/ (direkt oder über api/quelle) bzw. den Quelltext der Passkey-Bibliothek ohne
    Anmeldung aus (Server-Regeln greifen nicht). «gesperrt»: Die Redaktion kann ihre Vertragsdatei
    nicht lesen.
    """
    import http.server
    import threading

    site = tmp_path / "site"
    (site / "data" / "sessions").mkdir(parents=True)
    (site / "redaktion").mkdir()
    (site / "index.html").write_text('<script src="/assets/index-a.js"></script>', "utf-8")
    (site / "data" / "status.json").write_text("{}", "utf-8")
    (site / "data" / "sessions" / "nr-1.json").write_text("{}", "utf-8")
    (site / "redaktion" / "ki-texte.json").write_text('{"businesses": []}', "utf-8")
    (site / "redaktion" / "ki-vertrag.json").write_text("{}", "utf-8")
    (site / "redaktion" / "quellen").mkdir()
    (site / "redaktion" / "quellen" / "5216.json").write_text('{"businesses": {}}', "utf-8")
    (site / "redaktion" / "quellen" / "ki-texte").mkdir()
    detail = site / "redaktion" / "quellen" / "ki-texte" / "5216.json"
    detail.write_text('{"businesses": [1]}', "utf-8")
    (site / "redaktion" / "passkeys").mkdir()
    (site / "redaktion" / "passkey.js").write_text("start()", "utf-8")
    (site / "redaktion" / "passkeys" / "WebAuthn.php").write_text("<?php\nclass W {}\n", "utf-8")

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
            elif path == "/redaktion/ki-texte.json" and exposed == "dashboard":
                body = (site / "redaktion" / "ki-texte.json").read_bytes()
            elif (path, exposed) in (
                ("/redaktion/quellen/5216.json", "quellen"),
                ("/redaktion/api/quelle/5216", "quelle"),
            ):
                body = (site / "redaktion" / "quellen" / "5216.json").read_bytes()
            elif (path, exposed) in (
                ("/redaktion/quellen/ki-texte/5216.json", "details"),
                ("/redaktion/api/ki-texte/5216", "detail"),
            ):
                body = detail.read_bytes()
            elif path == "/redaktion/" and exposed == "gesperrt":
                # Hosting: 503; hier 200, damit curl nicht eine Minute lang wiederholt
                body = b"<title>Redaktion nicht bereit</title>"
            elif path == "/redaktion/passkey.js":
                body = (site / "redaktion" / "passkey.js").read_bytes()
            elif path == "/redaktion/passkeys/WebAuthn.php":
                # Hosting: index.php zeigt die Anmeldung; ohne Server-Regeln die Datei selbst
                library = site / "redaktion" / "passkeys" / "WebAuthn.php"
                body = library.read_bytes() if exposed == "library" else b"<form></form>"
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


@pytest.mark.parametrize(
    "exposed",
    [
        None,
        "dashboard",
        "details",
        "detail",
        "quellen",
        "quelle",
        "library",
        "gesperrt",
        "rollback",
        "rollback-ungeteilt",
    ],
)
def test_smoke_fails_when_dashboard_is_public(tmp_path, exposed):
    import shutil

    if not shutil.which("curl") or not shutil.which("bash"):
        pytest.skip("curl oder bash fehlt")
    site, server = _smoke_site(tmp_path, exposed)
    if exposed == "rollback":
        # Älterer Build ohne quellen/ und Vertragsdatei: kein Fehler
        shutil.rmtree(site / "redaktion" / "quellen")
        (site / "redaktion" / "ki-vertrag.json").unlink()
    if exposed == "rollback-ungeteilt":
        # Build von vor der Teilung: quellen/ ohne ki-texte/
        shutil.rmtree(site / "redaktion" / "quellen" / "ki-texte")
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
    if exposed in ("dashboard", "details", "detail"):
        assert run.returncode == 1
        assert "Dashboard KI-Texte ohne Anmeldung" in run.stderr
    elif exposed in ("quellen", "quelle"):
        assert run.returncode == 1
        assert "amtlichen Text der Redaktion ohne Anmeldung" in run.stderr
    elif exposed == "library":
        assert run.returncode == 1
        assert "PHP-Quelltext der Passkey-Bibliothek" in run.stderr
    elif exposed == "gesperrt":
        assert run.returncode == 1
        assert "ki-vertrag.json fehlt oder ist ungültig" in run.stderr
    else:
        assert run.returncode == 0, run.stderr
        per_session = "Dashboard KI-Texte pro Session: ohne Anmeldung nicht abrufbar"
        assert (per_session in run.stdout) == (exposed is None)
        if exposed in (None, "rollback-ungeteilt"):
            assert "Amtlicher Text der Redaktion: ohne Anmeldung nicht abrufbar" in run.stdout
        else:
            assert "Amtlicher Text" not in run.stdout
        assert "Dashboard KI-Texte: ohne Anmeldung nicht abrufbar" in run.stdout
        assert "Passkeys: passkey.js wie gebaut, Bibliothek nicht abrufbar" in run.stdout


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


UPDATES = {
    "timezone": "Europe/Zurich",
    "duringSession": ["07:00", "13:30", "20:30"],
    "outsideSession": {"isoWeekday": 1, "time": "07:00"},
    "checks": {"intervalMinutes": 15, "from": "08:00", "until": "23:00", "nightGraceMinutes": 90},
}


def _session_report(rid, status_, starts, updates=UPDATES):
    return {
        "id": rid,
        "kind": "session",
        "council": rid[:2].upper(),
        "start": "2026-11-30",
        "end": "2026-12-18",
        "status": status_,
        "updates": updates,
        "votes": [{"id": str(i), "start": s} for i, s in enumerate(starts)],
    }


def test_abruf_lists_running_sessions_with_last_vote():
    now = datetime(2026, 12, 15, 12, 30, 5, 99, tzinfo=UTC)
    reports = [
        _session_report("sr-5216", "provisional", []),
        _session_report("nr-5216", "provisional", ["2026-12-15T09:00:00", "2026-12-15T13:15:23"]),
        _session_report("nr-5215", "final", ["2026-09-26T10:00:00"]),
        {"id": "nr-leg52", "kind": "legislature", "status": "provisional", "updates": UPDATES},
    ]
    assert abruf(reports, now) == {
        "generated": "2026-12-15T12:30:05+00:00",
        "timezone": "Europe/Zurich",
        "sessionTimes": ["07:00", "13:30", "20:30"],
        "weekly": {"isoWeekday": 1, "time": "07:00"},
        "checks": UPDATES["checks"],
        "sessions": [
            {
                "council": "nr",
                "id": "5216",
                "start": "2026-11-30",
                "end": "2026-12-18",
                "lastVote": "2026-12-15T13:15:23",
            },
            {
                "council": "sr",
                "id": "5216",
                "start": "2026-11-30",
                "end": "2026-12-18",
                "lastVote": None,
            },
        ],
    }


def test_abruf_without_checks_in_export_has_null_checks():
    """Release mit älterem Code (ohne updates.checks): der Auslöser prüft dann nicht."""
    old = {k: v for k, v in UPDATES.items() if k != "checks"}
    data = abruf([_session_report("nr-5216", "provisional", [], old)])
    assert data["checks"] is None and data["sessionTimes"] == UPDATES["duringSession"]
    # Ein Rat mit neuerem Code genügt
    data = abruf(
        [
            _session_report("nr-5216", "provisional", [], old),
            _session_report("sr-5216", "provisional", []),
        ]
    )
    assert data["checks"] == UPDATES["checks"]


def test_read_reports_takes_only_session_reports(tmp_path):
    for name in ("nr-5216.json", "nr-leg52.json", "index-nr.json", "nr-topic-x.json"):
        (tmp_path / name).write_text(json.dumps({"id": name}), "utf-8")
    assert read_reports([tmp_path]) == [{"id": "nr-5216.json"}]


NOW_UTC = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
RELEASE_KEEP_HOURS = 48


def test_release_keep_hours_from_schedule_matches_yaml(tmp_path):
    """deploy/ liest schedule.yaml ohne YAML-Bibliothek; Wert wie beim YAML-Leser."""
    import yaml

    schedule = ROOT / "config" / "schedule.yaml"
    data = yaml.safe_load(schedule.read_text("utf-8"))
    assert release_keep_hours(schedule) == data["releases"]["keep_hours"] == RELEASE_KEEP_HOURS
    # Block releases seit 1.2.0; spätere Versionen ergänzen andere Blöcke (1.3.0: recheck)
    assert tuple(int(x) for x in data["version"].split(".")) >= (1, 2, 0)
    other = tmp_path / "s.yaml"
    other.write_text("checks:\n  keep_hours: 5\nreleases:\n  # Kommentar\n  keep_hours: 24\n")
    assert release_keep_hours(other) == 24
    for bad in ("releases:\n  keep_hours: 0\n", "checks:\n  keep_hours: 5\n", ""):
        other.write_text(bad)
        with pytest.raises(ValueError):
            release_keep_hours(other)


def test_keep_hours_not_in_export():
    from pipeline.schedule import export_info, load_schedule

    assert "releases" not in json.dumps(export_info(load_schedule()))
    assert "keep_hours" not in json.dumps(export_info(load_schedule()))


def _tag(council, leg, when):
    return f"daten-{council}-leg{leg}-{when:%Y%m%dT%H%M%SZ}"


def test_prune_releases_keeps_recent_newest_and_last_per_zurich_day():
    old_day = datetime(2026, 12, 10, tzinfo=UTC)
    tags = {
        # 10.12.: drei Stände, der letzte (Zürich) bleibt
        "a": _tag("nr", 52, old_day.replace(hour=9)),
        "b": _tag("nr", 52, old_day.replace(hour=15)),
        "c": _tag("nr", 52, old_day.replace(hour=22, minute=30)),  # 23:30 Zürich, 10.12.
        # 23:30 UTC = 00:30 Zürich am 11.12.: eigener Tag
        "d": _tag("nr", 52, old_day.replace(hour=23, minute=30)),
        # jünger als 48 h: alle bleiben
        "e": _tag("nr", 52, NOW_UTC - timedelta(hours=RELEASE_KEEP_HOURS - 1)),
        "f": _tag("nr", 52, NOW_UTC - timedelta(hours=1)),
        # SR: nur alte Stände eines Tages; der neuste bleibt immer
        "g": _tag("sr", 52, old_day.replace(hour=8)),
        "h": _tag("sr", 52, old_day.replace(hour=12)),
        # ältere Legislatur eigene Gruppe
        "i": _tag("nr", 51, datetime(2023, 9, 1, 8, tzinfo=UTC)),
        "j": _tag("nr", 51, datetime(2023, 9, 1, 12, tzinfo=UTC)),
    }
    other = [
        "daten-nr-5216-20261210T090000Z",  # Session-Release aus run
        "daten-nr-leg52-20261310T090000Z",  # unlesbarer Zeitstempel
        "v1.0",
    ]
    delete = prune_releases(list(tags.values()) + other, NOW_UTC, RELEASE_KEEP_HOURS)
    assert delete == sorted([tags["a"], tags["b"], tags["g"], tags["i"]])


def test_prune_releases_boundary_and_newest_always_kept():
    exactly = _tag("nr", 52, NOW_UTC - timedelta(hours=RELEASE_KEEP_HOURS))
    same_day_later = _tag("nr", 52, NOW_UTC - timedelta(hours=RELEASE_KEEP_HOURS - 2))
    assert prune_releases([exactly, same_day_later], NOW_UTC, RELEASE_KEEP_HOURS) == [exactly]
    # Einziger Release, sehr alt: bleibt
    assert prune_releases(["daten-sr-leg50-20191201T080000Z"], NOW_UTC, 48) == []
    assert prune_releases([], NOW_UTC, 48) == []


def test_prune_releases_only_main_and_live_kept():
    """Befund Review: Ein Branch-Release darf «letzter des Tages» nicht verdrängen."""
    day = datetime(2026, 12, 10, tzinfo=UTC)
    now = datetime(2026, 12, 14, 12, tzinfo=UTC)
    main_9, main_10 = _tag("nr", 52, day.replace(hour=9)), _tag("nr", 52, day.replace(hour=10))
    branch_11 = _tag("nr", 52, day.replace(hour=11))
    # Der Aufrufer gibt nur Releases aus main mit (from_main); der Branch-Release fehlt.
    assert prune_releases([main_9, main_10], now, 48) == [main_9]
    # Stand online bleibt, auch wenn er sonst weg dürfte.
    assert prune_releases([main_9, main_10], now, 48, {main_9}) == []
    assert branch_11 not in prune_releases([main_9, main_10], now, 48)


def test_prune_tags_only_orphans_older_than_keep_hours():
    old = _tag("nr", 52, NOW_UTC - timedelta(hours=49))
    young = _tag("nr", 52, NOW_UTC - timedelta(hours=47))
    with_release = _tag("sr", 52, NOW_UTC - timedelta(days=9))
    live = _tag("sr", 51, NOW_UTC - timedelta(days=9))
    tags = [old, young, with_release, live, "v1.0", "daten-nr-5216-20261201T080000Z"]
    assert prune_tags(tags, {with_release}, NOW_UTC, 48, {live}) == [old]


def test_live_releases_requires_list():
    assert live_releases('{"releases": ["a", "b"]}') == {"a", "b"}
    for bad in ("", "kaputt", "{}", '{"releases": []}', '{"releases": "a"}', "[]"):
        with pytest.raises(ValueError):
            live_releases(bad)


def test_from_main_never_passes_options_to_git():
    assert from_main("main")
    assert not from_main("--help")
    assert not from_main("-")
    assert not from_main("0" * 40)  # unbekannter Commit


def _prune_cli(tmp_path, releases, tags, live, now):
    (tmp_path / "r.txt").write_text("\n".join(releases) + "\n")
    (tmp_path / "t.txt").write_text("\n".join(tags) + "\n")
    (tmp_path / "live.json").write_text(live)
    return subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "deploy",
            "prune-releases",
            "--now",
            now.isoformat(),
            "--releases",
            str(tmp_path / "r.txt"),
            "--tags",
            str(tmp_path / "t.txt"),
            "--live",
            str(tmp_path / "live.json"),
        ],  # fmt: skip
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_prune_releases_cli_main_only_live_and_orphans(tmp_path):
    day = datetime(2026, 12, 10, tzinfo=UTC)
    now = datetime(2026, 12, 14, 12, tzinfo=UTC)
    main_9, main_10 = _tag("nr", 52, day.replace(hour=9)), _tag("nr", 52, day.replace(hour=10))
    branch_11 = _tag("nr", 52, day.replace(hour=11))
    branch_8 = _tag("nr", 52, day.replace(hour=8))
    draft = _tag("nr", 52, day.replace(hour=7))
    orphan = _tag("sr", 52, day.replace(hour=9))
    unknown = "0" * 40  # Commit, den git nicht kennt: nicht aus main
    releases = [
        f"11 {main_9} main false",
        f"12 {main_10} main false",
        f"13 {branch_11} {unknown} false",
        f"14 {branch_8} - false",
        f"15 {draft} main true",
        "kaputt",
        f"16 {_tag('sr', 51, day)}",  # unvollständig: zählt als Release, wird nie gelöscht
    ]
    tags = [main_9, main_10, branch_11, branch_8, draft, orphan, _tag("sr", 51, day), "v1.0"]
    run = _prune_cli(tmp_path, releases, tags, json.dumps({"releases": [main_10]}), now)
    assert run.returncode == 0, run.stderr
    # main 10:00 bleibt (letzter aus main am 10.12.), Branch-Releases und Entwurf bleiben.
    assert run.stdout == f"release 11 {main_9}\ntag {orphan}\n"
    # Stand online schützt auch main 09:00
    run = _prune_cli(tmp_path, releases, tags, json.dumps({"releases": [main_9, main_10]}), now)
    assert run.stdout == f"tag {orphan}\n"
    # status.json unlesbar: nichts ausgeben, Exit 1
    run = _prune_cli(tmp_path, releases, tags, "<html>", now)
    assert (run.returncode, run.stdout) == (1, "")


def _workflow(name):
    import yaml

    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text("utf-8"))


PINNED = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
METANET_SECRETS = ("METANET_STATUS_URL", "METANET_SERVER")


def test_pruefen_workflow_minimal_and_quiet():
    wf = _workflow("pruefen.yml")
    assert set(wf[True]) == {"workflow_dispatch"}  # «on» liest YAML als True
    assert wf["concurrency"] == {"group": "pruefen", "cancel-in-progress": False}
    # Statusseite von Metanet (M17) eigener Job, Störungen nur für den Hinweis (Review R9)
    assert set(wf["jobs"]) == {"pruefen", "metanet", "stoerung"}
    job = wf["jobs"]["pruefen"]
    assert job["runs-on"] == "ubuntu-latest"
    assert job["permissions"] == {"contents": "read", "actions": "write"}
    assert job["timeout-minutes"] == 5
    assert job["continue-on-error"] is True  # Fehler enden grün
    assert "PRUEFEN_PAUSED" in job["if"]
    assert not job["name"].endswith("run")
    text = (ROOT / ".github" / "workflows" / "pruefen.yml").read_text("utf-8")
    assert set(re.findall(r"secrets\.(\w+)", text)) == {"PARL_API_KEY", *METANET_SECRETS}
    # Datenabruf nur mit dem API-Schlüssel, Metanet nur im eigenen Job
    assert set(re.findall(r"secrets\.(\w+)", json.dumps(job))) == {"PARL_API_KEY"}
    assert set(re.findall(r"secrets\.(\w+)", json.dumps(wf["jobs"]["metanet"]))) == set(
        METANET_SECRETS
    )
    for step in job["steps"]:
        if "uses" in step:
            assert PINNED.match(step["uses"]), step["uses"]
            if "checkout" in step["uses"]:
                assert step["with"]["persist-credentials"] is False
    start = next(s for s in job["steps"] if s.get("name") == "Zeitplan starten")["run"]
    assert "-f trigger=pruefen" in start and "-f publish=true" in start
    assert "monitor check --previous-dir prev" in text
    assert FROM_CHECK in _workflow("zeitplan.yml")["run-name"]  # daran erkennt es eigene Starts


def test_zeitplan_trigger_and_cleanup_job():
    wf = _workflow("zeitplan.yml")
    inputs = wf[True]["workflow_dispatch"]["inputs"]
    assert inputs["trigger"]["default"] == ""
    assert "Zeitplan (Prüfen)" in wf["run-name"]
    plan = next(s for s in wf["jobs"]["plan"]["steps"] if s.get("id") == "due")["run"]
    assert "monitor due --after-check" in plan
    job = wf["jobs"]["aufraeumen"]
    assert job["needs"] == "update"
    assert "always()" in job["if"] and "inputs.publish" in job["if"]
    assert "refs/heads/main" in job["if"]
    assert job["permissions"] == {"contents": "write"}
    assert job["continue-on-error"] is True
    assert not job["name"].endswith("run")
    assert job["steps"][0]["with"]["fetch-depth"] == 0  # Herkunft aus main wie deploy.yml
    assert {"deploy", "config"} <= set(job["steps"][0]["with"]["sparse-checkout"].split())
    run = job["steps"][-1]["run"]
    assert "python3 -m deploy prune-releases" in run and "--live live.json" in run
    assert "/data/status.json" in run and 'DEPLOY_PAUSED" = true' in run
    assert "releases/$2" in run and "git/refs/tags/$3" in run and "git/refs/tags/$2" in run
    assert "page=$page" in run and "--paginate" not in run
    site = wf["jobs"]["website"]
    assert not site["name"].endswith("run")
    for part in ("inputs.trigger == 'pruefen'", "inputs.publish", "refs/heads/main",
                 "vars.DEPLOY_PAUSED != 'true'"):  # fmt: skip
        assert part in site["if"]
    assert site["permissions"] == {"contents": "read", "actions": "write"}
    step = site["steps"][-1]["run"]
    assert "gh workflow run deploy.yml" in step and "--ref main -f upload=true" in step
    for job in (site, wf["jobs"]["texte"]):  # gleiche Erkennung, deploy/ ist ausgecheckt
        assert job["steps"][0]["with"]["sparse-checkout"] == "deploy"
        assert 'deploy releases dieser-lauf --run "$RUN_ID"' in job["steps"][-1]["run"]


def test_release_lookups_only_in_deploy():
    """M9.12: Den richtigen Release sucht nur `deploy releases` (alle Seiten, ohne Entwürfe). Die
    Liste selbst lesen nur noch die beiden Jobs, die löschen."""
    lists = {}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        text = path.read_text("utf-8")
        assert 'releases?per_page=100"' not in text and "--paginate" not in text, path.name
        count = len(re.findall(r"/releases\?|pages releases ", text))
        if count:
            lists[path.name] = count
    assert lists == {"deploy.yml": 1, "zeitplan.yml": 1}
    for name, mode in (("deploy.yml", "website"), ("nachkontrolle.yml", "website"),
                       ("deploy.yml", "pakete"), ("pipeline.yml", "neuster"),
                       ("checks.yml", "neuster"), ("pruefen.yml", "vorabfrage")):  # fmt: skip
        text = (ROOT / ".github" / "workflows" / name).read_text("utf-8")
        assert f"python3 -m deploy releases {mode}" in text, name


def test_pruefen_gate_and_start():
    wf = _workflow("pruefen.yml")
    job = wf["jobs"]["pruefen"]
    steps = {s.get("name"): s for s in job["steps"]}
    assert steps["Zeitplan frei?"]["run"] == "python3 -m deploy entscheid pruefen"
    # Der Checkout leert den Ordner: genau einer, vor «Letzten Stand laden» (sonst fehlt prev/)
    uses = [str(s.get("uses")).split("@")[0] for s in job["steps"]]
    assert uses.count("actions/checkout") == 1 and uses[0] == "actions/checkout"
    prev = steps["Letzten Stand laden"]["run"]
    assert "nicht ladbar" in prev and "2>/dev/null" not in prev
    check = steps["Vorabfrage"]["run"]
    assert "timeout 150 uv run monitor check --previous-dir prev --timeout 20" in check
    start = steps["Zeitplan starten"]["run"]
    assert start.index("entscheid zeitplan-start") < start.index("gh workflow run")


def test_deploy_writes_abruf_next_to_status():
    wf = _workflow("deploy.yml")
    step = next(
        s for s in wf["jobs"]["build"]["steps"] if s.get("name") == "Server-Regeln und Status"
    )
    assert "deploy abruf" in step["run"] and "web/dist/data/abruf.json" in step["run"]


def _glob(pattern: str) -> re.Pattern:
    """Muster der paths-Filter von GitHub: ** über Ordner, * innerhalb eines Namens."""
    out = re.escape(pattern).replace(r"\*\*/", "(.*/)?").replace(r"\*\*", ".*")
    return re.compile("^" + out.replace(r"\*", "[^/]*") + "$")


def _pr_triggers(trigger: dict, files: list[str]) -> bool:
    if trigger is None:
        return True
    if "paths-ignore" in trigger:
        return any(not any(_glob(p).match(f) for p in trigger["paths-ignore"]) for f in files)
    if "paths" not in trigger:
        return True

    def included(path: str) -> bool:
        hit = False
        for pattern in trigger["paths"]:  # das letzte passende Muster entscheidet
            negated = pattern.startswith("!")
            if _glob(pattern.lstrip("!")).match(path):
                hit = not negated
        return hit

    return any(included(f) for f in files)


def test_pull_requests_with_only_business_texts_start_no_workflow():
    """M5: Pull Requests texte/… (nur content/businesses/, mit GITHUB_TOKEN geöffnet) bekamen
    Läufe ohne Jobs, die beim Schliessen rot wurden. Kein Workflow startet mehr dafür; Code
    startet CI und Sicherheit weiter, der Push auf main prüft die Texte."""
    texts = ["content/businesses/20264901.yaml"]
    started = {}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        on = _workflow(path.name)[True]
        if "pull_request" in on:
            started[path.name] = _pr_triggers(on["pull_request"], texts)
    assert set(started) == {"audit.yml", "checks.yml", "ci.yml", "ci-web.yml"}
    assert not any(started.values()), started
    code = {"ci.yml": "pipeline/cli.py", "ci-web.yml": "web/src/App.tsx", "audit.yml": "uv.lock"}
    for name, path in code.items():
        on = _workflow(name)[True]
        assert _pr_triggers(on["pull_request"], [path, *texts]), name
    ci = _workflow("ci.yml")[True]
    assert _pr_triggers(ci["pull_request"], ["web/src/data/types.ts"])
    assert not _pr_triggers(ci["pull_request"], ["web/src/App.tsx", "docs/betrieb.md"])
    assert _pr_triggers(ci["push"], texts)  # nach dem Merge prüft CI die Texte auf main


def test_security_scan_on_every_pull_request_and_weekly():
    """M16: Sicherheit bei jedem Pull Request auf main, weiterhin wöchentlich."""
    on = _workflow("audit.yml")[True]
    assert on["schedule"] == [{"cron": "15 5 * * 1"}]
    assert on["pull_request"]["branches"] == ["main"]
    assert "paths" not in on["pull_request"]
    for files in (["README.md"], ["web/src/App.tsx"], ["deploy/site.py"]):
        assert _pr_triggers(on["pull_request"], files), files


SETTING = "Allow GitHub Actions to create and approve pull requests"
NOT_PERMITTED = "not permitted to create or approve pull requests"


def test_texte_vorabprobe_before_expensive_steps():
    """M4: Secrets (nur ob gesetzt) und die Einstellung für Pull Requests vor allem anderen."""
    wf = _workflow("texte.yml")
    probe = wf["jobs"]["vorabprobe"]
    assert probe["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert probe["timeout-minutes"] <= 5 and "uses" not in str(probe["steps"])
    assert wf["jobs"]["erzeugen"]["needs"] == "vorabprobe"
    (step,) = probe["steps"]
    env = step["env"]
    assert env["HAS_KEY"] == "${{ secrets.INFOMANIAK_API_KEY != '' }}"
    assert env["HAS_PRODUCT"] == "${{ secrets.INFOMANIAK_PRODUCT_ID != '' }}"
    assert not any(v == "${{ secrets.INFOMANIAK_API_KEY }}" for v in env.values())  # nie der Wert
    run = step["run"]
    assert NOT_PERMITTED in run and SETTING in run
    assert 'head="vorabprobe-ohne-branch-$RUN_ID"' in run and "git push" not in run
    pr = wf["jobs"]["pull-request"]["steps"][-1]["run"]
    assert NOT_PERMITTED in pr and SETTING in pr and "pr-error.txt" in pr


def test_inhalte_vorabprobe_first():
    steps = _workflow("inhalte.yml")["jobs"]["pruefen"]["steps"]
    assert steps[0]["name"] == "Vorabprobe"
    assert steps[0]["env"]["HAS_SITE_URL"] == "${{ vars.SITE_URL != '' }}"
    assert "uses" in steps[1] and "checkout" in steps[1]["uses"]


# --- Fehlerklassen und Störungen (M1, M2, M6, M7, M10) ----------------------------------------

STOERUNG_CALLERS = {
    "pruefen.yml": "pruefen.yml",  # nur beim Hinweis auf eine Wartung von Metanet (M17, R9)
    "zeitplan.yml": "zeitplan.yml",
    "deploy.yml": "deploy.yml",
    "texte.yml": "texte.yml",
    "inhalte.yml": "inhalte.yml",
    "nachkontrolle.yml": "nachkontrolle.yml",
    "nachversuch.yml": "nachversuch.yml",
}


def _all_workflows():
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        yield path.name, _workflow(path.name), path.read_text("utf-8")


def test_issues_write_only_in_stoerung_jobs_and_actions_pinned():
    for name, wf, _ in _all_workflows():
        for job_id, job in wf["jobs"].items():
            rights = job.get("permissions") or {}
            calls = job.get("uses") == "./.github/workflows/stoerung.yml"
            inner = name == "stoerung.yml" and job_id == "melden"
            assert (rights.get("issues") == "write") == (calls or inner), (name, job_id)
            for step in job.get("steps") or []:
                if "uses" in step:
                    assert PINNED.match(step["uses"]), (name, step["uses"])
                    if "checkout" in step["uses"]:
                        assert step["with"]["persist-credentials"] is False, name
        assert wf.get("permissions") == {"contents": "read"}, name


def test_every_job_has_a_time_limit_and_steps_end_first():
    """Ohne Limit hinge ein Job bis zu 6 Stunden. Limits von Schritten liegen unter dem des Jobs:
    nur sie machen den Job rot, das Limit des Jobs meldet GitHub als cancelled."""
    for name, wf, _ in _all_workflows():
        for job_id, job in wf["jobs"].items():
            if "runs-on" not in job:
                continue
            limit = job.get("timeout-minutes")
            assert isinstance(limit, int) and 0 < limit <= 360, (name, job_id)
            for step in job["steps"]:
                assert step.get("timeout-minutes", 0) < limit, (name, job_id, step.get("name"))
    for name, job_id, step in (
        ("deploy.yml", "build", "Kernseiten vorrendern"),
        ("pipeline.yml", "run", "Pipeline ausführen"),
        ("ueberwachung.yml", "site", "Kennzahlen im Browser"),
    ):
        (found,) = [s for s in _workflow(name)["jobs"][job_id]["steps"] if s.get("name") == step]
        assert "timeout-minutes" in found, (name, step)


def test_every_operations_workflow_ends_with_stoerung():
    for name, workflow_arg in STOERUNG_CALLERS.items():
        jobs = _workflow(name)["jobs"]
        (job,) = [j for j in jobs.values() if j.get("uses") == "./.github/workflows/stoerung.yml"]
        assert job["with"]["workflow"] == workflow_arg, name
        assert "!cancelled()" in job["if"] and "refs/heads/main" in job["if"], name
        assert job["permissions"] == {"contents": "read", "issues": "write", "actions": "write"}
        assert not job["name"].endswith("run"), name  # deploy zählt nur «… / run»
    inner = _workflow("stoerung.yml")["jobs"]["melden"]
    assert inner["continue-on-error"] is True  # färbt keinen Lauf rot (Redaktion, checkedAt)
    assert "python3 -m deploy stoerung" in inner["steps"][-1]["run"]
    assert "secrets." not in (ROOT / ".github/workflows/stoerung.yml").read_text("utf-8")


def test_klasse_calls_use_known_scopes_and_areas_after_tolerant_steps():
    from deploy.stoerung import load_config

    cfg = load_config()
    seen = set()
    for name, wf, text in _all_workflows():
        pattern = r"deploy klasse --scope \"?([a-z-]+)(?:-\$COUNCIL)?\"? --area ([a-z-]+)"
        for m in re.finditer(pattern, text):
            scope, area = m.groups()
            assert area in cfg["areas"], (name, area)
            assert any(s.startswith(scope) for s in cfg["scopes"]), (name, scope)
            seen.add(area)
        for job in wf["jobs"].values():
            steps = job.get("steps") or []
            for i, step in enumerate(steps):
                if "deploy klasse" not in str(step.get("run", "")):
                    continue
                if '--area "$AREA"' in step["run"]:  # Prüfstelle aus einem Ausdruck (Rollback)
                    for area in re.findall(r"&& '([a-z-]+)'|\|\| '([a-z-]+)'", step["env"]["AREA"]):
                        area = "".join(area)
                        assert area in cfg["areas"], (name, area)
                        seen.add(area)
                cond = step["if"]
                if cond == "steps.texte.outputs.failed == 'true'":
                    continue  # KI-Texte: der Lauf meldet den Fehler über eine Ausgabe
                target = re.search(r"steps\.(\w+)\.outcome == 'failure'", cond)[1]
                ids = {s.get("id"): s for s in steps[:i]}
                assert ids[target].get("continue-on-error") is True, (name, target)
    wanted = {"upload", "rauchtest", "github", "rollback", "ki-texte", "push", "nachkontrolle"}
    assert wanted <= seen


def test_deploy_upload_tolerates_class_b_only_via_klasse():
    wf = _workflow("deploy.yml")
    upload = wf["jobs"]["upload"]
    steps = {s.get("id"): s for s in upload["steps"] if s.get("id")}
    assert "upload.sh" in steps["upload"]["run"] and "tee" in steps["upload"]["run"]
    assert "pipefail" in steps["upload"]["run"]
    assert "k_upload.outputs.retry != 'true'" in steps["smoke"]["if"]
    assert "retry" in upload["outputs"]
    for job in ("check", "aufraeumen"):
        assert "needs.upload.outputs.retry != 'true'" in wf["jobs"][job]["if"]
    assert wf["jobs"]["check"]["with"]["attempt"] == "${{ inputs.attempt || '1' }}"
    assert "attempt" in wf[True]["workflow_dispatch"]["inputs"]
    # Build (Prüfbericht) bleibt ohne continue-on-error: Klasse A, sofort rot
    assert all("continue-on-error" not in s for s in wf["jobs"]["build"]["steps"])
    assert "continue-on-error" not in wf["jobs"]["build"]


def test_pipeline_withholds_texts_only_after_exit_3():
    wf = _workflow("pipeline.yml")
    steps = {s.get("name", ""): s for s in wf["jobs"]["run"]["steps"]}
    run = steps["Export prüfen"]["run"]
    first, second = run.index("--text-findings"), run.index("verify --withhold-texts")
    assert first < run.index('[ "$rc" -eq 3 ]') < run.index("--snapshots-from") < second
    assert "--withhold-texts texte-zurueckhalten.json" in run[run.index("--snapshots-from") :]
    assert "monitor analyze" in run and "--text-findings" not in run[second:]
    assert "PARL_API_KEY" not in str(steps["Export prüfen"].get("env"))  # nichts neu laden
    melden = steps["Zurückgehaltene Texte melden"]
    assert melden["if"] == "steps.checks.outcome == 'success'"
    assert "texte-zurueckgehalten-$COUNCIL" in melden["run"]
    dispatch = wf[True]["workflow_dispatch"]["inputs"]
    assert {"refresh", "gate", "only_if_changed"} <= set(dispatch)
    assert dispatch["gate"]["default"] is True
    assert '[[ "$REFRESH" =~ ^[0-9\\ ]*$ ]]' in steps["Pipeline ausführen"]["run"]


def _run_pipeline_step(tmp_path, code, command="build", release=False):
    """Schritt «Pipeline ausführen» mit einem uv, das last_run.json schreibt und mit code endet."""
    steps = _workflow("pipeline.yml")["jobs"]["run"]["steps"]
    script = next(s["run"] for s in steps if s.get("name") == "Pipeline ausführen")
    (tmp_path / "bin").mkdir()
    uv = tmp_path / "bin" / "uv"
    seen = "[ ! -e data/last_run.json ] || echo ALT\n"
    uv.write_text(f"#!/bin/bash\n{seen}echo neu > data/last_run.json\nexit {code}\n", "utf-8")
    uv.chmod(0o755)
    (tmp_path / "data" / "previous" / "nr").mkdir(parents=True)
    last = tmp_path / "data" / "last_run.json"
    last.write_text("alt", "utf-8")
    if release:
        (tmp_path / "data/previous/nr/RELEASE").write_text("daten-nr-leg53-x\n", "utf-8")
    env = {"PATH": f"{uv.parent}:{os.environ['PATH']}", "COMMAND": command, "COUNCIL": "nr",
           "SESSION": "x", "LEGISLATURE": "53", "REFRESH": "5301", "ALLOW_EMPTY": "",
           "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md")}  # fmt: skip
    run = subprocess.run(
        ["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert "ALT" not in run.stdout  # nie die Datei eines früheren Schritts
    return run, last.exists()


def test_pipeline_nothing_to_compute_is_green_without_last_run(tmp_path):
    run, last = _run_pipeline_step(tmp_path, 4)
    assert run.returncode == 0 and not last
    assert "::notice title=Nichts zu rechnen::NR, Legislatur 53" in run.stdout
    assert "Nichts zu rechnen" in (tmp_path / "summary.md").read_text("utf-8")


def test_pipeline_nothing_to_compute_with_a_release_is_red(tmp_path):
    run, last = _run_pipeline_step(tmp_path, 4, release=True)
    assert run.returncode == 1 and not last and "daten-nr-leg53-x" in run.stdout


@pytest.mark.parametrize(
    ("code", "command"), [(0, "build"), (1, "build"), (2, "build"), (3, "build"), (4, "run")]
)
def test_pipeline_other_exit_codes_unchanged(tmp_path, code, command):
    run, last = _run_pipeline_step(tmp_path, code, command)
    assert run.returncode == code and last and "Nichts zu rechnen" not in run.stdout


def test_pipeline_steps_after_the_run_need_last_run_or_a_failure():
    """Ohne data/last_run.json (Exit 4) läuft danach kein Schritt: Jede Bedingung verlangt die
    Datei, etwas, das nur mit ihr entsteht, oder einen Fehler."""
    jobs = _workflow("pipeline.yml")["jobs"]
    steps = jobs["run"]["steps"]
    start = [s.get("name") for s in steps].index("Pipeline ausführen")
    needs = ("hashFiles('data/last_run.json') != ''", "steps.meta.outputs.tag != ''",
             "steps.checks.outcome == 'success'", "hashFiles('stoerung-befunde/*.json') != ''",
             "hashFiles('pruefbericht-textbefunde/**') != ''", "failure()",
             "steps.diagnose.outcome != 'skipped'")  # fmt: skip
    for step in steps[start + 1 :]:
        assert any(n in str(step.get("if")) for n in needs), step
    assert "needs.run.outputs.tag != ''" in jobs["release"]["if"]


def test_nothing_to_compute_counts_as_green_data_job():
    """Zeitplan mit nur solchen Datenläufen: Website erneuert checkedAt, Störung schliesst sich."""
    from deploy.entscheid import data_jobs
    from deploy.stoerung import load_config, observe

    jobs = [{"name": f"nr Legislatur 53 / {n}", "status": "completed", "conclusion": c}
            for n, c in (("run", "success"), ("release", "skipped"))]  # fmt: skip
    assert data_jobs(jobs) == 1
    (obs,) = observe(load_config(), "zeitplan.yml", jobs, [])
    assert (obs.scope, obs.state) == ("zeitplan-nr", "ok")


def test_ueberwachung_has_no_issue_rights_and_passes_attempt():
    wf = _workflow("ueberwachung.yml")
    assert set(wf["jobs"]) == {"site"}
    assert "attempt" in wf[True]["workflow_call"]["inputs"]
    assert "attempt" in wf[True]["workflow_dispatch"]["inputs"]
    nach = _workflow("nachversuch.yml")
    assert nach["jobs"]["ueberwachung"]["with"]["attempt"] == "2"
    # Wartet höchstens metanet.max_wait_hours (Statusseite von Metanet), sonst retry_minutes
    from deploy.stoerung import load_config

    cfg = load_config()
    wait = max(cfg["metanet"]["max_wait_hours"] * 60, cfg["retry_minutes"])
    assert wait + 10 <= nach["jobs"]["warten"]["timeout-minutes"] <= wait + 30
    assert "DEPLOY_PAUSED" in str(nach["jobs"]["warten"]["steps"][-1]["env"])
    assert nach["concurrency"]["cancel-in-progress"] is False


def test_texte_and_inhalte_check_texts_before_commit():
    texte = _workflow("texte.yml")["jobs"]["erzeugen"]["steps"]
    names = [s.get("name", "") for s in texte]
    m1 = names.index("KI-Texte mit checks prüfen")
    assert names.index("Prüfen wie die CI (Befunde der Texte)") < m1
    # Review R5: nach K18 und dem Nachrechnen, damit checks die endgültigen Dateien sieht
    assert names.index("Direkt nur Geschäfte der Freigabeliste (K18)") < m1
    assert names.index("Befunde mit dem Code des neusten main nachrechnen") < m1
    assert names.index("Änderungen als Patch") == m1 + 1  # checks texts zuletzt vor dem Patch
    run = texte[m1]["run"]
    assert "checks texts" in run and "textbefunde neu" in run and "git checkout" in run
    assert texte[m1]["if"] == "inputs.mode == 'run'"  # auch bei publish pr: Branch ist öffentlich
    inhalte = _workflow("inhalte.yml")["jobs"]["pruefen"]["steps"]
    names = [s.get("name", "") for s in inhalte]
    m1 = names.index("KI-Texte mit checks prüfen")
    assert names.index("KI-Texte übernehmen und prüfen") < m1 < names.index("Nur erlaubte Dateien")
    assert "--fail" in inhalte[m1]["run"]


def test_nachkontrolle_monthly_per_council_without_cache():
    wf = _workflow("nachkontrolle.yml")
    text = (ROOT / ".github" / "workflows" / "nachkontrolle.yml").read_text("utf-8")
    assert wf[True]["schedule"] == [{"cron": "30 1 1 * *"}]
    assert {"rat", "sessions", "attempt"} <= set(wf[True]["workflow_dispatch"]["inputs"])
    job = wf["jobs"]["rat"]
    assert job["permissions"] == {"contents": "read"} and job["timeout-minutes"] == 90
    assert job["name"] == "Nachkontrolle ${{ matrix.council }}"
    assert set(re.findall(r"secrets\.(\w+)", text)) == {"PARL_API_KEY"}
    assert not any("actions/cache" in s.get("uses", "") for s in wf["jobs"]["rat"]["steps"])
    steps = {s.get("id"): s for s in job["steps"] if s.get("id")}
    assert "monitor recheck" in steps["recheck"]["run"] and "--baseline baseline" in steps[
        "recheck"]["run"]  # fmt: skip
    assert 'deploy releases website --council "$COUNCIL"' in steps["baseline"]["run"]
    artifacts = [s["with"]["name"] for s in job["steps"] if "upload-artifact" in s.get("uses", "")]
    assert artifacts == ["nachkontrolle-${{ matrix.council }}",
                         "stoerung-nachkontrolle-${{ matrix.council }}"]  # fmt: skip


def test_recheck_ignores_business_changes():
    import yaml

    schedule = yaml.safe_load((ROOT / "config" / "schedule.yaml").read_text("utf-8"))
    assert "businesses" not in schedule["recheck"]["exit_on"]
    assert schedule["version"] == "1.5.0"


# --- Befunde des Reviews (R2, R4, R9, R10) --------------------------------------------------------


def _befund_uploads(job: dict) -> list[dict]:
    return [
        s
        for s in job.get("steps") or []
        if "upload-artifact" in s.get("uses", "") and "stoerung-befunde" in s["with"]["path"]
    ]


def test_every_job_writing_befunde_uploads_them():
    """R2: Ein Job, der Befunde schreibt (deploy klasse, textbefunde --befund), lädt sie als
    Artefakt stoerung-* hoch; sonst sieht der Job «Störungen» nur einen grünen Job. Namen
    eindeutig pro Workflow."""
    for name, wf, _ in _all_workflows():
        names = []
        for job_id, job in wf["jobs"].items():
            runs = " ".join(str(s.get("run", "")) for s in job.get("steps") or [])
            writes = (
                "deploy klasse" in runs
                or "--befund stoerung-befunde" in runs
                or "deploy metanet termine" in runs
                or "--gate " in runs
                or "deploy parlament --befunde" in runs
            )
            uploads = _befund_uploads(job)
            assert bool(uploads) == writes, (name, job_id)
            for step in uploads:
                assert step["with"]["name"].startswith("stoerung-"), (name, job_id)
                assert "!cancelled()" in step["if"], (name, job_id)
                assert "hashFiles('stoerung-befunde/*.json')" in step["if"], (name, job_id)
                names.append(step["with"]["name"])
        assert len(names) == len(set(names)), name
    upload = _workflow("deploy.yml")["jobs"]["upload"]
    (step,) = _befund_uploads(upload)
    assert step["with"]["name"] == "stoerung-website-upload"
    steps = upload["steps"]
    assert steps.index(step) > max(i for i, s in enumerate(steps) if "deploy klasse" in
                                   str(s.get("run", "")))  # fmt: skip
    # Kein Secret im Schritt, der die Befunde hochlädt (Job mit Hosting-Zugang)
    assert "env" not in step and "secrets." not in json.dumps(step)


def test_class_b_upload_without_artifact_would_count_as_ok():
    """R2, Gegenprobe: Ohne Befund wertet observe den grünen Job «upload» als ok (schliesst ein
    offenes Issue); mit Befund retry folgt der Nachversuch."""
    from deploy import stoerung as st

    cfg = st.load_config()
    green = [{"name": "upload", "status": "completed", "conclusion": "success", "steps": []}]
    (without,) = st.observe(cfg, "deploy.yml", green, [])
    assert without.state == "ok"
    befund = {"scope": "website-upload", "state": "retry", "reason": "hosting", "label": "",
              "details": [], "retry_inputs": {}}  # fmt: skip
    (with_befund,) = st.observe(cfg, "deploy.yml", green, [befund])
    assert with_befund.state == "retry"


def test_fixed_slot_freshness_after_upload_not_in_schedule():
    """R4: Der Zeitplan prüft die Website nur um 07:00 (wie vor M8), «Website» startet so nach
    13:30 und 20:30 ohne Wartezeit. Die Frische pro Rat für jeden Termin prüft der Job check
    nach dem Upload, mit dem Start des Zeitplan-Laufs."""
    zeitplan = _workflow("zeitplan.yml")["jobs"]["ueberwachung"]
    assert zeitplan["if"] == "always() && inputs.slot == '07:00'"
    check = _workflow("deploy.yml")["jobs"]["check"]
    start = " ".join(check["with"]["schedule_start"].split())
    event = "github.event.workflow_run"
    assert start == (f"${{{{ github.event_name == 'workflow_run' && {event}.name == 'Zeitplan' "
                     f"&& {event}.run_started_at || '' }}}}")  # fmt: skip
    mon = _workflow("ueberwachung.yml")
    assert mon[True]["workflow_call"]["inputs"]["schedule_start"]["default"] == ""
    step = next(s for s in mon["jobs"]["site"]["steps"] if s.get("name") == "Frische pro Rat")
    assert step["env"]["SCHEDULE_START"] == "${{ inputs.schedule_start }}"
    assert '--schedule-start "$SCHEDULE_START"' in step["run"]
    assert "inputs.schedule_start" not in step["run"]  # nur über env (Template-Injection)


def test_pipeline_keeps_first_report_and_names_per_legislature():
    """R9: Erster Prüfbericht mit Textbefunden als Artefakt, auch bei grünem Lauf. R10: Befund
    und Artefakte mit Legislatur (zwei Einträge desselben Rats beim Legislaturwechsel)."""
    steps = _workflow("pipeline.yml")["jobs"]["run"]["steps"]
    names = [s.get("name", "") for s in steps]
    uploads = [s for s in steps if "upload-artifact" in s.get("uses", "")]
    (first,) = [s for s in uploads if "pruefbericht-textbefunde/" in s["with"]["path"]]
    assert names.index("Export prüfen") < steps.index(first)
    assert first["if"] == "${{ !cancelled() && hashFiles('pruefbericht-textbefunde/**') != '' }}"
    assert "failure" not in first["if"] and "texte-zurueckhalten.json" in first["with"]["path"]
    leg = "${{ inputs.council }}-leg${{ inputs.legislature || 'x' }}"
    assert first["with"]["name"] == f"pruefbericht-textbefunde-{leg}"
    (befunde,) = [s for s in steps if s in _befund_uploads({"steps": steps})]
    assert befunde["with"]["name"] == f"stoerung-texte-zurueckgehalten-{leg}"
    melden = steps[names.index("Zurückgehaltene Texte melden")]
    assert '--legislature "$LEGISLATURE"' in melden["run"]
    assert melden["env"]["LEGISLATURE"] == "${{ inputs.legislature }}"


# --- Statusseite von Metanet (M17) ------------------------------------------------------------


def _metanet_steps():
    for name, wf, _ in _all_workflows():
        for job_id, job in wf["jobs"].items():
            for step in job.get("steps") or []:
                yield name, job_id, job, step


def test_metanet_secrets_only_in_env_of_masking_steps():
    """Die beiden Secrets nur als env der Schritte, die deploy/metanet.py aufrufen (maskiert dort
    Werte und Teile, ::add-mask::), nie im Text eines Befehls, nie mit secrets: inherit."""
    seen = set()
    for name, job_id, _job, step in _metanet_steps():
        env = step.get("env") or {}
        uses = [k for k in METANET_SECRETS if f"secrets.{k}" in json.dumps(step)]
        if not uses:
            continue
        assert set(uses) == set(METANET_SECRETS), (name, job_id, step.get("name"))
        for key in METANET_SECRETS:
            assert env.get(key) == f"${{{{ secrets.{key} }}}}", (name, step.get("name"))
        run = step.get("run", "")
        assert "secrets." not in run and "$METANET_" not in run, (name, step.get("name"))
        assert "deploy metanet abfragen" in run or (
            "deploy klasse" in run and "--metanet" in run
        ), (name, step.get("name"))
        seen.add((name, job_id))
    assert {("ueberwachung.yml", "site"), ("deploy.yml", "upload"), ("pruefen.yml", "metanet")} \
        <= seen  # fmt: skip
    for name, _wf, text in _all_workflows():
        assert "secrets: inherit" not in text, name


def test_metanet_masks_before_any_output():
    """deploy/metanet.py gibt zuerst die Masken aus, danach erst Zeilen zum Stand."""
    import inspect

    from deploy import __main__ as cli

    for fn, inner in ((cli._metanet, "_metanet_run("), (cli._metanet_active, "_metanet_fresh(")):
        src = inspect.getsource(fn)
        assert src.index("mask_lines") < src.index(inner), fn.__name__
        # Masken vor dem try: auch ein unerwarteter Fehler gibt keinen Wert aus (Review R2)
        assert src.index("mask_lines") < src.index("try:"), fn.__name__
    for fn in (cli._metanet_run, cli._metanet_fresh):
        assert "mask_lines" not in inspect.getsource(fn)


def test_metanet_steps_tolerant_and_short():
    for _name, _job_id, job, step in _metanet_steps():
        if "deploy metanet abfragen" not in step.get("run", ""):
            continue
        assert step.get("continue-on-error") is True or job.get("continue-on-error") is True
        assert step["timeout-minutes"] == 1 and step["run"].startswith("timeout 20 python3")
    for name in ("ueberwachung.yml", "pruefen.yml"):
        jobs = _workflow(name)["jobs"]
        uploads = [s for j in jobs.values() for s in j.get("steps", [])
                   if s.get("with", {}).get("name") == "metanet-status"]  # fmt: skip
        (up,) = uploads
        assert up["with"]["retention-days"] <= 2 and "configured == 'true'" in up["if"]
        assert up["with"]["path"] == "${{ runner.temp }}/metanet/metanet.json"
    # Upload-Job lädt den Stand nicht als Artefakt (Name eindeutig pro Lauf: Job check)
    upload = _workflow("deploy.yml")["jobs"]["upload"]
    assert not [s for s in upload["steps"] if s.get("with", {}).get("name") == "metanet-status"]


def test_metanet_gate_skips_upload_and_checks():
    upload = _workflow("deploy.yml")["jobs"]["upload"]
    steps = upload["steps"]
    ids = [s.get("id") for s in steps]
    assert ids.index("metanet") < ids.index("upload")
    assert "--gate website-upload" in steps[ids.index("metanet")]["run"]
    assert {"deploy", "config"} <= set(steps[0]["with"]["sparse-checkout"].split())
    by_name = {s.get("name"): s for s in steps}
    for name in ("lftp installieren", "Zugang einrichten", "Hochladen", "Rauchtest",
                 "Zusammenfassung"):  # fmt: skip
        assert "steps.metanet.outputs.retry != 'true'" in by_name[name]["if"], name
    assert by_name["Verschoben wegen Metanet"]["if"] == "steps.metanet.outputs.retry == 'true'"
    assert upload["outputs"]["retry"].startswith("${{ steps.metanet.outputs.retry ||")
    site = _workflow("ueberwachung.yml")["jobs"]["site"]
    names = {s.get("name"): s for s in site["steps"]}
    assert "--gate ueberwachung" in names["Metanet abfragen"]["run"]
    for name in ("Erreichbar und Datenstand", "Zertifikat", "Kennzahlen im Browser"):
        assert "steps.metanet.outputs.retry != 'true'" in names[name]["if"], name
    # Frische auch während einer Pause (Review R1), mit kurz gelesenem status.json
    assert names["Frische pro Rat"]["if"] == "${{ !cancelled() }}"
    during = names["Datenstand während Metanet-Meldung"]
    assert "steps.metanet.outputs.retry == 'true'" in during["if"]
    assert during["continue-on-error"] is True and "--max-time 20" in during["run"]
    assert "--retry" not in during["run"]
    order = [s.get("name") for s in site["steps"]]
    assert order.index("Datenstand während Metanet-Meldung") < order.index("Frische pro Rat")
    assert site["outputs"]["retry"].startswith("${{ steps.metanet.outputs.retry ||")
    termine = names["Wartung in festen Terminen"]
    assert termine["continue-on-error"] is True and "deploy metanet termine" in termine["run"]
    ups = [
        i
        for i, s in enumerate(site["steps"])
        if s.get("with", {}).get("path") == "stoerung-befunde/"
    ]
    assert site["steps"].index(termine) < ups[0]  # Befund kommt mit ins Artefakt


def test_monitoring_callers_pass_metanet_secrets():
    mon = _workflow("ueberwachung.yml")
    declared = mon[True]["workflow_call"]["secrets"]
    assert set(declared) == set(METANET_SECRETS)
    assert all(v["required"] is False for v in declared.values())
    for name, job in (("zeitplan.yml", "ueberwachung"), ("deploy.yml", "check"),
                      ("nachversuch.yml", "ueberwachung")):  # fmt: skip
        passed = _workflow(name)["jobs"][job]["secrets"]
        assert passed == {k: f"${{{{ secrets.{k} }}}}" for k in METANET_SECRETS}, name


def test_nachversuch_passes_until_only_via_env():
    nach = _workflow("nachversuch.yml")
    assert "warten_bis" in nach[True]["workflow_dispatch"]["inputs"]
    step = nach["jobs"]["warten"]["steps"][-1]
    assert step["env"]["WARTEN_BIS"] == "${{ inputs.warten_bis }}"
    assert '--until "$WARTEN_BIS"' in step["run"] and "inputs." not in step["run"]


def test_metanet_switch_and_manual_starts():
    """Review M17 R5: Notschalter METANET_MODE in jedem Schritt «Metanet abfragen»; die Website
    verschiebt einen Start von Hand (Person, force oder rollback_run, Versuch 1) nie."""
    for _name, _job_id, _job, step in _metanet_steps():
        if "deploy metanet abfragen" in step.get("run", ""):
            assert step["env"]["METANET_MODE"] == "${{ vars.METANET_MODE }}", _name
            assert "$METANET_MODE" not in step["run"]
    upload = _workflow("deploy.yml")["jobs"]["upload"]
    step = next(s for s in upload["steps"] if s.get("id") == "metanet")
    manual = step["env"]["MANUAL"]
    for part in ("github.event_name == 'workflow_dispatch'", "(inputs.attempt || '1') == '1'",
                 "github.actor != 'github-actions[bot]'", "inputs.force",
                 "inputs.rollback_run != ''"):  # fmt: skip
        assert part in manual, part
    assert '--manual "$MANUAL"' in step["run"] and "inputs." not in step["run"]


def test_metanet_klasse_steps_time_limited():
    """Review M17 R7: Schritte «… einordnen» mit --metanet fragen Metanet neu ab: höchstens
    2 Minuten (der Abruf selbst endet nach höchstens 12 Sekunden)."""
    seen = 0
    for name, _job_id, _job, step in _metanet_steps():
        run = step.get("run", "")
        if "deploy klasse" in run and "--metanet" in run:
            assert 0 < step["timeout-minutes"] <= 2, (name, step.get("name"))
            seen += 1
    assert seen == 5  # Upload, Rauchtest, drei Prüfungen der Überwachung


def test_pruefen_reports_maintenance_in_fixed_slot():
    """Review M17 R9: Prüfen wertet den Hinweis auf eine Wartung in einem festen Termin aus und
    startet «Störungen» nur bei einem Treffer."""
    from deploy.stoerung import load_config

    wf = _workflow("pruefen.yml")
    job = wf["jobs"]["metanet"]
    steps = {s.get("name"): s for s in job["steps"] if s.get("name")}
    termine = steps["Wartung in festen Terminen"]
    assert termine["id"] == "termine" and termine["continue-on-error"] is True
    assert "deploy metanet termine" in termine["run"] and "--max-time 20" in termine["run"]
    assert termine["env"] == {"SITE_URL": "${{ vars.SITE_URL }}"}  # keine Secrets
    assert job["outputs"]["termin"] == "${{ steps.termine.outputs.termin }}"
    (up,) = _befund_uploads(job)
    assert up["with"]["name"] == "stoerung-metanet-termin" and up["with"]["retention-days"] == 1
    assert job["steps"].index(termine) < job["steps"].index(up)
    st = wf["jobs"]["stoerung"]
    assert st["needs"] == "metanet" and "needs.metanet.outputs.termin == 'hint'" in st["if"]
    assert "retry_inputs" not in st["with"] and "secrets" not in st
    assert load_config()["workflows"]["pruefen.yml"] == {"jobs": []}
