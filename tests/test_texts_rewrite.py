"""Neuschreiben gesperrter Textarten nach der KI-Korrektur (correction.rewrite, Attrappen)."""

import copy
import json

import httpx

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.checks import released_kinds, texts_hash
from pipeline.texts.generate import rewrite_hint, rewrite_kinds
from pipeline.texts.settings import TextSettings, load_text_settings
from tests.test_texts_generate import TEXTS, answer, check_answer, wire
from tests.test_texts_run import _systems, api, raw  # noqa: F401

SETTINGS = load_text_settings()
WRITER, CHECKER = SETTINGS.model("gemma-4-31b"), SETTINGS.model("mistral-small-4")
FIXED = "Der Bundesrat will das Testgesetz anpassen."
NEW_SUMMARY = "Der Bundesrat will das Testgesetz neu fassen."
NEW_TEASER = "Ein ganz anderer Teaser, der nicht übernommen werden darf."


def _settings(change) -> TextSettings:
    raw_ = json.loads(json.dumps(SETTINGS.raw))
    change(raw_)
    return TextSettings(raw=raw_, prompts=SETTINGS.prompts)


NO_REWRITE = _settings(lambda r: r["correction"].update(rewrite=0))


def _second_texts() -> dict:
    """Antwort des Schreibers beim Neuschreiben: neue Zusammenfassung, anderer Teaser."""
    texts = copy.deepcopy(TEXTS)
    texts["de"]["summary"][0] = {"text": NEW_SUMMARY, "facts": ["f1"]}
    texts["de"]["teaser"][0] = {"text": NEW_TEASER, "facts": ["f2"]}
    return texts


def _server(log: list, flags):
    """Nachgebauter Server. flags(n) gibt die Befunde der n-ten deutschen Prüfung (ab 1)."""
    state = {"de_checks": 0, "writes": 0}

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        log.append(body)
        if "verdict" in system and "[de.teaser.1]" in user:
            state["de_checks"] += 1
            content = check_answer(user, flags(state["de_checks"]))
        elif "korrigierst nur" in system:
            content = answer(system, user, fix=lambda sid, s: [{"text": FIXED, "facts": ["f1"]}])
        elif "drei kurze Texte" in system:
            state["writes"] += 1
            content = answer(system, user, texts=TEXTS if state["writes"] == 1 else _second_texts())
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

    return httpx.MockTransport(handler)


def _summary_finding(words: str = "Der Bundesrat") -> dict:
    return {
        "lang": "de",
        "text": "summary",
        "sentence": 1,
        "issue": "unsupported",
        "explanation": "Beleg passt nicht.",
        "words": words,
    }


def _teaser_finding() -> dict:
    return {
        "lang": "de",
        "text": "teaser",
        "sentence": 1,
        "issue": "unsupported",
        "explanation": "Beleg passt nicht.",
        "words": "Gemeinden",
    }


def _run(settings, raw, content):  # noqa: F811
    sel = runner.select(settings, raw, ids="20260001")
    return runner.run(settings, sel, WRITER, CHECKER, no_lms=True, content=content)


def test_rewrite_releases_the_blocked_kind(api, raw, tmp_path):  # noqa: F811
    """Befund bleibt nach der Korrektur: Zusammenfassung neu geschrieben, danach frei."""
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()] if n <= 2 else [])
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert result.error is None
    kinds = _systems(log)
    assert kinds.count("correct") == 1
    assert kinds[-6:] == ["texts", "translate", "translate", "check", "check", "check"]
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["kinds"] == ["summary"] and rewrite["accepted"] is True
    assert rewrite["released"] == ["teaser", "summary", "summaryEasy"]
    assert rewrite["previous"] == {"summary": [FIXED, TEXTS["de"]["summary"][1]["text"]]}
    assert [(x["check"], x["text"], x["sentence"]) for x in rewrite["before"]] == [
        ("ai_new_fact", "summary", 1)
    ]
    # Nur die gesperrte Textart wird übernommen, die übrigen bleiben Wort für Wort
    de = record["texts"]["de"]
    assert de["summary"][0]["text"] == NEW_SUMMARY
    assert de["teaser"] == TEXTS["de"]["teaser"]
    assert de["summaryEasy"] == TEXTS["de"]["summaryEasy"]
    assert len(record["texts"]["fr"]["summary"]) == len(de["summary"])
    assert record["checks"]["status"] != "fail"
    assert record["checks"]["ai"]["textsHash"] == texts_hash(record)
    # Auftrag: Hinweis mit Textart, Satz und Befund
    user = log[-6]["messages"][1]["content"]
    assert "Hinweis: Ein erster Text wurde beanstandet und erscheint nicht (summary)." in user
    assert f"- summary, Satz 1 (de) «{FIXED}» nennt eine Tatsache" in user
    # Kosten: Schreiben 4 + Korrektur 3 + Neuschreiben 3, Prüfen 3 × 3
    assert result.budget.per_model["gemma-4-31b"].calls == 10
    assert result.budget.per_model["mistral-small-4"].calls == 9
    assert record["generated"]["usage"]["calls"] == 10
    assert record["checks"]["ai"]["usage"]["calls"] == 9
    assert rewrite["usage"]["writer"]["calls"] == 3 and rewrite["usage"]["checker"]["calls"] == 3
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "- Neuschreiben gesperrter Textarten: übernommen 1" in md
    # Einmal pro Geschäft: Der nächste Lauf tut nichts
    log.clear()
    _run(SETTINGS, raw, content)
    assert log == []


