import { useI18n } from '../i18n'
import { Link } from './Link'

export interface Crumb {
  label: string
  href?: string
}

// Pfad auf allen Unterseiten (7.12.2026, neu geordnet 11.12.2026): Startseite › Session › Rat ›
// Seite, zuletzt die aktuelle Seite ohne Link. Trenner per CSS, damit Screenreader nur die Namen
// vorlesen. Bei einer Legislatur steht sie an der Stelle der Session: Startseite › Legislatur › Rat ›
// Seite. Die übergeordneten Seiten eines Rats liefert councilCrumbs (lib/crumbs.ts).
export function Breadcrumbs({ items }: { items: Crumb[] }) {
  const { lang, m } = useI18n()
  const all: Crumb[] = [{ label: m.crumbs.home, href: `${import.meta.env.BASE_URL}${lang}/` }, ...items]
  return (
    <nav className="breadcrumbs" aria-label={m.crumbs.label}>
      <ol>
        {all.map((c, i) =>
          i < all.length - 1 && c.href ? (
            <li key={i}>
              <Link href={c.href}>{c.label}</Link>
            </li>
          ) : (
            <li key={i} aria-current={i === all.length - 1 ? 'page' : undefined}>
              {c.label}
            </li>
          ),
        )}
      </ol>
    </nav>
  )
}

