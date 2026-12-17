import type { AiSentence, AiTextKind, Business, BusinessTexts, Lang, TextLang } from '../data/types'

// KI-Texte pro Geschäft (Teaser, Zusammenfassung, einfache Sprache), vom Bau-Thread aus
// content/businesses/<id>.yaml exportiert (businesses[].texts). Sie ändern keine Kennzahl. Jeder
// Satz trägt seine Belege: Zitate aus den amtlichen Texten der Parlamentsdienste (docs/texte.md).
export type AiField = AiTextKind

export function aiTextsOf(business: Business | undefined): BusinessTexts | undefined {
  return business?.texts
}

// Gesperrte Textarten: von der Pipeline (checks.withheld) oder von der unabhängigen Prüfung
// zurückgehalten (checks.withheldByChecks, config/texts.yaml 0.20.0). Der Export lässt sie in allen
// Sprachen leer; die Seite zeigt sie auch dann nicht, wenn doch Sätze darin stünden. Fehlen die
// Felder (ältere Exporte) oder haben sie eine andere Form, ist nichts gesperrt, wie bisher.
export function withheldKinds(texts: BusinessTexts): Set<AiField> {
  const checks: Partial<BusinessTexts['checks']> = texts.checks ?? {}
  const kinds = new Set<AiField>(Array.isArray(checks.withheld) ? checks.withheld : [])
  const byChecks = checks.withheldByChecks
  if (byChecks && typeof byChecks === 'object' && !Array.isArray(byChecks)) {
    for (const k of Object.keys(byChecks)) kinds.add(k as AiField)
  }
  return kinds
}

// Sätze in der Sprache der Seite, bei fehlender Übersetzung Deutsch. lang sagt, in welcher
// Sprache der Text tatsächlich ist. Gesperrte Textarten (oben) gibt es in keiner Sprache.
export function aiSentences(texts: BusinessTexts, field: AiField, lang: Lang): { sentences: AiSentence[]; lang: TextLang } | null {
  if (withheldKinds(texts).has(field)) return null
  const byLang: Partial<Record<TextLang, AiSentence[]>> = texts[field]
  for (const l of [lang, 'de'] as TextLang[]) {
    const s = byLang[l]
    if (s?.length) return { sentences: s, lang: l }
  }
  return null
}

export const joinSentences = (sentences: AiSentence[]) => sentences.map((s) => s.text).join(' ')

export function aiTeaserText(business: Business | undefined, lang: Lang): string {
  const texts = aiTextsOf(business)
  const teaser = texts && aiSentences(texts, 'teaser', lang)
  return teaser ? joinSentences(teaser.sentences) : ''
}

// Von Menschen geprüft, pro Textart und gezeigter Sprache: das ganze Geschäft (review.status reviewed
// mit der Sprache in review.languages) oder die Textart von Hand freigegeben (review.kinds, Dashboard
// KI-Texte; ältere Exporte ohne das Feld). Es gilt nur für die ausdrücklich genannten Sprachen, eine
// leere Liste heisst in keiner Sprache geprüft (Supervision AH6). Datum der Textart vor dem des Geschäfts.
export function aiReview(texts: BusinessTexts, kind: AiField, shownLang: TextLang): { reviewed: boolean; date: string | null } {
  const r = texts.review
  const k = r.kinds?.[kind]
  const byKind = k?.languages.includes(shownLang) ? k : null
  const whole = r.status === 'reviewed' && r.languages.includes(shownLang)
  return { reviewed: !!byKind || whole, date: byKind?.date || (whole ? r.date : null) }
}

export const isReviewed = (texts: BusinessTexts, kind: AiField, shownLang: TextLang): boolean => aiReview(texts, kind, shownLang).reviewed

// Herkunft der gezeigten Textart in der gezeigten Sprache (review.kinds[K].written und translator, seit
// config/texts.yaml 0.20.2, docs/texte.md «Für den Export»):
// - hand: jeder Satz in dieser Sprache von der Redaktion geschrieben, «von Menschen geschrieben», ohne Modell;
//   date = review.kinds[K].date, die letzte Änderung des Eintrags («zuletzt bearbeitet»)
// - translation: in de von der Redaktion geschrieben, diese Sprache mit KI übersetzt; Modell und Datum der
//   Übersetzung nur aus translator. Fehlt es, beide null: generated nennt den ersten Lauf der Datei (bei
//   einem gescheiterten Lauf dessen Modell), nicht die Übersetzung.
// - model: Text eines Modells wie bisher, Modell und Datum aus generated
// Ältere Exporte ohne written und translator ergeben immer model. Felder mit anderer Form gelten als fehlend.
export type AiOrigin =
  | { by: 'hand'; date: string | null }
  | { by: 'translation'; date: string | null; model: string | null }
  | { by: 'model'; date: string; model: string }

