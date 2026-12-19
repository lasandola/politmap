"""Website als signiertes Paket für die Abholung durch das Hosting (Upload ohne FTP, Etappe 1).

Der Job «paket» im Workflow «Website» legt nach grünem Prüfbericht die gebaute Website als
Release website-<UTC> ins Repo: website.tar.gz, manifest.json (Herkunft, Prüfsumme des Pakets
und jeder Datei) und manifest.sig (Ed25519-Signatur über die Bytes von manifest.json). Das
Hosting installiert nur ein Paket, dessen Verzeichnis mit seinem öffentlichen Schlüssel
übereinstimmt (docs/betrieb.md, Abschnitt «Upload ohne FTP»).

Nur Standardbibliothek wie der Rest von deploy/; signiert wird mit openssl (auf dem Runner).
"""

import base64
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

FORMAT = 1
ARCHIVE = "website.tar.gz"
MANIFEST = "manifest.json"
SIGNATURE = "manifest.sig"
WEBSITE_TAG = re.compile(r"^website-(\d{8}T\d{6}Z)$")
# So viele Pakete bleiben als Release liegen (Abholung, Rückfall); ältere löscht der Job.
KEEP_PACKAGES = 5
# Ein Pfadteil: kein Steuerzeichen, kein Schrägstrich oder Backslash, nicht «.» oder «..».
_SEGMENT = re.compile(r"^[^\x00-\x1f\x7f/\\]+$")
# Gehört dem Hosting oder dem FTP-Upload, nie dem Paket (wie keep in deploy/upload.sh und
# RESERVED_PATTERN in deploy/website-abholen.php; abholung.json schreibt das Abholskript).
RESERVED = re.compile(
    r"^(\.well-known(/|$)|cgi-bin(/|$)|\.?pruefung\.json|\.politmap-|abholung\.json)"
)
# Liefert online nur index.php nach der Anmeldung aus (docs/betrieb.md, Redaktion): nie in das
# öffentliche Paket. Das Abholskript holt sie aus dem Artefakt «website» (Entscheid 17.12.2026).
PRIVATE = re.compile(r"^redaktion/(ki-texte\.json$|quellen/)")
# PharData (PHP) liest GNU-Tar mit langen Namen; PAX-Köpfe kennt es nicht sicher.
TAR_FORMAT = tarfile.GNU_FORMAT
# PKCS#8-Kopf eines Ed25519-Schlüssels (RFC 8410), dahinter die 32 Bytes Seed.
_ED25519_PKCS8 = bytes.fromhex("302e020100300506032b657004220420")


def check_path(rel: str) -> None:
    """Bricht ab, wenn ein Pfad im Paket beim Entpacken ausbrechen oder Fremdes treffen könnte."""
    parts = rel.split("/")
    if rel.startswith("/") or any(p in ("", ".", "..") or not _SEGMENT.match(p) for p in parts):
        raise ValueError(f"Pfad nicht erlaubt: {rel!r}")
    if RESERVED.match(rel):
        raise ValueError(f"Pfad gehört dem Hosting: {rel!r}")


