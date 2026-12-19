# Anleitung: KI-Texte erzeugen (Infomaniak und lokal)

Diese Anleitung führt durch einen Lauf: Rohdaten holen, Modelle vergleichen, Texte erzeugen, prüfen und als Pull Request einreichen. Standard ist die Schnittstelle von Infomaniak (offene Modelle, Rechenzentren in der Schweiz, kostenpflichtig, Entscheid 11.12.2026). Sie läuft automatisch auf dem eigenen Runner, ein Pull Request pro Lauf. Dieselben Befehle gehen auf dem eigenen Mac, über Infomaniak oder kostenlos mit LM Studio. Methode, Kosten und Stilregeln: [texte.md](texte.md). Die Texte aus dem Chat (MVP) sind historisch ([texte-chat.md](texte-chat.md)).

## 1. Einmal einrichten

1. **Werkzeuge installieren** (falls noch nicht vorhanden), im Terminal:

   ```sh
   brew install uv gh git        # auf Linux: uv und gh nach Anleitung der Projekte
   gh auth login                 # Zugriff auf das Repo (Rohdaten aus den Releases)
   ```

2. **Repo holen** und Python-Pakete installieren:

   ```sh
   gh repo clone lasandola/politmap
   cd politmap
   uv sync
   ```

   Ist das Repo schon da: `git checkout main && git pull && uv sync`.

3. **Infomaniak:** Konto und KI-Produkt bei Infomaniak anlegen, einen API-Token mit Zugriff auf die KI-Schnittstelle erstellen. Zwei Werte braucht es:

   | Variable | Inhalt |
   | --- | --- |
   | `INFOMANIAK_API_KEY` | API-Token (Bearer) |
   | `INFOMANIAK_PRODUCT_ID` | Nummer des Produkts, Teil der Adresse `https://api.infomaniak.com/2/ai/<Produkt>/openai/v1` |

   Lokal in `.env` im Repo eintragen (`.env` kommt nie ins Git):

   ```sh
   INFOMANIAK_API_KEY=...
   INFOMANIAK_PRODUCT_ID=...
   ```

   Auf dem Runner sind es die Secrets `INFOMANIAK_API_KEY` und `INFOMANIAK_PRODUCT_ID`. Alle Befehle mit Infomaniak starten mit `uv run --env-file .env …` (lokal) oder mit den Secrets in der Umgebung (Runner). Verbindungstest:

   ```sh
   uv run --env-file .env monitor texts models --endpoint infomaniak
   ```

4. **Rechner ohne AVX2:** `monitor` lädt beim Start Polars und DuckDB, die AVX2 brauchen. Auf einem solchen Rechner dieselben Befehle mit `uv run python -m pipeline.texts …` statt `uv run monitor texts …` aufrufen; dieser Einstieg lädt beides nicht.

5. **Optional, LM Studio auf dem Mac** (kostenlos, Apple Silicon mit 32 GB Arbeitsspeicher, rund 25 GB frei): LM Studio einmal öffnen, danach funktioniert im Terminal `lms`. Modelle in LM Studio unter «Discover» suchen und herunterladen:

   | Modell | Suchbegriff in LM Studio | Grösse |
   | --- | --- | --- |
   | Apertus v1.5 8B (ETH, EPFL, CSCS) | `tokimoa/apertus-v1.5-8b-mlx-4bit` | rund 4.5 GB |
   | Qwen3.8 27B (Alibaba) | `lmstudio-community/Qwen3.8-27B-MLX-4bit` | rund 15 GB |

   Beide stehen unter der Lizenz Apache 2.0. Die Apertus-Datei ist eine Umwandlung des offiziellen Modells `swiss-ai/Apertus-v1.5-8B` für Apple Silicon (MLX, 4 Bit) durch eine Drittperson. Damit nachvollziehbar bleibt, welche Gewichte einen Text geschrieben haben, hält jede erzeugte Datei einen Fingerabdruck der lokalen Modelldateien fest (`weights`). Wer die Umwandlung lieber selbst macht: auf Hugging Face die Bedingungen von `swiss-ai/Apertus-v1.5-8B` annehmen, mit `uvx hf auth login` anmelden, dann `uvx --from mlx-lm mlx_lm.convert --hf-path swiss-ai/Apertus-v1.5-8B -q --q-bits 4 --mlx-path ~/.lmstudio/models/eigene/apertus-v1.5-8b-mlx-4bit` und in `config/texts.yaml` unter `download` den Pfad `eigene/apertus-v1.5-8b-mlx-4bit` eintragen. Server starten mit `lms server start --port 1234`, Test mit `uv run monitor texts models`. Lokale Modelle immer mit `--model` (bzw. `--writer`, `--checker`) wählen, der Standard ist Infomaniak.

