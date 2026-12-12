import { type PointerEvent, useState } from 'react'
import { SwipeTracker, type SwipeOptions } from './swipe'

// Wischen auf einem Element (Bühne des Intros, Bühne des Bilanz-Kopfs). Regeln und Werte in
// lib/swipe.ts. Rückgabe: Pointer-Handler für genau dieses Element (kein globaler Handler), der
// Versatz zum Mitziehen und ob gerade gezogen wird. Bei «Bewegung reduzieren» kein Mitziehen, der
// Wechsel kommt beim Loslassen. Maus: Zeiger festhalten, damit das Ziehen über den Rand nicht abreisst.

interface Args extends SwipeOptions {
  onSwipe: (dir: 1 | -1) => void // 1 = weiter, -1 = zurück
  canNext: boolean
  canPrev: boolean
}

function reducedMotion(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function useSwipe({ onSwipe, canNext, canPrev, mouseStart }: Args) {
  const [tracker] = useState(() => new SwipeTracker({ mouseStart }))
  const [offset, setOffset] = useState(0)
  const [dragging, setDragging] = useState(false)

  const reset = () => {
    setOffset(0)
    setDragging(false)
  }

  const handlers = {
    onPointerDown: (e: PointerEvent<HTMLElement>) => {
      const r = tracker.down(e)
      if (r === 'abort') reset()
      if (r === 'start' && e.pointerType === 'mouse') {
        try {
          e.currentTarget.setPointerCapture(e.pointerId)
        } catch {
          // synthetische Ereignisse ohne aktiven Zeiger
        }
      }
    },
    onPointerMove: (e: PointerEvent<HTMLElement>) => {
      const x = tracker.move(e, (dir) => (dir === 1 ? !canNext : !canPrev), reducedMotion())
      if (x === null) return
      setOffset(x)
      setDragging(x !== 0)
    },
    onPointerUp: (e: PointerEvent<HTMLElement>) => {
      const dir = tracker.up(e)
      reset()
      if (dir === 1 && canNext) onSwipe(1)
      else if (dir === -1 && canPrev) onSwipe(-1)
    },
    onPointerCancel: (e: PointerEvent<HTMLElement>) => {
      tracker.cancel(e)
      reset()
    },
  }
  return { handlers, offset, dragging }
}
