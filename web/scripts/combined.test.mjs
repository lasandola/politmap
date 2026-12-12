// Probe für src/lib/combined.ts: Laden der Schalen (businesses/<k>.json, k = businessId mod shards)
// und Vorbereiten der Session beider Räte (session-<id>.json). Zahlen erfunden. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SHARDS_GUESS, businessShardOf, councilsOf, inOrder, latestDownload, legislatureBothOf, loadBusinessAcross, sessionBothOf, shardOf } from '../src/lib/combined.ts'

const entry = (id) => ({ businessId: id, source: { name: 'Q', report: 'nr-5216' }, business: { id, number: '26.041', title: { de: 'T', fr: 'T', it: 'T' }, type: null, topicFields: [] }, topicFields: [], groups: {}, totals: {}, stations: [] })
const shardFile = (k, shards, ids) => ({ id: `businesses-${k}`, kind: 'businessShard', shard: k, shards, businesses: Object.fromEntries(ids.map((id) => [String(id), entry(id)])) })

// Server mit n Schalen: jede ID liegt in id mod n; zählt die Anfragen
function server(n, ids) {
  const calls = []
  const fetchShard = async (k) => {
    calls.push(k)
    if (k >= n) return null
    return shardFile(k, n, ids.filter((id) => id % n === k))
  }
  return { fetchShard, calls }
}

test('shardOf: ganzzahliger Rest', () => {
  assert.equal(shardOf(20260041, 64), 20260041 % 64)
  assert.equal(shardOf(64, 64), 0)
  assert.equal(SHARDS_GUESS, 64)
})

test('erste Anfrage mit 64 Schalen, eine Datei pro Geschäft', async () => {
  const s = server(64, [20260041, 20190464])
  const known = { shards: null }
  const b = await loadBusinessAcross(20260041, s.fetchShard, known)
  assert.equal(b?.businessId, 20260041)
  assert.deepEqual(s.calls, [20260041 % 64])
  assert.equal(known.shards, 64)
})

test('andere Anzahl im Feld shards: richtige Schale nachladen und merken', async () => {
  const s = server(16, [20260041])
  const known = { shards: null }
  const b = await loadBusinessAcross(20260041, s.fetchShard, known)
  assert.equal(b?.businessId, 20260041)
  assert.deepEqual(s.calls, [20260041 % 64, 20260041 % 16])
  assert.equal(known.shards, 16)
  // Danach direkt mit dem gemerkten Wert
  await loadBusinessAcross(20260041, s.fetchShard, known)
  assert.deepEqual(s.calls.slice(2), [20260041 % 16])
})

test('fehlende Schalen oder fehlendes Geschäft: null statt Fehler', async () => {
  assert.equal(await loadBusinessAcross(5, async () => null), null)
  assert.equal(await loadBusinessAcross(5, server(64, [6]).fetchShard), null)
  // Datei ohne passendes kind (z. B. index.html des Entwicklungsservers als JSON gelesen)
  assert.equal(await loadBusinessAcross(5, async () => ({ kind: 'session' })), null)
})

test('Schale mit falscher Nummer gilt nicht', async () => {
  const wrong = async () => shardFile(3, 64, [5])
  assert.equal(await loadBusinessAcross(5, wrong), null)
  assert.equal(businessShardOf(shardFile(3, 64, []), 4), null)
  assert.equal(businessShardOf({ ...shardFile(3, 64, []), shards: 0 }), null)
  assert.notEqual(businessShardOf(shardFile(3, 64, [])), null)
})

const group = (code) => ({ code, abbr: { de: code, fr: code, it: code }, name: { de: code, fr: code, it: code }, seats: 1 })
const council = (codes, order) => ({ report: 'x', status: 'final', start: '2026-11-30', end: '2026-12-18', totals: { votes: 2, counted: 1, filtered: 1 }, businesses: 1, groups: codes.map(group), displayOrder: order, minVotes: 30, belowMinimum: true, headline: null, patterns: null, topBusiness: null })

