<?php
// Bausteine des Redaktionszugangs (index.php): Einmalcodes nach RFC 6238, Zustand, Entwürfe.
// Ohne Ausgabe und ohne Seiteneffekte beim Einbinden; tests/redaktion_test.php prüft sie.

declare(strict_types=1);

const PAGES = ['home', 'nuggets', 'about', 'strategy', 'method', 'data'];
const TOTP_PERIOD = 30;
const TOTP_DIGITS = 6;
const MAX_FAILURES = 5;          // danach Sperre für diese Adresse
const MAX_FAILURES_ALL = 20;     // danach Sperre für alle
const LOCK_SECONDS = 900;        // 15 Minuten
const DRAFT_TTL = 7200;          // Entwurf abrufbar für 2 Stunden
const MAX_DRAFT_BYTES = 300000;  // alle Inhaltsdateien zusammen sind heute ~60 KB

function base32_encode(string $bytes): string
{
    $alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
    $bits = '';
    foreach (str_split($bytes) as $c) {
        $bits .= str_pad(decbin(ord($c)), 8, '0', STR_PAD_LEFT);
    }
    $out = '';
    foreach (str_split($bits, 5) as $chunk) {
        $out .= $alphabet[bindec(str_pad($chunk, 5, '0'))];
    }
    return $out;
}

function base32_decode(string $text): string
{
    $alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
    $text = strtoupper(preg_replace('/[\s=-]/', '', $text) ?? '');
    $bits = '';
    foreach (str_split($text) as $c) {
        $i = strpos($alphabet, $c);
        if ($i === false) {
            throw new InvalidArgumentException('kein Base32');
        }
        $bits .= str_pad(decbin($i), 5, '0', STR_PAD_LEFT);
    }
    $out = '';
    foreach (str_split($bits, 8) as $byte) {
        if (strlen($byte) === 8) {
            $out .= chr(bindec($byte));
        }
    }
    return $out;
}

// HOTP (RFC 4226) mit SHA-1, wie es Authenticator-Apps standardmässig erwarten
function hotp(string $key, int $counter, int $digits = TOTP_DIGITS, string $algo = 'sha1'): string
{
    $hash = hash_hmac($algo, pack('J', $counter), $key, true);
    $offset = ord($hash[strlen($hash) - 1]) & 0x0f;
    $value = ((ord($hash[$offset]) & 0x7f) << 24)
        | (ord($hash[$offset + 1]) << 16)
        | (ord($hash[$offset + 2]) << 8)
        | ord($hash[$offset + 3]);
    return str_pad((string) ($value % (10 ** $digits)), $digits, '0', STR_PAD_LEFT);
}

function totp_step(int $time): int
{
    return intdiv($time, TOTP_PERIOD);
}

// Prüft einen Code mit ±1 Zeitschritt Toleranz. Gibt den Zeitschritt zurück (gegen doppelte
// Verwendung speichern) oder null. $lastStep: zuletzt angenommener Schritt, älter oder gleich gilt nicht.
function totp_verify(string $secretBase32, string $code, int $time, int $lastStep = -1): ?int
{
    $code = preg_replace('/\s/', '', $code) ?? '';
    if (!preg_match('/^\d{6}$/', $code)) {
        return null;
    }
    $key = base32_decode($secretBase32);
    $now = totp_step($time);
    foreach ([0, -1, 1] as $delta) {
        $step = $now + $delta;
        if ($step > $lastStep && hash_equals(hotp($key, $step), $code)) {
            return $step;
        }
    }
    return null;
}

function new_totp_secret(): string
{
    return base32_encode(random_bytes(20));
}

function otpauth_uri(string $secret, string $account): string
{
    $issuer = 'Politmap';
    return 'otpauth://totp/' . rawurlencode($issuer . ':' . $account)
        . '?secret=' . $secret . '&issuer=' . rawurlencode($issuer)
        . '&algorithm=SHA1&digits=' . TOTP_DIGITS . '&period=' . TOTP_PERIOD;
}

function group4(string $text): string
{
    return trim(chunk_split($text, 4, ' '));
}

// Notfallcodes: zehn Zeichen ohne verwechselbare Zeichen, gespeichert nur als Hash
function new_recovery_codes(int $count = 8): array
{
    $alphabet = 'abcdefghjkmnpqrstuvwxyz23456789';
    $codes = [];
    for ($i = 0; $i < $count; $i++) {
        $c = '';
        for ($j = 0; $j < 10; $j++) {
            $c .= $alphabet[random_int(0, strlen($alphabet) - 1)];
        }
        $codes[] = substr($c, 0, 5) . '-' . substr($c, 5);
    }
    return $codes;
}

function normalize_recovery(string $code): string
{
    return strtolower(preg_replace('/[^a-zA-Z0-9]/', '', $code) ?? '');
}

