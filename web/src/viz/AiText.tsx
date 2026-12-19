import { type KeyboardEvent, useId } from 'react'
import type { Business, BusinessTexts, TextLang } from '../data/types'
import { formatDay, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { AiNote, Arrow } from '../layout/RdParts'
import { type AiField, type AiMark, aiMark, aiOrigin, aiReview, aiSentences, aiTextsOf, isReviewed, isUnreviewedMark, joinSentences } from '../lib/aiTexts'
import { sectionPath } from '../lib/route'
import { localizedUrl } from '../lib/votes'
import { useKept } from '../lib/keep'

// Texte zu einem Geschäft. Immer gekennzeichnet, mit Prüfstatus, Belegen und Link auf den amtlichen
// Text (docs/texte.md, «Kennzeichnung auf der Website»): als KI-Text, als Text der Redaktion («von
// Menschen geschrieben») oder als Übersetzung daraus mit KI (seit config/texts.yaml 0.20.2, Entscheid
// der Redaktion vom 17.12.2026). Bei fehlender Übersetzung Deutsch mit Hinweis.

// Kennzeichnung am Text: solange nicht von Menschen geprüft «KI, ungeprüft», auch am Teaser,
// weil gerade dieser Satz übernommen wird (Konzeptprüfung PR 37). Auch auf den Session-Stories.
// Text der Redaktion ohne «KI»; Übersetzung daraus mit «KI», ungeprüft «KI, ungeprüft», und eigenem Label.
export function Chip({ mark }: { mark: AiMark }) {
  const { m } = useI18n()
  const label = {
    written: m.ai.chipWritten,
    translatedReviewed: m.ai.chipLabelTranslatedReviewed,
    translatedUnreviewed: m.ai.chipLabelTranslatedUnreviewed,
    reviewed: m.ai.chipLabelReviewed,
    unreviewed: m.ai.chipLabel,
  }[mark]
  const shown = mark === 'written' ? m.ai.chipWritten : isUnreviewedMark(mark) ? m.ai.chipUnreviewed : m.ai.chip
  return (
    <>
      <span className="ai-chip" aria-hidden="true" title={label}>
        {shown}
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
      <Chip mark={aiMark(texts, 'teaser', teaser.lang)} />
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

type Msgs = ReturnType<typeof useI18n>['m']

// Prüfstatus der gezeigten Textart in der gezeigten Sprache (Freigabe von Hand pro Textart)
function status(texts: BusinessTexts, kind: AiField, shownLang: TextLang, m: Msgs): string {
  const review = aiReview(texts, kind, shownLang)
  if (review.reviewed && review.date) return m.ai.reviewed(formatDay(review.date, m, true))
  return texts.checks.aiCheck ? m.ai.unreviewedChecked : m.ai.unreviewed
}

// Erster Satz der Kennzeichnung: mit KI oder von Menschen zusammengefasst (auch bei der Übersetzung eines
// Texts der Redaktion, die Übersetzung nennt die Zeile danach)
function intro(texts: BusinessTexts, kind: AiField, shownLang: TextLang, m: Msgs): string {
  return aiOrigin(texts, kind, shownLang).by === 'model' ? m.ai.label : m.ai.labelWritten
}

// Entstehung und Prüfstatus (Herkunft seit config/texts.yaml 0.20.2). Text der Redaktion nur mit dem Datum
// der letzten Änderung, ohne Modell. Übersetzung daraus: zuerst, wie sie entstand (mit Modell und Datum nur
// aus translator, sonst ohne), danach der Prüfstatus der Übersetzung. Sonst Prüfstatus, Modell und Datum des Laufs.
function made(texts: BusinessTexts, kind: AiField, shownLang: TextLang, m: Msgs): string {
  const origin = aiOrigin(texts, kind, shownLang)
  if (origin.by === 'hand') return origin.date ? m.ai.edited(formatDay(origin.date, m, true)) : ''
  if (origin.by === 'translation') {
    const how = origin.date && origin.model ? m.ai.translated(formatDay(origin.date, m, true), origin.model) : m.ai.translatedUnknown
    return `${how} ${isReviewed(texts, kind, shownLang) ? m.ai.translationReviewed : m.ai.translationUnreviewed}`
  }
  return `${status(texts, kind, shownLang, m)} ${m.ai.generated(formatDay(origin.date, m, true), origin.model)}`
}

// Zusammenfassung mit Auswahl Zusammenfassung/einfache Sprache und Belegen je Satz.
// collapsible (Karte «Worum es geht» auf der Abstimmung, A57): zugeklappt nur der Teaser, «Ganzer
// Text» klappt an Ort auf; die Auswahl der Fassung, Kennzeichnung und Links erst im offenen Zustand.
// Ohne Teaser bleibt die Karte offen, ohne Zusammenfassung zeigt sie nur den Teaser.
// page (Geschäftsseite, Tafel IAGeschaeft): eigener Abschnitt mit Titel h2 und grösserer Schrift.
// Sind Zusammenfassung und einfache Sprache gesperrt (Freigabe pro Textart, docs/texte.md),
// zeigt auch die Geschäftsseite den Teaser mit Kennzeichnung.
// noted: ohne eigenen Titel (der Abschnitt hat ihn), statt
// des Chips der kurze KI-Hinweis mit Zeichen
type Mode = 'summary' | 'summaryEasy'

// Pfeiltasten in der Auswahl der Fassung (APG «Radio Group»): wechseln und wählen zugleich, gesperrte
// Fassungen werden übersprungen, am Ende geht es vorne weiter. Nur die gewählte Fassung ist per Tab
// erreichbar (roving tabindex).
function radioKeys(enabled: readonly Mode[], current: Mode | undefined, select: (f: Mode) => void) {
  return (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
    if (!step || enabled.length < 2) return
    e.preventDefault()
    const i = current ? enabled.indexOf(current) : -1
    const next = enabled[(i + step + enabled.length) % enabled.length]
    select(next)
    e.currentTarget.querySelector<HTMLElement>(`[data-mode="${next}"]`)?.focus()
  }
}

export function AiSummary({
  business,
  collapsible = false,
  page = false,
  noted = false,
}: {
  business: Business | undefined
  collapsible?: boolean
  page?: boolean
  noted?: boolean
}) {
  const { lang, m } = useI18n()
  // Fassung, Belege und Aufklappen pro Verlaufseintrag gemerkt (lib/keep.ts)
  const kept = `ai:${business?.id ?? ''}`
  const [mode, setMode] = useKept<AiField>(`${kept}:mode`, 'summary')
  const [evidence, setEvidence] = useKept(`${kept}:evidence`, false)
  const [open, setOpen] = useKept(`${kept}:open`, false)
  const bodyId = useId()
  const headId = useId()
  const missingId = useId()
  const Wrap = page && !noted ? 'section' : 'div'
  const Heading = page ? 'h2' : 'h3'
  const texts = aiTextsOf(business)
  if (!texts) return null
  const modes = (['summary', 'summaryEasy'] as const).filter((f) => aiSentences(texts, f, lang))
  const teaser = collapsible || !modes.length ? aiSentences(texts, 'teaser', lang) : null
  if (!modes.length && !teaser) return null
  const canCollapse = !!teaser && modes.length > 0
  const expanded = !canCollapse || open
  const active = modes.includes(mode as Mode) ? mode : modes[0]
  const activeMode = active as Mode | undefined
  const shownKind: AiField = expanded && active ? active : 'teaser'
  const shown = aiSentences(texts, shownKind, lang)!
  const mark = aiMark(texts, shownKind, shown.lang)
  const madeLine = made(texts, shownKind, shown.lang, m)
  const foreign = shown.lang !== lang
  const textLang = foreign ? shown.lang : undefined
  const url = localizedUrl(texts.source.url, lang)
  // Belege gibt es nur in der Session-Bilanz; in Legislatur- und Sachbereichsberichten sind sie leer
  const hasEvidence = expanded && shown.sentences.some((s) => s.facts.length > 0)
  // Geschäftsseite mit Zusammenfassung oder einfacher Sprache: Pillen statt kleiner Auswahl
  const pageModes = page && noted && expanded && modes.length > 0

  return (
    <Wrap className={`ai-block${collapsible ? ' ai-card' : ''}${page ? ' ai-page' : ''}${noted ? ' ai-noted' : ''}${pageModes ? ' ai-pills' : ''}`} aria-labelledby={page && !noted ? headId : undefined}>
      {pageModes && (
        // Geschäftsseite: Fassung als grosse Pillen über dem KI-Hinweis (Tafel DSGeschaeft). Beide Pillen
        // stehen immer da; fehlt eine Fassung, ist ihre Pille gesperrt und ein kurzer Satz sagt warum.
        <div className="rd-ai-modes">
          <div className="rd-ai-pills" role="radiogroup" aria-label={m.ai.versions} onKeyDown={radioKeys(modes, activeMode, setMode)}>
            {(['summary', 'summaryEasy'] as const).map((f) => {
              const has = modes.includes(f)
              return (
                <button
                  key={f}
                  type="button"
                  role="radio"
                  className="rd-ai-pill"
                  data-mode={f}
                  tabIndex={has && activeMode === f ? 0 : -1}
                  aria-checked={has && active === f}
                  aria-disabled={has ? undefined : true}
                  aria-describedby={has ? undefined : missingId}
                  onClick={has ? () => setMode(f) : undefined}
                >
                  {f === 'summary' ? m.ai.summary : m.ai.easy}
                </button>
              )
            })}
          </div>
          {modes.length < 2 && (
            <p className="rd-ai-missing" id={missingId}>
              {modes.includes('summary') ? m.ai.easyMissing : m.ai.summaryMissing}
            </p>
          )}
        </div>
      )}
      <div className="ai-head">
        {noted ? (
          <AiNote mark={mark} />
        ) : (
          <Heading id={page ? headId : undefined}>
            <Chip mark={mark} />
            {m.ai.title}
          </Heading>
        )}
        {!pageModes && expanded && modes.length === 1 && active === 'summaryEasy' && (
          // Nur die einfache Sprache erschienen (Zusammenfassung gesperrt): Fassung benennen
          <span className="ai-version">{m.ai.easy}</span>
        )}
        {!pageModes && expanded && modes.length > 1 && (
          <div className="segmented small" role="radiogroup" aria-label={m.ai.versions} onKeyDown={radioKeys(modes, activeMode, setMode)}>
            {modes.map((f) => (
              <button key={f} type="button" role="radio" data-mode={f} tabIndex={activeMode === f ? 0 : -1} aria-checked={active === f} onClick={() => setMode(f)}>
                {f === 'summary' ? m.ai.summary : m.ai.easy}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="ai-body" id={bodyId}>
        {!expanded ? (
          <p className="ai-teaser-text" lang={textLang}>
            {joinSentences(shown.sentences)}
          </p>
        ) : evidence && hasEvidence ? (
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
          <p className={modes.length ? 'ai-text' : 'ai-teaser-text'} lang={textLang}>
            {joinSentences(shown.sentences)}
          </p>
        )}
        {foreign && <p className="note">{m.ai.onlyGerman}</p>}

        {expanded && pageModes && (
          // Knöpfe wie auf der Tafel, darunter eine Zeile mit Prüfstatus, Entstehung und Methode
          // (Kennzeichnung nach docs/texte.md; der Hinweis oben sagt schon «KI, ungeprüft» oder «Von Menschen geschrieben»)
          <>
            {(hasEvidence || url) && (
              <p className="rd-btns ai-page-btns">
                {hasEvidence && (
                  <button type="button" className="btn btn-secondary" aria-expanded={evidence} onClick={() => setEvidence((e) => !e)}>
                    {evidence ? m.ai.hideEvidence : m.ai.showEvidence}
                  </button>
                )}
                {url && (
                  <a className="btn btn-tertiary" href={url} target="_blank" rel="noreferrer">
                    {m.ai.official} <Arrow />
                  </a>
                )}
              </p>
            )}
            <p className="ai-label ai-page-label">
              {madeLine}
              {madeLine && ' '}
              <Link href={`${sectionPath(lang, 'method')}#ai-texts`}>{m.ai.method}</Link>
            </p>
          </>
        )}
        {expanded && !pageModes && (
          <>
            <p className="ai-label">
              {[intro(texts, shownKind, shown.lang, m), madeLine].filter(Boolean).join(' ')}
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
          </>
        )}
      </div>
      {canCollapse && (
        <button type="button" className="btn-outline ai-toggle" aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen((o) => !o)}>
          {open ? m.ai.less : m.ai.fullText}
          <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M2 4l4 4 4-4" fill="none" strokeWidth="1.6" />
          </svg>
        </button>
      )}
    </Wrap>
  )
}
