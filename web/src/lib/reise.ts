import type { BusinessAcross, BusinessDraft, BusinessStation, CouncilKey, DraftText, LocalizedText } from '../data/types'

// «Reise durch beide Räte» auf der Geschäftsseite (docs/ui.md, Learning Nuggets): pro Vorlage eine
// Zickzack-Linie zwischen den Bahnen der Räte. Reine Helfer ohne React, geprüft in scripts/reise.test.mjs. Gezählt wird nichts: Beschlüsse kommen unverändert aus
// business.drafts der Schale, Abstimmungen aus den Stationen. Die Klasse eines Beschlusses
// (beschlossen, zugestimmt, Differenz, abgelehnt) steht in den Regeln (rules.yaml
// stories.decision_classes, im Export unter source.rules), nie im Code.

export type StationVote = BusinessStation['votes'][number]
export type DecisionClass = 'adopted' | 'agreed' | 'difference' | 'rejected' | 'other'
export const DECISION_CLASSES = ['adopted', 'agreed', 'difference', 'rejected'] as const

// Schlüssel der Beschlüsse je Klasse aus source.rules; null, wenn der Export sie nicht trägt
export function decisionClasses(rules: unknown): Map<string, DecisionClass> | null {
  const stories = rules && typeof rules === 'object' ? (rules as Record<string, unknown>).stories : null
  const dc = stories && typeof stories === 'object' ? (stories as Record<string, unknown>).decision_classes : null
  if (!dc || typeof dc !== 'object') return null
  const map = new Map<string, DecisionClass>()
  for (const cls of DECISION_CLASSES) {
    const keys = (dc as Record<string, unknown>)[cls]
    if (Array.isArray(keys)) for (const k of keys) map.set(String(k), cls)
  }
  return map.size ? map : null
}

// Eine Runde: ein Rat an einem Tag (Beschluss oder Abstimmungen)
export interface Round {
  date: string // JJJJ-MM-TT
  council: CouncilKey
}

export interface ReiseNode {
  round: number // Index in rounds
  council: CouncilKey
  date: string
  cls: DecisionClass
  name: DraftText
}

// Offenes Ende einer Vorlage nach ihrem letzten eingeordneten Beschluss
export type ReiseTail =
  // Räte einig. finalPending nur, wenn eine Schlussabstimmung sicher aussteht (finalVotePending)
  | { kind: 'agreed'; finalPending: boolean }
  | { kind: 'difference'; to: CouncilKey; rounds: number } // zurück an den anderen Rat
  | { kind: 'pending'; to: CouncilKey } // erster Beschluss, der andere Rat noch ohne Beschluss
  | { kind: 'last'; node: ReiseNode; otherOpen: boolean } // abgelehnt oder anderer Beschluss: nur Text
  | null

export interface ReiseRow {
  number: number | null
  title: DraftText | null
  nodes: ReiseNode[] // nach Runde
  undated: { council: string | null; date: string | null; name: DraftText }[] // Beschlüsse ohne Rat oder Tag
  votes: StationVote[][] // pro Runde, nach Zeit
  tail: ReiseTail
}

export interface Reise {
  rounds: Round[]
  rows: ReiseRow[]
  // Abstimmungen ohne passende Vorlage (oder alle, wenn der Export keine Entwürfe trägt)
  loose: StationVote[][] | null
  hasDrafts: boolean
}

const other = (c: CouncilKey): CouncilKey => (c === 'nr' ? 'sr' : 'nr')
const councilOf = (c: string | null): CouncilKey | null => (c === 'NR' ? 'nr' : c === 'SR' ? 'sr' : null)
const ORDER: Record<CouncilKey, number> = { nr: 0, sr: 1 }
const byTime = (a: StationVote, b: StationVote) => a.start.localeCompare(b.start) || a.id.localeCompare(b.id)

// Amtlicher Stand des Geschäfts (business.status, unverändert aus den Rohdaten), in allen Sprachen gleich
const STATUS_DONE = 'Erledigt'
const STATUS_FINAL_PLANNED = 'Geplant für die Schlussabstimmung'

