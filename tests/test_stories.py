"""Session-Stories (monitor combine, export/stories.py, methode.md «Session-Stories»).

Seit Regeln 0.15.0: amtliche Entscheide pro Entwurf statt Themenfelder. Seit Regeln 0.20.0:
Stapel pro Woche und Session mit Hauptentscheiden, Schlussentscheiden und allen übrigen."""

import copy
import json

from pipeline.config import load_rules
from pipeline.export.combine import combine, write_combined
from pipeline.export.stories import combine_stories

TITLE = {"de": "Wintersession 2026", "fr": "Session d'hiver 2026", "it": "Sessione invernale 2026"}
FIELDS = [
    {"id": "social", "label": {"de": "Sozialstaat"}},
    {"id": "health", "label": {"de": "Gesundheit"}},
    {"id": "finance", "label": {"de": "Finanzen"}},
]
# Reihenfolge im Bericht absichtlich nicht die Anzeigefolge
GROUPS = {"nr": [("S", 40), ("G", 20), ("V", 60)], "sr": [("S", 8), ("M-E", 15), ("V", 7)]}
SEATS = {"nr": 200, "sr": 46}
DISPLAY = ["G", "S", "GL", "M-E", "RL", "V"]
BRG = "GESCHAEFTDESBUNDESRA"
# Schlüssel der Beschlüsse (config/rules.yaml stories.decision_classes)
ADOPT, AGREE, DIFF, REJECT, DEBATE, MOTION_ADOPT = (
    "1101029", "1101065", "1101013", "1101007", "1101022", "1101015",
)  # fmt: skip


# Ja-Bedeutung einer Gesamt- oder Schlussabstimmung ohne Angabe im Test: Annahme des Entwurfs
WHOLE_YES = {"de": "Annahme der Vorlage", "fr": "Adopter le projet"}


def _dec(date, council, key):
    return {"date": date, "council": council, "key": key, "name": {"de": key, "fr": key,
            "it": key}}  # fmt: skip


def _draft(number, *decisions, first="NR"):
    return {
        "number": number,
        "title": {"de": f"Entwurf {number}", "fr": None, "it": None},
        "firstCouncil": first,
        "decisions": list(decisions),
    }


def _vote(vid, bid, start, yes, no, *, council="nr", vote_type="detail", filtered=False,
          groups=None, pattern=0, draft="1", meaning=None):  # fmt: skip
    """groups: Code -> (Ja, Nein); Position aus der Mehrheit der Stimmen."""
    codes = [g for g, _ in GROUPS[council]]
    groups = groups or {codes[0]: (yes, 0), codes[-1]: (0, no)}
    outcome = "accepted" if yes > no else "rejected"
    win = "yes" if yes > no else "no"
    gs = []
    for code in codes:
        y, n = groups.get(code, (0, 0))
        pos = "yes" if y > n else "no" if n > y else "split"
        gs.append(
            {
                "group": code,
                "yes": y,
                "no": n,
                "abstain": 0,
                "absent": 0,
                "position": pos,
                "inMajority": pos == win,
            }  # fmt: skip
        )
    return {
        "id": str(vid),
        "businessId": bid,
        "subject": {"de": f"Antrag {vid}"},
        "start": start,
        "voteType": vote_type,
        "result": {
            "yes": yes,
            "no": no,
            "abstain": 0,
            "absent": 0,
            "president": 1,
            "outcome": outcome,
            "qualifiedMajority": False,
        },  # fmt: skip
        "groups": gs,
        "filtered": filtered,
        "pattern": None if filtered else pattern,
        "draft": None if draft is None else {"number": draft, "title": {"de": "Erlass"}},
        "meaningYes": meaning
        or (WHOLE_YES if vote_type in ("overall", "final") else {"de": "Antrag einer Kommission"}),
        "meaningNo": {"de": "Antrag einer Minderheit"},
    }


def _report(council, votes, days, fields_by_business, *, patterns=None, min_votes=30,
            drafts=None, types=None):  # fmt: skip
    """drafts: Geschäft -> Entwürfe (Bericht businesses[<id>].drafts), Standard ein Entwurf 1
    ohne Beschluss; types: Geschäft -> type.code (Standard Geschäft des Bundesrats)."""
    drafts = drafts or {}
    types = types or {}
    return {
        "id": f"{council}-5216",
        "kind": "session",
        "council": council.upper(),
        "title": TITLE,
        "legislature": 52,
        "sessionType": "1861001",
        "start": "2026-11-30",
        "end": "2026-12-18",
        "status": "provisional",
        "sittingDays": days,
        "source": {
            "name": "Parlamentsdienste",
            "downloadedAt": "2026-12-12T12:00:00+00:00",
            "rulesVersion": "0.13.0",
        },  # fmt: skip
        "groups": [
            {"code": c, "abbr": {"de": c}, "name": {"de": c}, "seats": s}
            for c, s in GROUPS[council]
        ],
        "displayOrder": DISPLAY,
        "excludedGroups": [],
        "councilSeats": {"total": SEATS[council]},
        "votes": votes,
        "businesses": {
            str(b): {
                "id": b,
                "number": f"26.{b:03d}",
                "title": {"de": f"Geschäft {b}"},
                "type": {"code": types.get(b, BRG), "label": {"de": types.get(b, BRG)}},
                "topicFields": f,
                "drafts": drafts.get(b, [_draft(1)]),
            }  # fmt: skip
            for b, f in fields_by_business.items()
        },
        "topicFields": {"version": "0.2.0", "fields": FIELDS},
        "minVotes": min_votes,
        "patterns": patterns or {"items": []},
        "totals": {"votes": len(votes), "counted": sum(not v["filtered"] for v in votes)},
        "belowMinimum": True,
        "headline": None,
        "topBusiness": None,
    }


def _many(prefix, bid, day, n, *, council="nr", start_id=0):
    """n gezählte Abstimmungen mit 120:80 (NR) bzw. 30:10 (SR)."""
    yes, no = (120, 80) if council == "nr" else (30, 10)
    return [
        _vote(start_id + i, bid, f"{day}T{prefix}:{i:02d}:00", yes, no, council=council)
        for i in range(n)
    ]


def _cards(stack):
    return [(c["type"], c["scope"], c.get("council")) for c in stack["cards"]]


def _stack(doc, sid):
    return next(s for s in doc["stacks"] if s["id"] == sid)


def _kinds(stack):
    return [c["type"] for c in stack["cards"]]


def _two(nr, sr, day, nr_drafts=None, sr_drafts=None, nr_types=None, sr_types=None, days=None):
    days = days or [day]
    ids = {int(v["businessId"]) for v in nr}
    sids = {int(v["businessId"]) for v in sr}
    return combine_stories(
        5216,
        {
            "nr": _report(
                "nr", nr, days, {b: ["finance"] for b in ids}, drafts=nr_drafts, types=nr_types
            ),
            "sr": _report(
                "sr", sr, days, {b: ["health"] for b in sids}, drafts=sr_drafts, types=sr_types
            ),
        },  # fmt: skip
    )


def test_official_decisions_alternate_councils():
    """Amtliche Beschlüsse: Punkte, Rat wechselt ab, nächster Schritt aus Klasse und anderem Rat."""
    day = "2026-12-10"
    nr = (
        _many("09", 1, day, 10)
        + [_vote(50, 1, f"{day}T10:00:00", 120, 80, vote_type="overall")]
        + _many("11", 2, day, 4, start_id=60)
        + [_vote(70, 2, f"{day}T12:00:00", 150, 40, vote_type="overall")]
    )
    sr = [_vote(200, 3, f"{day}T09:00:00", 40, 2, council="sr", vote_type="overall")]
    doc = _two(
        nr,
        sr,
        day,
        nr_drafts={
            1: [_draft(1, _dec(day, "NR", ADOPT))],  # Erstrat: SR hat noch nichts
            2: [_draft(1, _dec("2026-09-01", "SR", ADOPT), _dec(day, "NR", DIFF))],
        },
        sr_drafts={3: [_draft(1, _dec("2026-06-01", "NR", ADOPT), _dec(day, "SR", AGREE))]},
    )
    s = _stack(doc, day)
    assert _kinds(s) == ["overview", "decision", "decision", "decision", "pattern"]
    heads = s["cards"][0]["headlines"]
    # NR 1: 3 + 0.2*10 + 1 = 6; NR 2: 3 + 1 + 1 = 5; SR 3: 3 + 0.2 + 1 = 4.2 -> NR, SR, NR
    assert [(h["council"], h["businessId"], h["class"]) for h in heads] == [
        ("nr", 1, "adopted"),
        ("sr", 3, "agreed"),
        ("nr", 2, "difference"),
    ]
    d1, d3, d2 = s["cards"][1:4]
    assert (d1["basis"], d1["nextStep"], d1["effort"], d1["debateDay"]) == (
        "official", "otherCouncil", 11, 1,
    )  # fmt: skip
    assert d1["vote"]["id"] == "50" and d1["draft"]["number"] == 1
    assert d3["nextStep"] == "agreed" and d3["vote"]["against"] == ["V"]
    assert d2["nextStep"] == "backToOther" and d2["topicFields"] == ["finance"]
    assert d1["businessType"]["code"] == BRG


