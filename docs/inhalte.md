# Redaktionelle Texte

Stand: 16. Dezember 2026.

Die Texte der statischen Seiten liegen nicht mehr im Code, sondern als Inhaltsdateien in
`web/src/content/seiten/`. So lassen sie sich später im Editor bearbeiten (Entscheid 7.12.2026),
ohne Code anzufassen.

| Datei | Seite | Was darin steht |
| --- | --- | --- |
| `home.json` | Startseite | Titel, Grundsätze (Karten); der Sitzrechner in der Werkstatt hat seine Texte im Code |
| `nuggets.json` | Startseite, Session-Seite, Ratsseite, Abstimmung, Fraktion und Legislatur (im Editor eigene Seite) | Häppchen: kurze Erklärungen, die neben Grafiken aufklappen (Frage, Kernsatz, Erklärung, Grundlage) |
| `about.json` | Über uns | ganze Seite |
| `strategy.json` | Angebot | ganze Seite |
| `method.json` | Methode | Kicker, Titel, Einleitung, Titel und Lead jedes Abschnitts |
| `data.json` | Daten | Kicker, Titel, Einleitung, Titel und Lead der Abschnitte (ohne Lead «Aktualisierung») |

Jedes Feld hat Deutsch, Französisch und Italienisch nebeneinander. Aufzählungen und Karten sind Listen
mit einer `id` pro Eintrag; Anzahl und Reihenfolge gelten für alle drei Sprachen. Jede Seite hat
`seo.title` (höchstens 60 Zeichen) und `seo.description` (höchstens 160 Zeichen) für Vorrendern,
Sitemap und Suchmaschinen.

Was bleibt im Code: Sätze, die aus Daten oder Regeln gerechnet werden (Muster, Anteile, Sitze,
Schwellen), Grafikbeschriftungen, Navigation und auf Methode und Daten alles unter den Leads
(Genauer-Texte, Schritte, Tabellen, Beispiele) sowie der Lead «Aktualisierung», der aus dem Zeitplan
entsteht (Entscheid 7.12.2026: dort nur Titel und Leads).

Werte aus den Regeln stehen in den Leads als Platzhalter, etwa `{minVotes}` oder `{sideShare}`. Die
Website setzt sie aus dem Export ein (`fill` in `web/src/content/index.ts`); welche Platzhalter ein
Feld hat, steht im Schema, und jeder muss in jeder Sprache vorkommen.

## Aufbau und Prüfung

- `web/src/content/schema.json` beschreibt jedes Feld: `plain` (ohne Auszeichnung), `rich`
  (`**fett**`, `*kursiv*`, `[Text](Ziel)`), `list` (Aufzählung oder Absätze) und `cards` (Titel und
  Text), dazu Höchstlängen und die erlaubte Anzahl Einträge.
- `web/scripts/check-content.mjs` prüft die Dateien gegen das Schema, bevor gebaut wird
  (`npm run build`, auch im Deploy). Fehler brechen den Build ab; online bleibt der letzte gute Stand.
  Geprüft werden alle drei Sprachen, erlaubte Auszeichnung und Linkziele, eindeutige `id`, Anzahl der
  Einträge, Längen, das schmale Leerzeichen im Französischen und dass keine Ziffern im Text stehen:
  Zahlen aus Regeln oder Daten setzt die Website selbst ein (Hinweis Datenintegrität).
- Grenze der Ziffernsperre: Ausgeschriebene Zahlen («dreissig», «zwei Drittel») erkennt sie nicht.
  Werte aus Regeln gehören trotzdem immer in einen Platzhalter (Supervision CE2). Der Lead
  «Abdeckung» auf der Seite Daten darf Ziffern enthalten (Jahre ab 2015 bzw. 2022); später als
  Platzhalter aus den Daten (CE4).
