import { useEffect, useId, useRef, useState } from 'react'
import { useI18n } from '../i18n'
import { type CouncilSlug, legislaturePagePath, reportPath, sessionPagePath, splitSessionId } from '../lib/route'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useWidth } from '../lib/useWidth'
import { type IndexedSession, Timeline } from '../viz/Timeline'
import { timelineReturning } from '../lib/timelineHandoff'
import { Link } from './Link'

interface Props {
  sessions: IndexedSession[] // beide Räte, wie im Index
  scope: string // Session ('5215') oder Legislatur ('leg52')
  legislature: number
  // Ratsseite und Legislatur eines Rats (Tafeln DSRat, DSLegislatur): Zeitleiste nur mit den
  // Sessionen dieses Rats, beide Pillen führen auf die Seiten dieses Rats
  council?: CouncilSlug
}

// Zeitraum der Seiten beider Räte als zwei Pillen im roten Kopf, unter der Unterzeile (Tafel
// DSSession): «Session» und «Legislatur». Die gewählte Pille ist weiss. «Session» klappt die
// Zeitleiste der Sessionen als weisse Karte darunter auf; «Legislatur» führt auf die Legislatur
// beider Räte, solange ein Rat sie ausgewertet hat, sonst gesperrt. Esc schliesst die Zeitleiste
// und gibt den Fokus an «Session» zurück, wenn er in der Karte lag.
// Mit council: dieselben Pillen für die Seiten eines Rats (Ratsseite, Legislatur des Rats).
export function ScopePills({ sessions, scope, legislature, council }: Props) {
  const { lang, m } = useI18n()
  // Nach einem Sessionwechsel aus der Zeitleiste bleibt sie offen, damit der Rahmen zur neuen Session
  // gleiten kann (B10, viz/Timeline.tsx); Esc oder ein Klick daneben schliessen sie wie immer
  const [open, setOpen] = useState(timelineReturning)
  const panelId = useId()
  const ref = useRef<HTMLDivElement>(null)
  const sessionRef = useRef<HTMLButtonElement>(null)
  const isLeg = /^leg\d+$/.test(scope)
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  // Legislatur beider Räte, sobald ein Rat sie ausgewertet hat; mit council nur dieser Rat
  const evaluated = (council ? [council === 'nr' ? nrIndex : srIndex] : [nrIndex, srIndex]).some((x) => !!x?.legislatures.find((l) => l.number === legislature)?.id)
  // Mit council: Sessionen dieses Rats. Sonst Sessionen beider Räte, jede einmal (Nationalrat vor
  // Ständerat, wie im Index)
  const own = council
    ? sessions.filter((s) => splitSessionId(s.id).council === council)
    : sessions.filter((s, i) => sessions.findIndex((x) => splitSessionId(x.id).scope === splitSessionId(s.id).scope) === i)
  const selectedId = council
    ? `${council}-${scope}`
    : isLeg
      ? `nr-${scope}`
      : (own.find((s) => splitSessionId(s.id).scope === scope)?.id ?? `nr-${scope}`)
  const pathFor = (c: CouncilSlug, sc: string) => (council ? reportPath(lang, c, sc) : sessionPagePath(lang, sc))
  const legHref = council ? reportPath(lang, council, `leg${legislature}`) : legislaturePagePath(lang, legislature)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      // Fokus nur zurückholen, wenn er in der Komponente lag; sonst fiele er auf body
      const inside = !!ref.current?.contains(document.activeElement)
      setOpen(false)
      if (inside) sessionRef.current?.focus()
    }
    const onDown = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
    }
  }, [open])

  return (
    <div className="scope-pills" ref={ref}>
      <div className="scope-pills-row" role="group" aria-label={m.scope.period}>
        <button
          ref={sessionRef}
          type="button"
          className={`scope-pill-b${isLeg ? '' : ' is-on'}`}
          aria-expanded={open}
          aria-controls={panelId}
          disabled={!own.length}
          onClick={() => setOpen((x) => !x)}
        >
          {m.scope.session}
          {!isLeg && <span className="visually-hidden"> ({m.scope.chosen})</span>}
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="scope-pill-chev">
            <path d="M2.5 4.5l3.5 3.5 3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        {isLeg ? (
          <span className="scope-pill-b is-on" aria-current="page">
            {m.scope.legislature}
          </span>
        ) : evaluated ? (
          <Link className="scope-pill-b" href={legHref} title={m.scope.legislatureN(legislature)}>
            {m.scope.legislature}
          </Link>
        ) : (
          <button type="button" className="scope-pill-b" disabled title={m.scope.laterHint}>
            {m.scope.legislature}
          </button>
        )}
      </div>
      <div className="scope-pills-pop card" id={panelId} hidden={!open}>
        {open && <PillsTimeline sessions={own} selectedId={selectedId} pathFor={pathFor} />}
      </div>
    </div>
  )
}

function PillsTimeline({ sessions, selectedId, pathFor }: { sessions: IndexedSession[]; selectedId: string; pathFor: (c: CouncilSlug, sc: string) => string }) {
  const { m } = useI18n()
  const [ref, width] = useWidth<HTMLDivElement>(540)
  return (
    <div className="field" ref={ref}>
      <p className="field-label">{m.scope.period}</p>
      <Timeline sessions={sessions} selectedId={selectedId} width={Math.min(540, width)} pathFor={pathFor} />
      <p className="hint">{m.scope.timelineHint}</p>
    </div>
  )
}
