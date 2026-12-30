"""Session-Stories stories-<sessionId>.json (checks/stories.py), Regeln ab 0.15.0.

Synthetische Berichte beider Räte. Die erwarteten Werte stehen von Hand nach docs/methode.md,
Unterabschnitte «Entwürfe und Ratsbeschlüsse» und «Session-Stories», nicht aus dem Code. Jeder
Befundcode hat eine Mutationsprobe.

Zwei Formate (methode.md «Zwei Formate»): Die Berichte ohne `source.rules` rechnen mit
config/rules.yaml (ab 0.20.0: Wochenstapel, `finals`); `_old_format` gibt ihnen den Block
`stories` bis 0.19.0 mit (`max_also`, Karte `sessionDecisions`). `_weeks_reports` ist eine zweite
Session für Wochen, Schlussentscheide und den Stand, `_picks_reports` eine dritte für Auswahl je
Geschäft, gezeigten Kandidaten und die Klasse aus der Schlussabstimmung, `_foreign_reports` eine
vierte für die Nachschärfung vom 30.12.2026 (fremde Abstimmung, `finals` im Tagesstapel).
`initiativeDecree` prüfen die Tests am Ende mit eigenen Titeln der Entwürfe.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import re
from pathlib import Path

import pytest
import yaml
from test_checks_combined import _materialize, _t, _write, write_derived

from checks.combined import load_derived
from checks.config import CONFIG, load_rules
from checks.export_schema import check_export_schema
from checks.findings import Findings
from checks.stories import (
    check_stories,
    draft_of_vote,
    dump,
    expected_stories_files,
    initiative_decree,
    round_half_up,
    story_rules,
    yes_meaning,
)
from checks.verify import load_exports, run

RULES = yaml.safe_load((CONFIG / "rules.yaml").read_text(encoding="utf-8"))
SID = 5216
NAME = f"stories-{SID}.json"
BRG = {"code": "GESCHAEFTDESBUNDESRA", "label": _t("Geschäft des Bundesrats")}
MOTION = {"code": "MOTION", "label": _t("Motion")}


def _vote(vid, bid, start, result, groups, vote_type="detail", pattern=None, filtered=False,
          draft="1", meaning=None):  # fmt: skip
    """result = (yes, no, abstain, absent, outcome); groups = (code, yes, no, position, inMaj)."""
    yes, no, abstain, absent, outcome = result
    return {
        "id": str(vid),
        "businessId": bid,
        "business": None,
        "subject": _t(f"Gegenstand {vid}"),
        "start": start,
        "sittingDay": 1,
        "voteType": vote_type,
        "result": {
            "yes": yes,
            "no": no,
            "abstain": abstain,
            "absent": absent,
            "president": 1,
            "outcome": outcome,
            "qualifiedMajority": False,
        },  # fmt: skip
        "groups": [
            {
                "group": g,
                "yes": y,
                "no": n,
                "abstain": 0,
                "absent": 0,
                "position": p,
                "agreementIndex": 1.0,
                "inMajority": m,
            }  # fmt: skip
            for g, y, n, p, m in groups
        ],
        "coalitionType": "one_camp",
        "filtered": filtered,
        "draft": None if draft is None else {"number": draft, "title": _t(f"Erlass {draft}")},
        "meaningYes": meaning or _t("Bedeutung Ja"),
        "meaningNo": _t("Bedeutung Nein"),
        "pattern": None if filtered else pattern,
    }


def _dec(day, council, key):
    return {"date": day, "council": council, "key": key, "name": _t(f"Beschluss {key}")}


def _draft(number, *decisions):
    return {"number": number, "title": _t(f"Entwurf {number}"), "firstCouncil": "NR",
            "decisions": list(decisions)}  # fmt: skip


def _entry(bid: int, fields: list[str], btype=BRG, drafts=()) -> dict:
    return {"id": bid, "number": f"26.{bid}", "title": _t(f"Geschäft {bid}"), "type": btype,
            "officialTopics": [], "topicFields": fields, "drafts": list(drafts)}  # fmt: skip


FIELDS = [{"id": "social", "label": _t("Sozial")}, {"id": "health", "label": _t("Gesundheit")}]
SCALE = {"value": 0.4, "min": 0.2, "max": 0.5, "median": 0.3,
         "sessions": ["nr-5213", "nr-5214", "nr-5215"], "basis": "legislature",
         "position": "within"}  # fmt: skip
NR_G = [("S", 50, 0, "yes", True), ("M", 40, 0, "yes", True), ("V", 0, 60, "no", False)]
SR_G = [("S", 10, 0, "yes", True), ("V", 0, 20, "no", False)]
D1, D2, D3, D4 = "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-07"


def _report(council, votes, businesses, groups, display, total, sitting, min_votes, patterns):
    counted = sum(not v["filtered"] for v in votes)
    return {
        "id": f"{council}-{SID}",
        "kind": "session",
        "council": council.upper(),
        "title": _t("Wintersession 2026"),
        "legislature": 52,
        "sessionType": "1861001",
        "start": "2026-11-30",
        "end": "2026-12-18",
        "status": "provisional",
        "sittingDays": sitting,
        "source": {
            "name": "Quelle",
            "downloadedAt": "2026-12-11T10:00:00+00:00",
            "rulesVersion": "0.0.1",
            "snapshot": "s",
        },  # fmt: skip
        "groups": [
            {"code": c, "abbr": _t(c), "name": _t(f"Fraktion {c}"), "seats": s, "axisPosition": 0}
            for c, s in groups
        ],  # fmt: skip
        "displayOrder": display,
        "councilSeats": {"total": total, "absoluteMajority": total // 2 + 1},
        "totals": {"votes": len(votes), "counted": counted, "filtered": len(votes) - counted},
        "minVotes": min_votes,
        "belowMinimum": counted < min_votes,
        "headline": None,
        "patterns": patterns,
        "topBusiness": None,
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "businesses": businesses,
        "votes": votes,
    }


# Gesamtabstimmung mit Ja = Ablehnung der Vorlage (wie NR 26.041, Abstimmung 39162): de über
# die Klammer; fr «rejeter le projet» steht nur in yes_means_reject_text, in der Klammer zählt
# es nicht, und der Kopf «proposition de la majorité» steht in keiner Liste: fr ohne Ergebnis
REJECT_BILL = {"de": "Antrag der Mehrheit (Ablehnung der Vorlage)",
               "fr": "Proposition de la majorité (rejeter le projet)", "it": None}  # fmt: skip
# Schlussabstimmung: de über den Kopf (Klammer beschreibt nur den Inhalt), fr ganzer Text
ADOPT_BILL = {"de": "Annahme des  Bundesgesetzes (Entwurf 1)", "fr": "Adopter le\u00a0projet",
              "it": "Adottare il progetto"}  # fmt: skip


def _reports() -> dict[str, dict]:
    t1, t2 = D1 + "T09:0", D2 + "T09:0"
    nr_votes = [
        # 100: Entwurf 1 Gesamtabstimmung (V dagegen), Entwurf 2 nur Detail
        _vote(1, 100, t1 + "0:00", (100, 90, 0, 10, "accepted"), NR_G, pattern=0),
        _vote(
            2,
            100,
            t1 + "1:00",
            (120, 60, 0, 20, "accepted"),
            NR_G,
            "overall",
            0,
            meaning=REJECT_BILL,
        ),
        # 101: Schlussabstimmung (V dagegen), danach Gesamtabstimmung: massgeblich bleibt final
        _vote(
            3, 101, t1 + "2:00", (150, 40, 0, 10, "accepted"), NR_G, "final", 1, meaning=ADOPT_BILL
        ),
        _vote(
            4,
            101,
            t1 + "3:00",
            (140, 50, 0, 10, "accepted"),
            [("S", 50, 0, "yes", True), ("M", 40, 0, "yes", True), ("V", 40, 0, "split", None)],
            "overall",
        ),  # fmt: skip
        _vote(5, 100, t1 + "4:00", (100, 90, 0, 10, "accepted"), NR_G, pattern=0, draft="2"),
        _vote(6, 101, t1 + "5:00", (80, 110, 0, 10, "rejected"), NR_G, pattern=1),
        _vote(7, 101, t1 + "6:00", (190, 0, 0, 10, "accepted"), NR_G, filtered=True),
        # ohne Geschäft: zählt nirgends
        _vote(8, None, t1 + "7:00", (100, 99, 0, 1, "accepted"), NR_G, pattern=0),
        # 1.12.: 102 und 106 je 3 Abstimmungen, 102 zuerst; 9 und 21 gleich knapp, 9 früher
        _vote(9, 102, t2 + "0:00", (100, 95, 0, 5, "accepted"), NR_G, pattern=0, draft=None),
        _vote(22, 106, t2 + "1:00", (110, 80, 0, 10, "accepted"), NR_G, pattern=0, draft=None),
        _vote(20, 102, t2 + "2:00", (110, 90, 0, 0, "accepted"), NR_G, pattern=0, draft=None),
        _vote(23, 106, t2 + "3:00", (110, 80, 0, 10, "accepted"), NR_G, pattern=0, draft=None),
        _vote(21, 102, t2 + "4:00", (95, 100, 0, 5, "rejected"), NR_G, pattern=1, draft=None),
        _vote(24, 106, t2 + "5:00", (110, 80, 0, 10, "accepted"), NR_G, pattern=0, draft=None),
        _vote(10, 102, D4 + "T09:00:00", (190, 0, 0, 10, "accepted"), NR_G, filtered=True),
    ]
    nr_patterns = {
        "basis": "nr-leg52",
        "items": [
            {"index": 0, "majority": ["S", "M"], "others": ["V"], "type": "one_camp",
             "count": 9, "share": None, "scale": SCALE},
            {"index": 1, "majority": ["M", "V"], "others": ["S"], "type": "one_camp",
             "count": 3, "share": None, "scale": None},
        ],
        "coverage": {"count": 12, "share": None, "scale": None},
        "other": {"count": 1, "combinations": 1, "maxCount": 1},
        "perBusinessEqual": {},
    }  # fmt: skip
    nr_business = {
        "100": _entry(100, ["social"], drafts=[
            _draft(1, _dec(D1, "NR", "1101022"), _dec(D1, "NR", "1101013")),
            _draft(2, _dec(D1, "NR", "1101029")),
        ]),
        "101": _entry(101, ["health"], drafts=[_draft(1)]),
        "102": _entry(102, ["health"]),
        "106": _entry(106, []),
    }  # fmt: skip
    nr = _report("nr", nr_votes, nr_business, [("V", 60), ("S", 50), ("M", 40)], ["S", "V"],
                 200, [D1, D2, D4], 5, nr_patterns)  # fmt: skip
    s1, s2 = D1 + "T09:3", D3 + "T09:0"
    reject = {"de": "Antrag der Mehrheit (Ablehnung)", "fr": "Proposition (rejeter) ",
              "it": "Proposta (respingere)"}  # fmt: skip
    changed = _t("Antrag (Annahme der geänderten Motion)")
    sr_votes = [
        _vote(11, 100, s1 + "0:00", (21, 20, 0, 4, "accepted"), SR_G),
        _vote(12, 103, s1 + "1:00", (30, 10, 0, 5, "accepted"), SR_G, draft=None),
        _vote(13, 103, s1 + "2:00", (25, 15, 0, 5, "accepted"), SR_G, draft=None),
        _vote(14, 103, s1 + "3:00", (25, 15, 0, 5, "accepted"), SR_G, draft=None),
        _vote(15, 103, s1 + "4:00", (25, 15, 0, 5, "accepted"), SR_G, draft=None, meaning=reject),
        _vote(
            18, 105, s1 + "5:00", (25, 15, 0, 5, "accepted"), SR_G, draft=None, meaning=changed
        ),  # fmt: skip
        _vote(16, 104, s2 + "0:00", (25, 15, 0, 5, "accepted"), SR_G),
        _vote(17, 104, s2 + "1:00", (24, 16, 0, 5, "accepted"), SR_G),
    ]
    sr_business = {
        "100": _entry(100, ["social"], drafts=[
            _draft(1, _dec(D1, "NR", "1101013"), _dec(D1, "SR", "1101065"))]),
        "103": _entry(103, ["health", "social"], MOTION, [_draft(0)]),
        "104": _entry(104, [], drafts=[
            _draft(1, _dec("2026-11-20", "NR", "1101015"), _dec(D3, "SR", "1101015"))]),
        "105": _entry(105, [], MOTION, [_draft(0)]),
    }  # fmt: skip
    sr = _report("sr", sr_votes, sr_business, [("S", 10), ("V", 20)], ["S", "V"], 46, [D1, D3],
                 30, None)  # fmt: skip
    return {r["id"]: r for r in (nr, sr)}


def _with_rules(reports: dict[str, dict], stories: dict, version: str) -> dict[str, dict]:
    """Berichte mit eigenen Regeln (source.rules), in beiden Räten gleich."""
    out = copy.deepcopy(reports)
    for rep in out.values():
        rep["source"]["rulesVersion"] = version
        rep["source"]["rules"] = {"version": version, "stories": stories, "scale": RULES["scale"]}
    return out


def _old_block(**over) -> dict:
    """Block stories bis Regeln 0.19.0: ohne max_week_decisions, mit max_also 8 und
    max_session_decisions 8 (methode.md «Format bis Regeln 0.19.0»)."""
    block = {k: v for k, v in RULES["stories"].items() if k != "max_week_decisions"}
    return {**block, "max_also": 8, "max_session_decisions": 8, **over}


OLD_VERSION = "0.19.0"


def _old_format(reports: dict[str, dict], **over) -> dict[str, dict]:
    return _with_rules(reports, _old_block(**over), OLD_VERSION)


# Zweite Session für Woche, Session, Schlussentscheide und Stand. Beginn an einem Mittwoch:
# Freitag 4.12. und Sonntag 6.12. liegen in Woche 1, Montag 7.12. in Woche 2, Montag 21.12. in
# Woche 4; Woche 3 hat keinen Sitzungstag.
W1, W2, W3, W4 = "2026-12-04", "2026-12-06", "2026-12-07", "2026-12-21"
INITIATIVE = {"code": "PARLAMENTARISCHEINIT", "label": _t("Parlamentarische Initiative")}
REJECT_MOTION = {"de": "Antrag der Mehrheit (Ablehnung)", "fr": "Proposition (rejeter) ",
                 "it": "Proposta (respingere)"}  # fmt: skip
ADOPT_MOTION = _t("Antrag (Annahme)")
ALL_YES = [("S", 50, 0, "yes", True), ("M", 40, 0, "yes", True), ("V", 60, 0, "yes", True)]


def _weeks_reports() -> dict[str, dict]:
    yes, no = (150, 40, 0, 10, "accepted"), (80, 110, 0, 10, "rejected")
    nr_votes = [
        # 4.12.: 200 Entwurf 1 Gesamtabstimmung, Entwurf 2 nur Detail; 202, 203 Detail; Motion
        _vote(1, 200, W1 + "T09:00:00", yes, NR_G, "overall", meaning=ADOPT_BILL),
        _vote(2, 200, W1 + "T09:10:00", yes, NR_G, draft="2"),
        _vote(3, 202, W1 + "T09:20:00", yes, NR_G),
        _vote(4, 203, W1 + "T09:30:00", (190, 0, 0, 10, "accepted"), ALL_YES),
        _vote(5, 205, W1 + "T09:40:00", yes, NR_G, draft=None, meaning=ADOPT_MOTION),
        # 7.12.: Schlussabstimmungen; 200 Entwurf 1 abgelehnt, Entwurf 2 angenommen; 201 nur
        # zu Entwurf 1 (Entwurf 0 ist die Initiative selbst)
        _vote(6, 200, W3 + "T09:00:00", no, NR_G, "final", meaning=ADOPT_BILL),
        _vote(7, 200, W3 + "T09:10:00", yes, NR_G, "final", draft="2", meaning=ADOPT_BILL),
        _vote(8, 201, W3 + "T09:20:00", yes, NR_G, "final", meaning=ADOPT_BILL),
    ]
    draft_200 = [
        _draft(1, _dec(W1, "NR", "1101015"), _dec(W2, "SR", "1101013")),
        _draft(2, _dec(W1, "NR", "1101015")),
    ]
    nr_business = {
        "200": _entry(200, ["social"], drafts=copy.deepcopy(draft_200)),
        "201": _entry(201, [], INITIATIVE, [_draft(0), _draft(1)]),
        # Beschluss des SR ohne Datum: früher als jeder Tag
        "202": _entry(202, [], drafts=[
            _draft(1, _dec(W1, "NR", "1101015"), _dec(None, "SR", "1101065"))]),
        # Beschluss ohne Rat am 6.12.
        "203": _entry(203, [], drafts=[
            _draft(1, _dec(W1, "NR", "1101015"), _dec(W2, None, "1101002"))]),
        "205": _entry(205, [], MOTION, [_draft(0)]),
    }  # fmt: skip
    nr = _report("nr", nr_votes, nr_business, [("V", 60), ("S", 50), ("M", 40)], ["S", "V"],
                 200, [W1, W3], 50, None)  # fmt: skip
    ok = (30, 10, 0, 5, "accepted")
    sr_votes = [
        _vote(11, 205, W1 + "T10:00:00", ok, SR_G, draft=None, meaning=ADOPT_MOTION),
        _vote(12, 204, W1 + "T10:10:00", ok, SR_G, draft=None, meaning=REJECT_MOTION),
        # 6.12. (Sonntag): 200 Entwurf 1 mit zwei Abstimmungen, 204 nun mit Beschluss
        _vote(13, 200, W2 + "T10:00:00", ok, SR_G),
        _vote(14, 200, W2 + "T10:10:00", ok, SR_G, "overall", meaning=ADOPT_BILL),
        _vote(15, 204, W2 + "T10:20:00", ok, SR_G, draft=None),
        _vote(16, 200, W3 + "T10:00:00", ok, SR_G, "final", meaning=ADOPT_BILL),
        _vote(17, 200, W3 + "T10:10:00", (31, 9, 0, 5, "accepted"), SR_G, "final", draft="2",
              meaning=ADOPT_BILL),
        # 21.12.: Schlussabstimmung zu 201 Entwurf 1, am selben Tag amtlich «Zustimmung»
        _vote(18, 201, W4 + "T10:00:00", (28, 12, 0, 5, "accepted"), SR_G, "final",
              meaning=ADOPT_BILL),
    ]  # fmt: skip
    sr_business = {
        "200": _entry(200, ["social"], drafts=copy.deepcopy(draft_200)),
        "201": _entry(201, [], INITIATIVE, [_draft(0), _draft(1, _dec(W4, "SR", "1101065"))]),
        "204": _entry(204, [], MOTION, [_draft(0, _dec(W2, "SR", "1101015"))]),
        "205": _entry(205, [], MOTION, [_draft(0)]),
    }
    sr = _report("sr", sr_votes, sr_business, [("S", 10), ("V", 20)], ["S", "V"], 46,
                 [W1, W2, W3, W4], 30, None)  # fmt: skip
    for rep in (nr, sr):
        rep["start"], rep["end"] = "2026-12-02", "2026-12-21"
    return {r["id"]: r for r in (nr, sr)}


# Dritte Session für die Hauptentscheide in Schritten (Auswahl je Geschäft, gezeigter Kandidat)
# und die Klasse aus der Schlussabstimmung. Beginn Montag 7.12.: Woche 1 = 7., 8., 9.12.,
# Woche 2 = Montag 14.12.
Q1, Q2, Q3, Q4 = "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-14"
SR_ALL = [("S", 10, 0, "yes", True), ("V", 20, 0, "yes", True)]


def _picks_reports() -> dict[str, dict]:
    yes, ok = (150, 40, 0, 10, "accepted"), (30, 10, 0, 5, "accepted")
    # Beschlüsse stehen in beiden Berichten gleich (beide Räte, Folge nach Datum)
    d301 = [_draft(1, _dec(Q2, "SR", "1101013"), _dec(Q3, "NR", "1101065"))]
    d302 = [_draft(1, _dec(Q1, "NR", "1101015"), _dec(Q3, "SR", "1101065"))]
    d303 = [_draft(1, _dec(Q4, "NR", "1101065"))]
    d304 = [_draft(1, _dec(Q4, "NR", "1101065"))]

    def businesses():
        return {
            "300": _entry(300, [], drafts=[_draft(1), _draft(2), _draft(3)]),
            "301": _entry(301, [], drafts=copy.deepcopy(d301)),
            "302": _entry(302, [], drafts=copy.deepcopy(d302)),
            "303": _entry(303, [], drafts=copy.deepcopy(d303)),
            "304": _entry(304, [], drafts=copy.deepcopy(d304)),
        }

    nr_votes = [
        # 7.12.: 300 Entwurf 1 Gesamtabstimmung; 302 zwei Abstimmungen ohne Gesamtabstimmung,
        # amtlich angenommen
        _vote(1, 300, Q1 + "T09:00:00", yes, NR_G, "overall", meaning=ADOPT_BILL),
        _vote(2, 302, Q1 + "T09:10:00", yes, NR_G),
        _vote(3, 302, Q1 + "T09:20:00", yes, NR_G),
        # 8.12.: 300 Entwurf 2 mit Detail- und Gesamtabstimmung
        _vote(4, 300, Q2 + "T09:00:00", yes, NR_G, draft="2"),
        _vote(5, 300, Q2 + "T09:10:00", yes, NR_G, "overall", draft="2", meaning=ADOPT_BILL),
        # 9.12.: 301 Differenzbereinigung, eine Abstimmung, amtlich «Zustimmung»
        _vote(6, 301, Q3 + "T09:00:00", yes, NR_G),
        # 14.12.: Schlussabstimmungen, je am selben Tag amtlich «Zustimmung»; bei 303 ergibt
        # meaningYes keine Ja-Bedeutung
        _vote(7, 303, Q4 + "T09:00:00", yes, NR_G, "final"),
        _vote(8, 304, Q4 + "T09:10:00", yes, NR_G, "final", meaning=ADOPT_BILL),
    ]
    nr = _report("nr", nr_votes, businesses(), [("V", 60), ("S", 50), ("M", 40)], ["S", "V"],
                 200, [Q1, Q2, Q3, Q4], 50, None)  # fmt: skip
    sr_votes = [
        # 7.12.: 300 Entwurf 3 Gesamtabstimmung
        _vote(11, 300, Q1 + "T10:00:00", ok, SR_G, "overall", draft="3", meaning=ADOPT_BILL),
        # 8.12.: 301 Gesamtabstimmung ohne Gegenstimme, amtlich «Abweichung»
        _vote(12, 301, Q2 + "T10:00:00", (40, 0, 0, 5, "accepted"), SR_ALL, "overall",
              meaning=ADOPT_BILL),
        # 9.12.: 302 eine Abstimmung ohne Gesamtabstimmung, amtlich «Zustimmung»
        _vote(13, 302, Q3 + "T10:00:00", ok, SR_G),
        # 14.12.: Schlussabstimmungen ohne amtlichen Beschluss des SR; 304 mit zwei Abstimmungen
        _vote(14, 303, Q4 + "T10:00:00", ok, SR_G, "final", meaning=ADOPT_BILL),
        _vote(15, 304, Q4 + "T10:10:00", ok, SR_G),
        _vote(16, 304, Q4 + "T10:20:00", (31, 9, 0, 5, "accepted"), SR_G, "final",
              meaning=ADOPT_BILL),
    ]  # fmt: skip
    sr = _report("sr", sr_votes, businesses(), [("S", 10), ("V", 20)], ["S", "V"], 46,
                 [Q1, Q2, Q3, Q4], 30, None)  # fmt: skip
    for report in (nr, sr):
        report["start"], report["end"] = Q1, Q4
    return {r["id"]: r for r in (nr, sr)}


def _by_path(folder: Path) -> dict[Path, dict]:
    by_path: dict[Path, dict] = {}
    load_exports([folder], by_path)
    return by_path


def _write_stories(folder: Path) -> None:
    for name, doc in expected_stories_files(folder, _by_path(folder)).items():
        (folder / name).write_text(dump(_materialize(doc)), encoding="utf-8")


def _folder(tmp_path: Path, reports: dict[str, dict]) -> Path:
    for rid, rep in reports.items():
        _write(tmp_path / f"{rid}.json", rep)
    write_derived(tmp_path)
    _write_stories(tmp_path)
    return tmp_path


@pytest.fixture
def export(tmp_path: Path) -> Path:
    return _folder(tmp_path, _reports())


@pytest.fixture
def export_old(tmp_path: Path) -> Path:
    return _folder(tmp_path, _old_format(_reports()))


@pytest.fixture
def weeks(tmp_path: Path) -> Path:
    return _folder(tmp_path, _weeks_reports())


@pytest.fixture
def picks(tmp_path: Path) -> Path:
    return _folder(tmp_path, _picks_reports())


def _load(folder: Path) -> dict:
    return json.loads((folder / NAME).read_text(encoding="utf-8"))


def _save(folder: Path, doc: dict) -> None:
    (folder / NAME).write_text(dump(doc), encoding="utf-8")


def check(folder: Path) -> Findings:
    from checks.combined import _inputs, _Out

    by_path = _by_path(folder)
    f = Findings()
    for d in load_derived([folder]):
        check_stories(d, _inputs(folder, by_path, _Out(Findings(), str(folder))), f)
    return f


def _stack(doc: dict, sid: str) -> dict:
    return next(s for s in doc["stacks"] if s["id"] == sid)


def _label(c: dict) -> str:
    parts = [c["type"], c["scope"], c.get("council"), c.get("businessId")]
    if isinstance(c.get("draft"), dict):
        parts.append(c["draft"]["number"])
    return "/".join(str(p) for p in parts if p is not None)


def _without_decree(value):
    """Dieselbe Struktur ohne die Schlüssel initiativeDecree (Format bis 0.19.0)."""
    if isinstance(value, dict):
        return {k: _without_decree(v) for k, v in value.items() if k != "initiativeDecree"}
    if isinstance(value, list):
        return [_without_decree(v) for v in value]
    return value


def _cards(doc: dict, sid: str) -> list[str]:
    return [_label(c) for c in _stack(doc, sid)["cards"]]


def _card(doc: dict, sid: str, kind: str, scope: str = "day", n: int = 0) -> dict:
    found = [c for c in _stack(doc, sid)["cards"] if c["type"] == kind and c["scope"] == scope]
    return found[n]


# Regeln von Hand -----------------------------------------------------------------------------


def test_round_half_up():
    assert round_half_up(1, 8, 2) == 0.13  # 0,125 kaufmännisch nach oben
    assert round_half_up(3, 6, 4) == 0.5
    assert round_half_up(2, 3, 4) == 0.6667


def test_draft_of_vote():
    drafts = [{"number": 0}, {"number": 1}]
    assert draft_of_vote({"draft": {"number": "1"}}, drafts) == 1  # Text gegen Zahl
    assert draft_of_vote({"draft": {"number": "7"}}, drafts) is None
    assert draft_of_vote({"draft": None}, drafts) is None  # mehrere Entwürfe
    assert draft_of_vote({}, [{"number": 3}]) == 0  # der einzige
    assert draft_of_vote({"draft": {"number": None}}, [{"number": 3}]) == 0


def test_yes_meaning():
    sr = story_rules(load_rules())
    v = lambda de, fr=None: {"meaningYes": {"de": de, "fr": fr, "it": None}}  # noqa: E731
    assert yes_meaning(v("Antrag der Mehrheit (Ablehnung)"), sr) == "reject"
    assert yes_meaning(v("Antrag ( ANNAHME )  ", "x (adopter)"), sr) == "adopt"
    assert yes_meaning(v("Antrag (Annahme)", "x (rejeter)"), sr) is None  # beide
    assert yes_meaning(v("Antrag (Annahme der geänderten Motion)"), sr) is None
    assert yes_meaning(v("(Annahme) Antrag"), sr) is None  # Klammer nicht am Ende
    assert yes_meaning(v(None, "Proposition (ne pas donner suite)"), sr) == "reject"
    # Leerraumfolgen (auch geschützte Leerzeichen, Zeilenumbruch) zählen als ein Leerzeichen
    assert yes_meaning(v("Antrag (Ablehnung\u00a0 der\nMotion)"), sr) == "reject"
    assert yes_meaning(None, sr) is None
    assert yes_meaning({"meaningYes": None}, sr) is None
    # Schritt 2 (Kopf) nur bei Gesamt- und Schlussabstimmungen
    o = lambda de, fr=None, t="overall": {"voteType": t, **v(de, fr)}  # noqa: E731
    assert yes_meaning(o("Annahme des Bundesgesetzes (Entwurf 10)"), sr) == "adopt"
    assert yes_meaning(o("Annahme des Bundesgesetzes (Entwurf 10)", t="detail"), sr) is None
    text = "Annahme der Vorlage (Empfehlung auf Ablehnung der Volksinitiative)"
    assert yes_meaning(o(text, t="final"), sr) == "adopt"
    assert yes_meaning(o(" Annahme  des Entwurfs "), sr) == "adopt"  # ganzer Text, ohne Klammer
    assert yes_meaning(o("Antrag der Mehrheit (Ablehnung der Vorlage)"), sr) == "reject"
    assert yes_meaning(o("Ablehnung des Bundesgesetzes", "Adopter le projet"), sr) is None
    assert yes_meaning(o(None, "Rejeter le projet"), sr) == "reject"
    # Klammer geht vor: Treffer in Schritt 1, der Kopf zählt dann nicht
    assert yes_meaning(o("Ablehnung der Vorlage (Annahme)"), sr) == "adopt"
    # Vorstoss ohne Gesamtabstimmung: nur Schritt 1, ganzer Text ergibt nichts
    assert yes_meaning(v("Annahme der Motion"), sr) is None
    assert yes_meaning(o("Annahme der Motion", t="other"), sr) is None
    # Formen mit Nummer oder Änderung stehen in keiner Liste
    assert yes_meaning(o(None, "Adopter l'arrêt fédéral 1"), sr) is None
    assert yes_meaning(o("Annahme der geänderten Motion"), sr) is None


def test_head_by_hand(export):
    s = _load(export)
    st = RULES["stories"]
    assert list(s)[:6] == ["id", "kind", "sessionId", "title", "legislature", "sessionType"]
    assert s["id"] == NAME[:-5] and s["kind"] == "stories" and s["sessionId"] == SID
    assert s["reports"] == {"nr": "nr-5216", "sr": "sr-5216"}
    assert s["rulesVersion"] == RULES["version"]
    # min_day_cards gilt nur bis 0.14.0 und steht nicht in rules
    assert s["rules"] == {
        "quietBelow": st["quiet_below"], "scaleDigits": RULES["scale"]["digits"],
        "maxDecisions": st["max_decisions"], "maxWeekDecisions": st["max_week_decisions"],
        "maxSessionDecisions": st["max_session_decisions"], "kindWeights": st["kind_weights"],
        "effortWeight": st["effort_weight"], "effortCap": st["effort_cap"],
        "contestedWeight": st["contested_weight"],
    }  # fmt: skip
    # Folge der Schlüssel: maxWeekDecisions an der Stelle von maxAlso, das es nicht mehr gibt
    assert list(s["rules"])[:5] == ["quietBelow", "scaleDigits", "maxDecisions",
                                    "maxWeekDecisions", "maxSessionDecisions"]  # fmt: skip
    assert list(s["rules"]["kindWeights"]) == ["final", "overall", "other", "motion"]
    assert s["sittingDays"] == [D1, D2, D3, D4]
    # Fraktionsfolge: displayOrder, M ausserhalb dahinter; other = total − Fraktionssitze
    nr = s["councils"]["nr"]["seats"]
    assert [g["code"] for g in nr["groups"]] == ["S", "V", "M"] and nr["other"] == 50
    assert s["councils"]["sr"]["seats"]["other"] == 16
    # Tage, neuster zuerst; Wochen, neuste zuerst (7.12. ist Woche 2); zuletzt die Session
    assert [st["id"] for st in s["stacks"]] == [D4, D3, D2, D1, "week-2", "week-1", "sofar"]
    assert [list(st) for st in s["stacks"]][3:6] == [
        ["id", "kind", "date", "cards"],
        ["id", "kind", "date", "week", "cards"],
        ["id", "kind", "date", "week", "cards"],
    ]
    assert [(st["kind"], st["date"], st.get("week")) for st in s["stacks"]][4:] == [
        ("week", D4, 2), ("week", D3, 1), ("sofar", D4, None)]  # fmt: skip


def test_rules_used_by_hand():
    # Die Handrechnung unten setzt diese Werte voraus
    st = RULES["stories"]
    assert st["kind_weights"] == {"final": 4, "overall": 3, "other": 2, "motion": 1}
    assert (st["effort_weight"], st["effort_cap"], st["contested_weight"]) == (0.2, 10, 1)
    assert (st["max_decisions"], st["quiet_below"]) == (3, 5)
    # Format ab 0.20.0: Schlüssel max_week_decisions, max_also gibt es nicht mehr
    assert (st["max_week_decisions"], st["max_session_decisions"]) == (5, 5)
    assert "max_also" not in st


def test_day_with_decisions_by_hand(export):
    s = _load(export)
    # Punkte 30.11. (exakt): NR 101/1 final, 4 Abst., dagegen: 4 + 0,8 + 1 = 5,8
    # NR 100/1 overall, 3 Abst., dagegen: 3 + 0,6 + 1 = 4,6; SR 103/0 Vorstoss: 1 + 0,8 + 1 = 2,8
    # NR 100/2 ohne Abstimmung des Entwurfs: other 2 + 0,6 = 2,6; SR 100/1 other 2 + 0,2 = 2,2
    # Hauptentscheide: NR 101, dann Rat wechselt ab: SR 100, dann NR 100/1. NR 101/1 ist ein
    # Schlussentscheid des Tages: Karte finals nach den Entscheiden, vor «Ebenfalls entschieden»
    assert _cards(s, D1) == [
        "overview/day",
        "decision/day/nr/101/1",
        "decision/day/sr/100/1",
        "decision/day/nr/100/1",
        "finals/day",
        "alsoDecided/day",
        "pattern/sofar",
    ]
    ov = _card(s, D1, "overview")
    assert (ov["sittingDay"], ov["week"], ov["weeks"]) == (1, 1, 3)
    assert ov["headlines"] == [
        {"council": "nr", "businessId": 101, "draft": 1, "class": "adopted"},
        {"council": "sr", "businessId": 100, "draft": 1, "class": "agreed"},
        {"council": "nr", "businessId": 100, "draft": 1, "class": "difference"},
    ]
    d101 = _card(s, D1, "decision")
    assert list(d101)[:3] == ["type", "scope", "council"]
    # Schlussabstimmung ohne Beschluss: Ja heisst Annahme (de Kopf, fr ganzer Text), angenommen
    assert (d101["basis"], d101["class"], d101["nextStep"]) == ("vote", "adopted", None)
    assert d101["yesMeans"] == "adopt"
    # initiativeDecree direkt nach businessType, vor basis
    assert list(d101)[7:13] == ["businessType", "initiativeDecree", "basis", "class",
                                "yesMeans", "nextStep"]  # fmt: skip
    assert d101["initiativeDecree"] is False
    assert (d101["effort"], d101["debateDay"], d101["topicFields"]) == (4, 1, ["health"])
    assert d101["draft"] == {"number": 1, "title": _t("Entwurf 1")}
    assert d101["businessType"] == BRG and d101["number"] == "26.101"
    vote = d101["vote"]
    assert vote["id"] == "3" and vote["against"] == ["V"] and "meaningYes" not in vote
    assert vote["groups"] == [
        {"group": "S", "yes": 50, "no": 0, "abstain": 0, "absent": 0, "position": "yes"},
        {"group": "V", "yes": 0, "no": 60, "abstain": 0, "absent": 0, "position": "no"},
        {"group": "M", "yes": 40, "no": 0, "abstain": 0, "absent": 0, "position": "yes"},
    ]
    assert vote["seatsWithoutGroup"] == 50 and vote["groupSumsMatch"] is False
    sr100 = _card(s, D1, "decision", n=1)
    assert (sr100["basis"], sr100["class"], sr100["nextStep"], sr100["vote"]) == (
        "official", "agreed", "agreed", None)  # fmt: skip
    assert sr100["yesMeans"] is None  # ohne massgebliche Abstimmung
    nr100 = _card(s, D1, "decision", n=2)
    # letzter Beschluss mit Klasse des Tages (Beginn der Debatte hat keine)
    assert (nr100["class"], nr100["nextStep"], nr100["vote"]["id"]) == (
        "difference", "backToOther", "2")  # fmt: skip
    # auch bei basis official die Ja-Bedeutung der massgeblichen Abstimmung
    assert nr100["yesMeans"] == "reject"
    also = _card(s, D1, "alsoDecided")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"]) for x in also] == [
        ("nr", 100, 2), ("sr", 103, 0)]  # fmt: skip
    assert also[0] == {
        "council": "nr", "businessId": 100, "number": "26.100", "title": _t("Geschäft 100"),
        "draft": {"number": 2, "title": _t("Entwurf 2")}, "businessType": BRG,
        "initiativeDecree": False,
        "basis": "official", "class": "adopted", "yesMeans": None, "vote": None,
    }  # fmt: skip
    assert list(also[0])[5:7] == ["businessType", "initiativeDecree"]
    # Vorstoss ohne Beschluss: Ja heisst Ablehnung, angenommen: abgelehnt
    assert (also[1]["basis"], also[1]["class"], also[1]["yesMeans"]) == (
        "vote", "rejected", "reject")  # fmt: skip
    assert also[1]["vote"] == {"yes": 25, "no": 15, "outcome": "accepted", "against": ["V"]}
    # 105: Annahme mit Änderung steht in keiner Liste, kein Kandidat
    # finals des Tages (Zeitraum = der 30.11.): nur der NR hat die Schlussabstimmung, pending;
    # der Hauptentscheid NR 101/1 bleibt Karte decision und steht zusätzlich hier
    fin = _card(s, D1, "finals")
    assert list(fin) == ["type", "scope", "items", "summary"]
    assert fin["summary"] == {"adopted": 0, "rejected": 0, "pending": 1}
    assert fin["items"] == [{
        "businessId": 101, "number": "26.101", "title": _t("Geschäft 101"),
        "draft": {"number": 1, "title": _t("Entwurf 1")}, "businessType": BRG,
        "initiativeDecree": False,
        "councils": {"nr": {"date": D1, "basis": "vote", "class": "adopted",
                            "vote": {"yes": 150, "no": 40, "outcome": "accepted",
                                     "against": ["V"]}}},
        "result": "pending",
    }]  # fmt: skip
    pat = _card(s, D1, "pattern", "sofar")["councils"]
    assert pat["nr"] == {
        "counted": 6, "minVotes": 5, "belowMinimum": False,
        "top": {"index": 0, "majority": ["S", "M"], "others": ["V"], "count": 3, "share": 0.5,
                "tie": False, "scale": {"value": 0.5, "min": 0.2, "max": 0.5, "median": 0.3,
                                        "sessions": 3, "basis": "legislature",
                                        "position": "within"}},
        "other": {"count": 1, "maxCount": 1},
    }  # fmt: skip
    assert pat["sr"] == {"counted": 6, "minVotes": 30, "belowMinimum": True, "top": None,
                         "other": {"count": 6, "maxCount": 6}}  # fmt: skip


def test_other_days_by_hand(export):
    s = _load(export)
    # 1.12.: NR regulär ohne Kandidat (keine Entwürfe): ganzer Tag, 102 vor 106 (früher)
    assert _cards(s, D2) == ["overview/day", "wholeDay/day", "pattern/sofar"]
    assert _card(s, D2, "overview")["headlines"] == []
    whole = _card(s, D2, "wholeDay")["councils"]
    assert list(whole) == ["nr"]
    nr = whole["nr"]
    assert (nr["businessId"], nr["votes"], nr["debateDay"], nr["debateDays"]) == (102, 3, 1, 2)
    assert nr["closest"]["id"] == "9"  # 5/195 wie Abstimmung 21, aber früher
    # 2.12.: SR tagt kaum; amtlich angenommen, der NR hat schon beschlossen: nextStep null
    assert _cards(s, D3) == ["overview/day", "decision/day/sr/104/1", "pattern/sofar"]
    d104 = _card(s, D3, "decision")
    assert (d104["basis"], d104["class"], d104["nextStep"], d104["effort"]) == (
        "official", "adopted", None, 2)  # fmt: skip
    ov = _card(s, D3, "overview")
    assert ov["councils"] == {"nr": {"sitting": False}, "sr": {"sitting": True}}
    # 7.12.: NR tagt ohne gezählte Abstimmung: Woche 2, keine Karte ausser Übersicht und Muster
    assert _cards(s, D4) == ["overview/day", "pattern/sofar"]
    assert _card(s, D4, "overview")["week"] == 2


def test_week_and_session_by_hand(export):
    s = _load(export)
    # Woche 1 = 30.11., 1.12., 2.12. (E = 2.12.). Hauptentscheide der Tage: NR 101/1 (5,8),
    # SR 100/1 (2,2), NR 100/1 (4,6) am 30.11., SR 104/1 (2 + 0,4 = 2,4) am 2.12. Rangfolge:
    # NR 101/1, NR 100/1, SR 104/1, SR 100/1; je Geschäft nur der erste, SR 100/1 fällt weg.
    # Gezeigt: zu (100, Entwurf 1) hat nur der NR eine massgebliche Abstimmung (der SR stimmte
    # nur im Detail ab); zu (104, Entwurf 1) hat kein Kandidat eine, es bleibt der einzige, mit
    # vote null. NR 101/1 ist auch Schlussentscheid.
    assert _cards(s, "week-1") == [
        "overview/week",
        "decision/week/nr/101/1",
        "decision/week/nr/100/1",
        "decision/week/sr/104/1",
        "finals/week",
        "alsoDecided/week",
    ]
    ov = _card(s, "week-1", "overview", "week")
    assert list(ov) == ["type", "scope", "sittingDay", "week", "weeks", "days", "from",
                        "decided", "councils", "headlines"]  # fmt: skip
    assert (ov["sittingDay"], ov["week"], ov["weeks"]) == (3, 1, 3)
    # decided: (101,1), (100,1), (100,2), (103,0), (104,1); SR 100/1 zählt nicht doppelt
    assert (ov["days"], ov["from"], ov["decided"]) == (3, D1, 5)
    # NR tagt am 30.11. und 1.12. (7 + 6 Abstimmungen mit Geschäft, auch die gefilterte, ohne
    # jene ohne Geschäft), SR am 30.11. und 2.12. (6 + 2)
    assert ov["councils"] == {
        "nr": {"sitting": True, "days": 2, "votes": 13},
        "sr": {"sitting": True, "days": 2, "votes": 8},
    }
    assert ov["headlines"] == [
        {"council": "nr", "businessId": 101, "draft": 1, "class": "adopted"},
        {"council": "nr", "businessId": 100, "draft": 1, "class": "difference"},
        {"council": "sr", "businessId": 104, "draft": 1, "class": "adopted"},
    ]
    d101 = _card(s, "week-1", "decision", "week")
    day = _card(s, D1, "decision")
    # alle Felder der Tageskarte mit denselben Werten, danach date und status
    assert list(d101) == [*day, "date", "status"]
    assert {k: v for k, v in d101.items() if k not in ("scope", "date", "status")} == {
        k: v for k, v in day.items() if k != "scope"
    }
    assert (d101["date"], d101["status"]) == (D1, None)  # Entwurf ohne Beschluss
    d100 = _card(s, "week-1", "decision", "week", 1)
    assert d100["status"] == {"class": "difference", "council": "nr", "date": D1,
                              "nextStep": "backToOther"}  # fmt: skip
    # angenommen im SR, der NR hat schon am 20.11. beschlossen: kein nächster Schritt
    d104 = _card(s, "week-1", "decision", "week", 2)
    assert (d104["date"], d104["debateDay"], d104["vote"]) == (D3, 1, None)
    assert d104["status"] == {"class": "adopted", "council": "sr", "date": D3, "nextStep": None}
    fin = _card(s, "week-1", "finals", "week")
    assert list(fin) == ["type", "scope", "items", "summary"]
    assert fin["summary"] == {"adopted": 0, "rejected": 0, "pending": 1}
    # nur der NR hat in der Woche einen Schlussentscheid: pending
    assert fin["items"] == [{
        "businessId": 101, "number": "26.101", "title": _t("Geschäft 101"),
        "draft": {"number": 1, "title": _t("Entwurf 1")}, "businessType": BRG,
        "initiativeDecree": False,
        "councils": {"nr": {"date": D1, "basis": "vote", "class": "adopted",
                            "vote": {"yes": 150, "no": 40, "outcome": "accepted",
                                     "against": ["V"]}}},
        "result": "pending",
    }]  # fmt: skip
    # alle Schlussabstimmungen der Woche waren am 30.11.: wie die Karte des Tages, nur scope
    assert fin["items"] == _card(s, D1, "finals")["items"]
    # übrige: ohne (100, Entwurf 1) des SR, weil der Entwurf als decision des NR dasteht;
    # Ordnung des Zeitraums: SR 103 (2,8) vor NR 100 Entwurf 2 (2,6), nicht NR vor SR
    also = _card(s, "week-1", "alsoDecided", "week")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"]) for x in also] == [
        ("sr", 103, 0, D1), ("nr", 100, 2, D1)]  # fmt: skip
    assert list(also[0]) == ["council", "businessId", "number", "title", "draft",
                             "businessType", "initiativeDecree", "basis", "class", "yesMeans",
                             "vote", "date", "status"]  # fmt: skip
    assert also[0]["status"] is None
    assert also[1]["status"] == {"class": "adopted", "council": "nr", "date": D1,
                                 "nextStep": "otherCouncil"}  # fmt: skip
    # Woche 2 = 7.12.: Stapel auch ohne Kandidaten, nur die Übersicht; der SR tagt nicht
    assert _cards(s, "week-2") == ["overview/week"]
    ov = _card(s, "week-2", "overview", "week")
    assert (ov["sittingDay"], ov["week"], ov["days"], ov["from"], ov["decided"]) == (
        4, 2, 1, D4, 0)  # fmt: skip
    assert ov["councils"] == {
        "nr": {"sitting": True, "days": 1, "votes": 1},
        "sr": {"sitting": False, "days": 0, "votes": 0},
    }
    assert ov["headlines"] == []
    # Session: dieselben Entscheide, E = 7.12., dazu das Muster
    assert _cards(s, "sofar") == [
        "overview/sofar",
        "decision/sofar/nr/101/1",
        "decision/sofar/nr/100/1",
        "decision/sofar/sr/104/1",
        "finals/sofar",
        "alsoDecided/sofar",
        "pattern/sofar",
    ]
    ov = _card(s, "sofar", "overview", "sofar")
    assert (ov["sittingDay"], ov["week"], ov["weeks"]) == (4, 2, 3)
    assert (ov["days"], ov["from"], ov["decided"]) == (4, D1, 5)
    assert ov["councils"] == {
        "nr": {"sitting": True, "days": 3, "votes": 14},
        "sr": {"sitting": True, "days": 2, "votes": 8},
    }
    assert _card(s, "sofar", "finals", "sofar")["items"] == fin["items"]
    top = _card(s, "sofar", "pattern", "sofar")["councils"]["nr"]["top"]
    assert (top["count"], top["share"]) == (8, round_half_up(8, 12, 4))


def test_old_format_by_hand(export_old):
    """Format bis 0.19.0 bleibt gültig: Regeln der Berichte ohne max_week_decisions."""
    s = _load(export_old)
    assert s["rulesVersion"] == OLD_VERSION
    assert list(s["rules"])[:5] == ["quietBelow", "scaleDigits", "maxDecisions", "maxAlso",
                                    "maxSessionDecisions"]  # fmt: skip
    assert (s["rules"]["maxAlso"], s["rules"]["maxSessionDecisions"]) == (8, 8)
    assert "maxWeekDecisions" not in s["rules"]
    # keine Wochenstapel
    assert [st["id"] for st in s["stacks"]] == [D4, D3, D2, D1, "sofar"]
    assert all(list(st) == ["id", "kind", "date", "cards"] for st in s["stacks"])
    # Tagesstapel wie im neuen Format (zwei übrige, unter der Obergrenze), aber ohne die Karte
    # finals und ohne das Feld initiativeDecree (methode.md «Format bis Regeln 0.19.0»)
    new = _load(_folder(export_old / "neu", _reports()))
    assert [_stack(s, d)["cards"] for d in (D1, D2, D3, D4)] == [
        _without_decree([c for c in _stack(new, d)["cards"] if c["type"] != "finals"])
        for d in (D1, D2, D3, D4)
    ]
    assert "finals/day" in _cards(new, D1) and "finals/day" not in _cards(s, D1)
    assert "initiativeDecree" not in dump(s) and "initiativeDecree" in dump(new)
    assert list(_card(s, D1, "decision"))[7:9] == ["businessType", "basis"]
    assert _cards(s, "sofar") == ["overview/sofar", "sessionDecisions/sofar", "pattern/sofar"]
    ov = _card(s, "sofar", "overview", "sofar")
    assert list(ov) == ["type", "scope", "sittingDay", "week", "weeks", "councils"]
    assert ov["sittingDay"] == 4 and ov["councils"] == {
        "nr": {"sitting": True}, "sr": {"sitting": True}}  # fmt: skip
    items = _card(s, "sofar", "sessionDecisions", "sofar")["items"]
    # (100, Stelle 0) zweimal: NR 4,6 vor SR 2,2; dann nach Punkten
    assert [(x["council"], x["date"], x["businessId"]) for x in items] == [
        ("nr", D1, 101), ("nr", D1, 100), ("sr", D3, 104)]  # fmt: skip
    assert list(items[0])[:3] == ["council", "date", "businessId"]
    # Stand ohne nextStep
    assert [x["status"] for x in items] == [
        None,
        {"class": "difference", "council": "nr", "date": D1},
        {"class": "adopted", "council": "sr", "date": D3},
    ]
    top = _card(s, "sofar", "pattern", "sofar")["councils"]["nr"]["top"]
    assert (top["count"], top["share"]) == (8, round_half_up(8, 12, 4))
    assert not check(export_old).errors()


def test_old_format_max_also_by_hand(tmp_path):
    # Übrige am 30.11. in Rangfolge: SR 103 (2,8), NR 100 Entwurf 2 (2,6). Mit max_also 1
    # bleibt nur der erste der Rangfolge; ab 0.20.0 gibt es keine Obergrenze
    folder = _folder(tmp_path, _old_format(_reports(), max_also=1))
    s = _load(folder)
    also = _card(s, D1, "alsoDecided")["items"]
    assert [(x["council"], x["businessId"]) for x in also] == [("sr", 103)]
    assert s["rules"]["maxAlso"] == 1
    assert not check(folder).errors()
    # Mutationsprobe: ungekürzt (wie ab 0.20.0) muss rot werden
    new = _load(_folder(tmp_path / "neu", _reports()))
    _card(s, D1, "alsoDecided")["items"] = _card(new, D1, "alsoDecided")["items"]
    _save(folder, s)
    f = check(folder)
    hits = [e for e in f.errors() if e.code == "stories_items"]
    assert [(e.expected, e.actual) for e in hits] == [("keine", '["nr/100/2"]')]


def test_max_also_is_not_read_in_new_format(tmp_path):
    """Mit max_week_decisions wird max_also nicht gelesen (methode.md «Zwei Formate»)."""
    block = {**RULES["stories"], "max_also": 1}
    folder = _folder(tmp_path, _with_rules(_reports(), block, RULES["version"]))
    s = _load(folder)
    assert "maxAlso" not in s["rules"] and s["rules"]["maxWeekDecisions"] == 5
    assert len(_card(s, D1, "alsoDecided")["items"]) == 2
    assert not check(folder).errors()


def test_block_without_both_limits_stops_combine(tmp_path):
    """Weder max_week_decisions noch max_also: combine bricht ab, eine Datei ist ein Fehler."""
    folder = _folder(tmp_path, _reports())
    block = {k: v for k, v in RULES["stories"].items() if k != "max_week_decisions"}
    for rid, rep in _with_rules(_reports(), block, RULES["version"]).items():
        _write(folder / f"{rid}.json", rep)
    f = check(folder)
    hits = [e for e in f.errors() if e.code == "stories_input"]
    assert hits and "max_week_decisions" in str(hits[0].actual)


def test_weeks_across_monday_by_hand(weeks):
    s = _load(weeks)
    # Beginn Mittwoch 2.12.: Freitag 4.12. und Sonntag 6.12. sind Woche 1, Montag 7.12. Woche 2,
    # Montag 21.12. Woche 4 von 4; Woche 3 ohne Sitzungstag hat keinen Stapel
    assert [st["id"] for st in s["stacks"]] == [
        W4, W3, W2, W1, "week-4", "week-2", "week-1", "sofar"]  # fmt: skip
    assert [_card(s, d, "overview")["week"] for d in (W1, W2, W3, W4)] == [1, 1, 2, 4]
    assert [(st["date"], st["week"]) for st in s["stacks"][4:7]] == [(W4, 4), (W3, 2), (W2, 1)]
    for sid, expected in {
        "week-1": (2, 1, 4, 2, W1),
        "week-2": (3, 2, 4, 1, W3),
        "week-4": (4, 4, 4, 1, W4),
        "sofar": (4, 4, 4, 4, W1),
    }.items():
        ov = _stack(s, sid)["cards"][0]
        assert (ov["sittingDay"], ov["week"], ov["weeks"], ov["days"], ov["from"]) == expected
    # NR tagt am 4. und 7.12., SR an allen vier Tagen
    assert _stack(s, "week-1")["cards"][0]["councils"] == {
        "nr": {"sitting": True, "days": 1, "votes": 5},
        "sr": {"sitting": True, "days": 2, "votes": 5},
    }
    assert _stack(s, "week-4")["cards"][0]["councils"] == {
        "nr": {"sitting": False, "days": 0, "votes": 0},
        "sr": {"sitting": True, "days": 1, "votes": 1},
    }
    assert _stack(s, "sofar")["cards"][0]["councils"] == {
        "nr": {"sitting": True, "days": 2, "votes": 8},
        "sr": {"sitting": True, "days": 4, "votes": 8},
    }
    assert not check(weeks).errors(), [x.message for x in check(weeks).errors()]


def test_day_stacks_of_weeks_by_hand(weeks):
    s = _load(weeks)
    # 4.12.: NR 200/1 Gesamtabstimmung 3 + 0,4 + 1 = 4,4; NR 200/2 other 2,4; NR 202, NR 203
    # other 2,2; Motionen NR 205, SR 204, SR 205 je 1 + 0,2 + 1 = 2,2. Wählbar: keine Vorstösse,
    # je Rat und Geschäft der erste; der SR hat keinen wählbaren, es bleibt beim NR
    assert _cards(s, W1) == [
        "overview/day",
        "decision/day/nr/200/1",
        "decision/day/nr/202/1",
        "decision/day/nr/203/1",
        "alsoDecided/day",
        "pattern/sofar",
    ]
    # Beschluss des anderen Rats ohne Datum gilt als früher: kein nächster Schritt (202);
    # Beschluss ohne Rat erst am 6.12.: am 4.12. noch «anderer Rat» (203)
    assert [_card(s, W1, "decision", n=n)["nextStep"] for n in range(3)] == [
        "otherCouncil", None, "otherCouncil"]  # fmt: skip
    also = _card(s, W1, "alsoDecided")["items"]
    # NR vor SR, innerhalb des Rats in Rangfolge; ohne Obergrenze
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["class"]) for x in also] == [
        ("nr", 200, 2, "adopted"), ("nr", 205, 0, "adopted"),
        ("sr", 204, 0, "rejected"), ("sr", 205, 0, "adopted")]  # fmt: skip
    # 7.12.: vier Schlussabstimmungen zu 200 je 4 + 0,4 + 1 = 5,4, 201 (Vorstoss) 5,2. Die
    # Hauptentscheide bleiben, auch wenn ihr Entwurf in finals steht. Von den vier übrigen
    # entfällt NR 201 Entwurf 0 (fremde Abstimmung: die Schlussabstimmung gilt Entwurf 1, und
    # der ist am selben Tag im NR Kandidat); NR 200/2, SR 200/2 und NR 201/1 stehen in finals
    # und darum nicht in «Ebenfalls entschieden»: Die Karte fehlt ganz
    assert _cards(s, W3) == [
        "overview/day",
        "decision/day/nr/200/1",
        "decision/day/sr/200/1",
        "finals/day",
        "pattern/sofar",
    ]
    nr200 = _card(s, W3, "decision")
    # Schlussabstimmung abgelehnt, Ja heisst Annahme: abgelehnt; dagegen stimmten S und M
    assert (nr200["basis"], nr200["class"], nr200["yesMeans"]) == ("vote", "rejected", "adopt")
    assert nr200["vote"]["against"] == ["S", "M"]
    # finals des Tages: 200/1 im NR abgelehnt, im SR angenommen: rejected (für die Karte des SR
    # mit class adopted gilt also result rejected); 200/2 beide angenommen; 201/1 nur der NR
    fin = _card(s, W3, "finals")
    assert [(x["businessId"], x["draft"]["number"], x["result"], list(x["councils"]))
            for x in fin["items"]] == [
        (200, 1, "rejected", ["nr", "sr"]), (200, 2, "adopted", ["nr", "sr"]),
        (201, 1, "pending", ["nr"])]  # fmt: skip
    assert fin["summary"] == {"adopted": 1, "rejected": 1, "pending": 1}
    assert {v["date"] for x in fin["items"] for v in x["councils"].values()} == {W3}
    assert (_card(s, W3, "decision", n=1)["class"], fin["items"][0]["result"]) == (
        "adopted", "rejected")  # fmt: skip
    # 21.12.: nur Vorstoss 201 im SR, kein Hauptentscheid. Entwurf 1 amtlich «Zustimmung» mit
    # Schlussabstimmung: Schlussentscheid des Tages (class aus der Abstimmung, der NR fehlt am
    # Tag: pending). Entwurf 0 nach Abstimmung entfällt (fremde Abstimmung zu Entwurf 1)
    assert _cards(s, W4) == ["overview/day", "finals/day", "pattern/sofar"]
    fin = _card(s, W4, "finals")
    assert [(x["businessId"], x["draft"]["number"], x["result"]) for x in fin["items"]] == [
        (201, 1, "pending")]  # fmt: skip
    assert fin["items"][0]["councils"] == {
        "sr": {"date": W4, "basis": "vote", "class": "adopted",
               "vote": {"yes": 28, "no": 12, "outcome": "accepted", "against": ["V"]}},
    }  # fmt: skip
    # kein Kandidat (201, Entwurf 0) mehr, an keinem Tag und in keinem Stapel
    drafts_201 = {
        x["draft"]["number"]
        for st in s["stacks"]
        for c in st["cards"]
        for x in [c, *(c.get("items") or [])]
        if x.get("businessId") == 201 and isinstance(x.get("draft"), dict)
    }
    assert drafts_201 == {1}


def test_week_dedupe_and_status_by_hand(weeks):
    s = _load(weeks)
    # Woche 1 (4. und 6.12., E = 6.12.). Hauptentscheide der Tage: NR 200/1 (4,4), NR 202,
    # NR 203 am 4.12.; SR 200/1 am 6.12. (zwei Abstimmungen: 3 + 0,4 + 1 = 4,4). Rangfolge:
    # bei gleich vielen Punkten der spätere Tag, also SR 200/1 vor NR 200/1; je Geschäft nur
    # der erste. Gezeigt: beide Kandidaten zu (200, Entwurf 1) haben eine Gesamtabstimmung, es
    # gilt der spätere Tag, der SR vom 6.12.
    assert _cards(s, "week-1") == [
        "overview/week",
        "decision/week/sr/200/1",
        "decision/week/nr/202/1",
        "decision/week/nr/203/1",
        "alsoDecided/week",
    ]
    ov = _card(s, "week-1", "overview", "week")
    assert ov["headlines"] == [
        {"council": "sr", "businessId": 200, "draft": 1, "class": "difference"},
        {"council": "nr", "businessId": 202, "draft": 1, "class": "adopted"},
        {"council": "nr", "businessId": 203, "draft": 1, "class": "adopted"},
    ]
    # (200,1), (200,2), (202,1), (203,1), (204,0), (205,0): 3 Karten + 3 übrige
    assert ov["decided"] == 6
    sr200, nr202, nr203 = (_card(s, "week-1", "decision", "week", n) for n in range(3))
    assert (sr200["date"], sr200["effort"], sr200["nextStep"]) == (W2, 2, "backToOther")
    assert sr200["status"] == {"class": "difference", "council": "sr", "date": W2,
                               "nextStep": "backToOther"}  # fmt: skip
    # letzter Beschluss in der Folge von decisions ist der des SR ohne Datum (zählt als früher)
    assert nr202["status"] == {"class": "agreed", "council": "sr", "date": None,
                               "nextStep": "agreed"}  # fmt: skip
    # Beschluss ohne Rat: council null, nextStep immer null
    assert nr203["status"] == {"class": "rejected", "council": None, "date": W2,
                               "nextStep": None}  # fmt: skip
    assert list(nr203["status"]) == ["class", "council", "date", "nextStep"]
    # Übrige: (204,0) an beiden Tagen im SR, es bleibt der spätere Tag (6.12., amtlich
    # angenommen statt abgelehnt nach Abstimmung); (205,0) am selben Tag in beiden Räten mit
    # gleich vielen Punkten: NR. Ordnung: 2,4 vor 2,2, dann späterer Tag, dann NR vor SR
    also = _card(s, "week-1", "alsoDecided", "week")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"], x["class"])
            for x in also] == [
        ("nr", 200, 2, W1, "adopted"), ("sr", 204, 0, W2, "adopted"),
        ("nr", 205, 0, W1, "adopted")]  # fmt: skip
    assert [x["status"] for x in also] == [
        {"class": "adopted", "council": "nr", "date": W1, "nextStep": "otherCouncil"},
        {"class": "adopted", "council": "sr", "date": W2, "nextStep": "otherCouncil"},
        None,
    ]


def test_finals_by_hand(weeks):
    s = _load(weeks)
    # Woche 2 (7.12.): Hauptentscheide des Tages NR 200/1 und SR 200/1, dasselbe Geschäft mit
    # gleich vielen Punkten am selben Tag: gewählt und gezeigt der NR
    assert _cards(s, "week-2") == ["overview/week", "decision/week/nr/200/1", "finals/week"]
    d200 = _card(s, "week-2", "decision", "week")
    # der Stand kennt die Schlussabstimmung nicht: letzter amtlicher Beschluss vom 6.12.
    assert (d200["class"], d200["date"]) == ("rejected", W3)
    assert d200["status"] == {"class": "difference", "council": "sr", "date": W2,
                              "nextStep": "backToOther"}  # fmt: skip
    fin = _card(s, "week-2", "finals", "week")
    # 200/1: im NR abgelehnt, im SR angenommen: rejected. 200/2: beide angenommen: adopted.
    # 201/1: nur der NR: pending. 201/0: Die Schlussabstimmung gilt Entwurf 1, kein Eintrag
    # (der Kandidat entfällt schon am Tag als Kandidat mit fremder Abstimmung).
    # Ordnung: 5,4, 5,4, 5,2, bei Gleichstand Nummer und Stelle
    assert [(x["businessId"], x["draft"]["number"], x["result"], list(x["councils"]))
            for x in fin["items"]] == [
        (200, 1, "rejected", ["nr", "sr"]), (200, 2, "adopted", ["nr", "sr"]),
        (201, 1, "pending", ["nr"])]  # fmt: skip
    assert fin["summary"] == {"adopted": 1, "rejected": 1, "pending": 1}
    assert list(fin["items"][0]) == ["businessId", "number", "title", "draft", "businessType",
                                     "initiativeDecree", "councils", "result"]  # fmt: skip
    # wie die Karte des Tages (alle Schlussabstimmungen der Woche am 7.12.), nur scope
    assert fin == {**_card(s, W3, "finals"), "scope": "week"}
    assert fin["items"][0]["councils"] == {
        "nr": {"date": W3, "basis": "vote", "class": "rejected",
               "vote": {"yes": 80, "no": 110, "outcome": "rejected", "against": ["S", "M"]}},
        "sr": {"date": W3, "basis": "vote", "class": "adopted",
               "vote": {"yes": 30, "no": 10, "outcome": "accepted", "against": ["V"]}},
    }  # fmt: skip
    assert fin["items"][2]["businessType"] == INITIATIVE
    # 201 Entwurf 0 ist kein Kandidat mehr: keine übrigen, die Karte alsoDecided fehlt.
    # (200,1), (200,2), (201,1): 1 Karte + 3 Schlussentscheide − 1 doppelt
    assert _card(s, "week-2", "overview", "week")["decided"] == 3
    # Woche 4 (21.12.): nur der SR. 201/1 hat am Tag der Schlussabstimmung den amtlichen
    # Beschluss «Zustimmung» (der Kandidat ist official/agreed, so steht er im Tagesstapel);
    # in finals zählt die Schlussabstimmung: basis vote, class adopted (28:12, Ja = Annahme).
    # Der NR fehlt in der Woche: pending
    assert _cards(s, "week-4") == ["overview/week", "finals/week"]
    assert _card(s, "week-4", "overview", "week")["decided"] == 1
    fin4 = _card(s, "week-4", "finals", "week")
    assert fin4["summary"] == {"adopted": 0, "rejected": 0, "pending": 1}
    assert fin4["items"][0]["councils"] == {
        "sr": {"date": W4, "basis": "vote", "class": "adopted",
               "vote": {"yes": 28, "no": 12, "outcome": "accepted", "against": ["V"]}},
    }  # fmt: skip
    assert fin4["items"][0]["result"] == "pending"
    assert _card(s, "week-4", "overview", "week")["headlines"] == []


def test_session_by_hand(weeks):
    s = _load(weeks)
    # Session (E = 21.12.): 200 Entwurf 1 viermal Hauptentscheid eines Tages, zuoberst der
    # 7.12. (5,4) in beiden Räten: NR. Danach NR 202 und NR 203 (je 2,2 am 4.12., nach Nummer).
    # Gezeigt zu (200, Entwurf 1): spätester Tag mit massgeblicher Abstimmung ist der 7.12.,
    # gleich viele Punkte, NR vor SR
    assert _cards(s, "sofar") == [
        "overview/sofar",
        "decision/sofar/nr/200/1",
        "decision/sofar/nr/202/1",
        "decision/sofar/nr/203/1",
        "finals/sofar",
        "alsoDecided/sofar",
        "pattern/sofar",
    ]
    assert _card(s, "sofar", "decision", "sofar")["date"] == W3
    fin = _card(s, "sofar", "finals", "sofar")
    # 201/1: NR angenommen (7.12.), SR am 21.12. in der Schlussabstimmung angenommen; der
    # amtliche Beschluss «Zustimmung» desselben Tages zählt in finals nicht: adopted
    assert [(x["businessId"], x["draft"]["number"], x["result"]) for x in fin["items"]] == [
        (200, 1, "rejected"), (200, 2, "adopted"), (201, 1, "adopted")]  # fmt: skip
    assert {k: (v["date"], v["basis"], v["class"])
            for k, v in fin["items"][2]["councils"].items()} == {
        "nr": (W3, "vote", "adopted"), "sr": (W4, "vote", "adopted")}  # fmt: skip
    assert fin["summary"] == {"adopted": 2, "rejected": 1, "pending": 0}
    # Übrige: (201,0) entfällt in beiden Räten (fremde Abstimmung am 7.12. und am 21.12.);
    # (200,2) steht in finals und fällt darum weg, auch der Kandidat des NR vom 4.12.
    also = _card(s, "sofar", "alsoDecided", "sofar")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"]) for x in also] == [
        ("sr", 204, 0, W2), ("nr", 205, 0, W1)]  # fmt: skip
    # 3 Karten + 3 Schlussentscheide − 1 doppelt (200,1) + 2 übrige
    assert _card(s, "sofar", "overview", "sofar")["decided"] == 7
    pat = _card(s, "sofar", "pattern", "sofar")["councils"]
    assert (pat["nr"]["counted"], pat["sr"]["counted"]) == (8, 8)


def test_picks_day_stacks_by_hand(picks):
    s = _load(picks)
    assert [st["id"] for st in s["stacks"]] == [Q4, Q3, Q2, Q1, "week-2", "week-1", "sofar"]
    # 7.12.: NR 300/1 und SR 300/3 Gesamtabstimmung 3 + 0,2 + 1 = 4,2; NR 302/1 ohne
    # massgebliche Abstimmung 2 + 0,4 = 2,4. Abwechselnd der Rat: NR, SR, NR
    assert _cards(s, Q1) == ["overview/day", "decision/day/nr/300/1", "decision/day/sr/300/3",
                             "decision/day/nr/302/1", "pattern/sofar"]  # fmt: skip
    nr302 = _card(s, Q1, "decision", n=2)
    assert (nr302["basis"], nr302["class"], nr302["effort"], nr302["vote"]) == (
        "official", "adopted", 2, None)  # fmt: skip
    # 8.12.: NR 300/2 3 + 0,4 + 1 = 4,4; SR 301/1 ohne Gegenstimme 3 + 0,2 = 3,2
    assert _cards(s, Q2) == ["overview/day", "decision/day/nr/300/2", "decision/day/sr/301/1",
                             "pattern/sofar"]  # fmt: skip
    sr301 = _card(s, Q2, "decision", n=1)
    assert (sr301["basis"], sr301["class"], sr301["nextStep"], sr301["vote"]["against"]) == (
        "official", "difference", "backToOther", [])  # fmt: skip
    # 9.12.: beide ohne massgebliche Abstimmung, je 2 + 0,2 = 2,2
    assert _cards(s, Q3) == ["overview/day", "decision/day/nr/301/1", "decision/day/sr/302/1",
                             "pattern/sofar"]  # fmt: skip
    assert [_card(s, Q3, "decision", n=n)["vote"] for n in range(2)] == [None, None]
    # 14.12.: SR 304/1 4 + 0,4 + 1 = 5,4, die drei andern 5,2. Abwechselnd: SR 304, NR 303,
    # SR 303; NR 304/1 bleibt übrig (amtlich «Zustimmung»), sein Entwurf steht aber in finals
    # des Tages: nicht in «Ebenfalls entschieden», der Rat steht in councils des Eintrags
    assert _cards(s, Q4) == [
        "overview/day",
        "decision/day/sr/304/1",
        "decision/day/nr/303/1",
        "decision/day/sr/303/1",
        "finals/day",
        "pattern/sofar",
    ]
    fin = _card(s, Q4, "finals")
    assert [(x["businessId"], x["result"], list(x["councils"])) for x in fin["items"]] == [
        (304, "adopted", ["nr", "sr"]), (303, "pending", ["nr", "sr"])]  # fmt: skip
    # die Karte decision behält Klasse und basis des Kandidaten, finals rechnet aus der Abstimmung
    assert _card(s, Q4, "decision", n=1)["class"] == "agreed"
    assert fin["items"][1]["councils"]["nr"] == {
        "date": Q4, "basis": "vote", "class": None,
        "vote": {"yes": 150, "no": 40, "outcome": "accepted", "against": ["V"]},
    }  # fmt: skip
    assert fin == {**_card(s, "week-2", "finals", "week"), "scope": "day"}
    assert not check(picks).errors(), [x.message for x in check(picks).errors()]


def test_picks_one_card_per_business_by_hand(picks):
    """Hauptentscheide der Woche in Schritten: Rangfolge, Auswahl je Geschäft, Anzeige."""
    s = _load(picks)
    # Woche 1 (7. bis 9.12., E = 9.12.). Rangfolge der sieben Tages-Hauptentscheide:
    # NR 300/2 (8.12., 4,4), NR 300/1 (7.12., 4,2), SR 300/3 (7.12., 4,2), SR 301/1 (8.12.,
    # 3,2), NR 302/1 (7.12., 2,4), NR 301/1 (9.12., 2,2), SR 302/1 (9.12., 2,2).
    # Auswahl je Geschäft: 300 mit Entwurf 2 (Entwürfe 1 und 3 fallen weg), 301, 302.
    assert _cards(s, "week-1") == [
        "overview/week",
        "decision/week/nr/300/2",
        "decision/week/sr/301/1",
        "decision/week/sr/302/1",
        "alsoDecided/week",
    ]
    ov = _card(s, "week-1", "overview", "week")
    assert (ov["sittingDay"], ov["week"], ov["weeks"], ov["days"], ov["from"]) == (3, 1, 2, 3, Q1)
    assert ov["councils"] == {
        "nr": {"sitting": True, "days": 3, "votes": 6},
        "sr": {"sitting": True, "days": 3, "votes": 3},
    }
    # headlines folgen den gezeigten Kandidaten
    assert ov["headlines"] == [
        {"council": "nr", "businessId": 300, "draft": 2, "class": "adopted"},
        {"council": "sr", "businessId": 301, "draft": 1, "class": "difference"},
        {"council": "sr", "businessId": 302, "draft": 1, "class": "agreed"},
    ]
    d300, d301, d302 = (_card(s, "week-1", "decision", "week", n) for n in range(3))
    assert (d300["date"], d300["effort"], d300["status"]) == (Q2, 2, None)
    # 301 Entwurf 1: Der späteste Kandidat ist der NR vom 9.12. ohne massgebliche Abstimmung;
    # er wird übersprungen, gezeigt wird der SR vom 8.12. mit der Gesamtabstimmung 40:0. Die
    # Karte gleicht der Tageskarte; der Stand nennt den späteren Beschluss des NR
    day = _card(s, Q2, "decision", n=1)
    assert {k: v for k, v in d301.items() if k not in ("scope", "date", "status")} == {
        k: v for k, v in day.items() if k != "scope"
    }
    assert (d301["council"], d301["date"], d301["class"], d301["nextStep"]) == (
        "sr", Q2, "difference", "backToOther")  # fmt: skip
    assert (d301["vote"]["result"]["yes"], d301["vote"]["result"]["no"]) == (40, 0)
    assert d301["status"] == {"class": "agreed", "council": "nr", "date": Q3,
                              "nextStep": "agreed"}  # fmt: skip
    # 302 Entwurf 1: gewählt vom NR am 7.12. (2,4 Punkte); kein Kandidat hat eine massgebliche
    # Abstimmung, gezeigt wird darum der späteste überhaupt, der SR vom 9.12. (2,2 Punkte)
    assert (d302["council"], d302["date"], d302["basis"], d302["class"], d302["nextStep"]) == (
        "sr", Q3, "official", "agreed", "agreed")  # fmt: skip
    assert (d302["effort"], d302["debateDay"], d302["yesMeans"], d302["vote"]) == (1, 1, None, None)
    assert d302["status"] == {"class": "agreed", "council": "sr", "date": Q3,
                              "nextStep": "agreed"}  # fmt: skip
    # Übrige: die weiteren Entwürfe von 300, gleich viele Punkte am selben Tag: NR vor SR
    also = _card(s, "week-1", "alsoDecided", "week")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"], x["status"])
            for x in also] == [("nr", 300, 1, Q1, None), ("sr", 300, 3, Q1, None)]  # fmt: skip
    # (300,1), (300,2), (300,3), (301,1), (302,1): 3 Karten + 2 übrige
    assert ov["decided"] == 5


def test_picks_finals_class_from_vote_by_hand(picks):
    """finals: class immer aus der Schlussabstimmung, basis immer vote, class kann null sein."""
    s = _load(picks)
    # Woche 2 (14.12.). Rangfolge der Tages-Hauptentscheide: SR 304/1 (5,4), NR 303/1 (5,2),
    # SR 303/1 (5,2). Auswahl: 304, 303. Gezeigt zu 304: SR und NR am selben Tag, der SR hat
    # mehr Punkte (5,4 gegen 5,2; Punkte gehen vor «NR vor SR»). Zu 303: gleich viele, NR.
    assert _cards(s, "week-2") == [
        "overview/week",
        "decision/week/sr/304/1",
        "decision/week/nr/303/1",
        "finals/week",
    ]
    ov = _card(s, "week-2", "overview", "week")
    assert (ov["sittingDay"], ov["week"], ov["days"], ov["from"], ov["decided"]) == (
        4, 2, 1, Q4, 2)  # fmt: skip
    d304, d303 = (_card(s, "week-2", "decision", "week", n) for n in range(2))
    assert (d304["basis"], d304["class"], d304["effort"]) == ("vote", "adopted", 2)
    assert d304["status"] == {"class": "agreed", "council": "nr", "date": Q4,
                              "nextStep": "agreed"}  # fmt: skip
    # Die Karte behält Klasse und basis des Kandidaten (amtlich «Zustimmung»)
    assert (d303["basis"], d303["class"], d303["yesMeans"], d303["nextStep"]) == (
        "official", "agreed", None, "agreed")  # fmt: skip
    fin = _card(s, "week-2", "finals", "week")
    # Ordnung: grösste Punktzahl 5,4 (304) vor 5,2 (303)
    assert [(x["businessId"], x["draft"]["number"], x["result"]) for x in fin["items"]] == [
        (304, 1, "adopted"), (303, 1, "pending")]  # fmt: skip
    # 304: Der Kandidat des NR ist official/agreed (so steht er am 14.12. unter «Ebenfalls
    # entschieden»); in finals zählt die Schlussabstimmung 150:40, Ja = Annahme: adopted
    assert fin["items"][0]["councils"] == {
        "nr": {"date": Q4, "basis": "vote", "class": "adopted",
               "vote": {"yes": 150, "no": 40, "outcome": "accepted", "against": ["V"]}},
        "sr": {"date": Q4, "basis": "vote", "class": "adopted",
               "vote": {"yes": 31, "no": 9, "outcome": "accepted", "against": ["V"]}},
    }  # fmt: skip
    # 303: Die Schlussabstimmung des NR hat keine Ja-Bedeutung: class null, zählt weder als
    # angenommen noch als abgelehnt, also pending trotz Annahme im SR
    assert fin["items"][1]["councils"] == {
        "nr": {"date": Q4, "basis": "vote", "class": None,
               "vote": {"yes": 150, "no": 40, "outcome": "accepted", "against": ["V"]}},
        "sr": {"date": Q4, "basis": "vote", "class": "adopted",
               "vote": {"yes": 30, "no": 10, "outcome": "accepted", "against": ["V"]}},
    }  # fmt: skip
    assert fin["summary"] == {"adopted": 1, "rejected": 0, "pending": 1}


def test_picks_session_by_hand(picks):
    s = _load(picks)
    # Session (E = 14.12.). Rangfolge der zehn Tages-Hauptentscheide: SR 304/1 (5,4),
    # NR 303/1, SR 303/1 (5,2), NR 300/2 (4,4), NR 300/1, SR 300/3 (4,2), SR 301/1 (3,2),
    # NR 302/1 (2,4), NR 301/1, SR 302/1 (2,2). Fünf Geschäfte, fünf Karten in dieser Folge;
    # gezeigt wie in den Wochen (301 SR vom 8.12., 302 SR vom 9.12.)
    assert _cards(s, "sofar") == [
        "overview/sofar",
        "decision/sofar/sr/304/1",
        "decision/sofar/nr/303/1",
        "decision/sofar/nr/300/2",
        "decision/sofar/sr/301/1",
        "decision/sofar/sr/302/1",
        "finals/sofar",
        "alsoDecided/sofar",
        "pattern/sofar",
    ]
    assert [_card(s, "sofar", "decision", "sofar", n)["date"] for n in range(5)] == [
        Q4, Q4, Q2, Q2, Q3]  # fmt: skip
    assert _card(s, "sofar", "finals", "sofar")["items"] == (
        _card(s, "week-2", "finals", "week")["items"])  # fmt: skip
    also = _card(s, "sofar", "alsoDecided", "sofar")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"]) for x in also] == [
        ("nr", 300, 1), ("sr", 300, 3)]  # fmt: skip
    # 5 Karten + 2 Schlussentscheide − 2 doppelt + 2 übrige
    assert _card(s, "sofar", "overview", "sofar")["decided"] == 7


def test_picks_limit_counts_businesses_by_hand(tmp_path):
    """Die Obergrenze zählt Geschäfte, nicht Einträge der Rangfolge."""
    block = {**RULES["stories"], "max_week_decisions": 2, "max_session_decisions": 3}
    folder = _folder(tmp_path, _with_rules(_picks_reports(), block, RULES["version"]))
    s = _load(folder)
    # Woche 1: Die ersten drei Einträge der Rangfolge sind Entwürfe von 300; die zweite Karte
    # ist trotzdem 301. 302 liegt über der Obergrenze und steht bei den übrigen, dort mit dem
    # Kandidaten des spätesten Tages (SR, 9.12.)
    assert _cards(s, "week-1") == [
        "overview/week", "decision/week/nr/300/2", "decision/week/sr/301/1",
        "alsoDecided/week"]  # fmt: skip
    also = _card(s, "week-1", "alsoDecided", "week")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"]) for x in also] == [
        ("nr", 300, 1, Q1), ("sr", 300, 3, Q1), ("sr", 302, 1, Q3)]  # fmt: skip
    assert _card(s, "week-1", "overview", "week")["decided"] == 5
    # Session: 304, 303, 300. Bei den übrigen gilt je Entwurf der späteste Tag, auch ohne
    # massgebliche Abstimmung (301: NR vom 9.12.); gleich viele Punkte und Tag: NR vor SR
    assert _cards(s, "sofar")[:5] == [
        "overview/sofar", "decision/sofar/sr/304/1", "decision/sofar/nr/303/1",
        "decision/sofar/nr/300/2", "finals/sofar"]  # fmt: skip
    also = _card(s, "sofar", "alsoDecided", "sofar")["items"]
    assert [(x["council"], x["businessId"], x["draft"]["number"], x["date"]) for x in also] == [
        ("nr", 300, 1, Q1), ("sr", 300, 3, Q1), ("nr", 301, 1, Q3), ("sr", 302, 1, Q3)]  # fmt: skip
    assert _card(s, "sofar", "overview", "sofar")["decided"] == 7
    assert not check(folder).errors()


def test_period_limits_from_report_rules_by_hand(tmp_path):
    """max_week_decisions und max_session_decisions kommen aus den Regeln der Berichte."""
    block = {**RULES["stories"], "max_week_decisions": 2, "max_session_decisions": 1}
    folder = _folder(tmp_path, _with_rules(_weeks_reports(), block, RULES["version"]))
    s = _load(folder)
    assert (s["rules"]["maxWeekDecisions"], s["rules"]["maxSessionDecisions"]) == (2, 1)
    assert _cards(s, "week-1") == [
        "overview/week", "decision/week/sr/200/1", "decision/week/nr/202/1",
        "alsoDecided/week"]  # fmt: skip
    # NR 203 ist kein Hauptentscheid der Woche mehr und steht bei den übrigen (2,2 am 4.12.,
    # nach dem SR vom 6.12., vor NR 205 nach Nummer); decided bleibt 6
    also = _card(s, "week-1", "alsoDecided", "week")["items"]
    assert [(x["council"], x["businessId"]) for x in also] == [
        ("nr", 200), ("sr", 204), ("nr", 203), ("nr", 205)]  # fmt: skip
    assert _card(s, "week-1", "overview", "week")["decided"] == 6
    assert _cards(s, "sofar")[:3] == ["overview/sofar", "decision/sofar/nr/200/1", "finals/sofar"]
    # 200/2 steht in finals; übrig: NR 202, NR 203, SR 204, NR 205 (201 Entwurf 0 entfällt)
    assert len(_card(s, "sofar", "alsoDecided", "sofar")["items"]) == 4
    assert _card(s, "sofar", "overview", "sofar")["decided"] == 7
    assert not check(folder).errors()


def test_clean_stories_pass(export, monkeypatch):
    f = check(export)
    assert not f.errors(), [x.message for x in f.errors()]
    # Die minimalen Berichte taugen nicht für P4 der Berichte: hier nur die Einbindung
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    result, meta = run([export], None, None)
    assert not [x for x in result.errors() if x.where.startswith(NAME)]
    assert meta["combined"][0]["stories"] == [NAME]
    doc = _load(export)
    _card(doc, D2, "wholeDay")["councils"]["nr"]["votes"] = 4
    _save(export, doc)
    result, _ = run([export], None, None)
    assert "stories_mismatch" in result.codes("error")


# Mutationsproben -----------------------------------------------------------------------------


def _set(kind, field, value, day=D1, n=0):
    def fn(doc):
        _card(doc, day, kind, n=n)[field] = value

    return fn


def _set_whole_votes(doc):
    _card(doc, D2, "wholeDay")["councils"]["nr"]["votes"] = 4


def _set_closest(doc):
    _card(doc, D2, "wholeDay")["councils"]["nr"]["closest"]["id"] = "21"


def _set_group_sums(doc):
    _card(doc, D1, "decision")["vote"]["groupSumsMatch"] = True


def _set_headline_class(doc):
    _card(doc, D1, "overview")["headlines"][0]["class"] = "agreed"


def _swap_headlines(doc):
    h = _card(doc, D1, "overview")["headlines"]
    h[1], h[2] = h[2], h[1]


def _swap_decisions(doc):
    cards = _stack(doc, D1)["cards"]
    cards[2], cards[3] = cards[3], cards[2]


def _swap_also(doc):
    items = _card(doc, D1, "alsoDecided")["items"]
    items[0], items[1] = items[1], items[0]


def _also_class(doc):
    _card(doc, D1, "alsoDecided")["items"][1]["class"] = "adopted"


def _also_yes_means(doc):
    _card(doc, D1, "alsoDecided")["items"][1]["yesMeans"] = "adopt"


def _drop_yes_means(doc):
    del _card(doc, D1, "decision")["yesMeans"]


def _status(doc):
    _card(doc, "sofar", "sessionDecisions", "sofar")["items"][1]["status"]["class"] = "agreed"


def _session_order(doc):
    items = _card(doc, "sofar", "sessionDecisions", "sofar")["items"]
    items[0], items[1] = items[1], items[0]


def _set_week(doc):
    _card(doc, D4, "overview")["week"] = 1


def _set_share(doc):
    _card(doc, D1, "pattern", "sofar")["councils"]["nr"]["top"]["share"] = 0.5001


def _drop_whole(doc):
    _stack(doc, D2)["cards"].pop(1)


def _swap_stacks(doc):
    doc["stacks"][0], doc["stacks"][1] = doc["stacks"][1], doc["stacks"][0]


def _swap_keys(doc):
    card = _card(doc, D1, "overview")
    week = card.pop("week")
    card["week"] = week


def _meaning(doc):
    _card(doc, D1, "decision")["vote"]["meaningNo"] = _t("x")


def _old_rules(doc):
    doc["rules"]["minDayCards"] = 3


MUTATIONS = [
    ("class", _set("decision", "class", "rejected"), "stories_mismatch"),
    ("basis", _set("decision", "basis", "official"), "stories_mismatch"),
    ("nextStep", _set("decision", "nextStep", "otherCouncil", D3), "stories_mismatch"),
    ("nextStep official", _set("decision", "nextStep", "agreed", n=2), "stories_mismatch"),
    ("effort", _set("decision", "effort", 5), "stories_mismatch"),
    ("yesMeans vote", _set("decision", "yesMeans", "reject"), "stories_mismatch"),
    ("yesMeans official", _set("decision", "yesMeans", None, n=2), "stories_mismatch"),
    ("yesMeans null", _set("decision", "yesMeans", "adopt", n=1), "stories_mismatch"),
    ("also yesMeans", _also_yes_means, "stories_mismatch"),
    ("yesMeans missing", _drop_yes_means, "stories_mismatch"),
    ("debateDay", _set("decision", "debateDay", 2), "stories_mismatch"),
    ("headline class", _set_headline_class, "stories_mismatch"),
    ("headline order", _swap_headlines, "stories_items"),
    ("decision order", _swap_decisions, "stories_cards"),
    ("also order", _swap_also, "stories_items"),
    ("also class", _also_class, "stories_mismatch"),
    ("whole votes", _set_whole_votes, "stories_mismatch"),
    ("closest", _set_closest, "stories_mismatch"),
    ("groupSumsMatch", _set_group_sums, "stories_mismatch"),
    ("week", _set_week, "stories_mismatch"),
    ("share", _set_share, "stories_mismatch"),
    ("minDayCards", _old_rules, "stories_mismatch"),
    ("whole missing", _drop_whole, "stories_cards"),
    ("stacks", _swap_stacks, "stories_stacks"),
    ("key order", _swap_keys, "stories_order"),
    ("meaningNo", _meaning, "stories_forbidden"),
]


def _turns_red(folder: Path, name: str, fn, code: str, where: str | None = None) -> None:
    doc = _load(folder)
    fn(doc)
    _save(folder, doc)
    f = check(folder)
    assert code in f.codes("error"), (name, [(x.code, x.message) for x in f.items])
    assert all(x.expected is not None and x.actual is not None for x in f.errors())
    if where is not None:
        # die verfälschte Karte steht im Ort des Befunds
        hits = [x.where for x in f.errors() if x.code == code]
        assert any(where in w for w in hits), (name, hits)


@pytest.mark.parametrize(("name", "fn", "code"), MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_turns_red(export, name, fn, code):
    _turns_red(export, name, fn, code)


# Format bis 0.19.0: Karte sessionDecisions und Kopf


def _old_max_also(doc):
    doc["rules"]["maxAlso"] = 9


def _old_week_stack(doc):
    new = {"id": "week-1", "kind": "week", "date": D3, "week": 1, "cards": []}
    doc["stacks"].insert(-1, new)


def _old_next_step(doc):
    status = _card(doc, "sofar", "sessionDecisions", "sofar")["items"][1]["status"]
    status["nextStep"] = "backToOther"


def _old_headlines(doc):
    _card(doc, "sofar", "overview", "sofar")["headlines"] = []


OLD_MUTATIONS = [
    ("status", _status, "stories_mismatch"),
    ("session order", _session_order, "stories_items"),
    ("maxAlso", _old_max_also, "stories_mismatch"),
    ("week stack", _old_week_stack, "stories_stacks"),
    ("status nextStep", _old_next_step, "stories_mismatch"),
    ("sofar headlines", _old_headlines, "stories_mismatch"),
]


@pytest.mark.parametrize(("name", "fn", "code"), OLD_MUTATIONS, ids=[m[0] for m in OLD_MUTATIONS])
def test_old_format_mutation_turns_red(export_old, name, fn, code):
    _turns_red(export_old, name, fn, code)


def test_other_format_is_layout_error(tmp_path):
    """Datei im Format bis 0.19.0, die Regeln verlangen Wochenstapel, und umgekehrt: ein Befund
    zum Format statt Dutzender zu den Stapeln."""
    old = _load(_folder(tmp_path / "alt", _old_format(_reports())))
    new_folder = _folder(tmp_path / "neu", _reports())
    new = _load(new_folder)
    old["rulesVersion"] = new["rulesVersion"]
    _save(new_folder, old)
    f = check(new_folder)
    hits = [x for x in f.errors() if x.code == "stories_layout"]
    assert len(hits) == 1 and "ab 0.20.0" in hits[0].expected and "bis 0.19.0" in hits[0].actual
    assert not {"stories_stacks", "stories_cards", "stories_items"} & f.codes("error")
    old_folder = tmp_path / "alt"
    new["rulesVersion"] = OLD_VERSION
    _save(old_folder, new)
    f = check(old_folder)
    hits = [x for x in f.errors() if x.code == "stories_layout"]
    assert len(hits) == 1 and "bis 0.19.0" in hits[0].expected and "ab 0.20.0" in hits[0].actual


# Format ab 0.20.0: jede Karte der Stapel über mehrere Tage (Session _weeks_reports)


def _in(sid, kind, n=0):
    def get(doc):
        scope = "sofar" if sid == "sofar" else "week"
        return _card(doc, sid, kind, scope, n)

    return get


def _put(get, path, value):
    """Wert an einem Pfad aus Schlüsseln und Stellen setzen."""

    def fn(doc):
        node = get(doc)
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value

    return fn


def _drop(get, path):
    def fn(doc):
        node = get(doc)
        for key in path[:-1]:
            node = node[key]
        del node[path[-1]]

    return fn


def _swap(get, key, a=0, b=1):
    def fn(doc):
        items = get(doc)[key]
        items[a], items[b] = items[b], items[a]

    return fn


def _stack_field(sid, key, value):
    def fn(doc):
        _stack(doc, sid)[key] = value

    return fn


def _drop_week(doc):
    doc["stacks"] = [s for s in doc["stacks"] if s["id"] != "week-4"]


def _weeks_before_days(doc):
    stacks = doc["stacks"]
    doc["stacks"] = stacks[4:7] + stacks[:4] + stacks[7:]


def _week_3(doc):
    empty = {"id": "week-3", "kind": "week", "date": "2026-12-14", "week": 3, "cards": []}
    doc["stacks"].insert(5, empty)


def _drop_card(sid, kind):
    def fn(doc):
        stack = _stack(doc, sid)
        stack["cards"] = [c for c in stack["cards"] if c["type"] != kind]

    return fn


def _pattern_in_week(doc):
    _stack(doc, "week-1")["cards"].append(_card(doc, "sofar", "pattern", "sofar"))


def _final_of_other_draft(doc):
    # 201 Entwurf 0 als Schlussentscheid, obwohl die Schlussabstimmung Entwurf 1 gilt
    fin = _card(doc, "week-2", "finals", "week")
    entry = copy.deepcopy(fin["items"][2])
    entry["draft"] = {"number": 0, "title": _t("Entwurf 0")}
    fin["items"].append(entry)
    fin["summary"]["pending"] = 2


def _also_duplicate(doc):
    # (204, Entwurf 0) zweimal: auch der frühere Tag
    items = _card(doc, "week-1", "alsoDecided", "week")["items"]
    items.append({**copy.deepcopy(items[1]), "date": W1})


def _also_in_card(doc):
    # NR 202 steht als decision da und darf nicht auch bei den übrigen stehen
    card = _card(doc, "week-1", "decision", "week", 1)
    item = {k: card[k] for k in ("council", "businessId", "number", "title", "draft",
                                 "businessType", "basis", "class", "yesMeans")}  # fmt: skip
    item |= {"vote": None, "date": card["date"], "status": card["status"]}
    _card(doc, "week-1", "alsoDecided", "week")["items"].append(item)


OV1, OV2, OVS = _in("week-1", "overview"), _in("week-2", "overview"), _in("sofar", "overview")
DEC1, FIN2, FINS = _in("week-1", "decision"), _in("week-2", "finals"), _in("sofar", "finals")
ALSO1, ALSOS = _in("week-1", "alsoDecided"), _in("sofar", "alsoDecided")
MISMATCH, ITEMS = "stories_mismatch", "stories_items"
WEEK_MUTATIONS = [
    # overview
    ("days", _put(OV1, ["days"], 3), MISMATCH, "cards[overview/week].days"),
    ("from", _put(OV1, ["from"], W2), MISMATCH, "cards[overview/week].from"),
    ("decided", _put(OV1, ["decided"], 7), MISMATCH, "cards[overview/week].decided"),
    ("decided session", _put(OVS, ["decided"], 9), MISMATCH, "cards[overview/sofar].decided"),
    ("week of stack", _put(OV2, ["week"], 1), MISMATCH, "stacks[week-2].cards[overview/week]"),
    ("sittingDay", _put(OV1, ["sittingDay"], 1), MISMATCH, "cards[overview/week].sittingDay"),
    ("council days", _put(OV1, ["councils", "nr", "days"], 2), MISMATCH, "councils.nr.days"),
    ("council votes", _put(OV1, ["councils", "sr", "votes"], 6), MISMATCH, "councils.sr.votes"),
    ("council sitting", _put(_in("week-4", "overview"), ["councils", "nr", "sitting"], True),
     MISMATCH, "councils.nr.sitting"),
    ("headline order", _swap(OV1, "headlines"), ITEMS, "cards[overview/week].headlines"),
    ("headline class", _put(OV1, ["headlines", 0, "class"], "adopted"), MISMATCH,
     "headlines[sr/200/1].class"),
    ("headlines missing", _drop(OV1, ["headlines"]), MISMATCH, "cards[overview/week].headlines"),
    # decision
    ("decision date", _put(DEC1, ["date"], W1), MISMATCH, "cards[decision/week/sr/200/1].date"),
    ("decision status", _put(DEC1, ["status", "class"], "adopted"), MISMATCH, "status.class"),
    ("status nextStep", _put(DEC1, ["status", "nextStep"], None), MISMATCH, "status.nextStep"),
    ("status null council", _put(_in("week-1", "decision", 2), ["status", "nextStep"],
                                 "otherCouncil"), MISMATCH, "decision/week/nr/203/1].status"),
    ("status null date", _put(_in("week-1", "decision", 1), ["status", "date"], W1), MISMATCH,
     "decision/week/nr/202/1].status.date"),
    ("status no nextStep", _drop(DEC1, ["status", "nextStep"]), MISMATCH, "status.nextStep"),
    ("status later than E", _put(_in("week-2", "decision"), ["status"], None), MISMATCH,
     "stacks[week-2].cards[decision/week/nr/200/1].status"),
    ("decision debateDay", _put(DEC1, ["debateDay"], 2), MISMATCH, "debateDay"),
    ("decision of earlier day", _put(DEC1, ["council"], "nr"), "stories_cards",
     "stacks[week-1].cards"),
    ("decision order", _swap(_in("week-1", "overview"), "headlines", 1, 2), ITEMS, "headlines"),
    ("date missing", _drop(DEC1, ["date"]), MISMATCH, "cards[decision/week/sr/200/1].date"),
    # finals
    ("final result", _put(FIN2, ["items", 0, "result"], "pending"), MISMATCH,
     "cards[finals/week].items[200/1].result"),
    ("final pending", _put(FIN2, ["items", 2, "result"], "adopted"), MISMATCH,
     "items[201/1].result"),
    ("final class", _put(FIN2, ["items", 0, "councils", "nr", "class"], "adopted"), MISMATCH,
     "items[200/1].councils.nr.class"),
    ("final vote", _put(FIN2, ["items", 1, "councils", "sr", "vote", "yes"], 30), MISMATCH,
     "items[200/2].councils.sr.vote.yes"),
    ("final date", _put(FINS, ["items", 2, "councils", "sr", "date"], W3), MISMATCH,
     "cards[finals/sofar].items[201/1].councils.sr.date"),
    ("final basis", _put(FINS, ["items", 2, "councils", "sr", "basis"], "official"), MISMATCH,
     "items[201/1].councils.sr.basis"),
    ("final official class", _put(FINS, ["items", 2, "councils", "sr", "class"], "agreed"),
     MISMATCH, "items[201/1].councils.sr.class"),
    ("final session result", _put(FINS, ["items", 2, "result"], "pending"), MISMATCH,
     "cards[finals/sofar].items[201/1].result"),
    ("final council missing", _drop(FIN2, ["items", 0, "councils", "sr"]), MISMATCH,
     "items[200/1].councils.sr"),
    ("final order", _swap(FIN2, "items"), ITEMS, "cards[finals/week].items"),
    ("final other draft", _final_of_other_draft, ITEMS, "cards[finals/week].items"),
    ("summary", _put(FIN2, ["summary", "adopted"], 2), MISMATCH, "summary.adopted"),
    ("finals missing", _drop_card("week-2", "finals"), "stories_cards", "stacks[week-2].cards"),
    # alsoDecided
    ("also order", _swap(ALSO1, "items", 1, 2), ITEMS, "cards[alsoDecided/week].items"),
    ("also date", _put(ALSO1, ["items", 1, "date"], W1), MISMATCH, "items[sr/204/0].date"),
    ("also earlier day", _put(ALSO1, ["items", 1, "class"], "rejected"), MISMATCH,
     "items[sr/204/0].class"),
    ("also council", _put(ALSO1, ["items", 2, "council"], "sr"), ITEMS, "alsoDecided/week"),
    ("also status", _put(ALSO1, ["items", 0, "status", "nextStep"], None), MISMATCH,
     "items[nr/200/2].status.nextStep"),
    ("also duplicate", _also_duplicate, ITEMS, "cards[alsoDecided/week].items"),
    ("also in card", _also_in_card, ITEMS, "cards[alsoDecided/week].items"),
    ("also session", _put(ALSOS, ["items", 0, "date"], W1), MISMATCH,
     "cards[alsoDecided/sofar].items[sr/204/0].date"),
    ("also missing", _drop_card("week-1", "alsoDecided"), "stories_cards",
     "stacks[week-1].cards"),
    # Stapel
    ("stack week", _stack_field("week-4", "week", 3), MISMATCH, "stacks[week-4].week"),
    ("stack date", _stack_field("week-1", "date", W1), MISMATCH, "stacks[week-1].date"),
    ("stack kind", _stack_field("week-1", "kind", "sofar"), MISMATCH, "stacks[week-1].kind"),
    ("week in day stack", _stack_field(W1, "week", 1), MISMATCH, f"stacks[{W1}].week"),
    ("week missing", _drop_week, "stories_stacks", "stacks"),
    ("week without day", _week_3, "stories_stacks", "stacks"),
    ("weeks before days", _weeks_before_days, "stories_stacks", "stacks"),
    ("pattern in week", _pattern_in_week, "stories_cards", "stacks[week-1].cards"),
    ("pattern missing", _drop_card("sofar", "pattern"), "stories_cards", "stacks[sofar].cards"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "fn", "code", "where"), WEEK_MUTATIONS, ids=[m[0] for m in WEEK_MUTATIONS]
)
def test_week_mutation_turns_red(weeks, name, fn, code, where):
    _turns_red(weeks, name, fn, code, where)


# Hauptentscheide in Schritten und Klasse aus der Schlussabstimmung (Session _picks_reports):
# jede Probe setzt den Wert, den die Regel vor der Nachschärfung ergeben hätte


def _period_card_from_day(sid, n, day, day_n, status):
    """Karte decision eines Zeitraums durch einen anderen Kandidaten (Tageskarte) ersetzen."""

    def fn(doc):
        scope = "sofar" if sid == "sofar" else "week"
        src = copy.deepcopy(_card(doc, day, "decision", n=day_n))
        card = {**src, "scope": scope, "date": day, "status": status}
        cards = _stack(doc, sid)["cards"]
        cards[cards.index(_card(doc, sid, "decision", scope, n))] = card

    return fn


def _second_draft_as_card(doc):
    # 300 Entwurf 1 als zweite Karte der Woche, obwohl 300 schon mit Entwurf 2 dasteht
    src = copy.deepcopy(_card(doc, Q1, "decision"))
    card = {**src, "scope": "week", "date": Q1, "status": None}
    _stack(doc, "week-1")["cards"].insert(2, card)
    also = _card(doc, "week-1", "alsoDecided", "week")
    also["items"] = [x for x in also["items"] if x["council"] != "nr"]


AGREED_NR = {"class": "agreed", "council": "nr", "date": Q3, "nextStep": "agreed"}
AGREED_SR = {"class": "agreed", "council": "sr", "date": Q3, "nextStep": "agreed"}
PFIN2, PFINS = _in("week-2", "finals"), _in("sofar", "finals")
PICK_MUTATIONS = [
    ("three drafts of one business", _second_draft_as_card, "stories_cards",
     "stacks[week-1].cards"),
    ("latest candidate without vote", _period_card_from_day("week-1", 1, Q3, 0, AGREED_NR),
     "stories_cards", "stacks[week-1].cards"),
    ("selected instead of shown", _period_card_from_day("week-1", 2, Q1, 2, AGREED_SR),
     "stories_cards", "stacks[week-1].cards"),
    ("session latest without vote", _period_card_from_day("sofar", 3, Q3, 0, AGREED_NR),
     "stories_cards", "stacks[sofar].cards"),
    ("headline of selected", _put(_in("week-1", "overview"), ["headlines", 2, "council"], "nr"),
     ITEMS, "cards[overview/week].headlines"),
    ("shown vote", _put(_in("week-1", "decision", 1), ["vote"], None), MISMATCH,
     "cards[decision/week/sr/301/1].vote"),
    ("shown date", _put(_in("week-1", "decision", 1), ["date"], Q3), MISMATCH,
     "cards[decision/week/sr/301/1].date"),
    ("status of shown", _put(_in("week-1", "decision", 1), ["status", "class"], "difference"),
     MISMATCH, "cards[decision/week/sr/301/1].status.class"),
    ("more points before council", _put(_in("week-2", "decision"), ["council"], "nr"),
     "stories_cards", "stacks[week-2].cards"),
    ("final class official", _put(PFIN2, ["items", 0, "councils", "nr", "class"], "agreed"),
     MISMATCH, "items[304/1].councils.nr.class"),
    ("final basis official", _put(PFIN2, ["items", 0, "councils", "nr", "basis"], "official"),
     MISMATCH, "items[304/1].councils.nr.basis"),
    ("final result official", _put(PFIN2, ["items", 0, "result"], "pending"), MISMATCH,
     "items[304/1].result"),
    ("final class null", _put(PFIN2, ["items", 1, "councils", "nr", "class"], "agreed"),
     MISMATCH, "items[303/1].councils.nr.class"),
    ("final class null adopted", _put(PFINS, ["items", 1, "councils", "nr", "class"],
                                      "adopted"), MISMATCH, "items[303/1].councils.nr.class"),
    ("final result with null", _put(PFINS, ["items", 1, "result"], "adopted"), MISMATCH,
     "cards[finals/sofar].items[303/1].result"),
    ("summary with null", _put(PFIN2, ["summary"], {"adopted": 2, "rejected": 0, "pending": 0}),
     MISMATCH, "summary.adopted"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "fn", "code", "where"), PICK_MUTATIONS, ids=[m[0] for m in PICK_MUTATIONS]
)
def test_pick_mutation_turns_red(picks, name, fn, code, where):
    _turns_red(picks, name, fn, code, where)


def test_picks_report_change_turns_red(picks):
    """Bekommt der NR am 9.12. eine Gesamtabstimmung zu 301, ist er der gezeigte Kandidat."""
    rep = json.loads((picks / "nr-5216.json").read_text(encoding="utf-8"))
    vote = next(v for v in rep["votes"] if v["id"] == "6")
    vote["voteType"], vote["meaningYes"] = "overall", ADOPT_BILL
    _write(picks / "nr-5216.json", rep)
    write_derived(picks)
    f = check(picks)
    hits = [x for x in f.errors() if x.code == "stories_cards"]
    assert any("stacks[week-1].cards" in x.where for x in hits), [x.where for x in f.errors()]
    assert any("decision/week/nr/301/1" in str(x.expected) for x in hits)


def test_cards_are_named_in_the_finding(picks):
    """Befunde zu den Karten nennen die Karte: die fehlende und die überzählige (anderer
    gezeigter Kandidat) bzw. die erste Stelle mit anderer Folge."""
    doc = _load(picks)
    _period_card_from_day("week-1", 1, Q3, 0, AGREED_NR)(doc)
    cards = _stack(doc, "sofar")["cards"]
    cards[1], cards[2] = cards[2], cards[1]
    _save(picks, doc)
    got = {
        x.where.split(": ", 1)[1]: (x.expected, x.actual)
        for x in check(picks).errors()
        if x.code == "stories_cards"
    }
    assert got == {
        "stacks[week-1].cards": ('["decision/week/sr/301/1"]', '["decision/week/nr/301/1"]'),
        "stacks[sofar].cards[1]": ("decision/sofar/sr/304/1", "decision/sofar/nr/303/1"),
    }


def test_entries_are_named_in_the_finding(weeks):
    """Befunde zu Listen nennen die Einträge: der fehlende, der doppelte, die erste Stelle."""
    doc = _load(weeks)
    also = _card(doc, "week-1", "alsoDecided", "week")["items"]
    _card(doc, "sofar", "alsoDecided", "sofar")["items"].pop(0)
    also.append(copy.deepcopy(also[1]))
    fin = _card(doc, "week-2", "finals", "week")["items"]
    fin[0], fin[1] = fin[1], fin[0]
    _save(weeks, doc)
    got = {
        x.where.split(": ", 1)[1]: (x.expected, x.actual)
        for x in check(weeks).errors()
        if x.code == "stories_items"
    }
    assert got == {
        "stacks[sofar].cards[alsoDecided/sofar].items": ('["sr/204/0"]', "keine"),
        "stacks[week-1].cards[alsoDecided/week].items": ("keine", '["sr/204/0"]'),
        "stacks[week-2].cards[finals/week].items[0]": ("200/1", "200/2"),
    }


@pytest.mark.parametrize(
    ("change", "code", "where"),
    [
        # Beschluss des SR vom 6.12. zu 200 Entwurf 1 fehlt: Kandidat nur noch nach der
        # Gesamtabstimmung (basis vote, angenommen), Stand der Woche der Beschluss des NR
        (lambda r: r["businesses"]["200"]["drafts"][0]["decisions"].pop(), "stories_mismatch",
         "stacks[week-1].cards[decision/week/sr/200/1].basis"),
        # Schlussabstimmung des SR zu 200 Entwurf 2 fällt weg: nur noch der NR, pending
        (lambda r: r["votes"].pop(6), "stories_mismatch", "items[200/2]"),
        # Schlussabstimmung des SR zu 200 Entwurf 1 abgelehnt statt angenommen
        (lambda r: r["votes"][5]["result"].update(outcome="rejected"), "stories_mismatch",
         "items[200/1].councils.sr.class"),
        # Gegenprobe: ohne Änderung bleibt der neu geschriebene Ordner grün
        (lambda r: None, None, None),
    ],
    ids=["decision", "final vote", "final outcome", "unchanged"],
)  # fmt: skip
def test_weeks_report_change_turns_red(weeks, change, code, where):
    # Die Stories bleiben stehen, nur der Bericht des SR ändert
    rep = json.loads((weeks / "sr-5216.json").read_text(encoding="utf-8"))
    change(rep)
    _write(weeks / "sr-5216.json", rep)
    write_derived(weeks)
    f = check(weeks)
    if code is None:
        assert not f.errors()
        return
    assert code in f.codes("error"), [(x.code, x.where) for x in f.errors()]
    assert any(where in x.where for x in f.errors() if x.code == code), [
        x.where for x in f.errors()
    ]


def _mutate_report(folder: Path, fn) -> Findings:
    rep = json.loads((folder / "sr-5216.json").read_text(encoding="utf-8"))
    fn(rep)
    _write(folder / "sr-5216.json", rep)
    write_derived(folder)
    return check(folder)


def test_report_change_turns_red(export):
    # Beschluss des SR am 30.11. fehlt noch: SR 100 fällt weg (Detail, kein Vorstoss)
    def drop(rep):
        rep["businesses"]["100"]["drafts"][0]["decisions"].pop()

    assert "stories_cards" in _mutate_report(export, drop).codes("error")


def test_motion_meaning_both_turns_red(export):
    # de Ablehnung, fr Annahme: keine eindeutige Bedeutung, 103 kein Kandidat mehr
    def both(rep):
        rep["votes"][4]["meaningYes"]["fr"] = "Proposition (adopter)"

    assert "stories_mismatch" in _mutate_report(export, both).codes("error")


def test_overall_yes_means_reject_by_hand(tmp_path):
    # Wie NR 26.041, Entwurf 1, am 3.12.2026 (Gesamtabstimmung 39162, angenommen, Ja = «Antrag
    # der Mehrheit (Ablehnung der Vorlage)»), aber ohne den amtlichen Beschluss: basis vote,
    # Klasse rejected. Nach der Regel vor dem 14.12.2026 (nur outcome) wäre es adopted.
    reports = _reports()
    reports["nr-5216"]["businesses"]["100"]["drafts"][0]["decisions"] = []
    folder = _folder(tmp_path, reports)
    doc = _load(folder)
    x = _card(doc, D1, "decision", n=2)
    assert (x["council"], x["businessId"], x["draft"]["number"]) == ("nr", 100, 1)
    assert (x["basis"], x["class"], x["yesMeans"], x["nextStep"]) == (
        "vote", "rejected", "reject", None)  # fmt: skip
    assert x["vote"]["result"]["outcome"] == "accepted" and x["vote"]["voteType"] == "overall"
    assert not check(folder).errors()
    # Mutationsprobe: Klasse allein aus outcome muss rot werden
    x["class"] = "adopted"
    _card(doc, D1, "overview")["headlines"][2]["class"] = "adopted"
    _save(folder, doc)
    f = check(folder)
    hits = [e for e in f.errors() if e.code == "stories_mismatch" and ".class" in e.where]
    assert hits and all((e.expected, e.actual) == ("rejected", "adopted") for e in hits), [
        (e.where, e.expected, e.actual) for e in f.errors()
    ]


@pytest.mark.parametrize(
    ("meaning", "expected"),
    [(_t("Antrag (Annahme)"), ("vote", "adopted", "adopt")), (_t("Antrag der Kommission"), None)],
)
def test_sr_overall_without_decision(tmp_path, meaning, expected):
    # SR 100 am 30.11. als Gesamtabstimmung ohne Beschluss: Kandidat nur mit Ja-Bedeutung
    reports = _reports()
    sr = reports["sr-5216"]
    sr["votes"][0]["voteType"] = "overall"
    sr["votes"][0]["meaningYes"] = meaning
    sr["businesses"]["100"]["drafts"][0]["decisions"] = []
    doc = _load(_folder(tmp_path, reports))
    cards = [c for c in _stack(doc, D1)["cards"] if c.get("council") == "sr"]
    also = [x for x in _card(doc, D1, "alsoDecided")["items"] if x["council"] == "sr"]
    also = [x for x in also if x["businessId"] == 100]
    found = [(x["basis"], x["class"], x["yesMeans"]) for x in cards + also]
    assert found == ([] if expected is None else [expected])


# Nachschärfung vom 30.12.2026, nur im Format ab 0.20.0 ----------------------------------------
# Vierte Session: fremde Abstimmung und finals im Tagesstapel. Beginn Montag 7.12., beide Tage
# in Woche 1. Parlamentarische Initiativen mit Entwurf 0 (Initiative) und Entwurf 1 (Erlass).
F1, F2 = "2026-12-07", "2026-12-08"


def _foreign_reports() -> dict[str, dict]:
    yes, ok = (150, 40, 0, 10, "accepted"), (30, 10, 0, 5, "accepted")

    def initiative(*decisions_0):
        return [_draft(0, *decisions_0), _draft(1)]

    def d406():
        return [_draft(1, _dec(F2, "SR", "1101065")), _draft(2, _dec(F2, "SR", "1101065"))]

    nr_votes = [
        # 7.12., 401: Gesamtabstimmung zu Entwurf 1, gilt nach Schritt 2 auch für Entwurf 0
        _vote(1, 401, F1 + "T09:00:00", yes, NR_G, "overall", meaning=ADOPT_BILL),
        # 402: Schlussabstimmung zu Entwurf 1; Entwurf 0 hat am Tag «Folge gegeben» (amtlich)
        _vote(2, 402, F1 + "T09:10:00", yes, NR_G, "final", meaning=ADOPT_BILL),
        # 403: Gesamtabstimmung ohne Entwurf (zwei Entwürfe: kein Entwurf der Abstimmung)
        _vote(3, 403, F1 + "T09:20:00", yes, NR_G, "overall", draft=None, meaning=ADOPT_BILL),
        # 404: Schlussabstimmung zu Entwurf 1 ohne Ja-Bedeutung (Entwurf 1 ist kein Kandidat),
        # danach eine Gesamtabstimmung zu Entwurf 1: letzte Abstimmung des Tages zum Geschäft
        _vote(4, 404, F1 + "T09:30:00", yes, NR_G, "final"),
        _vote(5, 404, F1 + "T09:40:00", yes, NR_G, "overall", meaning=ADOPT_BILL),
        # 8.12., 406 (kein Vorstoss): Schlussabstimmung zu Entwurf 2
        _vote(6, 406, F2 + "T09:00:00", yes, NR_G, "final", draft="2", meaning=ADOPT_BILL),
    ]
    nr_business = {
        "401": _entry(401, [], INITIATIVE, initiative()),
        "402": _entry(402, [], INITIATIVE, initiative(_dec(F1, "NR", "1101044"))),
        "403": _entry(403, [], INITIATIVE, initiative()),
        "404": _entry(404, [], INITIATIVE, initiative()),
        "406": _entry(406, [], drafts=d406()),
    }
    nr = _report("nr", nr_votes, nr_business, [("V", 60), ("S", 50), ("M", 40)], ["S", "V"],
                 200, [F1, F2], 50, None)  # fmt: skip
    sr_votes = [
        # 7.12., 402: Schlussabstimmung zu Entwurf 1, kein Beschluss des SR
        _vote(11, 402, F1 + "T10:00:00", ok, SR_G, "final", meaning=ADOPT_BILL),
        # 8.12., 406: eine Detailabstimmung zu Entwurf 2, beide Entwürfe amtlich «Zustimmung»
        _vote(12, 406, F2 + "T10:00:00", ok, SR_G, draft="2"),
    ]
    sr_business = {
        "402": _entry(402, [], INITIATIVE, initiative(_dec(F1, "NR", "1101044"))),
        "406": _entry(406, [], drafts=d406()),
    }
    sr = _report("sr", sr_votes, sr_business, [("S", 10), ("V", 20)], ["S", "V"], 46,
                 [F1, F2], 30, None)  # fmt: skip
    for report in (nr, sr):
        report["start"], report["end"] = F1, F2
    return {r["id"]: r for r in (nr, sr)}


@pytest.fixture
def foreign(tmp_path: Path) -> Path:
    return _folder(tmp_path, _foreign_reports())


def _entries(card: dict) -> list[tuple]:
    return [(x.get("council"), x["businessId"], x["draft"]["number"]) for x in card["items"]]


def test_foreign_vote_by_hand(foreign):
    """Fremde Abstimmung: Ein Kandidat nach Abstimmung entfällt, wenn seine massgebliche
    Abstimmung einem anderen Entwurf gilt, der am selben Tag im selben Rat Kandidat ist."""
    s = _load(foreign)
    # 7.12., Kandidaten nach Schritt 8 (NR, alles Vorstösse):
    # 401/1 Gesamtabstimmung (vote, adopted, Art motion: 1 + 0,2 + 1 = 2,2); 401/0 dieselbe
    #   Abstimmung, fremd, Entwurf 1 ist Kandidat: entfällt
    # 402/1 Schlussabstimmung (vote, adopted, 4 + 0,2 + 1 = 5,2); 402/0 dieselbe Abstimmung,
    #   fremd, aber amtlich «Folge gegeben» (official): bleibt
    # 403/0 und 403/1: Abstimmung ohne Entwurf, nicht fremd: beide bleiben (je 2,2)
    # 404/1: Schlussabstimmung ohne Ja-Bedeutung, kein Kandidat; 404/0: letzte Abstimmung des
    #   Tages ist die Gesamtabstimmung zu Entwurf 1 (vote, adopted, 1 + 0,4 + 1 = 2,4), fremd,
    #   aber Entwurf 1 ist kein Kandidat: bleibt
    # SR 402/1 Schlussabstimmung (5,2); SR 402/0 fremd, nach Abstimmung: entfällt
    # Kein Hauptentscheid (nur Vorstösse); der NR ist regulär (5 gezählte): ganzer Tag.
    assert _cards(s, F1) == [
        "overview/day",
        "wholeDay/day",
        "finals/day",
        "alsoDecided/day",
        "pattern/sofar",
    ]
    assert _card(s, F1, "overview")["headlines"] == []
    whole = _card(s, F1, "wholeDay")["councils"]
    assert list(whole) == ["nr"] and (whole["nr"]["businessId"], whole["nr"]["votes"]) == (404, 2)
    # finals: 402/0 hat die Art final, seine Abstimmung gilt aber Entwurf 1: kein Eintrag
    fin = _card(s, F1, "finals")
    assert [(x["businessId"], x["draft"]["number"], x["result"], list(x["councils"]))
            for x in fin["items"]] == [(402, 1, "adopted", ["nr", "sr"])]  # fmt: skip
    assert fin["summary"] == {"adopted": 1, "rejected": 0, "pending": 0}
    # übrige in Rangfolge, ohne (402, Entwurf 1) beider Räte (steht in finals)
    also = _card(s, F1, "alsoDecided")
    assert _entries(also) == [
        ("nr", 402, 0), ("nr", 404, 0), ("nr", 401, 1), ("nr", 403, 0), ("nr", 403, 1)]  # fmt: skip
    kept = also["items"][0]
    assert (kept["basis"], kept["class"], kept["yesMeans"]) == ("official", "adopted", "adopt")
    assert kept["vote"] == {"yes": 150, "no": 40, "outcome": "accepted", "against": ["V"]}
    assert [(x["basis"], x["class"]) for x in also["items"][1:]] == [("vote", "adopted")] * 4
    assert not check(foreign).errors(), [x.message for x in check(foreign).errors()]


def test_day_finals_filter_also_by_hand(foreign):
    """finals im Tagesstapel: alsoDecided ohne die Entwürfe aus finals, auch ohne den Kandidaten
    eines Rats, der in councils fehlt; Hauptentscheide und die Zeiträume bleiben ungefiltert."""
    s = _load(foreign)
    # 8.12.: NR 406/2 Schlussabstimmung (vote, adopted, 5,2). SR 406/1 und 406/2 amtlich
    # «Zustimmung» ohne massgebliche Abstimmung (je 2 + 0,2 = 2,2). Hauptentscheide: NR 406/2,
    # SR 406/1 (je Rat und Geschäft nur der erste). Übrig bleibt SR 406/2: Sein Entwurf steht
    # in finals (nur mit dem NR), darum nicht in «Ebenfalls entschieden»; die Karte fehlt.
    assert _cards(s, F2) == [
        "overview/day", "decision/day/nr/406/2", "decision/day/sr/406/1", "finals/day",
        "pattern/sofar"]  # fmt: skip
    fin = _card(s, F2, "finals")
    assert [(x["businessId"], x["draft"]["number"], x["result"], list(x["councils"]))
            for x in fin["items"]] == [(406, 2, "pending", ["nr"])]  # fmt: skip
    # der Hauptentscheid bleibt, wie er ist, auch wenn sein Entwurf in finals steht
    nr406 = _card(s, F2, "decision")
    assert (nr406["basis"], nr406["class"], nr406["effort"]) == ("vote", "adopted", 1)
    assert _card(s, F2, "overview")["headlines"] == [
        {"council": "nr", "businessId": 406, "draft": 2, "class": "adopted"},
        {"council": "sr", "businessId": 406, "draft": 1, "class": "agreed"},
    ]
    # Woche 1 (7. und 8.12.): Hauptentscheide der Tage NR 406/2 (5,2) und SR 406/1 (2,2), je
    # Geschäft einer. Schlussentscheide: 402/1 (beide Räte) vor 406/2 (gleich viele Punkte,
    # Nummer). Übrige in der Ordnung des Zeitraums: NR 402/0 (5,2), NR 404/0 (2,4), dann 2,2:
    # der spätere Tag zuerst (SR 406/1), dann NR 401/1, 403/0, 403/1.
    assert _cards(s, "week-1") == [
        "overview/week", "decision/week/nr/406/2", "finals/week", "alsoDecided/week"]  # fmt: skip
    assert _entries(_card(s, "week-1", "finals", "week")) == [(None, 402, 1), (None, 406, 2)]
    also = _card(s, "week-1", "alsoDecided", "week")
    assert _entries(also) == [
        ("nr", 402, 0), ("nr", 404, 0), ("sr", 406, 1), ("nr", 401, 1), ("nr", 403, 0),
        ("nr", 403, 1)]  # fmt: skip
    # decided ohne die entfallenen (401,0) und SR (402,0); (402,0) bleibt wegen des NR:
    # 1 Karte + 2 Schlussentscheide − 1 doppelt (406,2) + 6 übrige
    assert _card(s, "week-1", "overview", "week")["decided"] == 8
    assert _card(s, "sofar", "overview", "sofar")["decided"] == 8
    assert _entries(_card(s, "sofar", "alsoDecided", "sofar")) == _entries(also)


def test_foreign_vote_not_in_old_format(tmp_path):
    """Format bis 0.19.0: Die Regel «Fremde Abstimmung» gilt nicht, keine Karte finals."""
    s = _load(_folder(tmp_path, _old_format(_foreign_reports())))
    assert _cards(s, F1) == ["overview/day", "wholeDay/day", "alsoDecided/day", "pattern/sofar"]
    # Neun Kandidaten, auch NR 401/0 und SR 402/0 (fremde Abstimmung) und beide zu (402,1).
    # Rangfolge: 5,2 NR 402/0, NR 402/1, SR 402/0, SR 402/1; 2,4 NR 404/0; 2,2 NR 401/0,
    # NR 401/1, NR 403/0, NR 403/1. Davon die ersten acht (max_also), dann NR vor SR
    assert _entries(_card(s, F1, "alsoDecided")) == [
        ("nr", 402, 0), ("nr", 402, 1), ("nr", 404, 0), ("nr", 401, 0), ("nr", 401, 1),
        ("nr", 403, 0), ("sr", 402, 0), ("sr", 402, 1)]  # fmt: skip
    assert "initiativeDecree" not in dump(s)
    assert not check(tmp_path).errors()


def _also_item_like(doc, sid, scope, source: tuple, number: int, council: str | None = None):
    """Eintrag wie ein vorhandener (Rat, Geschäft, Entwurf), mit anderer Nummer des Entwurfs."""
    items = _card(doc, sid, "alsoDecided", scope)["items"]
    src = next(x for x in items if (x["council"], x["businessId"], x["draft"]["number"]) == source)
    item = copy.deepcopy(src)
    item["draft"] = {"number": number, "title": _t(f"Entwurf {number}")}
    if council:
        item["council"] = council
    return item


def _dropped_back_day(doc):
    # NR 401 Entwurf 0 wieder unter «Ebenfalls entschieden» des Tages (fremde Abstimmung)
    _card(doc, F1, "alsoDecided")["items"].append(
        _also_item_like(doc, F1, "day", ("nr", 401, 1), 0)
    )


def _dropped_back_week(doc):
    _card(doc, "week-1", "alsoDecided", "week")["items"].append(
        _also_item_like(doc, "week-1", "week", ("nr", 401, 1), 0)
    )


def _dropped_back_sr(doc):
    # SR 402 Entwurf 0 nach Abstimmung: entfällt, auch wenn der NR denselben Entwurf behält
    _card(doc, F1, "alsoDecided")["items"].append(
        _also_item_like(doc, F1, "day", ("nr", 401, 1), 0, "sr") | {"businessId": 402}
    )


def _remove_entry(sid, scope, key):
    def fn(doc):
        card = _card(doc, sid, "alsoDecided", scope)
        card["items"] = [
            x for x in card["items"]
            if (x["council"], x["businessId"], x["draft"]["number"]) != key
        ]  # fmt: skip

    return fn


def _final_also_in_also(doc):
    # NR 402 Entwurf 1 steht in finals des Tages und zusätzlich unter «Ebenfalls entschieden»
    _card(doc, F1, "alsoDecided")["items"].insert(
        1, _also_item_like(doc, F1, "day", ("nr", 402, 0), 1) | {"basis": "vote"}
    )


def _other_council_in_also(doc):
    # SR 406 Entwurf 2 (übrig, sein Rat fehlt in councils des Eintrags) als eigene Karte
    src = _card(doc, F2, "decision", n=1)
    item = {k: src[k] for k in ("council", "businessId", "number", "title", "draft",
                                "businessType", "initiativeDecree", "basis", "class",
                                "yesMeans")}  # fmt: skip
    item |= {"draft": {"number": 2, "title": _t("Entwurf 2")}, "vote": None}
    cards = _stack(doc, F2)["cards"]
    cards.insert(4, {"type": "alsoDecided", "scope": "day", "items": [item]})


def _finals_after_also(doc):
    cards = _stack(doc, F1)["cards"]
    cards[2], cards[3] = cards[3], cards[2]


def _foreign_final_entry(doc):
    # NR 402 Entwurf 0 (amtlich, Art final, fremde Abstimmung) als Schlussentscheid des Tages
    fin = _card(doc, F1, "finals")
    entry = copy.deepcopy(fin["items"][0])
    entry["draft"] = {"number": 0, "title": _t("Entwurf 0")}
    del entry["councils"]["sr"]
    entry["result"] = "pending"
    fin["items"].append(entry)
    fin["summary"]["pending"] = 1


def _day_final(path, value):
    return _put(lambda doc: _card(doc, F1, "finals"), path, value)


FOREIGN_MUTATIONS = [
    # A: fremde Abstimmung
    ("dropped back in day", _dropped_back_day, ITEMS, f"stacks[{F1}].cards[alsoDecided/day]"),
    ("dropped back in week", _dropped_back_week, ITEMS, "cards[alsoDecided/week].items"),
    ("dropped back other council", _dropped_back_sr, ITEMS, "cards[alsoDecided/day].items"),
    ("official dropped", _remove_entry(F1, "day", ("nr", 402, 0)), ITEMS,
     "cards[alsoDecided/day].items"),
    ("other draft no candidate dropped", _remove_entry(F1, "day", ("nr", 404, 0)), ITEMS,
     "cards[alsoDecided/day].items"),
    ("vote without draft dropped", _remove_entry("week-1", "week", ("nr", 403, 0)), ITEMS,
     "cards[alsoDecided/week].items"),
    ("decided with dropped", _put(_in("week-1", "overview"), ["decided"], 10), MISMATCH,
     "cards[overview/week].decided"),
    # B: finals im Tagesstapel
    ("day finals missing", lambda doc: _drop_card(F1, "finals")(doc), "stories_cards",
     f"stacks[{F1}].cards"),
    ("day finals after also", _finals_after_also, "stories_cards", f"stacks[{F1}].cards[2]"),
    ("day final also in also", _final_also_in_also, ITEMS, "cards[alsoDecided/day].items"),
    ("day final of other council in also", _other_council_in_also, "stories_cards",
     f"stacks[{F2}].cards"),
    ("day final result", _day_final(["items", 0, "result"], "pending"), MISMATCH,
     "cards[finals/day].items[402/1].result"),
    ("day final class", _day_final(["items", 0, "councils", "sr", "class"], "agreed"), MISMATCH,
     "cards[finals/day].items[402/1].councils.sr.class"),
    ("day final vote", _day_final(["items", 0, "councils", "nr", "vote", "yes"], 151), MISMATCH,
     "items[402/1].councils.nr.vote.yes"),
    ("day final date", _day_final(["items", 0, "councils", "nr", "date"], F2), MISMATCH,
     "items[402/1].councils.nr.date"),
    ("day final council missing", _drop(lambda doc: _card(doc, F1, "finals"),
                                        ["items", 0, "councils", "sr"]), MISMATCH,
     "items[402/1].councils.sr"),
    ("day final summary", _day_final(["summary"], {"adopted": 0, "rejected": 0, "pending": 1}),
     MISMATCH, "cards[finals/day].summary"),
    ("day final scope", _day_final(["scope"], "week"), "stories_cards", f"stacks[{F1}].cards"),
    ("day final foreign entry", _foreign_final_entry, ITEMS, "cards[finals/day].items"),
    ("day final decree", _day_final(["items", 0, "initiativeDecree"], True), MISMATCH,
     "items[402/1].initiativeDecree"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "fn", "code", "where"), FOREIGN_MUTATIONS, ids=[m[0] for m in FOREIGN_MUTATIONS]
)
def test_foreign_mutation_turns_red(foreign, name, fn, code, where):
    _turns_red(foreign, name, fn, code, where)


def test_foreign_entries_are_named(foreign):
    """Der wieder eingesetzte Kandidat und der fehlende stehen in der Meldung."""
    doc = _load(foreign)
    _dropped_back_day(doc)
    _remove_entry("week-1", "week", ("nr", 402, 0))(doc)
    _save(foreign, doc)
    got = {
        x.where.split(": ", 1)[1]: (x.expected, x.actual)
        for x in check(foreign).errors()
        if x.code == "stories_items"
    }
    assert got == {
        f"stacks[{F1}].cards[alsoDecided/day].items": ("keine", '["nr/401/0"]'),
        "stacks[week-1].cards[alsoDecided/week].items": ('["nr/402/0"]', "keine"),
    }


def test_foreign_report_change_turns_red(foreign):
    """Bekommt NR 401 Entwurf 0 am Tag einen amtlichen Beschluss, bleibt er Kandidat."""
    rep = json.loads((foreign / "nr-5216.json").read_text(encoding="utf-8"))
    rep["businesses"]["401"]["drafts"][0]["decisions"].append(_dec(F1, "NR", "1101044"))
    _write(foreign / "nr-5216.json", rep)
    write_derived(foreign)
    hits = [x for x in check(foreign).errors() if x.code == "stories_items"]
    assert any('"nr/401/0"' in str(x.expected) for x in hits), [x.where for x in hits]


# initiativeDecree (methode.md «Beschluss zu einer Volksinitiative») ---------------------------

DECREE_DE = "Bundesbeschluss über die Volksinitiative «Für mehr Versuche»"
COUNTER_DE = "Bundesbeschluss über den Gegenentwurf zur Volksinitiative «Für mehr Versuche»"
# nur fr passt (doppeltes Leerzeichen, typografischer Apostroph), it ist kein Text
ONLY_FR = {
    "de": "Entwurf 1",
    "fr": "Arrêté fédéral  relatif à l’initiative populaire «Pour plus d’essais»",
    "it": None,
}
# nur it passt (Grossbuchstaben, gerader Apostroph, Leerraum am Rand), de fehlt
ONLY_IT = {"fr": "", "it": " DECRETO FEDERALE concernente l'iniziativa popolare «Per le prove»"}


def test_initiative_decree_by_hand():
    sr = story_rules(load_rules())
    assert len(sr.decree_patterns) == 3
    hit = lambda title, motion=False: initiative_decree({"title": title}, motion, sr)  # noqa: E731
    # Formen aus den Titeln der Legislatur 52 (methode.md)
    for de in (
        "Bundesbeschluss über die Volksinitiative «x»",
        "Bundesbeschluss über die Eidgenössische Volksinitiative «x»",
        "Bundesbeschluss zur Volksinitiative «x»",
        "Botschaft zur Volksinitiative «x»",
    ):
        assert hit({"de": de}) is True, de
    for fr in (
        "Arrêté fédéral relatif à l’initiative populaire «x»",
        "Arrêté fédéral concernant l'initiative populaire «x»",
        "Arrêté fédéral sur l’initiative populaire «x»",
        "Message relatif à l’initiative populaire «x»",
    ):
        assert hit({"fr": fr}) is True, fr
    for it in (
        "Decreto federale concernente l’iniziativa popolare «x»",
        "Decreto federale sull’iniziativa popolare federale «x»",
        "Messaggio concernente l'iniziativa popolare «x»",
    ):
        assert hit({"it": it}) is True, it
    # absichtlich kein Treffer: Gegenentwürfe, Gesetze, Entwurf 0 mit dem Titel des Geschäfts,
    # neue Schreibweise
    for de in (
        COUNTER_DE,
        "Bundesbeschluss über die Versuche (direkter Gegenentwurf zur Volksinitiative «x»)",
        "Kernenergiegesetz (KEG) (Indirekter Gegenvorschlag zur eidgenössischen. "
        "Volksinitiative «x»)",
        "«Für mehr Versuche». Volksinitiative",
        "Bundesbeschluss betreffend die Volksinitiative «x»",
        # Treffer nur am Anfang, nicht weiter hinten
        "Entwurf zum Bundesbeschluss über die Volksinitiative «x»",
    ):
        assert hit({"de": de, "fr": de, "it": de}) is False, de
    # ein Treffer in einer Sprache genügt; Vergleichsform: Leerraumfolgen, Rand, Gross/klein
    assert hit(ONLY_FR) is True and hit(ONLY_IT) is True
    assert hit({"de": "  BUNDESBESCHLUSS\u00a0 über die\nVolksinitiative «x»"}) is True
    # jedes Muster an jeder Sprache: die deutsche Form im französischen Feld zählt
    assert hit({"de": None, "fr": DECREE_DE}) is True
    # Vorstoss: immer false, auch mit passendem Titel
    assert hit(_t(DECREE_DE), motion=True) is False
    # Sprache zählt nicht: title fehlt oder kein Objekt, Sprache fehlt, Wert kein Text
    assert initiative_decree({}, False, sr) is False
    for title in (None, DECREE_DE, [DECREE_DE], {}, {"de": None}, {"de": 1}, {"en": DECREE_DE}):
        assert hit(title) is False, title
    # leere Liste: nie ein Treffer; Format bis 0.19.0: kein Feld
    assert (
        initiative_decree(
            {"title": _t(DECREE_DE)}, False, dataclasses.replace(sr, decree_patterns=[])
        )
        is False
    )
    old = dataclasses.replace(sr, decree_patterns=None)
    assert initiative_decree({"title": _t(DECREE_DE)}, False, old) is None
    # Gross/klein egal auch im Muster (re.IGNORECASE), Treffer nur am Anfang (re.match)
    own = dataclasses.replace(sr, decree_patterns=[re.compile("Beschluss ZUR", re.IGNORECASE)])
    assert initiative_decree({"title": {"de": "beschluss zur Sache"}}, False, own) is True
    assert initiative_decree({"title": {"de": "Bundesbeschluss zur Sache"}}, False, own) is False


def _decree_reports() -> dict[str, dict]:
    """Session _reports mit Titeln der Entwürfe für initiativeDecree."""
    reports = _reports()
    nr, sr = reports["nr-5216"]["businesses"], reports["sr-5216"]["businesses"]
    nr["101"]["drafts"][0]["title"] = dict(ONLY_FR)  # Treffer in nur einer Sprache
    # Titel nur im Bericht des NR: Der SR führt denselben Entwurf mit «Entwurf 1»
    nr["100"]["drafts"][0]["title"] = _t(DECREE_DE)
    nr["100"]["drafts"][1]["title"] = _t(COUNTER_DE)  # Gegenentwurf
    sr["103"]["drafts"][0]["title"] = _t(DECREE_DE)  # Vorstoss mit passendem Titel
    sr["104"]["drafts"][0]["title"] = dict(ONLY_IT)
    return reports


def _decrees(doc: dict, sid: str) -> dict[str, bool]:
    """Karte oder Eintrag -> initiativeDecree, für jeden Entscheid eines Stapels."""
    out = {}
    for card in _stack(doc, sid)["cards"]:
        if card["type"] == "decision":
            out[_label(card)] = card["initiativeDecree"]
        for x in card.get("items") or []:
            name = "/".join(str(p) for p in (card["type"], x.get("council"), x["businessId"],
                                             x["draft"]["number"]) if p is not None)  # fmt: skip
            out[name] = x["initiativeDecree"]
    return out


def test_initiative_decree_in_cards_by_hand(tmp_path):
    folder = _folder(tmp_path, _decree_reports())
    s = _load(folder)
    # 30.11.: NR 101/1 (Treffer nur fr) als Karte und in finals; NR 100/1 mit dem Titel aus
    # dem Bericht des NR, SR 100/1 mit dem aus dem Bericht des SR (kein Treffer); NR 100/2
    # Gegenentwurf und SR 103 (Vorstoss mit passendem Titel) false
    assert _decrees(s, D1) == {
        "decision/day/nr/101/1": True,
        "decision/day/sr/100/1": False,
        "decision/day/nr/100/1": True,
        "finals/101/1": True,
        "alsoDecided/nr/100/2": False,
        "alsoDecided/sr/103/0": False,
    }
    assert _decrees(s, D3) == {"decision/day/sr/104/1": True}  # Treffer nur it
    # Woche und Session: Werte des gezeigten Kandidaten aus dem Bericht seines Rats
    week = {
        "decision/week/nr/101/1": True,
        "decision/week/nr/100/1": True,
        "decision/week/sr/104/1": True,
        "finals/101/1": True,
        "alsoDecided/sr/103/0": False,
        "alsoDecided/nr/100/2": False,
    }
    assert _decrees(s, "week-1") == week
    assert _decrees(s, "sofar") == {k.replace("/week/", "/sofar/"): v for k, v in week.items()}
    # der Titel des Entwurfs steht unverändert in der Karte, die Muster nie in der Datei
    assert _card(s, D1, "decision")["draft"]["title"] == ONLY_FR
    assert "initiative_decree" not in dump(s) and "initiativeDecreePatterns" not in dump(s)
    assert not check(folder).errors(), [x.message for x in check(folder).errors()]


def test_initiative_decree_in_finals_from_nr_else_sr(tmp_path):
    """finals: Angaben aus dem Bericht des NR, wenn der NR einen Kandidaten hat, sonst SR."""
    reports = _weeks_reports()
    # nur der Bericht des SR führt die passenden Titel; die Schlussabstimmung des NR zu
    # Entwurf 2 (Abstimmung 7) fällt weg
    for draft in reports["sr-5216"]["businesses"]["200"]["drafts"]:
        draft["title"] = _t(DECREE_DE)
    nr = reports["nr-5216"]
    nr["votes"] = [v for v in nr["votes"] if v["id"] != "7"]
    folder = _folder(tmp_path, reports)
    s = _load(folder)
    fin = _card(s, W3, "finals")
    # 200/1: NR und SR, Titel und initiativeDecree aus dem Bericht des NR (kein Treffer);
    # 200/2: nur der SR, aus dessen Bericht (Treffer)
    assert [(x["businessId"], x["draft"]["number"], list(x["councils"]), x["initiativeDecree"],
             x["draft"]["title"]["de"]) for x in fin["items"]] == [
        (200, 1, ["nr", "sr"], False, "Entwurf 1"),
        (200, 2, ["sr"], True, DECREE_DE),
        (201, 1, ["nr"], False, "Entwurf 1"),
    ]  # fmt: skip
    # die Karten decision desselben Tages tragen je den Wert aus dem Bericht ihres Rats
    assert _decrees(s, W3)["decision/day/nr/200/1"] is False
    assert _decrees(s, W3)["decision/day/sr/200/1"] is True
    assert not check(folder).errors()
    # Mutationsprobe: Wert aus dem Bericht des anderen Rats
    for n, value in ((0, True), (1, False)):
        doc = copy.deepcopy(s)
        _card(doc, W3, "finals")["items"][n]["initiativeDecree"] = value
        _save(folder, doc)
        hits = [x for x in check(folder).errors() if x.code == "stories_mismatch"]
        assert [(x.expected, x.actual) for x in hits] == [(not value, value)], n
        assert hits[0].where.endswith(f"cards[finals/day].items[200/{n + 1}].initiativeDecree")


def _decree_at(sid, scope, kind, n=0, item=None):
    def get(doc):
        card = _card(doc, sid, kind, scope, n)
        return card if item is None else card["items"][item]

    return get


def _flip(get):
    def fn(doc):
        node = get(doc)
        node["initiativeDecree"] = not node["initiativeDecree"]

    return fn


def _decree_last(doc):
    card = _card(doc, D1, "decision")
    card["initiativeDecree"] = card.pop("initiativeDecree")


def _decree_as_number(doc):
    _card(doc, D1, "decision")["initiativeDecree"] = 1


DECREE_MUTATIONS = [
    ("day decision true", _flip(_decree_at(D1, "day", "decision")), MISMATCH,
     "cards[decision/day/nr/101/1].initiativeDecree"),
    ("day decision false", _flip(_decree_at(D1, "day", "decision", 1)), MISMATCH,
     "cards[decision/day/sr/100/1].initiativeDecree"),
    ("day final", _flip(_decree_at(D1, "day", "finals", item=0)), MISMATCH,
     "cards[finals/day].items[101/1].initiativeDecree"),
    ("day also counter proposal", _flip(_decree_at(D1, "day", "alsoDecided", item=0)), MISMATCH,
     "items[nr/100/2].initiativeDecree"),
    ("day also motion", _flip(_decree_at(D1, "day", "alsoDecided", item=1)), MISMATCH,
     "items[sr/103/0].initiativeDecree"),
    ("only it", _flip(_decree_at(D3, "day", "decision")), MISMATCH,
     "cards[decision/day/sr/104/1].initiativeDecree"),
    ("week decision", _flip(_decree_at("week-1", "week", "decision", 1)), MISMATCH,
     "cards[decision/week/nr/100/1].initiativeDecree"),
    ("week final", _flip(_decree_at("week-1", "week", "finals", item=0)), MISMATCH,
     "cards[finals/week].items[101/1].initiativeDecree"),
    ("week also", _flip(_decree_at("week-1", "week", "alsoDecided", item=0)), MISMATCH,
     "cards[alsoDecided/week].items[sr/103/0].initiativeDecree"),
    ("session decision", _flip(_decree_at("sofar", "sofar", "decision", 2)), MISMATCH,
     "cards[decision/sofar/sr/104/1].initiativeDecree"),
    ("session final", _flip(_decree_at("sofar", "sofar", "finals", item=0)), MISMATCH,
     "cards[finals/sofar].items[101/1].initiativeDecree"),
    ("session also", _flip(_decree_at("sofar", "sofar", "alsoDecided", item=1)), MISMATCH,
     "cards[alsoDecided/sofar].items[nr/100/2].initiativeDecree"),
    ("missing in day decision", _drop(_decree_at(D1, "day", "decision"), ["initiativeDecree"]),
     MISMATCH, "cards[decision/day/nr/101/1].initiativeDecree"),
    ("missing in day also", _drop(_decree_at(D1, "day", "alsoDecided", item=0),
                                  ["initiativeDecree"]), MISMATCH,
     "items[nr/100/2].initiativeDecree"),
    ("number instead of boolean", _decree_as_number, MISMATCH,
     "cards[decision/day/nr/101/1].initiativeDecree"),
    ("after businessType", _decree_last, "stories_order", "cards[decision/day/nr/101/1]"),
]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "fn", "code", "where"), DECREE_MUTATIONS, ids=[m[0] for m in DECREE_MUTATIONS]
)
def test_initiative_decree_mutation_turns_red(tmp_path, name, fn, code, where):
    _turns_red(_folder(tmp_path, _decree_reports()), name, fn, code, where)


def test_initiative_decree_report_change_turns_red(tmp_path):
    """Ändert der Titel des Entwurfs im Bericht, kippt der erwartete Wert."""
    folder = _folder(tmp_path, _decree_reports())
    rep = json.loads((folder / "nr-5216.json").read_text(encoding="utf-8"))
    rep["businesses"]["100"]["drafts"][1]["title"]["it"] = (
        "Decreto federale sull’iniziativa popolare federale «Per le prove»"
    )
    _write(folder / "nr-5216.json", rep)
    write_derived(folder)
    hits = [x for x in check(folder).errors() if x.where.endswith(".initiativeDecree")]
    # Tag, Woche und Session: je der Eintrag NR 100 Entwurf 2 (der Titel selbst weicht auch ab)
    assert {x.code for x in hits} == {"stories_mismatch"} and len(hits) == 3
    assert all((x.expected, x.actual) == (True, False) for x in hits)


def test_initiative_decree_not_in_old_format(export_old):
    """Format bis 0.19.0: kein Feld, in keiner Karte; die Muster werden nicht gelesen."""
    doc = _load(export_old)
    assert "initiativeDecree" not in dump(doc)
    _card(doc, D1, "decision")["initiativeDecree"] = False
    _save(export_old, doc)
    hits = [x for x in check(export_old).errors() if x.code == "stories_mismatch"]
    assert [(x.expected, x.actual) for x in hits] == [("fehlt", False)]
    assert hits[0].where.endswith("cards[decision/day/nr/101/1].initiativeDecree")


def test_old_format_ignores_decree_patterns(tmp_path):
    for n, value in enumerate(("(", None, ["("])):
        reports = _old_format(_decree_reports(), initiative_decree_patterns=value)
        folder = _folder(tmp_path / str(n), reports)
        assert "initiativeDecree" not in dump(_load(folder))
        assert not check(folder).errors()
    # ganz ohne den Schlüssel (Regeln bis 0.19.0 kennen ihn nicht)
    block = {k: v for k, v in _old_block().items() if k != "initiative_decree_patterns"}
    folder = _folder(tmp_path / "ohne", _with_rules(_decree_reports(), block, OLD_VERSION))
    assert not check(folder).errors()


def _block(**over) -> dict:
    return {**RULES["stories"], **over}


def test_decree_patterns_from_report_rules_by_hand(tmp_path):
    """Die Muster kommen aus den Regeln der Berichte: leere Liste = nie ein Treffer."""
    empty = _with_rules(_decree_reports(), _block(initiative_decree_patterns=[]), RULES["version"])
    folder = _folder(tmp_path / "leer", empty)
    assert set(_decrees(_load(folder), "sofar").values()) == {False}
    assert not check(folder).errors()
    # eigenes Muster: nur «Entwurf 1» am Anfang (SR 100/1), der Vorstoss bleibt false
    own = _with_rules(_decree_reports(), _block(initiative_decree_patterns=["entwurf [12]$"]),
                      RULES["version"])  # fmt: skip
    folder = _folder(tmp_path / "eigen", own)
    assert _decrees(_load(folder), D1) == {
        "decision/day/nr/101/1": True,  # de «Entwurf 1»
        "decision/day/sr/100/1": True,
        "decision/day/nr/100/1": False,
        "finals/101/1": True,
        "alsoDecided/nr/100/2": False,
        "alsoDecided/sr/103/0": False,
    }
    assert not check(folder).errors()


@pytest.mark.parametrize(
    ("change", "text"),
    [
        (lambda b: b.pop("initiative_decree_patterns"), "ohne initiative_decree_patterns"),
        (lambda b: b.update(initiative_decree_patterns=None), "keine Liste"),
        (lambda b: b.update(initiative_decree_patterns="volksinitiative"), "keine Liste"),
        (lambda b: b.update(initiative_decree_patterns=["(volksinitiative"]),
         "initiative_decree_patterns[0] ist kein gültiger regulärer Ausdruck"),
        (lambda b: b.update(initiative_decree_patterns=["volksinitiative", 5]),
         "initiative_decree_patterns[1] ist kein gültiger regulärer Ausdruck"),
    ],
    ids=["missing", "null", "text", "invalid", "number"],
)  # fmt: skip
def test_block_without_decree_patterns_stops_combine(tmp_path, change, text):
    """Block mit max_week_decisions ohne gültige Liste initiative_decree_patterns (auch ein
    Stand der Regeln 0.20.0 vor der Nachschärfung): combine bricht ab, eine Datei ist ein
    Fehler; es gibt keinen Rückfall auf «kein Treffer»."""
    folder = _folder(tmp_path, _reports())
    block = _block()
    change(block)
    for rid, rep in _with_rules(_reports(), block, RULES["version"]).items():
        _write(folder / f"{rid}.json", rep)
    hits = [e for e in check(folder).errors() if e.code == "stories_input"]
    assert len(hits) == 1 and text in str(hits[0].actual), [str(e.actual) for e in hits]
    assert hits[0].expected == "keine Datei"
    with pytest.raises(ValueError, match="initiative_decree_patterns"):
        story_rules(_rules_with(block))


def _rules_with(block: dict):
    """Regeln aus config/rules.yaml mit einem anderen Block stories."""
    rules = load_rules()
    return dataclasses.replace(rules, raw={**rules.raw, "stories": block})


def test_format(export):
    text = (export / NAME).read_text(encoding="utf-8")
    (export / NAME).write_text(text + "\n", encoding="utf-8")
    assert "stories_format" in check(export).codes("error")


def test_missing_and_orphan(export):
    (export / NAME).unlink()
    (export / "stories-9999.json").write_text(dump({"id": "stories-9999"}), encoding="utf-8")
    codes = check(export).codes("error")
    assert {"combined_missing", "combined_orphan"} <= codes


def test_no_file_without_sitting_days(tmp_path):
    reports = _reports()
    del reports["sr-5216"]["sittingDays"]
    folder = _folder(tmp_path, reports)
    assert not (folder / NAME).exists()
    assert not check(folder).errors()
    # Datei trotzdem da: combine hätte keine geschrieben
    _write_stories_from(folder, _reports())
    assert "combined_orphan" in check(folder).codes("error")


def _write_stories_from(folder: Path, reports: dict) -> None:
    other = folder / "other"
    other.mkdir()
    for rid, rep in reports.items():
        _write(other / f"{rid}.json", rep)
    for name, doc in expected_stories_files(other, _by_path(other)).items():
        (folder / name).write_text(dump(_materialize(doc)), encoding="utf-8")


def test_vote_outside_sitting_days(export):
    rep = json.loads((export / "nr-5216.json").read_text(encoding="utf-8"))
    rep["votes"][0]["start"] = "2026-12-03T09:00:00"
    _write(export / "nr-5216.json", rep)
    assert "stories_input" in check(export).codes("error")


def test_schema_stories(export):
    doc = _load(export)
    f = Findings()
    check_export_schema({}, {}, {}, RULES["version"], f, combined=[(NAME, doc, True)])
    assert not f.items, [(x.code, x.where) for x in f.items]
    _card(doc, D1, "overview")["extra"] = 1
    f = Findings()
    check_export_schema({}, {}, {}, RULES["version"], f, combined=[(NAME, doc, True)])
    assert "schema_unknown_key" in f.codes("error")
