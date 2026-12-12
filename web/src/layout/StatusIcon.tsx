// Symbol zum Datenstand: halb gefüllter Kreis für vorläufig, Haken für abgeschlossen. Nur Schmuck,
// das Wort steht immer daneben.
export function StatusIcon({ provisional }: { provisional: boolean }) {
  return (
    <svg className="status-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
      {provisional ? (
        <path d="M8 1.75a6.25 6.25 0 0 1 0 12.5z" fill="currentColor" />
      ) : (
        <path d="M5 8.2l2 2 4-4.2" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      )}
    </svg>
  )
}
