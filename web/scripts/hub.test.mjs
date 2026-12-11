// Probe für den Satz im Hero der Startseite (src/lib/hub.ts, A54): Muster und Anteil aus dem Export.
// Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { HERO_PATTERNS, heroItems, heroLead } from '../src/lib/hub.ts'

const items = [
  { index: 0, count: 40, share: 0.2778 },
  { index: 1, count: 34, share: 0.2361 },
  { index: 2, count: 30, share: 0.2083 },
]
const headline = { first: 0, second: 1 }

test('Ohne Schlagzeile die ersten Muster in der Rangfolge des Exports', () => {
  assert.deepEqual(heroItems(items), items.slice(0, HERO_PATTERNS))
  assert.deepEqual(heroItems(items, null), items.slice(0, HERO_PATTERNS))
})

test('Mit Schlagzeile genau deren zwei Muster', () => {
  assert.deepEqual(heroItems(items, { first: 2, second: 0 }), [items[2], items[0]])
  assert.deepEqual(heroItems(items, { first: 1, second: null }), [items[1]])
})

test('Anteil unverändert aus headline.coverage, keine Summe im Browser', () => {
  // absichtlich nicht 74/144: die Seite übernimmt, was der Export sagt
  assert.deepEqual(heroLead(items, headline, { count: 74, share: 0.5 }), { k: 2, share: 0.5, counts: [40, 34] })
})

test('Ohne Feld (ältere Exporte) oder unter minVotes: nur Anzahlen je Muster', () => {
  assert.deepEqual(heroLead(items, headline, null), { k: 2, share: null, counts: [40, 34] })
  assert.deepEqual(heroLead(items, undefined, null), { k: 2, share: null, counts: [40, 34] })
  assert.deepEqual(heroLead([{ index: 0, count: 5, share: null }, { index: 1, count: 3, share: null }], headline, { count: 8, share: null }), { k: 2, share: null, counts: [5, 3] })
})

test('Ein Muster: dessen Anteil aus dem Export; keines: null', () => {
  assert.deepEqual(heroLead(items.slice(0, 1), { first: 0, second: null }, null), { k: 1, share: 0.2778, counts: [40] })
  assert.equal(heroLead([], headline, null), null)
})
