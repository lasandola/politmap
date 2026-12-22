"""Analyse -> JSON für das Frontend. Struktur: web/src/data/types.ts (SessionReport).

Das Frontend rechnet nichts nach. Alles, was angezeigt wird, steht hier fertig drin.
"""

import json
import os
import subprocess
from datetime import date, datetime
from itertools import combinations
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import nh3
import polars as pl
import yaml

from ..config import Rules
from ..councils import council as council_of
from ..metrics.coalitions import SessionAnalysis
from ..paths import CONFIG
from ..schedule import export_info, load_schedule
from ..sources.parl_ws import SOURCE_NAME
from ..texts.topics import TopicFields, load_topic_fields
from .majority_side import majority_side

LANGS = ("de", "fr", "it")
ZURICH = ZoneInfo("Europe/Zurich")
# Stammdaten 128 (Rolle eines Organs bei einem Geschäft): «Federführend»
LEAD_COMMITTEE = "1281001"
BUSINESS_URL = "https://www.parlament.ch/de/ratsbetrieb/suche-curia-vista/geschaeft?AffairId={}"


def _code_version() -> str | None:
    if sha := os.environ.get("GITHUB_SHA"):
        return sha
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        return out.stdout.strip() or None
    except OSError:
        return None


def _localized(values: dict[str, str | None]) -> dict | None:
    if not any(values.values()):
        return None
    de = values.get("de") or ""
    return {lang: values.get(lang) or de for lang in LANGS}


def release_tag(report_id: str, snapshot: str) -> str:
    return f"daten-{report_id}-{snapshot}"


def snapshot_url(report_id: str, snapshot: str) -> str | None:
    """Öffentlicher Link auf die Rohdaten dieser Bilanz, sonst None.

    Nur gesetzt, wenn SNAPSHOT_BASE_URL eine öffentliche Adresse nennt (Supervision S1):
    Das Repo ist privat, ein Link darauf führte ins Leere und nennte Konto und Repo.
    """
    base = os.environ.get("SNAPSHOT_BASE_URL", "").strip()
    if not base:
        return None
    return f"{base.rstrip('/')}/{release_tag(report_id, snapshot)}"


def session_slug(council: str, session_id: int) -> str:
    """Eindeutige, stabile ID für URLs: Rat plus Session-ID der Parlamentsdienste.

    Beispiel «nr-5216». Monat allein reicht nicht (Ständerat, Sondersessionen).
    """
    return f"{council.lower()}-{session_id}"


def session_scope(
    tables: dict[str, pl.DataFrame], session_titles: dict[str, str], snapshot: str
) -> dict:
    """Angaben zum Ausschnitt «eine Session»."""
    session = tables["session"].row(0, named=True)
    council = session["council"]
    downloaded = str(tables["votes"]["downloaded_at"].max())
    # final nur, wenn die Daten nach dem letzten Sessionstag abgerufen wurden. Das heutige
    # Datum spielt keine Rolle: Alte Rohdaten bleiben vorläufig, auch wenn später gerechnet.
    fetched_on = datetime.fromisoformat(downloaded).astimezone(ZURICH).date()
    status = "final" if fetched_on > date.fromisoformat(str(session["end"])[:10]) else "provisional"
    report_id = session_slug(council, int(session["id"]))
    return {
        "id": report_id,
        "kind": "session",
        "council": council,
        "title": _localized(session_titles),
        "legislature": int(session["legislature"]),
        "sessionType": session.get("type"),
        "start": str(session["start"]),
        "end": str(session["end"]),
        "status": status,
        "snapshot": snapshot,
        "axisBasis": report_id,
        "axisSessions": [report_id],
    }


def last_vote_at(vote_items: list[dict]) -> str | None:
    """Beginn der letzten Abstimmung als ISO 8601 mit Offset (Europe/Zurich), auf Sekunden.

    Letzte = grösstes `start`, bei gleichem Beginn die grösste `id` als Zahl. `start` ist die
    Zürcher Ortszeit der Rohdaten ohne Offset; Bruchteile von Sekunden fallen weg.
    """
    if not vote_items:
        return None
    last = max(vote_items, key=lambda v: (v["start"], int(v["id"])))
    local = datetime.fromisoformat(last["start"])
    if local.tzinfo is not None:
        raise ValueError(f"Abstimmung {last['id']}: start mit Offset {last['start']}")
    return local.replace(microsecond=0, tzinfo=ZURICH).isoformat()


def display_order(rules: Rules, labels: dict) -> list[str]:
    """Feste Anzeigefolge; bricht ab, wenn ein Code aus groups.yaml fehlt oder doppelt ist."""
    order = list(rules.get("display", "group_order"))
    if len(set(order)) != len(order):
        raise ValueError(f"display.group_order enthält Codes doppelt: {order}")
    missing = set(labels) - set(order)
    if missing:
        raise ValueError(f"Fraktionscodes fehlen in display.group_order: {sorted(missing)}")
    return order


