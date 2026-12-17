// Probe für src/lib/aiTexts.ts: «von Menschen geprüft» pro Textart und Sprache, aus review.status
// (ganzes Geschäft) oder review.kinds (Freigabe von Hand im Dashboard KI-Texte); gesperrte Textarten aus
// checks.withheld und checks.withheldByChecks (config/texts.yaml 0.20.0), und die Herkunft «von Menschen
// geschrieben» bzw. «mit KI übersetzt» (review.kinds[K].written und translator, seit config/texts.yaml
// 0.20.2). Daten erfunden.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { aiMark, aiOrigin, aiReview, aiSentences, aiTeaserText, aiTextsOf, firstTeaser, hasModelText, isReviewed, isUnreviewedMark, withheldKinds } from '../src/lib/aiTexts.ts'

const s = (text) => ({ text, facts: [] })
const texts = (review) => ({
  teaser: { de: [s('Ein Satz.')], fr: [s('Une phrase.')], it: [] },
  summary: { de: [s('Zusammenfassung.')], fr: [], it: [] },
  summaryEasy: { de: [], fr: [], it: [] },
  review,
  checks: { status: 'ok', aiCheck: true, warnings: [] },
  generated: { date: '2026-12-10', model: 'x', label: 'Modell X' },
})

test('aiReview: ältere Exporte ohne review.kinds wie bisher, pro Sprache', () => {
  const t = texts({ status: 'reviewed', date: '2026-12-14', languages: ['de'] })
  for (const kind of ['teaser', 'summary', 'summaryEasy']) {
    assert.deepEqual(aiReview(t, kind, 'de'), { reviewed: true, date: '2026-12-14' })
    assert.deepEqual(aiReview(t, kind, 'fr'), { reviewed: false, date: null })
  }
  // leere Liste: in keiner Sprache geprüft
  assert.equal(isReviewed(texts({ status: 'reviewed', date: '2026-12-14', languages: [] }), 'teaser', 'de'), false)
  assert.equal(isReviewed(texts({ status: 'unreviewed', date: null, languages: ['de'] }), 'teaser', 'de'), false)
})

test('aiReview: Freigabe von Hand gilt nur für ihre Textart und ihre Sprachen', () => {
  const t = texts({
    status: 'unreviewed',
    date: null,
    languages: [],
    kinds: { summary: { date: '2026-12-16', languages: ['de', 'it'] } },
  })
  assert.deepEqual(aiReview(t, 'summary', 'de'), { reviewed: true, date: '2026-12-16' })
  assert.deepEqual(aiReview(t, 'summary', 'it'), { reviewed: true, date: '2026-12-16' })
  assert.deepEqual(aiReview(t, 'summary', 'fr'), { reviewed: false, date: null })
  assert.deepEqual(aiReview(t, 'teaser', 'de'), { reviewed: false, date: null })
  assert.deepEqual(aiReview(t, 'summaryEasy', 'de'), { reviewed: false, date: null })
  // leere Sprachliste der Textart: nicht geprüft
  const empty = texts({ status: 'unreviewed', date: null, languages: [], kinds: { teaser: { date: '2026-12-16', languages: [] } } })
  assert.equal(isReviewed(empty, 'teaser', 'de'), false)
})

test('aiReview: Geschäft geprüft oder Textart freigegeben, Datum der Textart zuerst', () => {
  const t = texts({
    status: 'reviewed',
    date: '2026-12-14',
    languages: ['de'],
    kinds: { teaser: { date: '2026-12-16', languages: ['de', 'fr'] } },
  })
  // beides: Datum der Textart
  assert.deepEqual(aiReview(t, 'teaser', 'de'), { reviewed: true, date: '2026-12-16' })
  // nur die Textart
  assert.deepEqual(aiReview(t, 'teaser', 'fr'), { reviewed: true, date: '2026-12-16' })
  // nur das Geschäft: dessen Datum
  assert.deepEqual(aiReview(t, 'summary', 'de'), { reviewed: true, date: '2026-12-14' })
  // keins von beiden
  assert.deepEqual(aiReview(t, 'summary', 'fr'), { reviewed: false, date: null })
  assert.deepEqual(aiReview(t, 'teaser', 'it'), { reviewed: false, date: null })
})

