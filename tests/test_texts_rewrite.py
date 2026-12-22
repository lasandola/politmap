"""Neuschreiben gesperrter Textarten nach der KI-Korrektur (correction.rewrite, Attrappen)."""

import copy
import json

import httpx
import pytest

from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.checks import apply_rule_checks, name_pattern, released_kinds, texts_hash
from pipeline.texts.generate import (
    ai_check,
    generate_record,
    rewrite_hint,
    rewrite_kinds,
)
from pipeline.texts.llm import ChatClient
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import member_names
from tests.test_texts_generate import TEXTS, answer, check_answer, fake_server, source, wire  # noqa: F401
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import TODAY

pytestmark = pytest.mark.usefixtures("fixed_today")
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


def _fixed(sid, s):
    return [{"text": FIXED, "facts": ["f1"]}]


def _server(log: list, flags, second=_second_texts, first=lambda: TEXTS, fix=_fixed):
    """Nachgebauter Server. flags(n) gibt die Befunde der n-ten deutschen Prüfung (ab 1),
    first() die Texte beim ersten Schreiben, second() beim Neuschreiben, fix die Korrektur."""
    state = {"de_checks": 0, "writes": 0}

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        log.append(body)
        if "verdict" in system and "[de.teaser.1]" in user:
            state["de_checks"] += 1
            content = check_answer(user, flags(state["de_checks"]))
        elif "korrigierst nur" in system:
            content = answer(system, user, fix=fix)
        elif "drei kurze Texte" in system:
            state["writes"] += 1
            content = answer(system, user, texts=first() if state["writes"] == 1 else second())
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


def test_failed_check_during_rewrite_keeps_state(api, raw, tmp_path):  # noqa: F811
    """Liefert die Prüfung beim Neuschreiben keine gültige Antwort: Stand von vorher, Verbrauch
    zählt im Kostendeckel und in der Datei gleich."""
    log: list = []
    inner = _server(log, lambda n: [_summary_finding()])
    writes = []

    def handler(request):
        body = json.loads(request.content)
        system = body["messages"][0]["content"]
        writes.extend([1] if "drei kurze Texte" in system else [])
        if len(writes) >= 2 and "verdict" in system:
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "kein JSON"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                },
            )
        return inner.handle_request(request)

    api["transport"] = httpx.MockTransport(handler)
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert result.error is None and result.rewritten[20260001] == "failed"
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["error"].startswith("KI-Prüfung:") and rewrite["accepted"] is False
    assert record["texts"]["de"]["summary"][0]["text"] == FIXED
    assert record["checks"]["ai"]["textsHash"] == texts_hash(record)
    assert rewrite["usage"]["checker"]["calls"] >= 1
    calls = result.budget.per_model["mistral-small-4"].calls
    assert record["checks"]["ai"]["usage"]["calls"] == calls
    assert result.budget.per_model["gemma-4-31b"].calls == record["generated"]["usage"]["calls"]


def test_rewrite_stops_before_translation_when_german_rules_fail(api, raw, tmp_path):  # noqa: F811
    """Hat die neue Zusammenfassung schon in de einen Regelbefund fail: keine Übersetzung und
    keine Prüfung (Kosten), Stand von vorher."""

    def unknown_fact() -> dict:
        texts = _second_texts()
        texts["de"]["summary"][0]["facts"] = ["f9"]
        return texts

    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()], second=unknown_fact)
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert _systems(log)[-1] == "texts"
    assert result.rewritten[20260001] == "rejected"
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["stopped"] == "deutsche Fassung mit Befund fail in summary"
    assert rewrite["accepted"] is False and rewrite["usage"]["checker"]["calls"] == 0
    assert record["texts"]["de"]["summary"][0]["text"] == FIXED