// Steht nach der Einigung der Räte eine Schlussabstimmung sicher noch aus? Nur Vorlagen mit
// Schlussabstimmung (ParlG Art. 81): sicher erkennbar sind Bundesgesetze am amtlichen Titel des
// Entwurfs; bei anderen Vorlagen nur, wenn der amtliche Stand sie ausdrücklich ansetzt und das Geschäft
// nur diesen Entwurf hat. Einfache Bundesbeschlüsse (etwa der Voranschlag) haben keine, Bundesbeschlüsse
// sind am Titel nicht unterscheidbar: dann keine Behauptung. Nie bei erledigtem Geschäft oder wenn eine
// Schlussabstimmung zur Vorlage schon in den Daten steht.
export function finalVotePending(draft: Pick<BusinessDraft, 'title'>, drafts: number, status: LocalizedText | undefined, votes: StationVote[]): boolean {
  if (status?.de === STATUS_DONE) return false
  if (votes.some((v) => v.voteType === 'final')) return false
  if ((draft.title?.de ?? '').trim().startsWith('Bundesgesetz')) return true
  return drafts === 1 && status?.de === STATUS_FINAL_PLANNED
}

export function reiseOf(item: Pick<BusinessAcross, 'stations'> & { business: { drafts?: BusinessDraft[]; status?: LocalizedText } }, classes: Map<string, DecisionClass> | null): Reise {
  const drafts = item.business.drafts
  const votes: { council: CouncilKey; v: StationVote }[] = item.stations.flatMap((s) => s.votes.map((v) => ({ council: s.council, v })))
  const keys = new Map<string, Round>()
  const add = (date: string, council: CouncilKey) => keys.set(`${date}|${council}`, { date, council })
  for (const { council, v } of votes) add(v.start.slice(0, 10), council)
  for (const d of drafts ?? [])
    for (const x of d.decisions) {
      const c = councilOf(x.council)
      if (c && x.date) add(x.date, c)
    }
  const rounds = [...keys.values()].sort((a, b) => a.date.localeCompare(b.date) || ORDER[a.council] - ORDER[b.council])
  const at = new Map(rounds.map((r, i) => [`${r.date}|${r.council}`, i]))
  const cells = (list: { council: CouncilKey; v: StationVote }[]) => {
    const out: StationVote[][] = rounds.map(() => [])
    for (const { council, v } of list) out[at.get(`${v.start.slice(0, 10)}|${council}`)!].push(v)
    for (const c of out) c.sort(byTime)
    return out
  }
  if (!drafts) return { rounds, rows: [], loose: votes.length ? cells(votes) : null, hasDrafts: false }

  const numbers = new Set(drafts.map((d) => (d.number == null ? '' : String(d.number))))
  const rows: ReiseRow[] = []
  for (const d of drafts) {
    const mine = votes.filter(({ v }) => v.draft?.number != null && d.number != null && String(v.draft.number) === String(d.number))
    const nodes: ReiseNode[] = []
    const undated: ReiseRow['undated'] = []
    for (const x of d.decisions) {
      const c = councilOf(x.council)
      if (!c || !x.date) {
        undated.push({ council: x.council, date: x.date, name: x.name })
        continue
      }
      nodes.push({ round: at.get(`${x.date}|${c}`)!, council: c, date: x.date, cls: (x.key && classes?.get(x.key)) || 'other', name: x.name })
    }
    nodes.sort((a, b) => a.round - b.round)
    if (!nodes.length && !mine.length && !undated.length) continue
    const tail = tailOf(nodes)
    rows.push({
      number: d.number,
      title: d.title,
      nodes,
      undated,
      votes: cells(mine),
      tail: tail?.kind === 'agreed' ? { kind: 'agreed', finalPending: finalVotePending(d, drafts.length, item.business.status, mine.map((x) => x.v)) } : tail,
    })
  }
  const rest = votes.filter(({ v }) => v.draft?.number == null || !numbers.has(String(v.draft.number)))
  return { rounds, rows, loose: rest.length ? cells(rest) : null, hasDrafts: true }
}

