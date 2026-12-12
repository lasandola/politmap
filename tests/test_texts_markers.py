"""Erster Lauf über Infomaniak (11.12.2026): Belegmarken im Text, abgeschnittene Antworten,
KI-Prüfung mit Urteil pro Satz. Alle Texte sind Attrappen."""

import json

import httpx
import pytest

from pipeline.texts.checks import rule_findings
from pipeline.texts.generate import (
    ai_check,
    check_messages,
    check_schema,
    generate_record,
    verify_facts,
)
from pipeline.texts.llm import ChatClient, ModelError
from pipeline.texts.markers import clean_sentences
from pipeline.texts.settings import load_text_settings
from pipeline.texts.source import load_sources
from tests.test_texts_checks import record as rule_record
from tests.test_texts_checks import sentence
from tests.test_texts_generate import (  # noqa: F401
    TEXTS,
    check_answer,
    confirm_answer,
    fake_server,
    motion_snapshot,
    source,
    wire,
)

SETTINGS = load_text_settings()
FIELDS = ["title", *SETTINGS.source_fields]


def test_matching_markers_are_removed_and_sentences_split():
    items = [
        {
            "text": "Satz eins [f1]. Satz zwei nennt dies [f2] und das [f3]. Satz drei. (f4)",
            "facts": ["f1", "f2", "f3", "f4"],
        }
    ]
    out, stats = clean_sentences(items, FIELDS)
    assert out == [
        {"text": "Satz eins.", "facts": ["f1"]},
        {"text": "Satz zwei nennt dies und das.", "facts": ["f2", "f3"]},
        {"text": "Satz drei.", "facts": ["f4"]},
    ]
    assert stats == {"removed": 4, "split": 1}


def test_marker_list_and_single_sentence():
    out, stats = clean_sentences([{"text": "Ein Satz [f1, f2].", "facts": ["f1", "f2"]}], FIELDS)
    assert out == [{"text": "Ein Satz.", "facts": ["f1", "f2"]}]
    assert stats == {"removed": 1, "split": 0}


def test_no_split_when_a_sentence_has_no_marker_or_facts_differ():
    # Zweiter Satz ohne Marke: Zuordnung unklar, nur Marken weg
    items = [{"text": "Satz eins [f1]. Satz zwei.", "facts": ["f1", "f2"]}]
    out, _ = clean_sentences(items, FIELDS)
    assert out == [{"text": "Satz eins. Satz zwei.", "facts": ["f1", "f2"]}]
    # f3 steht in facts, aber in keiner Marke: nicht teilen, sonst fiele f3 weg
    items = [{"text": "Satz eins [f1]. Satz zwei [f2].", "facts": ["f1", "f2", "f3"]}]
    out, _ = clean_sentences(items, FIELDS)
    assert out == [{"text": "Satz eins. Satz zwei.", "facts": ["f1", "f2", "f3"]}]


@pytest.mark.parametrize(
    "text",
    ["Satz eins [f1]. Satz zwei [f4].", "Satz eins [f1]. Satz zwei [responseProposal]."],
)
def test_foreign_markers_leave_the_sentence_unchanged(text):
    """Marke eines fremden Fakts oder eines Feldes: möglicher Belegfehler, nichts entfernen."""
    items = [{"text": text, "facts": ["f1", "f2"]}]
    out, stats = clean_sentences(items, FIELDS)
    assert out == items and stats == {"removed": 0, "split": 0}


def test_remaining_marker_is_a_finding_without_follow_up_findings():
    r = rule_record()
    r["texts"]["de"]["summary"][0] = sentence("Satz eins [f4].")
    r["texts"]["de"]["summary"][1] = sentence("Es kostet 2,5 Millionen [responseProposal].")
    found = rule_findings(r, SETTINGS)
    markers = [x for x in found if x["check"] == "fact_marker"]
    assert [(x["sentence"], x["detail"]) for x in markers] == [
        (1, "Belegmarke im Text: [f4]"),
        (2, "Belegmarke im Text: [responseProposal]"),
    ]
    assert {x["level"] for x in markers} == {"fail"}
    # Die Ziffer aus «f4» ist keine Zahl ohne Beleg
    assert not [x for x in found if x["check"] == "number_not_in_quotes"]
    assert not [x for x in found if x["check"] == "numbers_differ_between_languages"]


