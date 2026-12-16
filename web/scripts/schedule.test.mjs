// Probe für src/lib/schedule.ts: geplante Abrufe nur, solange eine Session läuft (Supervision AL3).
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { checkInterval, plannedUpdates, zurichDay } from '../src/lib/schedule.ts'

const updates = { duringSession: ['07:00', '13:30'] }
const running = { status: 'provisional', end: '2026-12-18', updates }

test('laufende Session: Zeiten bis und mit letztem Tag', () => {
  assert.deepEqual(plannedUpdates([running], '2026-12-18'), ['07:00', '13:30'])
  assert.deepEqual(plannedUpdates([running], '2026-12-19'), [])
})

test('abgeschlossen oder ohne Zeitplan: nichts', () => {
  assert.deepEqual(plannedUpdates([{ ...running, status: 'final' }], '2026-12-10'), [])
  assert.deepEqual(plannedUpdates([{ status: 'provisional', end: '2026-12-18' }], '2026-12-10'), [])
})

test('mehrere Räte: der laufende zählt', () => {
  const done = { status: 'final', end: '2026-12-18', updates }
  assert.deepEqual(plannedUpdates([done, running], '2026-12-10'), ['07:00', '13:30'])
})

test('Kalendertag in Zürcher Zeit', () => {
  assert.equal(zurichDay(new Date('2026-12-18T22:30:00Z')), '2026-12-18')
  assert.equal(zurichDay(new Date('2026-12-18T23:30:00Z')), '2026-12-19')
})

test('Takt der Prüfung: nur laufende Session mit updates.checks', () => {
  const checks = { intervalMinutes: 15, from: '08:00', until: '23:00', nightGraceMinutes: 90 }
  const withChecks = { ...running, updates: { ...updates, checks } }
  assert.equal(checkInterval([withChecks], '2026-12-18'), 15)
  assert.equal(checkInterval([withChecks], '2026-12-19'), null)
  assert.equal(checkInterval([running], '2026-12-10'), null)
  assert.equal(checkInterval([{ ...withChecks, status: 'final' }], '2026-12-10'), null)
})
