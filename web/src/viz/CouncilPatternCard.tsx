import { useState } from 'react'
import type { Group, GroupCode, PatternSessionPoint, SessionRef } from '../data/types'
import { listJoin, useI18n } from '../i18n'
import { abbrs } from '../lib/groups'
import { sessionTitle } from '../lib/sessions'
import { PatternColumns } from './PatternColumns'
import { PatternGlyph } from './PatternGlyph'
import { Link } from '../layout/Link'

interface Props {
  council: string // Name des Rats
  showCouncil?: boolean // Kapsel mit dem Rat oben (Legislatur beider Räte)
  groups: Group[]
  items: { index: number; majority: GroupCode[]; count: number }[]
  counted: number
  perSession: PatternSessionPoint[]
  sessions: (Pick<SessionRef, 'id' | 'title' | 'start'> & { sessionType?: string | null })[]
  hrefOf: (sessionId: string) => string | null
  minVotes: number
  // Listen genau der gezählten Abstimmungen: Muster über den Zeitraum bzw. in einer Session
  countHref?: (majority: GroupCode[]) => string | null
  sessionCountHref?: (sessionId: string, majority: GroupCode[]) => string | null
}

// Karte eines Rats: die Muster der Legislatur mit Stufenfarbe, Zeichen, Fraktionen
// und Anzahl, darunter die Säulen Session für Session. Die Stufenfarbe verbindet Zeile und Säule; die
// Farben gelten nur innerhalb der Karte, weil jeder Rat eigene Muster hat.
export function CouncilPatternCard({ council, showCouncil = false, groups, items, counted, perSession, sessions, hrefOf, minVotes, countHref, sessionCountHref }: Props) {
  const { lang, m } = useI18n()
  const shown = items.slice(0, 4)
  const names = shown.map((it) => listJoin(abbrs(groups, it.majority, lang), m))
  // Muster antippen: sein Anteil rutscht in den Säulen an die Grundlinie, die übrigen verblassen
  const [pick, setPick] = useState<number | null>(null)
  const canPick = perSession.length > 0
  const sessionOf = (id: string) => {
    const s = sessions.find((x) => x.id === id)
    return { title: s ? sessionTitle(s, lang, m) : id, year: s ? s.start.slice(0, 4) : '', href: hrefOf(id) }
  }
  return (
    <article className="card card-l rd-council">
      <div className="rd-council-top">
        {showCouncil && <span className="tag tag-outline">{council}</span>}
        <span className="rd-small">{m.legBoth.councilCounted(counted, perSession.length)}</span>
      </div>
      <ul className="rd-prow-list">
        {shown.map((it, j) => (
          <li key={it.index} className={`rd-prow${canPick ? ' can-pick' : ''}${pick === j ? ' on' : pick != null ? ' off' : ''}`}>
            {canPick && (
              <button type="button" className="rd-prow-pick" aria-pressed={pick === j} aria-label={m.legBoth.colsPick(names[j])} onClick={() => setPick(pick === j ? null : j)} />
            )}
            <i className={`rd-sw pat-${j + 1}`} aria-hidden="true" />
            <PatternGlyph groups={groups} majority={it.majority} size="mini" />
            <span className="rd-prow-names">{names[j]}</span>
            <span className="rd-prow-n">
              <strong className="num">
                {(() => {
                  const href = it.count > 0 ? (countHref?.(it.majority) ?? null) : null
                  return href ? (
                    <Link className="num-link" href={href} title={m.rd.filter.toList(it.count)}>
                      {it.count}
                    </Link>
                  ) : (
                    it.count
                  )
                })()}
              </strong>{' '}
              <span className="rd-small">{m.patterns.of(counted)}</span>
            </span>
          </li>
        ))}
      </ul>
      {perSession.length > 0 && (
        <div className="rd-cols-block">
          <h3 className="rd-h3">{m.legBoth.colsTitle}</h3>
          <p className="rd-small">{m.legBoth.colsSub(minVotes)}</p>
          <PatternColumns
            names={names}
            points={perSession}
            sessionOf={sessionOf}
            label={m.legBoth.colsLabel(council)}
            countHref={sessionCountHref ? (id, j) => (shown[j] ? sessionCountHref(id, shown[j].majority) : null) : undefined}
            pick={pick}
          />
        </div>
      )}
    </article>
  )
}
