// Probe für den Kopf der Sessionsbilanz als Folien (src/lib/deck.ts, PLAN M3.10): Satzwahl,
// Kästchenraster, Wort zur Einordnung, Balken aus dem Rats-Index, Lager-Satz.
// Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { axisFromLegislature, barValues, boxBlocks, boxColumns, campSides, compareWord, deckSlides } from '../src/lib/deck.ts'

const items = [
  { index: 0, count: 40 },
  { index: 1, count: 34 },
  { index: 2, count: 36 },
  { index: 3, count: 22 },
]
const base = { counted: 144, items, otherMaxCount: 3, hasCross: true }
const roles = (slides) => slides.map((s) => (s.kind === 'cross' ? 'cross' : `${s.role}:${s.item.index}`))

test('Satzwahl: erstes Muster, zweites knapp dahinter, dann Lager', () => {
  const h = { first: 0, second: 2, close: true, tie: false, tiedWith: [] }
  assert.deepEqual(roles(deckSlides({ ...base, headline: h })), ['first:0', 'close:2', 'cross'])
})

test('Satzwahl: zweites nicht knapp heisst «am zweithäufigsten»; close null (unter minVotes) ebenso', () => {
  assert.deepEqual(roles(deckSlides({ ...base, headline: { first: 0, second: 2, close: false, tie: false } })), ['first:0', 'second:2', 'cross'])
  assert.deepEqual(roles(deckSlides({ ...base, headline: { first: 0, second: 2, close: null, tie: false } })), ['first:0', 'second:2', 'cross'])
})

test('Satzwahl: Gleichstand, je eine Folie pro gleichauf liegendem Muster', () => {
  const tied = [
    { index: 0, count: 30 },
    { index: 1, count: 30 },
    { index: 2, count: 30 },
  ]
  const two = { first: 0, second: 1, close: null, tie: true, tiedWith: [1] }
  const s2 = deckSlides({ ...base, items: tied, headline: two })
  assert.deepEqual(roles(s2), ['tiedFirst:0', 'tie:1', 'cross'])
  assert.equal(s2[0].tied, 1) // erste Folie nennt die Zahl der übrigen, keines allein «am häufigsten»
  const three = { first: 0, second: 1, close: null, tie: true, tiedWith: [1, 2] }
  const s3 = deckSlides({ ...base, items: tied, headline: three })
  assert.deepEqual(roles(s3), ['tiedFirst:0', 'tie:1', 'tie:2', 'cross'])
  assert.equal(s3[0].tied, 2)
  // ältere Exporte ohne tiedWith: second mit tie
  const old = { first: 0, second: 1, close: null, tie: true }
  assert.deepEqual(roles(deckSlides({ ...base, items: tied, headline: old })), ['tiedFirst:0', 'tie:1', 'cross'])
})

test('Satzwahl: zweiter Platz gleichauf, keine zweite Folie (kein Rangwort, kein Herausgreifen)', () => {
  // wie SR Herbstsession 2025: drei Muster je 18 von 174 hinter dem ersten
  const level = [
    { index: 0, count: 71 },
    { index: 1, count: 18 },
    { index: 2, count: 18 },
    { index: 3, count: 18 },
  ]
  const h = { first: 0, second: 1, close: false, tie: false, tiedWith: [] }
  assert.deepEqual(roles(deckSlides({ ...base, counted: 174, items: level, otherMaxCount: 12, headline: h })), ['first:0', 'cross'])
  // zwei gleichauf, auch knapp dahinter: keine zweite Folie
  const pair = [level[0], { index: 1, count: 70 }, { index: 2, count: 70 }]
  assert.deepEqual(roles(deckSlides({ ...base, counted: 174, items: pair, headline: { ...h, close: true } })), ['first:0', 'cross'])
  // ein Muster ohne Abstimmung zählt nicht als gleichauf, solange second Abstimmungen hat
  assert.deepEqual(roles(deckSlides({ ...base, items: [level[0], level[1], { index: 2, count: 0 }], headline: h })), ['first:0', 'second:1', 'cross'])
})

test('Satzwahl: übrige Zusammensetzung so häufig wie das zweite Muster, ohne Rangwort', () => {
  const h = { first: 0, second: 2, close: false, tie: false, tiedWith: [] }
  assert.deepEqual(roles(deckSlides({ ...base, otherMaxCount: 36, headline: h })), ['first:0', 'also:2', 'cross'])
  assert.deepEqual(roles(deckSlides({ ...base, otherMaxCount: 35, headline: h })), ['first:0', 'second:2', 'cross'])
  // knapp dahinter bleibt «Fast gleich oft» (ohne Rangwort)
  assert.deepEqual(roles(deckSlides({ ...base, otherMaxCount: 36, headline: { ...h, close: true } })), ['first:0', 'close:2', 'cross'])
})

test('Satzwahl: übrige Zusammensetzung mindestens so häufig, ohne Rangwort', () => {
  const h = { first: 0, second: 2, close: true, tie: false, tiedWith: [] }
  assert.deepEqual(roles(deckSlides({ ...base, otherMaxCount: 40, headline: h })), ['among:0', 'also:2', 'cross'])
})

