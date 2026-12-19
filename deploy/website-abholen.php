<?php
// Website bei GitHub abholen (Upload ohne FTP, Etappe 2: Probemodus; docs/betrieb.md).
//
// Läuft auf dem Hosting im Ordner zeitplan neben zeitplan-ausloeser.php, als geplante Aufgabe
// «PHP-Skript ausführen» alle 5 Minuten, Benachrichtigung bei Fehlern. Nutzt von dort
// .zeitplan-token (Token des Auslösers, nur lesend gebraucht), .website-public-key (aus
// website-schluessel.php) und .politmap-site-dir (Web-Ordner).
//
// Ablauf pro Durchgang:
//   1. Neustes Release website-<UTC> suchen. Gleiches wie beim letzten Mal: fertig.
//   2. manifest.json und manifest.sig laden, Signatur mit dem öffentlichen Schlüssel prüfen.
//   3. website.tar.gz laden, Grösse und SHA-256 gegen das Verzeichnis prüfen.
//   4. Das Archiv als Strom lesen und nur die Dateien aus dem Verzeichnis, jede mit Prüfsumme, in
//      einen neuen Versionsordner versionen/<Tag>/ schreiben. Was nicht im Verzeichnis steht,
//      wird nie entpackt; Pfade mit «..», absolute Pfade und Pfade des Hostings sind verboten.
//      Dateien, die im vorherigen Ordner gleich sind, werden hart verknüpft (spart Platz).
//   5. Dateien der Redaktion, die nicht im öffentlichen Paket stehen (manifest omitted), aus dem
//      Artefakt «website» desselben Laufs holen (Entscheid 17.12.2026).
//   6. Probemodus: mit der Website vergleichen (gleich, anders, fehlt), nichts umschalten.
//      Mit --live: umschalten (go_live).
//      Die letzten drei Versionsordner bleiben liegen.
//   7. Ergebnis in abholung.json neben dem Skript und im Web-Ordner (öffentlich lesbar: nur Tag,
//      Zeiten, Zahlen, kurze Meldung, nie Pfade des Hostings oder Zugänge).
//
// Exit 0: alles gut oder nichts Neues. Exit 1 nur bei wiederholtem Fehler (3., dann jeder 12.
// Fehler in Folge), damit Plesk nicht alle 5 Minuten eine Mail schickt; beim selben Paket wird
// ab dann auch nur so oft neu geladen. Ein Paket, das die Prüfung nicht besteht, wird verworfen
// und nicht noch einmal versucht (Exit 1).
//
// Mit --live (Etappe 3) stellt jeder neue Stand danach die Verknüpfung politmap-live neben dem
// bisherigen Web-Ordner auf den neuen Versionsordner um; auf sie zeigt der Dokumentstamm (go_live).
//
// Aufruf: php website-abholen.php            Probemodus (Etappe 2)
//         php website-abholen.php --live     Abholen und umschalten (Etappe 3)
//         php website-abholen.php --status   nur den gespeicherten Stand zeigen

declare(strict_types=1);

const REPO = 'lasandola/politmap';
const API = 'https://api.github.com';
const TAG_PATTERN = '/^website-(\d{8}T\d{6}Z)$/';
// Wie RESERVED und PRIVATE in deploy/paket.py.
const RESERVED_PATTERN = '#^(\.well-known(/|$)|cgi-bin(/|$)|\.?pruefung\.json|\.politmap-|abholung\.json)#';
const PRIVATE_PATTERN = '#^redaktion/(ki-texte\.json$|quellen/)#';
const KEEP_VERSIONS = 3;
const MAX_MANIFEST = 5 * 1048576;
const MAX_ARCHIVE = 600 * 1048576;
const STATUS_FILE = 'abholung.json';
// Etappe 3: Verknüpfung neben dem bisherigen Web-Ordner, auf die der Dokumentstamm zeigt.
const LIVE_LINK = 'politmap-live';
// Alte Dateien in assets/ bleiben so lange erreichbar (offene Tabs), wie deploy/site.py.
const ASSET_KEEP_DAYS = 7;
const NEEDED_EXTENSIONS = ['curl', 'sodium', 'zlib'];
const CHUNK = 1048576;

// ---------------------------------------------------------------------------------------------
// HTTP: [Status, Text] oder mit $file [Status, ''] (Antwort in die Datei). Der Token geht nur an
// api.github.com; curl schickt eigene Authorization-Köpfe nach einer Weiterleitung auf einen
// anderen Server nicht mit.

function http_get(string $url, string $accept, string $token, ?string $file = null, int $max = MAX_MANIFEST): array
{
    $headers = ['Accept: ' . $accept, 'User-Agent: politmap-abholung', 'X-GitHub-Api-Version: 2022-11-28'];
    if ($token !== '' && str_starts_with($url, API . '/')) {
        $headers[] = 'Authorization: Bearer ' . $token;
    }
    $ch = curl_init($url);
    $opts = [
        CURLOPT_FOLLOWLOCATION => true,
        CURLOPT_MAXREDIRS => 3,
        CURLOPT_PROTOCOLS => CURLPROTO_HTTPS,
        CURLOPT_REDIR_PROTOCOLS => CURLPROTO_HTTPS,
        CURLOPT_CONNECTTIMEOUT => 20,
        CURLOPT_TIMEOUT => 600,
        CURLOPT_HTTPHEADER => $headers,
        CURLOPT_NOPROGRESS => false,
        CURLOPT_PROGRESSFUNCTION => fn ($c, $dlTotal, $dl) => $dl > $max ? 1 : 0,
    ];
    $fh = null;
    if ($file !== null) {
        $fh = fopen($file, 'wb');
        if ($fh === false) {
            return [0, ''];
        }
        $opts[CURLOPT_FILE] = $fh;
    } else {
        $opts[CURLOPT_RETURNTRANSFER] = true;
    }
    curl_setopt_array($ch, $opts);
    $body = curl_exec($ch);
    $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
    if ($fh !== null) {
        fclose($fh);
    }
    if ($body === false) {
        return [0, ''];
    }
    return [$code, $file === null ? (string) $body : ''];
}

