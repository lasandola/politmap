"""Kurzbeschriebe zu Vorlagen im Export gegen content/vorlagen (checks/vorlagen.py).

Grundlage nur docs/texte.md, «Kurzbeschriebe zu Vorlagen» (Freigabe, Ablage, Export) und
«Zahlen lesen», config/texts.yaml (vorlagen_probe) und checks/schema/export.json. Der erwartete
Export des Grundfalls ist von Hand nach den Regeln 1 bis 8 ausgeschrieben, nicht aus dem
Prüfcode abgeleitet. Jeder Fall mit Fehler ist eine Mutationsprobe: ein absichtlich falscher
Export oder eine falsche Datei, die rot werden muss. Namen und Texte sind erfunden.
"""

from __future__ import annotations

import copy
import hashlib

import pytest
import yaml

from checks.config import CONFIG, text_finding_codes
from checks.findings import Findings, TextTarget
from checks.raw import RawVote
from checks.vorlagen import (
    check_vorlagen,
    comparable_number,
    french_typography,
    numbers,
    numbers_differ,
)
from checks.withhold import (
    check_withheld_covered,
    check_withheld_list,
    collect_text_findings,
    read_withhold_list,
    write_text_findings,
)

CFG = yaml.safe_load((CONFIG / "texts.yaml").read_text(encoding="utf-8"))
BID = 20260023
N = "\u202f"
BULLETIN = "https://www.parlament.ch/de/ratsbetrieb/amtliches-bulletin/x?SubjectId=1"
FEDLEX_D1 = "https://www.fedlex.admin.ch/d1.pdf"
FEDLEX_D2 = "https://www.fedlex.admin.ch/d2.pdf"
FEDLEX_B = "https://www.fedlex.admin.ch/b.pdf"


def sentence(status="ok", findings=(), de="Der Bund regelt 12 Punkte.", fr=None, it=None):
    return {
        "status": status,
        "texts": {
            "de": de,
            "fr": fr if fr is not None else f"La Confédération règle 12 points{N};",
            "it": it if it is not None else "La Confederazione regola 12 punti.",
        },
        "quotes": [{"text": "regelt zwölf Punkte des Abkommens", "source": "botschaft"}],
        "findings": [dict(f) for f in findings],
        "ai": {"de": {"verdict": "ok", "reason": "passt", "words": ""}},
    }


def vote(number=101, vote_id="9001", council="nr", session=5216):
    return {"council": council, "session": session, "voteNumber": number, "voteId": vote_id}


def stored() -> dict:
    return {
        "id": BID,
        "number": "26.023",
        "title": {"de": "Paket Test", "fr": "Paquet test", "it": "Pacchetto test"},
        "review": {"status": "unreviewed", "date": None, "languages": [], "note": None},
        "drafts": [
            {
                "number": 1,
                "title": {"de": "Bundesbeschluss A", "fr": "Arrêté A"},
                "fedlex": {"bbl": "BBl 2026 1", "url": FEDLEX_D1,
                           "downloadedAt": "2026-12-19T10:00:00+00:00", "found": True},
                "sentence": sentence(),
                "articles": [
                    {
                        "key": "Anhang 1 - BHÜG Art. 1",
                        "heading": "Gegenstand",
                        "votes": [vote()],
                        "bulletin": [BULLETIN],
                        "sentence": sentence(
                            "warn",
                            [{"check": "over_target", "level": "warn", "lang": "de",
                              "detail": "250 Zeichen"}],
                        ),
                    },
                    {
                        # KI-Befund de, gespeichert als warn: sperrt nach release trotzdem
                        "key": "Art. 2",
                        "heading": None,
                        "votes": [vote(102, "9002")],
                        "bulletin": [BULLETIN],
                        "sentence": sentence(
                            "warn",
                            [{"check": "ai_new_fact", "level": "warn", "lang": "de",
                              "detail": "«x»: neu"}],
                        ),
                    },
                    {
                        # KI-Befund fr: nur Hinweis, Satz erscheint mit warn
                        "key": "Art. 3",
                        "heading": "Zweck",
                        "votes": [vote(201, "9101", "sr", 5215)],
                        "bulletin": [],
                        "sentence": sentence(
                            "fail",
                            [{"check": "ai_contradiction", "level": "fail", "lang": "fr",
                              "detail": "«y»: anders"}],
                        ),
                    },
                ],
            },
            {
                "number": 2,
                "title": {"de": "Bundesgesetz B", "fr": "Loi B", "it": "Legge B"},
                "fedlex": {"bbl": "BBl 2026 2", "url": FEDLEX_D2,
                           "downloadedAt": "2026-12-21T00:00:00+00:00", "found": True},
                "sentence": None,
                "open": "keine Quelle",
                "articles": [],
            },
        ],
        "sources": {
            "business": {"url": "https://www.parlament.ch/x?AffairId=20260023",
                         "downloadedAt": "2026-12-20T08:00:00+00:00"},
            "votes": [{"council": "nr", "session": 5216, "url": "https://ws.parl.ch/x",
                       "downloadedAt": "2026-12-20T08:00:00+00:00"}],
            "bulletin": [{"subjectId": 1, "url": BULLETIN,
                          "downloadedAt": "2026-12-20T07:00:00+00:00"}],
            "botschaft": {"bbl": "BBl 2026 3", "url": FEDLEX_B,
                          "downloadedAt": "2026-12-19T09:00:00+00:00", "sha256": "ab",
                          "found": True},
        },
        "generated": {
            "date": "2026-12-20",
            "rule": "docs/texte.md, Kurzbeschriebe zu Vorlagen",
            "configVersion": "0.23.0",
            "promptVersion": "3",
            "promptHash": "cd",
            "writer": {"key": "gemma-4-31b", "model": "google/gemma-4-31B-it", "family": "gemma"},
            "checker": {"key": "kimi-k2.6", "model": "moonshotai/Kimi-K2.6", "family": "kimi"},
            "sessions": [{"council": "nr", "session": 5216, "votes": 2}],
            "unmatched": 0,
            "cost": {"chf": 0.1},
            "stopped": None,
        },
    }  # fmt: skip


