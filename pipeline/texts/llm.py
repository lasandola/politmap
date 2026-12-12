"""Clients für die Sprachmodelle.

- ChatClient: Server mit OpenAI-kompatibler Schnittstelle (LM Studio, Ollama, Infomaniak),
  nur über httpx.
- ClaudeClient: Claude über das offizielle SDK von Anthropic.
- FileClient: Aufträge und Antworten als Dateien (Ablauf «chat»: Claude schreibt im Chat).

Welcher Client gilt, bestimmt der Endpunkt in config/texts.yaml (make_client). Das Modell
lässt sich so ohne Codeänderung wechseln. Schlüssel kommen aus der Umgebung und erscheinen
nie in Ausgaben oder Dateien.
"""

import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx

from ..paths import ROOT
from .settings import Endpoint, Model, Price

# Denkspuren, die manche Modelle vor die Antwort setzen (Qwen, Apertus).
_REASONING = re.compile(
    r"<think>.*?</think>|<\|inner_prefix\|>.*?<\|inner_suffix\|>", flags=re.DOTALL
)


class ModelError(RuntimeError):
    """Das Modell lieferte nach allen Versuchen keine brauchbare Antwort.

    usage: Verbrauch der gescheiterten Versuche (aus der Antwort des Servers oder
    geschätzt, siehe estimate_usage). Er zählt zum Kostendeckel.
    """

    def __init__(self, message: str, usage: "Usage | None" = None):
        super().__init__(message)
        self.usage = usage if usage is not None else Usage()


class EndpointError(RuntimeError):
    """Technischer Fehler beim Server (nicht erreichbar, Zugang, Guthaben, Ausfall).

    Anders als ModelError betrifft er nicht ein einzelnes Geschäft: Der Lauf bricht ab,
    fertige Geschäfte bleiben gespeichert.
    """


class AnswerPending(Exception):
    """Ablauf «chat»: Die Antwort auf einen Auftrag fehlt noch (Datei in pending/)."""

    def __init__(self, paths: list[Path]):
        super().__init__(", ".join(str(x) for x in paths))
        self.paths = paths


# Strukturierte Ausgabe, von streng nach locker. Fällt ein Server zurück, gilt die lockerste.
STRUCTURED_MODES = ("json_schema", "json_object", "none")


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    calls: int = 0
    structured: str | None = None  # tatsächlich verwendete strukturierte Ausgabe
    estimated_calls: int = 0  # Aufrufe ohne Tokens vom Server, konservativ geschätzt

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.seconds += other.seconds
        self.calls += other.calls
        self.estimated_calls += other.estimated_calls
        if other.structured and (
            self.structured is None
            or STRUCTURED_MODES.index(other.structured) > STRUCTURED_MODES.index(self.structured)
        ):
            self.structured = other.structured

    @classmethod
    def from_dict(cls, data: dict | None) -> "Usage":
        """Verbrauch aus einer gespeicherten Angabe (as_dict), z. B. generated.usage."""
        d = data or {}
        return cls(
            input_tokens=int(d.get("inputTokens") or 0),
            output_tokens=int(d.get("outputTokens") or 0),
            seconds=float(d.get("seconds") or 0.0),
            calls=int(d.get("calls") or 0),
            structured=d.get("structuredOutput"),
            estimated_calls=int(d.get("estimatedCalls") or 0),
        )

    def as_dict(self, price: Price | None = None) -> dict:
        out: dict = {
            "inputTokens": self.input_tokens,
            "outputTokens": self.output_tokens,
            "seconds": round(self.seconds, 1),
            "calls": self.calls,
        }
        if price is not None:
            # Geschätzte Kosten aus Tokens × Preis in config/texts.yaml
            out["chf"] = round(price.chf(self.input_tokens, self.output_tokens), 6)
        if self.structured:
            out["structuredOutput"] = self.structured
        if self.estimated_calls:
            out["estimatedCalls"] = self.estimated_calls
        return out


