# KI-Texte und Themenfelder

Stand: 12. Dezember 2026 (`config/texts.yaml` 0.12.0, Prompts 8, `config/glossary.yaml` 0.1.0). Etappe 1 (Wintersession 2026) mit Texten aus dem Chat; ab jetzt Texte über Infomaniak (Entscheid 11.12.2026). Befunde der Supervision (Prüfung 11, T1 bis T8), des ersten Laufs über Infomaniak (11.12.2026, Session 5216) und der Testläufe vom 12.12.2026 (Übersetzen statt neu schreiben, Begriffsliste, zweite Meinung; nach dem ersten Messlauf am Prüfsatz: Prüfung pro Sprache, Verwerfen nur mit Beleg, Tausendertrenner, Korrektur mit klarem Auftrag; nach der Messung der Prüfer: Kimi K2.6 mit enger Frage als KI-Prüfung, ohne zweite Meinung) eingearbeitet.

Der Monitor rechnet regelbasiert. Ein Sprachmodell schreibt nur kurze Texte zu den Geschäften. Es bestimmt keine Zahl, kein Thema und keine Einordnung. Massgebend bleibt immer der amtliche Text der Parlamentsdienste.

Anleitung für Läufe über Infomaniak und lokal: [texte-lokal.md](texte-lokal.md).

## Themenfelder

- Die 28 amtlichen Sachbereiche der Parlamentsdienste werden zu 12 Themenfeldern zusammengefasst. Die Zuordnung ist eine feste Tabelle in `config/topics.yaml` mit eigener Version.
- Kein Sprachmodell: Ein Themenfilter bestimmt, welche Abstimmungen in eine Kennzahl eingehen.
- Ein Geschäft gehört zu jedem Themenfeld seiner Sachbereiche. Geschäfte ohne Sachbereich stehen «ohne Themenfeld».
- Die Zuordnung gilt pro Geschäft, nicht pro Abstimmung. Beim Voranschlag stehen deshalb auch Detailabstimmungen zur Armee unter «Finanzen und Steuern».
- Die Themenfelder sind an die Bereiche des smartvote-Fragebogens angelehnt, verwenden aber eigene Begriffe und keine Inhalte von smartvote. Ein Abgleich mit smartvote (pro Fraktion) ist eine spätere Etappe und braucht die Zustimmung von Politools.

## Texte pro Geschäft

| Feld | Zweck | Ziel (Auftrag) | gesperrt über |
| --- | --- | --- | --- |
| `teaser` | «Worum es geht» | ein Satz, 120 Zeichen | 150 Zeichen |
| `summary` | Zusammenfassung | 2 bis 4 Sätze, 600 Zeichen | 750 Zeichen |
| `summaryEasy` | einfache Sprache (Niveau B1) | 600 Zeichen, Sätze bis 15 Wörter | 750 Zeichen, 18 Wörter |

Einfache Sprache (seit Prompts 6): gebräuchliche Wörter statt Fachwörter; eine Erklärung nur, wenn sie aus der Belegliste stammt, kein Vorwissen (die KI-Prüfung verlangt für jede Aussage einen Beleg).

Der Zielwert (`max_chars`, `max_words_per_sentence`) steht im Schreib- und Korrekturauftrag. Gesperrt wird erst über der Grenze (`limit_chars`, `limit_words_per_sentence`, Entscheid 12.12.2026). Dazwischen geht der Text online, mit dem Hinweis `over_target` bzw. `sentence_over_target`.

Sprachen: Deutsch, Französisch und Italienisch. Kein Rätoromanisch, weil das Parlament nicht in dieser Sprache liefert (Entscheid 7.12.2026). Alle Grenzen stehen in `config/texts.yaml`.

### Quellen

Nur Felder der Parlamentsdienste aus `/api/v1/businesses/{id}`, unverändert aus den Rohdaten:

- amtlicher Titel und Geschäftstyp
- Ausgangslage (`businessSummary.initialSituation`), meist die Medienmitteilung zur Botschaft
- bei Vorstössen der eingereichte Text, die Begründung und der Antrag des Bundesrats mit Stellungnahme

Bewusst nicht verwendet werden die SDA-Meldungen zu den Debatten (`businessSummary.proceedings`). Sie nennen Ratsmitglieder und beschreiben Entscheide des Parlaments. Was das Parlament entschieden hat, zeigt der Monitor aus den Abstimmungen, nicht aus einem KI-Text.

### Ablauf

Die Texte schreiben offene Modelle über die Schnittstelle von Infomaniak (Rechenzentren in der Schweiz), automatisch bei GitHub, dauerhaft und auch für neue Geschäfte (Entscheid 11.12.2026). Nach jedem Zeitplan-Lauf mit neuen Daten startet ein Lauf für die abgerufenen Sessionen; die Texte gehen nach den Prüfungen direkt nach `main` (Standard) oder als Pull Request und erscheinen mit dem nächsten Datenlauf (Betrieb: [betrieb.md](betrieb.md), KI-Texte). Standard ist das günstige Paar: Gemma 4 31B schreibt, Mistral Small 4 prüft (`defaults` in `config/texts.yaml`). Lokal auf dem Mac laufen dieselben Schritte mit LM Studio ([texte-lokal.md](texte-lokal.md)). Die 26 Texte der Wintersession 2026 schrieb im MVP Claude im Chat (historisch, [texte-chat.md](texte-chat.md)); Claude schreibt keine neuen Texte (DECISIONS K14).