## 2. Rohdaten holen

```sh
uv run monitor texts download --legislature 52   # alle Sessionen der 52. Legislatur, beide Räte
uv run monitor texts download --session 5216     # nur eine Session
uv run monitor texts download                    # neuster Release je Rat
uv run monitor texts topics --session 5216       # Kontrolle: Geschäfte und ihre Themenfelder
```

`download` lädt die Rohdaten von Nationalrat und Ständerat aus den Releases des Repos nach `data/raw/` (`daten-<rat>-leg52-…` mit einem Snapshot pro Session, älter `daten-<rat>-<session>-…`). Mit `--session` gilt der neuere der beiden passenden Releases, aus einem Legislatur-Release wird nur diese Session entpackt. Ein Rat: `--council nr`. Es braucht keinen Schlüssel der Parlamentsdienste, nur Lesezugriff auf das Repo (`gh auth login` oder `GITHUB_TOKEN`). Die Rohdaten bleiben lokal und kommen nicht ins Git. Für einen Lauf pro Session immer zuerst die ganze Legislatur laden: Die Quelle eines Geschäfts kommt aus dem neusten Abruf, wie im Export.

Ohne `gh`-Anmeldung, nur mit einem Token: `gh api -H "Accept: application/octet-stream" repos/<owner>/<repo>/releases/assets/<id> > rohdaten.tar.gz` lädt ein Archiv (`gh release download` braucht GraphQL und geht nicht überall).

## 3. Probelauf: Modellpaare blind vergleichen

```sh
uv run --env-file .env monitor texts compare \
  --models gemma-4-31b:mistral-small-4,qwen-27b-api:apertus-70b
```

- `--models` nennt pro Variante das schreibende Modell und nach dem Doppelpunkt den Prüfer. Ohne Doppelpunkt prüft `--checker` oder `defaults.checker`. Der Prüfer muss aus einer anderen Modellfamilie stammen, sonst bricht der Befehl ab. `--no-check` vergleicht ohne KI-Prüfung.
- Der Befehl wählt 20 Geschäfte zufällig aus (Bundesratsgeschäfte und Vorstösse im Verhältnis der Daten), mit `--session 5216` nur aus einer Session.
- API-Modelle laufen ohne LM Studio. Lokale Modelle (Endpunkt `lmstudio`) lädt der Befehl selbst nacheinander, es liegt immer nur eines im Speicher; dann mit `caffeinate -i` davor, damit der Mac nicht einschläft.
- Der Kostendeckel gilt auch hier (`budget.max_chf_per_run`, mit Reserve für das nächste Geschäft).

Danach:

1. Die Bewertungsseite öffnen, der Pfad steht am Ende der Ausgabe:

   ```sh
   open data/texts/compare/<Lauf>/blind.html
   ```

2. Pro Geschäft jede Variante von 1 bis 5 bewerten und die beste wählen. Die Modelle sind nicht genannt, die Reihenfolge ist zufällig. Der Browser speichert die Bewertungen laufend.
3. Oben auf «Bewertungen herunterladen» klicken. Erst dann den Schlüssel auflösen:

   ```sh
   uv run monitor texts compare-result --run data/texts/compare/<Lauf> \
     --ratings ~/Downloads/bewertungen-<Lauf>.json
   ```

   Die Tabelle zeigt pro Paar die Mittelwerte, wie oft es am besten war, wie viele Texte die Regelprüfungen nicht bestanden, wie viele Befunde der KI-Prüfung hatten, Rechenzeit und Kosten. Sie steht auch in `ergebnis.md` im Ordner des Laufs.
