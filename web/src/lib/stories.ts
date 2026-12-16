import type {
  CouncilKey,
  DecisionBasis,
  DecisionClass,
  DecisionNextStep,
  GroupCode,
  Lang,
  Stories,
  StoriesCouncil,
  StoryCard,
  StoryDecision,
  StoryDraft,
  StoryOverview,
  StoryPatternCouncil,
  StorySessionDecisions,
  StoryStack,
  StoryVote,
  StoryWholeDay,
  YesMeans,
} from '../data/types'
import { COUNCILS, inOrder } from './combined.ts'

// Session-Stories (stories-<sessionId>.json, docs/methode.md «Session-Stories», Gestaltung Runde 4
// vom 12.12.2026). Reine Helfer ohne React und ohne Texte, damit die Node-Tests (scripts/stories.test.mjs)
// sie prüfen können: Datei prüfen und in die Darstellungsfolge bringen, welche Satzvorlage eine Karte
// bekommt, Reihenfolge der Kacheln und die Logik des Betrachters. Gerechnet wird nichts: Anzahlen,
// Auswahl und Einordnung kommen aus dem Export, die Vorlagen wählen nur nach Bedingungen.

// Anzeigedauer einer Karte, bevor der Betrachter von selbst weiterblättert (nicht bei «Bewegung reduzieren»).
// Bewusst eine Konstante hier und nicht in config/rules.yaml: eine Grösse der Oberfläche, keine Regel der
// Auswertung; sie ändert keine Zahl und gehört nicht in den Export (Review der Stories, 12.12.2026).
export const STORY_CARD_MS = 7000

const CARD_TYPES = new Set(['overview', 'decision', 'wholeDay', 'alsoDecided', 'sessionDecisions', 'pattern'])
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

const shortVoteComplete = (v: unknown) => v == null || (isObject(v) && isNum(v.yes) && isNum(v.no) && typeof v.outcome === 'string' && Array.isArray(v.against))

