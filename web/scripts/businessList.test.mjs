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

test('Vorstoss (ab Regeln 0.17.0): entscheidend, wenn es keine Schluss- oder Gesamtabstimmung gibt, sonst nachrangig', () => {
  const votes = [
    vote('p1', 4, '2026-12-02T09:00', 'proposal'),
    vote('p2', 4, '2026-12-09T09:00', 'proposal'),
    vote('d1', 4, '2026-12-10T09:00', 'detail'),
    vote('p3', 5, '2026-12-12T09:00', 'proposal'),
    vote('o1', 5, '2026-12-03T09:00', 'overall'),
    vote('f1', 6, '2026-12-01T09:00', 'final'),
    vote('p4', 6, '2026-12-15T09:00', 'proposal'),
    vote('o2', 6, '2026-12-16T09:00', 'overall'),
  ]
  const list = businessList([{ council: 'nr', report: { votes, businesses: {} } }])
  const key = (id) => list.find((x) => x.businessId === id).councils[0].key?.id
  assert.equal(key(4), 'p2') // späteste Abstimmung über den Vorstoss
  assert.equal(key(5), 'o1') // Gesamt vor Vorstoss, auch wenn früher
  assert.equal(key(6), 'f1') // Schluss vor Gesamt und Vorstoss
  assert.equal(list.find((x) => x.businessId === 4).finalBoth, false)
})

test('ältere Exporte ohne proposal: nur Detail, keine entscheidende Abstimmung', () => {
  const list = businessList([{ council: 'sr', report: { votes: [vote('a', 7, '2026-12-01T09:00'), vote('b', 7, '2026-12-02T09:00', 'entry')], businesses: {} } }])
  assert.equal(list[0].councils[0].key, null)
})
