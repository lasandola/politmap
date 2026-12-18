import { useEffect, useState } from 'react'
import { loadFreshHead } from '../data/load'
import type { StandHead } from './dataStatus'
import { automated } from './motion'
import { POLL_MS, type Stamp, isNewer, pollTargets } from './standUpdate'

// Abfrage auf neue Daten für die Kapsel Datenstand (Regeln und Takt: lib/standUpdate.ts)

// Gefundene neuere Stände je Datei, über Seitenwechsel innerhalb des Besuchs hinweg: Eine neue Seite
// mit demselben alten Stand zeigt den Hinweis sofort wieder, ohne erneut zu warten
const fresher = new Map<string, Stamp>()

function known(targets: StandHead[]): boolean {
  return targets.some((h) => {
    const f = fresher.get(h.id!)
    return !!f && isNewer(h, f)
  })
}

// true, sobald für einen der gezeigten vorläufigen Stände neuere Daten auf dem Server liegen
export function useStandUpdate(heads: StandHead[]): boolean {
  const targets = pollTargets(heads)
  // Schlüssel aus Datei und gezeigtem Stand: Ändert sich beides nicht, läuft die Abfrage ungestört weiter
  const key = targets.map((h) => `${h.id}@${h.lastVoteAt ?? h.source?.downloadedAt ?? ''}`).join('|')
  const [found, setFound] = useState<string | null>(null)
  useEffect(() => {
    if (!key || automated()) return
    if (known(targets)) return
    // done: Fund gemacht oder abgebaut, danach kein Takt mehr, auch nicht beim Wiedersichtbarwerden.
    // busy: höchstens eine Abfrage zugleich (langsames Netz, Takt und Sichtbarkeit fallen zusammen).
    // Der AbortController bricht beim Abbau (Seitenwechsel) laufende Abrufe ab.
    const ctrl = new AbortController()
    let done = false
    let busy = false
    let timer = 0
    let last = performance.now()
    const stop = () => {
      if (timer) clearInterval(timer)
      timer = 0
    }
    const check = async () => {
      if (done || busy) return
      busy = true
      last = performance.now()
      try {
        for (const h of targets) {
          try {
            const f = await loadFreshHead(h.id!, ctrl.signal)
            if (done) return
            if (f && isNewer(h, f)) {
              fresher.set(h.id!, f)
              done = true
              stop()
              setFound(key)
              return
            }
          } catch {
            // Netz weg, Datei fehlt, Upload läuft, abgebrochen: still bleiben, beim nächsten Takt wieder
            if (done) return
          }
        }
      } finally {
        busy = false
      }
    }
    const start = () => {
      stop()
      if (!done) timer = window.setInterval(check, POLL_MS)
    }
    // Wieder sichtbar nach längerer Pause: gleich nachsehen, dann im Takt weiter
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return stop()
      if (done) return
      if (performance.now() - last >= POLL_MS) void check()
      start()
    }
    if (document.visibilityState === 'visible') start()
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      done = true
      stop()
      ctrl.abort()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps -- targets folgt aus key
  return !!key && (found === key || known(targets))
}
