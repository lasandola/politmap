"""Auswahl der Geschäfte, Erzeugen und Prüfen in Serie, Zusammenfassung eines Laufs.

`monitor texts run` (ein Commit oder Pull Request pro Lauf):
Auswahl (Session, Geschäfte, Prüfsatz oder Anzahl), pro Geschäft Texte mit defaults.writer
und sofort die KI-Prüfung mit defaults.checker (einer Korrektur der Befunde durch den
Schreiber und, bleibt eine Textart gesperrt, einmal Neuschreiben dieser Textart), danach die
regelbasierten Prüfungen und eine
Zusammenfassung in Markdown, auf Wunsch dazu die Liste der Geschäfte, die direkt online
dürfen (K18). Texte mit Status fail sind kein technischer Fehler: Auf der Website erscheinen
höchstens ihre Textarten ohne Befund fail (Freigabe pro Textart, docs/texte.md). Der
Kostendeckel (budget.max_chf_per_run, mit Reserve für das nächste Geschäft) und, mit Frist
(--deadline), der Zeitdeckel beenden den Lauf ohne Fehler.
"""

import copy
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from ..paths import ROOT
from . import store
from .budget import Budget
from .checks import (
    AI_OUTDATED,
    ai_current,
    ai_waived,
    apply_rule_checks,
    fail_findings,
    intervened_kinds,
    texts_hash,
    translate_blocked,
    translate_targets,
    unchecked_translations,
)
from .checks import names_for as member_names_for
from .generate import (
    TranslationStopped,
    check_unchecked,
    decide,
    generate_record,
    lms_load,
    model_info,
    resume_failed,
    resume_translation,
    review_record,
    rewrite_kinds,
    rewrite_record,
    rule_fails,
    too_few_facts,
    translate_after_edit,
    translation_resumable,
)
from .llm import AnswerPending, EndpointError, ModelError, log_detail, make_client, redact
from .settings import TEXT_KINDS, Model, SetupError, TextSettings, load_text_settings
from .source import (
    BusinessSource,
    find_snapshots,
    load_sources,
    session_business_ids,
)


@dataclass
class Selection:
    snapshots: list[Path]
    sources: dict[int, BusinessSource]
    label: str


def select(
    settings: TextSettings,
    snapshots: list[Path] | None = None,
    session: int | None = None,
    ids: str | None = None,
    limit: int | None = None,
    set_name: str | None = None,
) -> Selection:
    """Geschäfte für einen Lauf.

    session: nur Geschäfte mit Abstimmungen in dieser Session (beide Räte, ohne Duplikate).
    Die Quelle kommt aus dem neusten Abruf aller geladenen Snapshots, wie im Export.
    ids: Geschäftsnummern oder IDs mit Komma. limit: höchstens so viele (nach ID sortiert).
    set_name: Prüfsatz aus config/texts.yaml (evaluation_sets), nicht mit session oder ids.
    """
    if set_name:
        if session is not None or ids:
            raise SystemExit("--set nicht zusammen mit --session oder --ids")
        entries = settings.evaluation_set(set_name)
        sel = select(
            settings, snapshots, ids=",".join(str(x["number"]) for x in entries), limit=limit
        )
        sessions = ", ".join(str(x) for x in sorted({x["session"] for x in entries}, reverse=True))
        sel.label = f"Prüfsatz {set_name} ({len(entries)} Geschäfte, Sessionen {sessions})" + (
            f", höchstens {limit}" if limit else ""
        )
        return sel
    snapshots = list(snapshots or find_snapshots())
    if not snapshots:
        raise SystemExit(
            "Keine Rohdaten mit Geschäften gefunden. Zuerst `uv run monitor texts download`."
        )
    wanted: set[int] | None = None
    label = "alle geladenen Sessionen"
    if session is not None:
        wanted = session_business_ids(snapshots, session)
        if wanted is None:
            raise SystemExit(
                f"Keine Rohdaten der Session {session}. Zuerst "
                f"`uv run monitor texts download --session {session}` oder `--legislature`."
            )
        label = f"Session {session} (Nationalrat und Ständerat)"
    sources = load_sources(snapshots, settings.languages, settings.source_fields, wanted)
    if ids:
        by_number = {v.number: k for k, v in sources.items()}
        chosen, missing = set(), []
        for token in (x.strip() for x in ids.split(",") if x.strip()):
            bid = int(token) if token.isdigit() else by_number.get(token)
            if bid in sources:
                chosen.add(bid)
            else:
                missing.append(token)
        if missing:
            raise SystemExit(f"Nicht in den Rohdaten: {', '.join(missing)}")
        sources = {k: v for k, v in sources.items() if k in chosen}
        label += f", Auswahl {ids}"
    if limit:
        sources = dict(sorted(sources.items())[:limit])
        label += f", höchstens {limit}"
    return Selection(snapshots, sources, label)


def names_for(snapshots: list[Path], settings: TextSettings):
    """Namensprüfung person_name: Nachnamen und volle Namen der Ratsmitglieder aus den
    Einzelstimmen (checks.MemberNames), None ohne Namen."""
    return member_names_for(snapshots, settings)


def _write_one(
    src: BusinessSource,
    settings: TextSettings,
    writer: Model,
    client,
    info: dict,
    budget: Budget,
    names,
    content: Path,
    label: str,
    previous: dict | None = None,
) -> tuple[str, dict | None, list[Path]]:
    """Schreibt die Texte eines Geschäfts. Ergebnis: generated, error oder pending.
    previous: bisherige Datei bei --regenerate; ihr Verlauf (review.history) bleibt, mit einem
    Eintrag regenerated. review.kinds und review.status beginnen neu."""
    try:
        record = generate_record(src, settings, writer, client, names, info)
    except AnswerPending as e:
        print(f"{label} {src.number} wartet auf {len(e.paths)} Antwort(en)")
        return "pending", None, list(e.paths)
    if previous is not None:
        history = list((previous.get("review") or {}).get("history") or [])
        history.append({"date": date.today().isoformat(), "action": "regenerated"})
        record["review"]["history"] = history
    path = store.write(record, content)
    u = record["generated"]["usage"]
    budget.add(writer, u)
    note = f" FEHLER: {record['error']}" if record.get("error") else ""
    if corr := record["generated"].get("correction"):
        note += f", korrigiert ({corr['changedSentences']} Sätze geändert)"
    if held := (record["generated"].get("translation") or {}).get("skipped"):
        note += f", nicht übersetzt ({held})"
    cost = f", CHF {u['chf']:.4f}" if "chf" in u else ""
    print(
        f"{label} {src.number} {record['checks']['status']}, "
        f"{len(record['facts'])} Fakten, {u['outputTokens']} Tokens{cost}, "
        f"{u['seconds']} s -> {path.name}{note}"
    )
    return ("error" if record.get("error") else "generated"), record, []


