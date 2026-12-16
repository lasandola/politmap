<?php
// Zugang zum Texte-Editor unter /redaktion/ (docs/inhalte.md, Einrichtung: docs/betrieb.md).
//
// - Nur ein Konto (Entscheid 7.12.2026): Passwort und Code aus einer Authenticator-App
//   (TOTP, RFC 6238), dazu Notfallcodes. Sperre nach fünf Fehlversuchen für 15 Minuten
//   (pro Adresse; nach 20 Fehlversuchen insgesamt für alle).
// - Geheimnisse liegen ausserhalb des Website-Ordners in ../redaktion-daten/ (der Upload
//   löscht im Website-Ordner alles, was nicht zum Build gehört, und das FTP-Konto sieht ihn).
// - «Veröffentlichen» legt den Entwurf hier ab und startet auf GitHub den Workflow inhalte.yml
//   (Token nur mit «Actions: Read and write», kein Schreibrecht auf den Code). Der Workflow holt
//   den Entwurf über api/entwurf/<id>, prüft ihn und übernimmt nur Dateien unter
//   web/src/content/seiten/ und content/businesses/<id>.yaml der Geschäfte im Entwurf nach main.
//   Wer das Hosting übernimmt, kann so höchstens Text einreichen, der dieselben Prüfungen besteht
//   (Vorschlag Deploy-Thread, 7.12.2026).
// - Dashboard KI-Texte (/redaktion/de/ki-texte/): Daten aus ki-texte.json in diesem Ordner (legt
//   der Website-Lauf ab, nur angemeldet über api/ki-texte), Läufe über api/lauf und api/laeufe.

declare(strict_types=1);

require __DIR__ . '/lib.php';

const REPO = 'lasandola/politmap';
const WORKFLOW = 'inhalte.yml';
const IDLE_SECONDS = 1800;      // Abmeldung nach 30 Minuten ohne Aktivität
const MAX_SESSION = 28800;      // spätestens nach 8 Stunden
const MIN_PASSWORD = 12;

$TEST = getenv('REDAKTION_TEST') === '1';
$DATA = rtrim(getenv('REDAKTION_DATEN') ?: dirname(__DIR__, 2) . '/redaktion-daten', '/');
$API = rtrim(getenv('REDAKTION_GITHUB_API') ?: 'https://api.github.com', '/');
$STATE_FILE = "$DATA/zustand.json";
$TOKEN_FILE = "$DATA/github-token";
$SETUP_FILE = "$DATA/einrichtung.txt";
$DRAFTS = "$DATA/entwuerfe";

header('X-Robots-Tag: noindex, nofollow');
header('Cache-Control: no-store');

$path = (string) parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$pos = strpos($path, '/redaktion/');
$route = $pos === false ? '' : substr($path, $pos + strlen('/redaktion/'));
$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$ip = (string) ($_SERVER['REMOTE_ADDR'] ?? '');

// Testserver (php -S): Dateien der Editor-Oberfläche direkt ausliefern
if ($TEST && PHP_SAPI === 'cli-server' && preg_match('#^(assets/[\w.-]+|zugang\.css)$#', $route)) {
    return false;
}

// ---------------------------------------------------------------- Hilfen

function h(string $s): string
{
    return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function json_out(int $status, array $body): never
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function page(string $title, string $body, int $status = 200): never
{
    http_response_code($status);
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="de-CH"><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<meta name="robots" content="noindex, nofollow">'
        . '<title>' . h($title) . ' · Politmap Redaktion</title>'
        . '<link rel="stylesheet" href="/redaktion/zugang.css"></head><body><main>'
        . '<p class="kicker">Politmap · Redaktion</p><h1>' . h($title) . '</h1>'
        . $body . '</main></body></html>';
    exit;
}

function csrf_field(): string
{
    return '<input type="hidden" name="csrf" value="' . h($_SESSION['csrf'] ?? '') . '">';
}

function check_csrf(?string $given): void
{
    if (!isset($_SESSION['csrf']) || !is_string($given) || !hash_equals($_SESSION['csrf'], $given)) {
        page('Sitzung abgelaufen', '<p>Bitte die Seite neu laden und noch einmal versuchen.</p><p><a href="/redaktion/">Zur Anmeldung</a></p>', 403);
    }
}

// Formulare und API nur von dieser Adresse (zusätzlich zu SameSite=Strict und CSRF-Token)
function same_origin(): bool
{
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin === '') {
        return true; // ältere Browser senden bei gleicher Herkunft teils keinen Origin
    }
    $host = $_SERVER['HTTP_HOST'] ?? '';
    return $origin === "https://$host" || ($GLOBALS['TEST'] && $origin === "http://$host");
}

