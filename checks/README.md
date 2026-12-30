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
- `--require-raw`: Fehlen die Rohdaten oder der Legislaturbericht einer früheren Legislatur, ist das
  ein Fehler statt einer Warnung (`previous_not_recomputed`). Setzt `deploy.yml` vor dem Upload; im
  Datenlauf eines Rats nicht setzen. Nur mit `--raw`.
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

### Kennungen

Jeder Befund trägt eine Kennung. Alle Kennungen mit erlaubten Schweregraden und Bedeutung stehen
im Register `codes.py`, nicht hier:

```sh
uv run python -m checks codes                   # alle
uv run python -m checks codes vorlagen_ text_   # nur mit diesen Anfängen
```

Schweregrade: **Fehler** (`error`, Zahl falsch oder Regel verletzt), **Warnung** (`warning`, von
Hand ansehen), **Hinweis** (`info`, zur Kenntnis, z. B. Vakanz oder ein Feld, das ein älterer Export
noch nicht hat). `<Kennung>_more` ist die Sammelzeile «weitere Abweichungen».

`tests/test_checks_codes.py` vergleicht das Register mit dem Prüfcode in beide Richtungen, samt
Schweregraden. Zur Laufzeit wird es bewusst nicht durchgesetzt: Eine vergessene Beschreibung macht
keine Zahl falsch und soll keine Veröffentlichung sperren.

### Textbefunde und zurückgehaltene Texte (Entscheid E1, Massnahme M2)

Ein Befund in einem einzigen KI-Text sperrt nur diesen Text, ein Fehler in den Zahlen bleibt eine
harte Sperre (`withhold.py`). Ablauf, Format der Liste, Form der Vermerke und Nachrechnung:
`docs/texte.md`, «Zurückgehalten von checks». Welche Kennungen zählen: `text_findings` in
`config/checks.yaml`.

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

- Textbefund ist ein Fehler, dessen Code unter `text_findings` steht und den die Prüfung einem
  Geschäft (ID) und einer Textart zuordnet (`Finding.target`, im Prüfbericht `target`). Jeder andere
  Fehler ist hart, auch einer dieser Codes ohne Ziel: Zahlen, Schema, Form der Texte, Wiedergabe der
  Datei, Status und Vermerke. Bei Kurzbeschrieben zu Vorlagen (Ziel `kind` `vorlagen`, ohne Sprache,
  ganzes Feld) zählen auch Form und Wiedergabe der Datei; hart bleiben `vorlagen_scope`,
  Schemabefunde und die Vermerke.
- Die ID ist der Schlüssel unter `businesses` als ganze Zahl > 0; trägt der Eintrag eine andere
  `id`, gibt es kein Ziel.
- `text_withheld` hat nur dann ein Ziel, wenn eine erschienene Textart nach Datei und Freigaberegel
  gesperrt sein müsste, nicht bei der Sperre ohne KI-Prüfung an `checks.aiCheck`.
- Die Liste von `--text-findings` ist geordnet nach Geschäft, Textart, Sprache (null zuerst) und
  Code, ohne Wiederholung (derselbe Text steht in mehreren Berichten). Sie wird immer geschrieben, im
  grünen Lauf als `[]`; bei Exit 1 nur zur Auskunft (kein zweiter Export). Ob jeder Fehler ein
  Textbefund ist, sagen der Exit-Code (3) und `text_findings.onlyTexts` im Prüfbericht.
- Ein Vermerk ohne Befund ist im Lauf ohne `--withhold-texts` kein Fehler: Der Befund lag im ersten
  Lauf vor. Ohne `fileHash` (Export vor 0.17.0) entschuldigt ein Vermerk keine fehlende KI-Prüfung.
- Mit `--withhold-texts` muss jeder Vermerk durch Einträge der Liste mit derselben ID und Textart
  gedeckt sein, mit genau deren Codes; die Sprache zählt nicht. Die einfache Sprache, die Regel 8
  wegen der zurückgehaltenen Zusammenfassung sperrt, steht nur unter `checks.withheld`; im Vermerk
  ohne Eintrag der Liste ist sie ein Fehler. Umgekehrt ist ein Eintrag ohne Vermerk kein Befund (die
  Pipeline sperrte die Textart schon selbst, oder der Bericht führt das Geschäft nicht).
- Ist die Liste ungültig (`text_withhold_list`), entfällt dieser Abgleich, damit kein Folgefehler
  entsteht. `text_withheld_unlisted` ist nie ein Textbefund: Die Pipeline hat mehr oder anderes
  zurückgehalten, als die Liste verlangt.

### KI-Texte ohne Export (`checks texts`, Massnahme M1)

```sh
# Textdateien vor dem Commit gegen die Rohdaten prüfen (Standard: alle unter content/businesses/)
uv run python -m checks texts --raw data/raw [--files content/businesses/20254413.yaml …] \
  [--json befunde.json]
```

