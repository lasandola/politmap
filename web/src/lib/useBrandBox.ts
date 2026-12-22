import { useEffect } from 'react'

// Ein Verlauf für Kopf und roten Seitenkopf (Tafeln DS*, 16.12.2026; eine Fläche seit 19.12.2026): Der
// Verlauf (--brand) liegt einmal über einer Fläche von --brand-box Höhe, vom oberen Rand bis unter den
// roten Seitenkopf. Gemalt wird er vom Element um den Kopf (data-brand-host, auf der Website #root, in der
// Vorschau der Seitentexte .ed-preview); es scrollt mit der Seite. Der Kopf selbst bleibt durchsichtig und
// klebt darüber, so läuft beim Scrollen das Rot und danach der Inhalt unter der Navigation durch, nie eine
// leere Fläche. Rote Blöcke direkt unter dem Kopf (Auswahlband, Seitenkopf, auch mehrere hintereinander)
// tragen data-brand-top und malen ihren Ausschnitt desselben Verlaufs (--brand-y, styles.css), weil der
// Inhalt darunter eine eigene Fläche hat. Gemessen wird die Höhe des Kopfs samt Statusleiste (--top-h)
// und die Unterkante der roten Blöcke (--brand-box). Ohne roten Seitenkopf reicht die Fläche bis unter
// die Statusleiste. Vor dem ersten Messen (vorgerendertes HTML, nur der Inhalt von #root) malt der Kopf
// selbst, mit den Werten aus styles.css; nach dem ersten Messen steht data-brand-ready auf <html>. Das
// --brand-y der roten Blöcke stammt dann aus dem Vorrendern bei 1280 px; auf schmaleren Fenstern ist der
// Kopf anders hoch, an der Naht bleibt bis zum Messen eine kleine Stufe (bei 390 px gemessen 4 bis 5 von
// 255 je Kanal).

// Für die Navigation (layout/Header.tsx): Unterkante der roten Fläche im Dokument und die Kästen des
// Inhalts darin (Schrift, Karten, Knöpfe, Linien, Grafiken), in Koordinaten des Dokuments. Klares Glas
// mit weisser Schrift trägt nur, solange darunter nichts als Rot liegt; schon weisse Schrift darunter
// drückt den Kontrast unter 4.5:1.
export interface BrandBox {
  left: number
  right: number
  top: number
}
export const brandArea: { bottom: number; boxes: BrandBox[] } = { bottom: 0, boxes: [] }
export const BRAND_AREA_EVENT = 'brandarea'

// Rote Fläche sofort messen, statt erst im nächsten Bild: nach einem Seitenwechsel, bevor er gezeichnet
// wird (layout/Header.tsx, lib/route.ts), und nach dem Setzen der gemerkten Höhe (lib/keep.ts). Der Kopf
// zieht über BRAND_AREA_EVENT im selben Schritt nach.
let measureNow: (() => void) | null = null
export function settleHead() {
  measureNow?.()
}

const visible = (css: string) => {
  if (!css || css === 'transparent') return false
  const n = css.match(/[\d.]+/g)?.map(Number) ?? []
  return n.length < 4 || n[3] > 0.02
}
// Zeichnet das Element selbst etwas: eigene Schrift, Fläche, Linie, Schatten oder Grafik
function paints(el: Element) {
  if (el instanceof SVGSVGElement || el instanceof HTMLImageElement || el instanceof HTMLCanvasElement || el instanceof HTMLInputElement) return true
  for (const n of el.childNodes) if (n.nodeType === Node.TEXT_NODE && n.textContent?.trim()) return true
  const cs = getComputedStyle(el)
  if (cs.visibility === 'hidden') return false
  if (visible(cs.backgroundColor) || cs.backgroundImage !== 'none' || cs.boxShadow !== 'none') return true
  return ['top', 'right', 'bottom', 'left'].some((s) => parseFloat(cs.getPropertyValue(`border-${s}-width`)) > 0 && visible(cs.getPropertyValue(`border-${s}-color`)))
}

