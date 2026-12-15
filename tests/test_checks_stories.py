"""Session-Stories stories-<sessionId>.json (checks/stories.py), Regeln ab 0.15.0.

Synthetische Berichte beider Räte. Die erwarteten Werte stehen von Hand nach docs/methode.md,
Unterabschnitte «Entwürfe und Ratsbeschlüsse» und «Session-Stories», nicht aus dem Code. Jeder
Befundcode hat eine Mutationsprobe.
"""

from __future__ import annotations

import json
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
        "maxDecisions": st["max_decisions"], "maxAlso": st["max_also"],
        "maxSessionDecisions": st["max_session_decisions"], "kindWeights": st["kind_weights"],
        "effortWeight": st["effort_weight"], "effortCap": st["effort_cap"],
        "contestedWeight": st["contested_weight"],
    }  # fmt: skip
    assert list(s["rules"]["kindWeights"]) == ["final", "overall", "other", "motion"]
    assert s["sittingDays"] == [D1, D2, D3, D4]
    # Fraktionsfolge: displayOrder, M ausserhalb dahinter; other = total − Fraktionssitze
    nr = s["councils"]["nr"]["seats"]
    assert [g["code"] for g in nr["groups"]] == ["S", "V", "M"] and nr["other"] == 50
    assert s["councils"]["sr"]["seats"]["other"] == 16
    assert [st["id"] for st in s["stacks"]] == [D4, D3, D2, D1, "sofar"]


def test_rules_used_by_hand():
    # Die Handrechnung unten setzt diese Werte voraus
    st = RULES["stories"]
    assert st["kind_weights"] == {"final": 4, "overall": 3, "other": 2, "motion": 1}
    assert (st["effort_weight"], st["effort_cap"], st["contested_weight"]) == (0.2, 10, 1)
    assert (st["max_decisions"], st["max_also"], st["quiet_below"]) == (3, 8, 5)


def test_day_with_decisions_by_hand(export):
    s = _load(export)
    # Punkte 30.11. (exakt): NR 101/1 final, 4 Abst., dagegen: 4 + 0,8 + 1 = 5,8
    # NR 100/1 overall, 3 Abst., dagegen: 3 + 0,6 + 1 = 4,6; SR 103/0 Vorstoss: 1 + 0,8 + 1 = 2,8
    # NR 100/2 ohne Abstimmung des Entwurfs: other 2 + 0,6 = 2,6; SR 100/1 other 2 + 0,2 = 2,2
    # Hauptentscheide: NR 101, dann Rat wechselt ab: SR 100, dann NR 100/1
    assert _cards(s, D1) == [
        "overview/day",
        "decision/day/nr/101/1",
        "decision/day/sr/100/1",
        "decision/day/nr/100/1",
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
    assert list(d101)[8:12] == ["basis", "class", "yesMeans", "nextStep"]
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
        "basis": "official", "class": "adopted", "yesMeans": None, "vote": None,
    }  # fmt: skip
    # Vorstoss ohne Beschluss: Ja heisst Ablehnung, angenommen: abgelehnt
    assert (also[1]["basis"], also[1]["class"], also[1]["yesMeans"]) == (
        "vote", "rejected", "reject")  # fmt: skip
    assert also[1]["vote"] == {"yes": 25, "no": 15, "outcome": "accepted", "against": ["V"]}
    # 105: Annahme mit Änderung steht in keiner Liste, kein Kandidat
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


def test_sofar_by_hand(export):
    s = _load(export)
    assert _cards(s, "sofar") == ["overview/sofar", "sessionDecisions/sofar", "pattern/sofar"]
    ov = _card(s, "sofar", "overview", "sofar")
    assert ov["sittingDay"] == 4 and "headlines" not in ov
    items = _card(s, "sofar", "sessionDecisions", "sofar")["items"]
    # (100, Stelle 0) zweimal: NR 4,6 vor SR 2,2; dann nach Punkten
    assert [(x["council"], x["date"], x["businessId"]) for x in items] == [
        ("nr", D1, 101), ("nr", D1, 100), ("sr", D3, 104)]  # fmt: skip
    assert list(items[0])[:3] == ["council", "date", "businessId"]
    assert [x["status"] for x in items] == [
        None,
        {"class": "difference", "council": "nr", "date": D1},
        {"class": "adopted", "council": "sr", "date": D3},
    ]
    top = _card(s, "sofar", "pattern", "sofar")["councils"]["nr"]["top"]
    assert (top["count"], top["share"]) == (8, round_half_up(8, 12, 4))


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
    ("headline order", _swap_headlines, "stories_mismatch"),
    ("decision order", _swap_decisions, "stories_cards"),
    ("also order", _swap_also, "stories_mismatch"),
    ("also class", _also_class, "stories_mismatch"),
    ("whole votes", _set_whole_votes, "stories_mismatch"),
    ("closest", _set_closest, "stories_mismatch"),
    ("groupSumsMatch", _set_group_sums, "stories_mismatch"),
    ("status", _status, "stories_mismatch"),
    ("session order", _session_order, "stories_mismatch"),
    ("week", _set_week, "stories_mismatch"),
    ("share", _set_share, "stories_mismatch"),
    ("minDayCards", _old_rules, "stories_mismatch"),
    ("whole missing", _drop_whole, "stories_cards"),
    ("stacks", _swap_stacks, "stories_stacks"),
    ("key order", _swap_keys, "stories_order"),
    ("meaningNo", _meaning, "stories_forbidden"),
]


@pytest.mark.parametrize(("name", "fn", "code"), MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_mutation_turns_red(export, name, fn, code):
    doc = _load(export)
    fn(doc)
    _save(export, doc)
    f = check(export)
    assert code in f.codes("error"), (name, [(x.code, x.message) for x in f.items])
    assert all(x.expected is not None and x.actual is not None for x in f.errors())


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
