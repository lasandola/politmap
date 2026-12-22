<?php
// Probe für deploy/redaktion/lib.php (Einmalcodes, Notfallcodes, Sperre, Entwürfe, Passkeys,
// Statusseite).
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
// Harte Regeln übersteuern (override, seit config/texts.yaml 0.19.0): nur beim Freigeben, pro
// freigegebener Sprache eine Liste harter Regeln; bereinigt in der Folge von LANGS und HARD_CHECKS
$approve = fn (array $extra, array $langs = ['de', 'fr']) => $biz(['actions' => [['kind' => 'summary', 'action' => 'approve', 'languages' => $langs] + $extra]]);
$over = $approve(['override' => ['fr' => ['fact_marker', 'sentence_without_fact'], 'de' => ['fact_marker']]]);
check($over[1] === null && $over[0]['businesses']['20254111']['actions'][0] === ['kind' => 'summary', 'action' => 'approve',
    'languages' => ['de', 'fr'], 'override' => ['de' => ['fact_marker'], 'fr' => ['sentence_without_fact', 'fact_marker']]], 'Übersteuern gültig, bereinigt');
check(json_encode($over[0]['businesses']['20254111']['actions'][0]['override']) === '{"de":["fact_marker"],"fr":["sentence_without_fact","fact_marker"]}',
    'Übersteuern bleibt ein Objekt');
check($approve([])[0]['businesses']['20254111']['actions'][0] === ['kind' => 'summary', 'action' => 'approve', 'languages' => ['de', 'fr']],
    'Freigabe ohne Übersteuern ohne Feld override');
check($approve(['override' => ['it' => HARD_CHECKS]], ['it'])[1] === null, 'jede harte Regel lässt sich nennen');
$badOverride = [
    'leer' => ['override' => []],
    'Liste statt Objekt' => ['override' => [['fact_marker']]],
    'Text statt Objekt' => ['override' => 'fact_marker'],
    'unbekannte Sprache' => ['override' => ['en' => ['fact_marker']]],
    'Sprache ohne Freigabe' => ['override' => ['it' => ['fact_marker']]],
    'Regeln leer' => ['override' => ['de' => []]],
    'Regeln als Text' => ['override' => ['de' => 'fact_marker']],
    'Regeln als Objekt' => ['override' => ['de' => ['a' => 'fact_marker']]],
    'weiche Regel' => ['override' => ['de' => ['number_not_in_quotes']]],
    'Hinweis seit 0.22.0' => ['override' => ['de' => ['person_name']]],
    'Regel kein Text' => ['override' => ['de' => [1]]],
    'Regel doppelt' => ['override' => ['de' => ['fact_marker', 'fact_marker']]],
    'Zitat nicht im amtlichen Text' => ['override' => ['de' => ['quote_not_found']]],
    'Text fehlt' => ['override' => ['de' => ['missing_text']]],
    'nie übersteuerbar neben übersteuerbarer' => ['override' => ['de' => ['fact_marker', 'quote_not_found']]],
];
foreach ($badOverride as $name => $extra) {
    check(str_contains((string) $approve($extra)[1], 'Übersteuern'), "Übersteuern abgelehnt: $name");
}
// review.not_overridable (config/texts.yaml): nie übersteuerbar, auch nicht unter HARD_CHECKS
foreach (NOT_OVERRIDABLE as $never) {
    check(!in_array($never, HARD_CHECKS, true)
        && str_contains((string) $approve(['override' => ['fr' => [$never]]])[1], 'nie übersteuern'), "nie übersteuerbar: $never");
}
check(!str_contains((string) $approve(['override' => ['de' => ['<script>']]])[1], '<script>')
    && !str_contains((string) $approve(['override' => ['xx' => ['fact_marker']]])[1], 'xx'), 'Meldung ohne unbekannten Wert');
foreach (['reject', 'reset'] as $action) {
    check($biz(['actions' => [['kind' => 'teaser', 'action' => $action, 'override' => ['de' => ['fact_marker']]]]])[1] !== null,
        "Übersteuern abgelehnt bei $action");
}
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
// Neue Belege (facts, Dashboard «Stelle im amtlichen Text markieren»): nur Form; ob das Zitat im
// amtlichen Text steht und ob neue Sätze lückenlos anhängen, prüft inhalte.yml (review.py)
$quote = 'Der Bundesrat wird beauftragt, die Einfuhr zu erleichtern.';
$hand = fn (mixed $facts, array $named = ['f1', 'n1'], int $sentence = 2) => $biz(['edits' => [
    ['kind' => 'teaser', 'lang' => 'de', 'sentence' => $sentence, 'text' => 'Ein neuer Satz.', 'facts' => $named]],
    'facts' => $facts]);
$n1 = ['ref' => 'n1', 'field' => 'submittedText', 'quote' => $quote];
[$ok, $e] = $hand([$n1]);
check($e === null && $ok['businesses']['20254111']['facts'] === [$n1]
    && $ok['businesses']['20254111']['edits'][0]['facts'] === ['f1', 'n1'], 'neuer Beleg gültig, bleibt im Entwurf');
check(!array_key_exists('facts', $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => ['f1']]]])[0]['businesses']['20254111']),
    'ohne neue Belege kein Feld facts');
// facts leer oder null wie fehlend (wie review.py und apply-draft.mjs): gültig, ohne Feld facts
$noFacts = fn ($facts) => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => ['f1']]],
    'facts' => $facts]);
foreach (['leere Liste' => [], 'null' => null] as $name => $facts) {
    [$ok, $e] = $noFacts($facts);
    check($e === null && !array_key_exists('facts', $ok['businesses']['20254111']), "facts $name wie fehlend");
}
check(str_contains((string) $hand([], ['n1'])[1], 'fehlt'), 'facts leer: ein Satz mit n… nennt einen Beleg, der fehlt');
check($hand([['ref' => 'n2', 'field' => 'responseProposal', 'quote' => 'Ablehnung']], ['n2'])[1] === null,
    'kurzes Zitat: Form gültig (Mindestlänge prüft review.py)');
check($hand([['ref' => 'n1', 'field' => 'title', 'quote' => str_repeat('é', MAX_QUOTE_CHARS)]])[1] === null,
    'Zitatlänge in Zeichen, nicht in Bytes');
