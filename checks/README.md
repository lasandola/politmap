# Prüfungen gegen Falschangaben (`checks/`)

Etappe 1 des Prüfkonzepts (Entscheid E-P11): Jede Zahl der Bilanz wird ein zweites Mal
ausgerechnet, unabhängig von `pipeline/`, und mit dem Export verglichen. Dazu kommen
Prüfungen der Rohdaten und Regeln, die jeder Export erfüllen muss.

Automatische Läufe des Zeitplans und jeder Upload der Website gehen nur mit grünem Prüfbericht
online (Entscheid E-P12); sonst bleibt der letzte gute Stand. Für Läufe von Hand und die Etappen 2
bis 5 gilt E-P11 weiter. Lokal prüft `npm run --prefix web check:data` vor jedem Commit alle lokalen
Exporte ohne Rohdaten (rund 8 s für beide Räte; bei einer Regeländerung nur das Schema).

## Aufruf

```sh
# Export mit Rohdaten prüfen (P1, P2, P4, Referenzfälle)
uv run python -m checks verify --export web/public/data/sessions --raw data/raw/parl_ws --out pruefbericht

# Release prüfen: bilanz.json und entpacktes rohdaten.tar.gz
uv run python -m checks verify --export bilanz.json --raw rohdaten/ \
  --rules-from-export --allow-old-rules --out pruefbericht

# Release mit Tag: Rat, Bericht und Snapshot im Tag gegen den Inhalt
uv run python -m checks verify --export bilanz.json --raw rohdaten/ \
  --rules-from-export --allow-old-rules --tag daten-nr-5216-20261206T174601Z --release-dir .

# Nur Invarianten (ohne Rohdaten)
uv run python -m checks verify --export bilanz.json

# Schnell vor dem Commit: nur der neuste Sessionsbericht pro Rat (ohne Rohdaten)
uv run python -m checks verify --export web/public/data/sessions --latest-session
```

- `--export`: Bilanz-Dateien oder Ordner. Index-Dateien werden übersprungen.
- `--raw`: Ordner mit Rohdaten-Snapshots, als Pipeline-Ablage (`<rat>/session_<id>/<snapshot>`)
  oder als entpacktes Release-Archiv.
- `--rules-from-export`: mit den Regeln rechnen, die im Export stehen. Für ältere Releases.
- `--allow-old-rules`: einen anderen Regelstand als `config/rules.yaml` nur als Warnung melden.
- `--out`: schreibt `pruefbericht.json` (maschinenlesbar) und `pruefbericht.md`.
- `--tag`: Release-Tag `daten-<rat>-<bericht>-<snapshot>`. Jeder Bericht muss zum Rat im Tag
  gehören, der Bericht aus dem Tag muss dabei sein und seinen Snapshot tragen.
- `--latest-session`: schneller Modus für lokale Prüfungen von Hand. Aus jedem
  Ordner unter `--export` nur der neuste Sessionsbericht pro Rat (höchste Session-ID im
  Dateinamen `<rat>-<id>.json`), dazu seine Kopfdatei und `index-<rat>.json`. Legislatur,
  Sachbereiche und ältere Sessionen werden nicht gelesen; was übersprungen wurde, meldet der
  Hinweis `latest_session_only` (auch in der Konsole). Prüfungen über mehrere Berichte ergeben
  dann nur Hinweise: Index gegen nicht mitgeprüfte Berichte (`index_not_checked`), Legislatur
  gleich Summe der Sessionen und Kopfdateien fallen für die übersprungenen Berichte weg.
  Die Dateien beider Räte (`session-<id>.json`, `businesses/`, `search-<lang>.json`) prüft nur
  der volle Lauf.
  Nur ohne `--raw` und `--tag`: Die Nachrechnung einer Session mit Legislaturachse und der
  Massstab der Vorsessionen brauchen die Rohdaten der ganzen Legislatur (Nationalrat rund
  85 s und 450 MB). Einzeln angegebene Dateien prüft der Modus wie angegeben. Laufzeit über
  den Release leg52: rund 0,3 s pro Rat statt 3 bis 6 s ohne `--latest-session` (ohne Rohdaten).
- `--release-dir`: Ordner mit den Release-Dateien. Mit `--tag` müssen `bilanz.json` der Bericht
  aus dem Tag sein und `index-<rat>.json` zum Rat im Tag gehören.
- `--text-findings <datei>`: schreibt nach dem Lauf die Textbefunde als Liste für
  `--withhold-texts` der Pipeline (unten, Textbefunde), immer, auch leer.
- `--withhold-texts <datei>`: die Liste, mit der der geprüfte Export lief (zweiter Lauf). Keine
  genannte Textart darf dann im Export Sätze haben (`text_withheld_listed`), und jeder Vermerk
  `withheldByChecks` oder `textsWithheldByChecks` muss durch die Liste gedeckt sein
  (`text_withheld_unlisted`).

Exit-Code 1, sobald ein Fehler gefunden wird. Warnungen und Hinweise ändern den Exit-Code nicht.
Nur mit `--text-findings`: Exit-Code 3, wenn der Lauf rot ist und jeder Fehler ein Textbefund ist.

### Textbefunde und zurückgehaltene Texte (Entscheid E1, Massnahme M2)

Grundlage: `docs/texte.md`, «Zurückgehalten von checks», `docs/methode.md`, «KI-Texte, die checks
zurückhält», und `text_findings` in `config/checks.yaml` (ab 1.1.0). Ein Befund in einem
einzigen KI-Text sperrt nur diesen Text, ein Fehler in den Zahlen bleibt eine harte Sperre
(`withhold.py`).

```sh
# 1. Erster Export prüfen; Exit 0 grün, 1 hart rot, 3 rot nur mit Textbefunden
uv run python -m checks verify --export web/public/data/sessions --raw data/raw/parl_ws \
  --out pruefbericht --text-findings texte-zurueckhalten.json
# 2. Nur bei Exit 3: zweiter Export mit derselben Liste (Pipeline, docs/texte.md), z. B.
#    monitor build … --withhold-texts texte-zurueckhalten.json --snapshots-from data/last_run.json
# 3. Zweiter Export prüfen, gegen die Liste; veröffentlicht wird nur mit Exit 0
uv run python -m checks verify --export web/public/data/sessions --raw data/raw/parl_ws \
  --out pruefbericht --withhold-texts texte-zurueckhalten.json
```

Textbefund ist ein Fehler, dessen Code unter `text_findings` steht und den die Prüfung einem
Geschäft (ID) und einer Textart zuordnet (`Finding.target`, im Prüfbericht `target`). Zurzeit:
`text_quote_not_found`, `text_quote_field`, `text_quote_no_source` (Beleg eines Satzes) und
`text_withheld` (nur an einer erschienenen Textart, die nach Datei und Freigaberegel gesperrt
sein müsste; nicht die Sperre ohne KI-Prüfung an `checks.aiCheck`). `person_name` stand bis
`config/checks.yaml` 1.1.0 in der Liste; seit 1.2.0 (`config/texts.yaml` 0.22.0, Entscheid vom
19.12.2026) ist ein Name eines Ratsmitglieds kein Fehler mehr und hält nichts zurück (unten,
Namen von Ratsmitgliedern). Jeder andere Fehler ist hart, auch einer dieser Codes ohne Ziel:
Zahlen, Schema, Form der Texte (`text_empty`, `text_language_missing`),
Wiedergabe der Datei (`text_file_mismatch`), Status und Vermerke. Die ID ist der Schlüssel
unter `businesses` als ganze Zahl > 0; trägt der Eintrag eine andere `id`, gibt es kein Ziel.

Seit `config/checks.yaml` 1.3.0 auch die Kurzbeschriebe zu Vorlagen (Ziel `kind` `vorlagen`, ohne
Sprache, ganzes Feld `businesses[<id>].vorlagen`): `vorlagen_file_mismatch`, `vorlagen_file_hash`,
`vorlagen_file_form`, `vorlagen_form`, `vorlagen_label`, `vorlagen_review`, `vorlagen_source`,
`vorlagen_sentence`, `vorlagen_name_mask`, `vorlagen_numbers_differ`, `vorlagen_vote`,
`vorlagen_vote_raw`. Hart bleiben `vorlagen_scope`, Schemabefunde und die Vermerke
(`vorlagen_withheld_*`). Eintrag der Liste: `{"business": <ID>, "kind": "vorlagen", "code": <Code>}`
(ohne `lang`; beim Lesen ist `lang` nur `null` erlaubt), nach den Textarten des Geschäfts geordnet.

Ausgabe von `--text-findings` (UTF-8, genau das Eingabeformat von `--withhold-texts`): eine
JSON-Liste, je Textbefund ein Eintrag `{"business": <ID>, "kind": "teaser"|"summary"|
"summaryEasy", "lang": "de"|"fr"|"it"|null, "code": <Code>}`, ohne Wiederholung (derselbe Text
steht in mehreren Berichten), geordnet nach Geschäft, Textart (teaser, summary, summaryEasy),
Sprache (null zuerst) und Code. Die Datei wird immer geschrieben, im grünen Lauf als `[]`; bei
Exit 1 enthält sie die Textbefunde trotzdem (nur zur Auskunft, kein zweiter Export). Ob jeder
Fehler ein Textbefund ist, sagt der Exit-Code (3) und `text_findings.onlyTexts` im
Prüfbericht (`pruefbericht.json`, mit `hardErrors` und `items`; im Markdown eine Zeile). Im Log
steht `Textbefunde: <n> Einträge in <m> Geschäften; …`.

Am Export (`texts.py`, jeder Lauf, ab `config/texts.yaml` 0.20.0): `checks.withheldByChecks`
und `businesses[<id>].textsWithheldByChecks` sind optional. Form: nicht leeres Objekt, Schlüssel
nur Textarten in der Folge teaser, summary, summaryEasy, je eine nicht leere Liste von Codes
(`a`–`z`, `0`–`9`, `_`, mit Buchstaben am Anfang, höchstens 64 Zeichen), alphabetisch ohne
Wiederholung. `withheldByChecks` nennt nie den Teaser, seine Schlüssel stehen unter
`checks.withheld`, keine davon hat Sätze. `textsWithheldByChecks` nennt immer den Teaser und
steht nur bei einem Geschäft ohne `texts`. Mit passendem `fileHash` braucht eine Textart unter
`withheldByChecks` keine KI-Prüfung (wie die einfache Sprache, die Regel 8 wegen der
zurückgehaltenen Zusammenfassung sperrt). Ob dazu ein Befund vorlag, prüft der Lauf ohne
`--withhold-texts` nicht (er lag im ersten Lauf vor): Ein Vermerk ohne Befund ist dann kein
Fehler. Ohne `fileHash` (Export vor 0.17.0) gilt die Ausnahme nicht.

Mit `--withhold-texts` (`withhold.py`, nach der Regel in `docs/texte.md`: vermerkt ist C(B), eine
Teilmenge der Textarten der Liste zu B) muss in jedem Bericht jede Textart unter
`withheldByChecks` und `textsWithheldByChecks` einen Eintrag der Liste mit derselben
Geschäfts-ID (Schlüssel unter `businesses`) und Textart haben, und ihre Codes sind genau die
Codes dieser Einträge (zusammengefasst; Folge und Wiederholung prüft die Form). Die Sprache des
Eintrags zählt nicht. Die einfache Sprache, die Regel 8 wegen der zurückgehaltenen
Zusammenfassung sperrt, steht nur unter `checks.withheld`; steht sie im Vermerk, ohne in der
Liste zu stehen, ist das ein Fehler. Umgekehrt ist ein Eintrag ohne Vermerk kein Befund (die
Pipeline sperrte die Textart schon selbst, oder der Bericht führt das Geschäft nicht). Ist die
Liste ungültig (`text_withhold_list`), entfällt dieser Abgleich, damit kein Folgefehler
entsteht. `text_withheld_unlisted` ist nie ein Textbefund: Er heisst, die Pipeline hat mehr
oder anderes zurückgehalten, als die Liste verlangt, und sperrt hart (Exit 1).

