import { type ReactNode, useContext } from 'react'
import { Link } from '../../layout/Link'
import { type PageLinks, PageLinksContext } from './links'

// Kleine Auszeichnung für die Texte der Begleitseiten, ohne HTML im Katalog:
// **fett**, *kursiv*, `Regelschlüssel`, [Text](#anker), [Text](@seite), [Text](mailto:…), [Text](https://…),
// [Text](/datei) für eigene Dateien der Website (relativ zum Basis-Pfad, neuer Tab)
const TOKEN = /\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\*([^*\s][^*]*)\*/g

function rich(text: string, links: PageLinks): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let i = 0
  for (const m of text.matchAll(TOKEN)) {
    const at = m.index ?? 0
    if (at > last) out.push(text.slice(last, at))
    const key = i++
    if (m[1] != null) out.push(<strong key={key}>{m[1]}</strong>)
    else if (m[2] != null) out.push(<code key={key} className="rule-key">{m[2]}</code>)
    else if (m[5] != null) out.push(<em key={key}>{m[5]}</em>)
    else {
      const label = m[3]
      const href = m[4]
      if (href.startsWith('@')) {
        const [page, hash] = href.slice(1).split('#')
        const target = links[page]
        out.push(
          target ? (
            <Link key={key} href={hash ? `${target}#${hash}` : target}>
              {label}
            </Link>
          ) : (
            label
          ),
        )
      } else if (href.startsWith('#') || href.startsWith('mailto:')) {
        out.push(
          <a key={key} href={href}>
            {label}
          </a>,
        )
      } else if (!/^(https:\/\/|\/(?!\/))/.test(href)) {
        // Unbekanntes Ziel (etwa //fremd.example oder javascript:): nur den Text zeigen (Supervision CE1)
        out.push(label)
      } else {
        const own = href.startsWith('/')
        out.push(
          <a key={key} href={own ? `${import.meta.env.BASE_URL}${href.slice(1)}` : href} target="_blank" rel="noopener noreferrer">
            {label}
          </a>,
        )
      }
    }
    last = at + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Rich({ text }: { text: string }) {
  const links = useContext(PageLinksContext)
  return <>{rich(text, links)}</>
}
