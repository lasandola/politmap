"""Harte Regeln von Hand übersteuern (config/texts.yaml 0.19.0, Entscheid 16.12.2026, docs/texte.md
«Freigabe von Hand»): Freigaberegel, Entwurf (override), Dashboard und Export. Namen von
Ratsmitgliedern sind seit 0.22.0 (Entscheid vom 19.12.2026) ein Hinweis, der nie sperrt.

Testdaten ohne echte Namen: «Muster» ist ein erfundener Name aus den Rohdaten der Tests.
"""

import copy

import pytest

from pipeline.export.texts import BusinessTexts, export_record
from pipeline.texts import review, store
from pipeline.texts.checks import (
    finding_overridden,
    hand_overrides,
    lang_hash,
    member_matcher,
    names_for,
    release_state,
    rule_findings,
)
from pipeline.texts.source import member_name_sets
from tests.test_export_texts import SOURCE
from tests.test_texts_apply_draft import NAMED, NEW, TODAY, _apply, _draft, stored  # noqa: F401
from tests.test_texts_dashboard import _build, _entry, export  # noqa: F401
from tests.test_texts_hand import LANGS, SETTINGS, _approve, _checked, _hard, _settings, _soft
from tests.test_texts_run import api, raw  # noqa: F401
from tests.texts_fixtures import write_snapshot

pytestmark = pytest.mark.usefixtures("fixed_today")
BID = 20260001


def _override(record: dict, kind: str, overrides: dict, langs=LANGS) -> dict:
    """Gültige Freigabe von kind in langs mit overrides {Sprache: [Regeln]}."""
    _approve(record, kind, langs)
    record["review"]["kinds"][kind]["overrides"] = copy.deepcopy(overrides)
    return record


def _rule(check: str, kind=None, lang=None, sentence=None) -> dict:
    out = {"check": check, "level": "fail"}
    out |= {k: v for k, v in (("text", kind), ("lang", lang), ("sentence", sentence)) if v}
    return out | {"detail": "x"}


# Freigaberegel ----------------------------------------------------------------------------------


def test_override_lifts_only_the_named_check_and_language():
    base = _checked(rules=[_hard("summary", "de")])
    assert "summary" not in release_state(base, SETTINGS).released
    record = _override(copy.deepcopy(base), "summary", {"de": ["sentence_without_fact"]})
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert state.kinds["summary"].state == "hand"  # «hand» auch mit übersteuertem Befund
    assert state.kinds["summary"].langs == dict.fromkeys(LANGS, "hand")
    assert state.kinds["summary"].overrides == {"de": ["sentence_without_fact"]}
    assert state.kinds["summary"].findings == []
    # in einer anderen Sprache übersteuert: wirkt nicht für de
    other = _override(copy.deepcopy(base), "summary", {"fr": ["sentence_without_fact"]})
    assert release_state(other, SETTINGS).kinds["summary"].langs["de"] == "blocked"
    # eine andere Regel übersteuert: wirkt nicht
    wrong = _override(copy.deepcopy(base), "summary", {"de": ["fact_marker"]})
    assert "summary" not in release_state(wrong, SETTINGS).released
    # übersteuert, aber de nicht freigegeben: kein gültiges Übersteuern
    partial = _override(copy.deepcopy(base), "summary", {"de": ["sentence_without_fact"]}, ["fr"])
    assert hand_overrides(partial, "summary", SETTINGS) == {}
    assert release_state(partial, SETTINGS).kinds["summary"].langs["de"] == "blocked"
    # Befund an K ohne Sprache gilt für alle Sprachen: übersteuert erst in jeder
    nolang = _checked(rules=[_rule("wrong_language", "summary")])
    _override(nolang, "summary", {"de": ["wrong_language"], "fr": ["wrong_language"]})
    assert release_state(nolang, SETTINGS).kinds["summary"].langs["it"] == "blocked"
    nolang["review"]["kinds"]["summary"]["overrides"]["it"] = ["wrong_language"]
    assert "summary" in release_state(nolang, SETTINGS).released


def test_override_expires_with_the_text():
    over = {"de": ["unknown_fact", "sentence_without_fact"]}
    record = _override(_checked(rules=[_hard("summary", "de")]), "summary", over)
    assert "summary" in release_state(record, SETTINGS).released
    record["texts"]["de"]["summary"][0]["text"] = "Vom Modell geändert."
    assert hand_overrides(record, "summary", SETTINGS) == {}
    state = release_state(record, SETTINGS)
    assert state.kinds["summary"].langs["de"] == "blocked"
    assert state.kinds["summary"].hand == ["fr", "it"]


def test_new_hard_finding_of_another_check_blocks_again():
    record = _override(
        _checked(rules=[_hard("summary", "de")]), "summary", {"de": ["sentence_without_fact"]}
    )
    assert "summary" in release_state(record, SETTINGS).released
    record["checks"]["rules"].append(_rule("fact_marker", "summary", "de", 1))
    state = release_state(record, SETTINGS)
    assert "summary" not in state.released
    assert [x["check"] for x in state.kinds["summary"].findings] == ["fact_marker"]