| Kennung | Befund |
|---|---|
| `text_withheld_by_checks` | Form von `withheldByChecks` oder `textsWithheldByChecks` falsch (leer, Teaser, nicht unter `checks.withheld`, Folge, Codes), zurückgehaltene Textart mit Sätzen, oder `texts` neben `textsWithheldByChecks` |
| `text_withheld_listed` | Mit `--withhold-texts`: Textart der Liste hat in einem Bericht Sätze, beim Teaser hat das Geschäft `texts` (erwartet keine Sätze, im Export die Sprachen) |
| `text_withheld_unlisted` | Mit `--withhold-texts`: Textart unter `withheldByChecks` oder `textsWithheldByChecks` ohne Eintrag der Liste (Geschäfts-ID, Textart; erwartet den Eintrag, im Export die Codes), Codes des Vermerks nicht die der Liste (erwartet die Codes der Liste, im Export die des Vermerks), oder Geschäft ohne eindeutige ID |
| `text_withhold_list` | Mit `--withhold-texts`: Liste nicht lesbar oder nicht in der Form der Doku (keine Liste, Schlüssel, Typ, Textart, Sprache, Code) |

### KI-Texte ohne Export (`checks texts`, Massnahme M1)

```sh
# Textdateien vor dem Commit gegen die Rohdaten prüfen (Standard: alle unter content/businesses/)
uv run python -m checks texts --raw data/raw [--files content/businesses/20254413.yaml …] \
  [--json befunde.json]
```

Prüft `content/businesses/<id>.yaml` ohne Export mit denselben Funktionen wie `verify`
(`texts.check_fact`, `texts.release_blocks`, für die Hinweise zu Namen `texts.full_name_places`
und `raw.full_names`), damit ein Text, der den Datenlauf rot machen würde, gar nicht erst nach
`main` kommt (`text_files.py`):

- Zitate (P1): Jeder Fakt, den ein Satz nennt, ist im Export ein Beleg. Der Datenlauf prüft ihn
  in jedem Sessionsbericht gegen dessen Snapshot, und jeder Sessionsbericht mit dem Geschäft führt
  den Text, auch ältere Sessionen. Darum gegen **jeden** Snapshot unter `--raw`, der
  `businesses/<id>_<lang>.json` führt (`text_quote_not_found`, `text_quote_field`,
  `text_quote_no_source`). Führt keiner das Geschäft, nur ein Hinweis
  (`text_business_not_in_raw`, Zitate nicht geprüft): Mit diesen Rohdaten erscheint der Text in
  keinem Bericht.
- Voller Name (P4, nur **Warnung** seit `config/texts.yaml` 0.22.0, Entscheid vom 19.12.2026):
  `person_name` in Satz, Zitat oder Aussage eines genannten Fakts, `person_name_fact` in einem
  Fakt ohne Satz oder in `rejectedFacts` (ohne Textart: ganzes Geschäft), mit den Namen aller
  Einzelstimmen unter `--raw` (beide Räte, alle Sessionen; `raw.member_names`, nur im
  Speicher). Ein Name darf stehen, wo er zur Sache gehört (docs/texte.md, «Namen von
  Ratsmitgliedern»); die Warnung ist ein Hinweis für die Redaktion, ändert den Exit-Code nicht
  und steht nicht in `--json` (dort hielte `deploy textbefunde neu` das Geschäft zurück). Ohne
  Einzelstimmen unter `--raw` entfällt sie, mit dem Hinweis `text_names_unchecked` im Log.
- Form (P4, wie `check_texts`): `text_language_missing`, `text_empty`, nur für Textarten, die nach
  der Freigaberegel der Datei erscheinen (gesperrte stehen leer im Export).
- `text_file_unreadable`, `check_aborted`: Datei nicht lesbar oder unerwartete Struktur.

Gemeldet werden Code und Stelle, nie Satztext oder Name; ein nicht gefundenes Zitat nur, wenn es
keinen vollen Namen enthält (ohne Einzelstimmen unter `--raw` nie). Meldungen enden auf
«(erwartet X, in der Datei Y)». Befunde zu Zitaten gelten auch für heute gesperrte Textarten
(nie übersteuerbar), die Warnungen zu Namen ebenso. Exit 0 ohne Fehler (Warnungen zählen nicht),
1 mit Fehlern, 2 ohne Snapshot unter `--raw` oder mit unlesbarer Rohdatei (bis
`config/checks.yaml` 1.1.0 auch ohne Einzelstimmen). `--raw` nimmt
mehrere Ordner (Pipeline-Ablage `data/raw` nach `pipeline.texts download --legislature <n>` oder
entpackte `rohdaten.tar.gz` der Releases `daten-<rat>-leg<n>-…` beider Räte). Laufzeit über die
ganze Legislatur 52 beider Räte rund 55 s für alle Dateien, davon rund 20 s für die Namen.

`--json`: Liste mit einem Eintrag pro Fehler (ohne Warnungen), `{business, id, kind, lang, code,
rule, check, where, message, snapshots?}`. `business` ist die Geschäftsnummer, `kind` `teaser`,
`summary`, `summaryEasy` oder `null` (ganzes Geschäft), `lang` `de`, `fr`, `it` oder `null`,
`rule` die Regel aus `docs/texte.md` (`quote_not_found`, `missing_text`, `file`). Ohne Soll und
Ist (Zitate nur im Log).

### Kurzbeschriebe zu Vorlagen (`vorlagen.py`, `config/texts.yaml` ab 0.23.0)

Grundlage: `docs/texte.md`, «Kurzbeschriebe zu Vorlagen» (Freigabe, Ablage, Export) und «Zahlen
lesen», `vorlagen_probe` in `config/texts.yaml` (`levels`, `release`, `names.mask`, `content.folder`),
`models.<key>.label`, `numbers`. Läuft in jedem `verify` nach allen Berichten. Derselbe Eintrag
in mehreren Sessionsberichten wird einmal geprüft; die Schalen `businesses/<k>.json` übernehmen
ihn aus dem jüngsten Bericht und sind über `business_shard_mismatch` (combined.py) abgedeckt.

- Ort: `vorlagen` nur in Bilanzen der Sessionen.
- Wiedergabe: Ist `fileHash` der Hash von `content/vorlagen/<id>.yaml`, wird das Feld aus der
  Datei nach den Regeln 1 bis 8 neu gebaut und Feld für Feld verglichen: Review-Sperre
  (`release.review_statuses`), Freigabe pro Satz (de, fr, it nicht leer, ohne Marke, kein Befund
  fail; die Stufe aus `levels` und `release` der heutigen Konfiguration, nicht die gespeicherte),
  Folge der Vorlagen und Artikel, `status` ok/warn, `generated.label` und `checker` aus
  `models.<key>.label`, Quellen und `downloadedAt` als spätestes Datum. Weicht `fileHash` ab oder
  fehlt die Datei, nur der Hinweis `vorlagen_file_not_compared` und die Prüfungen am Export.
- Am Export immer: Kennzeichnung `ai`, `review.status`, Sätze in drei Sprachen ohne Marke (auch
  in Zitaten), `source.downloadedAt`, gleiche Zahlen in de und fr/it
  (`numbers_differ_between_languages` nach «Zahlen lesen», Schritte 1 bis 4), Typografie in fr.
- Abstimmungen: jede Referenz eines Artikels ist eine Abstimmung des Geschäfts im Bericht ihres
  Rats und ihrer Session; mit `--raw` zudem im Snapshot, mit `vote.number` = `voteNumber`.
- Debatten (`source.bulletin[]`): `council` und `date` stehen nur zusammen und nur gültig (`nr`
  oder `sr`, `JJJJ-MM-TT`); ohne beide (ältere Exporte) kein Befund. Plausibilität: `date` liegt
  zwischen `start` und `end` eines Berichts dieses Rats mit Abstimmungen zum Geschäft. Nur eine
  Warnung, und nur, wenn alle diese Sessionen im Lauf sind.
- Datei (einmal pro Datei, wenn ein Sessionsbericht das Geschäft führt): Form und Status nach
  «Ablage».
- **Nicht prüfbar:** ob ein Belegzitat wörtlich im Amtlichen Bulletin, im Entwurf oder in der
  Botschaft (Fedlex) steht. Diese Quellen sind nicht Teil der Rohdaten von ws.parl.ch, und
  `checks` ruft nichts ab. Massgebend dafür bleibt die Regel `quote_not_found` im Lauf.

| Kennung | Befund |
|---|---|
| `vorlagen_scope` | Feld in einem Legislatur- oder Sachbereichsbericht |
| `vorlagen_file_mismatch` | Export gibt die Datei nicht wieder (Pfad, erwartet, im Export), oder Feld, obwohl nach der Datei nichts erscheint |
| `vorlagen_file_hash` | `fileHash` fehlt oder nicht 12 Zeichen 0-9a-f |
| `vorlagen_file_not_compared` | Hinweis: Datei fehlt oder ist neuer als der Export |
| `vorlagen_missing` | Warnung: Datei mit erscheinenden Sätzen, Bericht ohne Feld (Datei neuer als der Export?) |
| `vorlagen_label`, `vorlagen_review`, `vorlagen_source`, `vorlagen_form` | Kennzeichnung, Review-Status oder Sprachen, spätestes Downloaddatum, Rat und Tag einer Debatte einzeln oder ungültig, Form im Export |
| `vorlagen_debate_day` | Warnung: Tag einer Debatte in keiner Session, in der dieser Rat zum Geschäft abstimmte |
| `vorlagen_sentence`, `vorlagen_name_mask` | Satz leer, mit Leerraum am Rand oder anderem Status als ok/warn; Marke im Satz oder Zitat |
| `vorlagen_numbers_differ` | Zahlen der Übersetzung anders als im deutschen Satz |
| `vorlagen_typography` | Warnung: U+202F in fr fehlt oder steht falsch |
| `vorlagen_vote` | Referenz nicht im Bericht ihrer Session, anderes Geschäft, Rat, Session oder Nummer ungültig |
| `vorlagen_vote_raw` | Mit Rohdaten: Abstimmung nicht eindeutig, andere `vote.number` oder anderes Geschäft |
| `vorlagen_vote_unchecked` | Hinweis: Referenzen ohne Bericht und Snapshot ihrer Session im Lauf |
| `vorlagen_file_form` | Datei: id gleich Dateiname, Schlüssel und Folge, `review.status` aus vier Werten, `status` gleich höchster gespeicherter Stufe, Abstimmung genau mit vier Schlüsseln, Marke ohne Befund `name_mask`, erscheinender Satz mit Marke im Zitat oder anderen Zahlen als de |
| `vorlagen_withheld_by_checks` | Vermerk `vorlagenWithheldByChecks`: keine nicht leere Liste von Codes, nicht alphabetisch oder doppelt, oder neben `vorlagen` (hart) |
| `vorlagen_withheld_listed` | Mit `--withhold-texts`: Geschäft mit `kind` `vorlagen` in der Liste hat in einem Bericht trotzdem `vorlagen` (hart) |
| `vorlagen_withheld_unlisted` | Mit `--withhold-texts`: Vermerk ohne Eintrag der Liste oder mit anderen Codes (erwartet die Codes der Liste, im Export die des Vermerks), oder Geschäft ohne eindeutige ID (hart) |

