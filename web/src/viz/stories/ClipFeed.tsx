import { type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode, useEffect, useLayoutEffect, useReducer, useRef, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import type { Stories, StoryOverview, StoryScope, StoryStack } from '../../data/types'
import { useI18n } from '../../i18n'
import { Link } from '../../layout/Link'
import { ShareMenu } from '../../layout/ShareMenu'
import { clipPlan, clipState, feedReducer, feedStart } from '../../lib/clips'
import { useMotion } from '../../lib/motion'
import { NAV_EVENT, storiesPath } from '../../lib/route'
import { zurichDay } from '../../lib/schedule'
import { sessionTitle } from '../../lib/sessions'
import { decisionShown, finalsOf, stacksOf, viewCards } from '../../lib/stories'
import { useBusinesses } from '../../lib/useReport'
import { Chip } from '../AiText'
import { PlayPauseButton } from '../PlayPauseButton'
import { Clip } from './Clip'
import { CheckGlyph, Chevron, CloseGlyph, SignDisc } from './figures'
import { type ClipContext, cardAnchor, clipBusinessIds, clipLink, clipTeaser, clipTitle, dayRange, dayShort, stackFrom, stackName, stackNameLong, stateSign } from './helpers'

// Clip-Feed der Session-Stories (30.12.2026; A98, A103, A104, A107): Vollbild-Dialog als Portal in
// document.body (das Vorrendern liest nur #root). Die Clips einer Folge stehen untereinander und rasten
// beim Scrollen ein (scroll-snap); welcher aktiv ist, meldet ein IntersectionObserver. Jeder Clip spielt
// einmal und bleibt auf dem Endbild stehen; es geht nie von selbst weiter. Der Ablauf braucht keinen
// Zeitgeber: Die Bewegung sind CSS-Animationen der Bühne (Clip.tsx, lib/clips.ts), ihr Ende meldet die Uhr
// der Bühne. Alle Bedienung liegt in den Leisten rund um die Bühne, nie darauf.
// Tasten: ↑ ↓ Bild auf/ab Pos1 Ende wechseln den Clip, Leertaste wie Antippen, Esc schliesst zuerst ein
// offenes Blatt, sonst den Dialog; ← → nur im Umschalter. «Zurück» im Browser schliesst den Dialog.
// Statistik: Der Feed sendet wie der frühere Betrachter keine eigenen Ereignisse.

interface Props {
  stories: Stories
  stack: StoryStack
  done: boolean
  start?: number // Clip, bei dem der Feed öffnet (Anker der Seite)
  onClose: () => void
}

type Wide = 'phone' | 'tablet' | 'desktop'
type SheetKind = 'scope' | 'clips' | 'about'

// Breiten des Dialogs: Handy bis 640 px (und jedes niedrige Fenster im Querformat), Desktop ab 1000 px
const PHONE = '(max-width: 640px), (max-height: 479px)'
const DESKTOP = '(min-width: 1000px) and (min-height: 480px)'
const readWide = (): Wide => (matchMedia(PHONE).matches ? 'phone' : matchMedia(DESKTOP).matches ? 'desktop' : 'tablet')
function subscribeWide(on: () => void) {
  const qs = [matchMedia(PHONE), matchMedia(DESKTOP)]
  qs.forEach((q) => q.addEventListener('change', on))
  return () => qs.forEach((q) => q.removeEventListener('change', on))
}

const SCOPES: readonly StoryScope[] = ['day', 'week', 'sofar']
const FOCUSABLE = 'button:not([disabled]), a[href], [tabindex="0"]'
// Anteil der Fläche, ab dem ein Clip als aktiv gilt
const ACTIVE = 0.6

const overviewOf = (s: StoryStack) => s.cards.find((c): c is StoryOverview => c.type === 'overview')

export function ClipFeed({ stories, stack: first, done, start = 0, onClose }: Props) {
  const { lang, m } = useI18n()
  const motion = useMotion()
  const still = motion.reduced || motion.automated
  const wide = useSyncExternalStore(subscribeWide, readWide, () => 'phone' as Wide)
  const [today] = useState(() => zurichDay(new Date()))
  const [stackId, setStackId] = useState(first.id)
  const stack = stories.stacks.find((s) => s.id === stackId) ?? first
  // Zuletzt gewählte Folge je Art: Der Umschalter kehrt dorthin zurück
  const [last, setLast] = useState<Partial<Record<StoryScope, string>>>({ [first.kind]: first.id })
  const cards = viewCards(stack)
  const plan = clipPlan(stack)
  const n = cards.length
  const [state, dispatch] = useReducer(feedReducer, null, () => feedStart(Math.min(Math.max(start, 0), n - 1), still))
  const idx = Math.min(state.idx, n - 1)
  const [sheet, setSheet] = useState<SheetKind | null>(null)
  const [menu, setMenu] = useState(false)
  // Ansage nach dem Wechsel der Folge: einmal mit dem Namen der Folge davor
  const [fresh, setFresh] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const opener = useRef<HTMLElement | null>(null)
  const downY = useRef<number | null>(null)
  const shells = useBusinesses(clipBusinessIds(stack))
  const title = sessionTitle(stories, lang, m)
  const name = stackName(stack, done, m)
  const held = menu || sheet !== null
  const active = cards[idx]
  const ctxOf = (i: number): ClipContext => ({ stories, stack, done, today, index: i, shells })
  const run = clipState(state, idx, held)
  const link = clipLink(active, ctxOf(idx), lang, m)
  const teaser = clipTeaser(active, shells, lang)
  const titleOf = (i: number) => clipTitle(cards[i], { done }, lang, m)

  const focusDefault = () => {
    const el = root.current
    if (!el) return
    const sels = still ? ['.cf-next:not(:disabled)', '.cf-prev:not(:disabled)'] : ['.cf-play']
    for (const sel of sels) {
      const hit = el.querySelector<HTMLElement>(sel)
      if (hit) return hit.focus({ preventScroll: true })
    }
    el.focus({ preventScroll: true })
  }

  // Seite dahinter festhalten, Fokus in den Dialog und beim Schliessen zurück; nie zuerst auf Schliessen
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    const html = document.documentElement
    const overflow = html.style.overflow
    html.style.overflow = 'hidden'
    focusDefault()
    return () => {
      html.style.overflow = overflow
      if (before?.isConnected) before.focus({ preventScroll: true })
    }
    // nur beim Öffnen und Schliessen
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // «Zurück» im Browser und jeder Seitenwechsel schliessen den Dialog (wie das Teilen-Menü)
  useEffect(() => {
    window.addEventListener('popstate', onClose)
    window.addEventListener(NAV_EVENT, onClose)
    return () => {
      window.removeEventListener('popstate', onClose)
      window.removeEventListener(NAV_EVENT, onClose)
    }
  }, [onClose])

  // Neue Folge oder Öffnen bei einem Anker: Scrollstand ohne Gleiten auf den Startclip
  useLayoutEffect(() => {
    const el = scroller.current
    const item = el?.children[state.idx] as HTMLElement | undefined
    if (el && item) el.scrollTop = item.offsetTop - (el.firstElementChild as HTMLElement).offsetTop
    // nur beim Wechsel der Folge
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stackId])

  // Aktiver Clip: der mit dem grössten sichtbaren Anteil, sobald er ACTIVE seiner Fläche oder des Fensters füllt
  useEffect(() => {
    const el = scroller.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const items = [...el.children] as HTMLElement[]
    const seen = new Map<Element, number>()
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) seen.set(e.target, e.isIntersecting ? Math.max(e.intersectionRatio, e.intersectionRect.height / Math.max(1, e.rootBounds?.height ?? 1)) : 0)
        let best = -1
        let share = 0
        items.forEach((item, i) => {
          const s = seen.get(item) ?? 0
          if (s > share) [best, share] = [i, s]
        })
        if (best >= 0 && share >= ACTIVE) dispatch({ t: 'at', i: best })
      },
      { root: el, threshold: [0, 0.2, 0.4, ACTIVE, 0.8, 1] },
    )
    items.forEach((item) => io.observe(item))
    // Steht der Feed still, ist kein Sprung mehr unterwegs (etwa nach einer eigenen Geste mittendrin): Es gilt
    // der Clip, der jetzt den grössten Teil der Fläche füllt
    const settle = () => {
      const box = el.getBoundingClientRect()
      let best = -1
      let share = 0
      items.forEach((item, i) => {
        const r = item.getBoundingClientRect()
        const seenPx = Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top)
        const s = Math.max(seenPx / Math.max(1, r.height), seenPx / Math.max(1, box.height))
        if (s > share) [best, share] = [i, s]
      })
      dispatch({ t: 'free' })
      if (best >= 0 && share >= ACTIVE) dispatch({ t: 'at', i: best })
    }
    el.addEventListener('scrollend', settle)
    return () => {
      io.disconnect()
      el.removeEventListener('scrollend', settle)
    }
  }, [stackId, n])

  // Bühne höher als die Fläche: Zeichen am unteren Rand, solange unter dem Bild noch Inhalt des Clips liegt
  const [more, setMore] = useState(false)
  useEffect(() => {
    const el = scroller.current
    if (!el) return
    const check = () => {
      const item = el.children[idx] as HTMLElement | undefined
      if (!item) return setMore(false)
      const rest = item.getBoundingClientRect().bottom - el.getBoundingClientRect().bottom
      setMore(rest > 8)
    }
    check()
    el.addEventListener('scroll', check, { passive: true })
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(check)
    ro?.observe(el)
    if (el.children[idx]) ro?.observe(el.children[idx])
    return () => {
      el.removeEventListener('scroll', check)
      ro?.disconnect()
    }
  }, [idx, stackId, n])

  // Fokus verloren (Bühne des verlassenen Clips ist jetzt inert, Pfeil am Ende gesperrt): Abspielknopf
  useEffect(() => {
    const a = document.activeElement as HTMLElement | null
    if (a && a !== document.body && root.current?.contains(a) && !a.closest('[inert]') && !(a as HTMLButtonElement).disabled) return
    focusDefault()
    // nur beim Wechsel des Clips
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idx, stackId])

  // Sprung zu einem Clip. Der Feed gleitet dabei über die Clips dazwischen: Bis er ankommt, gilt nur das
  // Ziel (feedReducer, jump), damit keiner von ihnen als gespielt zählt und später stumm bleibt.
  const go = (i: number) => {
    const to = Math.min(Math.max(i, 0), n - 1)
    dispatch({ t: 'go', i: to })
    scroller.current?.children[to]?.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' })
  }
  // Ist die Bühne höher als die Fläche (kleines Gerät, Zoom), blättern Pfeile und Tasten zuerst durch sie
  const step = (d: 1 | -1) => {
    const box = scroller.current
    const item = box?.children[idx] as HTMLElement | undefined
    if (box && item) {
      const top = item.offsetTop - (box.firstElementChild as HTMLElement).offsetTop - box.scrollTop
      const rest = d > 0 ? top + item.offsetHeight - box.clientHeight : -top
      if (rest > 4) return box.scrollBy({ top: d * Math.min(rest, box.clientHeight * 0.8), behavior: still ? 'auto' : 'smooth' })
    }
    go(idx + d)
  }
  const choose = (s: StoryStack) => {
    setLast((x) => ({ ...x, [s.kind]: s.id }))
    if (s.id === stack.id) return
    setStackId(s.id)
    setFresh(true)
    dispatch({ t: 'open', i: 0, still })
  }
  const ofKind = (k: StoryScope) => stacksOf(stories, k)
  const pickScope = (k: StoryScope) => {
    const all = ofKind(k)
    const s = all.find((x) => x.id === last[k]) ?? all[0]
    if (s) choose(s)
  }
  const openSheet = (k: SheetKind) => {
    opener.current = document.activeElement as HTMLElement | null
    setSheet(k)
  }
  const closeSheet = () => setSheet(null)
  // Fokus erst nach dem Schliessen zurück auf den Auslöser: Solange das Blatt offen ist, ist alles dahinter inert
  useEffect(() => {
    if (sheet !== null) return
    const back = opener.current
    if (!back) return
    opener.current = null
    if (back.isConnected) back.focus({ preventScroll: true })
    else focusDefault()
    // nur beim Schliessen eines Blatts
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sheet])

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const t = e.target as HTMLElement
    if (e.key === 'Escape') {
      // Das Teilen-Menü schliesst sich selbst
      if (menu) return
      e.preventDefault()
      if (sheet) closeSheet()
      else onClose()
      return
    }
    if (e.key === 'Tab') {
      // Fokus bleibt im Dialog bzw. im offenen Blatt
      const box = (sheet ? root.current?.querySelector<HTMLElement>('.cf-sheet') : root.current) ?? null
      const items = [...(box?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])].filter((el) => !el.closest('[inert]') && el.getClientRects().length > 0)
      if (!items.length) return
      const a = document.activeElement
      if (e.shiftKey && (a === items[0] || a === root.current)) {
        e.preventDefault()
        items[items.length - 1].focus()
      } else if (!e.shiftKey && a === items[items.length - 1]) {
        e.preventDefault()
        items[0].focus()
      }
      return
    }
    if (sheet || menu) return
    if (e.key === ' ') {
      // Wie Antippen der Bühne; Links und Knöpfe tun, was sie sagen
      if (still || t.closest('a, button')) return
      e.preventDefault()
      dispatch({ t: 'toggle' })
      return
    }
    // In einer scrollbaren Liste scrollen die Pfeile die Liste; Bild auf und Bild ab wechseln weiter den Clip
    const inList = !!t.closest('.clip-list[data-over], .cf-list')
    const to = { ArrowDown: inList ? null : 'down', PageDown: 'down', ArrowUp: inList ? null : 'up', PageUp: 'up', Home: inList ? null : 0, End: inList ? null : n - 1 }[e.key]
    if (to == null) return
    e.preventDefault()
    if (typeof to === 'number') go(to)
    else step(to === 'down' ? 1 : -1)
  }

  // Antippen der Bühne: läuft → hält an, angehalten → läuft weiter, Endbild → von vorn. Nicht auf Links
  // und Knöpfen und nicht nach einer Wischbewegung (Scrollen des Feeds oder einer Liste).
  const onTap = (e: MouseEvent<HTMLElement>) => {
    if (still || (e.target as HTMLElement).closest('a, button')) return
    if (downY.current != null && Math.abs(e.clientY - downY.current) > 10) return
    dispatch({ t: 'toggle' })
  }

  // --- Bausteine der Leisten ------------------------------------------------------------------------

  const scopeSwitch = (
    <div
      className="cf-seg"
      role="group"
      aria-label={m.stories.feed.scope}
      onKeyDown={(e) => {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
        const open = SCOPES.filter((k) => ofKind(k).length > 0)
        const next = open[(open.indexOf(stack.kind) + (e.key === 'ArrowRight' ? 1 : open.length - 1)) % open.length]
        e.preventDefault()
        e.stopPropagation()
        pickScope(next)
        e.currentTarget.querySelector<HTMLElement>(`[data-scope="${next}"]`)?.focus()
      }}
    >
      {SCOPES.map((k) => {
        const none = ofKind(k).length === 0
        const text = m.stories.feed.seg[k === 'sofar' ? 'session' : k]
        return (
          <button key={k} type="button" data-scope={k} aria-pressed={stack.kind === k} aria-disabled={none || undefined} title={none ? m.stories.feed.unavailable : undefined} onClick={() => !none && pickScope(k)}>
            {text}
            {none && <span className="visually-hidden">{`${m.punct.colon}${m.stories.feed.unavailable}`}</span>}
          </button>
        )
      })}
    </div>
  )

  // Liste der Folgen der gewählten Art, neuste zuerst (Session: keine Liste)
  const listed = stack.kind === 'sofar' ? [] : [...ofKind(stack.kind)].sort((a, b) => b.date.localeCompare(a.date))
  const itemName = (s: StoryStack) => {
    if (s.kind === 'day') return m.stories.feed.item(dayShort(s.date, m), viewCards(s).length)
    return `${m.stories.entry.weekChip(overviewOf(s)?.week ?? s.week ?? 0)} · ${dayRange(stackFrom(stories, s), s.date, m)}`
  }
  const stackList = (inSheet = false) =>
    listed.length > 0 && (
      <ul className="cf-list cf-stacks">
        {listed.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              aria-current={s.id === stack.id ? 'true' : undefined}
              onClick={() => {
                choose(s)
                if (inSheet) closeSheet()
              }}
            >
              <span>{itemName(s)}</span>
              {s.id === stack.id && <CheckGlyph />}
            </button>
          </li>
        ))}
      </ul>
    )

  // Zeichen in der Liste der Clips wie auf der Bühne: in Woche und Session der Stand, nicht der Entscheid eines Tages
  const finals = finalsOf(stack)
  const clipList = (inSheet = false) => (
    <ol className="cf-list cf-clips">
      {cards.map((c, i) => (
        <li key={i}>
          <button
            type="button"
            aria-current={i === idx ? 'true' : undefined}
            aria-label={m.stories.feed.goTo(i + 1, n, titleOf(i))}
            onClick={() => {
              go(i)
              if (inSheet) closeSheet()
            }}
          >
            <span className="cf-clip-no num" aria-hidden="true">
              {i + 1}
            </span>
            {c.type === 'decision' ? <SignDisc sign={stateSign(decisionShown(c, finals))} /> : <i className="cf-clip-dot" aria-hidden="true" />}
            <span className="cf-clip-name">{titleOf(i)}</span>
            {state.played.includes(i) && i !== idx && <CheckGlyph />}
          </button>
        </li>
      ))}
    </ol>
  )

  const arrows = (
    <>
      <button type="button" className="cf-btn cf-prev" onClick={() => step(-1)} disabled={idx === 0} aria-label={m.stories.prev} title={m.stories.prev}>
        <Chevron dir="up" />
      </button>
      <button type="button" className="cf-btn cf-next" onClick={() => step(1)} disabled={idx === n - 1} aria-label={m.stories.next} title={m.stories.next}>
        <Chevron dir="down" />
      </button>
    </>
  )

  // Abspielknopf mit Ring, der sich über die Dauer des Clips schliesst (dieselbe Dauer wie die Uhr der
  // Bühne, hält mit an). Ohne Bewegung gibt es weder Knopf noch Ring.
  const play = !still && (
    <span className={`cf-play-wrap${run === 'paused' ? ' is-paused' : ''}${run === 'ended' ? ' is-ended' : ''}`} style={{ '--clip-ms': `${plan.clips[idx].ms}ms` } as CSSProperties}>
      <svg key={`${stackId}-${idx}-${state.gens[idx] ?? 0}`} className="cf-ring" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
        <circle className="cf-ring-rail" cx={24} cy={24} r={22} />
        <circle className="cf-ring-run" cx={24} cy={24} r={22} pathLength={100} />
      </svg>
      <PlayPauseButton
        className="cf-play"
        playing={run === 'playing'}
        ended={run === 'ended' || run === null}
        onClick={() => dispatch({ t: 'toggle' })}
        labels={{ play: m.stories.feed.resume, pause: m.stories.pause, replay: m.stories.feed.replay }}
      />
    </span>
  )

  const jump = link && (
    <Link className="cf-link" href={link.href}>
      {link.text}
      <span aria-hidden="true"> →</span>
    </Link>
  )
  // KI-Satz zum Geschäft: nie auf der Bühne (A74), gekennzeichnet wie überall
  const about = teaser && (
    <p className="cf-about-text">
      <Chip mark={teaser.mark} />
      <span lang={teaser.lang !== lang ? teaser.lang : undefined}>{teaser.text}</span>
    </p>
  )
  // Hinweis auf dem ersten Clip, sobald er sein Endbild zeigt und bis zum ersten Wechsel
  const hint = idx === 0 && !state.moved && n > 1 && (still || run === 'ended')
  const count = m.stories.feed.count(idx + 1, n)
  const keys = (
    <p className="cf-keys" aria-hidden="true">
      <kbd>↑</kbd> <kbd>↓</kbd> {m.stories.keys.browse}
      {!still && (
        <>
          {' · '}
          <kbd>{m.stories.keys.space}</kbd> {m.stories.keys.pause}
        </>
      )}
      {' · '}
      <kbd>{m.stories.keys.esc}</kbd> {m.stories.keys.close}
    </p>
  )
  const share = <ShareMenu iconOnly layer className="cf-btn cf-share" anchor={cardAnchor(idx)} path={storiesPath(lang, stories.sessionId, stack.id)} title={m.stories.feed.goTo(idx + 1, n, titleOf(idx))} onOpenChange={setMenu} />
  const close = (
    <button type="button" className="cf-btn cf-x" onClick={onClose} aria-label={m.stories.close} title={m.stories.close}>
      <CloseGlyph />
    </button>
  )

  // Vorherige und nächste Folge derselben Art (Tablet: ‹ › neben der Pille), zeitlich
  const inTime = [...listed].reverse()
  const at = inTime.findIndex((s) => s.id === stack.id)
  const stepStack = (d: 1 | -1, label: string, dir: 'left' | 'right') => (
    <button type="button" className="cf-btn" onClick={() => choose(inTime[at + d])} disabled={!inTime[at + d]} aria-label={label} title={label}>
      <Chevron dir={dir} />
    </button>
  )
  const week = stack.kind === 'week'
  const pill = (
    <button type="button" className="cf-pill" onClick={() => openSheet('scope')} aria-haspopup="dialog" aria-label={`${m.stories.feed.choose}${m.punct.colon}${name}`}>
      <span className="cf-pill-long">{stack.kind !== 'day' ? name : wide === 'phone' ? `${m.stories.feed.seg.day} · ${dayShort(stack.date, m)}` : dayShort(stack.date, m)}</span>
      {/* Unter 360 px die Kurzform (Stil): Tag ohne Vorwort, Woche ohne «von n», Session als ein Wort; der Name des Knopfs bleibt ganz */}
      <span className="cf-pill-short">
        {stack.kind === 'day' ? dayShort(stack.date, m) : stack.kind === 'week' ? m.stories.entry.weekChip(overviewOf(stack)?.week ?? stack.week ?? 0) : m.stories.feed.seg.session}
      </span>
      <Chevron dir="down" />
    </button>
  )

  const sheetBody: Record<SheetKind, { title: string; body: ReactNode }> = {
    scope: {
      title: m.stories.feed.choose,
      body: (
        <>
          {scopeSwitch}
          {stackList(true)}
        </>
      ),
    },
    clips: { title: m.stories.feed.allClips, body: clipList(true) },
    about: {
      title: m.stories.feed.about,
      body: (
        <>
          {about}
          {jump}
        </>
      ),
    },
  }
  const said = `${fresh && !state.moved ? `${name}${m.punct.colon}` : ''}${m.stories.feed.goTo(idx + 1, n, titleOf(idx))}`
  const behind = sheet !== null

  return createPortal(
    <div
      className={`cf cf-${wide}${still ? ' cf-still' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={m.stories.feed.dialog(stackNameLong(stories, stack, done, m))}
      ref={root}
      tabIndex={-1}
      onKeyDown={onKey}
      lang={lang}
    >
      <header className="cf-top" inert={behind}>
        {wide === 'phone' && pill}
        {wide === 'tablet' && (
          <div className="cf-top-l">
            {scopeSwitch}
            {stack.kind !== 'sofar' && (
              <span className="cf-step">
                {stepStack(-1, week ? m.stories.feed.prevWeek : m.stories.feed.prevDay, 'left')}
                {pill}
                {stepStack(1, week ? m.stories.feed.nextWeek : m.stories.feed.nextDay, 'right')}
              </span>
            )}
          </div>
        )}
        <div className="cf-top-r">
          {wide === 'phone' && (
            <button type="button" className="cf-count num" onClick={() => openSheet('clips')} aria-haspopup="dialog" aria-label={`${m.stories.feed.allClips}${m.punct.colon}${count}`}>
              {count}
            </button>
          )}
          {wide === 'tablet' && (
            <>
              <button type="button" className="cf-text" onClick={() => openSheet('clips')} aria-haspopup="dialog">
                {m.stories.feed.allClips}
              </button>
              <span className="cf-count num">{count}</span>
            </>
          )}
          {share}
          {close}
        </div>
      </header>

      {wide === 'desktop' && (
        <aside className="cf-rail-l" inert={behind}>
          <p className="cf-session">{title}</p>
          {scopeSwitch}
          {stackList()}
          {keys}
        </aside>
      )}

      <div className="cf-mid" inert={behind}>
        <div
          className="cf-scroll"
          ref={scroller}
          onPointerDown={(e) => {
            downY.current = e.clientY
            dispatch({ t: 'free' })
          }}
          onWheel={() => dispatch({ t: 'free' })}
          onTouchStart={() => dispatch({ t: 'free' })}
        >
          {cards.map((card, i) => {
            const on = i === idx
            return (
              <section key={i} className="cf-item" inert={!on} aria-hidden={on ? undefined : true} onClick={on ? onTap : undefined}>
                <Clip key={`${stack.id}-${i}-${state.gens[i] ?? 0}`} card={card} ctx={ctxOf(i)} timing={plan.clips[i]} mode="feed" state={clipState(state, i, held)} titleId={`cf-h-${i}`} onEnded={() => dispatch({ t: 'ended', i })} />
              </section>
            )
          })}
        </div>
        {more && (
          <span className="cf-more" aria-hidden="true">
            <Chevron dir="down" />
          </span>
        )}
        {wide !== 'desktop' && (
          <div className="cf-track" aria-hidden="true">
            {cards.map((_, i) => (
              <i key={i} className={i === idx ? 'on' : state.played.includes(i) ? 'done' : undefined} />
            ))}
          </div>
        )}
        {wide === 'tablet' && <div className="cf-side">{arrows}</div>}
      </div>

      {wide !== 'desktop' && (
        <footer className="cf-bar" inert={behind}>
          {play}
          <div className="cf-bar-mid">
            {teaser && (
              <button type="button" className="cf-text" onClick={() => openSheet('about')} aria-haspopup="dialog">
                {m.stories.feed.about}
              </button>
            )}
            {(wide === 'tablet' || !teaser) && jump}
            {hint && !teaser && !link && <p className="cf-hint">{m.stories.feed.hintSwipe}</p>}
          </div>
          {wide === 'phone' && <div className="cf-bar-end">{arrows}</div>}
        </footer>
      )}

      {wide === 'desktop' && (
        <aside className="cf-rail-r" inert={behind}>
          <div className="cf-bar">
            {play}
            {arrows}
            <span className="cf-count num">{count}</span>
          </div>
          {clipList()}
          {(about || jump) && (
            <div className="cf-about">
              {about && <h2 className="cf-about-h">{m.stories.feed.about}</h2>}
              {about}
              {jump}
            </div>
          )}
        </aside>
      )}

      {sheet && (
        <>
          <div className="cf-shade" onClick={closeSheet} />
          <div className={`cf-sheet cf-sheet-${sheet}`} role="dialog" aria-modal="true" aria-label={sheetBody[sheet].title} ref={focusFirst}>
            <div className="cf-sheet-head">
              <h2>{sheetBody[sheet].title}</h2>
              <button type="button" className="cf-btn" onClick={closeSheet} aria-label={m.stories.close} title={m.stories.close}>
                <CloseGlyph />
              </button>
            </div>
            <div className="cf-sheet-body">{sheetBody[sheet].body}</div>
          </div>
        </>
      )}
      <p className="visually-hidden" aria-live="polite">
        {said}
      </p>
    </div>,
    document.body,
  )
}

// Fokus ins geöffnete Blatt: auf die gewählte Zeile, sonst auf das erste Bedienelement
function focusFirst(el: HTMLDivElement | null) {
  if (!el || el.contains(document.activeElement)) return
  const hit = el.querySelector<HTMLElement>('.cf-sheet-body [aria-current="true"], .cf-sheet-body [aria-pressed="true"]') ?? el.querySelector<HTMLElement>(`.cf-sheet-body ${FOCUSABLE.split(', ').join(', .cf-sheet-body ')}`) ?? el.querySelector<HTMLElement>(FOCUSABLE)
  hit?.focus({ preventScroll: true })
}
