import { useEffect, useState } from 'react'
import { loadCouncilIndex } from '../data/load'
import type { ScopeIndex } from '../data/types'

// Index eines Rats (index-<rat>.json): undefined beim Laden, null ohne Index oder wenn er nicht
// geladen werden konnte (die Seiten zeigen dann dasselbe wie ohne Index)
export function useCouncilIndex(council: 'nr' | 'sr'): ScopeIndex | null | undefined {
  const [index, setIndex] = useState<ScopeIndex | null | undefined>(undefined)
  useEffect(() => {
    let alive = true
    loadCouncilIndex(council)
      .then((x) => alive && setIndex(x))
      .catch(() => alive && setIndex(null))
    return () => {
      alive = false
    }
  }, [council])
  return index
}
