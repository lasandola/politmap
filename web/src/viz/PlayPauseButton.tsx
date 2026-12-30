// Knopf Anhalten/Abspielen als Symbol (10.12.2026): zwei Balken, solange es läuft, ein Dreieck,
// wenn es steht. Der zugängliche Name wechselt mit dem Zustand und sagt, was ein Druck tut; derselbe
// Text steht als Tooltip. Das Symbol nimmt die Schriftfarbe (currentColor), hell und dunkel gleich.
// Gemeinsam für das Intro, das Halbrund im Hero und den Clip-Feed; Grösse und Rahmen kommen aus der Klasse.
// ended (Clip-Feed): Der Lauf ist zu Ende, der Knopf spielt von vorn (Kreispfeil, labels.replay).

interface Props {
  playing: boolean
  onClick: () => void
  className: string
  labels: { play: string; pause: string; replay?: string }
  disabled?: boolean
  ended?: boolean
}

export function PlayPauseButton({ playing, onClick, className, labels, disabled, ended = false }: Props) {
  const again = !playing && ended && !!labels.replay
  const name = playing ? labels.pause : again ? (labels.replay ?? labels.play) : labels.play
  return (
    <button type="button" className={`play-pause ${className}`} onClick={onClick} disabled={disabled} aria-label={name} title={name}>
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">
        {playing ? (
          <path d="M3.5 2h3v12h-3zM9.5 2h3v12h-3z" />
        ) : again ? (
          <path d="M12.6 8A4.6 4.6 0 1 1 11 4.5M11.4 1.6v3.3H8.1" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        ) : (
          <path d="M4.5 2.5 13.5 8l-9 5.5Z" />
        )}
      </svg>
    </button>
  )
}