1. **Belegliste:** Das Modell liest den deutschen amtlichen Text und notiert Fakten mit wörtlichem Zitat. Der Code prüft jedes Zitat gegen das Quellfeld. Fakten, deren Zitat nicht wörtlich vorkommt, fallen weg und bleiben zur Kontrolle unter `rejectedFacts` stehen. Verglichen wird nach Vereinheitlichung von Leerraum, Apostrophen, Anführungszeichen und Bindestrichen. Ein Zitat hat `facts.quote_min_chars` bis `facts.quote_max_chars` Zeichen; kürzer nur, wenn es nach der Vereinheitlichung das ganze Feld ist (z. B. `responseProposal` «Ablehnung», seit `config/texts.yaml` 0.7.0).
2. **Deutsche Texte:** Aus der geprüften Belegliste entstehen die drei Texte auf Deutsch, in einem Auftrag. Jeder Satz ist ein eigenes Objekt und nennt im Feld `facts` die Fakten, auf die er sich stützt. Belegmarken im Text bereinigt der Code nach einer festen Regel (unten, Belegmarken). Der Auftrag enthält die Begriffsliste des Geschäfts (unten).
3. **Regelprüfung der deutschen Fassung** (unten), bei Befunden der Stufe fail in der deutschen Fassung mit einer **Korrekturrunde** (unten, Korrektur).
4. **Übersetzung** (seit 0.10.0, unten): Die deutsche Fassung wird nach fr und it übersetzt, Satz für Satz. Danach laufen alle Regeln für alle Sprachen; Befunde fail in fr oder it lösen einmal eine neue Übersetzung nur der betroffenen Sätze aus.
5. **KI-Prüfung:** Ein Modell einer anderen Familie prüft jeden Satz, seit 0.12.0 Kimi K2.6 (`defaults.checker`) mit einer engen Frage pro Satz: Widerspricht der Satz seinen Belegen, oder behauptet er eine Tatsache, die dort nicht steht? Grund ist die Messung der Prüfer vom 12.12.2026 an 180 eingebauten Fehlern (`docs/texte-lokal.md`, Prüfer messen). Kimi fand mit dieser Frage 98 % der Fehler und meldete 5 % der übrigen Sätze. Mistral Small 4 mit der früheren, breiten Prüfung und zweiter Meinung fand 56 % der beurteilten Fehler (84 von 150, die übrigen 30 ohne Urteil) und meldete 28 %. Ein Auftrag pro Sprache. **Deutsch** (`config/prompts/check.md`): die amtlichen Angaben (Geschäft, amtlicher Titel, Geschäftstyp, Urheberschaft, zuständige Behörde) und jeder deutsche Satz mit einer ID (`de.summary.2`) und darunter den wörtlichen Zitaten seiner Fakten, ohne die ganze Quelle. Belegt ist ein Satz nur durch die Zitate seiner eigenen Fakten, denn genau diese zeigt die Website beim Satz. Die amtlichen Angaben belegen Aussagen darüber, um welche Art Geschäft es sich handelt und wer es vorlegt. **Französisch und Italienisch** (`config/prompts/check_translation.md`): die amtlichen Angaben in dieser Sprache, die Begriffsliste (Deutsch und diese Sprache) und jeder Satz mit ID und darunter dem deutschen Satz, den er übersetzt; der deutsche Satz gilt als richtig. Andere Wortwahl, Satzbau, amtliche Bezeichnungen und Abkürzungen sind kein Befund. Pro Satz genau ein Urteil: `ok`, `contradiction` (anderes als die Belege: Zahl, Datum, Akteur, Gegenteil einer Forderung, anderer Antrag, fehlende Verneinung) oder `new_fact` (Tatsache, die nicht in den Belegen steht), dazu die betroffenen Wörter `words`, wörtlich aus dem Satz, und kurz der Grund `reason`. Gespeichert als `ai_contradiction` und `ai_new_fact` (ältere Dateien: `ai_unsupported`, `ai_translation` usw.), `detail` als ««Wörter»: Grund». Wertungen, fehlende Zuschreibung und Namen prüft seit 0.12.0 nicht mehr die KI, sondern nur die Regeln (`banned_term`, `loaded_term`, `missing_attribution`, `person_name`). Steht eine unbekannte ID in der Antwort, ist sie ungültig. Fehlen Urteile oder nennt ein Befund in `words` Wörter, die nicht im Satz stehen (verglichen werden ganze Wörter in ihrer Reihenfolge, nach derselben Vereinheitlichung wie bei den Belegzitaten, ohne Gross-/Kleinschreibung und Satzzeichen), folgt genau eine Nachfrage (`ai_check.follow_up_rounds`) nur mit diesen Sätzen; das Urteil mit dem ungültigen Zitat wird verworfen, die übrigen Urteile beider Antworten werden zusammengeführt. `checks.ai.followUp` hält Anzahl Nachfragen, Sätze und verworfene Befunde (`unquoted`) fest. Nennt ein Befund auch in der letzten Runde Wörter, die nicht im Satz stehen, oder liefert die Nachfrage zu einem verworfenen Urteil keines mehr, bleibt der Befund stehen, mit «Zitat steht nicht im Satz.» vor der Erklärung (P8). Fehlen danach noch Urteile, werden die übrigen Sprachen nicht mehr geprüft, und das Geschäft gilt als nicht geprüft (keine `checks.ai`, Verbrauch aller Aufrufe im Kostendeckel). Die Befunde stehen unter `checks.ai.findings` (Sprache, Text, Nummer des Satzes), `checks.ai.sentences` nennt die Anzahl beurteilter Sätze. Jeder Befund sperrt den Text, der Schreiber korrigiert ihn einmal (unten, Korrektur). Eine zweite Meinung gibt es seit 0.12.0 nicht mehr (`ai_check.confirm: false`, unten). Gleiche Familie von Schreiber und Prüfer lässt der Code nicht zu. Die Texte aus dem Chat (MVP) haben keine KI-Prüfung (Entscheid 6.12.2026): `ai_check_missing` bleibt eine Warnung, bis dieser Bestand neu geschrieben ist (eigener Schritt), die Website kennzeichnet sie als «ohne zweite KI-Prüfung».
6. **Menschliche Prüfung:** mit `publish: pr` im Pull Request vor der Veröffentlichung, mit `direct` (Standard) danach; bis dahin erscheinen die Texte als nicht geprüft (`unreviewed`). Das Review liest alle Fassungen in allen drei Sprachen, auch die einfache Sprache: Dort gehen beim Kürzen am ehesten Einschränkungen («nur», «mindestens», «dürfte») und Zuschreibungen verloren.

Jede Datei hält fest: Modell, Server, Konfigurations- und Prompt-Version, Hash der Prompts, Datum, Quellfelder, Snapshot, Downloaddatum und einen Fingerabdruck der Quelle. Unter `generated.usage` (Schreiben) und `checks.ai.usage` (Prüfen) stehen Aufrufe, Tokens, Sekunden, bei kostenpflichtigen Modellen die geschätzten Kosten `chf` und die tatsächlich verwendete strukturierte Ausgabe `structuredOutput` (`json_schema`, `json_object` oder `none`, siehe unten) und bei Aufrufen ohne Tokens vom Server deren Anzahl `estimatedCalls` (Schätzung siehe unten). Bei lokalen Modellen kommt ein Fingerabdruck der Gewichte dazu (SHA-256 über die Modelldateien), bei bekannter Revision auch deren Commit-Hash. So bleibt nachvollziehbar, welche Gewichte einen Text geschrieben haben, auch bei einer Modelldatei einer Drittperson.

### Regelbasierte Prüfungen

| Prüfung | Stufe |
| --- | --- |
| Jeder Satz hat einen Beleg, und jeder Beleg existiert | fail |
| Keine Belegmarke im Text (`fact_marker`, siehe Belegmarken) | fail |
| Jedes Zitat steht wörtlich im Quellfeld | fail |
| Jede Zahl im Text steht in einem Zitat oder im amtlichen Titel (Tausendertrenner: Apostroph, Leerzeichen und jedes feste oder schmale Leerzeichen U+00A0, U+2000 bis U+200A, U+202F) | fail |
| Zahl samt Einheit (Millionen, Milliarden auch als «Mia.», Prozent, Prozentpunkte, in allen drei Sprachen) steht so in einem Zitat | fail |
| Vorstoss mit Antrag des Bundesrats: Die Zusammenfassung nennt ihn in jeder Sprache | fail |
| Länge über der Grenze, Anzahl Sätze, Wörter pro Satz in einfacher Sprache über der Grenze | fail |
| Länge oder Wörter pro Satz über dem Zielwert, unter der Grenze | warn |
| Keine wertenden Wörter und keine Kampfbegriffe aus der Liste | fail |
| Kein Nachname eines Ratsmitglieds (aus den Einzelstimmen der Rohdaten) | fail |
| Befund der KI-Prüfung (mit `ai_check.confirm`: von der zweiten Meinung bestätigt, ohne gültige zweite Meinung oder ohne zweite Meinung) | fail |
| KI-Prüfung ist älter als die Texte | fail |
| KI-Prüfung fehlt (vorerst, bis der Bestand aus dem Chat neu geschrieben ist) | warn |
| Die drei Sprachen nennen dieselben Zahlen (mit Einheit) und dieselben Fakten | warn |
| Begriff der Begriffsliste im deutschen Satz, in der fr- oder it-Fassung desselben Satzes weder amtlicher Name noch Abkürzung (`glossary_term`, unten) | warn |
| Lesbarkeit der einfachen Sprache (de Amstad, fr Kandel und Moles, it Gulpease) | warn |
| Wörter, die eine Wertung enthalten können (z. B. «notwendig») | warn |

