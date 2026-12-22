#!/usr/bin/env bash
# Prüft nach dem Hochladen, ob die Website genau den gebauten Stand ausliefert
# (Workflow «Website», docs/betrieb.md). Bricht beim ersten Fehler ab.
#
#   deploy/smoke.sh <Ordner> <URL>      z. B. deploy/smoke.sh site https://example.ch
set -euo pipefail

src=${1:?Ordner fehlt}
url=${2:?URL fehlt}
url=${url%/}
fail() { echo "::error title=Rauchtest::$1" >&2; exit 1; }
# Das Hosting weist kurz nach dem Hochladen (viele FTPS-Verbindungen vom selben Runner)
# neue Verbindungen zeitweise ab (7.12.2026). Darum: Verbindungsaufbau mit eigener Frist,
# damit curl ihn wiederholt (ohne Frist meldet curl Fehler 7 und gibt sofort auf),
# und alle Daten über eine einzige Verbindung.
curl_opts=(-fsS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused)
get() { curl "${curl_opts[@]}" "$@"; }

# 1. Startseite liefert das neue Programm (Dateiname mit Hash aus dem Build)
js=$(grep -o '/assets/index-[^"]*\.js' "$src/index.html" | head -n 1)
[ -n "$js" ] || fail "Kein Programm in $src/index.html"
# Erst ganz laden, dann suchen: Bei vorgerenderten Seiten (gross) beendet grep -q die Leitung
# vorzeitig, curl meldet dann Fehler 23 und pipefail bricht ab (7.12.2026).
page=$(get "$url/de/") || fail "$url/de/ nicht erreichbar"
grep -qF "$js" <<<"$page" || fail "$url/de/ liefert nicht $js (alter Stand oder Fehlerseite)"
get -o /dev/null "$url$js" || fail "$url$js nicht abrufbar"

