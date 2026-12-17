"""Korrekturrunde für Regelbefunde und Nachfrage bei der KI-Prüfung (Attrappen, kein Modell)."""

import json
import re

import httpx
import pytest

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.checks import texts_hash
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
from tests.test_texts_generate import (
    TEXTS,
    answer,
    check_answer,
    confirm_answer,
    correction_answer,
    fake_server,
    motion_snapshot,
    wire,
)
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import write_snapshot

PRODUCTION = load_text_settings()
# Die Mechanik der Korrektur wie bis 0.13.0: Längenbefunde fail. Seit 0.14.0 nur markiert
# (test_production_length_is_only_marked), der Code bleibt.
_raw = json.loads(json.dumps(PRODUCTION.raw))
_raw["checks"]["levels"].update(too_long="fail", sentence_count="fail", sentence_too_long="fail")
SETTINGS = TextSettings(raw=_raw, prompts=PRODUCTION.prompts)
WRITER = SETTINGS.model("apertus-8b")
CHECKER = SETTINGS.model("qwen-27b")


def settings_with(change) -> TextSettings:
    raw_ = json.loads(json.dumps(SETTINGS.raw))
    change(raw_)
    return TextSettings(raw=raw_, prompts=SETTINGS.prompts)


# Zweite Meinung: seit texts.yaml 0.12.0 aus, der Code bleibt (ai_check.confirm)
# und nur erreichbar, wenn auch fr und it sperren (ai_check.blocking_languages, seit 0.14.0 nur de)
CONFIRM = settings_with(
    lambda r: r["ai_check"].update(confirm=True, blocking_languages=["de", "fr", "it"])
)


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
    # Korrektur der deutschen Fassung vor der Übersetzung
    assert _systems(log) == ["facts", "texts", "correct", "translate", "translate"]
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
    user = log[2]["messages"][1]["content"]
    assert "Ändern darfst du nur diese Sätze: de.teaser.1" in user
    assert "- de.teaser (ganzer Text): too_long (" in user
    assert "[de.summaryEasy.2]" in user and "[it." not in user
    # Die Übersetzung geht von der korrigierten deutschen Fassung aus
    assert fixed in log[3]["messages"][1]["content"]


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

    whole = settings_with(lambda r: r["release"].update(per_kind=False))
    record, log = _write(source, settings=whole, texts=_texts(_long_teaser), fix=fix)
    corr = record["generated"]["correction"]
    assert "Fakten nicht in der Belegliste: f9" in corr["error"]
    assert corr["changedSentences"] == 0
    assert record["texts"]["de"]["teaser"][0]["text"] == LONG_TEASER.strip()
    assert record["checks"]["status"] == "fail"
    # Beide Versuche zählen: Belegliste, Texte, 2 Korrekturversuche; die deutsche Fassung
    # bleibt gesperrt, darum keine Übersetzung (Review R4)
    assert record["generated"]["usage"]["calls"] == 4
    assert record["generated"]["translation"]["skipped"].endswith("fail: too_long")
    assert "error" not in record