`fail` heisst: Der Text erscheint nicht, bis ein Mensch ihn geprüft hat. `warn` ist ein Hinweis für das Review. Die Stufen stehen in `config/texts.yaml`.

### Übersetzung

Seit `config/texts.yaml` 0.10.0 (Prompts 6). Bis 0.9.0 entstanden fr und it je in einem eigenen Auftrag aus der deutschen Belegliste; die Fassungen wichen dann voneinander ab, Zuschreibungen fehlten öfter, und Begriffe waren falsch übersetzt (Testläufe 12.12.2026).

- **Ein Auftrag pro Zielsprache** (`config/prompts/translate.md`), nach der Korrekturrunde der deutschen Fassung. Er enthält die amtlichen Angaben in der Zielsprache (Titel, Geschäftstyp, Urheberschaft, zuständige Behörde), die Begriffsliste (Deutsch und Zielsprache), den amtlichen Text der Zielsprache (Quellfelder ohne Titel, gekürzt wie `source.max_chars_per_field`) und jeden deutschen Satz mit der ID der Zielsprache (`fr.summary.2`) und der Art des Texts. Stützt sich ein Satz auf einen Fakt aus `attribution.fields`, steht dabei «Zuschreibung erhalten» mit der Wendung aus `attribution.phrases` (z. B. «selon le développement»). Der Prompt nennt die Zielwerte der Längen, die Wendungen und Wörter der Zuschreibung der Zielsprache und die Begriffe aus `terms`.
- **Antwort:** pro ID genau ein Text (`{"sentences": [{"id", "text"}]}`). Der Code lehnt die Antwort ab, wenn eine ID fehlt, doppelt oder unbekannt ist oder ein Text leer ist (danach ein zweiter Versuch mit dem Fehler, wie bei jedem Auftrag). Anzahl Sätze pro Text und `facts` jedes Satzes übernimmt der Code aus dem deutschen Satz an derselben Stelle; das Modell liefert nur Texte. Belegmarken werden in Übersetzungen nicht bereinigt; eine Marke meldet `fact_marker`.
- **Danach** laufen alle Regeln für alle Sprachen. Befunde der Stufe fail in fr oder it geben Sätze frei wie bei der Korrektur (ein Befund zu einem Satz diesen Satz, einer zu einem ganzen Text alle seine Sätze; betrifft ein Befund dieser Sprache keinen Satz, gibt es für diese Sprache keine neue Übersetzung). Nicht berücksichtigt werden Regeln, die aus der deutschen Fassung kommen oder keinen Satz betreffen: `missing_text`, `sentence_count`, `sentence_without_fact`, `unknown_fact`, `federal_council_position_missing`, `quote_not_found`. Die freigegebenen Sätze werden einmal neu übersetzt, mit den Befunden zu jedem Satz (Regel und Angabe) als Hinweis im Auftrag; danach laufen die Regeln noch einmal. `generated.translation` hält `from` (de) und `languages` fest, bei einer neuen Übersetzung `correction` mit `before` (die Befunde vorher), `sentences` (neu übersetzte IDs), `changedSentences` (davon mit anderem Text) und bei einem Fehler `error`. Abschaltbar mit `correction.enabled`.
- **Fehler:** Liefert eine Übersetzung nach zwei Versuchen keine gültige Antwort, bekommt das Geschäft `error` (der nächste Lauf schreibt es neu). Scheitert die neue Übersetzung, bleibt die erste stehen (und gesperrt), mit `error` unter `generated.translation.correction`.
- Die Längen gelten pro Sprache wie bisher (Zielwert und Grenze). Der Verbrauch zählt zu `generated.usage` und zum Kostendeckel.

### Begriffsliste

Seit `config/texts.yaml` 0.10.0, mit eigener Datei `config/glossary.yaml` (eigene Version, ändert keine Kennzahl). Ohne Netz, ohne Sprachmodell, die Rohdaten bleiben unverändert.

- **Einträge aus den Rohdaten:** Jede Datei `businesses/<id>_<lang>.json` nennt pro Sprache amtliche Namen. Ein Eintrag entsteht aus diesen Feldern, mit Schlüssel und Name (Abkürzung, falls angegeben): `type` (key, name, abbreviation), `subType` (key, name), `response.proposal` (key, name), `authors.canton` (key, name, abbreviation), `authors.organ[]` und `drafts[].competentOrgans[].organ` (id, name, shortName als Abkürzung) und deren `council` (key, name, abbreviation, als Feld `organ.council`), `drafts[].competentAuthorities[].authority` und `drafts[].competentOffices[].office` (key, name, abbreviation). Leerraum wird zu einem Leerzeichen zusammengefasst; ohne Schlüssel oder Namen kein Eintrag; eine Abkürzung gleich dem Namen fällt weg; im selben Geschäft gilt das erste Vorkommen eines Schlüssels. Personen (z. B. `adminAuthor`) nie.
- **Über alle Geschäfte:** Ein Eintrag (Feld, Schlüssel) zählt, wenn er in de, fr und it desselben Geschäfts vorkommt. Gelesen werden alle Geschäfte der geladenen Snapshots, nicht nur die gewählten, pro Geschäft der neuste Abruf. Nennen Geschäfte denselben Schlüssel verschieden, gilt das Geschäft mit dem neusten Downloaddatum (Datei de), bei Gleichstand die höhere ID.
- **Eigene Einträge:** `config/glossary.yaml` unter `entries` für Begriffe, die in den Rohdaten nicht als eigenes Feld vorkommen (vorerst Bundesrat, Nationalrat, Ständerat), jeder mit Beleg aus den Rohdaten (`evidence`). Keine erfundenen Übersetzungen. Später Ergänzung aus TERMDAT der Bundeskanzlei und dem Parlamentswörterbuch (nur aus GitHub Actions erreichbar, eigener Schritt).
- **Pro Geschäft:** Ein Eintrag gehört zum Geschäft, wenn sein Schlüssel in den eigenen Rohdaten des Geschäfts vorkommt (deutsche Datei) oder sein deutscher Name oder seine deutsche Abkürzung in der deutschen Quelle steht (alle Quellfelder samt Titel). Vergleich: ganze Wörter nach der Vereinheitlichung der Zitate; Namen ohne Gross-/Kleinschreibung, auch ohne eine Klammer am Ende («Eidgenössisches Finanzdepartement (EFD)» auch als «Eidgenössisches Finanzdepartement»), im Deutschen auch mit der Endung s, es, n oder en; Abkürzungen genau, im Deutschen erst ab `match.min_abbreviation_chars` Zeichen (3, z. B. «SR» zählt nicht, weil es auch die Systematische Rechtssammlung ist). Reihenfolge: nach Feld (type, subType, response.proposal, authors.canton, authors.organ, drafts.competentOrgans.organ, organ.council, drafts.competentAuthorities.authority, drafts.competentOffices.office, config/glossary.yaml), dann nach deutschem Namen ohne Gross-/Kleinschreibung, dann nach Schlüssel. Pro deutschem Namen (ohne Gross-/Kleinschreibung) nur der erste Eintrag; ein Eintrag aus der Datei mit demselben Namen wie einer aus den Rohdaten fällt also weg.
- **Verwendung:** im Schreib-, Übersetzungs- und Korrekturauftrag, in der Prüfung von fr und it (seit 0.12.0 nicht mehr in der deutschen) und in der zweiten Meinung, eine Zeile pro Eintrag («- de: Bundesamt für Gesundheit (BAG) | fr: Office fédéral de la santé publique (OFSP)»). Gespeichert unter `generated.glossary` (Feld, Schlüssel, Herkunft `business` bzw. `version`, Begriffe pro Sprache) und `generated.glossaryVersion` (P8).
- **Abhängig vom geladenen Bestand:** Welche Einträge es gibt und welcher Name bei Abweichungen gilt, hängt davon ab, welche Snapshots geladen sind. Mit anderen Rohdaten kann dasselbe Geschäft eine andere Begriffsliste bekommen. Massgeblich für den Text ist die Liste beim Schreiben, gespeichert unter `generated.glossary`.
- **Prüfung `glossary_term` (warn):** Sie nimmt die Einträge aus `generated.glossary` des Texts, die Vergleichsregeln (`match.min_abbreviation_chars`) aber aus der aktuellen `config/glossary.yaml`. Ändert sich diese, können sich die Befunde ändern; `glossary_term` ist nur ein Hinweis und sperrt nie.
- **Regel `glossary_term`:** Für jeden Eintrag unter `generated.glossary`, jede Zielsprache und jeden Text mit gleich vielen Sätzen in de und der Zielsprache: Kommt der deutsche Begriff (Vergleich wie oben, Deutsch) im deutschen Satz Nummer n vor und nennt der Satz Nummer n der Zielsprache weder den amtlichen Namen noch die amtliche Abkürzung (Vergleich wie oben, Abkürzung in jeder Länge, ohne Endungen), ein Befund mit Sprache, Text, Satz und «‹de›: amtlich ‹Zielsprache›». Ohne `generated.glossary` (ältere Dateien) kein Befund.

