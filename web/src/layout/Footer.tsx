import type { SourceInfo } from '../data/types'
import { formatDateTime, useI18n } from '../i18n'
import { sectionPath } from '../lib/route'
import { Link } from './Link'

// Pflichtangaben gemäss Bedingungen der Parlamentsdienste: Quelle, Downloaddatum,
// keine amtliche Publikation. Dazu Methode, Daten, Strategie, Über uns und Datenschutz.
export function Footer({ source }: { source?: SourceInfo }) {
  const { lang, m } = useI18n()
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="footer-top">
          <span className="footer-brand">{m.brand}</span>
          <nav className="footer-nav" aria-label={m.footer.nav}>
            <Link href={sectionPath(lang, 'method')}>{m.nav.method}</Link>
            <Link href={sectionPath(lang, 'data')}>{m.nav.data}</Link>
            <Link href={sectionPath(lang, 'strategy')}>{m.nav.strategy}</Link>
            <Link href={sectionPath(lang, 'about')}>{m.nav.about}</Link>
            <Link href={`${sectionPath(lang, 'about')}#privacy`}>{m.footer.privacy}</Link>
          </nav>
        </div>
        <p className="footer-pilot">
          <Link href={`${sectionPath(lang, 'about')}#pilot`}>{m.footer.pilot}</Link>
        </p>
        {source && (
          <p className="footer-source">
            {m.footer.source(source.name, formatDateTime(source.downloadedAt, m), source.rulesVersion)}{' '}
            {m.footer.snapshot(source.snapshot)}
          </p>
        )}
      </div>
    </footer>
  )
}