def test_rewrite_is_dropped_when_a_free_kind_gets_blocked(api, raw, tmp_path):  # noqa: F811
    """Neuer Befund im bisher freien Teaser: Texte und Prüfung von vorher gelten."""
    log: list = []
    api["transport"] = _server(
        log, lambda n: [_summary_finding()] if n <= 2 else [_teaser_finding()]
    )
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["accepted"] is False and "error" not in rewrite
    assert rewrite["released"] == ["teaser", "summaryEasy"]
    assert record["texts"]["de"]["summary"][0]["text"] == FIXED
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summaryEasy")
    assert record["checks"]["ai"]["textsHash"] == texts_hash(record)
    # Der Verbrauch des verworfenen Versuchs zählt trotzdem
    assert record["checks"]["ai"]["usage"]["calls"] == 9
    assert result.budget.per_model["mistral-small-4"].calls == 9
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "verworfen (nicht mehr frei als vorher) 1" in md


def test_rewrite_of_an_earlier_text(api, raw, tmp_path):  # noqa: F811
    """Text eines früheren Laufs mit aktueller Prüfung: Der Lauf schreibt nur neu."""
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()] if n <= 2 else [])
    content = tmp_path / "content"
    _run(NO_REWRITE, raw, content)
    before = store.load(20260001, content)
    assert before["checks"]["status"] == "fail" and "rewrite" not in before["generated"]
    log.clear()
    result = _run(SETTINGS, raw, content)
    assert _systems(log) == ["texts", "translate", "translate", "check", "check", "check"]
    assert result.generated[20260001] == "skipped"
    assert result.checked[20260001] == "current"
    assert result.rewritten[20260001] == "accepted"
    record = store.load(20260001, content)
    assert record["texts"]["de"]["summary"][0]["text"] == NEW_SUMMARY
    assert record["checks"]["status"] != "fail"


def test_failed_rewrite_keeps_the_previous_state(api, raw, tmp_path):  # noqa: F811
    log: list = []
    inner = _server(log, lambda n: [_summary_finding()])
    writes = []

    def handler(request):
        body = json.loads(request.content)
        if "drei kurze Texte" in body["messages"][0]["content"]:
            writes.append(1)
            if len(writes) > 1:
                return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})
        return inner.handle_request(request)

    api["transport"] = httpx.MockTransport(handler)
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert result.error is None and result.rewritten[20260001] == "failed"
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["error"].startswith("Schreiben:") and rewrite["accepted"] is False
    assert record["texts"]["de"]["summary"][0]["text"] == FIXED
    assert rewrite["usage"]["writer"]["calls"] >= 1


def _record(**change) -> dict:
    """Gespeicherter Text mit aktueller Prüfung und einem Befund in der Zusammenfassung."""
    record = {
        "id": 20260001,
        "review": {"status": "unreviewed"},
        "texts": copy.deepcopy(TEXTS),
        "facts": [],
        "generated": {"writer": {"family": "gemma"}, "translation": {"from": "de"}},
        "checks": {
            "status": "fail",
            "rules": [],
            "ai": {
                "model": {"family": "mistral"},
                "findings": [{"check": "ai_new_fact", "lang": "de", "text": "summary"}],
            },
        },
    }
    record["checks"]["ai"]["textsHash"] = texts_hash(record)
    for key, value in change.items():
        value(record) if callable(value) else record.update({key: value})
    return record


def test_rewrite_kinds_conditions():
    assert rewrite_kinds(_record(), SETTINGS) == ("summary",)
    assert rewrite_kinds(_record(), NO_REWRITE) == ()
    assert rewrite_kinds(_record(review={"status": "reviewed"}), SETTINGS) == ()
    assert rewrite_kinds(_record(error="x"), SETTINGS) == ()

    def done(r):
        r["generated"]["rewrite"] = {"accepted": False}

    def skipped(r):
        r["generated"]["translation"]["skipped"] = "deutsche Fassung …"

    def outdated(r):
        r["checks"]["ai"]["textsHash"] = "alt"

    def same_family(r):
        r["checks"]["ai"]["model"]["family"] = "gemma"

    def without_kind(r):
        r["checks"]["rules"] = [{"check": "quote_not_found", "level": "fail"}]

    def teaser_too(r):
        r["checks"]["rules"] = [{"check": "banned_term", "level": "fail", "text": "teaser"}]

    for change in (done, skipped, outdated, same_family, without_kind):
        assert rewrite_kinds(_record(x=change), SETTINGS) == (), change.__name__
    assert rewrite_kinds(_record(x=teaser_too), SETTINGS) == ("teaser", "summary")


def test_rewrite_hint_names_sentence_and_rule():
    record = _record()
    hint = rewrite_hint(
        record,
        SETTINGS,
        ("summary",),
        [
            {"check": "ai_contradiction", "lang": "de", "text": "summary", "sentence": 2},
            {"check": "banned_term", "lang": "de", "text": "summary", "detail": "«x»"},
        ],
    )
    assert f"- summary, Satz 2 (de) «{TEXTS['de']['summary'][1]['text']}» widerspricht" in hint
    assert "- summary (de) Regel banned_term: «x»" in hint
