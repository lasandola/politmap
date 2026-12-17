"""Kennzeichnung «von Menschen geschrieben» im Export (config/texts.yaml 0.20.2).

Grundlage ist allein docs/texte.md: «Herkunft eines Satzes» (hand: true, kein Hash zählt hand)
und «Für den Export» (review.kinds[K].written und translator, Form, Reihenfolge der Schlüssel,
Beispiel 24.472), dazu «Nachrechnung» (review.kinds ist H(K) der Datei, seit 0.20.2 mit written
und translator) und `languages` und `models` aus config/texts.yaml. Die Testdaten sind von Hand
gebaut wie in tests/test_checks_texts.py; jeder Fall mit Fehler ist eine Mutationsprobe (ein
absichtlich falscher Export, der rot werden muss).
"""

from __future__ import annotations

import copy
import datetime as dt

import pytest
from test_checks_texts import (
    CFG,
    KINDS,
    LANGS,
    approved,
    errors,
    export_texts,
    report,
    run,
    stored,
)

from checks.texts import expected_review_kinds, hand_released, translator_entry, written_languages

KINDS_WHERE = "nr-5216: businesses[26.001].texts.review.kinds"
# Beispiel der Doku (Für den Export): Modell gemma-4-31b aus config/texts.yaml
WRITER, MODEL, LABEL = "gemma-4-31b", "google/gemma-4-31B-it", "Gemma 4 31B (Google)"
TRANSLATOR = {"model": MODEL, "label": LABEL, "date": "2026-12-17"}


def translated(kind: str = "summary", **kw) -> dict:
    """Eintrag translated in review.history (Übersetzung auf Klick, seit 0.20.2 mit writer und
    model), ohne Satztext."""
    out = {"date": "2026-12-17", "kind": kind, "action": "translated", "languages": ["fr", "it"]}
    out.update(writer=WRITER, model=MODEL)
    out.update(kw)
    return out


def by_hand(file: dict, kinds=KINDS, langs=("de",)) -> dict:
    """Jeder Satz der Textarten in den Sprachen trägt hand: true (Herkunft eines Satzes)."""
    for lang in langs:
        for kind in kinds:
            for s in file["texts"][lang][kind]:
                s["hand"] = True
    return file


def hand_file(langs=("de",), history: list | None = None, hand=None) -> dict:
    """Beispiel der Doku: alle drei Textarten in de von der Redaktion geschrieben und gültig
    freigegeben, fr und it per Häkchen übersetzt. langs: gültig freigegebene Sprachen, hand:
    Sprachen mit hand an jedem Satz (None: wie langs). Die Freigabe ist mit den Sätzen ohne hand
    gerechnet: Kein Hash zählt hand."""
    file = stored()
    file["review"]["kinds"] = {kind: approved(kind, langs) for kind in KINDS}
    file["review"]["history"] = [translated(kind) for kind in KINDS] if history is None else history
    return by_hand(file, langs=langs if hand is None else hand)


def entry(langs=("de",), written=("de",), translator: object = TRANSLATOR) -> dict:
    out: dict = {"date": "2026-12-16", "languages": list(langs)}
    if written:
        out["written"] = list(written)
    if translator is not None:
        out["translator"] = dict(translator)
    return out


def export(file: dict, kinds: dict | None) -> dict:
    return report(export_texts(file, review_kinds=kinds))


# written und translator nach der Doku -------------------------------------------------------


def test_hand_does_not_change_the_hashes():
    """Kein Hash zählt hand: Die Freigabe von vor dem Kennzeichnen bleibt gültig."""
    file = hand_file(("de", "fr"))
    assert hand_released(file, LANGS)["summary"] == ["de", "fr"]


