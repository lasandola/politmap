// Probe für src/lib/route.ts: Adressen der Session beider Räte und der Geschäfte (11.12.2026)
// neben den bisherigen Adressen. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { businessPath, carriedSearch, legBusinessesPath, reportVotesPath, sessionBusinessesPath, legislaturePagePath, parseRoute, STORY_STACK, reportPath, sessionPagePath, storiesPath, withLang } from '../src/lib/route.ts'

test('Session beider Räte: vier Ziffern direkt nach der Sprache', () => {
  assert.deepEqual(parseRoute('/de/5216/'), { page: 'session', lang: 'de', sessionId: '5216' })
  assert.deepEqual(parseRoute('/fr/5201'), { page: 'session', lang: 'fr', sessionId: '5201' })
  assert.equal(parseRoute('/de/521/').page, 'notFound')
  assert.equal(parseRoute('/de/52160/').page, 'notFound')
  assert.equal(parseRoute('/de/5216/votes/').page, 'notFound')
})

test('Geschäft: /business/<id>/ nur mit Ziffern ohne führende Null', () => {
  assert.deepEqual(parseRoute('/it/business/20260041/'), { page: 'business', lang: 'it', businessId: '20260041' })
  assert.equal(parseRoute('/de/business/').page, 'notFound')
  assert.equal(parseRoute('/de/business/0123/').page, 'notFound')
  assert.equal(parseRoute('/de/business/26.041/').page, 'notFound')
  assert.equal(parseRoute('/de/business/20260041/x/').page, 'notFound')
})

test('bisherige Adressen bleiben', () => {
  assert.deepEqual(parseRoute('/de/nr/5216/'), { page: 'report', lang: 'de', council: 'nr', scope: '5216' })
  assert.deepEqual(parseRoute('/de/sr/leg52/'), { page: 'report', lang: 'de', council: 'sr', scope: 'leg52' })
  assert.deepEqual(parseRoute('/de/nr/5216/votes/39015/'), { page: 'vote', lang: 'de', council: 'nr', scope: '5216', voteId: '39015' })
  assert.deepEqual(parseRoute('/de/'), { page: 'home', lang: 'de' })
  assert.deepEqual(parseRoute('/'), { page: 'home', lang: null })
  assert.equal(parseRoute('/rm/5216/').page, 'notFound')
})

test('Pfadfunktionen passen zu parseRoute', () => {
  assert.equal(sessionPagePath('de', '5216'), '/de/5216/')
  assert.equal(sessionPagePath('fr', 5216), '/fr/5216/')
  assert.equal(businessPath('it', 20260041), '/it/business/20260041/')
  assert.deepEqual(parseRoute(sessionPagePath('de', 5215)), { page: 'session', lang: 'de', sessionId: '5215' })
  assert.deepEqual(parseRoute(businessPath('fr', '20190464')), { page: 'business', lang: 'fr', businessId: '20190464' })
  assert.equal(reportPath('de', 'sr', '5216'), '/de/sr/5216/')
  assert.equal(withLang('/de/business/20260041/', 'fr'), '/fr/business/20260041/')
  assert.equal(withLang('/de/5216/', 'it'), '/it/5216/')
})

test('Legislatur beider Räte: /de/leg52/, Ratsseite der Legislatur bleibt', () => {
  assert.deepEqual(parseRoute('/de/leg52/'), { page: 'legislatureBoth', lang: 'de', legislature: '52' })
  assert.deepEqual(parseRoute('/it/leg51'), { page: 'legislatureBoth', lang: 'it', legislature: '51' })
  assert.equal(parseRoute('/de/leg52/votes/').page, 'notFound')
  assert.equal(parseRoute('/de/leg5/').page, 'notFound')
  assert.deepEqual(parseRoute('/de/nr/leg52/'), { page: 'report', lang: 'de', council: 'nr', scope: 'leg52' })
  assert.equal(legislaturePagePath('fr', 52), '/fr/leg52/')
  assert.deepEqual(parseRoute(legislaturePagePath('de', '52')), { page: 'legislatureBoth', lang: 'de', legislature: '52' })
  assert.equal(withLang('/de/leg52/', 'fr'), '/fr/leg52/')
})

