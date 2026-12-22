// Tests für den Kopf der vorgerenderten Seiten: node --test scripts/*.test.mjs
// Schwerpunkt Maskierung (Supervision CF1): Titel und Beschreibungen kommen aus Inhaltsdateien,
// die der Texte-Editor ohne Review veröffentlicht.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { FAILED_ATTR } from '../src/lib/startup.ts'
import { NOT_READY, bilanzDescription, clip, contentProblems, esc, headFor, jsonLd, ldJson, newestSession, pageGraph, pageHtml, sentences } from './prerender-head.mjs'

const SITE = 'https://politmap.ch'
const SHELL = `<!doctype html>
<html lang="de">
  <head>
    <meta charset="UTF-8" />
    <title>Politmap · Wer mit wem?</title>
    <meta name="description" content="Allgemein" />
    <meta property="og:site_name" content="Politmap" />
    <meta property="og:title" content="Politmap" />
    <meta property="og:description" content="Allgemein" />
    <meta property="og:locale" content="de_CH" />
    <meta property="og:locale:alternate" content="fr_CH" />
    <meta property="og:locale:alternate" content="it_CH" />
    <script>document.documentElement.dataset.theme = 'light'</script>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/assets/index.js"></script>
  </body>
</html>
`
const BAD = `Titel </title><script>alert("x")</script> & "Zitat" <b>`

const meta = (extra = {}) => ({ lang: 'fr', path: 'method/', kind: 'page', title: 'Méthode · Politmap', description: 'Comment', site: SITE, brand: 'Politmap', ...extra })

test('esc maskiert Zeichen für Inhalt und Attribute', () => {
  assert.equal(esc(`<a href="x">&</a>`), '&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;')
  assert.equal(esc(undefined), '')
})

test('Titel und Beschreibung mit Auszeichnung bleiben Text', () => {
  const head = headFor(meta({ title: BAD, description: BAD }))
  assert.ok(!head.includes('<script>alert'), head)
  assert.ok(!head.includes('</title><script'), head)
  assert.equal((head.match(/<title>/g) ?? []).length, 1)
  assert.ok(head.includes('&lt;/title&gt;&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &quot;Zitat&quot;'))
  // Attribut endet nicht vorzeitig
  assert.match(head, /<meta name="description" content="[^"]*&quot;Zitat&quot;[^"]*" \/>/)
})

test('JSON-LD kann das Skript-Element nicht beenden', () => {
  const s = ldJson({ description: '</script><script>alert(1)</script>' })
  assert.ok(!s.includes('</script'))
  assert.equal(JSON.parse(s).description, '</script><script>alert(1)</script>')
  const head = headFor(meta({ kind: 'home', path: '', description: BAD }))
  assert.equal((head.match(/<\/script>/g) ?? []).length, 1)
  const json = head.match(/<script type="application\/ld\+json">(.*)<\/script>/)[1]
  assert.equal(JSON.parse(json)['@graph'][1].description, BAD)
})

test('Kanonische Adresse, hreflang und x-default', () => {
  const head = headFor(meta())
  assert.ok(head.includes(`<link rel="canonical" href="${SITE}/fr/method/" />`))
  for (const l of ['de', 'fr', 'it']) assert.ok(head.includes(`hreflang="${l}" href="${SITE}/${l}/method/"`))
  assert.ok(head.includes(`hreflang="x-default" href="${SITE}/de/method/"`))
  assert.ok(headFor(meta({ path: '' })).includes(`hreflang="x-default" href="${SITE}/"`))
  assert.ok(head.includes('og:locale" content="fr_CH"'))
  assert.ok(!head.includes('og:locale:alternate" content="fr_CH"'))
})

