"""Begriffsliste, Übersetzung Satz für Satz, Prüfauftrag mit fr/it und Prüfsatz (Attrappen)."""

import json

import httpx
import pytest

from pipeline.texts import glossary as gloss
from pipeline.texts import run as runner
from pipeline.texts.checks import (
    apply_rule_checks,
    german_word_findings,
    glossary_findings,
    glossary_form_findings,
    rule_findings,
)
from pipeline.texts.generate import (
    _translation_validator,
    check_messages,
    confirm_messages,
    generate_record,
    translation_messages,
)
from pipeline.texts.llm import ChatClient
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import load_sources, official_terms
from tests.test_texts_generate import TEXTS, answer, fake_server, wire
from tests.texts_fixtures import write_snapshot

SETTINGS = load_text_settings()
WRITER = SETTINGS.model("apertus-8b")
LANGS = SETTINGS.languages

ORGAN = {
    "de": ("Kommission für soziale Sicherheit und Gesundheit Nationalrat", "SGK-N", "Nationalrat"),
    "fr": (
        "Commission de la sécurité sociale et de la santé publique Conseil national",
        "CSSS-N",
        "Conseil national",
    ),
    "it": (
        "Commissione della sicurezza sociale e della sanità Consiglio nazionale",
        "CSSS-N",
        "Consiglio nazionale",
    ),
}
OFFICE = {
    "de": ("Bundesamt für Gesundheit", "BAG"),
    "fr": ("Office fédéral de la santé publique", "OFSP"),
    "it": ("Ufficio federale della sanità pubblica", "UFSP"),
}


def _with_drafts(folder, bid=20269999, office=True):
    """Ergänzt die erfundenen Geschäfte um amtliche Angaben wie bei ws.parl.ch."""
    for lang in LANGS:
        path = folder / "businesses" / f"{bid}_{lang}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        name, short, council = ORGAN[lang]
        draft = {
            "competentOrgans": [
                {
                    "organ": {
                        "id": 10006,
                        "name": name,
                        "shortName": short,
                        "council": {"key": "1311000", "name": council, "abbreviation": "CN"},
                    }
                }
            ],
            "competentAuthorities": [],
            "competentOffices": [],
        }
        if office:
            draft["competentOffices"] = [
                {
                    "office": {
                        "key": "1121007",
                        "name": OFFICE[lang][0],
                        "abbreviation": OFFICE[lang][1],
                    }
                }
            ]
        envelope["payload"]["drafts"] = [draft]
        path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")


def test_official_terms_from_raw_payload():
    payload = {
        "type": {"key": "MOTION", "name": "Motion", "abbreviation": "Mo."},
        "response": {"proposal": {"key": "1131000", "name": "Ablehnung"}},
        "authors": {"canton": {"key": "1661019", "name": "St. Gallen", "abbreviation": "SG"}},
        "drafts": [
            {
                "competentAuthorities": [
                    {
                        "authority": {
                            "key": "1151006",
                            "name": "Eidgenössisches Finanzdepartement (EFD)",
                            "abbreviation": "EFD",
                        },
                        "leading": True,
                    }
                ],
                "competentOffices": [{"office": {"key": None, "name": None}}],
            }
        ],
        "adminAuthor": {"lastName": "nie"},
    }
    terms = official_terms(payload)
    assert terms == {
        ("type", "MOTION"): {"name": "Motion", "abbreviation": "Mo."},
        ("response.proposal", "1131000"): {"name": "Ablehnung"},
        ("authors.canton", "1661019"): {"name": "St. Gallen", "abbreviation": "SG"},
        ("drafts.competentAuthorities.authority", "1151006"): {
            "name": "Eidgenössisches Finanzdepartement (EFD)",
            "abbreviation": "EFD",
        },
    }


