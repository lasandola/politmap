"""Zahlenregeln der KI-Texte (config/texts.yaml 0.19.1, docs/texte.md «Zahlen lesen»).

Jeder Fall der Stichprobe aus der Fehleranalyse vom 16.12.2026 (numbers_differ_between_languages,
number_not_in_quotes, unit_not_in_quotes) mit den Zahlen und Wendungen des Falls, gekürzt.
"""

import copy

import pytest

from pipeline.texts.checks import (
    number_set,
    number_text,
    rule_findings,
    sentence_numbers,
    texts_hash,
    word_numbers,
)
from pipeline.texts.generate import _check_changed, must_change
from pipeline.texts.settings import TEXT_KINDS, TextSettings, load_text_settings

SETTINGS = load_text_settings()
NUMBER_CHECKS = ("number_not_in_quotes", "numbers_differ_between_languages", "unit_not_in_quotes")
FILLER = {
    "de": "Der Bundesrat beantragt die Ablehnung.",
    "fr": "Le Conseil fédéral propose le rejet.",
    "it": "Il Consiglio federale propone di respingere.",
}


def case(quotes: list[str], kind: str, texts: dict[str, list[str]]) -> dict:
    """Geschäft mit den Zitaten f1, f2, … und den Sätzen einer Textart pro Sprache; die übrigen
    Textarten ohne Zahl."""
    facts = [
        {"id": f"f{i}", "field": "submittedText", "lang": "de", "statement": "s", "quote": q}
        for i, q in enumerate(quotes, start=1)
    ]
    ids = [x["id"] for x in facts]
    out = {}
    for lang in SETTINGS.languages:
        out[lang] = {k: [{"text": FILLER[lang], "facts": ids[:1]}] * 2 for k in TEXT_KINDS}
        out[lang]["teaser"] = [{"text": FILLER[lang], "facts": ids[:1]}]
        out[lang][kind] = [{"text": t, "facts": ids} for t in texts[lang]]
    record = {
        "id": 1,
        "number": "26.001",
        "title": {"de": "Titel", "fr": "Titre", "it": "Titolo"},
        "facts": facts,
        "texts": out,
        "checks": {"rules": [], "ai": None},
        "source": {"fields": ["title", "submittedText"]},
    }
    record["checks"]["ai"] = {"textsHash": texts_hash(record), "findings": []}
    return record


def number_findings(record: dict) -> list[tuple]:
    return [
        (x["check"], x.get("lang"), x.get("text"), x.get("sentence"), x["detail"])
        for x in rule_findings(record, SETTINGS)
        if x["check"] in NUMBER_CHECKS
    ]


# Zifferngruppen (Z1)


def test_digit_groups_only_after_one_to_three_digits():
    assert number_set("bis 2030 200 Stellen") == {"2030", "200"}
    assert number_set("2004 427,7 Millionen") == {"2004", "427.7"}
    assert number_set("1 200 000 Franken") == {"1200000"}
    assert number_set("12\u202f345\u00a0678") == {"12345678"}
    assert number_set("1'500 und 1’500") == {"1500"}
    assert number_set("1 2345") == {"1", "2345"}
    assert number_set("50\u2009000 und 10 000,50") == {"50000", "10000.50"}


def test_25_4111_year_before_number_fr_it():
    """Zitat «bis 2030 200 neue IT-Arbeitsplätze»: fr summary 2, summaryEasy 3 und 4, it summary
    2, summaryEasy 3 und 4 (bis 0.18.1 «Zahl ohne Beleg: 200, 2030»)."""
    quote = "jüngst entschieden, bis 2030 200 neue IT-Arbeitsplätze in Portugal zu schaffen"
    for kind in ("summary", "summaryEasy"):
        r = case(
            [quote],
            kind,
            {
                "de": [FILLER["de"], "Laut Begründung sollen bis 2030 200 Stellen entstehen."],
                "fr": [FILLER["fr"], "Selon le développement, 200 postes d'ici à 2030."],
                "it": [FILLER["it"], "Secondo la motivazione, 200 posti entro il 2030."],
            },
        )
        assert number_findings(r) == []


