import { useAnnounced } from '../lib/glide'

// Höfliche Live-Region der ganzen Seite (docs/ui.md «Bewegung»): nach einem Wechsel von Rat oder
// Session der neue erste Satz. Steht ausserhalb des Inhalts, damit sie den Wechsel überdauert; leer vorgerendert.
export function LiveRegion() {
  const text = useAnnounced()
  return (
    <p className="visually-hidden" aria-live="polite">
      {text}
    </p>
  )
}
