const fs = require("fs");
const dirs = ["dist", "node_modules/.vite", ".turbo", "playwright-report", "test-results"];
for (const d of dirs) {
  try {
    fs.rmSync(d, { recursive: true, force: true });
  } catch (e) {
    /* directory already absent */
  }
}
