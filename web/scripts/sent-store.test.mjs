// Probe für die gesendeten Entwürfe der KI-Texte (src/editor/sentStore.ts): behalten bis zum grünen
// Lauf, zurückholen nur auf gleichem Stand, begrenzen und aufräumen. Aufruf: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { MAX_SENT, SENT_PREFIX, SentStore, kiStore, mergeRuns, parseSent, recall, sentState, surplus } from '../src/editor/sentStore.ts'

const AT = '2026-12-20T10:00:00.000Z'
const T = Date.parse(AT)
const MIN = 60_000
const biz = (text = 'Neu.', base = 'a') => ({ base, actions: [], edits: [{ kind: 'teaser', lang: 'de', sentence: 1, text, facts: [] }] })
const entry = (over = {}) => ({ key: `${SENT_PREFIX}x`, at: AT, run: 7, draft: { 1: biz(), 2: biz() }, ...over })
const run = (id, state, created = AT, label = 'Inhalte') => ({ id, state, created, label, workflow: 'inhalte.yml' })

function fakeStorage(full = false) {
  const m = new Map()
  return {
    m,
    get length() {
      return m.size
    },
    key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => {
      if (full) throw new Error('voll')
      m.set(k, v)
    },
    removeItem: (k) => m.delete(k),
  }
}

test('Stand: nur der eigene Lauf entscheidet, im Zweifel behalten', () => {
  const e = entry()
  assert.equal(sentState(e, null, T + 99 * MIN), 'offen')
  assert.equal(sentState(e, [run(7, 'läuft')], T + 99 * MIN), 'offen')
  assert.equal(sentState(e, [run(7, 'erfolgreich')], T), 'übernommen')
  for (const s of ['fehlgeschlagen', 'abgebrochen', 'übersprungen']) assert.equal(sentState(e, [run(7, s)], T), 'abgelehnt')
  // Grüner Lauf eines anderen Entwurfs oder eines anderen Workflows zählt nie
  assert.equal(sentState(e, [run(8, 'erfolgreich'), run(7, 'erfolgreich', AT, 'KI-Texte')], T + MIN), 'offen')
  assert.equal(sentState(e, [run(8, 'erfolgreich')], T + 31 * MIN, [7]), 'unbekannt')
  // Nicht in der Liste und nicht sicher weg (Abruf gescheitert): offen, nie unbekannt
  assert.equal(sentState(e, [run(8, 'erfolgreich')], T + 31 * MIN), 'offen')
  // Rot bleibt rot, auch wenn der Lauf nicht mehr in der Liste steht; ein Neustart zählt
  assert.equal(sentState({ ...e, red: true }, [], T), 'abgelehnt')
  assert.equal(sentState({ ...e, red: true }, [run(7, 'erfolgreich')], T), 'übernommen')
})

test('Stand ohne Lauf-ID: nie übernommen', () => {
  const e = entry({ run: null })
  assert.equal(sentState(e, [], T + MIN), 'offen')
  assert.equal(sentState(e, [run(8, 'läuft')], T + MIN), 'offen')
  assert.equal(sentState(e, [run(8, 'erfolgreich')], T + MIN), 'unbekannt')
  assert.equal(sentState(e, [run(8, 'fehlgeschlagen')], T + MIN), 'unbekannt')
})

test('Zurückholen: nur gleicher Stand, nichts überschreiben, kein KI-Lauf', () => {
  const data = (h) => ({ businesses: Object.entries(h).map(([id, fileHash]) => ({ id: Number(id), fileHash })) })
  const e = entry({ draft: { 1: biz(), 2: biz(), 3: biz(), 4: biz(), 5: biz(), 6: biz() } })
  const now = data({ 1: 'a', 2: 'b', 3: 'a', 4: 'a', 5: 'a' })
  const mine = { 3: biz('Eigenes.') }
  const r = recall(e, now, mine, (b) => (b.id === 4 ? 'KI-Lauf' : null), data({ 1: 'a', 2: 'b', 3: 'a', 4: 'a', 5: 'neu' }))
  assert.deepEqual(r.taken, ['1'])
  assert.deepEqual(r.draft, { 1: biz(), 3: biz('Eigenes.') })
  assert.deepEqual(Object.fromEntries(r.left.map((x) => [x.id, x.why])), { 2: 'geändert', 3: 'im Entwurf', 4: 'KI-Lauf', 5: 'geändert', 6: 'geändert' })
  // Sätze noch nicht geladen: nicht in den Entwurf
  const lazy = { businesses: [{ id: 1, fileHash: 'a', details: 5215 }] }
  assert.deepEqual(recall(entry(), lazy, {}).taken, [])
})

