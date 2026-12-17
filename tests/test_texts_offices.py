"""Entscheide der Redaktion vom 17.12.2026 (config/texts.yaml 0.20.3, config/glossary.yaml 0.2.0,
docs/texte.md «Bundesstellen», «Wertungswörter», «Gesperrte deutsche Fassung», «Ablage und
Status»): feste Liste der Bundesstellen, Regel office_form (nur Hinweis), alte Namen mit Hinweis
auf den heutigen, banned_term mit Zitat und Zuschreibung und in fr und it nur mit Treffer im
deutschen Satz, ausgelassene Übersetzung nachholen, kein Auftrag bei zu wenig amtlichem Text."""

import copy
import json

import pytest

from pipeline.texts import glossary as gloss
from pipeline.texts import run as runner
from pipeline.texts import store
from pipeline.texts.checks import (
    SOURCE_CHECKS,
    apply_rule_checks,
    fail_findings,
    office_form_findings,
    rule_findings,
)
from pipeline.texts.generate import (
    decide,
    resume_translation,
    too_few_facts,
    translation_resumable,
)
from pipeline.texts.llm import ModelError, Usage
from pipeline.texts.settings import TEXT_KINDS, load_text_settings
from pipeline.texts.source import BusinessSource
from tests.test_texts_rewrite import (  # noqa: F401
    NO_REWRITE,
    WHOLE,
    WRITER,
    _no_fix,
    _run,
    _server,
    _unknown_fact,
    api,
    raw,
)
from tests.test_texts_run import _systems

SETTINGS = load_text_settings()
LANGS = SETTINGS.languages
CFG = gloss.load_config()
OFFICE = "drafts.competentOffices.office"
AUTHORITY = "drafts.competentAuthorities.authority"


# --- Liste in config/glossary.yaml -----------------------------------------------------------


def test_glossary_lists_66_offices_with_evidence():
    assert gloss.version(CFG) == "0.2.0"
    entries = [e for e in CFG["entries"] if e.get("kind")]
    offices = CFG["offices"]
    assert len(entries) == 16 and len(offices) == 50
    keys = [str(e["key"]) for e in CFG["entries"]] + [str(o["key"]) for o in offices]
    assert len(keys) == len(set(keys))
    for item in [*entries, *offices]:
        assert str(item.get("evidence") or "").strip(), item["key"]
        assert item["kind"] in {
            "Departement",
            "Bundeskanzlei",
            "Staatssekretariat",
            "Amt",
            "Verwaltung",
            "Direktion",
            "Generalsekretariat",
            "Aufsicht",
            "Kommission",
            "Institut",
        }
    assert {o["field"] for o in offices} == {OFFICE, AUTHORITY}
    # Nachfolger: ein Schlüssel der Liste
    former = {str(x["key"]): str(x["former"]) for x in [*entries, *offices] if x.get("former")}
    assert set(former.values()) <= set(keys) and len(former) == 3
    # Eigene Einträge mit Namen in allen Sprachen (sonst fielen sie weg)
    assert len([e for e in gloss.config_entries(CFG, LANGS) if e.get("kind")]) == 16


def test_glossary_traits_of_the_decision():
    items = [*CFG["entries"], *CFG["offices"]]
    as_name = {str(x["key"]) for x in items if x.get("abbreviation_as_name")}
    assert as_name == {"armasuisse", "meteoschweiz", "swissmedic", "1121012", "1121016"}
    ambiguous = {
        str(x["key"]): x["ambiguous_abbreviation"] for x in items if x.get("ambiguous_abbreviation")
    }
    assert set(ambiguous) == {"1151000", "1121061", "1121008", "1121017", "1121037"}
    assert ambiguous["1151000"] == ["de", "it"] and ambiguous["1121017"] == ["de", "fr", "it"]
    for name in ("Parlament", "Gruppe Verteidigung", "Politische Direktion"):
        assert name not in json.dumps(CFG, ensure_ascii=False).split("Nicht in der Liste")[0]
    keys = {str(o["key"]) for o in CFG["offices"]}
    assert not keys & {"1401004", "1121076", "1121090", "1121101", "1121102"}


# --- Einträge und Begriffsliste pro Geschäft ---------------------------------------------------


def _raw_entry(field, key, de, fr, it):
    entry = {"field": field, "key": key, "business": 1}
    for lang, (name, abbr) in zip(LANGS, (de, fr, it), strict=True):
        entry[lang] = {"name": name} | ({"abbreviation": abbr} if abbr else {})
    return entry


