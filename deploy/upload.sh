#!/usr/bin/env bash
# Lädt die gebaute Website auf das Hosting (Workflow «Website», docs/betrieb.md).
#
#   deploy/upload.sh <Ordner> full     ganze Website: zuerst assets/, dann der Rest, zuletzt
#                                      löschen, was nicht mehr dazugehört; alte Dateien in
#                                      assets/ erst nach ASSET_KEEP_DAYS (deploy/site.py)
#   deploy/upload.sh <Ordner> status   nur data/status.json (Lauf ohne neue Daten)
#
# Umgebung: METANET_HOST, METANET_USER, METANET_PATH (Web-Ordner auf dem Server),
# METANET_PROTOCOL (ftps oder sftp, Standard sftp), METANET_PORT (Standard 21 bzw. 22),
# ALLOW_CLEAR=true (nur beim ersten Upload in einen Ordner, in dem schon etwas liegt).
#
# Schutz vor dem Löschen fremder Dateien (Supervision BC1): Nach jedem vollen Upload liegt im
# Ziel die Marke .politmap-deploy (vom Server nie ausgeliefert, .htaccess sperrt Dotfiles).
# Fehlt sie, würde --delete also zum ersten Mal in diesem Ordner löschen. Dann bricht der Upload
# ab und listet, was gelöscht würde, ausser mit ALLOW_CLEAR=true (Eingabe «ziel_leeren» beim
# Start von Hand). Ein Ordner mit httpdocs/ oder logs/ (ganzer Webspace) bricht immer ab.
#
# ftps: FTP-Konto, das nur den Ordner der Website sieht (Entscheid 7.12.2026). Passwort in
#       LFTP_PASSWORD. Nur verschlüsselt (Anmeldung, Listen, Dateien), Zertifikat wird geprüft.
#       METANET_TLS_FINGERPRINT (optional) lässt genau dieses eine Zertifikat zu, wenn sein
#       Name nicht zum Server passt. METANET_PATH «/» ist erlaubt, wenn das Konto nur die
#       Website sieht.
# Alte Dateien in assets/ (leere Seite in offenen Tabs, 12.12.2026): Offene Tabs
# laden Teile des Programms erst beim Seitenwechsel nach. Darum löscht mirror in assets/ nie.
# Das Verzeichnis .politmap-assets im Ziel hält fest, wann eine Datei zuletzt zu einem
# hochgeladenen Stand gehörte; `python3 -m deploy assets` bestimmt daraus, was älter als
# ASSET_KEEP_DAYS ist, und nur das wird gelöscht. Scheitert dabei etwas, bleibt alles liegen
# (Warnung im Lauf), der Upload gilt trotzdem als gelungen.
#
# sftp: Schlüssel in ~/.ssh/deploy, bekannter Host-Key in ~/.ssh/known_hosts; ein fremder
#       Host-Key bricht den Upload ab.
set -euo pipefail

src=${1:?Ordner fehlt}
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
mode=${2:-full}
: "${METANET_HOST:?METANET_HOST fehlt}" "${METANET_USER:?METANET_USER fehlt}"
remote=${METANET_PATH:?METANET_PATH fehlt}
protocol=${METANET_PROTOCOL:-sftp}

case "$protocol" in
  ftps) port=${METANET_PORT:-21} ;;
  sftp) port=${METANET_PORT:-22} ;;
  *) echo "METANET_PROTOCOL ungültig: '$protocol' (ftps oder sftp)" >&2; exit 1 ;;
esac
[[ "$port" =~ ^[0-9]+$ ]] || { echo "METANET_PORT ist keine Zahl: '$port'" >&2; exit 1; }

