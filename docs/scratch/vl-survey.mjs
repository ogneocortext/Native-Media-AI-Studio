import { chromium } from 'playwright';
const OUT = 'tests/browser/out';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(4000);
await p.screenshot({ path: `${OUT}/vl-header-before.png`, fullPage: false });
// dump visible text of anything pill-like / fixed positioned
const info = await p.evaluate(() => {
  const els = [...document.querySelectorAll('*')].filter((el) => {
    const cs = getComputedStyle(el);
    return (cs.position === 'fixed' || cs.position === 'absolute') && el.offsetParent !== null;
  });
  return els.slice(0, 30).map((el) => ({
    tag: el.tagName,
    cls: (el.className || '').toString().slice(0, 80),
    text: (el.textContent || '').trim().slice(0, 80),
    rect: el.getBoundingClientRect().toJSON(),
  }));
});
console.log(JSON.stringify(info, null, 1).slice(0, 6000));
await b.close();
