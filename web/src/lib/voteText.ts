import type { LocalizedText, VoteType } from '../data/types'
import { subjectText } from './votes'

// Wortlaut einer Abstimmung, der auf den Seiten erscheint. Der Gegenstand steht im Wortlaut der Quelle,
// auch bei Ordnungsanträgen und mit Namen von Ratsmitgliedern (Entscheid 19.12.2026: Namen dürfen
// genannt werden); leer nur, wenn er bloss den Typ nennt. Ja und Nein nur, wenn der Wortlaut einer
// festen Formel aus den Regeln entspricht (rules.yaml stories.yes_means_*, im Export unter
// source.rules): Die Website zeigt die Bedeutung als kurze Formel. Ändert keine Zahl.

export function shownSubject(subject: string, voteType: VoteType, rules: Record<string, unknown> | undefined, label: string): string {
  return subjectText(subject, voteType, rules, label)
}

const norm = (s: string) => s.toLowerCase().replace(/\s+/g, ' ').trim()

function list(rules: Record<string, unknown> | undefined, key: string): string[] {
  const stories = rules?.stories
  const v = stories && typeof stories === 'object' ? (stories as Record<string, unknown>)[key] : null
  return Array.isArray(v) ? v.map((x) => norm(String(x))) : []
}

// Ja bedeutet Annahme (adopt) oder Ablehnung (reject) laut fester Formel; sonst null (nicht zeigen)
export function yesMeaning(meaningYes: LocalizedText | null | undefined, rules: Record<string, unknown> | undefined): 'adopt' | 'reject' | null {
  if (!meaningYes) return null
  const texts = [meaningYes.de, meaningYes.fr, meaningYes.it].filter((x): x is string => !!x).map(norm)
  if (!texts.length) return null
  const adopt = new Set([...list(rules, 'yes_means_adopt'), ...list(rules, 'yes_means_adopt_text')])
  const reject = new Set([...list(rules, 'yes_means_reject'), ...list(rules, 'yes_means_reject_text')])
  if (texts.some((t) => adopt.has(t))) return 'adopt'
  if (texts.some((t) => reject.has(t))) return 'reject'
  return null
}
