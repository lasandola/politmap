# Kompromiss-Monitor – Architektur (MVP)

Stand: 6. Dezember 2026. Entwurf.

## Ziel und Grenzen

- Der MVP zeigt für die Wintersession 2026 (Nationalrat), welche Mehrheiten über die Lager hinweg zustande kamen.
- Skalierbar heisst hier: Ständerat, weitere Sessionen, Kantone und weitere Auswertungen kommen dazu, ohne dass die Architektur neu gebaut wird. Das erreichen wir über Schichten und Schnittstellen, nicht über Serverinfrastruktur.
- Der Monitor rechnet regelbasiert und reproduzierbar. Es gibt kein Sprachmodell für Zahlen und keine Prognosen zu einzelnen Ratsmitgliedern.

## Entscheide

| Thema | Entscheid | Herkunft | Skalierungspfad |
| --- | --- | --- | --- |
| Datenbank | DuckDB, Rohdaten als Parquet | Projektleitung | PostgreSQL, falls die Datenmenge es verlangt. DuckDB schreibt direkt in PostgreSQL. |
| Pipeline | Python 3.12+, Polars, DuckDB | Vorschlag | Bleibt gleich, neue Quellen kommen als zusätzliche Adapter dazu |
| Frontend | React, Vite, TypeScript, statisch gebaut | Projektleitung | Später serverseitiges Rendering möglich, ohne Komponenten umzuschreiben |
| Visualisierung | D3 nur für Skalen und Layouts, React rendert SVG, React Three Fiber für 3D | Projektleitung (Darstellungsfreiheit) | Canvas oder WebGL, wenn SVG zu dicht wird |
| Automatisierung | GitHub Actions | Vorschlag | Cronjob auf einem eigenen Server, falls nötig |
| Hosting | Statische Seite auf Metanet | Vorschlag | Kleiner Server in der Schweiz, falls nötig |
| Lizenz Code | Alle Rechte vorbehalten, Nachprüfen erlaubt | Entscheid 11.12.2026 | Methode und Code bleiben einsehbar |

## Aufbau des Repos

```
politmap/
  pipeline/            Python-Paket
    sources/           ein Adapter pro Quelle (parl_ws.py, später openparldata.py)
    transform/         raw -> clean: Datenmodell, Typen, Validierung
    metrics/           clean -> metrics: Fraktionsposition, Agreement-Index, Achse, Koalitionen
    export/            metrics -> JSON für das Frontend
    texts/             KI-Texte pro Geschäft und Prüfungen (docs/texte.md); Lauf pro Session
                       über Infomaniak auf dem Runner, ohne Polars: python -m pipeline.texts run;
                       Daten für das Dashboard KI-Texte (dashboard, mit --sources dazu der
                       amtliche Text pro Session zum Markieren von Belegen) und Entwürfe daraus
                       übernehmen (apply-draft), ohne Sprachmodell; danach auf Wunsch fr und
                       it neu übersetzen (run --translate, texte.yml force translate)
                       Kurzbeschrieb Vorlagen (vorlagen-probe: Probelauf zum Lesen, mit
                       --content Inhalte über alle Sessionen, übersetzt, content/vorlagen/)
  config/
    rules.yaml         Schwellen und Gewichte des Monitors (vom Beirat änderbar)
    topics.yaml        Themenfelder aus den amtlichen Sachbereichen
    texts.yaml         Modelle, Grenzen und Prüfungen der KI-Texte, prompts/ dazu
    glossary.yaml      Begriffsliste der KI-Texte (amtliche Übersetzungen, Bundesstellen, eigene Version)
  content/businesses/  KI-Texte pro Geschäft, geprüft im Pull Request oder im Dashboard KI-Texte
  content/vorlagen/    Kurzbeschriebe pro Vorlage und Artikel (KI), Pull Request aus vorlagen-probe.yml
  data/                nicht im Git: raw/, clean/, metrics/ als Parquet, monitor.duckdb
  web/                 React-App (Vite, TypeScript)
    src/viz/           eigene Visualisierungskomponenten
    public/data/       exportierte JSON-Dateien pro Session
  docs/                Architektur, Methode, Datenquellen
  tests/
  .github/workflows/   Pipeline-Lauf und Build
```

