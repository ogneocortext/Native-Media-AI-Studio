// Probe v3: scan a grid over the still-hot region and report hit materials.
import { chromium } from 'playwright';
import { launchChromium } from './browser-launch.mjs';

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await launchChromium();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
await page.goto('http://127.0.0.1:5173/room', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('canvas', { timeout: 30000 });
await sleep(6000);

const views = [
  ['Entry', [[700, 600], [750, 620], [650, 580], [800, 650]]],
  ['Wide', [[850, 650], [830, 620], [870, 680], [800, 600]]],
];

for (const [name, pts] of views) {
  await page.getByRole('button', { name, exact: true }).click();
  await sleep(2200);
  for (const [px, py] of pts) {
    const result = await page.evaluate(([px, py]) => {
      const R = window.__room;
      const T = window.__THREE;
      const { camera, scene } = R;
      const rc = new T.Raycaster();
      rc.setFromCamera(new T.Vector2((px / 1600) * 2 - 1, -((py / 1000) * 2 - 1)), camera);
      const h = rc.intersectObjects(scene.children, true).filter(x => x.distance < 30).slice(0, 2);
      return h.map(x => {
        const m = Array.isArray(x.object.material) ? x.object.material[0] : x.object.material;
        let anc = x.object;
        while (anc.parent && anc.parent.type !== 'Scene') anc = anc.parent;
        return {
          d: +x.distance.toFixed(2),
          pt: x.point.toArray().map(v => +v.toFixed(2)),
          mat: m && m.color ? '#' + m.color.getHexString() : null,
          emi: m && m.emissive ? m.emissiveIntensity : null,
          map: !!(m && m.map),
          geo: x.object.geometry ? x.object.geometry.type : null,
        };
      });
    }, [px, py]);
    console.log(`${name} @(${px},${py})`, JSON.stringify(result));
  }
}
await browser.close();
