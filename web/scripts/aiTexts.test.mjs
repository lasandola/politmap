// Probe für src/lib/aiTexts.ts: «von Menschen geprüft» pro Textart und Sprache, aus review.status
// (ganzes Geschäft) oder review.kinds (Freigabe von Hand im Dashboard KI-Texte); gesperrte Textarten aus
// checks.withheld und checks.withheldByChecks (config/texts.yaml 0.20.0). Daten erfunden.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { aiReview, aiSentences, aiTeaserText, aiTextsOf, firstTeaser, isReviewed, withheldKinds } from '../src/lib/aiTexts.ts'

const s = (text) => ({ text, facts: [] })
const texts = (review) => ({
  teaser: { de: [s('Ein Satz.')], fr: [s('Une phrase.')], it: [] },
  summary: { de: [s('Zusammenfassung.')], fr: [], it: [] },
  summaryEasy: { de: [], fr: [], it: [] },
  review,
  checks: { status: 'ok', aiCheck: true, warnings: [] },
  generated: { date: '2026-12-10', model: 'x' },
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
  assert.deepEqual(firstTeaser(t, 'de'), { text: 'Ein Satz.', lang: 'de', reviewed: true })
  // fr hat einen eigenen Teaser, freigegeben ist in fr nur die Zusammenfassung
  assert.deepEqual(firstTeaser(t, 'fr'), { text: 'Une phrase.', lang: 'fr', reviewed: false })
  // it ohne Teaser: deutscher Satz, gekennzeichnet nach Deutsch
  assert.deepEqual(firstTeaser(t, 'it'), { text: 'Ein Satz.', lang: 'de', reviewed: true })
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
