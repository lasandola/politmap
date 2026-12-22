"""Herkunft der Sätze und Kennzeichnung «von Menschen geschrieben» (config/texts.yaml 0.20.2,
docs/texte.md «Herkunft eines Satzes» und «Für den Export»): hand an Sätzen der Redaktion, keine
Herkunft an Sätzen eines Modells, kein Hash zählt hand, Export review.kinds[K].written und
translator. Nur erfundene Texte und Attrappen, keine Aufrufe nach aussen."""

import copy
import hashlib
import json

import pytest

from pipeline.export.texts import BusinessTexts, export_record
from pipeline.texts import review, store
from pipeline.texts import run as runner
from pipeline.texts.checks import (
    HAND_KEY,
    ai_current,
    hand_languages,
    kind_hash,
    lang_hash,
    last_translation,
    texts_hash,
    written_languages,
)
from pipeline.texts.generate import _replace, _set_translation
from pipeline.texts.settings import TEXT_KINDS
from pipeline.texts.source import find_snapshots
from tests.test_export_texts import SOURCE
from tests.test_export_texts import _record as _export_record
from tests.test_texts_content import RECORDS  # alle Dateien, einmal pro Testlauf gelesen
from tests.test_texts_hand_facts import (
    BID,
    EASY,
    SUMMARY,
    TEASER,
    TODAY,
    _apply_one,
    _edit,
    _fact,
    _hand_draft,
    _item,
    _source,
    _translate_server,
    _without_text,
    hand,  # noqa: F401
)
from tests.test_texts_rewrite import CHECKER, SETTINGS, WRITER
from tests.test_texts_run import _systems, api  # noqa: F401

pytestmark = pytest.mark.usefixtures("fixed_today")
KINDS = list(TEXT_KINDS)
LANGS = list(SETTINGS.languages)
LABELS = {k: m["label"] for k, m in SETTINGS.raw["models"].items() if m.get("label")}
OTHER = "Der Bund prüft danach die Berichte der Kantone."


# Herkunft beim Übernehmen eines Entwurfs


def _with_model_text():
    """Datei mit zwei Sätzen eines Modells in der deutschen Zusammenfassung, ohne error."""
    src = _source()
    record = _without_text(src)
    record.pop("error")
    record["texts"] = {
        "de": {"summary": [{"text": s, "facts": ["f1"]} for s in SUMMARY]},
    }
    return src, record


def test_hand_only_where_the_editors_wrote_the_text():
    src, record = _with_model_text()
    edits = [
        _edit("summary", 1, SUMMARY[0], ["f1", "n1"]),  # nur ein neuer Beleg
        _edit("summary", 2, OTHER, ["f1"]),  # anderer Text
        _edit("summary", 3, EASY[0], ["f1"]),  # angehängt
        _edit("teaser", 1, TEASER, ["f1"]),  # angehängt in einer Textart ohne Satz
    ]
    new, changes, _, _ = _apply_one(record, _item(edits, [_fact()]), src)
    assert new["texts"]["de"]["summary"] == [
        {"text": SUMMARY[0], "facts": ["f1", "f3"]},
        {"text": OTHER, "facts": ["f1"], "hand": True},
        {"text": EASY[0], "facts": ["f1"], "hand": True},
    ]
    assert new["texts"]["de"]["teaser"] == [{"text": TEASER, "facts": ["f1"], "hand": True}]
    assert [c.kind for c in changes if c.action == "edit"] == ["teaser", "summary"]


def test_hand_stays_when_only_the_facts_change_and_text_compares_trimmed():
    src, record = _with_model_text()
    record["texts"]["de"]["summary"][0]["text"] = f" {SUMMARY[0]} "
    record["texts"]["de"]["summary"][1][HAND_KEY] = True
    edits = [
        # Gleicher Text ohne Leerraum am Rand: bleibt ein Satz des Modells
        _edit("summary", 1, f"  {SUMMARY[0]}", ["f1"]),
        # Satz von Hand, nur ein anderer Beleg: bleibt von Hand
        _edit("summary", 2, SUMMARY[1], ["n1"]),
    ]
    new, _, _, _ = _apply_one(record, _item(edits, [_fact()]), src)
    assert new["texts"]["de"]["summary"] == [
        {"text": SUMMARY[0], "facts": ["f1"]},
        {"text": SUMMARY[1], "facts": ["f3"], "hand": True},
    ]
    # Derselbe Entwurf noch einmal: nichts ändert sich, kein Eintrag im Verlauf
    again, changes, _, _ = _apply_one(new, _item([_edit("summary", 2, SUMMARY[1], ["f3"])]), src)
    assert again["texts"] == new["texts"]
    assert not [c for c in changes if c.action == "edit"]


