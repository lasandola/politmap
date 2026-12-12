import { useMemo, useState } from 'react'
import type { CouncilKey as CouncilSlugKey, ScopeIndex, SessionHead } from '../data/types'
import { formatMonthYear, pct, useI18n } from '../i18n'
import { displayOrderOf, orderedGroups } from '../lib/groups'
import { introHall } from '../lib/intro'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { FraktionFigure, Nugget } from './Nugget'
import { PatternTrend } from './PatternTrend'

type Legislature = ScopeIndex['legislatures'][number]
type CouncilKey = 'NR' | 'SR'

// Muster einer Legislatur eines Rats: aus dem Rats-Index (index-<rat>.json), Fraktionen und Sitze aus
// dem Kopf des Legislaturberichts dieses Rats
interface Hub {
  council: CouncilKey
  leg: Legislature
  counted: number
  patterns: NonNullable<Legislature['patterns']>
  perSession: NonNullable<Legislature['perSession']>
  report: SessionHead
  minVotes: number
}

function hubOf(council: CouncilKey, index: ScopeIndex | null | undefined, legislature: number, report: SessionHead | null): Hub | null {
  const leg = index?.legislatures.find((l) => l.number === legislature)
  const patterns = leg?.patterns
  if (!index || !leg || !report || !patterns?.items.length || !leg.counted || !leg.perSession?.length) return null
  return { council, leg, counted: leg.counted, patterns, perSession: leg.perSession, report, minVotes: index.minVotes ?? report.minVotes }
}

// Die häufigsten Mehrheiten der Legislatur auf der Legislatur beider Räte (12.12.2026): gleiche Bausteine
// und Texte wie früher auf der Startseite. Titel mit Beginn der Legislatur, Schalter zwischen den Räten
// (Knöpfe mit aria-pressed, Inhalt wechselt an Ort, beide Räte gleichwertig, ohne Wahl der erste
// vorhandene), Satz zur Abdeckung, Karten mit Verlauf pro Session, Hinweis zu den Balken. Häppchen
// «Fraktion» am Ende des Abschnitts, damit es nie direkt unter dem Häppchen der drei Aussagen steht.
// Die Seite zählt nichts nach; ohne Muster im Index kein Abschnitt.
export function LegislaturePatterns({ legislature, reports }: { legislature: number; reports: Partial<Record<CouncilSlugKey, string>> }) {
  const { lang, m } = useI18n()
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const nrLoad = useReportHead(reports.nr ?? null)
  const srLoad = useReportHead(reports.sr ?? null)
  const nrHead = nrLoad?.state === 'ready' ? nrLoad.data : null
  const srHead = srLoad?.state === 'ready' ? srLoad.data : null
  const hubs = useMemo(
    () => [hubOf('NR', nrIndex, legislature, nrHead), hubOf('SR', srIndex, legislature, srHead)].filter((x) => x !== null),
    [nrIndex, srIndex, legislature, nrHead, srHead],
  )
  const [picked, setPicked] = useState<CouncilKey>('NR')
  const hub = hubs.find((h) => h.council === picked) ?? hubs[0]

  // Häppchen «Fraktion»: Sitze aus den Köpfen der Legislaturberichte; fehlt ein Rat, nur der vorhandene
  const halls = useMemo(() => [nrHead, srHead].flatMap((r) => (r ? [introHall(r, lang)] : [])).filter((h) => h !== null), [nrHead, srHead, lang])
  const orderFrom = nrHead ?? srHead
  const order = orderFrom ? displayOrderOf(orderFrom) : []
  const seatsNote = m.intro.seatsAsOf([...new Set([nrHead, srHead].flatMap((r) => (r ? [sessionTitle(r, lang, m)] : [])))].join(', '))

  if (!hub) return null
  const { leg, patterns, counted, perSession } = hub
  const k = patterns.items.length
  const since = formatMonthYear(leg.from, m)
  const lastPoint = perSession.at(-1)
  const last = leg.sessions.find((x) => x.id === lastPoint?.sessionId)
  const neutral = (patterns.other.maxCount ?? 0) >= (patterns.items.at(-1)?.count ?? 0)
  const councils = hubs.map((h) => h.council)
  return (
    <section className="b-block lx-patterns" aria-labelledby="lx-patterns-h">
      <div className="b-block-head">
        <div>
          <h2 id="lx-patterns-h">{neutral ? m.home.patternsTitleNeutral(k, since) : m.home.patternsTitle(k, since)}</h2>
          {patterns.coverage.share != null && <p className="b-sub">{m.home.patternsSub(pct(patterns.coverage.share), counted, since, k)}</p>}
        </div>
        {councils.length > 1 && (
          <div className="segmented lx-council-pick" role="group" aria-label={m.scope.council}>
            {councils.map((c) => (
              <button key={c} type="button" aria-pressed={c === hub.council} onClick={() => setPicked(c)}>
                {m.council[c]}
              </button>
            ))}
          </div>
        )}
      </div>
      <PatternTrend key={hub.council} groups={orderedGroups(hub.report)} items={patterns.items} perSession={perSession} sessions={leg.sessions} counted={counted} />
      <p className="sx-note">
        {m.home.barsNote(perSession.length, hub.minVotes, last ? sessionTitle(last, lang, m) : '', lastPoint?.status === 'provisional')}{' '}
        {m.bilanz.coverageNote(patterns.other.count, patterns.other.combinations)}
      </p>
      {halls.length > 0 && <Nugget id="fraktion" figure={() => <FraktionFigure halls={halls} order={order} seatsNote={seatsNote} />} />}
    </section>
  )
}