# Schutz vor einem leeren oder falschen Zielordner: --delete würde dort alles löschen.
# Die Wurzel «/» nur bei ftps, wo das Konto auf den Ordner der Website beschränkt ist.
# shellcheck disable=SC2088  # «~» ist hier wörtlich gemeint
case "$remote" in
  "" | "." | "./" | "~" | "~/" | *..* | *"'"* | *'"'*)
    echo "METANET_PATH ungültig: '$remote'" >&2; exit 1 ;;
  "/")
    [ "$protocol" = ftps ] || { echo "METANET_PATH '/' nur mit ftps erlaubt" >&2; exit 1; } ;;
esac
remote=${remote%/}
# Lauf ohne neue Daten (Modus status) bringt nur data/status.json mit, keine index.html
if [ "$mode" = status ]; then
  [ -f "$src/data/status.json" ] || { echo "$src/data/status.json fehlt" >&2; exit 1; }
else
  [ -f "$src/index.html" ] || { echo "$src/index.html fehlt, kein Website-Ordner" >&2; exit 1; }
fi

if [ "$protocol" = ftps ]; then
  : "${LFTP_PASSWORD:?LFTP_PASSWORD fehlt (Secret METANET_FTP_PASSWORD)}"
  fp=${METANET_TLS_FINGERPRINT:-}
  if [ -n "$fp" ] && ! [[ "$fp" =~ ^[0-9A-Fa-f:]+$ ]]; then
    echo "METANET_TLS_FINGERPRINT ungültig" >&2; exit 1
  fi
  connect="
    set ftp:ssl-force yes
    set ftp:ssl-protect-data yes
    set ftp:ssl-protect-list yes
    set ftp:ssl-auth TLS
    set ftp:passive-mode yes
    set ssl:verify-certificate yes
    ${fp:+set ssl:verify-certificate/$fp no}
    open --env-password -u '$METANET_USER' -p $port ftp://$METANET_HOST"
else
  ssh_cmd="ssh -a -x -i $HOME/.ssh/deploy -o IdentitiesOnly=yes -o BatchMode=yes"
  ssh_cmd="$ssh_cmd -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$HOME/.ssh/known_hosts"
  connect="
    set sftp:auto-confirm no
    set sftp:connect-program '$ssh_cmd'
    open -u '$METANET_USER,' -p $port sftp://$METANET_HOST"
fi

lftp_run() {
  lftp -c "
    set cmd:fail-exit yes
    set net:max-retries 3
    set net:timeout 30
    # Erst unter temporärem Namen hochladen, dann umbenennen: kein halber Stand einer Datei.
    set xfer:use-temp-file yes
    $connect
    $1"
}

marker=.politmap-deploy
assets_index=.politmap-assets
# Nie löschen: Zertifikats-Prüfung von Let's Encrypt, Dateien des Hosters, die Marke und
# pruefung.json samt Temporärdatei (schreibt der Auslöser auf dem Hosting, nicht der Upload).
keep="--exclude ^\.well-known/ --exclude ^cgi-bin/ --exclude ^\.politmap-deploy\$"
keep="$keep --exclude ^\.?pruefung\.json"
# Stand der Abholung (deploy/website-abholen.php, Upload ohne FTP) schreibt das Hosting selbst.
keep="$keep --exclude ^abholung\.json"
# Beim Upload zusätzlich nie: assets/ (räumt prune_assets auf) und dessen Verzeichnis.
# guard_target vergleicht ohne diese Ausnahmen, damit der erste Upload alles Fremde zeigt.
keep_upload="$keep --exclude ^assets/ --exclude ^\.politmap-assets\$"

