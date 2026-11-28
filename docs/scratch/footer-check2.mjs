import { chromium } from "playwright";
const browser = await chromium.launch({
  args: [
    "--use-gl=angle",
    "--enable-unsafe-swiftshader",
    "--enable-features=UnsafeSwiftshader",
    "--autoplay-policy=no-user-gesture-required",
  ],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
await page.route("**/__devtools/**", (route) => route.abort());
await page.goto("http://localhost:5173/", { waitUntil: "domcontentloaded", timeout: 30000 });
await page.waitForSelector("#root", { timeout: 15000 });
await page.waitForSelector("main.layout-main, main", { state: "visible", timeout: 15000 });
await page.evaluate(() => {
  const DEV_TAGS = ["devframes-dock-embedded", "vite-error-overlay", "react-refresh"];
  for (const tag of DEV_TAGS) document.querySelectorAll(tag).forEach((el) => el.remove());
});
const footer = page.locator("footer.layout-footer");
try {
  await footer.waitFor({ state: "visible", timeout: 10000 });
  console.log("VISIBLE");
} catch {
  console.log("NOT VISIBLE");
  const info = await page.evaluate(() => {
    const f = document.querySelector("footer.layout-footer");
    if (!f) return { found: false, html: document.body.innerHTML.slice(0, 500) };
    const r = f.getBoundingClientRect();
    return { found: true, rect: { w: r.width, h: r.height }, display: getComputedStyle(f).display, text: f.innerText, rootChildren: [...document.querySelector(".layout-root")?.children ?? []].map((c) => c.className || c.tagName) };
  });
  console.log(JSON.stringify(info, null, 2));
}
await browser.close();
