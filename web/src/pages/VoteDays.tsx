import type { Dispatch, SetStateAction } from 'react'
import type { Group, SessionReport, VoteSummary } from '../data/types'
import { formatDayLong, pick, useI18n, voteSubline } from '../i18n'
import { Link } from '../layout/Link'
import { type CouncilSlug, votePath } from '../lib/route'
import { markParts, markRanges } from '../lib/search'
import { KINDS, businessRef, businessRuns, kindOf, patternOfVote, subjectText, voteKind } from '../lib/votes'
import { MajorityPattern } from '../viz/MajorityPattern'
import { TopicPills } from '../viz/Topics'
import { VoteCell } from '../viz/VoteCell'

interface Props {
  report: SessionReport
  council: CouncilSlug
  scope: string // Session der Abstimmungen (Ziel der Zeilen)
  votes: VoteSummary[] // gefiltert, in Zeitfolge
  newestFirst?: boolean // Tage und Abstimmungen absteigend (Umschalter der Sessionsliste, 14.12.2026)
  groups: Group[]
  positions: Map<string, { i: number; n: number }>
  openRuns: Record<string, boolean>
  setOpenRuns: Dispatch<SetStateAction<Record<string, boolean>>>
  runsOpen: boolean // Gruppen ohne eigene Wahl offen (Suche in der Sessionsliste)
  mark?: string // Eingabe, deren Treffer im Titel markiert werden (Legislaturliste)
  level?: 2 | 3 // Überschrift der Tage
}

