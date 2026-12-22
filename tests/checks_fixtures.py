"""Synthetische Rohdaten in der Struktur von ws.parl.ch, für die Tests von checks/."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

SESSION = {
    "id": 9999, "number": 1, "legislature": 52, "name": "Testsession",
    "start": "2026-11-30", "end": "2026-12-18",
}  # fmt: skip
# Fraktion -> Mitglieder. Fraktionslose: FRAKTIONSLOS. Summe 200 (Nationalrat).
MEMBERS = {"S": 41, "G": 23, "GL": 10, "M-E": 32, "RL": 27, "V": 66, "FRAKTIONSLOS": 1}
# Ständerat: Summe 46, GL unter der Mindestgrösse einer Fraktion.
MEMBERS_SR = {"S": 9, "G": 3, "GL": 1, "M-E": 14, "RL": 12, "V": 7}
ORDER = ["S", "G", "GL", "M-E", "RL", "V"]

# Muster: Fraktionen, die Ja stimmen (übrige Nein). Ergibt eine klare Links-rechts-Achse.
PATTERNS = [
    ({"S", "G", "GL", "M-E"}, "Detailberatung"),
    ({"M-E", "RL", "V"}, "Detailberatung"),
    ({"S", "G", "GL", "M-E", "RL"}, "Gesamtabstimmung"),
    ({"GL", "M-E", "RL", "V"}, "Detailberatung"),
    ({"S", "G", "M-E"}, "Eintreten"),
    ({"RL", "V"}, "Detailberatung"),
    ({"S", "G", "GL", "M-E", "V"}, "Schlussabstimmung"),
    ({"S", "G"}, "Detailberatung"),
]


def _envelope(payload: object) -> dict:
    return {"url": "https://ws.parl.ch/test", "downloaded_at": "2026-12-06T16:00:00+00:00",
            "payload": payload}  # fmt: skip


def _write(folder: Path, name: str, payload: object) -> None:
    target = folder / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(_envelope(payload)), encoding="utf-8")


def _page(content: list) -> dict:
    return {"content": content, "page": {"hasNext": False, "number": 0, "size": 1000}}


def _ballot(i: int, vid: int, token: str, group: str, council: str = "NR") -> dict:
    texts = {"+": "Ja", "-": "Nein", "=": "Enthaltung", "0": "Hat nicht teilgenommen",
             "E": "Entschuldigt", "P": "Präsidium", "X": "Anwesend"}  # fmt: skip
    return {
        "id": vid * 1000 + i,
        "decision": {"text": texts[token], "token": token},
        "assemblyMember": {
            "id": 100 + i, "lastName": f"Muster{i}", "firstName": "Test",
            "parliamentaryGroup": {"code": group, "name": f"Fraktion {group}"},
            "party": {"shortName": group}, "canton": {"abbreviation": "BE"},
            "council": {"abbreviation": council},
        },
        "vote": {"id": vid},
    }  # fmt: skip


def decisions(vid: int, members: dict[str, int] = MEMBERS) -> tuple[list[tuple[str, str]], str]:
    """(Token, Fraktion) pro Mitglied und Gegenstand der Abstimmung vid."""
    yes_groups, subject = PATTERNS[vid % len(PATTERNS)]
    out = []
    for group, n in members.items():
        for k in range(n):
            if group == "M-E" and k == 0:
                token = "P"  # Präsidium
            elif group == "FRAKTIONSLOS":
                token = "+"
            elif k < 1 + vid % 3:
                token = "0" if k % 2 else "E"  # Abwesende
            elif group in yes_groups:
                token = "+"
            else:
                token = "-"
            out.append((token, group))
    return out, subject


def special(vid: int, out: list[tuple[str, str]], subject: str):
    """Grenzfälle an bestimmten Abstimmungen."""
    if vid == 3:  # Fraktion gespalten: RL 13 Ja, 13 Nein
        rl = [i for i, (_, g) in enumerate(out) if g == "RL"]
        for j, i in enumerate(rl[1:]):
            out[i] = ("+" if j % 2 else "-", "RL")
    if vid == 5:  # Grüne enthalten sich geschlossen
        out = [("=" if g == "G" and t in "+-" else t, g) for t, g in out]
    if vid == 7:  # Stimmcode X und eine Vakanz (199 Einzelstimmen)
        out = out[:-1]
        out[5] = ("X", out[5][1])
    if vid == 9:  # fast einstimmig
        out = [("+" if t == "-" and k % 9 else t, g) for k, (t, g) in enumerate(out)]
    if vid == 13:  # Gleichstand im Rat: abwechselnd Ja und Nein
        voting = [i for i, (t, _) in enumerate(out) if t in "+-"]
        if len(voting) % 2:
            out[voting.pop()] = ("0", out[voting[-1]][1])
        for j, i in enumerate(voting):
            out[i] = ("+" if j % 2 else "-", out[i][1])
    if vid == 11:  # qualifiziertes Mehr verfehlt
        subject = "Art. 4 - Abstimmung über die Ausgabenbremse"
    return out, subject


# Geschäft -> amtliche Sachbereiche (für die Ausschnitte nach Thema)
BUSINESS_TOPICS = {1: ["1"], 2: ["1", "2"]}


# Kommissionen von Geschäft 2 (wie 26.051): (organ.id, Rolle, Rat, Kürzel, Ende).
# Rolle 1281001 federführend, 1281002 Mitbericht. Rat 1311000 NR, 1311001 SR.
COMMITTEES = [
    (10002, "1281002", "1311000", "FK-N", None),
    (10008, "1281001", "1311000", "SiK-N", None),
    (10015, "1281002", "1311001", "FK-S", None),
    (10021, "1281001", "1311001", "SiK-S", None),
    (10030, "1281002", "1311000", "KVF-N", "2026-10-30"),
]
LEAD_NR = 10008


def committee_name(organ_id: int, lang: str) -> str:
    short = next(c[3] for c in COMMITTEES if c[0] == organ_id)
    return f"Kommission {short} {lang}"


def _organs(lang: str) -> list[dict]:
    items = [
        {"start": "2026-09-02", "end": end, "type": {"key": role, "name": f"Rolle {role}"},
         "organ": {"id": oid, "name": committee_name(oid, lang), "shortName": short,
                   "council": {"key": council, "abbreviation": "?"}}}
        for oid, role, council, short, end in COMMITTEES
    ]  # fmt: skip
    # Je Sprache eine andere Reihenfolge: «die erste Kommission» wäre je Sprache eine andere.
    shift = {"de": 0, "fr": 1, "it": 3}[lang]
    return items[shift:] + items[:shift]


# Amtliche Ausgangslage von Geschäft 2 (mit Inline-Markup, wie die Schnittstelle sie liefert)
SUMMARY_HTML = {
    "de": "<p>Der Bundesrat beantragt das <strong>Test</strong>gesetz.</p><p>Es gilt ab 2027.</p>",
    "fr": "<p>Le Conseil fédéral propose la <strong>loi</strong> d’essai.</p>",
    "it": "<p>Il Consiglio federale propone la legge di prova.</p>",
}


def _business(bid: int, lang: str, committees: bool = False) -> dict:
    b = {
        "id": bid, "number": f"26.{bid:03d}", "title": f"Testgeschäft {bid} {lang}",
        "type": {"key": "1", "name": "Geschäft des Bundesrates", "abbreviation": "BRG"},
        "currentStatus": {"key": "1", "name": "Im Rat"},
        "indexing": {"topics": [{"topic": {"key": t, "name": f"Thema {t}"}}
                                for t in BUSINESS_TOPICS.get(bid, ["1"])]},
    }  # fmt: skip
    if committees and bid == 2:
        b["drafts"] = [{"id": 1, "competentOrgans": _organs(lang)}]
        b["businessSummary"] = {"initialSituation": SUMMARY_HTML[lang]}
    return b


def write_snapshot(
    root: Path,
    n_votes: int = 40,
    snapshot: str = "20261206T160000Z",
    session: dict | None = None,
    vid_offset: int = 0,
    committees: bool = False,
    n_businesses: int = 2,
    council: str = "nr",
) -> Path:
    """Snapshot einer Session. Weitere Sessionen mit eigener session und vid_offset (IDs).

    n_businesses: Abstimmungen reihum auf so viele Geschäfte verteilen (Determinismus braucht
    mehr als zwei, sonst ist die Summe der Anteile unabhängig von der Reihenfolge).

    committees: Geschäft 2 mit federführenden und mitberichtenden Kommissionen beider Räte
    und einer amtlichen Ausgangslage (für die Zitate der KI-Texte).

    council: «sr» mit MEMBERS_SR, Abstimmungen ohne Session und mit Verzeichnis (index_p000),
    wie die Schnittstelle sie für den Ständerat liefert.
    """
    members = MEMBERS if council == "nr" else MEMBERS_SR
    session = session or SESSION
    start = date.fromisoformat(session["start"])
    folder = root / council / f"session_{session['id']}" / snapshot
    _write(folder, "session", session)
    for lang in ("fr", "it"):
        _write(folder, f"session_{lang}", {**session, "name": f"{session['name']} {lang}"})
    votes = []
    for vid in range(1, n_votes + 1):
        out, subject = special(vid, *decisions(vid, members))
        uid = vid + vid_offset
        ballots = [_ballot(i, uid, t, g, council.upper()) for i, (t, g) in enumerate(out)]
        result = {t: 0 for t in ("+", "-", "=", "0", "E", "P")}
        for t, _ in out:
            result[t] = result.get(t, 0) + 1
        day = (start + timedelta(days=1 + vid // 15)).isoformat()
        clock = f"{10 + vid // 60}:{vid % 60:02d}"
        bid = 1 + vid % n_businesses
        votes.append({
            "id": uid, "number": vid, "subject": subject, "meaningYes": None, "meaningNo": None,
            "session": session if council == "nr" else None,
            "start": f"{day}T{clock}:00", "end": f"{day}T{clock}:20",
            "draft": {"number": 1, "title": "Entwurf"},
            "business": {"id": bid, "number": f"26.{bid:03d}",
                         "title": "Testgeschäft", "type": {"abbreviation": "BRG"}},
            "result": result,
        })  # fmt: skip
        _write(folder, f"votings/{uid}_p000", _page(ballots))
    if council == "sr":
        index = [{"id": v["id"], "start": v["start"]} for v in votes]
        _write(folder, "index_p000", _page(index))
    for lang in ("de", "fr", "it"):
        _write(folder, f"votes_{lang}_p000", _page(votes))
        for bid in range(1, max(n_businesses, len(BUSINESS_TOPICS)) + 1):
            _write(folder, f"businesses/{bid}_{lang}", _business(bid, lang, committees))
    groupnames = [_ballot(i, 1, "+", g, council.upper()) for i, g in enumerate(members)]
    for lang in ("fr", "it"):
        _write(folder, f"groupnames_{lang}_p000", _page(groupnames))
    return folder
