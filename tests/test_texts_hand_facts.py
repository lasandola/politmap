"""Handtext mit markierten Belegen (config/texts.yaml 0.20.1, docs/texte.md «Entwurf übernehmen»):
neue Belege im Entwurf (facts), Sätze anhängen, error fällt mit Handtext weg, amtlicher Text pro
Session für das Dashboard (dashboard --sources) und der Ablauf «de von Hand schreiben, fr und it
per Häkchen übersetzen» für ein Geschäft ohne Text. Nur erfundene Texte und Attrappen, keine
Aufrufe nach aussen."""

import copy
import json
import re
from datetime import date

import httpx
import pytest
import yaml

from pipeline.export.texts import export_record
from pipeline.paths import ROOT
from pipeline.texts import dashboard, review, store
from pipeline.texts import run as runner
from pipeline.texts.__main__ import main
from pipeline.texts.checks import (
    HAND,
    MISSING,
    RELEASED,
    apply_rule_checks,
    hand_languages,
    member_matcher,
    release_state,
    rule_findings,
    translate_blocked,
    translate_due,
)
from pipeline.texts.generate import _belegliste, decide, rewrite_kinds
from pipeline.texts.settings import TEXT_KINDS
from pipeline.texts.source import BusinessSource, find_snapshots, html_to_text
from tests.test_texts_apply_draft import stored  # noqa: F401
from tests.test_texts_dashboard import NOW, export  # noqa: F401
from tests.test_texts_generate import translation_answer
from tests.test_texts_rewrite import CHECKER, SETTINGS, WRITER
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import write_snapshot

BID = 20249472
TODAY = date.today().isoformat()
KINDS = list(TEXT_KINDS)
# Erfundener amtlicher Text eines Vorstosses (wie 24.472: eingereichter Text und Begründung)
SUBMITTED = {
    "de": (
        "<p>Der Bundesrat wird beauftragt, die Beiträge an die Programme für den "
        "Ortsverkehr zu erhöhen.</p><p>Die Kantone sollen dafür jedes Jahr einen Bericht "
        "vorlegen.</p>"
    ),
    "fr": (
        "<p>Le Conseil fédéral est chargé d’augmenter les contributions aux programmes de "
        "transport local.</p><p>Les cantons présentent chaque année un rapport.</p>"
    ),
    "it": (
        "<p>Il Consiglio federale è incaricato di aumentare i contributi ai programmi per il "
        "trasporto locale.</p><p>I Cantoni presentano ogni anno un rapporto.</p>"
    ),
}
# Muster ist der erfundene Nachname aus den Einzelstimmen der Testdaten (texts_fixtures)
REASONS = {
    "de": (
        "<p>Die heutigen Beiträge reichen nicht aus.</p><p>Nationalrätin Muster hat das schon "
        "früher verlangt.</p>"
    ),
    "fr": "<p>Les contributions actuelles ne suffisent pas.</p>",
    "it": "<p>I contributi attuali non bastano.</p>",
}
F1 = "Der Bundesrat wird beauftragt, die Beiträge an die Programme für den Ortsverkehr zu erhöhen."
Q1 = "die Beiträge an die Programme für den Ortsverkehr zu erhöhen"
Q2 = "Die Kantone sollen dafür jedes Jahr einen Bericht vorlegen."
NAMED = "Nationalrätin Muster hat das schon früher verlangt."
TEASER = "Der Bund soll mehr Geld für den Ortsverkehr geben."
SUMMARY = [
    "Der Vorstoss verlangt, dass der Bund die Beiträge für den Ortsverkehr erhöht.",
    "Die Kantone sollen dafür jedes Jahr einen Bericht vorlegen.",
]
EASY = [
    "Der Bund soll mehr Geld für Busse und Bahnen in den Orten geben.",
    "Die Kantone schreiben dazu jedes Jahr einen Bericht.",
]
# Antwort des Schreibers auf die Übersetzung auf Klick
TRANSLATED = {
    "fr": {
        "teaser": [{"text": "La Confédération doit donner plus d’argent pour le trafic local."}],
        "summary": [
            {"text": "L’intervention demande que la Confédération augmente ses contributions."},
            {"text": "Les cantons doivent présenter un rapport chaque année."},
        ],
        "summaryEasy": [
            {"text": "La Confédération doit donner plus d’argent pour les bus et les trains."},
            {"text": "Les cantons écrivent un rapport chaque année."},
        ],
    },
    "it": {
        "teaser": [{"text": "La Confederazione deve dare più soldi per il traffico locale."}],
        "summary": [
            {"text": "L’intervento chiede che la Confederazione aumenti i suoi contributi."},
            {"text": "I Cantoni devono presentare un rapporto ogni anno."},
        ],
        "summaryEasy": [
            {"text": "La Confederazione deve dare più soldi per gli autobus e i treni."},
            {"text": "I Cantoni scrivono un rapporto ogni anno."},
        ],
    },
}
NAMES = member_matcher({"Muster", "Beispiel"}, {"Anna Muster", "Muster Anna"})


