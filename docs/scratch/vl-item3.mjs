import { chromium } from 'playwright';
const OUT = 'tests/browser/out';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await chromium.launch();

async function survey(width) {
  const p = await b.newPage({ viewport: { width, height: 852 } });
  await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
  await p.waitForTimeout(4500);
  const info = await p.evaluate(() => {
    const rail = [...document.querySelectorAll('aside')].find((a) => /Maya's line/.test(a.textContent));
    const rr = rail ? rail.getBoundingClientRect().toJSON() : null;
    const cards = [...document.querySelectorAll('main *')].filter((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 300 && /Pocket TTS|F5-TTS/.test(el.textContent || '') && el.children.length > 3;
    });
    // find engine column left edge
    const tabs = [...document.querySelectorAll('button')].find((el) => el.textContent.trim() === 'Live duplex');
    const tr = tabs ? tabs.getBoundingClientRect() : null;
    const bodyText = document.body.innerText;
    return {
      railRect: rr ? { x: Math.round(rr.x), y: Math.round(rr.y), w: Math.round(rr.width) } : null,
      railTitle: /Maya's line/.test(bodyText),
      waitingLine: (bodyText.match(/\d+ waiting|Nothing waiting/) || [null])[0],
      toggleText: (bodyText.match(/Listen for Maya[^\n]*/) || [null])[0],
      tabsRight: tr ? Math.round(tr.right) : null,
    };
  });
  await p.screenshot({ path: `${OUT}/vl-item3-${width}.png` });
  await p.close();
  return info;
}

console.log('1475:', JSON.stringify(await survey(1475)));
console.log('1024:', JSON.stringify(await survey(1024)));
await b.close();