### Zweite Meinung

Von `config/texts.yaml` 0.10.0 bis 0.11.1 (`ai_check.confirm`, Prompt `config/prompts/confirm.md`), seit 0.12.0 ausgeschaltet. In der Messung der Prüfer vom 12.12.2026 verwarf die zweite Meinung von Mistral 38 der 122 gefundenen eingebauten Fehler; Kimi meldet wenig und braucht sie nicht. Der Code bleibt und lässt sich mit `ai_check.confirm: true` wieder einschalten:

- Zu jedem Befund der KI-Prüfung (nach Nachfrage) ein eigener Aufruf desselben Prüfmodells, nur zu diesem Satz, in der Reihenfolge der Satz-IDs (de, fr, it; teaser, summary, summaryEasy; Nummer) und der Befunde im Urteil: amtliche Angaben und deutsche Quelle, bei einem Satz in fr oder it die amtlichen Angaben und der amtliche Text dieser Sprache, die Begriffsliste, der Satz mit den Zitaten seiner Fakten, bei fr oder it die deutsche Fassung desselben Satzes (gleicher Text, gleiche Nummer) und der Befund (Art und `detail`). Hat ein Satz mehrere Befunde, folgt pro Befund ein Aufruf.
- **Nicht gefragt (sperrt direkt, P8):** Befunde ohne Prüfgegenstand, nämlich ein Befund, der auch nach der Nachfrage in `words` Wörter nennt, die nicht im Satz stehen («Zitat steht nicht im Satz.» vor der Erklärung), und `ai_other` aus einem Urteil `problem` ohne Befund. Sie bleiben unter `checks.ai.findings` mit `confirmation` «nicht gestellt (Zitat steht nicht im Satz)» bzw. «nicht gestellt (Urteil «problem» ohne Angabe eines Befunds)» und zählen nicht zu `ai_check.max_confirm`.
- **Kostengrenze:** Höchstens `ai_check.max_confirm` Aufrufe (6) pro Geschäft und Prüfung (nach einer KI-Korrektur also noch einmal so viele für die zweite Prüfung). Gezählt werden gestellte Fragen, auch solche ohne gültige Antwort; ein zweiter Versuch derselben Frage zählt nicht extra. Jeder weitere Befund bleibt und sperrt, mit `confirmation` «nicht gestellt (ai_check.max_confirm erreicht)». Ohne Eintrag gibt es keine Grenze.
- **Prompt:** Im Zweifel bestätigt die zweite Meinung den Befund. Verwerfen darf sie ihn nur, wenn er nachweislich nicht zutrifft, und nur mit Beleg (seit 0.11.0, Messlauf 12.12.2026: Begründungen wiederholten oft den Befund und verwarfen ihn trotzdem): In `evidence` steht die Stelle, die die beanstandeten Wörter deckt, wörtlich kopiert aus der Grundlage, mindestens `ai_check.min_evidence_words` Wörter (3). Grundlage ist, was auch im Auftrag steht: die Zitate der Fakten des Satzes, die amtlichen Angaben (Deutsch, bei fr oder it auch diese Sprache), bei fr oder it der deutsche Satz, die Quellfelder (gekürzt wie `source.max_chars_per_field`) und die Begriffsliste; bei `ai_unsupported` («Beleg passt nicht») nur Zitate, amtliche Angaben und deutscher Satz, denn eine Stelle aus einem anderen Feld ist genau, was der Befund beanstandet. Nicht dazu gehören der beurteilte Satz und der Befund.
- **Antwort:** `{"confirmed": bool, "words": str, "evidence": str, "reason": str}`. Ungültig, wenn `reason` leer ist (nur Leerraum zählt als leer; ein Verwerfen braucht also immer eine Begründung), ein bestätigter Befund in `words` Wörter nennt, die nicht im Satz stehen (Vergleich wie bei `words` der KI-Prüfung), oder ein verworfener Befund in `evidence` keine Stelle nennt, die in der Grundlage steht (ganze Wörter in ihrer Reihenfolge wie bei `words`; Auslassungen «…», «...» oder «[…]» trennen Teile, jeder Teil muss vorkommen); dann ein zweiter Versuch mit dem Fehler.
- **Bestätigt:** Der Befund bleibt unter `checks.ai.findings`, mit `confirmation` ««Wörter»: Grund», und sperrt. **Nicht bestätigt:** Der Befund steht unter `checks.ai.dismissed` mit `reason` und `evidence` und sperrt nicht. **Ohne gültige Antwort:** Der Befund bleibt und sperrt, `confirmation` «zweite Meinung ohne gültige Antwort».
- `checks.ai.confirm` zählt `asked` (gestellte Fragen), `confirmed`, `dismissed` und `failed` (immer), dazu `notAsked` (ohne Prüfgegenstand) und `overLimit` (über `ai_check.max_confirm`), diese nur, wenn sie nicht null sind. Der Lauf meldet `overLimit` in seiner Ausgabe. Der Verbrauch zählt zu `checks.ai.usage`.

