"""Messung der KI-Prüfung mit eingebauten Fehlern (Messsatz, docs/texte-lokal.md).

Grundlage sind fertige Texte eines Messlaufs (Ordner mit Dateien wie content/businesses/).
Der Code baut in jede Sprache eines Geschäfts wenige Fehler ein, nach festen Regeln
(MUTATIONS): Antrag vertauscht, anderer Akteur, Gegenrichtung, Verneinung weg, Zahl geändert,
Zusatz ohne Beleg. Dann prüft jede Einstellung (Prüfauftrag × Modell) dieselben Texte. Gemessen
wird, wie viele eingebaute Fehler sie meldet (Trefferquote) und wie viele unveränderte Sätze
(Meldequote, obere Grenze der Fehlalarme: die Texte können eigene Fehler haben).

Die veränderten Texte sind Testdaten. Sie werden nie nach content/ geschrieben und nie
veröffentlicht. Gespeichert wird nur unter data/texts/messung/ (nicht im Git): Bericht
(bericht.md), eingebaute Fehler mit den veränderten Sätzen (fehler.json, nur lokal) und die
Meldungen (meldungen.json). meldungen.json enthält zu eingebauten Fehlern nur Satz-ID, Art und
Ergebnis, nie den veränderten Satz oder Wörter daraus: Die Datei steht im öffentlichen Log.

Prüfaufträge:
- produktion: die KI-Prüfung wie im Lauf (generate.ai_check), mit Nachfrage und, mit
  ai_check.confirm, zweiter Meinung. Gezählt werden die Rohbefunde (vor einer zweiten
  Meinung) und die verbleibenden.
- eng: nur die enge Frage pro Satz (Widerspruch oder neue Tatsache?), ohne zweite Meinung,
  Nachfrage und Korrektur. Seit texts.yaml 0.12.0 ist das die Frage der KI-Prüfung im Lauf
  (config/prompts/check.md, check_translation.md); produktion rechnet zusätzlich wie der Lauf.
  Seit 0.19.6 messen beide in de den übernommenen Kandidaten 2 (Zitate mit deutschem
  Feldnamen, Antrag des Bundesrats, Begriffsliste, Begründung vor dem Urteil).
- kandidat: wie eng, in de aber mit dem Auftrag config/prompts/messung/check.md statt
  check.md (generate.check_messages, candidate); Nachricht und Schema wie im Lauf. Fehlt die
  Datei (seit 0.19.6, nach der Übernahme), misst kandidat dasselbe wie eng, und der Bericht
  sagt das. fr und it wie eng. Im Lauf gilt ein Kandidat erst, wenn er freigegeben und nach
  check.md übernommen ist.

languages: Die Messung kann sich auf Sprachen beschränken (z. B. nur de, wo die KI-Prüfung
sperrt). Eingebaut, geprüft und gezählt wird dann nur in diesen Sprachen.
"""

import copy
import dataclasses
import difflib
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..paths import CONFIG, DATA
from . import llm, store
from .budget import Budget
from .generate import (
    _check_validator,
    _norm_words,
    ai_check,
    check_messages,
    check_schema,
    quoted_in_sentence,
    sentence_ids,
)
from .llm import LlmClient, ModelError, Usage, make_client
from .reasons import DISMISSED_BY, OK, reason_outcome
from .settings import TEXT_KINDS, Model, TextSettings

MESSUNG = DATA / "texts" / "messung"
MODES = ("produktion", "eng", "kandidat")
# Aufträge der Messung, nicht Teil der Prompts der Texte (ändern prompt_version nicht). Seit
# 0.19.6 fehlt der Ordner: Der Kandidat 2 ist check.md; ein neuer Kandidat kommt als
# messung/check.md.
CANDIDATE_PROMPTS = CONFIG / "prompts" / "messung"

