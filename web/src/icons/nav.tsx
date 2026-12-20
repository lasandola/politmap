// Zeichen der Tab-Leiste am Handy und der Pfeile in Knöpfen. Jedes Zeichen zeigt den Begriff
// daneben (Übersicht, Bilanz, Geschäfte, Abstimmungen, Suche), nicht die Bildmarke.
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

// Übersicht: vier Kacheln, eine gefüllt wie der Einstieg in die aktuelle Session
export function OverviewIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <rect x="3.8" y="3.8" width="7" height="7" rx="1.6" {...STROKE} fill="currentColor" />
      <rect x="13.2" y="3.8" width="7" height="7" rx="1.6" {...STROKE} />
      <rect x="3.8" y="13.2" width="7" height="7" rx="1.6" {...STROKE} />
      <rect x="13.2" y="13.2" width="7" height="7" rx="1.6" {...STROKE} />
    </Svg>
  )
}

// Bilanz (bilan, bilancio, von ital. bilancia): Waage, die zur Mehrheit kippt; die volle Schale links
export function BalanceIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M6 8.7L18 6.3M12 7.5V20.2M8.5 20.2h7" {...STROKE} />
      <path d="M6 8.7l-2.2 5.3M6 8.7l2.2 5.3M18 6.3l-2.2 5.3M18 6.3l2.2 5.3" {...STROKE} />
      <path d="M3.5 14h5a2.5 2.5 0 0 1-5 0z" {...STROKE} fill="currentColor" />
      <path d="M15.5 11.6h5a2.5 2.5 0 0 1-5 0z" {...STROKE} />
      <circle cx="12" cy="7.5" r="1.4" fill="currentColor" />
    </Svg>
  )
}

// Geschäfte (objets, oggetti): Dossier, aus dem ein Blatt ragt
export function DossierIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M6.5 8.5V4.5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v5.8M9.3 6.4h5.4" {...STROKE} />
      <path d="M3.5 9.5a1 1 0 0 1 1-1h4l1.6 1.8h9.4a1 1 0 0 1 1 1v8.2a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1z" {...STROKE} />
    </Svg>
  )
}

// Abstimmungen (votes, votazioni): Stimmzettel mit Haken, der in die Urne geht
export function BallotIcon(p: IconProps) {
  return (
    <Svg {...p}>
      <path d="M8.3 12.2V4.5a1 1 0 0 1 1-1h5.4a1 1 0 0 1 1 1v7.7M10.4 7.9l1.2 1.2 2.2-2.5" {...STROKE} />
      <path d="M3.5 12.2h17M5 12.2v7.3a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-7.3M9.5 16.5h5" {...STROKE} />
    </Svg>
  )
}

// Suche: Lupe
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
