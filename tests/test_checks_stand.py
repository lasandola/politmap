"""Stand heute je Vorlage und Vorstoss (checks/stand.py, Teil in checks/combined.py).

Die erwarteten Werte stehen von Hand nach docs/methode.md, Abschnitt «Stand heute je Vorlage und
Vorstoss», nicht aus dem Code. Jede Kennung hat eine Mutationsprobe. Erfundene Daten.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from test_checks_combined import (
    _entry,
    _load,
    _mutate,
    _report,
    _set,
    _t,
    _vote,
    _write,
    check,
    write_derived,
)

from checks.config import load_rules
from checks.findings import Findings
from checks.stand import StandRules, business_stand, compact
from checks.verify import latest_session_files, load_exports, run

RULES = StandRules(load_rules().raw["stand"])
KEYS = {
    "yes": "1101019", "no": "1101009", "accept": "1101015", "amend": "1101020",
    "agree": "1101065", "diff": "1101013", "insist": "1101043", "conc": "1101028",
    "conc_no": "1101006", "reject": "1101002", "follow": "1101044", "nofollow": "1101051",
    "off": "1101010", "part": "1101011", "kept": "1101048", "def": "1101032", "back": "1101059",
    "text": "1101014", "enter": "1101041", "new": "1199999",
}  # fmt: skip
BILL, PI, STI = "GESCHAEFTDESBUNDESRA", "PARLAMENTARISCHEINIT", "STANDESINITIATIVE"
LAW = "Bundesgesetz über Beispiele"
DECREE = "Bundesbeschluss über Beispiele"
VI = "Bundesbeschluss über die Volksinitiative «Beispiel»"
VI_LAW = "Bundesgesetz über die Umsetzung der Volksinitiative «Beispiel»"
RULES_OF_COUNCIL = "Geschäftsreglement des Nationalrates (Beispiel)"
DONE = {"de": " Erledigt ", "fr": "Liquidé", "it": "Liquidato"}


def _draft(steps: str, number=1, title: str | None = DECREE) -> dict:
    """steps: «N:accept S:agree», ein Beschluss pro Tag ab 1.1.2026; X = ohne Rat."""
    decisions = [
        {"date": f"2026-01-{i:02d}", "council": {"N": "NR", "S": "SR", "X": None}[c],
         "key": KEYS[k], "name": _t(k)}
        for i, (c, k) in enumerate((x.split(":") for x in steps.split()), 1)
    ]  # fmt: skip
    return {"number": number, "title": None if title is None else _t(title),
            "firstCouncil": None, "decisions": decisions}  # fmt: skip


def _stand(code: str, *drafts: dict, done: bool = False, title: str = "Beispiel") -> list[dict]:
    business = {"title": _t(title), "type": {"code": code, "label": _t("x")},
                "status": DONE if done else _t("In Beratung"), "drafts": list(drafts)}  # fmt: skip
    return business_stand(business, RULES)[0]


# (Typ, Beschlüsse, Titel, Erledigt, erwartet als «state/reason/next/Tag» oder None)
CASES = [
    # Motion 1 bis 6
    ("MOTION", "N:accept S:reject", None, False, "failed/rejected/-/2"),
    ("MOTION", "N:accept S:def S:enter", None, False, "mandate/accepted/-/2"),
    ("MOTION", "N:accept S:agree", None, False, "mandate/accepted/-/2"),
    ("MOTION", "N:accept S:accept", None, False, "mandate/accepted/-/2"),
    ("MOTION", "N:accept S:amend", None, False, "open/amended/NR/2"),
    ("MOTION", "N:accept S:amend N:accept", None, False, "mandate/accepted/-/3"),
    ("MOTION", "N:accept N:text", None, False, None),
    ("MOTION", "N:text N:accept", None, False, None),
    ("MOTION", "N:accept N:new", None, False, None),  # neuer Schlüssel ist unclear
    ("MOTION", "N:accept S:amend N:insist", None, False, "open/difference/SR/3"),
    ("MOTION", "S:accept", None, False, "open/acceptedOnce/NR/1"),
    ("MOTION", "S:amend", None, False, "open/acceptedOnce/NR/1"),
    ("MOTION", "S:accept", None, True, None),  # Widerspruch: offen, aber erledigt
    ("MOTION", "N:enter X:accept", None, False, None),  # kein Beschluss bleibt
    ("MOTION", "N:reject S:enter", None, False, "failed/rejected/-/1"),
    # Überwiesen, danach abgeschrieben oder erledigt
    ("MOTION", "N:accept S:accept", None, True, "closed/settled/-/2"),
    ("MOTION", "N:accept S:accept N:off", None, False, "mandate/accepted/-/2"),
    ("MOTION", "N:accept S:accept N:off N:off", None, False, "mandate/accepted/-/2"),
    ("MOTION", "N:accept S:accept N:off", None, True, "closed/writtenOff/-/3"),
    ("MOTION", "N:accept S:accept N:off S:part", None, False, "closed/writtenOff/-/4"),
    ("MOTION", "N:accept S:accept N:off S:kept", None, True, "closed/settled/-/2"),
    ("MOTION", "N:accept N:off S:off S:def", None, False, "mandate/accepted/-/4"),
    ("MOTION", "N:accept N:off S:agree S:off", None, False, "mandate/accepted/-/3"),
    ("POSTULAT", "N:accept N:off", None, False, "closed/writtenOff/-/2"),
    ("POSTULAT", "N:accept", None, True, "closed/settled/-/1"),
    ("POSTULAT", "N:off N:accept", None, False, "mandate/accepted/-/2"),
    ("POSTULAT", "N:accept N:off N:kept", None, False, "mandate/accepted/-/1"),
    ("POSTULAT", "N:accept N:reject N:off", None, True, None),
    # Postulat
    ("POSTULAT", "N:accept", None, False, "mandate/accepted/-/1"),
    ("POSTULAT", "N:reject", None, False, "failed/rejected/-/1"),
    ("POSTULAT", "N:accept N:reject", None, False, None),
    # Petition und andere Typen
    ("PETITION", "N:nofollow", None, False, "open/noFollowUpOnce/SR/1"),
    ("PETITION", "N:nofollow", None, True, "failed/noFollowUp/-/1"),
    ("INTERPELLATION", "N:accept", None, False, None),
    # Geschäft eines Rats
    ("GESCHAEFTDESPARLAMEN", "N:accept", None, True, "decided/oneCouncil/-/1"),
    ("GESCHAEFTDESPARLAMEN", "N:accept", None, False, None),
    ("GESCHAEFTDESPARLAMEN", "N:accept S:accept", None, True, None),
    # Vorlage 1 und 2
    (BILL, "N:accept S:agree N:no S:yes", LAW, True, "failed/finalRejected/-/3"),
    (BILL, "N:yes S:no", VI, True, None),
    (BILL, "S:yes N:yes", LAW, True, "decided/finalAccepted/-/2"),
    (BILL, "S:yes N:yes", VI, True, "recommendation/finalAccepted/-/2"),
    (BILL, "S:yes N:yes", VI + " (direkter Gegenentwurf)", True, "decided/finalAccepted/-/2"),
    (BILL, "N:accept N:yes", LAW, False, "decided/oneCouncil/-/2"),
    (BILL, "S:accept N:yes", LAW, False, "open/finalVoteOnce/finalVote/2"),
    # 3 Abschreibung, mit «keine Abschreibung» davor
    (BILL, "N:off", LAW, False, None),
    (BILL, "N:off", LAW, True, "failed/writtenOff/-/1"),
    (BILL, "N:off S:off", LAW, False, "failed/writtenOff/-/2"),
    (BILL, "N:accept S:off N:kept", LAW, False, "open/acceptedOnce/SR/1"),
    # 4 Einigungskonferenz abgelehnt
    (BILL, "N:conc_no", LAW, True, "failed/conciliationRejected/-/1"),
    (BILL, "N:conc_no", LAW, False, None),
    (BILL, "N:conc_no", "Bundesbeschluss über den Voranschlag", True, None),
    # 5 Zustimmung
    (BILL, "N:reject S:agree", DECREE, False, "failed/rejected/-/2"),
    (BILL, "N:reject S:agree", VI, False, None),
    (BILL, "N:accept S:back N:agree", DECREE, False, None),
    (BILL, "N:back S:agree N:accept S:agree", DECREE, False, "agreed/agreed/-/4"),
    (BILL, "N:accept S:agree", DECREE, False, "agreed/agreed/-/2"),
    (BILL, "N:accept S:agree", DECREE, True, "decided/agreed/-/2"),
    (BILL, "N:accept S:agree", LAW, False, "open/awaitingFinalVote/finalVote/2"),
    (BILL, "N:accept S:agree", LAW, True, None),
    (BILL, "N:accept S:agree", VI, False, "open/awaitingFinalVote/finalVote/2"),
    (BILL, "N:agree", DECREE, False, None),
    # 6 Einigungskonferenz
    (BILL, "N:conc", DECREE, False, "open/conciliation/SR/1"),
    (BILL, "N:conc S:conc", DECREE, False, "agreed/agreed/-/2"),
    (BILL, "N:reject N:conc S:conc", DECREE, False, None),
    (BILL, "N:conc_no S:conc", DECREE, False, None),
    # 7 bis 10
    (BILL, "N:accept S:diff", LAW, False, "open/difference/NR/2"),
    (BILL, "N:accept S:diff N:insist", LAW, False, "open/difference/SR/3"),
    (BILL, "N:accept", LAW, False, "open/acceptedOnce/SR/1"),
    (BILL, "N:accept S:accept", LAW, False, None),
    (BILL, "N:reject", VI, True, None),
    (BILL, "N:reject", LAW, True, "failed/rejected/-/1"),
    (BILL, "N:reject S:reject", LAW, False, "failed/rejected/-/2"),
    (BILL, "N:reject S:accept N:reject", LAW, False, None),
    (BILL, "N:reject", LAW, False, "open/rejectedOnce/SR/1"),
    (BILL, "N:reject", LAW + " (Entwurf der Minderheit)", False, None),
    (PI, "N:reject", LAW, False, None),
    (PI, "S:accept N:reject", LAW, False, "open/rejectedOnce/SR/2"),
    (BILL, "N:accept S:back", LAW, False, None),
    # 7a: Abweichung ohne Beschluss des anderen Rats ist noch keine Differenz
    (BILL, "N:diff", LAW, False, "open/acceptedOnce/SR/1"),
    (BILL, "N:insist", LAW, False, "open/difference/SR/1"),
    # 7b bis 7d: Zahl der Beratungen, Beschlüsse nacheinander zählen einmal
    (BILL, "N:accept S:diff N:diff S:diff N:diff", LAW, False, "open/difference/SR/5"),
    (
        BILL,
        "N:accept S:diff N:diff S:diff N:diff S:insist",
        LAW,
        False,
        "open/difference/conciliation/6",
    ),
    (BILL, "N:accept S:diff N:diff S:diff N:diff S:insist", LAW, True, None),
    (
        BILL,
        "N:accept N:diff S:diff S:diff S:insist N:diff N:insist",
        LAW,
        False,
        "open/difference/SR/7",
    ),
    (BILL, "N:reject S:accept N:diff S:diff N:diff S:insist", LAW, False, None),
    (BILL, "N:reject S:accept N:diff S:diff N:diff", LAW, False, "open/difference/SR/5"),
    # Eintreten: Differenz nur, wenn der andere Rat zuletzt ablehnte
    (BILL, "N:accept S:reject N:enter", LAW, False, "open/difference/SR/3"),
    (BILL, "N:accept S:enter", LAW, False, "open/acceptedOnce/SR/1"),
    (BILL, "N:reject N:enter", LAW, True, "failed/rejected/-/1"),
    (BILL, "S:reject S:accept N:enter", LAW, False, "open/acceptedOnce/NR/2"),
    (BILL, "N:reject S:enter N:reject S:enter", LAW, False, "open/difference/NR/4"),
    # Erlass eines einzigen Rats: der andere Rat ist nie am Zug
    (PI, "N:accept", RULES_OF_COUNCIL, False, "open/awaitingFinalVote/finalVote/1"),
    (PI, "N:accept", RULES_OF_COUNCIL, True, None),
    (PI, "N:diff", RULES_OF_COUNCIL, False, None),
    (BILL, "N:reject", RULES_OF_COUNCIL, False, None),
    (PI, "N:accept N:yes", RULES_OF_COUNCIL, False, "decided/oneCouncil/-/2"),
    # Gesetz zur Umsetzung einer Volksinitiative ist ein gewöhnlicher Erlass
    (BILL, "N:yes S:yes", VI_LAW, True, "decided/finalAccepted/-/2"),
    (BILL, "S:yes N:no", VI_LAW, True, "failed/finalRejected/-/2"),
    (BILL, "N:reject", VI_LAW, False, "open/rejectedOnce/SR/1"),
]


@pytest.mark.parametrize(("code", "steps", "title", "done", "want"), CASES)
def test_rule_by_hand(code, steps, title, done, want):
    got = _stand(code, _draft(steps, title=title), done=done)
    if want is None:
        assert got == []
        return
    state, reason, step, day = want.split("/")
    exp = {"number": 1, "state": state, "reason": reason, "next": None if step == "-" else step,
           "date": f"2026-01-{int(day):02d}"}  # fmt: skip
    if reason == "finalRejected":
        exp |= {"rejectedBy": ["NR"], "acceptedBy": ["SR"]}
    assert got == [exp] and list(got[0]) == list(exp)


PRELIMINARY = [
    (STI, "N:follow", False, "open/followUp/committee"),
    (STI, "N:follow S:agree", False, "open/followUp/committee"),
    (STI, "N:nofollow S:follow", False, "open/followUpDisputed/NR"),
    (STI, "N:off S:follow", False, None),
    (STI, "N:nofollow S:nofollow", False, "failed/noFollowUp/-"),
    (STI, "N:nofollow", False, "open/noFollowUpOnce/SR"),
    (PI, "N:nofollow", False, "failed/noFollowUp/-"),
    (STI, "S:follow N:nofollow", False, None),
    (STI, "N:nofollow S:follow N:nofollow", False, "failed/noFollowUp/-"),
    (PI, "N:off", False, "failed/writtenOff/-"),
    (STI, "N:off", False, None),
    (STI, "N:accept", False, None),
]


@pytest.mark.parametrize(("code", "steps", "done", "want"), PRELIMINARY)
@pytest.mark.parametrize("number", [0, None])
def test_preliminary_by_hand(code, steps, done, want, number):
    got = _stand(code, _draft(steps, number=number), done=done)
    text = [f"{e['state']}/{e['reason']}/{e['next'] or '-'}" for e in got]
    assert text == ([] if want is None else [want])


def test_initiative_with_bill_drops_preliminary():
    first = _draft("N:follow S:agree", number=0)
    # Entwurf 1 nur mit Verfahrensschritt: Vorprüfung zählt noch
    assert [e["number"] for e in _stand(PI, first, _draft("N:enter"))] == [0]
    got = _stand(PI, first, _draft("N:accept"))
    assert [(e["number"], e["reason"]) for e in got] == [(1, "acceptedOnce")]


def test_title_falls_back_to_business():
    # Entwurf ohne Titel: Muster gelten für den Titel des Geschäfts
    assert _stand(BILL, _draft("N:accept S:agree", title=None), title=LAW)[0]["next"] == "finalVote"
    budget = _draft("N:conc_no", title=DECREE)
    assert _stand(BILL, budget, done=True, title="Voranschlag 2027") == []


def test_rules_conflict_is_noted():
    raw = copy.deepcopy(load_rules().raw["stand"])
    raw["decision_classes"]["agree"].append("1101002")
    raw["procedural_keys"].append("1101015")
    raw["entry_keys"].append("1101043")
    assert StandRules(raw).conflicts == ["1101002", "1101015", "1101043"]


def test_conciliation_number_comes_from_rules():
    raw = copy.deepcopy(load_rules().raw["stand"])
    raw["conciliation_after_deliberations"] = 1
    business = {"type": {"code": BILL}, "drafts": [_draft("N:accept S:diff")]}
    assert business_stand(business, StandRules(raw))[0][0]["next"] == "conciliation"
    assert business_stand(business, RULES)[0][0]["next"] == "NR"


def test_decree_without_entry_is_no_contradiction():
    def run_one(steps: str) -> tuple[list[dict], bool]:
        draft = _draft(steps, title=RULES_OF_COUNCIL)
        return business_stand({"type": {"code": PI}, "status": DONE, "drafts": [draft]}, RULES)

    assert run_one("N:diff") == ([], False)
    assert run_one("N:accept") == ([], True)


# Export ------------------------------------------------------------------------------------


def _with(entry: dict, code: str, *drafts: dict, done: bool = False) -> dict:
    return entry | {"type": {"code": code, "label": _t("x")}, "drafts": list(drafts),
                    "status": DONE if done else _t("In Beratung")}  # fmt: skip


def _drafts_example() -> list[dict]:
    return [_draft("N:no S:yes", 1, LAW), _draft("N:enter", 2), _draft("N:accept", 3)]


@pytest.fixture
def export(tmp_path: Path) -> Path:
    """100 in beiden Räten (jüngster Bericht SR), 101 nur NR (Motion)."""
    nr = _report(
        "nr", 5216,
        [_vote(1, 100, "2026-12-01T09:00:00", number="26.051"),
         _vote(2, 101, "2026-12-01T10:00:00", number="25.1000")],
        {"100": _with(_entry(100, "26.051", "alt", []), BILL),
         "101": _with(_entry(101, "25.1000", "Motion", []), "MOTION", _draft("N:accept", 0))},
        "2026-12-20T10:00:00+00:00",
    )  # fmt: skip
    sr = _report(
        "sr", 5216,
        [_vote(1, 100, "2026-12-02T09:00:00", number="26.051")],
        {"100": _with(_entry(100, "26.051", "neu", []), BILL, *_drafts_example())},
        "2026-12-21T10:00:00+00:00",
    )  # fmt: skip
    for rep in (nr, sr):
        _write(tmp_path / f"{rep['id']}.json", rep)
    write_derived(tmp_path)
    return tmp_path


SHARD = "businesses/36.json"  # 100 mod 64
STAND = "stand-5216.json"


def test_files_by_hand(export):
    stand = [
        {"number": 1, "state": "failed", "reason": "finalRejected", "next": None,
         "date": "2026-01-01", "rejectedBy": ["NR"], "acceptedBy": ["SR"]},
        {"number": 3, "state": "open", "reason": "acceptedOnce", "next": "SR",
         "date": "2026-01-01"},
    ]  # fmt: skip
    entry = _load(export, SHARD)["businesses"]["100"]
    assert entry["stand"] == stand and entry["standAsOf"] == "2026-12-21T10:00:00+00:00"
    assert list(entry)[2:5] == ["business", "stand", "standAsOf"]
    motion = {"number": 0, "state": "open", "reason": "acceptedOnce", "next": "SR",
              "date": "2026-01-01"}  # fmt: skip
    assert _load(export, STAND) == {
        "id": "stand-5216", "kind": "stand", "sessionId": 5216,
        "rulesVersion": load_rules().version,
        "businesses": {
            "100": {"stand": stand, "standAsOf": "2026-12-21T10:00:00+00:00"},
            "101": {"stand": [motion], "standAsOf": "2026-12-20T10:00:00+00:00"},
        },
    }  # fmt: skip
    f = check(export)
    assert f.ok, [(x.code, x.where, x.message) for x in f.items]


def _version(council: str, at: str, drafts: list, **extra) -> dict:
    return {
        "id": f"{council}-leg52-open", "kind": "openBusinesses", "council": council.upper(),
        "legislature": 52, "source": {"name": "Quelle", "downloadedAt": at, "snapshot": "s"},
        "businesses": {"100": {"downloadedAt": at, **extra, "drafts": drafts}},
    }  # fmt: skip


def test_newer_version_replaces_status_and_drafts(export):
    done = _draft("N:accept S:agree N:yes S:yes", 1, LAW)
    before = _load(export, SHARD)
    _write(export / "nr-leg52-open.json",
           _version("nr", "2026-12-22T07:00:00+01:00", [done], status=DONE))  # fmt: skip
    # Dateien noch nach dem Bericht: status, drafts, stand und standAsOf sind falsch
    f = check(export)
    paths = " ".join(x.where for x in f.items)
    assert {"business_shard_mismatch", "stand_mismatch"} <= f.codes("error")
    assert "business.drafts" in paths and "business.status" in paths and "standAsOf" in paths
    write_derived(export)
    entry = _load(export, SHARD)["businesses"]["100"]
    assert check(export).ok
    assert entry["business"]["drafts"] == [done] and entry["business"]["status"] == DONE
    assert entry["business"]["title"] == _t("neu")  # alles andere aus dem Bericht
    assert [e["reason"] for e in entry["stand"]] == ["finalAccepted"]
    assert entry["standAsOf"] == "2026-12-22T07:00:00+01:00"
    # Gleichstand: NR vor SR; ohne status in der Fassung fehlt er auch in business
    _write(export / "sr-leg52-open.json",
           _version("sr", "2026-12-22T06:00:00+00:00", []))  # fmt: skip
    assert check(export).ok
    _write(export / "sr-leg52-open.json",
           _version("sr", "2026-12-22T06:00:01+00:00", []))  # fmt: skip
    assert not check(export).ok
    write_derived(export)
    assert "status" not in _load(export, SHARD)["businesses"]["100"]["business"]
    # als Zeitpunkt nicht später als der Bericht (Text wäre es): Bericht gilt
    (export / "nr-leg52-open.json").unlink()
    _write(export / "sr-leg52-open.json",
           _version("sr", "2026-12-21T10:30:00+01:00", []))  # fmt: skip
    write_derived(export)
    assert _load(export, SHARD) == before


def _entry_of(doc: dict) -> dict:
    return doc["businesses"]["100"]


def _reorder(entry: dict, key: str) -> None:
    entry[key] = entry.pop(key)


MUTATIONS = [
    (lambda d: _entry_of(d)["stand"][0].update(state="decided"), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"][0].update(rejectedBy=["NR", "SR"]), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"][0].pop("acceptedBy"), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"][1].update(next="NR"), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"][1].update(date="2026-01-02"), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"][1].update(note="x"), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"].pop(), "stand_mismatch"),
    (lambda d: _entry_of(d)["stand"].reverse(), "stand_mismatch"),
    (lambda d: _entry_of(d).update(standAsOf="2026-12-20T10:00:00+00:00"), "stand_mismatch"),
    (lambda d: _reorder(_entry_of(d)["stand"][1], "state"), "stand_order"),
    (lambda d: _reorder(_entry_of(d), "stand"), "stand_order"),
    (lambda d: _entry_of(d).pop("stand"), "missing_field"),
    (lambda d: _entry_of(d).pop("standAsOf"), "missing_field"),
]


@pytest.mark.parametrize("name", [SHARD, STAND])
@pytest.mark.parametrize(("fn", "code"), MUTATIONS)
def test_mutation_turns_red(export, name, fn, code):
    _mutate(export, name, fn)
    f = check(export)
    assert code in f.codes("error")
    hit = next(x for x in f.items if x.code == code)
    assert name in hit.where and "26.051" in hit.where
    assert hit.expected is not None and hit.actual is not None


@pytest.mark.parametrize(
    ("fn", "code"),
    [
        (_set(["rulesVersion"], "0.17.0"), "stand_mismatch"),
        (_set(["sessionId"], 5215), "stand_mismatch"),
        (lambda d: d["businesses"].pop("101"), "stand_mismatch"),
        (lambda d: d["businesses"].update({"102": {"stand": [], "standAsOf": "x"}}),
         "stand_mismatch"),
        (lambda d: d["businesses"]["101"].update(name="x"), "stand_mismatch"),
        (lambda d: _reorder(d["businesses"], "100"), "stand_order"),
        (lambda d: _reorder(d, "id"), "stand_order"),
    ],
)  # fmt: skip
def test_stand_file_mutation(export, fn, code):
    _mutate(export, STAND, fn)
    assert code in check(export).codes("error")


def test_stand_format(export):
    doc = _load(export, STAND)
    (export / STAND).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    assert check(export).codes("error") == {"stand_format"}
    (export / STAND).write_text(compact(doc) + "\n", encoding="utf-8")
    assert check(export).codes("error") == {"stand_format"}


def test_stand_files_missing_and_orphan(export):
    (export / STAND).rename(export / "stand-5299.json")
    f = check(export)
    assert {"combined_missing", "combined_orphan"} <= f.codes("error")
    assert any(x.where.endswith(STAND) for x in f.items if x.code == "combined_missing")


def test_older_rules_only_hint(export):
    """Dateien vor Regeln 0.18.0 ohne Stand: Hinweis; mit aktuellem Regelstand ein Fehler."""
    (export / STAND).unlink()
    for path in (export / "businesses").glob("*.json"):
        for e in (doc := _load(export, f"businesses/{path.name}"))["businesses"].values():
            del e["stand"], e["standAsOf"]
        _write(path, doc)
    f = check(export)
    assert f.ok and "missing_field" in f.codes("info")
    _mutate(export, "nr-5216.json", _set(["source", "rulesVersion"], load_rules().version))
    assert {"missing_field", "combined_missing"} <= check(export).codes("error")


def test_contradiction_is_listed(export):
    def settle(d):
        d["businesses"]["101"]["status"] = DONE

    _mutate(export, "nr-5216.json", settle)
    write_derived(export)
    f = check(export)
    assert f.ok and _load(export, STAND)["businesses"]["101"]["stand"] == []
    hint = next(x for x in f.items if x.code == "stand_contradiction")
    assert hint.actual == ["25.1000"]


def test_rules_conflict_turns_red(export, monkeypatch):
    rules = load_rules()
    rules.raw["stand"]["procedural_keys"].append("1101015")
    monkeypatch.setattr("checks.combined.load_rules", lambda: rules)
    assert "stand_rules" in check(export).codes("error")


def test_verify_wires_stand(export, monkeypatch):
    monkeypatch.setattr("checks.verify.Verifier.verify", lambda self, reports: None)
    assert sorted(load_exports([export])) == ["nr-5216", "sr-5216"]
    findings, meta = run([export], None, None)
    assert not {c for c in findings.codes("error") if not c.startswith("schema_")}
    assert meta["combined"][0]["stands"] == 1
    _mutate(export, STAND, lambda d: _entry_of(d)["stand"][0].update(reason="rejected"))
    assert "stand_mismatch" in run([export], None, None)[0].codes("error")
    f = Findings()
    assert STAND not in [p.name for p in latest_session_files([export], f)]
    assert "1 Dateien zum Stand heute" in f.items[0].message
    single = run([export / STAND, export / "nr-5216.json"], None, None)[0]
    assert "combined_not_checked" in single.codes("info")
