"""Offene Geschäfte früherer Sessionen neu laden (docs/methode.md, «Stand heute»).

Eine abgeschlossene Session wird nicht neu geladen, ihre Geschäfte gehen aber weiter. Darum lädt
`monitor build` einmal pro Tag, an dem Sessionen neu geladen werden, zusätzlich die noch offenen
Geschäfte der Legislatur (config/schedule.yaml, Block open_businesses).

Ablage: data/raw/parl_ws/<rat>/businesses_leg<n>/<Zeitstempel>/businesses/<id>_<lang>.json, jede
Datei unverändert wie von der Schnittstelle, mit URL und Downloadzeitpunkt. Ein Snapshot steht für
sich: Fassungen aus dem letzten, die neuer sind als jede Session und nicht neu geladen wurden
(inzwischen erledigt, oder der Abruf scheiterte), kommen als Kopie der Datei mit. So genügt
der neuste Ordner für Export, Release und Nachrechnung.
"""

import json
import re
import shutil
from datetime import UTC, datetime, time
from pathlib import Path
from time import monotonic
from zoneinfo import ZoneInfo

import httpx

from .config import Rules
from .councils import Council
from .export.stand import StandRules, needs_refresh
from .sources import parl_ws
from .sources.base import store_raw
from .transform.businesses import business_state
from .transform.parl_ws import ValidationError

ZURICH = ZoneInfo("Europe/Zurich")
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
STAMP = re.compile(r"^\d{8}T\d{6}Z$")
FOLDER = re.compile(r"^businesses_leg(\d+)$")
KIND = "openBusinesses"
# Ein Geschäft gilt als nicht ladbar, der Lauf geht mit dem alten Stand weiter
FETCH_ERRORS = (
    httpx.HTTPError,
    RuntimeError,
    ValidationError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
)
# Fehler am einzelnen Geschäft (gelöscht, unerwarteter Inhalt): keine Störung der Schnittstelle
CONTENT_ERRORS = (ValidationError, ValueError, KeyError, TypeError, AttributeError)
GONE = frozenset({400, 404, 410})


def folder_name(legislature: int) -> str:
    return f"businesses_leg{legislature}"


def base_folder(council: Council, legislature: int, root: Path) -> Path:
    return root / parl_ws.SOURCE / council.slug / folder_name(legislature)


def latest(council: Council, legislature: int, root: Path) -> Path | None:
    """Neuster vollständiger Snapshot offener Geschäfte (angefangene tragen einen Punkt)."""
    base = base_folder(council, legislature, root)
    found = sorted(p for p in base.glob("*") if p.is_dir() and STAMP.match(p.name))
    return found[-1] if found else None


def due(settings: dict, now: datetime, newest: Path | None) -> bool:
    """Einmal pro Zürcher Tag, ab der Uhrzeit `time`: beim ersten Lauf, der Sessionen neu lädt."""
    if not settings["enabled"]:
        return False
    local = now.astimezone(ZURICH)
    start = datetime.combine(local.date(), time.fromisoformat(settings["time"]), tzinfo=ZURICH)
    if local < start:
        return False
    if newest is None:
        return True
    fetched = datetime.strptime(newest.name, STAMP_FORMAT).replace(tzinfo=UTC)
    return fetched < start