def test_vote_basis_without_official_decision():
    """Ohne amtlichen Beschluss (Nachlieferung fehlt): Ergebnis der Gesamtabstimmung, kein
    nächster Schritt; Beschlüsse ohne Klasse (Beginn der Debatte) zählen nicht."""
    day = "2026-12-14"
    sr = _many("09", 1, day, 5, council="sr") + [
        _vote(20, 1, f"{day}T16:00:00", 10, 30, council="sr", vote_type="overall"),
    ]
    doc = combine_stories(
        5216,
        {"sr": _report("sr", sr, [day], {1: []},
                       drafts={1: [_draft(1, _dec(day, "SR", DEBATE))]})},
    )  # fmt: skip
    d = next(c for c in _stack(doc, day)["cards"] if c["type"] == "decision")
    assert (d["basis"], d["class"], d["nextStep"]) == ("vote", "rejected", None)


def test_motion_yes_means_rejection():
    """SR 19.4053 am 14.12.2026: Abstimmung angenommen, Ja = «Antrag der Mehrheit (Ablehnung)»,
    also Motion abgelehnt. Vorstoss: nie Hauptentscheid, nur «ebenfalls entschieden»."""
    day = "2026-12-14"
    motion = _vote(12482, 9, f"{day}T16:27:00", 25, 12, council="sr", draft=None,
                   meaning={"de": "Antrag der Mehrheit (Ablehnung)",
                            "fr": "Proposition de la majorité (rejeter)"})  # fmt: skip
    sr = _many("09", 1, day, 5, council="sr") + [motion]
    doc = combine_stories(
        5216,
        {
            "sr": _report(
                "sr",
                sr,
                [day],
                {1: [], 9: []},
                drafts={9: [_draft(0, _dec("2021-09-16", "NR", MOTION_ADOPT))]},
                types={9: "MOTION"},
            )
        },
    )
    s = _stack(doc, day)
    assert _kinds(s) == ["overview", "wholeDay", "alsoDecided", "pattern"]
    item = s["cards"][2]["items"][0]
    assert item["businessId"] == 9 and item["basis"] == "vote" and item["class"] == "rejected"
    assert item["vote"] == {"yes": 25, "no": 12, "outcome": "accepted", "against": ["V"]}
    assert s["cards"][0]["headlines"] == []
    text = json.dumps(doc, ensure_ascii=False)
    assert "meaningYes" not in text and "Ablehnung" not in text and "Mehrheit" not in text


def test_motion_yes_means_adoption_and_unclear():
    day = "2026-12-14"
    adopt = _vote(1, 9, f"{day}T10:00:00", 10, 32, council="sr", draft=None,
                  meaning={"de": "Proposition de la motionnaire (adopter)"})  # fmt: skip
    modified = {"de": "Proposition (adopter la motion dans la forme modifiée)"}
    unclear = _vote(2, 8, f"{day}T11:00:00", 26, 15, council="sr", draft=None, meaning=modified)
    conflict = _vote(3, 7, f"{day}T12:00:00", 26, 15, council="sr", draft=None,
                     meaning={"de": "Antrag (Annahme)", "fr": "Proposition (rejeter)"})  # fmt: skip
    doc = combine_stories(
        5216,
        {
            "sr": _report(
                "sr",
                [adopt, unclear, conflict],
                [day],
                {7: [], 8: [], 9: []},
                drafts={b: [_draft(0)] for b in (7, 8, 9)},
                types={b: "MOTION" for b in (7, 8, 9)},
            )
        },
    )
    also = next(c for c in _stack(doc, day)["cards"] if c["type"] == "alsoDecided")
    # Ja heisst Annahme, abgelehnt -> Motion abgelehnt; unklar und widersprüchlich: kein Eintrag
    assert [(i["businessId"], i["class"]) for i in also["items"]] == [(9, "rejected")]


def test_overall_yes_means_rejection_of_draft():
    """NR 26.041, Entwurf 1, 3.12.2026 (Abstimmung 39162): Gesamtabstimmung 113:65 angenommen,
    Ja = «Antrag der Mehrheit (Ablehnung der Vorlage)», also Entwurf abgelehnt. Gegenstück
    (Ja = Ablehnung, Abstimmung abgelehnt): Entwurf angenommen."""
    day = "2026-12-03"
    reject = {"de": "Antrag der Mehrheit (Ablehnung der Vorlage)",
              "fr": "Antrag der Mehrheit (Ablehnung der Vorlage)"}  # fmt: skip
    nr = _many("01", 1, day, 5) + [
        _vote(39162, 1, f"{day}T17:13:00", 113, 65, vote_type="overall", meaning=reject),
        _vote(39163, 2, f"{day}T17:20:00", 94, 100, vote_type="overall", meaning=reject),
    ]
    doc = combine_stories(5216, {"nr": _report("nr", nr, [day], {1: [], 2: []})})
    cards = _stack(doc, day)["cards"]
    got = {
        c["businessId"]: (c["basis"], c["class"], c["yesMeans"])
        for c in cards
        if c["type"] == "decision"
    }
    assert got == {1: ("vote", "rejected", "reject"), 2: ("vote", "adopted", "reject")}
    assert "Ablehnung" not in json.dumps(doc, ensure_ascii=False)


def test_overall_yes_means_head_unclear_and_official():
    """Ohne Klammer aus der Liste gilt bei Gesamt- und Schlussabstimmungen der Text vor der
    Klammer; unklar oder Widerspruch de/fr: kein Kandidat. yesMeans auch bei basis official."""
    day = "2026-12-10"
    head = {"de": "Annahme  des Bundesgesetzes (Entwurf 10)"}
    initiative = {"de": "Annahme der Vorlage (Empfehlung auf Ablehnung der Volksinitiative)"}
    unclear = {"de": "Adopter l'arrêt fédéral 1"}
    conflict = {"de": "Annahme der Vorlage", "fr": "Rejeter le projet"}
    nr = [
        _vote(1, 1, f"{day}T09:00:00", 120, 80, vote_type="overall", meaning=head),
        _vote(2, 2, f"{day}T09:10:00", 120, 80, vote_type="final", meaning=initiative),
        _vote(3, 3, f"{day}T09:20:00", 120, 80, vote_type="overall", meaning=unclear),
        _vote(4, 4, f"{day}T09:30:00", 120, 80, vote_type="overall", meaning=conflict),
        _vote(5, 5, f"{day}T09:40:00", 120, 80, vote_type="overall", meaning=unclear),
    ]
    doc = combine_stories(
        5216,
        {"nr": _report("nr", nr, [day], {b: [] for b in range(1, 6)},
                       drafts={5: [_draft(1, _dec(day, "NR", ADOPT))]})},
    )  # fmt: skip
    cards = _stack(doc, day)["cards"]
    got = {
        c["businessId"]: (c["basis"], c["class"], c["yesMeans"])
        for c in cards
        if c["type"] == "decision"
    }
    also = [c for c in cards if c["type"] == "alsoDecided"]
    for c in also:
        got |= {i["businessId"]: (i["basis"], i["class"], i["yesMeans"]) for i in c["items"]}
    assert got == {
        1: ("vote", "adopted", "adopt"),
        2: ("vote", "adopted", "adopt"),
        5: ("official", "adopted", None),
    }


def test_motion_whole_text_without_paren_unchanged():
    """Bei Vorstössen ohne Gesamtabstimmung zählt nur die Klammer: «Annahme der Motion» ohne
    Klammer ergibt keine Ja-Bedeutung, also kein Kandidat (amtlich trotzdem mit yesMeans)."""
    day = "2026-12-14"
    plain = {"de": "Annahme der Motion"}
    sr = [
        _vote(1, 9, f"{day}T10:00:00", 30, 10, council="sr", draft=None, meaning=plain),
        _vote(2, 8, f"{day}T11:00:00", 30, 10, council="sr", draft=None,
              meaning={"de": "Antrag der Kommission (Annahme der Motion)"}),
    ]  # fmt: skip
    doc = combine_stories(
        5216,
        {
            "sr": _report(
                "sr",
                sr,
                [day],
                {8: [], 9: []},
                drafts={8: [_draft(0, _dec(day, "SR", MOTION_ADOPT))], 9: [_draft(0)]},
                types={8: "MOTION", 9: "MOTION"},
            )
        },
    )
    also = next(c for c in _stack(doc, day)["cards"] if c["type"] == "alsoDecided")
    assert [(i["businessId"], i["basis"], i["yesMeans"]) for i in also["items"]] == [
        (8, "official", "adopt")
    ]


def test_one_draft_per_business_and_also_order():
    """Zwei Entwürfe desselben Geschäfts: nur der mit mehr Punkten als Hauptentscheid."""
    day = "2026-12-10"
    nr = [
        _vote(1, 1, f"{day}T09:00:00", 120, 80, vote_type="overall", draft="1"),
        _vote(2, 1, f"{day}T09:10:00", 190, 5, vote_type="overall", draft="2",
              groups={"S": (40, 0), "G": (20, 0), "V": (60, 0)}),
    ]  # fmt: skip
    doc = combine_stories(
        5216,
        {"nr": _report("nr", nr, [day], {1: []},
                       drafts={1: [_draft(1, _dec(day, "NR", ADOPT)),
                                   _draft(2, _dec(day, "NR", ADOPT))]})},
    )  # fmt: skip
    s = _stack(doc, day)
    assert _kinds(s) == ["overview", "decision", "alsoDecided", "pattern"]
    assert s["cards"][1]["draft"]["number"] == 1  # umstritten: ein Punkt mehr
    assert [i["draft"]["number"] for i in s["cards"][2]["items"]] == [2]


