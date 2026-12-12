import { useState } from 'react'
import type { Stories, StoryStack } from '../data/types'
import { formatDayLong, formatFetched, useI18n } from '../i18n'
import { Breadcrumbs } from '../layout/Breadcrumbs'
import { StatusBadge, fetchedParts } from '../layout/DataStatus'
import { Link } from '../layout/Link'
import { latestDownload } from '../lib/combined'
import { usePageHead } from '../lib/pageHead'
import { sessionPagePath, storiesPath } from '../lib/route'
import { zurichDay } from '../lib/schedule'
import { sessionTitle } from '../lib/sessions'
import { entryStacks, isRunning } from '../lib/stories'
import { StoryCardView } from '../viz/stories/StoryCard'
import { StoryViewer } from '../viz/stories/StoryViewer'

// Ein Stapel der Session-Stories als Seite (/de/5216/stories/2026-12-10/): alle Karten untereinander,
// Ziel der Kacheln ohne JavaScript und für Suchmaschinen (vorgerendert für die neuste Session). Mit
// JavaScript lässt sich der Stapel im Betrachter abspielen. Darunter die übrigen Stapel der Session.
export function StoriesPage({ stories, stackId }: { stories: Stories; stackId: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState(false)
  const stack = stories.stacks.find((s) => s.id === stackId)
  const title = sessionTitle(stories, lang, m)
  const [today] = useState(() => zurichDay(new Date()))
  const running = isRunning(stories, today)
  const fetched = latestDownload(stories)
  const provisional = stories.status === 'provisional'
  const dayName = stack ? (stack.kind === 'sofar' ? m.stories.sofar(!running) : formatDayLong(stack.date, m)) : ''
  const lead = stack
    ? stack.kind === 'sofar'
      ? m.stories.page.leadSofar(title, formatDayLong(stack.date, m), stack.cards.length)
      : m.stories.page.lead(title, formatDayLong(stack.date, m), stack.cards.length)
    : ''
  usePageHead(
    stack
      ? {
          lang,
          path: `${stories.sessionId}/stories/${stack.id}/`,
          title: [m.stories.page.title(dayName), title, m.brand].join(' · '),
          description: provisional && fetched ? `${lead} (${m.status.provisional}, ${m.status.fetched(formatFetched(fetched))})` : lead,
        }
      : null,
  )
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
    <main className="page wrap st-page" id="main">
      <section className="b-head" aria-labelledby="st-page-h">
        <Breadcrumbs items={[{ label: title, href: sessionPagePath(lang, stories.sessionId) }, { label: m.stories.page.title(dayName) }]} />
        <p className="kicker">{title}</p>
        <h1 id="st-page-h" className="bk-h1">
          {m.stories.title}
          <span className="st-page-day">{dayName}</span>
        </h1>
        <p className="st-page-lead">{lead}</p>
        <p className="data-status">
          <StatusBadge provisional={provisional} />{' '}
          {fetched && <span>{fetchedParts(m.status.fetchedStart, <time dateTime={fetched}>{formatFetched(fetched)}</time>)}</span>}
        </p>
        <p>
          <button type="button" className="btn-outline st-play" onClick={() => setOpen(true)}>
            {m.stories.page.play}
          </button>
        </p>
      </section>
      <ol className="st-list" aria-label={m.stories.page.cards}>
        {stack.cards.map((card, i) => (
          <li key={i} className="st-list-item">
            <StoryCardView card={card} ctx={{ stories, stack, done: !running, today }} quer={false} />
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
      {open && <StoryViewer stories={stories} stack={stack} done={!running} onClose={() => setOpen(false)} />}
    </main>
  )
}

// Fallback ohne Stories-Datei (älterer Datenstand)
export function StoriesMissing({ sessionId }: { sessionId: string }) {
  const { lang, m } = useI18n()
  return (
    <main className="page wrap st-page" id="main">
      <Breadcrumbs items={[{ label: sessionId, href: sessionPagePath(lang, sessionId) }, { label: m.stories.title }]} />
      <p className="state">{m.stories.page.missing}</p>
    </main>
  )
}