Zurückgehalten von checks (`config/checks.yaml` 1.3.0): Jeder Fehler oben, ausser `vorlagen_scope`
und `vorlagen_withheld_*`, trägt das Ziel `(ID, vorlagen)`, wenn der Schlüssel unter `businesses`
die ID ist (sonst hart). Der zweite Export lässt `vorlagen` weg und vermerkt die Codes in
`vorlagenWithheldByChecks` (nur Bilanzen der Sessionen, sonst `vorlagen_scope`; Schalen über
`business_shard_mismatch`). Für ein zurückgehaltenes Geschäft (Vermerk im Export oder Eintrag der
Liste) sind `vorlagen_file_form` nur Warnungen und `vorlagen_missing` entfällt: Die Datei
erreicht die Seite nicht, und der zweite Lauf soll grün werden können. Ein Vermerk ohne Liste ist
kein Fehler.

## Prüfungen

| Kennung | Prüfung | Datei |
|---|---|---|
| P1 | Rohdaten: doppelte Abstimmungen oder Personen, Abstimmung ausserhalb der Session, unbekannte Stimmcodes, Einzelstimmen gegen die amtliche Zählung, mehr Stimmen als Sitze, jede Abstimmung in genau einer Session. Prüfsummen aller Rohdateien im Bericht. Zuständige Kommission jedes Geschäfts gegen die Rohdaten (federführend, eigener Rat, in allen Sprachen dieselbe). Jedes Zitat der KI-Texte steht wörtlich im genannten amtlichen Feld. Amtliche Sachbereiche (`officialTopics`) jedes Geschäfts gegen die Rohdaten. Entwürfe und Ratsbeschlüsse (`drafts`, ab Regeln 0.15.0) jedes Sessionsberichts gegen seinen Snapshot. Neuere Fassungen offener Geschäfte (`<rat>-leg<n>-open.json`, ab Regeln 0.18.0) gegen `businesses_leg<n>`. | `raw.py`, `businesses.py`, `texts.py`, `topics.py`, `drafts.py`, `open_businesses.py` |
| P2 | Zweite Nachrechnung aus den Rohdaten: Fraktionspositionen, Einordnung jeder Abstimmung (auch Abstimmungstyp, ab Regeln 0.17.0 über Gegenstand und Geschäftstyp), Achse und Zentrum (mit Bootstrap), alle Kennzahlen, Sensitivität, Beispielabstimmung, Kombinationen. Themenfelder jedes Geschäfts und Anzahlen pro Themenfeld (`topicFieldStats`). Für Session, Legislatur und Sachbereich. Muster, Abdeckung, Massstab (Band und Einordnung), Schlagzeile, Geschäft mit den meisten Abstimmungen, Verlauf pro Session (ab Regeln 0.11.0), Anteil der zwei Muster der Schlagzeile (`headline.coverage`, ab Regeln 0.12.0). Seite der Mehrheit (`majoritySide`, ab Regeln 0.13.0) aus Achse, Sitzen und Mehrheiten der eigenen Nachrechnung. Status «abgeschlossen» jeder Session aus dem Abruf der Rohdaten. Zeitpunkt der letzten Abstimmung (`lastVoteAt`, ab Regeln 0.16.0) aus dem Snapshot der Session. | `recompute.py`, `compare.py`, `verify.py`, `topics.py`, `patterns.py`, `majority_side.py`, `last_vote.py` |
| P4 | Invarianten ohne Rohdaten: Summen, Anteile nur ab Mindestzahl, Seiten und Zentrum, Sitzzahlen, Regelstand, Quelle und Downloaddatum, keine Angaben zu einzelnen Ratsmitgliedern. Legislatur gleich Summe der Sessionen. Abstimmungstypen nur aus den Regeln, `byVoteType` gleich den gezählten Abstimmungen jedes Typs. Kennzeichnung der KI-Texte, Vermerke der von checks zurückgehaltenen Texte (`withheldByChecks`, `textsWithheldByChecks`) und mit `--withhold-texts` keine genannte Textart im Export, jeder Vermerk durch die Liste gedeckt. `headline.coverage` gleich Summe der Anzahlen der Muster `first` und `second` im Export (ab Regeln 0.12.0). Zeitplan der kurzen Prüfung `updates.checks` (optional, `config/schedule.yaml` Block `checks`): `intervalMinutes` und `nightGraceMinutes` ganze Zahlen > 0, `from` und `until` Uhrzeiten «HH:MM» (`updates_checks`; Schlüssel und Typen prüft das Schema). `majoritySide` aus Abstimmungen und Fraktionen des Exports, innere Summe und Legislatur gleich Summe der Sessionen (ab Regeln 0.13.0). Liste und Version der Themenfelder, innere Summen der Anzahlen pro Feld. Rat jedes Berichts passt zu seiner Kennung; mit `--tag` Rat, Bericht und Snapshot im Release-Tag gegen den Inhalt. Index pro Rat (`index-<rat>.json`) gegen die Berichte: Sessionen, Legislatur mit Mustern, Schlagzeile, Verlauf und Seite der Mehrheit, Zählung pro Sachbereich. Kopfdateien `<id>.head.json` gleich dem Bericht ohne `votes` und `businesses`. `lastVoteAt` jedes Sessionsberichts aus seinen `votes` und direkt nach `sittingDays` (ab Regeln 0.16.0). Dateien beider Räte (`session-<id>.json`, `legislature-<n>.json`, `businesses/<k>.json`, Suchindex `search-<lang>.json`, Stand heute `stand-<id>.json`) aus den Sessions- und Legislaturberichten nachgerechnet. Warnung, wenn die Dringlichkeit eines Geschäfts nur in einem Rat als qualifiziertes Mehr erkannt ist (`urgency_other_council`, unten). Schema des Exports: Pflichtfelder, erlaubte Schlüssel und Typen jeder Datei (Berichte, Kopfdateien, Index), keine Schlüssel mit Personenbezug (`schema_missing_key`, `schema_unknown_key`, `schema_type`, `schema_person_key`). | `invariants.py`, `majority_side.py`, `last_vote.py`, `texts.py`, `topics.py`, `release.py`, `index.py`, `heads.py`, `combined.py`, `urgency.py`, `stand.py`, `open_businesses.py`, `search.py`, `export_schema.py`, `schema/export.json`, `withhold.py` |
| REF | Referenzfälle: echte Grenzfälle der Regeln, von Hand gegen das amtliche Protokoll zu bestätigen. | `reference.py`, `reference/cases.yaml` |

Schweregrade: **Fehler** (Zahl falsch oder Regel verletzt), **Warnung** (von Hand ansehen),
**Hinweis** (zur Kenntnis, z. B. Vakanz oder ein Feld, das ein älterer Export noch nicht hat).

Fehlt einem Export mit dem aktuellen Regelstand ein Feld, ist das ein Fehler (`missing_field`):
Die Seite blendet fehlende Abschnitte aus, statt abzustürzen, und ein solcher Fehler bliebe
sonst unbemerkt. Bei älteren Releases mit anderem Regelstand ist es nur ein Hinweis.

Feste Folge der Fraktionen (E-A17): Führt der Export `displayOrder`, muss jede ausgewertete
Fraktion darin stehen. Folge und Codes kommen nur aus `config/` (`display.group_order`, ab
Regeln 0.14.1 mit den früheren Codes BD, C, CE, M-CEB); im Prüfcode steht kein Fraktionscode,
nur die Fraktionslosen der Schnittstelle (`raw.NO_GROUP`). Codes der Folge ohne Fraktion im
Bericht lösen keinen Befund aus (`tests/test_checks_order.py`). Laufen die gerechneten Seiten entlang dieser Folge nicht links, Zentrum,
rechts (z. B. anderes Zentrum in einem Sachbereich), meldet die Prüfung eine Warnung
(`display_order_sides`): Die Grafik legte sonst eine andere Lage nahe als die Rechnung.

Zuständige Kommission (E-A18, Supervision AD1): Der Export nennt die federführende Kommission
des eigenen Rats (amtliche Rolle «Federführend», nicht beendet), in allen Sprachen dieselbe
(gleiche `organ.id`). Nennt er eine mitberichtende Kommission, die des anderen Rats, obwohl der
eigene eine führt, oder je Sprache eine andere, ist das ein Fehler. Führen die Rohdaten keine
Rolle (ältere Daten), wird nur geprüft, dass alle Sprachen dieselbe Kommission nennen.
Federführend ist eine Kommission pro Entwurf, ein Geschäft mit mehreren Entwürfen hat darum oft
mehrere (Supervision AS1). Führt der Export `committees`, muss die Liste genau die aktiven
federführenden Kommissionen des eigenen Rats nennen (sonst die des anderen Rats), jede in allen
Sprachen dieselbe, nach `organ.id` sortiert. Das veraltete `committee` darf fehlen; steht es
noch im Export, muss es die erste davon sein. Ältere Exporte mit nur `committee` werden wie
bisher geprüft, mehrere Federführende dort nur als
Warnung.

KI-Texte (E-K10, E-K11): Im MVP prüft kein zweites Modell die Texte. Darum muss die
Kennzeichnung stimmen: nie Prüfstatus `fail` im Export; ohne KI-Prüfung Status `warn` mit
`ai_check_missing`; «geprüft» nur mit Datum und geprüften Sprachen; jede Textart in allen drei
Sprachen; Quelle zeigt auf dasselbe Geschäft. Jedes Zitat (`facts[].quote`) muss wörtlich im
amtlichen Feld stehen, das es nennt (Feldpfade aus `config/texts.yaml`, Vergleich ohne Markup
und mit vereinheitlichten Anführungszeichen, Apostrophen, Strichen und Leerraum). Ob ein Satz
sein Zitat richtig wiedergibt, prüft das nicht: Das bleibt Aufgabe des Reviews durch Menschen.

Freigabe pro Textart und Freigabe von Hand (`config/texts.yaml` ab 0.17.0, übersteuerte harte
Regeln ab 0.19.0, A(K) und S(K) ab 0.19.5, `texts.py`): Grundlage ist allein `docs/texte.md`,
Abschnitte «Für den Export», «Freigabe pro Textart» mit «Nachrechnung», «Freigabe von Hand»,
«KI-Prüfung pro Textart» und «Erzwungene Läufe» («fällig»), dazu `review.hard_checks`,
`review.not_overridable`, `release.per_kind`, `ai_check.blocking_languages`, `languages` und
`checks.levels` aus der Konfiguration. An jedem Export: Eine gesperrte
Textart (`checks.withheld`) ist nie der Teaser, ist in allen Sprachen leer, und der Status ist
`warn`; `review.kinds` nennt nur erschienene Textarten, mit Datum und Sprachen in der
Reihenfolge de, fr, it. Mit der Datei `content/businesses/<id>.yaml` vergleicht die Prüfung je
nach `texts.fileHash`, den sie selbst rechnet (die ersten 12 Hex-Zeichen, klein, des SHA-256 der
Bytes der Datei):

