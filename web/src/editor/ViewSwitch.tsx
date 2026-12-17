import { type View, viewPath } from './view'

// Umschalter «Seitentexte | KI-Texte | Status» oben in allen Ansichten des Editors, immer in dieser
// Folge (WCAG 3.2.3). Echte Links (neuer Tab geht), ein normaler Klick wechselt ohne Neuladen,
// damit kein Entwurf verloren geht. glass: Navigation in der Glas-Pille der Seite Status.

export function ViewSwitch({ view, onSwitch, onBrand, glass }: { view: View; onSwitch: (v: View) => void; onBrand?: boolean; glass?: boolean }) {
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
    <nav className={glass ? 'sd-nav' : `ed-switch${onBrand ? ' is-on-brand' : ''}`} aria-label="Bereich der Redaktion">
      {item('seiten', 'Seitentexte')}
      {item('ki', 'KI-Texte')}
      {item('status', 'Status')}
    </nav>
  )
}
