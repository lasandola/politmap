import type { ReactNode } from 'react'
import { Breadcrumbs, type Crumb } from '../layout/Breadcrumbs'

interface Props {
  id: string // id des Titels
  crumbs: Crumb[]
  tags?: ReactNode // Kapseln über dem Titel (Zeitraum, Datenstand)
  title: ReactNode
  titleAside?: ReactNode // z. B. Rat-Schalter neben dem Titel
  lead?: ReactNode
  aside?: ReactNode // weisse Karte rechts (Aussage), am Handy darunter
  className?: string
}

// Roter Kopf der Seiten Rat, Legislatur und Fraktion (Tafeln DSRat, DSLegislatur, DSFraktion):
// Brotkrume, Kapseln, Titel, Unterzeile; rechts die Aussage als weisse Karte. Daten nur auf Weiss:
// Fraktionsfarben stehen nur in der Karte, nie auf dem Rot.
export function PageHero({ id, crumbs, tags, title, titleAside, lead, aside, className }: Props) {
  return (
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
        </div>
        {aside && <div className="rd-hero-aside">{aside}</div>}
      </div>
    </section>
  )
}