function github(string $method, string $path, string $token, ?array $body = null): array
{
    $headers = [
        'Accept: application/vnd.github+json',
        'Authorization: Bearer ' . $token,
        'X-GitHub-Api-Version: 2022-11-28',
        'User-Agent: politmap-redaktion',
    ];
    if ($body !== null) {
        $headers[] = 'Content-Type: application/json';
    }
    $context = stream_context_create(['http' => [
        'method' => $method,
        'header' => implode("\r\n", $headers),
        'content' => $body === null ? '' : json_encode($body),
        'ignore_errors' => true,
        'timeout' => 20,
    ]]);
    $response = @file_get_contents($GLOBALS['API'] . '/repos/' . REPO . $path, false, $context);
    $lines = function_exists('http_get_last_response_headers')
        ? (http_get_last_response_headers() ?? [])
        : ($http_response_header ?? []);
    $code = preg_match('#^HTTP/\S+ (\d{3})#', $lines[0] ?? '', $m) ? (int) $m[1] : 0;
    return [$code, (string) $response];
}

function read_token(): string
{
    return trim((string) @file_get_contents($GLOBALS['TOKEN_FILE']));
}

function save_token(string $token): void
{
    $file = $GLOBALS['TOKEN_FILE'];
    if (file_put_contents($file, $token . "\n", LOCK_EX) === false) {
        throw new RuntimeException('Token konnte nicht gespeichert werden');
    }
    chmod($file, 0600);
}

// Token prüfen: Workflow lesbar heisst Zugriff auf das Repo und Actions
function probe_token(string $token): ?string
{
    [$code, $body] = github('GET', '/actions/workflows/' . WORKFLOW, $token);
    if ($code === 200) {
        return null;
    }
    if ($code === 401) {
        return 'GitHub lehnt das Token ab (ungültig oder abgelaufen).';
    }
    if ($code === 404) {
        return 'GitHub findet den Workflow ' . WORKFLOW . ' nicht: Token ohne Zugriff auf ' . REPO . ' oder ohne «Actions: Read and write».';
    }
    return "GitHub antwortet nicht wie erwartet ($code).";
}

// ---------------------------------------------------------------- Abruf des Entwurfs (ohne Anmeldung)
// Der Workflow inhalte.yml holt hier den Entwurf, dessen Nummer er beim Start bekommen hat. Die
// Nummer ist zufällig (128 Bit) und zwei Stunden gültig; der Inhalt ist Text, der danach ohnehin
// öffentlich wird.

if (preg_match('#^api/entwurf/([^/]+)$#', $route, $m)) {
    if ($method !== 'GET' || !is_draft_id($m[1])) {
        json_out(404, ['error' => 'nicht gefunden']);
    }
    $file = "$DRAFTS/{$m[1]}.json";
    $draft = read_json($file);
    if ($draft === null || (int) ($draft['created'] ?? 0) < time() - DRAFT_TTL) {
        json_out(404, ['error' => 'nicht gefunden oder abgelaufen']);
    }
    json_out(200, ['created' => $draft['created'], 'files' => ($draft['files'] ?? []) ?: new stdClass(),
        'base' => ($draft['base'] ?? []) ?: new stdClass()]
        + (isset($draft['businesses']) ? ['businesses' => $draft['businesses']] : []));
}

// ---------------------------------------------------------------- Ordner und Sitzung