## Datenfluss

1. **raw:** Der Adapter lädt die Antworten von ws.parl.ch unverändert und speichert sie mit Downloadzeitpunkt, pro Rat und Session in `data/raw/parl_ws/<rat>/session_<id>/<Zeitstempel>/`. Jeder Abruf ist ein eigener Snapshot. So bleibt jede Auswertung reproduzierbar, und die Daten werden inhaltlich nicht verändert. Beim Ständerat kommt ein Verzeichnis aller Abstimmungen (nur ID und Beginn) dazu, weil die Schnittstelle dort keine Session führt. Offene Geschäfte früherer Sessionen liegen eigens in `data/raw/parl_ws/<rat>/businesses_leg<n>/<Zeitstempel>/` (unten, «Offene Geschäfte»).
2. **clean:** Wir überführen die Daten in das Datenmodell: Fraktion, Ratsmitglied, Geschäft, Abstimmung, Stimme. Rat, Legislatur und Kanton sind Felder; die IDs der Abstimmungen sind nur innerhalb eines Rats eindeutig, darum gehört der Rat zum Schlüssel.
3. **metrics:** SQL in DuckDB und Polars berechnen die Kennzahlen pro Abstimmung und pro Session. Die Regeln kommen aus `config/rules.yaml`.
4. **export:** Pro Ausschnitt (Session, Legislatur, Sachbereich einer Legislatur) entsteht eine JSON-Datei mit Kennzahlen, Quellenangabe und Downloaddatum, dazu ein Index pro Rat (`index-<rat>.json`). Das Frontend liest nur diese Dateien. Legislatur und Sachbereich führen die Abstimmungen nur kompakt, mit Verweis auf die Bilanz der Session. Für Sessionen und Legislaturen gibt es zusätzlich eine Kopfdatei `<id>.head.json`: derselbe Bericht ohne `votes` und `businesses`, für Seiten, die diese Listen nicht brauchen (Startseite, Legislaturbilanz). Sie liegt im selben Ordner und in `berichte.tar.gz`, zählt beim Vergleich mit dem letzten Release aber nicht als eigener Bericht. Die Berichte der Sachbereiche lädt keine Seite: Sie werden geprüft und bleiben im Release, der Bau der Website lässt sie nach dem Prüfbericht weg (Entscheid D33, [betrieb.md](betrieb.md), «Berichte der Sachbereiche»).
5. **combine:** Beim Bau der Website, nachdem die Releases beider Räte geladen sind, fasst `monitor combine` die Sessionsberichte zusammen: `session-<id>.json` (eine Session, beide Räte), `legislature-<n>.json` (eine Legislatur, beide Räte, aus den Legislaturberichten und den Session-Dateien) und die Geschäfte über Räte und Sessionen in 64 Schalen `businesses/<k>.json` (k = Geschäfts-ID mod 64, immer alle 64 Dateien, kein Index), weil der Upload jede Datei einzeln lädt. Dazu pro Sprache den Suchindex `search-<lang>.json` (de, fr, it, nur aus den Sessionsberichten): eine kompakte Zeile pro Geschäft mit Nummer, amtlichem Titel, Typ, Themenfeldern und Anzahl Abstimmungen je Bericht, ohne Namen von Ratsmitgliedern. Die Website sucht damit im Browser, ohne Server und ohne Sprachmodell. Dazu pro Session die Kartenstapel `stories-<sessionId>.json` (Session-Stories: ein Stapel pro Sitzungstag und einer «bisher» mit den amtlichen Entscheiden pro Entwurf aus `businesses[<id>].drafts` der Berichte, ersatzweise dem Ergebnis der Gesamtabstimmung; nur Daten und Kartentypen, die Sätze baut die Website; Klassen, Wortlisten und Gewichte aus `config/rules.yaml`, Abschnitt `stories`). Dazu der Stand heute je Entwurf (`stand`, `standAsOf` in den Schalen, pro Session `stand-<sessionId>.json`; `pipeline/export/stand.py`, Listen im Abschnitt `stand`), mit Status und Beschlüssen aus der jüngsten Fassung, auch aus `<rat>-leg<n>-open.json`. Es entsteht keine neue Kennzahl, Regeln in [methode.md](methode.md), Abschnitt «Beide Räte zusammen». Im Workflow `deploy.yml` läuft der Schritt «Beide Räte zusammenfassen» direkt nach «Releases laden» und vor «Daten prüfen»; `checks verify` soll diese Dateien dort gegen die Berichte prüfen. Lokal nach `npm run fetch-data` von Hand: `uv run monitor combine --export web/public/data/sessions`. Nur Standardbibliothek, ohne Rohdaten. Die Seite einer Session und eines Geschäfts lädt nur diese kleinen Dateien statt der vollen Berichte beider Räte.