def _snapshot(root, bid=BID):
    """Snapshot im Format von ws.parl.ch mit eingereichtem Text und Begründung."""
    folder = write_snapshot(root, bid, "20261217T060118Z", council="nr", session=5216)
    for lang in ("de", "fr", "it"):
        path = folder / "businesses" / f"{bid}_{lang}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        envelope["payload"]["texts"] = {
            "submittedText": SUBMITTED[lang],
            "statementOfReasons": REASONS[lang],
        }
        envelope["payload"]["businessSummary"]["initialSituation"] = None
        path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
    return folder


def _source() -> BusinessSource:
    """Dieselbe Quelle im Speicher (für apply_business ohne Dateien)."""
    return BusinessSource(
        id=BID,
        number="26.999",
        type_key="MO",
        snapshot="parl_ws/nr/session_5216/20261217T060118Z",
        downloaded_at="2026-12-17T06:03:12+00:00",
        title={"de": "Testgesetz. Änderung"},
        fields={
            lang: {
                "title": "Testgesetz. Änderung",
                "initialSituation": "",
                "submittedText": html_to_text(SUBMITTED[lang]),
                "statementOfReasons": html_to_text(REASONS[lang]),
                "responseProposal": "Ablehnung" if lang == "de" else "",
                "response": "",
            }
            for lang in ("de", "fr", "it")
        },
    )


def _without_text(src: BusinessSource, names=NAMES, writer=True) -> dict:
    """Datei wie 24.472: kein Text, ein geprüfter Fakt, ein verworfener (f2), error."""
    record = {
        "id": BID,
        "number": "26.999",
        "title": {"de": "Testgesetz. Änderung", "fr": "x", "it": "x"},
        "review": store.new_review(),
        "texts": {},
        "facts": [
            {
                "id": "f1",
                "field": "submittedText",
                "lang": "de",
                "statement": "Der Vorstoss verlangt höhere Beiträge.",
                "quote": F1,
            }
        ],
        "checks": {"status": "fail", "rules": [], "ai": None},
        "rejectedFacts": [
            {
                "id": "f2",
                "field": "statementOfReasons",
                "lang": "de",
                "statement": "",
                "quote": "",
                "reason": "Zitat oder Aussage nennt ein Ratsmitglied, wähle eine Stelle ohne Namen",
            }
        ],
        "error": "nur 1 geprüfte Fakten",
        "source": {
            "snapshot": src.snapshot,
            "downloadedAt": src.downloaded_at,
            "fields": ["title", "submittedText", "statementOfReasons"],
            "hash": src.hash(),
            "url": src.url,
        },
        "generated": {
            "date": "2026-12-17",
            "writer": {"key": "gemma-4-31b", "model": "m", "family": "gemma"},
            "configVersion": "0.19.1",
            "promptVersion": "11",
            "usage": {"calls": 1},
        },
    }
    if not writer:
        record["generated"].pop("writer")
    return apply_rule_checks(record, SETTINGS, src, names)


def _fact(ref="n1", field="submittedText", quote=Q1) -> dict:
    return {"ref": ref, "field": field, "quote": quote}


def _edit(kind="teaser", n=1, text=TEASER, facts=("n1",), lang="de") -> dict:
    return {"kind": kind, "lang": lang, "sentence": n, "text": text, "facts": list(facts)}


def _item(edits, facts=(), actions=(), translate=None) -> dict:
    item = {"base": "a" * 64, "actions": list(actions), "edits": list(edits)}
    if facts:
        item["facts"] = list(facts)
    if translate:
        item["translate"] = translate
    return item


def _parse(item) -> dict:
    return review.parse({"businesses": {str(BID): item}}, SETTINGS)[BID]


def _apply_one(record, item, src=None, names=NAMES):
    src = _source() if src is None else src
    return review.apply_business(record, _parse(item), SETTINGS, src, names, TODAY)


# Entwurf: Form der neuen Belege


def _bad(**over) -> dict:
    item = _item([_edit()], [_fact()])
    item.update(over)
    return {"businesses": {str(BID): item}}


