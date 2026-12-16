import { useEffect, useMemo, useRef, useState } from 'react'
import type { SessionReport, VoteSummary } from '../data/types'
import { formatDay, formatDayShort, pick, useI18n } from '../i18n'
import { patternOfVoteIndex } from '../lib/patterns'
import { useNewVotes } from '../lib/seenVotes'
import { splitSessionId, votePath } from '../lib/route'
import { voteInTopic } from '../lib/topics'
import { businessRuns, cellKind, chronological } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { shownSubject } from '../lib/voteText'
import { VoteTip } from './VoteTip'

interface Props {
  report: SessionReport
  selected: number | null // Muster, dessen Abstimmungen hervorgehoben sind
  topic: string | null
}

// Läufe ab dieser Länge tragen eine Beschriftung «Nummer Titel», kürzere nur den Tooltip
const LABEL_FROM = 4

// Ablauf: eine Zeile pro Sitzungstag, jede Abstimmung ein Kästchen in der Reihenfolge des Rats.
// Abstimmungen zum selben Geschäft, die direkt aufeinander folgen, bilden einen Lauf mit
// Beschriftung (amtlicher Titel, nur per CSS gekürzt). Antippen zeigt die Abstimmung.
export function SessionFlow({ report, selected, topic }: Props) {
  const { lang, m } = useI18n()
  const wrapRef = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<string | null>(null)
  const [pinned, setPinned] = useState<string | null>(null)
  const [anchor, setAnchor] = useState<{ x: number; y: number } | null>(null)
  const { council, scope } = splitSessionId(report.id)
  // Abstimmungen seit dem letzten Besuch dieses Rats und dieser Session: Punkt am Kästchen
  const fresh = useNewVotes(report.id, report.votes)

  const days = useMemo(() => {
    const rows = report.sittingDays.map(() => [] as VoteSummary[])
    for (const v of chronological(report.votes)) rows[v.sittingDay - 1]?.push(v)
    return rows.map((votes, i) => ({ day: report.sittingDays[i], n: i + 1, runs: businessRuns(votes) }))
  }, [report])

  // Kästchen des gezeigten Tooltips: geteiltes Element beim Wechsel zur Abstimmung
  const cellRef = useRef<HTMLElement | null>(null)
  const place = (el: HTMLElement) => {
    cellRef.current = el
    const wrap = wrapRef.current
    if (!wrap) return
    const a = el.getBoundingClientRect()
    const b = wrap.getBoundingClientRect()
    const x = a.left - b.left
    const right = x + a.width + 16 + 320 <= b.width
    setAnchor({ x: right ? x + a.width + 12 : Math.max(0, x - 12 - 320), y: a.top - b.top - 10 })
  }

  useEffect(() => {
    if (!pinned) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setPinned(null)
    const onDown = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) setPinned(null)
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
    }
  }, [pinned])

  const shownId = pinned ?? hover
  const shown = shownId ? report.votes.find((v) => v.id === shownId) : undefined

  return (
    <div className="flow" ref={wrapRef} role="group" aria-label={m.flow.aria} onMouseLeave={() => setHover(null)}>
      {fresh.size > 0 && (
        <p className="vnew-note">
          <i className="vnew-dot" aria-hidden="true" />
          {m.seen.flowNote}
        </p>
      )}
      {days.map(({ day, n, runs }) => {
        const { weekday, date } = formatDayShort(day, m)
        return (
          <div key={day} className="flow-day">
            <div className="flow-head">
              <span className="flow-date">{`${weekday} ${date}`}</span>
              <span className="flow-n">{m.flow.day(n)}</span>
            </div>
            <div className="flow-runs">
              {runs.map((run) => {
                const b = run.items[0].business
                const label = b.number ? `${b.number} ${pick(b.title, lang).trim()}` : ''
                return (
                  <div key={run.items[0].id} className="flow-run" style={{ '--n': run.items.length } as React.CSSProperties}>
                    <span className="flow-label" title={label} aria-hidden="true">
                      {run.items.length >= LABEL_FROM ? label : ''}
                    </span>
                    <span className="flow-cells" role="group" aria-label={m.flow.runAria(label || m.carpet.noBusiness, run.items.length)}>
                      {run.items.map((v) => {
                        const dim = (selected != null && patternOfVoteIndex(v) !== selected) || (!!topic && !voteInTopic(report, v, topic))
                        const aria = [
                          formatDay(day, m),
                          v.start.slice(11, 16),
                          m.voteType[v.voteType],
                          localSubject(shownSubject(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang),
                          v.filtered ? m.vote.filtered : m.coalitionType[v.coalitionType],
                          `${v.result.yes} : ${v.result.no}`,
                          fresh.has(v.id) ? `${m.seen.mark} ${m.seen.since}` : '',
                        ]
                          .filter(Boolean)
                          .join(m.punct.semicolon)
                        return (
                          <button
                            key={v.id}
                            type="button"
                            className={`vc vc-flow ${cellKind(v)}${v.voteType === 'final' ? ' final' : ''}${dim ? ' dim' : ''}${fresh.has(v.id) ? ' is-new' : ''}`}
                            aria-label={aria}
                            aria-expanded={pinned === v.id}
                            onMouseEnter={(e) => {
                              if (pinned) return
                              setHover(v.id)
                              place(e.currentTarget)
                            }}
                            onFocus={(e) => {
                              if (pinned) return
                              setHover(v.id)
                              place(e.currentTarget)
                            }}
                            onBlur={() => setHover(null)}
                            onClick={(e) => {
                              place(e.currentTarget)
                              setPinned(pinned === v.id ? null : v.id)
                            }}
                          />
                        )
                      })}
                    </span>
                  </div>
                )
              })}
            </div>
          </div>
        )
      })}
      {shown && anchor && (
        <VoteTip
          vote={shown}
          groups={report.groups}
          business={shown.businessId != null ? report.businesses?.[String(shown.businessId)] : undefined}
          topics={report.topics ?? {}}
          style={{ left: anchor.x, top: anchor.y }}
          pinned={pinned === shown.id}
          detailHref={votePath(lang, council, scope, shown.id)}
          detailFrom={() => cellRef.current}
          rules={report.source.rules}
          onClose={() => setPinned(null)}
        />
      )}
    </div>
  )
}