### Korrektur

Seit `config/texts.yaml` 0.8.0 (Prompts 4), seit 0.10.0 nur für die deutsche Fassung und dazu für Befunde der KI-Prüfung. Höchstens eine Regelkorrektur der deutschen Fassung, eine neue Übersetzung pro Zielsprache (oben, Übersetzung) und eine KI-Korrektur pro Geschäft; abschaltbar mit `correction.enabled`.

**Regelbefunde der deutschen Fassung:** Hat die deutsche Fassung nach den Regelprüfungen Befunde der Stufe fail (nur Regeln, nicht `ai_*`, nur Befunde mit Sprache de), bekommt das schreibende Modell vor der Übersetzung einen zweiten Auftrag (`config/prompts/correct.md`), höchstens einmal pro Geschäft (`correction.max_rounds`, der Code begrenzt auf 1):

- **Freigegebene Sätze:** Ein Befund zu einem Satz gibt diesen Satz frei, ein Befund zu einem ganzen Text (z. B. `too_long`, `sentence_count`, `federal_council_position_missing`) alle Sätze dieses Texts. Betrifft ein Befund keinen Satz (z. B. `quote_not_found`), gibt es keine Korrektur.
- **Auftrag:** amtliche Angaben, Belegliste, Begriffsliste, alle deutschen Sätze aller Fassungen mit ID und Fakten (damit die Fassungen übereinstimmen), die Befunde (Satz-ID oder Text, Regel, Angabe; bei Begriffen die neutrale Alternative; seit 0.11.0 bei `number_not_in_quotes`, `unit_not_in_quotes` und `missing_attribution` ein «Auftrag», was zu tun ist, z. B. die Zahl aus dem Satz nehmen) und die IDs der freigegebenen Sätze. Der Prompt nennt die Grenzen und die Wörter der Zuschreibung (de) aus `config/texts.yaml`.
- **Antwort:** pro freigegebenem Satz genau ein Eintrag mit den Sätzen, die an seine Stelle treten (einer, mehrere zum Teilen oder keiner zum Weglassen). Der Code lehnt die Antwort ab, wenn sie einen nicht freigegebenen Satz nennt, einen freigegebenen auslässt oder doppelt nennt, oder ein Satz keinen Text oder keinen Fakt hat oder einen Fakt, der nicht in der Belegliste steht. Seit 0.11.0 auch, wenn ein Satz mit eigenem Befund (nicht nur einem Befund zum ganzen Text) mit gleichem Text und gleichen Fakten zurückkommt (Belegmarken zählen nicht) oder eine Zahl ohne Beleg noch in seinen neuen Sätzen steht, die weder in einem Zitat noch im amtlichen Titel vorkommt (Messlauf 12.12.2026: die Korrektur gab Sätze mit «2023» unverändert zurück). Das gilt auch für die KI-Korrektur. Neue Sätze werden wie beim Schreiben von Belegmarken bereinigt, alle übrigen Sätze bleiben unverändert.
- **Danach** laufen die Regeln neu, dann folgt die Übersetzung. Was dann noch fail ist, bleibt gesperrt.
- **Gesperrte deutsche Fassung:** Hat die deutsche Fassung nach der Korrektur (auch nach einer gescheiterten) noch Befunde fail (nur Regeln, nicht `ai_*`, nur Befunde mit Sprache de), wird sie nicht übersetzt und nicht von der KI geprüft; der Text bleibt gesperrt (Kosten). `generated.translation` ist dann `{"from": "de", "languages": [], "skipped": "deutsche Fassung nach der Korrektur mit Befund fail: <Regeln>"}` (Regeln alphabetisch, ohne Wiederholung, durch Komma getrennt). Der Lauf meldet «nicht übersetzt» beim Schreiben und `untranslated` bei der KI-Prüfung; auch spätere Läufe, `check-ai` und `compare` prüfen diesen Text nicht. Neu geschrieben wird er wie jeder fehlerfreie Text erst mit neuer Quelle, neuer Prompt-Version oder `--force`. Gilt nur mit `correction.enabled`; ohne Korrektur wird immer übersetzt.
- **Nachvollziehbar (P8):** `generated.correction` mit `rounds` (Anzahl Aufträge), `before` (die Befunde fail der deutschen Fassung vor der Korrektur, wie unter `checks.rules`; Satznummern nach der alten Zählung, vor Teilen oder Weglassen) und `changedSentences` (freigegebene Sätze, deren Ersatz vom Original abweicht), bei einer ungültigen Antwort dazu `error`; der Text bleibt dann unverändert. Fällt der Server während der Korrektur aus (`EndpointError`), bricht der Lauf wie bei jedem solchen Fehler ab; der Text dieses Geschäfts wird dann nicht gespeichert und im nächsten Lauf neu geschrieben. Der Verbrauch zählt zu `generated.usage` und damit zum Kostendeckel, gescheiterte Versuche eingeschlossen. Gleich bei `run`, `generate` und `compare`.

**Befunde der KI-Prüfung** (`correction.ai_rounds`, der Code begrenzt auf 1): Hat die KI-Prüfung Befunde (mit `ai_check.confirm`: nach der zweiten Meinung), folgt bei `run` (pro Geschäft, nicht im Ablauf mit beiden Modellen in LM Studio) genau eine Korrektur. `check-ai` und `compare` korrigieren nicht, sie prüfen nur. Korrigiert und neu übersetzt wird nur ein Text mit `review.status` `unreviewed`; einen von Menschen geprüften (`reviewed`), abgelehnten (`rejected`) oder als `source_changed` markierten Text ändert kein Modell, er wird nur geprüft, und Befunde sperren wie sonst.

- **Deutsche Sätze mit Befund** gibt die Regel oben frei (jeder Befund nennt einen Satz). Der Schreiber erhält denselben Auftrag wie bei Regelbefunden, mit der Überschrift «Befunde der KI-Prüfung», unter jedem freigegebenen Satz den Zitaten seiner Fakten und bei jedem Befund den Wörtern und dem Grund (mit `ai_check.confirm` auch der zweiten Meinung); Regeln der Antwort wie oben (nichts Neues: nur Fakten der Belegliste).
- **Danach fr und it:** Jeder deutsche Satz, der neu ist oder sich geändert hat, wird in fr und it neu übersetzt (an seiner neuen Stelle); unveränderte deutsche Sätze behalten ihre Übersetzung. Hat ein Satz in fr oder it einen eigenen Befund und ist sein deutscher Satz unverändert, wird nur er neu übersetzt, mit dem Befund als Hinweis. Ein Auftrag pro Sprache.
- **Danach** laufen alle Regeln und die ganze KI-Prüfung noch einmal (nicht, wenn sich kein Text geändert hat; dann gilt die erste Prüfung). Was dann an Befunden bleibt, sperrt. Eine weitere Korrektur gibt es nicht, auch keine Regelkorrektur.
- **Nachvollziehbar (P8):** `generated.aiCorrection` mit `rounds` (1), `before` (die Befunde der ersten Prüfung), `previous` (Text vorher jedes freigegebenen deutschen Satzes und jedes wegen eines eigenen Befunds neu übersetzten Satzes, nach Satz-ID der alten Zählung), `changedSentences` (geänderte deutsche Sätze), `retranslated` (neu übersetzte IDs, neue Zählung) und bei einem Fehler `error`. `checks.ai` ist die zweite Prüfung mit `rounds` 2; `checks.ai.usage` umfasst beide Prüfungen. Der Verbrauch des Schreibers zählt zu `generated.usage`.
- **Fehler:** Scheitert der Korrektur- oder ein Übersetzungsauftrag oder liefert die zweite KI-Prüfung kein gültiges Ergebnis, gelten wieder die Texte und die erste Prüfung (sie sperrt), mit `error` (bei der Prüfung mit «zweite KI-Prüfung:» davor); der Verbrauch zählt.