Abgeschlossene Sessionen werden nicht neu geladen: `monitor build` nimmt einen vorhandenen Snapshot, wenn er nach dem letzten Sessionstag abgerufen wurde. Im Workflow liegen die Rohdaten dafür im Actions-Cache. Ob die Parlamentsdienste eine abgeschlossene Session später korrigiert haben, zeigt die Nachkontrolle `monitor recheck` (unten, «Nachkontrolle abgeschlossener Sessionen»); sie meldet nur, übernommen wird bewusst.

**Offene Geschäfte** (Entscheid 22.12.2026, `pipeline/open_businesses.py`): Die Geschäfte abgeschlossener Sessionen gehen weiter. Darum lädt `monitor build` mit `--refresh` (Zeitplan, Wochenlauf, von Hand) einmal pro Zürcher Tag zusätzlich die noch nicht entschiedenen Geschäfte der Legislatur neu: der erste solche Lauf ab `open_businesses.time` (`config/schedule.yaml`, 07:00), also normalerweise der um 07:00, sonst der nächste des Tages.

- Auswahl pro Rat: Geschäfte aus den Sessionsberichten des Rats, die amtlich nicht erledigt sind und mindestens einen Entwurf haben, der offen, einig oder ohne Stand ist (Regeln in [methode.md](methode.md), «Stand heute je Vorlage und Vorstoss»), ohne jene, die der Lauf mit ihrer Session schon neu lud. Ein Geschäft beider Räte lädt jeder Rat selbst, die Läufe sind getrennt. Am 22.12.2026 waren es zusammen 249 Geschäfte, je drei Anfragen (de, fr, it).
- Ablage: Rohantworten unverändert als `businesses/<id>_<lang>.json`. Jeder Ordner steht für sich: Fassungen aus dem letzten Ordner, die neuer sind als jede Session, aber nicht neu geladen wurden, kommen als Kopie der Datei mit. Ein angefangener Ordner trägt einen Punkt vor dem Namen und zählt nie.
- Fehler: Scheitert ein Geschäft, bleibt sein alter Stand, mit Warnung im Log. Nach `max_failures` Störungen hintereinander (Netz, Serverfehler, fehlende Berechtigung; nicht ein gelöschtes Geschäft oder unerwarteter Inhalt) hört der Abruf auf. Eine alte Fassung, die sich nicht lesen lässt, zählt nicht und wird nicht übernommen, ebenfalls mit Warnung. Der Lauf wird deswegen nie rot. Wurde gar nichts geladen, gibt es keinen Ordner, und der nächste Lauf des Tages versucht es wieder.
- Zeitlimit: Nach `max_minutes` (15) hört der Abruf auf, mit Warnung; der Rest behält den alten Stand. Die Reihenfolge ist immer: ältester Stand zuerst, dann nach ID. Was nicht drankam, kommt darum am nächsten Tag zuerst.
- Grenze: Geladen werden nur Geschäfte der Legislatur, die der Lauf rechnet. Nach dem Ende einer Legislatur werden deren offene Geschäfte nicht mehr neu geladen, ausser sie kommen in einer Session der neuen wieder vor; `standAsOf` zeigt das Datum des Stands. Überwiesene Vorstösse (`mandate`) lädt der tägliche Abruf nicht nach: Eine spätere Abschreibung erscheint erst, wenn das Geschäft mit einer Session neu geladen wird.
- Ausgabe: `<rat>-leg<n>-open.json` im Export (nur Status und Entwürfe, nur Fassungen, die neuer sind als der jüngste Bericht). Sessionsberichte und Stories ändern sich nicht. Ordner und Datei stehen in `data/last_run.json` und kommen so mit den Rohdaten und Berichten in den Release; `--snapshots-from` nimmt genau denselben Ordner, ohne Netz. Die Kennung des Release (`snapshot`) ist der neuste Abruf, auch wenn nur offene Geschäfte neu sind.
- `monitor changed` zählt einen anderen Status oder Beschluss als Änderung, nicht die neue Abrufzeit allein.

