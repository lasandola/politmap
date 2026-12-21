// Rendert die Kernseiten vor: Startseite, Methode, Daten, Über uns, Angebot, Datenschutz, die Session beider Räte
// der neusten Session (Ziel von «Bilanz», 11.12.2026), die neuste Legislatur beider Räte (12.12.2026)
// sowie die Bilanz der neusten Legislatur und der neusten Session pro Rat, je de/fr/it (33 Dateien), dazu die
// Stapel der Session-Stories der neusten Session (/de/5216/stories/2026-12-10/, je Stapel drei Dateien; nur
// diese stehen in der Sitemap, web/seo.ts) und die Geschäfte der neusten Session (/de/5216/businesses/). Ergebnis:
// dist/<lang>/<pfad>/index.html mit Inhalt, Titel, Beschreibung, Canonical, hreflang, Open Graph und
// JSON-LD, für Suchmaschinen, KI-Dienste und Linkvorschauen ohne JavaScript (Audit 7.12.2026).
//
//   node prerender.mjs --dist <web/dist> [--strict] [--content <web/src/content/seiten>] [--site https://…]
//
// Braucht Playwright (Apache-2.0); der Workflow «Website» installiert es wie für render-check und
// kopiert dieses Skript mit prerender-head.mjs in einen eigenen Ordner.
// Rechnet nichts: Die App zeichnet jede Seite aus den Dateien im Build, die vorher `checks verify`
// geprüft hat, und das Skript speichert, was sie zeigt (E-P12). Anfragen an fremde Server (Matomo)
// sind gesperrt. --strict (Website-Build): jede fehlende Seite, jeder Programm- oder CSP-Fehler und
// jede Kennzahl ohne Ziffer bricht ab. Ohne --strict werden solche Seiten übersprungen und geloggt.

import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname, join, normalize, resolve, sep } from 'node:path'
import { chromium } from 'playwright'
import { LANGS, bilanzDescription, clip, newestSession, pageGraph, pageHtml } from './prerender-head.mjs'

const args = process.argv.slice(2)
const opt = (name) => {
  const i = args.indexOf(name)
  return i >= 0 ? args[i + 1] : undefined
}
const dist = resolve(opt('--dist') ?? 'dist')
const strict = args.includes('--strict')
const contentDir = opt('--content')
const site = (opt('--site') || process.env.SITE_URL || 'https://politmap.ch').replace(/\/+$/, '')
const DOC_PAGES = ['method', 'data', 'about', 'strategy', 'privacy']

const shellPath = join(dist, 'index.html')
if (!existsSync(shellPath)) {
  console.error(`${shellPath} fehlt: zuerst npm run build`)
  process.exit(2)
}
const shell = readFileSync(shellPath, 'utf-8')
const readJson = (p) => (existsSync(p) ? JSON.parse(readFileSync(p, 'utf-8')) : null)

// Kleiner statischer Server wie .htaccess: Dateien direkt, sonst die leere index.html, ausser unter
// assets/ und data/ und für Adressen mit Dateiendung (404). Jede index.html wird als leere Hülle
// ausgeliefert, auch wenn dieser Lauf sie schon vorgerendert hat.
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.txt': 'text/plain; charset=utf-8', '.xml': 'application/xml' }
const server = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://x').pathname)
  const file = normalize(join(dist, path))
  if (file !== dist && !file.startsWith(dist + sep)) return res.writeHead(403).end()
  const target = existsSync(file) && statSync(file).isDirectory() ? join(file, 'index.html') : file
  if (existsSync(target) && statSync(target).isFile()) {
    res.writeHead(200, { 'content-type': TYPES[extname(target)] ?? 'application/octet-stream' })
    return res.end(target.endsWith(`${sep}index.html`) ? shell : readFileSync(target))
  }
  if (/^\/(assets|data)\//.test(path) || extname(path)) return res.writeHead(404).end()
  res.writeHead(200, { 'content-type': TYPES['.html'] })
  res.end(shell)
})
await new Promise((r) => server.listen(0, '127.0.0.1', r))
const origin = `http://127.0.0.1:${server.address().port}`

const problems = []
const report = (label, msg) => (strict ? problems.push(`${label}: ${msg}`) : console.log(`übersprungen ${label}: ${msg}`))