def test_blocked_kind_is_still_translated_with_release_per_kind(source):
    """Freigabe pro Textart (seit 0.16.1): Sperrt der Regelbefund nur die Zusammenfassung,
    wird trotzdem übersetzt, damit Teaser und einfache Sprache frei werden können. Sperrt er
    den Teaser, wäre nichts frei: keine Übersetzung."""

    def fix(sid, s):
        return [{"text": "Gemeinden erhalten Geld.", "facts": ["f9"]}]

    def long_summary(t):
        t["de"]["summary"][0]["text"] = LONG_TEASER.strip() * 6

    record, log = _write(source, texts=_texts(long_summary), fix=fix)
    assert [x["text"] for x in rule_fails(record) if x["lang"] == "de"] == ["summary"]
    assert _systems(log)[-2:] == ["translate", "translate"]
    assert record["generated"]["translation"] == {"from": "de", "languages": ["fr", "it"]}
    record, log = _write(source, texts=_texts(_long_teaser), fix=fix)
    assert "translate" not in _systems(log)
    assert record["generated"]["translation"]["skipped"].endswith("fail: too_long")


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
    assert "correct" in SETTINGS.prompts and SETTINGS.prompt_version == "13"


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
    translations = []

    def handler(request):
        body = json.loads(request.content)
        system = body["messages"][0]["content"]
        user = body["messages"][1]["content"]
        if "Belegliste an" in system:
            content = {"facts": facts}
        elif "drei kurze Texte" in system:
            content = texts("de")
        elif "Du übersetzt" in system:
            # Erste Übersetzung ohne Zuschreibung, die neue Übersetzung mit
            translations.append(user)
            lang = {"Französisch": "fr", "Italienisch": "it"}[
                re.search(r"Zielsprache: (\w+)", system).group(1)
            ]
            ids = re.search(r"^Zu übersetzen: (.+)$", user, flags=re.MULTILINE).group(1)
            items = []
            for sid in ids.split(", "):
                _, kind, n = sid.split(".")
                text = texts(lang)[kind][int(n) - 1]["text"]
                if "Befunde zur bisherigen Übersetzung" in user:
                    text = lines[lang][3]
                items.append({"id": sid, "text": text})
            content = {"sentences": items}
        else:
            seen.append(user)
            content = {
                "sentences": [
                    {
                        "id": "de.summary.2",
                        "replacement": [{"text": lines["de"][3], "facts": ["f2"]}],
                    }
                ]
            }
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    client = ChatClient(WRITER.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, WRITER, client)
    before = {(x["check"], x["lang"]) for x in record["generated"]["correction"]["before"]}
    assert before == {("missing_attribution", "de")}
    assert record["generated"]["correction"]["changedSentences"] == 1
    assert record["texts"]["de"]["summary"][1]["text"].startswith("Laut Begründung")
    assert "Ändern darfst du nur diese Sätze: de.summary.2" in seen[0]
    assert "missing_attribution" in seen[0]
    # Übersetzung: der Satz aus der Begründung ist im Auftrag markiert
    assert (
        "[fr.summary.2] (summary, Zuschreibung erhalten («selon le développement»))"
        in (translations[0])
    )
    # Die erste Übersetzung ohne Zuschreibung: einmal neu übersetzt, nur dieser Satz
    corr = record["generated"]["translation"]["correction"]
    assert {(x["check"], x["lang"]) for x in corr["before"]} == {
        ("missing_attribution", "fr"),
        ("missing_attribution", "it"),
    }
    assert corr["sentences"] == ["fr.summary.2", "it.summary.2"]
    assert corr["changedSentences"] == 2
    assert "Zu übersetzen: fr.summary.2" in translations[2]
    assert "missing_attribution" in translations[2]
    assert not any(x["check"] == "missing_attribution" for x in record["checks"]["rules"])
    assert record["texts"]["fr"]["summary"][1] == {"text": lines["fr"][3], "facts": ["f2"]}
    assert len(translations) == 4


# Nachfrage bei der KI-Prüfung


def _checker(rewrite, log):
    """Prüfer, dessen erste Antwort rewrite verändert (z. B. ein Urteil weglässt)."""

    def handler(request):
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        if "zweite Meinung" in body["messages"][0]["content"]:
            # Zweite Meinung: bestätigt, nicht im Protokoll der Prüfaufträge
            data = confirm_answer(user)
        else:
            log.append(user)
            data = check_answer(user)
            if len(log) == 1:
                rewrite(data["sentences"])
        text = json.dumps(wire(data), ensure_ascii=False)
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
    # de, Nachfrage de, dann fr und it je ein Auftrag
    assert len(log) == 4
    # Die Nachfrage enthält nur die fehlenden Sätze
    assert "[de.summary.2]" in log[1] and "[de.summaryEasy.1]" in log[1]
    assert "[de.teaser.1]" not in log[1] and "Nachfrage" in log[1]
    assert "[fr.teaser.1]" in log[2] and "[de." not in log[2] and "[it.teaser.1]" in log[3]
    assert ai["followUp"] == {"rounds": 1, "sentences": 2}
    # Vier Prüfaufträge, keine zweite Meinung (ai_check.confirm aus)
    assert ai["sentences"] == 15 and ai["usage"]["calls"] == 4 and "confirm" not in ai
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
    assert len(log) == 4 and "[de.summary.1]" in log[1] and "[de.teaser.1]" not in log[1]
    assert ai["followUp"] == {"rounds": 1, "sentences": 1, "unquoted": 1}
    assert ai["findings"] == []  # die Nachfrage ergab «ok»


