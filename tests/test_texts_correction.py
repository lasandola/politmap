"""Korrekturrunde für Regelbefunde und Nachfrage bei der KI-Prüfung (Attrappen, kein Modell)."""

import json
import re

import httpx
import pytest

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.generate import (
    ai_check,
    correction_messages,
    correction_targets,
    generate_record,
    rule_fails,
    sentence_ids,
)
from pipeline.texts.llm import ChatClient, ModelError
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import load_sources
from tests.test_texts_generate import TEXTS, check_answer, fake_server, motion_snapshot
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()
WRITER = SETTINGS.model("apertus-8b")
CHECKER = SETTINGS.model("qwen-27b")


def settings_with(change) -> TextSettings:
    raw_ = json.loads(json.dumps(SETTINGS.raw))
    change(raw_)
    return TextSettings(raw=raw_, prompts=SETTINGS.prompts)


@pytest.fixture
def source(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    return load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]


def _texts(change) -> dict:
    texts = json.loads(json.dumps(TEXTS))
    change(texts)
    return texts


LONG_TEASER = "Gemeinden sollen künftig für ihre Prüfungen Geld erhalten, " * 3


def _long_teaser(t):
    t["de"]["teaser"][0]["text"] = LONG_TEASER.strip()


def _write(src, settings=SETTINGS, log=None, **server):
    log = [] if log is None else log
    client = ChatClient(WRITER.endpoint, transport=fake_server(log, **server))
    return generate_record(src, settings, WRITER, client), log


def test_clean_text_gets_no_correction(source):
    record, log = _write(source)
    assert "correction" not in record["generated"]
    assert "correct" not in _systems(log)


def test_correction_fixes_only_flagged_sentences(source):
    fixed = "Gemeinden sollen Geld für Prüfungen erhalten."

    def fix(sid, s):
        return [{"text": fixed, "facts": ["f2"]}] if sid == "de.teaser.1" else None

    record, log = _write(source, texts=_texts(_long_teaser), fix=fix)
    assert _systems(log) == ["facts", "texts", "texts", "texts", "correct"]
    corr = record["generated"]["correction"]
    assert corr["rounds"] == 1 and corr["changedSentences"] == 1
    assert [(x["check"], x["lang"], x["text"]) for x in corr["before"]] == [
        ("too_long", "de", "teaser")
    ]
    assert record["texts"]["de"]["teaser"] == [{"text": fixed, "facts": ["f2"]}]
    # Alle übrigen Sätze bleiben, wie sie waren
    for lang in SETTINGS.languages:
        for kind in ("summary", "summaryEasy"):
            assert record["texts"][lang][kind] == TEXTS[lang][kind]
    assert not rule_fails(record)
    # Der Korrekturauftrag zählt zum Verbrauch des Schreibens (Kostendeckel)
    assert record["generated"]["usage"]["calls"] == 5
    # Auftrag: nur der Satz des Befunds ist freigegeben, alle Sätze als Kontext
    user = log[-1]["messages"][1]["content"]
    assert "Ändern darfst du nur diese Sätze: de.teaser.1" in user
    assert "- de.teaser (ganzer Text): too_long (" in user
    assert "[it.summaryEasy.2]" in user


def test_correction_may_split_a_sentence(source):
    long = "Gemeinden bekommen künftig für jede einzelne Prüfung im ganzen Jahr " * 2

    def change(t):
        t["de"]["summaryEasy"][1]["text"] = long.strip() + "."

    def fix(sid, s):
        return [
            {"text": "Gemeinden bekommen Geld.", "facts": ["f2"]},
            {"text": "Es sind bis zu 1'500 Franken im Jahr.", "facts": ["f2"]},
        ]

    record, _ = _write(source, texts=_texts(change), fix=fix)
    corr = record["generated"]["correction"]
    assert [x["check"] for x in corr["before"]] == ["sentence_too_long"]
    assert len(record["texts"]["de"]["summaryEasy"]) == 3
    assert record["texts"]["de"]["summaryEasy"][0] == TEXTS["de"]["summaryEasy"][0]
    assert not rule_fails(record)


