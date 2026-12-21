import type { BusinessAcross, BusinessDraft, BusinessStation, CouncilKey, DraftText, LocalizedText } from '../data/types'

// Weg der Vorlagen durch die Räte auf der Geschäftsseite (docs/ui.md, Karte je Vorlage): pro Vorlage eine
// kurze Folge von Schritten durch die Räte. Reine Helfer ohne React, geprüft in scripts/reise.test.mjs.
// Gezählt wird nichts: Beschlüsse kommen unverändert aus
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
// Abstimmung hat. Die Abstimmungen kommen aus derselben Liste wie die Zeilen darunter (vorlagenView).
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

// Einfache Reise auf der Karte der Vorlage: aufeinanderfolgende Runden desselben Rats sind ein Schritt,
// Schlussabstimmungen (und Beschlüsse zur Einigungskonferenz) beider Räte am selben Tag zusammen einer
export interface ReiseStep {
  councils: CouncilKey[] // zwei: «Beide Räte»
  from: string | null // erster und letzter Tag; null: offener Schritt ohne Tag
  to: string | null
  decisions: ReiseNode[] // letzter amtlicher Beschluss je Rat, leer ohne Beschluss
  final: boolean // Schlussabstimmung
  outcomes: Partial<Record<CouncilKey, StationVote['result']['outcome']>> // Ergebnis der Schlussabstimmung je Rat
  cls: DecisionClass | null // Zeichen; null: noch kein Beschluss
  // Noch offen (gestrichelt): Rat ohne Beschluss, wieder am Zug nach einer Differenz, Schlussabstimmung steht aus
  open: 'undecided' | 'again' | 'final' | null
  rounds?: number // zusammengefasste Differenzen: so oft waren die Räte nacheinander uneins
}

// Amtlicher Wortlaut der Beschlüsse, die beide Räte am selben Tag zum selben Gegenstand fassen
const JOINT = ['Schlussabstimmung', 'Einigungskonferenz']

// Beraten die Räte das Geschäft noch? Nur dann steht ein offenes Ende. Nie bei Postulaten (sie gehen nur
// an einen Rat, ParlG Art. 123 und 124) und nicht, sobald der amtliche Stand den Abschluss nennt.
const STATUS_OUT = ['Erledigt', 'Überwiesen', 'Zurückgewiesen', 'Bericht', 'Abschreibungsantrag']
export function inCouncils(b: { status?: LocalizedText; type?: { code: string } | null }): boolean {
  const status = b.status?.de?.trim() ?? ''
  return b.type?.code !== 'POSTULAT' && !STATUS_OUT.some((s) => status.startsWith(s))
}

// Ab so vielen Differenzen hintereinander steht das Hin und Her als ein Schritt (reine Darstellung)
const DIFFERENCE_RUN = 3

function joinDifferences(steps: ReiseStep[]): ReiseStep[] {
  const isDifference = (s: ReiseStep) => s.cls === 'difference' && !s.open && s.councils.length === 1
  const out: ReiseStep[] = []
  for (let i = 0; i < steps.length; ) {
    let end = i
    while (end < steps.length && isDifference(steps[end])) end++
    const run = steps.slice(i, end)
    if (run.length >= DIFFERENCE_RUN)
      out.push({ ...run[0], councils: ['nr', 'sr'], to: run.at(-1)!.to, decisions: run.flatMap((s) => s.decisions), rounds: run.length })
    else out.push(...(run.length ? run : [steps[i]]))
    i = Math.max(end, i + 1)
  }
  return out
}

export const stepsOf = (journey: DraftJourney, running: boolean): ReiseStep[] => joinDifferences(allSteps(journey, running))

function allSteps({ rounds, row, votes }: DraftJourney, running: boolean): ReiseStep[] {
  const last = (i: number) => row?.nodes.filter((n) => n.round === i).at(-1) ?? null
  const finals = (i: number) => votes[i].filter((v) => v.voteType === 'final')
  const jointKind = (i: number) => JOINT.find((w) => last(i)?.name.de?.includes(w)) ?? (finals(i).length ? JOINT[0] : null)
  const isJoint = (i: number) => rounds[i + 1]?.date === rounds[i]?.date && jointKind(i) != null && jointKind(i) === jointKind(i + 1)
  const steps: ReiseStep[] = []
  const step = (at: number[]): ReiseStep => {
    const councils = [...new Set(at.map((i) => rounds[i].council))]
    const decisions = councils.flatMap((c) => at.filter((i) => rounds[i].council === c).map(last).filter((n) => n != null).slice(-1))
    const end = at.at(-1)!
    const final = jointKind(end) === JOINT[0]
    const outcomes: ReiseStep['outcomes'] = {}
    if (final) for (const i of at) for (const v of finals(i)) outcomes[rounds[i].council] = v.result.outcome
    // Die Regeln ordnen die Schlussabstimmung keiner Klasse zu: Zeichen aus dem Ergebnis der Abstimmung
    const results = councils.map((c) => outcomes[c])
    const cls = results.includes('rejected') ? 'rejected' : results.every((r) => r === 'accepted') ? 'adopted' : (decisions.at(-1)?.cls ?? null)
    return { councils, from: rounds[at[0]].date, to: rounds[end].date, decisions, final, outcomes, cls, open: null }
  }
  let run: number[] = []
  const flush = () => {
    if (run.length) steps.push(step(run))
    run = []
  }
  for (let i = 0; i < rounds.length; i++) {
    if (isJoint(i)) {
      flush()
      steps.push(step([i, i + 1]))
      i++
      continue
    }
    // Die Schlussabstimmung nur eines Rats steht für sich, sie gehört nicht zur Beratung davor
    if (run.length && (rounds[run[0]].council !== rounds[i].council || (jointKind(i) === JOINT[0] && jointKind(run.at(-1)!) !== JOINT[0]))) flush()
    run.push(i)
  }
  flush()

  const tail = row?.tail
  if (!running || !row) return steps
  const ahead = (councils: CouncilKey[], open: ReiseStep['open']) => {
    const end = steps.at(-1)
    // Der nächste Rat berät schon, hat aber noch nicht beschlossen: sein Schritt ist der offene
    if (open !== 'final' && end && end.councils.length === 1 && end.councils[0] === councils[0] && !end.decisions.length) end.open = 'undecided'
    else steps.push({ councils, from: null, to: null, decisions: [], final: open === 'final', outcomes: {}, cls: null, open })
  }
  if (!tail) {
    if (steps.length && !row.nodes.length) steps.at(-1)!.open = 'undecided'
  } else if (tail.kind === 'agreed') {
    if (tail.finalPending) ahead(['nr', 'sr'], 'final')
  } else if (tail.kind === 'difference') ahead([tail.to], 'again')
  else if (tail.kind === 'pending') ahead([tail.to], 'undecided')
  else if (tail.otherOpen && tail.node.cls === 'rejected') ahead([other(tail.node.council)], 'undecided')
  return steps
}
