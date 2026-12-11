import type { VoteSummary } from '../data/types'
import { cellKind } from '../lib/votes'

// Kästchen einer Abstimmung, gleich in den Geschäftskarten und im Ablauf (Klassen aus cellKind).
// Schlussabstimmungen tragen einen Punkt (7.12.2026): letzte Abstimmung des Rats über einen Entwurf.
// Ein Geschäft kann mehrere Entwürfe haben, und danach kann ein Referendum folgen (Supervision CI1).

export function VoteCell({ vote, dim = false, size = 'flow' }: { vote: VoteSummary; dim?: boolean; size?: 'small' | 'flow' }) {
  return <span className={`vc vc-${size} ${cellKind(vote)}${vote.voteType === 'final' ? ' final' : ''}${dim ? ' dim' : ''}`} />
}

// Legende der Kästchen, einmal pro Block
export function CellLegend({ labels }: { labels: { cross: string; one: string; undetermined?: string; filtered: string; final?: string; label: string } }) {
  const items = (['cross', 'one', 'undetermined', 'filtered', 'final'] as const).filter((k) => labels[k])
  return (
    <ul className="cell-legend" aria-label={labels.label}>
      {items.map((k) => (
        <li key={k}>
          <span className={`vc vc-small ${k === 'final' ? 'blank final' : k}`} aria-hidden="true" />
          {labels[k]}
        </li>
      ))}
    </ul>
  )
}
