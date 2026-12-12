const { chromium } = require('playwright');
const base = process.argv[2] || 'http://localhost:4173';
const out = process.argv[3] || 'qa-out/shots';
const only = process.argv[4];
const fs = require('fs'); fs.mkdirSync(out, { recursive: true });
const widths = (process.env.W || '320,360,390,768,1024,1280,1440').split(',').map(Number);
const langs = ['de','fr','it'];
const pages = [
  ['home', l=>`/${l}/`],
  ['session', l=>`/${l}/5216/`],
  ['leg-both', l=>`/${l}/leg52/`],
  ['bilanz-nr', l=>`/${l}/nr/5216/`],
  ['bilanz-sr', l=>`/${l}/sr/5216/`],
  ['liste', l=>`/${l}/nr/5216/votes/`],
  ['vote-nr', l=>`/${l}/nr/5216/votes/39015/`],
  ['vote-sr', l=>`/${l}/sr/5216/votes/12246/`],
  ['workshop', l=>`/${l}/nr/5216/workshop/`],
  ['leg', l=>`/${l}/nr/leg52/`],
  ['group', l=>`/${l}/nr/5216/group/s/`],
  ['method', l=>`/${l}/method/`],
  ['data', l=>`/${l}/data/`],
  ['about', l=>`/${l}/about/`],
  ['strategy', l=>`/${l}/strategy/`],
];
(async () => {
  const browser = await chromium.launch();
  const report = [];
  for (const theme of ['light']) for (const lang of (only?only.split(','):langs)) for (const [name, p] of pages) for (const w of widths) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.goto(base + p(lang) + `?theme=${theme}`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(400);
    // open all details to check hidden content too
    await page.evaluate(() => document.querySelectorAll('details').forEach(d => d.open = true));
    await page.waitForTimeout(300);
    const res = await page.evaluate((vw) => {
      const doc = document.documentElement;
      const issues = [];
      const docOverflow = doc.scrollWidth - doc.clientWidth;
      const all = document.querySelectorAll('body *');
      function inScroller(el) {
        let e = el.parentElement;
        while (e && e !== document.body) {
          const s = getComputedStyle(e);
          if (/(auto|scroll|hidden|clip)/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1) return e;
          e = e.parentElement;
        }
        return null;
      }
      for (const el of all) {
        const s = getComputedStyle(el);
        if (s.display === 'none' || s.visibility === 'hidden') continue;
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > vw + 1 || r.left < -1) {
          const sc = inScroller(el);
          const desc = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : '') ;
          if (!sc && !el.classList.contains('skip-link')) issues.push({ el: desc, l: Math.round(r.left), r: Math.round(r.right), text: (el.textContent||'').trim().slice(0, 40) });
        }
      }
      // scroll containers that scroll horizontally (table-scroll etc.)
      const scrollers = [];
      for (const el of all) {
        const s = getComputedStyle(el);
        if (/(auto|scroll)/.test(s.overflowX) && el.scrollWidth > el.clientWidth + 1) {
          scrollers.push((el.tagName.toLowerCase() + '.' + (typeof el.className==='string'?el.className.trim().split(/\s+/).join('.'):'')) + ` ${el.clientWidth}/${el.scrollWidth}`);
        }
      }
      // keep top-level offenders only
      const top = issues.filter((x, i) => i < 400);
      return { docOverflow, issues: top, scrollers };
    }, w);
    // dedupe issues: only those whose parent is not also an issue -> approximate by keeping first 8
    report.push({ lang, name, w, docOverflow: res.docOverflow, n: res.issues.length, issues: res.issues.slice(0, 8), scrollers: res.scrollers });
    if (lang === 'de' || w <= 390) await page.screenshot({ path: `${out}/${lang}-${name}-${w}.png`, fullPage: true });
    await ctx.close();
  }
  await browser.close();
  fs.writeFileSync(out + '/report.json', JSON.stringify(report, null, 1));
  for (const r of report) if (r.docOverflow > 0 || r.n > 0 || r.scrollers.length) console.log(r.lang, r.name, r.w, 'doc+' + r.docOverflow, 'n=' + r.n, JSON.stringify(r.issues.slice(0,4)), r.scrollers.join(' | '));
})();
