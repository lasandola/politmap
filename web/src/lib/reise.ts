import type { BusinessAcross, BusinessDraft, BusinessStation, BusinessVorlagen, CouncilKey, DraftText, LocalizedText } from '../data/types'
import { type VlDraft, vorlagenView } from './vorlagen.ts'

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

// Hat eine Vorlage mindestens einen Beschluss der Klasse «Differenz»? (Häppchen «Differenzen» auf der
// Geschäftsseite); ohne Klassen im Export oder ohne Entwürfe nein
export function hasDifference(drafts: readonly BusinessDraft[] | undefined, classes: Map<string, DecisionClass> | null): boolean {
  return !!classes && !!drafts?.some((d) => d.decisions.some((x) => !!x.key && classes.get(x.key) === 'difference'))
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
  cls: DecisionClass // im Weg der Vorlage, siehe inContext
  name: DraftText // amtlicher Beschluss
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
  nodes: ReiseNode[] // nach Tag, am selben Tag in der Folge des Exports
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
    // Der Export ordnet nach Tag, am selben Tag in der Folge der Rohdaten (data/types.ts): nie nach Rat umordnen
    nodes.sort((a, b) => a.date.localeCompare(b.date))
    inContext(nodes)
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

// Die Klasse sagt nur, wie der amtliche Beschluss heisst. Was er im Weg bedeutet, hängt am anderen Rat:
// - Eine Differenz als erster Beschluss überhaupt weicht vom Entwurf ab, nicht vom anderen Rat: Der Rat hat
//   beschlossen, der andere hat sich noch nicht geäussert.
// - Eine Zustimmung einigt die Räte nur, wenn der andere Rat zuvor etwas beschlossen hat. Sonst gilt sie etwas
//   anderem, etwa der Rückweisung an den Bundesrat, und bleibt beim amtlichen Wort.
function inContext(nodes: ReiseNode[]) {
  nodes.forEach((n, i) => {
    const before = nodes.slice(0, i).filter((x) => x.council !== n.council)
    if (n.cls === 'difference' && before.every((x) => x.cls === 'other')) n.cls = 'adopted'
    else if (n.cls === 'agreed' && !before.some((x) => x.cls === 'adopted' || x.cls === 'difference')) n.cls = 'other'
  })
}

// Eine Session dauert höchstens drei Wochen, zwischen zwei Sessionen liegen mehr als drei. So viele Tage dürfen
// zwei Beschlüsse derselben Session höchstens auseinanderliegen. Der Index der Sessionen reicht nur über die
// laufende Legislatur, die Beschlüsse gehen weiter zurück.
const SESSION_DAYS = 21
const sameSession = (a: string, b: string) => Math.abs(Date.parse(b) - Date.parse(a)) <= SESSION_DAYS * 86_400_000

// Der massgebliche Beschluss: Verfahren (Fristverlängerung, Dringlichkeitsklausel, Beginn der Debatte) verdrängt
// keinen Beschluss mit Klasse
const mainOf = (nodes: ReiseNode[]): ReiseNode | null => nodes.findLast((n) => n.cls !== 'other') ?? nodes.at(-1) ?? null

function tailOf(nodes: ReiseNode[]): ReiseTail {
  const end = nodes.at(-1)
  if (!end) return null
  // Wie im Schritt: die letzten Beschlüsse desselben Rats in derselben Session
  const start = nodes.findLastIndex((n) => n.council !== end.council || !sameSession(n.date, end.date)) + 1
  const last = mainOf(nodes.slice(start))!
  const others = nodes.filter((n) => n.council !== last.council)
  if (last.cls === 'agreed') return { kind: 'agreed', finalPending: false }
  if (last.cls === 'difference') return { kind: 'difference', to: other(last.council), rounds: nodes.filter((n) => n.cls === 'difference').length }
  if (last.cls === 'adopted' && !others.length) return { kind: 'pending', to: other(last.council) }
  return { kind: 'last', node: last, otherOpen: !others.length }
}

// Reise einer einzelnen Vorlage: eigene Achse, nur mit den Runden, an denen sie einen Beschluss oder eine
// Abstimmung hat. Die Abstimmungen kommen aus derselben Liste wie die Zeilen darunter (vorlagenView).
// Am selben Tag gilt die Folge der Beschlüsse; ein Rat kann darum an einem Tag zwei Runden haben.
export interface DraftJourney {
  rounds: Round[]
  row: ReiseRow | null
  votes: StationVote[][]
}

export function journeyOfDraft(row: ReiseRow | null, placed: { council: CouncilKey; vote: StationVote }[]): DraftJourney {
  type Slot = Round & { nodes: ReiseNode[]; votes: StationVote[] }
  const slots: Slot[] = []
  for (const n of row?.nodes ?? []) {
    const end = slots.at(-1)
    if (end && end.date === n.date && end.council === n.council && isFinal(end.nodes[0]) === isFinal(n)) end.nodes.push(n)
    else slots.push({ date: n.date, council: n.council, nodes: [n], votes: [] })
  }
  const alone: Slot[] = []
  for (const p of [...placed].sort((a, b) => byTime(a.vote, b.vote))) {
    const date = p.vote.start.slice(0, 10)
    const here = (s: Slot) => s.date === date && s.council === p.council
    const mine = slots.filter(here)
    const slot = mine.findLast((s) => isFinal(s.nodes[0]) === (p.vote.voteType === 'final')) ?? mine.at(-1) ?? alone.find(here)
    if (slot) slot.votes.push(p.vote)
    else alone.push({ date, council: p.council, nodes: [], votes: [p.vote] })
  }
  // Tage nur mit Abstimmungen: am selben Tag nach der Zeit der Abstimmungen, sonst nach den Beschlüssen
  for (const s of alone) {
    const at = slots.findIndex((x) => x.date > s.date || (x.date === s.date && x.votes.length > 0 && byTime(x.votes[0], s.votes[0]) > 0))
    slots.splice(at < 0 ? slots.length : at, 0, s)
  }
  const votes = slots.map((s) => s.votes)
  const nodes = slots.flatMap((s, round) => s.nodes.map((n) => ({ ...n, round })))
  return { rounds: slots.map(({ date, council }) => ({ date, council })), row: row && { ...row, nodes, votes }, votes }
}

// Vorlagen des Abschnitts mit ihrer Reise: alle mit einer Abstimmung oder einem Beschluss, nach Nummer; das Paket
// (Nummer 0) und Abstimmungen ohne Vorlage zuletzt
export function draftsOf(item: Pick<BusinessAcross, 'stations' | 'business'>, vorlagen: BusinessVorlagen | null, classes: Map<string, DecisionClass> | null): { d: VlDraft; journey: DraftJourney }[] {
  const reise = reiseOf(item, classes)
  const list = vorlagenView(item.stations, vorlagen ?? { drafts: [] }, item.business.drafts)
  // Vorstoss: keine Vorlage mit Nummer. Die Beschlüsse zum Geschäft und alle seine Abstimmungen sind ein Weg, auch
  // wenn einem Teil der Abstimmungen die Angabe der Vorlage fehlt
  const only = reise.rows.length === 1 && !reise.rows[0].number ? reise.rows[0] : null
  if (only && list.length && list.every((d) => !d.number)) {
    const votes = list.flatMap((d) => d.votes).sort((a, b) => byTime(a.vote, b.vote))
    const d: VlDraft = list.length === 1 ? list[0] : { ...list[0], title: list.find((x) => x.title)?.title ?? null, groups: [{ kind: 'rest', key: 'rest', article: null, votes }], votes }
    return [{ d, journey: journeyOfDraft(only, votes) }]
  }
  const known = new Set(list.map((d) => d.number))
  for (const r of reise.rows) if (!known.has(r.number)) list.push({ number: r.number, title: r.title, draft: null, groups: [], votes: [] })
  return list
    .sort((a, b) => (a.number || Infinity) - (b.number || Infinity) || 0)
    .map((d) => ({ d, journey: journeyOfDraft(reise.rows.find((r) => r.number != null && r.number === d.number) ?? null, d.votes) }))
    .filter((x) => x.journey.rounds.length > 0)
}

// Einfache Reise auf der Karte der Vorlage: aufeinanderfolgende Runden desselben Rats sind ein Schritt,
// Schlussabstimmungen (und Beschlüsse zur Einigungskonferenz) beider Räte am selben Tag zusammen einer
export interface ReiseStep {
  councils: CouncilKey[] // zwei: «Beide Räte»
  from: string | null // erster und letzter Tag; null: offener Schritt ohne Tag
  to: string | null
  decisions: ReiseNode[] // massgeblicher amtlicher Beschluss je Rat (mainOf), leer ohne Beschluss
  final: boolean // Schlussabstimmung
  outcomes: Partial<Record<CouncilKey, StationVote['result']['outcome']>> // Ergebnis der Schlussabstimmung je Rat
  cls: DecisionClass | null // Zeichen; null: noch kein Beschluss
  // Noch offen (gestrichelt): Rat ohne Beschluss, wieder am Zug nach einer Differenz, Schlussabstimmung steht aus
  open: 'undecided' | 'again' | 'final' | null
  votes: string[] // Abstimmungen des Schritts als «<Rat>-<ID>» (stepVoteKey), IDs gelten nur je Rat
  rounds?: number // zusammengefasste Differenzen: so oft waren die Räte nacheinander uneins
}

export const stepVoteKey = (council: CouncilKey, voteId: string) => `${council}-${voteId}`

// Stelle des Schritts, zu dem eine Abstimmung gehört. Fehlt ihr die Angabe der Vorlage, der Schritt ihres Rats an
// diesem Tag, wenn es genau einen gibt; sonst -1
export function stepOfVote(steps: ReiseStep[], council: CouncilKey, vote: { id: string; start: string; voteType: string }): number {
  const own = steps.findIndex((s) => s.votes.includes(stepVoteKey(council, vote.id)))
  if (own >= 0) return own
  const day = vote.start.slice(0, 10)
  const at = steps.flatMap((s, i) => (s.councils.includes(council) && s.from && s.to && s.from <= day && day <= s.to && s.final === (vote.voteType === 'final') ? [i] : []))
  return at.length === 1 ? at[0] : -1
}

// Amtlicher Wortlaut der Beschlüsse, die beide Räte am selben Tag zum selben Gegenstand fassen, auch wenn sie
// verschieden ausgehen. Gleich lautende Beschlüsse ohne Klasse (Dringlichkeitsklausel) erkennt jointKind selbst.
const FINAL = 'Schlussabstimmung'
const JOINT = [FINAL, 'Einigungskonferenz']
const FINAL_ADOPTED = 'Annahme in der Schlussabstimmung'
const isFinal = (n: ReiseNode | undefined) => !!n?.name.de?.includes(FINAL)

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
      out.push({ ...run[0], councils: ['nr', 'sr'], to: run.at(-1)!.to, decisions: run.flatMap((s) => s.decisions), votes: run.flatMap((s) => s.votes), rounds: run.length })
    else out.push(...(run.length ? run : [steps[i]]))
    i = Math.max(end, i + 1)
  }
  return out
}

