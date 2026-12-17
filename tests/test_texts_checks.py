import copy
from collections import Counter

from pipeline.texts.checks import (
    apply_rule_checks,
    language_of,
    number_set,
    readability,
    rule_findings,
    several_sentences,
    status,
    texts_hash,
    unit_pairs,
    year_intervals,
)
from pipeline.texts.settings import TextSettings, load_text_settings
from pipeline.texts.source import html_to_text, normalize

SETTINGS = load_text_settings()


def sentence(text, *facts):
    return {"text": text, "facts": list(facts) or ["f1"]}


def record(**override):
    base = {
        "id": 1,
        "number": "26.001",
        "title": {"de": "Testgesetz 2027", "fr": "Loi sur les tests 2027", "it": "Legge 2027"},
        "facts": [
            {
                "id": "f1",
                "field": "initialSituation",
                "lang": "de",
                "statement": "s",
                "quote": "Kosten von 2,5 Millionen Franken ab 2027",
            },
        ],
        "texts": {
            "de": {
                "teaser": [sentence("Worum es geht.")],
                "summary": [sentence("Satz eins."), sentence("Es kostet 2,5 Millionen.")],
                "summaryEasy": [sentence("Das ist kurz."), sentence("Das ist auch kurz.")],
            },
            "fr": {
                "teaser": [sentence("De quoi il s'agit.")],
                "summary": [sentence("Phrase un."), sentence("Cela coûte 2,5 millions.")],
                "summaryEasy": [sentence("C'est court."), sentence("C'est aussi court.")],
            },
            "it": {
                "teaser": [sentence("Di cosa si tratta.")],
                "summary": [sentence("Frase uno."), sentence("Costa 2,5 milioni.")],
                "summaryEasy": [sentence("È breve."), sentence("È anche breve.")],
            },
        },
        "checks": {"rules": [], "ai": None},
        "source": {"fields": ["title", "initialSituation"]},
    }
    base.update(override)
    base["checks"]["ai"] = {"textsHash": texts_hash(base), "findings": []}
    return base


def checks_of(r):
    return {(x["check"], x.get("lang"), x.get("text")) for x in rule_findings(r, SETTINGS)}


def test_clean_record_has_no_fail():
    r = record()
    found = rule_findings(r, SETTINGS)
    assert not [x for x in found if x["level"] == "fail"], found


def test_numbers_must_be_in_quotes_or_title():
    r = record()
    r["texts"]["de"]["summary"][1]["text"] = "Es kostet 3 Millionen ab 2027."
    found = checks_of(r)
    assert ("number_not_in_quotes", "de", "summary") in found
    assert ("numbers_differ_between_languages", "fr", "summary") in found


def test_number_formats():
    assert number_set("1'500 Franken, 1’500, 1 500 und 2,5 Mio.") == {"1500", "2.5"}
    assert number_set("am 05.06.2026") == {"5.6.2026"}  # seit 0.19.1 ohne führende Null
    assert number_set("Art. 5") == {"5"}


def test_every_kind_of_space_separates_thousands():
    """Messlauf 12.12.2026 (26.022): Zitat mit «50 000» und U+2005 als Trenner."""
    for space in ("\u00a0", "\u2005", "\u2007", "\u2009", "\u200a", "\u202f"):
        assert number_set(f"bis 50{space}000 Franken") == {"50000"}
    assert number_set("1\u2005234\u2005567") == {"1234567"}


def test_date_parts_count_as_belegt():
    r = record()
    r["facts"][0]["quote"] = "Medienmitteilung des Bundesrates vom 05.06.2026"
    for lang in ("de", "fr", "it"):
        r["texts"][lang]["summary"][1]["text"] = "Am 5. Juni 2026 verabschiedet."
    assert not any(x[0] == "number_not_in_quotes" for x in checks_of(r))


def test_lengths_and_sentence_counts():
    r = record()
    limit = SETTINGS.limit("teaser", "limit_chars")
    r["texts"]["de"]["teaser"] = [sentence("x" * (limit + 1))]
    r["texts"]["fr"]["summary"] = [sentence("Un seul.")]
    words = SETTINGS.limit("summaryEasy", "limit_words_per_sentence")
    long_easy = " ".join(["Wort"] * (words + 1)) + "."
    r["texts"]["it"]["summaryEasy"][0]["text"] = long_easy
    found = checks_of(r)
    assert ("too_long", "de", "teaser") in found
    assert ("sentence_count", "fr", "summary") in found
    assert ("sentence_too_long", "it", "summaryEasy") in found