Daneben gibt es eine eigene Schicht für Texte: Ein offenes Sprachmodell schreibt pro Geschäft kurze Zusammenfassungen aus den amtlichen Texten, belegt mit wörtlichen Zitaten und regelbasiert geprüft. Die Texte liegen als Dateien in `content/businesses/` und werden im Pull Request geprüft. Sie bestimmen keine Zahl. Methode: [texte.md](texte.md). Ebenso die Kurzbeschriebe pro Vorlage und Artikel in `content/vorlagen/` (seit `config/texts.yaml` 0.23.0), im Export als `businesses[<id>].vorlagen` der Sessionsberichte ([texte.md](texte.md), «Kurzbeschriebe zu Vorlagen»).

Die Trennung zwischen Pipeline und Frontend über JSON-Dateien ist die wichtigste Skalierungsentscheidung. Ersetzen wir später die Dateien durch eine API, bleibt das Frontend gleich.

## Zeitplan

Der Workflow `zeitplan.yml` ruft die Daten automatisch ab (Entscheide 7.12.2026):

- Während einer Session und am Tag nach ihrem Ende läuft er zu den Zürcher Uhrzeiten aus `config/schedule.yaml` (7:00, 13:30, 20:30), für Nationalrat und Ständerat. Ob eine Session läuft, entscheidet `monitor due` anhand der Sessionsdaten der Parlamentsdienste. Sondersessionen sind damit ohne eigenen Kalender dabei, und ein Rat ohne Abstimmungen in der Session ist kein Fehler.
- Ausserhalb der Sessionen läuft er einmal pro Woche (Montag 7:00, ebenfalls aus `config/schedule.yaml`) für die zuletzt beendete Session. So kommen neue Geschäftsstände und KI-Texte auf die Seite. Offene Geschäfte früherer Sessionen lädt derselbe Lauf mit, während einer Session der erste des Tages (oben, «Offene Geschäfte»).
- Jeder Lauf rechnet die ganze Legislatur der Session (`build`), weil Sessionen die Achse ihrer Legislatur verwenden (Entscheid 6.12.2026). Abgeschlossene Sessionen kommen aus dem Cache. Verglichen wird jeder Bericht mit dem gleichnamigen im letzten Legislatur-Release.
- Gestartet wird der Workflow nur von einer geplanten Aufgabe auf dem Hosting über die API (Entscheide 7.12. und 8.12.2026). GitHubs eigene Zeitpläne waren unzuverlässig (am 7.12.2026 fielen 12:30 und 13:30 aus, in der Nacht danach kamen vier Läufe Stunden zu spät) und kosteten Actions-Minuten. Fällt der Auslöser aus, gibt es keinen Abruf: Plesk meldet Fehler der Aufgabe per E-Mail, und die Überwachung prüft das Alter des Datenstands. `deploy/zeitplan-ausloeser.php` läuft in Plesk alle 15 Minuten und startet `zeitplan.yml` nur in den ersten 15 Minuten nach einer Uhrzeit aus `config/schedule.yaml`, mit dieser Uhrzeit als `slot`. `monitor due --slot` bestimmt damit die fälligen Sessionen. Startet sie denselben Termin doppelt, wartet der zweite Lauf und überspringt den Termin, wenn ein anderer Lauf seit dem Termin schon einen Abruf erfolgreich gerechnet hat (Job «… / run» grün; auch ein Lauf von Hand ohne publish zählt). Läufe von Hand ohne `slot` rechnen immer. Einrichtung: Fine-grained Token auf GitHub (nur dieses Repo, «Actions: Read and write», Ablaufdatum notieren), als `.zeitplan-token` (Rechte 600) neben das Skript ausserhalb von `httpdocs`, geplante Aufgabe «PHP-Skript ausführen» mit `*/15 * * * *` und Benachrichtigung bei Fehlern. Probe: `php zeitplan-ausloeser.php --probe`. Wer den Token hat, kann nur Workflows starten, nicht Code oder Secrets ändern.
- Kurze Prüfung an Sessionstagen (Entscheid 15./16.12.2026): Zwischen den drei vollen Läufen prüft der Workflow «Prüfen» im Takt aus `config/schedule.yaml` (Block `checks`: `interval_minutes`, Fenster `from` bis `until` in Zürcher Zeit, danach weiter, solange die letzte bekannte Abstimmung weniger als `night_grace_minutes` zurückliegt), ob es neue Abstimmungen gibt. Termine auf einer Uhrzeit aus `session_times` entfallen, dort läuft der volle Lauf.
  - `monitor check --previous-dir DIR` ist die Vorabfrage. Sie bestimmt die Sessionen, deren Sessionstag heute ist (erster bis letzter Tag, nicht der Tag danach; vor `checks.from` zählt auch der Vortag, damit Nachtsitzungen nach Mitternacht dabei sind). Pro Rat holt sie nur die Kennungen, mit derselben Zuordnung wie der Abruf: Nationalrat alle Einträge von `/sessions/{id}/votes-nc` (`include=id`), Ständerat das Verzeichnis `/votes-cs` (`include=id,start`), nach Datum der Session zugeordnet. Sie speichert keine Rohdaten. Verglichen wird mit `DIR/abstimmungen-<rat>.json` des letzten Release. Neu ist jede Kennung der Schnittstelle, die dort fehlt (fehlt die Datei oder die Session, sind es alle); entfallene Kennungen zählen als Korrektur ebenfalls als neu. Ein Rat ohne Abstimmungen in der Session ergibt nichts Neues und keinen Fehler. Ausgabe: Begründungszeilen, als letzte Zeile `new=true` oder `new=false`; Fehler der Schnittstelle oder eine ungültige Vergleichsdatei: Meldung auf stderr, Exit 1.
  - Bei `new=true` startet «Prüfen» den Zeitplan mit `trigger=pruefen`. Dort bestimmt `monitor due --after-check` die Läufe: Hat heute eine Session einen Sessionstag (gleiche Regel wie die Vorabfrage), dann alle fälligen Sessionen wie zu einer Uhrzeit aus `session_times`, mit Grund «neue Abstimmungen (Prüfen)», sonst keine. Die Zeile `planned=` bleibt leer, damit der Lauf nicht als doppelter Termin übersprungen wird. `--after-check` ist nicht mit `--slot` oder `--cron` kombinierbar.
  - `abstimmungen.json` liegt in jedem Release aus `build` und `run`: `{"council": "nr", "snapshot": "<neuster Snapshot>", "sessions": {"5216": [<Kennungen, ganzzahlig, aufsteigend>]}}`. Sie enthält jede im Lauf neu geladene Session (Snapshot nicht älter als der Beginn des Laufs; ohne Abstimmungen eine leere Liste), mit den Kennungen aus den Rohdaten (Nationalrat alle Einträge von `votes_de_p*.json`, Ständerat `index_p*.json` nach Datum gefiltert), nicht aus dem Export, der Abstimmungen auslassen kann. Weicht sie bei sonst gleichem Export von der Datei des letzten Release ab (andere Kennungen in einer Session dieses Laufs, oder dem Release fehlt die Datei), zählt das für `monitor changed` als Änderung: Sonst meldete jede Prüfung wieder neue Abstimmungen. Der Job `release` prüft Rat, Snapshot (wie im Tag) und Form der Datei.
