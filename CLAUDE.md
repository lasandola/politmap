# Politmap

Politmap zeigt nach jeder Session, welche Mehrheiten im Nationalrat und im Ständerat zustande kamen:
wer mit wem stimmte, auf Ebene der Fraktionen, im Vergleich mit früheren Sessionen. Die Auswertung ist
regelbasiert und reproduzierbar. Die Website ist statisch (de, fr, it), die Daten kommen von ws.parl.ch
und werden nach Zeitplan neu gerechnet und nur mit grünem Prüfbericht veröffentlicht.

## Stack und Ordner

- `pipeline/`: Python 3.12 mit uv, Polars, DuckDB. Abruf, Datenmodell, Kennzahlen, JSON-Export, KI-Texte (CLI `monitor`)
- `checks/`: unabhängige zweite Nachrechnung jeder Zahl, Prüfbericht als Sperre vor jeder Veröffentlichung
- `config/`: Regeln und Einstellungen, jede Datei mit eigener Version
- `web/`: React 19, Vite, TypeScript, D3. `web/src/content/` Seitentexte, `web/src/editor/` Texte-Editor
- `content/businesses/`: KI-Texte pro Geschäft
- `deploy/`: Bau, Prüfung und Upload der Website, Redaktionszugang (PHP), Auslöser des Zeitplans
- `.github/workflows/`: CI, Zeitplan, Pipeline, Website, Prüfbericht, Überwachung, Sicherheit, Inhalte
- `tests/` (pytest), `tools/` (Prüfskripte, Testdaten), `docs/` (Wissen, siehe unten)

## Doku: nachschlagen statt wiederholen

- `docs/architektur.md` Aufbau und Datenfluss · `docs/methode.md` Rechenregeln, massgeblich auch für `checks/`
- `docs/ui.md` Gestaltung, Wortlaut, Responsiv · `docs/pruefen.md` Prüfwege und Testdaten
- `docs/betrieb.md` Hosting, Upload, Notfall · `docs/inhalte.md` Seitentexte · `docs/texte*.md` KI-Texte
- Unterordner mit eigener CLAUDE.md: `pipeline/`, `checks/`, `web/`, `web/src/content/`, `deploy/`
- Planung, Entscheide und Arbeitsweise stehen im internen Repo `politmap-intern`. Ist es neben
  diesem Repo ausgecheckt, gilt zusätzlich dessen `CLAUDE.md`. Kennungen wie D24 oder E-P12 in
  Kommentaren verweisen auf die Entscheide dort.

## Unverhandelbar

- Kein Sprachmodell für Zahlen. Keine Auswertungen oder Prognosen einzelner Ratsmitglieder.
  Namen von Ratsmitgliedern dürfen stehen, wo sie zur Sache gehören (amtliche Texte unverändert,
  KI-Texte mit Fokus auf der Sache); Testdaten mit erfundenen Namen.
- Schwellen und Gewichte nur in `config/rules.yaml`, nie im Code; bei Änderung die Version erhöhen.
  Eigene Versionen, nicht nach `rules.yaml` verschieben: `topics.yaml` (Version gehört in den Export),
  `texts.yaml` mit `prompts/` und `glossary.yaml`, `checks.yaml`, `schedule.yaml` (ändern keine Kennzahl).
- Rohdaten nie verändern. Quelle und Downloaddatum bis in die Website durchreichen. Amtliche Titel
  unverändert, keine redaktionellen Schlagzeilen: Sätze entstehen aus den Daten.
- `checks/` importiert und liest nichts aus `pipeline/`. Eine Regeländerung betrifft immer
  `pipeline/`, `docs/methode.md` und `checks/` zusammen.
- Keine Geheimnisse in Code, Logs oder Commits (lokal `.env`, in CI das Secret `PARL_API_KEY`).
- Das Repo ist öffentlich. Nur Inhalte, die öffentlich sein dürfen: keine Personendaten, Zugänge,
  Hostnamen, Geräte und keine Notizen, die nicht den Monitor selbst betreffen, auch nicht in Kommentaren.
- Frontend ohne fertige Chart-Bibliotheken: D3 nur für Skalen und Layouts, React rendert.
- Claude schreibt keine KI-Texte zu Geschäften; das tut die Pipeline über Infomaniak (Entscheide K14, K15). Lizenzen MIT, BSD oder Apache bevorzugen.

## Konventionen

- Texte, Kommentare und Doku auf Deutsch in Schweizer Rechtschreibung (ss statt ß), Bezeichner Englisch.
  Oberfläche nur de, fr, it; im Französischen U+202F vor `: ; ? !` und in `« »`.
- Python mit ruff (Zeilenlänge 100), Web mit oxlint und TypeScript.
- Ein PR pro Aufgabe, Branch `claude/<thema>`, Squash-Merge. Commit-Titel wie im Log:
  «Bereich: Ergebnis» auf Deutsch, kurz.
- Vor dem Commit: `uv run ruff check . && uv run ruff format --check . && uv run pytest -q`,
  in `web/` `npm run lint && npm test && npm run build`.
- Datenprüfung: `.githooks/pre-commit` führt `npm run --prefix web check:data` aus, sobald ein Commit
  `pipeline/`, `checks/`, `config/`, `web/src/{data,lib,i18n,content}` berührt (Inhalte, feste Zahlen
  in Texten, Schema und Nachrechnung der lokalen Exporte ohne Rohdaten). Nie mit `--no-verify`
  umgehen. Bei Regeländerungen ist der Offline-Bau mit voller Prüfung der Nachweis (`docs/pruefen.md`). Zahlen aus Regeln oder Daten nie fest in `web/src/i18n`; Ausnahmen begründet in
  `web/src/i18n/digits-allow.json`. Ohne lokale Exporte zuerst `cd web && npm run fetch-data`.
- Änderungen bündeln, lokal prüfen, keine Pushes zum Testen, keine Läufe von Hand.