// ---------------------------------------------------------------------------------------------
// Prüfungen

// Eigene Meldung: darf so in abholung.json stehen (nie Pfade des Hostings oder Zugänge). Fremde
// Fehlertexte (PHP, curl) erscheinen nur als «Unerwarteter Fehler (Klasse)».
class Meldung extends RuntimeException
{
}

// Paket besteht die Prüfung nicht: verwerfen und nie noch einmal versuchen.
final class Refused extends Meldung
{
}

function check_rel(string $rel): void
{
    $parts = explode('/', $rel);
    foreach ($parts as $p) {
        if ($p === '' || $p === '.' || $p === '..' || preg_match('/[\x00-\x1f\x7f\\\\]/', $p)) {
            throw new Refused('Pfad im Paket nicht erlaubt');
        }
    }
    if (str_starts_with($rel, '/') || preg_match(RESERVED_PATTERN, $rel)) {
        throw new Refused('Pfad im Paket gehört dem Hosting');
    }
}

function verify_manifest(string $bytes, string $sigB64, string $publicB64, string $tag): array
{
    $sig = base64_decode(trim($sigB64), true);
    $pub = base64_decode(trim($publicB64), true);
    if ($sig === false || $pub === false || strlen($pub) !== SODIUM_CRYPTO_SIGN_PUBLICKEYBYTES
        || strlen($sig) !== SODIUM_CRYPTO_SIGN_BYTES) {
        throw new Refused('Signatur oder Schlüssel unlesbar');
    }
    if (!sodium_crypto_sign_verify_detached($sig, $bytes, $pub)) {
        throw new Refused('Signatur ungültig');
    }
    $m = json_decode($bytes, true);
    if (!is_array($m) || ($m['format'] ?? null) !== 1 || ($m['tag'] ?? null) !== $tag
        || ($m['checks'] ?? null) !== 'passed' || !is_array($m['files'] ?? null)
        || !is_array($m['archive'] ?? null) || !is_string($m['archive']['sha256'] ?? null)
        || !is_int($m['archive']['size'] ?? null) || !is_int($m['run'] ?? null)) {
        throw new Refused('Verzeichnis unvollständig');
    }
    if (!isset($m['files']['index.html'])) {
        throw new Refused('index.html fehlt im Paket');
    }
    foreach ($m['files'] as $rel => $e) {
        check_rel((string) $rel);
        if (!is_array($e) || !is_int($e['size'] ?? null) || !is_string($e['sha256'] ?? null)) {
            throw new Refused('Eintrag im Verzeichnis unvollständig');
        }
    }
    foreach ($m['omitted'] ?? [] as $rel) {
        if (!is_string($rel) || !preg_match(PRIVATE_PATTERN, $rel)) {
            throw new Refused('Ausgelassene Datei unbekannt');
        }
        check_rel($rel);
    }
    return $m;
}

// Schreibt eine Datei unter $root, legt Ordner an. $rel ist geprüft (check_rel).
function put_file(string $root, string $rel, string $data): void
{
    $path = $root . '/' . $rel;
    ensure_dir(dirname($path));
    if (@file_put_contents($path, $data) !== strlen($data)) {
        throw new Meldung('Datei nicht schreibbar (Speicher voll?)');
    }
    @chmod($path, 0644);
}

function ensure_dir(string $dir): void
{
    if (!is_dir($dir) && !@mkdir($dir, 0755, true) && !is_dir($dir)) {
        throw new Meldung('Ordner nicht anlegbar');
    }
}

// Genau $n Bytes aus dem gzip-Strom, null am Ende des Stroms.
function read_exact($gz, int $n): ?string
{
    $buf = '';
    while (strlen($buf) < $n) {
        $part = gzread($gz, $n - strlen($buf));
        if ($part === false || $part === '') {
            return $buf === '' ? null : throw new Refused('Paket unvollständig');
        }
        $buf .= $part;
    }
    return $buf;
}

// Dateien, die im vorherigen Versionsordner gleich sind (Pfad, Grösse und SHA-256 laut dessen
// Verzeichnis): Name => Pfad der alten Datei. Diese werden hart verknüpft statt neu geschrieben.
function unchanged_files(array $files, ?string $prevDir, array $prevFiles): array
{
    $out = [];
    if ($prevDir === null) {
        return $out;
    }
    foreach ($files as $rel => $e) {
        $p = $prevFiles[$rel] ?? null;
        $src = $prevDir . '/' . $rel;
        if (is_array($p) && ($p['sha256'] ?? null) === $e['sha256'] && ($p['size'] ?? null) === $e['size']
            && is_file($src) && !is_link($src) && filesize($src) === $e['size']) {
            $out[$rel] = $src;
        }
    }
    return $out;
}

