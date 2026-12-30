import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import type { Lang } from '../data/types'
import { pushEntry, replaceEntry } from './keep.ts'
import { canTransition, withViewTransition } from './motion.ts'
import { settleHead } from './useBrandBox.ts'

// Adressschema (mit dem Bau-Thread vereinbart):
//   /{lang}/{rat}/{zeitraum}/            Bilanz, z. B. /de/nr/5216/, später /de/nr/leg52/, /de/nr/all/
//   /{lang}/{rat}/{zeitraum}/votes/      Liste der Abstimmungen einer Session
//   /{lang}/{rat}/{zeitraum}/votes/{id}/ eine Abstimmung im Detail (ID der Parlamentsdienste)
//   /{lang}/{rat}/{zeitraum}/workshop/   Werkstatt: alle Kennzahlen für Fachleute (neue Vision)
//   /{lang}/{rat}/{zeitraum}/group/{code}/ eine Fraktion: mit wem sie stimmte (Vision PR 4), Code klein, z. B. m-e
//   /{lang}/{sessionId}/                 Session beider Räte, z. B. /de/5216/ (11.12.2026)
//   /{lang}/{sessionId}/businesses/      Geschäfte der Session beider Räte, Pfadwort
//                                        wie die übrigen Pfade in allen Sprachen gleich (business, votes)
//   /{lang}/{sessionId}/stories/{folge}/ Session-Stories: alle Clips einer Folge untereinander, ohne
//                                        JavaScript Ziel der Poster; folge = Tag (2026-12-10), Woche (week-2)
//                                        oder sofar (Session)
//   /{lang}/leg{n}/                      Legislatur beider Räte, z. B. /de/leg52/ (12.12.2026)
//   /{lang}/leg{n}/businesses/           Geschäfte der Legislatur beider Räte, nach Session gegliedert
//   /{lang}/business/{businessId}/       ein Geschäft über Räte und Sessionen, z. B. /de/business/20260041/
//   /{lang}/                             Startseite
//   /{lang}/method/, /data/, /about/     Begleitseiten
//   /{lang}/strategy/                    Angebot (vorher Strategie)
//   /{lang}/privacy/                     Datenschutz (eigene Seite seit 16.12.2026, vorher Über uns #privacy)
// Pfade statt Query-Parameter, damit jede Ansicht eine eigene, teilbare Seite ist.

export type CouncilSlug = 'nr' | 'sr'
export type Section = 'votes' | 'method' | 'data' | 'about' | 'strategy' | 'privacy'

export type Route =
  | { page: 'home'; lang: Lang | null }
  | { page: 'report'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'votes'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'vote'; lang: Lang; council: CouncilSlug; scope: string; voteId: string }
  | { page: 'workshop'; lang: Lang; council: CouncilSlug; scope: string }
  | { page: 'group'; lang: Lang; council: CouncilSlug; scope: string; group: string }
  | { page: 'session'; lang: Lang; sessionId: string }
  | { page: 'stories'; lang: Lang; sessionId: string; stack: string }
  | { page: 'businesses'; lang: Lang; sessionId: string }
  | { page: 'legislatureBoth'; lang: Lang; legislature: string }
  | { page: 'legBusinesses'; lang: Lang; legislature: string }
  | { page: 'business'; lang: Lang; businessId: string }
  | { page: 'later'; lang: Lang; section: Section; council?: CouncilSlug; scope?: string }
  | { page: 'notFound'; lang: Lang }

// Ohne Vite (Node-Tests, scripts/route.test.mjs) gilt die Wurzel
const base: string = import.meta.env?.BASE_URL ?? '/'

// Kennung einer Folge der Session-Stories in der Adresse (wie stacks[].id im Export); dasselbe Muster in
// web/seo.ts und scripts/prerender.mjs
export const STORY_STACK = /^(\d{4}-\d{2}-\d{2}|week-[1-9]\d?|sofar)$/

// Wie LANGS in i18n, hier ohne die Texte zu laden (route.ts läuft auch in den Node-Tests)
function isLang(x: string | undefined): x is Lang {
  return x === 'de' || x === 'fr' || x === 'it'
}