- Häppchen (`nuggets.json`): Die Einträge sind fest (`ids` im Schema: `fraktion`, `mehrheit`,
  `raete`, `reise`, `differenzen`, `kommission`, `session`, `geschlossen`, `legislatur`), weil die Website jedes
  einer Grafik oder einem Seitenkopf zuordnet; Text ändern und umordnen geht, Hinzufügen und Löschen nur per PR (dabei `NuggetId` in `web/src/content/index.ts`
  nachführen). Im Feld «Grundlage» sind Ziffern nur als Artikelnummer nach «Art.» erlaubt (`digits: "articles"`,
  z. B. «Art. 148, 149 und 156», auch Bereiche «Art. 89 bis 93», «art. 89 à 93», «art. 84 e da 89 a
  93»): Fundstellen von Gesetzen sind keine Zahlen aus Regeln oder Daten (A45). Die Kataloge geben
  sie als `m.nuggets.<id>` heraus.
- `npm test` probt die Prüfung mit typischen Fehlern.
- Die Website importiert die Dateien beim Build. Zur Laufzeit wird nichts nachgeladen.

## Editor

Der Editor zeigt die echte Website mit denselben Komponenten (Entscheid 7.12.2026).

- **Starten (lokal):** in `web/` `npm run editor`, dann <http://localhost:5174/de/>. Ohne Anmeldung, nur
  auf dem eigenen Rechner. «Lokal speichern» schreibt die geänderten Dateien nach
  `web/src/content/seiten/`.
- **Bedienung:** Text auf der Seite anklicken, ändern, mit Enter oder «Übernehmen» bestätigen, Esc
  bricht ab. In Feldern mit Auszeichnung gibt es Fett, Kursiv und Link. Platzhalter wie `{minVotes}`
  erscheinen als graue Marken und lassen sich nur verschieben oder löschen (die Prüfung verlangt sie).
  Beim Darüberfahren zeigen Karten und Aufzählungen Knöpfe: nach vorne, nach hinten, danach einfügen,
  löschen; Anzahl und Reihenfolge gelten für alle drei Sprachen.
- **Rechte Spalte:** alle Felder der Seite, auch die unsichtbaren (Titel und Beschreibung für
  Suchmaschinen). Ein gewähltes Feld zeigt Deutsch, Französisch und Italienisch nebeneinander.
  Fehler der Prüfung erscheinen sofort; mit Fehlern lässt sich nichts speichern oder veröffentlichen.
  Ist Deutsch geändert, aber Französisch oder Italienisch nicht, weist der Editor darauf hin.
- **Technik:** eigener Einstieg `web/editor.html` mit `vite.editor.config.ts` (Modus `editor`), Build nach
  `web/dist-editor/` (`npm run build:editor`, Adresse `/redaktion/`, ein Skript und ein Stil). Nur im Modus
  `editor` lesen die Kataloge die Texte live und tragen unsichtbare Marken (Zeichen ohne Breite), über
  die ein Klick das richtige Feld findet; im Build der Website fällt dieser Teil weg.

## Zugang auf der Website und Veröffentlichen

Unter `https://politmap.ch/redaktion/` läuft derselbe Editor mit Anmeldung. Einrichtung:
[betrieb.md](betrieb.md), Abschnitt Redaktion.

- **Anmeldung:** ein Konto (Entscheid 7.12.2026), Passwort und sechsstelliger Code aus einer
  Authenticator-App (TOTP, RFC 6238); statt des Codes gilt jeder Notfallcode einmal. Nach fünf
  Fehlversuchen 15 Minuten Sperre für diese Adresse, nach zwanzig für alle. Abmeldung nach 30 Minuten ohne Aktivität, spätestens nach 8 Stunden.
  Die Seiten sind für Suchmaschinen gesperrt und lassen sich nicht in andere Seiten einbetten.
- **Passkeys** (Entscheid 16.12.2026, zusätzlich; Passwort, App-Code und Notfallcodes gelten weiter):
  Auf der Anmeldeseite steht oben «Mit Passkey anmelden» (nur wenn ein Passkey eingerichtet ist und
  der Browser es kann), darunter das Formular. Unter «Konto» hinzufügen (höchstens zehn, Name
  höchstens 40 Zeichen), umbenennen und löschen. Hinzufügen und Löschen nur in den ersten 5 Minuten
  nach einer Bestätigung mit Passwort und App-Code (Formular «Bestätigen» oder Anmeldung mit
  Passwort und App-Code); eine Anmeldung mit Passkey oder Notfallcode zählt nicht (Entscheid
  16.12.2026). Löschen fragt in einem zweiten Schritt «Wirklich löschen?», Umbenennen geht ohne
  Bestätigung. Der Zähler des Geräts darf nur steigen (beide 0 heisst «ohne Zähler»; WebAuthn §7.2
  Schritt 17). Ein Passkey gilt nur unter der Adresse, unter der der erste
  eingerichtet wurde (`rp_id` in `zustand.json`; ohne Passkeys gilt beim nächsten wieder die
  Adresse der Anfrage). Fehlversuche zählen in dieselbe Sperre. Technik: Bibliothek
  report-uri/passkeys-php als feste Kopie in `deploy/redaktion/passkeys/` (README dort),
  Browserteil `deploy/redaktion/passkey.js`, Proben in `tests/redaktion_test.php` und
  `tests/test_redaktion.py` (Browser-Test nur mit Playwright, sonst übersprungen).
