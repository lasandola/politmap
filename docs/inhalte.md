# Redaktionelle Texte

Stand: 22. Dezember 2026.

Die Texte der statischen Seiten liegen nicht mehr im Code, sondern als Inhaltsdateien in
`web/src/content/seiten/`. So lassen sie sich später im Editor bearbeiten (Entscheid 7.12.2026),
ohne Code anzufassen.

| Datei | Seite | Was darin steht |
| --- | --- | --- |
| `home.json` | Startseite | Titel, Grundsätze (Karten); der Sitzrechner in der Werkstatt hat seine Texte im Code |
| `nuggets.json` | Startseite, Session-Seite, Ratsseite, Geschäft, Geschäftsliste, Abstimmung, Fraktion und Legislatur (im Editor eigene Seite) | Häppchen: kurze Erklärungen, die neben Grafiken aufklappen (Frage, Kernsatz, Erklärung, Grundlage) |
| `workshop.json` | Werkstatt (im Editor eigene Seite) | Je Frage drei kurze Erklärungen: worum es geht, was es zeigt, wozu (Felder `what`, `says`, `use`) |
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
  `raete`, `reise`, `differenzen`, `kommission`, `session`, `geschlossen`, `legislatur`,
  `schluss`, `vorstoss`), weil die Website jedes
  einer Grafik oder einem Seitenkopf zuordnet; Text ändern und umordnen geht, Hinzufügen und Löschen nur per PR (dabei `NuggetId` in `web/src/content/index.ts`
  nachführen). Im Feld «Grundlage» sind Ziffern nur als Artikelnummer nach «Art.» erlaubt (`digits: "articles"`,
  z. B. «Art. 148, 149 und 156», auch Bereiche «Art. 89 bis 93», «art. 89 à 93», «art. 84 e da 89 a
  93»): Fundstellen von Gesetzen sind keine Zahlen aus Regeln oder Daten (A45). Die Kataloge geben
  sie als `m.nuggets.<id>` heraus.
- Werkstatt (`workshop.json`): Die Einträge sind fest (`ids` im Schema, gleich den Ankern der Fragen:
  `robust`, `by-type`, `per-business`, `axis`, `axis-experts`, `cohesion`, `calculator`, `flow`);
  Hinzufügen und Löschen nur per PR (dabei `WorkshopExplainId` in `web/src/content/index.ts` nachführen).
  Die Sätze gelten für Session und Legislatur und nennen keine Zahlen; die Rechnung erklärt die
  Einleitung darunter im Code.
- `npm test` probt die Prüfung mit typischen Fehlern.
- Die Website importiert die Dateien beim Build. Zur Laufzeit wird nichts nachgeladen.

## Editor

Der Editor zeigt die echte Website mit denselben Komponenten (Entscheid 7.12.2026).

- **Starten (lokal):** in `web/` `npm run editor`, dann <http://localhost:5174/de/>. Ohne Anmeldung, nur
  auf dem eigenen Rechner. «Lokal speichern» schreibt die geänderten Dateien nach
  `web/src/content/seiten/`.
- **Bedienung:** Text auf der Seite anklicken, ändern, mit Enter oder «Übernehmen» bestätigen, Esc
  bricht ab. Wer stattdessen etwas anderes öffnet (Text, Seite, Sprache, Ansicht), behält das Getippte im
  Entwurf. In Feldern mit Auszeichnung gibt es Fett, Kursiv und Link. Platzhalter wie `{minVotes}`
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
  den Upload, ausser `DEPLOY_PAUSED` ist gesetzt, und die CI auf main ([betrieb.md](betrieb.md), «CI
  nach Commits aus Actions»). Online nach meist 5 bis 10 Minuten.
- **Was sich geändert hat** (Supervision CE3): Liste «Feld, vorher, neu» in der Zusammenfassung des
  Laufs und im Commit-Text; unter «Konto» im Zugang die letzten Läufe mit Link.
- **Abgelehnt:** Findet eine Prüfung etwas, bleibt main unverändert und online der bisherige Text. Der
  Editor prüft dieselben Regeln schon beim Tippen, eine Ablehnung ist also selten (z. B. wenn main sich
  gleichzeitig geändert hat). Jeder Entwurf nennt pro Seite den Hash der Datei, die der Editor geladen
  hatte; weicht main davon ab (z. B. neuer Name in allen Texten), lehnt der Workflow ab, statt das Neuere
  zu überschreiben. Dann Editor neu laden und die Änderung noch einmal machen.
- **«Bitte noch einmal veröffentlichen»:** Haben sich auf main seit dem Start die Prüfregeln für die
  Texte im Entwurf geändert (Seitentexte: `check-content.mjs`, `rules.ts`, `schema.json`; KI-Texte:
  `TEXTE_REGELN` und `CHECKS_REGELN` in `inhalte.yml`), übernimmt der Workflow nichts, damit kein nach alten Regeln
  geprüfter Text nach main kommt. Einfach noch einmal veröffentlichen; andere Änderungen auf main
  stören nicht, ausser an den Dateien des Entwurfs (dann Editor neu laden, siehe oben).
- **Sicherheit** (Vorschlag Deploy-Thread, 7.12.2026): Das Hosting hält nur ein Token mit
  «Actions: Read and write», kein Schreibrecht auf den Code. Den Commit macht GitHub selbst, im Job ohne
  fremde Pakete, und nur mit Dateien unter `web/src/content/seiten/`. Wer das Hosting übernimmt, kann
  höchstens Text einreichen, der dieselben Prüfungen besteht. Der Entwurf ist mit einer zufälligen
  Nummer (128 Bit) zwei Stunden abrufbar; er enthält nur Text, der danach öffentlich ist.
- **Nach dem Veröffentlichen** zeigt die Seitenleiste drei Schritte: «Übermittelt», «Übernommen» (Lauf
  «Inhalte», alle 20 s nachgesehen, höchstens eine Stunde) und «Auf der Website» (nie von selbst erledigt).
  Wer neu lädt, sieht bis zum nächsten Upload noch den alten Stand, weil der Editor die Texte aus dem
  Build liest. Im selben Tab lässt sich weiterarbeiten: Der gesendete Text gilt als Stand, das nächste
  Veröffentlichen baut darauf auf. Was während des Sendens geändert wird, bleibt im Entwurf. Solange
  die Übernahme auf ihren Start wartet, ist «Veröffentlichen» gesperrt. Verlassen oder Neuladen mit
  Änderungen, die nicht gesendet sind (auch Getipptes im offenen Feld), warnt in jeder Ansicht. Wer dasselbe
  Feld in der Leiste anklickt, schliesst das offene Feld in der Vorschau; sein Text steht dann in der Leiste,
  das zuletzt Getippte gilt. «Neuen Stand laden» (Schritte und gesperrte Seite) lädt erst, wenn die Website
  das zuletzt Übernommene hat, sonst sagt es die Meldung. Bleibt die
  Antwort beim Senden aus, ist der Lauf vielleicht trotzdem gestartet: Die Meldung verweist auf «Konto», der
  Entwurf bleibt.
- **Gesendeter Entwurf der Seitentexte** (`pageTexts.ts`, Probe `web/scripts/page-texts.test.mjs`): gleich wie
  bei den KI-Texten (Abschnitt «Dashboard KI-Texte», «Gesendeter Entwurf»: Lauf finden, unbekannt, Grenzen,
  voller Speicher; gemeinsam sind `sentStore.ts`, `sentView.ts`, `Kept.tsx`), mit eigenem Schlüssel
  `monitor.seiten.gesendet.v1.…` und eigener Grenze von 10 Entwürfen. Unterschiede:
  - **Rot:** Der gesendete Text gilt nicht mehr als Stand. Die Seite zeigt wieder den Text von vorher, die
    Leiste bietet «Zurückholen», «Ansehen», «Neuen Stand laden» und «Löschen» an. Ist die Seite seit dem
    Senden weiter bearbeitet, bleibt alles stehen, das Gesendete und das Neue sind dann zusammen im
    Entwurf («Im Entwurf; bleibt hier aufbewahrt, bis du neu veröffentlichst»).
    Getipptes im offenen Feld zählt dabei als Bearbeitung, auch bei «Zurückholen».
  - **Gesperrt** (`lock`): Ist eine Seite vor dem Neuladen oder in einem anderen Tab gesendet und der Lauf noch
    offen, steht hier noch der alte Text; ein neuer Entwurf würde abgelehnt. Die Seite ist dann nur zu lesen,
    höchstens eine Stunde. Rot gibt sie frei, nach Grün geht es mit «Neuen Stand laden» weiter, sobald
    der Upload fertig ist. Wer vorher von Hand neu lädt, sieht den alten Text ohne Sperre.
  - **Eintrag weg** (in einem anderen Tab gelöscht, neu gesendet oder grün; `reconcile`): Der Tab fragt weiter
    nach dem Lauf. Grün gilt als Stand; ist er rot oder unbekannt, zeigt die Seite wieder den Text von vorher.
  - **Zurückholen** ersetzt ganze Seiten und nur, wenn die Seite keine eigene Änderung hat. Die Kopie nennt
    die Hashes aller Stände, aus denen der Text entstanden ist (`from`: geladen, dazwischen Gesendetes).
    Nur wenn einer davon der Stand im Tab ist, kommt der Text in den Entwurf; so geht auch ein zweiter
    Entwurf zurück, dessen erster schon übernommen oder rot ist. Zuerst liest der Editor die Hashes auf der
    Website (`meta` «politmap-seiten» in `editor.html`, geschrieben beim Bau, `vite.editor.config.ts`). Ist die
    Website neuer als der Tab, sagt die Meldung «zuerst «Neuen Stand laden», dann zurückholen».
    Fremdes wird nie überschrieben: Der Text bleibt dann unter «Ansehen» zum Kopieren (Feld für Feld).