def test_25_4608_year_before_amount():
    """«2004 427,7 Millionen»: de summaryEasy 2 und 3 (number_not_in_quotes und
    unit_not_in_quotes, Grenzfall), fr und it summaryEasy (numbers_differ, bis 0.18.1 «nur de:
    ['2004427.7 million', '2024875.2 million']»)."""
    quote = (
        "Während die Mieterträge im Jahr 2004 noch 427,7 Millionen Franken betrugen, lagen sie "
        "im Jahr 2024 bereits bei 875,2 Millionen Franken"
    )
    r = case(
        [quote],
        "summaryEasy",
        {
            "de": [
                FILLER["de"],
                "Laut Begründung waren es 2004 427,7 Millionen Franken.",
                "Laut Begründung waren es 2024 875,2 Millionen Franken.",
            ],
            "fr": [
                FILLER["fr"],
                "Selon le développement, ils étaient de 427,7 millions de francs en 2004.",
                "Selon le développement, ils étaient de 875,2 millions de francs en 2024.",
            ],
            "it": [
                FILLER["it"],
                "Secondo la motivazione, nel 2004 erano 427,7 milioni di franchi.",
                "Secondo la motivazione, nel 2024 erano 875,2 milioni di franchi.",
            ],
        },
    )
    assert number_findings(r) == []
    # Ein anderer Betrag fällt weiter auf, in de und zwischen den Sprachen
    r["texts"]["de"]["summaryEasy"][1]["text"] = "Laut Begründung waren es 2004 472,7 Millionen."
    found = {(c, lang) for c, lang, *_ in number_findings(r)}
    assert ("number_not_in_quotes", "de") in found
    assert ("unit_not_in_quotes", "de") in found
    assert ("numbers_differ_between_languages", "fr") in found


# Datum mit Monatsname (Z2)


def test_dates_with_month_names_are_equal():
    """Auftrag: «1. Januar 2027» und «1er janvier 2027» gelten als gleich."""
    forms = {
        "de": "ab dem 1. Januar 2027",
        "fr": "dès le 1er janvier 2027",
        "it": "dal 1° gennaio 2027",
    }
    for lang, text in forms.items():
        assert number_set(number_text(text, lang, SETTINGS)) == {"1.1.2027"}
    assert number_set(number_text("am 01.01.2027", "de", SETTINGS)) == {"1.1.2027"}
    assert number_set(number_text("le 10\u00a0décembre\u00a02024", "fr", SETTINGS)) == {
        "10.12.2024"
    }
    # Ohne Tag oder ohne Jahr bleibt der Text, wie er ist; ein Monatsname zählt nur in seiner
    # Sprache, ein Tag über 31 ist kein Tag
    assert number_text("im März 2027", "de", SETTINGS) == "im März 2027"
    assert number_text("am 1. Januar", "de", SETTINGS) == "am 1. Januar"
    assert number_text("le 1er Januar 2027", "fr", SETTINGS) == "le 1er Januar 2027"
    assert number_text("45 mai 2027", "fr", SETTINGS) == "45 mai 2027"
    assert number_text("1. Januar 2027", "de", None) == "1. Januar 2027"


@pytest.mark.parametrize(
    "number,de,fr,it",
    [
        # 26.4063 fr und it summary: «vom 10.12.2024» gegen «10 dicembre 2024»
        ("26.4063", "vom 10.12.2024", "du 10 décembre 2024", "del 10 dicembre 2024"),
        # 25.3713 fr summary: «6.11.2024» gegen «6 novembre 2024»
        ("25.3713", "vom 6.11.2024", "du 6 novembre 2024", "del 6.11.2024"),
    ],
)
def test_date_with_month_name_in_translation(number, de, fr, it):
    r = case(
        [f"Gemäss den Projektionen {de} ist das unrealistisch"],
        "summary",
        {
            "de": [FILLER["de"], f"Laut Begründung gilt die Projektion {de}."],
            "fr": [FILLER["fr"], f"Selon le développement, la projection {fr}."],
            "it": [FILLER["it"], f"Secondo la motivazione, la proiezione {it}."],
        },
    )
    assert number_findings(r) == [], number
    # Ein anderes Datum fällt weiter auf
    r["texts"]["fr"]["summary"][1]["text"] = "Selon le développement, du 7 novembre 2024."
    assert ("numbers_differ_between_languages", "fr") in {
        (c, lang) for c, lang, *_ in number_findings(r)
    }


# Zahlwörter und Ordinalzahlen (Z3)


def test_number_words():
    assert word_numbers("die sechste Revision", "de", SETTINGS) == {"6"}
    assert word_numbers("six mois", "fr", SETTINGS) == {"6"}
    assert word_numbers("dell'ottavo anno", "it", SETTINGS) == {"8"}
    assert word_numbers("secteurs secondaire et tertiaire", "fr", SETTINGS) == {"2", "3"}
    # Nur die Liste der eigenen Sprache: de «sei» (Konjunktiv) ist keine 6
    assert word_numbers("Das sei unrealistisch", "de", SETTINGS) == set()
    # Ohne 1 und ohne Wörter mit anderer Bedeutung
    assert word_numbers("ein Bericht, un rapport", "de", SETTINGS) == set()
    assert word_numbers("Secondo la motivazione, Stati terzi", "it", SETTINGS) == set()
    assert word_numbers("un bâtiment neuf", "fr", SETTINGS) == set()
    assert word_numbers("sechs", "de", None) == set()