$twoNamed = $biz(['edits' => [
    ['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => ['n2']],
    ['kind' => 'summary', 'lang' => 'de', 'sentence' => 1, 'text' => 'Noch ein Satz.', 'facts' => ['n1', 'n2']]],
    'facts' => [$n1, ['ref' => 'n2', 'field' => 'title', 'quote' => 'Ein amtlicher Titel']]]);
check($twoNamed[1] === null && count($twoNamed[0]['businesses']['20254111']['facts']) === 2, 'zwei neue Belege, je genannt');
$manyFacts = [];
for ($i = 1; $i <= MAX_NEW_FACTS; $i++) {
    $manyFacts[] = ['ref' => "n$i", 'field' => 'submittedText', 'quote' => $quote];
}
check($hand($manyFacts, array_map(fn ($f) => $f['ref'], $manyFacts))[1] === null, 'neue Belege bis zur Grenze gültig');
$badFacts = [
    'facts als Objekt' => $hand(['n1' => $n1]),
    'Zahl statt Liste' => $hand(3),
    'zu viele' => $biz(['edits' => [
        ['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => array_map(fn ($f) => $f['ref'], $manyFacts)],
        ['kind' => 'summary', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => ['n' . (MAX_NEW_FACTS + 1)]]],
        'facts' => array_merge($manyFacts, [['ref' => 'n' . (MAX_NEW_FACTS + 1), 'field' => 'title', 'quote' => $quote]])]),
    'ref f1' => $hand([['ref' => 'f1', 'field' => 'title', 'quote' => $quote]], ['f1']),
    'ref n0' => $hand([['ref' => 'n0', 'field' => 'title', 'quote' => $quote]], ['n0']),
    'ref über der Grenze' => $hand([['ref' => 'n' . (MAX_NEW_FACTS + 1), 'field' => 'title', 'quote' => $quote]], ['n' . (MAX_NEW_FACTS + 1)]),
    'ref n1000' => $hand([['ref' => 'n1000', 'field' => 'title', 'quote' => $quote]], ['n1000']),
    'ref n01' => $hand([['ref' => 'n01', 'field' => 'title', 'quote' => $quote]], ['n01']),
    'ref als Zahl' => $hand([['ref' => 1, 'field' => 'title', 'quote' => $quote]], ['n1']),
    'ref doppelt' => $hand([$n1, $n1]),
    'fremdes Feld im Beleg' => $hand([$n1 + ['lang' => 'de']]),
    'Feld unbekannt' => $hand([['ref' => 'n1', 'field' => 'summary', 'quote' => $quote]]),
    'Feld fehlt' => $hand([['ref' => 'n1', 'quote' => $quote]]),
    'Zitat leer' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => '   ']]),
    'Zitat nur Leerraum' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => str_repeat("\u{00A0}\u{202F}\u{00AD}", 6)]]),
    'Zitat fehlt' => $hand([['ref' => 'n1', 'field' => 'title']]),
    'Zitat als Liste' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => [$quote]]]),
    'Zitat zu lang' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => str_repeat('x', MAX_QUOTE_CHARS + 1)]]),
    'Zeilenumbruch im Zitat' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => "Der Bundesrat\nwird beauftragt"]]),
    'Tabulator im Zitat' => $hand([['ref' => 'n1', 'field' => 'title', 'quote' => "Der Bundesrat\twird beauftragt"]]),
    'von keinem Satz genannt' => $hand([$n1], ['f1']),
    'nur von einem Löschen genannt' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'delete' => true]], 'facts' => [$n1]]),
    'Satz nennt fehlenden neuen Beleg' => $hand([$n1], ['n1', 'n2']),
    'Satz nennt neuen Beleg ohne facts' => $biz(['edits' => [['kind' => 'teaser', 'lang' => 'de', 'sentence' => 1, 'text' => 'Ein Satz.', 'facts' => ['n1']]]]),
];
foreach ($badFacts as $name => $result) {
    check($result[1] !== null, "neuer Beleg abgelehnt: $name");
}
foreach (['von keinem Satz genannt' => 'keinem Satz', 'Satz nennt fehlenden neuen Beleg' => 'fehlt',
    'Feld unbekannt' => 'Feld unbekannt', 'Zitat zu lang' => 'höchstens ' . MAX_QUOTE_CHARS . ' Zeichen',
    'zu viele' => 'höchstens ' . MAX_NEW_FACTS . ' neue Belege'] as $name => $part) {
    check(str_contains((string) $badFacts[$name][1], $part), "neuer Beleg: Meldung $name");
}
$secret = 'Geheimes Zitat aus dem amtlichen Text';
check(!str_contains((string) $hand([['ref' => 'n1', 'field' => 'title', 'quote' => $secret . "\n"]])[1], $secret)
    && !str_contains((string) $hand([['ref' => 'n1', 'field' => '<script>', 'quote' => $secret]])[1], '<script>')
    && !str_contains((string) $hand([['ref' => 'n1', 'field' => 'title', 'quote' => $secret]], ['n1', 'n7'])[1], 'n7'),
    'neuer Beleg: Meldung ohne Zitat und ohne unbekannten Wert');

$many = [];
for ($i = 1; $i <= MAX_BUSINESSES + 1; $i++) {
    $many[(string) (20250000 + $i)] = ['base' => $h, 'actions' => [['kind' => 'teaser', 'action' => 'reject']]];
}
check(validate_draft(['businesses' => $many])[1] !== null, 'zu viele Geschäfte abgelehnt');

// fr und it nach einer Bearbeitung in de neu übersetzen (translate, Dashboard-Häkchen): nur
// Session und Textarten, jede mit Bearbeitung in de im selben Entwurf, bereinigt in der Folge von KINDS
$deEdit = fn (string $kind, bool $delete = false) => ['kind' => $kind, 'lang' => 'de', 'sentence' => 1]
    + ($delete ? ['delete' => true] : ['text' => 'Ein neuer Satz.', 'facts' => ['f1']]);
$tr = fn (mixed $translate, ?array $edits = null, array $actions = []) => $biz(['actions' => $actions,
    'edits' => $edits ?? [$deEdit('summary'), $deEdit('teaser', true)], 'translate' => $translate]);
$good = $tr(['kinds' => ['summary', 'teaser'], 'session' => 5216]);
check($good[1] === null && $good[0]['businesses']['20254111']['translate'] === ['session' => 5216, 'kinds' => ['teaser', 'summary']],
    'Übersetzen gültig, bereinigt (auch nach Löschen in de)');
check(!array_key_exists('translate', $biz(['edits' => [$deEdit('summary')]])[0]['businesses']['20254111']), 'ohne Übersetzen kein Feld translate');
check($tr(['session' => 5216, 'kinds' => ['summary']], [$deEdit('summary')],
    [['kind' => 'summary', 'action' => 'approve', 'languages' => ['fr']]])[1] === null, 'Übersetzen neben Freigabe derselben Textart');
