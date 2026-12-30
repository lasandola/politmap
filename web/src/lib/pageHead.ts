import { useEffect } from 'react'
import type { Lang } from '../data/types'
import { embedFlag, recordFlag } from './embed.ts'

// Kopf einer Seite, die nicht vorgerendert wird (Geschäftsseiten: zu viele für den Upload, der jede
// Datei einzeln lädt; Session-Seiten ausser der neusten). Setzt Beschreibung, Canonical, hreflang,
// Open Graph und JSON-LD wie scripts/prerender-head.mjs für die vorgerenderten Seiten, solange die
// Seite offen ist. Beim Verlassen kommen die vorherigen Angaben zurück (Navigation innerhalb der App).
// Trägt das Dokument schon den vorgerenderten Kopf dieser Seite (Canonical mit demselben Pfad), bleibt
// er unverändert: nichts doppelt, nichts widersprüchlich. JSON-LD ist ein Datenblock und wird nicht
// ausgeführt; die CSP für Skripte gilt dafür nicht.

export interface PageHead {
  lang: Lang
  path: string // ohne Sprache, z. B. 'business/20260051/'
  title: string
  description: string
  noindex?: boolean
  jsonLd?: (url: string, site: string) => Record<string, unknown>[]
}

const LANGS: Lang[] = ['de', 'fr', 'it']

// Elemente, die pro Seite gelten: werden entfernt und beim Verlassen wieder eingesetzt
const OWN = [
  'meta[name="description"]',
  'meta[name="robots"]',
  'link[rel="canonical"]',
  'link[rel="alternate"][hreflang]',
  'meta[property="og:url"]',
  'meta[property="og:title"]',
  'meta[property="og:description"]',
  'script[type="application/ld+json"]',
].join(',')

function el(tag: 'meta' | 'link' | 'script', attrs: Record<string, string>, text?: string): HTMLElement {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v)
  if (text != null) e.textContent = text
  return e
}

export function usePageHead(given: PageHead | null) {
  // Adressen mit ?embed= (Einbettung) oder ?aufnahme= (Aufnahme-Ansicht der Stories, beide lib/embed.ts) nie im
  // Index: noindex, Canonical auf die Seite ohne Parameter
  const head = given && !given.noindex && typeof location !== 'undefined' && (embedFlag(location.search) || recordFlag(location.search)) ? { ...given, noindex: true } : given
  const key = head ? JSON.stringify({ ...head, jsonLd: head.jsonLd ? 1 : 0 }) : null
  useEffect(() => {
    if (!head) return
    const site = `${location.origin}${import.meta.env.BASE_URL}`.replace(/\/+$/, '')
    const url = `${site}/${head.lang}/${head.path}`
    const canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]:not([data-page-head])')
    if (canonical && new URL(canonical.href, location.href).pathname === new URL(url).pathname) {
      // Vorgerenderte Seite mit Filter (?q=): nur noindex ergänzen, der Rest stimmt schon
      if (!head.noindex || document.head.querySelector('meta[name="robots"]')) return
      const robots = el('meta', { name: 'robots', content: 'noindex' })
      robots.setAttribute('data-page-head', '')
      document.head.appendChild(robots)
      return () => robots.remove()
    }
    const removed = [...document.head.querySelectorAll<HTMLElement>(OWN)].map((node) => ({ node, next: node.nextSibling }))
    for (const r of removed) r.node.remove()
    const added: HTMLElement[] = [
      el('meta', { name: 'description', content: head.description }),
      ...(head.noindex ? [el('meta', { name: 'robots', content: 'noindex' })] : []),
      el('link', { rel: 'canonical', href: url }),
      ...LANGS.map((l) => el('link', { rel: 'alternate', hreflang: l, href: `${site}/${l}/${head.path}` })),
      el('link', { rel: 'alternate', hreflang: 'x-default', href: `${site}/de/${head.path}` }),
      el('meta', { property: 'og:url', content: url }),
      el('meta', { property: 'og:title', content: head.title }),
      el('meta', { property: 'og:description', content: head.description }),
    ]
    const ld = head.jsonLd?.(url, site)
    if (ld?.length) added.push(el('script', { type: 'application/ld+json' }, JSON.stringify({ '@context': 'https://schema.org', '@graph': ld }).replace(/</g, '\\u003c')))
    for (const a of added) {
      a.setAttribute('data-page-head', '')
      document.head.appendChild(a)
    }
    return () => {
      for (const a of added) a.remove()
      // Rückwärts: Der Nachbar eines Elements ist dann schon wieder an seinem Platz
      for (const r of [...removed].reverse()) document.head.insertBefore(r.node, r.next && r.next.parentNode === document.head ? r.next : null)
    }
    // key fasst alle Angaben zusammen; jsonLd wird bei gleichem key nicht neu gebaut
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
}
