// Probe für die Herkunft der Sitze (src/lib/seatsSource.ts, PLAN M2.3).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { seatsSourceOf } from '../src/lib/seatsSource.ts'

const axisSessions = ['nr-5201', 'nr-5202', 'nr-5216']

test('ältere Session mit der Legislatur gerechnet: Sitze aus der letzten Session', () => {
  assert.equal(seatsSourceOf({ id: 'nr-5202', axisBasis: 'nr-leg52', axisSessions }), 'nr-5216')
})

test('neuste Session der Legislatur: kein Hinweis', () => {
  assert.equal(seatsSourceOf({ id: 'nr-5216', axisBasis: 'nr-leg52', axisSessions }), null)
})

test('Session allein gerechnet: kein Hinweis', () => {
  assert.equal(seatsSourceOf({ id: 'sr-5202', axisBasis: 'sr-5202', axisSessions: ['sr-5202'] }), null)
})

test('ohne axisSessions: kein Hinweis', () => {
  assert.equal(seatsSourceOf({ id: 'nr-5202', axisBasis: 'nr-leg52', axisSessions: [] }), null)
})