def _check_state(
    record: dict | None,
    src: BusinessSource,
    checker: Model,
    only_writer: str | None = None,
    force: bool = False,
    settings: TextSettings | None = None,
) -> str | None:
    """Warum keine KI-Prüfung nötig oder möglich ist, None = prüfen.

    Seit 0.19.4 auch prüfen, wenn nach einer Übersetzung auf Klick die KI-Prüfung neu
    übersetzter Sätze fehlt (unchecked_translations): _check_one prüft dann nur diese Sätze."""
    if not record or record.get("error") or not record.get("texts"):
        return "no_text"
    writer = (record.get("generated") or {}).get("writer") or {}
    if only_writer and writer.get("key") != only_writer:
        return "other_writer"
    if record["source"]["hash"] != src.hash():
        print(f"{src.number}: Quelle geändert, zuerst neu erzeugen")
        return "source_changed"
    if writer.get("family") == checker.family:
        print(f"{src.number}: geschrieben von {checker.family}, Prüfung braucht andere Familie")
        return "same_family"
    if ((record.get("generated") or {}).get("translation") or {}).get("skipped"):
        # Deutsche Fassung gesperrt, nicht übersetzt (untranslated_reason): nicht prüfen
        return "untranslated"
    ai = (record.get("checks") or {}).get("ai")
    # Aktuell für jede Textart ohne Eingriff von Hand (kindHashes, sonst textsHash): Eine
    # Bearbeitung zählt als Prüfung ihrer Sprache, sie löst keine neue KI-Prüfung aus.
    settings = settings or load_text_settings()
    late = _late_check_only(record, settings)
    if ai and _free_current(record, settings) and not force and not late:
        return "current"
    return None


def _free_current(record: dict, settings: TextSettings) -> bool:
    """KI-Prüfung aktuell für jede Textart ohne Eingriff von Hand (intervened_kinds)."""
    held = intervened_kinds(record)
    return all(ai_current(record, k, settings) for k in TEXT_KINDS if k not in held)


def _late_check_only(record: dict, settings: TextSettings) -> bool:
    """Fehlt nur die KI-Prüfung neu übersetzter Sätze (Übersetzung auf Klick, checks.ai.unchecked)?
    Dann holt der Lauf nur sie nach (check_unchecked), keine volle Prüfung."""
    if not (record.get("checks") or {}).get("ai"):
        return False
    return bool(unchecked_translations(record, settings)) and _free_current(record, settings)


def _resume_one(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    client,
    info: dict,
    budget: Budget,
    names,
    content: Path,
    label: str,
) -> tuple[str, dict, list[Path]]:
    """Ausgelassene Übersetzung nachholen (resume_translation, K43). Ergebnis: translated
    (Datei mit Übersetzung, ohne KI-Prüfung), translate_failed (keine gültige Antwort: Texte
    unverändert, der Fehlversuch steht in der Datei, resume_failed) oder pending (Ablauf
    «chat», Datei unverändert). Der Verbrauch zählt zum Kostendeckel, auch bei einem Fehler."""
    reason = record["generated"]["translation"]["skipped"]
    try:
        new = resume_translation(src, record, settings, writer, client, names, info)
    except AnswerPending as e:
        print(f"{label} {src.number}: Übersetzung wartet auf {len(e.paths)} Antwort(en)")
        return "pending", record, list(e.paths)
    except ModelError as e:
        budget.add(writer, e.usage.as_dict(writer.price))
        failed = resume_failed(record, settings, writer, e)
        store.write(failed, content)
        print(
            f"{label} {src.number}: Übersetzung nicht nachgeholt ({e}), Fehlversuch "
            "festgehalten, nächster Versuch erst mit anderen Prompts"
        )
        return "translate_failed", failed, []
    path = store.write(new, content)
    budget.add(writer, new["generated"]["translation"]["resumed"]["usage"])
    print(
        f"{label} {src.number}: Übersetzung nachgeholt (früher ausgelassen: {reason}), "
        f"Status {new['checks']['status']} -> {path.name}"
    )
    return "translated", new, []


def _usage_delta(after: dict | None, before: dict | None) -> dict:
    a, b = after or {}, before or {}
    keys = ("calls", "inputTokens", "outputTokens", "estimatedCalls")
    return {k: int(a.get(k) or 0) - int(b.get(k) or 0) for k in keys}


def _check_one(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client,
    info: dict,
    budget: Budget,
    names,
    content: Path,
    label: str,
    writer: Model | None = None,
    writer_client=None,
    force: bool = False,
) -> str:
    """KI-Prüfung eines Geschäfts und, falls writer angegeben, einer
    Korrektur der Befunde (review_record). Ergebnis: checked oder failed. Auch
    gescheiterte Versuche zählen zum Kostendeckel, der Korrekturauftrag beim Schreiber.
    Fehlt nur die Prüfung neu übersetzter Sätze (_late_check_only) und ist sie nicht erzwungen,
    prüft er nur diese Sätze (check_unchecked)."""
    if not force and _late_check_only(record, settings):
        return _late_check_one(
            src, record, settings, checker, client, budget, names, content, label
        )
    written = dict((record.get("generated") or {}).get("usage") or {})
    try:
        record = review_record(
            src, record, settings, checker, client, info, writer, writer_client, names
        )
    except ModelError as e:
        budget.add(checker, e.usage.as_dict(checker.price))
        print(f"{label} {src.number}: keine Prüfung ({e})")
        return "failed"
    store.write(record, content)
    budget.add(checker, record["checks"]["ai"]["usage"])
    if writer is not None:
        budget.add(writer, _usage_delta(record["generated"].get("usage"), written))
    ai = record["checks"]["ai"]
    note = f", {len(ai['dismissed'])} verworfen (zweite Meinung)" if ai.get("dismissed") else ""
    if over := (ai.get("confirm") or {}).get("overLimit"):
        note += f", {over} ohne zweite Meinung (ai_check.max_confirm)"
    if corr := record["generated"].get("aiCorrection"):
        note += f", KI-Korrektur ({corr.get('changedSentences', 0)} Sätze geändert)"
    print(
        f"{label} {src.number}: {len(ai['findings'])} Befunde{note}, "
        f"Status {record['checks']['status']}"
    )
    return "checked"


def _pairs(items: dict[str, list[str]]) -> str:
    return "; ".join(f"{k} {', '.join(v)}" for k, v in items.items())


def _late_check_one(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    checker: Model,
    client,
    budget: Budget,
    names,
    content: Path,
    label: str,
) -> str:
    """KI-Prüfung nachholen, die nach einer Übersetzung auf Klick fehlt (check_unchecked).
    Ergebnis: checked oder failed; der Verbrauch zählt zum Kostendeckel."""
    wanted = unchecked_translations(record, settings)
    try:
        record, usage = check_unchecked(src, record, settings, checker, client, names)
    except ModelError as e:
        budget.add(checker, e.usage.as_dict(checker.price))
        print(f"{label} {src.number}: keine Prüfung der neuen Übersetzung {_pairs(wanted)} ({e})")
        return "failed"
    store.write(record, content)
    budget.add(checker, usage.as_dict(checker.price))
    left = unchecked_translations(record, settings)
    note = f", weiter ohne Prüfung: {_pairs(left)}" if left else ""
    print(
        f"{label} {src.number}: KI-Prüfung der neuen Übersetzung nachgeholt ({_pairs(wanted)})"
        f"{note}, Status {record['checks']['status']}"
    )
    return "checked"


