// Datenvertrag Pipeline -> Frontend.
// Die Pipeline (pipeline/export/session.py) schreibt diese Struktur nach
// public/data/sessions/<id>.json. Das Frontend rechnet nichts nach.
// Grundlage: UX-Konzept (Datenvertrag vom 6.12.2026), ergänzt um abstain, undetermined,
// centerGroup, centerBootstrap, alternativeDefinitions und sensitivity.

// Sprachen der Parlamentsdienste (ws.parl.ch). Kein Rätoromanisch (Entscheid 7.12.2026).
export type Lang = 'de' | 'fr' | 'it'

export interface LocalizedText {
  de: string
  fr: string
  it: string
}

// Sprachneutrale Codes aus ws.parl.ch. Fraktionslose erscheinen nie in
// Fraktionsauswertungen, nur im Gesamtresultat.
// BD, C, CE, M-CEB: frühere Codes der Schnittstelle (ältere Legislaturen, Regeln ab 0.14.1)
export type GroupCode = 'V' | 'S' | 'M-E' | 'RL' | 'G' | 'GL' | 'BD' | 'C' | 'CE' | 'M-CEB'

export type CoalitionType = 'cross_camp' | 'one_camp' | 'undetermined'
// regelbasiert aus subject; entry = Eintreten oder Rückweisung (Grundsatzentscheide).
// proposal = Vorstoss (Motion, Postulat, Petition, Standesinitiative) nach Geschäftstyp, ab Regeln
// 0.17.0; ältere Exporte führen solche Abstimmungen unter detail.
export type VoteType = 'final' | 'overall' | 'proposal' | 'entry' | 'detail' | 'procedural'
// abstain: Die Fraktion hat sich mehrheitlich enthalten und steht auf keiner Seite.
export type Position = 'yes' | 'no' | 'abstain' | 'split'
export type Status = 'provisional' | 'final'
// session: eine Session; legislature: alle Sessionen einer Legislatur;
// topic: ein amtlicher Sachbereich innerhalb einer Legislatur
export type ReportKind = 'session' | 'legislature' | 'topic'

export interface SessionIndex {
  sessions: SessionRef[]
}

export interface SessionRef {
  id: string // Rat plus Session-ID der Parlamentsdienste, z. B. 'nr-5216'; Teil der URL
  council: 'NR' | 'SR'
  title: LocalizedText
  start: string // ISO-Datum
  end: string
  status: Status
}

export interface SourceInfo {
  name: string // «Parlamentsdienste der Bundesversammlung, Bern»
  downloadedAt: string // ISO-Zeitpunkt des letzten Abrufs dieser Session, muss sichtbar sein
  rulesVersion: string
  rules: Record<string, unknown> // Werte, mit denen gerechnet wurde
  codeVersion: string | null // Git-Commit der Pipeline
  snapshot: string // ID des Rohdaten-Snapshots, z. B. '20261219T060000Z'
  snapshotUrl: string | null // öffentlicher Link auf Rohdaten und Export, null solange privat
  // nur Legislatur und Sachbereich: Snapshot pro Session, Schlüssel = Session-ID
  snapshots?: Record<string, string>
}

export interface Group {
  code: GroupCode
  abbr: LocalizedText
  name: LocalizedText
  seats: number
  axisPosition: number // ausgerichtet: positive_group (V) liegt positiv = rechts
  axisOrder: number // 0 = links
  side: 'left' | 'center' | 'right' // center = Median-Fraktion und jede mit derselben Koordinate, keine Seite
}

// narrow: Fraktionen aus left und right mit knapper Position (fehlt, wenn keine)
export interface CrossCampBecause {
  left: GroupCode[]
  right: GroupCode[]
  narrow?: GroupCode[]
}

export interface CrossCampShare {
  count: number
  share: number | null
}

