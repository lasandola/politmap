"""Entwurf aus dem Dashboard KI-Texte übernehmen (`apply-draft`, docs/texte.md «Freigabe von
Hand»): Form, Basis-Hash, Aktionen, Bearbeitungen, Regeln danach, Zusammenfassung ohne
Satztext und ohne Namen."""

import copy
import json
from datetime import date

import pytest

from pipeline.texts import review, store
from pipeline.texts import run as runner
from pipeline.texts.__main__ import main
from pipeline.texts.checks import kind_hash, kind_hashes, lang_hash, release_state, texts_hash
from tests.test_texts_rewrite import NO_REWRITE, SETTINGS, _server, _summary_finding
from tests.test_texts_run import api, raw  # noqa: F401

BID = 20260001
TODAY = date.today().isoformat()
NEW = "Der Bundesrat will das Testgesetz in einem Punkt ändern."


@pytest.fixture
def stored(api, raw, tmp_path):  # noqa: F811
    """Zwei gespeicherte Texte (KI-Prüfung meldet die Zusammenfassung), Quellen und Namen."""
    log: list = []
    api["transport"] = _server(log, lambda n: [_summary_finding()])
    content = tmp_path / "content"
    sel = runner.select(NO_REWRITE, raw, ids="20260001,20260002")
    result = runner.run(
        NO_REWRITE,
        sel,
        SETTINGS.model("gemma-4-31b"),
        SETTINGS.model("mistral-small-4"),
        no_lms=True,
        content=content,
    )
    assert result.error is None
    names = runner.names_for(raw, SETTINGS)
    return {"content": content, "sources": sel.sources, "names": names, "raw": raw}


def _draft(content, bid=BID, actions=(), edits=(), base=None) -> dict:
    base = base or store.file_hash(store.path_for(bid, content))
    return {"base": base, "actions": list(actions), "edits": list(edits)}


def _apply(stored, drafts: dict):
    parsed = review.parse({"businesses": {str(k): v for k, v in drafts.items()}}, SETTINGS)
    return review.apply_draft(
        parsed, SETTINGS, stored["sources"], stored["names"], stored["content"]
    )