export function parseRoute(pathname: string): Route {
  const rel = pathname.startsWith(base) ? pathname.slice(base.length) : pathname.replace(/^\//, '')
  const parts = rel.split('/').filter(Boolean)
  const [l, a, b, c, d] = parts
  if (!isLang(l)) return parts.length === 0 ? { page: 'home', lang: null } : { page: 'notFound', lang: 'de' }
  const lang = l
  if (!a) return { page: 'home', lang }
  if (a === 'method' || a === 'data' || a === 'about' || a === 'strategy' || a === 'privacy') {
    return parts.length === 2 ? { page: 'later', lang, section: a } : { page: 'notFound', lang }
  }
  if (/^\d{4}$/.test(a) && parts.length === 2) return { page: 'session', lang, sessionId: a }
  if (/^\d{4}$/.test(a) && b === 'businesses' && parts.length === 3) return { page: 'businesses', lang, sessionId: a }
  if (/^\d{4}$/.test(a) && b === 'stories' && parts.length === 4 && STORY_STACK.test(c))
    return { page: 'stories', lang, sessionId: a, stack: c }
  if (/^leg\d{2}$/.test(a) && parts.length === 2) return { page: 'legislatureBoth', lang, legislature: a.slice(3) }
  if (/^leg\d{2}$/.test(a) && b === 'businesses' && parts.length === 3) return { page: 'legBusinesses', lang, legislature: a.slice(3) }
  if (a === 'business' && parts.length === 3 && /^[1-9]\d{0,11}$/.test(b)) return { page: 'business', lang, businessId: b }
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

// Startseite einer Sprache
export function homePath(lang: Lang): string {
  return `${base}${lang}/`
}

// Session beider Räte, Ziel von «Bilanz» im Kopf und von a.home-cta (11.12.2026)
export function sessionPagePath(lang: Lang, scope: string | number): string {
  return `${base}${lang}/${scope}/`
}

// Geschäfte der Session beider Räte, Ziel von «Geschäfte» im Kopf
export function sessionBusinessesPath(lang: Lang, sessionId: string | number): string {
  return `${base}${lang}/${sessionId}/businesses/`
}

// Folge der Session-Stories (Tag, Woche, Session): Seite mit allen Clips, Ziel der Poster ohne JavaScript
export function storiesPath(lang: Lang, sessionId: string | number, stack: string): string {
  return `${base}${lang}/${sessionId}/stories/${stack}/`
}

// Legislatur beider Räte (12.12.2026), Ziel von «Legislatur» im Auswahlband der Session-Seite
export function legislaturePagePath(lang: Lang, legislature: string | number): string {
  return `${base}${lang}/leg${legislature}/`
}

// Geschäfte der Legislatur beider Räte, nach Session gegliedert
export function legBusinessesPath(lang: Lang, legislature: string | number): string {
  return `${base}${lang}/leg${legislature}/businesses/`
}

export function businessPath(lang: Lang, businessId: string | number): string {
  return `${base}${lang}/business/${businessId}/`
}

export function sectionPath(lang: Lang, section: Section, council?: CouncilSlug, scope?: string): string {
  if (section === 'votes' && council && scope) return `${base}${lang}/${council}/${scope}/votes/`
  return `${base}${lang}/${section}/`
}

// Liste der Abstimmungen eines Berichts (nr-5216 oder nr-leg52) mit Filter, z. B. «?mehrheit=g.s»
// (lib/voteFilter.ts); ohne Bericht null
export function reportVotesPath(lang: Lang, report: string | null | undefined, search = ''): string | null {
  if (!report) return null
  const [council, scope] = report.split('-')
  if ((council !== 'nr' && council !== 'sr') || !scope) return null
  return `${base}${lang}/${council}/${scope}/votes/${search}`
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

// Parameter, die ein Link ohne eigene mitnimmt: Darstellungsparameter (?theme=, ?embed=) immer; der
// Listenfilter ?q= gehört nur zu seiner Liste (Suche, 12.12.2026) und bleibt nur beim Wechsel der
// Sprache auf derselben Seite, damit Adresse, Anzeige und noindex übereinstimmen. Ebenso die
// Reihenfolge ?order= der Sessionsliste (14.12.2026) und die Filter, mit denen eine Zahl auf ihre
// Abstimmungen führt (lib/voteFilter.ts), dazu der Rückweg einer Story-Karte (?story=) zur Geschäftsseite
// und das gewählte Mehrheitsmuster (?muster=, lib/patterns.ts): seine Nummer bedeutet je Session etwas anderes
const LIST_PARAMS = ['q', 'order', 'mehrheit', 'geschaeft', 'gezaehlt', 'geschlossen', 'lager', 'story', 'muster']
export function carriedSearch(fromPath: string, fromSearch: string, toPath: string): string {
  const keep = new URLSearchParams(fromSearch)
  const samePage = withLang(fromPath, 'de') === withLang(toPath, 'de')
  if (!samePage || parseRoute(fromPath).lang === parseRoute(toPath).lang) {
    for (const k of LIST_PARAMS) keep.delete(k)
  }
  return keep.toString()
}

// Seitentyp für den Seitenwechsel: Begleitseiten zählen je einzeln, sonst die Art der Seite.
// Rat, Session, Zeitraum oder Sprache ändern den Typ nicht.
export function pageKind(pathname: string): string {
  const r = parseRoute(pathname)
  return r.page === 'later' ? `later:${r.section}` : r.page
}

export interface NavigateOptions {
  replace?: boolean // Adresse ersetzen statt neuer Verlaufseintrag (Weiterleitungen), nie mit Übergang
  from?: Element | null // angetipptes Element, das als geteiltes Element mitwandert (Gegenseite: SHARED_TARGET)
  press?: HTMLElement | null // angetippter Link der Navigation: bis zur neuen Seite gedrückt (data-pending)
}

// Was beim Seitenwechsel als eigenes Bild stehen bleibt (docs/ui.md, Bewegung): nur die Tab-Leiste am Handy,
// wenn sie vorher und nachher am selben Ort steht. Kopf und Kapsel Datenstand bekommen keinen Namen: Safari
// zeichnet ein klebendes Element (und Teile darin, ausser der fest stehenden Tab-Leiste) nach dem Übergang
// nicht mehr, wenn es einen trug. Sie stehen trotzdem durchgehend, weil das alte Bild den Streifen des Kopfs
// ausspart (styles.css).
export const KEEP = [['.tabbar', 'site-tabbar']] as const

// Neue Seite fertig: kein Lade-Platzhalter mehr im Inhalt
function bodyReady(): boolean {
  return !document.querySelector('.app-body [aria-busy="true"]')
}

// Ein Bild zeichnen lassen, bevor der Übergang das Bild einfriert: so ist der gedrückte Link zu sehen.
// Spätestens nach PRESS_MS, auch wenn der Browser gerade nicht zeichnet.
const PRESS_MS = 32
let waiting: (() => void) | null = null // bricht einen Wechsel ab, der noch nicht begonnen hat
function afterPaint(run: () => void): () => void {
  let done = false
  const go = () => {
    if (done) return
    done = true
    run()
  }
  const frame = requestAnimationFrame(() => setTimeout(go))
  const timer = setTimeout(go, PRESS_MS)
  return () => {
    done = true
    cancelAnimationFrame(frame)
    clearTimeout(timer)
  }
}

export function navigate(href: string, opts: boolean | NavigateOptions = false) {
  const { replace = false, from: tapped = null, press = null } = typeof opts === 'boolean' ? { replace: opts } : opts
  const url = new URL(href, location.href)
  if (!url.search && location.search) url.search = carriedSearch(location.pathname, location.search, url.pathname)
  // Ein neuer Klick ersetzt einen Wechsel, der noch auf sein Bild wartet: kein Verlaufseintrag dafür
  waiting?.()
  const change = () => {
    // Mit Schlüssel für «Verlauf merken» (lib/keep.ts): pushEntry sichert vorher die Stelle der alten Seite
    if (replace) replaceEntry(null, url)
    else pushEntry(null, url)
    window.dispatchEvent(new Event(NAV_EVENT))
    if (!replace && !url.hash) window.scrollTo(0, 0)
  }
  // Überblenden nur beim Wechsel des Seitentyps; bleibt er gleich (anderer Rat, andere Session, anderer
  // Zeitraum), wechselt die Seite ohne Übergang (dort gleiten später die Marken)
  if (replace || pageKind(location.pathname) === pageKind(url.pathname)) return change()
  // Liegt das angetippte Element unter dem Kopf, wandert es nicht: Sein Bild läge über der Navigation
  const headBottom = document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0
  const from = tapped && tapped.getBoundingClientRect().top >= headBottom ? tapped : null
  const release = () => press?.removeAttribute('data-pending')
  const start = () =>
    withViewTransition(
      () => flushSync(change),
      {
        from,
        keep: KEEP,
        ready: bodyReady,
        // Erst nach dem Kopf lösen: So blendet der gedrückte Zustand aus, während die Auswahl kommt
        settle: () => {
          settleHead()
          release()
        },
      },
    )
  if (!press || !canTransition()) return start()
  press.setAttribute('data-pending', '')
  const stop = afterPaint(() => {
    drop()
    start()
  })
  const drop = () => {
    waiting = null
    window.removeEventListener('popstate', cancel)
  }
  const cancel = () => {
    stop()
    drop()
    release()
  }
  waiting = cancel
  window.addEventListener('popstate', cancel)
}

// Ein Parameter der Adresse als Zustand (z. B. der Listenfilter ?q=): Eingaben schreiben ihn ohne neuen
// Verlaufseintrag in die Adresse, Navigation und Zurück lesen ihn neu, damit Anzeige und Adresse gleich bleiben
export function useSearchParam(name: string): [string, (v: string) => void] {
  const read = () => new URLSearchParams(location.search).get(name) ?? ''
  const [value, setValue] = useState(read)
  useEffect(() => {
    const update = () => setValue(new URLSearchParams(location.search).get(name) ?? '')
    window.addEventListener('popstate', update)
    window.addEventListener(NAV_EVENT, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(NAV_EVENT, update)
    }
  }, [name])
  const set = (v: string) => {
    setValue(v)
    const url = new URL(location.href)
    if (v.trim()) url.searchParams.set(name, v.trim())
    else url.searchParams.delete(name)
    history.replaceState(history.state, '', url)
  }
  return [value, set]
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