def test_draft_without_number_only_with_single_draft():
    day = "2026-12-10"
    nr = [_vote(1, 1, f"{day}T09:00:00", 120, 80, vote_type="overall", draft=None)]
    two = {1: [_draft(1), _draft(2)]}
    doc = combine_stories(5216, {"nr": _report("nr", nr, [day], {1: []}, drafts=two)})
    assert not any(c["type"] == "decision" for c in _stack(doc, day)["cards"])
    doc = combine_stories(5216, {"nr": _report("nr", nr, [day], {1: []})})
    assert any(c["type"] == "decision" for c in _stack(doc, day)["cards"])


def test_whole_day_without_decision():
    """Kein Entscheid, ein Rat regulär: Geschäft mit den meisten Abstimmungen, knappste dazu."""
    d1, d2 = "2026-12-08", "2026-12-10"
    nr = (
        _many("09", 1, d1, 2)
        + _many("09", 1, d2, 6, start_id=10)
        + [_vote(30, 1, f"{d2}T12:00:00", 101, 99)]
        + _many("13", 2, d2, 2, start_id=40)
    )
    sr = [_vote(200, 3, f"{d2}T09:00:00", 30, 10, council="sr")]  # tagt kaum
    doc = _two(nr, sr, d2, days=[d1, d2])
    s = _stack(doc, d2)
    assert _kinds(s) == ["overview", "wholeDay", "pattern"]
    w = s["cards"][1]["councils"]
    assert list(w) == ["nr"]
    assert (w["nr"]["businessId"], w["nr"]["votes"], w["nr"]["debateDay"]) == (1, 7, 2)
    assert w["nr"]["debateDays"] == 2 and w["nr"]["closest"]["id"] == "30"


def test_whole_day_for_council_without_decision():
    """10.12.2026: SR mit Hauptentscheid, NR regulär ohne Beschluss mit Klasse. Karte «ganzer Tag»
    nur mit dem NR, nach den Entscheiden und vor «ebenfalls entschieden»."""
    day = "2026-12-10"
    nr = _many("09", 1, day, 7)  # Beratung ohne Beschluss
    sr = _many("09", 3, day, 5, council="sr") + [
        _vote(220, 3, f"{day}T11:00:00", 30, 10, council="sr", vote_type="overall"),
        _vote(221, 4, f"{day}T12:00:00", 30, 10, council="sr", draft=None),
    ]
    doc = _two(
        nr, sr, day,
        sr_drafts={3: [_draft(1, _dec(day, "SR", ADOPT))],
                   4: [_draft(0, _dec(day, "SR", MOTION_ADOPT))]},
        sr_types={4: "MOTION"},
    )  # fmt: skip
    s = _stack(doc, day)
    assert _kinds(s) == ["overview", "decision", "wholeDay", "alsoDecided", "pattern"]
    assert s["cards"][1]["council"] == "sr"
    w = s["cards"][2]["councils"]
    assert list(w) == ["nr"] and (w["nr"]["businessId"], w["nr"]["votes"]) == (1, 7)


def test_whole_day_both_councils_in_order():
    """Kein Hauptentscheid, beide Räte regulär: ein Eintrag pro Rat, NR vor SR."""
    day = "2026-12-10"
    doc = _two(_many("09", 1, day, 5), _many("09", 3, day, 5, council="sr"), day)
    w = next(c for c in _stack(doc, day)["cards"] if c["type"] == "wholeDay")["councils"]
    assert list(w) == ["nr", "sr"]


def test_group_sums_differ_from_result():
    """Eine Ja-Stimme ohne ausgewertete Fraktion: Kennzeichen, nur Anzahl der Sitze."""
    day = "2026-12-08"
    sr = [
        _vote(
            9,
            1,
            f"{day}T12:00:00",
            22,
            21,
            council="sr",
            vote_type="overall",
            groups={"S": (8, 0), "M-E": (13, 14), "V": (0, 7)},
        ),  # fmt: skip
    ]
    doc = combine_stories(
        5216,
        {"sr": _report("sr", sr, [day], {1: ["finance"]},
                       drafts={1: [_draft(1, _dec(day, "SR", ADOPT))]})},
    )  # fmt: skip
    d = next(c for c in _stack(doc, day)["cards"] if c["type"] == "decision")
    v = d["vote"]
    assert v["groupSumsMatch"] is False
    assert sum(g["yes"] for g in v["groups"]) == 21 and v["result"]["yes"] == 22
    assert v["seatsWithoutGroup"] == 1
    assert "meaningYes" not in json.dumps(doc) and "Minderheit" not in json.dumps(doc)


def _old_rules(version="0.19.0", max_also=8) -> dict:
    """Regeln eines Berichts vor 0.20.0: `max_also` statt `max_week_decisions`."""
    raw = copy.deepcopy(load_rules().raw) | {"version": version}
    del raw["stories"]["max_week_decisions"]
    del raw["stories"]["initiative_decree_patterns"]
    raw["stories"] |= {"max_also": max_also, "max_session_decisions": 8}
    return raw


def _with_rules(report: dict, rules: dict) -> dict:
    report["source"] |= {"rulesVersion": rules["version"], "rules": rules}
    return report


def _overall(vid, bid, day, *, council="nr", hour="12", yes=None, no=None, vote_type="overall"):
    """Gesamtabstimmung, umstritten (120:80 im NR, 30:10 im SR)."""
    y, n = (120, 80) if council == "nr" else (30, 10)
    return _vote(vid, bid, f"{day}T{hour}:00:00", yes or y, no or n, council=council,
                 vote_type=vote_type)  # fmt: skip


def _ids(doc):
    return [s["id"] for s in doc["stacks"]]


def _card(stack, kind):
    return next(c for c in stack["cards"] if c["type"] == kind)


def test_weeks_split_at_monday_and_stack_order():
    """Donnerstag und Freitag der ersten Woche, Montag der zweiten: ein Stapel je Woche, nach den
    Tagen und vor der Session. Derselbe Entwurf in beiden Räten erscheint je Zeitraum einmal."""
    d1, d2, d3 = "2026-12-03", "2026-12-04", "2026-12-07"
    drafts = {1: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d3, "SR", AGREE))]}
    nr = [_overall(1, 1, d1), _overall(2, 2, d2), _overall(3, 3, d3)]
    sr = [_overall(9, 1, d3, council="sr")]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2, d3], {1: [], 2: [], 3: []}, drafts=drafts),
            "sr": _report("sr", sr, [d3], {1: []}, drafts=drafts),
        },
    )
    assert _ids(doc) == [d3, d2, d1, "week-2", "week-1", "sofar"]
    w1, w2, sofar = (_stack(doc, i) for i in ("week-1", "week-2", "sofar"))
    assert (w1["kind"], w1["date"], w1["week"]) == ("week", d2, 1)
    assert (w2["kind"], w2["date"], w2["week"]) == ("week", d3, 2)
    assert (sofar["kind"], sofar["date"]) == ("sofar", d3) and "week" not in sofar
    assert list(w1) == ["id", "kind", "date", "week", "cards"]
    assert all(c["scope"] == "week" for s in (w1, w2) for c in s["cards"])
    assert all(c["scope"] == "sofar" for c in sofar["cards"])

    o1 = w1["cards"][0]
    assert list(o1) == [
        "type", "scope", "sittingDay", "week", "weeks", "days", "from", "decided", "councils",
        "headlines",
    ]  # fmt: skip
    assert (o1["sittingDay"], o1["week"], o1["weeks"]) == (2, 1, 3)
    assert (o1["days"], o1["from"], o1["decided"]) == (2, d1, 2)
    assert o1["councils"] == {
        "nr": {"sitting": True, "days": 2, "votes": 2},
        "sr": {"sitting": False, "days": 0, "votes": 0},
    }
    assert _kinds(w1) == ["overview", "decision", "decision"]  # Muster nur in der Session
    # gleiche Punkte (4.2): späterer Tag zuerst
    assert [(c["businessId"], c["date"]) for c in w1["cards"][1:]] == [(2, d2), (1, d1)]
    # Stand am letzten Tag der Woche: der SR hat noch nicht entschieden
    assert w1["cards"][2]["status"] == {
        "class": "adopted", "council": "nr", "date": d1, "nextStep": "otherCouncil",
    }  # fmt: skip
    assert w1["cards"][1]["status"] is None and w1["cards"][1]["basis"] == "vote"

    o2 = w2["cards"][0]
    assert (o2["sittingDay"], o2["week"], o2["days"], o2["from"], o2["decided"]) == (3, 2, 1, d3, 2)
    assert o2["councils"]["sr"] == {"sitting": True, "days": 1, "votes": 1}
    assert [(h["council"], h["businessId"]) for h in o2["headlines"]] == [("nr", 3), ("sr", 1)]

    o = sofar["cards"][0]
    assert (o["days"], o["from"], o["decided"]) == (3, d1, 3)
    assert o["councils"]["nr"] == {"sitting": True, "days": 3, "votes": 3}
    # Entwurf 1 von Geschäft 1 in beiden Räten mit 4.2 Punkten: der spätere Tag (SR) bleibt
    assert _kinds(sofar) == ["overview", "decision", "decision", "decision", "pattern"]
    got = [(c["council"], c["businessId"], c["date"]) for c in sofar["cards"][1:4]]
    assert got == [("nr", 3, d3), ("sr", 1, d3), ("nr", 2, d2)]
    assert sofar["cards"][2]["status"] == {
        "class": "agreed", "council": "sr", "date": d3, "nextStep": "agreed",
    }  # fmt: skip
    # Karte des Zeitraums = Tageskarte jenes Tages mit scope, date und status
    day_card = _card(_stack(doc, d3), "decision")
    week_card = w2["cards"][1]
    assert week_card == day_card | {"scope": "week", "date": d3, "status": None}
    assert list(week_card)[-2:] == ["date", "status"]


