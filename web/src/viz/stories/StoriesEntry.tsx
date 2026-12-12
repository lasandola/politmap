import { type MouseEvent, useState } from 'react'
import type { Stories, StoryStack } from '../../data/types'
import { formatDayLong, useI18n } from '../../i18n'
import { Link } from '../../layout/Link'
import { zurichDay } from '../../lib/schedule'
import { sessionPagePath, storiesPath } from '../../lib/route'
import { sessionTitle } from '../../lib/sessions'
import { cardTone, entryStacks, isRunning } from '../../lib/stories'
import { LazyBundeshaus, LazyViewer } from './lazy'

// Einstieg der Session-Stories (Tafel StoriesEinstieg, Runde 4): auf der Startseite die Zeile «Die Session
// in 60 Sekunden» (der Hinweis «Session läuft» darüber kommt aus HomePage), dann der Kopf «Tag für Tag im Bundeshaus» auf Aubergine mit der Bundeshaus-Zeichnung
// und die Kacheln (neuster Tag, «bisher», ältere Tage; nach der Session zuerst «bisher»). Jede Kachel ist
// ein echter Link auf die Seite mit allen Karten des Stapels; mit JavaScript öffnet sie den Betrachter.
// Gesehen merkt sich nur die offene Seite (kein Browser-Speicher, wie die zuletzt angesehene Session,
// Supervision AX1): ungesehen mit lila Rahmen.

const seen = new Set<string>()
// Schmale Bildschirme: zwei Reihen à vier Kacheln, der Rest hinter «Alle Tage zeigen» (ab 700 px alle)
const TILES_FOLDED = 8

export function StoriesEntry({ stories, home = false, more = home }: { stories: Stories; home?: boolean; more?: boolean }) {
  const { lang, m } = useI18n()
  const [open, setOpen] = useState<StoryStack | null>(null)
  const [, setTick] = useState(0)
  const [all, setAll] = useState(false)
  const [today] = useState(() => zurichDay(new Date()))
  const running = isRunning(stories, today)
  const done = !running
  const stacks = entryStacks(stories.stacks, running)
  if (!stacks.length) return null
  const title = sessionTitle(stories, lang, m)
  const key = (s: StoryStack) => `${stories.sessionId}/${s.id}`

  const onTile = (e: MouseEvent<HTMLAnchorElement>, s: StoryStack) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    seen.add(key(s))
    setOpen(s)
  }

  return (
    <section className={`st-entry${home ? ' home' : ''}`} aria-labelledby={`st-entry-h-${stories.sessionId}`}>
      {/* Startseite: Zeile direkt unter dem Hinweis «Session läuft» (lib/live.ts), der Woche und Stand nennt;
          ausserhalb der Session steht der Einstieg als Rückblick an derselben Stelle */}
      {home && <p className="st-entry-line">{m.stories.inCards}</p>}
      <div className="st-entry-head">
        <p className="st-entry-kick">{title}</p>
        <h2 id={`st-entry-h-${stories.sessionId}`} className="st-entry-h">
          {m.stories.title}
        </h2>
        <a className="st-entry-play" href={storiesPath(lang, stories.sessionId, stacks[0].id)} onClick={(e) => onTile(e, stacks[0])}>
          <PlayIcon />
          {m.stories.playNow}
        </a>
        <LazyBundeshaus className="st-entry-bh" />
      </div>
      <ul id={`st-tiles-${stories.sessionId}`} className={`st-tiles${all ? ' all' : ''}`} aria-label={m.stories.tiles}>
        {stacks.map((s, i) => {
          const tone = cardTone(s.cards[0])
          const was = seen.has(key(s))
          const [, mm, dd] = s.date.split('-')
          const month = new Intl.DateTimeFormat(m.locale, { month: 'short' }).format(new Date(`${s.date}T12:00:00`))
          const name = s.kind === 'sofar' ? m.stories.tileSofarName(done, s.cards.length, was) : m.stories.tileName(formatDayLong(s.date, m), s.cards.length, was)
          return (
            <li key={s.id} className={i >= TILES_FOLDED ? 'st-tile-extra' : undefined}>
              <a className={`st-tile tone-${tone}${was ? ' seen' : ''}`} href={storiesPath(lang, stories.sessionId, s.id)} onClick={(e) => onTile(e, s)} aria-label={name}>
                <span className="st-tile-play" aria-hidden="true">
                  <PlayIcon />
                </span>
                {s.kind === 'sofar' ? (
                  <span className="st-tile-clock" aria-hidden="true">
                    <svg viewBox="0 0 16 16" width="22" height="22" focusable="false">
                      <circle cx="8" cy="8" r="6.2" />
                      <path d="M8 4.6V8l2.4 1.6" />
                    </svg>
                  </span>
                ) : (
                  <span className="st-tile-day num" aria-hidden="true" data-month={mm}>
                    {Number(dd)}
                  </span>
                )}
                <span className="st-tile-label" aria-hidden="true">
                  {s.kind === 'sofar' ? m.stories.tileSofar(done) : month}
                </span>
              </a>
            </li>
          )
        })}
      </ul>
      {stacks.length > TILES_FOLDED && !all && (
        <button type="button" className="st-tiles-all" aria-expanded={false} aria-controls={`st-tiles-${stories.sessionId}`} onClick={() => setAll(true)}>
          {m.stories.tilesAll}
        </button>
      )}
      {more && (
        <p className="st-entry-more">
          <Link href={sessionPagePath(lang, stories.sessionId)}>
            {m.stories.toOverview}
            {' →'}
          </Link>
        </p>
      )}
      {open && (
        <LazyViewer
          stories={stories}
          stack={open}
          done={done}
          onClose={() => {
            setOpen(null)
            setTick((t) => t + 1)
          }}
        />
      )}
    </section>
  )
}

// Abspielzeichen: zeigt, dass Kopf und Kacheln die Stories öffnen (Sar, 12.12.2026)
function PlayIcon() {
  return (
    <svg className="st-play-ico" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
      <path d="M5 3.2v9.6L12.6 8z" />
    </svg>
  )
}
