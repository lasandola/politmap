"""Begründung der KI-Prüfung auswerten (seit texts.yaml 0.20.4, docs/texte.md «Begründung der
KI-Prüfung»).

Meldung der Redaktion vom 17.12.2026: Das Prüfmodell schrieb sein Hin und Her in die Begründung
(reason) und meldete trotzdem einen Befund, etwa «Warte: Das ist nur Schreibweise. … Verdict:
ok.» bei verdict contradiction. Ein Urteil contradiction oder new_fact gilt darum

1. als ok, wenn der letzte Satz der Begründung nur aus einem Urteil ok besteht (ok_sentence,
   ai_check.reason: ok_phrases, wahlweise mit einer Wendung aus ok_prefixes davor). Der Befund
   wird nicht gelöscht: Er steht unverändert unter checks.ai.dismissed, mit dismissedBy
   reason_ok und dem Grund (as_dismissed);
2. sonst als ai_unclear, wenn die Begründung ein klares Zeichen einer Selbstkorrektur enthält
   (ai_check.reason.unclear_markers). Er sperrt wie jeder Befund seiner Sprache (in de ja, K37;
   in fr und it Hinweis), detail bleibt unverändert, der kurze Anzeigetext steht unter
   shortDetail und der bisherige check unter originalCheck (as_unclear). Wegen eines solchen
   Befunds fragt kein Lauf ein Modell (keine Nachfrage, KI-Korrektur, zweite Meinung oder
   Neuschreiben): Er bleibt für die Redaktion stehen.

Dieselbe Auswertung gilt im Lauf (generate._as_findings) und für gespeicherte Befunde und
Hinweise (tidy_record, `monitor texts ai-tidy`), ohne Sprachmodell. Die Hashes der Prüfung
(textsHash, kindHashes) bleiben dabei unverändert.
"""

from pathlib import Path

from . import store
from .checks import release_state, status
from .settings import TEXT_KINDS, TextSettings

UNQUOTED = "Zitat steht nicht im Satz"
UNQUOTED_PREFIX = UNQUOTED + ". "
UNCLEAR_CHECK = "ai_unclear"
# Wert von dismissedBy unter checks.ai.dismissed (ohne: verworfen von der zweiten Meinung)
DISMISSED_BY = "reason_ok"
OK = "ok"
UNCLEAR = "unclear"


def _strip_end(text: str, chars: str) -> str:
    """text ohne Leerraum und die Zeichen chars am Ende, in jeder Folge und Anzahl."""
    end = len(text)
    while end and (text[end - 1].isspace() or text[end - 1] in chars):
        end -= 1
    return text[:end]


def ok_sentence(reason: str | None, settings: TextSettings) -> str | None:
    """Der letzte Satz der Begründung, wenn er nur aus einem Urteil ok besteht, sonst None.

    R = reason ohne Leerraum am Rand; am Ende fallen Leerraum und die Zeichen aus
    ai_check.reason.ignore_at_end weg. Der Rest muss mit einem Wort enden (ein Treffer von word
    endet am Ende). Der letzte Satz S beginnt nach dem letzten Treffer von sentence_break, ohne
    Treffer ist S der ganze Rest. Stehen vor S für ein Paar aus quotes mehr öffnende als
    schliessende Zeichen, steht S in einem Zitat: None. Sonst sind die Wörter von S (Treffer
    von word in S nach str.casefold) genau eine Wendung aus ok_phrases, wahlweise mit genau
    einer Wendung aus ok_prefixes davor. «Verdict: ok.», «Also ok», «→ ok», «Kein Befund.»
    ja; «Der Rest ist ok.», «Nicht ganz ok.», «Also ok?», «Der Satz sagt «ok».» nein."""
    rules = settings.check_reason
    if rules.word is None or not rules.ok_phrases:
        return None
    rest = _strip_end((reason or "").strip(), rules.ignore_at_end)
    found = list(rules.word.finditer(rest))
    if not found or found[-1].end() != len(rest):
        return None
    start = 0
    if rules.sentence_break is not None:
        for m in rules.sentence_break.finditer(rest):
            start = m.end()
    before, sentence = rest[:start], rest[start:].strip()
    # Gleiches Zeichen zum Öffnen und Schliessen ("): ungerade Zahl heisst offenes Zitat.
    if any(
        before.count(o) % 2 == 1 if o == c else before.count(o) > before.count(c)
        for o, c in rules.quotes
    ):
        return None
    words = tuple(rules.word.findall(sentence.casefold()))
    for phrase in rules.ok_phrases:
        if words == phrase or any(words == q + phrase for q in rules.ok_prefixes):
            return sentence
    return None


