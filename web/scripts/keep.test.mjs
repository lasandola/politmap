// Probe für «Verlauf merken» (src/lib/keepStore.ts): Schlüssel in history.state, Scrollhöhe und
// Aufklapp-Zustände pro Eintrag, Link des Absprungs, Werte anderer Filter, Obergrenze, Spiegel im
// Tab-Speicher und dessen Fehler. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { KEEP_STORAGE, KeepStore, filterId, keyOf, newKey, parseKept, withKey } from '../src/lib/keepStore.ts'

function memoryStorage() {
  const data = new Map()
  return {
    data,
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => void data.set(k, String(v)),
  }
}

test('Schlüssel: neu, gelesen und in bestehenden state eingefügt', () => {
  const a = newKey()
  const b = newKey()
  assert.ok(a.length >= 6)
  assert.notEqual(a, b)
  assert.equal(keyOf(null), null)
  assert.equal(keyOf(undefined), null)
  assert.equal(keyOf('x'), null)
  assert.equal(keyOf({ keep: '' }), null)
  assert.equal(keyOf({ keep: 3 }), null)
  assert.equal(keyOf({ keep: 'k1' }), 'k1')
  // Übrige Felder (Hinweis «Neu hier?») bleiben
  assert.deepEqual(withKey({ introFrom: '/de/5216/' }, 'k2'), { introFrom: '/de/5216/', keep: 'k2' })
  assert.deepEqual(withKey(null, 'k3'), { keep: 'k3' })
  assert.deepEqual(withKey([1], 'k4'), { keep: 'k4' })
  assert.deepEqual(withKey({ keep: 'alt' }, 'neu'), { keep: 'neu' })
})

test('Scrollhöhe und Zustände pro Eintrag, getrennt', () => {
  const s = new KeepStore(() => null)
  s.setScroll('a', 1234.6)
  s.setValue('a', 'rd:x', true)
  s.setValue('b', 'rd:x', false)
  assert.equal(s.scroll('a'), 1235)
  assert.equal(s.scroll('b'), undefined)
  assert.equal(s.value('a', 'rd:x'), true)
  assert.equal(s.value('b', 'rd:x'), false)
  assert.equal(s.value('c', 'rd:x'), undefined)
  // Negativ oder ungültig: nie unter null, ungültiges bleibt weg
  s.setScroll('a', -5)
  assert.equal(s.scroll('a'), 0)
  s.setScroll('a', Number.NaN)
  assert.equal(s.scroll('a'), 0)
  // Höhe ändern lässt die Zustände stehen
  s.setScroll('a', 300)
  assert.equal(s.value('a', 'rd:x'), true)
  // Leerer Schlüssel schreibt nichts
  s.setValue('', 'rd:x', true)
  assert.equal(s.get(''), undefined)
})

test('gleicher Wert behält das Objekt (stabil für useSyncExternalStore)', () => {
  const s = new KeepStore(() => null)
  const open = { 2: true }
  s.setValue('a', 'sec', open)
  s.setScroll('a', 50)
  assert.equal(s.value('a', 'sec'), open)
})

test('Anker-Eintrag übernimmt Zustände, nicht die Höhe; eigene Werte gehen vor', () => {
  const s = new KeepStore(() => null)
  s.setScroll('a', 900)
  s.setValue('a', 'reveal', ['axis'])
  s.setValue('a', 'more', true)
  s.setValue('b', 'more', false)
  s.copyValues('a', 'b')
  assert.deepEqual(s.value('b', 'reveal'), ['axis'])
  assert.equal(s.value('b', 'more'), false)
  assert.equal(s.scroll('b'), undefined)
  s.copyValues(null, 'c')
  s.copyValues('fehlt', 'c')
  assert.equal(s.get('c'), undefined)
})

test('Obergrenze: die zuletzt benutzten bleiben', () => {
  const s = new KeepStore(() => null, 3)
  for (const k of ['a', 'b', 'c']) s.setScroll(k, 10)
  s.setScroll('a', 20) // a zuletzt benutzt
  s.setScroll('d', 10)
  assert.equal(s.get('b'), undefined)
  assert.equal(s.scroll('a'), 20)
  assert.equal(s.scroll('c'), 10)
  assert.equal(s.scroll('d'), 10)
})

test('Spiegel im Tab-Speicher: geschrieben, beim nächsten Laden gelesen', () => {
  const st = memoryStorage()
  const s = new KeepStore(() => st)
  s.setScroll('a', 1500)
  s.setValue('a', 'session:topics', { verkehr: true })
  s.flush()
  assert.ok(st.data.has(KEEP_STORAGE))
  const again = new KeepStore(() => st)
  assert.equal(again.scroll('a'), 1500)
  assert.deepEqual(again.value('a', 'session:topics'), { verkehr: true })
})

test('Tab-Speicher gesperrt oder voll: weiter im Speicher der Seite, kein Fehler', () => {
  const throwing = {
    getItem: () => {
      throw new Error('SecurityError')
    },
    setItem: () => {
      throw new Error('QuotaExceededError')
    },
  }
  const s = new KeepStore(() => throwing)
  s.setScroll('a', 42)
  assert.doesNotThrow(() => s.flush())
  assert.equal(s.scroll('a'), 42)
  const none = new KeepStore(() => {
    throw new Error('kein sessionStorage')
  })
  none.setValue('a', 'x', true)
  assert.doesNotThrow(() => none.flush())
  assert.equal(none.value('a', 'x'), true)
})

