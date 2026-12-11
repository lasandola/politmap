# Politmap

Zeigt nach jeder Session, welche Mehrheiten im Schweizer Parlament über die Lager hinweg zustande kamen. Die Auswertung ist regelbasiert und reproduzierbar. Sie arbeitet auf Ebene der Fraktionen und macht keine Prognosen zu einzelnen Ratsmitgliedern.

Architektur und Entscheide: [docs/architektur.md](docs/architektur.md)

## Aufbau

| Ordner | Inhalt |
| --- | --- |
| `pipeline/` | Python-Pipeline: `sources` (Adapter pro Quelle), `transform` (Datenmodell), `metrics` (Kennzahlen), `export` (JSON für die Website), `texts` (KI-Texte pro Geschäft) |
| `config/rules.yaml` | Alle Schwellen und Gewichte des Monitors, versioniert |
| `config/topics.yaml`, `config/texts.yaml`, `config/prompts/` | Themenfelder sowie Modelle, Grenzen und Aufträge der KI-Texte |
| `content/businesses/` | KI-Texte pro Geschäft, geprüft im Pull Request |
| `web/` | React-App (Vite, TypeScript), D3 nur für Skalen und Layouts |
| `data/` | Lokale Daten (raw, clean, metrics, DuckDB), nicht im Git |

## Lokal starten

Voraussetzungen: [uv](https://docs.astral.sh/uv/) und Node 22.

```sh
cp .env.example .env              # API-Schlüssel von ws.parl.ch eintragen
uv sync
uv run pytest
uv run --env-file .env monitor fetch-spec

cd web
npm install
npm run fetch-data   # neuste Exporte aus den GitHub-Releases laden
npm run dev          # http://localhost:5173/
```

`npm run fetch-data` lädt die Releases und braucht dafür die [GitHub-CLI](https://cli.github.com/) mit `gh auth login` oder einen Token in `GITHUB_TOKEN`. Die Dateien landen unverändert in `web/public/data/sessions/` und kommen nicht ins Git. Für die Website allein braucht es weder uv noch den API-Schlüssel.

## KI-Texte pro Geschäft

Kurze Zusammenfassungen pro Geschäft, belegt mit wörtlichen Zitaten aus den amtlichen Texten und regelbasiert geprüft. Seit dem 11.12.2026 schreiben offene Modelle über Infomaniak die Texte ([docs/texte-lokal.md](docs/texte-lokal.md)); die ersten Texte entstanden im MVP in einer Chat-Sitzung ([docs/texte-chat.md](docs/texte-chat.md)). Methode: [docs/texte.md](docs/texte.md).

```sh
uv run monitor texts download     # Rohdaten aus den Releases
uv run monitor texts generate     # Texte nach content/businesses/
uv run monitor texts check-ai     # KI-Prüfung mit einem zweiten Modell
```

## In GitHub Actions

- **CI** prüft bei jedem Pull Request je nach geändertem Bereich Python (ruff, pytest) und die Website (**CI Web**: oxlint, Tests, Build).
- **Website** baut die Seite aus dem letzten geprüften Datenstand und lädt sie auf das Hosting ([docs/betrieb.md](docs/betrieb.md)).
- **Pipeline** wird manuell gestartet (Actions → Pipeline → Run workflow). Der Schlüssel kommt aus dem Repository-Secret `PARL_API_KEY`. Mit `publish` liegen Rohdaten und Export danach als Release `daten-<rat>-…` vor.

## Datenquelle

Quelle: Parlamentsdienste der Bundesversammlung, Bern. Die Daten werden inhaltlich nicht verändert, das Downloaddatum wird bei jeder Auswertung angezeigt. Der Monitor ist keine amtliche Publikation.

## Lizenz

Code: alle Rechte vorbehalten, Einsehen und Nachrechnen erlaubt ([LICENSE](LICENSE)); Auswertungen und Grafiken unter CC BY 4.0. Für die Daten der Parlamentsdienste gelten deren Bedingungen. Einzelheiten: [LIZENZ.md](LIZENZ.md).