def collect(dist: Path, omitted: list[str] | None = None) -> list[tuple[str, Path]]:
    """Alle Dateien unter dist, sortiert. Verknüpfungen und andere Sonderdateien brechen ab.
    Dateien nach PRIVATE fehlen im Ergebnis; ihre Pfade kommen in `omitted`."""
    if not dist.is_dir():
        raise ValueError(f"Ordner fehlt: {dist}")
    files = []
    for path in sorted(dist.rglob("*")):
        rel = path.relative_to(dist).as_posix()
        if path.is_symlink():
            raise ValueError(f"Verknüpfung im Build: {rel!r}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Keine gewöhnliche Datei: {rel!r}")
        check_path(rel)
        if PRIVATE.match(rel):
            if omitted is not None:
                omitted.append(rel)
            continue
        files.append((rel, path))
    if not any(rel == "index.html" for rel, _ in files):
        raise ValueError("index.html fehlt im Build")
    return files


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(
    dist: Path,
    out: Path,
    *,
    tag: str,
    commit: str,
    run: str,
    fingerprint: str,
    created: datetime,
    base: dict | None = None,
) -> dict:
    """Schreibt website.tar.gz und manifest.json nach out und gibt das Verzeichnis zurück.

    Das Archiv ist reproduzierbar: sortiert, ohne Besitzer, alle Dateien mit Zeit `created`
    (so erkennt der Webserver nach jedem Stand neue Dateien, wie nach einem FTP-Upload).

    `base`: Verzeichnis des Pakets, aus dem dist entpackt wurde (Lauf nur mit status.json). Dann
    fehlen die Dateien der Redaktion in dist; `omitted` und `privateRun` kommen aus `base`, damit
    das Hosting sie weiter aus dem Artefakt jenes Laufs holt oder vom aktiven Stand übernimmt.
    """
    if not WEBSITE_TAG.match(tag):
        raise ValueError(f"Tag ungültig: {tag!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not run.isdigit():
        raise ValueError("Commit oder Lauf ungültig")
    stamp = int(created.timestamp())
    entries: dict[str, dict] = {}
    omitted: list[str] = []
    raw = io.BytesIO()
    # mtime=0 und kein Name im gzip-Kopf: gleiche Dateien ergeben das gleiche Archiv.
    gz = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9)
    with tarfile.open(fileobj=gz, mode="w", format=TAR_FORMAT) as tar:
        dirs: set[str] = set()
        for rel, path in collect(dist, omitted):
            for i in range(1, rel.count("/") + 1):
                parent = "/".join(rel.split("/")[:i])
                if parent not in dirs:
                    dirs.add(parent)
                    tar.addfile(_info(parent, tarfile.DIRTYPE, 0, stamp))
            data = path.read_bytes()
            tar.addfile(_info(rel, tarfile.REGTYPE, len(data), stamp), io.BytesIO(data))
            entries[rel] = {"size": len(data), "sha256": _sha256(data)}
    gz.close()
    archive = raw.getvalue()
    private_run = int(run)
    if base is not None:
        omitted = sorted(set(omitted) | set(base.get("omitted", [])))
        private_run = int(base.get("privateRun", base["run"]))
    out.mkdir(parents=True, exist_ok=True)
    (out / ARCHIVE).write_bytes(archive)
    manifest = {
        "format": FORMAT,
        "tag": tag,
        "created": created.isoformat(timespec="seconds"),
        "commit": commit,
        "run": int(run),
        "fingerprint": fingerprint,
        # Ein Paket entsteht nur nach grünem Prüfbericht (Job build); das Hosting prüft das Feld.
        "checks": "passed",
        "archive": {"name": ARCHIVE, "size": len(archive), "sha256": _sha256(archive)},
        "count": len(entries),
        "bytes": sum(e["size"] for e in entries.values()),
        "files": entries,
        # Nicht im Paket (PRIVATE): Das Hosting darf sie beim Umschalten nicht verlieren.
        "omitted": omitted,
        # Lauf, dessen Artefakt «website» die Dateien unter `omitted` enthält.
        "privateRun": private_run,
    }
    (out / MANIFEST).write_bytes(manifest_bytes(manifest))
    return manifest


def unpack(folder: Path, dest: Path) -> dict:
    """Entpackt ein Paket (website.tar.gz und manifest.json in folder) nach dest, nur die im
    Verzeichnis genannten Dateien, jede gegen ihre Prüfsumme. Gibt das Verzeichnis zurück."""
    manifest = json.loads((folder / MANIFEST).read_bytes())
    archive = (folder / ARCHIVE).read_bytes()
    if _sha256(archive) != manifest["archive"]["sha256"]:
        raise ValueError("Prüfsumme des Pakets falsch")
    files = manifest["files"]
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile() or member.name not in files or member.name in seen:
                continue
            check_path(member.name)
            data = tar.extractfile(member).read()
            if _sha256(data) != files[member.name]["sha256"]:
                raise ValueError(f"Prüfsumme falsch: {member.name!r}")
            target = dest / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            seen.add(member.name)
    if seen != set(files):
        raise ValueError("Datei fehlt im Paket")
    return manifest


