// Probe für das Gleiten der Auswahl in der Navigation (src/lib/navGlide.ts): Lage, Schriftfarbe unter der
// Fläche, Rundung. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { REST, coverage, inkSteps, mixPose, place, poseFrom, radiusSteps, transformOf } from '../src/lib/navGlide.ts'

const A = { x: 0, y: 0, w: 80, h: 40 }
const B = { x: 90, y: 0, w: 100, h: 40 }
const C = { x: 200, y: 0, w: 160, h: 40 }

test('Beginnt auf dem alten Link und endet in Ruhe auf dem neuen', () => {
  const from = poseFrom(A, C)
  assert.deepEqual(place(C, from), A)
  assert.deepEqual(place(C, mixPose(from, REST, 1)), C)
  assert.equal(transformOf(REST), 'translate(0px, 0px) scale(1, 1)')
})

test('Unterbrochen: der neue Weg beginnt am Stand der Fläche', () => {
  const half = place(C, mixPose(poseFrom(A, C), REST, 0.5))
  assert.deepEqual(half, { x: 100, y: 0, w: 120, h: 40 })
  assert.deepEqual(place(A, poseFrom(half, A)), half)
})

test('Schrift folgt der Fläche, auch auf dem Link in der Mitte', () => {
  const from = poseFrom(A, C)
  const [a, b, c] = [A, B, C].map((l) => inkSteps(C, from, REST, l))
  assert.deepEqual([a[0], a.at(-1)], [1, 0])
  assert.deepEqual([b[0], b.at(-1)], [0, 0])
  assert.ok(Math.max(...b) > 0.8)
  assert.deepEqual([c[0], c.at(-1)], [0, 1])
})

test('Ein- und Ausblenden: die Schrift folgt der Deckkraft', () => {
  const ink = inkSteps(A, { ...REST, o: 0 }, REST, A, 4)
  assert.deepEqual(ink, [0, 0.25, 0.5, 0.75, 1])
  assert.equal(coverage(A, { ...B, w: 0 }), 0)
})

test('Rundung bleibt trotz Strecken gleich gross', () => {
  const r = radiusSteps(20, poseFrom(A, C), REST)
  assert.equal(r[0], '40.00px / 20.00px')
  assert.equal(r.at(-1), '20.00px / 20.00px')
})
