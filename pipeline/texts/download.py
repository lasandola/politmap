"""Lädt Rohdaten-Snapshots aus den GitHub-Releases nach data/raw/, für lokale Läufe.

Die Pipeline legt bei jedem publish-Lauf die unveränderten Rohdaten als rohdaten.tar.gz
in einem Release ab:
- daten-<rat>-<session>-<Zeitstempel> (Lauf einer Session, älter): ein Snapshot
- daten-<rat>-leg<n>-<Zeitstempel> (Bau der Legislatur): ein Snapshot pro Session
So braucht es lokal weder den API-Schlüssel der Parlamentsdienste noch einen eigenen Abruf.
Zugriff auf das Repo über GITHUB_TOKEN oder die GitHub-CLI (`gh auth login`).
"""

import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..paths import RAW

REPO = os.environ.get("MONITOR_REPO", "lasandola/politmap")
API = "https://api.github.com"
TAG = re.compile(r"^daten-(nr|sr)-(leg)?(\d+)-(\d{8}T\d{6}Z)$")
STAMP = re.compile(r"\d{8}T\d{6}Z")
OPEN_FOLDER = re.compile(r"businesses_leg\d+")  # offene Geschäfte (pipeline/open_businesses.py)
ASSET = "rohdaten.tar.gz"


@dataclass(frozen=True)
class DataRelease:
    tag: str
    council: str
    session: int | None  # Release einer Session
    legislature: int | None  # Release der Legislatur (alle Sessionen)
    stamp: str
    asset_id: int

    def covers(self, session: int) -> bool:
        """Enthält der Release (vermutlich) diese Session? Session-ID = Legislatur × 100 + n."""
        if self.session is not None:
            return self.session == session
        return self.legislature == session // 100


def parse_release(release: dict) -> DataRelease | None:
    m = TAG.match(release.get("tag_name", ""))
    asset = next((a for a in release.get("assets", []) if a.get("name") == ASSET), None)
    if not m or asset is None or release.get("draft"):
        return None
    number = int(m.group(3))
    return DataRelease(
        tag=release["tag_name"],
        council=m.group(1),
        session=None if m.group(2) else number,
        legislature=number if m.group(2) else None,
        stamp=m.group(4),
        asset_id=int(asset["id"]),
    )


def token() -> str:
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(
            "Kein Zugriff auf GitHub. Die GitHub-CLI installieren und `gh auth login` "
            "ausführen oder einen Token mit Lesezugriff als GITHUB_TOKEN setzen."
        ) from e


def choose_releases(
    releases: list[dict],
    councils: set[str],
    session: int | None = None,
    legislature: int | None = None,
) -> list[DataRelease]:
    """Pro Rat der neuste passende Release.

    - legislature: Release der Legislatur (alle Sessionen)
    - session: Release der Session oder der Legislatur, die sie enthält, der neuere gilt
    - sonst: der neuste Release des Rats, gleich welcher Art
    """
    best: dict[str, DataRelease] = {}
    for r in releases:
        rel = parse_release(r)
        if rel is None or rel.council not in councils:
            continue
        if legislature is not None and rel.legislature != legislature:
            continue
        if session is not None and not rel.covers(session):
            continue
        if rel.council not in best or rel.stamp > best[rel.council].stamp:
            best[rel.council] = rel
    return [best[c] for c in sorted(best)]


def extract_all(
    archive: bytes,
    council: str,
    session: int | None = None,
    raw: Path = RAW,
    only_session: int | None = None,
) -> list[Path]:
    """Entpackt die Snapshot-Ordner nach raw/parl_ws/<rat>/session_<id>/<Abruf>/.

    Neueres Archiv: <rat>/session_<id>/<Abruf>/ (eine oder mehrere Sessionen) und QUELLE.txt.
    Älteres Archiv: <Abruf>/ zuoberst; Rat und Session kommen dann aus dem Tag (session).
    only_session: nur diese Session entpacken. Snapshots eines anderen Rats als im Tag
    bleiben draussen, ebenso der Snapshot offener Geschäfte (<rat>/businesses_leg<n>/): KI-Texte
    lesen nur die Snapshots der Sessionen. Vorhandene Ordner werden nicht überschrieben
    (Rohdaten nie ändern).
    """
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            tar.extractall(tmp, filter="data")
        stamps = sorted(p for p in Path(tmp).rglob("*") if p.is_dir() and STAMP.fullmatch(p.name))
        stamps = [p for p in stamps if not OPEN_FOLDER.fullmatch(p.parent.name)]
        top = [p for p in stamps if p.parent == Path(tmp)]
        if top and (len(stamps) != 1 or session is None):
            raise RuntimeError("Archiv enthält keinen eindeutigen Snapshot-Ordner")
        for stamp in stamps:
            m = re.fullmatch(r"session_(\d+)", stamp.parent.name)
            if m and stamp.parent.parent.name in ("nr", "sr"):
                where, sid = stamp.parent.parent.name, int(m.group(1))
            elif stamp.parent == Path(tmp) and session is not None:
                where, sid = council, session
            else:
                raise RuntimeError(f"Unbekannter Aufbau des Archivs: {stamp.relative_to(tmp)}")
            if where != council:
                print(f"Hinweis: {where}/session_{sid} im Release von {council} übersprungen")
                continue
            if only_session is not None and sid != only_session:
                continue
            target = raw / "parl_ws" / where / f"session_{sid}" / stamp.name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(stamp), target)
            out.append(target)
    if not out and only_session is not None:
        raise RuntimeError(f"Archiv enthält keine Rohdaten der Session {only_session}")
    if not out:
        raise RuntimeError("Archiv enthält keinen Snapshot-Ordner")
    return out


def extract(archive: bytes, council: str, session: int, raw: Path = RAW) -> Path:
    """Archiv mit genau einem Snapshot (Release einer Session)."""
    paths = extract_all(archive, council, session, raw)
    if len(paths) != 1:
        raise RuntimeError("Archiv enthält keinen eindeutigen Snapshot-Ordner")
    return paths[0]


def download(
    councils: set[str],
    session: int | None = None,
    raw: Path = RAW,
    legislature: int | None = None,
    transport: httpx.BaseTransport | None = None,
    auth: str | None = None,
) -> list[Path]:
    """Lädt die passenden Releases (choose_releases) und entpackt ihre Snapshots.

    Mit session aus einem Release der Legislatur nur die Snapshots dieser Session.
    """
    headers = {
        "Authorization": f"Bearer {auth or token()}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    out = []
    with httpx.Client(
        base_url=API, headers=headers, timeout=300, follow_redirects=True, transport=transport
    ) as c:
        releases = []
        for page in range(1, 20):
            res = c.get(f"/repos/{REPO}/releases", params={"per_page": 100, "page": page})
            if res.status_code in (401, 403, 404):
                raise SystemExit(f"Kein Lesezugriff auf {REPO} (Status {res.status_code}).")
            res.raise_for_status()
            batch = res.json()
            releases += batch
            if len(batch) < 100:
                break
        chosen = choose_releases(releases, councils, session, legislature)
        if not chosen:
            raise SystemExit("Keine passenden Rohdaten in den Releases gefunden.")
        for rel in chosen:
            res = c.get(
                f"/repos/{REPO}/releases/assets/{rel.asset_id}",
                headers={"Accept": "application/octet-stream"},
            )
            res.raise_for_status()
            only = session if rel.legislature is not None else None
            paths = extract_all(res.content, rel.council, rel.session, raw, only_session=only)
            for path in paths:
                print(f"{rel.tag}: {path}")
            out += paths
    return out