// Ohne Pfade: die Seite ist vor der Einrichtung öffentlich (Supervision CK4)
function data_problem(string $data): ?string
{
    if (!is_dir($data)) {
        return 'Der Ordner redaktion-daten fehlt neben dem Website-Ordner, oder PHP darf ihn nicht sehen (open_basedir).';
    }
    if (!is_readable($data) || !is_writable($data)) {
        return 'PHP darf im Ordner redaktion-daten nicht lesen oder schreiben.';
    }
    return null;
}

$problem = data_problem($DATA);
if ($problem !== null) {
    page('Einrichtung', '<p class="error">' . h($problem) . '</p>'
        . '<p>Bitte in Plesk im Dateimanager neben dem Ordner der Website (httpdocs) den Ordner '
        . '<code>redaktion-daten</code> anlegen. Anleitung: docs/betrieb.md, Abschnitt Redaktion. '
        . 'Hilft das nicht: in Plesk unter PHP-Einstellungen open_basedir prüfen (Standard {WEBSPACEROOT}).</p>', 503);
}
foreach ([$DRAFTS, "$DATA/sitzungen"] as $dir) {
    if (!is_dir($dir)) {
        mkdir($dir, 0700);
    }
}

// Alte Entwürfe aufräumen
foreach (glob("$DRAFTS/*.json") ?: [] as $file) {
    if (filemtime($file) < time() - 86400) {
        @unlink($file);
    }
}

session_save_path("$DATA/sitzungen");
session_name($TEST ? 'redaktion' : '__Host-redaktion');
session_set_cookie_params([
    'lifetime' => 0,
    'path' => '/',            // __Host- verlangt Pfad / (Hinweis Deploy-Thread)
    'secure' => !$TEST,
    'httponly' => true,
    'samesite' => 'Strict',
]);
ini_set('session.use_strict_mode', '1');
ini_set('session.gc_maxlifetime', (string) MAX_SESSION);
session_start();
if (!isset($_SESSION['csrf'])) {
    $_SESSION['csrf'] = bin2hex(random_bytes(32));
}

$now = time();
$state = read_json($STATE_FILE);
$loggedIn = $state !== null && ($_SESSION['auth'] ?? false) === true
    && $now - (int) ($_SESSION['seen'] ?? 0) < IDLE_SECONDS
    && $now - (int) ($_SESSION['since'] ?? 0) < MAX_SESSION;
if ($loggedIn) {
    $_SESSION['seen'] = $now;
} elseif (($_SESSION['auth'] ?? false) === true) {
    unset($_SESSION['auth']);
}

if ($method === 'POST' && !same_origin()) {
    page('Nicht erlaubt', '<p>Anfrage von einer fremden Seite.</p>', 403);
}

// ---------------------------------------------------------------- Einrichtung