def test_written_follows_doc():
    file = by_hand(stored(), langs=("de", "it"))
    file["texts"]["fr"]["summary"][0]["hand"] = True  # nur ein Satz von Hand
    assert written_languages(file, "summary", ["de", "fr", "it"]) == ["de", "it"]
    # Nur Sprachen aus H(K), in deren Folge
    assert written_languages(file, "summary", ["it"]) == ["it"]
    assert written_languages(file, "summary", []) == []
    # Andere Werte als true gelten wie ein fehlender Schlüssel
    for value in ("true", 1, "ja", None):
        file["texts"]["de"]["summary"][1]["hand"] = value
        assert written_languages(file, "summary", ["de"]) == []
    # Ohne Satz nie
    file["texts"]["it"]["summary"] = []
    assert written_languages(file, "summary", ["it"]) == []
    del file["texts"]["it"]["summary"]
    assert written_languages(file, "summary", ["it"]) == []


def test_translator_follows_doc():
    file = stored()
    history = file["review"]["history"] = [translated(), "kein Objekt"]
    assert translator_entry(file, "summary", CFG) == TRANSLATOR
    assert translator_entry(file, "teaser", CFG) is None  # nur kind K
    # Der letzte Eintrag gilt
    history.append(translated(date="2026-12-18", model="x/y", writer="mistral-small-4"))
    want = {"model": "x/y", "label": "Mistral Small 4 (Mistral AI)", "date": "2026-12-18"}
    assert translator_entry(file, "summary", CFG) == want
    # Ein späteres regenerated (gleich welche Textart) hebt ihn auf, ein früheres nicht
    history.append({"date": "2026-12-19", "action": "regenerated"})
    assert translator_entry(file, "summary", CFG) is None
    history.append(translated())
    assert translator_entry(file, "summary", CFG) == TRANSLATOR
    file["review"]["history"] = {"0": translated()}  # keine Liste: wie ohne Verlauf
    assert translator_entry(file, "summary", CFG) is None


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"model": None}, None),  # vor 0.20.2 ohne model
        ({"model": ""}, None),
        ({"model": 7}, None),
        ({"date": "17.12.2026"}, None),
        ({"date": "2026-12-17T10:00:00"}, None),
        ({"date": dt.datetime(2026, 12, 17, 10, 0)}, None),  # Zeitpunkt, kein Datum
        ({"date": None}, None),
        ({"date": dt.date(2026, 12, 17)}, TRANSLATOR),  # YAML ohne Anführungszeichen
        ({"writer": "unbekannt"}, {**TRANSLATOR, "label": MODEL}),  # wie generated.label
        ({"writer": None}, {**TRANSLATOR, "label": MODEL}),
        ({"writer": ["gemma-4-31b"]}, {**TRANSLATOR, "label": MODEL}),
    ],
)
def test_translator_needs_model_and_date(change, expected):
    file = stored()
    file["review"]["history"] = [translated(**change)]
    assert translator_entry(file, "summary", CFG) == expected


def test_label_only_from_models_with_label():
    cfg = copy.deepcopy(CFG)
    del cfg["models"][WRITER]["label"]
    file = stored()
    file["review"]["history"] = [translated()]
    assert translator_entry(file, "summary", cfg) == {**TRANSLATOR, "label": MODEL}


@pytest.mark.parametrize(
    ("langs", "written", "translator"),
    [
        (("de",), ("de",), True),  # Beispiel der Doku
        (("de", "fr"), ("de",), True),  # fr freigegeben, aber übersetzt
        (("de", "fr"), ("de", "fr"), True),  # it fehlt
        (("de", "fr", "it"), ("de", "fr", "it"), False),  # alle von Hand
        (("fr",), ("fr",), False),  # de nicht in written
        (("de", "it"), ("it",), False),  # de freigegeben, aber nicht von Hand
    ],
)
def test_expected_review_kinds(langs, written, translator):
    file = hand_file(langs, hand=written)
    released = hand_released(file, LANGS)
    got = expected_review_kinds(file, list(KINDS), released, LANGS, CFG)
    want = entry(langs, written, TRANSLATOR if translator else None)
    assert got == {kind: want for kind in KINDS}
    assert all(list(e) == list(want) for e in got.values())  # Folge der Schlüssel


