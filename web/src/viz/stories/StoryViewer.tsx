import { type CSSProperties, type FocusEvent, type KeyboardEvent, type MouseEvent, type PointerEvent, useEffect, useReducer, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Stories, StoryStack } from '../../data/types'
import { useI18n } from '../../i18n'
import { zurichDay } from '../../lib/schedule'
import { sessionTitle } from '../../lib/sessions'
import { NEIGHBOR_SCALE, STORY_CARD_MS, cardBox, viewCards, neighborX, tapZone, viewerFrame, viewerReducer } from '../../lib/stories'
import { useSwipe } from '../../lib/useSwipe'
import { prefersReducedMotion } from '../../lib/motion'
import { Chevron, StoryCardView } from './StoryCard'
import { dayShort } from './helpers'

// Betrachter der Session-Stories (Tafeln StoriesDesktop, StoriesQuer, StoriesQuerEinordnung; Runde 4).
// Dialog als Portal in document.body (das Vorrendern liest nur #root). Rahmen nach Fenster
// (lib/stories.ts, viewerFrame): Handy Vollbild hoch, Tablet und Desktop hoch 9:16 mit angeschnittenen
// Nachbarn, ab 900 px Breite im Querformat 16:9. Nachbarn 0,86-fach, unscharf, inert und aria-hidden.
// Bedienung: ← → blättern, Leertaste hält an (überall im Dialog), Esc schliesst (Fokus zurück), Wischen, Tippen auf das
// linke oder rechte Drittel, Fortschritt als Knöpfe. Von selbst weiter nach STORY_CARD_MS (Füllen des
// Segments, CSS), nie bei «Bewegung reduzieren» (WCAG 2.2.2: Anhalten-Knopf auf jeder Karte), nicht solange
// Maus oder Fokus auf der Karte liegen oder das Teilen-Menü offen ist. Anfangsfokus auf Anhalten (reduziert: Weiter), nie auf Schliessen.

interface Props {
  stories: Stories
  stack: StoryStack
  done: boolean
  onClose: () => void
}

