"""Stand heute je Entwurf (docs/methode.md, «Stand heute je Vorlage und Vorstoss»)."""

import re

import pytest

from pipeline.config import load_rules
from pipeline.export.stand import STATES, StandRules, business_stand, needs_refresh

RULES = StandRules.load(load_rules())
BRG, PAG = "GESCHAEFTDESBUNDESRA", "GESCHAEFTDESPARLAMEN"
PA_IV, KT_IV = "PARLAMENTARISCHEINIT", "STANDESINITIATIVE"
LAW = "Bundesgesetz über  den Versuch"
DECREE = "Bundesbeschluss über den Kredit"
POPULAR = "Bundesbeschluss über die Volksinitiative «Für einen Versuch»"
RULES_OF_COUNCIL = "Geschäftsreglement des Nationalrates (GRN)"
POPULAR_LAW = "Bundesgesetz zur Umsetzung der Volksinitiative «Für einen Versuch»"
COUNTER = "Bundesbeschluss über den Versuch (Gegenentwurf zur Volksinitiative «Für einen Versuch»)"


def _draft(sequence: str, number=1, title=DECREE):
    """«N027 S013»: Beschlüsse in Folge, Rat (N, S, ? = ohne Rat) und letzte drei Ziffern."""
    councils = {"N": "NR", "S": "SR", "?": None}
    return {
        "number": number,
        "title": {"de": title, "fr": None, "it": None},
        "firstCouncil": "NR",
        "decisions": [
            {"date": f"2026-01-{i:02d}", "council": councils[x[0]], "key": f"1101{x[1:]}"}
            for i, x in enumerate(sequence.split(), 1)
        ],
    }


def _business(code, *drafts, settled=False, title="Geschäft"):
    status = "Erledigt" if settled else "In Kommission des Nationalrats"
    return {
        "type": {"code": code},
        "title": {"de": title},
        "status": {"de": status},
        "drafts": list(drafts),
    }


def _one(code, sequence, *, settled=False, number=1, title=DECREE):
    entries, conflicts = business_stand(
        _business(code, _draft(sequence, number, title), settled=settled), RULES
    )
    assert len(entries) <= 1
    if not entries:
        return ("conflict",) if conflicts else None
    e = entries[0]
    assert e["number"] == number
    assert e["state"] in STATES
    assert (e["next"] is not None) == (e["state"] == "open")
    return e["state"], e["reason"], e["next"], int(e["date"][-2:])


