import type { ReactNode } from 'react'
import { EmbedFoot, EmbedTop } from '../layout/Embed'
import type { ShareContext } from '../layout/embedSlot'
import { ShareButton } from '../layout/ShareButton'
import { ShareMenu } from '../layout/ShareMenu'

interface Props {
  id: string
  title: string
  sub?: ReactNode
  share?: boolean
  // Teilen-Menü mit Satz und Einbetten (M2.2) statt des einfachen Knopfs
  menu?: { ctx: ShareContext; sentence: string | null }
  tone?: 'white' | 'grey'
  head?: ReactNode // Zusatz rechts im Kopf, z. B. «So lesen»
  className?: string
  children: ReactNode
}

// Abschnitt der Unterseiten: Titel, Unterzeile, «Teilen» rechts, Inhalt (docs/ui.md).
// Grau nur als Fläche hinter weissen Karten, die Daten selbst stehen immer auf Weiss.
// In einer Einbettung (layout/Embed.tsx) darüber die Zeile mit dem Kontext, darunter der Fuss.
export function PageSection({ id, title, sub, share = true, menu, tone = 'white', head, className, children }: Props) {
  return (
    <section id={id} className={`rd-sec${tone === 'grey' ? ' rd-grey' : ''}${className ? ` ${className}` : ''}`} aria-labelledby={`${id}-h`}>
      <div className="wrap rd-sec-in">
        <div className="rd-sec-head">
          <div className="rd-sec-text">
            <EmbedTop />
            <h2 id={`${id}-h`}>{title}</h2>
            {sub && <p className="rd-sub">{sub}</p>}
          </div>
          {(share || head) && (
            <div className="rd-sec-tools">
              {head}
              {share && (menu ? <ShareMenu anchor={id} title={title} ctx={menu.ctx} sentence={menu.sentence} /> : <ShareButton anchor={id} title={title} />)}
            </div>
          )}
        </div>
        {children}
        <EmbedFoot />
      </div>
    </section>
  )
}
