import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(5000);
const info = await p.evaluate(() => {
  const pill = [...document.querySelectorAll('span')].find((el) =>
    /Maya · (Idle|Working)/.test(el.textContent || '') && el.children.length <= 3);
  const pr = pill ? pill.getBoundingClientRect() : null;
  const topbar = document.querySelector('.layout-topbar');
  const chips = [];
  if (topbar) {
    for (const el of topbar.querySelectorAll('a[title], span[title]')) {
      const r = el.getBoundingClientRect();
      if (r.width) chips.push({ title: (el.getAttribute('title')||'').slice(0,40), x: Math.round(r.x), y: Math.round(r.y), right: Math.round(r.right), bottom: Math.round(r.bottom) });
    }
  }
  const overlap = pr && chips.some(c => !(pr.right <= c.x || pr.left >= c.right || pr.bottom <= c.y || pr.top >= c.bottom));
  return { pill: pr ? {x:Math.round(pr.x),y:Math.round(pr.y),right:Math.round(pr.right),bottom:Math.round(pr.bottom)} : null, chips, overlap };
});
console.log(JSON.stringify(info, null, 1));
await b.close();
