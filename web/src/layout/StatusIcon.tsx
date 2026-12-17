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

// Neue Daten auf dem Server (layout/StandCapsule.tsx): zwei kreisende Pfeile, dreht sich beim
// Erscheinen ein paar Mal und steht dann still (styles.css, .stand-cap-update). Nur Schmuck, das Wort
// steht daneben.
export function UpdateIcon() {
  return (
    <svg className="stand-cap-update" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path d="M13.25 8a5.25 5.25 0 0 1-9.3 3.35M2.75 8a5.25 5.25 0 0 1 9.3-3.35" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M12.6 1.9v2.9H9.7M3.4 14.1v-2.9h2.9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
