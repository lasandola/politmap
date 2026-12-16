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

// Satz mit mehreren gezählten Zahlen (z. B. je Rat): jede Zahl in der Reihenfolge des Satzes wird zum Link,
// gesucht ab dem Ende der vorigen. Zahlen ohne Ziel oder nicht im Satz bleiben Text.
// from: Suche erst ab dieser Stelle (z. B. Beginn des Satzteils eines Rats)
export function NumLinks({ text, links }: { text: string; links: { n: number; href: string | null; from?: number }[] }) {
  const { m } = useI18n()
  const out: React.ReactNode[] = []
  let at = 0
  links.forEach((l, i) => {
    if (!l.href) return
    const pos = findNumber(text, l.n, Math.max(at, l.from ?? 0))
    if (pos < 0) return
    const num = String(l.n)
    out.push(text.slice(at, pos))
    out.push(
      <Link key={i} className="num-link" href={l.href} title={m.rd.filter.toList(l.n)}>
        {num}
      </Link>,
    )
    at = pos + num.length
  })
  out.push(text.slice(at))
  return <>{out}</>
}

// Erste Stelle von n als ganze Zahl (nicht Teil einer längeren Zahl), ab Stelle start
function findNumber(text: string, n: number, start = 0): number {
  const num = String(n)
  let from = start
  for (;;) {
    const at = text.indexOf(num, from)
    if (at < 0) return -1
    const before = text[at - 1]
    const after = text[at + num.length]
    if (!(before && /\d/.test(before)) && !(after && /\d/.test(after))) return at
    from = at + 1
  }
}
