import { type CSSProperties, type ReactNode, useLayoutEffect, useRef } from 'react'
import type {
  CouncilKey,
  DecisionClass,
  DraftText,
  GroupCode,
  Lang,
  Stories,
  StoryAlsoDecided,
  StoryDecision,
  StoryDraft,
  StoryFinalItem,
  StoryFinals,
  StoryOverview,
  StoryPattern,
  StorySessionDecisions,
  StoryWholeDay,
} from '../../data/types'
import { formatDay, listJoin, pct, pick, useI18n } from '../../i18n'
import type { Messages } from '../../i18n'
import { BrandMark, BrandName } from '../../layout/BrandMark'
import { Link } from '../../layout/Link'
import { type ClipRunState, type ClipTiming, overviewKind } from '../../lib/clips'
import { COUNCILS } from '../../lib/combined'
import { groupColor } from '../../lib/groups'
import { businessPath, sectionPath, sessionBusinessesPath, sessionPagePath } from '../../lib/route'
import { sessionTitle } from '../../lib/sessions'
import { useStoriesStandHeads } from '../../lib/standHeads'
import {
  type ItemState,
  type ListGroup,
  type ViewCard,
  alsoGroups,
  decisionNext,
  decisionSay,
  decisionShown,
  decreeWord,
  draftNumbersIn,
  finalFor,
  finalsGroups,
  finalsOf,
  fitCounts,
  headlinesShown,
  initOf,
  itemState,
  listDraft,
  listRows,
  longName,
  majoritySide,
  multiDraft,
  scoreMode,
  weeksFormat,
} from '../../lib/stories'
import { CouncilArc, DayCells, KeyMark, SignDisc, StoryBoxes, StoryHall } from './figures'
import {
  COUNCIL,
  type ClipContext,
  boxLayout,
  councilSeats,
  finalSign,
  shortOf,
  dayRange,
  dayShort,
  mondayOf,
  addDays,
  numWord,
  standOfStories,
  stateSign,
  storyParam,
  voteSeats,
  weekCells,
  weekdayAndDay,
  weekdayDay,
  weekdayShort,
} from './helpers'
import { LazyBundeshaus } from './lazy'

// Ein Clip der Session-Stories: die Bühne (article.clip), nur Inhalt, keine Bedienung (Clip-Feed,
// 30.12.2026; Entscheide A98, A103, A104, A107). Dieselbe Komponente zeichnet den Clip im Feed, auf der
// Seite der Folge, als Poster im Einstieg und in der Aufnahme-Ansicht. Im HTML steht immer das Endbild
// mit allem Text; Bewegung kommt nur über die Klasse .is-playing dazu (CSS-Animationen, deren Beginn die
// Variablen aus lib/clips.ts tragen). Elemente mit Bewegung tragen data-a (Art) und --t (Beginn).
// Auf der Bühne stehen nie Bedeutungstexte und nie der KI-Satz; beides bleibt ausserhalb (A74).

// Ständerat im Halbrund: 46 Sitze in drei Reihen (Darstellung)
const SR_ROWS = 3
// Spalten im Kästchenfeld «Der ganze Tag» (ein Rat; zwei Räte je die Hälfte)
const WHOLE_COLS = 12
// Schlagzeilen im Auftakt des Tages
const HEADS_MAX = 3

export type ClipMode = 'feed' | 'page' | 'poster' | 'record'


interface Props {
  card: ViewCard
  ctx: ClipContext
  timing: ClipTiming
  mode: ClipMode
  state?: ClipRunState
  heading?: 'h2' | 'h3'
  titleId: string
  onEnded?: () => void
}

type Heading = 'h2' | 'h3'

// Beginn einer Bewegung: Art (Keyframes in styles.css) und Phase aus lib/clips.ts
const at = (kind: 'in' | 'big' | 'fade' | 'jump' | 'grow' | 'seat', phase: string, shift = false) => ({
  'data-a': kind,
  style: { '--t': shift ? `calc(var(--t-${phase}) + var(--shift, 0ms))` : `var(--t-${phase})` } as CSSProperties,
})
const nth = (i: number) => ({ '--i': i }) as CSSProperties

// Entwurfstitel nur in der Sprache der Seite (fehlt er dort, kein Entwurf; amtlich unverändert)
const draftOf = (title: DraftText | null, lang: Lang) => title?.[lang] ?? ''
const pctNum = (share: number) => String(Math.round(share * 100))

function abbrOf(stories: Stories, council: CouncilKey, code: GroupCode, lang: Lang): string {
  const g = stories.councils[council]?.seats.groups.find((x) => x.code === code)
  return g ? pick(g.abbr, lang) : code
}

// Ergebniswort eines Entscheids (gross im Clip, kurz in Schlagzeilen und Listen), in dieser Folge:
// Bundesbeschluss zu einer Volksinitiative «Empfehlung beschlossen» (nie «Angenommen» neben dem Namen der
// Initiative); Schlussentscheid der Folge; Initiative selbst amtlich «Folge gegeben» / «Keine Folge» (nur
// Entwurf ohne Nummer oder mit Nummer 0, initOf); sonst das Wort der Klasse.
interface Worded {
  businessType?: { code?: string } | null
  draft: StoryDraft
  initiativeDecree?: boolean
}
function resultWord(x: Worded, s: Pick<ItemState, 'final' | 'cls'>, m: Messages, form: 'big' | 'short'): string {
  const decree = decreeWord(x, s)
  if (decree) return (decree.final ? m.stories.clip.decree.resultFinal : m.stories.clip.decree.result)[decree.k]
  if (s.final) return form === 'big' ? m.stories.clip.finals.resultBig[s.final] : m.stories.clip.finals.result[s.final](1)
  if (initOf(x) && (s.cls === 'adopted' || s.cls === 'rejected')) return m.stories.signWordInit[s.cls === 'adopted' ? 'yes' : 'no']
  return (form === 'short' ? m.stories.clip.resultShort : m.stories.clip.result)[s.cls]
}
// Wort neben dem Namen einer Volksinitiative: immer mit «Empfehlung», auch bei «Räte einig» oder «noch offen»
function decreeSaid(x: Worded, s: Pick<ItemState, 'final' | 'cls'>, m: Messages): string {
  const word = resultWord(x, s, m, 'short')
  return decreeWord(x, s) ? word : m.stories.clip.decree.other(word)
}

export function Clip({ card, ctx, timing, mode, state = null, heading = 'h2', titleId, onEnded }: Props) {
  const { lang } = useI18n()
  const cls = [
    'clip',
    `clip-${card.type}`,
    `clip-k-${timing.kind}`,
    state === 'playing' || state === 'paused' ? 'is-playing' : '',
    state === 'paused' ? 'is-paused' : '',
    mode === 'poster' ? 'is-poster' : '',
    mode === 'page' ? 'is-flow' : '',
  ]
    .filter(Boolean)
    .join(' ')
  return (
    <article className={cls} lang={lang} aria-labelledby={titleId} data-clip-ms={timing.ms} data-ended={state === 'ended' ? '' : undefined} style={timing.vars as CSSProperties}>
      <Body card={card} ctx={ctx} mode={mode} H={heading} titleId={titleId} />
      {/* Uhr des Clips: ihr Ende meldet das Endbild (kein Zeitgeber) */}
      <span className="clip-clock" aria-hidden="true" onAnimationEnd={onEnded} />
    </article>
  )
}

interface BodyProps {
  ctx: ClipContext
  mode: ClipMode
  H: Heading
  titleId: string
}