### Belegmarken

Manche Modelle schreiben die IDs der Fakten zusätzlich in den Text («… erhalten [f2].») und fassen dabei mehrere Sätze in ein Satzobjekt. Eine Belegmarke ist eine eckige oder runde Klammer, die nur Fakt-IDs (`f` und Ziffern, getrennt durch Komma, Strichpunkt oder Schrägstrich) oder Namen der Quellfelder (`title` und die Schlüssel von `source.fields`) enthält, z. B. `[f1]`, `(f2, f3)`, `[responseProposal]`. Nach dem Schreiben gilt pro Satzobjekt:

1. Enthält es eine Marke mit einem Feldnamen oder mit einer ID, die nicht in seinem `facts` steht, bleibt es unverändert.
2. Sonst fallen alle Marken samt Leerraum davor weg. Zusätzlich wird es geteilt, wenn jeder Satz darin mit Marken endet (Marke direkt nach `.`, `!` oder `?`, oder direkt davor, gefolgt von Leerraum oder Textende), es dadurch mindestens zwei Teile gibt und die Marken aller Teile zusammen genau `facts` ergeben. Jeder Teil erhält die IDs seiner Marken, in der Reihenfolge des Auftretens, ohne Doppel. Sonst bleibt es ein Satzobjekt mit unverändertem `facts`. Eine solche Stelle ist nur dann ein Satzende, wenn danach Textende oder ein Satzanfang folgt (nach Leerraum und höchstens öffnenden Anführungszeichen ein Grossbuchstabe) und der Punkt nicht zu einer Abkürzung aus `markers.abbreviations` der Sprache gehört (ohne Gross-/Kleinschreibung, Leerzeichen in der Abkürzung optional; die Abkürzung beginnt am Textanfang oder nach Leerraum, Klammer, Schrägstrich oder Anführungszeichen). «5 Mio. [f1] Franken» und «z. B. [f1] die Kantone» enden also nicht.
3. Der Wortlaut bleibt sonst unverändert. Steht eine Marke vor dem Satzzeichen, bleibt der Leerraum direkt vor dem Satzzeichen erhalten («vrai [f1]», U+202F, «?» wird «vrai», U+202F, «?»); geschützter Leerraum (U+202F, U+00A0) direkt vor einer Marke, auf die ohne Leerraum `?`, `!`, `:` oder `;` folgt, bleibt ebenfalls. Die Anzahl entfernter Marken und geteilter Satzobjekte steht unter `generated.markers` (`removed`, `split`), nur wenn Marken entfernt wurden.

Die Regelprüfung meldet jede Marke, die danach noch im Text steht, als `fact_marker` (fail): Sie kann auf einen Belegfehler hinweisen, etwa einen Satz, der sich auf einen verworfenen Fakt stützt. Für die Prüfung von Zahlen, Einheiten, Wörtern pro Satz, Lesbarkeit und Sätzen pro Objekt gelten Marken als Leerraum, damit «f4» nicht als Zahl ohne Beleg zählt.

Sätze, die sich auf die Begründung der Urheber stützen (Feld `statementOfReasons`), brauchen in jeder Fassung und Sprache eine Zuschreibung wie «Laut Begründung» (`missing_attribution`, Liste in `config/texts.yaml`). Seit `config/texts.yaml` 0.6.0 ist das ein Fehler: Der Text erscheint nicht (K18, P8).

### Läufe über Infomaniak

