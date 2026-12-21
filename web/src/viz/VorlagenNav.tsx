import { type MouseEvent, type RefObject, useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n'
import type { VlChapter } from '../lib/vorlagen'
import { chapterName } from '../lib/vorlagenText'

// Verzeichnis zu «Abstimmungen nach Vorlage» (Tafel GeschaeftNavigation, 21.12.2026): ab 1100 px als Spalte
// links, darunter eine schwebende Pille, die dasselbe Verzeichnis als Blatt von unten öffnet. Die Stelle auf
// der Seite wird beim Scrollen markiert; das Verzeichnis scrollt nur in sich selbst, nie die Seite.

// Eine Vorlage, wie Seite und Verzeichnis sie brauchen
export interface VlNavDraft {
  id: string // Anker
  number: number | null
  title: string // ganzer amtlicher Titel
  short: string // gekürzt für das Verzeichnis
  titleLang: 'de' | undefined
  votes: number
  chapters: VlChapter[]
  open: boolean // auf der Seite aufgeklappt
}

// Stelle auf der Seite, je Ebene der Anker
interface Place {
  draft: string | null
  chapter: string | null
  entry: string | null
}
const NOWHERE: Place = { draft: null, chapter: null, entry: null }
const samePlace = (a: Place, b: Place) => a.draft === b.draft && a.chapter === b.chapter && a.entry === b.entry

// Muss zu styles.css passen (Block «Verzeichnis»): ab hier die Spalte statt der Pille
const WIDE = '(min-width: 1100px)'

// Letztes Element, dessen Oberkante die Lesezeile unter dem Kopf erreicht hat
function lastAbove(root: Element, level: string, line: number): Element | null {
  let hit: Element | null = null
  for (const el of root.querySelectorAll(`[data-vl="${level}"]`)) {
    if (el.getBoundingClientRect().top > line) break
    hit = el
  }
  return hit
}

function placeAt(root: Element, line: number): Place {
  const draft = lastAbove(root, 'draft', line)
  if (!draft) return NOWHERE
  const body = draft.querySelector<HTMLElement>('.vl-body')
  const chapter = body && !body.hidden ? lastAbove(body, 'chapter', line) : null
  // Steht der Titel des Kapitels oben, liest man seinen ersten Artikel
  const entry = chapter ? (lastAbove(chapter, 'entry', line) ?? chapter.querySelector('[data-vl="entry"]')) : null
  return { draft: draft.id, chapter: chapter?.id ?? null, entry: entry?.id ?? null }
}

function placeOfTarget(id: string): Place {
  const el = document.getElementById(id)
  const chapter = el?.closest('[data-vl="chapter"]') ?? null
  const entry = el?.closest('[data-vl="entry"]') ?? chapter?.querySelector('[data-vl="entry"]') ?? null
  return { draft: el?.closest('[data-vl="draft"]')?.id ?? null, chapter: chapter?.id ?? null, entry: entry?.id ?? null }
}

// Stelle beim Scrollen und ob der Abschnitt im Bild ist. pin: nach einem Sprung gilt das Ziel, bis jemand
// selbst scrollt (während des Gleitens, und wenn das Ziel am Ende der Seite nicht bis nach oben kommt).
function usePlace(rootRef: RefObject<HTMLElement | null>, pin: RefObject<string | null>, drafts: VlNavDraft[]): { place: Place; shown: boolean } {
  const [place, setPlace] = useState<Place>(NOWHERE)
  const [shown, setShown] = useState(false)
  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      const root = rootRef.current
      if (!root) return
      const r = root.getBoundingClientRect()
      if (!r.height) return // startet unsichtbar neben dem vorgerenderten Inhalt (main.tsx)
      const line = (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0) + 12
      const next = pin.current ? placeOfTarget(pin.current) : placeAt(root, line)
      setPlace((p) => (samePlace(p, next) ? p : next))
      // Pille erst, wenn die erste Vorlage deutlich im Bild ist, und nur bis zum Ende der Liste
      setShown(r.top < window.innerHeight * 0.6 && r.bottom > window.innerHeight * 0.5)
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    const own = () => {
      if (!pin.current) return
      pin.current = null
      onScroll()
    }
    update()
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(onScroll) : null
    if (rootRef.current) ro?.observe(rootRef.current)
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    for (const e of ['wheel', 'touchmove', 'keydown', 'pointerdown'] as const) window.addEventListener(e, own, { passive: true, capture: true })
    return () => {
      if (frame) cancelAnimationFrame(frame)
      ro?.disconnect()
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      for (const e of ['wheel', 'touchmove', 'keydown', 'pointerdown'] as const) window.removeEventListener(e, own, { capture: true })
    }
  }, [rootRef, pin, drafts])
  return { place, shown }
}

