import type { Scale, SessionReport } from '../data/types'
import { pct, useI18n } from '../i18n'

// Satz zum Massstab aus der Einordnung im Export (position), nie selbst verglichen. Laufende Session
// «bisher … vorläufig» (7.12.2026, 15:13). Ohne Einordnung kein Satz.
export function useScaleText(report: Pick<SessionReport, 'status'>): (scale: Scale | null) => string {
  const { m } = useI18n()
  const provisional = report.status === 'provisional'
  return (scale) => {
    if (!scale?.position) return ''
    const range = m.scale.range(pct(scale.min), pct(scale.max))
    const prev = scale.basis === 'previous_legislature'
    const key = provisional ? (`${scale.position}Provisional` as const) : scale.position
    return m.scale[key](range, prev)
  }
}
