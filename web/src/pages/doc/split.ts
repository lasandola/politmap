// Listeneintrag der Inhalte «**Titel.** Text» in Titel und Text teilen, für Karten (Tafeln DS*).
// Ohne fetten Anfang: kein Titel, der ganze Eintrag ist Text. Der Punkt am Titelende fällt weg.
export function splitLead(item: string): { title: string | null; text: string } {
  const m = /^\*\*(.+?)\*\*\s*/.exec(item)
  if (!m) return { title: null, text: item }
  return { title: m[1].replace(/[.:]$/, ''), text: item.slice(m[0].length) }
}

// Erste Mail-Adresse in einem Text mit Auszeichnung ([…](mailto:…)), sonst null
export function mailtoOf(text: string): string | null {
  return /\]\((mailto:[^)\s]+)\)/.exec(text)?.[1] ?? null
}
