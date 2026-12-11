import { useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { DocPage, DocSection, RichList, RichP } from './doc/DocLayout'

const SECTIONS = ['what', 'pilot', 'principles', 'name', 'languages', 'who', 'privacy'] as const

// Über uns: was Politmap ist, nach welchen Grundsätzen es arbeitet, woher der Name kommt.
// Pilotbetrieb (#pilot), Verantwortlich und Kontakt (#who) nach Angaben vom 7.12.2026.
// Datenschutz (#privacy) nach den Angaben des Betriebs: keine Cookies, nichts von Dritten; Besucherzählung mit
// Matomo ohne Cookies auf eigenem Server (analytics.sario.li, Metanet, Schweiz, IP gekürzt, Do Not Track; 7.12.2026).
export function AboutPage() {
  const t = usePages().about
  const { m } = useI18n()
  const titleOf: Record<(typeof SECTIONS)[number], string> = {
    what: t.what.title,
    pilot: t.pilot.title,
    principles: t.principles.title,
    name: t.name.title,
    languages: t.languages.title,
    who: t.who.title,
    privacy: t.privacy.title,
  }
  return (
    <DocPage crumb={m.nav.about} kicker={t.kicker} title={t.title} intro={t.intro} toc={SECTIONS.map((id) => ({ id, title: titleOf[id] }))} className="about">
      <DocSection id="what" title={t.what.title}>
        {t.what.text.map((x, i) => (
          <RichP key={i} text={x} className="doc-lead" />
        ))}
      </DocSection>
      <DocSection id="pilot" title={t.pilot.title} lead={t.pilot.text} />
      <DocSection id="principles" title={t.principles.title}>
        <RichList items={t.principles.items} />
      </DocSection>
      <DocSection id="name" title={t.name.title} lead={t.name.text} />
      <DocSection id="languages" title={t.languages.title} lead={t.languages.text} />
      <DocSection id="who" title={t.who.title} lead={t.who.text} />
      <DocSection id="privacy" title={t.privacy.title} lead={t.privacy.lead}>
        <RichList items={t.privacy.items} />
      </DocSection>
    </DocPage>
  )
}