- **gleich der Datei** (voller Vergleich): Die Sätze jeder erschienenen Textart sind die der
  Datei (Text ohne Leerraum am Rand, in jeder Sprache dieselbe Folge, Belege zählen nicht). Jede
  erschienene Textart hat nur Befunde fail, die die Regel aufhebt (weich und in jeder Sprache,
  für die sie gelten, gültig von Hand freigegeben; hart und in jeder solchen Sprache übersteuert;
  ohne Textart: weich und die Textart voll freigegeben, oder hart, die Textart voll freigegeben
  und in jeder Sprache übersteuert; `ai_check_outdated` an K oder ohne Textart, wenn A(K) gilt,
  siehe unten), sie ist nicht abgelehnt, bei Datei `fail` hat jede nicht voll freigegebene
  Textart eine KI-Prüfung aus einer anderen Familie, mit `kindHashes` für diese Textart aktuell
  (ausser A(K) gilt; fehlt sie dann, ist sie veraltet oder aus derselben oder unbekannter
  Familie, muss S(K) leer sein), und mit gesperrter Zusammenfassung nennt eine
  erschienene einfache Sprache bei einem Vorstoss mit `responseProposal` unter `source.fields` in
  jeder Sprache einen Fakt aus `responseProposal` oder `response` (Regel 8). `review.kinds` gleicht
  H(K) der Datei (Datum aus der Datei), `checks.status` ist `warn` mit gesperrter Textart oder
  Datei `fail`, sonst der Status der Datei (fehlt er in der Datei, folgt aus ihm nichts). Eine
  gesperrte Textart ohne KI-Prüfung ist nur erlaubt, wenn jede gesperrte abgelehnt ist, die
  einfache Sprache ist, die Regel 8 sperrt, oder unter `checks.withheldByChecks` steht (seit
  0.20.0, oben), oder jede erschienene voll von Hand freigegeben ist oder A(K) mit leerem S(K)
  erfüllt; sonst ein Fehler, mit und ohne Rohdaten gleich. Ein voller Name (V(K), 0.19.0 bis
  0.20.4) erklärt seit 0.22.0 keine Sperre mehr, und den Hinweis `text_withheld_unverified` gibt
  es nicht mehr (unten, Namen von Ratsmitgliedern).
- **fehlt** (Export vor 0.17.0, eingeschränkt): Nur wenn die Sätze der erschienenen Textarten
  die der Datei sind (Text ohne Leerraum am Rand), die Befunde fail samt KI-Prüfung bei Datei
  `fail` wie oben; `review.kinds`, Ablehnung, Regel 8 und Status nicht. Eine gesperrte Textart
  ohne KI-Prüfung ist immer ein Fehler, auch ohne Datei.
- **weicht ab oder Datei fehlt** (Datei neuer als der Export, etwa `deploy.yml` aus einem alten
  Release): kein Vergleich, auch nicht der gesperrten Textarten ohne KI-Prüfung, nur der Hinweis
  `text_file_not_compared`.

Übersteuert (seit 0.19.0): N sind die nie übersteuerbaren Regeln aus `review.not_overridable`
(`missing_text`, `quote_not_found`; fehlt der Eintrag, nur `missing_text`;
`texts.not_overridable`). O(K, L) sind die Einträge von `review.kinds[K].overrides[L]` der
Datei, die Text sind und nicht in N stehen, nur bei `status` `approved` und L in H(K), also mit
gültigem Hash der Sätze von L (`texts.overridden_rules`); sonst leer, auch wenn `overrides` kein
Objekt oder `overrides[L]` keine Liste ist. Eine Regel aus N hebt so nie etwas auf, auch wenn
eine Datei sie unter `overrides` führt. Ein harter Befund an K ist für L aufgehoben, wenn sein
`check` in O(K, L) steht, ohne `lang` erst mit dem `check` in O(K, L) jeder Sprache; ohne
Textart nur in einer voll freigegebenen Textart mit dem `check` in O(K, L) jeder Sprache (die
Sprache des Befunds zählt nicht). Fehlt `review.hard_checks`, ist jede Regel hart und lässt
sich so übersteuern, ausser denen in N. Ob eine Regel beim Übernehmen des Entwurfs einen Befund
hatte («Übersteuern nur mit Befund»), prüft die Nachrechnung nicht: Das betrifft nur das
Übernehmen, nicht gespeicherte Dateien. `overrides` stehen nicht im Export: `review.kinds` dort
behält die Form `{date, languages}`, seit 0.20.2 mit den optionalen Feldern unten.

Von Menschen geschrieben (seit 0.20.2, `texts.written_languages`, `texts.translator_entry`):
Grundlage sind `docs/texte.md`, «Herkunft eines Satzes» und «Für den Export», dazu `languages`
und `models` aus der Konfiguration. Mit vollem Vergleich rechnet die Prüfung jeden Eintrag
`review.kinds[K]` ganz nach: `written` = die Sprachen aus H(K), in derselben Folge, in denen
`texts[L][K]` der Datei mindestens einen Satz hat und jeder Satz `hand: true` trägt (andere Werte
zählen nicht; fehlt, wenn leer). `translator` nur mit B (der ersten Sprache unter `languages` in `config/texts.yaml`; der Export nimmt `base_language`, beide müssen gleich sein) in `written` und
mindestens einer Sprache ausserhalb: aus E = dem letzten Eintrag `translated` an K in
`review.history` (nur Objekte), nach dem kein `regenerated` mehr folgt; ohne E, ohne `E.model`
als nicht leeren Text oder ohne `E.date` als Datum JJJJ-MM-TT (Text dieser Form oder YAML-Datum;
ein Zeitpunkt mit Uhrzeit zählt nicht) fehlt es. `label` aus `models.<E.writer>.label`, sonst
`E.model`. Schlüssel eines Eintrags in der Folge `date`, `languages`, `written`, `translator`.
Kein Hash zählt `hand`. Ohne Vergleich mit der Datei nur die Form: `written` nicht leer, ohne
Doppel, Teilfolge von `languages`; `translator` nur mit B in `written` und einer Sprache
ausserhalb, genau `model`, `label`, `date`, alle nicht leere Texte, `date` JJJJ-MM-TT; die Folge
der Schlüssel. Ältere Exporte ohne die Felder bleiben gültig, solange die Datei kein `hand` und
kein `translated` mit `model` hat (Dateien von vor 0.20.2), sonst weicht der Export von der Datei
ab (`tests/test_checks_texts_written.py`).

KI-Prüfung nur, wo sie sperren kann (seit 0.19.5, Entscheid K37, `texts.needs_no_ai`,
`texts.stale_translations`): A(K) gilt mit `release.per_kind`, wenn jede Sprache aus
`ai_check.blocking_languages` (heute de; fehlt der Eintrag, alle Sprachen; leer: jede Textart)
in H(K) steht. Dann zählt `ai_check_outdated` an K und ohne Textart nicht (weich oder hart), und
Schritt 5 verlangt keine KI-Prüfung; ist ihre Bedingung nicht erfüllt, sperrt jede Sprache aus
S(K) (Grund `translation_stale` in der Meldung). S(K) rechnet die Prüfung aus `review.history`
der Datei nach («fällig» wie unter «Erzwungene Läufe»: `regenerated` leert, `edited` an K mit
der ersten Sprache setzt alle Zielsprachen, `translated` an K nimmt seine Sprachen weg), ohne
die Sprachen aus H(K). Ohne `kindHashes` gilt die Prüfung als veraltet, wenn die Datei
`ai_check_outdated` ohne Textart hat (wie oben). Ein Verlauf, der keine Liste ist, gilt wie
ohne Verlauf (`tests/test_checks_texts_ai_needed.py`).

Namen von Ratsmitgliedern (seit `config/texts.yaml` 0.22.0 und `config/checks.yaml` 1.2.0,
Entscheid vom 19.12.2026; Grundlage docs/texte.md, «Namen von Ratsmitgliedern», «Freigabe pro
Textart» mit «Nachrechnung», «`person_name` übersteuern», und docs/methode.md): Die Freigabe
hängt nur von Datei und Konfiguration ab, nicht von den Rohdaten. V(K), die Sperre einer
Textart mit vollem Namen in Satz oder Beleg (0.19.0 bis 0.21.0), entfällt: Eine erschienene
Textart mit vollem Namen ist kein Fehler, und ein Name erklärt keine Sperre. `person_name` ist
warn und nicht unter `review.hard_checks`; ein Befund `person_name` mit `level` `fail` aus einer
älteren Datei zählt wie jeder weiche Befund fail (eine Freigabe von Hand hebt ihn auf), und
`person_name` unter `overrides` steht zwar in O(K, L), hebt aber nichts auf, weil es keinen
harten Befund dazu gibt (kein Fehler der Nachrechnung). Ob ein Entwurf `person_name` übersteuern
will, prüft `apply-draft`, nicht die Nachrechnung (gespeicherte Dateien, oben). Im ganzen Export
(`invariants.py`, mit `--raw`) bleibt `person_key` ein Fehler (Feld mit Personenbezug, ebenso
`schema_person_key`); ein voller Name in einem amtlichen Text (Schlüssel mit
`officialSummaryHtml`, `meaningYes`, `meaningNo`, `subject`, `title` oder `draft` im Pfad, also
auch Ordnungsanträge und Ratsbeschlüsse) oder in einem KI-Text (`businesses.<id>.texts…`) ist
kein Befund (bis 1.1.0 Warnung `person_name_official` bzw. Fehler `person_name`). An anderer
Stelle ist er der Fehler `person_name`, ohne Ziel und nie ein Textbefund: Die Website zeigt
keine Namen aus den Stimmlisten (docs/methode.md), und ein Name in einem anderen Feld wäre ein
Weg zur Auswertung einzelner Ratsmitglieder. Die Namen (`raw.full_names`: «Vorname Nachname» und «Nachname
Vorname» aus den Einzelstimmen) stehen nur im Speicher, keine Meldung nennt sie.

Der Hash der Sätze (Freigabe je Sprache, `kindHashes` je Textart) wird nach der Doku selbst
gerechnet. Ohne `kindHashes` gilt der Befund `ai_check_outdated` der Datei, weil die Doku die
Bildung von `textsHash` nicht beschreibt (`tests/test_checks_texts.py`, mit der Pipeline
`tests/test_checks_texts_pipeline.py`).

| Kennung | Befund |
|---|---|
| `text_withheld` | Gesperrte Textart falsch (Teaser, mit Sätzen, ohne `warn`, ohne KI-Prüfung ohne Ausnahme) oder erschienene Textart nach Datei und Regel gesperrt, mit den Gründen (Regel, Sprache, weich ohne gültige Freigabe oder hart und nicht übersteuert, abgelehnt, KI-Prüfung fehlt oder veraltet, `translation_stale` mit den Sprachen aus S(K), Regel 8), nie mit Satztext oder Namen |
| `person_name` | Fehler (P4, nur mit `--raw`): voller Name eines Ratsmitglieds im Export ausserhalb amtlicher Texte und KI-Texte (erwartet amtlicher Text, KI-Text oder kein voller Name, im Export «voller Name (nicht im Log)»), ohne Ziel, nie Textbefund; in `checks texts` Warnung für Satz oder Beleg |
| `person_name_fact` | Warnung (`checks texts`): voller Name in einem Fakt ohne Satz oder in `rejectedFacts` |
| `text_review_kinds` | `review.kinds` im Export weicht von H(K) der Datei ab (seit 0.20.2 mit `written` und `translator`), oder ohne Datei: Textart nicht erschienen, Sprachen leer, unbekannt, doppelt oder in anderer Reihenfolge, Datum fehlt, Feld leer statt weggelassen, `written` leer, doppelt oder keine Teilfolge von `languages`, `translator` ohne de in `written`, ohne übersetzte Sprache, ohne genau `model`, `label`, `date` als nicht leere Texte oder mit `date` nicht JJJJ-MM-TT; Schlüssel eines Eintrags nicht in der Folge `date`, `languages`, `written`, `translator` |
| `text_status` | `checks.status` im Export passt nicht zur Datei |
| `text_file_mismatch` | Voller Vergleich: Sätze einer erschienenen Textart in einer Sprache geben die Datei nicht wieder (Text, Anzahl oder Folge), mit erstem abweichendem Satz (erwartet Anzahl der Datei, im Export Anzahl), nie mit Satztext |
| `text_file_hash` | `texts.fileHash` nicht 12 Hex-Zeichen, klein |
| `text_file_not_compared` | Hinweis (info): `texts.fileHash` weicht von der Datei ab oder die Datei fehlt, nicht verglichen (erwartet Hash der Datei, im Export fileHash) |

