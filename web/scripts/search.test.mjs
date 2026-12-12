// Probe für src/lib/search.ts: Suche im Browser (12.12.2026) mit den Fällen der Tafel SucheFaelle.
// Kleiner Index mit amtlichen Titeln; liegen die lokalen Exporte vor (npm run fetch-data), prüft der
// letzte Test dieselben Fälle am echten Index. Aufruf: npm test.
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { test } from 'node:test'
import { fold, labelScore, lev1, markParts, markRanges, parseQuery, searchBusinesses, searchIndexOf, textMatches, votesByReport } from '../src/lib/search.ts'

const COLUMNS = ['id', 'number', 'title', 'type', 'topicFields', 'votes', 'last']
const index = (lang, rows) => ({ id: `search-${lang}`, kind: 'search', lang, source: {}, sessions: {}, topicFieldsVersion: null, topicFields: [], columns: COLUMNS, businesses: rows })

const de = index('de', [
  [20250064, '25.064', 'Rüstungsprogramm 2025', null, ['security'], { 'nr-5214': 3 }, 5214],
  [20253408, '25.3408', 'Eine Wehranleihe für die Modernisierung unserer Armee', null, ['security'], { 'nr-5215': 1 }, 5215],
  [20253790, '25.3790', 'Gefechtsübungen der Armee müssen auch hier wieder möglich sein', null, ['security'], { 'nr-5215': 1, 'sr-5216': 1 }, 5216],
  [20260051, '26.051', 'Finanzierung der Rüstungsausgaben der Armee durch Erhöhung des MWST-Satzes', null, ['finance', 'security'], { 'nr-5216': 29, 'sr-5216': 12 }, 5216],
  [20263372, '26.3372', 'Rüstungsausgaben einfrieren, bis die Finanzierung des Zusatzbedarfs beschlossen ist', null, [], { 'nr-5215': 1 }, 5215],
  [20260510, '26.510', 'Rüstungsexporte', null, [], { 'nr-5216': 2 }, 5216],
  [20260099, '26.099', 'Armeebotschaft', null, [], { 'nr-5216': 2 }, 5216],
])
const fr = index('fr', [
  [20253408, '25.3408', 'Un emprunt de défense nationale pour moderniser notre armée', null, [], { 'nr-5215': 1 }, 5215],
  [20260051, '26.051', 'Financement de dépenses d’armement de l’armée au moyen d’un relèvement de la TVA', null, [], { 'nr-5216': 29 }, 5216],
  [20260052, '26.052', 'Aménagement du territoire', null, [], { 'nr-5216': 1 }, 5216],
])
const ids = (hits) => hits.map((h) => h.row[0])

test('Falten: ohne Akzente und Gross/klein', () => {
  assert.equal(fold('Rüstung ARMÉE Città'), 'rustung armee citta')
  assert.deepEqual(parseQuery('  26.051 Armée l’armée '), [
    { text: '26.051', number: true },
    { text: 'armee', number: false },
    { text: 'l', number: false },
  ])
})

test('Ein Tippfehler: Einfügen, Löschen, Ersetzen', () => {
  assert.ok(lev1('rustng', 'rustung'))
  assert.ok(lev1('rustung', 'rustumg'))
  assert.ok(lev1('rustungg', 'rustung'))
  assert.ok(!lev1('rstng', 'rustung'))
})

test('«rüstng» findet dieselben Geschäfte wie «rüstung», nur dank Tippfehler', () => {
  const exact = searchBusinesses(de, 'rüstung')
  const typo = searchBusinesses(de, 'rüstng')
  assert.deepEqual(ids(typo).sort(), ids(exact).sort())
  assert.equal(exact.length, 4)
  assert.ok(typo.every((h) => h.typo) && exact.every((h) => !h.typo))
  // Tippfehler nur ab fünf Zeichen
  assert.equal(searchBusinesses(de, 'armx').length, 0)
})

test('Nummer genau: «26.051» trifft eins, «26.51» keins', () => {
  assert.deepEqual(ids(searchBusinesses(de, '26.051')), [20260051])
  assert.deepEqual(searchBusinesses(de, '26.51'), [])
  assert.deepEqual(searchBusinesses(de, '26.05'), [])
})

test('Rang: ganzes Wort vor Wortanfang vor Teilwort, bei Gleichstand das neuere Geschäft', () => {
  // «armee»: ganzes Wort in drei Titeln (neuere zuerst), Wortanfang in «Armeebotschaft»
  assert.deepEqual(ids(searchBusinesses(de, 'armee')), [20260051, 20253790, 20253408, 20260099])
  // «ausgaben»: nur als Teilwort
  assert.deepEqual(ids(searchBusinesses(de, 'ausgaben')), [20260051, 20263372])
})