function tailOf(nodes: ReiseNode[]): ReiseTail {
  const last = nodes.at(-1)
  if (!last) return null
  if (last.cls === 'agreed') return { kind: 'agreed', finalPending: false }
  if (last.cls === 'difference') return { kind: 'difference', to: other(last.council), rounds: nodes.filter((n) => n.cls === 'difference').length }
  if (last.cls === 'adopted' && !nodes.some((n) => n.council !== last.council)) return { kind: 'pending', to: other(last.council) }
  return { kind: 'last', node: last, otherOpen: !nodes.some((n) => n.council !== last.council) }
}

// Reise einer einzelnen Vorlage: eigene Achse, nur mit den Runden, an denen sie einen Beschluss oder eine
// Abstimmung hat. Die Abstimmungen kommen aus derselben Liste wie die Zeilen darunter (vorlagenView), damit
// Kästchen und Anzahl übereinstimmen.
export interface DraftJourney {
  rounds: Round[]
  row: ReiseRow | null
  votes: StationVote[][]
}

export function journeyOfDraft(row: ReiseRow | null, placed: { council: CouncilKey; vote: StationVote }[]): DraftJourney {
  const key = (r: Round) => `${r.date}|${r.council}`
  const map = new Map<string, Round>()
  for (const n of row?.nodes ?? []) map.set(key(n), { date: n.date, council: n.council })
  for (const p of placed) {
    const r = { date: p.vote.start.slice(0, 10), council: p.council }
    map.set(key(r), r)
  }
  const rounds = [...map.values()].sort((a, b) => a.date.localeCompare(b.date) || ORDER[a.council] - ORDER[b.council])
  const at = new Map(rounds.map((r, i) => [key(r), i]))
  const votes: StationVote[][] = rounds.map(() => [])
  for (const p of placed) votes[at.get(`${p.vote.start.slice(0, 10)}|${p.council}`)!].push(p.vote)
  for (const c of votes) c.sort(byTime)
  const nodes = (row?.nodes ?? []).map((n) => ({ ...n, round: at.get(key(n))! }))
  return { rounds, row: row && { ...row, nodes, votes }, votes }
}

// Offenes Ende rechts der letzten Runde (Schlussabstimmung oder der andere Rat)
export const opensAhead = (t: ReiseTail) => t?.kind === 'difference' || t?.kind === 'pending' || (t?.kind === 'agreed' && t.finalPending)

// Lage der Grafik (Pixel). Spalte pro Runde plus eine für «Schluss»; Kästchen über der oberen und
// unter der unteren Bahn, so viele pro Reihe, wie in eine Spalte passen.
export interface ReiseGeometry {
  x0: number
  step: number
  width: number
  xs: number[]
  xEnd: number
  per: number // Kästchen pro Reihe
  sq: number // Seite eines Kästchens
  gap: number // Abstand der Kästchen
}

export const SQ = 8
export const SQ_GAP = 2

export function reiseGeometry(rounds: number, available: number, labelWidth: number, minStep: number, maxStep: number, end = true, sq = SQ, gap = SQ_GAP): ReiseGeometry {
  const x0 = labelWidth + 22
  const cols = rounds + (end ? 1 : 0)
  const step = Math.max(minStep, Math.min(maxStep, (available - x0 - 28) / Math.max(1, cols - 0.5)))
  const xs = Array.from({ length: rounds }, (_, i) => x0 + i * step)
  const xEnd = x0 + rounds * step
  const per = Math.max(2, Math.floor((step - 6) / (sq + gap)))
  return { x0, step, width: Math.ceil((end ? xEnd : xEnd - step) + 28), xs, xEnd, per, sq, gap }
}

// Reihen von Kästchen, die eine Runde braucht
export function squareRows(n: number, per: number): number {
  return n ? Math.ceil(n / per) : 0
}

// Pfad durch die Knoten: gerade auf derselben Bahn, sonst eine S-Kurve
export function routePath(points: { x: number; y: number }[]): string {
  let d = ''
  points.forEach((p, i) => {
    if (i === 0) {
      d = `M${p.x} ${p.y}`
      return
    }
    const q = points[i - 1]
    const mx = (q.x + p.x) / 2
    d += q.y === p.y ? ` L${p.x} ${p.y}` : ` C${mx} ${q.y} ${mx} ${p.y} ${p.x} ${p.y}`
  })
  return d
}
