"""Abgeleitete Dateien beider Räte (P4): session-<id>.json, legislature-<n>.json und
businesses/<k>.json.

Ab Regeln 0.18.0 zudem `stand` und `standAsOf` der Schalen und stand-<sessionId>.json (Regel in
stand.py), status und drafts aus der jüngsten Fassung (open_businesses.py).

Den Suchindex search-<lang>.json lädt dieses Modul mit, geprüft wird er in search.py.

Grundlage ist allein docs/methode.md, Abschnitt «Beide Räte zusammen» (mit «Legislatur beider
Räte»). Die Dateien zählen, paaren und übernehmen nur, was in den Sessionsberichten
`<rat>-<sessionId>.json` und den Legislaturberichten `<rat>-leg<n>.json` desselben Ordners
steht. Die Prüfung rechnet sie aus diesen Berichten ein zweites Mal aus und vergleicht Feld für
Feld. Die Berichte selbst prüfen P2 und P4.

Fehlen die abgeleiteten Dateien ganz, ist das kein Fehler (der Lauf eines Rats prüft ohne
combine). Sind welche da, müssen sie vollständig sein: jede Session mit Bericht und jede
Legislatur mit Legislaturbericht hat ihre Datei, alle Schalen 0 bis shards-1 sind da, keine
Datei ohne Bericht.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .config import Rules, council_slugs, load_rules
from .export_schema import json_type
from .files import JsonFiles
from .findings import Findings, TextTarget
from .leg_rules import LegislatureRules, is_input, legislature_rules
from .open_businesses import OpenFile, is_open, load_open, newer_version
from .stand import StandRules, business_stand, compact, expected_stand_file

SESSION_BOTH = re.compile(r"^session-(?P<session>\d+)\.json$")
LEGISLATURE_BOTH = re.compile(r"^legislature-(?P<leg>\d+)\.json$")
SHARD_FILE = re.compile(r"^(?P<k>\d+)\.json$")
# Suchindex: combine entfernt alle search-<zwei Kleinbuchstaben>.json und schreibt de, fr, it
SEARCH_FILE = re.compile(r"^search-(?P<lang>[a-z]{2})\.json$")
# Session-Stories (methode.md «Session-Stories»), geprüft in stories.py
STORIES_FILE = re.compile(r"^stories-(?P<session>\d+)\.json$")
# Stand heute je Geschäft (methode.md «Stand heute je Vorlage und Vorstoss»)
STAND_FILE = re.compile(r"^stand-(?P<session>\d+)\.json$")
STAND_KEYS = ("stand", "standAsOf")
SHARD_DIR = "businesses"
SHARDS = 64  # Anzahl Schalen, fest in docs/methode.md (Dateiformat, keine Schwelle)
# Nur diese Abstimmungen tragen in den Stationen groups (methode.md, Stationen). «proposal» gibt
# es erst ab Regeln 0.17.0; ältere Berichte haben den Typ nicht, darum ohne Abfrage der Version.
WITH_GROUPS = ("final", "overall", "proposal")
LIMIT = 20  # Abweichungen pro Datei in den Befunden, der Rest als Anzahl
SKIP = object()  # Methode legt den Wert nicht fest: nicht vergleichen


def is_combined(path: Path) -> bool:
    return bool(SESSION_BOTH.match(path.name) or LEGISLATURE_BOTH.match(path.name))


def is_search(path: Path) -> bool:
    return bool(SEARCH_FILE.match(path.name))


def is_stories(path: Path) -> bool:
    return bool(STORIES_FILE.match(path.name))


def is_stand(path: Path) -> bool:
    return bool(STAND_FILE.match(path.name))


def report_file_pattern() -> re.Pattern:
    names = "|".join(re.escape(c) for c in council_slugs())
    return re.compile(rf"^(?P<council>{names})-(?P<session>\d+)\.json$")


def legislature_file_pattern() -> re.Pattern:
    """Legislaturbericht <rat>-leg<n>.json (nicht die Sachbereiche <rat>-leg<n>-t….json)."""
    names = "|".join(re.escape(c) for c in council_slugs())
    return re.compile(rf"^(?P<council>{names})-leg(?P<leg>\d+)\.json$")


# Laden ------------------------------------------------------------------------------------


@dataclass
class Derived:
    """Abgeleitete Dateien eines Ordners."""

    folder: Path
    sessions: dict[int, tuple[Path, object]] = field(default_factory=dict)
    legislatures: dict[int, tuple[Path, object]] = field(default_factory=dict)
    shards: dict[str, tuple[Path, object]] = field(default_factory=dict)  # Dateiname -> Inhalt
    others: list[Path] = field(default_factory=list)  # fremde Dateien unter businesses/
    # Suchindex: Sprache -> (Datei, Inhalt, Text); der Text für die Prüfung des Formats
    search: dict[str, tuple[Path, object, str]] = field(default_factory=dict)
    # Session-Stories: Session-ID -> (Datei, Inhalt, Text); der Text für die Prüfung des Formats
    stories: dict[int, tuple[Path, object, str]] = field(default_factory=dict)
    # Stand heute: Session-ID -> (Datei, Inhalt, Text)
    stands: dict[int, tuple[Path, object, str]] = field(default_factory=dict)
    # Neuere Fassungen <rat>-leg<n>-open.json: Eingabe von combine, keine abgeleitete Datei
    opens: list[OpenFile] = field(default_factory=list)
    # Unlesbare Dateien (file_unreadable): fehlen oben, werden aber nicht als fehlend gemeldet
    unreadable: set[Path] = field(default_factory=set)

    @property
    def empty(self) -> bool:
        return not (
            self.sessions
            or self.legislatures
            or self.shards
            or self.others
            or self.search
            or self.stories
            or self.stands
            or any(not is_open(p) for p in self.unreadable)
        )

    def unreadable_file(self, name: str) -> bool:
        return self.folder / name in self.unreadable

    def documents(self) -> list[tuple[str, object]]:
        out = [(p.name, doc) for _, (p, doc) in sorted(self.sessions.items())]
        out += [(p.name, doc) for _, (p, doc) in sorted(self.legislatures.items())]
        out += [(f"{SHARD_DIR}/{p.name}", doc) for p, doc in self._shard_docs()]
        out += [(p.name, doc) for _, (p, doc, _) in sorted(self.search.items())]
        out += [(p.name, doc) for _, (p, doc, _) in sorted(self.stories.items())]
        out += [(p.name, doc) for _, (p, doc, _) in sorted(self.stands.items())]
        out += [(o.path.name, o.doc) for o in self.opens]
        return out

    def _shard_docs(self) -> list[tuple[Path, object]]:
        return [self.shards[n] for n in sorted(self.shards, key=_shard_sort)]


def _shard_sort(name: str) -> tuple:
    m = SHARD_FILE.match(name)
    return (0, int(m["k"])) if m else (1, name)


def load_derived(paths: list[Path], loader: JsonFiles | None = None) -> list[Derived]:
    """Abgeleitete Dateien aus jedem Ordner unter --export."""
    loader = loader or JsonFiles()
    out = []
    for p in paths:
        if not p.is_dir():
            continue
        d = Derived(p)
        for f in sorted(p.glob("session-*.json")):
            m = SESSION_BOTH.match(f.name)
            if m and (got := loader.read(f)):
                d.sessions[int(m["session"])] = (f, got[0])
        for f in sorted(p.glob("legislature-*.json")):
            m = LEGISLATURE_BOTH.match(f.name)
            if m and (got := loader.read(f)):
                d.legislatures[int(m["leg"])] = (f, got[0])
        for f in sorted(p.glob("search-*.json")):
            m = SEARCH_FILE.match(f.name)
            if m and (got := loader.read(f)):
                d.search[m["lang"]] = (f, *got)
        for f in sorted(p.glob("stories-*.json")):
            m = STORIES_FILE.match(f.name)
            if m and (got := loader.read(f)):
                d.stories[int(m["session"])] = (f, *got)
        for f in sorted(p.glob("stand-*.json")):
            m = STAND_FILE.match(f.name)
            if m and (got := loader.read(f)):
                d.stands[int(m["session"])] = (f, *got)
        d.opens = load_open(p, loader)
        sub = p / SHARD_DIR
        if sub.is_dir():
            for f in sorted(sub.iterdir()):
                if f.is_file() and SHARD_FILE.match(f.name):
                    if got := loader.read(f):
                        d.shards[f.name] = (f, got[0])
                else:
                    d.others.append(f)
        d.unreadable = {f for f in loader.unreadable if f.parent in (p, sub)}
        out.append(d)
    return out


# Hilfen -----------------------------------------------------------------------------------


def _time(text: str) -> datetime:
    return datetime.fromisoformat(str(text))


def _vote_key(v: dict) -> tuple:
    return (_time(v["start"]), int(v["id"]))


_TOKEN = re.compile(r"[0-9]+|[^0-9]+")


def natural(text: object) -> list[tuple]:
    """Natürliche Sortierung nach methode.md: Ziffernfolgen als Zahl vor Text an derselben
    Stelle, Text nach Zeichencode, kürzere Folge mit gleichem Anfang zuerst."""
    if text is None:
        return []
    return [(0, int(t)) if t.isdigit() else (1, t) for t in _TOKEN.findall(str(text))]


def _draft_key(number: object) -> tuple:
    return (0,) if number is None else (1, natural(number))


def _result(v: dict) -> dict:
    r = v.get("result") or {}
    return {k: r.get(k) for k in ("yes", "no", "abstain", "outcome")}


def _positions(v: dict) -> list[dict]:
    return [{"group": g.get("group"), "position": g.get("position")} for g in v.get("groups") or []]


def vote_opposed(v: dict) -> bool:
    """Mindestens eine Fraktion mit der Position gegen das Ergebnis (split, abstain nicht)."""
    against = {"accepted": "no", "rejected": "yes"}.get((v.get("result") or {}).get("outcome"))
    return against is not None and any(g.get("position") == against for g in v.get("groups") or [])


@dataclass
class Rep:
    """Ein Sessionsbericht als Eingabe."""

    path: Path
    doc: dict
    council: str  # klein, aus dem Dateinamen
    rank: int  # Folge der Räte aus config/councils.yaml (NR vor SR)
    session: int
    downloaded: datetime
    by_business: dict[int, list[dict]]  # Abstimmungen pro Geschäft, geordnet

    @property
    def id(self) -> str:
        return self.doc.get("id")

    def entry(self, bid: int) -> dict | None:
        return (self.doc.get("businesses") or {}).get(str(bid))

    def fields(self) -> list[dict]:
        return list((self.doc.get("topicFields") or {}).get("fields") or [])

    def entry_fields(self, bid: int) -> list[str]:
        return list((self.entry(bid) or {}).get("topicFields") or [])

    @property
    def youngest_key(self) -> tuple:
        # jüngster Bericht: grösstes downloadedAt, dann NR vor SR, dann höhere Session-ID
        return (self.downloaded, -self.rank, self.session)


def _rep(path: Path, doc: dict, council: str, rank: int, session: int) -> Rep:
    by_business: dict[int, list[dict]] = {}
    for v in sorted(doc.get("votes") or [], key=_vote_key):
        bid = v.get("businessId")
        if bid is not None:
            by_business.setdefault(int(bid), []).append(v)
    downloaded = _time((doc.get("source") or {}).get("downloadedAt"))
    return Rep(path, doc, council, rank, session, downloaded, by_business)


def _ordered_fields(ids: set[str], order: list[str]) -> list[str]:
    known = [f for f in order if f in ids]
    return known + sorted(ids - set(known))


# Erwartete Session-Datei ------------------------------------------------------------------


def _patterns(p: dict | None) -> dict | None:
    if p is None:
        return None
    item_keys = ("index", "majority", "others", "type", "count", "share")
    cov = p.get("coverage")
    other = p.get("other")
    return {
        "items": [{k: i.get(k) for k in item_keys} for i in p.get("items") or []],
        "coverage": None if cov is None else {k: cov.get(k) for k in ("count", "share")},
        "other": None
        if other is None
        else {k: other.get(k) for k in ("count", "combinations", "maxCount")},
    }


def _top_business(r: Rep) -> dict | None:
    tb = r.doc.get("topBusiness")
    if not tb:
        return None
    entry = r.entry(tb.get("businessId"))
    if entry is None:  # methode.md sagt nicht, was dann in number und title steht
        return {**tb, "number": SKIP, "title": SKIP}
    return {**tb, "number": entry.get("number"), "title": entry.get("title")}


def _council_summary(r: Rep) -> dict:
    d = r.doc
    group_keys = ("code", "abbr", "name", "seats")
    return {
        "report": d.get("id"),
        "status": d.get("status"),
        "start": d.get("start"),
        "end": d.get("end"),
        "totals": d.get("totals"),
        "businesses": len(r.by_business),
        "groups": [{k: g.get(k) for k in group_keys} for g in d.get("groups") or []],
        "displayOrder": d.get("displayOrder"),
        "minVotes": d.get("minVotes"),
        "belowMinimum": d.get("belowMinimum"),
        "headline": d.get("headline"),
        "patterns": _patterns(d.get("patterns")),
        "topBusiness": _top_business(r),
    }


def _business_facts(bid: int, reps: list[Rep]) -> dict:
    """number, title, type eines Geschäfts aus dem jüngsten Bericht mit Abstimmungen dazu."""
    r = max((x for x in reps if bid in x.by_business), key=lambda x: x.youngest_key)
    entry = r.entry(bid)
    if entry is not None:
        return {k: entry.get(k) for k in ("number", "title", "type")}
    b = r.by_business[bid][0].get("business") or {}
    return {
        "number": b.get("number"),
        "title": b.get("title"),
        "type": {"code": None, "label": b.get("type")},
    }


def expected_session(sid: int, reps: list[Rep]) -> dict:
    reps = sorted(reps, key=lambda r: r.rank)
    first = reps[0].doc
    fields = reps[0].fields()
    order = [f.get("id") for f in fields]
    union: dict[int, set[str]] = {}
    for r in reps:
        for bid in r.by_business:
            union.setdefault(bid, set()).update(r.entry_fields(bid))
    topic_fields = []
    for f in fields:
        fid = f.get("id")
        item = {"id": fid, "label": f.get("label")}
        items = sorted(b for b, ids in union.items() if fid in ids)
        item["businesses"] = len(items)
        for r in reps:
            item[r.council] = sum(fid in r.entry_fields(b) for b in r.by_business)
        item["items"] = items
        topic_fields.append(item)

    pairs: dict[tuple, dict[str, list[dict]]] = {}
    for r in reps:
        for bid, votes in r.by_business.items():
            for v in votes:
                if v.get("voteType") != "final":
                    continue
                number = (v.get("draft") or {}).get("number")
                pairs.setdefault((bid, number), {}).setdefault(r.council, []).append(v)
    finals = []
    for (bid, _), by_council in pairs.items():
        facts = _business_facts(bid, reps)
        first_council = next(r.council for r in reps if r.council in by_council)
        last = by_council[first_council][-1].get("draft")
        votes = {}
        for r in reps:
            if r.council in by_council:
                votes[r.council] = [
                    {
                        "id": v.get("id"),
                        "start": v.get("start"),
                        "result": _result(v),
                        "groups": _positions(v),
                        "opposed": vote_opposed(v),
                        # ab Regeln 0.16.0 reine Kopien aus dem Bericht; ohne pattern null
                        "pattern": v.get("pattern"),
                        "filtered": v.get("filtered"),
                    }
                    for v in sorted(by_council[r.council], key=_vote_key)
                ]
        finals.append(
            {
                "businessId": bid,
                **facts,
                "draft": None
                if last is None
                else {"number": last.get("number"), "title": last.get("title")},
                "topicFields": _ordered_fields(union.get(bid, set()), order),
                "votes": votes,
                "opposed": any(vs[-1]["opposed"] for vs in votes.values()),
            }
        )
    finals.sort(key=lambda f: (natural(f["number"]), f["businessId"], _draft_key(_pair_draft(f))))
    summary = {"entries": len(finals), "opposed": sum(f["opposed"] for f in finals)}
    for r in reps:
        summary[r.council] = sum(r.council in f["votes"] for f in finals)

    councils_of: dict[int, int] = {}
    for r in reps:
        for bid in r.by_business:
            councils_of[bid] = councils_of.get(bid, 0) + 1
    tf_version = (first.get("topicFields") or {}).get("version")
    return {
        "id": f"session-{sid}",
        "kind": "sessionBoth",
        "sessionId": sid,
        "title": first.get("title"),
        "legislature": first.get("legislature"),
        "sessionType": first.get("sessionType"),
        "start": min((r.doc.get("start") for r in reps), key=date.fromisoformat),
        "end": max((r.doc.get("end") for r in reps), key=date.fromisoformat),
        "status": "final" if all(r.doc.get("status") == "final" for r in reps) else "provisional",
        "reports": {r.council: r.id for r in reps},
        "source": {
            r.council: {
                k: (r.doc.get("source") or {}).get(k)
                for k in ("name", "downloadedAt", "rulesVersion")
            }
            for r in reps
        },
        "topicFieldsVersion": tf_version,
        "councils": {r.council: _council_summary(r) for r in reps},
        "businesses": {
            "total": len(councils_of),
            "both": sum(n >= 2 for n in councils_of.values()),
        },
        "topicFields": topic_fields,
        "withoutField": sum(not ids for ids in union.values()),
        "finals": finals,
        "finalsSummary": summary,
    }


def _pair_draft(f: dict) -> object:
    return (f.get("draft") or {}).get("number") if isinstance(f, dict) else None


def _pair_key(f: object) -> tuple:
    return (f.get("businessId"), _pair_draft(f)) if isinstance(f, dict) else (None, None)


# Erwartete Legislatur-Datei ---------------------------------------------------------------


FINAL_VOTE_REF = ("id", "pattern", "filtered")


def _key_order(exp: object, act: object, path: str, out: list) -> None:
    """Reihenfolge der Schlüssel, wo methode.md sie vorschreibt (gleiche Schlüssel, andere Folge).
    Fehlende und fremde Schlüssel meldet diff."""
    if isinstance(exp, dict) and isinstance(act, dict) and set(exp) == set(act):
        if list(exp) != list(act):
            out.append((path, "Reihenfolge der Schlüssel", list(exp), list(act)))


def _is_number(value: object, n: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == n


def _session_entry(s: dict) -> dict:
    """Eintrag in sessions[] aus der (nachgerechneten) Session-Datei."""
    return {
        "sessionId": s["sessionId"],
        "title": s["title"],
        "sessionType": s["sessionType"],
        "start": s["start"],
        "end": s["end"],
        "status": s["status"],
        "councils": list(s["reports"]),
        "businesses": s["businesses"]["total"],
        "finals": dict(s["finalsSummary"]),
        "opposed": [f["opposed"] for f in s["finals"]],
        # ab Regeln 0.16.0: je Paar und Rat die Schlussabstimmungen mit id, pattern, filtered
        "finalVotes": [
            {
                c: [{k: v[k] for k in FINAL_VOTE_REF} for v in votes]
                for c, votes in f["votes"].items()
            }
            for f in s["finals"]
        ],
    }


def expected_legislature(n: int, reps: list[Rep], sessions: dict[int, dict]) -> dict:
    """legislature-<n>.json aus den Legislaturberichten (Kopf, Räte, Geschäfte, Themenfelder)
    und den nachgerechneten Session-Dateien mit legislature = n (Sessionen, Schlüsse)."""
    reps = sorted(reps, key=lambda r: r.rank)
    first = reps[0].doc
    fields = reps[0].fields()
    union: dict[int, set[str]] = {}
    present: dict[int, int] = {}
    for r in reps:
        for bid in r.by_business:
            union.setdefault(bid, set()).update(r.entry_fields(bid))
            present[bid] = present.get(bid, 0) + 1
    topic_fields = []
    for f in fields:
        fid = f.get("id")
        item = {"id": fid, "label": f.get("label")}
        item["businesses"] = sum(fid in ids for ids in union.values())
        for r in reps:
            item[r.council] = sum(fid in r.entry_fields(b) for b in r.by_business)
        topic_fields.append(item)

    entries = [
        _session_entry(s)
        for sid, s in sorted(sessions.items())
        if _is_number(s.get("legislature"), n)
    ]
    summary = {
        "entries": sum(e["finals"]["entries"] for e in entries),
        "opposed": sum(e["finals"]["opposed"] for e in entries),
    }
    for c in council_slugs():
        if any(c in e["councils"] for e in entries):
            summary[c] = sum(e["finals"].get(c, 0) for e in entries)
    tf_version = (first.get("topicFields") or {}).get("version")
    return {
        "id": f"legislature-{n}",
        "kind": "legislatureBoth",
        "legislature": n,
        "title": first.get("title"),
        "start": min((r.doc.get("start") for r in reps), key=date.fromisoformat),
        "end": max((r.doc.get("end") for r in reps), key=date.fromisoformat),
        "status": "final" if all(r.doc.get("status") == "final" for r in reps) else "provisional",
        "reports": {r.council: r.id for r in reps},
        "source": {
            r.council: {
                k: (r.doc.get("source") or {}).get(k)
                for k in ("name", "downloadedAt", "rulesVersion")
            }
            for r in reps
        },
        "topicFieldsVersion": tf_version,
        "councils": {r.council: _council_summary(r) for r in reps},
        "businesses": {
            "total": len(present),
            "both": sum(k == len(reps) for k in present.values()) if len(reps) >= 2 else 0,
        },
        "topicFields": topic_fields,
        "withoutField": sum(not ids for ids in union.values()),
        "sessions": entries,
        "finalsSummary": summary,
    }


# Erwartete Geschäfte (Schalen) ------------------------------------------------------------


def _station_key(r: Rep, bid: int) -> tuple:
    return (*_vote_key(r.by_business[bid][0]), r.rank, r.session)


def _station_vote(v: dict) -> dict:
    out = {
        "id": v.get("id"),
        "start": v.get("start"),
        "voteType": v.get("voteType"),
        "subject": v.get("subject"),
        "draft": v.get("draft"),
        "result": _result(v),
        "filtered": v.get("filtered"),
        "coalitionType": v.get("coalitionType"),
        "pattern": v.get("pattern"),
    }
    if v.get("voteType") in WITH_GROUPS:
        out["groups"] = _positions(v)
    return out


def _station(r: Rep, bid: int) -> dict:
    d = r.doc
    return {
        "report": d.get("id"),
        "council": r.council,
        "sessionId": r.session,
        "title": d.get("title"),
        "start": d.get("start"),
        "end": d.get("end"),
        "status": d.get("status"),
        "downloadedAt": (d.get("source") or {}).get("downloadedAt"),
        "votes": [_station_vote(v) for v in r.by_business[bid]],
    }


def _groups(r: Rep) -> list[dict]:
    order = list(r.doc.get("displayOrder") or [])
    groups = list(r.doc.get("groups") or [])
    pos = {c: i for i, c in enumerate(order)}
    ranked = sorted(
        enumerate(groups),
        key=lambda ig: (
            (0, pos[ig[1].get("code")], 0) if ig[1].get("code") in pos else (1, 0, ig[0])
        ),
    )
    return [{"code": g.get("code"), "abbr": g.get("abbr")} for _, g in ranked]


def _with_version(src: Rep, bid: int, opens: list[OpenFile]) -> tuple[dict, object]:
    """Eintrag des jüngsten Berichts, status und drafts aus der jüngsten Fassung (ab Regeln
    0.18.0), und standAsOf = Abruf der Fassung, die gilt."""
    entry = src.entry(bid)
    version = newer_version(bid, src.downloaded, opens)
    if version is None:
        return entry, (src.doc.get("source") or {}).get("downloadedAt")
    business = {k: v for k, v in entry.items() if k != "status"}
    business["drafts"] = version.get("drafts")
    if "status" in version:
        business["status"] = version["status"]
    return business, version["downloadedAt"]


def expected_business(
    bid: int,
    stations: list[Rep],
    councils: list[str],
    opens: list[OpenFile],
    rules: StandRules | None,
) -> dict:
    """rules None: Block stand nicht lesbar (stand_rules), der Stand wird nicht verglichen."""
    stations = sorted(stations, key=lambda r: _station_key(r, bid))
    with_entry = [r for r in stations if r.entry(bid) is not None]
    if with_entry:
        src = max(with_entry, key=lambda r: r.youngest_key)
        business, as_of = _with_version(src, bid, opens)
        stand = SKIP if rules is None else business_stand(business, rules)[0]
        labels = {f.get("id"): f.get("label") for f in src.fields()}
        source = {"name": (src.doc.get("source") or {}).get("name"), "report": src.id}
        topic_fields = [
            {"id": f, "label": labels.get(f)} for f in business.get("topicFields") or []
        ]
    else:
        b = stations[0].by_business[bid][0].get("business") or {}
        # methode.md: «type» aus der Abstimmung (Form offen) und «dieses Berichts» ohne Bericht
        business = {
            "id": bid,
            "number": b.get("number"),
            "title": b.get("title"),
            "type": SKIP,
            "topicFields": [],
        }
        source = SKIP
        topic_fields = []
        stand = as_of = SKIP
    groups, totals = {}, {}
    for c in councils:
        mine = [r for r in stations if r.council == c]
        if not mine:
            continue
        groups[c] = _groups(mine[-1])
        votes = [v for r in mine for v in r.by_business[bid]]
        totals[c] = {"votes": len(votes), "counted": sum(not v.get("filtered") for v in votes)}
    return {
        "businessId": bid,
        "source": source,
        "business": business,
        "stand": stand,
        "standAsOf": as_of,
        "topicFields": topic_fields,
        "groups": groups,
        "totals": totals,
        "stations": [_station(r, bid) for r in stations],
    }


# Vergleich --------------------------------------------------------------------------------


def _short(value: object) -> object:
    if isinstance(value, dict | list):
        text = json.dumps(value, ensure_ascii=False)
        return text if len(text) <= 120 else text[:119] + "…"
    return value


def diff(exp: object, act: object, path: str, out: list, councils: set[str]) -> None:
    """Abweichungen als (Pfad, Befund, erwartet, im Export). Typen streng (true ist nicht 1)."""
    if exp is SKIP:
        return
    if isinstance(exp, dict) and isinstance(act, dict):
        for k, ev in exp.items():
            p = f"{path}.{k}" if path else k
            if k not in act:
                if ev is not SKIP:
                    out.append((p, "fehlt im Export", _short(ev), "fehlt"))
            else:
                diff(ev, act[k], p, out, councils)
        for k in act:
            if k not in exp:
                p = f"{path}.{k}" if path else k
                out.append((p, "Feld nicht in der Methode", "fehlt", _short(act[k])))
        keys = [k for k in act if k in exp]
        if keys and set(keys) <= councils and keys != [k for k in exp if k in act]:
            out.append((path, "Reihenfolge der Räte (NR vor SR)", list(exp), list(act)))
        return
    if isinstance(exp, list) and isinstance(act, list):
        if len(exp) != len(act):
            out.append((path, "Anzahl Einträge", len(exp), len(act)))
            return
        for i, (e, a) in enumerate(zip(exp, act, strict=True)):
            diff(e, a, f"{path}[{i}]", out, councils)
        return
    if json_type(exp) != json_type(act) or exp != act:
        out.append((path, "Wert weicht ab", _short(exp), _short(act)))


class _Out:
    """Befunde einer Datei, höchstens LIMIT, danach eine Zeile mit der Anzahl."""

    def __init__(self, findings: Findings, label: str, target: TextTarget | None = None) -> None:
        self.f = findings
        self.label = label
        self.count: dict[str, int] = {}
        # Ziel jedes Befunds (Textbefund nach config/checks.yaml text_findings), sonst None
        self.target = target

    def error(self, code: str, where: str, message: str, expected=None, actual=None) -> None:
        n = self.count[code] = self.count.get(code, 0) + 1
        if n <= LIMIT:
            loc = f"{self.label}: {where}" if where else self.label
            self.f.error("P4", code, loc, message, expected=expected, actual=actual,
                         target=self.target)  # fmt: skip

    def diffs(self, code: str, items: list) -> None:
        for path, message, expected, actual in items:
            self.error(code, path, message, expected, actual)

    def close(self) -> None:
        for code, n in sorted(self.count.items()):
            if n > LIMIT:
                self.f.error(
                    "P4",
                    code,
                    self.label,
                    f"{n - LIMIT} weitere Abweichungen",
                    expected=0,
                    actual=n,
                    target=self.target,
                )


# Prüfung ----------------------------------------------------------------------------------


def expected_files(folder: Path, by_path: dict[Path, dict]) -> dict[str, dict]:
    """Alle abgeleiteten Dateien, wie sie nach methode.md aussehen müssen (Name -> Inhalt).
    Für Tests; Werte, die die Methode offen lässt, stehen als SKIP darin."""
    reps = _inputs(folder, by_path, _Out(Findings(), str(folder)))
    by_session: dict[int, list[Rep]] = {}
    by_business: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
        for bid in r.by_business:
            by_business.setdefault(bid, []).append(r)
    sessions = {sid: expected_session(sid, g) for sid, g in by_session.items()}
    out = {f"session-{sid}.json": doc for sid, doc in sessions.items()}
    for n, group in _leg_inputs(folder, by_path, _Out(Findings(), str(folder))).items():
        out[f"legislature-{n}.json"] = expected_legislature(n, group, sessions)
    rules = folder_rules(folder, by_path).stand()
    entries = expected_businesses(by_business, load_open(folder), rules)
    stands = _stands(entries)
    for sid, group in by_session.items():
        out[f"stand-{sid}.json"] = expected_stand_file(
            sid, sorted({b for r in group for b in r.by_business}), stands, rules.version
        )
    for k in range(SHARDS):
        bids = sorted(b for b in by_business if b % SHARDS == k)
        out[f"{SHARD_DIR}/{k}.json"] = {
            "id": f"businesses-{k}",
            "kind": "businessShard",
            "shard": k,
            "shards": SHARDS,
            "businesses": {str(b): entries[b] for b in bids},
        }
    return out


def folder_rules(
    folder: Path, by_path: dict[Path, dict], current: Rules | None = None
) -> LegislatureRules:
    """Regeln pro Legislatur aus allen Sessions- und Legislaturberichten des Ordners."""
    patterns = (report_file_pattern(), legislature_file_pattern())
    docs = {p.name: doc for p, doc in by_path.items() if is_input(folder, p, doc, patterns)}
    return legislature_rules(docs, current or load_rules())


def _check_rules(rules: LegislatureRules, folder: Path, findings: Findings, built: bool) -> None:
    """Widersprüche der Regeln. Ohne abgeleitete Dateien (Lauf eines Rats vor combine) eine
    Warnung: combine bräche ab, falsche Dateien gibt es noch keine."""
    for p in rules.problems:
        findings.add("P4", "error" if built else "warning", "combined_rules",
                     f"{folder.name}/{p.where}", f"{p.message} (combine bricht ab)",
                     expected=p.expected, actual=p.actual)  # fmt: skip


def expected_businesses(
    by_business: dict[int, list[Rep]], opens: list[OpenFile], rules: Rules
) -> dict[int, dict]:
    councils = council_slugs()
    parsed = parse_stand(rules)
    stand_rules = None if isinstance(parsed, str) else parsed
    return {
        b: expected_business(b, reps, councils, opens, stand_rules)
        for b, reps in by_business.items()
    }


def parse_stand(rules: Rules) -> StandRules | str:
    """Block stand, oder was daran für die heutige Methode fehlt (combine bricht dann ab)."""
    try:
        return StandRules(rules.raw["stand"])
    except (KeyError, TypeError, ValueError, AttributeError, re.error) as exc:
        return f"{type(exc).__name__}: {exc}"


def _stands(entries: dict[int, dict]) -> dict[int, dict]:
    return {b: {k: e[k] for k in STAND_KEYS} for b, e in entries.items()}


def _inputs(folder: Path, by_path: dict[Path, dict], out: _Out) -> list[Rep]:
    pattern = report_file_pattern()
    slugs = council_slugs()
    reps = []
    seen: dict[str, Path] = {}
    for path, doc in sorted(by_path.items()):
        m = pattern.match(path.name)
        if path.parent != folder or not m or doc.get("kind", "session") != "session":
            continue
        council, sid = m["council"], int(m["session"])
        rid = doc.get("id")
        if rid in seen:
            out.error("combined_input", path.name, "Bericht doppelt im Ordner",
                      expected=seen[rid].name, actual=rid)  # fmt: skip
        seen[rid] = path
        if rid != path.stem or str(doc.get("council", "")).lower() != council:
            out.error("combined_input", path.name, "Dateiname passt nicht zu id und council",
                      expected=path.stem, actual=f"{rid} ({doc.get('council')})")  # fmt: skip
        try:
            reps.append(_rep(path, doc, council, slugs.index(council), sid))
        except (KeyError, TypeError, ValueError) as exc:  # Beginn, ID oder Abruf unlesbar
            out.error("combined_input", path.name, "Bericht nicht lesbar für combine",
                      expected="start, id und source.downloadedAt lesbar",
                      actual=f"{type(exc).__name__}: {exc}")  # fmt: skip
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    for sid, group in sorted(by_session.items()):
        base = group[0].doc
        for r in group[1:]:
            for key in ("title", "legislature", "sessionType", "topicFields.version"):
                if key == "topicFields.version":
                    e = (base.get("topicFields") or {}).get("version")
                    a = (r.doc.get("topicFields") or {}).get("version")
                else:
                    e, a = base.get(key), r.doc.get(key)
                if e != a:
                    out.error("combined_input", f"Session {sid}: {key}",
                              "Berichte einer Session weichen voneinander ab (combine bricht ab)",
                              expected=_short(e), actual=_short(a))  # fmt: skip
    return reps


def session_reports(folder: Path, by_path: dict[Path, dict]) -> list[Rep]:
    """Sessionsberichte eines Ordners ohne Befunde (die meldet check_combined)."""
    return _inputs(folder, by_path, _Out(Findings(), str(folder)))


def _leg_inputs(folder: Path, by_path: dict[Path, dict], out: _Out) -> dict[int, list[Rep]]:
    """Legislaturberichte <rat>-leg<n>.json mit kind = legislature, nach Legislatur."""
    pattern = legislature_file_pattern()
    slugs = council_slugs()
    by_leg: dict[int, list[Rep]] = {}
    seen: dict[str, Path] = {}
    for path, doc in sorted(by_path.items()):
        m = pattern.match(path.name)
        if path.parent != folder or not m or doc.get("kind") != "legislature":
            continue
        council, n = m["council"], int(m["leg"])
        rid = doc.get("id")
        if rid in seen:
            out.error("combined_input", path.name, "Legislaturbericht doppelt im Ordner",
                      expected=seen[rid].name, actual=rid)  # fmt: skip
        seen[rid] = path
        if rid != path.stem or str(doc.get("council", "")).lower() != council:
            out.error("combined_input", path.name, "Dateiname passt nicht zu id und council",
                      expected=path.stem, actual=f"{rid} ({doc.get('council')})")  # fmt: skip
        if not _is_number(doc.get("legislature"), n):
            out.error("combined_input", path.name, "legislature passt nicht zum Dateinamen",
                      expected=n, actual=_short(doc.get("legislature")))  # fmt: skip
        try:
            by_leg.setdefault(n, []).append(_rep(path, doc, council, slugs.index(council), n))
        except (KeyError, TypeError, ValueError) as exc:
            out.error("combined_input", path.name, "Legislaturbericht nicht lesbar für combine",
                      expected="start, id und source.downloadedAt lesbar",
                      actual=f"{type(exc).__name__}: {exc}")  # fmt: skip
    for n, group in sorted(by_leg.items()):
        base = group[0].doc
        for r in group[1:]:
            pairs = (
                ("title", base.get("title"), r.doc.get("title")),
                (
                    "topicFields.version",
                    (base.get("topicFields") or {}).get("version"),
                    (r.doc.get("topicFields") or {}).get("version"),
                ),
            )
            for key, e, a in pairs:
                if e != a:
                    out.error("combined_input", f"Legislatur {n}: {key}",
                              "Legislaturberichte weichen voneinander ab (combine bricht ab)",
                              expected=_short(e), actual=_short(a))  # fmt: skip
    return by_leg


def check_combined(derived: Derived, by_path: dict[Path, dict], findings: Findings) -> list[Rep]:
    """Session-Dateien und Schalen prüfen. Gibt die gelesenen Berichte zurück (für search.py)."""
    folder = derived.folder
    leg_rules = folder_rules(folder, by_path)
    _check_rules(leg_rules, folder, findings, not derived.empty)
    if derived.empty:
        pattern = report_file_pattern()
        names = [p.name for p in by_path if p.parent == folder]
        if len({m["council"] for n in names if (m := pattern.match(n))}) >= 2:
            findings.info("P4", "combined_absent", str(folder),
                          "Berichte beider Räte, aber keine abgeleiteten Dateien "
                          "(session-<id>.json, businesses/, search-<lang>.json): "
                          "nicht geprüft")  # fmt: skip
        return []
    out = _Out(findings, str(folder))
    reps = _inputs(folder, by_path, out)
    by_leg = _leg_inputs(folder, by_path, out)
    out.close()
    councils = council_slugs()
    by_session: dict[int, list[Rep]] = {}
    for r in reps:
        by_session.setdefault(r.session, []).append(r)
    sessions = {sid: expected_session(sid, g) for sid, g in by_session.items()}
    _check_sessions(derived, by_session, sessions, findings, set(councils))
    _check_legislatures(derived, by_leg, sessions, findings, set(councils))
    rules = leg_rules.stand()
    by_business: dict[int, list[Rep]] = {}
    for r in reps:
        for bid in r.by_business:
            by_business.setdefault(bid, []).append(r)
    entries = expected_businesses(by_business, derived.opens, rules)
    required = _stand_required(derived, reps, leg_rules.current.version)
    _check_shards(derived, entries, findings, councils, required)
    _check_stands(derived, by_session, entries, rules, findings, required)
    return reps


def _stand_required(derived: Derived, reps: list[Rep], current: str) -> bool:
    """Der Stand muss überall stehen, sobald ein Bericht den aktuellen Regelstand hat oder eine
    Datei des Ordners ihn schon führt. Sonst (combine vor Regeln 0.18.0) nur ein Hinweis."""
    if derived.stands or any(
        (r.doc.get("source") or {}).get("rulesVersion") == current for r in reps
    ):
        return True
    return any(
        isinstance(e, dict) and any(k in e for k in STAND_KEYS)
        for _, doc in derived.shards.values()
        if isinstance(doc, dict) and isinstance(doc.get("businesses"), dict)
        for e in doc["businesses"].values()
    )


def _check_stands(
    derived: Derived,
    by_session: dict[int, list[Rep]],
    entries: dict[int, dict],
    rules: Rules,
    findings: Findings,
    required: bool,
) -> None:
    """stand-<sessionId>.json gegen die Nachrechnung (nicht gegen die Schalen des Exports)."""
    folder = derived.folder
    stand_rules = parse_stand(rules)
    if isinstance(stand_rules, str):
        findings.error("P4", "stand_rules", f"{rules.source} ({rules.version}): stand",
                       "Block für die heutige Methode unvollständig, Stand nicht nachgerechnet "
                       "(combine bricht ab)",
                       expected="vollständiger Block stand", actual=stand_rules)  # fmt: skip
        return
    if stand_rules.conflicts:
        findings.error("P4", "stand_rules", f"{rules.source} ({rules.version}): stand",
                       "Schlüssel in mehr als einer Klasse oder zugleich Verfahren",
                       expected="höchstens eine Liste", actual=stand_rules.conflicts)  # fmt: skip
    if not required:
        findings.info("P4", "missing_field", f"{folder}: stand",
                      "Stand heute fehlt (Dateien vor Regeln 0.18.0)",
                      expected="stand, standAsOf und stand-<id>.json", actual="fehlt")  # fmt: skip
        return
    unclear = [
        str(e["business"].get("number") or b)
        for b, e in sorted(entries.items())
        if e["stand"] is not SKIP and business_stand(e["business"], stand_rules)[1]
    ]
    if unclear:
        findings.info("P4", "stand_contradiction", str(folder),
                      f"{len(unclear)} Geschäfte ohne Eintrag für einen Entwurf: nach den "
                      "Beschlüssen offen, amtlich erledigt", actual=unclear)  # fmt: skip
    for sid in sorted(set(by_session) - set(derived.stands)):
        if derived.unreadable_file(f"stand-{sid}.json"):
            continue
        findings.error("P4", "combined_missing", f"{folder}/stand-{sid}.json",
                       "Session mit Bericht ohne Datei zum Stand",
                       expected=sorted(r.id for r in by_session[sid]), actual="fehlt")  # fmt: skip
    for sid in sorted(set(derived.stands) - set(by_session)):
        path = derived.stands[sid][0]
        findings.error("P4", "combined_orphan", str(path),
                       "Datei zum Stand ohne Sessionsbericht im Ordner",
                       expected="kein Bericht", actual=path.name)  # fmt: skip
    stands = _stands(entries)
    for sid in sorted(set(by_session) & set(derived.stands)):
        path, doc, text = derived.stands[sid]
        out = _Out(findings, path.name)
        bids = sorted({b for r in by_session[sid] for b in r.by_business})
        exp = expected_stand_file(sid, bids, stands, rules.version)
        items: list = []
        if not isinstance(doc, dict) or not isinstance(doc.get("businesses"), dict):
            out.error("stand_mismatch", "businesses", "Kein Objekt", "object", json_type(doc))
            continue
        diff({k: v for k, v in exp.items() if k != "businesses"},
             {k: v for k, v in doc.items() if k != "businesses"}, "", items, set())  # fmt: skip
        want, got = exp["businesses"], doc["businesses"]
        for key in [k for k in want if k not in got]:
            items.append((f"businesses.{key}", "Geschäft der Session fehlt", "vorhanden", "fehlt"))
        for key in [k for k in got if k not in want]:
            items.append((f"businesses.{key}", "Geschäft ohne Abstimmung in der Session",
                          "kein Eintrag", key))  # fmt: skip
        out.diffs("stand_mismatch", items)
        orders: list = []
        _key_order(exp, doc, "(Datei)", orders)
        common = [k for k in got if k in want]
        if common != [k for k in want if k in got]:
            orders.append(("businesses", "Schlüssel nicht nach businessId aufsteigend",
                           _short([k for k in want if k in got]), _short(common)))  # fmt: skip
        out.diffs("stand_order", orders)
        for key in common:
            where = _stand_where(key, entries[int(key)])
            _compare_stand(want[key], got[key], where, out)
            if isinstance(got[key], dict):
                extra = [k for k in got[key] if k not in STAND_KEYS]
                if extra:
                    out.error("stand_mismatch", where, "Feld nicht in der Methode",
                              list(STAND_KEYS), extra)  # fmt: skip
        if text != compact(doc):
            out.error("stand_format", "", "Format weicht ab",
                      "ohne Einrückung wie der Suchindex, Umlaute unverändert, ohne "
                      "Zeilenumbruch am Ende", "anderes Format")  # fmt: skip
        out.close()


def _stand_where(key: str, entry: dict) -> str:
    return f"businesses.{key} ({entry['business'].get('number')})"


def _compare_stand(exp: dict, act: object, where: str, out: _Out) -> None:
    """stand und standAsOf eines Geschäfts (Schale oder stand-<id>.json)."""
    if not isinstance(act, dict):
        out.error("stand_mismatch", where, "Kein Objekt", "object", json_type(act))
        return
    for key in STAND_KEYS:
        if exp[key] is SKIP:
            continue
        if key not in act:
            out.error("missing_field", f"{where}.{key}",
                      "Feld fehlt im Export mit aktuellem Regelstand",
                      expected=_short(exp[key]), actual="fehlt")  # fmt: skip
            continue
        items: list = []
        e, a = exp[key], act[key]
        if isinstance(a, list) and isinstance(e, list) and len(a) != len(e):
            items.append((f"{where}.{key}", "Anzahl Entwürfe mit Stand", _short(e), _short(a)))
        else:
            diff(e, a, f"{where}.{key}", items, set())
        out.diffs("stand_mismatch", items)
        if not items and isinstance(e, list):
            orders: list = []
            for i, (x, y) in enumerate(zip(e, a, strict=True)):
                _key_order(x, y, f"{where}.{key}[{i}]", orders)
            out.diffs("stand_order", orders)
    keys = [k for k in act if k in ("business", *STAND_KEYS)]
    order = [k for k in ("business", *STAND_KEYS) if k in act]
    if "business" in act:  # Schale: stand und standAsOf direkt nach business
        at = list(act).index("business")
        keys = list(act)[at : at + len(order)]
    if keys != order:
        out.error("stand_order", where, "Reihenfolge der Schlüssel", order, keys)


def _check_legislatures(
    derived: Derived, by_leg: dict, sessions: dict[int, dict], findings: Findings, councils: set
) -> None:
    for n in sorted(set(by_leg) - set(derived.legislatures)):
        if derived.unreadable_file(f"legislature-{n}.json"):
            continue
        findings.error("P4", "combined_missing", f"{derived.folder}/legislature-{n}.json",
                       "Legislatur mit Legislaturbericht ohne abgeleitete Datei",
                       expected=sorted(r.id for r in by_leg[n]), actual="fehlt")  # fmt: skip
    for n in sorted(set(derived.legislatures) - set(by_leg)):
        path, _ = derived.legislatures[n]
        findings.error("P4", "combined_orphan", str(path),
                       "Abgeleitete Datei ohne Legislaturbericht im Ordner",
                       expected="kein Legislaturbericht", actual=path.name)  # fmt: skip
    for n in sorted(set(by_leg) & set(derived.legislatures)):
        path, doc = derived.legislatures[n]
        out = _Out(findings, path.name)
        if not isinstance(doc, dict):
            out.error("legislature_both_mismatch", "", "Datei ist kein Objekt", "object",
                      json_type(doc))  # fmt: skip
            continue
        exp = expected_legislature(n, by_leg[n], sessions)
        _compare_legislature(exp, doc, out, councils)
        out.close()


def _compare_legislature(exp: dict, act: dict, out: _Out, councils: set) -> None:
    items: list = []
    diff(
        {k: v for k, v in exp.items() if k != "sessions"},
        {k: v for k, v in act.items() if k != "sessions"},
        "",
        items,
        councils,
    )
    out.diffs("legislature_both_mismatch", items)
    if "sessions" not in act:
        out.error("legislature_both_sessions", "sessions", "fehlt im Export",
                  expected=[e["sessionId"] for e in exp["sessions"]], actual="fehlt")  # fmt: skip
        return
    entries = act["sessions"]
    if not isinstance(entries, list):
        out.error("legislature_both_sessions", "sessions", "Keine Liste", "array",
                  json_type(entries))  # fmt: skip
        return
    exp_ids = [e["sessionId"] for e in exp["sessions"]]
    act_ids = [e.get("sessionId") if isinstance(e, dict) else None for e in entries]
    if exp_ids != act_ids:
        message = (
            "Reihenfolge der Sessionen (aufsteigend nach sessionId)"
            if sorted(map(str, exp_ids)) == sorted(map(str, act_ids))
            else "Sessionen (Session-Dateien mit dieser Legislatur) weichen ab"
        )
        out.error("legislature_both_sessions", "sessions", message, _short(exp_ids),
                  _short(act_ids))  # fmt: skip
    found = {e.get("sessionId"): e for e in entries if isinstance(e, dict)}
    items = []
    for e in exp["sessions"]:
        sid = e["sessionId"]
        if sid in found:
            diff(e, found[sid], f"sessions[{sid}]", items, councils)
            _key_order(e, found[sid], f"sessions[{sid}]", items)
    out.diffs("legislature_both_mismatch", items)


def _check_sessions(
    derived: Derived, by_session: dict, sessions: dict, findings: Findings, councils: set
) -> None:
    for sid in sorted(set(by_session) - set(derived.sessions)):
        if derived.unreadable_file(f"session-{sid}.json"):
            continue
        findings.error("P4", "combined_missing", f"{derived.folder}/session-{sid}.json",
                       "Session mit Bericht ohne abgeleitete Datei",
                       expected=sorted(r.id for r in by_session[sid]), actual="fehlt")  # fmt: skip
    for sid in sorted(set(derived.sessions) - set(by_session)):
        path, _ = derived.sessions[sid]
        findings.error("P4", "combined_orphan", str(path),
                       "Abgeleitete Datei ohne Sessionsbericht im Ordner",
                       expected="kein Bericht", actual=path.name)  # fmt: skip
    for sid in sorted(set(by_session) & set(derived.sessions)):
        path, doc = derived.sessions[sid]
        out = _Out(findings, path.name)
        if not isinstance(doc, dict):
            out.error(
                "session_both_mismatch", "", "Datei ist kein Objekt", "object", json_type(doc)
            )
            continue
        exp = sessions[sid]
        _compare_session(exp, doc, out, councils)
        out.close()


def _compare_session(exp: dict, act: dict, out: _Out, councils: set) -> None:
    items: list = []
    diff(
        {k: v for k, v in exp.items() if k != "finals"},
        {k: v for k, v in act.items() if k != "finals"},
        "",
        items,
        councils,
    )
    out.diffs("session_both_mismatch", items)
    finals = act.get("finals")
    if not isinstance(finals, list):
        out.error("session_both_finals", "finals", "Keine Liste", "array", json_type(finals))
        return
    exp_keys = [_pair_key(f) for f in exp["finals"]]
    act_keys = [_pair_key(f) for f in finals]
    missing = [k for k in exp_keys if k not in act_keys]
    extra = [k for k in act_keys if k not in exp_keys]
    dupes = sorted({k for k in act_keys if act_keys.count(k) > 1}, key=str)
    if missing or extra or dupes:
        out.error("session_both_finals", "finals",
                  "Paarung der Schlussabstimmungen (Geschäft, Erlass) weicht ab",
                  expected=_short([list(k) for k in missing]),
                  actual=_short([list(k) for k in extra + dupes]))  # fmt: skip
    elif exp_keys != act_keys:
        i = next(i for i, (e, a) in enumerate(zip(exp_keys, act_keys, strict=True)) if e != a)
        out.error("session_both_finals", f"finals[{i}]", "Reihenfolge der Schlussabstimmungen",
                  expected=list(exp_keys[i]), actual=list(act_keys[i]))  # fmt: skip
    found = dict(zip(act_keys, finals, strict=True))
    items = []
    for key, f in zip(exp_keys, exp["finals"], strict=True):
        if key in found:
            where = f"finals[{key[0]}/{key[1]}]"
            diff(f, found[key], where, items, councils)
            act_votes = found[key].get("votes") if isinstance(found[key], dict) else None
            for c, votes in f["votes"].items():
                got = act_votes.get(c) if isinstance(act_votes, dict) else None
                if isinstance(got, list) and len(got) == len(votes):
                    for i, (e, a) in enumerate(zip(votes, got, strict=True)):
                        _key_order(e, a, f"{where}.votes.{c}[{i}]", items)
    out.diffs("session_both_mismatch", items)


def _check_shards(
    derived: Derived, expected: dict[int, dict], findings: Findings, councils: list, stand: bool
) -> None:
    """expected: Geschäft -> nachgerechneter Eintrag; stand: Stand heute muss dastehen."""
    folder = derived.folder
    where = f"{folder}/{SHARD_DIR}"
    for path in derived.others:
        findings.error("P4", "combined_orphan", f"{where}/{path.name}",
                       "Datei unter businesses/ ist keine Schale",
                       expected="<k>.json", actual=path.name)  # fmt: skip
    stated = {
        doc.get("shards")
        for _, doc in derived.shards.values()
        if isinstance(doc, dict) and isinstance(doc.get("shards"), int)
    }
    shards = stated.pop() if len(stated) == 1 and not stated - {SHARDS} else SHARDS
    present = {int(SHARD_FILE.match(n)["k"]): n for n in derived.shards}
    unreadable = {k for k in range(shards) if derived.unreadable_file(f"{SHARD_DIR}/{k}.json")}
    for k in range(shards):
        if k not in present and k not in unreadable:
            findings.error("P4", "combined_missing", f"{where}/{k}.json", "Schale fehlt",
                           expected=f"alle Schalen 0 bis {shards - 1}", actual="fehlt")  # fmt: skip
    for k, name in sorted(present.items()):
        if k >= shards:
            findings.error("P4", "combined_orphan", f"{where}/{name}",
                           "Schale ausserhalb 0 bis shards-1 (älteres Format?)",
                           expected=f"0 bis {shards - 1}", actual=k)  # fmt: skip

    seen: dict[int, str] = {}
    for k, name in sorted(present.items()):
        if k >= shards:
            continue
        path, doc = derived.shards[name]
        out = _Out(findings, f"{SHARD_DIR}/{name}")
        if not isinstance(doc, dict):
            out.error("business_shard_mismatch", "", "Datei ist kein Objekt", "object",
                      json_type(doc))  # fmt: skip
            continue
        head = {"id": f"businesses-{k}", "kind": "businessShard", "shard": k, "shards": SHARDS}
        items: list = []
        diff(head, {x: doc.get(x) for x in head}, "", items, set())
        out.diffs("business_shard_mismatch", items)
        entries = doc.get("businesses")
        if not isinstance(entries, dict):
            out.error("business_shard_mismatch", "businesses", "Kein Objekt", "object",
                      json_type(entries))  # fmt: skip
            out.close()
            continue
        keys = []
        for key, entry in entries.items():
            if not re.fullmatch(r"[0-9]+", str(key)):
                out.error("business_shard_assignment", f"businesses.{key}",
                          "Schlüssel ist keine Geschäfts-ID", "Ziffern", key)  # fmt: skip
                continue
            bid = int(key)
            keys.append(bid)
            if bid % shards != k:
                out.error("business_shard_assignment", f"businesses.{key}",
                          f"Geschäft in der falschen Schale (businessId mod {shards})",
                          expected=bid % shards, actual=k)  # fmt: skip
            if bid in seen:
                out.error("business_shard_assignment", f"businesses.{key}",
                          "Geschäft in mehr als einer Schale", expected=seen[bid],
                          actual=name)  # fmt: skip
                continue
            seen[bid] = name
            if bid not in expected:
                out.error("business_shard_assignment", f"businesses.{key}",
                          "Geschäft ohne Abstimmung in einem Sessionsbericht des Ordners",
                          expected="kein Eintrag", actual=key)  # fmt: skip
                continue
            exp = expected[bid]
            _compare_business(exp, entry, f"businesses.{key}", out, set(councils))
            if stand:
                _compare_stand(exp, entry, _stand_where(key, exp), out)
        if keys != sorted(keys):
            i = next(i for i, (a, b) in enumerate(zip(keys, sorted(keys), strict=True)) if a != b)
            out.error("business_shard_assignment", "businesses",
                      "Schlüssel nicht nach businessId aufsteigend",
                      expected=sorted(keys)[i], actual=keys[i])  # fmt: skip
        out.close()
    missing = sorted(b for b in set(expected) - set(seen) if b % shards not in unreadable)
    if missing:
        findings.error("P4", "business_shard_assignment", where,
                       f"{len(missing)} Geschäfte mit Abstimmung fehlen in allen Schalen",
                       expected=_short(missing[:10]), actual="fehlt")  # fmt: skip


def _compare_business(exp: dict, act: object, path: str, out: _Out, councils: set) -> None:
    if not isinstance(act, dict):
        out.error("business_shard_mismatch", path, "Kein Objekt", "object", json_type(act))
        return
    items: list = []
    diff(
        {k: v for k, v in exp.items() if k not in ("stations", *STAND_KEYS)},
        {k: v for k, v in act.items() if k not in ("stations", *STAND_KEYS)},
        path,
        items,
        councils,
    )
    stations = act.get("stations")
    if not isinstance(stations, list):
        out.diffs("business_shard_mismatch", items)
        out.error("business_shard_stations", f"{path}.stations", "Keine Liste", "array",
                  json_type(stations))  # fmt: skip
        return
    exp_ids = [s["report"] for s in exp["stations"]]
    act_ids = [s.get("report") if isinstance(s, dict) else None for s in stations]
    if exp_ids != act_ids:
        message = (
            "Reihenfolge der Stationen"
            if sorted(exp_ids) == sorted(map(str, act_ids))
            else "Stationen (Berichte mit Abstimmungen zum Geschäft) weichen ab"
        )
        out.error("business_shard_stations", f"{path}.stations", message, exp_ids, act_ids)
    else:
        diff(exp["stations"], stations, f"{path}.stations", items, councils)
    out.diffs("business_shard_mismatch", items)
