"""Bausteine des Betriebs: Auswahl der Releases, Kennung des Stands, CSP, status.json, abruf.json,
Aufräumen alter Releases.

Rechnet keine Kennzahl und verändert keine Daten. Es bestimmt nur, welche Releases die Website
zeigt, trägt die Hashes der Inline-Skripte in die Server-Regeln ein, schreibt Statusdateien für
Überwachung, Website und Auslöser und wählt Zwischenstände aus, die gelöscht werden dürfen.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Legislatur-Release aus `monitor build` (Workflow Pipeline, Befehl build, oder Zeitplan).
LEG_TAG = re.compile(r"^daten-(nr|sr)-leg(\d+)-(\d{8}T\d{6}Z)$")
# Platzhalter in web/public/.htaccess, ersetzt durch die Hashes der Inline-Skripte.
CSP_PLACEHOLDER = "__INLINE_SCRIPT_HASHES__"
# Inline-Skript = <script> ohne src.
# Ordner des Redaktionszugangs in dist/ (Texte-Editor, deploy/redaktion/).
REDAKTION = "redaktion"
# Dateien aus deploy/redaktion/, die auf das Hosting kommen (Pfade relativ, mit Unterordnern).
# passkeys/: WebAuthn-Bibliothek, feste Kopie (README dort); README.md und NOTICE.md bleiben im
# Repo, LICENSE (MIT) kommt mit. Jede Datei kostet beim FTP-Upload rund eine Sekunde.
REDAKTION_FILES = (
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
)
INLINE_SCRIPT = re.compile(r"<script\b(?![^>]*\bsrc\s*=)([^>]*)>(.*?)</script>", re.S | re.I)
# Strukturierte Daten (JSON-LD der vorgerenderten Seiten) führt der Browser nicht aus; die CSP
# braucht dafür keinen Hash. Nur genau dieser Typ ist ausgenommen, alles andere bekommt einen.
JSON_LD = re.compile(r"""^\s*type\s*=\s*(["']?)application/ld\+json\1\s*$""", re.I)


def select_releases(tags: list[str]) -> list[str]:
    """Neuster Legislatur-Release pro Rat und Legislatur (Absprache mit dem Bau-Thread).

    Session-Releases aus `run` (eigene Achse, nur für den schnellen Stand) zählen nicht: Die
    Website zeigt Sessionen und Sachbereiche mit der Achse ihrer Legislatur (6.12.2026).
    Reihenfolge: Rat, dann Legislatur aufsteigend. Wer in dieser Reihenfolge auspackt, hat
    am Schluss den Index der neusten Legislatur.
    """
    latest: dict[tuple[str, int], tuple[str, str]] = {}
    for tag in tags:
        m = LEG_TAG.match(tag)
        if not m:
            continue
        key = (m[1], int(m[2]))
        if key not in latest or latest[key][0] < m[3]:
            latest[key] = (m[3], tag)
    return [latest[k][1] for k in sorted(latest)]


def fingerprint(tags: list[str], trees: list[str]) -> str:
    """Kennung des Stands: gleiche Releases und gleicher Code (Git-Bäume) = gleiche Website."""
    payload = json.dumps({"releases": sorted(tags), "trees": trees})
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def inline_script_hashes(html: str) -> list[str]:
    """CSP-Quellen für jedes Inline-Skript ausser JSON-LD, z. B. 'sha256-…'."""
    out = []
    for attrs, body in INLINE_SCRIPT.findall(html):
        if JSON_LD.match(attrs):
            continue
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
        out.append(f"'sha256-{digest}'")
    return out


def apply_csp(dist: Path) -> list[str]:
    """Hashes aller Inline-Skripte der HTML-Dateien in dist/.htaccess eintragen."""
    # redaktion/ hat eigene Server-Regeln mit eigener CSP (deploy/redaktion/.htaccess)
    pages = (p for p in dist.rglob("*.html") if p.relative_to(dist).parts[0] != REDAKTION)
    hashes = sorted({h for p in pages for h in inline_script_hashes(p.read_text("utf-8"))})
    htaccess = dist / ".htaccess"
    text = htaccess.read_text(encoding="utf-8")
    if CSP_PLACEHOLDER not in text:
        raise ValueError(f"{htaccess}: Platzhalter {CSP_PLACEHOLDER} fehlt")
    htaccess.write_text(text.replace(CSP_PLACEHOLDER, " ".join(hashes)), encoding="utf-8")
    return hashes


def status(
    tags: list[str],
    commit: str,
    fp: str,
    trigger: str,
    checked_at: str | None,
    now: datetime | None = None,
) -> dict:
    """Inhalt von data/status.json.

    deployedAt: wann dieser Stand gebaut wurde. checkedAt: Beginn des letzten Zeitplan-Laufs,
    der mit grünem Prüfbericht endete (null, wenn unbekannt). Ein Lauf ohne neue Daten
    erneuert nur checkedAt.
    """
    now = now or datetime.now(UTC)
    return {
        "deployedAt": now.replace(microsecond=0).isoformat(),
        "checkedAt": checked_at,
        "trigger": trigger,
        "commit": commit,
        "fingerprint": fp,
        "releases": sorted(tags),
    }


# Bericht einer Session in einem Release, z. B. nr-5216.json (nicht Legislatur oder Sachbereich).
SESSION_REPORT = re.compile(r"^(nr|sr)-(\d+)\.json$")


def abruf(reports: list[dict], now: datetime | None = None) -> dict:
    """Inhalt von data/abruf.json: laufende Sessionen für den Auslöser auf dem Hosting.

    reports: Berichte aus den Releases der Website. Aufgeführt sind nur Sessionen mit Status
    provisional (laufend oder noch ohne Schlusslauf). lastVote ist der späteste Beginn einer
    Abstimmung der Session (Zürcher Ortszeit wie im Export), null ohne Abstimmungen.
    sessionTimes, weekly, checks und timezone stammen aus dem Export-Feld updates
    (config/schedule.yaml), nicht aus diesem Code; fehlt checks (Release mit älterem Code), steht
    null, und der Auslöser prüft nicht. weekly (Wochenlauf ausserhalb der Sessionen) braucht nur
    die Statusseite der Redaktion. Öffentlich lesbar: keine weiteren Angaben.
    """
    now = now or datetime.now(UTC)
    updates: dict = {}
    sessions = []
    for report in reports:
        info = report.get("updates")
        if isinstance(info, dict) and ("checks" in info or "checks" not in updates):
            updates = info
        if report.get("kind") != "session" or report.get("status") != "provisional":
            continue
        council, _, session_id = str(report["id"]).partition("-")
        starts = [str(v["start"]) for v in report.get("votes") or [] if v.get("start")]
        sessions.append(
            {
                "council": council.lower(),
                "id": session_id,
                "start": str(report["start"])[:10],
                "end": str(report["end"])[:10],
                "lastVote": max(starts) if starts else None,
            }
        )
    return {
        "generated": now.astimezone(UTC).replace(microsecond=0).isoformat(),
        "timezone": updates.get("timezone"),
        "sessionTimes": updates.get("duringSession"),
        "weekly": updates.get("outsideSession"),
        "checks": updates.get("checks"),
        "sessions": sorted(sessions, key=lambda s: (s["council"], s["id"])),
    }


def read_reports(folders: list[Path]) -> list[dict]:
    """Session-Berichte (<rat>-<id>.json) aus den ausgepackten Releases, für abruf()."""
    reports = []
    for folder in folders:
        for path in sorted(folder.iterdir()):
            if SESSION_REPORT.match(path.name):
                reports.append(json.loads(path.read_text("utf-8")))
    return reports


# Zeitplan des Datenbezugs; der Block releases (keep_hours) gilt nur dem Aufräumen hier.
SCHEDULE = Path(__file__).resolve().parent.parent / "config" / "schedule.yaml"
# Zeile «  keep_hours: 48» im Block releases (ohne YAML-Bibliothek: deploy/ nur Standardbibliothek).
_KEEP_HOURS = re.compile(r"^\s+keep_hours:\s*(\d+)\s*(#.*)?$")
# Ziel eines Release (target_commitish): Branch oder Commit, nie eine Option für git.
_TARGET = re.compile(r"^[\w][\w./-]*$")


def release_keep_hours(path: Path = SCHEDULE) -> int:
    """Stunden, die Zwischenstände ganz bleiben (config/schedule.yaml, releases.keep_hours).

    Liest nur den Block releases in Blockschreibweise; ein Test vergleicht mit dem YAML-Leser.
    Fehlt der Wert oder ist er nicht > 0: ValueError (der Workflow löscht dann nichts).
    """
    block = False
    for line in path.read_text("utf-8").splitlines():
        if line.strip() == "" or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            block = line.split("#")[0].strip() == "releases:"
            continue
        m = _KEEP_HOURS.match(line) if block else None
        if m and int(m[1]) > 0:
            return int(m[1])
    raise ValueError(f"{path.name}: releases.keep_hours fehlt oder ist nicht > 0")


def from_main(target: str, ref: str = "origin/main") -> bool:
    """Stammt ein Release aus main? Regel des Workflows «Website» (deploy.yml, «Releases wählen»):
    Ziel ist main oder ein Commit, der in main liegt. Braucht den Git-Verlauf (fetch-depth 0)."""
    import subprocess  # erst hier: die übrigen Befehle brauchen kein git

    if target == "main":
        return True
    if not _TARGET.match(target):
        return False
    run = subprocess.run(
        ["git", "merge-base", "--is-ancestor", target, ref], capture_output=True, check=False
    )
    return run.returncode == 0


def _stamp(tag: str) -> tuple[tuple[str, int], datetime] | None:
    m = LEG_TAG.match(tag)
    if not m:
        return None
    try:
        return (m[1], int(m[2])), datetime.strptime(m[3], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None


def prune_releases(
    tags: list[str], now: datetime, keep_hours: int, keep: frozenset[str] | set[str] = frozenset()
) -> list[str]:
    """Legislatur-Releases, die gelöscht werden dürfen (Job «Releases aufräumen», zeitplan.yml).

    tags: nur Releases aus main (from_main), wie sie die Website zählt; Releases anderer Branches
    gibt der Aufrufer nicht mit und fasst sie nie an. Nur Tags nach LEG_TAG; alle anderen bleiben.
    Pro Rat und Legislatur bleiben: der neuste Release, alle jünger als keep_hours und pro
    Zürcher Kalendertag der letzte. Tags in keep (Stand online, status.json) bleiben immer.
    Ein Tag mit unlesbarem Zeitstempel bleibt. now muss eine Zeitzone haben. Gibt die zu
    löschenden Tags sortiert zurück.
    """
    from zoneinfo import ZoneInfo  # erst hier: der Job «upload» braucht es nicht

    zurich = ZoneInfo("Europe/Zurich")
    groups: dict[tuple[str, int], list[tuple[datetime, str]]] = {}
    for tag in set(tags):
        parsed = _stamp(tag)
        if parsed:
            groups.setdefault(parsed[0], []).append((parsed[1], tag))
    cutoff = now - timedelta(hours=keep_hours)
    delete = []
    for items in groups.values():
        items.sort()
        kept = {items[-1][1]} | set(keep)
        last_of_day: dict = {}
        for stamp, tag in items:  # aufsteigend: der letzte des Tages gewinnt
            last_of_day[stamp.astimezone(zurich).date()] = tag
        kept |= set(last_of_day.values())
        kept |= {tag for stamp, tag in items if stamp > cutoff}
        delete += [tag for _, tag in items if tag not in kept]
    return sorted(delete)


def prune_tags(
    tags: list[str],
    release_tags: set[str],
    now: datetime,
    keep_hours: int,
    keep: frozenset[str] | set[str] = frozenset(),
) -> list[str]:
    """Verwaiste Tags nach LEG_TAG: ohne Release (auch ohne Entwurf), Zeitstempel älter als
    keep_hours. Bleiben, wenn ein Release gelöscht wurde, das Tag aber nicht. Tags in keep
    bleiben immer. Sortiert."""
    cutoff = now - timedelta(hours=keep_hours)
    out = set()
    for tag in tags:
        parsed = _stamp(tag)
        if parsed and parsed[1] <= cutoff and tag not in release_tags and tag not in keep:
            out.add(tag)
    return sorted(out)


def live_releases(text: str) -> set[str]:
    """Tags im Feld releases der status.json online. Unlesbar oder leer: ValueError (dann
    löscht der Aufräumjob nichts, sonst könnte er den Stand online treffen)."""
    data = json.loads(text)
    tags = data.get("releases") if isinstance(data, dict) else None
    if not isinstance(tags, list) or not tags or not all(isinstance(t, str) for t in tags):
        raise ValueError("status.json ohne Liste releases")
    return set(tags)


def prune_shells(dist: Path) -> int:
    """Entfernt Kopien von index.html in Unterordnern (Adress-Hüllen des Builds).

    Auf dem Hosting liefert .htaccess für jede unbekannte Adresse ausserhalb von assets/ und
    data/ dieselbe index.html aus. Byte-gleiche Kopien sind dort überflüssig und machen den
    Upload über FTP langsam (eine Verbindung pro Datei). Abweichende Dateien, etwa später
    vorgerenderte Seiten, bleiben. Gibt die Zahl der entfernten Dateien zurück.
    """
    root = dist / "index.html"
    shell = root.read_bytes()
    removed = 0
    for path in sorted(dist.rglob("index.html")):
        rel = path.relative_to(dist)
        if path == root or rel.parts[0] in ("assets", "data"):
            continue
        if path.read_bytes() == shell:
            path.unlink()
            removed += 1
    # Leere Ordner von unten nach oben entfernen.
    for folder in sorted((p for p in dist.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(folder.iterdir()):
            folder.rmdir()
    return removed


# Bericht eines Sachbereichs in einer Legislatur, z. B. nr-leg52-t1231004.json, und seine Kopfdatei.
TOPIC_REPORT = re.compile(r"^((?:nr|sr)-leg\d+-t\d+)(?:\.head)?\.json$")
# Verweis auf einen solchen Bericht, irgendwo in einer anderen Datei.
_TOPIC_ID = re.compile(rb"\b(?:nr|sr)-leg\d+-t\d+")


def prune_topics(dist: Path) -> tuple[int, int]:
    """Entfernt die Berichte der Sachbereiche aus dist/data/sessions (Entscheid D33).

    Keine Seite lädt sie, sie machen aber den grössten Teil der Daten aus. Sie bleiben im Release
    und laufen vorher durch `checks verify`. Prüft zuerst alles und löscht erst dann: Jede Datei
    muss sich selbst als Sachbereich ausweisen (kind, id), der Index ihres Rats muss da sein, und
    keine verbleibende JSON-Datei unter data/ darf einen entfernten Bericht nennen (eine Seite
    könnte ihn dann laden). Sonst ValueError, und nichts ist gelöscht. Gibt Zahl und Bytes zurück.
    """
    folder = dist / "data" / "sessions"
    if not folder.is_dir():
        raise ValueError(f"{folder} fehlt")
    topics: dict[Path, str] = {}
    for path in sorted(folder.iterdir()):
        m = TOPIC_REPORT.match(path.name)
        if m:
            topics[path] = m[1]
    for path, report_id in topics.items():
        report = json.loads(path.read_text("utf-8"))
        if report.get("kind") != "topic" or report.get("id") != report_id:
            raise ValueError(f"{path.name}: kein Bericht des Sachbereichs {report_id}")
    for council in sorted({report_id[:2] for report_id in topics.values()}):
        if not (folder / f"index-{council}.json").is_file():
            raise ValueError(f"index-{council}.json fehlt")
    removed = {report_id.encode() for report_id in topics.values()}
    for path in sorted((dist / "data").rglob("*.json")):
        if path in topics:
            continue
        found = sorted(removed.intersection(_TOPIC_ID.findall(path.read_bytes())))
        if found:
            raise ValueError(f"{path.name} verweist auf {found[0].decode()}")
    size = sum(path.stat().st_size for path in topics)
    for path in topics:
        path.unlink()
    return len(topics), size


def add_redaktion(dist: Path, editor: Path, access: Path) -> list[str]:
    """Legt den Redaktionszugang nach dist/redaktion/ (Texte-Editor, docs/inhalte.md).

    access: deploy/redaktion/ mit genau den Dateien in REDAKTION_FILES (PHP, Server-Regeln,
    Stil, Passkeys); fehlt eine, entsteht nichts. editor: Build von
    `npm run build:editor` (editor.html, assets/). Dateien, die byte-gleich schon in
    dist/assets/ liegen (Schriften), kommen nicht doppelt mit: /redaktion/.htaccess holt sie
    von dort. Jede Datei kostet beim FTP-Upload rund eine Sekunde. Gibt die Dateien zurück.
    """
    target = dist / REDAKTION
    if target.exists():
        raise ValueError(f"{target} gibt es schon")
    if not (editor / "editor.html").is_file():
        raise ValueError(f"{editor}/editor.html fehlt (npm run build:editor)")
    if inline_script_hashes((editor / "editor.html").read_text("utf-8")):
        raise ValueError(
            "editor.html enthält ein Inline-Skript; die CSP der Redaktion erlaubt keins"
        )
    missing = [name for name in REDAKTION_FILES if not (access / name).is_file()]
    if missing:
        raise ValueError(f"{access}: {', '.join(missing)} fehlt")
    target.mkdir()
    copied = []
    for name in REDAKTION_FILES:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(access / name, target / name)
        copied.append(name)
    shutil.copyfile(editor / "editor.html", target / "editor.html")
    copied.append("editor.html")
    for path in sorted((editor / "assets").iterdir()):
        site = dist / "assets" / path.name
        if site.is_file():
            if site.read_bytes() != path.read_bytes():
                raise ValueError(
                    f"assets/{path.name} unterscheidet sich zwischen Website und Editor"
                )
            continue
        (target / "assets").mkdir(exist_ok=True)
        shutil.copyfile(path, target / "assets" / path.name)
        copied.append(f"assets/{path.name}")
    return copied


def check_release(tag: str, folder: Path) -> list[str]:
    """Prüft, ob der Inhalt von berichte.tar.gz zum Rat im Tag passt.

    Jede Datei heisst <rat>-….json oder index-<rat>.json, der Index ist da, und jeder Bericht
    nennt denselben Rat im Feld council. Gibt die Fehler zurück (leer = in Ordnung).
    Anlass: Ein Release mit NR-Tag enthielt Ständeratsdaten (7.12.2026).
    """
    match = LEG_TAG.match(tag)
    if not match:
        return [f"{tag}: kein Legislatur-Release"]
    council = match.group(1)
    errors = []
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if not (folder / f"index-{council}.json").is_file():
        errors.append(f"{tag}: index-{council}.json fehlt")
    for path in files:
        name = path.relative_to(folder).as_posix()
        if name == f"index-{council}.json":
            continue
        if not re.fullmatch(rf"{council}-[^/]+\.json", name):
            errors.append(f"{tag}: {name} gehört nicht zum Rat {council.upper()}")
            continue
        try:
            found = json.loads(path.read_text("utf-8")).get("council")
        except (ValueError, AttributeError):
            errors.append(f"{tag}: {name} ist kein lesbares JSON-Objekt")
            continue
        if str(found).lower() != council:
            errors.append(f"{tag}: {name} nennt Rat {found}, erwartet {council.upper()}")
    if not any(p.name.startswith(f"{council}-") for p in files):
        errors.append(f"{tag}: keine Berichte für {council.upper()}")
    return errors


def _rules_of(tag: str, folder: Path) -> tuple[str, str]:
    """(rulesVersion, Regeln als JSON) der Sessions- und Legislaturberichte eines Releases.

    Alle müssen gleich sein, sonst ValueError. Sachbereiche bleiben aussen vor: `monitor combine`
    liest sie nicht, sie kommen nicht online (D33) und sind der grösste Teil der Daten.
    """
    council = tag.split("-")[1]
    name = re.compile(rf"{council}-(leg)?\d+(\.head)?\.json")
    found: dict[tuple[str, str], str] = {}
    for path in sorted(p for p in folder.glob("*.json") if name.fullmatch(p.name)):
        try:
            source = json.loads(path.read_text("utf-8"))["source"]
            version, rules = source["rulesVersion"], source["rules"]
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f"{tag}: {path.name} ohne source.rulesVersion und rules") from None
        if not version or not rules:
            raise ValueError(f"{tag}: {path.name} ohne source.rulesVersion und rules")
        found.setdefault((str(version), json.dumps(rules, sort_keys=True)), path.name)
    if not found:
        raise ValueError(f"{tag}: keine Berichte")
    if len(found) > 1:
        parts = ", ".join(f"{file} Regeln {version}" for (version, _), file in found.items())
        raise ValueError(f"{tag}: Berichte mit verschiedenen Regeln ({parts})")
    return next(iter(found))


def check_rules(folders: dict[str, Path]) -> tuple[list[str], list[str]]:
    """Sind die Releases der beiden Räte mit denselben Regeln gerechnet (M9.20)?

    folders: Tag -> ausgepackte berichte.tar.gz. Verglichen werden Version und Inhalt der Regeln
    pro Legislatur: Nur Berichte derselben Legislatur fasst `monitor combine` zu gemeinsamen
    Kennzahlen zusammen. Eine abgeschlossene Legislatur rechnet der Zeitplan nicht mehr neu, sie
    behält ihre Regeln und darf die laufende nicht sperren. Gibt (Zeilen, Fehler) zurück.
    """
    lines, errors = [], []
    legislatures: dict[int, dict[str, tuple[str, str]]] = {}
    for tag, folder in folders.items():
        match = LEG_TAG.match(tag)
        if not match:
            errors.append(f"{tag}: kein Legislatur-Release")
            continue
        try:
            version, rules = _rules_of(tag, folder)
        except ValueError as error:
            errors.append(str(error))
            continue
        lines.append(f"{tag}: Regeln {version}")
        legislatures.setdefault(int(match[2]), {})[tag] = (version, rules)
    for leg, found in sorted(legislatures.items()):
        if len(set(found.values())) < 2:
            continue
        stand = ", ".join(f"{tag} mit Regeln {version}" for tag, (version, _) in found.items())
        same = len({version for version, _ in found.values()}) == 1
        why = " (gleiche Version, anderer Inhalt)" if same else ""
        errors.append(f"Legislatur {leg}: Räte mit verschiedenen Regeln gerechnet{why}: {stand}")
    return lines, errors


# Alte Dateien in assets/ bleiben so viele Tage nach dem letzten Upload, zu dem sie gehörten.
# Offene Tabs laden Teile des Programms erst beim Seitenwechsel nach (Lazy Chunks); wären die
# alten Dateien sofort weg, bliebe die Seite leer (12.12.2026). Betrieb, keine Rechenregel.
ASSET_KEEP_DAYS = 7
# Nur solche Namen werden geführt oder gelöscht; alles andere bleibt unberührt.
ASSET_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")


def prune_assets(
    listing: list[str],
    index: str,
    local: list[str],
    now: int,
    keep_days: int = ASSET_KEEP_DAYS,
) -> tuple[str, list[str], list[str]]:
    """Welche alten Dateien in assets/ auf dem Server weg dürfen (deploy/upload.sh).

    listing: Ausgabe von `cls -1` in assets/ auf dem Server. index: bisheriges Verzeichnis
    .politmap-assets mit Zeilen «<Unix-Zeit> <Name>», wann eine Datei zuletzt zu einem
    hochgeladenen Stand gehörte. local: Namen in assets/ des aktuellen Stands.

    Namen des aktuellen Stands bekommen `now`, ebenso Namen auf dem Server ohne Eintrag (sie
    zählen erst ab heute). Gelöscht wird, was älter als keep_days ist und nicht zum aktuellen
    Stand gehört. Ordner («name/»), Punktdateien und andere Namen bleiben immer und kommen nicht
    ins Verzeichnis. Unlesbare Zeilen im Verzeichnis werden übergangen: Die Datei bekommt dann
    `now` und bleibt länger, nie kürzer. Ohne lokale Namen (falscher Ordner) bricht es ab.

    Gibt das neue Verzeichnis, die zu löschenden Namen und die übergangenen Zeilen zurück.
    """
    current = {name for name in local if ASSET_NAME.match(name)}
    if not current:
        raise ValueError("assets/ des aktuellen Stands ist leer")
    on_server = {line.strip() for line in listing}
    on_server = {name for name in on_server if ASSET_NAME.match(name)}
    seen: dict[str, int] = {}
    skipped = []
    for line in index.splitlines():
        if not line.strip():
            continue
        parts = line.split(" ")
        if len(parts) != 2 or not parts[0].isdigit() or not ASSET_NAME.match(parts[1]):
            skipped.append(line)
            continue
        seen[parts[1]] = max(int(parts[0]), seen.get(parts[1], 0))
    cutoff = now - keep_days * 86400
    stamps = {name: now for name in current}
    delete = []
    for name in sorted(on_server - current):
        # Eintrag aus der Zukunft (Uhr falsch gestellt) zählt als jetzt.
        stamp = min(seen.get(name, now), now)
        if stamp < cutoff:
            delete.append(name)
        else:
            stamps[name] = stamp
    text = "".join(f"{stamps[name]} {name}\n" for name in sorted(stamps))
    return text, delete, skipped
