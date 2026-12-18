// Probe für den Hinweis «Neue Daten» der Kapsel Datenstand (src/lib/standUpdate.ts, Entscheid 17.12.2026):
// neuer heisst spätere letzte Abstimmung, ohne lastVoteAt auf beiden Seiten spätere Abrufzeit;
// abgefragt werden nur vorläufige Stände mit Session. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { isNewer, pollTargets } from '../src/lib/standUpdate.ts'

const at = (lastVoteAt, downloadedAt = '2026-12-15T12:00:00+00:00') => ({ lastVoteAt, source: { downloadedAt } })

test('spätere letzte Abstimmung ist neuer, auch über verschiedene Offsets', () => {
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at('2026-12-15T11:02:00+01:00')), true)
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at('2026-12-15T09:25:00Z')), true)
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at('2026-12-15T09:24:08Z')), false)
})

test('nur neue Abrufzeit ohne neue Abstimmung ist kein Hinweis', () => {
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at('2026-12-15T10:24:08+01:00', '2026-12-15T19:00:00+00:00')), false)
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at('2026-12-15T08:00:00+01:00', '2026-12-15T19:00:00+00:00')), false)
})

test('ältere Exporte: ohne lastVoteAt zählt die Abrufzeit, neues lastVoteAt gilt als neuer', () => {
  assert.equal(isNewer(at(null), at(null, '2026-12-15T19:00:00+00:00')), true)
  assert.equal(isNewer(at(undefined), at(undefined)), false)
  assert.equal(isNewer(at(null), at('2026-12-15T10:24:08+01:00')), true)
  assert.equal(isNewer(at('2026-12-15T10:24:08+01:00'), at(null, '2026-12-16T19:00:00+00:00')), false)
  assert.equal(isNewer(at('kaputt'), at('auch kaputt')), false)
})

test('abgefragt werden nur vorläufige Stände mit Session, jede Datei einmal', () => {
  const heads = [
    { council: 'NR', status: 'provisional', id: 'nr-5216', source: { downloadedAt: 'x' } },
    { council: 'NR', status: 'provisional', id: 'nr-5216', source: { downloadedAt: 'x' } },
    { council: 'SR', status: 'final', id: 'sr-5216', source: { downloadedAt: 'x' } },
    { council: 'SR', status: 'provisional', source: { downloadedAt: 'x' } },
  ]
  assert.deepEqual(pollTargets(heads).map((h) => h.id), ['nr-5216'])
})
