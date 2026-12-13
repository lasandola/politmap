// Probe für das Neuladen nach einem Upload (src/lib/reload.ts): einmal neu laden, Sperre 60 s,
// ohne sessionStorage nichts, orReload bleibt offen. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createReloader } from '../src/lib/reload.ts'

function setup({ noStorage = false } = {}) {
  const map = new Map()
  const env = { t: 1_000_000, reloads: 0 }
  const storage = () => {
    if (noStorage) throw new Error('SecurityError')
    return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)) }
  }
  // Neuer Reloader pro «Seite», gemeinsamer Speicher wie sessionStorage über ein Neuladen hinweg
  const page = () => createReloader({ storage, reload: () => env.reloads++, now: () => env.t })
  return { env, page }
}

const pending = (p, ms = 20) => Promise.race([p.then(() => 'erfüllt', () => 'abgelehnt'), new Promise((r) => setTimeout(() => r('offen'), ms))])

test('lädt einmal neu', () => {
  const { env, page } = setup()
  assert.equal(page().reloadForNewVersion(), true)
  assert.equal(env.reloads, 1)
})

test('zweiter Fehler innerhalb 60 s lädt nicht neu und wirft weiter', async () => {
  const { env, page } = setup()
  page().reloadForNewVersion()
  env.t += 59_000
  const p = page().orReload(Promise.reject(new Error('404')))
  await assert.rejects(p, /404/)
  assert.equal(env.reloads, 1)
})

test('nach 60 s wieder erlaubt', () => {
  const { env, page } = setup()
  page().reloadForNewVersion()
  env.t += 60_000
  assert.equal(page().reloadForNewVersion(), true)
  assert.equal(env.reloads, 2)
})

test('ohne sessionStorage kein Neuladen', async () => {
  const { env, page } = setup({ noStorage: true })
  const r = page()
  assert.equal(r.reloadForNewVersion(), false)
  await assert.rejects(r.orReload(Promise.reject(new Error('404'))), /404/)
  assert.equal(env.reloads, 0)
})

test('orReload bleibt beim Neuladen offen, Erfolg geht durch', async () => {
  const { env, page } = setup()
  const r = page()
  assert.equal(await pending(r.orReload(Promise.reject(new Error('404')))), 'offen')
  assert.equal(env.reloads, 1)
  assert.equal(await r.orReload(Promise.resolve(7)), 7)
})

test('Flag verhindert doppeltes reload()', async () => {
  const { env, page } = setup()
  const r = page()
  const a = r.orReload(Promise.reject(new Error('a')))
  const b = r.orReload(Promise.reject(new Error('b')))
  assert.equal(await pending(a), 'offen')
  assert.equal(await pending(b), 'offen')
  assert.equal(r.reloadForNewVersion(), true)
  assert.equal(env.reloads, 1)
})

test('ohne Netz kein Neuladen, Fehler geht weiter', async () => {
  let reloads = 0
  const r = createReloader({ storage: () => ({ getItem: () => null, setItem() {} }), reload: () => reloads++, now: () => 1, online: () => false })
  assert.equal(r.reloadForNewVersion(), false)
  await assert.rejects(r.orReload(Promise.reject(new Error('offline'))))
  assert.equal(reloads, 0)
})
