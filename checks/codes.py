"""Register der Befund-Kennungen: erlaubte Schweregrade und Bedeutung, an einem Ort.

Neue Kennung: hier eintragen, sonst scheitert tests/test_checks_codes.py. Der Test vergleicht das
Register mit dem Prüfcode (jede gemeldete Kennung steht hier mit genau ihren Schweregraden,
keine ist unbenutzt), und tests/conftest.py meldet jeden nicht registrierten Befund, den ein Test
selbst erzeugt.

Zur Laufzeit wird das Register nicht durchgesetzt: Eine vergessene Beschreibung macht keine Zahl
falsch und darf keine Veröffentlichung sperren. Der Befund erscheint unverändert im Prüfbericht
und sperrt nach seinem Schweregrad.

<Kennung>_more ist die Sammelzeile «weitere Abweichungen» zu <Kennung>, mit demselben
Schweregrad. Sie wird nicht eigens eingetragen.

Lesen: uv run python -m checks codes [Anfang der Kennung …]
"""

from __future__ import annotations

from typing import NamedTuple

MORE = "_more"


class Code(NamedTuple):
    severities: tuple[str, ...]
    meaning: str


def _error(meaning: str) -> Code:
    return Code(("error",), meaning)


def _warning(meaning: str) -> Code:
    return Code(("warning",), meaning)


def _info(meaning: str) -> Code:
    return Code(("info",), meaning)


def _several(*severities: str, meaning: str) -> Code:
    return Code(severities, meaning)