def ends_with_ok(reason: str | None, settings: TextSettings) -> bool:
    """Besteht der letzte Satz der Begründung nur aus einem Urteil ok (ok_sentence)?"""
    return ok_sentence(reason, settings) is not None


def reason_outcome(reason: str | None, settings: TextSettings) -> str | None:
    """Auswertung der Begründung eines Urteils contradiction oder new_fact, ohne Leerraum am
    Rand: OK, wenn der letzte Satz nur ein Urteil ok ist (ok_sentence), sonst UNCLEAR, wenn ein
    Ausdruck aus ai_check.reason.unclear_markers passt, sonst None (Befund wie bisher)."""
    text = (reason or "").strip()
    if ok_sentence(text, settings) is not None:
        return OK
    if any(p.search(text) for p in settings.check_reason.markers):
        return UNCLEAR
    return None


def split_detail(detail: str | None) -> tuple[str, str]:
    """Gespeichertes Detail eines Befunds in (Wörter, Begründung). Mit Wörtern hat es die Form
    «<Wörter>»: <Begründung> (generate.judge_sentences); getrennt wird am ersten «»: » nach dem
    ersten Zeichen. Ohne diese Form: keine Wörter, das ganze Detail ist die Begründung."""
    text = detail or ""
    if text.startswith("«"):
        end = text.find("»: ", 1)
        if end > 0:
            return text[1:end], text[end + 3 :]
    return "", text


def short_detail(words: str, reason: str, settings: TextSettings) -> str:
    """Kurzer Anzeigetext eines Befunds ai_unclear (shortDetail): die zitierten Wörter und
    unclear_detail, ohne die Begründung. «Zitat steht nicht im Satz. » davor bleibt, wenn die
    Begründung so beginnt."""
    head = UNQUOTED_PREFIX if (reason or "").startswith(UNQUOTED_PREFIX) else ""
    body = head + settings.check_reason.unclear_detail
    words = (words or "").strip()
    return f"«{words}»: {body}" if words else body


def as_unclear(entry: dict, settings: TextSettings) -> dict:
    """Eintrag als ai_unclear: check ai_unclear, originalCheck (der bisherige check) und
    shortDetail (short_detail aus detail); alle übrigen Schlüssel, auch detail, unverändert."""
    words, reason = split_detail(entry.get("detail"))
    return {
        **entry,
        "check": UNCLEAR_CHECK,
        "originalCheck": entry.get("check"),
        "shortDetail": short_detail(words, reason, settings),
    }


def as_dismissed(entry: dict, sentence: str, settings: TextSettings) -> dict:
    """Eintrag für checks.ai.dismissed: der Befund unverändert, dazu dismissedBy reason_ok und
    reason «<dismissed_detail>: «<letzter Satz>»»."""
    detail = settings.check_reason.dismissed_detail
    return {**entry, "dismissedBy": DISMISSED_BY, "reason": f"{detail}: «{sentence}»"}


def finding_order(settings: TextSettings):
    """Sortierschlüssel wie generate._finding_order: Sprache, Textart, Satz."""
    langs = list(settings.languages)

    def key(x: dict) -> tuple:
        lang, kind = x.get("lang"), x.get("text")
        return (
            langs.index(lang) if lang in langs else len(langs),
            TEXT_KINDS.index(kind) if kind in TEXT_KINDS else len(TEXT_KINDS),
            int(x.get("sentence") or 0),
        )

    return key


