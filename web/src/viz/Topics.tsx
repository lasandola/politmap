import { Fragment, type ReactNode } from 'react'
import type { SessionReport } from '../data/types'
import { pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { CheckIcon, Option, Options, PopCard, PopPill } from '../layout/Pop'
import { usePop } from '../lib/usePop'
import { type TopicChoice, type TopicField, businessTopics, topicFieldsOf, topicLabel, topicStat } from '../lib/topics'
import { useWidth } from '../lib/useWidth'

// Zeichen der 12 Themenfelder (web/src/icons/topics/, Lucide, ISC-Lizenz). Einfarbig in der
// Textfarbe, nie in Fraktionsfarben, immer mit Text daneben. Einzige Ausnahme: der Teppich nach
// Geschäft, dort steht der Name im Tooltip.
const SVGS = import.meta.glob<string>('../icons/topics/*.svg', { query: '?raw', import: 'default', eager: true })
const ICONS: Record<string, string> = Object.fromEntries(
  Object.entries(SVGS).map(([path, svg]) => [path.replace(/^.*\/(.+)\.svg$/, '$1'), svg.replace(/<!--.*?-->\s*/s, '')]),
)

export function TopicIcon({ id }: { id: string }) {
  const svg = ICONS[id]
  if (!svg) return null
  return <span className="topic-icon" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />
}

type TopicReport = Parameters<typeof businessTopics>[0]

export function TopicPill({ report, id }: { report: TopicReport; id: string }) {
  const { lang } = useI18n()
  return (
    <span className="topic-pill">
      <TopicIcon id={id} />
      <span className="topic-pill-text">{topicLabel(report, id, lang)}</span>
    </span>
  )
}

// Alle Felder eines Geschäfts in fester Reihenfolge, höchstens drei, sonst «+n»
export function TopicPills({ report, businessId, max = 3 }: { report: TopicReport; businessId: number | null | undefined; max?: number }) {
  const { lang, m } = useI18n()
  const ids = businessTopics(report, businessId)
  if (!ids.length) return null
  const rest = ids.slice(max)
  return (
    <span className="topic-pills" role="list" aria-label={m.topics.fieldsLabel}>
      {ids.slice(0, max).map((id) => (
        <span key={id} role="listitem">
          <TopicPill report={report} id={id} />
        </span>
      ))}
      {rest.length > 0 && (
        <span role="listitem" className="topic-more" title={rest.map((id) => topicLabel(report, id, lang)).join(', ')}>
          {`+${rest.length}`}
          <span className="visually-hidden">{`${m.punct.colon}${rest.map((id) => topicLabel(report, id, lang)).join(', ')}`}</span>
        </span>
      )}
    </span>
  )
}

// Nur Zeichen, für den Teppich nach Geschäft: der Name steht im Tooltip und für Screenreader
export function TopicIcons({ report, businessId }: { report: TopicReport; businessId: number | null | undefined }) {
  const { lang } = useI18n()
  const ids = businessTopics(report, businessId)
  if (!ids.length) return null
  return (
    <span className="topic-icons">
      {ids.map((id) => {
        const label = topicLabel(report, id, lang)
        return (
          <span key={id} role="img" aria-label={label} title={label}>
            <TopicIcon id={id} />
          </span>
        )
      })}
    </span>
  )
}

// Themenfilter als Pille mit Karte (Entwurf ZeitraumWahl, 20.12.2026): «Thema · Alle»; gesetzt
// gefüllt mit Zeichen und Namen, × hebt es auf. Die Karte zeigt «Alle Themen» und die Felder als
// Kacheln mit Zeichen, Name und Zahl der Geschäfte; gewählt gefüllt, die Zahl wird zum Häkchen.
// Felder ohne Geschäft fallen weg, ausser sie sind gewählt (z. B. aus einem geteilten Link).
export function TopicPick({ fields, total, topic, onChange, hint }: { fields: TopicChoice[]; total: number | null; topic: string | null; onChange: (id: string | null) => void; hint: string }) {
  const { m } = useI18n()
  const pop = usePop()
  const shown = fields.filter((f) => f.count > 0 || f.id === topic)
  if (!shown.length) return null
  const current = shown.find((f) => f.id === topic) ?? null
  const choose = (id: string | null) => {
    onChange(id)
    pop.close(true)
  }
  const tile = (id: string | null, label: string, n: number | null, icon: ReactNode) => {
    const on = (current?.id ?? null) === id
    return (
      <Option key={id ?? 'all'} selected={on} onSelect={() => choose(id)} className={`pop-tile${on ? ' is-on' : ''}`}>
        {icon}
        <span className="pop-tile-l">{label}</span>
        {on ? (
          <span className="pop-tile-n">
            <CheckIcon />
          </span>
        ) : (
          n != null && (
            <>
              <span className="pop-tile-n" aria-hidden="true">
                {n}
              </span>
              {/* Vorgelesen mit Einheit: «Sozialstaat und Familie, 6 Geschäfte» */}
              <span className="visually-hidden">{`, ${m.topics.businesses(n)}`}</span>
            </>
          )
        )}
      </Option>
    )
  }
  return (
    <div className="pop" ref={pop.rootRef}>
      <PopPill
        pop={pop}
        label={m.scope.topic}
        value={current ? current.label : m.scope.topicAll}
        colon={m.punct.colon}
        active={!!current}
        icon={current ? <TopicIcon id={current.id} /> : undefined}
        onClear={() => onChange(null)}
        clearLabel={m.scope.clearTopic}
      />
      <PopCard pop={pop} title={m.scope.topic} float focusSelected className="pop-card-topics">
        <Options label={m.topics.filterLabel} className="pop-tiles">
          {tile(null, m.topics.all, total, <AllTopicsIcon />)}
          {shown.map((f) => tile(f.id, f.label, f.count, <TopicIcon id={f.id} />))}
        </Options>
        <p className="pop-card-f">{hint}</p>
      </PopCard>
    </div>
  )
}

// Zeichen für «Alle Themen»: vier Felder (eigene Zeichnung)
function AllTopicsIcon() {
  return (
    <span className="topic-icon">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinejoin="round">
        <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" />
        <rect x="13.5" y="3.5" width="7" height="7" rx="1.5" />
        <rect x="3.5" y="13.5" width="7" height="7" rx="1.5" />
        <rect x="13.5" y="13.5" width="7" height="7" rx="1.5" />
      </svg>
    </span>
  )
}

// «Worüber abgestimmt wurde»: pro Themenfeld ein Balken, ein Abschnitt pro Geschäft, Länge gleich
// gezählte Abstimmungen. Felder in der Reihenfolge von topics.yaml (keine Rangfolge), Abschnitte
// innerhalb eines Balkens nach Grösse. Zeigt, wenn ein einziges Geschäft ein Thema füllt.
export function TopicOverview({ report, votesHref }: { report: SessionReport; votesHref: string }) {
  const { lang, m } = useI18n()
  const rows = topicFieldsOf(report).flatMap((f: TopicField) => {
    const s = topicStat(report, f.id)
    return s && s.businesses > 0 ? [{ field: f, stat: s }] : []
  })
  const max = Math.max(1, ...rows.map((r) => r.stat.counted))
  // Geschäfte nur mit nicht gezählten Abstimmungen (fast einstimmig oder Gleichstand): schmaler, gestrichelter Abschnitt am Ende
  // (Konzeptprüfung P1, gleiche Bildsprache wie die nicht gezählten Felder im Teppich).
  const ZERO_W = 10
  const GAP = 2
  const parts = rows.map(({ stat }) => ({
    segs: stat.byBusiness.filter((b) => b.counted > 0).sort((a, b) => b.counted - a.counted || a.businessId - b.businessId),
    zero: stat.byBusiness.filter((b) => b.counted === 0),
  }))
  // Platz für Lücken und gestrichelte Abschnitte, gleich in allen Balken, damit die Längen vergleichbar bleiben
  const reserve = Math.max(0, ...parts.map((p) => Math.max(0, p.segs.length + p.zero.length - 1) * GAP + p.zero.length * ZERO_W))
  // Beschriftung im Abschnitt nur, wenn sie hineinpasst (11 px Inter, rund 6,5 px pro Zeichen)
  const [barRef, barWidth] = useWidth<HTMLDivElement>(500)
  const fits = (text: string, px: number) => text.length * 6.5 + 12 <= px
  const numberOf = (id: number) => report.businesses?.[String(id)]?.number ?? ''
  const titleOf = (id: number) => pick(report.businesses?.[String(id)]?.title, lang)
  return (
    <div className="topic-rows">
      {rows.map(({ field, stat }, ri) => {
        const label = pick(field.label, lang)
        const { segs, zero } = parts[ri]
        const summary = m.topics.rowSummary(stat.businesses, segs.length, stat.counted)
        return (
          <div key={field.id} className="topic-row">
            <Link className="topic-name" href={`${votesHref}?thema=${field.id}`}>
              <TopicIcon id={field.id} />
              {label}
            </Link>
            <div className="topic-bar" ref={ri === 0 ? barRef : undefined} role="img" aria-label={`${label}${m.punct.colon}${summary}`}>
              {segs.map((b, si) => {
                const share = b.counted / max
                const px = share * (barWidth - reserve)
                const num = numberOf(b.businessId)
                const full = `${num} · ${b.counted}`
                // Füllt ein Geschäft mehr als die Hälfte des Felds, steht sein Titel im Abschnitt, nicht nur im Tooltip
                // (Supervision AZ2, auf dem Telefon gibt es keinen Tooltip). Gekürzt mit «…», wenn er nicht ganz passt.
                const titled = si === 0 && b.counted * 2 > stat.counted ? `${full} · ${titleOf(b.businessId)}` : null
                const text = titled && fits(`${full} · ${'x'.repeat(10)}`, px) ? titled : fits(full, px) ? full : fits(num, px) ? num : null
                return (
                  <span
                    key={b.businessId}
                    className="topic-seg"
                    style={{ width: `calc((100% - ${reserve}px) * ${share})` }}
                    title={`${num} ${titleOf(b.businessId)}${m.punct.colon}${m.carpet.votesN(b.counted)}`}
                  >
                    {text && <span className="topic-seg-label">{text}</span>}
                  </span>
                )
              })}
              {zero.map((b) => (
                <span
                  key={b.businessId}
                  className="topic-seg zero"
                  style={{ width: ZERO_W }}
                  title={`${numberOf(b.businessId)} ${titleOf(b.businessId)}${m.punct.colon}${m.topics.zeroTitle}`}
                />
              ))}
            </div>
            <span className="topic-sum">
              {/* Umbruch nur zwischen den Teilen, nicht mitten in «1 gezählte Abstimmung» */}
              {summary.split(' · ').map((part, i, all) => (
                <Fragment key={i}>
                  <span className="topic-sum-part">
                    {part}
                    {i < all.length - 1 ? ' ·' : ''}
                  </span>
                  {i < all.length - 1 ? ' ' : ''}
                </Fragment>
              ))}
            </span>
          </div>
        )
      })}
    </div>
  )
}
