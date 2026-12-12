# Methode des Kompromiss-Monitors

Alle Schwellen, Gewichte und Zuordnungen stehen in `config/rules.yaml`; die geltende Version steht dort und in jeder Bilanz (`source.rulesVersion`). Der Code enthält keine eigenen Werte. Die Seite «Methode» der Website liest die Werte aus dem Export (`source.rules`) und nennt darum immer die Regeln, mit denen die gezeigte Bilanz gerechnet wurde.

## Daten

- Quelle: Open Data Webservice der Parlamentsdienste (ws.parl.ch), Nationalrat und Ständerat, Einzelstimmen pro Abstimmung. Jeder Rat wird getrennt ausgewertet.
- Zeitraum: Nationalrat ab der Wintersession 2015, Ständerat ab der Frühjahrssession 2022 (`config/councils.yaml`). Vorher fehlen im Ständerat bei den meisten Abstimmungen die Namenslisten, eine Auswertung wäre verzerrt.
- Ständerat: Die Schnittstelle ordnet seine Abstimmungen keiner Session zu. Die Pipeline ordnet sie über das Datum zu: Eine Abstimmung gehört zur Session, wenn sie zwischen deren erstem und letztem Tag liegt. Seit 2022 fällt jede Abstimmung in genau eine Session (geprüft 6.12.2026).
- Die gezählten Einzelstimmen müssen pro Stimmcode dem Resultat entsprechen, das die Schnittstelle selbst angibt. Es sind nie mehr Einzelstimmen als Sitze (200 bzw. 46), weniger nur bei vakanten Sitzen. Sonst bricht die Pipeline ab.
- Die Fraktion stammt aus dem Stimmdatensatz der jeweiligen Abstimmung.
- Fraktionslose zählen im Resultat, aber nie in Fraktionsauswertungen.
- Fraktionen mit weniger Mitgliedern als `group_position.min_members` (pro Rat) werden wie Fraktionslose behandelt: keine Position, nicht auf der Achse, nicht in Koalitionen, im Export nur mit Code und Mitgliederzahl. Im Ständerat betrifft das zurzeit die GLP mit einem Mitglied. So erscheinen nie die Stimmen einzelner Personen als «Fraktion».
- Einzelne Ratsmitglieder werden nicht ausgewertet, und die Website zeigt keine Namen aus den Stimmlisten. Die Rohdaten enthalten die Namen unverändert, wie die Schnittstelle sie liefert. Amtliche Texte (Gegenstand einer Abstimmung, Titel eines Antrags) werden unverändert übernommen und können Namen enthalten.
- Angezeigt wird der Zeitpunkt des letzten Abrufs der Session. Eine Bilanz gilt erst als endgültig («final»), wenn dieser Abruf nach dem letzten Sessionstag liegt (Zürcher Zeit). Sonst ist sie vorläufig, auch wenn sie später neu gerechnet wird.

## Ergebnis einer Abstimmung

Die Schnittstelle liefert kein Feld «angenommen» oder «abgelehnt». Das Ergebnis wird deshalb aus den Stimmen bestimmt:

- **Einfaches Mehr:** mehr Ja als Nein.
- **Qualifiziertes Mehr:** Ausgabenbremse und Dringlichkeit verlangen die Mehrheit aller Mitglieder des Rats, also mindestens 101 Ja im Nationalrat und 24 Ja im Ständerat (`outcome.qualified_majority_yes`). Erkannt wird es nur an Mustern im Gegenstand der Abstimmung (`outcome.qualified_patterns`): «Ausgabenbremse», «Dringlichkeitsklausel». Bedeutungstexte zählen nicht, weil sie solche Wörter auch in anderen Zusammenhängen enthalten. Jede Erkennung wird protokolliert.
- **Gleichstand** ohne Stichentscheid in den Daten: Das Ergebnis bleibt offen, und die Abstimmung wird ausgeschlossen (`filterReason: tie`).

## Position einer Fraktion

Die Position ist die Option mit den meisten Stimmen unter den anwesenden Mitgliedern: Ja, Nein oder Enthaltung. Sie muss mindestens den Anteil `group_position.min_share_for_side` erreichen. Sonst, oder bei Gleichstand, gilt die Fraktion als gespalten. Gespaltene und mehrheitlich enthaltende Fraktionen stehen auf keiner Seite.

Entscheid vom 6.12.2026: Die Schwelle bleibt bei 50 %. Genau die Hälfte der Anwesenden reicht also für eine Seite, ein Gleichstand der zwei stärksten Optionen nicht. Liegt die stärkste Option unter `group_position.narrow_below` (60 %), ist die Position knapp. Der Export kennzeichnet sie (`narrow`, bei lagerübergreifenden Mehrheiten zusätzlich in `crossCampBecause.narrow`). Die Kennzeichnung ändert keine Zahl. Zur Einordnung rechnet die Pipeline die Kernzahl auch mit den Schwellen aus `group_position.side_share_sensitivity` (50, 60 und 67 %), mit gleicher Achse und gleichem Zentrum (`sideShareSensitivity`).

Die Geschlossenheit wird mit dem Agreement-Index nach Hix, Noury und Roland gemessen: (max − 0,5 × (n − max)) / n.

## Filter

Fast einstimmige Abstimmungen fallen weg. Massgeblich ist der Anteil der kleineren Seite an Ja + Nein, Enthaltungen zählen nicht mit. Die Schwelle steht in `filter.min_minority_share`. Die Kernzahl wird zusätzlich für die Schwellen aus `filter.sensitivity_shares` gerechnet.

## Achse und Zentrum

