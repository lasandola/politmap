"""KI-Prüfung nur, wo sie sperren kann (config/texts.yaml 0.19.5, Entscheid K37).

Grundlage ist allein docs/texte.md: «Freigabe pro Textart» (A(K), S(K), Schritte 3 bis 5 mit
dem Beispiel), «Nachrechnung» (erster Punkt und der Punkt zu `checks.aiCheck` false), «Für den
Export» (`checks.status`), «KI-Prüfung pro Textart» und «Erzwungene Läufe» (Fehler). Die
Testdaten sind von Hand gebaut wie in tests/test_checks_texts.py; jeder Fall mit Fehler ist eine
Mutationsprobe (ein absichtlich falscher Export, der rot werden muss).
"""

from __future__ import annotations

import copy

import pytest
from test_checks_texts import (
    CFG,
    KINDS,
    LANGS,
    approved,
    errors,
    export_texts,
    report,
    rule,
    run,
    stored,
)

from checks.texts import needs_no_ai, stale_translations

WHERE = {kind: f"nr-5216: businesses[26.001].texts.{kind}" for kind in KINDS}
AI_WHERE = "nr-5216: businesses[26.001].texts.checks.aiCheck"
STATUS_WHERE = "nr-5216: businesses[26.001].texts.checks.status"
DE = {"date": "2026-12-16", "languages": ["de"]}


def step(action: str, kind: str | None = "summary", languages=("de",)) -> dict:
    """Eintrag in review.history (docs/texte.md, Freigabe von Hand), ohne Satztext."""
    out = {"date": "2026-12-17", "action": action, "languages": list(languages)}
    if kind is not None:
        out["kind"] = kind
    return out


EDITED = {**step("edited"), "sentences": [1]}
TRANSLATED = step("translated", languages=("fr", "it"))


def hand_de(history: list | None = None, rules=()) -> dict:
    """Beispiel der Doku zu Schritt 5: de der Zusammenfassung von Hand bearbeitet und gültig
    freigegeben, danach fr und it auf Klick neu übersetzt; die KI-Prüfung der neuen Sätze
    scheitert (checks.ai.unchecked, kindHashes.summary alt, ai_check_outdated an summary)."""
    file = stored("fail", [rule("ai_check_outdated", "summary"), *rules])
    ai = file["checks"]["ai"]
    ai["kindHashes"]["summary"] = "000000000000"  # Prüfung vor der Bearbeitung in de
    ai["unchecked"] = {"summary": ["fr", "it"]}
    file["review"]["kinds"] = {"summary": approved("summary", ("de",))}
    file["review"]["history"] = (
        [EDITED, step("approved"), TRANSLATED] if history is None else history
    )
    return file


def export(file: dict, withheld=(), status: str = "warn", kinds: object = None, **kw) -> dict:
    """Export der Datei; kinds None: review.kinds mit de für eine erschienene Zusammenfassung."""
    if kinds is None:
        kinds = None if "summary" in withheld else {"summary": DE}
    elif kinds == {}:
        kinds = None
    return report(export_texts(file, withheld=withheld, status=status, review_kinds=kinds, **kw))


# A(K) und S(K) nach der Doku -----------------------------------------------------------------


def test_blocking_languages_today_only_de():
    assert CFG["ai_check"]["blocking_languages"] == ["de"]


@pytest.mark.parametrize(
    ("blocking", "released", "expected"),
    [
        (["de"], ["de"], True),
        (["de"], ["fr", "it"], False),
        (["de", "fr"], ["de"], False),
        (None, ["de", "fr"], False),  # fehlt: alle Sprachen
        (None, ["de", "fr", "it"], True),
        ([], [], True),  # leere Liste: A(K) für jede Textart
    ],
)
def test_needs_no_ai_follows_doc(blocking, released, expected):
    """A(K): release.per_kind wahr und jede Sprache aus ai_check.blocking_languages in H(K)."""
    cfg = copy.deepcopy(CFG)
    if blocking is None:
        cfg["ai_check"].pop("blocking_languages")
    else:
        cfg["ai_check"]["blocking_languages"] = blocking
    assert needs_no_ai(cfg, {"summary": released}, "summary") is expected
    assert needs_no_ai(cfg, {"teaser": released}, "summary") is (blocking == [])
    cfg["release"]["per_kind"] = False
    assert needs_no_ai(cfg, {"summary": released}, "summary") is False