test('firstTeaser: Kennzeichnung nach Teaser-Freigabe in der Sprache des Satzes', () => {
  const t = texts({
    status: 'unreviewed',
    date: null,
    languages: [],
    kinds: { teaser: { date: '2026-12-16', languages: ['de'] }, summary: { date: '2026-12-16', languages: ['fr'] } },
  })
  assert.deepEqual(firstTeaser(t, 'de'), { text: 'Ein Satz.', lang: 'de', reviewed: true, mark: 'reviewed' })
  // fr hat einen eigenen Teaser, freigegeben ist in fr nur die Zusammenfassung
  assert.deepEqual(firstTeaser(t, 'fr'), { text: 'Une phrase.', lang: 'fr', reviewed: false, mark: 'unreviewed' })
  // it ohne Teaser: deutscher Satz, gekennzeichnet nach Deutsch
  assert.deepEqual(firstTeaser(t, 'it'), { text: 'Ein Satz.', lang: 'de', reviewed: true, mark: 'reviewed' })
})

// Wie im Export (docs/texte.md «Für den Export», Beispiel 24.472): Textart in de von Hand, fr und it übersetzt
const translator = { model: 'vendor/model-t', label: 'Modell T', date: '2026-12-17' }
const handTexts = (kind) =>
  texts({ status: 'unreviewed', date: null, languages: [], kinds: { teaser: { date: '2026-12-16', languages: ['de'], written: ['de'], ...kind } } })

test('aiOrigin: de von Menschen geschrieben, ohne Modell, Datum der letzten Änderung des Eintrags', () => {
  const t = handTexts({ translator })
  assert.deepEqual(aiOrigin(t, 'teaser', 'de'), { by: 'hand', date: '2026-12-16' })
  assert.equal(aiMark(t, 'teaser', 'de'), 'written')
  // geschrieben ist auch freigegeben (written ⊆ languages)
  assert.equal(isReviewed(t, 'teaser', 'de'), true)
  // andere Textarten ohne written: Text eines Modells
  assert.deepEqual(aiOrigin(t, 'summary', 'de'), { by: 'model', date: '2026-12-10', model: 'Modell X' })
  assert.equal(aiMark(t, 'summary', 'de'), 'unreviewed')
})

test('aiOrigin: fr mit KI übersetzt, Modell und Datum aus translator', () => {
  const t = handTexts({ translator })
  assert.deepEqual(aiOrigin(t, 'teaser', 'fr'), { by: 'translation', date: '2026-12-17', model: 'Modell T' })
  // die Übersetzung ist nicht von Hand freigegeben: «KI, ungeprüft» wie jeder ungeprüfte KI-Text (K12)
  assert.equal(isReviewed(t, 'teaser', 'fr'), false)
  assert.equal(aiMark(t, 'teaser', 'fr'), 'translatedUnreviewed')
  assert.equal(isUnreviewedMark(aiMark(t, 'teaser', 'fr')), true)
  assert.deepEqual(firstTeaser(t, 'fr'), { text: 'Une phrase.', lang: 'fr', reviewed: false, mark: 'translatedUnreviewed' })
  // ohne label die Kennung
  const bare = handTexts({ translator: { model: 'vendor/model-t', label: '', date: '2026-12-17' } })
  assert.deepEqual(aiOrigin(bare, 'teaser', 'it'), { by: 'translation', date: '2026-12-17', model: 'vendor/model-t' })
  // Übersetzung von Hand freigegeben: bleibt «mit KI übersetzt», gilt als geprüft, nur in der freigegebenen Sprache
  const approved = texts({
    status: 'unreviewed',
    date: null,
    languages: [],
    kinds: { teaser: { date: '2026-12-16', languages: ['de', 'fr'], written: ['de'], translator } },
  })
  assert.equal(isReviewed(approved, 'teaser', 'fr'), true)
  assert.equal(aiMark(approved, 'teaser', 'fr'), 'translatedReviewed')
  assert.equal(isUnreviewedMark(aiMark(approved, 'teaser', 'fr')), false)
  assert.equal(aiMark(approved, 'teaser', 'it'), 'translatedUnreviewed')
  // alte Freigabe des ganzen Geschäfts (review.status) zählt wie bei isReviewed
  const whole = texts({ status: 'reviewed', date: '2026-12-14', languages: ['de', 'it'], kinds: { teaser: { date: '2026-12-16', languages: ['de'], written: ['de'] } } })
  assert.equal(aiMark(whole, 'teaser', 'it'), 'translatedReviewed')
  assert.equal(aiMark(whole, 'teaser', 'fr'), 'translatedUnreviewed')
})