def test_period_limits_dedupe_and_also_decided():
    """Sechs Hauptentscheide in einer Woche: fünf als Karte, der sechste und der Vorstoss stehen
    in «ebenfalls entschieden»; der Vorstoss an zwei Tagen nur mit dem späteren."""
    d1, d2 = "2026-12-01", "2026-12-02"
    nr = (
        _many("09", 1, d1, 3)
        + [_overall(10, 1, d1), _overall(21, 2, d1, hour="13"), _overall(30, 3, d1, hour="14")]
        + [_vote(20, 2, f"{d1}T08:00:00", 120, 80)]
        + _many("09", 4, d2, 4, start_id=40)
        + [_overall(50, 4, d2), _overall(62, 5, d2, hour="13"), _overall(70, 6, d2, hour="14")]
        + _many("08", 5, d2, 2, start_id=60)
        + [
            _vote(80, 7, f"{d1}T15:00:00", 120, 80, draft=None),
            _vote(81, 7, f"{d2}T15:00:00", 80, 120, draft=None),
        ]
    )
    drafts = {7: [_draft(0, _dec(d1, "NR", MOTION_ADOPT), _dec(d2, "NR", REJECT))]}
    report = _report("nr", nr, [d1, d2], {b: [] for b in range(1, 8)}, drafts=drafts,
                     types={7: "MOTION"})  # fmt: skip
    doc = combine_stories(5216, {"nr": report})
    assert doc["rules"]["maxWeekDecisions"] == 5 and doc["rules"]["maxSessionDecisions"] == 5
    assert "maxAlso" not in doc["rules"]
    assert list(doc["rules"])[:5] == [
        "quietBelow", "scaleDigits", "maxDecisions", "maxWeekDecisions", "maxSessionDecisions",
    ]  # fmt: skip
    week, sofar = _stack(doc, "week-1"), _stack(doc, "sofar")
    assert _kinds(week) == ["overview"] + ["decision"] * 5 + ["alsoDecided"]
    assert _kinds(sofar) == ["overview"] + ["decision"] * 5 + ["alsoDecided", "pattern"]
    # Punkte: 4 5.0, 1 4.8, 5 4.6, 2 4.4, 6 und 3 je 4.2 (späterer Tag zuerst)
    assert [c["businessId"] for c in week["cards"][1:6]] == [4, 1, 5, 2, 6]
    assert [h["businessId"] for h in week["cards"][0]["headlines"]] == [4, 1, 5, 2, 6]
    assert week["cards"][0]["decided"] == 7
    also = week["cards"][6]["items"]
    assert [(i["businessId"], i["date"], i["class"]) for i in also] == [
        (3, d1, "adopted"),
        (7, d2, "rejected"),
    ]
    assert also[1]["status"] == {
        "class": "rejected", "council": "nr", "date": d2, "nextStep": None,
    }  # fmt: skip
    assert list(also[0])[-3:] == ["vote", "date", "status"] and also[0]["status"] is None
    assert [c for c in sofar["cards"][1:7]] == [c | {"scope": "sofar"} for c in week["cards"][1:7]]
    # Tagesstapel: der Vorstoss steht an beiden Tagen
    for d, cls in ((d1, "adopted"), (d2, "rejected")):
        items = _card(_stack(doc, d), "alsoDecided")["items"]
        assert [(i["businessId"], i["class"]) for i in items] == [(7, cls)]
        assert "date" not in items[0] and "status" not in items[0]


def test_period_one_headline_per_business():
    """Drei Entwürfe desselben Geschäfts sind Hauptentscheid ihres Tages: Im Zeitraum steht das
    Geschäft einmal, mit dem Entwurf des ersten der Rangfolge; die anderen Entwürfe stehen in
    «ebenfalls entschieden»."""
    d1, d2, d3 = "2026-12-01", "2026-12-02", "2026-12-03"
    drafts = {1: [_draft(1), _draft(2), _draft(3)]}
    nr = (
        _many("09", 1, d1, 4)
        + [_overall(10, 1, d1)]  # Entwurf 1: 3 + 0.2 × 5 + 1 = 5.0
        + _many("09", 1, d2, 2, start_id=20)
        + [_vote(30, 1, f"{d2}T12:00:00", 120, 80, vote_type="overall", draft="2")]  # 4.6
        + [_overall(40, 2, d2, hour="13"), _overall(50, 3, d3)]  # je 4.2
    )
    sr = [_vote(60, 1, f"{d3}T12:00:00", 30, 10, council="sr", vote_type="overall", draft="3")]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2, d3], {1: [], 2: [], 3: []}, drafts=drafts),
            "sr": _report("sr", sr, [d3], {1: []}, drafts=drafts),
        },
    )
    # jeder der drei Entwürfe ist Hauptentscheid seines Tages
    for d, council, number in ((d1, "nr", 1), (d2, "nr", 2), (d3, "sr", 3)):
        heads = _stack(doc, d)["cards"][0]["headlines"]
        assert {"council": council, "businessId": 1, "draft": number, "class": "adopted"} in heads
    for sid in ("week-1", "sofar"):
        stack = _stack(doc, sid)
        cards = [c for c in stack["cards"] if c["type"] == "decision"]
        # Rangfolge: 1/1 (5.0), 1/2 (4.6), dann 4.2 nach Tag: NR 3, SR 1/3 (3.12.), NR 2 (2.12.)
        got = [(c["council"], c["businessId"], c["draft"]["number"], c["date"]) for c in cards]
        assert got == [("nr", 1, 1, d1), ("nr", 3, 1, d3), ("nr", 2, 1, d2)]
        overview = stack["cards"][0]
        assert [(h["businessId"], h["draft"]) for h in overview["headlines"]] == [
            (1, 1), (3, 1), (2, 1),
        ]  # fmt: skip
        also = _card(stack, "alsoDecided")["items"]
        assert [(i["council"], i["businessId"], i["draft"]["number"], i["date"]) for i in also] == [
            ("nr", 1, 2, d2),
            ("sr", 1, 3, d3),
        ]
        assert overview["decided"] == 5 == len(cards) + len(also)


def test_period_limit_counts_businesses():
    """Die Obergrenze zählt Geschäfte: Zwei weitere Entwürfe des ersten Geschäfts verdrängen
    keinen der fünf Hauptentscheide der Woche."""
    days = ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"]
    drafts = {1: [_draft(1), _draft(2), _draft(3)]}
    nr = []
    for n, day in enumerate(days[:3]):  # Geschäft 1 an drei Tagen, je ein anderer Entwurf: 5.0
        nr += _many("09", 1, day, 4, start_id=100 * n)
        nr.append(
            _vote(
                100 * n + 50, 1, f"{day}T12:00:00", 120, 80, vote_type="overall", draft=str(n + 1)
            )
        )
    # vier weitere Geschäfte mit je 4.2 Punkten (höchstens drei Hauptentscheide pro Tag)
    nr += [_overall(900 + b, b, days[3], hour=f"{8 + b}") for b in range(2, 5)]
    nr.append(_overall(905, 5, days[0], hour="13"))
    report = _report("nr", nr, days, {b: [] for b in range(1, 6)}, drafts=drafts)
    week = _stack(combine_stories(5216, {"nr": report}), "week-1")
    cards = [c for c in week["cards"] if c["type"] == "decision"]
    # der späteste der drei gleich bewerteten Entwürfe bestimmt die Karte von Geschäft 1
    assert [(c["businessId"], c["draft"]["number"]) for c in cards] == [
        (1, 3), (2, 1), (3, 1), (4, 1), (5, 1),
    ]  # fmt: skip
    also = _card(week, "alsoDecided")["items"]
    assert [(i["businessId"], i["draft"]["number"]) for i in also] == [(1, 2), (1, 1)]
    assert week["cards"][0]["decided"] == 7