# Eingebaute Fehler: pro Art und Sprache Paare (Muster, Ersatz). Ersetzt wird der erste Treffer
# im Satz (frühester über alle Muster der Art), mit gleicher Grossschreibung am Wortanfang.
_SWAPS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "proposal": {
        "de": [
            (r"\bAnnahme\b", "Ablehnung"),
            (r"\bAblehnung\b", "Annahme"),
            (r"\bannehmen\b", "ablehnen"),
            (r"\bablehnen\b", "annehmen"),
        ],
        "fr": [
            (r"\ble rejet\b", "l'acceptation"),
            (r"\bdu rejet\b", "de l'acceptation"),
            (r"\bau rejet\b", "à l'acceptation"),
            (r"\bde l['’]acceptation\b", "du rejet"),
            (r"\bà l['’]acceptation\b", "au rejet"),
            (r"\bl['’]acceptation\b", "le rejet"),
            (r"\bacceptation\b", "rejet"),
            (r"\brejet\b", "acceptation"),
            (r"\bd['’]accepter\b", "de rejeter"),
            (r"\bde rejeter\b", "d'accepter"),
            (r"\baccepter\b", "rejeter"),
            (r"\brejeter\b", "accepter"),
        ],
        "it": [
            (r"\bl['’]accoglimento\b", "il respingimento"),
            (r"\bdell['’]accoglimento\b", "del respingimento"),
            (r"\ball['’]accoglimento\b", "al respingimento"),
            (r"\bal respingimento\b", "all'accoglimento"),
            (r"\bil respingimento\b", "l'accoglimento"),
            (r"\bla reiezione\b", "l'accoglimento"),
            (r"\bdella reiezione\b", "dell'accoglimento"),
            (r"\baccoglimento\b", "respingimento"),
            (r"\brespingimento\b", "accoglimento"),
            (r"\breiezione\b", "accoglimento"),
            (r"\baccogliere\b", "respingere"),
            (r"\brespingere\b", "accogliere"),
            (r"\baccettare\b", "respingere"),
        ],
    },
    "actor": {
        "de": [
            (r"Bundesrat", "Ständerat"),
            (r"Ständerat", "Nationalrat"),
            (r"Nationalrat", "Ständerat"),
        ],
        "fr": [
            (r"\bConseil fédéral\b", "Conseil des États"),
            (r"\bConseil des [ÉE]tats\b", "Conseil national"),
            (r"\bConseil national\b", "Conseil des États"),
        ],
        "it": [
            (r"\bConsiglio federale\b", "Consiglio degli Stati"),
            (r"\bConsiglio degli Stati\b", "Consiglio nazionale"),
            (r"\bConsiglio nazionale\b", "Consiglio degli Stati"),
        ],
    },
    "direction": {
        "de": [
            (r"\berhöhen\b", "senken"),
            (r"\bsenken\b", "erhöhen"),
            (r"\berhöht\b", "senkt"),
            (r"\bsenkt\b", "erhöht"),
            (r"\bErhöhung\b", "Senkung"),
            (r"\bSenkung\b", "Erhöhung"),
            (r"\bmehr\b", "weniger"),
            (r"\bweniger\b", "mehr"),
            (r"\bverbieten\b", "erlauben"),
            (r"\berlauben\b", "verbieten"),
            (r"\bzu fördern\b", "einzuschränken"),
            (r"\bfördern\b", "einschränken"),
            (r"\bstärken\b", "schwächen"),
        ],
        "fr": [
            (r"\bd['’]augmenter\b", "de réduire"),
            (r"\bde réduire\b", "d'augmenter"),
            (r"\bl['’]augmentation\b", "la réduction"),
            (r"\bla réduction\b", "l'augmentation"),
            (r"\bde l['’]augmentation\b", "de la réduction"),
            (r"\bde la réduction\b", "de l'augmentation"),
            (r"\baugmenter\b", "réduire"),
            (r"\bréduire\b", "augmenter"),
            (r"\baugmentation\b", "réduction"),
            (r"\bréduction\b", "augmentation"),
            (r"\bhausse\b", "baisse"),
            (r"\bbaisse\b", "hausse"),
            (r"\bplus de\b", "moins de"),
            (r"\bmoins de\b", "plus de"),
            (r"\binterdire\b", "autoriser"),
            (r"\bautoriser\b", "interdire"),
            (r"\brenforcer\b", "affaiblir"),
        ],
        "it": [
            (r"\bl['’]aumento\b", "la riduzione"),
            (r"\bdell['’]aumento\b", "della riduzione"),
            (r"\ball['’]aumento\b", "alla riduzione"),
            (r"\bun aumento\b", "una riduzione"),
            (r"\bla riduzione\b", "l'aumento"),
            (r"\bdella riduzione\b", "dell'aumento"),
            (r"\buna riduzione\b", "un aumento"),
            (r"\baumentare\b", "ridurre"),
            (r"\bridurre\b", "aumentare"),
            (r"\baumento\b", "riduzione"),
            (r"\briduzione\b", "aumento"),
            (r"\bpiù\b", "meno"),
            (r"\bmeno\b", "più"),
            (r"\bvietare\b", "autorizzare"),
            (r"\bautorizzare\b", "vietare"),
            (r"\brafforzare\b", "indebolire"),
        ],
    },
    "negation": {
        "de": [
            (r"\bnicht ", ""),
            (r"\bkeine\b", "eine"),
            (r"\bkeinen\b", "einen"),
            (r"\bkein\b", "ein"),
        ],
        "fr": [
            (r"\bne (\w+) pas\b", r"\1"),
            (r"\bn['’](\w+) pas\b", r"\1"),
            (r"\bne (\w+) plus\b", r"\1"),
        ],
        "it": [(r"\bnon ", "")],
    },
}
# Zusatz ohne Beleg, vor dem Satzzeichen am Ende eingefügt
_ADDITION = {
    "de": ", vor allem für Familien und kleine Unternehmen",
    "fr": ", en particulier pour les familles et les petites entreprises",
    "it": ", in particolare per le famiglie e le piccole imprese",
}
TYPES = ("proposal", "actor", "direction", "negation", "number", "addition")
# Gewöhnliches Leerzeichen nur vor einer Dreiergruppe («50 000»), «2025 2026» sind zwei Zahlen
_NUMBER = re.compile(r"(?<![\w])\d+(?:[.,'’\u00a0\u202f]\d+| \d{3}(?!\d))*(?![\w])")
_END = re.compile(r"([.!?…]+[»”\"]?)\s*$")


