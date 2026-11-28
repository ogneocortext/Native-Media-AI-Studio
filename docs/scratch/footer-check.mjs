import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto("http://localhost:5173/", { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(3000);
const info = await page.evaluate(() => {
  const f = document.querySelector("footer.layout-footer");
  if (!f) return { found: false };
  const r = f.getBoundingClientRect();
  const cs = getComputedStyle(f);
  return {
    found: true,
    rect: { x: r.x, y: r.y, w: r.width, h: r.height },
    display: cs.display,
    visibility: cs.visibility,
    text: f.innerText,
    content: f.parentElement?.className,
    root: document.querySelector(".layout-root")?.className,
  };
});
console.log(JSON.stringify(info, null, 2));
await page.screenshot({ path: "docs/scratch/footer-check.png" });
await browser.close();
