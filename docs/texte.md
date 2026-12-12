# KI-Texte und Themenfelder

Stand: 11. Dezember 2026 (`config/texts.yaml` 0.8.0). Etappe 1 (Wintersession 2026) mit Texten aus dem Chat; ab jetzt Texte über Infomaniak (Entscheid 11.12.2026). Befunde der Supervision (Prüfung 11, T1 bis T8) und des ersten Laufs über Infomaniak (11.12.2026, Session 5216) eingearbeitet.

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
2. **Texte:** Aus derselben geprüften Belegliste entstehen die Texte in jeder Sprache. Jeder Satz ist ein eigenes Objekt und nennt im Feld `facts` die Fakten, auf die er sich stützt. Belegmarken im Text bereinigt der Code nach einer festen Regel (unten, Belegmarken). Für Französisch und Italienisch erhält das Modell zusätzlich den amtlichen Text in dieser Sprache, damit die Begriffe mit parlament.ch übereinstimmen.
3. **Regelbasierte Prüfungen** (unten), bei Befunden der Stufe fail mit einer **Korrekturrunde** (unten, Korrektur).
4. **KI-Prüfung:** Ein Modell einer anderen Familie prüft jeden Satz gegen Quelle und Belegliste. Es erhält die ganze deutsche Quelle (alle Felder, mit Bedeutung jedes Feldes im Prompt), die Belegliste und jeden Satz mit einer ID (`de.summary.2`) und den Zitaten seiner Fakten. Belegt ist ein Satz nur durch die Zitate seiner eigenen Fakten, denn genau diese zeigt die Website beim Satz; steht die Aussage nur in einem anderen Feld oder Fakt, lautet das Urteil `problem` (`unsupported`, Erklärung «Beleg passt nicht …», Prompts 3). Es gibt für jeden Satz genau ein Urteil ab: `ok` mit leerer Liste oder `problem` mit Befunden (Art, betroffene Wörter `words` und Erklärung). `translation` heisst seit Prompts 5 nur: Die fr- oder it-Fassung macht eine andere Aussage (Zahl, Akteur, Forderung, Antrag, Inhalt fehlt oder kommt dazu); amtliche Bezeichnungen und Abkürzungen der Zielsprache, Synonyme und Satzbau sind kein Befund (Prüfervergleich 12.12.2026). Steht eine unbekannte ID in der Antwort, ist sie ungültig. Fehlen Urteile oder nennt ein Befund in `words` Wörter, die nicht im Satz stehen (verglichen werden ganze Wörter in ihrer Reihenfolge, nach derselben Vereinheitlichung wie bei den Belegzitaten, ohne Gross-/Kleinschreibung und Satzzeichen), folgt genau eine Nachfrage (`ai_check.follow_up_rounds`) mit demselben Auftrag, aber nur diesen Sätzen; das Urteil mit dem ungültigen Zitat wird verworfen, die übrigen Urteile beider Antworten werden zusammengeführt. `checks.ai.followUp` hält Anzahl Nachfragen, Sätze und verworfene Befunde (`unquoted`) fest. Nennt ein Befund auch in der letzten Runde Wörter, die nicht im Satz stehen, oder liefert die Nachfrage zu einem verworfenen Urteil keines mehr, bleibt der Befund stehen und sperrt, mit «Zitat steht nicht im Satz.» vor der Erklärung (P8). Gespeichert wird `detail` als ««Wörter»: Erklärung». Fehlen danach noch Urteile, gilt das Geschäft als nicht geprüft (keine `checks.ai`, Verbrauch beider Aufrufe im Kostendeckel). Gespeichert werden alle Befunde unter `checks.ai.findings` (Sprache, Text, Nummer des Satzes), auch Befunde bei einem Urteil `ok`; ein Urteil `problem` ohne Befund wird als `ai_other` gespeichert. `checks.ai.sentences` nennt die Anzahl beurteilter Sätze. Schreibt Gemma, prüft Mistral; schreibt Qwen, prüft Apertus. Gleiche Familie lässt der Code nicht zu. Die Texte aus dem Chat (MVP) haben keine KI-Prüfung (Entscheid 6.12.2026): `ai_check_missing` bleibt eine Warnung, bis dieser Bestand neu geschrieben ist (eigener Schritt), die Website kennzeichnet sie als «ohne zweite KI-Prüfung».
5. **Menschliche Prüfung:** mit `publish: pr` im Pull Request vor der Veröffentlichung, mit `direct` (Standard) danach; bis dahin erscheinen die Texte als nicht geprüft (`unreviewed`). Das Review liest alle Fassungen in allen drei Sprachen, auch die einfache Sprache: Dort gehen beim Kürzen am ehesten Einschränkungen («nur», «mindestens», «dürfte») und Zuschreibungen verloren.