// Pflichtfelder je Kartentyp (types.ts): unvollständige Karten fallen weg, statt die Karte abstürzen zu lassen
export function cardComplete(c: unknown): boolean {
  if (!isObject(c) || typeof c.type !== 'string' || !CARD_TYPES.has(c.type) || (c.scope !== 'day' && c.scope !== 'sofar')) return false
  switch (c.type) {
    case 'overview':
      return isNum(c.sittingDay) && isNum(c.week) && isNum(c.weeks) && everyCouncil(c.councils, (v) => isObject(v) && typeof v.sitting === 'boolean')
    case 'decision':
      return itemComplete(c) && isNum(c.effort) && isNum(c.debateDay) && (c.vote == null || voteComplete(c.vote))
    case 'wholeDay':
      return everyCouncil(
        c.councils,
        (v) => isObject(v) && isNum(v.businessId) && typeof v.number === 'string' && isObject(v.title) && isNum(v.votes) && isNum(v.debateDay) && (v.closest == null || voteComplete(v.closest)),
      )
    case 'alsoDecided':
      return Array.isArray(c.items) && c.items.length > 0 && c.items.every((x) => itemComplete(x) && shortVoteComplete((x as Record<string, unknown>).vote))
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

// Datei prüfen und für die Darstellung vorbereiten (wie sessionBothOf). null, wenn es keine Stories-Datei
// im Format ab 0.15.0 ist. Fraktionen der Räte und jeder Abstimmung in die Darstellungsfolge (displayOrder
// des Rats); Karten mit unbekanntem Typ oder ohne Pflichtfelder fallen weg, Stapel ohne Karte ebenso.
export function storiesOf(raw: unknown): Stories | null {
  if (!isObject(raw) || raw.kind !== 'stories' || typeof raw.sessionId !== 'number' || !Array.isArray(raw.stacks) || !decisionsFormat(raw)) return null
  const s = raw as unknown as Stories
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
    const cards = (st.cards as unknown[]).filter(cardComplete).map((c) => cardInOrder(c as StoryCard, councils))
    if (cards.length) stacks.push({ ...(st as unknown as StoryStack), cards })
  }
  return { ...s, reports: s.reports ?? {}, source: s.source ?? {}, topicFields: s.topicFields ?? [], sittingDays: s.sittingDays ?? [], councils, stacks }
}

// --- Stapel und Kacheln -------------------------------------------------------------------------

// Läuft die Session? Vorläufig und heute (Zürich) zwischen Beginn und Ende, wie lib/schedule.ts
export function isRunning(s: Pick<Stories, 'status' | 'start' | 'end'>, today: string): boolean {
  return s.status === 'provisional' && today >= s.start && today <= s.end
}

// Kacheln: während der Session der neuste Tag zuerst, dann «bisher», dann die älteren Tage; danach
// (Rückblick) zuerst «bisher», dann die Tage, der neuste zuerst. Die Datei liefert die Tage neu zuerst.
export function entryStacks(stacks: readonly StoryStack[], running: boolean): StoryStack[] {
  const days = stacks.filter((s) => s.kind === 'day')
  const sofar = stacks.filter((s) => s.kind === 'sofar')
  if (!running) return [...sofar, ...days]
  return [...days.slice(0, 1), ...sofar, ...days.slice(1)]
}

// Fläche einer Karte: «bisher» (scope sofar) immer gebrochenes Weiss, sonst nach Typ. Entscheide
// Nachtblau («Wie es ausging»), der ganze Tag und die weiteren Entscheide Petrol, Einordnung Aubergine.
export type CardTone = 'overview' | 'topic' | 'result' | 'sofar'

export function cardTone(card: Pick<StoryCard, 'type' | 'scope'>): CardTone {
  if (card.scope === 'sofar') return 'sofar'
  if (card.type === 'overview') return 'overview'
  if (card.type === 'wholeDay' || card.type === 'alsoDecided') return 'topic'
  return 'result'
}

// Räte, die eine Karte zeigt (Kopfzeile, Quelle), NR vor SR
export function cardCouncils(card: StoryCard): CouncilKey[] {
  if (card.type === 'decision') return [card.council]
  if (card.type === 'alsoDecided' || card.type === 'sessionDecisions') return COUNCILS.filter((c) => card.items.some((x) => x.council === c))
  const councils: Partial<Record<CouncilKey, unknown>> = card.councils
  return COUNCILS.filter((c) => councils[c] != null)
}

// Aufbau einer Karte: Bild links und Aussage rechts (quer) oder Text oben über die ganze Breite
export function cardSplit(card: Pick<StoryCard, 'type'>): boolean {
  return card.type === 'decision' || card.type === 'wholeDay' || card.type === 'pattern'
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

// Vorlagen (Geschäft des Bundesrats oder des Parlaments): nur dort gilt Regel 3 des Kurznamens
export const isBill = (type: { code?: string } | null | undefined): boolean =>
  type?.code == null || type.code === 'GESCHAEFTDESBUNDESRA' || type.code === 'GESCHAEFTDESPARLAMEN'

// Entwurfstitel unter dem Kurznamen nur, wenn das Geschäft mehrere Entwürfe hat: drafts = Anzahl aus der
// Schale des Geschäfts (businesses/<k>.json), null solange unbekannt; ein Entwurf mit Nummer über 1 heisst
// auch ohne Schale «mehrere». Nie, wenn der Entwurf so heisst wie das Geschäft.
export function showDraft(draft: StoryDraft, businessTitle: string, draftTitle: string, drafts: number | null): boolean {
  if (!draft.title || !draftTitle.trim() || draftTitle.trim() === businessTitle.trim()) return false
  return (drafts != null && drafts > 1) || (draft.number != null && draft.number > 1)
}

// Hat das Geschäft mehrere Entwürfe? Dann gilt ein Entscheid nur für eine Vorlage, nie fürs ganze Geschäft
// (Einordnung, «bisher»). drafts = Anzahl aus der Schale, null solange unbekannt; dann genügt ein Entwurf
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
      const items = c.type === 'decision' ? [c] : c.type === 'alsoDecided' || c.type === 'sessionDecisions' ? c.items : []
      for (const x of items) if (x.businessId === businessId) out.add(x.draft.number ?? null)
    }
  return [...out]
}

