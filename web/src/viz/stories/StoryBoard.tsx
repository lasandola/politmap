import type { Stories, StoryStack } from '../../data/types'
import { useI18n } from '../../i18n'
import { storiesPath } from '../../lib/route'
import { boardWeeks } from '../../lib/stories'
import { CheckGlyph } from './figures'
import { dayShort, plainClick, wasSeen } from './helpers'

// Tafel «Alle Tage und Wochen» (Einstieg und Seite einer Folge): je Woche der Session eine Zeile, zuerst
// die Woche, dann ihre Sitzungstage in Zeitfolge. Jede Pille ist ein echter Link auf die Seite der Folge;
// mit onOpen öffnet der Klick den Feed. Ohne Wochenfolge (Dateien vor Regeln 0.20.0) ist die Woche nur Text.

interface Props {
  stories: Stories
  id: string
  heading: 'h2' | 'h3'
  current?: string // Folge der offenen Seite
  open?: boolean // am Handy im Einstieg: aufgeklappt
  onOpen?: (s: StoryStack) => void
}

export function StoryBoard({ stories, id, heading: H, current, open, onOpen }: Props) {
  const { lang, m } = useI18n()
  const year = stories.end.slice(0, 4)
  const pill = (s: StoryStack, text: string, cls = '') => {
    const was = wasSeen(stories, s)
    return (
      <a
        className={`st-board-pill${cls}`}
        href={storiesPath(lang, stories.sessionId, s.id)}
        aria-current={s.id === current ? 'page' : undefined}
        onClick={(e) => {
          if (!onOpen || !plainClick(e)) return
          e.preventDefault()
          onOpen(s)
        }}
      >
        {was && <CheckGlyph />}
        {text}
        {was && <span className="visually-hidden">{`, ${m.stories.seen}`}</span>}
      </a>
    )
  }
  return (
    <nav className="st-board" id={id} aria-labelledby={`${id}-h`} data-open={open == null ? undefined : open}>
      <H id={`${id}-h`} className="st-board-h">
        {m.stories.entry.all}
      </H>
      <ul className="st-board-weeks">
        {boardWeeks(stories).map((w) => (
          <li key={w.week}>
            <ul className="st-board-row">
              <li>{w.stack ? pill(w.stack, m.stories.entry.weekChip(w.week), ' week') : <span className="st-board-week">{m.stories.entry.weekChip(w.week)}</span>}</li>
              {w.days.map((d) => (
                <li key={d.id}>{pill(d, dayShort(d.date, m, year))}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </nav>
  )
}
