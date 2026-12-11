// Probe für das Wischen (src/lib/swipe.ts, Intro und Bilanz-Kopf): Schwelle, senkrecht, Knöpfe,
// zweiter Finger, Abbruch, Mitziehen. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { EDGE, FOLLOW_MAX, SWIPE, SwipeTracker, followOffset, swipeDirection } from '../src/lib/swipe.ts'

const el = (sel = null) => ({ closest: (q) => (sel && q.split(',').some((s) => s.trim() === sel) ? {} : null) })
const ev = (x, y, o = {}) => ({ pointerId: 1, pointerType: 'touch', button: 0, clientX: x, clientY: y, target: el(), ...o })
const never = () => false

function gesture(t, path, o = {}) {
  t.down(ev(path[0][0], path[0][1], o))
  for (const [x, y] of path.slice(1, -1)) t.move(ev(x, y, o), never, false)
  const [x, y] = path.at(-1)
  return t.up(ev(x, y, o))
}

test('Schwelle: ab 40 px waagrecht, nach links weiter, nach rechts zurück', () => {
  assert.equal(gesture(new SwipeTracker(), [[200, 100], [180, 100], [200 - SWIPE, 100]]), 1)
  assert.equal(gesture(new SwipeTracker(), [[200, 100], [220, 100], [200 + SWIPE, 100]]), -1)
  assert.equal(gesture(new SwipeTracker(), [[200, 100], [190, 100], [200 - SWIPE + 1, 100]]), 0)
})

test('Zurück unter die Schwelle ziehen bricht ab (Auslösung erst beim Loslassen)', () => {
  assert.equal(gesture(new SwipeTracker(), [[200, 100], [120, 100], [190, 100]]), 0)
})

test('Senkrecht gehört der Seite: kein Wechsel, auch wenn danach waagrecht gezogen wird', () => {
  assert.equal(gesture(new SwipeTracker(), [[200, 100], [198, 130], [100, 140]]), 0)
  assert.equal(swipeDirection(-60, -90), 0)
})

test('Nie auf Knöpfen und Links', () => {
  const t = new SwipeTracker()
  assert.equal(t.down(ev(200, 100, { target: el('button') })), 'ignore')
  assert.equal(t.up(ev(100, 100)), 0)
  assert.equal(new SwipeTracker().down(ev(200, 100, { target: el('a') })), 'ignore')
  assert.equal(new SwipeTracker().down(ev(200, 100, { target: el('[role="button"]') })), 'ignore')
})

test('Zweiter Finger bricht ab, Zoomen bleibt möglich', () => {
  const t = new SwipeTracker()
  assert.equal(t.down(ev(200, 100)), 'start')
  t.move(ev(150, 100), never, false)
  assert.equal(t.down(ev(300, 100, { pointerId: 2 })), 'abort')
  assert.equal(t.up(ev(100, 100)), 0)
  assert.equal(t.up(ev(300, 100, { pointerId: 2 })), 0)
  // danach geht eine neue Geste wieder
  assert.equal(gesture(t, [[200, 100], [150, 100], [100, 100]]), 1)
})

test('pointercancel bricht ab', () => {
  const t = new SwipeTracker()
  t.down(ev(200, 100))
  t.move(ev(120, 100), never, false)
  t.cancel(ev(120, 100))
  assert.equal(t.up(ev(100, 100)), 0)
})

test('Maus: nur Hauptknopf; mit mouseStart nur dort, wo die Seite es erlaubt', () => {
  assert.equal(new SwipeTracker().down(ev(200, 100, { pointerType: 'mouse', button: 2 })), 'ignore')
  const pic = new SwipeTracker({ mouseStart: (t) => !!t.closest('.pglyph') })
  assert.equal(pic.down(ev(200, 100, { pointerType: 'mouse' })), 'ignore')
  assert.equal(pic.down(ev(200, 100, { pointerType: 'mouse', target: el('.pglyph') })), 'start')
  // Touch beginnt überall (Text wird am Handy lange gedrückt markiert, nicht gezogen)
  assert.equal(new SwipeTracker({ mouseStart: () => false }).down(ev(200, 100)), 'start')
})

test('Mitziehen: 0,4 der Strecke, höchstens 56 px, am Rand 0,15, bei reduzierter Bewegung nicht', () => {
  assert.equal(followOffset(-50, false), -20)
  assert.equal(followOffset(-500, false), -FOLLOW_MAX)
  assert.equal(followOffset(100, true), Math.round(100 * EDGE))
  const t = new SwipeTracker()
  t.down(ev(200, 100))
  assert.equal(t.move(ev(196, 100), never, false), null) // Richtung noch offen
  assert.equal(t.move(ev(150, 100), never, false), -20)
  assert.equal(t.move(ev(150, 100), () => true, false), Math.round(-50 * EDGE))
  assert.equal(t.move(ev(150, 100), never, true), null)
})
