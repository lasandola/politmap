"""Harte Regeln von Hand übersteuern (config/texts.yaml 0.19.0, Entscheid 16.12.2026, docs/texte.md
«Freigabe von Hand»): Freigaberegel, Entwurf (override), Namen-Regel, Dashboard und Export.

Testdaten ohne echte Namen: «Muster» ist ein erfundener Name aus den Rohdaten der Tests.
"""

import copy

import pytest

from pipeline.export.texts import BusinessTexts, export_record
from pipeline.texts import review, store
from pipeline.texts.checks import (
    finding_overridden,
    full_name_kinds,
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
    """Ohne Textart (z. B. person_name in einem Fakt): Eine Textart erscheint nur, wenn sie voll
    von Hand freigegeben ist und den check in jeder Sprache übersteuert."""
    every = {lang: ["person_name"] for lang in LANGS}
    record = _checked(rules=[_rule("person_name", lang="de")])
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
    partial = _checked(rules=[_rule("person_name", lang="de")])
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
    every = {lang: ["quote_not_found", "person_name"] for lang in LANGS}
    record = _checked(rules=[_rule("quote_not_found", lang="de")])
    for kind in ("teaser", "summary", "summaryEasy"):
        _override(record, kind, every)
    assert hand_overrides(record, "summary", SETTINGS) == {lang: ["person_name"] for lang in LANGS}
    state = release_state(record, SETTINGS)
    assert state.released == ()
    assert all(
        state.kinds[k].overrides == {lang: ["person_name"] for lang in LANGS} for k in state.kinds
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
        (_approve_with({"rm": ["person_name"]}), "unbekannter Sprache"),
        (_approve_with({"it": ["person_name"]}), "override it ohne Freigabe"),
        (_approve_with({"de": []}), "braucht eine Liste"),
        (_approve_with({"de": "person_name"}), "braucht eine Liste"),
        (_approve_with({"de": ["ai_new_fact"]}), "nur harte Regeln"),
        (_approve_with({"de": ["unbekannt"]}), "nur harte Regeln"),
        (_approve_with({"de": [1]}), "nur harte Regeln"),
        (_approve_with({"de": ["person_name", "person_name"]}), "doppelt"),
        (_approve_with({"de": ["quote_not_found"]}), "quote_not_found lässt sich nie"),
        (_approve_with({"fr": ["person_name", "missing_text"]}), "missing_text lässt sich nie"),
        (_act(kind="summary", action="reject", override={"de": ["person_name"]}),
         "reject ohne override"),
        (_act(kind="summary", action="reset", override={"de": ["person_name"]}),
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
    assert SETTINGS.can_override("person_name")
    with pytest.raises(review.DraftError, match="nur harte Regeln") as e:
        review.parse(_approve_with({"de": ["unbekannt"]}), SETTINGS)
    assert "person_name" in str(e.value) and "quote_not_found" not in str(e.value)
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
    parsed = review.parse(_approve_with({"fr": ["person_name", "fact_marker"]}), SETTINGS)
    assert parsed[1]["actions"][0]["override"] == {"fr": ["person_name", "fact_marker"]}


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


def test_edit_naming_a_member_needs_an_override(stored):  # noqa: F811
    """Neuer Befund person_name: ganzer Entwurf ungültig, ausser derselbe Entwurf gibt die
    Textart in dieser Sprache frei und übersteuert person_name."""
    content = stored["content"]
    path = store.path_for(BID, content)
    named = {"kind": "summary", "lang": "de", "sentence": 1, "text": NAMED, "facts": ["f1"]}
    for override in (None, {"fr": ["person_name"]}, {"de": ["fact_marker"]}):
        digest = store.file_hash(path)
        approve = {"kind": "summary", "action": "approve", "languages": ["de", "fr"]}
        if override:
            approve["override"] = override
        with pytest.raises(review.DraftError, match="summary de: Bearbeitung nennt vermutlich"):
            _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})
        assert store.file_hash(path) == digest
    # andere Textart mit override: hilft nicht
    teaser = {
        "kind": "teaser",
        "action": "approve",
        "languages": ["de"],
        "override": {"de": ["person_name"]},
    }
    with pytest.raises(review.DraftError, match="Bearbeitung nennt vermutlich"):
        _apply(stored, {BID: _draft(content, actions=[teaser], edits=[named])})
    # mit override person_name in de: übernommen, die Textart erscheint
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": list(LANGS),
        "override": {"de": ["person_name"]},
    }
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})
    after = store.load(BID, content)
    found = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x["text"], x["lang"], x["sentence"]) for x in found] == [("summary", "de", 1)]
    assert "Muster" not in str(found)
    assert after["review"]["kinds"]["summary"]["overrides"] == {"de": ["person_name"]}
    assert "summary" in release_state(after, SETTINGS).released
    md = review.summary_markdown(result)
    assert "26.999: person_name (Name eines Ratsmitglieds), summary, de, übersteuert" in md
    assert "Muster" not in md and "Muster" not in " ".join(review.commit_lines(result))
    # spätere Bearbeitung derselben Sprache ohne override: verfällt, sperrt wieder
    other = {"kind": "summary", "lang": "de", "sentence": 2, "text": NEW, "facts": ["f1"]}
    _apply(stored, {BID: _draft(content, edits=[other])})
    after = store.load(BID, content)
    assert "overrides" not in after["review"]["kinds"]["summary"]
    assert "summary" not in release_state(after, SETTINGS).released