export interface SessionReport {
  id: string
  kind: 'session'
  // ID des Ausschnitts, dessen Achse, Zentrum und Fraktionen gelten. Bei Sessionen, die mit
  // ihrer Legislatur gerechnet wurden, die Legislatur (z. B. 'nr-leg52'), sonst die eigene ID.
  axisBasis: string
  // Sessionen, aus denen Achse und Zentrum geschätzt wurden. Solange eine Legislatur läuft,
  // kommt jede neue Session dazu, und frühere Einordnungen können sich ändern.
  axisSessions: string[]
  council: 'NR' | 'SR'
  title: LocalizedText
  legislature: number
  sessionType: string | null // Schlüssel der Schnittstelle (ordentliche Session, Sondersession)
  start: string
  end: string
  status: Status
  lastSittingDay?: string // nur bei provisional
  sittingDays: string[]
  // ab Regeln 0.16.0: Beginn der letzten Abstimmung, Zürcher Zeit mit Offset (auch in .head.json)
  lastVoteAt?: string | null
  source: SourceInfo
  groups: Group[]
  // Feste Anzeigefolge der Fraktionen (rules.yaml display.group_order, Entscheid),
  // in beiden Räten gleich; kann Codes ohne Fraktion in diesem Ausschnitt enthalten.
  // Fehlt in Exporten vor Regeln 0.10.0. Achse und Seiten stehen weiter in groups.
  displayOrder?: GroupCode[]
  // Zeitplan des automatischen Abrufs (config/schedule.yaml, Entscheide 7.12.2026), für
  // die Anzeige der nächsten Aktualisierung. Uhrzeiten «HH:MM» in timezone. Während einer
  // Session und am Tag nach ihrem Ende zu duringSession, sonst wöchentlich (isoWeekday
  // 1 = Montag). Neue Daten erscheinen nur mit bestandenem Prüfbericht; ein Lauf ohne neue
  // Daten ändert den Export nicht (source.downloadedAt bleibt). Fehlt in älteren Exporten.
  updates?: {
    timezone: string
    duringSession: string[]
    afterSessionEnd: boolean
    outsideSession: { isoWeekday: number; time: string }
    onlyWithPassedChecks: boolean
    scheduleVersion: string
    // Prüfung auf neue Abstimmungen an Sessionstagen (schedule.yaml 1.1.0, Entscheid
    // 16.12.2026): alle intervalMinutes von from bis until, danach, solange die letzte
    // Abstimmung weniger als nightGraceMinutes zurückliegt. Fehlt in älteren Exporten.
    checks?: { intervalMinutes: number; from: string; until: string; nightGraceMinutes: number }
  }
  // Fraktionen unter der Mindestgrösse (rules.yaml, group_position.min_members), z. B. GLP
  // im Ständerat: nicht ausgewertet, ohne Stimmenzahlen, nur zum Ausweisen
  excludedGroups: { code: GroupCode; members: number; abbr?: LocalizedText }[]
  axis: {
    center: number
    centerGroup: GroupCode
    explainedVariance: number
    centerBootstrap: Partial<Record<GroupCode, number>> // Anteil der Stichproben als Zentrum
  }
  totals: {
    votes: number
    counted: number
    filtered: number
  }
  // Entscheid: unter minVotes gezählten Abstimmungen keine Anteile (share = null,
  // auch in agreementMatrix), nur Anzahlen. belowMinimum sagt, ob das für die ganze
  // Bilanz zutrifft. Einträge in byVoteType und sensitivity mit weniger als minVotes
  // Abstimmungen haben share = null, auch wenn die Bilanz darüber liegt.
  minVotes: number
  belowMinimum: boolean
  // Ungewichtet (Entscheid): share = count / totals.counted
  coalitionTypes: { type: Exclude<CoalitionType, 'undetermined'>; count: number; share: number | null }[]
  // Kernzahl unter alternativen Definitionen, für die Methodenseite
  // Schlüssel: center_both_sides, center_counts_left, center_counts_right, broad_<Anteil>
  alternativeDefinitions: Record<string, CrossCampShare>
  broadCenterBlocks: Record<string, GroupCode[]> // breites Zentrum je Anteil der Spannweite
  orderStability: Record<string, number> // «GL<M-E»: Anteil der Bootstrap-Stichproben
  byVoteType: Partial<Record<VoteType, { votes: number; cross: number; share: number | null }>>
  // Kernzahl mit jedem Geschäft gleich gewichtet. Entscheid (DI-B2): share = null unter
  // minBusinesses Geschäften mit gezählten Abstimmungen (und unter minVotes), nur Anzahl.
  // votesWithoutBusiness: umstrittene Abstimmungen ohne Geschäft, nicht eingerechnet
  perBusinessEqual: {
    businesses: number
    share: number | null
    votesWithoutBusiness: number
  } | null
  minBusinesses: number
  // Kernzahl bei anderen Filterschwellen (Anteil der kleineren Seite an Ja + Nein), Schlüssel
  // = Schwelle, z. B. '0.05'. Pro Schwelle auch die alternativen Definitionen (Schema Sensitivity).
  sensitivity: Record<string, SensitivityEntry>
  // Kernzahl bei anderen Schwellen für eine Fraktionsposition (min_share_for_side),
  // gleiche Achse und gleiches Zentrum. Schlüssel z. B. '0.50', '0.60', '0.67'
  sideShareSensitivity: Record<string, { votes: number; main: CrossCampShare }>
  coalitions: {
    majority: GroupCode[]
    minority: GroupCode[]
    split: GroupCode[] // gespalten oder enthalten
    type: CoalitionType
    count: number
    share: number | null
    voteIds: string[]
  }[]
  agreementMatrix: { a: GroupCode; b: GroupCode; share: number | null; n: number }[]
  cohesion: { group: GroupCode; median: number | null; values: (number | null)[] }[]
  majorityShare: { group: GroupCode; count: number; share: number | null; of: number }[]
  // Sitze laut Gesetz (NR 200, SR 46) und Mehrheit aller Mitglieder (NR 101, SR 24), die
  // Schwelle des qualifizierten Mehrs. Tatsächlich Stimmende pro Abstimmung in result.
  councilSeats: { total: number; absoluteMajority: number }
  // Geschlossenheit pro Fraktion in drei Klassen über die gezählten Abstimmungen (Anzahlen,
  // auch unter minVotes). unanimous: alle Anwesenden gleich; deviations: Position steht,
  // einzelne anders (Enthaltung bei Position Ja/Nein zählt als Abweichung); split: keine
  // Position; notPresent: niemand anwesend. Summe = of = totals.counted
  unity: {
    group: GroupCode
    unanimous: number
    deviations: number
    split: number
    notPresent: number
    of: number
  }[]
  // Beispielabstimmung nach Regel (rules.yaml example_vote): jüngste Gesamt- oder
  // Schlussabstimmung mit der häufigsten Mehrheit. fallback: kein solcher Typ, jüngste
  // Abstimmung jedes Typs. null: keine Abstimmung mit klarer Mehrheit.
  exampleVote: {
    voteId: string
    sessionId: string
    // Konstellation wie in coalitions (Mehrheit, Minderheit, ohne Seite)
    majority: GroupCode[]
    minority: GroupCode[]
    split: GroupCode[]
    count: number // Abstimmungen mit dieser Konstellation, gleich wie in coalitions
    fallback: boolean
    // andere Konstellationen, die gleich oft vorkamen (leer, wenn keine), jüngste zuerst.
    // Die Regel wählt bei Gleichstand die Konstellation mit der jüngsten Abstimmung.
    tiedWith: { majority: GroupCode[]; minority: GroupCode[]; split: GroupCode[] }[]
  } | null
  // Jede Kombination ab zwei Fraktionen (in Achsenreihenfolge): Sitze zusammen und Anzahl
  // gezählter Abstimmungen, in denen alle bei der Mehrheit standen (inMajority true)
  groupCombinations: { groups: GroupCode[]; seats: number; together: number }[]
  votes: VoteSummary[]
  // Amtliche Angaben pro Geschäft, Schlüssel = businessId als Zeichenkette
  businesses: Record<string, Business>
  topics: Record<string, LocalizedText> // amtliche Sachbereiche, Schlüssel = officialTopics
  // Themenfelder (config/topics.yaml) in fester Reihenfolge, mit Version der Zuordnung.
  // Fehlt in Exporten vor dieser Version.
  topicFields?: TopicFieldInfo
  // Anzahlen pro Themenfeld in der festen Reihenfolge von topics.yaml (keine Rangfolge im
  // Export, sortieren ist Sache der Darstellung). Nur Anzahlen. Ein Geschäft zählt in jedem
  // seiner Felder. Fehlt in älteren Exporten.
  topicFieldStats?: TopicFieldStat[]
  // Vision (Regeln ab 0.11.0, pipeline/export/patterns.py). Fehlen in älteren Exporten.
  patterns?: Patterns
  crossCampScale?: Scale | null // Massstab zum Anteil lagerübergreifend
  headline?: Headline | null // null: keine gezählte Abstimmung in einem Muster
  topBusiness?: { businessId: number; counted: number; tiedWith: number[] } | null
  // Seite der Mehrheit (Regeln ab 0.13.0, docs/methode.md). Fehlt in älteren Exporten (lib/compat.ts).
  majoritySide?: MajoritySide | null
}

// Kernzahl und alternative Definitionen bei einer anderen Filterschwelle. Schlüssel wie in
// alternativeDefinitions; broad_<Anteil> aus rules.yaml camps.broad_center_shares.
export interface SensitivityEntry {
  votes: number
  main?: CrossCampShare
  center_both_sides?: CrossCampShare
  center_counts_left?: CrossCampShare
  center_counts_right?: CrossCampShare
  [broad: `broad_${string}`]: CrossCampShare | undefined
}