RAW = [
    _raw_entry(
        OFFICE,
        "1121007",
        ("Bundesamt für Gesundheit", "BAG"),
        ("Office fédéral de la santé publique", "OFSP"),
        ("Ufficio federale della sanità pubblica", "UFSP"),
    ),
    _raw_entry(
        OFFICE,
        "1121053",
        ("Eidgenössische Zollverwaltung", "EZV"),
        ("Office fédéral de la douane et de la sécurité des frontières", "OFDF"),
        ("Amministrazione federale delle dogane", "AFD"),
    ),
    _raw_entry(
        OFFICE,
        "1121016",
        ("Bundesamt für Polizei", "fedpol"),
        ("Office fédéral de la police", "fedpol"),
        ("Ufficio federale di polizia", "fedpol"),
    ),
    _raw_entry(
        AUTHORITY,
        "1151000",
        ("Bundeskanzlei", "BK"),
        ("Chancellerie fédérale", "ChF"),
        ("Cancelleria federale", "CaF"),
    ),
]


def _entries() -> list[dict]:
    return gloss.apply_offices(copy.deepcopy(RAW), CFG, LANGS) + gloss.config_entries(CFG, LANGS)


def test_offices_get_traits_and_fixed_names():
    by_key = {e["key"]: e for e in _entries()}
    ezv = by_key["1121053"]
    assert ezv["kind"] == "Verwaltung" and ezv["former"] == "bazg"
    # fr aus config/glossary.yaml statt der Rohdaten (dort schon der heutige Name)
    assert ezv["fr"] == {"name": "Administration fédérale des douanes", "abbreviation": "AFD"}
    assert ezv["fromConfig"] == ["fr"] and ezv["it"]["abbreviation"] == "AFD"
    assert by_key["1121016"]["abbreviationAsName"] is True
    assert by_key["1151000"]["ambiguousAbbreviation"] == ["de", "it"]
    assert (
        "kind"
        not in gloss.apply_offices(
            [_raw_entry(OFFICE, "9", ("A", None), ("B", None), ("C", None))], CFG, LANGS
        )[0]
    )
    stored = gloss.record_entries([ezv])[0]
    assert stored["kind"] == "Verwaltung" and stored["former"] == "bazg"
    assert stored["fromConfig"] == ["fr"]


def test_inflected_names_count_in_german():
    """Kopfwörter gebeugt (Fehleranalyse vom 16.12.2026: 24.3484, 25.4616)."""
    bag = {"name": "Bundesamt für Gesundheit", "abbreviation": "BAG"}
    sem = {"name": "Staatssekretariat für Migration", "abbreviation": "SEM"}
    wbf = {"name": "Eidgenössisches Departement für Wirtschaft, Bildung und Forschung"}
    assert gloss.mentions("laut Angaben des Bundesamts für Gesundheit", bag, True, 3)
    assert gloss.mentions("Aufgabe des Staatssekretariats für Migration", sem, True, 3)
    assert gloss.mentions(
        "beim Eidgenössischen Departement für Wirtschaft, Bildung und Forschung", wbf, True, 3
    )
    assert not gloss.mentions("das Bundesamt für Gesundheitswesen", bag, True, 3)
    assert not gloss.mentions("das Bundesamt fürs Gesundheit", bag, True, 3)
    # fr und it ohne Beugung, wie bisher
    assert not gloss.mentions("les Offices fédéraux", {"name": "Office fédéral"}, False, 3)
    found = gloss.find("Das BAG und das Bundesamt für Gesundheit (BAG).", bag, True, 3)
    assert [x[2] for x in found] == [True, False, True]


def _source(text: str, glossary: list[dict] | None = None, **fields) -> BusinessSource:
    src = BusinessSource(
        id=20260001,
        number="26.001",
        type_key="MOTION",
        snapshot="parl_ws/nr/session_5216/x",
        downloaded_at="2026-12-17T00:00:00Z",
        title={"de": "Testgesetz", "fr": "Loi sur les tests", "it": "Legge sui test"},
        fields={"de": {"submittedText": text}, **fields},
    )
    if glossary is None:
        glossary = gloss.for_source(src, _entries(), LANGS, gloss.min_abbreviation_chars(CFG))
    src.glossary = glossary
    return src