def test_hand_in_every_language_and_deleting_keeps_the_others():
    src, record = _with_model_text()
    record["texts"]["fr"] = {"summary": [{"text": "Phrase un.", "facts": ["f1"]}]}
    edits = [
        _edit("summary", 1, "Une autre phrase.", ["f1"], lang="fr"),
        {"kind": "summary", "lang": "de", "sentence": 1, "delete": True},
        _edit("summary", 3, OTHER, ["f1"]),
    ]
    new, _, _, _ = _apply_one(record, _item(edits), src)
    assert new["texts"]["fr"]["summary"] == [
        {"text": "Une autre phrase.", "facts": ["f1"], "hand": True}
    ]
    assert new["texts"]["de"]["summary"] == [
        {"text": SUMMARY[1], "facts": ["f1"]},
        {"text": OTHER, "facts": ["f1"], "hand": True},
    ]


# Sätze eines Modells tragen kein hand


def test_model_sentences_carry_no_hand():
    record = {
        "texts": {
            "de": {"summary": [{"text": SUMMARY[0], "facts": ["f1"], "hand": True}]},
            "fr": {"summary": [{"text": "Ancienne phrase.", "facts": ["f1"]}]},
        }
    }
    # Übersetzung: neuer Satz, Belege aus de, ohne Herkunft
    _set_translation(record, SETTINGS, "fr.summary.1", "Nouvelle phrase.")
    assert record["texts"]["fr"]["summary"] == [{"text": "Nouvelle phrase.", "facts": ["f1"]}]
    # Korrektur: ein unveränderter Satz bleibt mit Herkunft, ein geänderter verliert sie
    record["texts"]["de"]["summary"].append({"text": SUMMARY[1], "facts": ["f1"], "hand": True})
    replace = {
        "de.summary.1": [{"text": SUMMARY[0], "facts": ["f1"]}],
        "de.summary.2": [{"text": OTHER, "facts": ["f1"]}],
    }
    changed, _, origins = _replace(record, "de", replace, SETTINGS)
    assert changed == 1 and origins["summary"] == [1, None]
    assert record["texts"]["de"]["summary"] == [
        {"text": SUMMARY[0], "facts": ["f1"], "hand": True},
        {"text": OTHER, "facts": ["f1"]},
    ]


# Hashes: hand zählt nirgends, bestehende Dateien behalten ihre Hashes


def _strip(texts: dict) -> dict:
    return {
        lang: {
            kind: [{k: v for k, v in s.items() if k != "hand"} for s in sentences or []]
            for kind, sentences in (kinds or {}).items()
        }
        for lang, kinds in texts.items()
    }


def _tagged(record: dict) -> dict:
    out = copy.deepcopy(record)
    for kinds in (out.get("texts") or {}).values():
        for sentences in (kinds or {}).values():
            for s in sentences or []:
                s["hand"] = True
    return out


def test_hand_changes_no_hash_of_the_stored_files():
    assert RECORDS
    for path, record in RECORDS:
        # textsHash wie bis 0.20.1: json.dumps(texts) mit sort_keys, ohne Herkunft
        plain = json.dumps(_strip(record.get("texts") or {}), ensure_ascii=False, sort_keys=True)
        assert texts_hash(record) == hashlib.sha256(plain.encode()).hexdigest()[:12], path.name
        tagged = _tagged(record)
        assert texts_hash(tagged) == texts_hash(record), path.name
        for kind in KINDS:
            assert kind_hash(tagged, kind, LANGS) == kind_hash(record, kind, LANGS)
            for lang in LANGS:
                assert lang_hash(tagged, kind, lang) == lang_hash(record, kind, lang)
            # Gültige Freigaben und aktuelle KI-Prüfungen bleiben es
            assert hand_languages(tagged, kind, SETTINGS) == hand_languages(record, kind, SETTINGS)
            assert ai_current(tagged, kind, SETTINGS) == ai_current(record, kind, SETTINGS)


def test_existing_approvals_stay_valid_after_a_facts_only_edit():
    """Eine gespeicherte Freigabe (Hash der Sätze) passt auch mit hand an den Sätzen."""
    record = _export_record()
    record["review"]["kinds"] = {
        "summary": {
            "status": "approved",
            "date": "2026-12-16",
            "languages": LANGS,
            "hashes": {lang: lang_hash(record, "summary", lang) for lang in LANGS},
        }
    }
    assert hand_languages(_tagged(record), "summary", SETTINGS) == LANGS


