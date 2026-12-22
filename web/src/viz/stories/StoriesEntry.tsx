import { type MouseEvent, useState } from 'react'
import type { Stories, StoryOverview, StoryStack } from '../../data/types'
import { formatDay, pick, useI18n } from '../../i18n'
import { ArrowIcon } from '../../icons/nav'
import { zurichDay } from '../../lib/schedule'
import { navigate, storiesPath } from '../../lib/route'
import { sessionTitle } from '../../lib/sessions'
import { entryStacks, headlineCards, isRunning, shortName } from '../../lib/stories'
import { dayShort } from './helpers'
import { LazyBundeshaus, LazyViewer } from './lazy'

// Einstieg der Session-Stories: Kopf mit
// Session und Knopf «Alle Stories zeigen», darunter höchstens TILES Kacheln im Hochformat: «bisher» auf
// Rot, die Tage auf Cornflower, je mit der Bundeshaus-Zeichnung. Eine Tageskachel nennt Tag, Rat und den
// Kurznamen des ersten Hauptentscheids. Jede Kachel ist ein echter Link auf die Seite mit allen Karten des
// Stapels; mit JavaScript öffnet sie den Betrachter. Gesehen merkt sich nur die offene Seite.

const seen = new Set<string>()
// Kacheln im Einstieg (eine Reihe am Desktop); die übrigen Tage über «Alle Stories zeigen»
const TILES = 4

export function StoriesEntry({ stories, id }: { stories: Stories; id?: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState<StoryStack | null>(null)
  const [, setTick] = useState(0)
  const [today] = useState(() => zurichDay(new Date()))
  const running = isRunning(stories, today)
  const done = !running
  const stacks = entryStacks(stories.stacks, running)
  if (!stacks.length) return null
  const title = sessionTitle(stories, lang, m)
  const key = (s: StoryStack) => `${stories.sessionId}/${s.id}`
  const hId = id ?? `st-entry-h-${stories.sessionId}`

  const onTile = (e: MouseEvent<HTMLAnchorElement>, s: StoryStack) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    seen.add(key(s))
    setOpen(s)
  }

  // Inhalt einer Kachel: «bisher» mit Satz und Stand, ein Tag mit dem ersten Hauptentscheid
  const tile = (s: StoryStack) => {
    const overview = s.cards.find((c): c is StoryOverview => c.type === 'overview')
    if (s.kind === 'sofar') {
      return {
        kick: m.stories.sofar(done),
        title: m.stories.overview(done),
        sub: overview ? m.stories.overviewLine(true, overview.sittingDay, overview.week, overview.weeks, formatDay(stories.end, m)) : null,
      }
    }
    const head = overview ? headlineCards(overview, s.cards)[0] : undefined
    const day = dayShort(s.date, m)
    return {
      kick: head ? `${day} · ${m.council[head.council === 'nr' ? 'NR' : 'SR']}` : day,
      title: head ? shortName(pick(head.title, lang), lang).text : m.stories.overview(s.date < today || done),
      sub: m.stories.tileOpen,
    }
  }

  return (
    <section className="st-entry" aria-labelledby={hId}>
      <div className="st-entry-head">
        <div className="st-entry-titles">
          <p className="st-entry-kick">{title}</p>
          <h2 id={hId} className="st-entry-h">
            {m.stories.title}
          </h2>
        </div>
        <a className="btn btn-secondary st-entry-all" href={storiesPath(lang, stories.sessionId, stacks[0].id)}>
          {m.stories.showAll}
          <ArrowIcon />
        </a>
      </div>
      <ul className="st-tiles" aria-label={m.stories.tiles}>
        {stacks.slice(0, TILES).map((s) => {
          const t = tile(s)
          const was = seen.has(key(s))
          return (
            <li key={s.id}>
              <a
                className={`st-tile${s.kind === 'sofar' ? ' is-sofar' : ''}${was ? ' seen' : ''}`}
                href={storiesPath(lang, stories.sessionId, s.id)}
                onClick={(e) => onTile(e, s)}
              >
                <LazyBundeshaus className="st-tile-bh" />
                <span className="st-tile-scrim" aria-hidden="true" />
                <span className="st-tile-kick">{t.kick}</span>
                <span className="st-tile-title">{t.title}</span>
                {t.sub && <span className="st-tile-sub">{t.sub}</span>}
                {was && <span className="visually-hidden">{`, ${m.stories.seen}`}</span>}
              </a>
            </li>
          )
        })}
      </ul>
      {open && (
        <LazyViewer
          stories={stories}
          stack={open}
          done={done}
          onClose={() => {
            setOpen(null)
            setTick((t) => t + 1)
          }}
          // Ohne Betrachter wie der Link der Kachel: zur Seite mit allen Karten des Stapels
          onFail={() => {
            setOpen(null)
            navigate(storiesPath(lang, stories.sessionId, open.id))
          }}
        />
      )}
    </section>
  )
}
