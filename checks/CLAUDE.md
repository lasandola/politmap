# checks/: unabhängige Nachrechnung

Zuständig: Agent `checks`. Aufruf und Prüfungen: `checks/README.md`. Kennungen: `checks/codes.py`
(`uv run python -m checks codes`).

## Die eine Regel

`checks/` liest nie `pipeline/`: kein Import, kein Öffnen der Dateien, kein Abschreiben von Logik.
Grundlage sind nur `docs/methode.md`, `config/*.yaml`, die Rohdaten und der Export. Ein Test prüft
den Import. Weicht die Pipeline von der Methode ab, wird das gemeldet, nicht angeglichen. Ist die
Methode unklar, wird sie zuerst in `docs/methode.md` präzisiert (Hauptthread entscheidet).

## Stolpersteine

- Nur stdlib, `yaml` und `numpy`. Kein Polars, kein DuckDB: Die Prüfung läuft auch auf Rechnern ohne
  AVX2.
- Neues Exportfeld: im selben PR in `checks/schema/export.json` eintragen, sonst sperrt
  `schema_unknown_key` den Zeitplan.
- Neue Kennung: in `checks/codes.py` eintragen, mit Schweregrad und Bedeutung. Der Test vergleicht
  Register und Code; zur Laufzeit sperrt ein fehlender Eintrag nichts.
- Toleranzen nur in `config/checks.yaml` (eigene Version, ändert keine Kennzahl).
- Fehlt einem Export mit dem aktuellen Regelstand ein Feld, ist das ein Fehler (`missing_field`);
  bei älteren Regelständen nur ein Hinweis.
- Jede neue Prüfung mit einer absichtlich falschen Zahl rot sehen (Mutationsprobe), bevor sie gilt.
- Fehlermeldungen nennen «(erwartet X, im Export Y)», damit ein roter Zeitplan-Lauf aus dem Job-Log
  diagnostizierbar ist (Artefakte sind aus der Cloud nicht ladbar).
- Laufzeit mit Rohdaten: ganze Legislatur Nationalrat rund 85 s und 450 MB. Ohne Rohdaten beide Räte
  rund 8 s (nutzt der Hook), `--latest-session` unter 1 s.
- Keine Auswertung einzelner Ratsmitglieder. Tests mit erfundenen Namen.
- Kurzbeschriebe zu Vorlagen (`vorlagen.py`): Zitate gegen Amtliches Bulletin und Fedlex lassen sich
  ohne Abruf nicht nachprüfen (nicht in den Rohdaten von ws.parl.ch). Geprüft werden Wiedergabe der
  Datei, Freigabe, Abstimmungen, Zahlen zwischen den Sprachen und Form.