if ($state === null) {
    if (str_starts_with($route, 'api/')) {
        json_out(401, ['error' => 'Zugang noch nicht eingerichtet']);
    }
    if (!is_file($SETUP_FILE)) {
        page('Einrichtung', '<p>Der Zugang ist noch nicht eingerichtet.</p>'
            . '<p>Bitte in Plesk im Ordner <code>redaktion-daten</code> die Datei <code>einrichtung.txt</code> '
            . 'mit einem selbst gewählten Einrichtungscode anlegen (mindestens 12 Zeichen) und diese Seite neu laden. '
            . 'Anleitung: docs/betrieb.md, Abschnitt Redaktion.</p>');
    }
    $setupCode = trim((string) file_get_contents($SETUP_FILE));
    $pending = $_SESSION['setup'] ?? null;

    if ($method === 'POST' && $route === 'einrichten') {
        check_csrf($_POST['csrf'] ?? null);
        $step = $_POST['step'] ?? '';
        if ($step === '1') {
            $errors = [];
            if (strlen($setupCode) < 12 || !hash_equals($setupCode, (string) ($_POST['code'] ?? ''))) {
                $errors[] = 'Der Einrichtungscode stimmt nicht mit einrichtung.txt überein (oder ist kürzer als 12 Zeichen).';
            }
            $pw = (string) ($_POST['password'] ?? '');
            if (mb_strlen($pw) < MIN_PASSWORD) {
                $errors[] = 'Das Passwort braucht mindestens ' . MIN_PASSWORD . ' Zeichen.';
            } elseif (!hash_equals($pw, (string) ($_POST['password2'] ?? ''))) {
                $errors[] = 'Die beiden Passwörter sind nicht gleich.';
            }
            $token = trim((string) ($_POST['token'] ?? ''));
            if ($errors === [] && ($e = probe_token($token)) !== null) {
                $errors[] = $e;
            }
            if ($errors !== []) {
                $_SESSION['flash'] = $errors;
            } else {
                $_SESSION['setup'] = [
                    'hash' => password_hash($pw, PASSWORD_DEFAULT),
                    'token' => $token,
                    'secret' => new_totp_secret(),
                ];
            }
        } elseif ($step === '2' && is_array($pending)) {
            $stepUsed = totp_verify($pending['secret'], (string) ($_POST['totp'] ?? ''), $now);
            if ($stepUsed === null) {
                $_SESSION['flash'] = ['Der Code aus der App stimmt nicht. Uhrzeit des Telefons prüfen und den nächsten Code eingeben.'];
            } else {
                $codes = new_recovery_codes();
                save_token($pending['token']);
                write_json($STATE_FILE, [
                    'password' => $pending['hash'],
                    'totp' => $pending['secret'],
                    'last_step' => $stepUsed,
                    'recovery' => array_map(fn ($c) => password_hash(normalize_recovery($c), PASSWORD_DEFAULT), $codes),
                    'failures' => 0,
                    'locked_until' => 0,
                    'created' => date('c', $now),
                ]);
                $removed = @unlink($SETUP_FILE);
                unset($_SESSION['setup']);
                session_regenerate_id(true);
                $_SESSION['auth'] = true;
                $_SESSION['since'] = $_SESSION['seen'] = $now;
                $_SESSION['csrf'] = bin2hex(random_bytes(32));
                page('Zugang eingerichtet', '<p class="ok">Der Zugang ist bereit.</p>'
                    . ($removed ? '' : '<p class="error">Bitte die Datei einrichtung.txt in Plesk löschen.</p>')
                    . '<h2>Notfallcodes</h2><p>Falls das Telefon fehlt, gilt jeder dieser Codes einmal statt des App-Codes. '
                    . 'Jetzt ausdrucken oder im Passwort-Manager ablegen; sie erscheinen nur hier.</p>'
                    . '<ul class="codes">' . implode('', array_map(fn ($c) => '<li><code>' . h($c) . '</code></li>', $codes)) . '</ul>'
                    . '<p><a class="button" href="/redaktion/de/">Zum Editor</a></p>');
            }
        }
        header('Location: /redaktion/', true, 303);
        exit;
    }

    $flash = $_SESSION['flash'] ?? [];
    unset($_SESSION['flash']);
    $errors = implode('', array_map(fn ($e) => '<p class="error">' . h($e) . '</p>', $flash));
    if (is_array($pending)) {
        page('Einrichtung: App verbinden', $errors
            . '<p>In der Authenticator-App (z. B. Google Authenticator, Microsoft Authenticator, 1Password) '
            . '«Konto hinzufügen» und «Schlüssel eingeben» wählen:</p>'
            . '<dl><dt>Konto</dt><dd>Politmap Redaktion</dd><dt>Schlüssel</dt><dd><code class="secret">' . h(group4($pending['secret'])) . '</code></dd>'
            . '<dt>Art</dt><dd>zeitbasiert, 6 Stellen, 30 Sekunden</dd></dl>'
            . '<p class="small">Oder diese Adresse in einen Passwort-Manager kopieren: <code class="uri">' . h(otpauth_uri($pending['secret'], 'Redaktion')) . '</code></p>'
            . '<form method="post" action="/redaktion/einrichten">' . csrf_field()
            . '<input type="hidden" name="step" value="2">'
            . '<label>Code aus der App <input name="totp" inputmode="numeric" autocomplete="one-time-code" pattern="\d{6}" required autofocus></label>'
            . '<button>Bestätigen</button></form>');
    }
    page('Einrichtung', $errors
        . '<p>Ein Konto für die Redaktion. Danach braucht jede Anmeldung Passwort und App-Code.</p>'
        . '<form method="post" action="/redaktion/einrichten">' . csrf_field()
        . '<input type="hidden" name="step" value="1">'
        . '<label>Einrichtungscode (Inhalt von einrichtung.txt) <input name="code" type="password" autocomplete="off" required></label>'
        . '<label>Neues Passwort (mindestens ' . MIN_PASSWORD . ' Zeichen) <input name="password" type="password" autocomplete="new-password" minlength="' . MIN_PASSWORD . '" required></label>'
        . '<label>Passwort wiederholen <input name="password2" type="password" autocomplete="new-password" required></label>'
        . '<label>GitHub-Token (nur «Actions: Read and write» auf ' . REPO . ') <input name="token" type="password" autocomplete="off" required></label>'
        . '<button>Weiter</button></form>');
}

