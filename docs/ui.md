# Gestaltung, Wortlaut und Responsiv

Stand: 21. Dezember 2026. Die Werte selbst stehen als CSS-Variablen in `web/src/styles.css` (hell und
dunkel). Entscheide dazu: Kennungen A, N und P13 im internen Repo.

## Leitlinien

- Überblick zuerst, Details auf Abruf, viel Weissraum (A12). Drei Ebenen: Auf einen Blick, Verstehen,
  Prüfen (Werkstatt als eigene Seite) (A33, A48).
- Zielgruppe zuerst Medien, die Öffentlichkeit über deren Berichte (A1). Grafiken für Laien (A9).
- Kernfrage «Wer mit wem?» (A48). Grafiken zeigen, wer mit wem stimmte; das Zentrum
  der Achse erscheint in keiner Grafik (M2).
- Alles kommt automatisiert aus den Daten: amtliche Titel unverändert (gekürzt mit «…», voll beim
  Darüberfahren), keine redaktionellen Schlagzeilen (A39).
- Gegenstand einer Abstimmung: Die Schnittstelle liefert ihn nur in der Sprache, in der ihn die
  Parlamentsdienste erfasst haben (in de, fr und it gleich). Feste Formeln wie «Abstimmung über das
  Postulat» / «Vote sur le postulat» erscheinen in der Sprache der Seite (`web/src/i18n/subjects.ts`),
  jeder andere Gegenstand im Wortlaut der Quelle. Einzige Ausnahme: Das mitgeschriebene Wort «römisch»
  («Ziffer römisch IIa», «Chiff. rom. I») fällt vor einer römischen Zahl weg, wie im Amtlichen Bulletin.
  Rechnung und Abstimmungstyp nutzen immer den Wortlaut
  der Quelle.

## Look

- Schrift: Figtree (variabel, lokal, nur latin und latin-ext) für alles; Ziffern tabellarisch. Grössen in ganzen
  Pixeln (Ausnahme: Intro, Stories, Folien und Häppchen).
- Seitentitel (`h1`) in drei Grössen, überall Schnitt 800 (21.12.2026): `--fs-display` (52, Handy 36 px) für Startseite,
  Session, Legislatur beider Räte und Fraktion; `--fs-title` (44, Handy 30 px) für alle übrigen Seiten;
  `--fs-title-long` (40, Handy 28 px) für amtliche Titel (Geschäft, Abstimmung).
- Marke: Rot-Verlauf Sienna → Plum (`--brand`) nur in Kopf, Hero und Titelflächen (`.on-brand`), Schrift
  darauf weiss. Daten immer auf Weiss: Fraktionsfarben nie auf Rot. Primär Cornflower (`--primary`) für
  Knöpfe, Links und Muster-Stufe 1, Muster in vier Cornflower-Stufen, übrige Grau. Grau in sechs Stufen.
  Tacha nur für Themen-Chips und Sitz und i-Punkt des Logos auf Rot. Dunkel eigene Werte (`--primary`
  hell), nie automatisch invertiert.
- Status mit Wort, nie nur Farbe: entschieden Cornflower 10 mit Haarlinie, unterwegs weiss mit
  gestrichelter Linie, Hinweis Cardinal 10 mit Sienna. Kein Grün, kein Orange. Einzige Ausnahme: der Zustand
  der Prüfung auf der Seite Daten (aktiv Grün, Nachlauf Orange, pausiert Grau, verzögert Cardinal, `--st-*`,
  immer mit Wort; Tafel DSDaten, 16.12.2026) und dieselben Werte auf der Seite Status der Redaktion
  (Tafel DSStatus, 17.12.2026).
- Knöpfe als Pille, mindestens 44 px: auf Weiss Cornflower gefüllt bzw. weiss mit Linie; auf Rot weiss
  mit Schrift Cornflower, Zweitknopf weiss umrandet. Kleine Zweitknöpfe («Teilen», «Genauer», «Zeigen»: `.btn-share`,
  `.btn-outline`) weiss mit Haarlinie, 15 px, 40 px hoch, auf Touch 44 px. Am Handy brechen lange Beschriftungen um.
- Schalter (`.segmented`, `.zr-seg`, `.rd-seg`, `.home-switch`) überall gleich (21.12.2026): ohne eigene Fläche, Linie
  1.5 px, gewählt gefüllt. Auf Weiss Linie und Füllung `--primary`, auf Rot Linie Weiss 60 % und Füllung Weiss mit
  Schrift Cornflower; in weissen Karten, auch im roten Kopf, die Farben auf Weiss.
- Hervorgehobene Werte ohne Fraktionsbezug (diese Session im Massstab, Balken je Art) in `--primary`, nicht schwarz.
- Karten weiss mit Haarlinie Grau 30 und Hauch Schatten, Ecken 6/12/16 px; auf Rot weisse Linie. Die Seite
  dahinter ist Grau 10 (`--bg`) oder ein Abschnitt in Grau 20, nie Weiss. Abschnitte 64 px Luft oben und unten, Handy 48 px.
- Logo «Kippender Sitz»: Wortmarke mit punktlosem ı und farbigem Punkt, auf Weiss Cornflower, auf Rot Tacha.
- Lila nur für «Kurz erklärt» (Häppchen und ihre Bilder).
- Kopf auf allen Seiten (Tafeln DS*, DSRat, DSGeschaeftMobil, 16.12.2026; ohne Fläche seit 17.12.2026; Glas ohne
  Farbe seit 19.12.2026, Wunsch der Projektleitung): Navigation ohne eigene Fläche direkt auf dem roten Verlauf, bündig
  mit dem Inhalt (60 px hoch, am Handy 56 px). Ein Verlauf vom oberen Rand bis unter den roten Seitenkopf: Das Element
  um den Kopf malt ihn einmal und scrollt mit der Seite, rote Blöcke direkt darunter (Seitenkopf, auch
  mehrere) malen ihren Ausschnitt (`lib/useBrandBox.ts`, `data-brand-host`, `data-brand-top`); keine Kante unter Kopf
  oder Kapsel. Der Kopf klebt auf allen Breiten oben (17.12.2026), bleibt durchsichtig und liegt über dem Seitenkopf:
  Beim Scrollen läuft erst das Rot, dann der Inhalt unter der Navigation durch, nie ein leerer Streifen. Drei Zustände
  (`layout/Header.tsx`): ganz oben ohne Fläche, weisse Schrift; gescrollt, solange unter Pille und Kapsel nur Rot liegt,
  klares Glas (Weiss 10 %, Unschärfe 20 px, Sättigung 160 %, weisse Linie 22 %, weisse Schrift, Sprachen Weiss 92 %,
  Suchfeld leicht dunkler); sobald Inhalt darunter liegt, auch Schrift oder Karten im roten Kopf, neutrales Milchglas
  (hell Weiss 72 %, dunkel `rgb(20 20 20 / 72%)`, Unschärfe 20 px) mit Schrift `--ink`, aktuelle Seite als gefüllte
  Pille `--primary`, Logo in den Farben auf Weiss, Suchfeld auf `--surface`. Pille und Kapsel wechseln zusammen, Farben
  in `--motion-feedback`. Die Pille wächst nach aussen, damit ihr Inhalt nicht springt; daneben gehen Klicks auf den
  Inhalt durch. Kontrast im schlechtesten gemessenen Fall (fünf Seiten, 390 und 1280 px, 0 bis 1400 px gescrollt):
  klares Glas Weiss hell 5.5:1, dunkel 7.2:1 (Sprachen 4.9:1 und 6.3:1); Milchglas `--ink` hell 11.0:1 über Rot, 10.1:1
  über Schwarz, dunkel 6.3:1 über Weiss; Zweitschrift im Milchglas (`--nav-glass-sec`, Sprachen) hell #474747 4.6:1 über
  Schwarz, dunkel #d0d0d0 4.7:1 über Weiss (gerechnet, Glas als deckende Mischung, abgerundet); aktive Pille hell 7.0:1,
  dunkel 4.2:1 zum Glas. Am Handy trägt die aktuelle Seite in der Tab-Leiste die Farbe `--primary` auf einer getönten Fläche. Unter der Navigation, im Kopf, die Statusleiste mit dem Datenstand als kleine
  Glas-Kapsel (`.stand-bar` in `layout/Header.tsx`, die Seiten geben `StandCapsule` ab, ein Portal setzt sie dorthin).
  Sie klebt mit (Entscheid 17.12.2026), damit der Datenstand immer sichtbar ist: ganz oben Weiss 10 % auf Rot,
  gescrollt im selben Glas wie die Pille. Seiten ohne Kapsel: Leiste ohne Höhe. `--header-h` misst Kopf samt Leiste
  (Sprungziele, Inhaltsverzeichnisse). Sonst klebt nichts oben. Am Handy die Tab-Leiste als schwebendes Glas (12 px vom
  Rand, Ecken 26 px, Weiss 72 %). Hinter dem aktuellen Tab liegt eine Fläche aus 10 % `--primary` (Ecken 20 px; Schrift
  darauf gerechnet hell mindestens 5.9:1, dunkel mindestens 4.9:1, auch über Weiss; Glas dunkel darum
  `rgb(28 28 28 / 85%)`). Die Tabs sind so breit wie ihre fette Beschriftung plus gleich viel Luft
  (`data-label`), mindestens 44 px. Ihre Zeichen zeigen den Begriff, nicht die Bildmarke: Übersicht vier
  Kacheln, Bilanz eine Waage, die zur Mehrheit kippt, Geschäfte ein Dossier, Abstimmungen eine Urne mit
  Stimmzettel, Suche die Lupe (`web/src/icons/nav.tsx`). Ohne `backdrop-filter` gibt es kein klares Glas: gescrollt das Milchglas fast deckend
  (95 %); bei `prefers-reduced-transparency` deckend (`--surface`). Pilot-Plakette im Kopf erst ab 1201 px. Daten
  bleiben auf Weiss.
- Kopf jeder Unterseite gleich (`components/PageHero.tsx`): rot, oben die Brotkrume, darunter Kapseln
  (Zeitraum, Datenstand), Titel, Unterzeile; die Aussage rechts als weisse Karte (ab 1000 px, sonst
  darunter). Neben der Karte beginnt der Titelblock oben, damit der Rats-Umschalter beim Wechsel möglichst am
  Ort bleibt; ist er höher als die Karte, steht die Karte unten bündig. Abschnitte mit
  `components/PageSection.tsx` (Titel, Unterzeile, «Teilen» mit nur «Link kopieren», bei sechs Abschnitten das ganze
  Teilen-Menü, siehe «Teilen und Einbetten»).
  Startseite und Stories behalten eigene Inhalte, aber dieselben Abstände und dieselbe Lage der Kapsel.
  Zeitraum im roten Kopf als Zeitraum-Wähler (`layout/PeriodPicker.tsx`, Entwurf ZeitraumWahl,
  20.12.2026) auf Session, Legislatur beider Räte, Rat, Legislatur eines Rats, Fraktion (führt zur selben
  Fraktion, nur in Legislaturen, in denen es sie gibt), Geschäfte und Abstimmungen (je Session und Legislatur) sowie in der Werkstatt (auch dort mit Umschalter, weil die
  Legislatur eines Rats ihre Werkstatt verlinkt). Aufbau: Beschriftung «Zeitraum», Segment «Session | Legislatur» (gewählt weiss mit
  Cornflower; fehlt die Legislatur, ist die Hälfte gesperrt, mit Schloss und Hinweis «Folgt, sobald …»),
  daneben der Wähler als weisse Pille mit Kalenderzeichen, Namen und ‹ › zur vorherigen und nächsten
  ausgewerteten Session (mit Legislatur: Legislatur; am Rand gesperrt). Der Wähler klappt eine weisse
  Karte im Fluss auf: Kopf mit Legislatur, Jahren und «Ganze Legislatur», darunter ein Raster Jahr ×
  Jahreszeit (Frühling, Sommer, Herbst, Winter; im Feld der Monat), gewählt `--primary` gefüllt mit
  Häkchen, künftig «folgt» auf `--bg`, Etikett «neuste» (Plum) oder «läuft» (weiss mit rotem Punkt),
  eine Zeile Sondersessionen als Chips, ältere Legislatur aufklappbar, Legende «auswählbar, gewählt,
  noch nicht ausgewertet». Jedes Feld ist ein Link auf dieselbe Art Seite; Thema und Darstellung
  der Adresse wandern mit, Listenfilter und Mehrheitsmuster nicht (`carriedSearch`, `lib/route.ts`).
  Pfeiltasten im Raster, Esc schliesst mit Fokus zurück, Klick daneben schliesst. Handy (bis 640 px): Beschriftung,
  Segment und Wähler untereinander in voller Breite, Segment und Felder 44 bis 46 px, Raster enger;
  unter 400 px und in der schmalen Spalte neben der Karte (1000 bis 1120 px) weicht das Kalenderzeichen, damit lange Namen (fr, it) ganz stehen; reicht der Platz nicht, bricht der
  Name um, er wird nie gekürzt. Tablet und Desktop:
  eine Zeile, Karte höchstens 620 px. Hell und dunkel nur über Tokens (`--surface`, `--primary`,
  `--bg`, `--panel`). Kein Auswahlband mehr über dem Kopf.
