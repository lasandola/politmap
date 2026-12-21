// Probe für src/lib/highlight.ts und das Lesen der Dauern in src/lib/motion.ts
// (docs/ui.md «Bewegung»): Staffel in Zeitfolge, Rutschen an die Grundlinie, Dauern in ms und s. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { STAGGER_TOTAL, baselineShift, staggerDelays } from '../src/lib/highlight.ts'
import { cssTime } from '../src/lib/motion.ts'

test('Staffel: früheste zuerst, gleiche Zeit in gegebener Folge, ohne Zeit nichts', () => {
  const d = staggerDelays(['2026-03-05T10:00', null, '2026-03-02T09:00', '2026-03-05T10:00'], 30)
  assert.deepEqual(d, [30, null, 0, 60])
})

test('Staffel: gesamt höchstens STAGGER_TOTAL', () => {
  const times = Array.from({ length: 41 }, (_, i) => `2026-03-${String(10 + (i % 20)).padStart(2, '0')}T${String(i).padStart(2, '0')}`)
  const d = staggerDelays(times, 30)
  assert.equal(Math.max(...d), STAGGER_TOTAL)
  assert.ok(d.every((x) => x >= 0 && x <= STAGGER_TOTAL))
  assert.deepEqual(staggerDelays(['a'], 30), [0])
  assert.deepEqual(staggerDelays([], 30), [])
})

test('Grundlinie: gewählter Teil nach unten, Teile darunter um seine Höhe nach oben', () => {
  assert.deepEqual(baselineShift([30, 20, 10, 5], 2, 1), [-11, -11, 52, 0])
  assert.deepEqual(baselineShift([30, 20, 10, 5], 0, 1), [0, 0, 0, 0])
  assert.deepEqual(baselineShift([30, 20], null, 1), [0, 0])
  assert.deepEqual(baselineShift([30, 20], 5, 1), [0, 0])
})

test('Dauer der Tokens: ms und s (gekürzt im Bau)', () => {
  assert.equal(cssTime('240ms'), 240)
  assert.equal(cssTime(' .24s'), 240)
  assert.equal(cssTime('1.2s'), 1200)
  assert.equal(cssTime('0ms'), 0)
  assert.equal(cssTime(''), 0)
  assert.equal(cssTime('auto'), 0)
})
