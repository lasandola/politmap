# Betrieb: Website, Sicherheit, Wartung

Stand: 17. Dezember 2026. Gilt für das Hosting bei Metanet (Plesk, Apache, Upload per FTPS).

## Ablauf

1. Der **Zeitplan** (`zeitplan.yml`) ruft die Daten ab, rechnet und prüft sie. Nur mit grünem Prüfbericht entsteht ein Release (E-P12). Er startet zu festen Terminen und an Sessionstagen zusätzlich, wenn der Workflow **Prüfen** neue Abstimmungen meldet (unten, «Prüfen alle 15 Minuten»).
2. Danach startet der Workflow **Website** (`deploy.yml`). Er nimmt pro Rat und Legislatur den neusten Release `daten-<rat>-leg<n>-*`, der mit Code aus `main` gerechnet wurde. Session-Releases aus `run` zählen nie (Achse der Legislatur, Entscheid 6.12.2026). Testläufe von anderen Branches gehen nie online.
3. Er prüft genau diese Dateien noch einmal mit `checks/` gegen ihre Rohdaten. Bei einem Fehler bricht er ab, und online bleibt der letzte gute Stand.
4. Er baut die Website, trägt die erlaubten Skripte in die Server-Regeln ein (`python -m deploy csp`) und schreibt `data/status.json`, `data/abruf.json` (für den Auslöser, siehe «Prüfen alle 15 Minuten») und die Datei des Dashboards «KI-Texte» (`redaktion/ki-texte.json`, siehe Redaktion).
5. Er lädt per FTPS (verschlüsseltes FTP) hoch: zuerst die Dateien mit Hash im Namen, dann Seiten und Daten, zuletzt löscht er, was nicht mehr dazugehört. Jede Datei kommt erst unter temporärem Namen an und wird dann umbenannt. Alte Dateien in `assets/` bleiben 7 Tage nach dem letzten Upload, zu dem sie gehörten (siehe unten, «Alte Dateien in assets/»).
6. Ein **Rauchtest** prüft, dass die Website genau den gebauten Stand ausliefert: Programm, alle Daten Byte für Byte, Schutz-Header, Umleitung auf HTTPS.

Ohne Änderung (gleiche Releases, gleicher Code) lädt ein Zeitplan-Lauf nur `data/status.json` neu, damit `checkedAt` den letzten erfolgreichen Prüflauf zeigt. Pushes auf `main` mit Änderungen in `web/`, `deploy/` oder `content/businesses/` bauen die Website ebenfalls neu. Commits aus Actions lösen keinen Push-Lauf aus; darum starten «KI-Texte» (`publish: direct`) und «Inhalte» den Workflow «Website» nach ihrem Commit selbst (ausser `DEPLOY_PAUSED` ist `true`).

Die Kennung des Stands (`fingerprint`) umfasst die Releases und die Git-Bäume von `web/`, `deploy/` und `content/businesses/`. Ein Commit nur unter `content/businesses/` (KI-Texte, Freigaben der Redaktion) ergibt so einen vollen Bau mit Upload, damit das Dashboard «KI-Texte» den Stand von `main` zeigt. Die Texte auf der Website ändern sich dabei nicht: Sie kommen aus den Releases und erscheinen erst mit dem nächsten Datenlauf oder «Jetzt veröffentlichen» (Abschnitt KI-Texte).

`data/status.json`:

| Feld | Bedeutung |
| --- | --- |
| `deployedAt` | Wann dieser Stand gebaut wurde |
| `checkedAt` | Beginn des letzten Zeitplan-Laufs, der Daten abrief und grün endete |
| `releases` | Releases, aus denen die Website besteht |
| `commit`, `fingerprint`, `trigger` | Code-Stand, Kennung des Stands, Auslöser |

`data/abruf.json` (für den Auslöser auf dem Hosting, `python -m deploy abruf`; ändert sich nur mit neuen Daten, ein Lauf ohne Änderung lädt es nicht neu):

| Feld | Bedeutung |
| --- | --- |
| `generated`, `timezone` | Wann geschrieben (UTC); Zeitzone der Uhrzeiten |
| `sessionTimes`, `checks` | Feste Termine und Fenster, Takt, Nachlauf der Prüfungen, aus dem Export-Feld `updates` (`config/schedule.yaml`). `checks` ist `null`, solange die Releases mit älterem Code gerechnet sind: dann prüft der Auslöser nicht |
| `weekly` | Wochenlauf ausserhalb der Sessionen (Wochentag nach ISO, Uhrzeit), aus `updates.outsideSession`; nur für die Seite Status der Redaktion |
| `sessions` | Nur laufende Sessionen (Status vorläufig): Rat, ID, erster und letzter Sessionstag, `lastVote` = Beginn der letzten Abstimmung (Zürcher Ortszeit, `null` ohne Abstimmung) |

## Einrichtung (einmalig)

Was nur die Projektleitung tun kann, weil es Zugang zu Metanet und zu den Repo-Einstellungen braucht:

1. **Zertifikat:** In Plesk bei der Domain unter Sicherheit → SSL/TLS-Zertifikate das Zertifikat von Let's Encrypt installieren.
2. **Apache und nginx:** Unter Hosting & DNS → Apache & nginx die «Intelligente Verarbeitung statischer Dateien» und «Statische Dateien direkt durch nginx bereitstellen» ausschalten. Sonst liefert nginx die Dateien aus, und die Server-Regeln (`.htaccess`) greifen nicht.
3. **Eigener Ordner:** Die Website liegt in einem Ordner, in dem sonst nichts liegt (Dokumentstamm der Domain). Der Upload löscht dort alles, was nicht zur Website gehört (ausser `.well-known/` und `cgi-bin/`).
4. **Eigenes FTP-Konto** (Plesk → FTP → FTP-Konto hinzufügen), Home-Verzeichnis = genau dieser Ordner, Passwort generieren. Nicht den Systembenutzer des Webspace verwenden: Der sieht alle Websites des Abos (Entscheid 7.12.2026). Das Passwort als Secret `METANET_FTP_PASSWORD` ablegen. SSH bleibt in Plesk verboten. Test auf dem eigenen Rechner: `curl --ssl-reqd --user <Konto> ftp://<Server>/` zeigt nur die Dateien der Website.
5. **Variablen** (Settings → Secrets and variables → Actions → Variables) gemäss Tabelle unten.
6. **Vor dem ersten Lauf:** Die Seite ist ab dem ersten Upload öffentlich (Entscheid 7.12.2026, kein Passwort). Darum vorher Datenschutzerklärung und Kontakt auf «Über uns» (Abschnitt Datenschutz) vervollständigen, mit der Aufbewahrungsfrist der Server-Protokolle bei Metanet. Wenn möglich bei Metanet kurze Aufbewahrung oder gekürzte IP-Adressen einstellen.
7. **Erster Lauf:** Actions → Website → Run workflow, «Hochladen» an. Liegen im Ordner noch Dateien von Plesk, bricht er mit einer Liste ab; nach Kontrolle der Liste noch einmal mit «ziel_leeren». Das Log des ersten Laufs ansehen (Plesk nutzt ProFTPD, lokal getestet wurde mit pure-ftpd, Supervision BC3). Der Rauchtest zeigt im Lauf, ob alles stimmt; danach prüft die Überwachung die Seite im Browser.
8. **E-Mail bei Fehlern:** GitHub → Settings → Notifications → Actions: E-Mail für fehlgeschlagene Workflows einschalten. Sonst bleiben rote Läufe von Zeitplan, Website und Überwachung unbemerkt. Für die Störungsmeldungen (unten, «Fehlerklassen und Störungen») das Repo beobachten (Watch → Custom → Issues): Dann kommt eine Mail beim Öffnen, bei Kommentaren und beim Schliessen eines Issues «Störung: …».
9. **Dependabot-Warnungen** einschalten: Settings → Advanced Security → «Dependency graph», «Dependabot alerts» und «Dependabot security updates» aktivieren.

| Name | Art | Inhalt |
| --- | --- | --- |
| `METANET_FTP_PASSWORD` | Secret | Passwort des FTP-Kontos |
| `METANET_PROTOCOL` | Variable | `ftps` (sonst gilt `sftp`, siehe unten) |
| `METANET_HOST` | Secret | Servername, wie im Zertifikat des FTP-Servers. Leer = kein Upload. Secret, damit er im öffentlichen Log nicht erscheint |
| `METANET_USER` | Secret | FTP-Konto (Secret wie der Servername) |
| `METANET_PATH` | Variable | `/`, wenn das Home-Verzeichnis des Kontos der Ordner der Website ist |
| `METANET_PORT` | Variable | Nur wenn nicht 21 (FTPS) bzw. 22 (SFTP) |
| `METANET_TLS_FINGERPRINT` | Variable | Letzter Ausweg, wenn kein Servername zum Zertifikat passt: SHA-1-Fingerabdruck genau dieses Zertifikats (steht in der Fehlermeldung). Muss nach jeder Erneuerung des Zertifikats ersetzt werden, sonst bricht jeder Upload ab |
| `SITE_URL` | Variable | Öffentliche Adresse, z. B. `https://example.ch` (für Rauchtest und Vergleich) |
| `DEPLOY_PAUSED` | Variable | `true` hält die automatischen Läufe an |
| `PRUEFEN_PAUSED` | Variable | `true` schaltet die 15-Minuten-Prüfung ab (Workflow «Prüfen» tut nichts); die festen Termine laufen weiter |
| `METANET_STATUS_URL` | Secret | Optional (M17): Adresse der Statusseite von Metanet, nur `https://<Host>` ohne Pfad. Fehlt sie, tut M17 nichts und alles läuft wie vorher (unten, «Statusseite von Metanet») |
| `METANET_SERVER` | Secret | Optional (M17): Name der Komponente unseres Servers auf der Statusseite, genau wie dort angezeigt. Secret, weil er eine Zugangsangabe ist |

Der Upload ist nur verschlüsselt möglich (Anmeldung, Listen und Dateien über TLS, Zertifikat geprüft); ein Server ohne TLS bricht ab. `METANET_HOST` muss der Name sein, auf den das Zertifikat des Servers lautet, nicht die IP-Adresse.

Schutz vor dem Löschen fremder Dateien (Supervision BC1):

- Enthält der Zielordner `httpdocs/` oder `logs/`, ist es der ganze Webspace: Abbruch, immer.
- Nach jedem vollen Upload liegt im Ziel die Marke `.politmap-deploy` (wird nie ausgeliefert). Fehlt sie und liegen im Ordner Dateien, die nicht zur Website gehören (z. B. die Startseite von Plesk), bricht der erste Upload ab und listet sie im Lauf. Nichts wird hochgeladen oder gelöscht; der Lauf ist damit zugleich ein Verbindungstest.
- Gehören die gelisteten Dateien weg: Actions → Website → Run workflow mit «ziel_leeren». Nur dieser eine Lauf darf sie löschen, danach gilt die Marke.

Alte Dateien in `assets/` (12.12.2026): Offene Tabs laden Teile des Programms erst beim Seitenwechsel nach. Wären die Dateien des vorherigen Stands sofort weg, bliebe die Seite dort leer. Darum:

- Das Löschen nach dem Upload lässt `assets/` und das Verzeichnis `.politmap-assets` aus (wird nie ausgeliefert, wie alle Punktdateien).
- In `.politmap-assets` steht pro Datei in `assets/`, wann sie zuletzt zu einem hochgeladenen Stand gehörte (Zeilen «Unix-Zeit Name»). Nach dem Upload bestimmt `python3 -m deploy assets` die Dateien, die seit mehr als `ASSET_KEEP_DAYS` (7, in `deploy/site.py`) zu keinem Stand gehören, und nur die werden gelöscht. Dateien ohne Eintrag zählen ab dem ersten Upload, der sie sieht. Ordner, Punktdateien, Namen mit `-` am Anfang und Namen mit anderen Zeichen als Buchstaben, Ziffern, `.`, `_`, `-` bleiben immer.
- Scheitert dabei etwas (Liste, Verzeichnis unlesbar, Auswertung), steht eine Warnung im Lauf, nichts wird gelöscht, und der Upload gilt trotzdem als gelungen. Bleibt die Warnung bei jedem Lauf («Auswertung gescheitert»), `.politmap-assets` per FTP löschen: Danach zählen alle Dateien ab dem nächsten Upload, gelöscht wird frühestens 7 Tage später.
- Ein Rollback lädt die Dateien des alten Stands wieder hoch; die des neueren bleiben 7 Tage.
- Beim ersten Upload mit «ziel_leeren» zeigt die Liste auch fremde Dateien in `assets/`; sie werden nicht sofort gelöscht, sondern nach 7 Tagen.

