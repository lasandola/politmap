import { type KeyboardEvent, type ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { loadCouncilIndex, loadSearchIndex, loadSessionHead } from '../data/load'
import type { Lang, ScopeIndex, SearchIndex, SessionHead } from '../data/types'
import { type Messages, formatMonthYear, listJoin, pick, useI18n } from '../i18n'
import { NAV_EVENT, type CouncilSlug, businessPath, groupPath, navigate, reportPath, sectionPath, sessionPagePath, splitSessionId } from '../lib/route'
import { type Hit, labelScore, markParts, markRanges, searchBusinesses } from '../lib/search'
import { sessionTitle } from '../lib/sessions'
import type { IndexedSession } from '../lib/sessions'

// Suche im Kopf jeder Seite (12.12.2026, Tafeln SucheKopf, SucheMobil, SucheFaelle): Feld mit Lupe,
// Taste «/» setzt den Fokus. Der Index der Sprache (search-<lang>.json) wird erst beim ersten Fokus
// geladen, danach bleibt er im Speicher. Treffer gruppiert: Geschäfte, Abstimmungen (Summe der
// Abstimmungen der gefundenen Geschäfte in der laufenden Legislatur, je Rat zur gefilterten Liste),
// Seiten (Sessionen, Legislaturen, Fraktionen, Themenfelder, Begleitseiten). WAI-ARIA Combobox mit
// Listbox; am Handy ein Lupen-Knopf, der die Suche als Vollbild-Dialog öffnet. Keine Treffer für
// Ratsmitglieder: Der Index enthält Geschäfte, Abstimmungen und Seiten.

const COUNCILS: CouncilSlug[] = ['nr', 'sr']
const FIRST = 4 // Geschäfte, bevor «Alle n zeigen»
const PAGES = 6 // Seiten höchstens

interface Data {
  index: SearchIndex | null
  councils: Partial<Record<CouncilSlug, ScopeIndex>>
  heads: Partial<Record<CouncilSlug, SessionHead>>
}
type DataState = { state: 'idle' } | { state: 'loading' } | { state: 'error' } | { state: 'ready'; data: Data }

// Index, Rats-Indexe (Sessionstitel) und die neusten Köpfe (Fraktionen) erst, wenn armed
function useSearchData(lang: Lang, armed: boolean): DataState {
  const [res, setRes] = useState<{ lang: Lang; s: DataState } | null>(null)
  useEffect(() => {
    if (!armed) return
    let alive = true
    const councils = Promise.all(COUNCILS.map((c) => loadCouncilIndex(c).catch(() => null)))
    Promise.all([loadSearchIndex(lang), councils])
      .then(async ([index, idx]) => {
        const byCouncil: Data['councils'] = {}
        idx.forEach((x, i) => x && (byCouncil[COUNCILS[i]] = x))
        // Fraktionen aus dem Kopf der neusten Session pro Rat; fehlt er, ohne Fraktionen
        const heads: Data['heads'] = {}
        await Promise.all(
          COUNCILS.map(async (c) => {
            const id = byCouncil[c]?.legislatures.at(-1)?.sessions.at(-1)?.id
            if (id) heads[c] = await loadSessionHead(id).catch(() => undefined)
          }),
        )
        if (alive) setRes({ lang, s: { state: 'ready', data: { index, councils: byCouncil, heads } } })
      })
      .catch(() => alive && setRes({ lang, s: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [lang, armed])
  if (!armed) return { state: 'idle' }
  return res?.lang === lang ? res.s : { state: 'loading' }
}

interface PageEntry {
  label: string
  sub: string
  href: string
  icon: 'doc' | 'list'
}

interface Option {
  id: string
  href: string
}

// Alle Seiten, die die Suche kennt; gefiltert wird nach dem Namen (labelScore)
function pageEntries(data: Data, lang: Lang, m: Messages): PageEntry[] {
  const out: PageEntry[] = []
  const all = COUNCILS.flatMap((c) => (data.councils[c]?.legislatures ?? []).flatMap((l) => l.sessions))
  const scopes = [...new Set(all.map((s) => splitSessionId(s.id).scope))].sort().reverse()
  for (const scope of scopes) {
    const own = COUNCILS.map((c) => all.find((s) => s.id === `${c}-${scope}`)).filter((s): s is IndexedSession => !!s)
    const title = sessionTitle(own[0], lang, m)
    out.push({ label: title, sub: m.search.sessionBoth, href: sessionPagePath(lang, scope), icon: 'doc' })
    for (const s of own) {
      const c = splitSessionId(s.id).council
      out.push({ label: `${title} · ${m.council[c === 'nr' ? 'NR' : 'SR']}`, sub: m.search.councilPage, href: reportPath(lang, c, scope), icon: 'list' })
    }
  }
  for (const c of COUNCILS) {
    const name = m.council[c === 'nr' ? 'NR' : 'SR']
    for (const leg of [...(data.councils[c]?.legislatures ?? [])].reverse()) {
      const legName = m.scope.legislatureN(leg.number)
      if (leg.id) out.push({ label: `${legName} · ${name}`, sub: m.search.legislaturePage, href: reportPath(lang, c, `leg${leg.number}`), icon: 'doc' })
      if (leg.sessions.length) out.push({ label: `${m.nav.votes} · ${legName} · ${name}`, sub: m.search.votesListPage, href: sectionPath(lang, 'votes', c, `leg${leg.number}`), icon: 'list' })
    }
  }
  for (const c of COUNCILS) {
    const head = data.heads[c]
    const leg = data.councils[c]?.legislatures.at(-1)
    if (!head || !leg) continue
    const scope = leg.id ? `leg${leg.number}` : splitSessionId(head.id).scope
    for (const g of head.groups) {
      out.push({ label: `${pick(g.name, lang)} (${pick(g.abbr, lang)})`, sub: m.search.groupPage(m.council[c === 'nr' ? 'NR' : 'SR']), href: groupPath(lang, c, scope, g.code), icon: 'doc' })
    }
  }
  // Themenfelder: hervorgehoben auf der Bilanz der neusten Session des Nationalrats (sonst Ständerat)
  const target = COUNCILS.map((c) => ({ c, s: data.councils[c]?.legislatures.at(-1)?.sessions.at(-1) })).find((x) => x.s)
  if (target?.s) {
    const where = `${sessionTitle(target.s, lang, m)}, ${m.council[target.c === 'nr' ? 'NR' : 'SR']}`
    for (const f of data.index?.topicFields ?? []) {
      if (!f.label) continue
      out.push({ label: f.label, sub: m.search.topicPage(where), href: `${reportPath(lang, target.c, splitSessionId(target.s.id).scope)}?thema=${encodeURIComponent(f.id)}`, icon: 'doc' })
    }
  }
  for (const s of ['method', 'data', 'about', 'strategy', 'privacy'] as const) out.push({ label: m.nav[s], sub: m.search.docs[s], href: sectionPath(lang, s), icon: 'doc' })
  return out
}

function Marked({ text, q, typo }: { text: string; q: string; typo?: boolean }) {
  return (
    <>
      {markParts(text, markRanges(text, q, typo)).map(([s, hit], i) =>
        hit ? (
          <span key={i} className="hit">
            {s}
          </span>
        ) : (
          s
        ),
      )}
    </>
  )
}

const SearchIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" className="s-lupe">
    <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
    <path d="M16 16l4.5 4.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
)
const ClearIcon = () => (
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
    <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
  </svg>
)
const PageIcon = ({ kind }: { kind: 'doc' | 'list' }) =>
  kind === 'list' ? (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M5.5 4.5h7M5.5 8h7M5.5 11.5h7" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <circle cx="3" cy="4.5" r="0.9" fill="currentColor" />
      <circle cx="3" cy="8" r="0.9" fill="currentColor" />
      <circle cx="3" cy="11.5" r="0.9" fill="currentColor" />
    </svg>
  ) : (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M4 1.8h5l3 3v9.4H4z M9 1.8v3h3" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    </svg>
  )

export function SiteSearch() {
  const { lang, m } = useI18n()
  const uid = useId().replace(/:/g, '')
  const [query, setQuery] = useState('')
  const [armed, setArmed] = useState(false)
  const [focused, setFocused] = useState(false)
  const [dismissed, setDismissed] = useState(false) // Esc: Panel zu, Eingabe bleibt
  const [sheet, setSheet] = useState(false)
  // Auswahl und «Alle zeigen» gelten nur für die Eingabe, zu der sie gehören
  const [sel, setSel] = useState({ key: '', active: -1, expanded: false })
  const data = useSearchData(lang, armed)
  const boxRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const sheetInputRef = useRef<HTMLInputElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const sheetRef = useRef<HTMLDivElement>(null)
  const q = query.trim()
  const selKey = `${lang}|${q}`
  const active = sel.key === selKey ? sel.active : -1
  const expanded = sel.key === selKey && sel.expanded
  const setActive = (f: number | ((a: number) => number)) => setSel((x) => ({ key: selKey, expanded: x.key === selKey && x.expanded, active: typeof f === 'function' ? f(x.key === selKey ? x.active : -1) : f }))
  const setExpanded = (f: (e: boolean) => boolean) => setSel((x) => ({ key: selKey, active: x.key === selKey ? x.active : -1, expanded: f(x.key === selKey && x.expanded) }))

  const ready = data.state === 'ready' ? data.data : null
  const index = ready?.index ?? null
  const hits: Hit[] = useMemo(() => (index && q ? searchBusinesses(index, q) : []), [index, q])
  const sessions = useMemo(() => {
    const map = new Map<string, IndexedSession>()
    for (const c of COUNCILS) for (const l of ready?.councils[c]?.legislatures ?? []) for (const s of l.sessions) map.set(s.id, s)
    return map
  }, [ready])
  // Laufende Legislatur pro Rat: dorthin führen die Knöpfe unter «Abstimmungen»
  const currentLeg = useMemo(() => {
    const out: Partial<Record<CouncilSlug, { number: number; reports: Set<string> }>> = {}
    for (const c of COUNCILS) {
      const leg = ready?.councils[c]?.legislatures.at(-1)
      if (leg) out[c] = { number: leg.number, reports: new Set(leg.sessions.map((s) => s.id)) }
    }
    return out
  }, [ready])
  const chips = COUNCILS.flatMap((c) => {
    const leg = currentLeg[c]
    if (!leg) return []
    let n = 0
    for (const h of hits) for (const [rep, k] of Object.entries(h.row[5])) if (leg.reports.has(rep)) n += k
    return n ? [{ c, n, leg: leg.number }] : []
  })
  const votesTotal = chips.reduce((a, x) => a + x.n, 0)
  // Geschäfte mit Abstimmungen in der laufenden Legislatur eines Rats (Satz unter «Abstimmungen»)
  const legBusinesses = hits.filter((h) => Object.keys(h.row[5]).some((k) => COUNCILS.some((c) => currentLeg[c]?.reports.has(k)))).length
  const legNumbers = [...new Set(chips.map((x) => x.leg))]
  const allPages = useMemo(() => (ready ? pageEntries(ready, lang, m) : []), [ready, lang, m])
  const pages = useMemo(() => {
    if (!q) return []
    return allPages
      .map((p, i) => ({ p, i, s: labelScore(p.label, q) }))
      .filter((x) => x.s > 0)
      .sort((a, b) => b.s - a.s || a.i - b.i)
      .map((x) => x.p)
  }, [allPages, q])
  // Seit wann: frühester Beginn der Sessionen im Index
  const since = useMemo(() => {
    if (!index) return null
    const starts = COUNCILS.flatMap((c) => (index.sessions[c] ?? []).map((id) => sessions.get(`${c}-${id}`)?.start).filter((x): x is string => !!x))
    return starts.length ? formatMonthYear(starts.sort()[0], m) : null
  }, [index, sessions, m])

  const shownBiz = expanded ? hits : hits.slice(0, FIRST)
  const shownPages = pages.slice(0, PAGES)
  const chipHref = (c: CouncilSlug, leg: number) => `${sectionPath(lang, 'votes', c, `leg${leg}`)}?q=${encodeURIComponent(q)}`
  const options: Option[] = [
    ...shownBiz.map((h) => ({ id: `${uid}-b${h.row[0]}`, href: businessPath(lang, h.row[0]) })),
    ...chips.map((x) => ({ id: `${uid}-v${x.c}`, href: chipHref(x.c, x.leg) })),
    ...shownPages.map((p, i) => ({ id: `${uid}-p${i}`, href: p.href })),
  ]
  const optIndex = new Map(options.map((o, i) => [o.id, i]))
  const activeId = active >= 0 && active < options.length ? options[active].id : undefined

  const close = useCallback(() => {
    setSheet(false)
    setDismissed(true)
  }, [])
  // Navigation schliesst Panel und Dialog
  useEffect(() => {
    const onNav = () => {
      setSheet(false)
      setDismissed(true)
    }
    window.addEventListener(NAV_EVENT, onNav)
    window.addEventListener('popstate', onNav)
    return () => {
      window.removeEventListener(NAV_EVENT, onNav)
      window.removeEventListener('popstate', onNav)
    }
  }, [])

  const openSheet = () => {
    setArmed(true)
    setDismissed(false)
    setSheet(true)
  }
  // Taste «/»: Fokus ins Feld (am Handy öffnet sie den Dialog), nie aus einem Eingabefeld heraus
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return
      const t = e.target as HTMLElement | null
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return
      e.preventDefault()
      if (inputRef.current?.offsetParent) inputRef.current.focus()
      else openSheet()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  // Dialog: Fokus ins Feld, Seite dahinter ruht; beim Schliessen zurück auf den Knopf (ausser eine
  // Navigation hat ihn geschlossen oder der Fokus steht schon anderswo)
  useEffect(() => {
    if (!sheet) return
    const root = document.documentElement
    const prev = root.style.overflow
    root.style.overflow = 'hidden'
    sheetInputRef.current?.focus()
    const button = buttonRef.current
    const sheetEl = sheetRef.current
    return () => {
      root.style.overflow = prev
      const at = document.activeElement
      if (button && (!at || at === document.body || sheetEl?.contains(at))) button.focus()
    }
  }, [sheet])

  const go = (href: string) => {
    setSheet(false)
    setDismissed(true)
    inputRef.current?.blur()
    navigate(href)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    const n = options.length
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      setDismissed(false)
      if (!n) return
      setActive((a) => (e.key === 'ArrowDown' ? (a + 1) % n : a <= 0 ? n - 1 : a - 1))
    } else if (e.key === 'Enter') {
      const target = activeId ? options[active] : options[0]
      if (target && !dismissed) {
        e.preventDefault()
        go(target.href)
      }
    } else if (e.key === 'Escape' && !sheet) {
      // Im Dialog schliesst onSheetKey
      e.preventDefault()
      setDismissed(true)
      setActive(-1)
    }
  }

  // Aktive Zeile sichtbar halten
  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({ block: 'nearest' })
  }, [activeId])

  // Dialog: Esc schliesst ihn von überall (Fokus zurück auf die Lupe), Tab bleibt im Dialog
  const onSheetKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      close()
      return
    }
    if (e.key !== 'Tab' || !sheetRef.current) return
    const items = [...sheetRef.current.querySelectorAll<HTMLElement>('input, button, a[href]')].filter((x) => x.offsetParent)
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

  const panelOpen = !sheet && focused && !dismissed && q !== ''
  const showResults = sheet || panelOpen

  // Trefferzahl für Screenreader, kurz verzögert, damit nicht jeder Tastendruck spricht
  const [live, setLive] = useState('')
  const liveText = !showResults || !q || data.state !== 'ready' ? '' : hits.length + votesTotal + pages.length === 0 ? m.search.liveNone : m.search.live(hits.length, votesTotal, pages.length)
  useEffect(() => {
    const t = setTimeout(() => setLive(liveText), 400)
    return () => clearTimeout(t)
  }, [liveText])

  const listIds = [shownBiz.length && `${uid}-lb`, chips.length && `${uid}-lv`, shownPages.length && `${uid}-lp`].filter(Boolean).join(' ')

  const field = (inSheet: boolean) => {
    const expandedNow = inSheet ? q !== '' && options.length > 0 : panelOpen
    return (
      <div className={`site-search${inSheet || panelOpen ? ' is-open' : ''}`} role="search">
        <SearchIcon />
        <label className="visually-hidden" htmlFor={`${uid}-${inSheet ? 'qs' : 'q'}`}>
          {m.search.label}
        </label>
        <input
          ref={inSheet ? sheetInputRef : inputRef}
          id={`${uid}-${inSheet ? 'qs' : 'q'}`}
          type="search"
          role="combobox"
          aria-expanded={expandedNow}
          aria-controls={listIds || undefined}
          aria-autocomplete="list"
          aria-activedescendant={expandedNow ? activeId : undefined}
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="search"
          placeholder={m.search.placeholder}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setDismissed(false)
          }}
          onFocus={() => {
            setArmed(true)
            setFocused(true)
            setDismissed(false)
          }}
          onKeyDown={onKeyDown}
        />
        {!inSheet && !query && (
          <kbd className="s-kbd" aria-hidden="true">
            /
          </kbd>
        )}
        {query && (
          <button
            type="button"
            className="s-clear"
            aria-label={m.search.clear}
            title={m.search.clear}
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => {
              setQuery('')
              ;(inSheet ? sheetInputRef : inputRef).current?.focus()
            }}
          >
            <ClearIcon />
          </button>
        )}
      </div>
    )
  }

  const results = (inSheet: boolean) => {
    const keep = (e: React.MouseEvent) => e.preventDefault() // Fokus bleibt im Feld
    let body: ReactNode
    if (!q) body = null
    else if (data.state === 'loading' || data.state === 'idle')
      body = (
        <p className="s-empty" aria-busy="true">
          {m.search.loading}
        </p>
      )
    else if (data.state === 'error' || !index) body = <p className="s-empty">{m.search.error}</p>
    else if (!hits.length && !pages.length)
      body = (
        <p className="s-empty">
          {m.search.none(q, since ?? '')}{' '}
          <a href={m.search.curiaUrl} onMouseDown={keep}>
            {m.search.curia}
          </a>
        </p>
      )
    else
      body = (
        <>
          {hits.length > 0 && (
            <section className="s-group" aria-labelledby={`${uid}-gb`}>
              <div className="s-ghead">
                <h2 id={`${uid}-gb`}>{`${m.search.businesses} · ${hits.length}`}</h2>
                {hits.length > FIRST && (
                  <button type="button" className="link-button s-all" onMouseDown={keep} onClick={() => setExpanded((x) => !x)} aria-expanded={expanded} aria-controls={`${uid}-lb`}>
                    {expanded ? m.search.showFewer : m.search.showAll(hits.length)}
                  </button>
                )}
              </div>
              <ul className="s-list" role="listbox" id={`${uid}-lb`} aria-labelledby={`${uid}-gb`}>
                {shownBiz.map((h) => {
                  const [id, number, title, , topics, votes, last] = h.row
                  const oid = `${uid}-b${id}`
                  const councils = COUNCILS.filter((c) => Object.keys(votes).some((k) => k.startsWith(`${c}-`))).map((c) => m.council[c === 'nr' ? 'NR' : 'SR'])
                  const total = Object.values(votes).reduce((a, x) => a + x, 0)
                  const lastSession = sessions.get(`nr-${last}`) ?? sessions.get(`sr-${last}`)
                  const labels = topics
                    .map((t) => index.topicFields.find((f) => f.id === t)?.label)
                    .filter((x): x is string => !!x)
                    .slice(0, 2)
                  return (
                    <li
                      key={id}
                      id={oid}
                      role="option"
                      aria-selected={oid === activeId}
                      className={`s-opt s-biz${oid === activeId ? ' active' : ''}`}
                      onMouseDown={keep}
                      onClick={() => go(businessPath(lang, id))}
                      onMouseMove={() => active !== optIndex.get(oid) && setActive(optIndex.get(oid) ?? -1)}
                    >
                      <span className="s-num">{number ? <Marked text={number} q={q} /> : null}</span>
                      <span className="s-main">
                        <span className="s-title">{title ? <Marked text={title} q={q} typo={h.typo} /> : number}</span>
                        <span className="s-meta">
                          {[listJoin(councils, m), m.search.voteCount(total), lastSession ? m.search.last(sessionTitle(lastSession, lang, m)) : null].filter(Boolean).join(' · ')}
                        </span>
                        {labels.length > 0 && (
                          <span className="s-topics">
                            {labels.map((l) => (
                              <span key={l} className="s-topic">
                                {l}
                              </span>
                            ))}
                          </span>
                        )}
                      </span>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {chips.length > 0 && (
            <section className="s-group" aria-labelledby={`${uid}-gv`}>
              <div className="s-ghead">
                <h2 id={`${uid}-gv`}>{`${m.search.votes} · ${votesTotal}`}</h2>
              </div>
              <p className="s-meta s-note" id={`${uid}-nv`}>
                {m.search.votesNote(legBusinesses, listJoin(legNumbers.map((n) => m.scope.legislatureN(n)), m))}
              </p>
              <ul className="s-chips" role="listbox" id={`${uid}-lv`} aria-labelledby={`${uid}-gv`} aria-describedby={`${uid}-nv`} aria-orientation="horizontal">
                {chips.map((x) => {
                  const oid = `${uid}-v${x.c}`
                  return (
                    <li
                      key={x.c}
                      id={oid}
                      role="option"
                      aria-selected={oid === activeId}
                      className={`s-opt s-chip${oid === activeId ? ' active' : ''}`}
                      onMouseDown={keep}
                      onClick={() => go(chipHref(x.c, x.leg))}
                    >
                      {m.council[x.c === 'nr' ? 'NR' : 'SR']} <b>{x.n}</b>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {shownPages.length > 0 && (
            <section className="s-group" aria-labelledby={`${uid}-gp`}>
              <div className="s-ghead">
                <h2 id={`${uid}-gp`}>{`${m.search.pages} · ${pages.length}`}</h2>
              </div>
              <ul className="s-list" role="listbox" id={`${uid}-lp`} aria-labelledby={`${uid}-gp`}>
                {shownPages.map((p, i) => {
                  const oid = `${uid}-p${i}`
                  return (
                    <li
                      key={p.href + p.label}
                      id={oid}
                      role="option"
                      aria-selected={oid === activeId}
                      className={`s-opt s-row${oid === activeId ? ' active' : ''}`}
                      onMouseDown={keep}
                      onClick={() => go(p.href)}
                      onMouseMove={() => active !== optIndex.get(oid) && setActive(optIndex.get(oid) ?? -1)}
                    >
                      <span className="s-ico">
                        <PageIcon kind={p.icon} />
                      </span>
                      <span className="s-main">
                        <span>
                          <Marked text={p.label} q={q} />
                        </span>
                        <small>{p.sub}</small>
                      </span>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
        </>
      )
    const foot = index && since ? m.search.scope(index.businesses.length, since) : null
    return (
      <>
        {body}
        {(body || inSheet) && (
          <div className="s-foot">
            {!inSheet && (
              <span className="s-keys" aria-hidden="true">
                <kbd>↑</kbd> <kbd>↓</kbd> {m.search.keyChoose} · <kbd>Enter</kbd> {m.search.keyOpen} · <kbd>Esc</kbd> {m.search.keyClose}
              </span>
            )}
            {foot && <span>{foot}</span>}
          </div>
        )}
      </>
    )
  }

  return (
    <>
      <div
        className="s-box"
        ref={boxRef}
        onBlur={(e) => {
          if (!boxRef.current?.contains(e.relatedTarget as Node | null)) setFocused(false)
        }}
      >
        {field(false)}
        {panelOpen && (
          <div className="s-panel" aria-label={m.search.results} role="region">
            {results(false)}
          </div>
        )}
      </div>
      <button type="button" className="search-btn" ref={buttonRef} aria-label={m.search.open} title={m.search.open} aria-haspopup="dialog" aria-expanded={sheet} onClick={openSheet}>
        <SearchIcon />
      </button>
      {/* Bei offenem Dialog steht die Statuszeile im Dialog (aria-modal blendet alles andere aus) */}
      {!sheet && (
        <span className="visually-hidden" role="status" aria-live="polite">
          {live}
        </span>
      )}
      {panelOpen && createPortal(<div className="s-dim" aria-hidden="true" onMouseDown={() => setDismissed(true)} />, document.body)}
      {sheet &&
        createPortal(
          <div className="s-sheet" role="dialog" aria-modal="true" aria-label={m.search.label} ref={sheetRef} onKeyDown={onSheetKey}>
            <div className="s-sheet-head">
              {field(true)}
              <button type="button" className="s-cancel" onClick={close}>
                {m.search.cancel}
              </button>
            </div>
            <div className="s-sheet-body">{results(true)}</div>
            <span className="visually-hidden" role="status" aria-live="polite">
              {live}
            </span>
          </div>,
          document.body,
        )}
    </>
  )
}