test('Speicher: übersteht Neuladen und zweiten Tab, je Entwurf ein Schlüssel', () => {
  const s = fakeStorage()
  const at = new Date().toISOString()
  const a = kiStore(() => s)
  const b = kiStore(() => s)
  assert.deepEqual(b.list(), [])
  assert.equal(a.put(entry({ key: `${SENT_PREFIX}a`, at })), true)
  b.put(entry({ key: `${SENT_PREFIX}b`, at }))
  assert.equal(b.list().length, 2)
  a.changed()
  assert.equal(a.list().length, 2)
  assert.equal(a.list(), a.list())
  a.markRed(`${SENT_PREFIX}a`)
  assert.equal(kiStore(() => s).list().find((e) => e.key.endsWith('a')).red, true)
  a.remove(`${SENT_PREFIX}a`)
  assert.deepEqual([...s.m.keys()], [`${SENT_PREFIX}b`])
})

test('Neu gespeichert: nur Zurückgeholtes, das mitging, fällt weg', () => {
  const st = kiStore(() => fakeStorageOnce)
  const fakeStorageOnce = fakeStorage()
  const key = `${SENT_PREFIX}x`
  st.put(entry({ at: new Date().toISOString() }))
  st.resent(['1', '2'])
  assert.deepEqual(Object.keys(st.list()[0].draft), ['1', '2'])
  st.take(key, ['1'])
  assert.ok(st.isTaken(key, '1') && !st.isTaken(key, '2'))
  st.resent(['1'])
  assert.deepEqual(Object.keys(st.list()[0].draft), ['2'])
  st.take(key, ['2'])
  st.resent(['9'])
  assert.equal(st.list().length, 1)
  st.resent(['2'])
  assert.deepEqual(st.list(), [])
})

test('Zurückgeholt, dann rückgängig oder verworfen: neuer Entwurf zum selben Geschäft löscht nichts', () => {
  const s = fakeStorage()
  const st = kiStore(() => s)
  const key = `${SENT_PREFIX}x`
  st.put(entry({ at: new Date().toISOString() }))
  st.take(key, ['1', '2'])
  st.keepTaken(['1', '2'])
  st.keepTaken(['2']) // Geschäft 1 aus dem Entwurf genommen …
  st.keepTaken(['1', '2']) // … und neu bearbeitet
  assert.ok(!st.isTaken(key, '1') && st.isTaken(key, '2'))
  st.resent(['1', '2'])
  assert.deepEqual(Object.keys(st.list()[0].draft), ['1'])
  st.take(key, ['1'])
  st.keepTaken([])
  st.resent(['1'])
  assert.equal(st.list().length, 1)
})

test('Speicher voll: alte Fassung im Browser zählt als aufbewahrt, Neues kommt nach, wenn Platz ist', () => {
  const s = fakeStorage()
  const st = kiStore(() => s)
  const at = new Date().toISOString()
  const old = `${SENT_PREFIX}alt`
  st.put(entry({ key: old, at }))
  const set = s.setItem
  s.setItem = () => {
    throw new Error('voll')
  }
  st.markRed(old)
  assert.equal(st.unsaved(), false)
  assert.equal(st.put(entry({ key: `${SENT_PREFIX}neu`, at })), false)
  assert.equal(st.unsaved(), true)
  assert.ok(s.m.has(old))
  s.setItem = set
  st.remove(old)
  assert.equal(st.unsaved(), false)
  assert.deepEqual([...s.m.keys()], [`${SENT_PREFIX}neu`])
})

test('Über der Grenze: älteste zuerst, rote und unbekannte zuletzt', () => {
  const item = (i, state) => ({ e: entry({ key: String(i), at: new Date(T + i * MIN).toISOString() }), state })
  const states = ['abgelehnt', 'unbekannt', 'offen', 'offen', ...Array(MAX_SENT - 4).fill('abgelehnt')]
  const items = states.map((s, i) => item(i, s))
  const keys = (x) => x.map((e) => e.key)
  assert.deepEqual(surplus(items), [])
  assert.deepEqual(keys(surplus(items, 1)), ['2'])
  assert.deepEqual(keys(surplus(items, 3)), ['2', '3', '0'])
})