Themenfelder (E-A20, Etappe 1 der Themen): Die Prüfung liest die Zuordnung selbst aus
`config/topics.yaml`. Ein Geschäft gehört zu jedem Feld, dessen `official`-Liste einen seiner
amtlichen Sachbereiche enthält (alle Sprachfassungen der Rohdaten vereinigt), in der
Reihenfolge der Datei. `topicFieldStats` wird aus den Rohdaten nachgezählt: pro Feld die
Geschäfte mit mindestens einer Abstimmung im Bericht (auch nur gefilterte), die gezählten
(nicht gefilterten) Abstimmungen dieser Geschäfte und `byBusiness` nach `businessId`
aufsteigend; alle Felder, auch mit 0. Abstimmungen ohne Geschäft zählen nirgends. Trägt der
Export eine andere Version der Zuordnung als `config/topics.yaml`, prüft sie nur die innere
Stimmigkeit (Hinweis `topic_fields_version`). Exporte ohne Themenfelder ergeben einen Hinweis.

Muster und Massstab (Vision, Regeln ab 0.11.0, `patterns.py`): Die Prüfung rechnet nach der
Definition in `docs/methode.md` (Abschnitte «Muster» und «Massstab»), nicht nach dem Code der
Pipeline. Muster ist die Menge der Fraktionen in der Mehrheit einer gezählten Abstimmung, aus
der eigenen Nachrechnung; die `patterns.count` häufigsten der Legislatur (Achsengrundlage), bei
Gleichstand nach der festen Folge. Pro Bericht werden Anzahl, Anteil, Art, «die übrigen»,
`other` (mit `maxCount`), Abdeckung, `headline` (mit `close` und `tie`), `topBusiness`,
`votes[].pattern` und `perBusinessEqual` nachgerechnet.

Anteil der zwei genannten Muster (`headline.coverage`, Regeln ab 0.12.0): `count` = gezählte
Abstimmungen mit dem Muster `first` oder `second` (nie die Muster in `tiedWith`), `share` =
`count` durch gezählte auf 4 Stellen kaufmännisch, unter der Mindestzahl null; ohne `second`
ist `coverage` null. Mit Rohdaten aus der eigenen Zählung (`headline_coverage`, P2), immer
auch ohne Rohdaten gegen die Anzahlen der Muster im Export (`headline_coverage_sum`, P4).
Fehlt das Feld bei einem Export mit dem Regelstand von `config/rules.yaml`, ist das ein Fehler
(`missing_field`), bei älterem Regelstand ein Hinweis (`not_in_export`). Die Kopien in
Kopfdatei, Index und `session-<id>.json` (`councils.<rat>.headline`) vergleichen
`head_mismatch`, `index_mismatch` und `session_both_mismatch` mit dem Bericht. Das Band neben jeder Kernzahl kommt aus
den Rohdaten aller Sessionen der Legislatur: abgeschlossen (letzter Abruf nach dem letzten
Sessionstag, Zürcher Datum), über der Mindestzahl, nicht die eigene, vor ihrem Beginn zu Ende;
Wert, Grenzen und Median auf `scale.digits` Stellen kaufmännisch aus dem exakten Bruch, die
Einordnung auf diesen Werten mit eingeschlossenen Grenzen. Diese Werte vergleicht die Prüfung
genau, Anteile auf 4 Stellen mit der Toleranz für Anteile. Themen und Einzelläufe haben kein
Band, die Legislatur zeigt die Spannweite ohne Einordnung und `perSession`. Das Band der
Vorlegislatur ist nur nachprüfbar, wenn deren Sessionsberichte mitgeprüft werden; sonst meldet
die Prüfung eine Warnung (`pattern_scale_unverified`, `pattern_scale_previous_missing`), weil
die Pipeline sie aus ihrem Ausgabeordner liest.

Seite der Mehrheit (`majoritySide`, Regeln ab 0.13.0, `majority_side.py`): Grundlage ist allein
`docs/methode.md`, Abschnitt «Seite der Mehrheit». Gezählt werden die Abstimmungen mit
`filtered` = false. Linke und rechte Seite sind die Fraktionen in `groups` mit `side` `left`
bzw. `right` (das Zentrum und ausgeschlossene Fraktionen zählen nicht), L und R ihre Sitze
(`groups[].seats`). Pro Abstimmung l und r = Sitze der Seite in der Mehrheit
(`groups[].inMajority`, in kompakten Abstimmungen `majority`); l × R gegen r × L exakt
verglichen entscheidet links, rechts oder ausgeglichen. `groups` in der Folge `displayOrder`,
`share` = Anzahl durch gezählte auf 4 Stellen kaufmännisch (Toleranz für Anteile), unter der
Mindestzahl null; ohne Fraktion oder Sitze auf einer Seite ist das Feld null. Die Prüfung kennt
nur `majority_side.basis` `seat_share` und `tie` `even`; steht in den Regeln etwas anderes, ist
das ein Fehler (`majority_side_rule`). Ohne Rohdaten aus Abstimmungen und Fraktionen des
Exports (P4), mit Rohdaten zusätzlich aus Achse, Sitzen und Mehrheiten der eigenen Nachrechnung
(P2). Fehlt das Feld bei Regeln ab 0.13.0, ist das ein Fehler (`missing_field`), sonst ein
Hinweis (`not_in_export`). Die Kopie in der Kopfdatei prüft `head_mismatch`.

| Kennung | Befund |
|---|---|
| `majority_side_mismatch` | Angabe in `majoritySide` weicht von der Nachrechnung ab (P4 aus dem Export, P2 aus den Rohdaten; mit Pfad, z. B. `majoritySide.left.count`) |
| `majority_side_sum` | `left.count + right.count + even.count` ist nicht `counted`, oder `counted` ist nicht `totals.counted` |
| `majority_side_index` | `legislatures[].majoritySide` im Index weicht vom Legislaturbericht ab, fehlt, oder steht im Eintrag ohne Legislaturbericht |
| `majority_side_rule` | `majority_side` in den Regeln anders, als die Methode es beschreibt: nicht nachrechenbar |
| `scope_sum` | auch `majoritySide.<seite>.count`: Legislatur ≠ Summe der Sessionen |

Zeitpunkt der letzten Abstimmung (`lastVoteAt`, Regeln ab 0.16.0, `last_vote.py`): Grundlage ist
allein `docs/methode.md`, Abschnitt «Grundsätze». Nur Sessionsberichte: letzte Abstimmung nach
grösstem `start` als Text, dann grösster `id` als Zahl (auch gefiltert und ohne Geschäft), Wert
= die ersten 19 Zeichen von `start` mit dem Offset von Europe/Zurich (doppelte Ortszeit: die
frühere, fehlende: Offset vor der Umstellung, `fold=0`). P4 aus `votes` des Exports, P2 aus dem
Snapshot der Session. Fehlt das Feld ab Regeln 0.16.0, ist das ein Fehler (`missing_field`),
sonst ein Hinweis (`not_in_export`). In Legislatur und Sachbereich meldet es das Schema
(`schema_unknown_key`), die Kopie in der Kopfdatei `head_mismatch`.

| Kennung | Befund |
|---|---|
| `last_vote_at_mismatch` | `lastVoteAt` weicht von der Nachrechnung ab (P4 aus dem Export, P2 aus den Rohdaten) |
| `last_vote_at_position` | `lastVoteAt` steht nicht direkt nach `sittingDays` |
| `last_vote_at_offset` | `start` der letzten Abstimmung trägt selbst einen Offset (die Pipeline müsste abbrechen) |
| `last_vote_at_input` | `start` oder `id` einer Abstimmung nicht lesbar, nicht nachrechenbar |

Abstimmungstyp (`voteType`, `byVoteType`, Regeln ab 0.17.0): Grundlage ist allein
`docs/methode.md`, Abschnitt «Keine Gewichte». P2 rechnet den Typ jeder Abstimmung aus dem
Snapshot in drei Schritten: Gegenstand (`subject` der deutschen Antwort, ohne Leerraum am Rand,
`str.lower`, Muster aus `vote_types` mit `re.search` in der Reihenfolge der Datei), sonst, nur
wenn die Abstimmung keinem Entwurf mit eigener Nummer gilt (`draft` fehlt oder null,
`draft.number` null oder 0, unverändert aus der deutschen Antwort), die Abkürzung des
Geschäftstyps (`business.type.abbreviation`, genau verglichen) in einer Liste von
`vote_types_by_business_type` (erste passende Liste der Datei, zurzeit nur `proposal`), sonst
`detail` (auch Artikel eines Entwurfs mit Nummer 1 oder höher zu einer Standesinitiative). Regeln ohne `vote_types_by_business_type` (vor 0.17.0) kennen den zweiten
Schritt nicht. P4 prüft ohne Rohdaten, dass jeder Typ einer der Regeln ist und `byVoteType`
genau die gezählten Abstimmungen jedes Typs zählt. In den Stationen der Schalen tragen
`final`, `overall` und `proposal` die Positionen `groups` (`business_shard_mismatch`).

| Kennung | Befund |
|---|---|
| `vote_type_value` | `voteType` einer Abstimmung oder Schlüssel in `byVoteType` ist kein Typ der Regeln (`vote_types`, `vote_types_by_business_type`, `detail`) |
| `by_type_votes` | `byVoteType.<typ>.votes` oder `.cross` passt nicht zu den gezählten Abstimmungen dieses Typs in `votes` (auch: Typ ohne gezählte Abstimmung) |
| `by_type_sum` | Summe über `byVoteType` ist nicht `totals.counted` |
| `case_business_type` | Referenzfall: Geschäftstyp im Fall weicht von den Rohdaten ab |
| `case_draft_number` | Referenzfall: Entwurfsnummer (`draft_number`) im Fall weicht von den Rohdaten ab |

Index pro Rat (Supervision BV1, `index.py`): Auswahl und Startseite lesen Zahlen aus
`index-<rat>.json` statt aus den Berichten. Jede Angabe dort muss dem Bericht gleichen, aus dem
sie stammt: pro Session Status, gezählte Abstimmungen, Daten, Art und Achsengrundlage; für die
Legislatur Status, Anzahl, Muster ohne Band, Abdeckung, `other` mit `maxCount`, `headline` mit
`tie` und `coverage` (Pflicht, sonst stünde «am häufigsten» womöglich falsch) und
`perSession`; pro amtlichem Sachbereich die gezählten Abstimmungen jedes Berichts; `minVotes` und `minGroupSize` gegen die
Regeln. Index-Dateien kommen aus `--export` und `--release-dir`. Nicht mitgeprüfte Berichte
(Session-Release mit nur `bilanz.json`) ergeben einen Hinweis, ein älterer Index ohne Muster
eine Warnung.

