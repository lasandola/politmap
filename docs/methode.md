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
- Themenfelder fassen die amtlichen Sachbereiche nach einer festen Tabelle zusammen (`config/topics.yaml`, eigene Version, im Export `topicFields.version`). Jeder Sachbereich gehört zu genau einem Themenfeld, ein Geschäft zu jedem Feld seiner Sachbereiche, ohne Hauptthema (Reihenfolge wie in der Tabelle). Die Zuordnung ist ein erster Stand und noch zu bestätigen. Zurzeit stehen pro Feld nur Anzahlen im Export (`topicFieldStats`: Geschäfte und gezählte Abstimmungen), keine eigene Kennzahl. Der Themenfilter der Website zeigt nur die Abstimmungen eines Themenfelds oder hebt sie hervor, er ändert keine Kennzahl.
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

## Keine Gewichte

Entscheid vom 6.12.2026: Jede Abstimmung zählt gleich. Die Kernzahl wird zusätzlich getrennt nach Abstimmungstyp ausgewiesen, jeweils mit Anzahl. Den Typ bestimmt der Gegenstand (`vote_types`): Schlussabstimmung, Gesamtabstimmung, Eintreten oder Rückweisung, Ordnungsantrag, alles andere gilt als Detail.

Zur Einordnung steht die Kernzahl auch mit jedem Geschäft gleich gewichtet im Export (`perBusinessEqual`): zuerst der Anteil pro Geschäft, dann der Durchschnitt. Entscheid vom 6.12.2026: Der Anteil erscheint erst ab 30 Geschäften mit gezählten Abstimmungen (`filter.min_businesses`), sonst nur die Anzahl. Das gilt für jeden Ausschnitt. In einer Session sind es meist weniger (Wintersession 2026 im Nationalrat: 4 Geschäfte), dort würde eine einzelne Abstimmung zu einem kleinen Geschäft die Zahl stark verschieben.

## Muster

Entscheide vom 7.12.2026 (neue Vision): Ein Muster ist die Menge der Fraktionen in der Mehrheit einer gezählten Abstimmung. Ob die übrigen Fraktionen dagegen stimmten, gespalten oder abwesend waren, spielt keine Rolle; sie sind «nicht in der Mehrheit». Muster heissen nur nach ihren Fraktionen, ohne Etiketten.

- Die häufigsten Muster bestimmt die Legislatur (`patterns.count`, zurzeit 4), damit jede Session dieselben Muster zählt. Bei gleicher Anzahl entscheidet die feste Fraktionsfolge (`display.group_order`): verglichen werden die sortierten Positionen der Fraktionen, Fraktionen ausserhalb der Folge kommen hinten.
- Pro Ausschnitt stehen im Export Anzahl und Anteil jedes Musters, die übrigen Abstimmungen (Anzahl, Zahl der Zusammensetzungen und Anzahl der häufigsten übrigen Zusammensetzung, `maxCount`) und die Abdeckung der Muster zusammen (`patterns`). Unter der Mindestzahl gezählter Abstimmungen (`filter.min_counted_votes`) nur Anzahlen.
- Ob ein Muster lagerübergreifend ist, folgt aus seiner Mehrheit und der Achse der Legislatur (`type`).
- Schlagzeile (`headline`): das häufigste Muster des Ausschnitts, dazu das zweithäufigste. Es gilt als «knapp dahinter», wenn es höchstens `patterns.close_within` (3 Prozentpunkte, Entscheid 7.12.2026) der gezählten Abstimmungen hinter dem ersten liegt, exakt aus den Anzahlen gerechnet. Bei gleicher Anzahl kommt das Muster mit dem kleineren Rang zuerst, und `tie` zeigt den Gleichstand an (auch unter der Mindestzahl). Liegen mehr als zwei Muster gleichauf, nennt `tiedWith` alle weiteren, damit die Seite keines weglässt. Ist eine übrige Zusammensetzung mindestens so häufig wie das erste Muster (`other.maxCount`), sagt die Seite nicht «am häufigsten».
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