Prüft `content/businesses/<id>.yaml` ohne Export mit denselben Funktionen wie `verify`, damit ein
Text, der den Datenlauf rot machen würde, gar nicht erst nach `main` kommt: Zitate gegen **jeden**
Snapshot unter `--raw`, der das Geschäft führt (auch ältere Sessionen führen den Text), die Form der
Textarten, die erscheinen, und Namen von Ratsmitgliedern (nur Warnung). Einzelheiten und Gründe im
Kopf von `text_files.py`. Die Warnungen zu Namen stehen nicht in `--json`: Dort hielte `deploy
textbefunde neu` das Geschäft zurück.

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
lesen», dazu `vorlagen_probe`, `models` und `numbers` in `config/texts.yaml`. Läuft in jedem `verify`
nach allen Berichten. Was geprüft wird, steht im Kopf von `vorlagen.py`. Dazu gilt:

- Derselbe Eintrag in mehreren Sessionsberichten wird einmal geprüft; die Schalen
  `businesses/<k>.json` übernehmen ihn aus dem jüngsten Bericht (`business_shard_mismatch`).
- Voller Vergleich mit der Datei nur, wenn `fileHash` ihr Hash ist. Sonst nur der Hinweis
  `vorlagen_file_not_compared` und die Prüfungen, die der Export allein erlaubt. Fehlt dem Bericht
  das Feld, ist das nur eine Warnung (`vorlagen_missing`): Ohne `fileHash` ist nicht zu entscheiden,
  ob die Datei neuer ist als der Export.
- Der Tag einer Debatte (`vorlagen_debate_day`) wird nur beurteilt, wenn alle Sessionen, in denen
  dieser Rat zum Geschäft abstimmte, im Lauf sind. Debatten ohne Rat und Tag (ältere Exporte) sind
  kein Befund.
- Für ein zurückgehaltenes Geschäft (Vermerk im Export oder Eintrag der Liste) sind
  `vorlagen_file_form` nur Warnungen und `vorlagen_missing` entfällt: Die Datei erreicht die Seite
  nicht, und der zweite Lauf soll grün werden können. Ein Vermerk ohne Liste ist kein Fehler.
- **Nicht prüfbar:** ob ein Belegzitat wörtlich im Amtlichen Bulletin, im Entwurf oder in der
  Botschaft (Fedlex) steht. Diese Quellen sind nicht Teil der Rohdaten von ws.parl.ch, und
  `checks` ruft nichts ab. Massgebend dafür bleibt die Regel `quote_not_found` im Lauf.

## Prüfungen

| Kennung | Prüfung | Datei |
|---|---|---|
| P1 | Export und Rohdaten an der Quelle: Abstimmungen, Einzelstimmen und amtliche Zählung, jede Abstimmung in genau einer Session, Prüfsummen aller Rohdateien im Bericht; zuständige Kommission, amtliche Sachbereiche, Entwürfe und Ratsbeschlüsse, neuere Fassungen offener Geschäfte, Zitate der KI-Texte | `raw.py`, `businesses.py`, `texts.py`, `topics.py`, `drafts.py`, `open_businesses.py` |
| P2 | Zweite Nachrechnung aus den Rohdaten, für Session, Legislatur und Sachbereich: Fraktionspositionen, Einordnung und Typ jeder Abstimmung, Achse und Zentrum (mit Bootstrap), alle Kennzahlen, Sensitivität, Beispielabstimmung, Kombinationen, Themenfelder, Muster und Massstab, Schlagzeile, Verlauf, Seite der Mehrheit, Status der Session, letzte Abstimmung | `recompute.py`, `compare.py`, `verify.py`, `topics.py`, `patterns.py`, `majority_side.py`, `last_vote.py` |
| P4 | Invarianten ohne Rohdaten: innere Summen, Anteile nur ab Mindestzahl, Sitze, Regelstand, Quelle und Downloaddatum, keine Angaben zu einzelnen Ratsmitgliedern, Legislatur gleich Summe der Sessionen, Kennzeichnung und Freigabe der KI-Texte, Zeitplan `updates.checks`, Release-Tag, Schema; Index, Kopfdateien und alle Dateien beider Räte aus den Berichten nachgerechnet | `invariants.py`, `majority_side.py`, `last_vote.py`, `texts.py`, `vorlagen.py`, `topics.py`, `release.py`, `index.py`, `heads.py`, `combined.py`, `urgency.py`, `stand.py`, `stories.py`, `leg_rules.py`, `empty.py`, `open_businesses.py`, `search.py`, `export_schema.py`, `schema/export.json`, `withhold.py` |
| REF | Referenzfälle: echte Grenzfälle der Regeln, von Hand gegen das amtliche Protokoll zu bestätigen | `reference.py`, `reference/cases.yaml` |

Fehlt einem Export mit dem aktuellen Regelstand ein Feld, ist das ein Fehler (`missing_field`):
Die Seite blendet fehlende Abschnitte aus, statt abzustürzen, und ein solcher Fehler bliebe
sonst unbemerkt. Bei älteren Releases mit anderem Regelstand ist es nur ein Hinweis
(`not_in_export`).

