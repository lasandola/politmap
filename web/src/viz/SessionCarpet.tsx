import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import type { SessionReport, VoteSummary, VoteType } from '../data/types'
import { formatDay, formatDayShort, pick, useI18n } from '../i18n'
import { splitSessionId, votePath } from '../lib/route'
import { voteInTopic } from '../lib/topics'
import { businessLine, isKeyVote, patternOfVote } from '../lib/votes'
import { localSubject } from '../i18n/subjects'
import { shownSubject } from '../lib/voteText'
import { MajorityPattern } from './MajorityPattern'
import { TopicIcons } from './Topics'
import { VoteTip } from './VoteTip'

export type CarpetView = 'day' | 'business'

interface Props {
  report: SessionReport
  filter: VoteType | null
  view?: CarpetView
  // hervorgehobene Abstimmungen (Mehrheit aus «Welche Mehrheiten»), die übrigen treten zurück
  highlight?: ReadonlySet<string> | null
  // Themenfeld aus dem Themenfilter: übrige Abstimmungen treten zurück wie beim Typ-Filter
  topic?: string | null
}

interface Row {
  key: string
  head: ReactNode
  aria: string
  votes: VoteSummary[]
  weekStart?: boolean
}

// Mehrheitsmuster der gezählten Gesamt- und Schlussabstimmungen eines Geschäfts, direkt am Kopf
const MAX_PATTERNS = 3

function cellClass(v: VoteSummary, dim: boolean, hl: boolean): string {
  const kind = v.filtered ? 'filtered' : v.coalitionType === 'cross_camp' ? 'cross' : v.coalitionType === 'one_camp' ? 'one' : 'hatched'
  return ['vcell', kind, !v.filtered && isKeyVote(v) ? 'key' : '', dim ? 'dim' : '', hl ? 'hl' : ''].filter(Boolean).join(' ')
}

// Neue Woche, wenn zwischen zwei Sitzungstagen mehr als ein Kalendertag liegt
function weekStarts(days: string[]): boolean[] {
  return days.map((d, i) => {
    if (i === 0) return false
    const gap = (Date.parse(d) - Date.parse(days[i - 1])) / 86_400_000
    return gap > 2
  })
}

const byTime = (a: VoteSummary, b: VoteSummary) => a.start.localeCompare(b.start) || a.id.localeCompare(b.id)

// Geschäft einer Abstimmung: ID, sonst Nummer, sonst «ohne Geschäft»
const businessKey = (v: VoteSummary) => (v.businessId != null ? `id:${v.businessId}` : v.business.number ? `nr:${v.business.number}` : 'none')

