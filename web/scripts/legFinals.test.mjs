// Probe für die Schlussabstimmungen nach Muster auf der Legislatur beider Räte (src/lib/legFinals.ts):
// massgeblich die letzte Abstimmung des Paars je Rat, grau für übrige und gefilterte, ältere Exporte
// ohne finalVotes ohne Block. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { finalsByPattern } from '../src/lib/legFinals.ts'

const v = (id, pattern, filtered = false) => ({ id, pattern, filtered })
const shown = [{ index: 0 }, { index: 1 }, { index: 2 }, { index: 3 }]
const sessions = [
  {
    sessionId: 5215,
    councils: ['nr', 'sr'],
    opposed: [true, false, true, false],
    finalVotes: [
      { nr: [v('1', 3), v('2', 0)], sr: [v('11', 1)] }, // NR: die letzte zählt
      { nr: [v('3', null, true)], sr: [v('12', 2)] }, // gefiltert: grau
      { sr: [v('13', 0)] }, // nur Ständerat
      { nr: [v('4', 5)], sr: [v('14', null)] }, // Muster ausserhalb der gezeigten vier: grau
    ],
  },
  { sessionId: 5216, councils: ['nr', 'sr'], opposed: [], finalVotes: [] },
  { sessionId: 5217, councils: ['sr'], opposed: [false], finalVotes: [{ sr: [v('15', 1)] }] },
]

test('je Rat die letzte Schlussabstimmung des Paars, Farbe nach Stelle unter den gezeigten Mustern', () => {
  assert.deepEqual(finalsByPattern(sessions, 'nr', shown), [
    { sessionId: 5215, slots: [0, null, null] },
    { sessionId: 5216, slots: [] },
  ])
  assert.deepEqual(finalsByPattern(sessions, 'sr', shown), [
    { sessionId: 5215, slots: [1, 2, 0, null] },
    { sessionId: 5216, slots: [] },
    { sessionId: 5217, slots: [1] },
  ])
})

test('Muster nach index, nicht nach Stelle im Export', () => {
  assert.deepEqual(finalsByPattern(sessions, 'sr', [{ index: 2 }, { index: 1 }])?.[0].slots, [1, 0, null, null])
})

test('ältere Exporte ohne finalVotes: kein Block', () => {
  const old = sessions.map(({ finalVotes, ...s }) => s)
  assert.equal(finalsByPattern(old, 'nr', shown), null)
  assert.equal(finalsByPattern([], 'nr', shown), null)
})
