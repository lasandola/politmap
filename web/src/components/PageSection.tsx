import type { ReactNode } from 'react'
import { ShareButton } from '../layout/ShareButton'

interface Props {
  id: string
  title: string
  sub?: ReactNode
  share?: boolean
  tone?: 'white' | 'grey'
  head?: ReactNode // Zusatz rechts im Kopf, z. B. «So lesen»
  className?: string
  children: ReactNode
}

// Abschnitt der Seiten Rat, Legislatur und Fraktion: Titel, Unterzeile, «Teilen» rechts, Inhalt.
// Grau nur als Fläche hinter weissen Karten, die Daten selbst stehen immer auf Weiss.
export function PageSection({ id, title, sub, share = true, tone = 'white', head, className, children }: Props) {
  return (
    <section id={id} className={`rd-sec${tone === 'grey' ? ' rd-grey' : ''}${className ? ` ${className}` : ''}`} aria-labelledby={`${id}-h`}>
      <div className="wrap rd-sec-in">
        <div className="rd-sec-head">
          <div className="rd-sec-text">
            <h2 id={`${id}-h`}>{title}</h2>
            {sub && <p className="rd-sub">{sub}</p>}
          </div>
          {(share || head) && (
            <div className="rd-sec-tools">
              {head}
              {share && <ShareButton anchor={id} title={title} />}
            </div>
          )}
        </div>
        {children}
      </div>
    </section>
  )
}
