// Bildmarke «Kippender Sitz» (Entscheid N9, Redesign 15.12.2026): Halbrund aus fünf Sitzen, die
// Mehrheit gefüllt, ein Sitz kippt (Akzent), einer bleibt offen. Geometrie aus dem Logo-Generator,
// viewBox auf die Sitze zugeschnitten. Sitze in Schriftfarbe, der kippende Sitz in --mark-accent:
// auf Rot Tacha, auf Weiss Cornflower (gesetzt über .brand).
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="4 28 112 72" aria-hidden="true" focusable="false">
      <circle cx="20" cy="84" r="14" fill="currentColor" />
      <circle cx="31.72" cy="55.72" r="14" fill="currentColor" />
      <circle cx="60" cy="44" r="14" fill="currentColor" />
      <ellipse
        cx="88.28"
        cy="55.72"
        rx="5.88"
        ry="14"
        transform="rotate(45 88.28 55.72)"
        fill="var(--mark-accent, currentColor)"
      />
      <circle cx="100" cy="84" r="10.25" fill="none" stroke="currentColor" strokeWidth="7.5" />
    </svg>
  )
}

// Wortmarke: das erste i als punktloses ı (U+0131) mit eigenem Punkt in der Farbe des kippenden
// Sitzes (per CSS, .brand-i). Vorgelesen und kopiert wird der Name unverändert: die gezeichnete Form
// ist für Screenreader verborgen, der Name steht daneben unsichtbar im Text.
export function BrandName({ name }: { name: string }) {
  const i = name.indexOf('i')
  if (i < 0) return <span className="brand-name">{name}</span>
  return (
    <span className="brand-name">
      <span aria-hidden="true">
        {name.slice(0, i)}
        <span className="brand-i">{'ı'}</span>
        {name.slice(i + 1)}
      </span>
      <span className="visually-hidden">{name}</span>
    </span>
  )
}