def test_merge_takes_newest_and_needs_all_languages():
    old = {lang: {("office", "1"): {"name": f"alt {lang}"}} for lang in LANGS}
    new = {lang: {("office", "1"): {"name": f"neu {lang}"}} for lang in LANGS}
    partial = {"de": {("office", "2"): {"name": "nur de"}}, "fr": {}, "it": {}}
    merged = gloss.merge(
        [(2, "2026-12-01", new), (1, "2026-09-01", old), (3, "2026-12-01", partial)], LANGS
    )
    assert list(merged) == [("office", "1")]
    assert merged[("office", "1")]["de"] == {"name": "neu de"}
    assert merged[("office", "1")]["business"] == 2
    # Gleiches Datum: höhere ID
    tie = gloss.merge([(5, "x", old), (4, "x", new)], LANGS)
    assert tie[("office", "1")]["business"] == 5


def test_mentions_rules():
    term = {"name": "Bundesrat"}
    assert gloss.mentions("Laut Bundesrates Antrag", term, True, 3)
    assert not gloss.mentions("Bundesrätin", term, True, 3)
    short = {"name": "Ständerat", "abbreviation": "SR"}
    # Kurze Abkürzungen zählen in der Ausgangssprache nicht («SR 101»)
    assert not gloss.mentions("Änderung von SR 101", short, True, 3)
    assert gloss.mentions(
        "le CE propose", {"name": "Conseil des États", "abbreviation": "CE"}, False, 3
    )
    assert gloss.mentions("selon l’OFSP", {"name": "x", "abbreviation": "OFSP"}, False, 3)
    dept = {"name": "Eidgenössisches Finanzdepartement (EFD)", "abbreviation": "EFD"}
    # Seit config/glossary.yaml 0.2.0 gebeugt (Kopfwörter, «Das Eidgenössische …»)
    assert gloss.mentions("Das Eidgenössische Finanzdepartement", dept, True, 3)
    assert gloss.mentions("des Eidgenössischen Finanzdepartements", dept, True, 3)
    assert not gloss.mentions("Das Eidgenössische Finanzamt", dept, True, 3)
    assert gloss.mentions("Das Eidgenössisches Finanzdepartement prüft", dept, True, 3)
    assert gloss.mentions("Das EFD prüft", dept, True, 3)
    assert gloss.show(dept) == "Eidgenössisches Finanzdepartement (EFD)"


