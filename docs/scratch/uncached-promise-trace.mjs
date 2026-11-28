// Capture the full "uncached promise" console warning with args/stack.
import { chromium } from "playwright";
const browser = await chromium.launch();
const page = await browser.newPage();
page.on("console", async (m) => {
  if (m.type() === "error" || m.type() === "warning") {
    const args = await Promise.all(m.args().map((a) => a.jsonValue().catch(() => String(a))));
    console.log("TYPE:", m.type(), "| TEXT:", m.text().slice(0, 300));
    for (const a of args) console.log("  ARG:", JSON.stringify(a)?.slice(0, 500));
    console.log("  LOC:", JSON.stringify(m.location()));
  }
});
await page.goto("http://localhost:5173/analyze/agent-chat", { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(4000);
await browser.close();