- Für jedes Fraktionspaar wird berechnet, wie oft beide Fraktionen dieselbe Position hatten. Gezählt werden nur umstrittene Abstimmungen, in denen keine der beiden Fraktionen gespalten war.
- Eine klassische multidimensionale Skalierung auf der Distanz 1 − Übereinstimmung ergibt die Achse. Der Anteil der ersten Dimension wird ausgewiesen.
- Ausrichtung: Die Fraktion `axis.positive_group` (SVP) liegt positiv, also rechts.
- Das Zentrum ist die sitzgewichtete Median-Fraktion. Wie sicher sie bestimmt ist, zeigt ein Bootstrap über die Abstimmungen. Die Anteile des Bootstraps (Zentrum, Reihenfolge) stehen auf zwei Stellen gerundet im Export (`axis.bootstrap_decimals`): Je nach Rechner weichen sie in der dritten Stelle ab, obwohl die Stimmen gleich sind.
- Die Achse bestimmt nur Zentrum und Seiten. Angezeigt werden die Fraktionen immer in derselben festen Folge, in beiden Räten gleich: Grüne, SP, GLP, Mitte, FDP, SVP (`display.group_order`, im Export `displayOrder`). Die gerechnete Reihenfolge steht in `axisOrder` und erscheint nur in der Achsengrafik.

### Ausschnitte: Session, Legislatur, Sachbereich

- Der Befehl `monitor build` rechnet eine ganze Legislatur. Achse, Zentrum, Sitze und ausgeschlossene Fraktionen werden einmal aus allen Abstimmungen der Legislatur bestimmt und für jede Session und jeden Sachbereich übernommen. Im Export steht dafür `axisBasis` (z. B. `nr-leg52`).
- Grund: So ist jede Abstimmung in Session, Legislatur und Sachbereich gleich eingeordnet, und die Anzahlen der Ausschnitte ergeben zusammen die Anzahl der Legislatur. Eine Session allein hat oft zu wenige umstrittene Abstimmungen für eine stabile Achse.
- Die Sitze stammen aus der letzten Abstimmung der letzten Session der Legislatur. Über eine Session oder die ganze Legislatur gezählt, kämen Nachfolgerinnen und Nachfolger zu den Ausgeschiedenen hinzu, und wer die Fraktion wechselt, zählte doppelt. Ist ein Sitz in dieser Abstimmung vakant, fehlt er auch in den Sitzen.
- Der Befehl `monitor run` rechnet eine einzelne Session mit eigener Achse (`axisBasis` = ID der Session). Er dient dem schnellen Stand während einer laufenden Session.
- Sachbereiche sind die amtlichen Sachbereiche der Parlamentsdienste. Eine Abstimmung zählt zu jedem Sachbereich ihres Geschäfts, die Sachbereiche einer Legislatur ergeben darum zusammen mehr als die Legislatur.
- Themenfelder fassen die amtlichen Sachbereiche nach einer festen Tabelle zusammen (`config/topics.yaml`, eigene Version, im Export `topicFields.version`). Jeder Sachbereich gehört zu genau einem Themenfeld, ein Geschäft zu jedem Feld seiner Sachbereiche, ohne Hauptthema (Reihenfolge wie in der Tabelle). Die Zuordnung 0.2.0 ist bestätigt (11.12.2026); der Beirat kann sie später nachbestätigen. Zurzeit stehen pro Feld nur Anzahlen im Export (`topicFieldStats`: Geschäfte und gezählte Abstimmungen), keine eigene Kennzahl. Der Themenfilter der Website zeigt nur die Abstimmungen eines Themenfelds oder hebt sie hervor, er ändert keine Kennzahl.
- Die Mindestzahl gezählter Abstimmungen gilt für jeden Ausschnitt einzeln, auch für jedes Fraktionspaar der Übereinstimmungsmatrix (Basis `n`).
- Solange eine Legislatur läuft, kommt mit jeder Session eine weitere zur Grundlage der Achse dazu (`axisSessions`). Verschieben sich dadurch Reihenfolge oder Zentrum, kann eine Abstimmung einer früheren Session anders eingeordnet werden, und ihre Sessionszahlen ändern sich. Das geschieht nie still: `monitor build` vergleicht jede Einordnung mit dem letzten veröffentlichten Stand der Legislatur (Release `daten-<rat>-leg<n>-…` mit allen Berichten in `berichte.tar.gz`) und listet Änderungen im Log («ÄNDERUNG») und in `data/last_run.json` (Vergleichsbasis in `comparedWith`). Gibt es noch keinen Release, steht im Log «kein Vergleich möglich».
- Eine Legislatur ist erst abgeschlossen (`final`), wenn die nächste begonnen hat und jede ihrer Sessionen nach dem letzten Sessionstag abgerufen wurde.

## Lagerübergreifend

Entscheid vom 6.12.2026: Das Zentrum bildet allein keine Seite. Eine Mehrheit ist lagerübergreifend, wenn auf der Siegerseite mindestens eine Fraktion links und eine rechts des Zentrums steht.

Beispiel aus der Wintersession 2026: Die Achse ordnet SP, Grüne, GLP, Mitte, FDP, SVP von links nach rechts, das Zentrum ist die Mitte-Fraktion. Die Mehrheit «GLP, Mitte, FDP und SVP gegen SP und Grüne» ist lagerübergreifend, weil mit der GLP eine Fraktion links des Zentrums und mit FDP und SVP Fraktionen rechts davon auf der Siegerseite stehen. «Mitte, FDP und SVP gegen links» ist es nicht: Ausser dem Zentrum steht dort nur die rechte Seite.

Zur Einordnung rechnet die Pipeline Alternativen mit:
- Das Zentrum zählt zu beiden Seiten.
- Das Zentrum zählt nach links.
- Das Zentrum zählt nach rechts.
- Breites Zentrum: alle Fraktionen nahe der sitzgewichteten Achsenmitte (Anteil der Spannweite in `camps.broad_center_shares`).

