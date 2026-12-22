import { Component, type ReactNode, useContext, useEffect } from 'react'
import { I18nContext, catalogs } from '../i18n'
import { embedAnchor } from '../lib/embed'
import { parseRoute } from '../lib/route'
import { EmbedCrash } from './Embed'
import { EmbedContext } from './embedSlot'
import { LiveRegion } from './LiveRegion'
import { ErrorState } from './States'

// Fehlergrenze um den Seiteninhalt (App.tsx): Ein Fehler beim Zeichnen oder ein Teil, der auch nach dem
// einmaligen Neuladen fehlt (lib/reload.ts), zeigt den Fehlerzustand statt einer leeren Seite. Kopf,
// Tab-Leiste und Fuss bleiben stehen. Eine andere Seite (path) beginnt wieder ohne Fehler.
interface Props {
  path: string
  children: ReactNode
}
interface State {
  failed: boolean
  at: string | null // Seite, auf der der Fehler auftrat; null: gerade eben, noch nicht zugeordnet
}
export class ErrorBoundary extends Component<Props, State> {
  state: State = { failed: false, at: null }

  static getDerivedStateFromError(): State {
    return { failed: true, at: null }
  }

  static getDerivedStateFromProps({ path }: Props, { failed, at }: State): State | null {
    if (!failed || at === path) return null
    return at === null ? { failed, at: path } : { failed: false, at: null }
  }

  render() {
    return this.state.failed ? <Crash /> : this.props.children
  }
}

function Crash() {
  return useContext(EmbedContext) !== null ? <EmbedCrash /> : <ErrorState page />
}

// Fehler ausserhalb der Grenze (Kopf, Fuss, App selbst; main.tsx): React hat alles abgebaut, es bleibt nur
// der Fehlerzustand. Ohne App wechselt Zurück die Seite nicht mehr, darum lädt sie dann neu.
export function CrashScreen() {
  const lang = parseRoute(location.pathname).lang ?? 'de'
  useEffect(() => {
    const from = location.pathname
    const back = () => {
      if (location.pathname !== from) location.reload()
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  return (
    <I18nContext.Provider value={{ lang, m: catalogs[lang] }}>
      <EmbedContext.Provider value={embedAnchor(location.search)}>
        <div className="app-body">
          <Crash />
        </div>
        <LiveRegion />
      </EmbedContext.Provider>
    </I18nContext.Provider>
  )
}
