"""Textbefunde und von checks zurückgehaltene KI-Texte (Entscheid E1 vom 17.12.2026).

Grundlage allein docs/texte.md, «Zurückgehalten von checks» (Eingabe, Regel, Vermerk,
Nachrechnung), docs/methode.md «KI-Texte, die checks zurückhält», und config/checks.yaml
text_findings. Die Testdaten sind von Hand gebaut (Hilfen aus test_checks_texts.py). Jeder Fall
mit Fehler ist eine Mutationsprobe: ein absichtlich falscher Export, der rot werden muss.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from test_checks_schema import _example, _hits, example
from test_checks_texts import (
    BID,
    CFG,
    KINDS,
    LANGS,
    NAMES,
    errors,
    export_texts,
    report,
    rule,
    run,
    stored,
)

from checks import __main__ as cli
from checks.config import load_rules, load_tolerances, text_finding_codes
from checks.findings import Findings, TextTarget, console_line
from checks.invariants import check_report
from checks.texts import (
    business_id,
    check_quotes,
    check_texts,
    target_for_path,
    withheld_by_checks_form,
)
from checks.withhold import (
    ONLY_TEXTS_EXIT,
    check_withheld_covered,
    check_withheld_list,
    collect_text_findings,
    read_withhold_list,
    write_text_findings,
)

CODES = text_finding_codes()
QUOTE = "Zitat aus der Quelle"  # Beleg in export_texts


def chat_file() -> dict:
    """Datei ohne KI-Prüfung (Status warn, etwa aus dem Chat): Eine gesperrte Textart braucht
    dann einen Grund, sonst text_withheld (Nachrechnung, voller Vergleich)."""
    return stored("warn", [rule("ai_check_missing", None, level="warn")], ai={})


def by_checks(texts: dict, value: object) -> dict:
    texts["checks"]["withheldByChecks"] = value
    return texts


# config/checks.yaml -----------------------------------------------------------------------


def test_text_finding_codes_from_config():
    """Die Liste steht in config/checks.yaml (ab 1.1.0), nie im Code; Zahlen und Schema nie."""
    assert {"text_quote_not_found", "text_quote_field", "text_quote_no_source"} <= CODES
    assert {"person_name", "text_withheld"} <= CODES
    assert not CODES & {"mismatch", "totals_sum", "schema_type", "check_aborted",
                        "text_file_mismatch", "text_withheld_by_checks",
                        "text_withheld_listed", "text_withheld_unlisted"}  # fmt: skip


# Schema ------------------------------------------------------------------------------------


def test_schema_allows_both_fields_and_checks_their_form():
    doc = example("session")
    texts = _example(("ref", "BusinessTexts"))
    business = doc["businesses"]["k1"]
    business["texts"] = texts
    texts["checks"]["withheld"] = ["summary"]
    texts["checks"]["withheldByChecks"] = {"summary": ["text_quote_not_found"]}
    assert _hits(doc) == {}
    texts["checks"]["withheldByChecks"]["summary"] = "text_quote_not_found"
    texts["checks"]["withheldByChecks"]["other"] = ["x"]
    path = "businesses{}.texts.checks.withheldByChecks"
    assert _hits(doc) == {
        "schema_type": {f"{path}.summary"},
        "schema_unknown_key": {f"{path}.other"},
    }
    del business["texts"]
    business["textsWithheldByChecks"] = {"teaser": ["person_name"]}
    assert _hits(doc) == {}
    business["textsWithheldByChecks"] = {"teaser": [1]}
    assert _hits(doc) == {"schema_type": {"businesses{}.textsWithheldByChecks.teaser[]"}}


def test_schema_shard_entry_allows_texts_withheld_by_checks():
    shard = _example(("ref", "BusinessShard"))
    entry = shard["businesses"]["k1"]["business"]
    entry["textsWithheldByChecks"] = {"teaser": ["person_name"]}
    assert _hits(shard, "businessShard") == {}
    entry["textsWithheldByChecks"] = []
    assert _hits(shard, "businessShard") == {
        "schema_type": {"businesses{}.business.textsWithheldByChecks"}
    }


# Nachrechnung am Export --------------------------------------------------------------------


def test_withheld_by_checks_excuses_withheld_without_ai_check(tmp_path):
    """Mit passendem fileHash ist eine Textart unter withheldByChecks entschuldigt, auch ohne
    KI-Prüfung. Mutationsprobe: ohne den Vermerk bleibt die Sperre unerklärt."""
    file = chat_file()
    texts = export_texts(file, withheld=("summary",), ai=False)
    assert "text_withheld" in errors(run(report(texts), file, tmp_path))
    by_checks(texts, {"summary": ["text_quote_not_found"]})
    assert errors(run(report(texts), file, tmp_path)) == {}
    # ohne Befund in der Datei ist der Vermerk kein Fehler (der Befund lag im ersten Lauf vor)
    by_checks(texts, {"summary": ["person_name", "text_quote_not_found"]})
    assert errors(run(report(texts), file, tmp_path)) == {}


def test_withheld_by_checks_in_compact_report(tmp_path):
    file = chat_file()
    texts = by_checks(
        export_texts(file, withheld=("summaryEasy",), ai=False, facts=False),
        {"summaryEasy": ["person_name"]},
    )
    assert errors(run(report(texts, kind="legislature"), file, tmp_path)) == {}


def rule8_file() -> dict:
    """Vorstoss mit Antrag des Bundesrats, einfache Sprache ohne Fakt aus responseProposal oder
    response: Ist die Zusammenfassung gesperrt, sperrt Regel 8 die einfache Sprache."""
    file = chat_file()
    file["source"] = {"fields": ["submittedText", "responseProposal"]}
    file["facts"] = [{"id": "f1", "field": "submittedText", "lang": "de", "quote": QUOTE}]
    return file


def test_rule8_after_summary_withheld_by_checks(tmp_path):
    """checks hält nur die Zusammenfassung zurück; die einfache Sprache sperrt die Pipeline
    selbst (Regel 8), sie steht unter withheld, nicht unter withheldByChecks."""
    file = rule8_file()
    texts = by_checks(
        export_texts(file, withheld=("summary", "summaryEasy"), ai=False),
        {"summary": ["text_quote_not_found"]},
    )
    assert errors(run(report(texts), file, tmp_path)) == {}
    # Mutationsprobe: einfache Sprache erschienen, obwohl Regel 8 sie sperrt
    shown = by_checks(
        export_texts(file, withheld=("summary",), ai=False), {"summary": ["text_quote_not_found"]}
    )
    f = run(report(shown), file, tmp_path)
    assert [x.where for x in f.errors() if x.code == "text_withheld"] == [
        "nr-5216: businesses[26.001].texts.summaryEasy"
    ]


FORM = "nr-5216: businesses[26.001].texts.checks.withheldByChecks"


@pytest.mark.parametrize(
    ("withheld", "value", "where"),
    [
        (("summary",), {}, FORM),
        (("summary",), ["summary"], FORM),
        (("summary",), {"summary": []}, f"{FORM}.summary"),
        (("summary",), {"summary": "text_quote_not_found"}, f"{FORM}.summary"),
        (("summary",), {"summary": ["Text_Quote"]}, f"{FORM}.summary"),
        (("summary",), {"summary": ["x" * 65]}, f"{FORM}.summary"),
        (("summary",), {"summary": ["b_code", "a_code"]}, f"{FORM}.summary"),
        (("summary",), {"summary": ["a_code", "a_code"]}, f"{FORM}.summary"),
        (("summary",), {"summary": ["a_code"], "other": ["a_code"]}, FORM),
        (("summary", "summaryEasy"), {"summaryEasy": ["a"], "summary": ["a"]}, FORM),
        (("summary",), {"summaryEasy": ["a_code"]}, FORM),
        (("summary",), {"teaser": ["a_code"], "summary": ["a_code"]}, f"{FORM}.teaser"),
    ],
)
def test_withheld_by_checks_form(tmp_path, withheld, value, where):
    """Form nach der Doku: Objekt Textart -> nicht leere Liste von Codes, alphabetisch ohne
    Wiederholung, Folge teaser, summary, summaryEasy, nie der Teaser, Schlüssel unter withheld."""
    file = chat_file()
    texts = by_checks(export_texts(file, withheld=withheld, ai=False), value)
    f = run(report(texts), file, tmp_path)
    found = [x for x in f.errors() if x.code == "text_withheld_by_checks"]
    assert where in [x.where for x in found]
    assert all(x.expected is not None for x in found)


def test_withheld_by_checks_with_sentences_is_error(tmp_path):
    """Zurückgehalten heisst: nicht im Export. Mutationsprobe: Sätze trotz Vermerk."""
    file = chat_file()
    texts = by_checks(export_texts(file, ai=False), {"summary": ["text_quote_not_found"]})
    f = run(report(texts), file, tmp_path)
    found = {x.where: x.actual for x in f.errors() if x.code == "text_withheld_by_checks"}
    assert found[FORM] == ["summary"]  # nicht unter checks.withheld
    assert found["nr-5216: businesses[26.001].texts.summary"] == list(LANGS)


def texts_withheld_report(value: object, texts: dict | None = None) -> dict:
    rep = report({})
    b = rep["businesses"][str(BID)]
    del b["texts"]
    b["textsWithheldByChecks"] = value
    if texts is not None:
        b["texts"] = texts
    return rep


def _check(rep: dict, folder: Path) -> Findings:
    f = Findings()
    check_texts(rep, f, content=folder, cfg=CFG, member_names=NAMES)
    return f


def test_texts_withheld_by_checks(tmp_path):
    """Teaser zurückgehalten: kein texts, Vermerk mit Teaser. Mutationsproben: ohne Teaser,
    leer, Codes unsortiert, und texts trotz Vermerk."""
    where = "nr-5216: businesses[26.001]"
    ok = texts_withheld_report({"teaser": ["person_name"], "summary": ["text_quote_not_found"]})
    assert errors(_check(ok, tmp_path)) == {}
    for value, field in (
        ({"summary": ["text_quote_not_found"]}, ".textsWithheldByChecks"),
        ({}, ".textsWithheldByChecks"),
        ({"teaser": ["z_code", "a_code"]}, ".textsWithheldByChecks.teaser"),
    ):
        assert errors(_check(texts_withheld_report(value), tmp_path)) == {
            "text_withheld_by_checks": [where + field]
        }
    file = chat_file()
    both = texts_withheld_report({"teaser": ["person_name"]}, export_texts(file, ai=False))
    f = _check(both, tmp_path)
    assert [(x.where, x.actual) for x in f.errors() if x.code == "text_withheld_by_checks"] == [
        (f"{where}.texts", list(KINDS))
    ]


def test_form_function_accepts_doc_example():
    assert withheld_by_checks_form({"summary": ["text_quote_not_found"]}, False, ["summary"]) == []
    assert withheld_by_checks_form({"teaser": ["person_name"]}, True) == []


# Ziel eines Befunds (Geschäft als ID, Textart, Sprache) -------------------------------------


def test_business_id_is_key_not_number():
    assert business_id("20260001", {"id": 20260001, "number": "26.001"}) == 20260001
    assert business_id("20260001", {"number": "26.001"}) == 20260001
    assert business_id("26.001", {"id": 20260001}) is None
    assert business_id("20260001", {"id": 20260002}) is None
    assert business_id("1", {"id": True}) is None
    assert business_id("0", {}) is None


def snapshot(tmp_path: Path, quote: str = QUOTE) -> Path:
    folder = tmp_path / "snap"
    (folder / "businesses").mkdir(parents=True)
    for lang in LANGS:
        payload = {"title": "Titel", "texts": {"submittedText": f"<p>Es gilt: {quote}.</p>"}}
        (folder / "businesses" / f"{BID}_{lang}.json").write_text(
            json.dumps({"payload": payload}), encoding="utf-8"
        )
    return folder


def test_quote_findings_carry_target(tmp_path):
    """Zitat nicht im amtlichen Text: Ziel ist die ID (nicht die Geschäftsnummer), die
    Textart und die Sprache des Satzes. Mutationsprobe: das Zitat einer Textart verfälschen."""
    texts = export_texts(stored())
    rep = report(texts)
    f = Findings()
    check_quotes(rep, [snapshot(tmp_path)], f)
    assert f.errors() == []
    texts["summaryEasy"]["fr"][1]["facts"][0]["quote"] = "Ein erfundenes Zitat"
    texts["teaser"]["it"][0]["facts"][0]["field"] = "unknownField"
    f = Findings()
    check_quotes(rep, [snapshot(tmp_path / "b")], f)
    assert {(x.code, x.target) for x in f.errors()} == {
        ("text_quote_not_found", TextTarget(BID, "summaryEasy", "fr")),
        ("text_quote_field", TextTarget(BID, "teaser", "it")),
    }
    f = Findings()
    check_quotes(rep, [tmp_path / "leer"], f)
    assert {x.code for x in f.errors()} == {"text_quote_no_source", "text_quote_field"}
    assert all(x.target is not None for x in f.errors())


def test_person_name_target_only_in_sentences():
    """person_name im Satz oder Beleg einer Textart hat ein Ziel, an anderer Stelle nicht."""
    rep = report(export_texts(stored()))
    assert target_for_path(rep, f"businesses.{BID}.texts.summary.de[0].text") == TextTarget(
        BID, "summary", "de"
    )
    assert target_for_path(rep, f"businesses.{BID}.texts.teaser.it[1].facts[0].quote") == (
        TextTarget(BID, "teaser", "it")
    )
    for path in (
        f"businesses.{BID}.texts.checks.warnings[0]",
        f"businesses.{BID}.officialSummaryHtml",
        "businesses.26.001.texts.summary.de[0].text",
        f"businesses.{BID + 1}.texts.summary.de[0].text",
        "votes[0].subject",
    ):
        assert target_for_path(rep, path) is None, path


def _name_findings(rep: dict) -> list:
    rules = load_rules()
    rep.update(
        council="NR", groups=[], votes=[], totals={"votes": 0, "counted": 0, "filtered": 0},
        minVotes=rules.min_counted_votes,
        source={"name": "Parlamentsdienste", "downloadedAt": "2026-12-14T19:00:00+00:00",
                "snapshot": "x", "rulesVersion": rules.version},
    )  # fmt: skip
    f = Findings()
    check_report(rep, rules, load_tolerances(), 200, f, member_names=set(NAMES))
    return [x for x in f.errors() if x.code == "person_name"]


def test_person_name_in_export_carries_target():
    name = sorted(NAMES)[0]
    texts = export_texts(stored())
    texts["summary"]["de"][0]["text"] = f"Laut {name} gilt das."
    texts["checks"]["warnings"] = [name]
    found = {x.where: x.target for x in _name_findings(report(texts))}
    assert found == {
        f"nr-5216: businesses.{BID}.texts.summary.de[0].text": TextTarget(BID, "summary", "de"),
        f"nr-5216: businesses.{BID}.texts.checks.warnings[0]": None,
    }


def test_shown_kind_against_rule_carries_target(tmp_path):
    """text_withheld an einer erschienenen Textart (Freigaberegel der Datei) hat ein Ziel, die
    unerklärte Sperre ohne KI-Prüfung (checks.aiCheck) nicht."""
    file = stored("fail", [rule("person_name", "summary", "de")])
    f = run(report(export_texts(file)), file, tmp_path / "a")
    assert [(x.code, x.target) for x in f.errors()] == [
        ("text_withheld", TextTarget(BID, "summary", None))
    ]
    file = chat_file()
    f = run(report(export_texts(file, withheld=("summary",), ai=False)), file, tmp_path / "b")
    assert [(x.code, x.target) for x in f.errors()] == [("text_withheld", None)]


# Liste der Textbefunde (--text-findings) ---------------------------------------------------


def _error(f: Findings, code: str, target: TextTarget | None, where: str = "nr-5216: x") -> None:
    f.error("P1", code, where, "Testbefund", expected="a", actual="b", target=target)


def test_collect_only_texts():
    f = Findings()
    _error(f, "text_quote_not_found", TextTarget(BID, "summary", "de"))
    _error(f, "text_quote_not_found", TextTarget(BID, "summary", "de"), "nr-leg52: x")
    _error(f, "person_name", TextTarget(BID, "teaser", "fr"))
    _error(f, "text_withheld", TextTarget(BID - 1, "summaryEasy", None))
    f.warning("P4", "mismatch", "nr-5216: totals", "nur Warnung")
    result = collect_text_findings(f, CODES)
    assert result.only_texts and result.hard == 0 and result.businesses == 2
    assert result.items == [
        {"business": BID - 1, "kind": "summaryEasy", "lang": None, "code": "text_withheld"},
        {"business": BID, "kind": "teaser", "lang": "fr", "code": "person_name"},
        {"business": BID, "kind": "summary", "lang": "de", "code": "text_quote_not_found"},
    ]


@pytest.mark.parametrize(
    ("code", "target"),
    [
        ("mismatch", None),  # Zahl falsch: nie ein Textbefund
        ("person_name", None),  # ohne Geschäft und Textart: hart
        ("text_file_mismatch", TextTarget(BID, "summary", "de")),  # Code nicht in der Liste
        ("text_quote_not_found", TextTarget(0, "summary", "de")),  # keine ID
        ("text_quote_not_found", TextTarget(BID, "title", "de")),  # keine Textart
        ("text_quote_not_found", TextTarget(BID, "summary", "en")),  # keine Sprache
    ],
)
def test_collect_hard_error_blocks(code, target):
    """Mutationsprobe: Ein einziger Fehler ohne gültiges Ziel oder mit anderem Code macht den
    Lauf hart rot, die Textbefunde stehen trotzdem in der Liste."""
    f = Findings()
    _error(f, "text_quote_not_found", TextTarget(BID, "summary", "de"))
    _error(f, code, target)
    result = collect_text_findings(f, CODES)
    assert not result.only_texts and result.hard == 1
    assert [x["business"] for x in result.items] == [BID]


def test_collect_green_run():
    f = Findings()
    f.warning("P4", "person_name_official", "nr-5216: x", "amtlicher Text")
    result = collect_text_findings(f, CODES)
    assert result.items == [] and not result.only_texts


def test_written_list_is_input_of_pipeline(tmp_path):
    """Die Liste hat genau das Eingabeformat von --withhold-texts (docs/texte.md): JSON-Liste,
    business als ganze Zahl, kind, lang (oder null), code."""
    f = Findings()
    _error(f, "text_quote_not_found", TextTarget(BID, "summary", "de"))
    _error(f, "person_name", TextTarget(BID, "teaser", None))
    path = tmp_path / "befunde" / "texte.json"
    write_text_findings(collect_text_findings(f, CODES), path)
    data = json.loads(path.read_text("utf-8"))
    assert data == [
        {"business": BID, "kind": "teaser", "lang": None, "code": "person_name"},
        {"business": BID, "kind": "summary", "lang": "de", "code": "text_quote_not_found"},
    ]
    assert read_withhold_list(path) == (data, [])


@pytest.mark.parametrize(
    "content",
    [
        "{}",
        "nicht json",
        '[{"business": "20265002", "kind": "summary", "code": "a"}]',
        '[{"business": true, "kind": "summary", "code": "a"}]',
        '[{"business": 0, "kind": "summary", "code": "a"}]',
        '[{"business": 1, "kind": "title", "code": "a"}]',
        '[{"business": 1, "kind": "summary", "lang": "en", "code": "a"}]',
        '[{"business": 1, "kind": "summary", "code": "A"}]',
        '[{"business": 1, "kind": "summary"}]',
        '[{"business": 1, "kind": "summary", "code": "a", "number": "26.001"}]',
        "[1]",
    ],
)
def test_read_withhold_list_rejects_other_forms(tmp_path, content):
    path = tmp_path / "liste.json"
    path.write_text(content, encoding="utf-8")
    items, problems = read_withhold_list(path)
    assert problems and items == []


def test_read_withhold_list_doc_example(tmp_path):
    path = tmp_path / "liste.json"
    path.write_text(
        '[{"business": 20265002, "kind": "summary", "lang": "de", "code": '
        '"text_quote_not_found"}, {"business": 20264711, "kind": "teaser", "code": '
        '"person_name"}]',
        encoding="utf-8",
    )
    items, problems = read_withhold_list(path)
    assert problems == [] and [x["lang"] for x in items] == ["de", None]


# Zweiter Lauf: zurückgehaltene Texte stehen nicht im Export (--withhold-texts) -------------


def test_listed_kind_must_not_have_sentences():
    file = stored()
    items = [{"business": BID, "kind": "summary", "lang": "de", "code": "text_quote_not_found"}]
    good = report(export_texts(file, withheld=("summary",)))
    f = Findings()
    check_withheld_list({"nr-5216": good}, items, f, "liste.json")
    assert f.errors() == []
    # Mutationsprobe: die Pipeline hätte die Liste nicht angewendet
    bad = report(export_texts(file))
    f = Findings()
    check_withheld_list({"nr-5216": bad}, items, f, "liste.json")
    assert [(x.code, x.where, x.actual) for x in f.errors()] == [
        ("text_withheld_listed", "nr-5216: businesses[26.001].texts.summary", list(LANGS))
    ]


def test_listed_teaser_means_no_texts():
    items = [{"business": BID, "kind": "teaser", "lang": None, "code": "person_name"}]
    gone = texts_withheld_report({"teaser": ["person_name"]})
    other = {"id": "nr-5215", "businesses": {}}  # Geschäft nicht im Bericht: kein Befund
    f = Findings()
    check_withheld_list({"nr-5216": gone, "nr-5215": other}, items, f, "liste.json")
    assert f.errors() == []
    f = Findings()
    check_withheld_list({"nr-5216": report(export_texts(stored()))}, items, f, "liste.json")
    assert [(x.code, x.expected) for x in f.errors()] == [("text_withheld_listed", "kein texts")]


def test_flow_first_run_list_second_export(tmp_path):
    """Ablauf im Zeitplan: erster Export rot nur mit Textbefunden -> Liste -> zweiter Export
    mit der Liste (Vermerk withheldByChecks) -> Prüfung grün, auch gegen die Liste."""
    file = chat_file()
    first = report(export_texts(file, ai=False))
    first["businesses"][str(BID)]["texts"]["summary"]["de"][0]["facts"][0]["quote"] = "Erfunden"
    f = run(first, file, tmp_path / "a")
    check_quotes(first, [snapshot(tmp_path / "a")], f)
    result = collect_text_findings(f, CODES)
    assert not f.ok and result.only_texts
    path = tmp_path / "liste.json"
    write_text_findings(result, path)
    items, problems = read_withhold_list(path)
    assert problems == [] and [(x["business"], x["kind"]) for x in items] == [(BID, "summary")]
    # zweiter Export nach der Regel (Schritt 3 und 4): summary gesperrt und vermerkt
    second = report(
        by_checks(
            export_texts(file, withheld=("summary",), ai=False),
            {"summary": sorted({x["code"] for x in items})},
        )
    )
    f = run(second, file, tmp_path / "b")
    check_quotes(second, [snapshot(tmp_path / "b")], f)
    check_withheld_list({"nr-5216": second}, items, f, path.name)
    check_withheld_covered({"nr-5216": second}, items, f, path.name)
    assert f.ok, [(x.code, x.where) for x in f.errors()]


# Zweiter Lauf: jeder Vermerk ist durch die Liste gedeckt (--withhold-texts, Befund R11) -----

VERMERK = "nr-5216: businesses[26.001].texts.checks.withheldByChecks"


def _entry(kind: str, code: str, business: int = BID, lang: str | None = None) -> dict:
    return {"business": business, "kind": kind, "lang": lang, "code": code}


def _covered(reports: dict[str, dict], items: list[dict]) -> list[tuple]:
    f = Findings()
    check_withheld_covered(reports, items, f, "liste.json")
    assert all(x.code == "text_withheld_unlisted" and x.target is None for x in f.errors())
    return [(x.where, x.expected, x.actual) for x in f.errors()]


def _summary_withheld(codes: list[str]) -> dict:
    texts = export_texts(chat_file(), withheld=("summary",), ai=False)
    return report(by_checks(texts, {"summary": codes}))


def test_vermerk_covered_by_list():
    """Codes der Liste zur Textart zusammengefasst, alphabetisch, ohne Wiederholung; die
    Sprache spielt keine Rolle. Ein Eintrag der Liste ohne Vermerk ist kein Befund."""
    rep = _summary_withheld(["person_name", "text_quote_not_found"])
    items = [
        _entry("summary", "text_quote_not_found", lang="de"),
        _entry("summary", "text_quote_not_found", lang="fr"),
        _entry("summary", "person_name"),
        _entry("summaryEasy", "person_name"),  # schon von der Pipeline gesperrt
        _entry("summary", "person_name", business=BID + 1),  # nicht im Bericht
    ]
    assert _covered({"nr-5216": rep}, items) == []


def test_vermerk_without_list_entry_is_error():
    """Mutationsprobe: Vermerk, den keine Liste deckt (andere Textart, anderes Geschäft, leer)."""
    rep = _summary_withheld(["text_quote_not_found"])
    expected = [(f"{VERMERK}.summary", f"Eintrag business {BID}, kind summary",
                 ["text_quote_not_found"])]  # fmt: skip
    assert _covered({"nr-5216": rep}, []) == expected
    assert _covered({"nr-5216": rep}, [_entry("teaser", "text_quote_not_found")]) == expected
    other = [_entry("summary", "text_quote_not_found", business=BID + 1)]
    assert _covered({"nr-5216": rep}, other) == expected


def test_vermerk_codes_must_match_list():
    """Mutationsprobe: Codes des Vermerks nicht die der Liste (fehlend, zusätzlich, anders)."""
    rep = _summary_withheld(["text_quote_not_found"])
    items = [_entry("summary", "text_quote_not_found"), _entry("summary", "person_name")]
    assert _covered({"nr-5216": rep}, items) == [
        (f"{VERMERK}.summary", ["person_name", "text_quote_not_found"], ["text_quote_not_found"])
    ]
    assert _covered({"nr-5216": rep}, [_entry("summary", "person_name")]) == [
        (f"{VERMERK}.summary", ["person_name"], ["text_quote_not_found"])
    ]
    # Folge und Wiederholung meldet die Form (text_withheld_by_checks), nicht dieser Abgleich
    unsorted = _summary_withheld(["text_quote_not_found", "person_name"])
    assert _covered({"nr-5216": unsorted}, items) == []


def test_rule8_summary_easy_not_in_vermerk():
    """Antragsregel (Schritt 8): Die Liste nennt nur die Zusammenfassung; die einfache Sprache
    sperrt die Pipeline selbst, sie steht unter withheld, nicht unter withheldByChecks.
    Mutationsprobe: die einfache Sprache doch vermerkt."""
    items = [_entry("summary", "text_quote_not_found")]
    texts = export_texts(rule8_file(), withheld=("summary", "summaryEasy"), ai=False)
    good = report(by_checks(copy.deepcopy(texts), {"summary": ["text_quote_not_found"]}))
    assert _covered({"nr-5216": good}, items) == []
    bad = report(
        by_checks(
            texts, {"summary": ["text_quote_not_found"], "summaryEasy": ["text_quote_not_found"]}
        )
    )
    f = Findings()
    check_withheld_covered({"nr-5216": bad}, items, f, "liste.json")
    assert [x.where for x in f.errors()] == [f"{VERMERK}.summaryEasy"]
    assert "Regel 8" in f.errors()[0].message


def test_texts_withheld_by_checks_covered():
    """Teaser zurückgehalten (textsWithheldByChecks): jede Textart des Vermerks in der Liste.
    Mutationsprobe: summary vermerkt, Liste nennt nur den Teaser."""
    rep = texts_withheld_report({"teaser": ["person_name"], "summary": ["text_quote_not_found"]})
    items = [_entry("teaser", "person_name"), _entry("summary", "text_quote_not_found")]
    assert _covered({"nr-5216": rep}, items) == []
    assert _covered({"nr-5216": rep}, items[:1]) == [
        (
            "nr-5216: businesses[26.001].textsWithheldByChecks.summary",
            f"Eintrag business {BID}, kind summary",
            ["text_quote_not_found"],
        )
    ]


def test_vermerk_in_every_report():
    """Jeder Bericht, der das Geschäft führt (Session, Legislatur, Sachbereich), wird geprüft.
    Mutationsprobe: nur der Legislaturbericht vermerkt einen nicht gelisteten Code."""
    items = [_entry("summary", "text_quote_not_found")]
    session = _summary_withheld(["text_quote_not_found"])
    texts = export_texts(chat_file(), withheld=("summary",), ai=False, facts=False)
    leg = report(by_checks(texts, {"summary": ["person_name"]}), kind="legislature")
    leg["id"] = "nr-leg52"
    found = _covered({"nr-5216": session, "nr-leg52": leg}, items)
    assert [w.split(":")[0] for w, _, _ in found] == ["nr-leg52"]


def test_vermerk_with_unclear_business_id():
    """Mutationsprobe: Schlüssel und id widersprechen sich, der Vermerk ist keiner ID zuzuordnen."""
    rep = _summary_withheld(["text_quote_not_found"])
    rep["businesses"][str(BID)]["id"] = BID + 1
    found = _covered({"nr-5216": rep}, [_entry("summary", "text_quote_not_found")])
    assert [(w, e.split(" ")[0]) for w, e, _ in found] == [(f"{VERMERK}.summary", "Schlüssel")]


def test_run_checks_vermerke_only_with_list(tmp_path):
    """verify.run: ohne --withhold-texts ist ein Vermerk ohne Befund kein Fehler (wie bisher);
    mit Liste ohne passenden Eintrag text_withheld_unlisted; mit ungültiger Liste nur
    text_withhold_list (kein Folgefehler)."""
    from checks.verify import run as verify_run

    doc = example("session")
    b = doc["businesses"].pop("k1")
    b["id"] = BID
    b["texts"] = _example(("ref", "BusinessTexts"))
    b["texts"]["checks"]["withheldByChecks"] = {"summary": ["text_quote_not_found"]}
    doc["businesses"][str(BID)] = b
    folder = tmp_path / "export"
    folder.mkdir()
    (folder / "nr-5216.json").write_text(json.dumps(doc), encoding="utf-8")
    plain, _ = verify_run([folder], None, None)
    assert "text_withheld_unlisted" not in plain.codes()
    empty = tmp_path / "leer.json"
    empty.write_text("[]", "utf-8")
    listed, _ = verify_run([folder], None, None, withhold_texts=empty)
    assert "text_withheld_unlisted" in listed.codes("error")
    assert all("(erwartet" in console_line(x) for x in listed.errors()
               if x.code == "text_withheld_unlisted")  # fmt: skip
    bad = tmp_path / "kaputt.json"
    bad.write_text("{}", "utf-8")
    broken, _ = verify_run([folder], None, None, withhold_texts=bad)
    assert "text_withhold_list" in broken.codes("error")
    assert "text_withheld_unlisted" not in broken.codes()


# Aufruf: checks verify --text-findings und --withhold-texts --------------------------------


def _main(monkeypatch, tmp_path, findings: Findings, *extra: str) -> int:
    from checks.withhold import collect_text_findings as collect

    result = collect(findings, CODES)
    meta = {
        "combined": [],
        "text_findings": {
            "onlyTexts": result.only_texts,
            "hardErrors": result.hard,
            "items": result.items,
        },
    }
    seen = {}

    def fake_run(*args):
        seen["args"] = args
        return findings, meta

    monkeypatch.setattr(cli, "run", fake_run)
    argv = ["checks", "verify", "--export", str(tmp_path), *extra]
    monkeypatch.setattr(sys, "argv", argv)
    code = cli.main()
    seen["code"] = code
    return code


def test_cli_exit_codes(monkeypatch, tmp_path, capsys):
    out = tmp_path / "texte.json"
    texts_only = Findings()
    _error(texts_only, "text_quote_not_found", TextTarget(BID, "summary", "de"))
    assert _main(monkeypatch, tmp_path, texts_only, "--text-findings", str(out)) == 3
    assert ONLY_TEXTS_EXIT == 3
    assert json.loads(out.read_text("utf-8"))[0]["business"] == BID
    assert "nur Textbefunde" in capsys.readouterr().out
    # ohne --text-findings bleibt es Exit 1 (bisherige Aufrufe unverändert)
    assert _main(monkeypatch, tmp_path, texts_only) == 1
    hard = copy.deepcopy(texts_only)
    _error(hard, "mismatch", None)
    assert _main(monkeypatch, tmp_path, hard, "--text-findings", str(out)) == 1
    assert len(json.loads(out.read_text("utf-8"))) == 1  # Liste trotzdem geschrieben
    assert _main(monkeypatch, tmp_path, Findings(), "--text-findings", str(out)) == 0
    assert json.loads(out.read_text("utf-8")) == []


def test_run_reads_withhold_list_and_reports_text_findings(tmp_path):
    """verify.run: ungültige Liste ist ein Fehler, meta führt die Textbefunde."""
    from checks.verify import run as verify_run

    folder = tmp_path / "export"
    folder.mkdir()
    (folder / "nr-5216.json").write_text(json.dumps(example("session")), encoding="utf-8")
    bad = tmp_path / "liste.json"
    bad.write_text('[{"business": "26.001", "kind": "summary", "code": "x"}]', "utf-8")
    findings, meta = verify_run([folder], None, tmp_path / "out", withhold_texts=bad)
    assert "text_withhold_list" in findings.codes("error")
    assert meta["text_findings"]["onlyTexts"] is False
    report_json = json.loads((tmp_path / "out" / "pruefbericht.json").read_text("utf-8"))
    assert report_json["text_findings"]["hardErrors"] >= 1
    assert all("target" not in x or x["target"] for x in report_json["findings"])
