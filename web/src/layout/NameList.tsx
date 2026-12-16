import type { Group, GroupCode, Lang } from '../data/types'
import { listParts, pick, useI18n } from '../i18n'
import { type CouncilSlug, groupPath } from '../lib/route'
import { Link } from './Link'

// Aufzählung von Fraktionskürzeln: jedes Kürzel ohne Umbruch («Mitte-EVP» bleibt ganz),
// der Text bleibt beim Kopieren unverändert. Mit hrefs wird jedes Kürzel zum Link (null: Text).
export function NameList({ items, hrefs }: { items: string[]; hrefs?: (string | null)[] }) {
  const { m } = useI18n()
  const parts = listParts(items, m)
  // Stelle jedes Elements in items (die Teile enthalten auch Kommas und «und»)
  const nth = parts.map((_, i) => parts.slice(0, i).filter((q) => q.type === 'element').length)
  return (
    <>
      {parts.map((p, i) => {
        if (p.type !== 'element') return p.value
        const href = hrefs?.[nth[i]]
        return href ? (
          <Link key={i} className="nowrap group-link" href={href}>
            {p.value}
          </Link>
        ) : (
          <span key={i} className="nowrap">
            {p.value}
          </span>
        )
      })}
    </>
  )
}

// Fraktionen einer Legende mit Link auf ihre Fraktionsseite im selben Rat und Zeitraum. Nur Fraktionen
// der Auswertung (groups) haben eine Seite; andere Codes bleiben Text.
export function GroupNames({ codes, groups, council, scope, lang }: { codes: readonly GroupCode[]; groups: readonly Pick<Group, 'code' | 'abbr'>[]; council: CouncilSlug; scope: string; lang: Lang }) {
  const found = codes.map((c) => groups.find((g) => g.code === c))
  return <NameList items={codes.map((c, i) => pick(found[i]?.abbr, lang) || c)} hrefs={found.map((g) => (g ? groupPath(lang, council, scope, g.code) : null))} />
}
