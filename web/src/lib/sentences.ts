import type { Group, GroupCode, Lang } from '../data/types'
import { type Messages, listJoin } from '../i18n'
import { abbrs } from './groups'

// Satzvorlage für eine Mehrheit, z. B. «SP, Grüne, GLP, Mitte-EVP und FDP gegen SVP; FDP gespalten
// oder enthalten». Fraktionen immer in der festen Folge, nie nach Erfolg sortiert.
export function coalitionSentence(
  groups: Group[],
  side: { majority: GroupCode[]; minority: GroupCode[]; other?: GroupCode[] },
  lang: Lang,
  m: Messages,
): string {
  const list = (codes: GroupCode[]) => listJoin(abbrs(groups, codes, lang), m)
  const parts: string[] = []
  if (side.majority.length && side.minority.length) parts.push(m.detail.against(list(side.majority), list(side.minority)))
  else if (side.majority.length) parts.push(m.detail.together(list(side.majority)))
  if (side.other?.length) parts.push(m.detail.split(list(side.other)))
  return parts.join(m.detail.sep)
}