def test_generate_record_cleans_markers(source):  # noqa: F811
    _, src = source
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"] = [
        {
            "text": "Der Bundesrat will das Testgesetz ändern [f1]. Gemeinden sollen bis zu "
            "1'500 Franken pro Jahr erhalten [f2].",
            "facts": ["f1", "f2"],
        }
    ]
    writer = SETTINGS.model("apertus-8b")
    client = ChatClient(writer.endpoint, transport=fake_server([], texts=texts))
    record = generate_record(src, SETTINGS, writer, client)
    assert record["texts"]["de"]["summary"] == TEXTS["de"]["summary"]
    assert record["generated"]["markers"] == {"removed": 2, "split": 1}
    assert not [x for x in record["checks"]["rules"] if x["level"] == "fail"]


def test_short_quote_is_kept_when_it_is_the_whole_field(tmp_path):
    folder = motion_snapshot(tmp_path / "raw")
    src = load_sources([folder], SETTINGS.languages, SETTINGS.source_fields)[20269999]
    facts = [
        {"id": "f1", "field": "responseProposal", "statement": "x", "quote": "Ablehnung"},
        {"id": "f2", "field": "submittedText", "statement": "x", "quote": "Der Bundesrat"},
    ]
    ok, rejected = verify_facts(facts, src, SETTINGS)
    assert [x["id"] for x in ok] == ["f1"]
    assert [x["reason"] for x in rejected] == ["Zitat hat 13 Zeichen"]


# Abgeschnittene Antworten (finish_reason length)


def _truncated(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {"content": '{"teaser": [{"text": "Wieder und wieder und'},
                    "finish_reason": "length",
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 4096},
        },
    )


@pytest.fixture
def infomaniak_env(monkeypatch):
    monkeypatch.setenv("INFOMANIAK_PRODUCT_ID", "4711")
    monkeypatch.setenv("INFOMANIAK_API_KEY", "geheim-test")


def test_truncated_answer_is_retried_fresh_and_looser(source, infomaniak_env, capsys):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    inner = fake_server([]).handler
    log: list = []

    def handler(request):
        body = json.loads(request.content)
        log.append(body)
        first_texts = "drei kurze Texte" in body["messages"][0]["content"] and len(log) == 2
        return _truncated(request) if first_texts else inner(request)

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    retry = log[2]
    # Die abgeschnittene Antwort geht nicht zurück an das Modell
    assert [m["role"] for m in retry["messages"]] == ["system", "user"]
    assert "brach nach 4096 Tokens ab" in retry["messages"][1]["content"]
    # Nur dieser Versuch eine Stufe lockerer, danach wieder json_schema
    assert retry["response_format"]["type"] == "json_object"
    assert log[3]["response_format"]["type"] == "json_schema"
    usage = record["generated"]["usage"]
    assert usage["calls"] == 5 and usage["outputTokens"] == 4096 + 4 * 50
    assert usage["structuredOutput"] == "json_object"
    assert "finish_reason length" in capsys.readouterr().err


def test_truncated_twice_is_a_business_error(source, infomaniak_env):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    inner = fake_server([]).handler

    def handler(request):
        body = json.loads(request.content)
        if "drei kurze Texte" in body["messages"][0]["content"]:
            return _truncated(request)
        return inner(request)

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, writer, client)
    assert "abgeschnitten" in record["error"] and "finish_reason length" in record["error"]
    usage = record["generated"]["usage"]
    # Gescheiterte Versuche zählen zum Kostendeckel
    assert usage["calls"] == 3 and usage["outputTokens"] == 50 + 2 * 4096
    assert usage["chf"] > 0


