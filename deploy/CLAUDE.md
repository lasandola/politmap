# deploy/ und .github/workflows/: Betrieb

Zuständig: Agent `betrieb`. Runbook: `docs/betrieb.md`.

## Ablauf

- Datenstand der Website: pro Rat und Legislatur genau der neuste Release `daten-<rat>-leg<n>-*`.
  Vor jedem Upload prüft `checks verify` genau diese Dateien mit den Rohdaten. Ohne grünen
  Prüfbericht kein Upload, online bleibt der letzte gute Stand (DECISIONS P12).
- Vor `monitor combine` vergleicht `deploy check-rules` die Regeln beider Räte pro Legislatur
  (M9.20); verschieden = Klasse A ohne Nachversuch. `monitor build` mit Exit 4 (noch keine
  Abstimmungen in der Legislatur) endet in pipeline.yml grün ohne Release (M9.19).
- Den richtigen Release sucht nur `deploy releases` (`deploy/releases.py`: website, neuster,
  vorabfrage, dieser-lauf, pakete; Unterschiede dort begründet), nie jq im Workflow. Entscheide mit
  mehr als einer einfachen Bedingung stehen in `deploy/entscheid.py` (M9.12).
- Den Zeitplan startet nur der Auslöser auf dem Hosting (`workflow_dispatch` mit `slot`), keine
  GitHub-Crons. Die Überwachung läuft im Zeitplan jeden Tag nach 07:00 und nach jedem Upload
  (Job check in deploy.yml). Dort prüft sie nach einem Zeitplan-Lauf die Frische pro Rat für
  dessen Termin (`schedule_start`); im Zeitplan selbst nur um 07:00, sonst hielte sie die Daten
  auf («Website» startet erst nach dem ganzen Zeitplan).
- An Sessionstagen startet der Auslöser alle 15 Minuten «Prüfen» (`pruefen.yml`, Vorabfrage);
  nur bei neuen Abstimmungen startet es den Zeitplan mit `trigger: pruefen`. Grundlage ist
  `data/abruf.json` der Website (`deploy abruf`). Fehler dort enden grün; Notfall: `PRUEFEN_PAUSED`.
- Der Job «aufraeumen» im Zeitplan löscht alte Zwischenstände nach `prune_releases` (deploy/site.py),
  nur Releases aus main (`from_main`, gleiche Regel wie deploy.yml); der neuste pro Rat und
  Legislatur und der Stand in status.json online bleiben immer. `keep_hours` in schedule.yaml.
- Nach einem Zeitplan aus «Prüfen» startet der Job «website» die Website selbst (workflow_dispatch).
- Fehlerklassen (M6): `deploy klasse` ordnet Fehler nach `config/stoerungen.yaml` ein. A rot sofort;
  B (Hosting, Anbieter, GitHub) zuerst grün mit `::warning::` und genau ein Nachversuch nach etwa
  30 Minuten über `nachversuch.yml`, erst der zweite Fehler ist rot; C (abgebrochen) nie rot.
  Jeder Job mit `deploy klasse` lädt `stoerung-befunde/` als Artefakt `stoerung-<Bereich>` hoch
  (Name eindeutig pro Job und Matrix-Eintrag), sonst sieht der Job «Störungen» nur grüne Jobs.
- Störungen (M7): jeder Betriebs-Workflow endet mit dem Job «stoerung» (`stoerung.yml`, nur auf
  main, färbt nie rot). Ein Issue «Störung: …» pro Ursache (Markierung `<!-- stoerung … -->`),
  Kommentare höchstens alle `comment_min_hours`, der erste grüne Lauf schliesst. `issues: write`
  nur in diesem Job. Sein Name endet nicht auf «/ run» und zählt darum nicht für deploy.
- Verdrängte Läufe der Website (M9.14): Ein in der Warteschlange ersetzter Rollback oder fester
  Termin wird am Titel (`run-name` in deploy.yml) erkannt und vom nächsten Lauf gemeldet
  (`displaced` in stoerungen.yaml), der feste Termin nur, wenn seine Daten nicht online sind, und nie
  bei `DEPLOY_PAUSED`. Titel und Regeln zusammen ändern.
- Nachkontrolle (M10, `nachkontrolle.yml`): monatlich pro Rat neu abrufen und vergleichen;
  Unterschied Klasse A, Abruffehler Klasse B.
- Schnittstelle der Parlamentsdienste (`deploy/parlament.py`): Zeitplan und Nachkontrolle fragen
  zuerst ohne Schlüssel nach. Abgeschaltet oder nicht erreichbar: grün ohne Abruf, ein
  Hinweis-Issue. Den ausgefallenen Wochenlauf holt der erste feste Termin danach nach
  (`entscheid verpasst`).
