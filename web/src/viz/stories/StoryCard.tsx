import { type ReactNode, useState } from 'react'
import type { CouncilKey, GroupCode, Stories, StoryCard, StoryPatternCouncil, StoryStack, StoryVote } from '../../data/types'
import { formatDay, listJoin, pct, pick, useI18n, voteSubline } from '../../i18n'
import type { Messages } from '../../i18n'
import { Link } from '../../layout/Link'
import { COUNCILS } from '../../lib/combined'
import { sessionPagePath, votePath } from '../../lib/route'
import { sessionTitle } from '../../lib/sessions'
import { bandMax, cardCouncils, cardSplit, cardTone, patternVerdict, patternWord, voteDiff, voteVerdict, votesVerdict } from '../../lib/stories'
import { PlayPauseButton } from '../PlayPauseButton'
import { TopicIcon } from '../Topics'
import { LazyBundeshaus } from './lazy'
import { KeyMark, StoryBand, StoryBars, StoryBoxes, StoryHall, TopicBothFigure } from './figures'
import { boxLayout, councilSeats, dayShort, fetchedLine, voteSeats } from './helpers'

// Eine Karte der Session-Stories (Tafeln StoriesTag, StoriesFarben, StoriesQuer; Runde 4, 12.12.2026).
// Kopf: Fortschritt (nur im Betrachter), Rat und Tag, Anhalten und Schliessen. Darunter Kicker, Titel aus
// fester Vorlage, höchstens eine grosse Zahl und ein Bild, das die Aussage trägt. Fuss: Link und Quelle
// mit Abrufzeit («Vorläufig» nur bei vorläufigen Daten). Fläche nach Kartentyp (lib/stories.ts, cardTone).

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

export interface CardContext {
  stories: Stories
  stack: StoryStack
  done: boolean // Session vorbei: keine «bisher»-Wörter
  today: string // heute in Zürich (JJJJ-MM-TT): vergangener Tag in der Vergangenheitsform
}

export interface CardControls {
  index: number
  count: number
  active: boolean
  playing: boolean
  held?: boolean // Maus oder Fokus auf der Karte: Füllen ruht, «läuft» bleibt
  reduced: boolean // «Bewegung reduzieren»: kein Weiterblättern, kein Anhalten-Knopf, kein Füllen
  onEnded: () => void
  onToggle: () => void
  onClose: () => void
  onPrev: () => void
  onNext: () => void
  footArrows: boolean
}

function abbrOf(stories: Stories, council: CouncilKey, code: GroupCode, lang: 'de' | 'fr' | 'it'): string {
  const g = stories.councils[council]?.seats.groups.find((x) => x.code === code)
  return g ? pick(g.abbr, lang) : code
}

function pctNum(share: number): string {
  return String(Math.round(share * 100))
}