function Body({ card, ...p }: BodyProps & { card: ViewCard }) {
  switch (card.type) {
    case 'overview': {
      const kind = overviewKind(card)
      if (kind === 'overview-day') return <OverviewDay card={card} {...p} />
      if (kind === 'overview-week') return <OverviewWeek card={card} {...p} />
      return <OverviewSession card={card} full={kind === 'overview-session'} {...p} />
    }
    case 'decision':
      return <Decision card={card} {...p} />
    case 'wholeDay':
      return <WholeDay card={card} {...p} />
    case 'finals':
      return <Finals card={card} {...p} />
    case 'alsoDecided':
    case 'sessionDecisions':
      return <AlsoList card={card} {...p} />
    case 'pattern':
      return <Pattern card={card} {...p} />
    case 'outro':
      return <Outro {...p} />
  }
}

// Fuss jeder Bühne: links die Wortmarke, rechts «Quelle: Parlamentsdienste · Daten vom …» (ein Wert für
// beide Räte, A101; «Daten vom», weil «Stand ‹Tag›» auf der Bühne den Zeitraum der Folge nennt), bei
// vorläufigen Daten «Vorläufig» davor. Die Bühne trägt ihren Absender auch als Video.
function Foot({ stories }: { stories: Stories }) {
  const { m } = useI18n()
  const stand = standOfStories(useStoriesStandHeads(stories), m)
  return (
    <footer className="clip-foot">
      <span className="st-logo" aria-hidden="true">
        <BrandMark className="brand-mark" />
        <BrandName name={m.brand} />
      </span>
      {stand && (
        <p className="clip-src">
          {m.stories.ig.source(stand)}
          <br />
          {stories.status === 'provisional' && `${m.stories.ig.provisional}\u00a0· `}
          <strong>{m.stories.ig.site}</strong>
        </p>
      )}
    </footer>
  )
}

// left leer: nur die Nummer rechts (Entscheid mit Schlussentscheid)
function Kick({ left, right }: { left: string; right?: string }) {
  return (
    <p className="clip-kick">
      <span>{left}</span>
      {right && <span className="clip-kick-end">{right}</span>}
    </p>
  )
}

// Lücke, die wächst, wenn die Bühne höher ist als ihr Inhalt (höchstens 6 u)
const Gap = () => <i className="clip-gap" aria-hidden="true" />

// --- Auftakt ------------------------------------------------------------------------------------

// Tag: Datum gross, welche Räte tagten (zwei Halbrunde ohne Fraktionsfarben, die Fläche ist rot), darunter
// die Hauptentscheide mit Zeichen und Wort; ohne Hauptentscheid der Satz zum Tag
function OverviewDay({ card, ctx, H, titleId }: BodyProps & { card: StoryOverview }) {
  const { lang, m } = useI18n()
  const { stories, stack, done, today, shells } = ctx
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const past = done || stack.date < today
  const date = weekdayAndDay(stack.date, m)
  const heads = headlinesShown(card, stack.cards, finalsOf(stack)).slice(0, HEADS_MAX)
  const sitting = COUNCILS.filter((c) => card.councils[c]?.sitting)
  const partial = (d: StoryDecision) => multiDraft(d.draft, shells.get(d.businessId)?.business.drafts?.length ?? null, draftNumbersIn(stories, d.businessId))
  return (
    <div className="clip-full tone-red">
      <LazyBundeshaus className="clip-bh" />
      <div className="clip-col">
        <Kick left={m.stories.dayKick(sessionTitle(stories, lang, m), card.sittingDay)} />
        <H id={titleId} className="clip-date" {...at('big', 'word')}>
          <span>{date.weekday}</span> <span>{date.day}</span>
        </H>
        <Gap />
        <div className={`clip-halls${heads.length ? '' : ' wide'}`}>
          {COUNCILS.map((c) => {
            const council = stories.councils[c]
            if (!council) return null
            const sits = !!card.councils[c]?.sitting
            return (
              <div key={c} className={`clip-hall-col clip-hall-${c}`}>
                <StoryHall seats={councilSeats(council, sits)} rows={c === 'sr' ? SR_ROWS : undefined} />
                <p className="clip-hall-name" {...at('fade', `hall-${c}`)}>
                  {name(c)}
                  {!sits && <span className="clip-small">{m.stories.notSitting(past)}</span>}
                </p>
              </div>
            )
          })}
        </div>
        <Gap />
        {heads.length > 0 ? (
          <ul className="clip-heads" aria-label={m.stories.headlines}>
            {heads.map(({ card: d, shown }, i) => {
              // Schlussentscheid des Tages: sein Ergebnis, ohne Rat (er gehört beiden Räten)
              const word = d.initiativeDecree ? decreeSaid(d, shown, m) : resultWord(d, shown, m, shown.final ? 'big' : 'short')
              const short = shortOf(d.title, lang, d.businessType).text
              const star = shown.star
              return (
                <li key={`${d.council}-${d.businessId}-${d.draft.number}`} className={`clip-head${longName(short) ? ' long' : ''}`} data-a="in" style={{ '--t': `calc(var(--t-heads) + ${i} * var(--w-heads))` } as CSSProperties}>
                  <SignDisc sign={stateSign(shown)} />
                  <span className="clip-head-txt">
                    <span className="clip-head-small">
                      {m.stories.clip.headSmall(shown.final ? null : name(d.council), word, partial(d))}
                      {star && <span aria-hidden="true">*</span>}
                      {star && <span className="visually-hidden">{` (${m.stories.headlinePending})`}</span>}
                    </span>
                    <span className="visually-hidden">{m.punct.colon}</span>
                    <span className="clip-head-name">{short}</span>
                  </span>
                </li>
              )
            })}
          </ul>
        ) : (
          sitting.length > 0 && (
            <p className="clip-sent" {...at('in', 'heads')}>
              {m.stories.overviewSentence(weekdayDay(stack.date, m), sitting.map(name), past)}
            </p>
          )
        )}
        {heads.some((h) => h.shown.star) && (
          <p className="clip-note" aria-hidden="true" {...at('fade', 'star')}>
            {`* ${m.stories.starNote}`}
          </p>
        )}
        <Gap />
        <Foot stories={stories} />
      </div>
    </div>
  )
}

// Wort neben der Zahl der Entscheide («Entscheide»: nicht jede Zeile dazu trägt eine eigene Abstimmung). Im
// Poster steht es in lesbarer Grösse: keine Zahl ohne Wort; die Abstimmungen je Rat bräuchten zwei Wörter
// und fehlen im Poster ganz (styles.css, .is-poster).
const decidedWord = (n: number, m: Messages) => m.stories.clip.decided(n)

// Felder eines Zeitraums für Wochenstreifen und Sessionskalender: Sitzungstage der Session bis zum
// letzten Tag der Folge
function useCalendar(ctx: ClipContext, from: string) {
  const { stories, stack } = ctx
  const days = stories.sittingDays.filter((d) => d >= from && d <= stack.date)
  return { days, set: new Set(days) }
}

