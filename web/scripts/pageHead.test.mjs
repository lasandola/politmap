// Probe für den Kopf der nicht vorgerenderten Seiten (src/lib/pageHead.ts): Jede indexierbare Seite der
// App setzt Canonical, hreflang und Open Graph über genau einen Aufruf von usePageHead, App.tsx selbst
// keinen (er würde die Angaben der Seite entfernen). Dazu der Kernsatz der Rats- und Legislaturseite
// (src/lib/deckText.ts), derselbe Satz wie die erste Folie. Die Kataloge laden Inhalte (JSON), darum
// über Vite. Aufruf: npm test. Zahlen erfunden, nur für die Probe.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url))
const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf-8')
const calls = (text) => (text.match(/\busePageHead\(/g) ?? []).length

// Seiten mit eigenem Aufruf: je Komponente genau einer, Missing-Seiten haben ihren eigenen
const PAGES = {
  'pages/ReportPage.tsx': 1,
  'pages/LegislaturePage.tsx': 1,
  'pages/VotesPage.tsx': 1,
  'pages/VotesLegPage.tsx': 1,
  'pages/VotePage.tsx': 1,
  'pages/WorkshopPage.tsx': 1,
  'pages/GroupPage.tsx': 1,
  'pages/SessionPage.tsx': 2,
  'pages/BusinessesPage.tsx': 2,
  'pages/LegBusinessesPage.tsx': 2,
  'pages/LegislatureBothPage.tsx': 2,
  'pages/BusinessPage.tsx': 2,
  'pages/StoriesPage.tsx': 2,
}

test('jede Seite der App setzt ihren Kopf genau einmal, App.tsx nie', () => {
  for (const [file, n] of Object.entries(PAGES)) assert.equal(calls(src(file)), n, file)
  assert.equal(calls(src('App.tsx')), 0)
})

test('Listen: Kopf immer gesetzt, noindex nur für Filter und Reihenfolge', () => {
  // Früher usePageHead(null) ohne Filter: dann fehlte das Canonical der ungefilterten Liste
  for (const file of ['pages/VotesPage.tsx', 'pages/VotesLegPage.tsx']) {
    const text = src(file)
    assert.doesNotMatch(text, /usePageHead\([^)]*\?[^)]*:\s*null/s, file)
    assert.match(text, /noindex:/, file)
  }
})

test('fehlende Abstimmung und Fraktion ohne Index', () => {
  assert.match(src('pages/VotePage.tsx'), /noindex: !vote/)
  assert.match(src('pages/GroupPage.tsx'), /noindex: !g/)
})

let server
let deckLead
let listJoin
const cat = {}

before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  deckLead = (await server.ssrLoadModule('/src/lib/deckText.ts')).deckLead
  listJoin = (await server.ssrLoadModule('/src/i18n/index.ts')).listJoin
  for (const l of ['de', 'fr', 'it']) cat[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default
})
after(() => server?.close())

const groups = [
  { code: 'A', abbr: { de: 'AA', fr: 'AF', it: 'AI' } },
  { code: 'B', abbr: { de: 'BB', fr: 'BF', it: 'BI' } },
  { code: 'C', abbr: { de: 'CC', fr: 'CF', it: 'CI' } },
]
const patterns = {
  items: [
    { index: 0, count: 40, majority: ['B', 'A'] },
    { index: 1, count: 30, majority: ['C', 'B'] },
  ],
  other: { count: 10, combinations: 3, maxCount: 5 },
}
const report = (counted, extra = {}) => ({
  totals: { counted },
  headline: { first: 0, second: 1, close: false, tie: false },
  coalitionTypes: [{ type: 'cross_camp', count: 12 }],
  groups,
  ...extra,
})

test('Kernsatz: Satz der ersten Folie, Name beginnt mit dem Unterschied (lib/majorityName.ts)', () => {
  for (const l of ['de', 'fr', 'it']) {
    const m = cat[l]
    // Mehrheit B, A von A, B, C: es fehlt weniger, als dabei ist, also «alle ausser CC»
    const names = m.majorityName.exceptInline([groups[2].abbr[l]], (xs) => listJoin(xs, m))
    assert.equal(deckLead(report(80), patterns, l, m), m.deck.first(names, 40, 80), l)
  }
})

test('Kernsatz: Fraktionen der Mehrheit in der Folge des Berichts, wenn nicht weniger fehlen', () => {
  const four = [...groups, { code: 'D', abbr: { de: 'DD', fr: 'DF', it: 'DI' } }]
  for (const l of ['de', 'fr', 'it']) {
    const m = cat[l]
    // Mehrheit B, A von vier: Gleichstand, also die Mehrheit, A vor B wie in groups
    const names = listJoin([groups[0].abbr[l], groups[1].abbr[l]], m)
    assert.equal(deckLead(report(80, { groups: four }), patterns, l, m), m.deck.first(names, 40, 80), l)
  }
})

test('Kernsatz ohne gezählte Abstimmung, ohne Muster und nur mit der Lager-Folie', () => {
  assert.equal(deckLead(report(0), patterns, 'de', cat.de), cat.de.bilanz.headlineNone)
  // Ältere Exporte ohne Muster: nur die Lager-Folie
  assert.equal(deckLead(report(80), null, 'it', cat.it), cat.it.deck.cross(12, 80))
  // Weder Muster noch Lager-Folie: kein Satz, die Seite nimmt ihren Titel
  assert.equal(deckLead(report(80, { coalitionTypes: [] }), null, 'fr', cat.fr), null)
})