- **Vertragstest** (Konzept M4, nach den drei Fehlläufen vom 16.12.2026, «unbekannte Angabe
  created»): `tests/test_inhalte_vertrag.py` in der CI (Python, mit Node 22, PHP, jq). Er baut
  Entwürfe für Seitentexte und KI-Texte mit dem Code des Editors (`tests/inhalte_editor.mjs` ruft
  `model.ts`, `kiModel.ts` und `draft.ts`, den Rumpf von POST api/publish), reicht sie im
  Zugang (PHP-Server) ein, holt sie über `api/entwurf/<id>` und führt die `run`-Skripte des Jobs
  «pruefen» aus `inhalte.yml` unverändert in einer Kopie des Repos aus. Ohne Netz: Rohdaten aus
  Testdaten statt «Rohdaten der KI-Texte laden», von «Prüfen wie die CI» nur `check-content`.
  Rot, wenn der Editor ein Feld dazunimmt oder weglässt (Liste `FORMS` im Test), der Zugang etwas
  ändert oder dazugibt (ausser `created`), die Prüfung ablehnt oder `inhalte.yml` einen Schritt
  bekommt, den der Test nicht kennt. Wer das Entwurfsformat ändert, führt Editor, `lib.php`,
  `apply-draft.mjs`, `pipeline/texts/review.py` und `FORMS` zusammen nach.

## Dashboard KI-Texte

Zweite Ansicht des Editors für die KI-Texte pro Geschäft (`content/businesses/<id>.yaml`, Methode in
[texte.md](texte.md)): oben die Navigation der Redaktion ([ui.md](ui.md), «Redaktion: Navigation»), Adresse
`/redaktion/de/ki-texte/` (lokal `/de/ki-texte/`). Code: `web/src/editor/KiTexte.tsx`, Datenmodell und
Entwurf in `kiModel.ts` (Probe `web/scripts/ki-model.test.mjs`).

- **Daten:** `GET api/ki-texte` liefert die Datei, die `monitor texts dashboard` beim Website-Lauf
  schreibt (`redaktion/ki-texte.json`, nur angemeldet; ohne Datei 404). Sie ist die Übersicht:
  alle Geschäfte der Legislatur mit Abstimmung, auch solche ohne Text, mit Zustand, Gründen,
  Eingriffen und dem Hash der Datei auf main, also alles für Liste, Filter und Balken. Sätze,
  Belege, Befunde (hart oder übersteuert markiert) und Verlauf liegen pro Session in
  `redaktion/quellen/ki-texte/<session>.json`, jedes Geschäft in der Datei seiner neusten Session.
  Das Dashboard lädt sie über `GET api/ki-texte/<session>` (nur angemeldet, genau vier Ziffern),
  wenn ein Geschäft dieser Session offen ist, danach bleiben sie im Speicher (`loadKiDetails`,
  `mergeDetails`). Nummer, Titel und Links stehen sofort da (Fokus auf der Überschrift), darunter
  «KI-Texte werden geladen …», bei einem Fehler die Meldung mit «Noch einmal laden»; der Entwurf
  bleibt. Laden und Geladen meldet eine feste Statusregion. Beim Suchen wartet das Laden kurz, damit
  nicht jeder Buchstabe eine Datei holt. Jede Session-Datei trägt die ganzen Einträge mit Hash: Ist
  sie neuer als die Übersicht, passen Sätze und Hash trotzdem zusammen. Ist sie älter (der Upload
  läuft Datei für Datei), lehnt das Dashboard sie ab: «Übersicht und Texte passen nicht zusammen;
  bitte in einigen Minuten noch einmal laden.» «Neuen Stand laden»
  holt Geschäfte im Entwurf und mit offenem Feld gleich ganz; scheitert das, bleibt der alte Stand.
  Grund der Teilung (M9.15): eine Datei mit allem hatte im Dezember 2026 17 MB (3,2 MB gepackt), die
  Übersicht hat 2 MB (0,2 MB gepackt). Eine Datei mit allem unter `businesses` liest der Editor
  weiter (Rollback, Testdaten). Das Dashboard zeigt also den Stand von main beim letzten
  Website-Lauf, nicht den der Website; der Vermerk «auf der Website» im Geschäft sagt, was im Export
  steht.
- **Aufbau** (Bedienung nach dem Entwurf vom 16.12.2026): Die Seite ist die Scrollfläche für die
  Arbeit; für sich scrollen nur die Leiste am Desktop (klebend, so hoch wie das Fenster über der
  Entwurfsleiste), die Liste «Im Entwurf» und die Warnung beim Speichern. Wie in Status klebt nur die
  Glas-Pille der Navigation oben (12 px vom Rand, über Inhalt neutrales Milchglas ohne Farbe, seit
  19.12.2026), der rote Kopf scrollt weg; Leiste, Geschäftskopf und Kartenköpfe kleben unter ihr (`--rn-clear` in
  `editor.css`, Höhe misst `RedNav.tsx`). Kopf kompakt: Navigation mit
  «Letzte Läufe» und «Jetzt veröffentlichen» als Fenster am Knopf (Fokus beim Öffnen auf seinem
  Titel; Esc oder Klick daneben schliesst, Esc gibt den Fokus an den Knopf zurück), «Kürzel», Session-Wahl («Alle», vorgewählt: alle Geschäfte der
  Datei, auch über mehrere Legislaturen, mit Auswahl der Session; «Aktuelle Session»: die neuste
  Session der Datei; nicht in der Adresse, `scopeOptions` in `kiModel.ts`), darunter eine Karte mit
  dem Balken «Stand der Freigabe» (Anzahl und Prozent als Text für Screenreader), den Filtern nach
  Stand (ganz, teilweise, nichts freigegeben, Quelle geändert, abgelehnt, zu wenig amtlicher Text,
  noch ohne Text, «Im Entwurf») und den Auswahlfeldern Session und «Grund». Am Desktop (ab 1100 px)
  steht links die Liste als schmale, klebende Leiste (Nummer, Titel, Sessionen, Marken K, Z, E für
  Kurztext, Zusammenfassung, Einfache Sprache mit Zeichen und Zustand als Text; im Entwurf
  gestrichelt; Suche nach Nummer oder Titel; ↑/↓), rechts das Geschäft; ohne Wahl ist das erste der
  Liste offen. Darunter sind Liste und Geschäft zwei Ansichten («Liste» oder Esc führt zurück). Das
  Geschäft: klebender Kopf (Nummer, Titel, voriges und nächstes, «Ganzes Geschäft ablehnen»), Titel,
  Links, Hinweisbänder, Sprungmarken 1 bis 3, dann je eine Karte für Kurztext, Zusammenfassung und
  Einfache Sprache mit de, fr und it nebeneinander (unter 900 px untereinander, pro Satz de, fr, it).
  Der Kopf jeder Karte klebt unter dem Geschäftskopf: Zustand der Datei → Zustand im Entwurf, Knöpfe.
  Pro Sprache ein Kopf mit Zustand, Schalter und Befunden ohne Satz, dann eine Zeile pro Satz mit
  Befunden und Belegen («Belege mit Zitat zeigen»). Unten «Weiter zu …» und «Läufe und Verlauf»
  (Laufknöpfe, Verlauf). Wortlaut: «freigegeben», «von Hand freigegeben», «gesperrt», «fehlt»,
  «abgelehnt», «zu wenig amtlicher Text», «noch ohne Text» (nie «frei»).
