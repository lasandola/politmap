import type {
  CouncilKey,
  DecisionBasis,
  DecisionClass,
  DecisionNextStep,
  FinalResult,
  GroupCode,
  Lang,
  Stories,
  StoriesCouncil,
  StoryAlsoItem,
  StoryCard,
  StoryDecision,
  StoryDraft,
  StoryFinalItem,
  StoryFinals,
  StoryOverview,
  StoryPatternCouncil,
  StoryScope,
  StorySessionStatus,
  StoryStack,
  StoryVote,
  StoryWholeDay,
  YesMeans,
} from '../data/types'
import { COUNCILS, inOrder } from './combined.ts'

// Session-Stories (stories-<sessionId>.json, docs/methode.md «Session-Stories»; Clip-Feed vom 30.12.2026).
// Reine Helfer ohne React und ohne Texte, damit die Node-Tests (scripts/stories.test.mjs) sie prüfen
// können: Datei prüfen und in die Darstellungsfolge bringen, Folgen (Tag, Woche, Session) und ihre Clips,
// welche Wörter und Zeichen ein Clip bekommt. Gerechnet wird nichts: Anzahlen, Auswahl und Einordnung
// kommen aus dem Export, die Vorlagen wählen nur nach Bedingungen. Zeiten der Clips: lib/clips.ts.

const CARD_TYPES = new Set(['overview', 'decision', 'wholeDay', 'finals', 'alsoDecided', 'sessionDecisions', 'pattern'])
const SCOPES = new Set(['day', 'week', 'sofar'])
const RESULTS = new Set(['adopted', 'rejected', 'pending'])
const CLASSES = new Set(['adopted', 'agreed', 'difference', 'rejected'])

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x)
const isNum = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x)
const isCouncil = (x: unknown): x is CouncilKey => (COUNCILS as readonly unknown[]).includes(x)
// Jeder vorhandene Rat einer Karte erfüllt ok (Räte ohne Bericht fehlen, das ist erlaubt)
const everyCouncil = (x: unknown, ok: (v: unknown) => boolean): boolean =>
  isObject(x) && Object.entries(x).every(([k, v]) => !isCouncil(k) || v == null || ok(v))

function voteComplete(v: unknown): boolean {
  if (!isObject(v) || typeof v.id !== 'string' || typeof v.number !== 'string' || !isObject(v.title) || !isObject(v.result)) return false
  const r = v.result
  if (!isNum(r.yes) || !isNum(r.no) || !isNum(r.president) || typeof r.outcome !== 'string') return false
  if (!isNum(v.seatsWithoutGroup) || typeof v.groupSumsMatch !== 'boolean') return false
  return Array.isArray(v.groups) && v.groups.every((g) => isObject(g) && typeof g.group === 'string' && isNum(g.yes) && isNum(g.no) && isNum(g.abstain) && isNum(g.absent))
}

// Entscheid eines Entwurfs (decision, Einträge von alsoDecided und sessionDecisions)
function itemComplete(x: unknown): boolean {
  if (!isObject(x) || !isCouncil(x.council) || !isNum(x.businessId) || typeof x.number !== 'string' || !isObject(x.title)) return false
  if (!isObject(x.draft) || (x.basis !== 'official' && x.basis !== 'vote') || typeof x.class !== 'string' || !CLASSES.has(x.class)) return false
  return true
}

const shortVote = (v: unknown) => isObject(v) && isNum(v.yes) && isNum(v.no) && typeof v.outcome === 'string' && Array.isArray(v.against)
const shortVoteComplete = (v: unknown) => v == null || shortVote(v)
// Stand (Woche, Session): fehlt oder ist ein Objekt mit Klasse
const statusComplete = (v: unknown) => v == null || (isObject(v) && typeof v.class === 'string' && CLASSES.has(v.class))

function finalComplete(x: unknown): boolean {
  if (!isObject(x) || !isNum(x.businessId) || typeof x.number !== 'string' || !isObject(x.title) || !isObject(x.draft)) return false
  if (typeof x.result !== 'string' || !RESULTS.has(x.result)) return false
  // Je Rat immer die Schlussabstimmung; class null: aus ihr nicht bestimmbar (zählt weder als angenommen noch als abgelehnt)
  return everyCouncil(x.councils, (v) => isObject(v) && typeof v.date === 'string' && (v.class === null || (typeof v.class === 'string' && CLASSES.has(v.class))) && shortVote(v.vote))
}

// Pflichtfelder je Kartentyp (types.ts): unvollständige Karten fallen weg, statt den Clip abstürzen zu lassen.
// Felder, die erst ab Regeln 0.20.0 kommen (days, from, decided, votes, date, status), sind keine Pflicht:
// fehlen sie, zeigt der Clip seine Rückfallstufe.
export function cardComplete(c: unknown): boolean {
  if (!isObject(c) || typeof c.type !== 'string' || !CARD_TYPES.has(c.type) || typeof c.scope !== 'string' || !SCOPES.has(c.scope)) return false
  switch (c.type) {
    case 'overview':
      return isNum(c.sittingDay) && isNum(c.week) && isNum(c.weeks) && everyCouncil(c.councils, (v) => isObject(v) && typeof v.sitting === 'boolean')
    case 'decision':
      return itemComplete(c) && isNum(c.effort) && isNum(c.debateDay) && (c.vote == null || voteComplete(c.vote)) && statusComplete(c.status)
    case 'wholeDay':
      return everyCouncil(
        c.councils,
        (v) => isObject(v) && isNum(v.businessId) && typeof v.number === 'string' && isObject(v.title) && isNum(v.votes) && isNum(v.debateDay) && (v.closest == null || voteComplete(v.closest)),
      )
    case 'finals':
      return (
        Array.isArray(c.items) && c.items.length > 0 && c.items.every(finalComplete) && isObject(c.summary) && isNum(c.summary.adopted) && isNum(c.summary.rejected) && isNum(c.summary.pending)
      )
    case 'alsoDecided':
      return (
        Array.isArray(c.items) &&
        c.items.length > 0 &&
        c.items.every((x) => itemComplete(x) && shortVoteComplete((x as Record<string, unknown>).vote) && statusComplete((x as Record<string, unknown>).status))
      )
    case 'sessionDecisions':
      return Array.isArray(c.items) && c.items.length > 0 && c.items.every((x) => itemComplete(x) && typeof (x as Record<string, unknown>).date === 'string')
    case 'pattern':
      return everyCouncil(
        c.councils,
        (v) => isObject(v) && isNum(v.counted) && (v.top == null || (isObject(v.top) && Array.isArray(v.top.majority) && isNum(v.top.count))),
      )
  }
  return false
}

