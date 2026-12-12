import { useMemo } from 'react'
import type { SessionReport } from '../data/types'
import { useI18n } from '../i18n'
import { sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { useReportHead } from '../lib/useReport'
import { LegislaturFigure, Nugget, RaeteFigure, SessionFigure } from './Nugget'

// Häppchen, die ihre Daten aus dem Rats-Index holen (index-<rat>.json, einmal pro Rat geladen). Eigene
// Bausteine, damit die Seiten nur eine Zeile brauchen. Ohne Index, ohne die Session oder ohne die
// Legislatur im Index kein Häppchen, nie ein erfundenes Bild.

// «Was ist eine Session?» auf der Session-Seite beider Räte (nie im Kopf einer Seite)
export function SessionNugget({ report }: { report: Pick<SessionReport, 'id' | 'council'> }) {
  const index = useCouncilIndex(report.council === 'SR' ? 'sr' : 'nr')
  const sessions = useMemo(() => index?.legislatures.flatMap((l) => l.sessions) ?? [], [index])
  if (!sessions.some((s) => s.id === report.id)) return null
  return <Nugget id="session" figure={() => <SessionFigure sessions={sessions} shownId={report.id} council={report.council} />} />
}

// «Was ist eine Legislatur?» im Kopf der Legislaturseite
export function LegislaturNugget({ council, legislature }: { council: 'NR' | 'SR'; legislature: number | null | undefined }) {
  const index = useCouncilIndex(council === 'SR' ? 'sr' : 'nr')
  const leg = index?.legislatures.find((l) => l.number === legislature)
  if (!leg) return null
  return <Nugget id="legislatur" figure={() => <LegislaturFigure number={leg.number} from={leg.from} sessions={leg.sessions} council={council} final={leg.status === 'final'} />} />
}

// «Warum gibt es zwei Räte?» auf der Session beider Räte: Sitze aus den Köpfen der beiden Berichte
// dieser Session (councilSeats). Fehlt ein Bericht oder Kopf, kein Häppchen.
export function RaeteNugget({ nr, sr }: { nr: string | null | undefined; sr: string | null | undefined }) {
  const { lang, m } = useI18n()
  const a = useReportHead(nr ?? null)
  const b = useReportHead(sr ?? null)
  if (a?.state !== 'ready' || b?.state !== 'ready') return null
  const seatsNote = m.intro.seatsAsOf([...new Set([a.data, b.data].map((r) => sessionTitle(r, lang, m)))].join(', '))
  return <Nugget id="raete" figure={() => <RaeteFigure nr={a.data.councilSeats.total} sr={b.data.councilSeats.total} seatsNote={seatsNote} />} />
}
