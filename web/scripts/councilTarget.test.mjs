// Probe für src/lib/councilTarget.ts (Ziele des Rats-Umschalters, Legislaturen der Fraktionsseite) und
// src/lib/crumbs.ts (Brotkrumen eines Rats). Daten erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { councilTarget, groupInLegislature } from '../src/lib/councilTarget.ts'
import { councilCrumbs } from '../src/lib/crumbs.ts'

const session = (id, start) => ({ id, start })
const patterns = (majority, others) => ({ items: [{ majority, others }] })
// Ständerat: ohne die Sondersession 5203; die 51. Legislatur ohne Auswertung, die 53. ohne Fraktion C-D
const sr = {
  council: 'sr',
  legislatures: [
    { number: 53, id: 'sr-leg53', patterns: patterns(['A'], ['B']), sessions: [session('sr-5301', '2027-12-06')] },
    { number: 52, id: 'sr-leg52', patterns: patterns(['A', 'B'], ['C-D']), sessions: [session('sr-5202', '2024-02-26'), session('sr-5204', '2024-05-27')] },
    { number: 51, sessions: [session('sr-5119', '2023-09-11')] },
  ],
}

test('Gleiche Session oder Legislatur im anderen Rat, auf jeder Art Seite', () => {
  for (const page of ['report', 'votes', 'workshop']) {
    assert.equal(councilTarget(sr, '5202', page), '5202')
    assert.equal(councilTarget(sr, 'leg52', page), 'leg52')
  }
  assert.equal(councilTarget(sr, '5202', 'group', 'c-d'), '5202')
  assert.equal(councilTarget(sr, 'leg52', 'group', 'c-d'), 'leg52')
})

test('Session nur in einem Rat: Bilanz und Fraktion ohne Ziel, Listen und Werkstatt zur neusten', () => {
  assert.equal(councilTarget(sr, '5203', 'report'), null)
  assert.equal(councilTarget(sr, '5203', 'group', 'a'), null)
  assert.equal(councilTarget(sr, '5203', 'votes'), '5301')
  assert.equal(councilTarget(sr, '5203', 'workshop'), '5301')
})

test('Legislatur ohne Auswertung: nur die Abstimmungen führen hin', () => {
  assert.equal(councilTarget(sr, 'leg51', 'report'), null)
  assert.equal(councilTarget(sr, 'leg51', 'group', 'a'), null)
  assert.equal(councilTarget(sr, 'leg51', 'votes'), 'leg51')
  assert.equal(councilTarget(sr, 'leg51', 'workshop'), 'leg53')
})

test('Fraktion, die es im anderen Rat nicht gibt: ohne Ziel', () => {
  assert.equal(councilTarget(sr, '5202', 'group', 'gl'), null)
  assert.equal(councilTarget(sr, 'leg53', 'group', 'c-d'), null)
  assert.equal(councilTarget(sr, '5301', 'group', 'c-d'), null)
})

test('Ohne Index oder ohne Sessionen kein Ziel', () => {
  for (const index of [null, undefined, { council: 'sr', legislatures: [] }]) {
    for (const page of ['report', 'group', 'votes', 'workshop']) {
      assert.equal(councilTarget(index, '5202', page, 'a'), null)
      assert.equal(councilTarget(index, 'leg52', page, 'a'), null)
    }
  }
})

test('Zeitraum-Wähler der Fraktion: nur Legislaturen mit dieser Fraktion', () => {
  assert.equal(groupInLegislature(sr, 52, 'c-d'), true)
  assert.equal(groupInLegislature(sr, 53, 'c-d'), false)
  assert.equal(groupInLegislature(sr, 51, 'a'), false) // ohne Auswertung keine Fraktionsseite
  // Nicht bekannt (Index lädt, Export ohne Muster): nicht ausschliessen
  assert.equal(groupInLegislature(undefined, 52, 'c-d'), true)
  assert.equal(groupInLegislature({ council: 'sr', legislatures: [{ number: 50, id: 'sr-leg50', sessions: [] }] }, 50, 'x'), true)
})

const m = { council: { NR: 'Nationalrat', SR: 'Ständerat' }, scope: { legislatureN: (n) => `${n}. Legislatur` } }
const report = { council: 'SR', title: { de: 'Sommersession 2024' }, start: '2024-05-27' }

test('Brotkrumen: Zeitraum beider Räte, dann der Rat, bei Session und Legislatur gleich', () => {
  assert.deepEqual(councilCrumbs('de', m, report, 'sr', '5204'), [
    { label: 'Sommersession 2024', href: '/de/5204/' },
    { label: 'Ständerat', href: '/de/sr/5204/' },
  ])
  assert.deepEqual(councilCrumbs('de', m, report, 'sr', 'leg52'), [
    { label: '52. Legislatur', href: '/de/leg52/' },
    { label: 'Ständerat', href: '/de/sr/leg52/' },
  ])
})