// Codes in die Folge von order; Codes ausserhalb dahinter in der Folge der Datei
function codesInOrder(codes: readonly GroupCode[] | undefined, order: readonly GroupCode[]): GroupCode[] {
  return inOrder((codes ?? []).map((code) => ({ code })), order).map((x) => x.code)
}

function voteInOrder(v: StoryVote, order: readonly GroupCode[]): StoryVote {
  const groups = inOrder((v.groups ?? []).map((g) => ({ ...g, code: g.group })), order).map(({ code: _code, ...g }) => g)
  return { ...v, groups, against: codesInOrder(v.against, order) }
}

function cardInOrder(card: StoryCard, councils: Partial<Record<CouncilKey, StoriesCouncil>>): StoryCard {
  const order = (c: CouncilKey) => councils[c]?.displayOrder ?? []
  switch (card.type) {
    case 'decision':
      return { ...card, topicFields: card.topicFields ?? [], vote: card.vote ? voteInOrder(card.vote, order(card.council)) : null }
    case 'wholeDay': {
      const out: StoryWholeDay['councils'] = {}
      for (const c of COUNCILS) {
        const x = card.councils?.[c]
        if (x) out[c] = { ...x, closest: x.closest ? voteInOrder(x.closest, order(c)) : null }
      }
      return { ...card, councils: out }
    }
    case 'alsoDecided':
      return { ...card, items: card.items.map((x) => (x.vote ? { ...x, vote: { ...x.vote, against: codesInOrder(x.vote.against, order(x.council)) } } : x)) }
    case 'finals':
      return {
        ...card,
        items: card.items.map((x) => {
          const out: StoryFinalItem['councils'] = {}
          for (const c of COUNCILS) {
            const v = x.councils?.[c]
            if (v) out[c] = v.vote ? { ...v, vote: { ...v.vote, against: codesInOrder(v.vote.against, order(c)) } } : v
          }
          return { ...x, councils: out }
        }),
      }
    case 'pattern': {
      const out: Partial<Record<CouncilKey, StoryPatternCouncil>> = {}
      for (const c of COUNCILS) {
        const p = card.councils?.[c]
        if (!p) continue
        out[c] = p.top ? { ...p, top: { ...p.top, majority: codesInOrder(p.top.majority, order(c)), others: codesInOrder(p.top.others, order(c)) } } : p
      }
      return { ...card, councils: out }
    }
  }
  return card
}

// Exporte ab Regeln 0.15.0 (Karten mit Entscheiden) erkennt die Website an rules.maxDecisions. Ältere
// Dateien (Themen- und Abstimmungskarten) blendet sie ganz aus, statt halbe Stapel zu zeigen.
export function decisionsFormat(raw: Record<string, unknown>): boolean {
  return isObject(raw.rules) && isNum(raw.rules.maxDecisions)
}

// Format mit Wochenstapeln, Schlussentscheiden und vollständigen Listen (ab Regeln 0.20.0): an
// rules.maxWeekDecisions, nie an der Versionsnummer (docs/methode.md, «Zwei Formate»)
export function weeksFormat(x: { rules?: unknown }): boolean {
  return isObject(x.rules) && isNum(x.rules.maxWeekDecisions)
}

// Datei prüfen und für die Darstellung vorbereiten (wie sessionBothOf). null, wenn es keine Stories-Datei
// im Format ab 0.15.0 ist. Fraktionen der Räte und jeder Abstimmung in die Darstellungsfolge (displayOrder
// des Rats); Karten mit unbekanntem Typ oder ohne Pflichtfelder fallen weg, Stapel ohne Karte ebenso.
// Wochenstapel nur im Format ab 0.20.0 und nur mit ihrer Nummer; Stapel unbekannter Art fallen weg.
export function storiesOf(raw: unknown): Stories | null {
  if (!isObject(raw) || raw.kind !== 'stories' || typeof raw.sessionId !== 'number' || !Array.isArray(raw.stacks) || !decisionsFormat(raw)) return null
  const s = raw as unknown as Stories
  const weeks = weeksFormat(raw)
  const councils: Partial<Record<CouncilKey, StoriesCouncil>> = {}
  for (const c of COUNCILS) {
    const x = s.councils?.[c]
    if (!x?.seats) continue
    const order = x.displayOrder ?? []
    councils[c] = { ...x, sittingDays: x.sittingDays ?? [], seats: { ...x.seats, groups: order.length ? inOrder(x.seats.groups ?? [], order) : [...(x.seats.groups ?? [])] } }
  }
  const stacks: StoryStack[] = []
  for (const st of s.stacks) {
    if (!isObject(st) || !Array.isArray(st.cards) || typeof st.id !== 'string' || typeof st.date !== 'string') continue
    if (st.kind !== 'day' && st.kind !== 'sofar' && !(st.kind === 'week' && weeks && isNum(st.week) && st.id === `week-${st.week}`)) continue
    const cards = (st.cards as unknown[]).filter(cardComplete).map((c) => cardInOrder(c as StoryCard, councils))
    if (cards.length) stacks.push({ ...(st as unknown as StoryStack), cards })
  }
  return { ...s, reports: s.reports ?? {}, source: s.source ?? {}, topicFields: s.topicFields ?? [], sittingDays: s.sittingDays ?? [], councils, stacks }
}

