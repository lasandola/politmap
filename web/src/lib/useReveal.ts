import { useCallback, useEffect, useMemo } from 'react'
import { keptScroll, useKept } from './keep.ts'
import { prefersReducedMotion } from './motion.ts'

function hashId(ids: readonly string[]): string | null {
  const h = decodeURIComponent(location.hash.slice(1))
  return ids.includes(h) ? h : null
}

function scrollToId(id: string) {
  requestAnimationFrame(() => {
    document.getElementById(id)?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'start' })
  })
}

// Details auf Abruf: welche Abschnitte offen sind. Ein Anker in der Adresse (#axis) öffnet den
// passenden Abschnitt, damit geteilte Links direkt zur Grafik führen. reveal() öffnet und scrollt hin.
// Offene Abschnitte pro Verlaufseintrag gemerkt (lib/keep.ts): Zurück zeigt sie wieder, an der alten Stelle.
export function useReveal(ids: readonly string[]) {
  const [list, setList] = useKept<readonly string[]>('reveal', () => {
    const h = hashId(ids)
    return h ? [h] : []
  })
  const open = useMemo<ReadonlySet<string>>(() => new Set(list), [list])
  const add = useCallback((id: string) => setList((prev) => (prev.includes(id) ? prev : [...prev, id])), [setList])

  useEffect(() => {
    const initial = hashId(ids)
    if (initial && !keptScroll()) scrollToId(initial)
    const onHash = () => {
      const h = hashId(ids)
      if (!h) return
      add(h)
      scrollToId(h)
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [ids, add])

  const toggle = useCallback((id: string) => setList((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id])), [setList])

  const reveal = useCallback(
    (id: string) => {
      add(id)
      history.replaceState(history.state, '', `#${id}`)
      scrollToId(id)
    },
    [add],
  )

  return { open, toggle, reveal }
}
