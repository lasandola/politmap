import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from '../../layout/Link'
import { fitCounts } from '../../lib/stories'

// Liste auf einer Karte fester Höhe (weitere Entscheide, «bisher»): nur ganze Einträge, der Rest als
// «+n weitere» mit Link zur Session (Review R4, 14.12.2026). Erst alle Einträge zeichnen, dann vor dem
// Malen messen, welche ganz in die Bildfläche (.st-fig) passen, und nur diese behalten; bei neuer Grösse
// der Fläche von vorn. Gruppen (Räte) nebeneinander werden je Spalte gekürzt; eine Gruppe ohne sichtbaren
// Eintrag fällt mit ihrem Titel weg.

export interface FitGroup {
  key: string
  label?: ReactNode
  items: { key: string; node: ReactNode }[]
}

// Höhe der Zeile «+n weitere» (Ziel mindestens 24 px, WCAG 2.5.8) mit Abstand
const MORE_PX = 30

export function FitList({
  groups,
  wrapClass,
  listClass,
  more,
  moreAria,
  moreHref,
  tabIndex,
  extra = 0,
  note,
}: {
  groups: FitGroup[]
  wrapClass: string
  listClass: string
  more: (n: number) => string
  moreAria: (n: number) => string
  moreHref: string
  tabIndex?: number
  extra?: number // Einträge, die gar nicht erst gezeigt werden (feste Höchstzahl), zählen zu «weitere»
  note?: ReactNode // Satz vor «weitere» in derselben Zeile (Erklärung der Liste)
}) {
  const ref = useRef<HTMLDivElement>(null)
  const sig = groups.map((g) => `${g.key}:${g.items.map((i) => i.key).join(',')}`).join('|')
  // null: alle zeigen und messen; sonst sichtbare Einträge je Gruppe
  const [fit, setFit] = useState<{ sig: string; counts: number[] } | null>(null)
  const counts = fit && fit.sig === sig ? fit.counts : null

  useLayoutEffect(() => {
    if (counts) return
    const wrap = ref.current
    const box = wrap?.parentElement
    if (!wrap || !box) return
    const rect = box.getBoundingClientRect()
    // Karten im Betrachter sind skaliert: Reserve in Bildschirmpunkten umrechnen
    const scale = box.offsetHeight > 0 ? rect.height / box.offsetHeight : 1
    const bottoms = [...wrap.querySelectorAll<HTMLElement>('[data-fit-group]')].map((g) =>
      [...g.querySelectorAll<HTMLElement>('[data-fit-item]')].map((li) => li.getBoundingClientRect().bottom),
    )
    // Zeile mit Erklärung steht immer: ihren Platz von Anfang an freihalten
    const keep = note ? MORE_PX * scale : 0
    setFit({ sig, counts: fitCounts(bottoms, rect.bottom - keep, MORE_PX * scale) })
  }, [counts, sig, note])

  useEffect(() => {
    const box = ref.current?.parentElement
    if (!box || typeof ResizeObserver === 'undefined') return
    let last = `${box.clientWidth}x${box.clientHeight}`
    const ro = new ResizeObserver(() => {
      const now = `${box.clientWidth}x${box.clientHeight}`
      if (now === last) return
      last = now
      setFit(null)
    })
    ro.observe(box)
    return () => ro.disconnect()
  }, [])

  const total = groups.reduce((n, g) => n + g.items.length, 0)
  const shown = counts ? counts.reduce((n, k) => n + k, 0) : total
  const hidden = total - shown + extra
  return (
    <div ref={ref} className={wrapClass}>
      {groups.map((g, gi) => {
        const k = counts ? counts[gi] : g.items.length
        if (k === 0) return null
        return (
          <div key={g.key} className="st-dgroup" data-fit-group="">
            {g.label}
            <ul className={listClass}>
              {g.items.slice(0, k).map((it) => (
                <li key={it.key} className="st-ditem" data-fit-item="">
                  {it.node}
                </li>
              ))}
            </ul>
          </div>
        )
      })}
      {(hidden > 0 || note) && (
        <p className={`st-dmore${note ? ' st-dmore-note' : ''}`}>
          {note}
          {note && hidden > 0 && ' '}
          {hidden > 0 && (
            <Link href={moreHref} tabIndex={tabIndex}>
              {more(hidden)}
              <span className="visually-hidden">{` ${moreAria(hidden)}`}</span>
            </Link>
          )}
        </p>
      )}
    </div>
  )
}