$badTranslate = [
    'leer' => $tr([]),
    'Liste' => $tr([5216, ['summary']]),
    'Text' => $tr('summary'),
    'fremdes Feld' => $tr(['session' => 5216, 'kinds' => ['summary'], 'languages' => ['fr']]),
    'ohne Session' => $tr(['kinds' => ['summary']]),
    'Session als Text' => $tr(['session' => '5216', 'kinds' => ['summary']]),
    'Session dreistellig' => $tr(['session' => 999, 'kinds' => ['summary']]),
    'Session fünfstellig' => $tr(['session' => 10000, 'kinds' => ['summary']]),
    'Session mit Komma' => $tr(['session' => 5216.0, 'kinds' => ['summary']]),
    'ohne Textarten' => $tr(['session' => 5216, 'kinds' => []]),
    'Textarten als Text' => $tr(['session' => 5216, 'kinds' => 'summary']),
    'Textarten als Objekt' => $tr(['session' => 5216, 'kinds' => ['a' => 'summary']]),
    'unbekannte Textart' => $tr(['session' => 5216, 'kinds' => ['title']]),
    'Textart doppelt' => $tr(['session' => 5216, 'kinds' => ['summary', 'summary']]),
    'ohne Bearbeitung in de' => $tr(['session' => 5216, 'kinds' => ['summaryEasy']]),
    'nur Bearbeitung in fr' => $tr(['session' => 5216, 'kinds' => ['summary']], [['kind' => 'summary', 'lang' => 'fr', 'sentence' => 1, 'delete' => true]]),
    'ohne Bearbeitung' => $tr(['session' => 5216, 'kinds' => ['summary']], [], [['kind' => 'summary', 'action' => 'approve', 'languages' => ['de']]]),
    'abgelehnt' => $tr(['session' => 5216, 'kinds' => ['summary']], [$deEdit('summary')], [['kind' => 'summary', 'action' => 'reject']]),
    'aufgehoben' => $tr(['session' => 5216, 'kinds' => ['summary']], [$deEdit('summary')], [['kind' => 'summary', 'action' => 'reset']]),
];
foreach ($badTranslate as $name => $result) {
    check($result[1] !== null && str_contains($result[1], 'Übersetzen'), "Übersetzen abgelehnt: $name");
}
check(!str_contains((string) $tr(['session' => 5216, 'kinds' => ['<script>']])[1], '<script>'), 'Übersetzen: Meldung ohne unbekannten Wert');
$manyTr = [];
for ($i = 1; $i <= MAX_TRANSLATE + 1; $i++) {
    $manyTr[(string) (20250000 + $i)] = ['base' => $h, 'edits' => [$deEdit('summary')], 'translate' => ['session' => 5216, 'kinds' => ['summary']]];
}
check(str_contains((string) validate_draft(['businesses' => $manyTr])[1], 'höchstens ' . MAX_TRANSLATE . ' Geschäfte mit Übersetzung'), 'zu viele Übersetzungen abgelehnt');
array_pop($manyTr);
check(validate_draft(['businesses' => $manyTr])[1] === null, 'Übersetzungen bis zur Grenze gültig');

// Läufe aus dem Dashboard
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary', 'summaryEasy'], 'force' => 'rewrite']);
check($e === null && $run['workflow'] === 'texte.yml' && $run['inputs'] === ['session' => '5215', 'ids' => '25.4111',
    'mode' => 'run', 'publish' => 'direct', 'force' => 'rewrite', 'kinds' => 'summary,summaryEasy'], 'Lauf neu schreiben');
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['20254111']]);
check($e === null && $run['inputs'] === ['session' => '5215', 'ids' => '20254111', 'mode' => 'run', 'publish' => 'direct'], 'Lauf Text schreiben');
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'force' => 'regenerate']);
check($e === null && $run['inputs']['force'] === 'regenerate' && !isset($run['inputs']['kinds']), 'Lauf von Grund auf neu');
check($run['own_queue'] === false, 'von Grund auf neu: Warteschlange von texte.yml');
// fr und it neu übersetzen (Knopf pro Textart): wie rewrite mit kinds, nur ein Geschäft, eigene Warteschlange
[$run, $e] = validate_run(['type' => 'texte', 'session' => 5216, 'ids' => ['24.472'], 'kinds' => ['summary'], 'force' => 'translate']);
check($e === null && $run['workflow'] === 'texte.yml' && $run['inputs'] === ['session' => '5216', 'ids' => '24.472',
    'mode' => 'run', 'publish' => 'direct', 'force' => 'translate', 'kinds' => 'summary'], 'Lauf fr und it neu übersetzen');
check($run['own_queue'] === true && str_contains($run['what'], 'fr und it neu übersetzen') && $run['label'] === 'KI-Texte', 'Übersetzung: eigene Warteschlange, Beschreibung');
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
    'translate ohne Textarten' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'force' => 'translate'],
    'translate mit leeren Textarten' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => [], 'force' => 'translate'],
    'translate ohne Geschäft' => ['type' => 'texte', 'session' => 5215, 'kinds' => ['summary'], 'force' => 'translate'],
    'translate ohne Session' => ['type' => 'texte', 'ids' => ['25.4111'], 'kinds' => ['summary'], 'force' => 'translate'],
    'translate mit zwei Geschäften' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111', '25.4112'], 'kinds' => ['summary'], 'force' => 'translate'],
    'translate Textart doppelt' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary', 'summary'], 'force' => 'translate'],
    'translate Textart unbekannt' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['title'], 'force' => 'translate'],
    'regenerate mit Textarten' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary'], 'force' => 'regenerate'],
    'force gross geschrieben' => ['type' => 'texte', 'session' => 5215, 'ids' => ['25.4111'], 'kinds' => ['summary'], 'force' => 'Translate'],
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
check(run_summary(['id' => 12, 'status' => 'completed'], 'inhalte.yml', 'Inhalte')['id'] === 12
    && run_summary(['id' => '12'], 'inhalte.yml', 'Inhalte')['id'] === null, 'ID des Laufs nur als Zahl');
check(dispatched_run('{"workflow_run_id": 12}') === 12 && dispatched_run('') === null
    && dispatched_run('{"workflow_run_id": "12"}') === null, 'ID aus der Antwort auf den Start');
check(asked_runs('') === [] && asked_runs('12,7,12') === [12, 7] && asked_runs(implode(',', range(1, 20))) !== null, 'Lauf-IDs der Anfrage');
foreach (['0', '1,', ',1', '1 ', "1\n", '../1', '-1', '1/jobs', str_repeat('9', 19), implode(',', range(1, 21)), ['1'], null] as $bad) {
    check(asked_runs($bad) === null, 'ungültige Lauf-ID abgelehnt');
}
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
$withTr = publish_message(['files' => [], 'base' => [], 'businesses' => ['1' => ['translate' => ['session' => 5216, 'kinds' => ['summary']]], '2' => []]], false);
check(str_contains($withTr, 'Danach übersetzt die KI fr und it von 1 Geschäft neu') && !str_contains($onlyKi, 'übersetzt'), 'Rückmeldung nennt die Übersetzung');
check(array_keys(run_sources()) === ['texte.yml', 'inhalte.yml', PUBLISH_RUN['workflow']], 'Liste der Läufe');
// Vertragsdatei (ki-vertrag.json): gültig gelesen, sonst eine Ausnahme statt fehlender Grenzen
$contractFile = __DIR__ . '/../deploy/redaktion/ki-vertrag.json';
$contract = ki_contract($contractFile);
check(KINDS === $contract['kinds'] && LANGS === $contract['languages'] && MAX_TRANSLATE === $contract['maxTranslate']
    && MAX_NEW_FACTS === $contract['maxNewFacts'] && MAX_QUOTE_CHARS === $contract['quoteMaxChars']
    && MAX_SENTENCE_CHARS === $contract['maxSentenceChars'], 'Grenzen aus der Vertragsdatei');
