"""Session-Stories (monitor combine, export/stories.py, methode.md «Session-Stories»).

Seit Regeln 0.15.0: amtliche Entscheide pro Entwurf statt Themenfelder."""

import json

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


def test_sofar_session_decisions_with_status():
    d1, d2 = "2026-12-01", "2026-12-10"
    nr = _many("08", 1, d1, 3, start_id=10) + [
        _vote(1, 1, f"{d1}T09:00:00", 120, 80, vote_type="overall")
    ]
    sr = [_vote(2, 1, f"{d2}T09:00:00", 30, 10, council="sr", vote_type="overall")]
    drafts = {1: [_draft(1, _dec(d1, "NR", ADOPT), _dec(d2, "SR", DIFF))]}
    doc = _two(nr, sr, d2, nr_drafts=drafts, sr_drafts=drafts, days=[d1, d2])
    s = _stack(doc, "sofar")
    assert _kinds(s) == ["overview", "sessionDecisions", "pattern"]
    items = s["cards"][1]["items"]
    # derselbe Entwurf zweimal Hauptentscheid: ein Eintrag (NR 4.8 Punkte vor SR 4.2)
    assert len(items) == 1
    assert (items[0]["council"], items[0]["date"], items[0]["class"]) == ("nr", d1, "adopted")
    assert items[0]["status"] == {"class": "difference", "council": "sr", "date": d2}
    assert all(c["scope"] == "sofar" for c in s["cards"])
    assert "headlines" not in s["cards"][0]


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
    assert doc["councils"]["nr"]["seats"]["other"] == 80


def test_no_stories_without_sitting_days(tmp_path):
    day = "2026-12-10"
    nr = _report("nr", _many("09", 1, day, 5), [day], {1: []})
    del nr["sittingDays"]
    (tmp_path / "nr-5216.json").write_text(json.dumps(nr), encoding="utf-8")
    assert "stories-5216.json" not in combine(tmp_path)