test('Abruf gescheitert: bekannter Stand bleibt', () => {
  const first = mergeRuns(null, { runs: [run(7, 'läuft')], asked: [run(6, 'fehlgeschlagen')], absent: [5] })
  const failed = mergeRuns(first, { runs: [], errors: ['weg'] })
  assert.deepEqual(failed.asked.map((r) => [r.id, r.state]), [[7, 'läuft'], [6, 'fehlgeschlagen']])
  assert.deepEqual(failed.absent, [5])
  const next = mergeRuns(failed, { runs: [run(7, 'erfolgreich')], absent: [6] })
  assert.deepEqual([next.asked, next.absent], [[], [6, 5]])
})

test('Zu Altes und Unlesbares fällt weg; fremde Schlüssel bleiben', () => {
  const s = fakeStorage()
  s.setItem('monitor.theme', 'dark')
  s.setItem(`${SENT_PREFIX}kaputt`, '{')
  s.setItem(`${SENT_PREFIX}alt`, JSON.stringify(entry({ at: new Date(Date.now() - 31 * 86_400_000).toISOString() })))
  for (let i = 0; i < 3; i++) s.setItem(`${SENT_PREFIX}${i}`, JSON.stringify(entry({ at: new Date(Date.now() - i * MIN).toISOString() })))
  const list = kiStore(() => s).list()
  assert.equal(list.length, 3)
  assert.equal(list[0].key, `${SENT_PREFIX}0`)
  assert.equal(s.length, 4)
  assert.equal(s.getItem('monitor.theme'), 'dark')
})

test('Ohne Speicher: bis zum Neuladen da, mit Warnung', () => {
  const e = entry({ at: new Date().toISOString() })
  for (const get of [() => fakeStorage(true), () => null, () => { throw new Error('gesperrt') }]) {
    const st = kiStore(get)
    assert.equal(st.put(e), false)
    assert.deepEqual(st.list(), [e])
    assert.ok(st.unsaved())
    st.remove(e.key)
    assert.equal(st.unsaved(), false)
  }
})

test('Unlesbares gilt nicht', () => {
  assert.equal(parseSent('k', null), null)
  assert.equal(parseSent('k', '{}'), null)
  assert.equal(parseSent('k', JSON.stringify({ at: AT, draft: { 1: { base: 'a', actions: [{ kind: 'titel', action: 'reject' }], edits: [] } } })), null)
  assert.deepEqual(parseSent('k', JSON.stringify(entry())), { ...entry(), key: 'k' })
})

test('Zwei Tabs: Erledigtes lebt nicht als rot wieder auf', () => {
  const s = fakeStorage()
  const at = new Date().toISOString()
  const [a, b] = [kiStore(() => s), kiStore(() => s)]
  const key = `${SENT_PREFIX}a`
  a.put(entry({ key, at }))
  assert.equal(a.list().length, 1)
  b.remove(key)
  // a hat das Ereignis «storage» nicht gesehen
  a.markRed(key)
  assert.equal(s.m.size, 0)
  assert.deepEqual(a.list(), [])
  a.put(entry({ key, at }))
  a.markRed(key)
  assert.equal(a.list()[0].red, true)
})

test('Platz frei in der anderen Ansicht: Nachspeichern, ohne Endlosschleife', () => {
  const s = fakeStorage()
  const [a, b] = [kiStore(() => s), new SentStore(() => s, 'monitor.probe.', (x) => !!x)]
  a.subscribe(b.retry)
  b.subscribe(a.retry)
  const at = new Date().toISOString()
  b.put({ ...entry({ at }), key: 'monitor.probe.b' })
  const set = s.setItem
  s.setItem = (k, v) => {
    if (s.m.size) throw new Error('voll')
    set(k, v)
  }
  assert.equal(a.put(entry({ at })), false)
  b.remove('monitor.probe.b')
  assert.equal(a.unsaved(), false)
  assert.deepEqual([...s.m.keys()], [entry().key])
})