- **Freigeben:** pro Sprache ein Schalter «freigeben» (bzw. «von Hand freigeben», wo die Sprache schon
  automatisch freigegeben ist: schützt vor späteren Befunden). Er wirkt sofort im Entwurf, ohne
  weiteren Knopf (`setLang`). «Alle freigeben» im Kopf der Karte (bzw. «Freigeben: de, it») nimmt
  nur Sprachen, die noch nicht freigegeben sind und sich ohne Übersteuern freigeben lassen;
  automatisch freigegebene bleiben unberührt (`approveAllLangs`, `approveAll`). Eine Freigabe von
  Hand lässt die Textart in dieser Sprache trotz KI-Befund oder weicher Regel erscheinen und verfällt,
  sobald sich ihr Text ändert. Harte Regeln (Satz ohne Beleg, Beleg unbekannt, Belegmarke, Zitat nicht im amtlichen Text, Text fehlt, falsche Sprache) sperren weiter,
  ausser die Freigabe übersteuert sie ausdrücklich, pro Sprache und Regel (seit `config/texts.yaml`
  0.19.0, Entscheid der Redaktion vom 16.12.2026, `override` im Entwurf, docs/texte.md «Freigabe von
  Hand»). Nie übersteuerbar sind «Text fehlt» und «Zitat steht nicht im amtlichen Text»
  (`review.not_overridable`; die Website zeigt das Zitat als amtlichen Wortlaut, und die
  Nachrechnung sperrt jedes Zitat, das nicht im amtlichen Text steht).
  - Bei einer Sprache mit hartem Befund steht statt des Schalters das Häkchen «harte Regel
    übersteuern» mit «gilt für: …» (die Regeln), auch ohne Bearbeitung (Entscheid der Redaktion
    vom 21.12.2026; bis dahin eine Rückfrage «Übersteuern und freigeben»). Gesetzt gibt es die
    Sprache von Hand frei und übersteuert die Regeln, beides sofort im Entwurf (Meldung und
    Leiste wie bei jeder Änderung); der Befund heisst dann «übersteuert · Entwurf». Abgewählt
    nimmt es Übersteuern und Freigabe zurück (`setLang` mit `over`, `langOverridden`). Darunter
    steht «hart: …» (irrt die Regel nicht: den Satz bearbeiten oder neu schreiben lassen) bzw.
    «von Hand freigegeben · übersteuert: …». Übersteuert werden nur Regeln mit aktuellem hartem
    Befund in dieser Textart und Sprache (auch Befunde ohne Textart, etwa an einem Beleg; ein
    solcher Befund ist erst übersteuert, wenn die Textart in allen Sprachen von Hand freigegeben ist
    und ihn in jeder übersteuert; der Hinweis sagt es). Kommt ein neuer harter Befund dazu, ist das
    Häkchen wieder aus und die Sprache gesperrt, bis es neu gesetzt ist. Ein Übersteuern ohne
    Befund fällt beim Übernehmen weg (docs/texte.md, «Übersteuern nur mit Befund»).
  - Hat eine Sprache einen Befund, der sich nie übersteuern lässt, gibt es keinen Schalter, sondern
    «nicht freizugeben, nie übersteuerbar: …» (auch nicht für andere Regeln dieser Sprache, sie
    bliebe gesperrt). Bei «Zitat steht nicht im amtlichen Text» sagt ein Band oben im Geschäft, was
    hilft (`blockedHint`): Der Befund hängt an einem Beleg der Belegliste, nicht an einem Satz;
    Bearbeiten und «Neu schreiben lassen» ändern sie nicht, eine neue Belegliste schreibt nur «Von
    Grund auf neu schreiben lassen» (nach dem Ablehnen einer Textart). Eine Sprache ohne Text lässt
    sich nie freigeben.
  - Übersteuern nur, wenn die Regel irrt; sonst den Satz bearbeiten oder neu schreiben lassen. Das
    Übersteuern verfällt wie die Freigabe mit jeder Änderung des Texts, eine andere harte Regel
    sperrt wieder.
  - **Namen von Ratsmitgliedern** (seit `config/texts.yaml` 0.22.0, Entscheid vom 19.12.2026):
    «Name eines Ratsmitglieds» ist ein Hinweis wie «Form einer Bundesstelle» und sperrt nichts,
    auch nicht bei Vor- und Nachnamen. Im Mittelpunkt steht die Sache; ein Name gehört nur in den
    Text, wenn er für die Sache relevant ist, etwa die Urheberin oder der Urheber eines Vorstosses,
    sonst die Rolle (Urheberschaft, Kommission, Minderheit). Ob das so ist, entscheidet die
    Redaktion beim Lesen: Steht ein Name ohne Grund da, den Satz bearbeiten. Es gibt kein
    Übersteuern der Namensregel mehr, kein Häkchen «Namensregel übersteuern» und kein
    `kinds[K].fullName` in den Daten (bis 0.21.0 sperrte ein voller Name die Textart in dieser
    Sprache, ohne Übersteuern).
  - Anzeige: Ob ein harter Befund «übersteuert» oder «hart» ist, rechnet das Dashboard pro Textart
    und Sprache aus `kinds[K].overridden` (docs/texte.md, «Übersteuert erkennen»; `overriddenIn`),
    nicht aus `findings[].overridden`: Ein Befund ohne Textart kann in einer Textart übersteuert sein
    und in einer anderen nicht. Die übersteuerten Regeln einer gültigen Freigabe stehen neben dem
    Zustand.
  - Gültig von Hand freigegebene Sprachen (`langs` = `hand`, Hash passt) zeigen statt des Schalters
    «gilt schon (von Hand)» mit ihrem Übersteuern; eine neue Freigabe fügt Sprachen hinzu, aufheben
    geht nur mit «Eingriff aufheben». Eine verfallene Sprache steht als «ohne Wirkung» im Kopf der
    Karte und braucht bei hartem Befund ein neues Übersteuern. Logik in `approveOptions`, `setLang`
    und `approveAllLangs` (`kiModel.ts`).
- **Ablehnen** im Kopf der Karte, ohne Rückfrage (die Meldung und der Knopf «Rückgängig» der Karte
  nehmen es zurück): Die Textart erscheint nie, kein Modell schreibt sie neu; beim Kurztext erscheint
  dann nichts vom Geschäft, das Band in der Karte sagt es. Bearbeitungen derselben Textart fallen weg,
  offene Bearbeitungsfelder dieser Textart schliessen; die Meldung zählt beides («· 1 Bearbeitung fällt
  weg · 1 offenes Feld geschlossen»), «Rückgängig» holt beides zurück. **Eingriff aufheben:** zurück
  zur automatischen Prüfung, mit denselben Folgen für Bearbeitungen. Ein Grund wird nicht erfasst.
- **Ganzes Geschäft ablehnen** (Kopf des Geschäfts, am Handy unter dem Titel): Ein Dialog nennt die
  Folgen (alle drei Textarten in de, fr und it abgelehnt, nichts erscheint, kein Modell schreibt neu,
  was im Entwurf oder von Hand wegfällt, auch offene Felder mit nicht übernommener Bearbeitung);
  Abbrechen hat den Fokus. Danach steht das Band «Im Entwurf: ganzes Geschäft abgelehnt» mit
  «Rückgängig» (stellt den Entwurf des Geschäfts von vorher wieder her), die Karten sind zugeklappt.
  Diesen Stand vergisst das Dashboard mit jeder anderen Änderung am Geschäft (auch «Rückgängig» am
  Band oder «Entfernen»); danach nimmt das Band nur die Ablehnungen zurück, so kommt keine
  inzwischen entfernte Freigabe still zurück. Der Rückgängig-Stapel hält ihn pro Schritt mit. Im Entwurf sind das drei `reject` (`rejectWhole`), keine neue
  Aktion im Zugang. Nach dem Speichern zählt ein Geschäft mit drei abgelehnten Textarten als
  «abgelehnt» (docs/texte.md, Dashboard-Daten `state`; `kindsRejected`), bleibt aber bedienbar:
  «Ablehnung aufheben» legt drei `reset` in den Entwurf (`resetWhole`); statt des Knopfs steht dann
  das Band «Im Entwurf: Ablehnung aufgehoben» mit «Rückgängig» (`resetWholeInDraft`,
  `undoResetWhole`). «Von Grund auf neu schreiben lassen» schreibt alles neu.