def test_correction_cannot_add_facts(source):
    """Fakten ausserhalb der Belegliste: Antwort ungültig, Text bleibt gesperrt."""

    def fix(sid, s):
        return [{"text": "Gemeinden erhalten Geld.", "facts": ["f9"]}]

    record, log = _write(source, texts=_texts(_long_teaser), fix=fix)
    corr = record["generated"]["correction"]
    assert "Fakten nicht in der Belegliste: f9" in corr["error"]
    assert corr["changedSentences"] == 0
    assert record["texts"]["de"]["teaser"][0]["text"] == LONG_TEASER.strip()
    assert record["checks"]["status"] == "fail"
    # Beide Versuche zählen: Belegliste, 3 Sprachen, 2 Korrekturversuche
    assert record["generated"]["usage"]["calls"] == 6
    assert "error" not in record


def test_correction_cannot_touch_other_sentences():
    from pipeline.texts.generate import _correction_validator

    validate = _correction_validator(["de.teaser.1"], ["f1", "f2"])
    ok = {"id": "de.teaser.1", "replacement": [{"text": "Satz.", "facts": ["f1"]}]}
    validate({"sentences": [ok]})
    other = {"id": "de.summary.1", "replacement": [{"text": "Satz.", "facts": ["f1"]}]}
    with pytest.raises(ValueError, match="darf nicht geändert werden"):
        validate({"sentences": [ok, other]})
    with pytest.raises(ValueError, match="ohne Eintrag"):
        validate({"sentences": []})
    with pytest.raises(ValueError, match="ohne Fakten"):
        validate(
            {"sentences": [{"id": "de.teaser.1", "replacement": [{"text": "S.", "facts": []}]}]}
        )
    with pytest.raises(ValueError, match="doppelt"):
        validate({"sentences": [ok, ok]})


def test_only_one_correction_round(source):
    """Bleibt nach der Korrektur ein Befund fail, folgt keine zweite."""
    record, log = _write(source, texts=_texts(_long_teaser))  # Attrappe ändert nichts
    assert _systems(log).count("correct") == 1
    corr = record["generated"]["correction"]
    assert corr["rounds"] == 1 and corr["changedSentences"] == 0
    assert record["checks"]["status"] == "fail"


def test_correction_can_be_switched_off(source):
    off = settings_with(lambda r: r["correction"].update(enabled=False))
    record, log = _write(source, settings=off, texts=_texts(_long_teaser))
    assert "correct" not in _systems(log) and "correction" not in record["generated"]


def test_targets_whole_text_and_uncorrectable(source):
    record, _ = _write(source)
    where = sentence_ids(record, SETTINGS)
    whole = {"check": "too_long", "level": "fail", "lang": "fr", "text": "summary"}
    one = {"check": "banned_term", "level": "fail", "lang": "de", "text": "teaser", "sentence": 1}
    assert correction_targets([whole, one], where) == [
        "de.teaser.1",
        "fr.summary.1",
        "fr.summary.2",
    ]
    quote = {"check": "quote_not_found", "level": "fail", "lang": "de"}
    assert correction_targets([one, quote], where) == []


def test_correction_prompt_names_limits_from_config(source):
    record, _ = _write(source)
    tight = settings_with(lambda r: r["limits"]["teaser"].update(max_chars=97))
    fails = [{"check": "too_long", "level": "fail", "lang": "de", "text": "teaser", "detail": "x"}]
    system, _ = correction_messages(source, record, tight, fails, ["de.teaser.1"])
    assert "höchstens 97 Zeichen" in system and "{{" not in system
    words = SETTINGS.limit("summaryEasy", "max_words_per_sentence")
    assert f"höchstens {words} Wörter" in system
    assert "statementOfReasons" in system and "laut" in system
    assert "correct" in SETTINGS.prompts and SETTINGS.prompt_version == "5"