Das Passwort ist nur im Job «upload» sichtbar. Dieser Job nutzt keine fremden Actions und nicht den API-Schlüssel von ws.parl.ch. Das FTP-Konto erreicht nur den Ordner der Website (Entscheid 7.12.2026). Die Hosting-Secrets liegen im Environment `hosting`, das nur Läufe auf `main` erhalten; Workflows aus fremden Pull Requests sehen keine Secrets.

**SFTP statt FTPS** (z. B. mit eigenem Webspace-Abo, dessen Systembenutzer nur diese Website sieht): `METANET_PROTOCOL` leer lassen, Secret `METANET_SSH_KEY` (privater Schlüssel, erzeugt mit `ssh-keygen -t ed25519 -N "" -C "github-website" -f website-deploy`, öffentlicher Teil in `.ssh/authorized_keys` des Benutzers) und Variable `METANET_KNOWN_HOSTS` (Ausgabe von `ssh-keyscan -p <Port> <Host>`). Metanet nutzt für SSH den Port laut Hosting.

## Server-Regeln

`web/public/.htaccess` (landet mit dem Build im Web-Ordner):

- Nur HTTPS (Umleitung), dazu HSTS für ein Jahr.
- Content-Security-Policy: nur eigene Dateien und von der Besucherstatistik (Matomo, eigener Server, M15) genau zwei Dateien: `script-src` nur `https://analytics.sario.li/matomo.js`, `connect-src` und `img-src` nur `https://analytics.sario.li/matomo.php` (Zählung per `sendBeacon` oder `fetch`, Bild als Rückfall; Suchparameter zählen bei CSP-Pfaden nicht, nach einer Weiterleitung prüft der Browser nur noch den Server, nicht den Pfad). Ein Test hält CSP und die Adresse im Build (`VITE_MATOMO_URL` in `deploy.yml`, Dateinamen in `web/src/lib/analytics.ts`) gleich. Inline-Skripte nur mit Hash (Platzhalter `__INLINE_SCRIPT_HASHES__`, beim Upload ersetzt). Ein neues Inline-Skript in `web/index.html` ist erlaubt, der Hash kommt automatisch; ein Test prüft, dass Platzhalter und Skript zusammenpassen.
- Einbettung in andere Seiten über HTTPS ist erlaubt (`?theme=` für Einbettungen).
- Cache: Dateien in `assets/` ein Jahr, Seiten und Daten immer neu nachfragen.
- Fehlende Dateien in `assets/` und `data/` geben 404 statt der App.
- `pruefung.json` im Web-Ordner schreibt der Auslöser auf dem Hosting, nicht der Upload (unten, «Auslöser des Datenabrufs»); `connect-src 'self'` und `no-cache` decken sie ab.

Lokal geprüft mit Apache 2.4 (mod_rewrite, mod_headers, mod_ssl): Header, Umleitung, Cache, 404, versteckte Dateien, und im Browser keine CSP-Verletzung auf Bilanz, Liste, Detail, Methode.

## Notfall

**Prüfbericht rot.** Nichts geht online, der letzte gute Stand bleibt. Den Prüfbericht im Lauf öffnen (Zusammenfassung; Zeitplan: Artefakt `diagnose-<rat>` mit Prüfbericht, Export und Rohdaten, drei Tage; Website: Artefakt `pruefbericht`).

**Prüfbericht rot nur wegen KI-Texten** (M2, Entscheid E1 vom 17.12.2026): Ein Befund von `checks` in einem KI-Text (z. B. Zitat nicht im amtlichen Text, voller Name) sperrt nur diesen Text, nicht den Rat. Im Schritt «Export prüfen» (`pipeline.yml`) endet `checks verify --text-findings texte-zurueckhalten.json` dann mit Exit 3; der Schritt rechnet den Export mit denselben Snapshots ohne diese Texte noch einmal (`monitor build --snapshots-from … --withhold-texts …`, beim Befehl `run` `monitor analyze --withhold-texts …`, nichts neu geladen; Sessionsliste und Stichtag aus `data/last_run.json`, darum ohne Netz und ohne `PARL_API_KEY`) und prüft ihn ein zweites Mal ohne `--text-findings`. Nur wenn das grün ist, entsteht der Release; die Zahlen bleiben harte Sperre (Exit 1 ist sofort rot, wie bisher). Die Zusammenfassung nennt die zurückgehaltenen Texte (Nummer, Textart, Sprache, Code, nie Satztext), und der Job «Störungen» öffnet das Issue «Störung: KI-Text zurückgehalten, <Rat>» (Klasse A). Den Text im Dashboard «KI-Texte» bearbeiten oder neu schreiben lassen; der erste Datenlauf ohne Befund schliesst das Issue. Den ersten Prüfbericht mit den Textbefunden und die Liste behält das Artefakt `pruefbericht-textbefunde-<rat>-leg<n>` (7 Tage), auch wenn der Lauf danach grün ist; ist er rot, stehen beide zusätzlich in der Diagnose.

**Release scheitert beim Download des Artefakts** («Artifact download failed after 5 retries»): Im Lauf «Re-run failed jobs»; das Übergabe-Artefakt `release-<rat>` bleibt einen Tag.

**Falscher Stand online, schnell zurück (Rollback):**

1. Variable `DEPLOY_PAUSED` auf `true` setzen, damit der nächste Zeitplan-Lauf den Fehler nicht wieder hochlädt.
2. Unter Actions → Website einen früheren erfolgreichen Lauf öffnen; die Zahl am Ende der Adresse ist die Run-ID.
3. Run workflow mit `rollback_run` = diese Run-ID. Der Stand von damals wird unverändert hochgeladen und geprüft. Es zählen nur erfolgreiche Website-Läufe auf `main`; es bleiben nur der aktuelle und die zwei vorherigen Builds von `main`, höchstens 3 Tage (Speicher). Ist der gute Stand älter: Daten mit `releases` (unten) wählen oder den Code auf `main` zurücksetzen (Revert, danach baut ein Push die Website neu).
4. Ursache beheben, dann `DEPLOY_PAUSED` löschen.

**Älterer Datenstand mit aktuellem Code:** Run workflow mit `releases` = gewünschte Tags (mit Leerschlag getrennt). Auch sie werden vorher geprüft. Von Ständen älter als 48 Stunden gibt es nur noch den letzten pro Tag (unten, «Zwischenstände aufräumen»).

**Zu viele Läufe an Sessionstagen, Vorabfrage stört:** Variable `PRUEFEN_PAUSED` auf `true` setzen. Ab dem nächsten Start tut «Prüfen» nichts mehr (Lauf ohne Job, keine Kosten); die festen Termine 07:00, 13:30, 20:30 laufen wie vorher. Zurück: Variable löschen. Sollen auch keine Läufe «Prüfen» mehr entstehen: die frühere Fassung von `zeitplan-ausloeser.php` (Git-Historie) wieder aufs Hosting legen.

**Rauchtest rot.** Der Upload ist erfolgt, aber die Seite liefert nicht den gebauten Stand. Häufige Ursachen: falscher `METANET_PATH`, `.htaccess` wird nicht gelesen (Header fehlen), Umleitungsschleife bei HTTPS hinter einem Proxy. Im Zweifel Rollback.

**Rauchtest rot «liefert das Dashboard KI-Texte ohne Anmeldung».** Die Datei `redaktion/ki-texte.json` ist öffentlich abrufbar (gesperrte Sätze können Namen enthalten). Sofort: Variable `DEPLOY_PAUSED` auf `true` setzen und in Plesk im Dateimanager die Datei `redaktion/ki-texte.json` im Ordner der Website löschen. Ursache meist: nginx liefert statische Dateien an `.htaccess` vorbei aus (Einrichtung, Schritt 2). Danach `DEPLOY_PAUSED` löschen.

**Rauchtest rot «PHP-Quelltext der Passkey-Bibliothek» oder «passkey.js … weicht ab».** Die Server-Regeln von `/redaktion/` greifen nicht. Die Bibliothek ist öffentlicher Code ohne Geheimnisse, aber dieselbe Lücke kann andere Dateien unter `redaktion/` freigeben. Vorgehen wie beim Dashboard oben (Einrichtung, Schritt 2); Anmeldung mit Passwort und App-Code geht weiter.

**Zugang verloren oder verdächtig:** In Plesk das Passwort des FTP-Kontos neu generieren und das Secret `METANET_FTP_PASSWORD` ersetzen (bei SFTP: Zeile in `.ssh/authorized_keys` entfernen, neues Paar, Secret ersetzen). Bei Verdacht auch das Passwort des Hosting-Kontos und des GitHub-Kontos wechseln.

## Wartung und Überwachung

Automatisch:

| Workflow | Wann | Was |
| --- | --- | --- |
| Prüfen (`pruefen.yml`) | an Sessionstagen alle 15 Minuten (Auslöser auf dem Hosting) | Nur Kennungen der Abstimmungen abfragen; bei neuen den Zeitplan starten (unten, «Prüfen alle 15 Minuten») |
| Releases aufräumen (Job in `zeitplan.yml`) | nach jedem Zeitplan-Lauf mit `publish` | Ältere Zwischenstände löschen (unten, «Zwischenstände aufräumen») |
| Überwachung (`ueberwachung.yml`) | täglich nach 07:00 (aus dem Zeitplan), nach jedem Upload (Job check in «Website»; nach dem Upload eines Zeitplan-Laufs mit der Frische pro Rat für dessen Termin) | Seite erreichbar, Zertifikat noch mindestens 14 Tage gültig, Datenstand höchstens 8 Tage alt, Kennzahlen im Browser sichtbar auf Startseite und Bilanz (über den Link «Zur Bilanz» oder die Weiterleitung), Deutsch und Französisch; an Sessionstagen pro Rat der letzte feste Termin online (unten, «Frische pro Rat») |
| Nachkontrolle (`nachkontrolle.yml`) | am 1. des Monats 02:30 (Zeitplan von GitHub), von Hand | Abgeschlossene Sessionen neu abrufen und mit dem Stand online vergleichen (unten, «Nachkontrolle und Übernahme einer Korrektur») |
| Störungen (Job in jedem Betriebs-Workflow) | am Ende von Zeitplan, Website, KI-Texte, Inhalte, Nachkontrolle | Ein Issue «Störung: …» pro Ursache führen, Nachversuch bei Klasse B (unten, «Fehlerklassen und Störungen») |
| Sicherheit (`audit.yml`) | Montag 06:15, bei jedem PR auf `main` (ausser nur `content/businesses/`, M16) | Bekannte Schwachstellen in Python- und Website-Paketen (pip-audit, npm audit), Workflows (zizmor) |
| Statusseite von Metanet (Schritt in Überwachung, Website, Prüfen) | vor jeder Überwachung und jedem Upload, an Sessionstagen alle 15 Minuten | Stand von Server, Netzwerk, DNS und Wartungen lesen; bei gemeldeter Störung oder Wartung Upload und Überwachung verschieben (unten, «Statusseite von Metanet») |
| Dependabot (`.github/dependabot.yml`) | monatlich, gebündelt | Update-PRs für Python, Website und Actions, pro Bereich höchstens einer für kleine Updates und einer für grosse Versionssprünge; neue Versionen erst nach 7 Tagen. Sicherheitsupdates sofort, sobald eingeschaltet (Einrichtung, Schritt 9) |

Rot ist seit 17.12.2026 nur noch, was einen Menschen braucht (Klasse A sofort, Klasse B beim zweiten Fehlversuch); dazu kommt pro Ursache ein Issue (unten). Jeder rote Lauf kommt per E-Mail an das GitHub-Konto, das den Workflow zuletzt geändert hat, sofern dort unter Settings → Notifications → Actions «Only notify for failed workflows» per E-Mail eingeschaltet ist (bei der Einrichtung prüfen). Dependabot-PRs gehen wie alle PRs durch die Supervision und brauchen eine Freigabe.

