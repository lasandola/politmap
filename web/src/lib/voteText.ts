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

// Ja-Bedeutung einer Abstimmung nach der Regel der Stories (pipeline/export/stories.py, _yes_means): zuerst der Text
// der letzten Klammer am Ende von meaningYes (de, fr) gegen stories.yes_means_adopt/_reject, bei Gesamt-
// und Schlussabstimmungen ersatzweise der Text ohne diese Klammer gegen *_text. Widersprechen sich de
// und fr, oder passt nichts: null (dann kein Urteil zeigen). Bei Vorstössen heisst Ja oft «keine Folge
// geben»: «angenommen» wäre dort falsch verstanden. Die Liste (VoteDays) nimmt ersatzweise yesMeaning
// (ganzer Wortlaut gleich einer Formel, wie die Seite der Abstimmung). Ändert keine Zahl.
const PAREN_END = /\(([^()]*)\)\s*$/
export function yesMeansOf(
  v: { meaningYes?: LocalizedText | null; voteType: VoteType },
  rules: Record<string, unknown> | undefined,
): { meaning: 'adopt' | 'reject'; word: string } | null {
  const adopt = new Set(list(rules, 'yes_means_adopt'))
  const reject = new Set(list(rules, 'yes_means_reject'))
  const adoptText = new Set(list(rules, 'yes_means_adopt_text'))
  const rejectText = new Set(list(rules, 'yes_means_reject_text'))
  const whole = v.voteType === 'overall' || v.voteType === 'final'
  const found = new Map<'adopt' | 'reject', string>()
  for (const text of [v.meaningYes?.de, v.meaningYes?.fr]) {
    if (!text) continue
    const m = PAREN_END.exec(text)
    const word = m ? norm(m[1]) : null
    if (word != null && adopt.has(word)) found.set('adopt', word)
    else if (word != null && reject.has(word)) found.set('reject', word)
    else if (whole) {
      const head = norm(m ? text.slice(0, m.index) : text)
      if (adoptText.has(head)) found.set('adopt', head)
      else if (rejectText.has(head)) found.set('reject', head)
    }
  }
  if (found.size !== 1) return null
  const [[meaning, word]] = [...found.entries()]
  return { meaning, word }
}