def tidy_record(record: dict, settings: TextSettings) -> dict[str, int]:
    """Wendet die Auswertung auf die gespeicherten Einträge unter checks.ai.findings und
    checks.ai.notes an (nur Einträge mit check ai_…, ausser ai_unclear): Regel 1 verschiebt
    den Eintrag unverändert nach checks.ai.dismissed (as_dismissed, nach Sprache, Textart und
    Satz geordnet, stabil), Regel 2 macht ihn in derselben Liste zu ai_unclear (as_unclear).
    Danach fällt ein leeres notes weg, findings bleibt (auch leer), checks.status neu. textsHash,
    kindHashes und alles Übrige bleiben. Ergebnis: Anzahl Änderungen je Art (alle 0: nichts
    geändert, der Eintrag bleibt Wort für Wort)."""
    counts = {"findingsOk": 0, "findingsUnclear": 0, "notesOk": 0, "notesUnclear": 0}
    checks = record.get("checks") or {}
    ai = checks.get("ai")
    if not isinstance(ai, dict):
        return counts
    lists: dict[str, list] = {}
    dismissed: list[dict] = []
    for name in ("findings", "notes"):
        out: list = []
        for x in ai.get(name) or []:
            check = str(x.get("check") or "") if isinstance(x, dict) else ""
            if not check.startswith("ai_") or check == UNCLEAR_CHECK:
                out.append(x)
                continue
            _, reason = split_detail(x.get("detail"))
            sentence = ok_sentence(reason, settings)
            if sentence is not None:
                counts[f"{name}Ok"] += 1
                dismissed.append(as_dismissed(x, sentence, settings))
                continue
            if reason_outcome(reason, settings) == UNCLEAR:
                counts[f"{name}Unclear"] += 1
                out.append(as_unclear(x, settings))
                continue
            out.append(x)
        lists[name] = out
    if not any(counts.values()):
        return counts
    ai["findings"] = lists["findings"]
    if lists["notes"]:
        ai["notes"] = lists["notes"]
    else:
        ai.pop("notes", None)
    if dismissed:
        old = ai.get("dismissed") or []
        ai["dismissed"] = sorted(old + dismissed, key=finding_order(settings))
    checks["status"] = status(record, settings)
    return counts


def tidy_folder(folder: Path, settings: TextSettings, write: bool = True) -> dict:
    """tidy_record für jede Datei in folder (content/businesses/). Schreibt nur geänderte
    Dateien (write=False: nur zählen). Ergebnis: Summen, geänderte Geschäfte und die Geschäfte,
    bei denen danach mehr Textarten erscheinen (release_state ohne Rohdaten, vorher und
    nachher), dazu die Geschäfte ohne Befund der KI-Prüfung in de, die vorher einen hatten."""
    base = settings.base_language
    totals = {"findingsOk": 0, "findingsUnclear": 0, "notesOk": 0, "notesUnclear": 0}
    changed: list[str] = []
    released: list[dict] = []
    cleared: list[str] = []
    for path, record in store.all_records(folder):
        before = release_state(record, settings).released
        ai = (record.get("checks") or {}).get("ai") or {}
        had_base = any(x.get("lang") == base for x in ai.get("findings") or [])
        counts = tidy_record(record, settings)
        if not any(counts.values()):
            continue
        for k, v in counts.items():
            totals[k] += v
        number = str(record.get("number") or record["id"])
        changed.append(number)
        after = release_state(record, settings).released
        if set(after) - set(before):
            released.append({"number": number, "before": list(before), "after": list(after)})
        ai = record["checks"]["ai"]
        if had_base and not any(x.get("lang") == base for x in ai.get("findings") or []):
            cleared.append(number)
        if write:
            path.write_text(store.dump(record), encoding="utf-8")
    return {
        "totals": totals,
        "businesses": len(changed),
        "changed": changed,
        "released": released,
        "clearedBase": cleared,
    }
