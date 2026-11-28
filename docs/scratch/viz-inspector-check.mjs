export default async function run(page, ui) {
  await page.waitForSelector(".viz-canvas-wrap", { timeout: 60000 })
  const btns = await page.locator("button").all()
  let clicked = null
  for (const b of btns) {
    const t = ((await b.getAttribute("title")) || "") + " " + ((await b.getAttribute("aria-label")) || "")
    if (/inspector/i.test(t)) {
      await b.click()
      clicked = t.trim()
      break
    }
  }
  await page.waitForTimeout(800)
  return {
    clicked,
    inspector: await page.locator(".viz-inspector").count(),
    tabs: await page.locator(".viz-inspector-tab").allTextContents(),
    panels: await page.locator(".viz-inspector-panel").count(),
    scenePanelKids: await page.locator(".viz-inspector-panel").first().locator("*").count(),
  }
}