def _rewrite_one(
    src: BusinessSource,
    record: dict,
    settings: TextSettings,
    writer: Model,
    writer_client,
    checker: Model,
    checker_client,
    info: dict,
    budget: Budget,
    names,
    content: Path,
    label: str,
    waiting: list[Path],
    forced: tuple[str, ...] | None = None,
) -> str:
    """Neuschreiben der gesperrten Textarten (rewrite_record). Ergebnis: accepted (mehr
    Textarten frei), rejected (Stand von vorher) oder failed (Fehler, Stand von vorher).
    Der Verbrauch zählt zum Kostendeckel, auch bei einem verworfenen Versuch. forced: nur
    diese Textarten, auch nach einem früheren Neuschreiben (--rewrite)."""
    kinds = rewrite_kinds(record, settings, forced)
    try:
        record = rewrite_record(
            src,
            copy.deepcopy(record),
            settings,
            writer,
            writer_client,
            checker,
            checker_client,
            info,
            names,
            forced,
        )
    except AnswerPending as e:
        # Ablauf «chat»: Neuschreiben erst mit den Antworten; Datei unverändert
        print(f"{label} {src.number}: Neuschreiben wartet auf {len(e.paths)} Antwort(en)")
        waiting.extend(e.paths)
        return "pending"
    store.write(record, content)
    log = record["generated"]["rewrite"]
    budget.add(writer, log["usage"]["writer"])
    budget.add(checker, log["usage"]["checker"])
    outcome = "accepted" if log["accepted"] else ("failed" if log.get("error") else "rejected")
    note = (
        f" ({log.get('error') or log['stopped']})" if log.get("error") or log.get("stopped") else ""
    )
    print(
        f"{label} {src.number}: neu geschrieben ({', '.join(kinds)}), "
        f"{REWRITE_LABELS[outcome]}, frei: {', '.join(log['released']) or 'nichts'}{note}"
    )
    return outcome


def _stop_note(budget: Budget, n_open: int) -> None:
    if budget.reason == "time":
        left = max(0.0, budget.remaining_seconds() or 0.0)
        print(
            f"Zeitdeckel erreicht (bis zur Frist {left / 60:.1f} Min., Reserve "
            f"{budget.time_reserve() / 60:.1f} Min.): {n_open} offen"
        )
        return
    print(
        f"Kostendeckel erreicht (CHF {budget.spent:.4f}, Reserve CHF {budget.reserve():.4f}): "
        f"{n_open} offen"
    )


def generate_many(
    selection: Selection,
    settings: TextSettings,
    writer: Model,
    budget: Budget,
    names=None,
    force: bool = False,
    no_lms: bool = False,
    replace_other_writer: bool = True,
    content: Path | None = None,
    regenerate: bool = False,
) -> dict[int, str]:
    """Texte für die Auswahl. Ergebnis pro Geschäft: generated, error, skipped, thin_source
    (zu wenig amtlicher Text, decide), source_changed, pending (Ablauf «chat») oder budget
    (Kosten- oder Zeitdeckel erreicht).
    regenerate: jedes Geschäft von Grund auf neu (decide), Verlauf bleibt."""
    content = content or store.CONTENT
    out: dict[int, str] = {}
    todo = []
    previous: dict[int, dict | None] = {}
    for bid, src in sorted(selection.sources.items()):
        existing = store.load(bid, content)
        previous[bid] = existing if regenerate else None
        action = decide(existing, src, writer, settings, force, replace_other_writer, regenerate)
        if action == "source_changed":
            existing["review"]["status"] = "source_changed"
            store.write(existing, content)
            out[bid] = "source_changed"
            print(f"{src.number}: Quelle geändert, geprüfter Text bleibt (Status source_changed)")
        elif action == "generate":
            todo.append(src)
        elif action == "thin_source":
            out[bid] = "thin_source"
        else:
            out[bid] = "skipped"
    print(f"{len(todo)} von {len(selection.sources)} Geschäften zu erzeugen mit {writer.key}")
    if not todo:
        return out
    if budget.exhausted():
        out |= {src.id: "budget" for src in todo}
        return out
    if not no_lms:
        lms_load(writer)
    client = make_client(writer.endpoint)
    info = model_info(writer)
    waiting: list[Path] = []
    try:
        for i, src in enumerate(todo, start=1):
            if budget.exhausted():
                out |= {s.id: "budget" for s in todo[i - 1 :]}
                _stop_note(budget, len(todo) - i + 1)
                break
            start = budget.start()
            label = f"[{i}/{len(todo)}]"
            outcome, _, paths = _write_one(
                src, settings, writer, client, info, budget, names, content, label, previous[src.id]
            )
            budget.finish(start)
            out[src.id] = outcome
            waiting.extend(paths)
    finally:
        client.close()
    if waiting:
        print(
            f"{len(waiting)} Aufträge offen in {waiting[0].parent}. Antworten nach answers/ "
            "legen und denselben Befehl wiederholen (Ablauf «chat», docs/texte-chat.md)."
        )
    return out


def check_ai_many(
    selection: Selection,
    settings: TextSettings,
    checker: Model,
    budget: Budget,
    names=None,
    force: bool = False,
    no_lms: bool = False,
    only_writer: str | None = None,
    content: Path | None = None,
) -> dict[int, str]:
    """KI-Prüfung für die Auswahl. Ergebnis pro Geschäft: checked, failed (keine gültige
    Antwort), current (Prüfung aktuell), same_family, source_changed, no_text,
    untranslated (deutsche Fassung gesperrt, nicht übersetzt), other_writer (nur bei
    only_writer) oder budget."""
    content = content or store.CONTENT
    out: dict[int, str] = {}
    todo = []
    for bid, src in sorted(selection.sources.items()):
        record = store.load(bid, content)
        state = _check_state(record, src, checker, only_writer, force, settings)
        if state:
            out[bid] = state
        else:
            todo.append((src, record))
    print(f"{len(todo)} Geschäfte zur KI-Prüfung mit {checker.key}")
    if not todo:
        return out
    if budget.exhausted():
        out |= {src.id: "budget" for src, _ in todo}
        return out
    if not no_lms:
        lms_load(checker)
    client = make_client(checker.endpoint)
    info = model_info(checker)
    try:
        for i, (src, record) in enumerate(todo, start=1):
            if budget.exhausted():
                out |= {s.id: "budget" for s, _ in todo[i - 1 :]}
                _stop_note(budget, len(todo) - i + 1)
                break
            start = budget.start()
            out[src.id] = _check_one(
                src,
                record,
                settings,
                checker,
                client,
                info,
                budget,
                names,
                content,
                f"[{i}/{len(todo)}]",
                force=force,
            )
            budget.finish(start)
    finally:
        client.close()
    return out


def check_rules(
    selection: Selection, settings: TextSettings, names=None, content: Path | None = None
) -> Counter:
    """Regelbasierte Prüfungen für die Texte der Auswahl, Anzahl pro Status."""
    content = content or store.CONTENT
    counts: Counter = Counter()
    for bid, src in sorted(selection.sources.items()):
        record = store.load(bid, content)
        if record is None:
            continue
        apply_rule_checks(record, settings, src, names)
        store.write(record, content)
        counts[record["checks"]["status"]] += 1
    return counts


