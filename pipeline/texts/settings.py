"""Einstellungen für die KI-Texte: config/texts.yaml und die Prompts in config/prompts/."""

import hashlib
import os
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml

from ..paths import CONFIG

PROMPTS = CONFIG / "prompts"
PROMPT_FILES = ("facts", "write", "check", "check_translation", "correct", "translate", "confirm")
TEXT_KINDS = ("teaser", "summary", "summaryEasy")


class SetupError(RuntimeError):
    """Einrichtung fehlt (z. B. Umgebungsvariable). Eigene Meldung ohne Werte aus der
    Umgebung, darf in die Zusammenfassung."""


# Art einer Abweichung in fr und it (seit 0.13.0, Messlauf 3 vom 12.12.2026: Kimi meldete in
# fr und it vor allem Wortwahl). Welche Arten sperren, steht in ai_check.blocking_kinds; die
# übrigen sind Hinweise (checks.ai.notes, warn). "none" nur bei verdict "ok".
TRANSLATION_KINDS = (
    "number",
    "date",
    "actor",
    "proposal",
    "negation",
    "direction",
    "addition",
    "subject",
    "omission",
    "wording",
)


@dataclass(frozen=True)
class ReasonRules:
    """Auswertung der Begründung der KI-Prüfung (ai_check.reason, seit 0.20.4, docs/texte.md
    «Begründung der KI-Prüfung»). word: Wort (regulärer Ausdruck); ignore_at_end: Zeichen, die
    am Ende nicht zählen; sentence_break: Satzgrenze (regulärer Ausdruck); quotes: Paare aus
    öffnendem und schliessendem Zitatzeichen; ok_phrases und ok_prefixes: Wendungen als Folge
    ganzer Wörter in Kleinbuchstaben; markers: reguläre Ausdrücke ohne Gross-/Kleinschreibung.
    Ohne word oder ohne ok_phrases gilt Regel 1 nicht, ohne markers Regel 2 nicht."""

    word: re.Pattern | None = None
    ignore_at_end: str = ""
    sentence_break: re.Pattern | None = None
    quotes: tuple[tuple[str, str], ...] = ()
    ok_phrases: tuple[tuple[str, ...], ...] = ()
    ok_prefixes: tuple[tuple[str, ...], ...] = ()
    dismissed_detail: str = ""
    markers: tuple[re.Pattern, ...] = ()
    unclear_detail: str = ""


@dataclass(frozen=True)
class Endpoint:
    name: str
    base_url: str
    timeout_seconds: float
    structured_output: str
    api_key_env: str | None = None
    context_length: int = 16384
    # openai: OpenAI-kompatibel über httpx; anthropic: Claude über das SDK;
    # files: Antworten als Dateien (Ablauf «chat»)
    kind: str = "openai"
    folder: str | None = None  # nur files: Ordner für Aufträge und Antworten
    max_output_tokens: int | None = None  # Obergrenze des Servers für max_tokens
    # Kostenpflichtig: Jedes Modell braucht einen Preis (Kostendeckel, generated.usage.chf).
    paid: bool = False

    def resolved_url(self) -> str:
        """base_url mit ${VAR} aus der Umgebung."""
        if not self.base_url:
            return ""
        url = os.path.expandvars(self.base_url)
        if "${" in url or "$" in url.split("//", 1)[-1]:
            missing = ", ".join(re.findall(r"\$\{?(\w+)\}?", self.base_url))
            raise SetupError(
                f"Endpunkt {self.name}: Umgebungsvariable fehlt ({missing}). "
                "Lokal in .env eintragen und mit `uv run --env-file .env …` starten."
            )
        return url.rstrip("/")

    def api_key(self) -> str | None:
        if not self.api_key_env:
            return None
        key = os.environ.get(self.api_key_env)
        if not key:
            raise SetupError(
                f"Endpunkt {self.name}: {self.api_key_env} fehlt. Lokal in .env eintragen, "
                "in CI als GitHub-Secret. Nie in Code, Logs oder Commits."
            )
        return key


@dataclass(frozen=True)
class Price:
    """Preis in CHF pro Million Tokens (Eingabe, Ausgabe), aus config/texts.yaml."""

    input: float
    output: float

    def chf(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input + output_tokens * self.output) / 1_000_000


