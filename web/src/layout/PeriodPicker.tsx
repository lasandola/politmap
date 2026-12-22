import { type ReactNode, useId, useState } from 'react'
import { useI18n } from '../i18n'
import type { Messages } from '../i18n'
import { groupInLegislature } from '../lib/councilTarget'
import { type LegGrid, SEASONS, legSteps, legislatureGrid, periodSessions, sessionSteps } from '../lib/period'
import {
  type CouncilSlug,
  carriedSearch,
  groupPath,
  legBusinessesPath,
  legislaturePagePath,
  navigate,
  reportPath,
  sectionPath,
  sessionBusinessesPath,
  sessionPagePath,
  splitSessionId,
  workshopPath,
} from '../lib/route'
import { zurichDay } from '../lib/schedule'
import { type IndexedSession, sessionTitle } from '../lib/sessions'
import { useCouncilIndex } from '../lib/useCouncilIndex'
import { CheckIcon, Chevron, PopCard } from './Pop'
import { moveByKeys, usePop } from '../lib/usePop'

// Art der Seite: ein Wechsel bleibt auf derselben Art Seite
export type PeriodKind = 'session' | 'report' | 'businesses' | 'votes' | 'workshop' | 'group'

interface Props {
  kind: PeriodKind
  sessions: IndexedSession[] // beide Räte, wie im Index
  scope: string // Session ('5216') oder Legislatur ('leg52')
  // Seiten eines Rats (Ratsseite, Fraktion, Abstimmungen, Werkstatt): nur Sessionen dieses Rats
  council?: CouncilSlug
  group?: string // Fraktionscode klein, nur mit kind='group': Ziel ist dieselbe Fraktion
  // Name der gewählten Session, solange der Index lädt (sonst aus dem Index)
  name?: string
}