function useWindowSize() {
  const read = () => ({ w: window.innerWidth, h: window.innerHeight })
  const [size, setSize] = useState(read)
  useEffect(() => {
    const on = () => setSize(read())
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [])
  return size
}

// Fokus auf der aktiven Karte: Anhalten-Knopf, bei «Bewegung reduzieren» Weiter (Pfeil im Fuss oder
// neben der Karte), sonst Zurück und zuletzt der Dialog selbst. Nie zuerst Schliessen: die Leertaste soll anhalten.
function focusDefault(root: HTMLElement | null, reduced: boolean) {
  if (!root) return
  const slot = root.querySelector('.sv-slot.on')
  const sels = reduced
    ? ['.st-arrow.next:not(:disabled)', '.sv-arrow.next:not(:disabled)', '.st-arrow.prev:not(:disabled)', '.sv-arrow.prev:not(:disabled)']
    : ['.play-pause']
  for (const sel of sels) {
    const el = slot?.querySelector<HTMLElement>(sel) ?? root.querySelector<HTMLElement>(`:scope > ${sel}`)
    if (el) return el.focus({ preventScroll: true })
  }
  root.focus({ preventScroll: true })
}

export function StoryViewer({ stories, stack, done, onClose }: Props) {
  const { lang, m } = useI18n()
  const [reduced] = useState(prefersReducedMotion)
  const [today] = useState(() => zurichDay(new Date()))
  // Karten des Stapels samt Schluss (Tafel IG7Schluss)
  const [cards] = useState(() => viewCards(stack))
  const n = cards.length
  const [state, dispatch] = useReducer(viewerReducer, { idx: 0, n, playing: !reduced })
  const box = useRef<HTMLDivElement>(null)
  const downX = useRef<number | null>(null)
  const { w, h } = useWindowSize()
  const frame = viewerFrame(w, h)
  const { cw, ch } = cardBox(frame, w, h)
  const quer = frame === 'landscape' || (frame === 'full' && w > h && h < 600)
  const gap = frame === 'landscape' ? 40 : 24
  const idx = state.idx
  const day = dayShort(stack.date, m)
  const title = sessionTitle(stories, lang, m)

  const go = (d: 1 | -1) => {
    dispatch({ t: d === 1 ? 'next' : 'prev' })
  }
  const swipe = useSwipe({ onSwipe: go, canNext: idx < n - 1, canPrev: idx > 0 })

  // Seite dahinter festhalten, Fokus in den Dialog und beim Schliessen zurück
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    const html = document.documentElement
    const overflow = html.style.overflow
    html.style.overflow = 'hidden'
    focusDefault(box.current, reduced)
    return () => {
      html.style.overflow = overflow
      if (before?.isConnected) before.focus({ preventScroll: true })
    }
  }, [reduced])

  // Weiterblättern ruht, solange die Maus über der aktiven Karte ist (nicht im Vollbild: dort ist sie es
  // immer) oder der Fokus in ihr liegt (ausser auf dem Anhalten-Knopf, der den Lauf selbst steuert); der
  // Zustand «läuft» bleibt dabei erhalten
  // Gemerkt wird die Karte (idx), auf der Maus oder Fokus liegen: beim Blättern gilt es für die neue Karte nicht mehr
  const [hover, setHover] = useState<number | null>(null)
  const [focusIn, setFocusIn] = useState<number | null>(null)
  // Offenes Teilen-Menü hält ebenfalls an (Menü als Schicht oder Blatt ausserhalb der Karte)
  const [menu, setMenu] = useState(false)
  const held = hover === idx || focusIn === idx || menu
  const onFocusCard = (e: FocusEvent<HTMLDivElement>) => setFocusIn((e.target as HTMLElement).closest('.play-pause') ? null : idx)
  const onBlurCard = (e: FocusEvent<HTMLDivElement>) => {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocusIn(null)
  }

  // Zuletzt fokussierter Pfeil im Fuss einer Karte (im Vollbild verschwindet die alte Karte samt Fokus)
  const lastArrow = useRef<'next' | 'prev' | null>(null)
  const onFocusAny = (e: FocusEvent<HTMLDivElement>) => {
    const t = e.target as HTMLElement
    lastArrow.current = t.classList.contains('st-arrow') ? (t.classList.contains('next') ? 'next' : 'prev') : null
  }

  // Fokus verloren (Knopf einer verlassenen Karte jetzt inert oder weg, Pfeil am Ende gesperrt): derselbe
  // Pfeil auf der aktiven Karte, sonst wie beim Öffnen
  useEffect(() => {
    const a = document.activeElement as HTMLElement | null
    if (a && a !== document.body && !a.closest('[inert]') && !(a as HTMLButtonElement).disabled) return
    const dir = lastArrow.current
    const same = dir ? box.current?.querySelector<HTMLButtonElement>(`.sv-slot.on .st-arrow.${dir}:not(:disabled)`) : null
    if (same) same.focus({ preventScroll: true })
    else focusDefault(box.current, reduced)
  }, [idx, reduced])

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    if (e.key === 'Escape') {
      e.preventDefault()
      onClose()
    } else if (e.key === 'ArrowRight') {
      e.preventDefault()
      go(1)
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault()
      go(-1)
    } else if (e.key === ' ') {
      // Leertaste hält an, wo der Fokus auch liegt (auch auf Schliessen und den Pfeilen); nicht auf Links
      // und nicht auf dem Anhalten-Knopf selbst (der schaltet schon, sonst doppelt). Bei «Bewegung reduzieren»
      // gibt es nichts anzuhalten: Knöpfe tun, was sie sagen.
      const t = e.target as HTMLElement
      if (reduced || t.closest('a, .play-pause, .st-topic-more')) return
      e.preventDefault()
      dispatch({ t: 'toggle' })
    } else if (e.key === 'Tab') {
      // Fokus bleibt im Dialog
      const items = [...(box.current?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href]') ?? [])].filter((el) => !el.closest('[inert]') && el.tabIndex >= 0)
      if (!items.length) return
      const first = items[0]
      const end = items[items.length - 1]
      if (e.shiftKey && (document.activeElement === first || document.activeElement === box.current)) {
        e.preventDefault()
        end.focus()
      } else if (!e.shiftKey && document.activeElement === end) {
        e.preventDefault()
        first.focus()
      }
    }
  }

  // Tippen auf das linke oder rechte Drittel der Karte, nicht auf Links und Knöpfe und nicht nach Wischen
  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    downX.current = e.clientX
    swipe.handlers.onPointerDown(e)
  }
  const onClick = (e: MouseEvent<HTMLDivElement>) => {
    const t = e.target as HTMLElement
    if (t.closest('a, button')) return
    if (downX.current != null && Math.abs(e.clientX - downX.current) > 10) return
    const r = e.currentTarget.getBoundingClientRect()
    const z = tapZone(e.clientX - r.left, r.width)
    if (z) go(z)
  }

  const shown = frame === 'full' ? [idx] : [idx - 2, idx - 1, idx, idx + 1, idx + 2].filter((i) => i >= 0 && i < n)
  const rootStyle = { '--cw': `${cw}px`, '--ch': `${ch}px`, '--st-ms': `${STORY_CARD_MS}ms` } as CSSProperties

  return createPortal(
    <div
      className={`sv sv-${frame}${reduced ? ' sv-still' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={`${m.stories.title}, ${day}`}
      ref={box}
      tabIndex={-1}
      onKeyDown={onKey}
      onFocus={onFocusAny}
      lang={lang}
      style={rootStyle}
    >
      {frame !== 'full' && (
        <p className="sv-step" aria-hidden="true">
          {m.stories.step(title, day, idx + 1, n)}
        </p>
      )}
      <div className="sv-stage">
        {shown.map((i) => {
          const k = i - idx
          const active = k === 0
          const x = neighborX(k, cw, gap) + (active ? swipe.offset : 0)
          const style = {
            width: cw,
            height: ch,
            transform: `translate(-50%, -50%) translateX(${x}px) scale(${active ? 1 : NEIGHBOR_SCALE})`,
          } as CSSProperties
          return (
            <div
              key={i}
              className={`sv-slot${active ? ' on' : ' nb'}${active && swipe.dragging ? ' drag' : ''}`}
              style={style}
              aria-hidden={active ? undefined : true}
              inert={!active}
              {...(active
                ? {
                    ...swipe.handlers,
                    onPointerDown,
                    onClick,
                    onPointerEnter: (e: PointerEvent<HTMLDivElement>) => e.pointerType === 'mouse' && frame !== 'full' && setHover(idx),
                    onPointerLeave: (e: PointerEvent<HTMLDivElement>) => e.pointerType === 'mouse' && setHover(null),
                    onFocus: onFocusCard,
                    onBlur: onBlurCard,
                  }
                : {})}
            >
              <StoryCardView
                card={cards[i]}
                ctx={{ stories, stack, done, today }}
                quer={quer}
                controls={{
                  index: i,
                  count: n,
                  active,
                  playing: state.playing,
                  held,
                  reduced,
                  onEnded: () => dispatch({ t: 'ended' }),
                  onToggle: () => dispatch({ t: 'toggle' }),
                  onClose,
                  onPrev: () => go(-1),
                  onNext: () => go(1),
                  onMenu: active ? setMenu : undefined,
                  footArrows: !quer,
                }}
              />
            </div>
          )
        })}
      </div>
      {frame !== 'full' && (
        <>
          <button type="button" className="sv-arrow prev" onClick={() => go(-1)} disabled={idx === 0} aria-label={m.stories.prev}>
            <Chevron dir={-1} />
          </button>
          <button type="button" className="sv-arrow next" onClick={() => go(1)} disabled={idx === n - 1} aria-label={m.stories.next}>
            <Chevron dir={1} />
          </button>
          <p className="sv-keys" aria-hidden="true">
            <kbd>←</kbd> <kbd>→</kbd> {m.stories.keys.browse}
            {!reduced && (
              <>
                {' · '}
                <kbd>{m.stories.keys.space}</kbd> {m.stories.keys.pause}
              </>
            )}
            {' · '}
            <kbd>{m.stories.keys.esc}</kbd> {m.stories.keys.close}
          </p>
        </>
      )}
      <span className="visually-hidden" aria-live="polite">
        {m.stories.goTo(idx + 1, n)}
      </span>
    </div>,
    document.body,
  )
}
