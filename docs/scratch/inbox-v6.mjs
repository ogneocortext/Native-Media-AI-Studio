// V6: backend was restarted with a pending inbox line; page + toggle ON
// must still speak it (file-backed proof).
import { chromium } from 'playwright';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const OUT = 'tests/browser/out';

const browser = await chromium.launch({
  headless: true,
  args: ['--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
page.on('pageerror', (e) => console.log('PAGEERROR:', String(e).slice(0, 200)));

await page.goto('http://localhost:5173/voice-live', { waitUntil: 'networkidle' });
await page.waitForSelector('button:has-text("Listen for Maya")', { timeout: 20000 });
await sleep(1500);
await page.click('button:has-text("Listen for Maya")');

// wait for the line to be received+played (leaves pending)
const start = Date.now();
let pending = [];
while (Date.now() - start < 40000) {
  pending = await fetch('http://127.0.0.1:8004/api/voice/pocket/inbox/pending')
    .then((r) => r.json())
    .then((d) => d.entries);
  if (pending.length === 0) break;
  await sleep(1000);
}
console.log('pending after restart+toggleON:', JSON.stringify(pending));
await sleep(500);
const text = await page.evaluate(() => document.body.innerText);
console.log('line visible in list:', text.includes('file backed proof'));
await page.screenshot({ path: `${OUT}/inbox-v6-restart.png` });
await browser.close();
console.log('DONE');
