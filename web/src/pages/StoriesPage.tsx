import { useEffect, useState } from 'react'
import type { Stories, StoryStack } from '../data/types'
import { formatDay, formatDayLong, useI18n } from '../i18n'
import { PageHero } from '../components/PageHero'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { type StandHead, StandCapsule } from '../layout/StandCapsule'
import { Link } from '../layout/Link'
import { withStand } from '../lib/dataStatus'
import { usePageHead } from '../lib/pageHead'
import { sessionPagePath, storiesPath } from '../lib/route'
import { zurichDay } from '../lib/schedule'
import { sessionTitle } from '../lib/sessions'
import { entryStacks, isRunning } from '../lib/stories'
import { ShareButton } from '../layout/ShareButton'
import { StoryCardView } from '../viz/stories/StoryCard'
import { cardAnchor, stackPageTitle } from '../viz/stories/helpers'
import { LazyViewer } from '../viz/stories/lazy'

// Ein Stapel der Session-Stories als Seite (/de/5216/stories/2026-12-10/): alle Karten untereinander,
// Ziel der Kacheln ohne JavaScript und für Suchmaschinen (vorgerendert für die neuste Session). Mit
// JavaScript lässt sich der Stapel im Betrachter abspielen. Darunter die übrigen Stapel der Session.
// Stapel älterer Sessionen bleiben erreichbar, aber ohne Index (noindex, nicht in der Sitemap, web/seo.ts);
// ebenso ein unbekannter Stapel. Beschreibung kurz (≤ 160 Zeichen, auch fürs Vorrendern).
export function StoriesPage({ stories, stackId, noindex = false }: { stories: Stories; stackId: string; noindex?: boolean }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState(false)
  const stack = stories.stacks.find((s) => s.id === stackId)
  const title = sessionTitle(stories, lang, m)
  const [today] = useState(() => zurichDay(new Date()))
  const running = isRunning(stories, today)
  const dayName = stack ? (stack.kind === 'sofar' ? m.stories.sofar(!running) : formatDayLong(stack.date, m)) : ''
  const lead = stack
    ? stack.kind === 'sofar'
      ? m.stories.page.leadSofar(title, formatDayLong(stack.date, m), stack.cards.length)
      : m.stories.page.lead(title, formatDayLong(stack.date, m), stack.cards.length)
    : ''
  const short = stack ? m.stories.page.description(title, formatDay(stack.date, m), stack.cards.length, stack.kind === 'sofar') : m.stories.page.missing
  // Datenstand je Rat aus der Stories-Datei: Sitzungstage der Session, Abruf je Rat
  const standHeads: StandHead[] = (['nr', 'sr'] as const).flatMap((c) => {
    const src = stories.source[c]
    return src && stories.councils[c] ? [{ council: c === 'nr' ? ('NR' as const) : ('SR' as const), status: stories.status, source: src, sittingDays: stories.sittingDays, end: stories.end }] : []
  })
  usePageHead({
    lang,
    path: `${stories.sessionId}/stories/${stackId}/`,
    title: stackPageTitle(stories, stack, !running, lang, m),
    description: stack ? withStand(short, standHeads, m) : short,
    noindex: noindex || !stack,
  })
  // Adresse einer Karte (#karte-3, Rückweg vom Geschäft): nach dem Zeichnen zur Karte springen
  const hasStack = !!stack
  useEffect(() => {
    if (!hasStack || !/^#karte-\d{1,2}$/.test(location.hash)) return
    document.getElementById(location.hash.slice(1))?.scrollIntoView()
  }, [hasStack, stackId])
  if (!stack) {
    return (
      <main className="page wrap st-page" id="main">
        <Breadcrumbs items={[{ label: title, href: sessionPagePath(lang, stories.sessionId) }, { label: m.stories.title }]} />
        <p className="state">{m.stories.page.missing}</p>
      </main>
    )
  }
  const others = entryStacks(stories.stacks, running).filter((s) => s.id !== stack.id)
  const label = (s: StoryStack) => (s.kind === 'sofar' ? m.stories.sofar(!running) : formatDayLong(s.date, m))
  return (
    <main className="page st-page" id="main">
      {/* Kopf auf Rot wie alle Unterseiten */}
      <PageHero
        id="st-page-h"
        className="sx-hero"
        crumbs={[{ label: title, href: sessionPagePath(lang, stories.sessionId) }, { label: m.stories.page.title(dayName) }]}
        tags={
          <>
            <span className="tag tag-outline sx-kicker">{title}</span>
            <StandCapsule heads={standHeads} />
          </>
        }
        title={
          <>
            {m.stories.title}
            <span className="st-page-day">{dayName}</span>
          </>
        }
        lead={<p className="sx-lead">{lead}</p>}
      >
        <p className="st-play-wrap">
          <button type="button" className="btn btn-primary st-play" onClick={() => setOpen(true)}>
            {m.stories.page.play}
          </button>
        </p>
      </PageHero>
      <div className="wrap">
      <ol className="st-list" aria-label={m.stories.page.cards}>
        {stack.cards.map((card, i) => (
          <li key={i} id={cardAnchor(i)} className="st-list-item">
            <StoryCardView card={card} ctx={{ stories, stack, done: !running, today, index: i }} quer={false} heading="h2" />
            <p className="st-list-share">
              <ShareButton anchor={cardAnchor(i)} title={m.stories.goTo(i + 1, stack.cards.length)} />
            </p>
          </li>
        ))}
      </ol>
      {others.length > 0 && (
        <nav className="st-others" aria-label={m.stories.page.others}>
          <h2>{m.stories.page.others}</h2>
          <ul>
            {others.map((s) => (
              <li key={s.id}>
                <Link href={storiesPath(lang, stories.sessionId, s.id)}>{label(s)}</Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
      </div>
      {open && <LazyViewer stories={stories} stack={stack} done={!running} onClose={() => setOpen(false)} />}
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

