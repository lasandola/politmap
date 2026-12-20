import type { Group, Lang, VoteSummary } from '../data/types'
import { listJoin } from '../i18n'
import type { Messages } from '../i18n/de'
import { abbrs } from './groups'

// Mehrheit einer Abstimmung kurz (Tafel MehrheitLesen, 20.12.2026): fehlen weniger Fraktionen, als dabei
// sind, «Alle ausser …»; sonst die Fraktionen der Mehrheit. Gespaltene und sich enthaltende Fraktionen
// zählen als nicht dabei. Reine Darstellung der Felder inMajority, ändert keine Zahl.
export function majorityName(groups: Group[], v: VoteSummary, lang: Lang, m: Messages): string {
  const present = groups.filter((g) => v.groups.some((x) => x.group === g.code))
  const inMaj = present.filter((g) => v.groups.find((x) => x.group === g.code)?.inMajority === true).map((g) => g.code)
  const others = present.filter((g) => !inMaj.includes(g.code)).map((g) => g.code)
  if (!inMaj.length) return ''
  if (!others.length) return m.rd.votes.allGroups
  if (others.length < inMaj.length) return m.rd.votes.allBut(listJoin(abbrs(groups, others, lang), m))
  return listJoin(abbrs(groups, inMaj, lang), m)
}