def test_complete_json_with_trailing_length_is_accepted(source, infomaniak_env):  # noqa: F811
    """Vollständiges JSON, danach bis max_tokens Leerraum: gilt, weil geprüft."""
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    inner = fake_server([]).handler

    def handler(request):
        res = inner(request)
        data = res.json()
        data["choices"][0]["message"]["content"] += "\n" * 50
        data["choices"][0]["finish_reason"] = "length"
        return httpx.Response(200, json=data)

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record and record["generated"]["usage"]["calls"] == 4


# KI-Prüfung mit Urteil pro Satz


def _written(src):
    writer = SETTINGS.model("apertus-8b")
    return generate_record(
        src, SETTINGS, writer, ChatClient(writer.endpoint, transport=fake_server([]))
    )


def test_check_prompt_has_all_fields_and_quotes_per_sentence(source):  # noqa: F811
    _, src = source
    record = _written(src)
    system, user = check_messages(src, record, SETTINGS)
    assert "verdict" in system and "new_fact" in system
    # Enge Frage: nicht die ganze Quelle, jeder Satz mit ID und den Zitaten seiner Fakten
    assert "### Feld:" not in user
    assert "[de.summary.2] Gemeinden sollen bis zu 1'500 Franken pro Jahr erhalten." in user
    quote = record["facts"][1]["quote"]
    assert f"    Zitat (initialSituation): «{quote}»" in user
    ids = check_schema(["de.teaser.1"])["properties"]["sentences"]["items"]["properties"]["id"]
    assert ids["enum"] == ["de.teaser.1"]


def test_check_verdicts(source):  # noqa: F811
    _, src = source
    record = _written(src)
    checker = SETTINGS.model("qwen-27b")

    def answer(rewrite):
        def handler(request):
            body = json.loads(request.content)
            if "zweite Meinung" in body["messages"][0]["content"]:
                data = confirm_answer(body["messages"][1]["content"])
                text = json.dumps(wire(data), ensure_ascii=False)
                return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
            data = check_answer(body["messages"][1]["content"])
            if data["sentences"][0]["id"].startswith("de."):
                rewrite(data["sentences"])
            text = json.dumps(wire(data), ensure_ascii=False)
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

        return ChatClient(checker.endpoint, transport=httpx.MockTransport(handler))

    # Alle ok: keine Befunde, Status nicht fail
    r = ai_check(src, record, SETTINGS, checker, answer(lambda s: None))
    assert r["checks"]["ai"]["findings"] == [] and r["checks"]["ai"]["sentences"] == 15
    assert r["checks"]["status"] != "fail"

    # new_fact mit Wörtern aus dem Satz: Befund ai_new_fact, sperrt
    def problem(s):
        if len(s) > 1 and s[1]["id"] == "de.summary.1":
            s[1]["verdict"] = "problem"
            s[1]["findings"] = [
                {"issue": "unsupported", "words": "Der Bundesrat", "explanation": "x"}
            ]

    r = ai_check(src, record, SETTINGS, checker, answer(problem))
    assert [
        (x["check"], x["lang"], x["text"], x["sentence"]) for x in r["checks"]["ai"]["findings"]
    ] == [("ai_new_fact", "de", "summary", 1)]
    assert r["checks"]["status"] == "fail"

    # Fehlt ein Urteil, ist die Antwort ungültig
    with pytest.raises(ModelError, match="ohne Urteil: de.teaser.1"):
        ai_check(src, record, SETTINGS, checker, answer(lambda s: s.pop(0)))


# Hinweise aus dem Review (11.12.2026)

DE_ABBR = SETTINGS.abbreviations("de")


@pytest.mark.parametrize(
    "text",
    [
        "Es geht um 5 Mio. [f1] Franken pro Jahr. Satz zwei [f2].",
        "Betroffen sind z. B. [f1] Gemeinden und Kantone. Satz zwei [f2].",
        "Betroffen sind z.B. [f1] Gemeinden. Satz zwei [f2].",
        "Gemeint sind etwa die Kantone. [f1] und die Gemeinden. [f2]",
    ],
)
def test_abbreviation_or_lowercase_after_marker_is_no_sentence_end(text):
    """Punkt einer Abkürzung oder kein Satzanfang danach: nicht teilen, nur Marken weg."""
    out, stats = clean_sentences([{"text": text, "facts": ["f1", "f2"]}], FIELDS, DE_ABBR)
    assert len(out) == 1 and out[0]["facts"] == ["f1", "f2"]
    assert "[f" not in out[0]["text"] and stats["split"] == 0


