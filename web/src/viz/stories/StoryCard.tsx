import { type CSSProperties, type ReactNode, type RefObject, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { BusinessAcross, CouncilKey, DraftText, GroupCode, LocalizedText, Stories, StoryCard, StoryDecision, StoryPattern, StoryStack, StoryVote } from '../../data/types'
import { formatDay, listJoin, pct, pick, useI18n } from '../../i18n'
import type { Messages } from '../../i18n'
import { Link } from '../../layout/Link'
import { COUNCILS } from '../../lib/combined'
import { groupColor } from '../../lib/groups'
import { businessPath, sectionPath, sessionBusinessesPath, sessionPagePath, storiesPath } from '../../lib/route'
import { ShareMenu } from '../../layout/ShareMenu'
import { sessionTitle } from '../../lib/sessions'
import {
  type DecisionSay,
  type Matter,
  type StoryOutro,
  type ViewCard,
  dayNum,
  majoritySide,
  sessionMatters,
  type DecisionSign,
  type InitKind,
  cardSplit,
  cardTone,
  decisionSay,
  decisionSign,
  draftNumbersIn,
  headlineCards,
  initKind,
  listDraft,
  longName,
  multiDraft,
  otherCouncil,
  scoreMode,
  sessionStatus,
  shortName,
  isBill,
  showDraft,
  voteVerdict,
} from '../../lib/stories'
import { useBusiness, useBusinesses } from '../../lib/useReport'
import { PlayPauseButton } from '../PlayPauseButton'
import { TopicIcon } from '../Topics'
import { LazyBundeshaus } from './lazy'
import { BrandMark, BrandName } from '../../layout/BrandMark'
import { DecisionMark, KeyMark, StoryBoxes, StoryHall } from './figures'
import { FitList } from './FitList'
import { boxLayout, cardAnchor, dayShort, standOfStories, storyParam, voteSeats } from './helpers'
import { useStoriesStandHeads } from '../../lib/standHeads'

// Eine Karte der Session-Stories (Tafeln StoriesTag, StoriesFarben, StoriesQuer; Runde 4, 12.12.2026;
// Karten mit Entscheiden ab Regeln 0.15.0, Spec Stories 2 Abschnitt 5, 14.12.2026).
// Kopf: Fortschritt (nur im Betrachter), Rat und Tag, Anhalten und Schliessen. Darunter Kicker, Titel aus
// fester Vorlage oder Kurzname, höchstens eine grosse Zahl und ein Bild, das die Aussage trägt. Fuss: Link
// und Quelle mit Abrufzeit («Vorläufig» nur bei vorläufigen Daten). Fläche nach Kartentyp (cardTone).

const COUNCIL: Record<CouncilKey, 'NR' | 'SR'> = { nr: 'NR', sr: 'SR' }

export interface CardContext {
  stories: Stories
  stack: StoryStack
  done: boolean // Session vorbei: keine «bisher»-Wörter
  today: string // heute in Zürich (JJJJ-MM-TT): vergangener Tag in der Vergangenheitsform
  index?: number // Stelle der Karte im Stapel (ab 0), für ihre Adresse; im Betrachter aus controls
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
  onMenu?: (open: boolean) => void // Teilen-Menü offen: Füllen ruht wie bei held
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
  heading = 'h3',
}: {
  card: ViewCard
  ctx: CardContext
  quer: boolean
  controls?: CardControls
  heading?: 'h2' | 'h3'
}) {
  if (card.type === 'outro') return <OutroCard card={card} ctx={ctx} quer={quer} controls={controls} heading={heading} />
  return <DataCard card={card} ctx={ctx} quer={quer} controls={controls} heading={heading} />
}

// Kopf der Karte im Betrachter: Fortschritt, Teilen, Anhalten und Schliessen (Tafeln IG*: Rat und Tag
// stehen im Kicker der Karte, nicht doppelt im Kopf). Auf der Seite eines Stapels ohne Kopf.
function CardTop({ c, at, stories, stack }: { c?: CardControls; at: number | undefined; stories: Stories; stack: StoryStack }) {
  const { lang, m } = useI18n()
  if (!c) return null
  return (
    <header className="st-top">
      {/* Fortschritt nur als Bild: blättern über Pfeile, Tasten, Wischen und Tippen; die Stelle sagt die Ansage */}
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
      <div className="st-headrow">
        <div className="st-btns">
          {at != null && (
            <ShareMenu
              anchor={cardAnchor(at)}
              path={storiesPath(lang, stories.sessionId, stack.id)}
              title={m.stories.goTo(at + 1, c.count)}
              iconOnly
              className="st-btn st-share"
              layer
              onOpenChange={c.onMenu}
            />
          )}
          {!c.reduced && (
            <PlayPauseButton playing={c.playing} onClick={c.onToggle} className="st-btn" labels={{ play: m.stories.play, pause: m.stories.pause }} />
          )}
          <button type="button" className="st-btn st-close" onClick={c.onClose} aria-label={m.stories.close} title={m.stories.close}>
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
              <path d="M3 3l10 10M13 3L3 13" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  )
}

// Fuss: im Betrachter hochkant die Pfeile mit dem Link dazwischen, darunter Wortmarke links und rechts
// Quelle mit Stand (ein Wert für alle Räte, A101) und die Adresse (Tafeln IG*). Schluss: nur der Hinweis.
function CardFoot({
  c,
  href,
  linkText,
  tab,
  src,
  logo = true,
}: {
  c?: CardControls
  href: string | null
  linkText: string
  tab: number | undefined
  src: ReactNode
  logo?: boolean
}) {
  const { m } = useI18n()
  const arrows = !!c?.footArrows
  return (
    <footer className="st-foot">
      {(arrows || href) && (
        <div className="st-foot-row">
          {arrows && (
            <button type="button" className="st-arrow prev" onClick={c!.onPrev} disabled={c!.index === 0} aria-label={m.stories.prev}>
              <Chevron dir={-1} />
            </button>
          )}
          {href && (
            <Link className="st-link" href={href} tabIndex={tab}>
              {linkText}
              {' →'}
            </Link>
          )}
          {arrows && (
            <button type="button" className="st-arrow next" onClick={c!.onNext} disabled={c!.index === c!.count - 1} aria-label={m.stories.next}>
              <Chevron dir={1} />
            </button>
          )}
        </div>
      )}
      {/* Wortmarke und Quelle in einer Zeile (Tafeln IG*): die Karte trägt ihren Absender auch geteilt */}
      <div className={`st-src-row${logo ? '' : ' st-src-only'}`}>
        {logo && (
          <span className="st-logo" aria-hidden="true">
            <BrandMark className="brand-mark" />
            <BrandName name={m.brand} />
          </span>
        )}
        {src}
      </div>
    </footer>
  )
}