export function useBrandBox() {
  useEffect(() => {
    const root = document.documentElement
    let frame = 0
    let marked: HTMLElement[] = []
    let host: HTMLElement | null = null
    const measure = () => {
      if (frame) cancelAnimationFrame(frame)
      frame = 0
      const header = document.querySelector<HTMLElement>('.site-header')
      if (!header) return
      const y = window.scrollY
      // Der Kopf steht oben im Dokument; seine Höhe ist die Oberkante des Inhalts, auch wenn er klebt
      const top = header.getBoundingClientRect().height
      // Rote Blöcke direkt unter dem Kopf, einer an den anderen anschliessend
      const box = header.parentElement
      const blocks = box ? [...box.querySelectorAll<HTMLElement>('.on-brand')].filter((el) => !header.contains(el)) : []
      const chain: { el: HTMLElement; top: number }[] = []
      let edge = top
      for (;;) {
        const next = blocks.find((el) => {
          if (chain.some((c) => c.el.contains(el))) return false
          const r = el.getBoundingClientRect()
          return r.height > 0 && Math.abs(r.top + y - edge) < 2
        })
        if (!next) break
        const r = next.getBoundingClientRect()
        chain.push({ el: next, top: r.top + y })
        edge = r.bottom + y
      }
      for (const el of marked)
        if (!chain.some((c) => c.el === el)) {
          el.removeAttribute('data-brand-top')
          el.style.removeProperty('--brand-y')
        }
      for (const c of chain) {
        if (!c.el.hasAttribute('data-brand-top')) c.el.setAttribute('data-brand-top', '')
        c.el.style.setProperty('--brand-y', `${c.top}px`)
      }
      marked = chain.map((c) => c.el)
      // Inhalt in den roten Blöcken (Grafiken als Ganzes), nur sichtbare Kästen
      const boxes: BrandBox[] = []
      for (const c of chain)
        for (const el of c.el.querySelectorAll(':not(svg *)')) {
          if (!paints(el)) continue
          const r = el.getBoundingClientRect()
          if (r.width > 0 && r.height > 0) boxes.push({ left: r.left, right: r.right, top: r.top + y })
        }
      brandArea.bottom = edge
      brandArea.boxes = boxes
      root.style.setProperty('--top-h', `${top}px`)
      root.style.setProperty('--brand-box', `${edge}px`)
      if (host !== box) {
        host?.removeAttribute('data-brand-host')
        box?.setAttribute('data-brand-host', '')
        host = box
      }
      if (!root.hasAttribute('data-brand-ready')) root.setAttribute('data-brand-ready', '')
      window.dispatchEvent(new Event(BRAND_AREA_EVENT))
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(measure)
    }
    measureNow = measure
    measure()
    const ro = new ResizeObserver(schedule)
    // Änderungen im Kopf (Eingabe in der Suche, Trefferliste, Kapsel) ändern die roten Blöcke nicht; seine
    // Höhe meldet der ResizeObserver. Sonst liefe bei jedem Tastendruck die ganze Suche im Seitenkopf.
    const inHeader = (n: Node) => !!(n instanceof Element ? n : n.parentElement)?.closest('.site-header, .s-panel')
    const mo = new MutationObserver((records) => {
      if (records.some((r) => !inHeader(r.target))) schedule()
    })
    for (const sel of ['.site-header', '.app-body']) {
      const el = document.querySelector(sel)
      if (el) ro.observe(el)
    }
    // Auswahlband und Seitenkopf stehen in der Werkstatt neben .app-body
    const box = document.querySelector('.site-header')?.parentElement
    if (box) mo.observe(box, { childList: true, subtree: true })
    window.addEventListener('resize', schedule)
    return () => {
      if (measureNow === measure) measureNow = null
      if (frame) cancelAnimationFrame(frame)
      ro.disconnect()
      mo.disconnect()
      window.removeEventListener('resize', schedule)
      host?.removeAttribute('data-brand-host')
      root.removeAttribute('data-brand-ready')
    }
  }, [])
}