@pytest.mark.parametrize(
    "data,message",
    [
        (_bad(facts={"ref": "n1"}), "facts muss eine Liste"),
        (_bad(facts=["n1"]), "Objekt"),
        (_bad(facts=[{**_fact(), "statement": "x"}]), "unbekannte Angabe statement"),
        (_bad(facts=[_fact(ref="n0")]), "ref muss n1 bis n30"),
        (_bad(facts=[_fact(ref="n31")]), "ref muss n1 bis n30"),
        (_bad(facts=[_fact(ref="n01")]), "ref muss n1 bis n30"),
        (_bad(facts=[_fact(ref="f1")]), "ref muss n1 bis n30"),
        (_bad(facts=[_fact(), _fact(quote=Q2)]), "je einmal"),
        (_bad(facts=[_fact(field="proceedings")]), "field muss title oder ein Feld"),
        (_bad(facts=[_fact(quote="  ")]), "quote fehlt"),
        (_bad(facts=[_fact(quote="Zeile eins\nZeile zwei der Stelle")]), "Steuerzeichen"),
        (_bad(facts=[_fact(quote="x" * 401)]), "länger als 400"),
        (
            _bad(facts=[_fact(ref=f"n{i}") for i in range(1, 32)]),
            "höchstens 30 neue Belege",
        ),
        (_bad(edits=[_edit(facts=["f1"])]), "neuer Beleg n1 wird von keiner Bearbeitung"),
        (_bad(edits=[_edit(facts=["n1", "n2"])]), "Beleg n2 steht nicht unter facts"),
    ],
)  # fmt: skip
def test_invalid_new_facts(data, message):
    with pytest.raises(review.DraftError, match=message) as e:
        review.parse(data, SETTINGS)
    # Keine Werte aus dem Entwurf in der Meldung ausser den Verweisen
    assert "proceedings" not in str(e.value) and "Zeile" not in str(e.value)


def test_parse_keeps_new_facts_trimmed():
    parsed = _parse(_item([_edit()], [_fact(quote=f"  {Q1} ")]))
    assert parsed["facts"] == [{"ref": "n1", "field": "submittedText", "quote": Q1}]
    assert _parse(_item([_edit(facts=["f1"])]))["facts"] == []
    # Ein Löschen nennt keinen Beleg
    item = _item([_edit(), {"kind": "summary", "lang": "de", "sentence": 1, "delete": True}])
    assert _parse({**item, "facts": [_fact()]})["facts"][0]["ref"] == "n1"


def test_empty_or_null_facts_like_missing():
    """facts leer oder null heisst: keine neuen Belege, wie im Zugang (lib.php) und in
    apply-draft.mjs (Proben tests/redaktion_test.php, scripts/apply-draft.test.mjs)."""
    for empty in ([], None):
        assert _parse({**_item([_edit(facts=["f1"])]), "facts": empty})["facts"] == []
        with pytest.raises(review.DraftError, match="Beleg n1 steht nicht unter facts"):
            _parse({**_item([_edit()]), "facts": empty})


def test_max_new_facts_everywhere():
    """Höchstzahl neuer Belege pro Geschäft (review.max_new_facts) und Länge eines Zitats
    (facts.quote_max_chars) gleich im Zugang (lib.php), im Schritt von inhalte.yml
    (apply-draft.mjs) und im Dashboard (kiModel.ts); die Verweise n1 bis n<Zahl> folgen dort aus
    der Konstante."""
    config = yaml.safe_load((ROOT / "config" / "texts.yaml").read_text("utf-8"))
    most, longest = config["review"]["max_new_facts"], config["facts"]["quote_max_chars"]
    assert SETTINGS.max_new_facts == most
    lib = (ROOT / "deploy" / "redaktion" / "lib.php").read_text("utf-8")
    mjs = (ROOT / "web" / "scripts" / "apply-draft.mjs").read_text("utf-8")
    model = (ROOT / "web" / "src" / "editor" / "kiModel.ts").read_text("utf-8")
    assert re.search(rf"^const MAX_NEW_FACTS = {most};", lib, re.M)
    assert re.search(rf"^const MAX_QUOTE_CHARS = {longest};", lib, re.M)
    assert f"\nconst MAX_NEW_FACTS = {most}\n" in mjs
    assert f"\nconst MAX_QUOTE_CHARS = {longest}\n" in mjs
    assert f"\nexport const MAX_NEW_FACTS = {most}\n" in model
    assert f"\nexport const QUOTE_MAX = {longest}\n" in model
    # Keine feste Obergrenze im Muster der Verweise (früher n([1-9]|[12][0-9]|30))
    for code in (lib, mjs):
        assert not re.search(r"\^n\(\[1-9\]\|", code)


def test_store_fixtures_for_apply_draft():
    """web/scripts/fixtures/store/ ist genau die Ausgabe von store.dump (Probe der Satzzählung in
    apply-draft.mjs, scripts/apply-draft.test.mjs) und enthält jede leere Form, die store.dump für
    texts schreibt: Textart «[]» und «null», Sprache «{}» und «null», «texts: {}»."""
    folder = ROOT / "web" / "scripts" / "fixtures" / "store"
    paths = sorted(folder.glob("*.yaml"))
    assert [p.name for p in paths] == ["leere-textarten.yaml", "ohne-text.yaml"]
    for path in paths:
        assert store.dump(store.read(path)) == path.read_text("utf-8"), path.name
    part, none = (p.read_text("utf-8") for p in paths)
    forms = ("\n    summary: []\n", "\n    summaryEasy: null\n", "\n  fr: {}\n", "\n  it: null\n")
    for form in forms:
        assert form in part, form
    assert "\ntexts: {}\n" in none
    # So schreibt es die Pipeline auch nach einem Entwurf, der alle Sätze einer Textart löscht
    assert "\n    summary: []\n" in store.dump({"id": BID, "texts": {"de": {"summary": []}}})
    assert "\n  de: {}\n" in store.dump({"id": BID, "texts": {"de": {}}})


