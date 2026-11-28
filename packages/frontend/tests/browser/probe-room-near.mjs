// Find meshes near a world point (distance from bbox center).
import { chromium } from 'playwright';
import { launchChromium } from './browser-launch.mjs';

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await launchChromium();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
await page.goto('http://127.0.0.1:5173/room', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('canvas', { timeout: 30000 });
await sleep(6000);

const pts = [[-1.32, 0.58, -1.26], [-0.3, 1.04, 0.09]];
for (const pt of pts) {
  const result = await page.evaluate((pt) => {
    const R = window.__room;
    const T = window.__THREE;
    const { scene } = R;
    scene.updateMatrixWorld(true);
    const target = new T.Vector3(...pt);
    const found = [];
    scene.traverse(o => {
      if (!o.isMesh || !o.geometry) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      const bb = o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld);
      const c = bb.getCenter(new T.Vector3());
      const d = c.distanceTo(target);
      if (d < 0.9) {
        const m = Array.isArray(o.material) ? o.material[0] : o.material;
        const chain = [];
        let a = o;
        while (a && a.type !== 'Scene') { chain.push(a.type); a = a.parent; }
        found.push({
          d: +d.toFixed(2),
          center: c.toArray().map(v => +v.toFixed(2)),
          bbMin: bb.min.toArray().map(v => +v.toFixed(2)),
          bbMax: bb.max.toArray().map(v => +v.toFixed(2)),
          mat: m && m.color ? '#' + m.color.getHexString() : null,
          map: !!(m && m.map),
          geo: o.geometry.type,
          chain: chain.join('<'),
        });
      }
    });
    return found.sort((a, b) => a.d - b.d).slice(0, 8);
  }, pt);
  console.log(`=== near ${JSON.stringify(pt)}`);
  console.log(JSON.stringify(result, null, 1));
}
await browser.close();
