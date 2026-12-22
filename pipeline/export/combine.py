"""Beide Räte zusammen: abgeleitete Dateien aus den Sessionsberichten (monitor combine).

Regeln: docs/methode.md, Abschnitt «Beide Räte zusammen». Es entsteht keine neue Kennzahl:
Die Dateien zählen, paaren und übernehmen nur, was in den Berichten `<rat>-<sessionId>.json`
(kind = session) und `<rat>-leg<n>.json` (kind = legislature) steht. Kopfdateien und
Sachbereichsberichte bleiben aussen vor, Rohdaten auch. Nur Standardbibliothek, damit der Schritt
beim Website-Bau schnell bleibt.

Ausgabe im selben Ordner: `session-<sessionId>.json` pro Session, `legislature-<n>.json` pro
Legislatur mit Legislaturbericht, die Geschäfte in `SHARDS` Schalen `businesses/<k>.json`
(k = businessId mod SHARDS), damit die Website wenige Dateien hochlädt, und pro Sprache den
Suchindex `search-<lang>.json` (Geschäfte mit Anzahl Abstimmungen je Sessionsbericht) für die
Suche im Browser, pro Session die Kartenstapel `stories-<sessionId>.json` (export/stories.py) und
der Stand heute jedes Geschäfts der Session `stand-<sessionId>.json` (export/stand.py). Status und
Entwürfe in den Schalen stammen aus der jüngsten Fassung, auch aus `<rat>-leg<n>-open.json`.
Gleiche Eingabe gibt Byte für Byte dieselbe Ausgabe.
"""

import json
import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import Rules, load_rules
from ..councils import councils
from .stand import StandRules, business_stand

SESSION_PREFIX = "session-"
SESSION_OUT = re.compile(r"^session-\d+\.json$")
LEGISLATURE_PREFIX = "legislature-"
LEGISLATURE_OUT = re.compile(r"^legislature-\d+\.json$")
BUSINESS_DIR = "businesses"
# Dateiformat, keine Regel: feste Zahl der Schalen, jede Schale nennt sie selbst (`shards`).
SHARDS = 64
# Nur bei diesen Abstimmungstypen stehen die Positionen der Fraktionen in den Stationen (die
# entscheidenden Abstimmungen eines Geschäfts: Schluss-, Gesamtabstimmung, Vorstoss).
STATION_GROUP_TYPES = ("final", "overall", "proposal")
PATTERN_ITEM_KEYS = ("index", "majority", "others", "type", "count", "share")
GROUP_KEYS = ("code", "abbr", "name", "seats")
# Schlussabstimmungen im Einzelnen in legislature-<n>.json (sessions[].finalVotes)
FINAL_VOTE_KEYS = ("id", "pattern", "filtered")
# Neuere Fassungen offener Geschäfte pro Rat (pipeline/open_businesses.py)
OPEN_KIND = "openBusinesses"
STAND_PREFIX = "stand-"
STAND_OUT = re.compile(r"^stand-\d+\.json$")
STORIES_OUT = re.compile(r"^stories-\d+\.json$")
SEARCH_PREFIX = "search-"
SEARCH_OUT = re.compile(r"^search-[a-z]{2}\.json$")
# Sprachen der Oberfläche (wie export/session.py), ein Suchindex pro Sprache.
SEARCH_LANGS = ("de", "fr", "it")
# Dateiformat, keine Regel: Spalten einer Zeile in `businesses` des Suchindex. Zeilen statt
# Objekte, weil der Index ganz geladen wird und die Schlüssel sonst rund ein Viertel ausmachen.
SEARCH_COLUMNS = ("id", "number", "title", "type", "topicFields", "votes", "last")


class CombineError(ValueError):
    """Widersprüchliche oder doppelte Berichte: combine schreibt dann nichts."""


@dataclass(frozen=True)
class ReportRules:
    """Regeln, mit denen die Berichte gerechnet sind (source.rules, source.rulesVersion)."""

    version: str | None
    raw: dict
    current: Rules  # config/rules.yaml, nur für Blöcke, die es in raw noch nicht gibt

    def of(self, main: str, *others: str) -> Rules:
        """Die Blöcke `main` und `others`, je aus den Berichten oder, wenn dort der ganze Block
        fehlt, aus der aktuellen rules.yaml. version = Version, aus der `main` stammt."""
        raw = {b: (self.raw if b in self.raw else self.current.raw)[b] for b in (main, *others)}
        version = self.version if main in self.raw else self.current.version
        return Rules(version=str(version), raw=raw)


