// Eigene Bedienzeichen, keine Icon-Bibliothek. Raster 24, Strich 1.6 wie
// Lupe und Pfeile der Website. Nur Schmuck: das Wort steht immer daneben oder im aria-label des Knopfs.
const STROKE = {
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.6,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
} as const

interface IconProps {
  className?: string
  size?: number
}

// Teilen: Pfeil aus der Schale
export function ShareIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M12 14.5V3.5M7.5 8L12 3.5 16.5 8" {...STROKE} />
      <path d="M8 11H6.5A1.5 1.5 0 0 0 5 12.5v6A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5v-6a1.5 1.5 0 0 0-1.5-1.5H16" {...STROKE} />
    </svg>
  )
}

// Text der Redaktion («von Menschen geschrieben»): Stift, statt der Funken des KI-Hinweises
export function PenIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M15.5 4.5l4 4L9 19l-5 1 1-5z" {...STROKE} />
      <path d="M13.5 6.5l4 4" {...STROKE} />
    </svg>
  )
}

// KI-Hinweis: zwei Funken
export function AiIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path
        d="M10 3.5l1.6 4.9a3 3 0 0 0 1.9 1.9l4.9 1.6-4.9 1.6a3 3 0 0 0-1.9 1.9L10 20.3l-1.6-4.9a3 3 0 0 0-1.9-1.9L1.6 11.9l4.9-1.6a3 3 0 0 0 1.9-1.9z"
        fill="currentColor"
      />
      <path
        d="M18.5 2.5l.7 2a1.4 1.4 0 0 0 .8.8l2 .7-2 .7a1.4 1.4 0 0 0-.8.8l-.7 2-.7-2a1.4 1.4 0 0 0-.8-.8l-2-.7 2-.7a1.4 1.4 0 0 0 .8-.8z"
        fill="currentColor"
      />
    </svg>
  )
}