4. Das bessere Paar in `config/texts.yaml` unter `defaults.writer` und `defaults.checker` eintragen (Version erhöhen).

## 4. Lauf pro Session (Runner)

Ein Lauf ergibt einen Pull Request. So läuft er auf dem Runner, mit den Secrets in der Umgebung:

```sh
uv run python -m pipeline.texts download --legislature 52
uv run python -m pipeline.texts run --session 5216 --summary data/texts/lauf.md \
  --publishable data/texts/direkt.json
```

- `run` wählt alle Geschäfte mit Abstimmungen in der Session (Nationalrat und Ständerat zusammen), schreibt pro Geschäft mit `defaults.writer` (Belegliste, deutsche Texte, Übersetzung nach fr und it) und prüft sofort mit `defaults.checker` (enge Frage pro Satz, `docs/texte.md` Punkt 5); Befunde korrigiert der Schreiber einmal, dann folgt das nächste Geschäft. Danach die Regelprüfungen und die Zusammenfassung für den Pull Request nach `--summary`.
- `--publishable` schreibt die Liste der Geschäfte, die direkt online dürfen (JSON, Regel und Format in [texte.md](texte.md), Direkte Veröffentlichung).
- Andere Auswahl: `--ids 26.046,26.4050`, `--set pruefsatz` (unten) oder `--limit 20`. Andere Modelle: `--writer`, `--checker`.
- `--deadline <Unix-Sekunden>`: Zeitdeckel, nach der Frist beginnt kein neues Geschäft ([texte.md](texte.md), Zeitdeckel). Der Workflow setzt ihn, lokal ohne Angabe kein Zeitdeckel.
- Erzwungen, nur mit `--ids` und je nur eine der drei ([texte.md](texte.md), Erzwungene Läufe): `--rewrite summary,summaryEasy` (gesperrte Textarten jetzt neu schreiben), `--regenerate` (von Grund auf neu) und seit 0.19.4 `--translate summary` (fr und it dieser Textarten aus der deutschen Fassung von Hand neu übersetzen, soweit sie älter sind als die letzte Bearbeitung in de, und nur diese Sätze prüfen; de und von Hand bearbeitetes fr oder it bleiben, Kosten wie zwei kurze Übersetzungen und Prüfungen). Sonst startet `inhalte.yml` diesen Lauf nach dem Speichern im Dashboard (Häkchen «fr und it danach neu übersetzen»), oder der Knopf «fr und it neu übersetzen» startet ihn.
- Neuprüfung seit 0.20.4 ([texte.md](texte.md), Neuprüfung): `--recheck` prüft nur die Geschäfte der Auswahl neu, die in de durch einen KI-Befund gesperrt sind, keinen Eingriff von Hand haben und deren KI-Prüfung eine ältere Prompt-Version hat; nur KI-Prüfung und Regeln, keine Texte, keine Korrektur. Nicht mit `--set`, `--rewrite`, `--regenerate`, `--translate`, `--force`, `--replace-writer`.
- Exit-Code 0 auch bei Texten mit `fail` (auf der Website erscheinen höchstens ihre Textarten ohne Befund, [texte.md](texte.md), Freigabe pro Textart) und bei erreichtem Kosten- oder Zeitdeckel (Hinweis in der Zusammenfassung). Ungleich 0 nur bei einem technischen Fehler (Zugang, Guthaben, Server); die Zusammenfassung nennt ihn, fertige Geschäfte bleiben gespeichert. Ausnahme `--translate`: ungleich 0 auch, wenn eine fällige Übersetzung nicht fertig wird (keine gültige Antwort, KI-Prüfung fehlt, Kosten- oder Zeitdeckel; «Übersetzung auf Klick nicht fertig» in der Zusammenfassung, Fertiges ist gespeichert). Nichts fällig ist kein Fehler und kostet nichts.
- Ein abgebrochener Lauf lässt sich einfach neu starten. Geschäfte mit fehlerfreiem Text und aktueller KI-Prüfung werden übersprungen. Geschriebene, noch nicht KI-geprüfte Texte werden nur geprüft, nicht neu geschrieben. Geschäfte mit `error` werden neu geschrieben (das kostet erneut).
- Fehlerfreie Texte eines anderen Modells (z. B. die Texte aus dem Chat) bleiben stehen und werden nicht neu geprüft. Neu schreiben: `--replace-writer`. Geprüfte Texte werden nie überschrieben; ändert sich die Quelle, steht beim Text `source_changed`.
- Die 52. Legislatur rückwirkend: Session für Session von der ältesten zur neusten, ein Lauf und ein Pull Request pro Session. Danach nach jeder neuen Session ein Lauf.