def test_over_target_but_under_limit_is_only_a_hint():
    """Entscheid 12.12.2026: Ziel 120 Zeichen, gesperrt erst über 150."""
    r = record()
    target = SETTINGS.limit("teaser", "max_chars")
    assert target < SETTINGS.limit("teaser", "limit_chars")
    r["texts"]["de"]["teaser"] = [sentence("x" * (target + 1))]
    words = SETTINGS.limit("summaryEasy", "max_words_per_sentence")
    r["texts"]["it"]["summaryEasy"][0]["text"] = " ".join(["Wort"] * (words + 1)) + "."
    found = checks_of(r)
    assert ("over_target", "de", "teaser") in found
    assert ("sentence_over_target", "it", "summaryEasy") in found
    assert ("too_long", "de", "teaser") not in found
    assert ("sentence_too_long", "it", "summaryEasy") not in found
    assert SETTINGS.level("over_target") == SETTINGS.level("sentence_over_target") == "warn"


def test_missing_and_unknown_facts():
    r = record()
    r["texts"]["de"]["summary"][0]["facts"] = []
    r["texts"]["de"]["summary"][1]["facts"] = ["f9"]
    del r["texts"]["it"]["teaser"]
    found = checks_of(r)
    assert ("sentence_without_fact", "de", "summary") in found
    assert ("unknown_fact", "de", "summary") in found
    assert ("missing_text", "it", "teaser") in found


def test_banned_terms_but_not_from_official_title():
    r = record()
    r["texts"]["de"]["summary"][0]["text"] = "Eine wichtige Änderung."
    r["texts"]["fr"]["summary"][0]["text"] = "Une modification nécessaire."
    found = checks_of(r)
    assert ("banned_term", "de", "summary") in found
    assert ("caution_term", "fr", "summary") in found
    r = record(title={"de": "Volksinitiative gegen Masseneinwanderung", "fr": "", "it": ""})
    r["texts"]["de"]["summary"][0]["text"] = "Die Volksinitiative gegen Masseneinwanderung."
    assert ("banned_term", "de", "summary") not in checks_of(r)


def test_eszett_is_banned_in_german():
    r = record()
    r["texts"]["de"]["summary"][0]["text"] = "Das Gesetz regelt die Grösse und das Maß."
    assert ("banned_term", "de", "summary") in checks_of(r)


def test_wrong_language():
    r = record()
    r["texts"]["fr"]["summary"] = [
        sentence("Der Bundesrat will die Kosten für die Gemeinden senken."),
        sentence("Das ist nicht mit dem Bund abgesprochen."),
    ]
    r["texts"]["it"]["summary"] = [
        sentence("Il Consiglio federale vuole ridurre i costi per i Comuni."),
        sentence("La modifica non è stata discussa con il Cantone."),
    ]
    found = checks_of(r)
    assert ("wrong_language", "fr", "summary") in found
    assert ("wrong_language", "it", "summary") not in found


# Kurze Sätze wie in content/businesses/ (Kurztexte), je mit wenigen Hinweisen
SHORT = {
    "de": [
        # 24.4281: galt bis texts.yaml 0.17.1 als fr («des» zweimal, de nur «eine»)
        "Ein Postulat verlangt vom Bundesrat eine Prüfung zur besseren Lesbarkeit des "
        "Voranschlags des Bundes.",
        "Der Bundesrat will die Kosten für die Gemeinden senken.",
        "Die Motion verlangt einen Bericht zur Lage im Asylbereich.",
    ],
    "fr": [
        "Le Conseil fédéral veut moderniser le système des poursuites et faire progresser la "
        "numérisation.",
        "Le Conseil fédéral s'occupe du rapport entre différents salaires minimaux.",
        "Le Conseil fédéral veut renforcer la place économique suisse pour les réassurances.",
    ],
    "it": [
        "Il Consiglio federale vuole modernizzare il settore delle esecuzioni e promuovere la "
        "digitalizzazione.",
        "Il Consiglio federale esamina il rapporto tra diversi salari minimi.",
        "Il Consiglio federale chiede la garanzia per le modifiche costituzionali a Berna, "
        "Vaud, Giura e Ginevra.",
    ],
}


