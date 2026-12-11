const { chromium } = require('playwright');
const [,, url, w, open] = process.argv;
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: +w, height: 900 } });
  await p.goto(url, { waitUntil: 'networkidle' }); await p.waitForTimeout(500);
  if (open === '1') { await p.evaluate(() => document.querySelectorAll('details').forEach(d => d.open = true)); await p.waitForTimeout(300); }
  const r = await p.evaluate(() => {
    const ov = () => document.documentElement.scrollWidth - document.documentElement.clientWidth;
    const base = ov(); const res = [];
    function name(e){ return e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\s+/).join('.') : ''); }
    function walk(el, path) {
      for (const c of el.children) {
        const old = c.style.display; c.style.display = 'none'; const o = ov(); c.style.display = old;
        if (o < base) { // this subtree contributes
          const sub = path + ' > ' + name(c);
          // check if any child alone fixes
          let found = false;
          for (const cc of c.children) { const od = cc.style.display; cc.style.display = 'none'; const o2 = ov(); cc.style.display = od; if (o2 < base) { found = true; } }
          if (found) walk(c, sub); else res.push(sub + ` (alone fixes to ${o})`);
        }
      }
    }
    walk(document.body, 'body');
    return { base, res: res.slice(0, 20) };
  });
  console.log('base', r.base); r.res.forEach(x => console.log(' ', x)); await b.close();
})();
