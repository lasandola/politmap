import type { CouncilKey, LegislatureBoth, Status, Stories } from '../data/types'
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
    return [{ council: KEY[c], status: x.status, source: { downloadedAt: x.downloadedAt }, end: x.end, sittingDays: head?.sittingDays, lastSittingDay: head?.lastSittingDay, lastVoteAt: head?.lastVoteAt, id: head?.id }]
  })
}

// Quellen für useStandHeads aus der Legislatur beider Räte (Seite /de/leg52/ und Startseite «Welche Seite …»):
// je Rat Status und Ende der Legislatur, Abruf, jüngste Session des Rats im Zeitraum
export function legStandSources(data: Pick<LegislatureBoth, 'councils' | 'source' | 'sessions'>, councils: readonly CouncilKey[]): Partial<Record<CouncilKey, StandSource>> {
  return Object.fromEntries(
    councils.flatMap((c) => {
      const x = data.councils[c]
      const src = data.source[c]
      const last = data.sessions.filter((s) => s.councils.includes(c)).at(-1)
      return x && src ? [[c, { status: x.status, downloadedAt: src.downloadedAt, end: x.end, session: last ? `${c}-${last.sessionId}` : null }]] : []
    }),
  )
}

// Datenstand der Session-Stories (Kapsel der Stapelseite, Fuss jeder Karte): Status, Abruf und
// Sitzungstage je Rat aus der Stories-Datei, bei vorläufigen Daten lastVoteAt aus der Kopfdatei der
// Session des Rats (wie useStandHeads; geladen einmal je Session, data/load.ts).
export function useStoriesStandHeads(stories: Stories): StandHead[] {
  const provisional = stories.status === 'provisional'
  const nr = useReportHead(provisional && stories.councils.nr ? `nr-${stories.sessionId}` : null)
  const sr = useReportHead(provisional && stories.councils.sr ? `sr-${stories.sessionId}` : null)
  return (['nr', 'sr'] as const).flatMap((c) => {
    const src = stories.source[c]
    const own = stories.councils[c]
    if (!src || !own) return []
    const h = c === 'nr' ? nr : sr
    const head = h?.state === 'ready' ? h.data : null
    return [{ council: KEY[c], status: stories.status, source: src, sittingDays: own.sittingDays.length ? own.sittingDays : stories.sittingDays, end: stories.end, lastVoteAt: head?.lastVoteAt, id: head?.id }]
  })
}
