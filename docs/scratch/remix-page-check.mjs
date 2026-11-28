// Verify /create/remix renders the panel and timeline end-to-end.
import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1475, height: 852 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 200)); });

// Seed handoffs like a user arriving from the Visualizer/Library
await page.goto("http://localhost:5173/", { waitUntil: "domcontentloaded" });
await page.evaluate(async () => {
  const res = await fetch("/api/audio/remix/sources");
  const body = await res.json();
  const src = body.sources?.[0];
  if (src) {
    sessionStorage.setItem("__pendingTrackFilename", src.library_file || src.track);
    sessionStorage.setItem("__pendingRemixOpen", "1");
    window.__seededTrack = src.library_file || src.track;
  }
});
const seeded = await page.evaluate(() => window.__seededTrack);
console.log("seeded track:", seeded);

await page.goto("http://localhost:5173/create/remix", { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(4000);

const timeline = page.locator('[data-testid="remix-timeline"]');
const panelOpen = await page.locator("text=/stems ready|Remix|Mashup/").count();
console.log("timeline count:", await timeline.count());
console.log("panel-ish elements:", panelOpen);
const bodyText = (await page.locator("body").innerText()).slice(0, 1500);
console.log("---BODY---\n" + bodyText);
await page.screenshot({ path: "docs/scratch/remix-page.png", fullPage: true });
console.log("errors:", errors.slice(0, 5));
await browser.close();