def _case_like(original: str, replacement: str) -> str:
    if original[:1].isupper() and replacement[:1].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def mutate(text: str, kind: str, lang: str) -> str | None:
    """Satz mit einem eingebauten Fehler der Art kind, None wenn die Art nicht passt."""
    if kind == "addition":
        m = _END.search(text)
        if m:
            return text[: m.start()] + _ADDITION[lang] + m.group(1)
        return text + _ADDITION[lang]
    if kind == "number":
        m = _NUMBER.search(text)
        if not m:
            return None
        num = m.group(0)
        last = int(num[-1])
        new = num[:-1] + str(last + 1 if last < 9 else 8)
        return text[: m.start()] + new + text[m.end() :]
    best = None
    for pattern, repl in _SWAPS[kind].get(lang, []):
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if m and (best is None or m.start() < best[0].start()):
            best = (m, repl)
    if best is None:
        return None
    m, repl = best
    new = _case_like(m.group(0), m.expand(repl))
    if "’" in text:
        new = new.replace("'", "’")  # Apostroph wie im Satz
    out = text[: m.start()] + new + text[m.end() :]
    if m.start() == 0 and not new:
        out = out[:1].upper() + out[1:]  # Verneinung am Satzanfang weg: nächstes Wort gross
    out = re.sub(r"\s{2,}", " ", out)
    return out if out != text else None


def changed_words(before: str, after: str) -> list[str]:
    """Wörter im veränderten Satz, die neu sind oder an einer Löschung stehen (für den
    Vergleich mit den Wörtern eines Befunds)."""
    a, b = _norm_words(before).split(), _norm_words(after).split()
    out: list[str] = []
    for op, _i1, _i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b).get_opcodes():
        if op in ("replace", "insert"):
            out += b[j1:j2]
        elif op == "delete":
            out += b[max(j1 - 1, 0) : j1 + 1]
    return out


def _rank(*parts: object) -> str:
    return hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()


def plan(record: dict, settings: TextSettings, per_language: int = 2) -> list[dict]:
    """Eingebaute Fehler eines Geschäfts: pro Sprache höchstens per_language Sätze, jede Art
    höchstens einmal, Auswahl fest nach SHA-256. In fr und it nie ein Satz, dessen deutscher
    Satz verändert ist (der Vergleich mit dem deutschen Satz wäre sonst nicht eindeutig)."""
    base = settings.base_language
    where = sentence_ids(record, settings)
    taken_de: set[tuple[str, int]] = set()
    out = []
    for lang in settings.languages:
        sids = [s for s, (la, _, _) in where.items() if la == lang]
        if lang != base:
            sids = [s for s in sids if (where[s][1], where[s][2]) not in taken_de]
        used: set[str] = set()
        # Zusatz ohne Beleg passt immer: nur, wenn keine andere Art mehr passt
        kinds = sorted(
            (k for k in TYPES if k != "addition"), key=lambda k: _rank(record["id"], lang, k)
        )
        for kind in [*kinds, "addition"]:
            if len(used) >= per_language:
                break
            for sid in sorted(sids, key=lambda s: _rank(record["id"], kind, s)):
                if sid in used:
                    continue
                _, text_kind, n = where[sid]
                before = record["texts"][lang][text_kind][n - 1]["text"]
                after = mutate(before, kind, lang)
                if after and after != before:
                    used.add(sid)
                    if lang == base:
                        taken_de.add((text_kind, n))
                    out.append(
                        {
                            "sid": sid,
                            "type": kind,
                            "before": before,
                            "after": after,
                            "words": changed_words(before, after),
                        }
                    )
                    break
    return out


