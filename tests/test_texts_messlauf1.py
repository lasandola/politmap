"""Korrekturen nach dem ersten Messlauf am Prüfsatz (12.12.2026): zweite Meinung verwirft
nur mit einer Stelle aus der Grundlage, Korrektur mit klarem Auftrag und Pflicht zur
Änderung."""

import json
import re

import httpx
import pytest

from pipeline.texts.generate import (
    _check_changed,
    _correction_validator,
    _evidence_found,
    ai_check,
    confirm_evidence,
    correction_messages,
    must_change,
)
from pipeline.texts.llm import ChatClient
from pipeline.texts.settings import TextSettings
from tests.test_texts_generate import check_answer, wire
from tests.test_texts_glossary import SETTINGS, _record

CHECKER = SETTINGS.model("qwen-27b")
FINDING = {"issue": "translation", "explanation": "x"}


def test_evidence_must_stand_in_the_corpus():
    corpus = ["Le Conseil fédéral propose de rejeter la motion.", "Laut Begründung fehlt Geld."]
    assert _evidence_found("propose de rejeter", corpus)
    assert _evidence_found("LE CONSEIL fédéral … la motion", corpus)  # Teile mit Auslassung
    assert not _evidence_found("propose d'accepter", corpus)
    assert not _evidence_found("", corpus) and not _evidence_found(" … ", corpus)
    # Review: ganze Wörter, Mindestzahl Wörter
    assert not _evidence_found("r", corpus) and not _evidence_found("e … d", corpus)
    assert not _evidence_found("propose de", corpus, min_words=3)
    assert _evidence_found("Conseil fédéral propose", corpus, min_words=3)


def test_unsupported_may_only_be_dismissed_with_own_quotes(tmp_path):
    """Review: «Beleg passt nicht» lässt sich nicht mit einem anderen Feld verwerfen."""
    src, record = _record(tmp_path)
    finding = {"check": "ai_unsupported", "lang": "de", "text": "summary", "sentence": 2}
    own = confirm_evidence(src, record, SETTINGS, finding)
    full = confirm_evidence(src, record, SETTINGS, {**finding, "check": "ai_other"})
    assert len(own) < len(full)
    quotes = {
        record["facts"][int(i[1:]) - 1]["quote"]
        for i in record["texts"]["de"]["summary"][1]["facts"]
    }
    assert quotes <= set(own)


def test_corpus_holds_quotes_source_glossary_and_german_sentence(tmp_path):
    src, record = _record(tmp_path)
    finding = {"check": "ai_translation", "lang": "fr", "text": "summary", "sentence": 2}
    corpus = confirm_evidence(src, record, SETTINGS, finding)
    german = record["texts"]["de"]["summary"][1]["text"]
    french = record["texts"]["fr"]["summary"][1]["text"]
    assert german in corpus and french not in corpus
    assert any("Le Conseil fédéral a adopté" in c for c in corpus)
    assert any("Commission de la sécurité sociale" in c for c in corpus)
    # Für einen deutschen Satz kein fremdsprachiger Text
    de = confirm_evidence(src, record, SETTINGS, {**finding, "lang": "de"})
    assert not any("Le Conseil fédéral a adopté" in c for c in de)


# Zweite Meinung: seit texts.yaml 0.12.0 aus, der Code bleibt (ai_check.confirm)
# und nur erreichbar, wenn auch fr und it sperren (ai_check.blocking_languages, seit 0.14.0 nur de)
CONFIRM = TextSettings(
    raw={
        **SETTINGS.raw,
        "ai_check": {
            **SETTINGS.raw["ai_check"],
            "confirm": True,
            "blocking_languages": ["de", "fr", "it"],
        },
    },
    prompts=SETTINGS.prompts,
)


def _client(log, confirm):
    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "zweite Meinung" in system:
            log.append(body["messages"][-1]["content"])  # bei der Nachfrage: der Fehler
            content = confirm(user)
        else:
            content = check_answer(user)
            if content["sentences"][0]["id"] == "fr.teaser.1":
                words = user.split("[fr.teaser.1] ")[1].split()[0]
                content["sentences"][0]["verdict"] = "problem"
                content["sentences"][0]["findings"] = [{**FINDING, "words": words}]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    return ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))