Feste Folge der Fraktionen (E-A17): Führt der Export `displayOrder`, muss jede ausgewertete
Fraktion darin stehen. Folge und Codes kommen nur aus `config/` (`display.group_order`, ab
Regeln 0.14.1 mit den früheren Codes BD, C, CE, M-CEB); im Prüfcode steht kein Fraktionscode,
nur die Fraktionslosen der Schnittstelle (`raw.NO_GROUP`). Codes der Folge ohne Fraktion im
Bericht lösen keinen Befund aus (`tests/test_checks_order.py`). Laufen die gerechneten Seiten
entlang dieser Folge nicht links, Zentrum, rechts (z. B. anderes Zentrum in einem Sachbereich),
meldet die Prüfung eine Warnung (`display_order_sides`): Die Grafik legte sonst eine andere Lage
nahe als die Rechnung.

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
bisher geprüft, mehrere Federführende dort nur als Warnung.

KI-Texte (E-K10, E-K11): Im MVP prüft kein zweites Modell die Texte. Darum muss die
Kennzeichnung stimmen: nie Prüfstatus `fail` im Export; ohne KI-Prüfung Status `warn` mit
`ai_check_missing`; «geprüft» nur mit Datum und geprüften Sprachen; jede Textart in allen drei
Sprachen; Quelle zeigt auf dasselbe Geschäft. Jedes Zitat (`facts[].quote`) muss wörtlich im
amtlichen Feld stehen, das es nennt (Feldpfade aus `config/texts.yaml`, Vergleich ohne Markup
und mit vereinheitlichten Anführungszeichen, Apostrophen, Strichen und Leerraum). Ob ein Satz
sein Zitat richtig wiedergibt, prüft das nicht: Das bleibt Aufgabe des Reviews durch Menschen.

Freigabe der KI-Texte (`texts.py`): Grundlage ist allein `docs/texte.md`, «Für den Export»,
«Freigabe pro Textart» mit «Nachrechnung» (dort die Regeln H(K), O(K, L), A(K), S(K) und Regel 8),
«Freigabe von Hand», «KI-Prüfung pro Textart», «Erzwungene Läufe» und «Herkunft eines Satzes», dazu
`config/texts.yaml`. Wie weit verglichen wird, hängt an `texts.fileHash`, den die Prüfung selbst
rechnet:

- **gleich der Datei**: voller Vergleich (Sätze, Befunde fail, Ablehnung, KI-Prüfung, Regel 8,
  `review.kinds` samt `written` und `translator`, Status). Eine gesperrte Textart ohne KI-Prüfung
  braucht einen der Gründe der Doku, sonst ist sie ein Fehler, mit und ohne Rohdaten gleich.
- **fehlt** (Export vor 0.17.0): nur wenn die Sätze die der Datei sind, die Befunde fail samt
  KI-Prüfung; nicht `review.kinds`, Ablehnung, Regel 8 und Status. Eine gesperrte Textart ohne
  KI-Prüfung ist immer ein Fehler, auch ohne Datei.
- **weicht ab oder Datei fehlt** (Datei neuer als der Export, etwa `deploy.yml` aus einem alten
  Release): kein Vergleich, nur der Hinweis `text_file_not_compared` und die Form.

Grenzen und Sonderfälle dazu:

- Ob eine Regel beim Übernehmen des Entwurfs einen Befund hatte («Übersteuern nur mit Befund») oder
  ob ein Entwurf `person_name` übersteuern will, prüft die Nachrechnung nicht: Das betrifft nur das
  Übernehmen (`apply-draft`), nicht gespeicherte Dateien.
- Der Hash der Sätze (Freigabe je Sprache, `kindHashes` je Textart) wird nach der Doku selbst
  gerechnet. Ohne `kindHashes` gilt der Befund `ai_check_outdated` der Datei, weil die Doku die
  Bildung von `textsHash` nicht beschreibt.
- `translator` hängt an der ersten Sprache unter `languages` in `config/texts.yaml`; der Export nimmt
  `base_language`, beide müssen gleich sein.
- Exporte ohne `written` und `translator` bleiben gültig, solange die Datei kein `hand` und kein
  `translated` mit `model` hat (Dateien von vor 0.20.2).
- Ein Verlauf (`review.history`), der keine Liste ist, gilt wie ohne Verlauf.
- Meldungen nennen Regel, Sprache und Grund, nie Satztext oder Namen.

