"""Adapter für den Open Data Webservice der Parlamentsdienste (ws.parl.ch).

Zugang: API-Schlüssel im Header X-API-KEY, aus der Umgebungsvariable PARL_API_KEY.
Bedingungen: Quelle «Parlamentsdienste der Bundesversammlung, Bern» nennen,
Daten inhaltlich nicht verändern, Downloaddatum zeigen, nicht als amtliche Publikation auftreten.

Spezifikation: https://ws.parl.ch/doc/v3/api-docs
Guidelines: https://ws.parl.ch/doc/api-guidelines.html
"""

import json
import os
import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ..councils import Council
from ..paths import RAW
from .base import store_raw

SOURCE = "parl_ws"
SOURCE_NAME = "Parlamentsdienste der Bundesversammlung, Bern"
BASE_URL = os.environ.get("PARL_BASE_URL", "https://ws.parl.ch")
SPEC_PATH = "/doc/v3/api-docs"
API_PREFIX = "/api/v1"  # explizite Version, wie in den Guidelines empfohlen
LANGS = ("de", "fr", "it")  # mehr bietet die Schnittstelle nicht
PAGE_SIZE = 1000  # Maximum gemäss Spezifikation; nie zwischen Seiten ändern


def client(timeout: float = 120) -> httpx.Client:
    """Client der Schnittstelle. timeout in Sekunden pro Anfrage; kürzer nur für die
    Vorabfrage (monitor check), die in wenigen Minuten fertig sein muss."""
    key = os.environ.get("PARL_API_KEY")
    if not key:
        raise RuntimeError("PARL_API_KEY fehlt. Lokal in .env setzen, in CI als GitHub-Secret.")
    return httpx.Client(
        base_url=BASE_URL,
        headers={"X-API-KEY": key, "Accept": "application/json"},
        timeout=timeout,
        transport=httpx.HTTPTransport(retries=3),
    )


def get_json(c: httpx.Client, path: str, params: dict | None = None):
    res = c.get(path, params=params)
    res.raise_for_status()
    return res.json(), str(res.url)


def paged(
    c: httpx.Client, path: str, params: dict, lang: str = "de"
) -> Iterator[tuple[int, dict, str]]:
    """Liefert alle Seiten eines Endpunkts und prüft, dass nichts fehlt.

    Sortierung nach id und feste Seitengrösse halten das Paging stabil (Guidelines).
    Am Ende muss die Zahl der Elemente totalElements entsprechen.
    """
    page = 0
    seen = 0
    while True:
        query = {**params, "page": page, "size": PAGE_SIZE, "sort": "id", "lang": lang}
        payload, url = get_json(c, path, {**query, "withCounts": "true"})
        seen += len(payload["content"])
        yield page, payload, url
        if not payload["page"]["hasNext"]:
            total = payload["page"].get("totalElements")
            if total is None:
                raise RuntimeError(f"{path}: totalElements fehlt trotz withCounts")
            if total != seen:
                raise RuntimeError(f"{path}: {seen} Elemente geladen, {total} erwartet")
            return
        page += 1


def fetch_spec() -> None:
    """Lädt die OpenAPI-Spezifikation nach data/raw/parl_ws/openapi.json."""
    with client() as c:
        payload, url = get_json(c, SPEC_PATH)
    store_raw(SOURCE, "openapi", payload, url)


def find_session(c: httpx.Client, name: str) -> dict:
    """Sucht eine Session über ihren Namen, z. B. «Wintersession 2026»."""
    matches = []
    for _, payload, _ in paged(c, f"{API_PREFIX}/sessions", {}):
        matches += [s for s in payload["content"] if s["name"] == name]
    if len(matches) != 1:
        raise RuntimeError(f"Session «{name}» nicht eindeutig gefunden ({len(matches)} Treffer).")
    return matches[0]


def in_session(vote_start: str, session: dict) -> bool:
    """Liegt eine Abstimmung (Ortszeit) zwischen erstem und letztem Tag der Session?"""
    return str(session["start"])[:10] <= vote_start[:10] <= str(session["end"])[:10]


