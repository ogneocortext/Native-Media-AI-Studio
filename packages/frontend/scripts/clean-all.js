import fs from "node:fs";
const dirs = ["dist", "node_modules/.vite", ".turbo", "playwright-report", "test-results"];
for (const d of dirs) {
  try {
    fs.rmSync(d, { recursive: true, force: true });
  } catch {
    /* directory already absent */
  }
}
