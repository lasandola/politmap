// Dateien für Suchmaschinen und KI-Dienste, beim Bau aus den Indexdateien erzeugt (dazu die Stapel der
// Session-Stories der neusten Session aus stories-<id>.json): robots.txt, sitemap.xml,
// sitemap-abstimmungen.xml, sitemap-geschaefte.xml und llms.txt (Vorlage seo/llms.md). Rechnet keine Kennzahl;
// nennt nur Adressen und Titel. Seiten der Sessionen und Legislaturen beider Räte (/de/5216/, /de/leg52/) aus den
// Indexdateien, sobald ihre Datei im Build liegt, Geschäfte
// (/de/business/<id>/) aus den Schalen businesses/<k>.json (monitor combine, docs/methode.md).
// Dazu die Liste aller bekannten Adressen, die auch route-shells in vite.config.ts braucht.

import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export const LANGS = ['de', 'fr', 'it'] as const
// Öffentliche Adresse der Website. Im Workflow «Website» per SITE_URL überschreibbar.
export const SITE_URL = (process.env.SITE_URL || 'https://politmap.ch').replace(/\/+$/, '')

const DOC_PAGES = ['method', 'data', 'about', 'strategy', 'privacy']

interface IndexSession {
  id: string
  title?: Record<string, string>
  start?: string
  status?: string
}
interface IndexLegislature {
  id?: string
  number: number
  from?: string
  status?: string
  sessions?: IndexSession[]
}
export interface CouncilIndex {
  council?: string
  legislatures?: IndexLegislature[]
}

/** Adressen ohne Sprachpräfix: pages = Seiten mit eigenem Inhalt, votes = je eine Abstimmung, businesses = je ein
 * Geschäft. Für Geschäfte entstehen keine Hüllen (Dateizahl beim Upload), .htaccess liefert index.html aus. */
export interface SiteRoutes {
  pages: string[]
  votes: string[]
  businesses: string[]
}

/** IDs aller Geschäfte aus den Schalen (businesses/<k>.json), aufsteigend; ohne Schalen leer. */
export function businessIds(dataDir: string): number[] {
  const dir = join(dataDir, 'businesses')
  if (!existsSync(dir)) return []
  const ids = new Set<number>()
  for (const f of readdirSync(dir).filter((x) => /^\d+\.json$/.test(x))) {
    const shard = JSON.parse(readFileSync(join(dir, f), 'utf-8')) as { kind?: string; businesses?: Record<string, unknown> }
    if (shard.kind !== 'businessShard') continue
    for (const id of Object.keys(shard.businesses ?? {})) if (/^[1-9]\d*$/.test(id)) ids.add(Number(id))
  }
  return [...ids].sort((a, b) => a - b)
}

function readIndexes(dataDir: string): CouncilIndex[] {
  if (!existsSync(dataDir)) return []
  return readdirSync(dataDir)
    .filter((f) => /^index-(nr|sr)\.json$/.test(f))
    .sort()
    .map((f) => JSON.parse(readFileSync(join(dataDir, f), 'utf-8')) as CouncilIndex)
}