def test_ambiguous_abbreviation_does_not_select_and_successor_comes_along():
    keys = {e["key"] for e in _source("Die BK und das BAG prüfen.").glossary}
    assert "1121007" in keys and "1151000" not in keys
    keys = {e["key"] for e in _source("Die Bundeskanzlei prüft.").glossary}
    assert "1151000" in keys
    keys = {e["key"] for e in _source("Die Eidgenössische Zollverwaltung prüft.").glossary}
    assert {"1121053", "bazg"} <= keys


def test_prompt_block_names_traits_and_todays_name():
    src = _source("Die Eidgenössische Zollverwaltung, fedpol und die Bundeskanzlei prüfen.")
    plain = gloss.prompt_block(src.glossary, ["de", "fr"])
    rules = gloss.prompt_block(src.glossary, ["de", "fr"], rules=True)
    hint = "alter Name, heute: de: Bundesamt für Zoll und Grenzsicherheit (BAZG) | fr: "
    assert hint in plain and hint in rules
    assert "Bundesstelle:" not in plain
    assert "[Bundesstelle: Verwaltung; alter Name, heute: de: Bundesamt" in rules
    assert "Kürzel darf allein stehen" in rules and "Kürzel mehrdeutig, nur der Name" in rules
    # Nur die Sprachen des Auftrags: das Kürzel der Bundeskanzlei ist in fr nicht mehrdeutig
    fr_only = gloss.prompt_block(src.glossary, ["fr"], rules=True)
    assert "Kürzel mehrdeutig" not in fr_only


# --- office_form ------------------------------------------------------------------------------


def _record(texts: dict, facts: list[dict] | None = None) -> dict:
    return {
        "id": 20260001,
        "number": "26.001",
        "title": {"de": "Testgesetz", "fr": "Loi sur les tests", "it": "Legge sui test"},
        "facts": facts
        or [
            {
                "id": "f1",
                "field": "submittedText",
                "lang": "de",
                "statement": "s",
                "quote": "Die Eidgenössische Zollverwaltung prüft.",
            }
        ],
        "texts": {
            lang: {
                kind: [{"text": t, "facts": ["f1"]} for t in texts.get(lang, {}).get(kind, [])]
                for kind in TEXT_KINDS
            }
            for lang in LANGS
        },
        "checks": {"status": None, "rules": [], "ai": None},
        "review": {"status": "unreviewed"},
        "source": {"fields": ["submittedText"]},
    }


def _details(texts: dict, src: BusinessSource) -> dict:
    found = office_form_findings(_record(texts), SETTINGS, src)
    assert all(x["level"] == "warn" for x in found)
    return {(x["lang"], x["text"], x["sentence"]): x["detail"] for x in found}


SRC = _source(
    "Das Bundesamt für Gesundheit, die Eidgenössische Zollverwaltung, fedpol und die "
    "Bundeskanzlei prüfen."
)


def test_office_form_is_only_a_hint():
    assert SETTINGS.level("office_form") == "warn"
    assert "office_form" in SOURCE_CHECKS
    assert SETTINGS.raw["review"]["labels"]["office_form"] == "Form einer Bundesstelle"
    record = _record({"de": {"teaser": ["Das BAG prüft."]}})
    apply_rule_checks(record, SETTINGS, SRC)
    office = [x for x in record["checks"]["rules"] if x["check"] == "office_form"]
    assert office and not [x for x in fail_findings(record, SETTINGS) if x in office]
    hard = SETTINGS.raw["review"].get("hard_checks") or []
    assert "office_form" not in hard


def test_office_form_summary_first_full_name_then_abbreviation():
    good = {
        "de": {
            "summary": [
                "Das Bundesamt für Gesundheit (BAG) prüft.",
                "Das BAG berichtet, fedpol hilft.",
            ]
        }
    }
    assert _details(good, SRC) == {}
    inflected = {"de": {"summary": ["Laut dem Bundesamts für Gesundheit (BAG) prüft das BAG."]}}
    assert _details(inflected, SRC) == {}
    bad = {"de": {"summary": ["Das BAG prüft.", "Das Bundesamt für Gesundheit (BAG) berichtet."]}}
    assert _details(bad, SRC) == {
        ("de", "summary", 1): "Form einer Bundesstelle: Kürzel «BAG» ohne Vollname davor"
    }


