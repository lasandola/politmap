import { type ReactNode, useRef } from 'react'
import { useSwitchFade } from '../lib/glide'

// Block, der beim Wechsel des Rats überblendet statt zu gleiten (Muster sind je Rat eigene, B1)
export function SwitchFade({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useSwitchFade(ref)
  return <div ref={ref}>{children}</div>
}
