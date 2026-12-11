import { useEffect, useState } from 'react'
import { loadAggregate, loadSession, loadSessionHead } from '../data/load'
import type { AggregateHead, SessionHead, SessionReport } from '../data/types'

export type Load<T> = { state: 'loading' } | { state: 'error' } | { state: 'ready'; data: T }

// Bericht einer Session laden; ohne ID nichts. Wechselt die ID, gilt bis zum Laden wieder «loading».
export function useReport(id: string | null): Load<SessionReport> | null {
  const [res, setRes] = useState<{ id: string; load: Load<SessionReport> } | null>(null)
  useEffect(() => {
    if (!id) return
    let alive = true
    loadSession(id)
      .then((data) => alive && setRes({ id, load: { state: 'ready', data } }))
      .catch(() => alive && setRes({ id, load: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [id])
  if (!id) return null
  return res?.id === id ? res.load : { state: 'loading' }
}

// Kopf einer Session laden (Startseite, Fuss der Begleitseiten); ohne ID nichts
export function useReportHead(id: string | null): Load<SessionHead> | null {
  const [res, setRes] = useState<{ id: string; load: Load<SessionHead> } | null>(null)
  useEffect(() => {
    if (!id) return
    let alive = true
    loadSessionHead(id)
      .then((data) => alive && setRes({ id, load: { state: 'ready', data } }))
      .catch(() => alive && setRes({ id, load: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [id])
  if (!id) return null
  return res?.id === id ? res.load : { state: 'loading' }
}

// Auswertung einer Legislatur laden (Seiten Legislatur und Fraktion), nur der Kopf; ohne ID nichts
export function useAggregate(id: string | null): Load<AggregateHead> | null {
  const [res, setRes] = useState<{ id: string; load: Load<AggregateHead> } | null>(null)
  useEffect(() => {
    if (!id) return
    let alive = true
    loadAggregate(id)
      .then((data) => alive && setRes({ id, load: { state: 'ready', data } }))
      .catch(() => alive && setRes({ id, load: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [id])
  if (!id) return null
  return res?.id === id ? res.load : { state: 'loading' }
}
