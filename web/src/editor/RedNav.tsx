import type { ReactNode } from 'react'
import { ThemeToggle } from '../layout/ThemeToggle'
import type { Session } from './api'
import { ViewSwitch } from './ViewSwitch'
import type { View } from './view'

// Eine Navigation für die Redaktion (17.12.2026): links die Bereiche, rechts die Werkzeuge
// des Bereichs, dann Konto und Hell/Dunkel wie auf der Website. Ohne Logo. In KI-Texte und Status
// als Glas-Pille im roten Kopf; in den Seitentexten dieselbe Folge oben in der Seitenleiste
// (panel), weil dort die Website selbst zu sehen ist.

export function Account({ session, className }: { session: Session | null; className: string }) {
  // Konto: Stand der Veröffentlichungen, Notfallcodes, Token, Abmelden (deploy/redaktion/index.php)
  if (session?.mode === 'server')
    return (
      <a className={className} href={`${import.meta.env.BASE_URL}konto`}>
        Konto
      </a>
    )
  return session?.user ? <span className={`${className} is-local`}>{session.user}</span> : null
}

export function RedNav({ view, onSwitch, session, children }: { view: View; onSwitch: (v: View) => void; session: Session | null; children?: ReactNode }) {
  return (
    <div className="rn-pill">
      <ViewSwitch view={view} onSwitch={onSwitch} />
      <div className="rn-tools">
        <div className="rn-acts">
          {children}
          <Account session={session} className="rn-btn" />
        </div>
        <ThemeToggle />
      </div>
    </div>
  )
}

// Seitentexte: dieselbe Folge in der Seitenleiste
export function PanelNav({ onSwitch, session }: { onSwitch: (v: View) => void; session: Session | null }) {
  return (
    <div className="ed-head">
      <ViewSwitch view="seiten" onSwitch={onSwitch} panel />
      <div className="rn-tools">
        <Account session={session} className="ed-user" />
        <ThemeToggle />
      </div>
    </div>
  )
}