Mit den Daten bis 3.12.2026 ergibt die Hauptdefinition 57 % lagerübergreifende Mehrheiten. Zählt das Zentrum nach rechts, sind es 74 %, nach links 84 %, zu beiden Seiten 100 %. Das breite Zentrum schwankt je nach Parameter zwischen 57 % und 5 %, weil wegen der grossen SVP-Fraktion zuerst die FDP und erst dann die GLP ins Zentrum rückt.

## Seite der Mehrheit

Entscheid vom 12.12.2026 (Karte «Wegweiser, Seiten mit Namen»), ab Regeln 0.13.0 (`majority_side` in `config/rules.yaml`): Pro Ausschnitt steht, wie oft sich die linke und wie oft die rechte Seite durchsetzte (`majoritySide`). Die Seiten heissen nur nach ihren Fraktionen, ohne Etiketten. Das Zentrum gehört zu keiner Seite.

- Gezählt werden die gezählten Abstimmungen des Ausschnitts, also alle mit `filtered` = false. Das ist dieselbe Menge wie `totals.counted` und wie bei den Mustern: ohne fast einstimmige Abstimmungen (`near_unanimous`) und ohne Gleichstand (`tie`). Gezählte Abstimmungen haben immer `coalitionType` `cross_camp` oder `one_camp`.
- Seiten aus `groups[].side` des Berichts, also aus der Achse der `axisBasis` (bei `monitor build` die Legislatur, wie bei «lagerübergreifend»): linke Seite = Fraktionen mit `side` = `left`, rechte Seite = Fraktionen mit `side` = `right`. Die Fraktion mit `side` = `center` zählt zu keiner Seite. Ausgeschlossene Fraktionen (`excludedGroups`) und Fraktionslose stehen nicht in `groups` und zählen nicht, auch wenn ihr Code in einer Mehrheit stünde.
- Sitze: `groups[].seats` des Berichts. L = Summe der Sitze der linken Fraktionen, R = Summe der Sitze der rechten Fraktionen.
- Mehrheit einer Abstimmung: die Fraktionen mit `inMajority` = true (in kompakten Abstimmungen von Legislatur und Sachbereich das Feld `majority`, dieselbe Menge).
- Pro Abstimmung: l = Summe der Sitze der linken Fraktionen in der Mehrheit, r = ebenso rechts. Anteil links = l / L, Anteil rechts = r / R. Ist l / L grösser, zählt die Abstimmung für die linke Seite, ist r / R grösser, für die rechte. Sind beide Anteile gleich (`tie` = `even`), zählt sie als ausgeglichen, auch wenn keine Seite in der Mehrheit steht (zum Beispiel das Zentrum allein). Verglichen wird exakt, ohne Rundung: l × R gegen r × L.
- Export: `majoritySide` = `{counted, left: {groups, count, share}, right: {groups, count, share}, even: {count, share}}`. `counted` = `totals.counted`, `groups` = Codes der Fraktionen der Seite in der festen Fraktionsfolge (`displayOrder`), `count` = Anzahl Abstimmungen der Seite bzw. ausgeglichen; `left.count + right.count + even.count = counted`. `share` = `count / counted`, wie die übrigen Anteile im Export auf 4 Stellen kaufmännisch gerundet (ROUND_HALF_UP aus dem exakten Bruch). Unter der Mindestzahl gezählter Abstimmungen (`belowMinimum`) ist `share` überall null, die Anzahlen stehen.
- Hat eine Seite keine Fraktion oder zusammen keine Sitze (L = 0 oder R = 0), ist `majoritySide` null.
- Gilt für Session, Legislatur und Sachbereich (mit gemeinsamer Achse ergeben die Sessionen zusammen die Legislatur) und steht als Kopie in der Kopfdatei und im Rats-Index (`legislatures[].majoritySide`, nur im Eintrag mit Legislaturbericht). Exporte mit Regeln vor 0.13.0 haben das Feld nicht.

Mit den Exporten vom 11.12.2026 (Legislatur 52, gleiche Achse): Nationalrat 4047 gezählte Abstimmungen, links (Grüne, SP, GLP) 1939, rechts (FDP, SVP) 2067, ausgeglichen 41; Ständerat 1554, links (Grüne, SP) 661, rechts (FDP, SVP) 827, ausgeglichen 66.

## Keine Gewichte

Entscheid vom 6.12.2026: Jede Abstimmung zählt gleich. Die Kernzahl wird zusätzlich getrennt nach Abstimmungstyp ausgewiesen, jeweils mit Anzahl. Den Typ bestimmt der Gegenstand (`vote_types`): Schlussabstimmung, Gesamtabstimmung, Eintreten oder Rückweisung, Ordnungsantrag, alles andere gilt als Detail.

Zur Einordnung steht die Kernzahl auch mit jedem Geschäft gleich gewichtet im Export (`perBusinessEqual`): zuerst der Anteil pro Geschäft, dann der Durchschnitt. Entscheid vom 6.12.2026: Der Anteil erscheint erst ab 30 Geschäften mit gezählten Abstimmungen (`filter.min_businesses`), sonst nur die Anzahl. Das gilt für jeden Ausschnitt. In einer Session sind es meist weniger (Wintersession 2026 im Nationalrat: 4 Geschäfte), dort würde eine einzelne Abstimmung zu einem kleinen Geschäft die Zahl stark verschieben.

## Muster

Entscheide vom 7.12.2026 (neue Vision): Ein Muster ist die Menge der Fraktionen in der Mehrheit einer gezählten Abstimmung. Ob die übrigen Fraktionen dagegen stimmten, gespalten oder abwesend waren, spielt keine Rolle; sie sind «nicht in der Mehrheit». Muster heissen nur nach ihren Fraktionen, ohne Etiketten.

