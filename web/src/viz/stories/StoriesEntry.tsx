import { useState } from 'react'
import type { BusinessAcross, Stories, StoryStack } from '../../data/types'
import { formatDay, listJoin, useI18n } from '../../i18n'
import { ArrowIcon } from '../../icons/nav'
import { clipPlan, planSeconds } from '../../lib/clips'
import { useKept } from '../../lib/keep'
import { navigate, storiesPath } from '../../lib/route'
import { zurichDay } from '../../lib/schedule'
import { sessionTitle } from '../../lib/sessions'
import { entryPosters, isRunning, stacksOf, viewCards } from '../../lib/stories'
import { Clip } from './Clip'
import { StoryBoard } from './StoryBoard'
import { CheckGlyph, PlayGlyph } from './figures'
import { dayRange, markSeen, plainClick, stackFrom, stackName, wasSeen } from './helpers'
import { LazyBundeshaus, LazyFeed } from './lazy'

// Einstieg der Session-Stories auf Startseite und Session-Seite (Clip-Feed, 30.12.2026): Kopf wie ein
// normaler Abschnitt, darunter drei Poster im Hochformat (letzter Tag, Woche, Session; ausserhalb der
// Session in umgekehrter Folge als Rückblick) und die Tafel «Alle Tage und Wochen». Jedes Poster zeigt das
// Endbild des Auftakts seiner Folge (dieselbe Bühne wie im Feed, ohne Bewegung) und ist ein echter Link auf
// die Seite der Folge; mit JavaScript öffnet der Klick den Feed. Fehlt eine Folge, fehlt ihr Poster.

const NO_SHELLS: ReadonlyMap<number, BusinessAcross | null> = new Map()

export function StoriesEntry({ stories, id }: { stories: Stories; id?: string }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState<StoryStack | null>(null)
  const [, setTick] = useState(0)
  const [today] = useState(() => zurichDay(new Date()))
  // Tafel am Handy: aufgeklappt oder zu (bleibt beim Zurückkehren erhalten)
  const [board, setBoard] = useKept<boolean>(`st-board-${stories.sessionId}`, false)
  const running = isRunning(stories, today)
  const done = !running
  const posters = entryPosters(stories, running)
  if (!posters.length) return null
  const title = sessionTitle(stories, lang, m)
  const hId = id ?? `st-entry-h-${stories.sessionId}`
  const boardId = `st-board-${stories.sessionId}`
  const newestDay = stacksOf(stories, 'day')[0] ?? posters[0]
  // Untertitel nur aus den Folgen, die es gibt (Dateien vor Regeln 0.20.0 haben keine Wochen)
  const kinds = (['day', 'week', 'sofar'] as const).filter((k) => posters.some((s) => s.kind === k))
  const subList = listJoin(kinds.map((k) => m.stories.entry.subPart[k === 'sofar' ? 'session' : k]), m)
  const openFeed = (s: StoryStack) => {
    markSeen(stories, s)
    setOpen(s)
  }

  return (
    <section className="st-entry" aria-labelledby={hId}>
      <div className="st-entry-top">
        <p className="st-entry-kick">{running ? title : m.stories.entry.review(title)}</p>
        <h2 id={hId} className="st-entry-h">
          {m.stories.title}
        </h2>
        <p className="st-entry-sub">{m.stories.entry.sub(subList.charAt(0).toUpperCase() + subList.slice(1))}</p>
      </div>
      <div className="st-entry-body">
        <ul className="st-posters">
          {posters.map((s) => {
            const cards = viewCards(s)
            const plan = clipPlan(s)
            const sec = planSeconds(plan)
            const name = s.kind === 'day' ? m.stories.entry.lastDay : stackName(s, done, m)
            const when = s.kind === 'day' ? formatDay(s.date, m) : s.kind === 'week' ? dayRange(stackFrom(stories, s), s.date, m) : null
            const was = wasSeen(stories, s)
            return (
              <li key={s.id}>
                <a
                  className="st-poster-link"
                  href={storiesPath(lang, stories.sessionId, s.id)}
                  aria-label={`${m.stories.entry.posterName(when ? `${name}, ${when}` : name, cards.length, sec)}${was ? `, ${m.stories.seen}` : ''}`}
                  onClick={(e) => {
                    if (!plainClick(e)) return
                    e.preventDefault()
                    openFeed(s)
                  }}
                >
                  <span className="st-poster" aria-hidden="true" inert>
                    <Clip card={cards[0]} ctx={{ stories, stack: s, done, today, index: 0, shells: NO_SHELLS }} timing={plan.clips[0]} mode="poster" heading="h3" titleId={`st-poster-${stories.sessionId}-${s.id}`} />
                    <PlayGlyph />
                  </span>
                  <span className="st-poster-cap" aria-hidden="true">
                    <strong>
                      {was && <CheckGlyph />}
                      {name}
                    </strong>
                    {when && <span>{when}</span>}
                    <small>{m.stories.entry.length(cards.length, sec)}</small>
                  </span>
                </a>
              </li>
            )
          })}
          {/* Nur am Handy (Stil): Kachel in Postergrösse klappt die Tafel auf; ohne JavaScript ein Link zum neusten Tag */}
          <li className="st-poster-more">
            <a
              className="st-poster-all"
              href={storiesPath(lang, stories.sessionId, newestDay.id)}
              aria-expanded={board}
              aria-controls={boardId}
              onClick={(e) => {
                if (!plainClick(e)) return
                e.preventDefault()
                setBoard((x) => !x)
              }}
            >
              <LazyBundeshaus className="st-poster-all-bh" />
              <span>{m.stories.entry.all}</span>
              <ArrowIcon />
            </a>
          </li>
        </ul>
        <StoryBoard stories={stories} id={boardId} heading="h3" open={board} onOpen={openFeed} />
      </div>
      {open && (
        <LazyFeed
          stories={stories}
          stack={open}
          done={done}
          onClose={() => {
            setOpen(null)
            setTick((t) => t + 1)
          }}
          // Ohne Feed wie der Link des Posters: zur Seite der Folge
          onFail={() => {
            setOpen(null)
            navigate(storiesPath(lang, stories.sessionId, open.id))
          }}
        />
      )}
    </section>
  )
}
