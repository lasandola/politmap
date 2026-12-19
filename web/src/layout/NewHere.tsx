import { type MouseEvent, useState } from 'react'
import { useI18n } from '../i18n'
import { INTRO_HASH, introWanted, markIntroSeen } from '../lib/introSeen'
import { pushEntry } from '../lib/keep'
import { NAV_EVENT } from '../lib/route'

// Hinweis «Neu hier? Einführung ansehen» auf den Unterseiten (nicht auf der Startseite), ohne Lila
// (kein Häppchen): im roten Kopf als Pille rechts neben der Brotkrume (inHero, Tafeln DS*), sonst als
// ruhige Zeile unter dem Kopf. Der Link öffnet die
// Einführung auf der Startseite (Anker #intro); deren Schliessen führt hierher zurück. Nur solange die
// Einführung nicht gezeigt und der Hinweis nicht geschlossen wurde (lib/introSeen.ts, im Browser).
// inline: in einer Seite, die selbst schon in .wrap steht (Begleitseiten, Werkstatt)
export function NewHere({ inline = false, inHero = false }: { inline?: boolean; inHero?: boolean }) {
  const { lang, m } = useI18n()
  const [show, setShow] = useState(introWanted)
  if (!show) return null
  const href = `${import.meta.env.BASE_URL}${lang}/${INTRO_HASH}`
  const open = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    pushEntry({ introFrom: location.pathname + location.search }, href)
    window.dispatchEvent(new Event(NAV_EVENT))
    window.scrollTo(0, 0)
  }
  const close = () => {
    markIntroSeen('hint-closed')
    setShow(false)
  }
  return (
    <aside className={`new-here${inline ? ' is-inline' : ''}${inHero ? ' is-hero' : ''}`} aria-label={m.rd.newHere.label}>
      <div className={inline || inHero ? 'new-here-in' : 'wrap new-here-in'}>
        <p className="new-here-text">
          <span>{m.rd.newHere.q}</span>{' '}
          <a href={href} onClick={open}>
            {m.rd.newHere.link}
          </a>
        </p>
        <button type="button" className="new-here-close" aria-label={m.rd.newHere.close} title={m.rd.newHere.close} onClick={close}>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    </aside>
  )
}
