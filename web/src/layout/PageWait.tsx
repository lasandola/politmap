import { StandCapsule } from './StandCapsule'
import { useEmbed } from './embedSlot'
import { lastStand } from './standSlot'

// Lade-Zustand einer ganzen Seite (22.12.2026): Der rote Seitenkopf und die Kapsel Datenstand bleiben beim
// Seitenwechsel stehen, auch wenn die Daten länger brauchen als der Übergang wartet (lib/route.ts). Ohne ihn
// schrumpfte das Rot auf die Navigation, und die Kapsel verschwand, bis die Seite geladen war. Der
// Platzhalter ist das Kind von .app-body mit aria-busy, daran erkennen ihn lib/startup.ts und lib/route.ts.
// stand: Kapsel der vorigen Seite weiter zeigen; false, wo App.tsx sie schon zeigt (Begleitseiten).
// Einbettungen haben keinen Kopf: dort nur der Text.
export function PageWait({ text, stand = true }: { text: string; stand?: boolean }) {
  const embedded = useEmbed() !== null
  if (embedded) return <p className="state wrap" aria-busy="true">{text}</p>
  return (
    <>
      {stand && <StandCapsule heads={lastStand()} />}
      <div className="page-wait on-brand" aria-busy="true">
        <p className="state wrap">{text}</p>
      </div>
    </>
  )
}