def test_override_without_finding_is_dropped(stored):  # noqa: F811
    """Übersteuern ohne Befund fällt beim Übernehmen weg, ohne Fehler; die Freigabe bleibt, der
    Verlauf nennt kein overridden, die Zusammenfassung eine Zeile ohne Satztext."""
    content = stored["content"]
    approve = {
        "kind": "teaser",
        "action": "approve",
        "languages": ["de", "fr"],
        "override": {"de": ["person_name"], "fr": ["wrong_language", "fact_marker"]},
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
        "Übersteuern ohne Befund, nicht übernommen: 26.999 teaser de: person_name; "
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


def test_finding_without_kind_counts_for_every_kind_and_language(stored):  # noqa: F811
    """person_name in einem Fakt (ohne Textart, lang de): zählt als Befund für jede Textart in
    jeder Sprache, sonst liesse er sich nie übersteuern (Freigabe pro Textart, Schritt 4)."""
    content = stored["content"]
    record = store.load(BID, content)
    record["facts"][0]["statement"] = NAMED
    store.write(record, content)
    every = {lang: ["person_name"] for lang in LANGS}
    actions = [
        {"kind": kind, "action": "approve", "languages": list(LANGS), "override": every}
        for kind in ("teaser", "summary", "summaryEasy")
    ]
    result = _apply(stored, {BID: _draft(content, actions=actions)})
    after = store.load(BID, content)
    named = [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    assert [(x.get("text"), x.get("lang")) for x in named] == [(None, "de")]
    assert result.dropped == []
    for kind in ("teaser", "summary", "summaryEasy"):
        assert after["review"]["kinds"][kind]["overrides"] == every
    assert release_state(after, SETTINGS).released == ("teaser", "summary", "summaryEasy")
    assert finding_overridden(after, named[0], SETTINGS)
    assert "Muster" not in review.summary_markdown(result)


def test_stale_override_of_kept_language_drops_when_rewritten(stored):  # noqa: F811
    """Eine früher gültig übersteuerte Sprache, deren Befund inzwischen fehlt, verliert ihr
    Übersteuern, sobald der Entwurf den Eintrag der Textart neu schreibt."""
    content = stored["content"]
    record = store.load(BID, content)
    _override(record, "summary", {"de": ["person_name"]}, ["de"])
    store.write(record, content)
    approve = {"kind": "summary", "action": "approve", "languages": ["fr"]}
    result = _apply(stored, {BID: _draft(content, actions=[approve])})
    entry = store.load(BID, content)["review"]["kinds"]["summary"]
    assert entry["languages"] == ["de", "fr"] and "overrides" not in entry
    assert result.dropped == ["26.999 summary de: person_name"]


def test_new_hard_finding_in_the_same_edit_still_blocks(stored):  # noqa: F811
    """Satz mit Namen und ohne Beleg in der fr-Fassung, person_name übersteuert: übernommen,
    aber sentence_without_fact (andere harte Regel) sperrt die Sprache."""
    content = stored["content"]
    named = {"kind": "summary", "lang": "fr", "sentence": 1, "text": NAMED, "facts": []}
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": ["fr"],
        "override": {"fr": ["person_name"]},
    }
    _apply(stored, {BID: _draft(content, actions=[approve], edits=[named])})
    state = release_state(store.load(BID, content), SETTINGS)
    assert state.kinds["summary"].langs["fr"] == "blocked"
    fr = [x["check"] for x in state.kinds["summary"].findings if x.get("lang") == "fr"]
    assert fr == ["sentence_without_fact"]  # person_name übersteuert, Satz ohne Beleg nicht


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
    for bad in ("person_name", ["de"], {"de": "sentence_without_fact"}, {"de": [1, None]}):
        entry["overrides"] = bad
        assert hand_overrides(record, "summary", SETTINGS) == {}
        assert "summary" not in release_state(record, SETTINGS).released
    entry["hashes"]["de"] = lang_hash(record, "summary", "de")
    entry["overrides"] = {"de": ["sentence_without_fact", 1]}
    assert hand_overrides(record, "summary", SETTINGS) == {"de": ["sentence_without_fact"]}


# Volle Namen ------------------------------------------------------------------------------------
# Erfundene Namen aus den Rohdaten der Tests (tests/texts_fixtures.py): Vorname «Anna»,
# Nachname «Muster». Die Nachrechnung sucht «Vorname Nachname» und «Nachname Vorname» im ganzen
# Export; ein voller Name lässt sich darum nie übersteuern.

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
        assert names.full_name(text) and names.search(text)  # Teilstring, wie die Nachrechnung
    assert names.search("Laut Muster soll") and not names.full_name("Laut Muster soll")
    assert not names.full_name("anna muster") and not names.full_name("")
    # person_name_ignore gilt nur für Nachnamen, nie für volle Namen
    ignoring = member_matcher(last, full, ["Muster"])
    assert not ignoring.search("Laut Muster soll") and ignoring.search(FULL)
    assert member_matcher(set(), set()) is None
    only_full = member_matcher({"Muster"}, full, ["Muster"])
    assert only_full is not None and only_full.last is None and only_full.search(REVERSED)


def test_rule_finding_for_a_full_name_says_so_without_the_name():
    record = _checked()
    record["texts"]["de"]["summary"][0]["text"] = FULL
    record["facts"][0]["statement"] = REVERSED
    found = [x for x in rule_findings(record, SETTINGS, None, NAMES) if x["check"] == "person_name"]
    assert [(x.get("text"), x["lang"]) for x in found] == [("summary", "de"), (None, "de")]
    assert all("Vor- und Nachnamen" in x["detail"] for x in found)
    assert "Anna" not in str(found) and "Muster" not in str(found)
    # nur Nachname: Befund ohne den Zusatz (übersteuerbar)
    record["texts"]["de"]["summary"][0]["text"] = "Laut Muster soll das Gesetz gelten."
    record["facts"][0]["statement"] = "s"
    found = [x for x in rule_findings(record, SETTINGS, None, NAMES) if x["check"] == "person_name"]
    assert [x["detail"] for x in found] == ["Satz nennt ein Ratsmitglied"]


def _named(text: str = FULL, kind: str = "summary", lang: str = "de") -> dict:
    """Satz 1 von kind in lang mit text, Befund person_name daran und in lang übersteuert."""
    record = _checked(rules=[_rule("person_name", kind, lang, 1)])
    record["texts"][lang][kind][0]["text"] = text
    return _override(record, kind, {lang: ["person_name"]})


def test_release_state_never_lifts_a_full_name():
    record = _named()
    # ohne Namen (keine Rohdaten): nach der Datei übersteuert
    assert "summary" in release_state(record, SETTINGS).released
    state = release_state(record, SETTINGS, names=NAMES)
    assert state.released == ("teaser", "summaryEasy")
    summary = state.kinds["summary"]
    assert summary.langs == {"de": "blocked", "fr": "hand", "it": "hand"}
    assert summary.overrides == {} and [x["check"] for x in summary.findings] == ["person_name"]
    assert hand_overrides(record, "summary", SETTINGS) == {"de": ["person_name"]}
    assert hand_overrides(record, "summary", SETTINGS, names=NAMES) == {}
    finding = record["checks"]["rules"][0]
    assert finding_overridden(record, finding, SETTINGS)
    assert not finding_overridden(record, finding, SETTINGS, NAMES)
    # Nachname allein (Fehlalarm): Übersteuern gilt auch mit Namen
    alone = _named("Laut Muster soll das Gesetz gelten.")
    assert "summary" in release_state(alone, SETTINGS, names=NAMES).released
    assert full_name_kinds(alone, SETTINGS, NAMES) == set()
    # andere übersteuerte Regel derselben Sprache bleibt übersteuert
    both = _named()
    both["checks"]["rules"].append(_hard("summary", "de"))
    both["review"]["kinds"]["summary"]["overrides"]["de"].append("sentence_without_fact")
    assert hand_overrides(both, "summary", SETTINGS, names=NAMES) == {
        "de": ["sentence_without_fact"]
    }


def test_full_name_blocks_even_without_a_stored_finding():
    """Gespeicherte Befunde aus älteren Rohdaten (kein person_name): Mit Namen sperrt der volle
    Name trotzdem, im Teaser das ganze Geschäft, in einem zitierten Beleg jede Textart, die ihn
    nennt."""
    record = _checked()
    record["texts"]["fr"]["summary"][1]["text"] = REVERSED
    assert release_state(record, SETTINGS).released == ("teaser", "summary", "summaryEasy")
    state = release_state(record, SETTINGS, names=NAMES)
    assert state.released == ("teaser", "summaryEasy")
    assert state.kinds["summary"].langs["fr"] == "blocked"
    assert all("Muster" not in x["detail"] for x in state.kinds["summary"].findings)
    teaser = _checked()
    teaser["texts"]["it"]["teaser"][0]["text"] = FULL
    state = release_state(teaser, SETTINGS, names=NAMES)
    assert state.released == () and state.reason == "Prüfung fail im Teaser"
    quoted = _checked()
    quoted["facts"][0]["quote"] = "Antrag Anna Muster"
    assert full_name_kinds(quoted, SETTINGS, NAMES) == {
        (k, lang) for k in ("teaser", "summary", "summaryEasy") for lang in LANGS
    }
    assert release_state(quoted, SETTINGS, names=NAMES).released == ()
    # ein Beleg, den kein Satz nennt, erscheint nicht im Export und sperrt nichts
    uncited = _checked()
    uncited["facts"].append({"id": "f9", "field": "title", "lang": "de", "quote": FULL})
    assert release_state(uncited, SETTINGS, names=NAMES).released == (
        "teaser",
        "summary",
        "summaryEasy",
    )
    # ohne Freigabe pro Textart: ganz oder gar nicht
    whole = _settings(lambda cfg: cfg["release"].update(per_kind=False))
    assert release_state(record, whole, names=NAMES).released == ()


def test_export_never_carries_a_full_name():
    out, reason = export_record(_named(), SOURCE, settings=SETTINGS, names=NAMES)
    assert reason == "" and out["checks"]["withheld"] == ["summary"]
    assert out["checks"]["status"] == "warn" and all(out["summary"][x] == [] for x in LANGS)
    assert "Anna Muster" not in str(out)
    assert export_record(_named(), SOURCE, settings=SETTINGS)[0]["summary"]["de"]  # ohne Namen
    teaser = _named(kind="teaser")
    assert export_record(teaser, SOURCE, settings=SETTINGS, names=NAMES) == (
        None,
        "Prüfung fail im Teaser",
    )


def _file_with_full_name(stored) -> dict:  # noqa: F811
    """Datei, die schon ein Übersteuern person_name trägt, und deren Satz einen vollen Namen
    nennt (etwa weil die Rohdaten sich geändert haben); Freigabe gültig (Hash passt)."""
    content = stored["content"]
    record = store.load(BID, content)
    record["texts"]["de"]["summary"][0]["text"] = FULL
    _override(record, "summary", {"de": ["person_name"]})
    store.write(record, content)
    return record


def test_business_texts_use_the_names_of_the_raw_data(stored):  # noqa: F811
    _file_with_full_name(stored)
    texts = BusinessTexts.load(stored["raw"], stored["content"])
    item = texts.texts[BID]
    assert "summary" in item["checks"]["withheld"]
    assert "Anna Muster" not in str(item)


def test_dashboard_names_full_names_without_the_name(stored, export):  # noqa: F811
    _file_with_full_name(stored)
    b = _entry(_build(stored, export), BID)
    summary = b["kinds"]["summary"]
    assert summary["fullName"] == ["de"] and summary["langs"]["de"] == "gesperrt"
    assert "person_name" not in summary["overridden"].get("de", [])
    assert "Name eines Ratsmitglieds" in summary["why"]
    assert b["kinds"]["teaser"]["fullName"] == []
    named = [f for f in b["findings"] if f["check"] == "person_name"]
    assert all(not f["overridden"] for f in named)
    kinds = str(b["kinds"])
    assert "Anna" not in kinds and "Muster" not in kinds


@pytest.mark.parametrize("text", [FULL, REVERSED])
def test_override_never_covers_a_full_name(stored, text):  # noqa: F811
    """Bearbeitung mit vollem Namen und override person_name: ganzer Entwurf ungültig, keine
    Datei geändert, die Meldung nennt Geschäft, Textart und Sprache, nie Name oder Satz."""
    content = stored["content"]
    path = store.path_for(BID, content)
    digest = store.file_hash(path)
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": text, "facts": ["f1"]}
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": list(LANGS),
        "override": {"de": ["person_name"]},
    }
    with pytest.raises(review.DraftError) as e:
        _apply(stored, {BID: _draft(content, actions=[approve], edits=[edit])})
    message = str(e.value)
    assert message == (
        "26.999 summary de: Satz oder Beleg nennt ein Ratsmitglied mit Vor- und Nachnamen, "
        "person_name lässt sich nicht übersteuern, nicht übernommen"
    )
    assert "Anna" not in message and "Muster" not in message and "Gesetz" not in message
    assert store.file_hash(path) == digest
    # ohne override: wie bisher «Bearbeitung nennt vermutlich ein Ratsmitglied»
    del approve["override"]
    with pytest.raises(review.DraftError, match="summary de: Bearbeitung nennt vermutlich"):
        _apply(stored, {BID: _draft(content, actions=[approve], edits=[edit])})
    assert store.file_hash(path) == digest


