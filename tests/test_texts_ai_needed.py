"""KI-Prüfung nur, wo sie sperren kann (config/texts.yaml 0.19.5, Entscheid der Redaktion vom
17.12.2026, K37; docs/texte.md «Freigabe pro Textart», Schritt 5): Ist jede Sprache aus
ai_check.blocking_languages einer Textart gültig von Hand freigegeben, braucht sie keine aktuelle
KI-Prüfung, und ai_check_outdated sperrt sie nicht; an Stelle der Prüfung sperrt eine fällige
Übersetzung ohne Freigabe von Hand (translation_stale). Nur Attrappen, keine Kosten."""

import copy

from pipeline.export.texts import export_record
from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.checks import (
    ai_check_needed,
    ai_current,
    ai_waived,
    apply_rule_checks,
    release_state,
    stale_unapproved,
    unchecked_translations,
)
from tests.test_export_texts import SOURCE
from tests.test_texts_apply_draft import stored  # noqa: F401
from tests.test_texts_hand import LANGS, SETTINGS, _approve, _checked, _hard, _settings
from tests.test_texts_run import api, raw  # noqa: F401
from tests.test_texts_translate import BID, _dashboard_kind, _edit_de, _translate

KINDS = ("teaser", "summary", "summaryEasy")
EDITED_DE = {"kind": "summary", "action": "edited", "languages": ["de"]}
TRANSLATED = {"kind": "summary", "action": "translated", "languages": ["fr", "it"]}


def _translated(history=(EDITED_DE, TRANSLATED), approve=("de",), kind_hashes_=True) -> dict:
    """de der Zusammenfassung von Hand bearbeitet und freigegeben, fr und it danach neu
    übersetzt, die KI-Prüfung der neuen Sätze fehlt (kindHashes alt, checks.ai.unchecked)."""
    record = _checked(kind_hashes_=kind_hashes_)
    for lang, text in (("de", "Von Hand."), ("fr", "Nouveau."), ("it", "Nuovo.")):
        record["texts"][lang]["summary"][0]["text"] = text
    record["review"]["history"] = [dict(x) for x in history]
    if approve:
        _approve(record, "summary", approve)
    record["checks"]["ai"]["unchecked"] = {"summary": ["fr", "it"]}
    apply_rule_checks(record, SETTINGS)
    return record


def test_needed_follows_blocking_languages():
    record = _translated()
    assert not ai_check_needed(record, "summary", SETTINGS)
    assert ai_check_needed(record, "teaser", SETTINGS)
    # fr sperrt wieder: dann braucht es auch fr von Hand
    both = _settings(lambda r: r["ai_check"].update(blocking_languages=["de", "fr"]))
    assert ai_check_needed(record, "summary", both)
    _approve(record, "summary", ["de", "fr"])
    assert not ai_check_needed(record, "summary", both)
    # Ohne Sprache mit Sperre braucht keine Textart eine, ohne Freigabe pro Textart jede
    none = _settings(lambda r: r["ai_check"].update(blocking_languages=[]))
    assert not ai_check_needed(record, "teaser", none)
    flat = _settings(lambda r: r["release"].update(per_kind=False))
    assert ai_check_needed(record, "summary", flat)


