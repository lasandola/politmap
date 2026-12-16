// Probe für src/lib/highlight.ts, src/lib/reiseBuild.ts und das Lesen der Dauern in src/lib/motion.ts
// (docs/ui.md «Bewegung»): Staffel in Zeitfolge, Rutschen an die Grundlinie, Sichtbarkeitsregel und
// Zeitachse des Aufbaus der Reise, Dauern in ms und s. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { STAGGER_TOTAL, baselineShift, staggerDelays } from '../src/lib/highlight.ts'
import { cssTime } from '../src/lib/motion.ts'
import { at, routeStops, shouldBuild } from '../src/lib/reiseBuild.ts'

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

test('Aufbau nur ausserhalb des Bildes, mit erlaubter Bewegung', () => {
  const below = { top: 1200, bottom: 1500, width: 600, height: 300 }
  const inView = { top: 400, bottom: 700, width: 600, height: 300 }
  const hidden = { top: 0, bottom: 0, width: 0, height: 0 }
  const o = { reduced: false, automated: false, viewHeight: 800 }
  assert.equal(shouldBuild({ ...o, box: below }), true)
  assert.equal(shouldBuild({ ...o, box: hidden }), true)
  assert.equal(shouldBuild({ ...o, box: inView }), false)
  // Beim ersten Messen noch leer (Höhe 0), aber im Bild: kein Aufbau
  assert.equal(shouldBuild({ ...o, box: { top: 500, bottom: 500, width: 600, height: 0 } }), false)
  assert.equal(shouldBuild({ ...o, reduced: true, box: below }), false)
  assert.equal(shouldBuild({ ...o, automated: true, box: below }), false)
})

test('Zeitachse: Runde als Anteil der Dauer, Linie mit Haltepunkten je Knoten', () => {
  assert.equal(at(0, 4), 0)
  assert.equal(at(2, 4), 0.5)
  assert.equal(at(5, 4), 1)
  assert.equal(at(0, 0), 0)
  const pts = [
    { x: 0, y: 10 },
    { x: 100, y: 10 },
    { x: 200, y: 74 },
    { x: 300, y: 74 },
  ]
  const s = routeStops(pts, [0, 1, 2, 3], 4)
  assert.deepEqual(s.map((x) => x.f), [0, 0.25, 0.5, 0.75])
  assert.equal(s[0].offset, 1)
  assert.equal(s.at(-1).offset, 0)
  // Kurve zwischen den Räten ist länger als die waagrechten Stücke, die Linie wächst stetig
  assert.ok(s[1].offset - s[2].offset > s[0].offset - s[1].offset)
  assert.ok(s.every((x, i) => i === 0 || x.offset < s[i - 1].offset))
  assert.deepEqual(routeStops([pts[0]], [0], 4), [])
})

test('Dauer der Tokens: ms und s (gekürzt im Bau)', () => {
  assert.equal(cssTime('240ms'), 240)
  assert.equal(cssTime(' .24s'), 240)
  assert.equal(cssTime('1.2s'), 1200)
  assert.equal(cssTime('0ms'), 0)
  assert.equal(cssTime(''), 0)
  assert.equal(cssTime('auto'), 0)
})