Besucherstatistik (Matomo): zählt nur im Build des Workflows «Website». In Matomo unter Administration → Websites → Globale Einstellungen den User-Agent `HeadlessChrome` ausschliessen, sonst zählt die Überwachung täglich und nach jedem Upload mit (Supervision BI4). Die Überwachung lädt Matomo weiter und bemerkt so, wenn die CSP die Zählung blockiert.

Sicherheit der Besucherstatistik (Supervision BK1, M15): Die CSP vertraut vom Matomo-Server nur noch `matomo.js` (Skript) und `matomo.php` (Zählung), nicht mehr dem ganzen Server. Würde der Matomo-Server übernommen, könnte ein veränderter `matomo.js` trotzdem Zahlen auf der Seite verfälschen. Darum Matomo automatisch aktualisieren lassen und für alle Matomo-Konten die Zwei-Faktor-Anmeldung einschalten. Blockiert die CSP die Zählung (z. B. weil Matomo den Pfad ändert), meldet die Überwachung «CSP blockiert …».

**Frische pro Rat** (M8, `python3 -m deploy freshness`, `deploy/freshness.py`): Liest `data/status.json` und `data/abruf.json` der Website und über die API (Rechte `contents: read`, `actions: read`) die Läufe des Zeitplans auf `main` und die Releases.

- Nur für Räte mit laufender Session in `abruf.json`, an deren Sessionstagen wie im Zeitplan (erster bis letzter Tag und der Tag danach).
- Nach dem Upload eines Zeitplan-Laufs (Job check in «Website», ausgelöst über `workflow_run`) ist massgebend der letzte feste Termin (07:00, 13:30, 20:30) bis zum Start dieses Zeitplan-Laufs, also der eben hochgeladene (`--schedule-start`). So wird jeder feste Termin direkt nach seinem Upload geprüft, ohne dass der Zeitplan auf die Überwachung wartet (Review R4, 17.12.2026). Nach einem Lauf aus «Prüfen» ist es der letzte feste Termin vor dessen Start.
- Sonst (Überwachung im Zeitplan um 07:00 vor dem Upload, Push, von Hand, Nachversuch) der letzte feste Termin, der mindestens `monitoring.online_delay_minutes` (90, `config/schedule.yaml`) zurückliegt; die Überwachung um 07:00 prüft so den Vorabend.
- Online ist der Termin, wenn ein Release des Rats online ist, dessen Abruf nach dem Termin begann, oder wenn ein Zeitplan-Lauf seit dem Termin den Rat grün abgerufen hat (Job «<rat> Legislatur <n> / run» grün, «… / release» nicht rot): Ohne neue Abstimmungen entsteht kein Release, der alte gilt weiter.
- Zusätzlich muss jeder Release des Rats aus diesen Zeitplan-Läufen online sein, sobald er länger als die Toleranz veröffentlicht ist.
- Ist die API nicht lesbar, zählt nur der Release online (Warnung). Fehlt `abruf.json`, ist der Lauf rot. Mit `DEPLOY_PAUSED` (Rollback) entfällt die Prüfung.

Von Hand:

- Jährlich: Passwort des FTP-Kontos wechseln (bei SFTP: Schlüssel wechseln, Host-Key abgleichen). Neue Versionen und Sicherheitsmeldungen der Passkey-Bibliothek ansehen (Abschnitt Redaktion, «Bibliothek»).
- Actions sind auf Commits gepinnt (Kommentar = Version). Neue Actions nur gepinnt aufnehmen; den Commit liefert das Log eines Laufs («Download action repository … (SHA:…)») oder Dependabot.
- Speicher: Im öffentlichen Repo sind Minuten und Artefakt-Speicher bei GitHub frei. Artefakte bleiben trotzdem kurz, damit nichts Altes herumliegt. Aufbewahrung:

  | Artefakt | Workflow | Frist | Wozu |
  | --- | --- | --- | --- |
  | `release-<rat>` | Pipeline | nach dem Release gelöscht, sonst 1 Tag | Übergabe an den Job «release» (bei GitHub): nur Rohdaten-Archiv, Bilanz, Index, Berichte, Änderungsliste (NR rund 85 MB, SR rund 32 MB) |
  | `diagnose-<rat>` | Pipeline | 3 Tage, nur bei Fehlern | Prüfbericht, Export und Rohdaten des roten Laufs |
  | `pruefbericht-textbefunde-<rat>-leg<n>` | Pipeline | 7 Tage, nur bei Textbefunden (Exit 3) | Erster Prüfbericht mit den Textbefunden und die Liste `texte-zurueckhalten.json`, auch bei grünem Lauf |
  | `website` | Website | die drei neusten von `main` (aktueller Stand und zwei für Rollback), höchstens 3 Tage | Upload und Rollback (rund 22 MB pro Build, dazu einige MB für das Dashboard «KI-Texte»); Job «aufraeumen» löscht ältere nach jedem Upload |
  | `status` | Website | 1 Tag | Upload von `data/status.json` im selben Lauf |
  | `pruefbericht`, `pruefbericht-<rat>` | Website, Prüfbericht | 7 Tage | Prüfbericht; der Text steht auch in der Zusammenfassung |
  | `inhalte` | Inhalte | 30 Tage | Änderung aus der Redaktion (wenige KB) |
  | `texte` | KI-Texte | 1 Tag | Übergabe der neuen Texte an den Job «uebernehmen» bzw. «pull-request» (Patch, Zusammenfassung, Änderungsliste) |
  | `blindvergleich` | KI-Texte | 7 Tage | Bewertungsseite und Schlüssel eines Blindvergleichs |
  | `stoerung-<Bereich>` | Zeitplan, Pipeline, Website, Überwachung, KI-Texte, Nachkontrolle | 1 Tag | Befunde der Fehlerklassen für den Job «Störungen» desselben Laufs (wenige Bytes, ohne Logzeilen); eindeutig pro Job, z. B. `stoerung-website-upload`, `stoerung-texte-zurueckgehalten-<rat>-leg<n>` |
  | `nachkontrolle-<rat>` | Nachkontrolle | 30 Tage | Bericht von `monitor recheck` |
  | `metanet-status` | Überwachung, Prüfen | 2 Tage | Bereinigter Stand der Statusseite von Metanet für die Seite Status (wenige KB; nur Zustände, Zeiten, Titel ohne Servernamen; unten, «Statusseite von Metanet») |


## Fehlerklassen und Störungen

Entscheid E3 vom 17.12.2026 (M6, M7): Ein Fehler wird nach Ursache eingeordnet, und gemeldet wird pro Ursache, nicht pro Lauf. Regeln, Muster und Texte stehen in `config/stoerungen.yaml` (eigene Version, ändert keine Kennzahl), der Code in `deploy/stoerung.py` (nur Standardbibliothek, Tests in `tests/test_stoerung.py`).

| Klasse | Was | Erster Fehlversuch | Zweiter Fehlversuch |
| --- | --- | --- | --- |
| A Datenfehler | Prüfbericht, Schema, Rechnung, Zugang, Zielordner, Inhalt des Rauchtests, Anzeigefehler in der Überwachung (CSP, Programmfehler, auch neben einem Ausfall), Stand eines Rollback-Laufs nicht ladbar, Frische pro Rat, Nachkontrolle mit Unterschied, zurückgehaltener KI-Text, KI-Texte nicht prüfbar (Rohdaten fehlen), und alles, was keine Regel kennt | sofort rot, Issue | – |
| B Betrieb | Hosting beim Upload, Rauchtest oder in der Überwachung nicht erreichbar; technischer Fehler beim Anbieter der KI-Texte; Konflikt mit `main` beim Übernehmen der KI-Texte; Störung bei GitHub (Artefakt, API); Abruffehler der Nachkontrolle | grün mit Hinweis (`::warning::` und Zusammenfassung), zweiter Versuch nach rund 30 Minuten | rot, Issue |
| C harmlos | abgebrochen oder abgelöst (Warteschlange), übersprungen, Läufe ohne Jobs (M5) | nie rot, keine Meldung | – |

**Einordnen** (`python3 -m deploy klasse`): Schritte, die Klasse B haben können, laufen mit `continue-on-error` und schreiben ihre Ausgabe in eine Datei; der Schritt danach prüft sie gegen die Regeln seiner Prüfstelle (`areas`, z. B. `upload`, `rauchtest`, `ueberwachung-erreichbar`). Klasse B im ersten Versuch: Hinweis, Exit 0, Ausgabe `retry=true`, die folgenden Schritte (Rauchtest, Überwachung, Aufräumen) lassen aus. Sonst rot wie bisher. Bei Klasse A ändert sich am Verlauf nichts. Der Befund (Bereich, Ursache, Bezeichnung, nie die Logzeile) kommt als Artefakt `stoerung-<Bereich>` in den Lauf; jeder Job mit `deploy klasse` lädt ihn hoch (ein Test prüft das). Ist ein Job ohne Befund rot, bestimmt der Name des roten Schritts die Ursache (`steps`, pro Workflow übersteuerbar: «KI-Texte mit checks prüfen» scheitert in «KI-Texte» nur, wenn Rohdaten fehlen, und heisst dort «nicht prüfbar», in «Inhalte» «Entwurf mit neuem Befund»).

**Nachversuch** (`nachversuch.yml`): Der Job «Störungen» startet bei Klasse B im ersten Versuch den Workflow «Nachversuch» mit dem Ziel und den Eingaben des Laufs. Er wartet `retry_minutes` (30; nach einer Meldung von Metanet bis nach deren Ende, höchstens 3 Stunden, unten «Statusseite von Metanet») in einer eigenen Warteschlange pro Ziel, blockiert also weder Zeitplan noch Website, und startet dann das Ziel mit `attempt: 2`:

- Website: `upload` und `force` an, `releases` und `rollback_run` wie im ersten Lauf; nie mit `ziel_leeren`, nicht bei `DEPLOY_PAUSED`. `force`, weil ein abgebrochener Upload einen halben Stand hinterlassen kann.
- Überwachung: läuft als Job im Lauf «Nachversuch», der danach selbst meldet (so braucht `ueberwachung.yml` kein Recht auf Issues).
- KI-Texte: dieselben Eingaben ohne `force` und `kinds`, nie bei `mode: compare`. Fertige Texte des ersten Laufs sind schon übernommen; der zweite macht mit den offenen weiter. Ohne `force`, weil ein erzwungenes Neuschreiben sonst auch die schon neu geschriebenen Texte noch einmal bezahlte (Review R12); was offen blieb, im Dashboard erneut erzwingen.
- Nachkontrolle: nur der betroffene Rat, dieselben Sessionen; sind beide Räte betroffen, ein Nachversuch mit `rat: beide` (`merge` in `config/stoerungen.yaml`, Review R3).

Ein Lauf mit `attempt: 2` plant nie einen weiteren: höchstens ein Nachversuch pro Fehler. Gibt es keinen Nachversuch (Start gescheitert, Lauf mit `ziel_leeren` oder `mode: compare`), öffnet der Job «Störungen» sofort das Issue; es nennt dann unter «Nachversuch» den Grund statt eines gescheiterten zweiten Versuchs (Review R7). Von Hand: Actions → Website (bzw. KI-Texte, Überwachung, Nachkontrolle) → Run workflow, `attempt` leer lassen.

**Issues «Störung: …»** (Job «Störungen», Baustein `stoerung.yml`, am Ende von Zeitplan, Website, KI-Texte, Inhalte, Nachkontrolle und Nachversuch, nur auf `main`): Der Job liest die Jobs des Laufs über die API und die Befunde und bestimmt pro Bereich (Planung, Datenlauf pro Rat, KI-Text zurückgehalten pro Rat, Website Bau, Website Upload, Überwachung, KI-Texte, Inhalte, Nachkontrolle pro Rat) grün, rot, Nachversuch oder nichts. Schlüssel der Ursache ist `<Bereich>:<Klasse>`, unsichtbar im Text des Issues (`<!-- stoerung {...} -->`).