// Seite der Mehrheit: wie oft bei der Mehrheit anteilig mehr Sitze der linken bzw. der rechten Seite
// standen. Seiten nur nach ihren Fraktionen (groups[].side), das Zentrum gehört zu keiner Seite.
// left.count + right.count + even.count = counted; share null unter minVotes. null, wenn eine Seite
// keine Fraktion oder keine Sitze hat.
export interface MajoritySide {
  counted: number
  left: { groups: GroupCode[]; count: number; share: number | null } // groups in displayOrder
  right: { groups: GroupCode[]; count: number; share: number | null }
  even: { count: number; share: number | null }
}

// Muster = Fraktionen in der Mehrheit einer gezählten Abstimmung (die übrigen waren
// dagegen, gespalten oder abwesend: «nicht in der Mehrheit», nie «dagegen»).
export interface Patterns {
  basis: string // Export, aus dem die Muster stammen (= axisBasis, beim Einzellauf die Session)
  items: PatternItem[] // höchstens rules patterns.count, in Rangfolge der Basis
  // übrige gezählte Abstimmungen; maxCount = häufigste übrige Zusammensetzung (ist sie
  // mindestens so häufig wie das erste Muster, nicht «am häufigsten» schreiben)
  other: { count: number; combinations: number; maxCount: number }
  coverage: { count: number; share: number | null; scale: Scale | null } // alle Muster zusammen
  // Kontrolle «jedes Geschäft gleich»: Anteile null unter minBusinesses Geschäften
  perBusinessEqual: {
    businesses: number
    votesWithoutBusiness: number
    patterns: (number | null)[] // gleiche Reihenfolge wie items
    coverage: number | null
  }
}

export interface PatternItem {
  index: number
  majority: GroupCode[] // feste Fraktionsfolge
  others: GroupCode[] // alle übrigen Fraktionen, feste Folge
  type: 'cross_camp' | 'one_camp' | null
  count: number
  share: number | null // null unter minVotes
  scale: Scale | null
}

// Massstab: Band abgeschlossener Sessionen (rules scale). In Sessionen ohne die eigene,
// im Legislaturexport die Spannweite aller abgeschlossenen Sessionen (position null).
// Alle Werte auf scale.digits gerundet, genau wie angezeigt; position darauf gerechnet.
export interface Scale {
  value: number
  min: number
  max: number
  median: number
  sessions: string[] // nach Beginn
  basis: 'legislature' | 'previous_legislature'
  position: 'within' | 'above' | 'below' | null
}

export interface Headline {
  first: number // index in patterns.items
  second: number | null
  close: boolean | null // zweites «knapp dahinter»; null unter minVotes oder ohne zweites
  tie: boolean // erstes und zweites gleich viele Abstimmungen (auch unter minVotes)
  tiedWith?: number[] // alle weiteren Muster (index) gleichauf mit dem ersten, nach Rang
  // Anteil von first und second zusammen (Regeln 0.12.0): count = Summe ihrer Anzahlen, share
  // null unter minVotes; null ohne second. Fehlt in älteren Exporten (lib/compat.ts).
  coverage?: { count: number; share: number | null } | null
}

export interface PatternSessionPoint {
  sessionId: string
  status: Status
  counted: number
  belowMinimum: boolean
  crossCamp: { count: number; share: number | null }
  patterns: { count: number; share: number | null }[]
  coverage: { count: number; share: number | null }
}

export interface TopicFieldStat {
  id: string
  businesses: number // Geschäfte mit mindestens einer Abstimmung im Bericht
  counted: number // gezählte (nicht gefilterte) Abstimmungen zu diesen Geschäften
  byBusiness: { businessId: number; counted: number }[] // nach businessId aufsteigend
}

export interface TopicFieldInfo {
  version: string
  fields: { id: string; label: LocalizedText }[]
}

// Legislatur ('nr-leg52') oder Sachbereich in einer Legislatur ('nr-leg52-t<Schlüssel>').
// Gleiche Kennzahlen wie die Session, aber Abstimmungen nur kompakt (Details in der
// Bilanz der Session), Geschlossenheit ohne Einzelwerte, ohne amtliche Zusammenfassungen.
export interface AggregateReport
  extends Omit<SessionReport, 'kind' | 'votes' | 'cohesion' | 'sittingDays' | 'lastSittingDay' | 'lastVoteAt'> {
  kind: 'legislature' | 'topic'
  topicId?: string // nur topic: Schlüssel in topics
  sessions?: string[] // Session-IDs, z. B. 'nr-5216'; in legislature immer, in topic, wenn vorhanden
  perSession?: PatternSessionPoint[] // nur legislature: Verlauf, nach Beginn
  cohesion: { group: GroupCode; median: number | null }[]
  votes: CompactVote[]
}

export type Report = SessionReport | AggregateReport

// Kopfdatei <id>.head.json: derselbe Bericht ohne Abstimmungen und Geschäfte (Export, von checks/ geprüft).
// Reicht für Startseite, Legislatur, Fraktion und den Fuss der Begleitseiten.
export type SessionHead = Omit<SessionReport, 'votes' | 'businesses'>
export type AggregateHead = Omit<AggregateReport, 'votes' | 'businesses'>
export type ReportHead = SessionHead | AggregateHead

export interface CompactVote {
  id: string
  sessionId: string // Bilanz der Session mit allen Angaben zur Abstimmung
  businessId: number | null
  start: string
  voteType: VoteType
  coalitionType: CoalitionType
  filtered: boolean
  filterReason?: 'near_unanimous' | 'tie'
  crossCampBecause?: CrossCampBecause
  outcome: 'accepted' | 'rejected' | 'undetermined'
  majority: GroupCode[] // Fraktionen auf der Siegerseite
  pattern?: number | null // index in patterns.items; null: nicht gezählt oder übrige
}

