import { useCallback, useEffect, useState } from 'react'
import type { Lang, LocalizedText, SessionReport, TopicFieldStat, VoteSummary } from '../data/types'
import { pick } from '../i18n'
import { NAV_EVENT } from './route'

// Themenfelder aus config/topics.yaml (Export topicFields, 7.12.2026). Sie fassen die
// amtlichen Sachbereiche zusammen, feste Tabelle ohne Sprachmodell. Ein Geschäft gehört zu jedem
// seiner Felder, ein Hauptthema gibt es nicht. Reihenfolge immer wie in topics.yaml, nie nach Grösse.

export interface TopicField {
  id: string
  label: LocalizedText
}

// Felder und Zählungen stehen auch in Kopfdateien (ohne businesses); die Zuordnung pro Geschäft nur im vollen Bericht
type TopicMeta = { topicFields?: SessionReport['topicFields']; topicFieldStats?: TopicFieldStat[] }
type TopicReport = Pick<SessionReport, 'businesses'> & TopicMeta

export function topicFieldsOf(report: TopicMeta): TopicField[] {
  return report.topicFields?.fields ?? []
}

export function topicLabel(report: TopicMeta, id: string, lang: Lang): string {
  return pick(topicFieldsOf(report).find((f) => f.id === id)?.label, lang) || id
}

// Felder eines Geschäfts in der Reihenfolge von topics.yaml
export function businessTopics(report: TopicReport, businessId: number | null | undefined): string[] {
  if (businessId == null) return []
  const own = report.businesses?.[String(businessId)]?.topicFields ?? []
  return topicFieldsOf(report)
    .map((f) => f.id)
    .filter((id) => own.includes(id))
}

// Abstimmungen ohne Geschäft oder ohne Sachbereich gehören zu keinem Feld
export function voteInTopic(report: TopicReport, v: Pick<VoteSummary, 'businessId'>, topic: string): boolean {
  return businessTopics(report, v.businessId).includes(topic)
}

export function topicStat(report: TopicMeta, id: string): TopicFieldStat | undefined {
  return report.topicFieldStats?.find((s) => s.id === id)
}

// Gewähltes Feld nur, wenn der Bericht es kennt (sonst gilt «alle Themen»)
export function activeTopic(report: TopicMeta, topic: string | null): string | null {
  return topic && topicFieldsOf(report).some((f) => f.id === topic) ? topic : null
}

// Themenfilter in der Adresse (?thema=finance), damit Medien eine gefilterte Ansicht verlinken können.
// Er ist ein Anzeigefilter: Kennzahlen bleiben für alle Themen (Konzeptprüfung, 7.12.2026).
const PARAM = 'thema'
const EVENT = 'monitor:topic'

const readTopic = () => new URLSearchParams(location.search).get(PARAM)

export function useTopicParam(): [string | null, (id: string | null) => void] {
  const [topic, setState] = useState<string | null>(readTopic)
  useEffect(() => {
    const update = () => setState(readTopic())
    for (const e of ['popstate', NAV_EVENT, EVENT]) window.addEventListener(e, update)
    return () => {
      for (const e of ['popstate', NAV_EVENT, EVENT]) window.removeEventListener(e, update)
    }
  }, [])
  const set = useCallback((id: string | null) => {
    const url = new URL(location.href)
    if (id) url.searchParams.set(PARAM, id)
    else url.searchParams.delete(PARAM)
    history.replaceState(history.state, '', url)
    window.dispatchEvent(new Event(EVENT))
  }, [])
  return [topic, set]
}

// Geschäfte mit mindestens einer Abstimmung im Bericht (Zahl bei «Alle Themen»)
export function businessCount(report: Pick<SessionReport, 'votes'>): number {
  return new Set(report.votes.flatMap((v) => (v.businessId != null ? [v.businessId] : []))).size
}

// Wahl im Themenfilter (viz/Topics.tsx, TopicPick): Name in der Sprache der Seite, Zahl der Geschäfte
export interface TopicChoice {
  id: string
  label: string
  count: number // Geschäfte mit Abstimmung in diesem Thema
}

export function topicChoices(report: TopicMeta, lang: Lang): TopicChoice[] {
  return topicFieldsOf(report).map((f) => ({ id: f.id, label: pick(f.label, lang), count: topicStat(report, f.id)?.businesses ?? 0 }))
}