@dataclass
class RunResult:
    selection: Selection
    writer: Model
    checker: Model
    budget: Budget
    generated: dict[int, str] = field(default_factory=dict)
    checked: dict[int, str] = field(default_factory=dict)
    rewritten: dict[int, str] = field(default_factory=dict)
    translated: dict[int, str] = field(default_factory=dict)
    # Übersetzung auf Klick (--translate): pro Geschäft Zeilen «<Nummer> <Textart>: <Ergebnis
    # pro Sprache>» und die Aufträge, die nicht fertig wurden («<Nummer> <Textart> <Sprache>:
    # <Ergebnis>»); nie Satztext. Nicht leer: Exit ungleich 0 (cli)
    translate_lines: dict[int, list[str]] = field(default_factory=dict)
    translate_failed: list[str] = field(default_factory=list)
    error: str | None = None


GENERATED_LABELS = {
    "generated": "erzeugt",
    "error": "ohne gültige Antwort",
    "skipped": "übersprungen (schon vorhanden)",
    "thin_source": "zu wenig amtlicher Text (kein Auftrag bis zur nächsten Änderung der Quelle)",
    "translated": "Übersetzung nachgeholt (Grund der Auslassung weg)",
    "translate_failed": "Übersetzung nicht nachgeholt (ohne gültige Antwort, Fehlversuch vermerkt)",
    "source_changed": "Quelle geändert (geprüfter Text bleibt)",
    "pending": "wartet auf Antwort",
    "budget": "offen (Kostendeckel)",
}
CHECKED_LABELS = {
    "checked": "geprüft",
    "failed": "ohne gültige Antwort",
    "current": "schon geprüft",
    "same_family": "gleiche Modellfamilie",
    "source_changed": "Quelle geändert",
    "no_text": "ohne Text",
    "untranslated": "nicht übersetzt (deutsche Fassung gesperrt)",
    "other_writer": "Text eines anderen Modells",
    "budget": "offen (Kostendeckel)",
}
REWRITE_LABELS = {
    "accepted": "übernommen",
    "rejected": "verworfen (nicht mehr frei als vorher)",
    "failed": "ohne gültige Antwort",
    "pending": "wartet auf Antwort",
    "budget": "offen (Kostendeckel)",
    "skipped": "nicht neu geschrieben (nicht gesperrt, mit Eingriff oder ohne aktuelle KI-Prüfung)",
}
TRANSLATE_LABELS = {
    "translated": "neu übersetzt",
    "unchecked": "neu übersetzt, KI-Prüfung fehlt (holt ein normaler Lauf nach)",
    "partial": "teilweise neu übersetzt (Fehler in einer Sprache)",
    "failed": "ohne gültige Antwort (Stand von vorher)",
    "pending": "wartet auf Antwort",
    "budget": "offen (Kostendeckel)",
    "skipped": "nicht übersetzt (nichts fällig, de nicht von Hand freigegeben oder ohne Sätze)",
    "no_text": "ohne Text",
    "source_changed": "Quelle geändert",
    "review_status": "Review abgelehnt oder Quelle geändert",
    "same_family": "gleiche Modellfamilie",
}
# Ergebnis pro Auftrag (Geschäft, Textart, Sprache) in der Zusammenfassung
TRANSLATE_LANG_LABELS = {
    "checked": "neu übersetzt und geprüft",
    "translated": "neu übersetzt (Datei ohne KI-Prüfung)",
    "unchecked": "neu übersetzt, KI-Prüfung fehlt (holt ein normaler Lauf nach)",
    "failed": "nicht neu übersetzt (Fehler, Stand von vorher)",
    "kept": "bleibt (von Hand bearbeitet)",
    "current": "schon aus der heutigen deutschen Fassung übersetzt",
    "pending": "wartet auf Antwort",
    "budget": "offen (Kostendeckel)",
}
# Kein Fehler (Exit 0): nichts fällig oder die Datei hat sich seit dem Auftrag geändert
TRANSLATE_FAILED = ("unchecked", "failed", "pending", "budget")


def _chf(value: float) -> str:
    return f"CHF {value:.4f}"


def _stop_labels(labels: dict[str, str], budget: Budget) -> dict[str, str]:
    """Bezeichnungen mit dem Grund des Stopps: «offen (Zeitdeckel)» statt «offen
    (Kostendeckel)», wenn die Zeit der Grund war."""
    return labels | {"budget": f"offen ({budget.stop_label})"}


def _counts(outcomes: dict[int, str], labels: dict[str, str]) -> str:
    c = Counter(outcomes.values())
    return ", ".join(f"{labels.get(k, k)} {c[k]}" for k in labels if c[k]) or "keine"


def _model_line(role: str, m: Model, labels: dict[str, str]) -> str:
    price = (
        f", CHF {m.price.input:.2f}/{m.price.output:.2f} pro Mio. Tokens ein/aus" if m.price else ""
    )
    label = labels.get(m.key) or m.model
    return f"- {role}: `{m.key}` ({label}, `{m.model}`, Familie {m.family}{price})"


