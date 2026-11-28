// Smoke test for .kilo/plugin/exec-command-guard.ts — invokes the
// tool.execute.before hook directly with block and allow payloads.
const m = await import("../../.kilo/plugin/exec-command-guard.ts")
const plugin = m.default
if (typeof plugin.server !== "function") throw new Error("no server fn")

const logged: unknown[] = []
const hooks = await plugin.server({
  client: { app: { log: async (e: unknown) => { logged.push(e) } } },
  project: {}, directory: process.cwd(), worktree: process.cwd(),
} as never)

const before = hooks["tool.execute.before"] as (i: unknown, o: unknown) => Promise<void>

async function run(tool: string, command: string) {
  try {
    await before({ tool }, { args: { command } })
    return "ALLOW"
  } catch (e) {
    return `BLOCK: ${(e as Error).message.slice(0, 80)}`
  }
}

console.log("destructive :", await run("bash", "git push --force origin main"))
console.log("heredoc     :", await run("bash", "cat <<EOF\nhi\nEOF"))
console.log("clean       :", await run("bash", "git status --short"))
console.log("non-shell   :", await run("read", "anything"))
console.log("warnings    :", logged.length)
