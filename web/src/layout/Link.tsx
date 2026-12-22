import { type AnchorHTMLAttributes, type MouseEvent, useContext } from 'react'
import { navigate } from '../lib/route'
import { useI18n } from '../i18n'
import { EmbedContext } from './embedSlot'

type Props = AnchorHTMLAttributes<HTMLAnchorElement> & {
  href: string
  // Element, das beim Seitenwechsel als geteiltes Element mitwandert (z. B. das Kästchen einer
  // Abstimmung): aus dem angetippten Link, beim Antippen gelesen
  share?: (a: HTMLAnchorElement) => Element | null
  // Beim Seitenwechsel sofort gedrückt zeigen (data-pending), bis die neue Seite steht: Navigation
  press?: boolean
}

// Interner Link: lädt die Seite nicht neu, Adresse bleibt teilbar. In einer Einbettung (?embed=<Anker>,
// layout/Embed.tsx) öffnet jeder Link die volle Seite in einem neuen Fenster, für Vorleser mit «(neues Fenster)».
export function Link({ href, onClick, share, press, children, ...rest }: Props) {
  const { m } = useI18n()
  const embedded = useContext(EmbedContext) !== null
  if (embedded)
    return (
      <a href={href} target="_blank" rel="noopener" onClick={onClick} {...rest}>
        {children}
        <span className="visually-hidden"> {m.shareMenu.newWindow}</span>
      </a>
    )
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e)
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    navigate(href, { from: share?.(e.currentTarget) ?? null, press: press ? e.currentTarget : null })
  }
  return (
    <a href={href} onClick={handle} {...rest}>
      {children}
    </a>
  )
}