def exported_sentence(status: str) -> dict:
    return {
        "de": "Der Bund regelt 12 Punkte.",
        "fr": f"La Confédération règle 12 points{N};",
        "it": "La Confederazione regola 12 punti.",
        "quotes": [{"text": "regelt zwölf Punkte des Abkommens", "source": "botschaft"}],
        "status": status,
    }


def expected_export(file_hash: str) -> dict:
    """Von Hand nach docs/texte.md, Export: Art. 2 gesperrt (KI-Befund de), Vorlage 2 ohne
    Satz fehlt (und ihr Entwurf in fedlex), downloadedAt das späteste von Business, Bulletin
    und Fedlex der erschienenen Vorlagen."""
    return {
        "ai": True,
        "drafts": [
            {
                "number": 1,
                "title": {"de": "Bundesbeschluss A", "fr": "Arrêté A", "it": None},
                "sentence": exported_sentence("ok"),
                "articles": [
                    {"key": "Anhang 1 - BHÜG Art. 1", "heading": "Gegenstand",
                     "votes": [vote()], "bulletin": [BULLETIN],
                     "sentence": exported_sentence("warn")},
                    {"key": "Art. 3", "heading": "Zweck",
                     "votes": [vote(201, "9101", "sr", 5215)], "bulletin": [],
                     "sentence": exported_sentence("warn")},
                ],
            }
        ],
        "review": {"status": "unreviewed", "date": None, "languages": []},
        "generated": {
            "date": "2026-12-20", "model": "google/gemma-4-31B-it",
            "label": "Gemma 4 31B (Google)", "family": "gemma",
            "checker": "Kimi K2.6 (Moonshot AI)", "configVersion": "0.23.0", "promptVersion": "3",
        },
        "source": {
            "downloadedAt": "2026-12-20T08:00:00+00:00",
            "business": {"url": "https://www.parlament.ch/x?AffairId=20260023",
                         "downloadedAt": "2026-12-20T08:00:00+00:00"},
            "bulletin": [{"url": BULLETIN, "downloadedAt": "2026-12-20T07:00:00+00:00"}],
            "fedlex": [
                {"kind": "botschaft", "draft": None, "bbl": "BBl 2026 3", "url": FEDLEX_B,
                 "downloadedAt": "2026-12-19T09:00:00+00:00"},
                {"kind": "entwurf", "draft": 1, "bbl": "BBl 2026 1", "url": FEDLEX_D1,
                 "downloadedAt": "2026-12-19T10:00:00+00:00"},
            ],
        },
        "fileHash": file_hash,
    }  # fmt: skip


def file_bytes(doc: dict) -> bytes:
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False).encode("utf-8")


def doc_hash(doc: dict) -> str:
    return hashlib.sha256(file_bytes(doc)).hexdigest()[:12]


def session_report(rid: str, votes: list[tuple[str, int]], vorlagen=None) -> dict:
    b = {"id": BID, "number": "26.023"}
    if vorlagen is not None:
        b["vorlagen"] = vorlagen
    return {
        "id": rid,
        "kind": "session",
        "council": rid[:2].upper(),
        "source": {"snapshot": "20261220T080000Z"},
        "votes": [{"id": v, "businessId": bus} for v, bus in votes],
        "businesses": {str(BID): b},
    }


