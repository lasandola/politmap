"""Infomaniak und andere API-Server: Route, Zugang, strukturierte Ausgabe, Tokens, Kosten.

Kein echter Server: httpx.MockTransport spielt die Schnittstelle nach.
"""

import json

import httpx
import pytest

from pipeline.texts.generate import generate_record, lms_load
from pipeline.texts.llm import ChatClient, EndpointError, ModelError, Usage, read_usage
from pipeline.texts.settings import Price, TextSettings, load_text_settings
from tests.test_texts_generate import fake_server, source  # noqa: F401

SETTINGS = load_text_settings()


@pytest.fixture
def infomaniak_env(monkeypatch):
    monkeypatch.setenv("INFOMANIAK_PRODUCT_ID", "4711")
    monkeypatch.setenv("INFOMANIAK_API_KEY", "geheim-test")


def recording(log: list, rewrite=None, **kwargs) -> httpx.MockTransport:
    """fake_server, dazu Anfrage (URL, Header) im Log; rewrite ändert die Antwort."""
    inner = fake_server([], **kwargs).handler

    def handler(request: httpx.Request) -> httpx.Response:
        log.append(request)
        res = inner(request)
        return rewrite(request, res) if rewrite else res

    return httpx.MockTransport(handler)


def test_route_and_bearer_token(source, infomaniak_env):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    log: list = []
    client = ChatClient(writer.endpoint, transport=recording(log))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    request = log[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.infomaniak.com/2/ai/4711/openai/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer geheim-test"
    body = json.loads(request.content)
    assert body["model"] == "google/gemma-4-31B-it"
    assert body["max_tokens"] <= 5000
    assert body["response_format"]["type"] == "json_schema"
    # Der Schlüssel steht nirgends im Datensatz
    assert "geheim-test" not in json.dumps(record)


def _reject(modes: set[str]):
    def rewrite(request, res):
        fmt = (json.loads(request.content).get("response_format") or {}).get("type")
        if fmt in modes:
            return httpx.Response(400, json={"error": f"response_format {fmt} not supported"})
        return res

    return rewrite


@pytest.mark.parametrize(
    "rejected,expected",
    [({"json_schema"}, "json_object"), ({"json_schema", "json_object"}, "none")],
)
def test_response_format_falls_back_and_is_recorded(
    source,  # noqa: F811
    infomaniak_env,
    rejected,
    expected,
):
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    log: list = []
    client = ChatClient(writer.endpoint, transport=recording(log, _reject(rejected)))
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert record["generated"]["usage"]["structuredOutput"] == expected
    # Die angenommene Stufe gilt für alle weiteren Aufrufe: keine abgelehnten Versuche mehr
    first_ok = next(
        i
        for i, r in enumerate(log)
        if (json.loads(r.content).get("response_format") or {}).get("type") not in rejected
    )
    later = [(json.loads(r.content).get("response_format") or {}).get("type") for r in log]
    assert all(t not in rejected for t in later[first_ok:])
    assert len(log) == first_ok + 4  # Belegliste und drei Sprachen


def test_other_400_is_a_business_error_not_a_fallback(source, infomaniak_env, capsys):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")

    def rewrite(request, res):
        return httpx.Response(400, json={"error": "input too long"})

    client = ChatClient(writer.endpoint, transport=recording([], rewrite))
    record = generate_record(src, SETTINGS, writer, client)
    # Eigene Meldung mit Statuscode in der Datei, der Text des Servers nur im Log
    assert record["error"] == "infomaniak: Anfrage abgelehnt (HTTP 400)"
    assert "input too long" in capsys.readouterr().err
    assert record["checks"]["status"] == "fail"
    # Ohne Tokens vom Server zählt der Versuch geschätzt: max_tokens als Ausgabe
    usage = record["generated"]["usage"]
    assert usage["estimatedCalls"] == 1 and usage["outputTokens"] == writer.max_tokens
    assert usage["inputTokens"] > 0 and usage["chf"] > 0
    # Kein dauerhafter Rückfall, wenn auch ohne response_format nichts ging
    assert client._structured == "json_schema"


def test_usage_fields_and_costs(source, infomaniak_env):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")

    def rewrite(request, res):
        data = res.json()
        data["usage"] = {"input_tokens": 1000, "output_tokens": 500}
        return httpx.Response(200, json=data)

    client = ChatClient(writer.endpoint, transport=recording([], rewrite))
    usage = generate_record(src, SETTINGS, writer, client)["generated"]["usage"]
    assert usage["inputTokens"] == 4000 and usage["outputTokens"] == 2000
    # 4000 × 0.20 + 2000 × 0.40 pro Million Tokens
    assert usage["chf"] == pytest.approx(0.0016)
    assert read_usage({"usage": {"prompt_tokens": 7, "completion_tokens": 3}}) == (7, 3)
    assert read_usage({"usage": {"input_tokens": 7, "output_tokens": 3}}) == (7, 3)
    assert read_usage({}) == (0, 0)


def test_local_model_has_no_costs():
    u = Usage(input_tokens=10, output_tokens=5, calls=1)
    assert "chf" not in u.as_dict()
    assert u.as_dict(Price(1.0, 2.0))["chf"] == pytest.approx(0.00002)
    assert SETTINGS.model("qwen-27b").cost_chf(10**6, 10**6) == 0.0


@pytest.mark.parametrize("status", [401, 402, 403, 404])
def test_access_errors_stop_the_run(source, infomaniak_env, status):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    client = ChatClient(
        writer.endpoint,
        transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"error": "nein"})),
    )
    with pytest.raises(EndpointError, match=str(status)):
        generate_record(src, SETTINGS, writer, client)


