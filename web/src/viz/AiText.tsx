import { useState } from 'react'
import type { Business, BusinessTexts, TextLang } from '../data/types'
import { formatDay, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { type AiField, aiSentences, aiTextsOf, joinSentences } from '../lib/aiTexts'
import { sectionPath } from '../lib/route'
import { localizedUrl } from '../lib/votes'

// KI-Texte zu einem Geschäft. Immer als KI-Text gekennzeichnet, mit Prüfstatus, Belegen und
// Link auf den amtlichen Text (docs/texte.md, «Kennzeichnung auf der Website»). Bei fehlender
// Übersetzung Deutsch mit Hinweis.

// Von Menschen geprüft gilt nur für die ausdrücklich genannten Sprachen; eine leere Liste
// heisst in keiner Sprache geprüft (Supervision AH6)
function isReviewed(texts: BusinessTexts, shownLang: TextLang): boolean {
  return texts.review.status === 'reviewed' && texts.review.languages.includes(shownLang)
}

// Kennzeichnung am Text: solange nicht von Menschen geprüft «KI, ungeprüft», auch am Teaser,
// weil gerade dieser Satz übernommen wird (Konzeptprüfung PR 37)
function Chip({ reviewed }: { reviewed: boolean }) {
  const { m } = useI18n()
  const label = reviewed ? m.ai.chipLabelReviewed : m.ai.chipLabel
  return (
    <>
      <span className="ai-chip" aria-hidden="true" title={label}>
        {reviewed ? m.ai.chip : m.ai.chipUnreviewed}
      </span>
      <span className="visually-hidden">{`${label}${m.punct.colon}`}</span>
    </>
  )
}

// Ein Satz zum Geschäft, z. B. in den wichtigen Entscheiden und im Kopf der Abstimmung.
// more: Sprung zur Zusammenfassung weiter unten auf derselben Seite
export function AiTeaser({ business, more }: { business: Business | undefined; more?: string }) {
  const { lang, m } = useI18n()
  const texts = aiTextsOf(business)
  const teaser = texts && aiSentences(texts, 'teaser', lang)
  if (!texts || !teaser) return null
  return (
    <p className="ai-teaser">
      <Chip reviewed={isReviewed(texts, teaser.lang)} />
      <span lang={teaser.lang !== lang ? teaser.lang : undefined}>{joinSentences(teaser.sentences)}</span>
      {more && (
        <>
          {' '}
          <a className="ai-more" href={more}>
            {m.ai.more}
            <span aria-hidden="true"> ↓</span>
          </a>
        </>
      )}
    </p>
  )
}

function status(texts: BusinessTexts, shownLang: TextLang, m: ReturnType<typeof useI18n>['m']): string {
  if (isReviewed(texts, shownLang) && texts.review.date) return m.ai.reviewed(formatDay(texts.review.date, m, true))
  return texts.checks.aiCheck ? m.ai.unreviewedChecked : m.ai.unreviewed
}

// Zusammenfassung mit Umschalter auf einfache Sprache und Belegen je Satz
export function AiSummary({ business }: { business: Business | undefined }) {
  const { lang, m } = useI18n()
  const [mode, setMode] = useState<AiField>('summary')
  const [evidence, setEvidence] = useState(false)
  const texts = aiTextsOf(business)
  if (!texts) return null
  const modes = (['summary', 'summaryEasy'] as const).filter((f) => aiSentences(texts, f, lang))
  if (!modes.length) return null
  const active = modes.includes(mode as 'summary' | 'summaryEasy') ? mode : modes[0]
  const shown = aiSentences(texts, active, lang)!
  const foreign = shown.lang !== lang
  const textLang = foreign ? shown.lang : undefined
  const url = localizedUrl(texts.source.url, lang)
  // Belege gibt es nur in der Session-Bilanz; in Legislatur- und Sachbereichsberichten sind sie leer
  const hasEvidence = shown.sentences.some((s) => s.facts.length > 0)

  return (
    <div className="ai-block">
      <div className="ai-head">
        <h3>
          <Chip reviewed={isReviewed(texts, shown.lang)} />
          {m.ai.title}
        </h3>
        {modes.length > 1 && (
          <div className="segmented small" role="radiogroup" aria-label={m.ai.versions}>
            {modes.map((f) => (
              <button key={f} type="button" role="radio" aria-checked={active === f} onClick={() => setMode(f)}>
                {f === 'summary' ? m.ai.summary : m.ai.easy}
              </button>
            ))}
          </div>
        )}
      </div>

      {evidence && hasEvidence ? (
        <>
          <p className="note">{m.ai.evidenceIntro}</p>
          <ol className="ai-evidence">
            {shown.sentences.map((s, i) => (
              <li key={i}>
                <p lang={textLang}>{s.text}</p>
                {s.facts.map((f, j) => (
                  <blockquote key={j} lang={f.lang}>
                    <p>{m.guide.quote(f.quote)}</p>
                    <footer>
                      {m.ai.field[f.field] ?? f.field}
                      {f.lang !== lang && `, ${m.ai.quoteIn[f.lang] ?? f.lang}`}
                    </footer>
                  </blockquote>
                ))}
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p className="ai-text" lang={textLang}>
          {joinSentences(shown.sentences)}
        </p>
      )}
      {foreign && <p className="note">{m.ai.onlyGerman}</p>}

      <p className="ai-label">
        {m.ai.label} {status(texts, shown.lang, m)} {m.ai.generated(formatDay(texts.generated.date, m, true), texts.generated.label || texts.generated.model)}
      </p>
      <p className="ai-links">
        {hasEvidence && (
          <>
            <button type="button" className="link" aria-expanded={evidence} onClick={() => setEvidence((e) => !e)}>
              {evidence ? m.ai.hideEvidence : m.ai.showEvidence}
            </button>
            <span aria-hidden="true"> · </span>
          </>
        )}
        {url && (
          <>
            <a href={url} target="_blank" rel="noreferrer">
              {m.ai.official}
            </a>
            <span aria-hidden="true"> · </span>
          </>
        )}
        <Link href={`${sectionPath(lang, 'method')}#ai-texts`}>{m.ai.method}</Link>
      </p>
    </div>
  )
}