def reports(vorlagen) -> dict[str, dict]:
    return {
        "nr-5216": session_report("nr-5216", [("9001", BID), ("9002", BID)], vorlagen),
        "sr-5215": session_report("sr-5215", [("9101", BID)], copy.deepcopy(vorlagen)),
    }


def run(tmp_path, doc=None, vorlagen="match", reps=None, snapshots=None) -> Findings:
    doc = stored() if doc is None else doc
    folder = tmp_path / "vorlagen"
    folder.mkdir(exist_ok=True)
    (folder / f"{BID}.yaml").write_bytes(file_bytes(doc))
    if vorlagen == "match":
        vorlagen = expected_export(doc_hash(doc))
    reps = reports(vorlagen) if reps is None else reps
    f = Findings()
    check_vorlagen(reps, f, snapshots, content=folder, cfg=CFG)
    return f


def codes(f: Findings, severity: str = "error") -> set[str]:
    return f.codes(severity)


# Grundfall ----------------------------------------------------------------------------------


def test_matching_export_passes(tmp_path):
    f = run(tmp_path)
    assert codes(f) == set(), [x.message for x in f.errors()]
    assert codes(f, "warning") == set()


def test_text_changed_is_mismatch(tmp_path):
    exp = expected_export(doc_hash(stored()))
    exp["drafts"][0]["articles"][0]["sentence"]["de"] = "Der Bund regelt 12 andere Punkte."
    f = run(tmp_path, vorlagen=exp)
    assert "vorlagen_file_mismatch" in codes(f)
    msg = [x for x in f.errors() if x.code == "vorlagen_file_mismatch"][0]
    assert msg.expected == "Der Bund regelt 12 Punkte."


def test_blocked_sentence_in_export_is_error(tmp_path):
    """Mutationsprobe Freigabe: KI-Befund de (gespeichert warn) sperrt nach release."""
    exp = expected_export(doc_hash(stored()))
    blocked = {"key": "Art. 2", "heading": None, "votes": [vote(102, "9002")],
               "bulletin": [BULLETIN], "sentence": exported_sentence("warn")}  # fmt: skip
    exp["drafts"][0]["articles"].insert(1, blocked)
    assert "vorlagen_file_mismatch" in codes(run(tmp_path, vorlagen=exp))


def test_release_follows_current_config(tmp_path):
    """Mit fr unter blocking_languages sperrt auch der Befund an Art. 3."""
    cfg = copy.deepcopy(CFG)
    cfg["vorlagen_probe"]["release"]["blocking_languages"] = ["de", "fr"]
    folder = tmp_path / "v"
    folder.mkdir()
    doc = stored()
    (folder / f"{BID}.yaml").write_bytes(file_bytes(doc))
    exp = expected_export(doc_hash(doc))
    f = Findings()
    check_vorlagen(reports(exp), f, content=folder, cfg=cfg)
    assert "vorlagen_file_mismatch" in codes(f)
    del exp["drafts"][0]["articles"][1]
    f = Findings()
    check_vorlagen(reports(exp), f, content=folder, cfg=cfg)
    assert codes(f) == set()


def test_order_of_articles(tmp_path):
    exp = expected_export(doc_hash(stored()))
    exp["drafts"][0]["articles"].reverse()
    assert "vorlagen_file_mismatch" in codes(run(tmp_path, vorlagen=exp))


@pytest.mark.parametrize(
    "path, value",
    [
        (("generated", "label"), "google/gemma-4-31B-it"),
        (("generated", "checker"), "moonshotai/Kimi-K2.6"),
        (("source", "fedlex"), []),
        (("drafts", 0, "sentence", "status"), "warn"),
        (("drafts", 0, "title", "it"), "Decreto A"),
    ],
)
def test_wrong_fields_are_mismatch(tmp_path, path, value):
    exp = expected_export(doc_hash(stored()))
    target = exp
    for p in path[:-1]:
        target = target[p]
    target[path[-1]] = value
    assert "vorlagen_file_mismatch" in codes(run(tmp_path, vorlagen=exp))


def test_downloaded_at_not_latest(tmp_path):
    exp = expected_export(doc_hash(stored()))
    exp["source"]["downloadedAt"] = "2026-12-19T09:00:00+00:00"
    f = run(tmp_path, vorlagen=exp)
    assert {"vorlagen_file_mismatch", "vorlagen_source"} <= codes(f)


