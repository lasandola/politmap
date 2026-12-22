"""Rohdaten eines Snapshots lesen und prüfen (P1).

Ein Snapshot ist ein Ordner mit den unveränderten Antworten von ws.parl.ch, wie ihn die
Pipeline ablegt und das Release-Archiv `rohdaten.tar.gz` enthält. Jede Datei hat die Form
`{url, downloaded_at, payload}`.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .config import council_slugs
from .files import Unreadable, read_bytes, read_json, report_unreadable
from .findings import Findings

# Stimm-Tokens der Schnittstelle: Ja, Nein, Enthaltung, nicht teilgenommen, entschuldigt,
# Präsidium, anwesend ohne Stimme
TOKENS = {"+", "-", "=", "0", "E", "P", "X"}
# So führt die Schnittstelle Ratsmitglieder ohne Fraktion.
NO_GROUP = "FRAKTIONSLOS"
UNREADABLE_LIMIT = 20  # einzeln genannte Dateien pro Snapshot, die Anzahl steht immer da


@dataclass
class RawVote:
    id: str
    session_id: int
    start: str
    subject: str | None
    business_id: int | None
    business_number: str | None
    result: dict[str, int]
    tally: Counter = field(default_factory=Counter)
    # Fraktion -> Token -> Anzahl; None = ohne Fraktion (fraktionslos)
    groups: dict[str | None, Counter] = field(default_factory=dict)
    members: dict[str | None, set[int]] = field(default_factory=dict)
    # Abkürzung des Geschäftstyps (business.type.abbreviation der deutschen Antwort), unverändert
    business_type: str | None = None
    # draft.number der deutschen Antwort, unverändert (None ohne draft oder ohne Nummer)
    draft_number: object = None
    # vote.number der deutschen Antwort, unverändert (Nummer im Bulletin; docs/texte.md,
    # Kurzbeschriebe zu Vorlagen: voteNumber)
    number: object = None

    @property
    def day(self) -> str:
        return self.start[:10]


@dataclass(frozen=True)
class Organ:
    """Kommission bei einem Geschäft, wie sie in competentOrgans eines Entwurfs steht."""

    lang: str
    organ_id: int | None
    role: str | None  # Stammdaten 128: 1281001 federführend, 1281002 Mitbericht
    ended: bool
    council_key: str | None
    name: str


@dataclass
class Snapshot:
    path: Path
    council: str
    session: dict
    downloaded_at: str
    votes: list[RawVote]
    business_topics: dict[int, list[str]]
    # Geschäft -> Kommissionen aus allen Sprachen (für die Prüfung der Kommission)
    business_organs: dict[int, list[Organ]]
    # Vor- und Nachnamen nur im Speicher, für die Warnung «Name ausserhalb amtlicher Texte»
    member_names: set[str]
    files: dict[str, str]  # relativer Pfad -> SHA-256
    # Letzter Abruf von Abstimmungen und Einzelstimmen (status final, wenn nach Sessionsende)
    fetched_at: str | None = None

    @property
    def session_id(self) -> int:
        return int(self.session["id"])


def _pages(folder: Path, pattern: str, times: dict[Path, str] | None = None) -> list[dict]:
    """Inhalt aller Seiten; times sammelt den Abrufzeitpunkt jeder gelesenen Datei."""
    items: list[dict] = []
    for f in sorted(folder.glob(pattern)):
        env = read_json(f)
        if times is not None:
            times[f] = env["downloaded_at"]
        items.extend(env["payload"]["content"])
    return items


def _checksums(folder: Path) -> dict[str, str]:
    return {
        str(f.relative_to(folder)): hashlib.sha256(read_bytes(f)).hexdigest()
        for f in sorted(folder.rglob("*.json"))
    }


def load_snapshot(folder: Path, council: str, seats: int, findings: Findings) -> Snapshot:
    """Snapshot lesen und dabei P1 prüfen. Fehler landen in findings, nicht als Ausnahme; nur
    eine unlesbare Datei wirft Unreadable: Mit einem Teil der Rohdaten wird nie gerechnet."""
    where = f"{council} {folder.name}"
    env = read_json(folder / "session.json")
    session = env["payload"]
    start, end = date.fromisoformat(session["start"][:10]), date.fromisoformat(session["end"][:10])
    downloaded = [env["downloaded_at"]]

    # Letzter Abruf der Abstimmungen und Einzelstimmen (für den Status «abgeschlossen»)
    fetched: dict[Path, str] = {}
    raw_votes = _pages(folder, "votes_de_p*.json", fetched)
    downloaded += list(fetched.values())
    ids = [v["id"] for v in raw_votes]
    if len(ids) != len(set(ids)):
        findings.error("P1", "duplicate_vote", where, "Abstimmung doppelt in der Liste")

    votes: list[RawVote] = []
    names: set[str] = set()
    for v in raw_votes:
        vid = str(v["id"])
        w = f"{where} Abstimmung {vid}"
        business = v.get("business") or {}
        vote = RawVote(
            id=vid,
            session_id=int(session["id"]),
            start=v["start"],
            subject=v.get("subject"),
            business_id=business.get("id"),
            business_number=business.get("number"),
            result={k: int(n) for k, n in (v.get("result") or {}).items()},
            business_type=(business.get("type") or {}).get("abbreviation"),
            draft_number=(v.get("draft") or {}).get("number"),
            number=v.get("number"),
        )
        day = date.fromisoformat(v["start"][:10])
        if not start <= day <= end:
            findings.error(
                "P1",
                "vote_outside_session",
                w,
                "Abstimmung liegt ausserhalb der Session",
                expected=f"{start} bis {end}",
                actual=str(day),
            )
        ballots = _pages(folder / "votings", f"{vid}_p*.json", fetched)
        if not ballots:
            findings.error("P1", "no_ballots", w, "Keine Einzelstimmen")
        seen: set[int] = set()
        for b in ballots:
            member = b["assemblyMember"]
            mid = int(member["id"])
            if mid in seen:
                findings.error(
                    "P1", "duplicate_member", w, "Ratsmitglied doppelt in den Einzelstimmen"
                )
            seen.add(mid)
            token = (b.get("decision") or {}).get("token")
            if token not in TOKENS:
                findings.error("P1", "unknown_token", w, "Unbekannter Stimmcode", actual=token)
                continue
            if int((b.get("vote") or {}).get("id", v["id"])) != int(v["id"]):
                findings.error(
                    "P1", "foreign_ballot", w, "Einzelstimme gehört zu anderer Abstimmung"
                )
            group = (member.get("parliamentaryGroup") or {}).get("code") or None
            if group == NO_GROUP:
                group = None
            vote.tally[token] += 1
            vote.groups.setdefault(group, Counter())[token] += 1
            vote.members.setdefault(group, set()).add(mid)
            names.update(full_names(member))
        result = {k: n for k, n in vote.result.items() if n}
        if dict(vote.tally) != result:
            findings.error(
                "P1",
                "tally_mismatch",
                w,
                "Einzelstimmen pro Stimmcode stimmen nicht mit dem Resultat der Schnittstelle",
                expected=result,
                actual=dict(vote.tally),
            )
        if sum(vote.tally.values()) > seats:
            findings.error(
                "P1",
                "too_many_ballots",
                w,
                "Mehr Einzelstimmen als Sitze",
                expected=seats,
                actual=sum(vote.tally.values()),
            )
        elif sum(vote.tally.values()) < seats:
            findings.info(
                "P1",
                "vacancy",
                w,
                "Weniger Einzelstimmen als Sitze (Vakanz)",
                expected=seats,
                actual=sum(vote.tally.values()),
            )
        votes.append(vote)

    # Sachbereiche aller Sprachfassungen vereinigt (wie officialTopics im Export)
    topic_sets: dict[int, set[str]] = {}
    organs: dict[int, list[Organ]] = {}
    business_files = sorted((folder / "businesses").glob("*_*.json"))
    for f in business_files:
        lang = f.stem.rsplit("_", 1)[1]
        b = read_json(f)["payload"]
        topic_sets.setdefault(int(b["id"]), set()).update(
            str(t["topic"]["key"])
            for t in ((b.get("indexing") or {}).get("topics") or [])
            if (t.get("topic") or {}).get("key")
        )
        organs.setdefault(int(b["id"]), []).extend(_organs(b, lang))
    topics = {bid: sorted(keys) for bid, keys in topic_sets.items()}

    for f in sorted((folder / "votings").glob("*.json")):
        if f not in fetched:
            fetched[f] = read_json(f)["downloaded_at"]
    # Dateien, die keine Rechnung braucht (z. B. votes_fr_p*.json), müssen auch lesbar sein
    done = {folder / "session.json", *fetched, *business_files}
    for f in sorted(folder.rglob("*.json")):
        if f not in done:
            read_json(f)

    return Snapshot(
        path=folder,
        council=council,
        session=session,
        downloaded_at=max(downloaded),
        votes=votes,
        business_topics=topics,
        business_organs={k: sorted(set(v), key=repr) for k, v in organs.items()},
        member_names=names,
        files=_checksums(folder),
        fetched_at=max(fetched.values(), default=None),
    )


def report_unreadable_snapshot(e: Unreadable, folder: Path, where: str, findings: Findings) -> None:
    """Harter Befund snapshot_unreadable und file_unreadable für jede unlesbare Datei darin."""
    found = {e.path: e}
    for f in sorted(folder.rglob("*.json")):
        try:
            read_json(f)
        except Unreadable as other:
            found.setdefault(f, other)
    findings.error(
        "P1",
        "snapshot_unreadable",
        where,
        "Rohdaten-Snapshot nicht prüfbar, übersprungen: ohne alle Dateien wird nicht nachgerechnet",
        expected="alle Dateien lesbar",
        actual=f"{len(found)} nicht lesbar",
    )
    for x in list(found.values())[:UNREADABLE_LIMIT]:
        report_unreadable(x, "P1", findings)


def full_names(member: dict) -> tuple[str, ...]:
    """Volle Namen eines Ratsmitglieds aus assemblyMember einer Einzelstimme: «Vorname Nachname»
    und «Nachname Vorname» aus firstName und lastName, beide nicht leer, unverändert, mit einem
    Leerzeichen dazwischen (docs/texte.md, Namen von Ratsmitgliedern, Form (b)). Dieselbe Form
    sucht invariants.py ausserhalb amtlicher Texte und KI-Texte und `checks texts` für seine
    Hinweise (seit config/texts.yaml 0.22.0 keine Sperre mehr). Nur im Speicher."""
    first, last = member.get("firstName"), member.get("lastName")
    if first and last:
        return (f"{first} {last}", f"{last} {first}")
    return ()


def _organs(b: dict, lang: str) -> list[Organ]:
    """Kommissionen aller Entwürfe. Rolle und Ende stehen beim Eintrag, nicht beim Organ."""
    out = []
    for d in b.get("drafts") or []:
        for item in d.get("competentOrgans") or []:
            organ = item.get("organ") if isinstance(item.get("organ"), dict) else item
            if not organ.get("name"):
                continue
            entry = item if organ is not item else {}
            out.append(
                Organ(
                    lang=lang,
                    organ_id=organ.get("id"),
                    role=str((entry.get("type") or {}).get("key") or "") or None,
                    ended=entry.get("end") is not None,
                    council_key=str((organ.get("council") or {}).get("key") or "") or None,
                    name=organ["name"],
                )
            )
    return out


def find_snapshot(
    root: Path, snapshot: str, session_id: int | None = None, council: str | None = None
) -> Path | None:
    """Snapshot-Ordner unter root suchen (Pipeline-Ablage oder entpacktes Release-Archiv).
    council: Ordner, die nach der Ablage <rat>/session_<id>/<snapshot> dem anderen Rat gehören,
    zählen nicht (beide Räte können im selben Augenblick geladen sein)."""
    # Ist session.json eines Kandidaten unlesbar, wirft read_json Unreadable: nicht raten.
    # Zuerst die bekannten Ablagen, erst dann den ganzen Baum (Legislatur: viele Dateien).
    others = set(council_slugs()) - {council.lower()} if council else set()

    def usable(p: Path) -> bool:
        return p.absolute().parent.parent.name not in others and (p / "session.json").exists()

    direct = [root / snapshot]
    if session_id is not None:
        direct += [root / f"session_{session_id}" / snapshot]
        direct += [c / f"session_{session_id}" / snapshot for c in root.iterdir() if c.is_dir()]
    candidates = [p for p in direct if usable(p)]
    if not candidates:
        candidates = [p for p in root.rglob(snapshot) if p.is_dir() and usable(p)]
    if session_id is not None:
        candidates = [
            p
            for p in candidates
            if int(read_json(p / "session.json")["payload"]["id"]) == session_id
        ]
    return sorted(candidates)[0] if candidates else None


def check_one_session_per_vote(snapshots: list[Snapshot], council: str, findings: Findings) -> None:
    """Jede Abstimmung gehört zu genau einer Session (Ständerat: Zuordnung über das Datum)."""
    owner: dict[str, int] = {}
    for snap in snapshots:
        for v in snap.votes:
            if v.id in owner and owner[v.id] != snap.session_id:
                findings.error(
                    "P1",
                    "vote_in_two_sessions",
                    f"{council} Abstimmung {v.id}",
                    "Abstimmung in zwei Sessionen",
                    expected=owner[v.id],
                    actual=snap.session_id,
                )
            owner[v.id] = snap.session_id


def snapshot_folders(root: Path) -> list[Path]:
    """Alle Snapshot-Ordner (mit session.json) unter root, sortiert: Pipeline-Ablage
    (<rat>/session_<id>/<snapshot>) oder entpacktes Release-Archiv."""
    return sorted(f.parent for f in root.rglob("session.json"))


def member_names(folder: Path) -> set[str]:
    """Volle Namen (full_names) aus allen Einzelstimmen eines Snapshots (votings/*_p*.json, je
    Eintrag unter payload.content das Objekt assemblyMember), ohne die übrigen Prüfungen von
    load_snapshot. Für `checks texts`: dieselben Namen wie member_names des Snapshots (dort nur
    aus den Einzelstimmen der Abstimmungen unter votes_de, hier aus allen). Nur im Speicher."""
    names: set[str] = set()
    for f in sorted((folder / "votings").glob("*_p*.json")):
        for b in (read_json(f).get("payload") or {}).get("content") or []:
            if isinstance(b, dict) and isinstance(b.get("assemblyMember"), dict):
                names.update(full_names(b["assemblyMember"]))
    return names
