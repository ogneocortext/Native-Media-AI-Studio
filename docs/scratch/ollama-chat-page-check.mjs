// Verify /analyze/chat model dropdown populates (getUnifiedModels fix).
import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1475, height: 852 } });
const apiCalls = [];
page.on("response", (r) => {
  if (r.url().includes("/api/integrations/models")) apiCalls.push({ url: r.url(), status: r.status() });
});
await page.goto("http://localhost:5173/analyze/chat", { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(4000);
const select = page.locator("select").first();
const count = await select.count();
let options = [];
if (count) options = await select.locator("option").allInnerTexts();
console.log("select count:", count);
console.log("options:", options.slice(0, 15));
console.log("apiCalls:", JSON.stringify(apiCalls));
await page.screenshot({ path: "docs/scratch/ollama-chat-page.png" });
await browser.close();