test('Session beider Räte: Fraktionen in displayOrder, fehlender Rat fehlt', () => {
  const raw = {
    id: 'session-5216', kind: 'sessionBoth', sessionId: 5216, title: { de: 'W', fr: 'W', it: 'W' }, legislature: 52, sessionType: null,
    start: '2026-11-30', end: '2026-12-18', status: 'provisional', reports: { sr: 'sr-5216' },
    source: { sr: { name: 'Q', downloadedAt: '2026-12-11T15:27:34+00:00', rulesVersion: '0.11.0' } },
    topicFieldsVersion: null, councils: { sr: council(['V', 'S', 'X', 'G'], ['G', 'S', 'GL', 'M-E', 'RL', 'V']) },
    businesses: { total: 1, both: 0 }, topicFields: [], withoutField: 1, finals: [], finalsSummary: { entries: 0, opposed: 0, sr: 0 },
  }
  const s = sessionBothOf(raw)
  assert.deepEqual(s.councils.sr.groups.map((g) => g.code), ['G', 'S', 'V', 'X'])
  assert.deepEqual(councilsOf(s), ['sr'])
  assert.equal(latestDownload(s), '2026-12-11T15:27:34+00:00')
  assert.equal(sessionBothOf({ kind: 'session' }), null)
  assert.equal(sessionBothOf(null), null)
  // Unvollständige Datei: Listen leer statt Absturz
  const bare = sessionBothOf({ kind: 'sessionBoth', sessionId: 5216 })
  assert.deepEqual([bare.finals, bare.topicFields, councilsOf(bare)], [[], [], []])
})

test('inOrder: Codes ausserhalb der Folge in Dateifolge dahinter', () => {
  assert.deepEqual(inOrder([{ code: 'Z' }, { code: 'V' }, { code: 'Y' }, { code: 'G' }], ['G', 'V']).map((x) => x.code), ['G', 'V', 'Z', 'Y'])
})

test('latestDownload vergleicht Zeitpunkte, nicht Text', () => {
  const s = { source: { nr: { downloadedAt: '2026-12-11T16:00:00+01:00' }, sr: { downloadedAt: '2026-12-11T15:30:00+00:00' } } }
  assert.equal(latestDownload(s), '2026-12-11T15:30:00+00:00')
})

test('legislatureBothOf: kind prüfen, Fraktionen in Darstellungsfolge, fehlende Listen leer', () => {
  assert.equal(legislatureBothOf({ kind: 'sessionBoth', legislature: 52 }), null)
  assert.equal(legislatureBothOf({ kind: 'legislatureBoth' }), null)
  assert.equal(legislatureBothOf(null), null)
  const council = { report: 'nr-leg52', displayOrder: ['G', 'S', 'V'], groups: [{ code: 'V' }, { code: 'X' }, { code: 'G' }, { code: 'S' }] }
  const l = legislatureBothOf({
    id: 'legislature-52',
    kind: 'legislatureBoth',
    legislature: 52,
    councils: { nr: council },
    source: { nr: { name: 'Q', downloadedAt: '2026-12-12T06:01:49+00:00', rulesVersion: '0' } },
    sessions: [{ sessionId: 5201, finals: { entries: 2, opposed: 1 }, opposed: [true, false] }, { sessionId: 5203 }],
  })
  assert.deepEqual(l.councils.nr.groups.map((g) => g.code), ['G', 'S', 'V', 'X'])
  assert.deepEqual(councilsOf(l), ['nr'])
  assert.equal(latestDownload(l), '2026-12-12T06:01:49+00:00')
  assert.deepEqual(l.topicFields, [])
  assert.deepEqual(l.finalsSummary, { entries: 0, opposed: 0 })
  assert.deepEqual(l.sessions[1].opposed, [])
  assert.deepEqual(l.sessions[1].finals, { entries: 0, opposed: 0 })
  assert.deepEqual(l.sessions[1].councils, [])
})