- Der Datenabruf bekommt nur den API-Schlüssel als Secret. Jeder Lauf nutzt `pipeline.yml` mit dem Prüfschritt als Sperre: Meldet `checks` einen Fehler, endet der Lauf ohne Release, und der letzte gute Stand bleibt online.
- Textbefund sperrt nur den Text (Entscheid E1 vom 17.12.2026, seit `config/texts.yaml` 0.20.0, im Schritt «Export prüfen» von `pipeline.yml`): Betreffen alle Fehler des Prüfberichts nur KI-Texte, exportiert der Lauf noch einmal mit `monitor build … --snapshots-from data/last_run.json --withhold-texts <Liste>` (dieselben Snapshots, dieselbe Sessionsliste und derselbe Stichtag aus `data/last_run.json`, also ohne Netz und ohne `PARL_API_KEY`; ohne die beanstandeten Textarten, mit Vermerk; bei `monitor run` entsprechend `monitor analyze … --withhold-texts <Liste>` auf dem vorhandenen Snapshot) und prüft erneut; nur grün geht weiter. Format und Regel: [texte.md](texte.md), «Zurückgehalten von checks».
- Ein Release entsteht nur, wenn sich gegenüber dem letzten Release etwas geändert hat (`monitor changed`): neue Abstimmungen, neuer Status, Korrekturen, neue Regeln, geänderte Geschäftsangaben oder KI-Texte, andere Kennungen in `abstimmungen.json`. Angaben, die sich bei jedem Abruf ändern (Downloadzeit, Snapshot, Codestand, Zeitplan), zählen nicht. So führt der Link auf die Rohdaten (`snapshotUrl`) immer zu einem Release.
- Jeder Bericht trägt den Zeitplan (`updates`), damit die Website Datenstand und nächste geplante Aktualisierung zeigt. Seit `schedule.yaml` 1.1.0 gehört dazu `updates.checks` (`intervalMinutes`, `from`, `until`, `nightGraceMinutes`, aus dem Block `checks`); `updates` zählt beim Vergleich nicht als Änderung. Ein Lauf ohne neue Daten oder mit Fehler im Prüfbericht ändert die Website nicht; `source.downloadedAt` ist darum der Zeitpunkt der gezeigten Daten, nicht der letzten Prüfung.
- Nach jedem Lauf baut der Workflow `deploy.yml` die Website aus den neusten Legislatur-Releases, prüft sie noch einmal mit `checks/` und lädt sie per FTPS auf das Hosting. Einrichtung, Rollback und Wartung: [betrieb.md](betrieb.md).