// Abstimmungen nach Sitzungstag, darin aufeinanderfolgende Abstimmungen zum selben Geschäft
// zugeklappt (A58). Jede Zeile führt zum Abstimmungsdetail und trägt das Mehrheitsmuster (V1).
// Gemeinsam für die Liste einer Session und die Abschnitte der Legislaturliste (12.12.2026).
export function VoteDays({ report, council, scope, votes, groups, positions, openRuns, setOpenRuns, runsOpen, mark, level = 2, newestFirst = false }: Props) {
  const { lang, m } = useI18n()
  const H = level === 2 ? 'h2' : 'h3'
  const byDay = report.sittingDays.map((day, i) => ({ day, votes: votes.filter((v) => v.sittingDay === i + 1) })).filter((d) => d.votes.length > 0)
  // Neuste zuerst: Tage und Zeilen umgekehrt. Gruppen nach Geschäft bleiben dieselben, weil sie nur
  // direkt aufeinanderfolgende Abstimmungen bündeln; ihre Zusammenfassung zeigt weiter die Zeitfolge.
  const days = newestFirst ? byDay.map((d) => ({ day: d.day, votes: [...d.votes].reverse() })).reverse() : byDay
  const title = (text: string) =>
    mark
      ? markParts(text, markRanges(text, mark)).map(([s, hit], i) =>
          hit ? (
            <span key={i} className="hit">
              {s}
            </span>
          ) : (
            s
          ),
        )
      : text
  return days.map(({ day, votes }) => (
    <section key={day} className="vote-day" aria-label={formatDayLong(day, m)}>
      <div className="vote-day-head">
        <H>{formatDayLong(day, m)}</H>
        <span className="vd-count">{m.votes.dayCount(votes.length)}</span>
      </div>
      <ol className="vote-list">
        {businessRuns(votes).map((run) => {
          const n = run.items.length
          const rows = run.items.map((v, j) => {
            const k = voteKind(v)
            // In einer Gruppe steht oben die Zusammenfassung; die Linie läuft von ihr bis zur letzten Zeile
            const pos = n > 1 ? j + 1 : 0
            const at = positions.get(v.id)
            // Themenfelder einmal pro Geschäft und Tag, an der obersten Zeile (je nach Reihenfolge)
            const firstOfBusiness = v.businessId != null && votes.find((x) => x.businessId === v.businessId) === v
            const subject = voteSubline(v.draft, subjectText(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang, m)
            return (
              <li key={v.id}>
                <Link className={`vote-row${pos ? ' linked' : ''}`} data-pos={pos ? (pos === n ? 'last' : 'mid') : undefined} href={votePath(lang, council, scope, v.id)}>
                  {pos > 0 && <span className="thread" aria-hidden="true" />}
                  <span className="vr-time">
                    {v.start.slice(11, 16)}
                    {at && <span className="run-pos" aria-hidden="true">{`${at.i}/${at.n}`}</span>}
                  </span>
                  <span className="vr-main">
                    <span className="vr-title">
                      {v.business.number && <span className="vr-num">{v.business.number}</span>} <strong>{title(pick(v.business.title, lang))}</strong>
                    </span>
                    <span className="vr-sub">{[subject, m.voteType[v.voteType]].filter(Boolean).join(' · ')}</span>
                    {at && <span className="visually-hidden">{m.thread.pos(at.i, at.n)}</span>}
                    {firstOfBusiness && <TopicPills report={report} businessId={v.businessId} />}
                  </span>
                  <span className="vr-side">
                    <span className="vr-result">
                      {v.result.yes} : {v.result.no}
                    </span>
                    <MajorityPattern entries={patternOfVote(groups, v)} groups={groups} size="row" />
                    <span className={`badge ${k}`}>{v.filtered ? m.vote.filtered : m.coalitionType[v.coalitionType]}</span>
                  </span>
                </Link>
              </li>
            )
          })
          if (n < 2) return rows
          // Gruppe nach Geschäft (A58, Tafeln ListeGruppiert): zugeklappt eine Zusammenfassung mit
          // Zeitraum, Anzahl je Art (nur die Zeilen darunter, keine neue Kennzahl) und den Kästchen in
          // der Folge der Abstimmungen.
          // Zeitfolge unabhängig von der Reihenfolge der Liste: Schlüssel, Zeitraum und Kästchen
          const timed = newestFirst ? [...run.items].reverse() : run.items
          const key = timed[0].id
          const open = openRuns[key] ?? runsOpen
          const listId = `run-${report.id}-${key}`
          const byKind = KINDS.map((kd) => ({ kd, n: run.items.filter((v) => kindOf(v) === kd).length })).filter((x) => x.n > 0)
          const first = timed[0]
          return (
            <li key={`run-${key}`} className="run">
              <div className="run-sum" data-open={open}>
                <span className="thread" aria-hidden="true" />
                <span className="vr-time">
                  {first.start.slice(11, 16)}
                  <span className="run-pos">{m.votes.runUntil(timed[n - 1].start.slice(11, 16))}</span>
                </span>
                <span className="vr-main">
                  <span className="vr-title">
                    {first.business.number && <span className="vr-num">{first.business.number}</span>} <strong>{title(pick(first.business.title, lang))}</strong>
                  </span>
                  <span className="vr-sub">
                    <strong>{m.votes.runCount(n)}</strong>
                    {m.votes.runRest(byKind.map((x) => m.votes.runKind[x.kd](x.n)).join(', '))}
                  </span>
                  <span className="run-strand" aria-hidden="true">
                    {timed.map((v) => (
                      <VoteCell key={v.id} vote={v} size="small" />
                    ))}
                  </span>
                  <TopicPills report={report} businessId={first.businessId} />
                </span>
                <button
                  type="button"
                  className="btn-outline run-toggle"
                  aria-expanded={open}
                  aria-controls={listId}
                  onClick={() => setOpenRuns((o) => ({ ...o, [key]: !open }))}
                >
                  {open ? m.votes.runHide : m.votes.runShow(n)}
                  <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
                    <path d="M2 4l4 4 4-4" fill="none" strokeWidth="1.6" />
                  </svg>
                </button>
              </div>
              <ol className="run-list" id={listId} aria-label={m.thread.run(n, run.businessNumber ?? businessRef(run.items[0].business, lang))} hidden={!open}>
                {rows}
              </ol>
            </li>
          )
        })}
      </ol>
    </section>
  ))
}