test('Listenfilter ?q= bleibt nur beim Sprachwechsel auf derselben Seite', () => {
  assert.equal(carriedSearch('/de/nr/leg52/votes/', '?q=armee&theme=dark', '/fr/nr/leg52/votes/'), 'q=armee&theme=dark')
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?q=armee', '/it/nr/5216/votes/'), 'q=armee')
  // gleiche Seite, gleiche Sprache (z. B. Kopf «Abstimmungen»): Filter weg
  assert.equal(carriedSearch('/de/nr/leg52/votes/', '?q=armee', '/de/nr/leg52/votes/'), '')
  // andere Seite: Filter weg, Darstellung bleibt
  assert.equal(carriedSearch('/de/nr/leg52/votes/', '?q=armee&theme=dark', '/fr/nr/leg52/'), 'theme=dark')
  // Reihenfolge der Liste wie der Filter: nur beim Sprachwechsel auf derselben Seite
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?order=old', '/fr/nr/5216/votes/'), 'order=old')
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?order=old', '/de/nr/5216/votes/39324/'), '')
  // Wechsel der Session im Zeitraum-Wähler: Muster und Listenfilter bleiben zurück, Thema und Darstellung wandern mit
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?muster=1&geschaeft=x&q=armee&mehrheit=links&gezaehlt=1&order=old', '/de/nr/5215/votes/'), '')
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?muster=1&thema=8&theme=dark', '/de/nr/leg52/votes/'), 'thema=8&theme=dark')
  // Sprachwechsel auf derselben Seite behält das Muster
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?muster=1', '/fr/nr/5216/votes/'), 'muster=1')
})

test('Folgen der Session-Stories: /de/5216/stories/<Tag, week-n oder sofar>/', () => {
  assert.deepEqual(parseRoute('/de/5216/stories/2026-12-10/'), { page: 'stories', lang: 'de', sessionId: '5216', stack: '2026-12-10' })
  assert.deepEqual(parseRoute(storiesPath('it', 5216, 'sofar')), { page: 'stories', lang: 'it', sessionId: '5216', stack: 'sofar' })
  // Wochen (ab Regeln 0.20.0)
  assert.deepEqual(parseRoute('/fr/5216/stories/week-2/'), { page: 'stories', lang: 'fr', sessionId: '5216', stack: 'week-2' })
  assert.deepEqual(parseRoute(storiesPath('de', 5216, 'week-12')), { page: 'stories', lang: 'de', sessionId: '5216', stack: 'week-12' })
  for (const bad of ['week-0', 'week-', 'week-2a', 'week-123', 'woche-2']) assert.equal(parseRoute(`/de/5216/stories/${bad}/`).page, 'notFound', bad)
  assert.equal(STORY_STACK.test('2026-12-10') && STORY_STACK.test('week-3') && STORY_STACK.test('sofar'), true)
  assert.equal(parseRoute('/de/5216/stories/').page, 'notFound')
  assert.equal(parseRoute('/de/5216/stories/morgen/').page, 'notFound')
  assert.equal(parseRoute('/de/5216/stories/2026-12-10/x/').page, 'notFound')
})

test('Geschäfte der Session beider Räte: /<session>/businesses/, gleiches Pfadwort in allen Sprachen', () => {
  assert.deepEqual(parseRoute('/de/5216/businesses/'), { page: 'businesses', lang: 'de', sessionId: '5216' })
  assert.deepEqual(parseRoute('/fr/5216/businesses'), { page: 'businesses', lang: 'fr', sessionId: '5216' })
  assert.equal(parseRoute('/it/5216/businesses/x/').page, 'notFound')
  assert.equal(parseRoute('/de/nr/5216/businesses/').page, 'notFound')
  assert.equal(sessionBusinessesPath('it', 5216), '/it/5216/businesses/')
  assert.deepEqual(parseRoute(sessionBusinessesPath('fr', '5216')), { page: 'businesses', lang: 'fr', sessionId: '5216' })
})

test('Geschäfte der Legislatur beider Räte: /leg<n>/businesses/', () => {
  assert.deepEqual(parseRoute('/de/leg52/businesses/'), { page: 'legBusinesses', lang: 'de', legislature: '52' })
  assert.equal(parseRoute('/de/leg52/businesses/x/').page, 'notFound')
  assert.equal(legBusinessesPath('fr', 52), '/fr/leg52/businesses/')
  assert.deepEqual(parseRoute(legBusinessesPath('it', '52')), { page: 'legBusinesses', lang: 'it', legislature: '52' })
})

test('Listen mit Filter aus einer Zahl: Pfad und Weitergabe', () => {
  assert.equal(reportVotesPath('de', 'nr-5216', '?mehrheit=g.s'), '/de/nr/5216/votes/?mehrheit=g.s')
  assert.equal(reportVotesPath('fr', 'sr-leg52'), '/fr/sr/leg52/votes/')
  assert.equal(reportVotesPath('de', undefined), null)
  // Der Filter bleibt nur beim Sprachwechsel auf derselben Liste
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?mehrheit=g.s&gezaehlt=1', '/fr/nr/5216/votes/'), 'mehrheit=g.s&gezaehlt=1')
  assert.equal(carriedSearch('/de/nr/5216/votes/', '?geschlossen=v&theme=dark', '/de/nr/5216/'), 'theme=dark')
  assert.equal(carriedSearch('/de/nr/leg52/votes/', '?geschaeft=20260023', '/de/nr/leg52/votes/'), '')
})