export interface Business {
  id: number
  number: string // '26.068'
  title: LocalizedText
  type: { code: string; label: LocalizedText }
  officialTopics: string[] // Schlüssel der Sachbereiche, Namen in SessionReport.topics
  // Themenfelder aus config/topics.yaml (IDs, Reihenfolge wie topicFields.fields), für Filter
  // und Icons (Etappe 1, 7.12.2026). Leer, wenn kein Sachbereich zugeordnet ist.
  // Fehlt in Exporten vor dieser Version.
  topicFields?: string[]
  authority?: LocalizedText // federführendes Departement
  // Alle federführenden Kommissionen, wenn vorhanden die des eigenen Rats, nach organ_id.
  // Meist eine pro Entwurf; Pakete und Berichte über Vorstösse haben mehrere. Fehlt ohne
  // federführende Kommission. Exporte vor PR 63 hatten nur committee (eine), hier nicht mehr.
  committees?: LocalizedText[]
  // Ratsmitglied: nie mit Namen. group fehlt bei Fraktionslosen und kleinen Fraktionen.
  author?: {
    kind: 'federal_council' | 'committee' | 'canton' | 'member' | 'other'
    label?: LocalizedText
    council?: 'nr' | 'sr'
    group?: GroupCode
  }
  status?: LocalizedText
  // Amtlich, unverändert, HTML der Schnittstelle: vor dem Anzeigen bereinigen (sanitize)
  officialSummaryHtml?: LocalizedText
  urls: { curiaVista: string; message?: string }
  // KI-Texte aus content/businesses/ (docs/texte.md). Fehlt, wenn es keinen Text gibt oder er
  // nicht exportiert wird (Prüfung fail, verworfen, Quelle geändert). Immer kennzeichnen.
  texts?: BusinessTexts
  // Von der unabhängigen Prüfung zurückgehalten, samt Teaser (config/texts.yaml 0.20.0, docs/texte.md,
  // «Zurückgehalten von checks»): Textart -> Befundcodes, nennt immer den Teaser, nur ohne texts.
  // Die Seite zeigt dann keinen KI-Text, wie ohne texts; die Codes erscheinen nie. Ältere Exporte ohne Feld.
  textsWithheldByChecks?: WithheldByChecks
  // Entwürfe mit Erstrat und amtlichen Ratsbeschlüssen, Folge der Rohdaten (ab Regeln 0.15.0,
  // fehlt in älteren Exporten). Texte unverändert, auch Leerzeichen am Ende.
  drafts?: BusinessDraft[]
  // KI-Kurzbeschriebe pro Vorlage und Artikel aus content/vorlagen/<id>.yaml (config/texts.yaml 0.23.0,
  // docs/texte.md «Kurzbeschriebe zu Vorlagen», Schema 1.14.0 BusinessVorlagen). Nur in Bilanzen der
  // Sessionen und in businesses/<k>.json; fehlt ohne freigegebene Datei und in älteren Exporten.
  vorlagen?: BusinessVorlagen
  // Kurzbeschriebe von der unabhängigen Prüfung zurückgehalten (Schema 1.15.0, docs/texte.md,
  // «Kurzbeschriebe zurückhalten»): Befundcodes, nie zusammen mit vorlagen. Die Seite zeigt dann
  // keine Kurzbeschriebe, wie ohne Feld; die Codes erscheinen nie.
  vorlagenWithheldByChecks?: string[]
}

// Text pro Sprache, unverändert aus den Rohdaten; null, wenn die Sprache nicht passt
export type DraftText = Record<Lang, string | null>

// Kurzbeschriebe zu Vorlagen (Export, docs/texte.md «Kurzbeschriebe zu Vorlagen», Abschnitt Export).
// Nur Sätze, die erscheinen (Freigabe in der Pipeline); immer als KI-Text kennzeichnen (ai: true).
export interface BusinessVorlagen {
  ai: boolean // true: Sätze von einem Sprachmodell
  drafts: VorlageDraft[] // Folge der Vorlagen (Nummer)
  review: { status: string; date: string | null; languages: string[] } // unreviewed | reviewed
  generated: {
    date: string | null
    model: string | null
    label: string | null // Anzeigename des Schreibers
    family: string | null
    checker: string | null // Anzeigename des Prüfers
    configVersion: string | null
    promptVersion: string | null
  }
  source: {
    downloadedAt: string | null // spätestes Downloaddatum der Quellen
    business: VorlagenSourceItem
    bulletin: VorlagenDebate[]
    fedlex: VorlagenFedlex[] // zuerst die Botschaft, dann die Entwürfe
  }
  fileHash?: string
}

export interface VorlagenSourceItem {
  url: string | null
  downloadedAt: string | null
}

// Debatte im Amtlichen Bulletin. Rat und Sitzungstag sind optional: ohne sie zeigt die Seite «Amtliches Bulletin, Teil n»
export interface VorlagenDebate extends VorlagenSourceItem {
  council?: CouncilKey
  date?: string // JJJJ-MM-TT
}

export interface VorlagenFedlex {
  kind: string // botschaft | entwurf
  draft: number | null // Nummer der Vorlage bei kind entwurf
  bbl: string | null // z. B. «BBl 2026 3143»
  url: string
  downloadedAt: string | null
}

export interface VorlageDraft {
  number: number
  title: DraftText // amtlich, unverändert
  sentence: VorlageSentence | null // Satz zur ganzen Vorlage, null wenn er nicht erscheint
  articles: VorlageArticle[] // Folge der ersten Abstimmung (Anzeige ordnet nach Gesetzesfolge)
}

export interface VorlageArticle {
  key: string // Schlüssel aus dem Gegenstand der Abstimmung, deutsch, unverändert («Anhang 1 - BHÜG Art. 1»)
  heading: string | null // Sachüberschrift im deutschen Entwurf
  votes: VorlageVoteRef[]
  bulletin: string[] // öffentliche Links ins Amtliche Bulletin
  sentence: VorlageSentence
}

export interface VorlageVoteRef {
  council: string // nr | sr
  session: number
  voteNumber: number // Nummer im Bulletin
  voteId: string | null // = id der Abstimmung im Export
}

export interface VorlageSentence {
  de: string
  fr: string
  it: string
  quotes: { text: string; source: string | null }[] // wörtlich, deutsch; antrag | beratung | entwurf | botschaft | abstimmung
  status: string // ok | warn
}

export interface BusinessDraft {
  number: number | null
  title: DraftText | null
  firstCouncil: 'NR' | 'SR' | 'both' | null
  // nur Beschlüsse der Räte, nach Datum, dann Folge der Rohdaten
  decisions: { date: string | null; council: string | null; key: string | null; name: DraftText }[]
}

export type TextLang = Lang

// Amtliches Zitat, auf das sich ein Satz stützt (Feld und Sprache der Quelle)
export interface AiFact {
  id: string
  field: string // z. B. 'initialSituation', 'submittedText'
  lang: TextLang
  quote: string
}

// Ein Satz; das Frontend verbindet die Sätze einer Textart mit Leerzeichen.
// facts ist in Legislatur- und Sachbereichsberichten leer (Belege in der Session-Bilanz).
export interface AiSentence {
  text: string
  facts: AiFact[]
}

export type AiTextKind = 'teaser' | 'summary' | 'summaryEasy'

// Textarten, die checks verify beanstandet hat, mit den Codes der Befunde (alphabetisch, ohne Wiederholung)
export type WithheldByChecks = Partial<Record<AiTextKind, string[]>>
// Freigabe von Hand einer Textart (review.kinds[K], docs/texte.md «Für den Export»). written und
// translator seit config/texts.yaml 0.20.2, beide optional; ältere Exporte haben sie nicht.
export interface AiKindReview {
  date: string
  languages: TextLang[] // gültig von Hand freigegeben
  // Sprachen, in denen jeder Satz von der Redaktion geschrieben ist (Teil von languages, nie leer)
  written?: TextLang[]
  // Letzte Übersetzung der Textart, nur mit de in written und einer Sprache ausserhalb
  translator?: { model: string; label: string; date: string }
}