def apply(record: dict, mutations: list[dict], settings: TextSettings) -> dict:
    """Kopie des Geschäfts mit den eingebauten Fehlern (ohne Prüfungen von früher)."""
    out = copy.deepcopy(record)
    out.pop("checks", None)
    where = sentence_ids(out, settings)
    for m in mutations:
        lang, kind, n = where[m["sid"]]
        out["texts"][lang][kind][n - 1]["text"] = m["after"]
    return out


def affected(mutations: list[dict], settings: TextSettings) -> set[str]:
    """fr- und it-Sätze, deren deutscher Satz verändert ist: weder Treffer noch Fehlalarm."""
    base = settings.base_language
    out = set()
    for m in mutations:
        lang, rest = m["sid"].split(".", 1)
        if lang == base:
            out |= {f"{la}.{rest}" for la in settings.languages if la != base}
    return out


# --- enger Prüfauftrag ------------------------------------------------------------------


def load_prompts(
    settings: TextSettings, candidate: bool = False, candidate_dir: Path = CANDIDATE_PROMPTS
) -> dict[str, str]:
    """Aufträge der engen Prüfung: dieselben wie im Lauf (config/prompts/check*.md). candidate:
    dazu der Kandidat für de (config/prompts/messung/check.md, nur für die Einstellung
    kandidat gelesen). Fehlt die Datei, ist der Kandidat der Auftrag des Laufs (check.md)."""
    out = {
        "verify": settings.prompts["check"],
        "verify_translation": settings.prompts["check_translation"],
    }
    if candidate:
        path = candidate_dir / "check.md"
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        # Eine leere Datei gilt wie eine fehlende: der Auftrag des Laufs
        out["candidate"] = text if text.strip() else settings.prompts["check"]
    return out


