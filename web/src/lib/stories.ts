import type { CouncilKey, GroupCode, Stories, StoriesCouncil, StoryCard, StoryPatternCouncil, StoryStack, StoryVote } from '../data/types'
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

const CARD_TYPES = new Set(['overview', 'topics', 'topicBoth', 'votes', 'onlyVote', 'closest', 'overallVote', 'pattern'])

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

// Pflichtfelder je Kartentyp (types.ts): unvollständige Karten fallen weg, statt die Karte abstürzen zu lassen
export function cardComplete(c: unknown): boolean {
  if (!isObject(c) || typeof c.type !== 'string' || !CARD_TYPES.has(c.type) || (c.scope !== 'day' && c.scope !== 'sofar')) return false
  switch (c.type) {
    case 'overview':
      return isNum(c.sittingDay) && isNum(c.week) && isNum(c.weeks) && everyCouncil(c.councils, (v) => isObject(v) && typeof v.sitting === 'boolean')
    case 'topics':
      return everyCouncil(c.councils, (v) => Array.isArray(v) && v.every((id) => typeof id === 'string'))
    case 'topicBoth':
      return typeof c.field === 'string' && everyCouncil(c.councils, isNum)
    case 'votes':
      return everyCouncil(
        c.councils,
        (v) => isObject(v) && isNum(v.votes) && isNum(v.businesses) && Array.isArray(v.perBusiness) && v.perBusiness.every((b) => isObject(b) && isNum(b.votes)),
      )
    case 'onlyVote':
    case 'closest':
    case 'overallVote':
      return isCouncil(c.council) && voteComplete(c.vote)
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
  if (card.type === 'onlyVote' || card.type === 'closest' || card.type === 'overallVote') return { ...card, vote: voteInOrder(card.vote, order(card.council)) }
  if (card.type === 'pattern') {
    const out: Partial<Record<CouncilKey, StoryPatternCouncil>> = {}
    for (const c of COUNCILS) {
      const p = card.councils?.[c]
      if (!p) continue
      out[c] = p.top ? { ...p, top: { ...p.top, majority: codesInOrder(p.top.majority, order(c)), others: codesInOrder(p.top.others, order(c)) } } : p
    }
    return { ...card, councils: out }
  }
  return card
}

// Datei prüfen und für die Darstellung vorbereiten (wie sessionBothOf). null, wenn es keine Stories-Datei
// ist. Fraktionen der Räte und jeder Abstimmung in die Darstellungsfolge (displayOrder des Rats); Karten
// mit unbekanntem Typ (neuere Exporte) oder ohne Pflichtfelder fallen weg, Stapel ohne Karte ebenso.
export function storiesOf(raw: unknown): Stories | null {
  if (!isObject(raw) || raw.kind !== 'stories' || typeof raw.sessionId !== 'number' || !Array.isArray(raw.stacks)) return null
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

// Fläche einer Karte: «bisher» (scope sofar) immer gebrochenes Weiss, sonst nach Typ
export type CardTone = 'overview' | 'topic' | 'result' | 'sofar'

export function cardTone(card: StoryCard): CardTone {
  if (card.scope === 'sofar') return 'sofar'
  if (card.type === 'overview') return 'overview'
  if (card.type === 'topics' || card.type === 'topicBoth') return 'topic'
  return 'result'
}

// Räte, die eine Karte zeigt (Kopfzeile, Quelle), NR vor SR
export function cardCouncils(card: StoryCard): CouncilKey[] {
  if ('vote' in card) return [card.council]
  const councils: Partial<Record<CouncilKey, unknown>> = card.councils
  return COUNCILS.filter((c) => councils[c] != null)
}

// Aufbau einer Karte: Bild links und Aussage rechts (quer) oder Text oben über die ganze Breite
export function cardSplit(card: StoryCard): boolean {
  return !(card.type === 'overview' || card.type === 'topics' || card.type === 'topicBoth')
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

// Knappste Abstimmung: Unterschied Ja − Nein; Zahlwort bis zwölf, darüber Ziffern (Vorlage in i18n)
export const WORDS_UP_TO = 12

export function voteDiff(v: StoryVote): number {
  return Math.abs(v.result.yes - v.result.no)
}

// Abstimmungen am Tag: «Im Nationalrat ein Geschäft, im Ständerat neun», nur wenn sich die
// Geschäftszahlen unterscheiden, sonst «72 und 10 Abstimmungen»; ein Rat allein: Anzahl im Rat
export type VotesVerdict =
  | { k: 'businesses'; councils: { council: CouncilKey; n: number }[] }
  | { k: 'votes'; councils: { council: CouncilKey; n: number }[] }

export function votesVerdict(card: Extract<StoryCard, { type: 'votes' }>): VotesVerdict {
  const cs = COUNCILS.flatMap((c) => {
    const x = card.councils[c]
    return x ? [{ council: c, votes: x.votes, businesses: x.businesses }] : []
  })
  if (cs.length === 2 && cs[0].businesses !== cs[1].businesses) return { k: 'businesses', councils: cs.map((c) => ({ council: c.council, n: c.businesses })) }
  return { k: 'votes', councils: cs.map((c) => ({ council: c.council, n: c.votes })) }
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