def test_finding_quoted_from_sentence_counts(source):
    record, _ = _write(source)
    first = record["texts"]["de"]["summary"][0]["text"]
    words = " ".join(first.upper().split()[:2])  # Gross-/Kleinschreibung zählt nicht
    log: list = []
    r = ai_check(source, record, SETTINGS, CHECKER, _checker(_with_finding(words), log))
    ai = r["checks"]["ai"]
    assert len(log) == 3 and "followUp" not in ai
    assert [x["check"] for x in ai["findings"]] == ["ai_contradiction"]
    assert ai["findings"][0]["detail"].startswith(f"«{words}»: ")


def test_unquoted_finding_in_last_round_still_blocks(source):
    record, _ = _write(source)
    off = settings_with(lambda r: r["ai_check"].update(follow_up_rounds=0))
    log: list = []
    r = ai_check(source, record, off, CHECKER, _checker(_with_finding("steht nirgends"), log))
    (f,) = r["checks"]["ai"]["findings"]
    assert len(log) == 3 and f["check"] == "ai_contradiction"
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
        elif "Nachfrage" in user:
            data["sentences"] = []
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(wire(data))}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))
    r = ai_check(source, record, CONFIRM, CHECKER, client)
    (f,) = r["checks"]["ai"]["findings"]
    assert len(log) == 4 and "Nachfrage" in log[1] and "Zitat steht nicht im Satz" in f["detail"]
    # Nichts zu prüfen: keine zweite Meinung, der Befund sperrt direkt (Review R2)
    assert not [u for u in log if "Befund der ersten Prüfung" in u]
    assert f["confirmation"] == "nicht gestellt (Zitat steht nicht im Satz)"
    assert "unconfirmable" not in f
    assert r["checks"]["ai"]["confirm"] == {
        "asked": 0,
        "confirmed": 0,
        "dismissed": 0,
        "failed": 0,
        "notAsked": 1,
    }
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
        text = json.dumps(wire(data))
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
    # de, fr, it und die Nachfrage zu it; alle Aufrufe zählen
    assert len(log) == 4 and e.value.usage.calls == 4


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
    assert _systems(log) == [
        "facts",
        "texts",
        "correct",
        "translate",
        "translate",
        "check",
        "check",
        "check",
    ]
    record = store.load(20260001, content)
    assert record["generated"]["correction"]["changedSentences"] == 1
    assert record["checks"]["status"] != "fail"
    assert result.budget.per_model["gemma-4-31b"].calls == 5
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "Korrekturrunde (Regelbefunde fail): 1 Geschäfte korrigiert" in md
    assert "danach ohne Regelbefund fail 1" in md


def test_ai_finding_is_corrected_once(api, raw, tmp_path):  # noqa: F811
    """Massnahme E: Befund in de -> Korrektur, neue Übersetzung, neue Prüfung."""
    log: list = []
    fixed = "Der Bundesrat will das Testgesetz anpassen."
    finding = {
        "lang": "de",
        "text": "summary",
        "sentence": 1,
        "issue": "unsupported",
        "explanation": "Beleg passt nicht.",
    }
    checks = []

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        log.append(body)
        if "korrigierst nur" in system:
            content = correction_answer(user, lambda sid, s: [{"text": fixed, "facts": ["f1"]}])
        elif "zweite Meinung" in system:
            content = confirm_answer(user)
        elif "verdict" in system:
            checks.append(user)
            # Erste Prüfung mit Befund (Wörter aus dem Satz), die zweite ohne
            data = check_answer(user)
            if len(checks) == 1:
                data["sentences"][1] = {
                    "id": "de.summary.1",
                    "verdict": "problem",
                    "findings": [{**finding, "words": "Der Bundesrat"}],
                }
            content = data
        else:
            content = answer(system, user)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps(wire(content), ensure_ascii=False)}}
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    api["transport"] = httpx.MockTransport(handler)
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert result.error is None
    assert _systems(log) == [
        "facts",
        "texts",
        "translate",
        "translate",
        "check",
        "check",
        "check",
        "correct",
        "translate",
        "translate",
        "check",
        "check",
        "check",
    ]
    record = store.load(20260001, content)
    corr = record["generated"]["aiCorrection"]
    assert corr["rounds"] == 1 and corr["changedSentences"] == 1
    assert [(x["check"], x["lang"], x["sentence"]) for x in corr["before"]] == [
        ("ai_new_fact", "de", 1)
    ]
    assert corr["previous"] == {"de.summary.1": TEXTS["de"]["summary"][0]["text"]}
    assert corr["retranslated"] == ["fr.summary.1", "it.summary.1"]
    assert record["texts"]["de"]["summary"][0] == {"text": fixed, "facts": ["f1"]}
    # Korrekturauftrag: Zitate des Satzes und Befund
    user = log[7]["messages"][1]["content"]
    assert "Befunde der KI-Prüfung:" in user
    assert "      f1: Feld initialSituation: «Der Bundesrat hat am 5. Juni 2026" in user
    assert "Ändern darfst du nur diese Sätze: de.summary.1" in user
    # Neu übersetzt wird nur der geänderte Satz
    assert "Zu übersetzen: fr.summary.1\n" in log[8]["messages"][1]["content"] + "\n"
    ai = record["checks"]["ai"]
    assert ai["findings"] == [] and ai["rounds"] == 2 and ai["textsHash"]
    assert ai["usage"]["calls"] == 6  # zwei Prüfungen je drei Sprachen
    assert record["checks"]["status"] != "fail"
    # Kosten: Schreiben 4 + Korrektur 3 Aufrufe, Prüfen 6
    assert result.budget.per_model["gemma-4-31b"].calls == 7
    assert result.budget.per_model["mistral-small-4"].calls == 6
    assert record["generated"]["usage"]["calls"] == 7
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "KI-Korrektur (KI-Befunde): 1 Geschäfte korrigiert" in md