- Die häufigsten Muster bestimmt die Legislatur (`patterns.count`, zurzeit 4), damit jede Session dieselben Muster zählt. Bei gleicher Anzahl entscheidet die feste Fraktionsfolge (`display.group_order`): verglichen werden die sortierten Positionen der Fraktionen, Fraktionen ausserhalb der Folge kommen hinten.
- Pro Ausschnitt stehen im Export Anzahl und Anteil jedes Musters, die übrigen Abstimmungen (Anzahl, Zahl der Zusammensetzungen und Anzahl der häufigsten übrigen Zusammensetzung, `maxCount`) und die Abdeckung der Muster zusammen (`patterns`). Unter der Mindestzahl gezählter Abstimmungen (`filter.min_counted_votes`) nur Anzahlen.
- Ob ein Muster lagerübergreifend ist, folgt aus seiner Mehrheit und der Achse der Legislatur (`type`).
- Schlagzeile (`headline`): das häufigste Muster des Ausschnitts, dazu das zweithäufigste. Es gilt als «knapp dahinter», wenn es höchstens `patterns.close_within` (3 Prozentpunkte, Entscheid 7.12.2026) der gezählten Abstimmungen hinter dem ersten liegt, exakt aus den Anzahlen gerechnet. Bei gleicher Anzahl kommt das Muster mit dem kleineren Rang zuerst, und `tie` zeigt den Gleichstand an (auch unter der Mindestzahl). Liegen mehr als zwei Muster gleichauf, nennt `tiedWith` alle weiteren, damit die Seite keines weglässt. Ist eine übrige Zusammensetzung mindestens so häufig wie das erste Muster (`other.maxCount`), sagt die Seite nicht «am häufigsten».
  - Anteil der zwei genannten Muster (`headline.coverage`, ab Regeln 0.12.0): `count` = Anzahl gezählter Abstimmungen des Ausschnitts, deren Mehrheitsmenge das Muster `first` oder das Muster `second` ist, also `patterns.items[first].count + patterns.items[second].count`. `share` = `count / totals.counted`, wie die übrigen Anteile im Export auf 4 Stellen kaufmännisch gerundet (ROUND_HALF_UP aus dem exakten Bruch). Unter der Mindestzahl gezählter Abstimmungen (`belowMinimum`) steht wie bei `patterns.coverage` nur `count`, `share` ist null. Fehlt `second`, ist `coverage` null. Bei Gleichstand mit weiteren Mustern (`tiedWith`) zählen nur `first` und `second`, so wie die Schlagzeile sie nennt; die Muster in `tiedWith` kommen nicht dazu. Gilt für Session, Legislatur und Sachbereich und steht als Kopie in der Kopfdatei, im Rats-Index (`legislatures[].headline`) und im Export beider Räte. Der Anteil wird mit der Toleranz der übrigen Anteile verglichen (`config/checks.yaml`).
- Zur Kontrolle stehen Anteile mit jedem Geschäft gleich gewichtet daneben (`patterns.perBusinessEqual`), wie bei der Kernzahl erst ab 30 Geschäften.
- `topBusiness` nennt das Geschäft mit den meisten gezählten Abstimmungen, bei Gleichstand die kleinste ID.

## Massstab

Entscheide vom 7.12.2026: Neben jeder Kernzahl (lagerübergreifend, jedes Muster, Abdeckung) steht das Band abgeschlossener Sessionen (`scale`): kleinster, grösster und mittlerer Wert (Median, bei gerader Zahl das Mittel der beiden mittleren).

- Ins Band kommen Sessionen derselben Legislatur, die abgeschlossen sind (Rohdaten nach dem letzten Sessionstag abgerufen), mindestens die Mindestzahl gezählter Abstimmungen haben und vor der betrachteten Session endeten (`scale.only_earlier`). Sondersessionen zählen mit (`scale.session_types` leer). So bleibt der Vergleich einer alten Session gleich, wenn spätere dazukommen.
- Es braucht mindestens `scale.min_sessions` (3) solche Sessionen, sonst gilt die Vorlegislatur, sonst gibt es kein Band. In der 52. Legislatur haben die ersten drei Sessionen darum kein Band, solange die Daten der 51. Legislatur nicht gerechnet sind.
- Wert und Band werden auf `scale.digits` Stellen gerundet (ganze Prozent, kaufmännisch aus dem exakten Bruch), genau wie die Seite sie zeigt. Darauf beruht die Einordnung: «im Rahmen», wenn der Wert zwischen kleinstem und grösstem liegt (Grenzen eingeschlossen), sonst «höher» oder «tiefer als in jeder früheren abgeschlossenen Session dieser Legislatur» (beim Band der Vorlegislatur: «… jeder abgeschlossenen Session der Vorlegislatur»). Bei der laufenden Session gilt sie als vorläufig («bisher»).
- Unter der Mindestzahl gezählter Abstimmungen gibt es kein Band.
- Der Legislaturexport zeigt die Spannweite aller abgeschlossenen Sessionen ohne Einordnung und den Verlauf pro Session (`perSession`).
- Ändern sich die Muster oder ihre Reihenfolge gegenüber dem letzten veröffentlichten Stand, steht das im Änderungsbericht des Laufs (`aenderungen.json`).

## Beide Räte zusammen

Entscheide vom 11.12.2026 (neue Seitenstruktur). Jeder Rat wird weiterhin getrennt ausgewertet. Für die Seite einer Session, die Seite einer Legislatur und die Seite eines Geschäfts fasst `monitor combine --export <ordner>` die geprüften Sessions- und Legislaturberichte beider Räte zusammen. Es entsteht keine neue Kennzahl und keine neue Schwelle: Die Dateien zählen, paaren und übernehmen nur, was in den Berichten steht, und rechnen nichts aus Rohdaten. Ein Rat ohne Bericht zu einer Session fehlt in der Datei, er zählt nicht als null.

