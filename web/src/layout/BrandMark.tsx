// Bildmarke «Kippender Sitz» (Entscheid N9), vereinfachte Form für Kopf und Favicon:
// Halbrund aus fünf Sitzen, die Mehrheit gefüllt, ein Sitz kippt (Akzent), einer bleibt offen.
// Geometrie aus dem Logo-Generator, viewBox auf die Sitze zugeschnitten. Nur Tinte und Akzent.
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
        fill="var(--accent)"
      />
      <circle cx="100" cy="84" r="10.25" fill="none" stroke="currentColor" strokeWidth="7.5" />
    </svg>
  )
}