test('Dataset nennt Lizenz und schliesst amtliche Daten aus (CF3)', () => {
  const [, ds] = jsonLd({ brand: 'Politmap', kind: 'data', lang: 'de', url: `${SITE}/de/data/`, description: 'Woher die Zahlen kommen: Einzelstimmen der Parlamentsdienste, Abdeckung und Downloads.', site: SITE, coverage: '2023-12-04/2026-12-07', downloads: [`${SITE}/data/sessions/index-nr.json`] })
  assert.equal(ds['@type'], 'Dataset')
  assert.equal(ds.license, 'https://creativecommons.org/licenses/by/4.0/')
  assert.match(ds.isBasedOn.conditionsOfAccess, /nicht unter CC BY 4\.0/)
  // Pflicht- und Empfehlungsfelder für Google, auch im Dataset der Quelle
  for (const d of [ds, ds.isBasedOn]) {
    assert.ok(d.description?.length >= 50, d.name)
    assert.ok(d.creator && d.license, d.name)
  }
  assert.notEqual(ds.isBasedOn.license, ds.license)
  assert.equal(ds.isBasedOn.creator.name, 'Parlamentsdienste der Bundesversammlung')
  assert.equal(ds.temporalCoverage, '2023-12-04/2026-12-07')
  assert.equal(ds.distribution[0].contentUrl, `${SITE}/data/sessions/index-nr.json`)
  assert.equal(jsonLd({ kind: 'page', site: SITE }), null)
})

test('JSON-LD der Seite (Session als Dataset) kommt ins Vorrendern, mit Adressen der Website', () => {
  const origin = 'http://127.0.0.1:5555'
  const text = JSON.stringify({ '@context': 'https://schema.org', '@graph': [{ '@type': 'Dataset', name: 'Wintersession', url: `${origin}/de/5216/` }] })
  const graph = pageGraph(text, origin, 'https://politmap.ch')
  assert.deepEqual(graph, [{ '@type': 'Dataset', name: 'Wintersession', url: 'https://politmap.ch/de/5216/' }])
  assert.equal(pageGraph('kein json', origin, 'https://politmap.ch'), null)
  assert.equal(pageGraph('', origin, 'https://politmap.ch'), null)
  const head = headFor({ lang: 'de', path: '5216/', kind: 'sessionBoth', title: 'T', description: 'D', site: 'https://politmap.ch', brand: 'Politmap', pageLd: graph })
  assert.match(head, /application\/ld\+json/)
  assert.match(head, /"@type":"Dataset"/)
  // Startseite behält ihr eigenes JSON-LD
  const home = headFor({ lang: 'de', path: '', kind: 'home', title: 'T', description: 'D', site: 'https://politmap.ch', brand: 'Politmap', pageLd: graph })
  assert.doesNotMatch(home, /"@type":"Dataset"/)
})