BILLS = [
    # Schlussabstimmungen
    ("N029 S065 S019 N009", LAW, True, ("failed", "finalRejected", None, 4)),
    ("N029 S065 N019 S019", LAW, False, ("decided", "finalAccepted", None, 4)),
    ("N029 S065 N014 N019 S019", LAW, False, ("decided", "finalAccepted", None, 5)),
    ("N029 S065 N019 S019", POPULAR, True, ("recommendation", "finalAccepted", None, 4)),
    ("N029 S065 N019 S019", COUNTER, True, ("decided", "finalAccepted", None, 4)),
    ("N029 S065 N019 S009", POPULAR, True, None),
    ("N029 S065 N019", LAW, False, ("open", "finalVoteOnce", "finalVote", 3)),
    ("N029 S065 N019", LAW, True, ("conflict",)),
    # nur ein Rat zuständig (Geschäftsreglement)
    ("N029 N019", LAW, False, ("decided", "oneCouncil", None, 2)),
    # einig ohne Schlussabstimmung
    ("N029 S065", DECREE, True, ("decided", "agreed", None, 2)),
    ("N029 S065", DECREE, False, ("agreed", "agreed", None, 2)),
    ("N029 S065", LAW, False, ("open", "awaitingFinalVote", "finalVote", 2)),
    ("N029 S065", "Tierschutzgesetz (TSchG)", False, ("open", "awaitingFinalVote", "finalVote", 2)),
    ("N029 S065", LAW, True, None),
    ("N029 S065", POPULAR, True, None),
    ("N027 S013 N028 S028", DECREE, True, ("decided", "agreed", None, 4)),
    ("N027 S013 S028 N028", DECREE, False, ("agreed", "agreed", None, 4)),
    # Antrag der Einigungskonferenz kann nach einer Ablehnung auf Ablehnung lauten
    ("S029 N056 S013 N013 S028 N028", DECREE, True, None),
    # Zustimmung zur Ablehnung und zur Rückweisung
    ("S029 N056 S065", DECREE, False, ("failed", "rejected", None, 3)),
    ("N058 S065", LAW, False, None),
    ("N013 S058 N013 S065", LAW, False, None),
    ("S061 N061 S027 N065", DECREE, False, ("agreed", "agreed", None, 4)),
    ("S065", DECREE, False, None),
    # Differenzen
    ("N027 S013", LAW, False, ("open", "difference", "NR", 2)),
    ("N027 S013 N043", LAW, False, ("open", "difference", "SR", 3)),
    # Abweichung vom Entwurf, der andere Rat hat noch nicht beschlossen
    ("N013", LAW, False, ("open", "acceptedOnce", "SR", 1)),
    ("N022 N013", LAW, False, ("open", "acceptedOnce", "SR", 2)),
    # Einigungskonferenz nach drei Beratungen in jedem Rat, die erste zählt mit
    ("N027 S013 N013 S013 N013", LAW, False, ("open", "difference", "SR", 5)),
    ("N027 S013 N013 S013 N013 S013", LAW, False, ("open", "difference", "conciliation", 6)),
    ("S013 N013 S013 N043 S043 N043", LAW, False, ("open", "difference", "conciliation", 6)),
    ("N027 S013 N013 S013 N013 S013", LAW, True, ("conflict",)),
    # zwei Beschlüsse nacheinander sind eine Beratung, die Rückweisung ist keine
    ("N027 N013 S013 N013 N013 S013", LAW, False, ("open", "difference", "NR", 6)),
    ("S027 N059 S013 N013 S013 N013", LAW, False, ("open", "difference", "SR", 6)),
    # nur mit der Ablehnung drei Beratungen: unklar
    ("N007 S013 N013 S013 N013 S013", LAW, False, None),
    # Eintreten nach Nichteintreten des anderen Rats (22.025), sonst Verfahren
    ("N027 S056 N041", LAW, False, ("open", "difference", "SR", 3)),
    ("N027 S056 N041 S056", LAW, True, ("failed", "rejected", None, 4)),
    ("N041", LAW, False, None),
    ("N027 S041", LAW, False, ("open", "acceptedOnce", "SR", 1)),
    ("N027 S056 S041", LAW, False, ("open", "rejectedOnce", "NR", 2)),
    # Erlass eines einzigen Rats: nie der andere Rat
    ("N029", RULES_OF_COUNCIL, False, ("open", "awaitingFinalVote", "finalVote", 1)),
    ("N029", RULES_OF_COUNCIL, True, ("conflict",)),
    ("N013", RULES_OF_COUNCIL, False, None),
    ("N056", RULES_OF_COUNCIL, False, None),
    ("N029 N019", RULES_OF_COUNCIL, True, ("decided", "oneCouncil", None, 2)),
    # Bundesgesetz zur Umsetzung einer Volksinitiative ist ein gewöhnlicher Erlass
    ("N029 S065 N019 S019", POPULAR_LAW, True, ("decided", "finalAccepted", None, 4)),
    ("N029 S065 N019 S009", POPULAR_LAW, True, ("failed", "finalRejected", None, 4)),
    ("N027 S013 N028", LAW, False, ("open", "conciliation", "SR", 3)),
    ("S013 N013 S028 N006", LAW, True, ("failed", "conciliationRejected", None, 4)),
    ("S013 N013 S028 N006", LAW, False, None),
    ("S013 N013 S028 N006", "Bundesbeschluss Ia über den Voranschlag 2027", True, None),
    # Annahme in einem Rat
    ("N029", LAW, False, ("open", "acceptedOnce", "SR", 1)),
    ("S027 N022 N045", LAW, False, ("open", "acceptedOnce", "NR", 1)),
    ("N029 S056 N029", LAW, False, ("open", "acceptedOnce", "SR", 3)),
    ("S029 N029", LAW, False, None),
    ("N029", LAW, True, ("conflict",)),
    # Ablehnung, Nichteintreten
    ("N029 S056 N056", LAW, False, ("failed", "rejected", None, 3)),
    ("N056", DECREE, True, ("failed", "rejected", None, 1)),
    ("N029 S056", LAW, False, ("open", "rejectedOnce", "NR", 2)),
    ("S007", DECREE, False, ("open", "rejectedOnce", "NR", 1)),
    ("N056", "Bundesbeschluss (Entwurf der Minderheit der FK-N)", False, None),
    ("N027 S056 N013 S056", LAW, False, None),
    ("S056", POPULAR, False, None),
    # Abschreibung, Freitext, Sistierung, unbekannter Schlüssel
    ("N010 S010", DECREE, False, ("failed", "writtenOff", None, 2)),
    ("N010", DECREE, False, None),
    ("N029 S014", LAW, False, None),
    ("N029 S061", LAW, False, None),
    ("N029 S999", LAW, False, None),
    ("?029", LAW, False, None),
]