// Woche: Nummer gross, Zeitraum, Wochenstreifen mit den Sitzungstagen, Zahl der Entscheide und der
// Abstimmungen je Rat. Alle Zahlen aus dem Auftakt des Wochenstapels.
function OverviewWeek({ card, ctx, H, titleId }: BodyProps & { card: StoryOverview }) {
  const { lang, m } = useI18n()
  const { stories, stack } = ctx
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const from = card.from ?? stack.date
  const cal = useCalendar(ctx, from)
  const cells = weekCells(mondayOf(from), cal.set).map((c) => ({ ...c, label: weekdayShort(c.day, m) }))
  // «Woche 2 von 3»: ein Satz aus dem Katalog, die Nummer darin gross
  const text = m.stories.weekOf(card.week, card.weeks)
  const cut = text.indexOf(String(card.week))
  const decided = card.decided ?? 0
  return (
    <div className="clip-full tone-blue">
      <LazyBundeshaus className="clip-bh" />
      <div className="clip-col">
        <Kick left={sessionTitle(stories, lang, m)} />
        <H id={titleId} className="clip-weekno" {...at('big', 'word')}>
          <span className="clip-word">{text.slice(0, cut)}</span>
          <span className="clip-giant num">{card.week}</span>
          <span className="clip-of">{text.slice(cut + String(card.week).length)}</span>
        </H>
        <p className="clip-sent" {...at('fade', 'range')}>
          {dayRange(from, stack.date, m)}
        </p>
        <Gap />
        <div className="clip-strip" role="img" aria-label={listJoin(cal.days.map((d) => dayShort(d, m)), m)}>
          <DayCells cells={cells} />
        </div>
        <p className="clip-count" {...at('jump', 'days')}>
          {m.stories.clip.sittingDays(card.days ?? cal.days.length)}
        </p>
        <Gap />
        <div className="clip-tile on-white" {...at('in', 'tile')}>
          <p className="clip-tile-main">
            <span className="clip-giant num" {...at('jump', 'num')}>
              {decided}
            </span>{' '}
            <span className="clip-tile-word">{decidedWord(decided, m)}</span>
          </p>
        </div>
        <ul className="clip-rows2">
          {COUNCILS.map((c) => {
            const x = card.councils[c]
            if (!x) return null
            return (
              <li key={c} {...at('in', c)}>
                {x.sitting ? m.stories.clip.councilVotes(name(c), x.votes ?? 0) : `${name(c)} · ${m.stories.clip.notSitting}`}
              </li>
            )
          })}
        </ul>
        <Gap />
        <Foot stories={stories} />
      </div>
    </div>
  )
}

// Session: Titel, Zeitraum, Kalender mit den Sitzungstagen, Abstimmungen je Rat und Zahl der Entscheide.
// full = false ist die Rückfallstufe für Dateien vor Regeln 0.20.0 und für fehlende Felder: Titel, Zeile
// zum Stand, Kalender und das Bundeshaus als Grafik, darunter die Räte. Sie braucht nur Felder, die jede
// Datei ab 0.15.0 hat: Der Auftakt ist nie leer.
function OverviewSession({ card, ctx, H, titleId, full }: BodyProps & { card: StoryOverview; full: boolean }) {
  const { lang, m } = useI18n()
  const { stories, stack, done } = ctx
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const from = card.scope === 'week' ? (card.from ?? stack.date) : stories.start
  const cal = useCalendar(ctx, from)
  const weeks = Array.from({ length: card.scope === 'week' ? 1 : card.weeks }, (_, i) => addDays(mondayOf(from), 7 * i))
  const rows = weeks.map((monday) => weekCells(monday, cal.set))
  const first = mondayOf(stories.start)
  const weekNo = (monday: string) => Math.round((Date.parse(monday) - Date.parse(first)) / (7 * 86_400_000)) + 1
  const decided = card.decided ?? 0
  const title = sessionTitle(stories, lang, m)
  // «Woche 1» ausgeschrieben, solange keine Zeile mehr als fünf Felder hat (Sitzung am Wochenende): sonst «W1».
  // Vorgelesen wird der Name des Kalenders (calendarAria).
  const weekWord = rows.every((r) => r.length <= 5) ? m.stories.entry.weekChip : m.stories.clip.weekShort
  return (
    <div className={`clip-full tone-white${full ? '' : ' is-fallback'}`}>
      {full && <LazyBundeshaus className="clip-bh" />}
      <div className="clip-col">
        <Kick left={m.stories.sofar(done)} />
        <H id={titleId} className={`clip-name sienna${longName(title) ? ' long' : ''}`} {...at('big', 'word')}>
          {title}
        </H>
        {full ? (
          <p className="clip-sent" {...at('fade', 'range')}>
            {dayRange(stories.start, stories.end, m)}
            {!done && <span className="st-capsule">{m.stories.weekOf(card.week, card.weeks)}</span>}
          </p>
        ) : (
          <p className="clip-sent" {...at('fade', 'range')}>
            {m.stories.overviewLine(true, card.sittingDay, card.week, card.weeks, formatDay(stories.end, m))}
            <span className="clip-small">{m.stories.clip.statusTitle(formatDay(stack.date, m))}</span>
          </p>
        )}
        <Gap />
        <div className="clip-cal" role="img" aria-label={m.stories.clip.calendarAria(card.days ?? cal.days.length, rows.length)} style={{ '--n': Math.max(1, cal.days.length) } as CSSProperties}>
          {rows.map((cells, i) => (
            <div key={weeks[i]} className="clip-cal-row">
              <span className="clip-cal-week">{weekWord(weekNo(weeks[i]))}</span>
              <DayCells cells={cells} first={rows.slice(0, i).reduce((n, r) => n + r.filter((c) => c.on).length, 0)} />
            </div>
          ))}
        </div>
        {card.days != null && (
          <p className="clip-count" {...at('jump', full ? 'days' : 'nr')}>
            {m.stories.clip.sittingDays(card.days)}
          </p>
        )}
        <Gap />
        {full ? (
          <>
            <ul className="clip-tiles2">
              {COUNCILS.map((c) => {
                const x = card.councils[c]
                if (!x) return null
                const votes = numWord(m.stories.wholeDay.votes(x.votes ?? 0))
                return (
                  <li key={c} className="clip-tile tint" {...at('in', c)}>
                    <span className="clip-tile-name">{name(c)}</span>
                    {x.sitting ? (
                      <>
                        <span className="clip-tile-main" {...at('jump', `${c}-num`)}>
                          <span className="clip-mid num">{votes.num}</span> <span className="clip-tile-word">{votes.word}</span>
                        </span>
                        <span className="clip-small">{m.stories.clip.sittingDays(x.days ?? 0)}</span>
                      </>
                    ) : (
                      <span className="clip-small">{m.stories.clip.notSitting}</span>
                    )}
                  </li>
                )
              })}
            </ul>
            <div className="clip-tile on-blue" {...at('in', 'tile')}>
              <p className="clip-tile-main">
                <span className="clip-giant num" {...at('jump', 'num')}>
                  {decided}
                </span>{' '}
                <span className="clip-tile-word">{decidedWord(decided, m)}</span>
              </p>
            </div>
          </>
        ) : (
          <>
            <LazyBundeshaus className="clip-bh-fig" />
            <ul className="clip-pills">
              {COUNCILS.map((c) => {
                const x = card.councils[c]
                if (!x) return null
                return (
                  <li key={c} className={`clip-pill${x.sitting ? '' : ' off'}`} {...at('fade', c)}>
                    {name(c)}
                    {!x.sitting && <span className="clip-small">{m.stories.clip.notSitting}</span>}
                  </li>
                )
              })}
            </ul>
          </>
        )}
        <Gap />
        <Foot stories={stories} />
      </div>
    </div>
  )
}

// --- Entscheid ----------------------------------------------------------------------------------

