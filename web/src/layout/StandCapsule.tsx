import { type PointerEvent, type ReactNode, useContext, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n } from '../i18n'
import { type StandHead, standSummary, standText } from '../lib/dataStatus'
import { zurichDay } from '../lib/schedule'
import { announce } from '../lib/glide'
import { automated } from '../lib/motion'
import { relativeDay } from '../lib/standPoint'
import { useStandUpdate } from '../lib/useStandUpdate'
import { Sep } from './DataStatus'
import { StatusIcon, UpdateIcon } from './StatusIcon'
import { StandSlotContext } from './standSlot'

export type { StandHead }

// Statusleiste im Kopf (Tafeln DS*, 16.12.2026; klebt mit der Navigation seit 17.12.2026): Die Seiten
// bestimmen den Datenstand, gezeigt wird er auf jeder Seite am selben Ort, als Glas-Kapsel unter der
// Navigation (layout/Header.tsx, .stand-bar). Die Seiten geben ihn wie bisher als <StandCapsule> ab; er
// erscheint über ein Portal in der Leiste.

export function InStandBar({ children }: { children: ReactNode }) {
  const slot = useContext(StandSlotContext)
  return slot ? createPortal(children, slot) : null
}

// Zürcher Kalendertag im Browser, erst nach dem Laden: Der erste Render und das Vorrendern (Playwright,
// navigator.webdriver) zeigen immer das absolute Datum, damit die gespeicherte Fassung ohne Browser-Uhr
// stimmt und Beschreibung und Kapsel gleich lauten. Wird die Seite wieder sichtbar (Tab über Nacht
// offen), neu bestimmen, damit «heute» nicht zu «gestern» veraltet.
function useBrowserToday(): string | null {
  const [today, setToday] = useState<string | null>(null)
  useEffect(() => {
    if (navigator.webdriver) return
    const update = () => setToday(zurichDay(new Date()))
    const onVisible = () => document.visibilityState === 'visible' && update()
    update()
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [])
  return today
}

// Zuklappen (Entscheid 17.12.2026, geändert 19.12.2026): Nach dem Laden steht der ganze Satz, nach OPEN_MS
// klappt die Kapsel auf Symbol und Zustandswort zu. Überfahren mit der Maus klappt sie auf, Tippen oder
// Klicken schaltet um. Jedes Aufklappen klappt nach OPEN_MS wieder zu, auch von Hand geöffnet; liegt die
// Maus dann noch darauf, erst beim Verlassen (WCAG 1.4.13). Zustand und Frist gelten über Seitenwechsel
// hinweg (darum ausserhalb der Komponente). Vorrendern und Einbettungen (lib/motion.ts, automated): immer
// offen, kein Zeitgeber.
const OPEN_MS = 7000
// Ende der laufenden Offen-Frist (performance.now()); 0: noch nicht begonnen (erster Aufruf des Besuchs)
let openUntil = 0
// Klick kurz nach dem Aufklappen durch Überfahren: Die Maus kam, um zu klicken, nicht um zuzuklappen.
// Er lässt die Kapsel offen; erst ein späterer Klick schaltet um.
const HOVER_GRACE_MS = 600
let hoverOpenedAt = 0
// Ansage «Neue Daten» nur einmal pro Besuch, nicht nach jedem Seitenwechsel wieder
let updateAnnounced = false

function useFold(): [boolean, (open: boolean) => void, (over: boolean) => void] {
  const [open, setOpen] = useState(() => {
    if (automated()) return true
    if (!openUntil) openUntil = performance.now() + OPEN_MS
    return performance.now() < openUntil
  })
  const over = useRef(false)
  const due = useRef(false)
  useEffect(() => {
    if (automated() || !open) return
    due.current = false
    const t = window.setTimeout(() => {
      if (over.current) due.current = true
      else setOpen(false)
    }, Math.max(0, openUntil - performance.now()))
    return () => clearTimeout(t)
  }, [open])
  const set = (v: boolean) => {
    openUntil = v ? performance.now() + OPEN_MS : -1
    due.current = false
    setOpen(v)
  }
  // Maus auf der Kapsel: abgelaufene Frist wartet, bis sie geht
  const hover = (v: boolean) => {
    over.current = v
    if (!v && due.current) set(false)
  }
  return [open, set, hover]
}

// Datenstand-Kapsel im Kopf jeder Seite (docs/ui.md, Wortlaut, Entscheid 16.12.2026): ein Wert für alle
// Räte, nie getrennt nach Nationalrat und Ständerat. «Daten vorläufig · Stand 15. Dezember, 13:15 Uhr» (jüngste
// letzte Abstimmung der Räte, ohne lastVoteAt nur der Tag), im Browser «Stand heute, 13:15 Uhr» bzw.
// «gestern»; «Daten vollständig · Stand 2. Oktober 2026». Abrufzeit und Stand je Rat stehen nur im Fuss und
// auf der Seite Daten. Das Vorrendern liest .stand-cap-status und .stand-cap-line für die Beschreibung
// vorläufiger Seiten (scripts/prerender.mjs): beide Klassen und ihr Text bleiben, auch zugeklappt.
// Als Knopf: zugeklappt bleibt der ganze Satz im Baum (nur abgeschnitten, styles.css .stand-cap-fold),
// Leseprogramme hören immer alles. Liegen neuere Daten auf dem Server (lib/useStandUpdate.ts), steht neben
// dem Symbol ein Update-Zeichen, die Kapsel klappt auf, sagt «Neue Daten · neu laden» und lädt beim
// Klick die Seite neu.
export function StandCapsule({ heads, className }: { heads: StandHead[]; className?: string }) {
  const { m } = useI18n()
  const today = useBrowserToday()
  const update = useStandUpdate(heads)
  const [open, setOpen, setHover] = useFold()
  useEffect(() => {
    if (!update || updateAnnounced) return
    updateAnnounced = true
    announce(m.status.updateSaid)
  }, [update, m])
  if (!heads.length) return null
  const { provisional, point, line } = standSummary(heads, m)
  const rel = provisional && point && today ? relativeDay(point.day, today) : null
  const text = point && rel ? standText(point, m, rel) : line
  const expanded = open || update
  // Maus über der Kapsel: aufklappen, offen solange sie darauf liegt (nur Geräte mit echtem Überfahren)
  const onPointerEnter = (e: PointerEvent) => {
    if (e.pointerType === 'mouse') setHover(true)
    if (!open && e.pointerType === 'mouse' && matchMedia('(hover: hover)').matches) {
      hoverOpenedAt = performance.now()
      setOpen(true)
    }
  }
  const onPointerLeave = (e: PointerEvent) => {
    if (e.pointerType === 'mouse') setHover(false)
  }
  const onClick = () => {
    if (update) return location.reload()
    const justHovered = open && hoverOpenedAt && performance.now() - hoverOpenedAt < HOVER_GRACE_MS
    hoverOpenedAt = 0
    if (!justHovered) setOpen(!open)
  }
  const cls = ['stand-cap', expanded && 'is-open', update && 'has-update', className].filter(Boolean).join(' ')
  return (
    <InStandBar>
      <button type="button" className={cls} aria-expanded={update ? undefined : expanded} onClick={onClick} onPointerEnter={onPointerEnter} onPointerLeave={onPointerLeave}>
        <StatusIcon provisional={provisional} />
        {update && <UpdateIcon />}
        <span className="stand-cap-text">
          <span className="stand-cap-status">{provisional ? m.status.dataProvisional : m.status.dataFinal}</span>
          {text && (
            <span className="stand-cap-fold stand-cap-fold-line">
              <span>
                <Sep />
                <span className="stand-cap-line">
                  {point ? <time dateTime={point.time ? `${point.day}T${point.time}` : point.day}>{text}</time> : text}
                </span>
              </span>
            </span>
          )}
          {update && (
            <span className="stand-cap-fold stand-cap-fold-new">
              <span>
                <Sep />
                <span className="stand-cap-new">
                  {m.status.update}
                  {/* Sehr schmal nur «Neue Daten» sichtbar, vorgelesen wird alles (styles.css) */}
                  <span className="stand-cap-reload">
                    <Sep />
                    {m.status.reload}
                  </span>
                </span>
              </span>
            </span>
          )}
        </span>
      </button>
    </InStandBar>
  )
}
