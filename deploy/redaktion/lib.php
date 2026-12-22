<?php
// Bausteine des Redaktionszugangs (index.php): Einmalcodes nach RFC 6238, Passkeys, Zustand, Entwürfe.
// Ohne Ausgabe beim Einbinden, liest nur ki-vertrag.json; tests/redaktion_test.php prüft sie.

declare(strict_types=1);

const PAGES = ['home', 'nuggets', 'workshop', 'about', 'strategy', 'method', 'data'];
const TOTP_PERIOD = 30;
const TOTP_DIGITS = 6;
const MAX_FAILURES = 5;          // danach Sperre für diese Adresse
const MAX_FAILURES_ALL = 20;     // danach Sperre für alle
const LOCK_SECONDS = 900;        // 15 Minuten
const DRAFT_TTL = 7200;          // Entwurf abrufbar für 2 Stunden
const MAX_DRAFT_BYTES = 300000;  // alle Inhaltsdateien zusammen sind heute ~60 KB

// Passkeys (WebAuthn, Entscheid 16.12.2026): zusätzlich zu Passwort und App-Code
const PASSKEY_MAX = 10;          // höchstens so viele Passkeys
const PASSKEY_NAME_MAX = 40;     // Zeichen im Namen
const CHALLENGE_TTL = 300;       // Challenge einmal gültig, 5 Minuten
const FRESH_SECONDS = 300;       // Passkey hinzufügen oder löschen nur so lange nach einer Bestätigung

// KI-Texte im Entwurf (Dashboard, docs/inhalte.md): Textarten, Sprachen, harte Regeln und Grenzen
// aus der Vertragsdatei ki-vertrag.json neben dieser Datei, erzeugt aus config/texts.yaml
// (`monitor texts vertrag`). Fehlt sie oder ist sie ungültig, wirft das Einbinden eine
// RuntimeException, und index.php antwortet auf alles mit 503: nie ohne Grenzen speichern.
// Nicht aus ki-texte.json, damit die Prüfung nicht von einer fehlenden oder veralteten
// Dashboard-Datei abhängt. Hier zählen nur Form und Grösse; die Textregeln prüft inhalte.yml
// (pipeline.texts apply-draft).
function ki_contract(string $file): array
{
    $raw = is_file($file) ? file_get_contents($file) : false;
    $c = $raw === false ? null : json_decode($raw, true);
    if (!is_array($c)) {
        throw new RuntimeException('Die Vertragsdatei ki-vertrag.json fehlt oder ist nicht lesbar.');
    }
    $texts = fn ($v) => is_array($v) && $v !== [] && array_filter($v, fn ($x) => !is_string($x) || $x === '') === [];
    foreach (['kinds', 'languages', 'hardChecks', 'notOverridable'] as $key) {
        if (!$texts($c[$key] ?? null) || !array_is_list($c[$key])) {
            throw new RuntimeException("Die Vertragsdatei ki-vertrag.json ist ungültig ($key).");
        }
    }
    if (!$texts($c['sourceFields'] ?? null) || array_is_list($c['sourceFields'])) {
        throw new RuntimeException('Die Vertragsdatei ki-vertrag.json ist ungültig (sourceFields).');
    }
    foreach (['maxSentenceChars', 'maxNewFacts', 'maxTranslate', 'quoteMaxChars'] as $key) {
        if (!is_int($c[$key] ?? null) || $c[$key] < 1) {
            throw new RuntimeException("Die Vertragsdatei ki-vertrag.json ist ungültig ($key).");
        }
    }
    return $c;
}

(function (): void {
    $c = ki_contract(__DIR__ . '/ki-vertrag.json');
    define('KINDS', $c['kinds']);
    define('LANGS', $c['languages']);
    // Nie übersteuerbar: Ohne Satz gibt es nichts freizugeben, und die Website zeigt das Zitat eines
    // Belegs als amtlichen Wortlaut. HARD_CHECKS: die übrigen harten Regeln, nur sie darf eine
    // Freigabe übersteuern (override, seit config/texts.yaml 0.19.0).
    define('NOT_OVERRIDABLE', $c['notOverridable']);
    define('HARD_CHECKS', array_values(array_diff($c['hardChecks'], $c['notOverridable'])));
    define('MAX_SENTENCE_CHARS', $c['maxSentenceChars']);   // technische Obergrenze pro Satz
    // Neue Belege, im amtlichen Text markiert (facts im Entwurf): ref n1 bis n<MAX_NEW_FACTS>,
    // Feld aus SOURCE_FIELDS. Ob das Zitat im Feld steht und die Mindestlänge hat, prüft review.py.
    define('MAX_NEW_FACTS', $c['maxNewFacts']);             // neue Belege pro Geschäft
    define('MAX_QUOTE_CHARS', $c['quoteMaxChars']);         // Zeichen pro Zitat
    define('SOURCE_FIELDS', array_keys($c['sourceFields']));
    // So viele Geschäfte mit Übersetzung (translate) höchstens pro Entwurf, wie in inhalte.yml
    define('MAX_TRANSLATE', $c['maxTranslate']);
})();
// Grösse eines Entwurfs, nur hier geprüft
const MAX_BUSINESSES = 50;          // Geschäfte pro Entwurf
const MAX_EDITS = 60;               // bearbeitete Sätze pro Geschäft
const MAX_SENTENCE_NO = 50;         // höchste Satznummer (ab 1, wie in den Befunden)
const MAX_FACTS = 30;               // Belege pro Satz

// Läufe aus dem Dashboard (POST api/lauf). KI-Texte: texte.yml, immer run und direct.
const TEXTS_WORKFLOW = 'texte.yml';
// «Jetzt veröffentlichen»: Datenlauf, der alle Textänderungen auf main auf die Website bringt.
// publish an, slot leer, texte aus (ohne KI-Kosten); JSON-Wahrheitswerte wie im Auslöser.
const PUBLISH_RUN = ['workflow' => 'zeitplan.yml', 'inputs' => ['publish' => true, 'texte' => false]];
// Status eines Laufs, der noch auf seinen Start wartet (concurrency): Ein neuer Start derselben
// Gruppe verdrängte ihn, darum startet der Zugang dann nicht.
const WAITING = ['queued', 'pending', 'waiting', 'requested'];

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