export interface BusinessTexts {
  teaser: Record<TextLang, AiSentence[]>
  summary: Record<TextLang, AiSentence[]>
  summaryEasy: Record<TextLang, AiSentence[]> // einfache Sprache
  review: {
    status: 'unreviewed' | 'reviewed' // ganzes Geschäft
    date: string | null
    languages: TextLang[]
    // Von Hand freigegebene Textarten (Dashboard KI-Texte), nur gültige Freigaben mit ihren Sprachen;
    // ältere Exporte haben das Feld nicht
    kinds?: Partial<Record<AiTextKind, AiKindReview>>
  }
  checks: {
    status: 'ok' | 'warn' // fail wird nie exportiert, mit gesperrter Textart warn
    aiCheck: boolean // false = ohne zweite KI-Prüfung (MVP, Entscheid)
    warnings: string[] // Prüfungen mit Warnung, z. B. 'ai_check_missing'
    // Gesperrte Textarten (Freigabe pro Textart, config/texts.yaml 0.15.0): in allen Sprachen leer
    withheld?: ('summary' | 'summaryEasy')[]
    // Davon von der unabhängigen Prüfung zurückgehalten (config/texts.yaml 0.20.0): Textart ->
    // Befundcodes, Schlüssel eine Teilmenge von withheld. Gesperrt wie jede andere Textart, die Codes
    // erscheinen nie auf der Seite. Ältere Exporte ohne Feld.
    withheldByChecks?: WithheldByChecks
  }
  generated: {
    date: string
    model: string // Kennung, z. B. 'claude-opus-5-5'
    label: string // lesbarer Name aus config/texts.yaml, sonst die Kennung
    family: string
    configVersion: string // config/texts.yaml
    promptVersion: string
  }
  source: { snapshot: string; downloadedAt: string; fields: string[]; url: string }
  fileHash?: string // Datei, aus der exportiert wurde (12 Hex-Zeichen, für die Nachrechnung)
}

// Index pro Rat (public/data/sessions/index-<rat>.json) für den Auswahlbereich
export interface ScopeIndex {
  council: 'nr' | 'sr'
  legislatures: {
    number: number
    from: string
    to: string
    // nur wenn eine Auswertung der Legislatur vorliegt
    id?: string // z. B. 'nr-leg52'
    status?: Status
    counted?: number
    // Muster und Verlauf aus dem Legislaturexport, ohne Band (Startseite, Vision PR 3).
    // Fehlen in Exporten vor Regeln 0.11.0.
    patterns?: {
      items: Omit<PatternItem, 'scale'>[]
      coverage: { count: number; share: number | null }
      other: { count: number; combinations: number; maxCount: number }
    }
    headline?: Headline | null
    perSession?: PatternSessionPoint[]
    majoritySide?: MajoritySide | null // Regeln ab 0.13.0, nur mit Legislaturbericht
    sessions: (SessionRef & {
      legislature: number
      sessionType: string | null
      counted: number
      axisBasis: string
    })[]
  }[]
  // counts: gezählte Abstimmungen pro Ausschnitt, Schlüssel = ID, z. B. 'nr-5216'
  topics: { id: string; label: LocalizedText; counts: Record<string, number> }[]
  minVotes: number // Mindestzahl gezählter Abstimmungen für die Kernzahl (rules.yaml)
  minGroupSize: number
}

export interface VoteSummary {
  id: string
  sessionId?: string // Bilanz der Session, z. B. 'nr-5216'; fehlt in älteren Exporten
  businessId: number | null // Schlüssel in SessionReport.businesses
  // number und type null, wenn die Schnittstelle sie nicht liefert
  business: {
    number: string | null
    title: LocalizedText
    type: LocalizedText | null
    url: string | null
  }
  subject: LocalizedText | null // null: Die Schnittstelle liefert keinen Gegenstand
  // Entwurf (Vorlage) des Geschäfts, z. B. bei mehreren Gesamtabstimmungen zum selben
  // Geschäft. Fehlt, wenn die Schnittstelle keinen liefert. title fehlt bei manchen
  // Entwürfen (null), dann nur die Nummer zeigen.
  draft?: { number: string | null; title: LocalizedText | null }
  meaningYes?: LocalizedText
  meaningNo?: LocalizedText
  start: string
  sittingDay: number // 1-basiert, Index in sittingDays
  voteType: VoteType
  result: {
    yes: number
    no: number
    abstain: number
    absent: number // keine Stimme: nicht teilgenommen, entschuldigt, anwesend ohne Stimme
    president: number // Präsidium, stimmt in der Regel nicht
    outcome: 'accepted' | 'rejected' | 'undetermined'
    qualifiedMajority: boolean
    required?: number
  }
  groups: {
    group: GroupCode
    yes: number
    no: number
    abstain: number
    absent: number
    position: Position
    agreementIndex: number | null
    inMajority: boolean | null // null bei split, abstain oder offenem Ergebnis
    // Entscheid: knappe Position, die stärkste Option liegt unter narrow_below (0.60)
    // der Anwesenden. Nur Kennzeichnung, ändert keine Zahl. Fehlt, wenn nicht knapp.
    narrow?: true
  }[]
  coalitionType: CoalitionType
  crossCampBecause?: CrossCampBecause
  filtered: boolean
  filterReason?: 'near_unanimous' | 'tie'
  pattern?: number | null // index in patterns.items; null: nicht gezählt oder übrige
}

// Beide Räte zusammen (docs/methode.md, Abschnitt «Beide Räte zusammen»; monitor combine).
// Die Dateien zählen, paaren und übernehmen nur, was in den geprüften Berichten steht. Ein Rat
// ohne Bericht fehlt in den Objekten pro Rat (er zählt nicht als null). Rat klein, NR vor SR.
export type CouncilKey = 'nr' | 'sr'

// Ergebnis einer Abstimmung in den Dateien beider Räte (ohne Abwesende und Präsidium)
export interface BothVoteResult {
  yes: number
  no: number
  abstain: number
  outcome: 'accepted' | 'rejected' | 'undetermined'
}

export interface BothVoteGroup {
  group: GroupCode
  position: Position
}

// Session beider Räte: public/data/sessions/session-<sessionId>.json
export interface SessionBoth {
  id: string // 'session-5216'
  kind: 'sessionBoth'
  sessionId: number
  title: LocalizedText
  legislature: number
  sessionType: string | null
  start: string // frühester Beginn der Berichte
  end: string // spätestes Ende
  status: Status // final nur, wenn alle Berichte final sind
  reports: Partial<Record<CouncilKey, string>> // Rat -> Bericht-ID, z. B. 'nr-5216'
  source: Partial<Record<CouncilKey, { name: string; downloadedAt: string; rulesVersion: string }>>
  topicFieldsVersion: string | null
  councils: Partial<Record<CouncilKey, SessionBothCouncil>>
  businesses: { total: number; both: number } // jedes Geschäft einmal; both: Abstimmungen in beiden Räten
  // Reihenfolge wie in den Berichten (topics.yaml); nr/sr fehlen, wenn der Rat keinen Bericht hat.
  // Ein Geschäft kann zu mehreren Feldern gehören: zusammen mehr als businesses.total.
  topicFields: { id: string; label: LocalizedText; businesses: number; nr?: number; sr?: number; items: number[] }[]
  withoutField: number
  finals: SessionBothFinal[] // Schlussabstimmungen, über beide Räte gepaart
  finalsSummary: { entries: number; opposed: number; nr?: number; sr?: number }
}

