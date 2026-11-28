import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(5000);
const info = await p.evaluate(() => {
  const pill = [...document.querySelectorAll('span')].find((el) =>
    /Maya · (Idle|Working)/.test(el.textContent || '') && el.children.length <= 3);
  const pillRect = pill ? pill.getBoundingClientRect().toJSON() : null;
  const tabs = [...document.querySelectorAll('button')].filter((el) =>
    /Pocket TTS|F5-TTS local|Live duplex/.test(el.textContent)).map((el) => {
      const r = el.getBoundingClientRect();
      return { text: el.textContent.trim(), right: Math.round(r.right), fullyVisible: r.right <= 1475 && r.left >= 0 };
    });
  const topbar = document.querySelector('.layout-topbar');
  const tb = topbar ? topbar.getBoundingClientRect().toJSON() : null;
  // rightmost element inside topbar
  let rightmost = null;
  if (topbar) {
    for (const el of topbar.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width && (!rightmost || r.right > rightmost.right)) rightmost = { tag: el.tagName, text: (el.textContent||'').trim().slice(0,40), right: Math.round(r.right) };
    }
  }
  // chip texts
  const chips = topbar ? [...topbar.querySelectorAll('a,span')].filter(e=>e.title).map(e=>({t:e.title.slice(0,60)})) : [];
  return { pillText: pill ? pill.textContent.trim() : null, pillRect, tabs, topbarRect: tb, rightmost, chipCount: chips.length, chips: chips.slice(0,6) };
});
console.log(JSON.stringify(info, null, 1));
await p.screenshot({ path: 'tests/browser/out/vl-item2.png' });
await b.close();
