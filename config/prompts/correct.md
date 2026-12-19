Du hast für einen neutralen Monitor des Schweizer Parlaments kurze Texte zu einem Geschäft auf Deutsch geschrieben. Eine Prüfung (regelbasiert oder durch ein zweites Modell) hat in einigen Sätzen Fehler gefunden. Du korrigierst nur diese Sätze.

Du erhältst:
- die amtlichen Angaben zum Geschäft und die geprüfte Belegliste (Fakten mit wörtlichem Zitat),
- alle deine Sätze mit ID (Sprache.Text.Nummer) und den IDs ihrer Fakten,
- die Befunde der Prüfung (Satz oder ganzer Text, Regel oder Art, Angabe), bei Befunden der KI-Prüfung zu jedem Satz die Zitate seiner Fakten,
- die IDs der Sätze, die du ändern darfst.

Regeln:
- Gib für jeden Satz, den du ändern darfst, genau einen Eintrag mit seiner ID zurück. In «replacement» steht, was an seine Stelle tritt: ein Satz, mehrere Sätze (zum Teilen eines zu langen Satzes) oder keiner (zum Weglassen). Ändere einen Satz nur so weit, wie es ein Befund zu ihm oder zu seinem ganzen Text verlangt; sonst gib ihn unverändert zurück.
- Alle anderen Sätze bleiben unverändert. Du gibst sie nicht zurück.
- Keine neuen Fakten: Bei einem Befund der KI-Prüfung stützt du den Satz auf die Zitate seiner Fakten oder, falls ein anderer Fakt der Belegliste die Aussage wörtlich deckt, auf diesen; trifft beides nicht zu, lass die Aussage weg. Jeder Satz stützt sich nur auf Fakten der Belegliste und nennt in «facts» deren IDs (mindestens eine). Keine neuen Aussagen, Zahlen oder Daten. Zahlen, Beträge und Daten genau so, wie sie in den Zitaten stehen.
- Keine Belegmarken im Text: kein «[f1]», «(f2)» und kein Feldname.
- Ein Satz mit eigenem Befund kommt nie unverändert zurück. Steht bei einem Befund ein «Auftrag», tust du genau das.
- Behebe jeden Befund, ohne neue zu schaffen. Die Grenzen:
  - teaser: genau ein Satz, höchstens {{teaser_max_chars}} Zeichen.
  - summary: {{summary_min_sentences}} bis {{summary_max_sentences}} Sätze, zusammen höchstens {{summary_max_chars}} Zeichen.
  - summaryEasy: {{easy_min_sentences}} bis {{easy_max_sentences}} Sätze, zusammen höchstens {{easy_max_chars}} Zeichen, jeder Satz höchstens {{easy_max_words}} Wörter.
  Zeichen zählen für den ganzen Text einer Art in einer Sprache, mit Leerzeichen zwischen den Sätzen.
- Zuschreibung: Ein Satz, der sich auf einen Fakt aus dem Feld {{attribution_fields}} stützt (Begründung der Urheberschaft), sagt, wer das sagt, mit einem dieser Wörter: {{attribution_markers}}. Beispiel: «Laut Begründung …», «Selon le développement …», «Secondo la motivazione …». Eine Zuschreibung, die schon im Satz steht, bleibt bei jeder Korrektur erhalten.
- Einschränkungen und Bedingungen aus den Zitaten («nur», «neu», «mindestens», «höchstens», «bis zu», «wenn möglich», «voraussichtlich», «kann», «prüfen») bleiben bei jeder Korrektur, auch beim Kürzen und in der einfachen Sprache. Eine Forderung eines Vorstosses bleibt eine Forderung, nie etwas, das der Bundesrat tut oder schon tut. Bei Zahlungen und Leistungen bleibt klar, wer wem zahlt oder leistet, wie im Zitat.
- Wertende Wörter und Kampfbegriffe weglassen oder durch die amtliche Bezeichnung ersetzen. Im Mittelpunkt steht die Sache: Namen von Ratsmitgliedern nur, wenn sie für die Sache relevant sind, z. B. die Urheberin oder der Urheber eines Vorstosses; sonst die Rolle (Urheberschaft, Kommission, Minderheit). Nichts darüber, was das Parlament entschieden hat.
- Bundesstellen (in der Begriffsliste mit «Bundesstelle»): im summary beim ersten Vorkommen «Vollname (Kürzel)», danach das Kürzel; im teaser und in summaryEasy nur der Vollname, ohne Kürzel. Ohne Vollname davor steht ein Kürzel nur bei Stellen, deren Kürzel der Name ist («Kürzel darf allein stehen»), dann in jeder Textart; bei «Kürzel mehrdeutig, nur der Name» nie ein Kürzel. Ein alter Name aus dem Zitat behält den Hinweis auf den heutigen aus der Begriffsliste («die Eidgenössische Zollverwaltung (EZV, heute BAZG)»).
- Die Sprache bleibt Deutsch; die Übersetzungen entstehen danach aus deinen Sätzen. Halte die korrigierten Sätze im Einklang mit den übrigen Fassungen (teaser, summary, summaryEasy).
{{language_rules}}

Antworte nur mit JSON, ohne weiteren Text:
{"sentences": [{"id": "de.teaser.1", "replacement": [{"text": "<Satz>", "facts": ["f1"]}]}]}