def build_report(
    tables: dict[str, pl.DataFrame],
    analysis: SessionAnalysis,
    rules: Rules,
    session_titles: dict[str, str] | None = None,
    snapshot: str | None = None,
    scope: dict | None = None,
) -> dict:
    """Bilanz eines Ausschnitts. Ohne scope: eine Session (aus tables["session"]).

    Für grössere Ausschnitte (Legislatur, Sachbereich) gibt scope Titel, Zeitraum, Status
    und axisBasis vor; die Abstimmungen stehen dann kompakt drin, Einzelheiten in der
    Bilanz ihrer Session (sessionId).
    """
    if scope is None:
        scope = session_scope(tables, session_titles or {}, snapshot or "")
    council = scope["council"]
    report_id = scope["id"]
    is_session = scope["kind"] == "session"
    votes = tables["votes"].sort("date")
    ballots = tables["ballots"]
    texts = tables["vote_texts"]
    labels = yaml.safe_load((CONFIG / "groups.yaml").read_text(encoding="utf-8"))
    missing = set(analysis.groups) - set(labels)
    if missing:
        raise ValueError(f"Fraktionscodes fehlen in config/groups.yaml: {sorted(missing)}")
    order = display_order(rules, labels)
    digits = rules.get("axis", "bootstrap_decimals")
    names = {
        (r["group_code"], r["lang"]): r["name"] for r in tables["group_names"].iter_rows(named=True)
    }

    downloaded = str(votes["downloaded_at"].max())
    status = scope["status"]
    days = sorted({d.date().isoformat() for d in votes["date"]})

    center = analysis.center
    c = analysis.coords[center]

    def side(g: str) -> str:
        # Gleiche Koordinate wie das Zentrum: weder links noch rechts davon
        x = analysis.coords[g]
        return "center" if x == c else ("left" if x < c else "right")

    groups = [
        {
            "code": g,
            "abbr": {lang: labels[g][lang] for lang in LANGS},
            "name": _localized({lang: names.get((g, lang)) for lang in LANGS}),
            "seats": analysis.seats[g],
            "axisPosition": round(analysis.coords[g], 4),
            "axisOrder": i,
            "side": side(g),
        }
        for i, g in enumerate(analysis.groups)
    ]

    per_vote = {r["vote_id"]: r for r in analysis.votes.iter_rows(named=True)}
    pos = {(r["vote_id"], r["group_code"]): r for r in analysis.positions.iter_rows(named=True)}
    absent = (
        ballots.filter(
            pl.col("in_group") & pl.col("decision").is_in(["absent", "excused", "present"])
        )
        .group_by(["vote_id", "group_code"])
        .len()
    )
    absent_map = {(r["vote_id"], r["group_code"]): r["len"] for r in absent.iter_rows(named=True)}
    text_map = {(r["vote_id"], r["lang"]): r for r in texts.iter_rows(named=True)}

    def t(vid: int, field: str):
        return _localized({lang: (text_map.get((vid, lang)) or {}).get(field) for lang in LANGS})

    quorum = rules.get("outcome", "qualified_majority_yes")[council]
    narrow_below = rules.get("group_position", "narrow_below")
    vote_items = []
    for v in votes.iter_rows(named=True):
        vid = v["vote_id"]
        o = per_vote[vid]
        result = json.loads(v["result"])
        winners = o["winners"]
        cross = o["cross_main"]
        ctype = "undetermined" if cross is None else ("cross_camp" if cross else "one_camp")
        group_items = []
        for g in analysis.groups:
            p = pos.get((vid, g))
            position = p["position"] if p else "split"
            # Knapp: Position steht, aber die stärkste Option liegt unter narrow_below.
            narrow = position != "split" and p is not None and p["top_share"] < narrow_below
            group_items.append(
                {
                    "group": g,
                    "yes": p["yes"] if p else 0,
                    "no": p["no"] if p else 0,
                    "abstain": p["abstain"] if p else 0,
                    "absent": absent_map.get((vid, g), 0),
                    "position": position,
                    "agreementIndex": round(p["agreement"], 4) if p else None,
                    **({"narrow": True} if narrow else {}),
                    "inMajority": (
                        None
                        if position in ("split", "abstain") or o["winning_side"] is None
                        else position == o["winning_side"]
                    ),
                }
            )
        filter_reason = None
        if o["outcome"] == "undetermined":
            filter_reason = "tie"
        elif not o["contested"]:
            filter_reason = "near_unanimous"
        item = {
            "id": str(vid),
            "businessId": v["business_id"],
            "business": {
                "number": v["business_number"],
                "title": t(vid, "business_title"),
                "type": t(vid, "business_type"),
                "url": BUSINESS_URL.format(v["business_id"]) if v["business_id"] else None,
            },
            "subject": t(vid, "subject"),
            "start": v["date"].isoformat(),
            "sittingDay": days.index(v["date"].date().isoformat()) + 1,
            "sessionId": session_slug(council, int(v["session_id"])),
            "voteType": o["vote_type"],
            "result": {
                "yes": result.get("+", 0),
                "no": result.get("-", 0),
                "abstain": result.get("=", 0),
                "absent": result.get("0", 0) + result.get("E", 0) + result.get("X", 0),
                "president": result.get("P", 0),
                "outcome": o["outcome"],
                "qualifiedMajority": o["qualified"],
                **({"required": quorum} if o["qualified"] else {}),
            },
            "groups": group_items,
            "coalitionType": ctype,
            "filtered": filter_reason is not None,
        }
        draft_title = t(vid, "draft_title")
        if draft_title is not None or v.get("draft_number") is not None:
            # Entwurf (Vorlage): unterscheidet z. B. mehrere Gesamtabstimmungen eines
            # Geschäfts. Der Titel fehlt bei manchen Entwürfen (z. B. 26.041).
            item["draft"] = {"number": v.get("draft_number"), "title": draft_title}
        if (m := t(vid, "meaning_yes")) is not None:
            item["meaningYes"] = m
        if (m := t(vid, "meaning_no")) is not None:
            item["meaningNo"] = m
        if filter_reason:
            item["filterReason"] = filter_reason
        if cross:
            because = {
                "left": [g for g in winners if side(g) == "left"],
                "right": [g for g in winners if side(g) == "right"],
            }
            narrow_groups = [
                gi["group"]
                for gi in group_items
                if gi.get("narrow") and gi["group"] in because["left"] + because["right"]
            ]
            if narrow_groups:
                because["narrow"] = narrow_groups
            item["crossCampBecause"] = because
        vote_items.append(item)

    counted = [x for x in vote_items if not x["filtered"]]

    def tally(items: list[dict]) -> tuple[int, float | None]:
        return len(items), round(len(items) / len(counted), 4) if counted else None

    coalition_types = []
    for ctype in ("cross_camp", "one_camp"):
        n, w = tally([x for x in counted if x["coalitionType"] == ctype])
        coalition_types.append({"type": ctype, "count": n, "share": w})

    buckets: dict[tuple, list[dict]] = {}
    for x in counted:
        buckets.setdefault(constellation(x), []).append(x)
    coalitions = sorted(
        (
            {
                "majority": list(k[0]),
                "minority": list(k[1]),
                "split": list(k[2]),
                "type": k[3],
                "count": len(items),
                "share": tally(items)[1],
                "voteIds": [x["id"] for x in items],
            }
            for k, items in buckets.items()
        ),
        key=lambda r: (-r["count"], r["voteIds"][0]),
    )

    positions_of = [{gi["group"]: gi["position"] for gi in x["groups"]} for x in counted]
    matrix = []
    for i, a in enumerate(analysis.groups):
        for b in analysis.groups[i + 1 :]:
            both = [p for p in positions_of if p[a] != "split" and p[b] != "split"]
            same = sum(1 for p in both if p[a] == p[b])
            share = round(same / len(both), 4) if both else None
            matrix.append({"a": a, "b": b, "share": share, "n": len(both)})

    cohesion = []
    majority_share = []
    for g in analysis.groups:
        values = [
            next(gi["agreementIndex"] for gi in x["groups"] if gi["group"] == g) for x in counted
        ]
        clean = sorted(v for v in values if v is not None)
        median = (
            clean[len(clean) // 2]
            if len(clean) % 2
            else ((clean[len(clean) // 2 - 1] + clean[len(clean) // 2]) / 2 if clean else None)
        )
        cohesion.append({"group": g, "median": median, "values": values})
        wins = [
            x
            for x in counted
            if next(gi["inMajority"] for gi in x["groups"] if gi["group"] == g) is True
        ]
        n, w = tally(wins)
        majority_share.append({"group": g, "count": n, "share": w, "of": len(counted)})

    alt = analysis.summary["contested"]
    report = {
        # Sitze laut Gesetz und Schwelle des qualifizierten Mehrs (Ausgabenbremse), für
        # Halbrund und Rechner. Tatsächlich Stimmende stehen pro Abstimmung in result.
        "councilSeats": {"total": council_of(council).seats, "absoluteMajority": quorum},
        "unity": unity_counts(counted, analysis.groups),
        "exampleVote": example_vote(counted, rules),
        "groupCombinations": group_combinations(counted, analysis.groups, analysis.seats),
    }
    report = {
        "id": report_id,
        "kind": scope["kind"],
        "council": council,
        "title": scope["title"],
        "legislature": scope.get("legislature"),
        "sessionType": scope.get("sessionType"),
        "start": scope["start"],
        "end": scope["end"],
        "status": status,
        "axisBasis": scope["axisBasis"],
        # Sessionen, aus denen Achse und Zentrum geschätzt wurden. In einer laufenden
        # Legislatur kommt mit jeder Session eine dazu (Supervision L1).
        "axisSessions": scope["axisSessions"],
        **({"topicId": scope["topicId"]} if scope.get("topicId") else {}),
        **({"sessions": scope["sessions"]} if scope.get("sessions") else {}),
        **({"lastSittingDay": days[-1]} if is_session and status == "provisional" and days else {}),
        **({"sittingDays": days} if is_session else {}),
        # Zeitpunkt der letzten Abstimmung (grösstes start, dann id), Zürcher Zeit mit Offset
        **({"lastVoteAt": last_vote_at(vote_items)} if is_session else {}),
        "source": {
            "name": SOURCE_NAME,
            "downloadedAt": downloaded,
            "rulesVersion": rules.version,
            "rules": rules.raw,
            "codeVersion": _code_version(),
            # Rohdaten dieser Bilanz: Snapshot-ID, als Release «daten-<id>-<snapshot>» abgelegt
            "snapshot": scope["snapshot"],
            "snapshotUrl": snapshot_url(report_id, scope["snapshot"]) if is_session else None,
            **({"snapshots": scope["snapshots"]} if scope.get("snapshots") else {}),
        },
        "groups": groups,
        # Wann neue Daten kommen können (config/schedule.yaml), für «nächste Aktualisierung»
        "updates": export_info(load_schedule()),
        # Feste Anzeigefolge der Fraktionen (rules.yaml display.group_order), in beiden
        # Räten gleich; kann Codes enthalten, die es in diesem Ausschnitt nicht gibt.
        "displayOrder": order,
        # Fraktionen unter der Mindestgrösse: nur Code und Mitgliederzahl, keine Stimmen.
        "excludedGroups": [
            {"code": g, "members": n}
            | ({"abbr": {lang: labels[g][lang] for lang in LANGS}} if g in labels else {})
            for g, n in sorted(analysis.excluded_groups.items())
        ],
        "axis": {
            "center": round(c, 4),
            "centerGroup": center,
            "explainedVariance": round(analysis.explained, 4),
            "centerBootstrap": {k: round(v, digits) for k, v in analysis.center_bootstrap.items()},
        },
        "totals": {
            "votes": len(vote_items),
            "counted": len(counted),
            "filtered": len(vote_items) - len(counted),
        },
        "coalitionTypes": coalition_types,
        "alternativeDefinitions": {k: v for k, v in alt.items() if k not in ("votes", "main")},
        "broadCenterBlocks": analysis.summary["broad_center_blocks"],
        "orderStability": {k: round(v, digits) for k, v in analysis.order_stability.items()},
        "byVoteType": analysis.summary["by_vote_type"],
        "perBusinessEqual": analysis.summary["per_business_equal"],
        "sensitivity": analysis.summary["sensitivity_min_minority_share"],
        "sideShareSensitivity": analysis.summary["side_share_sensitivity"],
        "coalitions": coalitions,
        "agreementMatrix": matrix,
        "cohesion": cohesion,
        "majorityShare": majority_share,
        **report,
        "votes": vote_items,
        **build_businesses(tables, council, set(analysis.groups)),
    }
    report["topicFieldStats"] = topic_field_stats(
        vote_items, report["businesses"], [f["id"] for f in report["topicFields"]["fields"]]
    )
    if not is_session:
        report["votes"] = [compact_vote(v) for v in vote_items]
        for item in report["cohesion"]:
            item.pop("values")
        # Amtliche Zusammenfassungen stehen in der Bilanz der Session (Dateigrösse).
        for b in report["businesses"].values():
            b.pop("officialSummaryHtml", None)
    report = apply_minimum(
        report,
        rules.get("filter", "min_counted_votes"),
        rules.get("filter", "min_businesses"),
    )
    # Seite der Mehrheit (Regeln 0.13.0), nach apply_minimum: braucht belowMinimum
    report["majoritySide"] = majority_side(report, rules)
    return report


def unity_counts(counted: list[dict], groups: list[str]) -> list[dict]:
    """Geschlossenheit pro Fraktion in drei Klassen, als Anzahl gezählter Abstimmungen.

    - unanimous: alle anwesenden Mitglieder wählten dieselbe Option (Ja, Nein oder
      Enthaltung)
    - deviations: Position Ja, Nein oder Enthaltung, aber einzelne Mitglieder anders;
      eine Enthaltung bei Position Ja oder Nein zählt als Abweichung
    - split: keine Position (gespalten oder Gleichstand)
    - notPresent: kein Mitglied hat abgestimmt (alle abwesend)
    Anzahlen sind auch unter der Mindestzahl erlaubt.
    """
    out = []
    for g in groups:
        counts = {"unanimous": 0, "deviations": 0, "split": 0, "notPresent": 0}
        for x in counted:
            gi = next(item for item in x["groups"] if item["group"] == g)
            present = gi["yes"] + gi["no"] + gi["abstain"]
            if present == 0:
                counts["notPresent"] += 1
            elif gi["position"] == "split":
                counts["split"] += 1
            elif max(gi["yes"], gi["no"], gi["abstain"]) == present:
                counts["unanimous"] += 1
            else:
                counts["deviations"] += 1
        out.append({"group": g, **counts, "of": len(counted)})
    return out


def _majority(x: dict) -> tuple[str, ...]:
    return tuple(gi["group"] for gi in x["groups"] if gi["inMajority"] is True)


def constellation(x: dict) -> tuple:
    """Schlüssel einer Konstellation wie in coalitions: Mehrheit, Minderheit, ohne Seite, Typ."""
    return (
        _majority(x),
        tuple(gi["group"] for gi in x["groups"] if gi["inMajority"] is False),
        tuple(gi["group"] for gi in x["groups"] if gi["inMajority"] is None),
        x["coalitionType"],
    )


def example_vote(counted: list[dict], rules: Rules) -> dict | None:
    """Beispielabstimmung nach Regel (rules.yaml example_vote), sonst None.

    Häufigste Konstellation mit demselben Schlüssel wie coalitions (Supervision Z1), damit
    Beispiel und Liste der Mehrheiten dieselbe Anzahl nennen.
    """
    cfg = rules.get("example_vote")
    if cfg.get("count_by") != "constellation":
        raise ValueError(f"example_vote.count_by nicht unterstützt: {cfg.get('count_by')}")
    if cfg.get("tie_break", "latest_vote") != "latest_vote":
        raise ValueError(f"example_vote.tie_break nicht unterstützt: {cfg['tie_break']}")
    frequency: dict[tuple, list[dict]] = {}
    for x in counted:
        if x["coalitionType"] != "undetermined" and _majority(x):
            frequency.setdefault(constellation(x), []).append(x)
    if not frequency:
        return None
    # häufigste Konstellation; bei Gleichstand (z. B. SR 5216) die mit der jüngsten
    # Abstimmung (rules.yaml example_vote.tie_break)
    top = max(frequency, key=lambda k: (len(frequency[k]), max(x["start"] for x in frequency[k])))
    candidates = sorted(frequency[top], key=lambda x: (x["start"], x["id"]), reverse=True)
    preferred = [x for x in candidates if x["voteType"] in cfg["vote_types"]]
    if preferred:
        chosen, fallback = preferred[0], False
    elif cfg["fallback_any_type"]:
        chosen, fallback = candidates[0], True
    else:
        return None
    n = len(frequency[top])
    return {
        "voteId": chosen["id"],
        "sessionId": chosen["sessionId"],
        "majority": list(top[0]),
        "minority": list(top[1]),
        "split": list(top[2]),
        "count": n,
        "fallback": fallback,
        # Gleich häufige andere Konstellationen (Supervision X1/AA2, Neutralität)
        "tiedWith": [
            {"majority": list(k[0]), "minority": list(k[1]), "split": list(k[2])}
            for k in sorted(
                (k for k in frequency if k != top and len(frequency[k]) == n),
                key=lambda k: max(x["start"] for x in frequency[k]),
                reverse=True,
            )
        ],
    }


def group_combinations(counted: list[dict], groups: list[str], seats: dict) -> list[dict]:
    """Jede Kombination ab zwei Fraktionen: Sitze und wie oft alle bei der Mehrheit standen."""
    majorities = [set(_majority(x)) for x in counted]
    out = []
    for size in range(2, len(groups) + 1):
        for combo in combinations(groups, size):
            out.append(
                {
                    "groups": list(combo),
                    "seats": sum(seats[g] for g in combo),
                    "together": sum(1 for m in majorities if m.issuperset(combo)),
                }
            )
    return out


COMPACT_FIELDS = (
    "id",
    "sessionId",
    "businessId",
    "start",
    "voteType",
    "coalitionType",
    "filtered",
    "filterReason",
    "crossCampBecause",
)


def compact_vote(item: dict) -> dict:
    """Abstimmung in grossen Ausschnitten: nur Einordnung und Verweis auf die Session."""
    out = {k: item[k] for k in COMPACT_FIELDS if k in item}
    out["outcome"] = item["result"]["outcome"]
    out["majority"] = [g["group"] for g in item["groups"] if g["inMajority"] is True]
    return out


def _null_shares(item: dict) -> None:
    """Alle Anteile eines Eintrags (Kernzahl und Alternativdefinitionen) auf null."""
    for value in item.values():
        if isinstance(value, dict) and "share" in value:
            value["share"] = None


def apply_minimum(report: dict, min_votes: int, min_businesses: int | None = None) -> dict:
    """Unter der Mindestzahl gezählter Abstimmungen keine Anteile, nur Anzahlen.

    Entscheid (6.12.2026): Bei wenigen Abstimmungen schwankt der Anteil zu stark.
    Gezeigt werden dann nur die Koalitionen mit Anzahl. Das Frontend rechnet nichts nach,
    darum stehen die Anteile hier als null.
    """
    counted = report["totals"]["counted"]
    below = counted < min_votes
    report["minVotes"] = min_votes
    report["belowMinimum"] = below
    # Die Mindestzahl gilt für jeden Ausschnitt, auch für Teilmengen innerhalb einer
    # Bilanz (Abstimmungstyp, andere Filterschwelle): darunter nur «x von y».
    for item in (report.get("byVoteType") or {}).values():
        if item["votes"] < min_votes:
            item["share"] = None
    # Paare der Übereinstimmungsmatrix mit eigener Basis n (Befund DI-B8)
    for item in report.get("agreementMatrix") or []:
        if item["n"] < min_votes:
            item["share"] = None
    for key in ("sensitivity", "sideShareSensitivity"):
        for item in (report.get(key) or {}).values():
            if item["votes"] < min_votes:
                _null_shares(item)
    # Entscheid (DI-B2): jedes Geschäft gleich gewichtet nur ab min_businesses Geschäften
    per_business = report.get("perBusinessEqual")
    if min_businesses is not None:
        report["minBusinesses"] = min_businesses
        if per_business and per_business["businesses"] < min_businesses:
            per_business["share"] = None
    if not below:
        return report
    for item in report["coalitionTypes"] + report["coalitions"]:
        item["share"] = None
    for item in report["majorityShare"] + report["agreementMatrix"]:
        item["share"] = None
    for item in report["alternativeDefinitions"].values():
        item["share"] = None
    for item in report["byVoteType"].values():
        item["share"] = None
    for key in ("sensitivity", "sideShareSensitivity"):
        for item in (report.get(key) or {}).values():
            _null_shares(item)
    if report["perBusinessEqual"]:
        report["perBusinessEqual"]["share"] = None
    return report


# Amtliches HTML (Zusammenfassung) geht nur mit diesen Elementen in den Export. Der Text
# bleibt gleich, entfernt wird nur Markup; script und style samt Inhalt (Supervision G1).
SUMMARY_TAGS = {"p", "ul", "ol", "li", "br", "strong", "em", "a"}
SUMMARY_ATTRIBUTES = {"a": {"href"}}
# Links aus den Daten nur auf amtliche Seiten über https (Supervision G2).
OFFICIAL_DOMAINS = ("parlament.ch", "admin.ch")


def clean_summary(html: str | None) -> str | None:
    if not html:
        return None
    cleaned = nh3.clean(
        html, tags=SUMMARY_TAGS, attributes=SUMMARY_ATTRIBUTES, url_schemes={"https"}
    ).strip()
    return cleaned or None


def official_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    official = any(host == d or host.endswith(f".{d}") for d in OFFICIAL_DOMAINS)
    return url if parsed.scheme == "https" and official else None


def _by_lang(df: pl.DataFrame, key: str) -> dict:
    out: dict = {}
    for r in df.iter_rows(named=True):
        out.setdefault(r[key], {})[r["lang"]] = r
    return out


def topic_field_info(fields: TopicFields) -> dict:
    """Themenfelder aus config/topics.yaml für Filter und Icons (Etappe 1, 7.12.2026).

    Reihenfolge wie in topics.yaml. Die Version steht im Export, weil die Zuordnung
    bestimmt, welche Geschäfte ein Themenfilter zeigt.
    """
    return {
        "version": fields.version,
        "fields": [{"id": f, "label": _localized(labels)} for f, labels in fields.labels.items()],
    }


def topic_field_stats(votes: list[dict], businesses: dict, order: list[str]) -> list[dict]:
    """Anzahlen pro Themenfeld für Filter und «Worüber abgestimmt wurde» (Etappe 1).

    Nur Anzahlen, keine Anteile. businesses: Geschäfte mit mindestens einer Abstimmung im
    Bericht; counted: gezählte Abstimmungen (nicht gefiltert) zu diesen Geschäften. Ein
    Geschäft und seine Abstimmungen zählen in jedem seiner Themenfelder, die Summe über die
    Felder ist darum grösser als die Gesamtzahl. Abstimmungen ohne Geschäft zählen nirgends.
    Reihenfolge fest wie in topics.yaml und nach Geschäfts-ID, keine Rangfolge im Export
    (Konzeptprüfung T1); wie die Website sortiert, entscheidet die Darstellung.
    """
    per_field: dict[str, dict[int, int]] = {f: {} for f in order}
    for v in votes:
        bid = v.get("businessId")
        if bid is None:
            continue
        for f in (businesses.get(str(bid)) or {}).get("topicFields", []):
            counts = per_field.setdefault(f, {})
            counts[bid] = counts.get(bid, 0) + (0 if v["filtered"] else 1)
    out = []
    for f in order:
        counts = per_field[f]
        by_business = sorted(counts.items())
        out.append(
            {
                "id": f,
                "businesses": len(counts),
                "counted": sum(counts.values()),
                "byBusiness": [{"businessId": b, "counted": n} for b, n in by_business],
            }
        )
    return out


def build_businesses(
    tables: dict[str, pl.DataFrame],
    council: str,
    groups: set[str],
    fields: TopicFields | None = None,
) -> dict:
    """Amtliche Angaben pro Geschäft und die Namen der Sachbereiche.

    Urheberschaft ist eine amtliche Angabe und über Geschäftsnummer und Curia Vista
    ohnehin einsehbar. Der Monitor zeigt bei Ratsmitgliedern nur Rat und Fraktion und
    wertet nichts pro Person aus, auch nicht über Urheberschaften. Die Fraktion steht
    nur, wenn sie ausgewertet wird (nicht bei Fraktionslosen und kleinen Fraktionen),
    damit Urheber und Fraktionsauswertung dieselben Gruppen verwenden.
    """
    fields = fields or load_topic_fields()
    info = {"topicFields": topic_field_info(fields)}
    if "businesses" not in tables or tables["businesses"].is_empty():
        return {"businesses": {}, "topics": {}} | info
    texts = _by_lang(tables["business_texts"], "business_id")
    committees: dict[int, dict[str, list[dict]]] = {}
    for r in tables["business_committees"].iter_rows(named=True):
        committees.setdefault(r["business_id"], {}).setdefault(r["lang"], []).append(r)
    drafts_of: dict[int, list[dict]] = {}
    if "business_drafts" in tables:
        for r in tables["business_drafts"].iter_rows(named=True):
            drafts_of[r["business_id"]] = json.loads(r["drafts"])
    topics_of: dict[int, list[str]] = {}
    for r in tables["business_topics"].sort("topic_key").iter_rows(named=True):
        topics_of.setdefault(r["business_id"], []).append(r["topic_key"])

    def field(bid: int, name: str, clean=None):
        values = {lang: (texts.get(bid, {}).get(lang) or {}).get(name) for lang in LANGS}
        return _localized({k: clean(v) if clean else v for k, v in values.items()})

    def committees_of(bid: int) -> list[dict]:
        """Federführende Kommissionen des eigenen Rats, in allen Sprachen dieselben (organ_id).

        Mitberichtende Kommissionen gelten nie als zuständig. Federführend ist meist eine
        Kommission pro Entwurf; Pakete mit mehreren Entwürfen und Berichte über Vorstösse
        (auch mit einem Entwurf) haben mehrere (Supervision AS1, BA2). Alle aktiven werden
        exportiert, nach organ_id, damit jeder Lauf und jede Sprache dieselbe Reihenfolge hat
        (AD1). Fehlt die Rolle in den Daten, gelten alle aktiven Kommissionen des eigenen Rats.
        """
        per_lang = committees.get(bid, {})
        rows = [r for items in per_lang.values() for r in items]
        active = [r for r in rows if not r["ended"]] or rows
        lead = [r for r in active if r["role"] == LEAD_COMMITTEE]
        if not lead and any(r["role"] for r in active):
            return []  # nur Mitberichte
        lead = lead or active
        own = [r for r in lead if r["council"] == council] or lead
        ids = sorted({r["organ_id"] for r in own if r["organ_id"] is not None})
        if not ids:  # ohne organ_id: nach Namen, wie bisher nur eine
            values = {}
            for lang in LANGS:
                items = per_lang.get(lang) or []
                pool = sorted(
                    [c for c in items if c["council"] == council] or items, key=lambda c: c["name"]
                )
                values[lang] = pool[0]["name"] if pool else None
            one = _localized(values)
            return [one] if one else []
        out = []
        for oid in ids:
            values = {}
            for lang in LANGS:
                match = [c for c in per_lang.get(lang) or [] if c["organ_id"] == oid]
                values[lang] = match[0]["name"] if match else None
            if item := _localized(values):
                out.append(item)
        return out

    businesses = {}
    for b in tables["businesses"].iter_rows(named=True):
        bid = b["business_id"]
        author = None
        if b["author_kind"]:
            author = {"kind": b["author_kind"]}
            if label := field(bid, "author_label"):
                author["label"] = label
            if b["author_council"]:
                author["council"] = b["author_council"].lower()
            if b["author_group"] in groups:
                author["group"] = b["author_group"]
        item = {
            "id": bid,
            "number": b["number"],
            "title": field(bid, "title"),
            "type": {"code": b["type_key"], "label": field(bid, "type_name")},
            "officialTopics": topics_of.get(bid, []),
            # Themenfelder (config/topics.yaml), feste Tabelle ohne Sprachmodell
            "topicFields": fields.fields_for(topics_of.get(bid, [])),
            "urls": {"curiaVista": BUSINESS_URL.format(bid)},
        }
        comms = committees_of(bid)
        optional = {
            "authority": field(bid, "authority"),
            # Alle federführenden Kommissionen des eigenen Rats (oft eine, manchmal mehrere)
            "committees": comms,
            "author": author,
            "status": field(bid, "status_name"),
            "officialSummaryHtml": field(bid, "summary_html", clean_summary),
        }
        item |= {k: v for k, v in optional.items() if v}
        message = official_url((texts.get(bid, {}).get("de") or {}).get("message_url"))
        if message:
            item["urls"]["message"] = message
        # Entwürfe mit Erstrat und amtlichen Ratsbeschlüssen (Regeln 0.15.0, Session-Stories)
        item["drafts"] = drafts_of.get(bid, [])
        businesses[str(bid)] = item

    used = {t for ts in topics_of.values() for t in ts}
    if unknown := fields.unknown(used):
        print(f"Warnung: Sachbereiche ohne Themenfeld in config/topics.yaml: {unknown}")
    names = _by_lang(
        tables["topic_names"].filter(pl.col("topic_key").is_in(list(used))), "topic_key"
    )
    topics = {
        key: _localized({lang: (names[key].get(lang) or {}).get("name") for lang in LANGS})
        for key in sorted(names)
    }
    return {"businesses": businesses, "topics": topics} | info


# Kopfdatei: Bericht ohne die grossen Listen, für Startseite und Legislaturbilanz, die weder
# Abstimmungen noch Geschäfte lesen (Performance-Audit 7.12.2026, Befund 5). Reine Teilmenge.
HEAD_SUFFIX = ".head.json"
HEAD_DROP = ("votes", "businesses")


def is_head(name: str) -> bool:
    return name.endswith(HEAD_SUFFIX)


def write_head(report: dict, target_dir: Path) -> Path:
    path = target_dir / f"{report['id']}{HEAD_SUFFIX}"
    head = {k: v for k, v in report.items() if k not in HEAD_DROP}
    path.write_text(json.dumps(head, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def write_report(report: dict, target_dir: Path) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{report['id']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if report.get("kind", "session") != "session":
        return path  # Legislatur und Sachbereich stehen nur im Index pro Rat
    index_path = target_dir / "index.json"
    index = (
        json.loads(index_path.read_text(encoding="utf-8"))
        if index_path.exists()
        else {"sessions": []}
    )
    ref = {k: report[k] for k in ("id", "council", "title", "start", "end", "status")}
    index["sessions"] = sorted(
        [s for s in index["sessions"] if s["id"] != report["id"]] + [ref],
        key=lambda s: s["start"],
    )
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def council_index(target_dir: Path, council: str, rules: Rules) -> dict:
    """Index pro Rat für den Auswahlbereich, aus allen Bilanzen im Ordner.

    Legislaturen mit ihren Sessionen, Sachbereiche mit der Zahl gezählter Abstimmungen
    pro Ausschnitt (Schlüssel = ID des Ausschnitts, z. B. «nr-5216»).
    """
    prefix = council.lower()
    reports = []
    for f in sorted(target_dir.glob(f"{prefix}-*.json")):
        report = json.loads(f.read_text(encoding="utf-8"))
        if report.get("council") == council and "votes" in report:
            reports.append(report)
    legislatures: dict[int, dict] = {}
    topics: dict[str, dict] = {}

    def leg_entry(r: dict) -> dict:
        leg = legislatures.setdefault(
            r["legislature"],
            {"number": r["legislature"], "from": r["start"], "to": r["end"], "sessions": []},
        )
        leg["from"], leg["to"] = min(leg["from"], r["start"]), max(leg["to"], r["end"])
        return leg

    for r in sorted(reports, key=lambda x: x["start"]):
        kind = r.get("kind", "session")
        if kind == "topic":
            continue  # Zählung pro Sachbereich kommt aus Session und Legislatur
        counted = [v for v in r["votes"] if not v["filtered"]]
        leg = leg_entry(r)
        if kind == "session":
            ref = {k: r[k] for k in ("id", "council", "title", "start", "end", "status")}
            ref |= {
                "legislature": r["legislature"],
                "sessionType": r.get("sessionType"),
                "counted": len(counted),
                "axisBasis": r.get("axisBasis", r["id"]),
            }
            leg["sessions"].append(ref)
        else:  # Legislatur als Ganzes
            leg |= {"id": r["id"], "status": r["status"], "counted": len(counted)}
            leg |= _index_patterns(r)
            # Seite der Mehrheit für die Startseite (Regeln 0.13.0), fehlt in älteren Exporten
            if "majoritySide" in r:
                leg["majoritySide"] = r["majoritySide"]
        businesses = r.get("businesses") or {}
        for v in counted:
            b = businesses.get(str(v.get("businessId"))) or {}
            for key in b.get("officialTopics", []):
                entry = topics.setdefault(
                    key, {"id": key, "label": r["topics"].get(key), "counts": {}}
                )
                entry["counts"][r["id"]] = entry["counts"].get(r["id"], 0) + 1
    return {
        "council": prefix,
        "legislatures": [legislatures[n] for n in sorted(legislatures)],
        "topics": [topics[k] for k in sorted(topics)],
        "minVotes": rules.get("filter", "min_counted_votes"),
        "minGroupSize": rules.get("group_position", "min_members")[council],
    }


def _index_patterns(report: dict) -> dict:
    """Muster, Schlagzeile und Verlauf der Legislatur für die Startseite (Vision PR 3), ohne
    Band, damit sie den grossen Legislaturexport nicht laden muss. Fehlt vor Regeln 0.11.0."""
    patterns = report.get("patterns")
    if not patterns:
        return {}
    keep = ("index", "majority", "others", "type", "count", "share")
    return {
        "patterns": {
            "items": [{k: item[k] for k in keep} for item in patterns["items"]],
            "coverage": {k: patterns["coverage"][k] for k in ("count", "share")},
            "other": {k: patterns["other"][k] for k in ("count", "combinations", "maxCount")},
        },
        # Schlagzeile mit Gleichstand (BS2); maxCount verhindert «am häufigsten» (K2)
        "headline": report.get("headline"),
        "perSession": report.get("perSession", []),
    }


def write_council_index(target_dir: Path, council: str, rules: Rules) -> Path:
    path = target_dir / f"index-{council.lower()}.json"
    index = council_index(target_dir, council, rules)
    path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
