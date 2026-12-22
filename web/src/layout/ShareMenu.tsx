import { type FocusEvent, type KeyboardEvent, type SyntheticEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n } from '../i18n'
import { BackIcon, CloseIcon, CodeIcon, ExternalIcon, LinkIcon, QuoteIcon, ShareIcon } from '../icons/ui'
import { standSummary } from '../lib/dataStatus'
import { type EmbedTheme, embedCode, embedHeight, embedSrc, sectionUrl, shortUrl } from '../lib/embed'
import { NAV_EVENT } from '../lib/route'
import { LICENSE, citation, citationText } from '../lib/shareSentence'
import { type ShareContext, useEmbed } from './embedSlot'

// Teilen-Menü (M2.2, Entwurf «Teilen und Einbetten»): der einzige Knopf «Teilen» der Website. Er öffnet ab
// 641 px ein Popover rechts unter dem Knopf, am Handy ein Blatt von unten mit Abdunklung; nie den
// Teilen-Dialog des Geräts. Zeilen: Link kopieren (immer, überall in die Zwischenablage), Satz kopieren
// (nur mit ctx und Satz aus den Daten, mit Stand und Quelle, lib/shareSentence.ts), Einbetten (nur mit ctx:
// Code mit ?embed=<Anker>, lib/embed.ts). Ohne ctx bleibt nur «Link kopieren». Fokus ins Menü und beim
// Schliessen zurück auf den Knopf; Esc, Klick daneben, Seitenwechsel und eine neue Fensterbreite schliessen.
// Nichts bleibt offen, wenn man zurück auf die Seite kommt (Zustand nur im Speicher der Komponente). Reicht
// der Platz unter dem Knopf nicht, klappt das Popover nach oben; waagrecht bleibt es immer im Fenster (GAP
// zum Rand, bei knappem Fenster schmaler). Das Blatt sperrt das Scrollen der Seite. «Kopiert» meldet eine
// eigene Live-Region im Menü (im Story-Betrachter läge die der Seite ausserhalb des modalen Dialogs).
// path: Seite der Adresse, wenn nicht die aktuelle (Story-Karte im Betrachter: Seite ihres Stapels).
// layer: Popover als eigene Schicht (Portal in den umgebenden modalen Dialog, fest zum Fenster), wo der
// Knopf in einem Rahmen mit overflow: hidden sitzt (Story-Betrachter). Tasten, Klicks und Zeiger aus dem
// offenen Menü gehen nicht an umgebende Komponenten (Esc schliesst nur das Menü, Klicks blättern nicht).
// onOpenChange: meldet Öffnen und Schliessen, auch beim Abbau mit offenem Menü (der Betrachter hält das
// Weiterblättern an).

type View = 'menu' | 'quote' | 'embed'
type Copied = 'link' | 'quote' | 'code' | null

const SHEET = '(max-width: 640px)'
const COPIED_MS = 3000
const SAY_MS = 60 // erst leeren, dann setzen: auch dieselbe Meldung wird nochmals vorgelesen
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

interface Props {
  anchor: string
  title: string
  ctx?: ShareContext
  sentence?: string | null
  path?: string
  iconOnly?: boolean
  className?: string
  layer?: boolean
  onOpenChange?: (open: boolean) => void
}

// Ereignis nicht an umgebende Komponenten weitergeben (Portale melden sie sonst über den React-Baum)
const keep = (e: SyntheticEvent) => e.stopPropagation()
const KEEP = { onClick: keep, onPointerDown: keep, onPointerMove: keep, onPointerUp: keep, onPointerCancel: keep }

