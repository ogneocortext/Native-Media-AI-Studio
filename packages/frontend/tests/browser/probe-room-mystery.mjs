// Dump full transform of the mystery mid-room wall hit.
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

const result = await page.evaluate(() => {
  const R = window.__room;
  const T = window.__THREE;
  const { camera, scene } = R;
  const rc = new T.Raycaster();
  rc.setFromCamera(new T.Vector2((690 / 1600) * 2 - 1, -((550 / 1000) * 2 - 1)), camera);
  const h = rc.intersectObjects(scene.children, true).filter(x => x.distance < 30).slice(0, 2);
  return h.map(x => {
    const o = x.object;
    const m = Array.isArray(o.material) ? o.material[0] : o.material;
    const wp = o.getWorldPosition(new T.Vector3());
    const chain = [];
    let a = o;
    while (a && a.type !== 'Scene') { chain.push(`${a.type}@${a.position ? a.position.toArray().map(v=>+v.toFixed(2)) : ''}`); a = a.parent; }
    return {
      pt: x.point.toArray().map(v => +v.toFixed(3)),
      worldPos: wp.toArray().map(v => +v.toFixed(3)),
      localPos: o.position.toArray().map(v => +v.toFixed(3)),
      scale: o.scale.toArray(),
      geoParams: o.geometry.parameters ? JSON.stringify(o.geometry.parameters) : o.geometry.type,
      matColor: m && m.color ? '#' + m.color.getHexString() : null,
      mapImg: m && m.map && m.map.image ? `${m.map.image.width}x${m.map.image.height}` : null,
      chain,
    };
  });
});
console.log(JSON.stringify(result, null, 1));
await browser.close();