def test_missing_attribution_is_corrected(tmp_path):
    """Muster aus Test 2: Satz aus der Begründung ohne Zuschreibung."""
    folder = motion_snapshot(tmp_path / "raw")
    for lang in ("de", "fr", "it"):
        path = folder / "businesses" / f"20269999_{lang}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        envelope["payload"]["texts"]["statementOfReasons"] = (
            "<p>Ein Register schafft Übersicht über alle Testgeräte im Land.</p>"
        )
        path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
    src = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]
    facts = [
        {
            "id": "f1",
            "field": "submittedText",
            "statement": "Register verlangt.",
            "quote": "Der Bundesrat wird beauftragt, ein Register für Testgeräte einzuführen.",
        },
        {
            "id": "f2",
            "field": "statementOfReasons",
            "statement": "Laut Begründung schafft das Register Übersicht.",
            "quote": "Ein Register schafft Übersicht über alle Testgeräte im Land.",
        },
        {
            "id": "f3",
            "field": "responseProposal",
            "statement": "Der Bundesrat beantragt die Ablehnung.",
            "quote": "Ablehnung",
        },
    ]
    lines = {
        "de": (
            "Eine Motion verlangt ein Register für Testgeräte.",
            "Das Register schafft Übersicht über die Geräte.",
            "Der Bundesrat beantragt die Ablehnung.",
            "Laut Begründung schafft das Register Übersicht.",
        ),
        "fr": (
            "Une motion demande un registre des appareils de test.",
            "Le registre donne une vue d'ensemble des appareils.",
            "Le Conseil fédéral propose le rejet.",
            "Selon le développement, le registre donne une vue d'ensemble.",
        ),
        "it": (
            "Una mozione chiede un registro degli apparecchi di test.",
            "Il registro offre una visione d'insieme degli apparecchi.",
            "Il Consiglio federale propone di respingere.",
            "Secondo la motivazione il registro offre una visione d'insieme.",
        ),
    }

    def texts(lang):
        ask, reason, position, _ = lines[lang]
        return {
            "teaser": [{"text": ask, "facts": ["f1"]}],
            "summary": [
                {"text": ask, "facts": ["f1"]},
                {"text": reason, "facts": ["f2"]},
                {"text": position, "facts": ["f3"]},
            ],
            "summaryEasy": [
                {"text": ask, "facts": ["f1"]},
                {"text": position, "facts": ["f3"]},
            ],
        }

    seen = []

    def handler(request):
        body = json.loads(request.content)
        system = body["messages"][0]["content"]
        if "Belegliste an" in system:
            content = {"facts": facts}
        elif "drei kurze Texte" in system:
            name = re.search(r"Sprache: (\w+)", system).group(1)
            content = texts({"Deutsch": "de", "Französisch": "fr", "Italienisch": "it"}[name])
        else:
            user = body["messages"][1]["content"]
            seen.append(user)
            content = {
                "sentences": [
                    {
                        "id": f"{lang}.summary.2",
                        "replacement": [{"text": lines[lang][3], "facts": ["f2"]}],
                    }
                    for lang in ("de", "fr", "it")
                ]
            }
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
        )

    client = ChatClient(WRITER.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, WRITER, client)
    before = {(x["check"], x["lang"]) for x in record["generated"]["correction"]["before"]}
    assert ("missing_attribution", "de") in before
    assert record["generated"]["correction"]["changedSentences"] == 3
    assert not any(x["check"] == "missing_attribution" for x in record["checks"]["rules"])
    assert record["texts"]["de"]["summary"][1]["text"].startswith("Laut Begründung")
    assert "Ändern darfst du nur diese Sätze: de.summary.2, fr.summary.2, it.summary.2" in seen[0]
    assert "missing_attribution" in seen[0]


