import type { ReactNode } from 'react'

export interface TipState {
  x: number
  y: number
  content: ReactNode
}

// Einfacher Hinweis über einer Grafik, positioniert relativ zum umgebenden Element
export function ChartTip({ tip, width }: { tip: TipState | null; width: number }) {
  if (!tip) return null
  const w = 240
  const left = Math.min(Math.max(0, tip.x + 14), Math.max(0, width - w))
  return (
    <div className="tip chart-tip" role="tooltip" style={{ left, top: tip.y + 14, width: w }}>
      {tip.content}
    </div>
  )
}