Namen von Ratsmitgliedern (Entscheid vom 19.12.2026; `docs/texte.md`, «Namen von Ratsmitgliedern»):
Die Freigabe hängt nur von Datei und Konfiguration ab, ein Name sperrt keinen Text. Im ganzen Export
bleibt `person_key` ein Fehler (Feld mit Personenbezug, ebenso `schema_person_key`). Ein voller Name
in einem amtlichen Text (Schlüssel mit `officialSummaryHtml`, `meaningYes`, `meaningNo`, `subject`,
`title` oder `draft` im Pfad, also auch Ordnungsanträge und Ratsbeschlüsse) oder in einem KI-Text
(`businesses.<id>.texts…`) ist kein Befund. An anderer Stelle ist er mit `--raw` der Fehler
`person_name`, ohne Ziel und nie ein Textbefund: Die Website zeigt keine Namen aus den Stimmlisten,
und ein Name in einem anderen Feld wäre ein Weg zur Auswertung einzelner Ratsmitglieder. Die Namen
(«Vorname Nachname» und «Nachname Vorname» aus den Einzelstimmen) stehen nur im Speicher, keine
Meldung nennt sie.

Themenfelder (`topics.py`, `config/topics.yaml`): `topicFieldStats` zählt pro Feld die Geschäfte mit
mindestens einer Abstimmung im Bericht (auch nur gefilterte) und deren gezählte Abstimmungen, alle
Felder in der Reihenfolge der Datei, auch mit 0. Abstimmungen ohne Geschäft zählen nirgends. Trägt
der Export eine andere Version der Zuordnung, gilt nur die innere Stimmigkeit (Hinweis
`topic_fields_version`). Exporte ohne Themenfelder ergeben einen Hinweis.

Muster und Massstab (`patterns.py`, `docs/methode.md`, «Muster» und «Massstab»): Anzahlen, Rang, Band
und Einordnung vergleicht die Prüfung genau (auf `scale.digits` Stellen, kaufmännisch aus dem exakten
Bruch), Anteile auf 4 Stellen mit der Toleranz für Anteile. Themen und Einzelläufe haben kein Band.
`headline.coverage` wird zweimal geprüft: mit Rohdaten aus der eigenen Zählung, immer auch gegen die
Anzahlen der Muster im Export. Die Kopien in Kopfdatei, Index und `session-<id>.json` vergleichen
`head_mismatch`, `index_mismatch` und `session_both_mismatch` mit dem Bericht. `headline` selbst
prüft P4 auch ohne Rohdaten gegen die Anzahlen der Muster.

Band der Vorlegislatur: Braucht eine Session es (zu wenige eigene Sessionen, Mindestzahl erreicht) und
ist die Vorlegislatur aufgenommen (`first_legislature` in `config/councils.yaml`), müssen deren
Sessionsberichte desselben Rats im Lauf sein. Fehlen sie, oder einer, den ihr Legislaturbericht nennt,
ist das ein Fehler (`pattern_scale_unverified`), ebenso ein fehlendes Band im Export
(`pattern_scale_previous_missing`). Mehr als die Sessionsberichte braucht es nicht: Liegen von der
früheren Legislatur gar keine Rohdaten vor (Lauf eines Rats), oder fehlt ihr Legislaturbericht, prüft
der Lauf ihre Berichte nur mit den Invarianten und rechnet das Band aus ihnen (Warnung
`previous_not_recomputed`, mit `--require-raw` ein Fehler). Fehlt nur ein Teil der Snapshots, bleibt das ein Fehler. Berichte einer
früheren Legislatur werden immer mit ihren eigenen Regeln geprüft (Warnung `rules_version_old`), auch
ohne `--rules-from-export`. Fürs Band zählt eine frühere Session nach Mindestzahl und Filter ihres
eigenen Berichts.

Seite der Mehrheit (`majority_side.py`, `docs/methode.md`, «Seite der Mehrheit»): ohne Rohdaten aus
Abstimmungen und Fraktionen des Exports (P4), mit Rohdaten zusätzlich aus der eigenen Nachrechnung
(P2). Die Prüfung kennt nur `majority_side.basis` `seat_share` und `tie` `even`; steht in den Regeln
etwas anderes, ist das ein Fehler (`majority_side_rule`).

Zeitpunkt der letzten Abstimmung (`last_vote.py`, `docs/methode.md`, «Daten»): P4 aus `votes` des
Exports, P2 aus dem Snapshot der Session. Nur Sessionsberichte; in Legislatur und Sachbereich meldet
das Feld das Schema (`schema_unknown_key`), die Kopie in der Kopfdatei prüft `head_mismatch`.

Abstimmungstyp (`voteType`, `byVoteType`, `docs/methode.md`, «Keine Gewichte»): P2 rechnet den Typ
aus dem Snapshot, P4 prüft Werte und Summen im Export. Regeln ohne `vote_types_by_business_type` (vor
0.17.0) kennen den Schritt über den Geschäftstyp nicht.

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
Ein Objekt kann statt eigener Felder Varianten nach dem Wert eines Felds haben
(`variants: {by: Feld, of: Wert -> Objekt}`, auch verschachtelt): So hat jeder Stapel der Stories
(`kind`) und jede Karte (`type`, wo nötig dazu `scope`) ihre eigenen Pflichtfelder. Ein
unbekannter Wert ist `schema_variant`, das Objekt wird dann nicht weiter geprüft; im Pfad eines
Befunds steht die Variante (`stacks[week].cards[decision/week].date`).
Felder, die `types.ts` als optional führt, die der aktuelle Regelstand aber immer schreibt
(`patterns`, `headline`, `displayOrder`, `updates` u. a.), sind Pflicht.