@pytest.mark.parametrize(("sequence", "title", "settled", "expected"), BILLS)
def test_bills(sequence, title, settled, expected):
    assert _one(BRG, sequence, title=title, settled=settled) == expected


def test_final_rejection_names_councils():
    """Referenz 26.051 V1 bis V4: SR war dafür, NR lehnte ab."""
    seqs = ["S027 N065 S019 N009", "S029 N065 S019 N009", "S027 N065 S019 N019", "N056"]
    drafts = [_draft("", 0)] + [_draft(s, i) for i, s in enumerate(seqs, 1)]
    entries, conflicts = business_stand(_business(BRG, *drafts, settled=True), RULES)
    assert conflicts == 0
    assert [(e["number"], e["state"]) for e in entries] == [
        (1, "failed"), (2, "failed"), (3, "decided"), (4, "failed"),
    ]  # fmt: skip
    assert entries[0] == {
        "number": 1, "state": "failed", "reason": "finalRejected", "next": None,
        "date": "2026-01-04", "rejectedBy": ["NR"], "acceptedBy": ["SR"],
    }  # fmt: skip
    assert "rejectedBy" not in entries[3]


MOTIONS = [
    ("N002", False, ("failed", "rejected", None, 1)),
    ("N015 S002", False, ("failed", "rejected", None, 2)),
    ("N015", False, ("open", "acceptedOnce", "SR", 1)),
    ("N015", True, ("conflict",)),
    ("N015 S015", False, ("mandate", "accepted", None, 2)),
    # nach der Überweisung abgeschrieben oder erledigt
    ("N015 S015 S011 N011", True, ("closed", "writtenOff", None, 4)),
    ("N015 S015 S011 N011", False, ("closed", "writtenOff", None, 4)),
    ("N015 S015 S011", False, ("mandate", "accepted", None, 2)),
    ("N015 S015 S011 S011", False, ("mandate", "accepted", None, 2)),
    ("N015 S015 S011", True, ("closed", "writtenOff", None, 3)),
    ("N015 S015", True, ("closed", "settled", None, 2)),
    ("N015 S015 S011 N011 S048", False, ("mandate", "accepted", None, 2)),
    ("N015 S015 S011 N048 N011", True, ("closed", "writtenOff", None, 5)),
    ("N015 S020 N065 S011 N011", False, ("closed", "writtenOff", None, 5)),
    ("N032 S011 N011", False, ("closed", "writtenOff", None, 3)),
    ("S015 N015 S059", False, ("mandate", "accepted", None, 2)),
    ("S015 N016", False, ("mandate", "accepted", None, 2)),
    ("S020", False, ("open", "acceptedOnce", "NR", 1)),
    ("N015 S020", False, ("open", "amended", "NR", 2)),
    ("N015 S020 N065", False, ("mandate", "accepted", None, 3)),
    ("N015 S020 N043", False, ("open", "difference", "SR", 3)),
    ("N015 S020 N043 S002", False, ("failed", "rejected", None, 4)),
    ("N015 S020 N014 S065", False, ("mandate", "accepted", None, 4)),
    ("N032", False, ("mandate", "accepted", None, 1)),
    ("N014 S015", False, None),
    ("N015 S014", False, None),
    ("N015 S061 N061", False, None),
    ("N059", True, None),
    ("N024 N069", False, None),
]


@pytest.mark.parametrize(("sequence", "settled", "expected"), MOTIONS)
def test_motions(sequence, settled, expected):
    assert _one("MOTION", sequence, settled=settled, number=0) == expected


def test_postulates():
    assert _one("POSTULAT", "N015") == ("mandate", "accepted", None, 1)
    assert _one("POSTULAT", "N015", settled=True) == ("closed", "settled", None, 1)
    assert _one("POSTULAT", "N015 N011", settled=True) == ("closed", "writtenOff", None, 2)
    assert _one("POSTULAT", "N015 N011") == ("closed", "writtenOff", None, 2)
    assert _one("POSTULAT", "N015 N011 N048") == ("mandate", "accepted", None, 1)
    assert _one("POSTULAT", "S002") == ("failed", "rejected", None, 1)
    assert _one("POSTULAT", "N014") is None


