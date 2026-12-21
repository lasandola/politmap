import type { useI18n } from '../i18n'
import { plainNumeral } from '../i18n/subjects'
import type { VlChapter } from './vorlagen'

type Msgs = ReturnType<typeof useI18n>['m']

// Name eines Kapitels: amtlich (immer deutsch) oder in der Sprache der Seite
export function chapterName(c: VlChapter, loose: boolean, m: Msgs): { text: string; lang: 'de' | undefined } {
  // Kein Umbruch zwischen Strich und Wort («Hochschulförderungs- und -koordinationsgesetz»)
  if (c.label) return { text: plainNumeral(c.label).replace(/ -(?=\S)/g, ' -\u2060'), lang: 'de' }
  if (c.kind === 'whole') return { text: m.vorlagen.whole, lang: undefined }
  if (c.kind === 'own') return { text: m.vorlagen.own, lang: undefined }
  return { text: loose ? m.rd.biz.allVotesRow : m.vorlagen.rest, lang: undefined }
}