# Übernehmen: neue Belege


def test_new_fact_found_gets_next_id_after_rejected_facts():
    src = _source()
    record = _without_text(src)
    item = _item([_edit(facts=["n1", "f1"])], [_fact(quote=f" {Q1}  ")])
    new, changes, hard, _ = _apply_one(record, item, src)
    # f2 ist verworfen (rejectedFacts): die neue ID ist f3, ohne statement, Zitat getrimmt
    assert new["facts"][-1] == {"id": "f3", "field": "submittedText", "lang": "de", "quote": Q1}
    assert new["texts"]["de"]["teaser"] == [{"text": TEASER, "facts": ["f3", "f1"], "hand": True}]
    assert changes[0].facts == ["f3"]
    entry = next(x for x in new["review"]["history"] if x["action"] == "edited")
    assert entry == {
        "date": TODAY,
        "kind": "teaser",
        "action": "edited",
        "languages": ["de"],
        "sentences": [1],
        "facts": ["f3"],
    }
    # Kein Befund zum neuen Beleg, die Regeln kennen ihn
    assert not [x for x in new["checks"]["rules"] if x["check"] == "quote_not_found"]
    assert not [x for x in new["checks"]["rules"] if x["check"] == "unknown_fact"]
    assert record["facts"][-1]["id"] == "f1"  # Kopie, die Datei im Speicher bleibt


def test_new_fact_equal_to_an_existing_one_takes_its_id():
    src = _source()
    record = _without_text(src)
    spaced = F1.replace("Bundesrat wird", "Bundesrat\u00a0 wird")
    item = _item([_edit(facts=["n1"])], [_fact(quote=spaced)])
    new, changes, _, _ = _apply_one(record, item, src)
    assert [x["id"] for x in new["facts"]] == ["f1"]
    assert new["texts"]["de"]["teaser"][0]["facts"] == ["f1"]
    assert changes[0].facts == [] and "facts" not in new["review"]["history"][0]
    # Zwei gleiche Markierungen im selben Entwurf: ein Beleg, die zweite Nennung fällt weg
    item = _item([_edit(facts=["n1", "n2"])], [_fact(quote=Q2), _fact(ref="n2", quote=Q2)])
    new, _, _, _ = _apply_one(record, item, src)
    assert [x["id"] for x in new["facts"]] == ["f1", "f3"]
    assert new["texts"]["de"]["teaser"][0]["facts"] == ["f3"]


def test_new_fact_not_found_names_only_ref_and_field():
    src = _source()
    record = _without_text(src)
    item = _item([_edit()], [_fact(quote="Die Gemeinden erhalten dafür neue Aufgaben.")])
    with pytest.raises(review.DraftError) as e:
        _apply_one(record, item, src)
    message = str(e.value)
    assert message == (
        "Geschäft 26.999: markierte Stelle n1 steht nicht (mehr) in eingereichter Text, neu laden"
    )
    # Feld ohne Text in den Rohdaten (initialSituation leer)
    item = _item([_edit()], [_fact(field="initialSituation")])
    with pytest.raises(review.DraftError, match="steht nicht \\(mehr\\) in Ausgangslage"):
        _apply_one(record, item, src)


def test_new_fact_length_follows_the_fact_rules():
    src = _source()
    record = _without_text(src)
    short = _item([_edit()], [_fact(quote="die Beiträge")])
    with pytest.raises(review.DraftError, match="weniger als 15 Zeichen") as e:
        _apply_one(record, short, src)
    assert "Beiträge" not in str(e.value)
    # Kürzer nur, wenn das Zitat das ganze Feld ist (Antrag des Bundesrats «Ablehnung»)
    whole = _item([_edit()], [_fact(field="responseProposal", quote="Ablehnung")])
    new, _, _, _ = _apply_one(record, whole, src)
    assert new["facts"][-1]["quote"] == "Ablehnung"
    part = _item([_edit()], [_fact(field="responseProposal", quote="Ablehn")])
    with pytest.raises(review.DraftError, match="nicht das ganze Feld Antrag des Bundesrats"):
        _apply_one(record, part, src)
    # Höchstlänge auch beim Übernehmen (ohne die Form von parse)
    long_text = "Wort " * 100
    src.fields["de"]["response"] = long_text.strip()
    parsed = _parse(_item([_edit()], [_fact(field="response", quote="Wort")]))
    parsed["facts"][0]["quote"] = long_text.strip()
    with pytest.raises(review.DraftError, match="mehr als 400 Zeichen"):
        review.apply_business(record, parsed, SETTINGS, src, NAMES, TODAY)


