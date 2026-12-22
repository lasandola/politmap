import { type MouseEvent, type ReactNode, createContext, useContext, useEffect, useRef } from 'react'
import { formatFetched, useI18n } from '../i18n'
import { ExternalIcon } from '../icons/ui'
import { standSummary } from '../lib/dataStatus'
import { HEIGHT_MESSAGE } from '../lib/embed'
import { LICENSE } from '../lib/shareSentence'
import { FAILED_ATTR } from '../lib/startup'
import { BrandMark } from './BrandMark'
import type { ShareContext } from './embedSlot'

// Einbettung eines Abschnitts (M2.2, ?embed=<Anker>, lib/embed.ts): Die Seite zeichnet nur diesen
// Abschnitt, ohne Kopf, Fuss, Häppchen, Teilen-Knopf und Tab-Leiste. Darüber eine Zeile mit dem
// Kontext, darunter Wortmarke, Datenstand, Quelle und der Link auf die volle Seite. Alle Links öffnen
// in einem neuen Fenster auf der vollen Seite. In einem Rahmen meldet die Einbettung ihre Höhe an die
// Seite, die sie zeigt (nur diese Meldung, sonst nichts).

interface Slot {
  ctx: ShareContext
  href: string // volle Seite mit Anker
  what?: string // Zusatz unter dem Kontext (Abstimmung: amtlicher Titel)
}
const SlotContext = createContext<Slot | null>(null)

const host = () => location.host

// Zeile mit dem Kontext über dem Titel des Abschnitts («Wintersession 2026 · beide Räte»)
export function EmbedTop() {
  const slot = useContext(SlotContext)
  if (!slot) return null
  return (
    <>
      <p className="emb-kicker">{[slot.ctx.period, slot.ctx.councils].filter(Boolean).join(' · ')}</p>
      {slot.what && <p className="emb-what">{slot.what}</p>}
    </>
  )
}

// Fuss der Einbettung: Wortmarke, Datenstand, Quelle, Link auf die volle Seite
export function EmbedFoot() {
  const { m } = useI18n()
  const slot = useContext(SlotContext)
  if (!slot) return null
  // Stand immer mit Jahr; Quelle wie die Fusszeile der Seite (Pflichtangaben, layout/Footer.tsx)
  const { provisional, line } = standSummary(slot.ctx.heads, m, true)
  const status = slot.ctx.heads.length ? (provisional ? m.status.dataProvisional : m.status.dataFinal) : ''
  const src = slot.ctx.source
  return (
    <footer className="emb-foot">
      <a className="emb-brand" href={slot.href} target="_blank" rel="noopener">
        <BrandMark className="brand-mark" />
        <span>{m.brand}</span>
        <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
      </a>
      <div className="emb-meta">
        {status && <p>{m.shareMenu.embedStand(status, line)}</p>}
        <p>{[src ? m.footer.sourceShort(src.name, formatFetched(src.downloadedAt)) : '', m.shareMenu.embedLicense(LICENSE)].filter(Boolean).join(' ')}</p>
      </div>
      <a className="emb-open" href={slot.href} target="_blank" rel="noopener">
        {m.shareMenu.embedOpen(host())}
        <ExternalIcon size={14} />
        <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
      </a>
    </footer>
  )
}

// Höhe an die Seite melden, die den Rahmen zeigt: beim Laden und bei jeder Grössenänderung. Gemeldet wird
// die Höhe des ganzen Dokuments (body.scrollHeight: Inhalt samt Live-Region und Überhängen; anders als
// documentElement.scrollHeight nie mindestens so hoch wie der Rahmen), damit im Rahmen nichts scrollt und
// er auch wieder kleiner werden kann.
function useReportHeight(el: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const node = el.current
    if (!node || window.self === window.top || typeof ResizeObserver !== 'function') return
    let last = -1
    const send = () => {
      // scrollHeight ist gerundet: dazu die Höhe des Dokuments mit Bruchteilen, aufgerundet
      const height = Math.ceil(Math.max(document.body.scrollHeight, document.documentElement.getBoundingClientRect().height, node.getBoundingClientRect().bottom + window.scrollY))
      if (height === last) return
      last = height
      window.parent.postMessage({ type: HEIGHT_MESSAGE, height }, '*')
    }
    const ro = new ResizeObserver(send)
    ro.observe(node)
    ro.observe(document.body)
    send()
    return () => ro.disconnect()
  }, [el])
}

// Links ohne eigenes Ziel (z. B. Sprung zu einem anderen Abschnitt der Seite) öffnen die volle Seite
// in einem neuen Fenster; layout/Link.tsx setzt das Ziel in der Einbettung schon selbst
function openOutside(e: MouseEvent<HTMLElement>) {
  const a = (e.target as Element).closest?.('a[href]') as HTMLAnchorElement | null
  if (!a || a.target === '_blank' || e.defaultPrevented) return
  e.preventDefault()
  const url = new URL(a.getAttribute('href') ?? '', location.href)
  if (url.origin === location.origin && url.pathname === location.pathname) url.search = ''
  window.open(url.href, '_blank', 'noopener')
}

// Rahmen der Einbettung um genau einen Abschnitt
export function EmbedFrame({ ctx, anchor, what, children }: { ctx: ShareContext; anchor: string; what?: string; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null)
  useReportHeight(ref)
  const href = `${location.origin}${location.pathname}#${anchor}`
  return (
    <SlotContext.Provider value={{ ctx, href, what }}>
      <main className="emb-main" id="main" ref={ref} onClickCapture={openOutside}>
        {children}
      </main>
    </SlotContext.Provider>
  )
}

// Unbekannter Anker oder eine Seite ohne den Abschnitt: kurzer Hinweis statt leerer Fläche
export function EmbedMissing() {
  const { m } = useI18n()
  const ref = useRef<HTMLElement>(null)
  useReportHeight(ref)
  const href = `${location.origin}${location.pathname}`
  return (
    <main className="emb-main emb-missing" id="main" ref={ref}>
      <div className="wrap">
        <p>{m.shareMenu.embedMissing}</p>
        <p>
          <a className="emb-open" href={href} target="_blank" rel="noopener">
            {m.shareMenu.embedMissingLink(host())}
            <ExternalIcon size={14} />
            <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
          </a>
        </p>
      </div>
    </main>
  )
}

// Abschnitt liess sich nicht zeichnen (layout/ErrorBoundary.tsx): gleiche Form, dazu «Seite neu laden».
// Kein Titel und kein Fokus, damit die Seite um den Rahmen nicht springt.
export function EmbedCrash() {
  const { m } = useI18n()
  const ref = useRef<HTMLElement>(null)
  useReportHeight(ref)
  const href = `${location.origin}${location.pathname}`
  return (
    <main className="emb-main emb-missing" id="main" ref={ref} {...{ [FAILED_ATTR]: '' }}>
      <div className="wrap">
        <p>{m.state.crashTitle}</p>
        <p>{m.state.crashText}</p>
        <p className="state-actions">
          <button type="button" className="btn btn-secondary" onClick={() => location.reload()}>
            {m.state.reloadPage}
          </button>
          <a className="emb-open" href={href} target="_blank" rel="noopener">
            {m.shareMenu.embedMissingLink(host())}
            <ExternalIcon size={14} />
            <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
          </a>
        </p>
      </div>
    </main>
  )
}