## Nachkontrolle abgeschlossener Sessionen

M10 zur Schwachstelle D2 (17.12.2026): Der Zeitplan lädt eine abgeschlossene Session nie neu (oben, Cache), der Wochenlauf nur die zuletzt beendete. Korrigieren die Parlamentsdienste später Einzelstimmen, Resultat, Gegenstand oder Geschäftsangaben, bliebe online der alte Stand. Die Nachkontrolle findet solche Korrekturen; sie veröffentlicht nichts.

- Aufruf: `monitor recheck --council nr|sr --legislature N [--sessions ID …] [--baseline DIR] [--out DIR] --report bericht.json [--summary datei.md]`. Braucht `PARL_API_KEY` wie jeder Abruf.
- Auswahl: Sessionen der Legislatur ab `first_complete_session` (`config/councils.yaml`), deren letzter Tag mindestens `recheck.min_days_since_end` Tage (Zürcher Datum, mindestens 1, also abgeschlossen) und, wenn gesetzt, höchstens `recheck.max_days_since_end` Tage zurückliegt (`config/schedule.yaml`; `null` = alle). `--sessions` ersetzt das Fenster; jede genannte Session muss abgeschlossen sein und zur Legislatur gehören, sonst Abbruch ohne Abruf.
- Abruf: pro Session genau die Anfragen des normalen Abrufs (`parl_ws`, gleicher Client: Zeitlimit 120 Sekunden pro Anfrage, drei Wiederholungen bei Verbindungsfehlern, Anfragen nacheinander), aber in einen eigenen Ordner `<out>/parl_ws/<rat>/session_<id>/<Zeitstempel>/` (Standard `data/recheck`). Liegt `<out>/parl_ws` in `data/raw` oder im Vergleichsstand (oder umgekehrt), bricht der Befehl vor dem ersten Abruf ab. Er schreibt nie in `data/raw`, den Cache, `data/clean`, die Datenbank oder den Export.
- Vergleichsstand (`--baseline`, nur gelesen): Ordner mit `<rat>/session_<id>/<Zeitstempel>/`, pro Session gilt der neuste Snapshot. Massgeblich ist das entpackte `rohdaten.tar.gz` des letzten Release `daten-<rat>-leg<n>-…` (das ist online); der Standard `data/raw/parl_ws` (Cache) kann neuere, nie veröffentlichte Snapshots enthalten.
- Verglichen wird pro Session, nur aus den Rohdaten, ohne Werte in der Ausgabe:
  - `votes`: Kennungen der Abstimmungen der Session (Nationalrat alle Einträge von `votes_de_p*.json`, Ständerat `index_p*.json` nach Datum, wie `abstimmungen.json`): neue, entfallene, und pro gemeinsamer Abstimmung die geänderten Felder je Sprache (`votes_<lang>_p*.json`).
  - `ballots`: Einzelstimmen pro gemeinsamer Abstimmung (`votings/<id>_p*.json`), zugeordnet über die Kennung des Ratsmitglieds: Anzahl anders, neu, entfallen, die geänderten Felder und die Wechsel der Stimmcodes (`+>-`). Kennungen und Namen von Ratsmitgliedern stehen nie im Bericht, im Log oder in der Zusammenfassung.
  - `businesses`: Geschäfte der Session (`businesses/<id>_<lang>.json`): neue, entfallene, geänderte Felder je Sprache. Dasselbe Geschäft zählt in jeder Session, in der es vorkommt.
  - `session` und `topics`: Sessionsangaben (`session*.json`) und Sachbereiche (`topics_<lang>.json`), geänderte Felder je Sprache.
  - Feldpfade mit Punkten (`result.+`, `business.title`), Listen gleicher Länge Element für Element (`drafts[].title`), sonst als Ganzes. Nie verglichen: `recheck.ignore_fields` (`all` für jede Art, sonst pro Art; ein Eintrag gilt auch als Endstück nach einem Punkt): `metaData.lastUpdate` ändert sich bei jedem nächtlichen Import der Schnittstelle ohne neuen Inhalt; `vote` in den Einzelstimmen ist eine Kopie der Abstimmung, die unter `votes` verglichen wird. Ebenfalls nicht verglichen: `groupnames_*` (Fraktionsnamen fr und it aus der ersten Abstimmung) und die Seitenangaben der Schnittstelle.
  - Ohne Snapshot im Vergleichsstand gilt alles als neu (`baseline: null`), ohne Abstimmungen im neuen Abruf alles als entfallen.