- **Veröffentlichen:** Der Zugang (`deploy/redaktion/index.php`) legt die geänderten Seiten als Entwurf
  ab und startet auf GitHub den Workflow «Inhalte» (`.github/workflows/inhalte.yml`) mit der Nummer
  des Entwurfs. Der Workflow holt den Entwurf über HTTPS, schreibt nur
  `web/src/content/seiten/<seite>.json` (KI-Texte siehe «Dashboard KI-Texte»), prüft wie die CI
  (`check-content`, `npm test`, Build) und
  übernimmt die Änderung dann ohne Pull Request nach main (Entscheid 7.12.2026). Danach startet er
  den Upload, ausser `DEPLOY_PAUSED` ist gesetzt. Online nach meist 5 bis 10 Minuten.
- **Was sich geändert hat** (Supervision CE3): Liste «Feld, vorher, neu» in der Zusammenfassung des
  Laufs und im Commit-Text; unter «Konto» im Zugang die letzten Läufe mit Link.
- **Abgelehnt:** Findet eine Prüfung etwas, bleibt main unverändert und online der bisherige Text. Der
  Editor prüft dieselben Regeln schon beim Tippen, eine Ablehnung ist also selten (z. B. wenn main sich
  gleichzeitig geändert hat). Jeder Entwurf nennt pro Seite den Hash der Datei, die der Editor geladen
  hatte; weicht main davon ab (z. B. neuer Name in allen Texten), lehnt der Workflow ab, statt das Neuere
  zu überschreiben. Dann Editor neu laden und die Änderung noch einmal machen.
- **Sicherheit** (Vorschlag Deploy-Thread, 7.12.2026): Das Hosting hält nur ein Token mit
  «Actions: Read and write», kein Schreibrecht auf den Code. Den Commit macht GitHub selbst, im Job ohne
  fremde Pakete, und nur mit Dateien unter `web/src/content/seiten/`. Wer das Hosting übernimmt, kann
  höchstens Text einreichen, der dieselben Prüfungen besteht. Der Entwurf ist mit einer zufälligen
  Nummer (128 Bit) zwei Stunden abrufbar; er enthält nur Text, der danach öffentlich ist.
- **Nach dem Veröffentlichen** zeigt der Editor bis zum nächsten Upload noch den alten Stand, weil er
  die Texte aus dem Build liest. Erst nach dem Upload neu laden und weiterarbeiten.

## Dashboard KI-Texte

Zweite Ansicht des Editors für die KI-Texte pro Geschäft (`content/businesses/<id>.yaml`, Methode in
[texte.md](texte.md)): oben im Editor der Umschalter «Seitentexte | KI-Texte», Adresse
`/redaktion/de/ki-texte/` (lokal `/de/ki-texte/`). Code: `web/src/editor/KiTexte.tsx`, Datenmodell und
Entwurf in `kiModel.ts` (Probe `web/scripts/ki-model.test.mjs`).

- **Daten:** `GET api/ki-texte` liefert die Datei, die `monitor texts dashboard` beim Website-Lauf
  schreibt (`redaktion/ki-texte.json`, nur angemeldet; ohne Datei 404). Sie nennt alle Geschäfte der
  Legislatur mit Abstimmung, auch solche ohne Text, mit Sätzen, Belegen, Befunden (hart oder
  übersteuert markiert), Verlauf und dem Hash der Datei auf main. Das Dashboard zeigt also den Stand von main beim letzten
  Website-Lauf, nicht den der Website; der Vermerk «auf der Website» im Geschäft sagt, was im Export
  steht.