def session_vote_ids(index: list[dict], session: dict) -> list[int]:
    """Ständerat: Abstimmungen einer Session aus dem Verzeichnis aller Abstimmungen.

    Die Schnittstelle führt beim Ständerat keine Session (session = null, und
    /sessions/{id}/votes-cs gibt 404). Die Zuordnung geschieht deshalb über das Datum.
    Geprüft 6.12.2026: Seit 2022 liegt jede Abstimmung in genau einer Session.
    """
    return sorted(v["id"] for v in index if in_session(v["start"], session))


def _store_votes_nc(c: httpx.Client, folder: str, sid: int, root: Path | None = None) -> list[dict]:
    """Speichert die Abstimmungen der Session und gibt sie (de) zurück."""
    votes = []
    for lang in LANGS:
        path = f"{API_PREFIX}/sessions/{sid}/votes-nc"
        for page, payload, url in paged(c, path, {}, lang):
            store_raw(SOURCE, f"{folder}/votes_{lang}_p{page:03d}", payload, url, root)
            if lang == "de":
                votes += payload["content"]
    return votes


# Verzeichnis aller Abstimmungen des Ständerats, nur ID und Beginn (klein, rund 8 Seiten).
CS_INDEX = (f"{API_PREFIX}/votes-cs", {"include": "id,start"})


def _store_votes_cs(
    c: httpx.Client, folder: str, session: dict, root: Path | None = None
) -> list[dict]:
    # 1. Verzeichnis aller Abstimmungen (CS_INDEX).
    index = []
    for page, payload, url in paged(c, *CS_INDEX):
        store_raw(SOURCE, f"{folder}/index_p{page:03d}", payload, url, root)
        index += payload["content"]
    if not index:
        # Störung, nicht «keine Abstimmungen»: Das Verzeichnis führt alle Jahre
        raise RuntimeError(f"{CS_INDEX[0]}: Verzeichnis der Abstimmungen leer")
    vote_ids = session_vote_ids(index, session)
    if not vote_ids:
        return []
    wanted = set(vote_ids)
    votes = []
    # 2. Abstimmungen im ID-Bereich der Session. Die IDs steigen nicht streng mit der Zeit,
    # der Bereich kann also fremde Abstimmungen enthalten. Die Transformation filtert sie
    # über das Verzeichnis heraus und prüft, dass keine fehlt.
    query = {"q": f"and(ge(id,{vote_ids[0]}),le(id,{vote_ids[-1]}))"}
    for lang in LANGS:
        for page, payload, url in paged(c, f"{API_PREFIX}/votes-cs", query, lang):
            store_raw(SOURCE, f"{folder}/votes_{lang}_p{page:03d}", payload, url, root)
            if lang == "de":
                votes += [v for v in payload["content"] if v["id"] in wanted]
    return votes


def _store_businesses(
    c: httpx.Client, folder: str, votes: list[dict], root: Path | None = None
) -> int:
    """Geschäfte der Abstimmungen in de, fr, it unverändert, dazu die Sachbereiche.

    Amtliche Angaben für den Geschäftskontext (Typ, Sachbereiche, Departement,
    Kommission, Status, Zusammenfassung). Texte erzeugt die Pipeline daraus keine.
    """
    # Manche Abstimmungen (z. B. Wahlen, Ordnungsanträge) führen ein Geschäft ohne ID.
    business_ids = sorted(
        {b["id"] for v in votes if (b := v.get("business")) and b.get("id") is not None}
    )
    for bid in business_ids:
        for lang in LANGS:
            payload, url = get_json(c, f"{API_PREFIX}/businesses/{bid}", {"lang": lang})
            store_raw(SOURCE, f"{folder}/businesses/{bid}_{lang}", payload, url, root)
    for lang in LANGS:
        payload, url = get_json(c, f"{API_PREFIX}/topics", {"lang": lang, "size": PAGE_SIZE})
        if payload["page"].get("hasNext"):
            raise RuntimeError("Mehr Sachbereiche als eine Seite, Abruf anpassen")
        store_raw(SOURCE, f"{folder}/topics_{lang}", payload, url, root)
    return len(business_ids)