INITIATIVES = [
    # Nach «Folge gegeben» ist immer eine Kommission am Zug
    (PA_IV, "N044", False, ("open", "followUp", "committee", 1)),
    (KT_IV, "S044 N044", False, ("open", "followUp", "committee", 2)),
    (PA_IV, "N044 S065", False, ("open", "followUp", "committee", 2)),
    (KT_IV, "S051 N044", False, ("open", "followUpDisputed", "SR", 2)),
    (PA_IV, "N044", True, ("conflict",)),
    # Keine Folge: Bei der parlamentarischen Initiative genügt ein Rat
    (PA_IV, "N051", False, ("failed", "noFollowUp", None, 1)),
    (PA_IV, "N044 S052", False, ("failed", "noFollowUp", None, 2)),
    (KT_IV, "S051", False, ("open", "noFollowUpOnce", "NR", 1)),
    (KT_IV, "S051 N051", False, ("failed", "noFollowUp", None, 2)),
    (KT_IV, "S051 N044 S051", False, ("failed", "noFollowUp", None, 3)),
    (KT_IV, "S044 N051", False, None),
    ("PETITION", "N051", False, ("open", "noFollowUpOnce", "SR", 1)),
    ("PETITION", "N051", True, ("failed", "noFollowUp", None, 1)),
    ("PETITION", "N051 S051", False, ("failed", "noFollowUp", None, 2)),
    # Abschreibung; «Keine Abschreibung» hebt sie auf
    (PA_IV, "N014 N010", False, ("failed", "writtenOff", None, 2)),
    (KT_IV, "S010", False, None),
    (KT_IV, "S010 N010", False, ("failed", "writtenOff", None, 2)),
    (KT_IV, "N010 S048", True, None),
    (PA_IV, "N044 N014", False, None),
]


@pytest.mark.parametrize(("code", "sequence", "settled", "expected"), INITIATIVES)
def test_initiatives_and_petitions(code, sequence, settled, expected):
    assert _one(code, sequence, settled=settled, number=0) == expected


def test_initiative_with_bill():
    """Entwurf ab Nummer 1: Regeln der Vorlagen, die Vorprüfung hat dann keinen Stand mehr."""
    b = _business(PA_IV, _draft("N044", 0), _draft("N029 S056", 1, LAW))
    assert [(e["number"], e["reason"]) for e in business_stand(b, RULES)[0]] == [
        (1, "rejectedOnce")
    ]
    b = _business(PA_IV, _draft("N044", 0), _draft("", 1, LAW))
    assert [e["number"] for e in business_stand(b, RULES)[0]] == [0]
    # Erstrat lehnt den Entwurf ab: meist das Ende, darum offen nie behaupten
    assert _one(PA_IV, "N056", title=LAW) is None


def test_other_types_and_missing_fields():
    assert _one(PAG, "N015", settled=True) == ("decided", "oneCouncil", None, 1)
    assert _one(PAG, "N015") is None
    assert _one("INTERPELLATION", "N042", settled=True) is None
    assert business_stand({}, RULES) == ([], 0)
    assert (
        business_stand({"type": None, "status": None, "drafts": [_draft("N015")]}, RULES)[0] == []
    )


def test_title_falls_back_to_business():
    d = _draft("N029 S065") | {"title": None}
    entries, _ = business_stand(_business(BRG, d, title=LAW), RULES)
    assert entries[0]["next"] == "finalVote"


def test_needs_refresh():
    package = _draft("", 0)
    assert needs_refresh(_business("MOTION", _draft("N015", 0)), RULES)
    assert not needs_refresh(_business("MOTION", _draft("N015 S015", 0)), RULES)
    assert not needs_refresh(_business("MOTION", _draft("N015 S015 S011 N011", 0)), RULES)
    assert not needs_refresh(_business("MOTION", _draft("N015", 0), settled=True), RULES)
    assert needs_refresh(_business("MOTION", _draft("N014", 0)), RULES)  # ohne Stand
    assert needs_refresh(_business("MOTION"), RULES)
    assert needs_refresh(_business(BRG, package, _draft("N029 S065")), RULES)  # einig
    done = _draft("N029 S065 N019 S019")
    assert not needs_refresh(_business(BRG, package, done), RULES)
    assert needs_refresh(_business(BRG, package, done, _draft("N029 S061", 2)), RULES)


def test_rules_block():
    """Jeder Schlüssel genau einmal, Codes im Format der Stammdaten."""
    s = load_rules().get("stand")
    keys = [k for ks in s["decision_classes"].values() for k in ks]
    keys += s["procedural_keys"] + s["entry_keys"]
    assert len(keys) == len(set(keys))
    assert all(re.fullmatch(r"1101\d{3}", k) for k in keys)
    assert set(s["amended_keys"]) <= set(s["decision_classes"]["accept"])