def estimate_usage(model: Model, prompt_chars: int, seconds: float = 0.0) -> Usage:
    """Konservative Schätzung für einen Aufruf, zu dem der Server keine Tokens nennt.

    Eingabe: ein Token pro Zeichen der Anfrage (ein Token umfasst in de, fr und it in der
    Regel mehrere Zeichen). Ausgabe: max_tokens des Modells.
    """
    return Usage(
        input_tokens=prompt_chars,
        output_tokens=model.max_tokens,
        seconds=seconds,
        calls=1,
        estimated_calls=1,
    )


def _chars(messages: list[dict]) -> int:
    return sum(len(str(m.get("content") or "")) for m in messages)


# Aus bei der Messung der Prüfer (evaluate): Ausschnitte der Antworten könnten veränderte
# Sätze wiedergeben, und das Log ist öffentlich.
DETAILS = {"enabled": True}


def log_detail(text: str) -> None:
    """Einzelheiten eines Fehlers (z. B. Ausschnitt der Serverantwort) nur ins Log (stderr),
    nie in Dateien oder Zusammenfassungen."""
    if DETAILS["enabled"]:
        print(text, file=sys.stderr)


def redact(text: str, endpoints: "list[Endpoint] | tuple[Endpoint, ...]" = ()) -> str:
    """Ersetzt Werte aus der Umgebung, die in base_url stecken (z. B. die Produkt-ID), und
    die aufgelöste Adresse durch ihre Platzhalter."""
    for e in endpoints:
        for var in re.findall(r"\$\{?(\w+)\}?", e.base_url or ""):
            value = os.environ.get(var)
            if value and len(value) >= 3:
                text = text.replace(value, f"<{var}>")
    return text


def read_usage(data: dict) -> tuple[int, int]:
    """Tokens aus der Antwort: OpenAI nennt sie prompt/completion, andere input/output."""
    u = data.get("usage") or {}
    inp = u.get("prompt_tokens")
    out = u.get("completion_tokens")
    if inp is None:
        inp = u.get("input_tokens")
    if out is None:
        out = u.get("output_tokens")
    return int(inp or 0), int(out or 0)


