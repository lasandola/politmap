// Probe für die Kennzeichnung der Texte auf der Geschäftsseite und am Teaser (src/viz/AiText.tsx,
// src/layout/RdParts.tsx) in de, fr, it: Text eines Modells wie bisher, Text der Redaktion «von Menschen
// geschrieben» ohne Modell, Übersetzung daraus «mit KI übersetzt» mit Modell und Datum der Übersetzung
// (nur aus translator) und eigenem Prüfstatus, ungeprüft «KI, ungeprüft» (K12) (review.kinds[K].written
// und translator, config/texts.yaml 0.20.2). Daten erfunden. Über Vite, weil die
// Kataloge Inhalte (JSON) laden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createElement as h } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url))
let server
let render

before(async () => {
  server = await createServer({
    root,
    configFile: false,
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    logLevel: 'error',
    optimizeDeps: { noDiscovery: true },
    // React aus node_modules wie im Test (auch wenn node_modules ein Verweis ist), JSX wie im Bau
    resolve: { preserveSymlinks: true },
    oxc: { jsx: { runtime: 'automatic' } },
  })
  const { I18nContext, catalogs } = await server.ssrLoadModule('/src/i18n/index.ts')
  const { AiSummary, AiTeaser } = await server.ssrLoadModule('/src/viz/AiText.tsx')
  // teaser: Satz mit Chip (wichtige Entscheide); card: Karte ohne Pillen (Geschäftsseite nur mit Teaser)
  render = (lang, business, how = 'page') =>
    renderToStaticMarkup(
      h(
        I18nContext.Provider,
        { value: { lang, m: catalogs[lang] } },
        how === 'teaser' ? h(AiTeaser, { business }) : how === 'card' ? h(AiSummary, { business }) : h(AiSummary, { business, page: true, noted: true }),
      ),
    )
})
after(() => server?.close())