test('aiOrigin: fr übersetzt ohne translator ohne Modell und Datum, nie aus generated', () => {
  const t = handTexts({})
  assert.deepEqual(aiOrigin(t, 'teaser', 'fr'), { by: 'translation', date: null, model: null })
  assert.equal(aiMark(t, 'teaser', 'fr'), 'translatedUnreviewed')
  // translator in anderer Form gilt als fehlend
  const odd = handTexts({ translator: { model: 'vendor/model-t', label: 'Modell T' } })
  assert.deepEqual(aiOrigin(odd, 'teaser', 'fr'), { by: 'translation', date: null, model: null })
  // auch ohne label im Lauf bleibt generated aussen vor
  const noLabel = { ...t, generated: { date: '2026-12-10', model: 'x' } }
  assert.deepEqual(aiOrigin(noLabel, 'teaser', 'fr'), { by: 'translation', date: null, model: null })
})

test('aiOrigin: fr selbst geschrieben, de nicht: fr von Menschen, de und it Modell', () => {
  const t = texts({ status: 'unreviewed', date: null, languages: [], kinds: { teaser: { date: '2026-12-16', languages: ['fr'], written: ['fr'] } } })
  assert.deepEqual(aiOrigin(t, 'teaser', 'fr'), { by: 'hand', date: '2026-12-16' })
  assert.equal(aiOrigin(t, 'teaser', 'de').by, 'model')
  assert.equal(aiOrigin(t, 'teaser', 'it').by, 'model')
})

test('aiOrigin: ältere Exporte ohne written und translator unverändert', () => {
  for (const review of [
    { status: 'reviewed', date: '2026-12-14', languages: ['de'] },
    { status: 'unreviewed', date: null, languages: [], kinds: { teaser: { date: '2026-12-16', languages: ['de', 'fr'] } } },
  ]) {
    const t = texts(review)
    for (const kind of ['teaser', 'summary', 'summaryEasy'])
      for (const lang of ['de', 'fr', 'it']) {
        assert.deepEqual(aiOrigin(t, kind, lang), { by: 'model', date: '2026-12-10', model: 'Modell X' })
        assert.equal(aiMark(t, kind, lang), isReviewed(t, kind, lang) ? 'reviewed' : 'unreviewed')
      }
    assert.equal(hasModelText(t), true)
  }
  // written in anderer Form gilt als fehlend
  const odd = texts({ status: 'unreviewed', date: null, languages: [], kinds: { teaser: { date: '2026-12-16', languages: ['de'], written: 'de' } } })
  assert.equal(aiMark(odd, 'teaser', 'de'), 'reviewed')
})

test('hasModelText: nur Geschäfte mit einem Text eines Modells in de', () => {
  // Teaser von Hand, Zusammenfassung vom Modell
  assert.equal(hasModelText(handTexts({ translator })), true)
  const all = texts({
    status: 'unreviewed',
    date: null,
    languages: [],
    kinds: {
      teaser: { date: '2026-12-16', languages: ['de'], written: ['de'], translator },
      summary: { date: '2026-12-16', languages: ['de'], written: ['de'], translator },
    },
  })
  assert.equal(hasModelText(all), false)
})

