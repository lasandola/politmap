import type { GroupCode, Lang, LocalizedText } from '../data/types'
import { LANGS, type Messages, catalogs, pick } from '../i18n'
import { localSubject } from '../i18n/subjects'
import type { StationVote } from './businessView'
import { voteMajorityName } from './majorityName'
import { finalSide } from './sessionView'
import { shownSubject } from './voteText'

// Bezeichnung einer Abstimmung der Geschäftsseite: Gegenstand oder Typ, dazu die Vorlage. Ohne Regeln im
// Export der Schale fällt der Gegenstand weg, wenn er nur den Typ nennt (in einer der Sprachen)
export function stationVoteText(v: StationVote, lang: Lang, m: Messages): { subject: string; what: string } {
  const raw = pick(v.subject, lang)
  const subject = LANGS.some((l) => !shownSubject(raw, v.voteType, undefined, catalogs[l].voteType[v.voteType])) ? '' : localSubject(raw.trim(), lang)
  const draft = v.draft?.number ? m.rd.biz.draft(v.draft.number) : ''
  return { subject, what: [subject || m.voteType[v.voteType], draft].filter(Boolean).join(' · ') }
}

// Mehrheit einer Abstimmung der Geschäftsseite (Reise und Liste) nach ihrem Muster. «Alle ausser …»
// nur, wenn die Positionen der Fraktionen (nur bei Schluss- und Gesamtabstimmungen im Export) zeigen,
// dass jede fehlende Fraktion dagegen stimmte; sonst die Fraktionen der Mehrheit (lib/majorityName.ts).
export function stationMajorityName(
  v: Pick<StationVote, 'result' | 'groups'>,
  groups: readonly { code: GroupCode; abbr: LocalizedText }[],
  majority: readonly GroupCode[],
  lang: Lang,
  m: Messages,
): string {
  const against = v.groups?.length ? finalSide({ result: v.result, groups: v.groups }, groups).opposite : null
  return voteMajorityName(groups, majority, against, lang, m)
}
