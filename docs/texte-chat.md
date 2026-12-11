# Anleitung: KI-Texte im Chat schreiben (MVP, historisch)

> **Historisch.** So entstanden im MVP die 26 Texte der Wintersession 2026 (Modell `claude-chat`). Seit dem 11.12.2026 schreiben offene Modelle über Infomaniak die Texte ([texte-lokal.md](texte-lokal.md)), und Claude schreibt keine Texte mehr (DECISIONS K14). Die Anleitung bleibt, damit die bestehenden Dateien nachvollziehbar sind. Der Eintrag `claude-chat` in `config/texts.yaml` bleibt aus demselben Grund; er ist nicht mehr Standard und muss mit `--model claude-chat` gewählt werden.

Für den MVP schreibt Claude die Texte direkt in einer Chat-Sitzung (Claude Code in der Cloud oder lokal). Es braucht keinen API-Schlüssel und keinen lokalen Modellserver. Aufträge, Belegprüfung und Regelprüfungen sind dieselben wie beim lokalen Ablauf, nur die Antworten des Modells kommen als Dateien. Methode und Stilregeln: [texte.md](texte.md). Lokaler Ablauf mit LM Studio: [texte-lokal.md](texte-lokal.md).

## So funktioniert es

Das Modell `claude-chat` in `config/texts.yaml` nutzt den Endpunkt `chat` (Art `files`). Statt einen Server aufzurufen, legt `monitor texts generate` jeden Auftrag als Datei ab und wartet auf die Antwort:

- `data/texts/chat/pending/<schlüssel>.md`: Auftrag mit Systemtext, Eingabe und JSON-Schema.
- `data/texts/chat/answers/<schlüssel>.json`: Antwort, nur das JSON-Objekt nach Schema.

Der Schlüssel ist ein Hash aus Modell, Schema, Systemtext und Eingabe. Gleicher Auftrag, gleicher Schlüssel: eine Antwort wird wiederverwendet, solange sich Auftrag oder Prompt nicht ändern. `data/` ist nicht im Repo.

Ein Geschäft braucht zwei Runden:

1. **Belegliste:** ein Auftrag auf Deutsch. Der Code prüft jedes Zitat wörtlich gegen die Quelle.
2. **Texte:** je ein Auftrag für de, fr und it, alle mit derselben geprüften Belegliste.

## Ablauf

1. Rohdaten holen: `uv run monitor texts download` (siehe [texte-lokal.md](texte-lokal.md), Abschnitt 2).
2. `uv run monitor texts generate --model claude-chat` starten. Die Ausgabe nennt die offenen Aufträge.
3. Claude liest jeden Auftrag in `pending/` und schreibt die Antwort nach `answers/<schlüssel>.json`.
4. `generate` erneut starten. Gültige Antworten werden übernommen, der Auftrag in `pending/` verschwindet, die nächste Runde erscheint.
5. Nach der Texte-Runde liegt `content/businesses/<id>.yaml` vor. Befunde der Regelprüfungen stehen unter `checks.rules`.
6. Bei Befunden die Antwort in `answers/` korrigieren und mit `uv run monitor texts generate --model claude-chat --ids <nummer> --force` neu erzeugen.
7. `uv run monitor texts status` zeigt den Stand aller Geschäfte.

Ungültige Antworten (kein JSON, Schema verletzt) bricht `generate` mit «Antwort … ungültig» ab. Die Datei korrigieren und erneut starten.

## Hinweise für die schreibende Sitzung

Was beim Schreiben am häufigsten zu Befunden führte:

- Zusammenfassung höchstens 600 Zeichen, Teaser höchstens 120 Zeichen.
- Einfache Sprache: höchstens 15 Wörter pro Satz, kurze Wörter (Lesbarkeit mindestens 60).
- Jede Zahl mit Einheit muss so in einem Zitat oder im Titel stehen. Einheit pro Sprache ausschreiben (Prozent, pour cent, per cento).
- Wörter der Vorsicht- und Sperrliste meiden (`config/texts.yaml`), etwa «wichtig», «notwendig», «deutlich», «nécessaire».
- Nie Namen von Personen nennen, auch wenn die Quelle sie enthält.
- Bei Vorstössen mit Antrag des Bundesrats gehört der Antrag in jeder Sprache in die Zusammenfassung.
- Nur Fakten aus der Belegliste verwenden. Was die Urheber behaupten, mit «Laut Begründung» kennzeichnen, was der Bundesrat sagt, mit «Laut Bundesrat».

## Grenzen

- Die KI-Prüfung durch eine andere Modellfamilie fehlt in diesem Ablauf. Für den MVP wurde entschieden, darauf zu verzichten (6.12.2026): `ai_check_missing` steht in `config/texts.yaml` auf `warn`, die Texte brauchen nur Regelprüfungen und menschliches Review. Die Website kennzeichnet sie entsprechend. Wechselt auf `fail`, sobald dieser Bestand über Infomaniak neu geschrieben ist (eigener Schritt).
- `generated.writer` hält `claude-chat` und das Modell fest. Die Sitzung selbst ist nicht reproduzierbar wie ein Modell mit festen Gewichten.

## Claude über die API (nicht vorgesehen, DECISIONS K14)

`config/texts.yaml` enthält das Modell `claude-haiku` (Endpunkt `anthropic`). Technisch liefe derselbe Ablauf damit ohne Chat:

```sh
ant auth login    # oder ANTHROPIC_API_KEY in .env setzen
uv run monitor texts generate --model claude-haiku
```

Den Schlüssel nie committen. In CI wäre es ein Secret `ANTHROPIC_API_KEY`.
