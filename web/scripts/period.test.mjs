// Probe für src/lib/period.ts (Wähler des Zeitraums, Entwurf ZeitraumWahl, 20.12.2026): Sessionen
// des Wählers, Blättern mit ‹ › und das Raster aus Jahr und Jahreszeit. Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { legSteps, legislatureGrid, periodSessions, sessionRunning, sessionSteps } from '../src/lib/period.ts'

const ORD = '1861001'
const SPEC = '1861003'
const s = (council, id, start, end, extra = {}) => ({ id: `${council}-${id}`, start, end, status: 'final', legislature: Math.floor(id / 100), sessionType: ORD, ...extra })

const all = [
  s('nr', 5201, '2023-12-04', '2023-12-22'),
  s('sr', 5201, '2023-12-04', '2023-12-22'),
  s('nr', 5202, '2024-02-26', '2024-03-15'),
  s('sr', 5202, '2024-02-26', '2024-03-15'),
  s('nr', 5203, '2024-04-15', '2024-04-17', { sessionType: SPEC }),
  s('nr', 5204, '2024-05-27', '2024-06-14'),
  s('sr', 5204, '2024-05-27', '2024-06-14'),
]

test('Beide Räte: jede Session einmal, älteste zuerst; mit Rat nur dessen Sessionen', () => {
  assert.deepEqual(periodSessions(all, null).map((x) => x.id), ['nr-5201', 'nr-5202', 'nr-5203', 'nr-5204'])
  assert.deepEqual(periodSessions(all, 'sr').map((x) => x.id), ['sr-5201', 'sr-5202', 'sr-5204'])
})

test('‹ › blättern zur vorherigen und nächsten ausgewerteten Session, am Rand keine', () => {
  const own = periodSessions(all, 'sr')
  const mid = sessionSteps(own, '5202')
  assert.equal(mid.prev.id, 'sr-5201')
  assert.equal(mid.next.id, 'sr-5204')
  assert.equal(sessionSteps(own, '5201').prev, null)
  assert.equal(sessionSteps(own, '5204').next, null)
  // Sondersession im Nationalrat liegt dazwischen
  assert.equal(sessionSteps(periodSessions(all, 'nr'), '5202').next.id, 'nr-5203')
  assert.equal(sessionSteps(own, '5299').current, null)
})

test('Legislaturen: solange es nur eine gibt, sind beide Pfeile aus', () => {
  assert.deepEqual(legSteps([52], 52), { prev: null, next: null })
  assert.deepEqual(legSteps([53, 51, 52], 52), { prev: 51, next: 53 })
})

test('Raster: Spalten Frühling bis Winter, Zeilen die Jahre der Legislatur', () => {
  const g = legislatureGrid(52, periodSessions(all, 'nr'), '5202', '2024-07-01')
  assert.deepEqual(g.rows.map((r) => r.year), [2023, 2024, 2025, 2026, 2027])
  assert.deepEqual(g.from, { season: 'winter', year: 2023 })
  assert.deepEqual(g.to, { season: 'autumn', year: 2027 })
  // 2023 nur der Winter, 2027 ohne Winter
  assert.deepEqual(g.rows[0].cells.map((c) => c.state), ['none', 'none', 'none', 'session'])
  assert.equal(g.rows[4].cells[3].state, 'none')
  const y24 = g.rows[1].cells
  assert.equal(y24[0].session.id, 'nr-5202')
  assert.equal(y24[0].selected, true)
  assert.equal(y24[1].selected, false)
  // Was nach der neusten Session kommt, folgt
  assert.equal(y24[2].state, 'future')
  assert.equal(g.rows[4].cells[0].state, 'future')
  // Sondersession nicht im Raster, darunter
  assert.deepEqual(g.special.map((x) => x.session.id), ['nr-5203'])
})

test('Gewählt ist nichts, wenn die Legislatur gewählt ist', () => {
  const g = legislatureGrid(52, periodSessions(all, 'nr'), null, '2024-07-01')
  assert.equal(g.rows.flatMap((r) => r.cells).some((c) => c.selected), false)
})

test('Vorbei, aber nicht ausgewertet, ist kein «folgt»', () => {
  const own = periodSessions(all, 'sr').filter((x) => x.id !== 'sr-5202')
  const g = legislatureGrid(52, own, '5204', '2024-07-01')
  assert.equal(g.rows[1].cells[0].state, 'missing')
})

test('Jüngste Session: «neuste», solange sie läuft «läuft»', () => {
  const own = periodSessions(all, 'sr')
  const tagOf = (today, status) => {
    const x = own.map((o) => (o.id === 'sr-5204' ? { ...o, status } : o))
    return legislatureGrid(52, x, '5204', today).rows[1].cells[1].tag
  }
  assert.equal(tagOf('2024-07-01', 'final'), 'newest')
  assert.equal(tagOf('2024-06-03', 'provisional'), 'running')
  // vorläufig, aber nach dem letzten Sitzungstag: neuste
  assert.equal(tagOf('2024-06-20', 'provisional'), 'newest')
  assert.equal(legislatureGrid(52, own, '5204', '2024-07-01').rows[1].cells[0].tag, null)
  assert.equal(sessionRunning({ status: 'provisional', start: '2024-05-27', end: '2024-06-14' }, '2024-06-14'), true)
})