export interface SessionBothCouncil {
  report: string
  status: Status
  start: string
  end: string
  totals: { votes: number; counted: number; filtered: number }
  businesses: number // Geschäfte mit Abstimmung im Bericht
  // Beim Laden in die Darstellungsfolge gebracht (lib/compat.ts), im Export wie im Bericht
  groups: { code: GroupCode; abbr: LocalizedText; name: LocalizedText; seats: number }[]
  displayOrder: GroupCode[]
  minVotes: number
  belowMinimum: boolean
  headline: Headline | null
  // Muster des Berichts ohne Band (Massstab)
  patterns: {
    items: Omit<PatternItem, 'scale'>[]
    coverage: { count: number; share: number | null }
    other: { count: number; combinations: number; maxCount: number }
  } | null
  topBusiness: { businessId: number; counted: number; tiedWith: number[]; number: string | null; title: LocalizedText | null } | null
}

export interface SessionBothFinal {
  businessId: number
  number: string | null
  title: LocalizedText
  type: { code: string | null; label: LocalizedText | null } | null
  draft: { number: string | null; title: LocalizedText | null } | null
  topicFields: string[]
  // Rat ohne Schlussabstimmung im Paar fehlt
  // pattern, filtered ab Regeln 0.16.0: Kopien aus dem Sessionsbericht (Index in patterns.items, null = übrige)
  votes: Partial<Record<CouncilKey, { id: string; start: string; result: BothVoteResult; groups: BothVoteGroup[]; opposed: boolean; pattern?: number | null; filtered?: boolean }[]>>
  opposed: boolean // massgebliche (letzte) Schlussabstimmung mindestens eines Rats mit Gegenstimmen
}

// Legislatur beider Räte: public/data/sessions/legislature-<n>.json (docs/methode.md, Abschnitt
// «Legislatur beider Räte»). Räte wie bei der Session-Datei, aus den Legislaturberichten; Sessionen
// und Schlussabstimmungen aus den Session-Dateien derselben Rechnung. Muster bleiben pro Rat.
export interface LegislatureBoth {
  id: string // 'legislature-52'
  kind: 'legislatureBoth'
  legislature: number
  title: LocalizedText
  start: string // frühester Beginn der Legislaturberichte
  end: string // spätestes Ende
  status: Status // final nur, wenn alle Legislaturberichte final sind
  reports: Partial<Record<CouncilKey, string>> // Rat -> Bericht-ID, z. B. 'nr-leg52'
  source: Partial<Record<CouncilKey, { name: string; downloadedAt: string; rulesVersion: string }>>
  topicFieldsVersion: string | null
  councils: Partial<Record<CouncilKey, SessionBothCouncil>>
  businesses: { total: number; both: number } // jedes Geschäft einmal; both: Abstimmungen in beiden Räten
  topicFields: { id: string; label: LocalizedText; businesses: number; nr?: number; sr?: number }[] // ohne items
  withoutField: number
  sessions: LegislatureBothSession[] // nach sessionId
  finalsSummary: { entries: number; opposed: number; nr?: number; sr?: number } // Summe über sessions
}

export interface LegislatureBothSession {
  sessionId: number
  title: LocalizedText
  sessionType: string | null
  start: string
  end: string
  status: Status
  councils: CouncilKey[] // Räte mit Bericht in der Session, NR vor SR
  businesses: number // businesses.total der Session-Datei
  finals: { entries: number; opposed: number; nr?: number; sr?: number } // finalsSummary der Session-Datei
  opposed: boolean[] // pro Erlass in der Folge von finals der Session-Datei
  // ab Regeln 0.16.0, gleiche Folge wie opposed: je Rat die Schlussabstimmungen des Paars (letzte massgeblich),
  // pattern = Index in councils.<rat>.patterns.items (null = übrige oder gefiltert)
  finalVotes?: Partial<Record<CouncilKey, { id: string; pattern: number | null; filtered: boolean }[]>>[]
}

// Schale mit Geschäften über Räte und Sessionen: public/data/sessions/businesses/<k>.json,
// k = businessId mod shards
export interface BusinessShard {
  id: string // 'businesses-<k>'
  kind: 'businessShard'
  shard: number
  shards: number
  businesses: Record<string, BusinessAcross> // Schlüssel = businessId als Zeichenkette
}

// Ein Geschäft über Räte und Sessionen
// Stand heute je Vorlage und Vorstoss (docs/methode.md, ab Regeln 0.18.0): was bis zum jüngsten Abruf aus einem
// Entwurf wurde. Wort, Zeichen und Satz in lib/stand.ts
export interface StandEntry {
  number: number | null // Nummer des Entwurfs
  state: 'decided' | 'agreed' | 'open' | 'mandate' | 'closed' | 'failed' | 'recommendation'
  reason:
    | 'finalAccepted' | 'oneCouncil' | 'agreed' | 'acceptedOnce' | 'amended' | 'rejectedOnce' | 'difference' | 'conciliation' | 'awaitingFinalVote'
    | 'finalVoteOnce' | 'followUp' | 'followUpDisputed' | 'noFollowUpOnce' | 'accepted' | 'writtenOff' | 'settled' | 'finalRejected' | 'rejected'
    | 'conciliationRejected' | 'noFollowUp'
  next: 'NR' | 'SR' | 'finalVote' | 'conciliation' | 'committee' | null // nur bei open
  date: string | null // Tag des massgebenden Beschlusses
  rejectedBy?: ('NR' | 'SR')[] // nur bei finalRejected, NR vor SR
  acceptedBy?: ('NR' | 'SR')[]
}

// stand-<sessionId>.json: Stand der Geschäfte einer Session, für die Abstimmungsliste
export interface StandFile {
  id: string
  kind: 'stand'
  sessionId: number
  rulesVersion: string
  businesses: Record<string, { stand: StandEntry[]; standAsOf: string }>
}

export interface BusinessAcross {
  businessId: number
  source: { name: string; report: string } // jüngster Bericht mit Abstimmungen zum Geschäft
  // Eintrag aus diesem Bericht, unverändert; number und type können fehlen (null)
  business: Omit<Business, 'number' | 'type' | 'officialTopics' | 'urls'> & {
    number: string | null
    type: Business['type'] | null
    officialTopics?: string[]
    urls?: Business['urls']
  }
  stand?: StandEntry[] // fehlt in Exporten vor Regeln 0.18.0; leer, wenn sich nichts Sicheres sagen lässt
  standAsOf?: string // Abruf, auf dem der Stand beruht
  topicFields: { id: string; label: LocalizedText }[]
  groups: Partial<Record<CouncilKey, { code: GroupCode; abbr: LocalizedText }[]>> // Folge nach displayOrder
  totals: Partial<Record<CouncilKey, { votes: number; counted: number }>>
  stations: BusinessStation[] // nach Beginn, NR vor SR
}

