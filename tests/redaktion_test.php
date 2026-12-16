<?php
// Probe für deploy/redaktion/lib.php (Einmalcodes, Notfallcodes, Sperre, Entwürfe).
// Aufruf: php tests/redaktion_test.php (läuft in pytest über tests/test_redaktion.py)

declare(strict_types=1);

require __DIR__ . '/../deploy/redaktion/lib.php';

$failed = 0;
function check(bool $ok, string $name): void
{
    global $failed;
    echo ($ok ? 'ok   ' : 'FAIL ') . $name . "\n";
    if (!$ok) {
        $failed++;
    }
}

// RFC 6238, Anhang B (SHA-1, 8 Stellen, Schlüssel "12345678901234567890")
$key = '12345678901234567890';
$vectors = [59 => '94287082', 1111111109 => '07081804', 1111111111 => '14050471',
    1234567890 => '89005924', 2000000000 => '69279037', 20000000000 => '65353130'];
foreach ($vectors as $t => $want) {
    check(hotp($key, totp_step($t), 8) === $want, "RFC 6238 T=$t");
}
// RFC 4226, Anhang D (HOTP, 6 Stellen)
$hotp = ['755224', '287082', '359152', '969429', '338314', '254676', '287922', '162583', '399871', '520489'];
foreach ($hotp as $i => $want) {
    check(hotp($key, $i) === $want, "RFC 4226 Zähler $i");
}