Schema des Exports (P4, `export_schema.py`, `schema/export.json`): Allowlist der
Exportschlüssel. Das Schema nennt für Sessionsbericht, Legislatur, Sachbereich, Kopfdatei
(Bericht ohne `heads.without`), `index-<rat>.json`, die Sessionsliste `index.json`
(`sessionIndex`, nur mit ihrem Ordner, nicht mit `--latest-session`; geprüft wird die Form, nicht
der Inhalt gegen die Berichte) und die Dateien beider Räte (Arten `sessionBoth`,
`legislatureBoth`, `businessShard`, `search`, `stories`, `stand` und `openBusinesses`, streng,
wenn ein Sessionsbericht des Ordners mit den aktuellen Regeln rechnet) die Pflichtfelder
(`required`) und die erlaubten Felder (`optional`) auf oberster Ebene und in den verschachtelten
Objekten (u. a. `source`, `groups[]`, `votes[]`, `businesses{}`, `patterns`, `Scale`,
`headline`), je mit Typ
(`string`, `number`, `boolean`, `null`, `object`, `array`, Listen `[]X`, Zuordnungen `{}X`,
Varianten `A|B`). Grundlage sind `web/src/data/types.ts` und echte Exporte; wo der Export mehr
hat als `types.ts`, gilt der Export (die Fälle stehen in `KNOWN`, siehe unten).
Felder, die `types.ts` als optional führt, die der aktuelle Regelstand aber immer schreibt
(`patterns`, `headline`, `displayOrder`, `updates` u. a.), sind Pflicht.

Abgleich mit `types.ts` (`tests/test_checks_schema.py`, Leser in `tests/ts_contract.py`): Jede
Dateiart ausser `openBusinesses` (die Website liest sie nicht) wird auf jeder Ebene verglichen:
Feldnamen, Pflicht oder optional, Grundtyp samt `null`. Begründete Abweichungen stehen in `KNOWN` und
`OPTIONAL_FOR_OLDER_EXPORTS`; der Vergleich ist genau, auch ein überholter Eintrag macht den Test
rot. Ein neuer Typ, eine neue Dateiart oder ein Objekt, das nirgends verglichen wird, ebenso. Der
Leser kennt nur die TypeScript-Formen, die `types.ts` braucht, und bricht bei jeder anderen ab.
Das Schema kennt für die Karten der Stories nur ein gemeinsames Objekt. Welche Felder zu welcher
Karte gehören, steht darum in `CARD_FIELDS`, verglichen mit `types.ts` und mit den Karten, die
`stories.py` nachrechnet. Die Spalten einer Zeile im Suchindex (die Website liest nach Position)
stehen mit Typ in `SEARCH_COLUMNS`, verglichen mit `types.ts` und `COLUMNS` in `search.py`.
Nicht verglichen: Werte fester Listen (`'yes' | 'no'`; das Schema führt sie als `string`; nur
`kind` wird geprüft) und vertauschte Spalten mit gleichem Typ (`number`, `title`, `type`), weil
das Tupel in `types.ts` keine Namen trägt.

| Kennung | Befund |
|---|---|
| `schema_missing_key` | Pflichtfeld fehlt |
| `schema_unknown_key` | Schlüssel steht nicht im Schema: neues Feld erst ins Schema (Version erhöhen) |
| `schema_type` | Typ weicht ab, z. B. Zahl als Text |
| `schema_person_key` | Schlüssel mit Personenbezug (`personKeys.patterns`, z. B. `lastName`, `memberId`, `councillor`, in allen Schreibweisen), an jeder Stelle, auch in `source.rules` und als Schlüssel einer Zuordnung |

Hat der Export den Regelstand von `config/rules.yaml`, sind das Fehler, bei älterem Regelstand
Hinweise (wie `missing_field`). Der Index trägt keinen Regelstand: Er wird streng geprüft, wenn
ein mitgeprüfter Bericht desselben Rats mit den aktuellen Regeln rechnet. `schema_person_key`
ist immer ein Fehler; Ausnahmen nur mit Pfad unter `personKeys.allowed` (reine Anzahlen:
`excludedGroups[].members`, `source.rules.group_position.min_members`). Anders als
`person_key` meldet das Schema auch Schlüssel mit Anzahlen als Wert und prüft Kopf- und
Indexdateien. Gleiche Befunde in Listen werden pro Schema-Pfad einmal gemeldet, mit Anzahl
(`votes[].extra (4×)`). Die Version des Schemas steht im Prüfbericht.

Kaputte Dateien (`verify.py` `run` und `report_skipped`, `export_schema.py` `SchemaBlocks`): Das
Schema läuft vor allen anderen Prüfungen. Hat ein Bericht oder Index mit aktuellem Regelstand
einen `schema_type`-Befund, oder fehlt ein Kernfeld oder hat den falschen Typ (`CORE`: beim
Bericht `id`, `kind`, `council`, `source`, `votes`, `totals`, `groups`, beim Index `council`,
`legislatures`, `topics`; auch eine Datei, die kein Objekt ist), fallen alle weiteren Prüfungen
genau dieser Datei weg: Nachrechnung, Invarianten, Muster, Seite der Mehrheit, Texte, Kopfdatei,
Index und Legislatur gleich Summe für diesen Bericht, beim Index der Abgleich mit den Berichten.
Fehlt ein anderes Pflichtfeld (z. B. `headline`), laufen die Prüfungen weiter (`missing_field`).
Liegt ein übersprungener Bericht in einem Ordner mit Dateien beider Räte, werden diese, der
Suchindex und die Stories des Ordners nicht nachgerechnet (das Schema prüft sie weiter). Verweise
des Index auf übersprungene Berichte ergeben `index_not_checked`, fehlende Sessionen der
Legislatur `scope_sessions_missing`. Eine Datei mit dem Namen eines Berichts (`<rat>-….json`),
die kein Bericht ist (ohne `votes` oder `totals`, kein Objekt), fällt nicht mehr still weg,
sondern geht unter ihrem Dateinamen durch das Schema. Bricht eine Prüfung trotzdem an einer
unerwarteten Struktur ab (z. B. älterer Regelstand, bei dem das Schema nur Hinweise gibt), wird
das ein Fehler statt eines Tracebacks, und die übrigen Dateien werden weiter geprüft.

| Kennung | Befund |
|---|---|
| `checks_skipped` | Datei übersprungen, mit Pfad und Typ des ersten sperrenden Schemabefunds (`nr-5216: totals.counted`, erwartet `number`, im Export `string`) und der Liste, was nicht lief; auch pro Ordner, dessen Dateien beider Räte darum nicht nachgerechnet werden. Hinweis, wenn das Schema den Befund als Fehler meldet; Fehler, wenn er nur ein Hinweis ist (älterer oder nicht lesbarer Regelstand), damit das Überspringen den Bericht nie grün macht. Steht auch in der Konsole |
| `check_aborted` | Prüfung an einer unerwarteten Struktur abgebrochen (TypeError, KeyError, AttributeError, ValueError, IndexError, ArithmeticError), mit Prüfcode und Zeile, z. B. `TypeError in invariants.py:238` |

## Unlesbare Dateien (`files.py`)

Eine abgeschnittene, leere oder sonst kaputte JSON-Datei beendet den Lauf nicht mehr mit einem
Traceback. Alle Module lesen Export und Rohdaten über `files.py`. Die Datei wird zum harten
Befund, der Rest wird weiter geprüft, Prüfbericht und Textbefunde werden geschrieben, Exit 1.
Der Befund hat nie ein Ziel: `onlyTexts` ist falsch, ein zweiter Export mit `--withhold-texts`
läuft nicht. Gemeldet werden Pfad und Grund (leere Datei, kein UTF-8, kein gültiges JSON mit Zeile
und Spalte, Lesefehler), nie der Inhalt.

- Bericht: fällt wie ein übersprungener Bericht aus allen Prüfungen, samt Kopfdatei und den
  Dateien beider Räte des Ordners (`checks_skipped`).
- Kopfdatei, Index, Datei beider Räte, Suchindex, Stories, Stand, Schale: Nur diese Datei fällt
  weg, sie gilt nicht zusätzlich als fehlend.
- `<rat>-leg<n>-open.json`: Die Dateien beider Räte des Ordners werden nicht nachgerechnet
  (`checks_skipped`), weil `status`, `drafts` und `stand` daraus stammen.
- Rohdaten: Ist eine Datei eines Snapshots nicht lesbar (auch eine, die keine Rechnung braucht),
  wird der ganze Snapshot übersprungen und kein Bericht nachgerechnet, dessen Achsengrundlage ihn
  enthält (`checks_skipped` je Bericht). Die Invarianten ohne Rohdaten laufen weiter.
- Ausnahme nach `docs/methode.md`: Rohdateien offener Geschäfte (`businesses_leg<n>`). Ein Geschäft
  mit unlesbarer Rohdatei fehlt im Export, das bleibt der Hinweis `open_unreadable`.
- `checks texts`: unlesbare Rohdatei oder Rohdaten mit falscher Form ergeben Exit 2 (nicht prüfbar), nie einen Befund am Text.
- `--latest-session` liest die übersprungenen Dateien nicht, sie stören dort nicht.
- Eigene Dateien im Repo (`config/`, `schema/export.json`) brechen den Lauf weiter hart ab.

| Kennung | Befund |
|---|---|
| `file_unreadable` | Datei nicht lesbar, nicht geprüft (Pfad; Grund als Ist). Pro Datei einmal, pro Snapshot höchstens 20 |
| `snapshot_unreadable` | Rohdaten-Snapshot nicht prüfbar, übersprungen (Anzahl unlesbarer Dateien als Ist) |

YAML der KI-Texte (`content/`) liest `files.parse_yaml` mit `yaml.CSafeLoader`, ohne libyaml mit
`yaml.SafeLoader`.

## Achsengrundlage, Sitze und kleine Sessionen

Mindestgrösse der Fraktionen (`group_position.min_members`) und Sitze kommen aus der letzten
Session der Achsengrundlage (bei eigener Achse der Session selbst), nicht aus der ganzen
Legislatur (`recompute.group_members`, `seats_at_last_vote`). Fraktionen ohne Einzelstimme in
dieser Session stehen nicht in `excludedGroups`. Letzte Abstimmung: grösstes `start`, dann
grösste `id` als Zahl (`recompute.vote_order`, dieselbe Ordnung für die Abstimmungen eines
Ausschnitts). Sessionen ohne oder mit wenigen gezählten Abstimmungen prüft die Nachrechnung
ohne Abbruch: alle Anzahlen, unter `filter.min_counted_votes` kein Anteil und kein Band; ohne
Einzelstimmen in der letzten Session bleibt keine Fraktion (`tests/test_checks_small.py`, die
Tests mit abgeleiteten echten Berichten laufen nur mit lokalen Exporten und Rohdaten).

## Unabhängigkeit

`checks/` importiert nichts aus `pipeline/` (ein Test prüft das). Die Regeln kommen aus
`config/rules.yaml`, die Sitzzahlen aus `config/councils.yaml`, die Quellfelder der KI-Texte
aus `config/texts.yaml`, die Themenfelder aus `config/topics.yaml`. So fällt ein Fehler in der
Pipeline nicht in beiden Rechnungen gleich aus. Wer eine Regel in `pipeline/` ändert, muss
sie auch hier nachziehen; die Tests in `tests/test_checks_pipeline.py` zeigen jede Abweichung.

## Toleranzen

In `config/checks.yaml`, mit eigener Version. Sie ändern keine Kennzahl, nur wie streng
verglichen wird: Anteile 0,0001 (der Export rundet auf 4 Stellen), Achse 0,001, Bootstrap
0,07 (zwei unabhängige Zufallsstichproben).

## Referenzfälle

`reference/cases.yaml` enthält elf echte Abstimmungen (zehn der Wintersession 2026, eine der
Herbstsession 2026), je ein Grenzfall (genau 50 %, gespaltene Fraktion, qualifiziertes Mehr,
Enthaltung einer ganzen Fraktion, kleine Fraktion, Fraktionslose, fast einstimmig,
Abstimmungstyp über den Geschäftstyp, Artikel eines Entwurfs zu einer Standesinitiative).
`business_type` und `draft_number` eines Falls werden mit den Rohdaten verglichen
(`case_business_type`, `case_draft_number`), sobald der Snapshot der Session geladen ist. Bevor ein Fall als geprüft gilt,
vergleicht ein Mensch die Zahlen mit dem amtlichen Abstimmungsprotokoll auf parlament.ch und
trägt Name und Datum unter `checked_by` ein. Bis dahin meldet der Bericht eine Warnung.