test('pageHtml ersetzt den Kopf und füllt #root', () => {
  const html = pageHtml(SHELL, meta({ htmlLang: 'fr' }), '<main><p>Contenu $& $1</p></main>')
  assert.match(html, /<html lang="fr"/)
  assert.equal((html.match(/<title>/g) ?? []).length, 1)
  assert.equal((html.match(/<meta name="description"/g) ?? []).length, 1)
  assert.equal((html.match(/og:locale" /g) ?? []).length, 1)
  assert.ok(html.includes('og:site_name'))
  assert.ok(html.includes("<script>document.documentElement.dataset.theme = 'light'</script>"))
  // Ersatzmuster wie $& im Inhalt bleiben wörtlich
  assert.ok(html.includes('<div id="root" data-prerendered><main><p>Contenu $& $1</p></main></div>'))
  // Marke aus og:site_name der Hülle (Umbenennung nur in index.html)
  const renamed = pageHtml(SHELL.replace('og:site_name" content="Politmap" />', 'og:site_name" content="Neuname" />'), meta({ kind: 'home', path: '' }), '')
  assert.ok(renamed.includes('"name":"Neuname"') && !renamed.includes('"name":"Politmap"'))
  // Ohne og:site_name kein stiller Rückfall auf einen festen Namen (CN2)
  assert.throws(() => pageHtml(SHELL.replace(/\s*<meta property="og:site_name"[^>]*>/, ''), meta(), ''), /og:site_name/)
  assert.throws(() => jsonLd({ kind: 'home', site: SITE }), /Markenname/)
  assert.throws(() => pageHtml(SHELL.replace('<div id="root"></div>', ''), meta(), ''), /fehlt/)
})

test('Seite im Fehlerzustand geht nie als vorgerendert durch', () => {
  const ok = { inner: '<main></main>', busy: false, stateText: '', kpis: '', badge: 'Daten vorläufig', asOf: 'Stand 15. Dezember' }
  assert.deepEqual(contentProblems({ kind: 'data' }, ok), [])
  assert.deepEqual(contentProblems({ kind: 'data' }, { ...ok, busy: true, stateText: 'Fehler' }), ['kein fertiger Inhalt («Fehler»)'])
  assert.equal(contentProblems({ kind: 'data' }, { ...ok, inner: '' }).length, 1)
  assert.equal(contentProblems({ kind: 'home' }, ok).length, 1)
  assert.equal(contentProblems({ kind: 'data', provisional: true }, { ...ok, asOf: '' }).length, 1)
  // Das Merkmal der App steht im Suchmuster, und beide Fehlerzustände tragen es
  assert.ok(NOT_READY.split(', ').includes(`[${FAILED_ATTR}]`))
  for (const f of ['States', 'Embed']) assert.match(readFileSync(new URL(`../src/layout/${f}.tsx`, import.meta.url), 'utf-8'), /<main [^>]*\[FAILED_ATTR\]/)
})

test('clip kürzt an Wortgrenzen auf höchstens n Zeichen', () => {
  assert.equal(clip('kurz', 10), 'kurz')
  const long = 'Wort '.repeat(50)
  const c = clip(long, 60)
  assert.ok(c.length <= 60, c)
  assert.ok(c.endsWith('…'))
  assert.ok(!c.includes('Wo…'))
})

test('sentences nimmt nur ganze Sätze (CJ1)', () => {
  const lead = 'Am häufigsten bildeten Grüne, SP und FDP die Mehrheit: 1082 von 3971 Mal. Fast gleich oft bildeten SVP, FDP und Mitte die Mehrheit: 1050 Mal.'
  assert.equal(sentences(lead, 100), 'Am häufigsten bildeten Grüne, SP und FDP die Mehrheit: 1082 von 3971 Mal.')
  assert.equal(sentences(lead, 500), lead)
  // Datum mit Punkt ist kein Satzende
  assert.equal(sentences('Stand am 7. Dezember 2026 mit 141 Abstimmungen. Zweiter Satz folgt hier.', 50), 'Stand am 7. Dezember 2026 mit 141 Abstimmungen.')
  // Erster Satz zu lang: gekürzt wie clip
  const c = sentences('Wort '.repeat(40), 60)
  assert.ok(c.length <= 60 && c.endsWith('…'))
})

test('Beschreibung mit Stand aus der Kapsel: bei Platzmangel zuerst ohne Uhrzeit, in allen Sprachen', () => {
  const long = `${'Satz mit einigen Wörtern. '.repeat(4)}Schluss.`
  const de = { provisional: true, badge: 'Vorläufig', asOf: 'Stand 15. Dezember, 13:15 Uhr' }
  assert.equal(bilanzDescription('Kernsatz.', de), 'Kernsatz. (Vorläufig, Stand 15. Dezember, 13:15 Uhr)')
  assert.ok(bilanzDescription(long + ' Noch mehr Text hier.', de).endsWith('(Vorläufig, Stand 15. Dezember)'))
  const it = { provisional: true, badge: 'Provvisorio', asOf: 'Stato al 15 dicembre, ore 13:15' }
  assert.ok(bilanzDescription(long + ' Ancora altro testo qui.', it).endsWith('(Provvisorio, Stato al 15 dicembre)'))
})

test('Bilanz-Beschreibung nennt «vorläufig» und Abrufzeit (CF2), nur ganze Sätze (CJ1)', () => {
  const status = { provisional: true, badge: 'Vorläufig', asOf: 'Daten abgerufen am 7. Dezember 2026' }
  assert.equal(bilanzDescription('Kernsatz.', status), 'Kernsatz. (Vorläufig, Daten abgerufen am 7. Dezember 2026)')
  assert.equal(bilanzDescription('Kernsatz.', { provisional: false, badge: 'x' }), 'Kernsatz.')
  // Schlagzeile mit Gleichstand, zusammen zu lang: bleibt ganz, nur der Stand wird kürzer (CJ3)
  const tie = `Die Mehrheit bildeten Grüne, SP, GLP, Mitte-EVP und FDP: 1082 von 3971 Mal. ${'Fast gleich oft bildeten andere Fraktionen die Mehrheit. '.repeat(2).trim()}`
  assert.equal(bilanzDescription(tie, status), `${tie} (Vorläufig, 7. Dezember 2026)`)
  // Text ausserhalb der Schlagzeile: nur ganze Sätze (CJ1)
  const d = bilanzDescription(tie, status, { headline: false })
  assert.equal(d, 'Die Mehrheit bildeten Grüne, SP, GLP, Mitte-EVP und FDP: 1082 von 3971 Mal. (Vorläufig, 7. Dezember 2026)')
  // Satz endet mit einer Zahl: trotzdem Satzende
  const fr5216 = 'La majorité la plus fréquente a été formée par Verts, PS, PVL, Centre-PEV et PLR : 38 fois sur 141. Presque aussi souvent par Centre-PEV, PLR et UDC, 36 fois.'
  assert.ok(bilanzDescription(fr5216, status, { headline: false }).startsWith('La majorité la plus fréquente a été formée par Verts, PS, PVL, Centre-PEV et PLR : 38 fois sur 141. (Vorläufig, 7. Dezember 2026)'))
  assert.equal(bilanzDescription(fr5216, status), `${fr5216} (Vorläufig, 7. Dezember 2026)`)
  // Kernsatz passt nur ohne Uhrzeit: die Uhrzeit fällt weg, der Kernsatz bleibt ganz
  const timed = { ...status, asOf: 'Données téléchargées le 7 décembre 2026 à 18:18' }
  const fr = 'La majorité la plus fréquente a été formée par Verts, PS, PVL, Centre-PEV et PLR : 1082 fois sur 3971.'
  assert.equal(bilanzDescription(fr, timed), `${fr} (Vorläufig, Données téléchargées le 7 décembre 2026)`)
  // Zwei gleich häufige Muster gehören zusammen: lieber nur das Datum als einen Satz weniger
  const pair = 'Deux schémas aussi fréquents l’un que l’autre, 9 fois sur 26 chacun : Centre-PEV, PLR et UDC. De même Verts, PS et Centre-PEV.'
  assert.equal(bilanzDescription(pair, timed), `${pair} (Vorläufig, 7 décembre 2026)`)
  // Passt der erste Satz gar nicht: ganz, auch über 160 Zeichen, nie abgeschnitten
  const long = `${'Satz mit vielen Wörtern '.repeat(10)}endet hier: 12 von 34 Mal.`
  const l = bilanzDescription(long, status)
  assert.ok(l.startsWith(long) && !l.includes('…'), l)
  assert.ok(l.endsWith('(Vorläufig, 7. Dezember 2026)'), l)
  // Kurzform im Kopf (12.12.2026): zuerst ohne Uhrzeit, dann nur das Datum
  const short = { ...status, asOf: 'abgerufen 12.12.2026, 07:01' }
  assert.equal(bilanzDescription('Kernsatz.', short), 'Kernsatz. (Vorläufig, abgerufen 12.12.2026, 07:01)')
  const mid = `${'Wort '.repeat(24)}Ende.`
  assert.equal(bilanzDescription(mid, short), `${mid} (Vorläufig, abgerufen 12.12.2026)`)
  assert.ok(bilanzDescription(long, short).endsWith('(Vorläufig, 12.12.2026)'))
  // Abgeschlossen: ohne Status, ganze Sätze
  assert.equal(bilanzDescription('Erster Satz mit 5 von 9 Mal. Zweiter.', null), 'Erster Satz mit 5 von 9 Mal. Zweiter.')
  assert.equal(bilanzDescription(`${tie} ${tie}`, null), `${tie} ${tie}`)
  assert.equal(bilanzDescription(`${tie} ${tie}`, null, { headline: false }), 'Die Mehrheit bildeten Grüne, SP, GLP, Mitte-EVP und FDP: 1082 von 3971 Mal. Fast gleich oft bildeten andere Fraktionen die Mehrheit.')
})

test('newestSession: neuste Session über beide Räte, vorläufig solange ein Rat nicht abgeschlossen hat', () => {
  const idx = (c, sessions) => ({ council: c, legislatures: [{ number: 52, sessions }] })
  const nr = idx('nr', [
    { id: 'nr-5215', start: '2026-09-07', status: 'final' },
    { id: 'nr-5216', start: '2026-11-30', status: 'final' },
  ])
  const sr = idx('sr', [{ id: 'sr-5216', start: '2026-11-30', status: 'provisional' }])
  assert.deepEqual(newestSession([nr, sr]), { scope: '5216', provisional: true })
  assert.deepEqual(newestSession([nr]), { scope: '5216', provisional: false })
  assert.equal(newestSession([]), null)
})
