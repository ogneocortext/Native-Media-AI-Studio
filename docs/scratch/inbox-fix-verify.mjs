// Played-marking fix verification:
//  V1: /speak fails -> line stays pending (played:false), still listed w/ replay
//  V2: failure clears -> SAME line retries, plays, leaves pending
//  V3: received list shows the failed line with a replay button
import { chromium } from 'playwright';

const API = 'http://127.0.0.1:8004/api/voice/pocket/inbox';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const OUT = 'tests/browser/out';

const post = (text, voice) =>
  fetch(`${API}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(voice ? { text, voice } : { text }),
  }).then((r) => r.json());
const pending = () =>
  fetch(`${API}/pending`).then((r) => r.json()).then((d) => d.entries);

const browser = await chromium.launch({
  headless: true,
  args: ['--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
page.on('pageerror', (e) => console.log('PAGEERROR:', String(e).slice(0, 200)));
page.on('console', (m) => {
  if (m.type() === 'error') console.log('CONSOLE:', m.text().slice(0, 200));
});

// Fail every Pocket speak request (simulates engine refusal).
await page.route('**/api/voice/pocket/speak', (route) =>
  route.fulfill({ status: 502, contentType: 'application/json', body: '{"detail":"Pocket TTS speak failed (upstream 429)"}' }),
);

await page.goto('http://localhost:5173/voice-live', { waitUntil: 'networkidle' });
await page.waitForSelector('button:has-text("Listen for Maya")', { timeout: 20000 });
await sleep(1500);
await page.click('button:has-text("Listen for Maya")');
await sleep(300);

const line = await post('Maya line six: failure should keep me pending.');
console.log('POSTed id=', line.id);

// Let ~2 poll ticks fail (each attempt hits the intercepted 502).
await sleep(5500);
let p = await pending();
console.log('pending while failing (V1, should contain line):', JSON.stringify(p));
const bodyText = await page.evaluate(() => document.body.innerText);
console.log('line listed while failing (V3):', bodyText.includes('failure should keep me pending'));
const replayBtns = await page.locator('button[title="Speak this line again"]').count();
console.log('replay buttons present:', replayBtns);
await page.screenshot({ path: `${OUT}/inbox-fix-v1-failed.png` });

// Heal the engine -- the SAME pending line should retry and play.
await page.unroute('**/api/voice/pocket/speak');
const start = Date.now();
while (Date.now() - start < 45000) {
  p = await pending();
  if (p.length === 0) break;
  await sleep(1000);
}
console.log('pending after heal (V2, should be empty):', JSON.stringify(p));
await sleep(500);
await page.screenshot({ path: `${OUT}/inbox-fix-v2-played.png` });
await browser.close();
console.log('DONE');