// Seiten: Begleitseiten und aus den Indexdateien die neuste Legislatur und Session pro Rat. Der Status
// (vorläufig oder abgeschlossen) kommt aus dem Index, nicht aus dem Text der Seite.
const pages = [{ path: '', kind: 'home' }, ...DOC_PAGES.map((p) => ({ path: `${p}/`, kind: p }))]
const indexes = {}
for (const council of ['nr', 'sr']) {
  const index = readJson(join(dist, 'data', 'sessions', `index-${council}.json`))
  const leg = index?.legislatures?.at(-1)
  if (!leg) {
    report(`index-${council}.json`, 'fehlt oder nennt keine Legislatur')
    continue
  }
  indexes[council] = index
  pages.push({ path: `${council}/leg${leg.number}/`, kind: 'legislature', provisional: leg.status !== 'final' })
  const session = leg.sessions?.at(-1)
  if (session) pages.push({ path: `${council}/${String(session.id).split('-')[1]}/`, kind: 'session', provisional: session.status !== 'final' })
}
// Session beider Räte der neusten Session (monitor combine); fehlt ihre Datei, gilt das wie eine fehlende Seite
const newest = newestSession(Object.values(indexes))
if (newest && existsSync(join(dist, 'data', 'sessions', `session-${newest.scope}.json`))) {
  pages.push({ path: `${newest.scope}/`, kind: 'sessionBoth', provisional: newest.provisional })
  // Geschäfte der Session beider Räte, Ziel von «Geschäfte» im Kopf
  pages.push({ path: `${newest.scope}/businesses/`, kind: 'businesses', provisional: newest.provisional })
  // Stapel der Session-Stories der neusten Session (Ziel der Kacheln ohne JavaScript); ohne Datei keine
  const stories = readJson(join(dist, 'data', 'sessions', `stories-${newest.scope}.json`))
  for (const st of stories?.kind === 'stories' ? (stories.stacks ?? []) : []) {
    if (/^(\d{4}-\d{2}-\d{2}|sofar)$/.test(String(st.id))) pages.push({ path: `${newest.scope}/stories/${st.id}/`, kind: 'stories', provisional: stories.status !== 'final' })
  }
} else if (newest) {
  report(`session-${newest.scope}.json`, 'fehlt (monitor combine)')
}
// Legislatur beider Räte der neusten Legislatur (monitor combine); Status aus der Datei, nicht aus dem Text
const newestLeg = Math.max(...Object.values(indexes).map((i) => i.legislatures?.at(-1)?.number ?? -Infinity))
if (Number.isFinite(newestLeg)) {
  const legBoth = readJson(join(dist, 'data', 'sessions', `legislature-${newestLeg}.json`))
  if (legBoth) {
    pages.push({ path: `leg${newestLeg}/`, kind: 'legislatureBoth', provisional: legBoth.status !== 'final' })
    // Geschäfte der Legislatur beider Räte, nach Session gegliedert (Beschreibung wie bei den Geschäften der Session)
    pages.push({ path: `leg${newestLeg}/businesses/`, kind: 'businesses', provisional: legBoth.status !== 'final' })
  }
  else report(`legislature-${newestLeg}.json`, 'fehlt (monitor combine)')
}
// Für das Dataset der Daten-Seite: Zeitraum und Downloads
const legs = Object.values(indexes).flatMap((i) => i.legislatures ?? [])
const from = legs.map((l) => l.from).filter(Boolean).sort()[0]
const to = legs.map((l) => l.to).filter(Boolean).sort().at(-1)
const coverage = from && to ? `${from}/${to}` : undefined
const downloads = Object.keys(indexes).map((c) => `${site}/data/sessions/index-${c}.json`)

// Titel und Beschreibung der Begleitseiten aus den Inhaltsdateien des Texte-Editors, falls vorhanden
function seoFromContent(kind, lang) {
  if (!contentDir) return null
  const c = readJson(join(contentDir, `${kind}.json`))
  return { title: c?.seo?.title?.[lang], description: c?.seo?.description?.[lang] }
}

