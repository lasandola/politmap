# Prüfwege und Testdaten

Stand: 22. Dezember 2026. Wer prüft: der Agent `reviewer` (nur prüfen und berichten) und vor jedem
Commit die Tests aus `CLAUDE.md`.

## Python-Tests

- `uv run pytest -q` läuft in einem Prozess, `uv run pytest -q -n auto` parallel mit einem Prozess pro Kern
  (pytest-xdist, so in `ci.yml`). Tests schreiben darum nur unter `tmp_path`, nehmen freie Ports und
  haben in `parametrize` feste Namen (keine Adressen, keine ungeordneten Mengen).
- KI-Texte: `tests/conftest.py` stellt `store.CONTENT` und `vorlagen.CONTENT` auf leere Ordner, weil
  `BusinessTexts.load` sonst pro Aufruf rund 2000 Dateien liest. Die echten Dateien prüfen
  `test_texts_content.py`, `test_vorlagen_content.py`, `test_texts_check_files.py` und einmal ganz über den
  Export `test_export_texts.py::test_load_reads_every_committed_file`.
- Datum: Erwartet ein Test das heutige Datum in einem KI-Text, nimmt er `TODAY` aus
  `tests/texts_fixtures.py` und die Fixture `fixed_today`, nie `date.today()` (sonst rot über Mitternacht).
- Durchgehend: `tests/test_checks_end_to_end.py` baut beide Räte aus erfundenen Rohdaten, lässt `combine` laufen,
  lässt `checks` mit Rohdaten darüber laufen und verfälscht Stichproben: einen Wert je Dateiart aus `combine`, Index,
  Kopfdatei und vier Werte, die nur mit Rohdaten auffallen. Kein Nachweis für jedes Feld. Neue Dateiart aus
  `combine`: dort eine Gegenprobe ergänzen.

## Testdaten

- Website: `cd web && npm run fetch-data`, danach im Wurzelordner
  `uv run monitor combine --export web/public/data/sessions`. Das Skript nimmt pro Rat und Legislatur den
  neusten Release `daten-<rat>-leg<n>-*` (Regel wie `deploy/site.py`, `select_releases`, aber ohne Filter
  auf `main`) und legt die Berichte aus `berichte.tar.gz` ab, ohne die Sachbereichsberichte
  `<rat>-leg<n>-t….json`: Keine Seite lädt sie, `check:data` braucht sie nicht. Der alte Stand wird
  ersetzt; von Hand entpackte Sachbereichsberichte bleiben, mit Hinweis. Zugang über `GITHUB_TOKEN` oder
  `gh auth login`; wird der Token abgelehnt, wie in der Cloud, über `gh api` (`gh release download` geht
  dort nicht, GraphQL).
- Export offline neu bauen (ohne API-Schlüssel): `rohdaten.tar.gz` nach `data/raw/parl_ws/` entpacken,
  dann `uv run python tools/testdaten/offline-build.py build --council nr --legislature 52`.
- Gebaute Seite ansehen: `npm run build && npx vite preview --port 4173` (nicht `python -m http.server`,
  dort fehlt der Rückfall für Adressen ohne Datei).

## Verträge zwischen Teilen

- Editor, Redaktionszugang und «Inhalte»: `tests/test_inhalte_vertrag.py` (Details in
  [inhalte.md](inhalte.md), Vertragstest). Braucht Node 22, PHP, jq, curl und git; fehlt eines,
  überspringt er lokal und scheitert in der CI.

## Kernstellen

Bei jedem PR, der sie berührt, besonders genau prüfen: Übereinstimmung (Agreement-Index),
Fraktionsposition, Filter fast einstimmiger Abstimmungen, Achse und Mehrheitsberechnung, Neutralität des
Monitors, Lizenz und Quellenangabe.

## Checkliste reviewer (UI-PRs)

1. **Navigation:** `node tools/qa/nav-check.cjs http://localhost:4173 de fr it` (Kopf, Sprachen, Fuss
   gleich, keine 404, keine Programmfehler).
2. **Responsiv:** `W=320,360,390,568,667,768,844,1024,1440,1920 node tools/qa/audit.cjs
   http://localhost:4173 qa-out/shots` meldet Überlauf pro Seite und Breite; Ursache mit
   `node tools/qa/bisect.cjs <url> <breite> 1`. Bilder ansehen: Handy 390, Tablet 768, Desktop 1280,
   dunkel, fr und it (lange Wörter).
3. **Tippflächen:** `node tools/qa/targets.cjs http://localhost:4173` (unter 24 px, Links im Fliesstext
   ausgenommen).
4. **WCAG 2.2 AA:** Kontrast (Fraktionsfarben nur als Fläche), Fokus sichtbar, Tastatur, `aria-*` an
   Grafiken und Karten-Tabellen, reduzierte Bewegung, Sprache im `lang`-Attribut.