def test_period_headline_shows_latest_candidate():
    """Der punktreichste Hauptentscheid wählt Geschäft, Entwurf und Platz; gezeigt wird der
    Kandidat des spätesten Tages im Zeitraum, auch wenn er an seinem Tag kein Hauptentscheid war
    und weniger Punkte hat als die nächste Karte."""
    d1, d2 = "2026-12-03", "2026-12-08"
    drafts = {
        1: [
            _draft(1, _dec(d1, "NR", DIFF), _dec(d2, "SR", AGREE)),
            _draft(2, _dec(d2, "SR", ADOPT)),
        ]
    }
    nr = _many("09", 1, d1, 4) + [_overall(10, 1, d1), _overall(20, 2, d2)]  # 5.0 und 4.2
    sr = [
        # Entwurf 1 ohne Gegenstimmen (3.4), Entwurf 2 umstritten (4.4): Hauptentscheid des
        # Ständerats am 8.12. ist Entwurf 2, Entwurf 1 steht dort bei den übrigen
        _vote(30, 1, f"{d2}T10:00:00", 40, 0, council="sr", vote_type="overall"),
        _vote(31, 1, f"{d2}T11:00:00", 30, 10, council="sr", vote_type="overall", draft="2"),
    ]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2], {1: ["finance"], 2: []}, drafts=drafts),
            "sr": _report("sr", sr, [d2], {1: ["health"]}, drafts=drafts),
        },
    )
    day = _stack(doc, d2)
    assert [(h["council"], h["businessId"], h["draft"]) for h in day["cards"][0]["headlines"]] == [
        ("sr", 1, 2),
        ("nr", 2, 1),
    ]
    assert [i["draft"]["number"] for i in _card(day, "alsoDecided")["items"]] == [1]

    sofar = _stack(doc, "sofar")
    cards = [c for c in sofar["cards"] if c["type"] == "decision"]
    assert [(c["council"], c["businessId"], c["draft"]["number"]) for c in cards] == [
        ("sr", 1, 1),
        ("nr", 2, 1),
    ]
    first = cards[0]
    assert (first["date"], first["basis"], first["class"]) == (d2, "official", "agreed")
    assert (first["nextStep"], first["effort"], first["debateDay"]) == ("agreed", 2, 1)
    assert first["vote"]["id"] == "30" and first["vote"]["result"]["yes"] == 40
    assert first["topicFields"] == ["health"]  # Bericht des Rats des gezeigten Kandidaten
    assert first["status"] == {
        "class": "agreed", "council": "sr", "date": d2, "nextStep": "agreed",
    }  # fmt: skip
    assert sofar["cards"][0]["headlines"] == [
        {"council": "sr", "businessId": 1, "draft": 1, "class": "agreed"},
        {"council": "nr", "businessId": 2, "draft": 1, "class": "adopted"},
    ]
    also = _card(sofar, "alsoDecided")["items"]
    assert [(i["council"], i["businessId"], i["draft"]["number"]) for i in also] == [("sr", 1, 2)]
    assert sofar["cards"][0]["decided"] == 3

    # die erste Woche endet vor dem Ständerat: dort der Nationalrat mit der Differenz
    w1 = [c for c in _stack(doc, "week-1")["cards"] if c["type"] == "decision"]
    assert [(c["council"], c["date"], c["class"]) for c in w1] == [("nr", d1, "difference")]
    assert w1[0]["status"] == {
        "class": "difference", "council": "nr", "date": d1, "nextStep": "backToOther",
    }  # fmt: skip
    # die zweite Woche kennt nur ihre eigenen Hauptentscheide: Entwurf 2 bestimmt die Karte
    w2 = _stack(doc, "week-2")
    got = [
        (c["council"], c["businessId"], c["draft"]["number"])
        for c in w2["cards"]
        if c["type"] == "decision"
    ]
    assert got == [("sr", 1, 2), ("nr", 2, 1)]
    assert [i["draft"]["number"] for i in _card(w2, "alsoDecided")["items"]] == [1]


def test_period_headline_skips_later_candidate_without_vote():
    """Gezeigt wird der späteste Kandidat mit massgeblicher Abstimmung: Spätere Kandidaten ohne
    Abstimmung (Differenzbereinigung ohne Gesamtabstimmung) werden übersprungen, auch mit mehr
    Punkten am selben Tag. Was zuletzt gilt, steht in status."""
    d1, d2, d3 = "2026-12-01", "2026-12-08", "2026-12-09"
    drafts = {
        1: [
            _draft(
                1,
                _dec(d1, "NR", ADOPT),
                _dec(d2, "SR", DIFF),
                _dec(d2, "NR", DIFF),
                _dec(d3, "NR", DIFF),
                _dec(d3, "SR", AGREE),  # ohne Abstimmung am Tag: kein Kandidat
            )
        ]
    }
    nr = (
        _many("09", 1, d1, 4)
        + [_overall(10, 1, d1)]  # 3 + 0.2 × 5 + 1 = 5.0
        + _many("09", 1, d2, 10, start_id=20)  # ohne Gesamtabstimmung: Art other, 2 + 2 = 4.0
        + _many("09", 1, d3, 10, start_id=40)  # ebenso
    )
    # Gesamtabstimmung ohne Gegenstimmen: 3 + 0.2 = 3.2
    sr = [_vote(30, 1, f"{d2}T10:00:00", 40, 0, council="sr", vote_type="overall")]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2, d3], {1: ["finance"]}, drafts=drafts),
            "sr": _report("sr", sr, [d2, d3], {1: ["health"]}, drafts=drafts),
        },
    )
    # die Tagesstapel behalten den Entscheid ohne Abstimmung
    late = _card(_stack(doc, d3), "decision")
    assert (late["council"], late["class"], late["effort"], late["vote"]) == (
        "nr", "difference", 10, None,
    )  # fmt: skip
    same_day = [c for c in _stack(doc, d2)["cards"] if c["type"] == "decision"]
    assert [(c["council"], c["vote"] is None) for c in same_day] == [("nr", True), ("sr", False)]

    agreed = {"class": "agreed", "council": "sr", "date": d3, "nextStep": "agreed"}
    for sid in ("sofar", "week-2"):
        stack = _stack(doc, sid)
        cards = [c for c in stack["cards"] if c["type"] == "decision"]
        assert len(cards) == 1, sid
        card = cards[0]
        assert (card["council"], card["date"], card["basis"], card["class"]) == (
            "sr", d2, "official", "difference",
        )  # fmt: skip
        assert (card["nextStep"], card["effort"]) == ("backToOther", 1)
        assert card["vote"]["id"] == "30" and card["vote"]["voteType"] == "overall"
        assert card["topicFields"] == ["health"]
        assert card["status"] == agreed
        assert stack["cards"][0]["headlines"] == [
            {"council": "sr", "businessId": 1, "draft": 1, "class": "difference"}
        ]
        assert stack["cards"][0]["decided"] == 1
        assert "alsoDecided" not in _kinds(stack) and "finals" not in _kinds(stack)
    # erste Woche: nur der Nationalrat mit der Gesamtabstimmung
    w1 = [c for c in _stack(doc, "week-1")["cards"] if c["type"] == "decision"]
    assert [(c["council"], c["date"], c["class"], c["vote"]["id"]) for c in w1] == [
        ("nr", d1, "adopted", "10")
    ]


def test_period_headline_without_any_vote_shows_latest():
    """Hat kein Kandidat des Zeitraums zum Entwurf eine massgebliche Abstimmung, gilt der des
    spätesten Tages, bei gleichem Tag der mit mehr Punkten (hier SR vor NR); vote bleibt null."""
    d1, d2 = "2026-12-01", "2026-12-02"
    drafts = {1: [_draft(1, _dec(d1, "NR", DIFF), _dec(d2, "NR", DIFF), _dec(d2, "SR", DIFF))]}
    nr = _many("09", 1, d1, 8) + _many("09", 1, d2, 2, start_id=20)  # 3.6 und 2.4
    sr = _many("09", 1, d2, 6, council="sr")  # 3.2
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2], {1: ["finance"]}, drafts=drafts),
            "sr": _report("sr", sr, [d2], {1: ["health"]}, drafts=drafts),
        },
    )
    for sid in ("sofar", "week-1"):
        stack = _stack(doc, sid)
        cards = [c for c in stack["cards"] if c["type"] == "decision"]
        # gewählt vom Nationalrat am 1.12. (3.6 Punkte), gezeigt der Ständerat vom 2.12.
        assert [(c["council"], c["date"], c["class"], c["effort"]) for c in cards] == [
            ("sr", d2, "difference", 6)
        ], sid
        assert cards[0]["vote"] is None and cards[0]["basis"] == "official"
        assert cards[0]["status"] == {
            "class": "difference", "council": "sr", "date": d2, "nextStep": "backToOther",
        }  # fmt: skip
        assert stack["cards"][0]["headlines"] == [
            {"council": "sr", "businessId": 1, "draft": 1, "class": "difference"}
        ]
        assert stack["cards"][0]["decided"] == 1 and "alsoDecided" not in _kinds(stack)


def test_also_decided_of_a_day_has_no_limit():
    day = "2026-12-14"
    sr = [
        _vote(i, i, f"{day}T10:{i:02d}:00", 30, 10, council="sr", draft=None) for i in range(1, 12)
    ]
    drafts = {b: [_draft(0, _dec(day, "SR", MOTION_ADOPT))] for b in range(1, 12)}
    types = {b: "MOTION" for b in range(1, 12)}
    report = _report("sr", sr, [day], {b: [] for b in range(1, 12)}, drafts=drafts, types=types)
    doc = combine_stories(5216, {"sr": report})
    assert len(_card(_stack(doc, day), "alsoDecided")["items"]) == 11
    old = combine_stories(5216, {"sr": _with_rules(report, _old_rules())})
    assert len(_card(_stack(old, day), "alsoDecided")["items"]) == 8