// Liest das Archiv als Strom (gzip, GNU-Tar, ohne PharData und ohne temporäre Kopie) und schreibt
// nur die Dateien aus dem Verzeichnis, jede gegen ihre Prüfsumme. Andere Einträge, Ordner und
// Verknüpfungen im Archiv werden übersprungen, nie entpackt. Gibt [Dateien, davon verknüpft].
function unpack_files(string $archive, array $files, string $target, array $unchanged): array
{
    $todo = $files;
    $linked = 0;
    foreach ($unchanged as $rel => $src) {
        ensure_dir(dirname($target . '/' . $rel));
        if (@link($src, $target . '/' . $rel)) {
            unset($todo[$rel]);
            $linked++;
        }
    }
    if ($todo !== []) {
        $gz = @gzopen($archive, 'rb');
        if ($gz === false) {
            throw new Meldung('Paket nicht lesbar');
        }
        try {
            $long = null;
            while (($h = read_exact($gz, 512)) !== null && trim($h, "\0") !== '') {
                $sizeField = trim(substr($h, 124, 12), " \0");
                if (!preg_match('/^[0-7]{1,12}$/', $sizeField)) {
                    throw new Refused('Kopf im Archiv unlesbar');
                }
                $size = (int) octdec($sizeField);
                if ($size > MAX_ARCHIVE * 4) {
                    throw new Refused('Eintrag im Archiv zu gross');
                }
                $type = $h[156];
                $name = rtrim(substr($h, 0, 100), "\0");
                if (substr($h, 257, 6) === "ustar\0" && ($prefix = rtrim(substr($h, 345, 155), "\0")) !== '') {
                    $name = $prefix . '/' . $name;
                }
                if ($long !== null) {
                    $name = $long;
                    $long = null;
                }
                $padded = intdiv($size + 511, 512) * 512;
                if ($type === 'L') {
                    if ($size > 4096) {
                        throw new Refused('Langer Name im Archiv zu lang');
                    }
                    $long = rtrim((string) read_exact($gz, $padded), "\0");
                    continue;
                }
                if (($type === '0' || $type === "\0") && isset($todo[$name])) {
                    write_entry($gz, $size, $padded, $todo[$name], $target . '/' . $name);
                    unset($todo[$name]);
                    continue;
                }
                for ($left = $padded; $left > 0; $left -= CHUNK) {
                    read_exact($gz, min(CHUNK, $left));
                }
            }
        } finally {
            gzclose($gz);
        }
        if ($todo !== []) {
            throw new Refused('Datei fehlt im Archiv');
        }
    }
    return [count($files), $linked];
}

function write_entry($gz, int $size, int $padded, array $e, string $path): void
{
    if ($size !== $e['size']) {
        throw new Refused('Prüfsumme einer Datei falsch');
    }
    ensure_dir(dirname($path));
    $out = @fopen($path, 'xb');
    if ($out === false) {
        throw new Meldung('Datei nicht schreibbar');
    }
    $ctx = hash_init('sha256');
    try {
        for ($left = $size; $left > 0;) {
            $part = read_exact($gz, min(CHUNK, $left)) ?? throw new Refused('Paket unvollständig');
            hash_update($ctx, $part);
            if (fwrite($out, $part) !== strlen($part)) {
                throw new Meldung('Datei nicht schreibbar (Speicher voll?)');
            }
            $left -= strlen($part);
        }
        if ($padded > $size) {
            read_exact($gz, $padded - $size);
        }
    } finally {
        fclose($out);
    }
    if (hash_final($ctx) !== $e['sha256']) {
        throw new Refused('Prüfsumme einer Datei falsch');
    }
    @chmod($path, 0644);
}

// ---------------------------------------------------------------------------------------------
// Zip lesen ohne die Erweiterung zip (wie zip_entry in deploy/redaktion/lib.php, aber aus der
// Datei statt aus dem Speicher). Gibt Name => Inhalt für die gewünschten Namen zurück.

function zip_entries(string $file, array $wanted, int $max = 64 * 1048576): array
{
    $fh = fopen($file, 'rb');
    if ($fh === false) {
        return [];
    }
    $size = (int) filesize($file);
    if ($size < 22) {
        fclose($fh);
        return [];
    }
    $tail = min($size, 22 + 65535);
    fseek($fh, $size - $tail);
    $buf = (string) fread($fh, $tail);
    $eocd = strrpos($buf, "PK\x05\x06");
    if ($eocd === false || $eocd + 22 > strlen($buf)) {
        fclose($fh);
        return [];
    }
    $end = unpack('vcount/Vsize/Voffset', substr($buf, $eocd + 10, 10));
    if ($end['size'] === 0 || $end['size'] > 16 * 1048576 || $end['offset'] + $end['size'] > $size) {
        fclose($fh);
        return [];
    }
    fseek($fh, $end['offset']);
    $cd = (string) fread($fh, $end['size']);
    $want = array_flip($wanted);
    $out = [];
    $pos = 0;
    for ($i = 0; $i < $end['count'] && $pos + 46 <= strlen($cd); $i++) {
        if (substr($cd, $pos, 4) !== "PK\x01\x02") {
            break;
        }
        $e = unpack('vmethod/vtime/vdate/Vcrc/Vcsize/Vusize/vnlen/vxlen/vclen/vdisk/vint/Vext/Vlocal', substr($cd, $pos + 10, 36));
        $name = substr($cd, $pos + 46, $e['nlen']);
        $pos += 46 + $e['nlen'] + $e['xlen'] + $e['clen'];
        if (!isset($want[$name]) || $e['usize'] > $max || $e['csize'] > $max) {
            continue;
        }
        fseek($fh, $e['local']);
        $local = (string) fread($fh, 30);
        if (strlen($local) !== 30 || substr($local, 0, 4) !== "PK\x03\x04") {
            continue;
        }
        $h = unpack('vnlen/vxlen', substr($local, 26, 4));
        fseek($fh, $e['local'] + 30 + $h['nlen'] + $h['xlen']);
        $data = $e['csize'] > 0 ? (string) fread($fh, $e['csize']) : '';
        $text = match ($e['method']) {
            0 => $data,
            8 => @gzinflate($data, max($e['usize'], 1)),
            default => false,
        };
        if (is_string($text) && strlen($text) === $e['usize'] && (crc32($text) & 0xFFFFFFFF) === $e['crc']) {
            $out[$name] = $text;
        }
    }
    fclose($fh);
    return $out;
}

