// Zeichen der Tab-Leiste am Handy und der Pfeile in Knöpfen (Redesign Etappe 2, Tafel DSGeschaeftMobil).
// Eigene Zeichen, Raster 24, Strich 1.6 wie icons/ui.tsx. Nur Schmuck: das Wort steht immer daneben.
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

function Svg({ className, size = 24, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg className={className} viewBox="0 0 24 24" width={size} height={size} aria-hidden="true" focusable="false">
      {children}
    </svg>
  )
}

// Übersicht: fünf Sitze im Bogen (wie die Bildmarke, ohne Kippen)
export function OverviewIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <g transform="translate(0 2) scale(.2)" fill="currentColor">
        <circle cx="12" cy="74" r="13" />
        <circle cx="25" cy="44" r="13" />
        <circle cx="55" cy="32" r="13" />
        <circle cx="85" cy="44" r="13" />
        <circle cx="98" cy="74" r="13" />
      </g>
    </Svg>
  )
}

// Bilanz: kleines Halbrund
export function HemiIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <g fill="currentColor">
        <circle cx="4" cy="18" r="2.2" />
        <circle cx="5.6" cy="12" r="2.2" />
        <circle cx="9.2" cy="7.8" r="2.2" />
        <circle cx="14.8" cy="7.8" r="2.2" />
        <circle cx="18.4" cy="12" r="2.2" />
        <circle cx="20" cy="18" r="2.2" />
        <circle cx="9.4" cy="15" r="2.2" />
        <circle cx="14.6" cy="15" r="2.2" />
      </g>
    </Svg>
  )
}

// Geschäfte: Blatt mit Zeilen
export function DocIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M7 3.5h7l4 4v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-15a1 1 0 0 1 1-1z" {...STROKE} />
      <path d="M13.5 3.5v4.5H18M9 12h6M9 15.5h6" {...STROKE} />
    </Svg>
  )
}

// Abstimmungen: Liste
export function ListIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M8.5 7h11M8.5 12h11M8.5 17h11" {...STROKE} />
      <circle cx="4.5" cy="7" r="1.3" fill="currentColor" />
      <circle cx="4.5" cy="12" r="1.3" fill="currentColor" />
      <circle cx="4.5" cy="17" r="1.3" fill="currentColor" />
    </Svg>
  )
}

export function SearchIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <circle cx="11" cy="11" r="6.5" {...STROKE} />
      <path d="M16 16l4.5 4.5" {...STROKE} />
    </Svg>
  )
}

// Pfeil nach rechts in Knöpfen
export function ArrowIcon(p: IconProps) {
  return (
    <Svg size={20} {...p}>
      <path d="M4.5 12h14M13 6.5l5.5 5.5-5.5 5.5" {...STROKE} />
    </Svg>
  )
}
