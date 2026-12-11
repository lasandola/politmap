import { useCallback, useEffect, useState } from 'react'
import type { Patterns, SessionReport, VoteSummary } from '../data/types'
import { NAV_EVENT } from './route'

// Muster und Massstab (Vision PR 1, pipeline/export/patterns.py). Ein Muster ist die Menge der
// Fraktionen in der Mehrheit einer gezählten Abstimmung; die k häufigsten legt die Legislatur fest
// (patterns.basis). Die Oberfläche zählt nichts nach: Anzahlen, Anteile, Band und Einordnung
// kommen aus dem Export. Fehlen die Felder (älterer Export), blendet die Bilanz die Muster aus.

export function patternsOf(report: Pick<SessionReport, 'patterns'>): Patterns | null {
  const p = report.patterns
  return p && Array.isArray(p.items) && p.items.length > 0 ? p : null
}

// Muster einer Abstimmung aus dem Export (votes[].pattern); null: nicht gezählt oder übrige
export function patternOfVoteIndex(v: Pick<VoteSummary, 'pattern' | 'filtered'>): number | null {
  return v.filtered ? null : (v.pattern ?? null)
}

// Gewähltes Muster in der Adresse (?muster=1), damit eine hervorgehobene Ansicht teilbar ist
const PARAM = 'muster'
const EVENT = 'monitor:pattern'

const readPattern = (): number | null => {
  const v = new URLSearchParams(location.search).get(PARAM)
  return v != null && /^[1-9]$/.test(v) ? Number(v) - 1 : null
}

export function usePatternParam(): [number | null, (i: number | null) => void] {
  const [sel, setState] = useState<number | null>(readPattern)
  useEffect(() => {
    const update = () => setState(readPattern())
    for (const e of ['popstate', NAV_EVENT, EVENT]) window.addEventListener(e, update)
    return () => {
      for (const e of ['popstate', NAV_EVENT, EVENT]) window.removeEventListener(e, update)
    }
  }, [])
  const set = useCallback((i: number | null) => {
    const url = new URL(location.href)
    if (i != null) url.searchParams.set(PARAM, String(i + 1))
    else url.searchParams.delete(PARAM)
    history.replaceState(history.state, '', url)
    window.dispatchEvent(new Event(EVENT))
  }, [])
  return [sel, set]
}
