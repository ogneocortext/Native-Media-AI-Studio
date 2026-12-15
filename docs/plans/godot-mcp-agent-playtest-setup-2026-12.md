# Godot + agent playtest: the setup, checked 2026-12-15

**Short version:** the loop you described is real today. My pick for your rig is **Godot Editor MCP** (hybridindie/godot-mcp), stable `2026.12.11`, validated on **Godot 4.8**, MIT, no telemetry, no cloud, no account. It drives the live editor, so you watch nodes land in the scene tree as the agent builds, every edit is on your Ctrl+Z stack, deletes need a confirm, and it can run the game, simulate input, record/replay it, and screenshot the result. That is the design-a-level-then-watch-it-play loop, in one free server.

## Why this one, against your lines

- **4.8 validated, not just "4.x".** Stable `2026.12.11` covers Godot 4.4–4.8 and is validated on 4.8, the build you just picked. Most rivals still say 4.x and hope.
- **Tool count without the bloat.** 208 tools across 29 toolsets, but only core + inspection are exposed by default. The agent enables a toolset when a task needs it, so a free Kilo model's context is not buried under 208 schemas. (The biggest rival advertises 387 tools; that is a context tax on every turn.)
- **Safety rails in the server.** Dry-run previews, confirm gates on destructive calls, undo checkpoints, and a change receipt on every edit saying what changed and how to reverse it.
- **Local only.** The addon dials `ws://127.0.0.1:9080` on your own machine. Nothing leaves the house.
- **Skills ship with it.** Three installable skills, including `godot-playtest-and-debug` and `godot-expert`, so the agent learns the surface instead of guessing at it.

## Setup, in order

1. **Godot 4.8 standard build** (the one from the download page, not .NET). Extract and run, no installer.
2. **Create a throwaway project first.** First contact on a scratch project, not anything you care about.
3. **Install the server** (Python 3.11+; uv recommended):
   ```
   pip install godot-editor-mcp
   ```
   Or skip the install and let Kilo launch it with `uvx godot-editor-mcp`, which resolves the same stable release.
4. **Install the addon** into the project, then enable it under Project → Project Settings → Plugins → Godot Editor MCP - Addon. That one click is the only manual step:
   https://github.com/hybridindie/godot-mcp/releases/latest/download/godot_mcp_addon.zip
   Unzip it into the project folder so `addons/godot_mcp/` lands inside.
5. **Point Kilo at it.** Project-level config, `.kilo/kilo.jsonc` in the project root, so the server only exists for this project:
   ```json
   {
     "mcp": {
       "godot": {
         "type": "local",
         "command": ["uvx", "godot-editor-mcp"]
       }
     }
   }
   ```
   That shape is Kilo's current format (top-level `mcp` key, local type, command array). If you pip-installed instead, the command is just `["godot-editor-mcp"]`.
6. **Check the wiring before the first session:**
   ```
   godot-editor-mcp doctor --project /path/to/your/project
   ```
   It prints a checklist with a fix for every failure.
7. **Install the three skills** from the repo's `skills/` folder (godot-getting-started, godot-playtest-and-debug, godot-expert) into Kilo's skills directory. The README is blunt that skipping this earns "unknown tool" errors and stale-save mistakes.
8. **For live playtesting, add the runtime probe.** Input simulation and live inspection of the running game need `mcp_runtime_probe.gd` added as an autoload in the project. Without it those calls fail with a clear precondition message instead of silently doing nothing. It no-ops outside a debug session.

## First test, paste-ready for Kilo

Small scope, concrete checks, your direction on the outside:

> Build a single 2D platformer room in this project: a floor, three platforms at rising heights, a player character that moves left/right and jumps with the arrow keys and space, and a goal marker on the highest platform. Build it as real nodes in the editor so I can see and edit the scene, not constructed in code at runtime. Then playtest it yourself: run the scene, simulate the inputs to reach the goal, screenshot at each platform, and report exactly where the character got stuck, fell, or could not make a jump, with the numbers. Do not fix the level after the playtest. I want the failure report first.

That last line is the point of your idea: the agent's failures are your design notes, and you decide what changes.

## The alternative, and the ones I ruled out

- **Godot MCP Runtime** (Erodenn, MIT, free) is the zero-footprint option: no addon in the project at all, `npx -y godot-mcp-runtime`, 43 tools, input simulation and screenshots in the running game. Trade: it edits headless, so you do not watch the level being built in the editor, and its last release was 2026-11-13 with no 4.8 validation stated. Good second server; weaker first experience for what you want to watch.
- **Ziva** does the full loop but needs a signed-in dock, even on the free plan. Account in the loop, ruled out on your lines.
- **Beckett Full and Godot MCP Pro** gate the playtest half behind a $15 one-time purchase. The free halves stop exactly where your idea starts.
- **The C# addon servers** need the .NET build of Godot. You just chose the standard build on purpose; no reason to reverse that for a plugin.

## Honest limits

- An agent playtester proves reachability and catches stuck points. It does not feel jump timing or tell you if the level is fun. That part stays yours, which is the part you wanted anyway.
- This is checked against the repos and docs as of 2026-12-15, not run on your rig. The scratch-project first run is the real test, and the doctor command exists to make failures legible.

Sources: https://github.com/hybridindie/godot-mcp · https://kilo.ai/docs/automate/mcp/using-in-kilo-code · https://store.godotengine.org/asset/john-d-studios/godot-editor-mcp-addon/