// heading: h2 auf der Seite eines Stapels (Karten direkt unter h1), sonst h3 (unter dem Einstieg)
export function StoryCardView({
  card,
  ctx,
  quer,
  controls,
  heading: Heading = 'h3',
}: {
  card: StoryCard
  ctx: CardContext
  quer: boolean
  controls?: CardControls
  heading?: 'h2' | 'h3'
}) {
  const { lang, m } = useI18n()
  const { stories, stack, done, today } = ctx
  const tone = cardTone(card)
  const councils = cardCouncils(card)
  const sofar = card.scope === 'sofar'
  const day = dayShort(stack.date, m)
  const headCouncil = councils.length > 1 ? m.stories.both : councils.length ? m.council[COUNCIL[councils[0]]] : m.stories.both
  const fetched = fetchedLine(stories, councils.length ? councils : COUNCILS.filter((c) => stories.councils[c]), m)
  const sessionHref = sessionPagePath(lang, stories.sessionId)
  const body = cardBody(card, { stories, stack, done, today, lang, m, sofar })
  const split = quer && cardSplit(card)
  const c = controls
  const dark = tone === 'overview' || tone === 'topic' || tone === 'result'

  return (
    <article
      className={`st-card tone-${tone}${dark ? ' st-dark' : ''}${quer ? ' st-quer' : ' st-hoch'}${split ? ' st-split' : ''} st-type-${card.type}`}
      lang={lang}
    >
      {card.type === 'overview' && <LazyBundeshaus className="st-bh" />}
      <header className="st-top">
        {c && (
          // Fortschritt nur als Bild: blättern über Pfeile, Tasten, Wischen und Tippen; die Stelle sagt die Ansage
          <div className="st-segs" aria-hidden="true">
            {Array.from({ length: c.count }, (_, i) => (
              <span key={i} className="st-seg">
                {i < c.index && <span className="st-seg-fill" />}
                {i === c.index &&
                  (c.active && !c.reduced ? (
                    <span key={`run-${c.index}`} className={`st-seg-fill run${c.playing && !c.held ? '' : ' paused'}`} onAnimationEnd={c.onEnded} />
                  ) : (
                    <span className="st-seg-fill" />
                  ))}
              </span>
            ))}
          </div>
        )}
        <div className="st-headrow">
          <p className="st-head">
            <strong>{headCouncil}</strong>
            {' · '}
            {sofar ? m.stories.until(day) : day}
          </p>
          {c && (
            <div className="st-btns">
              {!c.reduced && (
                <PlayPauseButton playing={c.playing} onClick={c.onToggle} className="st-btn" labels={{ play: m.stories.play, pause: m.stories.pause }} />
              )}
              <button type="button" className="st-btn st-close" onClick={c.onClose} aria-label={m.stories.close} title={m.stories.close}>
                <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
                  <path d="M3 3l10 10M13 3L3 13" />
                </svg>
              </button>
            </div>
          )}
        </div>
      </header>
      <div className="st-body">
        <div className="st-text">
          {sofar ? (
            <p className="st-capsule">
              <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false">
                <circle cx="8" cy="8" r="6.2" />
                <path d="M8 4.6V8l2.4 1.6" />
              </svg>
              {m.stories.sofar(done)}
            </p>
          ) : (
            body.kicker && <p className="st-kick">{body.kicker}</p>
          )}
          <Heading className="st-title">{body.title}</Heading>
          {body.sub && <p className="st-sub">{body.sub}</p>}
          {body.big}
          {split && body.note}
          {split && body.key}
        </div>
        <div className="st-fig">{body.figure}</div>
        {!split && body.note}
        {!split && body.key}
      </div>
      <footer className="st-foot">
        <div className="st-foot-row">
          {c?.footArrows && (
            <button type="button" className="st-arrow prev" onClick={c.onPrev} disabled={c.index === 0} aria-label={m.stories.prev}>
              <Chevron dir={-1} />
            </button>
          )}
          <Link className="st-link" href={body.href ?? sessionHref} tabIndex={c && !c.active ? -1 : undefined}>
            {body.linkText ?? m.stories.toSession}
            {' →'}
          </Link>
          {c?.footArrows && (
            <button type="button" className="st-arrow next" onClick={c.onNext} disabled={c.index === c.count - 1} aria-label={m.stories.next}>
              <Chevron dir={1} />
            </button>
          )}
        </div>
        {fetched && <p className="st-src">{m.stories.source(stories.status === 'provisional', fetched)}</p>}
      </footer>
    </article>
  )
}

export function Chevron({ dir }: { dir: 1 | -1 }) {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
      <path d={dir === 1 ? 'M6 3l5 5-5 5' : 'M10 3L5 8l5 5'} />
    </svg>
  )
}

interface Body {
  kicker?: string
  title: string
  sub?: string
  big?: ReactNode
  figure: ReactNode
  note?: ReactNode
  key?: ReactNode
  href?: string
  linkText?: string
}

interface BodyCtx {
  stories: Stories
  stack: StoryStack
  done: boolean
  today: string
  lang: 'de' | 'fr' | 'it'
  m: Messages
  sofar: boolean
}