$badFile = (string) tempnam(sys_get_temp_dir(), 'vertrag');
$bad = ['leer' => '', 'kein JSON' => '{', 'kein Objekt' => '20'];
foreach (array_diff(array_keys($contract), ['note', 'quoteMinChars']) as $key) {
    $bad["ohne $key"] = json_encode(array_diff_key($contract, [$key => 1]));
    $bad["$key falsch"] = json_encode([$key => is_int($contract[$key]) ? '20' : []] + $contract);
}
$bad['Grenze 0'] = json_encode(['maxTranslate' => 0] + $contract);
$rejects = function (string $file): bool {
    try {
        ki_contract($file);
        return false;
    } catch (RuntimeException $e) {
        return str_contains($e->getMessage(), 'ki-vertrag.json') && !str_contains($e->getMessage(), '/');
    }
};
foreach ($bad as $name => $content) {
    file_put_contents($badFile, $content);
    check($rejects($badFile), "Vertragsdatei $name abgelehnt");
}
unlink($badFile);
check($rejects($badFile), 'Vertragsdatei fehlt: abgelehnt');
// Harte Regeln wie die Testdaten des Dashboards (gegen config/texts.yaml prüft tests/test_redaktion.py):
// dort alle harten Regeln (review.hard_checks), hier die übersteuerbaren und die nie übersteuerbaren
$fixture = json_decode((string) file_get_contents(__DIR__ . '/../web/scripts/fixtures/ki-texte.json'), true);
$hard = $fixture['hard'] ?? [];
$inFixture = array_values(array_intersect($hard, NOT_OVERRIDABLE));
sort($inFixture);
$sortedNever = NOT_OVERRIDABLE;
sort($sortedNever);
check(array_values(array_diff($hard, NOT_OVERRIDABLE)) === HARD_CHECKS && $inFixture === $sortedNever,
    'Harte Regeln wie in den Testdaten des Dashboards');

// Passkeys: Bibliothek als feste Kopie (deploy/redaktion/passkeys/README.md). Ein Update ist ein
// eigener PR: Dateien aus dem neuen Tag, Prüfsummen hier und README nachführen.
$lib = __DIR__ . '/../deploy/redaktion/passkeys';
$pinned = [
    'WebAuthn.php' => 'e9345041e9cb37139f079efe993a12f932c4f05c3be09269bd905bf0e03fc26d',
    'WebAuthnException.php' => 'a0896861cd7673e93b22c3cd376c2ec60d5bee02a1f70758f8432e45380f03c1',
    'Binary/ByteBuffer.php' => '0ed3e628906103d01ef236055c3ac4d9b38d750475585f4b804187cee1935538',
    'CBOR/CborDecoder.php' => '38420a22ad68586e3447c9e8364e0ea5b468a5e613fe41897577f7a3e38c96e6',
    'Attestation/AttestationObject.php' => 'ea2ffd37f5fb1ca7e979758f5ff16d160f4bbde640d4b17bfce084fb109f2781',
    'Attestation/AuthenticatorData.php' => '7a8247cb3ce00425df7044e2b6440e984521bf624a68856e781ba78b2ed33263',
    'LICENSE' => '09ca0951c42a90df77a5c5a1e5ad4d672223da3f6e8f4eca8c7f65d8b7241747',
    'NOTICE.md' => '6a1531ed9f6dff41351513bb663bc88a44176f17839cd7c98279d82d4a816303',
];
foreach ($pinned as $file => $sha) {
    check(is_file("$lib/$file") && hash_file('sha256', "$lib/$file") === $sha, "Bibliothek unverändert: $file");
}
$present = [];
foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator($lib, FilesystemIterator::SKIP_DOTS)) as $f) {
    $present[] = substr($f->getPathname(), strlen($lib) + 1);
}
sort($present);
$expected = [...array_keys($pinned), 'README.md'];
sort($expected);
check($present === $expected, 'Bibliothek: keine weiteren Dateien');
$readme = (string) file_get_contents("$lib/README.md");
check(str_contains($readme, 'v2.0.1') && str_contains($readme, 'f8cddbfe00f9ecff1eebeb6bcae18b111f6bc468'), 'Bibliothek: Version und Commit im README');

check(b64u_encode("\xfb\xff\x00") === '-_8A' && b64u_decode('-_8A') === "\xfb\xff\x00", 'base64url hin und zurück');
check(b64u_decode('ab+/') === null && b64u_decode('abc=') === null && b64u_decode('a') === null
    && b64u_decode('') === null && b64u_decode(null) === null && b64u_decode(['x']) === null, 'base64url streng');
check(rp_host('Redaktion.Site.Example:443') === 'redaktion.site.example' && rp_host('localhost:8080') === 'localhost'
    && rp_host('site.example.') === 'site.example', 'RP-ID: klein, ohne Port und Schlusspunkt');
check(rp_host('127.0.0.1:80') === null && rp_host('[::1]:80') === null && rp_host('') === null
    && rp_host('a b.example') === null && rp_host('-x.example') === null && rp_host('x_y.example') === null, 'RP-ID: keine Adressen aus Ziffern, keine ungültigen Namen');
check(passkey_origins('site.example', 'site.example', false) === ['https://site.example']
    && passkey_origins('localhost', 'localhost:8080', false) === ['https://localhost']
    && passkey_origins('localhost', 'localhost:8080', true) === ['https://localhost', 'http://localhost:8080']
    && passkey_origins('site.example', 'site.example', true) === ['https://site.example'], 'Herkunft: https, http nur im Testmodus auf localhost');
$ch = random_bytes(32);
$cd = fn (array $d) => json_encode($d + ['type' => 'webauthn.get', 'challenge' => b64u_encode($ch), 'origin' => 'https://site.example'], JSON_UNESCAPED_SLASHES);
$origins = ['https://site.example'];
check(client_data_ok($cd([]), 'webauthn.get', $ch, $origins), 'Client-Daten gültig');
check(!client_data_ok($cd(['type' => 'webauthn.create']), 'webauthn.get', $ch, $origins), 'Client-Daten: Typ');
check(!client_data_ok($cd(['challenge' => b64u_encode(random_bytes(32))]), 'webauthn.get', $ch, $origins), 'Client-Daten: Challenge');
check(!client_data_ok($cd(['origin' => 'https://sub.site.example']), 'webauthn.get', $ch, $origins)
    && !client_data_ok($cd(['origin' => 'http://site.example']), 'webauthn.get', $ch, $origins)
    && !client_data_ok($cd(['origin' => 'https://site.example:8443']), 'webauthn.get', $ch, $origins), 'Client-Daten: Herkunft genau');
check(!client_data_ok($cd(['crossOrigin' => true]), 'webauthn.get', $ch, $origins) && !client_data_ok('kein json', 'webauthn.get', $ch, $origins), 'Client-Daten: eingebettet oder kaputt');
$entry = new_challenge('get', $ch, $t);
check(challenge_bytes($entry, 'get', $t + CHALLENGE_TTL) === $ch, 'Challenge 5 Minuten gültig');
check(challenge_bytes($entry, 'get', $t + CHALLENGE_TTL + 1) === null, 'Challenge danach abgelaufen');
check(challenge_bytes($entry, 'create', $t) === null && challenge_bytes(null, 'get', $t) === null
    && challenge_bytes($entry, 'get', $t - 1) === null, 'Challenge: Art und Zeit');