// --- Folgen --------------------------------------------------------------------------------------

// Läuft die Session? Vorläufig und heute (Zürich) zwischen Beginn und Ende, wie lib/schedule.ts
export function isRunning(s: Pick<Stories, 'status' | 'start' | 'end'>, today: string): boolean {
  return s.status === 'provisional' && today >= s.start && today <= s.end
}

// Folgen einer Art in der Folge der Datei (neuste zuerst)
export function stacksOf(stories: Pick<Stories, 'stacks'>, kind: StoryScope): StoryStack[] {
  return stories.stacks.filter((s) => s.kind === kind)
}

// Die drei Poster des Einstiegs: neuster Tag, neuste Woche, Session. Läuft die Session, in dieser Folge;
// danach (Rückblick) Session, Woche, Tag. Fehlt eine Art (keine Wochen in Dateien vor Regeln 0.20.0), fehlt ihr Poster.
export function entryPosters(stories: Pick<Stories, 'stacks'>, running: boolean): StoryStack[] {
  const first = (kind: StoryScope) => stacksOf(stories, kind).slice(0, 1)
  return running ? [...first('day'), ...first('week'), ...first('sofar')] : [...first('sofar'), ...first('week'), ...first('day')]
}

// Tafel «Alle Tage und Wochen»: je Woche der Session ihre Tagesfolgen (zeitlich aufsteigend) und, wenn es
// sie gibt, die Wochenfolge. Die Woche eines Tages steht im Auftakt seiner Folge (overview.week).
export interface BoardWeek {
  week: number
  stack: StoryStack | null
  days: StoryStack[]
}

export function boardWeeks(stories: Pick<Stories, 'stacks'>): BoardWeek[] {
  const by = new Map<number, BoardWeek>()
  const at = (week: number) => {
    let w = by.get(week)
    if (!w) by.set(week, (w = { week, stack: null, days: [] }))
    return w
  }
  for (const s of stories.stacks) {
    if (s.kind === 'week' && s.week != null) at(s.week).stack = s
    else if (s.kind === 'day') {
      const o = s.cards.find((c): c is StoryOverview => c.type === 'overview')
      if (o) at(o.week).days.push(s)
    }
  }
  return [...by.values()].sort((a, b) => a.week - b.week).map((w) => ({ ...w, days: [...w.days].sort((a, b) => a.date.localeCompare(b.date)) }))
}

// --- Kurzname ------------------------------------------------------------------------------------
// Nur Anzeige, der amtliche Titel steht immer daneben (docs/ui.md, «Session-Stories», Spec Stories 2
// Abschnitt 5). Regeln in dieser Folge, je Sprache auf den Titel dieser Sprache:
// 1. Klammer am Titelende (danach höchstens Anführungszeichen und Leerzeichen), Inhalt ohne Anführungs-
//    zeichen höchstens SHORT_PAREN Zeichen, und der Titel enthält das Wort «Änderung» (fr «modification»,
//    it «modifica») nicht: der Inhalt der Klammer («Bilaterale III»).
// 2. Text vor dem ersten «. », höchstens SHORT_LEAD Zeichen und mindestens SHORT_MIN (keine Abkürzung
//    wie «Art. 5»): dieser Text («Bankengesetz»).
// 3. Titel länger als SHORT_LEAD Zeichen: Text vor dem ersten « sowie » oder « mit » (fr « ainsi que »,
//    « avec »; it « nonché », « con ») ausserhalb von Klammern und «», wenn er mindestens SHORT_REST
//    Zeichen hat («Voranschlag 2027»).
// 4. Sonst der ganze Titel (Anzeige auf zwei Zeilen gekürzt, full = true).
// Grössen der Oberfläche, keine Regel der Auswertung: darum hier und nicht in config/rules.yaml.
export const SHORT_PAREN = 30
export const SHORT_LEAD = 40
export const SHORT_MIN = 4
export const SHORT_REST = 12

const JOIN_WORDS: Record<Lang, string[]> = {
  de: [' sowie ', ' mit '],
  fr: [' ainsi que ', ' avec '],
  it: [' nonché ', ' con '],
}

