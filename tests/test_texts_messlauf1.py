"""Korrekturen nach dem ersten Messlauf am Prüfsatz (12.12.2026): Korrektur mit klarem Auftrag
und Pflicht zur Änderung."""

import re

import pytest

from pipeline.texts.generate import (
    _check_changed,
    _correction_validator,
    correction_messages,
    must_change,
)
from tests.test_texts_glossary import SETTINGS, _record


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