def test_hard_finding_without_kind_needs_full_approval_with_override_everywhere():
    """Ohne Textart (synthetischer harter Befund): Eine Textart erscheint nur, wenn sie voll
    von Hand freigegeben ist und den check in jeder Sprache übersteuert."""
    every = {lang: ["unknown_fact"] for lang in LANGS}
    record = _checked(rules=[_rule("unknown_fact", lang="de")])
    for kind in ("teaser", "summary", "summaryEasy"):
        _override(record, kind, every)
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert all(state.kinds[k].state == "hand" for k in state.kinds)
    finding = record["checks"]["rules"][0]
    assert finding_overridden(record, finding, SETTINGS)
    # eine Sprache ohne Übersteuern in der einfachen Sprache: nur sie gesperrt
    record["review"]["kinds"]["summaryEasy"]["overrides"].pop("it")
    state = release_state(record, SETTINGS)
    assert state.released == ("teaser", "summary")
    assert set(state.kinds["summaryEasy"].langs.values()) == {"blocked"}
    assert not finding_overridden(record, finding, SETTINGS)
    # abgelehnte Textart zählt nicht mit
    record["review"]["kinds"]["summaryEasy"] = {"status": "rejected", "languages": [], "hashes": {}}
    assert finding_overridden(record, finding, SETTINGS)
    # übersteuert in allen Sprachen, aber nicht voll freigegeben: gesperrt
    partial = _checked(rules=[_rule("unknown_fact", lang="de")])
    _override(partial, "teaser", every, ["de", "fr"])
    assert release_state(partial, SETTINGS).released == ()


def test_missing_text_cannot_be_overridden():
    record = _checked()
    record["texts"]["it"]["summary"] = []
    record["checks"]["rules"] = [_rule("missing_text", "summary", "it")]
    record["checks"]["status"] = "fail"
    _override(record, "summary", {lang: ["missing_text"] for lang in LANGS})
    state = release_state(record, SETTINGS)
    assert state.kinds["summary"].langs["it"] == "missing"
    assert "summary" not in state.released


def test_file_overrides_of_fixed_checks_lift_nothing():
    """Eine Datei mit quote_not_found oder missing_text unter overrides (alt oder von Hand
    geändert): O(K, L) nennt sie nicht, sie heben nichts auf, nichts gilt als übersteuert."""
    every = {lang: ["quote_not_found", "fact_marker"] for lang in LANGS}
    record = _checked(rules=[_rule("quote_not_found", lang="de")])
    for kind in ("teaser", "summary", "summaryEasy"):
        _override(record, kind, every)
    assert hand_overrides(record, "summary", SETTINGS) == {lang: ["fact_marker"] for lang in LANGS}
    state = release_state(record, SETTINGS)
    assert state.released == ()
    assert all(
        state.kinds[k].overrides == {lang: ["fact_marker"] for lang in LANGS} for k in state.kinds
    )
    assert not finding_overridden(record, record["checks"]["rules"][0], SETTINGS)
    # quote_not_found an einer Textart, nur diese Regel unter overrides: kein Eintrag in O(K, L)
    at_kind = _override(
        _checked(rules=[_rule("quote_not_found", "summary", "de")]),
        "summary",
        {"de": ["quote_not_found"]},
    )
    assert hand_overrides(at_kind, "summary", SETTINGS) == {}
    assert release_state(at_kind, SETTINGS).kinds["summary"].langs["de"] == "blocked"
    # veralteter Befund missing_text, obwohl die Sprache Sätze hat: bleibt gesperrt
    stale = _override(
        _checked(rules=[_rule("missing_text", "summary", "de")]),
        "summary",
        {lang: ["missing_text"] for lang in LANGS},
    )
    assert hand_overrides(stale, "summary", SETTINGS) == {}
    assert release_state(stale, SETTINGS).kinds["summary"].langs["de"] == "blocked"
    assert not finding_overridden(stale, stale["checks"]["rules"][0], SETTINGS)


def test_soft_findings_and_rejection_stay_as_before():
    # weicher Befund: die Freigabe genügt, ohne Übersteuern
    soft = _approve(_checked([_soft("summary", "de")]), "summary", ["de"])
    assert "summary" in release_state(soft, SETTINGS).released
    assert not finding_overridden(soft, {**_soft(), "level": "fail"}, SETTINGS)
    # abgelehnt: overrides ohne Wirkung
    rejected = _override(
        _checked(rules=[_hard("summary", "de")]), "summary", {"de": ["sentence_without_fact"]}
    )
    rejected["review"]["kinds"]["summary"]["status"] = "rejected"
    assert hand_overrides(rejected, "summary", SETTINGS) == {}
    assert release_state(rejected, SETTINGS).kinds["summary"].state == "rejected"
    # ohne release.per_kind zählt keine Freigabe von Hand, also auch kein Übersteuern
    settings = _settings(lambda r: r["release"].update(per_kind=False))
    record = _override(
        _checked(rules=[_hard("summary", "de")]), "summary", {"de": ["sentence_without_fact"]}
    )
    assert release_state(record, settings).released == ()
    assert not finding_overridden(record, record["checks"]["rules"][0], settings)