def test_office_form_teaser_and_easy_only_full_name():
    texts = {
        "de": {
            "teaser": ["Das Bundesamt für Gesundheit (BAG) prüft."],
            "summaryEasy": ["Das Bundesamt für Gesundheit prüft.", "fedpol hilft."],
        }
    }
    assert _details(texts, SRC) == {
        ("de", "teaser", 1): "Form einer Bundesstelle: Kürzel «BAG» statt Vollname"
    }


def test_office_form_ambiguous_and_foreign_abbreviation():
    texts = {
        "de": {"summary": ["Die Bundeskanzlei (BK) prüft."]},
        "fr": {"summary": ["Le BAG et l'Office fédéral de la santé publique (OFSP) examinent."]},
        "it": {"summary": ["L'Ufficio federale della sanità pubblica (UFSP) esamina."]},
    }
    assert _details(texts, SRC) == {
        ("de", "summary", 1): "Form einer Bundesstelle: mehrdeutiges Kürzel «BK»",
        ("fr", "summary", 1): "Form einer Bundesstelle: Kürzel einer anderen Sprache «BAG»",
    }


def test_old_name_with_hint_has_no_false_alarm():
    """K41: «die Eidgenössische Zollverwaltung (EZV, heute BAZG)»: kein Befund einer Regel, die
    der Hinweis treffen könnte (office_form, german_word, glossary_form, glossary_term,
    Zahlen, Wertungswörter)."""
    texts = {
        "de": {
            "teaser": [
                "Die Eidgenössische Zollverwaltung (heute: Bundesamt für Zoll und "
                "Grenzsicherheit) prüft."
            ],
            "summary": [
                "Die Eidgenössische Zollverwaltung (EZV, heute BAZG) prüft.",
                "Die EZV prüft.",
            ],
            "summaryEasy": [
                "Die Eidgenössische Zollverwaltung (heute: Bundesamt für Zoll und "
                "Grenzsicherheit) prüft.",
                "Sie prüft.",
            ],
        },
        "fr": {
            "teaser": [
                "L'Administration fédérale des douanes (aujourd'hui : Office fédéral de la douane "
                "et de la sécurité des frontières) examine."
            ],
            "summary": [
                "L'Administration fédérale des douanes (AFD, aujourd'hui OFDF) examine.",
                "L'AFD examine.",
            ],
            "summaryEasy": [
                "L'Administration fédérale des douanes (aujourd'hui : Office fédéral de la douane "
                "et de la sécurité des frontières) examine.",
                "Elle examine.",
            ],
        },
        "it": {
            "teaser": [
                "L'Amministrazione federale delle dogane (oggi: Ufficio federale della dogana e "
                "della sicurezza dei confini) esamina."
            ],
            "summary": [
                "L'Amministrazione federale delle dogane (AFD, oggi UDSC) esamina.",
                "L'AFD esamina.",
            ],
            "summaryEasy": [
                "L'Amministrazione federale delle dogane (oggi: Ufficio federale della dogana e "
                "della sicurezza dei confini) esamina.",
                "Esamina.",
            ],
        },
    }
    src = _source(
        "Die Eidgenössische Zollverwaltung prüft.",
        fr={"submittedText": "L'Administration fédérale des douanes examine."},
        it={"submittedText": "L'Amministrazione federale delle dogane esamina."},
    )
    assert {"1121053", "bazg"} <= {e["key"] for e in src.glossary}
    record = _record(texts)
    record["generated"] = {"glossary": gloss.record_entries(src.glossary)}
    found = rule_findings(record, SETTINGS, src)
    hits = {
        x["check"]
        for x in found
        if x["check"]
        in {
            "office_form",
            "german_word",
            "glossary_form",
            "glossary_term",
            "number_not_in_quotes",
            "numbers_differ_between_languages",
            "banned_term",
            "several_sentences",
            "wrong_language",
        }
    }
    assert hits == set(), [x for x in found if x["check"] in hits]
    # Ohne Hinweis: nur ein Hinweis office_form, keine Sperre
    texts["de"]["summary"][0] = "Die Eidgenössische Zollverwaltung (EZV) prüft."
    found = office_form_findings(_record(texts), SETTINGS, src)
    assert [(x["lang"], x["sentence"], x["detail"], x["level"]) for x in found] == [
        (
            "de",
            1,
            "Form einer Bundesstelle: alter Name «Eidgenössische Zollverwaltung» ohne heutigen",
            "warn",
        )
    ]


