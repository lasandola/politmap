// Probe für den Satz im Hero der Startseite (src/lib/hub.ts, A54): Anteil der gezeigten Muster.
// Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { HERO_PATTERNS, heroItems, heroLead } from '../src/lib/hub.ts'

const items = [
  { count: 40, share: 0.2778 },
  { count: 34, share: 0.2361 },
  { count: 30, share: 0.2083 },
]

test('Hero zeigt die ersten Muster in der Rangfolge des Exports', () => {
  assert.deepEqual(heroItems(items), items.slice(0, HERO_PATTERNS))
})

test('Anteil aus der Summe der Anzahlen, auf vier Stellen gerundet', () => {
  assert.deepEqual(heroLead(items, 144), { k: 2, count: 74, share: 0.5139 })
})

test('Unter minVotes (Anteil null) nur die Anzahl', () => {
  assert.deepEqual(heroLead([{ count: 5, share: null }, { count: 3, share: null }], 12), { k: 2, count: 8, share: null })
})

test('Ein Muster oder keines', () => {
  assert.deepEqual(heroLead(items.slice(0, 1), 144), { k: 1, count: 40, share: 0.2778 })
  assert.equal(heroLead([], 144), null)
  assert.equal(heroLead(items, 0), null)
})
