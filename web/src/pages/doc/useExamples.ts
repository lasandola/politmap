import { useEffect, useState } from 'react'
import { loadSession } from '../../data/load'
import type { SessionReport } from '../../data/types'
import type { IndexedSession } from '../../viz/Timeline'

export type CouncilKey = 'NR' | 'SR'

export interface Examples {
  state: 'loading' | 'ready' | 'error'
  NR: SessionReport | null
  SR: SessionReport | null
}

// Neuste ausgewertete Session pro Rat. Die Begleitseiten nehmen Regeln, Versionen und
// Beispielzahlen aus diesen Bilanzen, damit der Text immer zum veröffentlichten Stand passt.
export function latestIds(sessions: IndexedSession[] | null): Record<CouncilKey, string | null> {
  const last = (prefix: string) => sessions?.filter((s) => s.id.startsWith(prefix)).at(-1)?.id ?? null
  return { NR: last('nr-'), SR: last('sr-') }
}

export function useExamples(sessions: IndexedSession[] | null, failed: boolean): Examples {
  const ids = latestIds(sessions)
  const key = `${ids.NR ?? ''}|${ids.SR ?? ''}`
  const [res, setRes] = useState<{ key: string; ex: Examples } | null>(null)
  useEffect(() => {
    if (!sessions) return
    let alive = true
    const [nr, sr] = key.split('|')
    const load = (id: string) => (id ? loadSession(id).catch(() => null) : Promise.resolve(null))
    Promise.all([load(nr), load(sr)]).then(([NR, SR]) => {
      if (alive) setRes({ key, ex: { state: NR || SR ? 'ready' : 'error', NR, SR } })
    })
    return () => {
      alive = false
    }
  }, [sessions, key])
  if (failed) return { state: 'error', NR: null, SR: null }
  return res?.key === key ? res.ex : { state: 'loading', NR: null, SR: null }
}
