# Werkzeuge für Prüfungen und Testdaten

Hilfsskripte für die Arbeit am Projekt. Sie laufen nicht in der Website und nicht in der Pipeline.
Ablauf und Reihenfolge: [docs/pruefen.md](../docs/pruefen.md).

| Datei | Zweck |
| --- | --- |
| `qa/nav-check.cjs` | Kopf, Sprachen und Fuss auf allen Seiten gleich, keine 404, keine Programmfehler |
| `qa/audit.cjs` | Überlauf pro Seite und Breite (Handy bis Desktop), Bilder pro Seite |
| `qa/bisect.cjs` | Findet das Element, das eine Seite zu breit macht |
| `qa/targets.cjs` | Tippflächen unter 24 px am Handy (WCAG 2.5.8) |
| `qa/nnbsp.cjs` | Setzt im Französischen das schmale geschützte Leerzeichen vor `: ; ? !` und in `« »` |
| `testdaten/offline-build.py` | Baut eine Legislatur aus vorhandenen Rohdaten, ohne API-Schlüssel |

Die `qa/`-Skripte brauchen Playwright (`require('playwright')`), `nnbsp.cjs` das TypeScript aus
`web/node_modules`. Ausgaben landen in `qa-out/` (nicht im Git).
