const { chromium, devices } = require('playwright');
const base = process.argv[2] || 'http://localhost:4173';
const pages=['/de/','/de/5216/','/de/leg52/','/de/nr/5216/','/de/nr/5216/votes/','/de/nr/5216/votes/39015/','/de/nr/5216/workshop/','/de/nr/leg52/','/de/nr/5216/group/s/','/de/method/','/de/about/'];
(async () => { const b = await chromium.launch(); const ctx = await b.newContext({ ...devices['iPhone 13'] });
for (const u of pages) { const p = await ctx.newPage(); await p.goto(base+u, { waitUntil: 'networkidle' }); await p.waitForTimeout(400);
const r = await p.evaluate(() => { const m = new Map();
for (const el of document.querySelectorAll('a[href], button, summary, [role=button], input, select')) { const s = getComputedStyle(el); if (s.display==='none'||s.visibility==='hidden') continue; const r = el.getBoundingClientRect(); if (!r.width) continue;
 if (r.height < 24 || r.width < 24) { // inline links in text are exempt by WCAG
   const inline = el.tagName==='A' && s.display==='inline' && el.parentElement && /P|LI|DD|SPAN/.test(el.parentElement.tagName);
   if (inline) continue;
   const k = el.tagName.toLowerCase()+'.'+(typeof el.className==='string'?el.className.split(' ').join('.'):'') + ` ${Math.round(r.width)}x${Math.round(r.height)}`; m.set(k,(m.get(k)||0)+1); } }
return [...m.entries()].slice(0,12).map(([k,v])=>v+'× '+k).join('\n  '); });
console.log(u+'\n  '+r); await p.close(); }
await b.close(); })();