// Entwurf in Listen (weitere Entscheide, bisher): eine Zeile, sobald er anders heisst als das Geschäft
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
}): DecisionSay {
  if (x.basis === 'official') return { k: 'official', council: x.council, cls: x.class, next: x.nextStep ?? null }
  const result = x.class === 'rejected' ? 'rejected' : 'adopted'
  const t = x.vote?.voteType
  const via: SayVia = t === 'final' ? 'final' : t === 'overall' ? 'overall' : (TYPE_VIA[x.businessType?.code ?? ''] ?? 'vote')
  return { k: 'vote', council: x.council, result, via }
}

// --- Resultat einer Abstimmung neben dem Entscheid ----------------------------------------------
// yesMeans (Export): 'adopt' Ja hiess Annahme, 'reject' Ja hiess Ablehnung (etwa Antrag auf Ablehnung einer
// Motion), null unbekannt. normal: «angenommen», Fraktionen «dagegen/dafür». reject: Abstimmung benennen
// («Ja = Ablehnung»), Fraktionen «für die Vorlage/für die Ablehnung». bare: Klasse und Ergebnis passen ohne
// yesMeans nicht zusammen (angenommen, aber Abstimmung abgelehnt, oder umgekehrt): nur «Abstimmung: 25 Ja,
// 12 Nein», ohne «angenommen» und ohne Fraktionen dagegen, damit die Karte sich nicht widerspricht.
export type ScoreMode = 'normal' | 'reject' | 'bare'

export function scoreMode(cls: DecisionClass, yesMeans: YesMeans | null | undefined, outcome: string): ScoreMode {
  const flip = yesMeans === 'reject'
  if ((cls === 'adopted' || cls === 'rejected') && (outcome === 'accepted' || outcome === 'rejected')) {
    const want = (cls === 'adopted') !== flip ? 'accepted' : 'rejected'
    if (outcome !== want) return 'bare'
  }
  return flip ? 'reject' : 'normal'
}

// --- Stand in «bisher» (sessionDecisions) -------------------------------------------------------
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

// Wie viele Einträge je Gruppe einer Liste ganz sichtbar sind: bottoms = Unterkante jedes Eintrags je Gruppe
// (Folge der Liste), limit = Unterkante des Platzes, reserve = Höhe der Zeile «+n weitere». Passen alle,
// ohne Reserve; sonst je Gruppe die Einträge vor dem ersten, der über limit − reserve hinausragt.
export function fitCounts(bottoms: readonly (readonly number[])[], limit: number, reserve: number): number[] {
  const all = bottoms.every((g) => g.every((b) => b <= limit + 0.5))
  return bottoms.map((g) => {
    if (all) return g.length
    const k = g.findIndex((b) => b > limit - reserve + 0.5)
    return k < 0 ? g.length : k
  })
}

// Der andere Rat (nächster Schritt, Differenzen)
export function otherCouncil(c: CouncilKey): CouncilKey {
  return c === 'nr' ? 'sr' : 'nr'
}

// Zeichen eines Entscheids in Listen: Ja (angenommen), Nein (abgelehnt), einig, Differenz
export type DecisionSign = 'yes' | 'no' | 'agreed' | 'difference'

export function decisionSign(cls: DecisionClass): DecisionSign {
  return cls === 'adopted' ? 'yes' : cls === 'rejected' ? 'no' : cls
}

// Kopfzeilen der Einordnung: je Hauptentscheid (headlines, Wahlfolge) die Karte dazu im Stapel
export function headlineCards(overview: StoryOverview, cards: readonly StoryCard[]): StoryDecision[] {
  const decisions = cards.filter((c): c is StoryDecision => c.type === 'decision')
  return (overview.headlines ?? []).flatMap((h) => {
    const d = decisions.find((c) => c.council === h.council && c.businessId === h.businessId && (c.draft.number ?? null) === (h.draft ?? null))
    return d ? [d] : []
  })
}