def test_24_3964_ordinal_number():
    """de «sechste Revision» (Zitat «sechsten Revision»), fr «6e révision»: fr summary,
    numbers_differ («nur fr: ['6']») und number_not_in_quotes Satz 1 («Zahl ohne Beleg: 6»)."""
    r = case(
        ["im Rahmen der sechsten Revision der Agglomerationsprogramme kofinanziert"],
        "summary",
        {
            "de": [FILLER["de"], "Geprüft wird die sechste Revision der Programme."],
            "fr": [FILLER["fr"], "Il s'agit de la 6e révision du projet d'agglomération."],
            "it": [FILLER["it"], "Si tratta della sesta revisione dei programmi."],
        },
    )
    assert number_findings(r) == []
    # Eine andere Ziffer fällt weiter auf
    r["texts"]["fr"]["summary"][1]["text"] = "Il s'agit de la 7e révision du projet."
    found = {(c, lang) for c, lang, *_ in number_findings(r)}
    assert ("number_not_in_quotes", "fr") in found
    assert ("numbers_differ_between_languages", "fr") in found


def test_26_3530_sectors():
    """de «2. und 3. Sektor», fr «secondaire et tertiaire», it «secondario e terziario»:
    numbers_differ fr («nur de: ['2']») und it («nur de: ['2', '3']»), summary."""
    r = case(
        [
            "mit den Angestellten im 2. und 3. Sektor auf Basis der Medianwerte",
            "Ein Vergleich zwischen dem 3. Quartil der Landwirtschaft und dem Median",
        ],
        "summary",
        {
            "de": [
                "Die Motion will den Vergleich mit Angestellten im 2. und 3. Sektor.",
                "Laut Begründung ist der Vergleich mit dem 3. Quartil nicht sachgerecht.",
            ],
            "fr": [
                "La motion veut la comparaison avec les secteurs secondaire et tertiaire.",
                "Selon le développement, la comparaison avec le 3e quartile n'est pas adaptée.",
            ],
            "it": [
                "La mozione vuole il confronto con i settori secondario e terziario.",
                "Secondo la motivazione, il confronto con il terzo quartile non è adeguato.",
            ],
        },
    )
    assert number_findings(r) == []


def test_26_3531_number_word():
    """de «6 Monate», fr «six mois»: numbers_differ fr summary und summaryEasy («nur de:
    ['6']»)."""
    for kind in ("summary", "summaryEasy"):
        r = case(
            ["Bewilligungen in der Regel für maximal 6 Monate gewährt werden"],
            kind,
            {
                "de": [FILLER["de"], "Bewilligungen sollen maximal 6 Monate gelten."],
                "fr": [FILLER["fr"], "Les autorisations durent six mois au maximum."],
                "it": [FILLER["it"], "Le autorizzazioni valgono al massimo 6 mesi."],
            },
        )
        assert number_findings(r) == [], kind


def test_number_words_never_raise_a_finding():
    """Ein Zahlwort braucht keinen Beleg und verlangt in der anderen Sprache nichts."""
    r = case(
        ["Die Bewilligungen gelten künftig länger"],
        "summary",
        {
            "de": [FILLER["de"], "Bewilligungen gelten sechs Monate."],
            "fr": [FILLER["fr"], "Les autorisations valent sept mois."],
            "it": [FILLER["it"], "Le autorizzazioni valgono sei mesi."],
        },
    )
    assert number_findings(r) == []


# Namen mit Ziffern (Z4)


@pytest.mark.parametrize("kind", ["summary", "summaryEasy"])
def test_25_4737_covid_19(kind):
    """it übernimmt «COVID-19» aus dem amtlichen Text, de «Long Covid»: it summary 2 und
    summaryEasy 3 (number_not_in_quotes «19»), numbers_differ it («nur it: ['19']»)."""
    r = case(
        ["Besonderes Augenmerk soll auf die Lage von Long Covid/ME/CFS-Betroffenen gelegt werden."],
        kind,
        {
            "de": [FILLER["de"], "Besonders geht es um Menschen mit Long Covid/ME/CFS."],
            "fr": [FILLER["fr"], "Il s'agit surtout des personnes avec COVID long/EM/SFC."],
            "it": [FILLER["it"], "Riguarda le persone con sindrome post COVID-19, ME/CFS."],
        },
    )
    assert number_findings(r) == []