def test_mask_in_text_blocks_sentence(tmp_path):
    doc = stored()
    s = doc["drafts"][0]["articles"][0]["sentence"]
    s["texts"]["it"] = "Il signor [Name] regola 12 punti."
    s["findings"].append({"check": "name_mask", "level": "fail", "lang": "it", "detail": "x"})
    s["status"] = "fail"
    exp = expected_export(doc_hash(doc))
    del exp["drafts"][0]["articles"][0]
    assert codes(run(tmp_path, doc, exp)) == set()
    # Mutationsprobe: Satz mit Marke trotzdem im Export
    exp = expected_export(doc_hash(doc))
    exp["drafts"][0]["articles"][0]["sentence"]["it"] = "Il signor [Name] regola 12 punti."
    assert {"vorlagen_file_mismatch", "vorlagen_name_mask"} <= codes(run(tmp_path, doc, exp))


# Review-Sperre und Ort ------------------------------------------------------------------------


def test_rejected_file_has_no_field(tmp_path):
    doc = stored()
    doc["review"]["status"] = "rejected"
    assert codes(run(tmp_path, doc, vorlagen=None)) == set()
    f = run(tmp_path, doc, vorlagen=expected_export(doc_hash(doc)))
    assert "vorlagen_file_mismatch" in codes(f)
    # Ohne Vergleich mit der Datei: Status im Export selbst
    exp = expected_export("0123456789ab")
    exp["review"]["status"] = "rejected"
    assert "vorlagen_review" in codes(run(tmp_path, doc, vorlagen=exp))


def test_missing_field_with_file_is_warning(tmp_path):
    f = run(tmp_path, vorlagen=None)
    assert codes(f) == set()
    assert "vorlagen_missing" in codes(f, "warning")


def test_only_in_session_reports(tmp_path):
    reps = reports(expected_export(doc_hash(stored())))
    leg = copy.deepcopy(reps["nr-5216"])
    leg.update(id="nr-leg52", kind="legislature")
    reps["nr-leg52"] = leg
    f = run(tmp_path, reps=reps)
    assert codes(f) == {"vorlagen_scope"}


def test_newer_file_is_not_compared(tmp_path):
    exp = expected_export("0123456789ab")
    exp["drafts"][0]["articles"][0]["sentence"]["de"] = "Anders 12."
    f = run(tmp_path, vorlagen=exp)
    assert "vorlagen_file_mismatch" not in codes(f)
    assert "vorlagen_file_not_compared" in codes(f, "info")


def test_file_hash_missing(tmp_path):
    exp = expected_export(doc_hash(stored()))
    del exp["fileHash"]
    assert "vorlagen_file_hash" in codes(run(tmp_path, vorlagen=exp))


# Rat und Tag einer Debatte (Export, Regel 7) ---------------------------------------------------


def debate_case(in_file: dict, in_export: dict) -> tuple[dict, dict]:
    """Datei und Export mit diesen Feldern in der einen Debatte, sonst wie der Grundfall."""
    doc = stored()
    doc["sources"]["bulletin"][0].update(in_file)
    exp = expected_export(doc_hash(doc))
    exp["source"]["bulletin"][0].update(in_export)
    return doc, exp


DEBATE = {"council": "nr", "date": "2026-12-10"}


def test_debate_fields_match(tmp_path):
    doc, exp = debate_case(DEBATE, DEBATE)
    f = run(tmp_path, doc, vorlagen=exp)
    assert codes(f) == set(), [x.message for x in f.errors()]
    assert codes(f, "warning") == set()


@pytest.mark.parametrize(
    "in_export",
    [{}, {**DEBATE, "council": "sr"}, {**DEBATE, "date": "2026-12-11"}],
)
def test_debate_fields_differ(tmp_path, in_export):
    doc, exp = debate_case(DEBATE, in_export)
    f = run(tmp_path, doc, vorlagen=exp)
    assert codes(f) == {"vorlagen_file_mismatch"}
    assert all("source.bulletin[0]" in x.where and x.target == T for x in f.errors())


@pytest.mark.parametrize(
    "fields",
    [
        {"council": "nr"},
        {"date": "2026-12-10"},
        {"council": "nr", "date": None},
        {"council": "NR", "date": "2026-12-10"},
        {"council": "nr", "date": "2026-02-30"},
        {"council": "nr", "date": "20261210"},
        {"council": "nr", "date": "2026-12-10T08:00:00"},
    ],
)
def test_debate_fields_only_together_and_valid(tmp_path, fields):
    """Unvollständig oder ungültig in der Datei: im Export fehlen beide. Stehen sie dort
    trotzdem, ist das ein Fehler, auch wenn die Datei neuer ist als der Export."""
    doc, exp = debate_case(fields, {})
    assert codes(run(tmp_path, doc, vorlagen=exp)) == set()
    doc, exp = debate_case(fields, fields)
    f = run(tmp_path, doc, vorlagen=exp)
    assert codes(f) == {"vorlagen_file_mismatch", "vorlagen_source"}
    assert all(x.target == T for x in f.errors())
    exp["fileHash"] = "0123456789ab"
    assert codes(run(tmp_path, doc, vorlagen=exp)) == {"vorlagen_source"}


