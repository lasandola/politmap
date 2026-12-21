// Probe für Teilen und Einbetten (M2.2, src/lib/embed.ts): Erkennung des Ankers aus ?embed= (neue und
// frühere Anker, unbekannte Werte, das Merkmal «1»), Code zum Einbetten und keine Besuchszählung in
// Einbettungen (src/lib/analytics.ts). Dazu die Anker der Session-Seite im Quelltext. Aufruf: npm test.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { afterEach, test } from 'node:test'
import { EMBED_SECTIONS, embedAnchor, embedCode, embedFlag, embedHeight, embedSrc, embedSupported, sectionUrl, shortUrl } from '../src/lib/embed.ts'
import { allowed } from '../src/lib/analytics.ts'

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf-8')

test('Anker aus ?embed=: neue Anker, frühere ids der Titel, unbekannt, leer und «1»', () => {
  assert.equal(embedAnchor('?embed=finals'), 'finals')
  assert.equal(embedAnchor('?embed=stats&theme=dark'), 'stats')
  assert.equal(embedAnchor('?theme=light&embed=wer-mit-wem'), 'wer-mit-wem')
  // Frühere Anker in geteilten Links gelten wie die neuen
  assert.equal(embedAnchor('?embed=sx-finals-h'), 'finals')
  assert.equal(embedAnchor('?embed=sx-stats-h'), 'stats')
  // Unbekannt: unverändert zurück, die Seite zeigt den Hinweis
  assert.equal(embedAnchor('?embed=gibtsnicht'), 'gibtsnicht')
  assert.equal(embedSupported('session', 'gibtsnicht'), false)
  // Nur Merkmal oder ohne Wert: keine Einbettung eines Abschnitts
  assert.equal(embedAnchor('?embed=1'), null)
  assert.equal(embedAnchor('?embed='), null)
  assert.equal(embedAnchor('?embed'), null)
  assert.equal(embedAnchor(''), null)
  assert.equal(embedAnchor('?theme=dark'), null)
})

test('noindex für jede Adresse mit ?embed= und Wert, auch «1»', () => {
  assert.equal(embedFlag('?embed=finals'), true)
  assert.equal(embedFlag('?embed=1'), true)
  assert.equal(embedFlag('?embed='), false)
  assert.equal(embedFlag('?theme=dark'), false)
})

test('Abschnitte je Seite (Stufe 1)', () => {
  assert.deepEqual(EMBED_SECTIONS, { home: ['seiten'], session: ['stats', 'finals'], report: ['patterns'], legislatureBoth: ['patterns'], vote: ['wer-mit-wem'] })
  assert.equal(embedSupported('session', 'finals'), true)
  assert.equal(embedSupported('report', 'finals'), false)
  assert.equal(embedSupported('business', 'patterns'), false)
  for (const [page, anchors] of Object.entries(EMBED_SECTIONS)) for (const a of anchors) assert.ok(embedHeight(page, a) > 0, `${page}:${a}`)
})

test('Adressen und Code zum Einbetten', () => {
  const o = 'https://politmap.ch'
  assert.equal(sectionUrl(o, '/de/5216/', 'finals'), 'https://politmap.ch/de/5216/#finals')
  assert.equal(shortUrl('https://politmap.ch/de/5216/#finals'), 'politmap.ch/de/5216/#finals')
  assert.equal(embedSrc(o, '/de/5216/', 'finals', 'light'), 'https://politmap.ch/de/5216/?embed=finals&theme=light')
  assert.equal(embedSrc(o, '/de/5216/', 'finals', 'auto'), 'https://politmap.ch/de/5216/?embed=finals&theme=auto')
  const plain = embedCode({ src: embedSrc(o, '/de/5216/', 'finals', 'dark'), title: 'Was das Parlament beschlossen hat, Wintersession 2026 (politmap.ch)', height: 2700, auto: false, origin: o })
  assert.equal(
    plain,
    '<iframe src="https://politmap.ch/de/5216/?embed=finals&theme=dark"\n  title="Was das Parlament beschlossen hat, Wintersession 2026 (politmap.ch)"\n  style="width:100%;border:0" height="2700" loading="lazy"></iframe>',
  )
  const auto = embedCode({ src: embedSrc(o, '/de/5216/', 'finals', 'light'), title: 't "x"', height: 10, auto: true, origin: o })
  assert.match(auto, /title="t &quot;x&quot;"/)
  // Fünf Zeilen Skript, nur Meldungen dieser Website und nur des eigenen Rahmens
  const script = auto.split('<script>\n')[1].split('\n</script>')[0]
  assert.equal(script.split('\n').length, 5)
  assert.match(script, /e\.origin !== 'https:\/\/politmap\.ch'/)
  assert.match(script, /e\.data\?\.type !== 'politmap:height'/)
  assert.match(script, /f\.contentWindow === e\.source/)
})

const saved = { location: globalThis.location, window: globalThis.window }
afterEach(() => {
  globalThis.location = saved.location
  globalThis.window = saved.window
})

function visit(search, framed = false) {
  globalThis.location = { search }
  const win = { self: {}, top: {} }
  if (!framed) win.top = win.self
  globalThis.window = win
}

test('keine Besuchszählung in Einbettungen (?embed=, ?theme=, Rahmen)', () => {
  visit('')
  assert.equal(allowed(), true)
  visit('?embed=finals')
  assert.equal(allowed(), false)
  visit('?embed=1')
  assert.equal(allowed(), false)
  visit('?theme=dark')
  assert.equal(allowed(), false)
  visit('', true)
  assert.equal(allowed(), false)
})

test('Session-Seite: Anker stats und finals auf den Abschnitten, frühere ids an den Titeln, Links auf die neuen', () => {
  const page = src('pages/SessionPage.tsx')
  assert.match(page, /id="stats" aria-labelledby="sx-stats-h"/)
  assert.match(page, /id="finals" aria-labelledby="sx-finals-h"/)
  assert.match(page, /<h2 id="sx-stats-h">/)
  assert.match(page, /<h2 id="sx-finals-h">/)
  assert.doesNotMatch(page, /href="#sx-finals-h"/)
  assert.doesNotMatch(src('pages/HomePage.tsx'), /#sx-finals-h/)
})