// ---------------------------------------------------------------- Anmeldung

if ($route === 'anmelden' && $method === 'POST') {
    check_csrf($_POST['csrf'] ?? null);
    // Zählung der Fehlversuche ohne Lücke bei parallelen Anfragen (Supervision CK2)
    $lock = fopen("$DATA/zustand.lock", 'c');
    if ($lock === false || !flock($lock, LOCK_EX)) {
        page('Kurz warten', '<p>Bitte gleich noch einmal versuchen.</p>', 503);
    }
    $state = read_json($STATE_FILE) ?? $state;
    $wait = is_locked($state, $now, $ip);
    if ($wait === 0) {
        $okPw = password_verify((string) ($_POST['password'] ?? ''), (string) $state['password']);
        $code = trim((string) ($_POST['totp'] ?? ''));
        $step = $okPw ? totp_verify((string) $state['totp'], $code, $now, (int) ($state['last_step'] ?? -1)) : null;
        $recovery = ($okPw && $step === null) ? use_recovery_code($state['recovery'] ?? [], $code) : null;
        if ($okPw && ($step !== null || $recovery !== null)) {
            if ($step !== null) {
                $state['last_step'] = $step;
            } else {
                $state['recovery'] = $recovery;
                $_SESSION['flash'] = ['Notfallcode verwendet. Noch ' . count($recovery) . ' übrig; unter «Konto» neue erzeugen.'];
            }
            $state = register_success($state, $ip);
            write_json($STATE_FILE, $state);
            session_regenerate_id(true);
            $_SESSION['auth'] = true;
            $_SESSION['since'] = $_SESSION['seen'] = $now;
            $_SESSION['csrf'] = bin2hex(random_bytes(32));
            $next = (string) ($_POST['next'] ?? '');
            header('Location: ' . (preg_match('#^/redaktion/(de|fr|it)/[a-z0-9/-]*$#', $next) ? $next : '/redaktion/de/'), true, 303);
            exit;
        }
        $state = register_failure($state, $now, $ip);
        write_json($STATE_FILE, $state);
        $_SESSION['flash'] = ['Passwort oder Code stimmt nicht.'];
    }
    header('Location: /redaktion/', true, 303);
    exit;
}

if ($route === 'abmelden' && $method === 'POST') {
    check_csrf($_POST['csrf'] ?? null);
    $_SESSION = [];
    session_destroy();
    header('Location: /redaktion/', true, 303);
    exit;
}

if (!$loggedIn) {
    if (str_starts_with($route, 'api/')) {
        json_out(401, ['error' => 'Abgemeldet. Bitte Seite neu laden und anmelden.']);
    }
    $flash = $_SESSION['flash'] ?? [];
    unset($_SESSION['flash']);
    $wait = is_locked($state, $now, $ip);
    $next = preg_match('#^(de|fr|it)/[a-z0-9/-]*$#', $route) ? '/redaktion/' . $route : '';
    page('Anmelden', implode('', array_map(fn ($e) => '<p class="error">' . h($e) . '</p>', $flash))
        . ($wait > 0 ? '<p class="error">Zu viele Fehlversuche. Wieder möglich in ' . (int) ceil($wait / 60) . ' Minuten.</p>' : '')
        . '<form method="post" action="/redaktion/anmelden">' . csrf_field()
        . '<input type="hidden" name="next" value="' . h($next) . '">'
        . '<label>Passwort <input name="password" type="password" autocomplete="current-password" required autofocus></label>'
        . '<label>Code aus der App (oder Notfallcode) <input name="totp" autocomplete="one-time-code" required></label>'
        . '<button>Anmelden</button></form>', $wait > 0 ? 429 : 200);
}