def test_export_keeps_review_kinds_form():
    record = _override(
        _checked(rules=[_hard("summary", "de")]), "summary", {"de": ["sentence_without_fact"]}
    )
    out, reason = export_record(record, SOURCE)
    assert reason == "" and "withheld" not in out["checks"]
    assert out["checks"]["status"] == "warn"
    assert out["review"]["kinds"] == {"summary": {"date": "2026-12-16", "languages": list(LANGS)}}


# Entwurf ----------------------------------------------------------------------------------------


def _act(**action) -> dict:
    return {"businesses": {"1": {"base": "a" * 64, "actions": [action]}}}


def _approve_with(override, languages=("de", "fr")) -> dict:
    return _act(kind="summary", action="approve", languages=list(languages), override=override)


@pytest.mark.parametrize(
    "data, message",
    [
        (_approve_with([]), "override muss ein Objekt"),
        (_approve_with({}), "override muss ein Objekt"),
        (_approve_with({"rm": ["fact_marker"]}), "unbekannter Sprache"),
        (_approve_with({"it": ["fact_marker"]}), "override it ohne Freigabe"),
        (_approve_with({"de": []}), "braucht eine Liste"),
        (_approve_with({"de": "fact_marker"}), "braucht eine Liste"),
        (_approve_with({"de": ["ai_new_fact"]}), "nur harte Regeln"),
        # seit 0.22.0 ein Hinweis (warn), keine harte Regel mehr
        (_approve_with({"de": ["person_name"]}), "nur harte Regeln"),
        (_approve_with({"de": ["unbekannt"]}), "nur harte Regeln"),
        (_approve_with({"de": [1]}), "nur harte Regeln"),
        (_approve_with({"de": ["fact_marker", "fact_marker"]}), "doppelt"),
        (_approve_with({"de": ["quote_not_found"]}), "quote_not_found lässt sich nie"),
        (_approve_with({"fr": ["fact_marker", "missing_text"]}), "missing_text lässt sich nie"),
        (_act(kind="summary", action="reject", override={"de": ["fact_marker"]}),
         "reject ohne override"),
        (_act(kind="summary", action="reset", override={"de": ["fact_marker"]}),
         "reset ohne override"),
    ],
)  # fmt: skip
def test_invalid_override(data, message):
    with pytest.raises(review.DraftError, match=message) as e:
        review.parse(data, SETTINGS)
    # unbekannte Werte nicht in der (öffentlichen) Meldung
    assert "unbekannt'" not in str(e.value) and "'rm'" not in str(e.value)


def test_not_overridable_from_config():
    """review.not_overridable aus der Konfiguration, ohne Eintrag nur missing_text (wie vor dem
    Eintrag). Die Meldung nennt die übersteuerbaren Regeln, ohne die nie übersteuerbaren."""
    assert SETTINGS.not_overridable == ("missing_text", "quote_not_found")
    assert set(SETTINGS.not_overridable) <= set(SETTINGS.raw["review"]["hard_checks"])
    assert not SETTINGS.can_override("quote_not_found")
    assert not SETTINGS.can_override("ai_new_fact")  # weich
    assert not SETTINGS.can_override("person_name")  # seit 0.22.0 Hinweis
    assert SETTINGS.level("person_name") == "warn" and not SETTINGS.is_hard("person_name")
    assert SETTINGS.can_override("fact_marker")
    with pytest.raises(review.DraftError, match="nur harte Regeln") as e:
        review.parse(_approve_with({"de": ["unbekannt"]}), SETTINGS)
    assert "fact_marker" in str(e.value) and "quote_not_found" not in str(e.value)
    assert "person_name" not in str(e.value)
    without = _settings(lambda r: r["review"].pop("not_overridable"))
    assert without.not_overridable == ("missing_text",)
    parsed = review.parse(_approve_with({"de": ["quote_not_found"]}), without)
    assert parsed[1]["actions"][0]["override"] == {"de": ["quote_not_found"]}
    with pytest.raises(review.DraftError, match="missing_text lässt sich nie"):
        review.parse(_approve_with({"de": ["missing_text"]}), without)
    # ohne review.hard_checks ist jede Regel hart, die nie übersteuerbaren bleiben gesperrt
    every = _settings(lambda r: r["review"].pop("hard_checks"))
    assert every.can_override("ai_new_fact") and not every.can_override("missing_text")


