# web/: Website

Zuständig: Agent `frontend` (Umsetzung), `designer` (Gestaltung, Specs), `cms` (`src/content/`,
`src/editor/`). Gestaltung, Wortlaut und Responsiv-Regeln: `docs/ui.md`. Prüfwege: `docs/pruefen.md`.

## Darf nie brechen

- Überwachung und Rauchtest: `.kpis` enthält mindestens eine Ziffer, `a.home-cta` führt von der
  Startseite zur Bilanz. Nicht umbenennen oder leeren, ohne den Agent `betrieb` einzubeziehen.
- CSP: nur eigene Quellen plus die Besucherstatistik. Keine externen Schriften, Bilder oder Skripte.
  Inline-Skripte nur mit Hash (für `index.html` automatisch).
- Vorrendern: Lade-Platzhalter immer mit `aria-busy="true"`, Fehlerzustände ohne. Inhalt in
  `div.app-body` (min-height 100vh gegen Layoutsprünge).
- Keine Chart-Bibliothek. D3 nur für Skalen und Layouts, React rendert.

## Daten und Zahlen

- Fraktionsfolge kommt aus dem Export (`displayOrder`), sortiert wird nur beim Laden
  (`lib/compat.ts`, `inDisplayOrder`). Helfer übernehmen die Folge, nie selbst sortieren.
- Schwellen nur aus `source.rules` der Daten (`lib/rulesView.ts`), nie als Zahl im Text.
- Ältere Exporte: fehlende Abschnitte ausblenden statt abstürzen (`lib/compat.ts`).
- Erklärtexte gegen die Rechtsregeln prüfen (Mehrheit = Mehrheit der Stimmenden, BV 159) und den
  Geltungsbereich nennen («Abstimmungen dieser Legislatur», nicht «jede Abstimmung»).
- Eine Zahl immer der Zeit zuordnen, aus der sie stammt (Sitze tragen den Stand der Basis).
- Graue Sitze heissen «ohne ausgewertete Fraktion», nicht «fraktionslos».
- Fraktionsfarben nur als Fläche, nie als Textfarbe oder mit weisser Schrift darauf.

## Responsiv (Details in `docs/ui.md`)

- Kinder von `.app-body` haben `width: 100%; min-width: 0`; neue Grid- und Flex-Kinder mit breitem
  Inhalt brauchen `min-width: 0`.
- Feste Mindestbreiten nur mit einer Media Query darunter.
- Tabellen, die am Handy zu Karten werden, bekommen ausdrückliche ARIA-Rollen.
- Touch-Anpassungen nur per `@media (pointer: coarse)`, ohne das Bild zu ändern.
- Prüfen mit `tools/qa/audit.cjs` auf 320 bis 1920 px (`docs/pruefen.md`).

## Sprachen

- Nur de, fr, it. Im Französischen U+202F vor `: ; ? !` und in `« »` (`tools/qa/nnbsp.cjs`); wo der
  Code Teile verbindet, `m.punct.colon` statt fester Zeichen. Keine Siegersprache.

## Bauen und prüfen

- `npm run fetch-data` lädt die neusten Exporte ohne Sachbereichsberichte nach `public/data/sessions/`
  (nicht im Git); danach `uv run monitor combine --export web/public/data/sessions` im Wurzelordner.
- `npm run lint && npm test && npm run build`, dann bei UI-Änderungen der Agent `reviewer`.
- Der Upload lädt jede Datei einzeln: Dateizahl im Build klein halten.
- `src/fonts.css` lädt nur lateinische Schriftschnitte: bei Updates von fontsource abgleichen.
