import { chromium } from 'playwright';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const API = 'http://127.0.0.1:8004/api/voice/pocket/inbox';
const OUT = 'tests/browser/out';
const pendingAudio = () => fetch(`${API}/audio/pending`).then(r=>r.json()).then(d=>d.entries);
const pendingText = () => fetch(`${API}/pending`).then(r=>r.json()).then(d=>d.entries);

const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1475, height: 852 } });
p.on('pageerror', e => console.log('PAGEERROR', String(e).slice(0,150)));
await p.goto('http://127.0.0.1:5173/voice-live', { waitUntil: 'networkidle', timeout: 60000 });
await p.waitForTimeout(4000);
await p.click('button:has-text("Listen for Maya")');
console.log('toggle ON clicked');

// wait for audio row "Keep talking" to appear and pending to drain
let found = false;
for (let i = 0; i < 30; i++) {
  await sleep(1000);
  const txt = await p.evaluate(() => document.body.innerText);
  const pa = await pendingAudio();
  if (txt.includes('Keep talking') && pa.length === 0) { found = true; break; }
}
console.log('audio row found + pending empty:', found);
const rowInfo = await p.evaluate(() => {
  const li = [...document.querySelectorAll('aside li')].find((el) => el.textContent.includes('Keep talking'));
  return li ? { text: li.textContent.replace(/\s+/g,' ').trim().slice(0,120), title: li.getAttribute('title') } : null;
});
console.log('row:', JSON.stringify(rowInfo));
await p.screenshot({ path: `${OUT}/vl-item3-v4-rail.png` });

// V5: post a text line, confirm it speaks and leaves pending
const post = await fetch(`${API}`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ text: 'Rail check — this line should speak and clear.' })});
console.log('text POST', post.status);
let spoke = false;
for (let i = 0; i < 30; i++) {
  await sleep(1000);
  const pt = await pendingText();
  const txt = await p.evaluate(() => document.body.innerText);
  if (pt.length === 0 && txt.includes('Rail check')) { spoke = true; break; }
}
console.log('text line played + left pending:', spoke);
await p.screenshot({ path: `${OUT}/vl-item3-v5.png` });
await b.close();
console.log('DONE');