def raw_folder(council: Council, session_id: int, root: Path | None = None) -> Path:
    """Ordner der Snapshots einer Session; root statt data/raw z. B. für monitor recheck."""
    return (RAW if root is None else root) / SOURCE / council.slug / f"session_{session_id}"


class NoVotesError(RuntimeError):
    """Der Rat hat in dieser Session nicht abgestimmt (z. B. Sondersession des Nationalrats)."""


def fetch_session(council: Council, name: str) -> Path:
    """Lädt Abstimmungen und Einzelstimmen einer Session eines Rats unverändert nach raw/.

    Die Einzelstimmen werden pro Abstimmung geladen. Das ist robuster als ein grosser
    gefilterter Abruf, der in Zeitüberschreitungen lief.
    Gibt den Ordner zurück, in dem die Rohdaten liegen.
    """
    with client() as c:
        return _fetch(c, council, find_session(c, name))


def fetch_session_record(council: Council, session: dict) -> Path:
    """Wie fetch_session, für eine Session aus list_sessions."""
    with client() as c:
        return _fetch(c, council, session)


def fetch_snapshot_into(c: httpx.Client, council: Council, session: dict, root: Path) -> Path:
    """Wie fetch_session_record, aber unter root/parl_ws statt data/raw (monitor recheck).

    Gleiche Anfragen, gleicher Client (Zeitlimit, Wiederholungen); schreibt nie in data/raw.
    """
    target, raw = (root / SOURCE).resolve(), RAW.resolve()
    if target == raw or raw in target.parents or target in raw.parents:
        raise RuntimeError("Nachkontrolle schreibt nie in data/raw")
    return _fetch(c, council, session, root)


def sessions_from(min_id: int, c: httpx.Client | None = None) -> list[dict]:
    """Alle Sessionen ab einer Session-ID (für den Zeitplan), nach Beginn sortiert."""
    if c is None:
        with client() as own:
            return sessions_from(min_id, own)
    sessions = []
    for _, payload, _ in paged(c, f"{API_PREFIX}/sessions", {"q": f"ge(id,{min_id})"}):
        sessions += payload["content"]
    return sorted(sessions, key=lambda s: s["start"])


def live_vote_ids(c: httpx.Client, council: Council, sessions: list[dict]) -> dict[str, list[int]]:
    """Vorabfrage (monitor check): Kennungen der Abstimmungen pro Session, ohne Rohdaten.

    Gleiche Zuordnung wie beim Abruf: Nationalrat alle Einträge von /sessions/{id}/votes-nc,
    Ständerat das Verzeichnis (CS_INDEX) gefiltert mit session_vote_ids. Nur die Kennungen,
    nichts wird gespeichert. Ein Rat ohne Abstimmungen in der Session ergibt eine leere Liste.
    """
    out: dict[str, list[int]] = {}
    if not sessions:
        return out
    if council.api == "nc":
        for s in sessions:
            path = f"{API_PREFIX}/sessions/{s['id']}/votes-nc"
            ids = [v["id"] for _, p, _ in paged(c, path, {"include": "id"}) for v in p["content"]]
            out[str(s["id"])] = sorted(set(ids))
        return out
    index = [v for _, p, _ in paged(c, *CS_INDEX) for v in p["content"]]
    for s in sessions:
        out[str(s["id"])] = session_vote_ids(index, s)
    return out


def snapshot_vote_ids(council: Council, folder: Path) -> list[int]:
    """Kennungen der Abstimmungen, die der Adapter der Session zuordnet, aus den Rohdaten.

    Wie live_vote_ids, aber aus einem gespeicherten Snapshot (für abstimmungen.json im
    Release). Bewusst aus den Rohdaten, nicht aus dem Export: Der Export kann Abstimmungen
    auslassen, die Vorabfrage sieht sie trotzdem.
    """
    if council.api == "nc":
        ids = [
            v["id"]
            for f in sorted(folder.glob("votes_de_p*.json"))
            for v in json.loads(f.read_text(encoding="utf-8"))["payload"]["content"]
        ]
        return sorted(set(ids))
    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))["payload"]
    index = [
        v
        for f in sorted(folder.glob("index_p*.json"))
        for v in json.loads(f.read_text(encoding="utf-8"))["payload"]["content"]
    ]
    return session_vote_ids(index, session)


