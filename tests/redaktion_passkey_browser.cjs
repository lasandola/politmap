// Passkeys im echten Browser (tests/test_redaktion.py, test_passkey_browser): Chromium mit
// virtuellem Authenticator über CDP (WebAuthn.addVirtualAuthenticator), gegen den Testserver.
//
//   node tests/redaktion_passkey_browser.cjs <Basis-URL mit localhost> <Passwort> <TOTP-Schlüssel>
//
// Ablauf: mit Passwort und App-Code anmelden, im Konto einen Passkey hinzufügen, abmelden, mit
// Passkey anmelden; ohne Nutzerprüfung am Gerät erscheint die Fehlermeldung im Bereich role=alert,
// vorher «Warte auf Bestätigung am Gerät …» im Bereich role=status. Ohne WebAuthn im Browser bleibt
// der Knopf versteckt, und der Fokus steht im Passwortfeld.
// Ohne Playwright oder ohne startbaren Browser endet das Skript mit 77 (Test übersprungen).
// CommonJS, damit require auch global installiertes Playwright findet (NODE_PATH).
'use strict'

const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')

let chromium
try {
  ;({ chromium } = require('playwright'))
} catch {
  console.log('Playwright fehlt')
  process.exit(77)
}

const [base, password, secret] = process.argv.slice(2)

function totp(key, at) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  let bits = ''
  for (const c of key.replace(/\s/g, '')) bits += alphabet.indexOf(c).toString(2).padStart(5, '0')
  const bytes = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)))
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30)))
  const hash = crypto.createHmac('sha1', bytes).update(counter).digest()
  const offset = hash[hash.length - 1] & 0x0f
  return String((hash.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, '0')
}

function check(ok, name) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name)
  if (!ok) process.exitCode = 1
}