def test_valid_override_form():
    parsed = review.parse(_approve_with({"fr": ["wrong_language", "fact_marker"]}), SETTINGS)
    assert parsed[1]["actions"][0]["override"] == {"fr": ["wrong_language", "fact_marker"]}


def _no_fact(lang="de", sentence=1) -> dict:
    """Bearbeitung: Satz ohne Beleg (harter Befund sentence_without_fact)."""
    return {"kind": "summary", "lang": lang, "sentence": sentence, "text": NEW, "facts": []}


def test_draft_with_override_releases_and_is_logged(stored):  # noqa: F811
    """Übersteuern mit Befund bleibt, ohne Befund fällt es weg (fact_marker: der bearbeitete Satz
    hat keine Belegmarke), ohne Fehler; die Freigabe bleibt."""
    content = stored["content"]
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": list(LANGS),
        "override": {"de": ["fact_marker", "sentence_without_fact"]},
    }
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[_no_fact()])})
    after = store.load(BID, content)
    entry = after["review"]["kinds"]["summary"]
    assert entry["overrides"] == {"de": ["sentence_without_fact"]}
    assert list(entry) == ["status", "date", "languages", "hashes", "overrides", "edited"]
    assert entry["edited"] == ["de"] and entry["languages"] == list(LANGS)
    assert after["review"]["history"][-1] == {
        "date": TODAY,
        "kind": "summary",
        "action": "approved",
        "languages": ["de", "fr", "it"],
        "overridden": {"de": ["sentence_without_fact"]},
    }
    found = [x for x in after["checks"]["rules"] if x["check"] == "sentence_without_fact"]
    assert [(x["text"], x["lang"]) for x in found] == [("summary", "de")]
    state = release_state(after, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert state.kinds["summary"].state == "hand"
    md = review.summary_markdown(result)
    assert "Harte Regeln von Hand übersteuert" in md
    assert "- 26.999 summary de: sentence_without_fact\n" in md
    assert "Übersteuern ohne Befund, nicht übernommen: 26.999 summary de: fact_marker\n" in md
    assert "26.999: sentence_without_fact (Satz ohne Beleg), summary, de, übersteuert" in md
    assert NEW not in md
    assert review.commit_lines(result)[-2:] == [
        "26.999 summary: freigegeben (de, fr, it), übersteuert de: sentence_without_fact",
        "Übersteuern ohne Befund, nicht übernommen: 26.999 summary de: fact_marker",
    ]


def test_override_is_replaced_dropped_and_removed(stored):  # noqa: F811
    content = stored["content"]
    every = {lang: ["sentence_without_fact"] for lang in LANGS}
    edits = [_no_fact(lang) for lang in LANGS]
    approve = {"kind": "summary", "action": "approve", "languages": list(LANGS), "override": every}
    _apply(stored, {BID: _draft(content, actions=[approve], edits=edits)})
    record = store.load(BID, content)
    assert record["review"]["kinds"]["summary"]["overrides"] == every
    # gleicher Entwurf noch einmal ohne Bearbeitung: keine Änderung
    path = store.path_for(BID, content)
    digest = store.file_hash(path)
    approve_again = {**approve, "override": {"fr": ["sentence_without_fact"]}, "languages": ["fr"]}
    result = _apply(stored, {BID: _draft(content, actions=[approve_again])})
    assert result.changes == [] and store.file_hash(path) == digest
    # neue Freigabe von fr ohne override: ersetzt (entfernt) es nur für fr
    plain = {"kind": "summary", "action": "approve", "languages": ["fr"]}
    result = _apply(stored, {BID: _draft(content, actions=[plain])})
    record = store.load(BID, content)
    assert record["review"]["kinds"]["summary"]["overrides"] == {
        "de": ["sentence_without_fact"],
        "it": ["sentence_without_fact"],
    }
    assert record["review"]["history"][-1]["languages"] == ["fr"]
    assert "overridden" not in record["review"]["history"][-1]
    assert [c.action for c in result.changes] == ["approve"]
    assert "summary" not in release_state(record, SETTINGS).released  # fr wieder gesperrt
    # Bearbeitung von it ohne neue Freigabe mit override: verfällt für it, de bleibt
    edit = {"kind": "summary", "lang": "it", "sentence": 2, "text": "Senza prova.", "facts": []}
    _apply(stored, {BID: _draft(content, edits=[edit])})
    record = store.load(BID, content)
    assert record["review"]["kinds"]["summary"]["overrides"] == {"de": ["sentence_without_fact"]}
    assert record["review"]["kinds"]["summary"]["languages"] == list(LANGS)
    # Ablehnen entfernt overrides, Eingriff aufheben den ganzen Eintrag
    _apply(stored, {BID: _draft(content, actions=[{"kind": "summary", "action": "reject"}])})
    entry = store.load(BID, content)["review"]["kinds"]["summary"]
    assert entry["status"] == "rejected" and "overrides" not in entry
    _apply(stored, {BID: _draft(content, actions=[approve])})
    assert store.load(BID, content)["review"]["kinds"]["summary"]["overrides"] == every
    _apply(stored, {BID: _draft(content, actions=[{"kind": "summary", "action": "reset"}])})
    assert "summary" not in (store.load(BID, content)["review"].get("kinds") or {})


def test_edit_naming_a_member_is_taken_over_with_a_hint(stored):  # noqa: F811
    """Seit 0.22.0: Eine Bearbeitung, die ein Ratsmitglied nennt, wird ohne Übersteuern
    übernommen; person_name steht als Hinweis (warn) da und sperrt nichts."""
    content = stored["content"]
    named = {"kind": "summary", "lang": "de", "sentence": 1, "text": NAMED, "facts": ["f1"]}
    approve = {"kind": "summary", "action": "approve", "languages": list(LANGS)}
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})
    after = store.load(BID, content)
    found = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x["text"], x["lang"], x["sentence"], x["level"]) for x in found] == [
        ("summary", "de", 1, "warn")
    ]
    assert "Muster" not in str(found)
    assert "overrides" not in after["review"]["kinds"]["summary"]
    assert after["texts"]["de"]["summary"][0]["text"] == NAMED
    state = release_state(after, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert state.kinds["summary"].state == "hand"
    assert result.hard == [] and "person_name" not in review.summary_markdown(result)
    # Übersteuern von person_name ist ungültig (keine harte Regel)
    approve["override"] = {"de": ["person_name"]}
    with pytest.raises(review.DraftError, match="nur harte Regeln"):
        _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})