# 2. Statusdatei und alle Daten Byte für Byte wie gebaut
online=$(mktemp -d)
trap 'rm -rf "$online"' EXIT
files=("$src"/data/status.json "$src"/data/sessions/*.json)
# Für den Auslöser auf dem Hosting (15-Minuten-Prüfung); ältere Builds (Rollback) haben sie nicht.
if [ -f "$src/data/abruf.json" ]; then
  python3 -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' "$src/data/abruf.json" \
    || fail "$src/data/abruf.json ist kein gültiges JSON"
  files+=("$src/data/abruf.json")
fi
args=()
for f in "${files[@]}"; do
  rel=${f#"$src"}
  mkdir -p "$online$(dirname "$rel")"
  args+=(-o "$online$rel" "$url$rel")
done
# Ein Aufruf, eine Verbindung (keep-alive) für alle Dateien
get --fail-early "${args[@]}" || fail "Daten unter $url/data/ nicht vollständig abrufbar"
for f in "${files[@]}"; do
  rel=${f#"$src"}
  cmp -s "$f" "$online$rel" || fail "$url$rel weicht vom Build ab"
done
echo "Daten geprüft: ${#files[@]} Dateien wie gebaut"

# Dashboard KI-Texte der Redaktion (gesperrte Sätze können Namen enthalten): nur nach der
# Anmeldung über index.php. Ohne Anmeldung darf weder die Datei selbst noch die Schnittstelle
# genau diese Datei liefern (etwa wenn nginx statische Dateien an .htaccess vorbei ausliefert).
dashboard="$src/redaktion/ki-texte.json"
if [ -f "$dashboard" ]; then
  for path in /redaktion/ki-texte.json /redaktion/api/ki-texte; do
    # Ohne -f: Eine Absage (401, 403, 404) ist hier das erwartete Ergebnis.
    rm -f "$online/dashboard"
    curl -sS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused \
      -o "$online/dashboard" "$url$path" || fail "$url$path nicht erreichbar"
    if cmp -s "$dashboard" "$online/dashboard"; then
      fail "$url$path liefert das Dashboard KI-Texte ohne Anmeldung"
    fi
  done
  echo "Dashboard KI-Texte: ohne Anmeldung nicht abrufbar"
fi

# Sätze, Belege und Befunde des Dashboards pro Session (redaktion/quellen/ki-texte/<session>.json,
# docs/inhalte.md): gleich geprüft wie die Übersicht, mit einer der Dateien. Ältere Builds
# (Rollback) haben alles in ki-texte.json und den Ordner nicht.
detail_file=
if [ -d "$src/redaktion/quellen/ki-texte" ]; then
  detail_file=$(find "$src/redaktion/quellen/ki-texte" -maxdepth 1 -name '[0-9][0-9][0-9][0-9].json' | sort | head -n 1)
fi
if [ -n "$detail_file" ]; then
  name=$(basename "$detail_file")
  for path in "/redaktion/quellen/ki-texte/$name" "/redaktion/api/ki-texte/${name%.json}"; do
    # Ohne -f: Eine Absage (401, 403, 404) ist hier das erwartete Ergebnis.
    rm -f "$online/details"
    curl -sS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused \
      -o "$online/details" "$url$path" || fail "$url$path nicht erreichbar"
    if cmp -s "$detail_file" "$online/details"; then
      fail "$url$path liefert das Dashboard KI-Texte ohne Anmeldung"
    fi
  done
  echo "Dashboard KI-Texte pro Session: ohne Anmeldung nicht abrufbar"
fi

# Amtlicher Text für das Dashboard (redaktion/quellen/<session>.json, Felder können Namen
# enthalten): ebenso nur nach der Anmeldung. Geprüft wird eine Datei, direkt und über api/quelle.
# Ältere Builds (Rollback) haben den Ordner nicht.
source_file=
if [ -d "$src/redaktion/quellen" ]; then
  source_file=$(find "$src/redaktion/quellen" -maxdepth 1 -name '[0-9][0-9][0-9][0-9].json' | sort | head -n 1)
fi
if [ -n "$source_file" ]; then
  name=$(basename "$source_file")
  for path in "/redaktion/quellen/$name" "/redaktion/api/quelle/${name%.json}"; do
    # Ohne -f: Eine Absage (401, 403, 404) ist hier das erwartete Ergebnis.
    rm -f "$online/quelle"
    curl -sS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused \
      -o "$online/quelle" "$url$path" || fail "$url$path nicht erreichbar"
    if cmp -s "$source_file" "$online/quelle"; then
      fail "$url$path liefert den amtlichen Text der Redaktion ohne Anmeldung"
    fi
  done
  echo "Amtlicher Text der Redaktion: ohne Anmeldung nicht abrufbar"
fi

# Passkeys der Redaktion: passkey.js direkt wie gebaut; die Bibliothek passkeys/ nur per require
# aus index.php (/redaktion/.htaccess leitet die Adresse durch index.php). Liefert der Server
# ihren Quelltext, greifen die Server-Regeln nicht. Ältere Builds (Rollback) haben sie nicht.
library="$src/redaktion/passkeys/WebAuthn.php"
if [ -f "$library" ]; then
  get "$url/redaktion/passkey.js" | cmp -s - "$src/redaktion/passkey.js" \
    || fail "$url/redaktion/passkey.js fehlt oder weicht vom Build ab"
  rm -f "$online/library"
  # Ohne -f: Anmeldeseite oder Absage sind hier das erwartete Ergebnis.
  curl -sS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused \
    -o "$online/library" "$url/redaktion/passkeys/WebAuthn.php" \
    || fail "$url/redaktion/passkeys/WebAuthn.php nicht erreichbar"
  if cmp -s "$library" "$online/library" || grep -qsF '<?php' "$online/library"; then
    fail "$url/redaktion/passkeys/WebAuthn.php liefert PHP-Quelltext der Passkey-Bibliothek"
  fi
  echo "Passkeys: passkey.js wie gebaut, Bibliothek nicht abrufbar"
fi

# Vertragsdatei der KI-Texte (docs/inhalte.md): Fehlt sie auf dem Server oder ist sie kaputt, sperrt
# sich die ganze Redaktion. Am Titel der Seite erkannt, nicht am Status 503, den auch das Hosting
# liefert. Ältere Builds (Rollback) haben die Datei nicht.
if [ -f "$src/redaktion/ki-vertrag.json" ]; then
  rm -f "$online/redaktion"
  curl -sS --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused \
    -o "$online/redaktion" "$url/redaktion/" || fail "$url/redaktion/ nicht erreichbar"
  if grep -qsF 'Redaktion nicht bereit' "$online/redaktion"; then
    fail "$url/redaktion/ ist gesperrt: ki-vertrag.json fehlt oder ist ungültig"
  fi
  echo "Redaktion: Vertragsdatei der KI-Texte gelesen"
fi

# Lizenzhinweise für Drittcode (Supervision AZ3), sobald der Build sie enthält
if [ -f "$src/third-party-licenses.txt" ]; then
  get "$url/third-party-licenses.txt" | cmp -s - "$src/third-party-licenses.txt" \
    || fail "$url/third-party-licenses.txt fehlt oder weicht vom Build ab"
fi

# 3. Schutz-Header und HTTPS-Zwang
headers=$(get -D - -o /dev/null "$url/de/")
for h in strict-transport-security content-security-policy x-content-type-options; do
  grep -qi "^$h:" <<<"$headers" || fail "Header $h fehlt"
done
grep -qi "^content-security-policy:.*__INLINE_SCRIPT_HASHES__" <<<"$headers" \
  && fail "CSP enthält noch den Platzhalter"
# HTTP_URL nur für Tests mit anderem Port
http=${HTTP_URL:-${url/https:/http:}}
loc=$(curl -sS -o /dev/null -w '%{redirect_url}' --connect-timeout 15 --max-time 60 --retry 6 --retry-delay 10 --retry-connrefused "$http/de/") || true
case "$loc" in https://*) ;; *) fail "$http/de/ leitet nicht auf HTTPS um" ;; esac

echo "Rauchtest bestanden: $url"