Abgleich mit `types.ts` (`tests/test_checks_schema.py`, Leser in `tests/ts_contract.py`): Jede
Dateiart ausser `openBusinesses` (die Website liest sie nicht) wird auf jeder Ebene verglichen:
Feldnamen, Pflicht oder optional, Grundtyp samt `null`. Begründete Abweichungen stehen in `KNOWN` und
`OPTIONAL_FOR_OLDER_EXPORTS`; der Vergleich ist genau, auch ein überholter Eintrag macht den Test
rot. Ein neuer Typ, eine neue Dateiart oder ein Objekt, das nirgends verglichen wird, ebenso. Der
Leser kennt nur die TypeScript-Formen, die `types.ts` braucht, und bricht bei jeder anderen ab.
Die Karten der Stories führt das Schema je Typ und Ausschnitt als eigenes Objekt (Schema 1.19.0),
`types.ts` je Typ. Welche Felder zu welcher Karte gehören, steht zusätzlich in `CARD_FIELDS`,
verglichen mit `types.ts`, mit dem Schema und mit den Karten beider Formate, die `stories.py`
nachrechnet. Schema und `types.ts` stimmen bei den Karten bis auf eine Stelle überein (`yesMeans`
Pflicht, Stand der Liste `sessionDecisions` ohne `nextStep`, Stand der Zeiträume mit `nextStep`
als Pflicht, in `finals` je Rat `class` auch `null`, `vote` nie `null`). Die Ausnahme ist
`initiativeDecree` in den Einträgen von `finals`: in `types.ts` optional, im Schema Pflicht, weil es
die Karte nur im Format ab Regeln 0.20.0 gibt (`CARD_REQUIRED_IN_SCHEMA`); `CARD_KNOWN` ist gleich
`KNOWN`. In `decision` und in den Einträgen von `alsoDecided` ist `initiativeDecree` in Woche und
Session Pflicht und im Tagesstapel nur erlaubt: Diese Karten gibt es auch im Format bis 0.19.0,
und das Schema kennt das Format der Datei nicht. Dort verlangt (ab 0.20.0) oder verbietet (bis
0.19.0) `stories.py` das Feld nach den Regeln (`stories_mismatch`). Die Kartentypen bis Regeln 0.14.0 stehen
nicht mehr im Schema. Die Spalten einer Zeile im Suchindex (die Website liest nach Position)
stehen mit Typ in `SEARCH_COLUMNS`, verglichen mit `types.ts` und `COLUMNS` in `search.py`.
Nicht verglichen: Werte fester Listen (`'yes' | 'no'`; das Schema führt sie als `string`; nur
`kind` wird geprüft) und vertauschte Spalten mit gleichem Typ (`number`, `title`, `type`), weil
das Tupel in `types.ts` keine Namen trägt.

Hat der Export den Regelstand von `config/rules.yaml`, sind Schemabefunde Fehler, bei älterem
Regelstand Hinweise. Der Index trägt keinen Regelstand: Er wird streng geprüft, wenn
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

`checks_skipped` nennt Pfad und Typ des ersten sperrenden Schemabefunds und was nicht lief, auch in
der Konsole. Es ist ein Hinweis, wenn das Schema den Befund als Fehler meldet, und ein Fehler, wenn er
nur ein Hinweis ist (älterer oder nicht lesbarer Regelstand): Das Überspringen macht den Bericht nie
grün.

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
- `file_unreadable` steht pro Datei einmal, pro Snapshot höchstens 20 Mal.

YAML der KI-Texte (`content/`) liest `files.parse_yaml` mit `yaml.CSafeLoader`, ohne libyaml mit
`yaml.SafeLoader`.

## Achse, Sitze und leere Ausschnitte

Achse, Reihenfolge, Zentrum, Seiten und Bootstrap rechnet `recompute.py` Schritt für Schritt nach
`docs/methode.md`, «Achse nachrechnen» und «Bootstrap»: Koordinaten auf 9 Stellen, gleich liegende
Fraktionen in der festen Folge, jede an der Stelle des Zentrums mit `side` `center`, dieselben
Stichproben wie im Export. Schlüssel und Folge von `centerBootstrap` und `orderStability` werden genau
verglichen. Ist die Achse nicht bestimmbar, dürfte es keinen Bericht geben (`axis_undetermined`).
Ohne Rohdaten prüft P4, was aus dem Export folgt; `axisPosition` ist dort auf 4 Stellen gerundet, zwei
gleiche Werte sagen darum nichts über die Seite.