def test_override_without_finding_is_dropped(stored):  # noqa: F811
    """Übersteuern ohne Befund fällt beim Übernehmen weg, ohne Fehler; die Freigabe bleibt, der
    Verlauf nennt kein overridden, die Zusammenfassung eine Zeile ohne Satztext."""
    content = stored["content"]
    approve = {
        "kind": "teaser",
        "action": "approve",
        "languages": ["de", "fr"],
        "override": {"de": ["unknown_fact"], "fr": ["wrong_language", "fact_marker"]},
    }
    result = _apply(stored, {BID: _draft(content, actions=[approve])})
    after = store.load(BID, content)
    entry = after["review"]["kinds"]["teaser"]
    assert entry["status"] == "approved" and entry["languages"] == ["de", "fr"]
    assert "overrides" not in entry
    assert after["review"]["history"][-1] == {
        "date": TODAY,
        "kind": "teaser",
        "action": "approved",
        "languages": ["de", "fr"],
    }
    assert [c.overridden for c in result.changes] == [{}]
    line = (
        "Übersteuern ohne Befund, nicht übernommen: 26.999 teaser de: unknown_fact; "
        "26.999 teaser fr: fact_marker, wrong_language"
    )
    md = review.summary_markdown(result)
    assert line in md and "Harte Regeln von Hand übersteuert" not in md
    assert review.commit_lines(result) == ["26.999 teaser: freigegeben (de, fr)", line]
    # dieselbe Freigabe noch einmal: keine Änderung, das Verlangte steht trotzdem da
    path = store.path_for(BID, content)
    digest = store.file_hash(path)
    result = _apply(stored, {BID: _draft(content, actions=[approve])})
    assert result.changes == [] and store.file_hash(path) == digest
    md = review.summary_markdown(result)
    assert "Keine Änderung" in md and line in md


def test_override_kept_only_where_the_finding_applies(stored):  # noqa: F811
    """Ein Befund an K mit lang L zählt nur für (K, L), an K ohne lang für jede Sprache."""
    content = stored["content"]
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": list(LANGS),
        "override": {lang: ["sentence_without_fact"] for lang in LANGS},
    }
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[_no_fact("fr")])})
    entry = store.load(BID, content)["review"]["kinds"]["summary"]
    assert entry["overrides"] == {"fr": ["sentence_without_fact"]}
    assert result.dropped == [
        "26.999 summary de: sentence_without_fact",
        "26.999 summary it: sentence_without_fact",
    ]


def test_name_in_a_fact_is_a_hint_without_kind(stored):  # noqa: F811
    """person_name in einem Fakt (ohne Textart, lang de): seit 0.22.0 ein Hinweis, der keine
    Textart sperrt; eine Freigabe braucht kein Übersteuern."""
    content = stored["content"]
    record = store.load(BID, content)
    record["facts"][0]["statement"] = NAMED
    store.write(record, content)
    actions = [
        {"kind": kind, "action": "approve", "languages": list(LANGS)}
        for kind in ("teaser", "summary", "summaryEasy")
    ]
    result = _apply(stored, {BID: _draft(content, actions=actions)})
    after = store.load(BID, content)
    named = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x.get("text"), x.get("lang"), x["level"]) for x in named] == [(None, "de", "warn")]
    assert result.dropped == []
    assert release_state(after, SETTINGS).released == ("teaser", "summary", "summaryEasy")
    assert not finding_overridden(after, named[0], SETTINGS)
    assert "Muster" not in review.summary_markdown(result)


