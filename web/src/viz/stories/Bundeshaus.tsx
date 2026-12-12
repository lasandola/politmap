import { useId } from 'react'
import raw from '../../icons/bundeshaus.svg?raw'

// Bundeshaus als Strichzeichnung (eigene Zeichnung, Gestaltung Runde 4, 12.12.2026): dekorativ, ohne
// Text für Screenreader, Farbe aus currentColor, Strichstärke über --bh-sw (styles.css). Die Datei in
// web/src/icons/ bleibt unverändert; hier nur der Inhalt ohne Metadaten. Die Masken tragen ids
// (bh-vorne, bh-figur): pro Zeichnung eindeutig gemacht, weil Einstieg und Karten mehrere auf einer Seite zeigen.
const viewBox = /viewBox="([^"]+)"/.exec(raw)?.[1] ?? '0 0 1200 1000'
const inner = raw
  .replace(/^[\s\S]*?<svg[^>]*>/, '')
  .replace(/<\/svg>\s*$/, '')
  .replace(/<metadata>[\s\S]*?<\/metadata>/g, '')

export function Bundeshaus({ className }: { className?: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')
  const html = inner.replace(/bh-(vorne|figur)/g, `bh-$1-${uid}`)
  return (
    <svg
      className={`bundeshaus${className ? ` ${className}` : ''}`}
      viewBox={viewBox}
      aria-hidden="true"
      focusable="false"
      preserveAspectRatio="xMidYMax meet"
      dangerouslySetInnerHTML={{ __html: html }}
    />
  )
}
