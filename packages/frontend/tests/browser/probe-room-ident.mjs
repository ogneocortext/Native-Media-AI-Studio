// Identify which mesh occupies a world point.
import { chromium } from 'playwright';
import { launchChromium } from './browser-launch.mjs';

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await launchChromium();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
await page.goto('http://127.0.0.1:5173/room', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('canvas', { timeout: 30000 });
await sleep(6000);

const result = await page.evaluate(() => {
  const R = window.__room;
  const T = window.__THREE;
  const { scene } = R;
  const target = new T.Vector3(-0.3, 0.96, -0.01);
  const found = [];
  scene.traverse(o => {
    if (!(o.isMesh)) return;
    o.geometry.computeBoundingBox();
    const bb = o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld);
    if (bb.containsPoint(target)) {
      const m = Array.isArray(o.material) ? o.material[0] : o.material;
      // ancestor chain names/types
      const chain = [];
      let a = o;
      while (a && a.type !== 'Scene') { chain.push(a.type + (a.name ? ':' + a.name : '')); a = a.parent; }
      found.push({
        chain: chain.join('<'),
        matColor: m && m.color ? '#' + m.color.getHexString() : null,
        map: !!(m && m.map),
        worldPos: o.getWorldPosition(new T.Vector3()).toArray().map(v => +v.toFixed(2)),
      });
    }
  });
  return found.slice(0, 10);
});
console.log(JSON.stringify(result, null, 1));
await browser.close();