def test_dismissed_ai_finding_does_not_block(api, raw, tmp_path):  # noqa: F811
    log: list = []
    finding = {
        "lang": "fr",
        "text": "summary",
        "sentence": 1,
        "issue": "translation",
        "explanation": "OFSP ist falsch.",
        "words": TEXTS["fr"]["summary"][0]["text"].split()[0],
    }
    api["transport"] = fake_server(log, findings=[finding], confirm=False)
    sel = runner.select(CONFIRM, raw, ids="20260001")
    writer, checker = CONFIRM.model("gemma-4-31b"), CONFIRM.model("mistral-small-4")
    content = tmp_path / "content"
    runner.run(CONFIRM, sel, writer, checker, no_lms=True, content=content)
    assert "correct" not in _systems(log)
    record = store.load(20260001, content)
    ai = record["checks"]["ai"]
    assert ai["findings"] == [] and ai["confirm"]["dismissed"] == 1
    (d,) = ai["dismissed"]
    assert (d["check"], d["lang"], d["sentence"], d["reason"]) == (
        "ai_contradiction",
        "fr",
        1,
        "Attrappe",
    )
    assert record["checks"]["status"] != "fail" and "aiCorrection" not in record["generated"]
    assert runner.publish_reasons(record, sel.sources[20260001], CONFIRM) == []


def test_ai_correction_only_once(api, raw, tmp_path):  # noqa: F811
    """Bleibt der Befund nach der Korrektur bestätigt, sperrt er; keine zweite Korrektur."""
    log: list = []

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        log.append(body)
        if "verdict" in system:
            data = check_answer(user)
            if data["sentences"][0]["id"] == "de.teaser.1":
                data["sentences"][0] = {
                    "id": "de.teaser.1",
                    "verdict": "problem",
                    "findings": [
                        {"issue": "unsupported", "words": "Gemeinden", "explanation": "x"}
                    ],
                }
            content = data
        else:
            content = answer(system, user)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    api["transport"] = httpx.MockTransport(handler)
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    kinds = _systems(log)
    # Die Antwort ändert den Satz nicht: Nachfrage, dann gilt die erste Prüfung, der Befund
    # sperrt; keine zweite Prüfung. Danach einmal Neuschreiben des Teasers (correction.rewrite):
    # Schreiben, Übersetzen, ganze Prüfung; der Befund bleibt, also gilt der Stand von vorher.
    assert kinds.count("correct") == 2
    assert kinds[-6:] == ["texts", "translate", "translate", "check", "check", "check"]
    record = store.load(20260001, content)
    assert record["checks"]["status"] == "fail"
    assert "unverändert" in record["generated"]["aiCorrection"]["error"]
    rewrite = record["generated"]["rewrite"]
    assert rewrite["kinds"] == ["teaser"] and rewrite["accepted"] is False
    assert rewrite["released"] == [] and rewrite["usage"]["checker"]["calls"] == 3
    # Der nächste Lauf prüft nicht noch einmal und schreibt nicht noch einmal neu
    log.clear()
    runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert log == []