// Quelle und Stand rechts im Fuss: «Quelle: Parlamentsdienste · Stand …», darunter fett die Adresse;
// bei vorläufigen Daten «Vorläufig» davor
function SourceLines({ stories }: { stories: Stories }) {
  const { m } = useI18n()
  const stand = standOfStories(useStoriesStandHeads(stories), m)
  if (!stand) return null
  return (
    <p className="st-src">
      {m.stories.ig.source(stand)}
      <br />
      {stories.status === 'provisional' && `${m.stories.ig.provisional} · `}
      <strong>{m.stories.ig.site}</strong>
    </p>
  )
}

function DataCard({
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
  const sofar = card.scope === 'sofar'
  const sessionHref = sessionPagePath(lang, stories.sessionId)
  // Entscheidkarte: Schale des Geschäfts für die Anzahl Entwürfe (lädt einmal je Schale)
  const biz = useBusiness(card.type === 'decision' ? String(card.businessId) : null)
  const business = biz?.state === 'ready' ? biz.data : biz?.state === 'error' ? null : undefined
  // Einordnung, «bisher» und «Wer mit wem»: Schalen der genannten Geschäfte für die Anzahl Entwürfe
  const matters = card.type === 'pattern' ? sessionMatters(stories, stack.date) : []
  const shells = useBusinesses(
    card.type === 'overview' && card.scope === 'day'
      ? headlineCards(card, stack.cards).map((d) => d.businessId)
      : card.type === 'sessionDecisions'
        ? card.items.map((x) => x.businessId)
        : [],
  )
  const draftsOf = (id: number): number | null => {
    const s = shells.get(id)
    return s?.business.drafts ? s.business.drafts.length : null
  }
  const c = controls
  const tab = c && !c.active ? -1 : undefined
  const at = ctx.index ?? c?.index
  const bizHref = (id: number) => `${businessPath(lang, id)}${at != null ? `?story=${storyParam(stories.sessionId, stack.id, at)}` : ''}`
  const body = cardBody(card, { stories, stack, done, today, lang, m, sofar, business, draftsOf, tab, sessionHref, bizHref, matters })
  // «Wer mit wem» (pattern) quer als eine Fläche mit Liste wie «Ausserdem»
  const split = quer && cardSplit(card) && card.type !== 'pattern'
  // Daten auf Weiss. Hochkant teilen sich Karten ausser der Einordnung in eine
  // farbige obere Fläche (Entscheid Cornflower, übrige Rot) mit Titel und eine weisse untere mit Zahl und Bild.
  // Quer bleibt eine Fläche je Karte; nur die Entscheidkarte ist dort dunkel (Fraktionsfarben der dunklen Stufe).
  const duo = !split && tone !== 'overview'
  const dark = split && tone === 'result'
  // Entscheidkarte quer: Legende beim Halbrund, damit die Aussage (Resultat, Fraktionen) Platz hat
  const keyLeft = split && card.type === 'decision' && !!body.lower
  const textRef = useRef<HTMLDivElement>(null)
  // Inhalt rechts hängt auch an der Schale des Geschäfts (Entwurf, Satz): neu messen, sobald sie geladen ist
  const fit = useTextFit(textRef, split, `${lang}|${card.type}|${body.title}|${biz?.state ?? ''}`)

  const top = <CardTop c={c} at={at} stories={stories} stack={stack} />
  // Kapsel «bisher» nur, wo der Kicker es nicht schon sagt
  const capsule = sofar && card.type !== 'pattern'
  const titleBlock = (
    <>
      {capsule ? (
        <p className="st-capsule">
          <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false">
            <circle cx="8" cy="8" r="6.2" />
            <path d="M8 4.6V8l2.4 1.6" />
          </svg>
          {m.stories.sofar(done)}
        </p>
      ) : (
        body.kicker && (
          <p className="st-kick">
            <span>{body.kicker}</span>
            {body.kickEnd && <span className="st-kick-end">{body.kickEnd}</span>}
          </p>
        )
      )}
      {body.sign}
      <Heading className={`st-title${body.titleFull ? ' st-title-full' : ''}${body.titleLong ? ' st-title-long' : ''}`}>{body.title}</Heading>
      {body.sub && <div className="st-sub">{body.sub}</div>}
    </>
  )
  // Bundeshaus als Wasserzeichen: Titelkarte hinter dem Text, Entscheid oben rechts in der farbigen Fläche
  const watermark = card.type === 'overview' || card.type === 'decision'

  return (
    <article
      className={`st-card st-ig tone-${tone}${dark ? ' st-dark' : ''}${quer ? ' st-quer' : ' st-hoch'}${split ? ' st-split' : ''}${fit ? ` st-fit-${fit}` : ''} st-type-${card.type}`}
      lang={lang}
    >
      {watermark && !duo && <LazyBundeshaus className="st-bh" />}
      {duo ? (
        <div className="st-upper">
          {watermark && <LazyBundeshaus className="st-bh" />}
          {top}
          <div className="st-text">{titleBlock}</div>
        </div>
      ) : (
        top
      )}
      <div className={duo ? 'st-lower' : 'st-rest'}>
        <div className="st-body">
          <div className="st-text" ref={textRef}>
            {!duo && titleBlock}
            {body.big}
            {split && body.note}
            {split && !keyLeft && body.key}
          </div>
          {split && body.lower ? (
            <div className="st-figcol">
              {body.figure && <div className="st-fig">{body.figure}</div>}
              {keyLeft && body.key}
              {body.lower}
            </div>
          ) : (
            body.figure && <div className="st-fig">{body.figure}</div>
          )}
          {!split && body.note}
          {!split && body.key}
          {!split && body.lower}
        </div>
        <CardFoot c={c} href={body.href ?? sessionHref} linkText={body.linkText ?? m.stories.toSession} tab={tab} src={<SourceLines stories={stories} />} />
      </div>
    </article>
  )
}

// Schlusskarte (Tafel IG7Schluss): Wortmarke gross, «Wer mit wem?», vier Wege auf die Website (Session
// hervorgehoben, Hauptgeschäft des Stapels, Geschäfte der Session, Methode), unten der Hinweis und das
// Bundeshaus als Wasserzeichen
function OutroCard({ card, ctx, quer, controls, heading: Heading = 'h3' }: { card: StoryOutro; ctx: CardContext; quer: boolean; controls?: CardControls; heading?: 'h2' | 'h3' }) {
  const { lang, m } = useI18n()
  const { stories, stack } = ctx
  const c = controls
  const tab = c && !c.active ? -1 : undefined
  const at = ctx.index ?? c?.index
  // Hauptgeschäft: der erste Hauptentscheid des Tages, bei «bisher» der erste Eintrag der Liste
  const first =
    stack.cards.find((x): x is StoryDecision => x.type === 'decision') ??
    stack.cards.flatMap((x) => (x.type === 'sessionDecisions' ? x.items.slice(0, 1) : []))[0]
  const bizHref = (id: number) => `${businessPath(lang, id)}${at != null ? `?story=${storyParam(stories.sessionId, stack.id, at)}` : ''}`
  const o = m.stories.ig.outro
  const links = [
    { key: 'session', href: sessionPagePath(lang, stories.sessionId), name: sessionTitle(stories, lang, m), sub: o.session },
    ...(first ? [{ key: 'business', href: bizHref(first.businessId), name: shortOf(first.title, lang, first.businessType).text, sub: o.business }] : []),
    { key: 'list', href: sessionBusinessesPath(lang, stories.sessionId), name: o.list, sub: o.listSub },
    { key: 'method', href: sectionPath(lang, 'method'), name: o.method, sub: o.methodSub },
  ]
  return (
    <article className={`st-card st-ig tone-overview${quer ? ' st-quer' : ' st-hoch'} st-type-outro`} lang={lang} data-scope={card.scope}>
      <LazyBundeshaus className="st-bh" />
      <CardTop c={c} at={at} stories={stories} stack={stack} />
      <div className="st-body">
        <div className="st-text">
          <p className="st-outro-mark" aria-hidden="true">
            <BrandMark className="brand-mark" />
            <BrandName name={m.brand} />
          </p>
          <Heading className="st-title">{o.title}</Heading>
          <p className="st-sub">{o.lead}</p>
        </div>
        <ul className="st-outro-links">
          {links.map((l, i) => (
            <li key={l.key}>
              <Link className={`st-outro-link${i === 0 ? ' on' : ''}`} href={l.href} tabIndex={tab}>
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
      </div>
      <CardFoot c={c} href={null} linkText="" tab={tab} logo={false} src={<p className="st-src">{o.note}</p>} />
    </article>
  )
}

// Aussage rechts auf Querkarten hat feste Höhe: passt sie nicht, wird der Titel stufenweise kleiner
// (st-fit-1 bis FIT_MAX), bis Resultat, Fraktionszeile und Legende ganz sichtbar sind (Review R10). Erst
// zeichnen, vor dem Malen messen; bei neuer Grösse der Karte von vorn.
const FIT_MAX = 4

function useTextFit(ref: RefObject<HTMLDivElement | null>, on: boolean, sig: string): number {
  // n: Zähler der Messungen; eine neue Grösse misst immer neu, auch auf Stufe 0 (etwa Karte erst verborgen)
  const [state, setState] = useState<{ sig: string; level: number; n: number }>({ sig, level: 0, n: 0 })
  const level = on && state.sig === sig ? state.level : 0
  // Schriften laden nach: danach neu messen
  const [fonts, setFonts] = useState(0)
  useEffect(() => {
    const f = typeof document !== 'undefined' ? document.fonts : undefined
    if (!on || !f) return
    let live = true
    const bump = () => live && setFonts((n) => n + 1)
    void f.ready.then(bump)
    f.addEventListener('loadingdone', bump)
    return () => {
      live = false
      f.removeEventListener('loadingdone', bump)
    }
  }, [on])
  useLayoutEffect(() => {
    const el = ref.current
    if (!on || !el || level >= FIT_MAX) return
    const over = el.scrollHeight > el.clientHeight
    if (over) setState((s) => ({ sig, level: level + 1, n: s.n }))
  }, [on, sig, level, ref, fonts, state.n])
  useEffect(() => {
    const box = ref.current?.parentElement
    if (!on || !box || typeof ResizeObserver === 'undefined') return
    let last = `${box.clientWidth}x${box.clientHeight}`
    const ro = new ResizeObserver(() => {
      const now = `${box.clientWidth}x${box.clientHeight}`
      if (now === last) return
      last = now
      setState((s) => ({ sig: s.sig, level: 0, n: s.n + 1 }))
    })
    ro.observe(box)
    return () => ro.disconnect()
  }, [on, ref])
  return level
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
  kickEnd?: string // rechts im Kicker (Entscheid: Geschäftsnummer)
  sign?: ReactNode // Entscheidkarte: grosses Zeichen mit Wort über dem Kurznamen
  title: string
  titleFull?: boolean // Kurzname = ganzer Titel: höchstens zwei Zeilen
  titleLong?: boolean // langer Kurzname: eine Schriftstufe kleiner statt gekürzt (Review R11)
  sub?: ReactNode
  big?: ReactNode
  figure: ReactNode
  note?: ReactNode
  key?: ReactNode
  lower?: ReactNode // unter dem Bild (quer in der Bildspalte), z. B. KI-Satz und amtlicher Titel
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
  business: BusinessAcross | null | undefined // Schale des Geschäfts der Entscheidkarte, undefined solange sie lädt
  draftsOf: (businessId: number) => number | null // Anzahl Entwürfe aus der Schale (Einordnung, «bisher»), null solange unbekannt
  tab: number | undefined // -1 für Links in Karten, die im Betrachter nicht vorne liegen
  sessionHref: string
  bizHref: (businessId: number) => string // Geschäftsseite mit Rückweg zur Karte
  matters: Matter[] // «Wer mit wem»: Hauptentscheide der Session bis zum Stapeltag mit ihrer Abstimmung
}

// Ständerat im Halbrund der Entscheidkarte: 46 Sitze in drei Reihen (Darstellung)
const SR_ROWS = 3
// Themenfelder auf der Entscheidkarte nur als kleine Marke: höchstens so viele, danach «+n»
const TOPIC_MARKS = 3
// Entwurfstitel auf der Entscheidkarte immer ganz (er ist das, was entschieden wurde); ab so vielen Zeichen
// eine Schriftstufe kleiner statt gekürzt
const DRAFT_LONG = 120
// Spalten im Kästchenfeld «Der ganze Tag» (ein Rat; zwei Räte je die Hälfte)
const WHOLE_COLS = 12

const shortOf = (title: LocalizedText, lang: 'de' | 'fr' | 'it', type?: { code?: string } | null) =>
  shortName(pick(title, lang), lang, isBill(type))
// Entwurfstitel nur in der Sprache der Seite (fehlt er dort, kein Entwurf; amtlich unverändert)
const draftOf = (title: DraftText | null, lang: 'de' | 'fr' | 'it') => title?.[lang] ?? ''

function cardBody(card: StoryCard, x: BodyCtx): Body {
  const { stories, lang, m, sofar, done } = x
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  // Entscheid nur einer Vorlage eines Geschäfts mit mehreren Entwürfen
  const partial = (it: { businessId: number; draft: StoryDecision['draft'] }) => multiDraft(it.draft, x.draftsOf(it.businessId), draftNumbersIn(stories, it.businessId))
  switch (card.type) {
    case 'overview': {
      const past = done
      const sitting = COUNCILS.filter((c) => card.councils[c]?.sitting)
      const heads = card.scope === 'day' ? headlineCards(card, x.stack.cards) : []
      // Tag (Tafel IG1Titel): Session und Sitzungstag als Kicker, das Datum gross, darunter der Satz und
      // die Hauptentscheide mit ihrem Zeichen. «bisher» behält Titel und Stand der Session.
      const isDay = card.scope === 'day' && !!x.stack.date
      const date = isDay ? weekdayDay(x.stack.date, m) : ''
      return {
        kicker: isDay ? m.stories.dayKick(sessionTitle(stories, lang, m), card.sittingDay) : sessionTitle(stories, lang, m),
        title: isDay ? date.charAt(0).toUpperCase() + date.slice(1) : m.stories.overview(past),
        sub: (
          <>
            <span className="st-sub-line">
              {isDay ? (sitting.length ? m.stories.ig.titleSub(sitting.map(name)) : m.stories.overview(past)) : m.stories.overviewLine(sofar, card.sittingDay, card.week, card.weeks, formatDay(stories.end, m))}
            </span>
            {heads.length > 0 && (
              <span className="st-heads" role="list" aria-label={m.stories.headlines}>
                {heads.map((d) => {
                  const sign = decisionSign(d.class)
                  const short = shortOf(d.title, lang).text
                  const small = (star = '') => m.stories.ig.headSmall(name(d.council), sign, partial(d), star, initKind(d.businessType))
                  return (
                    <span key={`${d.council}-${d.businessId}-${d.draft.number}`} className={`st-head-line${longName(short) ? ' st-head-long' : ''}`} role="listitem">
                      <SignDisc sign={sign} m={m} />
                      <span className="st-head-txt">
                        {d.basis === 'vote' ? (
                          // nach Abstimmung: Stern nach dem Wort des Entscheids, Vorleser hören den Hinweis
                          <>
                            <span className="st-head-small" aria-hidden="true">
                              {small('*')}
                            </span>
                            <span className="visually-hidden">{`${small()} (${m.stories.headlinePending})`}</span>
                          </>
                        ) : (
                          <span className="st-head-small">{small()}</span>
                        )}
                        <span className="visually-hidden">{m.punct.colon}</span>
                        <span className="st-head-name">{short}</span>
                      </span>
                    </span>
                  )
                })}
              </span>
            )}
          </>
        ),
        // Tafel IG1Titel: kein Halbrund auf der Titelkarte (16.12.2026, zu viel Information)
        figure: null,
        // Fussnote zum Stern (Review R12): nur, wenn eine Zeile nach Abstimmung steht; Vorleser hören den
        // Hinweis schon in der Zeile
        key: heads.some((d) => d.basis === 'vote') ? (
          <p className="st-key st-starnote" aria-hidden="true">
            {`* ${m.stories.starNote}`}
          </p>
        ) : undefined,
        note: sitting.length ? (
          <p className="visually-hidden">
            {m.stories.overviewSentence(sofar ? formatDay(x.stack.date, m) : weekdayDay(x.stack.date, m), sitting.map(name), past || x.stack.date < x.today)}
          </p>
        ) : undefined,
      }
    }
    case 'decision':
      return decisionBody(card, x)
    case 'wholeDay': {
      const rows = COUNCILS.flatMap((c) => (card.councils[c] ? [{ c, ...card.councils[c]! }] : []))
      const one = rows.length === 1
      // Ein Geschäft, viele Abstimmungen: dichteres Feld als bei mehreren Geschäften (mindestens WHOLE_COLS Spalten)
      const base = boxLayout(rows.map((r) => ({ perBusiness: [{ votes: r.votes }] })))
      const cols = Math.max(base.cols, one ? WHOLE_COLS : WHOLE_COLS / 2)
      const lay = { ...base, cols, rows: Math.max(1, Math.ceil(Math.max(...rows.map((r) => r.votes)) / cols)) }
      return {
        kicker: one ? `${name(rows[0].c)} · ${m.stories.kick.wholeDay}` : m.stories.kick.wholeDay,
        title: one ? m.stories.wholeDay.title(shortOf(rows[0].title, lang).text) : m.stories.wholeDay.titleBoth,
        sub: one ? `${m.stories.wholeDay.votes(rows[0].votes)} · ${m.stories.wholeDay.debateDay(rows[0].debateDay)}` : undefined,
        figure: (
          <div className="st-votes">
            {rows.map((r, i) => (
              <div key={r.c} className="st-votes-col">
                {!one && (
                  <>
                    <p className="st-label">{name(r.c)}</p>
                    <p className="st-whole-name">{shortOf(r.title, lang).text}</p>
                    <p className="st-small">
                      {m.stories.wholeDay.votes(r.votes)} · {m.stories.wholeDay.debateDay(r.debateDay)}
                    </p>
                  </>
                )}
                <StoryBoxes cells={lay.cells[i]} cols={lay.cols} rows={lay.rows} label={m.stories.wholeDay.boxAria(name(r.c), r.votes, pick(r.title, lang))} />
                {!one && r.closest && <p className="st-small">{closestLine(r.closest, m)}</p>}
              </div>
            ))}
          </div>
        ),
        note: (
          <div className="st-note">
            {one && rows[0].closest && <p className="st-small">{closestLine(rows[0].closest, m)}</p>}
            {rows.map((r) => (
              <p key={r.c} className="st-line st-line-2" title={pick(r.title, lang)}>
                {r.number} {pick(r.title, lang)}
              </p>
            ))}
          </div>
        ),
        key: (
          <p className="st-key">
            <span className="st-key-box" aria-hidden="true" />
            {m.stories.wholeDay.boxKey}
          </p>
        ),
        href: one ? x.bizHref(rows[0].businessId) : undefined,
        linkText: one ? m.stories.toBusiness : undefined,
      }
    }
    case 'alsoDecided': {
      // Tafel IG5Ausserdem: eine Liste ohne Ratsüberschrift, je Eintrag das Zeichen im Kreis, darüber klein
      // Rat, Nummer und Ja : Nein, dann der amtliche Titel. Mehrere Vorlagen desselben Geschäfts mit
      // derselben Klasse im selben Rat nur einmal (die erste).
      const seen = new Set<string>()
      const items = card.items.filter((it) => {
        const k = `${it.council}|${it.number}|${it.class}`
        if (seen.has(k)) return false
        seen.add(k)
        return true
      })
      const pending = items.some((i) => i.basis === 'vote')
      const date = weekdayDay(x.stack.date, m)
      return {
        kicker: date.charAt(0).toUpperCase() + date.slice(1),
        title: m.stories.also.title,
        figure: (
          <FitList
            wrapClass="st-dlist-wrap"
            listClass="st-dlist st-alist"
            more={m.stories.more}
            moreAria={m.stories.moreAria}
            moreHref={x.sessionHref}
            tabIndex={x.tab}
            groups={[
              {
                key: 'all',
                items: items.map((it) => {
                  const title = pick(it.title, lang)
                  const sign = decisionSign(it.class)
                  const mode = it.vote ? scoreMode(it.class, it.yesMeans, it.vote.outcome) : 'normal'
                  return {
                    key: `${it.council}-${it.businessId}-${it.draft.number}`,
                    node: (
                      <>
                        {/* Stern am Zeichen statt am Namen: der Name kann gekürzt sein, der Stern fällt nie weg */}
                        <span className="st-dsign">
                          <SignDisc sign={sign} m={m} />
                          {it.basis === 'vote' && (
                            <span className="st-dstar" data-star="" aria-hidden="true">
                              *
                            </span>
                          )}
                        </span>
                        {/* Geschäftsnummer im Linknamen: gleiche Titel bleiben unterscheidbar (WCAG 2.4.4, Review R13) */}
                        <Link className="st-dtext st-dlink" href={x.bizHref(it.businessId)} tabIndex={x.tab}>
                          <span className="st-dmeta">
                            {name(it.council)}
                            {' · '}
                            <span className="st-dnum">{it.number}</span>
                            {it.vote && mode === 'bare' ? (
                              // Ja-Bedeutung unbekannt und Zeichen passt nicht zum Ergebnis: Stimmen mit Wort (Review R14)
                              <>
                                <span aria-hidden="true">{` · ${m.stories.scoreWords.yes(it.vote.yes)} · ${m.stories.scoreWords.no(it.vote.no)}`}</span>
                                <span className="visually-hidden">{`, ${m.stories.scoreBare(it.vote.yes, it.vote.no)}`}</span>
                              </>
                            ) : (
                              it.vote && (
                                <>
                                  <span aria-hidden="true" className="num">
                                    {' · '}
                                    <Score yes={it.vote.yes} no={it.vote.no} />
                                    {mode === 'reject' && ` · ${m.stories.yesReject}`}
                                  </span>
                                  <span className="visually-hidden">
                                    {`, ${mode === 'reject' ? m.stories.scoreAriaReject(it.vote.yes, it.vote.no, it.vote.outcome) : m.stories.scoreAria(it.vote.yes, it.vote.no, m.stories.outcome[it.vote.outcome])}`}
                                  </span>
                                </>
                              )
                            )}
                          </span>
                          <span className="st-dname" title={`${it.number} ${title}`}>
                            <span className="visually-hidden">{m.stories.sign[sign]}{m.punct.colon}</span>
                            {title}
                            {it.basis === 'vote' && <span className="visually-hidden">{` (${m.stories.also.pending})`}</span>}
                          </span>
                        </Link>
                      </>
                    ),
                  }
                }),
              },
            ]}
          />
        ),
        key: <GlyphKey m={m} pending={pending ? m.stories.also.pending : null} />,
      }
    }
    case 'sessionDecisions': {
      const year = x.stack.date.slice(0, 4)
      const rows = card.items.map((it) => ({ it, st: sessionStatus(it) }))
      const starred = rows.some((r) => r.st.k === 'vote')
      return {
        kicker: m.stories.kick.sessionDecisions(done),
        title: m.stories.sessionList.title(done),
        figure: (
          <FitList
            wrapClass="st-dlist-wrap"
            listClass="st-dlist st-slist"
            more={m.stories.more}
            moreAria={m.stories.moreAria}
            moreHref={x.sessionHref}
            tabIndex={x.tab}
            groups={[
              {
                key: 'all',
                items: rows.map(({ it, st }) => {
                  const title = pick(it.title, lang)
                  const draft = draftOf(it.draft.title, lang)
                  const sign = decisionSign(st.k === 'pending' ? it.class : st.cls)
                  const status =
                    st.k === 'pending'
                      ? m.stories.sessionList.pending
                      : m.stories.sessionList.status(sign, st.council ? name(st.council) : null, st.date ? dayShort(st.date, m, year) : null, partial(it), initKind(it.businessType))
                  return {
                    key: `${it.council}-${it.businessId}-${it.draft.number}`,
                    node: (
                      <>
                        <DecisionMark sign={sign} />
                        <Link className="st-dtext st-dlink" href={x.bizHref(it.businessId)} tabIndex={x.tab}>
                          <span className="st-dname" title={`${it.number} ${title}`}>
                            <span className="visually-hidden">{m.stories.sign[sign]}{m.punct.colon}</span>
                            {shortOf(it.title, lang, it.businessType).text}
                          </span>
                          {listDraft(draft, title) && (
                            <span className="st-ddraft" title={draft}>
                              {draft}
                            </span>
                          )}
                          <span className="st-dstatus">
                            {/* Geschäftsnummer im Linknamen (WCAG 2.4.4, Review R13) */}
                            <span className="st-dnum">{it.number}</span>
                            {' · '}
                            {status}
                            {st.k === 'vote' && (
                              <>
                                <span data-star="" aria-hidden="true">
                                  *
                                </span>
                                <span className="visually-hidden">{` (${m.stories.sessionList.votePending})`}</span>
                              </>
                            )}
                          </span>
                        </Link>
                      </>
                    ),
                  }
                }),
              },
            ]}
          />
        ),
        key: <SignKey m={m} pending={starred ? m.stories.sessionList.votePending : null} />,
      }
    }
    case 'pattern':
      return mattersBody(card, x)
  }
}

// Zeichenerklärung der Listen: Zeichen und Wort; Stern nur, wenn ein Eintrag nach Abstimmung steht
function SignKey({ m, pending }: { m: Messages; pending: string | null }) {
  return (
    <p className="st-key">
      {(['yes', 'no', 'agreed', 'difference'] as const).map((s) => (
        <span key={s} className="st-key-item">
          <DecisionMark sign={s} />
          {m.stories.sign[s]}
        </span>
      ))}
      {/* Stern nur, solange ein sichtbarer Eintrag einen hat (FitList kürzt; CSS :has, Review R16) */}
      {pending && (
        <span className="st-key-item st-key-star">
          <span aria-hidden="true">*</span>
          {pending}
        </span>
      )}
    </p>
  )
}

// partial: mehrere Entwürfe, der Satz gilt nur für diese Vorlage; label: amtlicher Typ (Postulat, Motion …)
function sayText(say: DecisionSay, m: Messages, partial: boolean, label: string | null, init: InitKind | null): string[] {
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const other = name(otherCouncil(say.council))
  if (say.k === 'vote') return [m.stories.say.vote(say.result, say.via, label)]
  const out = [m.stories.say.official(name(say.council), say.cls, other, partial, init)]
  if (say.next === 'agreed' || say.next === 'otherCouncil') out.push(m.stories.say.next(say.next, other, partial))
  return out
}

function closestLine(v: StoryVote, m: Messages): string {
  return m.stories.wholeDay.closest(`${v.result.yes}${m.stories.scoreSep}${v.result.no}`, m.stories.outcome[v.result.outcome])
}

// Entscheidkarte (Tafeln IG2 bis IG4): Kicker Rat · Entscheid mit der Geschäftsnummer rechts, Zeichen im
// Kreis mit Wort, Kurzname gross, «Vorlage: …» (nur bei mehreren Entwürfen), Satz aus class, basis und
// nextStep. Unten Ja : Nein mit dem Abstimmungstyp, die Fraktionszeile, das Halbrund der Abstimmung und
// die Legenden (Stimme, Fraktionen); der volle amtliche Titel klein, wenn der Kurzname ihn kürzt.
function decisionBody(card: StoryDecision, x: BodyCtx): Body {
  const { stories, lang, m, business } = x
  const c = card.council
  const council = m.council[COUNCIL[c]]
  const title = pick(card.title, lang)
  const short = shortName(title, lang)
  const draftTitle = draftOf(card.draft.title, lang)
  const draftCount = business?.business.drafts ? business.business.drafts.length : null
  const say = decisionSay(card)
  const partial = multiDraft(card.draft, draftCount, draftNumbersIn(stories, card.businessId))
  const typeLabel = card.businessType ? pick(card.businessType.label, lang) || null : null
  const vote = card.vote
  const abbr = (code: GroupCode) => abbrOf(stories, c, code, lang)
  // Was Ja hiess: normal, Ja = Ablehnung, oder ohne Angabe nicht passend (nur die Stimmen)
  const mode = vote ? scoreMode(card.class, card.yesMeans, vote.result.outcome) : 'normal'
  const verdict = vote && mode !== 'bare' ? verdictTitle(vote, abbr, m, mode === 'reject') : null
  const topics = card.topicFields.flatMap((id) => {
    const f = stories.topicFields.find((t) => t.id === id)
    return f ? [{ id, label: pick(f.label, lang) || id }] : []
  })
  const outcome = vote ? m.stories.outcome[vote.result.outcome] : ''
  const sign = decisionSign(card.class)
  const init = initKind(card.businessType)
  return {
    kicker: m.stories.kick.decision(council),
    kickEnd: card.number,
    sign: (
      <p className="st-sign-row" aria-hidden="true">
        <SignDisc sign={sign} m={m} />
        <span className="st-sign-word">{init && (sign === 'yes' || sign === 'no') ? m.stories.signWordInit[sign] : m.stories.signWord[sign]}</span>
      </p>
    ),
    title: short.text,
    titleFull: short.full,
    titleLong: longName(short.text),
    sub: (
      <>
        {showDraft(card.draft, title, draftTitle, draftCount) && (
          <span className={`st-draft${[...draftTitle].length > DRAFT_LONG ? ' st-draft-long' : ''}`}>{`${m.stories.ig.draft}${m.punct.colon}${draftTitle}`}</span>
        )}
        <span className="st-say">
          {sayText(say, m, partial, typeLabel, initKind(card.businessType)).join(' ')}
          {say.k === 'vote' && <span className="st-pending">{m.stories.say.pending}</span>}
        </span>
      </>
    ),
    big: !vote ? undefined : mode === 'bare' ? (
      <p className="st-score-sub st-score-bare num">{m.stories.scoreBare(vote.result.yes, vote.result.no)}</p>
    ) : (
      <>
        <p className="st-score-row">
          <span className="st-big st-big-dec num" aria-hidden="true">
            <Score yes={vote.result.yes} no={vote.result.no} />
          </span>
          <span className="visually-hidden">
            {mode === 'reject' ? m.stories.scoreAriaReject(vote.result.yes, vote.result.no, vote.result.outcome) : m.stories.scoreAria(vote.result.yes, vote.result.no, outcome)}
            {', '}
          </span>
          <span className="st-score-type">
            {m.guide.inType[vote.voteType]}
            {mode === 'reject' && ` · ${m.stories.yesReject}`}
          </span>
        </p>
        {verdict && <p className="st-verdict">{verdict}</p>}
      </>
    ),
    figure: vote ? (
      <div className="st-vote-hall">
        <StoryHall
          rows={c === 'sr' ? SR_ROWS : undefined}
          seats={voteSeats(vote)}
          labels={vote.groups.map((g) => ({ code: g.group, text: abbr(g.group) }))}
          showLabels={false}
          bottom
          front={[
            { mark: 'other', n: vote.seatsWithoutGroup, text: m.stories.other },
            { mark: 'president', n: vote.result.president, text: m.stories.president },
          ]}
          label={m.stories.hemiAria(
            council,
            vote.groups.map((g) => m.stories.groupVotes(abbr(g.group), g.yes, g.no, g.abstain, g.absent)).join(m.punct.semicolon),
            vote.seatsWithoutGroup,
            vote.result.president,
          )}
        />
      </div>
    ) : null,
    // Legenden wie auf der Tafel: Stimme (Form), darunter die Fraktionen (Fläche mit Kürzel)
    key: vote ? (
      <div className="st-keys" aria-hidden="true">
        <p className="st-key">
          <span className="st-key-item">
            <KeyMark mark="fill" />
            {m.stories.yes}
          </span>
          <span className="st-key-item">
            <KeyMark mark="ring" />
            {m.stories.no}
          </span>
          <span className="st-key-item">
            <KeyMark mark="pale" />
            {m.stories.abstain}
          </span>
          <span className="st-key-item">
            <KeyMark mark="away" />
            {m.stories.absent}
          </span>
        </p>
        <p className="st-key st-key-groups">
          {vote.groups.map((g) => (
            <span key={g.group} className="st-key-item">
              <KeyMark mark="fill" code={g.group} />
              {abbr(g.group)}
            </span>
          ))}
        </p>
      </div>
    ) : undefined,
    lower: (
      <div className="st-note st-dec-note">
        {!short.full && (
          <p className="st-line st-line-2" title={`${card.number} ${title}`}>
            {title}
          </p>
        )}
        {topics.length > 0 && (
          <p className="st-topic-marks">
            <span className="visually-hidden">{`${m.stories.topicMarks}${m.punct.colon}`}</span>
            {topics.slice(0, TOPIC_MARKS).map((t, i) => (
              <span key={t.id} className="st-topic-mark">
                <TopicIcon id={t.id} />
                {t.label}
                {i < Math.min(topics.length, TOPIC_MARKS) - 1 && <span className="visually-hidden">, </span>}
              </span>
            ))}
            {topics.length > TOPIC_MARKS && (
              <span className="st-topic-mark" title={topics.slice(TOPIC_MARKS).map((t) => t.label).join(', ')}>
                <span aria-hidden="true">{`+${topics.length - TOPIC_MARKS}`}</span>
                <span className="visually-hidden">{`, ${topics.slice(TOPIC_MARKS).map((t) => t.label).join(', ')}`}</span>
              </span>
            )}
          </p>
        )}
      </div>
    ),
    href: x.bizHref(card.businessId),
    linkText: m.stories.toBusiness,
  }
}

// Höchstens so viele Hauptentscheide auf der Karte «Wer mit wem» (Tafel IG6Sache), der Rest als Link
const MATTERS_MAX = 4

// «Wer mit wem – Geschäft für Geschäft» (Tafel IG6Sache, Entscheid A103): die Hauptentscheide der Session
// bis zum Stapeltag, je mit Rat, Tag, Entscheid, Ja : Nein, Kurzname und den Fraktionen (gefüllt: auf der
// Seite der Mehrheit, gestrichelt: nicht). Darunter die häufigste Mehrheit des ersten Rats mit Muster als
// Einordnung; der Vergleich mit früheren Sessionen als Satz ohne Band (Ausnahme zu A48), nur wenn
// scale.position ausserhalb des Bands meldet. Gleichstand auf Platz 1: «…, gleichauf mit einem weiteren
// Muster» (Export kennt nur tie, nicht die Zahl), dann ohne Vergleich.
function mattersBody(card: StoryPattern, x: BodyCtx): Body {
  const { stories, lang, m, done } = x
  const name = (c: CouncilKey) => m.council[COUNCIL[c]]
  const g = m.stories.ig.matters
  const rows = x.matters
  const shown = rows.slice(0, MATTERS_MAX)
  const ctxCouncil = COUNCILS.find((c) => card.councils[c]?.top && stories.councils[c])
  const p = ctxCouncil ? card.councils[ctxCouncil]! : null
  const top = p?.top ?? null
  let compare: string | null = null
  const sc = top && !p!.belowMinimum && !top.tie ? top.scale : null
  // Wort aus scale.position wie im Band (docs/ui.md), nie selbst gegen min und max verglichen
  if (sc && (sc.position === 'above' || sc.position === 'below')) compare = g.compare(sc.position, sc.basis, pctNum(sc.min), pct(sc.max, m))
  const starred = shown.some((r) => r.item.basis === 'vote')
  return {
    kicker: `${m.stories.sofar(done)} · ${m.stories.until(formatDay(x.stack.date, m))}`,
    title: g.title,
    figure: rows.length ? (
      <FitList
        wrapClass="st-dlist-wrap"
        listClass="st-dlist st-mlist"
        more={g.more}
        moreAria={() => g.moreAria}
        moreHref={x.sessionHref}
        tabIndex={x.tab}
        extra={rows.length - shown.length}
        note={
          rows.some((r) => r.vote) || starred ? (
            <>
              {rows.some((r) => r.vote) && g.colour}
              {/* Stern nur, solange ein sichtbarer Eintrag einen hat (FitList kürzt; CSS :has, Review R16) */}
              {starred && (
                <span className="st-key-star">
                  {rows.some((r) => r.vote) && ' '}
                  <span aria-hidden="true">*</span> {m.stories.also.pending}
                </span>
              )}
            </>
          ) : undefined
        }
        groups={[{ key: 'all', items: shown.map((r) => ({ key: `${r.item.council}-${r.item.businessId}-${r.item.draft.number}-${r.item.date}`, node: <MatterRow r={r} x={x} name={name} /> })) }]}
      />
    ) : null,
    key:
      top && ctxCouncil ? (
        <p className="st-mbox">
          <strong>{`${g.top(name(ctxCouncil))}${m.punct.colon}`}</strong>
          {g.topLine(
            listJoin(top.majority.map((code) => abbrOf(stories, ctxCouncil, code, lang)), m),
            top.count,
            p!.counted,
            top.share != null ? pct(top.share, m) : null,
            top.tie ? m.sessionPage.majTied(1) : null,
          )}
          {compare && ` ${compare}`}
        </p>
      ) : undefined,
  }
}

function MatterRow({ r, x, name }: { r: Matter; x: BodyCtx; name: (c: CouncilKey) => string }) {
  const { stories, lang, m } = x
  const it = r.item
  const v = r.vote
  const sign = decisionSign(it.class)
  const init = initKind(it.businessType)
  const word = init && (sign === 'yes' || sign === 'no') ? m.stories.signWordInit[sign] : m.stories.signWord[sign]
  const side = v ? majoritySide(v) : null
  const abbr = (code: GroupCode) => abbrOf(stories, it.council, code, lang)
  const on = v ? v.groups.filter((gr) => side && gr.position === side) : []
  const off = v ? v.groups.filter((gr) => !(side && gr.position === side)) : []
  // Ja : Nein wie in «Ausserdem entschieden»: «Ja = Ablehnung» oder nur Stimmen mit Wort (Review R3)
  const mode = v ? scoreMode(it.class, r.yesMeans, v.result.outcome) : 'normal'
  const star = it.basis === 'vote'
  return (
    <div className="st-mtext">
      <Link className="st-dtext st-dlink" href={x.bizHref(it.businessId)} tabIndex={x.tab}>
        <span className="st-dmeta">
          {`${name(it.council)} · ${dayNum(it.date)} · ${word}`}
          {/* nach Abstimmung: Stern nach dem Wort des Entscheids wie auf der Titelkarte */}
          {star && (
            <span data-star="" aria-hidden="true">
              *
            </span>
          )}
          {v && mode === 'bare' ? (
            <>
              <span aria-hidden="true">{` · ${m.stories.scoreWords.yes(v.result.yes)} · ${m.stories.scoreWords.no(v.result.no)}`}</span>
              <span className="visually-hidden">{`, ${m.stories.scoreBare(v.result.yes, v.result.no)}`}</span>
            </>
          ) : (
            v && (
              <>
                <span aria-hidden="true" className="num">
                  {' · '}
                  <Score yes={v.result.yes} no={v.result.no} />
                  {mode === 'reject' && ` · ${m.stories.yesReject}`}
                </span>
                <span className="visually-hidden">
                  {`, ${mode === 'reject' ? m.stories.scoreAriaReject(v.result.yes, v.result.no, v.result.outcome) : m.stories.scoreAria(v.result.yes, v.result.no, m.stories.outcome[v.result.outcome])}`}
                </span>
              </>
            )
          )}
        </span>
        <span className="st-dname" title={`${it.number} ${pick(it.title, lang)}`}>
          <span className="visually-hidden">{`${it.number} `}</span>
          {shortOf(it.title, lang, it.businessType).text}
          {star && <span className="visually-hidden">{` (${m.stories.also.pending})`}</span>}
        </span>
      </Link>
      {v && (
        <p className="st-chips">
          <span className="visually-hidden">{m.stories.ig.matters.groupsAria(listJoin(on.map((gr) => abbr(gr.group)), m), listJoin(off.map((gr) => abbr(gr.group)), m))}</span>
          {v.groups.map((gr) => {
            const isOn = !!side && gr.position === side
            return (
              <span key={gr.group} className={`st-chip${isOn ? ' on' : ''}`} style={{ '--chip': groupColor(gr.group) } as CSSProperties} aria-hidden="true">
                {isOn && <i className="st-chip-dot" />}
                {abbr(gr.group)}
              </span>
            )
          })}
        </p>
      )}
    </div>
  )
}

// Zeichen eines Entscheids im Kreis (Tafeln IG*): «=», «≠», «Ja», «Nein» als Text, nie nur Farbe
function SignDisc({ sign, m }: { sign: DecisionSign; m: Messages }) {
  const t = m.stories.ig.glyph[sign]
  return (
    <span className={`st-disc${[...t].length > 1 ? ' st-disc-word' : ''}`} aria-hidden="true">
      {t}
    </span>
  )
}

// Ja : Nein mit schmalem Abstand um den Doppelpunkt (Abstand aus CSS, kein Leerzeichen im Text)
function Score({ yes, no }: { yes: number; no: number }) {
  return (
    <>
      {yes}
      <span className="st-colon">:</span>
      {no}
    </>
  )
}

// Erklärung der Zeichen im Kreis: «= einig · ≠ Differenzen · Ja angenommen · Nein abgelehnt»; Stern nur,
// wenn ein Eintrag nach Abstimmung steht
function GlyphKey({ m, pending }: { m: Messages; pending: string | null }) {
  const order = ['agreed', 'difference', 'yes', 'no'] as const
  return (
    <p className="st-key st-glyph-key">
      {order.map((s, i) => (
        <span key={s} className="st-key-item">
          {i > 0 && <span aria-hidden="true">{'· '}</span>}
          <span aria-hidden="true">{m.stories.ig.glyph[s]}</span> {m.stories.ig.legend[s]}
        </span>
      ))}
      {pending && (
        <span className="st-key-item st-key-star">
          <span aria-hidden="true">{'· *'}</span> {pending}
        </span>
      )}
    </p>
  )
}

// yesReject: Ja hiess Ablehnung; «dagegen» heisst dann «gegen die Ablehnung»
function verdictTitle(v: StoryVote, abbr: (c: GroupCode) => string, m: Messages, yesReject = false): string {
  const x = voteVerdict(v)
  if (x.k === 'only') return m.stories.only(abbr(x.group), x.side, x.mostly, yesReject)
  if (x.k === 'groups') return m.stories.groups(listJoin(x.groups.map(abbr), m), x.side, x.mostly, yesReject)
  if (x.k === 'all') return (yesReject ? m.stories.allReject : m.stories.all)[x.outcome]
  return (yesReject ? m.stories.rejectTitle : m.stories.outcomeTitle)[x.outcome]
}

function weekdayDay(iso: string, m: Messages): string {
  return new Intl.DateTimeFormat(m.locale, { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date(`${iso}T12:00:00`))
}
