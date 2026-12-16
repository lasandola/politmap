import { useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { DocPage, FootSection } from './doc/DocLayout'
import { Rich } from './doc/Rich'
import { mailtoOf, splitLead } from './doc/split'

// Angebot (7.12.2026, vorher «Strategie», Name per Karte; Tafel DSAngebot, 16.12.2026): Dashboards und
// Auswertungen nach Mass für alle Auftraggebenden, im Hintergrund strategische Werkzeuge aus den Daten.
// Absender ist Politmap («wir», 7.12.2026). Getrennt von den Zahlen (#separate): kein Einfluss
// auf Regeln, Daten und Darstellung, Auftraggebende offengelegt (mindestens die Art),
// offen für alle, ethische Leitlinien, keine Gruppen, die Gewalt befürworten oder
// die demokratische Ordnung bekämpfen (7.12.2026). Alle Texte aus content/seiten/strategy.json, vollständig.
// Die Website selbst zeigt nur Fraktionen (Über uns, Grundsätze). Adresse bleibt /{lang}/strategy/.
export function StrategyPage() {
  const t = usePages().strategy
  const sb = usePages().strategyBoard
  const { m } = useI18n()
  const offers = t.offer.items.map(splitLead)
  const rules = t.separate.items.map(splitLead)
  const mail = mailtoOf(t.contact.text)
  return (
    <DocPage
      crumb={m.nav.strategy}
      kicker={t.kicker}
      title={t.title}
      intro={t.intro}
      toc={[]}
      className="strategy"
      top={
        <>
          <FootSection id="offer" title={t.offer.title}>
            <ol className="foot-grid three plain">
              {offers.map((x, i) => (
                <li key={i} className="card foot-card">
                  <span className="sq-n" aria-hidden="true">
                    {i + 1}
                  </span>
                  {x.title && <strong className="foot-h3">{x.title}</strong>}
                  <span className="note foot-text-l">
                    <Rich text={x.text} />
                  </span>
                </li>
              ))}
            </ol>
          </FootSection>
          <FootSection id="separate" title={t.separate.title} tone="grey">
            <ul className="card check-list">
              {rules.map((x, i) => (
                <li key={i}>
                  <span className="check-dot" aria-hidden="true">
                    <svg viewBox="0 0 16 16" width="14" height="14" focusable="false">
                      <path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </span>
                  <span className="check-body">
                    {x.title && <strong>{x.title}</strong>}
                    <span className="note">
                      <Rich text={x.text} />
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </FootSection>
          <FootSection id="tools" title={t.tools.title}>
            <div className="card foot-alert is-open">
              <span className="badge status is-open">{sb.toolsChip}</span>
              <span className="foot-text">
                {t.tools.text.map((x, i) => (
                  <span key={i}>
                    <Rich text={x} />{' '}
                  </span>
                ))}
              </span>
            </div>
          </FootSection>
          <FootSection id="contact" title={t.contact.title}>
            <div className="dark-band">
              <div>
                <strong className="foot-h2">{sb.contactTitle}</strong>
                <p>
                  <Rich text={t.contact.text} />
                </p>
              </div>
              {mail && (
                <a className="btn btn-on-dark" href={mail}>
                  {sb.contactButton}
                  <span aria-hidden="true"> →</span>
                </a>
              )}
            </div>
          </FootSection>
        </>
      }
    />
  )
}