// Base32 hin und zurück, auch mit Leerzeichen und Kleinbuchstaben
check(base32_encode($key) === 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ', 'Base32 kodieren');
check(base32_decode('gezd gnbv gy3t qojq gezd gnbv gy3t qojq') === $key, 'Base32 lesen');
$s = new_totp_secret();
check(strlen($s) === 32 && base32_encode(base32_decode($s)) === $s, 'neues Geheimnis 160 Bit');

// Prüfen mit Toleranz und Schutz gegen doppelte Verwendung
$secret = base32_encode($key);
$t = 1_700_000_000;
$code = hotp($key, totp_step($t));
check(totp_verify($secret, $code, $t) === totp_step($t), 'Code jetzt gültig');
check(totp_verify($secret, substr($code, 0, 3) . ' ' . substr($code, 3), $t) !== null, 'Code mit Leerzeichen');
check(totp_verify($secret, $code, $t + 30) !== null, 'Code 30 s später noch gültig');
check(totp_verify($secret, $code, $t + 90) === null, 'Code 90 s später ungültig');
check(totp_verify($secret, $code, $t, totp_step($t)) === null, 'Code nicht zweimal');
check(totp_verify($secret, '12345', $t) === null && totp_verify($secret, 'abcdef', $t) === null, 'Form falsch');

// Notfallcodes: einmal gültig, Schreibweise egal
$codes = new_recovery_codes(3);
check(count(array_unique($codes)) === 3 && preg_match('/^[a-z2-9]{5}-[a-z2-9]{5}$/', $codes[0]) === 1, 'Notfallcodes Form');
$hashes = array_map(fn ($c) => password_hash(normalize_recovery($c), PASSWORD_DEFAULT), $codes);
$rest = use_recovery_code($hashes, strtoupper(str_replace('-', ' ', $codes[1])));
check(is_array($rest) && count($rest) === 2, 'Notfallcode angenommen');
check(use_recovery_code($rest, $codes[1]) === null, 'Notfallcode nicht zweimal');
check(use_recovery_code($hashes, 'aaaaa-aaaaa') === null, 'falscher Notfallcode');

// Sperre nach fünf Fehlversuchen pro Adresse, nach zwanzig für alle
$state = [];
for ($i = 0; $i < MAX_FAILURES - 1; $i++) {
    $state = register_failure($state, $t, '1.2.3.4');
}
check(is_locked($state, $t, '1.2.3.4') === 0, 'vier Fehlversuche: noch offen');
$state = register_failure($state, $t, '1.2.3.4');
check(is_locked($state, $t, '1.2.3.4') === LOCK_SECONDS, 'fünf Fehlversuche: Adresse gesperrt');
check(is_locked($state, $t, '5.6.7.8') === 0, 'andere Adresse offen');
check(is_locked($state, $t + LOCK_SECONDS, '1.2.3.4') === 0, 'Sperre läuft ab');
check(!str_contains(json_encode($state), '1.2.3.4') && strlen($state['salt']) === 32, 'Adresse nur als Hash mit zufälligem Salz');
for ($i = 0; $i < MAX_FAILURES_ALL; $i++) {
    $state = register_failure($state, $t, "10.0.0.$i");
}
check(is_locked($state, $t, '5.6.7.8') === LOCK_SECONDS, 'zwanzig Fehlversuche: alle gesperrt');
$s0 = ['salt' => 'abc'];
$state = register_success($s0 + ['locks' => [client_key($s0, '9.9.9.9') => ['n' => 3, 'at' => $t]], 'failures' => 3], '9.9.9.9');
check(($state['locks'] ?? []) === [] && $state['failures'] === 0, 'Erfolg setzt Zähler zurück');

// Entwürfe: nur bekannte Seiten als Objekte
$h = str_repeat('a', 64);
check(validate_draft(['files' => ['about' => ['title' => ['de' => 'x']]], 'base' => ['about' => $h]])[1] === null, 'Entwurf gültig');
check(validate_draft(['files' => ['about' => ['title' => ['de' => 'x']]]])[1] !== null, 'Entwurf ohne Stand abgelehnt');
check(validate_draft(['files' => ['about' => ['t' => 1]], 'base' => ['about' => 'xyz']])[1] !== null, 'Stand ungültig abgelehnt');
check(validate_draft(['files' => ['../x' => []]])[1] !== null, 'Seite mit Pfad abgelehnt');
check(validate_draft(['files' => ['about' => 'x']])[1] !== null, 'Seite ohne Objekt abgelehnt');
check(validate_draft(['files' => ['about' => [1, 2]]])[1] !== null, 'Seite als Liste abgelehnt');
check(validate_draft(['files' => []])[1] !== null && validate_draft(null)[1] !== null, 'leer abgelehnt');
check(validate_draft(['files' => ['about' => ['t' => str_repeat('x', MAX_DRAFT_BYTES)]], 'base' => ['about' => $h]])[1] !== null, 'zu gross abgelehnt');
// Seiten wie in web/src/content/schema.json: sonst lehnt der Zugang Entwürfe einer neuen Datei ab
$schema = json_decode((string) file_get_contents(__DIR__ . '/../web/src/content/schema.json'), true);
check(array_keys($schema['pages']) === PAGES, 'Seiten wie im Schema');
check(is_draft_id(bin2hex(random_bytes(16))) && !is_draft_id('../zustand') && !is_draft_id(str_repeat('a', 31)), 'Entwurfsnummer');

// KI-Texte im Entwurf (Dashboard): Form, Ids, Hash, Textarten, Sprachen, Textlänge
$biz = fn (array $item) => validate_draft(['businesses' => ['20254111' => $item + ['base' => $h]]]);
$ok = $biz([
    'actions' => [['kind' => 'summary', 'action' => 'approve', 'languages' => ['de', 'fr', 'it']],
        ['kind' => 'summaryEasy', 'action' => 'reject'], ['kind' => 'teaser', 'action' => 'reset']],
    'edits' => [['kind' => 'summary', 'lang' => 'de', 'sentence' => 3, 'text' => 'Ein neuer Satz.', 'facts' => ['f2']],
        ['kind' => 'summary', 'lang' => 'fr', 'sentence' => 4, 'delete' => true]],
]);
check($ok[1] === null && $ok[0]['files'] === [] && count($ok[0]['businesses']['20254111']['actions']) === 3, 'KI-Entwurf gültig');
check(validate_draft(['files' => ['about' => ['t' => 'x']], 'base' => ['about' => $h],
    'businesses' => ['20254111' => ['base' => $h, 'actions' => [['kind' => 'teaser', 'action' => 'reject']]]]])[1] === null,
    'Seiten und KI-Texte zusammen');
$bad = [
    'Id mit Pfad' => validate_draft(['businesses' => ['../x' => ['base' => $h, 'actions' => [['kind' => 'teaser', 'action' => 'reject']]]]]),
    'Liste statt Objekt' => validate_draft(['businesses' => [['base' => $h]]]),
    'Hash fehlt' => $biz(['base' => 'abc', 'actions' => [['kind' => 'teaser', 'action' => 'reject']]]),
    'ohne Änderung' => $biz(['actions' => [], 'edits' => []]),
    'unbekannte Textart' => $biz(['actions' => [['kind' => 'title', 'action' => 'reject']]]),
    'unbekannte Aktion' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'publish']]]),
    'Freigabe ohne Sprache' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'approve', 'languages' => []]]]),
    'unbekannte Sprache' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'approve', 'languages' => ['en']]]]),
    'Sprache doppelt' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'approve', 'languages' => ['de', 'de']]]]),
    'Sprachen beim Ablehnen' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'reject', 'languages' => ['de']]]]),
    'Textart zweimal' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'reject'], ['kind' => 'teaser', 'action' => 'reset']]]),
    'fremdes Feld' => $biz(['actions' => [['kind' => 'teaser', 'action' => 'reject', 'note' => 'x']]]),
    'Satz 0' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 0, 'text' => 'x', 'facts' => []]]]),
    'Satznummer als Text' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => '1', 'text' => 'x', 'facts' => []]]]),
    'Satz leer' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => '  ', 'facts' => []]]]),
    'Satz zu lang' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => str_repeat('x', MAX_SENTENCE_CHARS + 1)]]]),
    'Zeilenumbruch' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => "a\nb"]]]),
    'Beleg ungültig' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'x', 'facts' => ['<f1>']]]]),
    'Löschen mit Text' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'delete' => true, 'text' => 'x']]]),
    'Satz zweimal' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'delete' => true],
        ['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'delete' => true]]]),
];
foreach ($bad as $name => $result) {
    check($result[1] !== null, "KI-Entwurf abgelehnt: $name");
}
check(mb_strlen(str_repeat('é', MAX_SENTENCE_CHARS)) === MAX_SENTENCE_CHARS
    && $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => str_repeat('é', MAX_SENTENCE_CHARS)]]])[1] === null,
    'Textlänge in Zeichen, nicht in Bytes');
