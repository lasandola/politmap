<?php
// Auslöser für den Datenabruf, als geplante Aufgabe auf dem Hosting (Plesk, Metanet).
//
// GitHub verwirft geplante Läufe unter Last ohne Meldung (7.12.2026 fiel 13:30 aus). Darum
// startet dieses Skript den Workflow zeitplan.yml zusätzlich über die GitHub-API
// (workflow_dispatch) mit der Zürcher Uhrzeit als `slot` (Entscheid 7.12.2026). Ob
// eine Session läuft und was abgerufen wird, entscheidet weiter `monitor due` auf GitHub.
//
// Dazu an Sessionstagen alle 15 Minuten die Vorabfrage (Workflow «Prüfen», pruefen.yml,
// Entscheid 16.12.2026): Ist kein fester Termin fällig, liest das Skript data/abruf.json der
// Website (laufende Sessionen, letzte Abstimmung, Fenster und Takt aus config/schedule.yaml)
// und startet pruefen.yml, wenn ein Prüftermin fällig ist. Fehlt die Datei oder ist sie
// unlesbar, startet es nichts und endet ohne Fehler (keine Fehlermail von Plesk).
//
// Einrichtung (Details: docs/betrieb.md, Abschnitt «Auslöser des Datenabrufs auf dem Hosting»):
// - Datei ausserhalb von httpdocs ablegen, z. B. im Home-Ordner unter zeitplan/.
// - Daneben die Datei .zeitplan-token mit einem Fine-grained Token von GitHub ablegen
//   (nur Repo lasandola/politmap, Berechtigung «Actions: Read and write»), Rechte 600.
// - Geplante Aufgabe in Plesk: «PHP-Skript ausführen», alle 15 Minuten (*/15 * * * *),
//   Benachrichtigung nur bei Fehlern. Die Zeitzone des Servers spielt keine Rolle.
// - Probe ohne Start (prüft Token, Rechte, Verbindung, abruf.json, pruefung.json):
//   php zeitplan-ausloeser.php --probe
// - Für die Anzeige auf der Website (Seite «Daten»): den Web-Ordner der Website einmal angeben,
//   entweder in der Umgebungsvariable POLITMAP_SITE_DIR oder als erste Zeile der Datei
//   .politmap-site-dir neben diesem Skript. Dort schreibt jeder Lauf pruefung.json.
//
// pruefung.json (Version 1): runAt = dieser Lauf; lastCheckAt, lastCheckOk = letzter Startversuch
// von «Prüfen» und ob GitHub ihn angenommen hat; lastFullAt = letzter angenommener Start eines
// festen Termins an einem Tag, an dem der Workflow laut abruf.json wirklich abruft (Session läuft
// heute oder endete gestern, wie due_sessions in pipeline/schedule.py). An anderen Tagen, oder
// wenn abruf.json fehlt, bleibt der alte Wert. Den Wochenlauf ausserhalb der Sessionen kennt
// abruf.json nicht; er ändert lastFullAt nicht. Ohne Start in diesem Lauf bleiben die Werte aus
// der vorhandenen Datei. Fehlt
// der Ordner oder ist er nicht beschreibbar: eine Zeile, der Start läuft trotzdem.
//
// Feste Termine: in den ersten 15 Minuten nach einer der Uhrzeiten unten. Die Liste muss zu
// config/schedule.yaml passen (Sessionszeiten und Wochenlauf; ein Test prüft das). Fenster,
// Takt und Nachlauf der Prüfungen stehen nicht hier, sondern kommen aus abruf.json.

const SLOTS = ['07:00', '13:30', '20:30'];
// Takt der geplanten Aufgabe in Plesk (*/15).
const WINDOW_MINUTES = 15;
const REPO = 'lasandola/politmap';
const WORKFLOW = 'zeitplan.yml';
const CHECK_WORKFLOW = 'pruefen.yml';
const ABRUF_URL = 'https://politmap.ch/data/abruf.json';
const ZONE = 'Europe/Zurich';
const STATUS_FILE = 'pruefung.json';
const SITE_DIR_ENV = 'POLITMAP_SITE_DIR';
const SITE_DIR_FILE = '.politmap-site-dir';

