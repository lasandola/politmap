<?php
// Zugang zum Texte-Editor unter /redaktion/ (docs/inhalte.md, Einrichtung: docs/betrieb.md).
//
// - Nur ein Konto (Entscheid 7.12.2026): Passwort und Code aus einer Authenticator-App
//   (TOTP, RFC 6238), dazu Notfallcodes. Sperre nach fünf Fehlversuchen für 15 Minuten
//   (pro Adresse; nach 20 Fehlversuchen insgesamt für alle).
// - Passkeys (WebAuthn, Entscheid 16.12.2026, Variante A): zusätzliche Anmeldung, Passwort, App-Code
//   und Notfallcodes gelten weiter. Bibliothek report-uri/passkeys-php als feste Kopie in passkeys/
//   (nur per require, nie direkt abrufbar), Browserteil in passkey.js. RP-ID ist der Host der
//   Anfrage beim ersten Passkey (`rp_id` in zustand.json); unter einem anderen Host gibt es keine
//   Passkeys. Hinzufügen und Löschen nur nach frischer Bestätigung (Entscheid 16.12.2026): nur
//   Passwort und App-Code, im Formular «Bestätigen» oder bei der Anmeldung, höchstens 5 Minuten
//   alt; Anmeldung mit Passkey oder Notfallcode zählt nicht. Löschen mit Zwischenschritt «Wirklich
//   löschen?». Challenges einmal gültig, 5 Minuten. Vor der Bibliothek prüft index.php selbst:
//   Herkunft genau https://<rp_id>, Typ, Challenge, Benutzerkennung, Zähler (WebAuthn §7.2
//   Schritt 17: beide 0 oder steigend). Fehlversuche zählen in dieselbe Sperre.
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
//   Der amtliche Text zum Markieren neuer Belege liegt pro Session in quellen/<session>.json
//   (ebenfalls vom Website-Lauf, nur angemeldet über api/quelle/<session>).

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
if ($TEST && PHP_SAPI === 'cli-server' && preg_match('#^(assets/[\w.-]+|zugang\.css|passkey\.js)$#', $route)) {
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

// $script: passkey.js laden (Anmeldung und Konto mit Passkeys)
function page(string $title, string $body, int $status = 200, bool $script = false): never
{
    http_response_code($status);
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="de-CH"><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<meta name="robots" content="noindex, nofollow">'
        . '<title>' . h($title) . ' · Politmap Redaktion</title>'
        . '<link rel="stylesheet" href="/redaktion/zugang.css">'
        . ($script ? '<script src="/redaktion/passkey.js" defer></script>' : '')
        . '</head><body><main>'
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

// POST mit JSON und CSRF-Token im Kopf (zusätzlich zu SameSite=Strict und Herkunft)
function api_post(): void
{
    if ($GLOBALS['method'] !== 'POST' || !str_starts_with($_SERVER['CONTENT_TYPE'] ?? '', 'application/json')) {
        json_out(405, ['error' => 'nur POST mit JSON']);
    }
    $given = $_SERVER['HTTP_X_CSRF_TOKEN'] ?? '';
    if (!isset($_SESSION['csrf']) || !is_string($given) || !hash_equals($_SESSION['csrf'], $given)) {
        json_out(403, ['error' => 'Sitzung abgelaufen. Bitte Seite neu laden.']);
    }
}

// JSON-Rumpf einer Passkey-Anfrage (klein: Schlüssel und Signatur)
function json_body(int $max = 65536): array
{
    $raw = (string) file_get_contents('php://input', false, null, 0, $max + 1);
    if (strlen($raw) > $max) {
        json_out(413, ['error' => 'Anfrage zu gross']);
    }
    $body = json_decode($raw, true);
    return is_array($body) ? $body : [];
}

// Sperrdatei für Änderungen am Zustand (Zählung ohne Lücke bei parallelen Anfragen, Supervision CK2).
// Gilt bis zum Ende der Anfrage.
function lock_state(bool $json = false): mixed
{
    $lock = fopen($GLOBALS['DATA'] . '/zustand.lock', 'c');
    if ($lock === false || !flock($lock, LOCK_EX)) {
        if ($json) {
            json_out(503, ['error' => 'Bitte gleich noch einmal versuchen.']);
        }
        page('Kurz warten', '<p>Bitte gleich noch einmal versuchen.</p>', 503);
    }
    return $lock;
}

function lock_message(int $wait): string
{
    return 'Zu viele Fehlversuche. Wieder möglich in ' . (int) ceil($wait / 60) . ' Minuten.';
}

// ---------------------------------------------------------------- Passkeys

function webauthn(string $rpId): ReportUri\Passkeys\WebAuthn
{
    require_once __DIR__ . '/passkeys/WebAuthn.php';
    return new ReportUri\Passkeys\WebAuthn('Politmap Redaktion', $rpId, true);
}

// Prüfung durch die Bibliothek: jede Ausnahme und jede Warnung (unvollständige Daten) heisst nein
function webauthn_try(callable $fn): mixed
{
    set_error_handler(static function (int $no, string $message): never {
        throw new ErrorException($message, 0, $no);
    }, E_ALL & ~E_DEPRECATED & ~E_USER_DEPRECATED);
    try {
        return $fn();
    } catch (Throwable) {
        return null;
    } finally {
        restore_error_handler();
    }
}

// Meldungen von passkey.js: Stand («Warte auf Bestätigung am Gerät …») als role=status, Fehler als
// role=alert. In einem Block, damit die leeren Absätze im Raster keinen Abstand belegen.
function passkey_messages(): string
{
    return '<div><p class="passkey-status small" role="status"></p><p class="passkey-meldung error" role="alert"></p></div>';
}

function request_host(): string
{
    return (string) ($_SERVER['HTTP_HOST'] ?? '');
}

// RP-ID für die Anmeldung: es gibt Passkeys, und die Anfrage kommt an ihren Host
function passkey_login_rp(array $state): ?string
{
    $host = rp_host(request_host());
    return ($state['passkeys'] ?? []) !== [] && $host !== null && $host === ($state['rp_id'] ?? null) ? $host : null;
}

// RP-ID zum Hinzufügen: der gespeicherte Host oder, vor dem ersten Passkey, der Host der Anfrage
function passkey_add_rp(array $state): ?string
{
    $host = rp_host(request_host());
    $saved = $state['rp_id'] ?? null;
    return $host !== null && ($saved === null || $saved === $host) ? $host : null;
}

// Warum sich hier kein Passkey hinzufügen lässt (ohne die frische Bestätigung), oder null
function passkey_add_problem(array $state): ?string
{
    if (passkey_add_rp($state) === null) {
        return isset($state['rp_id'])
            ? 'Passkeys gelten nur unter der Adresse, unter der der erste eingerichtet wurde.'
            : 'Unter dieser Adresse lassen sich keine Passkeys einrichten.';
    }
    if (count($state['passkeys'] ?? []) >= PASSKEY_MAX) {
        return 'Höchstens ' . PASSKEY_MAX . ' Passkeys. Zuerst einen löschen.';
    }
    return null;
}

// Ohne frische Bestätigung (is_fresh): nie bestätigt oder abgelaufen
function fresh_problem(): string
{
    return isset($_SESSION['fresh'])
        ? 'Die Bestätigung ist abgelaufen (sie gilt 5 Minuten). Bitte die Seite neu laden und unter «Konto» '
            . 'mit Passwort und App-Code neu bestätigen.'
        : 'Bitte zuerst unter «Konto» mit Passwort und App-Code bestätigen (gilt 5 Minuten).';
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

// Atomar wie write_json: Wer gleichzeitig liest (Veröffentlichen, Läufe), sieht das alte oder das
// neue Token, nie eine halb geschriebene Datei
function save_token(string $token): void
{
    $file = $GLOBALS['TOKEN_FILE'];
    $tmp = $file . '.tmp' . bin2hex(random_bytes(4));
    if (file_put_contents($tmp, $token . "\n", LOCK_EX) === false || !chmod($tmp, 0600) || !rename($tmp, $file)) {
        @unlink($tmp);
        throw new RuntimeException('Token konnte nicht gespeichert werden');
    }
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
    $lock = lock_state();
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
            // Nur Passwort und App-Code gelten als frische Bestätigung, kein Notfallcode (Entscheid
            // 16.12.2026)
            if ($step !== null) {
                $_SESSION['fresh'] = $now;
            } else {
                unset($_SESSION['fresh']);
            }
            header('Location: ' . safe_next($_POST['next'] ?? ''), true, 303);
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

// Anmeldung mit Passkey (passkey.js): zuerst die Challenge holen, dann die Antwort des Geräts
// prüfen. Ohne Benutzername (auffindbare Passkeys), Nutzerprüfung am Gerät verlangt.
if ($route === 'api/passkey/anmelden-start') {
    api_post();
    $rp = passkey_login_rp($state);
    if ($rp === null) {
        json_out(404, ['error' => 'Hier gibt es keine Anmeldung mit Passkey. Bitte Passwort und App-Code verwenden.']);
    }
    $wait = is_locked($state, $now, $ip);
    if ($wait > 0) {
        json_out(429, ['error' => lock_message($wait)]);
    }
    $wa = webauthn($rp);
    $args = $wa->getGetArgs([], 120, true, true, true, true, true, 'required');
    $_SESSION['passkey_get'] = new_challenge('get', $wa->getChallenge()->getBinaryString(), $now);
    json_out(200, ['publicKey' => $args->publicKey]);
}

if ($route === 'api/passkey/anmelden') {
    api_post();
    $body = json_body();
    $entry = $_SESSION['passkey_get'] ?? null;
    unset($_SESSION['passkey_get']);  // einmal gültig, auch nach einem Fehler
    $lock = lock_state(true);
    $state = read_json($STATE_FILE) ?? $state;
    $wait = is_locked($state, $now, $ip);
    if ($wait > 0) {
        json_out(429, ['error' => lock_message($wait)]);
    }
    $rp = passkey_login_rp($state);
    if ($rp === null) {
        json_out(404, ['error' => 'Hier gibt es keine Anmeldung mit Passkey. Bitte Passwort und App-Code verwenden.']);
    }
    $challenge = challenge_bytes($entry, 'get', $now);
    $id = b64u_decode($body['id'] ?? null);
    $clientData = b64u_decode($body['clientDataJSON'] ?? null);
    $authData = b64u_decode($body['authenticatorData'] ?? null);
    $signature = b64u_decode($body['signature'] ?? null);
    $userHandle = b64u_decode($body['userHandle'] ?? null);
    $i = $id === null ? null : find_passkey($state['passkeys'] ?? [], b64u_encode($id));
    $passkey = $i === null ? null : $state['passkeys'][$i];
    $count = $authData === null ? null : auth_sign_count($authData);
    $ok = $challenge !== null && $passkey !== null && $clientData !== null && $authData !== null
        && $signature !== null && $count !== null && $userHandle !== null
        && hash_equals((string) ($state['passkey_user'] ?? ''), b64u_encode($userHandle))
        && client_data_ok($clientData, 'webauthn.get', $challenge, passkey_origins($rp, request_host(), $TEST))
        && sign_count_ok((int) ($passkey['sign_count'] ?? 0), $count)
        // Zähler prüft sign_count_ok, darum ohne alten Stand; Nutzerprüfung und Anwesenheit verlangt
        && webauthn_try(fn () => webauthn($rp)->processGet($clientData, $authData, $signature,
            (string) ($passkey['public_key'] ?? ''), $challenge, null, true, true)) === true;
    if (!$ok) {
        $state = register_failure($state, $now, $ip);
        write_json($STATE_FILE, $state);
        $wait = is_locked($state, $now, $ip);
        json_out($wait > 0 ? 429 : 403, ['error' => $wait > 0 ? lock_message($wait)
            : 'Passkey nicht angenommen. Bitte noch einmal versuchen oder mit Passwort und App-Code anmelden.']);
    }
    $state['passkeys'][$i]['sign_count'] = max((int) ($passkey['sign_count'] ?? 0), $count);
    $state['passkeys'][$i]['last_used'] = date('c', $now);
    $state = register_success($state, $ip);
    write_json($STATE_FILE, $state);
    session_regenerate_id(true);
    $_SESSION['auth'] = true;
    $_SESSION['since'] = $_SESSION['seen'] = $now;
    $_SESSION['csrf'] = bin2hex(random_bytes(32));
    unset($_SESSION['fresh']);  // Anmeldung mit Passkey ist keine frische Bestätigung (Entscheid 16.12.2026)
    json_out(200, ['next' => safe_next($body['next'] ?? '')]);
}

if (!$loggedIn) {
    if (str_starts_with($route, 'api/')) {
        json_out(401, ['error' => 'Abgemeldet. Bitte Seite neu laden und anmelden.']);
    }
    $flash = $_SESSION['flash'] ?? [];
    unset($_SESSION['flash']);
    $wait = is_locked($state, $now, $ip);
    $next = preg_match('#^(de|fr|it)/[a-z0-9/-]*$#', $route) ? '/redaktion/' . $route : '';
    // Knopf «Mit Passkey anmelden» nur mit Passkeys unter diesem Host; passkey.js zeigt ihn, wenn
    // der Browser WebAuthn kann. Das Formular darunter geht auch ohne JavaScript.
    $passkey = $wait === 0 && passkey_login_rp($state) !== null;
    page('Anmelden', implode('', array_map(fn ($e) => '<p class="error">' . h($e) . '</p>', $flash))
        . ($wait > 0 ? '<p class="error">' . h(lock_message($wait)) . '</p>' : '')
        . ($passkey ? '<div class="passkey" data-passkey="anmelden" data-csrf="' . h($_SESSION['csrf']) . '" data-next="' . h($next) . '" hidden>'
            . '<button type="button" class="passkey-start">Mit Passkey anmelden</button>'
            . passkey_messages()
            . '<p class="small">Oder mit Passwort und App-Code:</p></div>' : '')
        . '<form method="post" action="/redaktion/anmelden">' . csrf_field()
        . '<input type="hidden" name="next" value="' . h($next) . '">'
        . '<label>Passwort <input name="password" type="password" autocomplete="current-password" required' . ($passkey ? '' : ' autofocus') . '></label>'
        . '<label>Code aus der App (oder Notfallcode) <input name="totp" autocomplete="one-time-code" required></label>'
        . '<button>Anmelden</button></form>', $wait > 0 ? 429 : 200, $passkey);
}

// ---------------------------------------------------------------- Angemeldet: API

if ($route === 'api/session') {
    json_out(200, ['mode' => 'server', 'user' => 'Redaktion', 'csrf' => $_SESSION['csrf']]);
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

// Amtlicher Text pro Session (Dashboard «Stelle im amtlichen Text markieren», python -m
// pipeline.texts dashboard --sources): wie ki-texte.json nur angemeldet, weil die Felder Namen
// enthalten können (.htaccess leitet auch /redaktion/quellen/… durch diese Datei). Session genau
// vier Ziffern, damit der Pfad nie aus quellen/ hinausführt.
if (preg_match('#^api/quelle/([0-9]{4})$#', $route, $m)) {
    if ($method !== 'GET') {
        json_out(405, ['error' => 'nur GET']);
    }
    $file = __DIR__ . "/quellen/{$m[1]}.json";
    if (!is_file($file)) {
        json_out(404, ['error' => "Noch kein amtlicher Text für Session {$m[1]}: entsteht beim nächsten Website-Lauf."]);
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
    // force translate hat in texte.yml eine eigene Warteschlange: wartet nicht hinter laufenden
    $busy = !($run['own_queue'] ?? false)
        && array_filter($runs, fn ($r) => is_array($r) && ($r['status'] ?? '') === 'in_progress') !== [];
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

// Passkey hinzufügen (Seite «Konto», passkey.js): nur angemeldet und nach frischer Bestätigung
if ($route === 'api/passkey/hinzufuegen-start') {
    api_post();
    $problem = passkey_add_problem($state);
    if ($problem === null && !is_fresh($_SESSION['fresh'] ?? null, $now)) {
        $problem = fresh_problem();
    }
    if ($problem !== null) {
        json_out(403, ['error' => $problem]);
    }
    $rp = passkey_add_rp($state);
    // Kennung des Kontos auf dem Gerät: zufällig, fest ab dem ersten Passkey
    $user = $state['passkey_user'] ?? ($_SESSION['passkey_user'] ??= b64u_encode(random_bytes(16)));
    $exclude = array_values(array_filter(array_map(fn ($pk) => b64u_decode($pk['id'] ?? null), $state['passkeys'] ?? [])));
    $wa = webauthn($rp);
    $args = $wa->getCreateArgs((string) b64u_decode($user), 'Redaktion', 'Politmap Redaktion', 120, 'required', 'required', null, $exclude);
    unset($args->publicKey->extensions);  // Beispiel-Erweiterung der Bibliothek, hier ohne Zweck
    $_SESSION['passkey_create'] = new_challenge('create', $wa->getChallenge()->getBinaryString(), $now) + ['user' => $user];
    json_out(200, ['publicKey' => $args->publicKey]);
}

if ($route === 'api/passkey/hinzufuegen') {
    api_post();
    $body = json_body();
    $entry = $_SESSION['passkey_create'] ?? null;
    unset($_SESSION['passkey_create']);  // einmal gültig
    $lock = lock_state(true);
    $state = read_json($STATE_FILE) ?? $state;
    $problem = passkey_add_problem($state);
    if ($problem === null && !is_fresh($_SESSION['fresh'] ?? null, $now)) {
        $problem = fresh_problem();
    }
    if ($problem !== null) {
        json_out(403, ['error' => $problem]);
    }
    $rp = passkey_add_rp($state);
    $challenge = challenge_bytes($entry, 'create', $now);
    $id = b64u_decode($body['id'] ?? null);
    $clientData = b64u_decode($body['clientDataJSON'] ?? null);
    $attestation = b64u_decode($body['attestationObject'] ?? null);
    if ($challenge === null) {
        json_out(400, ['error' => 'Die Anfrage ist abgelaufen (sie gilt 5 Minuten) oder schon verwendet. '
            . 'Bitte noch einmal «Passkey hinzufügen» wählen.']);
    }
    $data = $id !== null && $clientData !== null && $attestation !== null
        && is_string($entry['user'] ?? null)
        && client_data_ok($clientData, 'webauthn.create', $challenge, passkey_origins($rp, request_host(), $TEST))
        ? webauthn_try(fn () => webauthn($rp)->processCreate($clientData, $attestation, $challenge, true, true))
        : null;
    $pem = $data instanceof stdClass ? (string) $data->credentialPublicKey : '';
    if (!$data instanceof stdClass || !hash_equals((string) $data->credentialId, (string) $id)
        || $data->userVerified !== true || !(webauthn_try(fn () => openssl_pkey_get_public($pem)) instanceof OpenSSLAsymmetricKey)) {
        json_out(400, ['error' => 'Passkey nicht angenommen. Bitte noch einmal versuchen.']);
    }
    $passkeys = $state['passkeys'] ?? [];
    if (find_passkey($passkeys, b64u_encode($id)) !== null) {
        json_out(409, ['error' => 'Dieser Passkey ist schon eingerichtet.']);
    }
    $name = passkey_name($body['name'] ?? '', count($passkeys) + 1);
    $passkeys[] = [
        'id' => b64u_encode($id),
        'public_key' => $pem,
        'sign_count' => (int) ($data->signatureCounter ?? 0),
        'name' => $name,
        'created' => date('c', $now),
        'last_used' => null,
    ];
    $state['passkeys'] = $passkeys;
    $state['rp_id'] = $rp;
    $state['passkey_user'] = $state['passkey_user'] ?? $entry['user'];
    write_json($STATE_FILE, $state);
    $_SESSION['flash'] = ['Passkey «' . $name . '» hinzugefügt.'];
    json_out(200, ['message' => 'Passkey hinzugefügt.']);
}

if (str_starts_with($route, 'api/')) {
    json_out(404, ['error' => 'unbekannt']);
}

// ---------------------------------------------------------------- Angemeldet: Konto

if ($route === 'konto') {
    $messages = [];
    // Hinzufügen und Löschen von Passkeys nur mit frischer Bestätigung (is_fresh, Entscheid 16.12.2026)
    $fresh = is_fresh($_SESSION['fresh'] ?? null, $now);
    $needFresh = fn () => '<p class="error">' . h(isset($_SESSION['fresh'])
        ? 'Die Bestätigung ist abgelaufen (sie gilt 5 Minuten). Bitte unten unter «Bestätigen» mit Passwort und '
            . 'App-Code neu bestätigen und dann noch einmal löschen. Der Passkey gilt weiter.'
        : 'Zum Löschen zuerst unten unter «Bestätigen» mit Passwort und App-Code bestätigen (gilt 5 Minuten).') . '</p>';
    if ($method === 'POST') {
        check_csrf($_POST['csrf'] ?? null);
        $action = $_POST['action'] ?? '';
        if ($action === 'token') {
            // Nur das Token, nicht der Zustand: ohne Sperre, damit die Prüfung bei GitHub (bis 20 s)
            // keine Anmeldung aufhält; save_token schreibt atomar
            $token = trim((string) ($_POST['token'] ?? ''));
            $e = probe_token($token);
            if ($e === null) {
                save_token($token);
                $messages[] = '<p class="ok">Neues Token gespeichert und geprüft.</p>';
            } else {
                $messages[] = '<p class="error">' . h($e) . ' Das alte Token bleibt.</p>';
            }
        } elseif ($action === 'recovery') {
            // Wie «Bestätigen»: Zustand unter der Sperre neu lesen (sonst überschriebe eine parallele
            // Anfrage last_step, Passkeys oder Zähler), falsches Passwort zählt als Fehlversuch
            $lock = lock_state();
            $state = read_json($STATE_FILE) ?? $state;
            $wait = is_locked($state, $now, $ip);
            if ($wait > 0) {
                $messages[] = '<p class="error">' . h(lock_message($wait)) . '</p>';
            } elseif (!password_verify((string) ($_POST['password'] ?? ''), (string) $state['password'])) {
                $state = register_failure($state, $now, $ip);
                write_json($STATE_FILE, $state);
                $messages[] = '<p class="error">Passwort stimmt nicht.</p>';
            } else {
                $codes = new_recovery_codes();
                $state['recovery'] = array_map(fn ($c) => password_hash(normalize_recovery($c), PASSWORD_DEFAULT), $codes);
                write_json($STATE_FILE, $state);
                $messages[] = '<p class="ok">Neue Notfallcodes (die alten gelten nicht mehr):</p><ul class="codes">'
                    . implode('', array_map(fn ($c) => '<li><code>' . h($c) . '</code></li>', $codes)) . '</ul>';
            }
            flock($lock, LOCK_UN);
        } elseif ($action === 'bestaetigen') {
            // Frische Bestätigung: nur Passwort und App-Code, kein Notfallcode
            $lock = lock_state();
            $state = read_json($STATE_FILE) ?? $state;
            $wait = is_locked($state, $now, $ip);
            if ($wait > 0) {
                $messages[] = '<p class="error">' . h(lock_message($wait)) . '</p>';
            } else {
                $okPw = password_verify((string) ($_POST['password'] ?? ''), (string) $state['password']);
                $step = $okPw ? totp_verify((string) $state['totp'], (string) ($_POST['totp'] ?? ''), $now, (int) ($state['last_step'] ?? -1)) : null;
                if ($step !== null) {
                    $state['last_step'] = $step;
                    $state = register_success($state, $ip);
                    $_SESSION['fresh'] = $now;
                    $fresh = true;
                    $messages[] = '<p class="ok">Bestätigt. In den nächsten 5 Minuten lassen sich Passkeys hinzufügen und löschen.</p>';
                } else {
                    $state = register_failure($state, $now, $ip);
                    $messages[] = '<p class="error">Passwort oder Code stimmt nicht.</p>';
                }
                write_json($STATE_FILE, $state);
            }
            flock($lock, LOCK_UN);
        } elseif ($action === 'passkey-loeschen-frage') {
            // Zwischenschritt vor dem Löschen (WCAG 3.3.4): eigene Seite mit zweitem Formular
            $id = (string) ($_POST['id'] ?? '');
            $i = find_passkey($state['passkeys'] ?? [], $id);
            if ($i === null) {
                $messages[] = '<p class="error">Diesen Passkey gibt es nicht mehr.</p>';
            } elseif (!$fresh) {
                $messages[] = $needFresh();
            } else {
                $name = h((string) $state['passkeys'][$i]['name']);
                page('Passkey löschen', '<p>Den Passkey «' . $name . '» wirklich löschen? Danach gilt er für die '
                    . 'Anmeldung nicht mehr. Auf dem Gerät selbst bleibt er gespeichert, bis er dort entfernt wird.</p>'
                    . '<form method="post" action="/redaktion/konto">' . csrf_field()
                    . '<input type="hidden" name="action" value="passkey-loeschen"><input type="hidden" name="id" value="' . h($id) . '">'
                    . '<button>Ja, «' . $name . '» löschen</button></form>'
                    . '<p><a href="/redaktion/konto">Abbrechen, zurück zum Konto</a></p>');
            }
        } elseif ($action === 'passkey-umbenennen' || $action === 'passkey-loeschen') {
            $lock = lock_state();
            $state = read_json($STATE_FILE) ?? $state;
            $passkeys = $state['passkeys'] ?? [];
            $i = find_passkey($passkeys, (string) ($_POST['id'] ?? ''));
            if ($i === null) {
                $messages[] = '<p class="error">Diesen Passkey gibt es nicht mehr.</p>';
            } elseif ($action === 'passkey-umbenennen') {
                $passkeys[$i]['name'] = passkey_name($_POST['name'] ?? '', $i + 1);
                $messages[] = '<p class="ok">Passkey umbenannt in «' . h($passkeys[$i]['name']) . '».</p>';
            } elseif (!$fresh) {
                $messages[] = $needFresh();
                $i = null;  // nichts schreiben
            } else {
                $messages[] = '<p class="ok">Passkey «' . h((string) $passkeys[$i]['name']) . '» gelöscht. Er gilt nicht mehr.</p>';
                unset($passkeys[$i]);
            }
            if ($i !== null) {
                $state['passkeys'] = array_values($passkeys);
                if ($state['passkeys'] === []) {
                    unset($state['rp_id']);  // ohne Passkeys gilt beim nächsten wieder der Host der Anfrage
                }
                write_json($STATE_FILE, $state);
            }
            flock($lock, LOCK_UN);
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
    // Passkeys: Liste mit Umbenennen und Löschen (mit Zwischenschritt), darunter Bestätigen oder
    // Hinzufügen. Bestätigen auch, wenn sich keiner hinzufügen lässt: Löschen braucht es ebenso.
    $when = fn (mixed $c) => is_string($c) && strtotime($c) !== false ? date('d.m.Y H:i', strtotime($c)) : 'noch nie';
    $passkeys = $state['passkeys'] ?? [];
    $passkeyList = $passkeys === [] ? '<p>Noch kein Passkey eingerichtet.</p>' : '<ul class="passkeys">' . implode('', array_map(
        fn ($pk) => '<li><strong>' . h((string) $pk['name']) . '</strong><br><span class="small">erstellt '
            . h($when($pk['created'] ?? null)) . ', zuletzt genutzt ' . h($when($pk['last_used'] ?? null)) . '</span>'
            . '<form method="post" action="/redaktion/konto">' . csrf_field()
            . '<input type="hidden" name="action" value="passkey-umbenennen"><input type="hidden" name="id" value="' . h((string) $pk['id']) . '">'
            . '<label>Neuer Name für «' . h((string) $pk['name']) . '» <input name="name" maxlength="' . PASSKEY_NAME_MAX . '" autocomplete="off" required></label>'
            . '<button>Umbenennen</button></form>'
            . '<form method="post" action="/redaktion/konto">' . csrf_field()
            . '<input type="hidden" name="action" value="passkey-loeschen-frage"><input type="hidden" name="id" value="' . h((string) $pk['id']) . '">'
            . '<button class="secondary">«' . h((string) $pk['name']) . '» löschen …</button></form></li>',
        $passkeys
    )) . '</ul>';
    $problem = passkey_add_problem($state);
    $passkeyConfirm = $fresh || ($passkeys === [] && $problem !== null) ? ''
        : '<h3>Bestätigen</h3><p>Passkeys hinzufügen und löschen geht nur in den ersten 5 Minuten nach einer '
            . 'Bestätigung mit Passwort und App-Code (kein Notfallcode, kein Passkey).</p>'
            . '<form method="post" action="/redaktion/konto">' . csrf_field() . '<input type="hidden" name="action" value="bestaetigen">'
            . '<label>Passwort <input name="password" type="password" autocomplete="current-password" required></label>'
            . '<label>Code aus der App <input name="totp" inputmode="numeric" autocomplete="one-time-code" required></label>'
            . '<button>Bestätigen</button></form>';
    $passkeyAdd = match (true) {
        $problem !== null => '<p class="small">' . h($problem) . '</p>',
        !$fresh => '',
        default => '<h3>Passkey hinzufügen</h3>'
            . '<p class="small passkey-ohne">Dieser Browser kann hier keine Passkeys einrichten (oder JavaScript ist aus).</p>'
            . '<div class="passkey" data-passkey="hinzufuegen" data-csrf="' . h($_SESSION['csrf']) . '" hidden>'
            . '<label>Name (zum Wiedererkennen, höchstens ' . PASSKEY_NAME_MAX . ' Zeichen) <input class="passkey-name" maxlength="' . PASSKEY_NAME_MAX . '" autocomplete="off"></label>'
            . '<button type="button" class="passkey-start">Passkey hinzufügen</button>'
            . passkey_messages() . '</div>',
    };
    page('Konto', implode('', $messages)
        . '<p><a href="/redaktion/de/">Zurück zum Editor</a></p>'
        . '<h2>Passkeys</h2><p>Mit einem Passkey geht die Anmeldung ohne Passwort und App-Code, bestätigt mit '
        . 'Fingerabdruck, Gesicht oder PIN des Geräts. Passwort, App-Code und Notfallcodes gelten weiter.</p>'
        . $passkeyList . $passkeyConfirm . $passkeyAdd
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
        . '<h2>Abmelden</h2><form method="post" action="/redaktion/abmelden">' . csrf_field() . '<button>Abmelden</button></form>',
        200, $problem === null && $fresh);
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