Lokal dasselbe mit `uv run --env-file .env monitor texts run --session 5216`.

Die Schritte einzeln:

```sh
uv run --env-file .env monitor texts generate --session 5216   # schreibt content/businesses/<id>.yaml
uv run --env-file .env monitor texts check-ai --session 5216   # KI-Prüfung mit dem zweiten Modell
uv run monitor texts check --session 5216                      # Regelprüfungen
uv run monitor texts status                                    # Übersicht
```

- `generate` nimmt `defaults.writer`, `check-ai` `defaults.checker`. Lokal: `--model qwen-27b` bzw. `--model apertus-8b`.
- `generate` schreibt Texte eines anderen Modells neu (anders als `run`), geprüfte nie. `--force` erzeugt auch Texte desselben Modells neu, zum Beispiel nach einer Änderung an den Prompts.
- Nach `generate` steht bei jedem Text der Hinweis `ai_check_missing`, bis `check-ai` gelaufen ist.
- `generate` (wie `run` und `compare`) lässt Befunde fail der Regeln in der deutschen Fassung einmal vom schreibenden Modell korrigieren und Sätze in fr oder it mit Befund fail einmal neu übersetzen; was davor stand, steht unter `generated.correction` und `generated.translation.correction` (docs/texte.md, Korrektur und Übersetzung).
- `check-ai` prüft wie `run`, korrigiert aber nicht (dafür fehlt das schreibende Modell). Die Korrektur der KI-Befunde (`generated.aiCorrection`) macht nur `run`, und nur wenn nicht beide Modelle in LM Studio laufen.

### Prüfsatz für Messläufe

Ein fester Satz von 30 Geschäften (`evaluation_sets.pruefsatz` in `config/texts.yaml`), um Änderungen an Prompts, Regeln und Modellen über Läufe hinweg zu vergleichen:

```sh
uv run python -m pipeline.texts download --legislature 52
uv run --env-file .env monitor texts run --set pruefsatz --summary data/texts/pruefsatz.md
```

Im Workflow «KI-Texte»: `mode` run, `publish` pr, `set` pruefsatz, `session` leer ([betrieb.md](betrieb.md), KI-Texte). Ein Lauf für alle 30 Geschäfte, ein Pull Request.

Regel der Auswahl (12.12.2026): die 10 Geschäfte der Session 5216 aus dem Probelauf vom 11.12.2026 (24.3230, 25.3246, 25.4154, 26.023, 26.059, 26.3523, 26.4070, 26.4121, 26.4184, 26.4320), dazu je 10 aus den Sessionen 5215 und 5214. Kandidaten sind die Geschäfte im Snapshot des Nationalrats der Session (Release `nr-leg52`), deren Ausgangslage (`businessSummary.initialSituation`) oder eingereichter Text (`texts.submittedText`) in de, fr und it nach Entfernen von Markup und Leerraum nicht leer ist, ohne Geschäfte, die schon im Prüfsatz stehen (Reihenfolge 5216, 5215, 5214). Pro Session nach Geschäftstyp (`type.key`): 3 `GESCHAEFTDESBUNDESRA`, 3 `MOTION`, 2 `POSTULAT`, 1 `PARLAMENTARISCHEINIT`, 1 `STANDESINITIATIVE`; innerhalb eines Typs die ersten nach dem SHA-256 (hexadezimal, aufsteigend) der Zeichenfolge «<Session>:<Geschäfts-ID>», z. B. «5215:20260022». Ergebnis:

- 5215: 26.022, 26.029, 26.040 (Bundesrat), 24.4494, 26.3668, 26.3272 (Motion), 25.4599, 26.3136 (Postulat), 25.452 (parlamentarische Initiative), 19.320 (Standesinitiative)
- 5214: 26.033, 26.026, 25.091 (Bundesrat), 25.4776, 24.3717, 26.3102 (Motion), 24.4219, 24.4119 (Postulat), 24.447 (parlamentarische Initiative), 24.304 (Standesinitiative)

