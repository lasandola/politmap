import { prefersReducedMotion } from './motion.ts'

// Hell oder dunkel. index.html setzt das Thema vor dem ersten Zeichnen; der Schalter im Kopf
// ändert es und merkt sich die Wahl. Einbettungen mit ?theme=light|dark bleiben fest.
export type Theme = 'light' | 'dark'

const KEY = 'monitor.theme'

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function themeIsFixed(): boolean {
  return !!document.documentElement.dataset.themeFixed
}

let fadeTimer = 0

export function applyTheme(t: Theme) {
  const root = document.documentElement
  // Farben kurz überblenden statt hart umschalten (7.12.2026: sanftere Übergänge)
  if (!prefersReducedMotion()) {
    root.classList.add('theme-fade')
    clearTimeout(fadeTimer)
    fadeTimer = window.setTimeout(() => root.classList.remove('theme-fade'), 400)
  }
  root.dataset.theme = t
  root.dataset.themeChosen = '1'
  try {
    localStorage.setItem(KEY, t)
  } catch {
    // ohne Speicher gilt die Wahl nur bis zum Neuladen
  }
}
