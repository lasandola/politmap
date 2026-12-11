import { useEffect, useState } from 'react'
import type { Lang } from '../data/types'
import { isLang } from '../i18n'

// Adressschema (mit dem Bau-Thread vereinbart):
//   /{lang}/{rat}/{zeitraum}/            Bilanz, z. B. /de/nr/5216/, später /de/nr/leg52/, /de/nr/all/
//   /{lang}/{rat}/{zeitraum}/votes/      Liste der Abstimmungen einer Session
//   /{lang}/{rat}/{zeitraum}/votes/{id}/ eine Abstimmung im Detail (ID der Parlamentsdienste)
//   /{lang}/{rat}/{zeitraum}/workshop/   Werkstatt: alle Kennzahlen für Fachleute (neue Vision)
//   /{lang}/{rat}/{zeitraum}/group/{code}/ eine Fraktion: mit wem sie stimmte (Vision PR 4), Code klein, z. B. m-e
//   /{lang}/                             Startseite
//   /{lang}/method/, /data/, /about/     Begleitseiten
//   /{lang}/strategy/                    Angebot (vorher Strategie)
// Pfade statt Query-Parameter, damit jede Ansicht eine eigene, teilbare Seite ist.

export type CouncilSlug = 'nr' | 'sr'
export type Section = 'votes' | 'method' | 'data' | 'about' | 'strategy'

export type Route =
  | { page: 'home'; lang: Lang | null }
  | { page: 'report'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'votes'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'vote'; lang: Lang; council: CouncilSlug; scope: string; voteId: string }
  | { page: 'workshop'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'group'; lang: Lang; council: CouncilSlug; scope: string; group: string }
  | { page: 'later'; lang: Lang; section: Section; council?: CouncilSlug; scope?: string }
  | { page: 'notFound'; lang: Lang }

const base = import.meta.env.BASE_URL

export function parseRoute(pathname: string): Route {
  const rel = pathname.startsWith(base) ? pathname.slice(base.length) : pathname.replace(/^\//, '')
  const parts = rel.split('/').filter(Boolean)
  const [l, a, b, c, d] = parts
  if (!isLang(l)) return parts.length === 0 ? { page: 'home', lang: null } : { page: 'notFound', lang: 'de' }
  const lang = l
  if (!a) return { page: 'home', lang }
  if (a === 'method' || a === 'data' || a === 'about' || a === 'strategy') {
    return parts.length === 2 ? { page: 'later', lang, section: a } : { page: 'notFound', lang }
  }
  if ((a === 'nr' || a === 'sr') && b && /^(\d{4}|leg\d{2}|all)$/.test(b)) {
    if (!c) return { page: 'report', lang, council: a, scope: b }
    if (c === 'votes' && parts.length === 4) return { page: 'votes', lang, council: a, scope: b }
    if (c === 'workshop' && parts.length === 4) return { page: 'workshop', lang, council: a, scope: b }
    if (c === 'votes' && parts.length === 5 && /^\d+$/.test(d)) return { page: 'vote', lang, council: a, scope: b, voteId: d }
    if (c === 'group' && parts.length === 5 && /^[a-z-]{1,8}$/.test(d)) return { page: 'group', lang, council: a, scope: b, group: d }
  }
  return { page: 'notFound', lang }
}

export function reportPath(lang: Lang, council: CouncilSlug, scope: string): string {
  return `${base}${lang}/${council}/${scope}/`
}

export function sectionPath(lang: Lang, section: Section, council?: CouncilSlug, scope?: string): string {
  if (section === 'votes' && council && scope) return `${base}${lang}/${council}/${scope}/votes/`
  return `${base}${lang}/${section}/`
}

export function workshopPath(lang: Lang, council: CouncilSlug, scope: string): string {
  return `${base}${lang}/${council}/${scope}/workshop/`
}

export function groupPath(lang: Lang, council: CouncilSlug, scope: string, code: string): string {
  return `${base}${lang}/${council}/${scope}/group/${code.toLowerCase()}/`
}

export function votePath(lang: Lang, council: CouncilSlug, scope: string, voteId: string): string {
  return `${base}${lang}/${council}/${scope}/votes/${voteId}/`
}

// Gleiche Seite in einer anderen Sprache
export function withLang(pathname: string, lang: Lang): string {
  const rel = pathname.startsWith(base) ? pathname.slice(base.length) : pathname.replace(/^\//, '')
  const parts = rel.split('/').filter(Boolean)
  if (isLang(parts[0])) parts[0] = lang
  else parts.unshift(lang)
  return `${base}${parts.join('/')}/`
}

// Session-ID im Export: Rat plus Session-ID der Parlamentsdienste, z. B. nr-5216
export function sessionId(council: CouncilSlug, scope: string): string {
  return `${council}-${scope}`
}

export function splitSessionId(id: string): { council: CouncilSlug; scope: string } {
  const [council, scope] = id.split('-')
  return { council: council === 'sr' ? 'sr' : 'nr', scope }
}

export const NAV_EVENT = 'monitor:navigate'

export function navigate(href: string, replace = false) {
  const url = new URL(href, location.href)
  // Darstellungsparameter (?theme=, ?embed=) bleiben beim Navigieren erhalten
  if (!url.search && location.search) url.search = location.search
  if (replace) history.replaceState(null, '', url)
  else history.pushState(null, '', url)
  window.dispatchEvent(new Event(NAV_EVENT))
  if (!replace && !url.hash) window.scrollTo(0, 0)
}

export function useLocationPath(): string {
  const [path, setPath] = useState(() => location.pathname)
  useEffect(() => {
    const update = () => setPath(location.pathname)
    window.addEventListener('popstate', update)
    window.addEventListener(NAV_EVENT, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(NAV_EVENT, update)
    }
  }, [])
  return path
}

export function preferredLang(): Lang {
  for (const l of navigator.languages ?? [navigator.language]) {
    const code = l.slice(0, 2).toLowerCase()
    if (isLang(code)) return code
  }
  return 'de'
}
