import { type ComponentProps, Suspense, lazy } from 'react'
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

export function LazyViewer(props: ComponentProps<typeof StoryViewerType>) {
  return (
    <Suspense fallback={wait}>
      <Viewer {...props} />
    </Suspense>
  )
}

export function LazyBundeshaus(props: ComponentProps<typeof BundeshausType>) {
  return (
    <Suspense fallback={wait}>
      <House {...props} />
    </Suspense>
  )
}