// Nimmt einen Notfallcode an und entfernt ihn aus der Liste. Gibt die neue Liste oder null zurück.
function use_recovery_code(array $hashes, string $code): ?array
{
    $plain = normalize_recovery($code);
    if (strlen($plain) !== 10) {
        return null;
    }
    foreach ($hashes as $i => $hash) {
        if (password_verify($plain, $hash)) {
            unset($hashes[$i]);
            return array_values($hashes);
        }
    }
    return null;
}

// Sperre nach zu vielen Fehlversuchen (Hinweis Deploy R1): pro Adresse nach MAX_FAILURES, damit
// Fremde die Redaktion nicht mit wenigen Versuchen aussperren; zusätzlich global nach MAX_FAILURES_ALL
// (verteilte Versuche). Die Adresse steht nur als Hash mit zufälligem Salz im Zustand
// (Supervision CK3: mit festem Salz wäre IPv4 durchprobierbar).
function client_key(array $state, string $ip): string
{
    return substr(hash_hmac('sha256', $ip, (string) ($state['salt'] ?? '')), 0, 16);
}

function is_locked(array $state, int $time, string $ip): int
{
    $own = (int) ($state['locks'][client_key($state, $ip)]['until'] ?? 0);
    $all = (int) ($state['locked_until'] ?? 0);
    return max(0, $own - $time, $all - $time);
}

function register_failure(array $state, int $time, string $ip): array
{
    $locks = [];
    foreach (($state['locks'] ?? []) as $key => $entry) {  // abgelaufene Einträge aufräumen
        if ((int) ($entry['until'] ?? 0) > $time || ((int) ($entry['n'] ?? 0) > 0 && (int) ($entry['at'] ?? 0) > $time - LOCK_SECONDS)) {
            $locks[$key] = $entry;
        }
    }
    if (!isset($state['salt'])) {
        $state['salt'] = bin2hex(random_bytes(16));
    }
    $key = client_key($state, $ip);
    $entry = $locks[$key] ?? ['n' => 0];
    $entry['n'] = (int) $entry['n'] + 1;
    $entry['at'] = $time;
    if ($entry['n'] >= MAX_FAILURES) {
        $entry = ['n' => 0, 'at' => $time, 'until' => $time + LOCK_SECONDS];
    }
    $locks[$key] = $entry;
    $state['locks'] = $locks;
    $state['failures'] = (int) ($state['failures'] ?? 0) + 1;
    if ($state['failures'] >= MAX_FAILURES_ALL) {
        $state['locked_until'] = $time + LOCK_SECONDS;
        $state['failures'] = 0;
    }
    return $state;
}

function register_success(array $state, string $ip): array
{
    unset($state['locks'][client_key($state, $ip)]);
    $state['failures'] = 0;
    return $state;
}

// Entwurf aus dem Editor: nur bekannte Seiten, jede ein JSON-Objekt. Die inhaltliche Prüfung
// (Schema, Platzhalter, Sprachen, Ziffern) macht der Workflow inhalte.yml mit check-content.
function validate_draft(mixed $body): array
{
    if (!is_array($body) || !isset($body['files']) || !is_array($body['files']) || $body['files'] === []) {
        return [null, 'Keine Änderungen übermittelt'];
    }
    $files = [];
    $base = [];
    foreach ($body['files'] as $name => $doc) {
        if (!is_string($name) || !in_array($name, PAGES, true)) {
            return [null, 'Unbekannte Seite: ' . substr((string) $name, 0, 40)];
        }
        if (!is_array($doc) || array_is_list($doc)) {
            return [null, "Seite $name: kein Objekt"];
        }
        $files[$name] = $doc;
        // Hash der Datei, auf der die Änderung beruht (Editor); inhalte.yml vergleicht mit main
        $hash = $body['base'][$name] ?? null;
        if (!is_string($hash) || !preg_match('/^[a-f0-9]{64}$/', $hash)) {
            return [null, "Seite $name: Stand fehlt. Bitte Editor neu laden."];
        }
        $base[$name] = $hash;
    }
    $json = json_encode($files, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if ($json === false || strlen($json) > MAX_DRAFT_BYTES) {
        return [null, 'Entwurf zu gross'];
    }
    return [['files' => $files, 'base' => $base], null];
}

function is_draft_id(string $id): bool
{
    return (bool) preg_match('/^[a-f0-9]{32}$/', $id);
}

// Zustand atomar schreiben (Datei 600)
function write_json(string $path, array $data): void
{
    $tmp = $path . '.tmp' . bin2hex(random_bytes(4));
    $json = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if ($json === false || file_put_contents($tmp, $json . "\n", LOCK_EX) === false) {
        throw new RuntimeException("Schreiben fehlgeschlagen: $path");
    }
    chmod($tmp, 0600);
    if (!rename($tmp, $path)) {
        @unlink($tmp);
        throw new RuntimeException("Schreiben fehlgeschlagen: $path");
    }
}

function read_json(string $path): ?array
{
    if (!is_file($path)) {
        return null;
    }
    $data = json_decode((string) file_get_contents($path), true);
    return is_array($data) ? $data : null;
}