def test_edit_and_approve(stored):
    content = stored["content"]
    before = store.load(BID, content)
    assert before["checks"]["status"] == "fail"
    assert release_state(before, SETTINGS).kinds["summary"].state == "blocked"
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": f"  {NEW} ", "facts": ["f1"]}
    approve = {"kind": "summary", "action": "approve", "languages": ["fr", "it"]}
    result = _apply(stored, {BID: _draft(content, actions=[approve], edits=[edit])})
    after = store.load(BID, content)
    # Anderer Text: von Hand geschrieben (hand, seit 0.20.2)
    assert after["texts"]["de"]["summary"][0] == {"text": NEW, "facts": ["f1"], "hand": True}
    assert after["texts"]["fr"] == before["texts"]["fr"]
    assert after["review"]["kinds"] == {
        "summary": {
            "status": "approved",
            "date": TODAY,
            "languages": ["de", "fr", "it"],
            "hashes": {x: lang_hash(after, "summary", x) for x in ("de", "fr", "it")},
            "edited": ["de"],
        }
    }
    assert after["review"]["history"] == [
        {
            "date": TODAY,
            "kind": "summary",
            "action": "edited",
            "languages": ["de"],
            "sentences": [1],
        },
        {"date": TODAY, "kind": "summary", "action": "approved", "languages": ["fr", "it"]},
    ]
    assert list(after["review"])[:6] == ["status", "date", "languages", "note", "kinds", "history"]
    # KI-Prüfung bleibt für die übrigen Textarten aktuell, die Zusammenfassung ist veraltet,
    # aber in allen Sprachen von Hand freigegeben
    outdated = [x for x in after["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert [x.get("text") for x in outdated] == ["summary"]
    state = release_state(after, SETTINGS)
    assert state.released == ("teaser", "summary", "summaryEasy")
    assert state.kinds["summary"].state == "hand"
    # Nur die Datei des Entwurfs
    assert [p.name for p in result.written] == [f"{BID}.yaml"]
    md = review.summary_markdown(result)
    assert "| 26.999 | summary | bearbeitet | de | 1 |" in md
    assert "| 26.999 | summary | freigegeben | fr, it | – |" in md
    assert "Keine neuen harten Befunde." in md
    assert NEW not in md and "Bundesrat" not in md
    assert review.commit_lines(result) == [
        "26.999 summary: bearbeitet (de)",
        "26.999 summary: freigegeben (fr, it)",
    ]


def test_kind_hashes_are_backfilled_from_before_the_edit(stored):
    content = stored["content"]
    record = store.load(BID, content)
    record["checks"]["ai"].pop("kindHashes")
    assert record["checks"]["ai"]["textsHash"] == texts_hash(record)
    store.write(record, content)
    expected = kind_hashes(record, SETTINGS)
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    _apply(stored, {BID: _draft(content, edits=[edit])})
    after = store.load(BID, content)
    assert after["checks"]["ai"]["kindHashes"] == expected
    assert expected["teaser"] == kind_hash(after, "teaser", SETTINGS.languages)
    assert expected["summary"] != kind_hash(after, "summary", SETTINGS.languages)
    # Passt textsHash schon vorher nicht mehr: kein Nachtrag, die Prüfung gilt für keine Textart
    stale = store.load(20260002, content)
    stale["checks"]["ai"].pop("kindHashes")
    stale["checks"]["ai"]["textsHash"] = "alt"
    store.write(stale, content)
    _apply(stored, {20260002: _draft(content, 20260002, edits=[edit])})
    after = store.load(20260002, content)
    assert "kindHashes" not in after["checks"]["ai"]
    outdated = [x for x in after["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert outdated and "text" not in outdated[0]


def test_conflict_with_a_newer_file(stored):
    content = stored["content"]
    path = store.path_for(BID, content)
    digest = store.file_hash(path)
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    with pytest.raises(review.DraftError, match="inzwischen geändert"):
        _apply(stored, {BID: _draft(content, actions=[approve], base="0" * 64)})
    assert store.file_hash(path) == digest


def test_all_or_nothing(stored):
    content = stored["content"]
    first = store.file_hash(store.path_for(BID, content))
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    bad = {"kind": "summary", "lang": "de", "sentence": 9, "text": NEW, "facts": ["f1"]}
    with pytest.raises(review.DraftError, match="keinen Satz 9"):
        _apply(
            stored,
            {
                BID: _draft(content, actions=[approve]),
                20260002: _draft(content, 20260002, edits=[bad]),
            },
        )
    assert store.file_hash(store.path_for(BID, content)) == first


def _one(**item) -> dict:
    """Entwurf mit einem Geschäft und gültiger Form der Basis."""
    return {"businesses": {"1": {"base": "a" * 64, **item}}}


def _act(*actions) -> dict:
    return _one(actions=list(actions))


def _edit(*edits, actions=()) -> dict:
    return _one(edits=list(edits), actions=list(actions))


def _de(**edit) -> dict:
    return {"kind": "summary", "lang": "de", "sentence": 1, **edit}


@pytest.mark.parametrize(
    "data, message",
    [
        ([], "JSON-Objekt"),
        ({"businesses": {}, "other": 1}, "unbekannte Angabe other"),
        ({"businesses": {"x1": {}}}, "ungültige Geschäfts-ID"),
        ({"businesses": {"1": {"base": "abc", "actions": []}}}, "base muss"),
        (_one(), "keine Aktion"),
        (_one(actions=[], edits=[], note="x"), "unbekannte Angabe note"),
        (_act({"kind": "lead", "action": "reset"}), "unbekannte Textart"),
        (_act({"kind": "teaser", "action": "ok"}), "unbekannte Aktion"),
        (_act({"kind": "teaser", "action": "approve"}), "approve braucht languages"),
        (_act({"kind": "teaser", "action": "approve", "languages": ["de", "de"]}),
         "approve braucht languages"),
        (_act({"kind": "teaser", "action": "approve", "languages": ["rm"]}),
         "approve braucht languages"),
        (_act({"kind": "teaser", "action": "reject", "languages": ["de"]}),
         "reject ohne languages"),
        (_act({"kind": "teaser", "action": "reset"}, {"kind": "teaser", "action": "reject"}),
         "zweite Aktion"),
        (_edit(_de(delete=True), actions=[{"kind": "summary", "action": "reject"}]),
         "zugleich reject"),
        (_edit(_de(lang="rm", delete=True)), "unbekannte Sprache"),
        (_edit(_de(sentence=0, delete=True)), "Satznummer"),
        (_edit(_de(sentence=True, delete=True)), "Satznummer"),
        (_edit(_de(delete=True), _de(delete=True)), "doppelt"),
        (_edit(_de(text=" ", facts=[])), "text fehlt"),
        (_edit(_de(text="x" * 1001, facts=[])), "länger als 1000"),
        (_edit(_de(text="x", facts="f1")), "facts muss"),
        (_edit(_de(text="x", facts=["f1", "f1"])), "facts muss"),
        (_edit(_de(delete=True, text="x")), "delete nur"),
        (_edit(_de(delete=False)), "delete nur"),
    ],
)  # fmt: skip
def test_invalid_drafts(data, message):
    with pytest.raises(review.DraftError, match=message):
        review.parse(data, SETTINGS)


def test_page_texts_in_the_same_draft_are_ignored():
    assert review.parse({"files": {"x": 1}, "base": "y"}, SETTINGS) == {}
    assert review.parse({"files": {}, "businesses": {}}, SETTINGS) == {}


def test_draft_as_the_redaktion_delivers_it(stored):
    """Form von GET api/entwurf/<id> (deploy/redaktion/index.php): created, files, base und
    businesses. Am 16.12.2026 scheiterte jede Übernahme an «unbekannte Angabe created»."""
    content = stored["content"]
    approve = {"kind": "summary", "action": "approve", "languages": ["de"]}
    draft = {
        "created": 1797456498,
        "files": {},
        "base": {},
        "businesses": {str(BID): _draft(content, actions=[approve])},
    }
    assert set(review.parse(draft, SETTINGS)) == {BID}


def test_edit_checks_facts_and_languages_against_the_file(stored):
    content = stored["content"]
    unknown = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f9"]}
    with pytest.raises(review.DraftError, match="f9 steht nicht in der Belegliste"):
        _apply(stored, {BID: _draft(content, edits=[unknown])})
    record = store.load(BID, content)
    record["texts"]["it"]["teaser"] = []
    store.write(record, content)
    approve = {"kind": "teaser", "action": "approve", "languages": ["it"]}
    with pytest.raises(review.DraftError, match="teaser it hat keine Sätze"):
        _apply(stored, {BID: _draft(content, actions=[approve])})


def test_new_hard_findings_are_reported_without_text(stored):
    """Neue harte Befunde ausser person_name sind erlaubt und stehen in der Zusammenfassung,
    ohne Satztext."""
    content = stored["content"]
    edits = [
        {"kind": "summary", "lang": "fr", "sentence": 2, "text": "Sans preuve.", "facts": []},
        {"kind": "summaryEasy", "lang": "it", "sentence": 2, "delete": True},
    ]
    result = _apply(stored, {BID: _draft(content, edits=edits)})
    after = store.load(BID, content)
    hard = {(x["check"], x.get("lang"), x.get("text")) for x in after["checks"]["rules"]}
    assert ("sentence_without_fact", "fr", "summary") in hard
    assert len(after["texts"]["it"]["summaryEasy"]) == 1
    assert after["review"]["history"][-1]["deleted"] == [2]
    # Eine Bearbeitung gibt die Sprache frei, harte Befunde sperren trotzdem
    assert after["review"]["kinds"]["summary"]["languages"] == ["fr"]
    assert "summary" not in release_state(after, SETTINGS).released
    md = review.summary_markdown(result)
    assert "26.999: sentence_without_fact (Satz ohne Beleg), summary, fr" in md
    assert "Sans preuve" not in md


NAMED = "Laut Muster soll das Gesetz gelten."  # erfundener Name aus den Testdaten


def test_edit_naming_a_member_invalidates_the_whole_draft(stored):
    """Bearbeitung mit neuem Befund person_name: ganzer Entwurf ungültig, keine Datei geändert,
    Meldung ohne Satztext und ohne Namen (docs/texte.md, Entwurf übernehmen)."""
    content = stored["content"]
    paths = [store.path_for(b, content) for b in (BID, 20260002)]
    digests = [store.file_hash(p) for p in paths]
    named = {"kind": "summary", "lang": "fr", "sentence": 1, "text": NAMED, "facts": ["f1"]}
    fine = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    with pytest.raises(review.DraftError) as e:
        _apply(
            stored,
            {
                BID: _draft(content, actions=[approve], edits=[fine]),
                20260002: _draft(content, 20260002, edits=[named]),
            },
        )
    message = str(e.value)
    expected = "26.999 summary fr: Bearbeitung nennt vermutlich ein Ratsmitglied, nicht übernommen"
    assert message == expected
    assert [store.file_hash(p) for p in paths] == digests
    md = review.summary_markdown(review.Result(), message)
    assert "Muster" not in md and "Laut" not in md
    # Mehrere Stellen: jede genannt, in der Folge Textart, Sprache
    edits = [
        {"kind": "summaryEasy", "lang": "it", "sentence": 1, "text": NAMED, "facts": ["f1"]},
        {"kind": "teaser", "lang": "de", "sentence": 1, "text": NAMED, "facts": ["f1"]},
    ]
    with pytest.raises(review.DraftError) as e:
        _apply(stored, {BID: _draft(content, edits=edits)})
    assert str(e.value).startswith("26.999 teaser de: Bearbeitung nennt")
    assert "; 26.999 summaryEasy it: Bearbeitung nennt" in str(e.value)
    assert store.file_hash(paths[0]) == digests[0]


def test_name_already_in_the_text_does_not_block(stored):
    """Nur mehr Befunde person_name als vorher sperren: Eine Bearbeitung, die einen schon
    gespeicherten Namen in einem anderen Satz stehen lässt, geht durch und entfernt ihn nicht
    still; ein Satz, der den Namen entfernt, ebenso."""
    content = stored["content"]
    record = store.load(BID, content)
    record["texts"]["de"]["summary"][0]["text"] = NAMED
    store.write(record, content)
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    _apply(stored, {BID: _draft(content, edits=[edit])})
    after = store.load(BID, content)
    assert after["texts"]["de"]["summary"][0]["text"] == NEW
    assert not [x for x in after["checks"]["rules"] if x["check"] == "person_name"]
    # Name schon im Text, Bearbeitung eines anderen Satzes derselben Sprache: gleich viele
    record = store.load(20260002, content)
    record["texts"]["de"]["summary"][0]["text"] = NAMED
    store.write(record, content)
    other = {"kind": "summary", "lang": "de", "sentence": 2, "text": NEW, "facts": ["f1"]}
    _apply(stored, {20260002: _draft(content, 20260002, edits=[other])})
    after = store.load(20260002, content)
    assert [x["check"] for x in after["checks"]["rules"]].count("person_name") == 1


def test_edit_without_member_names_is_refused(stored):
    """Ohne Namen aus den Rohdaten lässt sich person_name nicht prüfen: keine Bearbeitung."""
    content = stored["content"]
    digest = store.file_hash(store.path_for(BID, content))
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    parsed = review.parse({"businesses": {str(BID): _draft(content, edits=[edit])}}, SETTINGS)
    with pytest.raises(review.DraftError, match="nicht prüfbar"):
        review.apply_draft(parsed, SETTINGS, stored["sources"], None, content)
    assert store.file_hash(store.path_for(BID, content)) == digest
    # Freigabe ohne Bearbeitung braucht die Namen nicht
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    parsed = review.parse({"businesses": {str(BID): _draft(content, actions=[approve])}}, SETTINGS)
    assert review.apply_draft(parsed, SETTINGS, stored["sources"], None, content).changes


def test_reject_reset_and_no_op(stored):
    content = stored["content"]
    path = store.path_for(BID, content)
    reject = {"kind": "summaryEasy", "action": "reject"}
    _apply(stored, {BID: _draft(content, actions=[reject])})
    after = store.load(BID, content)
    assert after["review"]["kinds"]["summaryEasy"] == {
        "status": "rejected",
        "date": TODAY,
        "languages": [],
        "hashes": {},
        "edited": [],
    }
    assert "summaryEasy" not in release_state(after, SETTINGS).released
    # Schon so gespeichert: keine Änderung, Datei unverändert
    digest = store.file_hash(path)
    result = _apply(stored, {BID: _draft(content, actions=[reject])})
    assert result.changes == [] and store.file_hash(path) == digest
    assert "Keine Änderung" in review.summary_markdown(result)
    reset = {"kind": "summaryEasy", "action": "reset"}
    result = _apply(stored, {BID: _draft(content, actions=[reset])})
    after = store.load(BID, content)
    assert "kinds" not in after["review"]
    assert [x["action"] for x in after["review"]["history"]] == ["rejected", "reset"]
    assert review.commit_lines(result) == ["26.999 summaryEasy: Eingriff aufgehoben"]


def test_approval_keeps_valid_languages_and_drops_stale_ones(stored):
    content = stored["content"]
    approve = {"kind": "teaser", "action": "approve", "languages": ["de", "fr"]}
    _apply(stored, {BID: _draft(content, actions=[approve])})
    record = store.load(BID, content)
    record["texts"]["fr"]["teaser"][0]["text"] = "Texte modifié par le modèle."
    store.write(record, content)
    approve = {"kind": "teaser", "action": "approve", "languages": ["it"]}
    _apply(stored, {BID: _draft(content, actions=[approve])})
    entry = store.load(BID, content)["review"]["kinds"]["teaser"]
    assert entry["languages"] == ["de", "it"]  # fr verfallen (Text geändert)


def test_cli_apply_draft(stored, tmp_path, capsys):
    content = stored["content"]
    root = stored["raw"][0].parents[3]
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    draft = tmp_path / "entwurf.json"
    other = store.file_hash(store.path_for(20260002, content))
    payload = {
        "files": {"seiten/start.json": {}},
        "businesses": {str(BID): _draft(content, edits=[edit])},
    }
    draft.write_text(json.dumps(payload), encoding="utf-8")
    summary = tmp_path / "out" / "zusammenfassung.md"
    args = ["apply-draft", str(draft), "--summary", str(summary), "--raw", str(root)]
    main([*args, "--content", str(content)])
    out = capsys.readouterr().out
    assert "26.999 summary: bearbeitet (de)" in out and NEW not in out
    assert "| 26.999 | summary | bearbeitet | de | 1 |" in summary.read_text(encoding="utf-8")
    assert store.file_hash(store.path_for(20260002, content)) == other
    # Derselbe Entwurf noch einmal: Basis passt nicht mehr, Exit ungleich 0
    with pytest.raises(SystemExit) as e:
        main([*args, "--content", str(content)])
    assert "inzwischen geändert" in str(e.value.code)
    assert "nicht übernommen" in summary.read_text(encoding="utf-8")
    # Ungültiges JSON
    draft.write_text("{", encoding="utf-8")
    with pytest.raises(SystemExit, match="nicht lesbar"):
        main([*args, "--content", str(content)])
    # Ohne Rohdaten
    draft.write_text(json.dumps({"businesses": {str(BID): _draft(content, edits=[edit])}}))
    with pytest.raises(SystemExit, match="keine Rohdaten"):
        main([*args[:4], "--raw", str(tmp_path / "leer"), "--content", str(content)])
    # Bearbeitung nennt ein Ratsmitglied: Exit ungleich 0, Datei gleich, nichts vom Satz im Log
    digest = store.file_hash(store.path_for(BID, content))
    named = {"kind": "teaser", "lang": "it", "sentence": 1, "text": NAMED, "facts": ["f1"]}
    draft.write_text(json.dumps({"businesses": {str(BID): _draft(content, edits=[named])}}))
    with pytest.raises(SystemExit) as e:
        main([*args, "--content", str(content)])
    assert "26.999 teaser it: Bearbeitung nennt vermutlich ein Ratsmitglied" in str(e.value.code)
    assert store.file_hash(store.path_for(BID, content)) == digest
    text = summary.read_text(encoding="utf-8")
    assert "nicht übernommen" in text and "Muster" not in text and "Muster" not in str(e.value)


def test_draft_record_is_not_mutated(stored):
    """apply_business arbeitet auf einer Kopie: Ein Fehler lässt den gelesenen Stand gleich."""
    content = stored["content"]
    record = store.load(BID, content)
    original = copy.deepcopy(record)
    bad = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f9"]}
    with pytest.raises(review.DraftError):
        review.apply_business(
            record,
            {"base": "", "actions": [], "edits": [bad]},
            SETTINGS,
            stored["sources"][BID],
            stored["names"],
            TODAY,
        )
    assert record == original