def test_new_fact_with_a_name_is_invalid_even_with_override():
    src = _source()
    record = _without_text(src)
    approve = {
        "kind": "teaser",
        "action": "approve",
        "languages": ["de"],
        "override": {"de": ["person_name"]},
    }
    item = _item([_edit()], [_fact(field="statementOfReasons", quote=NAMED)], [approve])
    with pytest.raises(review.DraftError) as e:
        _apply_one(record, item, src)
    message = str(e.value)
    assert "n1 nennt vermutlich ein Ratsmitglied" in message
    assert "Muster" not in message and "verlangt" not in message


def test_new_facts_need_raw_data():
    src = _source()
    record = _without_text(src)
    item = _item([_edit()], [_fact()])
    with pytest.raises(review.DraftError, match="ohne Rohdaten nicht prüfbar"):
        review.apply_business(record, _parse(item), SETTINGS, None, NAMES, TODAY)
    with pytest.raises(review.DraftError, match="ohne Namen der Ratsmitglieder"):
        review.apply_business(record, _parse(item), SETTINGS, src, None, TODAY)


def test_name_finding_in_a_fact_counts_in_the_name_check():
    """Die Zählung person_name vor und nach der Bearbeitung kennt auch Befunde ohne Textart (an
    einem Fakt); sie lassen sich nie mit override erlauben."""
    src = _source()
    record = _without_text(src)
    keys = review._name_keys(record, SETTINGS, src, NAMES)
    assert keys == {}
    record["facts"].append(
        {"id": "f9", "field": "statementOfReasons", "lang": "de", "quote": NAMED}
    )
    assert review._name_keys(record, SETTINGS, src, NAMES) == {(None, "de"): 1}


# Übernehmen: Sätze anhängen


def test_append_to_an_empty_and_to_an_existing_kind():
    src = _source()
    record = _without_text(src)
    record["texts"] = {"de": {"summary": [{"text": SUMMARY[0], "facts": ["f1"]}]}}
    edits = [
        _edit("summaryEasy", 1, EASY[0], ["f1"]),
        _edit("summaryEasy", 2, EASY[1], ["n1"]),
        _edit("summary", 2, SUMMARY[1], ["n1"]),
        _edit("teaser", 1, TEASER, ["f1"]),
    ]
    new, changes, _, _ = _apply_one(record, _item(edits, [_fact(quote=Q2)]), src)
    de = new["texts"]["de"]
    assert list(de) == KINDS  # feste Folge, auch wenn eine Textart neu ist
    assert [s["text"] for s in de["summary"]] == SUMMARY
    assert [s["text"] for s in de["summaryEasy"]] == EASY
    assert [(c.kind, c.sentences) for c in changes if c.action == "edit"] == [
        ("teaser", [1]),
        ("summary", [2]),
        ("summaryEasy", [1, 2]),
    ]
    # Der neue Beleg steht am Eintrag der Bearbeitung, die ihn zuerst nennt
    edited = [x for x in new["review"]["history"] if x["action"] == "edited"]
    assert [x.get("facts") for x in edited] == [None, ["f3"], None]
    # Ersetzen, löschen, dann anhängen
    record = copy.deepcopy(new)
    record.pop("error", None)
    edits = [
        {"kind": "summary", "lang": "de", "sentence": 1, "delete": True},
        _edit("summary", 3, "Der Bund prüft danach die Berichte der Kantone.", ["f1"]),
    ]
    after, _, _, _ = _apply_one(record, _item(edits), src)
    assert [s["text"] for s in after["texts"]["de"]["summary"]] == [
        SUMMARY[1],
        "Der Bund prüft danach die Berichte der Kantone.",
    ]


def test_gap_or_delete_beyond_the_last_sentence_is_invalid():
    src = _source()
    record = _without_text(src)
    with pytest.raises(review.DraftError, match="teaser de hat keinen Satz 2; neue Sätze nur"):
        _apply_one(record, _item([_edit(n=2, facts=["f1"])]), src)
    edits = [_edit("summary", 1, SUMMARY[0], ["f1"]), _edit("summary", 3, SUMMARY[1], ["f1"])]
    with pytest.raises(review.DraftError, match="lückenlos hinten anhängen \\(ab Satz 1\\)"):
        _apply_one(record, _item(edits), src)
    delete = {"kind": "summary", "lang": "de", "sentence": 1, "delete": True}
    with pytest.raises(review.DraftError, match="summary de hat keinen Satz 1, neu laden"):
        _apply_one(record, _item([delete, _edit(facts=["f1"])]), src)


# Übernehmen: error fällt weg, Zusammenfassung


