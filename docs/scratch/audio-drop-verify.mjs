// Audio-drop verification: POSTed wav should auto-play via decodeAudioData
// when Listen for Maya is ON, then leave pending and appear in the list.
import { chromium } from 'playwright';

const API = 'http://127.0.0.1:8004/api/voice/pocket/inbox/audio';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const OUT = 'tests/browser/out';

const pending = () => fetch(`${API}/pending`).then((r) => r.json()).then((d) => d.entries);

const browser = await chromium.launch({
  headless: true,
  args: ['--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
page.on('pageerror', (e) => console.log('PAGEERROR:', String(e).slice(0, 200)));
page.on('console', (m) => {
  if (m.type() === 'error' && !m.text().includes('suspended by an uncached')) {
    console.log('CONSOLE:', m.text().slice(0, 200));
  }
});

await page.goto('http://localhost:5173/voice-live', { waitUntil: 'networkidle' });
await page.waitForSelector('button:has-text("Listen for Maya")', { timeout: 20000 });
await sleep(1500);
await page.click('button:has-text("Listen for Maya")');

// Wait for the wav to play (onended -> markInboxAudioPlayed -> pending empty)
const start = Date.now();
let p = await pending();
while (Date.now() - start < 30000 && p.length > 0) {
  await sleep(1000);
  p = await pending();
}
console.log('pending after toggle ON (should be empty):', JSON.stringify(p));
await sleep(500);
const text = await page.evaluate(() => document.body.innerText);
console.log('audio line listed:', text.includes('maya-test.wav'));
await page.screenshot({ path: `${OUT}/audio-drop-played.png` });

// Replay check: click the replay button on the audio row
const replayBtn = page.locator('button[title="Speak this line again"]').first();
if (await replayBtn.count()) {
  await replayBtn.click();
  await sleep(1500);
  console.log('replay clicked ok');
}
await page.screenshot({ path: `${OUT}/audio-drop-replay.png` });
await browser.close();
console.log('DONE');
