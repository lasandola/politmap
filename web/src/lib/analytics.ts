// Besuchszählung mit Matomo ohne Cookies (7.12.2026).
//
// Nur aktiv, wenn beim Bau VITE_MATOMO_URL und VITE_MATOMO_SITE_ID gesetzt sind (Deploy). Ohne
// diese Werte lädt die Seite nichts und sendet nichts. Kein Inline-Skript: die CSP erlaubt nur
// den Hash des Theme-Skripts, deshalb lädt dieses Modul matomo.js selbst.
//
// Erfasst werden, wie auf «Über uns» beschrieben: Seitenaufrufe mit Adresse (nur der Pfad, ohne
// Suchparameter wie ?thema=) und Titel, Klicks auf Links zu anderen Websites und auf Downloads.
// Keine Cookies (disableCookies), Do Not Track und Global Privacy Control werden respektiert,
// eingebettete Seiten (?theme=, ?embed= oder in einem iframe) und die Aufnahme-Ansicht der Stories
// (?aufnahme=) zählen nicht. Kein Heartbeat,
// keine Benutzer-ID, keine Formulare, keine eigenen Ereignisse.

type Command = unknown[]
declare global {
  interface Window {
    _paq?: Command[]
  }
  interface Navigator {
    globalPrivacyControl?: boolean
  }
}

function config(): { url: string; site: string } | null {
  const url = import.meta.env.VITE_MATOMO_URL?.trim()
  const site = import.meta.env.VITE_MATOMO_SITE_ID?.trim()
  if (!url || !site || !/^\d+$/.test(site) || !/^https:\/\/[^/?#]+(\/[^?#]*)?$/.test(url)) return null
  return { url: url.endsWith('/') ? url : `${url}/`, site }
}

// In einem Rahmen auf einer anderen Seite? Ein Zugriffsfehler heisst ebenfalls eingebettet.
function framed(): boolean {
  try {
    return window.self !== window.top
  } catch {
    return true
  }
}

// Einbettungen (auch per iframe ohne ?theme=, Supervision BI3) und Besucher, die kein
// Tracking wünschen, laden Matomo gar nicht erst. Exportiert für die Probe (scripts/embed.test.mjs).
export function allowed(): boolean {
  const q = new URLSearchParams(location.search)
  if (q.has('theme') || q.has('embed') || q.has('aufnahme') || framed()) return false
  if (navigator.doNotTrack === '1' || navigator.globalPrivacyControl === true) return false
  return true
}

let state: 'off' | 'on' | null = null
let lastUrl: string | null = null

function start(): boolean {
  if (state) return state === 'on'
  const cfg = config()
  if (!cfg || !allowed()) {
    state = 'off'
    return false
  }
  const paq = (window._paq = window._paq ?? [])
  paq.push(['disableCookies'])
  paq.push(['setDoNotTrack', true])
  paq.push(['setTrackerUrl', `${cfg.url}matomo.php`])
  paq.push(['setSiteId', cfg.site])
  const s = document.createElement('script')
  s.async = true
  s.src = `${cfg.url}matomo.js`
  document.head.appendChild(s)
  state = 'on'
  return true
}

// Ein Seitenaufruf pro Seitenwechsel, erst wenn der Titel der Seite feststeht
export function trackPage(pathname: string, title: string) {
  if (!start()) return
  const url = `${location.origin}${pathname}`
  if (url === lastUrl) return
  const paq = window._paq!
  if (lastUrl) paq.push(['setReferrerUrl', lastUrl])
  paq.push(['setCustomUrl', url])
  paq.push(['setDocumentTitle', title])
  paq.push(['trackPageView'])
  // Links und Downloads der neuen Seite einbeziehen (Matomo-Anleitung für Single-Page-Apps)
  paq.push(['enableLinkTracking'])
  lastUrl = url
}