const CHANGE_WORD: Record<Lang, RegExp> = {
  de: /(^|[^\p{L}])änderung([^\p{L}]|$)/iu,
  fr: /(^|[^\p{L}])modification([^\p{L}]|$)/iu,
  it: /(^|[^\p{L}])modifica([^\p{L}]|$)/iu,
}
const QUOTES = /^[\s«»"“”„‹›']+|[\s«»"“”„‹›']+$/gu

// Stelle des ersten Bindeworts ausserhalb von Klammern und Anführungszeichen (nie mitten in «…» oder (…) kürzen)
function joinCut(t: string, lang: Lang): number | null {
  let depth = 0
  for (let i = 0; i < t.length; i++) {
    const ch = t[i]
    if (ch === '(' || ch === '«') depth++
    else if ((ch === ')' || ch === '»') && depth > 0) depth--
    else if (depth === 0 && ch === ' ' && JOIN_WORDS[lang].some((w) => t.startsWith(w, i))) return i
  }
  return null
}

// cutJoin: Regel 3 (Schnitt vor «sowie»/«mit») nur für Vorlagen, nie für Vorstösse (deren Titel sind Sätze).
export function shortName(title: string, lang: Lang, cutJoin = true): { text: string; full: boolean } {
  const t = title.trim()
  const paren = /\(([^()]*)\)[\s«»"“”„‹›']*$/u.exec(t)
  if (paren && !CHANGE_WORD[lang].test(t)) {
    const inner = paren[1].replace(QUOTES, '')
    if (inner && [...inner].length <= SHORT_PAREN) return { text: inner, full: false }
  }
  const dot = t.indexOf('. ')
  if (dot >= 0) {
    const lead = t.slice(0, dot).trim()
    const n = [...lead].length
    if (n >= SHORT_MIN && n <= SHORT_LEAD) return { text: lead, full: false }
  }
  if (cutJoin && [...t].length > SHORT_LEAD) {
    const cut = joinCut(t, lang)
    if (cut != null) {
      const head = t.slice(0, cut).replace(/[\s,;:]+$/u, '')
      if ([...head].length >= SHORT_REST) return { text: head, full: false }
    }
  }
  return { text: t, full: true }
}

// Langer Kurzname (Entscheidkarte, Einordnung): eine Schriftstufe kleiner statt mitten im Wort gekürzt
// (Review R11, 15.12.2026). Lang heisst: mehr als NAME_LONG Zeichen oder ein Wort ab WORD_LONG Zeichen
// («Arbeitsbedingungen»). Nur Darstellung, keine Regel der Auswahl.
export const NAME_LONG = 40
export const WORD_LONG = 15
export function longName(text: string): boolean {
  const t = text.trim()
  if ([...t].length > NAME_LONG) return true
  return t.split(/[\s\-–/]+/u).some((w) => [...w].length >= WORD_LONG)
}

// Initiativen (parlamentarische und Standesinitiativen): amtlich «Folge geben» / «keine Folge geben» statt
// «angenommen/abgelehnt» (Review R15, 15.12.2026); null bei allen anderen Typen
export type InitKind = 'parlInit' | 'cantonInit'
export function initKind(type: { code?: string } | null | undefined): InitKind | null {
  const v = TYPE_VIA[type?.code ?? '']
  return v === 'parlInit' || v === 'cantonInit' ? v : null
}

// «Folge gegeben» / «Keine Folge» gilt nur der Initiative selbst: Entwurf ohne Nummer oder mit Nummer 0.
// Ein Entwurf mit Nummer ab 1 ist die Vorlage dazu (Erlass der Kommission mit Gesamt- und
// Schlussabstimmung): Dort gelten die gewöhnlichen Wörter, null wie bei allen anderen Typen.
export function initOf(x: { businessType?: { code?: string } | null; draft?: Pick<StoryDraft, 'number'> | null }): InitKind | null {
  const n = x.draft?.number
  return n != null && n >= 1 ? null : initKind(x.businessType)
}

// Vorlagen (Geschäft des Bundesrats oder des Parlaments): nur dort gilt Regel 3 des Kurznamens
export const isBill = (type: { code?: string } | null | undefined): boolean =>
  type?.code == null || type.code === 'GESCHAEFTDESBUNDESRA' || type.code === 'GESCHAEFTDESPARLAMEN'

// Hat das Geschäft mehrere Entwürfe? Dann gilt ein Entscheid nur für eine Vorlage, nie fürs ganze Geschäft
// (Schlagzeilen im Auftakt, Stand in Listen). drafts = Anzahl aus der Schale (businesses/<k>.json), null solange unbekannt; dann genügt ein Entwurf
// mit Nummer über 1 oder ein anderer Entwurf (Nummer ab 1) desselben Geschäfts in der Datei (others = Nummern dort).
export function multiDraft(draft: StoryDraft, drafts: number | null, others: readonly (number | null)[] = []): boolean {
  if (drafts != null) return drafts > 1
  if (draft.number != null && draft.number > 1) return true
  return others.some((n) => n != null && n > 0 && n !== draft.number)
}

// Nummern aller Entwürfe eines Geschäfts, die in der Stories-Datei vorkommen (Entscheide und Listen)
export function draftNumbersIn(stories: Pick<Stories, 'stacks'>, businessId: number): (number | null)[] {
  const out = new Set<number | null>()
  for (const st of stories.stacks)
    for (const c of st.cards) {
      const items = c.type === 'decision' ? [c] : c.type === 'alsoDecided' || c.type === 'sessionDecisions' || c.type === 'finals' ? c.items : []
      for (const x of items) if (x.businessId === businessId) out.add(x.draft.number ?? null)
    }
  return [...out]
}

// Zeile «Vorlage: …» (Entscheid-Clip und Listen): sobald der Entwurf anders heisst als das Geschäft
export function listDraft(draftTitle: string | null | undefined, businessTitle: string): boolean {
  return !!draftTitle?.trim() && draftTitle.trim() !== businessTitle.trim()
}

// --- Satz einer Entscheidkarte ------------------------------------------------------------------
// Klartext nur aus class, basis und nextStep (docs/methode.md). Amtlich (official): Rat und Beschluss,
// dann der nächste Schritt. Nach Abstimmung (vote, amtlicher Beschluss noch nicht geliefert) vorsichtig:
// «In der Gesamtabstimmung angenommen», bei einer Motion «Motion angenommen», nie «beschlossen», immer
// mit dem Hinweis, dass der amtliche Beschluss folgt.
// via: Art der Abstimmung oder, bei Vorstössen und Initiativen, der amtliche Typ (Name aus businessType.label;
// der Schlüssel bestimmt nur die Satzform, etwa das Geschlecht im Französischen und Italienischen)
export type SayVia = 'overall' | 'final' | 'motion' | 'postulate' | 'parlInit' | 'cantonInit' | 'vote'
export type DecisionSay =
  | { k: 'official'; council: CouncilKey; cls: DecisionClass; next: DecisionNextStep }
  | { k: 'vote'; council: CouncilKey; result: 'adopted' | 'rejected'; via: SayVia }

// Amtliche Typen (type.code der Rohdaten): nur für den Wortlaut, keine Regel der Auswahl
const TYPE_VIA: Record<string, SayVia> = {
  MOTION: 'motion',
  POSTULAT: 'postulate',
  PARLAMENTARISCHEINIT: 'parlInit',
  STANDESINITIATIVE: 'cantonInit',
}

export function decisionSay(x: {
  council: CouncilKey
  basis: DecisionBasis
  class: DecisionClass
  nextStep?: DecisionNextStep
  businessType: { code: string } | null
  vote?: { voteType: string } | null
  draft?: Pick<StoryDraft, 'number'> | null
}): DecisionSay {
  if (x.basis === 'official') return { k: 'official', council: x.council, cls: x.class, next: x.nextStep ?? null }
  const result = x.class === 'rejected' ? 'rejected' : 'adopted'
  const t = x.vote?.voteType
  const type = TYPE_VIA[x.businessType?.code ?? ''] ?? 'vote'
  // Vorlage zu einer Initiative (Entwurf ab Nummer 1): nie «Folge gegeben» (initOf)
  const own = (type === 'parlInit' || type === 'cantonInit') && !initOf(x) ? 'vote' : type
  const via: SayVia = t === 'final' ? 'final' : t === 'overall' ? 'overall' : own
  return { k: 'vote', council: x.council, result, via }
}

// --- Resultat einer Abstimmung neben dem Entscheid ----------------------------------------------
// yesMeans (Export): 'adopt' Ja hiess Annahme, 'reject' Ja hiess Ablehnung (etwa Antrag auf Ablehnung einer
// Motion), null unbekannt. normal: «angenommen», Fraktionen «dagegen/dafür». reject: Abstimmung benennen
// («Ja = Ablehnung»), Fraktionen «für die Vorlage/für die Ablehnung». bare: Klasse und Ergebnis passen ohne
// yesMeans nicht zusammen (angenommen, aber Abstimmung abgelehnt, oder umgekehrt): nur «Abstimmung: 25 Ja,
// 12 Nein», ohne «angenommen» und ohne Fraktionen dagegen, damit die Karte sich nicht widerspricht. bare auch
// ohne Klasse (Schlussentscheid eines Rats, dessen Klasse aus der Abstimmung nicht bestimmbar ist).
export type ScoreMode = 'normal' | 'reject' | 'bare'

export function scoreMode(cls: DecisionClass | null, yesMeans: YesMeans | null | undefined, outcome: string): ScoreMode {
  if (cls == null) return 'bare'
  const flip = yesMeans === 'reject'
  if ((cls === 'adopted' || cls === 'rejected') && (outcome === 'accepted' || outcome === 'rejected')) {
    const want = (cls === 'adopted') !== flip ? 'accepted' : 'rejected'
    if (outcome !== want) return 'bare'
  }
  return flip ? 'reject' : 'normal'
}

// --- Stand in Woche und Session ------------------------------------------------------------------
// official: letzter amtlicher Beschluss (status). vote: der Eintrag steht nach Abstimmung (basis vote) und
// ist jünger als der letzte amtliche Beschluss (oder es gibt keinen): Tag und Klasse des Eintrags, mit
// Stern «amtlicher Beschluss folgt». pending: weder Beschluss noch Abstimmung.
export type SessionStatus =
  | { k: 'official' | 'vote'; cls: DecisionClass; council: CouncilKey | null; date: string | null }
  | { k: 'pending' }

export function sessionStatus(x: {
  council: CouncilKey
  basis: DecisionBasis
  class: DecisionClass
  date: string
  status: { class: DecisionClass; council: CouncilKey | null; date: string | null } | null
}): SessionStatus {
  if (x.basis === 'vote' && (!x.status || !x.status.date || x.date > x.status.date)) return { k: 'vote', cls: x.class, council: x.council, date: x.date }
  if (x.status) return { k: 'official', cls: x.status.class, council: x.status.council, date: x.status.date }
  return { k: 'pending' }
}

// Wie viele Zeilen einer Liste ganz in ihre Fläche passen (Durchlauf der Listen-Clips: ab der ersten Zeile,
// die nicht mehr passt, gleitet die Liste mit): bottoms = Unterkante jeder Zeile je Gruppe (Folge der Liste),
// limit = Unterkante des Platzes, reserve = unten frei zu haltende Höhe. Passen alle, ohne Reserve; sonst je
// Gruppe die Zeilen vor der ersten, die über limit − reserve hinausragt.
export function fitCounts(bottoms: readonly (readonly number[])[], limit: number, reserve: number): number[] {
  const all = bottoms.every((g) => g.every((b) => b <= limit + 0.5))
  return bottoms.map((g) => {
    if (all) return g.length
    const k = g.findIndex((b) => b > limit - reserve + 0.5)
    return k < 0 ? g.length : k
  })
}

// Schlüssel eines Entwurfs: Geschäft und Entwurfsnummer
const draftKey = (businessId: number, draft: number | null | undefined) => `${businessId}|${draft ?? ''}`

// Der andere Rat (nächster Schritt, Differenzen)
export function otherCouncil(c: CouncilKey): CouncilKey {
  return c === 'nr' ? 'sr' : 'nr'
}

// Zeichen eines Entscheids: Haken (angenommen), Kreuz (abgelehnt), «=» (Räte einig), «≠» (noch nicht einig)
export type DecisionSign = 'yes' | 'no' | 'agreed' | 'difference'

export function decisionSign(cls: DecisionClass): DecisionSign {
  return cls === 'adopted' ? 'yes' : cls === 'rejected' ? 'no' : cls
}

// Schlagzeilen im Auftakt: je Hauptentscheid (headlines, Wahlfolge) die Karte dazu im Stapel
export function headlineCards(overview: StoryOverview, cards: readonly StoryCard[]): StoryDecision[] {
  const decisions = cards.filter((c): c is StoryDecision => c.type === 'decision')
  return (overview.headlines ?? []).flatMap((h) => {
    const d = decisions.find((c) => c.council === h.council && c.businessId === h.businessId && (c.draft.number ?? null) === (h.draft ?? null))
    return d ? [d] : []
  })
}

// Schlagzeilen einer Folge mit ihrem Ergebnis (decisionShown). Tragen mehrere Karten desselben Entwurfs
// denselben Schlussentscheid (Nationalrat und Ständerat am Tag der Schlussabstimmung), steht er einmal.
export function headlinesShown(overview: StoryOverview, cards: readonly StoryCard[], finals: ReadonlyMap<string, StoryFinalItem>): { card: StoryDecision; shown: DecisionShown }[] {
  const seen = new Set<string>()
  return headlineCards(overview, cards).flatMap((card) => {
    const shown = decisionShown(card, finals)
    if (shown.final) {
      const key = draftKey(card.businessId, card.draft.number)
      if (seen.has(key)) return []
      seen.add(key)
    }
    return [{ card, shown }]
  })
}

// --- Kästchen ------------------------------------------------------------------------------------

// Kästchenfeld: eine Zelle je gezählte Abstimmung, eine leere Zelle zwischen zwei Geschäften.
// Spalten für alle Felder einer Karte gleich (gleiche Zellgrösse). Rückgabe: Zellen je Feld.
export function boxCells(perBusiness: { votes: number }[]): number[] {
  const cells: number[] = []
  let i = 0
  perBusiness.forEach((b, j) => {
    if (j > 0) i++
    for (let k = 0; k < b.votes; k++) cells.push(i++)
  })
  return cells
}

export function boxColumnsFor(maxCells: number): number {
  return maxCells <= 96 ? 8 : Math.ceil(Math.sqrt(maxCells / 1.2))
}


// --- Clips einer Folge ---------------------------------------------------------------------------

// Schluss: kommt nicht aus dem Export, die Website hängt ihn an jede Folge
export interface StoryOutro {
  type: 'outro'
  scope: StoryScope
}
export type ViewCard = StoryCard | StoryOutro

// Clips einer Folge, wie Feed und Seite sie zeigen: die Karten des Exports, zuletzt der Schluss. Die
// häufigste Mehrheit steht nur in der Folge der Session (Tagesstapel liefern sie weiter, gezeigt wird sie
// dort nicht: zuerst die Sache, wer mit wem sagen die Fraktionen je Entscheid).
export function viewCards(stack: Pick<StoryStack, 'cards' | 'kind'>): ViewCard[] {
  return [...stack.cards.filter((c) => c.type !== 'pattern' || stack.kind === 'sofar'), { type: 'outro', scope: stack.kind }]
}

// Seite der Mehrheit einer Abstimmung: angenommen Ja, abgelehnt Nein, Stimmengleichheit keine
export function majoritySide(v: StoryVote): 'yes' | 'no' | null {
  return v.result.outcome === 'accepted' ? 'yes' : v.result.outcome === 'rejected' ? 'no' : null
}

// --- Schlussentscheide vor Stand -----------------------------------------------------------------
// Der Stand (status) kennt die Schlussabstimmung nicht (docs/methode.md, Grenzen). Steht ein Entwurf
// (Geschäft und Entwurfsnummer) in der Karte finals derselben Folge, gilt für ihn deren result.

export function finalsOf(stack: Pick<StoryStack, 'cards'>): Map<string, StoryFinalItem> {
  const out = new Map<string, StoryFinalItem>()
  for (const c of stack.cards) if (c.type === 'finals') for (const x of c.items) out.set(draftKey(x.businessId, x.draft.number), x)
  return out
}

export function finalFor(finals: ReadonlyMap<string, StoryFinalItem>, x: { businessId: number; draft: StoryDraft }): StoryFinalItem | null {
  return finals.get(draftKey(x.businessId, x.draft.number)) ?? null
}

// --- Listen (Ebenfalls entschieden, Endgültig beschlossen?) --------------------------------------

// Was eine Zeile über einen Entscheid sagt. final: der Entwurf steht in finals, dann zählt nur dessen
// Ergebnis. Sonst in Woche und Session der Stand (sessionStatus), am Tag der Entscheid selbst.
export interface ItemState {
  final: FinalResult | null
  cls: DecisionClass
  star: boolean // nach Abstimmung, amtlicher Beschluss folgt
  council: CouncilKey | null // Rat des massgebenden Beschlusses
  date: string | null // sein Tag (nur Woche und Session)
  next: DecisionNextStep
}

// status ohne nextStep: Liste sessionDecisions der Dateien vor Regeln 0.20.0
export type ListItem = Pick<StoryAlsoItem, 'council' | 'businessId' | 'draft' | 'basis' | 'class' | 'date'> & {
  status?: (StorySessionStatus & { nextStep?: DecisionNextStep }) | null
}

export function itemState(it: ListItem, finals: ReadonlyMap<string, StoryFinalItem>): ItemState {
  const fin = finalFor(finals, it)
  if (fin) return { final: fin.result, cls: it.class, star: false, council: null, date: null, next: null }
  if (it.date == null) return { final: null, cls: it.class, star: it.basis === 'vote', council: it.council, date: null, next: null }
  const st = sessionStatus({ ...it, date: it.date, status: it.status ?? null })
  if (st.k === 'official') return { final: null, cls: st.cls, star: false, council: st.council, date: st.date, next: (st.council && it.status?.nextStep) || null }
  return { final: null, cls: it.class, star: st.k === 'vote', council: it.council, date: it.date, next: null }
}

// --- Volksinitiativen: Empfehlung statt Entscheid -------------------------------------------------
// initiativeDecree (Export ab Regeln 0.20.0): Der Entwurf ist der Bundesbeschluss des Parlaments zu einer
// Volksinitiative. Angenommen oder abgelehnt wird damit die Abstimmungsempfehlung, nie die Initiative
// selbst: Neben ihrem Namen steht darum nie «Angenommen». Welche Empfehlung (Ja oder Nein) beschlossen
// wurde, steht nicht in den Daten; die Wörter sagen dazu nichts. null: gewöhnliche Wörter (kein
// Bundesbeschluss zu einer Volksinitiative, oder «Räte einig», «noch nicht einig», «noch offen»).
export interface DecreeWord {
  k: 'adopted' | 'rejected'
  final: boolean // aus dem Schlussentscheid der Folge
}

export function decreeWord(x: { initiativeDecree?: boolean }, s: Pick<ItemState, 'final' | 'cls'>): DecreeWord | null {
  if (x.initiativeDecree !== true) return null
  if (s.final) return s.final === 'pending' ? null : { k: s.final, final: true }
  return s.cls === 'adopted' || s.cls === 'rejected' ? { k: s.cls, final: false } : null
}

// --- Entscheid-Clip: was gross steht -------------------------------------------------------------
// Zeichen und Ergebniswort eines Entscheid-Clips, ebenso sein Zeichen in der Liste der Clips, in dieser
// Folge: (a) der Entwurf steht in finals derselben Folge (Tag, Woche oder Session): deren result;
// (b) in Woche und Session sonst der Stand (status.class), ausser der gezeigte Kandidat steht nach
// Abstimmung und ist jünger als der letzte amtliche Beschluss (sessionStatus), dann (c); (c) sonst class
// des Kandidaten (am Tag ohne Schlussentscheid immer). Dieselbe Folge wie in den Zeilen der Listen
// (itemState). class der Karte ist nur der Entscheid jenes Rats an jenem Tag und kann vom Stand
// abweichen (docs/methode.md, «Session-Stories», Grenzen).
// of: Rat und Tag des gezeigten Kandidaten, sobald das Ergebnis nicht von ihm stammt. Die Abstimmung
// darunter trägt dann diese Zeile, und der Kopf nennt den Stand statt Rat und Tag (date null: der Tag der
// Folge, Tagesstapel). null: Ergebnis und Abstimmung gehören zusammen.
export interface DecisionShown extends ItemState {
  source: 'final' | 'status' | 'class'
  of: { council: CouncilKey; date: string | null } | null
}

export function decisionShown(
  card: Pick<StoryDecision, 'scope' | 'council' | 'businessId' | 'draft' | 'basis' | 'class' | 'date' | 'status'>,
  finals: ReadonlyMap<string, StoryFinalItem>,
): DecisionShown {
  if (card.scope === 'day' || card.date == null) {
    // Tag der Schlussabstimmung: Der Schlussentscheid des Tages gilt vor dem Entscheid des Rats
    const fin = finalFor(finals, card)
    if (fin) return { final: fin.result, cls: card.class, star: false, council: null, date: null, next: null, source: 'final', of: { council: card.council, date: card.date ?? null } }
    return { final: null, cls: card.class, star: card.basis === 'vote', council: card.council, date: null, next: null, source: 'class', of: null }
  }
  const st = itemState(card, finals)
  const own = !st.final && st.council === card.council && st.date === card.date && st.cls === card.class
  const source = st.final ? 'final' : sessionStatus({ ...card, date: card.date, status: card.status ?? null }).k === 'official' ? 'status' : 'class'
  return { ...st, source, of: own ? null : { council: card.council, date: card.date } }
}

// Gruppen der Listen in fester Folge: angenommen (auch «Räte einig»), abgelehnt, noch offen («noch nicht
// einig», in finals: nicht aus beiden Räten ein Schlussentscheid). In der Gruppe bleibt die Folge des Exports.
export type ListGroupKey = 'adopted' | 'rejected' | 'open'
export const LIST_GROUPS: readonly ListGroupKey[] = ['adopted', 'rejected', 'open']

export function stateGroup(s: Pick<ItemState, 'final' | 'cls'>): ListGroupKey {
  if (s.final) return s.final === 'pending' ? 'open' : s.final
  return s.cls === 'rejected' ? 'rejected' : s.cls === 'difference' ? 'open' : 'adopted'
}

export interface ListGroup<T> {
  key: ListGroupKey
  items: T[]
}

function grouped<T>(items: readonly T[], key: (x: T) => ListGroupKey): ListGroup<T>[] {
  return LIST_GROUPS.flatMap((k) => {
    const list = items.filter((x) => key(x) === k)
    return list.length ? [{ key: k, items: list }] : []
  })
}

export function alsoGroups<T extends ListItem>(items: readonly T[], finals: ReadonlyMap<string, StoryFinalItem>): ListGroup<T>[] {
  return grouped(items, (x) => stateGroup(itemState(x, finals)))
}

export function finalsGroups(card: Pick<StoryFinals, 'items'>): ListGroup<StoryFinalItem>[] {
  return grouped(card.items, (x) => stateGroup({ final: x.result, cls: 'adopted' }))
}

// Zeilen eines Durchlaufs: je Gruppe der Zwischentitel und ihre Einträge
export function listRows(groups: readonly ListGroup<unknown>[]): number {
  return groups.reduce((n, g) => n + 1 + g.items.length, 0)
}

// --- Entscheid-Clip: wie es weitergeht -----------------------------------------------------------
// Zustand je Rat (kleines Halbrund mit Wort) und der Satz dazu, nur aus class, basis, nextStep und in
// Woche und Session aus status. done: hat entschieden; earlier: hat schon entschieden; next: ist am Zug;
// voted: hat abgestimmt (amtlicher Beschluss folgt); none: ohne Angabe. yes, no: hat in der Schlussabstimmung
// angenommen bzw. abgelehnt (nur bei einem Schlussentscheid der Folge).
export type ArcState = 'done' | 'earlier' | 'next' | 'voted' | 'yes' | 'no' | 'none'
// final: Der Entwurf steht in den Schlussentscheiden der Folge. Das Ergebnis steht dann gross, ein nächster
// Schritt entfällt; bei «noch offen» nennt open die Räte ohne Schlussabstimmung im Zeitraum. Was jeder Rat
// in der Schlussabstimmung entschied, sagen die Räte darunter (arcs): Am Tag der Schlussabstimmung tragen
// die Clips beider Räte dasselbe grosse Wort, und ein Rat genügt für «endgültig abgelehnt».
export type NextSay =
  | { k: 'otherCouncil' | 'backToOther'; other: CouncilKey }
  | { k: 'agreed' }
  | { k: 'pending' }
  | { k: 'final'; result: FinalResult; open: CouncilKey[] }
  | null

export interface DecisionNext {
  title: 'next' | 'status' // «Wie es weitergeht» (Tag) oder «Stand ‹Tag›» (Woche, Session, Tag mit Schlussentscheid)
  say: NextSay
  arcs: Record<CouncilKey, ArcState>
}

export function decisionNext(
  card: Pick<StoryDecision, 'scope' | 'council' | 'basis' | 'class' | 'nextStep' | 'date' | 'status' | 'initiativeDecree'>,
  final: StoryFinalItem | null = null,
): DecisionNext {
  const title = card.scope === 'day' && !final ? 'next' : 'status'
  const arcs = (r: CouncilKey, own: ArcState, other: ArcState) => ({ [r]: own, [otherCouncil(r)]: other }) as Record<CouncilKey, ArcState>
  // Schlussentscheid derselben Folge (auch am Tag): sein Ergebnis, nie der Stand
  if (final) {
    // Rat mit Schlussabstimmung: hat angenommen oder abgelehnt; ohne bestimmbare Klasse nur «hat abgestimmt».
    // Bundesbeschluss zu einer Volksinitiative: «hat entschieden» («angenommen» hiesse dort die Empfehlung,
    // nicht die Initiative, und stünde ohne das Wort «Empfehlung» da).
    const arc = (c: CouncilKey): ArcState => {
      const cls = final.councils[c]?.class
      if (!final.councils[c]) return 'none'
      if (cls == null) return 'voted'
      return card.initiativeDecree === true ? 'done' : cls === 'rejected' ? 'no' : cls === 'adopted' ? 'yes' : 'done'
    }
    const open = final.result === 'pending' ? COUNCILS.filter((c) => !final.councils[c]) : []
    return { title, say: { k: 'final', result: final.result, open }, arcs: { nr: arc('nr'), sr: arc('sr') } }
  }
  let src: { r: CouncilKey; basis: DecisionBasis; cls: DecisionClass; next: DecisionNextStep } = { r: card.council, basis: card.basis, cls: card.class, next: card.nextStep ?? null }
  if (title === 'status' && card.date != null) {
    const st = sessionStatus({ ...card, date: card.date, status: card.status ?? null })
    const s = card.status ?? null
    if (st.k === 'vote') src = { ...src, basis: 'vote' }
    else if (s?.council) src = { r: s.council, basis: 'official', cls: s.class, next: s.nextStep ?? null }
  }
  if (src.basis === 'vote') return { title, say: { k: 'pending' }, arcs: arcs(src.r, 'voted', 'none') }
  if (src.next === 'otherCouncil' || src.next === 'backToOther') return { title, say: { k: src.next, other: otherCouncil(src.r) }, arcs: arcs(src.r, 'done', 'next') }
  if (src.next === 'agreed') return { title, say: { k: 'agreed' }, arcs: { nr: 'done', sr: 'done' } }
  return { title, say: null, arcs: arcs(src.r, 'done', src.cls === 'adopted' ? 'earlier' : 'none') }
}