// ---------------------------------------------------------------- Angemeldet: API

if ($route === 'api/session') {
    json_out(200, ['mode' => 'server', 'user' => 'Redaktion', 'csrf' => $_SESSION['csrf']]);
}

// POST mit JSON und CSRF-Token im Kopf (zusätzlich zu SameSite=Strict und Herkunft)
function api_post(): void
{
    if ($GLOBALS['method'] !== 'POST' || !str_starts_with($_SERVER['CONTENT_TYPE'] ?? '', 'application/json')) {
        json_out(405, ['error' => 'nur POST mit JSON']);
    }
    $given = $_SERVER['HTTP_X_CSRF_TOKEN'] ?? '';
    if (!is_string($given) || !hash_equals($_SESSION['csrf'], $given)) {
        json_out(403, ['error' => 'Sitzung abgelaufen. Bitte Seite neu laden.']);
    }
}

function token_hint(int $code): string
{
    return $code === 401 ? ' Das GitHub-Token ist ungültig oder abgelaufen; unter «Konto» ersetzen.' : '';
}

// Daten des Dashboards KI-Texte: liegen im Website-Ordner, kommen aber nur angemeldet hier heraus
// (.htaccess leitet auch /redaktion/ki-texte.json durch diese Datei, die Route dafür gibt es nicht)
if ($route === 'api/ki-texte') {
    if ($method !== 'GET') {
        json_out(405, ['error' => 'nur GET']);
    }
    $file = __DIR__ . '/ki-texte.json';
    if (!is_file($file)) {
        json_out(404, ['error' => 'Noch keine Daten: ki-texte.json entsteht beim nächsten Website-Lauf.']);
    }
    header('Content-Type: application/json; charset=utf-8');
    readfile($file);
    exit;
}

if ($route === 'api/publish') {
    api_post();
    $raw = (string) file_get_contents('php://input', false, null, 0, MAX_DRAFT_BYTES + 1);
    [$draft, $error] = validate_draft(json_decode($raw, true));
    if ($error !== null) {
        json_out(400, ['error' => $error]);
    }
    // Wie api/lauf: Wartet schon eine Übernahme (concurrency-Gruppe inhalte), verdrängte ein neuer
    // Start sie still, und ihr Entwurf ginge verloren. Dann nichts ablegen, der Editor behält alles.
    $token = read_token();
    [$code, $body] = github('GET', '/actions/workflows/' . WORKFLOW . '/runs?per_page=20', $token);
    $runs = $code === 200 ? (json_decode($body, true)['workflow_runs'] ?? null) : null;
    if (!is_array($runs)) {
        json_out(502, ['error' => "Läufe auf GitHub nicht lesbar ($code), darum nichts übermittelt." . token_hint($code)]);
    }
    if (waiting_run($runs) !== null) {
        json_out(409, ['error' => 'Es wartet schon eine Übernahme im Workflow «Inhalte». Ein neuer Start würde sie verdrängen, '
            . 'darum ist nichts übermittelt; die Änderungen bleiben hier. Bitte warten, bis sie läuft (einige Minuten), '
            . 'und dann noch einmal senden.']);
    }
    $busy = array_filter($runs, fn ($r) => is_array($r) && ($r['status'] ?? '') === 'in_progress') !== [];
    $id = bin2hex(random_bytes(16));
    write_json("$DRAFTS/$id.json", ['created' => $now] + $draft);
    [$code, $body] = github('POST', '/actions/workflows/' . WORKFLOW . '/dispatches', $token, [
        'ref' => 'main',
        'inputs' => ['entwurf' => $id],
    ]);
    if ($code !== 204) {
        @unlink("$DRAFTS/$id.json");
        json_out(502, ['error' => "GitHub hat den Auftrag nicht angenommen ($code)." . token_hint($code)]);
    }
    json_out(200, ['message' => publish_message($draft, $busy)]);
}