- **Lesen:** Kopf mit Session-Wahl («Alle», vorgewählt: alle Geschäfte der Datei, auch über mehrere
  Legislaturen, mit Auswahl der Session; «Aktuelle Session»: die neuste Session der Datei; nicht in
  der Adresse, `scopeOptions` in `kiModel.ts`), Kacheln als Filter (ganz, teilweise, nichts
  freigegeben, Quelle geändert, abgelehnt, zu wenig amtlicher Text, noch ohne Text), Balken «Stand
  der Freigabe» mit Anzahl und Prozent, Suche nach Nummer oder Titel, Filter «Grund», Tabelle mit
  dem Status jeder Textart. Ein Klick auf die Nummer öffnet das Geschäft (am Desktop daneben, am
  Handy über der Liste, Esc schliesst): Textart und Sprache wählen, Sätze mit ihren Befunden und
  Belegen, Befunde ohne Satz, Verlauf, Wortlaut vor dem Neuschreiben. Wortlaut: «freigegeben», «von
  Hand freigegeben», «gesperrt», «fehlt», «abgelehnt», «zu wenig amtlicher Text», «noch ohne Text»
  (nie «frei»).
- **Freigeben:** pro Textart, die Sprachen einzeln abhaken. Eine Freigabe von Hand lässt die Textart in
  dieser Sprache trotz KI-Befund oder weicher Regel erscheinen und verfällt, sobald sich ihr Text
  ändert. Harte Regeln (Name eines Ratsmitglieds, Satz ohne Beleg, Beleg unbekannt, Belegmarke,
  Zitat nicht im amtlichen Text, Text fehlt, falsche Sprache) sperren weiter, ausser die Freigabe
  übersteuert sie ausdrücklich, pro Sprache und Regel (seit `config/texts.yaml` 0.18.0, Entscheid
  der Redaktion vom 16.12.2026, `override` im Entwurf, docs/texte.md «Freigabe von Hand»). Im Feld
  «… freigeben» steht bei einer Sprache mit hartem Befund «harte Regel: …» und ein eigenes Häkchen
  «harte Regel übersteuern» mit den Regeln, für die es gilt; die Sprache lässt sich erst freigeben,
  wenn es gesetzt ist. Die Freigabe nennt dann für diese Sprache alle harten Regeln, die dort gelten
  (auch Befunde ohne Textart, etwa ein Zitat nicht im amtlichen Text; ein solcher Befund ist erst
  übersteuert, wenn die Textart in allen Sprachen von Hand freigegeben ist und ihn in jeder
  übersteuert). Übersteuern nur, wenn die Regel irrt; sonst den Satz bearbeiten oder neu schreiben
  lassen. Das Übersteuern verfällt wie die Freigabe mit jeder Änderung des Texts, eine andere harte
  Regel sperrt wieder. Eine Sprache ohne Text lässt sich nie freigeben («Text fehlt» lässt sich nicht
  übersteuern). Übersteuerte Befunde zeigt das Dashboard als «übersteuert» statt «hart»
  (`findings[].overridden`), die übersteuerten Regeln einer gültigen Freigabe neben dem Zustand
  (`kinds[K].overridden`). Vorgewählt sind nur Sprachen ohne gültige Freigabe und ohne harten Befund;
  das Übersteuern ist nie vorgewählt. Gültig freigegebene Sprachen stehen abgehakt und aus da, mit
  ihrem Übersteuern (eine neue Freigabe fügt Sprachen hinzu, aufheben geht nur mit «Eingriff
  aufheben»). «Von Hand freigegeben» zeigt das Dashboard nur, wo die Freigabe gilt (`langs` = `hand`,
  Hash passt); eine verfallene Sprache steht als «ohne Wirkung» daneben und braucht bei hartem Befund
  ein neues Übersteuern. Logik in `approveOptions` und `approveChoice` (`kiModel.ts`).
- **Ablehnen** (die Textart erscheint nie, kein Modell schreibt sie neu; beim Kurztext erscheint dann
  nichts vom Geschäft, das Dashboard sagt es) und **Eingriff aufheben** (zurück zur automatischen
  Prüfung).
