import type { CouncilKey } from '../data/types'
import { useI18n } from '../i18n'
import { type CouncilPage, councilTarget, isLegScope } from '../lib/councilTarget'
import { type CouncilSlug, groupPath, legislaturePagePath, reportPath, sectionPath, sessionPagePath, workshopPath } from '../lib/route'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { Link } from './Link'

// Rats-Umschalter am Seitentitel, ein Bauteil für alle Seiten (Sar, 20.12.2026: Rats-Umschalter
// überall gleich). Er steht im roten Kopf in eigener Zeile unter dem Titel (PageHero, titleAside; Werkstatt im weissen Kopf daneben), abgesetzt von der
// Filterleiste, und sieht überall gleich aus. Zwei Arten:
// - Navigation mit Links, der aktuelle Eintrag mit aria-current. Bilanz (Session und Legislatur, je Rat und
//   beide Räte): «Beide Räte | Nationalrat | Ständerat». Fraktion, Werkstatt und Abstimmungen haben keine
//   Seite beider Räte: «Nationalrat | Ständerat». Ein Wechsel führt zur gleichen Session oder Legislatur;
//   gibt es sie dort nicht (Sondersession, Fraktion nur in einem Rat), ist der Eintrag auf Bilanz und
//   Fraktion inaktiv, Werkstatt und Abstimmungen führen zur neusten des Rats (lib/councilTarget.ts).
//   Die Adresse wandert nur über carriedSearch (lib/route.ts, beim Navigieren). Bis der Index da
//   ist, ist der andere Rat nicht wählbar.
// - Seiten beider Räte (Geschäfte der Session und der Legislatur): Auswahl «Beide Räte | Nationalrat |
//   Ständerat» für ?rat=, Knöpfe mit aria-pressed. Der Rat ist dort kein Filter: «Filter zurücksetzen»
//   lässt ihn stehen.
type NavProps = {
  scope: string // Session (5216) oder Legislatur (leg52)
} & (
  | { page?: 'report'; council: CouncilSlug | null } // null: Seite beider Räte
  | { page: 'workshop' | 'votes'; council: CouncilSlug }
  | { page: 'group'; council: CouncilSlug; group: string } // Fraktionscode klein, z. B. m-e
)
type PickProps = {
  value: CouncilKey | null // null: beide Räte
  councils: CouncilKey[] // Räte mit Daten in diesem Zeitraum
  onChange: (c: CouncilKey | null) => void
}

export function CouncilSwitch(props: NavProps | PickProps) {
  return 'onChange' in props ? <CouncilPick {...props} /> : <CouncilNav {...props} />
}

const KEY = { nr: 'NR', sr: 'SR' } as const

function CouncilNav(props: NavProps) {
  const { council, scope } = props
  const page: CouncilPage = props.page ?? 'report'
  const group = props.page === 'group' ? props.group : ''
  const { lang, m } = useI18n()
  const indexes = { nr: useCouncilIndex('nr'), sr: useCouncilIndex('sr') }
  const isLeg = isLegScope(scope)
  const hrefFor = (c: CouncilSlug): string | null => {
    const target = c === council ? scope : councilTarget(indexes[c], scope, page, group)
    if (!target) return null
    if (page === 'group') return groupPath(lang, c, target, group)
    if (page === 'workshop') return workshopPath(lang, c, target)
    if (page === 'votes') return sectionPath(lang, 'votes', c, target)
    return reportPath(lang, c, target)
  }
  const items: { key: CouncilSlug | null; label: string; href: string | null }[] = (['nr', 'sr'] as const).map((c) => ({ key: c, label: m.council[KEY[c]], href: hrefFor(c) }))
  if (page === 'report') {
    // Wie die Brotkrume immer ein Link: Jede ausgewertete Session und Legislatur hat eine Seite beider Räte
    items.unshift({ key: null, label: m.rd.list.both, href: isLeg ? legislaturePagePath(lang, scope.slice(3)) : sessionPagePath(lang, scope) })
  }
  return (
    <div className="segmented council-switch" role="group" aria-label={m.scope.council}>
      {items.map(({ key, label, href }) =>
        href ? (
          <Link key={key ?? 'both'} href={href} aria-current={key === council ? 'page' : undefined}>
            {label}
          </Link>
        ) : (
          <button key={key ?? 'both'} type="button" disabled>
            {label}
          </button>
        ),
      )}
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
