// Verify /create/music renders with new ACE-Step wiring: status (loaded/model),
// instrumental toggle, advanced params, progress bar element, console errors.
import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1475, height: 852 } });
const errors = [];
const apiCalls = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
page.on("response", (r) => {
  if (r.url().includes("/api/music-gen")) apiCalls.push({ url: r.url().replace("http://localhost:5173", ""), status: r.status() });
});
await page.goto("http://localhost:5173/create/music", { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(5000);

const bodyText = await page.locator("body").innerText();
const checks = {
  hasTitle: /music/i.test(bodyText),
  mentionsLoaded: /loaded|acestep/i.test(bodyText),
  instrumentalToggle: await page.getByText(/instrumental/i).count(),
  advancedParams: await page.getByText(/bpm|key|time sig/i).count(),
  progressBar: await page.locator('[role="progressbar"], progress, .progress').count(),
  generateBtn: await page.getByRole("button", { name: /generate|create/i }).count(),
};
console.log("CHECKS:", JSON.stringify(checks, null, 2));
console.log("API CALLS:", JSON.stringify(apiCalls.slice(0, 20)));
console.log("CONSOLE ERRORS:", JSON.stringify(errors.slice(0, 10)));
// dump status-ish lines
const lines = bodyText.split("\n").filter((l) => /ace|model|vram|loaded|status|port/i.test(l)).slice(0, 20);
console.log("STATUS LINES:", JSON.stringify(lines, null, 2));
await page.screenshot({ path: "docs/scratch/music-gen-page.png", fullPage: false });
await browser.close();
