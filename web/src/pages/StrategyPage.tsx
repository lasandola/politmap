import { useI18n } from '../i18n'
import { usePages } from '../i18n/pages'
import { DocPage, DocSection, RichList, RichP } from './doc/DocLayout'

const SECTIONS = ['offer', 'tools', 'separate', 'contact'] as const

// Angebot (7.12.2026, vorher «Strategie», Name per Karte): Dashboards und Auswertungen nach
// Mass für alle Auftraggebenden, im Hintergrund strategische Werkzeuge aus den Daten. Absender ist
// Politmap («wir», 7.12.2026). Getrennt von den Zahlen (#separate): kein Einfluss
// auf Regeln, Daten und Darstellung, Auftraggebende offengelegt (mindestens die Art),
// offen für alle, ethische Leitlinien, keine Gruppen, die Gewalt befürworten oder
// die demokratische Ordnung bekämpfen (7.12.2026).
// Die Website selbst zeigt nur Fraktionen (Über uns, Grundsätze). Adresse bleibt /{lang}/strategy/.
// Route, Kopf, Fuss und Verweis auf der Startseite gehören zur Oberfläche (UX).
export function StrategyPage() {
  const t = usePages().strategy
  const { m } = useI18n()
  const titleOf: Record<(typeof SECTIONS)[number], string> = {
    offer: t.offer.title,
    tools: t.tools.title,
    separate: t.separate.title,
    contact: t.contact.title,
  }
  return (
    <DocPage crumb={m.nav.strategy} kicker={t.kicker} title={t.title} intro={t.intro} toc={SECTIONS.map((id) => ({ id, title: titleOf[id] }))} className="strategy">
      <DocSection id="offer" title={t.offer.title}>
        <RichList items={t.offer.items} />
      </DocSection>
      <DocSection id="tools" title={t.tools.title}>
        {t.tools.text.map((x, i) => (
          <RichP key={i} text={x} className="doc-lead" />
        ))}
      </DocSection>
      <DocSection id="separate" title={t.separate.title}>
        <RichList items={t.separate.items} />
      </DocSection>
      <DocSection id="contact" title={t.contact.title} lead={t.contact.text} />
    </DocPage>
  )
}