**Grundlage und Ablauf:**

- Gelesen werden nur die Dateien `<rat>-<sessionId>.json` im Ordner (`<rat>` aus `config/councils.yaml`, klein: `nr`, `sr`; `<sessionId>` nur Ziffern) mit `kind` = `session` (fehlt `kind`, gilt `session`), und für `legislature-<n>.json` die Legislaturberichte `<rat>-leg<n>.json` (`<n>` nur Ziffern) mit `kind` = `legislature`. Kopfdateien (`.head.json`), Sachbereiche (`<rat>-leg<n>-t….json`) und Indexe nicht. Legislaturberichte zählen nie in `session-<id>.json`, `businesses/` oder `search-<lang>.json`.
- Abbruch ohne neue Dateien (Exit ≠ 0), wenn ein Bericht doppelt vorkommt (zwei Dateien mit derselben `id`), der Dateiname nicht zu `id` und `council` passt, oder die Berichte einer Session bei `title`, `legislature`, `sessionType` oder `topicFields.version` voneinander abweichen (Vergleich des ganzen Werts, beim Titel alle Sprachen). Ebenso, wenn bei einem Legislaturbericht `id` nicht dem Dateinamen ohne `.json`, `council` (klein) nicht `<rat>` oder `legislature` nicht `<n>` entspricht, oder die Legislaturberichte einer Legislatur bei `title` oder `topicFields.version` voneinander abweichen.
- Zuerst wird alles gerechnet, dann werden alte abgeleitete Dateien entfernt (`session-<Ziffern>.json`, `legislature-<Ziffern>.json`, `search-<zwei Kleinbuchstaben>.json`, genau diese Muster, und der ganze Unterordner `businesses/`, auch Dateien früherer Formate wie `businesses/<businessId>.json` und `businesses/index.json`) und die neuen geschrieben. JSON wie die Berichte: UTF-8, Einrückung ein Leerzeichen, Umlaute unverändert, ohne Zeilenumbruch am Ende; nur der Suchindex ohne Einrückung (siehe unten). Gleiche Eingabe gibt Byte für Byte dieselbe Ausgabe.
- Vollständigkeit: Jedes Geschäft mit Abstimmung und `topBusiness` haben einen Eintrag in `businesses` ihres Berichts (Sessions- und Legislaturberichte), jede Geschäftsnummer ist gesetzt, und jedes Themenfeld eines Geschäfts steht in `topicFields.fields`. Sonst bricht `monitor combine` ab, ohne Ersatzwerte.
- Begriffe: «Geschäft mit Abstimmung» heisst mindestens eine Abstimmung im Bericht mit diesem `businessId`, gefiltert oder nicht. Abstimmungen mit `businessId` = null zählen nirgends, auch nicht bei den Schlussabstimmungen. «Gezählt» heisst `filtered` = false. Rat in den Dateien klein (`nr`, `sr`), Reihenfolge immer NR vor SR.
- Abstimmungen eines Rats stehen nach `start` geordnet, bei gleichem Beginn nach `id` als Zahl. Die IDs sind nur innerhalb eines Rats eindeutig.
- Jüngster Bericht (für Angaben zum Geschäft): grösstes `source.downloadedAt` als Zeitpunkt verglichen (nicht als Text), bei Gleichstand NR vor SR, dann die höhere Session-ID. Kandidaten sind nur Berichte mit Abstimmungen zum Geschäft (in der Session-Datei nur die Berichte dieser Session).
- Themenfelder eines Geschäfts in einem Bericht: `businesses[<id>].topicFields`. Reihenfolge und Bezeichnungen der Felder: `topicFields.fields` der Berichte (= `config/topics.yaml` der Version `topicFields.version`).

**Session beider Räte (`session-<id>.json`)**, eine Datei pro Session mit mindestens einem Bericht:

