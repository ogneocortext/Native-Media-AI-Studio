// Maya inbox V2-V5 verification: toggle ON -> POST lines -> spoken + listed;
// ordering; played persistence across reload; toggle OFF/ON gating.
import { chromium } from 'playwright';

const API = 'http://127.0.0.1:8004/api/voice/pocket/inbox';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const OUT = 'tests/browser/out';

const post = (text) =>
  fetch(`${API}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  }).then((r) => r.json());
const pending = () =>
  fetch(`${API}/pending`).then((r) => r.json()).then((d) => d.entries);

const browser = await chromium.launch({
  headless: true,
  args: ['--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
page.on('pageerror', (e) => console.log('PAGEERROR:', String(e).slice(0, 200)));

const inboxListText = () =>
  page.evaluate(() => {
    const btn = [...document.querySelectorAll('button')].find((b) =>
      b.textContent.includes('Listen for Maya'),
    );
    const card = btn?.closest('.p-4') ?? document.body;
    return card.innerText;
  });

const waitForLines = async (n, timeoutMs = 40000) => {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const text = await inboxListText();
    const hits = (text.match(/Maya line/g) || []).length;
    if (hits >= n) return text;
    await sleep(500);
  }
  return inboxListText();
};

await page.goto('http://localhost:5173/voice-live', { waitUntil: 'networkidle' });
await page.waitForSelector('button:has-text("Listen for Maya")', { timeout: 20000 });
await sleep(1500); // let voice list load

// --- V2: toggle ON, post one line, it plays + appears ---
await page.click('button:has-text("Listen for Maya")');
await sleep(300);
const l1 = await post('Maya line one: the inbox is alive.');
console.log('POSTed line1 id=', l1.id);
let text = await waitForLines(1);
console.log('--- after line1 ---\n' + text.split('Listen for Maya')[1]?.slice(0, 400));
await page.screenshot({ path: `${OUT}/inbox-v2-line1.png` });
console.log('pending after line1:', JSON.stringify(await pending()));

// --- V3: two lines back to back play in posted order ---
const l2 = await post('Maya line two: ordering check alpha.');
const l3 = await post('Maya line three: ordering check beta.');
text = await waitForLines(3);
console.log('--- after lines 2+3 ---\n' + text.split('Listen for Maya')[1]?.slice(0, 600));
await page.screenshot({ path: `${OUT}/inbox-v3-ordered.png` });
console.log('pending after 3 lines:', JSON.stringify(await pending()));

// --- V4: reload -> played entries do not replay, list is session-only ---
await page.reload({ waitUntil: 'networkidle' });
await page.waitForSelector('button:has-text("Listen for Maya")', { timeout: 20000 });
await sleep(2500);
text = await inboxListText();
console.log('--- after reload (toggle OFF, list should be empty) ---\n' + text.split('Listen for Maya')[1]?.slice(0, 300));
await page.screenshot({ path: `${OUT}/inbox-v4-reload.png` });
console.log('pending after reload:', JSON.stringify(await pending()));

// --- V5: OFF -> post stays pending; ON -> it plays ---
await page.click('button:has-text("Listen for Maya")');
await sleep(300);
await page.click('button:has-text("Listen for Maya")'); // toggle OFF
await sleep(300);
const l4 = await post('Maya line four: posted while the toggle was off.');
console.log('POSTed line4 (toggle OFF) id=', l4.id);
await sleep(6000);
console.log('pending while OFF (should still contain line4):', JSON.stringify(await pending()));
await page.click('button:has-text("Listen for Maya")'); // toggle ON
text = await waitForLines(1, 40000);
console.log('--- after toggle back ON ---\n' + text.split('Listen for Maya')[1]?.slice(0, 400));
await page.screenshot({ path: `${OUT}/inbox-v5-toggle.png` });
console.log('pending finally:', JSON.stringify(await pending()));

await browser.close();
console.log('DONE');