check(challenge_bytes(new_challenge('get', 'kurz', $t), 'get', $t) === null, 'Challenge: 32 Bytes');
check(is_fresh($t, $t + FRESH_SECONDS) && !is_fresh($t, $t + FRESH_SECONDS + 1) && !is_fresh(null, $t)
    && !is_fresh((string) $t, $t), 'frische Bestätigung 5 Minuten');
check(sign_count_ok(0, 0) && sign_count_ok(0, 1) && sign_count_ok(5, 6), 'Zähler: beide 0 oder steigend');
check(!sign_count_ok(5, 0) && !sign_count_ok(5, 5) && !sign_count_ok(5, 4) && !sign_count_ok(1, 0),
    'Zähler: nach einem Wert über 0 kein Rückschritt auf 0 (WebAuthn §7.2 Schritt 17)');
check(auth_sign_count(str_repeat("\0", 33) . pack('N', 4294967295)) === 4294967295 && auth_sign_count('kurz') === null, 'Zähler aus den Authenticator-Daten');
check(passkey_name("  Büro\n\tLaptop\u{200B} ", 1) === 'Büro Laptop' && passkey_name('', 3) === 'Passkey 3'
    && passkey_name(['x'], 2) === 'Passkey 2' && passkey_name("\xff", 4) === 'Passkey 4', 'Name: sauber, sonst Vorgabe');
check(mb_strlen(passkey_name(str_repeat('é', 60), 1)) === PASSKEY_NAME_MAX, 'Name höchstens 40 Zeichen');
check(find_passkey([['id' => 'a'], ['id' => 'b']], 'b') === 1 && find_passkey([['id' => 'a']], 'c') === null
    && find_passkey(['x'], 'x') === null, 'Passkey finden');
check(safe_next('/redaktion/fr/about/') === '/redaktion/fr/about/' && safe_next('https://evil.example/') === '/redaktion/de/'
    && safe_next('/redaktion/de/../konto') === '/redaktion/de/' && safe_next(null) === '/redaktion/de/', 'Ziel nach der Anmeldung');

// Die Bibliothek selbst: Challenge 32 Bytes, Optionen wie gewünscht, Prüfung lehnt Unsinn ab
require_once "$lib/WebAuthn.php";
$wa = new ReportUri\Passkeys\WebAuthn('Politmap Redaktion', 'site.example', true);
$get = json_decode(json_encode($wa->getGetArgs([], 120, true, true, true, true, true, 'required')), true)['publicKey'];
check(strlen($wa->getChallenge()->getBinaryString()) === 32 && $get['userVerification'] === 'required'
    && $get['rpId'] === 'site.example' && !isset($get['allowCredentials']), 'Bibliothek: Anmeldeoptionen');
$threw = false;
try {
    $wa->processGet('{}', str_repeat("\0", 37), 'x', '', $wa->getChallenge(), null, true, true);
} catch (ReportUri\Passkeys\WebAuthnException) {
    $threw = true;
}
check($threw, 'Bibliothek: ungültige Anmeldung wirft');

// Statusseite (M18): Zuschneiden, Issues, Referenzfälle, Auswahl für Rerun und Rollback
check(zurich_day_start(strtotime('2026-12-17T08:10:00Z')) === '2026-12-16T23:00:00Z', 'Zürcher Tag im Winter');
check(zurich_day_start(strtotime('2026-07-01T21:59:00Z')) === '2026-06-30T22:00:00Z'
    && zurich_day_start(strtotime('2026-07-01T22:00:00Z')) === '2026-07-01T22:00:00Z', 'Zürcher Tag im Sommer, um Mitternacht');
check(run_workflow(['path' => '.github/workflows/deploy.yml']) === 'deploy.yml'
    && run_workflow(['path' => '.github/workflows/stoerung.yml@refs/heads/main']) === 'stoerung.yml'
    && run_workflow(['path' => 'dynamic/pages/pages-build-deployment']) === null && run_workflow([]) === null, 'Workflow eines Laufs');
$raw = ['id' => 7, 'name' => 'Website', 'display_title' => 'Website', 'event' => 'push', 'head_branch' => 'main',
    'status' => 'completed', 'conclusion' => 'failure', 'created_at' => '2026-12-17T07:16:00Z', 'run_started_at' => '2026-12-17T07:16:05Z',
    'updated_at' => '2026-12-17T07:30:00Z', 'run_attempt' => 2, 'path' => '.github/workflows/deploy.yml',
    'html_url' => 'https://github.com/lasandola/politmap/actions/runs/7', 'head_commit' => ['message' => 'geheim', 'author' => ['email' => 'x@y']],
    'head_repository' => ['full_name' => 'lasandola/politmap', 'owner' => ['login' => 'geheim']]];
$r = status_run($raw);
check($r['workflow'] === 'deploy.yml' && $r['attempt'] === 2 && $r['created'] === '2026-12-17T07:16:00Z' && $r['repo'] === 'lasandola/politmap'
    && status_run(['id' => 9])['repo'] === null
    && !str_contains(json_encode($r), 'geheim') && !str_contains(json_encode($r), 'x@y'), 'Lauf zugeschnitten, ohne Commit und Personen');
check(status_run(['id' => '7']) === null && status_run('x') === null
    && status_run(['id' => 8, 'html_url' => 'https://evil.example/'])['url'] === null, 'Lauf: Form und nur Links auf GitHub');
$job = status_job(['name' => 'upload', 'conclusion' => 'success', 'status' => 'completed', 'completed_at' => '2026-12-17T07:22:00Z',
    'steps' => [['name' => 'Rauchtest', 'conclusion' => 'success', 'number' => 9]]]);
check($job['steps'] === [['name' => 'Rauchtest', 'conclusion' => 'success']]
    && !isset(status_job(['name' => 'build', 'steps' => [['name' => 'x']]])['steps']), 'Job: Schritte nur beim Upload');

$state = ['key' => 'website-upload:B', 'since' => '2026-12-17T03:41:00Z', 'count' => 5, 'last_run' => 2010,
    'commented' => '2026-12-17T04:12:00Z', 'digest' => 'abc'];
$body = "**Was:** Hosting nicht erreichbar (keine Verbindung). Klasse B (Betrieb).\n**Seit:** 17.12.2026 04:41 (Zürcher Zeit)\n"
    . "**Zuletzt:** 17.12.2026 08:16, [Lauf 2010](https://github.com/x/y/actions/runs/2010); Fehlläufe bisher: 5\n"
    . "**Nächste Aktion:** Status des Hostings prüfen, danach den Lauf neu starten (`docs/betrieb.md`).\n\n"
    . '<!-- stoerung ' . json_encode($state, JSON_UNESCAPED_UNICODE) . ' -->';