- **Bearbeiten:** Jeder Satz wird zum Textfeld, die Belege sind eine Auswahl aus der Belegliste des
  Geschäfts; «Satz löschen» entfernt ihn. Die Bearbeitung zählt als Prüfung: Die Textart gilt danach in
  dieser Sprache als von Hand freigegeben, ohne zweite KI-Prüfung; die Regeln laufen nach dem Speichern
  neu, und ein bisheriges Übersteuern dieser Sprache fällt weg. Nennt eine Bearbeitung ein
  Ratsmitglied (mehr Befunde `person_name` als vorher), übernimmt der Workflow den ganzen Entwurf
  nicht, damit kein Name ins öffentliche Repo kommt; ausser derselbe Entwurf gibt diese Textart in
  dieser Sprache frei und übersteuert «Name eines Ratsmitglieds» (die Regel kennt nur Nachnamen und
  trifft auch gleichlautende Wörter). Darum bietet das Feld «… freigeben» bei einer bearbeiteten
  Sprache das Häkchen «harte Regel übersteuern» immer an, dann auch für «Name eines Ratsmitglieds»;
  gesetzt kommt die Sprache in die Freigabe. Das Bearbeitungsfeld sagt es. Nur setzen, wenn der Satz
  sicher kein Ratsmitglied nennt. Satznummern zählen ab 1 im Stand der Datei, wie in den Befunden.
- **Entwurf und Speichern:** Alle Aktionen sammeln sich als Entwurf, auch über mehrere Geschäfte (Leiste
  unten, mit Liste und «Entfernen»). Ablehnen oder Aufheben und Bearbeiten derselben Textart schliessen
  sich aus. «Speichern» schickt den Entwurf an `POST api/publish` als Teil `businesses` (pro Geschäft
  `base` = Hash der Datei, `actions` mit `approve`, Sprachen und bei Bedarf `override` =
  `{Sprache: [Regeln]}`, `reject` oder `reset`, `edits` mit Satz, Text und Belegen oder `delete`). Der
  Zugang prüft Form und Grösse (Ids, Hash, Textarten, Sprachen, Satznummer, Textlänge, Belege;
  `override` nur bei `approve`, als nicht leeres Objekt, jede Sprache unter `languages` derselben
  Aktion, jede Liste nicht leer, jede Regel aus `HARD_CHECKS` in `deploy/redaktion/lib.php` und je
  Sprache einmal) und startet «Inhalte» wie bei den Seitentexten. `HARD_CHECKS` steht fest im Zugang
  (wie `KINDS` und `LANGS`), nicht aus `ki-texte.json` gelesen, damit die Prüfung auch ohne oder mit
  veralteter Dashboard-Datei gleich bleibt; `tests/test_redaktion.py` vergleicht die Liste mit
  `review.hard_checks` in `config/texts.yaml`. Wartet schon eine Übernahme «Inhalte», startet der Zugang nichts (409, ein neuer Start
  verdrängte sie still); der Editor behält Entwurf bzw. Änderungen und zeigt die Meldung. Das gilt auch
  für die Seitentexte. Die Rückmeldung richtet sich nach dem Teil: Seitentexte sind nach der Übernahme
  online, KI-Texte erst mit dem Datenlauf. Bis zum nächsten Website-Lauf zeigt das Dashboard den
  alten Stand; ein übermitteltes Geschäft lässt sich bis dahin nicht weiter ändern (der Workflow
  lehnte ab, weil sich die Datei inzwischen geändert hat).
- **Im Workflow «Inhalte»:** Mit `businesses` lädt der Job «pruefen» die Rohdaten der Legislaturen der Geschäfte im Entwurf (aus `source.snapshot` ihrer Datei) und
  führt `python -m pipeline.texts apply-draft` aus: Der Hash muss zur Datei auf main passen (sonst
  Abbruch, Dashboard neu laden), geändert werden nur `review.kinds`, `review.history` und die Sätze,
  danach Regeln und Status neu, dann `tests/test_texts_content.py`. Erlaubt sind danach nur
  `web/src/content/seiten/*.json` und `content/businesses/<id>.yaml` der Geschäfte im Entwurf, nur
  geändert. Die Zusammenfassung des Laufs nennt neue harte Befunde und die übersteuerten Regeln; der
  Commit nennt nur Nummer, Textart, Aktion, Sprache, Satznummer und übersteuerte Regeln
  (`web/scripts/apply-draft.mjs`, z. B. «26.4901: Zusammenfassung freigegeben (de, fr), übersteuert
  fr: sentence_without_fact»), nie Satztext. Danach baut der Website-Lauf neu (frische
  Daten im Dashboard), die KI-Texte der Website ändern sich dabei nicht.
