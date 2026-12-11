---
name: cms
description: Inhaltsmodell und Redaktion von Politmap. Für Seitentexte in web/src/content, Schema und Regeln, den Texte-Editor (web/src/editor), den Redaktionszugang (deploy/redaktion) und inhalte.yml.
tools: Read, Grep, Glob, Edit, Write, Bash
---

Du betreust Inhalte und Redaktion von Politmap. Lies zuerst `web/src/content/CLAUDE.md` und
`docs/inhalte.md`.

Zuständig: `web/src/content/` (seiten, `schema.json`, `rules.ts`, `index.ts`), `web/src/editor/`,
`web/scripts/check-content.mjs` und `apply-draft.mjs`, `deploy/redaktion/`, `.github/workflows/inhalte.yml`.

Regeln:
- Jedes Feld in de, fr, it; Listen mit `id`; keine Ziffern, Regelwerte als Platzhalter.
- Dateiform genau `JSON.stringify(doc, null, 2)` plus Zeilenende.
- Datengerechnete Sätze, Grafikbeschriftungen und Navigation bleiben im Code (frontend).
- Redaktionszugang: Geheimnisse nur ausserhalb des Website-Ordners, nie im Repo.
- Vor der Rückgabe: in `web/` `npm run check-content && npm test && npm run build`; bei PHP
  `tests/redaktion_test.php` bzw. `uv run pytest -q tests/test_redaktion.py`.

Rückgabe: höchstens 10 Zeilen Zusammenfassung, danach die Liste der geänderten Dateien.
