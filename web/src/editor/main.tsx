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
root.dataset.theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <EditorRoot />
  </StrictMode>,
)
