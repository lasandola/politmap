import { type RefObject, useEffect, useMemo, useRef } from 'react'
import type { Group, Patterns, SessionReport, VoteSummary } from '../data/types'
import { listJoin, pick, useI18n } from '../i18n'
import { Link } from '../layout/Link'
import { NewMark } from '../layout/NewMark'
import { NumLink } from '../layout/NumLink'
import { abbrs } from '../lib/groups'
import { majorityName } from '../lib/majorityName'
import { staggerDelays } from '../lib/highlight'
import { motionAllowed, motionEase, motionMs } from '../lib/motion'
import { patternOfVoteIndex } from '../lib/patterns'
import { sectionPath, splitSessionId, votePath } from '../lib/route'
import { useNewVotes } from '../lib/seenVotes'
import { filterSearch } from '../lib/voteFilter'
import { voteInTopic } from '../lib/topics'
import { businessLine, businessRef, chronological } from '../lib/votes'
import { TopicPills } from './Topics'
import { useKept } from '../lib/keep'

interface Props {
  report: SessionReport
  patterns: Patterns | null
  groups: Group[]
  selected: number | null
  topic: string | null
}

// So viele Karten zuerst; eine Session hat oft über hundert Geschäfte
const FIRST = 6

// Geteiltes Element beim Wechsel zur Abstimmung: der Balken der Karte
const shareStack = (a: HTMLAnchorElement) => a.closest('.biz-card')?.querySelector('.rd-stack') ?? null

interface Card {
  key: string
  votes: VoteSummary[]
  counted: number
}

