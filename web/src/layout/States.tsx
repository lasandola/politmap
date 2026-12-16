import type { ReactNode } from 'react'
import { useI18n } from '../i18n'
import { homePath } from '../lib/route'
import { Link } from './Link'

// Zustände einheitlich auf allen Seiten (UX-Konzept, «Zustände»): mit Wort, nie nur mit Farbe, dort,
// wo die Zahl stünde.
// Fehler: Daten nicht ladbar (auch nach Neuladen). Ruhiger Satz, «Erneut versuchen» lädt die Seite neu,
// dazu der Weg zur Startseite. Klasse «state» ohne aria-busy: das Vorrendern erkennt so einen Fehler.
export function ErrorState({ wrap = false }: { wrap?: boolean }) {
  const { lang, m } = useI18n()
  return (
    <div className={`state state-error${wrap ? ' wrap' : ''}`}>
      <p>{m.state.error}</p>
      <p className="state-actions">
        <button type="button" className="btn btn-secondary" onClick={() => location.reload()}>
          {m.state.retry}
        </button>
        <Link className="state-home" href={homePath(lang)}>
          {m.state.toHome}
        </Link>
      </p>
    </div>
  )
}

// Leer: Filter ohne Treffer, Session ohne Abstimmungen. Ein Satz, gleiche Form überall; nicht «state»,
// weil eine leere Liste ein gültiger Inhalt ist.
export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="state-empty">
      <p>{children}</p>
      {action && <p className="state-actions">{action}</p>}
    </div>
  )
}
