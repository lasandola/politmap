"""Übersetzung auf Klick nach einer Bearbeitung in de (config/texts.yaml 0.19.4, docs/texte.md
«Erzwungene Läufe»): Auftrag im Entwurf (translate), Aufträge aus apply-draft und der Lauf mit
--translate. Nur Attrappen, keine Aufrufe nach aussen, keine Kosten."""

import copy
import json
import re
import time

import httpx
import pytest

from pipeline.texts import dashboard, review, store
from pipeline.texts import run as runner
from pipeline.texts.__main__ import main
from pipeline.texts.checks import (
    ai_current,
    hand_edited_languages,
    hand_languages,
    kind_hash,
    lang_hash,
    release_state,
    stale_languages,
    texts_hash,
    translate_due,
    unchecked_translations,
)
from tests.test_texts_apply_draft import NEW, _apply, _draft, stored  # noqa: F401
from tests.test_texts_generate import (
    LANG_CODES,
    TEXTS,
    check_answer,
    translation_answer,
    wire,
)
from tests.test_texts_rewrite import CHECKER, SETTINGS, WRITER, _settings
from tests.test_texts_run import _systems, api, raw  # noqa: F401
from tests.texts_fixtures import TODAY

BID = 20260001
pytestmark = pytest.mark.usefixtures("fixed_today")
NEW_FR = "Le Conseil fédéral veut modifier la loi sur les tests sur un point."
NEW_IT = "Il Consiglio federale vuole modificare la legge sui test su un punto."
HAND_FR = "Les communes recevraient jusqu'à 1500 francs par année."


def _translations() -> dict:
    """Antwort des Schreibers auf die neue Übersetzung: anderer erster Satz der Zusammenfassung."""
    texts = copy.deepcopy(TEXTS)
    texts["fr"]["summary"][0]["text"] = NEW_FR
    texts["it"]["summary"][0]["text"] = NEW_IT
    return texts


def _reply(content) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(wire(content), ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
        },
    )


def _server(
    log: list, fail_translation=None, fail_check=None, findings=None, down=None, texts=None
):
    """Nachgebauter Server für den Lauf mit --translate: übersetzt mit _translations() (oder
    texts), prüft mit findings. fail_translation / fail_check: Sprache ohne gültige Antwort.
    down: Übersetzung in dieser Sprache trifft einen nicht erreichbaren Server."""

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "Du übersetzt" in system:
            lang = LANG_CODES[re.search(r"Zielsprache: (\w+)", system).group(1)]
            if lang == down:
                raise httpx.ConnectError("nicht erreichbar", request=request)
            log.append(body)
            if lang == fail_translation:
                return _reply("kein JSON")
            return _reply(translation_answer(system, user, texts or _translations()))
        log.append(body)
        if fail_check and f"[{fail_check}." in user:
            return _reply("kein JSON")
        return _reply(check_answer(user, findings))

    return httpx.MockTransport(handler)


def _edit_de(stored, extra_edits=(), actions=(), translate=True) -> review.Result:  # noqa: F811
    content = stored["content"]
    edits = [
        {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]},
        *extra_edits,
    ]
    item = _draft(content, edits=edits, actions=actions)
    if translate:
        item["translate"] = {"session": 5216, "kinds": ["summary"]}
    return _apply(stored, {BID: item})


def _translate(api, raw, content, log, kinds=("summary",), settings=SETTINGS, **server):  # noqa: F811
    api["transport"] = _server(log, **server)
    sel = runner.select(settings, raw, ids=str(BID))
    return runner.run(settings, sel, WRITER, CHECKER, no_lms=True, content=content, translate=kinds)


def _check_prompts(log: list) -> list[str]:
    """Satz-IDs in den Aufträgen an die KI-Prüfung."""
    ids = []
    for body in log:
        if _systems([body]) == ["check"]:
            ids += re.findall(r"^\[(\w+\.\w+\.\d+)\]", body["messages"][1]["content"], re.M)
    return ids


# Entwurf: Form


def _one(**translate) -> dict:
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "delete": True}
    item = {"base": "a" * 64, "edits": [edit], "translate": translate}
    return {"businesses": {"1": item}}


def test_parse_accepts_translate():
    data = _one(session=5216, kinds=["summary"])
    assert review.parse(data, SETTINGS)[1]["translate"] == {"session": 5216, "kinds": ["summary"]}
    # Ohne translate oder mit null: None
    data["businesses"]["1"].pop("translate")
    assert review.parse(data, SETTINGS)[1]["translate"] is None
    data["businesses"]["1"]["translate"] = None
    assert review.parse(data, SETTINGS)[1]["translate"] is None
    # Textarten in der Folge teaser, summary, summaryEasy
    edits = [
        {"kind": k, "lang": "de", "sentence": 1, "delete": True} for k in ("summaryEasy", "teaser")
    ]
    item = {"base": "a" * 64, "edits": edits}
    item["translate"] = {"session": 5216, "kinds": ["summaryEasy", "teaser"]}
    parsed = review.parse({"businesses": {"1": item}}, SETTINGS)
    assert parsed[1]["translate"]["kinds"] == ["teaser", "summaryEasy"]