- Statusseite von Metanet (M17, `deploy/metanet.py`): vor Upload und Überwachung höchstens 10 s,
  nie rot; bei gemeldeter Störung oder Wartung verschieben (E6, `metanet.mode` in stoerungen.yaml,
  Notschalter Variable `METANET_MODE`), höchstens `max_pause_hours` ab Beginn, ohne Beginn nur
  den ersten Versuch, Starts der Website von Hand nie. Artefakt `metanet-status` für das Dashboard. Secrets `METANET_STATUS_URL`, `METANET_SERVER` nur
  als env der Schritte mit `deploy metanet` bzw. `deploy klasse --metanet`; Servername nie in Log,
  Artefakt, Issue (Artefakte des öffentlichen Repos sind öffentlich).
- Upload ohne FTP (docs/betrieb.md): Job «paket» legt nach grünem Prüfbericht den
  Release `website-<UTC>` an (`deploy/paket.py`, signiert mit `WEBSITE_SIGN_KEY` im Environment
  «paket», ohne die Dateien der Redaktion, die nur angemeldet ausgeliefert werden), FTP läuft
  bis Etappe 3 weiter. Andere Workflows wählen nur Releases `daten-…`, über alle Seiten.
  `deploy/website-abholen.php` (Etappe 2, Probemodus) holt das Paket alle 5 Minuten aufs Hosting,
  prüft Signatur und jede Prüfsumme, legt Versionsordner an, schaltet nichts um; die Dateien
  unter `omitted` kommen aus dem Artefakt `website` des Laufs. Muster RESERVED und PRIVATE dort
  und in `paket.py` gleich halten; `abholung.json` gehört dem Hosting (upload.sh schliesst aus).
  Mit `--live` (Etappe 3) stellt es die Verknüpfung `politmap-live` (Dokumentstamm) um. Der Job
  «paket» packt dafür auch Läufe nur mit status.json und Rollbacks; `UPLOAD_WEG=paket` ersetzt FTP.
- Die Domain steckt nur in der Variable `SITE_URL`; der Code kennt keine Domain. Ausnahme: der
  Auslöser auf dem Hosting sieht keine Variablen und liest `ABRUF_URL` (öffentliche Adresse).
- CI nach Commits aus Actions: `texte.yml` und `inhalte.yml` starten sie nach dem Push nach main
  selbst (`deploy/ci-start.sh`, nie rot), weil `GITHUB_TOKEN` keine Workflows auslöst.

## Stolpersteine

- Einen laufenden Upload nie abbrechen. Vor dem Upload darf ein Push-Lauf abgebrochen werden.
- Upload per FTPS lädt jede Datei einzeln (etwa 1 s): Dateizahl klein halten, byte-gleiche Kopien
  von `index.html` entfernt `deploy shells`. Neue vorgerenderte Seiten vorher hier abstimmen.
- Berichte der Sachbereiche (`<rat>-leg<n>-t….json`) entfernt `deploy topics` nach dem Prüfbericht aus
  `web/dist` (D33). Lädt eine Seite sie künftig, zuerst diesen Schritt in deploy.yml entfernen.
- `actions/checkout` leert den Ordner: immer vor allen Schritten, die Dateien anlegen.
- Jeder Job hat `timeout-minutes`. GitHub meldet das Limit eines Jobs als cancelled (nicht rot), das
  eines Schritts als Fehler: Was hängen kann, bekommt ein kürzeres Limit am Schritt.
- `assets/` löscht nie `mirror`, sondern `prune_assets` in `upload.sh` nach `ASSET_KEEP_DAYS`
  (offene Tabs laden alte Lazy Chunks nach). `deploy/` nur mit Standardbibliothek: der Job
  «upload» hat nur `deploy/` und `python3` ohne uv.
- Überwachung und Rauchtest hängen an `.kpis` (mindestens eine Ziffer) und `a.home-cta` in `web/`.
- Alle Jobs laufen auf `ubuntu-latest`; kein eigener Runner (öffentliches Repo: fremder Code aus Pull Requests).
- Actions per SHA pinnen, `persist-credentials: false`, Rechte `contents: read`, Eingaben über `env`.
- Jobs im Zeitplan heissen «… / run» (deploy zählt sie), Artefaktnamen eindeutig pro Job.
- Actions-Updates nicht unmittelbar vor einem Zeitplan-Lauf (7:00, 13:30, 20:30) mergen.
- Secrets, Variablen und Actions-Einstellungen setzt nur die Projektleitung; aus der Cloud sind sie gesperrt.
- Keine Hostnamen, Konten oder Pfade des Hostings in Repo-Dateien, nur in Variablen und Secrets.
