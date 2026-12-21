import { useCallback, useEffect, useId, useMemo, useRef } from 'react'
import type { BusinessAcross, BusinessVorlagen, CouncilKey, GroupCode, VorlagenFedlex, VorlageSentence } from '../data/types'
import { formatDay, formatDayMonth, useI18n } from '../i18n'
import { plainNumeral } from '../i18n/subjects'
import { AiIcon } from '../icons/ui'
import { Link } from '../layout/Link'
import { keptScroll, useKept } from '../lib/keep'
import { prefersReducedMotion } from '../lib/motion'
import { isBusinessKey } from '../lib/keyVote'
import { type DecisionClass, type DraftJourney, inCouncils, journeyOfDraft, reiseOf, stepsOf } from '../lib/reise'
import { businessPath, sectionPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { localizedUrl } from '../lib/votes'
import { type Debate, type PlacedVote, type VlChapter, type VlDraft, type VlEntry, chaptersOf, debateId, debateRows, debatesOf, draftAnchor, isReviewed, parseVoteAnchor, voteAnchor, navUseful, sentenceIn, shortTitles, vorlagenView } from '../lib/vorlagen'
import { chapterName } from '../lib/vorlagenText'
import { DraftSteps } from './Reise'
import { StationRow } from './StationRow'
import { type VlNavDraft, VorlagenNav } from './VorlagenNav'

// Karten je Vorlage («Weg und Abstimmungen») auf der Geschäftsseite und die Einordnung auf der Abstimmung (Tafeln
// DSVorlagenGeschaeft, DSVorlagenGeschaeftMobil, DSVorlagenAbstimmung, 20.12.2026). Die Sätze sind
// KI-Texte (docs/texte.md «Kurzbeschriebe zu Vorlagen»): immer mit Chip, getrennt von den amtlichen
// Angaben; in jeder Vorlage Kapitel nach dem amtlichen Gegenstand, daneben das Verzeichnis
// (viz/VorlagenNav.tsx, Tafel GeschaeftNavigation, 21.12.2026). Schlüssel, Sachüberschrift und Belege nur auf Deutsch (lang="de"). Gegenstand und Titel amtlich.

type Msgs = ReturnType<typeof useI18n>['m']
const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

// «Debatte im Nationalrat, 10. Dezember 2026», bei mehreren am selben Tag mit Teil; leer ohne Rat und Tag im Export
const debateLabel = (d: Debate | undefined, m: Msgs) => (d?.council && d.date ? m.vorlagen.debate(m.council[COUNCIL[d.council]], formatDay(d.date, m, true), d.part) : '')

// Kennzeichnung am Satz wie bei den KI-Texten (viz/AiText.tsx Chip), eigener Wortlaut für Leseprogramme
export function VlChip({ reviewed }: { reviewed: boolean }) {
  const { m } = useI18n()
  const label = reviewed ? m.vorlagen.chipLabelReviewed : m.vorlagen.chipLabel
  return (
    <>
      <span className="ai-chip" aria-hidden="true" title={label}>
        {reviewed ? m.ai.chip : m.ai.chipUnreviewed}
      </span>
      <span className="visually-hidden">{`${label}${m.punct.colon}`}</span>
    </>
  )
}

// Ein Satz (Vorlage oder Artikel) mit Belegen zum Aufklappen
// plain: ohne Rahmen und Zeichen, als Fliesstext in der Karte der Vorlage
export function VlSentence({ s, bulletin = [], debates, reviewed, keptId, plain = false }: { s: VorlageSentence; bulletin?: string[]; debates?: Map<string, Debate>; reviewed: boolean; keptId: string; plain?: boolean }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useKept(`vl:ev:${keptId}`, false)
  const evId = useId()
  const shown = sentenceIn(s, lang)
  const quotes = s.quotes.filter((q) => q.text.trim())
  const links = bulletin.flatMap((u, i) => {
    const href = localizedUrl(u, lang)
    return href ? [{ href, label: debateLabel(debates?.get(debateId(u)), m) || (bulletin.length > 1 ? m.vorlagen.bulletinN(i + 1) : m.vorlagen.bulletin) }] : []
  })
  const hasEvidence = quotes.length > 0 || links.length > 0
  return (
    <div className={`vl-sent${plain ? ' is-plain' : ''}`}>
      {!plain && (
        <span className="rd-ai-icon vl-sent-icon" aria-hidden="true">
          <AiIcon size={16} />
        </span>
      )}
      <div className="vl-sent-main">
        <p className="vl-sent-text">
          <VlChip reviewed={reviewed} />
          <span lang={shown.lang !== lang ? shown.lang : undefined}>{shown.text}</span>
          {shown.lang !== lang && <span className="vl-only-de"> ({m.vorlagen.onlyGerman})</span>}
        </p>
        {hasEvidence && (
          <button type="button" className="link vl-ev-btn" aria-expanded={open} aria-controls={evId} onClick={() => setOpen((o) => !o)}>
            {open ? m.vorlagen.evidenceHide : quotes.length ? m.vorlagen.evidenceShow(quotes.length) : m.vorlagen.sources}
          </button>
        )}
        {hasEvidence && (
          <div className="vl-ev" id={evId} hidden={!open}>
            {quotes.length > 0 && (
              <>
                <p className="vl-ev-note">{m.vorlagen.evidenceNote}</p>
                <ul className="vl-quotes">
                  {quotes.map((q, i) => (
                    <li key={i}>
                      <blockquote lang="de">
                        <p>{m.guide.quote(q.text.trim())}</p>
                      </blockquote>
                      {q.source && m.vorlagen.quoteSource[q.source] && <span className="vl-q-src">{m.vorlagen.quoteSource[q.source]}</span>}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {links.length > 0 && (
              <p className="vl-ev-links">
                {links.map((l) => (
                  <a key={l.href} href={l.href} target="_blank" rel="noreferrer">
                    {l.label}
                  </a>
                ))}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

// Kennzeichnung des Abschnitts: Herkunft, Modell, Prüfstatus und Methode
function VlNote({ v }: { v: BusinessVorlagen }) {
  const { lang, m } = useI18n()
  const reviewed = isReviewed(v, lang)
  const g = v.generated
  const model = g.label ?? g.model
  const made = [
    g.date && model ? m.vorlagen.made(formatDay(g.date, m, true), model) : '',
    g.checker ? m.vorlagen.checked(g.checker) : '',
    reviewed && v.review.date ? m.vorlagen.reviewed(formatDay(v.review.date, m, true)) : reviewed ? '' : m.vorlagen.unreviewed,
  ].filter(Boolean)
  return (
    <div className="vl-note">
      <p className="rd-ai-note">
        <span className="rd-ai-icon" aria-hidden="true">
          <AiIcon size={18} />
        </span>
        <span className="rd-ai-text">
          <strong>{reviewed ? m.vorlagen.noteReviewed : m.vorlagen.noteUnreviewed}</strong>
          <span>{m.vorlagen.noteText}</span>
        </span>
      </p>
      <p className="ai-label vl-made">
        {made.join(' ')} <Link href={`${sectionPath(lang, 'method')}#ai-texts`}>{m.ai.method}</Link>
      </p>
    </div>
  )
}

// Entwurf des Bundesrats im Bundesblatt, bei seiner Vorlage (Datei auf Deutsch)
function DraftSource({ f }: { f: VorlagenFedlex }) {
  const { m } = useI18n()
  const note = [f.bbl, /\.pdf$/i.test(f.url) ? 'PDF' : ''].filter(Boolean).join(', ')
  return (
    <p className="vl-draft-src">
      <a href={f.url} target="_blank" rel="noreferrer" hrefLang="de">
        {m.vorlagen.draftLink}
      </a>
      {note && ` (${note})`}
    </p>
  )
}
const draftSources = (v: BusinessVorlagen | null, number: number | null) => (number == null ? [] : (v?.source.fedlex ?? []).filter((f) => f.kind === 'entwurf' && f.draft === number))

// Debatten je Rat und Session, darin je Tag, mit Downloaddatum (docs/texte.md, Export Punkt 7). Ohne Rat und Tag im
// Export die einfache Liste. Was schon oben steht (Angaben zum Geschäft, Karten der Vorlagen), fällt hier weg.
function VlSources({ v, item }: { v: BusinessVorlagen; item: BusinessAcross }) {
  const { lang, m } = useI18n()
  const s = v.source
  const debates = [...debatesOf(s.bulletin).values()]
  const rows = debateRows(debates, item.stations)
  const urls = item.business.urls
  const cards = useMemo(() => new Set(draftsOf(item, v, null).map((x) => x.d.number)), [item, v])
  const items: { href: string; label: string }[] = []
  const biz = urls?.curiaVista ? null : localizedUrl(s.business.url, lang)
  if (biz) items.push({ href: biz, label: m.vorlagen.sourceBusiness })
  for (const d of debates) if (!d.council) items.push({ href: localizedUrl(d.url, lang)!, label: debates.length > 1 ? m.vorlagen.bulletinN(d.n) : m.vorlagen.bulletin })
  for (const f of s.fedlex) {
    const bbl = f.bbl ?? ''
    if (f.kind === 'botschaft' && !urls?.message) items.push({ href: f.url, label: bbl ? m.vorlagen.botschaft(bbl) : m.vorlagen.quoteSource.botschaft })
    else if (f.kind === 'entwurf' && !cards.has(f.draft)) items.push({ href: f.url, label: m.vorlagen.entwurf(f.draft != null ? String(f.draft) : '', bbl).replace(' ()', '') })
  }
  const link = (d: Debate, text: string) => (
    <a key={d.url} href={localizedUrl(d.url, lang)!} target="_blank" rel="noreferrer" aria-label={debateLabel(d, m)}>
      {text}
    </a>
  )
  return (
    <div className="vl-sources">
      <h3 className="vl-sources-h">{debates.length ? m.vorlagen.debates : m.vorlagen.sources}</h3>
      {rows.length > 0 && (
        <>
          <p className="vl-sources-note">{[m.vorlagen.debatesNote, debates.some((d) => d.part != null) ? m.vorlagen.debatesParts : ''].filter(Boolean).join(' ')}</p>
          <ul className="vl-debates">
            {rows.map((r) => (
              <li key={`${r.council}-${r.session?.sessionId ?? r.year}`}>
                <p className="vl-debates-k">
                  <strong>{m.council[COUNCIL[r.council]]}</strong>
                  <span>{r.session ? sessionTitle(r.session, lang, m) : r.year}</span>
                </p>
                <ul className="vl-debates-days">
                  {r.days.map(({ date, debates: list }) => (
                    <li key={date} className="vl-debate">
                      {list.length === 1 ? (
                        link(list[0], formatDayMonth(date, m))
                      ) : (
                        <>
                          <span>{formatDayMonth(date, m)}</span>
                          {list.map((d) => link(d, String(d.part)))}
                        </>
                      )}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
      {items.length > 0 && (
        <ul className="vl-sources-list">
          {items.map((it) => (
            <li key={it.href + it.label}>
              <a href={it.href} target="_blank" rel="noreferrer">
                {it.label}
              </a>
            </li>
          ))}
        </ul>
      )}
      <p className="vl-sources-note">
        {m.vorlagen.sourceLine} {s.downloadedAt ? m.vorlagen.downloaded(formatDay(s.downloadedAt.slice(0, 10), m, true)) : ''}
      </p>
    </div>
  )
}

interface Patterns {
  council: CouncilKey
  majority: GroupCode[][]
}

// Bis zu so vielen Abstimmungen stehen ohne Artikelsätze alle in der Karte, mit Artikelsätzen am Handy gleich
// aufgeklappt unter ihren Artikeln (reine Darstellung)
const ALL_SHOWN_MAX = 3

interface DraftView {
  d: VlDraft
  journey: DraftJourney
  id: string
  chapters: VlChapter[]
  few: boolean // wenige Abstimmungen
  flat: boolean // keine Sätze zu Artikeln, und die Zeilen der Karte zeigen schon alles: ohne Kapitel und Knopf
  sources: VorlagenFedlex[] // Entwurf im Bundesblatt
  title: string
  titleLang: 'de' | undefined
}

// Ein Kapitel mit nur einem Eintrag ohne eigenen Namen (ganze Vorlage, weitere, «Anhang 5»): Der Titel des
// Kapitels genügt, der Knopf am Handy steht dort
const soloOf = (c: VlChapter): VlEntry | null => (c.entries.length === 1 && (c.entries[0].label == null || c.entries[0].label === c.label) ? c.entries[0] : null)

// Was ein Anker der Seite öffnet: die Vorlage und am Handy den Artikel (oder das Kapitel mit einem Eintrag)
function targetOf(views: DraftView[], id: string): { draft: string; entry: string | null } | null {
  for (const v of views) {
    if (v.id === id) return { draft: v.id, entry: null }
    if (v.flat) continue
    for (const c of v.chapters) {
      if (c.id === id) return { draft: v.id, entry: soloOf(c)?.id ?? null }
      const e = soloOf(c) ? undefined : c.entries.find((x) => x.id === id)
      if (e) return { draft: v.id, entry: e.id }
    }
  }
  return null
}

const hashId = () => {
  try {
    return typeof location === 'undefined' ? '' : decodeURIComponent(location.hash.slice(1))
  } catch {
    return '' // kein gültiger Anker
  }
}

// Anker der Adresse. Der Link der Abstimmungsseite nennt die Abstimmung (voteAnchor): Ziel ist ihr Artikel oder
// Kapitel, sonst die Vorlage
function hashTarget(views: DraftView[]): string {
  const id = hashId()
  // Kapitel und Artikel einer Vorlage ohne sichtbare Kapitel: der Anker führt zur Vorlage
  const flat = views.find((v) => v.flat && v.chapters.some((c) => c.id === id || c.entries.some((e) => e.id === id)))
  if (flat) return flat.id
  const ref = parseVoteAnchor(id)
  if (!ref) return id
  const chapters = views.flatMap((v) => (v.flat ? [] : v.chapters))
  for (const c of chapters)
    for (const e of c.entries) if (e.votes.some((p) => p.council === ref.council && p.vote.id === ref.voteId)) return soloOf(c) ? c.id : e.id
  return ref.draft
}

// Gleiten nur auf kurzen Wegen: über viele Kapitel hinweg wäre es lang und unruhig
const SMOOTH_SCREENS = 2.5
// So lange nach dem Öffnen eines Links mit Anker nachrichten (Schriften, nachgeladene Namen der Mehrheiten)
const SETTLE_MS = 3000

function scrollToTarget(id: string, smooth: boolean): HTMLElement | null {
  const el = document.getElementById(id)
  if (!el) return null
  const near = Math.abs(el.getBoundingClientRect().top) < window.innerHeight * SMOOTH_SCREENS
  el.scrollIntoView({ block: 'start', behavior: smooth && near && !prefersReducedMotion() ? 'smooth' : 'instant' })
  return el
}

// Geschäfte ohne Kurzbeschriebe: dieselbe Gliederung ohne Sätze, Kennzeichnung und Quellen
const NO_VORLAGEN: BusinessVorlagen = {
  ai: false,
  drafts: [],
  review: { status: '', date: null, languages: [] },
  generated: { date: null, model: null, label: null, family: null, checker: null, configVersion: null, promptVersion: null },
  source: { downloadedAt: null, business: { url: null, downloadedAt: null }, bulletin: [], fedlex: [] },
}

// Vorlagen des Abschnitts mit ihrer Reise: alle mit einer Abstimmung oder einem Beschluss, nach Nummer; das Paket
// (Nummer 0) und Abstimmungen ohne Vorlage zuletzt
export function draftsOf(item: BusinessAcross, vorlagen: BusinessVorlagen | null, classes: Map<string, DecisionClass> | null): { d: VlDraft; journey: DraftJourney }[] {
  const reise = reiseOf(item, classes)
  const list = vorlagenView(item.stations, vorlagen ?? NO_VORLAGEN, item.business.drafts)
  // Vorstoss: keine Vorlage mit Nummer, die Beschlüsse zum Geschäft und seine Abstimmungen sind ein Weg
  const only = reise.rows.length === 1 && !reise.rows[0].number ? reise.rows[0] : null
  if (only && list.length === 1 && list[0].number == null) return [{ d: list[0], journey: journeyOfDraft(only, list[0].votes) }]
  const known = new Set(list.map((d) => d.number))
  for (const r of reise.rows) if (!known.has(r.number)) list.push({ number: r.number, title: r.title, draft: null, groups: [], votes: [] })
  return list
    .sort((a, b) => (a.number || Infinity) - (b.number || Infinity) || 0)
    .map((d) => ({ d, journey: journeyOfDraft(reise.rows.find((r) => r.number != null && r.number === d.number) ?? null, d.votes) }))
    .filter((x) => x.journey.rounds.length > 0)
}

// Abschnitt der Geschäftsseite: jede Vorlage eine Karte mit Satz, Reise und entscheidenden Abstimmungen, alle
// Abstimmungen zugeklappt (bei einer einzigen Vorlage offen); ein Anker (#vorlage-1, auch eines Kapitels oder Artikels) öffnet seine
// Vorlage. Offen und zu merkt lib/keep.ts pro Verlaufseintrag.
export function VorlagenVotes({ item, vorlagen, classes, patterns }: { item: BusinessAcross; vorlagen: BusinessVorlagen | null; classes: Map<string, DecisionClass> | null; patterns: Patterns[] }) {
  const { lang, m } = useI18n()
  const views = useMemo<DraftView[]>(
    () =>
      draftsOf(item, vorlagen, classes).map(({ d, journey }) => {
        const own = (d.title?.[lang] ?? '').trim()
        const de = (d.title?.de ?? '').trim()
        const chapters = chaptersOf(d)
        const few = d.votes.length <= ALL_SHOWN_MAX
        return {
          d,
          journey,
          id: draftAnchor(d.number),
          chapters,
          few,
          flat: (few || d.votes.every((p) => isBusinessKey(p.vote))) && !chapters.some((c) => c.entries.some((e) => e.articles.length)),
          sources: draftSources(vorlagen, d.number),
          title: own || de || (d.number == null ? m.rd.biz.loose : m.rd.biz.draft(String(d.number))),
          titleLang: !own && de ? 'de' : undefined,
        }
      }),
    [item, vorlagen, classes, lang, m],
  )
  const sole = views.length === 1
  const first = useMemo(() => targetOf(views, hashTarget(views)), [views])
  const [open, setOpen] = useKept<Record<string, boolean>>('vl:open', {})
  const [entriesOpen, setEntriesOpen] = useKept<Record<string, boolean>>('vl:grp', {})
  const reviewed = !!vorlagen && isReviewed(vorlagen, lang)
  const running = inCouncils(item.business)
  const debates = useMemo(() => debatesOf(vorlagen?.source.bulletin ?? []), [vorlagen])
  const isOpen = (v: DraftView) => v.flat || (open[v.id] ?? (sole || first?.draft === v.id))
  const isEntryOpen = (v: DraftView, id: string) => entriesOpen[id] ?? (sole || v.few || first?.entry === id)

  const listRef = useRef<HTMLDivElement>(null)
  // Ziel des letzten Sprungs, bis jemand selbst scrollt (viz/VorlagenNav.tsx)
  const pin = useRef<string | null>(null)

  // Sprung aus dem Verzeichnis: öffnen, Adresse teilbar machen, unter den Kopf scrollen, Fokus auf den Titel
  const go = useCallback(
    (id: string) => {
      const t = targetOf(views, id)
      if (!t) return
      setOpen((o) => ({ ...o, [t.draft]: true }))
      if (t.entry) setEntriesOpen((o) => ({ ...o, [t.entry!]: true }))
      history.replaceState(history.state, '', `#${id}`)
      pin.current = id
      // Erst nach dem Zeichnen: die Vorlage ist dann offen und das Blatt zu
      requestAnimationFrame(() => {
        const el = scrollToTarget(id, true)
        el?.querySelector<HTMLElement>('h3, h4, h5')?.focus({ preventScroll: true })
      })
    },
    [views, setOpen, setEntriesOpen],
  )

  // Geteilter Link: nach dem Tausch des vorgerenderten Inhalts zum Anker, auch wenn sich die Höhe darüber
  // noch ändert. Zurück und Neuladen: die gemerkte Stelle gewinnt (keptScroll).
  useEffect(() => {
    const id = hashTarget(views)
    const list = listRef.current
    if (!list || (id !== 'all-votes' && !targetOf(views, id)) || keptScroll()) return
    let ro: ResizeObserver | null = null
    let timer = 0
    const start = () => {
      if (keptScroll()) return
      pin.current = id
      const align = () => {
        if (pin.current === id) scrollToTarget(id, false)
      }
      requestAnimationFrame(align)
      ro = new ResizeObserver(align)
      ro.observe(document.body)
      timer = window.setTimeout(() => ro?.disconnect(), SETTLE_MS)
    }
    if (document.getElementById('root')?.hasAttribute('data-ready')) start()
    else document.addEventListener('politmap:ready', start, { once: true })
    return () => {
      document.removeEventListener('politmap:ready', start)
      ro?.disconnect()
      clearTimeout(timer)
    }
    // Nur beim Anlegen: danach springen go und hashchange
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onHash = () => go(hashTarget(views))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [go, views])

  const nav = useMemo(() => {
    if (!navUseful(views)) return null
    const short = shortTitles(views.map((v) => v.title))
    return views.map(
      (v, i): VlNavDraft => ({ id: v.id, number: v.d.number, title: v.title, short: short[i], titleLang: v.titleLang, votes: v.d.votes.length, chapters: v.flat ? [] : v.chapters, open: v.flat || (open[v.id] ?? (sole || first?.draft === v.id)) }),
    )
  }, [views, open, first, sole])

  return (
    <div className="vl" id="all-votes">
      <div className={nav ? 'vl-cols' : undefined}>
        {nav && <VorlagenNav drafts={nav} rootRef={listRef} pin={pin} onGo={go} />}
        <div className="vl-list" ref={listRef}>
          {views.map((v) => (
            <VlDraftCard
              key={v.id}
              view={v}
              sole={sole}
              running={running}
              item={item}
              patterns={patterns}
              reviewed={reviewed}
              debates={debates}
              open={isOpen(v)}
              onToggle={() => setOpen((o) => ({ ...o, [v.id]: !isOpen(v) }))}
              isEntryOpen={(id) => isEntryOpen(v, id)}
              toggleEntry={(id) => setEntriesOpen((o) => ({ ...o, [id]: !isEntryOpen(v, id) }))}
              m={m}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

// Fuss des Abschnitts: Kennzeichnung der KI-Sätze und Quellen
export function VorlagenFoot({ vorlagen, item }: { vorlagen: BusinessVorlagen; item: BusinessAcross }) {
  return (
    <div className="vl-foot">
      <VlNote v={vorlagen} />
      <VlSources v={vorlagen} item={item} />
    </div>
  )
}

interface EntryProps {
  item: BusinessAcross
  patterns: Patterns[]
  reviewed: boolean
  debates: Map<string, Debate>
  isEntryOpen: (id: string) => boolean
  toggleEntry: (id: string) => void
  m: Msgs
}

// Karte einer Vorlage: Titel, Satz, Entwurf, Schritte, entscheidende Abstimmungen, dann der Knopf für alle. Sind alle offen,
// weichen die entscheidenden Zeilen, damit keine Abstimmung zweimal dasteht.
function VlDraftCard({ view, sole, running, open, onToggle, ...rest }: { view: DraftView; sole: boolean; running: boolean; open: boolean; onToggle: () => void } & EntryProps) {
  const { d, journey, id, chapters, flat, sources, title, titleLang } = view
  const { item, patterns, reviewed, m } = rest
  const hId = useId()
  const bodyId = useId()
  const kicker = d.number && !sole ? m.rd.biz.draft(String(d.number)) : ''
  const steps = useMemo(() => stepsOf(journey, running), [journey, running])
  const rows = flat ? d.votes : open ? [] : d.votes.filter((p) => isBusinessKey(p.vote))
  return (
    <article className={`card vl-draft${open && !flat ? ' is-open' : ''}`} id={id} data-vl="draft" aria-labelledby={hId}>
      <div className="vl-draft-t">
        {kicker && <p className="vl-kicker">{kicker}</p>}
        {/* Einzige Vorlage: der Titel steht schon im Kopf der Seite */}
        <h3 id={hId} className={sole ? 'visually-hidden' : undefined} lang={titleLang} tabIndex={-1}>
          {title}
        </h3>
        {d.draft?.sentence && <VlSentence s={d.draft.sentence} reviewed={reviewed} keptId={id} plain />}
        {sources.map((f) => (
          <DraftSource key={f.url} f={f} />
        ))}
      </div>
      <DraftSteps steps={steps} />
      {rows.length > 0 && <VoteRows votes={rows} label={flat ? m.rd.biz.allVotesRow : m.vorlagen.keyVotes} item={item} patterns={patterns} withMajority={false} />}
      {!flat && (
        <button type="button" className="btn btn-secondary vl-all" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
          <span>{open ? m.vorlagen.hide : m.vorlagen.show(d.votes.length)}</span>
          {kicker && <span className="visually-hidden">{`, ${kicker}`}</span>}
          <svg className="rd-chev" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      )}
      {!flat && (
        <div className="vl-body" id={bodyId} hidden={!open}>
          {chapters.map((c) => (
            <VlChapterBlock key={c.id} c={c} loose={d.number == null} {...rest} />
          ))}
        </div>
      )}
    </article>
  )
}

function VoteRows({ votes, id, label, item, patterns, withMajority }: { votes: PlacedVote[]; id?: string; label?: string; item: BusinessAcross; patterns: Patterns[]; withMajority?: boolean }) {
  return (
    <ul className="rd-rows vl-rows" id={id} aria-label={label}>
      {votes.map((p) => (
        <StationRow
          key={`${p.council}-${p.vote.id}`}
          v={p.vote}
          lane={p.council}
          scope={String(p.sessionId)}
          groups={item.groups[p.council] ?? []}
          majorities={patterns.find((x) => x.council === p.council)?.majority ?? []}
          withCouncil
          withDraft={false}
          withMajority={withMajority}
        />
      ))}
    </ul>
  )
}

function VlChapterBlock({ c, loose, ...rest }: { c: VlChapter; loose: boolean } & EntryProps) {
  const { m, isEntryOpen, toggleEntry } = rest
  const rowsId = useId()
  const name = chapterName(c, loose, m)
  const solo = soloOf(c)
  return (
    <div className="vl-chapter" id={c.id} data-vl="chapter">
      <div className="vl-ch-head">
        <div className="vl-ch-t">
          <h4 lang={name.lang} tabIndex={-1}>
            {name.text}
          </h4>
          <span className="vl-ch-n">{c.votes ? m.businessPage.votes(c.votes) : m.vorlagen.noVotes}</span>
        </div>
        {solo && solo.votes.length > 0 && <EntryToggle label={name.text} lang={name.lang} open={isEntryOpen(solo.id)} rowsId={rowsId} onToggle={() => toggleEntry(solo.id)} m={m} />}
      </div>
      {solo ? (
        <div className={`vl-entry${isEntryOpen(solo.id) ? ' is-open' : ''}`}>
          <EntryBody e={solo} rowsId={rowsId} {...rest} />
        </div>
      ) : (
        c.entries.map((e) => <VlEntryBlock key={e.id} e={e} {...rest} />)
      )}
    </div>
  )
}

// Nur am Handy sichtbar (Tafel DSVorlagenGeschaeftMobil): klappt die Abstimmungen des Artikels auf
function EntryToggle({ label, lang, open, rowsId, onToggle, m }: { label: string; lang: 'de' | undefined; open: boolean; rowsId: string; onToggle: () => void; m: Msgs }) {
  return (
    <button type="button" className="vl-round vl-entry-toggle" aria-expanded={open} aria-controls={rowsId} onClick={onToggle}>
      <span className="visually-hidden">
        {`${m.vorlagen.articleShow}${m.punct.colon}`}
        <span lang={lang}>{label}</span>
      </span>
      <svg className="rd-chev" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  )
}

function VlEntryBlock({ e, ...rest }: { e: VlEntry } & EntryProps) {
  const { m, isEntryOpen, toggleEntry } = rest
  const rowsId = useId()
  const open = isEntryOpen(e.id)
  const label = e.label ? plainNumeral(e.label) : m.vorlagen.restNote
  const labelLang = e.label ? 'de' : undefined
  return (
    <div className={`vl-entry${open ? ' is-open' : ''}`} id={e.id} data-vl="entry">
      <div className="vl-entry-head">
        <div className="vl-entry-t">
          <h5 lang={labelLang} tabIndex={-1}>
            {label}
          </h5>
          {e.heading && (
            <p className="vl-heading" lang="de">
              {e.heading}
            </p>
          )}
          <p className="vl-entry-n">{e.votes.length ? m.businessPage.votes(e.votes.length) : m.vorlagen.noVotes}</p>
        </div>
        {e.votes.length > 0 && <EntryToggle label={label} lang={labelLang} open={open} rowsId={rowsId} onToggle={() => toggleEntry(e.id)} m={m} />}
      </div>
      <EntryBody e={e} rowsId={rowsId} {...rest} />
    </div>
  )
}

function EntryBody({ e, rowsId, item, patterns, reviewed, debates }: { e: VlEntry; rowsId: string } & EntryProps) {
  return (
    <>
      {e.articles.map((a) => (
        <div key={a.key} className="vl-part">
          {/* Mehrere Sätze zum selben Artikel (die Räte bezeichnen ihn verschieden): amtliche Bezeichnung dazu */}
          {e.articles.length > 1 && (
            <p className="vl-part-key" lang="de">
              {plainNumeral(a.key)}
            </p>
          )}
          <VlSentence s={a.sentence} bulletin={a.bulletin} debates={debates} reviewed={reviewed} keptId={e.articles.length > 1 ? `${e.id}:${a.key}` : e.id} />
        </div>
      ))}
      {e.votes.length > 0 && <VoteRows votes={e.votes} id={rowsId} item={item} patterns={patterns} />}
    </>
  )
}

// Einordnung auf der Abstimmung (Tafel DSVorlagenAbstimmung): Vorlage › Artikel · Sachüberschrift,
// darunter der Satz zum Artikel (sonst zur Vorlage) und der Link zurück zur Geschäftsseite
export function VorlagePlace({
  vorlagen,
  draft,
  article,
  businessId,
  council,
  voteId,
}: {
  vorlagen: BusinessVorlagen
  draft: BusinessVorlagen['drafts'][number]
  article: BusinessVorlagen['drafts'][number]['articles'][number] | null
  businessId: number
  council: CouncilKey
  voteId: string
}) {
  const { lang, m } = useI18n()
  const reviewed = isReviewed(vorlagen, lang)
  const debates = useMemo(() => debatesOf(vorlagen.source.bulletin), [vorlagen])
  const titleOwn = (draft.title[lang] ?? '').trim()
  const title = titleOwn || (draft.title.de ?? '').trim()
  const sentence = article ? article.sentence : draft.sentence
  const href = `${businessPath(lang, businessId)}#${voteAnchor(draft.number, council, voteId)}`
  return (
    <div className="vl-place">
      <div className="vl-place-path">
        <span className="vl-place-part">
          <span className="vl-place-k">{m.rd.biz.draft(String(draft.number))}</span>
          <span className="vl-place-v" lang={titleOwn ? undefined : 'de'}>
            {title}
          </span>
        </span>
        {article && (
          <>
            <span className="vl-place-sep" aria-hidden="true">
              ›
            </span>
            <span className="vl-place-part">
              <span className="vl-place-k">{m.vorlagen.placeArticle}</span>
              <span className="vl-place-v">
                <strong lang="de">{plainNumeral(article.key)}</strong>
                {article.heading && (
                  <>
                    {' · '}
                    <span lang="de">{article.heading}</span>
                  </>
                )}
              </span>
            </span>
          </>
        )}
      </div>
      {sentence && <VlSentence s={sentence} bulletin={article?.bulletin ?? []} debates={debates} reviewed={reviewed} keptId={`place:${draft.number}:${article?.key ?? ''}`} />}
      <p className="vl-place-go">
        <Link href={href}>
          {m.vorlagen.toDraft} <span aria-hidden="true">→</span>
        </Link>
        {' · '}
        <span className="vl-place-note">{m.vorlagen.noteText}</span>
      </p>
    </div>
  )
}
