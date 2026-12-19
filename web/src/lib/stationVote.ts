import type { Lang } from '../data/types'
import { LANGS, type Messages, catalogs, pick } from '../i18n'
import { localSubject } from '../i18n/subjects'
import type { StationVote } from './businessView'
import { shownSubject } from './voteText'

// Bezeichnung einer Abstimmung der Geschäftsseite: Gegenstand oder Typ, dazu die Vorlage. Ohne Regeln im
// Export der Schale fällt der Gegenstand weg, wenn er nur den Typ nennt (in einer der Sprachen);
// Ordnungsanträge nur mit dem Typ (ihr Wortlaut nennt Ratsmitglieder)
export function stationVoteText(v: StationVote, lang: Lang, m: Messages): { subject: string; what: string } {
  const raw = pick(v.subject, lang)
  const subject = LANGS.some((l) => !shownSubject(raw, v.voteType, undefined, catalogs[l].voteType[v.voteType])) ? '' : localSubject(raw.trim(), lang)
  const draft = v.draft?.number ? m.rd.biz.draft(v.draft.number) : ''
  return { subject, what: [subject || m.voteType[v.voteType], draft].filter(Boolean).join(' · ') }
}
