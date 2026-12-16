# web/src/content/: Seitentexte und Redaktion

Zuständig: Agent `cms`. Inhaltsmodell und Prüfung: `docs/inhalte.md`. Redaktion: `docs/betrieb.md`.

## Inhaltsmodell

- `seiten/<seite>.json`: jedes Feld mit de, fr, it. Listen mit `id`; Anzahl und Reihenfolge gelten
  für alle Sprachen. Feldtypen und Grenzen in `schema.json`, Regeln in `rules.ts` (gleiche Regeln im
  Editor und in `web/scripts/check-content.mjs`, das vor jedem Build läuft).
- Dateiform genau `JSON.stringify(doc, null, 2)` plus Zeilenende: Die Redaktion vergleicht Hashes.
- Keine Ziffern im Text. Werte aus den Regeln als Platzhalter wie `{minVotes}`; das Schema nennt sie.
  Ausnahme Fundstellen (`digits: "articles"`): nur Artikelnummern nach «Art.».
- `seo.title` höchstens 60, `seo.description` höchstens 160 Zeichen (Vorrendern, Sitemap).
- Methode und Daten: nur Titel, Einleitung, Abschnittstitel und Leads. Datengerechnete Sätze,
  Grafikbeschriftungen, Navigation, `.kpis` und `home-cta` bleiben im Code.

## Editor und Redaktion

- `web/src/editor/` ist ein zweiter Vite-Einstieg, nicht im öffentlichen Build.
- `deploy/redaktion/` (geschützter Redaktionszugang, PHP) legt Entwürfe ab; `inhalte.yml` prüft
  technisch und übernimmt nur `seiten/*.json` und, aus dem Dashboard KI-Texte, `content/businesses/<id>.yaml`
  der Geschäfte im Entwurf nach `main` (Details: `docs/inhalte.md`, `docs/betrieb.md`).
- Änderungen am Editor, an der Redaktion oder am Schema selbst sind normale PRs mit Review.
- Wer im Browser etwas Neues speichert (localStorage, sessionStorage), ergänzt in `about.json` den
  Datenschutzabschnitt «Im Browser».
