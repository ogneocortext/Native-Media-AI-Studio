export default async function run(page, ui) {
  await page.setViewportSize({ width: 1600, height: 950 });
  const errors = [];
  const badResponses = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 200)); });
  page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
  page.on("response", (r) => {
    if (r.url().includes("/api/data/preferences") && r.request().method() !== "GET") {
      badResponses.push(`${r.request().method()} ${r.url()} -> ${r.status()}`);
    }
  });

  const out = {};
  const step = async (name, fn) => { try { out[name] = await fn(); } catch (e) { out[name] = "ERR: " + String(e).slice(0, 200); } };

  // 1) Pick a track so last-track restore has something to restore.
  await step("pickTrack", async () => {
    const sel = page.locator("#viz-track-select");
    await sel.waitFor({ timeout: 15000 });
    const opt = sel.locator("option").nth(1);
    const val = await opt.getAttribute("value");
    await sel.selectOption(val);
    await page.waitForTimeout(2500);
    const stored = await page.evaluate(() => localStorage.getItem("viz:lastTrack"));
    return { selected: val, stored };
  });

  // 2) Reload — the last-track restore should re-select automatically.
  await step("restoreAfterReload", async () => {
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForTimeout(6000);
    return await page.evaluate(() => ({
      selectValue: document.querySelector("#viz-track-select")?.value ?? null,
      stored: localStorage.getItem("viz:lastTrack"),
      emptyState: !!document.querySelector(".viz-empty-state, [class*=empty]"),
    }));
  });

  // 3) Topbar "?" button must open AND close the shortcuts overlay.
  await step("topbarShortcutsToggle", async () => {
    const btn = page.locator(".viz-topbar-row button[aria-label='Keyboard shortcuts']").first();
    const overlayVisible = () => page.locator(".viz-shortcuts-menu").isVisible().catch(() => false);
    await btn.click();
    await page.waitForTimeout(500);
    const open1 = await overlayVisible();
    await btn.click();
    await page.waitForTimeout(500);
    const open2 = await overlayVisible();
    // leave it closed; reopen via keyboard for sanity
    await page.keyboard.press("?");
    await page.waitForTimeout(400);
    const open3 = await overlayVisible();
    await page.keyboard.press("Escape");
    return { openAfterFirstClick: open1, openAfterSecondClick: open2, openAfterKeyboard: open3 };
  });

  // 4) Preference write path: confirm backend accepts PUT (frontend now sends PUT).
  await step("prefPutProbe", async () => {
    return await page.evaluate(async () => {
      const r = await fetch("/api/data/preferences/_viz_probe", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ value: 1, category: "visualizer" }),
      });
      return r.status;
    });
  });

  return { out, prefWrites: badResponses, errors: errors.slice(0, 15) };
}