// Entscheide nach Geschäft (Tafel DSRat): eine Karte pro Geschäft mit gezählten Abstimmungen. Themen,
// Anzahl gezählter von allen Abstimmungen (Link zur Liste genau dieser), Nummer, amtlicher Titel unverändert (nur per CSS
// gekürzt, ganzer Titel im Tooltip) und ein Balken: wie oft welches Muster die Mehrheit bildete, in
// den Stufen der Legende darüber; die Anzahlen stehen zusätzlich als Liste für Screenreader.
export function BusinessCards({ report, patterns, groups, selected, topic }: Props) {
  const { lang, m } = useI18n()
  const [all, setAll] = useKept(`more:cards:${report.id}`, false)
  const [restOpen, setRestOpen] = useKept(`more:rest:${report.id}`, false)
  const { council, scope } = splitSessionId(report.id)
  // Abstimmungen seit dem letzten Besuch dieses Rats und dieser Session
  const fresh = useNewVotes(report.id, report.votes)

  const { cards, notCounted } = useMemo(() => {
    const byBusiness = new Map<string, VoteSummary[]>()
    for (const v of chronological(report.votes)) {
      if (v.businessId == null) continue
      const k = String(v.businessId)
      byBusiness.set(k, [...(byBusiness.get(k) ?? []), v])
    }
    const list: Card[] = [...byBusiness.entries()].map(([key, votes]) => ({ key, votes, counted: votes.filter((v) => !v.filtered).length }))
    // Meiste gezählte Abstimmungen zuerst, bei Gleichstand in der Reihenfolge des Rats (Map behält sie)
    const cards = list.filter((c) => c.counted > 0).sort((a, b) => b.counted - a.counted)
    return { cards, notCounted: list.filter((c) => c.counted === 0) }
  }, [report])

  const shown = all ? cards : cards.slice(0, FIRST)
  const grid = useRef<HTMLDivElement>(null)
  useLitStagger(grid, selected)
  const names = (codes: Group['code'][]) => listJoin(abbrs(groups, codes, lang), m)

  return (
    <div className="biz">
      {patterns && patterns.items.length > 0 && (
        <ul className="rd-legend" aria-label={m.cards.legendLabel}>
          {patterns.items.slice(0, 4).map((it, j) => (
            <li key={it.index}>
              <i className={`pat-${j + 1}`} aria-hidden="true" />
              <span>{majorityName(groups, it.majority, lang, m)}</span>
            </li>
          ))}
          <li>
            <i className="pat-rest" aria-hidden="true" />
            {m.cards.legendOther}
          </li>
        </ul>
      )}
      <div className="biz-grid" ref={grid}>
        {shown.map((c) => {
          const first = c.votes[0]
          const b = first.business
          const title = pick(b.title, lang).trim()
          const idx = c.votes.map((v) => patternOfVoteIndex(v))
          const per = (patterns?.items ?? []).map((it, j) => ({ it, j, n: idx.filter((i) => i === it.index).length })).filter((x) => x.n > 0)
          const otherN = c.votes.filter((v, j) => !v.filtered && idx[j] == null).length
          const hit = selected != null ? idx.filter((i) => i === selected).length : c.counted
          const dim = (selected != null && hit === 0) || (!!topic && !voteInTopic(report, first, topic))
          const href = c.counted === 1 ? votePath(lang, council, scope, c.votes.find((v) => !v.filtered)!.id) : `${sectionPath(lang, 'votes', council, scope)}?q=${encodeURIComponent(businessRef(b, lang))}`
          return (
            // id: Sprungziel der Faktenkarte «zum selben Geschäft» im Kopf der Bilanz
            <article key={c.key} id={`biz-${c.key}`} className={`card biz-card rd-biz${dim ? ' dim' : ''}`}>
              <div className="rd-biz-top">
                <TopicPills report={report} businessId={first.businessId} max={2} />
                <span className="rd-small rd-biz-count">
                  {c.votes.some((v) => fresh.has(v.id)) && <NewMark />}
                  {selected != null ? (
                    m.cards.selected(hit, c.counted)
                  ) : (
                    <NumLink text={m.cards.countedOf(c.counted, c.votes.length)} n={c.counted} href={`${sectionPath(lang, 'votes', council, scope)}${filterSearch({ business: Number(c.key), counted: true })}`} />
                  )}
                  {c.votes.some((v) => v.voteType === 'final') && <span className="visually-hidden"> {m.cards.closed}</span>}
                </span>
              </div>
              {b.number && (
                <p className="rd-small rd-biz-meta">
                  <span className="num">{b.number}</span>
                </p>
              )}
              {/* Eine Abstimmung: ihr Balken wächst beim Wechsel zum Musterzeichen der Abstimmung */}
              <Link className="biz-title" href={href} title={title} share={c.counted === 1 ? shareStack : undefined}>
                {title}
              </Link>
              {per.length + otherN > 0 && (
                <>
                  <span className="rd-stack" aria-hidden="true">
                    {per.map(({ it, j, n }) => (
                      <i
                        key={it.index}
                        className={`pat-${j + 1}${selected != null && selected !== it.index ? ' off' : ''}`}
                        style={{ flexGrow: n }}
                        data-pat={it.index}
                        data-t={c.votes.find((_, k) => idx[k] === it.index)?.start}
                      />
                    ))}
                    {otherN > 0 && <i className={`pat-rest${selected != null ? ' off' : ''}`} style={{ flexGrow: otherN }} />}
                  </span>
                  <ul className="visually-hidden">
                    {per.map(({ it, n }) => (
                      <li key={it.index}>{m.cards.patternCount(names(it.majority), n)}</li>
                    ))}
                    {otherN > 0 && <li>{m.cards.other(otherN)}</li>}
                  </ul>
                </>
              )}
            </article>
          )
        })}
      </div>
      {cards.length > FIRST && (
        <button type="button" className="btn btn-secondary show-more" aria-expanded={all} onClick={() => setAll((a) => !a)}>
          {all ? m.cards.showFewer : m.cards.showAllCounted(cards.length)}
        </button>
      )}
      {notCounted.length > 0 && (
        // Nur die Anzahl, Grund und Liste erst beim Aufklappen (Sar, 21.12.2026)
        <details className="note biz-not-counted" open={restOpen} onToggle={(e) => setRestOpen(e.currentTarget.open)}>
          <summary>{m.cards.notCounted(notCounted.length)}</summary>
          <p>{m.cards.notCountedWhy}</p>
          <ul>
            {notCounted.map((c) => (
              <li key={c.key}>{businessLine(c.votes[0].business, lang)}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

// Muster der Rat-Seite (docs/ui.md «Bewegung»): Nach einer neuen Wahl leuchten die Abstimmungen des Musters in den
// Karten in Zeitfolge kurz nacheinander auf (Rahmen per ::after, nur Deckkraft); das Verblassen der
// übrigen macht CSS. Nicht beim Laden, nicht bei reduzierter Bewegung, nicht in automatisierten
// Browsern: dort bleibt nur das Verblassen.
function useLitStagger(grid: RefObject<HTMLDivElement | null>, selected: number | null) {
  const prev = useRef(selected)
  useEffect(() => {
    const was = prev.current
    prev.current = selected
    const el = grid.current
    if (selected == null || selected === was || !el || !motionAllowed()) return
    const marks = [...el.querySelectorAll<HTMLElement>(`.rd-stack i[data-pat="${selected}"]`)]
    const delays = staggerDelays(
      marks.map((x) => x.dataset.t ?? null),
      motionMs('--motion-stagger'),
    )
    const duration = motionMs('--motion-switch')
    const easing = motionEase('--ease-out')
    const anims: Animation[] = []
    marks.forEach((x, i) => {
      const delay = delays[i]
      if (delay == null || typeof x.animate !== 'function') return
      try {
        anims.push(x.animate([{ opacity: 0 }, { opacity: 1, offset: 0.35 }, { opacity: 0 }], { duration, delay, easing, pseudoElement: '::after' }))
      } catch {
        // Ohne Animation von Pseudo-Elementen bleibt es beim Verblassen
      }
    })
    return () => anims.forEach((a) => a.cancel())
  }, [grid, selected])
}