- Hell/Dunkel: Schalter im Kopf, sonst gespeicherte Wahl, sonst System. `?theme=` für Einbettungen.
- Feine Linien (`--rule`), Pillen-Knöpfe und -Segmente, Kopf auf allen Breiten sticky (A27, A28). Übergänge und
  Bewegung nach dem Abschnitt «Bewegung».
- Filter der Listen (Geschäfte, Abstimmungen, Thema der Ratsseite) ohne natives `<select>` (20.12.2026):
  Suche zuerst, dann Pillen «Name · Wert» mit gemeinsamer weisser Karte (`layout/Pop.tsx`; im roten
  Kopf im Fluss, unter den Filtern schwebend über der Liste). Gesetzt ist die Pille `--primary` gefüllt,
  daneben × zum Aufheben. Thema: Kacheln mit Themenzeichen, Name und Zahl der Geschäfte (Desktop drei
  Spalten, Tablet 641–900 px zwei, Handy eine, 48 px). Mehrheit: Zeilen mit runder Marke,
  `MajorityPattern` und Fraktionsnamen, Hinweis zu den Zeichen darunter. Reihenfolge als
  Segment-Umschalter (`Segments`), ohne Karte. Optionen als `listbox`, Pfeiltasten, Esc und Klick
  daneben schliessen. Der Rat gehört nicht in die Filterleiste (Sar, 20.12.2026: Rats-Umschalter überall
  gleich): ein Bauteil `layout/CouncilSwitch.tsx`, im roten Kopf in eigener Zeile direkt unter dem Titel
  (Werkstatt: heller Kopf ohne Rot, neben dem Titel), am Handy volle Breite, 44 px bei `pointer: coarse`. Immer eine
  Zeile: in schmalen Spalten knappere Ränder, dann umbrechen die Namen im Feld. Als Navigation Links mit
  `aria-current`, je Session und Legislatur, Adresse nur über `carriedSearch`: auf den vier Seiten der Bilanz
  (Session und Legislatur, beide Räte und je Rat) «Beide Räte | Nationalrat | Ständerat»; auf Fraktion, Werkstatt
  und Abstimmungen «Nationalrat | Ständerat», denn sie haben keine Seite beider Räte. Der Wechsel führt zur gleichen
  Session oder Legislatur. Gibt es sie dort nicht (Sondersession nur in einem Rat, Fraktion nur in einem Rat),
  ist der Eintrag auf Bilanz und Fraktion inaktiv, nie still eine andere Session; Werkstatt und
  Abstimmungen führen dann zur neusten des anderen Rats (`lib/councilTarget.ts`).
  Auf den Geschäften beider Räte «Beide Räte | Nationalrat | Ständerat» als Knöpfe mit `aria-pressed`
  für `?rat=` (bleibt `noindex`); «Auswahl zurücksetzen» lässt den Rat stehen, der Zähler zählt im
  gewählten Rat.

## Fraktionen

- Feste Folge in allen Grafiken, Legenden und Sätzen, beide Räte: Grüne, SP, GLP, Mitte, FDP, SVP (A17).
  Die Folge kommt aus dem Export (`displayOrder`); die Achsengrafik «Für Fachleute» bleibt positionsgetreu.
- Farben angelehnt an die Parteifarben (`--g-<Code>`, A2, A23). Nur als Fläche, nie als Text, und an
  jeder Fraktionsmarke das Kürzel (Farbsehschwäche). Grüne, GLP und SVP unterscheiden sich in
  Helligkeit und Farbton; neue Farben gegen alle sieben Flächen prüfen, normal und mit
  Farbsehschwäche, ≥ 3:1 zu `--hero-bg` und `--bg`.
- Muster heissen nur nach den Fraktionen, mit Zeichen (Mehrheit oben, übrige unten); keine Etiketten
  wie «bürgerlich» (A34). Lagerübergreifend gefüllt, ein Lager umrandet, gleich stark (A35).
- Geschlossenheit und Zugehörigkeit zu Mustern nur als Anzahl, nie als Erfolgsquote; keine Ranglisten
  und keine Sortierung von Fraktionen (A37). Ausnahme (20.12.2026, Tafel MehrheitLesen): Über der
  Musterliste zeigen Säulen je Fraktion, wie oft sie in der Mehrheit war (`majorityShare`, Anzahl und
  Prozent), in fester Folge, unsortiert; der Satz darüber nennt nur die Fraktion mit der höchsten Anzahl,
  bei Gleichstand alle. Unter der Mindestzahl nur Anzahlen. Am Handy (Behälter unter 360 px) Balken.
- Musternamen beginnen mit dem Unterschied (20.12.2026): Fehlen weniger Fraktionen, als dabei sind,
  heisst eine Mehrheit «Alle ausser ‹Fraktionen›» («alle» = Fraktionen des Rats im Ausschnitt), sonst
  ‹Fraktionen der Mehrheit›; Gleichstand nennt die Mehrheit (`lib/majorityName.ts`). Bei einer einzelnen
  Abstimmung nur, wenn alle fehlenden Fraktionen dagegen stimmten. Vorgelesen wird immer die ganze
  Zusammensetzung.
- Halbrund: Präsidium und Sitze ohne ausgewertete Fraktion vorne in der Mitte, nie am Bogenende; «Übrige»
  nur als Anzahl, nie nach Stimme aufgeteilt.
- Im Mehrheitsrechner keine Erfolgszahl für eine einzelne Fraktion. Keine Schätzfragen an Besuchende.
- Themenzeichen einfarbig, immer mit Text, nie in Fraktionsfarben und nie in Fraktionsgrafiken.

## Wortlaut

- Keine Siegersprache: «gemeinsam bei der Mehrheit», «Seite der Mehrheit», fr «décidés», nicht «remportés».
- «Zentrum der Achse» statt «Mitte» (Parteiname). «ohne Stimme» statt «abwesend».
- Mehrheit = Mehrheit der Stimmenden; das Ratspräsidium stimmt nicht mit (ParlG Art. 80). Nie behaupten,
  eine Mehrheit brauche mehr als die Hälfte der Sitze, ausser bei Beschlüssen mit Mehrheit aller Mitglieder
  (BV Art. 159 Abs. 3).
- Band (Massstab) = nur frühere abgeschlossene Sessionen, immer als kleine Grafik (A48): Balken pro
  frühere Session, Punkt diese Session, Wort nur daneben («wie früher», «höher als früher», «tiefer als
  früher», laufend mit «bisher»), Zeile «früher a bis b», Vorlegislatur «Sessionen der Vorlegislatur».
  Ohne Band ein leerer Rahmen und «Noch kein Vergleich». Das Wort kommt aus `scale.position`.
- Kopf der Bilanz als Folien (M3.10): eine Aussage, ein Bild, Zählen statt Prozent («n von N»).
  Liegen mehrere Muster auf Platz 2 gleichauf, entfällt die zweite Folie (kein Herausgreifen nach
  Reihenfolge); auf Platz 1 «…, gleichauf mit einem weiteren Muster». Lager-Satz nur mit Fraktionsnamen
  aus `groups[].side`, ohne Zentrum (A49). Die Legislatur-Bilanz behält den bisherigen Kopf.
- Legende «nicht gezählt (fast einstimmig oder Stimmengleichheit)».
- Abstimmungstyp `proposal` (ab Regeln 0.17.0): de «Vorstoss», fr «Intervention parlementaire» (kurz
  «Intervention»), it «Intervento parlamentare» (kurz «Intervento»). Ältere Exporte kennen ihn nicht.
- Hervorhebung pro Geschäft (16.12.2026): Entscheidend ist die Schlussabstimmung, sonst die
  Gesamtabstimmung, sonst die Abstimmung über einen Vorstoss, jeweils die späteste (`lib/keyVote.ts`).
  Gilt für Geschäftsliste, Abstimmungszeilen (`is-key`) und die entscheidenden Zeilen der Karte je Vorlage. In der Abstimmungsliste der Session bleibt eine
  Vorstoss-Abstimmung, die allein in ihrer Gruppe steht, ohne Rahmen. Die wichtigen Entscheide der Session (KeyVotes,
  Markierung im Teppich, `isKeyVote`) bleiben bei Schluss- und Gesamtabstimmungen, sonst gingen die
  Gesetze unter den vielen Vorstössen unter.
- Geschäftsseite, Abschnitt «Weg und Abstimmungen» (21.12.2026, Anker `#reise`, `viz/Vorlagen.tsx`, `viz/Reise.tsx`,
  `lib/reise.ts`, Probe `scripts/reise.test.mjs`): je Vorlage eine Karte mit Titel, KI-Satz, Link «Entwurf im Bundesblatt»,
  Schritten, entscheidenden Abstimmungen und dem Knopf «Alle n Abstimmungen zeigen». Keine Grafik mit einzelnen
  Abstimmungen: Der Weg erklärt den Ablauf, die Zeilen führen zu den Abstimmungen, keine steht zweimal da.
  - Schritte: Zeichen, Rat, Zeitraum und amtlicher Beschluss in Worten, das Zeichen sagt nie allein etwas aus. Mehrere Tage
    desselben Rats in derselben Session sind ein Schritt, eine andere Session ist ein neuer. Im Schritt steht der Beschluss mit
    Klasse (`decision_classes`); Verfahren wie Fristverlängerung oder Dringlichkeitsklausel verdrängt ihn nie. Am selben Tag
    gilt die Folge der Beschlüsse im Export, nicht Nationalrat vor Ständerat. Schlussabstimmungen, Beschlüsse zur
    Einigungskonferenz und gleich lautende Beschlüsse ohne Klasse beider Räte am selben Tag sind einer («Beide Räte»).
    Ab drei Differenzen hintereinander ein Schritt «Räte uneins, n Beratungen», n aus den Daten; eine oder zwei bleiben
    einzeln. Offene Schritte gestrichelt, nur solange die Räte beraten. Waagrecht mit Linie, in
    schmalen Karten senkrecht (Container Query).
  - «Räte uneins» erst, wenn der andere Rat schon beschlossen hat; davor steht der amtliche Name («Abweichung») mit dem
    Kreis, und der andere Rat ist offen («Noch kein amtlicher Beschluss»). «Räte einig» nur, wenn der andere Rat zuvor
    etwas beschlossen hat; sonst der amtliche Name (Zustimmung zu einer Rückweisung). Fehlt die Schlussabstimmung eines Rats
    in den Daten, kommt das Zeichen aus dem amtlichen Beschluss «Annahme in der Schlussabstimmung».
  - Abstimmungen ohne Angabe der Vorlage: bei Vorstössen (nur eine Vorlagenzeile ohne Nummer oder mit Nummer 0) im
    selben Weg, sonst eine eigene Karte ohne Weg. Kein Schritt steht ohne Worte da.
  - Anker: `#reise`, `#all-votes` und der ältere `#vorlagen` führen zum Abschnitt.
  - Entscheidende Abstimmungen: immer sichtbar, mit der Gegenseite («Dagegen: …») und ohne «Mehrheit: …», weil beides
    dasselbe sagt; «nicht gezählt» bleibt. Sind alle Abstimmungen aufgeklappt, weichen sie der ganzen Liste, dort
    steht «Mehrheit: ‹Name›» (Namensregel oben).
  - Knopf: entfällt nur, wenn die Vorlage keine Sätze zu Artikeln hat und die Zeilen der Karte schon alle Abstimmungen
    zeigen (höchstens drei oder lauter entscheidende).