# Export: written und translator


def _hand_record(written=("de",), approved=tuple(LANGS), history=(), kinds=tuple(KINDS)):
    """Datei für den Export: Sätze der Sprachen written von Hand, Freigabe von Hand der
    Sprachen approved mit passenden Hashes, Verlauf history."""
    record = _export_record()
    for lang in written:
        for kind in kinds:
            for s in record["texts"][lang][kind]:
                s["hand"] = True
    record["review"]["kinds"] = {
        kind: {
            "status": "approved",
            "date": "2026-12-17",
            "languages": list(approved),
            "hashes": {lang: lang_hash(record, kind, lang) for lang in approved},
        }
        for kind in kinds
    }
    record["review"]["history"] = list(history)
    return record


def _translated(kind="summary", day="2026-12-17", writer=WRITER, languages=("fr", "it")):
    entry = {"date": day, "kind": kind, "action": "translated", "languages": list(languages)}
    if writer is not None:
        entry |= {"writer": writer.key, "model": writer.model}
    return entry


def _kinds(record, labels=None) -> dict | None:
    out, reason = export_record(record, SOURCE, labels, SETTINGS)
    assert reason == ""
    return out["review"].get("kinds")


def test_export_written_and_translator():
    record = _hand_record(history=[_translated(kind) for kind in KINDS])
    expected = {
        "date": "2026-12-17",
        "languages": LANGS,
        "written": ["de"],
        "translator": {
            "model": WRITER.model,
            "label": LABELS[WRITER.key],
            "date": "2026-12-17",
        },
    }
    kinds = _kinds(record, LABELS)
    assert kinds == {kind: expected for kind in KINDS}
    # Feste Folge der Schlüssel
    assert list(kinds["summary"]) == ["date", "languages", "written", "translator"]
    # Ohne Namen der Modelle die Kennung (wie generated.label)
    assert _kinds(record)["summary"]["translator"]["label"] == WRITER.model


def test_written_only_in_hand_released_languages_with_every_sentence_by_hand():
    # de von Hand geschrieben, aber nur fr und it gültig freigegeben: kein written
    record = _hand_record(approved=("fr", "it"))
    assert _kinds(record)["summary"] == {"date": "2026-12-17", "languages": ["fr", "it"]}
    # Ein Satz in de ohne hand: de ist nicht von Hand geschrieben, kein translator
    record = _hand_record(history=[_translated()])
    record["texts"]["de"]["summary"][1].pop("hand")
    for kind in KINDS:
        record["review"]["kinds"][kind]["hashes"]["de"] = lang_hash(record, kind, "de")
    kinds = _kinds(record)
    assert kinds["summary"] == {"date": "2026-12-17", "languages": LANGS}
    assert kinds["teaser"]["written"] == ["de"]
    # hand mit einem anderen Wert als true zählt nicht
    record["texts"]["de"]["summary"][1]["hand"] = "ja"
    assert "written" not in _kinds(record)["summary"]
    # fr von Hand, de nicht: written ohne translator
    record = _hand_record(written=("fr",), history=[_translated()])
    assert _kinds(record)["summary"] == {
        "date": "2026-12-17",
        "languages": LANGS,
        "written": ["fr"],
    }
    # Alle Sprachen von Hand: nichts übersetzt, kein translator
    record = _hand_record(written=tuple(LANGS), history=[_translated()])
    assert _kinds(record)["summary"] == {
        "date": "2026-12-17",
        "languages": LANGS,
        "written": LANGS,
    }
    assert written_languages(record, "summary", ["de", "it"]) == ["de", "it"]


def test_translator_from_the_last_translation_of_the_kind():
    other = SETTINGS.model(CHECKER.key)
    history = [
        _translated("summary", "2026-12-16"),
        _translated("summary", "2026-12-17", other, ("it",)),
        _translated("teaser", "2026-12-18"),
        {"date": "2026-12-18", "kind": "summary", "action": "approved", "languages": ["fr"]},
        "kein Objekt",
    ]
    record = _hand_record(history=history)
    kinds = _kinds(record, LABELS)
    assert kinds["summary"]["translator"] == {
        "model": other.model,
        "label": LABELS[other.key],
        "date": "2026-12-17",
    }
    assert kinds["teaser"]["translator"]["date"] == "2026-12-18"
    # Ohne Übersetzung der Textart kein translator (die Website nennt dann generated)
    assert "translator" not in kinds["summaryEasy"] and kinds["summaryEasy"]["written"] == ["de"]
    assert last_translation(record, "summaryEasy") is None