def test_language_of_short_sentences():
    for lang, sentences in SHORT.items():
        for text in sentences:
            assert language_of(text, SETTINGS) == lang, text


def test_wrong_language_in_short_teaser():
    # Der Satz oben ohne Befund, ein ganzer Satz einer anderen Sprache mit Befund
    r = record()
    r["texts"]["de"]["teaser"] = [sentence(SHORT["de"][0])]
    assert ("wrong_language", "de", "teaser") not in checks_of(r)
    for lang, other in (("de", "fr"), ("de", "it"), ("fr", "de"), ("fr", "it"), ("it", "fr")):
        r = record()
        r["texts"][lang]["teaser"] = [sentence(SHORT[other][0])]
        found = [x for x in rule_findings(r, SETTINGS) if x["check"] == "wrong_language"]
        assert [(x["lang"], x["text"], x["detail"]) for x in found] == [
            (lang, "teaser", f"Text ist {other}")
        ]


def test_language_words_shared_count_for_no_language():
    vocab = SETTINGS.language_words
    for word in ("des", "la", "le", "il", "un", "non", "alle", "per", "da", "in", "e", "con"):
        assert not any(word in listed for listed in vocab.values()), word
    langs = list(vocab)
    for i, a in enumerate(langs):
        for b in langs[i + 1 :]:
            assert not vocab[a] & vocab[b]
    # Ein Wort in zwei Listen zählt für keine, ignore ebenso
    raw = copy.deepcopy(SETTINGS.raw)
    raw["wrong_language"]["words"]["fr"].append("dass")
    raw["wrong_language"]["ignore"].append("une")
    settings = TextSettings(raw=raw, prompts=SETTINGS.prompts)
    assert "dass" not in settings.language_words["de"]
    assert "dass" not in settings.language_words["fr"]
    assert "une" not in settings.language_words["fr"]


def test_language_of_needs_lead():
    # Zwei Treffer, aber nur einer Vorsprung: keine Sprache
    assert language_of("Der Fonds de roulement", SETTINGS) is None  # de 1, fr 1
    assert language_of("Die Lage und les", SETTINGS) is None  # de 2, fr 1
    assert language_of("Die Lage und die Kosten", SETTINGS) == "de"  # de 3
    # Wörter mehrerer Sprachen allein ergeben keine Sprache
    assert language_of("des la le il non alle per", SETTINGS) is None
    assert language_of("", SETTINGS) is None


def test_several_sentences():
    months = set().union(*SETTINGS.month_numbers.values())
    assert several_sentences("Der Bund zahlt. Die Kantone auch.", months)
    assert not several_sentences("Laut Art. 5 Abs. 2 zahlt der Bund z. B. mehr.", months)
    assert not several_sentences("Am 5. Juni 2026 verabschiedet.", months)
    assert not several_sentences("Am 15. Juni 2026 verabschiedet.", months)
    assert not several_sentences("Es kostet 2,5 Mio. Franken.", months)
    # Monatsnamen kommen aus numbers.months (config/texts.yaml), nicht aus dem Code
    assert several_sentences("Am 15. Juni 2026 verabschiedet.")


def test_readability_scores():
    easy = readability("Der Bund zahlt Geld. Die Gemeinden bekommen es.", "de", 2)
    hard = readability(
        "Die Eidgenossenschaft beabsichtigt die Implementierung umfassender "
        "Rahmenbedingungen zur Gewährleistung interkantonaler Finanzausgleichsmechanismen.",
        "de",
        1,
    )
    assert easy > 60 > hard
    assert readability("Il Comune riceve soldi. Lo Stato paga.", "it", 2) > 60
    assert readability("La commune reçoit de l'argent.", "fr", 1) > 60


def test_units_must_match_quotes():
    """Supervision T1: «2,5 Milliarden» im Zitat, «2,5 Millionen» im Text."""
    r = record()
    r["facts"][0]["quote"] = "Kosten von 2,5 Milliarden Franken ab 2027"
    texts = {
        "de": "Es kostet 2,5 Millionen.",
        "fr": "Cela coûte 2,5 millions.",
        "it": "Costa 2,5 milioni.",
    }
    for lang, text in texts.items():
        r["texts"][lang]["summary"][1]["text"] = text
    found = checks_of(r)
    assert {("unit_not_in_quotes", lang, "summary") for lang in texts} <= found
    for lang, text in {"de": "2,5 Mrd.", "fr": "2,5 milliards", "it": "2,5 miliardi"}.items():
        r["texts"][lang]["summary"][1]["text"] = f"Es kostet {text}."
    assert not any(x[0] == "unit_not_in_quotes" for x in checks_of(r))