Mindestgrösse der Fraktionen (`group_position.min_members`) und Sitze kommen aus der letzten
Session der Achsengrundlage mit Einzelstimmen (`recompute.last_with_ballots`, `group_members`,
`seats_at_last_vote`), nicht aus der ganzen Legislatur. Fraktionen ohne Einzelstimme in dieser Session
stehen nicht in `excludedGroups`. Letzte Abstimmung: grösstes `start`, dann grösste `id` als Zahl
(`recompute.vote_order`, dieselbe Ordnung für die Abstimmungen eines Ausschnitts).

Bei 0 gezählten Abstimmungen prüft `empty.py` ohne Rohdaten jede Zeile der Tabelle «Leere
Ausschnitte» (`empty_scope`), P2 vergleicht dieselben Felder mit der Nachrechnung. Ein Bericht ohne
Abstimmungen, eine Legislatur oder eigene Achse mit 0 gezählten und eine Session ohne Abstimmungen in
`axisSessions` (`empty_session`) sind Fehler. Unter `filter.min_counted_votes` gibt es keinen Anteil
und kein Band (`tests/test_checks_small.py`; die Tests mit abgeleiteten echten Berichten laufen nur
mit lokalen Exporten und Rohdaten).

## Unabhängigkeit

`checks/` importiert nichts aus `pipeline/` (ein Test prüft das). Die Regeln kommen aus
`config/rules.yaml`, die Sitzzahlen aus `config/councils.yaml`, die Quellfelder der KI-Texte
aus `config/texts.yaml`, die Themenfelder aus `config/topics.yaml`. So fällt ein Fehler in der
Pipeline nicht in beiden Rechnungen gleich aus. Wer eine Regel in `pipeline/` ändert, muss
sie auch hier nachziehen; die Tests in `tests/test_checks_pipeline.py` zeigen jede Abweichung.

## Toleranzen

In `config/checks.yaml`, mit eigener Version. Sie ändern keine Kennzahl, nur wie streng
verglichen wird: Anteile 0,0001 (der Export rundet auf 4 Stellen), Achse 0,001, Bootstrap
0,015 (dieselben Stichproben, verglichen auf zwei Stellen: höchstens die letzte kippt).

## Referenzfälle

`reference/cases.yaml` enthält echte Abstimmungen aus beiden Räten, je ein Grenzfall (genau 50 %,
gespaltene Fraktion, qualifiziertes Mehr, Enthaltung einer ganzen Fraktion, kleine Fraktion,
Fraktionslose, fast einstimmig, Abstimmungstyp über den Geschäftstyp, Artikel eines Entwurfs zu
einer Standesinitiative). `business_type` und `draft_number` eines Falls werden mit den Rohdaten
verglichen (`case_business_type`, `case_draft_number`), sobald der Snapshot der Session geladen
ist. Bevor ein Fall als geprüft gilt, vergleicht ein Mensch die Zahlen mit dem amtlichen
Abstimmungsprotokoll auf parlament.ch und trägt Name und Datum unter `checked_by` ein. Bis dahin
meldet der Bericht eine Warnung.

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

`monitor combine` leitet beim Bau der Website aus den Berichten beider Räte weitere Dateien ab. Jede
wird aus den Berichten desselben Ordners ein zweites Mal ausgerechnet und Feld für Feld verglichen,
Typen streng (`true` ist nicht `1`), samt Reihenfolge der Schlüssel; Felder, die die Methode nicht
nennt, sind ein Fehler. Grundlage ist allein `docs/methode.md`, «Beide Räte zusammen» mit den
Unterabschnitten:

| Datei | Unterabschnitt | Code |
|---|---|---|
| `session-<id>.json`, `legislature-<n>.json`, `businesses/<k>.json` | «Beide Räte zusammen» | `combined.py` |
| `search-<lang>.json` | «Suchindex» | `search.py` |
| `stories-<id>.json` | «Session-Stories» | `stories.py` |
| `stand-<id>.json`, `stand` und `standAsOf` der Schalen | «Stand heute je Vorlage und Vorstoss» | `stand.py`, `combined.py` |
| Regeln von Stories und Stand | «Regelversion der Dateien» | `leg_rules.py` |
| `<rat>-leg<n>-open.json` | dort «Jüngste Fassung eines Geschäfts» | `open_businesses.py` |

Regeln: Stories werden mit den Regeln der Berichte ihrer Legislatur gerechnet, der Stand mit denen der
neusten Legislatur im Ordner, nicht mit `config/rules.yaml`; nur ein ganz fehlender Block kommt von
dort (so der Stand bei Berichten vor 0.18.0). `rulesVersion` muss die Version des verwendeten Blocks
sein. Verschiedene Version oder verschiedener Inhalt innerhalb einer Legislatur, eine doppelte Version
oder ein Bericht ohne Legislatur ist `combined_rules`: Fehler, vor combine nur eine Warnung. Gerechnet
wird dann mit dem ersten Bericht nach Dateiname weiter. Ein unvollständiger Block ist
`stories_input` bzw. `stand_rules`. Auch `displayOrder` gilt nach den Regeln des Berichts.

