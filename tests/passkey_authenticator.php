<?php
// Software-Authenticator für tests/test_redaktion.py: erzeugt Antworten wie ein Gerät mit Passkey
// (ES256, Attestierung «none»), damit die Prüfungen des Zugangs ohne Browser laufen. Liest einen
// Auftrag als JSON von stdin und schreibt die Antwort als JSON. Nur für Tests.
//
//   {"op": "create", "options": {...publicKey...}, "origin": "http://localhost:8000"}
//   {"op": "get", "options": {...}, "origin": "...", "key": "<PEM>", "id": "<b64u>", "user": "<b64u>",
//    "signCount": 1}
// Abweichungen für Fehlfälle: "flags" (Zahl), "type", "rpId" (für den Hash), "challenge",
// "badSignature" (true).

declare(strict_types=1);

function b64u(string $bytes): string
{
    return rtrim(strtr(base64_encode($bytes), '+/', '-_'), '=');
}

// Kleinster CBOR-Kodierer: ganze Zahlen, Bytes (als ['bytes' => ...]), Text, Maps
function cbor(mixed $value): string
{
    $head = function (int $major, int $n): string {
        if ($n < 24) {
            return chr(($major << 5) | $n);
        }
        if ($n < 256) {
            return chr(($major << 5) | 24) . chr($n);
        }
        return chr(($major << 5) | 25) . pack('n', $n);
    };
    if (is_int($value)) {
        return $value >= 0 ? $head(0, $value) : $head(1, -1 - $value);
    }
    if (is_string($value)) {
        return $head(3, strlen($value)) . $value;
    }
    if (is_array($value) && isset($value['bytes']) && count($value) === 1) {
        return $head(2, strlen($value['bytes'])) . $value['bytes'];
    }
    if (is_array($value)) {
        $out = $head(5, count($value['map']));
        foreach ($value['map'] as [$k, $v]) {
            $out .= cbor($k) . cbor($v);
        }
        return $out;
    }
    throw new InvalidArgumentException('CBOR: Typ fehlt');
}

$job = json_decode((string) stream_get_contents(STDIN), true);
$options = $job['options'];
$rpId = $job['rpId'] ?? ($options['rpId'] ?? $options['rp']['id']);
$challenge = $job['challenge'] ?? $options['challenge'];
$clientData = json_encode([
    'type' => $job['type'] ?? ($job['op'] === 'create' ? 'webauthn.create' : 'webauthn.get'),
    'challenge' => $challenge,
    'origin' => $job['origin'],
    'crossOrigin' => false,
], JSON_UNESCAPED_SLASHES);
$flags = $job['flags'] ?? 0x05;  // UP und UV

if ($job['op'] === 'create') {
    $key = openssl_pkey_new(['private_key_type' => OPENSSL_KEYTYPE_EC, 'curve_name' => 'prime256v1']);
    $ec = openssl_pkey_get_details($key)['ec'];
    $pad = fn (string $b) => str_pad($b, 32, "\0", STR_PAD_LEFT);
    $id = random_bytes(32);
    $cose = cbor(['map' => [[1, 2], [3, -7], [-1, 1], [-2, ['bytes' => $pad($ec['x'])]], [-3, ['bytes' => $pad($ec['y'])]]]]);
    $authData = hash('sha256', $rpId, true) . chr($flags | 0x40) . pack('N', $job['signCount'] ?? 0)
        . str_repeat("\0", 16) . pack('n', strlen($id)) . $id . $cose;
    $attestation = cbor(['map' => [['fmt', 'none'], ['attStmt', ['map' => []]], ['authData', ['bytes' => $authData]]]]);
    openssl_pkey_export($key, $pem);
    echo json_encode([
        'id' => b64u($id),
        'clientDataJSON' => b64u($clientData),
        'attestationObject' => b64u($attestation),
        'key' => $pem,
        'user' => $options['user']['id'],
    ], JSON_UNESCAPED_SLASHES);
    exit;
}

$authData = hash('sha256', $rpId, true) . chr($flags) . pack('N', $job['signCount'] ?? 0);
openssl_sign($authData . hash('sha256', $clientData, true), $signature, $job['key'], OPENSSL_ALGO_SHA256);
if ($job['badSignature'] ?? false) {
    $signature[strlen($signature) - 1] = chr(ord($signature[strlen($signature) - 1]) ^ 1);
}
echo json_encode([
    'id' => $job['id'],
    'clientDataJSON' => b64u($clientData),
    'authenticatorData' => b64u($authData),
    'signature' => b64u($signature),
    'userHandle' => $job['user'],
], JSON_UNESCAPED_SLASHES);
