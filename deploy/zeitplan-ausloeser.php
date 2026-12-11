<?php
// Auslöser für den Datenabruf, als geplante Aufgabe auf dem Hosting (Plesk, Metanet).
//
// GitHub verwirft geplante Läufe unter Last ohne Meldung (7.12.2026 fiel 13:30 aus). Darum
// startet dieses Skript den Workflow zeitplan.yml zusätzlich über die GitHub-API
// (workflow_dispatch) mit der Zürcher Uhrzeit als `slot` (Entscheid 7.12.2026). Ob
// eine Session läuft und was abgerufen wird, entscheidet weiter `monitor due` auf GitHub.
//
// Einrichtung (Details: docs/architektur.md, Abschnitt Zeitplan):
// - Datei ausserhalb von httpdocs ablegen, z. B. im Home-Ordner unter zeitplan/.
// - Daneben die Datei .zeitplan-token mit einem Fine-grained Token von GitHub ablegen
//   (nur Repo lasandola/politmap, Berechtigung «Actions: Read and write»), Rechte 600.
// - Geplante Aufgabe in Plesk: «PHP-Skript ausführen», alle 15 Minuten (*/15 * * * *),
//   Benachrichtigung nur bei Fehlern. Die Zeitzone des Servers spielt keine Rolle.
// - Probe ohne Start (prüft Token, Rechte, Verbindung): php zeitplan-ausloeser.php --probe
//
// Das Skript startet nur in den ersten 15 Minuten nach einer der Uhrzeiten unten. Die Liste
// muss zu config/schedule.yaml passen (Sessionszeiten und Wochenlauf; ein Test prüft das).

const SLOTS = ['07:00', '13:30', '20:30'];
const WINDOW_MINUTES = 15;
const REPO = 'lasandola/politmap';
const WORKFLOW = 'zeitplan.yml';

$probe = in_array('--probe', $argv ?? [], true);
$now = new DateTimeImmutable('now', new DateTimeZone('Europe/Zurich'));

function github(string $method, string $path, string $token, ?string $body = null): array
{
    $headers = [
        'Accept: application/vnd.github+json',
        'Authorization: Bearer ' . $token,
        'X-GitHub-Api-Version: 2022-11-28',
        'User-Agent: concordantia-zeitplan',
    ];
    if ($body !== null) {
        $headers[] = 'Content-Type: application/json';
    }
    $context = stream_context_create(['http' => [
        'method' => $method,
        'header' => implode("\r\n", $headers),
        'content' => $body ?? '',
        'ignore_errors' => true,
        'timeout' => 30,
    ]]);
    $response = @file_get_contents('https://api.github.com/repos/' . REPO . $path, false, $context);
    // Ab PHP 8.5 ist $http_response_header veraltet (Supervision BM3).
    $lines = function_exists('http_get_last_response_headers')
        ? (http_get_last_response_headers() ?? [])
        : ($http_response_header ?? []);
    return [$lines[0] ?? 'keine Antwort', (string) $response];
}

function read_token(): string
{
    $token = trim((string) @file_get_contents(__DIR__ . '/.zeitplan-token'));
    if ($token === '') {
        fwrite(STDERR, 'Token fehlt: ' . __DIR__ . "/.zeitplan-token\n");
        exit(2);
    }
    return $token;
}

// Probe (Supervision BM1): unabhängig von der Uhrzeit Token, Rechte und Verbindung lesend
// prüfen. Startet nichts.
if ($probe) {
    [$status, $response] = github('GET', '/actions/workflows/' . WORKFLOW, read_token());
    if (!preg_match('#^HTTP/\S+ 200#', $status)) {
        fwrite(STDERR, "Probe fehlgeschlagen: $status " . substr($response, 0, 300) . "\n");
        exit(1);
    }
    $state = json_decode($response, true)['state'] ?? '?';
    echo "Probe ok: Token gültig, Workflow " . WORKFLOW . " ($state) erreichbar. Jetzt "
        . $now->format('H:i') . ' Zürich, Starts um ' . implode(', ', SLOTS) . ". Nichts gestartet.\n";
    exit(0);
}

$slot = null;
foreach (SLOTS as $candidate) {
    $start = DateTimeImmutable::createFromFormat('Y-m-d H:i', $now->format('Y-m-d') . ' ' . $candidate, $now->getTimezone());
    $minutes = ($now->getTimestamp() - $start->getTimestamp()) / 60;
    if ($minutes >= 0 && $minutes < WINDOW_MINUTES) {
        $slot = $candidate;
    }
}

if ($slot === null) {
    exit(0);
}

$body = json_encode(['ref' => 'main', 'inputs' => ['slot' => $slot, 'publish' => true]]);
[$status, $response] = github('POST', '/actions/workflows/' . WORKFLOW . '/dispatches', read_token(), $body);
if (!preg_match('#^HTTP/\S+ 2\d\d#', $status)) {
    // Nie den Token ausgeben, nur Status und Antwort von GitHub.
    fwrite(STDERR, "Start $slot fehlgeschlagen: $status " . substr($response, 0, 500) . "\n");
    exit(1);
}
echo "Abruf $slot gestartet ($status)\n";