Ein zweiter Messlauf mit derselben Prompt-Version schreibt fehlerfreie Texte desselben Modells nicht neu (wie jeder Lauf); für einen Vergleich nach einer Änderung an den Prompts `--force` setzen (der Messlauf am Prüfsatz tut das immer). Eine höhere Prompt-Version allein schreibt seit 0.18.0 nicht neu (`regenerate.on_prompt_change: false`).

### Prüfer messen (Messsatz)

Misst die KI-Prüfung an Texten mit eingebauten Fehlern (`pipeline/texts/evaluate.py`, 12.12.2026). Nach Messlauf 2 schwankte die Zahl der Befunde von Mistral Small 4 je nach Form des Auftrags um das Zehnfache, und wie viele echte Fehler die Prüfung findet, war nie gemessen.

- **Grundlage:** fertige Texte eines Messlaufs am Prüfsatz (z. B. `refs/pull/25/head`, Messlauf 2), nur `content/businesses/` dieses Stands.
- **Eingebaute Fehler:** pro Sprache und Geschäft `--per-language` Sätze (Standard 2), jede Art höchstens einmal, Auswahl fest nach SHA-256. Arten: `proposal` (Annahme und Ablehnung vertauscht), `actor` (Bundesrat, Ständerat, Nationalrat vertauscht), `direction` (erhöhen und senken usw.), `negation` (Verneinung weg), `number` (letzte Ziffer der ersten Zahl geändert), `addition` (Zusatz ohne Beleg, nur wenn keine andere Art passt). In fr und it nie ein Satz, dessen deutscher Satz verändert ist; diese fr- und it-Sätze zählen weder als Treffer noch als Fehlalarm. Die veränderten Texte sind Testdaten: Sie gehen nie nach `content/`.
- **Einstellungen** `<Auftrag>:<Modell>`: `produktion` ist die KI-Prüfung wie im Lauf (mit Nachfrage, mit `ai_check.confirm` auch zweiter Meinung; gezählt roh und danach), `eng` nur die enge Frage ohne Nachfrage. Beide nutzen seit 0.12.0 dieselben Aufträge (`config/prompts/check.md`, `check_translation.md`): Widerspricht der Satz seinen Zitaten (fr, it: dem deutschen Satz) oder behauptet er eine neue Tatsache? In fr und it zählen seit 0.13.0 nur Meldungen, die im Lauf sperren (Art unter `ai_check.blocking_kinds`, `new_fact` oder Wörter, die nicht im Satz stehen); seit 0.14.0 sperrt dort keine Meldung (`ai_check.blocking_languages: [de]`), `produktion` und `eng` zählen in fr und it also nichts. Wer den Prüfer in fr und it messen will, setzt `ai_check.blocking_languages` für den Messlauf auf alle Sprachen. Die Messung vom 12.12.2026 (Grundlage für 0.12.0) lief noch mit der breiten Prüfung als `produktion`. Seit 0.19.6 messen `produktion` und `eng` in de den übernommenen Kandidaten 2 (unten); Ergebnisse in de von vor und nach 0.19.6 sind darum nicht direkt vergleichbar. Die Einstellungen laufen parallel, der Kostendeckel `--max-chf` gilt über alle zusammen.
- **Kandidat** (`kandidat:<Modell>`, seit 0.19.2): wie `eng`, in de aber mit einem neuen Prüfauftrag `config/prompts/messung/check.md` statt `check.md`, der erst nach der Messung in den Lauf kommt. Nachricht und Schema sind die des Laufs (seit 0.19.6: Zitate mit deutschem Feldnamen aus `source.field_labels`, Antrag des Bundesrats bei den amtlichen Angaben, Begriffsliste, `reason` vor `verdict`); der Kandidat ersetzt nur den Auftrag. Der Kopf des Berichts nennt einen kurzen Hash des Kandidaten. Der Kandidat 2 (Vorschlag M2 der Fehleranalyse vom 16.12.2026, ab 0.19.3 mit gelockerter Zuschreibung) ist seit 0.19.6 die KI-Prüfung de im Lauf (Entscheid der Redaktion vom 17.12.2026; Messung vom 17.12.2026 mit Kimi K2.6, nur de: am Prüfsatz 60/60 Treffer, 58/60 genau, 2/226 unveränderte Sätze gemeldet, bisher 58/60, 55/60, 5/226; Fehleranalyse: von 31 falsch eingeteilten Befunden noch 1, bisher 9; etwa doppelt so viele Tokens). Seine Datei unter `config/prompts/messung/` entfiel damit, statt als Kopie von `check.md` zu bleiben, die unbemerkt veralten könnte. Fehlt `config/prompts/messung/check.md`, misst `kandidat` dasselbe wie `eng`, und der Kopf nennt «Kandidat wie im Lauf <Hash> (check.md)». Ein neuer Kandidat kommt wieder als `config/prompts/messung/check.md`; Aufträge dort gehören nicht zu den Prompts der Texte und ändern `prompt_version` nicht.
- **Sprachen** (`--languages de`): Eingebaut, geprüft und gezählt wird nur in diesen Sprachen; de muss dabei sein. In de sperrt die KI-Prüfung, also misst ein Vergleich von Aufträgen in de das, was zählt, zu einem Drittel der Kosten.
- **Nur nachprüfen** (`--per-language 0`): keine eingebauten Fehler. Die Meldungen zu den Texten selbst stehen in `meldungen.json`. Dafür gibt es den Prüfsatz `fehleranalyse` (36 Geschäfte mit 42 von Hand eingeteilten Befunden der KI-Prüfung de: 3 berechtigt, 8 Grenzfälle, 31 falsch). Grundlage sind die Texte, an denen die Befunde eingeteilt wurden (`content_ref` c7956b31ead8c8a2ffb0a3f52158a8961ad0042a); die Einteilung mit Satz-ID liegt bei der Fehleranalyse, nicht im Repo. Ein guter Auftrag meldet die berechtigten weiter und die falschen nicht mehr; den Abgleich mit `meldungen.json` macht man von Hand.
- **Ergebnis:** Treffer (Satz mit eingebautem Fehler gemeldet), genaue Treffer (die Meldung nennt die veränderten Wörter), Meldequote unveränderter Sätze (obere Grenze der Fehlalarme, die Texte können eigene Fehler haben), Sätze ohne Urteil, Kosten. Bericht `data/texts/messung/bericht.md`, eingebaute Fehler mit den veränderten Sätzen `fehler.json` (nur lokal), Meldungen `meldungen.json` (zu eingebauten Fehlern nur Satz-ID, Art und Ergebnis, nie Wörter daraus; zu unveränderten Sätzen Wörter und Begründung).