def test_error_falls_away_with_hand_text_only():
    src = _source()
    record = _without_text(src)
    # Bearbeitung in fr allein: kein Satz in de, error bleibt
    fr = _edit(text="La Confédération doit donner plus d’argent.", facts=["f1"], lang="fr")
    new, changes, _, _ = _apply_one(record, _item([fr]), src)
    assert new["error"] == "nur 1 geprüfte Fakten"
    assert not [c for c in changes if c.action == "hand_text"]
    # Satz in de: Freigabe von Hand in de, error fällt weg, ein Eintrag hand_text am Schluss
    new, changes, _, _ = _apply_one(record, _item([_edit()], [_fact()]), src)
    assert "error" not in new
    assert hand_languages(new, "teaser", SETTINGS) == ["de"]
    assert new["review"]["history"][-1] == {"date": TODAY, "action": "hand_text"}
    assert [x["action"] for x in new["review"]["history"]].count("hand_text") == 1
    assert changes[-1] == review.Change("26.999", "", "hand_text", ["de"])
    result = review.Result(changes=changes)
    md = review.summary_markdown(result)
    assert "- 26.999: 1 neuer Beleg von Hand markiert" in md
    assert "- 26.999: Text von Hand statt Fehler" in md
    assert "| 26.999 | teaser | bearbeitet | de | 1 |" in md
    assert "hand_text" not in md and "statt Fehler |" not in md
    # Nie Zitat, Satztext oder Fehlertext
    for secret in (Q1, TEASER, "Ortsverkehr", "geprüfte Fakten"):
        assert secret not in md
    assert review.commit_lines(result) == [
        "26.999 teaser: bearbeitet (de)",
        "26.999: 1 neuer Beleg von Hand markiert",
        "26.999: Text von Hand statt Fehler",
    ]


def test_belegliste_for_prompts_takes_facts_without_statement():
    """Ein Beleg von Hand hat keine Aussage; die Belegliste der Aufträge (Korrektur,
    Neuschreiben einer anderen Textart) bricht daran nicht."""
    lines = _belegliste(
        [
            {"id": "f1", "field": "submittedText", "statement": "S", "quote": "Q"},
            {"id": "f3", "field": "submittedText", "lang": "de", "quote": "R"},
        ]
    )
    assert (
        lines == "- f1 (Feld submittedText): S (Zitat: «Q»)\n- f3 (Feld submittedText): Zitat «R»"
    )


# Dashboard: amtlicher Text pro Session


def test_dashboard_sources_per_session(stored, export):  # noqa: F811
    root = stored["raw"][0].parents[3]
    kw = {"raw": root, "content": stored["content"], "commit": "abc1234", "now": NOW}
    data, files = dashboard.build_with_sources(SETTINGS, export, **kw)
    assert data == dashboard.build(SETTINGS, export, **kw)
    # 20260001 (Sessionen 5215, 5216) und 20260002 nur in 5216; 20260003 hat keine Datei,
    # 20269000 keine Rohdaten
    assert list(files) == [5216]
    five = files[5216]
    assert list(five) == ["generatedAt", "fieldLabels", "businesses"]
    assert five["generatedAt"] == data["generatedAt"]
    assert list(five["businesses"]) == ["20260001", "20260002"]
    src = stored["sources"][20260001]
    entry = five["businesses"]["20260001"]
    # Nur de, Felder in der Folge title und source.fields, leere weg, Text unverändert
    assert list(entry) == ["title", "initialSituation"]
    assert entry == {k: src.fields["de"][k] for k in ("title", "initialSituation")}
    assert "Botschaft zur Änderung" in entry["initialSituation"]
    assert five["fieldLabels"]["submittedText"] == "eingereichter Text"
    assert list(five["fieldLabels"]) == ["title", *SETTINGS.source_fields]
    # Jedes Geschäft genau einmal
    ids = [bid for f in files.values() for bid in f["businesses"]]
    assert len(ids) == len(set(ids))
    # Ohne Rohdaten kein amtlicher Text
    assert dashboard.build_with_sources(SETTINGS, export, content=stored["content"])[1] == {}


def test_cli_dashboard_writes_sources(stored, export, tmp_path, capsys):  # noqa: F811
    root = stored["raw"][0].parents[3]
    out, folder = tmp_path / "dash" / "ki-texte.json", tmp_path / "dash" / "quellen"
    args = ["dashboard", "--export", str(export), "--out", str(out), "--raw", str(root)]
    main([*args, "--content", str(stored["content"]), "--commit", "x", "--sources", str(folder)])
    assert sorted(p.name for p in folder.iterdir()) == ["5216.json"]
    data = json.loads((folder / "5216.json").read_text(encoding="utf-8"))
    assert sorted(data["businesses"]) == ["20260001", "20260002"]
    assert "Amtlicher Text: 2 Geschäfte in 1 Dateien" in capsys.readouterr().out
    # Die Dashboard-Datei selbst trägt keinen amtlichen Text
    assert "fieldLabels" not in json.loads(out.read_text(encoding="utf-8"))
    no_raw = ["dashboard", "--export", str(export), "--out", str(out), "--sources", str(folder)]
    with pytest.raises(SystemExit, match="--sources braucht --raw"):
        main(no_raw)


def test_dashboard_history_names_hand_text():
    record = {
        "generated": {"date": "2026-12-17", "writer": {"key": "gemma-4-31b"}},
        "review": {
            "history": [
                {
                    "date": "2026-12-17",
                    "kind": "teaser",
                    "action": "edited",
                    "languages": ["de"],
                    "sentences": [1],
                    "facts": ["f3", "f4"],
                },
                {"date": "2026-12-17", "action": "hand_text"},
            ]
        },
    }
    history = dashboard._history(record, SETTINGS)
    assert [x["what"] for x in history] == ["geschrieben", "bearbeitet", "von Hand geschrieben"]
    assert history[1]["detail"] == "Kurztext: de, Satz 1 · 2 neue Belege von Hand markiert"
    assert history[2]["detail"] == ""