def test_sentence_start_after_quote_and_abbreviation_mid_sentence():
    items = [
        {
            "text": "Es geht um 5 Mio. [f1] Franken [f1]. «Neu» ist die Frist [f2]. "
            "Satz drei. [f3]",
            "facts": ["f1", "f2", "f3"],
        }
    ]
    out, _ = clean_sentences(items, FIELDS, DE_ABBR)
    assert out == [
        {"text": "Es geht um 5 Mio. Franken.", "facts": ["f1"]},
        {"text": "«Neu» ist die Frist.", "facts": ["f2"]},
        {"text": "Satz drei.", "facts": ["f3"]},
    ]


def test_space_before_french_punctuation_is_kept():
    nb = " "
    items = [
        {
            "text": f"Le Conseil fédéral propose{nb}[f1]: rejeter la motion. "
            f"Est-ce la règle [f1]{nb}? Oui, selon le texte{nb}! [f2]",
            "facts": ["f1", "f2"],
        }
    ]
    out, stats = clean_sentences(items, FIELDS, SETTINGS.abbreviations("fr"))
    assert out == [
        {
            "text": f"Le Conseil fédéral propose{nb}: rejeter la motion. Est-ce la règle{nb}?",
            "facts": ["f1"],
        },
        {"text": f"Oui, selon le texte{nb}!", "facts": ["f2"]},
    ]
    assert stats == {"removed": 3, "split": 1}
    # Ohne Teilen bleibt der Leerraum vor «;» und «?» ebenso
    out, _ = clean_sentences(
        [{"text": f"Deux cas [f1]{nb}; un seul est retenu{nb}[f1]?", "facts": ["f1"]}], FIELDS
    )
    assert out == [{"text": f"Deux cas{nb}; un seul est retenu{nb}?", "facts": ["f1"]}]


def test_non_object_entries_are_invalid_answers(source):  # noqa: F811
    from pipeline.texts.generate import _check_validator, _validate_facts, _validate_texts

    with pytest.raises(ValueError, match="kein Objekt"):
        _check_validator(["de.teaser.1"])({"sentences": ["de.teaser.1"]})
    with pytest.raises(ValueError, match="kein Text"):
        _check_validator(["de.teaser.1"])(
            {"sentences": [{"id": "de.teaser.1", "verdict": "ok", "words": ["x"], "reason": ""}]}
        )
    with pytest.raises(ValueError, match="contradiction oder new_fact"):
        _check_validator(["de.teaser.1"])(
            {"sentences": [{"id": "de.teaser.1", "verdict": "problem", "words": "", "reason": ""}]}
        )
    with pytest.raises(ValueError, match="kein Objekt"):
        _validate_facts({"facts": ["f1"]})
    texts = {kind: ["Satz."] for kind in ("teaser", "summary", "summaryEasy")}
    with pytest.raises(ValueError, match="kein Objekt"):
        _validate_texts(texts)

    # Über ai_check: Rückfall greift, Verbrauch beider Versuche zählt
    _, src = source
    record = _written(src)
    checker = SETTINGS.model("qwen-27b")
    calls = []

    def handler(request):
        calls.append(1)
        content = json.dumps({"sentences": ["de.teaser.1"]})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client = ChatClient(checker.endpoint, transport=httpx.MockTransport(handler))
    with pytest.raises(ModelError, match="kein Objekt") as e:
        ai_check(src, record, SETTINGS, checker, client)
    assert len(calls) >= 2 and e.value.usage.calls == len(calls)


def test_prompts_name_whole_field_quotes_and_own_quotes():
    assert "ganze Feld" in SETTINGS.prompts["facts"]
    assert "seinen Zitaten" in SETTINGS.prompts["check"]
    assert "Tatsache" in SETTINGS.prompts["check"]
