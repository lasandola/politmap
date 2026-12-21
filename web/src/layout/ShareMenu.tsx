import { type FocusEvent, type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n } from '../i18n'
import { BackIcon, CloseIcon, CodeIcon, ExternalIcon, LinkIcon, QuoteIcon, ShareIcon } from '../icons/ui'
import { standSummary } from '../lib/dataStatus'
import { type EmbedTheme, embedCode, embedHeight, embedSrc, sectionUrl, shortUrl } from '../lib/embed'
import { announce } from '../lib/glide'
import { NAV_EVENT } from '../lib/route'
import { LICENSE, citation, citationText } from '../lib/shareSentence'
import { type ShareContext, useEmbed } from './embedSlot'

// Teilen-Menü (M2.2, Entwurf «Teilen und Einbetten»): derselbe Knopf «Teilen» wie layout/ShareButton.tsx,
// er öffnet ab 641 px ein Popover rechts unter dem Knopf, am Handy ein Blatt von unten mit Abdunklung.
// Drei Zeilen: Link kopieren (am Handy mit Web Share: Link teilen), Satz kopieren (Satz aus den Daten mit
// Stand und Quelle, lib/shareSentence.ts), Einbetten (Code mit ?embed=<Anker>, lib/embed.ts). Fokus ins
// Menü und beim Schliessen zurück auf den Knopf; Esc, Klick daneben und Seitenwechsel schliessen. Nichts
// bleibt offen, wenn man zurück auf die Seite kommt (Zustand nur im Speicher der Komponente). Reicht der
// Platz unter dem Knopf nicht, klappt das Popover nach oben; das Blatt sperrt das Scrollen der Seite.

type View = 'menu' | 'quote' | 'embed'
type Copied = 'link' | 'quote' | 'code' | null

const SHEET = '(max-width: 640px)'
const COPIED_MS = 3000
const FOCUSABLE = 'button:not([disabled]), a[href], input:not([disabled]), pre[tabindex]'
const GAP = 16 // Abstand des Popovers zum Knopf (8 px, styles.css .shm) und zum Fensterrand

// Höhe des klebenden Kopfs (oben kein Platz für das Popover darunter)
const headerHeight = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h')) || 0

async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