def test_units_differ_between_languages():
    r = record()
    r["facts"][0]["quote"] = "2,5 Millionen und 2,5 Milliarden"
    r["texts"]["de"]["summary"][1]["text"] = "Es kostet 2,5 Millionen."
    r["texts"]["fr"]["summary"][1]["text"] = "Cela coûte 2,5 milliards."
    r["texts"]["it"]["summary"][1]["text"] = "Costa 2,5 milioni."
    found = checks_of(r)
    assert ("numbers_differ_between_languages", "fr", "summary") in found
    assert ("numbers_differ_between_languages", "it", "summary") not in found


def test_unit_pairs():
    units = SETTINGS.units
    assert unit_pairs("15 % und 1,2 Mio. sowie 3 Mrd.", units) == {
        "15 percent",
        "1.2 million",
        "3 billion",
    }
    assert unit_pairs("2,5 Millionär", units) == set()
    # Supervision T8: Schweizer Abkürzung und Prozentpunkte
    assert unit_pairs("1,2 Mia. Franken", units) == {"1.2 billion"}
    assert unit_pairs("2 Prozentpunkte", units) == {"2 percentage_point"}
    assert unit_pairs("2 points de pourcentage", units) == {"2 percentage_point"}
    assert unit_pairs("2 punti percentuali", units) == {"2 percentage_point"}
    assert unit_pairs("2 Prozent", units) == {"2 percent"}


def test_loaded_terms_balanced_and_checked():
    """Supervision T2: Kampfbegriffe pro Sprache gleich oft links und rechts."""
    for lang in SETTINGS.languages:
        sides = Counter(t["side"] for t in SETTINGS.loaded_terms(lang))
        assert set(sides) == {"left", "right"} and sides["left"] == sides["right"], lang
        assert all(t.get("instead") for t in SETTINGS.loaded_terms(lang)), lang
    r = record()
    r["texts"]["de"]["summary"][0]["text"] = "Ein Kahlschlag bei der Bildung."
    r["texts"]["fr"]["summary"][0]["text"] = "Contre les juges étrangers."
    found = checks_of(r)
    assert ("loaded_term", "de", "summary") in found
    assert ("loaded_term", "fr", "summary") in found


def test_official_phrases_are_allowed():
    """Supervision T3: «loi fédérale déclarée urgente» ist die amtliche Bezeichnung."""
    r = record()
    r["texts"]["fr"]["summary"][0]["text"] = "Une loi fédérale déclarée urgente."
    r["texts"]["it"]["summary"][0]["text"] = "Una legge federale dichiarata urgente."
    found = checks_of(r)
    assert ("banned_term", "fr", "summary") not in found
    assert ("banned_term", "it", "summary") not in found
    r["texts"]["fr"]["summary"][0]["text"] = "Une modification urgente."
    # Seit 0.20.3 (K42, M3): in fr nur ein Hinweis, solange der deutsche Satz keinen Treffer hat
    assert ("banned_term", "fr", "summary") not in checks_of(r)
    assert ("caution_term", "fr", "summary") in checks_of(r)
    r["texts"]["de"]["summary"][0]["text"] = "Eine dringende Änderung."
    assert {("banned_term", "de", "summary"), ("banned_term", "fr", "summary")} <= checks_of(r)


def test_percentage_points_are_not_percent():
    r = record()
    r["facts"][0]["quote"] = "Der Satz steigt um 2 Prozentpunkte ab 2027"
    r["texts"]["de"]["summary"][1]["text"] = "Der Satz steigt um 2 Prozent."
    assert ("unit_not_in_quotes", "de", "summary") in checks_of(r)
    r["texts"]["de"]["summary"][1]["text"] = "Der Satz steigt um 2 Prozentpunkte."
    assert ("unit_not_in_quotes", "de", "summary") not in checks_of(r)