- **Erster Fehler** (Klasse A sofort, Klasse B beim zweiten Fehlversuch): neues Issue mit Label «Störung» (legt der Job selbst an), Titel «Störung: <Bereich> (<Ursache>)». Inhalt: was, seit wann (Zürcher Zeit), letzter Lauf mit Link und Zahl der Fehlläufe, nächste Aktion, bei Bedarf Einzelheiten (Nummern von Geschäften oder Sessionen, Codes). Nie Logzeilen, Adressen, Hostnamen oder Namen: das Repo ist öffentlich.
- **Weitere Läufe derselben Ursache:** Der Text oben wird nachgeführt (ohne Mail). Ein Kommentar (Mail) kommt höchstens einmal pro Lauf, und nur wenn sich Ursache oder Einzelheiten geändert haben oder der letzte Kommentar `comment_min_hours` (6) zurückliegt. Sonst kämen an Sessionstagen Dutzende Mails pro Ursache.
- **Erster grüner Lauf des Bereichs:** Kommentar «Behoben …» und Issue geschlossen (alle Klassen des Bereichs).
- Laufen zwei Läufe gleichzeitig, gilt das ältere Issue; das neuere schliesst der Job als doppelt.
- Der Job hat `continue-on-error`: Eine Störung bei GitHub beim Melden färbt keinen Lauf rot (die Redaktion zeigt «übernommen» am Ergebnis von «Inhalte», die Website nimmt `checkedAt` nur aus grünen Zeitplan-Läufen). Er hat als einziger Job `issues: write`; `actions: write` für die Jobs des Laufs und den Start von «Nachversuch».
- Ein Issue lässt sich jederzeit von Hand schliessen; tritt die Ursache wieder auf, öffnet der nächste Lauf ein neues.

**KI-Texte vor `main` mit checks** (M1): «KI-Texte» (vor «uebernehmen» bzw. vor dem Push des Branches) und «Inhalte» (vor dem Commit) prüfen die im Lauf geänderten Dateien unter `content/businesses/` mit `checks texts` gegen die Rohdaten (Zitate im amtlichen Text, volle Namen, Form). Neu ist ein Befund, den die Datei auf `main` für Geschäft, Textart, Sprache und Code nicht schon hatte (`python3 -m deploy textbefunde neu`, `deploy/textbefunde.py`); nur neue Befunde zählen, damit ein Lauf oder ein Mensch nicht wegen eines alten Befunds gesperrt wird.

- «KI-Texte»: Ein Geschäft mit neuem Befund geht nicht nach `main` und nicht in den Branch `texte/…` (Datei wie auf `main`, eine neue wird gelöscht), wie heute die Liste K18. Zusammenfassung und Commit nennen Nummer, Textart, Sprache und Code. Ein neues Geschäft ohne Datei auf `main` schreibt der nächste Lauf neu (Kosten wie bei K18).
- «Inhalte»: Der Entwurf scheitert mit der Meldung «Entwurf nicht übernommen: neuer Befund in <Nummer>», `main` bleibt unverändert. Das widerspricht nicht dem Grundsatz, dass die KI Texte von Hand nicht sperrt: `checks` ist keine KI, sondern die Nachrechnung, die auch den Datenlauf sperrt, und Zitat- und Namensregeln lassen sich nie übersteuern ([texte.md](texte.md)).
- Ohne Rohdaten oder Einzelstimmen (Exit 2) übernimmt keiner der beiden etwas: Namen blieben sonst ungeprüft.

## Statusseite von Metanet (M17)

Wunsch vom 17.12.2026, Entscheid E6 offen: gebaut ist Variante B (verschieben), umschaltbar in `config/stoerungen.yaml` unter `metanet.mode` (`verschieben` oder `anzeigen`, Version erhöhen). Code `deploy/metanet.py` (nur Standardbibliothek, Tests `tests/test_metanet.py`).

**Einrichtung (Projektleitung):** Secrets `METANET_STATUS_URL` (Adresse der Statusseite, `https://<Host>`) und `METANET_SERVER` (Name unserer Komponente, wie auf der Statusseite angezeigt) als Repo-Secrets setzen (Settings → Secrets and variables → Actions → Secrets, nicht im Environment `hosting`: die Überwachung läuft ohne Environment). Fehlt eines, tut M17 nichts. Optional für den Link im Dashboard: auf dem Hosting `redaktion-daten/metanet-statusseite.txt` mit der Adresse. PHP auf dem Hosting braucht `ZipArchive` (Plesk: PHP-Erweiterung `zip`), sonst zeigt das Dashboard den Teil als «nicht abrufbar». Danach den nächsten Lauf «Überwachung» ansehen: Die Zusammenfassung nennt «Statusseite von Metanet: Server funktionsbereit, …» oder den Grund, warum sie nicht lesbar ist («nicht erreichbar», «Antwort in unbekannter Form», «unser Server steht nicht auf der Statusseite»: dann stimmt `METANET_SERVER` nicht).

**Abruf:** Die Statusseite läuft bei hund.io. Der Schritt «Metanet abfragen» liest den Ereignisstrom `<Statusseite>/live/v2/status_page` (Server-Sent Events) und nimmt das erste Ereignis mit dem ganzen Stand (`init_event`, JSON). Höchstens `metanet.timeout_seconds` (10), der Schritt hat `continue-on-error` und `timeout-minutes: 1`; jeder Fehler und jede unbekannte Form ergeben «nicht lesbar», und dann läuft alles wie ohne Statusseite. Er läuft in der Überwachung (täglich nach 07:00 und nach jedem Upload), vor jedem Upload (Job «upload» in «Website») und in «Prüfen» (an Sessionstagen alle 15 Minuten, eigener Job «Metanet» ohne den API-Schlüssel). Überwachung und Prüfen legen das Ergebnis als Artefakt `metanet-status` ab.

**Annahmen zum Format** (nicht dokumentiert, aus dieser Umgebung nicht prüfbar): Komponenten stehen in Listen unter `components` (auch in Hüllen `{"data": […]}` und in Gruppen), mit `name` und `state` (1, 0, -1 wie die REST-API von hund.io, oder Wörter wie `operational`, `degraded`, `outage`, `maintenance`); Gruppen unter `groups` mit `name` und den Kennungen oder Objekten ihrer Komponenten. Meldungen stehen unter `issues`, `ongoing`, `upcoming`, `recent` und ähnlichen Schlüsseln, mit `title`, Beginn (`starts_at`, `began_at`, …) und Ende (`ends_at`, `ended_at`, …) als ISO-Zeit oder Unix-Zeit, `scheduled` für Wartungen, `resolved`, `cancelled`, `standing` und den betroffenen Komponenten unter `components` (Kennungen oder Objekte). Was der Parser nicht sicher deuten kann, lässt er weg; eine Meldung ohne Zeit gilt nur unter `ongoing` als laufend. Ist das Format anders, meldet der Lauf «Antwort in unbekannter Form», und `deploy/metanet.py` muss angepasst werden (nichts sonst ändert sich).

**Rollen:** unser Server = Komponente mit dem Namen aus `METANET_SERVER` (auch nur der erste Teil des Namens), Netzwerk und DNS = Komponenten, deren Name oder Gruppe auf `metanet.network` bzw. `metanet.dns` passt; mehrere Komponenten zählen mit dem schlechtesten Zustand.

**Verhalten der Läufe** (`mode: verschieben`):

- Läuft laut Statusseite eine Wartung oder Störung an unserem Server oder am Netzwerk (Meldung mit betroffener Komponente, eine Störung nur in den ersten `max_incident_hours` (24), keine Dauermeldung; oder Zustand aus `pause_states`), versucht der Lauf nichts: kein Upload, keine Prüfung der Website. Er endet grün mit dem Hinweis «Wartung bei Metanet bis …» (`::warning::`, Zusammenfassung), ohne Mail und ohne Issue. Der Job «Upload» zeigt dann den Schritt «Verschoben wegen Metanet».
- Der Job «Störungen» plant den Nachversuch (`nachversuch.yml`, Eingabe `warten_bis`): bis zum gemeldeten Ende plus `after_end_minutes` (15), wenn das Ende höchstens `max_wait_hours` (3) entfernt ist; ohne gemeldetes Ende nach `retry_minutes` (30). Liegt das Ende weiter weg, gibt es keinen Nachversuch: Der nächste feste Termin (bzw. die nächste Überwachung) holt es nach. Der Nachversuch ist Versuch 2: Meldet Metanet dann immer noch eine Störung, verschiebt er nicht noch einmal, sondern wartet auf den nächsten festen Termin.
- Scheitert ein Upload, Rauchtest oder eine Prüfung der Überwachung mit «Hosting nicht erreichbar» oder unbekanntem Fehler (`metanet.areas`, `metanet.override`), während Metanet eine Störung oder Wartung meldet (zur selben Zeit neu abgefragt, sonst der Stand vom Beginn des Jobs, höchstens 60 Minuten alt), ordnet `deploy klasse` ihn als Klasse B «Störung oder Wartung bei Metanet gemeldet» ein (auch mit `mode: anzeigen`). Der Nachversuch wartet wie oben bis nach dem gemeldeten Ende. Datenfehler (Prüfbericht, Anzeige, Zugang) bleiben Klasse A.
- Fällt eine angekündigte Wartung (unser Server oder Netzwerk, nächste `horizon_days` (14) Tage) in einen festen Termin einer laufenden Session (`data/abruf.json`: Sessionstage wie im Zeitplan, Uhrzeiten `session_times`, Termin bis `slot_minutes` (60) danach), öffnet der Job «Störungen» einmal das Issue «Hinweis: Wartung bei Metanet in einem festen Termin» (Bereich `metanet-termin`, Klasse C, Label «Störung»). Es nennt nur die betroffenen Termine, bekommt keine Kommentare (neue Termine ergänzen nur den Text) und schliesst sich, sobald keine Wartung mehr in einen festen Termin fällt. Gemeldet wird über die Überwachung im Zeitplan (07:00) und nach jedem Upload.
- Statusseite nicht erreichbar oder nicht lesbar: alles wie vorher (Klasse B für das Hosting, Nachversuch nach 30 Minuten).
- `mode: anzeigen`: nichts wird verschoben; Dashboard, Einordnung und Hinweis-Issue bleiben.

**Geheimnisse:** `METANET_SERVER` und `METANET_STATUS_URL` kommen nur als `env` in die Schritte, die `deploy/metanet.py` aufrufen («Metanet abfragen», die Schritte «… einordnen» mit `--metanet`), nie in einen Befehl (ein Test prüft das). Das Skript maskiert zu Beginn beide Werte, den Host und den ersten Teil der Namen (`::add-mask::`), gibt nur Zustände aus und ersetzt in Titeln von Meldungen unseren Servernamen durch «unser Server», die Adresse der Statusseite durch «Statusseite» und alle anderen Hostnamen durch «Server»; Adressen und E-Mail-Adressen fallen weg, Titel höchstens `title_max` (120) Zeichen. Das Artefakt `metanet-status` ist öffentlich (öffentliches Repo) und enthält darum keine Namen und keine Kennungen von Komponenten. Restrisiko: Zeitpunkte von Wartungen in Artefakt, Log («Wartung bei Metanet bis …») und Hinweis-Issue lassen sich mit der öffentlichen Statusseite vergleichen; bei einer Meldung, die nur unseren Server betrifft, liesse sich so der Server erraten.

**Grenzen:** Die Statusseite kennt nur, was Metanet meldet. Eine Sperre von Verbindungen aus GitHub (17.12.2026) steht nicht dort: Dann bleibt es bei Klasse B «Hosting nicht erreichbar».

## Auslöser des Datenabrufs auf dem Hosting

GitHub verwirft geplante Läufe unter Last ohne Meldung (7.12.2026: 12:30 und 13:30 fielen aus). Darum startet eine geplante Aufgabe in Plesk den Workflow «Zeitplan» über die API (Entscheid 7.12.2026). Das Skript `deploy/zeitplan-ausloeser.php` läuft alle 15 Minuten und startet in den ersten 15 Minuten nach 07:00, 13:30 oder 20:30 Zürcher Zeit den Zeitplan, immer mit `publish: true` und der Uhrzeit als `slot`. Was abgerufen wird, entscheidet `monitor due` auf GitHub, die Prüfsperre gilt wie bei geplanten Läufen. Mehr im Abschnitt Zeitplan von [architektur.md](architektur.md).

Ist kein fester Termin fällig, liest es `https://politmap.ch/data/abruf.json` (höchstens 10 Sekunden) und startet den Workflow «Prüfen» (`pruefen.yml`, Eingabe `slot` = Viertelstunde), wenn