// ---------------------------------------------------------------------------------------------
// Ablauf

function newest_release(callable $http, string $token): ?array
{
    $best = null;
    for ($page = 1; $page <= 10; $page++) {
        [$code, $body] = $http(API . '/repos/' . REPO . '/releases?per_page=100&page=' . $page, 'application/vnd.github+json', $token);
        if ($code !== 200) {
            throw new Meldung('Liste der Releases nicht lesbar (HTTP ' . $code . ')');
        }
        $list = json_decode($body, true);
        if (!is_array($list) || $list === []) {
            break;
        }
        foreach ($list as $r) {
            $tag = (string) ($r['tag_name'] ?? '');
            if (!($r['draft'] ?? false) && preg_match(TAG_PATTERN, $tag) && ($best === null || strcmp($tag, $best['tag_name']) > 0)) {
                $best = $r;
            }
        }
    }
    return $best;
}

function asset_url(array $release, string $name): string
{
    foreach ($release['assets'] ?? [] as $a) {
        if (($a['name'] ?? '') === $name && is_string($a['url'] ?? null) && str_starts_with($a['url'], API . '/')) {
            return $a['url'];
        }
    }
    throw new Meldung($name . ' fehlt im Release');
}

// Dateien der Redaktion aus dem Artefakt «website» des Laufs. Gibt Anzahl oder null zurück.
function fetch_private(callable $http, string $token, int $run, array $omitted, string $target, string $work): ?int
{
    if ($omitted === []) {
        return 0;
    }
    [$code, $body] = $http(API . '/repos/' . REPO . '/actions/runs/' . $run . '/artifacts?name=website&per_page=10', 'application/vnd.github+json', $token);
    $list = $code === 200 ? json_decode($body, true) : null;
    $url = null;
    foreach (is_array($list) ? ($list['artifacts'] ?? []) : [] as $a) {
        if (!($a['expired'] ?? true) && is_string($a['archive_download_url'] ?? null) && str_starts_with($a['archive_download_url'], API . '/')) {
            $url = $a['archive_download_url'];
            break;
        }
    }
    if ($url === null) {
        return null;
    }
    $zip = $work . '/artefakt.zip';
    [$code] = $http($url, 'application/vnd.github+json', $token, $zip, MAX_ARCHIVE);
    $files = $code === 200 ? zip_entries($zip, $omitted) : [];
    @unlink($zip);
    if (count($files) !== count($omitted)) {
        return null;
    }
    foreach ($files as $rel => $data) {
        put_file($target, $rel, $data);
    }
    return count($files);
}

// Vergleich mit der Website (Probemodus): gleich, anders, fehlt; höchstens 5 Pfade als Beispiel.
function compare_live(string $site, array $files): array
{
    $r = ['same' => 0, 'different' => 0, 'missing' => 0, 'examples' => []];
    foreach ($files as $rel => $e) {
        $path = $site . '/' . $rel;
        if (!is_file($path)) {
            $r['missing']++;
            $kind = 'fehlt';
        } elseif (filesize($path) === $e['size'] && hash_file('sha256', $path) === $e['sha256']) {
            $r['same']++;
            continue;
        } else {
            $r['different']++;
            $kind = 'anders';
        }
        if (count($r['examples']) < 5) {
            $r['examples'][] = $kind . ': ' . $rel;
        }
    }
    return $r;
}

function rm_tree(string $path): void
{
    if (is_link($path) || is_file($path)) {
        @unlink($path);
        return;
    }
    foreach (is_dir($path) ? (scandir($path) ?: []) : [] as $entry) {
        if ($entry !== '.' && $entry !== '..') {
            rm_tree($path . '/' . $entry);
        }
    }
    @rmdir($path);
}

