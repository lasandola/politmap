import type { CouncilKey, Status } from '../data/types'
import type { StandHead } from './dataStatus'
import { useReportHead } from './useReport'

const KEY = { nr: 'NR', sr: 'SR' } as const

export interface StandSource {
  status: Status
  downloadedAt: string
  end?: string
  session: string | null // jüngste Session des Rats im Zeitraum, z. B. 'nr-5216'
}

// Datenstand eines Zeitraums ohne eigene Sitzungstage (Legislatur, Fraktion über die Legislatur) für
// die Kapsel im Kopf: Status und Abruf vom Zeitraum, bei vorläufigen Daten die Sitzungstage aus der
// Kopfdatei der jüngsten Session des Rats («Stand 15. Dezember»). Abgeschlossen: Ende des Zeitraums.
export function useStandHeads(src: Partial<Record<CouncilKey, StandSource>>): StandHead[] {
  const nr = useReportHead(src.nr?.status === 'provisional' ? src.nr.session : null)
  const sr = useReportHead(src.sr?.status === 'provisional' ? src.sr.session : null)
  return (['nr', 'sr'] as const).flatMap((c) => {
    const x = src[c]
    if (!x) return []
    const h = c === 'nr' ? nr : sr
    const head = h?.state === 'ready' ? h.data : null
    return [{ council: KEY[c], status: x.status, source: { downloadedAt: x.downloadedAt }, end: x.end, sittingDays: head?.sittingDays, lastSittingDay: head?.lastSittingDay, lastVoteAt: head?.lastVoteAt }]
  })
}