# Ende zu Ende: de von Hand schreiben, fr und it per Häkchen übersetzen


def _translate_server(log: list):
    def handler(request):
        body = json.loads(request.content)
        log.append(body)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        assert "Du übersetzt" in system, "nur Übersetzungen, keine KI-Prüfung"
        content = translation_answer(system, user, TRANSLATED)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    return httpx.MockTransport(handler)


@pytest.fixture
def hand(tmp_path):
    """Rohdaten mit einem Vorstoss ohne Text (wie 24.472) und seine Datei mit error."""
    root = tmp_path / "raw"
    _snapshot(root)
    snapshots = find_snapshots(root)
    sel = runner.select(SETTINGS, snapshots, ids=str(BID))
    names = runner.names_for(snapshots, SETTINGS)
    content = tmp_path / "content"
    store.write(_without_text(sel.sources[BID], names), content)
    return {"root": root, "sel": sel, "names": names, "content": content}


def _hand_draft(content) -> dict:
    edits = [
        _edit("teaser", 1, TEASER, ["n1"]),
        _edit("summary", 1, SUMMARY[0], ["f1", "n1"]),
        _edit("summary", 2, SUMMARY[1], ["n2"]),
        _edit("summaryEasy", 1, EASY[0], ["n1"]),
        _edit("summaryEasy", 2, EASY[1], ["n2"]),
    ]
    item = _item(
        edits,
        [_fact(quote=Q1), _fact(ref="n2", quote=Q2)],
        translate={"session": 5216, "kinds": KINDS},
    )
    item["base"] = store.file_hash(store.path_for(BID, content))
    return {"businesses": {str(BID): item}}


def test_hand_text_for_a_business_without_text_end_to_end(hand, api):  # noqa: F811
    content, sel, names = hand["content"], hand["sel"], hand["names"]
    src = sel.sources[BID]
    before = store.load(BID, content)
    assert before["error"] and translate_blocked(before, SETTINGS) == "no_text"
    # apply-draft mit Rohdaten, wie im Job «pruefen» von inhalte.yml
    path = hand["root"].parent / "entwurf.json"
    path.write_text(json.dumps(_hand_draft(content)), encoding="utf-8")
    summary, jobs = hand["root"].parent / "ki.md", hand["root"].parent / "uebersetzen.json"
    main(
        [
            "apply-draft",
            str(path),
            "--summary",
            str(summary),
            "--raw",
            str(hand["root"]),
            "--content",
            str(content),
            "--translate-out",
            str(jobs),
        ]
    )
    after = store.load(BID, content)
    assert "error" not in after
    assert after["facts"][1:] == [
        {"id": "f3", "field": "submittedText", "lang": "de", "quote": Q1},
        {"id": "f4", "field": "submittedText", "lang": "de", "quote": Q2},
    ]
    history = after["review"]["history"]
    assert [(x["action"], x.get("kind"), x.get("facts")) for x in history] == [
        ("edited", "teaser", ["f3"]),
        ("edited", "summary", ["f4"]),
        ("edited", "summaryEasy", None),
        ("hand_text", None, None),
    ]
    assert json.loads(jobs.read_text(encoding="utf-8")) == [
        {"number": "26.999", "session": 5216, "kinds": KINDS}
    ]
    md = summary.read_text(encoding="utf-8")
    assert "26.999: 2 neue Belege von Hand markiert" in md
    assert "26.999: Text von Hand statt Fehler" in md
    assert all(x not in md for x in (Q1, Q2, TEASER, *SUMMARY, *EASY))
    # monitor texts check: in de kein Befund fail, fehlt nur fr und it; KI-Prüfung fehlt (warn)
    assert runner.check_rules(sel, SETTINGS, names, content) == {"fail": 1}
    after = store.load(BID, content)
    fails = {(x["check"], x.get("lang")) for x in after["checks"]["rules"] if x["level"] == "fail"}
    assert fails == {("missing_text", "fr"), ("missing_text", "it")}
    assert "ai_check_missing" in {x["check"] for x in after["checks"]["rules"]}
    # de in allen drei Textarten von Hand freigegeben, fr und it fällig, ohne KI-Prüfung
    state = release_state(after, SETTINGS, src.hash(), names)
    for kind in KINDS:
        assert state.kinds[kind].langs == {"de": HAND, "fr": MISSING, "it": MISSING}
        assert translate_due(after, SETTINGS, kind, src.hash(), CHECKER.family) == ["fr", "it"]
    assert translate_blocked(after, SETTINGS, src.hash(), CHECKER.family) is None
    # Dashboard: nicht mehr «ohne», Verlauf «von Hand geschrieben», Häkchen wirkt
    entry = dashboard.business_entry(
        after, store.path_for(BID, content), [5216], SETTINGS, set(), src.hash(), None, names
    )
    assert entry["state"] != "ohne" and entry["error"] is None
    assert entry["kinds"]["summary"]["translateDue"] == ["fr", "it"]
    assert "von Hand geschrieben" in [x["what"] for x in entry["history"]]
    assert entry["facts"]["f3"] == {"quote": Q1, "field": "submittedText", "lang": "de"}
    # Kein Lauf schreibt die Textarten mit Eingriff neu
    assert decide(after, src, WRITER, SETTINGS, force=True) == "skip"
    assert rewrite_kinds(after, SETTINGS) == ()
    # fr und it per Häkchen (texte.yml force translate): nur Übersetzung, keine KI-Prüfung
    log: list = []
    api["transport"] = _translate_server(log)
    result = runner.run(
        SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content, translate=tuple(KINDS)
    )
    assert result.error is None and not result.translate_failed
    assert _systems(log) == ["translate", "translate"]
    done = store.load(BID, content)
    assert done["texts"]["de"] == after["texts"]["de"]
    assert done["checks"]["ai"] is None
    assert not [x for x in done["checks"]["rules"] if x["level"] == "fail"]
    state = release_state(done, SETTINGS, src.hash(), names)
    assert state.released == tuple(KINDS)
    for kind in KINDS:
        assert state.kinds[kind].langs == {"de": HAND, "fr": RELEASED, "it": RELEASED}
        assert translate_due(done, SETTINGS, kind, src.hash(), CHECKER.family) == []
    # K18 nennt nur die fehlende KI-Prüfung; force translate übernimmt die Datei ohne die Liste
    assert runner.publish_reasons(done, src, SETTINGS) == ["ai_check_missing"]
    # Export: Sätze mit den markierten Stellen als Beleg, wie jeder Beleg
    out, reason = export_record(done, src, settings=SETTINGS, names=names)
    assert reason == ""
    assert out["teaser"]["de"][0]["facts"] == [
        {"id": "f3", "field": "submittedText", "lang": "de", "quote": Q1}
    ]
    assert out["teaser"]["fr"][0]["facts"][0]["id"] == "f3"
    assert out["review"]["kinds"]["summary"]["languages"] == ["de"]
    # Befunde wie in der CI (tests/test_texts_content.py): gespeichert gleich frisch
    stored_rules = sorted(
        json.dumps(x, sort_keys=True)
        for x in done["checks"]["rules"]
        if x["check"] not in ("quote_not_found", "person_name", "german_word", "glossary_form")
    )
    fresh = sorted(json.dumps(x, sort_keys=True) for x in rule_findings(done, SETTINGS))
    assert stored_rules == fresh