- **Schnittstelle:** OpenAI-kompatibel, `POST https://api.infomaniak.com/2/ai/{product_id}/openai/v1/chat/completions` mit Bearer-Token. Schlüssel und Produkt-ID kommen aus der Umgebung (`INFOMANIAK_API_KEY`, `INFOMANIAK_PRODUCT_ID`), nie aus dem Repo. `max_tokens` höchstens 5000 (Doku), der Code lehnt höhere Werte in `config/texts.yaml` ab.
- **Strukturierte Ausgabe:** Ob die Schnittstelle `response_format` mit JSON-Schema annimmt, ist nicht dokumentiert. Lehnt sie es mit Status 400 ab, folgt ein Versuch mit `json_object`, dann einer ohne. Die erste angenommene Stufe gilt für den Rest des Laufs und steht in `structuredOutput`. Die Antwort wird in jedem Fall gegen das Schema geprüft.
- **Abgeschnittene Antworten:** Endet eine Antwort mit `finish_reason` «length» (bei `max_tokens` abgebrochen, meist eine Wiederholungsschleife) und ist kein gültiges JSON, schreibt der Lauf Grund, Anzahl Ausgabe-Tokens, Stufe der strukturierten Ausgabe und die letzten 160 Zeichen ins Log. Der zweite Versuch erhält die abgeschnittene Antwort nicht, sondern den ursprünglichen Auftrag mit einem Hinweis, und läuft eine Stufe lockerer (`json_schema` -> `json_object` -> `none`), nur für diesen Aufruf. `structuredOutput` nennt dann die lockerste verwendete Stufe. Scheitert auch er, steht im Fehler «Antwort bei max_tokens … abgeschnitten (finish_reason length …)». Ein vollständiges, gültiges JSON gilt auch mit «length». Andere ungültige Antworten gehen wie bisher mit der Fehlermeldung zurück an das Modell. Die Temperatur bleibt gleich: Eine tiefere macht Schleifen eher wahrscheinlicher.
- **Fehler:** Zugang, Guthaben oder Adresse falsch (401, 402, 403, 404) oder Server nicht erreichbar brechen den Lauf ab. Bei Last oder Ausfall (429, 5xx, Zeitlimit) folgen bis drei neue Versuche mit wachsender Pause. Eine ungültige Antwort oder eine abgelehnte Anfrage (übrige 4xx) betrifft nur das eine Geschäft: Es bekommt `error` und Status `fail`.
- **Fehlermeldungen:** In Dateien (`error`), in der Zusammenfassung und im Exit-Text stehen nur eigene Meldungen mit Statuscode, z. B. «infomaniak antwortet mit HTTP 404 (Adresse oder Modell nicht gefunden)» oder «infomaniak: Anfrage abgelehnt (HTTP 400)». Den Text des Servers (höchstens 300 Zeichen) schreibt der Lauf nur ins Log (stderr), Werte aus der Umgebung in `base_url` (die Produkt-ID) ersetzt durch `<INFOMANIAK_PRODUCT_ID>`. Andere technische Fehler erscheinen nur mit ihrer Art («… (Einzelheiten im Log des Laufs)»).
- **Kosten:** Preis pro Modell in CHF pro Million Tokens (`price_chf_per_mtok`, Eingabe und Ausgabe). Geschätzte Kosten = Eingabe-Tokens × Preis Eingabe + Ausgabe-Tokens × Preis Ausgabe, geteilt durch eine Million; die Tokens kommen aus der Antwort (`prompt_tokens`/`completion_tokens` oder `input_tokens`/`output_tokens`). Ein kostenpflichtiges Modell ohne Preis lässt sich nicht verwenden.
- **Gescheiterte Versuche zählen mit:** auch ungültige Antworten, abgelehnte Anfragen (übrige 4xx) und Fehler der Schnittstelle bei einem Geschäft, beim Schreiben und Korrigieren (in `generated.usage`) wie beim Prüfen samt Nachfrage (nur im Kostendeckel, weil keine Prüfung gespeichert wird). Nennt der Server bei einem kostenpflichtigen Modell zu einem Aufruf keine Tokens (beide 0 oder fehlend), gilt pro Aufruf eine konservative Schätzung: Eingabe-Tokens = Anzahl Zeichen aller Nachrichten der Anfrage (bei Claude mit Systemprompt), Ausgabe-Tokens = `max_tokens` des Modells. Solche Aufrufe stehen als `estimatedCalls` in `usage` und mit ihrer Anzahl in der Zusammenfassung. Nicht gezählt werden Ablehnungen der strukturierten Ausgabe mit 400 (der Server verarbeitet die Anfrage nicht, es folgt die nächste Stufe) und Fehler, die den Lauf abbrechen.
- **Kostendeckel:** `budget.max_chf_per_run` (10 CHF) mit Reserve für das nächste Geschäft. Vor jedem Geschäft rechnet der Lauf: Kosten bisher (Summe der geschätzten Kosten aller Modelle des Laufs) + Reserve. Reserve = Mittel der Kosten der bisherigen Geschäfte im Lauf (nur Geschäfte mit Kosten > 0; ein Geschäft umfasst bei `run` Schreiben und Prüfen), mindestens `budget.min_reserve_share` × Deckel (0.01, also 0.10 CHF); vor dem ersten Geschäft gilt der Mindestanteil. Ist die Summe gleich oder grösser als der Deckel, beginnt kein weiteres Geschäft, und der Lauf endet ohne Fehler. Ein angefangenes Geschäft wird fertig, auch wenn es teurer ist als die Reserve.
- **Nächster Lauf nach Deckel oder Abbruch:** Gespeichert ist, was fertig ist. Mit derselben Auswahl schreibt der nächste Lauf nur Geschäfte neu, die keinen fehlerfreien Text des schreibenden Modells zur aktuellen Quelle (`source.hash`) und Prompt-Version haben; Geschäfte mit `error` werden also erneut geschrieben und kosten erneut. Geschriebene, noch nicht oder nicht mehr aktuell KI-geprüfte Texte des schreibenden Modells prüft er nur, ohne sie neu zu schreiben (auch nach einer gescheiterten Prüfung). Texte mit aktueller KI-Prüfung, geprüfte Texte und Texte anderer Modelle bleiben unverändert.
- **Ein Commit oder Pull Request pro Lauf:** `monitor texts run` wählt die Geschäfte (eine Session, einzelne Geschäfte oder eine Anzahl), schreibt pro Geschäft die Texte und prüft sie sofort mit dem zweiten Modell, erst dann folgt das nächste Geschäft. So hat jeder bezahlte Text seine KI-Prüfung, auch wenn der Deckel greift. Ausnahme: Laufen Schreiben und Prüfen beide lokal in LM Studio, schreibt der Lauf zuerst alles und prüft dann, damit jedes Modell nur einmal geladen wird (kostenlos, kein Deckel nötig). Danach folgen die Regelprüfungen und eine Zusammenfassung in Markdown für den Lauf und den Pull Request: Anzahl erzeugt und übersprungen, Status `ok`, `warn` oder `fail` je Geschäft, ob es direkt online darf, Kosten, Tokens, Modelle. Texte mit `fail` sind kein Fehler des Laufs, sie erscheinen nur nicht. Der Lauf endet nur bei einem technischen Fehler mit einem Exit-Code ungleich 0.
- **Auswahl nach Prüfsatz:** `--set <Name>`: die Geschäfte unter `evaluation_sets.<Name>.businesses` (nach Nummer), aus allen geladenen Snapshots, nicht zusammen mit `--session` oder `--ids`.
- **Auswahl nach Session:** Geschäfte mit mindestens einer Abstimmung in der Session, Nationalrat und Ständerat zusammen, jedes Geschäft einmal (Ständerat über das Datum zugeordnet, wie im Datenabruf). Die Quelle stammt aus dem neusten Abruf aller geladenen Sessionen, wie im Export; so passt `source.hash` zum Export der Legislatur.
- **Bestehende Texte:** `run` lässt fehlerfreie Texte eines anderen Modells stehen und prüft sie nicht neu (Neuschreiben ist ein eigener Schritt, Option `--replace-writer`). Geprüfte Texte werden nie überschrieben.
- **Aufrufe pro Geschäft** (seit 0.10.0): Schreiben 4 (Belegliste, deutsche Texte, zwei Übersetzungen), dazu höchstens 1 Regelkorrektur und 2 neue Übersetzungen; Prüfen 3 bis 6 (ein Auftrag pro Sprache, je mit Nachfrage), mit `ai_check.confirm` dazu 1 pro Befund (zweite Meinung, seit 0.12.0 aus). Bei Befunden höchstens 1 Korrektur und 2 Übersetzungen beim Schreiber und noch einmal eine ganze Prüfung. Zweite Versuche bei ungültigen Antworten kommen dazu.
- **Prüfsatz für Messläufe:** `config/texts.yaml` unter `evaluation_sets` (Regel der Auswahl dort und in [texte-lokal.md](texte-lokal.md)), Lauf mit `monitor texts run --set pruefsatz` oder im Workflow mit der Eingabe `set`.
- **Reihenfolge:** zuerst ein Probelauf mit 20 Geschäften als Blindvergleich des günstigen Paars (Gemma schreibt, Mistral prüft) gegen ein teureres (Qwen 27B schreibt, Apertus 70B prüft). Danach alle vergangenen Sessionen der 52. Legislatur sessionsweise (rund 2000 Geschäfte, beide Räte), dann jede neue Session.

### Stilregeln