def test_check_prompts_treat_forms_as_equal():
    check = SETTINGS.prompts["check"]
    assert "Name, Kürzel und «Name (Kürzel)» derselben Stelle gelten als gleich" in check
    assert "Hinweis auf den heutigen Namen" in check and "keine neue Tatsache" in check
    assert "derselben Bundesstelle gelten als gleich" in SETTINGS.prompts["check_translation"]
    for key in ("write", "correct", "translate"):
        assert "Bundesstelle" in SETTINGS.prompts[key], key
    assert SETTINGS.prompt_version == "13" and not SETTINGS.regenerate_on_prompt_change


# --- banned_term (K42, M3) --------------------------------------------------------------------


QUOTE = "Die Kontrolle der wichtigsten Grenzübergänge ist zu verstärken."


def _banned(de: list[str], fr: list[str] | None = None) -> set:
    facts = [{"id": "f1", "field": "submittedText", "lang": "de", "statement": "s", "quote": QUOTE}]
    texts = {"de": {"summary": de}}
    if fr is not None:
        texts["fr"] = {"summary": fr}
    found = rule_findings(_record(texts, facts), SETTINGS)
    return {
        (x["check"], x["lang"], x.get("sentence"), x["detail"])
        for x in found
        if x["check"] in ("banned_term", "caution_term")
    }


def test_banned_word_from_the_quote_is_allowed_when_attributed():
    assert (
        _banned(["Die Motion fordert, die wichtigsten Grenzübergänge zu kontrollieren."]) == set()
    )
    assert _banned(["Laut Motion sind die wichtigsten Grenzübergänge zu kontrollieren."]) == set()
    # Ohne Zuschreibung bleibt der Befund
    assert _banned(["Die wichtigsten Grenzübergänge werden kontrolliert."]) == {
        ("banned_term", "de", 1, "wichtig")
    }
    # Das Wort steht so nicht im Zitat («wichtige», nicht «wichtigsten»)
    assert _banned(["Die Motion fordert eine wichtige Kontrolle."]) == {
        ("banned_term", "de", 1, "wichtig")
    }


def test_banned_word_in_french_only_blocks_with_a_german_hit():
    softened = "important (Wertungswort, deutscher Satz ohne Treffer)"
    assert _banned(["Die Kontrolle ist vorgesehen."], ["Un contrôle important est prévu."]) == {
        ("caution_term", "fr", 1, softened)
    }
    assert _banned(
        ["Eine wichtige Kontrolle ist vorgesehen."], ["Un contrôle important est prévu."]
    ) == {("banned_term", "de", 1, "wichtig"), ("banned_term", "fr", 1, "important")}
    # Erlaubt im deutschen Satz (Zitat und Zuschreibung): dann auch in fr nur ein Hinweis
    assert _banned(
        ["Die Motion fordert, die wichtigsten Grenzübergänge zu kontrollieren."],
        ["La motion demande de contrôler les postes frontières les plus importants."],
    ) == {("caution_term", "fr", 1, "importants (Wertungswort, deutscher Satz ohne Treffer)")}


# --- Übersetzung nachholen (K43) ---------------------------------------------------------------


def test_skipped_translation_is_resumed_when_the_reason_is_gone(api, raw, tmp_path):  # noqa: F811
    """Text eines früheren Laufs, nicht übersetzt (Grund nach den Regeln von damals): Ist der Grund
    weg, übersetzt der Lauf und prüft danach, ohne neu zu schreiben."""
    log: list = []
    api["transport"] = _server(
        log, lambda n: [], first=lambda: _unknown_fact("summaryEasy"), fix=_no_fix
    )
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    before = store.load(20260001, content)
    reason = before["generated"]["translation"]["skipped"]
    assert reason.endswith("fail: unknown_fact") and set(before["texts"]) == {"de"}
    # Grund bleibt (Regeln von damals): kein Auftrag
    log.clear()
    result = _run(WHOLE, raw, content)
    assert log == [] and result.checked[20260001] == "untranslated"
    assert result.generated[20260001] == "skipped"
    # Heutige Regeln (Freigabe pro Textart), ohne Neuschreiben: Grund weg
    assert translation_resumable(before, WHOLE, WRITER.key) is False
    assert translation_resumable(before, NO_REWRITE, WRITER.key)
    result = runner.run(
        NO_REWRITE,
        runner.select(NO_REWRITE, raw, ids="20260001"),
        WRITER,
        NO_REWRITE.model("mistral-small-4"),
        no_lms=True,
        content=content,
    )
    systems = _systems(log)
    assert systems[:2] == ["translate", "translate"] and "texts" not in systems
    assert result.generated[20260001] == "translated"
    assert result.checked[20260001] == "checked"
    record = store.load(20260001, content)
    translation = record["generated"]["translation"]
    assert "skipped" not in translation and translation["languages"] == ["fr", "it"]
    assert translation["resumed"]["skipped"] == reason
    assert translation["resumed"]["usage"]["calls"] == 2
    assert record["generated"]["usage"]["calls"] == before["generated"]["usage"]["calls"] + 2
    assert set(record["texts"]) == set(LANGS) and record["checks"]["ai"]
    assert "translated" in runner.GENERATED_LABELS


