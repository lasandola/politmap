import { createContext, useContext } from 'react'
import type { Lang, LocalizedText } from '../data/types'
import de, { type Messages } from './de'
import fr from './fr'
import it from './it'

export type { Messages }

export const LANGS: Lang[] = ['de', 'fr', 'it']
export const catalogs: Record<Lang, Messages> = { de, fr, it }

export interface I18n {
  lang: Lang
  m: Messages
}

export const I18nContext = createContext<I18n>({ lang: 'de', m: de })

export function useI18n(): I18n {
  return useContext(I18nContext)
}

export function isLang(x: string | undefined): x is Lang {
  return !!x && (LANGS as string[]).includes(x)
}

// Fehlt ein Text in der Sprache der Seite, zeigt sie Deutsch.
export function pick(text: LocalizedText | null | undefined, lang: Lang): string {
  if (!text) return ''
  return text[lang] ?? text.de
}

// Prozent mit geschütztem Leerzeichen, wie in Schweizer Medien üblich; mit Katalog das Zeichen der
// Sprache (fr: schmales geschütztes Leerzeichen U+202F)
export function pct(share: number, m?: Pick<Messages, 'punct'>): string {
  return `${Math.round(share * 100)}${m ? m.punct.percent : ' %'}`
}

// Zwei Nachkommastellen mit Komma (de, fr, it)
export function dec2(n: number): string {
  return n.toFixed(2).replace('.', ',')
}

// Aufzählung in Teilen, damit jedes Element für sich gesetzt werden kann (z. B. ohne Umbruch)
export function listParts(items: string[], m: Messages): { type: 'element' | 'literal'; value: string }[] {
  return new Intl.ListFormat(m.locale, { type: 'conjunction' }).formatToParts(items)
}

// Untertitel einer Abstimmung: Entwurf (Vorlage) und Gegenstand. Der Gegenstand kommt schon
// bereinigt (subjectText), der Entwurf aus dem Export (votes[].draft).
export function voteSubline(
  draft: { number: string | null; title: LocalizedText | null } | undefined,
  subject: string,
  lang: Lang,
  m: Messages,
): string {
  const title = pick(draft?.title, lang)
  const number = draft?.number ? m.vote.draft(draft.number) : ''
  const d = number && title ? `${number}${m.punct.colon}${title}` : number || title
  return [d, subject].filter(Boolean).join(' · ')
}

export function listJoin(items: string[], m: Messages): string {
  return new Intl.ListFormat(m.locale, { type: 'conjunction' }).format(items)
}

function parseDate(iso: string): Date {
  // Reine Daten als Mittag lesen, damit keine Zeitzone den Tag verschiebt
  return new Date(iso.length === 10 ? `${iso}T12:00:00` : iso)
}

export function formatDay(iso: string, m: Messages, withYear = false): string {
  return new Intl.DateTimeFormat(m.locale, {
    day: 'numeric',
    month: 'long',
    ...(withYear ? { year: 'numeric' } : {}),
  }).format(parseDate(iso))
}

// Zeitraum von Tag zu Tag mit Jahr, z. B. «1.–8. Dezember 2026»; ein Tag allein wie formatDay
export function formatDayRange(from: string, to: string, m: Messages): string {
  const f = new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'long', year: 'numeric' })
  return from === to ? f.format(parseDate(from)) : f.formatRange(parseDate(from), parseDate(to))
}

// Zeitraum kurz, z. B. «28.–30. Sept. 2026»; ein Tag allein «7. Dez. 2026»
export function formatDayRangeShort(from: string, to: string, m: Messages): string {
  const f = new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'short', year: 'numeric' })
  return from === to ? f.format(parseDate(from)) : f.formatRange(parseDate(from), parseDate(to))
}

// Tag ohne Jahr, kurz, z. B. «28. Sept.»
export function formatDayMonth(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'short' }).format(parseDate(iso))
}

// Monat und Jahr, z. B. «Dezember 2023»
export function formatMonthYear(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { month: 'long', year: 'numeric' }).format(parseDate(iso))
}

// Langes Datum mit Wochentag, z. B. «Montag, 30. November 2026»
export function formatDayLong(iso: string, m: Messages): string {
  const d = parseDate(iso)
  return new Intl.DateTimeFormat(m.locale, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(d)
}

export function formatDayShort(iso: string, m: Messages): { weekday: string; date: string } {
  const d = parseDate(iso)
  return {
    weekday: new Intl.DateTimeFormat(m.locale, { weekday: 'short' }).format(d).replace('.', ''),
    date: new Intl.DateTimeFormat(m.locale, { day: 'numeric', month: 'numeric' }).format(d),
  }
}

// Abrufzeit kurz für den Datenstand im Kopf, z. B. «12.12.2026, 07:01» (Zürcher Zeit, de/fr/it gleich)
export function formatFetched(iso: string): string {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('de-CH', {
      day: 'numeric',
      month: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZone: 'Europe/Zurich',
    })
      .formatToParts(new Date(iso))
      .map((p) => [p.type, p.value]),
  )
  return `${parts.day}.${parts.month}.${parts.year}, ${parts.hour}:${parts.minute}`
}

export function formatDateTime(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Europe/Zurich',
  }).format(new Date(iso))
}