- heute ein Sessionstag ist (erster bis letzter Tag einer Session in `abruf.json`) und die Viertelstunde im Fenster `checks.from` bis vor `checks.until` liegt (08:00 bis 23:00), oder
- es ausserhalb des Fensters ist (abends nach `until`: heute Sessionstag; vor `from`: gestern Sessionstag) und die letzte Abstimmung (`lastVote`) weniger als `checks.nightGraceMinutes` (90) Minuten zurückliegt (Nachtsitzungen),
- und die Viertelstunde keine Uhrzeit eines festen Termins ist und in den Takt `checks.intervalMinutes` passt (15: jede Viertelstunde; 30: jede zweite).

Fenster, Takt und Nachlauf stehen nicht im Skript, sondern in `config/schedule.yaml` (über den Export in `abruf.json`). Fehlt `abruf.json`, ist sie unlesbar oder ohne `checks`, startet das Skript keine Prüfung, schreibt eine Zeile und endet ohne Fehler (keine Mail von Plesk). Die Probe (`--probe`) zeigt zusätzlich, ob `abruf.json` lesbar ist.

**Stand der Prüfungen auf der Website (`pruefung.json`):** Nach jedem Lauf, auch wenn nichts fällig ist, schreibt das Skript `pruefung.json` in den Web-Ordner der Website (Seite «Daten»: aktiv, Nachlauf, pausiert, verzögert; letzte und nächste Prüfung). Geschrieben wird atomar (Temporärdatei mit Punkt am Anfang im selben Ordner, dann umbenennen, Rechte 644). Inhalt (Version 1, Zeiten ISO 8601 mit Zürcher Offset):

| Feld | Inhalt |
| --- | --- |
| `runAt` | dieser Lauf des Auslösers (alle 15 Minuten) |
| `lastCheckAt`, `lastCheckOk` | letzter Startversuch von «Prüfen» und ob GitHub ihn angenommen hat (`true`/`false`, `null` ohne Versuch) |
| `lastFullAt` | letzter von GitHub angenommener Start eines festen Termins (07:00, 13:30, 20:30) an einem Tag, an dem laut `abruf.json` eine Session läuft oder gestern endete (Schlusslauf); an anderen Tagen, ohne lesbare `abruf.json` und beim Wochenlauf bleibt der alte Wert |

Ohne Start in diesem Lauf übernimmt das Skript `lastCheckAt`, `lastCheckOk` und `lastFullAt` aus der vorhandenen Datei. Den Web-Ordner nennt die Umgebungsvariable `POLITMAP_SITE_DIR` oder, wenn sie fehlt, die erste Zeile der Datei `.politmap-site-dir` neben dem Skript (Pfad steht nie im Repo). Fehlt beides oder ist der Ordner nicht beschreibbar, schreibt das Skript eine Zeile auf die Ausgabe und startet trotzdem wie sonst; der Exit-Code ändert sich nie (keine Mail von Plesk). Die Probe meldet, ob `pruefung.json` beschreibbar ist. Der Upload (`deploy/upload.sh`) lädt `pruefung.json` nie hoch und löscht sie nie (Ausnahme bei `mirror --delete`). `PRUEFEN_PAUSED` sieht das Skript nicht (Variable auf GitHub): Es startet «Prüfen» weiter, `lastCheckOk` bleibt `true`. Die Header-Regeln in `web/public/.htaccess` passen ohne Änderung: `connect-src 'self'` erlaubt den Abruf, `no-cache` gilt für alles ausser `assets/`.

**Nach dem Merge von `pruefung.json` (einmalig, Projektleitung):**

1. Das neue `deploy/zeitplan-ausloeser.php` aus `main` über die alte Datei im Ordner `zeitplan/` auf dem Hosting kopieren (Token-Datei und Plesk-Aufgabe bleiben).
2. Im Ordner `zeitplan/` die Datei `.politmap-site-dir` anlegen, eine Zeile: der absolute Pfad des Web-Ordners der Website (derselbe Ordner, in den der Upload lädt und in dem `index.html` liegt). Rechte 600. Statt der Datei geht auch die Umgebungsvariable `POLITMAP_SITE_DIR`, falls die Plesk-Aufgabe Variablen setzen kann.
3. `php zeitplan/zeitplan-ausloeser.php --probe` ausführen: Die Ausgabe endet mit «pruefung.json beschreibbar». Sonst Pfad und Schreibrechte des Kontos der geplanten Aufgabe auf den Web-Ordner prüfen.
4. Nach spätestens 15 Minuten liefert `/pruefung.json` der Website einen aktuellen `runAt`.

**Nach dem Merge der 15-Minuten-Prüfung (einmalig, Projektleitung):** das neue `deploy/zeitplan-ausloeser.php` aus `main` über die alte Datei im Ordner `zeitplan/` auf dem Hosting kopieren (Token-Datei und Plesk-Aufgabe bleiben), dann `php zeitplan/zeitplan-ausloeser.php --probe` ausführen. Bis dahin läuft alles wie bisher: nur die festen Termine. Gestartet wird «Prüfen» erst, wenn nach dem Merge ein Website-Lauf `abruf.json` mit `checks` hochgeladen hat, also nach dem ersten Zeitplan-Lauf mit neuem Code und neuen Daten. Der Token braucht keine weiteren Rechte («Actions: Read and write» gilt für alle Workflows des Repos).

1. **Token:** Fine-grained Token auf GitHub (Settings → Developer settings → Fine-grained tokens), nur dieses Repo, nur die Berechtigung «Actions: Read and write», Ablauf «No expiration» (Entscheid 7.12.2026). Bei Verdacht auf Missbrauch sofort löschen und neu ausstellen. Bei einem neuen Repo (siehe unten) neu anlegen.
2. **Ablage:** Skript und Token ausserhalb von `httpdocs`, z. B. im Home unter `zeitplan/`. Der Token steht nie im PHP-Code, sondern allein in der Datei `zeitplan/.zeitplan-token` (Rechte 600).
3. **Plesk-Aufgabe:** Geplante Aufgaben → «PHP-Skript ausführen» (nicht «URL abrufen»), Skript `zeitplan/zeitplan-ausloeser.php`, Cron-Stil `*/15 * * * *`, Benachrichtigung nur bei Fehlern. Probe mit dem Argument `--probe` startet nichts. Das Skript gibt den Token nie aus, nur Status und Antwort von GitHub.
4. **Restrisiko:** «Actions: write» erlaubt auch, den Workflow «Website» von Hand zu starten, also einen Rollback auf einen älteren guten Stand oder `ziel_leeren`. Code, Daten und Secrets kann der Token nicht ändern, und vor jedem Upload laufen die Prüfungen aus `checks/`. Bei Verdacht den Token auf GitHub widerrufen.
5. **Notfall:** Die Aufgabe in Plesk deaktivieren. Seit 8.12.2026 hat der Zeitplan keine eigenen Startzeiten bei GitHub mehr (D20): Ohne Auslöser gibt es keinen automatischen Abruf, bis die Aufgabe wieder läuft. Nur die Prüfungen abschalten: Variable `PRUEFEN_PAUSED` = `true` (Notfall oben).

### Prüfen alle 15 Minuten (`pruefen.yml`)

Entscheid 16.12.2026: An Sessionstagen alle 15 Minuten kurz nachsehen, ob es neue Abstimmungen gibt, und nur dann voll abrufen. Der Lauf dauert rund eine Minute und braucht nur `PARL_API_KEY`, Rechte `contents: read` und `actions: write`, höchstens 5 Minuten. Ablauf:

1. Läuft oder wartet ein Zeitplan, nichts tun.
2. War der letzte abgeschlossene Zeitplan von «Prüfen» gestartet (Titel «Zeitplan (Prüfen)», `run-name`) und rot, oder grün ohne neuen Release, nichts starten: Der nächste feste Termin versucht es wieder. Das begrenzt Fehler-Mails und Leerläufe, wenn Vorabfrage und Abruf sich nicht einig sind.
3. Pro Rat `abstimmungen.json` aus dem neusten Release `daten-<rat>-leg<n>-*` laden (Kennungen der Abstimmungen pro Session, aus den Rohdaten; Liste der Releases über alle Seiten). Hat der Release die Datei nicht, gilt alles als neu; scheitert der Download, startet «Prüfen» nichts (grün, Hinweis).
4. `monitor check --previous-dir prev --timeout 20` fragt pro laufender Session nur die Kennungen ab und vergleicht, höchstens 150 Sekunden, 20 Sekunden pro Anfrage. Neue oder entfallene Kennungen: `new=true`.
5. Bei `new=true` (nur auf `main`) nochmals prüfen, ob inzwischen ein Zeitplan läuft oder wartet (dann nichts starten), sonst `gh workflow run zeitplan.yml -f publish=true -f trigger=pruefen`. Der Zeitplan ruft dann mit `monitor due --after-check` die laufenden Sessionen ab, ohne die Sperre gegen doppelte Termine (BM2); Prüfbericht und Release wie bei festen Terminen.
6. Website: Ob GitHub «Website» (`workflow_run`) nach einem Zeitplan startet, den «Prüfen» mit `GITHUB_TOKEN` ausgelöst hat, ist nicht belegt. Darum startet der Job «Website anstossen» im Zeitplan (nur `trigger: pruefen`, `publish`, `main`, `DEPLOY_PAUSED` nicht `true`) die Website selbst mit `upload=true`, sobald dieser Lauf einen neuen Release angelegt hat. Startet GitHub sie zusätzlich, erkennt der zweite Lauf den Stand am Fingerprint und erneuert nur `checkedAt`. Läuft nur der Start von Hand, bleibt `checkedAt` bis zum nächsten festen Termin auf dem alten Wert.

Jeder Schritt schreibt seinen Grund in die Zusammenfassung des Laufs. Jeder Fehler (GitHub, Schnittstelle der Parlamentsdienste, Einrichtung) endet grün mit Hinweis (`continue-on-error`), damit nicht alle 15 Minuten eine Mail kommt; rot werden nur die festen Termine. Auch der Auslöser auf dem Hosting meldet einen gescheiterten Start von «Prüfen» nur mit einer Zeile und ohne Fehler; ein gescheiterter fester Termin endet weiter mit Fehler (Mail von Plesk).

«Prüfen» läuft an allen Tagen einer Session, auch am Wochenende dazwischen: Der Auslöser kennt nur erster und letzter Sessionstag. An Tagen ohne Sitzung findet die Vorabfrage nichts Neues; der Lauf dauert dann rund eine Minute, startet keinen Abruf und kostet im öffentlichen Repo nichts.

**Änderung am Block `checks` in `config/schedule.yaml`** (Fenster, Takt, Nachlauf) wirkt erst mit den nächsten neuen Daten: Der Auslöser liest die Werte aus `abruf.json`, und die entsteht aus dem Export-Feld `updates` der Releases. `updates` zählt beim Vergleich mit dem letzten Release nicht als Änderung, ein Lauf ohne neue Abstimmungen legt also keinen Release an und die Website behält die alten Werte. Ein Neubau der Website (`force`) hilft nicht, er liest dieselben Releases; es braucht einen neuen Release mit neuen Abstimmungen.

### Zwischenstände aufräumen

Die Prüfungen legen an Sessionstagen viele Releases an. Der Job «Releases aufräumen» in `zeitplan.yml` läuft nach jedem Zeitplan-Lauf mit `publish` auf `main` und löscht Release und Tag nach `prune_releases` in `deploy/site.py`:

- Gezählt und gelöscht werden nur veröffentlichte Releases aus `main`, nach derselben Regel wie die Website (`from_main`, Schritt «Releases wählen» in `deploy.yml`). Releases anderer Branches und Entwürfe fasst der Job nie an; sie können «neuster» oder «letzter des Tages» nicht verdrängen.
- Pro Rat und Legislatur bleiben der neuste Release, alle der letzten `releases.keep_hours` Stunden (48, `config/schedule.yaml`; nicht im Export) und pro Zürcher Kalendertag der letzte.
- Immer bleiben die Releases, die `data/status.json` online (`SITE_URL`, Feld `releases`) nennt. Ist sie nicht lesbar, fehlt `SITE_URL` oder ist `DEPLOY_PAUSED` = `true` (etwa nach einem Rollback), löscht der Job nichts.
- Verwaiste Tags (`daten-<rat>-leg<n>-<Zeitstempel>` ohne Release, älter als `keep_hours`) löscht er ebenfalls, etwa wenn früher nur der Release gelöscht wurde.
- Nur Tags `daten-<rat>-leg<n>-<Zeitstempel>`; Session-Releases und andere Tags bleiben immer. Ist eine Liste (Releases, Tags) nicht ganz lesbar, löscht er nichts; Fehler färben den Lauf nicht rot, der nächste Lauf räumt nach.