- **Bearbeiten** direkt im Satz: Ein Klick (oder Enter) auf den Satz öffnet an seiner Stelle das
  Textfeld, die Belege sind eine Auswahl aus der Belegliste des Geschäfts; «Übernehmen» (⌘↵ bzw.
  Ctrl+Enter) legt die Änderung in den Entwurf, Esc bricht ab, «Satz löschen» entfernt ihn. Sind alle
  Sätze einer Sprache gelöscht, erscheint die Textart in keiner Sprache (Regel «Text fehlt»; beim
  Kurztext nichts vom Geschäft): Das Feld sagt es beim letzten Satz, die Spalte zeigt «→ fehlt (ohne
  Satz)» und «alle Sätze gelöscht», und die Sprache fällt samt Übersteuern aus der Freigabe im Entwurf (`keepText` in
  `withBiz`; die Pipeline lehnte sonst den ganzen Entwurf ab, «keine Sätze zum Freigeben»). Kommt ein
  Satz zurück, gilt die Sprache über die Bearbeitung; kommen alle zurück, gilt die Freigabe wie vorher
  (`held`). Ein
  bearbeiteter Satz steht mit «bearbeitet», dem Wortlaut von vorher und «zurücknehmen» da; Befunde
  des alten Satzes stehen durchgestrichen. Die Bearbeitung zählt als Prüfung: Die Textart gilt danach in
  dieser Sprache als von Hand freigegeben, ohne zweite KI-Prüfung; die Regeln laufen nach dem Speichern
  neu, und ein bisheriges Übersteuern dieser Sprache fällt weg. Eine Bearbeitung darf ein
  Ratsmitglied nennen (seit 0.22.0, oben, Namen von Ratsmitgliedern); das Bearbeitungsfeld sagt:
  «Im Mittelpunkt steht die Sache: Namen von Ratsmitgliedern nur, wenn sie dazugehören (etwa die
  Urheberin oder der Urheber); ein Name erscheint danach als Hinweis.» Bis 0.21.0 lehnte der
  Workflow einen Entwurf ab, der mehr Namen brachte, ausser mit «Namensregel übersteuern».
  Das Häkchen «harte Regel übersteuern» nennt auch hier nur Regeln mit aktuellem hartem Befund.
  Bei einer bearbeiteten Sprache schreibt es sofort in den Entwurf
  («steht sofort im Entwurf»; `setEditOverride`), weil die Bearbeitung die Sprache ohnehin freigibt. Mit der ersten
  Regel kommt die Sprache in die Freigabe (`override` gilt nur dort), mit der letzten geht sie
  wieder hinaus, ausser sie stand schon vorher darin. Fällt die letzte Bearbeitung
  der Sprache weg («Bearbeitung verwerfen», «Entfernen»), gilt ihre Freigabe im Entwurf wieder wie
  vor dem ersten Häkchen (`held`, nur im Editor, nicht im Teil `businesses`); so gibt kein
  verworfener Satz eine Sprache still frei. «Rückgängig» der Karte nimmt auch dieses Übersteuern
  weg. Einen harten Befund, den erst die Bearbeitung erzeugt, bietet das Feld noch
  nicht an: Er erscheint nach dem nächsten Website-Lauf und lässt sich dann mit «harte Regel
  übersteuern» freigeben.
  Das Bearbeitungsfeld sagt es. Satznummern zählen ab 1 im Stand der Datei, wie in den Befunden.
- **Satz hinzufügen und Belege markieren** (Entscheid der Redaktion vom 17.12.2026, «Stelle im
  amtlichen Text markieren»; Methode in [texte.md](texte.md)): In de hat jede Textart unter dem
  letzten Satz «Satz hinzufügen» (nicht bei abgelehnter Textart, nicht in Geschäften ohne Datei).
  Es öffnet dasselbe Bearbeitungsfeld für einen leeren Satz n+1; «Übernehmen» hängt ihn hinten an,
  er steht als «neu, von Hand» da, «entfernen» bzw. «Satz entfernen» nimmt ihn weg, die übrigen
  neuen Sätze rücken nach (lückenlos, `addedEdits`, `nextSentence`, `setEdit` in `kiModel.ts`).
  Ein neuer Satz ist eine Bearbeitung in de wie jede andere: Er gibt de von Hand frei, und das
  Häkchen «fr und it danach neu übersetzen» gilt auch für ihn. fr und it bietet das Dashboard nicht
  an, sie entstehen per Übersetzung.
  - **Geschäft ohne Text** (Zustand «ohne», etwa «nur 1 geprüfte Fakten»): Das Band oben nennt den
    Grund und «Die KI hat hier keinen Text geschrieben. Du kannst ihn von Hand schreiben; Belege
    markierst du im amtlichen Text.» Die drei Textarten stehen als Karten mit «fehlt» und «Satz
    hinzufügen» in de, fr und it mit «entsteht per Übersetzung aus de»; der Kurztext sagt, dass
    ohne ihn nichts vom Geschäft erscheint. Den Zustand der Karten rechnet das Dashboard aus dem
    Entwurf (Satz da: «von Hand freigegeben», sonst «fehlt»; `canWrite`), die Datei liefert für
    «ohne» keine Gründe pro Textart.
  - **Belege:** Das Feld «Belege» zeigt die Belege des Geschäfts und die neuen Belege des Entwurfs
    (`n1` …, «neu, von dir markiert»). «Stelle im amtlichen Text markieren» öffnet darunter (kein
    Fenster) den amtlichen Text in de, Feld für Feld mit Bezeichnung (amtlicher Titel,
    Ausgangslage, eingereichter Text, Begründung, Antrag des Bundesrats, Stellungnahme des
    Bundesrats; wie `source.field_labels`, `FIELD_LABELS`), Absätze erhalten, bestehende Belege
    unterlegt und mit ihrer ID markiert. Geladen wird er beim ersten Öffnen über
    `GET api/quelle/<neuste Session des Geschäfts>`, danach bleibt er im Speicher; fehlt die Datei:
    «Amtlicher Text noch nicht da (entsteht beim nächsten Website-Lauf).» Mit Maus oder Finger eine
    Stelle innerhalb eines Feldes markieren; «Markierung als Beleg übernehmen» ist aktiv, wenn sie in
    einem Feld liegt und 15 bis 400 Zeichen hat (kürzer nur, wenn sie das ganze Feld ist, etwa
    «Ablehnung»); sonst sagt der Hinweis darunter, was fehlt. Der neue Beleg ist sofort angehakt.
    Dieselbe Stelle zweimal gibt denselben Beleg; gleicht sie einem bestehenden, wird dieser
    angehakt. Für Tastatur und Screenreader: Feld wählen und «Zitat einfügen», Enter (auch ⌘↵ bzw.
    Ctrl+Enter) übernimmt das Zitat, nicht den Satz; geprüft mit derselben Normalisierung wie die
    Pipeline (`normalizeQuote` in `kiModel.ts`, wie `normalize` in `pipeline/texts/source.py`:
    Leerraum, Anführungs- und Bindestriche), ohne Treffer «Steht so nicht im <Feld>. Prüfe
    Leerzeichen und Satzzeichen oder markiere die Stelle im Text oben.» Zeilenumbrüche im Zitat
    werden zu einem Leerzeichen, sonst bleibt es wörtlich. Der Hinweis zur Auswahl wechselt still
    (beschreibt den Knopf); das Ergebnis («übernommen», was fehlt) meldet ein Status, der immer da
    ist. Eine markierte Stelle darf ein Ratsmitglied nennen (seit 0.22.0); der Beleg bekommt
    danach einen Hinweis «Name eines Ratsmitglieds».
  - Neue Belege stehen pro Geschäft im Entwurf (`facts` = `[{ref, field, quote}]`, nach Nummer).
    Sie kommen erst mit «Übernehmen» in den Entwurf; fällt die letzte Bearbeitung, die einen nennt,
    fällt er mit (keine losen Belege, `keepFacts`). «Verwerfen» nimmt sie weg. Ob das Zitat im
    amtlichen Text steht, prüft beim Übernehmen die Pipeline mit den Rohdaten; erst dann bekommt der
    Beleg eine ID `f…` in der Datei.