- Zusätzlich pro Session `validation`: ob der neue Snapshot die Prüfung des Abrufs bestünde (Einzelstimmen gleich Resultat, `transform.load_session`); `ok` oder die erste Zeile des Fehlers. Nur Hinweis, kein Einfluss auf den Exit-Code. `baselineAfterEnd`: ob der Vergleichsstand nach dem letzten Sessionstag abgerufen wurde.
- Bericht (JSON, `--report`): `council`, `legislature`, `checkedAt`, `scheduleVersion`, `settings`, `baseline`, `recheck` (Ordner), `sessions` (pro Session `id`, `name`, `end`, `baseline` und `recheck` = Snapshot-Namen, `baselineAfterEnd`, `validation`, `totals`, `votes`, `businesses`, `session`, `topics`, bei Fehler `error`), `totals` (Summe pro Art), `differences`, `errors`. `totals.votes` = neue + entfallene + Abstimmungen mit geänderten Feldern, `totals.ballots` = Einzelstimmen anders + neu + entfallen, `totals.businesses` = neue + entfallene + geänderte Geschäfte, `totals.session` und `totals.topics` = Anzahl geänderter Feldpfade. Log: eine Zeile pro Session und eine pro Abstimmung oder Geschäft mit Unterschied; letzte Zeile `differences=true|false`. `--summary` hängt eine Tabelle in Markdown an (für `GITHUB_STEP_SUMMARY`).
- Exit-Code: 2, wenn ein Abruf oder das Lesen einer Session scheiterte (die übrigen Sessionen laufen weiter, der Bericht nennt den Fehler) oder der Abruf gar nicht beginnen konnte (z. B. ohne `PARL_API_KEY`); sonst 1, wenn eine Art aus `recheck.exit_on` einen Unterschied hat (`differences`); sonst 0. Arten ausserhalb von `exit_on` stehen trotzdem im Bericht.
- Dauer (gemessen an den Downloadzeiten der Snapshots der Legislatur 52 vom 11.12.2026, rund 0,2 Sekunden pro Anfrage): Nationalrat 15 abgeschlossene Sessionen rund 10 000 Anfragen, rund 35 Minuten; Ständerat 12 Sessionen rund 5000 Anfragen, rund 15 Minuten. Rund die Hälfte der Anfragen sind Geschäfte (drei Sprachen). Der Vergleich danach dauert im Nationalrat rund 3 Minuten und braucht rund 1,2 GB Speicher; die neuen Rohdaten brauchen so viel Platz wie das entpackte `rohdaten.tar.gz` (Nationalrat rund 2 GB). Kürzer mit `recheck.max_days_since_end` oder `--sessions`.
- Übernahme einer gemeldeten Korrektur: [betrieb.md](betrieb.md), «Nachkontrolle und Übernahme einer Korrektur».