def test_stale_override_of_kept_language_drops_when_rewritten(stored):  # noqa: F811
    """Eine früher gültig übersteuerte Sprache, deren Befund inzwischen fehlt, verliert ihr
    Übersteuern, sobald der Entwurf den Eintrag der Textart neu schreibt."""
    content = stored["content"]
    record = store.load(BID, content)
    _override(record, "summary", {"de": ["unknown_fact"]}, ["de"])
    store.write(record, content)
    approve = {"kind": "summary", "action": "approve", "languages": ["fr"]}
    result = _apply(stored, {BID: _draft(content, actions=[approve])})
    entry = store.load(BID, content)["review"]["kinds"]["summary"]
    assert entry["languages"] == ["de", "fr"] and "overrides" not in entry
    assert result.dropped == ["26.999 summary de: unknown_fact"]


def test_new_hard_finding_in_the_same_edit_still_blocks(stored):  # noqa: F811
    """Satz mit Namen und ohne Beleg in der fr-Fassung: übernommen, sentence_without_fact
    (harte Regel) sperrt die Sprache, person_name ist nur ein Hinweis."""
    content = stored["content"]
    named = {"kind": "summary", "lang": "fr", "sentence": 1, "text": NAMED, "facts": []}
    approve = {"kind": "summary", "action": "approve", "languages": ["fr"]}
    _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})
    after = store.load(BID, content)
    state = release_state(after, SETTINGS)
    assert state.kinds["summary"].langs["fr"] == "blocked"
    fr = [x["check"] for x in state.kinds["summary"].findings if x.get("lang") == "fr"]
    assert fr == ["sentence_without_fact"]
    hint = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x["lang"], x["level"]) for x in hint] == [("fr", "warn")]


# Dashboard --------------------------------------------------------------------------------------


def test_dashboard_marks_overridden_findings(stored, export):  # noqa: F811
    content = stored["content"]
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": list(LANGS),
        "override": {"de": ["sentence_without_fact"]},
    }
    _apply(stored, {BID: _draft(content, actions=[approve], edits=[_no_fact()])})
    b = _entry(_build(stored, export), BID)
    summary = b["kinds"]["summary"]
    assert summary["state"] == "hand" and summary["why"] == []
    assert summary["langs"] == dict.fromkeys(LANGS, "hand")
    assert summary["overridden"] == {"de": ["sentence_without_fact"]}
    assert b["kinds"]["teaser"]["overridden"] == {}
    hard = [f for f in b["findings"] if f["check"] == "sentence_without_fact"]
    assert hard and all(f["hard"] and f["overridden"] for f in hard)
    assert all(f["overridden"] is False for f in b["findings"] if f["check"] != hard[0]["check"])
    assert b["history"][-1]["what"] == "freigegeben"
    assert b["history"][-1]["detail"] == (
        "Zusammenfassung: de, fr, it · übersteuert: de Satz ohne Beleg"
    )
    # Text geändert (Modell): das Übersteuern gilt nicht mehr
    record = store.load(BID, content)
    record["texts"]["de"]["summary"][0]["text"] = "Vom Modell geändert."
    store.write(record, content)
    b = _entry(_build(stored, export), BID)
    assert b["kinds"]["summary"]["overridden"] == {}
    assert b["kinds"]["summary"]["langs"]["de"] == "gesperrt"
    assert not any(f["overridden"] for f in b["findings"])


def test_dashboard_never_shows_fixed_checks_as_overridden(stored, export):  # noqa: F811
    """Datei mit quote_not_found unter overrides und im Verlauf (von Hand geändert): Das
    Dashboard nennt es weder unter kinds[K].overridden noch im Verlauf, der Befund ist nicht
    übersteuert."""
    content = stored["content"]
    record = store.load(BID, content)
    record["facts"][0]["quote"] = "Steht nicht im amtlichen Text."
    record["checks"]["rules"].append(
        {"check": "quote_not_found", "level": "fail", "lang": "de", "detail": "Zitat von f1"}
    )
    every = {lang: ["quote_not_found"] for lang in LANGS}
    for kind in ("teaser", "summary", "summaryEasy"):
        _override(record, kind, every)
    record["review"]["history"] = [
        {"date": TODAY, "kind": "summary", "action": "approved", "languages": list(LANGS),
         "overridden": every},
    ]  # fmt: skip
    store.write(record, content)
    data = _build(stored, export)
    assert data["notOverridable"] == ["missing_text", "quote_not_found"]
    b = _entry(data, BID)
    assert all(b["kinds"][k]["overridden"] == {} for k in b["kinds"])
    assert all(b["kinds"][k]["state"] == "gesperrt" for k in b["kinds"])
    quote = [f for f in b["findings"] if f["check"] == "quote_not_found"]
    assert quote and all(f["hard"] and not f["overridden"] for f in quote)
    assert b["history"][-1]["detail"] == "Zusammenfassung: de, fr, it"