def test_finals_per_draft_over_both_councils():
    """Schlussabstimmungen: angenommen nur mit beiden Räten, abgelehnt mit einem Nein, sonst
    offen. Pro Rat zählt der späteste Tag."""
    d1, d2 = "2026-12-17", "2026-12-18"

    def final(vid, bid, day, council, yes=None, no=None):
        return _overall(vid, bid, day, council=council, yes=yes, no=no, vote_type="final")

    nr = [
        final(1, 1, d2, "nr"),
        final(2, 2, d2, "nr", 90, 100),  # abgelehnt
        final(4, 4, d1, "nr", 90, 100),
        final(5, 4, d2, "nr"),  # derselbe Entwurf am späteren Tag angenommen
        _vote(6, 1, f"{d2}T08:00:00", 120, 80),  # mehr Abstimmungen: Geschäft 1 zuerst
    ]
    sr = [final(11, 1, d2, "sr"), final(12, 2, d2, "sr"), final(13, 3, d2, "sr")]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1, d2], {1: [], 2: [], 4: []}),
            "sr": _report("sr", sr, [d2], {1: [], 2: [], 3: []}),
        },
    )
    for sid in ("week-3", "sofar"):
        card = _card(_stack(doc, sid), "finals")
        assert list(card) == ["type", "scope", "items", "summary"] and card["scope"] != "day"
        assert card["summary"] == {"adopted": 1, "rejected": 1, "pending": 2}
        got = {i["businessId"]: (i["result"], list(i["councils"])) for i in card["items"]}
        assert got == {
            1: ("adopted", ["nr", "sr"]),
            2: ("rejected", ["nr", "sr"]),
            3: ("pending", ["sr"]),
            4: ("pending", ["nr"]),
        }
        # Punkte: 1 mit 5.4, 2 und 4 mit 5.2, 3 mit 5.2; danach Geschäftsnummer
        assert [i["businessId"] for i in card["items"]] == [1, 2, 3, 4]
        first, second = card["items"][0], card["items"][1]
        assert list(first) == [
            "businessId", "number", "title", "draft", "businessType", "initiativeDecree",
            "councils", "result",
        ]  # fmt: skip
        assert first["initiativeDecree"] is False
        assert first["councils"]["sr"] == {
            "date": d2,
            "basis": "vote",
            "class": "adopted",
            "vote": {"yes": 30, "no": 10, "outcome": "accepted", "against": ["V"]},
        }
        assert second["councils"]["nr"]["class"] == "rejected"
        assert second["councils"]["nr"]["vote"]["against"] == ["S"]
        assert card["items"][3]["councils"]["nr"] == first["councils"]["nr"] | {"date": d2}
    # Entwürfe der Schlussentscheide stehen nicht noch einmal in «ebenfalls entschieden»
    week = _stack(doc, "week-3")
    # (am 18.12. drei Hauptentscheide: NR 1, SR 1, NR 2; am 17.12. NR 4; Geschäft 3 nur in finals)
    assert _kinds(week) == ["overview"] + ["decision"] * 3 + ["finals"]
    assert [c["businessId"] for c in week["cards"][1:4]] == [1, 2, 4]
    # Geschäft 4: Hauptentscheid am 17.12. (abgelehnt), gezeigt wird der Kandidat des 18.12.
    assert [(c["date"], c["class"]) for c in week["cards"][1:4]] == [
        (d2, "adopted"), (d2, "rejected"), (d2, "adopted"),
    ]  # fmt: skip
    assert week["cards"][3]["vote"]["id"] == "5"
    assert week["cards"][0]["decided"] == 4
    # Tagesstapel: dieselbe Karte für den Zeitraum {Tag}, nach den Hauptentscheiden. Die drei
    # übrigen Kandidaten des 18.12. (NR 4, SR 2, SR 3) stehen in finals, nicht mehr in
    # «ebenfalls entschieden».
    last = _stack(doc, d2)
    assert _kinds(last) == ["overview"] + ["decision"] * 3 + ["finals", "pattern"]
    assert [(c["council"], c["businessId"]) for c in last["cards"][1:4]] == [
        ("nr", 1), ("sr", 1), ("nr", 2),
    ]  # fmt: skip
    day_finals = _card(last, "finals")
    assert day_finals == _card(week, "finals") | {"scope": "day"}
    # am 17.12. zählt nur dieser Tag: Geschäft 4 dort abgelehnt, in der Woche offen
    first_day = _stack(doc, d1)
    assert _kinds(first_day) == ["overview", "decision", "finals", "pattern"]
    only = _card(first_day, "finals")
    assert (only["scope"], only["summary"]) == ("day", {"adopted": 0, "rejected": 1, "pending": 0})
    assert [(i["businessId"], list(i["councils"])) for i in only["items"]] == [(4, ["nr"])]
    assert only["items"][0]["councils"]["nr"]["date"] == d1
    text = json.dumps(doc, ensure_ascii=False)
    assert "meaningYes" not in text and "meaningNo" not in text


def test_finals_class_always_from_the_final_vote():
    """Die Klasse je Rat kommt in finals aus der Schlussabstimmung, auch mit amtlichem Beschluss
    mit Klasse am selben Tag. Lässt sie sich nicht bestimmen, ist sie null und zählt weder als
    angenommen noch als abgelehnt."""
    day = "2026-12-18"
    unclear = {"de": "Unklar", "fr": "Pas clair"}

    def final(vid, bid, council, yes=None, no=None, meaning=None):
        y, n = (120, 80) if council == "nr" else (30, 10)
        return _vote(vid, bid, f"{day}T{8 + bid}:00:00", yes or y, no or n, council=council,
                     vote_type="final", meaning=meaning)  # fmt: skip

    tie = final(5, 5, "nr")
    tie["result"]["outcome"] = "tie"
    nr = [
        final(1, 1, "nr"),  # amtlich «Zustimmung» am selben Tag
        final(2, 2, "nr", meaning=unclear),  # amtlich, Ja-Bedeutung unklar
        final(3, 3, "nr", meaning=unclear),
        final(4, 4, "nr", meaning=unclear),  # ohne amtlichen Beschluss: kein Kandidat
        tie,  # amtlich, Ergebnis weder angenommen noch abgelehnt
    ]
    sr = [
        final(11, 1, "sr"),
        final(12, 2, "sr"),
        final(13, 3, "sr", 10, 30),  # abgelehnt
        final(14, 4, "sr"),
        final(15, 5, "sr"),
    ]
    agreed = [_draft(1, _dec(day, "NR", AGREE))]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [day], {b: [] for b in range(1, 6)},
                          drafts={1: agreed, 2: agreed, 3: agreed, 5: agreed}),
            "sr": _report("sr", sr, [day], {b: [] for b in range(1, 6)}),
        },
    )  # fmt: skip
    # der Tag zeigt den amtlichen Beschluss wie bisher
    day_card = next(
        c for c in _stack(doc, day)["cards"] if c["type"] == "decision" and c["council"] == "nr"
    )
    assert (day_card["businessId"], day_card["basis"], day_card["class"]) == (
        1,
        "official",
        "agreed",
    )
    for sid in ("week-3", "sofar"):
        stack = _stack(doc, sid)
        finals = _card(stack, "finals")
        items = {i["businessId"]: i for i in finals["items"]}
        got = {
            b: (i["result"], {c: (v["basis"], v["class"]) for c, v in i["councils"].items()})
            for b, i in items.items()
        }
        assert got == {
            1: ("adopted", {"nr": ("vote", "adopted"), "sr": ("vote", "adopted")}),
            2: ("pending", {"nr": ("vote", None), "sr": ("vote", "adopted")}),
            3: ("rejected", {"nr": ("vote", None), "sr": ("vote", "rejected")}),
            4: ("pending", {"sr": ("vote", "adopted")}),
            5: ("pending", {"nr": ("vote", None), "sr": ("vote", "adopted")}),
        }
        assert finals["summary"] == {"adopted": 1, "rejected": 1, "pending": 3}
        assert list(items[2]["councils"]["nr"]) == ["date", "basis", "class", "vote"]
        assert items[2]["councils"]["nr"]["vote"] == {
            "yes": 120, "no": 80, "outcome": "accepted", "against": ["V"],
        }  # fmt: skip
        assert items[5]["councils"]["nr"]["vote"]["outcome"] == "tie"
        # die Karte decision desselben Entwurfs behält Klasse und Grundlage ihres Tages
        card = next(c for c in stack["cards"] if c["type"] == "decision" and c["businessId"] == 1)
        assert (card["council"], card["basis"], card["class"]) == ("nr", "official", "agreed")


def test_candidate_with_vote_of_another_draft_is_dropped():
    """Parlamentarische Initiative mit Entwurf 0 (Initiative) und 1 (Erlass): Die
    Schlussabstimmung zu Entwurf 1 ist nach der Tagesregel auch für Entwurf 0 massgeblich. Ab
    Regeln 0.20.0 entfällt Entwurf 0 als Kandidat, wenn Entwurf 1 selbst Kandidat ist: Sonst
    stünde dieselbe Abstimmung zweimal da. Eine Schlussabstimmung ohne zuordenbaren Entwurf zählt
    für jeden Entwurf."""
    day = "2026-12-18"
    pa_iv = "PARLAMENTARISCHEINIT"

    def votes(council):
        return [
            _overall(1, 1, day, council=council, vote_type="final"),  # Entwurf "1"
            _vote(2, 2, f"{day}T13:00:00", 30, 10, council=council, vote_type="final", draft=None),
        ]

    drafts = {1: [_draft(0), _draft(1)], 2: [_draft(0), _draft(1)]}
    types = {1: pa_iv, 2: pa_iv}

    def reports():
        return {
            c: _report(c, votes(c), [day], {1: [], 2: []}, drafts=drafts, types=types)
            for c in ("nr", "sr")
        }

    doc = combine_stories(5216, reports())
    for sid in (day, "week-3", "sofar"):
        stack = _stack(doc, sid)
        assert [k for k in _kinds(stack) if k != "pattern"] == ["overview", "finals"], sid
        finals = stack["cards"][1]
        got = [(i["businessId"], i["draft"]["number"], i["result"]) for i in finals["items"]]
        assert got == [(1, 1, "adopted"), (2, 0, "adopted"), (2, 1, "adopted")]
        assert finals["summary"] == {"adopted": 3, "rejected": 0, "pending": 0}
    assert _stack(doc, "week-3")["cards"][0]["decided"] == 3
    # Format bis Regeln 0.19.0: Entwurf 0 bleibt Kandidat (Datei byte-gleich wie bisher)
    old = combine_stories(5216, {c: _with_rules(r, _old_rules()) for c, r in reports().items()})
    also = _card(_stack(old, day), "alsoDecided")["items"]
    assert [(i["council"], i["businessId"], i["draft"]["number"]) for i in also] == [
        ("nr", 1, 0), ("nr", 1, 1), ("nr", 2, 0), ("nr", 2, 1),
        ("sr", 1, 0), ("sr", 1, 1), ("sr", 2, 0), ("sr", 2, 1),
    ]  # fmt: skip
    assert "finals" not in _kinds(_stack(old, day))