- Stand heute je Vorlage und Vorstoss (22.12.2026, `lib/stand.ts`, `viz/StandNow.tsx`, Probe `scripts/stand.test.mjs`;
  Zustände in `docs/methode.md`): Wort, Zeichen und Satz kommen nur aus diesem Modul. Nicht zu verwechseln mit der
  Kapsel «Stand» (Daten). Ohne Einträge (ältere Exporte) bleibt jede Seite wie ohne Stand.
  - Immer Wort plus Zeichen: beschlossen, Räte einig, Auftrag und Empfehlung mit Haken auf `--done-bg`; offen weiss,
    gestrichelt, Uhr; gescheitert weiss mit Kontur, Kreuz; abgeschlossen neutral mit Strich. Kein Grün, kein Orange.
  - «Beschlossen» meint das Parlament, nie Inkrafttreten oder Volksabstimmung. «Empfehlung ans Volk» nennt keine
    Richtung. Sagt der Satz, wer dagegen war, nennt er auch den Rat, der dafür war.
    Grenze: Entschied der andere Rat nur mit einem Freitextbeschluss, steht nur, wer ablehnte.
  - Auftrag an den Bundesrat immer in der Vergangenheit («hat beauftragt»). Sagt der amtliche Status mehr als «Überwiesen an
    den Bundesrat», steht er unverändert als kleine Zeile in der Kopfkarte.
  - «Geht zurück an» nur, wenn der Rat am Zug laut den Beschlüssen schon entschieden hat; sonst «Als Nächstes stimmt … ab».
  - Geschäft: Bei mehreren Vorlagen zählt die Kopfkarte alle («1 von 4 Vorlagen beschlossen», Balken als Schmuck, Satz mit
    den übrigen Anzahlen, auch jenen ohne Eintrag), und jede Karte trägt immer das Zeichen neben
    «Vorlage n» und den Satz, auch wenn die Kopfkarte bei einer Volksinitiative nur die Empfehlung nennt. Bei einer Vorlage oder einem Vorstoss steht beides nur in der Kopfkarte.
  - Abstimmung: Abschnitt «Stand heute» vor «Wer mit wem?», nur bei Gesamt- und Schlussabstimmungen und Vorstössen, mit dem
    Weg der Vorlage und «Diese Abstimmung» (`aria-current="step"`). Datum: «abgerufen am …» aus `standAsOf`.
  - Abstimmungsliste: Zeile «Heute: …» unter der Mehrheit, bei denselben Typen. Die Seite wartet auf `stand-<id>.json`
    (die Abstimmung auf die Schale), damit nichts nachträglich wächst, aber höchstens 2 s; danach bleibt sie ohne Stand
    (`lib/inTime.ts`); auf der Geschäftsseite fehlt die Zeile, weil die Karte es sagt.
- Quellen auf der Geschäftsseite (21.12.2026): Der Entwurf steht in der Karte seiner Vorlage, Curia Vista und Botschaft unter
  «Angaben zum Geschäft»; unten steht nur, was oben fehlt. «Debatten nachlesen» ordnet das Amtliche Bulletin nach Rat und
  Session, je Tag eine Pille («28. Sept.»), mehrere Debatten am selben Tag nummeriert («30. Sept. 1 2 3»), vorgelesen
  «Debatte im Ständerat, 30. September 2026, Teil 2». Belege der Artikel und die Seite der Abstimmung nennen Rat und Tag gleich
  («Debatte im Nationalrat, 10. Dezember 2026»). Rat und Tag kommen aus den optionalen Feldern `council` und `date` von
  `vorlagen.source.bulletin`; ohne sie steht «Amtliches Bulletin, Teil n».
- Liste der Abstimmungen ohne Musterlegende (19.12.2026): Jede Zeile zeigt das Mehrheitsmuster der
  Abstimmung (Kacheln in Fraktionsfarben, oben Mehrheit, unten Minderheit, auf der Linie gespalten) und
  darunter die Notiz «Mehrheit: ‹Name›» (Namensregel oben), bei nicht gezählten «Nicht gezählt: …». Vorgelesen
  wird das ganze Muster. Auch der Filter nennt «Mehrheit» mit Zeichen und Namen, nie «Muster n».
- Unter 30 gezählten Abstimmungen nur Anzahlen, auch in Teilen-Bildern und kopierten Sätzen (M5).
- Graue Sitze: «ohne ausgewertete Fraktion».
- Sitze früherer Sessionen: Sie stammen aus der letzten Abstimmung der neusten Session der Legislatur
  (`docs/methode.md`). Zeigt eine Seite Sitze einer anderen Session, steht dabei «Sitze: Stand ‹Session›»:
  Fraktionsseite, unter dem Halbrund im Kopf der Ratsseite, beim Mehrheitsrechner und bei «Wie eine
  Mehrheit entsteht» (Sitzbalken) in der Werkstatt (`lib/seatsSource.ts`, 21.12.2026).
- Datenstand im Kopf jeder Seite als Kapsel (`layout/StandCapsule.tsx`, 16.12.2026): ein Wert für alle
  Räte der Seite, nie getrennt nach Nationalrat und Ständerat. «Daten vorläufig · Stand ‹Tag›, ‹Uhrzeit›» mit
  dem jüngsten `lastVoteAt` der Räte (Ratsseiten: der Wert des Rats), im Browser nach dem Laden «Stand
  heute, …» bzw. «gestern» (Zürcher Kalendertag; vorgerendert und in Beschreibungen immer das Datum);
  ohne `lastVoteAt` (ältere Exporte) nur der letzte Sitzungstag. «Daten vollständig · Stand ‹letzter
  Sitzungstag mit Jahr›». «Vollständig» heisst `status: final`, also nach dem letzten Sessionstag abgerufen. Die
  Kapsel spricht immer von den Daten (seit 21.12.2026), nie «Abgeschlossen» allein: Neben dem Status eines Geschäfts
  («in Beratung») läse sich das als Widerspruch. Geschäftsseiten zeigen den Stand der neusten Sessionen beider
  Räte, nicht die letzte Abstimmung zum Geschäft. Laufende Legislaturen bleiben «Daten vorläufig». «Abgeschlossen»
  steht nur dort, wo die Session daneben genannt ist (Seite Daten). Unter 352 px Schrift 11 px. Die genaue
  Angabe je Rat (letzte Abstimmung mit Uhrzeit, Abruf) steht nur auf der Seite Daten (Kachel «Abgerufen»);
  die Abrufzeit sonst nur in der Quellenzeile im Fuss und auf der Seite Daten. Beschreibungen vorläufiger
  Seiten: «Satz. (Daten vorläufig, Stand …)». Verhalten der Kapsel (Entscheid 17.12.2026, Link seit
  21.12.2026): ein Link zur Seite Daten, der Stand leicht unterstrichen. Nach dem Laden offen, nach 7 s
  weich zugeklappt auf Symbol und Zustandswort («Daten vorläufig», «Daten vollständig»); Maus darüber (nur
  Geräte mit Überfahren) und Tastaturfokus klappen auf, Tippen, Klicken oder Enter führt auch zugeklappt zur
  Seite Daten. Jedes Aufklappen klappt nach 7 s wieder zu (Entscheid 19.12.2026); liegt Maus oder Fokus dann
  noch darauf, erst beim Verlassen. Zustand und Frist gelten über Seitenwechsel. Zugeklappt wird nur
  abgeschnitten (Spalte 0fr), der ganze Satz bleibt für Leseprogramme im Baum; Bewegung in
  `--motion-switch`, bei reduzierter Bewegung sofort (Ausnahme zu «Bedienelemente bewegen sich nie»).
  Vorrendern und Einbettungen: immer offen, kein Zeitgeber. Neue Daten (`lib/standUpdate.ts`,
  `lib/useStandUpdate.ts`): Solange die Seite sichtbar ist und vorläufige Daten zeigt, holt sie alle 5
  Minuten die Kopfdateien der gezeigten Sessionen (`<id>.head.json`, `cache: 'no-cache'`). Ist die letzte
  Abstimmung dort später (ältere Exporte ohne `lastVoteAt`: die Abrufzeit), stehen neben dem Symbol
  kreisende Pfeile (drei Umdrehungen, dann still; reduziert: still), die Kapsel klappt auf, sagt «Neue Daten
  · neu laden» (am Handy statt des Stands), ist dann ein Knopf und lädt beim Klick die Seite neu;
  Leseprogramme hören den Hinweis einmal über die Live-Region. Eine neue Abrufzeit ohne neue Abstimmung ist
  kein Hinweis. Fehler bleiben still. Die geplanten
  Abrufe und der Zustand der Prüfung (aktiv, Nachlauf, pausiert, verzögert, `lib/checkState.ts`, Probe
  `scripts/checkState.test.mjs`) stehen nur auf der Seite Daten: Glas-Tafel im roten Kopf und Abschnitt «Abruf heute»
  (Grafik und Zustände als Karten). Die Grafik folgt dem Zürcher Tag (`checkView`, 21.12.2026): am Sessionstag die
  Tagesachse 06–24 Uhr mit Prüffenster, Prüfungen und Nachlauf; am Tag nach dem Sessionsende nur die vollen Läufe; sonst
  «Abruf diese Woche» über acht Tage vom letzten bis zum nächsten wöchentlichen Lauf (`weekPlan`), der nächste mit Ring
  (und Wort, wenn es in die Spalte passt), Sessionstage als Band mit kleinen Quadraten. Die Legende zeigt nur Zeichen, die vorkommen; der Satz darüber nennt den Zustand.
  «jetzt» steht in einer eigenen Zeile über dem Band, die Uhrzeiten darunter. Geplante volle Läufe heissen nie «erledigt».
  Der nächste Lauf trägt ab übermorgen das Datum («Montag, 28. Dezember, 07:00»). Gerechnet im Browser nach dem Laden aus `updates.checks`, den Sessionen,
  `lastVoteAt` und `/pruefung.json` des Auslösers; vorgerendert nur ein neutraler Hinweis
  und der Ablauf eines Sessionstags ohne «jetzt» (auch der Rückfall ohne `updates.outsideSession`). Fehlt die Datei, gilt der
  Zeitplan allein, «noch keine Meldung», nie ein Fehler. Sessionstag heisst jeder Tag vom ersten bis zum letzten Tag der Session, auch das Wochenende dazwischen (wie Auslöser und Pipeline).
  Zeitangaben heissen in der Oberfläche «Schweizer Zeit», «heure suisse», «ora svizzera», nie nach Zürich (22.12.2026).
  «Bilanz» heissen nur Seiten beider Räte; Ratsseiten tragen den Rat im Titel («Nationalrat · ‹Session›»).
  Unter den Karten steht der wöchentliche Abruf «Ausserhalb der Session: jeden ‹Wochentag› um ‹Zeit› Uhr»,
  ausser in der Wochenansicht (dort nennt ihn der Satz über der Grafik); Tag und Zeit aus
  `updates.outsideSession` des Exports, ohne `updates` keine Zeile (10.12.2026, 21.12.2026).
- Hero der Startseite: Unter dem Halbrund «Nationalrat · Sitze in der Wintersession …», während einer
  laufenden Session «Nationalrat · Wintersession …, bis ‹letzter Sitzungstag›»; der Rat kommt aus dem
  gezeigten Export (10.12.2026, 12.12.2026).
- KI-Texte in eigener heller Karte, klar getrennt von amtlichen Daten und als ungeprüft gekennzeichnet (K12).
  Herkunft pro Textart und gezeigter Sprache (`review.kinds[K].written`, `translator`, 17.12.2026):
  von der Redaktion geschrieben → Chip «Von Menschen geschrieben» mit Stift-Zeichen statt KI-Funken, auf der
  Geschäftsseite darunter «Zuletzt bearbeitet am ‹Datum›», ohne Modell und ohne Prüfstatus. Aus einem von der
  Redaktion geschriebenen deutschen Text mit KI übersetzt → zuerst die Herkunft («Auf Deutsch von Menschen
  geschrieben, mit KI übersetzt am ‹Datum› mit ‹Modell›», ohne `translator` nur «… mit KI übersetzt»), dann
  der Prüfstatus der Übersetzung; ungeprüft heisst der Chip «KI, ungeprüft» wie bei jedem ungeprüften KI-Text.
  Die Teaser-Karte der Abstimmungsseite zeigt nur den kurzen Hinweis ohne Datum. Die Story-Karten zeigen
  seit dem Redesign keinen Chip.
  Zusammenfassung und Einfache Sprache als zwei grosse Pillen über dem KI-Hinweis der Geschäftsseite (Tafel
  DSGeschaeft, 16.12.2026; beides sind Zusammenfassungen, kein Umschalter). Fehlt eine Fassung, ist ihre Pille
  gesperrt und ein Satz sagt warum.
  Die Karte mit Departement, Kommission und Links heisst «Angaben zum Geschäft» (A57).

## Startseite

Entscheid 12.12.2026 (Karte «Wegweiser, Seiten mit Namen», Tafeln StandStartWegweiser und
StandStartWegweiserMobil): Die Startseite ist Wegweiser, die Bilanz ist Auswertung. Seiten heissen mit
Namen («Zur Bilanz der Wintersession 2026», «52. Legislatur»), nicht nur «Bilanz».