def test_glossary_per_business(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    _with_drafts(folder)
    # Ein zweites Geschäft nennt das BAG in der Quelle, hat aber selbst keine Ämter
    other = write_snapshot(
        tmp_path / "raw",
        bid=20268888,
        initial_de="<p>Das BAG soll die Gemeinden beraten. Der Bundesrat beantragt nichts.</p>",
    )
    _with_drafts(other, bid=20268888, office=False)
    sources = load_sources([folder], LANGS, SETTINGS.source_fields, ids={20268888})
    entries = sources[20268888].glossary
    fields = [(e["field"], e["key"]) for e in entries]
    assert fields == [
        ("type", "GESCHAEFTDESBUNDESRA"),
        ("drafts.competentOrgans.organ", "10006"),
        ("organ.council", "1311000"),
        # aus einem anderen Geschäft der Snapshots, weil «BAG» in der Quelle steht
        ("drafts.competentOffices.office", "1121007"),
        ("config/glossary.yaml", "bundesrat"),
    ]
    office = entries[3]
    assert office["business"] == 20269999 and office["fr"] == {
        "name": "Office fédéral de la santé publique",
        "abbreviation": "OFSP",
    }
    # Nationalrat aus config/glossary.yaml fällt weg: derselbe deutsche Name aus den Rohdaten
    assert sum(e["de"]["name"] == "Nationalrat" for e in entries) == 1
    assert entries[-1]["version"] == gloss.version()


def test_record_keeps_glossary_and_translation_copies_facts(tmp_path):
    folder = write_snapshot(tmp_path / "raw")
    _with_drafts(folder)
    src = load_sources([folder], LANGS, SETTINGS.source_fields)[20269999]
    log: list = []
    record = generate_record(
        src, SETTINGS, WRITER, ChatClient(WRITER.endpoint, transport=fake_server(log))
    )
    assert "error" not in record
    gen = record["generated"]
    assert gen["glossaryVersion"] == gloss.version()
    assert [e["key"] for e in gen["glossary"]] == [e["key"] for e in src.glossary]
    assert gen["translation"] == {"from": "de", "languages": ["fr", "it"]}
    # Anzahl Sätze und Fakten aus der deutschen Fassung
    for lang in ("fr", "it"):
        for kind, items in record["texts"]["de"].items():
            assert [s["facts"] for s in record["texts"][lang][kind]] == [s["facts"] for s in items]
            assert [s["text"] for s in record["texts"][lang][kind]] == [
                s["text"] for s in TEXTS[lang][kind]
            ]
    # Schreibauftrag nur auf Deutsch, mit Begriffsliste
    write = log[1]["messages"]
    assert "Sprache: Deutsch" in write[0]["content"]
    assert "Begriffsliste" in write[1]["content"] and "SGK-N" in write[1]["content"]
    # Übersetzungsauftrag: amtliche Angaben und Text in der Zielsprache, Begriffsliste de|fr
    system, user = log[2]["messages"][0]["content"], log[2]["messages"][1]["content"]
    assert "Zielsprache: Französisch" in system and "{{" not in system
    assert "Amtlicher Titel: Loi sur les tests. Modification" in user
    assert (
        "- de: Kommission für soziale Sicherheit und Gesundheit Nationalrat (SGK-N) | fr: " in user
    )
    assert "Le Conseil fédéral a adopté" in user
    assert (
        "[fr.summary.2] (summary) Gemeinden sollen bis zu 1'500 Franken pro Jahr erhalten." in user
    )
    assert "Zu übersetzen: fr.teaser.1, fr.summary.1, fr.summary.2" in user


def test_translation_validator():
    validate = _translation_validator(["fr.teaser.1", "fr.summary.1"])
    validate(
        {"sentences": [{"id": "fr.teaser.1", "text": "A."}, {"id": "fr.summary.1", "text": "B."}]}
    )
    with pytest.raises(ValueError, match="ohne Übersetzung: fr.summary.1"):
        validate({"sentences": [{"id": "fr.teaser.1", "text": "A."}]})
    with pytest.raises(ValueError, match="unbekannte"):
        validate({"sentences": [{"id": "fr.summary.9", "text": "A."}]})
    with pytest.raises(ValueError, match="doppelt"):
        validate(
            {
                "sentences": [
                    {"id": "fr.teaser.1", "text": "A."},
                    {"id": "fr.teaser.1", "text": "A."},
                ]
            }
        )
    with pytest.raises(ValueError, match="ohne Text"):
        validate(
            {
                "sentences": [
                    {"id": "fr.teaser.1", "text": " "},
                    {"id": "fr.summary.1", "text": "B."},
                ]
            }
        )


def _record(tmp_path, texts=TEXTS):
    folder = write_snapshot(tmp_path / "raw")
    _with_drafts(folder)
    src = load_sources([folder], LANGS, SETTINGS.source_fields)[20269999]
    client = ChatClient(WRITER.endpoint, transport=fake_server([], texts=texts))
    return src, generate_record(src, SETTINGS, WRITER, client)


def test_glossary_term_finding(tmp_path):
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"][0]["text"] = "Laut Bundesrat soll die SGK-N das Testgesetz ändern."
    texts["fr"]["summary"][0]["text"] = "Selon le gouvernement, la commission modifie la loi."
    texts["it"]["summary"][0]["text"] = "Secondo il Consiglio federale la CSSS-N modifica la legge."
    src, record = _record(tmp_path, texts)
    found = [
        (x["lang"], x["text"], x["sentence"], x["detail"])
        for x in glossary_findings(record, SETTINGS)
    ]
    assert found == [
        (
            "fr",
            "summary",
            1,
            "«Kommission für soziale Sicherheit und Gesundheit Nationalrat (SGK-N)»: amtlich "
            "«Commission de la sécurité sociale et de la santé publique Conseil national (CSSS-N)»",
        ),
        ("fr", "summary", 1, "«Bundesrat»: amtlich «Conseil fédéral»"),
    ]
    levels = {x["level"] for x in rule_findings(record, SETTINGS) if x["check"] == "glossary_term"}
    assert levels == {"warn"}
    # Ohne Begriffsliste in der Datei (ältere Dateien): kein Befund
    record["generated"].pop("glossary")
    assert glossary_findings(record, SETTINGS) == []


def test_german_word_finding(tmp_path):
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"][0]["text"] = "Laut Bundesrat soll der Bund das Testgesetz prüfen."
    texts["fr"]["summary"][0]["text"] = "Selon le Conseil fédéral, le Bund doit prüfen la loi."
    texts["it"]["summary"][0]["text"] = "Secondo il Consiglio federale, la Confederazione esamina."
    src, record = _record(tmp_path, texts)
    found = [
        (x["lang"], x["text"], x["sentence"], x["detail"], x["level"])
        for x in german_word_findings(record, SETTINGS, src)
    ]
    assert found == [
        ("fr", "summary", 1, "Deutsches Wort in der Übersetzung: Bund, prüfen", "fail")
    ]
    # Ein Name, der in den Rohdaten dieser Sprache steht, ist kein deutsches Wort
    src.fields["fr"]["initialSituation"] = src.fields["fr"].get("initialSituation", "") + " Bund"
    found = german_word_findings(record, SETTINGS, src)
    assert [x["detail"] for x in found] == ["Deutsches Wort in der Übersetzung: prüfen"]
    # Ohne Rohdaten bleibt der Befund aus dem letzten Lauf stehen (wie quote_not_found)
    apply_rule_checks(record, SETTINGS, src)
    assert record["checks"]["status"] == "fail"
    apply_rule_checks(record, SETTINGS, None)
    assert [x["check"] for x in record["checks"]["rules"] if x["level"] == "fail"] == [
        "german_word"
    ]
    # Teile von Wörtern mit Apostroph oder Bindestrich in den Rohdaten sind bekannt
    texts["fr"]["summary"][0]["text"] = "Selon le Conseil fédéral, la Ukraine reçoit du Covid."
    texts["de"]["summary"][0]["text"] = "Laut Bundesrat erhält die Ukraine Covid."
    src, record = _record(tmp_path / "a", texts)
    src.fields["fr"]["initialSituation"] = "Aide à l'Ukraine pendant la COVID-19."
    assert german_word_findings(record, SETTINGS, src) == []
    # Klein geschrieben mitten im Satz und ohne Umlaut: gewöhnliches Wort, kein Befund
    texts["de"]["summary"][0]["text"] = "Laut Bundesrat soll das Budget sinken."
    texts["fr"]["summary"][0]["text"] = "Selon le Conseil fédéral, le budget doit baisser."
    src, record = _record(tmp_path / "b", texts)
    assert german_word_findings(record, SETTINGS, src) == []


def test_glossary_form_finding(tmp_path):
    texts = json.loads(json.dumps(TEXTS))
    texts["de"]["summary"][0]["text"] = (
        "Laut Bundesrat soll die Kommission für soziale Sicherheit und Gesundheit Nationalrat "
        "mit dem Bundesamt für Gesundheit das Testgesetz ändern."
    )
    texts["fr"]["summary"][0]["text"] = (
        "Selon le Conseil fédéral, l'OCF de la CSSS-N modifie avec l'OFSP la loi sur les tests."
    )
    texts["it"]["summary"][0]["text"] = (
        "Secondo il Consiglio federale, l'Oggetto del Consiglio federale modifica la legge."
    )
    src, record = _record(tmp_path, texts)
    found = [
        (x["lang"], x["text"], x["sentence"], x["detail"], x["level"])
        for x in glossary_form_findings(record, SETTINGS, src)
    ]
    assert found == [
        (
            "fr",
            "summary",
            1,
            "Amtliche Bezeichnung abgekürzt oder gross: Abkürzung «OCF», Abkürzung «CSSS-N», "
            "Abkürzung «OFSP»",
            "warn",
        ),
        ("it", "summary", 1, "Amtliche Bezeichnung abgekürzt oder gross: gross «Oggetto»", "warn"),
    ]
    # Ohne Rohdaten bleibt der Befund aus dem letzten Lauf stehen; warn sperrt nicht
    apply_rule_checks(record, SETTINGS, src)
    apply_rule_checks(record, SETTINGS, None)
    assert [x["check"] for x in record["checks"]["rules"] if x["check"] == "glossary_form"] == [
        "glossary_form",
        "glossary_form",
    ]
    assert not any(x["level"] == "fail" for x in record["checks"]["rules"])

    # Kein Befund: Abkürzung auch im deutschen Satz, Abkürzung in Klammern nach dem Namen,
    # Gattungswort klein oder am Satzanfang, gross nach «, gross als Teil eines Namens aus den
    # Rohdaten der Zielsprache (gleiches Wort, gleiches nächstes Wort, mitten im Satz)
    texts["de"]["summary"][0]["text"] = "Laut Bundesrat soll die SGK-N das Testgesetz ändern."
    texts["fr"]["summary"][0]["text"] = (
        "Selon le Conseil fédéral, la CSSS-N et l'Office fédéral de la santé publique (OFSP) "
        "modifient l'objet « Objet spécial » de l'Objet Testgesetz."
    )
    texts["it"]["summary"][0]["text"] = "Oggetto del Consiglio federale: la legge cambia."
    src, record = _record(tmp_path / "a", texts)
    src.fields["fr"]["initialSituation"] = "La loi complète l'Objet Testgesetz de 2020."
    assert glossary_form_findings(record, SETTINGS, src) == []
    # Am Anfang eines Felds zählt nicht als Name: «Adoption» in responseProposal, «Objet du
    # Conseil fédéral» als Geschäftstyp
    texts["fr"]["summary"][0]["text"] = "Selon le Conseil fédéral, l'Objet du Conseil fédéral."
    src, record = _record(tmp_path / "b", texts)
    assert [x["detail"] for x in glossary_form_findings(record, SETTINGS, src)] == [
        "Amtliche Bezeichnung abgekürzt oder gross: gross «Objet»"
    ]
    # Ohne Begriffsliste in der Datei (ältere Dateien): kein Befund
    record["generated"].pop("glossary")
    assert glossary_form_findings(record, SETTINGS, src) == []


def test_check_and_confirm_prompts_have_all_languages(tmp_path):
    src, record = _record(tmp_path)
    # de: enge Frage gegen die Zitate des Satzes und die amtlichen Angaben, ohne fr und it
    system, user = check_messages(src, record, SETTINGS)
    assert "[fr." not in user and "[de.teaser.1]" in user and "    Zitat (" in user
    assert "Amtliche Angaben:" in user and "Amtliche Quelle:" not in user
    assert "Widerspricht" in system and "new_fact" in system and "zuständige Behörde" in system
    # fr: jeder Satz gegen den deutschen Satz, mit Begriffsliste, ohne amtlichen Text
    system, user = check_messages(src, record, SETTINGS, lang="fr")
    assert "Sprache Französisch (Schweiz)" in system and "{{" not in system
    assert '"id": "fr.teaser.1"' in system and "deutschen Satz" in system
    assert "Le Conseil fédéral a adopté" not in user and "Belegliste" not in user
    assert "| fr: Commission de la sécurité sociale" in user and "| it: Commissione" not in user
    assert "[fr.summary.2] Les communes recevraient" in user and "[de." not in user
    assert "    Deutscher Satz: Gemeinden sollen" in user
    finding = {
        "check": "ai_translation",
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "detail": "«francs»: x",
    }
    system, user = confirm_messages(src, record, SETTINGS, finding)
    assert "zweite Meinung" in system and "{{" not in system
    assert "Zu beurteilender Satz fr.summary.2: Les communes recevraient" in user
    assert "Deutsche Fassung desselben Satzes de.summary.2: Gemeinden sollen" in user
    assert "Amtlicher Text fr:" in user and "Amtlicher Text it" not in user
    assert "Befund der ersten Prüfung: translation: «francs»: x" in user


def test_confirmed_finding_must_quote_the_sentence(tmp_path):
    src, record = _record(tmp_path)
    from pipeline.texts.generate import ai_check

    checker = SETTINGS.model("qwen-27b")
    calls = []

    def handler(request):
        body = json.loads(request.content)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "zweite Meinung" in system:
            calls.append(user)
            # bestätigt, aber mit Wörtern, die nicht im Satz stehen: ungültig
            content = {"confirmed": True, "words": "steht nirgends", "reason": "x"}
        else:
            content = answer(system, user)
            if content["sentences"][0]["id"] == "de.teaser.1":
                content["sentences"][0]["verdict"] = "problem"
                content["sentences"][0]["findings"] = [
                    {"issue": "other", "words": "Gemeinden", "explanation": "x"}
                ]
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(wire(content))}}]}
        )

    confirm = TextSettings(
        raw={**SETTINGS.raw, "ai_check": {**SETTINGS.raw["ai_check"], "confirm": True}},
        prompts=SETTINGS.prompts,
    )
    r = ai_check(
        src,
        record,
        confirm,
        checker,
        ChatClient(checker.endpoint, transport=httpx.MockTransport(handler)),
    )
    (f,) = r["checks"]["ai"]["findings"]
    assert len(calls) == 2  # zweiter Versuch mit dem Fehler
    assert f["confirmation"] == "zweite Meinung ohne gültige Antwort"


