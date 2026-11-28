// Manual Pocket Speak regression: type text, click Speak, take must be
// recorded (take only records when PCM playback reaches onended).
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
await page.waitForSelector('button:has-text("Speak")', { timeout: 20000 });
await sleep(1500);
await page.fill('#voice-live-text', 'Manual pocket speak check.');
await page.click('button:has-text("Speak")');
// Wait for the take to be recorded (playback must reach onended first).
const start = Date.now();
let found = false;
while (Date.now() - start < 30000) {
  found = await page.evaluate(() => document.body.innerText.includes('Manual pocket speak check'));
  if (found) break;
  await sleep(500);
}
console.log('take recorded (PCM played to completion):', found);
const err = await page.evaluate(() => document.body.innerText.includes('Chunk'));
console.log('chunk error shown:', err);
await page.screenshot({ path: `${OUT}/inbox-fix-manual-speak.png` });
await browser.close();
console.log('DONE');