$i = status_issue(['number' => 81, 'title' => 'Störung: Website, Upload (Hosting nicht erreichbar)', 'body' => $body,
    'html_url' => 'https://github.com/lasandola/politmap/issues/81', 'comments' => 3, 'created_at' => '2026-12-17T04:12:00Z',
    'updated_at' => '2026-12-17T07:31:00Z', 'user' => ['login' => 'github-actions[bot]']]);
check($i['scope'] === 'website-upload' && $i['klass'] === 'B' && $i['count'] === 5 && $i['lastRun'] === 2010
    && $i['since'] === '2026-12-17T03:41:00Z' && $i['comments'] === 3, 'Issue: Marker gelesen');
check($i['what'] === 'Hosting nicht erreichbar (keine Verbindung). Klasse B (Betrieb).'
    && $i['action'] === 'Status des Hostings prüfen, danach den Lauf neu starten (docs/betrieb.md).', 'Issue: Was und Nächste Aktion ohne Markdown');
check(!str_contains(json_encode($i), 'login'), 'Issue ohne Konto');
check(status_issue(['number' => 2, 'pull_request' => [], 'body' => $body]) === null, 'Pull Request zählt nicht');
$hand = status_issue(['number' => 3, 'title' => 'Störung: von Hand', 'body' => 'Text <!-- stoerung {kaputt} -->']);
check($hand['scope'] === null && $hand['klass'] === null && $hand['what'] === null, 'Issue ohne gültigen Marker');
check(status_issue(['number' => 4, 'body' => '<!-- stoerung {"key": "../x:A"} -->'])['scope'] === null, 'Bereich nur aus Kleinbuchstaben');

$cases = "version: \"1.2.0\"\ncases:\n  - id: R1\n    what: x\n    checked_by: null\n  - id: R2\n    checked_by: \"Redaktion, 2026-12-18\"\n  - id: R3\n    checked_by: ~\n";
check(reference_count($cases) === ['total' => 3, 'confirmed' => 1], 'Referenzfälle zählen');
check(reference_count("cases:\n  - id: R1\n") === null && reference_count('') === null, 'Referenzfälle: Form unbekannt');
check(reference_count((string) file_get_contents(__DIR__ . '/../checks/reference/cases.yaml')) !== null, 'Referenzfälle: Datei im Repo lesbar');

check(site_status(['releases' => ['daten-nr-leg52-20261217T062800Z', 'x', 5], 'deployedAt' => 'nie'])
    === ['deployedAt' => null, 'checkedAt' => null, 'trigger' => null, 'releases' => ['daten-nr-leg52-20261217T062800Z']], 'status.json zugeschnitten');
check(site_abruf(['sessionTimes' => ['07:00', '7 Uhr'], 'weekly' => ['isoWeekday' => 1, 'time' => '07:00'],
    'sessions' => [['council' => 'nr', 'id' => '5216', 'start' => '2026-11-30', 'end' => '2026-12-18', 'lastVote' => 'x'], ['council' => 'xx']]])
    === ['sessionTimes' => ['07:00'], 'weekly' => ['isoWeekday' => 1, 'time' => '07:00'],
        'sessions' => [['council' => 'nr', 'id' => '5216', 'start' => '2026-11-30', 'end' => '2026-12-18']]], 'abruf.json zugeschnitten');
check(site_pruefung(null) === null && site_pruefung(['runAt' => '2026-12-17T09:00:00+01:00', 'lastCheckOk' => 'ja'])['lastCheckOk'] === null
    && site_pruefung(['runAt' => '2026-12-17T09:00:00+01:00'])['runAt'] === '2026-12-17T08:00:00Z', 'pruefung.json zugeschnitten');

$R = 'lasandola/politmap';
$mk = fn (int $id, string $wf, string $concl, string $created, string $status = 'completed', string $branch = 'main',
    string $event = 'workflow_dispatch', ?string $repo = 'lasandola/politmap') => [
    'id' => $id, 'workflow' => $wf, 'branch' => $branch, 'event' => $event, 'status' => $status,
    'conclusion' => $status === 'completed' ? $concl : null, 'created' => $created, 'url' => null, 'name' => $wf, 'repo' => $repo];
$runs = [$mk(1, 'deploy.yml', 'failure', '2026-12-17T07:00:00Z'), $mk(2, 'deploy.yml', 'success', '2026-12-17T08:00:00Z'),
    $mk(3, 'zeitplan.yml', 'failure', '2026-12-17T06:00:00Z'), $mk(4, 'ci.yml', 'failure', '2026-12-17T09:00:00Z', 'completed', 'feature'),
    $mk(5, 'texte.yml', 'cancelled', '2026-12-17T09:30:00Z')];
check(rerun_candidate($runs, $R)['id'] === 3, 'Rerun: neuster roter Lauf seines Workflows auf main');
// Pull Requests (auch pull_request_target) und Code aus einem Fork zählen nie, auch nicht auf main
$foreign = [...$runs, $mk(11, 'stoerung.yml', 'failure', '2026-12-17T09:40:00Z', 'completed', 'main', 'pull_request_target'),
    $mk(12, 'ci.yml', 'failure', '2026-12-17T09:41:00Z', 'completed', 'main', 'push', 'fremd/politmap'),
    $mk(13, 'ci-web.yml', 'failure', '2026-12-17T09:42:00Z', 'completed', 'main', 'push', null),
    $mk(14, 'checks.yml', 'failure', '2026-12-17T09:43:00Z', 'completed', 'main', 'pull_request')];
check(rerun_candidate($foreign, $R)['id'] === 3, 'Rerun: ohne Pull Requests und fremde Repos');
$runs[] = $mk(6, 'zeitplan.yml', '', '2026-12-17T08:30:00Z', 'in_progress');
check(rerun_candidate($runs, $R) === null, 'Rerun: kein Kandidat, wenn ein neuerer Lauf läuft');
$runs[] = $mk(7, 'pruefen.yml', 'timed_out', '2026-12-17T07:45:00Z');
check(rerun_candidate($runs, $R)['id'] === 7 && rerun_candidate([], $R) === null, 'Rerun: Zeitlimit zählt als rot');

$deploy = [$mk(10, 'deploy.yml', 'success', '2026-12-17T08:00:00Z'), $mk(9, 'deploy.yml', 'failure', '2026-12-17T07:00:00Z'),
    $mk(8, 'deploy.yml', 'success', '2026-12-17T06:00:00Z'), $mk(7, 'deploy.yml', 'success', '2026-12-17T05:00:00Z'),
    $mk(6, 'deploy.yml', 'success', '2026-12-17T04:00:00Z'), $mk(5, 'deploy.yml', 'success', '2026-12-17T03:00:00Z', 'completed', 'test')];
$art = fn (int $run, string $created, bool $expired = false, string $branch = 'main', string $name = 'website') => [
    'name' => $name, 'expired' => $expired, 'created_at' => $created, 'workflow_run' => ['id' => $run, 'head_branch' => $branch]];
$artifacts = [$art(8, '2026-12-17T06:05:00Z'), $art(10, '2026-12-17T08:05:00Z'), $art(9, '2026-12-17T07:05:00Z'),
    $art(7, '2026-12-17T05:05:00Z'), $art(6, '2026-12-17T04:05:00Z', true), $art(5, '2026-12-17T03:05:00Z', false, 'test'),
    $art(4, '2026-12-17T02:05:00Z', false, 'main', 'status')];