- **fr und it danach neu übersetzen** (Entscheid der Redaktion vom 17.12.2026, «Häkchen beim
  Speichern, vorgewählt»): Was die Redaktion in de schreibt, prüft keine KI mehr; die KI darf
  Handtexte nie sperren, fr und it prüft sie nur als Hinweis. Hat eine Textart eine Bearbeitung in
  de (Satz geändert oder gelöscht, nicht alle Sätze gelöscht), steht in der Spalte de unter
  «freigegeben durch die Bearbeitung» das Häkchen «fr und it danach neu übersetzen», vorgewählt,
  pro Textart, mit dem Hinweis «Die KI übersetzt deine deutsche Fassung dieser Textart, sobald der
  Entwurf übernommen ist (ca. 0.2 Rp.). Von Hand bearbeitetes fr oder it bleibt.» (`aria-describedby`).
  Abwählen geht, etwa nach einem Tippfehler; die Wahl gilt, bis die letzte Bearbeitung in de der
  Textart wegfällt, danach ist es wieder vorgewählt. Ist es gesetzt, sagen die Spalten fr und it
  «wird danach aus de neu übersetzt» (mit «die Freigabe von Hand verfällt dabei», wenn die Sprache
  von Hand freigegeben ist oder im Entwurf freigegeben wird) bzw. «bleibt: von Hand bearbeitet,
  wird nicht neu übersetzt» (im selben Entwurf bearbeitet, oder gültig von Hand freigegeben und
  nach der letzten Übersetzung bearbeitet: `review.history` «edited» nach «translated», nur
  Einträge mit dieser Sprache, ein «translated» ohne Sprachen setzt nichts zurück;
  `translateKeeps`). «Gültig von Hand freigegeben» rechnet das Dashboard dabei wie die Pipeline
  aus `kinds[K].handLanguages` (`hand_languages`: Hash passt, auch bei hartem Befund; seit
  `config/texts.yaml` 0.19.4), in älteren Daten ohne das Feld aus `langs` = `hand` (`handValid`).
  Der Kopf der Karte nennt «· fr und it werden danach neu übersetzt», die Liste
  «Im Entwurf» «Zusammenfassung: de bearbeitet, fr und it werden danach neu übersetzt» mit
  «Entfernen» (wählt ab). Die Meldung einer Bearbeitung nennt es, wenn sie das Häkchen bringt
  oder wegnimmt; Abwählen und Setzen sind Schritte mit «Rückgängig», «Verwerfen» und «Rückgängig»
  der Karte nehmen es mit. Im Entwurf steht pro Geschäft `translate` = `{session, kinds}`
  (Session wie die Laufknöpfe, die neuste des Geschäfts; nur Textarten mit Bearbeitung in de und
  gesetztem Häkchen; `withTranslate`, `setTranslate` in `kiModel.ts`), die Wahl selbst
  (`noTranslate`) nur im Editor. Höchstens 20 Geschäfte mit Übersetzung pro Entwurf
  (`MAX_TRANSLATE`, `review.max_translate` in `config/texts.yaml`, gleich im Zugang und in `inhalte.yml`); sonst speichert «Speichern» nicht und
  sagt es. Nach dem Speichern sagt das Band im Geschäft «fr und it werden danach neu übersetzt»
  mit den Textarten, und das Geschäft bleibt wie nach einem KI-Lauf bis zum Neuladen der Seite
  gesperrt (die Übersetzung ändert die Datei noch einmal; ein Entwurf auf dem Stand dazwischen
  schlüge fehl). Den Lauf zeigt «Letzte Läufe» als «KI-Texte». Was der Lauf tut: [texte.md](texte.md),
  «Freigabe von Hand».
- **Rückmeldung und Rückgängig:** Jede Aktion meldet sich unten rechts mit ihrem Wortlaut und
  «Rückgängig» (`role="status"`, 6 s, bleibt unter Zeiger oder Fokus; Esc schliesst sie, und solange
  sie steht, rechnet `scroll-padding-bottom` ihre Höhe mit, damit sie kein Element mit Fokus
  verdeckt, WCAG 2.4.11). Ein Rückgängig-Stapel hält jeden Schritt des Entwurfs (Knopf in der Leiste,
  zugänglicher Name «Rückgängig: …» mit dem Schritt, auch wenn am Handy nur das Zeichen steht; ⌘Z bzw.
  Ctrl+Z ausserhalb von Textfeldern), bis zum Speichern oder zum Laden eines neuen Stands. Startet ein
  KI-Lauf für ein Geschäft, fällt es aus jedem Schritt des Stapels (`dropFromUndo`), seine offenen
  Felder schliessen: Sonst holte «Rückgängig» einen Entwurf auf dem alten Stand der Datei zurück, und
  ändert der Lauf die Datei, lehnte der Workflow den ganzen Entwurf ab. Steht trotzdem ein solches
  Geschäft im Entwurf, speichert «Speichern» nicht, nennt es und öffnet die Liste mit «Geschäft aus
  dem Entwurf nehmen». Was im Entwurf steht, ist gestrichelt und immer
  mit Wort: Karte mit gestricheltem Rand und Akzentleiste links (freigeben Cornflower, ablehnen
  Sienna, aufheben grau gestrichelt), im Kopf «gesperrt → Entwurf: freigegeben de, fr · übersteuert
  fr … · 1 Satz bearbeitet» (`kindDraftText`), in der Sprachspalte «→ von Hand freigegeben» bzw. «→
  abgelehnt», in der Leiste die Marken K, Z, E. «Rückgängig» im Kopf der Karte nimmt die Textart ganz
  aus dem Entwurf (`clearKind`).
- **Tastenkürzel** («?» oder «Kürzel» im Kopf): j und k nächstes bzw. voriges Geschäft, 1 bis 3 zur
  Karte, ⌘Z bzw. Ctrl+Z Rückgängig, ↑ und ↓ in der Liste, ⌘↵ bzw. Ctrl+Enter übernimmt eine
  Bearbeitung, Esc bricht ab oder schliesst. Die Kürzel mit einer Taste lassen sich in der Hilfe
  ausschalten (WCAG 2.1.4); die Wahl gilt bis zum Neuladen, im Browser wird nichts abgelegt. Für
  «Speichern» gibt es bewusst kein Kürzel.
- **Entwurf und Speichern:** Alle Aktionen sammeln sich als Entwurf, auch über mehrere Geschäfte. Die
  Leiste unten ist immer sichtbar: Anzahl Änderungen, «Zuletzt: …», «Rückgängig», «Ansehen» (Liste
  mit «Entfernen»), «Verwerfen», «Speichern». Unter 720 px öffnet die Anzeige der Änderungen die
  Liste, «Verwerfen» steht dort als «Alles verwerfen». Ablehnen oder Aufheben und Bearbeiten derselben
  Textart schliessen sich aus. Ein offenes Bearbeitungsfeld mit geändertem Text steht noch nicht im Entwurf
  (`looseEdits`): «Speichern» zeigt dann zuerst
  die Warnung «Nicht übernommen» (ein Klick führt hin) und speichert erst mit «Trotzdem speichern»
  (Esc oder «Abbrechen» führt zurück zu «Speichern»); das Verlassen der Seite warnt. «Speichern» schickt den Entwurf an `POST api/publish` als Teil `businesses` (pro Geschäft
  `base` = Hash der Datei, `actions` mit `approve`, Sprachen und bei Bedarf `override` =
  `{Sprache: [Regeln]}`, `reject` oder `reset`, `edits` mit Satz, Text und Belegen oder `delete`,
  bei Bedarf `facts` mit neuen Belegen). Der
  Zugang prüft Form und Grösse (Ids, Hash, Textarten, Sprachen, Satznummer, Textlänge, Belege;
  `facts` als Liste, leer oder `null` wie fehlend (wie `review.py`), höchstens `MAX_NEW_FACTS`
  (`review.max_new_facts`), `ref` `n1` bis `n<MAX_NEW_FACTS>` ohne führende Null je einmal,
  `field` aus `SOURCE_FIELDS`, `quote` nicht leer, höchstens `MAX_QUOTE_CHARS` (400) Zeichen, ohne
  Steuerzeichen; jeder neue Beleg von einem Satz genannt, und ein Satz nennt `n…` nur, wenn er
  unter `facts` steht; `new_facts`, Meldungen ohne Zitat;
  `override` nur bei `approve`, als nicht leeres Objekt, jede Sprache unter `languages` derselben
  Aktion, jede Liste nicht leer, jede Regel aus `HARD_CHECKS` in `deploy/redaktion/lib.php`, nie
  eine aus `NOT_OVERRIDABLE`, und je Sprache einmal; `translate` nur mit `session` 1000 bis 9999
  und `kinds` aus `KINDS`, je einmal, jede mit einer Bearbeitung in de im selben Entwurf und nicht
  abgelehnt oder aufgehoben, höchstens `MAX_TRANSLATE` Geschäfte, `translate_order`) und startet
  «Inhalte» wie bei den Seitentexten. `HARD_CHECKS` (die übersteuerbaren harten Regeln), `NOT_OVERRIDABLE`,
  `KINDS`, `LANGS`, `SOURCE_FIELDS` und die Grenzen kommen aus der Vertragsdatei (unten), nicht aus
  `ki-texte.json`, damit die Prüfung auch ohne oder mit veralteter Dashboard-Datei gleich bleibt. Ob neue Sätze lückenlos hinten
  anhängen, kann der Zugang nicht prüfen (er kennt die Zahl der Sätze nicht); das tun
  `apply-draft.mjs` und die Pipeline. Das Dashboard schickt im `override` nur Regeln mit aktuellem hartem Befund; die Pipeline behält beim Übernehmen ohnehin nur
  Übersteuern einer Regel, die dann einen Befund fail für diese Textart und Sprache hat. Wartet schon eine Übernahme «Inhalte», startet der Zugang nichts (409, ein neuer Start
  verdrängte sie still); der Editor behält Entwurf bzw. Änderungen und zeigt die Meldung. Das gilt auch
  für die Seitentexte. Die Rückmeldung richtet sich nach dem Teil: Seitentexte sind nach der Übernahme
  online, KI-Texte erst mit dem Datenlauf. Bis zum nächsten Website-Lauf zeigt das Dashboard den
  alten Stand; ein übermitteltes Geschäft lässt sich bis dahin nicht weiter ändern (der Workflow
  lehnte ab, weil sich die Datei inzwischen geändert hat).
