# passkeys/: WebAuthn-Bibliothek des Redaktionszugangs

Feste, unveränderte Kopie von [report-uri/passkeys-php](https://github.com/report-uri/passkeys-php),
Version v2.0.1 (Commit `f8cddbfe00f9ecff1eebeb6bcae18b111f6bc468`), MIT-Lizenz (`LICENSE`,
`NOTICE.md`). Übernommen sind nur die sechs Dateien aus `src/` und die Lizenzangaben.

- Eingebunden nur aus `../index.php` (`require`), nie direkt abrufbar: `../.htaccess` leitet jede
  Adresse ausser `index.php`, `assets/`, `zugang.css` und `passkey.js` durch `index.php`.
- Nicht anpassen. `tests/redaktion_test.php` hält Version und SHA-256 jeder Datei fest; ein Update
  ist ein eigener PR: Dateien aus dem neuen Tag kopieren, Prüfsummen und diese Datei nachführen,
  die Prüfungen in `processCreate` und `processGet` erneut lesen.
- Was `index.php` zusätzlich selbst prüft (Herkunft genau, Challenge, Zähler, Benutzerkennung):
  Kommentarkopf von `../index.php`.