@pytest.mark.parametrize(
    "translate, message",
    [
        ({"session": 521, "kinds": ["summary"]}, "vierstellige Session-ID"),
        ({"session": 52160, "kinds": ["summary"]}, "vierstellige Session-ID"),
        ({"session": "5216", "kinds": ["summary"]}, "vierstellige Session-ID"),
        ({"session": True, "kinds": ["summary"]}, "vierstellige Session-ID"),
        ({"kinds": ["summary"]}, "vierstellige Session-ID"),
        ({"session": 5216}, "translate braucht kinds"),
        ({"session": 5216, "kinds": []}, "translate braucht kinds"),
        ({"session": 5216, "kinds": ["lead"]}, "translate braucht kinds"),
        ({"session": 5216, "kinds": ["summary", "summary"]}, "translate braucht kinds"),
        ({"session": 5216, "kinds": ["summary"], "x": 1}, "unbekannte Angabe x"),
        # Ohne Bearbeitung in de im selben Entwurf
        ({"session": 5216, "kinds": ["teaser"]}, "translate teaser ohne Bearbeitung in de"),
    ],
)
def test_parse_rejects_invalid_translate(translate, message):
    with pytest.raises(review.DraftError, match=message):
        review.parse(_one(**translate), SETTINGS)


def test_parse_needs_an_edit_in_german():
    """Eine Bearbeitung in fr genügt nicht; die Meldung nennt keinen Satztext."""
    edit = {"kind": "summary", "lang": "fr", "sentence": 1, "text": "Phrase.", "facts": ["f1"]}
    item = {"base": "a" * 64, "edits": [edit], "translate": {"session": 5216, "kinds": ["summary"]}}
    with pytest.raises(review.DraftError) as e:
        review.parse({"businesses": {"1": item}}, SETTINGS)
    assert "ohne Bearbeitung in de" in str(e.value) and "Phrase" not in str(e.value)
    item["translate"] = []
    with pytest.raises(review.DraftError, match="translate muss ein Objekt"):
        review.parse({"businesses": {"1": item}}, SETTINGS)


# Entwurf übernehmen: Aufträge


def test_apply_draft_returns_jobs(stored):  # noqa: F811
    result = _edit_de(stored)
    assert result.translate == [{"number": "26.999", "session": 5216, "kinds": ["summary"]}]
    md = review.summary_markdown(result)
    assert "- 26.999 summary: fr und it werden neu übersetzt" in md
    assert NEW not in md
    assert review.commit_lines(result)[-1] == "26.999 summary: fr und it werden neu übersetzt"
    # Die Datei hält nichts vom Auftrag fest, die Übersetzung macht erst der Lauf
    after = store.load(BID, stored["content"])
    assert [x["action"] for x in after["review"]["history"]] == ["edited"]


def test_apply_draft_without_effective_german_edit_has_no_job(stored):  # noqa: F811
    content = stored["content"]
    record = store.load(BID, content)
    same = {"kind": "summary", "lang": "de", "sentence": 1, "facts": ["f1"]}
    same["text"] = record["texts"]["de"]["summary"][0]["text"]
    # de unverändert, Freigabe des Teasers ändert die Datei: kein Auftrag
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    item = _draft(content, edits=[same], actions=[approve])
    item["translate"] = {"session": 5216, "kinds": ["summary"]}
    result = _apply(stored, {BID: item})
    assert result.changes and result.translate == []
    assert "neu übersetzt" not in review.summary_markdown(result)


