import type { CouncilKey } from '../data/types'
import { useI18n } from '../i18n'
import { type CouncilSlug, reportPath, sectionPath, workshopPath } from '../lib/route'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { Link } from './Link'

// Rats-Umschalter am Seitentitel, ein Bauteil für alle Seiten (Sar, 20.12.2026: Rats-Umschalter
// überall gleich). Er steht im roten Kopf in eigener Zeile unter dem Titel (PageHero, titleAside; Werkstatt im weissen Kopf daneben), abgesetzt von der
// Filterleiste, und sieht überall gleich aus. Zwei Arten:
// - Seiten eines Rats (Bilanz, Werkstatt, Abstimmungen; Session oder Legislatur): Navigation mit
//   Links «Nationalrat | Ständerat», der aktuelle Rat mit aria-current. Wechseln führt zur gleichen
//   Session oder Legislatur des anderen Rats, ohne sie zu seiner neusten. Die Adresse wandert nur über
//   carriedSearch (lib/route.ts, beim Navigieren). Bis die Indexe da sind, ist der andere Rat nicht wählbar.
// - Seiten beider Räte (Geschäfte der Session und der Legislatur): Auswahl «Beide Räte | Nationalrat |
//   Ständerat» für ?rat=, Knöpfe mit aria-pressed. Der Rat ist dort kein Filter: «Filter zurücksetzen»
//   lässt ihn stehen.
type NavProps = {
  council: CouncilSlug
  scope: string // Session (5216) oder Legislatur (leg52)
  page?: 'report' | 'workshop' | 'votes'
}
type PickProps = {
  value: CouncilKey | null // null: beide Räte
  councils: CouncilKey[] // Räte mit Daten in diesem Zeitraum
  onChange: (c: CouncilKey | null) => void
}

export function CouncilSwitch(props: NavProps | PickProps) {
  return 'onChange' in props ? <CouncilPick {...props} /> : <CouncilNav {...props} />
}

const KEY = { nr: 'NR', sr: 'SR' } as const

function CouncilNav({ council, scope, page = 'report' }: NavProps) {
  const { lang, m } = useI18n()
  const indexes = { nr: useCouncilIndex('nr'), sr: useCouncilIndex('sr') }
  const isLeg = /^leg\d{2}$/.test(scope)
  const pathFor = (c: CouncilSlug, sc: string) =>
    page === 'workshop' ? workshopPath(lang, c, sc) : page === 'votes' ? sectionPath(lang, 'votes', c, sc) : reportPath(lang, c, sc)
  const hrefFor = (c: CouncilSlug): string | null => {
    if (c === council) return pathFor(c, scope)
    const index = indexes[c]
    if (!index) return null
    if (isLeg) {
      // Bilanz und Werkstatt brauchen die Auswertung der Legislatur, die Abstimmungen nur Sessionen darin
      const legs = index.legislatures.filter((l) => (page === 'votes' ? l.sessions.length > 0 : !!l.id))
      const leg = legs.find((l) => `leg${l.number}` === scope) ?? [...legs].sort((a, b) => a.number - b.number).at(-1)
      return leg ? pathFor(c, `leg${leg.number}`) : null
    }
    const sessions = index.legislatures.flatMap((l) => l.sessions)
    if (sessions.some((s) => s.id === `${c}-${scope}`)) return pathFor(c, scope)
    const latest = [...sessions].sort((a, b) => a.start.localeCompare(b.start)).at(-1)
    return latest ? pathFor(c, latest.id.split('-')[1]) : null
  }
  return (
    <div className="segmented council-switch" role="group" aria-label={m.scope.council}>
      {(['nr', 'sr'] as CouncilSlug[]).map((c) => {
        const href = hrefFor(c)
        const label = m.council[KEY[c]]
        return href ? (
          <Link key={c} href={href} aria-current={c === council ? 'page' : undefined}>
            {label}
          </Link>
        ) : (
          <button key={c} type="button" disabled>
            {label}
          </button>
        )
      })}
    </div>
  )
}

function CouncilPick({ value, councils, onChange }: PickProps) {
  const { m } = useI18n()
  const items: (CouncilKey | null)[] = [null, ...councils]
  return (
    <div className="segmented council-switch" role="group" aria-label={m.scope.council}>
      {items.map((c) => (
        <button key={c ?? 'both'} type="button" aria-pressed={value === c} onClick={() => onChange(c)}>
          {c ? m.council[KEY[c]] : m.rd.list.both}
        </button>
      ))}
    </div>
  )
}