test('gespeicherter Eintrag robust gelesen', () => {
  assert.equal(parseKept(null).size, 0)
  assert.equal(parseKept('').size, 0)
  assert.equal(parseKept('{kaputt').size, 0)
  assert.equal(parseKept('{"a":1}').size, 0)
  const m = parseKept(
    JSON.stringify([
      ['a', { y: 100, v: { x: true } }],
      ['b', { y: -1 }],
      ['c', { y: 'hoch' }],
      [5, { y: 1 }],
      ['d', { v: [1] }],
      'e',
      ['f', { y: 0 }],
    ]),
  )
  assert.deepEqual([...m.keys()], ['a', 'f'])
  assert.deepEqual(m.get('a'), { y: 100, v: { x: true } })
  // Zu viele: die ältesten fallen weg
  const many = JSON.stringify(Array.from({ length: 8 }, (_, i) => [`k${i}`, { y: i }]))
  assert.deepEqual([...parseKept(many, 3).keys()], ['k5', 'k6', 'k7'])
})

test('Filter in der id: Prüfwert statt Suchbegriff, gleich bleibt gleich', () => {
  assert.equal(filterId(''), '')
  assert.equal(filterId('Armee'), filterId('Armee'))
  assert.notEqual(filterId('Armee'), filterId('armee'))
  assert.ok(!filterId('Armee').includes('Armee'))
  assert.match(filterId('Armee|wirtschaft|nr'), /^[0-9a-z]+$/)
})

test('Schlüssel ohne Zeitanteil: zufällig, auch ohne crypto', () => {
  const keys = new Set(Array.from({ length: 200 }, () => newKey()))
  assert.equal(keys.size, 200)
  const now = Date.now().toString(36)
  for (const k of keys) assert.ok(!k.startsWith(now.slice(0, 5)), k)
  const saved = Object.getOwnPropertyDescriptor(globalThis, 'crypto')
  try {
    Object.defineProperty(globalThis, 'crypto', { value: undefined, configurable: true })
    const a = newKey()
    assert.match(a, /^[0-9a-z]{4,}$/)
    assert.notEqual(a, newKey())
    assert.ok(!a.startsWith(now.slice(0, 5)))
  } finally {
    Object.defineProperty(globalThis, 'crypto', saved)
  }
})

test('Link des Absprungs: Prüfwert und Tastatur merken, löschen, robust lesen', () => {
  const st = memoryStorage()
  const s = new KeepStore(() => st)
  const f = filterId('/de/5216/?q=Armee')
  s.setScroll('a', 800)
  s.setFocus('a', f, false)
  assert.equal(s.get('a').f, f)
  assert.equal(s.get('a').k, undefined)
  s.setFocus('a', f, true)
  assert.equal(s.get('a').k, true)
  s.flush()
  // Im Tab-Speicher nur der Prüfwert, nicht die Adresse
  assert.ok(!st.data.get(KEEP_STORAGE).includes('Armee'))
  assert.deepEqual(new KeepStore(() => st).get('a'), { y: 800, f, k: true })
  s.setFocus('a', null)
  assert.deepEqual(s.get('a'), { y: 800 })
  s.setFocus('', f)
  assert.equal(s.get(''), undefined)
  // Nur ein Prüfwert gilt als Link, k nur mit Link
  const m = parseKept(JSON.stringify([['x', { f: '/de/5216/' }], ['y', { f: 'abc12', k: true }], ['z', { y: 3, k: true }]]))
  assert.deepEqual([...m.keys()], ['y', 'z'])
  assert.deepEqual(m.get('z'), { y: 3 })
})

test('Werte anderer Filter verwerfen, eigene und fremde Gruppen bleiben', () => {
  const s = new KeepStore(() => null)
  s.setScroll('a', 500)
  s.setValue('a', 'votesleg|f1:open', { x: true })
  s.setValue('a', 'votesleg|f1:limits', { x: 40 })
  s.setValue('a', 'votesleg|f2:open', { y: true })
  s.setValue('a', 'reveal', ['axis'])
  s.setValue('b', 'votesleg|f1:open', { x: true })
  const own = 'votesleg|f2:'
  assert.equal(s.dropValues('a', (id) => id.startsWith('votesleg|') && !id.startsWith(own)), true)
  assert.deepEqual(s.get('a'), { y: 500, v: { 'votesleg|f2:open': { y: true }, reveal: ['axis'] } })
  // Anderer Eintrag (Zurück zum Absprung) unverändert
  assert.deepEqual(s.value('b', 'votesleg|f1:open'), { x: true })
  // Nichts zu verwerfen
  assert.equal(s.dropValues('a', (id) => id === 'fehlt'), false)
  assert.equal(s.dropValues('c', () => true), false)
  assert.equal(s.dropValues('b', () => true), true)
  assert.equal(s.get('b').v, undefined)
})
