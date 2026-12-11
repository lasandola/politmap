"""Claude als Schreibmodell, mit nachgebauter Schnittstelle (kein echter Aufruf)."""

import dataclasses
import json
import re
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from pipeline.texts.generate import ai_check, generate_record
from pipeline.texts.llm import AnswerPending, ChatClient, ClaudeClient, FileClient, make_client
from pipeline.texts.settings import load_text_settings
from tests.test_texts_generate import FACTS, TEXTS, check_answer, source  # noqa: F401 (Fixture)

SETTINGS = load_text_settings()
WRITER = SETTINGS.model("claude-haiku")


def _answer(content, stop_reason="end_turn"):
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=50,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
    )


class FakeClaude:
    """Antwortet je nach Auftrag im Systemprompt wie die Messages-Schnittstelle."""

    def __init__(self, log, answers=None, error=None):
        self.log = log
        self.answers = list(answers or [])
        self.error = error
        self.messages = SimpleNamespace(create=self._create)
        self.models = SimpleNamespace(list=lambda: [SimpleNamespace(id="claude-haiku-5-5")])

    def _create(self, **request):
        self.log.append(request)
        if self.error:
            raise self.error
        if self.answers:
            return self.answers.pop(0)
        system = request["system"]
        if "Belegliste an" in system:
            return _answer({"facts": FACTS})
        if "drei kurze Texte" in system:
            lang = re.search(r"Sprache: (\w+)", system).group(1)
            code = {"Deutsch": "de", "Französisch": "fr", "Italienisch": "it"}[lang]
            return _answer(TEXTS[code])
        return _answer(check_answer(request["messages"][0]["content"]))


def _status_error(cls, status, message):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx2.Response(status, request=request), body=None)


def test_endpoint_picks_client():
    assert isinstance(make_client(WRITER.endpoint), ClaudeClient)
    assert isinstance(make_client(SETTINGS.model("qwen-27b").endpoint), ChatClient)
    assert WRITER.describe()["effort"] == "medium"


def test_generate_record_with_claude(source):  # noqa: F811
    _, src = source
    log: list = []
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude(log))
    record = generate_record(src, SETTINGS, WRITER, client)

    assert "error" not in record
    assert [f["id"] for f in record["facts"]] == ["f1", "f2", "f3"]
    assert set(record["texts"]) == {"de", "fr", "it"}
    assert record["generated"]["writer"]["key"] == "claude-haiku"
    assert record["generated"]["usage"]["calls"] == 4
    first = log[0]
    assert first["model"] == "claude-haiku-5-5"
    assert first["output_config"]["format"]["type"] == "json_schema"
    assert first["output_config"]["effort"] == "medium"
    # Keine Stichprobenparameter, Systemprompt getrennt, nur eine Nutzernachricht
    assert not {"temperature", "top_p", "top_k"} & set(first)
    assert [m["role"] for m in first["messages"]] == ["user"]
    # SDA-Meldungen (proceedings) gehen nie an das Modell
    assert all("Muster sagte" not in r["messages"][0]["content"] for r in log)


def test_invalid_answer_gets_fresh_prompt(source):  # noqa: F811
    _, src = source
    log: list = []
    answers = [_answer("kein JSON"), _answer({"facts": FACTS})]
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude(log, answers=answers))
    record = generate_record(src, SETTINGS, WRITER, client)
    assert "error" not in record
    # Zweiter Versuch: neuer Aufruf mit Hinweis, alte Antwort wird nicht zurückgespielt
    assert len(log[1]["messages"]) == 1
    assert "ungültig" in log[1]["messages"][0]["content"]


@pytest.mark.parametrize(
    ("stop_reason", "expected"), [("refusal", "abgelehnt"), ("max_tokens", "max_tokens")]
)
def test_refusal_and_truncation_are_errors(source, stop_reason, expected):  # noqa: F811
    _, src = source
    answers = [_answer({"facts": FACTS}, stop_reason=stop_reason)]
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([], answers=answers))
    record = generate_record(src, SETTINGS, WRITER, client)
    assert expected in record["error"]
    assert record["checks"]["status"] == "fail"


def test_missing_access_stops_the_run(source):  # noqa: F811
    _, src = source
    error = _status_error(anthropic.AuthenticationError, 401, "invalid x-api-key")
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([], error=error))
    with pytest.raises(SystemExit, match="ant auth login"):
        generate_record(src, SETTINGS, WRITER, client)


def test_empty_credit_stops_the_run(source):  # noqa: F811
    _, src = source
    error = _status_error(
        anthropic.BadRequestError, 400, "Your credit balance is too low to access the API"
    )
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([], error=error))
    with pytest.raises(SystemExit, match="Guthaben"):
        generate_record(src, SETTINGS, WRITER, client)