def test_hand_overrides_ignore_malformed_entries():
    record = _checked(rules=[_hard("summary", "de")])
    _approve(record, "summary", LANGS)
    entry = record["review"]["kinds"]["summary"]
    for bad in ("fact_marker", ["de"], {"de": "sentence_without_fact"}, {"de": [1, None]}):
        entry["overrides"] = bad
        assert hand_overrides(record, "summary", SETTINGS) == {}
        assert "summary" not in release_state(record, SETTINGS).released
    entry["hashes"]["de"] = lang_hash(record, "summary", "de")
    entry["overrides"] = {"de": ["sentence_without_fact", 1]}
    assert hand_overrides(record, "summary", SETTINGS) == {"de": ["sentence_without_fact"]}


# Namen als Hinweis ------------------------------------------------------------------------------
# Erfundene Namen aus den Rohdaten der Tests (tests/texts_fixtures.py): Vorname «Anna»,
# Nachname «Muster». Seit 0.22.0 (Entscheid vom 19.12.2026) findet die Regel person_name Nachnamen
# und volle Namen wie bisher, meldet sie aber nur als Hinweis: Nichts davon sperrt.

FULL = "Laut Anna Muster soll das Gesetz gelten."
REVERSED = "Laut Muster Anna soll das Gesetz gelten."
NAMES = member_matcher({"Muster", "Beispiel"}, {"Anna Muster", "Muster Anna"})


