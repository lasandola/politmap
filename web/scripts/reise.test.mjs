// Probe für src/lib/reise.ts: Runden, Knoten und offenes Ende der Reise durch beide Räte auf der
// Geschäftsseite. Zahlen und Schlüssel erfunden, Klassen wie im Export unter source.rules. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { decisionClasses, reiseGeometry, reiseOf, routePath, squareRows } from '../src/lib/reise.ts'

const rules = { stories: { decision_classes: { adopted: ['a1'], agreed: ['g1'], difference: ['d1'], rejected: ['r1'] } } }
const name = (de) => ({ de, fr: de, it: de })
const vote = (id, start, draft) => ({
  id,
  start,
  voteType: 'detail',
  subject: null,
  draft: draft == null ? null : { number: String(draft), title: null },
  result: { yes: 10, no: 5, abstain: 0, outcome: 'accepted' },
  filtered: false,
  coalitionType: 'one_camp',
  pattern: 0,
})
const station = (council, votes) => ({ report: `${council}-1`, council, sessionId: 1, title: name('S'), start: '', end: '', status: 'final', downloadedAt: '', votes })

test('Klassen nur aus den Regeln, ohne Regeln null', () => {
  const c = decisionClasses(rules)
  assert.equal(c.get('d1'), 'difference')
  assert.equal(c.get('x'), undefined)
  assert.equal(decisionClasses({}), null)
  assert.equal(decisionClasses(undefined), null)
})

test('Runden aus Beschlüssen und Abstimmungen, Knoten pro Vorlage, Ende nach letzter Klasse', () => {
  const item = {
    stations: [station('sr', [vote('1', '2026-09-21T09:00:00', 1)]), station('nr', [vote('2', '2026-12-01T10:00:00', 1), vote('3', '2026-12-01T11:00:00', null)])],
    business: {
      drafts: [
        { number: 0, title: name('leer'), firstCouncil: 'SR', decisions: [] },
        {
          number: 1,
          title: name('V1'),
          firstCouncil: 'SR',
          decisions: [
            { date: '2026-09-21', council: 'SR', key: 'a1', name: name('Beschluss') },
            { date: '2026-12-01', council: 'NR', key: 'd1', name: name('Abweichung') },
            { date: null, council: null, key: 'zz', name: name('ohne Tag') },
          ],
        },
        { number: 2, title: name('V2'), firstCouncil: 'SR', decisions: [{ date: '2026-12-02', council: 'SR', key: 'a1', name: name('Beschluss') }] },
        { number: 3, title: name('V3'), firstCouncil: 'NR', decisions: [{ date: '2026-12-02', council: 'SR', key: 'q', name: name('Anderes') }] },
      ],
    },
  }
  const r = reiseOf(item, decisionClasses(rules))
  assert.deepEqual(r.rounds, [
    { date: '2026-09-21', council: 'sr' },
    { date: '2026-12-01', council: 'nr' },
    { date: '2026-12-02', council: 'sr' },
  ])
  assert.deepEqual(r.rows.map((x) => x.number), [1, 2, 3])
  const [v1, v2, v3] = r.rows
  assert.deepEqual(v1.nodes.map((n) => [n.round, n.cls]), [[0, 'adopted'], [1, 'difference']])
  assert.equal(v1.undated.length, 1)
  assert.deepEqual(v1.tail, { kind: 'difference', to: 'sr', rounds: 1 })
  assert.deepEqual(v1.votes.map((c) => c.length), [1, 1, 0])
  assert.deepEqual(v2.tail, { kind: 'pending', to: 'nr' })
  assert.equal(v3.nodes[0].cls, 'other')
  assert.equal(v3.tail.kind, 'last')
  assert.deepEqual(r.loose.map((c) => c.map((v) => v.id)), [[], ['3'], []])
})

test('ohne Entwürfe im Export: alle Abstimmungen lose, keine Zeilen', () => {
  const r = reiseOf({ stations: [station('nr', [vote('1', '2026-12-01T10:00:00', 1)])], business: {} }, null)
  assert.equal(r.hasDrafts, false)
  assert.equal(r.rows.length, 0)
  assert.equal(r.loose[0].length, 1)
})

test('Lage: Mindestschritt, Kästchen pro Reihe, Pfad mit Kurve bei Bahnwechsel', () => {
  const g = reiseGeometry(3, 200, 30, 44, 100)
  assert.equal(g.step, 44)
  assert.ok(g.width > 200)
  assert.equal(squareRows(0, 4), 0)
  assert.equal(squareRows(9, 4), 3)
  assert.equal(routePath([{ x: 0, y: 10 }, { x: 10, y: 10 }, { x: 20, y: 50 }]), 'M0 10 L10 10 C15 10 15 50 20 50')
})