$step = fn (string $name, ?string $c) => ['name' => $name, 'conclusion' => $c];
$clean = [['name' => 'build', 'conclusion' => 'success'], ['name' => 'upload', 'conclusion' => 'success', 'steps' => [
    $step('Hochladen', 'success'), $step('Upload einordnen', 'skipped'), $step('Rauchtest', 'success'), $step('Rauchtest einordnen', 'skipped')]]];
$retried = [['name' => 'upload', 'conclusion' => 'success', 'steps' => [$step('Hochladen', 'failure'), $step('Upload einordnen', 'success')]]];
$smokeHint = [['name' => 'upload', 'conclusion' => 'success', 'steps' => [$step('Hochladen', 'success'), $step('Rauchtest einordnen', 'success')]]];
$noUpload = [['name' => 'build', 'conclusion' => 'success'], ['name' => 'upload', 'conclusion' => 'skipped', 'steps' => []]];
check(upload_clean($clean) && !upload_clean($retried) && !upload_clean($smokeHint) && !upload_clean($noUpload)
    && !upload_clean([]) && !upload_clean(null), 'Upload sauber: nur grün, hochgeladen und ohne Einordnung (Klasse B)');
$jobs = ['10' => $clean, '9' => $clean, '8' => $clean, '7' => $clean, '6' => $clean, '5' => $clean];
$builds = website_builds($artifacts);
check(array_keys($builds) === [10, 9, 8, 7], 'Builds: nur website, main, nicht abgelaufen, neuste zuerst');
// Stand online aus deployedAt der status.json: erstes Artefakt danach, Lauf begann davor
check(online_build($builds, $deploy, '2026-12-17T08:03:00Z') === 10 && online_build($builds, $deploy, '2026-12-17T06:02:00Z') === 8
    && online_build($builds, $deploy, null) === null && online_build($builds, $deploy, '2026-12-17T09:00:00Z') === null
    && online_build($builds, [], '2026-12-17T08:03:00Z') === null, 'Stand online: Build zu deployedAt');
check(array_column(rollback_candidates($artifacts, $deploy, $jobs, 10), 'id') === [8, 7], 'Rollback: ohne den Stand online, nur erfolgreich, main, nicht abgelaufen');
// Nach einem Rollback auf 8 ist der neuste Build (10) wieder wählbar
check(array_column(rollback_candidates($artifacts, $deploy, $jobs, 8), 'id') === [10, 7], 'Rollback: nach Rollback der neuere wählbar');
// Lauf ohne sauberen Upload (nur gebaut, Upload mit Hinweis) zählt nicht; Stand online unbekannt: alle
check(array_column(rollback_candidates($artifacts, $deploy, ['10' => $clean, '8' => $noUpload, '7' => $retried], null), 'id') === [10],
    'Rollback: nur Läufe mit sauberem Upload');
check(rollback_candidates([], $deploy, $jobs, null) === [] && rollback_candidates($artifacts, [], $jobs, null) === []
    && rollback_candidates($artifacts, $deploy, [], null) === [], 'Rollback: ohne Artefakte, Läufe oder Jobs nichts');

// config/stoerungen.yaml: Bereiche mit Nachversuch, wie deploy/stoerung.py sie liest
$cfg = stoerungen_config((string) file_get_contents(__DIR__ . '/../config/stoerungen.yaml'));
check($cfg !== null && $cfg['retryMinutes'] > 0 && $cfg['scopes']['website-upload']['retry'] === 'deploy.yml'
    && $cfg['scopes']['ueberwachung']['retry'] === 'ueberwachung.yml' && $cfg['scopes']['zeitplan-sr']['retry'] === null
    && $cfg['scopes']['zeitplan-plan']['title'] !== '', 'Störungen: Datei im Repo lesbar, retry pro Bereich');
check(stoerungen_config("# nur Kommentar\n") === null && stoerungen_config('{"scopes": {}}') === null
    && stoerungen_config("{\n  \"retry_minutes\": 30,\n  # Kommentar\n  \"scopes\": {\"x\": {\"retry\": \"../a.yml\"}, \"../y\": {}}\n}")
    === ['version' => '', 'retryMinutes' => 30, 'scopes' => ['x' => ['title' => '', 'retry' => null]]], 'Störungen: Form unbekannt, fremde Werte weg');

// Verlauf eines Issues: gemergter Pull Request aus dem Repo, ohne Personen
$ref = fn (int $n, ?string $merged, string $repo = 'lasandola/politmap', string $event = 'cross-referenced') => ['event' => $event,
    'actor' => ['login' => 'jemand'], 'source' => ['issue' => ['number' => $n, 'html_url' => "https://github.com/$repo/pull/$n",
    'user' => ['login' => 'jemand'], 'repository' => ['full_name' => $repo], 'pull_request' => ['merged_at' => $merged]]]];
$fix = issue_fix([$ref(70, '2026-12-17T06:00:00Z'), $ref(76, '2026-12-17T07:40:00Z'), $ref(77, null), $ref(78, '2026-12-17T09:00:00Z', 'fremd/politmap'),
    $ref(79, '2026-12-17T09:30:00Z', 'lasandola/politmap', 'labeled'), ['event' => 'commented']], $R);
check($fix === ['number' => 76, 'merged' => '2026-12-17T07:40:00Z', 'url' => 'https://github.com/lasandola/politmap/pull/76'], 'Behoben: neuster gemergter Pull Request');
check(issue_fix([], $R) === null && issue_fix([$ref(77, null)], $R) === null, 'Behoben: ohne Merge nichts');

check(validate_action(['type' => 'upload']) === [['type' => 'upload'], null]
    && validate_action(['type' => 'veroeffentlichen']) === [['type' => 'veroeffentlichen'], null], 'Aktion ohne Angaben');
check(validate_action(['type' => 'rerun', 'run' => 12]) === [['type' => 'rerun', 'run' => 12], null]
    && validate_action(['type' => 'rollback', 'run' => 3])[1] === null, 'Aktion mit Lauf');
check(validate_action(['type' => 'upload', 'force' => false])[1] !== null && validate_action(['type' => 'rerun'])[1] !== null
    && validate_action(['type' => 'rerun', 'run' => '12'])[1] !== null && validate_action(['type' => 'rollback', 'run' => 0])[1] !== null
    && validate_action(['type' => 'rollback', 'run' => 3, 'releases' => 'x'])[1] !== null
    && validate_action(['type' => 'ziel_leeren'])[1] !== null && validate_action('upload')[1] !== null, 'Aktion: Eingaben fest');
check(UPLOAD_RUN === ['workflow' => 'deploy.yml', 'inputs' => ['upload' => true, 'force' => true]], 'Upload wie der Nachversuch');