// Zeitraum im Kopf aller Seiten mit Session und Legislatur (Entwurf ZeitraumWahl, 20.12.2026):
// Beschriftung «Zeitraum», Umschalter «Session | Legislatur», daneben der Wähler mit dem Namen des
// gewählten Zeitraums und ‹ › zur vorherigen und nächsten ausgewerteten Session (mit Legislatur:
// Legislatur). Der Wähler klappt eine weisse Karte mit dem Raster aus Jahr und Jahreszeit auf; jedes
// Feld ist ein Link auf dieselbe Art Seite. Thema und Darstellung der Adresse bleiben beim Wechsel,
// die Listenfilter nicht (carriedSearch).
// Auch die Werkstatt hat Umschalter und «Ganze Legislatur»: die Legislaturseite eines Rats verlinkt
// die Werkstatt der Legislatur, der Weg zurück zur Legislatur bleibt so im Wähler. Auf der Fraktionsseite
// führt jeder Wechsel zur selben Fraktion.
export function PeriodPicker({ kind, sessions, scope, council, group = '', name: given }: Props) {
  const { lang, m } = useI18n()
  const pop = usePop()
  const labelId = useId()
  const hintId = useId()
  const [hint, setHint] = useState(false)
  // Heute in Zürich für das Etikett «läuft», einmal beim Anlegen
  const [today] = useState(() => zurichDay(new Date()))
  const nrIndex = useCouncilIndex('nr')
  const srIndex = useCouncilIndex('sr')
  const perCouncil = kind === 'report' || kind === 'votes' || kind === 'workshop' || kind === 'group'
  const all = periodSessions(sessions, perCouncil ? (council ?? 'nr') : null)
  // Fraktionsseite: nur Legislaturen, in denen es die Fraktion gibt
  const own = kind === 'group' ? all.filter((s) => groupInLegislature(council === 'sr' ? srIndex : nrIndex, s.legislature, group)) : all
  const isLeg = /^leg\d+$/.test(scope)
  const steps = sessionSteps(own, scope)
  const legNo = isLeg ? Number(scope.slice(3)) : (steps.current?.legislature ?? Math.floor(Number(scope) / 100))
  const evaluated = (c: CouncilSlug, n: number) => !!(c === 'nr' ? nrIndex : srIndex)?.legislatures.find((l) => l.number === n)?.id
  // Gibt es die Legislatur-Variante dieser Seite?
  const legAvailable = (n: number): boolean => {
    if (kind === 'votes') return own.some((s) => s.legislature === n)
    if (perCouncil) return evaluated(council ?? 'nr', n)
    return evaluated('nr', n) || evaluated('sr', n)
  }
  // Mitgenommene Parameter der Adresse (lib/route.ts, carriedSearch: Thema und Darstellung, nicht die
  // Listenfilter); gelesen beim Zeichnen und beim Klick (die Filter schreiben die Adresse ohne neuen
  // Verlaufseintrag)
  const query = (href: string) => {
    if (typeof location === 'undefined') return ''
    const s = carriedSearch(location.pathname, location.search, href)
    return s ? `?${s}` : ''
  }
  const sessionPath = (sc: string) => {
    const c = council ?? 'nr'
    if (kind === 'session') return sessionPagePath(lang, sc)
    if (kind === 'businesses') return sessionBusinessesPath(lang, sc)
    if (kind === 'votes') return sectionPath(lang, 'votes', c, sc)
    if (kind === 'workshop') return workshopPath(lang, c, sc)
    if (kind === 'group') return groupPath(lang, c, sc, group)
    return reportPath(lang, c, sc)
  }
  const legPath = (n: number) => {
    const c = council ?? 'nr'
    if (kind === 'session') return legislaturePagePath(lang, n)
    if (kind === 'businesses') return legBusinessesPath(lang, n)
    if (kind === 'votes') return sectionPath(lang, 'votes', c, `leg${n}`)
    if (kind === 'workshop') return workshopPath(lang, c, `leg${n}`)
    if (kind === 'group') return groupPath(lang, c, `leg${n}`, group)
    return reportPath(lang, c, `leg${n}`)
  }
  const scopeOf = (s: IndexedSession) => splitSessionId(s.id).scope
  const legName = (n: number) => m.scope.legislatureN(n)
  const name = isLeg ? legName(legNo) : steps.current ? sessionTitle(steps.current, lang, m) : (given ?? legName(legNo))

  // ‹ ›: Sessionen, mit gewählter Legislatur die Legislaturen
  const legs = [...new Set(own.map((s) => s.legislature))].filter(legAvailable)
  const ls = legSteps(legs, legNo)
  const prev = isLeg
    ? { href: ls.prev != null ? legPath(ls.prev) : null, label: m.scope.prevLeg(ls.prev != null ? legName(ls.prev) : null) }
    : { href: steps.prev ? sessionPath(scopeOf(steps.prev)) : null, label: m.scope.prevSession(steps.prev ? sessionTitle(steps.prev, lang, m) : null) }
  const next = isLeg
    ? { href: ls.next != null ? legPath(ls.next) : null, label: m.scope.nextLeg(ls.next != null ? legName(ls.next) : null) }
    : { href: steps.next ? sessionPath(scopeOf(steps.next)) : null, label: m.scope.nextSession(steps.next ? sessionTitle(steps.next, lang, m) : null) }

  // Umschalter: «Session» führt von der Legislatur zur neusten Session dieser Legislatur
  const newestInLeg = own.filter((s) => s.legislature === legNo).at(-1)
  const legOk = legAvailable(legNo)
  const grid = legislatureGrid(legNo, own, isLeg ? null : scope, today)
  const older = [...new Set(own.map((s) => s.legislature))].filter((n) => n !== legNo).sort((a, b) => b - a)

  const lock = (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <rect x="2.5" y="5.5" width="7" height="5" rx="1" fill="currentColor" />
      <path d="M4 5.5V4a2 2 0 014 0v1.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  )
  const legHalf = isLeg ? (
    <span className="zr-seg-item is-on" aria-current="page">
      {m.scope.legislature}
    </span>
  ) : legOk ? (
    <PLink className="zr-seg-item" href={legPath(legNo)} query={query}>
      {m.scope.legislature}
    </PLink>
  ) : (
    // Gesperrt: der Hinweis steht auch per Tippen oder Fokus da, nicht nur als title
    <button
      type="button"
      className="zr-seg-item is-locked"
      aria-disabled="true"
      aria-describedby={hintId}
      onClick={() => setHint((x) => !x)}
      onFocus={() => setHint(true)}
      onBlur={() => setHint(false)}
      onMouseEnter={() => setHint(true)}
      onMouseLeave={() => setHint(false)}
    >
      {m.scope.legislature}
      {lock}
    </button>
  )

  return (
    <div className="zr" ref={pop.rootRef}>
      <div className="zr-row" role="group" aria-labelledby={labelId}>
        <span className="zr-label" id={labelId}>
          {m.scope.period}
        </span>
        <div className="zr-ctl">
          <div className="zr-seg-wrap">
            <div className="zr-seg">
              {isLeg ? (
                newestInLeg ? (
                  <PLink className="zr-seg-item" href={sessionPath(scopeOf(newestInLeg))} query={query}>
                    {m.scope.session}
                  </PLink>
                ) : (
                  <span className="zr-seg-item">{m.scope.session}</span>
                )
              ) : (
                <span className="zr-seg-item is-on" aria-current="page">
                  {m.scope.session}
                </span>
              )}
              {legHalf}
            </div>
            {!isLeg && !legOk && (
              <span className="zr-hint" id={hintId} role="tooltip" hidden={!hint}>
                {m.scope.laterHint}
              </span>
            )}
          </div>
          <div className="zr-step">
            <Step href={prev.href} label={prev.label} dir="prev" query={query} />
            <button ref={pop.btnRef} type="button" className="zr-pick" aria-expanded={pop.open} aria-controls={pop.id} onClick={pop.toggle}>
              <svg className="zr-cal" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
                <rect x="2" y="3" width="12" height="11" rx="2" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
              <span className="visually-hidden">{`${m.scope.choose}${m.punct.colon}`}</span>
              <span className="zr-pick-t">{name}</span>
              <Chevron />
            </button>
            <Step href={next.href} label={next.label} dir="next" query={query} />
          </div>
        </div>
      </div>
      <PopCard pop={pop} className="zr-card">
        <div className="zr-card-h">
          <div>
            <p className="zr-card-k">{legName(legNo)}</p>
            <p className="zr-card-t">{legRange(grid, m)}</p>
          </div>
          {legOk ? (
            isLeg ? null : (
              <PLink className="zr-legbtn" href={legPath(legNo)} query={query} onClick={() => pop.close()}>
                {m.scope.wholeLeg}
                <Arrow dir="next" />
              </PLink>
            )
          ) : (
            <span className="zr-legbtn is-locked" aria-disabled="true" title={m.scope.laterHint}>
              {m.scope.wholeLeg}
              {lock}
              <span className="visually-hidden">{` (${m.scope.laterHint})`}</span>
            </span>
          )}
        </div>
        <Grid grid={grid} pathOf={sessionPath} query={query} onPick={() => pop.close()} />
        <p className="zr-legend" aria-hidden="true">
          <span className="zr-sw zr-sw-a" />
          {m.scope.selectable}
          <span className="zr-sw zr-sw-s" />
          {m.scope.chosen}
          <span className="zr-sw zr-sw-f" />
          {m.scope.notEvaluated}
        </p>
        {older.map((n) => (
          <OlderLeg key={n} n={n} own={own} scope={isLeg ? null : scope} today={today} pathOf={sessionPath} query={query} onPick={() => pop.close()} />
        ))}
      </PopCard>
    </div>
  )
}

// Zeitraum der Legislatur als Monate, z. B. «Dez. 2023 bis Sept. 2027»
function legRange(grid: LegGrid<IndexedSession>, m: Messages): string {
  return m.scope.range(`${m.scope.seasonMonth[grid.from.season]} ${grid.from.year}`, `${m.scope.seasonMonth[grid.to.season]} ${grid.to.year}`)
}

// Link mit den mitgenommenen Parametern der aktuellen Adresse: beim Zeichnen gesetzt, beim Klick neu gelesen (die
// Filter schreiben die Adresse ohne neuen Verlaufseintrag)
function PLink({
  href,
  query,
  className,
  onClick,
  children,
  ...rest
}: {
  href: string
  query: (href: string) => string
  className?: string
  onClick?: () => void
  children: ReactNode
  'aria-label'?: string
  'aria-current'?: 'page'
  'data-opt'?: string
}) {
  return (
    <a
      {...rest}
      className={className}
      href={`${href}${query(href)}`}
      onClick={(e) => {
        onClick?.()
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        navigate(`${href}${query(href)}`)
      }}
    >
      {children}
    </a>
  )
}

const Arrow = ({ dir }: { dir: 'prev' | 'next' }) => (
  <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
    <path d={dir === 'prev' ? 'M8.5 3l-4 4 4 4' : 'M5.5 3l4 4-4 4'} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
)

// Runder Knopf ‹ ›; ohne Ziel aus, aber fokussierbar, damit das Label («Nächste Session: noch keine») vorgelesen wird
function Step({ href, label, dir, query }: { href: string | null; label: string; dir: 'prev' | 'next'; query: (href: string) => string }) {
  return href ? (
    <PLink className="zr-ar" href={href} query={query} aria-label={label}>
      <Arrow dir={dir} />
    </PLink>
  ) : (
    <button type="button" className="zr-ar is-off" aria-disabled="true" aria-label={label} title={label}>
      <Arrow dir={dir} />
    </button>
  )
}

interface GridProps {
  grid: LegGrid<IndexedSession>
  pathOf: (scope: string) => string
  query: (href: string) => string
  onPick: () => void
}

// Raster aus Jahr und Jahreszeit als Tabelle: Spalten Frühling bis Winter, Zeilen die Jahre. Jedes
// ausgewertete Feld ist ein Link; die gewählte Session mit Häkchen und «gewählt», die noch nicht
// ausgewerteten hell mit «folgt». Sondersessionen darunter als eigene Zeile.
function Grid({ grid, pathOf, query, onPick }: GridProps) {
  const { lang, m } = useI18n()
  const tag = (t: 'newest' | 'running' | null) =>
    t && (
      <span className={`zr-tag${t === 'running' ? ' is-live' : ''}`} aria-hidden="true">
        {t === 'running' ? m.scope.running : m.scope.newest}
      </span>
    )
  const label = (s: IndexedSession, selected: boolean, t: 'newest' | 'running' | null) =>
    [sessionTitle(s, lang, m), selected ? m.scope.chosen : null, t === 'running' ? m.scope.running : t === 'newest' ? m.scope.newest : null].filter(Boolean).join(', ')
  return (
    <div onKeyDown={moveByKeys}>
      <table className="zr-grid">
        <caption className="visually-hidden">{m.scope.gridLabel(m.scope.legislatureN(grid.legislature))}</caption>
        <thead>
          <tr>
            <td />
            {SEASONS.map((s) => (
              <th key={s} scope="col">
                {m.scope.seasons[s]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {grid.rows.map((row) => (
            <tr key={row.year}>
              <th scope="row">{row.year}</th>
              {row.cells.map((c) => (
                <td key={c.season}>
                  {c.state === 'session' && c.session ? (
                    <PLink
                      className={`zr-c${c.selected ? ' is-sel' : ''}`}
                      href={pathOf(splitSessionId(c.session.id).scope)}
                      query={query}
                      aria-label={label(c.session, c.selected, c.tag)}
                      aria-current={c.selected ? 'page' : undefined}
                      data-opt=""
                      onClick={onPick}
                    >
                      {c.selected ? (
                        <>
                          <CheckIcon />
                          <span>{m.scope.chosen}</span>
                        </>
                      ) : (
                        <span>{m.scope.seasonMonth[c.season]}</span>
                      )}
                      {tag(c.tag)}
                    </PLink>
                  ) : c.state === 'future' ? (
                    <span className="zr-c is-fut">
                      <span aria-hidden="true">{m.scope.follows}</span>
                      <span className="visually-hidden">{`${m.season[c.season](c.year)}${m.punct.colon}${m.scope.notEvaluated}`}</span>
                    </span>
                  ) : c.state === 'missing' ? (
                    <span className="zr-c is-fut">
                      <span aria-hidden="true">{m.scope.seasonMonth[c.season]}</span>
                      <span className="visually-hidden">{`${m.season[c.season](c.year)}${m.punct.colon}${m.scope.notEvaluated}`}</span>
                    </span>
                  ) : null}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {grid.special.length > 0 && (
        <div className="zr-special">
          <span className="zr-special-l">{m.scope.special}</span>
          <ul>
            {grid.special.map((x) => (
              <li key={x.session.id}>
                <PLink
                  className={`zr-chip${x.selected ? ' is-sel' : ''}`}
                  href={pathOf(splitSessionId(x.session.id).scope)}
                  query={query}
                  aria-label={label(x.session, x.selected, x.tag)}
                  aria-current={x.selected ? 'page' : undefined}
                  data-opt=""
                  onClick={onPick}
                >
                  {x.selected && <CheckIcon />}
                  {sessionTitle(x.session, lang, m)}
                  {tag(x.tag)}
                </PLink>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

// Ältere Legislatur als aufklappbare Zeile, nur wenn es sie gibt
function OlderLeg({
  n,
  own,
  scope,
  today,
  pathOf,
  query,
  onPick,
}: {
  n: number
  own: IndexedSession[]
  scope: string | null
  today: string
  pathOf: (scope: string) => string
  query: (href: string) => string
  onPick: () => void
}) {
  const { m } = useI18n()
  const [open, setOpen] = useState(false)
  const id = useId()
  const grid = legislatureGrid(n, own, scope, today)
  return (
    <div className="zr-older">
      <button type="button" className="zr-older-b" aria-expanded={open} aria-controls={id} onClick={() => setOpen((x) => !x)}>
        {m.scope.legislatureLabel(n, m.scope.range(String(grid.years.from), String(grid.years.to)))}
        <Chevron />
      </button>
      <div id={id} hidden={!open}>
        {open && <Grid grid={grid} pathOf={pathOf} query={query} onPick={onPick} />}
      </div>
    </div>
  )
}
