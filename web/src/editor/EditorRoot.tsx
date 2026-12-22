import { useEffect, useState, useSyncExternalStore } from 'react'
import { type Session, loadSession } from './api'
import { Editor } from './Editor'
import { KiTexte, type Sent, type Translating } from './KiTexte'
import { Status } from './Status'
import type { Draft, UndoStep } from './kiModel'
import { sentStore } from './sentStore'
import { type View, viewOf, viewPath } from './view'

// Drei Ansichten in einem Editor: Seitentexte (die echte Website zum Anklicken), KI-Texte
// (Dashboard, /de/ki-texte/) und Status (Betrieb, /de/status/). Sitzung, Entwurf und gestartete Läufe der KI-Texte liegen hier,
// damit sie einen Wechsel der Ansicht überstehen; die Seitentexte halten ihren Stand selbst.
export function EditorRoot() {
  const [view, setView] = useState<View>(() => viewOf(location.pathname))
  const [session, setSession] = useState<Session | null>(null)
  const [draft, setDraft] = useState<Draft>({})
  const [submitted, setSubmitted] = useState<Record<string, string>>({})
  // Gestartete Läufe (Schlüssel runKey, Zeit ISO): Knopf gesperrt bis fertig oder neu geladen
  const [started, setStarted] = useState<Record<string, string>>({})
  // Gespeicherte Geschäfte mit «fr und it danach neu übersetzen» (Id): gesperrt bis zum Neuladen
  const [translating, setTranslating] = useState<Record<string, Translating>>({})
  // Rückgängig-Stapel des Entwurfs und der zuletzt gesendete Entwurf (Fortschritt nach dem Speichern)
  const [undo, setUndo] = useState<UndoStep[]>([])
  const [sent, setSent] = useState<Sent | null>(null)

  useEffect(() => {
    loadSession().then(setSession, () => setSession(null))
  }, [])

  useEffect(() => {
    const onPop = () => setView(viewOf(location.pathname))
    addEventListener('popstate', onPop)
    return () => removeEventListener('popstate', onPop)
  }, [])

  // Gesendeter Entwurf, den der Browser nicht speichern konnte: in jeder Ansicht vor dem Verlassen warnen
  const unsaved = useSyncExternalStore(sentStore.subscribe, sentStore.unsaved)
  useEffect(() => {
    if (!unsaved) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [unsaved])

  const onSwitch = (v: View) => {
    history.pushState(null, '', viewPath(v))
    window.scrollTo(0, 0)
    setView(v)
  }

  useEffect(() => {
    document.title = view === 'ki' ? 'KI-Texte · Politmap Redaktion' : view === 'status' ? 'Status · Politmap Redaktion' : 'Politmap · Redaktion'
  }, [view])

  if (view === 'status') return <Status session={session} onSwitch={onSwitch} />
  return view === 'ki' ? (
    <KiTexte
      session={session}
      draft={draft}
      setDraft={setDraft}
      submitted={submitted}
      setSubmitted={setSubmitted}
      started={started}
      setStarted={setStarted}
      translating={translating}
      setTranslating={setTranslating}
      undo={undo}
      setUndo={setUndo}
      sent={sent}
      setSent={setSent}
      onSwitch={onSwitch}
    />
  ) : (
    <Editor session={session} onSwitch={onSwitch} />
  )
}
