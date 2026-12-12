// Probe für die Startseite als Wegweiser (src/lib/hub.ts, 12.12.2026): Hero-Folie aus dem Kopf der
// Session, Seite der Mehrheit aus dem Rats-Index. Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { heroPattern, legPatternCount, majoritySideOf, sameSides, sideBar, sideGroups } from '../src/lib/hub.ts'

const items = [
  { index: 0, majority: ['G', 'S'], others: ['RL', 'V'], type: 'one_camp', count: 40, share: 0.4 },
  { index: 1, majority: ['RL', 'V'], others: ['G', 'S'], type: 'one_camp', count: 34, share: 0.34 },
  { index: 2, majority: ['S', 'RL'], others: ['G', 'V'], type: 'cross_camp', count: 26, share: 0.26 },
]
const head = (headline, its = items) => ({ totals: { votes: 110, counted: 100, filtered: 10 }, patterns: { items: its }, headline })

test('Hero: Muster headline.first aus dem Kopf der Session, Anteil aus dem Export', () => {
  assert.deepEqual(heroPattern(head({ first: 1 })), { item: items[1], share: 0.34, count: 34, counted: 100, tied: 0 })
  // first ist der Index im Export, nicht die Stelle in der Liste
  const shuffled = [items[2], items[0], items[1]]
  assert.equal(heroPattern(head({ first: 2 }, shuffled))?.item, items[2])
})

test('Hero: Anteil null unter minVotes, die Anzahlen bleiben', () => {
  const below = items.map((x) => ({ ...x, share: null }))
  assert.deepEqual(heroPattern(head({ first: 0 }, below)), { item: below[0], share: null, count: 40, counted: 100, tied: 0 })
})

test('Hero: Gleichstand auf Platz 1 aus tiedWith, ältere Exporte aus tie und second', () => {
  assert.equal(heroPattern(head({ first: 0, second: 1, tie: true, tiedWith: [1, 2] }))?.tied, 2)
  assert.equal(heroPattern(head({ first: 0, second: 1, tie: true }))?.tied, 1)
  assert.equal(heroPattern(head({ first: 0, second: 1, tie: false }))?.tied, 0)
  assert.equal(heroPattern(head({ first: 0, second: 1, tie: true, tiedWith: [] }))?.tied, 0)
  // Indexe ohne Muster im Export zählen nicht
  assert.equal(heroPattern(head({ first: 0, tiedWith: [9] }))?.tied, 0)
})

test('Hero: ohne Schlagzeile oder Muster keine Folie, kein eigenes «häufigstes»', () => {
  assert.equal(heroPattern(head(null)), null)
  assert.equal(heroPattern(head(undefined)), null)
  assert.equal(heroPattern({ totals: { votes: 0, counted: 0, filtered: 0 } }), null)
  assert.equal(heroPattern(head({ first: 7 })), null)
  assert.equal(heroPattern(head({ first: 0 }, [{ ...items[0], count: 0 }])), null)
  assert.equal(heroPattern(null), null)
})

const side = {
  counted: 200,
  left: { groups: ['G', 'S', 'GL'], count: 95, share: 0.475 },
  right: { groups: ['RL', 'V'], count: 100, share: 0.5 },
  even: { count: 5, share: 0.025 },
}

test('Seite der Mehrheit: vollständiges Feld unverändert übernommen', () => {
  assert.deepEqual(majoritySideOf(side), side)
})

test('Seite der Mehrheit: Anteile null (unter minVotes) bleiben null, Anzahlen stehen', () => {
  const below = { ...side, left: { ...side.left, share: null }, right: { ...side.right, share: null }, even: { count: 5, share: null } }
  assert.deepEqual(majoritySideOf(below), below)
})

test('Seite der Mehrheit: fehlendes, null oder unvollständiges Feld ergibt null', () => {
  assert.equal(majoritySideOf(undefined), null)
  assert.equal(majoritySideOf(null), null)
  assert.equal(majoritySideOf({ ...side, counted: 0 }), null)
  assert.equal(majoritySideOf({ ...side, left: undefined }), null)
  assert.equal(majoritySideOf({ ...side, right: { ...side.right, groups: [] } }), null)
  assert.equal(majoritySideOf({ ...side, even: {} }), null)
  assert.equal(majoritySideOf({ ...side, left: { ...side.left, count: '95' } }), null)
})

test('Balken: Breiten aus count / counted, zusammen 100', () => {
  const w = sideBar(side)
  assert.deepEqual(w, { left: 47.5, even: 2.5, right: 50 })
  assert.equal(w.left + w.even + w.right, 100)
})

test('Fraktionen einer Seite über beide Räte in der Folge des Exports', () => {
  const sr = { ...side, left: { ...side.left, groups: ['G', 'S'] } }
  const order = ['G', 'S', 'GL', 'M-E', 'RL', 'V']
  assert.deepEqual(sideGroups([side, sr], 'left', order), ['G', 'S', 'GL'])
  assert.deepEqual(sideGroups([sr, side], 'left', order), ['G', 'S', 'GL'])
  assert.deepEqual(sideGroups([null, sr], 'right', order), ['RL', 'V'])
  assert.deepEqual(sideGroups([{ ...side, right: { ...side.right, groups: ['X', 'V'] } }], 'right', order), ['V', 'X'])
  assert.deepEqual(sideGroups([null, null], 'left', order), [])
})

test('Gleiche Seiten nur bei denselben Fraktionen in allen gezeigten Räten', () => {
  const sr = { ...side, left: { ...side.left, groups: ['G', 'S'] } }
  assert.equal(sameSides([side]), true)
  assert.equal(sameSides([side, { ...side, counted: 50 }]), true)
  assert.equal(sameSides([side, { ...side, left: { ...side.left, groups: ['GL', 'S', 'G'] } }]), true)
  assert.equal(sameSides([side, sr]), false)
  assert.equal(sameSides([side, { ...side, right: { ...side.right, groups: ['RL', 'V', 'M-E'] } }]), false)
  assert.equal(sameSides([]), false)
})

test('Anzahl Muster je Rat aus dem Index, nicht aus den Regeln', () => {
  const p = (n, maxCount = 1) => ({ items: Array.from({ length: n }, () => ({ count: 10 })), other: { maxCount } })
  assert.deepEqual(legPatternCount([p(4), p(4)]), { k: 4, neutral: false })
  assert.deepEqual(legPatternCount([p(4), p(3)]), { k: null, neutral: false })
  assert.deepEqual(legPatternCount([p(4), undefined]), { k: 4, neutral: false })
  assert.deepEqual(legPatternCount([p(4, 10), p(4)]), { k: 4, neutral: true })
  assert.deepEqual(legPatternCount([undefined, null]), { k: null, neutral: false })
})