export function ShareMenu({ anchor, title, ctx, sentence }: { anchor: string; title: string; ctx: ShareContext; sentence: string | null }) {
  const { m } = useI18n()
  const embedded = useEmbed() !== null
  const [view, setView] = useState<View | null>(null)
  const [sheet, setSheet] = useState(false)
  const [copied, setCopied] = useState<Copied>(null)
  const [theme, setTheme] = useState<EmbedTheme>('light')
  const [auto, setAuto] = useState(false)
  const [up, setUp] = useState(false) // Popover über dem Knopf statt darunter
  const btn = useRef<HTMLButtonElement>(null)
  const wrap = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const shade = useRef<HTMLDivElement>(null)
  const from = useRef<View | null>(null) // Ansicht, aus der «Zurück» kam: deren Zeile bekommt den Fokus
  const open = view !== null

  const close = (refocus: boolean) => {
    setView(null)
    setCopied(null)
    if (refocus) btn.current?.focus({ preventScroll: true })
  }
  const go = (v: View) => {
    from.current = view
    setView(v)
    setCopied(null)
  }

  // Fokus beim Öffnen und bei jedem Wechsel der Ansicht: erste Zeile bzw. «Zurück»; zurück im Menü die Zeile
  useEffect(() => {
    if (!view || !box.current) return
    const target = view === 'menu' && from.current && from.current !== 'menu' ? box.current.querySelector<HTMLElement>(`[data-row="${from.current}"]`) : null
    ;(target ?? box.current.querySelector<HTMLElement>(view === 'menu' ? '.shm-item' : '.shm-back'))?.focus({ preventScroll: true })
  }, [view])

  // Popover: nach oben klappen, wenn es unter dem Knopf nicht ins Fenster passt und oben mehr Platz ist;
  // bei jedem Wechsel der Ansicht neu (die Ansichten sind verschieden hoch). Passt es nirgends ganz, rückt
  // die Seite es so weit wie nötig ins Fenster.
  useLayoutEffect(() => {
    if (!view || sheet || !box.current || !btn.current) return
    const h = box.current.offsetHeight + GAP
    const r = btn.current.getBoundingClientRect()
    const below = window.innerHeight - r.bottom
    const above = r.top - headerHeight()
    const next = h > below && above > below
    if (next !== up) return setUp(next)
    if (h > (next ? above : below)) box.current.scrollIntoView({ block: 'nearest' })
  }, [view, sheet, up])

  // Blatt am Handy ist modal: Die Seite dahinter scrollt nicht mit (beim Schliessen wieder frei)
  useEffect(() => {
    if (!open || !sheet) return
    const root = document.documentElement
    root.classList.add('shm-lock')
    return () => root.classList.remove('shm-lock')
  }, [open, sheet])

  // «Kopiert» nach einer Weile zurücksetzen
  useEffect(() => {
    if (!copied) return
    const t = window.setTimeout(() => setCopied(null), COPIED_MS)
    return () => clearTimeout(t)
  }, [copied])

  // Esc, Klick daneben, Seitenwechsel und Zurück-Navigieren schliessen
  useEffect(() => {
    if (!open) return
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      close(true)
    }
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node
      // Die Abdunklung schliesst selbst (beim Klick, Fokus zurück auf den Knopf); beim Popover bleibt der
      // Fokus, wo man klickte
      if (wrap.current?.contains(t) || box.current?.contains(t) || shade.current?.contains(t)) return
      close(false)
    }
    const onLeave = () => close(false)
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onDown)
    window.addEventListener('popstate', onLeave)
    window.addEventListener(NAV_EVENT, onLeave)
    window.addEventListener('pagehide', onLeave)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onDown)
      window.removeEventListener('popstate', onLeave)
      window.removeEventListener(NAV_EVENT, onLeave)
      window.removeEventListener('pagehide', onLeave)
    }
    // close ändert sich nicht in der Wirkung
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (embedded) return null

  const url = sectionUrl(location.origin, location.pathname, anchor)
  const host = location.host
  const canShare = sheet && typeof navigator.share === 'function'

  const toggle = () => {
    if (open) return close(false)
    setSheet(typeof matchMedia === 'function' && matchMedia(SHEET).matches)
    setUp(false)
    from.current = null
    setView('menu')
  }

  const onLink = async () => {
    if (canShare) {
      try {
        await navigator.share({ title: `${title} · ${m.brand}`, url })
      } catch {
        // abgebrochen: nichts weiter
      }
      return
    }
    if (await copy(url)) {
      setCopied('link')
      announce(m.shareMenu.linkCopied)
    } else announce(m.shareMenu.copyFailed)
  }

  // Stand im Zitat immer mit Jahr: der Satz wird ohne die Seite weitergereicht
  const { provisional, line } = standSummary(ctx.heads, m, true)
  const cite = sentence ? citation(sentence, { councils: ctx.councils, period: ctx.period, provisional, stand: line, source: ctx.source, url, host }, m) : null
  const src = embedSrc(location.origin, location.pathname, anchor, theme)
  const code = embedCode({ src, title: m.shareMenu.frameTitle(title, ctx.period, host), height: embedHeight(ctx.page, anchor), auto, origin: location.origin })

  const onCopy = async (what: 'quote' | 'code', text: string) => {
    if (await copy(text)) {
      setCopied(what)
      announce(m.shareMenu.copied)
    } else announce(m.shareMenu.copyFailed)
  }

  // Am Handy ist das Blatt modal: Tab bleibt darin
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!sheet || e.key !== 'Tab' || !box.current) return
    const items = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
    if (!items.length) return
    const first = items[0]
    const last = items[items.length - 1]
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault()
      last.focus()
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault()
      first.focus()
    }
  }
  // Popover: verlässt der Fokus Knopf und Menü, schliesst es
  const onBlur = (e: FocusEvent<HTMLDivElement>) => {
    if (sheet) return
    const next = e.relatedTarget as Node | null
    if (next && !wrap.current?.contains(next)) close(false)
  }

  const back = (
    <div className="shm-head">
      <button type="button" className="shm-back" onClick={() => go('menu')}>
        <BackIcon />
        {m.shareMenu.back}
      </button>
    </div>
  )

  const content =
    view === 'menu' ? (
      <>
        <div className="shm-title">
          <span>{m.share.aria(title)}</span>
          <button type="button" className="shm-x" aria-label={m.shareMenu.close} onClick={() => close(true)}>
            <CloseIcon />
          </button>
        </div>
        <button type="button" className="shm-item" data-row="link" onClick={onLink}>
          {canShare ? <ShareIcon /> : <LinkIcon />}
          <span>
            <strong>{canShare ? m.shareMenu.linkShare : m.shareMenu.link}</strong>
            <span className={copied === 'link' ? 'ok' : undefined}>{canShare ? m.shareMenu.linkShareSub : copied === 'link' ? m.shareMenu.linkCopied : shortUrl(url)}</span>
          </span>
        </button>
        {cite && (
          <button type="button" className="shm-item" data-row="quote" onClick={() => go('quote')}>
            <QuoteIcon />
            <span>
              <strong>{m.shareMenu.quote}</strong>
              <span>{m.shareMenu.quoteSub}</span>
            </span>
          </button>
        )}
        <button type="button" className="shm-item" data-row="embed" onClick={() => go('embed')}>
          <CodeIcon />
          <span>
            <strong>{m.shareMenu.embed}</strong>
            <span>{m.shareMenu.embedSub}</span>
          </span>
        </button>
      </>
    ) : view === 'quote' && cite ? (
      <>
        {back}
        <div className="shm-body">
          <p className="shm-lbl">{m.shareMenu.quote}</p>
          <p className="shm-quote">
            {cite.quote}
            <small>{cite.source}</small>
          </p>
          <div className="shm-acts">
            <button type="button" className="shm-btn" onClick={() => onCopy('quote', citationText(cite))}>
              {copied === 'quote' ? m.shareMenu.copied : m.shareMenu.quote}
            </button>
          </div>
          <p className="shm-note">{m.shareMenu.quoteNote(LICENSE)}</p>
        </div>
      </>
    ) : view === 'embed' ? (
      <>
        {back}
        <div className="shm-body">
          <p className="shm-lbl">{m.shareMenu.embed}</p>
          <div className="shm-seg" role="group" aria-label={m.shareMenu.themeLabel}>
            {(['light', 'dark', 'auto'] as const).map((t) => (
              <button key={t} type="button" aria-pressed={theme === t} onClick={() => (setTheme(t), setCopied(null))}>
                {m.shareMenu.theme[t]}
              </button>
            ))}
          </div>
          <pre className="shm-code" role="region" aria-label={m.shareMenu.codeLabel} tabIndex={0}>
            {code}
          </pre>
          <label className="shm-check">
            <input type="checkbox" checked={auto} onChange={() => (setAuto(!auto), setCopied(null))} />
            <span>
              {m.shareMenu.autoHeight}
              <small>{m.shareMenu.autoHeightSub(host)}</small>
            </span>
          </label>
          <div className="shm-acts">
            <button type="button" className="shm-btn" onClick={() => onCopy('code', code)}>
              {copied === 'code' ? m.shareMenu.copied : m.shareMenu.copyCode}
            </button>
            <a className="shm-more" href={src} target="_blank" rel="noopener">
              {m.shareMenu.preview}
              <ExternalIcon />
              <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
            </a>
          </div>
          <p className="shm-note">{m.shareMenu.embedNote[ctx.note]}</p>
        </div>
      </>
    ) : null

  return (
    <div className="shm-wrap" ref={wrap} onBlur={onBlur}>
      <button ref={btn} type="button" className="btn-share" aria-haspopup="dialog" aria-expanded={open} aria-label={m.share.aria(title)} onClick={toggle}>
        <ShareIcon />
        <span aria-hidden="true">{m.share.label}</span>
      </button>
      {open && !sheet && (
        <div className={`shm${up ? ' up' : ''}`} role="dialog" aria-label={m.share.aria(title)} ref={box}>
          {content}
        </div>
      )}
      {open &&
        sheet &&
        createPortal(
          <>
            {/* mousedown ohne Standard: der Fokus springt nicht auf die Seite, bevor er zum Knopf zurückgeht */}
            <div className="shm-shade" aria-hidden="true" ref={shade} onMouseDown={(e) => e.preventDefault()} onClick={() => close(true)} />
            <div className="shm-sheet" role="dialog" aria-modal="true" aria-label={m.share.aria(title)} ref={box} onKeyDown={onKeyDown}>
              <div className="shm-grip" aria-hidden="true" />
              {content}
            </div>
          </>,
          document.body,
        )}
    </div>
  )
}