## Nachkontrolle und Übernahme einer Korrektur

M10 (17.12.2026): `monitor recheck` ruft die abgeschlossenen Sessionen einer Legislatur neu ab und vergleicht sie mit dem veröffentlichten Stand; Regeln, Bericht und Dauer in [architektur.md](architektur.md), «Nachkontrolle abgeschlossener Sessionen».

**Workflow «Nachkontrolle»** (`nachkontrolle.yml`): am 1. des Monats um 02:30 Zürcher Winterzeit (eigener Zeitplan bei GitHub; fällt er aus, von Hand starten) und von Hand (Actions → Nachkontrolle → Run workflow, `rat` beide/nr/sr, optional `sessions`). Ein Job pro Rat («Nachkontrolle nr», «Nachkontrolle sr», höchstens 90 Minuten). Vergleichsstand ist der Release, den die Website zeigt (neuster `daten-<rat>-leg<n>-*` aus `main`, Auswahl wie «Website», neuste Legislatur). Ergebnis:

- Keine Unterschiede: grün; eine offene Störung «Nachkontrolle <Rat>» wird geschlossen.
- Unterschiede in einer Art aus `recheck.exit_on` (Exit 1): Job rot, Störung «Nachkontrolle <Rat>» (Klasse A) mit den Sessionen und Anzahlen pro Art. Bericht im Artefakt `nachkontrolle-<rat>` (30 Tage) und in der Zusammenfassung. Seit `config/schedule.yaml` 1.4.0 zählen geänderte Geschäftsangaben (`businesses`, etwa der Status nach Sessionsende) nicht mehr dazu; sie stehen weiter im Bericht.
- Abruf- oder Lesefehler (Exit 2) oder Release nicht ladbar (GitHub): Klasse B, erster Versuch grün mit Hinweis, Nachversuch für diesen Rat nach rund 30 Minuten.

**Lauf (pro Rat):** nur das Secret `PARL_API_KEY`, Rechte `contents: read`. Vergleichsstand ist `rohdaten.tar.gz` des neusten Release `daten-<rat>-leg<n>-…` (Auswahl wie im Schritt «Letzten Release als Vergleichsbasis laden» in `pipeline.yml`), entpackt in einen eigenen Ordner, z. B. `baseline/`:

```
uv run monitor recheck --council nr --legislature 52 --baseline baseline \
  --out recheck --report nachkontrolle-nr.json --summary "$GITHUB_STEP_SUMMARY"
```

Exit 0: keine Unterschiede. Exit 1: Unterschiede, Bericht als Artefakt (Name pro Rat eindeutig) und Zusammenfassung lesen. Exit 2: Abruf- oder Lesefehler (der Bericht nennt die Session). Der Lauf veröffentlicht nichts und darf den Cache der Rohdaten nicht speichern: kein `actions/cache` mit Schlüssel `raw-…` (sonst nähme der nächste Zeitplan die neuen Snapshots ohne Prüfung als Stand). Dauer pro Rat in der Legislatur 52: Nationalrat rund 40 Minuten, Ständerat rund 20 Minuten mit Download und Vergleich; Platz rund 4 GB im Nationalrat.

**Korrektur übernehmen (bewusster Schritt):**

1. Bericht prüfen: welche Sessionen und Arten (`votes`, `ballots`, `businesses`, `session`, `topics`), welche Felder. `validation` muss `ok` sein; sonst bricht der normale Abruf mit diesen Daten ab (Einzelstimmen passen nicht zum Resultat), und die Korrektur bleibt draussen, bis die Schnittstelle stimmt.
2. Die betroffenen Sessionen im normalen Lauf neu laden: `monitor build --council <rat> --legislature <n> --refresh <Session-IDs>`, auf GitHub über Actions → Pipeline → Run workflow mit `command: build`, Rat, `legislature`, `refresh: "<IDs>"` (mit Leerzeichen), `gate` an (Standard), `only_if_changed` an und `publish` an, wie der Zeitplan es für fällige Sessionen tut. Der Lauf ruft diese Sessionen selbst neu ab (die Rohdaten der Nachkontrolle werden nie übernommen oder kopiert), prüft mit `checks` gegen die Rohdaten und legt nur bei geändertem Export einen Release an; danach baut und prüft «Website» wie immer. Der neue Snapshot liegt danach im Cache, und spätere Zeitplan-Läufe nehmen ihn (neuster Snapshot nach Sessionsende).
3. Der Release aus diesem Lauf startet «Website» wie ein Zeitplan-Lauf (`workflow_run` von «Pipeline»). Danach die Nachkontrolle für diesen Rat von Hand starten (`rat`, `sessions`): Sie ist grün und schliesst die Störung. `gate` ist beim Start von Hand seit 17.12.2026 standardmässig an; aus heisst wie früher: Prüfbericht nur meldend, auch ein roter Stand würde veröffentlicht (vor dem Upload prüft «Website» trotzdem noch einmal).
4. Ändert die Korrektur den Export nicht (z. B. nur ein Feld, das der Export nicht führt), entsteht kein Release, und `rohdaten.tar.gz` des letzten Release bleibt alt: Die nächste Nachkontrolle meldet denselben Unterschied wieder. Dann das Feld in `recheck.ignore_fields` aufnehmen (`config/schedule.yaml`, Version erhöhen) oder die Art aus `recheck.exit_on` nehmen.

## Redaktion (Texte-Editor unter /redaktion/)

Zugang zum Editor für die Seitentexte, Ablauf in [inhalte.md](inhalte.md). Der Workflow «Website» baut ihn mit (`npm run build:editor`, `python -m deploy redaktion`) und lädt 16 Dateien nach `redaktion/` hoch: 12 aus `deploy/redaktion/` (Liste `REDAKTION_FILES` in `deploy/site.py`, davon 7 für Passkeys), `editor.html` mit einem JS und einem CSS und `ki-texte.json` für das Dashboard «KI-Texte»; Schriften und Daten kommen aus `/assets/` und `/data/` der Website. Eigene Server-Regeln in `deploy/redaktion/.htaccess` (eigene CSP ohne Inline-Skripte, keine Einbettung, `noindex`, `no-store`), `deploy csp` lässt den Ordner aus.

**Dashboard «KI-Texte»** (`/redaktion/de/ki-texte/`, Ablauf in [inhalte.md](inhalte.md)): Der Schritt «Redaktion» schreibt `redaktion/ki-texte.json` mit `python -m pipeline.texts dashboard` aus `content/businesses/` des gebauten Commits, dem geprüften Export und den Rohdaten der Releases (einige MB, eine Datei mehr pro Upload). Gesperrte Sätze können Namen enthalten. Darum liefert die Datei nur `index.php` nach der Anmeldung aus (`GET /redaktion/api/ki-texte`): `/redaktion/.htaccess` leitet jede Adresse ausser `index.php`, `assets/`, `zugang.css` und `passkey.js` durch `index.php`, ein Test in `tests/test_deploy.py` hält das fest. Der Rauchtest prüft nach jedem Upload, dass weder `/redaktion/ki-texte.json` noch `/redaktion/api/ki-texte` die Datei ohne Anmeldung liefern (Notfall oben). Die Datei liegt auch im Artefakt `website`; sie enthält nur, was im öffentlichen Repo und in den Releases schon steht. Scheitert die Erzeugung, geht die Website trotzdem online (Warnung im Lauf), und das Dashboard hat bis zum nächsten Upload keine Daten. Ein Rollback bringt das Dashboard des alten Stands zurück; Änderungen auf dieser Grundlage lehnt «Inhalte» ab, wenn die Datei auf `main` inzwischen anders ist (Basis-Hash).

**Seite «Status»** (`/redaktion/de/status/`, M18, Ablauf in [inhalte.md](inhalte.md)): `GET api/status` sammelt nach der Anmeldung auf dem Server `data/status.json`, `data/abruf.json`, `pruefung.json` und über die API Läufe, Jobs, offene Issues mit Label «Störung» und ihren Verlauf (gemergte Pull Requests), `checks/reference/cases.yaml`, `config/stoerungen.yaml` und die Artefakte `website` (öffentliches Repo, lesbar ohne weitere Rechte). Zwischenspeicher höchstens 60 Sekunden in `redaktion-daten/status-cache.json` mit Sperrdatei `status-cache.json.lock` (entstehen von selbst, Rechte 600, dürfen jederzeit gelöscht werden; ist der Ordner nicht schreibbar, antwortet die Seite ohne Zwischenspeicher), Zeitlimit 6 Sekunden pro Abfrage, 20 Sekunden insgesamt; ein Teil, der ausfällt, zeigt nur dort «nicht abrufbar». `POST api/aktion` startet «Jetzt veröffentlichen», «Upload wiederholen» (Website mit `upload` und `force`), «Rote Schritte neu starten» (`rerun-failed-jobs` des neusten roten Laufs eines Workflows auf main, nie aus Pull Requests oder mit Code aus einem Fork) und «Früheren Stand holen» (Website mit `rollback_run`, nur die zwei neusten grünen Website-Läufe mit sauberem Upload und gültigem Artefakt, ohne den Stand online). Welcher Build online ist, bestimmt `deployedAt` in `data/status.json`: Ein Rollback lädt die `status.json` des früheren Baus mit hoch, ein Lauf ohne neue Daten ändert nur `checkedAt`. Alle Eingaben stehen fest im Code; der Zugang prüft die Kandidaten vor dem Start noch einmal bei GitHub und startet nichts, solange in der Gruppe schon ein Lauf wartet. Hosting (M17): das neuste Artefakt `metanet-status` von main (Download als Zip über eine Weiterleitung der API; die zweite Anfrage an den Speicher geht ohne Token, höchstens 256 KB, entpackt mit `ZipArchive`). Ohne Artefakt bleibt der Platzhalter; fehlt PHP `ZipArchive` auf dem Hosting, steht der Teil als «nicht abrufbar» da. Der Link «Statusseite von Metanet öffnen» erscheint, wenn `redaktion-daten/metanet-statusseite.txt` die Adresse (`https://…`) enthält (optional, die Adresse steht nicht im Repo).