- Kopf: `id` = `session-<sessionId>`, `kind` = `sessionBoth`, `sessionId`, `title`, `legislature`, `sessionType` (in allen Berichten gleich), `start` = frühestes `start`, `end` = spätestes `end` der Berichte. `status` = `final` nur, wenn alle Berichte der Session `final` sind, sonst `provisional`. `reports` (Rat → Bericht-ID), `source` pro Rat (`name`, `downloadedAt`, `rulesVersion` aus `source` des Berichts), `topicFieldsVersion` (`topicFields.version` der Berichte, null ohne).
- `councils.<rat>`: `report`, `status`, `start`, `end`, `totals` (Kopie), `businesses` = Anzahl Geschäfte mit Abstimmung im Bericht, `groups` (pro Fraktion des Berichts `code`, `abbr`, `name`, `seats`, Reihenfolge wie im Bericht), `displayOrder`, `minVotes`, `belowMinimum`, `headline` (Kopien), `patterns` = Muster des Berichts ohne Band: `items` mit `index`, `majority`, `others`, `type`, `count`, `share`; `coverage` mit `count`, `share`; `other` mit `count`, `combinations`, `maxCount`. `topBusiness` = Kopie aus dem Bericht plus `number` und `title` aus `businesses` desselben Berichts (null, wenn der Bericht keines nennt).
- `businesses.total` zählt jedes Geschäft einmal, auch wenn beide Räte darüber abgestimmt haben. `businesses.both` zählt die Geschäfte mit Abstimmung in beiden Räten (0, wenn nur ein Bericht da ist).
- Angaben zu einem Geschäft in der Session-Datei (`number`, `title`, `type` in `finals`) stammen aus dem jüngsten Bericht der Session mit Abstimmungen zum Geschäft. Eine Liste aller Geschäfte der Session gibt es nicht (bis 11.12.2026 `businessList`); die Geschäfte stehen mit ihrer ID in `topicFields.items` und mit Titel in `finals`.
- Themenfelder (`topicFields`, Reihenfolge wie in den Berichten): Die Themenfelder eines Geschäfts sind die Vereinigung der Felder aus allen Berichten der Session, in denen es eine Abstimmung hat. Pro Feld: `id`, `label`, `businesses` = Anzahl Geschäfte mit diesem Feld in der Vereinigung (jedes Geschäft einmal, auch bei beiden Räten), `nr` und `sr` = Anzahl Geschäfte mit Abstimmung im Bericht des Rats, deren Eintrag in diesem Bericht das Feld führt (gleicht `topicFieldStats.businesses` des Berichts; Rat ohne Bericht fehlt), `items` = `businessId` dieser Geschäfte aufsteigend, keine Rangfolge im Export. Weil ein Geschäft zu mehreren Feldern gehören kann, ergeben die Felder zusammen mehr als `businesses.total`; die Website sagt das (Entscheid 8). `withoutField` zählt die Geschäfte, deren Vereinigung leer ist.
- Schlussabstimmungen (`finals`): Abstimmungen mit `voteType` = `final` und `businessId` ≠ null, über beide Räte gepaart nach (`businessId`, `draft.number`). Fehlt `draft` oder `draft.number`, ist die Erlassnummer null, und alle solchen Abstimmungen eines Geschäfts bilden zusammen ein eigenes Paar. Pro Paar: `businessId`, `number`, `title`, `type` (siehe oben), `topicFields` = die `id` der Felder in der Vereinigung des Geschäfts, in Feldreihenfolge; `draft` = `{number, title}` aus der letzten Abstimmung des ersten Rats mit Abstimmungen im Paar (NR vor SR), null ohne `draft`; `votes.<rat>` = alle Schlussabstimmungen des Paars in diesem Rat, geordnet wie oben, je mit `id`, `start`, `result` (`yes`, `no`, `abstain`, `outcome`), `groups` (`group`, `position` in der Reihenfolge der Abstimmung) und `opposed`. Ein Rat ohne Schlussabstimmung im Paar fehlt in `votes`.
- `opposed` einer Abstimmung: wahr, wenn mindestens eine Fraktion in `groups` die Position gegen das Ergebnis hatte, also `no` bei `outcome` = `accepted` oder `yes` bei `outcome` = `rejected`. Gespaltene (`split`) und enthaltende (`abstain`) Fraktionen zählen nicht als dagegen; bei jedem anderen Ergebnis (z. B. `undetermined`) ist sie nie wahr. Massgeblich ist pro Rat die letzte Schlussabstimmung des Paars: Das Paar ist «mit Gegenstimmen» (`opposed` des Paars), wenn die massgebliche Abstimmung mindestens eines Rats `opposed` ist.
- Reihenfolge von `finals`: Geschäftsnummer (`number`), dann `businessId`, dann Erlassnummer, beide natürlich sortiert: Die Nummer wird in Ziffernfolgen und übrige Zeichenfolgen zerlegt, Ziffernfolgen werden als Zahl verglichen und kommen vor Text an derselben Stelle, Text wird nach Zeichencode verglichen, eine kürzere Folge mit gleichem Anfang kommt zuerst. So steht «25.082» vor «25.1000» und Erlass «9» vor «10». Erlassnummer null kommt vor jeder Nummer. Wie die Website sortiert, entscheidet die Darstellung.
- `finalsSummary`: `entries` = Anzahl Paare, `opposed` = Anzahl Paare mit Gegenstimmen, `nr` und `sr` = Anzahl Paare mit mindestens einer Schlussabstimmung dieses Rats (Rat ohne Bericht fehlt).

**Legislatur beider Räte (`legislature-<n>.json`)**, eine Datei pro Legislatur `<n>`, für die mindestens ein Rat einen Legislaturbericht `<rat>-leg<n>.json` hat. Ohne Legislaturbericht keine Datei, auch wenn es Sessionsberichte der Legislatur gibt. Grundlage sind die Legislaturberichte (Kopf, Räte, Geschäfte, Themenfelder) und die Session-Dateien `session-<id>.json` derselben Rechnung (Sessionen, Schlussabstimmungen). Muster und Mehrheiten bleiben pro Rat; über die Räte wird nur gezählt, nie zusammengezählt oder gemittelt.

