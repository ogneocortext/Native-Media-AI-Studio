import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(4000);
const info = await p.evaluate(() => {
  const res = { h1: [], tabs: [], candidates: [] };
  document.querySelectorAll('h1,h2').forEach((el) => {
    const r = el.getBoundingClientRect();
    res.h1.push({ text: el.textContent.trim(), x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width) });
  });
  // mode tab buttons
  document.querySelectorAll('button').forEach((el) => {
    const t = el.textContent.trim();
    if (/pocket|f5|duplex/i.test(t)) {
      const r = el.getBoundingClientRect();
      res.tabs.push({ text: t, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), right: Math.round(r.right) });
    }
  });
  // any element whose own text mentions Working/Idle/Maya and is positioned
  const all = [...document.querySelectorAll('body *')];
  for (const el of all) {
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (r.width === 0 || cs.display === 'none') continue;
    const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' ').trim();
    if (/working|idle/i.test(own) && own.length < 100) {
      res.candidates.push({
        tag: el.tagName, text: own.slice(0, 90), pos: cs.position,
        x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
        cls: (el.className || '').toString().slice(0, 70),
      });
    }
  }
  return res;
});
console.log(JSON.stringify(info, null, 1));
await b.close();