def test_old_export_without_debate_fields(tmp_path):
    """Export von vor der Ergänzung, Datei inzwischen mit council und date: nur der Hinweis."""
    exp = expected_export(doc_hash(stored()))
    doc, _ = debate_case(DEBATE, {})
    f = run(tmp_path, doc, vorlagen=exp)
    assert codes(f) == codes(f, "warning") == set()
    assert codes(f, "info") == {"vorlagen_file_not_compared"}


def test_debate_day_outside_sessions_is_warning(tmp_path):
    def result(fields, sr=True):
        doc, exp = debate_case(fields, fields)
        reps = reports(exp)
        reps["nr-5216"].update(start="2026-11-30", end="2026-12-18")
        reps["sr-5215"].update(start="2026-09-07", end="2026-09-25")
        if not sr:
            del reps["sr-5215"]
        f = run(tmp_path, doc, reps=reps)
        assert codes(f) == set(), [x.message for x in f.errors()]
        return codes(f, "warning")

    assert result(DEBATE) == set()
    assert result({"council": "sr", "date": "2026-09-25"}) == set()
    assert result({"council": "nr", "date": "2026-12-19"}) == {"vorlagen_debate_day"}
    # Tag liegt nur in der Session des anderen Rats
    assert result({"council": "sr", "date": "2026-12-10"}) == {"vorlagen_debate_day"}
    # Session des Rats nicht im Lauf: nicht entscheidbar
    assert result({"council": "sr", "date": "2026-12-10"}, sr=False) == set()


# Abstimmungen --------------------------------------------------------------------------------


def test_vote_not_in_report(tmp_path):
    doc = stored()
    doc["drafts"][0]["articles"][0]["votes"] = [vote(101, "9999")]
    exp = expected_export(doc_hash(doc))
    exp["drafts"][0]["articles"][0]["votes"] = [vote(101, "9999")]
    f = run(tmp_path, doc, exp)
    assert codes(f) == {"vorlagen_vote"}
    assert [x.actual for x in f.errors()] == ["9999"]


def test_vote_of_other_business(tmp_path):
    reps = reports(expected_export(doc_hash(stored())))
    reps["sr-5215"]["votes"][0]["businessId"] = 20250001
    f = run(tmp_path, reps=reps)
    assert codes(f) == {"vorlagen_vote"}


def test_vote_without_report_is_info(tmp_path):
    reps = reports(expected_export(doc_hash(stored())))
    del reps["sr-5215"]
    f = run(tmp_path, reps=reps)
    assert codes(f) == set()
    assert "vorlagen_vote_unchecked" in codes(f, "info")


class Snap:
    def __init__(self, council: str, votes: list[RawVote]):
        self.council = council
        self.votes = votes


def raw(vid: str, number: int, business: int = BID) -> RawVote:
    return RawVote(vid, 5216, "2026-12-01T10:00:00", None, business, "26.023", {}, number=number)


def test_vote_number_against_raw(tmp_path):
    snaps = {("NR", 5216, "20261220T080000Z"): Snap("NR", [raw("9001", 101), raw("9002", 102)])}
    assert codes(run(tmp_path, snapshots=snaps)) == set()
    snaps = {("NR", 5216, "20261220T080000Z"): Snap("NR", [raw("9001", 111), raw("9002", 102)])}
    f = run(tmp_path, snapshots=snaps)
    assert codes(f) == {"vorlagen_vote_raw"}
    assert [(x.expected, x.actual) for x in f.errors()] == [(111, 101)]
    snaps = {("NR", 5216, "20261220T080000Z"): Snap("NR", [raw("9001", 101, 1), raw("9002", 102)])}
    assert codes(run(tmp_path, snapshots=snaps)) == {"vorlagen_vote_raw"}


# Form der Datei -------------------------------------------------------------------------------


def test_file_form(tmp_path):
    doc = stored()
    doc["drafts"][0]["articles"][0]["sentence"]["status"] = "ok"  # Befund warn
    doc["drafts"][0]["articles"][0]["votes"][0]["extra"] = 1
    doc["review"]["status"] = "approved"
    f = run(tmp_path, doc, vorlagen=None)
    messages = [x.where for x in f.errors() if x.code == "vorlagen_file_form"]
    assert len(messages) == 3, messages


def test_file_id_and_keys(tmp_path):
    doc = stored()
    doc["id"] = 20260024
    del doc["sources"]
    f = run(tmp_path, doc, vorlagen=None)
    assert [x.message for x in f.errors() if x.code == "vorlagen_file_form"] == [
        "id passt nicht zum Dateinamen",
        "Schlüssel fehlen",
    ]


