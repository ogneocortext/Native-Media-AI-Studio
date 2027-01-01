// blender-vision-filter-mcp.mjs — stdio proxy that wraps the upstream
// mcp-for-blender server and enforces the repo's no-inline-images rule.
//
// Why this exists: VL agents on the Kilo route (Nemotron 3.5 Super VL)
// call image-returning tools (look / get_viewport_screenshot) or attach
// frame files, and the host's content-safety screening rejects the inline
// image payload — the session stalls. Skills tell agents not to, but the
// tool stays reachable; this proxy makes it unreachable instead.
//
// What it does:
//   - passes every client->server message through untouched
//   - strips known image tools from tools/list results
//   - scrubs ANY response content item of type "image"/"image_url" and
//     replaces it with a text pointer to tools/vision/analyze.mjs, so a
//     future or renamed image tool still cannot leak pixels upstream
//
// Upstream is `uvx mcp-for-blender@2.7.1` by default; override with
// BLENDER_MCP_UPSTREAM (full command line, split on whitespace) if the
// pinned version changes. All other env (BLENDER_EXECUTABLE,
// DISABLE_TELEMETRY, ...) passes through to the child unchanged.

import { spawn } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import readline from "node:readline";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");

// Tool names known to return inline image data. The result scrub below is
// the real enforcement; this list only saves the agent a wasted call.
const DENIED_TOOLS = new Set([
  "look",
  "get_viewport_screenshot",
  "viewport_screenshot",
  "screenshot",
  "get_screenshot",
  "capture_screenshot",
  "take_screenshot",
]);

const SUPPRESSED_TEXT =
  "Image output suppressed by repo policy (tools/mcp/blender-vision-filter-mcp.mjs). " +
  "Inline images trip the host's content-safety screening for VL models. " +
  "Render or capture to a file under output/qa/ (or packages/frontend/tests/browser/out/) " +
  "and analyze with `node tools/vision/analyze.mjs <file> --mode music-video`.";

function upstreamArgv() {
  const custom = process.env.BLENDER_MCP_UPSTREAM;
  if (custom && custom.trim()) return custom.trim().split(/\s+/);
  return ["uvx", "mcp-for-blender@2.7.1"];
}

function isImageContent(item) {
  return (
    item &&
    typeof item === "object" &&
    (item.type === "image" || item.type === "image_url")
  );
}

// Returns true when the message was modified.
function scrubMessage(msg) {
  if (!msg || typeof msg !== "object") return false;
  const messages = Array.isArray(msg) ? msg : [msg];
  let changed = false;

  for (const m of messages) {
    if (!m || typeof m !== "object") continue;

    // tools/list: drop denied tool entries so the model never sees them.
    if (m.result && Array.isArray(m.result.tools)) {
      const kept = m.result.tools.filter(
        (t) => !(t && typeof t.name === "string" && DENIED_TOOLS.has(t.name)),
      );
      if (kept.length !== m.result.tools.length) {
        m.result.tools = kept;
        changed = true;
      }
    }

    // Any tool result carrying image content -> replace with text notice.
    const content = m.result && m.result.content;
    if (Array.isArray(content) && content.some(isImageContent)) {
      m.result.content = [{ type: "text", text: SUPPRESSED_TEXT }];
      delete m.result.structuredContent;
      changed = true;
    }
  }
  return changed;
}

const child = spawn(upstreamArgv()[0], upstreamArgv().slice(1), {
  cwd: ROOT,
  env: process.env,
  stdio: ["pipe", "pipe", "pipe"],
});

child.stderr.pipe(process.stderr);

// Client -> server: pass bytes through untouched (requests may legally
// contain images the client chooses to send; we only police server->client).
process.stdin.pipe(child.stdin);

// Server -> client: parse each JSON-RPC line, scrub, re-emit.
const rl = readline.createInterface({ input: child.stdout });
rl.on("line", (line) => {
  let out = line;
  try {
    const parsed = JSON.parse(line);
    if (scrubMessage(parsed)) out = JSON.stringify(parsed);
  } catch {
    // Non-JSON line: forward as-is rather than breaking the stream.
  }
  process.stdout.write(out + "\n");
});

child.on("close", (code) => process.exit(code ?? 0));
child.on("error", (err) => {
  process.stderr.write(`blender-vision-filter: upstream spawn failed: ${err}\n`);
  process.exit(1);
});