// Statusseite von Metanet (M17): Artefakt metanet-status, Weiterleitung, Zip, Zuschnitt
$art = fn ($id, $at, $branch = 'main', $name = 'metanet-status', $expired = false) => ['id' => $id, 'name' => $name,
    'expired' => $expired, 'created_at' => $at, 'workflow_run' => ['id' => $id + 100, 'head_branch' => $branch]];
check(metanet_artifact([$art(1, '2026-12-17T06:00:00Z'), $art(2, '2026-12-17T08:00:00Z'), $art(3, '2026-12-17T09:00:00Z', 'feature'),
    $art(4, '2026-12-17T09:30:00Z', 'main', 'website'), $art(5, '2026-12-17T09:40:00Z', 'main', 'metanet-status', true)])
    === ['id' => 2, 'created' => '2026-12-17T08:00:00Z'], 'Metanet: neustes gültiges Artefakt von main');
check(metanet_artifact([]) === null && metanet_artifact(['x', null]) === null, 'Metanet: ohne Artefakt nichts');
check(artifact_location(['HTTP/1.1 302 Found', 'location: https://blob.example.net/a?sig=1'], false) === 'https://blob.example.net/a?sig=1'
    && artifact_location(['HTTP/1.1 302 Found', 'Location: http://blob.example.net/a'], false) === null
    && artifact_location(['HTTP/1.1 302 Found', 'Location: http://127.0.0.1:8/a'], false) === null
    && artifact_location(['HTTP/1.1 302 Found', 'Location: http://127.0.0.1:8/a'], true) === 'http://127.0.0.1:8/a'
    && artifact_location(['HTTP/1.1 302 Found'], false) === null, 'Metanet: Weiterleitung nur auf https');
$raw = ['schema' => 1, 'fetchedAt' => '2026-12-17T08:05:00Z', 'readable' => true, 'problem' => null, 'mode' => 'verschieben',
    'server' => 'ok', 'network' => 'eingeschraenkt', 'dns' => 'kaputt', 'geheim' => 'x',
    'maintenance' => [['kind' => 'wartung', 'title' => "Wartung <b>\nnachts</b>", 'start' => '2026-12-18T19:00:00Z',
        'end' => '2026-12-19T05:00:00Z', 'phase' => 'angekuendigt', 'affects' => ['server', 'mond'], 'id' => 'c1'],
        ['kind' => 'unbekannt', 'title' => 'x'], ['kind' => 'wartung', 'title' => '']],
    'messages' => [['kind' => 'stoerung', 'title' => 'Störung', 'start' => 'gestern', 'phase' => 'laufend', 'affects' => 'server']],
    'pause' => ['kind' => 'wartung', 'until' => '2026-12-17T10:00:00Z', 'affects' => ['server', 'dns']]];
$m = metanet_status($raw);
check($m !== null && !isset($m['geheim']) && $m['dns'] === null && $m['network'] === 'eingeschraenkt', 'Metanet: nur bekannte Felder und Zustände');
check(count($m['maintenance']) === 1 && $m['maintenance'][0]['title'] === 'Wartung b nachts /b' && $m['maintenance'][0]['affects'] === ['server']
    && !isset($m['maintenance'][0]['id']), 'Metanet: Wartungen bereinigt');
check($m['messages'][0]['start'] === null && $m['messages'][0]['affects'] === [] && $m['pause']['affects'] === ['server'], 'Metanet: Meldungen und Pause bereinigt');
check(metanet_status(['schema' => 2, 'readable' => true, 'fetchedAt' => '2026-12-17T08:05:00Z']) === null
    && metanet_status(['schema' => 1, 'readable' => 'ja', 'fetchedAt' => '2026-12-17T08:05:00Z']) === null
    && metanet_status(['schema' => 1, 'readable' => false]) === null && metanet_status('x') === null, 'Metanet: unbekannte Form null');
if (class_exists('ZipArchive')) {
    $file = tempnam(sys_get_temp_dir(), 'probe');
    $zip = new ZipArchive();
    $zip->open($file, ZipArchive::OVERWRITE);
    $zip->addFromString('metanet.json', json_encode($raw));
    $zip->close();
    $bytes = (string) file_get_contents($file);
    $zip = new ZipArchive();
    $zip->open($file, ZipArchive::OVERWRITE);
    $zip->addFromString('anderes.json', '{}');
    $zip->close();
    $other = (string) file_get_contents($file);
    unlink($file);
    check(metanet_from_zip($bytes) === $m, 'Metanet: Zip entpackt');
    check(metanet_from_zip($other) === null && metanet_from_zip('kein zip') === null && metanet_from_zip('') === null
        && metanet_from_zip(str_repeat('x', METANET_ZIP_MAX + 1)) === null, 'Metanet: kaputtes oder fremdes Zip null');
}
// Zip ohne die Erweiterung zip lesen: von Hand gebaut (gespeichert und deflate), wie ein Artefakt
$zipOf = function (string $name, string $text, int $method, ?int $crc = null): string {
    $data = $method === 8 ? gzdeflate($text) : $text;
    $crc ??= crc32($text);
    $local = "PK\x03\x04" . pack('vvvvvVVVvv', 20, 0, $method, 0, 0, $crc, strlen($data), strlen($text), strlen($name), 0) . $name . $data;
    $cd = "PK\x01\x02" . pack('vvvvvvVVVvvvvvVV', 20, 20, 0, $method, 0, 0, $crc, strlen($data), strlen($text), strlen($name), 0, 0, 0, 0, 0, 0) . $name;
    return $local . $cd . "PK\x05\x06" . pack('vvvvVVv', 0, 0, 1, 1, strlen($cd), strlen($local), 0);
};
$json = json_encode($raw);
check(metanet_from_zip($zipOf('metanet.json', $json, 8)) === $m && metanet_from_zip($zipOf('metanet.json', $json, 0)) === $m,
    'Metanet: Zip ohne Erweiterung gelesen (deflate und gespeichert)');
check(metanet_from_zip($zipOf('metanet.json', $json, 8, 12345)) === null && metanet_from_zip($zipOf('anderes.json', $json, 8)) === null
    && metanet_from_zip($zipOf('metanet.json', $json, 12)) === null && metanet_from_zip(substr($zipOf('metanet.json', $json, 8), 0, 60)) === null
    && zip_entry($zipOf('a', str_repeat('a', 5000), 8), 'a', 4000) === null, 'Metanet: falsche Prüfsumme, anderer Name, unbekannte Methode, abgeschnitten, zu gross null');
if (class_exists('ZipArchive')) {
    check(zip_entry($bytes, 'metanet.json', METANET_ZIP_MAX) === json_encode($raw), 'Metanet: Zip von ZipArchive ohne Erweiterung gelesen');
}
check(metanet_page_url("https://status.example.org/\n") === 'https://status.example.org/'
    && metanet_page_url('http://status.example.org') === null && metanet_page_url('https://a:b@x.org') === null
    && metanet_page_url('javascript:alert(1)') === null && metanet_page_url(false) === null, 'Metanet: Link zur Statusseite nur https');

echo $failed === 0 ? "alle Proben bestanden\n" : "$failed Proben fehlgeschlagen\n";
exit($failed === 0 ? 0 : 1);