- Beschreiben statt bewerten: keine wertenden Wörter wie «wichtig», «dringend», «umstritten», keine Motive, keine Prognosen.
- Einschätzungen einer Seite werden zugeschrieben: «laut Bundesrat», «laut Begründung». Argumente nur, wenn die Quelle sie nennt.
- Amtliche Bezeichnungen statt Kampfbegriffe. Kampfbegriff heisst: Der Begriff wird vor allem von einer politischen Seite verwendet, und es gibt eine amtliche oder neutrale Bezeichnung. Die Liste mit neutralen Alternativen steht in `config/texts.yaml` (`terms.loaded`). Sie ist pro Sprache ausgeglichen, mit gleich vielen Begriffen, die vor allem links und vor allem rechts verwendet werden; ein Test prüft das. Vor der Veröffentlichung bestätigt sie der Beirat.
- Amtliche Wendungen bleiben erlaubt, auch wenn sie ein gesperrtes Wort enthalten, z. B. «loi fédérale déclarée urgente» (`terms.allowed`). Hängt die Erlaubnis vom Kontext ab, etwa «Kahlschlag» nur im Satz über den Wald, fällt nur das erlaubte Wort weg. Wertende Wörter im übrigen Satz werden weiter geprüft.
- Bei Vorstössen nennt die Zusammenfassung den Antrag des Bundesrats, falls es einen gibt. Sonst trüge sie nur die Begründung der Urheberschaft.
- Keine Namen von Personen. Die Urheberschaft erscheint nur als Kanton oder Kommission; sonst zeigt die Website die amtliche Angabe daneben.
- Zahlen, Beträge und Daten nur aus der Quelle und unverändert.
- Nichts darüber, was das Parlament entschieden hat oder wie abgestimmt wurde.
- Feste Satzmuster je Geschäftstyp, z. B. «Der Bundesrat will …», «Eine Motion verlangt, dass der Bundesrat …» (`type_patterns`). Seit 0.10.0 geht nur das deutsche Muster an das Modell; fr und it entstehen als Übersetzung.
- Deutsch in Schweizer Rechtschreibung (ss statt ß).

### Direkte Veröffentlichung (K18)

Mit `publish: direct` gehen Texte ohne Freigabe online. `monitor texts run --publishable <Datei>` schreibt dafür eine Liste (JSON). Ein Geschäft der Auswahl darf direkt online, wenn nach dem Lauf alle Bedingungen gelten (sonst steht es mit den Gründen unter `withheld`, Codes in Klammern):

- Es gibt eine Datei mit Texten (`no_text`) und ohne `error` (`error`).
- `review.status` ist `unreviewed` oder `reviewed` (`review_status`).
- `source.hash` stimmt mit der Quelle der Auswahl überein (`source_changed`).
- `checks.status` ist `ok` oder `warn` (`status_fail`).
- Die zweite KI-Prüfung lief (`ai_check_missing`), ist aktuell, das heisst `checks.ai.textsHash` stimmt mit dem Hash der heutigen Texte überein (`ai_check_outdated`), und stammt aus einer anderen Modellfamilie als das schreibende Modell (`ai_check_same_family`).
- Die KI-Prüfung hat keine Befunde, `checks.ai.findings` ist leer (`ai_findings`). Verworfene Befunde unter `checks.ai.dismissed` halten nicht zurück.
- Unter `checks.rules` steht kein `missing_attribution`, auch nicht als Warnung (`missing_attribution`).

Andere Warnungen (z. B. Lesbarkeit, Wörter mit möglicher Wertung) halten einen Text nicht zurück; er erscheint als nicht von Menschen geprüft, Stichproben folgen nachträglich. Format der Liste:

```json
{
  "rule": "K18, docs/texte.md (Direkte Veröffentlichung)",
  "configVersion": "0.5.0",
  "selection": "Session 5216 (Nationalrat und Ständerat)",
  "publishable": [{"id": 20265001, "number": "26.501", "path": "content/businesses/20265001.yaml"}],
  "withheld": [{"id": 20265002, "number": "26.502", "path": "content/businesses/20265002.yaml", "reasons": ["missing_attribution"]}]
}
```

Beide Listen sind nach `id` sortiert, die Gründe stehen in der Reihenfolge oben. `path` ist relativ zum Repo. Die Liste entsteht auch bei einem Abbruch (Exit-Code ungleich 0) und gilt für den Stand der Dateien nach dem Lauf.

## Ablage und Status

Eine Datei pro Geschäft: `content/businesses/<id>.yaml`. Sie gilt für beide Räte.

- `review.status`: `unreviewed` (neu), `reviewed` (von einem Menschen geprüft), `rejected` (nicht verwenden), `source_changed` (die Quelle hat sich nach der Prüfung geändert).
- `checks.status`: `ok`, `warn` oder `fail` aus den regelbasierten Prüfungen und der KI-Prüfung. Ist die KI-Prüfung älter als die Texte, ist der Status `fail`; fehlt sie, vorerst `warn` (siehe oben).
- Geprüfte Texte werden nie automatisch überschrieben. Ändert sich die Quelle, wechselt der Status auf `source_changed`, und der Text bleibt, bis ihn jemand neu prüft.
- CI prüft bei jedem Pull Request, dass die gespeicherten Befunde zu den Texten passen (`tests/test_texts_content.py`).

### Für den Export

`pipeline/export/texts.py` übernimmt die Texte als `businesses[<id>].texts` in jede Bilanz (Typ `BusinessTexts` in `web/src/data/types.ts`).

- `teaser`, `summary`, `summaryEasy` pro Sprache als Liste der Sätze. Jeder Satz hat seine Belege: Feld, Sprache und Zitat der Fakten aus `facts`, die er nennt. In Legislatur- und Sachbereichsberichten fehlen die Belege, sie stehen in der Bilanz der Session.
- Dazu `review` (ohne `note`), `checks` (Status, `aiCheck`: ob eine zweite KI-Prüfung lief, Warnungen), `generated` (Modell mit lesbarem Namen `label` aus `models.<key>.label` in `config/texts.yaml`, Familie, Versionen) und `source` (Snapshot, Downloaddatum, Felder, Link).
- Exportiert wird ein Text nur, wenn alle diese Bedingungen gelten:
  - `checks.status` ist `ok` oder `warn`, nie `fail`.
  - `review.status` ist `unreviewed` oder `reviewed`.
  - Der Fingerabdruck der Quelle (`source.hash`) stimmt mit den Rohdaten des Exports überein.
  - Es gibt alle drei Textarten in de, fr und it.
- Was ausgelassen wird, steht mit Grund im Log («ohne KI-Text»).
- 6.12.2026: Im MVP erscheinen auch ungeprüfte Texte (`unreviewed`), gekennzeichnet als nicht geprüft und ohne zweite KI-Prüfung.

## Kennzeichnung auf der Website

Vorschlag des UX-Threads: «Mit KI zusammengefasst aus den Texten der Parlamentsdienste. Massgebend ist der amtliche Text.» Dazu der Prüfstatus (bei den Texten aus dem Chat mit dem Hinweis, dass keine zweite KI-Prüfung lief), Links auf Quelle und Methode und beim Antippen eines Satzes die belegte Stelle. Quelle «Parlamentsdienste der Bundesversammlung, Bern» und Downloaddatum stehen wie bei allen Daten dabei.

## Grenzen

- Die Ausgangslage beschreibt eine Vorlage aus Sicht des Bundesrats und zum Zeitpunkt der Botschaft. Die Texte sagen deshalb «laut Bundesrat» und nichts über spätere Änderungen durch das Parlament.
- Die Begründung eines Vorstosses ist per Definition einseitig. Sie erscheint nur zugeschrieben.
- Die Prüfung von Zahlen erkennt Ziffern, keine ausgeschriebenen Zahlen. Das deckt die KI-Prüfung ab.
- Die Namensprüfung kennt nur Ratsmitglieder aus den geladenen Sessionen, nicht Mitglieder des Bundesrats. Auch das deckt die KI-Prüfung ab.
- Die Lesbarkeitswerte sind Richtwerte, die am Testset geeicht werden.
