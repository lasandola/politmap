import type { SourceInfo } from '../data/types'
import { formatFetched, useI18n } from '../i18n'
import { sectionPath } from '../lib/route'
import { BrandMark, BrandName } from './BrandMark'
import { Link } from './Link'

// Pflichtangaben gemäss Bedingungen der Parlamentsdienste: Quelle, Downloaddatum («abgerufen», nur hier,
// auf der Seite Daten und in Downloads; im Kopf steht der Stand),
// keine amtliche Publikation. Aufbau wie die Tafeln DS*: links Logo, Pilot und Quelle, rechts die Links. Dazu Methode, Daten, Strategie, Über uns und Datenschutz.
// Seiten beider Räte (Session, Geschäft) haben nicht alle Angaben eines Berichts: Regeln und
// Rohdaten-Stand stehen dann nur, wenn vorhanden.
type FooterSource = Pick<SourceInfo, 'name' | 'downloadedAt'> & Partial<Pick<SourceInfo, 'rulesVersion' | 'snapshot'>>

export function Footer({ source }: { source?: FooterSource }) {
  const { lang, m } = useI18n()
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="footer-main">
          <span className="brand footer-brand">
            <BrandMark className="brand-mark" />
            <BrandName name={m.brand} />
          </span>
          <p className="footer-pilot">
            <Link href={`${sectionPath(lang, 'about')}#pilot`}>{m.footer.pilot}</Link>
          </p>
          {source && (
            <p className="footer-source">
              {source.rulesVersion
                ? m.footer.source(source.name, formatFetched(source.downloadedAt), source.rulesVersion)
                : m.footer.sourceShort(source.name, formatFetched(source.downloadedAt))}
              {source.snapshot && ` ${m.footer.snapshot(source.snapshot)}`}
            </p>
          )}
        </div>
        <nav className="footer-nav" aria-label={m.footer.nav}>
          <Link href={sectionPath(lang, 'method')}>{m.nav.method}</Link>
          <Link href={sectionPath(lang, 'data')}>{m.nav.data}</Link>
          <Link href={sectionPath(lang, 'strategy')}>{m.nav.strategy}</Link>
          <Link href={sectionPath(lang, 'about')}>{m.nav.about}</Link>
          <Link href={`${sectionPath(lang, 'about')}#privacy`}>{m.footer.privacy}</Link>
        </nav>
      </div>
    </footer>
  )
}