def test_member_names_from_the_raw_data_like_the_recount(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    last, full = member_name_sets([folder])
    assert last == {"Muster", "Beispiel"}
    assert full == {"Anna Muster", "Muster Anna", "Beat Beispiel", "Beispiel Beat"}
    names = names_for([folder], SETTINGS)
    for text in (FULL, REVERSED, "Anna\u00a0Muster", "Anna Musters Antrag", "Anna Musterli"):
        assert names.full_name(text) and names.search(text)  # Teilstring
    assert names.search("Laut Muster soll") and not names.full_name("Laut Muster soll")
    assert not names.full_name("anna muster") and not names.full_name("")
    # person_name_ignore gilt nur für Nachnamen, nie für volle Namen
    ignoring = member_matcher(last, full, ["Muster"])
    assert not ignoring.search("Laut Muster soll") and ignoring.search(FULL)
    assert member_matcher(set(), set()) is None
    only_full = member_matcher({"Muster"}, full, ["Muster"])
    assert only_full is not None and only_full.last is None and only_full.search(REVERSED)


def test_rule_finding_for_a_name_is_a_hint_without_the_name():
    record = _checked()
    record["texts"]["de"]["summary"][0]["text"] = FULL
    record["facts"][0]["statement"] = REVERSED
    found = [x for x in rule_findings(record, SETTINGS, None, NAMES) if x["check"] == "person_name"]
    assert [(x.get("text"), x["lang"], x["level"]) for x in found] == [
        ("summary", "de", "warn"),
        (None, "de", "warn"),
    ]
    assert [x["detail"] for x in found] == [
        "Satz nennt ein Ratsmitglied mit Vor- und Nachnamen",
        "Fakt f1 nennt ein Ratsmitglied mit Vor- und Nachnamen",
    ]
    assert "Anna" not in str(found) and "Muster" not in str(found)
    # nur Nachname: ohne Zusatz
    record["texts"]["de"]["summary"][0]["text"] = "Laut Muster soll das Gesetz gelten."
    record["facts"][0]["statement"] = "s"
    found = [x for x in rule_findings(record, SETTINGS, None, NAMES) if x["check"] == "person_name"]
    assert [x["detail"] for x in found] == ["Satz nennt ein Ratsmitglied"]


def _named(text: str = FULL, kind: str = "summary", lang: str = "de") -> dict:
    """Satz 1 von kind in lang mit text und dem Hinweis person_name daran."""
    record = _checked()
    record["texts"][lang][kind][0]["text"] = text
    record["checks"]["rules"] = [
        {"check": "person_name", "level": "warn", "lang": lang, "text": kind, "sentence": 1,
         "detail": "Satz nennt ein Ratsmitglied mit Vor- und Nachnamen"},
    ]  # fmt: skip
    record["checks"]["status"] = "warn"
    return record


def test_names_never_block():
    """Voller Name in Satz, Teaser oder zitiertem Beleg: alles erscheint, mit und ohne
    Freigabe pro Textart, auch ohne gespeicherten Befund."""
    every = ("teaser", "summary", "summaryEasy")
    assert release_state(_named(), SETTINGS).released == every
    assert release_state(_named(kind="teaser"), SETTINGS).released == every
    quoted = _checked()
    quoted["facts"][0]["quote"] = "Antrag Anna Muster"
    quoted["texts"]["fr"]["summary"][1]["text"] = REVERSED
    assert release_state(quoted, SETTINGS).released == every
    whole = _settings(lambda cfg: cfg["release"].update(per_kind=False))
    assert release_state(_named(), whole).released == every
    # ein früheres Übersteuern von person_name hebt nichts auf und schadet nicht
    record = _override(_named(), "summary", {"de": ["person_name"]})
    assert release_state(record, SETTINGS).kinds["summary"].state == "hand"
    assert not finding_overridden(record, record["checks"]["rules"][0], SETTINGS)


def test_export_carries_names_with_the_hint():
    out, reason = export_record(_named(), SOURCE, settings=SETTINGS)
    assert reason == "" and "withheld" not in out["checks"]
    assert out["checks"]["status"] == "warn" and "person_name" in out["checks"]["warnings"]
    assert out["summary"]["de"][0]["text"] == FULL


def _file_with_full_name(stored) -> dict:  # noqa: F811
    """Datei, deren Beleg f1 (von den Sätzen genannt) in der Aussage einen vollen Namen nennt;
    Sätze und KI-Prüfung unverändert. Befunde mit den Rohdaten der Tests."""
    content = stored["content"]
    record = store.load(BID, content)
    record["facts"][0]["statement"] = FULL
    review.apply_rule_checks(record, SETTINGS, stored["sources"][BID], stored["names"])
    store.write(record, content)
    return record


def test_business_texts_keep_full_names(stored):  # noqa: F811
    """Der Name ändert nichts an dem, was erscheint (die Datei der Tests sperrt die
    Zusammenfassung wegen eines Befunds der KI-Prüfung, vorher wie nachher)."""
    before = BusinessTexts.load(stored["raw"], stored["content"]).texts[BID]
    record = _file_with_full_name(stored)
    hint = [x for x in record["checks"]["rules"] if x["check"] == "person_name"]
    assert hint and all(x["level"] == "warn" for x in hint)
    item = BusinessTexts.load(stored["raw"], stored["content"]).texts[BID]
    assert item["checks"].get("withheld") == before["checks"].get("withheld")
    assert "person_name" in item["checks"]["warnings"]
    assert {k: item[k] for k in ("teaser", "summary", "summaryEasy")} == {
        k: before[k] for k in ("teaser", "summary", "summaryEasy")
    }


def test_dashboard_shows_the_name_hint_without_blocking(stored, export):  # noqa: F811
    before = _entry(_build(stored, export), BID)
    _file_with_full_name(stored)
    b = _entry(_build(stored, export), BID)
    for kind in ("teaser", "summary", "summaryEasy"):
        assert "fullName" not in b["kinds"][kind]
        assert b["kinds"][kind]["langs"] == before["kinds"][kind]["langs"]
        assert "Name eines Ratsmitglieds" not in b["kinds"][kind]["why"]
    named = [f for f in b["findings"] if f["check"] == "person_name"]
    assert named and all(f["level"] == "warn" and not f["hard"] for f in named)
    assert all(not f["overridden"] for f in named)
    assert "Anna" not in str(named) and "Muster" not in str(named)


@pytest.mark.parametrize("text", [FULL, REVERSED])
def test_edit_with_a_full_name_is_taken_over(stored, text):  # noqa: F811
    """Bearbeitung mit vollem Namen, ohne Übersteuern: übernommen, Hinweis person_name."""
    content = stored["content"]
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": text, "facts": ["f1"]}
    approve = {"kind": "summary", "action": "approve", "languages": list(LANGS)}
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[edit])})
    after = store.load(BID, content)
    assert after["texts"]["de"]["summary"][0]["text"] == text
    hint = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x["text"], x["level"], x["detail"]) for x in hint] == [
        ("summary", "warn", "Satz nennt ein Ratsmitglied mit Vor- und Nachnamen")
    ]
    assert "summary" in release_state(after, SETTINGS).released
    md = review.summary_markdown(result) + " ".join(review.commit_lines(result))
    assert "Anna" not in md and "Gesetz" not in md


def test_apply_draft_without_names_still_takes_edits(stored):  # noqa: F811
    """Ohne Namen der Ratsmitglieder (Rohdaten ohne Einzelstimmen) nimmt apply-draft
    Bearbeitungen an; der Hinweis person_name bleibt dann wie zuletzt gerechnet."""
    content = stored["content"]
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NAMED, "facts": ["f1"]}
    parsed = review.parse({"businesses": {str(BID): _draft(content, edits=[edit])}}, SETTINGS)
    review.apply_draft(parsed, SETTINGS, stored["sources"], None, content)
    after = store.load(BID, content)
    assert after["texts"]["de"]["summary"][0]["text"] == NAMED
