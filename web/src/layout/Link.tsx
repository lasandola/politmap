import type { AnchorHTMLAttributes, MouseEvent } from 'react'
import { navigate } from '../lib/route'

type Props = AnchorHTMLAttributes<HTMLAnchorElement> & {
  href: string
  // Element, das beim Seitenwechsel als geteiltes Element mitwandert (B7, z. B. das Kästchen einer
  // Abstimmung): aus dem angetippten Link, beim Antippen gelesen
  share?: (a: HTMLAnchorElement) => Element | null
}

// Interner Link: lädt die Seite nicht neu, Adresse bleibt teilbar
export function Link({ href, onClick, share, ...rest }: Props) {
  const handle = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e)
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    navigate(href, { from: share?.(e.currentTarget) ?? null })
  }
  return <a href={href} onClick={handle} {...rest} />
}