def test_override_never_covers_a_full_name_in_a_cited_fact(stored):  # noqa: F811
    """Voller Name in der Aussage eines Belegs, den die Sätze nennen: Übersteuern in jeder
    Textart und Sprache ungültig, jede Stelle in der Meldung."""
    content = stored["content"]
    record = store.load(BID, content)
    record["facts"][0]["statement"] = FULL
    store.write(record, content)
    every = {lang: ["person_name"] for lang in LANGS}
    actions = [
        {"kind": kind, "action": "approve", "languages": list(LANGS), "override": every}
        for kind in ("teaser", "summary", "summaryEasy")
    ]
    cited = full_name_kinds(record, SETTINGS, stored["names"])
    assert cited
    with pytest.raises(review.DraftError) as e:
        _apply(stored, {BID: _draft(content, actions=actions)})
    order = [
        f"{kind} {lang}"
        for kind in ("teaser", "summary", "summaryEasy")
        for lang in LANGS
        if (kind, lang) in cited
    ]
    assert str(e.value) == "; ".join(
        f"26.999 {where}: Satz oder Beleg nennt ein Ratsmitglied mit Vor- und Nachnamen, "
        "person_name lässt sich nicht übersteuern, nicht übernommen"
        for where in order
    )
    assert "Muster" not in str(e.value)


def test_override_of_person_name_needs_the_names(stored):  # noqa: F811
    content = stored["content"]
    approve = {
        "kind": "summary",
        "action": "approve",
        "languages": ["de"],
        "override": {"de": ["person_name"]},
    }
    parsed = review.parse({"businesses": {str(BID): _draft(content, actions=[approve])}}, SETTINGS)
    with pytest.raises(review.DraftError, match="override person_name ohne Namen"):
        review.apply_draft(parsed, SETTINGS, stored["sources"], None, content)