- **Nach dem Speichern** zeigt die Leiste vier Schritte, nur so weit die Daten es hergeben:
  «Übermittelt» (Zeit, Anzahl Geschäfte); «Übernommen» aus `GET api/laeufe` (der Lauf mit der ID aus
  der Antwort von `api/publish`, ohne ID der erste «Inhalte» seit dem Speichern, `adoptRun`; alle 20 s nachgesehen, höchstens 30 Minuten;
  fehlgeschlagen mit Link auf GitHub; mit Übersetzung nennt der Schritt sie); «Neuer Stand»: den Website-Lauf nach «Inhalte» nennt
  `api/laeufe` nicht, darum setzt ihn erst «Neuen Stand laden» (lädt `api/ki-texte` neu und meldet,
  wenn `generatedAt` und Commit noch gleich sind; der Entwurf bleibt für Geschäfte, deren Datei
  gleich blieb); «Auf der Website» ist nie von selbst erledigt: «mit dem nächsten Datenlauf
  (Zeitplan) oder «Jetzt veröffentlichen»», nach einem Start aus dem Dashboard «Datenlauf gestartet
  um …». Lokal entfällt «Übernommen» (Trockenlauf). «Speichern» ist gesperrt, solange die Übernahme
  wartet oder noch nicht in der Liste steht (höchstens 3 Minuten), weil ein neuer Start sie
  verdrängte; ein Datenlauf startet mit «Speichern» nie.
- **Gesendeter Entwurf** (`sentStore.ts`, Probe `web/scripts/sent-store.test.mjs`): Beim Speichern nimmt
  der Editor das Gesendete aus dem Entwurf (was seit dem Klick dazukam, bleibt) und bewahrt es im
  Browser auf (`localStorage`, ein Schlüssel `monitor.ki.gesendet.v1.…` pro Entwurf, darum ohne Konflikt
  zwischen Tabs), bis der Lauf «Inhalte» grün war. Der Zugang startet «Inhalte» mit
  `return_run_details` und gibt die ID des Laufs weiter (`run`). Gelöscht wird von selbst nur, wenn genau
  dieser Lauf erfolgreich ist, sonst nach den Grenzen unten.
  - **Lauf finden:** `api/laeufe` nennt die letzten fünf Läufe pro Workflow mit `id`. Nach älteren fragt der
    Editor mit `?inhalte=<id>,<id>` (höchstens 20, nur Ziffern): `asked` nennt sie, `absent` die IDs, zu denen
    GitHub sicher keinen Lauf «Inhalte» hat. Scheitert der Abruf, fehlt die ID in beiden, und der
    letzte bekannte Stand bleibt (`mergeRuns`).
  - **Rot:** Statt der vier Schritte steht in der Leiste «Lauf fehlgeschlagen: Entwurf vom …», auch nach
    dem Neuladen, mit Link auf GitHub, «Zurückholen», «Ansehen», «Neuen Stand laden» und «Löschen»
    (Rückfrage, Fokus auf «Abbrechen», Esc bricht ab). Der Lauf kann auch nach dem Commit rot
    enden, darum zuerst auf GitHub nachsehen. **Unbekannt** («Übernahme unbekannt»): ohne ID, sobald nach
    der Zeit ein Lauf fertig ist oder nach 30 Minuten; mit ID, wenn es den Lauf nach 30 Minuten sicher nicht
    gibt. Die Kopie bleibt.
  - **Zurückholen** liest zuerst den Stand auf der Website neu. In den Entwurf kommen nur Geschäfte,
    deren Datei noch dem `base` entspricht, die nicht schon im Entwurf oder in einem anderen gesendeten,
    nicht roten Entwurf stehen und für die kein KI-Lauf gestartet ist; die Meldung nennt die übrigen. Ihr
    Text bleibt unter «Ansehen» zum Kopieren. Die Kopie fällt erst weg, wenn das Zurückgeholte neu
    gespeichert und die neue Kopie abgelegt ist. Fällt ein Geschäft vorher aus dem Entwurf («Rückgängig»,
    «Verwerfen», «Neuen Stand laden»), bleibt die Kopie, auch wenn es später neu bearbeitet wird.
  - **Grenzen:** höchstens 10 Entwürfe, je höchstens 30 Tage. Sind es 10, nennt die Leiste, welcher beim
    nächsten Speichern wegfällt (älteste zuerst, rote und unbekannte zuletzt). Zu Altes löscht der
    Editor beim Öffnen der KI-Texte. Nur im selben Browser; Abmelden löscht nichts. Kann der Browser nicht
    speichern, steht «Nicht aufbewahrt» in der Leiste, ältere Kopien bleiben, und das Verlassen der Seite
    warnt in jeder Ansicht. Ist main weiter als die Website, merkt erst der nächste Lauf, dass die Datei
    anders ist. Lokal (Trockenlauf) wird nichts aufbewahrt.
- **Im Workflow «Inhalte»:** Mit `businesses` lädt der Job «pruefen» die Rohdaten der Legislaturen der Geschäfte im Entwurf (aus `source.snapshot` ihrer Datei) und
  führt `python -m pipeline.texts apply-draft` aus: Der Hash muss zur Datei auf main passen (sonst
  Abbruch, Dashboard neu laden), geändert werden nur `review.kinds`, `review.history` und die Sätze,
  danach Regeln und Status neu, dann `tests/test_texts_content.py`. Erlaubt sind danach nur
  `web/src/content/seiten/*.json` und `content/businesses/<id>.yaml` der Geschäfte im Entwurf, nur
  geändert. Die Zusammenfassung des Laufs nennt neue harte Befunde und die übersteuerten Regeln; der
  Commit nennt nur Nummer, Textart, Aktion, Sprache, Satznummer und übersteuerte Regeln
  (`web/scripts/apply-draft.mjs`, z. B. «26.4901: Zusammenfassung freigegeben (de, fr), übersteuert
  fr: sentence_without_fact», «26.4904: Kurztext de, Satz 1 neu», «26.4904: 2 neue Belege von Hand
  markiert»), nie Satztext oder Zitat. `apply-draft.mjs` lehnt ein Übersteuern von
  `missing_text` oder `quote_not_found` ab, bevor eine Datei geschrieben wird, ebenso neue Belege
  in falscher Form (wie der Zugang) und neue Sätze, die nicht lückenlos hinten anhängen oder
  gelöscht werden (die Zahl der Sätze zählt es zeilenweise aus der Datei auf main, ohne
  YAML-Parser; leere Textarten `[]`, leere Sprachen `{}`, `null` und `texts: {}` zählen als 0
  Sätze, Probe mit Ausgaben von `store.dump` in `web/scripts/fixtures/store/`; eine andere Form
  der Datei bricht ab, statt zu raten). Namen prüfen weder es noch `pipeline.texts apply-draft`
  (seit 0.22.0); scheitert der Entwurf in der Pipeline, steht der Grund in der Zusammenfassung des
  Laufs, ohne Satztext (im Dashboard steht «Inhalte» unter «Letzte Läufe» als fehlgeschlagen, mit
  Link). Ein `override` mit «Name eines Ratsmitglieds» ist seit 0.22.0 ungültig («nur harte
  Regeln»); das Dashboard schickt es nicht mehr. Danach baut der Website-Lauf neu (frische
  Daten im Dashboard), die KI-Texte der Website ändern sich dabei nicht.