def test_overload_is_retried(source, infomaniak_env):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    inner = fake_server([]).handler
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) <= 2:
            return httpx.Response(503, json={"error": "busy"})
        return inner(request)

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler), retry_wait=0)
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert len(calls) == 2 + 4

    down = ChatClient(
        writer.endpoint,
        transport=httpx.MockTransport(lambda r: httpx.Response(503)),
        retry_wait=0,
    )
    with pytest.raises(EndpointError, match="503"):
        generate_record(src, SETTINGS, writer, down)


def test_dropped_connection_is_retried(source, infomaniak_env):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    inner = fake_server([]).handler
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return inner(request)

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler), retry_wait=0)
    record = generate_record(src, SETTINGS, writer, client)
    assert "error" not in record
    assert len(calls) == 1 + 4

    def always(request):
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    down = ChatClient(writer.endpoint, transport=httpx.MockTransport(always), retry_wait=0)
    with pytest.raises(EndpointError, match="Verbindung getrennt"):
        generate_record(src, SETTINGS, writer, down)


def test_unreachable_server_stops_the_run(source):  # noqa: F811
    _, src = source
    writer = SETTINGS.model("qwen-27b")

    def handler(request):
        raise httpx.ConnectError("refused")

    client = ChatClient(writer.endpoint, transport=httpx.MockTransport(handler))
    with pytest.raises(EndpointError, match="nicht erreichbar"):
        generate_record(src, SETTINGS, writer, client)


def _settings_with(change) -> TextSettings:
    raw = json.loads(json.dumps(SETTINGS.raw))
    change(raw)
    return TextSettings(raw=raw, prompts=SETTINGS.prompts)


def test_model_limits_and_prices_are_enforced():
    too_long = _settings_with(lambda r: r["models"]["gemma-4-31b"].update(max_tokens=8000))
    with pytest.raises(SystemExit, match="5000"):
        too_long.model("gemma-4-31b")
    no_price = _settings_with(lambda r: r["models"]["qwen-397b"].pop("price_chf_per_mtok"))
    with pytest.raises(SystemExit, match="Preis fehlt"):
        no_price.model("qwen-397b")