function cardBody(card: StoryCard, x: BodyCtx): Body {
  const { stories, lang, m, sofar, done } = x
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  switch (card.type) {
    case 'overview': {
      const past = done
      const sitting = COUNCILS.filter((c) => card.councils[c]?.sitting)
      return {
        kicker: sessionTitle(stories, lang, m),
        title: m.stories.overview(past),
        sub: m.stories.overviewLine(sofar, card.sittingDay, card.week, card.weeks, formatDay(stories.end, m)),
        figure: (
          <div className="st-halls">
            {COUNCILS.flatMap((c) => {
              const sc = stories.councils[c]
              if (!sc || !card.councils[c]) return []
              const on = card.councils[c]?.sitting !== false
              const parts = sc.seats.groups.map((g) => `${pick(g.abbr, lang)} ${g.seats}`).join(', ')
              return [
                <div key={c} className="st-hall-block">
                  <p className="st-hall-head">
                    {on ? m.stories.seats(name(c), sc.seats.total) : name(c)}
                    {!on && <span className="st-off">{m.stories.notSitting(sofar || x.stack.date < x.today)}</span>}
                  </p>
                  {/* Sar, 12.12.2026: einfach, ohne Kürzel und Legende; Sitze ohne Fraktion grau am Ende des Bogens */}
                  <StoryHall
                    seats={[...councilSeats(sc), ...Array.from({ length: sc.seats.other }, () => ({ code: null, mark: 'fill' as const }))]}
                    labels={[]}
                    front={[]}
                    showLabels={false}
                    arcAll
                    dim={!on}
                    label={m.stories.hallAria(name(c), sc.seats.total, parts, sc.seats.other)}
                  />
                </div>,
              ]
            })}
          </div>
        ),
        note: sitting.length ? (
          <p className="visually-hidden">
            {m.stories.overviewSentence(sofar ? formatDay(x.stack.date, m) : weekdayDay(x.stack.date, m), sitting.map(name), past || x.stack.date < x.today)}
          </p>
        ) : undefined,
      }
    }
    case 'topics': {
      const rows = COUNCILS.flatMap((c) => (card.councils[c]?.length ? [{ c, ids: card.councils[c]! }] : []))
      const one = rows.length === 1
      const label = (id: string) => pick(stories.topicFields.find((f) => f.id === id)?.label, lang) || id
      return {
        kicker: m.stories.kick.topics,
        title: m.stories.topics(sofar, done),
        figure: (
          <div className={`st-topics${one ? ' one' : ''}`}>
            {rows.map(({ c, ids }) => (
              <TopicRow key={c} council={name(c)} ids={ids} size={one ? 6 : 4} label={label} />
            ))}
          </div>
        ),
      }
    }
    case 'topicBoth': {
      const topic = pick(stories.topicFields.find((f) => f.id === card.field)?.label, lang) || card.field
      const cs = COUNCILS.flatMap((c) =>
        card.councils[c] != null ? [{ key: c, name: name(c), total: stories.councils[c]?.seats.total ?? 0, sub: m.stories.businesses(card.councils[c]!) }] : [],
      )
      return {
        kicker: m.stories.kick.topics,
        title: m.stories.topicBoth(topic),
        figure: (
          <div className="st-topicboth-wrap">
            <span className="st-topic-c big" aria-hidden="true">
              <TopicIcon id={card.field} />
            </span>
            <TopicBothFigure councils={cs} label={m.stories.topicBothAria(topic, cs.map((c) => `${c.name} ${c.sub}`).join(', '))} />
          </div>
        ),
      }
    }
    case 'votes': {
      const v = votesVerdict(card)
      const word = (n: number) => m.stories.word(n)
      const title =
        v.k === 'businesses'
          ? m.stories.votesBusinesses(
              m.stories.inCouncil[COUNCIL[v.councils[0].council]],
              word(v.councils[0].n),
              m.stories.inCouncil[COUNCIL[v.councils[1].council]],
              word(v.councils[1].n),
              v.councils[0].n === 1,
            )
          : v.councils.length === 2
            ? m.stories.votesTwo(v.councils[0].n, v.councils[1].n)
            : m.stories.votesOne(v.councils[0]?.n ?? 0, v.councils[0] ? m.stories.inCouncil[COUNCIL[v.councils[0].council]] : '')
      const fields = COUNCILS.flatMap((c) => (card.councils[c] ? [{ c, ...card.councils[c]! }] : []))
      const lay = boxLayout(fields)
      return {
        kicker: m.stories.kick.votes(sofar, done),
        title,
        figure: (
          <div className="st-votes">
            {fields.map((f, i) => (
              <div key={f.c} className="st-votes-col">
                <p className="st-label">{name(f.c)}</p>
                <p className="st-big st-big-votes num">{f.votes}</p>
                <p className="st-unit">{m.stories.votesUnit(f.votes)}</p>
                <StoryBoxes cells={lay.cells[i]} cols={lay.cols} rows={lay.rows} label={m.stories.boxAria(name(f.c), f.votes, f.businesses)} />
              </div>
            ))}
          </div>
        ),
        key: (
          <p className="st-key">
            <span className="st-key-box" aria-hidden="true" />
            {m.stories.boxKey}
          </p>
        ),
      }
    }
    case 'onlyVote':
    case 'closest':
    case 'overallVote': {
      const vote = card.vote
      const c = card.council
      const abbr = (code: GroupCode) => abbrOf(stories, c, code, lang)
      const outcome = m.stories.outcome[vote.result.outcome]
      const title = card.type === 'closest' ? diffTitle(vote, m) : verdictTitle(vote, abbr, m)
      const kicker =
        card.type === 'closest'
          ? m.stories.kick.closest(sofar, done)
          : card.type === 'onlyVote'
            ? m.stories.kick.onlyVote
            : vote.voteType === 'final'
              ? m.stories.kick.overallVote.final
              : m.stories.kick.overallVote.overall
      const groupList = (key: 'yes' | 'no') =>
        vote.groups
          .filter((g) => g[key] > 0)
          .map((g) => `${abbr(g.group)} ${g[key]}`)
          .join(', ')
      const figure =
        card.type === 'overallVote' ? (
          <div className="st-vote-hall">
            <StoryHall
              seats={voteSeats(vote)}
              labels={vote.groups.map((g) => ({ code: g.group, text: abbr(g.group) }))}
              front={[
                { mark: 'other', n: vote.seatsWithoutGroup, text: m.stories.other },
                { mark: 'president', n: vote.result.president, text: m.stories.president },
              ]}
              label={m.stories.hemiAria(
                name(c),
                vote.groups.map((g) => m.stories.groupVotes(abbr(g.group), g.yes, g.no, g.abstain, g.absent)).join(m.punct.semicolon),
                vote.seatsWithoutGroup,
                vote.result.president,
              )}
            />
          </div>
        ) : (
          <StoryBars
            vote={vote}
            abbr={abbr}
            labels={{ yes: m.stories.yes, no: m.stories.no, half: m.stories.half }}
            label={m.stories.barsAria(
              `${vote.groups.reduce((a, g) => a + g.yes, 0)} (${groupList('yes')})`,
              `${vote.groups.reduce((a, g) => a + g.no, 0)} (${groupList('no')})`,
              m.stories.outcomeTitle[vote.result.outcome],
              vote.groupSumsMatch ? String((vote.result.yes + vote.result.no) / 2) : null,
            )}
          />
        )
      const hasAbstain = vote.groups.some((g) => g.abstain > 0)
      const key =
        card.type === 'overallVote' ? (
          <p className="st-key">
            <KeyMark mark="fill" />
            {m.stories.yes}
            <KeyMark mark="ring" />
            {m.stories.no}
            {hasAbstain && (
              <>
                <KeyMark mark="small" />
                {m.stories.abstain}
              </>
            )}
            <KeyMark mark="dash" />
            {m.stories.absent}
          </p>
        ) : !vote.groupSumsMatch ? (
          <p className="st-key">{m.stories.groupsOnly(vote.groups.reduce((a, g) => a + g.yes, 0), vote.groups.reduce((a, g) => a + g.no, 0))}</p>
        ) : undefined
      const full = pick(vote.title, lang)
      // Ohne Gegenstand (subject): er nennt teils Ratsmitglieder und kommt oft nur deutsch. Nummer, amtlicher
      // Titel und Entwurf; den Gegenstand zeigt die Seite der Abstimmung (Link im Fuss)
      const subline = voteSubline(vote.draft ?? undefined, '', lang, m)
      return {
        kicker,
        title,
        big: (
          <>
            <p className="st-big num">
              <span aria-hidden="true">
                {vote.result.yes}
                <span className="st-colon">{m.stories.scoreSep}</span>
                {vote.result.no}
              </span>
              <span className="visually-hidden">{m.stories.scoreAria(vote.result.yes, vote.result.no, outcome)}</span>
            </p>
            <p className="st-score-sub">{m.stories.scoreSub(outcome)}</p>
          </>
        ),
        figure,
        key,
        note: (
          <div className="st-note">
            <p className="st-biz">
              {[vote.number, full].filter(Boolean).join(' ')}
            </p>
            {subline && (
              <p className="st-line st-line-2" title={subline}>
                {subline}
              </p>
            )}
          </div>
        ),
        href: votePath(lang, c, String(stories.sessionId), vote.id),
        linkText: m.stories.toVote,
      }
    }
    case 'pattern': {
      const v = patternVerdict(card)
      const title =
        v.k === 'record'
          ? m.stories.pattern.record(v.council === 'both' ? null : name(v.council), v.dir, v.basis)
          : v.k === 'within'
            ? m.stories.pattern.within(v.council === 'both' ? null : name(v.council), done)
            : m.stories.pattern.plain(done)
      const rows = COUNCILS.flatMap((c) => (card.councils[c]?.top && stories.councils[c] ? [{ c, p: card.councils[c]! }] : []))
      const domain = bandMax(rows.flatMap(({ p }) => (p.top?.scale ? [p.top.scale.value, p.top.scale.max] : [])))
      return {
        kicker: m.stories.kick.pattern,
        title,
        sub: m.stories.pattern.sub,
        figure: (
          <div className="st-pattern">
            {rows.map(({ c, p }) => (
              <PatternRow key={c} council={c} p={p} stories={stories} domain={domain} />
            ))}
          </div>
        ),
        key: (
          <p className="st-key">
            <KeyMark mark="fill" />
            {m.stories.pattern.majority}
            <KeyMark mark="ring" />
            {m.stories.pattern.others}
          </p>
        ),
      }
    }
  }
}