// Ordner website-<UTC> mit Verzeichnis <Tag>.manifest.json daneben; die neusten KEEP_VERSIONS
// bleiben. Unfertige .neu-… und .arbeit-… (abgebrochener Durchgang) kommen immer weg.
function prune_versions(string $versions, array $keep = []): void
{
    $names = [];
    foreach (scandir($versions) ?: [] as $entry) {
        if (preg_match(TAG_PATTERN, $entry) && is_dir($versions . '/' . $entry) && !is_link($versions . '/' . $entry)) {
            $names[] = $entry;
        } elseif (str_starts_with($entry, '.neu-') || str_starts_with($entry, '.arbeit-')) {
            rm_tree($versions . '/' . $entry);
        } elseif (preg_match('/^(website-\d{8}T\d{6}Z)\.manifest\.json$/', $entry, $m) && !is_dir($versions . '/' . $m[1])) {
            @unlink($versions . '/' . $entry);
        }
    }
    rsort($names);
    foreach (array_slice($names, KEEP_VERSIONS) as $old) {
        if (!in_array($old, $keep, true)) {
            rm_tree($versions . '/' . $old);
            @unlink($versions . '/' . $old . '.manifest.json');
        }
    }
}

// Neuster fertiger Versionsordner ausser $tag, mit seinem Verzeichnis: [Ordner, Dateien].
function previous_version(string $versions, string $tag): array
{
    $names = [];
    foreach (scandir($versions) ?: [] as $entry) {
        if ($entry !== $tag && preg_match(TAG_PATTERN, $entry) && is_dir($versions . '/' . $entry)
            && is_file($versions . '/' . $entry . '.manifest.json')) {
            $names[] = $entry;
        }
    }
    rsort($names);
    foreach ($names as $name) {
        $m = json_decode((string) @file_get_contents($versions . '/' . $name . '.manifest.json'), true);
        if (is_array($m['files'] ?? null)) {
            return [$versions . '/' . $name, $m['files']];
        }
    }
    return [null, []];
}

// ---------------------------------------------------------------------------------------------
// Etappe 3: Umschalten

function live_link(?string $site): string
{
    return dirname((string) $site) . '/' . LIVE_LINK;
}

// Tag des Versionsordners, auf den die Verknüpfung zeigt, sonst null.
function live_tag(string $link): ?string
{
    $target = is_link($link) ? @readlink($link) : false;
    $name = is_string($target) ? basename($target) : '';
    return preg_match(TAG_PATTERN, $name) ? $name : null;
}

// Zeilen «<Unix-Zeit> <Name>»; unlesbare Zeilen werden übergangen.
function read_seen(string $file): array
{
    $seen = [];
    foreach (is_file($file) ? (file($file, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) ?: []) : [] as $line) {
        if (preg_match('/^(\d+) ([A-Za-z0-9._-]+)$/', trim($line), $mm)) {
            $seen[$mm[2]] = max((int) $mm[1], $seen[$mm[2]] ?? 0);
        }
    }
    return $seen;
}

// Hart verknüpfen, sonst kopieren.
function link_or_copy(string $src, string $dst): bool
{
    ensure_dir(dirname($dst));
    return @link($src, $dst) || @copy($src, $dst);
}