def test_kahlschlag_allowed_only_for_forest():
    """Supervision T8: Rechtsbegriff im Waldgesetz (Art. 22 WaG)."""
    r = record()
    r["texts"]["de"]["summary"][0]["text"] = "Kahlschläge im Wald bleiben verboten."
    assert ("loaded_term", "de", "summary") not in checks_of(r)
    r["texts"]["de"]["summary"][0]["text"] = "Das Waldgesetz verbietet den Kahlschlag."
    assert ("loaded_term", "de", "summary") not in checks_of(r)
    r["texts"]["de"]["summary"][0]["text"] = "Ein Kahlschlag bei der Bildung."
    assert ("loaded_term", "de", "summary") in checks_of(r)


def _details(r, check):
    return " ".join(x["detail"] for x in rule_findings(r, SETTINGS) if x["check"] == check)


def test_allowed_phrase_keeps_context_checked():
    """Supervision T9: nur «Kahlschlag» fällt weg, nicht der Satzteil ab «Wald»."""
    r = record()
    r["texts"]["de"]["summary"][0]["text"] = (
        "Der Wald ist laut Motion dringend zu schützen, ein Kahlschlag sei ein Skandal."
    )
    banned = _details(r, "banned_term").lower()
    assert "dringend" in banned
    assert "skandal" in banned
    assert ("loaded_term", "de", "summary") not in checks_of(r)
    r["texts"]["de"]["summary"][0]["text"] = (
        "Im Wald bleiben Kahlschläge verboten, Kahlschläge sind nur mit Bewilligung möglich."
    )
    assert ("loaded_term", "de", "summary") not in checks_of(r)


def test_federal_council_position_required_for_motions():
    """Supervision T4: Bei Antrag des Bundesrats nennt summary ihn in jeder Sprache."""
    r = record(source={"fields": ["title", "submittedText", "responseProposal"]})
    found = checks_of(r)
    assert {
        ("federal_council_position_missing", lang, "summary") for lang in "de fr it".split()
    } <= found
    r["facts"].append(
        {
            "id": "f2",
            "field": "responseProposal",
            "lang": "de",
            "statement": "Der Bundesrat beantragt die Ablehnung.",
            "quote": "Ablehnung",
        }
    )
    for lang in ("de", "fr", "it"):
        r["texts"][lang]["summary"][0]["facts"] = ["f2"]
    r["checks"]["ai"]["textsHash"] = texts_hash(r)
    assert not any(x[0] == "federal_council_position_missing" for x in checks_of(r))


def test_missing_or_outdated_ai_check_is_fail():
    """Supervision T5: ohne aktuelle KI-Prüfung nie «ok»."""
    r = record()
    r["checks"]["ai"] = None
    assert ("ai_check_missing", None, None) in checks_of(r)
    r = record()
    r["texts"]["de"]["teaser"][0]["text"] = "Geändert von Hand."
    found = rule_findings(r, SETTINGS)
    assert any(x["check"] == "ai_check_outdated" and x["level"] == "fail" for x in found)


def test_status_and_kept_source_findings():
    r = record()
    r["checks"]["rules"] = [
        {"check": "quote_not_found", "level": "fail", "detail": "alt"},
        {"check": "too_long", "level": "fail", "detail": "alt"},
    ]
    apply_rule_checks(r, SETTINGS)  # ohne Rohdaten: Zitatbefund bleibt, too_long fällt weg
    assert [x["check"] for x in r["checks"]["rules"]] == ["quote_not_found"]
    assert r["checks"]["status"] == "fail"
    r2 = copy.deepcopy(r)
    r2["checks"]["rules"] = []
    assert status(r2, SETTINGS) == "ok"


def test_numbers_differ_between_languages_is_fail_and_counts_year_ranges():
    """Seit 0.14.0 fail: In fr und it sperrt keine KI-Prüfung mehr."""
    assert SETTINGS.level("numbers_differ_between_languages") == "fail"
    assert year_intervals("2028 sowie 2029-2031") == {"2028\u20132031"}
    assert year_intervals("de 2027 à 2029") == year_intervals("2027–2029")
    assert year_intervals("dal 2027 al 2029") == {"2027\u20132029"}
    assert year_intervals("zwischen 2027 und 2029") == year_intervals("2027 bis 2029")
    # Ein Jahr innerhalb einer Spanne bleibt stehen: ein falsches Jahr fällt auf
    assert year_intervals("Ab 2030, Etappe 2028–2031") != year_intervals("Dès 2029, 2028–2031")
    assert year_intervals("bis 2040 und 2050") == {"2040", "2050"}
    assert year_intervals("2031-2028") == {"2028", "2031"}
    assert year_intervals("Geschäft 24.4219 vom 1. Januar 2026") == {"2026"}
    r = record()
    r["facts"][0]["quote"] = "Voranschlag 2028 und Finanzplan 2029-2031"
    r["texts"]["de"]["summary"][1]["text"] = "Im Voranschlag 2028 und im Finanzplan 2029-2031."
    r["texts"]["fr"]["summary"][1]["text"] = "Pour la période de 2028 à 2031."
    r["texts"]["it"]["summary"][1]["text"] = "Fino al 2031."
    found = {
        x["lang"]: x
        for x in rule_findings(r, SETTINGS)
        if x["check"] == "numbers_differ_between_languages"
    }
    assert "fr" not in found
    assert found["it"]["level"] == "fail"
    assert found["it"]["detail"] == "nur de: ['2028–2031'], nur it: ['2031']"