## In CI

- `ci.yml`: Die Tests (`tests/test_checks_*.py`) laufen mit pytest, auch Negativtests mit
  absichtlich verfälschten Exporten und Rohdaten. Ein Test rechnet denselben Snapshot zweimal
  in getrennten Prozessen (anderer Hash-Seed, andere Zahl Threads) und verlangt denselben
  Export: Eine zufällige Reihenfolge fällt so auf, bevor sie als Änderung zwischen zwei
  Releases erscheint.
- `checks.yml`: prüft den neusten Release jedes Rats mit dem aktuellen Prüfcode. Läuft bei
  Änderungen an `checks/` und `config/` und von Hand (wahlweise mit einem Release-Tag).
  Session-Release (`daten-<rat>-<id>-…`): `bilanz.json`. Legislatur-Release aus `build`
  (`daten-<rat>-leg<n>-…`): alle Berichte aus `berichte.tar.gz` (Sessionen, Legislatur,
  Sachbereiche), mit den Rohdaten aller Sessionen aus `rohdaten.tar.gz`.
- `pipeline.yml`: prüft nach `run` und `build` den frischen Export. Der Bericht steht in der
  Zusammenfassung des Laufs, bei einem Fehler auch im Artefakt `diagnose-<rat>`.

`ci.yml` bricht bei einem fehlgeschlagenen Test ab. `checks.yml` und Läufe von Hand melden ein
Nichtbestehen als Warnung. Im Zeitplan sperrt ein Fehler Release und Upload (E-P12): Online
bleibt der letzte gute Stand.

## Kopfdateien

Startseite und Legislaturbilanz laden nur `<id>.head.json`: derselbe Bericht ohne `votes` und `businesses`. checks lädt Kopfdateien nicht als Berichte, sondern vergleicht jede Schlüssel für Schlüssel mit dem gleichnamigen Bericht (P4 `head_mismatch`). Kopf ohne Bericht ist `head_orphan`. Hat ein Export Kopfdateien, braucht jeder Bericht der Art `session` oder `legislature` eine (`head_missing`). Ältere Exporte ohne Kopfdateien bestehen ohne Meldung.

## Dateien beider Räte

`monitor combine` fasst beim Bau der Website die Sessions- und Legislaturberichte beider Räte
zusammen: `session-<id>.json` (Art `sessionBoth`), `legislature-<n>.json` (Art
`legislatureBoth`) und die Geschäfte in den Schalen `businesses/<k>.json` (Art `businessShard`). Grundlage der Prüfung (`combined.py`) ist allein `docs/methode.md`,
Abschnitt «Beide Räte zusammen». Aus den Sessionsberichten `<rat>-<id>.json` desselben Ordners
(Rat aus `config/councils.yaml`, Art `session`) wird jede Datei ein zweites Mal ausgerechnet
und Feld für Feld verglichen, Typen streng (`true` ist nicht `1`); Felder, die die Methode
nicht nennt, sind ein Fehler. Geprüft werden alle Zählungen, Paarung und Reihenfolge der
Schlussabstimmungen (natürliche Sortierung), `opposed` pro Abstimmung und Paar, `pattern`
und `filtered` pro Schlussabstimmung als Kopie aus dem Bericht (ohne `pattern` im Bericht null)
mit der Folge der Schlüssel aus der Methode,
`finalsSummary`, Themenfelder mit `items` und `withoutField`, Status und Daten, die Kopien
aus den Berichten, bei den Schalen die Zuordnung `businessId` mod `shards` (64), jede Schale 0
bis 63, jedes Geschäft mit Abstimmung genau einmal, Schlüssel aufsteigend, der jüngste Bericht
für `business` und `source`, Stationen mit Reihenfolge und Inhalt, `groups` nur bei Schluss-
und Gesamtabstimmungen und (ab Regeln 0.17.0) Vorstössen (`proposal`), `groups` und `totals`
pro Rat. In jeder Zuordnung nach Rat steht NR
vor SR.

`legislature-<n>.json` (Abschnitt «Legislatur beider Räte») wird aus den Legislaturberichten
`<rat>-leg<n>.json` (Art `legislature`, nicht die Sachbereiche) und den nachgerechneten
Session-Dateien gerechnet: Kopf ohne `sessionType`, `councils` wie bei der Session, aber aus dem
Legislaturbericht, `businesses` (`both` = in allen Legislaturberichten, 0 mit nur einem),
Themenfelder ohne `items`, `withoutField`, `sessions` (alle Sessionen, deren Berichte
`legislature` = n tragen, aufsteigend; je Kopf, Räte, `businesses`, `finals` und die Liste
`opposed` der Paare, `finalVotes` mit `id`, `pattern`, `filtered` je Paar und Rat aus der
Session-Datei, Schlüssel in der Folge der Methode) und `finalsSummary` als Summe über `sessions`. Eine Datei pro Legislatur
mit Legislaturbericht, keine ohne.

Fehlen die Dateien ganz, ist das kein Fehler: Der Pipeline-Lauf eines Rats prüft ohne
`combine` (Hinweis `combined_absent`, wenn Berichte beider Räte da sind). Sind welche da,
müssen sie vollständig sein: jede Session mit Bericht hat ihre Datei, alle Schalen sind da,
keine Datei ohne Bericht, keine fremde Datei unter `businesses/` (auch keine früheren Formate).
Geprüft wird nur, was als Ordner unter `--export` steht; im schnellen Modus fallen die Dateien
weg. Wo die Methode einen Wert offenlässt (Rückfall ohne Eintrag in `businesses`: `type` und
`source` in der Schale; `number` und `title` von `topBusiness`, wenn der Bericht das Geschäft
nicht in `businesses` führt), wird er nicht verglichen.

| Kennung | Befund |
|---|---|
| `combined_input` | Berichte erfüllen die Voraussetzungen von `combine` nicht (Bericht doppelt, Dateiname passt nicht zu `id` und `council`, Titel, Legislatur, Sessionsart oder Version der Themenfelder einer Session weichen ab, Bericht nicht lesbar; beim Legislaturbericht `legislature` ungleich `<n>`, Titel oder Version der Themenfelder der Legislaturberichte weichen ab) |
| `combined_missing` | Session mit Bericht ohne `session-<id>.json`, Legislatur mit Legislaturbericht ohne `legislature-<n>.json`, oder eine Schale 0 bis 63 fehlt |
| `combined_orphan` | `session-<id>.json` ohne Bericht, `legislature-<n>.json` ohne Legislaturbericht, Datei unter `businesses/`, die keine Schale ist |
| `session_both_mismatch` | Angabe in `session-<id>.json` weicht von der Nachrechnung ab (mit Pfad) |
| `legislature_both_mismatch` | Angabe in `legislature-<n>.json` weicht von der Nachrechnung ab (mit Pfad, Sessionen als `sessions[<id>]`) |
| `legislature_both_sessions` | Sessionen in `legislature-<n>.json` fehlen, sind zu viele oder nicht aufsteigend |
| `session_both_finals` | Paarung (Geschäft, Erlass) oder Reihenfolge der Schlussabstimmungen weicht ab |
| `business_shard_assignment` | Geschäft in falscher Schale, doppelt, fehlt, ohne Abstimmung, Schlüssel nicht aufsteigend |
| `business_shard_mismatch` | Angabe zu einem Geschäft oder Kopf der Schale weicht ab (mit Pfad); ab Regeln 0.18.0 `business.status` und `business.drafts` aus der jüngsten Fassung |
| `business_shard_stations` | Stationen eines Geschäfts fehlen, zu viele oder in anderer Reihenfolge |
| `combined_absent` | Hinweis: Berichte beider Räte, aber keine Dateien beider Räte |
| `combined_not_checked` | Hinweis: Datei beider Räte oder Suchindex einzeln angegeben, nur mit ihrem Ordner prüfbar |

Stand heute (`stand.py`, `combined.py`, methode.md «Stand heute je Vorlage und Vorstoss», ab
Regeln 0.18.0): Regel aus Block `stand` von `config/rules.yaml` je Entwurf nachgerechnet, aus dem
Eintrag des jüngsten Berichts mit `status` und `drafts` der jüngsten Fassung. Verglichen werden
`stand` und `standAsOf` jeder Schale und jede `stand-<sessionId>.json` (Inhalt, Vollständigkeit,
Folge, Format), beide gegen die Nachrechnung, nicht gegeneinander. Pflicht, sobald ein
Sessionsbericht des Ordners den aktuellen Regelstand hat oder eine Datei den Stand schon führt;
sonst (combine vor 0.18.0) ein Hinweis `missing_field`. Eigens nachgerechnet sind auch die
Beratungen pro Rat (`conciliation_after_deliberations`, dann `next` = `conciliation`), das Eintreten
nach einer Ablehnung des anderen Rats (`entry_keys`), überwiesene und danach abgeschriebene oder
erledigte Vorstösse (`closed`) und Erlasse eines einzigen Rats (`single_council_decree`).

| Kennung | Befund |
|---|---|
| `stand_mismatch` | Eintrag in `stand`, `standAsOf` oder Kopf der Datei weicht ab, Geschäft der Session fehlt oder ist zu viel, Feld nicht in der Methode |
| `stand_order` | Schlüssel in anderer Folge, `stand` und `standAsOf` nicht direkt nach `business`, Geschäfte nicht aufsteigend |
| `stand_format` | `stand-<id>.json` nicht im kompakten Format des Suchindex |
| `stand_rules` | Block `stand`: Schlüssel in mehr als einer Klasse oder zugleich unter `procedural_keys` oder `entry_keys` |
| `stand_contradiction` | Hinweis: Geschäfte, bei denen ein Entwurf nach den Beschlüssen offen, amtlich aber erledigt ist (kein Eintrag) |
| `missing_field` | auch: `stand` oder `standAsOf` fehlt |
| `combined_missing` / `combined_orphan` | auch: Session mit Bericht ohne `stand-<id>.json`, Datei ohne Bericht |

Neuere Fassungen offener Geschäfte (`open_businesses.py`, gleicher Abschnitt):
`<rat>-leg<n>-open.json` ist kein Bericht und wird nur als Ordner unter `--export` geprüft, auch
ohne Dateien beider Räte. Immer: Kopf passt zum Dateinamen, Format und Folge, jedes Geschäft steht
in einem Sessionsbericht des Rats und der Legislatur und ist jünger als der jüngste davon,
`source.downloadedAt` ist der späteste Abruf. Mit `--raw`: Auswahl, Abruf, `status` und `drafts`
gegen `<rat>/businesses_leg<n>/<Zeitstempel>/businesses/<id>_<lang>.json` des neusten Ordners (Name
als Zeitpunkt, nie mit Punkt am Anfang); die Prüfsummen dieser Dateien stehen im Prüfbericht. Lässt
sich eine der drei Dateien nicht lesen, muss das Geschäft im Export fehlen.

| Kennung | Befund |
|---|---|
| `open_input` | `id`, `kind`, `council` oder `legislature` passt nicht zum Dateinamen (combine bricht ab) |
| `open_mismatch` | Geschäft fehlt, ist zu viel oder nicht jünger als sein Bericht, Angabe weicht von den Rohdaten ab, `source.downloadedAt` falsch |
| `open_order` | Schlüssel in anderer Folge, Geschäfte nicht aufsteigend |
| `open_format` | Warnung: nicht mit Einrückung ein Leerzeichen geschrieben (Eingabe von `combine`, ändert keine Angabe) |
| `open_snapshot` | Mit Rohdaten: genannter Ordner fehlt, oder `snapshot` ist nicht der neuste (auch null, obwohl es einen gibt) |
| `open_unreadable` | Hinweis: Geschäfte mit fehlender oder nicht lesbarer Rohdatei, im Export ohne neuere Fassung |
| `open_missing` | Legislaturbericht mit aktuellem Regelstand ohne Datei |

