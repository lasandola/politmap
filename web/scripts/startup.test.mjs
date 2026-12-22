// Probe für den Start über vorgerendertem Inhalt (src/lib/startup.ts): bereit, gescheitert, Hinweiszeile.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { MAIN_BUSY, MAIN_ERROR, MAX_MS, QUIET_MS, showStaticNote, startOutcome } from '../src/lib/startup.ts'

const s = (over) => ({ failed: false, empty: false, mainBusy: false, quietMs: -1, waitedMs: 1000, ...over })

test('bereit erst, wenn alles ruhig ist', () => {
  assert.equal(startOutcome(s()), 'wait')
  assert.equal(startOutcome(s({ quietMs: QUIET_MS - 1 })), 'wait')
  assert.equal(startOutcome(s({ quietMs: QUIET_MS })), 'ready')
})

test('Fehler gewinnt sofort, auch wenn noch etwas lädt', () => {
  assert.equal(startOutcome(s({ failed: true })), 'failed')
  assert.equal(startOutcome(s({ failed: true, quietMs: QUIET_MS })), 'failed')
})

test('nach der Höchstzeit: mit Inhalt bereit, leer gescheitert', () => {
  assert.equal(startOutcome(s({ empty: true })), 'wait')
  assert.equal(startOutcome(s({ waitedMs: MAX_MS })), 'ready')
  assert.equal(startOutcome(s({ waitedMs: MAX_MS, empty: true })), 'failed')
})

test('Hauptinhalt nur Platzhalter: nach der Höchstzeit weiter warten, bis bereit oder gescheitert', () => {
  const late = { waitedMs: MAX_MS * 4, mainBusy: true }
  assert.equal(startOutcome(s(late)), 'wait')
  assert.equal(startOutcome(s({ ...late, failed: true })), 'failed')
  assert.equal(startOutcome(s({ ...late, mainBusy: false })), 'ready')
})

test('Suchmuster für den Hauptinhalt passen zu App.tsx, PageWait.tsx und HomePage.tsx', () => {
  const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), 'utf-8')
  assert.match(MAIN_BUSY, /^\.app-body > \S+, \.home-kpis > /)
  assert.match(MAIN_ERROR, /^\.app-body > \S+, \.home-kpis > /)
  assert.match(src('App.tsx'), /<div className="app-body">\s*<ErrorBoundary[^>]*>\s*<Suspense fallback=\{<PageWait /)
  assert.match(src('layout/PageWait.tsx'), /<div className="page-wait on-brand" aria-busy="true">/)
  assert.match(src('pages/HomePage.tsx'), /className="kpis home-kpis"/)
  assert.match(src('pages/HomePage.tsx'), /className="home-hero-wait" aria-busy="true"/)
  assert.match(src('layout/States.tsx'), /`state state-error\$/)
})

test('Hinweiszeile: Live-Region zuerst leer, dann der Satz; Knopf lädt neu', async () => {
  const el = (tag) => ({
    tag, children: [], attrs: {}, textContent: '',
    setAttribute(k, v) { this.attrs[k] = v },
    addEventListener(_, f) { this.click = f },
    append(...c) { this.children.push(...c) },
  })
  let bar = null
  let reloads = 0
  showStaticNote({ ownerDocument: { createElement: el }, before: (x) => (bar = x) }, { note: 'Hinweis', reload: 'Neu laden' }, () => reloads++)
  const [status, button] = bar.children[0].children
  assert.equal(status.attrs.role, 'status')
  assert.equal(status.textContent, '')
  assert.equal(button.textContent, 'Neu laden')
  button.click()
  assert.equal(reloads, 1)
  await new Promise((r) => setTimeout(r, 100))
  assert.equal(status.textContent, 'Hinweis')
})