def test_cli_writes_translate_out(stored, tmp_path, capsys):  # noqa: F811
    content = stored["content"]
    root = stored["raw"][0].parents[3]
    edit = {"kind": "summary", "lang": "de", "sentence": 1, "text": NEW, "facts": ["f1"]}
    item = _draft(content, edits=[edit])
    item["translate"] = {"session": 5216, "kinds": ["summary"]}
    draft = tmp_path / "entwurf.json"
    draft.write_text(json.dumps({"businesses": {str(BID): item}}), encoding="utf-8")
    out = tmp_path / "out" / "uebersetzen.json"
    args = ["apply-draft", str(draft), "--raw", str(root), "--content", str(content)]
    main([*args, "--translate-out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert text == '[{"number": "26.999", "session": 5216, "kinds": ["summary"]}]\n'
    printed = capsys.readouterr().out
    assert "26.999 summary: fr und it werden neu übersetzt" in printed and NEW not in printed
    # Ungültiger Entwurf (Basis veraltet): leere Liste, Exit ungleich 0
    with pytest.raises(SystemExit):
        main([*args, "--translate-out", str(out)])
    assert json.loads(out.read_text(encoding="utf-8")) == []
    # Ohne Auftrag: leere Liste
    approve = {"kind": "teaser", "action": "approve", "languages": ["de"]}
    draft.write_text(json.dumps({"businesses": {str(BID): _draft(content, actions=[approve])}}))
    main([*args, "--translate-out", str(out)])
    assert out.read_text(encoding="utf-8") == "[]\n"


# Lauf mit --translate


def test_translate_replaces_fr_and_it_of_the_kind_only(api, stored, raw):  # noqa: F811
    content = stored["content"]
    _edit_de(stored)
    before = store.load(BID, content)
    state = release_state(before, SETTINGS)
    assert state.kinds["summary"].state == "blocked"
    # de von Hand: keine KI-Prüfung nötig, aber fr und it übersetzen noch die alte Fassung
    assert state.kinds["summary"].reasons == ["translation_stale"]
    assert state.kinds["summary"].stale == ["fr", "it"]
    assert state.kinds["summary"].langs == {"de": "hand", "fr": "blocked", "it": "blocked"}
    log: list = []
    result = _translate(api, raw, content, log)
    assert result.error is None
    # Ein Auftrag pro Sprache, dann die KI-Prüfung nur der neuen Sätze in fr und it
    assert _systems(log) == ["translate", "translate", "check", "check"]
    assert _check_prompts(log) == ["fr.summary.1", "fr.summary.2", "it.summary.1", "it.summary.2"]
    translate_users = [b["messages"][1]["content"] for b in log[:2]]
    assert all(NEW in u and "Zu übersetzen: " in u for u in translate_users)
    assert "Zu übersetzen: fr.summary.1, fr.summary.2" in translate_users[0]
    after = store.load(BID, content)
    # de Wort für Wort, übrige Textarten unverändert, Sätze und Belege wie in de
    assert after["texts"]["de"] == before["texts"]["de"]
    for lang in ("fr", "it"):
        for kind in ("teaser", "summaryEasy"):
            assert after["texts"][lang][kind] == before["texts"][lang][kind]
        facts = [s["facts"] for s in after["texts"][lang]["summary"]]
        assert facts == [s["facts"] for s in after["texts"]["de"]["summary"]]
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    assert after["texts"]["it"]["summary"][0]["text"] == NEW_IT
    # Verlauf (seit 0.20.2 mit dem Modell, das übersetzt hat), Prüfung pro Textart aktuell,
    # Befund in de bleibt (keine KI-Prüfung in de)
    assert after["review"]["history"][-1] == {
        "date": TODAY,
        "kind": "summary",
        "action": "translated",
        "languages": ["fr", "it"],
        "writer": WRITER.key,
        "model": WRITER.model,
    }
    ai = after["checks"]["ai"]
    assert ai["kindHashes"]["summary"] == kind_hash(after, "summary", SETTINGS.languages)
    assert all(ai_current(after, k, SETTINGS) for k in ("teaser", "summary", "summaryEasy"))
    assert ai["textsHash"] == texts_hash(after)
    assert ai["findings"] == before["checks"]["ai"]["findings"]
    assert [x["lang"] for x in ai["findings"]] == ["de"]
    assert ai["model"] == before["checks"]["ai"]["model"]
    assert not [x for x in after["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    # Die Zusammenfassung erscheint wieder: de von Hand, fr und it geprüft
    assert "summary" in release_state(after, SETTINGS).released
    assert after["review"]["kinds"] == before["review"]["kinds"]
    # K18: Die Prüfung gilt wieder für alle Texte; zurück hält nur der Befund in de (fail,
    # der Lauf übernimmt die Datei trotzdem nach main)
    src = runner.select(SETTINGS, raw, ids=str(BID)).sources[BID]
    assert runner.publish_reasons(before, src, SETTINGS) == [
        "status_fail",
        "ai_check_outdated",
        "ai_findings",
    ]
    assert runner.publish_reasons(after, src, SETTINGS) == ["status_fail", "ai_findings"]
    # Kosten im Budget: zwei Übersetzungen, zwei Prüfungen
    assert result.budget.per_model["gemma-4-31b"].calls == 2
    assert result.budget.per_model["mistral-small-4"].calls == 2
    gen = after["generated"]
    assert gen["usage"]["calls"] == before["generated"]["usage"]["calls"] + 2
    assert ai["usage"]["calls"] == before["checks"]["ai"]["usage"]["calls"] + 2
    assert gen["retranslation"]["languages"] == {"summary": ["fr", "it"]}
    assert gen["retranslation"]["usage"]["writer"]["calls"] == 2
    assert gen["retranslation"]["checker"] == CHECKER.key
    assert result.translated == {BID: "translated"} and result.checked == {BID: "checked"}
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "- Neu übersetzt nach Bearbeitung in de (fr und it auf Klick): neu übersetzt 1" in md
    assert NEW not in md and NEW_FR not in md


def test_translate_keeps_hand_edited_translation(api, stored, raw):  # noqa: F811
    content = stored["content"]
    fr = {"kind": "summary", "lang": "fr", "sentence": 2, "text": HAND_FR, "facts": ["f2"]}
    _edit_de(stored, extra_edits=[fr])
    before = store.load(BID, content)
    assert hand_edited_languages(before, "summary", SETTINGS) == ["fr"]
    log: list = []
    result = _translate(api, raw, content, log)
    assert _systems(log) == ["translate", "check"]
    assert _check_prompts(log) == ["it.summary.1", "it.summary.2"]
    after = store.load(BID, content)
    assert after["texts"]["fr"] == before["texts"]["fr"]
    assert after["texts"]["fr"]["summary"][1]["text"] == HAND_FR
    assert after["texts"]["it"]["summary"][0]["text"] == NEW_IT
    assert after["review"]["history"][-1]["languages"] == ["it"]
    assert after["generated"]["retranslation"]["kept"] == {"summary": ["fr"]}
    # fr bleibt gültig von Hand freigegeben, die Prüfung der Textart ist aktuell
    assert hand_languages(after, "summary", SETTINGS) == ["de", "fr"]
    assert ai_current(after, "summary", SETTINGS)
    assert result.translated == {BID: "translated"}
    # Nach der Übersetzung bleibt fr bearbeitet; it gilt als übersetzt
    assert hand_edited_languages(after, "summary", SETTINGS) == ["fr"]


def test_translate_replaces_a_translation_that_was_only_approved(api, stored, raw):  # noqa: F811
    content = stored["content"]
    approve = {"kind": "summary", "action": "approve", "languages": ["fr"]}
    _edit_de(stored, actions=[approve])
    before = store.load(BID, content)
    assert hand_languages(before, "summary", SETTINGS) == ["de", "fr"]
    assert hand_edited_languages(before, "summary", SETTINGS) == []
    log: list = []
    _translate(api, raw, content, log)
    after = store.load(BID, content)
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    # Die Freigabe von fr verfällt mit dem Hash
    assert hand_languages(after, "summary", SETTINGS) == ["de"]


def test_edit_before_the_last_translation_does_not_keep(stored):  # noqa: F811
    record = store.load(BID, stored["content"])
    review_ = record["review"]
    review_["kinds"] = {"summary": {"status": "approved", "languages": ["de", "fr"], "edited": []}}
    review_["kinds"]["summary"]["hashes"] = {
        x: lang_hash(record, "summary", x) for x in ("de", "fr")
    }
    edited = {"date": TODAY, "kind": "summary", "action": "edited", "languages": ["fr"]}
    translated = {"date": TODAY, "kind": "summary", "action": "translated", "languages": ["fr"]}
    review_["history"] = [edited]
    assert hand_edited_languages(record, "summary", SETTINGS) == ["fr"]
    review_["history"] = [edited, translated]
    assert hand_edited_languages(record, "summary", SETTINGS) == []
    review_["history"] = [translated, edited]
    assert hand_edited_languages(record, "summary", SETTINGS) == ["fr"]
    # Bearbeitet, aber nicht mehr gültig freigegeben: wird ersetzt
    review_["kinds"]["summary"]["hashes"]["fr"] = "alt"
    assert hand_edited_languages(record, "summary", SETTINGS) == []


def test_translate_without_hand_text_in_german_does_nothing(api, stored, raw):  # noqa: F811
    content = stored["content"]
    digest = store.file_hash(store.path_for(BID, content))
    log: list = []
    result = _translate(api, raw, content, log)
    assert log == [] and result.translated == {BID: "skipped"}
    assert store.file_hash(store.path_for(BID, content)) == digest
    md = runner.summary_markdown(result, SETTINGS, content)
    assert "  - 26.999 summary: nicht übersetzt (de nicht gültig von Hand freigegeben)" in md
    # Nichts fällig ist kein Fehler (Exit 0)
    assert result.translate_failed == [] and result.error is None


def test_translate_replaces_old_notes_of_the_kind(api, stored, raw):  # noqa: F811
    """Hinweise der KI-Prüfung in fr und it: die der neu übersetzten Sätze ersetzen die
    bisherigen dieser Textart, die übrigen bleiben; in fr und it sperrt nichts."""
    content = stored["content"]
    _edit_de(stored)
    record = store.load(BID, content)
    old = [
        {"check": "ai_contradiction", "lang": "fr", "text": k, "sentence": 1, "detail": "alt"}
        for k in ("teaser", "summary")
    ]
    record["checks"]["ai"]["notes"] = old
    store.write(record, content)
    finding = {
        "lang": "it",
        "text": "summary",
        "sentence": 1,
        "issue": "number",
        "kind": "number",
        "explanation": "Zahl anders.",
        "words": "Il Consiglio",
    }
    log: list = []
    _translate(api, raw, content, log, findings=[finding])
    ai = store.load(BID, content)["checks"]["ai"]
    assert [(x["lang"], x["text"], x["detail"][:3]) for x in ai["notes"]] == [
        ("fr", "teaser", "alt"),
        ("it", "summary", "«Il"),
    ]
    assert [x["lang"] for x in ai["findings"]] == ["de"]


def test_error_in_one_language_keeps_its_previous_state(api, stored, raw):  # noqa: F811
    content = stored["content"]
    _edit_de(stored)
    before = store.load(BID, content)
    log: list = []
    result = _translate(api, raw, content, log, fail_translation="it")
    assert result.error is None and result.translated == {BID: "partial"}
    after = store.load(BID, content)
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    assert after["texts"]["it"] == before["texts"]["it"]
    assert after["review"]["history"][-1]["languages"] == ["fr"]
    assert "it: Übersetzung" in after["generated"]["retranslation"]["error"]
    # it ist nicht übersetzt: Die Prüfung der Zusammenfassung bleibt veraltet
    assert not ai_current(after, "summary", SETTINGS)
    assert "summary" not in release_state(after, SETTINGS).released
    # Gescheiterte Versuche zählen: 1 + 2 Übersetzungen, 1 Prüfung (nur fr)
    assert result.budget.per_model["gemma-4-31b"].calls == 3
    assert result.budget.per_model["mistral-small-4"].calls == 1
    assert _check_prompts(log) == ["fr.summary.1", "fr.summary.2"]
    # Nur die gescheiterte Sprache ist ein offener Auftrag (Exit ungleich 0)
    assert result.translate_failed == [
        "26.999 summary it: nicht neu übersetzt (Fehler, Stand von vorher)"
    ]


def test_failed_check_keeps_the_paid_translation(api, stored, raw):  # noqa: F811
    """P2: Scheitert die KI-Prüfung einer Sprache, bleibt die bezahlte Übersetzung. Die Prüfung
    fehlt erkennbar (checks.ai.unchecked, ai_check_outdated), nichts gilt als geprüft, und die
    Regeln (auch harte) laufen über die neue Fassung."""
    content = stored["content"]
    _edit_de(stored)
    record = store.load(BID, content)
    old = {"check": "ai_contradiction", "lang": "fr", "text": "summary", "sentence": 1}
    record["checks"]["ai"]["notes"] = [old | {"detail": "alt"}]
    store.write(record, content)
    before = store.load(BID, content)
    texts = _translations()
    texts["fr"]["summary"][0]["text"] = NEW_FR[:-1] + " [f1]."
    log: list = []
    result = _translate(api, raw, content, log, fail_check="fr", texts=texts)
    assert result.error is None and result.translated == {BID: "unchecked"}
    after = store.load(BID, content)
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR[:-1] + " [f1]."
    assert after["texts"]["it"]["summary"][0]["text"] == NEW_IT
    assert after["texts"]["de"] == before["texts"]["de"]
    assert after["review"]["history"][-1]["languages"] == ["fr", "it"]
    gen = after["generated"]["retranslation"]
    assert "fr: KI-Prüfung" in gen["error"] and NEW_FR not in gen["error"]
    assert gen["unchecked"] == {"summary": ["fr"]}
    ai = after["checks"]["ai"]
    assert ai["unchecked"] == {"summary": ["fr"]}
    assert unchecked_translations(after, SETTINGS) == {"summary": ["fr"]}
    # Nichts gilt als geprüft: Textart veraltet, de von Hand bleibt; fr sperrt hier die harte
    # Regel (fact_marker), nicht die fehlende Prüfung (seit 0.19.5, test_texts_ai_needed.py)
    assert not ai_current(after, "summary", SETTINGS)
    assert ai["kindHashes"]["summary"] == before["checks"]["ai"]["kindHashes"]["summary"]
    assert ai["textsHash"] == before["checks"]["ai"]["textsHash"]
    outdated = [x for x in after["checks"]["rules"] if x["check"] == "ai_check_outdated"]
    assert [x["text"] for x in outdated] == ["summary"]
    state = release_state(after, SETTINGS)
    assert "summary" not in state.released
    assert state.kinds["summary"].langs == {"de": "hand", "fr": "blocked", "it": "released"}
    assert [x["check"] for x in state.kinds["summary"].findings] == ["fact_marker"]
    # Der alte Hinweis zur ersetzten fr-Fassung fällt weg, it bringt eigene Urteile
    assert [x for x in ai.get("notes") or [] if x.get("detail") == "alt"] == []
    assert [x["lang"] for x in ai["findings"]] == ["de"]
    # Harte Regel über die behaltene Übersetzung
    hard = [x for x in after["checks"]["rules"] if x["check"] == "fact_marker"]
    assert [(x["lang"], x["text"], x["sentence"]) for x in hard] == [("fr", "summary", 1)]
    assert hand_languages(after, "summary", SETTINGS) == ["de"]
    # Prüfung fr: zwei ungültige Antworten, dann it
    assert result.budget.per_model["mistral-small-4"].calls == 3
    # Exit ungleich 0 (cli), die Zusammenfassung nennt Nummer, Textart, Sprache, Ergebnis
    failed = "26.999 summary fr: neu übersetzt, KI-Prüfung fehlt (holt ein normaler Lauf nach)"
    assert result.translate_failed == [failed]
    md = runner.summary_markdown(result, SETTINGS, content)
    assert f"**Übersetzung auf Klick nicht fertig:** {failed}." in md
    assert NEW_FR[:20] not in md and NEW_IT not in md
    # Nichts mehr zu übersetzen: fr und it stammen aus der heutigen deutschen Fassung
    assert translate_due(after, SETTINGS, "summary") == []


def test_normal_run_catches_up_the_missing_check(api, stored, raw):  # noqa: F811
    """P2: Ein normaler Lauf prüft nur die Sätze nach, deren Prüfung fehlt, und gibt die
    Textart dann frei (de von Hand, fr und it geprüft)."""
    content = stored["content"]
    _edit_de(stored)
    _translate(api, raw, content, [], fail_check="fr")
    before = store.load(BID, content)
    log: list = []
    api["transport"] = _server(log)
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content)
    assert result.error is None and result.checked == {BID: "checked"}
    assert _systems(log) == ["check"]
    assert _check_prompts(log) == ["fr.summary.1", "fr.summary.2"]
    after = store.load(BID, content)
    ai = after["checks"]["ai"]
    assert "unchecked" not in ai and unchecked_translations(after, SETTINGS) == {}
    assert all(ai_current(after, k, SETTINGS) for k in ("teaser", "summary", "summaryEasy"))
    assert ai["textsHash"] == texts_hash(after)
    assert ai["usage"]["calls"] == before["checks"]["ai"]["usage"]["calls"] + 1
    assert "summary" in release_state(after, SETTINGS).released
    assert after["texts"] == before["texts"]
    # Danach ist nichts mehr nachzuholen
    log.clear()
    runner.run(SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content)
    assert log == []


def test_full_check_skips_german_sentences_approved_by_hand(api, stored, raw):  # noqa: F811
    """P4: Ist eine andere Textart veraltet, prüft die volle KI-Prüfung die deutschen Sätze
    einer Textart nicht, deren de gültig von Hand freigegeben ist (kein Aufwand, kein Befund);
    fr und it dieser Textart und die übrigen Textarten schon."""
    content = stored["content"]
    _edit_de(stored)
    record = store.load(BID, content)
    assert [x["lang"] for x in record["checks"]["ai"]["findings"]] == ["de"]
    record["checks"]["ai"]["kindHashes"]["teaser"] = "veraltet"
    store.write(record, content)
    log: list = []
    # Ein Urteil zum deutschen Satz von Hand gäbe es nur, wenn er gefragt würde
    finding = {"lang": "de", "text": "summary", "sentence": 1, "issue": "contradiction"}
    api["transport"] = _server(log, findings=[finding | {"explanation": "x"}])
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(SETTINGS, sel, WRITER, CHECKER, no_lms=True, content=content)
    assert result.error is None and result.checked == {BID: "checked"}
    asked = _check_prompts(log)
    assert not [x for x in asked if x.startswith("de.summary.")]
    assert "de.teaser.1" in asked and "de.summaryEasy.1" in asked
    assert "fr.summary.1" in asked and "it.summary.1" in asked
    after = store.load(BID, content)
    ai = after["checks"]["ai"]
    assert ai["findings"] == [] and ai["sentences"] == len(asked)
    assert all(ai_current(after, k, SETTINGS) for k in ("teaser", "summary", "summaryEasy"))
    # Im Auftrag für fr steht der deutsche Satz von Hand weiter als Vergleich
    fr = next(b for b in log if "[fr.summary.1]" in b["messages"][1]["content"])
    assert f"Deutscher Satz: {NEW}" in fr["messages"][1]["content"]


def test_translate_respects_the_caps(api, stored, raw):  # noqa: F811
    content = stored["content"]
    _edit_de(stored)
    digest = store.file_hash(store.path_for(BID, content))
    no_money = _settings(lambda r: r["budget"].update(max_chf_per_run=0))
    log: list = []
    result = _translate(api, raw, content, log, settings=no_money)
    assert log == [] and result.translated == {BID: "budget"}
    assert result.budget.reached
    assert result.translate_failed == [
        "26.999 summary fr: offen (Kostendeckel)",
        "26.999 summary it: offen (Kostendeckel)",
    ]
    assert "Kostendeckel erreicht" in runner.summary_markdown(result, no_money, content)
    # Zeitdeckel: Frist vorbei
    api["transport"] = _server(log)
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    result = runner.run(
        SETTINGS,
        sel,
        WRITER,
        CHECKER,
        no_lms=True,
        content=content,
        translate=("summary",),
        deadline=time.time() - 1,
    )
    assert log == [] and result.translated == {BID: "budget"}
    assert store.file_hash(store.path_for(BID, content)) == digest


def test_translate_without_earlier_ai_check_only_translates(api, stored, raw):  # noqa: F811
    """Text ohne KI-Prüfung (z. B. aus dem Chat): übersetzen, aber keine Prüfung."""
    content = stored["content"]
    _edit_de(stored)
    record = store.load(BID, content)
    record["checks"]["ai"] = None
    store.write(record, content)
    log: list = []
    result = _translate(api, raw, content, log)
    assert _systems(log) == ["translate", "translate"]
    after = store.load(BID, content)
    assert after["checks"]["ai"] is None
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    assert "checker" not in after["generated"]["retranslation"]
    assert BID not in result.checked


def test_cli_run_translate(api, stored, raw, tmp_path, monkeypatch, capsys):  # noqa: F811
    """Aufruf wie in texte.yml (force translate): Zusammenfassung und Liste K18, im Log nur
    Nummern, Textarten und Sprachen."""
    content = stored["content"]
    _edit_de(stored)
    monkeypatch.setattr(store, "CONTENT", content)
    log: list = []
    api["transport"] = _server(log)
    summary, listed = tmp_path / "lauf.md", tmp_path / "direkt.json"
    snaps = [x for f in raw for x in ("--snapshot", str(f))]
    args = ["run", "--session", "5216", "--ids", str(BID), "--translate", "summary", "--no-lms"]
    models = ["--writer", WRITER.key, "--checker", CHECKER.key]
    capsys.readouterr()
    main([*args, *models, *snaps, "--summary", str(summary), "--publishable", str(listed)])
    out = capsys.readouterr().out
    assert "26.999: neu übersetzt summary fr, it" in out
    assert NEW not in out and NEW_FR not in out and NEW_IT not in out
    text = summary.read_text(encoding="utf-8")
    assert "Neu übersetzt nach Bearbeitung in de (fr und it auf Klick): neu übersetzt 1" in text
    data = json.loads(listed.read_text(encoding="utf-8"))
    # Befund in de (fail) hält zurück; texte.yml übernimmt Dateien mit fail trotzdem
    assert [x["number"] for x in data["withheld"]] == ["26.999"]
    assert _systems(log) == ["translate", "translate", "check", "check"]


def test_cli_checks_translate_options(capsys):
    with pytest.raises(SystemExit, match="nur zusammen mit --ids"):
        main(["run", "--session", "5216", "--translate", "summary"])
    with pytest.raises(SystemExit, match="--translate: Textarten"):
        main(["run", "--ids", "26.001", "--translate", "summery"])
    for other in (["--rewrite", "summary"], ["--regenerate"]):
        with pytest.raises(SystemExit) as e:
            main(["run", "--ids", "26.001", "--translate", "summary", *other])
        assert e.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_translate_needs_run_without_lm_studio_batch(raw):  # noqa: F811
    lms_writer, lms_checker = SETTINGS.model("qwen-27b"), SETTINGS.model("apertus-8b")
    sel = runner.select(SETTINGS, raw, ids=str(BID))
    with pytest.raises(SystemExit, match="--no-lms"):
        runner.run(SETTINGS, sel, lms_writer, lms_checker, translate=("summary",))
    with pytest.raises(SystemExit, match="nicht zusammen mit --rewrite"):
        runner.run(SETTINGS, sel, WRITER, CHECKER, translate=("summary",), rewrite=("summary",))


# Fällig, Exit-Code und Dashboard (P1, P3)


def _cli(raw, tmp_path, name="lauf.md"):  # noqa: F811
    summary = tmp_path / name
    snaps = [x for f in raw for x in ("--snapshot", str(f))]
    args = ["run", "--session", "5216", "--ids", str(BID), "--translate", "summary", "--no-lms"]
    models = ["--writer", WRITER.key, "--checker", CHECKER.key]
    return [*args, *models, *snaps, "--summary", str(summary)], summary


def test_cli_exit_code_and_what_is_due(api, stored, raw, tmp_path, monkeypatch, capsys):  # noqa: F811
    """P1: Exit ungleich 0, wenn ein Auftrag scheitert; die fertige Sprache ist gespeichert. Der
    nächste Lauf übersetzt nur die fällige Sprache; ist nichts fällig, kein Aufruf, Exit 0."""
    content = stored["content"]
    _edit_de(stored)
    monkeypatch.setattr(store, "CONTENT", content)
    log: list = []
    api["transport"] = _server(log, fail_translation="it")
    args, summary = _cli(raw, tmp_path)
    with pytest.raises(SystemExit) as e:
        main(args)
    assert "Übersetzung auf Klick nicht fertig: 26.999 summary it" in str(e.value)
    text = summary.read_text(encoding="utf-8")
    line = (
        "  - 26.999 summary: fr neu übersetzt und geprüft, "
        "it nicht neu übersetzt (Fehler, Stand von vorher)"
    )
    assert line in text and "**Übersetzung auf Klick nicht fertig:**" in text
    assert NEW not in text and NEW_FR not in text
    after = store.load(BID, content)
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    assert stale_languages(after, "summary", SETTINGS) == ["it"]
    assert translate_due(after, SETTINGS, "summary") == ["it"]
    # Zweiter Lauf: nur it, fr bleibt (schon aus der heutigen deutschen Fassung)
    log.clear()
    api["transport"] = _server(log)
    main(args)
    assert _systems(log) == ["translate", "check"]
    assert _check_prompts(log) == ["it.summary.1", "it.summary.2"]
    text = summary.read_text(encoding="utf-8")
    current = "fr schon aus der heutigen deutschen Fassung übersetzt"
    assert f"  - 26.999 summary: {current}, it neu übersetzt und geprüft" in text
    after = store.load(BID, content)
    assert after["texts"]["it"]["summary"][0]["text"] == NEW_IT
    assert ai_current(after, "summary", SETTINGS)
    assert "summary" in release_state(after, SETTINGS).released
    # Dritter Lauf: nichts fällig, kostet nichts, Exit 0, Datei unverändert
    digest = store.file_hash(store.path_for(BID, content))
    log.clear()
    main(args)
    assert log == []
    assert store.file_hash(store.path_for(BID, content)) == digest
    text = summary.read_text(encoding="utf-8")
    assert "26.999 summary: nicht übersetzt (nichts fällig: schon aus der heutigen" in text
    assert "nicht fertig" not in text


def test_endpoint_error_keeps_the_finished_language(api, stored, raw):  # noqa: F811
    """P2: Technischer Fehler nach fertigem fr: fr bleibt gespeichert (ohne Prüfung, erkennbar),
    der Lauf bricht ab, die Datei nennt weder Satztext noch die Adresse des Servers."""
    content = stored["content"]
    _edit_de(stored)
    before = store.load(BID, content)
    log: list = []
    result = _translate(api, raw, content, log, down="it")
    assert result.error and result.error.startswith("EndpointError")
    assert _systems(log) == ["translate"]
    after = store.load(BID, content)
    assert after["texts"]["fr"]["summary"][0]["text"] == NEW_FR
    assert after["texts"]["it"] == before["texts"]["it"]
    assert after["review"]["history"][-1]["languages"] == ["fr"]
    gen = after["generated"]["retranslation"]
    assert gen["error"] == "it: Übersetzung: technischer Fehler (EndpointError)"
    assert gen["unchecked"] == {"summary": ["fr"]}
    assert after["checks"]["ai"]["unchecked"] == {"summary": ["fr"]}
    assert not ai_current(after, "summary", SETTINGS)
    dumped = store.path_for(BID, content).read_text(encoding="utf-8")
    assert WRITER.endpoint.base_url not in dumped
    assert result.translated == {BID: "partial"}
    assert result.translate_failed == [
        "26.999 summary fr: neu übersetzt, KI-Prüfung fehlt (holt ein normaler Lauf nach)",
        "26.999 summary it: nicht neu übersetzt (Fehler, Stand von vorher)",
    ]
    assert result.budget.per_model["gemma-4-31b"].calls == 1
    # Fällig bleibt nur it; die Prüfung von fr holt ein normaler Lauf nach
    assert translate_due(after, SETTINGS, "summary") == ["it"]
    assert unchecked_translations(after, SETTINGS) == {"summary": ["fr"]}


def test_stale_languages_follow_the_history(stored):  # noqa: F811
    record = store.load(BID, stored["content"])

    def at(*items):
        record["review"]["history"] = [
            x if "kind" in x or x["action"] == "regenerated" else {"kind": "summary"} | x
            for x in items
        ]
        return stale_languages(record, "summary", SETTINGS)

    de = {"action": "edited", "languages": ["de"]}
    assert at() == []
    assert at(de) == ["fr", "it"]
    assert at(de, {"action": "translated", "languages": ["fr"]}) == ["it"]
    assert at(de, {"action": "translated", "languages": ["fr", "it"]}) == []
    # Neue Bearbeitung in de: wieder fällig; eine andere Textart zählt nicht
    assert at(de, {"action": "translated", "languages": ["fr", "it"]}, de) == ["fr", "it"]
    teaser = {"date": TODAY, "kind": "teaser", "action": "edited", "languages": ["de"]}
    assert at(teaser) == []
    # Bearbeitung in fr oder Freigabe ändert nichts; von Grund auf neu setzt zurück
    assert at(de, {"action": "edited", "languages": ["fr"]}) == ["fr", "it"]
    assert at(de, {"date": TODAY, "action": "regenerated"}) == []


def _dashboard_kind(stored, kind="summary"):  # noqa: F811
    root = stored["raw"][0].parents[3]
    data = dashboard.build(SETTINGS, None, raw=root, content=stored["content"], commit="x")
    entry = next(b for b in data["businesses"] if b["id"] == BID)
    return entry["kinds"][kind]


def test_dashboard_hand_languages_and_translate_due(api, stored, raw):  # noqa: F811
    """P3: kinds[K].handLanguages (hand_languages) und kinds[K].translateDue (was ein Lauf mit
    --translate K jetzt übersetzen würde); leer heisst: der Lauf ruft kein Modell auf."""
    content = stored["content"]
    summary = _dashboard_kind(stored)
    assert summary["handLanguages"] == [] and summary["translateDue"] == []
    fr = {"kind": "summary", "lang": "fr", "sentence": 2, "text": HAND_FR, "facts": ["f2"]}
    _edit_de(stored, extra_edits=[fr])
    summary = _dashboard_kind(stored)
    assert summary["handLanguages"] == ["de", "fr"]
    assert summary["translateDue"] == ["it"]
    assert _dashboard_kind(stored, "teaser")["translateDue"] == []
    # Gescheiterte Übersetzung: weiter fällig
    _translate(api, raw, content, [], fail_translation="it")
    assert _dashboard_kind(stored)["translateDue"] == ["it"]
    log: list = []
    _translate(api, raw, content, log)
    assert _systems(log) == ["translate", "check"]
    summary = _dashboard_kind(stored)
    assert summary["translateDue"] == [] and summary["handLanguages"] == ["de", "fr"]
    log.clear()
    result = _translate(api, raw, content, log)
    assert log == [] and result.translated == {BID: "skipped"}
    assert result.translate_failed == [] and result.error is None
    # Quelle geändert oder Review abgelehnt: nichts fällig, wie im Lauf (kein Fehler)
    record = store.load(BID, content)
    record["review"]["history"].append(
        {"date": TODAY, "kind": "summary", "action": "edited", "languages": ["de"]}
    )
    store.write(record, content)
    assert _dashboard_kind(stored)["translateDue"] == ["it"]
    record["review"]["status"] = "source_changed"
    store.write(record, content)
    assert _dashboard_kind(stored)["translateDue"] == []
    log.clear()
    result = _translate(api, raw, content, log)
    assert log == [] and result.translated == {BID: "review_status"}
    assert result.translate_failed == []