```sh
uv run python -m pipeline.texts messung --set pruefsatz --content <Ordner> --dry-run
uv run --env-file .env python -m pipeline.texts messung --set pruefsatz --content <Ordner> \
  --configs produktion:kimi-k2.6,eng:kimi-k2.6 --max-chf 3
# mit einem neuen Kandidaten unter config/prompts/messung/check.md
uv run --env-file .env python -m pipeline.texts messung --set fehleranalyse \
  --content <Ordner> --configs eng:kimi-k2.6,kandidat:kimi-k2.6 --languages de \
  --per-language 0 --max-chf 0.5
```

Im Workflow «Prüfer messen» (`.github/workflows/pruefer-messen.yml`, nur von Hand auf main): Eingaben `content_ref`, `set`, `configs`, `max_chf`, `per_language` (0 bis 5), `languages`, `dry_run`. Bericht in der Zusammenfassung, `meldungen.json` im Log, kein Artefakt: Die veränderten Sätze sind erfundene Aussagen zu echten Geschäften und erscheinen nie öffentlich (auch `--dry-run` zeigt nur Satz-ID und Art).

## 5. Texte prüfen

Jede Datei in `content/businesses/` lässt sich mit einem Texteditor öffnen. Oben stehen Status und Texte, darunter die Belegliste, die Befunde und die Herkunft.