1. **Ordner für Zugangsdaten:** in Plesk im Dateimanager neben `httpdocs` (nicht darin) den Ordner `redaktion-daten` anlegen. Darin entstehen Passwort-Hash, Schlüssel der App, Notfallcodes (Hashes), Token, Sitzungen und Entwürfe, alle mit Rechten 600 bzw. 700. Im Website-Ordner würde der Upload sie löschen. Ob PHP dort lesen und schreiben darf (open_basedir), prüft der Zugang selbst und meldet es.
2. **Einrichtungscode:** im Ordner die Datei `einrichtung.txt` mit einem zufälligen Code (mindestens 12 Zeichen, z. B. aus dem Passwort-Manager; falsche Eingaben werden hier nicht gesperrt, Supervision CK4) anlegen. Er schützt die Einrichtung davor, dass jemand anders sie zuerst aufruft. Der Zugang löscht die Datei danach.
3. **Token:** eigenes Fine-grained Token (nicht das des Auslösers, damit sich jedes allein widerrufen lässt, Hinweis Deploy R2), nur dieses Repo, nur «Actions: Read and write», Ablauf «No expiration». Kein Schreibrecht auf Inhalte nötig. Damit startet die Redaktion «Inhalte», «KI-Texte» und den Zeitplan («Jetzt veröffentlichen») und liest deren Läufe; mehr brauchen auch das Dashboard «KI-Texte» und die Seite «Status» nicht (dort zusätzlich «Website» und das Neustarten roter Schritte).
4. **Einrichten:** `https://politmap.ch/redaktion/` öffnen, Einrichtungscode, Passwort und Token eingeben, den angezeigten Schlüssel in der Authenticator-App eintragen und mit dem ersten Code bestätigen. Die Notfallcodes erscheinen nur dann: ausdrucken oder im Passwort-Manager ablegen.
5. **Prüfen nach der Einrichtung** (Supervision CK1): Die Sperre pro Adresse braucht die echte Adresse der Besucher. Steht in Plesk nginx davor und kommt bei PHP nur dessen Adresse an, sperren Fehlversuche von irgendwem alle. Probe: von einem zweiten Gerät (z. B. Handy ohne WLAN) fünfmal falsch anmelden, dann vom Rechner normal anmelden; klappt das nicht, die Projektleitung informieren.
6. **Konto:** unter `/redaktion/konto` die letzten Veröffentlichungen, neue Notfallcodes, Token ersetzen, Passkeys (hinzufügen, umbenennen, löschen), Abmelden.
7. **Gesperrt:** Nach fünf Fehlversuchen ist die Anmeldung von dieser Adresse 15 Minuten gesperrt, nach zwanzig Fehlversuchen insgesamt für alle (Hinweis Deploy R1). Sofort entsperren: in `redaktion-daten/zustand.json` `locked_until` auf `0` setzen und den Eintrag `locks` leeren (`{}`).
8. **Zurücksetzen** (Telefon und Notfallcodes weg, Passwort vergessen): in Plesk `redaktion-daten/zustand.json` löschen und eine neue `einrichtung.txt` anlegen, dann neu einrichten. Damit sind auch alle Passkeys weg. Bei Verdacht auf Missbrauch zuerst den Token auf GitHub widerrufen.
9. **Restrisiko:** wie beim Auslöser kann der Token auch «Website» von Hand starten, auch mit `rollback_run` (älterer guter Stand) oder `ziel_leeren`. Er kann auch «KI-Texte» starten (Kosten, begrenzt durch den Kostendeckel pro Session und die Ausgabengrenze bei Infomaniak; ein Laufknopf im Dashboard nimmt höchstens 20 Geschäfte, bei rund 2 Rappen pro Geschäft also höchstens etwa 40 Rappen pro Klick) und den Zeitplan mit `publish` (Prüfsperre wie bei geplanten Läufen) und rote Schritte eines Laufs neu starten (derselbe Code wie beim ersten Versuch). Code und Secrets ändert er nicht; Texte gehen nur nach den Prüfungen von «Inhalte» bzw. «KI-Texte» nach main.

**Passkeys** (Entscheid 16.12.2026, zusätzlich: Passwort, App-Code und Notfallcodes gelten weiter; Ablauf für die Redaktion in [inhalte.md](inhalte.md)):

- **Ablage:** in `redaktion-daten/zustand.json` unter `passkeys` (pro Passkey Kennung, öffentlicher Schlüssel, Zähler, Name, erstellt, zuletzt benutzt; nichts Geheimes), dazu `rp_id` (die Adresse, unter der der erste Passkey eingerichtet wurde; Passkeys gelten nur dort) und `passkey_user` (zufällige Kennung des Kontos auf den Geräten). Fehlversuche zählen in dieselbe Sperre wie bei Passwort und App-Code (Punkt 7).
- **Gerät verloren:** Passkey unter Konto löschen. Ohne Anmeldung: in `zustand.json` seinen Eintrag (am Namen erkennbar) aus der Liste `passkeys` entfernen. Bei Verdacht wie oben Token widerrufen.
- **Wechsel der Domain:** Die Passkeys gelten unter der neuen Adresse nicht. Mit Passwort und App-Code anmelden und unter Konto alle löschen (mit dem letzten fällt `rp_id` weg), oder in `zustand.json` `passkeys` auf `[]` setzen und `rp_id` löschen. Danach unter der neuen Adresse neu hinzufügen. Nur `rp_id` löschen genügt nicht: die alten Passkeys blieben in der Liste, ohne zu gelten.
- **Bibliothek:** report-uri/passkeys-php als feste, unveränderte Kopie in `deploy/redaktion/passkeys/` (Version und Herkunft im README dort). Hochgeladen werden die sechs PHP-Dateien und `LICENSE` (MIT), nicht `README.md` und `NOTICE.md`. Ihre PHP-Dateien laufen nur per `require` aus `index.php`; `/redaktion/.htaccess` leitet jede Adresse unter `passkeys/` durch `index.php` (Test in `tests/test_deploy.py`). Der Rauchtest prüft nach jedem Upload, dass `passkey.js` wie gebaut kommt und `/redaktion/passkeys/WebAuthn.php` keinen PHP-Quelltext liefert. Rot heisst: Die Server-Regeln greifen nicht (Einrichtung, Schritt 2), wie beim Dashboard oben. Update nur bewusst als eigener PR: Dateien aus dem neuen Tag kopieren, Prüfsummen in `tests/redaktion_test.php` und das README nachführen, neue Dateien in `REDAKTION_FILES` eintragen (ein Test vergleicht die Liste mit dem Ordner). Dependabot sieht die Kopie nicht: Neue Versionen und Sicherheitsmeldungen der Bibliothek bei der jährlichen Wartung von Hand ansehen.

## KI-Texte (Workflow «KI-Texte», `texte.yml`)

Texte pro Geschäft über die Schnittstelle von Infomaniak, dauerhaft und auch für neue Geschäfte (Entscheid 11.12.2026). Methode und Prüfungen: [texte.md](texte.md). Nach jedem Zeitplan-Lauf mit neuen Daten startet der Lauf von selbst (unten); von Hand für ältere Sessionen oder Nachholen.

Der Workflow «Prüfer messen» (`pruefer-messen.yml`) nutzt dieselben Secrets, nur von Hand: Er misst die KI-Prüfung an Texten mit eingebauten Fehlern und schreibt nichts ins Repo ([texte-lokal.md](texte-lokal.md), Prüfer messen).

**Einrichtung (einmalig, nur Projektleitung):**

1. **Infomaniak:** Im Manager das Produkt AI Tools öffnen und die Produkt-ID notieren. Unter API-Token einen Token nur für AI Tools erstellen.
2. **Ausgabengrenze bei Infomaniak:** Falls das Produkt eine Ausgabengrenze oder ein begrenztes Guthaben anbietet, einstellen (Vorschlag: wenig über dem geplanten Monatsbetrag). Der Kostendeckel im Code ist nur eine Schätzung aus den Tokens und schützt nicht vor einem gestohlenen Token.
3. **Secrets** (Settings → Secrets and variables → Actions → Secrets): `INFOMANIAK_API_KEY` (Token) und `INFOMANIAK_PRODUCT_ID` (Produkt-ID). Nur der Schritt, der das Modell aufruft, sieht sie. Fehlen sie, bricht der Lauf in der Vorabprobe (unten) ab, bevor etwas geladen oder bezahlt wird.
4. **Nur für `publish: pr` – Pull Requests durch Actions erlauben:** Settings → Actions → General → Workflow permissions → «Allow GitHub Actions to create and approve pull requests» einschalten. Fehlt die Einstellung, meldet die Vorabprobe sie mit diesem Namen. Erkennt die Probe sie nicht, pusht der Lauf den Branch, endet rot, nennt die Einstellung und zeigt in der Zusammenfassung den Link, um den Pull Request von Hand zu öffnen.

**Vorabprobe** (M4, Job «vorabprobe», einige Sekunden vor allem anderen): Sind die beiden Secrets gesetzt (nur ob, nie der Wert)? Bei `run` mit `publish: pr` zusätzlich: Darf Actions Pull Requests anlegen? Die Einstellung selbst kann der Lauf nicht lesen (die API dafür verlangt das Recht Administration, das `GITHUB_TOKEN` nie hat). Darum fragt er einen Pull Request auf einen Branch an, den es nicht gibt: Antwortet GitHub mit «GitHub Actions is not permitted to create or approve pull requests», fehlt die Einstellung; jede andere Antwort (erwartet: ungültiger Branch) gilt als bestanden. Angelegt wird dabei nichts. Was fehlt, steht als Liste in der Zusammenfassung. «Inhalte» prüft ebenso zuerst die Nummer des Entwurfs und die Variable `SITE_URL`.

**Pull Requests `texte/…` und CI:** Pull Requests, die «KI-Texte» mit `GITHUB_TOKEN` öffnet, starten keine Workflows; GitHub legte dafür trotzdem Läufe ohne Jobs an, die beim Schliessen rot wurden (bis 17.12.2026). CI, CI Web und Sicherheit lassen Pull Requests nur mit `content/businesses/` darum aus (M5); die Prüfungen laufen in «KI-Texte» vor dem Push, nach dem Merge prüft CI den Push auf `main`.
5. **Variablen für den Zeitplan (optional):** `TEXTE_PUBLISH` = `direct` (leer gilt als `direct`), `pr` oder `aus` (kein automatischer Start). `TEXTE_MAX_NEW` = höchstens so viele Geschäfte ohne Text pro Lauf, über alle Sessionen des Laufs (leer = 10).

**Start:** Actions → KI-Texte → Run workflow (nur auf `main`).

| Eingabe | Bedeutung |
| --- | --- |
| `mode` | `run`: Texte schreiben, prüfen, übernehmen. `compare`: Blindvergleich, kein Commit |
| `publish` | nur `run`: `direct` (Standard) committet nach `main`; `pr` öffnet einen Pull Request |
| `session` | Session-ID, z. B. `5216`, oder mehrere mit Leerzeichen oder Komma, z. B. `5214,5215,5216`: Sie laufen nacheinander im selben Lauf, die neuste zuerst. Bei `run` Pflicht; bei `compare` höchstens eine, leer = alle Sessionen des neusten Release |
| `ids`, `limit` | optional, nur mit einer Session: nur diese Geschäfte (Nummern oder IDs mit Komma) bzw. höchstens so viele |
| `max_new` | optional, nur `run` ohne `ids`: höchstens so viele Geschäfte ohne Text im ganzen Lauf, neuste zuerst; Sessionen danach beginnen nicht |
| `set` | optional, nur `run` mit `publish: pr`, statt `session`, ohne `ids` und `max_new`: Prüfsatz aus `config/texts.yaml` (`evaluation_sets`, z. B. `pruefsatz`, 30 Geschäfte aus drei Sessionen) in einem Aufruf von `pipeline.texts run --set --force` (schreibt jedes Mal neu, geprüfte Texte bleiben). Sessionen und Legislatur liest der Schritt «Prüfsatz lesen» aus der Konfiguration (eine Legislatur pro Prüfsatz); Branch `texte/<Sessionen>-<Zeitstempel>`, Titel «Inhalte: KI-Texte Prüfsatz <Name> (Sessionen …)». `limit` geht auch. Für Messläufe ([texte-lokal.md](texte-lokal.md), Prüfsatz) |
| `models`, `n` | nur `compare`: Paare Schreiber:Prüfer mit Komma, z. B. `gemma-4-31b:mistral-small-4,qwen-27b-api:apertus-70b`; Anzahl Geschäfte (Standard 20) |

Reihenfolge: zuerst der Probelauf (`compare`, 20 Geschäfte), dann die vergangenen Sessionen der 52. Legislatur mit `run` (eine oder mehrere pro Lauf, siehe Grenzen unten), danach übernimmt der Zeitplan jede neue Session.

**Automatisch nach dem Zeitplan:** Hat ein Zeitplan-Lauf einen neuen Release angelegt, startet sein Job «KI-Texte anstossen» den Workflow «KI-Texte» einmal für alle abgerufenen Sessionen (`run`, `publish` aus `TEXTE_PUBLISH`, `max_new` aus `TEXTE_MAX_NEW`). Als eigener Lauf, nicht als Teil des Zeitplans: Der Zeitplan ist in Sekunden fertig, und ein Fehler bei den Texten färbt weder Zeitplan noch Prüfbericht. Der Upload hängt nicht von den Texten ab; beide laufen gleichzeitig. Ohne Secrets, ohne neue Daten, mit `TEXTE_PUBLISH=aus` oder (bei `pr`) mit offenem Pull Request `texte/…` startet nichts; der Grund steht in der Zusammenfassung des Zeitplan-Laufs, der Lauf bleibt grün.

