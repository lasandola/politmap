import { useEffect, useRef, useState } from 'react'
import type { Stories } from '../data/types'
import { formatDay, formatDayLong, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { ShareMenu } from '../layout/ShareMenu'
import { clipPlan } from '../lib/clips'
import { withStand } from '../lib/dataStatus'
import { keptScroll } from '../lib/keep'
import { usePageHead } from '../lib/pageHead'
import { recordFlag } from '../lib/embed'
import { sessionPagePath } from '../lib/route'
import { zurichDay } from '../lib/schedule'
import { sessionTitle } from '../lib/sessions'
import { useStoriesStandHeads } from '../lib/standHeads'
import { isRunning, viewCards } from '../lib/stories'
import { useBusinesses } from '../lib/useReport'
import { Chip } from '../viz/AiText'
import { Clip } from '../viz/stories/Clip'
import { StoryBoard } from '../viz/stories/StoryBoard'
import { type ClipContext, cardAnchor, clipBusinessIds, clipLink, clipTeaser, clipTitle, stackName, stackNameLong, stackPageTitle } from '../viz/stories/helpers'
import { LazyFeed } from '../viz/stories/lazy'

// Eine Folge der Session-Stories als Seite (/de/5216/stories/2026-12-10/, …/week-2/, …/sofar/): alle Clips
// als Endbilder untereinander, ohne Bewegung. Ziel der Poster ohne JavaScript, Ziel geteilter Links
// (#karte-3) und vorgerendert für die neuste Session. Mit JavaScript lässt sich die Folge im Feed abspielen.
// Clips mit Liste wachsen hier mit der ganzen Liste. Der KI-Satz steht ausserhalb der Bühne (A74).
// Folgen älterer Sessionen bleiben erreichbar, aber ohne Index (noindex, nicht in der Sitemap, web/seo.ts);
// ebenso eine unbekannte Folge. Beschreibung kurz (≤ 160 Zeichen, auch fürs Vorrendern).
// ?aufnahme=1 zeigt statt der Seite nur die Bühnen (RecordView unten).

const ANCHOR = /^#karte-(\d{1,3})$/
const anchorIndex = (n: number) => {
  const hit = typeof location === 'undefined' ? null : ANCHOR.exec(location.hash)
  return hit ? Math.min(Math.max(Number(hit[1]) - 1, 0), Math.max(n - 1, 0)) : 0
}

export function StoriesPage({ stories, stackId, noindex = false }: { stories: Stories; stackId: string; noindex?: boolean }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState<number | null>(null)
  const [record] = useState(() => typeof location !== 'undefined' && recordFlag(location.search))
  const stack = stories.stacks.find((s) => s.id === stackId)
  const title = sessionTitle(stories, lang, m)
  const cards = stack ? viewCards(stack) : []
  const plan = stack ? clipPlan(stack) : null
  const [today] = useState(() => zurichDay(new Date()))
  const running = isRunning(stories, today)
  const done = !running
  const shells = useBusinesses(stack ? clipBusinessIds(stack) : [])
  const name = stack ? stackNameLong(stories, stack, done, m) : ''
  const day = stack ? (stack.kind === 'week' ? name : formatDayLong(stack.date, m)) : ''
  const lead = stack ? (stack.kind === 'sofar' ? m.stories.page.leadSofar(title, day, cards.length) : m.stories.page.lead(title, day, cards.length)) : ''
  const short = stack ? m.stories.page.description(title, stack.kind === 'week' ? name : formatDay(stack.date, m), cards.length, stack.kind === 'sofar') : m.stories.page.missing
  // Datenstand je Rat aus der Stories-Datei, bei vorläufigen Daten mit der letzten Abstimmung (lastVoteAt)
  const standHeads = useStoriesStandHeads(stories)
  usePageHead({
    lang,
    path: `${stories.sessionId}/stories/${stackId}/`,
    title: stackPageTitle(stories, stack, done, lang, m),
    description: stack ? withStand(short, standHeads, m) : short,
    noindex: noindex || !stack || record,
  })
  // Adresse eines Clips (#karte-3, Rückweg vom Geschäft): nach dem Zeichnen zum Clip springen
  const hasStack = !!stack
  useEffect(() => {
    if (!hasStack || !ANCHOR.test(location.hash) || keptScroll()) return
    document.getElementById(location.hash.slice(1))?.scrollIntoView()
  }, [hasStack, stackId])
  if (!stack || !plan) {
    return (
      <main className="page wrap st-page" id="main">
        <Breadcrumbs items={[{ label: title, href: sessionPagePath(lang, stories.sessionId) }, { label: m.stories.title }]} />
        <p className="state">{m.stories.page.missing}</p>
      </main>
    )
  }
  const ctxOf = (i: number): ClipContext => ({ stories, stack, done, today, index: i, shells })
  if (record) return <RecordView cards={cards} ctxOf={ctxOf} timings={plan.clips} />
  return (
    <main className="page st-page" id="main">
      {/* Kopf auf Rot wie alle Unterseiten */}
      <PageHero
        id="st-page-h"
        className="sx-hero"
        crumbs={[{ label: title, href: sessionPagePath(lang, stories.sessionId) }, { label: m.stories.page.title(stackName(stack, done, m)) }]}
        tags={
          <>
            <span className="tag tag-outline sx-kicker">{title}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={
          <>
            {m.stories.title}
            <span className="st-page-day">{stack.kind === 'day' ? formatDayLong(stack.date, m) : name}</span>
          </>
        }
        lead={<p className="sx-lead">{lead}</p>}
      >
        <p className="st-play-wrap">
          <button type="button" className="btn btn-primary st-play" onClick={() => setOpen(anchorIndex(cards.length))}>
            {m.stories.page.play}
          </button>
        </p>
      </PageHero>
      <div className="wrap">
        <ol className="st-list" aria-label={m.stories.page.cards}>
          {cards.map((card, i) => {
            const link = clipLink(card, ctxOf(i), lang, m)
            const teaser = clipTeaser(card, shells, lang)
            const say = m.stories.feed.goTo(i + 1, cards.length, clipTitle(card, { done }, lang, m))
            return (
              <li key={i} id={cardAnchor(i)} className="st-list-item">
                <Clip card={card} ctx={ctxOf(i)} timing={plan.clips[i]} mode="page" heading="h2" titleId={`st-clip-h-${i}`} />
                {teaser && (
                  <p className="st-list-about">
                    <Chip mark={teaser.mark} />
                    <span lang={teaser.lang !== lang ? teaser.lang : undefined}>{teaser.text}</span>
                  </p>
                )}
                <div className="st-list-foot">
                  {link && (
                    <Link className="st-list-link" href={link.href}>
                      {link.text}
                      <span aria-hidden="true"> →</span>
                    </Link>
                  )}
                  <ShareMenu anchor={cardAnchor(i)} title={say} />
                </div>
              </li>
            )
          })}
        </ol>
        <StoryBoard stories={stories} id="st-board" heading="h2" current={stack.id} />
        <p className="st-page-session">
          <Link className="btn btn-secondary" href={sessionPagePath(lang, stories.sessionId)}>
            {m.stories.toSession}
          </Link>
        </p>
      </div>
      {open != null && <LazyFeed stories={stories} stack={stack} done={done} start={open} onClose={() => setOpen(null)} onFail={() => setOpen(null)} />}
    </main>
  )
}

// Aufnahme-Ansicht (?aufnahme=1 auf der Adresse einer Folge, zählt nicht in der Statistik und nicht im Index):
// nur die Bühnen, genau 9:16, ohne Kopf, Fuss und Leisten, untereinander; ?aufnahme=1&clip=3 zeigt nur den
// dritten Clip. Jede Bühne trägt von Anfang an .is-playing.is-paused: Alle ihre Animationen stehen bei 0
// und lassen sich von aussen auf einen Zeitpunkt setzen (getAnimations({ subtree: true }), currentTime in
// ms; Dauer in data-clip-ms). data-ready="true" am Rahmen, sobald Schriften und Zeichnungen geladen sind.
function RecordView({ cards, ctxOf, timings }: { cards: ReturnType<typeof viewCards>; ctxOf: (i: number) => ClipContext; timings: ReturnType<typeof clipPlan>['clips'] }) {
  const box = useRef<HTMLElement>(null)
  const [ready, setReady] = useState(false)
  const [only] = useState(() => Number(new URLSearchParams(location.search).get('clip')))
  useEffect(() => {
    const el = box.current
    if (!el) return
    let alive = true
    let fonts = false
    const check = () => {
      if (alive && fonts && !el.querySelector('[aria-busy="true"]')) setReady(true)
    }
    const mo = new MutationObserver(check)
    mo.observe(el, { childList: true, subtree: true })
    void document.fonts.ready.then(() => {
      fonts = true
      check()
    })
    return () => {
      alive = false
      mo.disconnect()
    }
  }, [])
  return (
    <main className="rec" id="main" ref={box} data-ready={ready}>
      {cards.map((card, i) =>
        only >= 1 && only !== i + 1 ? null : (
          <div key={i} className="rec-item" data-clip={i + 1} data-clip-type={card.type}>
            <Clip card={card} ctx={ctxOf(i)} timing={timings[i]} mode="record" state="paused" heading="h2" titleId={`rec-h-${i}`} />
          </div>
        ),
      )}
    </main>
  )
}

// Fallback ohne Stories-Datei (älterer Datenstand): Brotkrumen mit dem Sessiontitel aus dem Index, falls
// bekannt; ohne Index (noindex) wie andere fehlende Seiten
export function StoriesMissing({ sessionId, sessionName, stackId }: { sessionId: string; sessionName: string | null; stackId: string }) {
  const { lang, m } = useI18n()
  usePageHead({ lang, path: `${sessionId}/stories/${stackId}/`, title: [m.stories.title, sessionName, m.brand].filter(Boolean).join(' · '), description: m.stories.page.missing, noindex: true })
  return (
    <main className="page wrap st-page" id="main">
      <Breadcrumbs items={[{ label: sessionName ?? sessionId, href: sessionPagePath(lang, sessionId) }, { label: m.stories.title }]} />
      <p className="state">{m.stories.page.missing}</p>
    </main>
  )
}