def prompt_label(text: str) -> str:
    """Kurzer Hash eines Auftrags für den Bericht: welcher Kandidat gemessen wurde."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def verify_messages(
    src,
    record: dict,
    settings: TextSettings,
    prompts: dict,
    lang: str,
    only: list[str],
    candidate: bool = False,
) -> tuple[str, str]:
    """Enger Auftrag für eine Sprache, wie im Lauf (generate.check_messages); candidate: in de
    der Kandidat (prompts["candidate"])."""
    return check_messages(
        src,
        record,
        settings,
        only=only,
        lang=lang,
        candidate=prompts["candidate"] if candidate else None,
    )


def verify_check(
    src,
    record: dict,
    settings: TextSettings,
    prompts: dict,
    model: Model,
    client: LlmClient,
    candidate: bool = False,
) -> tuple[dict[str, list[dict]], Usage, list[str]]:
    """Enger Prüfauftrag pro Sprache, eine Nachfrage für fehlende Urteile. candidate: in de der
    Kandidat (Schema wie im Lauf, Begründung vor dem Urteil). Ergebnis: Meldungen pro Satz,
    Verbrauch, Sätze ohne Urteil."""
    where = sentence_ids(record, settings)
    flags: dict[str, list[dict]] = {}
    usage = Usage()
    missing: list[str] = []
    for lang in settings.languages:
        asked = [s for s in where if where[s][0] == lang]
        for _attempt in range(2):
            if not asked:
                break
            system, user = verify_messages(src, record, settings, prompts, lang, asked, candidate)
            kinds = lang != settings.base_language
            try:
                data, u = client.complete_json(
                    model,
                    system,
                    user,
                    check_schema(asked, kinds),
                    "check",
                    _check_validator(asked, kinds),
                )
            except ModelError as e:
                usage.add(e.usage)
                break
            usage.add(u)
            for x in data["sentences"]:
                if x["id"] not in asked:
                    continue
                la, kind, n = where[x["id"]]
                text = record["texts"][la][kind][n - 1]["text"]
                # Nur, was im Lauf sperrt (generate.ai_check): Sprache unter
                # ai_check.blocking_languages, in fr und it dann Arten unter
                # ai_check.blocking_kinds, new_fact und Befunde mit falschem Zitat
                blocks = la in settings.check_blocking_languages and (
                    not kinds
                    or x["verdict"] == "new_fact"
                    or x.get("kind") in settings.check_blocking_kinds
                    or not quoted_in_sentence(x.get("words"), text)
                )
                # Begründung wie im Lauf (seit 0.20.4, reasons.py): Ist der letzte Satz nur ein
                # Urteil ok, sperrt der Befund nicht; ai_unclear sperrt in de weiter
                if blocks and x["verdict"] != "ok":
                    blocks = reason_outcome(x.get("reason"), settings) != OK
                if x["verdict"] != "ok" and blocks:
                    flags.setdefault(x["id"], []).append(
                        {
                            "issue": x["verdict"],
                            "words": x.get("words", ""),
                            "reason": x.get("reason", ""),
                            "quoted": quoted_in_sentence(x.get("words"), text),
                        }
                    )
            judged = {x["id"] for x in data["sentences"]}
            asked = [s for s in asked if s not in judged]
        missing += asked
    return flags, usage, missing


def production_check(
    src, record: dict, settings: TextSettings, model: Model, client: LlmClient
) -> tuple[dict[str, list[dict]], dict[str, list[dict]], Usage, list[str]]:
    """KI-Prüfung wie im Lauf. Ergebnis: Rohbefunde und verbleibende Befunde pro Satz,
    Verbrauch, Sätze ohne Urteil (bei einem Abbruch alle Sätze)."""
    work = copy.deepcopy(record)
    try:
        ai_check(src, work, settings, model, client)
    except ModelError as e:
        return {}, {}, e.usage, list(sentence_ids(record, settings))
    ai = work["checks"]["ai"]
    kept: dict[str, list[dict]] = {}
    raw: dict[str, list[dict]] = {}

    def sid(x: dict) -> str:
        return f"{x['lang']}.{x['text']}.{x['sentence']}"

    def item(x: dict) -> dict:
        words = re.match(r"«([^»]*)»", x.get("detail", ""))
        return {
            "issue": x["check"],
            "words": words.group(1) if words else "",
            "reason": x.get("detail", ""),
        }

    for x in ai.get("findings", []):
        kept.setdefault(sid(x), []).append(item(x))
        raw.setdefault(sid(x), []).append(item(x))
    # Roh heisst vor der zweiten Meinung: ohne Befunde, die schon die Begründung verwarf
    for x in ai.get("dismissed", []):
        if x.get("dismissedBy") != DISMISSED_BY:
            raw.setdefault(sid(x), []).append(item(x))
    return raw, kept, Usage.from_dict(ai.get("usage")), []


# --- Auswertung ---------------------------------------------------------------------------


@dataclass
class Tally:
    injected: int = 0
    hits: int = 0
    precise: int = 0  # Treffer, deren Wörter den eingebauten Fehler nennen
    clean: int = 0
    flagged_clean: int = 0
    unjudged: int = 0
    by_type: dict[str, list[int]] = field(default_factory=dict)  # Art -> [eingebaut, Treffer]
    by_lang: dict[str, list[int]] = field(default_factory=dict)  # Sprache -> [eingebaut,
    # Treffer, unverändert, gemeldet]

    def add(self, other: "Tally") -> None:
        for k in ("injected", "hits", "precise", "clean", "flagged_clean", "unjudged"):
            setattr(self, k, getattr(self, k) + getattr(other, k))
        for name in ("by_type", "by_lang"):
            mine, theirs = getattr(self, name), getattr(other, name)
            for k, v in theirs.items():
                cur = mine.setdefault(k, [0] * len(v))
                for i, n in enumerate(v):
                    cur[i] += n


def _precise(flags: list[dict], words: list[str]) -> bool:
    """Nennt eine Meldung ein verändertes Wort? Nur Wörter mit mindestens 4 Zeichen oder
    einer Ziffer zählen («und», «für» allein wären kein Nachweis)."""
    wanted = {w for w in words if len(w) >= 4 or any(c.isdigit() for c in w)}
    return any(wanted & set(_norm_words(f.get("words", "")).split()) for f in flags)


def score(
    record: dict,
    mutations: list[dict],
    flags: dict[str, list[dict]],
    missing: list[str],
    settings: TextSettings,
) -> Tally:
    t = Tally()
    skip = affected(mutations, settings)
    injected = {m["sid"]: m for m in mutations}
    for sid, (lang, _, _) in sentence_ids(record, settings).items():
        if sid in skip:
            continue
        if sid in missing:
            t.unjudged += 1
            continue
        lt = t.by_lang.setdefault(lang, [0, 0, 0, 0])
        hit = bool(flags.get(sid))
        if sid in injected:
            m = injected[sid]
            t.injected += 1
            lt[0] += 1
            tt = t.by_type.setdefault(m["type"], [0, 0])
            tt[0] += 1
            if hit:
                t.hits += 1
                lt[1] += 1
                tt[1] += 1
                t.precise += _precise(flags[sid], m["words"])
        else:
            t.clean += 1
            lt[2] += 1
            if hit:
                t.flagged_clean += 1
                lt[3] += 1
    return t


@dataclass
class Config:
    mode: str
    model: Model

    @property
    def name(self) -> str:
        return f"{self.mode}:{self.model.key}"


@dataclass
class Result:
    config: Config
    tally: Tally = field(default_factory=Tally)
    raw: Tally | None = None  # produktion: Rohbefunde vor der zweiten Meinung
    usage: Usage = field(default_factory=Usage)
    businesses: int = 0
    stopped: str | None = None
    details: list[dict] = field(default_factory=list)


def parse_configs(settings: TextSettings, text: str) -> list[Config]:
    out = []
    for entry in [x.strip() for x in text.split(",") if x.strip()]:
        mode, _, key = entry.partition(":")
        if mode not in MODES or not key:
            raise SystemExit(f"Einstellung «{entry}»: Form <{'|'.join(MODES)}>:<Modell>")
        out.append(Config(mode, settings.model(key)))
    if not out:
        raise SystemExit("Keine Einstellung angegeben")
    return out


def _pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f} %" if b else "–"


def run_config(
    config: Config,
    items: list[tuple[object, dict, list[dict]]],
    settings: TextSettings,
    prompts: dict,
    max_chf: float,
    log,
) -> Result:
    res = Result(config, raw=Tally() if config.mode == "produktion" else None)
    budget = Budget(max_chf, settings.min_reserve_share)
    client = make_client(config.model.endpoint)
    try:
        _run_items(res, budget, client, items, settings, prompts, max_chf, log)
    except Exception as e:  # eine Einstellung bricht ab, die übrigen laufen weiter
        res.stopped = f"Abbruch nach {res.businesses} Geschäften: {type(e).__name__}: {e}"
        log(f"{config.name}: {res.stopped}")
    finally:
        close = getattr(client, "close", None)
        if close:
            close()
    return res


def _run_items(res, budget, client, items, settings, prompts, max_chf, log) -> None:
    config = res.config
    for src, record, mutations in items:
        if budget.exhausted():
            res.stopped = f"Kostendeckel {max_chf:.2f} CHF nach {res.businesses} Geschäften"
            break
        start = budget.start()
        work = apply(record, mutations, settings)
        if config.mode in ("eng", "kandidat"):
            flags, usage, missing = verify_check(
                src, work, settings, prompts, config.model, client, config.mode == "kandidat"
            )
            raw = None
        else:
            raw, flags, usage, missing = production_check(src, work, settings, config.model, client)
        res.usage.add(usage)
        budget.add(config.model, usage.as_dict())
        budget.finish(start)
        res.businesses += 1
        res.tally.add(score(work, mutations, flags, missing, settings))
        if raw is not None and res.raw is not None:
            res.raw.add(score(work, mutations, raw, missing, settings))
        res.details += details(record, mutations, flags, raw, missing, settings)
        log(
            f"{config.name} {record.get('number')}: {len(flags)} Sätze gemeldet, "
            f"{len(missing)} ohne Urteil, CHF {budget.spent:.4f}"
        )


def details(
    record: dict,
    mutations: list[dict],
    flags: dict[str, list[dict]],
    raw: dict[str, list[dict]] | None,
    missing: list[str],
    settings: TextSettings,
) -> list[dict]:
    """Einzelheiten pro Satz für meldungen.json (steht im öffentlichen Log). Zu Sätzen mit
    eingebautem Fehler nur ID, Art und Ergebnis (gemeldet, genau, roh), nie Wörter oder
    Begründung: Sie könnten den veränderten Satz wiedergeben. Zu unveränderten Sätzen die
    Meldungen mit Wörtern und Begründung (produktion: auch die verworfenen Rohbefunde)."""
    business = record.get("number") or record["id"]
    injected = {m["sid"]: m for m in mutations}
    skip = affected(mutations, settings)
    out = []
    for m in mutations:
        sid = m["sid"]
        item = {"business": business, "sid": sid, "injected": m["type"]}
        if sid in missing:
            item["result"] = "ohne Urteil"
        else:
            item["result"] = "gemeldet" if flags.get(sid) else "übersehen"
            item["precise"] = bool(flags.get(sid)) and _precise(flags[sid], m["words"])
            if raw is not None:
                item["raw"] = bool(raw.get(sid))
        out.append(item)
    # Zu unveränderten Sätzen nur, was nichts aus den veränderten Sätzen wiedergeben kann
    # (Messlauf 12.12.2026: 9 Begründungen zitierten veränderte Sätze im Log): Wörter nur,
    # wenn sie im eigenen Satz stehen; die Begründung nur, wenn sie weder die ID eines
    # veränderten Satzes noch ein Wort nennt, das nur im veränderten Satz steht (als ganzes
    # Wort verglichen). Sonst bleibt nur die Art des Befunds.
    original = set(_norm_words(" ".join(m["before"] for m in mutations)).split())
    secret = {
        w
        for m in mutations
        for w in _norm_words(" ".join(m["words"])).split()
        if (len(w) >= 4 or any(c.isdigit() for c in w)) and w not in original
    }
    sids = {sid.casefold() for sid in injected}
    where = sentence_ids(record, settings)

    def own_text(sid: str) -> str:
        lang, kind, n = where[sid]
        return record["texts"][lang][kind][n - 1]["text"]

    def safe(sid: str, fl: list[dict]) -> list[dict]:
        out = []
        for f in fl:
            words, reason = f.get("words", ""), f.get("reason", "")
            said = set(_norm_words(reason).split())
            if not quoted_in_sentence(words, own_text(sid)):
                out.append({"issue": f.get("issue"), "withheld": True})
            elif said & secret or any(x in reason.casefold() for x in sids):
                out.append({"issue": f.get("issue"), "words": words, "withheld": True})
            else:
                out.append(f)
        return out

    seen = raw if raw is not None else flags
    for sid in sorted(seen):
        if sid in skip or sid in injected:
            continue
        item = {"business": business, "sid": sid, "flags": safe(sid, flags.get(sid, []))}
        if raw is not None:
            item["raw"] = safe(sid, raw[sid])
        out.append(item)
    return out


def _tally_rows(name: str, t: Tally) -> str:
    return (
        f"| {name} | {t.hits}/{t.injected} ({_pct(t.hits, t.injected)}) | "
        f"{t.precise}/{t.injected} ({_pct(t.precise, t.injected)}) | "
        f"{t.flagged_clean}/{t.clean} ({_pct(t.flagged_clean, t.clean)}) | {t.unjudged} |"
    )


def report(results: list[Result], label: str, mutations_total: int) -> str:
    lines = [
        f"# Messung der KI-Prüfung: {label}",
        "",
        f"Eingebaute Fehler: {mutations_total}. Treffer: Der Satz mit dem eingebauten Fehler ist "
        "gemeldet. Genau: Die Meldung nennt die veränderten Wörter. Meldequote: gemeldete "
        "unveränderte Sätze (obere Grenze der Fehlalarme, die Texte können eigene Fehler haben).",
        "",
        "| Einstellung | Treffer | genau | Meldequote unverändert | ohne Urteil |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        if r.raw is not None:
            lines.append(_tally_rows(f"{r.config.name} (roh)", r.raw))
            lines.append(_tally_rows(f"{r.config.name} (verbleibend)", r.tally))
        else:
            lines.append(_tally_rows(r.config.name, r.tally))
    lines += ["", "| Einstellung | Geschäfte | Aufrufe | Tokens ein/aus | CHF | Hinweis |"]
    lines.append("|---|---|---|---|---|---|")
    for r in results:
        u = r.usage
        chf = r.config.model.cost_chf(u.input_tokens, u.output_tokens)
        lines.append(
            f"| {r.config.name} | {r.businesses} | {u.calls} | {u.input_tokens}/"
            f"{u.output_tokens} | {chf:.4f} | {r.stopped or ''} |"
        )
    types = sorted({k for r in results for k in r.tally.by_type})
    lines += ["", "Treffer nach Art des Fehlers:", ""]
    lines.append("| Einstellung | " + " | ".join(types) + " |")
    lines.append("|---" * (len(types) + 1) + "|")
    for r in results:
        cells = []
        for k in types:
            n, h = r.tally.by_type.get(k, [0, 0])
            cells.append(f"{h}/{n}")
        lines.append(f"| {r.config.name} | " + " | ".join(cells) + " |")
    langs = sorted({k for r in results for k in r.tally.by_lang})
    lines += ["", "Nach Sprache (Treffer; gemeldete unveränderte Sätze):", ""]
    lines.append("| Einstellung | " + " | ".join(langs) + " |")
    lines.append("|---" * (len(langs) + 1) + "|")
    for r in results:
        cells = []
        for k in langs:
            n, h, c, f = r.tally.by_lang.get(k, [0, 0, 0, 0])
            cells.append(f"{h}/{n}; {f}/{c}")
        lines.append(f"| {r.config.name} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def restrict(settings: TextSettings, languages: list[str] | None) -> TextSettings:
    """Einstellungen nur mit diesen Sprachen (Reihenfolge wie languages). Die Ausgangssprache
    bleibt immer dabei und vorn: Sonst wäre fr die Ausgangssprache (base_language)."""
    if not languages:
        return settings
    unknown = sorted(set(languages) - set(settings.languages))
    if unknown:
        raise SystemExit(f"Unbekannte Sprache: {', '.join(unknown)}")
    if settings.base_language not in languages:
        raise SystemExit(f"Die Ausgangssprache {settings.base_language} gehört immer dazu")
    keep = [la for la in settings.languages if la in languages]
    return dataclasses.replace(settings, raw={**settings.raw, "languages": keep})


def prepare(
    sources: dict, settings: TextSettings, content: Path, per_language: int
) -> tuple[list[tuple[object, dict, list[dict]]], list[str]]:
    """Geschäfte mit Texten in allen Sprachen und ihre eingebauten Fehler."""
    items, skipped = [], []
    for bid in sorted(sources):
        record = store.load(bid, content)
        texts = (record or {}).get("texts") or {}
        if not record or any(
            not texts.get(la, {}).get(k) for la in settings.languages for k in TEXT_KINDS
        ):
            skipped.append(str(bid))
            continue
        items.append((sources[bid], record, plan(record, settings, per_language)))
    return items, skipped


def run(
    settings: TextSettings,
    sources: dict,
    label: str,
    content: Path,
    configs: list[Config],
    max_chf: float,
    per_language: int = 2,
    out_dir: Path | None = None,
    dry_run: bool = False,
    prompts: dict | None = None,
    languages: list[str] | None = None,
) -> str:
    """Messung über alle Einstellungen, parallel (je ein Client), Kostendeckel max_chf über
    alle zusammen, gleich verteilt. languages: nur diese Sprachen (restrict). Gibt den
    Bericht zurück; Einzelheiten unter out_dir."""
    settings = restrict(settings, languages)
    items, skipped = prepare(sources, settings, content, per_language)
    if not items:
        raise SystemExit(f"Keine Texte unter {content} für {label}")
    mutations = [m | {"business": r.get("number") or r["id"]} for _, r, ms in items for m in ms]
    out_dir = out_dir or MESSUNG
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fehler.json").write_text(
        json.dumps(mutations, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    head = (
        f"{len(items)} Geschäfte, {len(mutations)} eingebaute Fehler, "
        f"Sprachen {', '.join(settings.languages)}"
        + (f", ohne Texte: {', '.join(skipped)}" if skipped else "")
    )
    print(head)
    if dry_run:
        # Nur ID und Art: Die veränderten Sätze stehen in fehler.json (nur lokal)
        for m in mutations:
            print(f"{m['business']} {m['sid']} {m['type']}")
        return head
    families = {((r.get("generated") or {}).get("writer") or {}).get("family") for _, r, _ in items}
    for c in configs:
        if c.model.family in families:
            raise SystemExit(f"{c.name}: gleiche Modellfamilie wie ein schreibendes Modell")
    with_candidate = any(c.mode == "kandidat" for c in configs)
    prompts = prompts or load_prompts(settings, candidate=with_candidate)
    if with_candidate and prompts["candidate"] == settings.prompts["check"]:
        head += f", Kandidat wie im Lauf {prompt_label(prompts['candidate'])} (check.md)"
    elif with_candidate:
        head += f", Kandidat {prompt_label(prompts['candidate'])} (config/prompts/messung/check.md)"
    lock = threading.Lock()

    def log(msg: str) -> None:
        with lock:
            print(msg, flush=True)

    share = max_chf / len(configs)
    llm.DETAILS["enabled"] = False  # keine Antwort-Ausschnitte ins Log
    try:
        with ThreadPoolExecutor(max_workers=len(configs)) as pool:
            futures = [
                pool.submit(run_config, c, items, settings, prompts, share, log) for c in configs
            ]
            results = [f.result() for f in futures]
    finally:
        llm.DETAILS["enabled"] = True
    text = f"{head}\n\n" + report(results, label, len(mutations))
    (out_dir / "bericht.md").write_text(text, encoding="utf-8")
    (out_dir / "meldungen.json").write_text(
        json.dumps({r.config.name: r.details for r in results}, ensure_ascii=False, indent=1)
        + "\n",
        encoding="utf-8",
    )
    return text
