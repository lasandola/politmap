"""Entwürfe und Ratsbeschlüsse (checks/drafts.py) gegen synthetische Rohdaten.

Die erwarteten Werte stehen von Hand nach docs/methode.md, Abschnitt «Entwürfe und
Ratsbeschlüsse im Sessionsbericht», nicht aus dem Code.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from checks.drafts import check_drafts, expected_drafts
from checks.findings import Findings

NR = {"key": "1311000", "abbreviation": "NR"}
SR = {"key": "1311001", "abbreviation": "SR"}


def _dec(day, council, key, name, kind="COUNCIL"):
    return {"type": kind, "council": council, "date": day,
            "decision": {"key": key, "name": name}, "number": 1}  # fmt: skip


def _raw(lang: str) -> dict:
    names = {"de": ("Annahme ", "Zustimmung", "Beginn"), "fr": ("Adoption ", "Adhésion", "Début"),
             "it": ("Adozione ", "Adesione", "Inizio")}[lang]  # fmt: skip
    council_sr = dict(SR, abbreviation={"de": "SR", "fr": "CE", "it": "CS"}[lang])
    first = {"de": "ns", "fr": "é", "it": "ns"}[lang]
    drafts = [
        {
            "number": 1,
            "title": f"Entwurf {lang} ",
            "firstCouncil": {"name": first},
            "decisions": [
                # Folge der Rohdaten nicht nach Datum: wird nach Datum geordnet
                _dec("2026-12-03", council_sr, "1101065", names[1]),
                _dec("2026-12-01", NR, "1101015", names[0]),
                _dec("2026-12-01", None, "1101099", "Kommission", kind="ORGAN"),
                _dec("2026-12-01", NR, "1101022", names[2]),
            ],
        },
        {"number": 2, "title": None, "firstCouncil": {"name": "s"}, "decisions": []},
        # alle drei Titel leer: null; nur ein Titel leer: unverändert
        {"number": 4, "title": "", "firstCouncil": None, "decisions": []},
        {
            "number": 5,
            "title": "Titre" if lang == "fr" else "",
            "firstCouncil": None,
            "decisions": [],
        },
    ]
    if lang == "it":  # zweiter Entwurf mit anderer Nummer, Beschluss mit anderem Datum
        drafts[1]["number"] = 3
        drafts[0]["decisions"][1]["date"] = "2026-12-02"
    return {"payload": {"id": 100, "drafts": drafts}}


EXPECTED = [
    {
        "number": 1,
        "title": {"de": "Entwurf de ", "fr": "Entwurf fr ", "it": "Entwurf it "},
        "firstCouncil": "both",
        "decisions": [
            {"date": "2026-12-01", "council": "NR", "key": "1101015",
             "name": {"de": "Annahme ", "fr": "Adoption ", "it": None}},
            {"date": "2026-12-01", "council": "NR", "key": "1101022",
             "name": {"de": "Beginn", "fr": "Début", "it": "Inizio"}},
            {"date": "2026-12-03", "council": "SR", "key": "1101065",
             "name": {"de": "Zustimmung", "fr": "Adhésion", "it": "Adesione"}},
        ],
    },
    {"number": 2, "title": None, "firstCouncil": "SR", "decisions": []},
    {"number": 4, "title": None, "firstCouncil": None, "decisions": []},
    {"number": 5, "title": {"de": "", "fr": "Titre", "it": ""}, "firstCouncil": None,
     "decisions": []},
]  # fmt: skip


@pytest.fixture
def snapshot(tmp_path: Path) -> Path:
    folder = tmp_path / "businesses"
    folder.mkdir()
    for lang in ("de", "fr", "it"):
        (folder / f"100_{lang}.json").write_text(json.dumps(_raw(lang)), encoding="utf-8")
    return tmp_path


def _rep(drafts) -> dict:
    entry = {"id": 100, "number": "26.100"}
    if drafts is not None:
        entry["drafts"] = drafts
    return {"id": "nr-5216", "businesses": {"100": entry}}


def test_expected_by_hand():
    assert expected_drafts({lang: _raw(lang)["payload"] for lang in ("de", "fr", "it")}) == (
        EXPECTED
    )


def test_clean(snapshot):
    f = Findings()
    check_drafts(_rep(copy.deepcopy(EXPECTED)), snapshot, f, strict=True)
    assert not f.items, [(x.code, x.where) for x in f.items]


def _wrong_name(d):
    d[0]["decisions"][0]["name"]["it"] = "Adozione "


def _organ(d):
    d[0]["decisions"].append({"date": "2026-12-01", "council": None, "key": "1101099",
                              "name": {"de": "Kommission", "fr": None, "it": None}})  # fmt: skip


def _order(d):
    d[0]["decisions"][1], d[0]["decisions"][0] = d[0]["decisions"][0], d[0]["decisions"][1]


def _first(d):
    d[0]["firstCouncil"] = "NR"


def _trim(d):
    d[0]["title"]["de"] = "Entwurf de"


def _empty_titles(d):
    d[2]["title"] = {"de": "", "fr": "", "it": ""}


def _number_text(d):
    d[1]["number"] = "2"


def _extra(d):
    d[0]["supplement"] = None


MUTATIONS = [
    _wrong_name,
    _organ,
    _order,
    _first,
    _trim,
    _empty_titles,
    _number_text,
    _extra,
]


@pytest.mark.parametrize("fn", MUTATIONS, ids=[m.__name__ for m in MUTATIONS])
def test_mutation_turns_red(snapshot, fn):
    drafts = copy.deepcopy(EXPECTED)
    fn(drafts)
    f = Findings()
    check_drafts(_rep(drafts), snapshot, f, strict=True)
    assert "drafts_mismatch" in f.codes("error")
    assert all(x.expected is not None and x.actual is not None for x in f.errors())


def test_missing_field(snapshot):
    f = Findings()
    check_drafts(_rep(None), snapshot, f, strict=True)
    assert "missing_field" in f.codes("error")
    f = Findings()
    check_drafts(_rep(None), snapshot, f, strict=False)  # älterer Regelstand
    assert not f.items


def test_raw_missing(tmp_path):
    f = Findings()
    check_drafts(_rep([]), tmp_path, f, strict=True)
    assert "drafts_raw_missing" in f.codes("warning")