- Hero gleich hoch für beide Räte: Satz, Antwort und Vermerk aller Folien liegen im selben Feld übereinander
  (`.home-lead-stack`, `.phemi-stack`, `.phemi-note`), nur die aktuelle sichtbar; die Grafik hat die Höhe des
  höchsten Halbrunds. Beim Wechsel Nationalrat/Ständerat springt nichts, auf keiner Breite.
- Welcher Zeitraum im Hero: pro Rat die laufende Session, sobald dieser Rat mindestens
  `filter.min_counted_votes` (rules.yaml) gezählte Abstimmungen hat, bis 14 Tage nach Sessionsende;
  sonst die Legislatur (`lib/heroScope.ts`). «Entschieden in dieser Session» wechselt gleichzeitig.
- Hero (rote Fläche, `h1` «Wer mit wem?»): je Rat eine Folie im Halbrund mit dem häufigsten Muster
  der neusten Session (`headline.first` aus dem Kopf der Session), Nationalrat vor Ständerat, ein Punkt
  je Rat. Der Satz folgt dem Rat im Halbrund: Anteil des Musters aus dem Export (unter der Mindestzahl
  «x von y») «der gezählten Abstimmungen im Nationalrat in der Wintersession 2026, bisher: … gemeinsam
  in der Mehrheit», bei Gleichstand auf Platz 1 mit «…, gleichauf mit einem weiteren Muster» wie im Kopf
  der Session. Knopf `a.home-cta` «Zur Bilanz der ‹Session› →» und der Einstieg ins Intro. Am Handy
  und Tablet Titel, Satz, Knöpfe, dann das Halbrund (Tafel StandStartWegweiserMobil). Kein Häppchen im Hero. Ohne Muster im Kopf (ältere Daten) die Kernzahl der neusten Session.
- Hinweis «Session läuft» (Freigabe 12.12.2026, Tafeln StandStartLaufend und StandStartLaufendMobil):
  Band `aside.live-band` direkt unter dem Hero, nur solange der Kopf der neusten Session eines Rats
  `status: provisional` hat (keine Uhrzeit-Logik), erscheint zusammen mit dem Inhalt darunter (kein
  Springen). Wortlaut: fett «Die ‹Session› läuft.» als eigene Zeile (fester Absatz), dann «Woche n von w, bis ‹Ende›.» (Woche aus dem
  Abruftag wie «Stand der Session») und «Ausgewertet bis Sitzungstag n (‹Tag›), die Zahlen ändern sich
  noch.» (n = Stelle von `lastSittingDay` in `sittingDays`; ohne `lastSittingDay` entfällt der Satz).
  Laufen beide Räte in derselben Session, ein Satz ohne Rat; ist der letzte Sitzungstag je Rat
  verschieden, nennt der Satz beide Tage ohne Nummer («bis 8. Dezember im Nationalrat und 10. Dezember
  im Ständerat»), keiner wird bevorzugt. Läuft nur in einem Rat eine Session (oder je Rat eine andere),
  «Im Nationalrat läuft die …» mit dem Stand dieses Rats. Hat bei gleicher Session nur ein Rat einen
  letzten Sitzungstag, nennt der Satz diesen Rat («… bis 10. Dezember im Ständerat»). Bei verschiedenen
  Sessionen je Rat führt der eine Link zur neusten Session (selten, bewusst so). Link «Zur Session-Übersicht →» zur Session
  beider Räte (nicht `a.home-cta`), am Handy unter dem Text, mindestens 44 px hoch. Fläche `--surface`
  mit Linie unten; der Punkt in `--accent` ist das einzige Lila (Grafikelement, nie Fläche). Sein Ring
  pulsiert sanft genau zwei Durchläufe à 2.4 s (unter 5 s, WCAG 2.2.2) und steht dann still, bei
  `prefers-reduced-motion: reduce` gar nicht. Kein Häppchen im Band und keines direkt davor oder danach.
  Logik in `lib/live.ts`, Probe `scripts/live.test.mjs`.
- «Seit ‹Monat Jahr›: Welche Seite war öfter bei der Mehrheit?» (Beginn der Legislatur; Titel ohne
  Siegersprache nach dem Kommunikationskonzept, A79): je Rat eine weisse Karte,
  beide gleich gross (am Handy untereinander), aus `majoritySide` im Rats-Index. Balken links,
  ausgeglichen (hohl), rechts mit Breiten aus `count / counted` (Darstellung), darunter je Seite Anteil,
  Musterzeichen nur mit der oberen Zeile und «mehr mit: ‹Fraktionen›» (Namen aus dem Export, ungebeugt,
  darum mit Doppelpunkt), dann «Ausgeglichen: n Abstimmungen». Unter der Mindestzahl die Anzahl mit
  Einheit («12 Abstimmungen») und kein Balken. Der Untertitel nennt die Fraktionen nur, wenn die Seiten
  in allen gezeigten Räten gleich sind (im Ständerat fehlt sonst etwa eine nicht ausgewertete Fraktion),
  «Beide Räte gleich gerechnet» nur bei zwei Karten. Leere Zellen im Zeichen mit `--cell-line` (≥ 3:1). Seiten nur nach ihren Fraktionen, kein
  Etikett wie «links» oder «bürgerlich» im sichtbaren Text (A34), das Zentrum erscheint nicht. Balken mit
  `role="img"` und allen Werten im `aria-label`; Farben `--side-l` und `--side-r`, je mindestens 3:1 zur
  Karte und zueinander, hell und dunkel. Häppchen «Fraktion» unter dem Untertitel, darunter der Link zu den
  häufigsten Mehrheiten in der Bilanz der Legislatur. Ohne Feld bei beiden Räten kein Abschnitt, bei
  einem nur der vorhandene Rat.
- «Bilanzen und Abstimmungen»: drei weisse Karten, Session und Legislatur ganz klickbar über den Link im
  Titel (Fokusring am Kartenrand), Abstimmungen mit zwei Links je Rat auf die Liste der neusten Session.
  Anzahlen nur aus den Köpfen der Sessionen; sind die neusten Sessionen der Räte verschieden, nennt die
  Karte je Rat die Session. «Legislatur» und der Link unter den Seiten führen nur dann auf `/{lang}/leg{n}/`,
  wenn `legislature-<n>.json` da ist, sonst auf die Legislatur des Rats (Nationalrat vor Ständerat).
- Danach die Grundsätze. Lila nur in den Häppchen «Kurz erklärt».

## Navigation

- Seitenstruktur (A52): Startseite `/{lang}/` als Wegweiser (12.12.2026, siehe «Startseite»); Session-Seite
  beider Räte `/{lang}/{session}/`; Legislatur beider Räte `/{lang}/leg{n}/` (12.12.2026, Tafeln
  StandLegislaturBeide*, aus `legislature-<n>.json`, gleiche Bausteine wie die Session-Seite; dazu die vier
  häufigsten Mehrheiten mit Verlauf je Rat und Ratsschalter (bis 12.12.2026 auf der Startseite); Schlussabstimmungen zeigt die Legislatur-Seite nicht, weder je Rat noch Session für Session (Sar, 20.12.2026); «Bilanz» aktiv); darunter die Ratsseite (Bilanz) `/{lang}/{rat}/{zeitraum}/` mit Liste,
  Abstimmung, Fraktion und Werkstatt; Geschäftsseite `/{lang}/business/{id}/`; Geschäfte der Legislatur
  `/{lang}/leg{n}/businesses/` (16.12.2026). «Bilanz» im Kopf und `a.home-cta` führen zur Session-Seite
  der neusten Session («Los geht’s» im Intro schliesst nur das Intro, die Startseite bleibt); fehlt deren `session-<id>.json`, die Ratsseite der neusten Session (NR vor SR).
- Brotkrumen auf jeder Seite unter dem Kopf: Startseite › Session › Rat › Seite, bei einer Legislatur
  Startseite › Legislatur › Rat › Seite (`layout/Breadcrumbs.tsx`, `lib/crumbs.ts`).
- Rat steht am Seitentitel (Rats-Umschalter, auf der Bilanz mit «Beide Räte», `layout/CouncilSwitch.tsx`); der Zeitraum steht als Zeitraum-Wähler im
  Kopf, das Thema als Filterpille mit Kacheln im Abschnitt «Entscheide nach Geschäft» (hebt nur hervor, `?thema=`), das
  Muster gehört nicht in die Auswahl (die Liste zeigt den Rat weiter im Band). Ablauf und «Wie eine Mehrheit
  entsteht» stehen in der Werkstatt, nicht auf der Ratsseite (DSRat, 16.12.2026).
- Werkstatt: Jede Frage hat unter dem Titel drei kurze Erklärungen nebeneinander (am Handy untereinander):
  worum es geht, was es zeigt, wozu (`.ws-explain`, Texte in `content/seiten/workshop.json`). Ohne Zahlen,
  gültig für Session und Legislatur; die Rechnung erklärt die Einleitung darunter. Dazu aus dem Export: der
  Vergleich mit früheren Sessionen bei Frage 1 (`crossCampScale`) und wie sicher Achse und Zentrum sind
  (`explainedVariance`, Bootstrap). `majorityShare` je Fraktion steht hier nicht; es steht über den Musterlisten (Ausnahme zu A37 oben).
- Seiten beider Räte: Zeitraum-Wähler ohne Thema (A63): «Session» führt zur neusten Session der
  Legislatur, das Raster zu den Session-Seiten, «Legislatur» direkt auf die Legislatur beider Räte
  `/{lang}/leg{n}/` (dort gewählt; ohne ausgewertete Legislatur gesperrt). Die Legislatur je Rat erreicht man über den
  Rats-Umschalter im Kopf und über «Zu den Räten» am Seitenende.
- Fraktionsseite: im Kopf Rats-Umschalter und Zeitraum-Wähler, beide mit Ziel derselben Fraktion. Kapsel über dem Titel
  nur bei gewählter Session («‹Legislatur› und ‹Session›»), weil die Seite dann beide Zeiträume zeigt.
- Oben: Bilanz, Abstimmungen, Angebot. Methode, Daten, Über uns, Datenschutz (`/{lang}/privacy/`, eigene Seite seit
  16.12.2026, `#privacy` auf Über uns leitet dorthin) im Fuss. Fussseiten im Aufbau der Tafeln DSDaten, DSMethode,
  DSAngebot, DSUeberUns, DSDatenschutz: roter Kopf, Abschnitte der Tafel, darunter alle Einzelheiten (nichts fällt weg). Name im Kopf führt zur
  Startseite `/{lang}/` (A13, A36).
- Suche im Kopf jeder Seite (12.12.2026, `layout/SiteSearch.tsx`, Logik `lib/search.ts`): Feld ab 961 px, darunter
  Lupen-Knopf mit Vollbild-Dialog; Taste «/» setzt den Fokus. Der Index der Sprache (`search-<lang>.json`) lädt
  erst beim ersten Fokus. Treffer gruppiert: Geschäfte (bis 4, «Alle n zeigen»), Abstimmungen (Knöpfe je Rat zur
  gefilterten Liste der laufenden Legislatur), Seiten. Ohne Akzente und Gross/klein, alle Wörter, Nummer genau,
  ein Tippfehler nur ohne andere Treffer. Markierung mit `.hit`, nie `<mark>`. Combobox mit Listboxen,
  Esc schliesst und leert nicht. Kein Treffer für Ratsmitglieder: Der Index enthält Geschäfte und Seiten.
- Abstimmungsliste der Legislatur `/{lang}/{rat}/leg52/votes/`: nach Session gegliedert, neuste zuerst und offen,
  Abschnitte laden beim Aufklappen, je 50 Abstimmungen. Filter `?q=` aus dem Suchindex, Sessionen ohne Treffer
  ausgeblendet, die zwei neusten mit Treffern offen; gefilterte Ansichten `noindex`.
- Abstimmungsliste der Session `/{lang}/{rat}/{session}/votes/`: Umschalter «Neuste zuerst» (Standard) und
  «Älteste zuerst» (`?order=old`, `noindex`); der Parameter bleibt nur beim Sprachwechsel auf derselben Seite.
- Jede gezählte Zahl ist ein Link zur Liste genau dieser Abstimmungen (16.12.2026, `lib/voteFilter.ts`, Probe
  `scripts/voteFilter.test.mjs` mit Zahl gleich Listenlänge): `?mehrheit=g.s.gl` (genau diese Fraktionen bei der
  Mehrheit, also ein Muster der Session oder der Legislatur), `?geschaeft=<id>`, `?gezaehlt=1`, `?geschlossen=<code>`,
  in der Liste der Session und der Legislatur; die Statuszeile nennt den Filter in Worten, gefilterte Ansichten
  `noindex`, die Parameter bleiben nur beim Sprachwechsel. Anzahl je Session in der Legislaturliste aus Kopfdatei und
  Rats-Index. Muster der Ratsseite weiter mit `?muster=k`. Bei Gleichstand mehrerer Muster oder Geschäfte kein Link.