def test_accepted_rewrite_dates_the_text(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()] if n <= 2 else [])
    content = tmp_path / "content"
    _run(NO_REWRITE, raw, content)
    earlier = store.load(20260001, content)
    earlier["generated"]["date"] = "2026-12-01"
    store.write(earlier, content)
    _run(SETTINGS, raw, content)
    gen = store.load(20260001, content)["generated"]
    assert gen["date"] == TODAY and gen["firstDate"] == "2026-12-01"
    assert gen["configVersion"] == SETTINGS.version


def test_budget_before_rewrite_is_reported(api, raw, tmp_path, capsys):  # noqa: F811
    """Deckel vor dem Neuschreiben im Pfad «nur neu schreiben»: offen, mit Hinweis."""
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()])
    content = tmp_path / "content"
    sel = runner.select(NO_REWRITE, raw, session=5216)
    runner.run(NO_REWRITE, sel, WRITER, CHECKER, no_lms=True, content=content)
    tiny = _settings(lambda r: r["budget"].update(max_chf_per_run=0.0000001))
    log.clear()
    capsys.readouterr()
    result = runner.run(tiny, sel, WRITER, CHECKER, no_lms=True, content=content)
    # Das erste Geschäft läuft noch (Reserve ohne Erfahrungswert), dann greift der Deckel
    outcomes = [result.rewritten[b] for b in sorted(result.rewritten)]
    assert len(outcomes) == 3 and outcomes[1:] == ["budget", "budget"]
    assert all(result.checked[b] == "current" for b in result.rewritten)
    assert "Kostendeckel erreicht (CHF" in capsys.readouterr().out
    md = runner.summary_markdown(result, tiny, content)
    assert "**Kostendeckel erreicht.** 2 Geschäfte offen." in md
    assert "offen (Kostendeckel) 2" in md


