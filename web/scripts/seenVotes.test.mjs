// Probe für die Marke «neu» (src/lib/seenVotes.ts, B9): gespeicherter Eintrag robust lesen, neue
// Abstimmungen seit dem zuletzt gesehenen Beginn, erster Besuch ohne Marken, Eintrag nie rückwärts
// und klein. Aufruf: npm test. Zeiten erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { latestStart, newSince, parseSeen, withSeen } from '../src/lib/seenVotes.ts'

const votes = [
  { id: '1', start: '2026-12-01T09:00:00' },
  { id: '2', start: '2026-12-01T10:30:00' },
  { id: '3', start: '2026-12-02T08:15:00.500000' },
]

test('erster Besuch: keine Marken', () => {
  assert.equal(newSince(null, votes).size, 0)
  assert.equal(newSince(undefined, votes).size, 0)
  assert.equal(newSince('', votes).size, 0)
})

test('neu ist, was nach dem zuletzt gesehenen Beginn liegt', () => {
  assert.deepEqual([...newSince('2026-12-01T10:30:00', votes)], ['3'])
  assert.deepEqual([...newSince('2026-12-01T09:00:00', votes)].sort(), ['2', '3'])
  assert.equal(newSince('2026-12-02T08:15:00.500000', votes).size, 0)
  // Kopfdatei mit Offset (lastVoteAt): dieselbe Zeit zählt nicht als neu
  assert.equal(newSince('2026-12-02T08:15:00.500000+01:00', votes).size, 0)
})

test('jüngster Beginn, Lücken übersprungen', () => {
  assert.equal(latestStart(votes.map((v) => v.start)), '2026-12-02T08:15:00.500000')
  assert.equal(latestStart([null, undefined, '2026-12-01T09:00:00']), '2026-12-01T09:00:00')
  assert.equal(latestStart([]), null)
})

test('gespeicherter Eintrag: Unerwartetes zählt als leer', () => {
  assert.deepEqual(parseSeen(null), {})
  assert.deepEqual(parseSeen('kaputt{'), {})
  assert.deepEqual(parseSeen('[1,2]'), {})
  assert.deepEqual(parseSeen('"x"'), {})
  assert.deepEqual(parseSeen('{"nr-5216":"2026-12-01T09:00:00","sr-5216":3,"x":""}'), { 'nr-5216': '2026-12-01T09:00:00' })
})

test('neuer Eintrag: nie rückwärts, ohne Zeit unverändert', () => {
  const s = { 'nr-5216': '2026-12-02T08:00:00' }
  assert.deepEqual(withSeen(s, 'nr-5216', '2026-12-01T08:00:00'), s)
  assert.deepEqual(withSeen(s, 'nr-5216', '2026-12-03T08:00:00'), { 'nr-5216': '2026-12-03T08:00:00' })
  assert.equal(withSeen(s, 'sr-5216', null), s)
})

test('Eintrag bleibt klein: die zuletzt besuchten bleiben', () => {
  let s = {}
  for (let i = 1; i <= 5; i++) s = withSeen(s, `nr-52${i}`, `2026-0${i}-01`, 3)
  assert.deepEqual(Object.keys(s), ['nr-523', 'nr-524', 'nr-525'])
  s = withSeen(s, 'nr-523', '2026-03-02', 3)
  assert.deepEqual(Object.keys(s), ['nr-524', 'nr-525', 'nr-523'])
})