- Geschäfte der Legislatur beider Räte `/{lang}/leg{n}/businesses/`: Karten wie die Geschäfte der Session, nach
  Session gegliedert, neuste offen, jede Session lädt beim Aufklappen ihre Berichte; Anzahl je Session aus
  `legislature-<n>.json`, Filter `?q=` aus dem Suchindex. «Geschäfte» im Kopf aktiv.
- Hinweis «Neu hier? Einführung ansehen» (`layout/NewHere.tsx`) auf allen Unterseiten im roten Kopf als weisse
  Pille (Tafeln DS*, 16.12.2026), ohne Lila; öffnet das Intro der Startseite (`#intro`), Schliessen führt zurück. Weg, sobald das Intro
  gezeigt oder der Hinweis geschlossen wurde (derselbe Eintrag im Browser wie das Intro).
- Bilanz und Abstimmungen auf jeder Seite, auch auf Methode, Daten, Über uns und 404 (A22). Prüfen mit
  `tools/qa/nav-check.cjs`.
- Hero der Startseite: Anhalten/Abspielen als Symbol (zwei Balken, Dreieck, Name und Tooltip
  wechseln mit dem Zustand, `viz/PlayPauseButton.tsx`), sichtbar ein Kreis von 36 px, Trefferfläche
  44 × 44 px. Das Intro (sieben Tafeln, A61) blättert nie von selbst und hat keinen Abspielknopf (A46); Wechsel über
  Weiter, Zurück, Segmente, Pfeiltasten und Wischen (wie der Bilanz-Kopf, `lib/useSwipe.ts`). Die Segmente zeigen
  erledigte Schritte gefüllt. Die Fortschrittssegmente des Intros sind Knöpfe («Schritt 2
  von 7: Titel», `aria-current="step"`) und springen wie Zurück und Weiter; der Balken bleibt schmal, die
  Trefferfläche reicht in den Rand. Leere Segmente in `--intro-seg`, mindestens 3:1 zur Fläche
  (WCAG 1.4.11), nicht `--hero-line` (10.12.2026).
- Lange Geschäfte (21.12.2026, Tafel GeschaeftNavigation, `viz/Vorlagen.tsx`, `viz/VorlagenNav.tsx`, Logik
  `lib/vorlagen.ts`, Probe `scripts/vorlagen.test.mjs`): Die ganze Liste einer Vorlage gliedert sich in Kapitel
  aus dem amtlichen Gegenstand: ganze Vorlage, Thema (gleiches erstes Wort), Artikel der Vorlage, Gesetze nach
  Alphabet, Anhänge, Weitere; darin die Artikel. Jede Abstimmung steht genau einmal, die amtliche Bezeichnung bleibt in
  der Zeile. Kurzformen eines Rats führt `LAW_ALIAS` zusammen. Anträge und Verfahren stehen unter «Weitere», nie ein
  Name eines Ratsmitglieds als Kapitel oder Pille. Ab zwei Vorlagen starten alle Listen zugeklappt; jede Vorlage, jedes Kapitel und jeder
  Artikel hat einen Anker (`#vorlage-1-entsendegesetz-art-2`), der beim Öffnen des Links aufklappt und hinspringt.
  Der Link von der Abstimmungsseite führt zum Artikel der Abstimmung (`#vorlage-1-abstimmung-nr-…`).
  Das Verzeichnis «Inhalt» zeigt dieselben Kapitel (ab zwei Vorlagen oder drei Kapiteln): ab 1100 px als Spalte links unter
  dem Kopf mit eigenem Scrollbereich, darunter als schwebende Pille mit der aktuellen Stelle (am Handy über der
  Tab-Leiste, nur solange die Liste im Bild ist), die ein Blatt von unten öffnet. Aktiv mit `aria-current="location"`, im
  aktiven Kapitel die Artikel als Pillen. Ein Klick öffnet, springt unter den Kopf und setzt den Fokus auf den Titel;
  gleiten nur auf kurzen Wegen, bei reduzierter Bewegung nie. Vorlagentitel gekürzt ab dem ersten unterscheidenden Wort («… »), voll
  beim Darüberfahren und für Leseprogramme.
- Zurück und Vorwärts (19.12.2026, `lib/keep.ts`): Zurück landet an derselben Stelle mit denselben offenen
  Abschnitten wie beim Absprung, auch nach Neuladen oder von einer fremden Seite; die Höhe wird erst gesetzt,
  wenn die aktuelle Seite fertig ist (kein Lade-Platzhalter, Höhe ruhig und hoch genug für das Ziel), und
  die gemerkte Stelle gewinnt über einen Anker, auch bei Seiten, die erst danach erscheinen, bis man selbst
  scrollt. Danach bekommt der Link des Absprungs den Fokus zurück, wenn er sichtbar ist (Fokusring nur nach
  Tastatur). Eine neue Seite über einen Link beginnt oben und nach Standard, ebenso ein neuer Filter
  (`useKeptFilter`). Neue Aufklapp-Zustände («Mehr anzeigen», Aufklapper, Portionen) mit `useKept` statt
  `useState`; flüchtige Bedienelemente (Menüs, Suche, Popover, angeheftete Tooltips, Clip-Feed) nicht. Den
  Verlauf schreiben nur `navigate`, `pushEntry` und `replaceEntry`; wer die Adresse auf demselben Eintrag
  ändert, gibt `history.state` weiter.

- Fehler: Lädt eine Datei nicht, steht `ErrorState` (`layout/States.tsx`) am Ort des Inhalts. Scheitert das Zeichnen
  oder fehlt ein nachgeladener Teil auch nach dem Neuladen (`lib/reload.ts`: höchstens einmal pro Minute
  und 3-mal bis zum nächsten ruhigen Start), zeigt die Fehlergrenze
  (`layout/ErrorBoundary.tsx`) den Fehlerzustand der ganzen Seite: Titel (einziges `h1`), ein Satz, «Seite neu laden»,
  «Zur Startseite» (nicht auf der Startseite); Kopf, Tab-Leiste und Fuss bleiben, eine andere Seite geht wieder. Fokus auf
  den Titel nur, wenn er sonst verloren wäre, sonst Ansage über die Live-Region. In der Einbettung dieselben Sätze ohne
  Titel und Fokus, mit Link auf die volle Seite.
- Scheitert die App beim ersten Laden, bleibt der vorgerenderte Inhalt stehen, darüber im Fluss eine Hinweiszeile
  (`.static-note`, `lib/startup.ts`) mit «Seite neu laden», nicht klebend, nicht schliessbar. `#root` bekommt dann kein
  `data-ready`. Der Fehlerzustand trägt `data-app-failed`; das Vorrendern speichert eine solche Seite nie.
  Dasselbe gilt, wenn der Hauptinhalt beim ersten Laden ein Datenfehler wäre; ein Fehler in einem Teil der Seite
  ersetzt den vorgerenderten Inhalt wie sonst. Lädt nach der Höchstzeit (`MAX_MS`) noch ein Nebenteil, übernimmt die
  App; ist der Hauptinhalt selbst noch ein Platzhalter, bleibt der vorgerenderte Inhalt, bis die App bereit oder
  gescheitert ist. In Einbettungen und ohne vorgerenderten Inhalt zeigt die App ihren Zustand direkt. Die gemerkte
  Scrollhöhe wird im stehen gebliebenen Inhalt einmal gesetzt, danach stellt der Browser sie wieder her.
- Fehlen nur Bundeshaus-Zeichnung und Clip-Feed der Stories, bleibt die Seite ganz: keine Zeichnung, und das Poster
  führt zur Seite der Folge (`viz/stories/lazy.tsx`).
- Bekannte Grenze: Lädt das Hauptskript selbst nicht, bleibt der vorgerenderte Inhalt stehen, aber ohne Hinweiszeile.

## Bewegung

Entscheid A104. Werte in `web/src/styles.css` (`:root`), Abfragen in `web/src/lib/motion.ts`.

- Ändern statt Erscheinen: bewegt wird, was sich in den Daten ändert. Was nur auftaucht (Seite,
  Listenzeilen, Auswahlkarte), steht sofort da. Ausnahme: kurze Rückmeldung auf Bedienung (Zeigen,
  Fokus, Antippen, Klappe, Tooltip), höchstens 160 ms und höchstens 4 px Weg. Zweite Ausnahme: das Blatt des
  Verzeichnisses (Navigation, lange Geschäfte) gleitet in `--motion-switch` von unten herein.
- Dieselbe Sache bleibt dieselbe Marke (Fraktion, Abstimmung, Session) und gleitet zum neuen Wert;
  stabile React-Keys. Folge aus den Daten (Zeit, `displayOrder`), nie zufällig.
- Bewegung trägt nie allein eine Aussage; nach einem Wechsel bleibt der alte Wert als hohle, blasse
  Vorher-Marke. Zahlen im Text springen, sie zählen nie hoch. Keine Federkurven auf Skalen.
- Lesende bestimmen das Tempo (A46): von selbst laufen nur Hero und Stories (ein Clip spielt einmal und
  bleibt stehen, nie von selbst zum nächsten). Kurz und unterbrechbar: ein neuer Klick startet vom aktuellen Stand.
- Nicht: Schleifen, Unschärfe, Parallaxe, hochzählende Zahlen, Bewegung unter dem Zeiger, an das
  Scrollen gekoppelte Datenwerte.

Tokens:

| Token | Wert | Wofür |
| --- | --- | --- |
| `--motion-feedback` | 140ms | Zeigen, Fokus, Antippen, Klappe, Farbe und Rahmen |
| `--motion-switch` | 240ms | Ansicht umschalten, Hervorheben und Verblassen, Seitenwechsel |
| `--motion-data` | 600ms | Marken gleiten zu neuen Werten |
| `--motion-stagger` | 30ms | je Schritt einer Staffel, gesamt höchstens 400ms (gilt nicht auf der Bühne eines Clips der Stories: dort die Fenster aus `lib/clips.ts`) |
| `--ease-out` | `cubic-bezier(0.2, 0.8, 0.2, 1)` | Erscheinen, Rückmeldung |
| `--ease-move` | `cubic-bezier(0.5, 0, 0.2, 1)` | Gleiten zwischen zwei Werten |

`linear` nur für Fortschritt und Zeichnen entlang der Zeit. Ein Wechsel: ausblenden, was wegfällt
(feedback), gleiten, was bleibt (data), einblenden, was neu ist (switch), überlappend, gesamt unter 1 s.

- Bausteine: Gleiten (`transform`), Wachsen (`scaleX`/`scaleY` von der Grundlinie), Zeichnen
  (`pathLength` und `stroke-dashoffset`), Verblassen (nicht gewählte Marken 25 % Deckkraft),
  Vorher-Marke, Seitenwechsel. Nur `transform` und `opacity` animieren, nie Breite, Höhe oder Layout.
  Zustandswechsel als CSS-Übergang, Staffeln und FLIP mit der Web Animations API, keine Bibliothek und
  keine d3-transition. `will-change` nur während einer Bewegung. Bedienelemente bewegen sich nie; Ausnahmen:
  das Auf- und Zuklappen der Kapsel Datenstand (Breite über `grid-template-columns`, Entscheid 17.12.2026) und
  die Auswahl der Navigation.
- Auswahl der Navigation (`lib/navGlide.ts`): Pille im Kopf und Fläche in der Tab-Leiste sind das `::before` des
  aktuellen Links und gleiten in `--motion-switch` mit `--ease-move` zum neuen, auch bei Zurück und Vor. Die Schrift jedes
  Links wechselt so weit, wie die Fläche unter ihm liegt (`--nav-on`). Ohne Vorgänger einblenden, ohne
  Nachfolger ausblenden, unterbrochen vom aktuellen Stand weiter. Der angetippte Link zeigt sich sofort
  gedrückt (`data-pending`: Ring im Kopf, Fläche in der Tab-Leiste), bis die neue Seite steht; dafür beginnt der
  Übergang ein Bild später, höchstens 32 ms.
