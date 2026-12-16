import { useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { sectionPath } from '../lib/route'
import { DocPage, FootSection } from './doc/DocLayout'
import { Rich } from './doc/Rich'
import { splitLead } from './doc/split'

// Datenschutz als eigene Seite (Tafel DSDatenschutz, 16.12.2026; vorher Abschnitt #privacy auf Über uns).
// Im roten Kopf die fünf Merkmale, darunter jede Angabe aus content/seiten/about.json (privacy.items)
// als Zeile, vollständig. Wer im Browser etwas Neues speichert, ergänzt dort «Im Browser».
export function PrivacyPage() {
  const pages = usePages()
  const t = pages.about.privacy
  const pv = pages.privacy
  const { lang, m } = useI18n()
  const rows = t.items.map(splitLead)
  return (
    <DocPage
      crumbs={[{ label: m.nav.about, href: sectionPath(lang, 'about') }, { label: m.nav.privacy }]}
      kicker={t.title}
      title={pv.title}
      intro={t.lead}
      toc={[]}
      className="privacy"
      hero={
        <ul className="glass-facts">
          {pv.facts.map((f) => (
            <li key={f}>
              <span className="gf-check" aria-hidden="true">
                <svg viewBox="0 0 16 16" width="16" height="16" focusable="false">
                  <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <strong>{f}</strong>
            </li>
          ))}
        </ul>
      }
      top={
        <FootSection id="details" title={pv.detailsTitle}>
          <dl className="card priv-rows">
            {rows.map((r, i) => (
              <div key={i}>
                <dt>{r.title}</dt>
                <dd>
                  <Rich text={r.text} />
                </dd>
              </div>
            ))}
          </dl>
        </FootSection>
      }
    />
  )
}