- **Auf der Website** erscheinen Freigaben und Bearbeitungen erst mit dem nächsten Datenlauf (Zeitplan)
  oder mit «Jetzt veröffentlichen». Das sagt auch der Hinweis oben im Dashboard.
- **Laufknöpfe:** «Text schreiben lassen» (Geschäft noch ohne Text, etwa 2 Rappen), «Neu schreiben
  lassen» (gesperrte oder fehlende Textart ohne Eingriff, mit den Befunden als Hinweis, etwa 1 Rappen;
  nur wo der Lauf es tut, also mit den Bedingungen aus [texte.md](texte.md), «Erzwungene Läufe», soweit
  die Daten sie zeigen: `review.status` unreviewed, KI-Prüfung im Verlauf und für jede Textart ohne
  Eingriff aktuell, jeder Befund fail an einer Textart, bzw. bei nicht übersetztem Text Regelbefunde in
  de; sonst steht der Grund da, `rewriteOption` in `kiModel.ts`), «Von Grund auf neu schreiben lassen»
  (Quelle geändert, Geschäft abgelehnt oder eine Textart von Hand abgelehnt; schreibt immer das ganze
  Geschäft neu, alle Freigaben, Ablehnungen und Bearbeitungen fallen weg, der Verlauf bleibt, etwa
  2 Rappen) und «Jetzt veröffentlichen» (Datenlauf, ohne KI-Kosten, 10 bis 20 Minuten auf GitHub).
  Jeder Knopf zeigt zuerst, was passiert und was es kostet; erst «Lauf starten» startet. Danach ist der
  Knopf gesperrt, bis alle Läufe dieser Art seit dem Start unter «Letzte Läufe» fertig sind oder die
  Seite neu geladen ist; nach einem KI-Lauf lassen sich im Geschäft bis zum Neuladen auch keine
  Freigaben oder Bearbeitungen mehr sammeln (der Lauf ändert die Datei). Liegt für das Geschäft etwas im
  Entwurf, gibt es keinen Laufknopf, bis er gespeichert oder verworfen ist. `POST api/lauf` startet
  `texte.yml` (`mode` run, `publish` direct, `session` = neuste Session des Geschäfts, `ids` = Nummer,
  `kinds` und `force` nur wenn gesetzt) bzw. den Datenlauf (Ziel als Konstante `PUBLISH_RUN` in
  `deploy/redaktion/lib.php`, vorläufig `zeitplan.yml` mit `publish`). Wartet in derselben Gruppe schon
  ein Lauf, startet nichts (ein neuer Start verdrängte ihn), das Dashboard meldet es. «Letzte Läufe»
  (`GET api/laeufe`) zeigt die neusten Läufe von KI-Texte, Inhalte und Datenlauf mit Status und Link.
- **Lokal:** `npm run editor`, dann <http://localhost:5174/de/ki-texte/>. Daten aus der Datei in der
  Umgebungsvariable `KI_TEXTE` (z. B. `KI_TEXTE=/pfad/ki-texte.json npm run editor`), sonst
  `web/.ki-texte.json` (nicht im Git), sonst die erfundenen Testdaten `web/scripts/fixtures/ki-texte.json`.
  Speichern und Laufknöpfe sind lokal nur ein Trockenlauf: nichts an GitHub, keine Kosten; der Entwurf
  liegt danach zum Nachprüfen im temporären Ordner (`politmap-ki-entwurf.json`).
- **Sicherheit:** wie bei den Seitentexten. Das Token des Zugangs konnte schon vorher jeden Workflow
  starten; neu startet der Zugang selbst `texte.yml` (Kosten pro Klick, Deckel in `config/texts.yaml`)
  und den Datenlauf. Nach main kommen KI-Texte nur über «Inhalte» mit denselben Prüfungen.
