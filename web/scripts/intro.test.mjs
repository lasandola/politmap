// Probe für das Intro in sieben Tafeln (src/lib/intro.ts, A61): Bedingungen der Tafeln, drei
// häufigste Mehrheiten mit Gleichstand, gleiche Box für beide Räte, Block-Versatz, Reise.
// Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { EXPLODE, hallGeoms, introData, introHall, introPatterns, tripLayout } from '../src/lib/intro.ts'

const abbr = (s) => ({ de: s, fr: s, it: s })
const report = (council, total, need, seats) => ({
  council,
  councilSeats: { total, absoluteMajority: need },
  groups: seats.map(([code, n]) => ({ code, abbr: abbr(code), seats: n })),
})
const nrRep = report('NR', 200, 101, [['G', 23], ['S', 41], ['GL', 11], ['M-E', 31], ['RL', 27], ['V', 66]])
const srRep = report('SR', 46, 24, [['G', 3], ['S', 7], ['M-E', 15], ['RL', 12], ['V', 7]])
const pats = (...counts) => counts.map((count, i) => ({ majority: [['G', 'S'], ['V', 'RL'], ['M-E'], ['GL']][i], count }))
const council = (rep, patterns, number = 52) => ({
  hall: introHall(rep, 'de'),
  glyphGroups: rep.groups,
  title: 'Wintersession',
  lastDay: '2026-12-08',
  source: 'Quelle',
  leg: patterns ? { number, counted: 100, provisional: true, patterns } : null,
})

test('Sitze: graue Sitze aus Ratsgrösse minus Fraktionen, widersprüchliche Daten ohne Intro', () => {
  assert.equal(introHall(nrRep, 'de').rest, 1)
  assert.equal(introHall(srRep, 'de').rest, 2)
  assert.equal(introHall(report('SR', 10, 6, [['V', 11]]), 'de'), null)
  assert.equal(introData(council(nrRep, null), null), null)
})

test('Alle sieben Tafeln, wenn keine Fraktion über der Hälfte und beide Indexe Mehrheiten haben', () => {
  const d = introData(council(nrRep, pats(9, 8, 7)), council(srRep, pats(5, 4, 3)))
  assert.deepEqual(d.slides, ['chambers', 'trip', 'alone', 'blocks', 'mix', 'rows', 'go'])
})

test('Grösste Fraktion über der Hälfte in einem Rat: Tafeln 3 und 4 entfallen', () => {
  const big = report('SR', 46, 24, [['M-E', 24], ['V', 20]])
  const d = introData(council(nrRep, pats(9, 8, 7)), council(big, pats(5, 4, 3)))
  assert.deepEqual(d.slides, ['chambers', 'trip', 'mix', 'rows', 'go'])
})

test('Ohne Index, mit zu wenig Mehrheiten oder verschiedener Legislatur: Tafeln 5 und 6 entfallen', () => {
  assert.deepEqual(introData(council(nrRep, pats(9, 8, 7)), council(srRep, null)).slides, ['chambers', 'trip', 'alone', 'blocks', 'go'])
  assert.equal(introPatterns(pats(9)), null)
  assert.deepEqual(introData(council(nrRep, pats(9, 8)), council(srRep, pats(5, 4), 51)).slides.includes('mix'), false)
})

test('Drei häufigste Mehrheiten in der Folge des Exports; Gleichstand auf Platz drei: nur zwei', () => {
  assert.deepEqual(introPatterns(pats(9, 8, 7, 6)).map((p) => p.count), [9, 8, 7])
  assert.deepEqual(introPatterns(pats(9, 8, 7, 7)).map((p) => p.count), [9, 8])
  assert.deepEqual(introPatterns(pats(9, 9, 7, 6)).map((p) => p.count), [9, 9, 7])
  assert.deepEqual(introPatterns(pats(9, 8)).map((p) => p.count), [9, 8])
})

test('Halbrunde: gleiche Box für beide Räte, unten bündig, alle Sitze, Reihen von innen', () => {
  const [nr, sr] = hallGeoms([introHall(nrRep, 'de'), introHall(srRep, 'de')], 13)
  assert.equal(nr.W, sr.W)
  assert.equal(nr.H, sr.H)
  assert.equal(nr.seats.length, 200)
  assert.equal(sr.seats.length, 46)
  assert.equal(nr.seats.filter((s) => s.code === null).length, 1)
  const bottom = (g) => Math.max(...g.seats.map((s) => s.y + g.r))
  assert.ok(Math.abs(bottom(nr) - bottom(sr)) < 0.01)
  assert.ok(sr.r > nr.r)
  assert.equal(Math.min(...nr.seats.map((s) => s.row)), 0)
})

test('Block-Versatz: jede Fraktion um EXPLODE nach aussen, links nach links, rechts nach rechts', () => {
  const [nr] = hallGeoms([introHall(nrRep, 'de'), introHall(srRep, 'de')])
  for (const s of Object.values(nr.shift)) assert.ok(Math.abs(Math.hypot(s.dx, s.dy) - EXPLODE) < 1e-9)
  assert.ok(nr.shift.G.dx < 0)
  assert.ok(nr.shift.V.dx > 0)
  assert.ok(Object.values(nr.shift).every((s) => s.dy <= 0))
})

test('Reise: Spuren gleich lang, Haken auf beiden Spuren, Beschriftungen in der Box', () => {
  for (const [w, h, form] of [[1088, 456, 'wide'], [720, 300, 'wide'], [350, 440, 'narrow'], [490, 320, 'land']]) {
    const g = tripLayout(w, h, form)
    const len = ([x1, y1, x2, y2]) => Math.hypot(x2 - x1, y2 - y1)
    assert.ok(Math.abs(len(g.rails[0]) - len(g.rails[1])) < 1e-6, form)
    assert.equal(g.oks.length, 2)
    assert.equal(g.votes.length, 4)
    for (const l of g.labels) assert.ok(l.x >= 0 && l.x <= w && l.y >= 0 && l.y <= h, `${form} ${l.key}`)
  }
})
