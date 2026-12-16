import { useI18n } from '../i18n'

// Marke «neu» (B9, lib/seenVotes.ts): statisch, ohne Puls. Punkt und kurzes Wort, für Screenreader mit
// «seit dem letzten Besuch». Entsteht erst im Browser, nie im vorgerenderten HTML.
export function NewMark() {
  const { m } = useI18n()
  return (
    <span className="vnew">
      <i className="vnew-dot" aria-hidden="true" />
      {m.seen.mark}
      <span className="visually-hidden"> {m.seen.since}</span>
    </span>
  )
}