# Nachfrage bei der KI-Prüfung


def _checker(rewrite, log):
    """Prüfer, dessen erste Antwort rewrite verändert (z. B. ein Urteil weglässt)."""

    def handler(request):
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        log.append(user)
        data = check_answer(user)
        if len(log) == 1:
            rewrite(data["sentences"])
        text = json.dumps(data, ensure_ascii=False)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": text}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    return ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))


def test_missing_verdicts_are_asked_again(source):
    record, _ = _write(source)
    log: list = []

    words = record["texts"]["de"]["summary"][0]["text"].split()[0]

    def drop(s):
        s[1]["verdict"] = "problem"
        s[1]["findings"] = [{"issue": "other", "words": words, "explanation": "x"}]
        del s[2:4]

    r = ai_check(source, record, SETTINGS, CHECKER, _checker(drop, log))
    ai = r["checks"]["ai"]
    assert len(log) == 2
    # Die Nachfrage enthält nur die fehlenden Sätze
    assert "[de.summary.2]" in log[1] and "[de.summaryEasy.1]" in log[1]
    assert "[de.teaser.1]" not in log[1] and "Nachfrage" in log[1]
    assert ai["followUp"] == {"rounds": 1, "sentences": 2}
    assert ai["sentences"] == 15 and ai["usage"]["calls"] == 2
    assert [(x["lang"], x["text"], x["sentence"]) for x in ai["findings"]] == [("de", "summary", 1)]


def _with_finding(words):
    def rewrite(s):
        s[1]["verdict"] = "problem"
        s[1]["findings"] = [{"issue": "translation", "words": words, "explanation": "x"}]

    return rewrite


def test_finding_with_words_not_in_sentence_is_asked_again(source):
    """Prüfervergleich 12.12.2026: Befund zitiert einen Satz, der nicht im Text steht."""
    record, _ = _write(source)
    log: list = []
    r = ai_check(source, record, SETTINGS, CHECKER, _checker(_with_finding("steht nirgends"), log))
    ai = r["checks"]["ai"]
    assert len(log) == 2 and "[de.summary.1]" in log[1] and "[de.teaser.1]" not in log[1]
    assert ai["followUp"] == {"rounds": 1, "sentences": 1, "unquoted": 1}
    assert ai["findings"] == []  # die Nachfrage ergab «ok»


def test_finding_quoted_from_sentence_counts(source):
    record, _ = _write(source)
    first = record["texts"]["de"]["summary"][0]["text"]
    words = " ".join(first.upper().split()[:2])  # Gross-/Kleinschreibung zählt nicht
    log: list = []
    r = ai_check(source, record, SETTINGS, CHECKER, _checker(_with_finding(words), log))
    ai = r["checks"]["ai"]
    assert len(log) == 1 and "followUp" not in ai
    assert [x["check"] for x in ai["findings"]] == ["ai_translation"]
    assert ai["findings"][0]["detail"].startswith(f"«{words}»: ")


def test_unquoted_finding_in_last_round_still_blocks(source):
    record, _ = _write(source)
    off = settings_with(lambda r: r["ai_check"].update(follow_up_rounds=0))
    log: list = []
    r = ai_check(source, record, off, CHECKER, _checker(_with_finding("steht nirgends"), log))
    (f,) = r["checks"]["ai"]["findings"]
    assert len(log) == 1 and f["check"] == "ai_translation"
    assert "Zitat steht nicht im Satz" in f["detail"]
    assert r["checks"]["status"] == "fail"


def test_quoted_in_sentence_compares_whole_words():
    from pipeline.texts.generate import quoted_in_sentence

    assert quoted_in_sentence('"Gesetz"', "Das «Gesetz» gilt.")
    assert quoted_in_sentence("E-ID", "Die E\u2011ID kommt.")
    assert quoted_in_sentence("Bundesrat, beantragt", "Der Bundesrat beantragt Ablehnung.")
    assert quoted_in_sentence("L'OFSP", "Selon l’OFSP, rien.")
    assert not quoted_in_sentence("ab", "Der Bundesrat beantragt Ablehnung.")
    assert not quoted_in_sentence("", "Satz.") and not quoted_in_sentence(None, "Satz.")