// Laufknöpfe des Dashboards: KI-Texte für ein Geschäft schreiben oder neu schreiben, Datenlauf
// starten. Jeder Klick ist ein Auftrag für genau diesen Lauf. Wartet in derselben concurrency-Gruppe
// schon ein Lauf, startet nichts: Ein neuer Start verdrängte den wartenden (GitHub bricht ihn ab).
if ($route === 'api/lauf') {
    api_post();
    $raw = (string) file_get_contents('php://input', false, null, 0, 4097);
    [$run, $error] = validate_run(json_decode($raw, true));
    if ($error !== null) {
        json_out(400, ['error' => $error]);
    }
    $token = read_token();
    [$code, $body] = github('GET', '/actions/workflows/' . $run['workflow'] . '/runs?per_page=20', $token);
    $runs = $code === 200 ? (json_decode($body, true)['workflow_runs'] ?? null) : null;
    if (!is_array($runs)) {
        json_out(502, ['error' => "Läufe auf GitHub nicht lesbar ($code), darum nichts gestartet." . token_hint($code)]);
    }
    $waiting = waiting_run($runs);
    if ($waiting !== null) {
        json_out(409, ['error' => 'Es wartet schon ein Lauf «' . $run['label'] . '». Ein neuer Start würde ihn verdrängen; '
            . 'darum nichts gestartet. Bitte warten, bis er läuft, und dann noch einmal.']);
    }
    $busy = array_filter($runs, fn ($r) => is_array($r) && ($r['status'] ?? '') === 'in_progress') !== [];
    [$code] = github('POST', '/actions/workflows/' . $run['workflow'] . '/dispatches', $token, [
        'ref' => 'main',
        'inputs' => $run['inputs'],
    ]);
    if ($code !== 204) {
        json_out(502, ['error' => "GitHub hat den Lauf nicht angenommen ($code)." . token_hint($code)]);
    }
    json_out(200, ['message' => 'Gestartet: ' . $run['what'] . '.'
        . ($busy ? ' Er beginnt, sobald der laufende «' . $run['label'] . '» fertig ist.' : '')
        . ' Stand unter «Letzte Läufe».']);
}

// Letzte Läufe von KI-Texte, Inhalte und Datenlauf (lesen genügt)
if ($route === 'api/laeufe') {
    if ($method !== 'GET') {
        json_out(405, ['error' => 'nur GET']);
    }
    $token = read_token();
    $list = [];
    $errors = [];
    foreach (run_sources() as $workflow => $label) {
        [$code, $body] = github('GET', '/actions/workflows/' . $workflow . '/runs?per_page=5', $token);
        $runs = $code === 200 ? (json_decode($body, true)['workflow_runs'] ?? null) : null;
        if (!is_array($runs)) {
            $errors[] = "$label: GitHub antwortet nicht wie erwartet ($code)." . token_hint($code);
            continue;
        }
        foreach ($runs as $r) {
            if (is_array($r)) {
                $list[] = run_summary($r, $workflow, $label);
            }
        }
    }
    usort($list, fn ($a, $b) => strcmp((string) $b['created'], (string) $a['created']));
    json_out(200, ['runs' => $list, 'errors' => $errors]);
}

if (str_starts_with($route, 'api/')) {
    json_out(404, ['error' => 'unbekannt']);
}

// ---------------------------------------------------------------- Angemeldet: Konto

