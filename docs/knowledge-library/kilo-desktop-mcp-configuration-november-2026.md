---
tags:
  - technical
  - platform-comfyui
aliases:
  - Kilo configuration
  - Kilo config
cssclasses:
  - technical-guide
date: 2026-11-30
type: synthesis
---

> [!info] Purpose
> Consolidated documentation for Kilo configuration: config paths, kilo.json fields, commands, agents, skills, permissions, MCPs, providers, TUI settings, plus Agent Manager worktree setup/run scripts, workflows, and state. Dated November 2026. This is the single reference for Kilo configuration so agents and users do not cycle through the same questions repeatedly.

---

# Kilo Configuration (kilo.jsonc)

## Config File Locations

Kilo reads JSONC config from two locations. Project config takes precedence over global config.

| Scope | Path | Format | Notes |
|-------|------|--------|-------|
| Global | `~/.config/kilo/kilo.jsonc` | JSONC | Applies to all projects. On Windows: `C:\Users\<username>\.config\kilo\kilo.jsonc` |
| Project | `kilo.jsonc` in project root, or `.kilo/kilo.jsonc` | JSONC | Takes precedence over global config. `.kilo/kilo.jsonc` for a cleaner setup |

If `kilo.json` or the legacy `opencode.json`, `opencode.jsonc`, or `config.json` files exist in the same locations, Kilo reads and deep-merges them as well. If multiple config files exist at the same location, Kilo reads and deep-merges them.

If multiple config files are available, choose the exact file from the picker. If the recommended file does not exist yet, Kilo creates it before opening it.

**Warning:** If you check config files into version control, make sure they do not contain API keys or other secrets (e.g., `provider.*.options.apiKey`). Use environment variables for credentials instead.

**Config files are plain-text and portable** — you can copy them between machines.

## MCP Clients: Which Config Holds the Servers

The bridges above are only reachable once a client is told about them. Verified by launching each server from the command exactly as written in each config and calling a tool — not by reading the config.

| client | config | note |
|--------|--------|------|
| OpenCode | `opencode.json` (repo root) | already had all servers |
| Kilo Code | `.kilo/kilo.jsonc` | gitignored; machine-specific paths |
| Cline | `~/.cline/mcp.json` | outside the repo, so not shared |
| Claude Code | `~/.claude.json` | none of these; only `pencil` |
| openclaw | `~/.openclaw/openclaw.json` | only an unrelated `space-analyzer` |

Two Windows details every config should keep:
- Resolve `node` to an **absolute** path (it is an fnm alias)
- Give **absolute** script paths (clients do not all honour `cwd`, and this repo's path contains spaces)

### MCP Servers: which config holds the servers

Bridges in `tools/mcp/` (stdio/REST). Tool counts as-of 2026-10-10 and go stale; authoritative list is each server's `tools/list` (or `server.registerTool`/`TOOL_DEFS` in source). `unity-mcp-bridge` ships disabled (needs Unity running). `context-store.mjs` is deliberately absent from every config: it exports four functions and has no transport, so it is a library rather than a server and could not be called by any client.

### MCP Servers: which config holds the servers

Bridges in `tools/mcp/` (stdio/REST). Tool counts as-of 2026-10-10 and go stale; authoritative list is each server's `tools/list` (or `server.registerTool`/`TOOL_DEFS` in source). `unity-mcp-bridge` ships disabled (needs Unity running). `context-store.mjs` is a library, not a server. See `docs/knowledge-library/` for full setup.

## MCP Clients: which config holds the servers

The bridges above are only reachable once a client is told about them. Verified 2026-10-02 by launching each server from the command exactly as written in each config and calling a tool - not by reading the config.

| client | config | note |
|--------|--------|------|
| OpenCode | `opencode.json` (repo root) | already had all servers |
| Kilo Code | `.kilo/kilo.jsonc` | gitignored; machine-specific paths |
| Cline | `~/.cline/mcp.json` | outside the repo, so not shared |
| Claude Code | `~/.claude.json` | none of these; only `pencil` |
| openclaw | `~/.openclaw/openclaw.json` | only an unrelated `space-analyzer` |

Two Windows details every config should keep:
- resolve `node` to an **absolute** path (it is an fnm alias)
- give **absolute** script paths (clients do not all honour `cwd`, and this repo's path contains spaces)

`unity-mcp-bridge` ships **disabled** in the Kilo and Cline configs. That is not because it is broken - it needs Unity Editor running, and the port file it reads outlives a crash. Start Unity with the project open, or `scripts\start-unity-headless.ps1`, and it becomes usable.

`context-store.mjs` is deliberately absent from every config: it exports four functions and has no transport, so it is a library rather than an MCP server and could not be called by any client.

## Does Kilo Need a Restart After Config Changes?

Changes to `kilo.jsonc` are read by Kilo Code on startup and when the settings UI is used to add/edit servers. If you edit the config file directly (outside the UI), restart Kilo Desktop to ensure the new config is picked up.

If you edit via the Settings UI (Settings → Agent Behaviour → MCP Servers), changes are written directly to the appropriate config file and take effect immediately — no restart required.

## Common Issues

| Problem | Likely Cause | Fix |
|---------|--------------|-----|
| MCP server doesn't appear in Kilo | Config under wrong key (`mcpServers` instead of `mcp`) | Use top-level `mcp` key, not `mcpServers` |
| MCP server doesn't start | Required program (e.g., `node`, `npx`) not installed | Install the dependency, or use a remote server instead |
| Remote MCP won't connect | Missing or incorrect auth headers | Check `headers` field for API keys/bearer tokens |
| Changes not reflected after editing config file | Kilo may need restart, or wrong config file path | Restart Kilo Desktop; verify you edited the correct `kilo.jsonc` (global vs project) |
| Local MCP server won't start | Required program (e.g., `node`) not on PATH | Install the runtime, or ensure it's on PATH |

### PowerShell Escaping

If you set environment variables via PowerShell profile, remember that PowerShell expandable strings (`"..."` or `@"..."@`) eat backtick escapes. File content goes through the write/edit tools, Python, or single-quoted here-strings (`@'...'@`) — never `"..."` or `@"..."@`.

### Node.js Version

If `node` resolves to an fnm alias (as it does on many workstations), an MCP server that spawns `node` may get a different Node version than expected. Use `fnm default <version>` to set the default, or specify the full path to the Node binary in the `command` array.

---

## Related

- Native Media AI Studio overview — see the repo README and AGENTS.md
- `autonomous-session` — Unattended-operation protocol + skill-chaining router — load for multi-step work
- `gates-commit-push` — Commit/push protocol with the Co-authored-by trailer
- `vision-page-analysis` — Capture a browser page screenshot and analyze it with the local Ollama vision model (gemma4-e2b) for UI/layout feedback
- [Kilo configuration settings](kilo.ai/docs/getting-started/settings) — Official Kilo config settings reference
- [Using MCP in Kilo Code](kilo.ai/docs/automate/mcp/using-in-kilo-code) — Official Kilo Code MCP documentation
- [Using MCP in the CLI](kilo.ai/docs/automate/mcp/using-in-cli) — Official Kilo CLI MCP documentation