@dataclass(frozen=True)
class Model:
    key: str
    endpoint: Endpoint
    model: str
    family: str
    temperature: float
    max_tokens: int
    download: str | None = None
    revision: str | None = None
    extra_body: dict | None = None
    effort: str | None = None  # nur Claude: Denktiefe (low, medium, high)
    price: Price | None = None  # CHF pro Mio. Tokens; ohne Preis kostet ein Lauf nichts

    def cost_chf(self, input_tokens: int, output_tokens: int) -> float:
        return self.price.chf(input_tokens, output_tokens) if self.price else 0.0

    def describe(self) -> dict:
        """Angaben zum Modell für die erzeugte Datei (ohne Schlüssel)."""
        out = {
            "key": self.key,
            "model": self.model,
            "family": self.family,
            "endpoint": self.endpoint.name,
        }
        if self.download:
            out["file"] = self.download
        if self.revision:
            out["revision"] = self.revision
        if self.effort:
            out["effort"] = self.effort
        return out


@dataclass(frozen=True)
class TextSettings:
    raw: dict[str, Any]
    prompts: dict[str, str]

    @property
    def version(self) -> str:
        return str(self.raw["version"])

    @property
    def prompt_version(self) -> str:
        return str(self.raw["prompt_version"])

    @property
    def regenerate_on_prompt_change(self) -> bool:
        """Ob ein Text mit älterer Prompt-Version im Lauf neu geschrieben wird (fehlt: ja)."""
        return bool((self.raw.get("regenerate") or {}).get("on_prompt_change", True))

    @cached_property
    def prompt_hash(self) -> str:
        h = hashlib.sha256()
        for name in PROMPT_FILES:
            h.update(name.encode())
            h.update(self.prompts[name].encode())
        return h.hexdigest()[:12]

    @property
    def languages(self) -> list[str]:
        return list(self.raw["languages"])

    @property
    def source_fields(self) -> dict[str, str]:
        return dict(self.raw["source"]["fields"])

    def limit(self, kind: str, name: str, default: Any = None) -> Any:
        return self.raw["limits"][kind].get(name, default)

    def level(self, check: str) -> str:
        return self.raw["checks"]["levels"].get(check, "fail")

    def endpoint(self, name: str) -> Endpoint:
        e = self.raw["endpoints"][name]
        kind = e.get("kind", "openai")
        if kind not in ("openai", "anthropic", "files"):
            raise ValueError(f"Endpunkt {name}: unbekannte Art «{kind}» (openai, anthropic, files)")
        return Endpoint(
            name=name,
            base_url=e.get("base_url") or "",
            timeout_seconds=float(e.get("timeout_seconds", 600)),
            structured_output=e.get("structured_output", "json_schema"),
            api_key_env=e.get("api_key_env"),
            context_length=int(e.get("context_length", 16384)),
            kind=kind,
            folder=e.get("folder"),
            max_output_tokens=int(e["max_output_tokens"]) if e.get("max_output_tokens") else None,
            paid=bool(e.get("paid", False)),
        )

    def model(self, key: str) -> Model:
        models = self.raw["models"]
        if key not in models:
            raise SystemExit(
                f"Modell «{key}» fehlt in config/texts.yaml. Bekannt: {sorted(models)}"
            )
        m = models[key]
        endpoint = self.endpoint(m["endpoint"])
        price = m.get("price_chf_per_mtok")
        model = Model(
            key=key,
            endpoint=endpoint,
            model=m["model"],
            family=m["family"],
            temperature=float(m.get("temperature", 0.2)),
            max_tokens=int(m.get("max_tokens", 4096)),
            download=m.get("download"),
            revision=m.get("revision"),
            extra_body=m.get("extra_body"),
            effort=m.get("effort"),
            price=Price(float(price["input"]), float(price["output"])) if price else None,
        )
        if endpoint.max_output_tokens and model.max_tokens > endpoint.max_output_tokens:
            raise SystemExit(
                f"Modell {key}: max_tokens {model.max_tokens} über der Grenze von "
                f"{endpoint.name} ({endpoint.max_output_tokens}), config/texts.yaml anpassen."
            )
        if endpoint.paid and model.price is None:
            raise SystemExit(
                f"Modell {key}: Preis fehlt (price_chf_per_mtok in config/texts.yaml). "
                "Ohne Preis greift der Kostendeckel nicht."
            )
        return model

    def default(self, name: str) -> Any:
        return self.raw["defaults"][name]

    @property
    def max_chf_per_run(self) -> float | None:
        """Kostendeckel pro Lauf in CHF (budget.max_chf_per_run), None = ohne Deckel."""
        value = (self.raw.get("budget") or {}).get("max_chf_per_run")
        return float(value) if value is not None else None

    @property
    def min_reserve_share(self) -> float:
        """Mindestreserve für das nächste Geschäft als Anteil am Deckel
        (budget.min_reserve_share)."""
        return float((self.raw.get("budget") or {}).get("min_reserve_share") or 0.0)

    @property
    def max_minutes_per_run(self) -> float | None:
        """Zeitdeckel pro Lauf im Workflow in Minuten (budget.max_minutes_per_run), None = ohne.
        Der Workflow rechnet daraus die Frist (`run --deadline`), der Code liest ihn sonst nicht."""
        value = (self.raw.get("budget") or {}).get("max_minutes_per_run")
        if value is None:
            return None
        if float(value) <= 0:
            raise SystemExit("budget.max_minutes_per_run muss grösser als 0 sein (oder fehlen)")
        return float(value)

    def new_budget(self, deadline: float | None = None):
        """Kostendeckel für einen Lauf mit den Werten aus config/texts.yaml, mit Frist
        (Unix-Sekunden) auch Zeitdeckel."""
        from .budget import Budget  # budget importiert settings

        return Budget(self.max_chf_per_run, self.min_reserve_share, deadline=deadline)

    def pattern(self, type_key: str | None, lang: str) -> str:
        patterns = self.raw["type_patterns"]
        return (patterns.get(type_key or "") or patterns["default"])[lang]

    def banned_terms(self, lang: str) -> list[dict]:
        return list(self.raw["terms"]["banned"].get(lang, []))

    def caution_terms(self, lang: str) -> list[str]:
        return list(self.raw["terms"]["caution"].get(lang, []))

    def loaded_terms(self, lang: str) -> list[dict]:
        return list(self.raw["terms"]["loaded"].get(lang, []))

    def allowed_phrases(self, lang: str) -> list[str]:
        return list((self.raw["terms"].get("allowed") or {}).get(lang, []))

    @cached_property
    def language_words(self) -> dict[str, frozenset[str]]:
        """Wörter der Spracherkennung pro Sprache (wrong_language.words, in Kleinbuchstaben),
        ohne Wörter unter wrong_language.ignore und ohne Wörter, die in mehr als einer Liste
        stehen: Ein Wort mehrerer Sprachen ist kein Hinweis auf eine davon."""
        lists = {
            str(lang): {str(w).lower() for w in words or []}
            for lang, words in (self._language_config["words"] or {}).items()
        }
        ignore = {str(w).lower() for w in self._language_config.get("ignore") or []}
        out = {}
        for lang, words in lists.items():
            others = set().union(*(v for k, v in lists.items() if k != lang))
            out[lang] = frozenset(words - ignore - others)
        return out

    @property
    def language_min_lead(self) -> int:
        """Vorsprung in Treffern, ab dem eine Sprache erkannt ist (wrong_language.min_lead)."""
        value = int(self._language_config["min_lead"])
        if value < 1:
            raise SystemExit("wrong_language.min_lead muss mindestens 1 sein")
        return value

    @property
    def _language_config(self) -> dict:
        cfg = self.raw.get("wrong_language") or {}
        if "words" not in cfg or "min_lead" not in cfg:
            raise SystemExit(
                "wrong_language.words und wrong_language.min_lead fehlen in texts.yaml"
            )
        return cfg

    def abbreviations(self, lang: str) -> list[str]:
        """Abkürzungen, nach denen eine Belegmarke kein Satzende ist (markers.py)."""
        markers = self.raw.get("markers") or {}
        return list((markers.get("abbreviations") or {}).get(lang, []))

    @property
    def correction_rounds(self) -> int:
        """Korrekturaufträge pro Geschäft (correction), 0 = keine Korrektur. Höchstens 1:
        Eine zweite Korrektur ist nicht vorgesehen (Entscheid 11.12.2026, docs/texte.md)."""
        c = self.raw.get("correction") or {}
        return min(int(c.get("max_rounds") or 0), 1) if c.get("enabled") else 0

    @property
    def ai_correction_rounds(self) -> int:
        """Korrekturen pro Geschäft für Befunde der KI-Prüfung
        (correction.ai_rounds), 0 = keine. Höchstens 1, wie bei den Regelbefunden."""
        c = self.raw.get("correction") or {}
        return min(int(c.get("ai_rounds") or 0), 1) if c.get("enabled") else 0

    @property
    def rewrite_rounds(self) -> int:
        """Neuschreiben gesperrter Textarten nach der KI-Korrektur (correction.rewrite, seit
        0.16.0), 0 = keines. Höchstens 1 pro Geschäft (Entscheid 15.12.2026, docs/texte.md)."""
        c = self.raw.get("correction") or {}
        return min(int(c.get("rewrite") or 0), 1) if c.get("enabled") else 0

    @property
    def check_confirm(self) -> bool:
        """Zweite Meinung zu jedem Befund der KI-Prüfung (ai_check.confirm)."""
        return bool((self.raw.get("ai_check") or {}).get("confirm"))

    @property
    def check_max_confirm(self) -> int | None:
        """Höchstzahl der Aufrufe für die zweite Meinung pro Geschäft und Prüfung
        (ai_check.max_confirm), None = ohne Grenze. Weitere Befunde bleiben und sperren."""
        value = (self.raw.get("ai_check") or {}).get("max_confirm")
        return None if value is None else max(int(value), 0)

    @property
    def check_min_evidence_words(self) -> int:
        """Mindestzahl Wörter der Stelle, mit der die zweite Meinung einen Befund verwirft
        (ai_check.min_evidence_words, Standard 1)."""
        return max(int((self.raw.get("ai_check") or {}).get("min_evidence_words", 1)), 1)

    @property
    def base_language(self) -> str:
        """Ausgangssprache: Die Texte entstehen auf Deutsch, die übrigen sind Übersetzungen."""
        return self.languages[0]

    def evaluation_set(self, name: str) -> list[dict]:
        """Feste Liste von Geschäften für Messläufe (evaluation_sets.<name>.businesses)."""
        sets = self.raw.get("evaluation_sets") or {}
        if name not in sets:
            raise SystemExit(
                f"Prüfsatz «{name}» fehlt in config/texts.yaml. Bekannt: {sorted(sets)}"
            )
        return [dict(x) for x in sets[name]["businesses"]]

    @property
    def check_blocking_kinds(self) -> frozenset[str]:
        """Arten von Befunden in fr und it, die sperren (ai_check.blocking_kinds). Ohne
        Eintrag sperren alle Arten, wie vor 0.13.0."""
        raw = (self.raw.get("ai_check") or {}).get("blocking_kinds")
        if raw is None:
            return frozenset(TRANSLATION_KINDS)
        unknown = sorted(set(raw) - set(TRANSLATION_KINDS))
        if unknown:
            raise SystemExit(f"ai_check.blocking_kinds: unbekannte Art {', '.join(unknown)}")
        return frozenset(raw)

    @property
    def check_blocking_languages(self) -> frozenset[str]:
        """Sprachen, in denen ein Befund der KI-Prüfung sperrt (ai_check.blocking_languages).
        In den übrigen ist jeder Befund ein Hinweis (checks.ai.notes, warn). Ohne Eintrag
        sperren alle Sprachen, wie vor 0.14.0."""
        raw = (self.raw.get("ai_check") or {}).get("blocking_languages")
        if raw is None:
            return frozenset(self.languages)
        unknown = sorted(set(raw) - set(self.languages))
        if unknown:
            raise SystemExit(
                f"ai_check.blocking_languages: unbekannte Sprache {', '.join(unknown)}"
            )
        return frozenset(raw)

    @property
    def release_per_kind(self) -> bool:
        """Freigabe pro Textart (release.per_kind, seit 0.15.0): Sperren die Befunde fail nur
        Zusammenfassung oder einfache Sprache, erscheinen die übrigen Textarten. Ohne Eintrag
        nur ganz oder gar nicht, wie vor 0.15.0."""
        return bool((self.raw.get("release") or {}).get("per_kind", False))

    @property
    def hard_checks(self) -> frozenset[str]:
        """Harte Regeln (review.hard_checks, seit 0.17.0): Ein Befund fail dieser Prüfungen
        sperrt auch nach einer Freigabe von Hand, ausser die Freigabe übersteuert seine Regel
        in dieser Sprache ausdrücklich (overrides, seit 0.19.0; nie die Regeln unter
        review.not_overridable und nie person_name bei einem vollen Namen). Ohne Eintrag ist
        jede Regel hart: Eine Freigabe hebt einen Befund dann nur mit Übersteuern auf."""
        raw = (self.raw.get("review") or {}).get("hard_checks")
        return frozenset(str(x) for x in raw) if raw is not None else frozenset({"*"})

    def is_hard(self, check: str) -> bool:
        hard = self.hard_checks
        return "*" in hard or check in hard

    @property
    def not_overridable(self) -> tuple[str, ...]:
        """Harte Regeln, die sich nie von Hand übersteuern lassen (review.not_overridable, seit
        0.19.0), in der Folge der Konfiguration. Ohne Eintrag nur missing_text: Ohne Satz gibt
        es nichts freizugeben."""
        raw = (self.raw.get("review") or {}).get("not_overridable")
        return tuple(str(x) for x in raw) if raw is not None else ("missing_text",)

    def can_override(self, check: str) -> bool:
        """Lässt sich ein Befund dieser Regel von Hand übersteuern? Nur harte Regeln, ausser
        denen unter review.not_overridable."""
        return self.is_hard(check) and check not in self.not_overridable

    @property
    def max_sentence_chars(self) -> int:
        """Höchstlänge eines Satzes aus dem Dashboard (review.max_sentence_chars)."""
        return int((self.raw.get("review") or {}).get("max_sentence_chars") or 1000)

    @property
    def max_new_facts(self) -> int:
        """Höchstzahl neuer Belege pro Geschäft in einem Entwurf aus dem Dashboard
        (review.max_new_facts, seit 0.20.1): Verweise n1 bis n<Zahl>."""
        return int((self.raw.get("review") or {}).get("max_new_facts") or 30)

    def field_label(self, name: str) -> str:
        """Deutsche Bezeichnung eines Quellfelds (source.field_labels), sonst der Feldname."""
        labels = (self.raw.get("source") or {}).get("field_labels") or {}
        return str(labels.get(name, name))

    def review_text(self, section: str, key: str, default: str | None = None) -> str:
        """Deutsche Bezeichnung aus review.<section> (labels, reasons, kind_labels)."""
        value = ((self.raw.get("review") or {}).get(section) or {}).get(key)
        return str(value) if value is not None else (default if default is not None else key)

    @cached_property
    def check_reason(self) -> ReasonRules:
        """ai_check.reason (seit 0.20.4): Wort, Zeichen am Ende, Satzgrenze, Zitatzeichen und
        Wendungen für ein Urteil ok im letzten Satz der Begründung, Zeichen einer
        Selbstkorrektur, die Texte für einen verworfenen Befund und für ai_unclear. Ohne
        Eintrag wirkt nichts davon (wie vor 0.20.4). Ungültige Werte beenden den Lauf."""
        raw = (self.raw.get("ai_check") or {}).get("reason") or {}
        if not raw:
            return ReasonRules()

        def pattern(key: str, flags: int = 0) -> re.Pattern | None:
            value = raw.get(key)
            if value is None:
                return None
            try:
                return re.compile(str(value), flags)
            except re.error as e:
                raise SystemExit(f"ai_check.reason.{key}: «{value}»: {e}") from e

        word = pattern("word")
        phrases_raw = raw.get("ok_phrases") or []
        if phrases_raw and word is None:
            raise SystemExit("ai_check.reason.word fehlt (nötig für ok_phrases)")

        def phrases(key: str) -> tuple[tuple[str, ...], ...]:
            out = []
            for phrase in raw.get(key) or []:
                text = str(phrase).casefold()
                words = tuple(word.findall(text)) if word else ()
                if not words or " ".join(words) != " ".join(text.split()):
                    raise SystemExit(f"ai_check.reason.{key}: «{phrase}» nur Wörter")
                out.append(words)
            return tuple(out)

        quotes = []
        for pair in raw.get("quotes") or []:
            if not isinstance(pair, str) or len(pair) != 2:
                raise SystemExit(f"ai_check.reason.quotes: «{pair}» braucht genau zwei Zeichen")
            quotes.append((pair[0], pair[1]))
        markers = []
        for value in raw.get("unclear_markers") or []:
            try:
                markers.append(re.compile(str(value), re.IGNORECASE))
            except re.error as e:
                raise SystemExit(f"ai_check.reason.unclear_markers: «{value}»: {e}") from e
        unclear = str(raw.get("unclear_detail") or "").strip()
        dismissed = str(raw.get("dismissed_detail") or "").strip()
        if markers and not unclear:
            raise SystemExit("ai_check.reason.unclear_detail fehlt (nötig für unclear_markers)")
        if phrases_raw and not dismissed:
            raise SystemExit("ai_check.reason.dismissed_detail fehlt (nötig für ok_phrases)")
        return ReasonRules(
            word=word,
            ignore_at_end=str(raw.get("ignore_at_end") or ""),
            sentence_break=pattern("sentence_break"),
            quotes=tuple(quotes),
            ok_phrases=phrases("ok_phrases"),
            ok_prefixes=phrases("ok_prefixes"),
            dismissed_detail=dismissed,
            markers=tuple(markers),
            unclear_detail=unclear,
        )

    @property
    def check_follow_up_rounds(self) -> int:
        """Nachfragen bei der KI-Prüfung für fehlende Urteile (ai_check.follow_up_rounds)."""
        return int((self.raw.get("ai_check") or {}).get("follow_up_rounds") or 0)

    @property
    def units(self) -> dict[str, str]:
        return dict(self.raw.get("units") or {})

    @cached_property
    def month_numbers(self) -> dict[str, dict[str, int]]:
        """numbers.months: pro Sprache Monatsname (klein) -> Nummer 1 bis 12, in der Reihenfolge
        der Liste. Jede Liste hat genau 12 Namen."""
        out = {}
        for lang, names in ((self.raw.get("numbers") or {}).get("months") or {}).items():
            names = [str(n).casefold() for n in names or []]
            if len(names) != 12 or len(set(names)) != 12:
                raise SystemExit(f"numbers.months.{lang}: genau 12 verschiedene Monatsnamen")
            out[str(lang)] = {n: i for i, n in enumerate(names, start=1)}
        return out

    @cached_property
    def number_words(self) -> dict[str, dict[str, str]]:
        """numbers.words: pro Sprache Zahlwort (klein) -> Zahl als Ziffern. Ein Wort steht pro
        Sprache bei höchstens einer Zahl."""
        out: dict[str, dict[str, str]] = {}
        for lang, by_number in ((self.raw.get("numbers") or {}).get("words") or {}).items():
            table: dict[str, str] = {}
            for number, words in (by_number or {}).items():
                if not str(number).isdigit():
                    raise SystemExit(f"numbers.words.{lang}: «{number}» ist keine Zahl")
                for w in words or []:
                    w = str(w).casefold()
                    if w in table and table[w] != str(int(number)):
                        raise SystemExit(f"numbers.words.{lang}: «{w}» bei zwei Zahlen")
                    table[w] = str(int(number))
            out[str(lang)] = table
        return out

    @property
    def number_names(self) -> list[str]:
        """numbers.names: Namen mit Ziffern («COVID-19»), deren Ziffern keine Zahl sind."""
        return [str(n) for n in (self.raw.get("numbers") or {}).get("names") or []]