// Entwurf aus dem Editor: Seitentexte (`files`, nur bekannte Seiten, jede ein JSON-Objekt) und
// KI-Texte (`businesses`, validate_businesses). Die inhaltliche Prüfung (Schema, Platzhalter,
// Sprachen, Ziffern, Textregeln) macht der Workflow inhalte.yml.
function validate_draft(mixed $body): array
{
    if (!is_array($body)) {
        return [null, 'Keine Änderungen übermittelt'];
    }
    $hasFiles = isset($body['files']) && $body['files'] !== [];
    $hasBusinesses = isset($body['businesses']) && $body['businesses'] !== [];
    if (!$hasFiles && !$hasBusinesses) {
        return [null, 'Keine Änderungen übermittelt'];
    }
    if ($hasFiles && !is_array($body['files'])) {
        return [null, 'Seitentexte: kein Objekt'];
    }
    $files = [];
    $base = [];
    foreach ($hasFiles ? $body['files'] : [] as $name => $doc) {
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
    $businesses = null;
    if ($hasBusinesses) {
        [$businesses, $error] = validate_businesses($body['businesses']);
        if ($error !== null) {
            return [null, $error];
        }
    }
    $draft = ['files' => $files, 'base' => $base] + ($businesses === null ? [] : ['businesses' => $businesses]);
    $json = json_encode($draft, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    if ($json === false || strlen($json) > MAX_DRAFT_BYTES) {
        return [null, 'Entwurf zu gross'];
    }
    return [$draft, null];
}

function only_keys(array $item, array $allowed): bool
{
    return array_diff(array_keys($item), $allowed) === [];
}

function lang_list(mixed $value): ?array
{
    if (!is_array($value) || !array_is_list($value)) {
        return null;
    }
    foreach ($value as $lang) {
        if (!is_string($lang) || !in_array($lang, LANGS, true)) {
            return null;
        }
    }
    return count(array_unique($value)) === count($value) ? $value : null;
}

// Übersteuern einer Freigabe (docs/texte.md, Entwurf übernehmen): {Sprache: [harte Regel, …]},
// nicht leer; jede Sprache bekannt und unter languages derselben Aktion, jede Liste nicht leer,
// jede Regel aus HARD_CHECKS (nie aus NOT_OVERRIDABLE) und je Sprache einmal. Bereinigt in der
// Folge von LANGS und HARD_CHECKS. Die Meldung wiederholt keinen unbekannten Wert.
function override_map(mixed $value, array $langs): array
{
    if (!is_array($value) || $value === [] || array_is_list($value)) {
        return [null, 'Übersteuern ohne Sprachen'];
    }
    foreach ($value as $lang => $checks) {
        if (!is_string($lang) || !in_array($lang, LANGS, true)) {
            return [null, 'Übersteuern mit unbekannter Sprache'];
        }
        if (!in_array($lang, $langs, true)) {
            return [null, "Übersteuern in $lang ohne Freigabe dieser Sprache"];
        }
        if (!is_array($checks) || !array_is_list($checks) || $checks === []) {
            return [null, "Übersteuern in $lang ohne Regeln"];
        }
        foreach ($checks as $check) {
            if (is_string($check) && in_array($check, NOT_OVERRIDABLE, true)) {
                return [null, "Übersteuern in $lang: $check lässt sich nie übersteuern"];
            }
            if (!is_string($check) || !in_array($check, HARD_CHECKS, true)) {
                return [null, "Übersteuern in $lang: nur harte Regeln (" . implode(', ', HARD_CHECKS) . ')'];
            }
        }
        if (count(array_unique($checks)) !== count($checks)) {
            return [null, "Übersteuern in $lang: Regel doppelt"];
        }
    }
    $out = [];
    foreach (LANGS as $lang) {
        if (isset($value[$lang])) {
            $out[$lang] = array_values(array_filter(HARD_CHECKS, fn ($c) => in_array($c, $value[$lang], true)));
        }
    }
    return [$out, null];
}

// Übersetzungsauftrag eines Geschäfts: {"session": 1000–9999, "kinds": [Textart, …]}, nur diese
// Schlüssel, Textarten aus KINDS je einmal und jede mit einer Bearbeitung in de im selben
// Entwurf ($deKinds: Textarten der Bearbeitungen in de, Text oder Löschen), keine, die derselbe
// Entwurf ablehnt oder aufhebt ($dropped). Bereinigt in der Folge von KINDS. Die Meldung
// wiederholt keinen unbekannten Wert.
function translate_order(mixed $value, array $deKinds, array $dropped = []): array
{
    if (!is_array($value) || $value === [] || array_is_list($value) || !only_keys($value, ['session', 'kinds'])) {
        return [null, 'Übersetzen: Form ungültig'];
    }
    $session = $value['session'] ?? null;
    if (!is_int($session) || $session < 1000 || $session > 9999) {
        return [null, 'Übersetzen: Session fehlt (vierstellige ID)'];
    }
    $kinds = $value['kinds'] ?? null;
    if (!is_array($kinds) || !array_is_list($kinds) || $kinds === []) {
        return [null, 'Übersetzen: Textarten fehlen'];
    }
    foreach ($kinds as $kind) {
        if (!is_string($kind) || !in_array($kind, KINDS, true)) {
            return [null, 'Übersetzen: Textarten nur aus ' . implode(', ', KINDS)];
        }
        if (!in_array($kind, $deKinds, true)) {
            return [null, "Übersetzen: $kind ohne Bearbeitung in de"];
        }
        if (in_array($kind, $dropped, true)) {
            return [null, "Übersetzen: $kind wird im selben Entwurf abgelehnt oder aufgehoben"];
        }
    }
    if (count(array_unique($kinds)) !== count($kinds)) {
        return [null, 'Übersetzen: Textart doppelt'];
    }
    return [['session' => $session, 'kinds' => array_values(array_filter(KINDS, fn ($k) => in_array($k, $kinds, true)))], null];
}

// KI-Texte im Entwurf (Bauplan Abschnitt 6): pro Geschäft die Basis (SHA-256 der Datei, die das
// Dashboard gelesen hat), Aktionen pro Textart (approve mit Sprachen und optional override,
// reject, reset), Bearbeitungen pro Satz (Text mit Belegen oder delete), optional neue Belege
// (facts, new_facts) und optional translate (fr und it danach neu übersetzen, translate_order;
// höchstens MAX_TRANSLATE Geschäfte). Nur Form und Grösse; ob die Basis zu main passt, ob neue
// Sätze lückenlos anhängen und was die Regeln danach sagen, prüft inhalte.yml (dazu braucht es
// die Datei mit der Zahl der Sätze).
function validate_businesses(mixed $part): array
{
    if (!is_array($part) || $part === [] || array_is_list($part)) {
        return [null, 'KI-Texte: keine Geschäfte übermittelt'];
    }
    if (count($part) > MAX_BUSINESSES) {
        return [null, 'KI-Texte: höchstens ' . MAX_BUSINESSES . ' Geschäfte pro Entwurf'];
    }
    $out = [];
    $translating = 0;
    foreach ($part as $id => $item) {
        $id = (string) $id;
        if (!preg_match('/^[1-9][0-9]{0,11}$/', $id)) {
            return [null, 'KI-Texte: unbekannte Geschäftsnummer ' . substr($id, 0, 20)];
        }
        $where = "Geschäft $id";
        if (!is_array($item) || array_is_list($item) || !only_keys($item, ['base', 'actions', 'edits', 'facts', 'translate'])) {
            return [null, "$where: Form ungültig"];
        }
        if (!is_string($item['base'] ?? null) || !preg_match('/^[a-f0-9]{64}$/', $item['base'])) {
            return [null, "$where: Stand fehlt. Bitte Dashboard neu laden."];
        }
        $actions = $item['actions'] ?? [];
        $edits = $item['edits'] ?? [];
        if (!is_array($actions) || !array_is_list($actions) || !is_array($edits) || !array_is_list($edits)) {
            return [null, "$where: Aktionen und Bearbeitungen als Liste"];
        }
        if ($actions === [] && $edits === []) {
            return [null, "$where: keine Änderung"];
        }
        if (count($edits) > MAX_EDITS) {
            return [null, "$where: höchstens " . MAX_EDITS . ' Bearbeitungen'];
        }
        $cleanActions = [];
        foreach ($actions as $a) {
            if (!is_array($a) || !only_keys($a, ['kind', 'action', 'languages', 'override'])
                || !in_array($a['kind'] ?? null, KINDS, true)
                || !in_array($a['action'] ?? null, ['approve', 'reject', 'reset'], true)) {
                return [null, "$where: Aktion ungültig"];
            }
            if (isset($cleanActions[$a['kind']])) {
                return [null, "$where: {$a['kind']} zweimal"];
            }
            $clean = ['kind' => $a['kind'], 'action' => $a['action']];
            if ($a['action'] === 'approve') {
                $langs = lang_list($a['languages'] ?? null);
                if ($langs === null || $langs === []) {
                    return [null, "$where: Freigabe ohne gültige Sprachen"];
                }
                $clean['languages'] = $langs;
                if (array_key_exists('override', $a)) {
                    [$override, $error] = override_map($a['override'], $langs);
                    if ($error !== null) {
                        return [null, "$where: {$a['kind']}: $error"];
                    }
                    $clean['override'] = $override;
                }
            } elseif (($a['languages'] ?? []) !== []) {
                return [null, "$where: Sprachen nur beim Freigeben"];
            } elseif (array_key_exists('override', $a)) {
                return [null, "$where: Übersteuern nur beim Freigeben"];
            }
            $cleanActions[$a['kind']] = $clean;
        }
        $cleanEdits = [];
        $seen = [];
        foreach ($edits as $e) {
            if (!is_array($e) || !only_keys($e, ['kind', 'lang', 'sentence', 'text', 'facts', 'delete'])
                || !in_array($e['kind'] ?? null, KINDS, true)
                || !in_array($e['lang'] ?? null, LANGS, true)
                || !is_int($e['sentence'] ?? null) || $e['sentence'] < 1 || $e['sentence'] > MAX_SENTENCE_NO) {
                return [null, "$where: Bearbeitung ungültig"];
            }
            $slot = "{$e['kind']}/{$e['lang']}/{$e['sentence']}";
            if (isset($seen[$slot])) {
                return [null, "$where: Satz $slot zweimal"];
            }
            $seen[$slot] = true;
            $clean = ['kind' => $e['kind'], 'lang' => $e['lang'], 'sentence' => $e['sentence']];
            if (array_key_exists('delete', $e)) {
                if ($e['delete'] !== true || array_key_exists('text', $e) || array_key_exists('facts', $e)) {
                    return [null, "$where: Löschen ohne Text"];
                }
                $clean['delete'] = true;
            } else {
                $text = $e['text'] ?? null;
                if (!is_string($text) || trim($text) === '' || mb_strlen($text) > MAX_SENTENCE_CHARS
                    || preg_match('/[\x00-\x1F\x7F]/u', $text) !== 0) {
                    return [null, "$where: Satz $slot leer, zu lang oder mit Steuerzeichen"];
                }
                $facts = $e['facts'] ?? [];
                if (!is_array($facts) || !array_is_list($facts) || count($facts) > MAX_FACTS
                    || count(array_unique($facts, SORT_REGULAR)) !== count($facts)) {
                    return [null, "$where: Belege zu Satz $slot ungültig"];
                }
                foreach ($facts as $fact) {
                    if (!is_string($fact) || !preg_match('/^[A-Za-z0-9_-]{1,16}$/', $fact)) {
                        return [null, "$where: Belege zu Satz $slot ungültig"];
                    }
                }
                $clean['text'] = $text;
                $clean['facts'] = $facts;
            }
            $cleanEdits[] = $clean;
        }
        $out[$id] = ['base' => $item['base'], 'actions' => array_values($cleanActions), 'edits' => $cleanEdits];
        // Fehlend, null und [] heissen: keine neuen Belege (wie review.py); dann ohne Feld facts
        if (($item['facts'] ?? null) !== null && $item['facts'] !== []) {
            [$newFacts, $error] = new_facts($item['facts'], $cleanEdits);
            if ($error !== null) {
                return [null, "$where: $error"];
            }
            $out[$id]['facts'] = $newFacts;
        } elseif (($error = new_fact_refs([], $cleanEdits)) !== null) {
            return [null, "$where: $error"];
        }
        if (array_key_exists('translate', $item)) {
            $deKinds = array_values(array_unique(array_map(fn ($e) => $e['kind'],
                array_filter($cleanEdits, fn ($e) => $e['lang'] === 'de'))));
            $dropped = array_keys(array_filter($cleanActions, fn ($a) => $a['action'] !== 'approve'));
            [$order, $error] = translate_order($item['translate'], $deKinds, $dropped);
            if ($error !== null) {
                return [null, "$where: $error"];
            }
            if (++$translating > MAX_TRANSLATE) {
                return [null, 'KI-Texte: höchstens ' . MAX_TRANSLATE . ' Geschäfte mit Übersetzung pro Entwurf'];
            }
            $out[$id]['translate'] = $order;
        }
    }
    return [$out, null];
}

// Neue Belege eines Geschäfts (Dashboard «Stelle im amtlichen Text markieren»):
//   [{"ref": "n1", "field": "submittedText", "quote": "…"}]
// höchstens MAX_NEW_FACTS; ref n1 bis n<MAX_NEW_FACTS> je einmal (ohne führende Null), field aus
// SOURCE_FIELDS, quote nicht leer, höchstens MAX_QUOTE_CHARS Zeichen, ohne Steuerzeichen. Jeder
// neue Beleg muss von einem Satz im selben Entwurf genannt werden, und ein Satz darf n… nur
// nennen, wenn er hier steht. Die Meldungen nennen weder Zitat noch unbekannte Werte.
function new_facts(mixed $value, array $edits): array
{
    if (!is_array($value) || !array_is_list($value)) {
        return [null, 'neue Belege als Liste'];
    }
    if (count($value) > MAX_NEW_FACTS) {
        return [null, 'höchstens ' . MAX_NEW_FACTS . ' neue Belege'];
    }
    $out = [];
    foreach ($value as $fact) {
        if (!is_array($fact) || array_is_list($fact) || !only_keys($fact, ['ref', 'field', 'quote'])
            || !is_string($fact['ref'] ?? null) || preg_match('/^n([1-9][0-9]*)$/', $fact['ref'], $m) !== 1
            || (int) $m[1] > MAX_NEW_FACTS) {
            return [null, 'neuer Beleg ungültig'];
        }
        $ref = $fact['ref'];
        if (isset($out[$ref])) {
            return [null, "neuer Beleg $ref zweimal"];
        }
        if (!in_array($fact['field'] ?? null, SOURCE_FIELDS, true)) {
            return [null, "neuer Beleg $ref: Feld unbekannt"];
        }
        $quote = $fact['quote'] ?? null;
        // leer auch bei nur Leerraum oder weichen Trennzeichen (stünde nach normalize in jedem Feld)
        if (!is_string($quote) || preg_match('/[^\s\p{Z}\x{0085}\x{00AD}\x{200B}]/u', $quote) !== 1
            || mb_strlen($quote) > MAX_QUOTE_CHARS
            || preg_match('/[\x00-\x1F\x7F]/u', $quote) !== 0) {
            return [null, "neuer Beleg $ref: Zitat leer, zu lang (höchstens " . MAX_QUOTE_CHARS . ' Zeichen) oder mit Steuerzeichen'];
        }
        $out[$ref] = ['ref' => $ref, 'field' => $fact['field'], 'quote' => $quote];
    }
    $error = new_fact_refs(array_keys($out), $edits);
    return $error === null ? [array_values($out), null] : [null, $error];
}

// Nennungen neuer Belege: jeder ref aus $refs von mindestens einem Satz, und kein Satz nennt
// ein n…, das nicht unter facts steht.
function new_fact_refs(array $refs, array $edits): ?string
{
    $named = [];
    foreach ($edits as $e) {
        foreach ($e['facts'] ?? [] as $fact) {
            if (preg_match('/^n[0-9]+$/', $fact)) {
                if (!in_array($fact, $refs, true)) {
                    return "Satz {$e['kind']}/{$e['lang']}/{$e['sentence']} nennt einen neuen Beleg, der im Entwurf fehlt";
                }
                $named[$fact] = true;
            }
        }
    }
    foreach ($refs as $ref) {
        if (!isset($named[$ref])) {
            return "neuer Beleg $ref wird von keinem Satz genannt";
        }
    }
    return null;
}

// Lauf aus dem Dashboard (Bauplan Abschnitt 7). Gibt Workflow, Eingaben und Bezeichnung zurück.
//   {"type": "texte", "session": 5215, "ids": ["25.4111"], "kinds": ["summary"], "force": "rewrite"}
//   {"type": "texte", "session": 5215, "ids": ["25.4111"], "kinds": ["summary"], "force": "translate"}
//   {"type": "veroeffentlichen"}
// kinds nur und immer mit force rewrite oder translate; ohne force schreibt texte.yml Geschäfte
// ohne Text. force translate (Knopf «fr und it neu übersetzen», seit config/texts.yaml 0.19.4)
// übersetzt fr und it der kinds aus der deutschen Fassung neu, nur für ein Geschäft (der Knopf
// gehört zu einer Textart eines Geschäfts); texte.yml gibt jedem solchen Lauf eine eigene
// Warteschlange.
function validate_run(mixed $body): array
{
    if (!is_array($body) || !in_array($body['type'] ?? null, ['texte', 'veroeffentlichen'], true)) {
        return [null, 'Unbekannter Lauf'];
    }
    if ($body['type'] === 'veroeffentlichen') {
        if (!only_keys($body, ['type'])) {
            return [null, 'Datenlauf ohne weitere Angaben'];
        }
        return [['workflow' => PUBLISH_RUN['workflow'], 'inputs' => PUBLISH_RUN['inputs'], 'label' => 'Datenlauf',
            'what' => 'Datenlauf'], null];
    }
    if (!only_keys($body, ['type', 'session', 'ids', 'kinds', 'force'])) {
        return [null, 'Lauf: unbekannte Angaben'];
    }
    $session = $body['session'] ?? null;
    if (!is_int($session) || $session < 1000 || $session > 9999) {
        return [null, 'Lauf: Session fehlt (vierstellige ID)'];
    }
    $ids = $body['ids'] ?? null;
    if (!is_array($ids) || !array_is_list($ids) || $ids === [] || count($ids) > 20) {
        return [null, 'Lauf: Geschäfte fehlen'];
    }
    foreach ($ids as $id) {
        if (!is_string($id) || !preg_match('/^[0-9]{1,12}(\.[0-9]{1,6})?$/', $id)) {
            return [null, 'Lauf: Geschäftsnummer ungültig'];
        }
    }
    $force = $body['force'] ?? '';
    if (!in_array($force, ['', 'rewrite', 'regenerate', 'translate'], true)) {
        return [null, 'Lauf: force ungültig'];
    }
    $kinds = $body['kinds'] ?? [];
    if (!is_array($kinds) || !array_is_list($kinds) || count(array_unique($kinds, SORT_REGULAR)) !== count($kinds)) {
        return [null, 'Lauf: Textarten ungültig'];
    }
    foreach ($kinds as $kind) {
        if (!in_array($kind, KINDS, true)) {
            return [null, 'Lauf: Textarten ungültig'];
        }
    }
    if (in_array($force, ['rewrite', 'translate'], true) !== ($kinds !== [])) {
        return [null, 'Lauf: Textarten nur und immer mit force rewrite oder translate'];
    }
    if ($force === 'translate' && count($ids) !== 1) {
        return [null, 'Lauf: fr und it neu übersetzen nur für ein Geschäft'];
    }
    $inputs = ['session' => (string) $session, 'ids' => implode(',', $ids), 'mode' => 'run', 'publish' => 'direct'];
    // kinds und force nur, wenn gesetzt: «Text schreiben lassen» braucht sie nicht
    if ($force !== '') {
        $inputs['force'] = $force;
    }
    if ($kinds !== []) {
        $inputs['kinds'] = implode(',', $kinds);
    }
    $what = 'KI-Texte für ' . implode(', ', $ids) . match ($force) {
        'rewrite' => ' (' . implode(', ', $kinds) . ' neu schreiben)',
        'regenerate' => ' (von Grund auf neu)',
        'translate' => ' (' . implode(', ', $kinds) . ': fr und it neu übersetzen)',
        default => '',
    };
    // own_queue: eigene Warteschlange in texte.yml (concurrency), wartet nicht hinter laufenden
    return [['workflow' => TEXTS_WORKFLOW, 'inputs' => $inputs, 'label' => 'KI-Texte', 'what' => $what,
        'own_queue' => $force === 'translate'], null];
}

// Workflows der Liste «Letzte Läufe» (GET api/laeufe)
function run_sources(): array
{
    return [TEXTS_WORKFLOW => 'KI-Texte', 'inhalte.yml' => 'Inhalte', PUBLISH_RUN['workflow'] => 'Datenlauf'];
}

// Rückmeldung nach POST api/publish, je nach übermitteltem Teil: Seitentexte sind nach der
// Übernahme online (Inhalte startet den Upload), KI-Texte erst mit dem nächsten Datenlauf.
// $busy: Ein Lauf «Inhalte» läuft schon, dieser beginnt danach.
function publish_message(array $draft, bool $busy): string
{
    $pages = array_keys($draft['files'] ?? []);
    $n = isset($draft['businesses']) ? count($draft['businesses']) : 0;
    $translate = count(array_filter($draft['businesses'] ?? [], fn ($b) => isset($b['translate'])));
    $parts = [];
    if ($pages !== []) {
        $parts[] = 'Seitentexte (' . implode(', ', $pages) . ')';
    }
    if ($n > 0) {
        $parts[] = 'KI-Texte von ' . $n . ($n === 1 ? ' Geschäft' : ' Geschäften');
    }
    $online = match (true) {
        $pages !== [] && $n > 0 => ' Die Seitentexte sind danach online; die KI-Texte erscheinen auf der Website erst '
            . 'mit dem nächsten Datenlauf oder mit «Jetzt veröffentlichen».',
        $pages !== [] => ' Danach sind sie online.',
        default => ' Auf der Website erscheinen sie erst mit dem nächsten Datenlauf oder mit «Jetzt veröffentlichen».',
    };
    $after = $translate > 0 ? ' Danach übersetzt die KI fr und it von ' . $translate
        . ($translate === 1 ? ' Geschäft' : ' Geschäften') . ' neu (Lauf «KI-Texte»).' : '';
    return 'Übermittelt: ' . implode('; ', $parts) . '. GitHub prüft die Texte und übernimmt sie nach main, '
        . 'wenn alles stimmt (meist 5 bis 10 Minuten).' . $after . $online
        . ($busy ? ' Eine frühere Übernahme läuft noch; diese beginnt danach.' : '');
}

// Erster Lauf, der noch auf seinen Start wartet, oder null
function waiting_run(array $runs): ?array
{
    foreach ($runs as $run) {
        if (is_array($run) && in_array($run['status'] ?? '', WAITING, true)) {
            return $run;
        }
    }
    return null;
}

function run_state(array $run): string
{
    $status = (string) ($run['status'] ?? '');
    if (in_array($status, WAITING, true)) {
        return 'wartet';
    }
    if ($status !== 'completed') {
        return 'läuft';
    }
    return match ((string) ($run['conclusion'] ?? '')) {
        'success' => 'erfolgreich',
        'cancelled' => 'abgebrochen',
        'skipped' => 'übersprungen',
        default => 'fehlgeschlagen',
    };
}

// ID des Laufs aus der Antwort auf den Start (return_run_details), oder null
function dispatched_run(string $body): ?int
{
    $json = json_decode($body, true);
    $id = is_array($json) ? ($json['workflow_run_id'] ?? null) : null;
    return is_int($id) && $id > 0 ? $id : null;
}

// Lauf-IDs aus der Anfrage (?inhalte=1,2): höchstens 20, nur Ziffern; null bei allem anderen
function asked_runs(mixed $text): ?array
{
    if ($text === '') {
        return [];
    }
    if (!is_string($text) || !preg_match('/^[1-9][0-9]{0,17}(,[1-9][0-9]{0,17}){0,19}$/D', $text)) {
        return null;
    }
    return array_values(array_unique(array_map('intval', explode(',', $text))));
}

// Ein Lauf für das Dashboard: nur ID, Bezeichnung, Status, Zeit und Link auf GitHub
function run_summary(array $run, string $workflow, string $label): array
{
    $url = (string) ($run['html_url'] ?? '');
    return [
        'id' => is_int($run['id'] ?? null) ? $run['id'] : null,
        'workflow' => $workflow,
        'label' => $label,
        'state' => run_state($run),
        'created' => is_string($run['created_at'] ?? null) ? $run['created_at'] : null,
        'url' => str_starts_with($url, 'https://github.com/') ? $url : null,
    ];
}

// ---------------------------------------------------------------- Passkeys

function b64u_encode(string $bytes): string
{
    return rtrim(strtr(base64_encode($bytes), '+/', '-_'), '=');
}

// Streng: nur das Alphabet von base64url ohne Auffüllzeichen, sonst null
function b64u_decode(mixed $text): ?string
{
    if (!is_string($text) || $text === '' || !preg_match('/^[A-Za-z0-9_-]+$/', $text) || strlen($text) % 4 === 1) {
        return null;
    }
    $bytes = base64_decode(strtr($text, '-_', '+/'), true);
    return $bytes === false ? null : $bytes;
}

// Host der Anfrage als RP-ID: klein, ohne Port und Schlusspunkt. Adressen aus Ziffern (IPv4,
// IPv6) und ungültige Namen geben null: WebAuthn verlangt einen Domainnamen.
function rp_host(string $host): ?string
{
    $host = strtolower(trim($host));
    if ($host === '' || str_starts_with($host, '[')) {
        return null;
    }
    $host = rtrim((string) preg_replace('/:\d{1,5}$/', '', $host), '.');
    if (strlen($host) > 253 || filter_var($host, FILTER_VALIDATE_IP) !== false
        || !preg_match('/^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$/', $host)) {
        return null;
    }
    return $host;
}

// Erlaubte Herkunft für Passkeys: genau https://<rp_id>, im Testmodus zusätzlich http mit dem
// Host der Anfrage (Testserver auf localhost), wie same_origin() in index.php.
function passkey_origins(string $rpId, string $hostHeader, bool $test): array
{
    $origins = ['https://' . $rpId];
    $host = strtolower(trim($hostHeader));
    if ($test && $rpId === 'localhost' && rp_host($host) === $rpId) {
        $origins[] = 'http://' . $host;
    }
    return $origins;
}

// Eigene Vorprüfung der Client-Daten vor der Bibliothek: Typ, Challenge und Herkunft genau
// (die Bibliothek nähme auch Unterdomains der RP-ID an), keine Einbettung in fremde Seiten.
function client_data_ok(string $json, string $type, string $challenge, array $origins): bool
{
    $data = json_decode($json, true);
    return is_array($data)
        && ($data['type'] ?? null) === $type
        && is_string($data['challenge'] ?? null) && hash_equals(b64u_encode($challenge), $data['challenge'])
        && is_string($data['origin'] ?? null) && in_array($data['origin'], $origins, true)
        && ($data['crossOrigin'] ?? false) !== true;
}

// Challenge für die Sitzung: 32 Zufallsbytes, Art (create oder get), Zeitpunkt
function new_challenge(string $kind, string $bytes, int $time): array
{
    return ['kind' => $kind, 'value' => b64u_encode($bytes), 'at' => $time];
}

// Challenge aus der Sitzung: Art passt, höchstens CHALLENGE_TTL alt. Gibt die Bytes oder null.
// Der Aufrufer entfernt sie vorher aus der Sitzung (einmal gültig).
function challenge_bytes(mixed $entry, string $kind, int $time): ?string
{
    if (!is_array($entry) || ($entry['kind'] ?? null) !== $kind || !is_int($entry['at'] ?? null)) {
        return null;
    }
    $age = $time - $entry['at'];
    $bytes = b64u_decode($entry['value'] ?? null);
    return $age >= 0 && $age <= CHALLENGE_TTL && $bytes !== null && strlen($bytes) === 32 ? $bytes : null;
}

// Frische Bestätigung für «Passkey hinzufügen» und «Passkey löschen» (Entscheid 16.12.2026): nur
// Passwort und App-Code (Formular «Bestätigen» oder Anmeldung), höchstens FRESH_SECONDS alt.
// Anmeldung mit Passkey oder Notfallcode zählt nicht: Ein Passkey soll keinen weiteren freischalten
// und sich nicht selbst schützen, ein Notfallcode ist für den Notfall.
function is_fresh(mixed $at, int $time): bool
{
    return is_int($at) && $time - $at >= 0 && $time - $at <= FRESH_SECONDS;
}

// Zähler der Signaturen (WebAuthn §7.2 Schritt 17): Ist einer der beiden Werte nicht 0, muss der
// neue grösser sein als der gespeicherte. Beide 0 heisst «Gerät ohne Zähler» und gilt.
function sign_count_ok(int $stored, int $new): bool
{
    return ($stored === 0 && $new === 0) || $new > $stored;
}

// Zähler aus den Authenticator-Daten (Bytes 33 bis 36, big-endian) oder null
function auth_sign_count(string $authData): ?int
{
    return strlen($authData) >= 37 ? unpack('N', substr($authData, 33, 4))[1] : null;
}

// Name eines Passkeys: ohne Steuer- und Formatzeichen, Leerraum zusammengefasst, höchstens
// PASSKEY_NAME_MAX Zeichen; leer wird «Passkey <n>». Ausgabe immer mit h().
function passkey_name(mixed $name, int $n): string
{
    $clean = is_string($name) ? preg_replace(['/\s+/u', '/[\p{Cc}\p{Cf}]/u', '/ {2,}/'], [' ', '', ' '], $name) : null;
    $clean = $clean === null ? '' : trim(mb_substr(trim($clean), 0, PASSKEY_NAME_MAX));
    return $clean === '' ? "Passkey $n" : $clean;
}

function find_passkey(array $passkeys, string $id): ?int
{
    foreach ($passkeys as $i => $pk) {
        if (is_array($pk) && is_string($pk['id'] ?? null) && hash_equals($pk['id'], $id)) {
            return $i;
        }
    }
    return null;
}

// Ziel nach der Anmeldung: nur Seiten des Editors, sonst der Editor auf Deutsch
function safe_next(mixed $next): string
{
    return is_string($next) && preg_match('#^/redaktion/(de|fr|it)/[a-z0-9/-]*$#', $next) ? $next : '/redaktion/de/';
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

// ---------------------------------------------------------------- Statusseite (M18)
// Seite «Status» (/redaktion/de/status/, docs/inhalte.md): index.php holt die Daten nach der
// Anmeldung über api/status von GitHub (Läufe, Jobs, Issues «Störung», Artefakte, Referenzfälle)
// und aus den Dateien der Website (data/status.json, data/abruf.json, pruefung.json), höchstens
// STATUS_TTL Sekunden zwischengespeichert. Hier nur das Zuschneiden auf das Nötige und die
// Auswahl für die Aktionen; was die Seite daraus macht, rechnet web/src/editor/statusModel.ts.

const STATUS_TTL = 60;           // Sekunden im Zwischenspeicher (redaktion-daten/status-cache.json)
const STATUS_BUDGET = 20;        // Sekunden für alle Abfragen bei GitHub zusammen
const STATUS_TIMEOUT = 6;        // Sekunden pro Abfrage
const STATUS_TODAY_PAGES = 3;    // Seiten zu 100 Läufen für «Läufe heute»
// Letzte Läufe auf main pro Workflow (Räte, Korrekte Daten, Sicherheit, Rollback)
const STATUS_RECENT = ['zeitplan.yml' => 10, 'deploy.yml' => 10, 'pruefen.yml' => 3, 'texte.yml' => 3,
    'inhalte.yml' => 3, 'nachkontrolle.yml' => 2, 'audit.yml' => 2];
const STATUS_LABEL = 'Störung';  // Label der Issues aus deploy/stoerung.py (config/stoerungen.yaml)
const STATUS_TEXT_MAX = 400;     // Zeichen aus dem Text eines Issues (Was, Nächste Aktion)
// «Upload wiederholen»: Website mit upload und force, wie der Nachversuch (config/stoerungen.yaml)
const UPLOAD_RUN = ['workflow' => 'deploy.yml', 'inputs' => ['upload' => true, 'force' => true]];
// «Rote Schritte neu starten»: nur Läufe mit diesem Ergebnis (GitHub startet sonst nichts neu),
// nie Läufe aus Pull Requests (auch pull_request_target) oder mit Code aus einem anderen Repo
const RERUN_CONCLUSIONS = ['failure', 'timed_out'];
const RERUN_EVENTS_NEVER = ['pull_request', 'pull_request_target'];
// «Früheren Stand holen»: Artefakt «website» eines erfolgreichen Website-Laufs auf main mit
// sauberem Upload, ohne den Stand online. deploy.yml behält die drei neusten höchstens 3 Tage
// (docs/betrieb.md).
const ROLLBACK_MAX = 2;
const STATUS_ISSUES_MAX = 10;    // offene Störungen, deren Verlauf gelesen wird (Behoben mit PR)
// Störungen: Bereiche und Nachversuch (config/stoerungen.yaml auf main, JSON-Schreibweise)
const STOERUNGEN_PATH = 'config/stoerungen.yaml';

// Zeitpunkt ISO (UTC, mit Z) oder null
function iso_or_null(mixed $value): ?string
{
    if (!is_string($value) || $value === '') {
        return null;
    }
    $t = strtotime($value);
    return $t === false ? null : gmdate('Y-m-d\TH:i:s\Z', $t);
}

// Beginn des Zürcher Tags von $time als ISO in UTC (Filter created der API)
function zurich_day_start(int $time): string
{
    $day = (new DateTimeImmutable('@' . $time))->setTimezone(new DateTimeZone('Europe/Zurich'))->setTime(0, 0);
    return $day->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s\Z');
}

function github_url(mixed $url): ?string
{
    return is_string($url) && str_starts_with($url, 'https://github.com/') ? $url : null;
}

// Workflow-Datei eines Laufs (path «.github/workflows/<datei>»), sonst null (z. B. dynamische
// Läufe von GitHub)
function run_workflow(array $run): ?string
{
    return preg_match('#^\.github/workflows/([A-Za-z0-9_.-]+\.ya?ml)(@|$)#', (string) ($run['path'] ?? ''), $m) ? $m[1] : null;
}

// Ein Lauf für die Statusseite: nur, was die Seite zeigt
function status_run(mixed $run): ?array
{
    if (!is_array($run) || !is_int($run['id'] ?? null)) {
        return null;
    }
    return [
        'id' => $run['id'],
        'workflow' => run_workflow($run),
        'name' => mb_substr((string) ($run['name'] ?? ''), 0, 80),
        'title' => mb_substr((string) ($run['display_title'] ?? ''), 0, 120),
        'event' => (string) ($run['event'] ?? ''),
        'branch' => (string) ($run['head_branch'] ?? ''),
        'status' => (string) ($run['status'] ?? ''),
        'conclusion' => is_string($run['conclusion'] ?? null) ? $run['conclusion'] : null,
        'created' => iso_or_null($run['created_at'] ?? null),
        'started' => iso_or_null($run['run_started_at'] ?? null),
        'updated' => iso_or_null($run['updated_at'] ?? null),
        'attempt' => (int) ($run['run_attempt'] ?? 1),
        'url' => github_url($run['html_url'] ?? null),
        // Repo, aus dem der Code des Laufs kommt (bei Pull Requests aus Forks ein fremdes)
        'repo' => is_string($run['head_repository']['full_name'] ?? null) ? mb_substr($run['head_repository']['full_name'], 0, 100) : null,
    ];
}

function status_runs(mixed $runs): array
{
    return is_array($runs) ? array_values(array_filter(array_map('status_run', $runs))) : [];
}

// Ein Job: Name, Zustand; Schritte nur für den Upload (Rauchtest)
function status_job(mixed $job): ?array
{
    if (!is_array($job) || !is_string($job['name'] ?? null)) {
        return null;
    }
    $out = [
        'name' => mb_substr($job['name'], 0, 120),
        'status' => (string) ($job['status'] ?? ''),
        'conclusion' => is_string($job['conclusion'] ?? null) ? $job['conclusion'] : null,
        'completed' => iso_or_null($job['completed_at'] ?? null),
    ];
    if ($job['name'] === 'upload' && is_array($job['steps'] ?? null)) {
        $out['steps'] = array_values(array_filter(array_map(
            fn ($s) => is_array($s) && is_string($s['name'] ?? null)
                ? ['name' => mb_substr($s['name'], 0, 80), 'conclusion' => is_string($s['conclusion'] ?? null) ? $s['conclusion'] : null]
                : null,
            $job['steps']
        )));
    }
    return $out;
}

// Zeile «**<Feld>:** …» aus dem Text eines Issues von deploy/stoerung.py, ohne Markdown-Links
function issue_field(string $body, string $field): ?string
{
    if (!preg_match('/^\*\*' . preg_quote($field, '/') . ':\*\*\s*(.+)$/mu', $body, $m)) {
        return null;
    }
    $text = preg_replace(['/\[([^\]]*)\]\([^)]*\)/u', '/[*_`<>]/u'], ['$1', ''], trim($m[1])) ?? '';
    return mb_substr(trim($text), 0, STATUS_TEXT_MAX);
}

// Issue «Störung: …»: Marker <!-- stoerung {...} --> (key «<Bereich>:<Klasse>», since, count,
// last_run) und die Zeilen «Was» und «Nächste Aktion». Pull Requests und Issues ohne Marker zählen
// trotzdem (von Hand angelegt), dann ohne Bereich und Klasse.
function status_issue(mixed $issue): ?array
{
    if (!is_array($issue) || isset($issue['pull_request']) || !is_int($issue['number'] ?? null)) {
        return null;
    }
    $body = (string) ($issue['body'] ?? '');
    $mark = preg_match('/<!-- stoerung (\{.*?\}) -->/s', $body, $m) ? json_decode($m[1], true) : null;
    $mark = is_array($mark) && is_string($mark['key'] ?? null) ? $mark : [];
    [$scope, $klass] = array_pad(explode(':', (string) ($mark['key'] ?? ''), 2), 2, null);
    return [
        'number' => $issue['number'],
        'title' => mb_substr((string) ($issue['title'] ?? ''), 0, 200),
        'url' => github_url($issue['html_url'] ?? null),
        'created' => iso_or_null($issue['created_at'] ?? null),
        'updated' => iso_or_null($issue['updated_at'] ?? null),
        'comments' => (int) ($issue['comments'] ?? 0),
        'scope' => is_string($scope) && preg_match('/^[a-z0-9-]{1,60}$/', $scope) ? $scope : null,
        'klass' => in_array($klass, ['A', 'B', 'C'], true) ? $klass : null,
        'since' => iso_or_null($mark['since'] ?? null),
        'count' => is_int($mark['count'] ?? null) ? $mark['count'] : null,
        'lastRun' => is_int($mark['last_run'] ?? null) ? $mark['last_run'] : null,
        'what' => issue_field($body, 'Was'),
        'action' => issue_field($body, 'Nächste Aktion'),
        'fix' => null, // issue_fix, aus dem Verlauf (index.php)
    ];
}

// Referenzfälle (checks/reference/cases.yaml): Fälle und wie viele von Hand bestätigt sind
// (checked_by nicht null). Ohne YAML-Bibliothek: nur Zeilen «- id:» und «checked_by:».
function reference_count(string $yaml): ?array
{
    $total = preg_match_all('/^\s*-\s+id:\s*\S+/m', $yaml);
    preg_match_all('/^\s*checked_by:\s*(.*?)\s*$/m', $yaml, $m);
    if ($total === 0 || count($m[1]) !== $total) {
        return null;
    }
    $open = count(array_filter($m[1], fn ($v) => in_array(strtolower(trim($v, " \"'")), ['', 'null', '~'], true)));
    return ['total' => $total, 'confirmed' => $total - $open];
}

// Kleinste Form der Dateien der Website (nur bekannte Felder)
function site_status(?array $s): ?array
{
    if ($s === null || !is_array($s['releases'] ?? null)) {
        return null;
    }
    return [
        'deployedAt' => iso_or_null($s['deployedAt'] ?? null),
        'checkedAt' => iso_or_null($s['checkedAt'] ?? null),
        'trigger' => is_string($s['trigger'] ?? null) ? mb_substr($s['trigger'], 0, 40) : null,
        'releases' => array_values(array_filter($s['releases'], fn ($t) => is_string($t) && preg_match('/^daten-(nr|sr)-leg\d+-\d{8}T\d{6}Z$/', $t))),
    ];
}

function site_abruf(?array $a): ?array
{
    if ($a === null) {
        return null;
    }
    $times = array_values(array_filter(is_array($a['sessionTimes'] ?? null) ? $a['sessionTimes'] : [], fn ($t) => is_string($t) && preg_match('/^\d\d:\d\d$/', $t)));
    $weekly = $a['weekly'] ?? null;
    $sessions = [];
    foreach (is_array($a['sessions'] ?? null) ? $a['sessions'] : [] as $s) {
        if (is_array($s) && in_array($s['council'] ?? null, ['nr', 'sr'], true)
            && preg_match('/^\d{4}-\d\d-\d\d$/', (string) ($s['start'] ?? '')) && preg_match('/^\d{4}-\d\d-\d\d$/', (string) ($s['end'] ?? ''))) {
            $sessions[] = ['council' => $s['council'], 'id' => (string) ($s['id'] ?? ''), 'start' => $s['start'], 'end' => $s['end']];
        }
    }
    return [
        'sessionTimes' => $times,
        'weekly' => is_array($weekly) && is_int($weekly['isoWeekday'] ?? null) && preg_match('/^\d\d:\d\d$/', (string) ($weekly['time'] ?? ''))
            ? ['isoWeekday' => $weekly['isoWeekday'], 'time' => $weekly['time']] : null,
        'sessions' => $sessions,
    ];
}

function site_pruefung(?array $p): ?array
{
    if ($p === null || !is_string($p['runAt'] ?? null)) {
        return null;
    }
    return [
        'runAt' => iso_or_null($p['runAt']),
        'lastCheckAt' => iso_or_null($p['lastCheckAt'] ?? null),
        'lastCheckOk' => is_bool($p['lastCheckOk'] ?? null) ? $p['lastCheckOk'] : null,
        'lastFullAt' => iso_or_null($p['lastFullAt'] ?? null),
    ];
}

// Letzter roter Lauf, der sich neu starten lässt: der neuste Lauf seines Workflows auf main ist
// fertig und rot (failure, timed_out). Ein neuerer Lauf desselben Workflows (auch grün oder
// laufend) schliesst ihn aus: Ein Neustart brächte sonst einen älteren Stand zurück. Läufe aus
// Pull Requests oder mit Code aus einem anderen Repo als $repo zählen nie.
function rerun_candidate(array $runs, string $repo): ?array
{
    $newest = [];
    foreach ($runs as $r) {
        if (!is_array($r) || ($r['branch'] ?? '') !== 'main' || ($r['workflow'] ?? null) === null
            || in_array($r['event'] ?? '', RERUN_EVENTS_NEVER, true) || ($r['repo'] ?? null) !== $repo) {
            continue;
        }
        $wf = $r['workflow'];
        if (!isset($newest[$wf]) || strcmp((string) $r['created'], (string) $newest[$wf]['created']) > 0
            || ($r['created'] === $newest[$wf]['created'] && $r['id'] > $newest[$wf]['id'])) {
            $newest[$wf] = $r;
        }
    }
    $red = array_filter($newest, fn ($r) => ($r['status'] ?? '') === 'completed' && in_array($r['conclusion'] ?? '', RERUN_CONCLUSIONS, true));
    usort($red, fn ($a, $b) => strcmp((string) $b['created'], (string) $a['created']));
    return $red[0] ?? null;
}

// Sauberer Upload: Job «upload» grün, Schritt «Hochladen» grün und weder «Upload einordnen» noch
// «Rauchtest einordnen» gelaufen (sonst endete ein Fehler der Klasse B grün mit Hinweis, und die
// Dateien sind nicht oder nicht geprüft online). $jobs: status_job eines Website-Laufs.
function upload_clean(?array $jobs): bool
{
    foreach ($jobs ?? [] as $job) {
        if (($job['name'] ?? '') !== 'upload' || ($job['conclusion'] ?? null) !== 'success') {
            continue;
        }
        $step = [];
        foreach ($job['steps'] ?? [] as $s) {
            $step[$s['name']] = $s['conclusion'];
        }
        $ran = fn (string $name) => !in_array($step[$name] ?? null, [null, 'skipped'], true);
        return ($step['Hochladen'] ?? null) === 'success' && !$ran('Upload einordnen') && !$ran('Rauchtest einordnen');
    }
    return false;
}

// Artefakte «website» von main, nicht abgelaufen: Run-ID => Zeitpunkt (ISO), neuste zuerst
function website_builds(array $artifacts): array
{
    $builds = [];
    foreach ($artifacts as $a) {
        $run = is_array($a) ? ($a['workflow_run'] ?? null) : null;
        if (!is_array($a) || ($a['name'] ?? '') !== 'website' || ($a['expired'] ?? true) !== false
            || !is_array($run) || !is_int($run['id'] ?? null) || ($run['head_branch'] ?? '') !== 'main') {
            continue;
        }
        $builds[$run['id']] = iso_or_null($a['created_at'] ?? null) ?? '';
    }
    arsort($builds, SORT_STRING);
    return $builds;
}

// Welcher Build online ist: deployedAt aus data/status.json der Website (Zeitpunkt des Baus;
// ein Rollback lädt die status.json des früheren Baus mit hoch, ein Lauf ohne neue Daten ändert
// nur checkedAt). Online ist der Build, dessen Artefakt als erstes nach deployedAt entstand,
// wenn sein Lauf vor deployedAt begann. null: nicht bestimmbar (status.json fehlt, Artefakt
// abgelaufen oder Lauf nicht unter den gelesenen).
function online_build(array $builds, array $deployRuns, ?string $deployedAt): ?int
{
    if ($deployedAt === null) {
        return null;
    }
    $after = array_filter($builds, fn ($t) => $t !== '' && strcmp($t, $deployedAt) >= 0);
    if ($after === []) {
        return null;
    }
    asort($after, SORT_STRING);
    $id = array_key_first($after);
    foreach ($deployRuns as $r) {
        if (($r['id'] ?? null) === $id && is_string($r['created'] ?? null) && strcmp($r['created'], $deployedAt) <= 0) {
            return $id;
        }
    }
    return null;
}

// Frühere Stände für den Rollback: Artefakte «website» (nicht abgelaufen) erfolgreicher
// Website-Läufe auf main mit sauberem Upload, neuste zuerst, ohne den Build online ($online,
// online_build), höchstens ROLLBACK_MAX. $deployRuns: status_runs der letzten Läufe von
// deploy.yml, $jobs: Run-ID (Text) => status_job dieser Läufe.
function rollback_candidates(array $artifacts, array $deployRuns, array $jobs, ?int $online): array
{
    $ok = [];
    foreach ($deployRuns as $r) {
        if (($r['workflow'] ?? null) === 'deploy.yml' && ($r['branch'] ?? '') === 'main'
            && ($r['status'] ?? '') === 'completed' && ($r['conclusion'] ?? '') === 'success'
            && upload_clean($jobs[(string) $r['id']] ?? null)) {
            $ok[$r['id']] = $r;
        }
    }
    $out = [];
    foreach (array_keys(website_builds($artifacts)) as $id) {
        if ($id !== $online && isset($ok[$id]) && count($out) < ROLLBACK_MAX) {
            $out[] = ['id' => $id, 'created' => $ok[$id]['created'], 'url' => $ok[$id]['url']];
        }
    }
    return $out;
}

// config/stoerungen.yaml (JSON-Schreibweise, Kommentare nur als ganze Zeilen mit #, wie
// deploy/stoerung.py sie liest): Bereiche mit Titel und Workflow des Nachversuchs (retry, nur
// Klasse B) und die Wartezeit des Nachversuchs. null: Form unbekannt.
function stoerungen_config(string $text): ?array
{
    $lines = array_filter(explode("\n", $text), fn ($l) => !str_starts_with(ltrim($l), '#'));
    $cfg = json_decode(implode("\n", $lines), true);
    if (!is_array($cfg) || !is_array($cfg['scopes'] ?? null) || !is_int($cfg['retry_minutes'] ?? null)) {
        return null;
    }
    $scopes = [];
    foreach ($cfg['scopes'] as $name => $scope) {
        if (is_string($name) && preg_match('/^[a-z0-9-]{1,60}$/', $name) && is_array($scope)) {
            $retry = $scope['retry'] ?? null;
            $scopes[$name] = [
                'title' => mb_substr((string) ($scope['title'] ?? ''), 0, 80),
                'retry' => is_string($retry) && preg_match('/^[a-z0-9_-]+\.ya?ml$/', $retry) ? $retry : null,
            ];
        }
    }
    return ['version' => mb_substr((string) ($cfg['version'] ?? ''), 0, 20), 'retryMinutes' => $cfg['retry_minutes'], 'scopes' => $scopes];
}

// Verlauf eines Issues (API timeline): der zuletzt gemergte Pull Request aus $repo, der auf das
// Issue verweist («Behoben, Bestätigung offen», solange der nächste Lauf aussteht). Nur Nummer,
// Zeitpunkt und Link, keine Personen.
function issue_fix(array $timeline, string $repo): ?array
{
    $best = null;
    foreach ($timeline as $e) {
        $src = is_array($e) && ($e['event'] ?? '') === 'cross-referenced' ? ($e['source']['issue'] ?? null) : null;
        $merged = is_array($src) ? iso_or_null($src['pull_request']['merged_at'] ?? null) : null;
        if ($merged === null || !is_int($src['number'] ?? null) || ($src['repository']['full_name'] ?? null) !== $repo) {
            continue;
        }
        if ($best === null || strcmp($merged, $best['merged']) > 0) {
            $best = ['number' => $src['number'], 'merged' => $merged, 'url' => github_url($src['html_url'] ?? null)];
        }
    }
    return $best;
}

// Aktion der Statusseite (POST api/aktion). Eingaben fest verdrahtet: veroeffentlichen (wie das
// Dashboard KI-Texte), upload (Website mit upload und force), rerun (rote Jobs eines Laufs) und
// rollback (früherer Website-Stand) mit Run-ID; welche Run-ID gilt, prüft index.php bei GitHub.
function validate_action(mixed $body): array
{
    $type = is_array($body) ? ($body['type'] ?? null) : null;
    if (!in_array($type, ['veroeffentlichen', 'upload', 'rerun', 'rollback'], true)) {
        return [null, 'Unbekannte Aktion'];
    }
    if (in_array($type, ['veroeffentlichen', 'upload'], true)) {
        return only_keys($body, ['type']) ? [['type' => $type], null] : [null, 'Aktion ohne weitere Angaben'];
    }
    $run = $body['run'] ?? null;
    if (!only_keys($body, ['type', 'run']) || !is_int($run) || $run < 1) {
        return [null, 'Aktion: Lauf fehlt'];
    }
    return [['type' => $type, 'run' => $run], null];
}

// ---------------------------------------------------------------- Statusseite von Metanet (M17)
// Das Hosting sieht keine Secrets von GitHub: Den Stand liest deploy/metanet.py in GitHub Actions
// (Überwachung, an Sessionstagen «Prüfen») und legt ihn bereinigt als Artefakt metanet-status ab
// (Datei metanet.json im Zip). index.php holt das neuste davon von main; hier nur Auswahl,
// Entpacken und Zuschneiden auf bekannte Felder. Ohne Artefakt bleibt der Platzhalter.

const METANET_ARTIFACT = 'metanet-status';
const METANET_FILE = 'metanet.json';
const METANET_ZIP_MAX = 262144;   // Bytes des Zips (die Datei hat wenige KB)
const METANET_STATES = ['ok', 'eingeschraenkt', 'ausfall', 'wartung', 'unbekannt'];
const METANET_PROBLEMS = ['nicht_eingerichtet', 'nicht_erreichbar', 'nicht_lesbar', 'komponente_fehlt'];
const METANET_ROLES = ['server', 'network', 'dns'];

// Neustes gültiges Artefakt metanet-status aus einem Lauf auf main: id und Zeitpunkt, sonst null
function metanet_artifact(array $artifacts): ?array
{
    $best = null;
    foreach ($artifacts as $a) {
        $run = is_array($a) ? ($a['workflow_run'] ?? null) : null;
        if (!is_array($a) || ($a['name'] ?? '') !== METANET_ARTIFACT || ($a['expired'] ?? true) !== false
            || !is_int($a['id'] ?? null) || !is_array($run) || ($run['head_branch'] ?? '') !== 'main') {
            continue;
        }
        $at = iso_or_null($a['created_at'] ?? null) ?? '';
        if ($best === null || strcmp($at, $best['created']) > 0) {
            $best = ['id' => $a['id'], 'created' => $at];
        }
    }
    return $best;
}

// Adresse aus der Antwort «302 Found» der API (Location), nur https (im Testmodus auch
// http://127.0.0.1): dorthin geht die zweite Anfrage ohne Token
function artifact_location(array $headers, bool $test): ?string
{
    foreach ($headers as $line) {
        if (preg_match('/^Location:\s*(\S+)\s*$/i', (string) $line, $m)) {
            $url = $m[1];
            if (str_starts_with($url, 'https://') || ($test && str_starts_with($url, 'http://127.0.0.1:'))) {
                return $url;
            }
            return null;
        }
    }
    return null;
}

// metanet.json aus dem Zip des Artefakts (ohne Erweiterung zip); null bei kaputtem Zip oder zu gross
function metanet_from_zip(string $bytes): ?array
{
    if ($bytes === '' || strlen($bytes) > METANET_ZIP_MAX) {
        return null;
    }
    $text = zip_entry($bytes, METANET_FILE, METANET_ZIP_MAX);
    return $text === null ? null : metanet_status(json_decode($text, true));
}

// Eine Datei aus einem Zip lesen, ohne die PHP-Erweiterung zip (auf dem Hosting nicht sicher da):
// Verzeichnis am Ende des Zips, Eintrag mit genau diesem Namen, gespeichert (0) oder deflate (8,
// gzinflate aus zlib), Grösse höchstens $max, Prüfsumme CRC-32 wie im Verzeichnis. Sonst null.
function zip_entry(string $bytes, string $name, int $max): ?string
{
    $len = strlen($bytes);
    $eocd = strrpos(substr($bytes, max(0, $len - 22 - 65535)), "PK\x05\x06");
    if ($eocd === false) {
        return null;
    }
    $eocd += max(0, $len - 22 - 65535);
    if ($eocd + 22 > $len) {
        return null;
    }
    $end = unpack('vcount/Vsize/Voffset', substr($bytes, $eocd + 10, 10));
    $pos = $end['offset'];
    for ($i = 0; $i < min($end['count'], 1000); $i++) {
        if ($pos + 46 > $len || substr($bytes, $pos, 4) !== "PK\x01\x02") {
            return null;
        }
        $e = unpack('vmethod/vtime/vdate/Vcrc/Vcsize/Vusize/vnlen/vxlen/vclen/vdisk/vint/Vext/Vlocal', substr($bytes, $pos + 10, 36));
        $entry = substr($bytes, $pos + 46, $e['nlen']);
        $pos += 46 + $e['nlen'] + $e['xlen'] + $e['clen'];
        if ($entry !== $name) {
            continue;
        }
        if ($e['usize'] > $max || $e['csize'] > $max || $e['csize'] === 0xFFFFFFFF) {
            return null;
        }
        $local = $e['local'];
        if ($local + 30 > $len || substr($bytes, $local, 4) !== "PK\x03\x04") {
            return null;
        }
        $h = unpack('vnlen/vxlen', substr($bytes, $local + 26, 4));
        $start = $local + 30 + $h['nlen'] + $h['xlen'];
        if ($start + $e['csize'] > $len) {
            return null;
        }
        $data = substr($bytes, $start, $e['csize']);
        if ($e['method'] === 0) {
            $text = $data;
        } elseif ($e['method'] === 8 && function_exists('gzinflate')) {
            $text = @gzinflate($data, $max);
        } else {
            return null;
        }
        if (!is_string($text) || strlen($text) !== $e['usize'] || (crc32($text) & 0xFFFFFFFF) !== $e['crc']) {
            return null;
        }
        return $text;
    }
    return null;
}

function metanet_text(mixed $value, int $max = 160): string
{
    $text = preg_replace('/[\x00-\x1f\x7f<>]/u', ' ', is_string($value) ? $value : '') ?? '';
    return mb_substr(trim(preg_replace('/\s+/u', ' ', $text) ?? ''), 0, $max);
}

function metanet_entry(mixed $e): ?array
{
    if (!is_array($e) || !in_array($e['kind'] ?? null, ['wartung', 'stoerung'], true)) {
        return null;
    }
    $title = metanet_text($e['title'] ?? null);
    return $title === '' ? null : [
        'kind' => $e['kind'],
        'title' => $title,
        'start' => iso_or_null($e['start'] ?? null),
        'end' => iso_or_null($e['end'] ?? null),
        'phase' => in_array($e['phase'] ?? null, ['laufend', 'angekuendigt', 'vorbei'], true) ? $e['phase'] : 'vorbei',
        'affects' => array_values(array_intersect(METANET_ROLES, is_array($e['affects'] ?? null) ? $e['affects'] : [])),
    ];
}

// Datei von deploy/metanet.py (schema 1) auf bekannte Felder zuschneiden; null: Form unbekannt
function metanet_status(mixed $m): ?array
{
    if (!is_array($m) || ($m['schema'] ?? null) !== 1 || !is_bool($m['readable'] ?? null)) {
        return null;
    }
    $at = iso_or_null($m['fetchedAt'] ?? null);
    if ($at === null) {
        return null;
    }
    $state = fn ($v) => in_array($v, METANET_STATES, true) ? $v : null;
    $list = fn ($v, int $n) => array_slice(array_values(array_filter(array_map('metanet_entry', is_array($v) ? $v : []))), 0, $n);
    $pause = $m['pause'] ?? null;
    return [
        'fetchedAt' => $at,
        'readable' => $m['readable'],
        'problem' => in_array($m['problem'] ?? null, METANET_PROBLEMS, true) ? $m['problem'] : null,
        'mode' => in_array($m['mode'] ?? null, ['verschieben', 'anzeigen'], true) ? $m['mode'] : null,
        'server' => $state($m['server'] ?? null),
        'network' => $state($m['network'] ?? null),
        'dns' => $state($m['dns'] ?? null),
        'maintenance' => $list($m['maintenance'] ?? null, 5),
        'messages' => $list($m['messages'] ?? null, 5),
        'pause' => is_array($pause) && in_array($pause['kind'] ?? null, ['wartung', 'stoerung'], true) ? [
            'kind' => $pause['kind'],
            'until' => iso_or_null($pause['until'] ?? null),
            'affects' => array_values(array_intersect(['server', 'network'], is_array($pause['affects'] ?? null) ? $pause['affects'] : [])),
        ] : null,
    ];
}

// Link «Statusseite von Metanet öffnen»: Adresse aus redaktion-daten/metanet-statusseite.txt auf
// dem Hosting (nicht im Repo), nur https ohne Zugangsangaben, sonst null
function metanet_page_url(mixed $text): ?string
{
    $url = is_string($text) ? trim($text) : '';
    return preg_match('#^https://[A-Za-z0-9.-]+(/[A-Za-z0-9._~/-]*)?$#', $url) ? $url : null;
}