// Ohne amtliche Beschlüsse zur Vorlage gibt es keinen Weg (Abstimmungen ohne Angabe der Vorlage), und kein
// Schritt steht ohne Worte da: Tage nur mit Abstimmungen zählen, wenn der Schritt offen oder die Schlussabstimmung ist
export const stepsOf = (journey: DraftJourney, running: boolean): ReiseStep[] => (journey.row ? joinDifferences(allSteps(journey, journey.row, running).filter((s) => s.decisions.length || s.final || s.open)) : [])

function allSteps({ rounds, votes }: DraftJourney, row: ReiseRow, running: boolean): ReiseStep[] {
  const nodes = (i: number) => row.nodes.filter((n) => n.round === i)
  const finals = (i: number) => votes[i].filter((v) => v.voteType === 'final')
  const jointKind = (i: number): string | null => {
    const mine = nodes(i)
    const word = JOINT.find((w) => mine.some((n) => n.name.de?.includes(w)))
    if (word) return word
    if (finals(i).length) return FINAL
    return mine.length && mine.every((n) => n.cls === 'other') ? mine.at(-1)!.name.de : null
  }
  const isJoint = (i: number) => rounds[i + 1]?.date === rounds[i].date && rounds[i + 1].council !== rounds[i].council && jointKind(i) != null && jointKind(i) === jointKind(i + 1)
  const steps: ReiseStep[] = []
  const step = (at: number[]): ReiseStep => {
    const councils = [...new Set(at.map((i) => rounds[i].council))].sort((a, b) => ORDER[a] - ORDER[b])
    const decisions = councils.flatMap((c) => mainOf(at.filter((i) => rounds[i].council === c).flatMap(nodes)) ?? [])
    const end = at.at(-1)!
    const final = jointKind(end) === FINAL
    const outcomes: ReiseStep['outcomes'] = {}
    if (final) for (const i of at) for (const v of finals(i)) outcomes[rounds[i].council] = v.result.outcome
    // Die Regeln ordnen die Schlussabstimmung keiner Klasse zu: Zeichen aus dem Ergebnis der Abstimmung; fehlt sie
    // in den Daten, aus dem amtlichen Beschluss, wenn er die Annahme nennt
    const results = councils.map((c) => outcomes[c] ?? (final && decisions.find((d) => d.council === c)?.name.de?.trim() === FINAL_ADOPTED ? 'accepted' : undefined))
    const cls = results.includes('rejected') ? 'rejected' : results.every((r) => r === 'accepted') ? 'adopted' : (mainOf(decisions)?.cls ?? null)
    return { councils, from: rounds[at[0]].date, to: rounds[end].date, decisions, final, outcomes, cls, open: null, votes: at.flatMap((i) => votes[i].map((v) => stepVoteKey(rounds[i].council, v.id))) }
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
    // Die Schlussabstimmung nur eines Rats steht für sich, sie gehört nicht zur Beratung davor. Eine neue Session ist
    // ein neuer Schritt: Der Zeitraum soll keine jahrelange Beratung vortäuschen
    if (run.length && (rounds[run[0]].council !== rounds[i].council || (jointKind(i) === FINAL && jointKind(run.at(-1)!) !== FINAL) || !sameSession(rounds[run.at(-1)!].date, rounds[i].date))) flush()
    run.push(i)
  }
  flush()

  const tail = row.tail
  if (!running) return steps
  const ahead = (councils: CouncilKey[], open: ReiseStep['open']) => {
    const end = steps.at(-1)
    // Der nächste Rat berät schon, hat aber noch nicht beschlossen: sein Schritt ist der offene
    if (open !== 'final' && end && end.councils.length === 1 && end.councils[0] === councils[0] && !end.decisions.length) end.open = 'undecided'
    else steps.push({ councils, from: null, to: null, decisions: [], final: open === 'final', outcomes: {}, cls: null, open, votes: [] })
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
