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

## First run of the scratch project (2026-12-15, graded and rewritten by Maya)

- Kilo's first script (commit 6e358a3d) never ran. It was written in Godot 3 dialect with Python idioms inside a Godot 4.8 project: f-strings, `enumerate()`, `globals()`, a `move_and_slide()` return value assigned to a shadowed local `velocity`, no gravity anywhere, a player script built as a string that was never reloaded, and a floor collision shape offset twice so the floor sat at y=820 instead of 400. The jump constant (-350) also could not clear the 100 px platform rises under 980 gravity even if the code had run.
- The project files carried the same dialect: `project.godot` had keys with no `[application]` section header, the Godot 3 editor-plugin format instead of `enabled=PackedStringArray(...plugin.cfg)`, and an autoload entry missing the `*` enabled marker. `PlaytestMain.tscn` had an `ext_resource` with no `id`, which Godot 4.8 refuses to load. `PlatformerPlaytest.tscn` had three generations of duplicate nodes baked into it by the script's `@tool` flag rebuilding the room inside the editor.
- Rewritten the same day: `PlatformerPlaytest.gd` (runner: builds the room, hands the player one waypoint at a time, reports landings, stuck points, and the verdict, then quits) plus `AutoPlayer.gd` (a real script file using the Godot 4 CharacterBody2D property model and `get_gravity()`), `project.godot` in Godot 4.8 format, the main scene's `ext_resource` fixed, and the polluted scene emptied back to its root node.
- Verified with the official Godot 4.8 Linux binary (4.8.stable.official), headless, in a copy with the MCP addon references stripped (the addon is gitignored and exists only on the rig): landings on all three platforms at 1.1s / 2.1s / 3.2s, goal reached standing on the top platform, "None. The room is beatable.", zero script errors.
- One divergence kept on purpose: the room is still built in code at runtime, as in Kilo's draft. The editor-nodes version with keyboard control and MCP input simulation from the first-test brief above remains the live test to run on the rig.
