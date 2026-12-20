import { type KeyboardEvent as ReactKeyboardEvent, type RefObject, useEffect, useId, useRef, useState } from 'react'

// Zustand von Pille und Karte (layout/Pop.tsx, Entwurf ZeitraumWahl, 20.12.2026): offen oder zu,
// schliesst mit Esc (Fokus zurück auf den Knopf) und mit einem Klick daneben.

export interface Pop {
  open: boolean
  setOpen: (x: boolean) => void
  toggle: () => void
  // Schliessen; mit focus geht der Fokus an den Knopf zurück
  close: (focus?: boolean) => void
  rootRef: RefObject<HTMLDivElement | null>
  btnRef: RefObject<HTMLButtonElement | null>
  id: string // id der Karte (aria-controls)
}

export function usePop(): Pop {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const id = useId()
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      // Fokus nur zurückholen, wenn er im Bauteil lag; sonst fiele er auf body
      const inside = !!rootRef.current?.contains(document.activeElement)
      setOpen(false)
      if (inside) btnRef.current?.focus()
    }
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
    }
  }, [open])
  return {
    open,
    setOpen,
    toggle: () => setOpen(!open),
    close: (focus = false) => {
      setOpen(false)
      if (focus) btnRef.current?.focus()
    },
    rootRef,
    btnRef,
    id,
  }
}

// Pfeiltasten in einer Liste von Optionen oder Feldern ([data-opt]): links und rechts der Reihe nach,
// oben und unten zur nächsten Zeile (nach Lage auf dem Bildschirm, damit Kacheln in Spalten und das
// Raster der Sessionen gleich gehen), Pos1 und Ende an den Anfang und das Ende
export function moveByKeys(e: ReactKeyboardEvent<HTMLElement>) {
  const keys = ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End']
  if (!keys.includes(e.key)) return
  const items = [...e.currentTarget.querySelectorAll<HTMLElement>('[data-opt]')].filter((el) => el.offsetParent !== null)
  const cur = items.indexOf(document.activeElement as HTMLElement)
  if (cur < 0 || !items.length) return
  let next = cur
  if (e.key === 'Home') next = 0
  else if (e.key === 'End') next = items.length - 1
  else if (e.key === 'ArrowLeft') next = Math.max(0, cur - 1)
  else if (e.key === 'ArrowRight') next = Math.min(items.length - 1, cur + 1)
  else {
    const r = items[cur].getBoundingClientRect()
    const cx = r.left + r.width / 2
    const up = e.key === 'ArrowUp'
    const rows = items
      .map((el, i) => ({ i, b: el.getBoundingClientRect() }))
      .filter(({ b }) => (up ? b.bottom <= r.top + 2 : b.top >= r.bottom - 2))
    if (rows.length) {
      const edge = up ? Math.max(...rows.map((x) => x.b.top)) : Math.min(...rows.map((x) => x.b.top))
      const row = rows.filter((x) => Math.abs(x.b.top - edge) < 4)
      next = row.reduce((a, b) => (Math.abs(b.b.left + b.b.width / 2 - cx) < Math.abs(a.b.left + a.b.width / 2 - cx) ? b : a)).i
    }
  }
  e.preventDefault()
  items[next].focus()
}