- **Übersetzen im Workflow «Inhalte»:** `apply-draft.mjs` prüft `translate` wie der Zugang und nennt
  es im Commit («26.4901: Zusammenfassung de bearbeitet, fr und it danach neu übersetzen»).
  `pipeline.texts apply-draft … --translate-out "$RUNNER_TEMP/uebersetzen.json"` schreibt die
  Aufträge `[{"number": "24.472", "session": 5216, "kinds": ["summary"]}]`, nur für Geschäfte,
  deren Bearbeitung in de übernommen ist (leer: `[]`). Der Job «pruefen» prüft die Liste mit `jq`
  (Nummer wie 24.472 oder ID, Session vierstellig, Textarten je einmal, jedes Geschäft einmal,
  höchstens `MAX_TRANSLATE`; sonst Abbruch vor dem Commit) und gibt sie kompakt als Output
  `translate` weiter. Der Job «uebernehmen» startet nach dem Commit nach main `texte.yml` einmal
  pro Session und Textarten per `workflow_dispatch` mit `GITHUB_TOKEN` (`actions: write` nur in
  diesem Job): `session`, `ids` = alle Nummern dazu mit Komma, `mode` run, `publish` direct,
  `force` translate, `kinds` mit Komma. Jeder Wert wird vorher noch einmal geprüft und geht über
  `env` an `gh`, nur für Geschäfte dieses Commits. Ohne Commit startet nichts; `DEPLOY_PAUSED` gilt
  dafür nicht (die Übersetzung braucht keinen Upload). In `texte.yml` hat jeder Lauf mit
  `force: translate` eine eigene Warteschlange (concurrency): Er wartet nicht hinter langen Läufen
  des Zeitplans, verdrängt keinen wartenden und wird von keinem verdrängt (eine gemeinsame Gruppe
  hielte nur einen wartenden Lauf). Nach main kommt jede Datei nur, wenn main sie seit dem Start
  des Laufs nicht geändert hat, auch wenn sich die Änderungen nicht überschneiden; die übrigen
  Dateien kommen trotzdem, mit bis zu fünf Versuchen, falls sich main beim Push bewegt hat. Commit
  und Zusammenfassung nennen nur die übernommenen Dateien und darunter die übersprungenen. Nicht
  Gestartetes steht in der Zusammenfassung, der Lauf endet dann rot, die Texte sind trotzdem auf
  main; nachholen mit dem Knopf «fr und it neu übersetzen». Probe:
  `tests/test_inhalte_workflow.py` (nachgebautes `gh`, Übernahme gegen ein lokales main).
- **Auf der Website** erscheinen Freigaben und Bearbeitungen erst mit dem nächsten Datenlauf (Zeitplan)
  oder mit «Jetzt veröffentlichen». Das sagen das Fenster «Jetzt veröffentlichen» im Kopf und der
  letzte Schritt nach dem Speichern.
- **Laufknöpfe:** «Text schreiben lassen» (Geschäft noch ohne Text, etwa 2 Rappen), «Neu schreiben
  lassen» (gesperrte oder fehlende Textart ohne Eingriff, mit den Befunden als Hinweis, etwa 1 Rappen;
  nur wo der Lauf es tut, also mit den Bedingungen aus [texte.md](texte.md), «Erzwungene Läufe», soweit
  die Daten sie zeigen: `review.status` unreviewed, KI-Prüfung im Verlauf und für jede Textart ohne
  Eingriff aktuell, jeder Befund fail an einer Textart, bzw. bei nicht übersetztem Text Regelbefunde in
  de; sonst steht der Grund da, `rewriteOption` in `kiModel.ts`), «Von Grund auf neu schreiben lassen»
  (Quelle geändert, Geschäft abgelehnt oder eine Textart von Hand abgelehnt; schreibt immer das ganze
  Geschäft neu, alle Freigaben, Ablehnungen und Bearbeitungen fallen weg, der Verlauf bleibt, etwa
  2 Rappen), «fr und it neu übersetzen» (pro Textart im Fuss der Karte, nur wenn die Daten die
  Sprachen unter `kinds[K].translateDue` nennen, seit `config/texts.yaml` 0.19.4: fr bzw. it sind
  noch nicht aus der heutigen deutschen Fassung übersetzt, etwa weil die Übersetzung nach einer
  Bearbeitung scheiterte, am Deckel, an einem verdrängten Lauf oder weil sich die Datei inzwischen
  geändert hatte; nennt die Daten nur eine Sprache, heisst der Knopf «it neu übersetzen»; nicht bei
  abgelehnter Textart; Name für Screenreader mit der Textart; `retranslateLangs`; `force`
  translate mit der Textart unter `kinds`, wie das Häkchen; etwa 0.2 Rappen pro Textart; ohne das
  Feld, in älteren Daten, kein Knopf) und «Jetzt veröffentlichen» (Datenlauf, ohne KI-Kosten, 10
  bis 20 Minuten auf GitHub).
  Jeder Knopf zeigt zuerst, was passiert und was es kostet; erst «Lauf starten» startet. Danach ist der
  Knopf gesperrt, bis alle Läufe dieser Art seit dem Start unter «Letzte Läufe» fertig sind oder die
  Seite neu geladen ist; nach einem KI-Lauf lassen sich im Geschäft bis zum Neuladen der Seite auch
  keine Freigaben oder Bearbeitungen mehr sammeln (der Lauf ändert die Datei; den neuen Stand zeigt
  das Dashboard erst nach dem Website-Lauf danach). Liegt für das Geschäft etwas im
  Entwurf, gibt es keinen Laufknopf, bis er gespeichert oder verworfen ist. `POST api/lauf` startet
  `texte.yml` (`mode` run, `publish` direct, `session` = neuste Session des Geschäfts, `ids` = Nummer,
  `kinds` und `force` nur wenn gesetzt; `kinds` nur und immer mit `force` rewrite oder translate,
  translate nur für ein Geschäft) bzw. den Datenlauf (Ziel als Konstante `PUBLISH_RUN` in
  `deploy/redaktion/lib.php`, vorläufig `zeitplan.yml` mit `publish`). Wartet schon ein Lauf
  «KI-Texte», startet nichts (ein neuer Start verdrängte ihn), das Dashboard meldet es; das gilt
  vorsichtshalber auch für translate, obwohl es in `texte.yml` eine eigene Warteschlange hat (die
  Liste der Läufe nennt die Gruppe nicht). Läuft schon einer, sagt die Meldung nur bei den übrigen
  Läufen «beginnt, sobald …». «Letzte Läufe»
  (`GET api/laeufe`) zeigt die neusten Läufe von KI-Texte, Inhalte und Datenlauf mit Status und Link.
- **Lokal:** `npm run editor`, dann <http://localhost:5174/de/ki-texte/>. Daten aus der Datei in der
  Umgebungsvariable `KI_TEXTE` (z. B. `KI_TEXTE=/pfad/ki-texte.json npm run editor`), sonst
  `web/.ki-texte.json` (nicht im Git), sonst die erfundenen Testdaten `web/scripts/fixtures/ki-texte.json`.
  Den amtlichen Text (`api/quelle/<session>`) und, wenn die Datei
  nur die Übersicht ist, die KI-Texte pro Session (`ki-texte/<session>.json`) liest der lokale Server aus dem Ordner in `QUELLEN`,
  sonst `web/.quellen/` (nicht im Git, etwa aus `python -m pipeline.texts dashboard … --sources
  web/.quellen --details web/.quellen/ki-texte`), sonst `web/scripts/fixtures/quellen/` (erfunden, zu den Testdaten).
  Speichern und Laufknöpfe sind lokal nur ein Trockenlauf: nichts an GitHub, keine Kosten; der Entwurf
  liegt danach zum Nachprüfen im temporären Ordner (`politmap-ki-entwurf.json`).
- **Sicherheit:** wie bei den Seitentexten. Das Token des Zugangs konnte schon vorher jeden Workflow
  starten; neu startet der Zugang selbst `texte.yml` (Kosten pro Klick, Deckel in `config/texts.yaml`)
  und den Datenlauf. Nach main kommen KI-Texte nur über «Inhalte» mit denselben Prüfungen. «Inhalte»
  startet `texte.yml` nur mit geprüften Werten aus der Pipeline, höchstens 20 Mal pro Entwurf
  (etwa 0.2 Rappen pro Textart; Kostendeckel wie bei jedem Lauf).

### Vertragsdatei

`deploy/redaktion/ki-vertrag.json` nennt die Grenzen und harten Regeln der KI-Texte für alle, die
kein YAML lesen: Zugang (`lib.php`), Editor (`kiModel.ts`) und `web/scripts/apply-draft.mjs`.
Quelle ist nur `config/texts.yaml`; die Datei ist erzeugt und eingecheckt.