def test_mask_in_quote_of_shown_sentence(tmp_path):
    doc = stored()
    doc["drafts"][0]["sentence"]["quotes"][0]["text"] = "laut [Name] zwölf Punkte"
    exp = expected_export(doc_hash(doc))
    exp["drafts"][0]["sentence"]["quotes"][0]["text"] = "laut [Name] zwölf Punkte"
    f = run(tmp_path, doc, exp)
    assert {"vorlagen_file_form", "vorlagen_name_mask"} <= codes(f)


# Zahlen und Typografie ------------------------------------------------------------------------


def test_numbers_differ_in_export_and_file(tmp_path):
    doc = stored()
    doc["drafts"][0]["sentence"]["texts"]["it"] = "La Confederazione regola 13 punti."
    exp = expected_export(doc_hash(doc))
    exp["drafts"][0]["sentence"]["it"] = "La Confederazione regola 13 punti."
    f = run(tmp_path, doc, exp)
    assert {"vorlagen_numbers_differ", "vorlagen_file_form"} <= codes(f)
    err = [x for x in f.errors() if x.code == "vorlagen_numbers_differ"][0]
    assert err.actual == "nur de: ['12'], nur it: ['13']"


def test_number_word_covers_digit():
    assert numbers_differ("Es gibt 2 Vorlagen.", "Il y a deux projets.", "fr", CFG) is None
    assert numbers_differ("Es gibt zwei Vorlagen.", "Il y a 2 projets.", "fr", CFG) is None
    assert numbers_differ("Ab 1. Januar 2027.", "Dès le 1er janvier 2027.", "fr", CFG) is None
    assert numbers_differ("Gilt für COVID-19.", "Vale per la COVID.", "it", CFG) is None
    assert numbers_differ("1'500 Franken", f"1{N}500 francs", "fr", CFG) is None
    assert numbers_differ("1'500 Franken", "1500,5 francs", "fr", CFG) is not None


def test_comparable_number_follows_doc():
    assert comparable_number("1'500") == "1500"
    assert comparable_number("427,7") == "427.7"
    assert comparable_number("05") == "5"
    assert comparable_number("05.06.2026") == "5.6.2026"
    assert numbers("bis 2030 200 Stellen", "de", CFG) == {"2030", "200"}
    assert numbers("1 200 000 Franken", "de", CFG) == {"1200000"}


def test_french_typography():
    good = f"Le «{N}paquet{N}» règle ceci{N}: oui{N}; non{N}?"
    assert french_typography(good) == good
    assert french_typography("Le « paquet » règle ceci : oui ; non ?") == good
    assert french_typography("Voir https://x.ch et 10:30.") == "Voir https://x.ch et 10:30."


def test_typography_is_warning(tmp_path):
    doc = stored()
    doc["drafts"][0]["sentence"]["texts"]["fr"] = "La Confédération règle 12 points ;"
    exp = expected_export(doc_hash(doc))
    exp["drafts"][0]["sentence"]["fr"] = "La Confédération règle 12 points ;"
    f = run(tmp_path, doc, exp)
    assert codes(f) == set()
    assert "vorlagen_typography" in codes(f, "warning")


# Zurückgehalten von checks (config/checks.yaml 1.3.0, Entscheid E1) ---------------------------

VORLAGEN_CODES = text_finding_codes()
T = TextTarget(BID, "vorlagen")


def _second_export(first: dict[str, dict], items: list[dict]) -> dict[str, dict]:
    """Zweiter Export nach dem Vertrag mit der Pipeline: Für jedes Geschäft der Liste mit kind
    vorlagen fehlt vorlagen, dafür vorlagenWithheldByChecks mit den Codes (sortiert, einmal)."""
    reps = copy.deepcopy(first)
    wanted: dict[int, set[str]] = {}
    for x in items:
        if x["kind"] == "vorlagen":
            wanted.setdefault(x["business"], set()).add(x["code"])
    for rep in reps.values():
        for key, b in rep["businesses"].items():
            if int(key) in wanted and "vorlagen" in b:
                del b["vorlagen"]
                b["vorlagenWithheldByChecks"] = sorted(wanted[int(key)])
    return reps


def _second_run(tmp_path, reps, items, doc=None) -> Findings:
    doc = stored() if doc is None else doc
    folder = tmp_path / "vorlagen"
    folder.mkdir(exist_ok=True)
    (folder / f"{BID}.yaml").write_bytes(file_bytes(doc))
    listed = {x["business"] for x in items if x["kind"] == "vorlagen"}
    f = Findings()
    check_vorlagen(reps, f, content=folder, cfg=CFG, listed=listed)
    check_withheld_list(reps, items, f, "liste.json")
    check_withheld_covered(reps, items, f, "liste.json")
    return f