@pytest.mark.parametrize(
    ("history", "released", "expected"),
    [
        (None, [], []),  # ohne review.history leer
        ([], [], []),
        ([EDITED], [], ["fr", "it"]),
        ([EDITED], ["de"], ["fr", "it"]),
        ([EDITED, TRANSLATED], ["de"], []),
        ([EDITED, step("translated", languages=("it",))], ["de"], ["fr"]),
        ([EDITED, TRANSLATED, EDITED], ["de"], ["fr", "it"]),  # neue Bearbeitung danach
        ([TRANSLATED, EDITED], ["de"], ["fr", "it"]),  # Folge der Liste
        ([EDITED, step("regenerated", kind=None, languages=())], ["de"], []),
        ([EDITED, step("regenerated", kind="teaser")], ["de"], []),  # gleich welche Textart
        ([step("edited", languages=("fr",))], [], []),  # Bearbeitung ohne de
        ([step("edited", kind="teaser")], [], []),  # andere Textart
        ([EDITED, step("translated", kind="teaser", languages=LANGS[1:])], [], ["fr", "it"]),
        ([EDITED], ["de", "fr"], ["it"]),  # fr gültig von Hand freigegeben
        ([EDITED], list(LANGS), []),
        (["edited", None, 3, EDITED, ["translated"]], [], ["fr", "it"]),  # kein Objekt
        (
            [EDITED, step("approved", languages=LANGS), step("reset"), step("rejected")],
            [],
            ["fr", "it"],
        ),
        ([{**EDITED, "languages": "de"}], [], []),  # languages keine Liste: B nicht darunter
        ({"0": EDITED}, [], []),  # keine Liste: wie ohne Verlauf
    ],
)
def test_stale_translations_follow_doc(history, released, expected):
    """S(K): review.history in der Folge der Liste, «fällig» wie unter Erzwungene Läufe, ohne
    die Sprachen aus H(K), in der Folge der Konfiguration."""
    file = stored()
    if history is not None:
        file["review"]["history"] = history
    assert stale_translations(file, "summary", LANGS, {"summary": released}) == expected


def test_stale_translations_base_is_first_language():
    """B ist die erste Sprache unter languages, Zielsprachen alle übrigen."""
    file = stored()
    file["review"]["history"] = [step("edited", languages=("fr",))]
    assert stale_translations(file, "summary", ("fr", "de", "it"), {}) == ["de", "it"]
    assert stale_translations(file, "summary", LANGS, {}) == []


# de von Hand, fr und it neu übersetzt, KI-Prüfung fehlt oder veraltet -------------------------


def test_hand_de_translated_without_ai_check_is_shown(tmp_path):
    """Beispiel der Doku: A gilt, S ist leer, die Zusammenfassung erscheint in allen drei
    Sprachen; kein Befund. Status im Export warn, weil die Datei fail hat."""
    file = hand_de()
    assert errors(run(export(file), file, tmp_path)) == {}
    # Mutationsprobe: Status ok statt warn
    found = errors(run(export(file, status="ok"), file, tmp_path / "ok"))
    assert found == {"text_status": [STATUS_WHERE]}


def test_hand_de_without_ai_check_at_all_is_shown(tmp_path):
    """Eine KI-Prüfung fehlt ganz (checks.ai) in einer Textart mit A(K): kein Grund zur Sperre,
    die übrigen Textarten sind voll von Hand freigegeben."""
    file = hand_de()
    del file["checks"]["ai"]
    file["checks"]["rules"].append(rule("ai_check_missing", None, level="warn"))
    file["review"]["kinds"].update(teaser=approved("teaser"), summaryEasy=approved("summaryEasy"))
    full = {"date": "2026-12-16", "languages": list(LANGS)}
    kinds = {"teaser": full, "summary": DE, "summaryEasy": full}
    assert errors(run(export(file, kinds=kinds, ai=False), file, tmp_path)) == {}