if ($route === 'konto') {
    $messages = [];
    if ($method === 'POST') {
        check_csrf($_POST['csrf'] ?? null);
        $action = $_POST['action'] ?? '';
        if ($action === 'token') {
            $token = trim((string) ($_POST['token'] ?? ''));
            $e = probe_token($token);
            if ($e === null) {
                save_token($token);
                $messages[] = '<p class="ok">Neues Token gespeichert und geprüft.</p>';
            } else {
                $messages[] = '<p class="error">' . h($e) . ' Das alte Token bleibt.</p>';
            }
        } elseif ($action === 'recovery') {
            if (!password_verify((string) ($_POST['password'] ?? ''), (string) $state['password'])) {
                $messages[] = '<p class="error">Passwort stimmt nicht.</p>';
            } else {
                $codes = new_recovery_codes();
                $state['recovery'] = array_map(fn ($c) => password_hash(normalize_recovery($c), PASSWORD_DEFAULT), $codes);
                write_json($STATE_FILE, $state);
                $messages[] = '<p class="ok">Neue Notfallcodes (die alten gelten nicht mehr):</p><ul class="codes">'
                    . implode('', array_map(fn ($c) => '<li><code>' . h($c) . '</code></li>', $codes)) . '</ul>';
            }
        }
    }
    $flash = $_SESSION['flash'] ?? [];
    unset($_SESSION['flash']);
    foreach ($flash as $f) {
        $messages[] = '<p class="ok">' . h($f) . '</p>';
    }
    // Letzte Läufe des Workflows (lesen genügt)
    [$code, $body] = github('GET', '/actions/workflows/' . WORKFLOW . '/runs?per_page=5', read_token());
    $runs = $code === 200 ? (json_decode($body, true)['workflow_runs'] ?? []) : null;
    $label = fn (array $r) => match (true) {
        ($r['status'] ?? '') !== 'completed' => 'läuft',
        ($r['conclusion'] ?? '') === 'success' => 'übernommen',
        default => 'abgelehnt (Details auf GitHub)',
    };
    $runList = $runs === null
        ? '<p class="error">GitHub nicht erreichbar oder Token ungültig (' . $code . ').</p>'
        : ($runs === [] ? '<p>Noch nichts veröffentlicht.</p>' : '<ul>' . implode('', array_map(
            fn ($r) => '<li>' . h(date('d.m.Y H:i', strtotime((string) $r['created_at']))) . ': '
                . '<a href="' . h((string) $r['html_url']) . '" rel="noopener noreferrer">' . h($label($r)) . '</a></li>',
            $runs
        )) . '</ul>');
    page('Konto', implode('', $messages)
        . '<p><a href="/redaktion/de/">Zurück zum Editor</a></p>'
        . '<h2>Veröffentlichungen</h2>' . $runList
        . '<p class="small">Die Website lädt nach einer übernommenen Änderung neu; das dauert einige Minuten. '
        . 'Abgelehnt heisst: eine Prüfung hat etwas gefunden, online bleibt der bisherige Text.</p>'
        . '<h2>Notfallcodes</h2><p>Noch ' . count($state['recovery'] ?? []) . ' gültig.</p>'
        . '<form method="post" action="/redaktion/konto">' . csrf_field() . '<input type="hidden" name="action" value="recovery">'
        . '<label>Passwort <input name="password" type="password" autocomplete="current-password" required></label>'
        . '<button>Neue Notfallcodes erzeugen</button></form>'
        . '<h2>GitHub-Token ersetzen</h2>'
        . '<form method="post" action="/redaktion/konto">' . csrf_field() . '<input type="hidden" name="action" value="token">'
        . '<label>Neues Token (nur «Actions: Read and write» auf ' . REPO . ') <input name="token" type="password" autocomplete="off" required></label>'
        . '<button>Prüfen und speichern</button></form>'
        . '<h2>Abmelden</h2><form method="post" action="/redaktion/abmelden">' . csrf_field() . '<button>Abmelden</button></form>');
}

// ---------------------------------------------------------------- Angemeldet: Editor

if ($route === '') {
    header('Location: /redaktion/de/', true, 302);
    exit;
}
if (!preg_match('#^(de|fr|it)/[a-z0-9/-]*$#', $route)) {
    page('Nicht gefunden', '<p><a href="/redaktion/de/">Zum Editor</a></p>', 404);
}
$html = @file_get_contents(__DIR__ . '/editor.html');
if ($html === false) {
    page('Editor fehlt', '<p>Die Datei editor.html fehlt im Upload.</p>', 500);
}
header('Content-Type: text/html; charset=utf-8');
echo $html;