def test_file_without_writer_and_ai_check_translates_too(hand):
    """Datei ohne checks.ai und mit generated ohne writer: Nach dem Handtext nennt
    translate_due fr und it, translate_blocked keinen Grund, release_state de von Hand."""
    content, sel, names = hand["content"], hand["sel"], hand["names"]
    src = sel.sources[BID]
    store.write(_without_text(src, names, writer=False), content)
    review.apply_draft(
        review.parse(_hand_draft(content), SETTINGS), SETTINGS, sel.sources, names, content
    )
    after = store.load(BID, content)
    assert "error" not in after and "writer" not in after["generated"]
    assert translate_blocked(after, SETTINGS, src.hash(), CHECKER.family) is None
    for kind in KINDS:
        assert translate_due(after, SETTINGS, kind, src.hash(), CHECKER.family) == ["fr", "it"]
        assert release_state(after, SETTINGS, src.hash(), names).kinds[kind].langs["de"] == HAND


def test_normal_run_after_hand_text_keeps_it(hand, api):  # noqa: F811
    """Ein normaler Lauf der Session nach dem Handtext (vor der Übersetzung): kein Neuschreiben
    (Eingriff von Hand), keine KI-Prüfung der deutschen Sätze, de bleibt Wort für Wort."""
    content, sel, names = hand["content"], hand["sel"], hand["names"]
    review.apply_draft(
        review.parse(_hand_draft(content), SETTINGS), SETTINGS, sel.sources, names, content
    )
    before = store.load(BID, content)
    log: list = []
    api["transport"] = _translate_server(log)
    result = runner.run(SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content)
    assert result.error is None
    assert result.generated[BID] == "skipped" and log == []
    after = store.load(BID, content)
    assert after["texts"] == before["texts"] and "error" not in after
    # Die KI-Prüfung lässt de von Hand aus: hier ohne einen Satz, ohne Aufruf eines Modells
    assert result.checked[BID] == "checked" and after["checks"]["ai"]["sentences"] == 0
    # K18 hält die Datei zurück (fr und it fehlen), texte.yml übernimmt sie wegen fail trotzdem
    assert runner.publish_reasons(after, sel.sources[BID], SETTINGS) == ["status_fail"]