**Wann die Texte online sind:** Die Website zeigt Texte aus dem Export, und den rechnet der nächste Zeitplan-Lauf mit Daten (`build` liest `content/businesses/`; neue oder geänderte Texte gelten als Änderung und ergeben einen neuen Release mit Upload). Während einer Session und am Tag danach ist das der nächste Termin (07:00, 13:30 oder 20:30), also nach 6½ bis 10½ Stunden. Ausserhalb der Sessionen (nach dem Wochenlauf und nach dem letzten Lauf am Tag nach Sessionsende) erst mit dem nächsten Wochenlauf am Montag. Schneller: «Jetzt veröffentlichen» im Dashboard «KI-Texte» oder von Hand gleich (unten). Das Dashboard selbst zeigt neue Texte schon nach dem Upload, den «KI-Texte» und «Inhalte» nach ihrem Commit starten.

**Jetzt veröffentlichen** (Dashboard «KI-Texte» oder Actions → Zeitplan → Run workflow): `zeitplan.yml` auf `main` mit `publish` an, `slot` leer und `texte` aus. Ohne `slot` ist immer etwas fällig (`monitor due`): während einer Session und am Tag danach die laufende Session, sonst die zuletzt beendete. Pro Rat rechnet `build` deren ganze Legislatur neu, alle Sessionen mit den Texten von `main` (frühere aus dem Cache der Rohdaten, die fällige frisch abgerufen). Ist etwas anders als im letzten Release, auch nur ein Text einer früheren Session, entsteht mit grünem Prüfbericht ein neuer Release, und «Website» prüft ihn noch einmal und lädt ihn hoch; sonst erneuert der Lauf nur `checkedAt`. `texte` aus startet danach keine KI-Texte, der Lauf kostet also nichts bei Infomaniak; der Auslöser auf dem Hosting lässt die Eingabe weg (Standard an). Dauer etwa 10 bis 20 Minuten bis zum Release, dann der Upload. `DEPLOY_PAUSED` gilt wie bei geplanten Läufen.

- **Warteschlange:** Gruppen `zeitplan` (Datenlauf), `texte` (KI-Texte), `inhalte` (Inhalte), `website` (Upload). Pro Gruppe läuft einer, höchstens einer wartet, ein weiterer Start verdrängt den wartenden. Die Redaktion startet darum nicht, solange in der Gruppe schon ein Lauf wartet.
- **Kurz nach einem Termin:** Startet der Lauf nach 07:00, 13:30 oder 20:30, bevor der Auslöser den geplanten Lauf gestartet hat (bis rund 15 Minuten), zählt er für diesen Termin, und der geplante Lauf überspringt ihn (wie bei doppelten Starts). Die Daten sind dieselben, aber KI-Texte für neue Geschäfte dieses Termins starten erst mit dem nächsten Lauf mit neuen Daten (oder per «Text schreiben lassen»).
- **Nur die Legislatur der fälligen Session:** Ab der ersten Session der 53. Legislatur bringt der Lauf Textänderungen der 52. nicht mehr auf die Website; dafür braucht es dann einen eigenen Weg.

**Ablauf `run`:** Der Job «erzeugen» lädt die Rohdaten der ganzen Legislatur aus den Releases (nur Lesezugriff, kein Schlüssel der Parlamentsdienste), schreibt und prüft die Texte, führt die Regelprüfungen, `tests/test_texts_content.py` und `checks texts` aus (M1, oben «Fehlerklassen und Störungen»: ein neuer Befund hält das Geschäft zurück) und lässt nur Änderungen an `content/businesses/<id>.yaml` zu. Erst dann übernimmt ein Job mit Schreibrecht die Dateien, mit der Zusammenfassung (Anzahl, Status je Geschäft, Kosten in CHF, Modelle) im Lauf:

- **`direct` (Standard):** Ohne menschliche Prüfung nach `main` geht nur, was `python -m pipeline.texts run --publishable` unter `publishable` listet (Regel K18, [texte.md](texte.md), «Direkte Veröffentlichung»). Geschäfte unter `withheld` bleiben wie auf `main`; Nummer und Gründe (Codes aus texte.md) stehen in der Zusammenfassung des Laufs und im Commit. Dazu zwei eigene Codes des Workflows: `not_in_list` (Datei geändert, aber in keiner Liste) und `changed_after_list` (Datei nach der Liste noch geändert, etwa durch die Regelprüfung). Ausnahme: Hat die Datei `checks.status` fail, geht sie trotzdem nach `main`; auf der Website erscheinen höchstens ihre Textarten ohne Befund fail ([texte.md](texte.md), «Freigabe pro Textart»). Gesperrte Textarten schreibt der Lauf einmal neu, meist gleich im selben Lauf, bei älteren Texten im nächsten Lauf über ihre Session ([texte.md](texte.md), «Neuschreiben»); das ganze Geschäft schreibt kein Lauf neu. Ein übriges zurückgehaltenes Geschäft ohne Datei auf `main` (etwa ohne zweite KI-Prüfung nach einem Abbruch) schreibt der nächste Lauf neu und bezahlt es noch einmal; bleibt es immer hängen, von Hand mit `publish: pr` und `ids` laufen lassen und im Pull Request entscheiden. Job «uebernehmen» committet nach `main`, Titel «Inhalte: KI-Texte Session <id>» (mehrere: «Sessionen <id>, <id>»), im Commit die Liste der übernommenen Geschäfte (neu oder geändert, Prüfung) und der zurückgehaltenen. Ist `main` seit dem Start weiter, folgt ein zweiter Versuch auf dem neusten Stand; ändert jemand dieselben Dateien, ist das Klasse B: der erste Versuch endet grün mit Hinweis, «Nachversuch» startet den Lauf nach rund 30 Minuten noch einmal, erst der zweite Fehlversuch ist rot. Commits aus Actions lösen keine CI aus; die Prüfungen liefen schon im Lauf. Danach startet der Job «Website» (ausser `DEPLOY_PAUSED` ist `true`), damit das Dashboard «KI-Texte» den neuen Stand zeigt; auf der Website erscheinen die Texte erst mit dem nächsten Datenlauf oder «Jetzt veröffentlichen».
- **`pr`:** Job «pull-request» pusht den Branch `texte/<Session>-<Zeitstempel>` und öffnet den Pull Request «Inhalte: KI-Texte Session <id>». **Merge nur mit Freigabe.** Wer die CI will: Pull Request schliessen und wieder öffnen. Solange ein Pull Request von einem Branch `texte/…` offen ist, startet `run` mit `pr` nicht: Ein neuer Lauf beginnt auf `main` und würde sonst dieselben Geschäfte noch einmal schreiben und bezahlen.
- **Kostendeckel:** `budget.max_chf_per_run` in `config/texts.yaml` (geschätzt aus Tokens × Preis). Er gilt pro Aufruf von `pipeline.texts run`, also pro Session; ist er erreicht, beginnt keine weitere Session, und der Lauf endet grün mit dem Hinweis in der Zusammenfassung. Ein Lauf mit mehreren Sessionen kann so bis zu Deckel × Anzahl Sessionen kosten (im Zeitplan begrenzt `TEXTE_MAX_NEW`). Der nächste Lauf mit derselben Auswahl schreibt nur Geschäfte neu, die keinen fehlerfreien Text des schreibenden Modells zur aktuellen Quelle und Prompt-Version (die Prompt-Version zählt nur mit `regenerate.on_prompt_change: true`, seit 0.18.0 `false`) haben; geschriebene, noch nicht aktuell KI-geprüfte Texte prüft er nur nach, und gesperrte Textarten schreibt er einmal neu ([texte.md](texte.md), «Nächster Lauf nach Kosten- oder Zeitdeckel oder Abbruch», «Neuschreiben»).
- **Zeitdeckel:** `budget.max_minutes_per_run` in `config/texts.yaml` (300 Minuten). Der Schritt «Texte schreiben und prüfen» setzt vor der ersten Session die Frist jetzt + diesen Wert, für alle Sessionen zusammen, und gibt sie jedem Aufruf als `--deadline` mit. Reicht die Zeit für ein weiteres Geschäft nicht mehr (Mittel der bisherigen Dauer), beginnt keines mehr, auch keine weitere Session; die Zusammenfassung sagt «Zeitdeckel erreicht», und der Lauf endet grün. Zeitrechnung bis zum Zeitlimit des Jobs (360 Minuten): Vorbereitung bis zur Frist (Checkout, uv, Rohdaten) unter 1 Minute, danach Prüfungen, Patch und Upload unter 1 Minute (Läufe vom 15.12.2026). Es bleiben fast 60 Minuten für das Überziehen des letzten Geschäfts, also für ein Geschäft, das länger dauert als das Mittel; das deckt auch einen Aufruf, der viermal ins Zeitlimit beim Server läuft (je 10 Minuten, mit den Pausen rund 41 Minuten). Das gilt auch beim Wechsel der Session: Jeder Aufruf beginnt ohne Mittel, sein erstes Geschäft kann also bis kurz vor die Frist beginnen. Einen Wert über 300 nur mit neuer Rechnung.
- **Technischer Fehler** (z. B. Zugang abgelehnt, Guthaben leer, Server nicht erreichbar): Weitere Sessionen beginnen nicht. Beim Anbieter (`EndpointError`, `ModelError`) ist das Klasse B: der erste Versuch endet grün mit Hinweis, und «Nachversuch» startet den Lauf mit denselben Eingaben nach rund 30 Minuten noch einmal; erst der zweite Fehlversuch ist rot (oben, «Fehlerklassen und Störungen»). Andere technische Fehler sind sofort rot. Fertige Geschäfte werden trotzdem übernommen, sofern die Prüfungen grün sind (bei `direct` nur die der Freigabeliste); Commit bzw. Pull Request sagen das. Zusammenfassung, Commit und Pull Request enthalten nur eigene Meldungen, keine Log-Auszüge.
- **Dauer und Runner:** höchstens 6 Stunden pro Lauf, alle Sessionen zusammen. Darum begrenzt der Zeitplan jeden Lauf auf `TEXTE_MAX_NEW` Geschäfte ohne Text (neuste zuerst), und der Zeitdeckel (oben) beendet ihn rechtzeitig; der nächste Lauf macht weiter. Rückstand einer ganzen Session besser von Hand am Abend nach dem Lauf von 20:30 starten.
- **Grenze der Warteschlange:** Es läuft immer nur ein Lauf «KI-Texte», und höchstens einer wartet (Ausnahme seit `config/texts.yaml` 0.19.4: Läufe mit `force: translate` haben je eine eigene Gruppe, docs/inhalte.md). Ein weiterer Start verdrängt den wartenden (GitHub bricht ihn ab, ohne Kosten). Darum mehrere Sessionen in einem Start angeben statt mehrere Starts nacheinander; der Zeitplan startet ebenfalls einen Lauf mit allen abgerufenen Sessionen. Jeder Job liest beim Start den neusten Stand von `main`, nicht den Commit beim Auslösen: Ein wartender Lauf sieht so die Texte des Laufs vor ihm und schreibt sie nicht noch einmal. Die Definition des Workflows stammt weiter vom Commit beim Auslösen; hat sich `texte.yml` seither geändert, bricht der Lauf vor den Kosten ab und muss neu gestartet werden.

**Ablauf `compare`:** gleiche Rohdaten, dann der Blindvergleich. Das Artefakt `blindvergleich` (7 Tage) enthält `blind.html` (Bewertungsseite) und `schluessel.json` (erst nach der Bewertung öffnen). Auswertung lokal mit `compare-result`, Anleitung in [texte-lokal.md](texte-lokal.md).

**Notfall:** Token verdächtig: bei Infomaniak widerrufen, neuen Token als Secret ablegen. Automatische Läufe stoppen: Variable `TEXTE_PUBLISH` = `aus`. Falscher Text online: im Dashboard «KI-Texte» der Redaktion die Textart ablehnen und übernehmen, dann «Jetzt veröffentlichen»; ohne Redaktion die Datei unter `content/businesses/` auf `review.status: rejected` setzen (Commit nach `main`), der nächste Datenlauf nimmt ihn heraus. Laufende Kosten stoppen: Lauf unter Actions abbrechen. Die Website ist nicht betroffen; die bis dahin geschriebenen Texte gehen verloren (bezahlt, aber nicht gepusht). Restrisiko wie beim FTP-Passwort: Auf GitHub Free kann jeder Workflow mit Schreibzugriff die Secrets lesen.