def manifest_bytes(manifest: dict) -> bytes:
    """Genau diese Bytes werden signiert und vom Hosting geprüft."""
    return (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode()


def _info(name: str, kind: bytes, size: int, stamp: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = size
    info.mtime = stamp
    info.mode = 0o755 if kind == tarfile.DIRTYPE else 0o644
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def seed_from_secret(secret: str) -> bytes:
    """Seed (32 Bytes, Base64) aus dem Secret WEBSITE_SIGN_KEY, wie deploy/website-schluessel.php
    ihn ausgibt. Fehlermeldungen nennen den Wert nie."""
    try:
        seed = base64.b64decode(secret.strip(), validate=True)
    except ValueError:
        raise ValueError("WEBSITE_SIGN_KEY ist kein gültiges Base64") from None
    if len(seed) != 32:
        raise ValueError("WEBSITE_SIGN_KEY hat nicht 32 Bytes")
    return seed


def _pem(seed: bytes) -> bytes:
    body = base64.b64encode(_ED25519_PKCS8 + seed).decode()
    return f"-----BEGIN PRIVATE KEY-----\n{body}\n-----END PRIVATE KEY-----\n".encode()


def sign(folder: Path, secret: str, openssl: str = "openssl") -> str:
    """Signiert manifest.json in folder (manifest.sig, Base64) und prüft die Signatur gleich
    gegen den abgeleiteten öffentlichen Schlüssel. Gibt den öffentlichen Schlüssel (Base64,
    32 Bytes) zurück, zum Vergleich mit dem Hosting. Der Schlüssel liegt nur kurz in einer
    Datei mit Rechten 0600 und wird danach gelöscht."""
    seed = seed_from_secret(secret)
    manifest = folder / MANIFEST
    with tempfile.TemporaryDirectory() as tmp:
        key = Path(tmp) / "key.pem"
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(_pem(seed))
        sig = Path(tmp) / "sig.bin"
        pub = Path(tmp) / "pub.der"

        def run(*args: str) -> None:
            subprocess.run([openssl, *args], check=True, capture_output=True)

        run(
            "pkeyutl", "-sign", "-rawin", "-inkey", str(key), "-in", str(manifest), "-out", str(sig)
        )
        run("pkey", "-in", str(key), "-pubout", "-outform", "DER", "-out", str(pub))
        key.unlink()
        run(
            "pkeyutl",
            "-verify",
            "-rawin",
            "-pubin",
            "-keyform",
            "DER",
            "-inkey",
            str(pub),
            "-in",
            str(manifest),
            "-sigfile",
            str(sig),
        )
        (folder / SIGNATURE).write_text(base64.b64encode(sig.read_bytes()).decode() + "\n")
        # Öffentlicher Schlüssel: die letzten 32 Bytes der DER-Form (RFC 8410).
        return base64.b64encode(pub.read_bytes()[-32:]).decode()


def prune(lines: list[str], keep: int = KEEP_PACKAGES) -> list[str]:
    """Releases website-<UTC> zum Löschen: alle ausser den `keep` neusten.

    lines: «<ID> <Tag>» pro Release. Andere Tags (daten-…) kommen nie in die Liste.
    Gibt die Zeilen der zu löschenden Releases zurück, älteste zuerst.
    """
    found = []
    for line in lines:
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and (m := WEBSITE_TAG.match(parts[1])):
            found.append((m.group(1), line.strip()))
    found.sort()
    return [line for _, line in found[: max(len(found) - keep, 0)]]