@pytest.mark.parametrize(
    ("history", "stale"),
    [
        ([EDITED, step("approved")], "fr, it"),
        ([EDITED, step("approved"), step("translated", languages=("it",))], "fr"),
        ([EDITED, step("approved"), step("translated", languages=("fr",))], "it"),
        ([EDITED, TRANSLATED, EDITED, step("approved")], "fr, it"),
        ([TRANSLATED, EDITED, step("approved")], "fr, it"),
    ],
    ids=["nichts_übersetzt", "fr_fällig", "it_fällig", "neu_bearbeitet", "folge"],
)
def test_stale_target_language_shown_is_error(tmp_path, history, stale):
    """Fällige Zielsprache ohne Freigabe von Hand (S(K) nicht leer): Die Zusammenfassung ist
    gesperrt (translation_stale); erschienen ist das ein Fehler, gesperrt nicht."""
    file = hand_de(history)
    f = run(export(file), file, tmp_path)
    assert errors(f) == {"text_withheld": [WHERE["summary"]]}
    msg = f.errors()[0].message
    assert f"translation_stale ({stale}," in msg and "Satz" not in msg
    assert errors(run(export(file, withheld=("summary",)), file, tmp_path / "b")) == {}


def test_stale_language_released_by_hand_does_not_block(tmp_path):
    """fr fällig, aber gültig von Hand freigegeben: nicht in S(K), die Zusammenfassung erscheint."""
    file = hand_de([EDITED, step("approved"), step("translated", languages=("it",))])
    file["review"]["kinds"]["summary"] = approved("summary", ("de", "fr"))
    kinds = {"summary": {"date": "2026-12-16", "languages": ["de", "fr"]}}
    assert errors(run(export(file, kinds=kinds), file, tmp_path)) == {}


def test_current_ai_check_makes_stale_irrelevant(tmp_path):
    """Ist die Bedingung von Schritt 5 erfüllt (Prüfung aktuell, andere Familie), spielt S(K)
    keine Rolle (wie bisher)."""
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")])
    file["review"]["kinds"] = {"summary": approved("summary", ("de",))}
    file["review"]["history"] = [EDITED]  # S = [fr, it]
    assert errors(run(export(file), file, tmp_path)) == {}
    # Mutationsprobe: Prüfung für summary veraltet, dann sperrt S(K)
    file["checks"]["ai"]["kindHashes"]["summary"] = "000000000000"
    found = errors(run(export(file), file, tmp_path / "b"))
    assert found == {"text_withheld": [WHERE["summary"]]}


@pytest.mark.parametrize(
    "mutate",
    [
        lambda ai: ai["model"].__setitem__("family", "gemma"),
        lambda ai: ai["model"].pop("family"),
    ],
    ids=["gleiche_familie", "familie_unbekannt"],
)
def test_same_family_with_hand_de_needs_empty_stale(tmp_path, mutate):
    """Bedingung von Schritt 5 nicht erfüllt, weil die Familie gleich oder unbekannt ist: Mit
    A(K) sperrt nur S(K). Die übrigen Textarten sind voll von Hand freigegeben."""
    file = stored("fail", [rule("number_not_in_quotes", "summary", "de")])
    mutate(file["checks"]["ai"])
    file["review"]["kinds"] = {
        "teaser": approved("teaser"),
        "summary": approved("summary", ("de",)),
        "summaryEasy": approved("summaryEasy"),
    }
    full = {"date": "2026-12-16", "languages": list(LANGS)}
    kinds = {"teaser": full, "summary": DE, "summaryEasy": full}
    assert errors(run(export(file, kinds=kinds), file, tmp_path)) == {}
    file["review"]["history"] = [EDITED, step("translated", languages=("fr",))]
    found = errors(run(export(file, kinds=kinds), file, tmp_path / "b"))
    assert found == {"text_withheld": [WHERE["summary"]]}


# de nicht von Hand: wie bisher -------------------------------------------------------------