- Seitenwechsel (`navigate` in `lib/route.ts`): View Transition nur, wenn der Browser sie kennt,
  Bewegung erlaubt ist und sich der Seitentyp ändert. Bleibt er gleich (anderer Rat, andere Session,
  anderer Zeitraum, andere Sprache), wechselt die Seite ohne Übergang. Die neue Seite steht
  sofort da, die alte blendet darüber in `--motion-switch` aus, ohne Verschieben und ohne den Streifen des Kopfs.
  Kopf, Tab-Leiste und Kapsel Datenstand blenden nie über. Kopf und Kapsel liegen im ausgesparten Streifen und
  tragen keinen `view-transition-name`: Safari zeichnet klebende Elemente mit Namen nach dem Übergang nicht mehr.
  Nur die Tab-Leiste trägt einen, wenn sie vorher und nachher am selben Ort steht. Den Zustand des Kopfs
  (Glas) setzt der Wechsel im selben Schritt ohne Farbübergang (`settleHead` in `lib/useBrandBox.ts`). Solange das
  alte Bild steht, ist das Milchglas deckend, weil der Browser darin die Unschärfe weglässt (`data-vt-hold`).
  Das alte Bild bleibt höchstens 400 ms stehen, bis die neue Seite keinen Lade-Platzhalter mehr hat.
  Lädt sie länger, bleiben der rote Seitenkopf und die Kapsel mit dem zuletzt gezeigten Stand stehen
  (`layout/PageWait.tsx`), ausser in Einbettungen. Nach einem Fehler steht kein alter Stand.
  Zurück und Vor im Browser ohne Übergang. `navigate(href, { from })` gibt ein angetipptes Element als
  geteiltes Element mit (Name `vt-shared`). Ohne «types».
- Reduzierte Bewegung: ein Sammelblock am Ende von `styles.css` setzt alle `--motion-*` auf 0ms; keine
  View Transition, sofort das Endbild. Vorher-Marke, Hervorheben und Verblassen bleiben,
  nur ohne Übergang. Blöcke, die ein Endbild erzwingen (`transform: none`), stehen bei ihrem Baustein.
  Skripte fragen nur `lib/motion.ts` (`prefersReducedMotion()`, `useMotion()`), nie selbst; Dauern
  und Kurven der Tokens lesen sie ebenso nur dort (`motionMs()`, `motionEase()`).
- Hero der Startseite (`.home-hero`, Halbrund `.phemi`): bleibt eigen, ohne Tokens. Links und Knöpfe
  darin behalten ihre Übergänge (160 ms, `ease`), auch bei reduzierter Bewegung.
- Automatisiert (`automated()`: webdriver, `?theme=`, `?embed=`, iframe): Endbild, keine Bewegung, damit
  Bildvergleiche, Vorrendern und Überwachung stabil bleiben.
- Vorrendern: das HTML zeigt immer das Endbild. Startzustände (Deckkraft 0, Länge 0) setzt erst das
  Skript nach dem Laden; erstes Sichtbarwerden per IntersectionObserver, einmal.
- Leistung: höchstens so viele gleichzeitig bewegte Marken wie das Halbrund (200), kein Schritt über 50 ms.
- Wo Bewegung Daten zeigt:
  - Session wechseln (Rat-Seite): Punkt in Folien und Massstäben gleitet, hohle Vorher-Marke bleibt,
    nur bei gleicher Aussage und gleicher Grundlage des Bands. Rat wechseln: Nähe-Leiter,
    Lagerübergreifend, Geschlossenheit und Themenfelder gleiten oder wachsen von der Grundlinie, Muster
    blenden über, keine Vorher-Marke zwischen den Räten. Die Seiten werden bei einem Wechsel neu
    angelegt: `lib/glideMemory.ts` merkt die alten Werte über den Ladezustand, `lib/glide.ts` spielt
    den Weg nach dem Zeichnen ab; ausserhalb des Bildschirms erst beim Sichtbarwerden. Eine höfliche
    Live-Region nennt nach dem Wechsel Rat, Session und den sichtbaren Satz.
  - Muster antippen: auf der Rat-Seite verblassen übrige Abstimmungen, passende leuchten in Zeitfolge
    auf (`lib/highlight.ts`); in der Legislatur-Karte rutscht der Anteil an die Grundlinie; in der
    Nähe-Leiter wird die gewählte Fraktion in allen Zeilen markiert.
  - Herkunft: ein angetipptes Abstimmungskästchen wächst beim Wechsel zur Karte «So stimmte der Rat»
    (`data-vt-target`). Der Zeitraum-Wähler wechselt die Seite ohne Gleiten; die Zeitleiste steht nur
    noch auf der Seite Daten, ohne Bewegung.
  - Marke «neu» (`lib/seenVotes.ts`): Abstimmungen seit dem letzten Besuch je Rat und Session, statisch,
    im Browser gespeichert, nie beim ersten Besuch, in Einbettungen oder automatisiert.
- Ausnahme Hero: Der Hero der Startseite (`viz/PatternHemicycle.tsx`, `.phemi*`) behält seine eigene
  Bewegung und Dauern und nutzt keine Tokens. Ebenso unverändert: Intro, Häppchen, Halbrund der
  Abstimmung, Mehrheitsrechner und Stories.

## Teilen und Einbetten

Entwurf «Teilen und Einbetten» (M2.2, 21.12.2026).

- «Teilen» ist überall derselbe kleine Knopf und öffnet immer das Politmap-Menü (`layout/ShareMenu.tsx`), nie den
  Teilen-Dialog des Geräts (kein `navigator.share`). Bei sechs Abschnitten mit allen drei Zeilen:
  Startseite «Welche Seite …» (`#seiten`), Session «Die Session in drei Aussagen» (`#stats`) und «Was das Parlament
  beschlossen hat» (`#finals`), Ratsseite der Session und Legislatur beider Räte «Muster» (`#patterns`),
  Abstimmung «Wer mit wem?» (`#wer-mit-wem`). Alle anderen Abschnitte (auch Startseite «Entschieden», Legislatur
  «Lagerübergreifend pro Session» und «Nach Themenfeld», Story-Karten) zeigen dasselbe Menü mit nur «Link kopieren».
  Frühere Anker der Session (`#sx-stats-h`, `#sx-finals-h`) bleiben als ids der Titel.
- Ab 641 px Popover rechts unter dem Knopf (400 px), über dem Knopf, wenn unten der Platz fehlt; fehlt links der
  Platz, linksbündig mit dem Knopf; waagrecht bleibt es immer ganz im Fenster (mindestens 16 px zum Rand, bei knappem
  Fenster schmaler), eine neue Fensterbreite schliesst es; bis 640 px Blatt
  von unten mit Abdunklung (modal, Tab bleibt darin, die Seite dahinter scrollt nicht). Drei Zeilen: «Link kopieren» (Unterzeile die Adresse ohne Schema, danach «Link kopiert»; auch am Handy
  in die Zwischenablage), «Satz kopieren», «Einbetten». Fokus ins Menü und beim Schliessen auf den Knopf; Esc, Klick
  daneben, Seitenwechsel und Zurück schliessen; «Kopiert» bzw. «Kopieren nicht möglich» über eine eigene Live-Region im Menü (auch im Clip-Feed hörbar). Ziele mindestens 44 px (Umschalter
  40 px, auf Touch 44 px).
- Im Clip-Feed der Stories nur als Zeichen (`iconOnly`, mit `aria-label` und `title`), Adresse des Clips auf der
  Seite seiner Folge. Das Popover liegt als eigene Schicht im Feed (fest zum Fenster), das Blatt über dem Feed.
  Solange das Menü offen ist, ruht der laufende Clip; Esc schliesst zuerst das Menü, Tasten und Klicks im Menü
  wechseln den Clip nicht und schliessen den Feed nicht.
- Satz kopieren (`lib/shareSentence.ts`): je Abschnitt ein Satz aus denselben Zahlen wie der Abschnitt, Vorlagen
  in den Katalogen, Zahlen nur als Parameter. Anteile nur, wo der Export sie liefert (unter der Mindestzahl nur
  Anzahlen), Fraktionen in der Folge des Exports, amtliche Titel unverändert. Danach «(Rat oder beide Räte,
  Zeitraum, Daten vorläufig|vollständig, Stand wie die Kapsel, immer mit Jahr)» und die Quellenzeile mit den
  Pflichtangaben der Fusszeile (eigene Auswertung, keine amtliche Publikation, Name der Quelle aus dem Export,
  Abrufzeit), Lizenz und Adresse mit Anker. Für `#seiten` gilt der Stand der Legislatur (wie `/de/leg52/`).
- Einbetten: Umschalter Hell | Dunkel | Wie das Gerät (`&theme=light|dark|auto`), Code mit `<iframe>` und fester
  Höhe je Abschnittsart (gemessen bei 360 px in der längsten Sprache, plus Reserve, `lib/embed.ts`), auf Wunsch fünf Zeilen Skript für die Höhe, das nur
  Meldungen der eigenen Website und des eigenen Rahmens annimmt. «Vorschau» öffnet die Einbettung in neuem Fenster.
- Einbettung `?embed=<Anker>` (`layout/Embed.tsx`): nur der Abschnitt, ohne Kopf, Fuss, Tab-Leiste, Häppchen und
  Teilen; darüber der Kontext («Wintersession 2026 · beide Räte»), bei der Abstimmung der amtliche Titel, darunter
  Wortmarke, Datenstand (mit Jahr), Quellenzeile der Fusszeile mit Lizenz und «Auf politmap.ch ansehen». Alle Links
  öffnen die volle Seite in neuem Fenster, für Vorleser mit «(neues Fenster)». In einem Rahmen meldet die Seite die
  Höhe des ganzen Dokuments (`politmap:height`), im Rahmen scrollt nichts. Unbekannter Anker oder Seite ohne den Abschnitt:
  kurzer Hinweis mit Link. `?embed=1` bleibt ein Merkmal ohne Änderung der Seite. Adressen mit `?embed=` tragen
  `noindex`, Canonical ohne Parameter, keine Besuchszählung.

## Responsiv

- Ziel: optimiert auf Handy, Tablet und Desktop, hell und dunkel, de, fr, it.
- Kinder von `.app-body` haben `width: 100%; min-width: 0`. Neue Grid- und Flex-Kinder mit breitem
  Inhalt brauchen `min-width: 0`.
- Feste Mindestbreiten (`minmax(380px, …)`, `min-width: 620px`) nur mit Media Query darunter.
- Bewusst seitwärts scrollbar: Liste am Handy, Tabellen in Methode und Daten (`.doc-table-wrap`).
- Breakpoints im Bestand: 1100, 1000, 960, 900, 759/720, 640, 400 (Zeitraum-Wähler), 359 px (Kopf). Touch-Anpassungen mit
  `@media (pointer: coarse)`, ohne das Bild zu ändern. Tippflächen mindestens 24 px (WCAG 2.5.8).
- Tabellen, die am Handy zu Karten werden, bekommen ausdrückliche ARIA-Rollen.

## Session-Stories

Clip-Feed (30.12.2026; Entscheide A98, A103, A104, A107). Code in `web/src/viz/stories/`, Logik in
`lib/stories.ts` und `lib/clips.ts`, Proben `scripts/stories.test.mjs` und `stories-i18n.test.mjs`.

- **Folgen**: jeder Stapel der Datei ist eine Folge: Tag, Woche (`week-<n>`, ab Regeln 0.20.0) und Session
  (`sofar`). Jede Folge hat eine Seite (`/{lang}/{session}/stories/{folge}/`), Anker `#karte-<n>` je Clip
  (A89). Ältere Dateien (ohne `rules.maxWeekDecisions`) bleiben lesbar: keine Wochen, Session aus dem alten
  Stapel, der Auftakt in der Rückfallstufe (Titel, Kalender, Bundeshaus), nie leer.
- **Feed** (`ClipFeed.tsx`): Vollbild-Dialog, die Clips einer Folge untereinander mit `scroll-snap`. Jeder
  Clip spielt einmal und bleibt auf dem Endbild stehen; nichts läuft von selbst weiter. Umschalter Tag,
  Woche, Session; fehlt eine Art, ist ihr Feld gesperrt. Alle Bedienung liegt in Leisten ausserhalb der
  Bühne: Handy (bis 640 px) Leiste oben und unten, Bühne füllt die Fläche; Tablet Bühne 9:16 in der Mitte;
  Desktop (ab 1000 px) drei Spalten mit Folgenwahl links und Liste der Clips rechts. Tasten: ↑ ↓, Bild auf
  und ab, Pos1, Ende wechseln den Clip, Leertaste wie Antippen (anhalten, weiter, nochmals), Esc schliesst
  zuerst ein Blatt, dann den Dialog; «Zurück» im Browser schliesst ihn ebenfalls. Niemand muss wischen:
  «Vorheriger Clip» und «Nächster Clip» gibt es auf jeder Breite. Eine Ansage je Clipwechsel.
  Ein Sprung (Pos1, Ende, Klick in «Alle Clips») hat ein Ziel: Clips, über die der Feed dabei nur scrollt,
  spielen nicht und gelten nicht als gesehen; erst am Ziel oder nach einer eigenen Geste gilt wieder, was
  sichtbar ist. Unter 360 px trägt die Folgenwahl oben nur Tag, Woche oder «Session» (ohne das Wort davor);
  die Felder des Umschalters sind 40 px hoch, bei Berührung 44 px.
  Niedrige Fläche am Handy (Browserleisten, kleines Gerät, Zoom): Unter 9:14 rücken Abstände und Halbrund
  zusammen; reicht auch das nicht, wächst die Bühne mit ihrem Inhalt über die Fläche hinaus, der Feed
  scrollt durch sie, die Pfeile und Pfeiltasten blättern zuerst in ihr, und ein runder Pfeil unten in der
  Mitte (`.cf-more`) zeigt, dass es in diesem Clip weitergeht. Abgeschnitten wird nie. Listen bleiben so
  hoch wie die Fläche und scrollen in sich.
