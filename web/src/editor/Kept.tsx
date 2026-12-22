import { type ReactNode, useState } from 'react'
import { type SentDraft, type SentStore, MAX_SENT } from './sentStore'
import { type KeptItem, focusLater, when } from './sentView'

// Gesendete Entwürfe anzeigen, gemeinsam für KI-Texte (KiTexte.tsx) und Seitentexte (Editor.tsx):
// Schritte nach dem Senden, «Zurückholen», «Ansehen» und «Löschen»
// (docs/inhalte.md, «Gesendeter Entwurf»)

export const Check = () => <path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
export const Cross = () => <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />

// Schritte nach dem Senden: Titel, Text, Stand; der Link steht beim fehlgeschlagenen Schritt
export type StepState = 'done' | 'run' | 'fail' | 'wait' | 'skip'
const WORD: Record<StepState, string> = { done: 'erledigt', run: 'läuft', fail: 'fehlgeschlagen', wait: 'wartet', skip: 'entfällt' }
const MARK: Partial<Record<StepState, ReactNode>> = { done: <Check />, fail: <Cross /> }

export function Steps({ steps, failUrl }: { steps: [string, string, StepState][]; failUrl?: string | null }) {
  const cur = steps.findIndex(([, , s]) => s !== 'done' && s !== 'skip')
  const at = cur < 0 ? steps.length - 1 : cur
  return (
    <ol className="ki-steps" aria-label="Stand der Übermittlung">
      {steps.map(([title, text, st], i) => (
        <li key={title} className={`is-${st}${i === at ? ' is-cur' : ''}`}>
          <span className="ki-step-n" aria-hidden="true">
            {MARK[st] ? (
              <svg className="ki-i" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                {MARK[st]}
              </svg>
            ) : (
              i + 1
            )}
          </span>
          <span>
            {i === at && (
              <span className="ki-stepof">
                Schritt {i + 1} von {steps.length}:{' '}
              </span>
            )}
            <b>{title}</b>
            <span className="ki-sr"> ({WORD[st]})</span>
            <small>
              {text}
              {st === 'fail' && failUrl ? (
                <>
                  {' '}
                  <a href={failUrl} rel="noopener noreferrer" target="_blank">
                    Lauf auf GitHub<span className="ki-sr"> (neues Fenster)</span>
                  </a>
                </>
              ) : null}
            </small>
          </span>
        </li>
      ))}
    </ol>
  )
}

// Nicht aufbewahrt (Speicher voll oder gesperrt) und was beim nächsten Senden wegfällt
export function KeptNotes<D>({ store, next, save }: { store: SentStore<D>; next: SentDraft<D>[]; save: string }) {
  return (
    <>
      {store.unsaved() && (
        <div className="ki-draft-warn">
          <p>
            <strong>Nicht aufbewahrt:</strong> Der Browser konnte den gesendeten Entwurf nicht speichern. Seite offen lassen, bis er übernommen ist.
          </p>
        </div>
      )}
      {next.length > 0 && (
        <p className="ki-small ki-save-why">
          Höchstens {MAX_SENT} gesendete Entwürfe bleiben im Browser. Beim nächsten {save} fällt weg: Entwurf vom {next.map((e) => when(e.at)).join(', ')}.
        </p>
      )}
    </>
  )
}

// Gesendete Entwürfe, deren Lauf rot endete oder deren Stand unbekannt ist: zurückholen, ansehen
// (Texte zum Kopieren, auch auf altem Stand) oder löschen. again: «bis du neu speicherst»
export function Kept<D>({
  items,
  size,
  back,
  again,
  texts,
  open,
  setOpen,
  busy,
  onRecall,
  onReload,
  onDelete,
}: {
  items: KeptItem<D>[]
  size: (e: SentDraft<D>) => string
  back: (e: SentDraft<D>) => boolean
  again: string
  texts: (e: SentDraft<D>) => ReactNode
  open: string | null
  setOpen: (key: string | null) => void
  busy: boolean
  onRecall: (e: SentDraft<D>) => void
  onReload: () => void
  onDelete: (k: KeptItem<D>) => void
}) {
  const [ask, setAsk] = useState<string | null>(null)
  return (
    <div className="ki-draft-warn ki-kept" role="group" aria-label="Gesendete Entwürfe">
      {items.map((k) => {
        const { e, state, url } = k
        const name = `Entwurf vom ${when(e.at)}`
        const isBack = back(e)
        const sr = <span className="ki-sr"> ({name})</span>
        const cancel = () => {
          setAsk(null)
          focusLater(`ki-kept-ask-${e.key}`)
        }
        return (
          <div key={e.key} className="ki-kept-item">
            <p>
              <strong>{state === 'abgelehnt' ? 'Lauf fehlgeschlagen:' : 'Übernahme unbekannt:'}</strong> {name}, {size(e)}. Bitte{' '}
              {url ? (
                <a href={url} rel="noopener noreferrer" target="_blank">
                  auf GitHub<span className="ki-sr"> (neues Fenster)</span>
                </a>
              ) : (
                'auf GitHub'
              )}{' '}
              nachsehen, ob er übernommen ist.
            </p>
            {isBack && <p>Im Entwurf; bleibt hier aufbewahrt, bis du neu {again}.</p>}
            {ask === e.key ? (
              <div
                className="ki-row"
                onKeyDown={(ev) => {
                  if (ev.key !== 'Escape') return
                  ev.preventDefault()
                  cancel()
                }}
              >
                <button type="button" className="ki-btn ki-small ki-danger-solid" aria-disabled={busy || undefined} onClick={() => !busy && onDelete(k)}>
                  Endgültig löschen{sr}
                </button>
                <button type="button" id={`ki-kept-keep-${e.key}`} className="ki-btn ki-small" onClick={cancel}>
                  Abbrechen
                </button>
              </div>
            ) : (
              <div className="ki-row">
                {!isBack && (
                  <button type="button" className="ki-btn ki-small" aria-disabled={busy || undefined} onClick={() => !busy && onRecall(e)}>
                    Zurückholen{sr}
                  </button>
                )}
                <button type="button" id={`ki-kept-view-${e.key}`} className="ki-btn ki-small" aria-expanded={open === e.key} onClick={() => setOpen(open === e.key ? null : e.key)}>
                  {open === e.key ? 'Liste schliessen' : 'Ansehen'}
                  {sr}
                </button>
                <button type="button" className="ki-btn ki-small" aria-disabled={busy || undefined} onClick={() => !busy && onReload()}>
                  Neuen Stand laden
                </button>
                <button
                  type="button"
                  id={`ki-kept-ask-${e.key}`}
                  className="ki-btn ki-small"
                  onClick={() => {
                    setAsk(e.key)
                    focusLater(`ki-kept-keep-${e.key}`)
                  }}
                >
                  Löschen{sr}
                </button>
              </div>
            )}
            {open === e.key && texts(e)}
          </div>
        )
      })}
    </div>
  )
}
