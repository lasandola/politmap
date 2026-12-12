import { type ReactNode, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { SessionReport } from '../data/types'
import { useI18n } from '../i18n'
import { type CouncilSlug, reportPath, sectionPath, sessionPagePath, splitSessionId, workshopPath } from '../lib/route'
import { sessionTitle } from '../lib/sessions'
import { activeTopic, topicFieldsOf, topicLabel, useTopicParam } from '../lib/topics'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useWidth } from '../lib/useWidth'
import { type IndexedSession, Timeline } from '../viz/Timeline'
import { TopicFilter } from '../viz/Topics'
import { Link } from './Link'

interface Props {
  sessions: IndexedSession[] // beide Räte
  council: CouncilSlug
  scope: string
  report: SessionReport | null
  // Bilanz (Standard), Werkstatt oder Abstimmungsliste: gleiche Auswahl an allen Orten (7.12.2026).
  // Auf der Liste filtert das Thema die Zeilen, auf der Bilanz hebt es nur hervor.
  // Session-Seite beider Räte (12.12.2026): nur Session und Legislatur, ohne Thema; die Legislatur
  // wählt man pro Rat, weil die Räte nie zusammengezählt werden.
  page?: 'report' | 'workshop' | 'votes' | 'session'
  // Rat im Band nur auf der Liste (Tafel ListeGruppiert); sonst steht er am Seitentitel (11.12.2026)
  withCouncil?: boolean
  // Zusätzliche Filter der Seite (Liste: Typ, Mehrheit, Suche) und ihr Text für die Zeile
  filters?: ReactNode
  filterText?: string[]
}

type Pop = 'session' | 'legislature' | 'topic' | 'filters'

const Chevron = () => (
  <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true" className="chev">
    <path d="M2 4l4 4 4-4" fill="none" strokeWidth={1.6} />
  </svg>
)