@pytest.mark.parametrize(
    ("mutate", "kinds"),
    [
        (lambda kinds: kinds["summary"]["hashes"].__setitem__("de", "000000000000"), {}),
        (
            lambda kinds: kinds.__setitem__("summary", approved("summary", ("fr", "it"))),
            {"summary": {"date": "2026-12-16", "languages": ["fr", "it"]}},
        ),
        (lambda kinds: kinds["summary"].__setitem__("status", "rejected"), {}),
    ],
    ids=["hash_de_alt", "nur_fr_it", "abgelehnt"],
)
def test_de_not_by_hand_outdated_check_blocks_as_before(tmp_path, mutate, kinds):
    """Ohne gültige Freigabe in de gilt A nicht: ai_check_outdated und Schritt 5 sperren in
    jeder Sprache wie bisher, auch mit leerem S(K)."""
    file = hand_de()
    mutate(file["review"]["kinds"])
    f = run(export(file, kinds=kinds), file, tmp_path)
    found = errors(f)
    assert WHERE["summary"] in found["text_withheld"]
    msg = next(x.message for x in f.errors() if x.where == WHERE["summary"])
    assert "ai_check_outdated" in msg and "translation_stale" not in msg
    ok = errors(run(export(file, withheld=("summary",)), file, tmp_path / "b"))
    assert ok == {}


def test_hard_outdated_is_lifted_too(tmp_path):
    """Gilt A(K), zählt ai_check_outdated nicht, gleich ob weich oder hart."""
    cfg = copy.deepcopy(CFG)
    cfg["review"]["hard_checks"].append("ai_check_outdated")
    file = hand_de()
    assert errors(run(export(file), file, tmp_path, cfg)) == {}
    file["review"]["kinds"]["summary"]["hashes"]["de"] = "000000000000"
    found = errors(run(export(file, kinds={}), file, tmp_path / "b", cfg))
    assert found == {"text_withheld": [WHERE["summary"]]}


@pytest.mark.parametrize(
    ("extra", "where"),
    [
        (rule("number_not_in_quotes", "summary", "fr"), ["summary"]),
        (rule("number_not_in_quotes", "summary"), ["summary"]),
        (rule("person_name", "summary", "de"), ["summary"]),
        (rule("missing_attribution", None), list(KINDS)),
        (rule("quote_not_found", None, "de"), list(KINDS)),
    ],
    ids=["weich_fr", "weich_ohne_lang", "hart_de", "weich_ohne_textart", "hart_ohne_textart"],
)
def test_other_findings_block_as_before(tmp_path, extra, where):
    """Alle übrigen Befunde sperren wie bisher, auch mit A(K)."""
    file = hand_de(rules=[extra])
    found = errors(run(export(file), file, tmp_path))
    assert found == {"text_withheld": [WHERE[kind] for kind in where]}


# Befund ohne Textart (ältere Prüfung ohne kindHashes) -----------------------------------------


def old_check(history: list | None = None) -> dict:
    """KI-Prüfung ohne kindHashes, textsHash passt nicht (Befund ai_check_outdated ohne
    Textart). Teaser und Zusammenfassung mit de von Hand, die einfache Sprache ohne Eingriff."""
    ai = {"model": {"family": "kimi"}, "findings": [], "textsHash": "000000000000"}
    file = stored("fail", [rule("ai_check_outdated", None)], ai=ai)
    file["review"]["kinds"] = {
        "teaser": approved("teaser", ("de",)),
        "summary": approved("summary", ("de",)),
    }
    if history is not None:
        file["review"]["history"] = history
    return file


OLD_KINDS = {"teaser": DE, "summary": DE}


def test_outdated_without_kind_spares_hand_de(tmp_path):
    """ai_check_outdated ohne Textart sperrt keine Textart mit A(K); die einfache Sprache ohne
    Freigabe in de bleibt gesperrt wie bisher."""
    file = old_check()
    ok = export(file, withheld=("summaryEasy",), kinds=OLD_KINDS)
    assert errors(run(ok, file, tmp_path)) == {}
    # Mutationsprobe: die einfache Sprache erschienen
    shown = export(file, kinds=OLD_KINDS)
    assert errors(run(shown, file, tmp_path / "easy")) == {"text_withheld": [WHERE["summaryEasy"]]}
    # Mutationsprobe: Teaser ohne gültige Freigabe in de, dann erscheint nichts
    file["review"]["kinds"]["teaser"]["hashes"]["de"] = "000000000000"
    bad = export(file, withheld=("summaryEasy",), kinds={"summary": DE})
    assert errors(run(bad, file, tmp_path / "teaser")) == {"text_withheld": [WHERE["teaser"]]}