Suchindex (`search.py`, methode.md «Suchindex»): Pro Sprache de, fr, it eine Datei
`search-<lang>.json`, nachgerechnet aus denselben Sessionsberichten über alle Sessionen des
Ordners. Geprüft werden Kopf (`id`, `kind`, `lang`), `source` und `sessions` pro Rat (jüngster
Bericht des Rats, bei gleichem Abruf die höhere Session-ID), `topicFieldsVersion` (verschiedene
Versionen im Ordner sind `combined_input`), `topicFields` mit der Bezeichnung in der Sprache aus
dem jüngsten Bericht über beide Räte, `columns` und jede Zeile: Menge und Folge der Geschäfte,
`number`, `title`, `type` und `topicFields` aus dem jüngsten Bericht mit Abstimmungen zum
Geschäft (fehlende Sprache null, kein Ersatz), `votes` pro Bericht mit allen Abstimmungen (auch
gefilterte, nie 0) und `last`. Felder ausserhalb der Methode (z. B. `author`) und zusätzliche
Spalten sind Fehler. Dazu die Reihenfolge der Schlüssel, das Format ohne Einrückung und die
Summe von `votes` gegen `totals.<rat>.votes` der Schale. Sind Dateien beider Räte da, müssen
genau die drei Sprachen da sein. Der Lauf meldet die geprüften Dateien in der Konsole und im
Prüfbericht (`combined`). Fehlt der Eintrag in `businesses` des jüngsten Berichts (combine bricht
dann ab), werden `number`, `title`, `type` und `topicFields` der Zeile nicht verglichen.

| Kennung | Befund |
|---|---|
| `search_missing` | Dateien beider Räte da, aber `search-de.json`, `search-fr.json` oder `search-it.json` fehlt |
| `search_orphan` | Suchindex in einer anderen Sprache (`search-<xx>.json`) |
| `search_mismatch` | Angabe im Kopf oder in einer Zeile weicht ab, Feld oder Spalte nicht in der Methode (mit Pfad) |
| `search_rows` | Geschäft fehlt, ohne Abstimmung, doppelt, Zeilen nicht nach `businessId` aufsteigend, Zeile ohne Zahl als ID |
| `search_order` | Schlüssel in anderer Reihenfolge (Kopf, `source`, `sessions`, `votes` nach Session-ID, NR vor SR) |
| `search_format` | Nicht kompakt geschrieben (Einrückung, Leerzeichen, `\u`-Folgen, Zeilenumbruch am Ende) |
| `search_totals` | Summe von `votes` ungleich der Summe von `totals.<rat>.votes` in der Schale |

Session-Stories (`stories.py`, methode.md «Session-Stories», Regeln ab 0.15.0): Pro Session
mit Berichten, die alle `sittingDays` (Liste) und `councilSeats.total` haben, eine Datei
`stories-<id>.json`, nachgerechnet aus denselben Sessionsberichten mit den Werten aus
`config/rules.yaml` (`stories`: `quiet_below`, `decision_classes`, `motion_types`,
`yes_means_adopt`, `yes_means_reject`, `yes_means_adopt_text`, `yes_means_reject_text`,
`kind_weights`, `effort_weight`, `effort_cap`,
`contested_weight`, `max_decisions`, `max_also`, `max_session_decisions`; dazu `scale.digits`).
`stories.min_day_cards` gilt nur bis 0.14.0 und wird nicht mehr gelesen; ältere Stories-Dateien
(Kartentypen `topics`, `votes`, `closest` usw.) prüft dieser Stand nicht mehr, sie weichen schon
im Kopf ab. Geprüft werden Kopf (mit `rulesVersion` und `rules` gegen `config/rules.yaml`), Räte
mit Sitzen in der Fraktionsfolge und `other`, Folge der Stapel (neuster Tag zuerst, dann
«bisher») und pro Stapel Auswahl und Folge der Karten. Pro Tag und Rat werden die Kandidaten
(Geschäft mit Abstimmung am Tag, je Entwurf aus `businesses[<id>].drafts`) nachgerechnet:
Entwurf einer Abstimmung (`draft.number` als Text), massgebliche Abstimmung (final, sonst
overall, bei Vorstössen die letzte des Tages), Klasse aus dem letzten amtlichen Beschluss des
Rats am Tag (`decision.key`, nie `name`), sonst nach Abstimmung (Gesamt- oder
Schlussabstimmung, bei Vorstössen mit genau einem Entwurf die letzte des Tages; Klasse aus
`outcome` und Ja-Bedeutung, ohne Ja-Bedeutung kein Kandidat), `nextStep`, `contested`, Art und
Punkte exakt als Bruch. Ja-Bedeutung aus `meaningYes` de und fr in Vergleichsform (Leerraumfolgen
als ein Leerzeichen, ohne Rand, casefold): letzte Klammer am Ende, bei Gesamt- und
Schlussabstimmungen ersatzweise der Text davor bzw. der ganze Text (`*_text`-Listen); genau eine
Bedeutung über beide Sprachen, sonst null. Sie steht als `yesMeans` auf `decision` und in
`alsoDecided`, auch bei `basis` `official`.
Daraus Rangfolge, Hauptentscheide (wählbar, «Rat wechselt ab»), `overview` mit `headlines`,
`decision`, `wholeDay` (Rat regulär ohne Hauptentscheid, knappste gezählte Abstimmung),
`alsoDecided` (erste `max_also`, NR vor SR), `pattern` (häufigste Mehrheit bisher mit Anteil,
Gleichstand, Band und `other`) und im Stapel «bisher» `sessionDecisions` mit `status`. Karten
stehen im Pfad als `cards[<typ>/<ausschnitt>]`, `decision` mit Rat, Geschäft und Entwurf
(`cards[decision/day/nr/20260023/9]`). Im Abstimmungsobjekt `groups`, `seatsWithoutGroup`,
`groupSumsMatch` und `against`. Abstimmungen ohne Geschäft zählen nirgends. Dazu Reihenfolge der
Schlüssel und Format (Einrückung ein Leerzeichen). Das Schema ist streng, wenn `rulesVersion` der
Datei der aktuelle Regelstand ist. Fehlt `drafts` in einem Eintrag, gilt die Liste als leer.

Entwürfe und Ratsbeschlüsse (`drafts.py`, methode.md «Entwürfe und Ratsbeschlüsse im
Sessionsbericht», P1, nur mit `--raw`): `businesses[<id>].drafts` jedes Sessionsberichts gegen
`businesses/<id>_<lang>.json` seines eigenen Snapshots: Folge der deutschen Rohdaten, `number`
und `title` unverändert (fr und it nur an derselben Stelle mit derselben Nummer), `firstCouncil`
aus de, nur Beschlüsse `COUNCIL` mit Rat über `council.key`, Name je Sprache nur bei gleichem
Datum, Rat und Schlüssel an derselben Stelle, geordnet nach Datum (stabil). Legislatur und
Sachbereich nicht: die Methode nennt dafür keinen Snapshot.

| Kennung | Befund |
|---|---|
| `drafts_mismatch` | Entwurf oder Beschluss weicht von den Rohdaten ab, fehlt, ist zu viel, Feld ausserhalb der Methode oder Schlüssel in anderer Reihenfolge (mit Pfad) |
| `drafts_raw_missing` | Warnung: Geschäft ohne deutsche Rohdatei im Snapshot |
| `missing_field` | auch: `drafts` fehlt in einem Bericht mit aktuellem Regelstand |

| Kennung | Befund |
|---|---|
| `stories_mismatch` | Angabe im Kopf, in einem Rat, einem Stapel oder einer Karte weicht ab, oder ein Feld steht nicht in der Methode (mit Pfad, Karten wie oben) |
| `stories_cards` | Auswahl oder Reihenfolge der Karten eines Stapels weicht ab (auch Hauptentscheide und ihre Folge) |
| `stories_stacks` | Stapel fehlen, sind zu viele oder in anderer Reihenfolge |
| `stories_order` | Schlüssel in anderer Reihenfolge als in der Methode |
| `stories_format` | Nicht im Format von `session-<id>.json` geschrieben |
| `stories_forbidden` | Bedeutungstext (`meaningYes`, `meaningNo`) oder Schlüssel mit Personenbezug (`personKeys`), an jeder Stelle |
| `stories_input` | Datei da, obwohl combine abbrechen müsste (Tag einer Abstimmung nicht in `sittingDays`, Geschäft ohne Eintrag mit Nummer, unbekanntes Themenfeld) |
| `combined_missing` / `combined_orphan` | auch: Session mit passenden Berichten ohne Stories, Stories ohne passende Berichte |

Pro Datei und Kennung stehen höchstens 20 Abweichungen im Bericht, dazu eine Zeile mit der
Anzahl. Laufzeit über den Release leg52 beider Räte ohne Rohdaten: rund 1 s zusätzlich
(insgesamt rund 8 s).

## Dringlichkeit in beiden Räten

Hinweis über beide Räte (`urgency.py`, `config/checks.yaml` 1.4.0 `urgency_hint`, Regeln ab
0.19.0). Eine Dringlichkeitsklausel stimmen beide Räte ab. Hat ein Geschäft in einem Rat eine
Abstimmung, die nach `outcome.qualified_patterns` das qualifizierte Mehr verlangt (methode.md
«Ergebnis einer Abstimmung», selbst gerechnet, nicht `qualifiedMajority` des Exports) und deren
Gegenstand ein Muster aus `urgency_hint.patterns` trägt (die Muster der Dringlichkeit, ohne
Ausgabenbremse; gleich gesucht), und im anderen Rat in derselben Legislatur Abstimmungen, aber
keine solche, ist das eine **Warnung**: Vermutlich hat die Klausel dort einen Wortlaut, den die
Muster nicht erkennen, und ihr Ergebnis wäre mit einfachem Mehr gerechnet (so SR 10530
«Abstimmung über die Dringlichkeit (Art. 4)» zu 25.062 vor Regeln 0.19.0). Die Warnung sperrt
nichts und ändert keine Zahl; von Hand ansehen und, wenn nötig, die Muster in `config/rules.yaml`
ergänzen (Regeländerung). Grundlage sind alle Sessionsberichte des Laufs (Art `session`,
`council`, `legislature`, je Abstimmung `businessId` und `subject.de` als Gegenstand der
deutschen Antwort; mit `--raw` gleicht P2 ihn mit den Rohdaten ab). Mit `--rules-from-export`
die Muster aus `source.rules` jedes Berichts. Nicht im schnellen Modus (`--latest-session`):
Die Abstimmungen anderer Sessionen fehlen dort. Wird nur ein Teil der Sessionen geprüft (ein
Release einer Session), kann die Klausel des anderen Rats in einer fehlenden Session liegen.
Referenzfälle dazu: R12 (SR 10530, qualifiziert, Quorum 24, 34 Ja) und R13 (NR 33667, «Dringliche
…» im Titel eines Entwurfs, nicht qualifiziert).

| Kennung | Befund |
|---|---|
| `urgency_other_council` | Warnung: Geschäft mit erkannter Dringlichkeit (qualifiziertes Mehr) nur in einem Rat, im anderen Rat derselben Legislatur Abstimmungen, aber keine erkannte (mit Geschäftsnummer, beiden Räten und den Abstimmungen) |