def test_api_models_and_defaults():
    expected = {
        "gemma-4-31b": ("google/gemma-4-31B-it", "gemma", 0.20, 0.40),
        "mistral-small-4": ("mistralai/Mistral-Small-4-119B-2603", "mistral", 0.20, 0.75),
        "qwen-27b-api": ("Qwen/Qwen3.8-27B-FP8", "qwen", 0.40, 3.00),
        "apertus-70b": ("swiss-ai/Apertus-v1.5-70B", "apertus", 0.70, 2.50),
        "qwen-397b": ("Qwen/Qwen3.5-397B-A17B-FP8", "qwen", 0.80, 3.60),
        "kimi-k2.6": ("moonshotai/Kimi-K2.6", "kimi", 0.60, 3.00),
    }
    for key, (model_id, family, price_in, price_out) in expected.items():
        m = SETTINGS.model(key)
        assert (m.model, m.family, m.endpoint.name) == (model_id, family, "infomaniak")
        assert (m.price.input, m.price.output) == (price_in, price_out)
    writer = SETTINGS.model(SETTINGS.default("writer"))
    checker = SETTINGS.model(SETTINGS.default("checker"))
    assert writer.key == "gemma-4-31b" and checker.key == "kimi-k2.6"
    assert writer.family != checker.family
    assert SETTINGS.max_chf_per_run == 10
    # Vorerst nur Hinweise (wechseln mit dem Neuschreiben des Bestands)
    assert SETTINGS.level("ai_check_missing") == "warn"
    assert SETTINGS.level("missing_attribution") == "fail"


def test_lms_is_only_used_for_lmstudio(monkeypatch):
    calls = []
    monkeypatch.setattr("pipeline.texts.generate.shutil.which", lambda _: "/usr/bin/lms")
    monkeypatch.setattr(
        "pipeline.texts.generate.subprocess.run", lambda *a, **k: calls.append(a) or None
    )
    lms_load(SETTINGS.model("gemma-4-31b"))
    lms_load(SETTINGS.model("qwen-27b-api"))
    assert calls == []


def test_texts_entry_point_does_not_load_polars():
    """`python -m pipeline.texts` für Rechner ohne AVX2: weder Polars noch DuckDB."""
    import subprocess
    import sys

    code = (
        "import sys; import pipeline.texts.__main__, pipeline.texts.cli, pipeline.texts.run; "
        "bad = [m for m in ('polars', 'duckdb') if m in sys.modules]; "
        "sys.exit(1 if bad else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_failed_attempts_count_with_server_usage(source, infomaniak_env):  # noqa: F811
    """Zwei ungültige Antworten: Die Tokens beider Versuche stehen im Fehler und in der Datei."""
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")

    def rewrite(request, res):
        data = res.json()
        data["choices"][0]["message"]["content"] = "kein JSON"
        return httpx.Response(200, json=data)

    client = ChatClient(writer.endpoint, transport=recording([], rewrite))
    with pytest.raises(ModelError) as e:
        client.complete_json(writer, "s", "u", {}, "facts", lambda d: None)
    assert e.value.usage.calls == 2 and e.value.usage.input_tokens == 200
    assert e.value.usage.estimated_calls == 0
    usage = generate_record(src, SETTINGS, writer, client)["generated"]["usage"]
    assert usage["calls"] == 2 and usage["chf"] == pytest.approx((200 * 0.2 + 100 * 0.4) / 1e6)


@pytest.mark.parametrize("status", [404, 503])
def test_server_text_and_product_id_stay_out_of_messages(
    source,  # noqa: F811
    infomaniak_env,
    capsys,
    status,
):
    _, src = source
    writer = SETTINGS.model("gemma-4-31b")
    body = "product 4711 unknown at https://api.infomaniak.com/2/ai/4711/openai/v1"
    client = ChatClient(
        writer.endpoint,
        transport=httpx.MockTransport(lambda r: httpx.Response(status, text=body)),
        retry_wait=0,
    )
    with pytest.raises(EndpointError) as e:
        generate_record(src, SETTINGS, writer, client)
    assert f"HTTP {status}" in str(e.value)
    assert "4711" not in str(e.value) and "unknown" not in str(e.value)
    err = capsys.readouterr().err
    assert "unknown" in err and "4711" not in err and "<INFOMANIAK_PRODUCT_ID>" in err