test('Satzwahl: ohne zweites Muster, ohne Muster, ohne Zählung', () => {
  assert.deepEqual(roles(deckSlides({ ...base, headline: { first: 0, second: null, close: null, tie: false } })), ['first:0', 'cross'])
  // zweites Muster ohne Abstimmung: keine Folie
  const zero = [items[0], { index: 1, count: 0 }]
  assert.deepEqual(roles(deckSlides({ ...base, items: zero, headline: { first: 0, second: 1, close: false, tie: false } })), ['first:0', 'cross'])
  assert.deepEqual(roles(deckSlides({ ...base, items: [], headline: undefined })), ['cross'])
  assert.deepEqual(roles(deckSlides({ ...base, headline: null })), ['cross'])
  assert.deepEqual(deckSlides({ ...base, counted: 0, headline: { first: 0, second: 2, close: true, tie: false } }), [])
})

test('Kästchenraster: Spalten nach Breite und Anzahl, höchstens neun Zeilen', () => {
  assert.equal(boxColumns(144, true), 20)
  assert.equal(boxColumns(180, true), 20)
  assert.equal(boxColumns(181, true), 30)
  assert.equal(boxColumns(270, true), 30)
  assert.equal(boxColumns(271, true), 40)
  assert.equal(boxColumns(144, false), 30)
  assert.equal(boxColumns(270, false), 30)
  assert.equal(boxColumns(271, false), 40)
  for (const n of [1, 79, 144, 238, 360, 361, 999]) {
    for (const wide of [true, false]) assert.ok(Math.ceil(n / boxColumns(n, wide)) <= 9, `${n} ${wide}`)
  }
})

test('Kästchen: gefüllte zuerst, Blöcke zu zehn', () => {
  const b = boxBlocks(23, 12)
  assert.deepEqual(b.map((x) => x.length), [10, 10, 3])
  assert.equal(b.flat().filter(Boolean).length, 12)
  assert.deepEqual(b.flat().slice(10, 13), [true, true, false])
  assert.equal(b.flat().lastIndexOf(true), 11)
  assert.deepEqual(boxBlocks(0, 0), [])
})

const scale = { value: 0.28, min: 0.17, max: 0.39, median: 0.26, sessions: ['a', 'b', 'c'], basis: 'legislature', position: 'within' }

test('Wort zur Einordnung nur aus scale.position', () => {
  assert.equal(compareWord(scale, false), 'within')
  assert.equal(compareWord({ ...scale, position: 'above' }, false), 'above')
  assert.equal(compareWord({ ...scale, position: 'below' }, false), 'below')
  assert.equal(compareWord({ ...scale, position: null }, false), 'none')
  assert.equal(compareWord(null, false), 'none')
  assert.equal(compareWord(scale, true), 'none') // unter minVotes kein Vergleich
})

test('Balken aus dem Index in der Folge von scale.sessions, sonst Rückfall', () => {
  const point = (id, v) => ({ sessionId: id, status: 'final', counted: 100, belowMinimum: false, crossCamp: { count: 0, share: v }, patterns: [], coverage: { count: 0, share: null } })
  const per = [point('c', 0.3), point('a', 0.1712), point('b', 0.3891), point('x', 0.9)]
  assert.deepEqual(barValues(scale, per, (p) => p.crossCamp.share, 2), [0.1712, 0.3891, 0.3])
  assert.equal(barValues(scale, per.slice(1), (p) => p.crossCamp.share, 2), null) // Session fehlt
  assert.equal(barValues(scale, null, (p) => p.crossCamp.share, 2), null) // ohne Index
  assert.equal(barValues(null, per, (p) => p.crossCamp.share, 2), null) // ohne Band
  // gerundet nicht genau min und max des Bands: Rückfall statt widersprüchlicher Balken
  assert.equal(barValues({ ...scale, max: 0.4 }, per, (p) => p.crossCamp.share, 2), null)
  assert.equal(barValues(scale, [point('a', null), point('b', 0.39), point('c', 0.3)], (p) => p.crossCamp.share, 2), null) // Wert fehlt
})

test('Lager-Satz: beide Seiten in der Folge von groups, Zentrum nie', () => {
  const groups = [
    { code: 'G', side: 'left' },
    { code: 'S', side: 'left' },
    { code: 'GL', side: 'left' },
    { code: 'M-E', side: 'center' },
    { code: 'RL', side: 'right' },
    { code: 'V', side: 'right' },
  ]
  assert.deepEqual(campSides(groups), [
    ['G', 'S', 'GL'],
    ['RL', 'V'],
  ])
  assert.deepEqual(campSides([...groups].reverse()), [
    ['V', 'RL'],
    ['GL', 'S', 'G'],
  ])
  assert.equal(campSides(groups.map((g) => ({ ...g, side: g.side === 'right' ? 'center' : g.side }))), null)
  assert.equal(campSides([]), null)
  assert.equal(axisFromLegislature('nr-leg52'), true)
  assert.equal(axisFromLegislature('nr-5216'), false)
})