// PW_CHANNEL=chrome: vorinstalliertes Google Chrome des GitHub-Runners (Workflow «Website»)
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined })
const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, colorScheme: 'light' })
await context.route('**/*', (route) => (route.request().url().startsWith(origin) ? route.continue() : route.abort()))
let written = 0
for (const lang of LANGS) {
  for (const p of pages) {
    const label = `/${lang}/${p.path}`
    const page = await context.newPage()
    const errors = []
    page.on('pageerror', (e) => errors.push(`Programmfehler: ${e.message}`))
    page.on('console', (m) => m.type() === 'error' && /CSP|Content.Security/i.test(m.text()) && errors.push(m.text()))
    try {
      await page.goto(`${origin}${label}`, { waitUntil: 'domcontentloaded' })
      await page.waitForSelector('#root[data-ready]', { state: 'attached', timeout: 30_000 })
    } catch {
      errors.push('App wurde nicht bereit (30 s)')
    }
    const r = await page.evaluate(() => {
      const root = document.getElementById('root')
      const clean = (s) => (s ?? '').replace(/\s+/g, ' ').trim()
      const text = (sel) => clean(root?.querySelector(sel)?.textContent)
      const firstP = [...(root?.querySelectorAll('main p') ?? [])].map((x) => clean(x.textContent)).find((t) => t.length > 60) ?? ''
      // Datenstand aus der Kapsel im Kopf (layout/StandCapsule.tsx), auf allen Seiten gleich:
      // «Daten vorläufig · Stand 15. Dezember, 13:15 Uhr». Die Abrufzeit steht nur im Fuss.
      const cap = root?.querySelector('.stand-bar .stand-cap')
      return {
        title: document.title,
        htmlLang: document.documentElement.lang,
        kpis: text('.kpis'),
        busy: !!root?.querySelector('[aria-busy="true"], .state'),
        stateText: text('.state'),
        // Satz für die Beschreibung: Startseite, Session beider Räte, Sessionsbilanz (erste Folie, PLAN M3.10), Legislatur
        lead: text('.home-slide:not(.is-ghost)') || text('.home-lead') || text('.sx-lead') || text('.bk-lead') || text('.b-headline h1'),
        firstP,
        badge: clean(cap?.querySelector('.stand-cap-status')?.textContent),
        asOf: clean(cap?.querySelector('.stand-cap-line')?.textContent),
        // Eigene kurze Beschreibung der Seite (usePageHead): Stapel der Session-Stories und Geschäfte
        headDescription: document.head.querySelector('meta[name="description"][data-page-head]')?.getAttribute('content') ?? '',
        // Strukturierte Daten der Seite selbst (usePageHead, z. B. Session als Dataset)
        pageLd: document.head.querySelector('script[type="application/ld+json"][data-page-head]')?.textContent ?? '',
        inner: root?.innerHTML ?? '',
      }
    })
    await page.close()
    if ((p.kind === 'home' || p.kind === 'session' || p.kind === 'sessionBoth' || p.kind === 'legislatureBoth') && !/\d/.test(r.kpis)) errors.push('Kennzahlen ohne Ziffer')
    if (!r.inner || r.busy) errors.push(`kein fertiger Inhalt${r.stateText ? ` («${r.stateText}»)` : ''}`)
    if (p.provisional && !(r.badge && r.asOf)) errors.push('Datenstand (Kapsel «Daten vorläufig · Stand …») nicht gefunden')
    if (errors.length) {
      report(label, errors.join('; '))
      continue
    }
    const seo = seoFromContent(p.kind, lang)
    // Titel aus den Inhaltsdateien nennen die Marke schon selbst (Texte-Editor, ≤ 60 Zeichen)
    const title = seo?.title || r.title
    // Stapel der Session-Stories: kurze Beschreibung der Seite selbst (mit Stand bei vorläufigen Daten).
    // Geschäfte: der Satz unter dem Titel (usePageHead), nicht der erste Absatz der Liste. Sonst der
    // Kernsatz der Seite; bei vorläufigen Daten überall «(Daten vorläufig, Stand …)» aus der Kapsel.
    const lead = p.kind === 'businesses' && r.headDescription ? r.headDescription : r.lead || r.firstP
    const status = p.provisional ? { provisional: true, badge: r.badge, asOf: r.asOf } : null
    const description = seo?.description
      ? clip(seo.description, 160)
      : p.kind === 'stories' && r.headDescription
        ? clip(r.headDescription, 160)
        : bilanzDescription(lead, status, { headline: !!r.lead || p.kind === 'businesses' })
    const html = pageHtml(shell, { lang, path: p.path, kind: p.kind, title, description, site, coverage, downloads, htmlLang: r.htmlLang, pageLd: pageGraph(r.pageLd, origin, site) }, r.inner)
    mkdirSync(join(dist, lang, p.path), { recursive: true })
    writeFileSync(join(dist, lang, p.path, 'index.html'), html)
    written++
  }
}
await browser.close()
server.close()

console.log(`prerender: ${written} von ${LANGS.length * pages.length} Seiten vorgerendert`)
if (problems.length) {
  console.error(problems.map((x) => `FEHLER ${x}`).join('\n'))
  process.exit(1)
}
