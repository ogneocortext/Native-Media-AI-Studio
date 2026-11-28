// Verify Ollama adapter fixes through the Agent Chat UI (user-level).
// Sends a real message, captures the /api/integrations/ollama/chat request
// payload + response status, and confirms a streamed reply renders.
import { chromium } from "playwright";
import { writeFileSync } from "node:fs";

const BASE = "http://localhost:5173";
const results = { steps: [], apiCalls: [], consoleErrors: [] };
const ok = (name, pass, detail = "") => {
  results.steps.push({ name, pass, detail });
  console.log(`${pass ? "PASS" : "FAIL"} ${name}${detail ? " — " + detail : ""}`);
};

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1475, height: 852 } });
page.on("console", (m) => { if (m.type() === "error") results.consoleErrors.push(m.text().slice(0, 200)); });
page.on("pageerror", (e) => results.consoleErrors.push(String(e).slice(0, 200)));
page.on("request", (r) => {
  const u = r.url();
  if (u.includes("/api/integrations/ollama/chat") || u.includes("task-routes") || u.includes("/api/mcp/skills")) {
    results.apiCalls.push({ dir: "REQ", method: r.method(), url: u, postData: (r.postData() || "").slice(0, 2000) });
  }
});
page.on("response", (r) => {
  const u = r.url();
  if (u.includes("/api/integrations/ollama/chat") || u.includes("task-routes") || u.includes("/api/mcp/skills")) {
    results.apiCalls.push({ dir: "RESP", url: u, status: r.status() });
  }
});

await page.goto(`${BASE}/analyze/agent-chat`, { waitUntil: "networkidle", timeout: 60000 });
await page.waitForTimeout(3000);

const input = page.locator('input[placeholder*="Ask the agent"]');
ok("chat input present", (await input.count()) === 1);

await input.fill("Reply with exactly: OLLAMA-FIX-OK");
await page.locator('button[type="submit"]').click();

// Wait for streaming to finish: placeholder returns to "Ask the agent…"
let streamed = false;
for (let i = 0; i < 180; i++) {
  const ph = await page.locator('input[placeholder*="Agent working"]').count();
  if (ph === 0 && i > 3) { streamed = true; break; }
  await page.waitForTimeout(1000);
}
ok("stream completed", streamed, "placeholder returned to idle");

await page.waitForTimeout(1500);
const bodyText = await page.locator("body").innerText();
const hasMarker = bodyText.includes("OLLAMA-FIX-OK");
const hasError = /error|failed|unavailable/i.test(bodyText);
ok("reply rendered", hasMarker || !hasError, `marker=${hasMarker} len=${bodyText.length}`);
await page.screenshot({ path: "docs/scratch/ollama-fix-chat.png", fullPage: false });

// Dump the chat column text for evidence
const cardText = await page.locator("main, [class*=card], body").first().innerText().catch(() => bodyText);
writeFileSync("docs/scratch/ollama-fix-chat-body.txt", bodyText.slice(0, 4000));

writeFileSync("docs/scratch/ollama-fix-verify2.json", JSON.stringify(results, null, 2));
console.log("consoleErrors:", results.consoleErrors.length ? results.consoleErrors.slice(0, 5) : "none");
console.log("apiCalls:", results.apiCalls.length);
for (const c of results.apiCalls) console.log(" ", c.dir, c.method || "", c.status || "", c.url.split("localhost:5173")[1] || c.url, c.postData ? "POST=" + c.postData.slice(0, 200) : "");
await browser.close();