def test_name_alone_causes_no_rewrite(source, monkeypatch):  # noqa: F811
    """Seit 0.22.0 ist person_name ein Hinweis: Ein Satz mit Namen sperrt nichts und löst kein
    Neuschreiben aus (bis 0.21.0 liess das Protokoll solche Sätze leer)."""
    monkeypatch.setenv("INFOMANIAK_PRODUCT_ID", "4711")
    monkeypatch.setenv("INFOMANIAK_API_KEY", "attrappe")
    folder, src = source
    texts = copy.deepcopy(TEXTS)
    named = "Muster"  # Nachname eines Ratsmitglieds der Testdaten (tests/texts_fixtures.py)
    texts["fr"]["summary"][0]["text"] = f"Selon {named}, le Conseil fédéral veut adapter la loi."
    names = name_pattern(member_names([folder]))
    log: list = []
    writer = ChatClient(WRITER.endpoint, transport=fake_server(log, texts=texts))
    checker = ChatClient(CHECKER.endpoint, transport=fake_server(log, texts=texts))
    record = generate_record(src, SETTINGS, WRITER, writer, names)
    record = ai_check(src, record, SETTINGS, CHECKER, checker)
    apply_rule_checks(record, SETTINGS, src, names)
    hint = [x for x in record["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x["text"], x["lang"], x["level"]) for x in hint] == [("summary", "fr", "warn")]
    assert rewrite_kinds(record, SETTINGS) == ()
    assert record["texts"]["fr"]["summary"][0]["text"].startswith(f"Selon {named}")


# Nicht übersetzt (untranslated_reason): Regelbefund in de, den die Korrektur nicht behebt


def _unknown_fact(*kinds) -> dict:
    """Texte mit einem Fakt, der nicht in der Belegliste steht (unknown_fact, fail in de)."""
    texts = copy.deepcopy(TEXTS)
    for kind in kinds:
        texts["de"][kind][0]["facts"] = ["f9"]
    return texts


def _no_fix(sid, s):
    """Korrektur, die wieder einen unbekannten Fakt nennt: Antwort ungültig."""
    return [{"text": "Gemeinden bekommen Geld.", "facts": ["f9"]}]


# Verhalten bis 0.16.0: jede gesperrte deutsche Textart verhindert die Übersetzung
WHOLE = _settings(
    lambda r: (r["release"].update(per_kind=False), r["correction"].update(rewrite=0))
)


def test_untranslated_kinds_and_conditions():
    def untranslated(r):
        r["generated"]["translation"] = {"from": "de", "languages": [], "skipped": "…"}
        r["checks"]["ai"] = None
        r["checks"]["rules"] = [
            {"check": "unknown_fact", "level": "fail", "lang": "de", "text": "summaryEasy"},
            {"check": "missing_text", "level": "fail", "lang": "fr", "text": "teaser"},
            {"check": "readability", "level": "warn", "lang": "de", "text": "summary"},
        ]

    assert rewrite_kinds(_record(x=untranslated), SETTINGS) == ("summaryEasy",)
    assert rewrite_kinds(_record(x=untranslated), NO_REWRITE) == ()

    def without_kind(r):
        untranslated(r)
        r["checks"]["rules"].append({"check": "quote_not_found", "level": "fail", "lang": "de"})

    def with_ai(r):
        untranslated(r)
        r["checks"]["ai"] = {"model": {"family": "mistral"}, "findings": []}

    for change in (without_kind, with_ai):
        assert rewrite_kinds(_record(x=change), SETTINGS) == (), change.__name__


def test_untranslated_reason_with_release_per_kind():
    from pipeline.texts.generate import untranslated_reason

    def fails(*kinds):
        rules = [{"check": "unknown_fact", "level": "fail", "lang": "de", "text": k} for k in kinds]
        return _record(x=lambda r: r["checks"].update(rules=rules))

    assert untranslated_reason(fails("summaryEasy"), SETTINGS) is None
    assert untranslated_reason(fails("summary", "summaryEasy"), SETTINGS) is None
    assert untranslated_reason(fails("teaser"), SETTINGS) == (
        "deutsche Fassung nach der Korrektur mit Befund fail: unknown_fact"
    )
    assert untranslated_reason(fails(None), SETTINGS) is not None
    assert untranslated_reason(fails("summaryEasy"), WHOLE) is not None


def test_new_text_with_blocked_german_kind_is_translated_and_rewritten(api, raw, tmp_path):  # noqa: F811
    """Sperrt ein Regelbefund nur die einfache Sprache, wird übersetzt und geprüft; danach
    schreibt der Schreiber die einfache Sprache neu."""
    log: list = []
    api["transport"] = _server(
        log,
        lambda n: [],
        second=lambda: TEXTS,
        first=lambda: _unknown_fact("summaryEasy"),
        fix=_no_fix,
    )
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert result.error is None
    kinds = _systems(log)
    assert kinds[:4] == ["facts", "texts", "correct", "correct"]
    assert kinds[4:9] == ["translate", "translate", "check", "check", "check"]
    assert result.rewritten[20260001] == "accepted"
    record = store.load(20260001, content)
    assert record["generated"]["rewrite"]["kinds"] == ["summaryEasy"]
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summary", "summaryEasy")


def test_untranslated_text_of_an_earlier_run_is_rewritten(api, raw, tmp_path):  # noqa: F811
    """Text eines früheren Laufs, nicht übersetzt: Der Lauf schreibt die gesperrte Textart
    neu, übersetzt und prüft alle Textarten."""
    log: list = []
    api["transport"] = _server(
        log,
        lambda n: [],
        second=lambda: TEXTS,
        first=lambda: _unknown_fact("summaryEasy"),
        fix=_no_fix,
    )
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    before = store.load(20260001, content)
    assert before["generated"]["translation"]["skipped"].endswith("fail: unknown_fact")
    assert before["checks"]["ai"] is None and released_kinds(before, SETTINGS)[0] == ()
    log.clear()
    result = _run(SETTINGS, raw, content)
    assert _systems(log) == ["texts", "translate", "translate", "check", "check", "check"]
    assert result.generated[20260001] == "skipped"
    assert result.checked[20260001] == "checked"
    assert result.rewritten[20260001] == "accepted"
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["kinds"] == ["summaryEasy"]
    # Im Hinweis und im Protokoll nur die Befunde der deutschen Fassung
    assert {(x["lang"], x["text"]) for x in rewrite["before"]} == {("de", "summaryEasy")}
    assert "(fr)" not in log[0]["messages"][1]["content"]
    assert record["generated"]["translation"] == {"from": "de", "languages": ["fr", "it"]}
    assert record["texts"]["de"]["teaser"] == TEXTS["de"]["teaser"]
    assert len(record["texts"]["it"]["summary"]) == len(TEXTS["de"]["summary"])
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summary", "summaryEasy")
    assert record["checks"]["ai"]["usage"]["calls"] == 3
    assert result.budget.per_model["mistral-small-4"].calls == 3


def test_untranslated_rewrite_frees_the_clean_kinds(api, raw, tmp_path):  # noqa: F811
    """Bleibt die neu geschriebene Textart gesperrt, werden die übrigen trotzdem frei."""
    log: list = []
    still = lambda: _unknown_fact("summaryEasy")  # noqa: E731
    api["transport"] = _server(log, lambda n: [], second=still, first=still, fix=_no_fix)
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    result = _run(SETTINGS, raw, content)
    assert result.rewritten[20260001] == "accepted"
    record = store.load(20260001, content)
    assert record["generated"]["rewrite"]["released"] == ["teaser", "summary"]
    assert record["texts"]["de"]["summaryEasy"][0]["facts"] == ["f9"]
    assert released_kinds(record, SETTINGS)[0] == ("teaser", "summary")


def test_untranslated_rewrite_stops_when_every_kind_stays_blocked(api, raw, tmp_path):  # noqa: F811
    """Teaser bleibt in de gesperrt (sperrt das ganze Geschäft): keine Übersetzung, keine
    Prüfung, Stand von vorher."""
    log: list = []
    every = lambda: _unknown_fact("teaser", "summary", "summaryEasy")  # noqa: E731
    api["transport"] = _server(log, lambda n: [], second=every, first=every, fix=_no_fix)
    content = tmp_path / "content"
    result = _run(SETTINGS, raw, content)
    assert result.error is None
    assert result.checked[20260001] == "untranslated"
    assert result.rewritten[20260001] == "rejected"
    assert _systems(log)[-1] == "texts" and "translate" not in _systems(log)
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["kinds"] == ["teaser", "summary", "summaryEasy"]
    assert rewrite["stopped"].startswith("deutsche Fassung mit Befund fail in teaser")
    assert rewrite["accepted"] is False and rewrite["usage"]["checker"]["calls"] == 0
    assert record["checks"]["ai"] is None
    assert record["generated"]["translation"]["skipped"]


def test_untranslated_rewrite_rejected_after_the_check(api, raw, tmp_path):  # noqa: F811
    """Sperrt die Prüfung danach den Teaser: Stand von vorher (nicht übersetzt, ohne
    Prüfung), der Verbrauch des Prüfers steht im Protokoll und im Kostendeckel."""
    log: list = []
    api["transport"] = _server(
        log,
        lambda n: [_teaser_finding()],
        second=lambda: TEXTS,
        first=lambda: _unknown_fact("summaryEasy"),
        fix=_no_fix,
    )
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    result = _run(SETTINGS, raw, content)
    assert result.checked[20260001] == "untranslated"
    assert result.rewritten[20260001] == "rejected"
    record = store.load(20260001, content)
    rewrite = record["generated"]["rewrite"]
    assert rewrite["accepted"] is False and rewrite["released"] == []
    assert record["checks"]["ai"] is None and set(record["texts"]) == {"de"}
    assert record["generated"]["translation"]["skipped"]
    assert rewrite["usage"]["checker"]["calls"] == 3
    assert result.budget.per_model["mistral-small-4"].calls == 3