def _dismiss(evidence):
    return lambda user: {"confirmed": False, "words": "", "evidence": evidence, "reason": "x"}


def test_dismissal_with_german_sentence_as_evidence(tmp_path):
    src, record = _record(tmp_path)
    german = record["texts"]["de"]["teaser"][0]["text"]
    log: list = []
    r = ai_check(src, record, CONFIRM, CHECKER, _client(log, _dismiss(german)))
    ai = r["checks"]["ai"]
    assert len(log) == 1 and ai["findings"] == []
    (d,) = ai["dismissed"]
    assert d["evidence"] == german and d["lang"] == "fr"


@pytest.mark.parametrize("evidence", ["", "steht nirgends", "SENTENCE"])
def test_dismissal_without_valid_evidence_keeps_the_finding(tmp_path, evidence):
    src, record = _record(tmp_path)
    if evidence == "SENTENCE":  # aus dem beurteilten Satz selbst: zählt nicht
        evidence = record["texts"]["fr"]["teaser"][0]["text"]
    log: list = []
    r = ai_check(src, record, CONFIRM, CHECKER, _client(log, _dismiss(evidence)))
    (f,) = r["checks"]["ai"]["findings"]
    assert len(log) == 2  # Nachfrage mit dem Fehler
    assert "steht nicht wörtlich in den Zitaten" in log[1]
    assert f["confirmation"] == "zweite Meinung ohne gültige Antwort"
    assert "dismissed" not in r["checks"]["ai"] and r["checks"]["status"] == "fail"


def test_correction_names_the_task_per_rule(tmp_path):
    src, record = _record(tmp_path)
    fails = [
        {
            "check": "number_not_in_quotes",
            "lang": "de",
            "text": "summary",
            "sentence": 2,
            "detail": "Zahl ohne Beleg: 2023",
        },
        {
            "check": "missing_attribution",
            "lang": "de",
            "text": "summaryEasy",
            "sentence": 1,
            "detail": "stützt sich auf die Begründung, nennt aber nicht, wer das sagt",
        },
    ]
    targets = ["de.summary.2", "de.summaryEasy.1"]
    system, user = correction_messages(src, record, SETTINGS, fails, targets)
    assert "Auftrag: Nimm diese Zahl aus dem Satz" in user
    assert "Auftrag: Der Satz muss sagen, wer das sagt" in user
    assert "kommt nie unverändert zurück" in system
    wanted = must_change(record, fails, targets)
    assert wanted["de.summary.2"]["numbers"] == ["2023"]
    assert wanted["de.summaryEasy.1"]["text"] == record["texts"]["de"]["summaryEasy"][0]["text"]


def test_correction_must_change_flagged_sentence():
    wanted = {"text": "Im Oktober 2023 kam der Bericht.", "facts": ["f1"], "numbers": ["2023"]}
    with pytest.raises(ValueError, match="unverändert"):
        same = [{"text": "Im Oktober\u00a02023 kam der Bericht. [f1]", "facts": ["f1"]}]
        _check_changed("de.summary.2", same, {**wanted, "strip": re.compile(r"\[f\d\]")})
    with pytest.raises(ValueError, match="Zahl ohne Beleg steht noch im Satz: 2023"):
        _check_changed("de.summary.2", [{"text": "2023 kam ein Bericht."}], wanted)
    _check_changed("de.summary.2", [{"text": "Dann kam der Bericht.", "facts": ["f1"]}], wanted)
    # Review: gleicher Wortlaut mit anderem Fakt ist eine Änderung; belegte Zahl darf bleiben
    other = [{"text": "Im Oktober 2023 kam der Bericht.", "facts": ["f3"]}]
    with pytest.raises(ValueError, match="Zahl ohne Beleg"):
        _check_changed("de.summary.2", other, wanted)
    _check_changed("de.summary.2", other, {**wanted, "allowed": ["2023"]})
    _check_changed("de.summary.2", [], wanted)  # Weglassen ist erlaubt
    validate = _correction_validator(["de.summary.2"], ["f1"], {"de.summary.2": wanted})
    with pytest.raises(ValueError, match="unverändert"):
        validate(
            {
                "sentences": [
                    {
                        "id": "de.summary.2",
                        "replacement": [{"text": wanted["text"], "facts": ["f1"]}],
                    }
                ]
            }
        )
