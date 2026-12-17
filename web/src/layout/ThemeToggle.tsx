import { useEffect, useState } from 'react'
import { useI18n } from '../i18n'
import { type Theme, applyTheme, currentTheme, themeIsFixed } from '../lib/theme'

// Schalter Hell/Dunkel im Kopf. Zeigt das Symbol des Themas, zu dem er wechselt.
export function ThemeToggle() {
  const { m } = useI18n()
  const [theme, setTheme] = useState<Theme>(currentTheme)
  // Gleich halten, wenn ein zweiter Schalter das Thema ändert (Redaktion: Seitenleiste und Vorschau)
  useEffect(() => {
    const mo = new MutationObserver(() => setTheme(currentTheme()))
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => mo.disconnect()
  }, [])
  if (themeIsFixed()) return null
  const next: Theme = theme === 'dark' ? 'light' : 'dark'
  const label = next === 'dark' ? m.theme.toDark : m.theme.toLight
  return (
    <button
      type="button"
      className="theme-toggle"
      aria-label={label}
      title={label}
      onClick={() => {
        applyTheme(next)
        setTheme(next)
      }}
    >
      {next === 'dark' ? (
        <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinejoin="round" />
        </svg>
      ) : (
        <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" strokeWidth={1.6} />
          <path
            d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"
            stroke="currentColor"
            strokeWidth={1.6}
            strokeLinecap="round"
          />
        </svg>
      )}
    </button>
  )
}
