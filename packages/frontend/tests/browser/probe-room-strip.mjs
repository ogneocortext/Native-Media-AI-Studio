// Probe v4: vertical strip through the persistent hot cell in Entry view.
import { chromium } from 'playwright';
import { launchChromium } from './browser-launch.mjs';

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await launchChromium();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
await page.goto('http://127.0.0.1:5173/room', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('canvas', { timeout: 30000 });
await sleep(6000);
await page.getByRole('button', { name: 'Entry', exact: true }).click();
await sleep(2200);

for (const [px, py] of [[700, 250], [700, 400], [700, 550], [700, 700], [600, 550], [800, 550]]) {
  const result = await page.evaluate(([px, py]) => {
    const R = window.__room;
    const T = window.__THREE;
    const { camera, scene } = R;
    const rc = new T.Raycaster();
    rc.setFromCamera(new T.Vector2((px / 1600) * 2 - 1, -((py / 1000) * 2 - 1)), camera);
    const h = rc.intersectObjects(scene.children, true).filter(x => x.distance < 30).slice(0, 2);
    return h.map(x => {
      const m = Array.isArray(x.object.material) ? x.object.material[0] : x.object.material;
      return {
        d: +x.distance.toFixed(2),
        pt: x.point.toArray().map(v => +v.toFixed(2)),
        mat: m && m.color ? '#' + m.color.getHexString() : null,
        emi: m ? m.emissiveIntensity : null,
        map: !!(m && m.map),
        geo: x.object.geometry ? x.object.geometry.type : null,
      };
    });
  }, [px, py]);
  console.log(`@(${px},${py})`, JSON.stringify(result));
}
await browser.close();