def test_old_translation_findings_become_notes_only_for_current_checker():
    """Befunde in fr und it aus früheren Läufen: Hinweis, wenn das heutige Prüfmodell
    geprüft hat; sonst sperren sie bis zur neuen Prüfung (P8)."""
    finding = {
        "check": "ai_contradiction",
        "lang": "fr",
        "text": "summary",
        "sentence": 2,
        "detail": "x",
    }
    german = finding | {"lang": "de"}
    for key, notes, kept in (
        (SETTINGS.default("checker"), 1, ["de"]),
        ("mistral-small-4", 0, ["fr", "de"]),
    ):
        r = record()
        r["checks"]["ai"]["model"] = {"key": key}
        r["checks"]["ai"]["findings"] = [dict(finding), dict(german)]
        apply_rule_checks(r, SETTINGS)
        ai = r["checks"]["ai"]
        assert len(ai.get("notes") or []) == notes, key
        assert [x["lang"] for x in ai["findings"]] == kept
        assert r["checks"]["status"] == "fail"  # der Befund in de sperrt
    r = record()
    r["checks"]["ai"]["model"] = {"key": SETTINGS.default("checker")}
    r["checks"]["ai"]["findings"] = [dict(finding)]
    apply_rule_checks(r, SETTINGS)
    assert r["checks"]["ai"]["findings"] == [] and r["checks"]["status"] != "fail"


def test_html_to_text_and_normalize():
    html = "<h2><strong>Titel</strong></h2><p>Ein&nbsp;Satz «zitiert».</p><p>Zwei</p>"
    assert html_to_text(html) == "Titel\nEin Satz «zitiert».\nZwei"
    assert html_to_text("<script>alert(1)</script><p>ok</p>") == "ok"
    # Öffnende Blocktags trennen wie in checks/texts.py: kein «finanziert:Überwachung»
    nested = "finanziert:<ol><li>Überwachung</li><li>Strafrecht</li></ol>danach<p>neu"
    assert html_to_text(nested) == "finanziert:\nÜberwachung\nStrafrecht\ndanach\nneu"
    assert html_to_text("<pre>a</pre><b>b</b>") == "ab"
    assert normalize("l’assurance «x»  –  y") == normalize('l\'assurance "x" - y')


def test_claims_from_statement_of_reasons_need_attribution():
    """Supervision AG4: Begründung der Urheber in jeder Fassung und Sprache zuschreiben."""
    r = record()
    r["facts"].append(
        {"id": "f2", "field": "statementOfReasons", "lang": "de", "statement": "s", "quote": "q"}
    )
    r["texts"]["de"]["summaryEasy"][1] = sentence("Das ist teuer.", "f2")
    r["texts"]["fr"]["summaryEasy"][1] = sentence("Selon le texte, c'est cher.", "f2")
    r["texts"]["it"]["summaryEasy"][1] = sentence("L'autorità dice che è caro.", "f2")
    found = {
        (x["lang"], x["text"])
        for x in rule_findings(r, SETTINGS)
        if x["check"] == "missing_attribution"
    }
    # «autorità» ist keine Zuschreibung, nur der Wortanfang aus der Liste zählt
    assert found == {("de", "summaryEasy"), ("it", "summaryEasy")}
    r["texts"]["de"]["summaryEasy"][1] = sentence("Laut Begründung ist das teuer.", "f2")
    assert ("missing_attribution", "de", "summaryEasy") not in checks_of(r)
