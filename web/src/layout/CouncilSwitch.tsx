import { useI18n } from '../i18n'
import { type CouncilSlug, reportPath, workshopPath } from '../lib/route'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { Link } from './Link'

interface Props {
  council: CouncilSlug
  scope: string // Session (5216) oder Legislatur (leg52)
  page?: 'report' | 'workshop'
}

// Rat-Schalter am Seitentitel (11.12.2026, Tafel IARat): Der Rat steht beim Titel, nicht mehr im
// Auswahlband. Wechseln führt zur gleichen Session oder Legislatur des anderen Rats, ohne sie zur
// neusten Session dieses Rats. Bis die Indexe da sind, ist der andere Rat nicht wählbar.
export function CouncilSwitch({ council, scope, page = 'report' }: Props) {
  const { lang, m } = useI18n()
  const indexes = { nr: useCouncilIndex('nr'), sr: useCouncilIndex('sr') }
  const isLeg = /^leg\d{2}$/.test(scope)
  const pathFor = (c: CouncilSlug, sc: string) => (page === 'workshop' && !isLeg ? workshopPath(lang, c, sc) : reportPath(lang, c, sc))
  const hrefFor = (c: CouncilSlug): string | null => {
    if (c === council) return pathFor(c, scope)
    const index = indexes[c]
    if (!index) return null
    if (isLeg) return index.legislatures.some((l) => `leg${l.number}` === scope && l.id) ? pathFor(c, scope) : null
    const sessions = index.legislatures.flatMap((l) => l.sessions)
    if (sessions.some((s) => s.id === `${c}-${scope}`)) return pathFor(c, scope)
    const latest = [...sessions].sort((a, b) => a.start.localeCompare(b.start)).at(-1)
    return latest ? pathFor(c, latest.id.split('-')[1]) : null
  }
  return (
    <div className="segmented council-switch" role="group" aria-label={m.scope.council}>
      {(['nr', 'sr'] as CouncilSlug[]).map((c) => {
        const href = hrefFor(c)
        const label = m.council[c === 'nr' ? 'NR' : 'SR']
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
