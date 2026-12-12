// Probe für src/lib/sessionView.ts: Seiten der Schlussabstimmungen, Reihenfolge der Beschlüsse,
// häufigste Mehrheit und Themen der Session beider Räte. Zahlen erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { councilMajority, decisiveVote, finalOutcomes, finalSide, finalsForDisplay, legSessionLine, legSessionsState, sessionWeek, topTopics } from '../src/lib/sessionView.ts'

const groups = ['G', 'S', 'GL', 'M-E', 'RL', 'V'].map((code) => ({ code }))
const vote = (yes, no, outcome, pos) => ({ id: String(yes), start: '2026-10-02T09:00:00', result: { yes, no, abstain: 0, outcome }, groups: Object.entries(pos).map(([group, position]) => ({ group, position })), opposed: false })
const final = (number, draft, votes) => ({ businessId: Number(number.replace('.', '')), number, title: { de: number }, type: null, draft: draft ? { number: draft, title: null } : null, topicFields: [], votes, opposed: false })

test('finalSide: Mehrheit, dagegen, geteilt und enthalten in der Folge des Rats', () => {
  const v = vote(103, 92, 'accepted', { V: 'no', S: 'yes', G: 'yes', RL: 'no', GL: 'split', 'M-E': 'abstain' })
  const s = finalSide(v, groups)
  assert.deepEqual(s.majority, ['G', 'S'])
  assert.deepEqual(s.opposite, ['RL', 'V'])
  assert.deepEqual(s.split, ['GL'])
  assert.deepEqual(s.abstain, ['M-E'])
})

test('finalSide: abgelehnt dreht die Seiten, Stimmengleichheit hat keine', () => {
  const r = finalSide(vote(40, 120, 'rejected', { G: 'yes', V: 'no' }), groups)
  assert.deepEqual(r.majority, ['V'])
  assert.deepEqual(r.opposite, ['G'])
  const t = finalSide(vote(90, 90, 'undetermined', { G: 'yes', V: 'no' }), groups)
  assert.deepEqual([t.majority, t.opposite], [[], []])
})

test('finalSide: Fraktion ausserhalb der Ratsfolge steht hinten', () => {
  const s = finalSide(vote(30, 10, 'accepted', { X: 'yes', S: 'yes' }), [{ code: 'S' }])
  assert.deepEqual(s.majority, ['S', 'X'])
})

test('decisiveVote und finalOutcomes: letzte Abstimmung pro Rat, NR vor SR', () => {
  const f = final('25.1', null, { sr: [vote(30, 10, 'accepted', {})], nr: [vote(10, 100, 'rejected', {}), vote(100, 10, 'accepted', {})] })
  assert.equal(decisiveVote(f, 'nr').result.yes, 100)
  assert.equal(decisiveVote(f, 'xx'), null)
  assert.deepEqual(finalOutcomes(f), [
    { council: 'nr', outcome: 'accepted' },
    { council: 'sr', outcome: 'accepted' },
  ])
})

test('finalsForDisplay: kleinster Ja-Anteil zuerst, dann Nummer natürlich', () => {
  const a = final('25.1000', null, { nr: [vote(196, 0, 'accepted', {})] })
  const b = final('25.082', null, { nr: [vote(196, 0, 'accepted', {})] })
  const c = final('26.001', null, { nr: [vote(150, 40, 'accepted', {})], sr: [vote(23, 20, 'accepted', {})] })
  const d = final('26.002', '2', { nr: [vote(100, 90, 'accepted', {})] })
  const e = final('26.002', '10', { nr: [vote(100, 90, 'accepted', {})] })
  assert.deepEqual(
    finalsForDisplay([a, b, c, e, d]).map((f) => `${f.number}/${f.draft?.number ?? ''}`),
    ['26.002/2', '26.002/10', '26.001/', '25.082/', '25.1000/'],
  )
})

