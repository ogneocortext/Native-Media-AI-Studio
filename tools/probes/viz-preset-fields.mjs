export default async function run(page, ui) {
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text().slice(0, 300));
  });
  page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
  page.on("response", (r) => {
    if (r.url().includes("visualization-presets"))
      console.log("preset-fetch", r.status());
  });

  await page.setViewportSize({ width: 1600, height: 950 });
  await page
    .waitForFunction(() => document.body.innerText.length > 3000, null, {
      timeout: 30000,
    })
    .catch(() => {});
  await page.waitForTimeout(2000);

  const clickBtn = async (name) => {
    const loc = page.getByRole("button", { name, exact: true }).first();
    if (await loc.count()) {
      await loc.click().catch(() => {});
      await page.waitForTimeout(800);
      return true;
    }
    return false;
  };

  await clickBtn("Pro");
  await clickBtn("Toggle inspector panel");
  await page.waitForTimeout(800);

  const aiTab = page.getByRole("tab", { name: "AI" }).first();
  let aiTabClicked = false;
  if (await aiTab.count()) {
    await aiTab.click().catch(() => {});
    aiTabClicked = true;
  }
  // wait for gallery cards (or empty state)
  await page
    .waitForSelector(".viz-gallery-card, .viz-gallery-empty, .viz-gallery-loading", {
      timeout: 20000,
    })
    .catch(() => {});
  await page.waitForTimeout(1500);

  const galleryInfo = await page.evaluate(() => {
    const cards = document.querySelectorAll(".viz-gallery-card");
    const empty = document.querySelector(".viz-gallery-empty");
    const loading = document.querySelector(".viz-gallery-loading");
    const panel = document.querySelector(".viz-inspector-panel:not([hidden])");
    return {
      cards: cards.length,
      empty: empty ? empty.textContent?.slice(0, 120) : null,
      loading: !!loading,
      panelText: panel ? panel.innerText.slice(0, 400) : null,
    };
  });

  const applyBtn = page.locator(".viz-gallery-apply").first();
  const hasApply = (await applyBtn.count()) > 0;
  let appliedName = null;
  if (hasApply) {
    appliedName = await applyBtn
      .locator("xpath=ancestor::div[contains(@class,'viz-gallery-card')]")
      .locator(".viz-gallery-card-name")
      .innerText()
      .catch(() => null);
    await applyBtn.click();
    await page.waitForTimeout(2500);
  }

  const postfx = await page.evaluate(() => {
    const fx = window.__postfx;
    if (!fx) return { present: false };
    return {
      present: true,
      bloomStrength: fx.bloom?.strength,
      bloomRadius: fx.bloom?.radius,
      bloomThreshold: fx.bloom?.threshold,
      grade: {
        vignette: fx.grade?.uniforms?.uVignette?.value,
        vignetteInner: fx.grade?.uniforms?.uVignetteInner?.value,
        grain: fx.grade?.uniforms?.uGrain?.value,
        aberration: fx.grade?.uniforms?.uAberration?.value,
        sharpen: fx.grade?.uniforms?.uSharpen?.value,
      },
    };
  });

  const chip = await page.evaluate(() => {
    const el = document.querySelector(".viz-style-name");
    return el ? el.textContent : null;
  });

  const env = await page.evaluate(() => ({
    backend: document.querySelector(".viz-backend-badge")?.textContent ?? null,
    mode: document.querySelector(".viz-mode-btn.active")?.textContent ?? null,
    hasCanvas: !!document.querySelector("canvas"),
  }));

  await page.screenshot({
    path: "packages/frontend/tests/browser/out/viz-preset-fields.png",
  });
  return {
    aiTabClicked,
    galleryInfo,
    hasApply,
    appliedName,
    chip,
    env,
    postfx,
    errors: errors.slice(0, 20),
  };
}