/** Alle bekannten Adressen aus den Indexdateien in dist/data/sessions, in fester Reihenfolge. */
export function collectRoutes(dist: string): SiteRoutes {
  const dataDir = join(dist, 'data', 'sessions')
  const pages = ['', ...DOC_PAGES.map((p) => `${p}/`)]
  const votes: string[] = []
  const sessions = new Set<string>()
  // Stapel der Session-Stories nur der neusten Session: nur sie werden vorgerendert (prerender.mjs). Ältere
  // Stapel bleiben erreichbar (.htaccess liefert index.html), stehen aber nicht in der Sitemap, haben keine
  // eigene Hülle und tragen noindex (StoriesPage)
  const newestScope = newestSession(readIndexes(dataDir))?.scope
  for (const index of readIndexes(dataDir)) {
    for (const leg of index.legislatures ?? []) {
      const council = String(leg.id ?? '').split('-')[0] || String(index.council ?? '').toLowerCase()
      // Legislatur beider Räte, sobald monitor combine ihre Datei geschrieben hat, mit ihren Geschäften
      if (existsSync(join(dataDir, `legislature-${leg.number}.json`))) sessions.add(`leg${leg.number}/`).add(`leg${leg.number}/businesses/`)
      if (council) pages.push(`${council}/leg${leg.number}/`)
      // Alle Abstimmungen der Legislatur, nach Session gegliedert (12.12.2026), wie die Sessionslisten
      if (council && (leg.sessions ?? []).length) pages.push(`${council}/leg${leg.number}/votes/`)
      for (const s of leg.sessions ?? []) {
        const [c, scope] = String(s.id).split('-')
        // Session beider Räte, sobald monitor combine ihre Datei geschrieben hat
        // Dazu die Geschäfte der Session beider Räte (Redesign 15.12.2026)
        if (existsSync(join(dataDir, `session-${scope}.json`))) sessions.add(`${scope}/`).add(`${scope}/businesses/`)
        // Folgen der Session-Stories (/de/5216/stories/<Tag, week-n oder sofar>/), sobald ihre Datei im Build liegt
        const storiesFile = join(dataDir, `stories-${scope}.json`)
        if (scope === newestScope && existsSync(storiesFile)) {
          const stacks = (JSON.parse(readFileSync(storiesFile, 'utf-8')) as { stacks?: { id?: string }[] }).stacks ?? []
          for (const st of stacks) if (st.id && /^(\d{4}-\d{2}-\d{2}|week-[1-9]\d?|sofar)$/.test(st.id)) sessions.add(`${scope}/stories/${st.id}/`)
        }
        pages.push(`${c}/${scope}/`, `${c}/${scope}/votes/`, `${c}/${scope}/workshop/`)
        // Abstimmungs-IDs aus der Session-Datei, falls sie im Build liegt
        const file = join(dataDir, `${s.id}.json`)
        const ids: string[] = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf-8')).votes ?? []).map((v: { id: string }) => String(v.id)) : []
        for (const id of ids) votes.push(`${c}/${scope}/votes/${id}/`)
      }
    }
  }
  const businesses = businessIds(dataDir).map((id) => `business/${id}/`)
  return { pages: [...new Set([...pages, ...[...sessions].sort()])], votes: [...new Set(votes)], businesses }
}

const url = (lang: string, path: string) => `${SITE_URL}/${lang}/${path}`

function sitemap(entries: string[]): string {
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ...entries,
    '</urlset>',
    '',
  ].join('\n')
}

/** Seiten mit Sprachfassungen (hreflang). */
export function pagesSitemap(routes: SiteRoutes): string {
  const entries: string[] = []
  for (const path of routes.pages) {
    const alternates = [
      ...LANGS.map((l) => `    <xhtml:link rel="alternate" hreflang="${l}" href="${url(l, path)}"/>`),
      // Startseite: «/» leitet nach Browsersprache weiter (.htaccess), sonst gilt Deutsch
      `    <xhtml:link rel="alternate" hreflang="x-default" href="${path ? url('de', path) : `${SITE_URL}/`}"/>`,
    ]
    for (const lang of LANGS) entries.push(`  <url>\n    <loc>${url(lang, path)}</loc>\n${alternates.join('\n')}\n  </url>`)
  }
  return sitemap(entries)
}

/** Abstimmungs- und Geschäftsseiten ohne Sprachverweise, sonst wird die Datei mehrere MB gross. */
export function flatSitemap(paths: string[]): string {
  const entries: string[] = []
  for (const path of paths) for (const lang of LANGS) entries.push(`  <url><loc>${url(lang, path)}</loc></url>`)
  return sitemap(entries)
}

export function votesSitemap(routes: SiteRoutes): string {
  return flatSitemap(routes.votes)
}

export function robots(withVotes: boolean, withBusinesses = false): string {
  return [
    '# Politmap: Regeln für Crawler. Entsteht beim Bau der Website (web/seo.ts).',
    '# Alle Seiten und Daten dürfen gelesen werden, auch von Suchmaschinen und KI-Diensten.',
    '# Auswertungen und Grafiken stehen unter CC BY 4.0, siehe /de/data/.',
    'User-agent: *',
    'Allow: /',
    '',
    `Sitemap: ${SITE_URL}/sitemap.xml`,
    ...(withVotes ? [`Sitemap: ${SITE_URL}/sitemap-abstimmungen.xml`] : []),
    ...(withBusinesses ? [`Sitemap: ${SITE_URL}/sitemap-geschaefte.xml`] : []),
    '',
  ].join('\n')
}

/** Neuste Session über beide Räte (grösster Beginn, bei Gleichstand höhere Session-ID); vorläufig, solange
 * ein Rat sie nicht abgeschlossen hat. */
