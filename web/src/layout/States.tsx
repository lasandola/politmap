import { type ReactNode, useEffect, useRef } from 'react'
import { useI18n } from '../i18n'
import { announce, retract } from '../lib/glide'
import { homePath, parseRoute } from '../lib/route'
import { FAILED_ATTR } from '../lib/startup'
import { Link } from './Link'

// Zustände einheitlich auf allen Seiten (UX-Konzept, «Zustände»): mit Wort, nie nur mit Farbe, dort,
// wo die Zahl stünde.
// Fehler: Daten nicht ladbar (auch nach Neuladen). Ruhiger Satz, «Erneut versuchen» lädt die Seite neu,
// dazu der Weg zur Startseite. Klasse «state» ohne aria-busy: das Vorrendern erkennt so einen Fehler.
// page: die ganze Seite liess sich nicht zeichnen (layout/ErrorBoundary.tsx).
export function ErrorState({ wrap = false, page = false }: { wrap?: boolean; page?: boolean }) {
  const { lang, m } = useI18n()
  if (page) return <PageError />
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

// Startseite als gewöhnlicher Link: lädt neu, auch wenn die App selbst nicht mehr läuft.
// Fokus auf den Titel nur, wenn er mit der alten Seite verloren ging (Fokus auf body), sonst Ansage über die
// Live-Region; beim ersten Laden (noch ohne data-ready, main.tsx) keines von beiden.
function PageError() {
  const { lang, m } = useI18n()
  const title = useRef<HTMLHeadingElement>(null)
  const { crashTitle, crashText } = m.state
  useEffect(() => {
    if (!document.getElementById('root')?.hasAttribute('data-ready')) return
    if (document.activeElement === document.body) title.current?.focus({ preventScroll: true })
    if (document.activeElement === title.current) return
    const text = `${crashTitle} ${crashText}`
    announce(text)
    return () => retract(text) // die nächste Seite steht nicht mehr unter dieser Ansage
  }, [crashTitle, crashText])
  return (
    <main className="page" id="main" {...{ [FAILED_ATTR]: '' }}>
      <div className="state state-error wrap">
        <h1 className="state-title" tabIndex={-1} ref={title}>
          {crashTitle}
        </h1>
        <p>{crashText}</p>
        <p className="state-actions">
          <button type="button" className="btn btn-secondary" onClick={() => location.reload()}>
            {m.state.reloadPage}
          </button>
          {parseRoute(location.pathname).page !== 'home' && (
            <a className="state-home" href={homePath(lang)}>
              {m.state.toHome}
            </a>
          )}
        </p>
      </div>
    </main>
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