- **Ändern:** Wert und Version in `config/texts.yaml` anpassen, `uv run monitor texts vertrag`
  ausführen, beide Dateien einchecken. `tests/test_texts_vertrag.py` ist rot, solange sie nicht passt.
- **Inhalt:** `kinds`, `languages`, `hardChecks`, `notOverridable` (`review`), `maxSentenceChars`,
  `maxNewFacts`, `maxTranslate` (`review.max_*`), `quoteMinChars`, `quoteMaxChars` (`facts`),
  `sourceFields` (Feld und Bezeichnung, `title` zuerst). Zielwerte und Grenzen pro Textart
  (`limits`: Zeichen, Anzahl Sätze) stehen nicht darin: Nur die Pipeline prüft sie.
- **Auf dem Hosting** liegt sie neben `lib.php` (`REDAKTION_FILES` in `deploy/site.py`). Fehlt sie
  oder ist sie ungültig, antwortet die ganze Redaktion mit 503 und einer Meldung und speichert
  nichts. Abhilfe: Workflow «Website» neu starten.
- **Von Hand gleich halten** (derselbe Test vergleicht): `MAX_TRANSLATE` und die Textarten in
  `inhalte.yml`, die Textarten in `texte.yml`, `deploy/textbefunde.py` und
  `pipeline/export/texts.py`; die Typen `Kind` und `Lang` in `kiModel.ts` (`ki-model.test.mjs`).
- Nur im Zugang stehen die Grössen eines Entwurfs (`MAX_BUSINESSES`, `MAX_EDITS`,
  `MAX_SENTENCE_NO`, `MAX_FACTS`).

## Seite Status

Dritte Ansicht des Editors (M18, Tafel DSStatus vom 17.12.2026), in der Navigation der Redaktion unter «Status»,
Adresse `/redaktion/de/status/` (lokal `/de/status/` mit Testdaten aus
`web/scripts/fixtures/status.json`, Aktionen nur als Trockenlauf). Code: `web/src/editor/Status.tsx`,
Aufbereitung in `statusModel.ts` (Probe `web/scripts/status-model.test.mjs`), Gestaltung in
[ui.md](ui.md), «Redaktion: Status». Nur Deutsch, Wortlaut nach der Tafel; nichts davon steht in
`web/src/content/`.

- **Daten:** `GET api/status` (nur angemeldet). `index.php` holt alles auf dem Server und hält es
  höchstens 60 Sekunden in `redaktion-daten/status-cache.json` (Rechte 600), mit 6 Sekunden pro
  Abfrage und 20 Sekunden für alle zusammen (`STATUS_*` in `lib.php`). Quellen: `data/status.json`,
  `data/abruf.json` und `pruefung.json` der Website (gleicher Ordner), auf GitHub die Läufe von heute
  (Zürcher Zeit) und die letzten pro Workflow auf main mit ihren Jobs, offene Issues mit dem Label
  «Störung» (Marke aus `deploy/stoerung.py`) mit dem zuletzt gemergten Pull Request aus ihrem
  Verlauf, `config/stoerungen.yaml` (Bereiche, Nachversuch), `checks/reference/cases.yaml` und die
  Artefakte `website`, dazu das neuste Artefakt `metanet-status` (Stand der Statusseite von
  Metanet, M17, [betrieb.md](betrieb.md), «Statusseite von Metanet»). Von den Läufen nur Nummer, Workflow, Titel, Zeiten, Ergebnis und Repo des
  Codes, keine Commits und keine Personen. Fällt ein Teil aus, zeigt nur er «nicht abrufbar».
  Ist der Zwischenspeicher nicht schreibbar, antwortet die Seite ohne ihn.
- **Abschnitte:** Kopf mit einem Satz zur Lage und der Leiste Gesamt, Nationalrat, Ständerat,
  Hosting; Offene Störungen (eine Karte pro Issue mit Klasse, seit wann, Fehlversuchen, Zuletzt
  (Zeit des letzten Fehlversuchs), Nächster Versuch, Kommentaren, Links und passender Aktion);
  Räte (online, letzter Lauf, letzte Prüfung, nächster Termin; «Zeitplan, Planung» hält beide Räte
  im Rückstand); Läufe heute (Grafik ab 900 px nur als Bild, darunter in jeder Breite die Liste mit
  einem Link pro Lauf); Korrekte Daten (Nachrechnung pro Rat, Rauchtest,
  Nachkontrolle, zurückgehaltene KI-Texte, Referenzfälle); Hosting (siehe unten); Sicherheit (letzter Lauf «Sicherheit», die Einstellungen auf GitHub nur als «Von Hand
  prüfen» mit Link, Tokens ohne Ablauf «laut Einrichtung»); Aktionen. Die Seite lädt jede Minute
  neu, solange sie sichtbar ist.
- **Hosting** (M17): Leiste «Hosting bei Metanet» mit dem Zustand unseres Servers
  (Funktionsbereit, Eingeschränkt, Ausfall, Wartung, Unbekannt) und der nächsten Wartung bzw.
  «Wartung, bis …, Läufe warten», solange Upload und Überwachung wegen einer Meldung warten.
  Karte «Zustand»: Unser Server, Netzwerk, DNS, Nächste Wartung (Zeitspanne in Zürcher Zeit),
  während einer Pause «Läufe», die letzte Überwachung der Website und wann die Statusseite
  gelesen wurde. Karte «Letzte Meldungen»: die letzten Meldungen zu Server, Netzwerk und DNS mit
  Art (Wartung, Störung), Zeitspanne und Titel (ohne Servernamen: das Skript ersetzt ihn durch
  «unser Server»), dazu der Link «Statusseite von Metanet öffnen», wenn auf dem Hosting
  hinterlegt. «So handelt das System» je nach Einstellung (verschieben oder nur anzeigen). Ohne
  Artefakt bleibt der Platzhalter «Nicht verbunden»; ist die Statusseite nicht lesbar, steht
  «Nicht lesbar» mit Grund; ist der Stand älter als 26 Stunden (Überwachung ausgefallen),
  «Veraltet» ohne Farbe. Der Name des Servers erscheint nie, auch nicht im Code (öffentliches Repo).
  Das Hinweis-Issue «Wartung bei Metanet in einem festen Termin» (Klasse C) erscheint als Karte
  mit dem Chip «Hinweis», zählt aber nicht als Störung (Kopf und Leiste «Gesamt»). Der Rauchtest
  zeigt «Verschoben», wenn der letzte Upload wegen Metanet wartet.
- **Störungen:** «Upload wiederholen» und «Rote Schritte neu starten» bietet eine Karte (und der
  Hauptknopf im Kopf) nur in Klasse B an, wenn ihr Bereich in `config/stoerungen.yaml` einen
  Nachversuch (`retry`) hat und der rote Lauf zu diesem Workflow oder zur Störung gehört; ein
  Datenfehler (Klasse A) wird durch einen Neustart nicht besser. «Nächster Versuch»: ein wartender
  Nachversuch (Start plus `retry_minutes`) oder für Zeitplan und zurückgehaltene KI-Texte der
  nächste feste Termin, an Sessionstagen «oder früher». «Behoben, Bestätigung offen»: Ein Pull
  Request aus dem Repo, der auf das Issue verweist, wurde nach dem letzten Fehlversuch gemergt.
  «Dazwischen gelungen» (Tafel) entfällt: Der erste grüne Lauf eines Bereichs schliesst sein Issue
  ([betrieb.md](betrieb.md), Fehlerklassen und Störungen).
- **Aktionen:** `POST api/aktion` mit CSRF-Token und Prüfung der Herkunft, Eingaben fest im Code
  (`validate_action`): «Jetzt veröffentlichen» (Datenlauf wie im Dashboard KI-Texte), «Upload
  wiederholen» (Website aus dem aktuellen Stand mit `upload` und `force`), «Rote Schritte neu
  starten» (nur der neuste Lauf eines Workflows auf main, wenn er rot oder abgelaufen ist, nie aus
  Pull Requests oder mit Code aus einem Fork) und «Früheren Stand holen» (Rückfrage mit Fokus auf
  der gewählten Zeile, dann Website mit `rollback_run`; nur die zwei neusten grünen Website-Läufe
  mit sauberem Upload und gültigem Artefakt, ohne den Build online: den bestimmt `deployedAt` in
  `data/status.json`). Der Zugang prüft die Kandidaten vor dem Start noch einmal bei GitHub; wartet in
  der Gruppe schon ein Lauf, startet er nichts (409). Danach verwirft er den Zwischenspeicher, die
  Seite lädt nach 4 Sekunden neu.
