import { useEffect, useState } from 'react'
import { NAV_EVENT } from './route'
import { FILTER_PARAMS, type VoteFilter, parseVoteFilter } from './voteFilter'

// Filter einer Abstimmungsliste aus der Adresse (lib/voteFilter.ts). Navigation und Zurück lesen ihn
// neu; clear() entfernt ihn ohne neuen Verlaufseintrag, damit Anzeige und Adresse gleich bleiben.
export function useVoteFilter(): [VoteFilter, () => void] {
  const [f, setF] = useState(() => parseVoteFilter(location.search))
  useEffect(() => {
    const update = () => setF(parseVoteFilter(location.search))
    window.addEventListener('popstate', update)
    window.addEventListener(NAV_EVENT, update)
    return () => {
      window.removeEventListener('popstate', update)
      window.removeEventListener(NAV_EVENT, update)
    }
  }, [])
  const clear = () => {
    const url = new URL(location.href)
    for (const k of FILTER_PARAMS) url.searchParams.delete(k)
    history.replaceState(history.state, '', url)
    setF(parseVoteFilter(url.search))
  }
  return [f, clear]
}