// Listen nach Rat gruppiert, NR vor SR, Folge innerhalb des Rats wie in der Datei
export function byCouncil<T extends { council: CouncilKey }>(items: readonly T[]): { council: CouncilKey; items: T[] }[] {
  return COUNCILS.flatMap((c) => {
    const list = items.filter((x) => x.council === c)
    return list.length ? [{ council: c, items: list }] : []
  })
}

// --- Satzvorlagen -------------------------------------------------------------------------------
// Jede Karte bekommt eine feste Vorlage nach Bedingung; die Texte stehen in web/src/i18n (stories).

// Ergebnis aus Sicht der Fraktionen gegen das Ergebnis (against): bei angenommen «dagegen», bei
// abgelehnt «dafür». «mehrheitlich» nur, wenn eine dieser Fraktionen auch Stimmen für die andere Seite hatte.
export type VoteVerdict =
  | { k: 'only'; group: GroupCode; side: 'against' | 'for'; mostly: boolean }
  | { k: 'groups'; groups: GroupCode[]; side: 'against' | 'for'; mostly: boolean }
  | { k: 'all'; outcome: 'accepted' | 'rejected' }
  | { k: 'outcome'; outcome: StoryVote['result']['outcome'] }

export function voteVerdict(v: StoryVote): VoteVerdict {
  const outcome = v.result.outcome
  if (outcome !== 'accepted' && outcome !== 'rejected') return { k: 'outcome', outcome }
  const side = outcome === 'accepted' ? 'against' : 'for'
  const against = v.against
  if (against.length) {
    const other = (g: StoryVote['groups'][number]) => (outcome === 'accepted' ? g.yes : g.no)
    const mostly = v.groups.some((g) => against.includes(g.group) && other(g) > 0)
    return against.length === 1 ? { k: 'only', group: against[0], side, mostly } : { k: 'groups', groups: against, side, mostly }
  }
  const win = outcome === 'accepted' ? 'yes' : 'no'
  if (v.groups.length && v.groups.every((g) => g.position === win)) return { k: 'all', outcome }
  return { k: 'outcome', outcome }
}

// Häufigste Mehrheit bisher: Rekord nur aus scale.position (above/below) und scale.basis; sonst
// «wie früher», wenn alle eingeordneten Räte im Band liegen; ohne Einordnung der neutrale Titel.
export type PatternVerdict =
  | { k: 'record'; council: CouncilKey | 'both'; dir: 'above' | 'below'; basis: 'legislature' | 'previous_legislature' }
  | { k: 'within'; council: CouncilKey | 'both' }
  | { k: 'plain' }

export function patternVerdict(card: Extract<StoryCard, { type: 'pattern' }>): PatternVerdict {
  const rated = COUNCILS.flatMap((c) => {
    const p = card.councils[c]
    const scale = p && !p.belowMinimum ? p.top?.scale : null
    return scale?.position ? [{ c, position: scale.position, basis: scale.basis }] : []
  })
  const records = rated.filter((r) => r.position !== 'within')
  if (records.length) {
    const [a, b] = records
    const both = records.length === 2 && a.position === b.position && a.basis === b.basis
    return { k: 'record', council: both ? 'both' : a.c, dir: a.position as 'above' | 'below', basis: a.basis }
  }
  if (rated.length) return { k: 'within', council: rated.length === 2 ? 'both' : rated[0].c }
  return { k: 'plain' }
}

// Wort neben dem Band je Rat, nur aus scale.position
export function patternWord(p: StoryPatternCouncil): 'above' | 'below' | 'within' | null {
  if (p.belowMinimum) return null
  return p.top?.scale?.position ?? null
}