def test_translator_needs_a_translation_after_the_last_regeneration_with_model_and_date():
    regenerated = {"date": "2026-12-17", "action": "regenerated"}
    record = _hand_record(history=[_translated(), regenerated])
    assert "translator" not in _kinds(record)["summary"]
    record = _hand_record(history=[regenerated, _translated(day="2026-12-18")])
    assert _kinds(record)["summary"]["translator"]["date"] == "2026-12-18"
    # Eintrag von vor 0.20.2 ohne model: kein translator, auch nicht aus einem früheren
    record = _hand_record(history=[_translated(), _translated(writer=None)])
    assert "translator" not in _kinds(record)["summary"]
    # Ohne gültiges Datum kein translator
    for day in (None, "17.12.2026", ""):
        record = _hand_record(history=[_translated(day=day)])
        assert "translator" not in _kinds(record)["summary"]


def test_written_only_for_released_kinds_and_in_compact_reports():
    record = _hand_record(history=[_translated()])
    record["review"]["kinds"]["summaryEasy"] = {"status": "rejected", "languages": []}
    out, _ = export_record(record, SOURCE, LABELS, SETTINGS)
    assert out["checks"]["withheld"] == ["summaryEasy"]
    assert set(out["review"]["kinds"]) == {"teaser", "summary"}
    texts = BusinessTexts(texts={1: out})
    report = texts.attach({"businesses": {"1": {}}}, compact=True)
    assert report["businesses"]["1"]["texts"]["review"] == out["review"]
    # Die exportierten Sätze tragen keine Herkunft
    assert all(set(s) == {"text", "facts"} for s in out["summary"]["de"])


# Ende zu Ende wie 24.472: kein Text eines Modells, de von Hand, fr und it per Häkchen


def test_hand_text_then_translation_is_written_by_humans_and_translated_by_ai(hand, api):  # noqa: F811
    content, sel, names = hand["content"], hand["sel"], hand["names"]
    review.apply_draft(
        review.parse(_hand_draft(content), SETTINGS), SETTINGS, sel.sources, names, content
    )
    after = store.load(BID, content)
    for kind in KINDS:
        assert all(s.get("hand") is True for s in after["texts"]["de"][kind])
    log: list = []
    api["transport"] = _translate_server(log)
    result = runner.run(
        SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content, translate=tuple(KINDS)
    )
    assert result.error is None and _systems(log) == ["translate", "translate"]
    done = store.load(BID, content)
    # de bleibt von Hand, fr und it sind Übersetzungen ohne hand
    assert done["texts"]["de"] == after["texts"]["de"]
    for lang in ("fr", "it"):
        for kind in KINDS:
            assert all("hand" not in s for s in done["texts"][lang][kind])
    translated = [x for x in done["review"]["history"] if x["action"] == "translated"]
    assert translated == [
        {
            "date": TODAY,
            "kind": kind,
            "action": "translated",
            "languages": ["fr", "it"],
            "writer": WRITER.key,
            "model": WRITER.model,
        }
        for kind in KINDS
    ]
    # Export wie im Datenlauf (Namen der Modelle aus config/texts.yaml)
    texts = BusinessTexts.load(find_snapshots(hand["root"]), content)
    assert BID in texts.texts, texts.skipped
    out = texts.texts[BID]
    expected = {
        "date": TODAY,
        "languages": ["de"],
        "written": ["de"],
        "translator": {"model": WRITER.model, "label": LABELS[WRITER.key], "date": TODAY},
    }
    assert out["review"]["kinds"] == {kind: expected for kind in KINDS}
    # generated nennt weiter den gescheiterten ersten Lauf: Darum braucht es translator
    assert out["generated"]["model"] == "m" and out["generated"]["date"] == "2026-12-17"


@pytest.mark.parametrize("kind", KINDS)
def test_hand_draft_appends_every_sentence_by_hand(kind):
    src = _source()
    record = _without_text(src)
    texts = {"teaser": [TEASER], "summary": SUMMARY, "summaryEasy": EASY}[kind]
    edits = [_edit(kind, n, text, ["f1"]) for n, text in enumerate(texts, start=1)]
    new, _, _, _ = _apply_one(record, _item(edits), src)
    assert written_languages(new, kind, hand_languages(new, kind, SETTINGS)) == ["de"]