CODES: dict[str, Code] = {
    # Lauf, Dateien und Regelstand
    "no_reports": _error("Unter --export liegt keine Bilanz."),
    "file_unreadable": _error(
        "Datei nicht lesbar, nicht geprüft (Pfad; Grund als Ist, nie der Inhalt)."
    ),
    "snapshot_unreadable": _error(
        "Rohdaten-Snapshot nicht prüfbar, übersprungen (Anzahl unlesbarer Dateien als Ist)."
    ),
    "snapshot_missing": _error("Rohdaten-Snapshot einer Session nicht gefunden."),
    "basis_snapshot_unknown": _error(
        "Snapshot einer Session der Achsengrundlage unbekannt, Achse nicht nachrechenbar."
    ),
    "checks_skipped": _several(
        "error",
        "info",
        meaning="Datei übersprungen, mit dem ersten sperrenden Befund und der Liste, was nicht "
        "lief. Hinweis, wenn der Grund schon als Fehler gemeldet ist, sonst Fehler.",
    ),
    "check_aborted": _error(
        "Prüfung an einer unerwarteten Struktur abgebrochen, mit Prüfcode und Zeile."
    ),
    "latest_session_only": _info(
        "Schneller Modus (--latest-session): was geprüft und was übersprungen wurde."
    ),
    "missing_field": _several(
        "error",
        "info",
        meaning="Feld fehlt im Export, obwohl er mit dem aktuellen Regelstand gerechnet ist. "
        "Hinweis nur beim Stand heute (stand, standAsOf) aus einem älteren Regelstand.",
    ),
    "not_in_export": _info("Feld fehlt in einem Export mit älterem Regelstand, nicht geprüft."),
    "not_recomputed": _info("Feld im Export, das die Nachrechnung nicht kennt."),
    "rules_version": _several(
        "error",
        "warning",
        meaning="Export rechnet mit anderem Regelstand als rules.yaml. Warnung nur mit "
        "--allow-old-rules.",
    ),
    "rules_version_inner": _error("Regelversion im Export doppelt und verschieden."),
    "rules_version_old": _warning(
        "Export rechnet mit älterem Regelstand als rules.yaml (mit --rules-from-export, oder "
        "Bericht einer früheren Legislatur, die ihre Regeln behält)."
    ),
    "source_name": _error("Name der Quelle fehlt."),
    "downloaded_at": _error("Downloadzeitpunkt der Quelle fehlt oder ist ungültig."),
    "snapshot": _error("Angabe des Snapshots in der Quelle fehlt."),
    # Schema des Exports
    "schema_missing_key": _several("error", "info", meaning="Pflichtfeld des Schemas fehlt."),
    "schema_unknown_key": _several(
        "error",
        "info",
        meaning="Schlüssel steht nicht im Schema: neues Feld zuerst dort eintragen.",
    ),
    "schema_type": _several(
        "error", "info", meaning="Typ weicht vom Schema ab, z. B. Zahl als Text."
    ),
    "schema_variant": _several(
        "error",
        "info",
        meaning="Wert des Unterscheidungsfelds steht nicht im Schema (Art eines Stapels, Typ oder "
        "Ausschnitt einer Karte der Stories); das Objekt wird dann nicht weiter geprüft.",
    ),
    "schema_person_key": _error(
        "Schlüssel mit Personenbezug (personKeys.patterns), an jeder Stelle des Exports."
    ),
    # Rohdaten
    "duplicate_vote": _error("Abstimmung doppelt in der Liste der Rohdaten."),
    "duplicate_member": _error("Ratsmitglied doppelt in den Einzelstimmen einer Abstimmung."),
    "vote_outside_session": _error("Abstimmung liegt ausserhalb der Session."),
    "vote_in_two_sessions": _error("Abstimmung in zwei Sessionen."),
    "no_ballots": _error("Abstimmung ohne Einzelstimmen."),
    "foreign_ballot": _error("Einzelstimme gehört zu einer anderen Abstimmung."),
    "unknown_token": _error("Unbekannter Stimmcode."),
    "tally_mismatch": _error("Einzelstimmen pro Stimmcode ungleich der amtlichen Zählung."),
    "too_many_ballots": _error("Mehr Einzelstimmen als Sitze."),
    "vacancy": _info("Weniger Einzelstimmen als Sitze (Vakanz)."),
    "session_status": _error("Status der Session weicht vom Abruf der Rohdaten ab."),
    # Zuständige Kommission
    "committee_missing": _warning(
        "Rohdaten nennen eine federführende Kommission, der Export keine."
    ),
    "committee_ambiguous": _warning(
        "Älterer Export mit nur committee: mehrere federführende Kommissionen im selben Rat."
    ),
    "committee_not_in_raw": _error("Kommission steht nicht in den Rohdaten."),
    "committee_not_lead": _error(
        "Kommission ist nicht federführend (Mitbericht, beendet oder anderer Rat)."
    ),
    "committee_languages_differ": _error("Die Sprachen nennen verschiedene Kommissionen."),
    "committee_not_first": _error("committee ist nicht die erste aus committees."),
    "committees_order": _error("committees doppelt oder nicht nach organ.id sortiert."),
    "committees_incomplete": _error("Federführende Kommission der Rohdaten fehlt im Export."),
    # Entwürfe und Ratsbeschlüsse
    "drafts_mismatch": _error(
        "Entwurf oder Beschluss weicht von den Rohdaten ab, fehlt, ist zu viel, Feld ausserhalb "
        "der Methode oder Schlüssel in anderer Reihenfolge."
    ),
    "drafts_raw_missing": _warning("Geschäft ohne deutsche Rohdatei im Snapshot."),
    # Nachrechnung der Bilanz
    "mismatch": _error("Wert der Bilanz weicht von der zweiten Nachrechnung ab."),
    "center_ambiguous": _warning("Sitzgewichteter Median genau auf der Grenze zweier Fraktionen."),
    "example_vote_ambiguous": _warning(
        "Beispielabstimmung: mehrere Mehrheiten gleich häufig, die Regel legt keine Folge fest."
    ),
    "axis_undetermined": _error(
        "Achse nach der Methode nicht bestimmbar: Es dürfte keinen Bericht geben."
    ),
    "empty_session": _error(
        "Session ohne Abstimmungen des Rats steht in der Achsengrundlage (axisSessions)."
    ),
    "previous_not_recomputed": _several(
        "error",
        "warning",
        meaning="Berichte einer früheren Legislatur (fürs Band der Vorlegislatur im Ordner) ohne "
        "Rohdaten oder Legislaturbericht: nur Invarianten. Fehler mit --require-raw.",
    ),
    # Leere Ausschnitte
    "empty_scope": _error(
        "Ausschnitt ohne gezählte Abstimmung: Feld nicht 0, null oder leer wie in der Tabelle der "
        "Methode, oder Bericht, den es nicht geben dürfte."
    ),
    # Invarianten der Bilanz
    "totals_sum": _error("Gezählte und gefilterte ergeben nicht alle Abstimmungen."),
    "totals_votes": _error("Anzahl Abstimmungen stimmt nicht mit der Liste."),
    "totals_counted": _error("Anzahl gezählter Abstimmungen stimmt nicht mit der Liste."),
    "coalition_types_sum": _error("Lagerübergreifend und ein Lager ergeben nicht die gezählten."),
    "cross_count": _error("Anzahl lagerübergreifender passt nicht zu den Abstimmungen."),
    "min_votes": _error("Mindestzahl im Export weicht von rules.yaml ab."),
    "below_minimum": _error("Kennzeichnung unter der Mindestzahl passt nicht zur Anzahl."),
    "share_below_minimum": _error("Anteil angegeben, obwohl die Anzahl unter dem Minimum liegt."),
    "share_below_min_businesses": _error(
        "Anteil pro Geschäft angegeben, obwohl es zu wenige Geschäfte sind."
    ),
    "share_range": _error("Anteil ausserhalb von 0 bis 1."),
    "share_ratio": _error("Anteil ist nicht Anzahl durch Grundgesamtheit."),
    "by_type_sum": _error("Summe über byVoteType ist nicht totals.counted."),
    "by_type_votes": _error(
        "Anzahlen in byVoteType passen nicht zu den gezählten Abstimmungen dieses Typs."
    ),
    "vote_type_value": _error("Abstimmungstyp ist kein Typ der Regeln."),
    "excluded_group_size": _error("Fraktion ausgeschlossen, obwohl sie gross genug ist."),
    "excluded_group_listed": _error("Ausgeschlossene Fraktion trotzdem ausgewertet."),
    "no_group_listed": _error("Fraktionslose als Fraktion ausgewertet."),
    "seats_sum": _error("Mehr Fraktionssitze als Ratssitze."),
    "center": _error(
        "axis.centerGroup ist nicht die sitzgewichtete Median-Fraktion oder nicht auf der Seite "
        "center, oder axis.center nicht ihre Koordinate."
    ),
    "side": _error("Seite einer Fraktion passt nicht zur Achsenposition."),
    "axis_order": _error(
        "axisOrder passt nicht zur Achsenposition oder zur Folge der Liste, oder gleich liegende "
        "Fraktionen stehen nicht in der festen Folge."
    ),
    "bootstrap": _error(
        "centerBootstrap oder orderStability: falsche Schlüssel oder Folge, kein Anteil, Summe "
        "nicht 1."
    ),
    "axis_orientation": _error("Fraktion, die die Achse ausrichtet, liegt nicht rechts."),
    "cross_because": _error("Lagerübergreifend ohne Begründung oder umgekehrt."),
    "cross_sides": _error("Begründung für lagerübergreifend nennt nicht links und rechts."),
    "cross_side_group": _error("Fraktion der Begründung steht nicht auf der genannten Seite."),
    "narrow_outside": _error("Knappe Fraktion steht nicht auf der Siegerseite."),
    "narrow_split": _error("Fraktion als knapp markiert, hat aber keine Position."),
    "sitting_day": _error("Sitzungstag passt nicht zum Datum der Abstimmung."),
    "result_total": _error("Resultat mit mehr Stimmen als Sitzen."),
    "qualified_required": _error("Schwelle des qualifizierten Mehrs falsch."),
    "outcome": _error("Ergebnis der Abstimmung passt nicht zu den Stimmen."),
    "filter": _error("Filter (unentschieden, fast einstimmig) passt nicht zu den Stimmen."),
    "group_not_analyzed": _error("Stimmen einer nicht ausgewerteten Fraktion."),
    "in_majority": _error("inMajority passt nicht zur Position der Fraktion."),
    "groups_exceed_result": _error("Fraktionen haben zusammen mehr Stimmen als das Resultat."),
    "unity_sum": _error("Klassen der Geschlossenheit ergeben nicht die gezählten."),
    "combination_seats": _error("Sitze einer Kombination sind nicht die Summe der Fraktionen."),
    "example_vote_missing": _error("Beispielabstimmung nicht in der Liste."),
    "example_vote_filtered": _error("Beispielabstimmung ist nicht gezählt."),
    "council_seats": _error("Sitzzahl des Rats weicht von config/councils.yaml ab."),
    "council_majority_total": _error("Absolutes Mehr ist nicht mehr als die Hälfte der Sitze."),
    "council_majority": _error("Mehrheit aller Mitglieder weicht von den Regeln ab."),
    "final_too_early": _error("Als endgültig markiert, aber vor Sessionsende abgerufen."),
    "person_key": _error("Feld mit Personenbezug im Export."),
    "person_name": _several(
        "error",
        "warning",
        meaning="Voller Name eines Ratsmitglieds ausserhalb amtlicher Texte und KI-Texte (nur "
        "mit --raw, nie ein Textbefund). In checks texts Warnung für Satz oder Beleg.",
    ),
    "updates_checks": _error(
        "updates.checks: Minuten keine ganze Zahl > 0 oder Uhrzeit nicht «HH:MM»."
    ),
    "display_order_rule": _error("displayOrder weicht von rules.yaml ab."),
    "display_order_missing": _error("Ausgewertete Fraktion fehlt in displayOrder."),
    "display_order_sides": _warning(
        "Gerechnete Seiten laufen entlang der festen Folge nicht links, Zentrum, rechts."
    ),
    "scope_sum": _error("Legislatur ist nicht die Summe der Sessionen (auch majoritySide)."),
    "scope_sessions_missing": _warning(
        "Nicht alle Sessionen der Legislatur liegen vor, Summen nicht geprüft."
    ),
    # Zeitpunkt der letzten Abstimmung
    "last_vote_at_mismatch": _error("lastVoteAt weicht von der Nachrechnung ab."),
    "last_vote_at_position": _error("lastVoteAt steht nicht direkt nach sittingDays."),
    "last_vote_at_offset": _error(
        "start der letzten Abstimmung trägt selbst einen Offset (die Pipeline müsste abbrechen)."
    ),
    "last_vote_at_input": _error(
        "start oder id einer Abstimmung nicht lesbar, nicht nachrechenbar."
    ),
    # Seite der Mehrheit
    "majority_side_mismatch": _error("Angabe in majoritySide weicht von der Nachrechnung ab."),
    "majority_side_sum": _error(
        "Links, rechts und ausgeglichen ergeben nicht counted, oder counted ist nicht "
        "totals.counted."
    ),
    "majority_side_index": _error(
        "majoritySide im Index weicht vom Legislaturbericht ab, fehlt oder steht ohne ihn da."
    ),
    "majority_side_rule": _error(
        "majority_side in den Regeln anders, als die Methode es beschreibt: nicht nachrechenbar."
    ),
    # Muster und Massstab
    "patterns": _error("Muster, übrige Muster oder Abdeckung weichen von der Nachrechnung ab."),
    "pattern_per_business": _error("Muster pro Geschäft (perBusinessEqual) weichen ab."),
    "vote_pattern": _error("Muster einer einzelnen Abstimmung weicht ab."),
    "pattern_scale": _error("Band (Massstab) neben einer Kernzahl weicht ab."),
    "pattern_scale_unverified": _error(
        "Berichte der Vorlegislatur fehlen im Lauf, Band nicht nachrechenbar."
    ),
    "pattern_scale_previous_missing": _error(
        "Band aus der Vorlegislatur ist nach der Methode nötig, fehlt im Export."
    ),
    "pattern_field_unchecked": _warning(
        "Feld bei Muster und Massstab, das checks/patterns.py nicht nachrechnet."
    ),
    "headline": _error("Schlagzeile (headline) weicht von der Nachrechnung ab."),
    "headline_coverage": _error("Anteil der zwei genannten Muster weicht von den Rohdaten ab."),
    "headline_coverage_sum": _error(
        "Anteil der zwei genannten Muster passt nicht zu den Anzahlen der Muster im Export."
    ),
    "top_business": _error("Geschäft mit den meisten Abstimmungen weicht ab."),
    "per_session": _error("Verlauf pro Session (perSession) weicht ab."),
    # Themenfelder und amtliche Sachbereiche
    "official_topics_raw": _error("Amtliche Sachbereiche weichen von den Rohdaten ab."),
    "business_not_in_raw": _warning("Geschäft ohne Rohdaten im Snapshot des Berichts."),
    "topic_fields_version": _info(
        "Zuordnung einer anderen Version als config/topics.yaml, nur innere Prüfung."
    ),
    "topic_fields_missing": _error("Angaben zu Themenfeldern fehlen oder sind unvollständig."),
    "topic_fields_list": _error(
        "Themenfelder doppelt oder Felder und Reihenfolge anders als in config/topics.yaml."
    ),
    "topic_fields_label": _error("Bezeichnung eines Themenfelds fehlt oder weicht ab."),
    "topic_fields_unknown": _error("Themenfeld eines Geschäfts nicht in topicFields.fields."),
    "topic_fields_business": _error(
        "Themenfelder eines Geschäfts weichen von config/topics.yaml ab."
    ),
    "topic_field_stats": _error("Anzahlen pro Themenfeld weichen von der Nachrechnung ab."),
    "topic_field_stats_sum": _error("Innere Summen der Anzahlen pro Themenfeld falsch."),
    "topic_field_stats_order": _error("Themenfelder oder byBusiness in anderer Reihenfolge."),
    "topic_field_stats_business": _error(
        "Geschäft unter einem Feld gezählt, zu dem es nicht gehört."
    ),
    # Index und Kopfdateien
    "index_mismatch": _error("Angabe im Index weicht vom Bericht ab."),
    "index_not_checked": _info("Berichte im Index genannt, aber nicht mitgeprüft."),
    "index_patterns_missing": _warning("Bericht hat Muster, der Index nicht (älterer Index)."),
    "head_mismatch": _error("Kopfdatei weicht vom gleichnamigen Bericht ab."),
    "head_missing": _error("Bericht ohne Kopfdatei, obwohl der Export Kopfdateien hat."),
    "head_orphan": _error("Kopfdatei ohne gleichnamigen Bericht."),
    # Release-Tag
    "council_id": _error("Rat im Bericht passt nicht zu seiner Kennung."),
    "tag_format": _error("Release-Tag nicht im Format daten-<rat>-<bericht>-<snapshot>."),
    "tag_council": _error("Berichte gehören nicht zum Rat im Release-Tag."),
    "tag_report_missing": _error("Bericht aus dem Release-Tag fehlt in den Exporten."),
    "tag_snapshot": _error("Snapshot im Release-Tag passt nicht zum Bericht."),
    "tag_index": _error("Index gehört nicht zum Rat im Release-Tag."),
    "tag_bilanz": _error("bilanz.json ist nicht der Bericht aus dem Release-Tag."),
    # Dateien beider Räte
    "combined_input": _error(
        "Berichte erfüllen die Voraussetzungen von combine nicht (doppelt, Dateiname passt nicht "
        "zum Inhalt, Kopfangaben oder Version der Themenfelder verschieden, nicht lesbar)."
    ),
    "combined_rules": _several(
        "error",
        "warning",
        meaning="Verschiedene Regelversion oder verschiedener Inhalt der Regeln innerhalb einer "
        "Legislatur, Version doppelt und verschieden, oder Bericht ohne Legislatur. Warnung nur "
        "ohne Dateien beider Räte (vor combine).",
    ),
    "combined_missing": _error(
        "Abgeleitete Datei fehlt (Session, Legislatur, Schale, Stories, Stand)."
    ),
    "combined_orphan": _error(
        "Abgeleitete Datei ohne passenden Bericht, oder fremde Datei unter businesses/."
    ),
    "combined_absent": _info("Berichte beider Räte da, aber keine Dateien beider Räte."),
    "combined_not_checked": _info(
        "Datei beider Räte oder Suchindex einzeln angegeben, nur mit ihrem Ordner prüfbar."
    ),
    "session_both_mismatch": _error("Angabe in session-<id>.json weicht ab."),
    "session_both_finals": _error(
        "Paarung (Geschäft, Erlass) oder Reihenfolge der Schlussabstimmungen weicht ab."
    ),
    "legislature_both_mismatch": _error("Angabe in legislature-<n>.json weicht ab."),
    "legislature_both_sessions": _error(
        "Sessionen in legislature-<n>.json fehlen, sind zu viele oder nicht aufsteigend."
    ),
    "business_shard_assignment": _error(
        "Geschäft in falscher Schale, doppelt, fehlt, ohne Abstimmung oder nicht aufsteigend."
    ),
    "business_shard_mismatch": _error(
        "Angabe zu einem Geschäft oder Kopf der Schale weicht ab, auch status und drafts der "
        "jüngsten Fassung."
    ),
    "business_shard_stations": _error(
        "Stationen eines Geschäfts fehlen, sind zu viele oder in anderer Reihenfolge."
    ),
    # Stand heute
    "stand_mismatch": _error(
        "Stand, standAsOf oder Kopf der Datei weicht ab, Geschäft fehlt oder ist zu viel, Feld "
        "nicht in der Methode."
    ),
    "stand_order": _error(
        "Schlüssel in anderer Folge, stand und standAsOf nicht direkt nach business, oder "
        "Geschäfte nicht aufsteigend."
    ),
    "stand_format": _error("stand-<id>.json nicht im kompakten Format des Suchindex."),
    "stand_rules": _error(
        "Block stand der Regeln unvollständig, oder Schlüssel in mehr als einer Klasse oder "
        "zugleich unter procedural_keys oder entry_keys."
    ),
    "stand_contradiction": _info(
        "Geschäfte mit einem Entwurf, der nach den Beschlüssen offen, amtlich aber erledigt ist "
        "(kein Eintrag im Stand)."
    ),
    # Neuere Fassungen offener Geschäfte
    "open_input": _error(
        "id, kind, council oder legislature passt nicht zum Dateinamen (combine bricht ab)."
    ),
    "open_mismatch": _error(
        "Geschäft fehlt, ist zu viel oder nicht jünger als sein Bericht, Angabe weicht von den "
        "Rohdaten ab, oder source.downloadedAt falsch."
    ),
    "open_order": _error("Schlüssel in anderer Folge oder Geschäfte nicht aufsteigend."),
    "open_format": _warning(
        "Nicht mit Einrückung ein Leerzeichen geschrieben (ändert keine Angabe)."
    ),
    "open_snapshot": _error(
        "Mit Rohdaten: genannter Ordner fehlt, oder snapshot ist nicht der neuste (auch null, "
        "obwohl es einen gibt)."
    ),
    "open_unreadable": _info(
        "Geschäfte mit fehlender oder nicht lesbarer Rohdatei, im Export ohne neuere Fassung."
    ),
    "open_missing": _error("Legislaturbericht mit aktuellem Regelstand ohne Datei."),
    # Suchindex
    "search_missing": _error("Dateien beider Räte da, aber Suchindex einer Sprache fehlt."),
    "search_orphan": _error("Suchindex in einer anderen Sprache."),
    "search_mismatch": _error(
        "Angabe im Kopf oder in einer Zeile weicht ab, Feld oder Spalte nicht in der Methode."
    ),
    "search_rows": _error(
        "Geschäft fehlt, ohne Abstimmung, doppelt, Zeile ohne Zahl als ID oder Zeilen nicht nach "
        "businessId aufsteigend."
    ),
    "search_order": _error("Schlüssel in anderer Reihenfolge."),
    "search_format": _error(
        "Nicht kompakt geschrieben (Einrückung, Leerzeichen, \\u-Folgen, Zeilenumbruch am Ende)."
    ),
    "search_totals": _error("Summe von votes ungleich der Summe in der Schale."),
    # Session-Stories
    "stories_mismatch": _error(
        "Angabe im Kopf, in einem Rat, Stapel oder einer Karte weicht ab, oder Feld nicht in der "
        "Methode (auch initiativeDecree: falscher Wert, fehlt im Format ab 0.20.0 oder steht im "
        "Format bis 0.19.0)."
    ),
    "stories_cards": _error(
        "Auswahl oder Reihenfolge der Karten eines Stapels weicht ab (auch Hauptentscheide)."
    ),
    "stories_items": _error(
        "Auswahl oder Reihenfolge der Einträge einer Liste in einer Karte weicht ab (items von "
        "alsoDecided, finals und sessionDecisions, headlines), verglichen nach Rat, Geschäft und "
        "Entwurf."
    ),
    "stories_layout": _error(
        "Format der Datei (rules.maxWeekDecisions: mit Wochenstapeln ab Regeln 0.20.0, sonst "
        "bis 0.19.0) passt nicht zum Block stories der Regeln ihrer Legislatur."
    ),
    "stories_stacks": _error(
        "Stapel fehlen, sind zu viele oder in anderer Reihenfolge (Tage, Wochen, Session)."
    ),
    "stories_order": _error("Schlüssel in anderer Reihenfolge als in der Methode."),
    "stories_format": _error("Nicht im Format von session-<id>.json geschrieben."),
    "stories_forbidden": _error(
        "Bedeutungstext (meaningYes, meaningNo) oder Schlüssel mit Personenbezug."
    ),
    "stories_input": _error(
        "Datei da, obwohl combine abbrechen müsste (Tag einer Abstimmung nicht in sittingDays, "
        "Geschäft ohne Eintrag mit Nummer, unbekanntes Themenfeld, Block stories unvollständig, "
        "ohne max_week_decisions und ohne max_also, oder mit max_week_decisions ohne gültige "
        "Liste initiative_decree_patterns)."
    ),
    # Dringlichkeit in beiden Räten
    "urgency_other_council": _warning(
        "Geschäft mit erkannter Dringlichkeit (qualifiziertes Mehr) nur in einem Rat, im anderen "
        "Rat derselben Legislatur Abstimmungen, aber keine erkannte."
    ),
    # KI-Texte zu Geschäften
    "text_quote_not_found": _error("Zitat steht nicht im genannten amtlichen Text."),
    "text_quote_field": _error("Zitat nennt ein unbekanntes Quellfeld."),
    "text_quote_no_source": _error("Geschäft in dieser Sprache nicht in den Rohdaten."),
    "text_language_missing": _error("Textart fehlt in einer Sprache."),
    "text_empty": _error("Leerer Satz in einer Textart."),
    "text_source_url": _error("Quelle eines Texts zeigt auf ein anderes Geschäft."),
    "text_check_failed": _error("Text mit Prüfstatus fail im Export."),
    "text_ai_check_label": _error(
        "Ohne KI-Prüfung, aber nicht als ungeprüft (warn, ai_check_missing) markiert."
    ),
    "text_review_status": _error("Unbekannter Review-Status."),
    "text_review_incomplete": _error(
        "Als geprüft markiert, aber ohne Datum oder Sprachen, oder ungeprüft mit Sprachen."
    ),
    "text_review_languages": _error("Review nennt eine unbekannte Sprache."),
    "text_review_kinds": _error(
        "review.kinds weicht von der Datei ab (Freigabe, written, translator) oder hat, ohne "
        "Vergleich mit der Datei, eine falsche Form."
    ),
    "text_status": _error("checks.status im Export passt nicht zur Datei."),
    "text_withheld": _error(
        "Gesperrte Textart falsch (Teaser, mit Sätzen, ohne warn, ohne KI-Prüfung ohne Ausnahme), "
        "oder erschienene Textart nach Datei und Regel gesperrt, mit den Gründen."
    ),
    "text_file_mismatch": _error(
        "Sätze einer erschienenen Textart geben die Datei nicht wieder (nie mit Satztext)."
    ),
    "text_file_hash": _error("texts.fileHash nicht 12 Hex-Zeichen, klein."),
    "text_file_not_compared": _info(
        "texts.fileHash weicht von der Datei ab oder die Datei fehlt, nicht verglichen."
    ),
    "text_withheld_by_checks": _error(
        "Form von withheldByChecks oder textsWithheldByChecks falsch, zurückgehaltene Textart "
        "mit Sätzen, oder texts neben textsWithheldByChecks."
    ),
    "text_withheld_listed": _error(
        "Mit --withhold-texts: Textart der Liste hat in einem Bericht trotzdem Sätze."
    ),
    "text_withheld_unlisted": _error(
        "Mit --withhold-texts: Vermerk ohne Eintrag der Liste, mit anderen Codes, oder Geschäft "
        "ohne eindeutige ID."
    ),
    "text_withhold_list": _error(
        "Mit --withhold-texts: Liste nicht lesbar oder nicht in der Form der Doku."
    ),
    # Nur checks texts (Textdateien ohne Export)
    "text_file_unreadable": _error("Textdatei nicht lesbar oder ohne numerische id."),
    "person_name_fact": _warning(
        "Voller Name eines Ratsmitglieds in einem Fakt ohne Satz oder in rejectedFacts."
    ),
    "text_business_not_in_raw": _info("Geschäft in keinem Snapshot, Zitate nicht geprüft."),
    "text_names_unchecked": _info(
        "Keine Einzelstimmen unter --raw: Namen nicht gesucht, Zitate nicht ausgegeben."
    ),
    # Kurzbeschriebe zu Vorlagen
    "vorlagen_scope": _error("Feld in einem Legislatur- oder Sachbereichsbericht."),
    "vorlagen_file_mismatch": _error(
        "Export gibt die Datei nicht wieder, oder Feld da, obwohl nach der Datei nichts erscheint."
    ),
    "vorlagen_file_hash": _error("fileHash fehlt oder ist nicht 12 Zeichen 0-9a-f."),
    "vorlagen_file_not_compared": _info("Datei fehlt oder ist neuer als der Export."),
    "vorlagen_missing": _warning(
        "Datei mit erscheinenden Sätzen, Bericht ohne Feld (Datei neuer als der Export?)."
    ),
    "vorlagen_label": _error("Kennzeichnung als KI-Text fehlt oder ist falsch."),
    "vorlagen_review": _error("Review-Status oder Sprachen falsch."),
    "vorlagen_source": _error(
        "Nicht das späteste Downloaddatum, oder Rat und Tag einer Debatte einzeln oder ungültig."
    ),
    "vorlagen_form": _error(
        "Feld ohne Vorlage, Satz kein Objekt oder andere falsche Form im Export."
    ),
    "vorlagen_debate_day": _warning(
        "Tag einer Debatte in keiner Session, in der dieser Rat zum Geschäft abstimmte."
    ),
    "vorlagen_sentence": _error(
        "Satz leer, mit Leerraum am Rand oder mit anderem Status als ok oder warn."
    ),
    "vorlagen_name_mask": _error("Marke für einen Namen im Satz oder Zitat."),
    "vorlagen_numbers_differ": _error("Zahlen der Übersetzung anders als im deutschen Satz."),
    "vorlagen_typography": _warning("U+202F in fr fehlt oder steht falsch."),
    "vorlagen_vote": _error(
        "Abstimmung nicht im Bericht ihrer Session, anderes Geschäft, oder Rat, Session oder "
        "Nummer ungültig."
    ),
    "vorlagen_vote_raw": _error(
        "Mit Rohdaten: Abstimmung nicht eindeutig, andere vote.number oder anderes Geschäft."
    ),
    "vorlagen_vote_unchecked": _info(
        "Abstimmungen ohne Bericht und Snapshot ihrer Session im Lauf."
    ),
    "vorlagen_file_form": _several(
        "error",
        "warning",
        meaning="Form der Datei falsch: id ungleich Dateiname, Schlüssel oder Folge, "
        "review.status, status nicht die höchste gespeicherte Stufe, Abstimmung nicht mit genau "
        "vier Schlüsseln, Marke ohne Befund name_mask, erscheinender Satz mit Marke im Zitat "
        "oder anderen Zahlen als de. Warnung nur bei einem zurückgehaltenen Geschäft.",
    ),
    "vorlagen_withheld_by_checks": _error(
        "Vermerk vorlagenWithheldByChecks: keine nicht leere Liste von Codes, nicht alphabetisch "
        "oder doppelt, oder neben vorlagen."
    ),
    "vorlagen_withheld_listed": _error(
        "Mit --withhold-texts: Geschäft der Liste hat in einem Bericht trotzdem vorlagen."
    ),
    "vorlagen_withheld_unlisted": _error(
        "Mit --withhold-texts: Vermerk ohne Eintrag der Liste, mit anderen Codes, oder Geschäft "
        "ohne eindeutige ID."
    ),
    # Referenzfälle
    "case_unchecked": _warning(
        "Fall noch nicht von Hand gegen das amtliche Protokoll geprüft (checked_by fehlt)."
    ),
    "case_result": _error("Resultat im Fall weicht von den Rohdaten ab."),
    "case_group": _error("Stimmen einer Fraktion im Fall weichen von den Rohdaten ab."),
    "case_business_type": _error("Geschäftstyp im Fall weicht von den Rohdaten ab."),
    "case_draft_number": _error("Entwurfsnummer im Fall weicht von den Rohdaten ab."),
    "case_rule": _error("Regel ergibt für den Fall etwas anderes als erwartet."),
}


def problem(code: str, severity: str) -> str | None:
    """Was am Befund nicht zum Register passt, sonst None (für Tests, nicht zur Laufzeit)."""
    known = CODES.get(code.removesuffix(MORE))
    if known is None:
        return f"{code}: nicht in checks/codes.py"
    if severity not in known.severities:
        return f"{code}: {severity} nicht erlaubt ({', '.join(known.severities)})"
    return None


def listing(prefixes: list[str]) -> list[str]:
    """Eine Zeile pro Kennung, wahlweise nur mit einem dieser Anfänge."""
    return [
        f"{code} ({', '.join(c.severities)}): {c.meaning}"
        for code, c in CODES.items()
        if not prefixes or code.startswith(tuple(prefixes))
    ]