def report_rules(reports: Iterable[dict], scope: str = "Berichte") -> ReportRules:
    """Gemeinsame Regeln dieser Berichte; bricht ab, wenn Version oder Inhalt abweichen."""
    found: dict[str | None, dict[str, list[str]]] = {}
    raw: dict = {}
    for r in reports:
        source = r["source"]
        version, own = source.get("rulesVersion"), source.get("rules") or {}
        if own and str(own.get("version")) != str(version):
            raise CombineError(
                f"{r['id']}: source.rulesVersion {version}, aber source.rules {own.get('version')}"
            )
        content = json.dumps(own, sort_keys=True, ensure_ascii=False)
        found.setdefault(version, {}).setdefault(content, []).append(r["id"])
        raw = own
    if len(found) > 1:
        listed = "; ".join(
            f"{v}: {', '.join(i for ids in found[v].values() for i in ids)}"
            for v in sorted(found, key=lambda v: _natural(v))
        )
        raise CombineError(f"{scope} mit verschiedenen Regelversionen: {listed}")
    for version, contents in found.items():
        if len(contents) > 1:
            listed = " gegen ".join(", ".join(ids) for ids in contents.values())
            raise CombineError(f"{scope}: Regeln {version} mit verschiedenem Inhalt: {listed}")
    return ReportRules(next(iter(found), None), raw, load_rules())


def rules_by_legislature(reports: Iterable[dict]) -> dict[int, ReportRules]:
    """Regeln pro Legislatur, aufsteigend. Innerhalb einer Legislatur müssen sie über beide Räte
    gleich sein; eine abgeschlossene wird nicht mehr neu gerechnet und behält ihre Regeln."""
    found: dict[int, list[dict]] = {}
    for r in reports:
        found.setdefault(_legislature(r), []).append(r)
    return {leg: report_rules(found[leg], f"Legislatur {leg}") for leg in sorted(found)}


def load_block(load, rules: Rules, name: str):
    """Block einlesen; fehlt darin etwas, das dieser Code braucht, ist das ein klarer Abbruch."""
    try:
        return load(rules)
    except (KeyError, TypeError, ValueError, AttributeError, re.error) as e:
        raise CombineError(
            f"Regeln {rules.version}, Block {name}: nicht verwendbar ({type(e).__name__}: {e}), "
            "Berichte mit den aktuellen Regeln neu rechnen"
        ) from None


def _council_order() -> list[str]:
    """Räte in der Reihenfolge von config/councils.yaml (NR vor SR), klein geschrieben."""
    return [c.slug for c in councils().values()]


def _dump(data: object) -> str:
    """Wie write_report: eingerückt mit einem Leerzeichen, Umlaute unverändert."""
    return json.dumps(data, ensure_ascii=False, indent=1)


