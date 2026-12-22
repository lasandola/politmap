"""Upload ohne FTP, Etappe 1: Paket, Signatur und Aufräumen (deploy/paket.py)."""

import base64
import hashlib
import json
import shutil
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from deploy import paket

ROOT = Path(__file__).resolve().parent.parent
CREATED = datetime(2026, 12, 17, 19, 0, 0, tzinfo=UTC)
COMMIT = "a" * 40
TAG = "website-20261217T190000Z"
PHP = shutil.which("php")


def _site(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "fr" / "session-d’hiver").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><p>Politmap</p>", "utf-8")
    (dist / ".htaccess").write_text("Options -Indexes\n", "utf-8")
    (dist / "assets" / "app-1234.js").write_text("console.log(1)", "utf-8")
    long = "x" * 120  # länger als 100 Zeichen: GNU-Tar mit langem Namen
    (dist / "fr" / "session-d’hiver" / f"{long}.html").write_text("é", "utf-8")
    return dist


def _build(tmp_path: Path, dist: Path | None = None) -> tuple[Path, dict]:
    out = tmp_path / "paket"
    manifest = paket.build(
        dist or _site(tmp_path),
        out,
        tag=TAG,
        commit=COMMIT,
        run="123",
        fingerprint="fp1",
        created=CREATED,
    )
    return out, manifest