export interface BusinessStation {
  report: string
  council: CouncilKey
  sessionId: number
  title: LocalizedText
  start: string
  end: string
  status: Status
  downloadedAt: string
  votes: {
    id: string
    start: string
    voteType: VoteType
    subject: LocalizedText | null
    draft: { number: string | null; title: LocalizedText | null } | null
    result: BothVoteResult
    filtered: boolean
    coalitionType: CoalitionType
    pattern: number | null
    groups?: BothVoteGroup[] // nur bei Schluss- und Gesamtabstimmungen
  }[]
}

// Suchindex pro Sprache (search-<lang>.json, monitor combine, docs/methode.md «Suchindex»). Keine
// Kennzahl, nur Angaben aus den Berichten und Anzahlen. Zeilen statt Objekte (Grösse); die Spalten
// nennt columns, das Frontend liest sie über SEARCH_COLUMNS in lib/search.ts.
export interface SearchIndex {
  id: string // search-<lang>
  kind: 'search'
  lang: Lang
  source: Partial<Record<CouncilKey, { name: string; downloadedAt: string; rulesVersion: string }>>
  sessions: Partial<Record<CouncilKey, number[]>> // Session-IDs pro Rat, aufsteigend
  topicFieldsVersion: string | null
  topicFields: { id: string; label: string | null }[]
  columns: string[] // ["id", "number", "title", "type", "topicFields", "votes", "last"]
  businesses: SearchRow[]
}

// [id, number, title, type, topicFields, votes (Bericht-ID -> Anzahl Abstimmungen), last (grösste Session-ID)]
export type SearchRow = [number, string | null, string | null, string | null, string[], Record<string, number>, number]

// Session-Stories (stories-<sessionId>.json, monitor combine, docs/methode.md «Session-Stories»,
// ab Regeln 0.14.0). Pro Karte nur Daten und ein Typ; die Sätze baut die Website aus festen
// Vorlagen (Vorlagenschlüssel = type + scope). Räte ohne Bericht fehlen überall.
// Zwei Formate (methode.md, «Zwei Formate»): mit rules.maxWeekDecisions (ab Regeln 0.20.0) Stapel für
// Tag, Woche und Session mit den Karten finals und alsoDecided ohne Obergrenze; ohne das Feld (Regeln
// 0.15.0 bis 0.19.0) Tagesstapel und «bisher» mit der Karte sessionDecisions.
// day: nur der Tag; week: die Sitzungstage einer Woche; sofar: alle Tage bis zum Stapeltag
export type StoryScope = 'day' | 'week' | 'sofar'

export interface Stories {
  id: string // stories-<sessionId>
  kind: 'stories'
  sessionId: number
  title: LocalizedText
  legislature: number
  sessionType: string | null
  start: string
  end: string
  status: Status
  reports: Partial<Record<CouncilKey, string>>
  source: Partial<Record<CouncilKey, { name: string; downloadedAt: string; rulesVersion: string }>>
  rulesVersion: string // Regeln der Berichte dieser Legislatur (methode.md, Regelversion der Dateien)
  rules: {
    quietBelow: number
    scaleDigits: number
    minDayCards?: number // nur Exporte bis Regeln 0.14.0
    // ab Regeln 0.15.0
    maxDecisions?: number
    maxAlso?: number // nur Regeln 0.15.0 bis 0.19.0: «Ebenfalls entschieden» ist dort gekürzt
    maxWeekDecisions?: number // ab Regeln 0.20.0: zeigt das Format mit Wochenstapeln
    maxSessionDecisions?: number
    kindWeights?: Record<string, number>
    effortWeight?: number
    effortCap?: number
    contestedWeight?: number
  }
  topicFieldsVersion: string | null
  topicFields: { id: string; label: LocalizedText }[] // feste Folge der Themenfelder
  sittingDays: string[] // Vereinigung beider Räte, aufsteigend
  councils: Partial<Record<CouncilKey, StoriesCouncil>>
  stacks: StoryStack[] // Tage (neuster zuerst), dann Wochen (neuste zuerst), zuletzt die Session
}

export interface StoriesCouncil {
  report: string
  status: Status
  sittingDays: string[]
  displayOrder: GroupCode[]
  minVotes: number
  // groups in displayOrder (nur ausgewertete Fraktionen); other: übrige Sitze, nur Anzahl
  seats: { total: number; groups: { code: GroupCode; abbr: LocalizedText; seats: number }[]; other: number }
}

export interface StoryStack {
  id: string // 'JJJJ-MM-TT', 'week-<n>' oder 'sofar'
  kind: StoryScope
  date: string // Tag des Stapels; bei Woche und Session der letzte Sitzungstag des Zeitraums
  week?: number // nur Wochenstapel
  cards: StoryCard[]
}

// Karten ab Regeln 0.15.0 (Entscheid 14.12.2026, «Entscheide statt Themen»): Tagesstapel overview
// (mit headlines), decision, wholeDay, alsoDecided, pattern, ab Regeln 0.20.0 dazu finals (Tage mit
// Schlussabstimmungen). Ab Regeln 0.20.0 Wochenstapel und Session overview, decision, finals,
// alsoDecided, Session zusätzlich pattern. Bis 0.19.0 Stapel «bisher»
// overview, sessionDecisions, pattern. Exporte bis 0.14.0 (topics, topicBoth, votes, onlyVote, closest,
// overallVote) zeigt die Website nicht mehr: lib/stories.ts blendet die ganze Datei aus.
export type StoryCard =
  | StoryOverview
  | StoryDecision
  | StoryAlsoDecided
  | StoryWholeDay
  | StoryFinals
  | StorySessionDecisions
  | StoryPattern

export type DecisionClass = 'adopted' | 'agreed' | 'difference' | 'rejected'
// official: amtlicher Ratsbeschluss; vote: Ergebnis der Abstimmung (Beschluss noch nicht geliefert)
export type DecisionBasis = 'official' | 'vote'
export type DecisionNextStep = 'agreed' | 'backToOther' | 'otherCouncil' | null
// Was Ja in der Abstimmung des Entscheids hiess: Annahme, Ablehnung (Antrag auf Ablehnung) oder unbekannt
export type YesMeans = 'adopt' | 'reject'

export interface StoryDraft {
  number: number | null
  title: DraftText | null
}

export interface StoryHeadline {
  council: CouncilKey
  businessId: number
  draft: number | null
  class: DecisionClass
}