5. **SEO:** Titel und Beschreibung pro Seite, `canonical`, `hreflang`, Sitemap, vorgerenderte Seiten
   enthalten Inhalt und Zahlen (`deploy/render-check.mjs`), keine Soft-404. Nicht vorgerenderte Seiten
   setzen den Kopf zur Laufzeit mit genau einem `usePageHead` je Seite (`web/src/lib/pageHead.ts`,
   Probe `web/scripts/pageHead.test.mjs`): Canonical ohne Query, gefilterte Ansichten und fehlende
   Seiten mit `noindex`.
6. **Betrieb:** `.kpis` mit Ziffer, `a.home-cta` vorhanden, keine externen Quellen (CSP), Dateizahl im Build.
7. **Inhalt:** Wortlaut nach `docs/ui.md`, Zahlen der richtigen Zeit zugeordnet, Rechtsregeln korrekt,
   unter 30 nur Anzahlen, Namen von Ratsmitgliedern nur, wo sie zur Sache gehören.

Bericht: Checkliste mit Befunden (Kennung, Ort, Schwere: Fehler, Hinweis), ohne Änderungen am Code.

## Leistung

Lighthouse lokal: Daten wie oben, `npm run build`, Apache mit `.htaccess` aus `deploy/`, dann
`lighthouse` mit `CHROME_PATH` auf das vorinstallierte Chromium. Die Live-Seite ist aus der Cloud nicht
erreichbar.

## Vor jedem Commit (automatisch)

`.githooks/pre-commit` startet `npm run --prefix web check:data`, wenn der Commit Daten, Regeln oder
Texte berührt: Inhaltsprüfung, Ziffernprüfung der Oberflächentexte (`web/scripts/check-texts.mjs`),
dann `checks verify` ohne Rohdaten über alle Exporte in `web/public/data/sessions/` (in der Cloud rund 50 s; ohne
Exporte nur die Schema-Tests, samt Abgleich von `web/src/data/types.ts` mit `checks/schema/export.json`). Den Hook richtet `.claude/settings.json` beim Start jeder Session ein; von Hand:
`git config core.hooksPath .githooks`.

KI-Texte ohne Export: `uv run python -m checks texts --raw data/raw [--files …] [--json …]` prüft
Dateien unter `content/businesses/` mit den Regeln von `checks/` gegen die Rohdaten (Zitat im
amtlichen Text jedes Snapshots mit dem Geschäft, Form der Textarten, die erscheinen; Namen von
Ratsmitgliedern nur als Hinweis). Rohdaten lokal mit `uv run monitor texts download --legislature 52`.
Aufruf und Ausgabe: `checks/README.md`, Abschnitt «KI-Texte ohne Export». Kennungen mit Bedeutung:
`uv run python -m checks codes text_ person_name`.

Textbefund sperrt nur den Text (Entscheid E1): `checks verify … --text-findings <liste.json>`
schreibt die Fehler, die nur einen KI-Text betreffen (Codes unter `text_findings` in
`config/checks.yaml`, mit Geschäft als ID und Textart), als Liste für `--withhold-texts` der
Pipeline. Exit 0 grün, 1 hart rot (mindestens ein anderer Fehler), 3 rot nur mit Textbefunden:
dann zweiter Export mit der Liste und erneut `checks verify … --withhold-texts <liste.json>`
(keine genannte Textart darf Sätze haben, und jeder Vermerk `withheldByChecks` oder
`textsWithheldByChecks` muss in der Liste stehen, sonst `text_withheld_unlisted`, Exit 1).
Format: `docs/texte.md`, «Zurückgehalten von checks»; Regeln: `checks/README.md`, Abschnitt
«Textbefunde und zurückgehaltene Texte». Kennungen: `uv run python -m checks codes`.

Der Hook prüft heruntergeladene Exporte, nicht die Ausgabe des Codes im Commit. Für Änderungen in
`pipeline/` zeigt `tests/test_checks_pipeline.py` Abweichungen. Bei einer Regeländerung (Version in
`config/rules.yaml` anders als in den Exporten) meldet der Hook das und prüft nur das Schema. Nachweis
für den PR ist dann der Offline-Bau (oben) mit voller Prüfung `checks verify --raw` über die neu
gebauten Exporte, Ergebnis im PR nennen.

## Daten

`uv run python -m checks verify --export web/public/data/sessions --raw data/raw/parl_ws` (Aufruf und Optionen: `checks/README.md`). Diagnose roter Zeitplan-Läufe
nur über die Job-Logs (`gh api repos/<owner>/<repo>/actions/jobs/<id>/logs`); Artefakte und
ws.parl.ch sind aus der Cloud gesperrt.
