// Probe für das Gedächtnis der Marken beim Wechsel von Rat und Session (src/lib/glideMemory.ts,
// docs/ui.md «Bewegung»): Art des Wechsels, nur von der unmittelbar vorigen Seite desselben Typs,
// Stand mitten im Gleiten, Vorher-Marke. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { GlideMemory, beforeValue, between, differs } from '../src/lib/glideMemory.ts'

const vals = (o) => new Map(Object.entries(o))

test('Art des Wechsels: Rat, Zeitraum, Sprache allein keiner, anderer Seitentyp keiner', () => {
  const g = new GlideMemory('/de/nr/5216/')
  assert.equal(g.switchKind(), null)
  g.track('/de/nr/5215/')
  assert.equal(g.switchKind(), 'scope')
  g.track('/de/sr/5215/')
  assert.equal(g.switchKind(), 'council')
  g.track('/fr/sr/5215/')
  assert.equal(g.switchKind(), null)
  g.track('/fr/sr/leg52/')
  assert.equal(g.switchKind(), 'scope')
  g.track('/fr/nr/leg52/')
  assert.equal(g.switchKind(), 'council')
  g.track('/fr/nr/leg52/votes/')
  assert.equal(g.switchKind(), null)
  // Gleiche Adresse (Anker, Suche): kein neuer Schritt
  g.track('/fr/nr/leg52/votes')
  assert.equal(g.switchKind(), null)
})

test('Werte nur von der unmittelbar vorigen Seite desselben Typs', () => {
  const g = new GlideMemory('/de/nr/5216/')
  g.record('band|nr|g.s', vals({ dot: [0.3] }))
  assert.equal(g.recall('band|nr|g.s'), null, 'ohne Wechsel kein Rest')
  g.track('/de/nr/5215/')
  assert.deepEqual(g.recall('band|nr|g.s')?.get('dot'), [0.3])
  assert.equal(g.recall('band|sr|g.s'), null, 'anderer Schlüssel')
  assert.equal(g.recall(null), null)
  // Die neue Seite schreibt ihren Stand; ein Umweg über eine andere Seite löscht den Rest
  g.record('band|nr|g.s', vals({ dot: [0.4] }))
  g.track('/de/nr/5215/votes/')
  g.track('/de/nr/5214/')
  assert.equal(g.recall('band|nr|g.s'), null)
})

test('Zurück und erneuter Wechsel: immer der Stand der zuletzt gezeigten Seite', () => {
  const g = new GlideMemory('/de/nr/leg52/')
  g.record('ladder', vals({ 'S|G': [0.6] }))
  g.track('/de/sr/leg52/')
  assert.deepEqual(g.recall('ladder')?.get('S|G'), [0.6])
  g.record('ladder', vals({ 'S|G': [0.8] }))
  // Abbau mitten im Gleiten: Stand ersetzen, die Adresse bleibt die der Seite
  g.track('/de/nr/leg52/')
  g.update('ladder', vals({ 'S|G': [0.7] }))
  assert.deepEqual(g.recall('ladder')?.get('S|G'), [0.7])
})

test('Gelesene Werte sind eine Kopie', () => {
  const g = new GlideMemory('/de/nr/5216/')
  g.record('x', vals({ a: [1] }))
  g.track('/de/nr/5215/')
  g.recall('x').set('a', [2])
  assert.deepEqual(g.recall('x').get('a'), [1])
})

test('Zwischenstand, Unterschied und Vorher-Marke', () => {
  assert.deepEqual(between([0, 10], [1, 20], 0.5), [0.5, 15])
  assert.deepEqual(between([0], [1], 2), [1])
  assert.deepEqual(between([0], [1], -1), [0])
  assert.equal(differs([0.3], [0.3]), false)
  assert.equal(differs([0.3], [0.3004]), false)
  assert.equal(differs([0.3], [0.31]), true)
  assert.equal(differs([0.3], [0.3, 1]), true)
  assert.equal(differs(undefined, [0.3]), true)
  assert.equal(differs(undefined, undefined), false)
  const prev = vals({ dot: [0.25] })
  assert.equal(beforeValue(prev, 'dot', 0.4), 0.25)
  assert.equal(beforeValue(prev, 'dot', 0.25), null, 'gleicher Wert: keine Marke')
  assert.equal(beforeValue(prev, 'dot', null), null)
  assert.equal(beforeValue(prev, 'line', 0.4), null)
  assert.equal(beforeValue(null, 'dot', 0.4), null)
})