$many = [];
for ($i = 1; $i <= MAX_BUSINESSES + 1; $i++) {
    $many[(string) (20250000 + $i)] = ['base' => $h, 'actions' => [['kind' => 'teaser', 'action' => 'reject']]];
}
check(validate_draft(['businesses' => $many])[1] !== null, 'zu viele Geschäfte abgelehnt');

// Läufe aus dem Dashboard
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary', 'summaryEasy'], 'force' => 'rewrite']);
check($e === null && $run['workflow'] === 'texte.yml' && $run['inputs'] === ['session' => '5215', 'ids' => '25.4111',
    'mode' => 'run', 'publish' => 'direct', 'force' => 'rewrite', 'kinds' => 'summary,summaryEasy'], 'Lauf neu schreiben');
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['20254111']]);
check($e === null && $run['inputs'] === ['session' => '5215', 'ids' => '20254111', 'mode' => 'run', 'publish' => 'direct'], 'Lauf Text schreiben');
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'force' => 'regenerate']);
check($e === null && $run['inputs']['force'] === 'regenerate' && !isset($run['inputs']['kinds']), 'Lauf von Grund auf neu');
[$run, $e] = validate_run(['type' => 'veroeffentlichen']);
check($e === null && $run['workflow'] === PUBLISH_RUN['workflow'] && $run['inputs'] === PUBLISH_RUN['inputs'], 'Datenlauf');
$badRuns = [
    'unbekannt' => ['type' => 'deploy'],
    'ohne Session' => ['type' => 'texte', 'ids' => ['25.4111']],
    'Session als Text' => ['type' => 'texte', 'session' => '5215', 'ids' => ['25.4111']],
    'ohne Geschäft' => ['type' => 'texte', 'session' => 5215, 'ids' => []],
    'Nummer mit Befehl' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111;rm']],
    'Textarten ohne force' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary']],
    'rewrite ohne Textarten' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'force' => 'rewrite'],
    'force unbekannt' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'force' => 'all'],
    'Textart unbekannt' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['title'], 'force' => 'rewrite'],
    'Datenlauf mit Eingaben' => ['type' => 'veroeffentlichen', 'inputs' => ['ziel_leeren' => 'true']],
    'fremdes Feld' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'publish' => 'pr'],
];
foreach ($badRuns as $name => $body) {
    check(validate_run($body)[1] !== null, "Lauf abgelehnt: $name");
}
check(waiting_run([['status' => 'in_progress'], ['status' => 'completed']]) === null, 'laufender Lauf wartet nicht');
check(waiting_run([['status' => 'completed'], ['status' => 'pending', 'id' => 7]])['id'] === 7, 'wartender Lauf erkannt');
check(run_state(['status' => 'queued']) === 'wartet' && run_state(['status' => 'in_progress']) === 'läuft'
    && run_state(['status' => 'completed', 'conclusion' => 'success']) === 'erfolgreich'
    && run_state(['status' => 'completed', 'conclusion' => 'failure']) === 'fehlgeschlagen'
    && run_state(['status' => 'completed', 'conclusion' => 'cancelled']) === 'abgebrochen', 'Status der Läufe');
