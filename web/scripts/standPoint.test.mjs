// Probe für den Datenstand der Kapsel (src/lib/standPoint.ts, Entscheid 16.12.2026): ein Wert für alle
// Räte, jüngstes lastVoteAt, Rückfall ohne lastVoteAt, «heute/gestern». Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { relativeDay, standPoint } from '../src/lib/standPoint.ts'

const days = ['2026-12-14', '2026-12-15']
const prov = (over = {}) => ({ status: 'provisional', sittingDays: days, lastSittingDay: '2026-12-15', ...over })

test('vorläufig: jüngstes lastVoteAt der Räte, Tag und Zeit aus der Zürcher Ortszeit', () => {
  const r = standPoint([prov({ lastVoteAt: '2026-12-15T11:40:02+01:00' }), prov({ lastVoteAt: '2026-12-15T13:15:42+01:00' })])
  assert.deepEqual(r, { provisional: true, point: { day: '2026-12-15', time: '13:15', withYear: false } })
})

test('vorläufig: späterer Tag schlägt spätere Uhrzeit, Sommerzeit-Offset ändert nichts an der Ortszeit', () => {
  const r = standPoint([prov({ lastVoteAt: '2026-09-25T09:40:24+02:00' }), prov({ lastVoteAt: '2026-09-24T17:05:00+02:00' })])
  assert.deepEqual(r.point, { day: '2026-09-25', time: '09:40', withYear: false })
})

test('vorläufig ohne lastVoteAt (ältere Exporte): letzter Sitzungstag ohne Zeit', () => {
  assert.deepEqual(standPoint([prov(), prov({ lastSittingDay: '2026-12-14' })]).point, { day: '2026-12-15', time: null, withYear: false })
  assert.deepEqual(standPoint([prov({ lastVoteAt: null })]).point, { day: '2026-12-15', time: null, withYear: false })
  // Ohne Sitzungstage (Kopf noch nicht geladen): kein Stand, nur «Vorläufig»
  assert.deepEqual(standPoint([{ status: 'provisional' }]), { provisional: true, point: null })
})

test('vorläufig gemischt: ein Rat mit, einer ohne lastVoteAt; abgeschlossene Räte zählen nicht', () => {
  const r = standPoint([prov({ lastSittingDay: '2026-12-14', sittingDays: ['2026-12-14'] }), prov({ lastVoteAt: '2026-12-15T08:00:00+01:00' }), { status: 'final', sittingDays: ['2026-12-18'] }])
  assert.deepEqual(r.point, { day: '2026-12-15', time: '08:00', withYear: false })
})

test('abgeschlossen: spätester letzter Sitzungstag mit Jahr, ohne Zeit, sonst das Ende', () => {
  const r = standPoint([
    { status: 'final', sittingDays: ['2026-10-01', '2026-10-02'], lastVoteAt: '2026-10-02T09:40:24+02:00' },
    { status: 'final', sittingDays: ['2026-09-30'] },
  ])
  assert.deepEqual(r, { provisional: false, point: { day: '2026-10-02', time: null, withYear: true } })
  assert.deepEqual(standPoint([{ status: 'final', end: '2027-12-01' }]).point, { day: '2027-12-01', time: null, withYear: true })
  assert.deepEqual(standPoint([]), { provisional: false, point: null })
})

test('heute und gestern relativ zum Zürcher Kalendertag, auch über Monats- und Jahreswechsel', () => {
  assert.equal(relativeDay('2026-12-16', '2026-12-16'), 'today')
  assert.equal(relativeDay('2026-12-15', '2026-12-16'), 'yesterday')
  assert.equal(relativeDay('2026-12-14', '2026-12-16'), null)
  assert.equal(relativeDay('2026-11-30', '2026-12-01'), 'yesterday')
  assert.equal(relativeDay('2026-12-31', '2027-01-01'), 'yesterday')
  assert.equal(relativeDay('2027-01-01', '2026-12-31'), null)
  // Zeitumstellung: Kalendertage, keine 24-Stunden-Rechnung
  assert.equal(relativeDay('2026-03-28', '2026-03-29'), 'yesterday')
})