def test_vorlagen_codes_are_text_findings():
    assert {"vorlagen_file_mismatch", "vorlagen_vote", "vorlagen_vote_raw", "vorlagen_file_form",
            "vorlagen_numbers_differ", "vorlagen_name_mask",
            "vorlagen_sentence"} <= VORLAGEN_CODES  # fmt: skip
    hard = {"vorlagen_scope", "vorlagen_withheld_by_checks", "vorlagen_withheld_listed",
            "vorlagen_withheld_unlisted"}  # fmt: skip
    assert not VORLAGEN_CODES & hard


@pytest.mark.parametrize(
    "mutate, code",
    [
        (
            lambda e: e["drafts"][0]["articles"][0]["sentence"].update(de="Anders 12."),
            "vorlagen_file_mismatch",
        ),
        (
            lambda e: e["drafts"][0]["articles"][0].update(votes=[vote(101, "9999")]),
            "vorlagen_vote",
        ),
        (
            lambda e: e["drafts"][0]["sentence"].update(it="La Confederazione regola 13 punti."),
            "vorlagen_numbers_differ",
        ),
        (lambda e: e["drafts"][0]["sentence"].update(fr=""), "vorlagen_sentence"),
        (
            lambda e: e["drafts"][0]["sentence"].update(it="[Name] regola 12 punti."),
            "vorlagen_name_mask",
        ),
    ],
)
def test_vorlagen_findings_carry_target(tmp_path, mutate, code):
    """Mutationsprobe: Jeder falsche Export ist rot, und jeder Fehler ist ein Textbefund mit
    Ziel (Geschäft, vorlagen); die Liste hat Einträge ohne lang."""
    exp = expected_export(doc_hash(stored()))
    mutate(exp)
    f = run(tmp_path, vorlagen=exp)
    assert code in codes(f)
    assert all(x.target == T for x in f.errors()), [(x.code, x.target) for x in f.errors()]
    result = collect_text_findings(f, VORLAGEN_CODES)
    assert result.only_texts and result.hard == 0
    assert {"business": BID, "kind": "vorlagen", "code": code} in result.items
    assert all("lang" not in x for x in result.items)


def test_vote_raw_and_file_form_carry_target(tmp_path):
    snaps = {("NR", 5216, "20261220T080000Z"): Snap("NR", [raw("9001", 111), raw("9002", 102)])}
    f = run(tmp_path, snapshots=snaps)
    assert [(x.code, x.target) for x in f.errors()] == [("vorlagen_vote_raw", T)]
    doc = stored()
    doc["review"]["status"] = "approved"
    f = run(tmp_path, doc, vorlagen=None)
    assert [(x.code, x.target) for x in f.errors()] == [("vorlagen_file_form", T)]


def test_scope_and_unclear_id_stay_hard(tmp_path):
    reps = reports(expected_export(doc_hash(stored())))
    leg = copy.deepcopy(reps["nr-5216"])
    leg.update(id="nr-leg52", kind="legislature")
    reps["nr-leg52"] = leg
    f = run(tmp_path, reps=reps)
    assert [(x.code, x.target) for x in f.errors()] == [("vorlagen_scope", None)]
    assert not collect_text_findings(f, VORLAGEN_CODES).only_texts
    # Eintrag mit anderer id als der Schlüssel: kein eindeutiges Geschäft, also hart
    exp = expected_export(doc_hash(stored()))
    exp["drafts"][0]["sentence"]["fr"] = ""
    reps = reports(exp)
    for rep in reps.values():
        rep["businesses"]["020260023"] = rep["businesses"].pop(str(BID))
    f = run(tmp_path, reps=reps)
    assert "vorlagen_sentence" in codes(f)
    assert collect_text_findings(f, VORLAGEN_CODES).hard > 0