// Sessionsteppich: jede Abstimmung ein Feld. Standard (Entscheid): eine Zeile pro Sitzungstag,
// innerhalb des Tages nach Zeit. Umschaltbar auf eine Zeile pro Geschäft (V5), Geschäfte in der
// Folge ihrer ersten Abstimmung, Felder nach Zeit. Die Felder brechen um, wenn der Platz fehlt.
export function SessionCarpet({ report, filter, view = 'day', highlight = null, topic = null }: Props) {
  const { lang, m } = useI18n()
  const wrapRef = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<string | null>(null)
  const [pinned, setPinned] = useState<string | null>(null)
  const [anchor, setAnchor] = useState<{ x: number; y: number; right: boolean } | null>(null)

  const byDay = useMemo(() => {
    const rows = report.sittingDays.map(() => [] as VoteSummary[])
    for (const v of report.votes) rows[v.sittingDay - 1]?.push(v)
    for (const r of rows) r.sort(byTime)
    return rows
  }, [report])
  const weeks = useMemo(() => weekStarts(report.sittingDays), [report])

  const byBusiness = useMemo(() => {
    const map = new Map<string, VoteSummary[]>()
    for (const v of [...report.votes].sort(byTime)) {
      const k = businessKey(v)
      if (!map.has(k)) map.set(k, [])
      map.get(k)!.push(v)
    }
    // Map behält die Folge der ersten Abstimmung; ohne Geschäft ans Ende
    return [...map.entries()].sort(([a], [b]) => Number(a === 'none') - Number(b === 'none'))
  }, [report])

  const rows: Row[] =
    view === 'business'
      ? byBusiness.map(([k, votes]) => {
          const b = votes[0].business
          const title = pick(b.title, lang)
          const keys = votes.filter((v) => !v.filtered && isKeyVote(v))
          return {
            key: k,
            aria: m.carpet.businessAria(k === 'none' ? m.carpet.noBusiness : businessLine(b, lang), votes.length),
            votes,
            head:
              k === 'none' ? (
                <span className="carpet-biz-title">{m.carpet.noBusiness}</span>
              ) : (
                <>
                  <span className="carpet-biz-title" title={businessLine(b, lang)}>
                    <TopicIcons report={report} businessId={votes[0].businessId} />
                    {b.number && <strong className="num">{b.number}</strong>} {title}
                  </span>
                  {keys.length > 0 && (
                    <span className="carpet-biz-patterns">
                      {keys.slice(0, MAX_PATTERNS).map((v) => (
                        <MajorityPattern key={v.id} entries={patternOfVote(report.groups, v)} groups={report.groups} size="word" />
                      ))}
                      {keys.length > MAX_PATTERNS && <span className="num">+{keys.length - MAX_PATTERNS}</span>}
                    </span>
                  )}
                </>
              ),
          }
        })
      : byDay.map((votes, di) => {
          const day = report.sittingDays[di]
          const { weekday, date } = formatDayShort(day, m)
          return {
            key: day,
            aria: m.carpet.dayAria(formatDay(day, m), votes.length),
            votes,
            weekStart: weeks[di],
            head: (
              <>
                {weekday}
                <span>{date}</span>
              </>
            ),
          }
        })

  const shownId = pinned ?? hover
  const shown = shownId ? report.votes.find((v) => v.id === shownId) : undefined

  const place = (el: HTMLElement) => {
    const wrap = wrapRef.current
    if (!wrap) return
    const a = el.getBoundingClientRect()
    const b = wrap.getBoundingClientRect()
    const x = a.left - b.left
    const right = x + a.width + 16 + 320 <= b.width
    setAnchor({ x: right ? x + a.width + 12 : Math.max(0, x - 12 - 320), y: a.top - b.top - 10, right })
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

  return (
    <div
      className={`carpet${view === 'business' ? ' by-business' : ''}`}
      ref={wrapRef}
      role="group"
      aria-label={view === 'business' ? m.carpet.ariaBusiness : m.carpet.aria}
      onMouseLeave={() => setHover(null)}
    >
      {rows.map((row) => {
        const inTopic = (v: VoteSummary) => !topic || voteInTopic(report, v, topic)
        const matching = row.votes.filter((v) => !v.filtered && (!filter || v.voteType === filter) && inTopic(v))
        const cross = matching.filter((v) => v.coalitionType === 'cross_camp').length
        // Mit Hervorhebung: Anteil der Mehrheit an den gezählten der Zeile, kein Befund zum Tag
        const marked = highlight ? matching.filter((v) => highlight.has(v.id)).length : 0
        return (
          <div key={row.key} className={`carpet-row${row.weekStart ? ' week-start' : ''}`}>
            <div className="carpet-day" aria-label={row.aria}>
              {row.head}
            </div>
            <div className="carpet-cells">
              {row.votes.map((v) => {
                const dim = (!!filter && v.voteType !== filter) || (!!highlight && !highlight.has(v.id)) || !inTopic(v)
                const subject = localSubject(shownSubject(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang)
                const label = [
                  businessLine(v.business, lang),
                  subject,
                  m.voteType[v.voteType],
                  v.filtered ? m.vote.filtered : m.coalitionType[v.coalitionType],
                  `${v.result.yes} : ${v.result.no}`,
                ]
                  .filter(Boolean)
                  .join(m.punct.semicolon)
                return (
                  <button
                    key={v.id}
                    type="button"
                    className={cellClass(v, dim, !dim && !!highlight?.has(v.id))}
                    aria-label={label}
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
            </div>
            <div className="carpet-sum">
              {!matching.length
                ? m.carpet.rowEmpty
                : highlight
                  ? m.carpet.rowHighlighted(marked, matching.length)
                  : m.carpet.rowSummary(cross, matching.length)}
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
          detailHref={votePath(lang, splitSessionId(report.id).council, splitSessionId(report.id).scope, shown.id)}
          rules={report.source.rules}
          onClose={() => setPinned(null)}
        />
      )}
    </div>
  )
}