export function ShareMenu({ anchor, title, ctx, sentence = null, path, iconOnly = false, className, layer = false, onOpenChange }: Props) {
  const { m } = useI18n()
  const embedded = useEmbed() !== null
  const [view, setView] = useState<View | null>(null)
  const [sheet, setSheet] = useState(false)
  const [copied, setCopied] = useState<Copied>(null)
  const [theme, setTheme] = useState<EmbedTheme>('light')
  const [auto, setAuto] = useState(false)
  const [up, setUp] = useState(false) // Popover über dem Knopf statt darunter
  const [layerIn, setLayerIn] = useState<HTMLElement | null>(null) // Ziel des Portals bei layer
  const [said, setSaid] = useState('') // Inhalt der Live-Region im Menü
  const sayTimer = useRef<number | undefined>(undefined)
  const onOpen = useRef(onOpenChange)
  const btn = useRef<HTMLButtonElement>(null)
  const wrap = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const shade = useRef<HTMLDivElement>(null)
  const from = useRef<View | null>(null) // Ansicht, aus der «Zurück» kam: deren Zeile bekommt den Fokus
  const open = view !== null

  const close = (refocus: boolean) => {
    setView(null)
    setCopied(null)
    clearTimeout(sayTimer.current)
    setSaid('')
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

  // Popover: waagrecht rechtsbündig mit dem Knopf (fehlt links der Platz: linksbündig), immer ganz im
  // Fenster (mindestens GAP zum Rand; ist das Fenster schmaler als 400 px plus Ränder, wird das Popover
  // schmaler). Nach oben klappen, wenn es unter dem Knopf nicht ins Fenster passt und oben mehr Platz ist;
  // bei jedem Wechsel der Ansicht neu (die Ansichten sind verschieden hoch). Passt es senkrecht nirgends ganz, rückt die Seite es so weit wie nötig
  // ins Fenster. Als Schicht (layer) steht das Popover fest zum Fenster, sonst liegt es in .shm-wrap.
  useLayoutEffect(() => {
    if (!view || sheet || !box.current || !btn.current) return
    const st = box.current.style
    const vw = document.documentElement.clientWidth // ohne Scrollbalken
    st.maxWidth = `${vw - 2 * GAP}px` // vor dem Messen: die Breite ändert die Höhe
    const w = box.current.offsetWidth
    const h = box.current.offsetHeight + GAP
    const r = btn.current.getBoundingClientRect()
    const below = window.innerHeight - r.bottom
    const above = r.top - (layer ? 0 : headerHeight())
    const next = h > below && above > below
    if (next !== up) return setUp(next)
    // rechtsbündig mit dem Knopf; reicht der Platz links nicht, linksbündig; immer mit GAP zum Fensterrand
    const left = Math.max(GAP, Math.min(r.right - w >= GAP ? r.right - w : r.left, vw - w - GAP))
    st.right = 'auto'
    if (layer) {
      st.left = `${left}px`
      st.top = next ? 'auto' : `${r.bottom + GAP / 2}px`
      st.bottom = next ? `${window.innerHeight - r.top + GAP / 2}px` : 'auto'
    } else {
      st.left = `${left - (wrap.current?.getBoundingClientRect().left ?? 0)}px`
      if (h > (next ? above : below)) box.current.scrollIntoView({ block: 'nearest' })
    }
  }, [view, sheet, up, layer])

  // Öffnen und Schliessen melden (Story-Betrachter: Weiterblättern ruht, solange das Menü offen ist), auch
  // beim Abbau mit offenem Menü. Gemeldet wird nur der Wechsel; das Schliessen geht an dieselbe Funktion wie
  // das Öffnen (Story-Betrachter: nur die aktive Karte bekommt eine).
  useEffect(() => {
    onOpen.current = onOpenChange
  })
  useEffect(() => {
    if (!open) return
    const report = onOpen.current
    report?.(true)
    return () => report?.(false)
  }, [open])

  // Ansage der Live-Region nicht nach dem Abbau setzen
  useEffect(() => () => clearTimeout(sayTimer.current), [])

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

  // Esc, Klick daneben, Seitenwechsel, Zurück-Navigieren und eine neue Fensterbreite schliessen (die Lage des
  // Popovers gilt nur für die Breite beim Öffnen; eine neue Höhe allein, etwa die Adressleiste am Handy, nicht)
  useEffect(() => {
    if (!open) return
    const width = window.innerWidth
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
    const onResize = () => {
      if (window.innerWidth === width) return
      close(!!box.current?.contains(document.activeElement))
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onDown)
    window.addEventListener('popstate', onLeave)
    window.addEventListener(NAV_EVENT, onLeave)
    window.addEventListener('pagehide', onLeave)
    window.addEventListener('resize', onResize)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onDown)
      window.removeEventListener('popstate', onLeave)
      window.removeEventListener(NAV_EVENT, onLeave)
      window.removeEventListener('pagehide', onLeave)
      window.removeEventListener('resize', onResize)
    }
    // close ändert sich nicht in der Wirkung
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (embedded) return null

  const page = path ?? location.pathname
  const url = sectionUrl(location.origin, page, anchor)
  const host = location.host

  const toggle = () => {
    if (open) return close(false)
    setSheet(typeof matchMedia === 'function' && matchMedia(SHEET).matches)
    setUp(false)
    setLayerIn(layer ? (btn.current?.closest<HTMLElement>('[aria-modal="true"]') ?? document.body) : null)
    from.current = null
    setView('menu')
  }

  // Meldung in der Live-Region des Menüs
  const say = (text: string) => {
    clearTimeout(sayTimer.current)
    setSaid('')
    sayTimer.current = window.setTimeout(() => setSaid(text), SAY_MS)
  }

  // Link immer in die Zwischenablage, am Handy wie am Desktop (kein Teilen-Dialog des Geräts)
  const onLink = async () => {
    if (await copy(url)) {
      setCopied('link')
      say(m.shareMenu.linkCopied)
    } else say(m.shareMenu.copyFailed)
  }

  // Stand im Zitat immer mit Jahr: der Satz wird ohne die Seite weitergereicht
  const stand = ctx && sentence ? standSummary(ctx.heads, m, true) : null
  const cite = ctx && sentence && stand ? citation(sentence, { councils: ctx.councils, period: ctx.period, provisional: stand.provisional, stand: stand.line, source: ctx.source, url, host }, m) : null
  const src = embedSrc(location.origin, page, anchor, theme)
  const code = ctx ? embedCode({ src, title: m.shareMenu.frameTitle(title, ctx.period, host), height: embedHeight(ctx.page, anchor), auto, origin: location.origin }) : ''

  const onCopy = async (what: 'quote' | 'code', text: string) => {
    if (await copy(text)) {
      setCopied(what)
      say(m.shareMenu.copied)
    } else say(m.shareMenu.copyFailed)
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
  // Popover: verlässt der Fokus Knopf und Menü, schliesst es (als Schicht liegt das Menü ausserhalb von wrap).
  // Menü und Blatt sind selbst fokussierbar (tabIndex -1): Ein Klick auf Text darin hält den Fokus im Menü,
  // statt ihn an einen fokussierbaren Rahmen darum (Story-Betrachter) abzugeben.
  const onBlur = (e: FocusEvent<HTMLDivElement>) => {
    if (sheet) return
    const next = e.relatedTarget as Node | null
    if (next && !wrap.current?.contains(next) && !box.current?.contains(next)) close(false)
  }
  // Offen: Esc schliesst nur das Menü; andere Tasten aus Knopf und Menü gehen nicht an die Umgebung
  // (Story-Betrachter: Pfeile blättern nicht, Leertaste hält nicht an). Tab bleibt frei: die Fokusfalle
  // eines umgebenden Dialogs gilt weiter, das Blatt hat seine eigene (onKeyDown oben).
  const onWrapKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!open || e.key === 'Tab') return
    e.stopPropagation()
    if (e.key !== 'Escape') return
    e.preventDefault()
    close(true)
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
          <LinkIcon />
          <span>
            <strong>{m.shareMenu.link}</strong>
            <span className={copied === 'link' ? 'ok' : undefined}>{copied === 'link' ? m.shareMenu.linkCopied : shortUrl(url)}</span>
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
        {ctx && (
          <button type="button" className="shm-item" data-row="embed" onClick={() => go('embed')}>
            <CodeIcon />
            <span>
              <strong>{m.shareMenu.embed}</strong>
              <span>{m.shareMenu.embedSub}</span>
            </span>
          </button>
        )}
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
    ) : view === 'embed' && ctx ? (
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

  // Live-Region im Menü selbst: auch im modalen Story-Betrachter hörbar, bleibt beim Wechsel der Ansicht
  const status = (
    <div className="visually-hidden" role="status" aria-live="polite">
      {said}
    </div>
  )

  const pop = (
    <div className={`shm${up ? ' up' : ''}${layer ? ' layer' : ''}`} role="dialog" aria-label={m.share.aria(title)} ref={box} tabIndex={-1} {...KEEP}>
      {content}
      {status}
    </div>
  )

  return (
    <div className="shm-wrap" ref={wrap} onBlur={onBlur} onKeyDown={onWrapKey}>
      <button
        ref={btn}
        type="button"
        className={className ?? `btn-share${iconOnly ? ' icon-only' : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={m.share.aria(title)}
        title={iconOnly ? m.share.label : undefined}
        onClick={toggle}
      >
        <ShareIcon />
        {!iconOnly && <span aria-hidden="true">{m.share.label}</span>}
      </button>
      {open && !sheet && (layer ? createPortal(pop, layerIn ?? document.body) : pop)}
      {open &&
        sheet &&
        createPortal(
          <>
            {/* mousedown ohne Standard: der Fokus springt nicht auf die Seite, bevor er zum Knopf zurückgeht */}
            <div className="shm-shade" aria-hidden="true" ref={shade} {...KEEP} onMouseDown={(e) => e.preventDefault()} onClick={(e) => (e.stopPropagation(), close(true))} />
            <div className="shm-sheet" role="dialog" aria-modal="true" aria-label={m.share.aria(title)} ref={box} tabIndex={-1} onKeyDown={onKeyDown} {...KEEP}>
              <div className="shm-grip" aria-hidden="true" />
              {content}
              {status}
            </div>
          </>,
          document.body,
        )}
    </div>
  )
}