test('Mehrere Wörter müssen alle vorkommen', () => {
  assert.deepEqual(ids(searchBusinesses(de, 'armee rüstung')), [20260051])
  assert.deepEqual(searchBusinesses(de, 'armee vignette'), [])
})

test('Französisch: «armée» und «armee» finden «armée»', () => {
  assert.deepEqual(ids(searchBusinesses(fr, 'armée')), [20260051, 20253408])
  assert.deepEqual(ids(searchBusinesses(fr, 'armee')), [20260051, 20253408])
})

test('Markierung im Original, beim Tippfehler das ganze Wort', () => {
  const t = 'Un emprunt de défense nationale pour moderniser notre armée'
  const show = (text, q, typo) => markParts(text, markRanges(text, q, typo)).map(([s, m]) => (m ? `[${s}]` : s)).join('')
  assert.equal(show(t, 'armee'), 'Un emprunt de défense nationale pour moderniser notre [armée]')
  assert.equal(show('Rüstungsausgaben einfrieren', 'rüstung'), '[Rüstung]sausgaben einfrieren')
  assert.equal(show('Rüstungsausgaben einfrieren', 'rüstng', true), '[Rüstungsausgaben] einfrieren')
  assert.equal(show('Finanzierung der Rüstungsausgaben', 'ausgaben'), 'Finanzierung der Rüstungs[ausgaben]')
  // Akzent als eigenes Zeichen im Original (NFD) bleibt im markierten Teil
  assert.equal(show('armée', 'armee'), '[armée]')
})

test('Seiten nach Namen, Nummern nie', () => {
  assert.ok(labelScore('Herbstsession 2025', 'herbst 2025') > 0)
  assert.ok(labelScore('Herbstsession 2025 · Nationalrat', 'herbst 2025') > 0)
  assert.equal(labelScore('Herbstsession 2024', 'herbst 2025'), 0)
  assert.equal(labelScore('Sicherheit und Armee', '26.051'), 0)
})

test('Listenfilter ohne Akzente, alle Wörter', () => {
  assert.ok(textMatches('26.051 Financement de dépenses d’armement de l’armée', 'armee 26.051'))
  assert.ok(!textMatches('Rüstungsausgaben', 'rustung armee'))
})

test('Abstimmungen der Treffer pro Bericht, auf Berichte begrenzt', () => {
  const hits = searchBusinesses(de, 'armee')
  const all = votesByReport(hits)
  assert.deepEqual(all.get('nr-5216'), { votes: 31, businesses: 2 })
  assert.deepEqual(all.get('nr-5215'), { votes: 2, businesses: 2 })
  const nr = votesByReport(hits, new Set(['nr-5215']))
  assert.deepEqual([...nr.keys()], ['nr-5215'])
})

test('Index prüfen: falsche Art oder Spalten ergeben null', () => {
  assert.equal(searchIndexOf({ kind: 'businessShard' }), null)
  assert.equal(searchIndexOf(null), null)
  const warn = console.warn
  console.warn = () => {}
  try {
    assert.equal(searchIndexOf({ ...de, columns: ['id', 'title'] }), null)
  } finally {
    console.warn = warn
  }
  assert.equal(searchIndexOf({ kind: 'search', columns: COLUMNS }).businesses.length, 0)
})

// Echte Daten, falls lokal vorhanden (Zahlen der Tafel SucheFaelle vom 12.12.2026 nur als Verhältnis)
const dir = new URL('../public/data/sessions/', import.meta.url)
const real = (lang) => {
  const f = new URL(`search-${lang}.json`, dir)
  return existsSync(f) ? searchIndexOf(JSON.parse(readFileSync(f, 'utf-8'))) : null
}
test('Echter Index: Fälle der Tafel SucheFaelle', { skip: !real('de') && 'keine lokalen Exporte' }, () => {
  const d = real('de')
  const f = real('fr')
  assert.deepEqual(ids(searchBusinesses(d, 'rüstng')).sort(), ids(searchBusinesses(d, 'rüstung')).sort())
  assert.ok(searchBusinesses(d, 'rüstung').length > 0)
  assert.equal(searchBusinesses(d, '26.051').length, 1)
  assert.equal(searchBusinesses(d, '26.51').length, 0)
  assert.deepEqual(ids(searchBusinesses(f, 'armee')), ids(searchBusinesses(f, 'armée')))
  assert.ok(searchBusinesses(f, 'armée').length > 0)
})
