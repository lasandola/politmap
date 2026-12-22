import { type FocusEvent, type PointerEvent, type ReactNode, useContext, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n } from '../i18n'
import { type StandHead, standSummary, standText } from '../lib/dataStatus'
import { zurichDay } from '../lib/schedule'
import { announce } from '../lib/glide'
import { automated } from '../lib/motion'
import { sectionPath, useLocationPath } from '../lib/route'
import { relativeDay } from '../lib/standPoint'
import { useStandUpdate } from '../lib/useStandUpdate'
import { Sep } from './DataStatus'
import { Link } from './Link'
import { StatusIcon, UpdateIcon } from './StatusIcon'
import { StandSlotContext, rememberStand } from './standSlot'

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
// klappt die Kapsel auf Symbol und Zustandswort zu. Überfahren mit der Maus und Tastaturfokus klappen sie
// auf, ein Klick führt zur Seite Daten (21.12.2026). Jedes Aufklappen klappt nach OPEN_MS wieder zu; liegt
// Maus oder Fokus dann noch darauf, erst beim Verlassen (WCAG 1.4.13). Zustand und Frist gelten über Seitenwechsel
// hinweg (darum ausserhalb der Komponente). Vorrendern und Einbettungen (lib/motion.ts, automated): immer
// offen, kein Zeitgeber.
const OPEN_MS = 7000
// Ende der laufenden Offen-Frist (performance.now()); 0: noch nicht begonnen (erster Aufruf des Besuchs)
let openUntil = 0
// Ansage «Neue Daten» nur einmal pro Besuch, nicht nach jedem Seitenwechsel wieder
let updateAnnounced = false

type Hold = 'mouse' | 'focus'
function useFold(): [boolean, (open: boolean) => void, (by: Hold, on: boolean) => void] {
  const [open, setOpen] = useState(() => {
    if (automated()) return true
    if (!openUntil) openUntil = performance.now() + OPEN_MS
    return performance.now() < openUntil
  })
  const held = useRef(new Set<Hold>())
  const due = useRef(false)
  useEffect(() => {
    if (automated() || !open) return
    due.current = false
    const t = window.setTimeout(() => {
      if (held.current.size) due.current = true
      else setOpen(false)
    }, Math.max(0, openUntil - performance.now()))
    return () => clearTimeout(t)
  }, [open])
  const set = (v: boolean) => {
    openUntil = v ? performance.now() + OPEN_MS : -1
    due.current = false
    setOpen(v)
  }
  // Maus oder Fokus auf der Kapsel: abgelaufene Frist wartet, bis beide weg sind
  const hold = (by: Hold, on: boolean) => {
    if (on) held.current.add(by)
    else held.current.delete(by)
    if (!held.current.size && due.current) set(false)
  }
  return [open, set, hold]
}

// Datenstand-Kapsel im Kopf jeder Seite (docs/ui.md, Wortlaut, Entscheid 16.12.2026): ein Wert für alle
// Räte, nie getrennt nach Nationalrat und Ständerat. «Daten vorläufig · Stand 15. Dezember, 13:15 Uhr» (jüngste
// letzte Abstimmung der Räte, ohne lastVoteAt nur der Tag), im Browser «Stand heute, 13:15 Uhr» bzw.
// «gestern»; «Daten vollständig · Stand 2. Oktober 2026». Abrufzeit und Stand je Rat stehen nur im Fuss und
// auf der Seite Daten. Das Vorrendern liest .stand-cap-status und .stand-cap-line für die Beschreibung
// vorläufiger Seiten (scripts/prerender.mjs): beide Klassen und ihr Text bleiben, auch zugeklappt.
// Als Link zur Seite Daten (Herkunft, Abruf je Rat): zugeklappt bleibt der ganze Satz im Baum (nur
// abgeschnitten, styles.css .stand-cap-fold), Leseprogramme hören immer alles. Liegen neuere Daten auf dem
// Server (lib/useStandUpdate.ts), steht neben dem Symbol ein Update-Zeichen, die Kapsel klappt auf, sagt
// «Neue Daten · neu laden», ist dann ein Knopf und lädt beim Klick die Seite neu.
export function StandCapsule({ heads, className }: { heads: StandHead[]; className?: string }) {
  const { lang, m } = useI18n()
  const today = useBrowserToday()
  const update = useStandUpdate(heads)
  const [open, setOpen, hold] = useFold()
  useEffect(() => {
    if (heads.length) rememberStand(heads)
  }, [heads])
  useEffect(() => {
    if (!update || updateAnnounced) return
    updateAnnounced = true
    announce(m.status.updateSaid)
  }, [update, m])
  // Neue Daten machen aus dem Link einen Knopf: Lag der Fokus darauf, bleibt er auf der Kapsel. (React meldet
  // beim Austausch des Elements kein blur, der Merker steht dann noch.)
  const focused = useRef(false)
  const reload = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (update && focused.current) reload.current?.focus({ preventScroll: true })
  }, [update])
  const href = sectionPath(lang, 'data')
  const here = useLocationPath() === href
  if (!heads.length) return null
  const { provisional, point, line } = standSummary(heads, m)
  const rel = provisional && point && today ? relativeDay(point.day, today) : null
  const text = point && rel ? standText(point, m, rel) : line
  const expanded = open || update
  // Maus über der Kapsel: aufklappen, offen solange sie darauf liegt (nur Geräte mit echtem Überfahren)
  const onPointerEnter = (e: PointerEvent) => {
    if (e.pointerType === 'mouse') hold('mouse', true)
    if (!open && e.pointerType === 'mouse' && matchMedia('(hover: hover)').matches) {
      setOpen(true)
    }
  }
  const onPointerLeave = (e: PointerEvent) => {
    if (e.pointerType === 'mouse') hold('mouse', false)
  }
  // Tastatur: der ganze Satz ist zu sehen, solange der Fokus darauf liegt
  const onFocus = (e: FocusEvent) => {
    focused.current = true
    if (!e.currentTarget.matches(':focus-visible')) return
    hold('focus', true)
    if (!open) setOpen(true)
  }
  const onBlur = () => {
    focused.current = false
    hold('focus', false)
  }
  const cls = ['stand-cap', expanded && 'is-open', update && 'has-update', className].filter(Boolean).join(' ')
  const on = { className: cls, onPointerEnter, onPointerLeave, onFocus, onBlur }
  const inner = (
    <>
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
    </>
  )
  return (
    <InStandBar>
      {update ? (
        <button ref={reload} type="button" onClick={() => location.reload()} {...on}>
          {inner}
        </button>
      ) : (
        <Link href={href} title={m.nav.data} aria-current={here ? 'page' : undefined} {...on}>
          {inner}
        </Link>
      )}
    </InStandBar>
  )
}