# Warum keine Verbindung? Gibt nur die TCP-Erreichbarkeit des Ports, Antwortcodes des Servers und
# Fehlerarten aus, nie Adresse, Name oder Begrüssung des Servers (öffentliche Logs, 17.12.2026).
connect_diag() {
  local tcp out
  # «nicht erreichbar» umfasst auch Namensauflösung und IPv4/IPv6-Probleme.
  if timeout 10 bash -c 'exec 3<>"/dev/tcp/$1/$2"' _ "$METANET_HOST" "$port" 2>/dev/null; then
    tcp=offen
  else
    tcp="nicht erreichbar"
  fi
  echo "Diagnose: TCP-Port $port $tcp" >&2
  out=$(timeout 60 lftp -d -c "
    set cmd:fail-exit yes
    set net:max-retries 1
    set net:timeout 20
    $connect
    cd '${remote:-/}'" 2>&1) || true
  grep -oE '<--- [0-9]{3}|Connection (timed out|refused|reset by peer)|No route to host|Network is unreachable|Login (failed|incorrect)|Timeout|max-retries exceeded|Certificate verification|SSL_connect|SSL handshake failed|gnutls_handshake|Host key verification failed|Permission denied|Name or service not known|Temporary failure in name resolution' \
    <<<"$out" | sort | uniq -c | sed 's/^/Diagnose: /' >&2 || true
}

guard_target() {
  local listing dry deletions try
  # Das Hosting nimmt Verbindungen von GitHub zeitweise nicht an (7.12.2026 nach Uploads einige
  # Minuten, 17.12.2026 mehrmals über 15 Minuten). Darum sechs Versuche, mit Diagnose 15 bis
  # 22 Minuten: Scheitert erst das Auflisten, ist noch nichts hochgeladen und nichts gelöscht.
  # Bleibende Fehler (Passwort, Pfad) melden sich so erst nach dieser Wartezeit.
  for try in 1 2 3 4 5 6; do
    listing=$(lftp_run "cd '${remote:-/}'; cls -1") && break
    if [ "$try" = 1 ] || [ "$try" = 6 ]; then
      connect_diag
    fi
    if [ "$try" = 6 ]; then
      echo "Zielordner nicht lesbar: ${remote:-/}" >&2
      exit 1
    fi
    echo "Hosting nicht erreichbar, neuer Versuch in 60 s ($try von 6)" >&2
    sleep 60
  done
  # Ein Ordner mit httpdocs/ oder logs/ ist der ganze Webspace (Plesk), nicht der Ordner der
  # Website. Dort würde --delete andere Websites löschen.
  if grep -qE '(^|/)(httpdocs|logs)/?$' <<<"$listing"; then
    echo "Zielordner ${remote:-/} enthält httpdocs/ oder logs/: das ist der ganze Webspace," \
      "nicht der Ordner der Website. Abbruch, nichts hochgeladen und nichts gelöscht." >&2
    exit 1
  fi
  grep -qx "$marker" <<<"$listing" && return 0
  # Erster Upload in diesen Ordner: Was würde gelöscht? (Adresse samt Anmeldung aus der
  # Ausgabe entfernen, nur Pfade zeigen.)
  dry=$(lftp_run "mirror -R --dry-run --no-perms --delete $keep '$src' '${remote:-/}'")
  # Jede Zeile mit «rm» zählt als Löschung (Supervision BC4); sed dient nur der Anzeige.
  grep -q '^rm' <<<"$dry" || return 0
  deletions=$(grep '^rm' <<<"$dry" | sed -E 's#^(rm( -r)?) [a-z]+://[^/]*#\1 #; t; s#^rm.*#rm (Pfad nicht lesbar)#')
  if [ "${ALLOW_CLEAR:-}" = true ]; then
    echo "Erster Upload, löscht auf Wunsch (ziel_leeren):"
    while read -r d; do echo "  $d"; done <<<"$deletions"
    return 0
  fi
  echo "::error::Erster Upload in ${remote:-/}: Dort liegen Dateien, die nicht zur Website" \
    "gehören und gelöscht würden. Abbruch, nichts hochgeladen und nichts gelöscht."
  while read -r d; do echo "  $d"; done <<<"$deletions"
  echo "Gehören sie weg, den Workflow von Hand mit «ziel_leeren» starten (docs/betrieb.md)."
  exit 1
}

# Alte Dateien in assets/ löschen, die seit ASSET_KEEP_DAYS zu keinem Stand mehr gehören.
# Nie fatal: Jeder Fehler ergibt eine Warnung, und nichts wird gelöscht.
prune_assets() {
  local work listing top old new names quoted n cmd
  work=$(mktemp -d)
  listing="$work/listing" old="$work/old" new="$work/new"
  warn() { echo "::warning::Alte Dateien in assets/ nicht aufgeräumt: $1. Nichts gelöscht."; }
  if ! lftp_run "cd '$remote/assets'; cls -1" > "$listing"; then
    warn "Liste von assets/ nicht lesbar"; rm -rf "$work"; return 0
  fi
  if ! top=$(lftp_run "cd '${remote:-/}'; cls -1"); then
    warn "Zielordner nicht lesbar"; rm -rf "$work"; return 0
  fi
  if grep -qx "$assets_index" <<<"$top"; then
    if ! lftp_run "get '$remote/$assets_index' -o '$old'" || [ ! -f "$old" ]; then
      warn "$assets_index nicht lesbar"; rm -rf "$work"; return 0
    fi
  else
    : > "$old"
  fi
  # Nur deploy/ und python3 ohne uv im Job «upload»: deploy/ braucht nur die Standardbibliothek.
  if ! names=$(PYTHONPATH="$repo" python3 -m deploy assets "$listing" "$old" "$src/assets" --out "$new"); then
    warn "Auswertung gescheitert"; rm -rf "$work"; return 0
  fi
  # Namen sind geprüft (nur Buchstaben, Ziffern, . _ -, kein Punkt oder Strich am Anfang); trotzdem quoten.
  quoted="" n=0
  while read -r name; do
    [[ "$name" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ ]] || { warn "unerwarteter Name"; rm -rf "$work"; return 0; }
    quoted="$quoted '$name'" n=$((n + 1))
  done < <(grep -v '^$' <<<"$names" || true)
  # Zuerst das Verzeichnis, dann löschen: Scheitert das Löschen, bekommen die Dateien beim
  # nächsten Upload einen neuen Eintrag und bleiben länger, nie kürzer.
  cmd="put '$new' -o '$remote/$assets_index'"
  [ "$n" -eq 0 ] || cmd="$cmd; cd '$remote/assets'; rm$quoted"
  if ! lftp_run "$cmd"; then
    warn "Verzeichnis schreiben oder Löschen gescheitert"; rm -rf "$work"; return 0
  fi
  echo "assets/: $n alte Datei(en) gelöscht (älter als die Frist in deploy/site.py)"
  rm -rf "$work"
}

case "$mode" in
  full)
    guard_target
    # 1. Neue Dateien mit Hash im Namen. Die alten bleiben, bis die Seiten umgestellt sind.
    lftp_run "mirror -R --no-perms --parallel=4 '$src/assets' '$remote/assets'"
    # 2. Seiten, Daten und Server-Regeln; danach löschen, was nicht mehr zum Stand gehört,
    #    ausser in assets/ (Schritt 4).
    lftp_run "mirror -R --no-perms --parallel=4 --delete $keep_upload '$src' '${remote:-/}'"
    # 3. Marke: dieser Ordner gehört der Website, künftige Uploads dürfen hier löschen.
    stamp=$(mktemp)
    date -u +%Y-%m-%dT%H:%M:%SZ > "$stamp"
    lftp_run "put '$stamp' -o '$remote/$marker'"
    rm -f "$stamp"
    # 4. Alte Dateien in assets/. Nach der Marke: Der Stand ist vollständig online und markiert,
    #    das Aufräumen ist Zusatz und darf scheitern, ohne den Upload rot zu machen.
    prune_assets
    ;;
  status)
    lftp_run "mkdir -p -f '$remote/data'; put -O '$remote/data' '$src/data/status.json'"
    ;;
  *)
    echo "Unbekannter Modus: $mode" >&2
    exit 1
    ;;
esac
echo "Hochgeladen ($mode, $protocol) nach ${remote:-/}"
