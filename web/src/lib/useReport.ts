import { useEffect, useState } from 'react'
import { loadAggregate, loadBusiness, loadLegislatureBoth, loadSession, loadSessionBoth, loadSessionHead, loadStand, loadStories } from '../data/load'
import type { AggregateHead, BusinessAcross, LegislatureBoth, SessionBoth, SessionHead, SessionReport, StandFile, Stories } from '../data/types'
import { inTime } from './inTime'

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

// Datei laden; ohne Schlüssel nichts. Wechselt der Schlüssel, gilt bis zum Laden wieder «loading».
function useLoad<T>(key: string | null, load: (key: string) => Promise<T>): Load<T> | null {
  const [res, setRes] = useState<{ key: string; load: Load<T> } | null>(null)
  useEffect(() => {
    if (!key) return
    let alive = true
    load(key)
      .then((data) => alive && setRes({ key, load: { state: 'ready', data } }))
      .catch(() => alive && setRes({ key, load: { state: 'error' } }))
    return () => {
      alive = false
    }
  }, [key, load])
  if (!key) return null
  return res?.key === key ? res.load : { state: 'loading' }
}

// Session beider Räte (Session-Seite); data = null, wenn die Datei fehlt (älterer Datenstand)
export function useSessionBoth(sessionId: string | null): Load<SessionBoth | null> | null {
  return useLoad(sessionId, loadSessionBoth)
}

// Legislatur beider Räte (/de/leg52/); data = null, wenn die Datei fehlt (älterer Datenstand)
export function useLegislatureBoth(legislature: string | null): Load<LegislatureBoth | null> | null {
  return useLoad(legislature, loadLegislatureBoth)
}

const loadBusinessById = (id: string) => loadBusiness(Number(id))

// Geschäft über Räte und Sessionen (Geschäftsseite); data = null, wenn es nicht enthalten ist
export function useBusiness(businessId: string | null): Load<BusinessAcross | null> | null {
  return useLoad(businessId, loadBusinessById)
}

// Session-Stories (Startseite, Session-Seite, Seite eines Stapels); data = null ohne Datei
export function useStories(sessionId: string | null): Load<Stories | null> | null {
  return useLoad(sessionId, loadStories)
}

const loadStandInTime = (id: string) => inTime(loadStand(id))
const loadBusinessInTime = (id: string) => inTime(loadBusinessById(id))

// Stand heute für die Abstimmungsliste einer Session; data = null ohne Datei. Geladen wird sofort, die Frist
// (lib/inTime.ts) läuft erst, wenn der Rest der Seite bereit ist (ready)
export function useStand(sessionId: string | null, ready: boolean): Load<StandFile | null> | null {
  useEffect(() => {
    if (sessionId) void loadStand(sessionId)
  }, [sessionId])
  return useLoad(ready ? sessionId : null, loadStandInTime)
}

// Schale des Geschäfts für «Stand heute» der Abstimmung; data = null auch, wenn sie nicht innert Frist da ist
export function useVoteBusiness(businessId: string | null): Load<BusinessAcross | null> | null {
  return useLoad(businessId, loadBusinessInTime)
}

// Schalen mehrerer Geschäfte (Einordnung und «bisher» der Stories: Anzahl Entwürfe). Bis alle geladen sind,
// fehlen die noch offenen in der Map; ein Fehler gilt als null (die Karte fällt auf die Datei zurück).
export function useBusinesses(ids: readonly number[]): Map<number, BusinessAcross | null> {
  const key = [...new Set(ids)].sort((a, b) => a - b).join(',')
  const [res, setRes] = useState<{ key: string; map: Map<number, BusinessAcross | null> } | null>(null)
  useEffect(() => {
    if (!key) return
    let alive = true
    const list = key.split(',').map(Number)
    Promise.all(list.map((id) => loadBusiness(id).catch(() => null))).then((all) => {
      if (alive) setRes({ key, map: new Map(list.map((id, i) => [id, all[i]])) })
    })
    return () => {
      alive = false
    }
  }, [key])
  return res?.key === key ? res.map : EMPTY
}

const EMPTY = new Map<number, BusinessAcross | null>()