- **Bühne** (`Clip.tsx`, `article.clip`): nur Inhalt, in u (1 % der Breite), hell und dunkel gleich.
  Fraktionsfarben nur auf Weiss, immer mit Kürzel. Ergebnis immer als Zeichen im Kreis (Haken, Kreuz, «=»,
  «≠», Uhr) plus Wort, nie nur Farbe und nie «Ja» oder «Nein» als Ergebnis. Bedeutungstexte und der KI-Satz
  (A74) stehen nie auf der Bühne, sondern in der Leiste bzw. unter dem Clip.
- **Clip-Typen**: Auftakt (Tag Rot mit Datum, zwei Halbrunden und den Hauptentscheiden; Woche Cornflower
  mit Wochenstreifen; Session Weiss mit Kalender, die Wochen ausgeschrieben, wo die Zeile Platz hat); Entscheid
  in vier Schritten (Ergebnis, Halbrund mit Ja : Nein, «Auf der Seite der Mehrheit» als Chips in
  `displayOrder`, «Wie es weitergeht» bzw. «Stand ‹Tag›» mit einem kleinen Halbrund je Rat); «Der ganze Tag»
  (der Block steht in der Mitte der freien Fläche, ein einzelner Rat grösser); «Endgültig beschlossen?» (drei
  Kacheln ohne Grün und Orange; in Woche und Session, am Tag nur, wenn er Schlussabstimmungen hat); «Ebenfalls
  entschieden» (alle übrigen Entscheide, gruppiert nach angenommen, abgelehnt, noch offen); «Häufigste
  Mehrheit» (nur Session, nur als Einordnung, mit einem Satz, welche Abstimmungen gezählt sind); Schluss mit
  vier Wegen auf die Website (A107).
- **Ergebnis eines Entscheids** (Entscheid-Clip, Auftakt, Listenzeile; `decisionShown`, `itemState`): immer
  der Endzustand der Folge, in dieser Reihenfolge: 1. `finals.result` des Stapels, wenn der Entwurf in
  «Endgültig beschlossen?» derselben Folge steht («Endgültig angenommen», «Endgültig abgelehnt», «Noch
  offen»); 2. in Woche und Session `status.class`; 3. sonst `class`. Zeigt die Bühne darunter eine andere
  Abstimmung als die, aus der das grosse Wort stammt, steht über dem Halbrund «Abstimmung im ‹Rat› · ‹Tag›».
  Am Tag der Schlussabstimmung tragen die Clips beider Räte dasselbe grosse Wort; welcher Rat gezeigt ist,
  sagt diese Zeile, und unter «Stand ‹Tag›» steht je Rat «hat angenommen» (Haken) oder «hat abgelehnt»
  (Kreuz), ohne Satz zu einem nächsten Schritt. Im Auftakt steht ein solcher Entwurf nur einmal. Hiess Ja
  Ablehnung (`yesMeans` `reject`), steht «Ja hiess hier: ablehnen» bei den Zahlen, nie «angenommen» neben
  der Ja-Zahl. Stimmen ausserhalb der Fraktionen: «Sitze: nur Stimmen der Fraktionen (‹Ja› : ‹Nein›)» unter
  dem Halbrund, zusammen mit der Legende eingeblendet. Nach Abstimmung ohne amtlichen Beschluss:
  gestrichelte Kapsel bzw. Stern mit Fussnote, nie «beschlossen».
- **Entscheid ohne Abstimmungsobjekt** (`vote` fehlt, etwa Einigung nach mehreren Abstimmungen): kein Halbrund
  und kein Ja : Nein. Oben Ergebnis, Kurzname und Vorlage; darunter Rat und Tag, ein Kästchen je Abstimmung
  und die Zeile «‹n› Abstimmungen an diesem Tag zu diesem Geschäft», der Satz zum Stand in der Mitte und beide Räte mit Zustand und Wort untereinander.
- **Initiativen**: Parlamentarische und Standesinitiativen heissen amtlich «Folge gegeben» / «Keine Folge»,
  aber nur, wenn die Initiative selbst entschieden wird (Entwurf 0 oder kein Entwurf). Entwürfe ab 1 sind
  Erlasse und tragen die gewöhnlichen Wörter. Bundesbeschluss zu einer Volksinitiative
  (`initiativeDecree`): Das Parlament beschliesst eine Abstimmungsempfehlung, nicht die Initiative. Neben
  ihrem Namen steht darum nie «Angenommen» oder «Endgültig angenommen», sondern «Empfehlung beschlossen»,
  «Empfehlung abgelehnt» (mit Schlussentscheid «Empfehlung endgültig …»); andere Stände tragen ihr
  gewöhnliches Wort, in Listen mit «Empfehlung:» davor. Statt «Vorlage: …» steht immer «Empfehlung des
  Parlaments zur Volksinitiative», im Entscheid-Clip dazu der Satz, dass das Parlament nicht über die
  Initiative selbst entscheidet. Wie die Empfehlung lautet (Ja oder Nein), sagt die Bühne nicht. Bei den
  Räten steht «hat entschieden». In Listen bleibt die Zeile in ihrer Gruppe. Fehlt das Feld (Format bis
  0.19.0), gilt der gewöhnliche Wortlaut.
- **Bewegungsregel**: Das Endbild ist der Normalzustand im HTML (Vorrendern, ohne JavaScript, Poster, Seite
  der Folge). Bewegung gibt es nur unter `.is-playing` und nur als CSS-Animation: `opacity` und `transform`
  für alle Phasen und die Uhr der Bühne, dazu `mask-image` in einem Schritt (der Verlauf am Rand einer
  laufenden Liste) und in der Leiste `stroke-dashoffset` am Ring des Abspielknopfs. Beginn und Fenster jeder
  Phase rechnet `clipPlan` als CSS-Variablen aus (keine Zeitgeber für den Ablauf, das Ende meldet die Uhr der
  Bühne). Zahlen springen, sie zählen nie hoch. Aller Text steht auch während
  des Laufs im Baum. «Bewegung reduzieren» und automatisierte Browser zeigen sofort das Endbild, ohne
  Abspielknopf. Ist eine Folge länger als ihre Obergrenze (Tag, Woche, Session), kürzt `clipPlan` zuerst
  die Standzeit, rafft dann die Beginnzeiten und kürzt zuletzt das Fenster der Listen; es fällt nie ein Clip weg.
- **Listen**: Im Feed laufen die Zeilen durch, das Endbild ist die ganze Liste von oben und scrollbar
  (benannte Gruppe mit `tabindex="0"`); auf der Seite der Folge wächst die Bühne mit der Liste. Jede Zeile
  ist ein Link zum Geschäft, mindestens 44 px hoch, mit der Geschäftsnummer im Namen (WCAG 2.4.4). Der Lauf
  misst seinen Weg an der Liste selbst (`--run-to`): Während des ganzen Fensters sind Zeilen zu sehen, auch
  wenn die Liste länger ist als die Zeilen, die der Plan einzeln einblendet. Am Handy ist eine Liste, die
  nicht in die Fläche passt, ein eigener Kasten mit Rand; darunter bleibt eine Zone von mindestens 16 u mit
  dem Hinweis «Nächster Clip: über oder unter der Liste wischen» (Kopf und Zone gehören dem Feed, der Kasten
  der Liste), dazu die Pfeile der Leiste. Unter «Ebenfalls entschieden» steht, was aufgeführt ist: alle
  Entscheide zu Geschäften, über die an diesem Tag bzw. in diesem Zeitraum abgestimmt wurde.
- **Fuss der Bühne**: «Quelle: Parlamentsdienste · Daten vom ‹Tag›» (nur in Clips; der Punkt bleibt beim
  Wort davor, die Zeile bricht nie mit ihm an), mindestens 10.5 px.
- **Einstieg** (`StoriesEntry.tsx`, Startseite und Session-Seite): drei Poster 9:16 (letzter Tag, Woche,
  Session; ausserhalb der Session umgekehrt als «Rückblick»), je das Endbild des Auftakts und ein echter
  Link auf die Seite der Folge; die Unterzeile nennt nur die Arten, die es als Folge gibt; dazu die Tafel «Alle Tage und Wochen» (am Handy aufklappbar).
- **Seite der Folge** (`StoriesPage.tsx`): alle Clips als Endbilder untereinander, darunter je Clip Teilen
  und bei Entscheiden der KI-Satz mit Kennzeichnung. Seitentitel höchstens 60 Zeichen: Folge und Session
  zuerst («Clips: ‹Folge› · ‹Session›», die Session-Folge nur «Clips: ‹Session›»), die Marke am Ende nur,
  wenn sie Platz hat. `?aufnahme=1` zeigt nur die Bühnen (9:16, angehalten
  bei 0, `&clip=<n>` für einen Clip; ohne Index und ohne Zählung), für spätere Aufnahmen als Video.
- Kurzname (nur Anzeige, `shortName`): 1. Klammer am Titelende (danach nur Anführungszeichen), Inhalt
  höchstens 30 Zeichen und der Titel ohne das Wort «Änderung» (fr «modification», it «modifica»):
  «Bilaterale III». 2. Text vor dem ersten «. », 4 bis 40 Zeichen (keine Abkürzung wie «Art.»):
  «Bankengesetz». 3. Nur bei Vorlagen (Geschäft des Bundesrats oder des Parlaments, nie bei Vorstössen) und Titel über 40 Zeichen: Text vor dem ersten « sowie » oder « mit » (fr « ainsi que »,
  « avec »; it « nonché », « con ») ausserhalb von Klammern und «», wenn er mindestens 12 Zeichen hat:
  «Voranschlag 2027». 4. Sonst der ganze Titel, höchstens zwei Zeilen. Der volle amtliche Titel steht mit der
  Geschäftsnummer als `title` am Kurznamen und auf der Seite des Geschäfts. Je Sprache auf den Titel dieser Sprache.

## Learning Nuggets (Häppchen)

- Kurze Erklärungen zu Grundfragen des Parlaments neben der Grafik, die die Frage aufwirft (A45).
  Nicht für die Rechnung von Politmap: die bleibt in «So lesen» und in der Methode.
- Frage als Pille (`--accent-bg`, Kreis mit «?» in `--accent`, 44 px hoch), Antwort als Karte im
  Fluss darunter: Kicker «Kurz erklärt», Titel in `--serif`, Bild, höchstens drei Sätze, Fundstelle.
  Bild links, Text rechts, sobald die Karte selbst mindestens 680 px breit ist (Container Query auf
  `.nug`, nicht nach Fensterbreite), in halben Spalten bleibt sie gestapelt. Kein Overlay, kein Tooltip,
  höchstens ein Häppchen pro Abschnitt.
- Ort (21.12.2026): Ein Häppchen steht direkt unter der Grafik oder Liste, in der sein Begriff zu sehen
  ist, nie zwischen Titel und Inhalt, nie im Kopf oder Hero, nie zwei direkt untereinander (A55), und nur,
  wenn der Fall auf der Seite vorkommt. Keine Häppchen auf Abstimmungsliste, Stories und Werkstatt.
  - Startseite: «Fraktion» unter den Karten von «Welche Seite war öfter bei der Mehrheit?», vor dem Knopf.
  - Session beider Räte: «Session» unter den drei Aussagen, «Schlussabstimmung» am Ende der Beschlüsse (nur
    mit Schlussabstimmungen), «Zwei Räte» unter den Karten der Räte.
  - Ratsseite: «Fraktion» unter den Mustern, «Reise» unter «Entscheide nach Geschäft».
  - Legislatur eines Rats: «Legislatur» unter den Mustern, «Geschlossenheit» unter den Balken der
    Geschlossenheit. Legislatur beider Räte: «Legislatur» unter den Mustern.
  - Fraktionsseite: «Fraktion» unter der Übereinstimmung, «Geschlossenheit» im gleichnamigen Abschnitt.
  - Abstimmung: «Mehrheit» unter der Tabelle der Stimmen, «Reise» unter «Das Geschäft» (nur wenn das Geschäft
    im Bericht mehrere Abstimmungen hat und ein Geschäft des Bundesrats oder eine parlamentarische Initiative ist).
  - Geschäftsseite: unter «Worum es geht» genau eines, «Motion oder Postulat» bei diesen Typen (amtlicher
    `type.code`), sonst «Kommission» mit federführender Kommission; «Differenzen» beim Weg durch die Räte,
    nur mit einem Beschluss der Klasse `difference` (`hasDifference` in `lib/reise.ts`).
  - Geschäfte der Session: «Schlussabstimmung» unter den abgeschlossenen Geschäften.