// Fraktionen als Chips in displayOrder: gefüllt (Rand durchgezogen, Tönung, Punkt) = auf der Seite der
// Mehrheit bzw. gemeinsam in der Mehrheit; gestrichelt = übrige. Fraktionsfarbe nur als Fläche, Schrift
// immer dunkel. Für Vorleser steht der Satz daneben, die Chips selbst sind verborgen.
function Chips({ groups, phase }: { groups: { code: GroupCode; text: string; on: boolean }[]; phase: string }) {
  // Platz in der Staffel: nur gefüllte Chips zählen
  const places = groups.map((g, i) => (g.on ? groups.slice(0, i).filter((x) => x.on).length : -1))
  return (
    <p className="st-chips" aria-hidden="true">
      {groups.map((g, i) => (
        <span key={g.code} className={`st-chip${g.on ? ' on' : ''}`} style={{ '--chip': groupColor(g.code) } as CSSProperties}>
          {g.on && <i className="st-chip-on" data-a="on" style={{ '--t': `calc(var(--t-${phase}) + ${places[i]} * var(--w-${phase.endsWith('-on') ? 'on' : 'chips'}))` } as CSSProperties} />}
          <span>{g.text}</span>
        </span>
      ))}
    </p>
  )
}

// Entscheid in vier Schritten: Ergebnis (Zeichen und Wort), Halbrund der Abstimmung mit Ja : Nein,
// Fraktionen auf der Seite der Mehrheit, wie es weitergeht bzw. der Stand am Ende des Zeitraums.
// Das Ergebnis ist der Endstand (decisionShown): der Schlussentscheid der Folge (auch am Tag der
// Schlussabstimmung), sonst in Woche und Session der Stand am Ende des Zeitraums (status), sonst class. Die
// Abstimmung darunter gehört immer zum gezeigten Kandidaten: Stammt das Ergebnis nicht von seinem Rat und
// Tag, nennt der Kopf den Stand statt Rat und Tag (bei einem Schlussentscheid nichts), und über der
// Abstimmung steht «Abstimmung im ‹Rat› · ‹Tag›». So steht nie das Wort eines einzelnen Rats oder Tages
// gross über einem anderen Stand; am Tag der Schlussabstimmung tragen die Clips beider Räte dasselbe Wort
// und je ihre Abstimmung, und unten steht je Rat «hat angenommen» oder «hat abgelehnt».
// Bundesbeschluss zu einer Volksinitiative (initiativeDecree): «Empfehlung beschlossen» statt «Angenommen»,
// die Zeile «Empfehlung des Parlaments zur Volksinitiative» statt «Vorlage: …» und der Satz, dass das
// Parlament nicht über die Initiative selbst entscheidet.
function Decision({ card, ctx, H, titleId }: BodyProps & { card: StoryDecision }) {
  const { lang, m } = useI18n()
  const { stories, stack, shells } = ctx
  const c = card.council
  const council = m.council[COUNCIL[c]]
  const name = (x: CouncilKey) => m.council[COUNCIL[x]]
  const title = pick(card.title, lang)
  const short = shortOf(card.title, lang, card.businessType)
  const draftTitle = draftOf(card.draft.title, lang)
  const vote = card.vote
  const abbr = (code: GroupCode) => abbrOf(stories, c, code, lang)
  const mode = vote ? scoreMode(card.class, card.yesMeans, vote.result.outcome) : 'normal'
  const side = vote && mode !== 'bare' ? majoritySide(vote) : null
  const finals = finalsOf(stack)
  const shown = decisionShown(card, finals)
  const decree = card.initiativeDecree === true
  const word = resultWord(card, shown, m, 'big')
  const candidate = card.date ? `${council} · ${dayShort(card.date, m)}` : council
  // Kopf: Rat und Tag des Kandidaten; sonst der Stand, bei einem Schlussentscheid nichts weiter
  const kick = !shown.of ? candidate : shown.final ? '' : m.stories.clip.statusTitle(formatDay(stack.date, m))
  const say = decisionSay(card)
  const partial = multiDraft(card.draft, shells.get(card.businessId)?.business.drafts?.length ?? null, draftNumbersIn(stories, card.businessId))
  const typeLabel = card.businessType ? pick(card.businessType.label, lang) || null : null
  const next = decisionNext(card, finalFor(finals, card))
  const nextTitle = next.title === 'next' ? m.stories.clip.nextTitle : m.stories.clip.statusTitle(formatDay(stack.date, m))
  const nextSay = !next.say
    ? null
    : next.say.k === 'agreed'
      ? m.stories.clip.next.agreed
      : next.say.k === 'pending'
        ? m.stories.say.pending
        : next.say.k === 'final'
          ? // endgültig: kein nächster Schritt (was jeder Rat entschied, steht bei den Räten darunter); noch offen: welcher Rat fehlt
            next.say.open.length > 0
            ? m.stories.clip.finals.openIn(listJoin(next.say.open.map(name), m))
            : null
          : m.stories.clip.next[next.say.k](name(next.say.other))
  const reject = mode === 'reject'
  // Ohne Abstimmungsobjekt: ein Kästchen je Abstimmung des Tages; wenige Kästchen stehen als eine Reihe in der Mitte
  const grid = vote ? null : boxLayout([{ perBusiness: [{ votes: card.effort }] }], WHOLE_COLS)
  const lay = grid && card.effort < grid.cols ? { ...grid, cols: Math.max(1, card.effort), rows: 1 } : grid
  const on = vote ? vote.groups.filter((g) => side && g.position === side) : []
  const off = vote ? vote.groups.filter((g) => !(side && g.position === side)) : []
  const sum = (k: 'yes' | 'no') => (vote ? vote.groups.reduce((n, g) => n + g[k], 0) : 0)
  return (
    <>
      <div className="clip-up tone-blue">
        <LazyBundeshaus className="clip-bh" />
        <Kick left={kick} right={card.number} />
        <p className={`clip-result${shown.final ? ' final' : ''}${decreeWord(card, shown) ? ' decree' : ''}`} {...at('big', 'word')}>
          <SignDisc sign={stateSign(shown)} />
          <span className="clip-word">{word}</span>
        </p>
        <H id={titleId} className={`clip-name${short.full ? ' full' : longName(short.text) ? ' long' : ''}`} title={`${card.number} ${title}`} {...at('big', 'name')}>
          {short.text}
        </H>
        {decree ? (
          <p className="clip-draft" {...at('fade', 'sub')}>
            {m.stories.clip.decree.label}
          </p>
        ) : (
          listDraft(draftTitle, title) && (
            <p className="clip-draft" {...at('fade', 'sub')}>
              {`${m.stories.ig.draft}${m.punct.colon}${draftTitle}`}
            </p>
          )
        )}
        {shown.star && (
          <p className="clip-capsule" {...at('fade', 'sub')}>
            <span className="st-capsule">{m.stories.headlinePending}</span>
          </p>
        )}
        {decree && (
          <p className="clip-decree" {...at('fade', 'sub')}>
            {m.stories.clip.decree.note}
          </p>
        )}
        {/* Satz nur für Vorleser: Rat und Beschluss in einem, sichtbar tragen es Zeichen, Wort und Kicker. Nicht,
            wenn das Ergebnis der Stand ist: Der Satz spräche vom Entscheid eines Tages, Kopf und Wort sagen den Stand.
            Nicht bei einer Volksinitiative: «stimmt zu» stünde neben ihrem Namen, Wort und Satz oben sagen es genauer. */}
        {!shown.of && !decree && (
          <p className="visually-hidden">
            {say.k === 'vote' ? m.stories.say.vote(say.result, say.via, typeLabel) : m.stories.say.official(council, say.cls, partial, initOf(card))}
          </p>
        )}
      </div>
      <div className={`clip-low${shown.of ? ' has-of' : ''}`}>
        {vote && shown.of && (
          <p className="clip-vote-of" {...at('fade', 'key')}>
            {m.stories.clip.voteOf(council, dayShort(shown.of.date ?? stack.date, m))}
          </p>
        )}
        {vote ? (
          <>
            <div className="clip-hall">
              <StoryHall
                hollow
                rows={c === 'sr' ? SR_ROWS : undefined}
                seats={voteSeats(vote)}
                label={m.stories.hemiAria(
                  council,
                  vote.groups.map((g) => m.stories.groupVotes(abbr(g.group), g.yes, g.no, g.abstain, g.absent)).join(m.punct.semicolon),
                  vote.seatsWithoutGroup,
                  vote.result.president,
                )}
              />
              {mode !== 'bare' && (
                <p className={`clip-score${reject ? ' words' : ''}`} {...at('jump', 'score')}>
                  <span aria-hidden="true">
                    <span className="clip-score-side">
                      <span className="num">{vote.result.yes}</span>
                      <span className="clip-score-word">{m.stories.yes}</span>
                    </span>
                    <span className="st-colon">:</span>
                    <span className="clip-score-side">
                      <span className="num">{vote.result.no}</span>
                      <span className="clip-score-word">{m.stories.no}</span>
                    </span>
                  </span>
                  <span className="visually-hidden">
                    {reject
                      ? m.stories.scoreAriaReject(vote.result.yes, vote.result.no, vote.result.outcome)
                      : m.stories.scoreAria(vote.result.yes, vote.result.no, m.stories.outcome[vote.result.outcome])}
                  </span>
                </p>
              )}
            </div>
            {(vote.seatsWithoutGroup > 0 || vote.result.president > 0) && (
              <p className="clip-front" {...at('seat', 'front')}>
                {vote.seatsWithoutGroup > 0 && (
                  <span>
                    <KeyMark mark="other" />
                    {`${vote.seatsWithoutGroup} ${m.stories.other}`}
                  </span>
                )}
                {vote.result.president > 0 && (
                  <span>
                    <KeyMark mark="other" />
                    {m.stories.president}
                  </span>
                )}
              </p>
            )}
            {mode === 'bare' && <p className="clip-sent center num">{m.stories.scoreBare(vote.result.yes, vote.result.no)}</p>}
            {vote.result.outcome === 'undetermined' && (
              <p className="clip-sent center" {...at('jump', 'score')}>
                {m.stories.outcome.undetermined}
              </p>
            )}
            {reject && (
              <p className="clip-yesreject" {...at('fade', 'score')}>
                {m.stories.clip.yesReject}
              </p>
            )}
            <p className="clip-key" {...at('fade', 'key')}>
              {(
                [
                  ['fill', reject ? m.stories.clip.yesLabelReject : m.stories.yes, vote.result.yes],
                  ['ring', reject ? m.stories.clip.noLabelReject : m.stories.no, vote.result.no],
                  ['pale', m.stories.abstain, vote.result.abstain],
                  ['away', m.stories.absent, vote.result.absent],
                ] as const
              ).map(([mark, word, n]) => (
                <span key={mark} className="clip-key-item">
                  <KeyMark mark={mark} />
                  {word}{' '}
                  <span className="num" {...at('jump', 'score')}>
                    {n}
                  </span>
                </span>
              ))}
            </p>
            {!vote.groupSumsMatch && (
              <p className="clip-note center" {...at('fade', 'key')}>
                {m.stories.groupsOnly(sum('yes'), sum('no'))}
              </p>
            )}
            {side && (
              <>
                <Gap />
                <div className="clip-side">
                  <p className="clip-label" {...at('fade', 'chips-in')}>
                    {m.stories.clip.majoritySide}
                  </p>
                  <span className="visually-hidden">{m.stories.ig.matters.groupsAria(listJoin(on.map((g) => abbr(g.group)), m), listJoin(off.map((g) => abbr(g.group)), m))}</span>
                  <div {...at('fade', 'chips-in')}>
                    <Chips phase="chips" groups={vote.groups.map((g) => ({ code: g.group, text: abbr(g.group), on: g.position === side }))} />
                  </div>
                </div>
              </>
            )}
          </>
        ) : (
          lay && (
            <>
              <Gap />
              <div className="clip-effort">
                {/* Rat und Tag der Abstimmungen, wenn der Kopf den Stand nennt */}
                {shown.of && (
                  <p className="clip-vote-of" {...at('fade', 'key')}>
                    {`${council} · ${dayShort(shown.of.date ?? stack.date, m)}`}
                  </p>
                )}
                <StoryBoxes cells={lay.cells[0]} cols={lay.cols} rows={lay.rows} label={m.stories.wholeDay.boxAria(council, card.effort, title)} />
                <p className="clip-sent center" {...at('jump', 'score')}>
                  {m.stories.clip.effort(card.effort)}
                </p>
              </div>
            </>
          )
        )}
        <Gap />
        <div className="clip-next">
          <p className="clip-next-line" {...at('fade', 'next')}>
            <strong>{nextSay ? `${nextTitle}${m.punct.colon}` : nextTitle}</strong>
            {nextSay}
          </p>
          <ul className="clip-arcs">
            {COUNCILS.map((x) => (
              <li key={x} {...at('fade', `arc-${x}`)}>
                <CouncilArc state={next.arcs[x]} />
                <span className="clip-arc-txt">
                  <strong>{name(x)}</strong>
                  {next.arcs[x] !== 'none' && <span>{m.stories.clip.arc[next.arcs[x]]}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
        <Gap />
        <Foot stories={stories} />
      </div>
    </>
  )
}

// --- Der ganze Tag ------------------------------------------------------------------------------

// Ein Rat ohne Hauptentscheid: das Geschäft mit den meisten Abstimmungen des Tages, ein Kästchen je
// Abstimmung, dazu die knappste als Balken (Ja gefüllt, Nein als Linie; «knappste» bestimmt der Export)
function WholeDay({ card, ctx, H, titleId }: BodyProps & { card: StoryWholeDay }) {
  const { lang, m } = useI18n()
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const rows = COUNCILS.flatMap((c) => (card.councils[c] ? [{ c, ...card.councils[c] }] : []))
  const one = rows.length === 1
  const lay = boxLayout(rows.map((r) => ({ perBusiness: [{ votes: r.votes }] })), one ? WHOLE_COLS : WHOLE_COLS / 2)
  return (
    <>
      <div className="clip-up tone-red">
        <Kick left={one ? `${name(rows[0].c)} · ${m.stories.kick.wholeDay}` : m.stories.kick.wholeDay} right={one ? rows[0].number : undefined} />
        <H id={titleId} className="clip-title" {...at('big', 'word')}>
          {one ? m.stories.wholeDay.title(shortOf(rows[0].title, lang).text) : m.stories.wholeDay.titleBoth}
        </H>
      </div>
      <div className="clip-low">
        {/* Lücken oben und unten teilen sich die freie Höhe: Der Block steht in der Mitte statt oben an der Kante */}
        <Gap />
        <div className={`clip-whole${one ? '' : ' two'}`}>
          {rows.map((r, i) => {
            const votes = numWord(m.stories.wholeDay.votes(r.votes))
            const v = r.closest
            const total = v ? v.result.yes + v.result.no : 0
            return (
              <div key={r.c} className={`clip-whole-col${i > 0 ? ' second' : ''}`}>
                {!one && (
                  <p className="clip-label">
                    {name(r.c)}
                    <span className="clip-small">{`${r.number} · ${shortOf(r.title, lang).text}`}</span>
                  </p>
                )}
                <StoryBoxes cells={lay.cells[i]} cols={lay.cols} rows={lay.rows} label={m.stories.wholeDay.boxAria(name(r.c), r.votes, pick(r.title, lang))} />
                <p className="clip-whole-num">
                  <span {...at('jump', 'num', true)}>
                    <span className="clip-mid num">{votes.num}</span> <span className="clip-tile-word">{votes.word}</span>
                  </span>
                  <span className="clip-small" {...at('fade', 'num', true)}>
                    {m.stories.wholeDay.debateDay(r.debateDay)}
                  </span>
                </p>
                {v && total > 0 && (
                  <div className="clip-closest">
                    <span className="clip-bar" aria-hidden="true" {...at('grow', 'bar', true)}>
                      <i className="yes" style={{ flexGrow: v.result.yes }} />
                      <i className="no" style={{ flexGrow: v.result.no }} />
                    </span>
                    <p className="clip-small num" {...at('jump', 'bar-num', true)}>
                      {m.stories.wholeDay.closest(`${v.result.yes}${m.stories.scoreSep}${v.result.no}`, m.stories.outcome[v.result.outcome])}
                    </p>
                  </div>
                )}
              </div>
            )
          })}
        </div>
        <Gap />
        <Foot stories={ctx.stories} />
      </div>
    </>
  )
}

// --- Listen -------------------------------------------------------------------------------------

// Fläche einer Liste (Endgültig beschlossen?, Ebenfalls entschieden). Im Feed hat sie die Höhe der
// Bühne: Passt die Liste nicht, misst sie einmal nach dem Zeichnen und bei neuer Grösse den Weg des
// Durchlaufs und die erste Zeile, die nicht mehr passt (fitCounts), und schreibt beides als Variablen auf die
// Bühne. Der Stil lässt den inneren Block dann im Durchlauf mitgleiten und am Ende zurück an den Anfang; das
// Endbild ist die ganze Liste von oben, scrollbar. Auf der Seite der Folge wächst die Karte mit der Liste.
function RunList({ label, mode, count, sig, children }: { label: string; mode: ClipMode; count: number; sig: string; children: ReactNode }) {
  const { m } = useI18n()
  const box = useRef<HTMLDivElement>(null)
  const fixed = mode === 'feed' || mode === 'record'
  useLayoutEffect(() => {
    const el = box.current
    const run = el?.firstElementChild as HTMLElement | null
    const stage = el?.closest<HTMLElement>('.clip')
    if (!el || !run || !stage || !fixed) return
    const measure = () => {
      const overflow = run.offsetHeight - el.clientHeight
      if (overflow < 1) {
        el.removeAttribute('data-over')
        stage.style.removeProperty('--run-to')
        stage.style.removeProperty('--run-first')
        return
      }
      const rows = [...run.querySelectorAll<HTMLElement>('[data-row]')]
      const top = run.getBoundingClientRect().top
      const scale = run.offsetHeight > 0 ? run.getBoundingClientRect().height / run.offsetHeight : 1
      const bottoms = rows.map((r) => (r.getBoundingClientRect().bottom - top) / (scale || 1))
      const fit = fitCounts([bottoms], el.clientHeight, 0)[0]
      // Weg des Durchlaufs: bis ans Ende der Liste, solange jede Zeile einzeln einläuft. Erscheinen die Zeilen
      // ab --n-rows zusammen (lib/clips.ts, CLIP_ROWS_MAX), endet er bei der ersten von ihnen: Führe der Block
      // über die ganze Höhe, liefe er den Zeilen davon, und die Fläche stünde leer.
      const single = Number(stage.style.getPropertyValue('--n-rows')) || rows.length
      const to = single < rows.length ? Math.min(overflow, Math.max(0, bottoms[single] - el.clientHeight)) : overflow
      el.setAttribute('data-over', '')
      stage.style.setProperty('--run-to', `${Math.ceil(to)}px`)
      stage.style.setProperty('--run-first', String(Math.min(fit, Math.max(0, rows.length - 1))))
    }
    measure()
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    ro?.observe(el)
    ro?.observe(run)
    return () => ro?.disconnect()
  }, [fixed, sig])
  return (
    <>
      <div ref={box} className="clip-list" role="group" aria-label={label} tabIndex={mode === 'feed' ? 0 : undefined}>
        <div className="clip-run">{children}</div>
      </div>
      {fixed && (
        <p className="clip-scrollnote">
          {mode === 'record' ? m.stories.clip.also.site(count) : m.stories.clip.also.scroll(count)}
          {mode === 'feed' && <span className="clip-swipenote">{m.stories.clip.also.swipe}</span>}
        </p>
      )}
    </>
  )
}

// Zeilen einer Liste in Gruppen; Zwischentitel zählen im Durchlauf als Zeile
function Groups<T>({ groups, title, row }: { groups: ListGroup<T>[]; title: (g: ListGroup<T>) => string; row: (x: T, g: ListGroup<T>) => { key: string; node: ReactNode } }) {
  const starts = groups.map((_, i) => listRows(groups.slice(0, i)))
  return (
    <div className="clip-rows">
      {groups.map((g, gi) => (
        <section key={g.key} className="clip-group">
          <p className="clip-group-h" data-row="" data-a="in" style={nth(starts[gi])}>
            {title(g)}
          </p>
          <ul>
            {g.items.map((x, i) => {
              const r = row(x, g)
              return (
                <li key={r.key} className="clip-row" data-row="" data-a="in" style={nth(starts[gi] + 1 + i)}>
                  {r.node}
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}

// Ja : Nein einer Zeile: Zahlen nur, wenn Ja das Ergebnis trägt; hiess Ja Ablehnung, mit dem Hinweis;
// passen Klasse und Ergebnis ohne Ja-Bedeutung nicht zusammen oder fehlt die Klasse (Schlussentscheid, aus
// der Abstimmung nicht bestimmbar), nur die Stimmen mit Wort und kein Ergebnis
function RowScore({ vote, cls, yesMeans }: { vote: { yes: number; no: number; outcome: string }; cls: DecisionClass | null; yesMeans?: 'adopt' | 'reject' | null }) {
  const { m } = useI18n()
  const mode = scoreMode(cls, yesMeans, vote.outcome)
  if (mode === 'bare') return <>{`${m.stories.scoreWords.yes(vote.yes)} · ${m.stories.scoreWords.no(vote.no)}`}</>
  return (
    <>
      <span className="num">
        {vote.yes}
        <span className="st-colon">:</span>
        {vote.no}
      </span>
      {mode === 'reject' && ` · ${m.stories.clip.yesReject}`}
    </>
  )
}

// Zeile unter dem Namen einer Listenzeile: «Vorlage: …», sobald der Entwurf anders heisst als das Geschäft.
// Bundesbeschluss zu einer Volksinitiative: sichtbar das Wort mit «Empfehlung» (die Gruppe darüber heisst
// «Angenommen» oder «Abgelehnt») und die Zeile «Empfehlung des Parlaments zur Volksinitiative». Das Wort
// steht für Vorleser schon vor dem Namen.
function DraftLine({ decree, word, draft, title }: { decree: boolean; word: string; draft: string; title: string }) {
  const { m } = useI18n()
  if (decree)
    return (
      <>
        <span className="clip-row-word" aria-hidden="true">
          {word}
        </span>
        <span className="clip-row-draft">{m.stories.clip.decree.label}</span>
      </>
    )
  return listDraft(draft, title) ? <span className="clip-row-draft">{`${m.stories.ig.draft}${m.punct.colon}${draft}`}</span> : null
}

function bizHref(ctx: ClipContext, lang: Lang, id: number): string {
  return `${businessPath(lang, id)}?story=${storyParam(ctx.stories.sessionId, ctx.stack.id, ctx.index)}`
}

// Endgültig beschlossen? (Tag mit Schlussabstimmungen, Woche und Session): drei Kacheln mit den Anzahlen
// nach result, darunter jeder Schlussentscheid mit dem Ergebnis der Schlussabstimmung je Rat. «Endgültig»
// meint das Parlament.
function Finals({ card, ctx, mode, H, titleId }: BodyProps & { card: StoryFinals }) {
  const { lang, m } = useI18n()
  const { stack, done } = ctx
  const f = m.stories.clip.finals
  const groups = finalsGroups(card)
  const o = stack.cards.find((c): c is StoryOverview => c.type === 'overview')
  const kick = stack.kind === 'day' ? dayShort(stack.date, m) : stack.kind === 'week' && o ? m.stories.weekOf(o.week, o.weeks) : m.stories.sofar(done)
  const tiles = (['adopted', 'rejected', 'pending'] as const).map((k) => ({ k, n: card.summary[k] }))
  const resultOf = (g: ListGroup<StoryFinalItem>) => (g.key === 'open' ? 'pending' : g.key)
  return (
    <>
      <div className="clip-up tone-red">
        <Kick left={kick} />
        <H id={titleId} className="clip-title" {...at('big', 'word')}>
          {f.title}
        </H>
        <p className="clip-upsub" {...at('fade', 'word')}>
          {f.sub}
        </p>
      </div>
      <div className="clip-low">
        <ul className="clip-ftiles" role="img" aria-label={f.tilesAria(card.summary.adopted, card.summary.rejected, card.summary.pending)}>
          {tiles.map((t, i) => (
            <li key={t.k} className={`clip-ftile ${t.k}${t.n === 0 ? ' zero' : ''}`} data-a="in" style={{ '--t': `calc(var(--t-tile) + ${i} * var(--w-tile))` } as CSSProperties}>
              <SignDisc sign={finalSign(t.k)} />
              <span className="clip-giant num" data-a="jump" style={{ '--t': `calc(var(--t-tile) + ${i} * var(--w-tile) + var(--w-tile-num))` } as CSSProperties}>
                {t.n}
              </span>
              <span className="clip-ftile-word">{f.result[t.k](t.n)}</span>
            </li>
          ))}
        </ul>
        <RunList label={m.stories.clip.also.listAria(card.items.length)} mode={mode} count={card.items.length} sig={`${lang}|${card.items.length}`}>
          <Groups
            groups={groups}
            title={(g) => `${g.items.length} ${f.result[resultOf(g)](g.items.length)}`}
            row={(x, g) => {
              const title = pick(x.title, lang)
              const draft = draftOf(x.draft.title, lang)
              const decree = x.initiativeDecree === true
              const word = decree ? decreeSaid(x, { final: x.result, cls: 'adopted' }, m) : f.result[resultOf(g)](1)
              return {
                key: `${x.businessId}-${x.draft.number}`,
                node: (
                  <Link className="clip-row-link" href={bizHref(ctx, lang, x.businessId)}>
                    <SignDisc sign={finalSign(x.result)} />
                    <span className="clip-row-txt">
                      <span className="clip-row-name" title={`${x.number} ${title}`}>
                        <span className="visually-hidden">{`${word}${m.punct.colon}`}</span>
                        {shortOf(x.title, lang, x.businessType).text}
                      </span>
                      <DraftLine decree={decree} word={word} draft={draft} title={title} />
                      <span className="clip-row-meta">
                        {x.number}
                        {COUNCILS.map((c) => {
                          const v = x.councils[c]
                          const short = m.stories.councilShort[COUNCIL[c]]
                          return (
                            <span key={c}>
                              {' · '}
                              {v ? (
                                <>
                                  {short} <RowScore vote={v.vote} cls={v.class} />
                                </>
                              ) : (
                                f.councilOpen(short)
                              )}
                            </span>
                          )
                        })}
                      </span>
                    </span>
                  </Link>
                ),
              }
            }}
          />
        </RunList>
        <Foot stories={ctx.stories} />
      </div>
    </>
  )
}

type AlsoRow = (StoryAlsoDecided | StorySessionDecisions)['items'][number]

// Ebenfalls entschieden: alle übrigen Entscheide der Folge als Durchlauf, gruppiert nach angenommen,
// abgelehnt, noch offen (in Woche und Session nach dem Stand). Dateien vor Regeln 0.20.0: die Liste ist
// dort gekürzt (Link «Zur Session» statt des Satzes zur Vollständigkeit), und die Session zeigt so ihre
// wichtigsten Entscheide mit dem Stand je Zeile (Karte sessionDecisions).
function AlsoList({ card, ctx, mode, H, titleId }: BodyProps & { card: StoryAlsoDecided | StorySessionDecisions }) {
  const { lang, m } = useI18n()
  const { stories, stack, done, shells } = ctx
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const legacy = card.type === 'sessionDecisions'
  const finals = finalsOf(stack)
  const items: readonly AlsoRow[] = card.items
  const states = new Map<AlsoRow, ItemState>(items.map((x) => [x, itemState(x, finals)]))
  const groups = alsoGroups(items, finals)
  const o = stack.cards.find((c): c is StoryOverview => c.type === 'overview')
  const kick = legacy ? m.stories.kick.sessionDecisions(done) : stack.kind === 'day' ? dayShort(stack.date, m) : stack.kind === 'week' && o ? m.stories.weekOf(o.week, o.weeks) : m.stories.sofar(done)
  const year = stack.date.slice(0, 4)
  const starred = [...states.values()].some((s) => s.star)
  const complete = weeksFormat(stories)
  return (
    <>
      <div className="clip-up tone-red">
        <Kick left={kick} />
        <H id={titleId} className="clip-title" {...at('big', 'word')}>
          {legacy ? m.stories.sessionList.title(done) : m.stories.also.title}
        </H>
        {!legacy && (
          <p className="clip-upsub" {...at('jump', 'count')}>
            {m.stories.clip.also.count(items.length)}
          </p>
        )}
      </div>
      <div className="clip-low">
        <RunList label={m.stories.clip.also.listAria(items.length)} mode={mode} count={items.length} sig={`${lang}|${items.length}|${shells.size}`}>
          <Groups
            groups={groups}
            title={(g) => `${m.stories.clip.also.group[g.key]} · ${g.items.length}`}
            row={(it) => {
              const st = states.get(it)!
              const title = pick(it.title, lang)
              const draft = draftOf(it.draft.title, lang)
              const sign = stateSign(st)
              const decree = 'initiativeDecree' in it && it.initiativeDecree === true
              const word = decree ? decreeSaid(it, st, m) : resultWord(it, st, m, 'short')
              const partial = multiDraft(it.draft, shells.get(it.businessId)?.business.drafts?.length ?? null, draftNumbersIn(stories, it.businessId))
              const vote = 'vote' in it ? it.vote : null
              const yesMeans = 'yesMeans' in it ? it.yesMeans : null
              // Stand nur nennen, wo er mehr sagt als die Zeile selbst: anderer Rat, andere Klasse oder ein nächster Schritt
              const other = !st.final && it.date != null && st.council != null && (st.council !== it.council || st.cls !== it.class)
              const nextWord = st.next === 'otherCouncil' || st.next === 'backToOther' ? m.stories.clip.nextShort[st.next](name(st.council === 'nr' ? 'sr' : 'nr')) : null
              return {
                key: `${it.council}-${it.businessId}-${it.draft.number}`,
                node: (
                  <Link className="clip-row-link" href={bizHref(ctx, lang, it.businessId)}>
                    <span className="clip-row-sign">
                      <SignDisc sign={sign} />
                      {st.star && (
                        <span className="clip-row-star" aria-hidden="true">
                          *
                        </span>
                      )}
                    </span>
                    <span className="clip-row-txt">
                      {/* Geschäftsnummer im Linknamen: gleiche Titel bleiben unterscheidbar (WCAG 2.4.4) */}
                      <span className="clip-row-meta">
                        {m.stories.councilShort[COUNCIL[it.council]]}
                        {' · '}
                        {it.number}
                        {vote && (
                          <>
                            {' · '}
                            <RowScore vote={vote} cls={it.class} yesMeans={yesMeans} />
                          </>
                        )}
                        {it.date != null && !legacy && ` · ${dayShort(it.date, m, year)}`}
                      </span>
                      <span className="clip-row-name" title={`${it.number} ${title}`}>
                        <span className="visually-hidden">{`${word}${m.punct.colon}`}</span>
                        {shortOf(it.title, lang, it.businessType).text}
                        {st.star && <span className="visually-hidden">{` (${m.stories.starNote})`}</span>}
                      </span>
                      <DraftLine decree={decree} word={word} draft={draft} title={title} />
                      {legacy ? (
                        <span className="clip-row-meta">
                          {m.stories.sessionList.status(sign === 'pending' ? 'difference' : sign, st.council ? name(st.council) : null, st.date ? dayShort(st.date, m, year) : null, partial, initOf(it))}
                        </span>
                      ) : (
                        (other || nextWord) && (
                          <span className="clip-row-meta">
                            {other && st.council && m.stories.clip.headSmall(name(st.council), word, false)}
                            {other && nextWord && ' · '}
                            {nextWord}
                          </span>
                        )
                      )}
                    </span>
                  </Link>
                ),
              }
            }}
          />
          {starred && <p className="clip-note" aria-hidden="true">{`* ${m.stories.starNote}`}</p>}
          <p className="clip-note">{complete ? m.stories.clip.also.complete(stack.kind === 'day') : <Link href={sessionPagePath(lang, stories.sessionId)}>{`${m.stories.toSession} →`}</Link>}</p>
        </RunList>
        <Foot stories={stories} />
      </div>
    </>
  )
}

// --- Häufigste Mehrheit -------------------------------------------------------------------------

// Nur zur Einordnung und nur in der Folge der Session: je Rat das häufigste Muster als Chips, die Anzahl
// und der Anteil (nur, wenn der Export ihn liefert). Der Vergleich mit früheren Sessionen nur als Satz und
// nur, wenn scale.position ausserhalb des Bands meldet; nie selbst gegen min und max verglichen.
function Pattern({ card, ctx, H, titleId }: BodyProps & { card: StoryPattern }) {
  const { lang, m } = useI18n()
  const { stories, done } = ctx
  const g = m.stories.ig.matters
  return (
    <>
      <div className="clip-up tone-red">
        <Kick left={m.stories.clip.context} />
        <H id={titleId} className="clip-title" {...at('big', 'word')}>
          {m.stories.pattern.plain(done)}
        </H>
      </div>
      <div className="clip-low">
        {COUNCILS.map((c) => {
          const p = card.councils[c]
          const top = p?.top
          if (!p || !top || !stories.councils[c]) return null
          const abbr = (code: GroupCode) => abbrOf(stories, c, code, lang)
          const share = top.share != null ? pct(top.share, m) : null
          const tied = top.tie ? m.sessionPage.majTied(1) : null
          const sc = !p.belowMinimum && !top.tie ? top.scale : null
          const compare = sc && (sc.position === 'above' || sc.position === 'below') ? g.compare(sc.position, sc.basis, pctNum(sc.min), pct(sc.max, m)) : null
          const order = stories.councils[c]?.displayOrder ?? []
          const codes = [...top.majority, ...top.others].sort((a, b) => order.indexOf(a) - order.indexOf(b))
          return (
            <section key={c} className="clip-pat">
              <p className="clip-label" {...at('fade', c)}>
                {m.council[COUNCIL[c]]}
              </p>
              <p className="visually-hidden">{`${g.top(m.council[COUNCIL[c]])}${m.punct.colon}${g.topLine(listJoin(top.majority.map(abbr), m), top.count, p.counted, share, tied)}`}</p>
              <div {...at('fade', c)}>
                <Chips phase={`${c}-on`} groups={codes.map((code) => ({ code, text: abbr(code), on: top.majority.includes(code) }))} />
              </div>
              <p className="clip-sent num" aria-hidden="true" {...at('jump', `${c}-num`)}>
                {m.stories.clip.counted(top.count, p.counted, share, tied)}
              </p>
              {compare && (
                <p className="clip-small" {...at('fade', 'compare')}>
                  {compare}
                </p>
              )}
            </section>
          )
        })}
        <p className="clip-note" {...at('fade', 'compare')}>
          {m.stories.clip.countedNote}
        </p>
        <Gap />
        <Foot stories={stories} />
      </div>
    </>
  )
}

// --- Schluss ------------------------------------------------------------------------------------

// Schluss (A107): Wortmarke, «Wer mit wem?», vier Wege auf die Website (Session hervorgehoben, erstes
// Hauptgeschäft der Folge, Geschäfte der Session, Methode), Hinweis und Bundeshaus. Ohne Bewegung: Die
// Absprünge sind Bedienelemente und stehen sofort.
function Outro({ ctx, H, titleId }: BodyProps) {
  const { lang, m } = useI18n()
  const { stories, stack } = ctx
  const first = stack.cards.find((x): x is StoryDecision => x.type === 'decision') ?? stack.cards.flatMap((x) => (x.type === 'sessionDecisions' ? x.items.slice(0, 1) : []))[0]
  const o = m.stories.ig.outro
  const links = [
    { key: 'session', href: sessionPagePath(lang, stories.sessionId), name: sessionTitle(stories, lang, m), sub: o.session },
    ...(first ? [{ key: 'business', href: bizHref(ctx, lang, first.businessId), name: shortOf(first.title, lang, first.businessType).text, sub: o.business }] : []),
    { key: 'list', href: sessionBusinessesPath(lang, stories.sessionId), name: o.list, sub: o.listSub },
    { key: 'method', href: sectionPath(lang, 'method'), name: o.method, sub: o.methodSub },
  ]
  return (
    <div className="clip-full tone-red">
      <LazyBundeshaus className="clip-bh" />
      <div className="clip-col">
        <p className="st-outro-mark" aria-hidden="true">
          <BrandMark className="brand-mark" />
          <BrandName name={m.brand} />
        </p>
        <H id={titleId} className="clip-title big">
          {o.title}
        </H>
        <p className="clip-sent">{o.lead}</p>
        <ul className="st-outro-links">
          {links.map((l, i) => (
            <li key={l.key}>
              <Link className={`st-outro-link${i === 0 ? ' on' : ''}`} href={l.href}>
                <span className="st-outro-txt">
                  <strong>{l.name}</strong>
                  <span>{l.sub}</span>
                </span>
                <span className="st-outro-arrow" aria-hidden="true">
                  →
                </span>
              </Link>
            </li>
          ))}
        </ul>
        <Gap />
        <p className="clip-src solo">{o.note}</p>
      </div>
    </div>
  )
}
