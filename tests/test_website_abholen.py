"""Upload ohne FTP, Etappe 2: Abholskript im Probemodus (deploy/website-abholen.php).

Baut ein echtes Paket mit deploy/paket.py, signiert es mit einem Schlüssel aus
deploy/website-schluessel.php und lässt das Abholskript es über eine nachgestellte
GitHub-Schnittstelle (Dateien statt HTTP) holen, prüfen, ablegen und mit der Website vergleichen.
Ohne PHP oder openssl übersprungen.
"""

import base64
import json
import shutil
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from deploy import paket

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "deploy" / "website-abholen.php"
KEYGEN = ROOT / "deploy" / "website-schluessel.php"
PHP = shutil.which("php")
API = "https://api.github.com/repos/lasandola/politmap"

pytestmark = pytest.mark.skipif(
    PHP is None or shutil.which("openssl") is None, reason="php oder openssl fehlt"
)


def _keys(zeitplan: Path) -> str:
    gen = zeitplan.parent / "gen.php"
    gen.write_text(
        "<?php define('WEBSITE_SCHLUESSEL_TEST', true);"
        f"require {json.dumps(str(KEYGEN))}; exit(main([], {json.dumps(str(zeitplan))}));"
    )
    out = subprocess.run([PHP, str(gen)], capture_output=True, text=True, check=True).stdout
    lines = [x for x in out.splitlines() if x.strip()]
    return lines[lines.index(next(x for x in lines if x.startswith("Geheimer"))) + 1]