def test_hand_without_valid_release_is_not_written():
    """Eine Sprache ohne gültige Freigabe von Hand steht nie in written, auch mit hand (etwa
    nach «Eingriff aufheben»); ohne Freigabe fehlt der ganze Eintrag."""
    file = hand_file(("de",))
    by_hand(file, langs=LANGS)
    released = hand_released(file, LANGS)
    assert expected_review_kinds(file, list(KINDS), released, LANGS, CFG)["summary"] == entry()
    del file["review"]["kinds"]
    assert expected_review_kinds(file, list(KINDS), hand_released(file, LANGS), LANGS, CFG) is None


# Voller Vergleich mit der Datei ---------------------------------------------------------------


def test_doc_example_passes(tmp_path):
    file = hand_file()
    assert errors(run(export(file, {kind: entry() for kind in KINDS}), file, tmp_path)) == {}


def test_old_file_old_export_stays_valid(tmp_path):
    """Datei von vor 0.20.2 (kein hand, translated ohne model): Der Eintrag bleibt {date,
    languages}; die neuen Felder wären hier falsch."""
    file = stored()
    file["review"]["kinds"] = {"summary": approved("summary", ("de",))}
    file["review"]["history"] = [{**translated(), "model": None, "writer": None}]
    good = {"summary": entry(written=(), translator=None)}
    assert errors(run(export(file, good), file, tmp_path)) == {}
    bad = {"summary": entry()}
    found = errors(run(export(file, bad), file, tmp_path / "b"))
    assert found == {"text_review_kinds": [KINDS_WHERE]}


def _drop(key):
    def change(kinds: dict) -> None:
        kinds["summary"].pop(key)

    return change


def _set(key, value):
    def change(kinds: dict) -> None:
        kinds["summary"][key] = value

    return change


def _translator(key, value):
    def change(kinds: dict) -> None:
        kinds["summary"]["translator"][key] = value

    return change


@pytest.mark.parametrize(
    "change",
    [
        _drop("written"),  # Export wie bis 0.20.1, obwohl de von Hand
        _drop("translator"),
        _set("written", ["de", "fr"]),  # fr nicht von Hand (und nicht freigegeben)
        _set("written", []),
        _translator("model", "mistralai/Mistral-Small-4"),
        _translator("label", MODEL),  # Kennung statt lesbarem Namen
        _translator("date", "2026-12-16"),
    ],
    ids=[
        "ohne-written",
        "ohne-translator",
        "written-fr",
        "written-leer",
        "model",
        "label",
        "datum",
    ],
)
def test_full_compare_written_and_translator(tmp_path, change):
    file = hand_file()
    kinds = {kind: entry() for kind in KINDS}
    change(kinds)
    found = errors(run(export(file, kinds), file, tmp_path))
    assert found == {"text_review_kinds": [KINDS_WHERE]}


def test_full_compare_without_translated_entry(tmp_path):
    """Ohne Eintrag translated (oder nach regenerated) fehlt translator, written bleibt."""
    for i, history in enumerate([[], [translated(), {"action": "regenerated"}]]):
        file = hand_file(history=history)
        good = {kind: entry(translator=None) for kind in KINDS}
        assert errors(run(export(file, good), file, tmp_path / f"{i}")) == {}
        found = errors(run(export(file, {k: entry() for k in KINDS}), file, tmp_path / f"{i}b"))
        assert found == {"text_review_kinds": [KINDS_WHERE]}


def test_full_compare_written_everywhere_has_no_translator(tmp_path):
    file = hand_file(LANGS)
    good = {kind: entry(LANGS, LANGS, None) for kind in KINDS}
    assert errors(run(export(file, good), file, tmp_path)) == {}
    bad = {kind: entry(LANGS, LANGS) for kind in KINDS}
    found = errors(run(export(file, bad), file, tmp_path / "b"))
    assert found == {"text_review_kinds": [KINDS_WHERE]}