def test_discarded_verdict_without_new_one_is_kept_marked(source):
    """Review PR 10: Liefert die Nachfrage kein Urteil, bleibt das verworfene gekennzeichnet."""
    record, _ = _write(source)
    log: list = []

    def handler(request):
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        log.append(user)
        data = check_answer(user)
        if len(log) == 1:
            _with_finding("steht nirgends")(data["sentences"])
        else:
            data["sentences"] = []
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(data)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))
    r = ai_check(source, record, SETTINGS, CHECKER, client)
    (f,) = r["checks"]["ai"]["findings"]
    assert len(log) == 2 and "Zitat steht nicht im Satz" in f["detail"]
    assert r["checks"]["status"] == "fail"


def test_limit_below_target_is_rejected(tmp_path):
    from pipeline.texts.settings import CONFIG, PROMPTS, load_text_settings

    text = (CONFIG / "texts.yaml").read_text(encoding="utf-8")
    bad = tmp_path / "texts.yaml"
    bad.write_text(text.replace("limit_chars: 150", "limit_chars: 100"), encoding="utf-8")
    with pytest.raises(ValueError, match="limit_chars ist kleiner als max_chars"):
        load_text_settings(bad, PROMPTS)


def test_still_missing_after_follow_up_is_not_checked(source):
    record, _ = _write(source)
    log: list = []

    def handler(request):
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        log.append(user)
        data = check_answer(user)
        data["sentences"] = [x for x in data["sentences"] if x["id"] != "it.teaser.1"]
        text = json.dumps(data)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": text}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))
    with pytest.raises(ModelError, match="ohne Urteil: it.teaser.1") as e:
        ai_check(source, record, SETTINGS, CHECKER, client)
    assert len(log) == 2 and e.value.usage.calls == 2


def test_follow_up_can_be_switched_off(source):
    record, _ = _write(source)
    off = settings_with(lambda r: r["ai_check"].update(follow_up_rounds=0))
    log: list = []
    with pytest.raises(ModelError, match="ohne Urteil"):
        ai_check(source, record, off, CHECKER, _checker(lambda s: s.pop(0), log))
    assert len(log) == 1


# Lauf: Korrektur vor der KI-Prüfung, Kosten, keine Korrektur wegen KI-Befunden


def test_run_corrects_before_ai_check_and_counts_costs(api, raw, tmp_path):  # noqa: F811
    log: list = []

    def fix(sid, s):
        return [{"text": "Gemeinden sollen Geld für Prüfungen erhalten.", "facts": ["f2"]}]

    api["transport"] = fake_server(log, texts=_texts(_long_teaser), fix=fix)
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert result.error is None
    assert _systems(log) == ["facts", "texts", "texts", "texts", "correct", "check"]
    record = store.load(20260001, content)
    assert record["generated"]["correction"]["changedSentences"] == 1
    assert record["checks"]["status"] != "fail"
    assert result.budget.per_model["gemma-4-31b"].calls == 5
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Korrekturrunde (Regelbefunde fail): 1 Geschäfte korrigiert" in md
    assert "danach ohne Regelbefund fail 1" in md


def test_ai_findings_do_not_trigger_a_correction(api, raw, tmp_path):  # noqa: F811
    log: list = []
    finding = {
        "lang": "de",
        "text": "summary",
        "sentence": 1,
        "issue": "unsupported",
        "explanation": "Beleg passt nicht.",
    }
    api["transport"] = fake_server(log, findings=[finding])
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert "correct" not in _systems(log)
    record = store.load(20260001, content)
    assert record["checks"]["status"] == "fail" and "correction" not in record["generated"]