def test_26_3854_covid_19():
    """de «Covid-Schulden», it «debiti legati al COVID-19»: it summary 2 und numbers_differ."""
    r = case(
        ["Die Rückzahlung der Covid-Schulden soll folglich zeitlich gestreckt werden."],
        "summary",
        {
            "de": [FILLER["de"], "Die Rückzahlung der Covid-Schulden wird gestreckt."],
            "fr": [FILLER["fr"], "Le remboursement des dettes liées au Covid est étalé."],
            "it": [FILLER["it"], "La restituzione dei debiti legati al COVID-19 è dilazionata."],
        },
    )
    assert number_findings(r) == []


def test_names_with_digits_only_from_the_list():
    assert number_text("COVID-19-Gesetz", "de", SETTINGS).strip() == "-Gesetz"
    assert sentence_numbers("die Covid-19-Pandemie", "de", SETTINGS) == set()
    assert sentence_numbers("COVID-19A", "de", SETTINGS) == {"19"}
    # Andere Ziffern nach Bindestrich bleiben Zahlen: «mi-2025», «Über-50-Jährige», «F-35»
    assert sentence_numbers("à la mi-2025", "fr", SETTINGS) == {"2025"}
    assert sentence_numbers("Über-50-Jährige", "de", SETTINGS) == {"50"}
    assert sentence_numbers("F-35A", "de", SETTINGS) == {"35"}


# Berechtigter Befund bleibt


def test_25_4224_period_not_in_quote_stays():
    """«2022–2026» steht nicht im Zitat: de, fr und it summary 3 bleiben (berechtigt)."""
    r = case(
        ["Eine Meldepflicht widerspricht der Istanbul-Konvention."],
        "summary",
        {
            "de": [FILLER["de"], "Laut Begründung widerspricht das dem Aktionsplan 2022–2026."],
            "fr": [FILLER["fr"], "Selon le développement, cela contredit le plan 2022-2026."],
            "it": [FILLER["it"], "Secondo la motivazione, ciò contraddice il piano 2022-2026."],
        },
    )
    assert sorted(number_findings(r)) == [
        ("number_not_in_quotes", lang, "summary", 2, "Zahl ohne Beleg: 2022, 2026")
        for lang in ("de", "fr", "it")
    ]


# Einstellungen und Korrektur


def test_number_settings_are_checked():
    raw = copy.deepcopy(SETTINGS.raw)
    raw["numbers"]["months"]["de"] = raw["numbers"]["months"]["de"][:11]
    with pytest.raises(SystemExit, match="12"):
        _ = TextSettings(raw, SETTINGS.prompts).month_numbers
    raw = copy.deepcopy(SETTINGS.raw)
    raw["numbers"]["words"]["de"]["3"] = ["zwei"]
    with pytest.raises(SystemExit, match="zwei"):
        _ = TextSettings(raw, SETTINGS.prompts).number_words
    raw = copy.deepcopy(SETTINGS.raw)
    del raw["numbers"]
    plain = TextSettings(raw, SETTINGS.prompts)
    assert number_text("1. Januar 2027 und COVID-19", "de", plain) == "1. Januar 2027 und COVID-19"
    assert word_numbers("sechs", "de", plain) == set()


def test_correction_reads_numbers_like_the_rule():
    """Die Korrektur prüft «Zahl ohne Beleg» mit derselben Lesart wie die Regel."""
    r = case(
        ["Die Projektionen sind unrealistisch"],
        "summary",
        {
            "de": [FILLER["de"], "Laut Begründung gilt die Projektion vom 6.11.2024."],
            "fr": [FILLER["fr"], "Selon le développement, la projection du 6 novembre 2024."],
            "it": [FILLER["it"], "Secondo la motivazione, la proiezione del 6.11.2024."],
        },
    )
    fails = [x for x in rule_findings(r, SETTINGS) if x["check"] == "number_not_in_quotes"]
    assert {(x["lang"], x["detail"]) for x in fails} == {
        (lang, "Zahl ohne Beleg: 6.11.2024") for lang in ("de", "fr", "it")
    }
    wanted = must_change(r, fails, ["fr.summary.2"], SETTINGS)["fr.summary.2"]
    with pytest.raises(ValueError, match="6.11.2024"):
        _check_changed("fr.summary.2", [{"text": "Projection du 6 novembre 2024."}], wanted)
    _check_changed("fr.summary.2", [{"text": "Selon le développement, c'est irréaliste."}], wanted)
    assert wanted["numbers"] == ["6.11.2024"]