export function newestSession(indexes: CouncilIndex[]): { scope: string; title?: Record<string, string>; status: string } | null {
  const all = indexes.flatMap((i) => (i.legislatures ?? []).flatMap((l) => l.sessions ?? []))
  const withScope = all.map((s) => ({ s, scope: String(s.id).split('-')[1] ?? '' })).filter((x) => /^\d{4}$/.test(x.scope))
  withScope.sort((a, b) => (a.s.start ?? '').localeCompare(b.s.start ?? '') || a.scope.localeCompare(b.scope))
  const last = withScope.at(-1)
  if (!last) return null
  const same = withScope.filter((x) => x.scope === last.scope)
  return { scope: last.scope, title: last.s.title, status: same.every((x) => x.s.status === 'final') ? 'final' : 'provisional' }
}

/** Liste der Bilanzen für llms.txt: pro Rat die Legislaturen und die neuste Session, Titel auf Deutsch. */
export function llmsBilanzen(dist: string): string {
  const lines: string[] = []
  const name: Record<string, string> = { nr: 'Nationalrat', sr: 'Ständerat' }
  const dataDir = join(dist, 'data', 'sessions')
  // Neuste Session beider Räte (Ziel von «Bilanz»), falls ihre Datei im Build liegt
  const newest = newestSession(readIndexes(dataDir))
  if (newest && existsSync(join(dataDir, `session-${newest.scope}.json`))) {
    const st = newest.status === 'final' ? 'abgeschlossen' : 'vorläufig'
    lines.push(`- [${newest.title?.de ?? newest.scope}, beide Räte](${url('de', `${newest.scope}/`)}): Session beider Räte, ${st}`)
  }
  // Legislaturen beider Räte, je einmal
  const legNumbers = [...new Set(readIndexes(dataDir).flatMap((i) => (i.legislatures ?? []).map((l) => l.number)))].sort((a, b) => a - b)
  for (const n of legNumbers) {
    const file = join(dataDir, `legislature-${n}.json`)
    if (!existsSync(file)) continue
    const st = (JSON.parse(readFileSync(file, 'utf-8')) as { status?: string }).status === 'final' ? 'abgeschlossen' : 'laufend, Zahlen vorläufig'
    lines.push(`- [${n}. Legislatur, beide Räte](${url('de', `leg${n}/`)}): Legislatur beider Räte, ${st}`)
  }
  for (const index of readIndexes(dataDir)) {
    for (const leg of index.legislatures ?? []) {
      const council = String(leg.id ?? '').split('-')[0] || String(index.council ?? '').toLowerCase()
      if (!council) continue
      const state = leg.status === 'final' ? 'abgeschlossen' : 'laufend, Zahlen vorläufig'
      lines.push(`- [${name[council] ?? council}, ${leg.number}. Legislatur](${url('de', `${council}/leg${leg.number}/`)}): Bilanz der Legislatur, ${state}`)
      const latest = (leg.sessions ?? []).at(-1)
      if (latest) {
        const [c, scope] = latest.id.split('-')
        const title = latest.title?.de ?? latest.id
        const st = latest.status === 'final' ? 'abgeschlossen' : 'vorläufig'
        lines.push(`- [${name[c] ?? c}, ${title}](${url('de', `${c}/${scope}/`)}): Bilanz der neusten Session, ${st}`)
      }
    }
  }
  return lines.join('\n')
}

/** Schreibt robots.txt, sitemap.xml, sitemap-abstimmungen.xml und sitemap-geschaefte.xml (falls bekannt) und llms.txt nach dist/. */
export function writeSeoFiles(dist: string, llmsTemplate: string): SiteRoutes {
  const routes = collectRoutes(dist)
  writeFileSync(join(dist, 'sitemap.xml'), pagesSitemap(routes))
  if (routes.votes.length) writeFileSync(join(dist, 'sitemap-abstimmungen.xml'), votesSitemap(routes))
  if (routes.businesses.length) writeFileSync(join(dist, 'sitemap-geschaefte.xml'), flatSitemap(routes.businesses))
  writeFileSync(join(dist, 'robots.txt'), robots(routes.votes.length > 0, routes.businesses.length > 0))
  const bilanzen = llmsBilanzen(dist) || '- Noch keine Bilanz im Build.'
  writeFileSync(join(dist, 'llms.txt'), llmsTemplate.replaceAll('{{SITE}}', SITE_URL).replace('{{BILANZEN}}', bilanzen))
  return routes
}
