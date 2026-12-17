"""Begründung der KI-Prüfung auswerten (seit texts.yaml 0.20.4, docs/texte.md «Begründung der
KI-Prüfung»).

Meldung der Redaktion vom 17.12.2026: Das Prüfmodell schrieb sein Hin und Her in die Begründung
(reason) und meldete trotzdem einen Befund, etwa «Warte: Das ist nur Schreibweise. … Verdict:
ok.» bei verdict contradiction. Ein Urteil contradiction oder new_fact gilt darum

1. als ok (kein Befund), wenn die Begründung am Ende selbst ein Urteil ok nennt
   (ai_check.reason.ok_endings, ohne Verneinung direkt davor);
2. sonst als Hinweis ai_unclear unter checks.ai.notes (warn, sperrt nie), wenn die Begründung
   Zeichen einer Selbstkorrektur enthält (ai_check.reason.unclear_markers), mit kurzem Text
   (ai_check.reason.unclear_detail) statt der Begründung.

Dieselbe Auswertung gilt im Lauf (generate._as_findings) und für gespeicherte Befunde und
Hinweise (tidy_record, `monitor texts ai-tidy`), ohne Sprachmodell. Die Hashes der Prüfung
(textsHash, kindHashes) bleiben dabei unverändert.
"""

import re
from pathlib import Path

from . import store
from .checks import release_state, status
from .settings import TEXT_KINDS, TextSettings

UNQUOTED = "Zitat steht nicht im Satz"
UNQUOTED_PREFIX = UNQUOTED + ". "
UNCLEAR_ISSUE = "unclear"
UNCLEAR_CHECK = "ai_unclear"
OK = "ok"
UNCLEAR = "unclear"

# Am Ende der Begründung zählen Leerraum und diese Zeichen nicht («Verdict: ok.», «'ok'», «(ok)»)
_TRAILING = re.compile(r"[\s.!'\"«»‹›“”„‘’)\]*`]+$")
_WORDS = re.compile(r"[^\W_]+")


def ends_with_ok(reason: str | None, settings: TextSettings) -> bool:
    """Nennt die Begründung am Ende selbst ein Urteil ok? Nach dem Entfernen von Leerraum und
    den Zeichen . ! ' " « » ‹ › “ ” „ ‘ ’ ) ] * ` am Ende muss der Text mit einem Buchstaben oder
    einer Ziffer enden (also nicht mit «?») und seine letzten Wörter (Folgen von Buchstaben und
    Ziffern, in Kleinbuchstaben) eine Wendung aus ai_check.reason.ok_endings sein; das Wort
    direkt davor steht nicht unter ai_check.reason.negations («nicht ok» ist kein ok)."""
    rules = settings.check_reason
    text = _TRAILING.sub("", reason or "")
    if not rules.ok_endings or not text or not text[-1].isalnum():
        return False
    words = _WORDS.findall(text.casefold())
    for phrase in rules.ok_endings:
        n = len(phrase)
        if len(words) < n or tuple(words[-n:]) != phrase:
            continue
        if len(words) == n or words[-n - 1] not in rules.negations:
            return True
    return False


def reason_outcome(reason: str | None, settings: TextSettings) -> str | None:
    """Auswertung der Begründung eines Urteils contradiction oder new_fact: OK, wenn sie am
    Ende selbst ein Urteil ok nennt (ends_with_ok), sonst UNCLEAR, wenn ein Ausdruck aus
    ai_check.reason.unclear_markers passt, sonst None (Befund wie bisher)."""
    if ends_with_ok(reason, settings):
        return OK
    if any(p.search(reason or "") for p in settings.check_reason.markers):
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


def unclear_detail(words: str, reason: str, settings: TextSettings) -> str:
    """Kurzer Text eines Hinweises ai_unclear: die zitierten Wörter und unclear_detail, ohne die
    Begründung. «Zitat steht nicht im Satz. » davor bleibt, wenn die Begründung so begann."""
    head = UNQUOTED_PREFIX if (reason or "").startswith(UNQUOTED_PREFIX) else ""
    body = head + settings.check_reason.unclear_detail
    words = (words or "").strip()
    return f"«{words}»: {body}" if words else body


def _order(settings: TextSettings):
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
    checks.ai.notes an (nur Einträge mit check ai_…, ausser ai_unclear): Regel 1 entfernt den
    Eintrag, Regel 2 macht ihn zum Hinweis ai_unclear mit kurzem Text (aus findings nach notes,
    andere Schlüssel wie kind bleiben). Danach notes nach Sprache, Textart und Satz geordnet
    (stabil, nur bei einer Änderung), leere notes fallen weg, checks.status neu. textsHash,
    kindHashes und alles Übrige bleiben. Ergebnis: Anzahl Änderungen je Art (alle 0: nichts
    geändert, der Eintrag bleibt Wort für Wort)."""
    counts = {"findingsOk": 0, "findingsUnclear": 0, "notesOk": 0, "notesUnclear": 0}
    checks = record.get("checks") or {}
    ai = checks.get("ai")
    if not isinstance(ai, dict):
        return counts
    findings: list[dict] = []
    notes: list[dict] = []
    for name, out in (("findings", findings), ("notes", notes)):
        for x in ai.get(name) or []:
            check = str(x.get("check") or "") if isinstance(x, dict) else ""
            if not check.startswith("ai_") or check == UNCLEAR_CHECK:
                out.append(x)
                continue
            words, reason = split_detail(x.get("detail"))
            result = reason_outcome(reason, settings)
            if result == OK:
                counts[f"{name}Ok"] += 1
                continue
            if result == UNCLEAR:
                counts[f"{name}Unclear"] += 1
                notes.append(
                    {**x, "check": UNCLEAR_CHECK, "detail": unclear_detail(words, reason, settings)}
                )
                continue
            out.append(x)
    if not any(counts.values()):
        return counts
    ai["findings"] = findings
    if notes:
        ai["notes"] = sorted(notes, key=_order(settings))
    else:
        ai.pop("notes", None)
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