Jede Datei hält fest: Modell, Server, Konfigurations- und Prompt-Version, Hash der Prompts, Datum, Quellfelder, Snapshot, Downloaddatum und einen Fingerabdruck der Quelle. Unter `generated.usage` (Schreiben) und `checks.ai.usage` (Prüfen) stehen Aufrufe, Tokens, Sekunden, bei kostenpflichtigen Modellen die geschätzten Kosten `chf` und die tatsächlich verwendete strukturierte Ausgabe `structuredOutput` (`json_schema`, `json_object` oder `none`, siehe unten) und bei Aufrufen ohne Tokens vom Server deren Anzahl `estimatedCalls` (Schätzung siehe unten). Bei lokalen Modellen kommt ein Fingerabdruck der Gewichte dazu (SHA-256 über die Modelldateien), bei bekannter Revision auch deren Commit-Hash. So bleibt nachvollziehbar, welche Gewichte einen Text geschrieben haben, auch bei einer Modelldatei einer Drittperson.

### Regelbasierte Prüfungen

| Prüfung | Stufe |
| --- | --- |
| Jeder Satz hat einen Beleg, und jeder Beleg existiert | fail |
| Keine Belegmarke im Text (`fact_marker`, siehe Belegmarken) | fail |
| Jedes Zitat steht wörtlich im Quellfeld | fail |
| Jede Zahl im Text steht in einem Zitat oder im amtlichen Titel | fail |
| Zahl samt Einheit (Millionen, Milliarden auch als «Mia.», Prozent, Prozentpunkte, in allen drei Sprachen) steht so in einem Zitat | fail |
| Vorstoss mit Antrag des Bundesrats: Die Zusammenfassung nennt ihn in jeder Sprache | fail |
| Länge über der Grenze, Anzahl Sätze, Wörter pro Satz in einfacher Sprache über der Grenze | fail |
| Länge oder Wörter pro Satz über dem Zielwert, unter der Grenze | warn |
| Keine wertenden Wörter und keine Kampfbegriffe aus der Liste | fail |
| Kein Nachname eines Ratsmitglieds (aus den Einzelstimmen der Rohdaten) | fail |
| Befund der KI-Prüfung | fail |
| KI-Prüfung ist älter als die Texte | fail |
| KI-Prüfung fehlt (vorerst, bis der Bestand aus dem Chat neu geschrieben ist) | warn |
| Die drei Sprachen nennen dieselben Zahlen (mit Einheit) und dieselben Fakten | warn |
| Lesbarkeit der einfachen Sprache (de Amstad, fr Kandel und Moles, it Gulpease) | warn |
| Wörter, die eine Wertung enthalten können (z. B. «notwendig») | warn |

`fail` heisst: Der Text erscheint nicht, bis ein Mensch ihn geprüft hat. `warn` ist ein Hinweis für das Review. Die Stufen stehen in `config/texts.yaml`.

### Korrektur

Seit `config/texts.yaml` 0.8.0 (Prompts 4). Hat ein Text nach den Regelprüfungen Befunde der Stufe fail (nur Regeln, nicht `ai_*`), bekommt das schreibende Modell einen zweiten Auftrag (`config/prompts/correct.md`), höchstens einmal pro Geschäft (`correction.max_rounds`, der Code begrenzt auf 1), abschaltbar mit `correction.enabled`:

- **Freigegebene Sätze:** Ein Befund zu einem Satz gibt diesen Satz frei, ein Befund zu einem ganzen Text (z. B. `too_long`, `sentence_count`, `federal_council_position_missing`) alle Sätze dieses Texts in dieser Sprache. Betrifft ein Befund keinen Satz (z. B. `quote_not_found`, `missing_text`), gibt es keine Korrektur.
- **Auftrag:** amtliche Angaben, Belegliste, alle Sätze aller Sprachen und Fassungen mit ID und Fakten (damit die Fassungen übereinstimmen), die Befunde (Satz-ID oder Text, Regel, Angabe; bei Begriffen die neutrale Alternative) und die IDs der freigegebenen Sätze. Der Prompt nennt die Grenzen und die Wörter der Zuschreibung aus `config/texts.yaml`.
- **Antwort:** pro freigegebenem Satz genau ein Eintrag mit den Sätzen, die an seine Stelle treten (einer, mehrere zum Teilen oder keiner zum Weglassen). Der Code lehnt die Antwort ab, wenn sie einen nicht freigegebenen Satz nennt, einen freigegebenen auslässt oder doppelt nennt, oder ein Satz keinen Text oder keinen Fakt hat oder einen Fakt, der nicht in der Belegliste steht. Neue Sätze werden wie beim Schreiben von Belegmarken bereinigt, alle übrigen Sätze bleiben unverändert.
- **Danach** laufen alle Regeln vollständig neu, dann die KI-Prüfung. Was dann noch fail ist, bleibt gesperrt; eine zweite Korrektur gibt es nicht. Befunde der KI-Prüfung lösen keine Korrektur aus.
- **Nachvollziehbar (P8):** `generated.correction` mit `rounds` (Anzahl Aufträge), `before` (die Befunde fail der Regeln vor der Korrektur, wie unter `checks.rules`; Satznummern nach der alten Zählung, vor Teilen oder Weglassen) und `changedSentences` (freigegebene Sätze, deren Ersatz vom Original abweicht), bei einer ungültigen Antwort dazu `error`; der Text bleibt dann unverändert. Der Text vor der Korrektur wird nicht gespeichert. Fällt der Server während der Korrektur aus (`EndpointError`), bricht der Lauf wie bei jedem solchen Fehler ab; der Text dieses Geschäfts wird dann nicht gespeichert und im nächsten Lauf neu geschrieben. Der Verbrauch zählt zu `generated.usage` und damit zum Kostendeckel, gescheiterte Versuche eingeschlossen. Gleich bei `run`, `generate` und `compare`.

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
- **Auswahl nach Session:** Geschäfte mit mindestens einer Abstimmung in der Session, Nationalrat und Ständerat zusammen, jedes Geschäft einmal (Ständerat über das Datum zugeordnet, wie im Datenabruf). Die Quelle stammt aus dem neusten Abruf aller geladenen Sessionen, wie im Export; so passt `source.hash` zum Export der Legislatur.
- **Bestehende Texte:** `run` lässt fehlerfreie Texte eines anderen Modells stehen und prüft sie nicht neu (Neuschreiben ist ein eigener Schritt, Option `--replace-writer`). Geprüfte Texte werden nie überschrieben.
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
- Feste Satzmuster je Geschäftstyp, z. B. «Der Bundesrat will …», «Eine Motion verlangt, dass der Bundesrat …» (`type_patterns`).
- Deutsch in Schweizer Rechtschreibung (ss statt ß).

### Direkte Veröffentlichung (K18)

Mit `publish: direct` gehen Texte ohne Freigabe online. `monitor texts run --publishable <Datei>` schreibt dafür eine Liste (JSON). Ein Geschäft der Auswahl darf direkt online, wenn nach dem Lauf alle Bedingungen gelten (sonst steht es mit den Gründen unter `withheld`, Codes in Klammern):

- Es gibt eine Datei mit Texten (`no_text`) und ohne `error` (`error`).
- `review.status` ist `unreviewed` oder `reviewed` (`review_status`).
- `source.hash` stimmt mit der Quelle der Auswahl überein (`source_changed`).
- `checks.status` ist `ok` oder `warn` (`status_fail`).
- Die zweite KI-Prüfung lief (`ai_check_missing`), ist aktuell, das heisst `checks.ai.textsHash` stimmt mit dem Hash der heutigen Texte überein (`ai_check_outdated`), und stammt aus einer anderen Modellfamilie als das schreibende Modell (`ai_check_same_family`).
- Die KI-Prüfung hat keine Befunde, `checks.ai.findings` ist leer (`ai_findings`).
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
