import { useMemo } from 'react'
import type { SessionReport } from '../data/types'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { LegislaturFigure, Nugget, SessionFigure } from './Nugget'

// Häppchen, die ihre Daten aus dem Rats-Index holen (index-<rat>.json, einmal pro Rat geladen). Eigene
// Bausteine, damit die Seiten nur eine Zeile brauchen. Ohne Index, ohne die Session oder ohne die
// Legislatur im Index kein Häppchen, nie ein erfundenes Bild.

// «Was ist eine Session?» im Kopf der Bilanz, unter der Kennzahlenzeile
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