// Macht den Versionsordner fertig und stellt die Verknüpfung des Dokumentstamms in einem Schritt
// um (neue Verknüpfung anlegen, dann über die alte umbenennen):
// - Dateien der Redaktion, die das Artefakt nicht (mehr) hatte, vom bisherigen Stand,
// - Dateien in assets/ des bisherigen Stands der letzten ASSET_KEEP_DAYS (offene Tabs),
// - pruefung.json und .well-known/ als Verknüpfung in den bisherigen Web-Ordner (dort schreiben
//   der Auslöser und Plesk weiter),
// - redaktion-daten neben dem Versionsordner (die Redaktion sucht es mit dirname(__DIR__, 2)).
// Bisheriger Stand: der aktive Versionsordner, beim ersten Umschalten der bisherige Web-Ordner.
function go_live(string $versions, string $tag, array $m, array $cfg, array &$status): void
{
    $site = (string) $cfg['site'];
    $final = $versions . '/' . $tag;
    $link = live_link($site);
    $old = live_tag($link);
    $from = $old !== null && is_dir($versions . '/' . $old) ? $versions . '/' . $old : $site;
    $kept = 0;
    foreach ($m['omitted'] ?? [] as $rel) {
        $src = $from . '/' . $rel;
        if (!is_file($final . '/' . $rel) && is_file($src) && !is_link($src)) {
            ensure_dir(dirname($final . '/' . $rel));
            $ok = $from === $site ? @copy($src, $final . '/' . $rel) : link_or_copy($src, $final . '/' . $rel);
            if (!$ok) {
                throw new Meldung('Datei der Redaktion nicht übernehmbar');
            }
            $kept++;
        }
    }
    // Alte Dateien in assets/: wann eine Datei zuletzt zu einem aktiven Stand gehörte, steht wie
    // in .politmap-assets (deploy/site.py, prune_assets) in versionen/assets-gesehen, Zeilen
    // «<Unix-Zeit> <Name>»; beim ersten Umschalten gilt .politmap-assets des Web-Ordners.
    $now = $cfg['now']->getTimestamp();
    $index = $versions . '/assets-gesehen';
    $seen = read_seen(is_file($index) ? $index : $site . '/.politmap-assets');
    $oldFiles = [];
    if ($old !== null) {
        $om = json_decode((string) @file_get_contents($versions . '/' . $old . '.manifest.json'), true);
        $oldFiles = is_array($om['files'] ?? null) ? $om['files'] : [];
    }
    foreach (is_dir($from . '/assets') ? (scandir($from . '/assets') ?: []) : [] as $name) {
        if ($name[0] === '.' || !is_file($from . '/assets/' . $name)) {
            continue;
        }
        // Zum bisherigen Stand gehörte sie bis jetzt; ohne Eintrag zählt sie ab jetzt.
        if (isset($oldFiles['assets/' . $name]) || !isset($seen[$name])) {
            $seen[$name] = $now;
        }
    }
    foreach ($m['files'] as $rel => $e) {
        if (str_starts_with($rel, 'assets/') && substr_count($rel, '/') === 1) {
            $seen[substr($rel, 7)] = $now;
        }
    }
    $limit = $now - ASSET_KEEP_DAYS * 86400;
    $lines = '';
    foreach ($seen as $name => $at) {
        if ($at < $limit) {
            continue;
        }
        $lines .= $at . ' ' . $name . "\n";
        $src = $from . '/assets/' . $name;
        $dst = $final . '/assets/' . $name;
        if (is_file($src) && !is_link($src) && !file_exists($dst)) {
            // Aus dem Web-Ordner kopieren: FTP überschreibt dort Dateien an Ort und Stelle.
            if ($from === $site) {
                ensure_dir(dirname($dst));
                @copy($src, $dst);
            } else {
                link_or_copy($src, $dst);
            }
        }
    }
    if (@file_put_contents($index . '.tmp', $lines) === strlen($lines)) {
        @rename($index . '.tmp', $index);
    }
    ensure_dir($site . '/.well-known');
    foreach (['pruefung.json', '.well-known'] as $name) {
        $dst = $final . '/' . $name;
        if (!is_link($dst) && !file_exists($dst) && !@symlink($site . '/' . $name, $dst)) {
            throw new Meldung('Verknüpfung ' . $name . ' nicht anlegbar');
        }
    }
    $data = dirname($site) . '/redaktion-daten';
    $dataLink = $versions . '/redaktion-daten';
    if (is_dir($data) && !is_link($dataLink) && !file_exists($dataLink) && !@symlink($data, $dataLink)) {
        throw new Meldung('Verknüpfung redaktion-daten nicht anlegbar');
    }
    if (file_exists($link) && !is_link($link)) {
        throw new Meldung(LIVE_LINK . ' ist ein Ordner, keine Verknüpfung');
    }
    $tmp = $link . '.neu';
    @unlink($tmp);
    if (!@symlink($final, $tmp) || !@rename($tmp, $link)) {
        @unlink($tmp);
        throw new Meldung('Umschalten nicht möglich');
    }
    $status['live'] = $tag;
    $status['result'] = 'umgeschaltet';
    $status['message'] = 'Live: ' . $tag . ' aktiv' . ($old !== null ? ' (vorher ' . $old . ')' : ' (vorher Web-Ordner)')
        . ($kept > 0 ? ', ' . $kept . ' Dateien der Redaktion übernommen' : '');
    if ($kept > 0 && $status['redaktion'] !== 'geholt') {
        $status['redaktion'] = 'übernommen';
    }
}

function write_json(string $file, array $data): void
{
    $text = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "\n";
    $tmp = $file . '.tmp';
    if (@file_put_contents($tmp, $text) === strlen($text)) {
        @chmod($tmp, 0644);
        @rename($tmp, $file);
    } else {
        @unlink($tmp);
    }
}