def test_flow_first_run_list_second_export(tmp_path):
    """Erster Lauf rot nur mit Textbefunden, Liste, zweiter Export nach Vertrag: grün.
    Mutationsproben am zweiten Export: Feld behalten, Codes falsch, Vermerk ohne Eintrag."""
    exp = expected_export(doc_hash(stored()))
    exp["drafts"][0]["sentence"]["it"] = "La Confederazione regola 13 punti."
    exp["drafts"][0]["articles"][0]["sentence"]["de"] = "Anders 12."
    first = reports(exp)
    f = run(tmp_path, reps=first)
    result = collect_text_findings(f, VORLAGEN_CODES)
    assert result.only_texts
    path = tmp_path / "liste.json"
    write_text_findings(result, path)
    items, problems = read_withhold_list(path)
    assert problems == [] and items == result.items
    second = _second_export(first, items)
    assert second["nr-5216"]["businesses"][str(BID)]["vorlagenWithheldByChecks"] == [
        "vorlagen_file_mismatch",
        "vorlagen_numbers_differ",
    ]
    f = _second_run(tmp_path, second, items)
    assert f.errors() == [], [(x.code, x.message) for x in f.errors()]
    assert codes(f, "warning") == set()
    # Feld trotz Liste im Export
    kept = copy.deepcopy(second)
    kept["sr-5215"]["businesses"][str(BID)]["vorlagen"] = copy.deepcopy(exp)
    assert "vorlagen_withheld_listed" in codes(_second_run(tmp_path, kept, items))
    # Codes des Vermerks anders als die Liste
    wrong = copy.deepcopy(second)
    wrong["nr-5216"]["businesses"][str(BID)]["vorlagenWithheldByChecks"] = ["vorlagen_vote"]
    f = _second_run(tmp_path, wrong, items)
    bad = [x for x in f.errors() if x.code == "vorlagen_withheld_unlisted"]
    assert [(x.expected, x.actual) for x in bad] == [
        (["vorlagen_file_mismatch", "vorlagen_numbers_differ"], ["vorlagen_vote"])
    ]
    # Vermerk ohne Eintrag: nur mit Liste ein Fehler
    f = _second_run(tmp_path, second, [])
    assert "vorlagen_withheld_unlisted" in codes(f)
    f = Findings()
    check_vorlagen(second, f, content=tmp_path / "vorlagen", cfg=CFG)
    assert codes(f) == set()


def test_file_form_of_withheld_business_is_warning(tmp_path):
    """Die Datei eines zurückgehaltenen Geschäfts erreicht die Seite nicht: Formbefunde nur als
    Warnung, sonst bliebe der zweite Lauf rot. Ohne Vermerk und Liste: Fehler mit Ziel."""
    doc = stored()
    doc["review"]["status"] = "approved"
    items = [{"business": BID, "kind": "vorlagen", "code": "vorlagen_file_form"}]
    f = _second_run(tmp_path, reports(None), items, doc)
    assert codes(f) == set()
    assert codes(f, "warning") == {"vorlagen_file_form"}
    f = run(tmp_path, doc, vorlagen=None)
    assert codes(f) == {"vorlagen_file_form"}


@pytest.mark.parametrize(
    "value, problem",
    [
        ([], "Keine nicht leere Liste"),
        (["vorlagen_vote", "vorlagen_file_form"], "nicht alphabetisch"),
        (["vorlagen_vote", "vorlagen_vote"], "nicht alphabetisch"),
        (["Vorlagen"], "Keine nicht leere Liste"),
        ("vorlagen_vote", "Keine nicht leere Liste"),
    ],
)
def test_withheld_field_form(tmp_path, value, problem):
    reps = reports(None)
    for rep in reps.values():
        rep["businesses"][str(BID)]["vorlagenWithheldByChecks"] = value
    f = run(tmp_path, reps=reps)
    msgs = [x.message for x in f.errors() if x.code == "vorlagen_withheld_by_checks"]
    assert msgs and all(problem in m for m in msgs)


def test_withheld_field_never_with_vorlagen_and_only_in_sessions(tmp_path):
    reps = reports(expected_export(doc_hash(stored())))
    reps["nr-5216"]["businesses"][str(BID)]["vorlagenWithheldByChecks"] = ["vorlagen_vote"]
    f = run(tmp_path, reps=reps)
    assert [x.message for x in f.errors()] == [
        "Von checks zurückgehalten vermerkt, das Geschäft hat trotzdem vorlagen"
    ]
    reps = reports(None)
    leg = copy.deepcopy(reps["nr-5216"])
    leg.update(id="nr-leg52", kind="legislature")
    leg["businesses"][str(BID)]["vorlagenWithheldByChecks"] = ["vorlagen_vote"]
    f = run(tmp_path, reps={"nr-leg52": leg})
    assert codes(f) == {"vorlagen_scope"}


@pytest.mark.parametrize(
    "content, ok",
    [
        ('[{"business": 20260023, "kind": "vorlagen", "code": "vorlagen_vote"}]', True),
        (
            '[{"business": 20260023, "kind": "vorlagen", "lang": null, "code": "vorlagen_vote"}]',
            True,
        ),
        (
            '[{"business": 20260023, "kind": "vorlagen", "lang": "de", "code": "vorlagen_vote"}]',
            False,
        ),
        ('[{"business": 20260023, "kind": "vorlage", "code": "vorlagen_vote"}]', False),
    ],
)
def test_read_list_with_vorlagen(tmp_path, content, ok):
    path = tmp_path / "liste.json"
    path.write_text(content, encoding="utf-8")
    items, problems = read_withhold_list(path)
    if ok:
        assert problems == []
        assert items == [{"business": BID, "kind": "vorlagen", "code": "vorlagen_vote"}]
    else:
        assert problems and items == []
