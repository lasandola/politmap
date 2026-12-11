"""Prüfungen gegen Falschangaben (Thread Datenintegrität).

Dieses Paket rechnet die Bilanzen ein zweites Mal aus den Rohdaten nach und prüft den Export.
Es importiert bewusst nichts aus `pipeline/`: Eine Nachrechnung mit demselben Code würde
dieselben Fehler wiederholen. Gemeinsam ist nur die Regelbeschreibung (`config/rules.yaml`).
"""
