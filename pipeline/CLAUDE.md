# pipeline/: Rechnung und Export

Zuständig: Agent `pipeline`. Regeln der Rechnung: `docs/methode.md`. Aufbau: `docs/architektur.md`.

## Gleichschritt

- Jede Änderung an einer Regel oder an einem Exportfeld betrifft auch `docs/methode.md`,
  `config/rules.yaml` (Version erhöhen), `checks/` (eigener Auftrag an den Agent `checks`),
  `web/src/data/types.ts` und `web/src/lib/compat.ts` (ältere Exporte blenden fehlende Abschnitte aus).
- `tests/test_checks_pipeline.py` zeigt jede Abweichung zwischen Pipeline und Nachrechnung.
- Neues Exportfeld: im selben PR in `checks/schema/export.json` eintragen (das darf der Agent
  `pipeline`, es ist keine Rechnung), sonst sperrt `schema_unknown_key` den Zeitplan.
- Regeländerung: Exporte offline neu bauen und voll mit `--raw` prüfen (`docs/pruefen.md`); der
  Pre-commit-Hook ist dafür kein Nachweis.

## Stolpersteine

- Sitze einer Fraktion immer aus einer einzelnen Abstimmung (der letzten), nie als Anzahl
  verschiedener Mitglieder über einen Zeitraum: Bei einer Nachfolge zählt sonst ein Sitz doppelt.
- Vor Float-Summen über `group_by` immer sortieren. Sonst schwankt die vierte Stelle, und der
  Zeitplan meldet Änderungen ohne neue Daten.
- Exporte deterministisch halten (Reihenfolgen fest, flüchtige Felder ausserhalb des Vergleichs).
- Mindestzahlen (`filter.min_counted_votes`, `filter.min_businesses`) gelten für jeden Ausschnitt,
  auch pro Abstimmungstyp, Sachbereich und in Spannweiten. Darunter nur Anzahlen, keine Anteile.
- «Übrige» (Fraktionslose, Fraktionen unter der Mindestgrösse) nie nach Stimme aufteilen, nur Anzahl Sitze.
- Ständerats-Abstimmungen tragen keine Session; Zuordnung über das Datum.
- Keine Auswertung einzelner Ratsmitglieder. Tests mit erfundenen Namen; Mutationen und Logs
  beschreiben Fraktionen («Nachfolge in der FDP-Fraktion»), nicht Personen.
- KI-Texte (`pipeline/texts/`): SDA-Meldungen gehen nie ans Modell, Zahlen nur aus Zitat oder Titel,
  Schreiben und Prüfen aus verschiedenen Modellfamilien. Claude schreibt keine Texte.

## Zeitplan und Releases

- Jobs im Zeitplan heissen «… / run»; `deploy.yml` zählt sie. Nicht umbenennen ohne den Agent `betrieb`.
- Artefaktnamen in Matrix- und `workflow_call`-Jobs immer eindeutig pro Job (sonst landen Daten
  eines Rats unter dem Tag des anderen).
- Der Datenabruf bekommt nur das Secret `PARL_API_KEY`.

## Lokal ohne API-Schlüssel

Rohdaten aus einem Release laden (`gh release download` geht in der Cloud nicht, weil es GraphQL
braucht): `gh api -H "Accept: application/octet-stream" repos/<owner>/<repo>/releases/assets/<id>`,
nach `data/raw/parl_ws/` entpacken, dann `uv run python tools/testdaten/offline-build.py build
--council nr --legislature 52`.
