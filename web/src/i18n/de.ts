// Deutsch ist die Ausgangssprache. Die anderen Kataloge haben dieselbe Form (Typ Messages).
// Zahlen kommen immer aus den Daten; die Texte setzen sie nur ein.

import { localize, nuggetsById } from '../content'
import home from '../content/seiten/home.json'
import nuggets from '../content/seiten/nuggets.json'

const homeTexts = localize(home, 'de', 'home')
const nuggetTexts = localize(nuggets, 'de', 'nuggets')

const de = {
  locale: 'de-CH',
  langName: 'Deutsch',
  brand: 'Politmap',
  pilot: { label: 'Pilot', title: 'Pilotbetrieb: Prüfungen und Verbesserungen kommen laufend dazu.' },
  skipToContent: 'Zum Inhalt',
  languages: 'Sprache',
  theme: { toDark: 'Zu dunkler Darstellung wechseln', toLight: 'Zu heller Darstellung wechseln' },
  // Satzzeichen, die der Code zwischen Teile setzt (fr: schmales geschütztes Leerzeichen davor)
  punct: { colon: ': ', semicolon: '; ', percent: '\u00a0%' },
  // Name einer Mehrheit, der mit dem Unterschied beginnt (lib/majorityName.ts): names sind die fehlenden
  // Fraktionen in der Darstellungsfolge, join die Aufzählung der Sprache
  majorityName: {
    except: (names: string[], join: (xs: string[]) => string) => `Alle ausser ${join(names)}`,
    exceptInline: (names: string[], join: (xs: string[]) => string) => `alle ausser ${join(names)}`,
  },
  // Wer war wie oft in der Mehrheit? (viz/MajorityShare.tsx, majorityShare des Berichts). share: Prozent als
  // Text oder null unter der Mindestzahl; spoken: ganze Prozent für Leseprogramme
  majorityShare: {
    title: 'Wer war wie oft in der Mehrheit?',
    // Zwischentitel über der Musterliste, wenn die Säulen darüber stehen
    listTitle: 'Die häufigsten Mehrheiten',
    lead: (names: string, n: number, of: number, share: string | null) => `Am häufigsten in der Mehrheit: ${names}, in ${n} von ${of} Abstimmungen${share ? ` (${share})` : ''}.`,
    of: (n: number, of: number) => `${n} von ${of}`,
    item: (name: string, n: number, of: number, spoken: number | null) =>
      `${name}: in ${n} von ${of} Abstimmungen in der Mehrheit${spoken != null ? `, ${spoken} Prozent` : ''}`,
  },
  nav: {
    label: 'Hauptnavigation',
    report: 'Bilanz',
    votes: 'Abstimmungen',
    method: 'Methode',
    data: 'Daten',
    about: 'Über uns',
    strategy: 'Angebot',
    privacy: 'Datenschutz',
    businesses: 'Geschäfte',
    tabs: 'Navigation am Handy',
    home: 'Übersicht',
    search: 'Suche',
  },
  // Knopf «Teilen» (layout/ShareMenu.tsx)
  share: {
    label: 'Teilen',
    aria: (section: string) => `Teilen: ${section}`,
  },
  // Teilen-Menü (M2.2, layout/ShareMenu.tsx) und Einbettung (?embed=<Anker>, layout/Embed.tsx). host: Adresse
  // der Website ohne Schema (politmap.ch); license: Name der Lizenz aus lib/shareSentence.ts. Zahlen nur als Parameter.
  shareMenu: {
    close: 'Schliessen',
    link: 'Link kopieren',
    linkCopied: 'Link kopiert',
    quote: 'Satz kopieren',
    quoteSub: 'Mit Zahlen, Stand und Quelle, zum Zitieren',
    embed: 'Einbetten',
    embedSub: 'Den Abschnitt auf einer eigenen Website zeigen, immer mit dem neusten Stand',
    back: 'Zurück',
    copied: 'Kopiert',
    copyCode: 'Code kopieren',
    quoteNote: (license: string) => `Die Zahlen stammen aus denselben geprüften Daten wie der Abschnitt. Auswertungen und Grafiken stehen unter ${license}.`,
    themeLabel: 'Farben der Einbettung',
    theme: { light: 'Hell', dark: 'Dunkel', auto: 'Wie das Gerät' },
    codeLabel: 'Code zum Einbetten',
    autoHeight: 'Höhe automatisch anpassen',
    autoHeightSub: (host: string) => `fügt fünf Zeilen Skript dazu, die nur Meldungen von ${host} annehmen`,
    preview: 'Vorschau',
    newWindow: '(neues Fenster)',
    embedNote: {
      session: 'Ohne Besucherzählung. Die Einbettung zeigt immer den neusten Stand dieser Session.',
      legislature: 'Ohne Besucherzählung. Die Einbettung zeigt immer den neusten Stand dieser Legislatur.',
      vote: 'Ohne Besucherzählung. Die Einbettung zeigt immer den neusten Stand der Daten zu dieser Abstimmung.',
      latest: 'Ohne Besucherzählung. Die Einbettung zeigt immer den neusten Stand.',
    },
    // Titel des Rahmens im Code zum Einbetten
    frameTitle: (section: string, period: string, host: string) => [section, period, host].filter(Boolean).join(' · '),
    both: 'beide Räte',
    // Klammer nach dem Satz: Rat oder beide Räte, Zeitraum, Datenstand wie die Kapsel im Kopf
    cite: (sentence: string, councils: string, period: string, status: string, stand: string | null) =>
      `${sentence} (${[councils, period, status, stand].filter(Boolean).join(', ')}).`,
    // Quellenzeile mit den Pflichtangaben der Fusszeile (keine amtliche Publikation, Name der Quelle aus dem
    // Export, «abgerufen» mit Abrufzeit), dazu Lizenz und Adresse mit Anker
    citeSource: (host: string, name: string | null, fetched: string | null, license: string, url: string) =>
      `Quelle: ${host}, eigene Auswertung (keine amtliche Publikation)${name ? ` von Daten der ${name}` : ''}${fetched ? `, abgerufen ${fetched}\u00a0Uhr` : ''}, Lizenz ${license}. ${url}`,
    // Fuss der Einbettung: Datenstand; darunter die Quellenzeile der Fusszeile (footer.sourceShort) und die Lizenz
    embedStand: (status: string, stand: string | null) => [status, stand].filter(Boolean).join(', '),
    embedLicense: (license: string) => `Lizenz ${license}.`,
    copyFailed: 'Kopieren nicht möglich',
    embedOpen: (host: string) => `Auf ${host} ansehen`,
    embedMissing: 'Diesen Abschnitt gibt es auf dieser Seite nicht.',
    embedMissingLink: (host: string) => `Zur Seite auf ${host}`,
    // Amtlicher Titel im Satz, unverändert
    quoted: (title: string) => `«${title}»`,
    // Sätze je Abschnitt (lib/shareSentence.ts), ohne Schlusspunkt: die Klammer mit dem Stand folgt
    s: {
      // Erlasse in der Schlussabstimmung: a in allen Räten mit Schlussabstimmung angenommen, rn/rs nur im
      // Nationalrat/Ständerat abgelehnt, rb in beiden, t Stimmengleichheit in mindestens einem Rat
      finals: (n: number, a: number, rn: number, rs: number, rb: number, t: number) => {
        if (n === 1) {
          const how = a ? 'angenommen' : rn ? 'vom Nationalrat abgelehnt' : rs ? 'vom Ständerat abgelehnt' : rb ? 'von beiden Räten abgelehnt' : null
          return how ? `Der Erlass in der Schlussabstimmung wurde ${how}` : 'Beim Erlass in der Schlussabstimmung gab es Stimmengleichheit'
        }
        const parts = [
          a > 0 ? (a === 1 ? 'wurde 1 angenommen' : `wurden ${a} angenommen`) : '',
          rn > 0 ? `${rn} lehnte der Nationalrat ab` : '',
          rs > 0 ? `${rs} lehnte der Ständerat ab` : '',
          rb > 0 ? `${rb} lehnten beide Räte ab` : '',
          t > 0 ? `bei ${t} gab es Stimmengleichheit` : '',
        ].filter(Boolean)
        return `Von ${n} Erlassen in der Schlussabstimmung ${parts.join(', ')}`
      },
      // «Die Session in drei Aussagen»: Beschlossen bzw. Stand der Session, am meisten abgestimmt, häufigste Mehrheit
      statsFinals: (n: number, opposed: number) =>
        `${n === 1 ? '1 Erlass' : `${n} Erlasse`} in der Schlussabstimmung, ${opposed === 0 ? 'bei keinem stimmte eine Fraktion dagegen' : `bei ${opposed} stimmte mindestens eine Fraktion dagegen`}`,
      statsNoFinals: 'Bisher keine Schlussabstimmung',
      statsState: (week: number, weeks: number, parts: string) => `Woche ${week} von ${weeks} der Session, bisher ${parts}`,
      statsMost: (parts: string) => `Am meisten gezählte Abstimmungen ${parts}`,
      statsMostIn: { NR: (n: number, title: string) => `im Nationalrat: ${n} zu ${title}`, SR: (n: number, title: string) => `im Ständerat: ${n} zu ${title}` },
      statsMaj: (parts: string) => `Häufigste Mehrheit ${parts}`,
      statsMajIn: {
        NR: (names: string, n: number, c: number) => `im Nationalrat: ${names}, gemeinsam bei der Mehrheit in ${n} von ${c} gezählten Abstimmungen`,
        SR: (names: string, n: number, c: number) => `im Ständerat: ${names}, gemeinsam bei der Mehrheit in ${n} von ${c} gezählten Abstimmungen`,
      },
      // Muster: häufigste Mehrheit mit Anzahl, Anteil nur ab der Mindestzahl (share null darunter)
      pattern: (g: string, n: number, counted: number, share: string | null, tied: string | null) =>
        `Am häufigsten bildeten ${g} die Mehrheit${tied ? `, ${tied}` : ''}: ${share ? `bei ${share} der gezählten Abstimmungen, ${n} von ${counted}` : `${n} von ${counted} gezählten Abstimmungen`}`,
      legPatternIn: {
        NR: (g: string, n: number, counted: number, share: string | null, tied: string | null) =>
          `im Nationalrat ${g}${tied ? `, ${tied}` : ''}, ${share ? `bei ${share} der gezählten Abstimmungen, ${n} von ${counted}` : `${n} von ${counted} gezählten Abstimmungen`}`,
        SR: (g: string, n: number, counted: number, share: string | null, tied: string | null) =>
          `im Ständerat ${g}${tied ? `, ${tied}` : ''}, ${share ? `bei ${share} der gezählten Abstimmungen, ${n} von ${counted}` : `${n} von ${counted} gezählten Abstimmungen`}`,
      },
      legPattern: (parts: string) => `Häufigste Mehrheit der Legislatur: ${parts}`,
      // Seite der Mehrheit: l, r, e Anzahlen links, rechts, ausgeglichen; Anteile nur ab der Mindestzahl
      sidesIn: {
        NR: (since: string, counted: number, left: string, l: number, lp: string | null, right: string, r: number, rp: string | null, e: number, ep: string | null) =>
          `Im Nationalrat standen seit ${since} bei ${l} von ${counted} gezählten Abstimmungen${lp ? ` (${lp})` : ''} anteilig mehr Sitze von ${left} bei der Mehrheit, bei ${r}${rp ? ` (${rp})` : ''} mehr von ${right}, ${e}${ep ? ` (${ep})` : ''} waren ausgeglichen`,
        SR: (since: string, counted: number, left: string, l: number, lp: string | null, right: string, r: number, rp: string | null, e: number, ep: string | null) =>
          `Im Ständerat standen seit ${since} bei ${l} von ${counted} gezählten Abstimmungen${lp ? ` (${lp})` : ''} anteilig mehr Sitze von ${left} bei der Mehrheit, bei ${r}${rp ? ` (${rp})` : ''} mehr von ${right}, ${e}${ep ? ` (${ep})` : ''} waren ausgeglichen`,
      },
      // Abstimmung: amtlicher Titel, Art, Ergebnissatz des Kopfs, Einordnung
      vote: (title: string, label: string, headline: string, kind: string | null) => `${title}, ${label}. ${headline}${kind ? `. Einordnung: ${kind}` : ''}`,
    },
  },
  council: { NR: 'Nationalrat', SR: 'Ständerat' },
  crumbs: {
    label: 'Pfad',
    home: 'Startseite',
    group: (abbr: string) => `Fraktion ${abbr}`,
    business: (number: string) => `Geschäft ${number}`,
  },
  season: {
    winter: (y: number) => `Wintersession ${y}`,
    spring: (y: number) => `Frühjahrssession ${y}`,
    summer: (y: number) => `Sommersession ${y}`,
    autumn: (y: number) => `Herbstsession ${y}`,
  },
  scope: {
    // Wähler des Zeitraums und Filterpillen (layout/PeriodPicker.tsx, layout/Pop.tsx, Entwurf ZeitraumWahl, 20.12.2026)
    choose: 'Zeitraum wählen',
    prevSession: (s: string | null) => `Vorherige Session: ${s ?? 'noch keine'}`,
    nextSession: (s: string | null) => `Nächste Session: ${s ?? 'noch keine'}`,
    prevLeg: (s: string | null) => `Vorherige Legislatur: ${s ?? 'noch keine'}`,
    nextLeg: (s: string | null) => `Nächste Legislatur: ${s ?? 'noch keine'}`,
    seasons: { spring: 'Frühling', summer: 'Sommer', autumn: 'Herbst', winter: 'Winter' },
    seasonMonth: { spring: 'März', summer: 'Juni', autumn: 'Sept.', winter: 'Dez.' },
    range: (from: string, to: string) => `${from} bis ${to}`,
    wholeLeg: 'Ganze Legislatur',
    follows: 'folgt',
    newest: 'neuste',
    running: 'läuft',
    selectable: 'auswählbar',
    special: 'Sondersessionen',
    gridLabel: (leg: string) => `Sessionen der ${leg}`,
    topicAll: 'Alle',
    majorityAll: 'Alle',
    clearMajority: 'Mehrheit aufheben',
    majorityHint: 'Zeichen: Fraktionen bei der Mehrheit oben, übrige unten, wie in der Liste.',
    topicCountHint: 'Zahl: Geschäfte mit Abstimmung in diesem Thema. Ein Geschäft kann in mehreren Themen stehen.',
    clearTopic: 'Thema aufheben',
    council: 'Rat',
    period: 'Zeitraum',
    session: 'Session',
    legislature: 'Legislatur',
    laterHint: 'Folgt, sobald mehrere Sessionen ausgewertet sind.',
    // Gewähltes Feld im Raster des Zeitraums und Legende
    chosen: 'gewählt',
    timeline: 'Zeitleiste: Legislaturen und Sessionen',
    legislatureLabel: (n: number, years: string) => `${n}. Legislatur · ${years}`,
    notEvaluated: 'noch nicht ausgewertet',
    legislatureN: (n: number) => `${n}. Legislatur`,
    topic: 'Thema',
  },
  status: {
    provisional: 'Vorläufig',
    final: 'Abgeschlossen',
    // Kapsel im Kopf und Beschreibungen: ausdrücklich zu den Daten, nie «Abgeschlossen» allein. Neben dem
    // Status eines Geschäfts («in Beratung») läse sich das als Widerspruch (docs/ui.md)
    dataProvisional: 'Daten vorläufig',
    dataFinal: 'Daten vollständig',
    // Name der Statusleiste unter dem Kopf (Landmarke)
    standRegion: 'Datenstand',
    // Kapsel Datenstand: neue Daten auf dem Server (lib/useStandUpdate.ts), sichtbar «Neue Daten · neu laden»,
    // vorgelesen einmal der ganze Satz
    update: 'Neue Daten',
    reload: 'neu laden',
    updateSaid: 'Neue Daten verfügbar. Ein Klick auf den Datenstand oben lädt die Seite neu.',
    // Datenstand im Kopf (Kurzform 12.12.2026): bis wann die Daten reichen und wann sie
    // abgerufen wurden. Abruf am letzten Sitzungstag: mit der Zeit der letzten Abstimmung (Supervision AL1)
    stand: (date: string) => `Stand ${date}`,
    standTime: (date: string, time: string) => `${date}, ${time}\u00a0Uhr`,
    // Kapsel im Browser, letzte Abstimmung heute oder gestern (Zürcher Zeit, 16.12.2026)
    standRelative: (rel: 'today' | 'yesterday', time: string | null) => `Stand ${rel === 'today' ? 'heute' : 'gestern'}${time ? `, ${time}\u00a0Uhr` : ''}`,
    // Session-Seite, Räte mit verschiedenem Stand: «Stand Nationalrat 10. Dezember, Ständerat 9. Dezember»
    standCouncils: (parts: string[]) => `Stand ${parts.join(', ')}`,
    inCouncil: (council: string, date: string) => `${council} ${date}`,
    fetched: (time: string) => `abgerufen ${time}`,
    fetchedStart: (time: string) => `Abgerufen ${time}`,
  },
  lead: {
    kicker: (council: string, title: string, from: string, to: string) => `${council} · ${title} · ${from} bis ${to}`,
    intro: (council: string) =>
      `Diese Seite zeigt, wie oft im ${council} Mehrheiten über die politischen Lager hinweg entstehen.`,
    rules: 'Jede Abstimmung wird nach festen, offengelegten Regeln ausgewertet, nur nach Fraktionen, nie nach einzelnen Ratsmitgliedern.',
    headline: (title: string, cross: number, counted: number) =>
      `In der ${title} fielen ${cross} von ${counted} gezählten Abstimmungen mit einer Mehrheit über die Lager hinweg.`,
    headlineProvisional: (title: string, cross: number, counted: number) =>
      `In der ${title} fielen bisher ${cross} von ${counted} gezählten Abstimmungen mit einer Mehrheit über die Lager hinweg.`,
  },
  kpi: {
    crossShare: 'der gezählten Abstimmungen lagerübergreifend. Jede Abstimmung zählt gleich.',
    topMajority: (n: number, against: string) => `häufigste Mehrheit, ${n} Mal, gegen ${against}`,
    topMajorityUnanimous: (n: number) => `häufigste Mehrheit, ${n} Mal`,
    topMajorityTied: (n: number, k: number) => `${k} gleich häufige Mehrheiten, je ${n} Mal`,
    keyTypeShare: {
      final: 'Schlussabstimmungen mit lagerübergreifender Mehrheit',
      overall: 'Gesamtabstimmungen mit lagerübergreifender Mehrheit',
      entry: 'Abstimmungen über Eintreten oder Rückweisung mit lagerübergreifender Mehrheit',
    },
    of: (a: number, b: number) => `${a} von ${b}`,
    crossCount: 'gezählte Abstimmungen mit lagerübergreifender Mehrheit.',
    toByType: 'Nach Abstimmungstyp',
    toCoalitions: 'Alle Mehrheiten',
    toKeyVotes: 'Zu den Entscheiden',
  },
  sections: {
    overview: 'Session auf einen Blick',
    coalitions: 'Welche Mehrheiten',
    axis: 'Wer mit wem stimmt',
    cohesion: 'Wie geschlossen',
    keyVotes: 'Wichtige Entscheide',
  },
  voteType: {
    final: 'Schlussabstimmung',
    overall: 'Gesamtabstimmung',
    proposal: 'Vorstoss',
    entry: 'Eintreten oder Rückweisung',
    detail: 'Detailberatung',
    procedural: 'Ordnungsantrag',
  },
  voteTypeShort: {
    final: 'Schluss',
    overall: 'Gesamt',
    proposal: 'Vorstoss',
    entry: 'Eintreten',
    detail: 'Detail',
    procedural: 'Ordnung',
  },
  coalitionType: {
    cross_camp: 'lagerübergreifend',
    one_camp: 'ein Lager',
    undetermined: 'nicht zuzuordnen',
  },
  carpet: {
    intro: (total: number, counted: number) =>
      `Jedes Feld ist eine Abstimmung, eine Zeile pro Sitzungstag, innerhalb des Tages nach Zeit. ${total} Abstimmungen, davon ${counted} gezählt. Antippen zeigt das Geschäft.`,
    typeFilter: 'Abstimmungstyp',
    all: 'Alle',
    rowSummary: (cross: number, counted: number) => `${cross} von ${counted} lagerübergreifend`,
    rowEmpty: 'keine gezählt',
    rowHighlighted: (n: number, counted: number) => `${n} von ${counted} mit dieser Mehrheit`,
    legendCross: 'Lagerübergreifende Mehrheit',
    legendOne: 'Mehrheit aus einem Lager',
    legendUndetermined: 'Nicht zuzuordnen',
    legendKey: 'Gesamt- oder Schlussabstimmung',
    legendFiltered: 'Fast einstimmig, nicht gezählt',
    note: 'Lagerübergreifend heisst: Zur Mehrheit gehörten Fraktionen aus beiden Lagern.',
    methodLink: 'So bestimmen wir die Lager',
    aria: 'Sessionsteppich: jede Abstimmung ein Feld, eine Zeile pro Sitzungstag',
    dayAria: (date: string, n: number) => `${date}, ${n} Abstimmungen`,
    byTypeTitle: 'Lagerübergreifend nach Abstimmungstyp',
    votesN: (n: number) => `${n} Abst.`,
    viewLabel: 'Ordnen',
    byDay: 'nach Tag',
    byBusiness: 'nach Geschäft',
    introBusiness: (total: number, counted: number) =>
      `Jedes Feld ist eine Abstimmung, eine Zeile pro Geschäft in der Folge der ersten Abstimmung, innerhalb nach Zeit. Unter dem Titel das Mehrheitsmuster der Gesamt- und Schlussabstimmungen. ${total} Abstimmungen, davon ${counted} gezählt. Antippen zeigt das Geschäft.`,
    ariaBusiness: 'Sessionsteppich: jede Abstimmung ein Feld, eine Zeile pro Geschäft',
    businessAria: (label: string, n: number) => `${label}, ${n} Abstimmungen`,
    noBusiness: 'Ohne Geschäft',
    topBusiness: (label: string, n: number, counted: number) => `Die meisten gezählten Abstimmungen betrafen ${label}: ${n} von ${counted}.`,
  },
  vote: {
    draft: (n: string) => `Entwurf ${n}`,
    result: (yes: number, no: number) => `${yes} Ja, ${no} Nein`,
    accepted: 'angenommen',
    rejected: 'abgelehnt',
    undetermined: 'Ergebnis offen',
    majority: 'Mehrheit',
    minority: 'Minderheit',
    splitOrAbstain: 'gespalten oder enthalten',
    filtered: 'Fast einstimmig, nicht gezählt',
    businessLink: 'Geschäft auf parlament.ch',
    close: 'Schliessen',
    groupsAria: 'Position der Fraktionen',
    topics: 'Sachbereiche',
    responsible: 'Zuständig',
    committees: (n: number): string => (n === 1 ? 'Federführende Kommission' : 'Federführende Kommissionen'),
  },
  coalitions: {
    seats: (n: number) => `${n} Sitze`,
  },
  majorities: {
    title: (sentence: string, n: number) => `Am häufigsten: ${sentence}, ${n} Mal`,
    intro: (counted: number) =>
      `${counted} gezählte Abstimmungen. Jede Zeile ist eine Mehrheit mit ihrer Minderheit, nach Häufigkeit. Fraktionen immer in derselben Reihenfolge.`,
    colPattern: 'oben Mehrheit, unten Minderheit',
    colCount: 'Anzahl Abstimmungen',
    colCountOnly: 'Anzahl',
    rowAria: (sentence: string, n: number, type: string) => `${sentence}: ${n} Abstimmungen, ${type}`,
    aria: (counted: number) => `Zusammensetzungen der Mehrheit in ${counted} gezählten Abstimmungen`,
    rest: (k: number, max: number, min: number) => (max === min ? `${k} weitere, je ${max} Mal` : `${k} weitere, je ${min} bis ${max} Mal`),
    showAll: (n: number) => `Alle ${n} Mehrheiten zeigen`,
    hint: 'Antippen einer Zeile hebt ihre Abstimmungen im Sessionsteppich hervor.',
    selectedNote: 'Die Abstimmungen dieser Mehrheit sind im Sessionsteppich hervorgehoben.',
    toCarpet: 'Zum Teppich',
    clear: 'Aufheben',
    highlighted: (n: number, sentence: string) => `${n} Abstimmungen hervorgehoben: ${sentence}`,
  },
  axis: {
    title: (a: string, b: string, pct: string) => `${a} und ${b} stimmten am häufigsten gleich (${pct})`,
    intro: (counted: number) =>
      `Lage der Fraktionen aus dem gemeinsamen Stimmverhalten in ${counted} gezählten Abstimmungen. Kreisfläche nach Sitzzahl.`,
    note: 'Die Achse ist die erste Dimension einer multidimensionalen Skalierung: Fraktionen, die oft gleich stimmen, liegen nahe beieinander. Abstände sind relativ und haben keine Einheit. Die Enden tragen bewusst keine Bezeichnung.',
    aria: 'Lage der Fraktionen auf der Achse aus dem Stimmverhalten',
    matrixTitle: 'Übereinstimmung zwischen Fraktionen',
    matrixAria: 'Übereinstimmung zwischen je zwei Fraktionen',
    howTo: 'So lesen',
    howTo1: 'Jede Zelle zeigt, bei wie viel Prozent der Abstimmungen zwei Fraktionen dieselbe Position hatten. Je dunkler, desto häufiger.',
    howTo2: 'Verglichen wird die Position jeder Fraktion: Ja, Nein oder Enthaltung. Ist eine der beiden Fraktionen gespalten, zählt die Abstimmung für dieses Paar nicht.',
    ladderIntro: (min: number, max: number) =>
      `Anteil der Abstimmungen, in denen zwei Fraktionen dieselbe Position hatten: Ja, Nein oder Enthaltung. Eine Zeile pro Fraktion, immer in derselben Reihenfolge. ${min === max ? min : `${min} bis ${max}`} gezählte Abstimmungen je Paar; ist eine der beiden Fraktionen gespalten, zählt die Abstimmung für dieses Paar nicht.`,
    ladderHint: 'Eine Zeile antippen, um sie als Satz zu lesen.',
    ladderMissing: (min: number) => `Paare mit weniger als ${min} gemeinsam gezählten Abstimmungen fehlen in der Leiter.`,
    findingBelow: (counted: number, min: number) => `Anteile ab ${min} gezählten Abstimmungen, bisher ${counted}`,
    ladderItem: (abbr: string, pct: string) => `${abbr} in ${pct}`,
    ladderSentence: (group: string, items: string) => `${group} hatte dieselbe Position wie ${items} der Abstimmungen.`,
    expertsLabel: 'Für Fachleute',
    expertsFinding: 'Achse aus dem Stimmverhalten und Übereinstimmung aller Paare',
  },
  cohesion: {
    intro: (counted: number) =>
      `Wie oft die anwesenden Mitglieder einer Fraktion alle gleich stimmten, in ${counted} gezählten Abstimmungen. Fraktionen immer in derselben Reihenfolge.`,
    finding: (min: number, max: number, of: number) =>
      min === max
        ? `Ohne abweichende Stimme: jede Fraktion in ${min} von ${of} Abstimmungen`
        : `Ohne abweichende Stimme: je nach Fraktion ${min} bis ${max} von ${of} Abstimmungen`,
    unanimous: 'ohne abweichende Stimme',
    deviations: 'mit Abweichungen',
    split: 'gespalten',
    notPresent: 'niemand anwesend',
    row: (n: number, of: number) => `${n} von ${of} ohne abweichende Stimme`,
    rest: (deviations: number, split: number) => `${deviations} mit Abweichungen · ${split} gespalten`,
    restNotPresent: (n: number) => ` · ${n} niemand anwesend`,
    segment: (group: string, n: number, of: number, cls: string) => `${group}: ${n} von ${of} ${cls}`,
    aria: 'Geschlossenheit pro Fraktion in Anzahl Abstimmungen',
    note: 'Mit Abweichungen: Die Fraktion hatte eine Position, einzelne Mitglieder stimmten anders oder enthielten sich. Gespalten: Die Fraktion hatte keine gemeinsame Position. Gezählt werden Abstimmungen, nie einzelne Ratsmitglieder. Den Agreement-Index zeigt jede Abstimmung im Detail.',
  },
  guide: {
    label: 'Wie eine Mehrheit entsteht',
    finding: 'In vier Schritten erklärt',
    start: 'Erklärung starten',
    step: (i: number, n: number) => `Schritt ${i} von ${n}`,
    stepButton: (i: number) => `Schritt ${i}`,
    prev: 'Zurück',
    next: 'Weiter',
    restart: 'Von vorn',
    s1: (council: string, seats: number, groups: number) => `Das ist der ${council} mit ${seats} Sitzen und ${groups} Fraktionen.`,
    s1Excluded: (council: string, seats: number, groups: number) =>
      `Das ist der ${council} mit ${seats} Sitzen. Ausgewertet werden ${groups} Fraktionen.`,
    s2: (majority: number) => `Keine Fraktion hat allein mehr als die Hälfte der Sitze. Dafür bräuchte es ${majority}.`,
    s2Alone: (group: string, majority: number) => `${group} hat allein mehr als die Hälfte der Sitze, also mindestens ${majority}.`,
    s2Sub: 'Darum entsteht eine Mehrheit meist aus mehreren Fraktionen.',
    s3: (date: string, type: string, business: string, yes: number, no: number) =>
      `So stimmte der Rat am ${date} ${type} zu ${business}: ${yes} Ja, ${no} Nein.`,
    s3NoBusiness: (date: string, type: string, yes: number, no: number) => `So stimmte der Rat am ${date} ${type}: ${yes} Ja, ${no} Nein.`,
    s3Sub: (groups: string) => `Zur Mehrheit gehörten ${groups}. Oben steht die Mehrheit, unten die Minderheit.`,
    inType: {
      final: 'in der Schlussabstimmung',
      overall: 'in der Gesamtabstimmung',
      proposal: 'in der Abstimmung über den Vorstoss',
      entry: 'über Eintreten oder Rückweisung',
      detail: 'in der Detailberatung',
      procedural: 'über einen Ordnungsantrag',
    },
    s4: (counted: number, cross: number) =>
      `In dieser Session zählen ${counted} Abstimmungen. In ${cross} davon gehörten Fraktionen aus beiden Lagern zur Mehrheit.`,
    s4Provisional: (counted: number, cross: number) =>
      `Bisher zählen in dieser Session ${counted} Abstimmungen. In ${cross} davon gehörten Fraktionen aus beiden Lagern zur Mehrheit.`,
    s4Sub: (count: number, sentence: string) =>
      `Jedes Feld ist eine gezählte Abstimmung. Genau so stimmte der Rat ${count} Mal: ${sentence}.`,
    legendExample: 'Beispiel aus Schritt 3',
    toVote: 'Zur Abstimmung',
    exampleRule: 'Beispiel nach fester Regel: die jüngste Gesamt- oder Schlussabstimmung mit der häufigsten Mehrheit, gezählt zusammen mit ihrer Minderheit.',
    exampleRuleFallback: 'Beispiel nach fester Regel: die jüngste Abstimmung mit der häufigsten Mehrheit, gezählt zusammen mit ihrer Minderheit. Keine Gesamt- oder Schlussabstimmung hatte diese Mehrheit und Minderheit.',
    quote: (s: string) => `«${s}»`,
    tied: (items: string, n: number) => `Gleich häufig, je ${n} Mal: ${items}. Bei Gleichstand nimmt die Regel die jüngste Abstimmung.`,
  },
  calculator: {
    label: 'Mehrheitsrechner',
    finding: 'Fraktionen wählen und sehen, wie oft sie gemeinsam bei der Mehrheit standen',
    intro:
      'Fraktionen antippen: Der Rechner zählt ihre Sitze und zeigt, wie oft alle ausgewählten Fraktionen gemeinsam bei der Mehrheit standen.',
    pick: 'Fraktionen wählen',
    clear: 'Auswahl löschen',
    seatsOf: (n: number, total: number) => `${n} von ${total} Sitzen`,
    threshold: (n: number) => `${n}: mehr als die Hälfte`,
    empty: 'Noch keine Fraktion ausgewählt.',
    one: (group: string, seats: number) => `${group}: ${seats} Sitze. Für die Zählung mindestens zwei Fraktionen wählen.`,
    seatsMore: (groups: string, seats: number) => `${groups} haben zusammen ${seats} Sitze, mehr als die Hälfte.`,
    seatsHalf: (groups: string, seats: number, majority: number) =>
      `${groups} haben zusammen ${seats} Sitze, genau die Hälfte. Mehr als die Hälfte wären ${majority}.`,
    seatsLess: (groups: string, seats: number, majority: number) =>
      `${groups} haben zusammen ${seats} Sitze, weniger als die Hälfte. Mehr als die Hälfte wären ${majority}.`,
    together: (n: number, counted: number) => `Gemeinsam bei der Mehrheit standen sie in ${n} von ${counted} gezählten Abstimmungen.`,
    togetherNone: (counted: number) => `Gemeinsam bei der Mehrheit standen sie in keiner der ${counted} gezählten Abstimmungen.`,
    note: 'Gemeinsam bei der Mehrheit heisst: Alle ausgewählten Fraktionen stimmten mehrheitlich so, wie der Rat entschied. Andere Fraktionen konnten dazukommen. Ob eine Vorlage durchkommt, entscheiden die Stimmen der Anwesenden: In der Regel genügen mehr Ja als Nein.',
    others: 'übrige Sitze',
    aria: (seats: number, total: number) => `Halbrund mit ${total} Sitzen, ${seats} davon ausgewählt`,
  },
  keyVotes: {
    title: (cross: number, n: number, type: string) => `Wichtige Entscheide: ${cross} von ${n} ${type} lagerübergreifend`,
    typePlural: { final: 'Schlussabstimmungen', overall: 'Gesamtabstimmungen', entry: 'Abstimmungen über Eintreten' },
    intro: 'Gesamt- und Schlussabstimmungen chronologisch, je mit dem Geschäft und dem Gegenstand der Abstimmung.',
    stripHint: 'Mehrheitsmuster: Fraktionen immer in derselben Reihenfolge, oben bei der Mehrheit, unten bei der Minderheit, als Strich dazwischen gespalten oder enthalten',
    none: 'In dieser Auswahl gibt es noch keine Gesamt- oder Schlussabstimmungen.',
    showFiltered: (n: number) => `${n} weitere, fast einstimmig, nicht gezählt`,
    showNotCounted: (n: number) => `${n} weitere, nicht gezählt`,
    showFewer: 'Weniger anzeigen',
  },
  deeper: {
    title: 'Im Detail',
    intro: 'Wie sich die Mehrheiten zusammensetzen, welche Fraktionen gleich stimmen und wie geschlossen sie sind. Antippen öffnet die Grafik.',
    show: 'Anzeigen',
    hide: 'Ausblenden',
    byType: 'Nach Abstimmungstyp',
    byTypeIntro: (min: number) =>
      `Jede Abstimmung zählt gleich. Hier ist die Kernzahl nach Abstimmungstyp aufgeschlüsselt, je mit Anzahl. Hat ein Typ weniger als ${min} gezählte Abstimmungen, zeigen wir nur Anzahlen.`,
    byTypeFinding: (items: string) => `Lagerübergreifend: ${items}`,
  },
  thread: {
    // Linie links zwischen Karten zum selben Geschäft
    legend:
      'Linie links: Abstimmungen zum selben Geschäft, die direkt aufeinander folgen; ein Geschäft hat oft mehrere, etwa je Entwurf, Artikel oder Antrag. 3/28: die dritte von 28 Abstimmungen zu diesem Geschäft in dieser Session.',
    run: (n: number, number: string) => `${n} Abstimmungen nacheinander zum Geschäft ${number}`,
    pos: (i: number, n: number) => `Abstimmung ${i} von ${n} zu diesem Geschäft in dieser Session`,
  },
  votes: {
    title: (n: number) => `Alle ${n} Abstimmungen`,
    intro:
      'Jede Zeile ist eine Abstimmung, nach Sitzungstag und Zeit. Das Mehrheitsmuster zeigt die Fraktionen immer in derselben Reihenfolge: oben, wer zur Mehrheit gehörte, unten, wer zur Minderheit gehörte, als Strich dazwischen, wer gespalten war oder sich enthielt.',
    kindFilter: 'Mehrheit',
    kindAll: 'alle',
    search: 'Suchen',
    searchText: (q: string) => `Suche «${q}»`,
    filters: 'Filter der Liste',
    searchPlaceholder: 'Nummer, Titel oder Gegenstand',
    shown: (n: number, total: number) => `${n} von ${total} Abstimmungen`,
    order: 'Reihenfolge',
    orderOld: 'Älteste zuerst',
    orderNew: 'Neuste zuerst',
    none: 'Keine Abstimmung passt zu dieser Auswahl.',
    reset: 'Auswahl zurücksetzen',
    dayCount: (n: number) => (n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`),
    notCounted: 'nicht gezählt',
    columns: 'Spalten im Mehrheitsmuster:',
    allLink: (n: number) => `Alle ${n} Abstimmungen als Liste`,
    open: 'Abstimmung im Detail',
    // Gruppe aufeinanderfolgender Abstimmungen zum selben Geschäft, zugeklappt (A58)
    runCount: (n: number) => `${n} Abstimmungen`,
    runRest: (kinds: string) => ` nacheinander zu diesem Geschäft: ${kinds}`,
    runKind: {
      cross: (n: number) => `${n} lagerübergreifend`,
      one: (n: number) => `${n} ein Lager`,
      undetermined: (n: number) => `${n} nicht zuzuordnen`,
      filtered: (n: number) => `${n} nicht gezählt`,
    },
    runUntil: (time: string) => `bis ${time}`,
    runShow: (n: number) => `Alle ${n} zeigen`,
    runHide: 'Zuklappen',
  },
  // Suche im Kopf (12.12.2026, Tafeln SucheKopf, SucheMobil, SucheFaelle)
  search: {
    label: 'Suche',
    placeholder: 'Geschäft, Nummer, Thema',
    open: 'Suche öffnen',
    clear: 'Eingabe löschen',
    cancel: 'Abbrechen',
    results: 'Suchergebnisse',
    loading: 'Suchindex wird geladen …',
    error: 'Die Suche ist gerade nicht verfügbar. Bitte später erneut versuchen.',
    businesses: 'Geschäfte',
    votes: 'Abstimmungen',
    pages: 'Seiten',
    showAll: (n: number) => `Alle ${n} zeigen`,
    showFewer: 'Weniger zeigen',
    voteCount: (n: number) => (n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`),
    last: (session: string) => `zuletzt ${session}`,
    votesNote: (n: number, leg: string) =>
      `Alle Abstimmungen ${n === 1 ? 'zu diesem Geschäft' : `zu diesen ${n} Geschäften`} in der ${leg}, in der Abstimmungsliste gefiltert:`,
    live: (b: number, v: number, p: number) =>
      [b === 1 ? '1 Geschäft' : `${b} Geschäfte`, v === 1 ? '1 Abstimmung' : `${v} Abstimmungen`, p === 1 ? '1 Seite' : `${p} Seiten`].join(', '),
    liveNone: 'Keine Treffer',
    keyChoose: 'wählen',
    keyOpen: 'öffnen',
    keyClose: 'schliessen',
    scope: (n: number, since: string) => `Durchsucht ${n} Geschäfte mit Abstimmung seit ${since}`,
    none: (q: string, since: string) =>
      `Keine Geschäfte zu «${q}» seit ${since}. Die Suche kennt nur Geschäfte, über die im Nationalrat oder Ständerat abgestimmt wurde.`,
    curia: 'Zur Suche in Curia Vista',
    curiaUrl: 'https://www.parlament.ch/de/ratsbetrieb/suche-curia-vista',
    sessionBoth: 'Session beider Räte',
    councilPage: 'Mehrheiten und Abstimmungen eines Rats',
    legislaturePage: 'Legislatur eines Rats',
    votesListPage: 'Abstimmungsliste der Legislatur',
    groupPage: (council: string) => `Fraktion im ${council}`,
    topicPage: (where: string) => `Themenfeld · ${where}`,
    docs: {
      method: 'Rechenregeln, Muster und Grenzen der Auswertung',
      data: 'Quelle, Abrufe und Downloads',
      about: 'Wer Politmap betreibt, Pilotbetrieb',
      strategy: 'Was Politmap Medien und Organisationen anbietet',
      privacy: 'Welche Angaben die Website erfasst',
    },
  },
  // Abstimmungsliste über die Legislatur (12.12.2026, Tafeln ListeLegislatur, ListeLegislaturMobil)
  votesLeg: {
    // n als Text: Beim Laden steht dort ein Platzhalter (VotesLegPage)
    title: (n: number | string, leg: string) => `Alle ${n} Abstimmungen der ${leg}`,
    meta: (council: string, n: number, since: string) => `${council}, ${n === 1 ? '1 Session' : `${n} Sessionen`} seit ${since}`,
    filter: 'In dieser Legislatur filtern',
    placeholder: 'Geschäft, Nummer, Titel',
    status: (v: number, total: number, b: number, s: number, sTotal: number) =>
      `${v} von ${total} Abstimmungen, zu ${b === 1 ? '1 Geschäft' : `${b} Geschäften`}, in ${s} von ${sTotal} Sessionen`,
    statusAll: (total: number, s: number) => `${total} Abstimmungen in ${s === 1 ? '1 Session' : `${s} Sessionen`}`,
    hits: (n: number) => `${n} Treffer`,
    of: (n: number) => `von ${n}`,
    show: 'Zeigen',
    hide: 'Zuklappen',
    hidden: (n: number) => (n === 1 ? '1 weitere Session ohne Treffer ausgeblendet.' : `${n} weitere Sessionen ohne Treffer ausgeblendet.`),
    loaded: (n: number, total: number) => `Die ersten ${n} von ${total} Abstimmungen sind geladen.`,
    more: (n: number) => `Weitere ${n} laden`,
    loading: 'Abstimmungen werden geladen …',
    none: (q: string) => `Keine Abstimmung dieser Legislatur zu «${q}».`,
    indexMissing: 'Der Filter braucht den Suchindex, der gerade nicht geladen werden kann.',
    reset: 'Filter löschen',
  },
  detail: {
    back: 'Alle Abstimmungen',
    outcome: { accepted: 'Angenommen', rejected: 'Abgelehnt', undetermined: 'Stimmengleichheit' },
    headline: (outcome: string, yes: number, no: number, sentence: string) => `${outcome} mit ${yes} zu ${no}: ${sentence}`,
    headlineTie: (yes: number, no: number) => `Stimmengleichheit, ${yes} zu ${no}`,
    against: (majority: string, minority: string) => `${majority} gegen ${minority}`,
    together: (majority: string) => `${majority} gemeinsam`,
    split: (groups: string) => `${groups} gespalten oder enthalten`,
    sep: '; ',
    headlineBare: (outcome: string, yes: number, no: number) => `${outcome} mit ${yes} zu ${no}`,
    presidentNote: (n: number) => `Präsidium: ${n} Sitz, stimmt in der Regel nicht.`,
    when: (date: string, time: string) => `${date}, ${time} Uhr`,
    yes: 'Ja',
    no: 'Nein',
    abstain: 'Enthaltung',
    absent: 'ohne Stimme',
    absentNote: 'Ohne Stimme: nicht teilgenommen, entschuldigt oder anwesend ohne Stimmabgabe.',
    narrow: (items: string) => `Knapp war die Position von ${items}.`,
    narrowItem: (group: string, k: number, n: number) => `${group} (${k} von ${n} Anwesenden)`,
    positionNarrow: (pos: string) => `${pos}, knapp`,
    president: 'Präsidium',
    others: 'Übrige: fraktionslos oder kleine Fraktion, nicht ausgewertet',
    notEvaluated: 'nicht ausgewertet',
    legendTop: (choice: string) => `mit der Mehrheit (hier ${choice})`,
    legendBottom: (choice: string) => `mit der Minderheit (hier ${choice})`,
    arrange: 'Sitze ordnen',
    byGroup: 'nach Fraktion',
    byVote: 'nach Stimme',
    arrangeHint: 'Antippen: Die Sitze wandern in Reihen.',
    seatsNote: 'Sitze anonym, innerhalb der Fraktion nach Stimme sortiert, keine echte Sitzordnung.',
    deviationGroup: 'Andere Zeichen innerhalb eines Fraktionsblocks sind abweichende Stimmen, nur gezählt, nie benannt.',
    deviationVote: 'Wenige Punkte einer Fraktion in einer anderen Reihe als der Rest sind abweichende Stimmen, nur gezählt, nie benannt.',
    hemicycleAria: (n: number, yes: number, no: number, abstain: number, absent: number) =>
      `Halbrund mit ${n} Sitzen: ${yes} Ja, ${no} Nein, ${abstain} Enthaltungen, ${absent} ohne Stimme`,
    patternTitle: 'Mehrheitsmuster',
    patternIntro: 'Fraktionen immer in derselben Reihenfolge. Oben steht, wer zur Mehrheit gehörte, unten, wer zur Minderheit gehörte.',
    seatsTitle: 'So stimmte der Rat',
    tableTitle: 'Stimmen pro Fraktion',
    table: {
      group: 'Fraktion',
      position: 'Position',
      index: 'Geschlossenheit',
      side: 'Seite',
      total: 'Total',
      others: 'Übrige',
      othersSeats: (n: number) => `Übrige (${n} ${n === 1 ? 'Sitz' : 'Sitze'})`,
    },
    position: { yes: 'Ja', no: 'Nein', abstain: 'Enthaltung', split: 'gespalten' },
    indexNote:
      'Geschlossenheit als Agreement-Index: 1 heisst, alle anwesenden Mitglieder stimmten gleich, 0 heisst, die Stimmen verteilten sich gleichmässig auf Ja, Nein und Enthaltung. Übrige: fraktionslose Ratsmitglieder und Fraktionen unter der Mindestgrösse. Sie zählen im Total, werden aber nicht ausgewertet.',
    why: {
      cross: (a: string, b: string) => `Lagerübergreifend: Zur Mehrheit gehörten Fraktionen aus beiden Lagern, ${a} auf der einen, ${b} auf der anderen Seite.`,
      one: 'Mehrheit aus einem Lager: Zur Mehrheit gehörten nicht Fraktionen aus beiden Lagern.',
      undetermined: 'Nicht zuzuordnen: Es gibt keine Mehrheit.',
      nearUnanimous: (share: string) => `Nicht gezählt, weil fast einstimmig: Die kleinere Seite hatte weniger als ${share} der Ja- und Nein-Stimmen.`,
      tie: 'Nicht gezählt: Stimmengleichheit ohne Stichentscheid.',
    },
    qualified: (required: number) => `Qualifiziertes Mehr: angenommen nur mit mindestens ${required} Ja-Stimmen, der Mehrheit aller Mitglieder.`,
    meaningYes: 'Ja bedeutet',
    meaningNo: 'Nein bedeutet',
    context: 'Angaben zum Geschäft',
    // Abschnitte unter dem Kopf (A57)
    businessTitle: 'Das Geschäft',
    usualSection: 'Wer mit wem?',
    usual: {
      title: 'Wie oft gab es diese Mehrheit?',
      pattern: (k: number) => `Diese Mehrheit ist eines der ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster der Legislatur.`,
      legislature: (n: number, counted: number, share: string | null) =>
        share
          ? `In der Legislatur bildete es bei ${n} von ${counted} gezählten Abstimmungen die Mehrheit (${share}).`
          : `In der Legislatur bildete es bei ${n} von ${counted} gezählten Abstimmungen die Mehrheit.`,
      session: (n: number, counted: number) => `In dieser Session ${n} von ${counted} Mal`,
      business: (n: number, counted: number) => `zu diesem Geschäft ${n} von ${counted} Mal`,
      other: (k: number) => `Diese Mehrheit gehört nicht zu den ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Mustern der Legislatur.`,
      otherSession: (n: number, counted: number) => `Übrige Zusammensetzungen gab es in dieser Session bei ${n} von ${counted} gezählten Abstimmungen.`,
      filtered: (tie: boolean): string =>
        tie ? 'Stimmengleichheit: Bei den Mustern zählt diese Abstimmung nicht mit.' : 'Fast einstimmig: Bei den Mustern zählt diese Abstimmung nicht mit.',
      bandLabel: (share: string) => `Session ${share}`,
    },
    sameBusiness: {
      title: 'Zum selben Geschäft',
      sub: (n: number) => `${n} Abstimmungen in dieser Session`,
      all: (n: number) => `Alle ${n} Abstimmungen in der Liste`,
      current: 'diese Abstimmung',
    },
    meaningOriginal: 'Originalwortlaut der Parlamentsdienste, nur in einer Sprache erfasst.',
    tableOpen: 'Tabelle öffnen',
    prev: 'Vorherige',
    next: 'Nächste',
    notFound: 'Diese Abstimmung gibt es in dieser Session nicht.',
  },
  minimum: (counted: number, min: number) => `Nur ${counted} gezählte Abstimmungen. Unter ${min} gezählten Abstimmungen nur Anzahlen, keine Anteile.`,
  excluded: (groups: string) => `Nicht ausgewertet, weil unter der Mindestgrösse: ${groups}.`,
  ai: {
    chip: 'KI',
    chipLabel: 'Mit KI zusammengefasst, von Menschen noch nicht geprüft',
    chipUnreviewed: 'KI, ungeprüft',
    chipLabelReviewed: 'Mit KI zusammengefasst, von Menschen geprüft',
    // Text der Redaktion (review.kinds[K].written) und Übersetzung daraus (Entscheid der Redaktion 17.12.2026);
    // eine Übersetzung trägt ihren eigenen Prüfstatus (K12)
    chipWritten: 'Von Menschen geschrieben',
    chipLabelTranslatedReviewed: 'Von Menschen geschrieben, mit KI übersetzt, Übersetzung von Menschen geprüft',
    chipLabelTranslatedUnreviewed: 'Von Menschen geschrieben, mit KI übersetzt, Übersetzung von Menschen noch nicht geprüft',
    more: 'Mehr zum Geschäft',
    fullText: 'Ganzer Text',
    less: 'Weniger',
    title: 'Worum es geht',
    versions: 'Fassung',
    summary: 'Zusammenfassung',
    easy: 'Einfache Sprache',
    easyMissing: 'Für dieses Geschäft gibt es noch keine Fassung in einfacher Sprache.',
    summaryMissing: 'Für dieses Geschäft gibt es nur die Fassung in einfacher Sprache.',
    label: 'Mit KI zusammengefasst aus den Texten der Parlamentsdienste. Massgebend ist der amtliche Text.',
    labelWritten: 'Von Menschen zusammengefasst aus den Texten der Parlamentsdienste. Massgebend ist der amtliche Text.',
    unreviewed: 'Von Menschen noch nicht geprüft, ohne zweite KI-Prüfung. Zitate und Zahlen automatisch mit dem amtlichen Text abgeglichen.',
    unreviewedChecked: 'Von Menschen noch nicht geprüft. Zitate und Zahlen automatisch mit dem amtlichen Text abgeglichen, dazu von einer zweiten KI geprüft.',
    reviewed: (date: string) => `Von Menschen geprüft am ${date}.`,
    generated: (date: string, model: string) => `Erstellt am ${date} mit ${model}.`,
    // Datum des Eintrags der Textart (review.kinds[K].date): letzte Änderung, nicht das Datum des Schreibens
    edited: (date: string) => `Zuletzt bearbeitet am ${date}.`,
    // Übersetzung eines Texts der Redaktion: Entstehung, danach der Prüfstatus der Übersetzung
    translated: (date: string, model: string) => `Auf Deutsch von Menschen geschrieben, mit KI übersetzt am ${date} mit ${model}.`,
    translatedUnknown: 'Auf Deutsch von Menschen geschrieben, mit KI übersetzt.',
    translationReviewed: 'Die Übersetzung ist von Menschen geprüft.',
    translationUnreviewed: 'Die Übersetzung ist von Menschen noch nicht geprüft.',
    onlyGerman: 'Diesen Text gibt es nur auf Deutsch.',
    showEvidence: 'Belege zeigen',
    hideEvidence: 'Belege ausblenden',
    evidenceIntro: 'Jeder Satz mit der Stelle aus dem amtlichen Text, auf die er sich stützt.',
    field: {
      initialSituation: 'Ausgangslage',
      response: 'Stellungnahme des Bundesrates',
      statementOfReasons: 'Begründung',
      submittedText: 'Eingereichter Text',
      title: 'Titel',
    } as Record<string, string>,
    quoteIn: { de: 'auf Deutsch', fr: 'auf Französisch', it: 'auf Italienisch' } as Record<string, string>,
    official: 'Amtlicher Text',
    method: 'So entstehen die Texte',
  },
  // Themenfelder (config/topics.yaml), Etappe 1: Anzeigefilter, ändert keine Kennzahl
  topics: {
    fieldsLabel: 'Themenfelder',
    filterLabel: 'Nach Thema filtern',
    all: 'Alle Themen',
    businesses: (n: number) => (n === 1 ? '1 Geschäft' : `${n} Geschäfte`),
    counted: (n: number) => (n === 1 ? '1 gezählte Abstimmung' : `${n} gezählte Abstimmungen`),
    // withCounted: Geschäfte mit mindestens einer gezählten Abstimmung (Konzeptprüfung P1)
    rowSummary: (businesses: number, withCounted: number, counted: number) =>
      `${businesses === 1 ? '1 Geschäft' : `${businesses} Geschäfte`}${
        withCounted > 0 && withCounted < businesses ? `, ${withCounted === 1 ? '1 mit gezählter Abstimmung' : `${withCounted} mit gezählten Abstimmungen`}` : ''
      } · ${counted === 0 ? 'keine gezählte Abstimmung' : counted === 1 ? '1 gezählte Abstimmung' : `${counted} gezählte Abstimmungen`}`,
    zeroTitle: 'nur nicht gezählte Abstimmungen (fast einstimmig oder Gleichstand)',
    title: 'Worüber abgestimmt wurde',
    intro: 'Ein Balken pro Themenfeld, ein Abschnitt pro Geschäft, Länge gleich gezählte Abstimmungen, gestrichelt: Geschäft nur mit nicht gezählten Abstimmungen (fast einstimmig oder Gleichstand). So sieht man, wenn ein einziges Geschäft ein Thema füllt.',
    multi: (counted: number) => `Ein Geschäft zählt in jedem seiner Themenfelder, darum ergibt die Summe mehr als ${counted}.`,
    source: (version: string) => `Themenfelder aus den amtlichen Sachbereichen der Parlamentsdienste, feste Zuordnung (Version ${version}).`,
    filterHint: 'Zahl = Geschäfte. Der Filter zeigt die Abstimmungen eines Themas; die Kennzahlen gelten immer für alle Themen.',
    listFilterHint: 'Zahl = Geschäfte. Die Liste zeigt nur die Abstimmungen dieses Themas.',
    tileHint: 'Hebt die Abstimmungen eines Themas hervor. Die Kennzahlen gelten immer für alle Themen.',
    listTileHint: 'Die Liste zeigt nur die Abstimmungen dieses Themas.',
    active: (label: string, businesses: number, counted: number) =>
      `Thema «${label}»: ${businesses === 1 ? '1 Geschäft' : `${businesses} Geschäfte`}, ${counted === 1 ? '1 gezählte Abstimmung' : `${counted} gezählte Abstimmungen`} hervorgehoben. Die Kennzahlen oben gelten für alle Themen.`,
    listActive: (label: string, businesses: number, votes: number, counted: number) =>
      `Thema «${label}»: ${businesses === 1 ? '1 Geschäft' : `${businesses} Geschäfte`}, ${votes === 1 ? '1 Abstimmung' : `${votes} Abstimmungen`}, davon ${counted} gezählt.`,
    clear: 'Alle Themen zeigen',
    official: 'Amtliche Sachbereiche',
    officialHint: 'Die Themenfelder oben fassen diese Sachbereiche der Parlamentsdienste zusammen.',
  },
  // Bilanz nach der neuen Vision (7.12.2026): Sätze nur aus diesen Vorlagen und Exportfeldern,
  // keine Wertungen. Muster heissen nur nach ihren Fraktionen.
  bilanz: {
    kicker: (council: string, title: string) => `${council} · ${title}`,
    headline: (groups: string, n: number, counted: number) => `Am häufigsten bildeten ${groups} die Mehrheit: ${n} von ${counted} Mal.`,
    // Zweites Muster «knapp dahinter» (headline.close aus dem Export, Schwelle in rules.yaml)
    headlineClose: (groups: string, n: number) => `Fast gleich oft ${groups}, ${n} Mal.`,
    // Gleichstand: zwei Zusammensetzungen klar getrennt, in der Reihenfolge der Zeichen (Supervision BT2)
    headlineTie: (names: string[], n: number, counted: number) =>
      `${['', '', 'Zwei', 'Drei', 'Vier'][names.length] ?? names.length} Muster gleich oft, je ${n} von ${counted} Mal: ${names[0]}.${names
        .slice(1)
        .map((x) => ` Ebenso ${x}.`)
        .join('')}`,
    headlineBelow: (counted: number, min: number, provisional: boolean) =>
      `${provisional ? 'Bisher ' : ''}${counted} gezählte Abstimmungen. Unter ${min} gezählten Abstimmungen nur Anzahlen, keine Anteile.`,
    headlineNone: 'Noch keine gezählte Abstimmung.',
    // Eine Zusammensetzung ausserhalb der Muster kam mindestens so oft vor (patterns.other.maxCount)
    headlineAmong: (k: number, groups: string, n: number, counted: number) =>
      `Von den ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} häufigsten Mustern der Legislatur kam ${groups} am häufigsten vor: ${n} von ${counted} Mal.`,
    topBusiness: (label: string, n: number, counted: number) => `Die meisten Abstimmungen hatte ${label}: ${n} von ${counted}.`,
    topBusinessTied: (labels: string, n: number, counted: number) => `Die meisten Abstimmungen hatten ${labels}: je ${n} von ${counted}.`,
    counted: 'gezählte Abstimmungen',
    countedNote: (total: number, near: number, tie: number) =>
      [
        `Von ${total} Abstimmungen.`,
        near ? (near === 1 ? '1 war fast einstimmig und zählt nicht.' : `${near} waren fast einstimmig und zählen nicht.`) : '',
        tie ? (tie === 1 ? '1 endete mit Stimmengleichheit und zählt nicht.' : `${tie} endeten mit Stimmengleichheit und zählen nicht.`) : '',
      ]
        .filter(Boolean)
        .join(' '),
    cross: 'lagerübergreifend',
    crossNote: 'Zur Mehrheit gehörten Fraktionen aus beiden Lagern.',
    coverage: (k: number) => (k === 1 ? 'folgen dem häufigsten Muster' : `folgen den ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Mustern`),
    coverageNote: (n: number, k: number) =>
      `Die übrigen ${n === 1 ? '1 Abstimmung verteilt sich' : `${n} Abstimmungen verteilen sich`} auf ${k === 1 ? '1 weitere Zusammensetzung' : `${k} weitere Zusammensetzungen`}.`,
    belowNote: (min: number) => `Unter ${min} gezählten Abstimmungen nur Anzahlen, keine Anteile.`,
    of: (n: number, counted: number) => `${n} von ${counted}`,
    // Abschnitt «Die Fraktionen» vor den weiteren Links (Tafel IARat, 11.12.2026)
    groupsTitle: 'Die Fraktionen',
    groupsSub: 'Wie stimmte eine Fraktion über die ganze Legislatur, mit wem bildete sie Mehrheiten?',
    groupsSubSession: 'Geschlossenheit und Übereinstimmung jeder Fraktion in dieser Session.',
    nextTitle: 'Weiter',
    allVotes: 'Alle Abstimmungen',
    workshopShort: 'Werkstatt für Fachleute',
    hallAria: (groups: string) => `Halbrund des Rats, gefüllt die Sitze von ${groups}`,
  },
  // Massstab (7.12.2026, 15:13): Band aus den früheren abgeschlossenen Sessionen derselben
  // Legislatur, Sondersessionen inbegriffen. Laufende Session «bisher … vorläufig». Ohne Band keine Einordnung.
  // Kopf der Sessionsbilanz als Folien (PLAN M3.10). Zahlen und Namen nur als Parameter.
  deck: {
    core: 'Mehrheiten bilden sich von Geschäft zu Geschäft.',
    roledesc: 'Folien',
    steps: 'Aussagen dieser Session',
    stepsLeg: 'Aussagen dieser Legislatur',
    // Legislatur: Balken aller Sessionen (perSession), Spanne der abgeschlossenen aus dem Export (scale)
    legWord: 'Session für Session',
    legRange: (range: string) => `${range} je Session`,
    // closedOnly: Die Spanne (scale) gilt nur für die abgeschlossenen Sessionen, die Balken zeigen auch die vorläufige
    legCaption: (n: number, closedOnly: boolean) =>
      `${n === 1 ? 'Balken: die eine Session der Legislatur' : `Balken: die ${n} Sessionen der Legislatur, älteste links`}${closedOnly ? '. Spanne ohne die vorläufige Session' : ''}`,
    goTo: (i: number, n: number, title: string) => `Aussage ${i} von ${n}: ${title}`,
    step: (i: number, n: number) => `${i} / ${n}`,
    back: 'Zurück',
    next: 'Weiter',
    toPatterns: (k: number) => (k === 1 ? 'Zum häufigsten Muster' : `Zu den ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Mustern`),
    shortFirst: 'Häufigste Mehrheit',
    shortSecond: 'Zweite Mehrheit',
    shortThird: 'Dritte Mehrheit',
    shortTie: 'Ebenso häufige Mehrheit',
    shortCross: 'Über die Lager hinweg',
    first: (g: string, n: number, counted: number) => `Am häufigsten bildeten ${g} die Mehrheit: ${n} von ${counted} Mal.`,
    // Gleichstand auf Platz 1: t = Zahl der übrigen gleichauf liegenden Muster
    tiedFirst: (g: string, n: number, counted: number, t: number) =>
      `Am häufigsten bildeten ${g} die Mehrheit, gleichauf mit ${t === 1 ? 'einem weiteren Muster' : `${['', '', 'zwei', 'drei'][t] ?? t} weiteren Mustern`}: ${n} von ${counted} Mal.`,
    close: (g: string, n: number, counted: number) => `Fast gleich oft bildeten ${g} die Mehrheit: ${n} von ${counted} Mal.`,
    second: (g: string, n: number, counted: number) => `Am zweithäufigsten bildeten ${g} die Mehrheit: ${n} von ${counted} Mal.`,
    tie: (g: string, n: number, counted: number) => `Ebenso oft bildeten ${g} die Mehrheit: ${n} von ${counted} Mal.`,
    also: (g: string, n: number, counted: number) => `Ebenfalls bildeten ${g} die Mehrheit: ${n} von ${counted} Mal.`,
    cross: (c: number, counted: number) => `Bei ${c} von ${counted} Abstimmungen gehörten Fraktionen aus beiden Lagern zur Mehrheit.`,
    // Lager ohne Etikett (A34); das Zentrum der Achse steht nie im Satz (11.12.2026)
    camps: (a: string, b: string, legislature: boolean) =>
      `Lager dieser ${legislature ? 'Legislatur' : 'Session'}: ${a} auf der einen Seite, ${b} auf der anderen.`,
    ofA: (counted: number) => `von ${counted}`,
    ofB: 'Abstimmungen',
    glyphCap: 'Oben in der Mehrheit, unten die übrigen',
    legOn: 'mit dieser Mehrheit',
    legOff: 'mit einer anderen Mehrheit',
    legCross: 'über die Lager hinweg',
    legOne: 'aus einem Lager',
    // Wort neben der Kleingrafik, nur aus scale.position; «bisher» während der Session
    within: (provisional: boolean) => `${provisional ? 'bisher ' : ''}wie früher`,
    above: (provisional: boolean) => `${provisional ? 'bisher ' : ''}höher als früher`,
    below: (provisional: boolean) => `${provisional ? 'bisher ' : ''}tiefer als früher`,
    none: 'Noch kein Vergleich',
    range: (a: string, b: string) => `früher ${a} bis ${b}`,
    current: (v: string) => `diese Session ${v}`,
    // k aus source.rules.scale.min_sessions, als Zahlwort
    noneDetail: (k: number) =>
      k === 1 ? 'Vergleich ab einer früheren Session' : `Vergleich ab ${['', '', 'zwei', 'drei', 'vier', 'fünf', 'sechs', 'sieben', 'acht', 'neun', 'zehn'][k] ?? k} früheren Sessionen`,
    caption: (prev: boolean): string => (prev ? 'Balken: Sessionen der Vorlegislatur' : 'Balken: frühere Sessionen dieser Legislatur'),
    topLabel: 'zum selben Geschäft',
    eachOf: (n: number, counted: number) => `je ${n} von ${counted}`,
    stepOf: (i: number, n: number) => `Aussage ${i} von ${n}`,
  },
  scale: {
    range: (a: string, b: string) => `${a} bis ${b}`,
    // Vorlegislatur (scale.basis previous_legislature): «… als in jeder Session der Vorlegislatur» (Supervision, Prüfung PR 87)
    within: (range: string, prev: boolean) =>
      prev ? `Im Rahmen der Sessionen der Vorlegislatur (${range}).` : `Im Rahmen der früheren abgeschlossenen Sessionen dieser Legislatur (${range}).`,
    above: (range: string, prev: boolean) =>
      prev ? `Höher als in jeder Session der Vorlegislatur (${range}).` : `Höher als in jeder früheren abgeschlossenen Session dieser Legislatur (${range}).`,
    below: (range: string, prev: boolean) =>
      prev ? `Tiefer als in jeder Session der Vorlegislatur (${range}).` : `Tiefer als in jeder früheren abgeschlossenen Session dieser Legislatur (${range}).`,
    withinProvisional: (range: string, prev: boolean) =>
      `${prev ? `Bisher im Rahmen der Sessionen der Vorlegislatur (${range}).` : `Bisher im Rahmen der abgeschlossenen Sessionen dieser Legislatur (${range}).`} Vorläufig, bis die Session endet.`,
    aboveProvisional: (range: string, prev: boolean) =>
      `${prev ? `Bisher höher als in jeder Session der Vorlegislatur (${range}).` : `Bisher höher als in jeder abgeschlossenen Session dieser Legislatur (${range}).`} Vorläufig, bis die Session endet.`,
    belowProvisional: (range: string, prev: boolean) =>
      `${prev ? `Bisher tiefer als in jeder Session der Vorlegislatur (${range}).` : `Bisher tiefer als in jeder abgeschlossenen Session dieser Legislatur (${range}).`} Vorläufig, bis die Session endet.`,
    // Kurzform neben dem Anteil in den Musterzeilen (Supervision BT1): das Band enthält nur frühere Sessionen
    rangeNote: (range: string, prev: boolean, provisional: boolean) =>
      prev ? `Vorlegislatur ${range}` : provisional ? `abgeschlossene Sessionen ${range}` : `früher ${range}`,
  },
  patterns: {
    title: (k: number) => (k === 1 ? 'Das häufigste Muster in dieser Session' : `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster in dieser Session`),
    sub: 'Antippen hebt die Abstimmungen in den Geschäften und im Ablauf hervor.',
    // Unterzeile der Ratsseite (Tafel DSRat)
    subCounted: (n: number) => `Oben die Fraktionen der Mehrheit, unten die übrigen. ${n === 1 ? '1 gezählte Abstimmung' : `${n} gezählte Abstimmungen`}.`,
    bandNote: (prev: boolean): string => (prev ? 'Band: Sessionen der Vorlegislatur, Punkt: diese Session.' : 'Band: frühere Sessionen dieser Legislatur, Punkt: diese Session.'),
    howTo: 'So lesen',
    toMethodPatterns: 'Muster in der Methode',
    toMethodScale: 'So entsteht das Band',
    howToText:
      'Oben die Fraktionen, die zusammen die Mehrheit bildeten, unten die übrigen: dagegen, gespalten oder abwesend. Die Muster sind die häufigsten Mehrheiten der ganzen Legislatur. Das graue Band zeigt, wie oft ein Muster in den früheren abgeschlossenen Sessionen vorkam, der Punkt diese Session.',
    colPattern: 'Mehrheit / übrige',
    colCount: 'Anzahl',
    colShare: 'Anteil, Band früherer Sessionen',
    colShareOnly: 'Anteil',
    others: (groups: string) => `nicht in der Mehrheit: ${groups}`,
    othersNone: 'alle Fraktionen in der Mehrheit',
    // Unterzeile, wenn der Name die fehlenden Fraktionen nennt («Alle ausser SVP»)
    members: (groups: string) => `in der Mehrheit: ${groups}`,
    of: (counted: number) => `von ${counted}`,
    rowAria: (groups: string, n: number, counted: number, kind: string) => `${groups} bildeten die Mehrheit: ${n} von ${counted} Mal${kind ? `, ${kind}` : ''}.`,
    other: (n: number, k: number) =>
      `Übrige: ${n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`} in ${k === 1 ? '1 weiteren Zusammensetzung' : `${k} weiteren Zusammensetzungen`}.`,
    selected: (groups: string) => `Hervorgehoben: ${groups}`,
    clearLabel: 'Hervorhebung aufheben',
    clear: 'Aufheben',
    group: 'Muster wählen',
  },
  cards: {
    closed: 'Mit Schlussabstimmung (letzte Abstimmung des Rats über einen Entwurf).',
    title: 'Entscheide nach Geschäft',
    intro: (n: number) =>
      n === 1 ? '1 Geschäft mit gezählten Abstimmungen.' : `${n} Geschäfte mit gezählten Abstimmungen, die mit den meisten Abstimmungen zuerst.`,
    counted: (n: number) => (n === 1 ? '1 gezählte Abstimmung' : `${n} gezählte Abstimmungen`),
    selected: (hit: number, n: number) => `Dieses Muster: ${hit} von ${n}`,
    other: (n: number) => `übrige ${n}`,
    patternCount: (groups: string, n: number) => `${groups}: ${n}`,
    allVotes: (n: number) => `Alle ${n} Abstimmungen`,
    toVote: 'Zur Abstimmung',
    showAll: (n: number) => `Alle ${n} Geschäfte zeigen`,
    introOrder: 'Geschäfte mit den meisten gezählten Abstimmungen zuerst. Der Balken zeigt, welches Muster wie oft die Mehrheit bildete.',
    showAllCounted: (n: number) => `Alle ${n} Geschäfte mit gezählten Abstimmungen`,
    showFewer: 'Weniger zeigen',
    notCounted: (n: number) => (n === 1 ? '1 weiteres Geschäft ohne gezählte Abstimmung' : `${n} weitere Geschäfte ohne gezählte Abstimmung`),
    notCountedWhy: 'Fast einstimmig oder mit Stimmengleichheit, darum nicht gezählt.',
    countedOf: (n: number, all: number) => `${n} gezählte von ${all}`,
    legendLabel: 'Farben der Muster',
    legendOther: 'übrige',
  },
  // Marke «neu»: Abstimmungen seit dem letzten Besuch dieses Rats und dieser Session
  seen: {
    mark: 'neu',
    since: 'seit dem letzten Besuch',
    flowNote: 'Punkt oben rechts: neu seit dem letzten Besuch',
  },
  flow: {
    title: 'Ablauf',
    intro: 'Jedes Kästchen ist eine Abstimmung, in der Reihenfolge des Rats. Antippen zeigt das Geschäft.',
    legendCross: 'lagerübergreifend',
    legendOne: 'ein Lager',
    legendUndetermined: 'nicht zuzuordnen',
    legendFiltered: 'nicht gezählt (fast einstimmig oder Stimmengleichheit)',
    legendFinal: 'Punkt: Schlussabstimmung, die letzte Abstimmung des Rats über diesen Entwurf',
    legendLabel: 'Legende',
    day: (n: number) => `Sitzungstag ${n}`,
    aria: 'Ablauf der Session: jede Abstimmung ein Kästchen, eine Zeile pro Sitzungstag',
    runAria: (label: string, n: number) => `${label}: ${n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`}`,
  },
  workshopTeaser: {
    kicker: 'Für Fachleute',
    title: 'Werkstatt: alle Kennzahlen dieser Session prüfen',
    titleLeg: 'Werkstatt: alle Kennzahlen dieser Legislatur prüfen',
    text: 'Nach Abstimmungsart, mit anderen Definitionen des Zentrums, Übereinstimmung der Fraktionspaare, Achse und Geschlossenheit.',
    cta: 'Zur Werkstatt',
  },
  workshop: {
    title: 'Werkstatt',
    intro: (status: string, counted: number) =>
      `Alle Zahlen hinter der Seite des Rats, zum Nachprüfen und Zitieren. Jede Grafik beantwortet eine Frage. ${status}, ${counted} gezählte Abstimmungen.`,
    question: (i: number) => `Frage ${i}`,
    toc: 'Fragen',
    robustNav: (value: string) => `Wie robust ist ${value}?`,
    robustTitle: (value: string) => `Wie robust ist «${value} lagerübergreifend»?`,
    robustIntro: (center: string, counted: number) =>
      `Die Zahl hängt davon ab, welche Fraktion als Zentrum gilt (heute ${center}). Hier dieselben ${counted} Abstimmungen mit anderen Definitionen des Zentrums und anderen Schwellen. Die geltende Regel ist gefüllt.`,
    byTypeNav: 'Nach Abstimmungsart',
    byTypeTitle: 'Ist es bei allen Arten gleich?',
    byTypeIntro: (min: number) => `Jede Abstimmung zählt gleich. Hier aufgeschlüsselt nach Art. Unter ${min} gezählten Abstimmungen nur Anzahlen, keine Anteile.`,
    perBusinessNav: 'Geschäfte gleich gewichtet',
    perBusinessTitle: 'Zählt jedes Geschäft gleich?',
    perBusinessIntro: (min: number) =>
      `Lange Debatten haben viele Abstimmungen. Darum rechnen wir den Anteil auch so, dass jedes Geschäft gleich viel zählt. Einen Anteil gibt es erst ab ${min} Geschäften.`,
    perBusinessValue: (businesses: number, share: string | null) =>
      share ? `${businesses} Geschäfte, davon ${share} lagerübergreifend, jedes Geschäft gleich gewichtet.` : `${businesses} Geschäfte, zu wenige für einen Anteil.`,
    perBusinessWithout: (n: number) => (n ? ` ${n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`} ohne Geschäft zählen dabei nicht.` : ''),
    pairsNav: 'Fraktionspaare',
    pairsTitle: 'Welche Fraktionen stimmen wie oft gleich?',
    axisNav: 'Achse und Zentrum',
    axisTitle: 'Wo liegt das Zentrum der Achse?',
    cohesionNav: 'Geschlossenheit',
    cohesionTitle: 'Wie geschlossen stimmten die Fraktionen?',
    calculatorNav: 'Mehrheitsrechner',
    calculatorTitle: 'Wie oft standen ausgewählte Fraktionen gemeinsam bei der Mehrheit?',
    scaleTitle: 'Im Vergleich mit früheren Sessionen',
    scaleTitleLeg: 'Je Session dieser Legislatur',
    scaleSession: (range: string, median: string) => `Spannweite ${range}, Median ${median}.`,
    scalePosition: (position: 'within' | 'above' | 'below', provisional: boolean) =>
      `${provisional ? 'Bisher liegt' : 'Diese Zahl liegt'} ${{ within: 'im Rahmen', above: 'höher als in jeder dieser Sessionen', below: 'tiefer als in jeder dieser Sessionen' }[position]}.`,
    scaleLeg: (n: number, range: string, median: string) => `${n === 1 ? 'Die abgeschlossene Session' : `Die ${n} abgeschlossenen Sessionen`} dieser Legislatur: ${range}, Median ${median}.`,
    certainty: 'Wie sicher Achse und Zentrum sind, zeigt eine Nachrechnung mit Stichproben aus den Abstimmungen.',
    dataNav: 'Daten und Regeln',
    dataKicker: 'Daten und Regeln',
    dataTitle: 'Selbst nachrechnen',
    dataExport: 'Export dieser Session',
    dataExportText: (file: string) => `${file}, alle Abstimmungen mit Fraktionspositionen.`,
    dataExportTextLeg: (file: string) => `${file}, alle Abstimmungen der Legislatur in Kurzform, mit den Fraktionen der Mehrheit.`,
    download: 'Herunterladen',
    rules: (v: string) => `Regeln ${v}`,
    rulesText: 'Schwellen und Definitionen, versioniert.',
    toMethod: 'Methode',
    toData: 'Daten',
    snapshot: (id: string) => `Rohdaten ${id}`,
    snapshotText: 'Unveränderte Daten der Parlamentsdienste, aus denen alle Zahlen gerechnet sind.',
    back: 'Zur Bilanz',
    excluded: (items: string) => `Nicht ausgewertet, weil unter der Mindestgrösse: ${items}.`,
  },
  // Intro für den ersten Besuch in sieben Tafeln (A61, 11.12.2026): je ein Satz und ein Bild, beide Räte gleichwertig.
  // Zahlen kommen nur als Platzhalter aus den Exporten, nie fest im Text.
  intro: {
    label: 'Kurze Einführung',
    open: 'Einführung ansehen',
    skip: 'Intro überspringen',
    go: 'Los geht’s',
    toHome: 'Zur Startseite',
    again: 'Nochmals ansehen',
    back: 'Zurück',
    next: 'Weiter',
    step: (i: number, n: number) => `${i} / ${n}`,
    steps: 'Schritte',
    goTo: (i: number, n: number, title: string) => `Schritt ${i} von ${n}: ${title}`,
    // Ein Satz pro Tafel (Wortbausteine, Abschnitt 2; «beschliessen», weil die Räte Gesetze
    // beschliessen, entworfen werden sie meist vom Bundesrat, BV Art. 156 Abs. 2)
    sentence: {
      chambers: 'Zwei Räte beschliessen die Gesetze der Schweiz.',
      trip: 'Ein Gesetz muss durch beide Räte.',
      alone: 'Keine Fraktion hat allein mehr als die Hälfte der Sitze.',
      blocks: 'Im Parlament gibt es keine festen Mehrheiten.',
      mix: 'Mehrheiten bilden sich von Geschäft zu Geschäft.',
      rows: (brand: string) => `${brand} zeigt, wer mit wem stimmte.`,
      go: 'Jetzt selbst ansehen.',
    },
    seatsUnit: (n: number): string => (n === 1 ? 'Sitz' : 'Sitze'),
    dotKey: 'Ein Punkt = ein Sitz',
    half: (need: number) => `mehr als die Hälfte: ${need}`,
    trip: {
      start: 'Vorlage',
      law: 'Gesetz',
      diff: 'hin und her, bis beide einig sind',
      both: 'Beide stimmen zu',
    },
    schema: 'Schema, vereinfacht. Beginnen kann der Nationalrat oder der Ständerat.',
    // k fehlt, wenn die Räte verschieden viele Mehrheiten zeigen (Gleichstand auf Platz drei)
    mixCap: (k: number | null, legislature: number) =>
      `Die ${k ? `${['', '', 'zwei', 'drei'][k] ?? k} ` : ''}häufigsten Mehrheiten der ${legislature}. Legislatur`,
    legOn: 'in der Mehrheit',
    legOff: 'die übrigen',
    yes: 'Ja',
    no: 'Nein',
    patKey: 'Beispiel einer Abstimmung: oben die Mehrheit',
    patNote: 'Schema, vereinfacht: So zeichnet Politmap jede Abstimmung.',
    calc: 'Mehrheitsrechner in der Werkstatt',
    // Fusszeile: Stand und Quelle der gezeigten Zahlen
    inText: (session: string) => session,
    seatsNote: (session: string) => `Sitze: Stand ${session}.`,
    votesNote: (legislature: number, until: string | null, provisional: boolean) =>
      `Abstimmungen der ${legislature}. Legislatur${until ? ` bis ${until}` : ''}${provisional ? ' (vorläufig)' : ''}.`,
    dayOf: (day: string, council: string) => `${day} (${council})`,
    source: (name: string) => `Quelle: ${name}`,
    aria: {
      halls: (nr: number, sr: number) => `Halbrunde: Nationalrat mit ${nr} Sitzen, Ständerat mit ${sr} Sitzen. Ein Punkt pro Sitz.`,
      trip: 'Schema: Eine Vorlage geht durch den Nationalrat und den Ständerat, hin und her, bis beide zustimmen. Dann ist sie ein Gesetz.',
      bars: (parts: string) => `Sitze pro Fraktion. ${parts}`,
      barsC: (council: string, total: number, need: number, list: string) => `${council}, ${total} Sitze, mehr als die Hälfte: ${need}. ${list}.`,
      blocks: (parts: string) => `Halbrunde, jede Fraktion als eigener Block mit Abstand. ${parts}`,
      blocksC: (council: string, list: string) => `${council}: ${list}.`,
      mix: (cap: string, parts: string) => `${cap}, gefüllt in der Mehrheit, blass die übrigen. ${parts}`,
      mixC: (council: string, list: string) => `${council}: ${list}`,
      pat: (parts: string) =>
        `Schema einer Abstimmung: Die Sitze jedes Rats werden zu einem Kästchen pro Fraktion über einer Linie. Wer Nein sagt, rückt unter die Linie. ${parts}`,
      patC: (council: string, yes: string, no: string) => `${council}: Ja ${yes}; Nein ${no}.`,
    },
    // Häppchen und Startseite (viz/Nugget.tsx, NuggetPlaces.tsx)
    caption: (council: string, seats: number) => `${council} · ${seats} Sitze`,
    seatsAsOf: (session: string) => `Sitze: Stand ${session}`,
  },
  // Bedienung und Bildbeschriftungen der Häppchen (viz/Nugget.tsx); Frage, Titel, Text und Fundstelle
  // stehen in m.nuggets (Inhaltsdatei). Zahlen nur als Parameter aus den Daten.
  nugget: {
    kicker: 'Kurz erklärt',
    replay: 'Nochmals abspielen',
    close: 'Schliessen',
    other: 'ohne ausgewertete Fraktion',
    fraktion: {
      figure: (halls: string) =>
        `Halbrunde, ein Punkt pro Sitz, gefärbt nach Fraktion in fester Folge, grau die Sitze ohne ausgewertete Fraktion. ${halls}`,
      hall: (council: string, total: number, groups: string, rest: number) =>
        `${council}, ${total} Sitze: ${groups}${rest ? `, ohne ausgewertete Fraktion ${rest}` : ''}.`,
    },
    mehrheit: {
      all: 'Viele stimmen mit',
      some: 'Einige fehlen oder enthalten sich',
      passed: 'mehr Ja als Nein: angenommen',
      half: 'Hälfte der Sitze',
      yes: 'Ja',
      no: 'Nein',
      out: 'fehlt oder enthält sich',
      schema: 'Schema, keine echte Abstimmung',
      inCouncil: { NR: 'im Nationalrat', SR: 'im Ständerat' },
      figure: (total: number, inCouncil: string) =>
        `Schema zweier Abstimmungen ${inCouncil}, keine echten Abstimmungen: zwei Reihen mit je ${total} Punkten, einer pro Sitz. Oben stimmen viele mit: mehr Ja als Nein, angenommen. Unten fehlen einige oder enthalten sich: weniger Ja als die Hälfte der Sitze, aber mehr Ja als Nein, ebenfalls angenommen.`,
    },
    raete: {
      byPopulation: 'Sitze nach Bevölkerung',
      perCanton: 'zwei Sitze pro Kanton, einige einen',
      law: 'Gesetz',
      figure: (nr: number, sr: number) =>
        `Halbrunde von Nationalrat (${nr} Sitze) und Ständerat (${sr} Sitze), ein Punkt pro Sitz. Eine Vorlage geht zwischen den Räten hin und her. Erst wenn beide dem gleichen Text zustimmen, verabschiedet das Parlament das Gesetz.`,
    },
    reise: {
      commission: 'Kommission',
      commissionSub: 'berät vor',
      entry: 'Eintreten',
      articles: 'Artikel und Anträge',
      articlesSub: 'viele Abstimmungen',
      whole: 'Gesamtabstimmung',
      diff: 'Differenzen',
      diffSub: 'hin und her',
      final: 'Schlussabstimmung',
      finalSub: 'in beiden Räten',
      referendum: 'Referendum möglich',
      keyVote: 'Abstimmung',
      keyOutside: 'nicht in den Abstimmungsdaten',
      note: 'Schema für ein Gesetz, oft über mehrere Sessionen; andere Geschäfte haben einen anderen Weg. Hier beginnt der Nationalrat, es kann auch der Ständerat sein.',
      figure:
        'Schema der Reise einer Vorlage durch beide Räte, keine echten Daten. Zwei gleich starke Spuren, links der Nationalrat, rechts der Ständerat. Im ersten Rat berät zuerst eine Kommission vor, dann entscheidet der Rat über das Eintreten, stimmt über viele Artikel und Anträge ab und am Ende in der Gesamtabstimmung über das Ganze. Danach macht der andere Rat dasselbe. Bei Differenzen geht die Vorlage hin und her, bis sich die Räte einigen. In der Schlussabstimmung stimmen beide Räte zu, dann entsteht das Gesetz. Danach ist ein Referendum möglich.',
    },
    differenzen: {
      round: (n: number) => `${n}. Beratung`,
      openOnly: 'nur offene Punkte',
      conference: 'Einigungskonferenz',
      both: 'beide sagen Ja',
      note: 'Schema. Einig werden können die Räte schon früher. Hier beginnt der Nationalrat, es kann auch der Ständerat sein.',
      figure:
        'Schema: Eine Vorlage geht zwischen Nationalrat und Ständerat bis zu dreimal hin und her, ab der zweiten Beratung nur mit den offenen Punkten. Danach sucht eine Einigungskonferenz aus beiden Räten eine Lösung, der beide Räte zustimmen müssen.',
    },
    schluss: {
      twice: 'zweimal Ja',
      once: 'ein Nein',
      passed: 'beschlossen',
      failed: 'nicht zustande gekommen',
      note: 'Schema, keine echte Abstimmung. Das Nein kann aus jedem der beiden Räte kommen.',
      figurePassed: 'Nationalrat Ja, Ständerat Ja: beschlossen',
      figureFailed: 'Nationalrat Nein, Ständerat Ja: nicht zustande gekommen',
    },
    vorstoss: {
      motion: 'Motion',
      postulat: 'Postulat',
      one: 'ein Rat genügt',
      mandate: 'Auftrag',
      study: 'Prüfauftrag',
      government: 'Bundesrat',
      acts: 'handelt',
      reports: 'berichtet',
      note: 'Schema.',
      figure:
        'Schema: Eine Motion braucht in der Regel das Ja beider Räte und gibt dem Bundesrat einen Auftrag. Ein Postulat braucht das Ja eines Rats und gibt ihm einen Prüfauftrag.',
    },
    kommission: {
      commission: 'Kommission',
      confidential: 'vertraulich',
      majority: 'Antrag der Mehrheit',
      minority: 'Minderheitsantrag',
      note: 'Schema, keine echte Abstimmung.',
      figure: (nr: number, sr: number, nKom: number, sKom: number) =>
        `Links das Halbrund des Nationalrats mit ${nr} Sitzen, rechts das des Ständerats mit ${sr} Sitzen, ein Punkt pro Sitz. Aus jedem Rat setzen sich einige Mitglieder an einen eigenen Tisch: eine Kommission, im Nationalrat mit ${nKom}, im Ständerat mit ${sKom} Mitgliedern. Sie berät vertraulich. Am Tisch teilt sich die Runde in eine grössere und eine kleinere Gruppe. Daraus entstehen zwei Anträge, der Antrag der Mehrheit und ein Minderheitsantrag. Jede Kommission gibt ihre beiden Anträge an ihren eigenen Rat zurück.`,
    },
    session: {
      ordinary: 'ordentliche Session',
      special: 'Sondersession',
      // alle gezeigten Sondersessionen betreffen nur einen Rat (Streifen beider Räte)
      specialOnly: { NR: 'Sondersession, nur Nationalrat', SR: 'Sondersession, nur Ständerat' },
      prepare: 'Kommissionen bereiten vor',
      note: {
        NR: (range: string) => `Sessionen des Nationalrats, ${range}`,
        SR: (range: string) => `Sessionen des Ständerats, ${range}`,
        both: (range: string) => `Sessionen beider Räte, ${range}`,
      },
      // Zeitraum steht in der Notiz direkt darunter (note), darum nicht in der Bildbeschreibung
      // only: Rat, den alle gezeigten Sondersessionen allein betreffen
      figure: (list: string, shown: string, special: boolean, both: boolean, only: string | null) =>
        `Zeitstreifen${both ? ' beider Räte' : ''}, ein Balken pro Session in ihrer echten Dauer${special ? `, Sondersessionen${only ? ` (nur ${only})` : ''} niedriger gezeichnet` : ''}: ${list}. Hervorgehoben: ${shown}. Dazwischen liegen Wochen ohne Session, in denen die Kommissionen die Geschäfte vorbereiten.`,
    },
    geschlossen: {
      head: 'Eine Fraktion, drei Abstimmungen',
      note: 'Schema, keine echte Abstimmung.',
      // «Schema, keine echte Abstimmung» steht in der Notiz darunter (note)
      figure: (n: number, dev: number, half: number) =>
        `Dieselbe Fraktion mit ${n} Mitgliedern in drei Abstimmungen, ein Punkt pro Mitglied, gefüllt Ja, hohl Nein. Links stimmen alle Ja: ohne abweichende Stimme. In der Mitte stimmen ${dev} Nein, die übrigen Ja: mit Abweichungen. Rechts stimmen je ${half} Ja und Nein: gespalten, die Fraktion hat keine gemeinsame Position.`,
    },
    legislatur: {
      election: 'Wahl',
      nextElection: 'nächste Wahl',
      latest: 'zuletzt ausgewertet',
      open: 'noch offen',
      both: 'Beide Räte',
      note: (council: string, final: boolean) => `${council}: ausgewertete Sessionen dieser Legislatur${final ? '' : ', ohne künftige'}.`,
      figure: (num: number, y0: number, y1: number, n: number, special: number, latest: string, both: boolean) =>
        `Zeitachse der ${num}. Legislatur${both ? ' beider Räte' : ''} von der Wahl ${y0} bis zur nächsten Wahl ${y1}. Bisher ausgewertet: ${n === 1 ? 'eine Session' : `${n} Sessionen`}${special ? `, davon ${special === 1 ? 'eine Sondersession' : `${special} Sondersessionen`}` : ''}, je als Kästchen an ihrem Datum. Zuletzt ausgewertet: ${latest}. Die Zeit bis zur nächsten Wahl ist gestrichelt, ohne künftige Sessionen.`,
      figureFinal: (num: number, y0: number, y1: number, n: number, special: number, both: boolean) =>
        `Zeitachse der abgeschlossenen ${num}. Legislatur${both ? ' beider Räte' : ''} von der Wahl ${y0} bis zur nächsten Wahl ${y1}, durchgezogen bis zum Ende. ${n ? `Ausgewertet: ${n === 1 ? 'eine Session' : `${n} Sessionen`}${special ? `, davon ${special === 1 ? 'eine Sondersession' : `${special} Sondersessionen`}` : ''}, je als Kästchen an ihrem Datum.` : 'Keine Session ausgewertet.'}`,
      figureEmpty: (num: number, y0: number, y1: number, both: boolean) =>
        `Zeitachse der ${num}. Legislatur${both ? ' beider Räte' : ''} von der Wahl ${y0} bis zur nächsten Wahl ${y1}. Noch keine Session ausgewertet; die ganze Zeit bis zur nächsten Wahl ist gestrichelt.`,
    },
  },
  // Häppchen neben Grafiken (content/seiten/nuggets.json), nach id: m.nuggets.fraktion.question
  get nuggets() {
    return nuggetsById(nuggetTexts.items)
  },
  home: {
    get title() {
      return homeTexts.title
    },
    // Startseite als Wegweiser (12.12.2026): Knopf a.home-cta zur Session beider Räte
    toSession: (title: string) => `Zur Bilanz der ${title}`,
    // Satz im Hero hinter dem Anteil bzw. «x von y»: das häufigste Muster der neusten Session des Rats im Halbrund
    // tied: Zusatz bei Gleichstand auf Platz 1 (sessionPage.majTied, wie im Kopf der Session)
    heroLead: (share: boolean, council: string, session: string, provisional: boolean, groups: string, tied: string | null) =>
      `${share ? 'der ' : ''}gezählten Abstimmungen im ${council} in der ${session}${provisional ? ', bisher' : ''}: ${groups} gemeinsam in der Mehrheit${tied ? `, ${tied}` : ''}.`,
    // Ohne Muster im Kopf der Session (ältere Daten): Kernzahl der neusten Session
    latestCross: (session: string) => `der gezählten Abstimmungen lagerübergreifend, ${session}`,
    latestCounted: (session: string) => `gezählte Abstimmungen, ${session}`,
    hemi: {
      legend: 'Fraktionen',
      aria: (council: string, seats: number) =>
        `${council}: Halbrund mit den ${seats} Sitzen der ausgewerteten Fraktionen. Gefüllt die Fraktionen der gezeigten Mehrheit, umrandet die übrigen.`,
      inMajority: 'Gemeinsam in der Mehrheit',
      shareLabel: 'der gezählten Abstimmungen',
      pause: 'Anhalten',
      play: 'Abspielen',
      pick: 'Rat wählen',
      dot: (council: string, label: string) => `${council}: ${label}`,
      live: (council: string, label: string, share: string) => `${council}: ${label}, ${share} der gezählten Abstimmungen.`,
      seatsAsOf: (council: string, session: string) => `${council} · Sitze in der ${session}`,
      // Laufende Session: bis zum letzten Sitzungstag mit Daten
      until: (council: string, session: string, day: string) => `${council} · ${session}, bis ${day}`,
    },
    // Hinweis «Session läuft» unter dem Hero (Freigabe 12.12.2026), nur solange die neuste Session
    // vorläufig ist (lib/live.ts). Woche wie sessionPage.stateWeek, Tage aus dem Export.
    live: {
      aria: 'Laufende Session',
      running: (session: string) => `Die ${session} läuft.`,
      runningIn: {
        NR: (session: string) => `Im Nationalrat läuft die ${session}.`,
        SR: (session: string) => `Im Ständerat läuft die ${session}.`,
      },
      weekUntil: (week: string, end: string) => `${week}, bis ${end}.`,
      until: (day: string, n: number | null) => `Ausgewertet bis ${n == null ? day : `Sitzungstag ${n} (${day})`}, die Zahlen ändern sich noch.`,
      // Je Rat ein anderer letzter Sitzungstag: beide Tage, ohne Nummer
      untilEach: (days: { council: 'NR' | 'SR'; day: string }[]) =>
        `Ausgewertet bis ${days.map((d) => `${d.day} im ${d.council === 'NR' ? 'Nationalrat' : 'Ständerat'}`).join(' und ')}, die Zahlen ändern sich noch.`,
      cta: 'Zur Session-Übersicht',
    },
    // Rat am Schalter darunter (A54, 11.12.2026), darum ohne Rat im Titel
    patternsTitle: (k: number, since: string) => `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} häufigsten Mehrheiten seit ${since}`,
    // Kam eine übrige Zusammensetzung gleich oft vor wie das letzte Muster (other.maxCount), nicht «häufigsten»
    patternsTitleNeutral: (k: number, since: string) => `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster seit ${since}`,
    patternsSub: (share: string, counted: number, since: string, k: number) =>
      `Bei ${share} der ${counted} gezählten Abstimmungen seit ${since} bildete eines dieser ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster die Mehrheit.`,
    barsNote: (n: number, min: number, last: string, provisional: boolean) =>
      `Balken: Anteil pro Session, ${n} Sessionen, gleiche Skala in allen Karten. Dunkel: ${last}${provisional ? ', vorläufig' : ''}. Gestrichelt: unter ${min} gezählten Abstimmungen, kein Anteil.`,
    barTitle: (session: string, share: string | null, count: number, counted: number, provisional: boolean) => {
      const s = provisional ? `${session}, vorläufig` : session
      return share ? `${s}: ${share} (${count} von ${counted})` : `${s}: ${count} von ${counted}, zu wenige für einen Anteil`
    },
    barsAria: (n: number) => `Anteil pro Session, ${n} Sessionen`,
    // Achse unter den Balken: Jahreszeit und Jahr aus dem Startdatum, sonst nur das Jahr
    axis: { winter: (y: number) => `Winter ${y}`, spring: (y: number) => `Frühjahr ${y}`, summer: (y: number) => `Sommer ${y}`, autumn: (y: number) => `Herbst ${y}` },
    toReport: 'Zur Bilanz',
    seatsAsOf: (session: string) => `Sitzverteilung in der ${session}`,
    // Seite der Mehrheit (Regeln 0.13.0): Seiten nur nach ihren Fraktionen, ohne Etikett (A34), ohne Zentrum.
    // «mehr mit: Grüne, SP und GLP» mit Doppelpunkt, weil die Namen aus dem Export ungebeugt bleiben.
    sidesTitle: (since: string) => `Seit ${since}: Welche Seite war öfter bei der Mehrheit?`,
    // sides: Fraktionen nur, wenn die Seiten in allen gezeigten Räten gleich sind, sonst stehen sie nur auf
    // den Karten; both: zwei Karten
    sidesSub: (sides: { left: string; right: string } | null, both: boolean) =>
      `Gezählt wird, ob bei der Mehrheit anteilig mehr Sitze der einen Seite stehen als der anderen${
        sides ? `: ${sides.left} auf der einen, ${sides.right} auf der anderen.` : `. Welche Fraktionen zu einer Seite gehören, steht auf der Karte${both ? ' des Rats' : ''}.`
      }${both ? ' Beide Räte gleich gerechnet.' : ''}`,
    sidesCounted: (n: number, since: string) => `${n} gezählte Abstimmungen seit ${since}`,
    sideMore: (groups: string) => `mehr mit: ${groups}`,
    sideEven: (count: number, share: string | null) => `Ausgeglichen: ${count} ${count === 1 ? 'Abstimmung' : 'Abstimmungen'}${share ? ` (${share})` : ''}`,
    // Einheit neben der grossen Zahl, wenn es keinen Anteil gibt (unter der Mindestzahl)
    sideUnit: (count: number): string => (count === 1 ? 'Abstimmung' : 'Abstimmungen'),
    sideValue: (count: number, share: string | null) => `${count} ${count === 1 ? 'Abstimmung' : 'Abstimmungen'}${share ? ` (${share})` : ''}`,
    sidesAria: (council: string, left: string, leftValue: string, even: string, right: string, rightValue: string) =>
      `${council}. Mehr mit: ${left}, ${leftValue}. Ausgeglichen: ${even}. Mehr mit: ${right}, ${rightValue}.`,
    // council: Rückfall auf die Legislatur eines Rats, wenn die Datei beider Räte fehlt
    sidesToLeg: (k: number | null, neutral: boolean, council: string | null) =>
      `Die ${k ? `${['', '', 'zwei', 'drei', 'vier'][k] ?? k} ` : ''}${neutral ? 'Muster' : 'häufigsten Mehrheiten'} ${council ? `im ${council}, Session für Session` : 'je Rat in der Bilanz der Legislatur'}`,
    // Absprünge: Bilanzen und Abstimmungen
    goTitle: 'Bilanzen und Abstimmungen',
    goBoth: 'Bilanz · beide Räte',
    goOne: (council: string) => council,
    goSessionText: 'Die häufigsten Themen und Mehrheiten beider Räte, am Ende der Session die Beschlüsse.',
    goSession: 'Zur Session',
    goLegText: (since: string, k: number | null, neutral: boolean, council: string | null) =>
      `Seit ${since}: die ${k ? `${['', '', 'zwei', 'drei', 'vier'][k] ?? k} ` : ''}${neutral ? 'Muster' : 'häufigsten Mehrheiten'} ${council ? `im ${council}` : 'je Rat'} und wie oft sie Session für Session vorkamen.`,
    goLeg: 'Zur Legislatur',
    goVotes: 'Abstimmungen',
    goVotesTitle: 'Alle Abstimmungen der Session',
    // Neuste Session der Räte verschieden: je Rat die eigene Session
    goVotesTitleEach: 'Alle Abstimmungen der neusten Session je Rat',
    goVotesTextEach: (counts: { council: string; n: number; session: string; provisional: boolean }[]) =>
      `${counts.map((c) => `${c.n} im ${c.council} in der ${c.session}${c.provisional ? ' (bisher)' : ''}`).join(' und ')}, nach Sitzungstag und Geschäft, mit Suche.`,
    goVotesText: (counts: { council: string; n: number }[], provisional: boolean) =>
      counts.length
        ? `${provisional ? 'Bisher ' : ''}${counts.map((c) => `${c.n} im ${c.council}`).join(' und ')}, nach Sitzungstag und Geschäft, mit Suche.`
        : 'Nach Sitzungstag und Geschäft, mit Suche.',
    goVotesOf: (session: string) => `, Abstimmungen der ${session}`,
    oneSeats: (group: string, seats: number, more: boolean, majority: number): string =>
      more ? `${group}: ${seats} Sitze, mehr als die Hälfte.` : `${group}: ${seats} Sitze, weniger als die Hälfte. Mehr als die Hälfte wären ${majority}.`,
    get principlesTitle() {
      return homeTexts.principlesTitle
    },
    get principles() {
      return homeTexts.principles
    },
  },
  // Startseite
  homeRd: {
    claim: 'Wer im Parlament mit wem Mehrheiten bildet',
    together: 'gemeinsam in der Mehrheit',
    // Zeitraum der Zahlen im Hero: Session (laufend «bisher») oder Legislatur
    scopeSession: (title: string, provisional: boolean) => `${title}${provisional ? ', bisher' : ''}`,
    scopeLeg: (leg: string, since: string) => `${leg} · seit ${since}`,
    toLegislature: 'Zur Bilanz der Legislatur',
    decidedTitle: 'Entschieden in dieser Session',
    lastDecidedTitle: 'Zuletzt entschieden',
    decidedKick: (title: string, done: boolean) => `${title} · beide Räte${done ? ' · abgeschlossen' : ''}`,
    decidedSubVotes: 'Entscheide nach Abstimmung, die umstrittensten zuerst. Schlussabstimmungen und amtliche Beschlüsse folgen am Ende der Session.',
    decidedSubFinals: 'Erlasse in der Schlussabstimmung, die umstrittensten zuerst.',
    allBusinesses: 'Alle Geschäfte der Session',
    allFinals: (title: string) => `Alle Schlussabstimmungen der ${title}`,
    outcome: { accepted: 'Angenommen', rejected: 'Abgelehnt', undetermined: 'Stimmengleichheit' },
    against: (groups: string) => `Dagegen: ${groups}`,
    for: (groups: string) => `Dafür: ${groups}`,
    sidesTitle: 'Welche Seite war öfter bei der Mehrheit?',
    since: (since: string) => `Seit ${since}`,
    principlesTitle: 'Was Politmap zeigt',
  },
  legislature: {
    sessionsN: (n: number): string => (n === 1 ? 'Session' : 'Sessionen'),
    since: (from: string) => `seit ${from}`,
    span: (from: string, to: string) => `${from} bis ${to}`,
    patternsTitle: (k: number) => (k === 1 ? 'Das Muster, Session für Session' : `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster, Session für Session`),
    patternsSub: 'Anteil der gezählten Abstimmungen pro Session, gleiche Skala in allen Zeilen. Die grosse Zahl ist der Anteil über die ganze Legislatur.',
    legShare: 'Legislatur',
    dark: (session: string, provisional: boolean) => `Dunkel: ${session}${provisional ? ', vorläufig' : ''}.`,
    dashed: (min: number) => `Gestrichelt: unter ${min} gezählten Abstimmungen, kein Anteil.`,
    crossTitle: 'Lagerübergreifend pro Session',
    crossSub: (share: string, count: number, counted: number) =>
      `Anteil der Mehrheiten mit Fraktionen aus beiden Lagern. Die gestrichelte Linie zeigt den Wert der ganzen Legislatur, ${share} (${count} von ${counted} gezählten Abstimmungen).`,
    crossRange: (range: string) => `Spannweite der abgeschlossenen Sessionen: ${range}. Jede Session vergleicht nur mit den früheren abgeschlossenen Sessionen.`,
    barTitle: (session: string, share: string | null, count: number, counted: number, provisional: boolean) => {
      const s = provisional ? `${session}, vorläufig` : session
      return share ? `${s}: ${share} (${count} von ${counted})` : `${s}: ${count} von ${counted}, zu wenige für einen Anteil`
    },
    topicsTitle: 'Nach Themenfeld',
    topicsSub: 'Gezählte Abstimmungen pro Themenfeld, in fester Reihenfolge. Eine Abstimmung kann zu mehreren Feldern gehören.',
    topicRow: (label: string, n: number) => `${label}: ${n} gezählte Abstimmungen`,
    pairsTitle: 'Fraktionspaare',
    pairsSub: 'Wie oft zwei Fraktionen gleich stimmten, über die ganze Legislatur.',
    toGroup: 'Eine Fraktion im Detail',
    unityTitle: 'Geschlossenheit',
    unitySub: 'Wie oft alle Anwesenden einer Fraktion gleich stimmten, über die ganze Legislatur.',
    loading: 'Die Auswertung der Legislatur wird geladen …',
  },
  group: {
    kicker: (council: string, period: string) => `${council} · ${period}`,
    periodBoth: (leg: string, session: string) => `${leg} und ${session}`,
    pick: 'Fraktion wählen',
    seats: (seats: number, total: number) => `${seats} von ${total} Sitzen`,
    agreeTitle: 'Übereinstimmung mit den anderen Fraktionen',
    agreeSub: (session: string | null) =>
      session
        ? `Anteil der gezählten Abstimmungen mit derselben Position. Balken: ganze Legislatur. Punkt: ${session}. Feste Reihenfolge, keine Rangliste.`
        : 'Anteil der gezählten Abstimmungen mit derselben Position über die ganze Legislatur. Feste Reihenfolge, keine Rangliste.',
    agreeRow: (other: string, leg: string, session: string | null) => (session ? `${other}: Legislatur ${leg}, Session ${session}` : `${other}: Legislatur ${leg}`),
    legShort: 'Legislatur',
    sessionShort: 'Session',
    unityTitle: 'Geschlossenheit',
    unitySub: 'Gezählte Abstimmungen, in denen alle Anwesenden der Fraktion gleich stimmten (ohne abweichende Stimme).',
    sessionLabel: (session: string, provisional: boolean) => `${session}${provisional ? ', vorläufig' : ''}`,
    unityNote: 'Abweichende Stimmen werden nur gezählt, nie einzelnen Personen zugeordnet.',
    patternsTitle: 'In welchen Mustern sie dabei ist',
    patternsSub: (k: number) => `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster der Legislatur, oben die Fraktionen der Mehrheit.`,
    inMajority: 'in der Mehrheit',
    notInMajority: 'nicht in der Mehrheit',
    note: 'Politmap wertet nur Fraktionen aus, nie einzelne Ratsmitglieder. Wie oft eine Fraktion bei der Mehrheit war, zeigen wir bewusst nicht: Die Zahl würde als Rangliste gelesen.',
    notFound: 'Diese Fraktion gibt es in dieser Auswertung nicht.',
    toLegislature: (leg: string) => `Zur Übersicht der ${leg}`,
    agreeTitleWith: (abbr: string) => `Mit wem stimmte die Fraktion ${abbr} gleich?`,
    hallAria: (abbr: string, seats: number, total: number) => `Halbrund des Rats, gefüllt die ${seats} von ${total} Sitzen der Fraktion ${abbr}`,
    otherGroup: 'Andere Fraktion',
  },
  footer: {
    nav: 'Über das Projekt',
    privacy: 'Datenschutz',
    pilot: 'Politmap ist ein Pilot. Prüfungen und Verbesserungen setzen wir laufend um.',
    // Quellenzeile (Kom-Konzept «Datenstand»): «abgerufen» nur hier, auf der Seite Daten und in Downloads
    source: (name: string, date: string, rules: string) =>
      `Quelle: ${name} · abgerufen ${date} Uhr. Eigene Auswertung, keine amtliche Publikation. Regeln Version ${rules}.`,
    sourceShort: (name: string, date: string) => `Quelle: ${name} · abgerufen ${date} Uhr. Eigene Auswertung, keine amtliche Publikation.`,
    snapshot: (id: string) => `Rohdaten ${id}.`,
  },
  // Session beider Räte (/de/5216/, 11.12.2026) und Geschäft über Räte und Sessionen (/de/business/…/)
  sessionPage: {
    kicker: (from: string, to: string) => `Bilanz · beide Räte · ${from} bis ${to}`,
    businesses: (n: number) => (n === 1 ? `${n} Geschäft` : `${n} Geschäfte`),
    lead: (total: string, nr: number, sr: number, both: number) =>
      `Nationalrat und Ständerat haben über ${total} abgestimmt: ${nr} im Nationalrat, ${sr} im Ständerat, ${both} davon in beiden.`,
    leadOne: (council: string, total: string) => `Der ${council} hat über ${total} abgestimmt.`,
    loading: 'Die Session wird geladen …',
    missing: 'Für diese Session gibt es noch keine Übersicht beider Räte.',
    missingTitle: 'Keine Übersicht zu dieser Session',
    // Tafel IASession (11.12.2026): drei Aussagen, Beschlüsse, Themen, Räte. Zahlen nur als Parameter.
    statsTitle: 'Die Session in drei Aussagen',
    finalsLabel: 'Schlussabstimmungen',
    erlasse: (n: number) => (n === 1 ? '1 Erlass' : `${n} Erlasse`),
    finalsIn: { NR: (n: number) => `${n} im Nationalrat`, SR: (n: number) => `${n} im Ständerat` },
    finalsNote: (perCouncil: string) => `in der Schlussabstimmung, ${perCouncil}.`,
    finalsOpposed: (n: number) =>
      n === 0 ? 'Bei keinem stimmte eine Fraktion dagegen.' : `Gefüllt: Bei ${n} stimmte mindestens eine Fraktion dagegen.`,
    finalsAria: (n: number, opposed: number) => `${n} Erlasse in der Schlussabstimmung, bei ${opposed} stimmte mindestens eine Fraktion dagegen`,
    finalsNone: 'Bisher keine Schlussabstimmung in dieser Session.',
    stateLabel: 'Stand der Session',
    stateWeek: (n: number, w: number) => `Woche ${n} von ${w}`,
    stateAria: (n: number, w: number) => `${n} von ${w} Sessionswochen begonnen`,
    stateFirst: {
      NR: (v: number, d: number | null) => `${v} ${v === 1 ? 'Abstimmung' : 'Abstimmungen'} im Nationalrat${d == null ? '' : ` an ${d} ${d === 1 ? 'Sitzungstag' : 'Sitzungstagen'}`}`,
      SR: (v: number, d: number | null) => `${v} ${v === 1 ? 'Abstimmung' : 'Abstimmungen'} im Ständerat${d == null ? '' : ` an ${d} ${d === 1 ? 'Sitzungstag' : 'Sitzungstagen'}`}`,
    },
    stateNext: {
      NR: (v: number, d: number | null) => `${v} im Nationalrat${d == null ? '' : ` an ${d}`}`,
      SR: (v: number, d: number | null) => `${v} im Ständerat${d == null ? '' : ` an ${d}`}`,
    },
    stateVotes: (parts: string) => `Bisher ${parts}.`,
    stateEnd: (day: string, finals: boolean) => `Die Session endet am ${day}${finals ? ' mit den Schlussabstimmungen' : ''}.`,
    mostLabel: 'Am meisten abgestimmt',
    mostCounted: (one: boolean): string => (one ? 'gezählte Abstimmung.' : 'gezählte Abstimmungen.'),
    mostIn: { NR: 'Im Nationalrat zu', SR: 'Im Ständerat zu', both: 'Im Nationalrat und im Ständerat zu' },
    mostInNext: { NR: 'im Nationalrat zu', SR: 'im Ständerat zu' },
    mostTied: (n: number) => (n === 1 ? 'und zu einem weiteren Geschäft gleich oft' : `und zu ${n} weiteren Geschäften gleich oft`),
    mostNone: 'Noch keine gezählte Abstimmung.',
    majLabel: 'Häufigste Mehrheit',
    majValue: 'Wer mit wem',
    majIn: { NR: (n: number, c: number) => `im Nationalrat bei ${n} von ${c}`, SR: (n: number, c: number) => `im Ständerat bei ${n} von ${c}` },
    majNote: (parts: string) => `${parts} gezählten Abstimmungen.`,
    majTied: (t: number) => (t === 1 ? 'gleichauf mit einem weiteren Muster' : `gleichauf mit ${t} weiteren Mustern`),
    majAmong: 'unter den häufigsten Mustern der Legislatur; eine andere Zusammensetzung kam mindestens so oft vor',
    majNone: 'Noch keine gezählte Abstimmung in einem Muster.',
    majTogether: (n: number, c: number) => ({ before: 'gemeinsam bei der Mehrheit in ', strong: `${n} von ${c}`, after: ' gezählten Abstimmungen' }),
    finalsTitle: 'Was das Parlament beschlossen hat',
    finalsSub: 'Erlasse in der Schlussabstimmung beider Räte, die knappsten zuerst. Der Balken zeigt den Anteil Ja.',
    finalsEmpty:
      'In dieser Session gibt es bisher keine Schlussabstimmung. Die Räte stimmen in der Regel am letzten Tag der Session über die bereinigten Erlasse ab.',
    result: (yes: number, no: number) => `${yes} : ${no}`,
    resultSpoken: (yes: number, no: number) => `${yes} Ja, ${no} Nein`,
    majorityGroups: (g: string) => `Mehrheit: ${g}`,
    against: (g: string) => `Dagegen: ${g}`,
    noneAgainst: 'Keine Fraktion dagegen',
    for: (g: string) => `Dafür: ${g}`,
    noneFor: 'Keine Fraktion dafür',
    split: (g: string) => `Geteilt: ${g}`,
    abstain: (g: string) => `Enthalten: ${g}`,
    tie: 'Stimmengleichheit',
    noFinal: 'keine eigene Schlussabstimmung in den Daten',
    outcomeIn: {
      accepted: { NR: 'angenommen im Nationalrat', SR: 'angenommen im Ständerat', both: 'angenommen in beiden Räten' },
      rejected: { NR: 'abgelehnt im Nationalrat', SR: 'abgelehnt im Ständerat', both: 'abgelehnt in beiden Räten' },
      undetermined: { NR: 'Stimmengleichheit im Nationalrat', SR: 'Stimmengleichheit im Ständerat', both: 'Stimmengleichheit in beiden Räten' },
    },
    toBusiness: 'Zum Geschäft',
    // Tafel DSSession (15.12.2026): Status-Chips, Knöpfe unter den Beschlüssen und Themen
    finalsChip: 'Beschlossen',
    opposedText: (n: number) => (n === 0 ? 'Bei keinem stimmte eine Fraktion dagegen.' : `Bei ${n} stimmte mindestens eine Fraktion dagegen.`),
    status: { accepted: 'Angenommen', rejected: 'Abgelehnt', undetermined: 'Stimmengleichheit' },
    allBusinesses: (n: number) => (n === 1 ? 'Das Geschäft der Session' : `Alle ${n} Geschäfte der Session`),
    allTopics: (n: number) => (n === 1 ? 'Das Thema und seine Geschäfte' : `Alle ${n} Themen und ihre Geschäfte`),
    yesShare: 'Anteil Ja',
    showAll: (n: number) => `Alle ${n} Erlasse zeigen`,
    showFewer: 'Weniger zeigen',
    topicsTitle: 'Die häufigsten Themen',
    topicsSub: (n: number, both: boolean) =>
      `Anzahl Geschäfte mit Abstimmung${both ? ', beide Räte zusammen' : ''}: ${n} in dieser Session. Ein Geschäft kann zu mehreren Themen gehören, die Zahlen ergeben zusammen deshalb mehr.`,
    councilsTitle: 'Zu den Räten',
    councilsSub: 'Mehrheiten bilden sich von Geschäft zu Geschäft. Die Seite jedes Rats zeigt, welche.',
    councilMeta: (counted: number, businesses: number) =>
      `${counted === 1 ? '1 gezählte Abstimmung' : `${counted} gezählte Abstimmungen`} zu ${businesses === 1 ? '1 Geschäft' : `${businesses} Geschäften`}`,
    toCouncilCta: { NR: (s: string) => `Zum Nationalrat · ${s}`, SR: (s: string) => `Zum Ständerat · ${s}` },
  },
  // Legislatur beider Räte (/de/leg52/, Tafel StandLegislaturBeide, 12.12.2026). Zahlen nur als Parameter.
  legBoth: {
    kicker: (from: string, to: string) => `Legislatur · beide Räte · ${from} bis ${to}`,
    // Vorläufig: data.end ist nur das Ende der laufenden Session, darum nur der Beginn
    kickerSince: (from: string) => `Legislatur · beide Räte · seit ${from}`,
    // Kopf der Legislatur beider Räte (Tafel DSLegislatur): Monat und Jahr
    bilanzKicker: (from: string, to: string) => `Bilanz · beide Räte · ${from} bis ${to}`,
    bilanzKickerSince: (from: string) => `Bilanz · beide Räte · seit ${from}`,
    lead: (total: string, nr: number, sr: number, both: number) =>
      `Nationalrat und Ständerat haben in dieser Legislatur über ${total} abgestimmt: ${nr} im Nationalrat, ${sr} im Ständerat, ${both} davon in beiden.`,
    leadOne: (council: string, total: string) => `Der ${council} hat in dieser Legislatur über ${total} abgestimmt.`,
    sessions: (n: number, running: boolean) => (running ? `${n} ${n === 1 ? 'Session, sie läuft noch' : 'Sessionen, die letzte läuft noch'}` : n === 1 ? `${n} Session` : `${n} Sessionen`),
    loading: 'Die Legislatur wird geladen …',
    missing: 'Für diese Legislatur gibt es noch keine Übersicht beider Räte.',
    missingTitle: 'Keine Übersicht zu dieser Legislatur',
    statsTitle: 'Die Legislatur in drei Aussagen',
    colsNote: 'Eine Zeile pro Session.',
    colsNone: 'Strich: keine Schlussabstimmung.',
    colsRunning: 'Strich mit Lücken: Die Session läuft noch.',
    colsAria: (n: number, opposed: number, sessions: number) =>
      `${n} Erlasse in der Schlussabstimmung, ${sessions} ${sessions === 1 ? 'Zeile' : 'Zeilen'} für die Sessionen; bei ${opposed} stimmte mindestens eine Fraktion dagegen`,
    finalsNone: 'Bisher keine Schlussabstimmung in dieser Legislatur.',
    toSession: 'Zur Session',
    topicsSub: (n: number, both: boolean) =>
      `Anzahl Geschäfte mit Abstimmung${both ? ', beide Räte zusammen' : ''}: ${n} in dieser Legislatur. Ein Geschäft kann zu mehreren Themen gehören, die Zahlen ergeben zusammen deshalb mehr.`,
    councilsSub: 'Mehrheiten bilden sich von Geschäft zu Geschäft. Die Legislatur jedes Rats zeigt, welche, Session für Session.',
    toCouncilCta: { NR: 'Zur Legislatur des Nationalrats', SR: 'Zur Legislatur des Ständerats' },
    patternsTitle: (k: number) => (k === 1 ? 'Das häufigste Muster je Rat' : `Die ${['', '', 'zwei', 'drei', 'vier'][k] ?? k} Muster je Rat`),
    patternsSub: 'Die Muster sind je Rat die häufigsten Mehrheiten der Legislatur. Jeder Rat hat eigene Muster, die Farben gelten innerhalb seiner Karte.',
    councilCounted: (n: number, s: number) => `${n} gezählte Abstimmungen in ${s} ${s === 1 ? 'Session' : 'Sessionen'}`,
    heroOf: (n: number, counted: number) => `${n} von ${counted} gezählten Abstimmungen`,
    colsTitle: 'Session für Session',
    colsSub: (min: number) =>
      `Anteil der Muster an den gezählten Abstimmungen jeder Session. Schraffiert: vorläufig. Gestrichelt: unter ${min} gezählten Abstimmungen, kein Anteil. Zeigen, Antippen oder Tastatur blendet die Session ein.`,
    colsLabel: (council: string) => `${council}: Muster Session für Session`,
    colsPick: (names: string) => `Muster ${names} in den Säulen hervorheben`,
    tipCounted: (n: number, provisional: boolean) => `${provisional ? 'vorläufig · ' : ''}${n} gezählte Abstimmungen`,
    tipOther: 'übrige',
    close: 'Schliessen',
  },
  // Seiten Geschäft, Geschäfte, Abstimmung und Abstimmungen. Zahlen nur als Parameter aus den Daten.
  rd: {
    next: 'Weiter',
    aiUnreviewed: 'KI-Zusammenfassung, ungeprüft',
    aiReviewed: 'KI-Zusammenfassung, von Menschen geprüft',
    aiWritten: 'Von Menschen geschrieben',
    aiTranslatedReviewed: 'Von Menschen geschrieben, KI-Übersetzung von Menschen geprüft',
    aiTranslatedUnreviewed: 'Von Menschen geschrieben, KI-Übersetzung ungeprüft',
    aiOfficial: 'Massgebend ist der amtliche Text.',
    biz: {
      finalStep: 'Schlussabstimmung',
      // Schritte der Reise (viz/Reise.tsx)
      steps: 'Weg durch die Räte',
      bothCouncils: 'Beide Räte',
      cls: { agreed: 'Räte einig', difference: 'Räte uneins' },
      stepFinalOpen: 'Schlussabstimmung noch offen',
      stepAgain: 'Ist wieder am Zug',
      stepDifferences: (n: number) => `Räte uneins, ${n} Beratungen`,
      noDecision: 'Noch kein amtlicher Beschluss',
      crumb: 'Geschäfte',
      type: 'Typ',
      topics: 'Themen',
      curia: 'Curia Vista',
      rowMajority: (names: string) => `Mehrheit: ${names}`,
      rowRest: 'übrige Mehrheit',
      draft: (n: string) => `Vorlage ${n}`,
      loose: 'Abstimmungen ohne Angabe der Vorlage',
      allVotesRow: 'Abstimmungen',
      voteLink: (what: string) => `Zur Abstimmung: ${what}`,
      toVotes: (n: number, number: string) => (n === 1 ? `Die Abstimmung zu ${number}` : `Alle ${n} Abstimmungen zu ${number}`),
      moreTopic: (topic: string) => `Weitere Geschäfte zu ${topic}`,
      toSession: (s: string) => `Zur Bilanz der ${s}`,
    },
    list: {
      title: (s: string) => `Geschäfte der ${s}`,
      lead: (n: number, done: boolean) =>
        `${done ? 'In dieser Session' : 'Bisher'} ${n === 1 ? '1 Geschäft' : `${n} Geschäfte`} mit Abstimmung in Nationalrat und Ständerat. Ein Geschäft in beiden Räten zählt einmal.`,
      both: 'Beide Räte',
      search: 'In der Liste suchen',
      searchPlaceholder: 'Nummer, Titel',
      topic: 'Thema',
      order: 'Reihenfolge',
      orderMost: 'Meiste Abstimmungen',
      orderNew: 'Neuste',
      doneTitle: 'In dieser Session abgeschlossen',
      doneSub: 'Geschäfte mit Schlussabstimmung in beiden Räten.',
      doneNone: 'Noch keine Schlussabstimmung in beiden Räten.',
      lastDay: (day: string) => `Letzter Sessionstag: ${day}.`,
      openTitle: 'Weiter in Beratung',
      openSub: (most: boolean): string =>
        most
          ? 'Geschäfte mit den meisten Abstimmungen zuerst, beide Räte zusammen; umstellbar auf «Neuste». Jede Karte führt zum Geschäft.'
          : 'Geschäfte mit der jüngsten Abstimmung zuerst; umstellbar auf «Meiste Abstimmungen». Jede Karte führt zum Geschäft.',
      lastVoted: (day: string, time: string) => `zuletzt abgestimmt ${day}, ${time} Uhr`,
      noKey: 'noch keine Gesamtabstimmung',
      more: (n: number) => (n === 1 ? 'Ein weiteres Geschäft zeigen' : `Weitere ${n} Geschäfte zeigen`),
      none: 'Kein Geschäft passt zu dieser Auswahl.',
      shown: (n: number, total: number) => `${n} von ${total} Geschäften`,
      loading: 'Die Geschäfte werden geladen …',
      missing: 'Für diese Session gibt es noch keine Geschäftsliste.',
      topicsMore: (n: number) => `${n} weitere Themen`,
    },
    votes: {
      title: (council: string) => `Abstimmungen · ${council}`,
      lead: (n: number, days: number, done: boolean, newest: boolean) =>
        `${done ? 'In dieser Session' : 'Bisher'} ${n === 1 ? '1 Abstimmung' : `${n} Abstimmungen`} an ${days === 1 ? 'einem Sitzungstag' : `${days} Sitzungstagen`}, ${newest ? 'die neusten' : 'die ältesten'} zuerst.`,
    anyPattern: (k: number) => (k === 1 ? 'Das Muster' : `Eines der ${k} Muster`),
    allPatterns: 'Alle Mehrheiten',
      rest: 'übrige',
      byDay: 'Nach Sitzungstag',
      // Liste nach Sitzungstag (Tafel AbstimmungslisteNeu, 20.12.2026)
      dayMeta: (n: number, count: number, quiet: number) =>
        `Sitzungstag ${n} · ${count === 1 ? '1 Abstimmung' : `${count} Abstimmungen`}${quiet ? ` · ${quiet} fast einstimmig` : ''}`,
      dayMain: (ref: string, n: number) => `Vor allem ${ref} (${n} Abstimmungen)`,
      mixTitle: 'Wer in der Mehrheit war',
      mixItem: (n: number, names: string) => `${n}-mal ${names}`,
      mixRest: (n: number) => `${n} mit anderer Mehrheit`,
      allBut: (names: string) => `Alle ausser ${names}`,
      allGroups: 'Alle Fraktionen',
      blockFinal: 'Schlussabstimmungen',
      blockProposal: 'Vorstösse',
      blockOther: 'Weitere Abstimmungen',
      blockFinalHelp: 'Letzte Abstimmung über ein fertig beratenes Gesetz oder einen Beschluss.',
      blockProposalHelp: 'Motionen, Postulate, Petitionen und Initiativen: ob der Rat sie weiterverfolgt.',
      blockOtherHelp: 'Zu Geschäften mit nur einer Abstimmung an diesem Tag.',
      bizMeta: (type: string, n: number) => `${type ? `${type} · ` : ''}${n} Abstimmungen an diesem Tag`,
      keyHead: 'Die entscheidenden Abstimmungen',
      bizMore: (n: number, number: string) => `Alle ${n} weiteren Abstimmungen zu ${number}`,
      blockMore: (n: number) => `${n} weitere zeigen`,
      outAdopted: 'Angenommen',
      outRejected: 'Abgelehnt',
      outFollowed: 'Folge gegeben',
      outNotFollowed: 'Keine Folge',
      outYes: 'Ja setzt sich durch',
      outNo: 'Nein setzt sich durch',
      outTie: 'Gleichstand',
      outQualified: 'Ja verfehlt das nötige Mehr',
      yesMeant: (text: string) => `Ja hiess: ${text}`,
      yesWord: 'Ja',
      noWord: 'Nein',
      noteNear: 'Fast einstimmig · zählt nicht für die Muster',
      noteTie: 'Gleichstand · zählt nicht für die Muster',
      quiet: (n: number) => (n === 1 ? '1 fast einstimmig' : `${n} fast einstimmig`),
      quietShow: 'zeigen',
      draftLine: (n: string, title: string) => (title ? `Vorlage ${n}: ${title}` : `Vorlage ${n}`),
    },
    vote: {
      yesAdopt: 'Ja bedeutet Annahme, Nein bedeutet Ablehnung.',
      yesReject: 'Ja bedeutet Ablehnung, Nein bedeutet Annahme.',
      usualSub: 'Welche Fraktionen gemeinsam bei der Mehrheit standen, und wie oft diese Mehrheit vorkommt.',
      allOfBusiness: (number: string) => `Alle Abstimmungen zu ${number}`,
      next: 'Nächste Abstimmung',
      prev: 'Vorherige Abstimmung',
      councilSession: (council: string, s: string) => `${council} · ${s}`,
    },
    filter: {
      majority: (names: string) => `nur Abstimmungen, in denen genau ${names} bei der Mehrheit waren`,
      // names: «alle ausser SVP» (lib/majorityName.ts), schon genau
      majorityExcept: (names: string) => `nur Abstimmungen, in denen ${names} bei der Mehrheit waren`,
      counted: 'nur gezählte Abstimmungen',
      business: (number: string) => `nur Abstimmungen zu ${number}`,
      businessAny: 'nur Abstimmungen zu diesem Geschäft',
      unknown: 'Diese Fraktion gibt es in dieser Auswertung nicht',
      cross: 'nur gezählte Abstimmungen mit Fraktionen aus beiden Lagern bei der Mehrheit',
      unanimous: (abbr: string) => `nur gezählte Abstimmungen, in denen die Fraktion ${abbr} geschlossen stimmte`,
      toList: (n: number) => (n === 1 ? 'Diese Abstimmung in der Liste zeigen' : `Diese ${n} Abstimmungen in der Liste zeigen`),
      toListShare: (share: string) => `${share}: diese Abstimmungen in der Liste zeigen`,
      legStatus: (v: number, s: number, sTotal: number) => `${v === 1 ? '1 Abstimmung' : `${v} Abstimmungen`} in ${s} von ${sTotal} Sessionen`,
      legNone: 'Keine Abstimmung dieser Legislatur passt zu diesem Filter.',
      sessionCount: (n: number) => (n === 1 ? '1 passende Abstimmung' : `${n} passende Abstimmungen`),
    },
    newHere: {
      q: 'Neu hier?',
      link: 'Einführung ansehen',
      close: 'Hinweis schliessen',
      label: 'Hinweis für den ersten Besuch',
    },
    legList: {
      hitsStatus: (b: number, s: number, sTotal: number) => `${b === 1 ? '1 Geschäft' : `${b} Geschäfte`} in ${s} von ${sTotal} Sessionen`,
      title: (leg: string) => `Geschäfte der ${leg}`,
      lead: (n: number, done: boolean) =>
        `${done ? 'In dieser Legislatur' : 'Bisher'} ${n === 1 ? '1 Geschäft' : `${n} Geschäfte`} mit Abstimmung in Nationalrat und Ständerat, nach Session gegliedert. Jedes Geschäft zählt einmal und steht bei jeder Session, in der darüber abgestimmt wurde.`,
      // Beschreibung der Seite (≤ 160 Zeichen mit Stand, den das Vorrendern anhängt)
      description: (n: number, done: boolean) =>
        `${done ? 'In dieser Legislatur' : 'Bisher'} ${n === 1 ? '1 Geschäft' : `${n} Geschäfte`} mit Abstimmung in Nationalrat und Ständerat, nach Session gegliedert.`,
      count: (n: number) => (n === 1 ? '1 Geschäft' : `${n} Geschäfte`),
      toSession: (s: string) => `Geschäftsliste der ${s}`,
      bySession: 'Nach Session',
      bySessionSub: (most: boolean) =>
        `Neuste Session zuerst und offen; jede Session lädt beim Aufklappen. Innerhalb der Session ${most ? 'die Geschäfte mit den meisten Abstimmungen' : 'die zuletzt abgestimmten Geschäfte'} zuerst.`,
      loading: 'Die Geschäfte werden geladen …',
      missing: 'Für diese Legislatur gibt es noch keine Geschäftsliste.',
      toLeg: 'Alle Geschäfte der Legislatur',
    },
    topicAcc: {
      all: (n: number) => (n === 1 ? 'Das Geschäft zeigen' : `Alle ${n} Geschäfte`),
      finalsNone: 'In diesem Thema noch keine Schlussabstimmung in dieser Session.',
      finalsLabel: 'Schlussabstimmungen in diesem Thema',
    },
  },
  businessPage: {
    loading: 'Das Geschäft wird geladen …',
    missing: 'Dieses Geschäft kommt in den ausgewerteten Sessionen nicht vor.',
    missingTitle: 'Geschäft nicht gefunden',
    toHome: 'Zur Startseite',
    status: 'Status laut Parlamentsdiensten',
    votes: (n: number) => (n === 1 ? `${n} Abstimmung` : `${n} Abstimmungen`),
    journeyTitle: 'Weg und Abstimmungen',
    keyCounted: 'Abstimmung, gezählt',
    dot: (date: string, subject: string, outcome: string, result: string, filtered: boolean) =>
      `${date}: ${subject}, ${outcome}, ${result}${filtered ? ', nicht gezählt' : ''}`,
    finalsLabel: 'Schlussabstimmungen',
    author: 'Urheber',
    authorKind: { federal_council: 'Bundesrat', committee: 'Kommission', canton: 'Kanton', member: 'Ratsmitglied', other: 'Andere' },
    memberOf: { NR: 'Mitglied des Nationalrats', SR: 'Mitglied des Ständerats' },
    memberGroup: (g: string) => `Fraktion ${g}`,
    message: 'Botschaft des Bundesrats',
    report: 'Bericht im Bundesblatt',
    next: 'Weiter',
    toSession: 'Zur Session (beide Räte)',
    toCouncil: { NR: (s: string) => `Nationalrat · ${s}`, SR: (s: string) => `Ständerat · ${s}` },
  },
  // Session-Stories (Tafeln StoriesEinstieg, StoriesTag, StoriesQuer, 12.12.2026): feste Vorlagen nach
  // Bedingung (lib/stories.ts), Zahlen nur als Parameter. Wortlaut über cms.
  stories: {
    title: 'Im Bundeshaus entschieden',
    seen: 'gesehen',
    signWordInit: { yes: 'Folge gegeben', no: 'Keine Folge' },
    sofar: (done: boolean): string => (done ? 'Die ganze Session' : 'Bisher in dieser Session'),
    kick: {
      wholeDay: 'Der ganze Tag',
      sessionDecisions: (done: boolean): string => (done ? 'Entscheide der Session' : 'Entscheide bisher'),
    },
    dayKick: (session: string, day: number): string => `${session} · Sitzungstag ${day}`,
    overviewLine: (sofar: boolean, day: number, week: number, weeks: number, end: string): string =>
      `${sofar ? 'Bis Sitzungstag' : 'Sitzungstag'} ${day} · Woche ${week} von ${weeks} · bis ${end}`,
    overviewSentence: (day: string, councils: string[], past: boolean): string =>
      councils.length > 1 ? `Am ${day}, ${past ? 'tagten' : 'tagen'} Nationalrat und Ständerat.` : `Am ${day}, ${past ? 'tagte' : 'tagt'} der ${councils[0]}.`,
    // Name der Liste der Hauptentscheide im Auftakt des Tages (Zeilen: clip.headSmall und Kurzname)
    headlines: 'Entscheide des Tages',
    headlinePending: 'nach Abstimmung, amtlicher Beschluss folgt',
    notSitting: (past: boolean): string => (past ? 'tagte an diesem Tag nicht' : 'tagt heute nicht'),
    other: 'ohne ausgewertete Fraktion',
    president: 'Präsidium',
    // Satz zum Entscheid für Vorleser (lib/stories.ts, decisionSay): amtlich mit Rat, nach Abstimmung vorsichtig, nie «beschlossen»
    say: {
      // partial: das Geschäft hat mehrere Entwürfe, der Satz gilt nur für diese Vorlage
      // init: parlamentarische oder Standesinitiative («Folge geben» statt «zustimmen»)
      official: (council: string, cls: 'adopted' | 'agreed' | 'difference' | 'rejected', partial = false, init: 'parlInit' | 'cantonInit' | null = null): string =>
        init && (cls === 'adopted' || cls === 'rejected')
          ? `Der ${council} gibt der ${init === 'parlInit' ? 'parlamentarischen Initiative' : 'Standesinitiative'} ${cls === 'adopted' ? 'Folge' : 'keine Folge'}.`
          : cls === 'rejected'
          ? `Der ${council} lehnt ab.`
          : cls === 'difference'
            ? partial
              ? 'Bei dieser Vorlage sind sich die Räte noch nicht einig.'
              : 'Die Räte sind sich noch nicht einig.'
            : `Der ${council} stimmt zu.`,
      // label: amtlicher Typ (businessType.label) bei Vorstössen und Initiativen
      vote: (result: 'adopted' | 'rejected', via: 'overall' | 'final' | 'motion' | 'postulate' | 'parlInit' | 'cantonInit' | 'vote', label: string | null = null): string => {
        const w = result === 'adopted' ? 'angenommen' : 'abgelehnt'
        if (via === 'overall') return `In der Gesamtabstimmung ${w}.`
        if (via === 'final') return `In der Schlussabstimmung ${w}.`
        if (via === 'parlInit' || via === 'cantonInit')
          return `Der ${via === 'parlInit' ? 'parlamentarischen Initiative' : 'Standesinitiative'} wurde ${result === 'adopted' ? 'Folge' : 'keine Folge'} gegeben.`
        if (via !== 'vote' && label) return `${label} ${w}.`
        return `In der Abstimmung ${w}.`
      },
      pending: 'Amtlicher Beschluss folgt.',
    },
    toBusiness: 'Zum Geschäft',
    wholeDay: {
      title: (name: string): string => `Der ganze Tag: ${name}`,
      titleBoth: 'Der ganze Tag',
      votes: (n: number): string => `${n} ${n === 1 ? 'Abstimmung' : 'Abstimmungen'}`,
      debateDay: (n: number): string => `Beratungstag ${n}`,
      closest: (score: string, outcome: string): string => `Knappste Abstimmung: ${score}, ${outcome}`,
      boxAria: (council: string, votes: number, name: string): string => `${council}: ${votes} ${votes === 1 ? 'Abstimmung' : 'Abstimmungen'} zu ${name}`,
    },
    also: {
      title: 'Ebenfalls entschieden',
    },
    sessionList: {
      title: (done: boolean): string => (done ? 'Die wichtigsten Entscheide der Session' : 'Die wichtigsten Entscheide bisher'),
      // partial: Geschäft mit mehreren Entwürfen, der Stand gilt nur für diese Vorlage
      status: (sign: 'yes' | 'no' | 'agreed' | 'difference', council: string | null, day: string | null, partial: boolean, init: 'parlInit' | 'cantonInit' | null = null): string => {
        const what =
          init && (sign === 'yes' || sign === 'no')
            ? `${council ? `vom ${council} ` : ''}${sign === 'yes' ? 'Folge' : 'keine Folge'} gegeben`
            : sign === 'agreed'
            ? partial
              ? 'Räte sind sich bei dieser Vorlage einig'
              : 'Räte sind sich einig'
            : sign === 'difference'
              ? partial
                ? 'Räte bei dieser Vorlage noch nicht einig'
                : 'Räte noch nicht einig'
              : `${partial ? 'Vorlage ' : ''}${council ? `vom ${council} ` : ''}${sign === 'yes' ? 'angenommen' : 'abgelehnt'}`
        return day ? `Stand ${day}: ${what}` : what
      },
    },
    outcome: { accepted: 'angenommen', rejected: 'abgelehnt', undetermined: 'Stimmengleichheit' },
    scoreSep: ':',
    scoreAria: (yes: number, no: number, outcome: string): string => `${yes} Ja, ${no} Nein, ${outcome}`,
    scoreAriaReject: (yes: number, no: number, outcome: 'accepted' | 'rejected' | 'undetermined'): string =>
      `${yes} Ja für die Ablehnung, ${no} Nein, ${outcome === 'undetermined' ? 'Stimmengleichheit' : `Antrag auf Ablehnung ${outcome === 'accepted' ? 'angenommen' : 'abgelehnt'}`}`,
    // Klasse und Ergebnis passen ohne yesMeans nicht zusammen: nur die Stimmen
    scoreBare: (yes: number, no: number): string => `Abstimmung: ${yes} Ja, ${no} Nein`,
    // Listen, ebenso ohne passende Ja-Bedeutung: Stimmen mit Wort statt «20:13» (Review R14)
    scoreWords: { yes: (n: number): string => `${n} Ja`, no: (n: number): string => `${n} Nein` },
    // Fussnote zum Stern (Einordnung, Listen)
    starNote: 'nach Abstimmung, amtlicher Beschluss folgt',
    yes: 'Ja',
    no: 'Nein',
    abstain: 'Enthaltung',
    absent: 'ohne Stimme',
    // Unter dem Halbrund eines Entscheid-Clips, wenn die Sitze der Fraktionen nicht das ganze Ergebnis ergeben
    groupsOnly: (yes: number, no: number): string => `Sitze: nur Stimmen der Fraktionen (${yes} : ${no})`,
    hemiAria: (council: string, parts: string, other: number, president: number): string =>
      `${council}: ${parts}${other ? `; ${other} ohne ausgewertete Fraktion` : ''}${president ? '; Präsidium' : ''}`,
    groupVotes: (group: string, yes: number, no: number, abstain: number, absent: number): string =>
      `${group} ${yes} Ja, ${no} Nein${abstain ? `, ${abstain} Enthaltung${abstain === 1 ? '' : 'en'}` : ''}${absent ? `, ${absent} ohne Stimme` : ''}`,
    toSession: 'Zur Session',
    pattern: {
      plain: (done: boolean): string => (done ? 'Häufigste Mehrheit der Session' : 'Häufigste Mehrheit bisher'),
    },
    back: 'Zurück zu den Clips',
    councilShort: { NR: 'NR', SR: 'SR' },
    pause: 'Anhalten',
    close: 'Schliessen',
    prev: 'Vorheriger Clip',
    next: 'Nächster Clip',
    keys: { browse: 'blättern', space: 'Leertaste', pause: 'anhalten', esc: 'Esc', close: 'schliessen' },
    // Bühne der Clips (9:16): Zeile «Vorlage», Häufigste Mehrheit, Fuss mit Quelle, Schluss
    ig: {
      draft: 'Vorlage',
      matters: {
        top: (council: string): string => `Häufigste Mehrheit im ${council}`,
        // tied: Zusatz bei Gleichstand auf Platz 1 (sessionPage.majTied, wie im Kopf der Session)
        topLine: (groups: string, count: number, counted: number, share: string | null, tied: string | null): string =>
          `${groups}, ${count} von ${counted} gezählten Abstimmungen${share ? ` (${share})` : ''}${tied ? `, ${tied}` : ''}.`,
        compare: (dir: 'above' | 'below', basis: 'legislature' | 'previous_legislature', min: string, max: string): string =>
          `${dir === 'above' ? 'Häufiger' : 'Seltener'} als in jeder ${basis === 'legislature' ? 'früheren Session dieser Legislatur' : 'Session der Vorlegislatur'} (${min} bis ${max}).`,
        groupsAria: (side: string, others: string): string => `${side ? `Seite der Mehrheit: ${side}` : 'Keine Seite der Mehrheit'}${others ? `; übrige: ${others}` : ''}`,
      },
      // Fuss der Bühne. Der Tag heisst hier «Daten vom», nicht «Stand»: «Stand ‹Tag›» nennt auf der Bühne den
      // Zeitraum der Folge. Trennpunkt mit geschütztem Leerzeichen am Wort davor (kein Umbruch vor dem Punkt).
      source: (day: string): string => `Quelle: Parlamentsdienste\u00a0· Daten vom ${day}`,
      provisional: 'Vorläufig',
      site: 'politmap.ch',
      outro: {
        title: 'Wer mit wem?',
        lead: 'Weiter auf politmap.ch, nachprüfbar bis zur einzelnen Abstimmung:',
        session: 'Alle Entscheide und wer mit wem stimmte',
        business: 'Das Geschäft und jede Abstimmung dazu',
        list: 'Geschäfte der Session',
        listSub: 'Liste aller Vorlagen, mit Stand',
        method: 'So rechnen wir',
        methodSub: 'Methode, Daten und Quelle',
        note: 'Eigene Auswertung nach offenen Regeln, keine amtliche Publikation.',
      },
    },

    // Einstieg auf Startseite und Session-Seite: drei Poster (Tag, Woche, Session) und die Tafel aller Folgen
    weekOf: (n: number, m: number): string => `Woche ${n} von ${m}`,
    entry: {
      // list: die vorhandenen Folgen aus subPart, verbunden und mit grossem Anfang («Der Tag und die Session»)
      sub: (list: string): string => `${list} in kurzen Clips.`,
      subPart: { day: 'der Tag', week: 'die Woche', session: 'die Session' },
      review: (session: string): string => `Rückblick · ${session}`,
      lastDay: 'Letzter Sitzungstag',
      length: (n: number, sec: number): string => `${n} ${n === 1 ? 'Clip' : 'Clips'} · ${sec} Sek.`,
      posterName: (name: string, n: number, sec: number): string => `${name}: ${n} ${n === 1 ? 'Clip' : 'Clips'}, rund ${sec} Sekunden`,
      all: 'Alle Tage und Wochen',
      weekChip: (n: number): string => `Woche ${n}`,
    },
    // Feed (viz/stories/ClipFeed.tsx): Bedienung, Hinweise, Namen für Vorleser
    feed: {
      dialog: (name: string): string => `Clips: ${name}`,
      scope: 'Zeitraum',
      seg: { day: 'Tag', week: 'Woche', session: 'Session' },
      unavailable: 'Für diese Session noch nicht verfügbar',
      choose: 'Tag oder Woche wählen',
      prevDay: 'Vorheriger Tag',
      nextDay: 'Nächster Tag',
      prevWeek: 'Vorherige Woche',
      nextWeek: 'Nächste Woche',
      item: (name: string, n: number): string => `${name} · ${n} ${n === 1 ? 'Clip' : 'Clips'}`,
      count: (i: number, n: number): string => `${i} von ${n}`,
      goTo: (i: number, n: number, title: string): string => `Clip ${i} von ${n}: ${title}`,
      allClips: 'Alle Clips',
      resume: 'Weiter abspielen',
      replay: 'Nochmals abspielen',
      hintSwipe: 'Nach oben wischen für den nächsten Clip',
      about: 'Worum es geht',
      name: { overview: 'Überblick', outro: 'Mehr auf politmap.ch' },
    },
    // Clips (viz/stories/Clip.tsx): Ergebnis nur aus class, Stand und nächster Schritt nur aus den Feldern des
    // Exports. Keine wertenden Wörter ohne Feld im Export.
    clip: {
      result: { adopted: 'Angenommen', rejected: 'Abgelehnt', agreed: 'Räte einig', difference: 'Noch nicht einig' },
      resultShort: { adopted: 'angenommen', rejected: 'abgelehnt', agreed: 'Räte einig', difference: 'noch nicht einig' },
      // Kleine Zeile über dem Kurznamen; partial: mehrere Entwürfe, der Entscheid gilt nur für einen
      // council null: Schlussentscheid, der nicht einem Rat allein gehört
      headSmall: (council: string | null, word: string, partial: boolean): string => `${council ? `${council} · ` : ''}${word}${partial ? ' · eine Vorlage' : ''}`,
      nextTitle: 'Wie es weitergeht',
      statusTitle: (day: string): string => `Stand ${day}`,
      next: {
        otherCouncil: (other: string): string => `Geht an den ${other}.`,
        backToOther: (other: string): string => `Geht zurück an den ${other}.`,
        agreed: 'Beide Räte sind sich einig.',
      },
      nextShort: {
        otherCouncil: (other: string): string => `geht an den ${other}`,
        backToOther: (other: string): string => `geht zurück an den ${other}`,
      },
      // yes, no: Schlussabstimmung des Rats (nur bei einem Schlussentscheid der Folge)
      arc: { done: 'hat entschieden', earlier: 'hat schon entschieden', next: 'ist am Zug', voted: 'hat abgestimmt', yes: 'hat angenommen', no: 'hat abgelehnt' },
      sittingDays: (n: number): string => `${n} ${n === 1 ? 'Sitzungstag' : 'Sitzungstage'}`,
      // Wort neben der Zahl der Entscheide im Auftakt (nicht jede Zeile dazu trägt eine eigene Abstimmung)
      decided: (n: number): string => (n === 1 ? 'Entscheid' : 'Entscheide'),
      councilVotes: (council: string, n: number): string => `${council} · ${n} ${n === 1 ? 'Abstimmung' : 'Abstimmungen'}`,
      calendarAria: (days: number, weeks: number): string => `Kalender der Session: ${days} ${days === 1 ? 'Sitzungstag' : 'Sitzungstage'} in ${weeks} ${weeks === 1 ? 'Woche' : 'Wochen'}`,
      // Kalender der Session mit Wochenende (sieben Felder): Kurzform, sonst entry.weekChip
      weekShort: (n: number): string => `W${n}`,
      majoritySide: 'Auf der Seite der Mehrheit',
      // Ja hiess Ablehnung (yesMeans reject): nie «angenommen» neben der Ja-Zahl
      yesReject: 'Ja hiess hier: ablehnen',
      yesLabelReject: 'Ja (für die Ablehnung)',
      noLabelReject: 'Nein (gegen die Ablehnung)',
      effort: (n: number): string => `${n} ${n === 1 ? 'Abstimmung' : 'Abstimmungen'} an diesem Tag zu diesem Geschäft`,
      // Zeile über der Abstimmung eines Entscheid-Clips in Woche und Session, sobald das Ergebniswort nicht von
      // diesem Rat und Tag stammt (Stand am Ende des Zeitraums)
      voteOf: (council: string, day: string): string => `Abstimmung im ${council} · ${day}`,
      // tied: Zusatz bei Gleichstand auf Platz 1 (sessionPage.majTied)
      counted: (count: number, counted: number, share: string | null, tied: string | null): string =>
        `${count} von ${counted} gezählten Abstimmungen${share ? ` (${share})` : ''}${tied ? `, ${tied}` : ''}`,
      // Einmal unter «Häufigste Mehrheit»: warum dort weniger Abstimmungen stehen als im Auftakt (methode.md, «Filter»)
      countedNote: 'Gezählt: ohne fast einstimmige Abstimmungen und ohne Stimmengleichheit.',
      // Bundesbeschluss des Parlaments zu einer Volksinitiative (initiativeDecree): Beschlossen oder abgelehnt
      // wird die Abstimmungsempfehlung, nie die Initiative. Welche Empfehlung es ist, steht nicht in den Daten.
      decree: {
        result: { adopted: 'Empfehlung beschlossen', rejected: 'Empfehlung abgelehnt' },
        resultFinal: { adopted: 'Empfehlung endgültig beschlossen', rejected: 'Empfehlung endgültig abgelehnt' },
        // Zeile beim Namen, statt «Vorlage: …»
        label: 'Empfehlung des Parlaments zur Volksinitiative',
        note: 'Das Parlament gibt damit eine Abstimmungsempfehlung ab. Es entscheidet nicht über die Initiative selbst.',
        // Übrige Ergebniswörter («Räte einig», «noch offen») neben dem Namen der Initiative
        other: (word: string): string => `Empfehlung: ${word}`,
      },
      finals: {
        title: 'Endgültig beschlossen?',
        sub: 'Am Schluss stimmen beide Räte noch einmal ab.',
        // n: Anzahl, für die Mehrzahl in fr und it
        result: {
          adopted: (_n: number): string => 'endgültig angenommen',
          rejected: (_n: number): string => 'endgültig abgelehnt',
          pending: (_n: number): string => 'noch offen',
        },
        councilOpen: (short: string): string => `${short}: noch offen`,
        // Grosses Ergebniswort eines Entscheid-Clips, dessen Entwurf in den Schlussentscheiden der Folge steht
        resultBig: { adopted: 'Endgültig angenommen', rejected: 'Endgültig abgelehnt', pending: 'Noch offen' },
        // Stand eines offenen Schlussentscheids: Rat ohne Schlussabstimmung im Zeitraum
        openIn: (council: string): string => `Schlussabstimmung im ${council} noch offen.`,
        tilesAria: (a: number, r: number, p: number): string => `${a} endgültig angenommen, ${r} endgültig abgelehnt, ${p} noch offen`,
      },
      also: {
        count: (n: number): string => `${n} ${n === 1 ? 'weiterer Entscheid' : 'weitere Entscheide'}`,
        group: { adopted: 'Angenommen', rejected: 'Abgelehnt', open: 'Noch offen' },
        scroll: (n: number): string => `Alle ${n} Entscheide: in der Liste scrollen`,
        // Aufnahme-Ansicht (Video): scrollen geht dort nicht, der Hinweis nennt die Website
        site: (n: number): string => `Alle ${n} Entscheide auf politmap.ch`,
        // Handy, lange Liste: Wischen in der Liste scrollt nur sie
        swipe: 'Nächster Clip: über oder unter der Liste wischen',
        listAria: (n: number): string => `Liste: ${n} ${n === 1 ? 'Entscheid' : 'Entscheide'}`,
        // day: Folge eines Tages, sonst Woche oder Session
        complete: (day: boolean): string => `Aufgeführt sind alle Entscheide zu Geschäften, über die ${day ? 'an diesem Tag' : 'in diesem Zeitraum'} abgestimmt wurde.`,
      },
      context: 'Zur Einordnung',
      // Rat ohne Sitzungstag im Zeitraum (Auftakt der Woche und der Session)
      notSitting: 'tagte nicht',
    },
    page: {
      title: (name: string): string => `Im Bundeshaus entschieden: ${name}`,
      // Titel im Browser und in Suchmaschinen, kurz: Folge, dann Session (viz/stories/helpers.ts, stackPageTitle)
      tab: (name: string): string => `Clips: ${name}`,
      lead: (session: string, day: string, n: number): string => `${session}, ${day}: ${n} Clips zu Nationalrat und Ständerat. Die Sätze folgen festen Vorlagen, die Zahlen stammen aus den Daten der Parlamentsdienste.`,
      leadSofar: (session: string, day: string, n: number): string => `${session}, alle Sitzungstage bis ${day}: ${n} Clips zu Nationalrat und Ständerat. Die Sätze folgen festen Vorlagen, die Zahlen stammen aus den Daten der Parlamentsdienste.`,
      description: (session: string, day: string, n: number, sofar: boolean): string =>
        `${session}, ${sofar ? `bis ${day}` : day}: ${n} Clips zu beiden Räten, Zahlen der Parlamentsdienste.`,
      play: 'Als Clips abspielen',
      cards: 'Clips',
      loading: 'Die Clips werden geladen …',
      missing: 'Diese Zusammenfassung gibt es für diese Session nicht.',
    },
  },
  // Strukturierte Daten (JSON-LD) der Session-Seite
  ld: {
    place: 'Schweiz',
    source: 'Open Data Web Services der Parlamentsdienste der Bundesversammlung',
    sourceUrl: 'https://www.parlament.ch/de/über-das-parlament/fakten-und-zahlen/open-data-web-services',
  },
  // Bewegung: Ansage nach einem Wechsel von Rat oder Session (Live-Region, höflich)
  motion: {
    switched: (council: string, period: string, sentence: string) => `Angezeigt: ${council}, ${period}. ${sentence}`,
  },
  // Kurzbeschriebe zu Vorlagen (docs/texte.md, Tafeln DSVorlagenGeschaeft, DSVorlagenAbstimmung)
  vorlagen: {
    lead: (votes: number, drafts: number, sessions: string) => {
      const n = votes === 1 ? '1 Abstimmung' : `${votes} Abstimmungen`
      return drafts > 1
        ? `${n} zu ${drafts} Vorlagen in der ${sessions}. Jede Vorlage mit ihrem Weg und den entscheidenden Abstimmungen.`
        : `${n} in der ${sessions}.`
    },
    perCouncil: (council: string, n: number) => `${council} ${n}`,
    show: (n: number) => (n === 0 ? 'Artikel zeigen' : n === 1 ? 'Abstimmung zeigen' : `Alle ${n} Abstimmungen zeigen`),
    keyVotes: 'Entscheidende Abstimmungen',
    hide: 'Abstimmungen ausblenden',
    articleShow: 'Abstimmungen zum Artikel zeigen',
    whole: 'Zur ganzen Vorlage',
    own: 'Artikel der Vorlage',
    rest: 'Weitere Abstimmungen',
    restNote: 'ohne Kurzbeschrieb zu einem Artikel',
    // Verzeichnis (viz/VorlagenNav.tsx); tocChapters nur für Leseprogramme
    toc: 'Inhalt',
    tocChapters: 'Kapitel',
    noVotes: 'Abstimmungen nicht in diesen Daten',
    lastDecision: (council: string, name: string, date: string) => `${council}: ${name}, ${date}`,
    // Kennzeichnung: wie die KI-Texte zu Geschäften (Chip «KI, ungeprüft»), eigener Wortlaut für Leseprogramme
    chipLabel: 'Mit KI geschrieben, von Menschen noch nicht geprüft',
    chipLabelReviewed: 'Mit KI geschrieben, von Menschen geprüft',
    noteUnreviewed: 'KI-Kurzbeschriebe, ungeprüft',
    noteReviewed: 'KI-Kurzbeschriebe, von Menschen geprüft',
    noteText: 'Ein Satz pro Vorlage und Artikel, mit KI aus Botschaft, Entwurf und Beratung im Rat. Massgebend ist der amtliche Text.',
    made: (date: string, model: string) => `Erstellt am ${date} mit ${model}.`,
    checked: (model: string) => `Zweite KI-Prüfung mit ${model}.`,
    unreviewed: 'Von Menschen noch nicht geprüft.',
    reviewed: (date: string) => `Von Menschen geprüft am ${date}.`,
    onlyGerman: 'nur auf Deutsch',
    evidenceShow: (n: number) => (n === 1 ? 'Beleg zeigen' : `${n} Belege zeigen`),
    evidenceHide: 'Belege ausblenden',
    evidenceNote: 'Wörtlich aus den amtlichen Quellen, auf Deutsch.',
    quoteSource: { antrag: 'Antrag', beratung: 'Beratung im Rat', entwurf: 'Entwurf', botschaft: 'Botschaft', abstimmung: 'Angaben zur Abstimmung' } as Record<string, string>,
    bulletin: 'Amtliches Bulletin',
    bulletinN: (n: number) => `Amtliches Bulletin, Teil ${n}`,
    draftLink: 'Entwurf im Bundesblatt',
    debates: 'Debatten nachlesen',
    debatesNote: 'Wortlaut im Amtlichen Bulletin, nach Tag.',
    debatesParts: 'Mehrere Teile an einem Tag sind nummeriert.',
    debate: (council: string, date: string, part: number | null) => `Debatte im ${council}, ${date}${part == null ? '' : `, Teil ${part}`}`,
    sources: 'Quellen',
    sourceBusiness: 'Geschäft in Curia Vista',
    botschaft: (bbl: string) => `Botschaft (${bbl})`,
    entwurf: (draft: string, bbl: string) => `Entwurf ${draft} (${bbl})`,
    downloaded: (date: string) => `Abgerufen am ${date}.`,
    sourceLine: 'Quelle: Parlamentsdienste der Bundesversammlung, Bern, und Fedlex.',
    // Abstimmungsseite
    placeLabel: 'Einordnung in der Vorlage',
    placeDraft: 'Vorlage',
    placeArticle: 'Artikel',
    toDraft: 'Zur Vorlage auf der Geschäftsseite',
  },
  // Stand heute je Vorlage und Vorstoss (lib/stand.ts, 22.12.2026). «Beschlossen» meint den Beschluss des Parlaments,
  // nie Inkrafttreten oder Volksabstimmung; bei Volksinitiativen nie die Richtung der Empfehlung.
  standNow: {
    title: 'Stand heute',
    sub: (subject: 'draft' | 'proposal' | 'business', date: string) => `Was aus ${{ draft: 'dieser Vorlage', proposal: 'diesem Vorstoss', business: 'diesem Geschäft' }[subject]} geworden ist, abgerufen am ${date}.`,
    thisVote: 'Diese Abstimmung',
    today: 'Heute',
    word: {
      decided: 'Beschlossen',
      agreed: 'Räte einig',
      open: 'Noch offen',
      mandate: 'Auftrag an den Bundesrat',
      closed: 'Abgeschlossen',
      failed: 'Gescheitert',
      recommendation: 'Empfehlung ans Volk',
    },
    decidedLong: 'Vom Parlament beschlossen',
    finalAccepted: 'Beide Räte haben in der Schlussabstimmung zugestimmt.',
    agreed: 'Beide Räte haben demselben Text zugestimmt.',
    oneCouncil: 'Hier genügt der Beschluss eines Rats.',
    mandate: {
      motion: 'Das Parlament hat den Bundesrat beauftragt, die Motion umzusetzen.',
      motionPartly: 'Das Parlament hat den Bundesrat beauftragt, die angenommenen Teile der Motion umzusetzen.',
      postulate: 'Der Bundesrat erhielt den Auftrag, das Anliegen zu prüfen und Bericht zu erstatten.',
      other: 'Der Bundesrat hat den Auftrag erhalten.',
    },
    mandateWrittenOff: 'Der Auftrag an den Bundesrat ist abgeschrieben.',
    mandateSettled: 'Der Auftrag an den Bundesrat ist erledigt.',
    recommendation: 'Das Parlament hat beschlossen, was es Volk und Ständen empfiehlt.',
    rejected: {
      both: 'Beide Räte lehnten ab.',
      one: (against: string, inFavour: string) => (inFavour ? `Der ${against} lehnte ab, der ${inFavour} war dafür.` : `Der ${against} lehnte ab.`),
      unknown: 'Abgelehnt.',
    },
    finalRejected: {
      both: 'Beide Räte lehnten in der Schlussabstimmung ab.',
      one: (against: string, inFavour: string) =>
        inFavour ? `Der ${against} lehnte in der Schlussabstimmung ab, der ${inFavour} war dafür.` : `Der ${against} lehnte in der Schlussabstimmung ab.`,
      unknown: 'In der Schlussabstimmung abgelehnt.',
    },
    noFollowUp: {
      both: 'Beide Räte gaben keine Folge.',
      one: (against: string, inFavour: string) => (inFavour ? `Der ${against} gab keine Folge, der ${inFavour} war dafür.` : `Der ${against} gab keine Folge.`),
      unknown: 'Keine Folge gegeben.',
    },
    conciliationRejected: {
      both: 'Beide Räte lehnten den Antrag der Einigungskonferenz ab.',
      one: (against: string, inFavour: string) =>
        inFavour ? `Der ${against} lehnte den Antrag der Einigungskonferenz ab, der ${inFavour} war dafür.` : `Der ${against} lehnte den Antrag der Einigungskonferenz ab.`,
      unknown: 'Der Antrag der Einigungskonferenz wurde abgelehnt.',
    },
    writtenOff: 'Abgeschrieben, das Parlament arbeitet nicht weiter daran.',
    followUpDisputed: 'Die Räte sind uneins, ob sie Folge geben.',
    nextVotes: (council: string) => `Als Nächstes stimmt der ${council} ab.`,
    nextBack: (council: string) => `Geht zurück an den ${council}.`,
    nextFinalVote: 'Die Schlussabstimmung steht noch aus.',
    nextConciliation: 'Als Nächstes sucht die Einigungskonferenz eine Lösung.',
    nextCommittee: 'Als Nächstes ist eine Kommission am Zug.',
    // Abstimmungsliste, nach «Heute:»
    line: {
      word: {
        decided: 'vom Parlament beschlossen',
        agreed: 'Räte einig',
        mandate: 'Auftrag an den Bundesrat',
        closed: 'abgeschlossen',
        failed: 'gescheitert',
        recommendation: 'Empfehlung ans Volk beschlossen',
      },
      oneCouncil: 'beschlossen',
      noFollowUp: 'gescheitert, keine Folge gegeben',
      failedBoth: 'gescheitert, beide Räte dagegen',
      failedSplit: (against: string, inFavour: string) => `gescheitert, ${against} dagegen, ${inFavour} dafür`,
      to: (council: string) => `noch offen, geht an den ${council}`,
      back: (council: string) => `noch offen, geht zurück an den ${council}`,
      finalVote: 'noch offen, die Schlussabstimmung steht aus',
      conciliation: 'noch offen, geht an die Einigungskonferenz',
      committee: 'noch offen, eine Kommission ist am Zug',
    },
    // Kopfkarte bei mehreren Vorlagen
    count: (n: number, total: number, pending: boolean) => (n ? `${n} von ${total} Vorlagen beschlossen` : `${pending ? 'Noch keine' : 'Keine'} von ${total} Vorlagen beschlossen`),
    rest: {
      agreed: (n: number) => `bei ${n} sind sich die Räte einig`,
      open: (n: number) => `${n} ${n === 1 ? 'ist' : 'sind'} noch offen`,
      recommendation: (n: number) => `zu ${n} gibt es eine Empfehlung ans Volk`,
      mandate: (n: number) => `${n} ${n === 1 ? 'ist' : 'sind'} als Auftrag beim Bundesrat`,
      closed: (n: number) => `${n} ${n === 1 ? 'ist' : 'sind'} abgeschlossen`,
      failed: (n: number) => `${n} ${n === 1 ? 'ist' : 'sind'} gescheitert`,
      none: (n: number) => `zu ${n} gibt es keinen Beschluss der Räte`,
      unclear: (n: number) => `bei ${n} ist die Lage nicht eindeutig`,
    },
  },
  state: {
    loading: 'Lade Daten …',
    error: 'Die Daten konnten nicht geladen werden.',
    retry: 'Erneut versuchen',
    toHome: 'Zur Startseite',
    crashTitle: 'Diese Seite lässt sich gerade nicht anzeigen.',
    crashText: 'Oft hilft es, sie neu zu laden.',
    reloadPage: 'Seite neu laden',
    staticNote: 'Diese Seite lässt sich lesen, aber Suche, Filter und Schalter reagieren gerade nicht.',
    empty: 'Noch keine Session ausgewertet.',
    notFound: 'Diese Seite gibt es nicht.',
    later: 'Diese Seite folgt.',
  },
}

export type Messages = typeof de
export default de