def test_outdated_without_kind_with_stale_translation_is_error(tmp_path):
    """Ohne kindHashes ist die Prüfung nicht aktuell, wenn die Datei ai_check_outdated ohne
    Textart hat: Mit fälliger Zielsprache sperrt S(K)."""
    file = old_check([EDITED, step("translated", languages=("fr",))])
    f = run(export(file, withheld=("summaryEasy",), kinds=OLD_KINDS), file, tmp_path)
    assert errors(f) == {"text_withheld": [WHERE["summary"]]}
    assert "translation_stale (it," in f.errors()[0].message
    file["review"]["history"].append(step("translated", languages=("it",)))
    ok = export(file, withheld=("summaryEasy",), kinds=OLD_KINDS)
    assert errors(run(ok, file, tmp_path / "b")) == {}


# Ohne KI-Prüfung (checks.aiCheck false) -----------------------------------------------------


def no_ai_file(history: list | None = None) -> dict:
    """Ohne checks.ai, Datei fail mit Befund in der einfachen Sprache (gesperrt), Teaser und
    Zusammenfassung mit de von Hand."""
    file = stored("fail", [rule("number_not_in_quotes", "summaryEasy", "de")], ai={})
    file["review"]["kinds"] = {
        "teaser": approved("teaser", ("de",)),
        "summary": approved("summary", ("de",)),
    }
    if history is not None:
        file["review"]["history"] = history
    return file


def test_withheld_without_ai_check_excused_by_hand_de(tmp_path):
    """Gesperrte Textart ohne KI-Prüfung: erlaubt, wenn jede erschienene A(K) mit leerem S(K)
    erfüllt (oder voll von Hand freigegeben ist)."""
    file = no_ai_file([EDITED, TRANSLATED])
    rep = export(file, withheld=("summaryEasy",), kinds=OLD_KINDS, ai=False)
    assert errors(run(rep, file, tmp_path)) == {}
    f = run(rep, file, tmp_path / "ohne_rohdaten", names=None)
    assert f.items == []


@pytest.mark.parametrize(
    ("history", "teaser_hash", "expected"),
    [
        ([EDITED], None, [AI_WHERE, WHERE["summary"]]),
        (None, "000000000000", [AI_WHERE, WHERE["teaser"]]),
    ],
    ids=["summary_fällig", "teaser_ohne_de"],
)
def test_withheld_without_ai_check_needs_empty_stale(tmp_path, history, teaser_hash, expected):
    """Mutationsprobe: eine erschienene Textart mit fälliger Zielsprache oder ohne de von Hand:
    Die Sperre ohne KI-Prüfung ist nicht entschuldigt, und die Textart selbst ist gesperrt."""
    file = no_ai_file(history)
    kinds = OLD_KINDS
    if teaser_hash:
        file["review"]["kinds"]["teaser"]["hashes"]["de"] = teaser_hash
        kinds = {"summary": DE}
    rep = export(file, withheld=("summaryEasy",), kinds=kinds, ai=False)
    found = errors(run(rep, file, tmp_path))
    assert found == {"text_withheld": expected}
    # Ohne Rohdaten nur ein Hinweis für die Ausnahme, die Sperre der Textart bleibt ein Fehler
    f = run(rep, file, tmp_path / "ohne_rohdaten", names=None)
    assert errors(f) == {"text_withheld": expected[1:]}
    assert f.codes("warning") == {"text_withheld_unverified"}


# Export ohne fileHash (eingeschränkter Vergleich) ------------------------------------------


def test_without_file_hash_hand_de_counts(tmp_path):
    """Auch der eingeschränkte Vergleich prüft den ersten Punkt der Nachrechnung mit A(K) und
    S(K)."""
    file = hand_de()
    assert errors(run(export(file, kinds={}), file, tmp_path, file_hash=None)) == {}
    file = hand_de([EDITED, step("approved")])
    found = errors(run(export(file, kinds={}), file, tmp_path / "b", file_hash=None))
    assert found == {"text_withheld": [WHERE["summary"]]}
