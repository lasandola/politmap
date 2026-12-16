import type { AiSentence, AiTextKind, Business, BusinessTexts, Lang, TextLang } from '../data/types'

// KI-Texte pro Geschäft (Teaser, Zusammenfassung, einfache Sprache), vom Bau-Thread aus
// content/businesses/<id>.yaml exportiert (businesses[].texts). Sie ändern keine Kennzahl. Jeder
// Satz trägt seine Belege: Zitate aus den amtlichen Texten der Parlamentsdienste (docs/texte.md).
export type AiField = AiTextKind

export function aiTextsOf(business: Business | undefined): BusinessTexts | undefined {
  return business?.texts
}

// Sätze in der Sprache der Seite, bei fehlender Übersetzung Deutsch. lang sagt, in welcher
// Sprache der Text tatsächlich ist.
export function aiSentences(texts: BusinessTexts, field: AiField, lang: Lang): { sentences: AiSentence[]; lang: TextLang } | null {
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

// Erster Satz des Teasers für die Entscheidkarte der Stories: nur exportierte Texte, Kennzeichnung wie AiText
// (reviewed nach Teaser und der Sprache, in der der Satz tatsächlich steht); ohne Texte oder Teaser null, dann kein Satz
export function firstTeaser(texts: BusinessTexts | undefined, lang: Lang): { text: string; lang: TextLang; reviewed: boolean } | null {
  if (!texts) return null
  const t = aiSentences(texts, 'teaser', lang)
  const text = t?.sentences[0]?.text
  return t && text ? { text, lang: t.lang, reviewed: isReviewed(texts, 'teaser', t.lang) } : null
}