1. **Befunde lesen** unter `checks`. `status: fail` heisst, dass mindestens eine Prüfung nicht bestanden ist. Die wichtigsten Befunde:

   | Befund | Bedeutung |
   | --- | --- |
   | `number_not_in_quotes` | Eine Zahl im Text steht in keinem Zitat. Gegen die Quelle prüfen. |
   | `fact_marker` | Jede Belegmarke wie `[f4]` oder `[responseProposal]`, die nach der Bereinigung im Text bleibt (docs/texte.md, Belegmarken). Stützt sich der Satz auf einen verworfenen oder fremden Fakt? Marke entfernen, `facts` berichtigen. |
   | `unit_not_in_quotes` | Zahl mit Einheit stimmt nicht mit dem Zitat überein, z. B. Millionen statt Milliarden oder Prozent statt Prozentpunkte |
   | `federal_council_position_missing` | Vorstoss: Die Zusammenfassung nennt den Antrag des Bundesrats nicht |
   | `ai_check_missing`, `ai_check_outdated` | `check-ai` laufen lassen (auch nach Änderungen von Hand) |
   | `person_name` | Hinweis (seit 0.22.0): Name eines Ratsmitglieds. Stehen lassen, wenn er für die Sache relevant ist (etwa Urheberschaft), sonst durch die Rolle ersetzen. |
   | `banned_term`, `loaded_term`, `caution_term` | wertendes Wort, Kampfbegriff oder Wort mit möglicher Wertung |
   | `too_long`, `sentence_too_long` | Grenze (`limit_*` in `config/texts.yaml`) überschritten |
   | `over_target`, `sentence_over_target` | nur Hinweis: über dem Zielwert, unter der Grenze |
   | `ai_unsupported`, `ai_translation` usw. | Befund der KI-Prüfung, Erklärung unter `detail` |
   | `quote_not_found` | Zitat steht nicht in der Quelle (Quelle geändert oder von Hand bearbeitet) |

2. **Texte lesen** und mit dem amtlichen Text vergleichen (Link unter `source.url`). Stimmt jeder Satz? Ist nichts bewertet? Steht nichts über Entscheide des Parlaments?
3. **Korrigieren** direkt in der Datei: Text eines Satzes unter `texts.<Sprache>.<Feld>` ändern. Die Belege (`facts`) bleiben stehen.
4. **Status setzen:**

   ```yaml
   review:
     status: reviewed          # oder rejected
     date: '2026-12-19'
     languages: [de]           # geprüfte Sprachen
     note: null                # z. B. «Fehlalarm Name: Stark ist hier ein Adjektiv»
   ```

   `reviewed` kennzeichnet nur, es hebt keine Sperre auf. Eine Textart mit weichem Befund gibt man im Dashboard KI-Texte der Redaktion frei (pro Sprache, `review.kinds`, docs/texte.md «Freigabe von Hand»); dort sind auch Bearbeiten und Ablehnen möglich, ohne die Datei von Hand zu ändern. Lokal übernimmt `uv run python -m pipeline.texts apply-draft <entwurf.json> --summary <md> [--translate-out <json>]` einen Entwurf; `--translate-out` schreibt die Aufträge zur Übersetzung (`[{"number": "24.472", "session": 5216, "kinds": ["summary"]}]`), danach je Auftrag `run --session <session> --ids <number> --translate <kinds>`. Seit 0.20.1 kann ein Entwurf neue Belege mitbringen (`facts`, eine Stelle, die die Redaktion im amtlichen Text markiert hat) und Sätze hinten anhängen, auch in einem Geschäft ohne Text (`error` fällt dann weg); `apply-draft` prüft jedes Zitat wörtlich gegen die Rohdaten unter `--raw` (Standard `data/raw`) und die Namen der Ratsmitglieder darin, ohne sie ist ein solcher Entwurf ungültig. Den amtlichen Text zum Markieren schreibt `uv run python -m pipeline.texts dashboard --export <Ordner> --out <datei> --raw data/raw --sources <Ordner>` (pro Session `<session>.json`, docs/texte.md «Dashboard-Daten»).

