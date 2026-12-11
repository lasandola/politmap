// Dateien für Suchmaschinen und KI-Dienste, beim Bau aus den Indexdateien erzeugt: robots.txt, sitemap.xml,
// sitemap-abstimmungen.xml und llms.txt (Vorlage seo/llms.md). Rechnet keine Kennzahl; nennt nur Adressen und Titel.
// Dazu die Liste aller bekannten Adressen, die auch route-shells in vite.config.ts braucht.

import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export const LANGS = ['de', 'fr', 'it'] as const
// Öffentliche Adresse der Website. Im Workflow «Website» per SITE_URL überschreibbar.
export const SITE_URL = (process.env.SITE_URL || 'https://concordantia.ch').replace(/\/+$/, '')

const DOC_PAGES = ['method', 'data', 'about', 'strategy']

interface IndexSession {
  id: string
  title?: Record<string, string>
  status?: string
}
interface IndexLegislature {
  id?: string
  number: number
  from?: string
  status?: string
  sessions?: IndexSession[]
}
interface CouncilIndex {
  council?: string
  legislatures?: IndexLegislature[]
}

/** Adressen ohne Sprachpräfix: pages = Seiten mit eigenem Inhalt, votes = je eine Abstimmung. */
export interface SiteRoutes {
  pages: string[]
  votes: string[]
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
  for (const index of readIndexes(dataDir)) {
    for (const leg of index.legislatures ?? []) {
      const council = String(leg.id ?? '').split('-')[0] || String(index.council ?? '').toLowerCase()
      if (council) pages.push(`${council}/leg${leg.number}/`)
      for (const s of leg.sessions ?? []) {
        const [c, scope] = String(s.id).split('-')
        pages.push(`${c}/${scope}/`, `${c}/${scope}/votes/`, `${c}/${scope}/workshop/`)
        // Abstimmungs-IDs aus der Session-Datei, falls sie im Build liegt
        const file = join(dataDir, `${s.id}.json`)
        const ids: string[] = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf-8')).votes ?? []).map((v: { id: string }) => String(v.id)) : []
        for (const id of ids) votes.push(`${c}/${scope}/votes/${id}/`)
      }
    }
  }
  return { pages: [...new Set(pages)], votes: [...new Set(votes)] }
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

/** Abstimmungsseiten ohne Sprachverweise, sonst wird die Datei mehrere MB gross. */
export function votesSitemap(routes: SiteRoutes): string {
  const entries: string[] = []
  for (const path of routes.votes) for (const lang of LANGS) entries.push(`  <url><loc>${url(lang, path)}</loc></url>`)
  return sitemap(entries)
}

export function robots(withVotes: boolean): string {
  return [
    '# Politmap: Regeln für Crawler. Entsteht beim Bau der Website (web/seo.ts).',
    '# Alle Seiten und Daten dürfen gelesen werden, auch von Suchmaschinen und KI-Diensten.',
    '# Auswertungen und Grafiken stehen unter CC BY 4.0, siehe /de/data/.',
    'User-agent: *',
    'Allow: /',
    '',
    `Sitemap: ${SITE_URL}/sitemap.xml`,
    ...(withVotes ? [`Sitemap: ${SITE_URL}/sitemap-abstimmungen.xml`] : []),
    '',
  ].join('\n')
}

/** Liste der Bilanzen für llms.txt: pro Rat die Legislaturen und die neuste Session, Titel auf Deutsch. */
export function llmsBilanzen(dist: string): string {
  const lines: string[] = []
  const name: Record<string, string> = { nr: 'Nationalrat', sr: 'Ständerat' }
  for (const index of readIndexes(join(dist, 'data', 'sessions'))) {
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

/** Schreibt robots.txt, sitemap.xml, sitemap-abstimmungen.xml (falls Abstimmungen bekannt) und llms.txt nach dist/. */
export function writeSeoFiles(dist: string, llmsTemplate: string): SiteRoutes {
  const routes = collectRoutes(dist)
  writeFileSync(join(dist, 'sitemap.xml'), pagesSitemap(routes))
  if (routes.votes.length) writeFileSync(join(dist, 'sitemap-abstimmungen.xml'), votesSitemap(routes))
  writeFileSync(join(dist, 'robots.txt'), robots(routes.votes.length > 0))
  const bilanzen = llmsBilanzen(dist) || '- Noch keine Bilanz im Build.'
  writeFileSync(join(dist, 'llms.txt'), llmsTemplate.replaceAll('{{SITE}}', SITE_URL).replace('{{BILANZEN}}', bilanzen))
  return routes
}