// Bereich des Bands: 0 bis zum nächsten Zehntel über Wert und Band, mindestens 60 %
export function bandMax(values: number[]): number {
  const top = Math.max(0.6, ...values.filter((v) => Number.isFinite(v)))
  return Math.min(1, Math.ceil(top * 10 - 1e-9) / 10)
}

// --- Säulen und Kästchen --------------------------------------------------------------------------

// Beschriftungen an einer Säule: Mitte jedes Abschnitts, bei Überlappung auseinandergeschoben (Abstand
// gap), innerhalb von [lo, hi]. Eingabe in Folge von oben nach unten.
export function spreadLabels(ys: number[], gap: number, lo: number, hi: number): number[] {
  const out = [...ys]
  for (let i = 1; i < out.length; i++) if (out[i] < out[i - 1] + gap) out[i] = out[i - 1] + gap
  const over = out.length ? out[out.length - 1] - hi : 0
  if (over > 0) {
    out[out.length - 1] -= over
    for (let i = out.length - 2; i >= 0; i--) if (out[i] > out[i + 1] - gap) out[i] = out[i + 1] - gap
  }
  if (out.length && out[0] < lo) {
    const shift = lo - out[0]
    for (let i = 0; i < out.length; i++) out[i] += shift
  }
  return out
}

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

// --- Betrachter ---------------------------------------------------------------------------------

export interface ViewerState {
  idx: number
  n: number
  playing: boolean
}

export type ViewerAction = { t: 'next' } | { t: 'prev' } | { t: 'goto'; i: number } | { t: 'toggle' } | { t: 'pause' } | { t: 'ended' }

// next/prev/goto: von Hand; ended: Anzeigedauer abgelaufen (nur wenn es läuft). Auf der letzten Karte
// hält das Weiterblättern von selbst an, der Betrachter bleibt offen.
export function viewerReducer(s: ViewerState, a: ViewerAction): ViewerState {
  const clamp = (i: number) => Math.max(0, Math.min(s.n - 1, i))
  switch (a.t) {
    case 'next':
      return s.idx < s.n - 1 ? { ...s, idx: s.idx + 1 } : s
    case 'prev':
      return s.idx > 0 ? { ...s, idx: s.idx - 1 } : s
    case 'goto':
      return clamp(a.i) === s.idx ? s : { ...s, idx: clamp(a.i) }
    case 'toggle':
      return { ...s, playing: !s.playing }
    case 'pause':
      return s.playing ? { ...s, playing: false } : s
    case 'ended':
      if (!s.playing) return s
      return s.idx < s.n - 1 ? { ...s, idx: s.idx + 1 } : { ...s, playing: false }
  }
}

// Tippen: linkes Drittel zurück, rechtes Drittel weiter, Mitte nichts
export function tapZone(x: number, width: number): -1 | 0 | 1 {
  if (width <= 0) return 0
  if (x < width / 3) return -1
  if (x > (2 * width) / 3) return 1
  return 0
}

// Rahmen des Betrachters nach Fenster: quer ab 900 px Breite, Querformat und 600 px Höhe (16:9);
// hoch mit Nachbarn ab 600 px Breite und Höhe; sonst Vollbild (Handy, auch gedreht)
export type ViewerFrame = 'landscape' | 'portrait' | 'full'

export function viewerFrame(w: number, h: number): ViewerFrame {
  if (w >= 900 && w > h && h >= 600) return 'landscape'
  if (w >= 600 && h >= 600) return 'portrait'
  return 'full'
}

// Kartengrösse: quer min(1040, Breite − 240, (Höhe − 215) · 16/9); hoch 9:16 bis 400 × 712
export function cardBox(frame: ViewerFrame, w: number, h: number): { cw: number; ch: number } {
  if (frame === 'landscape') {
    const cw = Math.floor(Math.min(1040, w - 240, ((h - 215) * 16) / 9))
    return { cw, ch: Math.floor((cw * 9) / 16) }
  }
  if (frame === 'portrait') {
    let ch = Math.min(712, h - 96)
    let cw = (ch * 9) / 16
    if (cw > w - 176) {
      cw = w - 176
      ch = (cw * 16) / 9
    }
    return { cw: Math.floor(cw), ch: Math.floor(ch) }
  }
  return { cw: w, ch: h }
}