test('councilMajority: erstes Muster, Gleichstand und übrige Zusammensetzung', () => {
  const items = [
    { index: 0, majority: ['G', 'S'], count: 20 },
    { index: 1, majority: ['RL', 'V'], count: 30 },
  ]
  const base = { totals: { counted: 80 }, patterns: { items, other: { maxCount: 5 } } }
  assert.deepEqual(councilMajority({ ...base, headline: { first: 1, second: 0, tie: false, close: false, tiedWith: [] } }), { majority: ['RL', 'V'], count: 30, counted: 80, tied: 0, among: false })
  assert.equal(councilMajority({ ...base, headline: { first: 1, second: 0, tie: true, close: false, tiedWith: [0] } }).tied, 1)
  assert.equal(councilMajority({ ...base, patterns: { items, other: { maxCount: 30 } }, headline: { first: 1, second: null, tie: false, close: false, tiedWith: [] } }).among, true)
  assert.equal(councilMajority({ ...base, headline: null }), null)
  assert.equal(councilMajority({ ...base, totals: { counted: 0 }, headline: { first: 1, tiedWith: [] } }), null)
})

test('topTopics: ohne leere Felder, nach Anzahl, dann Bezeichnung', () => {
  const f = [
    { id: 'a', l: 'Zoll', businesses: 5 },
    { id: 'b', l: 'Arbeit', businesses: 5 },
    { id: 'c', l: 'Bau', businesses: 9 },
    { id: 'd', l: 'Dorf', businesses: 0 },
  ]
  assert.deepEqual(
    topTopics(f, (x) => x.l, 'de-CH', 5).map((x) => x.id),
    ['c', 'b', 'a'],
  )
  assert.equal(topTopics(f, (x) => x.l, 'de-CH', 1).length, 1)
})

test('sessionWeek: Woche des Abruftags, auf die Session begrenzt', () => {
  assert.deepEqual(sessionWeek('2026-11-30', '2026-12-18', '2026-12-12'), { week: 2, weeks: 3 })
  assert.deepEqual(sessionWeek('2026-11-30', '2026-12-18', '2026-12-14'), { week: 3, weeks: 3 })
  assert.deepEqual(sessionWeek('2026-11-30', '2026-12-18', '2026-12-21'), { week: 3, weeks: 3 })
  assert.deepEqual(sessionWeek('2026-11-30', '2026-12-18', '2026-11-28'), { week: 1, weeks: 3 })
  // Sondersession, eine Woche
  assert.deepEqual(sessionWeek('2026-05-04', '2026-05-07', '2026-05-06'), { week: 1, weeks: 1 })
})

test('legSessionLine: Erlasse, laufend mit oder ohne Schlussabstimmungen, keine', () => {
  const s = (status, entries, opposed, sessionType = 'ordentlich') => ({ status, end: '2026-12-18', sessionType, finals: { entries, opposed } })
  assert.deepEqual(legSessionLine(s('final', 11, 8), 'SO'), { kind: 'finals', entries: 11, opposed: 8 })
  assert.deepEqual(legSessionLine(s('provisional', 3, 0), 'SO'), { kind: 'finals', entries: 3, opposed: 0 })
  assert.deepEqual(legSessionLine(s('provisional', 0, 0), 'SO'), { kind: 'running', end: '2026-12-18', finalsAtEnd: true })
  assert.deepEqual(legSessionLine(s('provisional', 0, 0, 'SO'), 'SO'), { kind: 'running', end: '2026-12-18', finalsAtEnd: false })
  assert.deepEqual(legSessionLine(s('final', 0, 0, 'SO'), 'SO'), { kind: 'none' })
})

test('legSessionsState: Anzahl und ob die letzte noch läuft', () => {
  assert.deepEqual(legSessionsState([{ status: 'final' }, { status: 'provisional' }]), { count: 2, running: true })
  assert.deepEqual(legSessionsState([{ status: 'provisional' }, { status: 'final' }]), { count: 2, running: false })
  assert.deepEqual(legSessionsState([]), { count: 0, running: false })
})