// Ein Durchgang. $cfg: dir (Ordner des Skripts), site (Web-Ordner), now (DateTimeImmutable).
// Gibt [Exit-Code, Status] zurück.
function run(array $cfg, callable $http): array
{
    $dir = $cfg['dir'];
    $stateFile = $dir . '/' . STATUS_FILE;
    $prev = is_file($stateFile) ? (json_decode((string) file_get_contents($stateFile), true) ?: []) : [];
    $status = [
        'format' => 1,
        'mode' => $cfg['live'] ? 'live' : 'probe',
        'live' => $cfg['site'] !== null ? live_tag(live_link($cfg['site'])) : null,
        'checkedAt' => $cfg['now']->format(DATE_ATOM),
        'tag' => $prev['tag'] ?? null,
        'ok' => true,
        'result' => 'unverändert',
        'message' => '',
        'compare' => $prev['compare'] ?? null,
        'redaktion' => $prev['redaktion'] ?? null,
        'linked' => $prev['linked'] ?? null,
        'failures' => 0,
        'failedTag' => null,
        'refusedTag' => $prev['refusedTag'] ?? null,
        'lastOkAt' => $prev['lastOkAt'] ?? null,
    ];
    $work = null;
    $tag = null;
    try {
        foreach (NEEDED_EXTENSIONS as $ext) {
            if (!extension_loaded($ext)) {
                throw new Meldung('PHP-Erweiterung ' . $ext . ' fehlt');
            }
        }
        $token = trim((string) @file_get_contents($dir . '/.zeitplan-token'));
        $public = trim((string) @file_get_contents($dir . '/.website-public-key'));
        $pub = base64_decode($public, true);
        if ($pub === false || strlen($pub) !== SODIUM_CRYPTO_SIGN_PUBLICKEYBYTES) {
            throw new Meldung('Öffentlicher Schlüssel fehlt oder unlesbar (website-schluessel.php)');
        }
        if ($cfg['site'] === null || !is_dir($cfg['site'])) {
            throw new Meldung('Web-Ordner nicht gesetzt oder fehlt');
        }
        $versions = $dir . '/versionen';
        ensure_dir($versions);
        $link = live_link($cfg['site']);
        $keep = array_values(array_filter([$prev['tag'] ?? null, live_tag($link)]));
        prune_versions($versions, $keep);
        $release = newest_release($http, $token);
        if ($release === null) {
            $status['message'] = 'Noch kein Paket';
            return [0, $status];
        }
        $tag = $release['tag_name'];
        $GLOBALS['abholung_tag'] = $tag;
        // Aktiver Stand (auch wenn abholung.json fehlte): nie neu laden, nie löschen.
        if (($tag === ($prev['tag'] ?? null) || $tag === live_tag($link)) && is_dir($versions . '/' . $tag)) {
            $status['tag'] = $tag;
            $status['lastOkAt'] = $cfg['now']->format(DATE_ATOM);
            if ($cfg['live'] && live_tag($link) !== $tag) {
                // Erster Durchgang mit --live oder Umschalten scheiterte: jetzt nachholen.
                $m = json_decode((string) @file_get_contents($versions . '/' . $tag . '.manifest.json'), true);
                if (!is_array($m)) {
                    throw new Meldung('Verzeichnis des Versionsordners fehlt');
                }
                go_live($versions, $tag, $m, $cfg, $status);
            }
            return [0, $status];
        }
        if ($tag === ($prev['refusedTag'] ?? null)) {
            $status['result'] = 'verworfen';
            $status['ok'] = false;
            $status['message'] = 'Paket ' . $tag . ' wurde schon verworfen, warte auf ein neues';
            return [0, $status];
        }
        // Bleibender Fehler beim selben Paket: nach dem 3. Versuch nur noch jeden 12. Durchgang
        // (etwa stündlich) neu laden, statt alle 5 Minuten rund 80 MB.
        $n = (int) ($prev['failures'] ?? 0) + 1;
        if ($tag === ($prev['failedTag'] ?? null) && $n > 3 && $n % 12 !== 0) {
            $status['ok'] = false;
            $status['result'] = 'fehler';
            $status['failures'] = $n;
            $status['failedTag'] = $tag;
            $status['message'] = (string) ($prev['message'] ?? '');
            return [0, $status];
        }
        $work = $versions . '/.arbeit-' . $tag;
        rm_tree($work);
        if (!@mkdir($work, 0700)) {
            throw new Meldung('Arbeitsordner nicht anlegbar');
        }
        [$c1, $manifestBytes] = $http(asset_url($release, 'manifest.json'), 'application/octet-stream', $token);
        [$c2, $sig] = $http(asset_url($release, 'manifest.sig'), 'application/octet-stream', $token);
        if ($c1 !== 200 || $c2 !== 200) {
            throw new Meldung('Verzeichnis nicht ladbar (HTTP ' . $c1 . '/' . $c2 . ')');
        }
        $m = verify_manifest($manifestBytes, $sig, $public, $tag);
        if ($m['archive']['size'] > MAX_ARCHIVE) {
            throw new Refused('Paket zu gross');
        }
        [$prevDir, $prevFiles] = previous_version($versions, $tag);
        $unchanged = unchanged_files($m['files'], $prevDir, $prevFiles);
        $needed = $m['archive']['size'] + 20 * 1048576;
        foreach ($m['files'] as $rel => $e) {
            $needed += isset($unchanged[$rel]) ? 0 : $e['size'];
        }
        $free = @disk_free_space($versions);
        if (is_float($free) && $free < $needed) {
            throw new Meldung('Zu wenig Speicherplatz (' . (int) ceil($needed / 1048576) . ' MB nötig)');
        }
        $archive = $work . '/website.tar.gz';
        [$c3] = $http(asset_url($release, 'website.tar.gz'), 'application/octet-stream', $token, $archive, MAX_ARCHIVE);
        if ($c3 !== 200) {
            throw new Meldung('Paket nicht ladbar (HTTP ' . $c3 . ')');
        }
        if (filesize($archive) !== $m['archive']['size'] || hash_file('sha256', $archive) !== $m['archive']['sha256']) {
            throw new Refused('Prüfsumme des Pakets falsch');
        }
        $target = $versions . '/.neu-' . $tag;
        rm_tree($target);
        ensure_dir($target);
        [$count, $linked] = unpack_files($archive, $m['files'], $target, $unchanged);
        @unlink($archive);
        $private = fetch_private($http, $token, (int) ($m['privateRun'] ?? $m['run']), $m['omitted'] ?? [], $target, $work);
        $final = $versions . '/' . $tag;
        rm_tree($final);
        if (@file_put_contents($versions . '/' . $tag . '.manifest.json', $manifestBytes) !== strlen($manifestBytes)
            || !@rename($target, $final)) {
            throw new Meldung('Versionsordner nicht ablegbar');
        }
        $cmp = $cfg['live'] ? null : compare_live($cfg['site'], $m['files']);
        $status['tag'] = $tag;
        $status['result'] = 'neu';
        $status['compare'] = $cmp;
        $status['redaktion'] = $private === null ? 'nicht verfügbar' : ($private === 0 ? 'keine' : 'geholt');
        $status['linked'] = $linked;
        $status['message'] = 'Probe: ' . $count . ' Dateien geprüft und abgelegt (' . $linked
            . ' unverändert verknüpft), nichts umgeschaltet';
        $status['lastOkAt'] = $cfg['now']->format(DATE_ATOM);
        if ($cfg['live']) {
            go_live($versions, $tag, $m, $cfg, $status);
        }
        prune_versions($versions, array_values(array_filter([$tag, live_tag($link)])));
        return [0, $status];
    } catch (Refused $e) {
        // Paket besteht die Prüfung nicht: verwerfen, nie wieder versuchen, sofort melden.
        $status['ok'] = false;
        $status['result'] = 'verworfen';
        $status['refusedTag'] = $tag;
        $status['message'] = $e->getMessage();
        return [1, $status];
    } catch (Throwable $e) {
        $n = (int) ($prev['failures'] ?? 0) + 1;
        $status['ok'] = false;
        $status['result'] = 'fehler';
        $status['failures'] = $n;
        $status['failedTag'] = $tag;
        $status['message'] = $e instanceof Meldung ? $e->getMessage() : 'Unerwarteter Fehler (' . get_class($e) . ')';
        return [mail_due($n) ? 1 : 0, $status];
    } finally {
        if ($work !== null) {
            rm_tree($work);
        }
    }
}