def load_text_settings(
    path: Path = CONFIG / "texts.yaml", prompts_dir: Path = PROMPTS
) -> TextSettings:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    _check_limits(raw.get("limits") or {})
    prompts = {n: (prompts_dir / f"{n}.md").read_text(encoding="utf-8") for n in PROMPT_FILES}
    return TextSettings(raw=raw, prompts=prompts)


def _check_limits(limits: dict) -> None:
    """Die Grenze (limit_*) darf nicht unter dem Zielwert (max_*) liegen, sonst gäbe es den
    Hinweis über dem Zielwert nie und der Auftrag verlangte mehr als die Prüfung erlaubt."""
    for kind, values in limits.items():
        for target, limit in (
            ("max_chars", "limit_chars"),
            ("max_words_per_sentence", "limit_words_per_sentence"),
        ):
            if target in values and limit in values and values[limit] < values[target]:
                raise ValueError(f"limits.{kind}: {limit} ist kleiner als {target}")


def render(template: str, **values: Any) -> str:
    """Ersetzt {{name}} im Prompt. Fehlende Werte sind ein Fehler, nicht leerer Text."""

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"Prompt-Platzhalter ohne Wert: {key}")
        return str(values[key])

    return re.sub(r"\{\{(\w+)\}\}", sub, template)