function Chev() {
  return (
    <svg className="rd-chev" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

// Aktive Stelle im Verzeichnis sichtbar halten: scrollt nur den eigenen Bereich
function keepVisible(scroller: HTMLElement) {
  const on = scroller.querySelector<HTMLElement>('[data-on="chapter"]') ?? scroller.querySelector<HTMLElement>('[data-on="draft"]')
  if (!on) return
  const box = scroller.getBoundingClientRect()
  if (!box.height) return
  const pad = 48 // so weit weg vom Rand, auch über dem Verlauf unten
  let r = on.getBoundingClientRect()
  // Kapitel höher als der Bereich: die Pille des Artikels zählt
  if (r.height > box.height - 2 * pad) r = (on.querySelector('[aria-current]') ?? on).getBoundingClientRect()
  if (r.top < box.top + pad) scroller.scrollTop += r.top - box.top - pad
  else if (r.bottom > box.bottom - pad) scroller.scrollTop += r.bottom - box.bottom + pad
}

function VlToc({ drafts, place, onGo, scrollRef }: { drafts: VlNavDraft[]; place: Place; onGo: (id: string) => void; scrollRef: RefObject<HTMLDivElement | null> }) {
  const { m } = useI18n()
  const uid = useId()
  // Offen ist die aktive Vorlage; von Hand geändert gilt bis zur nächsten Vorlage
  const [manual, setManual] = useState<{ at: string | null; open: Record<string, boolean> }>({ at: null, open: {} })
  const byHand = manual.at === place.draft ? manual.open : {}
  useLayoutEffect(() => {
    if (scrollRef.current) keepVisible(scrollRef.current)
  }, [place, scrollRef])
  const link = (id: string) => ({
    href: `#${id}`,
    onClick: (e: MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
      e.preventDefault()
      onGo(id)
    },
  })
  return (
    <div className="vl-toc-scroll" ref={scrollRef}>
      <ul className="vl-toc-drafts">
        {drafts.map((d) => {
          const on = d.id === place.draft
          const open = byHand[d.id] ?? (on && d.open)
          const listId = `${uid}-${d.id}`
          const max = Math.max(1, ...d.chapters.map((c) => c.votes))
          return (
            <li key={d.id} className={`vl-toc-draft${open ? ' is-open' : ''}${on ? ' is-on' : ''}`}>
              <div className="vl-toc-dh" data-on={on ? 'draft' : undefined}>
                <a {...link(d.id)} title={d.title} aria-current={on && !place.chapter ? 'location' : undefined}>
                  {!!d.number && (
                    <span className="vl-toc-n" aria-hidden="true">
                      {d.number}
                    </span>
                  )}
                  <span className="vl-toc-dt" aria-hidden="true" lang={d.titleLang}>
                    {d.short}
                  </span>
                  <span className="visually-hidden">
                    {!!d.number && `${m.rd.biz.draft(String(d.number))}${m.punct.colon}`}
                    <span lang={d.titleLang}>{d.title}</span>
                  </span>
                </a>
                {/* Alle Abstimmungen stehen schon in der Karte: keine Kapitel, nur die Zahl */}
                {d.votes > 0 && !d.chapters.length && (
                  <span className="vl-toc-more is-plain">
                    <span aria-hidden="true">{d.votes}</span>
                    <span className="visually-hidden">{m.businessPage.votes(d.votes)}</span>
                  </span>
                )}
                {d.votes > 0 && d.chapters.length > 0 && (
                  <button type="button" className="vl-toc-more" aria-expanded={open} aria-controls={listId} onClick={() => setManual({ at: place.draft, open: { ...byHand, [d.id]: !open } })}>
                    <span aria-hidden="true">{d.votes}</span>
                    <span className="visually-hidden">{`${d.number ? `${m.rd.biz.draft(String(d.number))}${m.punct.colon}` : ''}${m.businessPage.votes(d.votes)}, ${m.vorlagen.tocChapters}`}</span>
                    <Chev />
                  </button>
                )}
              </div>
              <ul className="vl-toc-chapters" id={listId} hidden={!open}>
                {open &&
                  d.chapters.map((c) => {
                    const here = c.id === place.chapter
                    const name = chapterName(c, d.number == null, m)
                    // Pillen nur mit Artikeln: «Rückweisung» allein sähe aus wie der ganze Inhalt des Kapitels
                    const pills = here && c.entries.some((e) => e.pill && e.pill !== e.label) ? c.entries.filter((e) => e.pill) : []
                    const atPill = pills.some((e) => e.id === place.entry)
                    return (
                      <li key={c.id} className={`vl-toc-ch${here ? ' is-on' : ''}`} data-on={here ? 'chapter' : undefined}>
                        <a className="vl-toc-cl" {...link(c.id)} title={name.lang ? name.text : undefined} aria-current={here && !atPill ? 'location' : undefined}>
                          <span className="vl-toc-ct" lang={name.lang}>
                            {name.text}
                          </span>
                          <span className="vl-toc-cn" aria-hidden="true">
                            {c.votes}
                            <i style={{ width: `${Math.max(4, Math.round((c.votes / max) * 34))}px` }} />
                          </span>
                          <span className="visually-hidden">{`, ${m.businessPage.votes(c.votes)}`}</span>
                        </a>
                        {pills.length > 0 && (
                          <div className="vl-toc-arts">
                            {pills.some((e) => e.label !== e.pill) && (
                              <span className="vl-toc-al" aria-hidden="true">
                                Art.
                              </span>
                            )}
                            <ul>
                              {pills.map((e) => (
                                <li key={e.id}>
                                  <a className="vl-toc-ap" lang="de" {...link(e.id)} aria-label={e.label ?? undefined} aria-current={e.id === place.entry ? 'location' : undefined}>
                                    {e.pill}
                                  </a>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </li>
                    )
                  })}
              </ul>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function VorlagenNav({ drafts, rootRef, pin, onGo }: { drafts: VlNavDraft[]; rootRef: RefObject<HTMLElement | null>; pin: RefObject<string | null>; onGo: (id: string) => void }) {
  const { m } = useI18n()
  const { place, shown } = usePlace(rootRef, pin, drafts)
  const [sheet, setSheet] = useState(false)
  // Mit Fokus bleibt die Pille stehen, sonst fiele er beim Scrollen auf den Seitenanfang
  const [focused, setFocused] = useState(false)
  const sideRef = useRef<HTMLDivElement>(null)
  const hId = useId()
  const closeSheet = useCallback(() => setSheet(false), [])
  const draft = drafts.find((d) => d.id === place.draft)
  const chapter = draft?.chapters.find((c) => c.id === place.chapter)
  const name = chapter && draft ? chapterName(chapter, draft.number == null, m) : null
  const kicker = draft?.number ? m.rd.biz.draft(String(draft.number)) : ''
  return (
    <>
      <nav className="vl-toc" aria-labelledby={hId}>
        <p className="vl-toc-h" id={hId}>
          {m.vorlagen.toc}
        </p>
        <VlToc drafts={drafts} place={place} onGo={onGo} scrollRef={sideRef} />
      </nav>
      {(shown || sheet || focused) && (
        <button type="button" className="vl-fab" aria-haspopup="dialog" aria-expanded={sheet} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} onClick={() => setSheet(true)}>
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 6h16M8 12h12M8 18h12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <span className="vl-fab-t">
            {name && <span className="visually-hidden">{`${m.vorlagen.toc}${m.punct.colon}`}</span>}
            {kicker && <span>{`${kicker} · `}</span>}
            <strong lang={name?.lang}>{name?.text ?? m.vorlagen.toc}</strong>
          </span>
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 15l6-6 6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      )}
      {sheet && <VlSheet drafts={drafts} place={place} onGo={onGo} onClose={closeSheet} />}
    </>
  )
}

// Blatt von unten: natives <dialog> mit showModal (Fokus bleibt im Blatt, Esc schliesst, die Seite dahinter
// ist nicht bedienbar, der Fokus geht beim Schliessen zur Pille zurück)
function VlSheet({ drafts, place, onGo, onClose }: { drafts: VlNavDraft[]; place: Place; onGo: (id: string) => void; onClose: () => void }) {
  const { m } = useI18n()
  const ref = useRef<HTMLDialogElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const hId = useId()
  // Layout-Effekt: Beim Entfernen schliesst er das Blatt, solange es noch im Dokument steht, sonst ginge
  // der Fokus nicht zurück
  useLayoutEffect(() => {
    const dlg = ref.current
    const root = document.documentElement
    const prev = root.style.overflow
    root.style.overflow = 'hidden'
    if (dlg && !dlg.open) dlg.showModal()
    if (scrollRef.current) keepVisible(scrollRef.current)
    const wide = matchMedia(WIDE)
    wide.addEventListener('change', onClose)
    return () => {
      root.style.overflow = prev
      wide.removeEventListener('change', onClose)
      dlg?.close()
    }
  }, [onClose])
  return (
    // Tippen daneben trifft das Element selbst (den abgedunkelten Grund), der Inhalt füllt das Blatt ganz.
    // Tastatur: Esc und der Knopf «Schliessen»
    <dialog ref={ref} className="vl-sheet" aria-labelledby={hId} onClose={(e) => !e.currentTarget.open && onClose()} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="vl-sheet-in">
        <span className="vl-sheet-grab" aria-hidden="true" />
        <div className="vl-sheet-head">
          <h2 id={hId}>{m.vorlagen.toc}</h2>
          <button type="button" className="vl-round" aria-label={m.vote.close} onClick={onClose}>
            <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <nav className="vl-sheet-nav" aria-labelledby={hId}>
          <VlToc
            drafts={drafts}
            place={place}
            scrollRef={scrollRef}
            onGo={(id) => {
              onClose()
              onGo(id)
            }}
          />
        </nav>
      </div>
    </dialog>
  )
}
