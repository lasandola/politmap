// Ob die kurze Einführung schon gezeigt wurde (ein Eintrag im Browser, kein Cookie). Derselbe Eintrag
// gilt für den Hinweis «Neu hier?» auf den Unterseiten: Wer die Einführung gesehen oder den Hinweis
// geschlossen hat, bekommt beides nicht mehr von selbst. Nie in Einbettungen (?theme=, ?embed=,
// iframe) und nie für automatisierte Browser (Vorrendern, Überwachung).
const KEY = 'politmap.intro'

function automated(): boolean {
  const q = new URLSearchParams(location.search)
  return q.has('theme') || q.has('embed') || window.self !== window.top || navigator.webdriver
}

export function introWanted(): boolean {
  try {
    return !automated() && !localStorage.getItem(KEY)
  } catch {
    return false
  }
}

export function markIntroSeen(value: 'seen' | 'hint-closed' = 'seen') {
  try {
    if (!localStorage.getItem(KEY)) localStorage.setItem(KEY, value)
  } catch {
    // ohne Speicher erscheinen Einführung und Hinweis beim nächsten Besuch wieder
  }
}

// Anker auf der Startseite, der die Einführung öffnet (Ziel des Hinweises «Neu hier?»)
export const INTRO_HASH = '#intro'