def parse_json(content: str) -> dict:
    """JSON aus der Antwort, auch mit Denkspur oder Codeblock davor."""
    text = _REASONING.sub("", content or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("keine JSON-Antwort")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("JSON ist kein Objekt")
    return data


_UNREACHABLE = (
    "Server {name} nicht erreichbar ({url}). Lokal: Läuft LM Studio mit gestartetem Server? "
    "Siehe docs/texte-lokal.md."
)
# Status, bei denen ein neuer Versuch nichts ändert: Zugang, Guthaben, falsche Adresse.
_FATAL_STATUS = (401, 402, 403, 404)
# Status, bei denen ein späterer Versuch gelingen kann: Last, Ausfall.
_RETRY_STATUS = (408, 409, 429, 500, 502, 503, 504)
# Eigene Meldungen: Der Text des Servers kommt nie in Dateien oder Zusammenfassungen.
_STATUS_HINT = {
    401: "Zugang abgelehnt",
    402: "Guthaben aufgebraucht",
    403: "kein Recht auf das Produkt",
    404: "Adresse oder Modell nicht gefunden",
}


@dataclass
class ChatClient:
    """Ein Client pro Endpunkt. transport ersetzt in Tests den Server.

    Pfade hängen an base_url: POST <base_url>/chat/completions, GET <base_url>/models.
    """

    endpoint: Endpoint
    transport: httpx.BaseTransport | None = None
    retries: int = 3
    retry_wait: float = 5.0  # Sekunden, verdoppelt pro Versuch
    _client: httpx.Client | None = field(default=None, init=False, repr=False)
    _structured: str | None = field(default=None, init=False)

    def _http(self) -> httpx.Client:
        if self._client is None:
            headers = {"Content-Type": "application/json"}
            if key := self.endpoint.api_key():
                headers["Authorization"] = f"Bearer {key}"
            self._client = httpx.Client(
                base_url=self.endpoint.resolved_url(),
                headers=headers,
                timeout=self.endpoint.timeout_seconds,
                transport=self.transport,
            )
            self._structured = self.endpoint.structured_output
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def _unreachable(self) -> str:
        return _UNREACHABLE.format(name=self.endpoint.name, url=self.endpoint.base_url)

    def _log_response(self, res: httpx.Response) -> None:
        """Ausschnitt der Serverantwort nur ins Log, ohne Werte aus der Umgebung."""
        log_detail(
            f"{self.endpoint.name}: HTTP {res.status_code}, Antwort des Servers: "
            + redact(res.text[:300], [self.endpoint])
        )

    def list_models(self) -> list[str]:
        try:
            res = self._http().get("/models")
        except httpx.ConnectError as e:
            raise SystemExit(self._unreachable()) from e
        res.raise_for_status()
        return [m.get("id") for m in res.json().get("data", [])]

    def _post(self, body: dict) -> httpx.Response:
        """POST mit neuen Versuchen bei Last oder Ausfall. Technische Fehler brechen ab."""
        wait = self.retry_wait
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            try:
                res = self._http().post("/chat/completions", json=body)
            except httpx.ConnectError as e:
                raise EndpointError(self._unreachable()) from e
            except httpx.TimeoutException as e:
                if last:
                    raise EndpointError(f"{self.endpoint.name}: keine Antwort (Zeitlimit)") from e
                time.sleep(wait)
                wait *= 2
                continue
            except (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError) as e:
                # Verbindung während der Anfrage getrennt (Messlauf 12.12.2026: Abbruch nach
                # 14 Geschäften): wie ein Zeitlimit, ein späterer Versuch kann gelingen.
                if last:
                    raise EndpointError(
                        f"{self.endpoint.name}: Verbindung getrennt ({type(e).__name__})"
                    ) from e
                time.sleep(wait)
                wait *= 2
                continue
            if res.status_code in _FATAL_STATUS:
                self._log_response(res)
                raise EndpointError(
                    f"{self.endpoint.name} antwortet mit HTTP {res.status_code} "
                    f"({_STATUS_HINT[res.status_code]})"
                )
            if res.status_code in _RETRY_STATUS and not last:
                after = res.headers.get("retry-after", "")
                time.sleep(min(float(after), 120.0) if after.isdigit() else wait)
                wait *= 2
                continue
            if res.status_code in _RETRY_STATUS:
                self._log_response(res)
                raise EndpointError(
                    f"{self.endpoint.name} antwortet nach {self.retries + 1} Versuchen mit "
                    f"HTTP {res.status_code}"
                )
            return res
        raise AssertionError("unreachable")

    def _format(self, mode: str | None, schema: dict, schema_name: str) -> dict | None:
        if mode == "json_schema":
            return {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            }
        if mode == "json_object":
            return {"type": "json_object"}
        return None

    def _post_structured(
        self, body: dict, schema: dict, schema_name: str, looser: bool = False
    ) -> tuple[httpx.Response, str]:
        """POST mit der strukturierten Ausgabe des Endpunkts. Ergebnis: Antwort und Stufe.

        Lehnt der Server sie mit 400 ab, folgt ein Versuch mit json_object, dann einer ohne
        (das Prompt verlangt JSON ohnehin, und die Antwort wird geprüft). Die erste Stufe,
        die der Server annimmt, gilt für alle weiteren Aufrufe dieses Clients.
        looser: nur dieser Aufruf eine Stufe lockerer (neuer Versuch nach abgeschnittener
        Antwort), ohne die Stufe des Clients zu ändern.
        """
        start = STRUCTURED_MODES.index(self._structured or "none")
        if looser:
            start = min(start + 1, len(STRUCTURED_MODES) - 1)
        first: tuple[httpx.Response, str] | None = None
        for mode in STRUCTURED_MODES[start:]:
            fmt = self._format(mode, schema, schema_name)
            request = {**body, "response_format": fmt} if fmt else dict(body)
            res = self._post(request)
            if res.status_code != 400 or fmt is None:
                if res.status_code < 400 and not looser:
                    self._structured = mode
                return (res, mode) if res.status_code < 400 or first is None else first
            first = first or (res, mode)
        return first  # type: ignore[return-value]

    def complete_json(
        self,
        model: Model,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
        validate: Callable[[dict], None],
        attempts: int = 2,
    ) -> tuple[dict, Usage]:
        """Fragt das Modell und gibt geprüftes JSON zurück.

        Bei ungültiger Antwort wird einmal nachgefragt, mit dem Fehler als Hinweis.
        Lehnt der Server strukturierte Ausgabe ab, geht es mit json_object oder ohne weiter.
        Brach die Antwort bei max_tokens ab (finish_reason «length», meist eine
        Wiederholungsschleife), geht sie nicht zurück an das Modell: Der neue Versuch beginnt
        mit dem ursprünglichen Auftrag und einem Hinweis, eine Stufe lockerer in der
        strukturierten Ausgabe (json_schema -> json_object). Jeder Versuch zählt zum Verbrauch.
        """
        original = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        messages = original
        usage = Usage()
        last_error = ""
        looser = False
        self._http()
        for _ in range(attempts):
            body = {
                "model": model.model,
                "messages": messages,
                "temperature": model.temperature,
                "max_tokens": model.max_tokens,
                "stream": False,
            }
            if model.extra_body:
                body.update(model.extra_body)
            started = time.monotonic()
            res, mode = self._post_structured(body, schema, schema_name, looser)
            if res.status_code >= 400:
                # Anfrage für dieses Geschäft abgelehnt (z. B. zu lang): kein Abbruch des Laufs
                self._log_response(res)
                usage.add(self._usage(res, model, messages, started, mode=mode))
                raise ModelError(
                    f"{self.endpoint.name}: Anfrage abgelehnt (HTTP {res.status_code})", usage
                )
            try:
                data = res.json()
            except ValueError as e:
                self._log_response(res)
                usage.add(self._usage(res, model, messages, started, mode=mode))
                raise ModelError(f"{self.endpoint.name}: Antwort ist kein JSON", usage) from e
            call = self._usage(res, model, messages, started, data, mode)
            usage.add(call)
            choice = (data.get("choices") or [{}])[0] or {}
            finish = choice.get("finish_reason")
            message = choice.get("message") or {}
            # Denkende Modelle (z. B. Qwen 3.6 in LM Studio) legen die Antwort bei erzwungenem
            # JSON-Schema teils ins Feld reasoning_content und lassen content leer.
            content = message.get("content") or message.get("reasoning_content")
            try:
                parsed = parse_json(content or "")
                validate(parsed)
                if finish == "length":
                    log_detail(f"{model.key}: finish_reason length, JSON trotzdem vollständig")
                return parsed, usage
            except (ValueError, KeyError, TypeError) as e:
                last_error = str(e)
                tail = redact((content or "")[-160:], [self.endpoint])
                log_detail(
                    f"{model.key}: ungültige Antwort ({last_error}), finish_reason {finish}, "
                    f"{call.output_tokens} Ausgabe-Tokens, Stufe {mode}, Ende: {tail!r}"
                )
                if finish == "length":
                    last_error = (
                        f"Antwort bei max_tokens {model.max_tokens} abgeschnitten "
                        f"(finish_reason length, Stufe {mode}): {last_error}"
                    )
                    looser = True
                    messages = [
                        original[0],
                        {
                            "role": "user",
                            "content": f"{user}\n\nEine frühere Antwort brach nach "
                            f"{model.max_tokens} Tokens ab, ohne fertiges JSON. Antworte knapp, "
                            "nur mit JSON nach dem verlangten Schema, ohne Wiederholungen.",
                        },
                    ]
                    continue
                messages = [
                    *messages,
                    {"role": "assistant", "content": content or ""},
                    {
                        "role": "user",
                        "content": f"Die Antwort ist ungültig: {last_error}. "
                        "Antworte nur mit JSON nach dem verlangten Schema.",
                    },
                ]
        raise ModelError(f"{model.key}: keine gültige Antwort ({last_error})", usage)

    def _usage(
        self,
        res: httpx.Response,
        model: Model,
        messages: list[dict],
        started: float,
        data: dict | None = None,
        mode: str | None = None,
    ) -> Usage:
        """Tokens aus der Antwort, auch bei einer Fehlerantwort. Nennt der Server bei einem
        kostenpflichtigen Modell keine, gilt die Schätzung (estimate_usage)."""
        seconds = time.monotonic() - started
        if data is None:
            try:
                data = res.json()
            except ValueError:
                data = {}
        inp, out = read_usage(data if isinstance(data, dict) else {})
        if inp == 0 and out == 0 and model.price is not None:
            return estimate_usage(model, _chars(messages), seconds)
        return Usage(
            input_tokens=inp,
            output_tokens=out,
            seconds=seconds,
            calls=1,
            structured=(mode or self._structured) if res.status_code < 400 else None,
        )


def _retry_prompt(user: str, error: str) -> str:
    return (
        f"{user}\n\nEine frühere Antwort war ungültig: {error}. "
        "Antworte nur mit JSON nach dem verlangten Schema."
    )


_CLAUDE_ACCESS = (
    "Kein Zugang zur Claude-Schnittstelle. Einmal `ant auth login` ausführen oder "
    "ANTHROPIC_API_KEY in .env eintragen, siehe docs/texte-lokal.md."
)


@dataclass
class ClaudeClient:
    """Claude über das offizielle SDK. Gleiche Methoden wie ChatClient.

    Den Zugang findet das SDK selbst: ANTHROPIC_API_KEY oder die Anmeldung mit
    `ant auth login`. sdk ersetzt in Tests die Schnittstelle.
    """

    endpoint: Endpoint
    sdk: Any = None

    def _sdk(self) -> Any:
        if self.sdk is None:
            import anthropic  # erst hier: das SDK braucht beim Laden rund eine Sekunde

            options: dict[str, Any] = {"timeout": self.endpoint.timeout_seconds, "max_retries": 3}
            if url := self.endpoint.resolved_url():
                options["base_url"] = url
            if self.endpoint.api_key_env:
                options["api_key"] = self.endpoint.api_key()
            try:
                self.sdk = anthropic.Anthropic(**options)
            except anthropic.AnthropicError as e:
                raise SystemExit(_CLAUDE_ACCESS) from e
        return self.sdk

    def close(self) -> None:
        if self.sdk is not None and hasattr(self.sdk, "close"):
            self.sdk.close()

    def list_models(self) -> list[str]:
        import anthropic

        try:
            return [m.id for m in self._sdk().models.list()]
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise SystemExit(_CLAUDE_ACCESS) from e

    def _create(self, model: Model, request: dict, usage: Usage) -> Any:
        """Ein Aufruf. Scheitert er ohne Antwort, zählt die Schätzung (estimate_usage) zum
        Verbrauch; die Meldung des Servers geht nur ins Log."""
        import anthropic

        started = time.monotonic()
        try:
            return self._sdk().messages.create(**request)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise SystemExit(_CLAUDE_ACCESS) from e
        except anthropic.APIError as e:
            seconds = time.monotonic() - started
            chars = len(str(request.get("system") or "")) + _chars(request["messages"])
            usage.add(
                estimate_usage(model, chars, seconds)
                if model.price is not None
                else Usage(seconds=seconds, calls=1)
            )
            status = getattr(e, "status_code", None)
            log_detail(f"{model.key}: Fehler der Claude-Schnittstelle: {str(e.message)[:300]}")
            if isinstance(e, anthropic.BadRequestError):
                if "credit balance" in str(e.message).lower():
                    raise SystemExit(
                        "Guthaben in der Claude Console aufgebraucht: unter Billing aufladen."
                    ) from e
                raise ModelError(f"{model.key}: Anfrage abgelehnt (HTTP 400)", usage) from e
            if isinstance(e, anthropic.APIConnectionError):
                raise ModelError(
                    f"{model.key}: Claude-Schnittstelle nicht erreichbar", usage
                ) from e
            raise ModelError(f"{model.key}: Fehler HTTP {status}", usage) from e

    def complete_json(
        self,
        model: Model,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
        validate: Callable[[dict], None],
        attempts: int = 2,
    ) -> tuple[dict, Usage]:
        """Fragt Claude mit festem JSON-Schema und gibt geprüftes JSON zurück.

        Keine Temperatur: Die neueren Modelle lehnen Stichprobenparameter ab. Bei
        ungültiger Antwort folgt ein neuer Aufruf mit dem Fehler als Hinweis, ohne die
        alte Antwort zurückzuspielen.
        """
        usage = Usage()
        last_error = ""
        prompt = user
        for _ in range(attempts):
            output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
            if model.effort:
                output_config["effort"] = model.effort
            request: dict[str, Any] = {
                "model": model.model,
                "max_tokens": model.max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
                "output_config": output_config,
            }
            if model.extra_body:
                request["extra_body"] = model.extra_body
            started = time.monotonic()
            res = self._create(model, request, usage)
            u = res.usage
            usage.add(
                Usage(
                    input_tokens=int(u.input_tokens or 0)
                    + int(getattr(u, "cache_read_input_tokens", 0) or 0)
                    + int(getattr(u, "cache_creation_input_tokens", 0) or 0),
                    output_tokens=int(u.output_tokens or 0),
                    seconds=time.monotonic() - started,
                    calls=1,
                )
            )
            if res.stop_reason == "refusal":
                raise ModelError(f"{model.key}: Claude hat die Anfrage abgelehnt (refusal)", usage)
            if res.stop_reason == "max_tokens":
                raise ModelError(
                    f"{model.key}: Antwort abgeschnitten, max_tokens ({model.max_tokens}) "
                    "in config/texts.yaml erhöhen",
                    usage,
                )
            text = "".join(b.text for b in res.content if getattr(b, "type", "") == "text")
            try:
                parsed = parse_json(text)
                validate(parsed)
                return parsed, usage
            except (ValueError, KeyError, TypeError) as e:
                last_error = str(e)
                prompt = _retry_prompt(user, last_error)
        raise ModelError(f"{model.key}: keine gültige Antwort ({last_error})", usage)


class LlmClient(Protocol):
    def list_models(self) -> list[str]: ...

    def complete_json(
        self,
        model: Model,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
        validate: Callable[[dict], None],
        attempts: int = 2,
    ) -> tuple[dict, Usage]: ...

    def close(self) -> None: ...


@dataclass
class FileClient:
    """Antworten aus Dateien statt von einem Server (Ablauf «chat», Entscheid für den MVP).

    Jeder Auftrag landet als <folder>/pending/<key>.md mit Systemprompt, Eingabe und Schema.
    Die Antwort gehört als JSON nach <folder>/answers/<key>.json. key ist ein Hash aus
    Modell, Auftrag und Eingabe: Eine Antwort gilt nur für genau diesen Prompt. Danach
    laufen dieselben Prüfungen wie bei einem Server.
    """

    endpoint: Endpoint
    root: Path = ROOT

    def folder(self) -> Path:
        if not self.endpoint.folder:
            raise RuntimeError(f"Endpunkt {self.endpoint.name}: «folder» fehlt")
        return self.root / self.endpoint.folder

    def close(self) -> None:
        pass

    def list_models(self) -> list[str]:
        return []

    @staticmethod
    def key(model: Model, schema_name: str, system: str, user: str) -> str:
        raw = json.dumps([model.model, schema_name, system, user], ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def complete_json(
        self,
        model: Model,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
        validate: Callable[[dict], None],
        attempts: int = 2,
    ) -> tuple[dict, Usage]:
        key = self.key(model, schema_name, system, user)
        answer = self.folder() / "answers" / f"{key}.json"
        pending = self.folder() / "pending" / f"{key}.md"
        if not answer.exists():
            pending.parent.mkdir(parents=True, exist_ok=True)
            pending.write_text(
                f"# Auftrag {schema_name}\n\nAntwort als JSON nach answers/{key}.json\n\n"
                f"## System\n\n{system}\n\n## Eingabe\n\n{user}\n\n"
                f"## Schema\n\n```json\n{json.dumps(schema, ensure_ascii=False, indent=2)}\n```\n",
                encoding="utf-8",
            )
            raise AnswerPending([pending])
        try:
            parsed = parse_json(answer.read_text(encoding="utf-8"))
            validate(parsed)
        except (ValueError, KeyError, TypeError) as e:
            raise ModelError(f"{model.key}: Antwort {key} ungültig ({e})") from e
        pending.unlink(missing_ok=True)
        return parsed, Usage(calls=1)


def make_client(endpoint: Endpoint) -> LlmClient:
    """Client passend zum Endpunkt."""
    if endpoint.kind == "anthropic":
        return ClaudeClient(endpoint)
    if endpoint.kind == "files":
        return FileClient(endpoint)
    return ChatClient(endpoint)
