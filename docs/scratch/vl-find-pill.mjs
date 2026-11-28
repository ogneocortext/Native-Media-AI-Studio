import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(4000);
const info = await p.evaluate(() => {
  const out = [];
  const all = [...document.querySelectorAll('body *')];
  for (const el of all) {
    const t = (el.childNodes.length === 1 || el.children.length === 0)
      ? (el.textContent || '').trim() : '';
    if (/working|idle|maya|presence|status/i.test(t) && t.length < 120 && el.children.length <= 3) {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      out.push({
        tag: el.tagName, text: t.slice(0, 90),
        pos: cs.position, x: Math.round(r.x), y: Math.round(r.y),
        w: Math.round(r.width), h: Math.round(r.height),
        cls: (el.className || '').toString().slice(0, 60),
      });
    }
  }
  return out.slice(0, 60);
});
console.log(JSON.stringify(info, null, 1));
await b.close();