// Nachbarn: 0,86-fach, Abstand gap; Mitte der Nachbarkarte k (±1, ±2) relativ zur Mitte
export const NEIGHBOR_SCALE = 0.86

export function neighborX(k: number, cw: number, gap: number): number {
  if (k === 0) return 0
  const step = (cw * NEIGHBOR_SCALE) + gap
  const first = cw / 2 + gap + (cw * NEIGHBOR_SCALE) / 2
  return Math.sign(k) * (first + (Math.abs(k) - 1) * step)
}

// --- Tafeln IG6Sache und IG7Schluss ------------------------------------------------------------
// Schlusskarte (Tafel IG7Schluss): kommt nicht aus dem Export, die Website hängt sie an jeden Stapel
export interface StoryOutro {
  type: 'outro'
  scope: StoryStack['kind']
}
export type ViewCard = StoryCard | StoryOutro

// Karten eines Stapels, wie Betrachter und Seite sie zeigen: die Karten des Exports, zuletzt der Schluss
export function viewCards(stack: StoryStack): ViewCard[] {
  return [...stack.cards, { type: 'outro', scope: stack.kind }]
}

// Tag kurz ohne Wochentag («14.12.»), Zeilen der Karte «Wer mit wem»
export function dayNum(iso: string): string {
  const [, mm, dd] = iso.split('-')
  return `${Number(dd)}.${Number(mm)}.`
}

type MatterItem = StorySessionDecisions['items'][number]
export interface Matter {
  item: MatterItem
  vote: StoryVote | null
  yesMeans: YesMeans | null // von der Entscheidkarte (fehlt in älteren Exporten), für «Ja = Ablehnung»
}

// Hauptentscheide der Session bis zum Tag des Stapels (Tafel IG6Sache), in der Folge des Exports, mit der
// Abstimmung von der Entscheidkarte desselben Tags (Rat, Geschäftsnummer und Tag; bei mehreren Karten die
// mit demselben Entwurf). Ohne Abstimmung bleibt der Eintrag ohne Fraktionen.
export function sessionMatters(stories: Pick<Stories, 'stacks'>, until: string): Matter[] {
  const list = stories.stacks.find((s) => s.kind === 'sofar')?.cards.find((c): c is StorySessionDecisions => c.type === 'sessionDecisions')
  const decisions = stories.stacks.flatMap((s) =>
    s.kind === 'day' ? s.cards.flatMap((c) => (c.type === 'decision' && c.vote ? [{ date: s.date, card: c }] : [])) : [],
  )
  const listed = (list?.items ?? []).filter((it) => it.date <= until)
  // Noch kein Eintrag der Liste bis zu diesem Tag (frühe Stapel): die Entscheidkarten der Tage bis dahin,
  // der neuste Tag zuerst
  if (!listed.length) {
    return decisions
      .filter((d) => d.date <= until)
      .map(({ date, card: c }) => ({
        item: { council: c.council, businessId: c.businessId, number: c.number, title: c.title, draft: c.draft, businessType: c.businessType, basis: c.basis, class: c.class, date, status: null },
        vote: c.vote,
        yesMeans: c.yesMeans ?? null,
      }))
  }
  return listed
    .map((it) => {
      const same = decisions.filter((d) => d.date === it.date && d.card.council === it.council && d.card.number === it.number)
      const hit = same.find((d) => d.card.draft.number === it.draft.number) ?? same[0]
      return { item: it, vote: hit?.card.vote ?? null, yesMeans: hit?.card.yesMeans ?? null }
    })
}

// Seite der Mehrheit einer Abstimmung: angenommen Ja, abgelehnt Nein, Stimmengleichheit keine
export function majoritySide(v: StoryVote): 'yes' | 'no' | null {
  return v.result.outcome === 'accepted' ? 'yes' : v.result.outcome === 'rejected' ? 'no' : null
}