def test_resume_needs_an_untouched_text_of_the_same_writer(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(
        log, lambda n: [], first=lambda: _unknown_fact("summaryEasy"), fix=_no_fix
    )
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    record = store.load(20260001, content)
    apply_rule_checks(record, NO_REWRITE)
    assert translation_resumable(record, NO_REWRITE, WRITER.key)
    assert not translation_resumable(record, NO_REWRITE, "anderes-modell")
    for change in (
        lambda r: r["review"].update(kinds={"summary": {"status": "approved"}}),
        lambda r: r["review"].update(status="rejected"),
        lambda r: r.update(error="x"),
        lambda r: r["generated"]["translation"].pop("skipped"),
    ):
        other = copy.deepcopy(record)
        change(other)
        assert not translation_resumable(other, NO_REWRITE, WRITER.key)


def test_failed_resume_keeps_the_file(api, raw, tmp_path):  # noqa: F811
    log: list = []
    api["transport"] = _server(
        log, lambda n: [], first=lambda: _unknown_fact("summaryEasy"), fix=_no_fix
    )
    content = tmp_path / "content"
    _run(WHOLE, raw, content)
    record = store.load(20260001, content)
    before = copy.deepcopy(record)
    src = runner.select(NO_REWRITE, raw, ids="20260001").sources[20260001]

    class Failing:
        def complete_json(self, *args, **kwargs):
            raise ModelError("keine gültige Antwort", Usage(calls=2, input_tokens=10))

    with pytest.raises(ModelError) as e:
        resume_translation(src, record, NO_REWRITE, WRITER, Failing())
    assert e.value.usage.calls >= 2 and record == before


# --- zu wenig amtlicher Text (K44) -------------------------------------------------------------


def test_thin_source_gets_no_job_until_the_source_changes(api, raw, tmp_path):  # noqa: F811
    sel = runner.select(SETTINGS, raw, ids="20260001")
    src = sel.sources[20260001]
    existing = {
        "id": 20260001,
        "number": src.number,
        "title": dict(src.title),
        "review": {"status": "unreviewed", "date": None, "languages": [], "note": None},
        "texts": {},
        "facts": [],
        "checks": {"status": "fail", "rules": [], "ai": None},
        "source": {"hash": src.hash(), "fields": src.field_names()},
        "generated": {"writer": {"key": WRITER.key}, "promptVersion": SETTINGS.prompt_version},
        "error": "nur 1 geprüfte Fakten",
    }
    assert too_few_facts(existing, SETTINGS) == 1
    assert decide(existing, src, WRITER, SETTINGS, force=False) == "thin_source"
    assert decide(existing, src, WRITER, SETTINGS, force=True) == "generate"
    assert decide(existing, src, WRITER, SETTINGS, force=False, regenerate=True) == "generate"
    changed = copy.deepcopy(existing)
    changed["source"]["hash"] = "anders"
    assert decide(changed, src, WRITER, SETTINGS, force=False) == "generate"
    for error in (
        "gemma-4-31b: keine gültige Antwort",
        f"nur {SETTINGS.raw['facts']['min']} geprüfte Fakten",
    ):
        other = dict(existing, error=error)
        assert too_few_facts(other, SETTINGS) is None
        assert decide(other, src, WRITER, SETTINGS, force=False) == "generate"

    content = tmp_path / "content"
    store.write(existing, content)
    log: list = []
    api["transport"] = _server(log, lambda n: [])
    result = runner.run(
        SETTINGS, sel, WRITER, SETTINGS.model("mistral-small-4"), no_lms=True, content=content
    )
    assert log == [] and result.generated[20260001] == "thin_source"
    assert store.load(20260001, content)["error"] == "nur 1 geprüfte Fakten"
    assert "thin_source" in runner.GENERATED_LABELS
