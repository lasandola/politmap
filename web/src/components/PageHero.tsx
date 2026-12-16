import type { ReactNode } from 'react'
import { Breadcrumbs, type Crumb } from '../layout/Breadcrumbs'
import { NewHere } from '../layout/NewHere'

interface Props {
  id: string // id des Titels
  crumbs: Crumb[]
  tags?: ReactNode // Kapseln über dem Titel (Zeitraum, Datenstand mit StandCapsule)
  title: ReactNode
  titleAside?: ReactNode // z. B. Rat-Schalter neben dem Titel
  lead?: ReactNode // Unterzeile
  children?: ReactNode // weiterer Inhalt unter der Unterzeile (Themen, Sätze)
  aside?: ReactNode // weisse Karte rechts (Aussage), am Handy darunter
  className?: string
}

// Roter Kopf der Unterseiten (docs/ui.md, Abschnitt Look): oben die Brotkrume, darunter Kapseln,
// Titel und Unterzeile; rechts die Aussage als weisse Karte. Daten nur auf Weiss: Fraktionsfarben
// stehen nur in der Karte, nie auf dem Rot. Direkt darunter, ausserhalb des Kopfs, der Hinweis
// «Neu hier?» (layout/NewHere.tsx).
export function PageHero({ id, crumbs, tags, title, titleAside, lead, children, aside, className }: Props) {
  return (
    <>
    <section className={`rd-hero on-brand${aside ? ' with-aside' : ''}${className ? ` ${className}` : ''}`} aria-labelledby={id}>
      <div className="wrap rd-hero-in">
        <div className="rd-hero-main">
          <Breadcrumbs items={crumbs} />
          {tags && <div className="rd-hero-tags">{tags}</div>}
          <div className="rd-hero-title">
            <h1 id={id}>{title}</h1>
            {titleAside}
          </div>
          {lead}
          {children}
        </div>
        {aside && <div className="rd-hero-aside">{aside}</div>}
      </div>
    </section>
    <NewHere />
    </>
  )
}
