import type { AiSentence, Business, BusinessTexts, Lang, TextLang } from '../data/types'

// KI-Texte pro Geschäft (Teaser, Zusammenfassung, einfache Sprache), vom Bau-Thread aus
// content/businesses/<id>.yaml exportiert (businesses[].texts). Sie ändern keine Kennzahl. Jeder
// Satz trägt seine Belege: Zitate aus den amtlichen Texten der Parlamentsdienste (docs/texte.md).
export type AiField = 'teaser' | 'summary' | 'summaryEasy'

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

// Von Menschen geprüft gilt nur für die ausdrücklich genannten Sprachen; eine leere Liste
// heisst in keiner Sprache geprüft (Supervision AH6)
export function isReviewed(texts: BusinessTexts, shownLang: TextLang): boolean {
  return texts.review.status === 'reviewed' && texts.review.languages.includes(shownLang)
}

// Erster Satz des Teasers für die Entscheidkarte der Stories: nur exportierte Texte, Kennzeichnung wie AiText
// (reviewed nach der Sprache, in der der Satz tatsächlich steht); ohne Texte oder Teaser null, dann kein Satz
export function firstTeaser(texts: BusinessTexts | undefined, lang: Lang): { text: string; lang: TextLang; reviewed: boolean } | null {
  if (!texts) return null
  const t = aiSentences(texts, 'teaser', lang)
  const text = t?.sentences[0]?.text
  return t && text ? { text, lang: t.lang, reviewed: isReviewed(texts, t.lang) } : null
}