;(async () => {
  let browser
  try {
    browser = await chromium.launch({ channel: process.env.PW_CHANNEL || undefined })
  } catch (e) {
    console.log('Browser startet nicht: ' + String(e.message).split('\n')[0])
    process.exit(77)
  }
  const page = await browser.newPage()
  // Der PHP-Testserver liest keine .htaccess: CSP von dort selbst setzen (kein Inline-Skript)
  const htaccess = fs.readFileSync(path.join(__dirname, '..', 'deploy', 'redaktion', '.htaccess'), 'utf8')
  const csp = htaccess.match(/Content-Security-Policy "([^"]+)"/)[1]
  await page.route('**/*', async (route) => {
    const response = await route.fetch({ maxRedirects: 0 })
    await route.fulfill({ response, headers: { ...response.headers(), 'content-security-policy': csp } })
  })
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => {
    if (m.type() === 'error' && /Content Security Policy|Refused/.test(m.text())) errors.push(m.text())
  })
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('WebAuthn.enable')
  const { authenticatorId } = await cdp.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2',
      transport: 'internal',
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  })

  try {
    // Ohne Passkeys: kein Knopf auf der Anmeldeseite
    await page.goto(base + '/redaktion/')
    check((await page.locator('[data-passkey]').count()) === 0, 'Anmeldeseite ohne Passkey-Knopf')

    // Passwort und App-Code (nächster Code: der der Einrichtung gilt nicht noch einmal)
    await page.fill('input[name=password]', password)
    await page.fill('input[name=totp]', totp(secret, Date.now() / 1000 + 30))
    await Promise.all([page.waitForURL(/\/redaktion\/de\/$/), page.click('form[action="/redaktion/anmelden"] button')])

    // Konto: frisch bestätigt durch die Anmeldung, Knopf sichtbar, Hinweis ohne WebAuthn versteckt
    await page.goto(base + '/redaktion/konto')
    const add = page.getByRole('button', { name: 'Passkey hinzufügen' })
    check(await add.isVisible(), 'Knopf «Passkey hinzufügen» sichtbar')
    check(!(await page.locator('.passkey-ohne').isVisible()), 'Hinweis ohne WebAuthn versteckt')
    await page.getByLabel(/^Name/).fill('Virtuell')
    await Promise.all([page.waitForURL(/\/redaktion\/konto$/), add.click()])
    await page.waitForSelector('text=Passkey «Virtuell» hinzugefügt.')
    check(true, 'Passkey hinzugefügt')
    const { credentials } = await cdp.send('WebAuthn.getCredentials', { authenticatorId })
    check(credentials.length === 1 && credentials[0].isResidentCredential, 'auffindbarer Passkey auf dem Gerät')

    // Abmelden, dann mit Passkey anmelden
    await Promise.all([page.waitForURL(/\/redaktion\/$/), page.getByRole('button', { name: 'Abmelden' }).click()])

    // Browser ohne WebAuthn: Knopf versteckt, Fokus im Passwortfeld (index.php lässt autofocus weg)
    const plain = await browser.newPage()
    await plain.addInitScript(() => {
      Object.defineProperty(window, 'PublicKeyCredential', { value: undefined, configurable: true })
    })
    await plain.goto(base + '/redaktion/')
    await plain.waitForLoadState('load')
    check(!(await plain.getByRole('button', { name: 'Mit Passkey anmelden' }).isVisible()), 'ohne WebAuthn kein Knopf')
    check(await plain.locator('input[name=password]').evaluate((el) => el === document.activeElement),
      'ohne WebAuthn Fokus im Passwortfeld')
    await plain.close()

    await page.goto(base + '/redaktion/fr/about/')
    const signIn = page.getByRole('button', { name: 'Mit Passkey anmelden' })
    check(await signIn.isVisible(), 'Knopf «Mit Passkey anmelden» sichtbar')
    check(await signIn.evaluate((el) => el === document.activeElement), 'Fokus auf dem Passkey-Knopf')

    // Ohne Nutzerprüfung am Gerät: Meldung im Bereich role=alert, keine Anmeldung
    await cdp.send('WebAuthn.setUserVerified', { authenticatorId, isUserVerified: false })
    // Jeden Stand im Bereich role=status mitschreiben (die Gerätebestätigung ist hier sofort vorbei)
    await page.evaluate(() => {
      const el = document.querySelector('[role=status]')
      window.statusLog = []
      new MutationObserver(() => window.statusLog.push(el.textContent)).observe(el, { childList: true, characterData: true, subtree: true })
    })
    await signIn.click()
    const alert = page.getByRole('alert')
    await alert.filter({ hasText: /\S/ }).waitFor({ timeout: 15000 })
    check(/Abgebrochen|nicht angenommen/.test(await alert.textContent()), 'Fehlermeldung ohne Nutzerprüfung')
    check(await signIn.isEnabled(), 'Knopf danach wieder bereit')
    const statusLog = await page.evaluate(() => window.statusLog)
    check(statusLog.includes('Warte auf Bestätigung am Gerät …') && (await page.getByRole('status').textContent()) === '',
      'Stand «Warte auf Bestätigung am Gerät …» in role=status, danach leer')

    await cdp.send('WebAuthn.setUserVerified', { authenticatorId, isUserVerified: true })
    // Die Anmeldeseite hat schon diese Adresse: auf den Editor warten, nicht auf die URL
    await signIn.click()
    await page.waitForFunction(() => document.title === 'Editor', null, { timeout: 15000 }).catch(() => {})
    check((await page.title()) === 'Editor' && page.url() === base + '/redaktion/fr/about/',
      'mit Passkey angemeldet, Ziel wie verlangt')
    const res = await page.request.get(base + '/redaktion/api/session')
    check(res.status() === 200, 'Sitzung angemeldet')
  } catch (e) {
    check(false, 'Ablauf: ' + String(e.message).split('\n')[0])
  }
  check(errors.length === 0, 'keine Skript- oder CSP-Fehler ' + errors.join(' | '))
  await browser.close()
})()
