import { useI18n } from '../i18n'
import { Link } from './Link'

// Satz mit einer gezählten Zahl, die zur Liste genau dieser Abstimmungen führt: Die erste Stelle von n
// im Satz wird zum Link (Ziel mit Filter aus lib/voteFilter.ts). Ohne Ziel oder ohne die Zahl im Satz
// bleibt der Satz Text.
export function NumLink({ text, n, href, strong = false }: { text: string; n: number; href: string | null; strong?: boolean }) {
  const { m } = useI18n()
  const at = href ? findNumber(text, n) : -1
  if (!href || at < 0) return <>{text}</>
  const num = String(n)
  const link = (
    <Link className="num-link" href={href} title={m.rd.filter.toList(n)}>
      {num}
    </Link>
  )
  return (
    <>
      {text.slice(0, at)}
      {strong ? <strong>{link}</strong> : link}
      {text.slice(at + num.length)}
    </>
  )
}

// Erste Stelle von n als ganze Zahl (nicht Teil einer längeren Zahl)
function findNumber(text: string, n: number): number {
  const num = String(n)
  let from = 0
  for (;;) {
    const at = text.indexOf(num, from)
    if (at < 0) return -1
    const before = text[at - 1]
    const after = text[at + num.length]
    if (!(before && /\d/.test(before)) && !(after && /\d/.test(after))) return at
    from = at + 1
  }
}
