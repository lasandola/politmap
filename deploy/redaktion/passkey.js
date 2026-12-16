// Passkeys im Redaktionszugang (index.php): «Mit Passkey anmelden» und «Passkey hinzufügen».
// Eigene Datei statt Inline-Skript (CSP script-src 'self'). Ohne WebAuthn bleibt der Bereich
// versteckt, und auf der Anmeldeseite kommt der Fokus ins Passwortfeld (index.php lässt dort den
// Autofokus weg, solange der Knopf erscheinen kann). Anmeldung mit Passwort und App-Code geht auch
// ohne JavaScript. Stand in role=status, Fehler in role=alert.
// Binärdaten als base64url, selbst umgewandelt (nicht jeder Browser kennt
// PublicKeyCredential.parseCreationOptionsFromJSON).
;(() => {
  'use strict'

  const box = document.querySelector('[data-passkey]')
  if (!box) {
    return
  }
  const mode = box.dataset.passkey
  const button = box.querySelector('.passkey-start')
  const message = box.querySelector('.passkey-meldung')
  const status = box.querySelector('.passkey-status')
  if (!window.isSecureContext || !window.PublicKeyCredential || !navigator.credentials || !button || !message || !status) {
    const password = mode === 'anmelden' ? document.querySelector('input[name=password]') : null
    if (password) {
      password.focus()
    }
    return
  }
  const csrf = box.dataset.csrf || ''

  const toBytes = (text) => {
    const b64 = text.replace(/-/g, '+').replace(/_/g, '/')
    const raw = atob(b64 + '='.repeat((4 - (b64.length % 4)) % 4))
    const bytes = new Uint8Array(raw.length)
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
    return bytes
  }

  const toText = (buffer) => {
    const bytes = new Uint8Array(buffer)
    let raw = ''
    for (let i = 0; i < bytes.length; i++) raw += String.fromCharCode(bytes[i])
    return btoa(raw).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  }

  const post = async (path, body) => {
    const res = await fetch('/redaktion/api/passkey/' + path, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify(body),
    })
    let data = {}
    try {
      data = await res.json()
    } catch {
      // Antwort ohne JSON (z. B. Seite «Nicht erlaubt»)
    }
    if (!res.ok) {
      throw new Error(data.error || 'Der Zugang antwortet nicht wie erwartet (' + res.status + ').')
    }
    return data
  }

  // Fehler des Browsers in Worten; Fehler des Zugangs bringen ihre eigene Meldung mit
  const explain = (error) => {
    if (error && error.name === 'NotAllowedError') {
      return 'Abgebrochen oder kein passender Passkey gefunden.'
    }
    if (error && error.name === 'InvalidStateError') {
      return 'Dieser Passkey ist auf diesem Gerät schon eingerichtet.'
    }
    if (error && error.name === 'SecurityError') {
      return 'Unter dieser Adresse funktionieren Passkeys nicht.'
    }
    return error && error.message ? error.message : 'Unbekannter Fehler.'
  }

  const WAITING = 'Warte auf Bestätigung am Gerät …'

  const signIn = async () => {
    const { publicKey: pk } = await post('anmelden-start', {})
    status.textContent = WAITING
    const credential = await navigator.credentials.get({
      publicKey: {
        challenge: toBytes(pk.challenge),
        rpId: pk.rpId,
        timeout: pk.timeout,
        userVerification: pk.userVerification,
      },
    })
    status.textContent = 'Wird geprüft …'
    const r = credential.response
    const result = await post('anmelden', {
      id: toText(credential.rawId),
      clientDataJSON: toText(r.clientDataJSON),
      authenticatorData: toText(r.authenticatorData),
      signature: toText(r.signature),
      userHandle: r.userHandle ? toText(r.userHandle) : null,
      next: box.dataset.next || '',
    })
    window.location.assign(result.next)
  }

  const register = async () => {
    const { publicKey: pk } = await post('hinzufuegen-start', {})
    status.textContent = WAITING
    const credential = await navigator.credentials.create({
      publicKey: {
        rp: pk.rp,
        user: { id: toBytes(pk.user.id), name: pk.user.name, displayName: pk.user.displayName },
        challenge: toBytes(pk.challenge),
        pubKeyCredParams: pk.pubKeyCredParams,
        timeout: pk.timeout,
        attestation: 'none',
        authenticatorSelection: pk.authenticatorSelection,
        excludeCredentials: (pk.excludeCredentials || []).map((c) => ({
          type: 'public-key',
          id: toBytes(c.id),
          transports: c.transports,
        })),
      },
    })
    status.textContent = 'Wird geprüft …'
    const name = box.querySelector('.passkey-name')
    await post('hinzufuegen', {
      name: name ? name.value : '',
      id: toText(credential.rawId),
      clientDataJSON: toText(credential.response.clientDataJSON),
      attestationObject: toText(credential.response.attestationObject),
    })
    window.location.assign('/redaktion/konto')
  }

  box.hidden = false
  document.querySelectorAll('.passkey-ohne').forEach((el) => {
    el.hidden = true
  })
  if (mode === 'anmelden') {
    button.focus()
  }

  button.addEventListener('click', async () => {
    message.textContent = ''
    status.textContent = ''
    button.disabled = true
    try {
      await (mode === 'anmelden' ? signIn() : register())
    } catch (error) {
      status.textContent = ''
      message.textContent = explain(error)
      button.disabled = false
      button.focus()
    }
  })
})()
