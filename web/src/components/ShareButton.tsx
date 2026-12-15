import { useEffect, useRef, useState } from 'react'
import { ShareIcon } from '../icons/ui'
import { useI18n } from '../i18n'

// Teilen je Abschnitt (Redesign 15.12.2026): kopiert nur den Link auf den Abschnitt, kein Bild.
// Der sichtbare Name «Teilen» steht vorne im zugänglichen Namen, der Abschnitt folgt versteckt.
// Die Bestätigung kommt über eine eigene Ansage neben dem Knopf.
export function ShareButton({ target, label }: { target: string; label: string }) {
  const { m } = useI18n()
  const [copied, setCopied] = useState(false)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const copy = () => {
    const url = `${location.origin}${location.pathname}${location.search}#${target}`
    navigator.clipboard
      ?.writeText(url)
      .then(() => {
        setCopied(true)
        window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => setCopied(false), 2000)
      })
      .catch(() => undefined)
  }
  return (
    <span className="share-wrap">
      <button type="button" className="btn-share" onClick={copy}>
        <ShareIcon size={18} />
        {m.share.label}
        <span className="visually-hidden">
          {m.punct.colon}
          {label}
        </span>
      </button>
      <span className="share-done" aria-live="polite">
        {copied ? m.share.copied : ''}
      </span>
    </span>
  )
}