function github(string $method, string $path, string $token, ?string $body = null): array
{
    $headers = [
        'Accept: application/vnd.github+json',
        'Authorization: Bearer ' . $token,
        'X-GitHub-Api-Version: 2022-11-28',
        'User-Agent: politmap-zeitplan',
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

// Fester Termin: Uhrzeit aus SLOTS, wenn jetzt in den ersten WINDOW_MINUTES danach liegt.
function due_slot(DateTimeImmutable $now): ?string
{
    $now = $now->setTimezone(new DateTimeZone(ZONE));
    $slot = null;
    foreach (SLOTS as $candidate) {
        $start = DateTimeImmutable::createFromFormat('Y-m-d H:i', $now->format('Y-m-d') . ' ' . $candidate, $now->getTimezone());
        $minutes = ($now->getTimestamp() - $start->getTimestamp()) / 60;
        if ($minutes >= 0 && $minutes < WINDOW_MINUTES) {
            $slot = $candidate;
        }
    }
    return $slot;
}

// abruf.json lesen (Adresse oder im Test eine Datei). Gibt [Daten, null] oder [null, Grund].
function load_abruf(string $source): array
{
    $context = stream_context_create(['http' => [
        'timeout' => 10,
        'header' => 'User-Agent: politmap-zeitplan',
    ]]);
    $text = @file_get_contents($source, false, $context);
    if ($text === false || $text === '') {
        return [null, 'abruf.json nicht lesbar'];
    }
    $data = json_decode($text, true);
    if (!is_array($data) || !is_array($data['sessions'] ?? null)) {
        return [null, 'abruf.json ungültig'];
    }
    $checks = $data['checks'] ?? null;
    $hhmm = '/^([01]\d|2[0-3]):[0-5]\d$/';
    if (!is_array($checks)
        || !is_int($checks['intervalMinutes'] ?? null) || $checks['intervalMinutes'] <= 0
        || $checks['intervalMinutes'] % WINDOW_MINUTES !== 0
        || !is_int($checks['nightGraceMinutes'] ?? null) || $checks['nightGraceMinutes'] <= 0
        || !preg_match($hhmm, (string) ($checks['from'] ?? ''))
        || !preg_match($hhmm, (string) ($checks['until'] ?? ''))) {
        return [null, 'abruf.json ohne gültige Angaben zu den Prüfungen'];
    }
    return [$data, null];
}

// Ist eine Session an diesem Zürcher Tag (Y-m-d) im Gang (erster bis letzter Sessionstag)?
// Gibt die späteste letzte Abstimmung dieser Sessionen zurück (oder ''), null ohne Session.
function sessions_on(array $sessions, string $day): ?string
{
    $found = null;
    foreach ($sessions as $s) {
        if (!is_array($s)) {
            continue;
        }
        $start = substr((string) ($s['start'] ?? ''), 0, 10);
        $end = substr((string) ($s['end'] ?? ''), 0, 10);
        if ($start === '' || $end === '' || $day < $start || $day > $end) {
            continue;
        }
        $last = is_string($s['lastVote'] ?? null) ? $s['lastVote'] : '';
        $found = ($found === null || $last > $found) ? $last : $found;
    }
    return $found;
}

// Ruft ein fester Termin an diesem Zürcher Tag wirklich ab? Ja, wenn heute eine Session läuft
// oder gestern lief (Schlusslauf am Tag nach dem Ende), wie due_sessions in pipeline/schedule.py.
// Rein: liest nichts (Test: tests/test_zeitplan_ausloeser.py).
function full_run_day(DateTimeImmutable $now, array $abruf): bool
{
    $now = $now->setTimezone(new DateTimeZone(ZONE));
    return sessions_on($abruf['sessions'], $now->format('Y-m-d')) !== null
        || sessions_on($abruf['sessions'], $now->modify('-1 day')->format('Y-m-d')) !== null;
}

// Prüftermin «HH:MM» der Viertelstunde, wenn die Vorabfrage jetzt fällig ist, sonst null.
// Rein: liest nichts und startet nichts (Test: tests/test_zeitplan_ausloeser.py).
function due_check(DateTimeImmutable $now, array $abruf): ?string
{
    $now = $now->setTimezone(new DateTimeZone(ZONE));
    $checks = $abruf['checks'];
    $minute = (int) $now->format('G') * 60 + (int) $now->format('i');
    $quarter = $minute - $minute % WINDOW_MINUTES;
    $slot = sprintf('%02d:%02d', intdiv($quarter, 60), $quarter % 60);
    // Feste Termine haben Vorrang (dort läuft der volle Abruf).
    $times = array_merge(SLOTS, is_array($abruf['sessionTimes'] ?? null) ? $abruf['sessionTimes'] : []);
    if (in_array($slot, $times, true) || $quarter % $checks['intervalMinutes'] !== 0) {
        return null;
    }
    $today = $now->format('Y-m-d');
    if ($slot >= $checks['from'] && $slot < $checks['until']) {
        return sessions_on($abruf['sessions'], $today) !== null ? $slot : null;
    }
    // Ausserhalb des Fensters nur nach einem Sessionstag (am Abend heute, vor Fensterbeginn
    // gestern) und solange die letzte Abstimmung weniger als nightGraceMinutes zurückliegt.
    $day = $slot >= $checks['until'] ? $today : $now->modify('-1 day')->format('Y-m-d');
    $last = sessions_on($abruf['sessions'], $day);
    if ($last === null || $last === '') {
        return null;
    }
    try {
        $lastVote = new DateTimeImmutable($last, new DateTimeZone(ZONE));
    } catch (Exception $e) {
        return null;
    }
    $minutes = ($now->getTimestamp() - $lastVote->getTimestamp()) / 60;
    return $minutes < $checks['nightGraceMinutes'] ? $slot : null;
}

// Start eines Workflows über die API. Gibt [Status, Antwort] zurück (Test: eigene Funktion).
function dispatch(string $workflow, string $body): array
{
    return github('POST', '/actions/workflows/' . $workflow . '/dispatches', read_token(), $body);
}

// Web-Ordner der Website aus POLITMAP_SITE_DIR oder der Datei .politmap-site-dir, sonst null.
function site_dir(): ?string
{
    $dir = getenv(SITE_DIR_ENV);
    if (!is_string($dir) || trim($dir) === '') {
        $lines = @file(__DIR__ . '/' . SITE_DIR_FILE, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
        $dir = is_array($lines) && $lines !== [] ? $lines[0] : '';
    }
    $dir = rtrim(trim($dir), '/');
    return $dir === '' ? null : $dir;
}

// Grund, warum pruefung.json nicht geschrieben werden kann, oder null.
function status_problem(?string $dir): ?string
{
    if ($dir === null) {
        return 'Web-Ordner nicht gesetzt (' . SITE_DIR_ENV . ' oder ' . SITE_DIR_FILE . ')';
    }
    if (!is_dir($dir) || !is_writable($dir)) {
        return 'Web-Ordner fehlt oder ist nicht beschreibbar';
    }
    return null;
}

// Neuer Inhalt von pruefung.json. Rein: $previous ist die vorhandene Datei (oder null),
// $check = [Zeitpunkt, angenommen] des Startversuchs von «Prüfen», $full = Zeitpunkt des
// angenommenen festen Termins; null übernimmt den vorigen Wert.
function status_record(DateTimeImmutable $now, ?array $previous, ?array $check, ?DateTimeImmutable $full): array
{
    $iso = fn(DateTimeImmutable $t): string => $t->setTimezone(new DateTimeZone(ZONE))->format('c');
    $old = fn(string $key): ?string => is_string($previous[$key] ?? null) ? $previous[$key] : null;
    $oldOk = is_bool($previous['lastCheckOk'] ?? null) ? $previous['lastCheckOk'] : null;
    $lastCheckAt = $check !== null ? $iso($check[0]) : $old('lastCheckAt');
    return [
        'version' => 1,
        'runAt' => $iso($now),
        'lastCheckAt' => $lastCheckAt,
        'lastCheckOk' => $check !== null ? $check[1] : ($lastCheckAt === null ? null : $oldOk),
        'lastFullAt' => $full !== null ? $iso($full) : $old('lastFullAt'),
    ];
}

// pruefung.json atomar schreiben (Temporärdatei im selben Ordner, dann umbenennen). Nie fatal:
// gibt null oder den Grund des Scheiterns zurück.
function write_status(?string $dir, DateTimeImmutable $now, ?array $check, ?DateTimeImmutable $full): ?string
{
    try {
        $problem = status_problem($dir);
        if ($problem !== null) {
            return $problem;
        }
        $target = $dir . '/' . STATUS_FILE;
        $previous = json_decode((string) @file_get_contents($target), true);
        $record = status_record($now, is_array($previous) ? $previous : null, $check, $full);
        $text = json_encode($record, JSON_UNESCAPED_SLASHES) . "\n";
        // Punkt am Anfang: Der Server liefert die Temporärdatei nie aus (.htaccess).
        $temp = $dir . '/.' . STATUS_FILE . '.' . getmypid() . '.tmp';
        if (@file_put_contents($temp, $text) !== strlen($text)) {
            @unlink($temp);
            return 'Temporärdatei nicht geschrieben';
        }
        @chmod($temp, 0644);
        if (!@rename($temp, $target)) {
            @unlink($temp);
            return 'Umbenennen gescheitert';
        }
        return null;
    } catch (Throwable $e) {
        return 'Fehler ' . get_class($e);
    }
}

function main(
    array $argv,
    DateTimeImmutable $now,
    string $abrufSource,
    ?callable $dispatch = null,
    ?string $siteDir = null,
): int {
    $dispatch ??= 'dispatch';
    $probe = in_array('--probe', $argv, true);

    // Probe (Supervision BM1): unabhängig von der Uhrzeit Token, Rechte, Verbindung und
    // abruf.json lesend prüfen. Startet nichts.
    if ($probe) {
        [$status, $response] = github('GET', '/actions/workflows/' . WORKFLOW, read_token());
        if (!preg_match('#^HTTP/\S+ 200#', $status)) {
            fwrite(STDERR, "Probe fehlgeschlagen: $status " . substr($response, 0, 300) . "\n");
            return 1;
        }
        $state = json_decode($response, true)['state'] ?? '?';
        [$abruf, $problem] = load_abruf($abrufSource);
        $info = $abruf === null
            ? "$problem, keine Prüfungen"
            : 'abruf.json lesbar, ' . count($abruf['sessions']) . ' laufende Session(en)';
        $statusProblem = status_problem($siteDir);
        $info .= $statusProblem === null
            ? '; ' . STATUS_FILE . ' beschreibbar'
            : '; ' . STATUS_FILE . " nicht beschreibbar: $statusProblem";
        echo "Probe ok: Token gültig, Workflow " . WORKFLOW . " ($state) erreichbar. Jetzt "
            . $now->format('H:i') . ' Zürich, Starts um ' . implode(', ', SLOTS) . "; $info. Nichts gestartet.\n";
        return 0;
    }

    [$code, $check, $full] = run_due($now, $abrufSource, $dispatch);
    // Nach jedem Lauf, auch ohne Start; ein Fehler hier ändert den Exit-Code nie.
    $statusProblem = write_status($siteDir, $now, $check, $full);
    if ($statusProblem !== null) {
        echo STATUS_FILE . " nicht geschrieben: $statusProblem\n";
    }
    return $code;
}

// Fälligen Workflow starten. Gibt [Exit-Code, Startversuch «Prüfen» als [Zeitpunkt, angenommen]
// oder null, Zeitpunkt des angenommenen festen Termins an einem Abruftag (full_run_day) oder
// null] zurück.
function run_due(DateTimeImmutable $now, string $abrufSource, callable $dispatch): array
{
    $slot = due_slot($now);
    if ($slot !== null) {
        $workflow = WORKFLOW;
        $inputs = ['slot' => $slot, 'publish' => true];
        $label = "Abruf $slot";
    } else {
        [$abruf, $problem] = load_abruf($abrufSource);
        if ($abruf === null) {
            echo "$problem: keine Prüfung.\n";
            return [0, null, null];
        }
        $slot = due_check($now, $abruf);
        if ($slot === null) {
            return [0, null, null];
        }
        $workflow = CHECK_WORKFLOW;
        $inputs = ['slot' => $slot];
        $label = "Prüfung $slot";
    }

    $body = json_encode(['ref' => 'main', 'inputs' => $inputs]);
    [$status, $response] = $dispatch($workflow, $body);
    $accepted = (bool) preg_match('#^HTTP/\S+ 2\d\d#', $status);
    $check = $workflow === CHECK_WORKFLOW ? [$now, $accepted] : null;
    if (!$accepted) {
        // Nie den Token ausgeben, nur Status und Antwort von GitHub.
        $line = "Start $label fehlgeschlagen: $status " . substr($response, 0, 500);
        if ($workflow === CHECK_WORKFLOW) {
            // Prüfung: eine Zeile, ohne Fehler (sonst alle 15 Minuten eine Mail von Plesk);
            // die nächste Viertelstunde versucht es wieder. Feste Termine melden den Fehler.
            echo preg_replace('/\s+/', ' ', $line) . "\n";
            return [0, $check, null];
        }
        fwrite(STDERR, "$line\n");
        return [1, null, null];
    }
    echo "$label gestartet ($status)\n";
    if ($workflow !== WORKFLOW) {
        return [0, $check, null];
    }
    // Voller Lauf nur an Tagen, an denen der Workflow laut abruf.json abruft; sonst bleibt
    // lastFullAt (fehlt abruf.json, ist es unbekannt: ebenfalls der alte Wert).
    [$abruf] = load_abruf($abrufSource);
    return [0, null, $abruf !== null && full_run_day($now, $abruf) ? $now : null];
}

// Der Test lädt nur die Funktionen (Konstante vor dem require).
if (!defined('ZEITPLAN_AUSLOESER_TEST')) {
    exit(main($argv ?? [], new DateTimeImmutable('now', new DateTimeZone(ZONE)), ABRUF_URL, null, site_dir()));
}