// Plesk schickt bei Exit 1 eine Mail: beim 3. Fehler in Folge, danach bei jedem 12. (stündlich).
function mail_due(int $n): bool
{
    return $n === 3 || ($n > 3 && $n % 12 === 0);
}

function site_dir(string $dir): ?string
{
    $site = getenv('POLITMAP_SITE_DIR');
    if (!is_string($site) || trim($site) === '') {
        $lines = @file($dir . '/.politmap-site-dir', FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
        $site = is_array($lines) && $lines !== [] ? $lines[0] : '';
    }
    $site = rtrim(trim($site), '/');
    return $site === '' ? null : $site;
}

// Stand neben dem Skript und öffentlich im Web-Ordner (ohne Zähler und Tags der Fehlversuche).
function save_status(string $dir, ?string $site, array $status): void
{
    write_json($dir . '/' . STATUS_FILE, $status);
    if ($site !== null && is_dir($site)) {
        unset($status['failures'], $status['failedTag'], $status['refusedTag']);
        write_json($site . '/' . STATUS_FILE, $status);
        if (live_tag(live_link($site)) !== null) {
            write_json(live_link($site) . '/' . STATUS_FILE, $status);
        }
    }
}

function main(array $argv, string $dir, callable $http): int
{
    if (PHP_SAPI !== 'cli') {
        http_response_code(404);
        return 1;
    }
    if (in_array('--status', $argv, true)) {
        echo (string) @file_get_contents($dir . '/' . STATUS_FILE);
        return 0;
    }
    $lock = fopen($dir . '/.abholung.lock', 'c');
    if ($lock === false || !flock($lock, LOCK_EX | LOCK_NB)) {
        echo "Ein anderer Durchgang läuft noch.\n";
        return 0;
    }
    $site = site_dir($dir);
    $now = new DateTimeImmutable('now', new DateTimeZone('Europe/Zurich'));
    $done = false;
    // Abbruch durch PHP selbst (Speicher, Laufzeit): als Fehler zählen, gleicher Mailrhythmus.
    register_shutdown_function(function () use (&$done, $dir, $site, $now): void {
        $err = error_get_last();
        if ($done || $err === null || !in_array($err['type'], [E_ERROR, E_CORE_ERROR, E_COMPILE_ERROR], true)) {
            return;
        }
        $prev = json_decode((string) @file_get_contents($dir . '/' . STATUS_FILE), true) ?: [];
        $n = (int) ($prev['failures'] ?? 0) + 1;
        save_status($dir, $site, array_merge($prev, [
            'checkedAt' => $now->format(DATE_ATOM),
            'ok' => false,
            'result' => 'fehler',
            'failures' => $n,
            'failedTag' => $GLOBALS['abholung_tag'] ?? null,
            'message' => 'Abbruch durch PHP (Speicher oder Laufzeit)',
        ]));
        exit(mail_due($n) ? 1 : 0);
    });
    $live = in_array('--live', $argv, true);
    [$code, $status] = run(['dir' => $dir, 'site' => $site, 'now' => $now, 'live' => $live], $http);
    $done = true;
    save_status($dir, $site, $status);
    echo $status['result'] . ': ' . ($status['message'] !== '' ? $status['message'] : ($status['tag'] ?? '-')) . "\n";
    if (is_array($status['compare'] ?? null) && $status['result'] === 'neu') {
        $c = $status['compare'];
        echo "Vergleich mit der Website: {$c['same']} gleich, {$c['different']} anders, {$c['missing']} fehlen\n";
        foreach ($c['examples'] as $line) {
            echo '  ' . $line . "\n";
        }
    }
    if (in_array($status['result'], ['neu', 'umgeschaltet'], true)) {
        echo 'Redaktion: ' . $status['redaktion'] . "\n";
        echo 'Unverändert verknüpft: ' . ($status['linked'] ?? 0) . "\n";
    }
    flock($lock, LOCK_UN);
    return $code;
}

// Der Test lädt nur die Funktionen (Konstante vor dem require).
if (!defined('WEBSITE_ABHOLEN_TEST')) {
    exit(main($argv ?? [], __DIR__, fn (string $url, string $accept, string $token, ?string $file = null, int $max = MAX_MANIFEST) => http_get($url, $accept, $token, $file, $max)));
}