def test_translate_prompt_and_easy_language_rules(tmp_path):
    src, record = _record(tmp_path)
    system, _ = translation_messages(src, record, SETTINGS, "it", ["it.teaser.1"])
    assert "Zielsprache: Italienisch" in system
    assert "«laut Begründung» -> «secondo la motivazione»" in system
    assert "secondo, motivazione" in system
    words = SETTINGS.limit("summaryEasy", "max_words_per_sentence")
    assert f"höchstens {words} Wörter" in system
    # Prompts 11: Antrag des Bundesrats als Verb, nicht «chiede il respingere»
    assert "«propone di respingere la mozione»" in system and "«il respingere»" in system
    write = SETTINGS.prompts["write"]
    assert "Fachwörter kurz erklärt" not in write and "kein Vorwissen" in write


def test_evaluation_set_is_fixed():
    entries = SETTINGS.evaluation_set("pruefsatz")
    assert len(entries) == 30 and len({x["number"] for x in entries}) == 30
    per_session = {s: sum(x["session"] == s for x in entries) for s in (5214, 5215, 5216)}
    assert per_session == {5214: 10, 5215: 10, 5216: 10}
    with pytest.raises(SystemExit, match="Prüfsatz «gibts-nicht»"):
        SETTINGS.evaluation_set("gibts-nicht")


def test_select_evaluation_set(tmp_path):
    from pipeline.texts.settings import TextSettings

    raw_ = json.loads(json.dumps(SETTINGS.raw))
    raw_["evaluation_sets"]["mini"] = {
        "businesses": [{"number": "26.999", "session": 5216}],
    }
    settings = TextSettings(raw=raw_, prompts=SETTINGS.prompts)
    folder = write_snapshot(tmp_path / "raw")
    sel = runner.select(settings, [folder], set_name="mini")
    assert list(sel.sources) == [20269999]
    assert sel.label == "Prüfsatz mini (1 Geschäfte, Sessionen 5216)"
    with pytest.raises(SystemExit, match="nicht zusammen"):
        runner.select(settings, [folder], session=5216, set_name="mini")
