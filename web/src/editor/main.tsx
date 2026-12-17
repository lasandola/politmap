import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../styles.css'
import './editor.css'
import './kiTexte.css'
import './status.css'
import { EditorRoot } from './EditorRoot'

// Einstieg des Editors (editor.html), getrennt von der Website: eigener Build nach dist-editor/,
// nie im Upload der Website, nie in Sitemap oder robots.txt.
const root = document.documentElement
// Thema wie auf der Website (index.html): eigene Wahl aus dem Schalter, sonst die des Systems
let own: string | null = null
try {
  own = localStorage.getItem('monitor.theme')
} catch {
  // ohne Speicher gilt das System
}
if (own === 'dark' || own === 'light') {
  root.dataset.theme = own
  root.dataset.themeChosen = '1'
} else {
  const mq = matchMedia('(prefers-color-scheme: dark)')
  root.dataset.theme = mq.matches ? 'dark' : 'light'
  // Ohne eigene Wahl dem System folgen, auch nach dem Laden
  mq.addEventListener('change', (e) => {
    if (!root.dataset.themeChosen) root.dataset.theme = e.matches ? 'dark' : 'light'
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <EditorRoot />
  </StrictMode>,
)
