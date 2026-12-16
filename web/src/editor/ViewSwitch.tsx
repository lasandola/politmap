import { type View, viewPath } from './view'

// Umschalter «Seitentexte | KI-Texte» oben in beiden Ansichten des Editors. Echte Links (neuer Tab
// geht), ein normaler Klick wechselt ohne Neuladen, damit kein Entwurf verloren geht.

export function ViewSwitch({ view, onSwitch, onBrand }: { view: View; onSwitch: (v: View) => void; onBrand?: boolean }) {
  const item = (v: View, label: string) => (
    <a
      href={viewPath(v)}
      aria-current={v === view ? 'page' : undefined}
      onClick={(e) => {
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        if (v !== view) onSwitch(v)
      }}
    >
      {label}
    </a>
  )
  return (
    <nav className={`ed-switch${onBrand ? ' is-on-brand' : ''}`} aria-label="Bereich der Redaktion">
      {item('seiten', 'Seitentexte')}
      {item('ki', 'KI-Texte')}
    </nav>
  )
}
