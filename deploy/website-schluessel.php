<?php
// Schlüssel für die Signatur der Website-Pakete erzeugen (Upload ohne FTP, docs/betrieb.md).
//
// Läuft einmal auf dem Hosting, im Ordner zeitplan neben zeitplan-ausloeser.php, als geplante
// Aufgabe «PHP-Skript ausführen» mit «Jetzt ausführen», Benachrichtigung «Nicht benachrichtigen»
// (sonst käme der geheime Teil per Mail), danach Aufgabe löschen:
//   - erzeugt einen Ed25519-Schlüssel (sodium, in PHP eingebaut),
//   - legt den öffentlichen Teil in .website-public-key neben diesem Skript ab (dort liest ihn
//     das Abholskript; er ist nicht geheim),
//   - gibt den geheimen Teil (Seed, Base64) einmal aus. Ihn trägt die Projektleitung auf GitHub
//     im Environment «paket» als Secret WEBSITE_SIGN_KEY ein. Er wird nirgends gespeichert.
//
// Gibt es .website-public-key schon, bricht das Skript ab (ein neuer Schlüssel macht alle
// bisherigen Pakete ungültig). Neuer Schlüssel bewusst: Argument --neu.
//
// Der Job «paket» im Workflow «Website» schreibt den öffentlichen Schlüssel ins Log; er muss
// mit dem hier ausgegebenen übereinstimmen.

declare(strict_types=1);

const PUBLIC_KEY_FILE = '.website-public-key';

function main(array $argv, string $dir): int
{
    // Nie über den Webserver: dort ginge der geheime Teil an den Browser.
    if (PHP_SAPI !== 'cli') {
        http_response_code(404);
        return 1;
    }
    if (!extension_loaded('sodium')) {
        fwrite(STDERR, "PHP-Erweiterung sodium fehlt.\n");
        return 1;
    }
    $file = $dir . '/' . PUBLIC_KEY_FILE;
    if (is_file($file) && !in_array('--neu', $argv, true)) {
        fwrite(STDERR, PUBLIC_KEY_FILE . " gibt es schon. Neuer Schlüssel nur mit --neu.\n");
        return 1;
    }
    $seed = random_bytes(SODIUM_CRYPTO_SIGN_SEEDBYTES);
    $pair = sodium_crypto_sign_seed_keypair($seed);
    $public = base64_encode(sodium_crypto_sign_publickey($pair));
    // Erst den öffentlichen Schlüssel sicher ablegen, dann den geheimen zeigen.
    $temp = $file . '.tmp';
    if (@file_put_contents($temp, $public . "\n") === false || !@chmod($temp, 0600) || !@rename($temp, $file)) {
        @unlink($temp);
        fwrite(STDERR, PUBLIC_KEY_FILE . " nicht beschreibbar.\n");
        return 1;
    }
    echo "Öffentlicher Schlüssel (in " . PUBLIC_KEY_FILE . "): " . $public . "\n\n";
    echo "Geheimer Schlüssel für das Secret WEBSITE_SIGN_KEY (nur jetzt sichtbar):\n";
    echo base64_encode($seed) . "\n\n";
    echo "Auf GitHub: Settings → Environments → paket → Add environment secret, Name\n";
    echo "WEBSITE_SIGN_KEY, Wert die Zeile oben. Danach diese Aufgabe in Plesk löschen.\n";
    sodium_memzero($seed);
    return 0;
}

// Der Test ruft main() mit eigenem Ordner auf (Konstante vor dem require).
if (!defined('WEBSITE_SCHLUESSEL_TEST')) {
    exit(main($argv ?? [], __DIR__));
}