def test_ai_correction_can_be_switched_off(source):
    from pipeline.texts.generate import review_record

    record, _ = _write(source)
    off = settings_with(lambda r: r["correction"].update(ai_rounds=0))
    finding = {"lang": "de", "text": "teaser", "sentence": 1, "issue": "other", "explanation": "x"}
    log: list = []
    client = ChatClient(CHECKER.endpoint, transport=fake_server(log, findings=[finding]))
    writer_client = ChatClient(WRITER.endpoint, transport=fake_server(log))
    r = review_record(source, record, off, CHECKER, client, None, WRITER, writer_client)
    assert "aiCorrection" not in r["generated"] and "correct" not in _systems(log)
    assert r["checks"]["status"] == "fail"


def test_failed_second_check_restores_texts(source):
    from pipeline.texts.generate import review_record

    record, _ = _write(source)
    texts = json.loads(json.dumps(record["texts"]))
    calls = []

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "verdict" in system:
            data = check_answer(user)
            if data["sentences"][0]["id"] == "de.teaser.1":
                calls.append(1)
                if len(calls) > 1:
                    return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})
                data["sentences"][0]["verdict"] = "problem"
                data["sentences"][0]["findings"] = [
                    {"issue": "unsupported", "words": "Gemeinden", "explanation": "x"}
                ]
            content = data
        else:
            content = answer(system, user, fix=lambda sid, s: [{"text": "Neu.", "facts": ["f2"]}])
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    client = ChatClient(CHECKER.endpoint, transport=httpx.MockTransport(handler))
    writer_client = ChatClient(WRITER.endpoint, transport=httpx.MockTransport(handler))
    r = review_record(source, record, SETTINGS, CHECKER, client, None, WRITER, writer_client)
    assert r["texts"] == texts
    assert r["generated"]["aiCorrection"]["error"].startswith("zweite KI-Prüfung")
    assert r["checks"]["ai"]["textsHash"] == texts_hash(r)
    assert r["checks"]["status"] == "fail"


# Review-Befunde zur zweiten Meinung und Korrektur (R1 bis R4)


def _problem_checker(log, findings, confirm=None):
    """Prüfer mit festen Befunden in de.teaser.1 (findings: Liste für das Urteil) und einer
    Antwort der zweiten Meinung confirm(user) (Standard: bestätigt)."""

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "zweite Meinung" in system:
            log.append("confirm")
            content = (confirm or confirm_answer)(user)
        elif "verdict" in system:
            log.append("check")
            content = check_answer(user)
            if content["sentences"][0]["id"] == "de.teaser.1":
                content["sentences"][0] = {
                    "id": "de.teaser.1",
                    "verdict": "problem",
                    "findings": findings,
                }
        else:
            log.append("write")
            content = answer(system, user)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    return httpx.MockTransport(handler)


QUOTED = {"issue": "unsupported", "words": "Gemeinden", "explanation": "x"}


@pytest.mark.parametrize("status", ["reviewed", "rejected"])
def test_reviewed_text_is_not_corrected(source, status):
    """R1: Einen von Menschen geprüften Text korrigiert und übersetzt kein Modell neu."""
    from pipeline.texts.generate import review_record

    record, _ = _write(source)
    record["review"]["status"] = status
    texts = json.loads(json.dumps(record["texts"]))
    log: list = []
    transport = _problem_checker(log, [QUOTED])
    client = ChatClient(CHECKER.endpoint, transport=transport)
    writer_client = ChatClient(WRITER.endpoint, transport=transport)
    r = review_record(source, record, SETTINGS, CHECKER, client, None, WRITER, writer_client)
    assert log == ["check", "check", "check"]
    assert r["texts"] == texts and "aiCorrection" not in r["generated"]
    assert r["checks"]["status"] == "fail"