const s = (text) => ({ text, facts: [] })
const all = (de, fr, it) => ({ de: [s(de)], fr: [s(fr)], it: [s(it)] })
const business = (kinds) => ({
  texts: {
    teaser: all('Ein Satz.', 'Une phrase.', 'Una frase.'),
    summary: all('Zusammenfassung.', 'Résumé.', 'Riassunto.'),
    summaryEasy: { de: [], fr: [], it: [] },
    review: { status: 'unreviewed', date: null, languages: [], ...(kinds ? { kinds } : {}) },
    checks: { status: 'warn', aiCheck: false, warnings: [] },
    generated: { date: '2026-12-10', model: 'vendor/model-x', label: 'Modell X', family: 'x', configVersion: '0', promptVersion: '0' },
    source: { snapshot: 's', downloadedAt: '2026-12-10', fields: [], url: '' },
  },
})
const translator = { model: 'vendor/model-t', label: 'Modell T', date: '2026-12-17' }
const hand = business({
  teaser: { date: '2026-12-16', languages: ['de'], written: ['de'], translator },
  summary: { date: '2026-12-16', languages: ['de'], written: ['de'], translator },
})
const handNoTranslator = business({
  teaser: { date: '2026-12-16', languages: ['de'], written: ['de'] },
  summary: { date: '2026-12-16', languages: ['de'], written: ['de'] },
})
// Übersetzung fr von Hand freigegeben, it nicht
const handFrApproved = business({
  teaser: { date: '2026-12-17', languages: ['de', 'fr'], written: ['de'], translator },
  summary: { date: '2026-12-17', languages: ['de', 'fr'], written: ['de'], translator },
})
const text = (html) =>
  html
    .replace(/<[^>]+>/g, ' ')
    .replace(/&#x27;/g, "'")
    .replace(/[ \t\n]+/g, ' ') // ohne U+202F, das \s auch trifft
    .trim()

test('de von Menschen geschrieben: kein KI, kein Modell, Datum der letzten Änderung', () => {
  const page = text(render('de', hand))
  assert.match(page, /Von Menschen geschrieben Massgebend ist der amtliche Text\./)
  assert.match(page, /Zuletzt bearbeitet am 16\. Dezember 2026\./)
  assert.doesNotMatch(page, /KI|Modell|Erstellt am|Geschrieben am|noch nicht geprüft/)
  const teaser = text(render('de', hand, 'teaser'))
  assert.match(teaser, /^Von Menschen geschrieben Von Menschen geschrieben: Ein Satz\.$/)
  for (const [lang, edited] of [
    ['fr', /Dernière modification le 16 décembre 2026\./],
    ['it', /Ultima modifica il 16 dicembre 2026\./],
  ]) {
    const own = business({ teaser: { date: '2026-12-16', languages: [lang], written: [lang] }, summary: { date: '2026-12-16', languages: [lang], written: [lang] } })
    assert.match(text(render(lang, own)), edited)
  }
})

test('fr übersetzt, ungeprüft: zuerst die Entstehung, dann «ungeprüft» für die Übersetzung, U+202F', () => {
  const page = text(render('fr', hand))
  assert.match(page, /Rédigé par des personnes, traduction par IA non vérifiée Seul le texte officiel fait foi\./)
  assert.match(page, /Rédigé en allemand par des personnes, traduit par IA le 17 décembre 2026 avec Modell T\. La traduction n’a pas encore été vérifiée par des personnes\./)
  assert.doesNotMatch(page, /Modell X|Résumé par IA|Pas encore vérifié par des personnes/)
  const teaser = render('fr', hand, 'teaser')
  assert.match(text(teaser), /^IA, non vérifié Rédigé par des personnes, traduit par IA, traduction pas encore vérifiée par des personnes\u202f: Une phrase\.$/)
  assert.match(teaser, /title="Rédigé par des personnes, traduit par IA, traduction pas encore vérifiée par des personnes"/)
  // Karte ohne Pillen: zuerst wie der Text entstand, zuletzt der Status der Übersetzung
  const card = text(render('fr', hand, 'card'))
  assert.match(card, /^IA, non vérifié .*Résumé par des personnes à partir des textes des Services du Parlement\. Seul le texte officiel fait foi\. Rédigé en allemand par des personnes, traduit par IA le 17 décembre 2026 avec Modell T\. La traduction n’a pas encore été vérifiée par des personnes\./)
})

test('it übersetzt, ungeprüft: «KI, ungeprüft» am Chip und im Hinweis', () => {
  const page = text(render('it', hand))
  assert.match(page, /Scritto da persone, traduzione IA non verificata Fa stato il testo ufficiale\./)
  assert.match(page, /Scritto in tedesco da persone, tradotto con IA il 17 dicembre 2026 con Modell T\. La traduzione non è ancora stata verificata da persone\./)
  assert.match(text(render('it', hand, 'teaser')), /^IA, non verificato Scritto da persone, tradotto con IA, traduzione non ancora verificata da persone: Una frase\.$/)
})

test('Übersetzung von Hand freigegeben: «geprüft» nur in der freigegebenen Sprache', () => {
  const fr = text(render('fr', handFrApproved))
  assert.match(fr, /Rédigé par des personnes, traduction par IA vérifiée par des personnes Seul le texte officiel fait foi\./)
  assert.match(fr, /traduit par IA le 17 décembre 2026 avec Modell T\. La traduction a été vérifiée par des personnes\./)
  assert.doesNotMatch(fr, /non vérifié|pas encore été vérifiée/)
  assert.match(text(render('fr', handFrApproved, 'teaser')), /^IA Rédigé par des personnes, traduit par IA, traduction vérifiée par des personnes\u202f: Une phrase\.$/)
  const it = text(render('it', handFrApproved))
  assert.match(it, /Scritto da persone, traduzione IA non verificata/)
  assert.match(it, /La traduzione non è ancora stata verificata da persone\./)
  assert.match(text(render('it', handFrApproved, 'teaser')), /^IA, non verificato /)
})

test('fr und it übersetzt ohne translator: «mit KI übersetzt» ohne Modell und Datum', () => {
  const fr = text(render('fr', handNoTranslator))
  assert.match(fr, /Rédigé en allemand par des personnes, traduit par IA\. La traduction n’a pas encore été vérifiée par des personnes\./)
  assert.doesNotMatch(fr, /Modell X|10 décembre/)
  const it = text(render('it', handNoTranslator))
  assert.match(it, /Scritto da persone, traduzione IA non verificata Fa stato il testo ufficiale\./)
  assert.match(it, /Scritto in tedesco da persone, tradotto con IA\. La traduzione non è ancora stata verificata da persone\./)
  assert.doesNotMatch(it, /Modell X|10 dicembre/)
})

test('alter Export ohne written und translator: Kennzeichnung wie bisher', () => {
  const old = business({ teaser: { date: '2026-12-16', languages: ['de'] } })
  for (const [lang, note, made] of [
    ['de', /KI-Zusammenfassung, ungeprüft/, /Erstellt am 10\. Dezember 2026 mit Modell X\./],
    ['fr', /Résumé par IA, non vérifié/, /Rédigé le 10 décembre 2026 avec Modell X\./],
    ['it', /Riassunto IA, non verificato/, /Redatto il 10 dicembre 2026 con Modell X\./],
  ]) {
    const page = text(render(lang, old))
    assert.match(page, note)
    assert.match(page, made)
    assert.doesNotMatch(page, /Menschen geschrieben|Rédigé par des personnes|Scritto da persone/)
  }
  // Teaser von Hand freigegeben: «KI» mit Label «geprüft», wie bisher
  assert.match(text(render('de', old, 'teaser')), /^KI Mit KI zusammengefasst, von Menschen geprüft: Ein Satz\.$/)
})