class Hosting:
    """Ordner wie auf dem Hosting und eine nachgestellte GitHub-Schnittstelle."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.zeitplan = tmp / "zeitplan"
        self.site = tmp / "site"
        self.gh = tmp / "github"
        for d in (self.zeitplan, self.site, self.gh):
            d.mkdir()
        (self.zeitplan / ".zeitplan-token").write_text("test-token\n")
        (self.zeitplan / ".politmap-site-dir").write_text(f"{self.site}\n")
        self.seed = _keys(self.zeitplan)
        self.routes: dict[str, str] = {}
        self.releases: list[dict] = []
        self.calls: list[str] = []

    def dist(self, name: str, files: dict[str, str]) -> Path:
        d = self.tmp / name
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, "utf-8")
        return d

    def publish(
        self, dist: Path, tag: str, run: int = 77, artifact: bool = True, seed: str | None = None
    ) -> dict:
        out = self.gh / tag
        stamp = datetime.strptime(tag[8:], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        manifest = paket.build(
            dist, out, tag=tag, commit="b" * 40, run=str(run), fingerprint="fp", created=stamp
        )
        paket.sign(out, seed or self.seed)
        assets = []
        for i, name in enumerate(["website.tar.gz", "manifest.json", "manifest.sig"]):
            url = f"{API}/releases/assets/{tag}-{i}"
            self.routes[url] = str(out / name)
            assets.append({"name": name, "url": url})
        self.releases.insert(0, {"tag_name": tag, "draft": False, "assets": assets})
        if artifact:
            zpath = self.gh / f"artefakt-{run}.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                for p in sorted(dist.rglob("*")):
                    if p.is_file():
                        z.write(p, p.relative_to(dist).as_posix())
            listing = self.gh / f"artifacts-{run}.json"
            listing.write_text(
                json.dumps(
                    {
                        "artifacts": [
                            {
                                "expired": False,
                                "archive_download_url": f"{API}/actions/artifacts/{run}/zip",
                            }
                        ]
                    }
                )
            )
            listing_url = f"{API}/actions/runs/{run}/artifacts?name=website&per_page=10"
            self.routes[listing_url] = str(listing)
            self.routes[f"{API}/actions/artifacts/{run}/zip"] = str(zpath)
        return manifest

    def run(self, *args: str) -> tuple[int, dict, str]:
        page1 = self.gh / "releases-1.json"
        page1.write_text(json.dumps(self.releases))
        (self.gh / "empty.json").write_text("[]")
        routes = {**self.routes, f"{API}/releases?per_page=100&page=1": str(page1)}
        for n in range(2, 11):
            routes[f"{API}/releases?per_page=100&page={n}"] = str(self.gh / "empty.json")
        driver = self.tmp / "driver.php"
        driver.write_text(
            "<?php define('WEBSITE_ABHOLEN_TEST', true);"
            f"require {json.dumps(str(SCRIPT))};"
            f"$routes = json_decode({json.dumps(json.dumps(routes))}, true);"
            "$calls = [];"
            "$http = function (string $url, string $accept, string $token, ?string $file = null,"
            " int $max = 0) use ($routes, &$calls) {"
            "  $calls[] = $url;"
            "  if ($token !== 'test-token') { return [401, '']; }"
            "  if (!isset($routes[$url])) { return [404, '']; }"
            "  if ($file !== null) { copy($routes[$url], $file); return [200, '']; }"
            "  return [200, file_get_contents($routes[$url])];"
            "};"
            f"$code = main($argv, {json.dumps(str(self.zeitplan))}, $http);"
            "file_put_contents('php://stderr', json_encode($calls));"
            "exit($code);"
        )
        res = subprocess.run(
            [PHP, "-d", "memory_limit=256M", str(driver), *args],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.calls = json.loads(res.stderr.splitlines()[-1]) if res.stderr.strip() else []
        state = json.loads((self.zeitplan / "abholung.json").read_text())
        return res.returncode, state, res.stdout


SITE = {
    "index.html": "<!doctype html><p>Politmap</p>",
    ".htaccess": "Options -Indexes\n",
    "assets/app-1.js": "console.log(1)",
    "data/status.json": '{"commit": "b"}',
    "redaktion/index.php": "<?php",
    "redaktion/ki-texte.json": '{"texte": 1}',
    "redaktion/quellen/5216.json": '{"quelle": 1}',
    "redaktion/quellen/ki-texte/5216.json": '{"details": 1}',
}


def _live(h: Hosting, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (h.site / rel).parent.mkdir(parents=True, exist_ok=True)
        (h.site / rel).write_text(text, "utf-8")


def test_probe_fetches_verifies_and_compares(tmp_path):
    h = Hosting(tmp_path)
    _live(h, {**SITE, "data/status.json": '{"commit": "alt"}'})
    (h.site / "pruefung.json").write_text("{}")
    h.publish(h.dist("d1", SITE), "website-20261217T204213Z")
    code, state, out = h.run()
    assert code == 0, out
    assert state["result"] == "neu" and state["ok"] is True
    assert state["tag"] == "website-20261217T204213Z"
    assert state["compare"]["same"] == 4 and state["compare"]["different"] == 1
    assert state["compare"]["examples"] == ["anders: data/status.json"]
    assert state["redaktion"] == "geholt"
    version = h.zeitplan / "versionen" / "website-20261217T204213Z"
    assert (version / "index.html").read_text() == SITE["index.html"]
    assert (version / "redaktion" / "ki-texte.json").read_text() == SITE["redaktion/ki-texte.json"]
    assert (version / "redaktion" / "quellen" / "5216.json").is_file()
    assert (version / "redaktion" / "quellen" / "ki-texte" / "5216.json").is_file()
    # Probemodus: Website unverändert, öffentliche Fassung ohne Fehlerzähler.
    assert (h.site / "data" / "status.json").read_text() == '{"commit": "alt"}'
    public = json.loads((h.site / "abholung.json").read_text())
    assert public["mode"] == "probe" and "failures" not in public and "refusedTag" not in public
    assert not [p for p in (h.zeitplan / "versionen").iterdir() if p.name.startswith(".")]

    # Zweiter Durchgang ohne neues Paket: nichts laden.
    code, state, _ = h.run()
    assert code == 0 and state["result"] == "unverändert" and state["ok"] is True


def test_refuses_package_with_wrong_signature_once(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    other = base64.b64encode(bytes(range(32))).decode()
    h.publish(h.dist("d1", SITE), "website-20261217T204213Z", seed=other)
    code, state, _ = h.run()
    assert code == 1
    assert state["result"] == "verworfen" and state["message"] == "Signatur ungültig"
    assert not (h.zeitplan / "versionen" / "website-20261217T204213Z").exists()
    # Dasselbe Paket wird nicht noch einmal geladen und meldet keinen neuen Fehler.
    code, state, _ = h.run()
    assert code == 0 and state["result"] == "verworfen"


def test_refuses_tampered_archive(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    h.publish(h.dist("d1", SITE), "website-20261217T204213Z")
    archive = h.gh / "website-20261217T204213Z" / "website.tar.gz"
    archive.write_bytes(archive.read_bytes()[:-10] + b"0123456789")
    code, state, _ = h.run()
    assert code == 1 and state["message"] == "Prüfsumme des Pakets falsch"


def test_missing_artifact_keeps_probe_green(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    h.publish(h.dist("d1", SITE), "website-20261217T204213Z", artifact=False)
    code, state, _ = h.run()
    assert code == 0 and state["result"] == "neu"
    assert state["redaktion"] == "nicht verfügbar"


def test_network_errors_mail_only_on_third_and_every_twelfth(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    (h.zeitplan / ".zeitplan-token").write_text("falsch\n")
    codes = []
    for _ in range(15):
        code, state, _ = h.run()
        codes.append(code)
    assert state["result"] == "fehler" and state["failures"] == 15
    assert [i + 1 for i, c in enumerate(codes) if c] == [3, 12]


def test_keeps_newest_three_versions(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    for hour in range(10, 15):
        h.publish(h.dist(f"d{hour}", SITE), f"website-20261217T{hour}0000Z", run=hour)
        code, state, _ = h.run()
        assert code == 0 and state["result"] == "neu"
    versions = h.zeitplan / "versionen"
    names = sorted(p.name for p in versions.iterdir())
    kept = [f"website-20261217T{h}0000Z" for h in (12, 13, 14)]
    assert names == sorted([*kept, *(f"{k}.manifest.json" for k in kept)])
    # Unveränderte Dateien sind harte Verknüpfungen auf den vorherigen Ordner.
    assert state["linked"] == len(SITE) - 3  # ohne die Dateien der Redaktion aus dem Artefakt
    a, b = (versions / kept[1] / "index.html"), (versions / kept[2] / "index.html")
    assert a.stat().st_ino == b.stat().st_ino


def test_changed_file_is_written_not_linked(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    h.publish(h.dist("d1", SITE), "website-20261217T100000Z", run=1)
    h.run()
    h.publish(
        h.dist("d2", {**SITE, "data/status.json": '{"commit": "c"}'}),
        "website-20261217T110000Z",
        run=2,
    )
    code, state, _ = h.run()
    assert code == 0 and state["linked"] == len(SITE) - 4
    new = h.zeitplan / "versionen" / "website-20261217T110000Z" / "data" / "status.json"
    assert new.read_text() == '{"commit": "c"}' and new.stat().st_nlink == 1


def test_no_refetch_after_error_and_backoff_for_same_package(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    h.publish(h.dist("d1", SITE), "website-20261217T100000Z", run=1)
    assert h.run()[1]["result"] == "neu"
    # Ein Netzfehler dazwischen: danach wird das fertige Paket nicht noch einmal geladen.
    (h.zeitplan / ".zeitplan-token").write_text("falsch\n")
    assert h.run()[1]["result"] == "fehler"
    (h.zeitplan / ".zeitplan-token").write_text("test-token\n")
    code, state, _ = h.run()
    assert code == 0 and state["result"] == "unverändert" and state["failures"] == 0
    assert not [c for c in h.calls if "/releases/assets/" in c]
    # Neues Paket mit unladbarem Verzeichnis: nach dem 3. Versuch nur jeden 12. Durchgang.
    h.publish(h.dist("d2", SITE), "website-20261217T110000Z", run=2)
    h.routes.pop(f"{API}/releases/assets/website-20261217T110000Z-1")
    tries, codes = 0, []
    for _ in range(14):
        code, state, _ = h.run()
        codes.append(code)
        tries += any("website-20261217T110000Z-1" in c for c in h.calls)
    assert tries == 4 and [i + 1 for i, c in enumerate(codes) if c] == [3, 12]
    assert state["message"] == "Verzeichnis nicht ladbar (HTTP 404/200)"
    assert (h.zeitplan / "versionen" / "website-20261217T100000Z").is_dir()


def _rebuild(h: Hosting, tag: str, extra) -> None:
    """Archiv eines Pakets ersetzen, Verzeichnis nachführen und neu signieren."""
    import gzip
    import hashlib
    import io
    import tarfile

    out = h.gh / tag
    archive = out / "website.tar.gz"
    buf = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(archive.read_bytes()))) as src:
        with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as dst:
            extra(dst)
            for m in src.getmembers():
                dst.addfile(m, src.extractfile(m) if m.isfile() else None)
    data = gzip.compress(buf.getvalue(), mtime=0)
    archive.write_bytes(data)
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["archive"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    (out / "manifest.json").write_text(json.dumps(manifest))
    paket.sign(out, h.seed)


def test_ignores_extra_entries_and_links_in_archive(tmp_path):
    import io
    import tarfile

    def extra(tar):
        evil = tarfile.TarInfo("../ausserhalb.txt")
        evil.size = 4
        tar.addfile(evil, io.BytesIO(b"boes"))
        link = tarfile.TarInfo("index.html")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
        long = tarfile.TarInfo("x/" + "lang" * 40 + ".txt")
        long.size = 1
        tar.addfile(long, io.BytesIO(b"1"))

    h = Hosting(tmp_path)
    _live(h, SITE)
    tag = "website-20261217T100000Z"
    h.publish(h.dist("d1", SITE), tag)
    _rebuild(h, tag, extra)
    code, state, out = h.run()
    assert code == 0 and state["result"] == "neu", out
    version = h.zeitplan / "versionen" / tag
    assert not (h.zeitplan / "versionen" / "ausserhalb.txt").exists()
    assert not (version / "x").exists()
    assert not (version / "index.html").is_symlink()
    assert (version / "index.html").read_text() == SITE["index.html"]


def test_broken_archive_message_without_paths(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    tag = "website-20261217T100000Z"
    h.publish(h.dist("d1", SITE), tag)
    _rebuild(h, tag, lambda tar: None)
    archive = h.gh / tag / "website.tar.gz"
    data = archive.read_bytes()
    broken = data[:40] + bytes(len(data) - 40)
    archive.write_bytes(broken)
    manifest = json.loads((h.gh / tag / "manifest.json").read_text())
    import hashlib

    manifest["archive"].update(sha256=hashlib.sha256(broken).hexdigest())
    (h.gh / tag / "manifest.json").write_text(json.dumps(manifest))
    paket.sign(h.gh / tag, h.seed)
    code, state, _ = h.run()
    assert code == 1 and state["result"] == "verworfen"
    public = (h.site / "abholung.json").read_text()
    assert str(tmp_path) not in public


def test_status_and_cli_guard(tmp_path):
    h = Hosting(tmp_path)
    _live(h, SITE)
    h.publish(h.dist("d1", SITE), "website-20261217T204213Z")
    h.run()
    code, _, out = h.run("--status")
    assert code == 0 and json.loads(out)["tag"] == "website-20261217T204213Z"
    web = subprocess.run(
        [
            PHP,
            "-r",
            f"define('WEBSITE_ABHOLEN_TEST', true); require {json.dumps(str(SCRIPT))};"
            "echo json_encode(PHP_SAPI);",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(web.stdout) == "cli"  # main() verweigert jede andere SAPI


@pytest.mark.parametrize(
    "rel", ["../x", "a/../b", "/abs", "pruefung.json", ".well-known/a", "abholung.json", "a\\b"]
)
def test_check_rel_refuses(rel):
    code = (
        f"define('WEBSITE_ABHOLEN_TEST', true); require {json.dumps(str(SCRIPT))};"
        f"try {{ check_rel({json.dumps(rel)}); echo 'ok'; }} catch (Refused $e) {{ echo 'nein'; }}"
    )
    res = subprocess.run([PHP, "-r", code], capture_output=True, text=True, check=True)
    assert res.stdout == "nein"


def test_patterns_match_paket_and_upload():
    """Was dem Hosting gehört, ist in paket.py, im Abholskript und in upload.sh gleich."""
    php = SCRIPT.read_text(encoding="utf-8")
    reserved = php.split("const RESERVED_PATTERN = '#", 1)[1].split("#';", 1)[0]
    assert reserved == paket.RESERVED.pattern
    private = php.split("const PRIVATE_PATTERN = '#", 1)[1].split("#';", 1)[0]
    assert private == paket.PRIVATE.pattern
    upload = (ROOT / "deploy" / "upload.sh").read_text(encoding="utf-8")
    assert "--exclude ^abholung\\.json" in upload


def _live_setup(h: Hosting) -> None:
    _live(h, SITE)
    (h.site / "pruefung.json").write_text('{"runAt": 1}')
    (h.site / "assets" / "alt-1.js").write_text("alt")  # offener Tab, älterer Stand
    (h.tmp / "redaktion-daten").mkdir()


def test_live_switches_in_one_step_and_keeps_hosting_files(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    tag = "website-20261219T080000Z"
    h.publish(h.dist("d1", SITE), tag, run=1)
    code, state, out = h.run("--live")
    assert code == 0, out
    link = tmp_path / "politmap-live"
    assert state["mode"] == "live" and state["result"] == "umgeschaltet" and state["live"] == tag
    assert link.is_symlink() and link.resolve() == (h.zeitplan / "versionen" / tag).resolve()
    assert (link / "index.html").read_text() == SITE["index.html"]
    # Was dem Hosting gehört, bleibt im bisherigen Web-Ordner und wird nur verknüpft.
    assert (link / "pruefung.json").is_symlink() and (
        link / "pruefung.json"
    ).read_text() == '{"runAt": 1}'
    assert (link / ".well-known").is_symlink() and (h.site / ".well-known").is_dir()
    data = h.zeitplan / "versionen" / "redaktion-daten"
    assert data.is_symlink() and data.resolve() == (tmp_path / "redaktion-daten").resolve()
    assert (link / "assets" / "alt-1.js").read_text() == "alt"
    assert (link / "redaktion" / "ki-texte.json").is_file()
    assert json.loads((link / "abholung.json").read_text())["live"] == tag
    # Nächster Durchgang ohne neues Paket: nichts ändert sich.
    code, state, _ = h.run("--live")
    assert code == 0 and state["result"] == "unverändert" and state["live"] == tag


def test_live_takes_private_files_from_active_version_without_artifact(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    h.publish(h.dist("d1", SITE), "website-20261219T080000Z", run=1)
    h.run("--live")
    new = {**SITE, "data/status.json": '{"commit": "neu"}'}
    h.publish(h.dist("d2", new), "website-20261219T090000Z", run=2, artifact=False)
    code, state, _ = h.run("--live")
    link = tmp_path / "politmap-live"
    assert code == 0 and state["live"] == "website-20261219T090000Z"
    assert state["redaktion"] == "übernommen"
    assert (link / "redaktion" / "ki-texte.json").read_text() == SITE["redaktion/ki-texte.json"]
    assert (link / "data" / "status.json").read_text() == '{"commit": "neu"}'
    assert "vorher website-20261219T080000Z" in state["message"]


def test_probe_then_live_switches_without_download(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    tag = "website-20261219T080000Z"
    h.publish(h.dist("d1", SITE), tag, run=1)
    assert h.run()[1]["result"] == "neu"
    assert not (tmp_path / "politmap-live").exists()  # Probemodus schaltet nie um
    code, state, _ = h.run("--live")
    assert code == 0 and state["result"] == "umgeschaltet" and state["live"] == tag
    assert not [c for c in h.calls if "/releases/assets/" in c]


def test_live_refuses_when_link_is_a_folder(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    (tmp_path / "politmap-live").mkdir()
    h.publish(h.dist("d1", SITE), "website-20261219T080000Z", run=1)
    code, state, _ = h.run("--live")
    assert state["result"] == "fehler" and "keine Verknüpfung" in state["message"]
    assert (tmp_path / "politmap-live").is_dir() and not (tmp_path / "politmap-live").is_symlink()


def test_active_version_is_never_pruned(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    first = "website-20261219T080000Z"
    h.publish(h.dist("d0", SITE), first, run=1)
    h.run("--live")
    for hour in range(9, 14):
        h.publish(h.dist(f"d{hour}", SITE), f"website-20261219T{hour:02d}0000Z", run=hour)
        h.run()  # Probemodus: aktiver Stand bleibt
    assert (h.zeitplan / "versionen" / first).is_dir()
    assert (tmp_path / "politmap-live" / "index.html").is_file()


def test_live_keeps_assets_of_the_previous_stand_by_last_seen(tmp_path):
    import os
    import time

    h = Hosting(tmp_path)
    _live_setup(h)
    old = time.time() - 30 * 86400
    # Im Web-Ordner: laut .politmap-assets vor 30 Tagen zuletzt in einem Stand -> fällt weg.
    (h.site / "assets" / "uralt-1.js").write_text("uralt")
    (h.site / ".politmap-assets").write_text(f"{int(old)} uralt-1.js\n")
    h.publish(h.dist("d1", {**SITE, "assets/app-2.js": "zwei"}), "website-20261219T080000Z", run=1)
    h.run("--live")
    link = tmp_path / "politmap-live"
    assert not (link / "assets" / "uralt-1.js").exists()
    assert (link / "assets" / "alt-1.js").is_file()  # ohne Eintrag: zählt ab jetzt
    # app-2.js gehört zum aktiven Stand, ist aber auf der Platte alt: bleibt nach dem Wegfall.
    os.utime(link / "assets" / "app-2.js", (old, old))
    h.publish(h.dist("d2", SITE), "website-20261219T090000Z", run=2)
    h.run("--live")
    assert (link / "assets" / "app-2.js").read_text() == "zwei"


def test_live_version_survives_missing_status_file(tmp_path):
    h = Hosting(tmp_path)
    _live_setup(h)
    tag = "website-20261219T080000Z"
    h.publish(h.dist("d1", SITE), tag, run=1)
    h.run("--live")
    (h.zeitplan / "abholung.json").unlink()
    code, state, _ = h.run("--live")
    assert code == 0 and state["result"] == "unverändert" and state["live"] == tag
    assert not [c for c in h.calls if "/releases/assets/" in c]
    assert (tmp_path / "politmap-live" / "index.html").is_file()
