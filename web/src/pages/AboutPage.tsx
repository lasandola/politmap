import { useEffect } from 'react'
import { useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { Arrow } from '../layout/RdParts'
import { Link } from '../layout/Link'
import { navigate, sectionPath } from '../lib/route'
import { DocPage, FootSection } from './doc/DocLayout'
import { Rich } from './doc/Rich'
import { splitLead } from './doc/split'

// Über uns (Tafel DSUeberUns, 16.12.2026): was Politmap ist und nicht ist, Grundsätze als Karten,
// Ursprung (#origin, Diplomarbeit und Zeitachse, Texte mit Jahreszahlen aus i18n/pages), Pilotbetrieb (#pilot), Name, Sprachen, wer dahinter steht (#who). Alle übrigen Texte aus content/seiten/about.json,
// vollständig. Der Datenschutz hat eine eigene Seite (/{lang}/privacy/); alte Links auf #privacy führen dorthin,
// der Abschnitt #privacy bleibt als Verweis stehen.
// Diplomarbeit, auf die Politmap zurückgeht (eigene Website der Autorin, Link öffnet in neuem Tab)
const THESIS = 'https://diplom.sariohaladjian.ch/'

export function AboutPage() {
  const t = usePages().about
  const ab = usePages().aboutBoard
  const { lang, m } = useI18n()
  const privacy = sectionPath(lang, 'privacy')
  useEffect(() => {
    if (decodeURIComponent(location.hash.slice(1)) === 'privacy') navigate(privacy, true)
  }, [privacy])
  const principles = t.principles.items.map(splitLead)
  return (
    <DocPage
      crumb={m.nav.about}
      kicker={t.kicker}
      title={t.title}
      intro={t.intro}
      toc={[]}
      className="about"
      top={
        <>
          <FootSection id="what" title={t.what.title}>
            <div className="foot-grid about-what">
              <div className="foot-text">
                {t.what.text.map((x, i) => (
                  <p key={i} className={i === 0 ? 'foot-lead' : undefined}>
                    <Rich text={x} />
                  </p>
                ))}
              </div>
              <div className="card foot-card">
                <span className="eyebrow">{ab.notTitle}</span>
                <ul className="not-chips" aria-label={ab.notLabel}>
                  {ab.not.map((x) => (
                    <li key={x}>
                      <s>{x}</s>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </FootSection>
          <FootSection id="origin" title={ab.originTitle} tone="grey">
            <div className="card origin-card">
              <div className="origin-text">
                <span className="eyebrow">{ab.originEyebrow}</span>
                <h3 className="origin-h">{ab.originHeading}</h3>
                <p>{ab.originText}</p>
                <a className="origin-link" href={THESIS} target="_blank" rel="noopener noreferrer">
                  {ab.originLink}
                  <span className="visually-hidden"> {ab.newTab}</span> <Arrow />
                </a>
              </div>
              <ol className="origin-steps" aria-label={ab.stepsLabel}>
                {ab.steps.map((x) => (
                  <li key={x.when} className={x.done ? 'is-done' : 'is-next'}>
                    <strong className="origin-when">{x.when}</strong>
                    <span className="origin-mark" aria-hidden="true" />
                    <span className="origin-body">
                      <strong>
                        {x.title}
                        <span className="visually-hidden"> ({x.done ? ab.done : ab.upcoming})</span>
                      </strong>
                      <span className="note">{x.text}</span>
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          </FootSection>
          <FootSection id="principles" title={t.principles.title}>
            <ol className="foot-grid four plain">
              {principles.map((x, i) => (
                <li key={i} className="card foot-card num-card">
                  <span className="num-big" aria-hidden="true">
                    {i + 1}
                  </span>
                  {x.title && <strong className="foot-h4">{x.title}</strong>}
                  <span className="note">
                    <Rich text={x.text} />
                  </span>
                </li>
              ))}
            </ol>
          </FootSection>
          <FootSection id="pilot" title={t.pilot.title}>
            <p className="card foot-alert">
              <span className="badge status is-open">{ab.pilotChip}</span>
              <span>
                <Rich text={t.pilot.text} />
              </span>
            </p>
          </FootSection>
          <FootSection id="who" title={ab.groupTitle} tone="grey">
            <div className="foot-grid three">
              <div className="card foot-card" id="name">
                <strong className="foot-h4">{t.name.title}</strong>
                <span className="note">
                  <Rich text={t.name.text} />
                </span>
              </div>
              <div className="card foot-card" id="languages">
                <strong className="foot-h4">{t.languages.title}</strong>
                <span className="lang-chips" aria-hidden="true">
                  <span className="is-on">DE</span>
                  <span>FR</span>
                  <span>IT</span>
                </span>
                <span className="note">
                  <Rich text={t.languages.text} />
                </span>
              </div>
              <div className="card foot-card">
                <strong className="foot-h4">{t.who.title}</strong>
                <span className="note">
                  <Rich text={t.who.text} />
                </span>
              </div>
            </div>
          </FootSection>
          <FootSection id="privacy" title={t.privacy.title}>
            <p className="card foot-alert">
              <span>{ab.privacyText}</span>
              <Link href={privacy}>{ab.privacyLink}</Link>
            </p>
          </FootSection>
        </>
      }
    />
  )
}