// Export mit allen drei Textarten in de; checks nach Bedarf (gesperrte Textarten im Export leer oder,
// zur Probe der Sicherung, mit Sätzen)
const full = (checks) => ({
  teaser: { de: [s('Ein Satz.')], fr: [], it: [] },
  summary: { de: [s('Zusammenfassung.')], fr: [], it: [] },
  summaryEasy: { de: [s('Einfach.')], fr: [], it: [] },
  review: { status: 'unreviewed', date: null, languages: [] },
  checks: { status: 'ok', aiCheck: true, warnings: [], ...checks },
  generated: { date: '2026-12-10', model: 'x' },
})

test('withheldKinds: ältere Exporte ohne die Felder sperren nichts', () => {
  assert.deepEqual([...withheldKinds(full({}))], [])
  for (const kind of ['teaser', 'summary', 'summaryEasy']) assert.ok(aiSentences(full({}), kind, 'de'))
  // andere Form: nichts gesperrt statt Absturz
  assert.deepEqual([...withheldKinds(full({ withheld: 'summary', withheldByChecks: ['summary'] }))], [])
  assert.deepEqual([...withheldKinds(full({ withheldByChecks: null }))], [])
  assert.deepEqual([...withheldKinds({ ...full({}), checks: undefined })], [])
})

test('withheldKinds: checks.withheld und checks.withheldByChecks zusammen', () => {
  const t = full({ status: 'warn', withheld: ['summary', 'summaryEasy'], withheldByChecks: { summary: ['text_quote_not_found'] } })
  assert.deepEqual([...withheldKinds(t)].sort(), ['summary', 'summaryEasy'])
  assert.deepEqual([...withheldKinds(full({ withheldByChecks: { summaryEasy: ['person_name'] } }))], ['summaryEasy'])
})

test('aiSentences: von checks zurückgehaltene Textart erscheint in keiner Sprache, der Rest wie sonst', () => {
  // wie im Export: gesperrte Textart leer
  const t = full({ status: 'warn', withheld: ['summary'], withheldByChecks: { summary: ['text_quote_not_found'] } })
  t.summary = { de: [], fr: [], it: [] }
  for (const lang of ['de', 'fr', 'it']) {
    assert.equal(aiSentences(t, 'summary', lang), null)
    assert.deepEqual(aiSentences(t, 'summaryEasy', lang)?.lang, 'de')
    assert.equal(firstTeaser(t, lang)?.text, 'Ein Satz.')
  }
  // Sicherung: auch mit Sätzen (Export von Hand geändert) nicht gezeigt, auch nicht als Rückfall auf Deutsch
  const withText = full({ withheldByChecks: { summaryEasy: ['person_name'] } })
  for (const lang of ['de', 'fr', 'it']) assert.equal(aiSentences(withText, 'summaryEasy', lang), null)
  assert.ok(aiSentences(withText, 'summary', 'fr'))
  // Teaser darunter (gehört nach textsWithheldByChecks): kein Teaser
  const teaser = full({ withheldByChecks: { teaser: ['person_name'] } })
  assert.equal(firstTeaser(teaser, 'de'), null)
  assert.equal(aiTeaserText({ texts: teaser }, 'de'), '')
})

test('textsWithheldByChecks: Geschäft ohne texts zeigt keinen KI-Text, wie ohne Text', () => {
  const business = { id: 1, textsWithheldByChecks: { teaser: ['person_name'], summary: ['person_name'] } }
  assert.equal(aiTextsOf(business), undefined)
  for (const lang of ['de', 'fr', 'it']) assert.equal(aiTeaserText(business, lang), '')
  assert.equal(firstTeaser(aiTextsOf(business), 'de'), null)
})