- Kopf: `id` = `legislature-<n>`, `kind` = `legislatureBoth`, `legislature` = n (Zahl), `title` (in allen Legislaturberichten gleich), `start` = frühestes `start`, `end` = spätestes `end` der Legislaturberichte. `status` = `final` nur, wenn alle Legislaturberichte `final` sind, sonst `provisional`. `reports` (Rat → Bericht-ID, z. B. `nr-leg52`), `source` pro Rat (`name`, `downloadedAt`, `rulesVersion`), `topicFieldsVersion` (`topicFields.version` der Legislaturberichte, null ohne). Kein `sessionType`.
- `councils.<rat>`: genau wie bei der Session-Datei, aber aus dem Legislaturbericht des Rats (`businesses` = Anzahl Geschäfte mit Abstimmung im Legislaturbericht, `patterns` ohne Band, `topBusiness` mit `number` und `title` aus demselben Bericht). Rat ohne Legislaturbericht fehlt.
- `businesses.total` = Anzahl verschiedener `businessId` mit Abstimmung in mindestens einem Legislaturbericht: Ein Geschäft, über das beide Räte abgestimmt haben, zählt einmal. `businesses.both` = Anzahl Geschäfte mit Abstimmung in allen Legislaturberichten der Legislatur (0, wenn nur ein Bericht da ist). Darum ist `total` = `councils.nr.businesses` + `councils.sr.businesses` − `both`.
- Themenfelder (`topicFields`, Reihenfolge wie in den Legislaturberichten): wie bei der Session-Datei, mit den Legislaturberichten statt der Sessionsberichte. Die Felder eines Geschäfts sind die Vereinigung der Felder aus allen Legislaturberichten, in denen es eine Abstimmung hat. Pro Feld `id`, `label`, `businesses` (jedes Geschäft einmal), `nr` und `sr` (Geschäfte mit Abstimmung im Legislaturbericht des Rats, deren Eintrag dort das Feld führt; Rat ohne Bericht fehlt). Ohne `items`. `withoutField` = Geschäfte mit leerer Vereinigung.
- `sessions`: ein Eintrag pro Session-Datei `session-<id>.json` mit `legislature` = n, aufsteigend nach `sessionId`. Massgeblich ist das Feld `legislature` der Sessionsberichte, nicht die Liste `sessions` der Legislaturberichte. Pro Eintrag aus der Session-Datei: `sessionId`, `title`, `sessionType`, `start`, `end`, `status`; `councils` = die Räte in `reports` der Session-Datei (NR vor SR); `businesses` = `businesses.total`; `finals` = Kopie von `finalsSummary` (`entries`, `opposed` und `nr`, `sr` nur für Räte mit Bericht in der Session); `opposed` = Liste der `opposed` der Paare in `finals`, in deren Reihenfolge (Länge = `finals.entries`).
- `finalsSummary`: `entries` und `opposed` = Summe von `finals.entries` und `finals.opposed` über `sessions`; `nr` und `sr` = Summe von `finals.nr` bzw. `finals.sr` über `sessions` (fehlt der Rat in einer Session, zählt sie 0), nur für Räte, die in mindestens einer Session unter `councils` stehen. Ein Erlass, über den in zwei Sessionen abgestimmt wurde, zählt in jeder dieser Sessionen. Ohne Sessionen: `{entries: 0, opposed: 0}`.
- Es gibt keine Liste der Geschäfte und keine Schlussabstimmungen im Einzelnen; die stehen in den Session-Dateien und in `businesses/`.

**Geschäfte über Räte und Sessionen (`businesses/<k>.json`, Schalen)**: Die Geschäfte stehen gebündelt in genau 64 Dateien, damit die Website wenige Dateien hochlädt. Ein Geschäft liegt in der Schale k = `businessId` mod 64 (ganzzahliger Rest). Es werden immer alle Schalen k = 0 bis 63 geschrieben, auch leere. Ein Index aller Geschäfte entfällt (bis 11.12.2026 `businesses/index.json` und eine Datei pro Geschäft).

- Eine Schale: `id` = `businesses-<k>`, `kind` = `businessShard`, `shard` = k, `shards` = Anzahl Schalen (64; die Prüfung rechnet k mit diesem Wert nach), `businesses` = Objekt `"<businessId>"` → Geschäft, ein Eintrag für jedes Geschäft mit mindestens einer Abstimmung in einem Sessionsbericht des Ordners und k = `businessId` mod `shards`, Schlüssel nach `businessId` als Zahl aufsteigend. Jedes Geschäft steht in genau einer Schale.
- Ein Geschäft (Wert in `businesses`): `businessId` (Zahl) und die folgenden Felder, ohne eigenes `id` oder `kind`.
- `business` = Eintrag `businesses[<id>]` aus dem jüngsten Bericht mit Abstimmungen zum Geschäft, unverändert (Titel, Status, Texte usw.). `source` = `{name, report}`: Quelle und ID dieses Berichts.
- `topicFields`: pro Feld aus `business.topicFields` `{id, label}`, Bezeichnung aus `topicFields.fields` desselben Berichts.
- Stationen (`stations`): ein Eintrag pro Bericht mit Abstimmungen zum Geschäft: `report`, `council`, `sessionId`, `title`, `start`, `end`, `status` der Session, `downloadedAt` aus `source` des Berichts (Abruf; Quelle und Regelversion stehen im Bericht `report`), `votes` = die Abstimmungen zum Geschäft, geordnet wie oben, je mit `id`, `start`, `voteType`, `subject`, `draft` (Kopie oder null), `result` (`yes`, `no`, `abstain`, `outcome`), `filtered`, `coalitionType`, `pattern`. Nur bei `voteType` = `final` oder `overall` zusätzlich `groups` (`group`, `position` in der Reihenfolge der Abstimmung im Bericht); bei allen anderen Typen fehlt `groups`. `filterReason` und `rulesVersion` stehen nicht in den Stationen (bis 11.12.2026 ja). Die Stationen sind geordnet nach `start` und dann `id` als Zahl der ersten Abstimmung der Station, bei Gleichstand NR vor SR, dann nach Session-ID.
- `groups.<rat>`: Fraktionen (`code`, `abbr`) aus dem Bericht der letzten Station dieses Rats, geordnet nach `displayOrder` dieses Berichts; Codes ausserhalb von `displayOrder` dahinter in der Reihenfolge des Berichts. Rat ohne Station fehlt.
- `totals.<rat>`: `votes` = Abstimmungen zum Geschäft über alle Stationen des Rats, `counted` = davon gezählte. Rat ohne Station fehlt.

### Suchindex (`search-<lang>.json`)

Entscheid vom 12.12.2026 (globale Suche). Die Website sucht im Browser, ohne Server und ohne Sprachmodell, in einem Index pro Sprache. Er enthält keine Kennzahl, nur Angaben aus den Berichten und Anzahlen. Es entsteht genau eine Datei pro Sprache der Oberfläche: `search-de.json`, `search-fr.json`, `search-it.json`, auch wenn der Ordner keinen Sessionsbericht enthält (dann mit leeren Listen und Objekten).