def test_candidate_with_vote_of_another_draft_stays_when_official_or_alone():
    """Die Regel trifft nur Kandidaten nach Abstimmung, deren anderer Entwurf selbst Kandidat ist.
    Geschäft 1: Entwurf 0 hat am Tag einen amtlichen Beschluss und bleibt (in «ebenfalls
    entschieden», nicht in finals: Die Schlussabstimmung gilt Entwurf 1). Geschäft 2: Entwurf 1
    ist kein Kandidat (Ja-Bedeutung seiner Schlussabstimmung unklar), Entwurf 0 bleibt mit der
    Gesamtabstimmung zu Entwurf 1."""
    day = "2026-12-18"
    pa_iv = "PARLAMENTARISCHEINIT"
    unclear = {"de": "Annahme der geänderten Vorlage"}
    nr = [
        _overall(1, 1, day, vote_type="final"),
        _vote(2, 2, f"{day}T13:00:00", 120, 80, vote_type="final", meaning=unclear),
        _vote(3, 2, f"{day}T14:00:00", 120, 80, vote_type="overall"),
    ]
    drafts = {
        1: [_draft(0, _dec(day, "NR", MOTION_ADOPT)), _draft(1)],
        2: [_draft(0), _draft(1)],
    }
    doc = combine_stories(
        5216,
        {"nr": _report("nr", nr, [day], {1: [], 2: []}, drafts=drafts, types={1: pa_iv, 2: pa_iv})},
    )
    stack = _stack(doc, day)
    assert _kinds(stack) == ["overview", "finals", "alsoDecided", "pattern"]
    finals = stack["cards"][1]["items"]
    assert [(i["businessId"], i["draft"]["number"]) for i in finals] == [(1, 1)]
    also = stack["cards"][2]["items"]
    assert [(i["businessId"], i["draft"]["number"], i["basis"], i["class"]) for i in also] == [
        (1, 0, "official", "adopted"),
        (2, 0, "vote", "adopted"),
    ]
    assert _stack(doc, "sofar")["cards"][0]["decided"] == 3


def test_day_stack_finals_between_whole_day_and_also_decided():
    """Tagesstapel ab Regeln 0.20.0: finals nach decision und wholeDay, vor alsoDecided. Die
    Entwürfe der Schlussentscheide fehlen in «ebenfalls entschieden», die Hauptentscheide
    bleiben, und Woche und Session rechnen mit denselben Kandidaten wie bisher."""
    day = "2026-12-18"
    accepted = {"de": "Antrag der Kommission (Annahme der Motion)"}
    nr = _many("09", 9, day, 5)  # regulär, aber kein Kandidat: Karte «ganzer Tag»
    sr = [_overall(b, b, day, council="sr", hour=f"{9 + b}", vote_type="final") for b in (1, 2, 3)]
    sr += [
        _vote(4, 4, f"{day}T14:00:00", 20, 22, council="sr", vote_type="final"),  # abgelehnt
        _vote(5, 5, f"{day}T15:00:00", 30, 10, council="sr", draft=None, meaning=accepted),
    ]

    def reports():
        return {
            "nr": _report("nr", nr, [day], {9: []}),
            "sr": _report(
                "sr",
                sr,
                [day],
                {b: [] for b in range(1, 6)},
                drafts={5: [_draft(0)]},
                types={5: "MOTION"},
            ),
        }

    doc = combine_stories(5216, reports())
    stack = _stack(doc, day)
    assert _kinds(stack) == [
        "overview", "decision", "decision", "decision", "wholeDay", "finals", "alsoDecided",
        "pattern",
    ]  # fmt: skip
    heads = [c for c in stack["cards"] if c["type"] == "decision"]
    # Hauptentscheide wie ohne die Karte: nach Punkten, Geschäft 4 ist der vierte Kandidat
    assert [(c["council"], c["businessId"], c["class"]) for c in heads] == [
        ("sr", 1, "adopted"), ("sr", 2, "adopted"), ("sr", 3, "adopted"),
    ]  # fmt: skip
    finals = _card(stack, "finals")
    assert list(finals) == ["type", "scope", "items", "summary"] and finals["scope"] == "day"
    # ohne den Nationalrat ist nichts angenommen: offen, ein Nein genügt für abgelehnt
    assert finals["summary"] == {"adopted": 0, "rejected": 1, "pending": 3}
    assert [(i["businessId"], i["result"]) for i in finals["items"]] == [
        (1, "pending"), (2, "pending"), (3, "pending"), (4, "rejected"),
    ]  # fmt: skip
    # übrig bleibt nur der Vorstoss; Geschäft 4 steht in finals
    also = _card(stack, "alsoDecided")
    assert [(i["council"], i["businessId"]) for i in also["items"]] == [("sr", 5)]
    # Woche und Session: unverändert alle fünf Entwürfe, Geschäft 4 dort ebenfalls nur in finals
    week = _stack(doc, "week-3")
    assert week["cards"][0]["decided"] == 5
    assert _card(week, "finals") == finals | {"scope": "week"}
    assert [i["businessId"] for i in _card(week, "alsoDecided")["items"]] == [5]
    # Format bis Regeln 0.19.0: keine Karte finals, Geschäft 4 in «ebenfalls entschieden»
    old = combine_stories(5216, {c: _with_rules(r, _old_rules()) for c, r in reports().items()})
    old_stack = _stack(old, day)
    assert _kinds(old_stack) == [
        "overview", "decision", "decision", "decision", "wholeDay", "alsoDecided", "pattern",
    ]  # fmt: skip
    assert [i["businessId"] for i in _card(old_stack, "alsoDecided")["items"]] == [4, 5]


def _titled(number, de=None, fr=None, it=None, *decisions):
    return _draft(number, *decisions) | {"title": {"de": de, "fr": fr, "it": it}}


def test_initiative_decree_from_the_draft_title():
    """Beschluss zu einer Volksinitiative: Muster am Anfang des Titels des Entwurfs (de, fr oder
    it, Leerraum zu einem Leerzeichen, Gross/klein egal). Gegenentwürfe, Gesetze, der Entwurf 0
    mit dem Titel des Geschäfts und Vorstösse nie. Feld direkt nach businessType in decision,
    alsoDecided und finals aller Stapel; im Format bis 0.19.0 gibt es das Feld nicht."""
    day = "2026-12-18"
    drafts = {
        1: [
            _titled(0, "«Für X (X-Initiative)». Volksinitiative"),
            _titled(1, "Bundesbeschluss über die Volksinitiative «Für X (X-Initiative)»"),
            _titled(2, "Bundesbeschluss über den Gegenentwurf zur Volksinitiative «Für X»"),
        ],
        # nur französisch, mit geschütztem Leerzeichen, doppeltem Leerzeichen und Grossbuchstaben
        2: [_titled(1, None, " Arrêté\u00a0fédéral  RELATIF à l\u2019initiative populaire «Y»")],
        # nur italienisch, mit geradem Apostroph
        3: [_titled(1, None, None, "Decreto federale sull'iniziativa popolare federale «Z»")],
        4: [_titled(1, "Kernenergiegesetz (Indirekter Gegenvorschlag zur Volksinitiative «V»)")],
        5: [_draft(1) | {"title": None}],
        6: [_titled(1, "Botschaft zur Volksinitiative «W»")],
        7: [_titled(1, "Bundesbeschluss zur Volksinitiative «U»", None, None,
                    _dec(day, "NR", MOTION_ADOPT))],
        8: [_titled(1, "Bundesbeschluss über die Eidgenössische Volksinitiative «T»")],
    }  # fmt: skip
    nr = [
        _overall(10, 1, day, hour="08"),
        _vote(11, 1, f"{day}T08:30:00", 120, 80, vote_type="overall", draft="2"),
        _vote(12, 1, f"{day}T08:40:00", 120, 80, vote_type="overall", draft="0"),
    ]
    nr += [_overall(20 + b, b, day, hour=f"{7 + b}", vote_type="final") for b in (2, 3)]
    nr += [_overall(20 + b, b, day, hour=f"{7 + b}") for b in (4, 5, 6, 8)]
    nr += [_vote(27, 7, f"{day}T16:00:00", 120, 80)]

    def reports():
        return {
            "nr": _report(
                "nr", nr, [day], {b: [] for b in drafts}, drafts=drafts, types={7: "MOTION"}
            )
        }

    doc = combine_stories(5216, reports())
    want = {
        (1, 0): False, (1, 1): True, (1, 2): False, (2, 1): True, (3, 1): True, (4, 1): False,
        (5, 1): False, (6, 1): True, (7, 1): False, (8, 1): True,
    }  # fmt: skip
    for stack in doc["stacks"]:
        got = {}
        for card in stack["cards"]:
            if card["type"] == "decision":
                items = [card]
            elif card["type"] in ("alsoDecided", "finals"):
                items = card["items"]
            else:
                continue
            for i in items:
                keys = list(i)
                assert keys[keys.index("businessType") + 1] == "initiativeDecree", stack["id"]
                key = (i["businessId"], i["draft"]["number"])
                assert got.setdefault(key, i["initiativeDecree"]) is i["initiativeDecree"]
        assert got == want, stack["id"]
    stack = _stack(doc, day)
    assert {c["type"] for c in stack["cards"]} >= {"decision", "finals", "alsoDecided"}
    also = _card(stack, "alsoDecided")["items"][0]
    assert list(also) == [
        "council", "businessId", "number", "title", "draft", "businessType", "initiativeDecree",
        "basis", "class", "yesMeans", "vote",
    ]  # fmt: skip
    # die Muster stehen nicht im Kopf, nur die Zahlenwerte der Regeln
    assert "initiativeDecreePatterns" not in doc["rules"]
    # Format bis Regeln 0.19.0: kein Feld
    old = combine_stories(5216, {c: _with_rules(r, _old_rules()) for c, r in reports().items()})
    assert "initiativeDecree" not in json.dumps(old)


