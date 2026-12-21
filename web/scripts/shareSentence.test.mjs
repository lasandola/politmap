// Probe für «Satz kopieren» im Teilen-Menü (M2.2, src/lib/shareSentence.ts): Sätze aus den Zahlen des
// Abschnitts, Fälle der Erlasse, unter der Mindestzahl nur Anzahlen (share null, M5), Klammer mit Kontext
// und Datenstand, Quellenzeile, Französisch mit U+202F. Die Kataloge laden Inhalte (JSON), darum über Vite.
// Zahlen und Fraktionen erfunden, nur für die Probe. Aufruf: npm test.
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { after, before, test } from 'node:test'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url))
let server
let S
const cat = {}

before(async () => {
  server = await createServer({ root, configFile: false, server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error', optimizeDeps: { noDiscovery: true } })
  S = await server.ssrLoadModule('/src/lib/shareSentence.ts')
  for (const l of ['de', 'fr', 'it']) cat[l] = (await server.ssrLoadModule(`/src/i18n/${l}.ts`)).default
})
after(() => server?.close())

const vote = (outcome) => [{ result: { outcome, yes: 1, no: 1 }, groups: [] }]
const final = (nr, sr) => ({ votes: { ...(nr ? { nr: vote(nr) } : {}), ...(sr ? { sr: vote(sr) } : {}) } })

test('Erlasse: angenommen in beiden, abgelehnt in einem Rat (Beispiel des Entwurfs)', () => {
  const finals = [...Array(10).fill(final('accepted', 'accepted')), final('rejected', 'accepted'), final('rejected', 'accepted')]
  assert.equal(S.finalsSentence(finals, cat.de), 'Von 12 Erlassen in der Schlussabstimmung wurden 10 angenommen, 2 lehnte der Nationalrat ab')
})

test('Erlasse: alle Fälle, ein Erlass, keiner', () => {
  const finals = [final('accepted', 'accepted'), final('accepted', 'rejected'), final('rejected', 'rejected'), final('undetermined', 'accepted'), final('rejected', 'accepted')]
  assert.equal(
    S.finalsSentence(finals, cat.de),
    'Von 5 Erlassen in der Schlussabstimmung wurde 1 angenommen, 1 lehnte der Nationalrat ab, 1 lehnte der Ständerat ab, 1 lehnten beide Räte ab, bei 1 gab es Stimmengleichheit',
  )
  assert.deepEqual(finals.map(S.finalClass), ['accepted', 'rejectedSr', 'rejectedBoth', 'tie', 'rejectedNr'])
  assert.equal(S.finalsSentence([final('accepted', 'accepted')], cat.de), 'Der Erlass in der Schlussabstimmung wurde angenommen')
  assert.equal(S.finalsSentence([final('accepted', 'rejected')], cat.de), 'Der Erlass in der Schlussabstimmung wurde vom Ständerat abgelehnt')
  // Nur ein Rat mit Schlussabstimmung: zählt nach diesem Rat
  assert.equal(S.finalsSentence([final('accepted', null), final(null, 'rejected')], cat.de), 'Von 2 Erlassen in der Schlussabstimmung wurde 1 angenommen, 1 lehnte der Ständerat ab')
  assert.equal(S.finalsSentence([], cat.de), null)
  for (const l of ['fr', 'it']) assert.ok(S.finalsSentence([final('accepted', 'accepted'), final('rejected', 'accepted')], cat[l]).length > 20, l)
})

const groups = [
  { code: 'A', abbr: { de: 'AA', fr: 'AF', it: 'AI' } },
  { code: 'B', abbr: { de: 'BB', fr: 'BF', it: 'BI' } },
  { code: 'C', abbr: { de: 'CC', fr: 'CF', it: 'CI' } },
  { code: 'D', abbr: { de: 'DD', fr: 'DF', it: 'DI' } },
]
const report = (counted, share) => ({
  totals: { counted },
  headline: { first: 0, second: 1, close: false, tie: false },
  coalitionTypes: [],
  groups,
  patterns: {
    items: [
      { index: 0, count: Math.round(counted / 2), share, majority: ['A', 'B'] },
      { index: 1, count: 3, share: share == null ? null : 0.1, majority: ['C', 'D'] },
    ],
    other: { count: 0, combinations: 0, maxCount: 0 },
  },
})

test('Muster der Ratsseite: Anteil ab der Mindestzahl, darunter nur Anzahlen', () => {
  const big = report(80, 0.5)
  assert.equal(S.patternSentence(big, big.patterns, 'de', cat.de), 'Am häufigsten bildeten AA und BB die Mehrheit: bei 50\u00a0% der gezählten Abstimmungen, 40 von 80')
  // Unter der Mindestzahl liefert der Export share null: kein Prozent im Satz
  const small = report(20, null)
  const s = S.patternSentence(small, small.patterns, 'de', cat.de)
  assert.equal(s, 'Am häufigsten bildeten AA und BB die Mehrheit: 10 von 20 gezählten Abstimmungen')
  assert.doesNotMatch(s, /%/)
  assert.equal(S.patternSentence(report(0, null), null, 'de', cat.de), null)
  assert.match(S.patternSentence(big, big.patterns, 'fr', cat.fr), /\u202f: dans 50\u202f% des votes comptés, 40 sur 80$/)
})

test('Muster je Rat der Legislatur und Seite der Mehrheit: unter der Mindestzahl ohne Prozent', () => {
  const hubs = [
    { council: 'NR', groups, counted: 20, items: [{ majority: ['A', 'B'], count: 8, share: null }, { majority: ['C', 'D'], count: 8, share: null }] },
    { council: 'SR', groups, counted: 90, items: [{ majority: ['A', 'B', 'C'], count: 45, share: 0.5 }] },
  ]
  const s = S.legPatternSentence(hubs, 'de', cat.de)
  assert.equal(
    s,
    'Häufigste Mehrheit der Legislatur: im Nationalrat AA und BB, gleichauf mit einem weiteren Muster, 8 von 20 gezählten Abstimmungen; im Ständerat alle ausser DD, bei 50\u00a0% der gezählten Abstimmungen, 45 von 90',
  )
  const side = { counted: 20, left: { groups: ['A'], count: 9, share: null }, right: { groups: ['D'], count: 8, share: null }, even: { count: 3, share: null } }
  const names = (codes) => codes.map((c) => groups.find((g) => g.code === c).abbr.de).join(', ')
  const t = S.sidesSentence([{ council: 'NR', since: 'Dezember 2023', side }], names, cat.de)
  assert.equal(t, 'Im Nationalrat standen seit Dezember 2023 bei 9 von 20 gezählten Abstimmungen anteilig mehr Sitze von AA bei der Mehrheit, bei 8 mehr von DD, 3 waren ausgeglichen')
  assert.doesNotMatch(t, /%/)
  const withShare = S.sidesSentence([{ council: 'SR', since: 'Dezember 2023', side: { ...side, left: { ...side.left, share: 0.45 }, right: { ...side.right, share: 0.4 }, even: { count: 3, share: 0.15 } } }], names, cat.de)
  assert.match(withShare, /bei 9 von 20 gezählten Abstimmungen \(45\u00a0%\) anteilig mehr Sitze von AA bei der Mehrheit, bei 8 \(40\u00a0%\) mehr von DD, 3 \(15\u00a0%\) waren/)
})

test('Zitat: Klammer mit Rat, Zeitraum und Datenstand, Quellenzeile mit Pflichtangaben, Abruf, Lizenz und Adresse', () => {
  const source = { name: 'Testquelle Bern', downloadedAt: '2026-12-21T06:03:13+00:00' }
  const ctx = { councils: 'beide Räte', period: 'Wintersession 2026', provisional: false, stand: 'Stand 18. Dezember 2026', source, url: 'https://politmap.ch/de/5216/#finals', host: 'politmap.ch' }
  const c = S.citation('Satz', ctx, cat.de)
  assert.equal(c.quote, 'Satz (beide Räte, Wintersession 2026, Daten vollständig, Stand 18. Dezember 2026).')
  assert.equal(
    c.source,
    'Quelle: politmap.ch, eigene Auswertung (keine amtliche Publikation) von Daten der Testquelle Bern, abgerufen 21.12.2026, 07:03\u00a0Uhr, Lizenz CC BY 4.0. https://politmap.ch/de/5216/#finals',
  )
  assert.equal(S.citationText(c), `${c.quote} ${c.source}`)
  assert.match(S.citation('Satz', { ...ctx, provisional: true }, cat.de).quote, /Daten vorläufig/)
  // Name der Quelle aus dem Export und «keine amtliche Publikation» in allen Sprachen
  for (const l of ['fr', 'it']) {
    const x = S.citation('Phrase', ctx, cat[l])
    assert.match(x.source, /Testquelle Bern/, l)
    assert.match(x.source, l === 'fr' ? /pas une publication officielle/ : /non una pubblicazione ufficiale/, l)
  }
  const fr = S.citation('Phrase', { ...ctx, councils: 'les deux conseils', stand: 'État au 18 décembre 2026' }, cat.fr)
  assert.match(fr.source, /^Source\u202f: /)
  // Nach dem Komma klein
  assert.match(fr.quote, /, données complètes, état au 18 décembre 2026\)\.$/)
  assert.match(S.citation('Frase', { ...ctx, stand: 'Stato al 18 dicembre 2026' }, cat.it).quote, /, dati completi, stato al 18 dicembre 2026\)\.$/)
  assert.equal(cat.fr.shareMenu.quoted('Titre'), '«\u202fTitre\u202f»')
})

test('Titel des Rahmens mit Mittelpunkt', () => {
  for (const l of ['de', 'fr', 'it']) assert.equal(cat[l].shareMenu.frameTitle('Abschnitt?', '52', 'politmap.ch'), 'Abschnitt? · 52 · politmap.ch', l)
})

test('Abstimmung: amtlicher Titel unverändert in Anführungszeichen', () => {
  assert.equal(S.voteSentence('Bundesgesetz über X', '26.999 Schlussabstimmung', 'Angenommen mit 120 zu 70: AA gegen DD', 'lagerübergreifend', cat.de), '«Bundesgesetz über X», 26.999 Schlussabstimmung. Angenommen mit 120 zu 70: AA gegen DD. Einordnung: lagerübergreifend')
})
