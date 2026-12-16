// Probe für src/lib/checkState.ts: Zustand der Prüfung auf neue Abstimmungen (Seite Daten).
// Zeiten fest, Zürcher Winterzeit (UTC+1). Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { checkMinutes, checkStatus, parseCheckFile } from '../src/lib/checkState.ts'

const checks = { intervalMinutes: 15, from: '08:00', until: '23:00', nightGraceMinutes: 90 }
const base = {
  checks,
  sessionTimes: ['07:00', '13:30', '20:30'],
  weekly: { isoWeekday: 1, time: '07:00' },
  sessions: [{ start: '2026-11-30', end: '2026-12-18', lastVoteAt: '2026-12-16T12:57:00+01:00' }],
}
const at = (s) => new Date(s)
const file = (runAt, extra = {}) => ({ version: 1, runAt, lastCheckAt: runAt, lastCheckOk: true, lastFullAt: '2026-12-16T20:30:05+01:00', ...extra })

test('aktiv: Mittwoch 21:20 im Fenster, nächste Prüfung 21:30', () => {
  const s = checkStatus(at('2026-12-16T21:20:00+01:00'), base, file('2026-12-16T21:15:04+01:00'))
  assert.equal(s.state, 'active')
  assert.equal(s.nextCheck, '21:30')
  assert.deepEqual(s.nextFull, { day: '2026-12-17', time: '07:00' })
  assert.equal(s.lastCheckAt, '2026-12-16T21:15:04+01:00')
})

test('Nachlauf: 23:30, letzte Abstimmung 23:10', () => {
  const input = { ...base, sessions: [{ ...base.sessions[0], lastVoteAt: '2026-12-16T23:10:00+01:00' }] }
  const s = checkStatus(at('2026-12-16T23:30:00+01:00'), input, file('2026-12-16T23:30:02+01:00'))
  assert.equal(s.state, 'grace')
  assert.equal(s.graceUntil, '00:40')
  assert.equal(s.nextCheck, '23:45')
  // nach dem Nachlauf pausiert
  assert.equal(checkStatus(at('2026-12-17T00:45:00+01:00'), input, null).state, 'paused')
  // ohne Abstimmung am Abend: nach dem Fenster sofort pausiert
  assert.equal(checkStatus(at('2026-12-16T23:30:00+01:00'), base, null).state, 'paused')
})

test('Sonntag in der Session ist ein Sessionstag (wie Auslöser und Pipeline)', () => {
  // Stand am Sonntag: letzte Abstimmung am Freitag davor
  const input = { ...base, sessions: [{ ...base.sessions[0], lastVoteAt: '2026-12-11T12:40:00+01:00' }] }
  const s = checkStatus(at('2026-12-13T14:00:00+01:00'), input, file('2026-12-13T13:59:00+01:00'))
  assert.equal(s.state, 'active')
  assert.equal(s.sessionDay, true)
  assert.equal(s.nextCheck, '14:15')
  assert.deepEqual(s.nextFull, { day: '2026-12-13', time: '20:30' })
  // nachts in der Session pausiert, auch mit altem Lauf nie verzögert
  const n = checkStatus(at('2026-12-13T03:00:00+01:00'), input, file('2026-12-12T09:00:00+01:00'))
  assert.equal(n.state, 'paused')
  assert.equal(n.nextCheck, null)
  assert.deepEqual(n.nextFull, { day: '2026-12-13', time: '07:00' })
})

test('pausiert ausserhalb der Session: nächster voller Lauf der wöchentliche', () => {
  const s = checkStatus(at('2027-01-06T10:00:00+01:00'), base, null)
  assert.equal(s.state, 'paused')
  assert.deepEqual(s.nextFull, { day: '2027-01-11', time: '07:00' })
  // Tag nach dem Sessionsende: Schlusslauf zu den Sessionszeiten
  assert.deepEqual(checkStatus(at('2026-12-18T22:00:00+01:00'), base, null).nextFull, { day: '2026-12-19', time: '07:00' })
})

test('verzögert: runAt älter als zwei Takte oder Prüfung abgelehnt', () => {
  const now = at('2026-12-16T21:20:00+01:00')
  assert.equal(checkStatus(now, base, file('2026-12-16T20:45:00+01:00')).state, 'delayed')
  assert.equal(checkStatus(now, base, file('2026-12-16T20:55:00+01:00')).state, 'active')
  assert.equal(checkStatus(now, base, file('2026-12-16T21:15:00+01:00', { lastCheckOk: false })).state, 'delayed')
  // abgelehnte Prüfung älter als zwei Takte: nicht mehr verzögert, solange der Auslöser läuft
  assert.equal(checkStatus(now, base, file('2026-12-16T21:15:00+01:00', { lastCheckAt: '2026-12-16T20:45:00+01:00', lastCheckOk: false })).state, 'active')
  assert.equal(checkStatus(now, base, file('2026-12-16T21:15:00+01:00', { lastCheckAt: '2026-12-16T20:51:00+01:00', lastCheckOk: false })).state, 'delayed')
})

test('Datei fehlt oder unlesbar: nur Zeitplan, ohne letzte Prüfung', () => {
  const s = checkStatus(at('2026-12-16T21:20:00+01:00'), base, null)
  assert.equal(s.state, 'active')
  assert.equal(s.file, false)
  assert.equal(s.lastCheckAt, null)
  assert.equal(parseCheckFile(null), null)
  assert.equal(parseCheckFile({ version: 2, runAt: '2026-12-16T21:15:00+01:00' }), null)
  assert.equal(parseCheckFile({ version: 1, runAt: 'kaputt' }), null)
  assert.deepEqual(parseCheckFile({ version: 1, runAt: '2026-12-16T21:15:00+01:00', lastCheckAt: 5 }), {
    version: 1,
    runAt: '2026-12-16T21:15:00+01:00',
    lastCheckAt: null,
    lastCheckOk: null,
    lastFullAt: null,
  })
})

test('Prüftermine: im Takt von from bis vor until, ohne volle Läufe', () => {
  const m = checkMinutes(base)
  assert.equal(m[0], 8 * 60)
  assert.equal(m.at(-1), 22 * 60 + 45)
  assert.ok(!m.includes(13 * 60 + 30) && !m.includes(20 * 60 + 30))
  assert.equal(m.length, 60 - 2)
})