def test_status_next_step():
    """Stand am letzten Tag des Zeitraums mit nächstem Schritt aus Sicht des Rats, der zuletzt
    entschieden hat."""
    d1, d2 = "2026-12-01", "2026-12-09"
    drafts = {
        1: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, "SR", DIFF))],
        2: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, "SR", ADOPT))],
        3: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, None, ADOPT))],
        4: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, "SR", DEBATE))],
        5: [_draft(1, _dec(d1, "NR", ADOPT), _dec("2026-12-10", "SR", AGREE))],
    }
    nr = [_overall(b, b, d1, hour=f"{9 + b}") for b in range(1, 6)]
    sr = [_vote(20, 9, f"{d2}T09:00:00", 30, 10, council="sr")]
    doc = combine_stories(
        5216,
        {
            "nr": _report("nr", nr, [d1], {b: [] for b in range(1, 6)}, drafts=drafts),
            "sr": _report("sr", sr, [d2], {9: []}),
        },
    )

    def status(sid):
        cards = _stack(doc, sid)["cards"]
        found = {c["businessId"]: c["status"] for c in cards if c["type"] == "decision"}
        for c in cards:
            if c["type"] == "alsoDecided":
                found |= {i["businessId"]: i["status"] for i in c["items"]}
        return found

    week = {"class": "adopted", "council": "nr", "date": d1, "nextStep": "otherCouncil"}
    assert status("week-1") == {b: week for b in range(1, 6)}
    assert status("sofar") == {
        1: {"class": "difference", "council": "sr", "date": d2, "nextStep": "backToOther"},
        # beide Räte haben beschlossen: kein nächster Schritt
        2: {"class": "adopted", "council": "sr", "date": d2, "nextStep": None},
        # Beschluss ohne Rat: kein nächster Schritt
        3: {"class": "adopted", "council": None, "date": d2, "nextStep": None},
        # Beschluss ohne Klasse und Beschluss nach dem letzten Tag zählen nicht
        4: week,
        5: week,
    }
    # die zweite Woche hat Sitzungstag und Abstimmung, aber keinen Kandidaten
    empty = _stack(doc, "week-2")
    assert _kinds(empty) == ["overview"]
    assert (empty["cards"][0]["decided"], empty["cards"][0]["headlines"]) == (0, [])
    assert empty["cards"][0]["councils"] == {
        "nr": {"sitting": False, "days": 0, "votes": 0},
        "sr": {"sitting": True, "days": 1, "votes": 1},
    }
    assert _ids(doc) == [d2, d1, "week-2", "week-1", "sofar"]


def test_older_rules_keep_the_old_format():
    """Berichte mit Regeln vor 0.20.0 (ohne max_week_decisions): keine Wochen, Stapel «bisher»
    mit sessionDecisions, «ebenfalls entschieden» mit Obergrenze, Stand ohne nächsten Schritt."""
    d1, d2 = "2026-12-01", "2026-12-10"
    nr = _many("08", 1, d1, 3, start_id=10) + [
        _vote(1, 1, f"{d1}T09:00:00", 120, 80, vote_type="overall"),
        _vote(2, 1, f"{d1}T09:10:00", 190, 5, vote_type="overall", draft="2",
              groups={"S": (40, 0), "G": (20, 0), "V": (60, 0)}),
        _vote(3, 1, f"{d1}T09:20:00", 190, 5, vote_type="overall", draft="3",
              groups={"S": (40, 0), "G": (20, 0), "V": (60, 0)}),
    ]  # fmt: skip
    sr = [_vote(2, 1, f"{d2}T09:00:00", 30, 10, council="sr", vote_type="overall")]
    drafts = {
        1: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, "SR", DIFF)),
            _draft(2, _dec(d1, "NR", ADOPT)), _draft(3, _dec(d1, "NR", ADOPT))]
    }  # fmt: skip
    rules = _old_rules(max_also=1)
    reports = {
        "nr": _with_rules(_report("nr", nr, [d1, d2], {1: ["finance"]}, drafts=drafts), rules),
        "sr": _with_rules(_report("sr", sr, [d1, d2], {1: ["health"]}, drafts=drafts), rules),
    }
    doc = combine_stories(5216, reports)
    assert doc["rulesVersion"] == "0.19.0"
    assert (doc["rules"]["maxAlso"], doc["rules"]["maxSessionDecisions"]) == (1, 8)
    assert "maxWeekDecisions" not in doc["rules"]
    assert _ids(doc) == [d2, d1, "sofar"]
    assert all("week" not in s for s in doc["stacks"])
    # zwei übrige Entwürfe, max_also 1
    assert len(_card(_stack(doc, d1), "alsoDecided")["items"]) == 1
    s = _stack(doc, "sofar")
    assert _kinds(s) == ["overview", "sessionDecisions", "pattern"]
    items = s["cards"][1]["items"]
    # derselbe Entwurf zweimal Hauptentscheid: ein Eintrag (NR 5.6 Punkte vor SR 4.2)
    assert len(items) == 1
    assert (items[0]["council"], items[0]["date"], items[0]["class"]) == ("nr", d1, "adopted")
    assert items[0]["status"] == {"class": "difference", "council": "sr", "date": d2}
    assert all(c["scope"] == "sofar" for c in s["cards"])
    assert list(s["cards"][0]) == ["type", "scope", "sittingDay", "week", "weeks", "councils"]
    assert s["cards"][0]["councils"] == {"nr": {"sitting": True}, "sr": {"sitting": True}}
    # dieselben Berichte mit den aktuellen Regeln: neues Format
    for r in reports.values():
        del r["source"]["rules"]
    new = combine_stories(5216, reports)
    assert _ids(new) == [d2, d1, "week-2", "week-1", "sofar"]
    assert "sessionDecisions" not in _kinds(_stack(new, "sofar"))
    assert new["rulesVersion"] == load_rules().version


def _patterns():
    band = {"min": 0.2, "max": 0.4, "median": 0.3, "sessions": ["nr-5214", "nr-5215"],
            "basis": "legislature", "position": "within"}  # fmt: skip
    return {
        "items": [
            {"index": 0, "majority": ["S", "G"], "others": ["V"], "scale": band},
            {"index": 1, "majority": ["V"], "others": ["G", "S"], "scale": band},
        ]
    }


def test_pattern_so_far_minimum_tie_and_band():
    d1, d2 = "2026-12-01", "2026-12-02"
    nr = [_vote(i, 1, f"{d1}T09:{i:02d}:00", 120, 80, pattern=i % 2) for i in range(4)] + [
        _vote(100 + i, 1, f"{d2}T09:{i:02d}:00", 120, 80, pattern=1) for i in range(6)
    ]
    doc = combine_stories(
        5216,
        {"nr": _report("nr", nr, [d1, d2], {1: []}, patterns=_patterns(), min_votes=10)},
    )
    early = next(c for c in _stack(doc, d1)["cards"] if c["type"] == "pattern")["councils"]["nr"]
    assert early["counted"] == 4 and early["belowMinimum"] is True
    assert early["top"]["index"] == 0 and early["top"]["tie"] is True
    assert early["top"]["share"] is None and early["top"]["scale"] is None
    late = next(c for c in _stack(doc, d2)["cards"] if c["type"] == "pattern")["councils"]["nr"]
    assert late["top"]["index"] == 1 and late["top"]["count"] == 8
    assert late["top"]["share"] == 0.8
    assert late["top"]["scale"]["value"] == 0.8 and late["top"]["scale"]["position"] == "above"
    assert late["top"]["scale"]["sessions"] == 2


def test_written_deterministic_and_old_removed(tmp_path):
    day = "2026-12-10"
    nr = _report("nr", _many("09", 1, day, 5), [day], {1: ["finance"]})
    (tmp_path / "nr-5216.json").write_text(json.dumps(nr), encoding="utf-8")
    (tmp_path / "stories-5100.json").write_text("{}", encoding="utf-8")
    (tmp_path / "stories-notes.json").write_text("{}", encoding="utf-8")
    write_combined(tmp_path)
    first = (tmp_path / "stories-5216.json").read_bytes()
    assert not (tmp_path / "stories-5100.json").exists()
    assert (tmp_path / "stories-notes.json").exists()
    write_combined(tmp_path)
    assert (tmp_path / "stories-5216.json").read_bytes() == first
    doc = json.loads(first)
    assert doc["kind"] == "stories" and doc["rules"]["quietBelow"] == 5
    assert doc["rules"]["maxDecisions"] == 3 and "minDayCards" not in doc["rules"]
    assert [s["id"] for s in doc["stacks"]] == [day, "week-2", "sofar"]
    assert doc["councils"]["nr"]["seats"]["other"] == 80


def test_no_stories_without_sitting_days(tmp_path):
    day = "2026-12-10"
    nr = _report("nr", _many("09", 1, day, 5), [day], {1: []})
    del nr["sittingDays"]
    (tmp_path / "nr-5216.json").write_text(json.dumps(nr), encoding="utf-8")
    assert "stories-5216.json" not in combine(tmp_path)