def _dump_compact(data: object) -> str:
    """Suchindex: ohne Einrückung und Leerzeichen, Umlaute unverändert."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _natural(value: str | None) -> tuple:
    """Natürliche Sortierung: Ziffernfolgen als Zahl, «25.082» vor «25.1000»."""
    if value is None:
        return ()
    parts = re.findall(r"\d+|\D+", str(value))
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts)


def _downloaded(report: dict) -> datetime:
    return datetime.fromisoformat(report["source"]["downloadedAt"])


def _vote_key(v: dict) -> tuple:
    """Abstimmungen nach Beginn, bei gleichem Beginn nach ID als Zahl."""
    vid = str(v["id"])
    return (v["start"], int(vid) if vid.isdigit() else 0, vid)


def _legislature(report: dict) -> int:
    try:
        return int(report["legislature"])
    except (KeyError, TypeError, ValueError):
        raise CombineError(f"{report['id']}: ohne Legislatur") from None


def _session_id(report: dict) -> int:
    return int(str(report["id"]).split("-", 1)[1])


def load_session_reports(folder: Path) -> list[dict]:
    """Alle Sessionsberichte `<rat>-<sessionId>.json` im Ordner, nach Session und Rat.

    Bricht ab, wenn ein Bericht doppelt vorkommt oder der Dateiname nicht zur ID passt.
    """
    order = _council_order()
    name = re.compile(rf"^({'|'.join(map(re.escape, order))})-(\d+)\.json$")
    seen: dict[str, Path] = {}
    reports = []
    for path in sorted(folder.glob("*.json")):
        m = name.match(path.name)
        if not m:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(report, dict) or report.get("kind", "session") != "session":
            continue
        rid = report.get("id")
        if rid in seen:
            raise CombineError(f"Bericht {rid} doppelt: {seen[rid].name} und {path.name}")
        seen[rid] = path
        if rid != path.stem or str(report.get("council", "")).lower() != m[1]:
            raise CombineError(
                f"{path.name}: Bericht {rid} (Rat {report.get('council')}) passt nicht zum Namen"
            )
        reports.append(report)
    return sorted(reports, key=lambda r: (_session_id(r), order.index(_council(r))))


def load_legislature_reports(folder: Path) -> list[dict]:
    """Alle Legislaturberichte `<rat>-leg<n>.json` (kind = legislature), nach Legislatur und Rat.

    Sachbereichsberichte (`<rat>-leg<n>-t….json`) und Kopfdateien (`.head.json`) passen nicht
    zum Muster. Bricht ab, wenn Dateiname, `id`, `council` oder `legislature` nicht passen.
    """
    order = _council_order()
    name = re.compile(rf"^({'|'.join(map(re.escape, order))})-leg(\d+)\.json$")
    reports = []
    for path in sorted(folder.glob("*.json")):
        m = name.match(path.name)
        if not m:
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(report, dict) or report.get("kind") != "legislature":
            continue
        if (
            report.get("id") != path.stem
            or str(report.get("council", "")).lower() != m[1]
            or str(report.get("legislature")) != str(int(m[2]))
        ):
            raise CombineError(
                f"{path.name}: Bericht {report.get('id')} (Rat {report.get('council')}, "
                f"Legislatur {report.get('legislature')}) passt nicht zum Namen"
            )
        reports.append(report)
    return sorted(reports, key=lambda r: (int(r["legislature"]), order.index(_council(r))))


def load_open_businesses(folder: Path) -> list[dict]:
    """Neuere Fassungen offener Geschäfte `<rat>-leg<n>-open.json`, nach Rat und Legislatur.
    Ältere Releases haben die Datei nicht: leere Liste."""
    order = _council_order()
    name = re.compile(rf"^({'|'.join(map(re.escape, order))})-leg(\d+)-open\.json$")
    out = []
    for path in sorted(folder.glob("*.json")):
        m = name.match(path.name)
        if not m:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("kind") != OPEN_KIND
            or data.get("id") != path.stem
            or str(data.get("council", "")).lower() != m[1]
            or str(data.get("legislature")) != str(int(m[2]))
        ):
            raise CombineError(f"{path.name}: Inhalt passt nicht zum Namen")
        out.append(data)
    return sorted(out, key=lambda d: (order.index(_council(d)), int(d["legislature"])))


def _council(report: dict) -> str:
    return str(report["council"]).lower()


def _same(reports: dict[str, dict], key: str, sid: int, scope: str = "Session"):
    """Wert, der in allen Berichten einer Session (oder Legislatur) gleich sein muss."""
    values = {c: r.get(key) for c, r in reports.items()}
    distinct = {_dump(v) for v in values.values()}
    if len(distinct) > 1:
        raise CombineError(f"{scope} {sid}: {key} widersprüchlich: {values}")
    return next(iter(values.values()))


def _topic_version(reports: dict[str, dict], sid: int | None, scope: str = "Session") -> str | None:
    versions = {
        c: (r.get("topicFields") or {}).get("version")
        for c, r in reports.items()
        if (r.get("topicFields") or {}).get("version") is not None
    }
    if len(set(versions.values())) > 1:
        raise CombineError(f"{scope} {sid}: Themenfelder in verschiedenen Versionen: {versions}")
    return next(iter(versions.values()), None)


def _votes_by_business(report: dict) -> dict[int, list[dict]]:
    """Abstimmungen mit Geschäft, pro Geschäft; Abstimmungen ohne Geschäft zählen nirgends."""
    out: dict[int, list[dict]] = {}
    for v in report["votes"]:
        bid = v.get("businessId")
        if bid is not None:
            out.setdefault(int(bid), []).append(v)
    return out


def _business_entry(report: dict, bid: int, vote: dict) -> dict:
    """Eintrag des Geschäfts im Bericht; fehlt er, bricht combine ab (methode.md)."""
    entry = (report.get("businesses") or {}).get(str(bid))
    if entry is None:
        raise CombineError(f"{report['id']}: Geschäft {bid} hat Abstimmungen, aber keinen Eintrag")
    if not entry.get("number"):
        raise CombineError(f"{report['id']}: Geschäft {bid} ohne Nummer")
    known = {f["id"] for f in (report.get("topicFields") or {}).get("fields") or []}
    if unknown := set(entry.get("topicFields") or []) - known:
        raise CombineError(f"{report['id']}: Geschäft {bid} mit unbekanntem Themenfeld {unknown}")
    return entry


def _latest(candidates: list[tuple[str, dict]]) -> tuple[str, dict]:
    """Bericht mit dem jüngsten Abruf; Gleichstand: Rat in der Folge NR vor SR, dann die
    höhere Session-ID."""
    order = _council_order()
    return min(
        candidates,
        key=lambda cr: (
            -_downloaded(cr[1]).timestamp(),
            order.index(cr[0]),
            -_session_id(cr[1]),
        ),
    )


def _fields_of(reports: dict[str, dict], bid: int) -> set[str]:
    """Vereinigung der Themenfelder des Geschäfts aus allen Berichten der Session."""
    out: set[str] = set()
    for r in reports.values():
        out |= set(((r.get("businesses") or {}).get(str(bid)) or {}).get("topicFields") or [])
    return out


def _field_list(reports: dict[str, dict]) -> list[dict]:
    """Themenfelder (id, label) in der Reihenfolge der Berichte (= config/topics.yaml)."""
    for r in reports.values():
        fields = (r.get("topicFields") or {}).get("fields")
        if fields:
            return [{"id": f["id"], "label": f.get("label")} for f in fields]
    return []


def opposed(vote: dict) -> bool:
    """Mindestens eine Fraktion mit Position gegen das Ergebnis: Nein bei angenommen, Ja bei
    abgelehnt. Gespalten und Enthaltung zählen nicht; anderes Ergebnis: nie dagegen."""
    against = {"accepted": "no", "rejected": "yes"}.get(vote["result"].get("outcome"))
    return against is not None and any(g.get("position") == against for g in vote["groups"])


def _result(vote: dict) -> dict:
    r = vote["result"]
    return {k: r.get(k) for k in ("yes", "no", "abstain", "outcome")}


def _positions(vote: dict) -> list[dict]:
    return [{"group": g["group"], "position": g.get("position")} for g in vote["groups"]]


def _patterns(report: dict) -> dict | None:
    """Muster des Berichts ohne Band (scale) und ohne gleich gewichtete Geschäfte."""
    p = report.get("patterns")
    if not p:
        return None
    out: dict = {"items": [{k: item.get(k) for k in PATTERN_ITEM_KEYS} for item in p["items"]]}
    if "coverage" in p:
        out["coverage"] = {k: p["coverage"].get(k) for k in ("count", "share")}
    if "other" in p:
        out["other"] = {k: p["other"].get(k) for k in ("count", "combinations", "maxCount")}
    return out


def _top_business(report: dict) -> dict | None:
    top = report.get("topBusiness")
    if not top:
        return None
    entry = (report.get("businesses") or {}).get(str(top["businessId"]))
    if entry is None:
        raise CombineError(f"{report['id']}: topBusiness {top['businessId']} ohne Eintrag")
    return dict(top) | {"number": entry["number"], "title": entry["title"]}


def _council_block(report: dict, by_business: dict[int, list[dict]]) -> dict:
    return {
        "report": report["id"],
        "status": report["status"],
        "start": report["start"],
        "end": report["end"],
        "totals": report["totals"],
        "businesses": len(by_business),
        "groups": [{k: g.get(k) for k in GROUP_KEYS} for g in report["groups"]],
        "displayOrder": report.get("displayOrder"),
        "minVotes": report.get("minVotes"),
        "belowMinimum": report.get("belowMinimum"),
        "headline": report.get("headline"),
        "patterns": _patterns(report),
        "topBusiness": _top_business(report),
    }


def _source(report: dict) -> dict:
    s = report["source"]
    return {k: s.get(k) for k in ("name", "downloadedAt", "rulesVersion")}


def combine_session(sid: int, reports: dict[str, dict]) -> dict:
    """Eine Session, beide Räte (Rat ohne Bericht fehlt). reports: Rat (klein) -> Bericht."""
    order = [c for c in _council_order() if c in reports]
    reports = {c: reports[c] for c in order}
    title = _same(reports, "title", sid)
    legislature = _same(reports, "legislature", sid)
    session_type = _same(reports, "sessionType", sid)
    by_business = {c: _votes_by_business(r) for c, r in reports.items()}
    all_ids = sorted({b for votes in by_business.values() for b in votes})

    # Angaben zum Geschäft: Bericht mit dem jüngsten Abruf (wie businesses/<id>.json)
    info: dict[int, dict] = {}
    for bid in all_ids:
        c, r = _latest([(c, reports[c]) for c in order if bid in by_business[c]])
        info[bid] = _business_entry(r, bid, min(by_business[c][bid], key=_vote_key))
    fields_of = {
        bid: _fields_of({c: reports[c] for c in order if bid in by_business[c]}, bid)
        for bid in all_ids
    }

    topic_fields = []
    for f in _field_list(reports):
        ids = [b for b in all_ids if f["id"] in fields_of[b]]
        per_council = {}
        for c in order:
            own = reports[c].get("businesses") or {}
            per_council[c] = sum(
                1
                for b in by_business[c]
                if f["id"] in ((own.get(str(b)) or {}).get("topicFields") or [])
            )
        topic_fields.append(
            {"id": f["id"], "label": f["label"], "businesses": len(ids)}
            | per_council
            | {"items": ids}
        )

    finals = _finals(reports, info, fields_of, _field_list(reports))
    both = (
        sum(1 for b in all_ids if all(b in by_business[c] for c in order)) if len(order) > 1 else 0
    )
    return {
        "id": f"{SESSION_PREFIX}{sid}",
        "kind": "sessionBoth",
        "sessionId": sid,
        "title": title,
        "legislature": legislature,
        "sessionType": session_type,
        "start": min(r["start"] for r in reports.values()),
        "end": max(r["end"] for r in reports.values()),
        "status": "final"
        if all(r["status"] == "final" for r in reports.values())
        else "provisional",
        "reports": {c: r["id"] for c, r in reports.items()},
        "source": {c: _source(r) for c, r in reports.items()},
        "topicFieldsVersion": _topic_version(reports, sid),
        "councils": {c: _council_block(r, by_business[c]) for c, r in reports.items()},
        "businesses": {"total": len(all_ids), "both": both},
        "topicFields": topic_fields,
        "withoutField": sum(1 for b in all_ids if not fields_of[b]),
        "finals": finals,
        "finalsSummary": {
            "entries": len(finals),
            "opposed": sum(1 for e in finals if e["opposed"]),
        }
        | {c: sum(1 for e in finals if c in e["votes"]) for c in order},
    }


def _finals(
    reports: dict[str, dict], info: dict[int, dict], fields_of: dict, field_list: list[dict]
) -> list[dict]:
    """Schlussabstimmungen gepaart nach (Geschäft, Erlassnummer oder None)."""
    pairs: dict[tuple, dict[str, list[dict]]] = {}
    for c, r in reports.items():
        for v in r["votes"]:
            if v.get("voteType") != "final" or v.get("businessId") is None:
                continue
            number = (v.get("draft") or {}).get("number")
            key = (int(v["businessId"]), None if number is None else str(number))
            pairs.setdefault(key, {}).setdefault(c, []).append(v)
    out = []
    for (bid, _), per_council in pairs.items():
        votes = {c: sorted(per_council[c], key=_vote_key) for c in reports if c in per_council}
        # Erlass aus der massgeblichen (letzten) Abstimmung des ersten Rats (NR vor SR)
        first = votes[next(iter(votes))][-1]
        draft = first.get("draft")
        e = info[bid]
        out.append(
            {
                "businessId": bid,
                "number": e.get("number"),
                "title": e.get("title"),
                "type": e.get("type"),
                "draft": None
                if draft is None
                else {"number": draft.get("number"), "title": draft.get("title")},
                "topicFields": [f["id"] for f in field_list if f["id"] in fields_of[bid]],
                "votes": {
                    c: [
                        {
                            "id": v["id"],
                            "start": v["start"],
                            "result": _result(v),
                            "groups": _positions(v),
                            "opposed": opposed(v),
                            # Kopien aus dem Bericht: Musterkennung (Index in patterns.items
                            # der Basis patterns.basis, null = übrige) und gefiltert
                            "pattern": v.get("pattern"),
                            "filtered": v["filtered"],
                        }
                        for v in vs
                    ]
                    for c, vs in votes.items()
                },
                "opposed": any(opposed(vs[-1]) for vs in votes.values()),
            }
        )
    out.sort(
        key=lambda e: (
            _natural(e["number"]),
            e["businessId"],
            _natural(None if e["draft"] is None else e["draft"]["number"]),
        )
    )
    return out


def combine_legislature(leg: int, reports: dict[str, dict], sessions: list[dict]) -> dict:
    """Eine Legislatur, beide Räte. reports: Rat (klein) -> Legislaturbericht; sessions: die
    Sessionen beider Räte (session-<id>.json als dict) mit `legislature` = leg."""
    order = [c for c in _council_order() if c in reports]
    reports = {c: reports[c] for c in order}
    scope = "Legislatur"
    title = _same(reports, "title", leg, scope)
    by_business = {c: _votes_by_business(r) for c, r in reports.items()}
    all_ids = sorted({b for votes in by_business.values() for b in votes})
    # Vollständigkeit wie bei den Sessionen: jedes Geschäft mit Abstimmung hat einen Eintrag
    for c in order:
        for bid, votes in by_business[c].items():
            _business_entry(reports[c], bid, min(votes, key=_vote_key))
    fields_of = {
        bid: _fields_of({c: reports[c] for c in order if bid in by_business[c]}, bid)
        for bid in all_ids
    }
    topic_fields = []
    for f in _field_list(reports):
        per_council = {}
        for c in order:
            own = reports[c].get("businesses") or {}
            per_council[c] = sum(
                1
                for b in by_business[c]
                if f["id"] in ((own.get(str(b)) or {}).get("topicFields") or [])
            )
        topic_fields.append(
            {
                "id": f["id"],
                "label": f["label"],
                "businesses": sum(1 for b in all_ids if f["id"] in fields_of[b]),
            }
            | per_council
        )
    both = (
        sum(1 for b in all_ids if all(b in by_business[c] for c in order)) if len(order) > 1 else 0
    )

    session_list = []
    for s in sorted(sessions, key=lambda s: s["sessionId"]):
        if s.get("legislature") != leg:
            raise CombineError(f"Legislatur {leg}: {s['id']} gehört zu {s.get('legislature')}")
        session_list.append(
            {
                "sessionId": s["sessionId"],
                "title": s["title"],
                "sessionType": s["sessionType"],
                "start": s["start"],
                "end": s["end"],
                "status": s["status"],
                "councils": list(s["reports"]),
                "businesses": s["businesses"]["total"],
                "finals": dict(s["finalsSummary"]),
                "opposed": [e["opposed"] for e in s["finals"]],
                # pro Paar wie opposed: je Rat die Schlussabstimmungen mit Muster und Filter
                "finalVotes": [
                    {
                        c: [{k: v.get(k) for k in FINAL_VOTE_KEYS} for v in vs]
                        for c, vs in e["votes"].items()
                    }
                    for e in s["finals"]
                ],
            }
        )
    with_sessions = [c for c in _council_order() if any(c in s["councils"] for s in session_list)]
    return {
        "id": f"{LEGISLATURE_PREFIX}{leg}",
        "kind": "legislatureBoth",
        "legislature": leg,
        "title": title,
        "start": min(r["start"] for r in reports.values()),
        "end": max(r["end"] for r in reports.values()),
        "status": "final"
        if all(r["status"] == "final" for r in reports.values())
        else "provisional",
        "reports": {c: r["id"] for c, r in reports.items()},
        "source": {c: _source(r) for c, r in reports.items()},
        "topicFieldsVersion": _topic_version(reports, leg, scope),
        "councils": {c: _council_block(r, by_business[c]) for c, r in reports.items()},
        "businesses": {"total": len(all_ids), "both": both},
        "topicFields": topic_fields,
        "withoutField": sum(1 for b in all_ids if not fields_of[b]),
        "sessions": session_list,
        "finalsSummary": {
            "entries": sum(s["finals"]["entries"] for s in session_list),
            "opposed": sum(s["finals"]["opposed"] for s in session_list),
        }
        | {c: sum(s["finals"].get(c, 0) for s in session_list) for c in with_sessions},
    }


def _compact(v: dict) -> dict:
    """Abstimmung einer Station; Positionen der Fraktionen nur bei Schluss- und
    Gesamtabstimmungen (sonst verlinkt die Seite auf die Abstimmung)."""
    out = {
        "id": v["id"],
        "start": v["start"],
        "voteType": v.get("voteType"),
        "subject": v.get("subject"),
        "draft": v.get("draft"),
        "result": _result(v),
        "filtered": v["filtered"],
        "coalitionType": v.get("coalitionType"),
        "pattern": v.get("pattern"),
    }
    if v.get("voteType") in STATION_GROUP_TYPES:
        out["groups"] = _positions(v)
    return out


def _display_groups(report: dict) -> list[dict]:
    """Fraktionen des Berichts (code, abbr) in der Anzeigefolge, übrige dahinter."""
    order = report.get("displayOrder") or []
    groups = report["groups"]

    def rank(i: int) -> tuple[int, int]:
        code = groups[i]["code"]
        return (order.index(code) if code in order else len(order), i)

    ranked = sorted(range(len(groups)), key=rank)
    return [{"code": groups[i]["code"], "abbr": groups[i].get("abbr")} for i in ranked]


def _newest_state(chosen: dict, bid: int, open_files: list[dict]) -> tuple[dict, str]:
    """Eintrag des Geschäfts mit `status` und `drafts` der jüngsten Fassung und deren Abruf.

    chosen: jüngster Bericht. Eine Fassung aus open_files gilt nur, wenn sie jünger ist als
    dieser Bericht; bei gleichem Abruf in beiden Räten NR vor SR."""
    business = chosen["businesses"][str(bid)]
    at = chosen["source"]["downloadedAt"]
    newest = None
    for data in open_files:
        state = data["businesses"].get(str(bid))
        if state and datetime.fromisoformat(state["downloadedAt"]) > datetime.fromisoformat(at):
            newest, at = state, state["downloadedAt"]
    if newest is None:
        return business, at
    out = {k: v for k, v in business.items() if k != "status" or newest.get("status")}
    return out | {k: newest[k] for k in ("status", "drafts") if k in newest}, at


def combine_business(
    bid: int,
    stations_in: list[tuple[str, dict, list[dict]]],
    open_files: list[dict],
    stand_rules: StandRules,
) -> tuple[dict, int]:
    """Ein Geschäft über Räte und Sessionen. stations_in: (Rat, Bericht, Abstimmungen),
    open_files: neuere Fassungen offener Geschäfte. Zweiter Wert: Entwürfe mit Widerspruch
    zwischen «offen» und amtlich erledigt (stand.business_stand).

    Ergebnis ohne `id` und `kind`: Es steht unter seiner ID in der Schale (`shard`)."""
    order = _council_order()
    with_entry = [(c, r) for c, r, _ in stations_in if str(bid) in (r.get("businesses") or {})]
    if with_entry:
        _, chosen = _latest(with_entry)
        business = chosen["businesses"][str(bid)]
    else:
        # erste Abstimmung der ersten Station (gleiche Ordnung wie die Stationen)
        c, chosen, votes = min(
            stations_in, key=lambda x: (_vote_key(min(x[2], key=_vote_key))[:2], order.index(x[0]))
        )
        business = _business_entry(chosen, bid, min(votes, key=_vote_key))
    labels = {f["id"]: f.get("label") for f in (chosen.get("topicFields") or {}).get("fields", [])}
    business, as_of = _newest_state(chosen, bid, open_files)
    stand, conflicts = business_stand(business, stand_rules)

    stations = []
    for c, r, votes in stations_in:
        vs = sorted(votes, key=_vote_key)
        stations.append(
            {
                "report": r["id"],
                "council": c,
                "sessionId": _session_id(r),
                "title": r.get("title"),
                "start": r["start"],
                "end": r["end"],
                "status": r["status"],
                "downloadedAt": r["source"]["downloadedAt"],
                "votes": [_compact(v) for v in vs],
            }
        )
    stations.sort(
        key=lambda s: (_vote_key(s["votes"][0])[:2], order.index(s["council"]), s["sessionId"])
    )
    last_report = {s["council"]: s["report"] for s in stations}
    reports_by_id = {r["id"]: r for _, r, _ in stations_in}
    totals = {}
    for c in order:
        own = [v for s in stations if s["council"] == c for v in s["votes"]]
        if own:
            totals[c] = {"votes": len(own), "counted": sum(1 for v in own if not v["filtered"])}
    result = {
        "businessId": bid,
        "source": {"name": chosen["source"].get("name"), "report": chosen["id"]},
        "business": business,
        "stand": stand,
        "standAsOf": as_of,
        "topicFields": [
            {"id": f, "label": labels.get(f)} for f in business.get("topicFields") or []
        ],
        "groups": {
            c: _display_groups(reports_by_id[last_report[c]]) for c in order if c in last_report
        },
        "totals": totals,
        "stations": stations,
    }
    return result, conflicts


def combine_stand(sid: int, bids: list[int], entries: dict[int, dict], rules: Rules) -> dict:
    """Stand heute aller Geschäfte mit Abstimmung in der Session (beide Räte), Kopie aus den
    Schalen, damit die Abstimmungsliste nicht alle Schalen laden muss. rules: Block `stand`."""
    return {
        "id": f"{STAND_PREFIX}{sid}",
        "kind": "stand",
        "sessionId": sid,
        "rulesVersion": rules.version,
        "businesses": {
            str(bid): {k: entries[bid][k] for k in ("stand", "standAsOf")} for bid in bids
        },
    }


def _latest_report(reports: list[dict]) -> dict:
    """Jüngster Abruf; Gleichstand: höhere Session-ID (ein Rat, darum keine Ratsfolge)."""
    return min(reports, key=lambda r: (-_downloaded(r).timestamp(), -_session_id(r)))


def _lang(value: dict | None, lang: str):
    return None if value is None else value.get(lang)


def combine_search(
    reports: list[dict], per_business: dict[int, list[tuple[str, dict, list[dict]]]]
) -> dict[str, dict]:
    """Suchindex pro Sprache: {Dateiname: Inhalt}. reports in der Folge von
    load_session_reports, per_business: Geschäft -> (Rat, Bericht, Abstimmungen) in derselben
    Folge. Angaben zum Geschäft aus dem jüngsten Bericht wie in businesses/<k>.json."""
    order = _council_order()
    versions = {
        r["id"]: (r.get("topicFields") or {}).get("version")
        for r in reports
        if (r.get("topicFields") or {}).get("version") is not None
    }
    if len(set(versions.values())) > 1:
        raise CombineError(f"Suchindex: Themenfelder in verschiedenen Versionen: {versions}")
    by_council = {c: [r for r in reports if _council(r) == c] for c in order}
    by_council = {c: rs for c, rs in by_council.items() if rs}
    newest = {c: _latest_report(rs) for c, rs in by_council.items()}
    fields_from = _latest([(c, r) for c, r in newest.items()])[1] if newest else {}
    field_list = (fields_from.get("topicFields") or {}).get("fields") or []

    rows = []
    for bid in sorted(per_business):
        stations = per_business[bid]
        _, chosen = _latest([(c, r) for c, r, _ in stations])
        entry = _business_entry(chosen, bid, min(stations[0][2], key=_vote_key))
        rows.append(
            (
                bid,
                entry,
                {r["id"]: len(votes) for _, r, votes in stations},
                max(_session_id(r) for _, r, _ in stations),
            )
        )

    out = {}
    for lang in SEARCH_LANGS:
        out[f"{SEARCH_PREFIX}{lang}.json"] = {
            "id": f"{SEARCH_PREFIX}{lang}",
            "kind": "search",
            "lang": lang,
            "source": {c: _source(r) for c, r in newest.items()},
            "sessions": {c: [_session_id(r) for r in rs] for c, rs in by_council.items()},
            "topicFieldsVersion": next(iter(versions.values()), None),
            "topicFields": [
                {"id": f["id"], "label": _lang(f.get("label"), lang)} for f in field_list
            ],
            "columns": list(SEARCH_COLUMNS),
            "businesses": [
                [
                    bid,
                    entry["number"],
                    _lang(entry.get("title"), lang),
                    _lang((entry.get("type") or {}).get("label"), lang),
                    list(entry.get("topicFields") or []),
                    votes,
                    last,
                ]
                for bid, entry, votes, last in rows
            ],
        }
    return out


def combine(folder: Path) -> dict[str, dict]:
    """Alle abgeleiteten Dateien als {relativer Pfad: Inhalt}, ohne zu schreiben."""
    reports = load_session_reports(folder)
    by_session: dict[int, dict[str, dict]] = {}
    for r in reports:
        by_session.setdefault(_session_id(r), {})[_council(r)] = r
    legislature_reports = load_legislature_reports(folder)
    sources = rules_by_legislature([*reports, *legislature_reports])
    from .stories import STORIES_PREFIX, combine_stories

    out: dict[str, dict] = {}
    for sid in sorted(by_session):
        out[f"{SESSION_PREFIX}{sid}.json"] = combine_session(sid, by_session[sid])
    for sid in sorted(by_session):
        # combine_session hat geprüft, dass alle Berichte der Session dieselbe Legislatur nennen
        source = sources[_legislature(next(iter(by_session[sid].values())))]
        if (stories := combine_stories(sid, by_session[sid], source)) is not None:
            out[f"{STORIES_PREFIX}{sid}.json"] = stories

    by_legislature: dict[int, dict[str, dict]] = {}
    for r in legislature_reports:
        by_legislature.setdefault(int(r["legislature"]), {})[_council(r)] = r
    for leg in sorted(by_legislature):
        sessions = [
            s for s in out.values() if s["kind"] == "sessionBoth" and s["legislature"] == leg
        ]
        out[f"{LEGISLATURE_PREFIX}{leg}.json"] = combine_legislature(
            leg, by_legislature[leg], sessions
        )

    per_business: dict[int, list[tuple[str, dict, list[dict]]]] = {}
    for r in reports:
        for bid, votes in _votes_by_business(r).items():
            per_business.setdefault(bid, []).append((_council(r), r, votes))
    shards: list[dict[str, dict]] = [{} for _ in range(SHARDS)]
    open_files = load_open_businesses(folder)
    # Ein Geschäft kann mehrere Legislaturen berühren, sein Stand ist aber einer: überall die
    # Regeln der neusten Legislatur, sonst widersprächen sich Schalen und stand-<sessionId>.json.
    newest = sources[max(sources)] if sources else report_rules([])
    rules = newest.of("stand")
    stand_rules = load_block(StandRules.load, rules, "stand")
    entries: dict[int, dict] = {}
    conflicts: list[str] = []
    for bid in sorted(per_business):
        entry, n = combine_business(bid, per_business[bid], open_files, stand_rules)
        entries[bid] = shards[shard_of(bid)][str(bid)] = entry
        if n:
            conflicts.append(str(entry["business"].get("number")))
    if conflicts:
        print(
            f"Stand: {len(conflicts)} Geschäfte nach den Beschlüssen offen, amtlich erledigt, "
            f"ohne Eintrag: {', '.join(conflicts)}"
        )
    for sid in sorted(by_session):
        bids = sorted({b for r in by_session[sid].values() for b in _votes_by_business(r)})
        out[f"{STAND_PREFIX}{sid}.json"] = combine_stand(sid, bids, entries, rules)
    # alle Schalen, auch leere: feste Dateizahl
    for k, businesses in enumerate(shards):
        out[f"{BUSINESS_DIR}/{k}.json"] = {
            "id": f"businesses-{k}",
            "kind": "businessShard",
            "shard": k,
            "shards": SHARDS,
            "businesses": businesses,
        }
    out |= combine_search(reports, per_business)
    return out


def shard_of(bid: int) -> int:
    """Schale eines Geschäfts: businessId mod SHARDS."""
    return int(bid) % SHARDS


def write_combined(folder: Path) -> dict[str, dict]:
    """Rechnet alles zuerst, entfernt dann alte abgeleitete Dateien und schreibt die neuen."""
    files = combine(folder)
    for old in sorted(folder.glob(f"{SESSION_PREFIX}*.json")):
        if SESSION_OUT.match(old.name):
            old.unlink()
    for old in sorted(folder.glob(f"{LEGISLATURE_PREFIX}*.json")):
        if LEGISLATURE_OUT.match(old.name):
            old.unlink()
    for old in sorted(folder.glob("stories-*.json")):
        if STORIES_OUT.match(old.name):
            old.unlink()
    for old in sorted(folder.glob(f"{STAND_PREFIX}*.json")):
        if STAND_OUT.match(old.name):
            old.unlink()
    for old in sorted(folder.glob(f"{SEARCH_PREFIX}*.json")):
        if SEARCH_OUT.match(old.name):
            old.unlink()
    if (folder / BUSINESS_DIR).is_dir():
        shutil.rmtree(folder / BUSINESS_DIR)
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        dump = _dump_compact if SEARCH_OUT.match(rel) or STAND_OUT.match(rel) else _dump
        path.write_text(dump(data), encoding="utf-8")
    return files