const BASE_LANG: TextLang = 'de'

function writtenOf(texts: BusinessTexts, kind: AiField): TextLang[] {
  const w = texts.review.kinds?.[kind]?.written
  return Array.isArray(w) ? w : []
}

function translatorOf(texts: BusinessTexts, kind: AiField): { model: string; date: string } | null {
  const t = texts.review.kinds?.[kind]?.translator
  if (!t || typeof t !== 'object') return null
  const model = (typeof t.label === 'string' && t.label) || (typeof t.model === 'string' && t.model) || ''
  return model && typeof t.date === 'string' && t.date ? { model, date: t.date } : null
}

export function aiOrigin(texts: BusinessTexts, kind: AiField, shownLang: TextLang): AiOrigin {
  const written = writtenOf(texts, kind)
  if (written.includes(shownLang)) return { by: 'hand', date: texts.review.kinds?.[kind]?.date || null }
  if (shownLang !== BASE_LANG && written.includes(BASE_LANG)) return { by: 'translation', ...(translatorOf(texts, kind) ?? { date: null, model: null }) }
  const g = texts.generated
  return { by: 'model', date: g.date, model: g.label || g.model }
}

// Kennzeichnung am Text (Chip, kurzer Hinweis): von Menschen geschrieben; daraus mit KI übersetzt, die
// Übersetzung von Menschen geprüft oder ungeprüft; sonst KI und von Menschen geprüft oder ungeprüft.
// Geprüft heisst wie bei jedem KI-Text isReviewed (gezeigte Sprache gültig von Hand freigegeben). Eine
// geschriebene Sprache ist immer auch freigegeben (written ⊆ languages); eine Übersetzung trägt «KI»,
// solange sie ungeprüft ist «KI, ungeprüft» wie jeder ungeprüfte KI-Text (K12).
export type AiMark = 'written' | 'translatedReviewed' | 'translatedUnreviewed' | 'reviewed' | 'unreviewed'

export function aiMark(texts: BusinessTexts, kind: AiField, shownLang: TextLang): AiMark {
  const by = aiOrigin(texts, kind, shownLang).by
  if (by === 'hand') return 'written'
  const reviewed = isReviewed(texts, kind, shownLang)
  if (by === 'translation') return reviewed ? 'translatedReviewed' : 'translatedUnreviewed'
  return reviewed ? 'reviewed' : 'unreviewed'
}

// Ob die Kennzeichnung «ungeprüft» sagt (Chip «KI, ungeprüft»): KI-Text oder KI-Übersetzung ohne Freigabe
export const isUnreviewedMark = (mark: AiMark): boolean => mark === 'unreviewed' || mark === 'translatedUnreviewed'

// Ob mindestens eine erschienene Textart in de von einem Modell stammt (nicht von der Redaktion geschrieben).
// Für Angaben wie «Zurzeit schreibt <Modell> die Texte»: Bei einem Geschäft, dessen Texte die Redaktion
// geschrieben hat, nennt generated das Modell eines früheren, vielleicht gescheiterten Laufs.
export function hasModelText(texts: BusinessTexts): boolean {
  return (['teaser', 'summary', 'summaryEasy'] as const).some((k) => texts[k]?.[BASE_LANG]?.length && !writtenOf(texts, k).includes(BASE_LANG))
}

// Erster Satz des Teasers für die Entscheidkarte der Stories: nur exportierte Texte, Kennzeichnung wie AiText
// (reviewed und mark nach Teaser und der Sprache, in der der Satz tatsächlich steht); ohne Texte oder Teaser
// null, dann kein Satz
export function firstTeaser(texts: BusinessTexts | undefined, lang: Lang): { text: string; lang: TextLang; reviewed: boolean; mark: AiMark } | null {
  if (!texts) return null
  const t = aiSentences(texts, 'teaser', lang)
  const text = t?.sentences[0]?.text
  return t && text ? { text, lang: t.lang, reviewed: isReviewed(texts, 'teaser', t.lang), mark: aiMark(texts, 'teaser', t.lang) } : null
}
