import type { Group } from '../data/types'
import { pick, useI18n } from '../i18n'
import type { PatternEntry } from './votes'

// Textfassung für Screenreader und Tooltips
export function usePatternText() {
  const { lang, m } = useI18n()
  return (entries: PatternEntry[], groups: Group[]) => {
    const name = (code: string) => pick(groups.find((g) => g.code === code)?.abbr, lang) || code
    const part = (label: string, side: PatternEntry['side']) => {
      const codes = entries.filter((e) => e.side === side).map((e) => name(e.code))
      return codes.length ? `${label}${m.punct.colon}${codes.join(', ')}` : ''
    }
    return [part(m.vote.majority, 'in'), part(m.vote.minority, 'out'), part(m.vote.splitOrAbstain, 'mid')].filter(Boolean).join(m.punct.semicolon)
  }
}