def test_full_compare_key_order(tmp_path):
    """Gleicher Inhalt, andere Folge der Schlüssel: rot, mit Pfad der Textart."""
    file = hand_file()
    kinds = {kind: entry() for kind in KINDS}
    e = kinds["teaser"]
    kinds["teaser"] = {"date": e["date"], "translator": e["translator"], **e}
    found = errors(run(export(file, kinds), file, tmp_path))
    assert found == {"text_review_kinds": [f"{KINDS_WHERE}.teaser"]}


def test_shared_sentence_not_by_hand(tmp_path):
    """Ein Satz in de ohne hand (etwa nur die Belege geändert): de nicht in written, kein
    translator."""
    file = hand_file()
    del file["texts"]["de"]["summary"][1]["hand"]
    kinds = {kind: entry() for kind in KINDS}
    kinds["summary"] = entry(written=(), translator=None)
    assert errors(run(export(file, kinds), file, tmp_path)) == {}
    found = errors(run(export(file, {k: entry() for k in KINDS}), file, tmp_path / "b"))
    assert found == {"text_review_kinds": [KINDS_WHERE]}


# Form ohne Vergleich mit der Datei ----------------------------------------------------------


@pytest.mark.parametrize(
    "kinds",
    [
        {"summary": entry(written=(), translator=None)},  # wie bis 0.20.1
        {"summary": entry()},
        {"summary": entry(("de", "fr"), ("de", "fr"))},
        {"summary": entry(("de", "fr"), ("fr",), None)},
        {"summary": entry(LANGS, LANGS, None)},
        {"summary": entry(translator={**TRANSLATOR, "label": MODEL})},
    ],
)
@pytest.mark.parametrize("file_hash", ["000000000000", None])
def test_form_without_file_passes(tmp_path, kinds, file_hash):
    """fileHash weicht ab (oder fehlt): nur die Form, die neuen Felder dürfen fehlen."""
    file = stored()
    assert errors(run(export(file, kinds), None, tmp_path, file_hash=file_hash)) == {}


@pytest.mark.parametrize(
    ("kinds", "path"),
    [
        ({"summary": {**entry(translator=None), "written": []}}, "summary.written"),
        ({"summary": {**entry(translator=None), "written": "de"}}, "summary.written"),
        ({"summary": entry(("de", "fr"), ("de", "de"))}, "summary.written"),
        ({"summary": entry(("de",), ("de", "fr"))}, "summary.written"),  # nicht in languages
        ({"summary": entry(("de", "fr"), ("fr", "de"))}, "summary.written"),  # Folge
        ({"summary": entry(written=(), translator=TRANSLATOR)}, "summary.translator"),
        ({"summary": entry(("fr",), ("fr",))}, "summary.translator"),  # de nicht in written
        ({"summary": entry(LANGS, LANGS)}, "summary.translator"),  # keine Sprache übersetzt
        ({"summary": entry(translator={"model": MODEL, "date": "2026-12-17"})},
         "summary.translator"),  # ohne label
        ({"summary": entry(translator={**TRANSLATOR, "family": "gemma"})}, "summary.translator"),
        ({"summary": {**entry(translator=None), "translator": MODEL}}, "summary.translator"),
        ({"summary": entry(translator={**TRANSLATOR, "model": ""})}, "summary.translator.model"),
        ({"summary": entry(translator={**TRANSLATOR, "label": 3})}, "summary.translator.label"),
        ({"summary": entry(translator={**TRANSLATOR, "date": "17.12.2026"})},
         "summary.translator.date"),
        ({"summary": entry(translator={**TRANSLATOR, "date": "2026-12-17T10:00"})},
         "summary.translator.date"),
        ({"summary": {"languages": ["de"], "date": "2026-12-16"}}, "summary"),  # Folge
        ({"summary": {"date": "2026-12-16", "written": ["de"], "languages": ["de"]}}, "summary"),
    ],
)  # fmt: skip
def test_form_without_file(tmp_path, kinds, path):
    """Mutationsprobe der Form: jede Regel aus «Form» der Doku einzeln verletzt."""
    file = stored()
    found = errors(run(export(file, kinds), None, tmp_path))
    assert found == {"text_review_kinds": [f"{KINDS_WHERE}.{path}"]}