## Datenquelle ws.parl.ch (geprüft am 6.12.2026)

- Registrierung unter ws.parl.ch, der Schlüssel geht im Header `X-API-KEY` mit. Das Projekt hat einen Schlüssel.
- Die Endpunkte sind in einer Swagger/OpenAPI-Spezifikation dokumentiert. Der Adapter wird gegen diese Spezifikation gebaut, sobald das Repo verknüpft ist. Aus dieser Umgebung ist ws.parl.ch nicht erreichbar.
- Die alten Schnittstellen werden abgeschaltet: ws-old.parlament.ch spätestens Ende 2027, ws.parlament.ch spätestens Ende 2028.
- Bedingungen: Quelle «Parlamentsdienste der Bundesversammlung, Bern» nennen, nicht wie eine amtliche Publikation auftreten, Daten inhaltlich nicht verändern, Downloaddatum deutlich zeigen.
- Der Schlüssel liegt nur als GitHub-Secret und in einer lokalen `.env`, nie im Code.

## Offene Punkte

- Regeln des Monitors: Schwelle für gespaltene Fraktionen, Gewichtung der Abstimmungstypen. Sie werden in Schritt 3 als Parameter angelegt und festgelegt.
- Verfahren für die Achse: Vorschlag ist eine Hauptkomponentenanalyse auf der Übereinstimmungsmatrix der Fraktionen. Es ist einfach, transparent und genügt bei rund sieben Fraktionen.

Quelle zur Schnittstelle: https://www.parlament.ch/de/über-das-parlament/fakten-und-zahlen/open-data-web-services
