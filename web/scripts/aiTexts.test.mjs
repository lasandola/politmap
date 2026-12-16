// Probe für src/lib/aiTexts.ts: «von Menschen geprüft» pro Textart und Sprache, aus review.status
// (ganzes Geschäft) oder review.kinds (Freigabe von Hand im Dashboard KI-Texte). Daten erfunden.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { aiReview, firstTeaser, isReviewed } from '../src/lib/aiTexts.ts'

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
