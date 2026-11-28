// Probe v2: per-bookmark — click the bookmark, wait for camera ease, then
// raycast through that view's blown-out blob center.
import { chromium } from 'playwright';
import { launchChromium } from './browser-launch.mjs';

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await launchChromium();
const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
await page.goto('http://127.0.0.1:5173/room', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('canvas', { timeout: 30000 });
await sleep(6000);

// [bookmarkName, blobPixelX, blobPixelY] — blob centers from white-mask analysis
const views = [
  ['Entry', 700, 550],
  ['Her vignette', 730, 500],
  ['Player', 470, 250],
  ['Wide', 830, 620],
];

for (const [name, px, py] of views) {
  await page.getByRole('button', { name, exact: true }).click();
  await sleep(2200);
  const result = await page.evaluate(([px, py]) => {
    const R = window.__room;
    const T = window.__THREE;
    if (!R || !T) return { error: 'no probe' };
    const { camera, scene } = R;
    const nx = (px / 1600) * 2 - 1;
    const ny = -((py / 1000) * 2 - 1);
    const rc = new T.Raycaster();
    rc.setFromCamera(new T.Vector2(nx, ny), camera);
    const hits = rc.intersectObjects(scene.children, true)
      .filter(h => h.distance < 30)
      .slice(0, 3)
      .map(h => {
        const m = Array.isArray(h.object.material) ? h.object.material[0] : h.object.material;
        const p = h.object.getWorldPosition(new T.Vector3());
        // climb to named ancestor for context
        let anc = h.object;
        while (anc.parent && anc.parent.type !== 'Scene') anc = anc.parent;
        return {
          dist: +h.distance.toFixed(2),
          point: h.point.toArray().map(v => +v.toFixed(2)),
          objPos: p.toArray().map(v => +v.toFixed(2)),
          topAncestor: anc.type,
          matColor: m && m.color ? '#' + m.color.getHexString() : null,
          emissive: m && m.emissive ? '#' + m.emissive.getHexString() : null,
          emissiveI: m ? m.emissiveIntensity : null,
          map: !!(m && m.map),
        };
      });
    return { cam: camera.position.toArray().map(v => +v.toFixed(2)), hits };
  }, [px, py]);
  console.log(`=== ${name} @(${px},${py})`);
  console.log(JSON.stringify(result));
}
await browser.close();