- Grundlage: alle Sessionsberichte des Ordners wie oben (über alle Sessionen und Legislaturen im Ordner), nichts anderes.
- Format: UTF-8, ohne Einrückung und ohne Leerzeichen zwischen den Zeichen der JSON-Struktur (Trennzeichen `,` und `:`), Umlaute unverändert, ohne Zeilenumbruch am Ende. Grund: Der Index wird bei jeder Suche ganz geladen; die Einrückung machte ihn rund ein Viertel grösser. Schlüssel in der hier genannten Reihenfolge.
- Kopf: `id` = `search-<lang>`, `kind` = `search`, `lang` (`de`, `fr` oder `it`).
- `source.<rat>` = `{name, downloadedAt, rulesVersion}` aus `source` des jüngsten Berichts dieses Rats (grösstes `downloadedAt` als Zeitpunkt, bei Gleichstand die höhere Session-ID). Rat ohne Bericht fehlt. Reihenfolge NR vor SR.
- `sessions.<rat>` = Session-IDs aller Berichte des Rats, aufsteigend als Zahl. Rat ohne Bericht fehlt.
- `topicFieldsVersion` = `topicFields.version` der Berichte, null, wenn kein Bericht eine nennt. Nennen Berichte verschiedene Versionen, bricht `monitor combine` ab (wie innerhalb einer Session).
- `topicFields` = Liste `{id, label}` in der Reihenfolge von `topicFields.fields` des jüngsten Berichts über beide Räte (Regel «Jüngster Bericht» oben: `downloadedAt`, dann NR vor SR, dann höhere Session-ID); `label` = Bezeichnung in der Sprache `lang` (null, wenn sie fehlt). Leere Liste ohne Bericht.
- `columns` = `["id", "number", "title", "type", "topicFields", "votes", "last"]`: Namen der Spalten einer Zeile in `businesses`.
- `businesses` = Liste von Zeilen, eine pro Geschäft mit mindestens einer Abstimmung in einem Sessionsbericht des Ordners (dieselben Geschäfte wie in den Schalen `businesses/<k>.json`), nach `businessId` als Zahl aufsteigend. Jede Zeile ist eine Liste mit den Werten in der Reihenfolge von `columns`:
  - `id` = `businessId` (Zahl).
  - `number`, `title`, `type`, `topicFields` aus dem Eintrag `businesses[<id>]` des jüngsten Berichts mit Abstimmungen zum Geschäft (über alle Sessionen und beide Räte, Regel «Jüngster Bericht»; derselbe Eintrag wie `business` in der Schale): `number` unverändert; `title` = `title.<lang>` unverändert (ohne Kürzen oder Trimmen), null, wenn die Sprache fehlt, kein Ersatz aus einer anderen Sprache; `type` = `type.label.<lang>`, null, wenn `type` oder die Sprache fehlt; `topicFields` = Liste der Feld-`id` des Eintrags in dessen Reihenfolge (leer ohne).
  - `votes` = Objekt Bericht-ID (`<rat>-<sessionId>`) → Anzahl Abstimmungen dieses Berichts mit diesem `businessId`, gefiltert oder nicht (wie `totals.<rat>.votes` der Schale und «Geschäft mit Abstimmung»). Nur Berichte mit mindestens einer solchen Abstimmung, also nie 0. Schlüssel nach Session-ID aufsteigend, bei gleicher Session NR vor SR. Die Summe aller Werte gleicht der Summe von `totals.<rat>.votes` des Geschäfts in seiner Schale.
  - `last` = grösste Session-ID unter den Schlüsseln von `votes` (die Session-IDs der Parlamentsdienste steigen mit der Zeit).
- Nie im Index: Urheber (`author`), Behörde, Kommissionen, Zusammenfassungen, Texte, Status, URLs, Abstimmungen im Einzelnen und jede andere Angabe des Eintrags, die oben nicht genannt ist.

## Kennzahlen für die Grafiken

Freigegeben mit PR C (6.12.2026). Alle sind Anzahlen über die gezählten Abstimmungen und darum auch unter der Mindestzahl erlaubt.

- **Geschlossenheit in drei Klassen (`unity`):**
  - Ohne Abweichung: Alle anwesenden Mitglieder wählten dieselbe Option.
  - Mit Abweichungen: Die Position steht, aber einzelne Mitglieder wählten anders. Eine Enthaltung bei Position Ja oder Nein zählt als Abweichung. Eine Fraktion mit Position Enthaltung zählt als «ohne Abweichung» nur, wenn sich alle Anwesenden enthalten haben.
  - Gespalten: Die Fraktion hat keine Position.
  - Nicht anwesend: Kein Mitglied hat abgestimmt. Das kommt selten vor und wird getrennt gezählt.
- **Beispielabstimmung (`exampleVote`, Regel `example_vote`):** Das ist die jüngste Gesamt- oder Schlussabstimmung in der häufigsten Konstellation des Ausschnitts. Eine Konstellation besteht aus Mehrheit, Minderheit und Fraktionen ohne Seite und wird gleich gezählt wie in der Liste der Mehrheiten (`coalitions`). Gibt es keine solche, wird die jüngste Abstimmung jedes Typs in dieser Konstellation genommen (`fallback`). Sind zwei Konstellationen gleich häufig, gilt die mit der jüngsten Abstimmung (`tie_break`). Im Ständerat war das in der Wintersession 2026 der Fall.
- **Fraktionskombinationen (`groupCombinations`):**
  - Jede Kombination ab zwei Fraktionen hat ihre Sitze zusammen.
  - Gezählt wird, wie oft alle Fraktionen der Kombination bei der Mehrheit standen. Andere Fraktionen dürfen auch dabei sein («gemeinsam bei der Mehrheit», nicht «genau diese Mehrheit»).
