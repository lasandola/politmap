// Probe für src/lib/heroScope.ts (Hero der Startseite, Redesign Etappe 2): Session oder Legislatur je Rat
// und die zwei häufigsten Mehrheiten als Folien. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SESSION_AFTER_END_DAYS, addDays, heroItems, heroScope } from '../src/lib/heroScope.ts'

const head = (counted, minVotes = 30, end = '2026-12-18') => ({ end, minVotes, totals: { counted } })

test('Session ab der Mindestzahl des Exports, darunter die Legislatur', () => {
  assert.equal(heroScope(head(29), '2026-12-02', true), 'legislature')
  assert.equal(heroScope(head(30), '2026-12-02', true), 'session')
  // Mindestzahl kommt aus dem Export, nicht aus dem Code
  assert.equal(heroScope(head(30, 40), '2026-12-02', true), 'legislature')
})

test('Session bis zur Frist nach dem Ende, danach die Legislatur', () => {
  const last = addDays('2026-12-18', SESSION_AFTER_END_DAYS)
  assert.equal(heroScope(head(300), last, true), 'session')
  assert.equal(heroScope(head(300), addDays(last, 1), true), 'legislature')
  assert.equal(addDays('2026-12-31', 1), '2027-01-01')
})

test('Ohne Muster der Legislatur bleibt der Hero bei der Session', () => {
  assert.equal(heroScope(head(5), '2026-12-02', false), 'session')
  assert.equal(heroScope(null, '2026-12-02', true), 'legislature')
})

const item = (index, count) => ({ index, majority: ['A'], count, share: count / 100 })

test('Folien: erstes und zweites Muster; Gleichstand auf Platz 2 nur eine Folie', () => {
  const items = [item(0, 50), item(1, 20), item(2, 10)]
  assert.deepEqual(heroItems(100, { first: 0, second: 1, close: false, tie: false, tiedWith: [] }, items, 5).map((x) => x.index), [0, 1])
  const level = [item(0, 50), item(1, 20), item(2, 20)]
  assert.deepEqual(heroItems(100, { first: 0, second: 1, close: false, tie: false, tiedWith: [] }, level, 5).map((x) => x.index), [0])
  assert.deepEqual(heroItems(0, { first: 0, second: 1, close: false, tie: false, tiedWith: [] }, items, 5), [])
})