Fehlen die Dateien ganz, ist das kein Fehler: Der Pipeline-Lauf eines Rats prüft ohne `combine`
(Hinweis `combined_absent`, wenn Berichte beider Räte da sind). Sind welche da, müssen sie
vollständig sein: jede Session mit Bericht hat ihre Datei, alle Schalen 0 bis 63 und die drei
Sprachen des Suchindex sind da, keine Datei ohne Bericht, keine fremde Datei unter `businesses/` (auch
keine früheren Formate). Geprüft wird nur, was als Ordner unter `--export` steht; im schnellen Modus
fallen die Dateien weg. Pro Datei und Kennung stehen höchstens 20 Abweichungen im Bericht, dazu eine
Zeile mit der Anzahl.

Was nicht oder anders verglichen wird:

- Wo die Methode einen Wert offenlässt (Rückfall ohne Eintrag in `businesses`: `type` und `source` in
  der Schale; `number` und `title` von `topBusiness`, wenn der Bericht das Geschäft nicht in
  `businesses` führt), wird er nicht verglichen. Ebenso im Suchindex `number`, `title`, `type` und
  `topicFields` einer Zeile, wenn der Eintrag im jüngsten Bericht fehlt (combine bricht dann ab).
- Stand: Schalen und `stand-<id>.json` werden beide gegen die Nachrechnung verglichen, nicht
  gegeneinander. Pflicht ist er, sobald ein Sessionsbericht des Ordners den aktuellen Regelstand hat
  oder eine Datei ihn schon führt; sonst (combine vor 0.18.0) nur ein Hinweis `missing_field`.
- Offene Geschäfte: `<rat>-leg<n>-open.json` ist kein Bericht und wird auch ohne Dateien beider Räte
  geprüft. Ohne Rohdaten Kopf, Format, Folge und Stimmigkeit mit den Sessionsberichten, mit `--raw`
  auch Auswahl und Inhalt gegen den neusten Ordner `businesses_leg<n>`; die Prüfsummen dieser Dateien
  stehen im Prüfbericht.
- Entwürfe und Ratsbeschlüsse (`drafts.py`, P1, nur mit `--raw`): jeder Sessionsbericht gegen seinen
  eigenen Snapshot. Legislatur und Sachbereich nicht: Die Methode nennt dafür keinen Snapshot.
- Stories: Karten stehen im Pfad als `cards[<typ>/<ausschnitt>]`, `decision` mit Rat, Geschäft und
  Entwurf (`cards[decision/day/nr/20260023/9]`). Fehlt `drafts` in einem Eintrag, gilt die Liste als
  leer. `stories.min_day_cards` wird nicht mehr gelesen; Dateien im Format vor 0.15.0 prüft dieser
  Stand nicht mehr, sie weichen schon im Kopf ab. Das Schema ist streng, wenn `rulesVersion` der
  Datei der aktuelle Regelstand oder der des verwendeten Blocks ist.
- Stories, zwei Formate (methode.md «Zwei Formate»): Der Block `stories` der Regeln der Legislatur
  entscheidet, nicht die Version. Mit `max_week_decisions` (ab Regeln 0.20.0) rechnet die Prüfung
  Tagesstapel ohne Obergrenze, einen Stapel pro Woche (`stacks[week-<n>]`) und den Stapel der
  Session mit `overview`, `decision`, `finals`, `alsoDecided` und `pattern` nach; ohne den Schlüssel
  das Format bis 0.19.0 mit `max_also` und `sessionDecisions`. Fehlen beide Schlüssel, ist eine
  Datei `stories_input`. Steht die Datei im anderen Format als ihre Regeln verlangen, meldet die
  Prüfung nur `stories_layout` und vergleicht die Stapel nicht einzeln.
- Stories, Nachschärfung vom 30.12.2026 (nur im Format mit `max_week_decisions`; methode.md
  «Fremde Abstimmung», Karte 4 des Tagesstapels, «Beschluss zu einer Volksinitiative»):
  Ein Kandidat nach Abstimmung (`basis` `vote`), dessen massgebliche Abstimmung einem anderen
  Entwurf desselben Geschäfts gilt, entfällt, wenn dieser Entwurf am selben Tag im selben Rat
  Kandidat ist; geprüft einmal nach Schritt 8, vor Rangfolge, Hauptentscheiden, `decided` und
  allen Karten. Steht er im Export doch in einer Liste, ist das `stories_items` (erwartet
  `keine`, im Export `["nr/20220405/0"]`). Der Tagesstapel hat die Karte `finals` (`scope`
  `day`, Zeitraum = der Tag) nach `decision` und `wholeDay`; `alsoDecided` des Tages steht ohne
  die Kandidaten, deren (Geschäft, Stelle i) in `finals` steht. Hauptentscheide und die
  Kandidaten für Woche und Session bleiben ungefiltert. `initiativeDecree` steht direkt nach
  `businessType` in jeder Karte `decision` und jedem Eintrag von `alsoDecided` und `finals`:
  bei einem Vorstoss `false`, sonst der Titel des Entwurfs in de, fr und it in Vergleichsform
  gegen `stories.initiative_decree_patterns` (Treffer am Anfang, Gross/klein egal, eine Sprache
  genügt), in `finals` aus dem Bericht des NR, wenn er dort einen Kandidaten hat, sonst des SR.
  Ein falscher, fehlender oder (Format bis 0.19.0) überzähliger Wert ist `stories_mismatch`.
  Fehlt dem Block mit `max_week_decisions` die Liste, ist sie keine Liste oder ein Eintrag kein
  gültiger regulärer Ausdruck (auch kein Text), ist eine Datei `stories_input`: Es gibt keinen
  Rückfall auf «kein Treffer». Im Format bis 0.19.0 wird die Liste nicht gelesen.
