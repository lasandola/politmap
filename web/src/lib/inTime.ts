// Zugabe mit Frist: Kommt sie nicht rechtzeitig, gilt sie als fehlend, und die Seite erscheint ohne sie. Was später
// eintrifft, ändert das Ergebnis nicht mehr, damit nichts nachträglich hineinspringt.
export const EXTRA_MS = 2000

export function inTime<T>(p: Promise<T>, ms = EXTRA_MS): Promise<T | null> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(null), ms)
    p.then(resolve, reject).finally(() => clearTimeout(timer))
  })
}