def _downloaded(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _read_state(folder: Path, bid: int) -> dict:
    """Fassung eines Geschäfts; Fehler, wenn sie oder ihr Abrufzeitpunkt nicht lesbar ist."""
    state = business_state(folder, bid)
    if _downloaded(state["downloadedAt"]).tzinfo is None:
        raise ValueError("downloaded_at ohne Zeitzone")
    return state


def load(folder: Path | None) -> dict[int, dict]:
    """Geschäft -> {downloadedAt, status, drafts} aus einem Snapshot offener Geschäfte.
    Unlesbares zählt nicht (Warnung), dann gilt der Sessionsbericht."""
    if folder is None:
        return {}
    out: dict[int, dict] = {}
    ids = (p.name.removesuffix("_de.json") for p in (folder / "businesses").glob("*_de.json"))
    for bid in sorted(int(x) for x in ids if x.isdecimal()):
        try:
            out[bid] = _read_state(folder, bid)
        except FETCH_ERRORS as e:
            print(f"Warnung: Geschäft {bid} in {folder.name} nicht lesbar ({type(e).__name__})")
    return out


def newest_entries(reports: list[dict]) -> dict[int, tuple[str, dict]]:
    """Geschäft -> (Abruf, Eintrag) aus dem jüngsten Sessionsbericht dieses Rats, der es führt."""
    out: dict[int, tuple[str, dict]] = {}
    for r in reports:
        at = r["source"]["downloadedAt"]
        for bid, entry in r["businesses"].items():
            if int(bid) not in out or _downloaded(at) >= _downloaded(out[int(bid)][0]):
                out[int(bid)] = (at, entry)
    return out


def relevant(states: dict[int, dict], entries: dict[int, tuple[str, dict]]) -> dict[int, dict]:
    """Nur Fassungen, die neuer sind als der jüngste Sessionsbericht mit dem Geschäft."""
    return {
        bid: s
        for bid, s in states.items()
        if bid in entries and _downloaded(s["downloadedAt"]) > _downloaded(entries[bid][0])
    }


def merged(entry: dict, state: dict | None) -> dict:
    """Eintrag des Berichts mit `status` und `drafts` der neueren Fassung."""
    if state is None:
        return entry
    out = {k: v for k, v in entry.items() if k != "status" or state["status"]}
    return out | {k: state[k] for k in ("status", "drafts") if state[k] is not None}


def to_fetch(
    entries: dict[int, tuple[str, dict]],
    states: dict[int, dict],
    fresh: set[int],
    rules: Rules,
) -> list[int]:
    """Offene Geschäfte (stand.needs_refresh), ohne jene, die dieser Lauf schon neu lud.
    Der älteste Stand zuerst, dann nach ID: Was gestern nicht drankam, kommt heute zuerst."""
    params = StandRules.load(rules)

    def age(bid: int) -> tuple[datetime, int]:
        state = states.get(bid)
        return _downloaded(state["downloadedAt"] if state else entries[bid][0]), bid

    return sorted(
        (
            bid
            for bid, (_, entry) in entries.items()
            if bid not in fresh and needs_refresh(merged(entry, states.get(bid)), params)
        ),
        key=age,
    )


def _fetch_one(c: httpx.Client, target: Path, root: Path, bid: int) -> None:
    """Ein Geschäft in allen Sprachen: zuerst alles laden und prüfen, dann speichern."""
    loaded = []
    for lang in parl_ws.LANGS:
        payload, url = parl_ws.get_json(c, f"{parl_ws.API_PREFIX}/businesses/{bid}", {"lang": lang})
        if payload.get("id") != bid:
            raise ValueError(f"andere ID in {lang}")
        loaded.append((lang, payload, url))
    folder = target.relative_to(root / parl_ws.SOURCE)
    try:
        for lang, payload, url in loaded:
            store_raw(parl_ws.SOURCE, f"{folder}/businesses/{bid}_{lang}", payload, url, root)
        _read_state(target, bid)  # muss lesbar sein, sonst gilt der alte Stand
    except FETCH_ERRORS:
        _remove(target, bid)
        raise


def _remove(folder: Path, bid: int) -> None:
    for lang in parl_ws.LANGS:
        (folder / "businesses" / f"{bid}_{lang}.json").unlink(missing_ok=True)


def _copy(previous: Path, target: Path, bid: int) -> bool:
    """Alte Fassung unverändert übernehmen, ganz oder gar nicht."""
    try:
        for lang in parl_ws.LANGS:
            name = f"{bid}_{lang}.json"
            shutil.copy2(previous / "businesses" / name, target / "businesses" / name)
    except OSError as e:
        print(f"Warnung: Geschäft {bid} nicht übernommen ({type(e).__name__})")
        _remove(target, bid)
        return False
    return True


def _is_disruption(e: Exception) -> bool:
    """Störung der Schnittstelle (zählt für max_failures) statt Fehler am einzelnen Geschäft."""
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code not in GONE
    return not isinstance(e, CONTENT_ERRORS)


def fetch(
    council: Council,
    legislature: int,
    ids: list[int],
    previous: Path | None,
    keep: set[int],
    settings: dict,
    root: Path,
) -> Path | None:
    """Neuer Snapshot mit den Geschäften `ids`, dazu Kopien der Fassungen `keep` aus `previous`.

    Scheitert ein Geschäft, bleibt sein alter Stand (Warnung). Nach max_failures Störungen
    hintereinander oder nach max_minutes hört der Abruf auf, damit eine gestörte oder langsame
    Schnittstelle den Lauf nicht aufhält; der Rest behält den alten Stand. Ohne ein einziges
    geladenes Geschäft gibt es keinen neuen Snapshot: Rückgabe `previous`, der nächste Lauf des
    Tages versucht es wieder.
    """
    if not ids:
        return previous
    base = base_folder(council, legislature, root)
    stamp = datetime.now(UTC).strftime(STAMP_FORMAT)
    work, target = base / f".{stamp}", base / stamp
    done: set[int] = set()
    failed: list[int] = []
    in_row = 0
    deadline = monotonic() + 60 * float(settings["max_minutes"])
    try:
        with parl_ws.client(timeout=float(settings["timeout_seconds"])) as c:
            for i, bid in enumerate(ids):
                if monotonic() >= deadline:
                    print(
                        f"Warnung: Zeitlimit erreicht, {len(ids) - i} offene Geschäfte mit altem "
                        "Stand, sie kommen beim nächsten Abruf zuerst"
                    )
                    break
                try:
                    _fetch_one(c, work, root, bid)
                except FETCH_ERRORS as e:
                    failed.append(bid)
                    in_row = in_row + 1 if _is_disruption(e) else 0
                    print(f"Warnung: Geschäft {bid} nicht neu geladen ({type(e).__name__})")
                    if in_row >= int(settings["max_failures"]):
                        print("Warnung: Abruf offener Geschäfte abgebrochen, alter Stand bleibt")
                        break
                else:
                    done.add(bid)
                    in_row = 0
        if not done:
            return previous
        kept = sum(_copy(previous, work, bid) for bid in sorted(keep - done))
        work.rename(target)
    except (RuntimeError, OSError) as e:  # z. B. ohne API-Schlüssel, Ordner nicht schreibbar
        print(f"Warnung: offene Geschäfte nicht neu geladen: {e}")
        return previous
    finally:
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
    print(
        f"{council.code}: {len(done)} von {len(ids)} offenen Geschäften neu geladen"
        + (f", {len(failed)} gescheitert" if failed else "")
        + f", {kept} übernommen"
    )
    return target


def export_name(council: Council, legislature: int) -> str:
    return f"{council.slug}-leg{legislature}-open"


def write_export(
    council: Council, legislature: int, folder: Path | None, states: dict[int, dict], out_dir: Path
) -> Path:
    """Kleine Datei pro Rat für combine: neuere Fassung von status und drafts je Geschäft."""
    report_id = export_name(council, legislature)
    data = {
        "id": report_id,
        "kind": KIND,
        "council": council.code,
        "legislature": legislature,
        "source": {
            "name": parl_ws.SOURCE_NAME,
            "downloadedAt": max((s["downloadedAt"] for s in states.values()), default=None),
            "snapshot": folder.name if folder else None,
        },
        "businesses": {
            str(bid): {k: v for k, v in states[bid].items() if v is not None}
            for bid in sorted(states)
        },
    }
    path = out_dir / f"{report_id}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def update(
    council: Council,
    legislature: int,
    reports: list[dict],
    fresh: set[int],
    rules: Rules,
    settings: dict | None,
    root: Path,
    now: datetime,
) -> tuple[Path | None, dict[int, dict]]:
    """Snapshot offener Geschäfte, auf dem der Export beruht, und die neueren Fassungen.

    settings: Block open_businesses; None = nicht laden, nur den neusten Snapshot verwenden."""
    folder = latest(council, legislature, root)
    entries = newest_entries(reports)
    states = relevant(load(folder), entries)
    if settings is not None and due(settings, now, folder):
        ids = to_fetch(entries, states, fresh, rules)
        folder = fetch(council, legislature, ids, folder, set(states), settings, root)
        states = relevant(load(folder), entries)
    return folder, states
