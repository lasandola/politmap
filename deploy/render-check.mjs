// Prüft im echten Browser, ob die Website ihre Zahlen zeigt (Supervision AP3): Ein Fehler im
// Programm hinterlässt sonst eine leere Seite, die der Rauchtest mit curl nicht bemerkt.
//
//   node deploy/render-check.mjs <URL>        z. B. https://example.ch
//
// Braucht Playwright (Apache-2.0); der Workflow installiert es. Prüft /de/ und /fr/ und die
// Bilanz, auf die sie verlinken oder weiterleiten. Bricht ab, wenn Kennzahlen nach 30 Sekunden
// fehlen, ein Programmfehler auftritt oder die Content-Security-Policy etwas blockiert, auch
// die Besucherstatistik (die CSP erlaubt von Matomo nur matomo.js und matomo.php, M15).
//
// Vorgerenderte Seiten (web/scripts/prerender.mjs) zeigen Kennzahlen schon ohne Programm. Darum
// zählt erst die gestartete App: #root trägt data-ready und kein data-prerendered mehr. Die
// Ziffern in .kpis müssen vor und nach dem Tausch gleich sein (Supervision CF4), sonst zeigt
// das HTML andere Zahlen als die App.
import { chromium } from 'playwright'

const base = (process.argv[2] ?? '').replace(/\/$/, '')
if (!/^https:\/\//.test(base)) {
  console.error('URL mit https:// angeben')
  process.exit(2)
}

// PW_CHANNEL=chrome: vorinstalliertes Google Chrome des GitHub-Runners statt eigenem Download
// (spart pro Lauf rund 1,5 Minuten, Gratisminuten knapp, 7.12.2026).
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined })
const context = await browser.newContext({ ignoreHTTPSErrors: process.env.RENDER_CHECK_INSECURE === '1' })
const problems = []

const digits = (text) => (text ?? '').replace(/\D+/g, ' ').trim()

// Kennzahlen: App gestartet, mindestens eine Ziffer im Bereich .kpis, gleiche Ziffern wie im
// vorgerenderten HTML (falls die Seite vorgerendert ist)
async function kpis(page, res, label) {
  const html = res ? await res.text().catch(() => '') : ''
  const prerendered = await page.evaluate((h) => {
    const doc = new DOMParser().parseFromString(h, 'text/html')
    return doc.querySelector('#root[data-prerendered] .kpis')?.textContent ?? null
  }, html)
  try {
    await page.waitForSelector('#root[data-ready]:not([data-prerendered])', { state: 'attached', timeout: 30_000 })
  } catch {
    problems.push(`${label}: App nicht gestartet, nur vorgerenderter Inhalt`)
    return
  }
  try {
    await page.waitForFunction(() => /\d/.test(document.querySelector('.kpis')?.textContent ?? ''), null, {
      timeout: 30_000,
    })
  } catch {
    problems.push(`${label}: keine Kennzahlen sichtbar`)
    return
  }
  if (prerendered !== null) {
    const live = await page.evaluate(() => document.querySelector('.kpis')?.textContent ?? '')
    if (digits(prerendered) !== digits(live)) {
      problems.push(`${label}: Kennzahlen im HTML (${digits(prerendered)}) ≠ App (${digits(live)})`)
    }
  }
}

for (const lang of ['de', 'fr']) {
  const path = `/${lang}/`
  const page = await context.newPage()
  page.on('pageerror', (e) => problems.push(`${page.url()}: Programmfehler: ${e.message}`))
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) =>
      console.error(`CSP blockiert ${e.violatedDirective} ${e.blockedURI}`),
    )
  })
  page.on('console', (m) => {
    if (m.type() === 'error' && m.text().startsWith('CSP')) problems.push(`${page.url()}: ${m.text()}`)
  })
  const res = await page.goto(base + path, { waitUntil: 'networkidle', timeout: 60_000 })
  if (!res || !res.ok()) problems.push(`${path}: Status ${res?.status()}`)
  await kpis(page, res, path)

  // Bilanz (Supervision BI2): Die Startseite verlinkt sie mit a.home-cta. Ohne Startseite
  // leitet /<lang>/ direkt auf die Bilanz weiter, dann ist sie schon geprüft.
  const cta = page.locator('a.home-cta').first()
  if ((await cta.count()) > 0) {
    const href = await cta.getAttribute('href')
    const target = new URL(href ?? '', page.url())
    if (target.origin !== new URL(base).origin) {
      problems.push(`${path}: Link zur Bilanz zeigt auf ${target}`)
    } else {
      const bilanz = await page.goto(target.href, { waitUntil: 'networkidle', timeout: 60_000 })
      if (!bilanz || !bilanz.ok()) problems.push(`${target.pathname}: Status ${bilanz?.status()}`)
      await kpis(page, bilanz, `${target.pathname} (Bilanz)`)
    }
  } else if (new URL(page.url()).pathname === path) {
    problems.push(`${path}: weder Startseite mit Link zur Bilanz (a.home-cta) noch Weiterleitung auf die Bilanz`)
  }
  await page.close()
}
await browser.close()

if (problems.length) {
  for (const p of problems) console.error(`::error title=Anzeige::${p}`)
  process.exit(1)
}
console.log(`Anzeige geprüft: ${base} zeigt Startseite und Bilanz mit Kennzahlen (de, fr)`)
