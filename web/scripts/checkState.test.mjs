// Probe für src/lib/checkState.ts: Zustand der Prüfung auf neue Abstimmungen (Seite Daten).
// Zeiten fest, Zürcher Winterzeit (UTC+1). Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { checkMinutes, checkStatus, checkView, parseCheckFile, runsOn, weekPlan } from '../src/lib/checkState.ts'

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

// Ansichten der Grafik: Sessionstag, Tag nach dem Ende, Woche
const dayAt = (iso) => {
  const s = checkStatus(at(iso), base, null)
  return { s, view: checkView(s.today, base), week: weekPlan(s.today, base) }
}
const days = (week) => week.map((d) => d.day.slice(5))

test('runsOn: Läufe eines Tags nach Zeitplan', () => {
  assert.deepEqual(runsOn('2026-12-18', base).map((r) => r.time), ['07:00', '13:30', '20:30'])
  assert.ok(runsOn('2026-12-19', base).every((r) => r.kind === 'closing') && runsOn('2026-12-19', base).length === 3)
  assert.deepEqual(runsOn('2026-12-20', base), [])
  assert.deepEqual(runsOn('2026-12-21', base), [{ time: '07:00', kind: 'weekly' }])
  // Montag in der Session: nur die Sessionszeiten, kein zusätzlicher wöchentlicher Lauf
  assert.deepEqual(runsOn('2026-12-14', base).map((r) => r.kind), ['session', 'session', 'session'])
  // schliesst eine Session direkt an, ist der Tag danach ein Sessionstag
  assert.equal(runsOn('2026-12-19', { ...base, sessions: [...base.sessions, { start: '2026-12-19', end: '2026-12-20' }] })[0].kind, 'session')
})

test('Woche: Montag 21.12. um 23:33, der nächste Lauf in sieben Tagen', () => {
  const { s, view, week } = dayAt('2026-12-21T23:33:00+01:00')
  assert.equal(view, 'week')
  assert.deepEqual(days(week), ['12-21', '12-22', '12-23', '12-24', '12-25', '12-26', '12-27', '12-28'])
  assert.deepEqual(week.map((d) => d.runs.length), [1, 0, 0, 0, 0, 0, 0, 1])
  assert.ok(week.every((d) => !d.sessionDay))
  assert.deepEqual(s.nextFull, { day: '2026-12-28', time: '07:00' })
})

test('Woche: Montag vor 07:00, der nächste Lauf ist heute', () => {
  const { s, view, week } = dayAt('2026-12-21T06:15:00+01:00')
  assert.equal(view, 'week')
  assert.equal(week[0].day, '2026-12-21')
  assert.deepEqual(s.nextFull, { day: '2026-12-21', time: '07:00' })
  // genau um 07:00 gilt schon der nächste
  assert.deepEqual(dayAt('2026-12-21T07:00:00+01:00').s.nextFull, { day: '2026-12-28', time: '07:00' })
})

test('Woche: Sonntag nach dem Sessionsende zeigt Sessionstage und Schlusstag', () => {
  const { s, view, week } = dayAt('2026-12-20T14:00:00+01:00')
  assert.equal(view, 'week')
  assert.deepEqual(days(week), ['12-14', '12-15', '12-16', '12-17', '12-18', '12-19', '12-20', '12-21'])
  assert.deepEqual(week.map((d) => d.sessionDay), [true, true, true, true, true, false, false, false])
  assert.deepEqual(week.map((d) => d.runs[0]?.kind ?? null), ['session', 'session', 'session', 'session', 'session', 'closing', null, 'weekly'])
  assert.deepEqual(s.nextFull, { day: '2026-12-21', time: '07:00' })
})

test('Tag nach dem Sessionsende und Sessionstag', () => {
  const sat = dayAt('2026-12-19T10:00:00+01:00')
  assert.equal(sat.view, 'closing')
  assert.equal(sat.s.state, 'paused')
  assert.deepEqual(sat.s.nextFull, { day: '2026-12-19', time: '13:30' })
  // nach dem letzten Schlusslauf folgt der wöchentliche
  assert.deepEqual(dayAt('2026-12-19T21:00:00+01:00').s.nextFull, { day: '2026-12-21', time: '07:00' })
  assert.equal(dayAt('2026-12-16T21:20:00+01:00').view, 'session')
  assert.equal(dayAt('2026-12-18T23:50:00+01:00').view, 'session')
})

test('Nachlauf nach Mitternacht am Tag nach dem Ende', () => {
  const input = { ...base, sessions: [{ ...base.sessions[0], lastVoteAt: '2026-12-18T23:10:00+01:00' }] }
  const s = checkStatus(at('2026-12-19T00:15:00+01:00'), input, null)
  assert.equal(s.scheduled, 'grace')
  assert.equal(s.graceUntil, '00:40')
  assert.equal(checkView(s.today, input), 'closing')
  assert.equal(checkStatus(at('2026-12-19T00:45:00+01:00'), input, null).scheduled, 'paused')
})

test('Woche über die Zeitumstellung: acht verschiedene Tage, Zürcher Uhrzeit', () => {
  const spring = dayAt('2027-03-28T03:30:00+02:00') // Sonntag, 02:00 wird 03:00
  assert.equal(spring.s.minute, 3 * 60 + 30)
  assert.deepEqual(days(spring.week), ['03-22', '03-23', '03-24', '03-25', '03-26', '03-27', '03-28', '03-29'])
  assert.deepEqual(spring.s.nextFull, { day: '2027-03-29', time: '07:00' })
  const autumn = dayAt('2026-10-25T23:30:00+01:00') // Sonntag mit 25 Stunden
  assert.deepEqual(days(autumn.week), ['10-19', '10-20', '10-21', '10-22', '10-23', '10-24', '10-25', '10-26'])
  assert.deepEqual(autumn.s.nextFull, { day: '2026-10-26', time: '07:00' })
})

test('ohne wöchentlichen Lauf: Beispiel statt Woche, kein Absturz', () => {
  const input = { ...base, weekly: null }
  const s = checkStatus(at('2026-12-21T23:33:00+01:00'), input, null)
  assert.equal(checkView(s.today, input), 'sample')
  assert.deepEqual(weekPlan(s.today, input), [])
  assert.equal(s.nextFull, null)
  assert.equal(checkView('2026-12-16', input), 'session')
})