// Auswahl als schmales Band (neue Vision): Zeitraum (Session ▾ | Legislatur) | Thema ▾, auf der
// Liste davor der Rat, fixiert unter dem Kopf, weil sie alle Grafiken darunter bestimmt. Session,
// Thema und Filter öffnen ein Feld darunter, das beim Scrollen von selbst schliesst (7.12.2026).
// Seit 11.12.2026 ohne Rat am Seitentitel (CouncilSwitch) und ohne gewähltes Muster.
export function ScopePanel({ sessions, council, scope, report, page = 'report', withCouncil = false, filters, filterText = [] }: Props) {
  const { lang, m } = useI18n()
  const [pop, setPop] = useState<Pop | null>(null)
  const [copied, setCopied] = useState(false)
  const [topicParam, setTopic] = useTopicParam()
  const isSession = page === 'session'
  const hasTopics = !isSession && !!report && topicFieldsOf(report).length > 0
  const topic = report ? activeTopic(report, topicParam) : null
  const topicName = report && topic ? topicLabel(report, topic, lang) : null
  const ref = useRef<HTMLElement>(null)
  const barRef = useRef<HTMLDivElement>(null)

  // Offen schliesst das Feld, sobald man die Seite scrollt. Was die Auswahl selbst auslöst (Filter
  // wählen, tippen), verschiebt die Seite auch: das zählt nicht. Mit der Tastatur im Feld bleibt es
  // offen (Konzeptprüfung PR 81, H1).
  const touched = useRef(0)
  useEffect(() => {
    if (!pop) return
    let start = window.scrollY
    const onScroll = () => {
      const typing = !!ref.current?.querySelector('.scope-pop :focus-visible')
      if (typing || performance.now() - touched.current < 300) start = window.scrollY
      else if (Math.abs(window.scrollY - start) > 40) setPop(null)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setPop(null)
    const onDown = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setPop(null)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
    }
  }, [pop])
  const touch = () => {
    touched.current = performance.now()
  }

  // «stuck»: das Band liegt an seiner festen Stelle und die Seite ist gescrollt (nur eine Linie
  // darunter). --scope-h hält die Höhe des Bands für die Sprungziele fest (ohne offenes Feld).
  const [stuck, setStuck] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const root = document.documentElement
    let raf = 0
    const check = () => {
      raf = 0
      const top = parseFloat(getComputedStyle(el).top) || 0
      setStuck(window.scrollY > 0 && el.getBoundingClientRect().top <= top + 0.5)
      if (barRef.current) root.style.setProperty('--scope-h', `${barRef.current.offsetHeight + 1}px`)
    }
    const schedule = () => {
      if (!raf) raf = requestAnimationFrame(check)
    }
    check()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
    }
  }, [])
  useEffect(
    () => () => {
      document.documentElement.style.removeProperty('--scope-h')
    },
    [],
  )

  // Session-Seite: Sessionen beider Räte, jede einmal (Nationalrat vor Ständerat, wie im Index)
  const own = isSession
    ? sessions.filter((s, i) => sessions.findIndex((x) => splitSessionId(x.id).scope === splitSessionId(s.id).scope) === i)
    : sessions.filter((s) => splitSessionId(s.id).council === council)
  const id = isSession ? (own.find((s) => splitSessionId(s.id).scope === scope)?.id ?? `${council}-${scope}`) : `${council}-${scope}`
  const current = sessions.find((s) => s.id === id)
  // Zeitraum Legislatur (Vision PR 4): /nr/leg52/. Der Sessionsknopf zeigt dann die neuste Session
  // dieser Legislatur, nicht gewählt.
  const isLeg = /^leg\d{2}$/.test(scope)
  const legislature = isLeg ? Number(scope.slice(3)) : current?.legislature
  const shownSession = current ?? own.filter((s) => s.legislature === legislature).at(-1)
  const periodName = shownSession ? sessionTitle(shownSession, lang, m) : scope
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const evaluatedIn = (c: CouncilSlug) => !!(c === 'nr' ? nrIndex : srIndex)?.legislatures.find((l) => l.number === legislature)?.id
  const legEvaluated = evaluatedIn(council)
  const pathFor = (c: CouncilSlug, sc: string) =>
    isSession ? sessionPagePath(lang, sc) : page === 'votes' ? sectionPath(lang, 'votes', c, sc) : page === 'workshop' ? workshopPath(lang, c, sc) : reportPath(lang, c, sc)

  // Rat wechseln: gleiche Session, sonst die neuste des anderen Rats
  const councilHref = (c: CouncilSlug) => {
    if (isLeg) return pathFor(c, scope)
    const same = sessions.find((s) => s.id === `${c}-${scope}`)
    const latest = sessions.filter((s) => splitSessionId(s.id).council === c).at(-1)
    const target = same ?? latest
    return target ? pathFor(c, splitSessionId(target.id).scope) : null
  }

  const copy = () => {
    navigator.clipboard
      ?.writeText(location.href)
      .then(() => {
        setCopied(true)
        setTimeout(() => setCopied(false), 2000)
      })
      .catch(() => undefined)
  }

  const toggle = (p: Pop) => setPop((x) => (x === p ? null : p))
  // Bilanz: Das Thema hebt nur hervor, die Kennzahlen bleiben bei allen Themen (Konzeptprüfung PR 79, F1)
  const topicButton = topicName ? (page === 'votes' ? topicName : m.scope.topicHighlighted(topicName)) : m.scope.allTopicsPill

  return (
    <section className={`scope${stuck ? ' stuck' : ''}${pop ? ' open' : ''}`} ref={ref} aria-label={withCouncil ? m.scope.labelWithCouncil : isSession ? m.scope.labelPeriod : m.scope.label} onPointerDown={touch} onKeyDown={touch}>
      <div className="wrap scope-row" ref={barRef}>
        {withCouncil && (
        <div className="segmented" role="group" aria-label={m.scope.council}>
          {(['nr', 'sr'] as CouncilSlug[]).map((c) => {
            const href = councilHref(c)
            const label = m.council[c === 'nr' ? 'NR' : 'SR']
            return href ? (
              <Link key={c} href={href} aria-current={c === council ? 'page' : undefined}>
                {label}
              </Link>
            ) : (
              <button key={c} type="button" disabled>
                {label}
              </button>
            )
          })}
        </div>
        )}
        <div className="segmented" role="group" aria-label={m.scope.period}>
          <button type="button" className={isLeg ? undefined : 'current'} aria-expanded={pop === 'session'} onClick={() => toggle('session')}>
            <span className="visually-hidden">{`${m.scope.session}${m.punct.colon}`}</span>
            {periodName}
            <Chevron />
          </button>
          {legislature != null &&
            (isSession ? (
              <button type="button" aria-expanded={pop === 'legislature'} onClick={() => toggle('legislature')}>
                {m.scope.legislatureN(legislature)}
                <Chevron />
              </button>
            ) : isLeg ? (
              <span className="current" aria-current="page">
                {m.scope.legislatureN(legislature)}
              </span>
            ) : legEvaluated && page === 'report' ? (
              <Link href={reportPath(lang, council, `leg${legislature}`)}>{m.scope.legislatureN(legislature)}</Link>
            ) : page === 'votes' && own.some((s) => s.legislature === legislature) ? (
              // Liste über die Legislatur, nach Session gegliedert (12.12.2026, Tafel ListeLegislatur)
              <Link href={sectionPath(lang, 'votes', council, `leg${legislature}`)}>{m.scope.legislatureN(legislature)}</Link>
            ) : (
              // Noch nicht ausgewertet
              <button type="button" disabled title={m.scope.laterHint}>
                {m.scope.legislatureN(legislature)}
              </button>
            ))}
        </div>
        {hasTopics && (
          <span className="scope-pill-group">
            <button type="button" className={`scope-pill${topic ? ' active' : ''}`} aria-expanded={pop === 'topic'} onClick={() => toggle('topic')}>
              <span className="visually-hidden">{`${m.scope.topic}${m.punct.colon}`}</span>
              {topicButton}
              <Chevron />
            </button>
            {topic && (
              <button type="button" className="scope-x" aria-label={m.scope.clearTopic} title={m.scope.clearTopic} onClick={() => setTopic(null)}>
                <CloseIcon />
              </button>
            )}
          </span>
        )}
        {filters && (
          <button type="button" className={`scope-pill${filterText.length ? ' active' : ''}`} aria-expanded={pop === 'filters'} onClick={() => toggle('filters')}>
            {filterText.length ? m.scope.filtersActive(filterText.length) : m.scope.filtersPill}
            <Chevron />
          </button>
        )}
        <div className="scope-meta">
          <button type="button" className="link scope-copy" onClick={copy} aria-live="polite">
            {copied ? m.scope.linkCopied : m.scope.copyLink}
          </button>
        </div>
      </div>


      {/* Offenes Feld: Seite leicht abgedunkelt, damit der Blick beim Filter bleibt (7.12.2026).
          Kopf und Band bleiben hell; ein Klick daneben schliesst das Feld (pointerdown oben). */}
      {pop && createPortal(<div className="scope-dim" aria-hidden="true" />, document.body)}
      {pop && (
        <div className="scope-pop">
          <div className="wrap">
            <div className="scope-card">
            {pop === 'session' && (
              <PeriodField label={m.scope.period} hint={m.scope.timelineHint}>
                {(width) => <Timeline sessions={own} selectedId={id} width={width} pathFor={pathFor} />}
              </PeriodField>
            )}
            {pop === 'legislature' && legislature != null && (
              <div className="field">
                <p className="field-label">{m.scope.legislatureN(legislature)}</p>
                <div className="segmented" role="group" aria-label={m.scope.council}>
                  {(['nr', 'sr'] as CouncilSlug[]).map((c) => {
                    const label = m.council[c === 'nr' ? 'NR' : 'SR']
                    return evaluatedIn(c) ? (
                      <Link key={c} href={reportPath(lang, c, `leg${legislature}`)}>
                        {label}
                      </Link>
                    ) : (
                      <button key={c} type="button" disabled title={m.scope.laterHint}>
                        {label}
                      </button>
                    )
                  })}
                </div>
                <p className="hint">{m.scope.legislatureCouncilHint}</p>
              </div>
            )}
            {pop === 'topic' && report && (
              <div className="field topics-field">
                <p className="field-label">{m.scope.topic}</p>
                <TopicFilter report={report} topic={topic} onChange={setTopic} />
                <p className="hint">{page === 'votes' ? m.topics.listTileHint : m.topics.tileHint}</p>
              </div>
            )}
            {pop === 'filters' && filters && <div className="scope-filters">{filters}</div>}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function CloseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path d="M2.5 2.5l7 7M9.5 2.5l-7 7" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" />
    </svg>
  )
}

// Zeitraum im aufgeklappten Feld: misst seine Breite erst, wenn es offen ist (sonst bliebe die
// Zeitleiste auf 540 px und würde auf dem Handy verkleinert, mit winziger Schrift)
function PeriodField({ label, hint, children }: { label: string; hint: string; children: (width: number) => ReactNode }) {
  const [ref, width] = useWidth<HTMLDivElement>(540)
  return (
    <div className="field" ref={ref}>
      <p className="field-label">{label}</p>
      {children(Math.min(540, width))}
      <p className="hint">{hint}</p>
    </div>
  )
}