- Beide Räte sind gleichwertig: Auf Seiten beider Räte zeigen «Session» und «Legislatur» die Sessionen beider
  Rats-Indexe vereint (`mergeSessions`), eine Sondersession nur eines Rats mit «nur Nationalrat» bzw.
  «nur Ständerat» im Schlüssel; «Fraktion» zeigt überall beide Halbrunde. Fehlt ein Rat in den Daten, der andere allein.
- Laden: Die Pille steht sofort und fällt erst weg, wenn die Daten sicher fehlen; Dateien nur für das Bild
  laden beim Öffnen (`viz/NuggetPlaces.tsx`).
- Bildsprache des Intros: Punkt = Sitz, Fraktionsfarben nur bei echten Daten mit Schlüsselzeile,
  Schemata neutral und als Schema beschriftet. Bewegung einmal beim Öffnen, unter 3 s, bei
  reduzierter Bewegung sofort das Endbild.
- Abläufe im Parlament als Liniennetz (Häppchen «Reise», Bilanz bei «Entscheide nach Geschäft»): zwei
  gleich starke graue Spuren für die Räte, Lila nur für die gefahrene Route, Haken und «Gesetz»;
  Kästchen = Abstimmung, gestrichelt = nicht in den Abstimmungsdaten. Bühne ohne viewBox, damit die
  Beschriftungen bei jeder Breite 12 bis 13 px bleiben.
- In derselben Bildsprache (`diffSchema`, `finalSchema`, `motionSchema`): «Differenzen» bis zu drei Beratungen
  im Zickzack, dann Pille «Einigungskonferenz» und beide Haken; «Schlussabstimmung» zwei Fälle untereinander,
  zweimal Ja lila, ein Nein mit umrandetem Kreuz, grauen Wegen und gestrichelter Pille; «Motion oder Postulat»
  zwei Haken zum Auftrag, einer zum Prüfauftrag, Namen unter den Haken brechen um (fr, it, 320 px).
- Kommissionen (Häppchen «Kommission», Geschäftsseite unter «Worum es geht»): zwei getrennte, gleich starke
  Spalten, aus jedem Halbrund setzen sich neutrale Punkte an einen eigenen Tisch mit Schloss, die
  kleinere Gruppe wird hohl, zwei Antrags-Pillen (● Mehrheit, ○ Minderheit) führen lila nur in den
  eigenen Rat zurück; Ratsgrössen aus den Daten, Kommissionsgrössen als Schema-Konstanten.
- Zeit als Streifen (Welle 3): «Session» auf der Session-Seite unter den drei Aussagen (nie in
  `.kpis`), zwölf Monate bis zum Monat, in dem die gezeigte Session endet (bei wenig Daten ab der
  frühesten, nie über die jüngste hinaus); «Legislatur» im Musterabschnitt der Legislaturseite, Achse
  vom Beginn der Legislatur bis zur nächsten Wahl (`TERM_YEARS`, BV Art. 145). Beide nur aus den
  Rats-Indexen, ohne Index kein Häppchen. Balken und Kästchen in echter Dauer (mindestens 5 px; auf der
  Legislaturachse bleiben bis zum nächsten Kästchen immer 3 px frei, das geht vor, `LEG_BOX`),
  Sondersession niedriger (Form, nicht nur Farbe), Lila nur für die gezeigte bzw. zuletzt ausgewertete
  Session mit Namen (vorläufige mit «, vorläufig» wie auf der Fraktionsseite); künftige Zeit
  gestrichelt, nie erfundene Sessionen. Abgeschlossene Legislatur (`status: final`): Achse durchgezogen
  bis zur nächsten Wahl, keine Marke, nichts gestrichelt. Der Schlüssel nennt nur Formen, die im Bild
  stehen. Monate und Zeiträume mit `Intl` in UTC, Jahre aus dem Datum.
- Bildbeschreibung (`aria-label`) wiederholt nicht, was die Notiz direkt darunter sagt (Zeitraum,
  «Schema, keine echte Abstimmung»).
- «Geschlossenheit» auf der Fraktionsseite im gleichnamigen Abschnitt: Schema einer erfundenen
  Fraktion ohne Fraktionsfarbe (`UNI_SCHEMA`), Ja gefüllt, Nein hohl wie «Mehr Ja als Nein», Wörter
  aus der Geschlossenheit darüber; unter 340 px Bildbreite Felder untereinander (Container Query).
- Beschriftungen, die an einem x hängen, mit `left: var(--p); transform: translateX(calc(-1 * var(--p)))`:
  am Rand bündig, in der Mitte zentriert, nie ausserhalb der Bühne. Lage und Zeiten als reine
  Funktionen in `lib/nuggets.ts` (`sessionStrip`, `legislatureAxis`, `uniSchema` und die Schemata oben), geprüft in
  `scripts/nuggets.test.mjs`; Keyframes statisch in `styles.css`, Werte nur als CSS-Variablen (CSP).
- Frage und Text stehen immer im HTML (Vorrendern), das Bild entsteht erst beim Öffnen. Escape
  schliesst. Texte in `web/src/content/seiten/nuggets.json` (Editor), Baustein `viz/Nugget.tsx`.

## Redaktion: Navigation

Eine Navigation für alle Ansichten des Editors (`web/src/editor/RedNav.tsx`, Stil `rn-` in
`editor.css`, 17.12.2026). Ohne Logo, damit der Kopf klein bleibt.

- Folge immer gleich: links die Bereiche «Seitentexte | KI-Texte | Status», rechts die Werkzeuge des
  Bereichs (KI-Texte: «Letzte Läufe», «Jetzt veröffentlichen», «Kürzel»), dann Konto (lokal «lokal»)
  und Hell/Dunkel als Symbol wie auf der Website (`layout/ThemeToggle.tsx`, gleiche gespeicherte
  Wahl).
- KI-Texte und Status: Glas-Pille im roten Kopf, klar, solange darunter nur Rot liegt; sobald der Hero
  darunter durchläuft, neutrales Milchglas wie die Navigation der Website (19.12.2026, `is-over`: Schrift
  `--ink`, aktueller Bereich als gefüllte Pille `--primary`). Seitentexte: dieselbe Folge oben in der
  Seitenleiste, weil links die Website selbst zu sehen ist.
- Unter 720 px (KI-Texte unter 1024 px): oben Bereiche und Hell/Dunkel, darunter rechtsbündig
  Werkzeuge und Konto. Unter 720 px ohne «Jetzt veröffentlichen» (nach dem Speichern in der Leiste)
  und ohne «lokal». Tippflächen 44 px.
- Weitere Navigation im Kopf gibt es nicht (keine Brotkrume, kein Logo-Link).
- Seitenraster für KI-Texte und Status gleich (`editor.css`, Präfix `rs-`): Inhalt 1120 px, Rand wie
  die Website (80 px bei 1280 px, am Handy 16 px), Kopf 16 px über der Pille, Hero 32 px darunter
  und 48 px bis zum Ende des roten Kopfs (Handy 24 und 32 px), dann 64 px bis zum Inhalt und
  zwischen Abschnitten (Handy 40 px). Im Hero immer Kapsel mit Bereich und Stand, Titel (48 px,
  Handy 34 px), Satz (20 px), dann die Bedienung. Kopf als `header` nur mit der Navigation, Hero als
  `section` mit dem h1.
- Vorschau der Seitentexte: Der Website-Kopf nimmt die Stufen seiner Breite um die Seitenleiste
  (380 px) verschoben (`editor.css`), damit sich die Suche nicht über das Menü schiebt.

## Redaktion: Dashboard KI-Texte

Nur im Editor (`web/src/editor/kiTexte.css`, Bedienung in [inhalte.md](inhalte.md), «Dashboard
KI-Texte»). Tokens der Website, Präfix `ki-`, hell und dunkel.

- Eine Scrollfläche: am Desktop (ab 1100 px) Liste als klebende Leiste links (300 px), rechts das
  Geschäft; darunter zwei Ansichten. Geschäftskopf klebt oben, die Köpfe der Karten darunter (ab
  720 px); die Höhen messen `--ki-bh` und `--ki-draft-h`, `scroll-padding` hält den Fokus frei
  (WCAG 2.4.11).
- Sprachen nebeneinander (de, fr, it je eine Spalte, eine Zeile pro Satz); unter 900 px untereinander
  mit Sprachmarke vor jedem Satz.
- Im Entwurf heisst unterwegs: gestrichelt (Statusfeld «Entwurf: …», Schalter, Kartenrand, Marken in
  der Liste) und immer mit Wort, nie nur Farbe. Akzentleiste links an der Karte: Cornflower für
  freigeben, Sienna für ablehnen, grau gestrichelt für aufheben. Befund mit Linie statt Fläche, wenn
  er im Entwurf übersteuert ist.
- Meldung nach jeder Aktion unten rechts über der Leiste, dunkle Fläche mit «Rückgängig»; erscheint
  mit 4 px Weg in `--motion-feedback`, ohne Bewegung bei `prefers-reduced-motion`.
- Fortschritt nach dem Speichern als Schritte: erledigt gefüllt mit Haken, laufend gestrichelt,
  fehlgeschlagen in Sienna mit Kreuz; am Handy nur der aktuelle Schritt («Schritt 2 von 4»).
- Unter 720 px: Navigation wie unter «Redaktion: Navigation», Filter als seitwärts scrollbare Zeile,
  «Ganzes Geschäft ablehnen» unter dem Titel, Leiste mit Kurzform. Tippflächen 44 px, kleine Knöpfe
  36 px (mit `pointer: coarse` 44 px).

## Redaktion: Status

Nur im Editor (`web/src/editor/status.css`, Bedienung in [inhalte.md](inhalte.md), «Seite Status»).
Nach der Tafel DSStatus (17.12.2026). Tokens der Website, Präfix `sd-`, hell und dunkel.

- Roter Verlauf nur im Kopf: Navigation (siehe «Redaktion: Navigation»), Satz zur Lage, Knöpfe,
  darunter die Glas-Leiste mit Gesamt, beiden Räten und Hosting. Danach Abschnitte abwechselnd Weiss
  und Grau 20 mit weissen Karten, Raster wie KI-Texte.
- Zustände Grün (gut), Orange (Klasse B, im Rückstand), Rot (Cardinal), Grau (ohne Wert), Cornflower
  (läuft), immer mit Wort. Punkte der Zeitleiste zusätzlich mit Form: rot gefüllt mit weissem ×,
  abgelöst oder abgebrochen als Ring, laufend als dicker Ring, geplant gestrichelt.
- Zeitleiste ab 900 px als Grafik (SVG, Breite gemessen, Achse 0 bis 24 Uhr in `--sec`, Linie
  «jetzt»), nur als Bild (`aria-hidden`, ohne Links und Fokus: die Punkte lägen zu dicht für
  WCAG 2.5.8). Bedienbar ist in jeder Breite die Liste darunter: pro Workflow eine Zeile mit
  Uhrzeit-Chips (44 px, Link auf den Lauf, Name und Zustand für Screenreader), die für sich
  seitwärts scrollen (neuste zuerst, danach geplante aufsteigend); die Seite scrollt nie seitwärts.
- Unter 720 px alles untereinander, Knöpfe volle Breite; Tippflächen 44 px in jeder Eingabeart, auch
  die Links «Lauf ansehen» und «In den Einstellungen prüfen».
- Chip «Behoben, Bestätigung offen» wie der offene Status der Website: weiss, gestrichelter Rand
  `--open-line`, Schrift `--done`.
- Rückfrage «Früheren Stand holen» als `<dialog>` mit Auswahl als Radioknöpfe, Fokus beim Öffnen
  auf der gewählten Zeile; Esc bricht ab.
- Wortlaut ohne Fachjargon, wo möglich: Schritte statt Jobs, früherer Stand statt Rollback,
  Hauptstand statt main.