def list_sessions(legislature: int) -> list[dict]:
    """Alle Sessionen ab einer Legislatur, nach Beginn sortiert."""
    with client() as c:
        sessions = []
        query = {"q": f"ge(legislature,{legislature})"}
        for _, payload, _ in paged(c, f"{API_PREFIX}/sessions", query):
            sessions += payload["content"]
    return sorted(sessions, key=lambda s: s["start"])


def _fetch(c: httpx.Client, council: Council, session: dict, root: Path | None = None) -> Path:
    """Ein Snapshot unter root (Standard data/raw). Gleiche Anfragen wie jeder Abruf."""
    name = session["name"]
    sid = session["id"]
    if sid < council.first_complete_session:
        raise RuntimeError(
            f"{council.code}: Namenslisten erst ab Session {council.first_complete_session} "
            f"vollständig, «{name}» hat ID {sid}."
        )
    # Jeder Abruf ist ein eigener Snapshot und überschreibt nichts (Supervision F2).
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = raw_folder(council, sid, root) / stamp
    folder = str(target.relative_to((RAW if root is None else root) / SOURCE))
    store_raw(SOURCE, f"{folder}/session", session, f"{BASE_URL}{API_PREFIX}/sessions", root)
    for lang in LANGS[1:]:
        query = {"q": f"eq(id,{sid})"}
        for _, payload, url in paged(c, f"{API_PREFIX}/sessions", query, lang):
            if [x["id"] for x in payload["content"]] != [sid]:
                raise RuntimeError(f"Session {sid} in {lang} nicht eindeutig")
            store_raw(SOURCE, f"{folder}/session_{lang}", payload["content"][0], url, root)
    if council.api == "nc":
        votes = _store_votes_nc(c, folder, sid, root)
    else:
        votes = _store_votes_cs(c, folder, session, root)
    vote_ids = sorted(v["id"] for v in votes)
    if not vote_ids:
        # Unvollständigen Snapshot nicht liegen lassen: Er enthielte nur die Session.
        shutil.rmtree(target)
        raise NoVotesError(f"{council.code}: keine Abstimmungen in «{name}»")
    api = council.api
    # Fraktionsnamen pro Sprache: Einzelstimmen der ersten Abstimmung in fr und it.
    for lang in LANGS[1:]:
        path = f"{API_PREFIX}/votes-{api}/{vote_ids[0]}/votings"
        for page, payload, url in paged(c, path, {}, lang):
            store_raw(SOURCE, f"{folder}/groupnames_{lang}_p{page:03d}", payload, url, root)
    n_votings = 0
    for vid in vote_ids:
        for page, payload, url in paged(c, f"{API_PREFIX}/votes-{api}/{vid}/votings", {}):
            store_raw(SOURCE, f"{folder}/votings/{vid}_p{page:03d}", payload, url, root)
            n_votings += len(payload["content"])
    n_businesses = _store_businesses(c, folder, votes, root)
    print(
        f"{council.code} {session['name']} (id {sid}): "
        f"{len(vote_ids)} Abstimmungen, {n_votings} Einzelstimmen, {n_businesses} Geschäfte"
    )
    return target


def latest_snapshot(council: Council, session_id: int, root: Path | None = None) -> Path:
    """Neuester Snapshot einer Session in data/raw (oder unter root)."""
    snapshots = sorted(p for p in raw_folder(council, session_id, root).glob("*") if p.is_dir())
    if not snapshots:
        raise RuntimeError(f"Keine Rohdaten für {council.code}, Session {session_id}")
    return snapshots[-1]