def summary_markdown(result: RunResult, settings: TextSettings, content: Path | None = None) -> str:
    """Zusammenfassung für den Pull Request: Mengen, Status je Geschäft, Kosten, Modelle."""
    content = content or store.CONTENT
    labels = {k: m.get("label", "") for k, m in settings.raw["models"].items()}
    b = result.budget
    generated_labels = _stop_labels(GENERATED_LABELS, b)
    sel = result.selection
    rows = []
    status: Counter = Counter()
    pub = publishable(sel, settings, content)
    direct_ids = {x["id"] for x in pub["publishable"]}
    corrected = fixed = follow_ups = ai_corrected = ai_fixed = confirmed = dismissed = 0
    for bid, src in sorted(sel.sources.items()):
        record = store.load(bid, content)
        if record is None:
            status["kein Text"] += 1
            note = generated_labels.get(result.generated.get(bid, ""), "")
            rows.append(
                f"| [{src.number or bid}]({src.url}) | – | – | – | – | {note or '–'} | nein |"
            )
            continue
        st = record["checks"]["status"]
        status[st] += 1
        if result.generated.get(bid) == "generated" and record["generated"].get("correction"):
            corrected += 1
            fixed += not rule_fails(record)
        ai = record["checks"].get("ai") or {}
        if result.checked.get(bid) == "checked":
            follow_ups += bool(ai.get("followUp"))
            confirmed += (ai.get("confirm") or {}).get("confirmed", 0)
            dismissed += len(ai.get("dismissed") or [])
            if record["generated"].get("aiCorrection"):
                ai_corrected += 1
                ai_fixed += not ai.get("findings")
        fails = sorted(
            {x["check"] for x in record["checks"].get("rules") or [] if x.get("level") == "fail"}
        )
        warns = sorted(
            {x["check"] for x in record["checks"].get("rules") or [] if x.get("level") == "warn"}
        )
        run_note = generated_labels.get(result.generated.get(bid, ""), "")
        direct = "ja" if bid in direct_ids else "nein"
        rows.append(
            f"| [{src.number or bid}]({src.url}) | {st} | {record['review']['status']} | "
            f"{', '.join(fails) or '–'} | {', '.join(warns) or '–'} | {run_note or '–'} | "
            f"{direct} |"
        )
    lines = [
        "## KI-Texte: Lauf",
        "",
        f"- Auswahl: {sel.label}, {len(sel.sources)} Geschäfte",
        _model_line("Schreiben", result.writer, labels),
        _model_line("Prüfen", result.checker, labels),
        f"- Texte: {_counts(result.generated, generated_labels)}",
        f"- KI-Prüfung: {_counts(result.checked, _stop_labels(CHECKED_LABELS, b))}"
        + (f", davon mit Nachfrage für fehlende Urteile {follow_ups}" if follow_ups else ""),
        *(
            [
                f"- Korrekturrunde (Regelbefunde fail): {corrected} Geschäfte korrigiert, danach "
                f"ohne Regelbefund fail {fixed}"
            ]
            if settings.correction_rounds
            else []
        ),
        *(
            [
                f"- Zweite Meinung zu Befunden der KI-Prüfung: bestätigt {confirmed}, "
                f"verworfen {dismissed}"
            ]
            if settings.check_confirm
            else []
        ),
        *(
            [
                f"- KI-Korrektur (KI-Befunde): {ai_corrected} Geschäfte korrigiert, "
                f"danach ohne KI-Befund {ai_fixed}"
            ]
            if settings.ai_correction_rounds
            else []
        ),
        *(
            [
                "- Neuschreiben gesperrter Textarten: "
                + (
                    _counts(result.rewritten, _stop_labels(REWRITE_LABELS, b))
                    if result.rewritten
                    else "keines"
                )
            ]
            if settings.rewrite_rounds or result.rewritten
            else []
        ),
        *(
            [
                "- Neu übersetzt nach Bearbeitung in de (fr und it auf Klick): "
                + _counts(result.translated, _stop_labels(TRANSLATE_LABELS, b))
            ]
            if result.translated
            else []
        ),
        *(f"  - {line}" for _, lines in sorted(result.translate_lines.items()) for line in lines),
        "- Status der Texte in der Auswahl: "
        + (
            ", ".join(f"{k} {status[k]}" for k in ("ok", "warn", "fail", "kein Text") if status[k])
            or "keine"
        ),
        f"- Kosten (geschätzt aus Tokens × Preis): {_chf(b.spent)}"
        + (f" von höchstens {_chf(b.max_chf)}" if b.max_chf is not None else ""),
        *(
            [
                "- Zeitdeckel: Frist "
                + datetime.fromtimestamp(b.deadline, UTC).strftime("%Y-%m-%d %H:%M")
                + f" UTC, Mittel {b.time_reserve() / 60:.1f} Min. aus "
                + f"{len(b.item_seconds)} Geschäft(en)"
            ]
            if b.deadline is not None
            else []
        ),
        f"- Konfiguration {settings.version}, Prompts {settings.prompt_version} "
        f"({settings.prompt_hash})",
    ]
    held: Counter = Counter(r for x in pub["withheld"] for r in x["reasons"])
    lines.append(
        f"- Direkt veröffentlichbar (K18): {len(pub['publishable'])} von {len(sel.sources)}"
        + (
            "; zurückgehalten wegen " + ", ".join(f"{k} {held[k]}" for k in sorted(held))
            if held
            else ""
        )
    )
    if b.estimated_calls:
        lines.append(
            f"- {b.estimated_calls} Aufrufe ohne Tokens vom Server, Kosten konservativ "
            "geschätzt (Zeichen der Anfrage, max_tokens)"
        )
    if b.reached:
        outcomes = (result.generated, result.checked, result.rewritten, result.translated)
        open_n = len({k for d in outcomes for k, v in d.items() if v == "budget"})
        lines += [
            "",
            f"**{b.stop_label} erreicht.** {open_n} Geschäfte offen. Der nächste Lauf mit "
            "derselben Auswahl schreibt nur Geschäfte, die noch keinen fehlerfreien Text "
            "dieses Modells zur aktuellen Quelle und Prompt-Version haben. Geschriebene, "
            "noch nicht KI-geprüfte Texte prüft er nur, ohne sie neu zu schreiben. Texte "
            "mit aktueller KI-Prüfung bleiben unverändert, ausser ihre gesperrten Textarten "
            "(einmal neu schreiben, docs/texte.md, Neuschreiben).",
        ]
    if result.translate_failed:
        lines += [
            "",
            "**Übersetzung auf Klick nicht fertig:** "
            + "; ".join(result.translate_failed)
            + ". Was fertig ist, ist gespeichert.",
        ]
    if result.error:
        lines += ["", f"**Abbruch wegen eines technischen Fehlers:** {result.error}"]
    lines += [
        "",
        "| Modell | Aufrufe | Tokens ein | Tokens aus | Kosten |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for key, c in sorted(b.per_model.items()):
        lines.append(
            f"| `{key}` | {c.calls} | {c.input_tokens} | {c.output_tokens} | {_chf(c.chf)} |"
        )
    if not b.per_model:
        lines.append("| – | 0 | 0 | 0 | CHF 0.0000 |")
    lines += [
        "",
        "`fail`: Die Textart mit dem Befund erscheint nicht auf der Website (Befund ohne "
        "Textart oder im Teaser: das ganze Geschäft), bis ein Lauf sie ohne Befund schreibt "
        "oder, bei einem weichen Befund, ein Mensch sie im Dashboard KI-Texte freigibt. "
        "`warn`: Hinweis für das Review. Methode: docs/texte.md.",
        "",
        "<details><summary>Status je Geschäft</summary>",
        "",
        "| Geschäft | Status | Review | Befunde fail | Hinweise warn | dieser Lauf | direkt |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        *rows,
        "",
        "</details>",
    ]
    return "\n".join(lines) + "\n"


def _uses_lms(model: Model, no_lms: bool) -> bool:
    return not no_lms and model.endpoint.name == "lmstudio"


def run(
    settings: TextSettings,
    selection: Selection,
    writer: Model,
    checker: Model,
    force: bool = False,
    no_lms: bool = False,
    replace_other_writer: bool = False,
    content: Path | None = None,
    regenerate: bool = False,
    rewrite: tuple[str, ...] | None = None,
    deadline: float | None = None,
    translate: tuple[str, ...] | None = None,
) -> RunResult:
    """Schreiben und KI-Prüfung pro Geschäft, dann Regelprüfung. Technische Fehler stehen
    in result.error.

    Erzwungene Läufe (Klick im Dashboard, docs/texte.md «Erzwungene Läufe»): regenerate
    schreibt jedes gewählte Geschäft von Grund auf neu (löscht review.kinds, review.status
    unreviewed, Verlauf bleibt); rewrite schreibt diese Textarten neu, soweit sie gesperrt und
    ohne Eingriff sind, auch wenn das Neuschreiben schon lief; translate übersetzt fr und it
    dieser Textarten aus der deutschen Fassung von Hand neu, soweit fällig, und prüft nur sie
    (_translate_each), sonst nichts; nicht fertige Aufträge stehen unter
    result.translate_failed.

    Pro Geschäft: Deckel mit Reserve prüfen, Texte schreiben, sofort mit dem zweiten Modell
    prüfen, bleibt eine Textart gesperrt, sie einmal neu schreiben (correction.rewrite, auch
    bei Texten früherer Läufe mit aktueller Prüfung), erst dann das nächste Geschäft. So hat
    jeder bezahlte Text seine KI-Prüfung, auch wenn der Deckel greift. Geschriebene, noch
    nicht KI-geprüfte Texte des schreibenden Modells (z. B. nach einem Abbruch) werden nur
    geprüft, nicht neu geschrieben. Texte anderer Modelle bleiben unverändert (ausser den
    Regelprüfungen), ihr Neuschreiben ist ein eigener Schritt.

    Seit texts.yaml 0.20.3 (Entscheide der Redaktion vom 17.12.2026): Wurde die Übersetzung
    ausgelassen (translation.skipped) und nennt untranslated_reason mit den heutigen Regeln
    keinen Grund mehr, holt der Lauf sie nach (translation_resumable, K43, nur Geschäft für
    Geschäft), danach KI-Prüfung wie bei jedem neuen Text. Ein Geschäft mit zu wenig amtlichem
    Text (error «nur N geprüfte Fakten», too_few_facts) bekommt keinen Auftrag, bis sich seine
    Quelle ändert (thin_source, K44).

    deadline (Unix-Sekunden): Zeitdeckel, kein neues Geschäft, wenn jetzt + Mittel der
    bisherigen Geschäftsdauern die Frist erreicht (budget.py). Ohne Frist kein Zeitdeckel.

    Ausnahme: Laufen beide Modelle in LM Studio (lokal, kostenlos) und lädt der Lauf sie
    selbst, wird zuerst alles geschrieben und dann alles geprüft, damit nur einmal pro
    Modell geladen wird, ohne Neuschreiben.
    """
    if writer.family == checker.family:
        raise SystemExit(
            f"Schreiben ({writer.key}) und Prüfen ({checker.key}) brauchen verschiedene "
            f"Modellfamilien, beide sind {writer.family}."
        )
    if regenerate and rewrite is not None:
        raise SystemExit("--regenerate nicht zusammen mit --rewrite")
    if translate is not None and (regenerate or rewrite is not None):
        raise SystemExit("--translate nicht zusammen mit --rewrite oder --regenerate")
    both_lms = _uses_lms(writer, no_lms) and _uses_lms(checker, no_lms)
    if both_lms and rewrite is not None:
        raise SystemExit("--rewrite braucht den Ablauf Geschäft für Geschäft (--no-lms)")
    if both_lms and translate is not None:
        raise SystemExit("--translate braucht den Ablauf Geschäft für Geschäft (--no-lms)")
    result = RunResult(selection, writer, checker, settings.new_budget(deadline))
    names = names_for(selection.snapshots, settings)
    try:
        if translate is not None:
            _translate_each(result, settings, no_lms, names, content, translate)
        elif both_lms:
            result.generated = generate_many(
                selection,
                settings,
                writer,
                result.budget,
                names,
                force=force,
                no_lms=no_lms,
                replace_other_writer=replace_other_writer,
                content=content,
                regenerate=regenerate,
            )
            result.checked = check_ai_many(
                selection,
                settings,
                checker,
                result.budget,
                names,
                no_lms=no_lms,
                only_writer=writer.key,
                content=content,
            )
        else:
            _run_each(
                result,
                settings,
                force,
                no_lms,
                replace_other_writer,
                names,
                content,
                regenerate,
                rewrite,
            )
        check_rules(selection, settings, names, content)
    except Exception as e:  # noqa: BLE001 – wird in der Zusammenfassung gemeldet, Exit ≠ 0
        result.error = error_message(e, [writer.endpoint, checker.endpoint])
    return result


def error_message(e: Exception, endpoints) -> str:
    """Meldung für Zusammenfassung und Exit: eigene Meldungen der Clients unverändert,
    sonst nur die Art des Fehlers. Einzelheiten nur ins Log, ohne Werte aus der Umgebung."""
    if isinstance(e, (EndpointError, ModelError, SetupError)):
        return f"{type(e).__name__}: {e}"
    log_detail(f"{type(e).__name__}: " + redact(str(e)[:300], endpoints))
    return f"{type(e).__name__} (Einzelheiten im Log des Laufs)"


def _run_each(
    result: RunResult,
    settings: TextSettings,
    force: bool,
    no_lms: bool,
    replace_other_writer: bool,
    names,
    content: Path | None,
    regenerate: bool = False,
    forced: tuple[str, ...] | None = None,
) -> None:
    """Schreiben und Prüfen Geschäft für Geschäft (siehe run)."""
    content = content or store.CONTENT
    writer, checker, budget = result.writer, result.checker, result.budget
    sources = sorted(result.selection.sources.items())
    clients: dict[str, tuple] = {}

    def client_for(model: Model) -> tuple:
        if model.key not in clients:
            if _uses_lms(model, no_lms):
                lms_load(model)
            clients[model.key] = (make_client(model.endpoint), model_info(model))
        return clients[model.key]

    waiting: list[Path] = []
    try:
        for i, (bid, src) in enumerate(sources, start=1):
            label = f"[{i}/{len(sources)}]"
            existing = store.load(bid, content)
            action = decide(
                existing, src, writer, settings, force, replace_other_writer, regenerate
            )
            if action == "source_changed":
                existing["review"]["status"] = "source_changed"
                store.write(existing, content)
                result.generated[bid] = result.checked[bid] = "source_changed"
                if forced is not None:
                    result.rewritten[bid] = "skipped"
                print(f"{src.number}: Quelle geändert, geprüfter Text bleibt (source_changed)")
                continue
            if action == "thin_source":
                # K44: kein Auftrag, bis sich die Quelle ändert (decide)
                result.generated[bid] = "thin_source"
                result.checked[bid] = "no_text"
                if forced is not None:
                    result.rewritten[bid] = "skipped"
                n = too_few_facts(existing, settings)
                print(f"{src.number}: zu wenig amtlicher Text ({n} geprüfte Fakten), kein Auftrag")
                continue
            write = action == "generate"
            # Nur neu schreiben: Text mit aktueller Prüfung oder nicht übersetzt (gesperrte
            # deutsche Fassung) und gesperrter Textart (rewrite_kinds)
            rewrite_only = False
            resume = False
            state = None
            if not write:
                result.generated[bid] = "skipped"
                state = _check_state(existing, src, checker, writer.key, settings=settings)
                wanted = settings.rewrite_rounds or forced is not None
                if state in ("current", "untranslated") and wanted:
                    # Heutige Regeln, wie nach dem Neuschreiben (sonst entscheiden alte Befunde)
                    apply_rule_checks(existing, settings, src, names)
                    rewrite_only = bool(rewrite_kinds(existing, settings, forced))
                if state == "untranslated" and not rewrite_only:
                    # K43: Grund der Auslassung mit den heutigen Regeln neu bewerten; ist er
                    # weg, Übersetzung nachholen, danach KI-Prüfung wie bei jedem neuen Text.
                    # Steht ein Neuschreiben an, übersetzt dieses danach alles (rewrite_record).
                    apply_rule_checks(existing, settings, src, names)
                    resume = translation_resumable(existing, settings, writer.key)
                if state and not rewrite_only and not resume:
                    result.checked[bid] = state
                    if forced is not None:
                        result.rewritten[bid] = "skipped"
                    continue
            if budget.exhausted():
                if write or resume:
                    result.generated[bid] = "budget"
                result.checked[bid] = state if rewrite_only else "budget"
                if rewrite_only:
                    result.rewritten[bid] = "budget"
                continue
            start = budget.start()
            record = existing
            if write:
                client, info = client_for(writer)
                outcome, record, paths = _write_one(
                    src,
                    settings,
                    writer,
                    client,
                    info,
                    budget,
                    names,
                    content,
                    label,
                    existing if regenerate else None,
                )
                result.generated[bid] = outcome
                waiting.extend(paths)
            elif resume:
                client, info = client_for(writer)
                outcome, record, paths = _resume_one(
                    src, existing, settings, writer, client, info, budget, names, content, label
                )
                result.generated[bid] = outcome
                waiting.extend(paths)
            state = state if rewrite_only else None
            state = state or _check_state(record, src, checker, writer.key, settings=settings)
            if state:
                result.checked[bid] = state
            else:
                client, info = client_for(checker)
                writer_client, _ = client_for(writer)
                result.checked[bid] = _check_one(
                    src,
                    record,
                    settings,
                    checker,
                    client,
                    info,
                    budget,
                    names,
                    content,
                    label,
                    writer,
                    writer_client,
                )
                record = store.load(bid, content)
            if record is not None and rewrite_kinds(record, settings, forced):
                if budget.exhausted():
                    result.rewritten[bid] = "budget"
                else:
                    client, info = client_for(checker)
                    writer_client, _ = client_for(writer)
                    result.rewritten[bid] = _rewrite_one(
                        src,
                        record,
                        settings,
                        writer,
                        writer_client,
                        checker,
                        client,
                        info,
                        budget,
                        names,
                        content,
                        label,
                        waiting,
                        forced,
                    )
                    if (
                        result.rewritten[bid] == "accepted"
                        and result.checked[bid] == "untranslated"
                    ):
                        # Danach übersetzt und geprüft (rewrite_record)
                        result.checked[bid] = "checked"
            elif forced is not None:
                result.rewritten[bid] = "skipped"
            budget.finish(start)
    finally:
        for client, _ in clients.values():
            client.close()
    n_open = len(
        {k for d in (result.checked, result.rewritten) for k, v in d.items() if v == "budget"}
    )
    if n_open:
        _stop_note(budget, n_open)
    if waiting:
        print(
            f"{len(waiting)} Aufträge offen in {waiting[0].parent}. Antworten nach answers/ "
            "legen und denselben Befehl wiederholen (Ablauf «chat», docs/texte-chat.md)."
        )


def translate_state(
    record: dict | None,
    src: BusinessSource,
    settings: TextSettings,
    checker: Model,
    kinds: tuple[str, ...],
) -> str | None:
    """Warum --translate bei einem Geschäft nichts tut, None = übersetzen: die Gründe aus
    checks.translate_blocked (no_text, source_changed, review_status, same_family) oder skipped
    (keine Textart mit Ziel, translate_targets). Dieselbe Regel liefert dem Dashboard
    kinds[K].translateDue (checks.translate_due): leer heisst kein Aufruf eines Modells."""
    state = translate_blocked(record, settings, src.hash(), checker.family)
    if state:
        return state
    if not translate_targets(record, settings, kinds)[0]:
        return "skipped"
    return None


def _translate_report(
    result: RunResult,
    bid: int,
    number: str,
    settings: TextSettings,
    kinds: tuple[str, ...],
    plan: tuple[dict, dict, dict],
    state: str,
    log: dict | None = None,
) -> None:
    """Ergebnis pro Auftrag (Textart, Sprache) für Zusammenfassung und Exit-Code: Zeilen unter
    result.translate_lines, nicht fertige Aufträge unter result.translate_failed. plan:
    translate_targets vor dem Lauf, state: Ausgang des Geschäfts oder ein Grund aus
    translate_state. Nur Nummer, Textart, Sprache und feste Bezeichnungen, nie Satztext."""
    targets, kept, skipped = plan
    base = settings.base_language
    stop = _stop_labels(TRANSLATE_LANG_LABELS, result.budget)
    lines = []
    for kind in (k for k in TEXT_KINDS if k in kinds):
        if state in ("no_text", "source_changed", "review_status", "same_family"):
            lines.append(f"{number} {kind}: nicht übersetzt ({TRANSLATE_LABELS[state]})")
            continue
        if kind not in targets:
            lines.append(f"{number} {kind}: nicht übersetzt ({skipped.get(kind, '–')})")
            continue
        taken = ((log or {}).get("languages") or {}).get(kind) or []
        unchecked = ((log or {}).get("unchecked") or {}).get(kind) or []
        parts = []
        for lang in (x for x in settings.languages if x != base):
            if state in ("budget", "pending") and lang in targets[kind]:
                code = state
            elif lang in taken:
                if not (log or {}).get("checker"):
                    code = "translated"
                else:
                    code = "unchecked" if lang in unchecked else "checked"
            elif lang in targets[kind]:
                code = "failed"
            elif lang in kept.get(kind, []):
                code = "kept"
            else:
                code = "current"
            parts.append(f"{lang} {stop[code]}")
            if code in TRANSLATE_FAILED:
                result.translate_failed.append(f"{number} {kind} {lang}: {stop[code]}")
        lines.append(f"{number} {kind}: {', '.join(parts)}")
    result.translate_lines[bid] = lines


def _translate_each(
    result: RunResult,
    settings: TextSettings,
    no_lms: bool,
    names,
    content: Path | None,
    kinds: tuple[str, ...],
) -> None:
    """Lauf mit --translate (Häkchen «fr und it danach neu übersetzen» im Dashboard): pro
    Geschäft fr und it der Textarten kinds aus der deutschen Fassung neu übersetzen und nur
    diese Sätze prüfen (generate.translate_after_edit). Kein Schreiben, kein Neuschreiben,
    keine KI-Prüfung in de. Kosten- und Zeitdeckel wie üblich, vor jedem Geschäft. Ohne
    fällige Sprache (translate_state) kein Aufruf eines Modells. Nach einem technischen Fehler
    wird gespeichert, was fertig ist, dann bricht der Lauf ab (result.error)."""
    content = content or store.CONTENT
    writer, checker, budget = result.writer, result.checker, result.budget
    sources = sorted(result.selection.sources.items())
    clients: dict[str, tuple] = {}

    def client_for(model: Model):
        if model.key not in clients:
            if _uses_lms(model, no_lms):
                lms_load(model)
            clients[model.key] = (make_client(model.endpoint), model_info(model))
        return clients[model.key][0]

    waiting: list[Path] = []
    try:
        for i, (bid, src) in enumerate(sources, start=1):
            label = f"[{i}/{len(sources)}]"
            number = src.number or str(bid)
            record = store.load(bid, content)
            result.generated[bid] = "skipped"
            state = translate_state(record, src, settings, checker, kinds)
            plan = translate_targets(record or {}, settings, kinds)
            if state:
                result.translated[bid] = state
                _translate_report(result, bid, number, settings, kinds, plan, state)
                why = TRANSLATE_LABELS[state]
                if state == "skipped":
                    why = "; ".join(f"{k}: {r}" for k, r in plan[2].items()) or why
                print(f"{label} {number}: nicht neu übersetzt ({why})")
                continue
            if budget.exhausted():
                result.translated[bid] = "budget"
                _translate_report(result, bid, number, settings, kinds, plan, "budget")
                continue
            start = budget.start()
            # Ohne bisherige KI-Prüfung (z. B. Texte aus dem Chat) prüft auch dieser Lauf nicht
            checks_ai = bool((record.get("checks") or {}).get("ai"))
            stop: EndpointError | None = None
            try:
                new, log = translate_after_edit(
                    src,
                    record,
                    settings,
                    writer,
                    client_for(writer),
                    checker,
                    client_for(checker) if checks_ai else None,
                    names,
                    kinds,
                )
            except AnswerPending as e:
                print(f"{label} {number}: Übersetzung wartet auf {len(e.paths)} Antwort(en)")
                waiting.extend(e.paths)
                result.translated[bid] = "pending"
                _translate_report(result, bid, number, settings, kinds, plan, "pending")
                budget.finish(start)
                continue
            except TranslationStopped as e:
                # Technischer Fehler: Fertiges speichern (bezahlt), dann abbrechen
                new, log, stop = e.record, e.log, e.cause
            used = log["usage"]["writer"].get("calls") or log["usage"]["checker"].get("calls")
            if log["languages"] or used:
                store.write(new, content)
            budget.add(writer, log["usage"]["writer"])
            budget.add(checker, log["usage"]["checker"])
            budget.finish(start)
            taken = log["languages"]
            unchecked = log.get("unchecked") or {}
            if log["usage"]["checker"].get("calls"):
                # KI-Prüfung der neuen Sätze lief (fr und it, nie de)
                checked_any = any(
                    lang not in unchecked.get(k, []) for k, langs in taken.items() for lang in langs
                )
                result.checked[bid] = "checked" if checked_any else "failed"
            missing = any(
                lang not in taken.get(k, []) for k, langs in plan[0].items() for lang in langs
            )
            if missing:
                outcome = "partial" if taken else "failed"
            else:
                outcome = "unchecked" if unchecked else "translated"
            result.translated[bid] = outcome
            _translate_report(result, bid, number, settings, kinds, plan, outcome, log)
            done = _pairs(taken) or "nichts"
            notes = [f"bleibt von Hand: {_pairs(log['kept'])}"] if log.get("kept") else []
            notes += [f"ohne KI-Prüfung: {_pairs(unchecked)}"] if unchecked else []
            notes += [f"{k}: {r}" for k, r in log.get("skipped", {}).items()]
            notes += [log["error"]] if log.get("error") else []
            check = "" if log.get("checker") else ", ohne KI-Prüfung (Text ohne bisherige)"
            print(
                f"{label} {number}: neu übersetzt {done}{check}"
                + (f" ({'; '.join(notes)})" if notes else "")
                + f", Status {new['checks']['status']}"
            )
            if stop is not None:
                raise stop
    finally:
        for client, _ in clients.values():
            client.close()
    n_open = sum(1 for v in result.translated.values() if v == "budget")
    if n_open:
        _stop_note(budget, n_open)
    if waiting:
        print(
            f"{len(waiting)} Aufträge offen in {waiting[0].parent}. Antworten nach answers/ "
            "legen und denselben Befehl wiederholen (Ablauf «chat», docs/texte-chat.md)."
        )


# Bedingungen für die direkte Veröffentlichung (K18), Reihenfolge der Gründe fest.
PUBLISH_REVIEW = ("unreviewed", "reviewed")


def publish_reasons(record: dict | None, src: BusinessSource, settings: TextSettings) -> list[str]:
    """Gründe, warum ein Text nicht direkt online darf; leer = darf (Regel: docs/texte.md,
    Direkte Veröffentlichung).

    Seit 0.19.5 (K37) hält ai_check_outdated nur zurück, wo die Freigabe pro Textart die
    KI-Prüfung verlangt: Eine Textart, die keine braucht und keine fällige Übersetzung ohne
    Freigabe von Hand hat (ai_waived), zählt weder für status_fail noch für
    ai_check_outdated."""
    if record is None or not record.get("texts"):
        return ["no_text"]
    reasons = []
    if record.get("error"):
        reasons.append("error")
    if (record.get("review") or {}).get("status") not in PUBLISH_REVIEW:
        reasons.append("review_status")
    if (record.get("source") or {}).get("hash") != src.hash():
        reasons.append("source_changed")
    checks = record.get("checks") or {}
    waived = {k for k in TEXT_KINDS if ai_waived(record, k, settings)}

    def waived_outdated(x: dict) -> bool:
        # ai_check_outdated an K: K braucht keine Prüfung; ohne Textart: keine Textart braucht sie
        if x.get("check") != AI_OUTDATED:
            return False
        kind = x.get("text")
        return kind in waived if kind in TEXT_KINDS else waived >= set(TEXT_KINDS)

    fails = fail_findings(record, settings)
    lifted = checks.get("status") == "fail" and fails and all(waived_outdated(x) for x in fails)
    if checks.get("status") not in ("ok", "warn") and not lifted:
        reasons.append("status_fail")
    ai = checks.get("ai")
    writer_family = ((record.get("generated") or {}).get("writer") or {}).get("family")
    if not ai:
        reasons.append("ai_check_missing")
    else:
        # Veraltet heisst: textsHash passt nicht, ausser die Prüfung ist nur für Textarten nicht
        # aktuell, die keine brauchen (mindestens eine)
        outdated = [k for k in TEXT_KINDS if not ai_current(record, k, settings)]
        if ai.get("textsHash") != texts_hash(record) and not (outdated and set(outdated) <= waived):
            reasons.append("ai_check_outdated")
        if not writer_family or (ai.get("model") or {}).get("family") == writer_family:
            reasons.append("ai_check_same_family")
        if ai.get("findings"):
            reasons.append("ai_findings")
    if any(x.get("check") == "missing_attribution" for x in checks.get("rules") or []):
        reasons.append("missing_attribution")
    return reasons


def _rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def publishable(selection: Selection, settings: TextSettings, content: Path | None = None) -> dict:
    """Maschinenlesbare Liste für die direkte Veröffentlichung (K18): welche Geschäfte der
    Auswahl direkt online dürfen und warum die übrigen zurückbleiben. Sortiert nach ID."""
    content = content or store.CONTENT
    ok, held = [], []
    for bid, src in sorted(selection.sources.items()):
        record = store.load(bid, content)
        item = {"id": bid, "number": src.number, "path": _rel(store.path_for(bid, content))}
        reasons = publish_reasons(record, src, settings)
        if reasons:
            held.append({**item, "reasons": reasons})
        else:
            ok.append(item)
    return {
        "rule": "K18, docs/texte.md (Direkte Veröffentlichung)",
        "configVersion": settings.version,
        "selection": selection.label,
        "publishable": ok,
        "withheld": held,
    }