def test_claude_cannot_check_itself(source):  # noqa: F811
    _, src = source
    record = generate_record(
        src, SETTINGS, WRITER, ClaudeClient(WRITER.endpoint, sdk=FakeClaude([]))
    )
    with pytest.raises(ValueError):
        ai_check(src, record, SETTINGS, WRITER, ClaudeClient(WRITER.endpoint, sdk=FakeClaude([])))


def test_list_models():
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([]))
    assert client.list_models() == ["claude-haiku-5-5"]


def _answer_all(folder, texts=TEXTS):
    """Beantwortet alle offenen Aufträge so, wie es Claude im Chat täte."""
    for path in sorted((folder / "pending").glob("*.md")):
        body = path.read_text(encoding="utf-8")
        if body.startswith("# Auftrag facts"):
            content = {"facts": FACTS}
        else:
            lang = re.search(r"Sprache: (\w+)", body).group(1)
            content = texts[{"Deutsch": "de", "Französisch": "fr", "Italienisch": "it"}[lang]]
        answer = folder / "answers" / f"{path.stem}.json"
        answer.parent.mkdir(parents=True, exist_ok=True)
        answer.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")


def test_chat_workflow_uses_files_and_same_checks(source, tmp_path):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("claude-chat")
    client = make_client(writer.endpoint)
    assert isinstance(client, FileClient)
    client.root = tmp_path
    folder = tmp_path / "data" / "texts" / "chat"

    # Runde 1: Auftrag Belegliste
    with pytest.raises(AnswerPending) as e:
        generate_record(src, SETTINGS, writer, client)
    assert len(e.value.paths) == 1
    assert e.value.paths[0].read_text(encoding="utf-8").startswith("# Auftrag facts")
    _answer_all(folder)

    # Runde 2: alle drei Sprachen auf einmal
    with pytest.raises(AnswerPending) as e:
        generate_record(src, SETTINGS, writer, client)
    assert len(e.value.paths) == 3
    _answer_all(folder)

    # Runde 3: fertig, mit denselben Prüfungen wie bei einem Server
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert record["rejectedFacts"][0]["id"] == "f4"  # Zitat nicht in der Quelle
    assert [x["check"] for x in record["checks"]["rules"]] == ["ai_check_missing"]
    assert record["generated"]["writer"]["family"] == "claude"
    assert not list((folder / "pending").glob("*.md"))


def test_chat_answer_belongs_to_one_prompt(source, tmp_path):  # noqa: F811
    """Eine Antwort gilt nur für genau den Prompt, zu dem sie gehört."""
    writer = SETTINGS.model("claude-chat")
    a = FileClient.key(writer, "facts", "System", "Eingabe A")
    b = FileClient.key(writer, "facts", "System", "Eingabe B")
    assert a != b


def test_invalid_chat_answer_is_an_error(source, tmp_path):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("claude-chat")
    client = FileClient(writer.endpoint, root=tmp_path)
    with pytest.raises(AnswerPending) as e:
        generate_record(src, SETTINGS, writer, client)
    answer = e.value.paths[0].parent.parent / "answers" / f"{e.value.paths[0].stem}.json"
    answer.parent.mkdir(parents=True)
    answer.write_text('{"facts": "keine Liste"}', encoding="utf-8")
    record = generate_record(src, SETTINGS, writer, client)
    assert "ungültig" in record["error"]


def test_every_model_has_a_label():
    """Supervision AH2: lesbarer Modellname für die Website."""
    from pipeline.texts.settings import load_text_settings

    models = load_text_settings().raw["models"]
    assert all(isinstance(m.get("label"), str) and m["label"] for m in models.values())
    assert models["claude-chat"]["label"] == "Claude Opus 5.5 (Anthropic)"


def test_server_errors_keep_server_text_out_of_files(source, capsys):  # noqa: F811
    _, src = source
    error = _status_error(anthropic.InternalServerError, 500, "overloaded: details here")
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([], error=error))
    record = generate_record(src, SETTINGS, WRITER, client)
    assert record["error"] == "claude-haiku: Fehler HTTP 500"
    assert "details here" in capsys.readouterr().err
    # Gescheiterter Aufruf zählt mit (ohne Preis ohne Schätzung der Tokens)
    assert record["generated"]["usage"]["calls"] == 1


def test_failed_claude_call_is_estimated_when_paid(source):  # noqa: F811
    _, src = source
    from pipeline.texts.llm import ModelError
    from pipeline.texts.settings import Price

    paid = dataclasses.replace(WRITER, price=Price(1.0, 5.0))
    error = _status_error(anthropic.BadRequestError, 400, "prompt is too long")
    client = ClaudeClient(WRITER.endpoint, sdk=FakeClaude([], error=error))
    with pytest.raises(ModelError) as e:
        client.complete_json(paid, "system", "user", {}, "facts", lambda d: None)
    assert str(e.value) == "claude-haiku: Anfrage abgelehnt (HTTP 400)"
    assert e.value.usage.estimated_calls == 1
    assert e.value.usage.output_tokens == WRITER.max_tokens
    assert e.value.usage.input_tokens == len("system") + len("user")
