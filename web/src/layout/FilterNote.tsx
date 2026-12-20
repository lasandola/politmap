import type { Group, GroupCode } from '../data/types'
import { listJoin, useI18n } from '../i18n'
import { abbrs } from '../lib/groups'
import { majorityName, majorityNaming } from '../lib/majorityName'
import type { VoteFilter } from '../lib/voteFilter'

// Beschreibung eines Filters aus der Adresse (lib/voteFilter.ts) in Worten, für die Statuszeile der
// Abstimmungslisten: Wer über eine Zahl kommt, sieht, welche Abstimmungen die Liste zeigt.
export function useFilterParts(f: VoteFilter, groups: readonly Pick<Group, 'code' | 'abbr'>[], businessNumber?: string | null): string[] {
  const { lang, m } = useI18n()
  const codeOf = (c: string): GroupCode => (groups.find((g) => g.code.toLowerCase() === c)?.code ?? c.toUpperCase()) as GroupCode
  const parts: string[] = []
  // Geschäft mit Nummer; undefined: Nummer lädt noch (nie die interne Kennung zeigen)
  if (f.business != null && businessNumber !== undefined) parts.push(businessNumber ? m.rd.filter.business(businessNumber) : m.rd.filter.businessAny)
  if (f.unknown) parts.push(m.rd.filter.unknown)
  if (f.majority) {
    // Fehlen weniger Fraktionen, als dabei sind: «alle ausser SVP» (lib/majorityName.ts), sonst «genau …»
    const codes = f.majority.map(codeOf)
    parts.push(
      majorityNaming(groups, codes).kind === 'except'
        ? m.rd.filter.majorityExcept(majorityName(groups, codes, lang, m, true))
        : m.rd.filter.majority(listJoin(abbrs(groups, codes, lang), m)),
    )
  }
  if (f.unanimous) parts.push(m.rd.filter.unanimous(abbrs(groups, [codeOf(f.unanimous)], lang)[0]))
  else if (f.cross) parts.push(m.rd.filter.cross)
  else if (f.counted && !f.majority) parts.push(m.rd.filter.counted)
  return parts
}

export function FilterNote({ parts }: { parts: string[] }) {
  if (!parts.length) return null
  return <span className="rd-filter-note">{parts.join(' · ')}</span>
}
