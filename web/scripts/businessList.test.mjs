// Probe für src/lib/businessList.ts: Geschäfte der Session beider Räte. Zahlen erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { businessList, sortList } from '../src/lib/businessList.ts'

const t = (de) => ({ de, fr: de, it: de })
const vote = (id, businessId, start, voteType = 'detail') => ({ id, businessId, business: { number: `26.0${businessId}`, title: t(`G${businessId}`) }, start, voteType })
const nr = {
  votes: [vote('1', 1, '2026-12-01T10:00'), vote('2', 1, '2026-12-01T11:00', 'overall'), vote('3', 2, '2026-12-03T09:00'), vote('4', 3, '2026-12-18T08:00', 'final'), { ...vote('5', 0, '2026-12-02T08:00'), businessId: null }],
  businesses: { 1: { topicFields: ['finance'] } },
}
const sr = { votes: [vote('6', 1, '2026-12-02T10:00', 'overall'), vote('7', 3, '2026-12-18T09:00', 'final'), vote('8', 3, '2026-12-04T09:00', 'overall')], businesses: {} }

test('pro Geschäft Abstimmungen je Rat, massgebliche Abstimmung und letzte Zeit', () => {
  const list = businessList([{ council: 'sr', report: sr }, { council: 'nr', report: nr }])
  const g1 = list.find((x) => x.businessId === 1)
  assert.equal(g1.total, 3)
  assert.deepEqual(g1.councils.map((c) => [c.council, c.votes, c.key.id]), [['nr', 2, '2'], ['sr', 1, '6']])
  assert.deepEqual(g1.topicFields, ['finance'])
  assert.equal(g1.last, '2026-12-02T10:00')
  assert.equal(g1.finalBoth, false)
  const g3 = list.find((x) => x.businessId === 3)
  assert.equal(g3.councils.find((c) => c.council === 'sr').key.id, '7') // Schluss vor Gesamt
  assert.equal(g3.finalBoth, true)
  assert.equal(list.length, 3) // ohne Geschäft nicht in der Liste
})

test('Reihenfolge: meiste Abstimmungen oder neueste zuerst', () => {
  const list = businessList([{ council: 'nr', report: nr }, { council: 'sr', report: sr }])
  assert.deepEqual(sortList(list, 'most').map((x) => x.businessId), [3, 1, 2])
  assert.deepEqual(sortList(list, 'new').map((x) => x.businessId), [3, 2, 1])
})
