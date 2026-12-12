// Probe für den Hinweis «Session läuft» auf der Startseite (src/lib/live.ts, Freigabe 12.12.2026):
// Wahl der Räte, Sitzungstag und Woche aus den Köpfen der neusten Session. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { liveSessions, sittingDayNumber } from '../src/lib/live.ts'

const days = ['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-07', '2026-12-08', '2026-12-10']
const head = (council, over = {}) => ({
  id: `${council.toLowerCase()}-5216`,
  council,
  start: '2026-11-30',
  end: '2026-12-18',
  status: 'provisional',
  lastSittingDay: '2026-12-10',
  sittingDays: days,
  source: { name: 'ws.parl.ch', downloadedAt: '2026-12-11T15:27:34+00:00' },
  ...over,
})

test('Sitzungstag: Stelle in sittingDays, 1-basiert, fehlender Tag ohne Nummer', () => {
  assert.equal(sittingDayNumber({ sittingDays: days }, '2026-12-10'), 7)
  assert.equal(sittingDayNumber({ sittingDays: days }, '2026-11-30'), 1)
  assert.equal(sittingDayNumber({ sittingDays: days }, '2026-12-09'), null)
})

test('Beide Räte in derselben Session mit gleichem Stand: ein Eintrag ohne Rat, mit Nummer', () => {
  const [nr, sr] = [head('NR'), head('SR')]
  const live = liveSessions(nr, sr)
  assert.equal(live.length, 1)
  assert.equal(live[0].council, null)
  assert.equal(live[0].head, nr)
  assert.deepEqual({ week: live[0].week, weeks: live[0].weeks, end: live[0].end }, { week: 2, weeks: 3, end: '2026-12-18' })
  assert.deepEqual(live[0].until, { kind: 'one', day: '2026-12-10', n: 7 })
})

test('Gleicher Tag, aber je Rat andere Nummer: Tag ohne Nummer', () => {
  const sr = head('SR', { sittingDays: days.filter((d) => d !== '2026-12-03') })
  assert.deepEqual(liveSessions(head('NR'), sr)[0].until, { kind: 'one', day: '2026-12-10', n: null })
})

test('Je Rat ein anderer letzter Sitzungstag: beide Tage, keiner bevorzugt', () => {
  const nr = head('NR', { lastSittingDay: '2026-12-08' })
  const live = liveSessions(nr, head('SR'))
  assert.equal(live.length, 1)
  assert.deepEqual(live[0].until, {
    kind: 'each',
    days: [
      { council: 'NR', day: '2026-12-08' },
      { council: 'SR', day: '2026-12-10' },
    ],
  })
})

test('Woche aus dem jüngeren Abruf beider Räte, Abruftag in Zürich', () => {
  const nr = head('NR', { source: { name: 'x', downloadedAt: '2026-12-06T23:30:00+00:00' } }) // 7.12. in Zürich
  const sr = head('SR', { source: { name: 'x', downloadedAt: '2026-12-05T10:00:00+00:00' } })
  assert.equal(liveSessions(nr, sr)[0].week, 2)
  assert.equal(liveSessions(sr, null)[0].week, 1)
})

test('Nur ein Rat vorläufig: Eintrag mit Rat und dessen Sitzungstag', () => {
  const sr = head('SR', { id: 'sr-5215', status: 'final', lastSittingDay: undefined })
  const live = liveSessions(head('NR', { lastSittingDay: '2026-12-08' }), sr)
  assert.equal(live.length, 1)
  assert.equal(live[0].council, 'NR')
  assert.deepEqual(live[0].until, { kind: 'one', day: '2026-12-08', n: 6 })
  assert.equal(liveSessions(null, head('SR'))[0].council, 'SR')
})

test('Verschiedene Sessionen laufen: je Rat ein Eintrag, Nationalrat vor Ständerat', () => {
  const sr = head('SR', { id: 'sr-5217', start: '2026-12-14', end: '2026-12-16', lastSittingDay: undefined, sittingDays: [] })
  const live = liveSessions(head('NR'), sr)
  assert.deepEqual(
    live.map((l) => l.council),
    ['NR', 'SR'],
  )
  assert.equal(live[1].until, null)
})

test('Ohne letzten Sitzungstag entfällt der Stand; nur ein Rat mit Tag wird genannt', () => {
  const nr = head('NR', { lastSittingDay: undefined })
  assert.deepEqual(liveSessions(nr, head('SR'))[0].until, { kind: 'each', days: [{ council: 'SR', day: '2026-12-10' }] })
  assert.equal(liveSessions(nr, head('SR', { lastSittingDay: undefined }))[0].until, null)
})

test('Keine laufende Session: kein Hinweis', () => {
  assert.deepEqual(liveSessions(head('NR', { status: 'final' }), head('SR', { status: 'final' })), [])
  assert.deepEqual(liveSessions(null, null), [])
})
