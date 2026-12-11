// Probe für src/lib/businessView.ts: Stationen und Spurwechsel des Wegs durch die Räte auf der
// Geschäftsseite. Zahlen erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { horizontalFits, journeyOf, splitCurve } from '../src/lib/businessView.ts'

const vote = (id, start, voteType = 'detail', filtered = false) => ({
  id,
  start,
  voteType,
  subject: null,
  draft: null,
  result: { yes: 10, no: 5, abstain: 0, outcome: 'accepted' },
  filtered,
  coalitionType: 'one_camp',
  pattern: null,
})
const station = (report, council, votes) => ({
  report,
  council,
  sessionId: Number(report.split('-')[1]),
  title: { de: report },
  start: '2026-09-14',
  end: '2026-10-02',
  status: 'final',
  downloadedAt: '2026-12-11T15:00:00+00:00',
  votes,
})

test('journeyOf: Folge des Exports, Spuren davor und danach, Abstimmungen nach Zeit', () => {
  const j = journeyOf({
    stations: [
      station('sr-5215', 'sr', [vote('2', '2026-09-22T10:00:00'), vote('1', '2026-09-21T10:00:00')]),
      station('nr-5216', 'nr', [vote('3', '2026-12-01T10:00:00', 'final')]),
      station('sr-5216', 'sr', []),
    ],
  })
  assert.deepEqual(
    j.map((s) => [s.lane, s.prev, s.next]),
    [
      ['sr', null, 'nr'],
      ['nr', 'sr', 'sr'],
      ['sr', 'nr', null],
    ],
  )
  assert.deepEqual(j[0].votes.map((v) => v.id), ['1', '2'])
  assert.deepEqual([j[0].firstDay, j[0].lastDay], ['2026-09-21', '2026-09-22'])
  assert.deepEqual(j[1].finals.map((v) => v.id), ['3'])
  assert.deepEqual([j[2].firstDay, j[2].lastDay, j[2].finals.length], [null, null, 0])
})

test('journeyOf: verändert den Export nicht', () => {
  const votes = [vote('2', '2026-09-22T10:00:00'), vote('1', '2026-09-21T10:00:00')]
  journeyOf({ stations: [station('nr-5215', 'nr', votes)] })
  assert.deepEqual(votes.map((v) => v.id), ['2', '1'])
})

test('horizontalFits: waagrecht nur mit genug Platz pro Station', () => {
  assert.equal(horizontalFits(1056, 3, 120, 150), true)
  assert.equal(horizontalFits(1056, 8, 120, 150), false)
  assert.equal(horizontalFits(358, 1, 120, 150), true)
  assert.equal(horizontalFits(0, 3, 120, 150), false)
  assert.equal(horizontalFits(1056, 0, 120, 150), false)
})

test('splitCurve: beide Hälften treffen sich in der Mitte mit gleicher Steigung', () => {
  const { out, in: inn } = splitCurve(24, 88)
  const nums = (d) => d.match(/-?\d+(\.\d+)?/g).map(Number)
  const o = nums(out) // M x0 y0 C x1 y1 x2 y2 x3 y3
  const i = nums(inn)
  assert.deepEqual([o[0], o[1], o[6], o[7]], [0, 24, 100, 56])
  assert.deepEqual([i[0], i[1], i[6], i[7]], [0, 56, 100, 88])
  // Tangente am Übergang: (x3 - x2, y3 - y2) der ersten Hälfte gleich (x1 - x0, y1 - y0) der zweiten
  assert.equal((o[7] - o[5]) / (o[6] - o[4]), (i[3] - i[1]) / (i[2] - i[0]))
})
