// Probe für die Jahreszeit einer Session (src/lib/season.ts).
// Aufruf: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SESSION_TYPE_ORDINARY as ORD, SESSION_TYPE_SPECIAL as SPEC, seasonOf } from '../src/lib/season.ts'

test('Sommersession mit Beginn Ende Mai ist Sommer (5204, 27.5.2024)', () => {
  assert.equal(seasonOf({ start: '2024-05-27', sessionType: ORD }), 'summer')
  assert.equal(seasonOf({ start: '2025-06-02', sessionType: ORD }), 'summer')
})

test('Sondersession hat keine Jahreszeit, auch im Mai oder Juni', () => {
  assert.equal(seasonOf({ start: '2025-05-05', sessionType: SPEC }), null)
  assert.equal(seasonOf({ start: '2024-04-15', sessionType: SPEC }), null)
  assert.equal(seasonOf({ start: '2024-06-03', sessionType: SPEC }), null)
})

test('Ohne Sessionsart zählt der Mai nicht als Sommer', () => {
  assert.equal(seasonOf({ start: '2024-05-27' }), null)
  assert.equal(seasonOf({ start: '2024-06-03', sessionType: null }), 'summer')
})

test('Übrige Jahreszeiten nach Monat', () => {
  assert.equal(seasonOf({ start: '2024-02-26', sessionType: ORD }), 'spring')
  assert.equal(seasonOf({ start: '2024-09-09', sessionType: ORD }), 'autumn')
  assert.equal(seasonOf({ start: '2023-12-04', sessionType: ORD }), 'winter')
  assert.equal(seasonOf({ start: '2026-11-30', sessionType: ORD }), 'winter')
})
