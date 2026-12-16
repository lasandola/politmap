import { useState } from 'react'
import { ShareIcon } from '../icons/ui'
import { useI18n } from '../i18n'

// «Teilen» je Abschnitt: teilt die Adresse der Seite mit dem Sprung zum Abschnitt.
// Mit Web Share API (Handy) das Teilen-Menü des Geräts, sonst Kopieren in die Zwischenablage mit
// Rückmeldung. Kein Bild, nur der Link. title: Name des Abschnitts für das Teilen-Menü und den Vorleser.
// path: andere Seite als die aktuelle (z. B. Story-Karte im Betrachter: Seite ihres Stapels)
export function ShareButton({ anchor, title, iconOnly = false, path, className }: { anchor: string; title: string; iconOnly?: boolean; path?: string; className?: string }) {
  const { m } = useI18n()
  const [done, setDone] = useState(false)
  const share = async () => {
    const url = `${location.origin}${path ?? location.pathname}#${anchor}`
    try {
      if (typeof navigator.share === 'function') {
        await navigator.share({ title: `${title} · ${m.brand}`, url })
        return
      }
      await navigator.clipboard.writeText(url)
      setDone(true)
      window.setTimeout(() => setDone(false), 2500)
    } catch {
      // abgebrochen oder ohne Zugriff auf die Zwischenablage: nichts weiter
    }
  }
  return (
    <>
      <button type="button" className={className ?? `btn-share${iconOnly ? ' icon-only' : ''}`} onClick={share} aria-label={m.share.aria(title)} title={iconOnly ? m.share.label : undefined}>
        <ShareIcon />
        {!iconOnly && <span aria-hidden="true">{done ? m.share.copied : m.share.label}</span>}
      </button>
      <span className="visually-hidden" role="status" aria-live="polite">
        {done ? m.share.copied : ''}
      </span>
    </>
  )
}
