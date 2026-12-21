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

// Teilen-Menü (M2.2, Entwurf «Teilen und Einbetten»): Link, Zitat, Code, Zurück, Schliessen, neues Fenster
export function LinkIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2" {...STROKE} />
    </svg>
  )
}

export function QuoteIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M5 7h5v5c0 3-1.5 5-4 5.5M14 7h5v5c0 3-1.5 5-4 5.5" {...STROKE} />
    </svg>
  )
}

export function CodeIcon({ className, size = 20 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5M13.5 5l-3 14" {...STROKE} />
    </svg>
  )
}

export function BackIcon({ className, size = 18 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M14.5 6L8.5 12l6 6" {...STROKE} />
    </svg>
  )
}

export function CloseIcon({ className, size = 18 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M6 6l12 12M18 6L6 18" {...STROKE} />
    </svg>
  )
}

export function ExternalIcon({ className, size = 16 }: IconProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M9 5h10v10M19 5L6 18" {...STROKE} />
    </svg>
  )
}
