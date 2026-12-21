// Texte der Begleitseiten Methode, Daten und Über uns. Deutsch ist die Ausgangssprache, die
// anderen Kataloge haben dieselbe Form (Typ PageMessages).
// Schwellen, Versionen und Beispielzahlen kommen immer aus dem Export (Vals, Beispiele); die
// Texte setzen sie nur ein. Inline-Auszeichnung für <Rich>: **fett**, `Regelschlüssel`,
// [Text](#anker) für einen Abschnitt, [Text](@data) für eine andere Seite, [Text](https://…).
import type { Vals } from '../../pages/doc/vals'
import { explainById, fill, localize } from '../../content'
import about from '../../content/seiten/about.json'
import data from '../../content/seiten/data.json'
import method from '../../content/seiten/method.json'
import strategy from '../../content/seiten/strategy.json'
import workshop from '../../content/seiten/workshop.json'

const methodHead = localize(method, 'de', 'method')
const dataHead = localize(data, 'de', 'data')

const pages = {
  common: {
    toc: 'Auf dieser Seite',
    more: 'Genauer',
    less: 'Weniger',
    // Hinweis für Fassungen, die noch von Muttersprachigen geprüft werden (de: keiner)
    draft: null as string | null,
    examples: 'Beispielzahlen aus',
    exampleState: (session: string, provisional: boolean, stand: string | null) => `${session}, ${provisional ? 'vorläufig' : 'abgeschlossen'}${stand ? `, ${stand}` : ''}.`,
    belowMinimum: (min: string) => `Unter ${min} gezählten Abstimmungen nur Anzahlen, keine Anteile.`,
    of: (a: number, b: number) => `${a} von ${b}`,
    yes: 'ja',
    no: 'nein',
    loading: 'Lade Beispielzahlen …',
    noData: 'Die Beispielzahlen konnten nicht geladen werden. Die Regeln oben gelten trotzdem.',
  },

  method: {
    get seo() {
      return methodHead.seo
    },
    get kicker() {
      return methodHead.kicker
    },
    get title() {
      return methodHead.title
    },
    get intro() {
      return methodHead.intro
    },
    meta: (v: Vals) => `Regeln Version ${v.rulesVersion} · Code ${v.code} · [Daten und Quelle](@data)`,
    stepsTitle: 'Schritt für Schritt',
    steps: [
      { id: 'scope', title: 'Laden.', text: 'Wir laden alle Abstimmungen eines Rats mit der Stimme jedes Ratsmitglieds.' },
      { id: 'filter', title: 'Auswählen.', text: 'Fast einstimmige Abstimmungen fallen weg. Es zählen nur umstrittene.' },
      {
        id: 'position',
        title: 'Position bestimmen.',
        text: 'Jede Fraktion steht dort, wo die Mehrheit ihrer anwesenden Mitglieder stimmte.',
      },
      {
        id: 'axis',
        title: 'Ordnen.',
        text: 'Aus dem Stimmverhalten ergibt sich eine Reihenfolge von links nach rechts. Die Fraktion mit den mittleren Sitzen ist das Zentrum.',
      },
      {
        id: 'cross-camp',
        title: 'Einordnen.',
        text: 'Eine Mehrheit ist lagerübergreifend, wenn auf der Seite der Mehrheit mindestens eine Fraktion links und eine rechts des Zentrums steht.',
      },
      {
        id: 'patterns',
        title: 'Muster zählen.',
        text: 'Wir zählen, welche Fraktionen zusammen die Mehrheit bildeten. Die häufigsten Zusammensetzungen einer Legislatur heissen Muster.',
      },
      {
        id: 'scale',
        title: 'Vergleichen.',
        text: 'Neben jeder Kennzahl steht das Band der früheren abgeschlossenen Sessionen derselben Legislatur.',
      },
    ],

    scope: {
      get title() {
        return methodHead.sections.scope.title
      },
      lead: (v: Vals) =>
        fill(methodHead.sections.scope.lead, { minMembers: v.minMembersNR === v.minMembersSR ? v.minMembersNR : `${v.minMembersNR} (Nationalrat) bzw. ${v.minMembersSR} (Ständerat)` }),
      more: {
        source:
          'Grundlage sind die Einzelstimmen jeder Abstimmung aus dem Open-Data-Webservice der Parlamentsdienste. Zu welcher Fraktion ein Ratsmitglied gehört, steht im Datensatz der jeweiligen Abstimmung.',
        small:
          'Kleinere Fraktionen behandeln wir wie Fraktionslose (`group_position.min_members`). Sonst stünden die Stimmen einzelner Personen als «Fraktion» in den Zahlen.',
        excluded: (items: string, council: string, session: string) => `In der ${session} betrifft das im ${council}: ${items}.`,
        excludedItem: (abbr: string, members: number) => `${abbr} mit ${members} ${members === 1 ? 'Mitglied' : 'Mitgliedern'}`,
        independents:
          'Fraktionslose zählen im Resultat einer Abstimmung, aber nie in einer Auswertung nach Fraktion. Grafiken zeigen sie nur als Anzahl Sitze.',
        names:
          'Die Auswertung betrachtet keine einzelnen Ratsmitglieder und zeigt keine Namen aus den Stimmlisten. Amtliche Texte, etwa der Gegenstand einer Abstimmung, auch eines Ordnungsantrags, oder der Titel eines Antrags, übernehmen wir unverändert; sie können Namen enthalten.',
        absent:
          '«Ohne Stimme» heisst: nicht teilgenommen, entschuldigt oder anwesend, ohne zu stimmen. Die Ratspräsidentin oder der Ratspräsident stimmt in der Regel nicht.',
      },
    },

    outcome: {
      get title() {
        return methodHead.sections.outcome.title
      },
      lead: (v: Vals) => fill(methodHead.sections.outcome.lead, { quorumNR: v.quorumNR, quorumSR: v.quorumSR }),
      more: [
        'Die Schnittstelle liefert kein Feld «angenommen» oder «abgelehnt», nur die Zahl der Stimmen. Das Ergebnis bestimmen wir deshalb nach diesen Regeln selbst.',
        'Das qualifizierte Mehr erkennen wir am Gegenstand der Abstimmung, etwa «Ausgabenbremse» oder «Dringlichkeitsklausel», auf Deutsch, Französisch und Italienisch (`outcome.qualified_patterns`).',
        'Ergibt die Zählung gleich viele Ja- wie Nein-Stimmen, ist das Ergebnis aus den Daten nicht eindeutig. Die Abstimmung fällt dann aus der Auswertung.',
      ],
    },

    filter: {
      get title() {
        return methodHead.sections.filter.title
      },
      lead: (v: Vals) => fill(methodHead.sections.filter.lead, { minMinority: v.minMinority, minVotes: v.minVotes }),
      live: (council: string, session: string, counted: number, votes: number) =>
        `${session} im ${council}: ${counted} von ${votes} Abstimmungen gezählt.`,
      more: {
        share: 'Massgeblich ist der Anteil der kleineren Seite an Ja plus Nein. Enthaltungen zählen nicht mit (`filter.min_minority_share`).',
        example: (a: string, aCounts: boolean, b: string, bCounts: boolean) =>
          `Beispiel: Bei 170 Ja und 15 Nein hat die kleinere Seite ${a}, die Abstimmung ${aCounts ? 'zählt' : 'fällt weg'}. Bei 150 Ja und 30 Nein sind es ${b}, sie ${bCounts ? 'zählt' : 'fällt weg'}.`,
        minimum: (v: Vals) =>
          `Die Mindestzahl von ${v.minVotes} gilt für jeden Ausschnitt einzeln: Session, Legislatur, Thema, jeden Abstimmungstyp und jede Variante der Spannweite (\`filter.min_counted_votes\`). Darunter zeigt die Website nur Anzahlen, keine Anteile.`,
      },
    },

    position: {
      get title() {
        return methodHead.sections.position.title
      },
      lead: (v: Vals) =>
        fill(methodHead.sections.position.lead, { sideShare: v.sideShareHalf ? 'die Hälfte' : v.sideShare, narrowBelow: v.narrowBelow }),
      vizLabel: 'Drei Rechenbeispiele für die Position einer Fraktion',
      options: { yes: 'Ja', no: 'Nein', abstain: 'Enthaltung' },
      counts: (yes: number, no: number) => `${yes} Ja, ${no} Nein`,
      result: {
        clear: (option: string) => option,
        narrow: (option: string, share: string) => `${option}, knapp (${share})`,
        split: 'gespalten, keine Seite',
      },
      more: {
        present: (half: boolean) =>
          `Gezählt werden alle anwesenden Mitglieder, Enthaltungen eingeschlossen (\`group_position.min_share_for_side\`).${
            half ? ' Genau die Hälfte reicht, solange keine andere Option gleich viele Stimmen hat.' : ''
          }`,
        tie: 'Haben die zwei stärksten Optionen gleich viele Stimmen, ist die Fraktion gespalten.',
        noSide: 'Gespaltene Fraktionen und Fraktionen, die sich mehrheitlich enthalten, stehen auf keiner Seite.',
        narrow: '«Knapp» ist nur eine Kennzeichnung (`group_position.narrow_below`). Sie ändert keine Zahl.',
      },
    },

    axis: {
      get title() {
        return methodHead.sections.axis.title
      },
      get lead() {
        return methodHead.sections.axis.lead
      },
      vizLabel: (council: string) => `Gerechnete Achse im ${council}, links bis rechts`,
      center: 'Zentrum',
      left: 'links',
      right: 'rechts',
      basis: (sessions: string) => `Grundlage: ${sessions}.`,
      more: {
        pairs:
          'Für jedes Fraktionspaar zählen wir, wie oft beide dieselbe Position hatten. Gezählt werden nur umstrittene Abstimmungen, in denen keine der beiden gespalten war.',
        mds: 'Eine klassische multidimensionale Skalierung auf der Distanz 1 − Übereinstimmung ergibt die Achse (`axis.method`).',
        explained: (council: string, share: string) =>
          `Die erste Dimension erklärt im ${council} ${share} der Unterschiede. Ist dieser Anteil tief, trägt eine einzige Achse nicht.`,
        direction: (v: Vals) =>
          `Die Richtung ist eine Festlegung: Die ${v.positiveGroup}-Fraktion liegt rechts (\`axis.positive_group\`). Das ist keine Wertung.`,
        bootstrap: (v: Vals) =>
          `Wie sicher Reihenfolge und Zentrum sind, prüfen wir mit ${v.bootstrap} Stichproben aus den Abstimmungen (Bootstrap).`,
        centerShare: (council: string, center: string, share: string) => `Im ${council} ist die ${center} in ${share} der Stichproben das Zentrum.`,
        swap: (a: string, b: string, share: string) => `${a} und ${b} tauschen in ${share} der Stichproben die Plätze.`,
        seats: 'Die Sitze stammen aus der letzten Session der Grundlage. Sonst zählten Nachfolgerinnen und Nachfolger zusätzlich zu den Ausgeschiedenen.',
        display: (order: string) =>
          `In allen übrigen Grafiken stehen die Fraktionen in fester Folge, in beiden Räten gleich: ${order}. Diese Folge ist eine redaktionelle Festlegung, damit man die Fraktionen in jeder Grafik am selben Ort findet (\`display.group_order\`). Sie stammt nicht aus den Daten und drückt keine Lage auf der Achse aus. Ob eine Mehrheit lagerübergreifend ist, folgt allein aus der gerechneten Achse.`,
        differs: (council: string, order: string) => `Gerechnete Reihenfolge im ${council}: ${order}.`,
      },
    },

    crossCamp: {
      get title() {
        return methodHead.sections.crossCamp.title
      },
      get lead() {
        return methodHead.sections.crossCamp.lead
      },
      scheme: { left: 'Links des Zentrums', center: 'Zentrum', right: 'Rechts des Zentrums' },
      schemeLabel: (council: string) => `Lager im ${council}`,
      examplesTitle: (council: string, session: string) => `Die häufigsten Mehrheiten im ${council}, ${session}`,
      columns: { majority: 'Mehrheit', against: 'gegen', cross: 'Lager\u00adübergreifend', votes: 'Anzahl' },
      none: 'keine',
      outside: 'Die Lage auf der Achse ergibt sich aus dem Stimmverhalten in der Grundlage, nicht aus einer Einteilung von aussen.',
      more: {
        altIntro: (council: string, session: string) => `So sähe die Kernzahl mit anderen Definitionen aus (${council}, ${session}):`,
        columns: { definition: 'Definition', cross: 'Lager\u00adübergreifend' },
        defs: {
          main: 'Zentrum bildet allein keine Seite',
          center_counts_right: 'Zentrum zählt nach rechts',
          center_counts_left: 'Zentrum zählt nach links',
          center_both_sides: 'Zentrum zählt zu beiden Seiten',
          broad: (share: string, groups: string) => `Breites Zentrum, ${share} der Spannweite (${groups})`,
        },
        why: 'Die geltende Definition behandelt beide Seiten gleich. Zählt das Zentrum zu einer Seite, hängt die Zahl davon ab, welche Seite man wählt. Zählt es zu beiden, wäre fast jede Mehrheit lagerübergreifend, weil das Zentrum fast immer bei der Mehrheit ist. Das breite Zentrum hängt stark davon ab, wie breit man es wählt.',
        broad: 'Breites Zentrum heisst: Alle Fraktionen nahe der sitzgewichteten Mitte der Achse bilden zusammen das Zentrum. Wie nahe, ist ein Anteil der ganzen Spannweite (`camps.broad_center_shares`).',
        noSide: 'Gespaltene und enthaltende Fraktionen stehen auf keiner Seite. Eine Abstimmung mit Gleichstand fällt weg.',
      },
    },

    // Muster und Massstab (neue Vision, Entscheide 7.12.2026). Werte aus den Regeln (patterns, scale).
    patterns: {
      get title() {
        return methodHead.sections.patterns.title
      },
      lead: (v: Vals) => fill(methodHead.sections.patterns.lead, { patternCount: v.patternCount ?? '' }),
      examplesTitle: (council: string, session: string) => `Muster im ${council}, ${session}`,
      columns: { majority: 'Mehrheit', others: 'Nicht in der Mehrheit', cross: 'Lager\u00adübergreifend', count: 'Anzahl', share: 'Anteil' },
      none: 'keine',
      note: (legislature: number | null, other: number, combinations: number, covered: number, counted: number) =>
        `${legislature ? `Muster der ${legislature}. Legislatur. ` : ''}Übrige: ${other === 1 ? '1 Abstimmung' : `${other} Abstimmungen`} in ${
          combinations === 1 ? '1 weiteren Zusammensetzung' : `${combinations} weiteren Zusammensetzungen`
        }. Zusammen folgen ${covered} von ${counted} gezählten Abstimmungen den Mustern.`,
      more: {
        glyph:
          'Im Zeichen eines Musters hat jede Fraktion eine eigene Spalte, in der festen Fraktionsfolge. Oben ist gefüllt, wer zur Mehrheit gehörte, unten alle übrigen. Muster heissen nur nach ihren Fraktionen, ohne Etiketten wie «bürgerlich» oder «Mitte-links».',
        rank: 'Welche Zusammensetzungen Muster sind und in welcher Reihenfolge, bestimmt die ganze Legislatur (`patterns.count`). Bei gleicher Anzahl entscheidet die feste Fraktionsfolge. Solange die Legislatur läuft, können sich die Muster mit jeder Session ändern. Das steht dann im Änderungsbericht ([Wenn sich Zahlen ändern](#revisions)).',
        type: 'Ob ein Muster lagerübergreifend ist, folgt wie bei jeder Abstimmung aus der Achse der Legislatur ([Lagerübergreifend](#cross-camp)).',
        others: (v: Vals) =>
          `Abstimmungen mit einer anderen Zusammensetzung zählen als «übrige». Die Abdeckung sagt, welcher Anteil der gezählten Abstimmungen einem der Muster folgt. Unter ${v.minVotes} gezählten Abstimmungen gibt es nur Anzahlen.`,
        headline: (v: Vals) =>
          `Die Schlagzeile der Bilanz nennt das häufigste Muster der Session mit seiner Anzahl. Das zweite steht dabei, wenn es ${v.closePoints ? `höchstens ${v.closePoints} Prozentpunkte der gezählten Abstimmungen dahinter liegt` : 'knapp dahinter liegt'} (\`patterns.close_within\`). Kommen beide gleich oft vor, nennt sie beide. War eine übrige Zusammensetzung mindestens so häufig wie das erste Muster, sagt sie nur, welches der Muster am häufigsten vorkam.`,
        business:
          'Über den Geschäften nennt die Bilanz das Geschäft mit den meisten gezählten Abstimmungen. Ein einzelnes Geschäft mit vielen Abstimmungen, etwa der Voranschlag, kann einen grossen Teil eines Musters ausmachen. Darum rechnen wir die Anteile auch mit jedem Geschäft gleich gewichtet ([Keine Gewichte](#vote-types)).',
      },
    },

    scale: {
      get title() {
        return methodHead.sections.scale.title
      },
      get lead() {
        return methodHead.sections.scale.lead
      },
      examplesTitle: (council: string, session: string) => `Massstab im ${council}, ${session}`,
      columns: { metric: 'Kennzahl', value: 'Wert', band: 'Band', position: 'Einordnung' },
      rows: { cross: 'Lagerübergreifend', coverage: 'Abdeckung der Muster' },
      range: (min: string, max: string) => `${min} bis ${max}`,
      position: { within: 'im Rahmen', above: 'höher', below: 'tiefer' },
      provisional: (position: string) => `bisher ${position}`,
      basis: (sessions: number, previous: boolean) =>
        previous
          ? `Band aus ${sessions === 1 ? '1 Session' : `${sessions} Sessionen`} der Vorlegislatur.`
          : `Band aus ${sessions === 1 ? '1 früheren abgeschlossenen Session' : `${sessions} früheren abgeschlossenen Sessionen`} dieser Legislatur.`,
      running: 'Die Session läuft noch, die Einordnung ist vorläufig.',
      none: 'Für diese Session gibt es kein Band.',
      more: {
        basis: (v: Vals) =>
          `Abgeschlossen ist eine Session, wenn ihre Daten nach dem letzten Sessionstag abgerufen wurden. Ins Band kommen nur Sessionen, die vor der betrachteten zu Ende gingen und mindestens ${v.minVotes} gezählte Abstimmungen haben (\`scale.only_earlier\`). Sondersessionen zählen mit (\`scale.session_types\`). So bleibt der Satz zu einer früheren Session gleich, wenn neue Sessionen dazukommen.`,
        minimum: (v: Vals) =>
          `Es braucht ${v.scaleMinSessions ? `mindestens ${v.scaleMinSessions} solche Sessionen` : 'eine Mindestzahl solcher Sessionen'} (\`scale.min_sessions\`). Sonst gilt das Band der Vorlegislatur, und der Satz sagt das. Gibt es auch dort zu wenige, steht weder Band noch Einordnung. Zu Beginn einer Legislatur fehlt das Band darum, solange die Vorlegislatur nicht ausgewertet ist.`,
        rounding: (v: Vals) =>
          `Wert und Band sind ${v.scaleWhole ? 'auf ganze Prozent gerundet' : 'gerundet'}, wie die Seite sie zeigt, und die Einordnung beruht auf diesen gerundeten Werten (\`scale.digits\`). Liegt der Wert genau auf dem kleinsten oder dem grössten Wert, gilt er als im Rahmen.`,
        provisional: 'Während einer Session ist die Einordnung vorläufig. Der Satz sagt dann «bisher» (`scale.position_while_provisional`).',
        below: (v: Vals) => `Unter ${v.minVotes} gezählten Abstimmungen gibt es weder Band noch Einordnung, nur Anzahlen.`,
        legislature: 'Für eine ganze Legislatur steht statt des Bands die Spannweite aller ihrer abgeschlossenen Sessionen, ohne Einordnung.',
        meaning: 'Das Band zeigt nur, was in früheren Sessionen vorkam. «Höher» oder «tiefer» heisst nicht besser oder schlechter, und das Band ist keine Prognose.',
      },
    },

    voteTypes: {
      get title() {
        return methodHead.sections.voteTypes.title
      },
      get lead() {
        return methodHead.sections.voteTypes.lead
      },
      columns: { type: 'Typ', votes: 'Gezählt', cross: 'Lager\u00adübergreifend', share: 'Anteil' },
      tooFew: 'zu wenige',
      // Namen der amtlichen Geschäftstypen zu den Abkürzungen der Regeln (business.type.abbreviation, de)
      businessTypes: { 'Mo.': 'Motion', 'Po.': 'Postulat', 'Pet.': 'Petition', 'Kt.Iv.': 'Standesinitiative' } as Record<string, string>,
      more: {
        // byType: Sätze aus vote_types_by_business_type (ab Regeln 0.17.0), sonst null
        types: (types: string, rest: string, byType: string | null = null) =>
          `Die Typen erkennen wir am Gegenstand der Abstimmung (\`vote_types\`): ${types}.${byType ? ` Passt keiner, entscheidet der Typ des Geschäfts (\`vote_types_by_business_type\`): ${byType}.` : ''} Alles andere gilt als ${rest}.`,
        byBusinessTypeItem: (type: string, businessTypes: string) => `${type} bei ${businessTypes}`,
        minimum: (v: Vals) => `Der Typ dient nur der Aufschlüsselung. Auch hier gilt die Mindestzahl von ${v.minVotes}.`,
        perBusiness: (v: Vals) =>
          `Zur Kontrolle rechnen wir die Kernzahl und die Anteile der Muster auch so, dass jedes Geschäft gleich zählt, egal wie viele Abstimmungen es hatte. Einen Anteil gibt es erst ab ${v.minBusinesses} Geschäften (\`filter.min_businesses\`); Abstimmungen ohne Geschäft zählen dabei nicht.`,
        perBusinessLive: (council: string, businesses: number, share: string | null) =>
          `Im ${council}: ${businesses} Geschäfte${share ? `, davon ${share} lagerübergreifend` : ', zu wenige für einen Anteil'}.`,
      },
    },

    topics: {
      get title() {
        return methodHead.sections.topics.title
      },
      lead: (fields: number | null) => fill(methodHead.sections.topics.lead, { fields: fields == null ? '' : String(fields) }),
      more: {
        table: (version: string | null) =>
          `Die Zuordnung steht in \`config/topics.yaml\`${version ? `, Version ${version}` : ''}. Jeder Sachbereich gehört zu genau einem Themenfeld. Ein Hauptthema bestimmen wir nicht: Alle Themenfelder eines Geschäfts gelten gleich. Die Zuordnung ist geprüft und bestätigt. Ändert sie sich, steigt die Version.`,
        counts:
          'Pro Themenfeld gibt es zurzeit nur Anzahlen: wie viele Geschäfte und gezählte Abstimmungen dazugehören, keine eigene Kernzahl. Ein einzelnes Geschäft mit vielen Abstimmungen, etwa der Voranschlag, kann ein Feld fast allein ausmachen. Weil ein Geschäft mehrere Themenfelder haben kann, kann die Summe über alle Felder grösser sein als die Gesamtzahl. Abstimmungen ohne Geschäft gehören zu keinem Feld.',
        filter: 'Der Themenfilter zeigt nur die Abstimmungen eines Themenfelds oder hebt sie hervor. Er ändert keine Kennzahl.',
      },
    },

    sensitivity: {
      get title() {
        return methodHead.sections.sensitivity.title
      },
      get lead() {
        return methodHead.sections.sensitivity.lead
      },
      vizLabel: 'Kernzahl unter anderen Schwellen und Definitionen',
      groups: {
        filter: 'Filter fast einstimmig',
        side: 'Schwelle für eine Fraktionsposition',
        center: 'Definition des Zentrums',
      },
      current: 'gilt',
      votes: (n: number) => `${n} Abst.`,
      more: {
        same: 'Achse und Zentrum bleiben bei diesen Varianten gleich (`filter.sensitivity_shares`, `group_position.side_share_sensitivity`, `camps.broad_center_shares`).',
        minimum: (v: Vals) => `Varianten mit weniger als ${v.minVotes} Abstimmungen erscheinen ohne Anteil, nur mit Anzahl.`,
      },
    },

    cohesion: {
      get title() {
        return methodHead.sections.cohesion.title
      },
      get lead() {
        return methodHead.sections.cohesion.lead
      },
      more: {
        classes:
          'Ohne Abweichung heisst: Alle anwesenden Mitglieder wählten dieselbe Option. Mit Abweichungen heisst: Die Fraktion hat eine Position, aber einzelne Mitglieder wählten anders; eine Enthaltung bei Position Ja oder Nein zählt als Abweichung. Hat die Fraktion die Position Enthaltung, gilt «ohne Abweichung» nur, wenn sich alle Anwesenden enthielten. Gespalten heisst: keine Position. Abstimmungen, in denen kein Mitglied stimmte, zählen wir getrennt.',
        index:
          'Im Abstimmungsdetail zeigen wir zusätzlich den Agreement-Index nach Hix, Noury und Roland (2005). Er reicht von 0 (Stimmen gleichmässig auf Ja, Nein und Enthaltung verteilt) bis 1 (alle stimmten gleich). Gezählt werden die anwesenden Mitglieder einer Fraktion mit Ja (J), Nein (N) und Enthaltung (E):',
        letters: { yes: 'J', no: 'N', abstain: 'E' },
        formulaLabel: 'Agreement-Index: grösste Gruppe minus die Hälfte der übrigen Stimmen, geteilt durch alle Stimmen',
        example: (top: number, total: number, rest: number, half: string, result: string) =>
          `Beispiel: 20 Ja, 4 Nein, 1 Enthaltung. Die grösste Gruppe hat ${top} von ${total} Stimmen, die übrigen ${rest} zählen zur Hälfte dagegen: (${top} − ${half}) / ${total} = ${result}.`,
      },
    },

    combinations: {
      get title() {
        return methodHead.sections.combinations.title
      },
      get lead() {
        return methodHead.sections.combinations.lead
      },
      more: {
        example: (types: string, constellation: boolean) =>
          constellation
            ? `Die Beispielabstimmung ist die jüngste ${types} in der häufigsten Konstellation: dieselbe Mehrheit, dieselbe Minderheit und dieselben Fraktionen ohne Seite (\`example_vote\`).`
            : `Die Beispielabstimmung ist die jüngste ${types} mit der häufigsten Mehrheit (\`example_vote\`).`,
        tie: 'Kommen zwei Konstellationen gleich oft vor, gilt die mit der jüngeren Abstimmung.',
        fallback: 'Gibt es keine Abstimmung dieser Typen dazu, nehmen wir die jüngste Abstimmung jedes Typs.',
        together:
          '«Gemeinsam bei der Mehrheit» heisst: Alle gewählten Fraktionen standen auf der Seite der Mehrheit. Andere Fraktionen dürfen auch dabei gewesen sein.',
        seats: 'Die Sitze stammen aus der letzten Session des Ausschnitts.',
        counts: (v: Vals) => `Beides sind Anzahlen. Sie erscheinen darum auch unter der Mindestzahl von ${v.minVotes} Abstimmungen.`,
        or: 'oder',
      },
    },

    revisions: {
      get title() {
        return methodHead.sections.revisions.title
      },
      get lead() {
        return methodHead.sections.revisions.lead
      },
      more: [
        'Jede Bilanz nennt die Sessionen, auf denen ihre Achse beruht.',
        'Wird eine Legislatur neu ausgewertet, vergleichen wir die Einordnung jeder Abstimmung mit dem letzten veröffentlichten Stand. Änderungen stehen in einer eigenen Datei (`aenderungen.json`) im Download der Legislatur und in der Notiz zur Veröffentlichung, ebenso wenn sich die Muster oder ihre Reihenfolge ändern.',
        'Eine Legislatur ist abgeschlossen, wenn die nächste begonnen hat und jede ihrer Sessionen nach dem Ende abgerufen wurde.',
        'Jede Bilanz trägt die Version der Regeln und den Stand des Codes, mit denen sie gerechnet wurde. Ändert eine Regel, steigt ihre Version.',
      ],
    },

    aiTexts: {
      get title() {
        return methodHead.sections.aiTexts.title
      },
      get lead() {
        return methodHead.sections.aiTexts.lead
      },
      more: {
        writer: (label: string, model: string) =>
          `Zurzeit schreibt ${label} die Texte (Kennung \`${model}\`), über die Schnittstelle des Schweizer Anbieters Infomaniak und immer mit denselben festen Aufträgen.`,
        writerUnknown: 'Welches Modell einen Text geschrieben hat, steht bei jedem Text.',
        sources:
          'Quellen sind der amtliche Titel, die Ausgangslage und bei Vorstössen der eingereichte Text, die Begründung und die Stellungnahme des Bundesrats. Nur diese Felder gehen an das Modell. Die Debattenberichte der SDA gehören nicht dazu, weil sie beschreiben, wie beraten und entschieden wurde. Das zeigt Politmap aus den Abstimmungen.',
        quotes: (button: string) =>
          `Jede Aussage stützt sich auf ein wörtliches Zitat aus der Quelle. Der Code prüft, dass jedes Zitat dort steht und jede Zahl in einem Zitat oder im Titel vorkommt. «${button}» blendet die Zitate ein.`,
        review: (chip: string) =>
          `Ein zweites Modell eines anderen Herstellers prüft jeden deutschen Satz gegen seine Zitate. Findet es einen Widerspruch oder eine Tatsache ohne Beleg, korrigiert das schreibende Modell den Satz einmal. Bleibt der Befund, schreibt es diesen Teil des Textes einmal neu, und das zweite Modell prüft noch einmal. Bleibt auch dann ein Befund, erscheint dieser Teil nicht, zum Beispiel die einfache Sprache; betrifft er den kurzen Einleitungssatz, erscheint gar kein Text. Französisch und Italienisch prüfen Regeln, etwa ob sie dieselben Zahlen nennen wie das Deutsche. Kein Mensch prüft die Texte vor der Veröffentlichung, darum tragen sie den Hinweis «${chip}». Hat ein Mensch eine Sprache geprüft, steht das mit Datum beim Text.`,
        style: 'Im Mittelpunkt steht die Sache: Namen nur, wo sie dafür wichtig sind. Keine Wertungen, nichts darüber, wie abgestimmt wurde. Amtliche Bezeichnungen statt Kampfbegriffe.',
        languages:
          'Die Texte gibt es auf Deutsch, Französisch und Italienisch. Geschrieben wird auf Deutsch, Französisch und Italienisch sind Übersetzungen davon, mit den amtlichen Bezeichnungen der Parlamentsdienste. Jeder KI-Text nennt Modell, Prüfstatus, Quelle und Downloaddatum.',
        // Texte von Menschen (config/texts.yaml 0.20.2): Kennzeichnung wie am Text, aus src/i18n (m.ai, m.rd)
        hand: (written: string, unreviewed: string, reviewed: string) =>
          `Schreiben Menschen einen Text selbst, steht beim Text «${written}», ohne Modell. Ist der deutsche Text von Menschen geschrieben, übersetzt ihn ein Modell ins Französische und Italienische. Dort steht «${unreviewed}», mit Modell und Datum der Übersetzung, und nach der Prüfung durch Menschen «${reviewed}».`,
      },
    },

    limits: {
      get title() {
        return methodHead.sections.limits.title
      },
      items: [
        'Politmap zählt, welche Fraktionen gemeinsam bei der Mehrheit waren. Ob ein Ergebnis ein guter Kompromiss ist, sagt die Zahl nicht.',
        'Was in Kommissionen, Fraktionen und Gesprächen vor der Abstimmung geschah, ist nicht sichtbar.',
        'Eine einzige Achse vereinfacht. Sie beschreibt das Stimmverhalten im Rat, keine Parteiprogramme.',
        'Fraktionen sind nicht Parteien. Eine Fraktion kann mehrere Parteien umfassen, etwa die Mitte-Fraktion mit der EVP.',
        'Keine Aussagen über einzelne Ratsmitglieder, keine Prognosen.',
      ],
    },

    references: {
      get title() {
        return methodHead.sections.references.title
      },
      items: (v: Vals) => [
        'Hix, Simon; Noury, Abdul; Roland, Gérard (2005): Power to the Parties: Cohesion and Competition in the European Parliament, 1979–2001. British Journal of Political Science 35 (2), 209–234.',
        `Regeln: \`config/rules.yaml\`, Version ${v.rulesVersion}. Methode im Detail: \`docs/methode.md\`. Der Code ist noch nicht öffentlich.`,
        'Woher die Daten kommen und wie sie geprüft werden: [Daten](@data).',
      ],
    },
  },

  data: {
    get seo() {
      return dataHead.seo
    },
    get kicker() {
      return dataHead.kicker
    },
    get title() {
      return dataHead.title
    },
    get intro() {
      return dataHead.intro
    },
    tiles: {
      source: 'Quelle',
      asOf: 'Abgerufen',
      evaluated: 'Ausgewertet',
      counted: 'Gezählte Abstimmungen',
      countedValue: (nr: number | null, sr: number | null) =>
        [nr != null ? `${nr} im Nationalrat` : null, sr != null ? `${sr} im Ständerat` : null].filter(Boolean).join(', '),
      // Wöchentlicher Abruf ausserhalb der Session, Wochentag aus updates.weekdays (10.12.2026)
      weekly: (weekday: string, time: string) => `Ausserhalb der Session: jeden ${weekday} um ${time} Uhr`,
    },

    source: {
      get title() {
        return dataHead.sections.source.title
      },
      get lead() {
        return dataHead.sections.source.lead
      },
      columns: { rule: 'Bedingung', how: 'So halten wir sie ein' },
      rows: [
        ['Quelle nennen', 'Im Fuss jeder Seite und in jedem Download (Datei QUELLE.txt)'],
        ['Nicht wie eine amtliche Publikation auftreten', 'Hinweis im Fuss jeder Seite, eigener Name und eigene Gestaltung'],
        ['Daten inhaltlich nicht verändern', 'Rohdaten bleiben unverändert gespeichert, jeder Abruf als eigener Stand. Auswertungen stehen getrennt davon.'],
        ['Downloaddatum deutlich zeigen', 'Zeitpunkt des Abrufs bei jeder Bilanz, im Fuss jeder Seite und in jedem Download'],
      ] as [string, string][],
      rights: 'Die Rechte an den Inhalten bleiben bei den Parlamentsdiensten. Die Bedingungen im Wortlaut: [parlament.ch, Open Data Web Services](https://www.parlament.ch/de/über-das-parlament/fakten-und-zahlen/open-data-web-services).',
    },

    coverage: {
      get title() {
        return dataHead.sections.coverage.title
      },
      get lead() {
        return dataHead.sections.coverage.lead
      },
      evaluated: (council: string, sessions: string) => `Ausgewertet im ${council}: ${sessions}.`,
      timelineHint: 'Ein Feld ist eine ordentliche Session. Gefüllt: ausgewertet, gestrichelt: noch nicht ausgewertet.',
      // srSince: Jahr der frühesten ausgewerteten Session des Ständerats (Index), null ohne Ständerat
      more: (srSince: number | null) => [
        `Die Schnittstelle ordnet Abstimmungen des Ständerats keiner Session zu. Wir ordnen sie über das Datum zu: Eine Abstimmung gehört zur Session, wenn sie zwischen deren erstem und letztem Tag liegt. ${srSince != null ? `Seit ${srSince} fällt` : 'Dabei fällt'} jede Abstimmung des Ständerats in genau eine Session.`,
        'Ist ein Sitz vakant, gibt es weniger Einzelstimmen als Sitze. Geprüft wird darum gegen das Resultat der Schnittstelle, nicht gegen die Sitzzahl.',
        'Bei manchen Abstimmungen liefert die Schnittstelle kein Geschäft mit Nummer. Sie zählen wie alle anderen, erscheinen aber ohne Link auf Curia Vista.',
      ],
    },

    pipeline: {
      get title() {
        return dataHead.sections.pipeline.title
      },
      get lead() {
        return dataHead.sections.pipeline.lead
      },
      schemeLabel: 'Ablauf von der Schnittstelle bis zur Website',
      steps: [
        { id: 'fetch', title: 'Abruf', sub: 'bei ws.parl.ch' },
        { id: 'raw', title: 'Rohdaten', sub: 'unverändert, mit Zeitpunkt' },
        { id: 'tables', title: 'Tabellen', sub: 'Fraktion, Geschäft, Abstimmung, Stimme' },
        { id: 'metrics', title: 'Kennzahlen', sub: 'nach den Regeln' },
        { id: 'check', title: 'Prüfbericht', sub: 'zweite, unabhängige Nachrechnung' },
        { id: 'site', title: 'Website', sub: 'Dateien zum Anzeigen und Herunterladen' },
      ] as { id: string; title: string; sub: string }[],
      more: {
        loaded: 'Geladen werden Sessionen, die Abstimmungen beider Räte mit Einzelstimmen, Geschäfte und ihre Sachbereiche.',
        codesIntro: 'So zählen die Stimmcodes der Schnittstelle:',
        columns: { code: 'Code', meaning: 'Bedeutung', counts: 'Zählt als' },
        codes: [
          ['+', 'Ja', 'Ja'],
          ['−', 'Nein', 'Nein'],
          ['=', 'Enthaltung', 'Enthaltung'],
          ['0', 'hat nicht teilgenommen', 'ohne Stimme'],
          ['E', 'entschuldigt', 'ohne Stimme'],
          ['X', 'anwesend, keine Stimme abgegeben (selten, Ständerat)', 'ohne Stimme'],
          ['P', 'Präsidium', 'zählt für keine Fraktion'],
        ] as [string, string, string][],
        unknown: 'Unbekannte Codes brechen den Lauf ab, statt still falsch zu zählen.',
        // Sitze laut Gesetz aus councilSeats.total der Berichte; ohne beide Räte ohne Klammer
        sums: (nr: number | null, sr: number | null) =>
          `Die Einzelstimmen jeder Abstimmung müssen pro Code dem Resultat entsprechen, das die Schnittstelle selbst angibt. Es sind nie mehr Einzelstimmen als Sitze${nr != null && sr != null ? ` (${nr} bzw. ${sr})` : ''}. Sonst bricht der Lauf ab, und nichts wird veröffentlicht.`,
        final: 'Eine Bilanz gilt erst als abgeschlossen, wenn der Abruf nach dem letzten Sessionstag lag (Schweizer Zeit). Vorher ist sie vorläufig.',
        checks:
          'Das zweite Programm teilt keinen Code mit der Auswertung. Es rechnet aus den Rohdaten die Kernzahl, die Einordnung jeder Abstimmung und die Positionen der Fraktionen neu und prüft Regeln wie «keine Anteile unter der Mindestzahl» und «jedes Zitat in einem KI-Text steht wörtlich in der Quelle». Ein Fehler hält eine automatische Veröffentlichung auf.',
      },
    },

    updates: {
      get title() {
        return dataHead.sections.updates.title
      },
      // checks: Prüfung auf neue Abstimmungen aus dem Export (updates.checks), fehlt in älteren
      lead: (
        times: string | null,
        weekday: string | null,
        weeklyTime: string | null,
        checks: { interval: number; from: string; until: string } | null = null,
      ) =>
        times && checks
          ? `Während einer Session prüfen wir von ${checks.from} bis ${checks.until} Uhr (Schweizer Zeit) alle ${checks.interval} Minuten, ob es neue Abstimmungen gibt, und laden die Daten nur dann. Dauert eine Sitzung länger, prüfen wir weiter, solange neue Abstimmungen kommen. Dazu rufen wir täglich um ${times} Uhr alles ab, am Tag nach dem Sessionsende ein letztes Mal. Ausserhalb der Sessionen einmal pro Woche${
              weekday && weeklyTime ? `, am ${weekday} um ${weeklyTime} Uhr` : ''
            }.`
          : times
          ? `Während einer Session rufen wir die Daten täglich um ${times} Uhr ab (Schweizer Zeit), am Tag nach dem Sessionsende ein letztes Mal. Ausserhalb der Sessionen einmal pro Woche${
              weekday && weeklyTime ? `, am ${weekday} um ${weeklyTime} Uhr` : ''
            }.`
          : 'Während einer Session rufen wir die Daten mehrmals täglich ab, ausserhalb der Sessionen einmal pro Woche.',
      gate: 'Automatische Aktualisierungen gehen nur online, wenn der Prüfbericht keine Fehler zeigt. Sonst bleibt der letzte geprüfte Stand. In der Quellenzeile im Fuss jeder Seite steht, wann die gezeigten Daten abgerufen wurden.',
      weekdays: ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'],
      why: 'Die Parlamentsdienste melden neue Daten nicht von sich aus. Darum fragen wir regelmässig nach, während der Sitzungen in kurzem Takt und zusätzlich zu festen Zeiten.',
    },

    downloads: {
      get title() {
        return dataHead.sections.downloads.title
      },
      get lead() {
        return dataHead.sections.downloads.lead
      },
      items: [
        'die Bilanz als JSON, genau die Datei, welche die Website liest;',
        'die Rohdaten des Abrufs als Archiv (`rohdaten.tar.gz`), unverändert, mit einer Datei QUELLE.txt (Quelle, Zeitpunkt des Abrufs, Hinweis «keine amtliche Publikation»). Weil sie unverändert sind, enthalten die Rohdaten auch die Namen der Ratsmitglieder, wie die Schnittstelle sie liefert. Politmap wertet sie nicht aus.',
      ],
      legislature:
        'Für jede Legislatur kommt ein Paket dazu: die Bilanz der Legislatur, die Rohdaten aller Sessionen, alle Berichte (Sessionen und Sachbereiche) und die Liste geänderter Einordnungen (`aenderungen.json`).',
      later: 'Für diesen Stand gibt es noch keine Downloads.',
      link: (session: string) => `Rohdaten und Bilanz, ${session}`,
      more: ['Zeichensatz UTF-8, Datum und Zeit nach ISO 8601, Zeitpunkte in UTC.', 'Aufbau der JSON-Dateien: Datenvertrag `web/src/data/types.ts`.'],
    },

    versions: {
      get title() {
        return dataHead.sections.versions.title
      },
      get lead() {
        return dataHead.sections.versions.lead
      },
      columns: { what: 'Was', file: 'Datei', state: 'Stand' },
      rows: {
        rules: 'Regeln (Schwellen, Definitionen)',
        texts: 'KI-Texte (Modelle, Prüfungen)',
        prompts: 'Aufträge an das Modell',
        schedule: 'Zeitplan der Abrufe',
        code: 'Code',
        snapshot: 'Rohdaten',
        topics: 'Themenfelder (Zuordnung der Sachbereiche)',
      },
      files: { code: 'Git-Commit', snapshot: 'Zeitpunkt des Abrufs (UTC)', prompts: '`config/prompts/`' },
      after: 'Ändert eine Regel, steigt ihre Version. Die Kennzahlen hängen nur von den Regeln, den Rohdaten und dem Code ab; KI-Texte und Zeitplan ändern keine Zahl, die Themenfelder nur die Anzahlen pro Feld. Bei den KI-Texten stehen alle Stände, mit denen die gezeigten Texte geschrieben wurden.',
    },

    license: {
      get title() {
        return dataHead.sections.license.title
      },
      items: [
        'Auswertungen und Grafiken von Politmap stehen unter [Creative Commons Namensnennung 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.de). Weiterverwenden und Bearbeiten ist erlaubt, auch kommerziell, wenn Politmap als Quelle genannt wird.',
        'Der Code ist öffentlich einsehbar, damit sich jede Zahl nachprüfen lässt. Alle Rechte daran bleiben vorbehalten: Lesen und zum Nachrechnen ausführen ist erlaubt, Kopieren und Weiterverwenden nicht.',
        'Daten und amtliche Texte der Parlamentsdienste fallen nicht darunter. Für sie gelten weiter deren Bedingungen, auch in unseren Downloads der Rohdaten.',
        'Die Zeichen der Themenfelder beruhen auf [Lucide](https://lucide.dev) (ISC-Lizenz). Die Lizenztexte aller Bestandteile von anderen, also Programmbibliotheken, Schriften und Zeichen, stehen in einer [eigenen Datei](/third-party-licenses.txt).',
      ],
      cite: (asOf: string, v: string) =>
        `So zitieren: «Politmap, Auswertung von Daten der Parlamentsdienste der Bundesversammlung, Bern. Abruf ${asOf}, Regeln ${v}.»`,
    },

    contact: {
      get title() {
        return dataHead.sections.contact.title
      },
      get lead() {
        return dataHead.sections.contact.lead
      },
    },
  },

  // Fussseiten im Aufbau der Tafeln (DSDaten, DSMethode, DSAngebot, DSUeberUns, DSDatenschutz, 16.12.2026).
  // Zahlen, Zeiten und Schwellen nur als Werte aus dem Export, nie fest im Text.
  foot: {
    details: 'Im Einzelnen',
    jump: (title: string) => `Zum Abschnitt ${title}`,
  },

  dataBoard: {
    live: {
      label: 'Prüfung auf neue Abstimmungen',
      state: {
        active: (n: number) => `Aktiv · alle ${n} Minuten`,
        grace: 'Nachlauf',
        paused: 'Pausiert',
        delayed: 'Verzögert',
      },
      sub: {
        active: (until: string) => `bis ${until} Uhr, danach weiter, solange abgestimmt wird`,
        grace: (until: string | null) => (until ? `vorerst bis ${until} Uhr, länger, wenn weiter abgestimmt wird` : 'weiter, solange abgestimmt wird'),
        paused: (next: string | null) => (next ? `nächster voller Lauf ${next}` : 'kein voller Lauf geplant'),
        delayed: 'Eine Prüfung ist ausgeblieben. Die gezeigten Daten bleiben gültig.',
      },
      lastCheck: 'Letzte Prüfung',
      lastFull: 'Letzter voller Lauf',
      none: 'noch keine Meldung',
      time: (t: string) => `${t} Uhr`,
      dayTime: (day: string, t: string) => `${day}, ${t} Uhr`,
      nextCheck: (t: string) => `nächste ${t}`,
      notAccepted: 'nicht gestartet',
      nextFull: (when: string) => `nächster ${when}`,
      today: 'heute',
      tomorrow: 'morgen',
      yesterday: 'gestern',
      date: (weekday: string, day: string) => `${weekday}, ${day}`,
      // vor dem Laden im Browser und ohne JavaScript: kein Zustand, nur der Hinweis
      wait: 'Der aktuelle Stand der Prüfung erscheint, sobald die Seite im Browser geladen ist.',
    },
    today: {
      title: 'Abruf heute',
      sub: 'Wann wir abrufen und ob die Prüfung gerade läuft. Zeiten in Schweizer Zeit.',
      weekTitle: 'Abruf diese Woche',
      // Satz über der Grafik je Ansicht (lib/checkState.ts, checkView); immer einer, gegen Sprünge
      hint: {
        neutral: 'So läuft ein Sessionstag ab.',
        session: 'Heute ist ein Sessionstag: volle Läufe zu festen Zeiten, dazwischen die Prüfung auf neue Abstimmungen.',
        closing: 'Die Session ist gestern zu Ende gegangen. Heute laufen nur noch die vollen Abrufe, ohne Prüfung dazwischen.',
        closingGrace: (until: string | null) =>
          `Die Session ist gestern zu Ende gegangen, der Nachlauf dauert noch${until ? ` bis ${until} Uhr` : ' an'}. Danach laufen heute nur noch die vollen Abrufe.`,
        closingDone: (next: string) => `Die Session ist gestern zu Ende gegangen, die vollen Läufe von heute sind vorbei. Der nächste ist ${next} geplant.`,
        night: (until: string | null) => `Der Nachlauf von gestern dauert noch${until ? ` bis ${until} Uhr` : ' an'}. Danach läuft heute ein neuer Sessionstag ab.`,
        // Ohne «zurzeit keine Session»: die Website kennt eine Session erst mit ihrem ersten Export
        week: (next: string) => `Bis zur nächsten Session genügt ein voller Lauf pro Woche, der nächste ist ${next} geplant.`,
        sample: 'Heute ist kein Sessionstag. So läuft ein Sessionstag ab.',
      },
      // Zeitpunkt im Satz: heute oder mit Wochentag und Datum
      at: {
        today: (time: string) => `heute um ${time} Uhr`,
        day: (weekday: string, day: string, time: string) => `am ${weekday}, ${day}, um ${time} Uhr`,
      },
      aria: (times: string, n: number, from: string, until: string) =>
        `Abrufe an einem Sessionstag: volle Läufe um ${times} Uhr, dazwischen Prüfung alle ${n} Minuten von ${from} bis ${until} Uhr, danach Nachlauf, solange abgestimmt wird.`,
      ariaClosing: (times: string) => `Tag nach dem Sessionsende: volle Läufe um ${times} Uhr, ohne Prüfung dazwischen.`,
      ariaWeek: (from: string, to: string) => `Geplante volle Läufe von ${from}, bis ${to}.`,
      ariaWeekly: (at: string) => `Wöchentlicher Lauf ${at}.`,
      ariaDays: (days: string, times: string) => `Sessionstage ${days}: Läufe um ${times} Uhr, dazwischen Prüfung.`,
      ariaAfter: (day: string, times: string) => `Tag nach dem Sessionsende, ${day}: Läufe um ${times} Uhr.`,
      ariaNext: (at: string) => `Nächster voller Lauf ${at}.`,
      now: (t: string) => `jetzt ${t}`,
      next: (t: string) => `nächster ${t}`,
      legend: {
        full: 'Voller Lauf: abrufen, rechnen, prüfen, online',
        check: 'Prüfung: gibt es neue Abstimmungen?',
        small: (times: string) => `Voller Lauf um ${times} Uhr`,
        sessionDay: 'Sessionstag',
        window: (from: string, until: string) => `Prüffenster ${from}–${until}`,
        grace: 'Nachlauf, solange der Rat noch abstimmt',
      },
      cards: {
        current: 'jetzt',
        active: { title: 'Aktiv', line: (n: number) => `Prüfung alle ${n} Minuten`, text: (from: string, until: string) => `Sessionstag, ${from} bis ${until} Uhr` },
        grace: {
          title: 'Nachlauf',
          line: (until: string | null) => (until ? `Prüfung weiter bis ${until}` : 'Prüfung weiter, solange abgestimmt wird'),
          text: (until: string, minutes: number) => `Nach ${until} Uhr, solange die letzte Abstimmung weniger als ${minutes} Minuten zurückliegt`,
        },
        paused: { title: 'Pausiert', line: (next: string | null) => (next ? `Nächster voller Lauf ${next}` : 'Kein voller Lauf geplant'), text: 'Ausserhalb der Session und nachts' },
        delayed: {
          title: 'Verzögert',
          line: (ago: string | null) => (ago ? `Letzte Prüfung vor ${ago}` : 'Prüfung ausgeblieben'),
          text: 'Eine Prüfung ist ausgeblieben. Die gezeigten Daten bleiben gültig.',
        },
      },
      ago: (minutes: number) => (minutes < 60 ? `${minutes} Minuten` : minutes < 120 ? '1 Stunde' : `${Math.floor(minutes / 60)} Stunden`),
      why: (n: number) =>
        `Die Parlamentsdienste melden neue Daten nicht von sich aus. Darum fragen wir an Sessionstagen alle ${n} Minuten nach, ob es neue Abstimmungen gibt. Nur dann läuft der volle Ablauf, und die Zahlen gehen erst mit grünem Prüfbericht online.`,
    },
    evaluated: {
      title: 'Was ausgewertet ist',
      sub: 'Die Daten selbst: Quelle, ausgewertete Session und wie viele Abstimmungen zählen.',
      sourceText: 'Open-Data-Webservice ws.parl.ch. Rohdaten bleiben unverändert, jeder Abruf als eigener Stand.',
      conditions: 'Bedingungen der Parlamentsdienste',
      chips: ['Quelle genannt', 'Nicht amtlich', 'Unverändert', 'Abrufzeit gezeigt'],
      running: (end: string) => `Session läuft bis ${end}. Danach abgeschlossen.`,
      closed: (end: string) => `Alle Sitzungstage bis ${end} ausgewertet.`,
      rules: (v: string) => `Regeln ${v}`,
      downloads: 'Downloads',
      countedNote: (share: string) => `Gezählt: umstritten, die kleinere Seite hat mindestens ${share}`,
      of: (total: number) => `von ${total} gezählt`,
      notCounted: (n: number) => `${n} nicht gezählt (fast einstimmig oder Stimmengleichheit)`,
      lastVote: (t: string) => `letzte Abstimmung ${t}`,
      fetched: (t: string) => `abgerufen ${t}`,
      barLabel: (council: string, counted: number, total: number) => `${council}: ${counted} von ${total} Abstimmungen gezählt`,
    },
    coverage: {
      ofSessions: (total: number) => `von ${total} Sessionen`,
      special: (n: number) => (n === 1 ? 'dazu 1 Sondersession' : `dazu ${n} Sondersessionen`),
      since: (session: string) => `ausgewertet ab ${session}`,
      hint: (leg: number) => `Ein Feld ist eine ordentliche Session der ${leg}. Legislatur. Gefüllt: ausgewertet, gestrichelt: kommt noch.`,
      gridLabel: (council: string, done: number, total: number) => `${council}: ${done} von ${total} ordentlichen Sessionen ausgewertet`,
    },
    pipelineNote: 'Automatische Aktualisierungen gehen nur online, wenn der Prüfbericht keine Fehler zeigt. Sonst bleibt der letzte geprüfte Stand.',
    rest: {
      title: 'Downloads, Versionen, Lizenz',
      downloads: 'Downloads',
      downloadsText: 'Bilanz als JSON und Rohdaten je Session, Paket je Legislatur, immer mit QUELLE.txt',
      versions: 'Versionen',
      versionsText: (parts: string[]) => parts.join(' · '),
      rules: (v: string) => `Regeln ${v}`,
      topics: (v: string) => `Themenfelder ${v}`,
      schedule: (v: string) => `Zeitplan ${v}`,
      code: (v: string) => `Code ${v}`,
      license: 'Lizenz und Zitieren',
      licenseText: 'Auswertungen CC BY 4.0, Code einsehbar mit vorbehaltenen Rechten, Daten nach Bedingungen der Parlamentsdienste',
      errorTitle: 'Fehler gefunden?',
      errorText: 'Bitte melden: Korrekturen weisen wir aus.',
      errorLink: 'Fehler melden',
    },
    detailsTitle: 'Alle Angaben im Einzelnen',
  },

  methodBoard: {
    stepsLabel: 'Schritt für Schritt',
    threshold: 'Schwelle',
    thresholdUnit: 'kleinere Seite mindestens',
    thresholdText: (min: string) => `Fast einstimmige Abstimmungen sagen nichts darüber, wer mit wem eine Mehrheit bildet. Anteile zeigen wir erst ab ${min} gezählten Abstimmungen.`,
    countedOf: (total: number) => `von ${total} gezählt`,
    sessionCouncil: (session: string, council: string) => `${session}, ${council}`,
    position: {
      yes: 'Ja',
      narrow: (share: string) => `Ja, knapp (${share})`,
      split: 'gespalten, keine Seite',
      votes: (y: number, n: number) => `${y} Ja, ${n} Nein`,
      note: (side: string, narrow: string | null) =>
        `Die Option braucht mindestens ${side} der Anwesenden.${narrow ? ` Unter ${narrow} kennzeichnen wir die Position als knapp.` : ''}`,
      half: 'die Hälfte',
      barLabel: (y: number, n: number, label: string) => `${y} Ja, ${n} Nein: ${label}`,
    },
    axis: {
      note: (council: string, leg: string) => `${council}, ${leg}. Breite = Sitze. Zentrum: die Fraktion mit den mittleren Sitzen (umrandet).`,
      seats: (abbr: string, seats: number, center: boolean) => `${abbr}: ${seats} Sitze${center ? ', Zentrum der Achse' : ''}`,
    },
    more: 'Mehr zur Methode',
    detailsTitle: 'Die Regeln im Einzelnen',
  },

  aboutBoard: {
    notTitle: 'Was Politmap nicht ist',
    not: ['Einzelne Ratsmitglieder', 'Ranglisten', 'Prognosen', 'Wahlhilfe', 'Amtliche Publikation'],
    notLabel: 'Was Politmap nicht ist',
    pilotChip: 'Pilot',
    groupTitle: 'Name, Sprachen, wer dahinter steht',
    privacyText: 'Keine Angaben nötig, keine Cookies, nichts von Dritten.',
    privacyLink: 'Zum Datenschutz',
    originTitle: 'Wie es begann',
    originEyebrow: 'Ursprung',
    originHeading: 'Politmap beginnt als Diplomarbeit',
    originText: 'Politmap geht auf die Diplomarbeit «Politik für alle!» von Sario Haladjian zurück, Interaction Design HF an der Schule für Gestaltung Zürich, 2024. Sie dachte Politik als Ganzes an einem Ort: Wahlen, Abstimmungen, Unterschriften für Initiativen und Referenden und das Geschehen im Parlament. Politmap nimmt daraus einen Teil auf, wer im Parlament mit wem Mehrheiten bildet, und das Design-System.',
    originLink: 'Zur Diplomarbeit',
    newTab: '(öffnet in neuem Tab)',
    stepsLabel: 'Stationen von Politmap',
    done: 'erreicht',
    upcoming: 'geplant',
    // Stationen: Jahreszahlen sind feste Tatsachen, keine Zahlen aus Regeln oder Daten (digits-allow.json)
    steps: [
      { when: '2024', title: 'Diplomarbeit «Politik für alle!»', text: 'Interaction Design HF, Schule für Gestaltung Zürich. Politik als Ganzes an einem Ort.', done: true },
      { when: 'Dezember 2026', title: 'Pilot', text: 'Erste Sessionsbilanz mit echten Daten, beide Räte, nach offenen Regeln.', done: true },
      { when: 'Herbst 2027', title: 'Legislaturbilanz', text: 'Die ganze 52. Legislatur auf einen Blick.', done: false },
    ],
  },

  strategyBoard: {
    toolsChip: 'In Arbeit',
    contactTitle: 'Eine Frage an die Daten?',
    contactButton: 'Anfrage per E-Mail',
  },

  privacy: {
    title: 'Keine Angaben nötig',
    facts: ['Kein Konto', 'Kein Formular', 'Keine Cookies', 'Nichts von Dritten', 'Server in der Schweiz'],
    detailsTitle: 'Im Einzelnen',
  },
  strategy: localize(strategy, 'de', 'strategy'),
  about: localize(about, 'de', 'about'),
  // Werkstatt: drei kurze Erklärungen je Frage (content/seiten/workshop.json), nach id der Frage
  workshop: {
    labels: { what: 'Worum es geht', says: 'Was es zeigt', use: 'Wozu' },
    get explain() {
      return explainById(localize(workshop, 'de', 'workshop').items)
    },
  },
}

export type PageMessages = typeof pages
export default pages
