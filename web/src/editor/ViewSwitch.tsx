import { type View, viewPath } from './view'

// Umschalter «Seitentexte | KI-Texte | Status» in allen Ansichten der Redaktion, immer in dieser
// Folge (WCAG 3.2.3). Echte Links (neuer Tab geht), ein normaler Klick wechselt ohne Neuladen,
// damit kein Entwurf verloren geht. panel: in der Seitenleiste der Seitentexte (Fläche der Seitenleiste),
// sonst in der Glas-Pille von RedNav.

export function ViewSwitch({ view, onSwitch, panel }: { view: View; onSwitch: (v: View) => void; panel?: boolean }) {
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
    <nav className={panel ? 'ed-switch' : 'rn-nav'} aria-label="Bereich der Redaktion">
      {item('seiten', 'Seitentexte')}
      {item('ki', 'KI-Texte')}
      {item('status', 'Status')}
    </nav>
  )
}