- Stories, Listen in Karten (`items` von `alsoDecided`, `finals`, `sessionDecisions`, dazu
  `headlines`): Einträge werden nach Rat, Geschäft und Nummer des Entwurfs einander zugeordnet,
  nicht nach Stelle (`items[sr/20260023/14].status.nextStep`, in `finals` ohne Rat
  `items[20260051/1].result`). Fehlt einer, ist einer zu viel oder stimmt die Folge nicht, ist das
  `stories_items` mit den Einträgen nur einer Seite bzw. der ersten abweichenden Stelle; die
  übrigen Einträge werden trotzdem Feld für Feld verglichen.
- Stories, Hauptentscheide von Woche und Session (methode.md «Hauptentscheide von P», Stand der
  Nachschärfungen vom 30.12.2026), in drei getrennten Schritten nachgerechnet (`period_mains`):
  Rangfolge aller Tages-Hauptentscheide des Zeitraums; Auswahl je Geschäft (`businessId`) nur der
  erste Eintrag, die Obergrenze zählt Geschäfte; Anzeige mit dem spätesten Kandidaten des
  Zeitraums zum gewählten Entwurf, der eine massgebliche Abstimmung hat (ohne solchen der
  späteste überhaupt), bei gleichem Tag mehr Punkte, dann NR vor SR. Karte und `headlines`
  tragen die Werte des gezeigten Kandidaten an seinem Tag, `status` den Stand am letzten Tag.
  Weicht der Export in der Auswahl oder im gezeigten Kandidaten ab, ist das `stories_cards`
  (Rat, Geschäft und Entwurf stehen im Namen der Karte), bei gleichem Kandidaten mit anderem
  Wert `stories_mismatch`. `stories_cards` nennt wie `stories_items` nur die Karten einer Seite
  (erwartet `["decision/sofar/sr/20260042/1"]`, im Export `["decision/sofar/nr/20260042/1"]`)
  bzw. bei gleicher Auswahl die erste Stelle mit anderer Folge (`cards[3]`).
- Stories, `finals`: `basis` ist immer `vote`, `class` je Rat die Klasse aus der
  Schlussabstimmung (Ja-Bedeutung und `outcome`), auch wenn der Kandidat am selben Tag einen
  amtlichen Beschluss mit Klasse hat; ohne Ja-Bedeutung oder mit anderem `outcome` ist `class`
  `null` und zählt für `result` nicht. Die Karten `decision` und `alsoDecided` behalten Klasse
  und `basis` des Kandidaten.
- Stories, Stellen der Methode, die die echten Daten der Legislatur 52 nicht berühren (nur mit
  Testdaten geprüft, `tests/test_checks_stories.py` von Hand und `tests/test_checks_end_to_end.py`
  mit der Pipeline): «(Geschäft, Stelle i)» ist die Stelle in `drafts` des Berichts des
  jeweiligen Rats, auch wenn die Listen beider Räte verschieden wären; ein Schlussentscheid mit
  amtlichem Beschluss am Tag der Schlussabstimmung und `class` `null` in `finals` (in der
  Legislatur 52 hat kein Kandidat der Art `final` `basis` `official`); `result` `adopted`
  verlangt einen Eintrag mit `adopted` aus jedem Rat aus `config/councils.yaml`. Aus der
  Nachschärfung vom 30.12.2026: ein Kandidat nach Abstimmung mit fremder Abstimmung, dessen
  anderer Entwurf am Tag kein Kandidat ist, bleibt (in der Legislatur 52 haben alle, die
  bleiben, `basis` `official`); ein übriger Kandidat, dessen Entwurf in `finals` des Tages
  steht, während sein Rat in `councils` des Eintrags fehlt, steht nicht in `alsoDecided`;
  `initiativeDecree` mit einem Treffer in nur einer Sprache, mit verschiedenen Titeln in den
  Berichten beider Räte oder mit einem Titel, der kein Objekt ist.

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
