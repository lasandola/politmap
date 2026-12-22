import { Component, type ComponentProps, type ReactNode, Suspense, lazy } from 'react'
import { orReload } from '../../lib/reload'
import type { Bundeshaus as BundeshausType } from './Bundeshaus'
import type { StoryViewer as StoryViewerType } from './StoryViewer'

// Betrachter und Bundeshaus-Zeichnung nicht im Hauptbundle (deferred.ts, ein Teil). Platzhalter mit
// aria-busy: Das Vorrendern und der Tausch in main.tsx warten, bis die Zeichnung da ist, darum fehlt
// sie in den vorgerenderten Seiten nicht. Der Platzhalter ist leer und nimmt keinen Platz (Zeichnung
// liegt absolut, der Betrachter als Portal über der Seite).

const load = () => orReload(import('./deferred'))
const Viewer = lazy(() => load().then((x) => ({ default: x.StoryViewer })))
const House = lazy(() => load().then((x) => ({ default: x.Bundeshaus })))

const wait = <span className="st-lazy-wait" aria-busy="true" />

// Fehlt der Teil auch nach dem Neuladen, fehlt nur er, nicht die ganze Seite (layout/ErrorBoundary.tsx):
// keine Zeichnung, statt des Betrachters onFail. Erst nach dem Zeichnen, weil onFail die Seite wechseln darf.
class PartBoundary extends Component<{ children: ReactNode; onFail?: () => void }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch() {
    const { onFail } = this.props
    if (onFail) setTimeout(onFail)
  }

  render() {
    return this.state.failed ? null : this.props.children
  }
}

// onFail: Der Betrachter lässt sich nicht zeigen (schliessen oder zur Seite des Stapels)
export function LazyViewer({ onFail, ...props }: ComponentProps<typeof StoryViewerType> & { onFail: () => void }) {
  return (
    <PartBoundary onFail={onFail}>
      <Suspense fallback={wait}>
        <Viewer {...props} />
      </Suspense>
    </PartBoundary>
  )
}

export function LazyBundeshaus(props: ComponentProps<typeof BundeshausType>) {
  return (
    <PartBoundary>
      <Suspense fallback={wait}>
        <House {...props} />
      </Suspense>
    </PartBoundary>
  )
}