// Stand eines Entwurfs am letzten Tag des Zeitraums: letzter amtlicher Beschluss mit Klasse, beide Räte.
// Kennt die Schlussabstimmung nicht: steht der Entwurf in finals, gilt dessen result.
// Ohne nächsten Schritt: Liste sessionDecisions (Regeln bis 0.19.0)
export interface StorySessionStatus {
  class: DecisionClass
  council: CouncilKey | null
  date: string | null
}

// Mit nächstem Schritt: Karten decision und alsoDecided der Zeiträume (ab Regeln 0.20.0), dort immer
export interface StoryStatus extends StorySessionStatus {
  nextStep: DecisionNextStep
}

// Kurzform einer Abstimmung in Listen
export interface StoryShortVote {
  yes: number
  no: number
  outcome: 'accepted' | 'rejected' | 'undetermined'
  against: GroupCode[]
}

export interface StoryDecision {
  type: 'decision'
  scope: StoryScope
  council: CouncilKey
  businessId: number
  number: string
  title: LocalizedText
  draft: StoryDraft
  businessType: { code: string; label: LocalizedText } | null
  basis: DecisionBasis
  class: DecisionClass
  nextStep: DecisionNextStep // nur bei basis official
  yesMeans: YesMeans | null // null: keine Abstimmung oder nicht bestimmbar
  effort: number // Abstimmungen des Rats am Tag zum Geschäft
  debateDay: number // n-ter Tag der Session mit Abstimmungen des Rats zum Geschäft
  topicFields: string[]
  vote: StoryVote | null
  // ab Regeln 0.20.0, fehlt nur im Format bis 0.19.0: true = der Entwurf ist der Bundesbeschluss des
  // Parlaments zu einer Volksinitiative (die Abstimmungsempfehlung), nicht die Initiative selbst
  initiativeDecree?: boolean
  // nur Woche und Session (ab Regeln 0.20.0)
  date?: string // Tag des Entscheids
  status?: StoryStatus | null // Stand am letzten Tag des Zeitraums
}

export interface StoryDecisionItem {
  council: CouncilKey
  businessId: number
  number: string
  title: LocalizedText
  draft: StoryDraft
  businessType: { code: string; label: LocalizedText } | null
  basis: DecisionBasis
  class: DecisionClass
}

export type StoryAlsoItem = StoryDecisionItem & {
  vote: StoryShortVote | null
  yesMeans: YesMeans | null
  initiativeDecree?: boolean // wie in StoryDecision; fehlt nur im Format bis 0.19.0
  // nur Woche und Session (ab Regeln 0.20.0)
  date?: string
  status?: StoryStatus | null
}

export interface StoryAlsoDecided {
  type: 'alsoDecided'
  scope: StoryScope
  items: StoryAlsoItem[] // ab Regeln 0.20.0 alle übrigen Entscheide, vorher höchstens rules.maxAlso
}

export interface StoryWholeDay {
  type: 'wholeDay'
  scope: 'day'
  councils: Partial<
    Record<
      CouncilKey,
      {
        businessId: number
        number: string
        title: LocalizedText
        votes: number
        debateDay: number
        debateDays: number // Tage mit Abstimmungen zum Geschäft im ganzen Bericht (Stand Abruf)
        closest: StoryVote | null
      }
    >
  >
}

// Schlussentscheide eines Tages, einer Woche oder der Session (ab Regeln 0.20.0): je Entwurf die
// Schlussabstimmung jedes Rats. Im Tagesstapel steht die Karte nach decision und wholeDay, vor alsoDecided.
// result: rejected, sobald ein Rat ablehnt; adopted, wenn beide Räte annehmen; sonst pending.
// class je Rat stammt immer aus der Schlussabstimmung (vote, nie null); null: aus ihr nicht bestimmbar.
export type FinalResult = 'adopted' | 'rejected' | 'pending'

export interface StoryFinalItem {
  businessId: number
  number: string
  title: LocalizedText
  draft: StoryDraft
  businessType: { code: string; label: LocalizedText } | null
  councils: Partial<Record<CouncilKey, { date: string; basis: DecisionBasis; class: DecisionClass | null; vote: StoryShortVote }>>
  result: FinalResult
  initiativeDecree?: boolean // wie in StoryDecision
}

export interface StoryFinals {
  type: 'finals'
  scope: StoryScope
  items: StoryFinalItem[]
  summary: Record<FinalResult, number>
}

// Nur Exporte bis Regeln 0.19.0 (Stapel «bisher»)
export interface StorySessionDecisions {
  type: 'sessionDecisions'
  scope: 'sofar'
  items: (StoryDecisionItem & {
    date: string // Tag des Hauptentscheids
    // letzter amtlicher Beschluss mit Klasse zum Entwurf, beide Räte, bis zum Stapeltag
    status: StorySessionStatus | null
  })[]
}

export interface StoryOverview {
  type: 'overview'
  scope: StoryScope
  sittingDay: number // Stelle in sittingDays, ab 1
  week: number
  weeks: number
  // Woche und Session ab Regeln 0.20.0: Anzahl Tage und erster Tag des Zeitraums, Anzahl Entscheide mit Abstimmung
  days?: number
  from?: string
  decided?: number
  // days und votes nur Woche und Session ab Regeln 0.20.0
  councils: Partial<Record<CouncilKey, { sitting: boolean; days?: number; votes?: number }>>
  headlines?: StoryHeadline[] // ab Regeln 0.15.0: Hauptentscheide in Kartenfolge
}

export interface StoryVote {
  id: string
  start: string
  businessId: number
  number: string | null
  title: LocalizedText | null // amtlich, unverändert; null ohne Eintrag zum Geschäft
  voteType: VoteType
  subject: LocalizedText | null
  draft: { number: string | null; title: LocalizedText | null } | null
  result: {
    yes: number
    no: number
    abstain: number
    absent: number
    president: number
    outcome: 'accepted' | 'rejected' | 'undetermined'
    qualifiedMajority: boolean
  }
  // nur ausgewertete Fraktionen, in displayOrder
  groups: { group: GroupCode; yes: number; no: number; abstain: number; absent: number; position: Position }[]
  seatsWithoutGroup: number // nur Anzahl, nie ihre Stimme
  groupSumsMatch: boolean // false: «Säulen: nur Stimmen der Fraktionen»
  against: GroupCode[] // Fraktionen mit Position gegen das Ergebnis
}

export interface StoryPattern {
  type: 'pattern'
  scope: 'sofar'
  councils: Partial<Record<CouncilKey, StoryPatternCouncil>>
}

export interface StoryPatternCouncil {
  counted: number
  minVotes: number
  belowMinimum: boolean
  top: {
    index: number
    majority: GroupCode[]
    others: GroupCode[]
    count: number
    share: number | null // null unter minVotes
    tie: boolean
    scale: {
      value: number
      min: number
      max: number
      median: number
      sessions: number
      basis: 'legislature' | 'previous_legislature'
      position: 'above' | 'below' | 'within' | null
    } | null
  } | null
  other: { count: number; maxCount: number }
}