def test_de_by_hand_with_unchecked_translation_appears_in_every_language():
    record = _translated()
    assert not ai_current(record, "summary", SETTINGS)
    assert unchecked_translations(record, SETTINGS) == {"summary": ["fr", "it"]}
    outdated = [x for x in record["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert [x.get("text") for x in outdated] == ["summary"]
    assert record["checks"]["status"] == "fail"
    state = release_state(record, SETTINGS)
    assert state.released == KINDS
    summary = state.kinds["summary"]
    assert summary.langs == {"de": "hand", "fr": "released", "it": "released"}
    assert summary.findings == [] and summary.reasons == [] and summary.stale == []
    out, reason = export_record(record, SOURCE)
    assert reason == "" and "withheld" not in out["checks"]
    assert all(out["summary"][lang] for lang in LANGS)
    assert out["checks"]["status"] == "warn"
    assert out["review"]["kinds"] == {"summary": {"date": "2026-12-16", "languages": ["de"]}}


def test_de_not_by_hand_stays_blocked():
    for approve in ((), ("fr", "it")):
        record = _translated(approve=approve)
        assert ai_check_needed(record, "summary", SETTINGS)
        state = release_state(record, SETTINGS)
        assert state.released == ("teaser", "summaryEasy")
        summary = state.kinds["summary"]
        assert summary.reasons == ["ai_check_outdated"]
        assert summary.langs == dict.fromkeys(LANGS, "blocked")


def test_stale_translation_blocks_in_place_of_the_check():
    """Wie vor 0.19.5 gesperrt, aber mit dem richtigen Grund: fr und it übersetzen noch die
    frühere deutsche Fassung (fällig wie bei --translate). Freigabe von Hand hebt es auf."""
    record = _translated(history=(EDITED_DE,))
    assert stale_unapproved(record, "summary", SETTINGS) == ["fr", "it"]
    assert not ai_waived(record, "summary", SETTINGS)
    state = release_state(record, SETTINGS)
    summary = state.kinds["summary"]
    assert "summary" not in state.released
    assert summary.reasons == ["translation_stale"] and summary.stale == ["fr", "it"]
    assert summary.langs == {"de": "hand", "fr": "blocked", "it": "blocked"}
    # Nur it fällig (Übersetzung in it gescheitert): nur it gesperrt
    partial = dict(TRANSLATED, languages=["fr"])
    record = _translated(history=(EDITED_DE, partial))
    summary = release_state(record, SETTINGS).kinds["summary"]
    assert summary.langs == {"de": "hand", "fr": "released", "it": "blocked"}
    _approve(record, "summary", ["de", "it"])
    assert "summary" in release_state(record, SETTINGS).released


def test_outdated_without_kind_spares_only_kinds_without_ai_need():
    """Ältere Prüfung ohne kindHashes: ai_check_outdated ohne Textart sperrt jede Textart, die
    eine KI-Prüfung braucht; ist das der Teaser, erscheint nichts."""
    record = _translated(kind_hashes_=False)
    outdated = [x for x in record["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert len(outdated) == 1 and "text" not in outdated[0]
    state = release_state(record, SETTINGS)
    assert state.released == () and state.reason == "Prüfung fail"
    assert state.kinds["summary"].findings == []
    assert state.kinds["summary"].langs == {"de": "hand", "fr": "released", "it": "released"}
    assert state.kinds["summary"].reasons == ["teaser_blocked"]
    assert [x["check"] for x in state.kinds["teaser"].findings] == ["ai_check_outdated"]
    _approve(record, "teaser", ["de"])
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary")
    assert state.kinds["summaryEasy"].reasons == ["ai_check_outdated"]


def test_hard_and_other_rules_still_block():
    record = _translated()
    record["checks"]["rules"].append(_hard("summary", "fr"))
    record["checks"]["status"] = "fail"
    summary = release_state(record, SETTINGS).kinds["summary"]
    assert summary.langs == {"de": "hand", "fr": "blocked", "it": "released"}
    assert [x["check"] for x in summary.findings] == ["sentence_without_fact"]
    # weiche Regel in fr (Zahlen zwischen den Sprachen), fr nicht von Hand: sperrt weiter
    record = _translated()
    differ = {"check": "numbers_differ_between_languages", "level": "fail", "text": "summary"}
    record["checks"]["rules"].append(differ | {"lang": "fr", "detail": "nur de: ['2']"})
    summary = release_state(record, SETTINGS).kinds["summary"]
    assert summary.langs["fr"] == "blocked" and summary.langs["it"] == "released"
    # harte Regel ohne Textart sperrt alles, auch was keine KI-Prüfung braucht
    record = _translated()
    record["checks"]["rules"].append({"check": "quote_not_found", "level": "fail", "lang": "de"})
    assert release_state(record, SETTINGS).released == ()


def test_teaser_without_ai_need_but_stale_blocks_everything():
    record = _translated()
    for lang, text in (("de", "Kurz von Hand."), ("fr", "Bref."), ("it", "Breve.")):
        record["texts"][lang]["teaser"][0]["text"] = text
    record["review"]["history"].append({"kind": "teaser", "action": "edited", "languages": ["de"]})
    _approve(record, "teaser", ["de"])
    apply_rule_checks(record, SETTINGS)
    state = release_state(record, SETTINGS)
    assert state.released == ()
    assert state.reason == "Prüfung fail, Übersetzung älter als die Bearbeitung in de (fr, it)"
    assert state.kinds["summary"].reasons == ["teaser_blocked"]
    assert export_record(record, SOURCE)[0] is None
    # nach der neuen Übersetzung erscheint alles, auch ohne KI-Prüfung der neuen Sätze
    record["review"]["history"].append(dict(TRANSLATED, kind="teaser"))
    assert release_state(record, SETTINGS).released == KINDS


def test_publishable_list_ignores_outdated_check_where_none_is_needed():
    """K18: Vorher hielt die Liste eine solche Datei mit status_fail und ai_check_outdated
    zurück, obwohl die Freigabe pro Textart alles zeigte."""
    record = _translated()
    assert runner.publish_reasons(record, SOURCE, SETTINGS) == []
    # de nicht von Hand oder Übersetzung fällig: zurück wie bisher
    held = ["status_fail", "ai_check_outdated"]
    assert runner.publish_reasons(_translated(approve=()), SOURCE, SETTINGS) == held
    stale = _translated(history=(EDITED_DE,))
    assert runner.publish_reasons(stale, SOURCE, SETTINGS) == held
    # ein weiterer Befund fail hält wie bisher zurück, ai_check_outdated nicht
    other = _translated()
    other["checks"]["rules"].append(_hard("summary", "fr"))
    assert runner.publish_reasons(other, SOURCE, SETTINGS) == ["status_fail"]
    # ohne kindHashes: nur, wenn keine Textart eine KI-Prüfung braucht
    flat = _translated(kind_hashes_=False)
    assert runner.publish_reasons(flat, SOURCE, SETTINGS) == held
    for kind in ("teaser", "summaryEasy"):
        _approve(flat, kind, ["de"])
    assert runner.publish_reasons(flat, SOURCE, SETTINGS) == []
    # textsHash passt nicht, obwohl jede Textart aktuell ist: zurück wie bisher
    odd = _checked()
    odd["checks"]["ai"]["textsHash"] = "anders"
    assert runner.publish_reasons(odd, SOURCE, SETTINGS) == ["ai_check_outdated"]


def test_translate_with_failed_check_appears_and_dashboard_says_why(api, stored, raw):  # noqa: F811
    """Ablauf wie im Betrieb: Bearbeitung in de, Übersetzung auf Klick, Prüfung in fr scheitert.
    Die Zusammenfassung erscheint in allen Sprachen; das Dashboard nennt vorher die fällige
    Übersetzung statt der KI-Prüfung. Das Nachprüfen holt ein normaler Lauf einmal nach
    (test_texts_translate.py, test_normal_run_catches_up_the_missing_check)."""
    content = stored["content"]
    _edit_de(stored)
    summary = _dashboard_kind(stored)
    assert summary["state"] == "gesperrt"
    assert "Übersetzung älter als die Bearbeitung in de (fr, it)" in summary["why"]
    assert "KI-Prüfung veraltet" not in summary["why"]
    _translate(api, raw, content, [], fail_check="fr")
    after = store.load(BID, content)
    assert after["checks"]["ai"]["unchecked"] == {"summary": ["fr"]}
    assert not ai_current(after, "summary", SETTINGS)
    state = release_state(after, SETTINGS)
    assert "summary" in state.released
    assert state.kinds["summary"].langs == {"de": "hand", "fr": "released", "it": "released"}
    src = stored["sources"][BID]
    out, reason = export_record(copy.deepcopy(after), src, names=stored["names"])
    assert reason == "" and all(out["summary"][lang] for lang in LANGS)
    summary = _dashboard_kind(stored)
    assert summary["state"] == "freigegeben" and summary["why"] == []
    # K18: ai_check_outdated hält nicht mehr zurück; der Befund der KI in de (vor der
    # Bearbeitung) hält wie bisher (status_fail, ai_findings)
    assert runner.publish_reasons(after, src, SETTINGS) == ["status_fail", "ai_findings"]


def test_history_languages_only_as_list():
    """Steht languages als Text statt als Liste, zählt der Eintrag wie leer (wie checks/)."""
    from pipeline.texts.checks import stale_languages

    settings = SETTINGS
    record = {
        "review": {
            "history": [
                {"kind": "summary", "action": "edited", "languages": ["de"]},
                {"kind": "summary", "action": "translated", "languages": "fr it"},
            ]
        }
    }
    assert stale_languages(record, "summary", settings) == ["fr", "it"]
    record["review"]["history"] = {"kind": "summary"}
    assert stale_languages(record, "summary", settings) == []


def test_empty_kind_hashes_are_not_current():
    """Ein leeres kindHashes gilt pro Textart und ist nicht aktuell (wie checks/)."""
    from pipeline.texts.checks import ai_current, texts_hash

    settings = SETTINGS
    record = {"texts": {"de": {"summary": [{"text": "Satz.", "facts": []}]}}}
    record["checks"] = {"ai": {"kindHashes": {}, "textsHash": texts_hash(record)}}
    assert not ai_current(record, "summary", settings)
    del record["checks"]["ai"]["kindHashes"]
    assert ai_current(record, "summary", settings)
