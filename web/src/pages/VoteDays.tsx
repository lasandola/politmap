import { type Dispatch, type SetStateAction } from 'react'
import type { Group, SessionReport, VoteSummary } from '../data/types'
import { formatDayShort, pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { Chevron, RdAccordion } from '../layout/RdParts'
import { voteMajorityName } from '../lib/majorityName'
import { isBusinessKey } from '../lib/keyVote'
import { type CouncilSlug, votePath } from '../lib/route'
import { markParts, markRanges } from '../lib/search'
import { businessRuns, patternOfVote } from '../lib/votes'
import { MajorityPattern } from '../viz/MajorityPattern'
import { usePatternText } from '../lib/usePatternText'
import { localSubject } from '../i18n/subjects'
import { shownSubject } from '../lib/voteText'
import { useKept } from '../lib/keep'

const RUNS = 3 // Geschäfte je Tag vor «Alle n Abstimmungen dieses Tages», nur Anzeige
const ROWS = 4 // Abstimmungen je Geschäft vor «Alle n Abstimmungen zu …», nur Anzeige

interface Props {
  report: SessionReport
  council: CouncilSlug
  scope: string // Session der Abstimmungen (Ziel der Zeilen)
  votes: VoteSummary[] // gefiltert, in Zeitfolge
  newestFirst?: boolean // Tage und Abstimmungen absteigend
  // Frühere Darstellung (Gruppen nach Geschäft zum Aufklappen): von der Legislaturliste noch übergeben, hier ohne Wirkung
  groups?: Group[]
  positions?: Map<string, { i: number; n: number }>
  openRuns?: Record<string, boolean>
  setOpenRuns?: Dispatch<SetStateAction<Record<string, boolean>>>
  runsOpen?: boolean // alle Tage offen (Suche)
  mark?: string // Eingabe, deren Treffer im Titel markiert werden (Legislaturliste)
  level?: 2 | 3 // Überschrift der Tage
}

// Abstimmungen nach Sitzungstag: ein Aufklapper pro Tag,
// der erste offen; darin pro Geschäft der Titel und die Abstimmungen als Zeilen mit Zeit, Gegenstand,
// Ergebnis und Muster. Gemeinsam für die Liste einer Session und die Abschnitte der Legislaturliste.
export function VoteDays({ report, council, scope, votes, runsOpen = false, mark, level = 2, newestFirst = false }: Props) {
  const { lang, m } = useI18n()
  // Pro Verlaufseintrag gemerkt (lib/keep.ts), je Bericht (die Legislaturliste zeigt mehrere)
  const [open, setOpen] = useKept<Record<string, boolean>>(`days:${report.id}:open`, {})
  const [fullDay, setFullDay] = useKept<Record<string, boolean>>(`days:${report.id}:day`, {})
  const [fullRun, setFullRun] = useKept<Record<string, boolean>>(`days:${report.id}:run`, {})
  const byDay = report.sittingDays.map((day, i) => ({ day, n: i + 1, votes: votes.filter((v) => v.sittingDay === i + 1) })).filter((d) => d.votes.length > 0)
  const days = newestFirst ? byDay.map((d) => ({ ...d, votes: [...d.votes].reverse() })).reverse() : byDay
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
  const H = level === 2 ? 'h3' : 'h4'
  return (
    <div className="rd-days">
      {days.map(({ day, n, votes }, di) => {
        const key = `${report.id}-${day}`
        const isOpen = open[key] ?? (runsOpen || di === 0)
        const d = formatDayShort(day, m)
        return (
          <RdAccordion
            key={key}
            id={`day-${key}`}
            level={level}
            count={m.votes.dayCount(votes.length)}
            title={m.rd.votes.dayTitle(`${d.weekday} ${d.date}`, n)}
            open={isOpen}
            onToggle={() => setOpen((o) => ({ ...o, [key]: !isOpen }))}
          >
            {isOpen &&
              (() => {
                const runs = businessRuns(votes)
                // Tafel DSAbstimmungen: je Tag zuerst die ersten Geschäfte mit je einigen Abstimmungen, der Rest
                // auf Knopfdruck an Ort (die Zahl im Knopf ist genau das, was danach erscheint). Bei Suche alles.
                const whole = runsOpen || !!mark || fullDay[key]
                const shownRuns = whole ? runs : runs.slice(0, RUNS)
                return (
                  <>
                    {shownRuns.map((run) => {
                      const first = run.items[0]
                      const runKey = `${key}-${first.id}`
                      const cut = !whole && !fullRun[runKey] && !!first.business.number && run.items.length > ROWS + 1
                      return (
                        <div key={first.id} className="rd-run">
                          <H className="rd-run-h">
                            {first.business.number && <span className="rd-run-n">{first.business.number}</span>} {title(pick(first.business.title, lang).trim())}
                          </H>
                          <ul className="rd-rows">
                            {(cut ? run.items.slice(0, ROWS) : run.items).map((v) => (
                              <VoteRow key={v.id} v={v} report={report} council={council} scope={scope} alone={run.items.length === 1} />
                            ))}
                          </ul>
                          {cut && (
                            <button type="button" className="link-button rd-run-more" onClick={() => setFullRun((o) => ({ ...o, [runKey]: true }))}>
                              {m.rd.votes.runAll(run.items.length, first.business.number!)}
                            </button>
                          )}
                        </div>
                      )
                    })}
                    {!whole && (runs.length > RUNS || shownRuns.some((r) => !fullRun[`${key}-${r.items[0].id}`] && !!r.items[0].business.number && r.items.length > ROWS + 1)) && (
                      <p className="rd-day-more">
                        <button type="button" className="btn btn-secondary" onClick={() => setFullDay((o) => ({ ...o, [key]: true }))}>
                          {m.rd.votes.dayAll(votes.length)}
                          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                        </button>
                      </p>
                    )}
                  </>
                )
              })()}
          </RdAccordion>
        )
      })}
    </div>
  )
}

function VoteRow({ v, report, council, scope, alone }: { v: VoteSummary; report: SessionReport; council: CouncilSlug; scope: string; alone: boolean }) {
  const { lang, m } = useI18n()
  // Kurz wie auf der Tafel: Gegenstand und Nummer der Vorlage (der Titel der Vorlage steht auf der Abstimmung)
  const subject = [localSubject(shownSubject(pick(v.subject, lang), v.voteType, report.source.rules, m.voteType[v.voteType]), lang), v.draft?.number ? m.rd.biz.draft(v.draft.number) : '']
    .filter(Boolean)
    .join(' · ')
  // Mehrheitsmuster der Abstimmung (Fraktionen oben in der Mehrheit, unten in der Minderheit, auf der
  // Linie gespalten oder enthalten) und als Notiz die Fraktionen der Mehrheit; ersetzt Musterkästchen und Legende
  const patternText = usePatternText()
  const entries = patternOfVote(report.groups, v)
  const inMajority = entries.filter((e) => e.side === 'in').map((e) => e.code)
  // «Alle ausser …» nur, wenn alle übrigen Fraktionen dagegen stimmten (lib/majorityName.ts)
  const against = entries.filter((e) => e.side === 'out').map((e) => e.code)
  const note = v.filtered ? m.rd.biz.tipFiltered : inMajority.length ? m.rd.biz.rowMajority(voteMajorityName(report.groups, inMajority, against, lang, m)) : ''
  // Umrandet nur, wo es etwas hervorhebt: Steht die Abstimmung über einen Vorstoss allein in ihrer
  // Gruppe, bleibt sie ohne Rahmen (sonst wären in Sessionen mit vielen Vorstössen fast alle umrandet)
  const key = isBusinessKey(v) && !(alone && v.voteType === 'proposal')
  return (
    <li>
      {/* Das Muster wächst beim Wechsel zur Karte im Kopf der Abstimmung */}
      <Link className={`rd-row${key ? ' is-key' : ''}`} href={votePath(lang, council, scope, v.id)} share={(a) => a.querySelector('.pattern')}>
        <span className="rd-row-when">{v.start.slice(11, 16)}</span>
        <span className="rd-row-what">
          <strong>{subject || m.voteType[v.voteType]}</strong>
          {subject && <span className="rd-row-type">{m.voteType[v.voteType]}</span>}
          {/* Sichtbar nur die Mehrheit; vorgelesen das ganze Muster samt Minderheit und gespaltenen Fraktionen */}
          {note && <span className="rd-row-maj" aria-hidden={!v.filtered && entries.length > 0 ? true : undefined}>{note}</span>}
          {!v.filtered && entries.length > 0 && <span className="visually-hidden">{patternText(entries, report.groups)}</span>}
        </span>
        <span className="rd-row-res">
          <span aria-hidden="true">{m.sessionPage.result(v.result.yes, v.result.no)}</span>
          <span className="visually-hidden">{`${m.sessionPage.resultSpoken(v.result.yes, v.result.no)}, ${m.vote[v.result.outcome]}`}</span>
        </span>
        <span className="rd-row-pat">{entries.length > 0 && <MajorityPattern entries={entries} groups={report.groups} size="row" decorative />}</span>
        <Chevron />
      </Link>
    </li>
  )
}