def test_dismissal_needs_a_reason(source):
    """R2: Verwerfen ohne Begründung ist ungültig; ohne gültige Antwort bleibt der Befund."""
    record, _ = _write(source)
    log: list = []

    def empty(user):
        return {"confirmed": False, "words": "", "reason": " "}

    client = ChatClient(CHECKER.endpoint, transport=_problem_checker(log, [QUOTED], empty))
    r = ai_check(source, record, CONFIRM, CHECKER, client)
    (f,) = r["checks"]["ai"]["findings"]
    # drei Sprachen, dann zweiter Versuch der zweiten Meinung mit dem Fehler
    assert log == ["check", "check", "check", "confirm", "confirm"]
    assert f["confirmation"] == "zweite Meinung ohne gültige Antwort"
    assert "dismissed" not in r["checks"]["ai"] and r["checks"]["status"] == "fail"


def test_confirm_prompt_confirms_in_doubt():
    """R2: Im Zweifel bestätigen, verwerfen nur mit Nachweis."""
    prompt = SETTINGS.prompts["confirm"]
    assert "Im Zweifel bestätigst du" in prompt
    assert "nachweislich nicht zutrifft" in prompt
    assert "nicht begründen kannst" not in prompt


def test_second_opinion_is_limited(source):
    """R3: höchstens ai_check.max_confirm Aufrufe, weitere Befunde sperren."""
    record, _ = _write(source)
    assert SETTINGS.check_max_confirm == 6
    none = settings_with(lambda r: r["ai_check"].update(confirm=True, max_confirm=0))
    log: list = []
    client = ChatClient(CHECKER.endpoint, transport=_problem_checker(log, [QUOTED]))
    r = ai_check(source, record, none, CHECKER, client)
    ai = r["checks"]["ai"]
    assert log == ["check", "check", "check"]
    assert [x["confirmation"] for x in ai["findings"]] == [
        "nicht gestellt (ai_check.max_confirm erreicht)"
    ]
    assert ai["confirm"] == {
        "asked": 0,
        "confirmed": 0,
        "dismissed": 0,
        "failed": 0,
        "overLimit": 1,
    }
    assert r["checks"]["status"] == "fail"


def test_blocked_german_text_is_not_translated_or_checked(api, raw, tmp_path):  # noqa: F811
    """R4: Bleibt die deutsche Fassung nach der Korrektur gesperrt, keine Übersetzung und
    keine KI-Prüfung; der nächste Lauf prüft auch nicht. Seit 0.16.1 folgt einmal das
    Neuschreiben; bleibt der Teaser zu lang, endet es vor der Übersetzung."""
    log: list = []
    api["transport"] = fake_server(log, texts=_texts(_long_teaser))  # Korrektur ändert nichts
    sel = runner.select(SETTINGS, raw, ids="20260001")
    writer, checker = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
    content = tmp_path / "content"
    result = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert _systems(log) == ["facts", "texts", "correct", "texts"]
    assert result.checked[20260001] == "untranslated"
    assert result.rewritten[20260001] == "rejected"
    record = store.load(20260001, content)
    assert record["generated"]["translation"] == {
        "from": "de",
        "languages": [],
        "skipped": "deutsche Fassung nach der Korrektur mit Befund fail: too_long",
    }
    assert set(record["texts"]) == {"de"} and record["checks"]["status"] == "fail"
    assert record["generated"]["rewrite"]["stopped"].endswith("fail in teaser")
    assert record["generated"]["usage"]["calls"] == 4
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "nicht übersetzt (deutsche Fassung gesperrt) 1" in md
    log.clear()
    again = runner.run(SETTINGS, sel, writer, checker, no_lms=True, content=content)
    assert log == [] and again.checked[20260001] == "untranslated"


def test_blocked_german_text_is_translated_without_correction(source):
    """R4 gilt nur mit Korrektur: Ohne correction.enabled bleibt es bei der Übersetzung."""
    off = settings_with(lambda r: r["correction"].update(enabled=False))
    record, log = _write(source, settings=off, texts=_texts(_long_teaser))
    assert _systems(log).count("translate") == 2
    assert "skipped" not in record["generated"]["translation"]


def test_production_length_is_only_marked():
    """Seit 0.14.0: Länge nur markiert (Entscheid 13.12.2026), KI-Korrektur in de bleibt."""
    for check in ("too_long", "sentence_count", "sentence_too_long"):
        assert PRODUCTION.level(check) == "warn"
    assert PRODUCTION.ai_correction_rounds == 1
    assert PRODUCTION.correction_rounds == 1
