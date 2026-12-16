# Redaktionelle Texte

Stand: 11. Dezember 2026.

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
- **Veröffentlichen:** Der Zugang (`deploy/redaktion/index.php`) legt die geänderten Seiten als Entwurf
  ab und startet auf GitHub den Workflow «Inhalte» (`.github/workflows/inhalte.yml`) mit der Nummer
  des Entwurfs. Der Workflow holt den Entwurf über HTTPS, schreibt nur
  `web/src/content/seiten/<seite>.json`, prüft wie die CI (`check-content`, `npm test`, Build) und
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