check(run_summary(['html_url' => 'javascript:alert(1)', 'status' => 'completed'], 'texte.yml', 'KI-Texte')['url'] === null, 'nur Links auf GitHub');
// Rückmeldung nach dem Speichern je nach Teil: Seitentexte online, KI-Texte erst mit dem Datenlauf
$onlyPages = publish_message(['files' => ['about' => [], 'home' => []], 'base' => []], false);
check(str_contains($onlyPages, 'Seitentexte (about, home)') && str_contains($onlyPages, 'Danach sind sie online')
    && !str_contains($onlyPages, 'KI-Texte') && !str_contains($onlyPages, 'Datenlauf'), 'Rückmeldung nur Seitentexte');
$onlyKi = publish_message(['files' => [], 'base' => [], 'businesses' => ['1' => [], '2' => []]], false);
check(str_contains($onlyKi, 'KI-Texte von 2 Geschäften') && str_contains($onlyKi, 'nächsten Datenlauf')
    && !str_contains($onlyKi, 'Seitentexte') && !str_contains($onlyKi, 'online'), 'Rückmeldung nur KI-Texte');
$both = publish_message(['files' => ['data' => []], 'base' => [], 'businesses' => ['1' => []]], true);
check(str_contains($both, 'Seitentexte (data); KI-Texte von 1 Geschäft') && str_contains($both, 'Die Seitentexte sind danach online')
    && str_contains($both, 'die KI-Texte erscheinen') && str_contains($both, 'diese beginnt danach'), 'Rückmeldung beide Teile, laufende Übernahme');
check(array_keys(run_sources()) === ['texte.yml', 'inhalte.yml', PUBLISH_RUN['workflow']], 'Liste der Läufe');
// Textarten und Sprachen wie config/texts.yaml und das Dashboard (web/src/editor/kiModel.ts)
$model = (string) file_get_contents(__DIR__ . '/../web/src/editor/kiModel.ts');
check(str_contains($model, "KINDS = ['teaser', 'summary', 'summaryEasy'] as const") && str_contains($model, "LANGS = ['de', 'fr', 'it'] as const"), 'Textarten wie im Dashboard');

echo $failed === 0 ? "alle Proben bestanden\n" : "$failed Proben fehlgeschlagen\n";
exit($failed === 0 ? 0 : 1);