def test_build_writes_archive_and_manifest(tmp_path):
    out, manifest = _build(tmp_path)
    data = (out / paket.ARCHIVE).read_bytes()
    assert manifest["archive"] == {
        "name": "website.tar.gz",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    assert manifest["checks"] == "passed"
    assert manifest["count"] == 4
    assert (
        manifest["files"]["index.html"]["sha256"]
        == hashlib.sha256(b"<!doctype html><p>Politmap</p>").hexdigest()
    )
    assert (out / paket.MANIFEST).read_bytes() == paket.manifest_bytes(manifest)
    with tarfile.open(out / paket.ARCHIVE) as tar:
        names = {m.name for m in tar.getmembers() if m.isfile()}
        assert names == set(manifest["files"])
        assert all(m.mtime == int(CREATED.timestamp()) and m.uid == 0 for m in tar.getmembers())


def test_build_is_reproducible(tmp_path):
    dist = _site(tmp_path)
    a = paket.build(
        dist, tmp_path / "a", tag=TAG, commit=COMMIT, run="1", fingerprint="f", created=CREATED
    )
    b = paket.build(
        dist, tmp_path / "b", tag=TAG, commit=COMMIT, run="1", fingerprint="f", created=CREATED
    )
    assert a == b
    assert (tmp_path / "a" / paket.ARCHIVE).read_bytes() == (
        tmp_path / "b" / paket.ARCHIVE
    ).read_bytes()


@pytest.mark.parametrize(
    "name",
    [
        "pruefung.json",
        ".pruefung.json",
        "pruefung.json.tmp",
        ".politmap-deploy",
        ".well-known/x",
        "cgi-bin/a",
    ],
)
def test_build_refuses_paths_of_the_hosting(tmp_path, name):
    dist = _site(tmp_path)
    (dist / name).parent.mkdir(parents=True, exist_ok=True)
    (dist / name).write_text("x")
    with pytest.raises(ValueError, match="gehört dem Hosting"):
        _build(tmp_path, dist)


def test_build_refuses_symlinks_and_missing_index(tmp_path):
    dist = _site(tmp_path)
    (dist / "link").symlink_to(dist / "index.html")
    with pytest.raises(ValueError, match="Verknüpfung"):
        _build(tmp_path, dist)
    (dist / "link").unlink()
    (dist / "index.html").unlink()
    with pytest.raises(ValueError, match="index.html fehlt"):
        _build(tmp_path, dist)


def test_build_leaves_out_files_only_for_logged_in_editors(tmp_path):
    dist = _site(tmp_path)
    (dist / "redaktion" / "quellen" / "ki-texte").mkdir(parents=True)
    (dist / "redaktion" / "index.php").write_text("<?php")
    (dist / "redaktion" / "ki-texte.json").write_text("{}")
    (dist / "redaktion" / "quellen" / "5216.json").write_text("{}")
    (dist / "redaktion" / "quellen" / "ki-texte" / "5216.json").write_text("{}")
    out, manifest = _build(tmp_path, dist)
    assert "redaktion/index.php" in manifest["files"]
    assert manifest["omitted"] == [
        "redaktion/ki-texte.json",
        "redaktion/quellen/5216.json",
        "redaktion/quellen/ki-texte/5216.json",
    ]
    with tarfile.open(out / paket.ARCHIVE) as tar:
        names = set(tar.getnames())
    assert not any(n.startswith("redaktion/quellen") or n.endswith("ki-texte.json") for n in names)


@pytest.mark.parametrize("rel", ["../x", "/x", "a//b", "a/./b", "a\\b", "a\nb"])
def test_check_path_refuses_escapes(rel):
    with pytest.raises(ValueError):
        paket.check_path(rel)


def test_build_refuses_bad_tag_or_commit(tmp_path):
    dist = _site(tmp_path)
    with pytest.raises(ValueError, match="Tag"):
        paket.build(
            dist,
            tmp_path / "o",
            tag="daten-nr-leg52-20261217T190000Z",
            commit=COMMIT,
            run="1",
            fingerprint="f",
            created=CREATED,
        )
    with pytest.raises(ValueError, match="Commit"):
        paket.build(
            dist, tmp_path / "o", tag=TAG, commit="main", run="1", fingerprint="f", created=CREATED
        )


def test_seed_from_secret_never_echoes_value():
    with pytest.raises(ValueError) as err:
        paket.seed_from_secret("geheim!!")
    assert "geheim" not in str(err.value)
    with pytest.raises(ValueError, match="32 Bytes"):
        paket.seed_from_secret(base64.b64encode(b"kurz").decode())


def test_prune_keeps_newest_and_ignores_other_releases():
    lines = [f"{i} website-2026121{i}T070000Z" for i in range(1, 8)]
    lines += ["99 daten-nr-leg52-20261201T070000Z", "98 website-kaputt"]
    assert paket.prune(lines, keep=5) == [
        "1 website-20261211T070000Z",
        "2 website-20261212T070000Z",
    ]
    assert paket.prune(lines[:3], keep=5) == []


# Zusammenspiel mit dem Hosting: Schlüssel aus deploy/website-schluessel.php, Signatur mit
# openssl (wie im Job «paket»), Prüfung und Entpacken mit PHP (sodium, PharData).
@pytest.mark.skipif(PHP is None or shutil.which("openssl") is None, reason="php oder openssl fehlt")
def test_signature_and_archive_work_with_php(tmp_path):
    keydir = tmp_path / "zeitplan"
    keydir.mkdir()
    gen = tmp_path / "gen.php"
    gen.write_text(
        "<?php define('WEBSITE_SCHLUESSEL_TEST', true);"
        f"require {json.dumps(str(ROOT / 'deploy' / 'website-schluessel.php'))};"
        f"exit(main([], {json.dumps(str(keydir))}));"
    )
    res = subprocess.run([PHP, str(gen)], capture_output=True, text=True, check=True)
    lines = [line for line in res.stdout.splitlines() if line.strip()]
    seed = lines[lines.index(next(x for x in lines if x.startswith("Geheimer"))) + 1]
    public = (keydir / ".website-public-key").read_text().strip()
    assert (keydir / ".website-public-key").stat().st_mode & 0o777 == 0o600
    # Zweiter Aufruf ohne --neu bricht ab und lässt den Schlüssel stehen.
    again = subprocess.run([PHP, str(gen)], capture_output=True, text=True)
    assert again.returncode == 1
    assert (keydir / ".website-public-key").read_text().strip() == public

    out, manifest = _build(tmp_path)
    assert paket.sign(out, seed) == public
    verify = tmp_path / "verify.php"
    verify.write_text(
        "<?php [$_, $dir, $pub] = $argv;"
        '$m = file_get_contents("$dir/manifest.json");'
        '$s = base64_decode(trim(file_get_contents("$dir/manifest.sig")), true);'
        "$ok = sodium_crypto_sign_verify_detached($s, $m, base64_decode($pub, true));"
        "$bad = sodium_crypto_sign_verify_detached($s, $m . ' ', base64_decode($pub, true));"
        '(new PharData("$dir/website.tar.gz"))->extractTo("$dir/x", null, true);'
        "echo json_encode(['ok' => $ok, 'bad' => $bad]);"
    )
    res = subprocess.run(
        [PHP, str(verify), str(out), public], capture_output=True, text=True, check=True
    )
    assert json.loads(res.stdout) == {"ok": True, "bad": False}
    for rel, entry in manifest["files"].items():
        data = (out / "x" / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], rel


def test_workflow_job_paket_is_isolated():
    import yaml

    text = (ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    job = jobs["paket"]
    assert job["environment"] == "paket"
    assert job["continue-on-error"] is True
    assert job["permissions"] == {"contents": "write", "actions": "read"}
    assert job["needs"] == ["decide", "build"]
    assert "refs/heads/main" in job["if"] and "needs.build.result == 'success'" in job["if"]
    assert "vars.SITE_URL != ''" in job["if"]
    create = next(s for s in job["steps"] if s.get("name") == "Release anlegen")["run"]
    assert "--prerelease" in create and "--latest=false" in create
    # Das Secret steht nur als env im Schritt «Signieren», nie in einem Befehl.
    steps = [s for s in job["steps"] if "WEBSITE_SIGN_KEY" in json.dumps(s)]
    assert [s["name"] for s in steps] == ["Signieren"]
    assert "secrets.WEBSITE_SIGN_KEY" not in steps[0]["run"]
    # Etappe 3: auch Läufe nur mit status.json und Rollbacks ergeben ein Paket.
    assert (
        "needs.decide.outputs.mode == 'status'" in job["if"] and "inputs.rollback_run" in job["if"]
    )
    unpack = next(s for s in job["steps"] if s.get("name", "").startswith("Neustes Paket"))["run"]
    assert "deploy paket auspacken" in unpack and "status/data/status.json" in unpack
    # Der Rauchtest wartet mit UPLOAD_WEG=paket auf die Abholung, FTP-Schritte nur ohne.
    upload = jobs["upload"]
    assert "paket" in upload["needs"]
    for step in upload["steps"]:
        if step.get("name") in ("lftp installieren", "Zugang einrichten", "Hochladen"):
            assert "env.UPLOAD_WEG == 'ftp'" in step["if"], step["name"]
    for name, other in jobs.items():
        if name != "paket":
            assert "WEBSITE_SIGN_KEY" not in json.dumps(other), name
            assert (other.get("permissions") or {}).get("contents") != "write", name
    # «Störungen» und ihre Regeln kennen den Job nicht: Etappe 1 färbt nichts rot.
    assert "paket" not in jobs["stoerung"]["needs"]


def test_unpack_and_repack_with_base_keeps_private_files(tmp_path):
    dist = _site(tmp_path)
    (dist / "redaktion").mkdir()
    (dist / "redaktion" / "ki-texte.json").write_text("{}", "utf-8")
    out, base = _build(tmp_path, dist)
    assert base["privateRun"] == 123 and base["omitted"] == ["redaktion/ki-texte.json"]
    dest = tmp_path / "entpackt"
    assert paket.unpack(out, dest)["tag"] == TAG
    assert not (dest / "redaktion").exists()  # nicht im öffentlichen Paket
    (dest / "index.html").write_text("neu", "utf-8")
    again = paket.build(
        dest,
        tmp_path / "paket2",
        tag="website-20261219T080000Z",
        commit=COMMIT,
        run="999",
        fingerprint="fp1",
        created=CREATED,
        base=base,
    )
    assert again["omitted"] == ["redaktion/ki-texte.json"] and again["privateRun"] == 123
    assert again["run"] == 999


def test_unpack_refuses_tampered_package(tmp_path):
    out, _ = _build(tmp_path)
    archive = out / paket.ARCHIVE
    archive.write_bytes(archive.read_bytes() + b"x")
    with pytest.raises(ValueError):
        paket.unpack(out, tmp_path / "x")