5. **Prüfungen neu laufen lassen**, damit die Befunde zu den Texten passen. Nach Änderungen an Texten auch die KI-Prüfung:

   ```sh
   uv run --env-file .env monitor texts check-ai --ids <nummer>   # nur nach Änderungen an Texten
   uv run monitor texts check
   ```

   Ohne diesen Schritt schlägt die automatische Prüfung im Pull Request fehl.

## 6. Pull Request

Auf dem Runner öffnet der Lauf den Pull Request selbst, mit der Zusammenfassung von `run` als Text. Von Hand:

```sh
git checkout -b texte/session-5216
git add content/businesses
git commit -m "KI-Texte: Session 5216"
git push -u origin texte/session-5216
gh pr create --title "KI-Texte: Session 5216" --body-file data/texts/lauf.md
```

Die Supervision prüft jeden Pull Request vor dem Merge. Was nicht ins Git gehört, ist bereits ausgeschlossen: `.env`, `data/` mit Rohdaten, Zusammenfassung und Blindvergleich.

## Probleme

| Meldung | Lösung |
| --- | --- |
| «Umgebungsvariable fehlt (INFOMANIAK_PRODUCT_ID)» oder «INFOMANIAK_API_KEY fehlt» | `.env` ergänzen und mit `uv run --env-file .env …` starten, auf dem Runner die Secrets setzen |
| «infomaniak antwortet mit HTTP 401» oder 403 | API-Token ungültig oder ohne Recht auf das Produkt |
| «infomaniak antwortet mit HTTP 402» | Guthaben bei Infomaniak aufgebraucht |
| «infomaniak antwortet mit HTTP 404» | Produkt-ID oder Modellname falsch; Modellnamen mit `monitor texts models --endpoint infomaniak` prüfen |
| «Anfrage abgelehnt (HTTP …)» beim Geschäft | Den Text des Servers zeigt nur das Log (stderr), nie die Datei oder die Zusammenfassung |
| «Kostendeckel erreicht» | Lauf erneut starten (macht mit den offenen Geschäften weiter) oder `budget.max_chf_per_run` anpassen (Version erhöhen) |
| «Zeitdeckel erreicht» | Nur mit `--deadline` (Workflow): Lauf erneut starten, er macht mit den offenen Geschäften weiter |
| «Preis fehlt» | `price_chf_per_mtok` beim Modell in `config/texts.yaml` eintragen |
| «Illegal instruction» beim Start | Rechner ohne AVX2: `uv run python -m pipeline.texts …` statt `monitor texts …` |
| «Server lmstudio nicht erreichbar» | `lms server start --port 1234` |
| «Laden in LM Studio fehlgeschlagen» | Mit `lms ls` den genauen Namen des Modells nachsehen und in `config/texts.yaml` unter `download` eintragen. Oder das Modell von Hand laden (Befehl steht in der Meldung) und mit `--no-lms` starten. |
| «keine gültige Antwort» beim Geschäft | Das Modell lieferte zweimal kein gültiges JSON. Das Geschäft mit `--ids <id> --force` neu erzeugen oder ein anderes Modell nehmen. |
| Viele verworfene Fakten (`rejectedFacts`) | Das Modell zitiert nicht wörtlich. Das ist ein Qualitätsmerkmal für den Blindvergleich. |
| Mac wird sehr langsam (LM Studio) | Andere Programme schliessen. Es ist immer nur ein Modell geladen. |
| «Keine Rohdaten mit Geschäften gefunden» oder «Keine Rohdaten der Session …» | `uv run monitor texts download --legislature 52` |

## Was wo liegt

| Pfad | Inhalt |
| --- | --- |
| `config/texts.yaml` | Modelle, Server, Grenzen, Prüfungen, Kampfbegriffe, Prüfsatz |
| `config/glossary.yaml` | Begriffsliste: eigene Einträge mit amtlichen Übersetzungen (die übrigen kommen aus den Rohdaten) |
| `config/prompts/` | Aufträge an die Modelle (facts, write, correct, translate, check, check_translation, confirm) |
| `config/topics.yaml` | Themenfelder |
| `content/businesses/` | Texte pro Geschäft, im Git |
| `data/raw/` | Rohdaten, nur lokal |
| `data/texts/compare/` | Blindvergleiche, nur lokal |
| `data/texts/messung/` | Messung der Prüfer, nur lokal |
