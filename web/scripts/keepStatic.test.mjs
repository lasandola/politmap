// Probe für «Verlauf merken», wenn die App nicht startet (settleStatic in src/lib/keep.ts): Höhe einmal
// setzen, keine Bilder mehr anfordern, der Browser stellt wieder selbst her. Aufruf: npm test.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { KEEP_STORAGE } from '../src/lib/keepStore.ts'

test('stehen gebliebener vorgerenderter Inhalt: Höhe einmal, dann Ruhe', async () => {
  const on = {}
  const frames = new Map()
  let id = 0
  const env = { scrolls: [], reloads: 0 }
  globalThis.window = {
    scrollY: 0,
    scrollTo: ({ top }) => {
      env.scrolls.push(top)
      window.scrollY = top
    },
    addEventListener: (type, f) => (on[type] ??= []).push(f),
  }
  globalThis.document = { addEventListener() {}, getElementById: () => ({ hasAttribute: () => false }) }
  globalThis.location = { pathname: '/de/', hash: '', reload: () => env.reloads++ }
  globalThis.history = { state: { keep: 'k1' }, scrollRestoration: 'auto', replaceState: (s) => (history.state = s) }
  const saved = new Map()
  globalThis.sessionStorage = { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v) }
  globalThis.requestAnimationFrame = (f) => (frames.set(++id, f), id)
  globalThis.cancelAnimationFrame = (n) => frames.delete(n)
  const { KeepStore } = await import('../src/lib/keepStore.ts')
  const before = new KeepStore(() => sessionStorage)
  before.setScroll('k1', 700)
  before.flush()
  assert.ok(saved.has(KEEP_STORAGE))

  const { initKeep, settleStatic } = await import('../src/lib/keep.ts')
  initKeep({ busy: () => false })
  assert.equal(history.scrollRestoration, 'manual')
  assert.equal(frames.size, 1)
  settleStatic()
  assert.deepEqual(env.scrolls, [700])
  assert.equal(frames.size, 0)
  assert.equal(history.scrollRestoration, 'auto')

  // Zurück auf derselben Seite (Anker): Sache des Browsers
  for (const f of on.popstate) f()
  assert.deepEqual([env.scrolls.length, frames.size, env.reloads], [1, 0, 0])
  // Zurück auf eine andere Seite: neu laden, ohne deren gemerkte Höhe zu überschreiben
  const kept = saved.get(KEEP_STORAGE)
  location.pathname = '/de/method/'
  history.state = { keep: 'k0' }
  for (const f of on.popstate) f()
  for (const f of on.pagehide) f()
  assert.equal(env.reloads, 1)
  assert.equal(saved.get(KEEP_STORAGE), kept)
})
