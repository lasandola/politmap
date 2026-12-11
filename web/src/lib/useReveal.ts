import { useCallback, useEffect, useState } from 'react'

function hashId(ids: readonly string[]): string | null {
  const h = decodeURIComponent(location.hash.slice(1))
  return ids.includes(h) ? h : null
}

function scrollToId(id: string) {
  requestAnimationFrame(() => {
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches
    document.getElementById(id)?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  })
}

// Details auf Abruf: welche Abschnitte offen sind. Ein Anker in der Adresse (#axis) öffnet den
// passenden Abschnitt, damit geteilte Links direkt zur Grafik führen. reveal() öffnet und scrollt hin.
export function useReveal(ids: readonly string[]) {
  const [open, setOpen] = useState<ReadonlySet<string>>(() => {
    const h = hashId(ids)
    return new Set(h ? [h] : [])
  })

  useEffect(() => {
    const initial = hashId(ids)
    if (initial) scrollToId(initial)
    const onHash = () => {
      const h = hashId(ids)
      if (!h) return
      setOpen((prev) => new Set(prev).add(h))
      scrollToId(h)
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [ids])

  const toggle = useCallback((id: string) => {
    setOpen((prev) => {
      const next = new Set(prev)
      if (!next.delete(id)) next.add(id)
      return next
    })
  }, [])

  const reveal = useCallback((id: string) => {
    setOpen((prev) => new Set(prev).add(id))
    history.replaceState(history.state, '', `#${id}`)
    scrollToId(id)
  }, [])

  return { open, toggle, reveal }
}