function PatternRow({ council, p, stories, domain }: { council: CouncilKey; p: StoryPatternCouncil; stories: Stories; domain: number }) {
  const { lang, m } = useI18n()
  const sc = stories.councils[council]!
  const top = p.top!
  const name = m.council[COUNCIL[council]]
  const majority = new Set(top.majority)
  const word = patternWord(p)
  const scale = !p.belowMinimum ? top.scale : null
  const earlier = scale ? m.stories.pattern.earlier(pctNum(scale.min), pct(scale.max, m)) : null
  const value = top.share != null ? pct(top.share, m) : m.stories.pattern.of(top.count, p.counted)
  const groups = listJoin(top.majority.map((g) => abbrOf(stories, council, g, lang)), m)
  return (
    <div className="st-pat-row">
      <p className="st-label">{name}</p>
      <div className="st-pat-grid">
        <StoryHall
          className="small"
          labelSize={17}
          seats={councilSeats(sc, (code) => (majority.has(code) ? 'fill' : 'ring'))}
          labels={sc.seats.groups.map((g) => ({ code: g.code, text: pick(g.abbr, lang) }))}
          front={[]}
          label={m.stories.pattern.aria(name, value, groups, word ? m.stories.pattern.word[word] : null, earlier)}
        />
        <div className="st-pat-info">
          {top.share != null ? (
            <p className="st-big st-big-pct num" aria-hidden="true">
              {pctNum(top.share)}
              <span className="st-pct">%</span>
            </p>
          ) : null}
          <p className="st-small num" aria-hidden="true">
            {m.stories.pattern.of(top.count, p.counted)}
          </p>
          {scale && <StoryBand value={scale.value} min={scale.min} max={scale.max} domainMax={domain} />}
          {word && (
            <p className="st-small" aria-hidden="true">
              {m.stories.pattern.word[word]}
              {earlier && (
                <>
                  <br />
                  {earlier}
                </>
              )}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

function diffTitle(v: StoryVote, m: Messages): string {
  const d = voteDiff(v)
  if (d === 0) return m.stories.diffNone
  return m.stories.diff(m.stories.word(d, true), d === 1)
}

function verdictTitle(v: StoryVote, abbr: (c: GroupCode) => string, m: Messages): string {
  const x = voteVerdict(v)
  if (x.k === 'only') return m.stories.only(abbr(x.group), x.side, x.mostly)
  if (x.k === 'groups') return m.stories.groups(listJoin(x.groups.map(abbr), m), x.side, x.mostly)
  if (x.k === 'all') return m.stories.all[x.outcome]
  return m.stories.outcomeTitle[x.outcome]
}

function weekdayDay(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date(`${iso}T12:00:00`))
}

// Themen einer Reihe (Sar, 12.12.2026): Der letzte Platz «+n» blättert zu den nächsten Themen, bis alle
// gezeigt sind; danach «Von vorn». Vorleser bekommen die ganze Liste im aria-label der Liste.
function TopicRow({ council, ids, size, label }: { council: string; ids: string[]; size: number; label: (id: string) => string }) {
  const { lang, m } = useI18n()
  const [page, setPage] = useState(0)
  const paged = ids.length > size
  const per = paged ? size - 1 : size
  const pages = Math.ceil(ids.length / per)
  const shown = ids.slice(page * per, page * per + per)
  const rest = ids.length - (page + 1) * per
  return (
    <div className="st-topic-row">
      <p className="st-label">{council}</p>
      <ul className="st-topic-grid" aria-label={m.stories.topicsAria(council, listJoin(ids.map(label), m))}>
        {shown.map((id) => (
          <li key={id} className="st-topic">
            <span className="st-topic-c">
              <TopicIcon id={id} />
            </span>
            <span className="st-topic-n" lang={lang}>
              {label(id)}
            </span>
          </li>
        ))}
        {paged && (
          <li className="st-topic more">
            <button
              type="button"
              className="st-topic-more"
              onClick={(e) => {
                e.stopPropagation()
                setPage((p) => (p + 1) % pages)
              }}
              aria-label={rest > 0 ? m.stories.topicsNext(rest) : m.stories.topicsFirst}
            >
              <span className="st-topic-c" aria-hidden="true">
                {rest > 0 ? m.stories.more(rest) : '↺'}
              </span>
              <span className="st-topic-n" aria-hidden="true">
                {rest > 0 ? m.stories.moreLabel : m.stories.topicsFirstShort}
              </span>
            </button>
          </li>
        )}
      </ul>
    </div>
  )
}
