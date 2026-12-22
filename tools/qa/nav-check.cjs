// Prüft, ob Kopf (Navigation, Sprachen) und Fuss auf allen Seiten gleich sind.
// Aufruf: node nav-check.cjs <Basis-URL> [Sprache …]   z. B. node nav-check.cjs http://localhost:4173 de fr it
// Braucht Playwright (in der Cloud-Umgebung vorinstalliert). Exit 1, wenn sich die Navigation
// unterscheidet, ein Eintrag ins Leere führt (404) oder eine Seite einen Programmfehler wirft.
//
// Version 2 (7.12.2026): Die Seiten werden nicht mehr fest aufgezählt, sondern aus Kopf und Fuss
// der Startseite gesammelt. Neue Seiten (z. B. Angebot) und eine eigene Startseite statt der
// Weiterleitung auf die Bilanz sind damit ohne Anpassung abgedeckt. Dazu kommen immer eine
// Abstimmung (aus der Liste der Abstimmungen), die Legislatur beider Räte (aus dem Auswahlband der
// Session-Seite, 12.12.2026) und eine unbekannte Adresse (404).
const { chromium } = require('playwright');

const base = (process.argv[2] || 'http://localhost:4173').replace(/\/$/, '');
const langs = process.argv.slice(3).length ? process.argv.slice(3) : ['de', 'fr'];

const snapshot = () => ({
  nav: Array.from(document.querySelectorAll('.site-nav a')).map((a) => a.textContent.trim()).join(' | '),
  langs: Array.from(document.querySelectorAll('.lang-switch a')).map((a) => a.textContent.trim()).join(','),
  footer: Array.from(document.querySelectorAll('footer nav a')).map((a) => a.textContent.trim()).join(' | '),
  main: (document.querySelector('main') || document.body).innerText.trim().slice(0, 400),
});

// Eigene Seiten aus Kopf und Fuss: gleiche Herkunft, keine Dateien (z. B. Lizenztexte), kein mailto
const ownLinks = () =>
  Array.from(document.querySelectorAll('.site-nav a, footer nav a'))
    .map((a) => [a.textContent.trim(), a.href])
    .filter(([, href]) => href.startsWith(location.origin) && !/\.[a-z0-9]{2,4}$/i.test(new URL(href).pathname));

(async () => {
  const b = await chromium.launch();
  let failed = false;
  const fail = (msg) => {
    failed = true;
    console.log(msg);
  };
  for (const lang of langs) {
    for (const vp of [{ width: 1200, height: 800 }, { width: 390, height: 800 }]) {
      const p = await b.newPage({ viewport: vp, deviceScaleFactor: 1 });
      const errs = [];
      p.on('pageerror', (e) => errs.push(`${p.url()}: ${e.message}`));
      const visit = async (url) => {
        await p.goto(url, { waitUntil: 'networkidle' });
        // Ohne data-ready steht nur der vorgerenderte Inhalt: Die App ist gescheitert (web/src/main.tsx)
        await p.waitForSelector('#root[data-ready]', { state: 'attached', timeout: 20_000 }).catch(() => errs.push(`${p.url()}: App nicht gestartet`));
        await p.waitForTimeout(400);
        return p.evaluate(snapshot);
      };

      // 404 zuerst: ihr Inhalt dient als Vergleich, ob ein Eintrag ins Leere führt
      const notFound = await visit(`${base}/${lang}/gibt-es-nicht/`);
      const start = await visit(`${base}/${lang}/`);
      const pages = [['Start', p.url(), start]];
      const links = await p.evaluate(ownLinks);
      const seenUrls = new Set([p.url()]);
      for (const [label, href] of links) {
        if (seenUrls.has(href)) continue;
        seenUrls.add(href);
        pages.push([label, href, await visit(href)]);
        // Von der Session beider Räte (Ziel von «Bilanz») aus die Legislatur beider Räte im Zeitraum-Wähler (Umschalter Legislatur)
        if (/^\/[a-z]{2}\/\d{4}\/$/.test(new URL(href).pathname)) {
          const legHref = await p.evaluate(() => {
            const a = Array.from(document.querySelectorAll('.zr a')).find((x) => /^\/[a-z]{2}\/leg\d+\/$/.test(new URL(x.href).pathname));
            return a ? a.href : null;
          });
          if (legHref && !seenUrls.has(legHref)) {
            seenUrls.add(legHref);
            pages.push(['Legislatur', legHref, await visit(legHref)]);
          }
        }
        // Von der Liste der Abstimmungen aus eine einzelne Abstimmung dazunehmen
        if (/\/votes\/?$/.test(new URL(href).pathname)) {
          const voteHref = await p.evaluate(() => {
            const a = Array.from(document.querySelectorAll('main a')).find((x) => /\/votes\/\d+\/?$/.test(x.getAttribute('href') || ''));
            return a ? a.href : null;
          });
          if (voteHref && !seenUrls.has(voteHref)) {
            seenUrls.add(voteHref);
            pages.push(['Abstimmung', voteHref, await visit(voteHref)]);
          } else if (!voteHref) fail(`ABWEICHUNG ${lang} ${vp.width}px: keine Abstimmung in der Liste gefunden`);
        }
      }
      pages.push(['404', `${base}/${lang}/gibt-es-nicht/`, notFound]);

      if (start.nav.split(' | ').filter(Boolean).length < 2) fail(`ABWEICHUNG ${lang} ${vp.width}px: Kopf hat weniger als zwei Einträge`);
      const ref = JSON.stringify({ nav: start.nav, langs: start.langs, footer: start.footer });
      for (const [name, url, s] of pages) {
        const path = new URL(url).pathname;
        console.log(`${lang} ${vp.width}px ${name.slice(0, 14).padEnd(14)} ${path.padEnd(28)} nav: ${s.nav || '–'} · Sprachen: ${s.langs} · Fuss: ${s.footer}`);
        if (JSON.stringify({ nav: s.nav, langs: s.langs, footer: s.footer }) !== ref)
          fail(`ABWEICHUNG ${lang} ${vp.width}px: ${name} (${path}) hat eine andere Navigation als die Startseite`);
        if (name !== '404' && s.main === notFound.main) fail(`ABWEICHUNG ${lang} ${vp.width}px: ${name} (${path}) führt auf die Fehlerseite`);
      }
      if (errs.length) fail(`FEHLER ${lang} ${vp.width}px: ${errs.join('; ')}`);
      await p.close();
    }
  }
  await b.close();
  process.exit(failed ? 1 : 0);
})();
