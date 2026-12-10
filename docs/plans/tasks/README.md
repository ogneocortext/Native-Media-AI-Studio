# Task Files — How Work Survives the Session

**Status:** Active 2026-10-25 (owner-approved; system by Orion)
**Map:** `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` — the
nine focus areas, their behavior ledgers, and the standing rules this
system operates under.

## Why this exists

Chat interfaces are not storage. Provider sessions end without warning
(free tiers kick at ~30–60 minutes of continuous work), models rotate,
and a todo list trapped in one tool's chat dies with it. Task state
therefore lives **here, in git** — one file per focus area — where any
agent in any tool can pick it up.

## Layout

One file per focus area, named for the area:

`library-and-organization.md` · `music-generation.md` ·
`audio-analysis-and-remix.md` · `visualizer.md` ·
`video-pipeline-and-storyboard.md` · `local-models-and-vision-loop.md` ·
`agent-and-automation.md` · `integrations.md` · `platform-and-workflow.md`

## Task format

Copy `template.md`. Every task is a block:

```markdown
### T-<AREA>-<NN> — <short title>
- **Status:** todo | doing | done | blocked
- **Goal:** one line — what "finished" looks like
- **Files:** paths the work touches
- **Acceptance:** the observable check (usually a behavior-ledger item
  from the focus map)
- **Last session:** <agent/model, date> — what happened, where it
  stopped. Updated at every handoff.
```

IDs are stable: area prefix + sequence (`T-VIZ-01`). Never renumber;
a referenced ID must keep meaning the same task.

## The four rules

1. **Write state as you go.** Mark `doing` when you start an item,
   `done` only when its acceptance check passes. **Commit the task
   file after each item** (with the work, or alone if the item was
   investigation-only). A session death then loses at most the
   in-flight item — and its `doing` marker plus Last-session note tell
   the next agent exactly where it stopped.
2. **Tasks carry their own context.** Goal, files, acceptance — the
   incoming agent needs nothing from a previous chat. If resuming
   requires information that is not in the block, the block is
   incomplete: fix the block first.
3. **Resume protocol.** New session, any model, any tool: read
   `AGENTS.md` → read this file → read the area's task file → resume
   at the first `doing` item (finish or hand it back to `todo` with a
   note), then the first `todo`. The owner's re-entry prompt is one
   sentence: "Resume <area> from its task file."
4. **Size tasks to the kick window.** An item must be finishable in
   ~30–40 minutes of agent work. Larger work is split at creation
   time into sequenced items, never left as one big block.

## Batched execution

When a batch of mechanical work lands in a session (bulk file sweeps,
repeated verification passes, similar edits across files), the default
shape is one scripted pass, not a string of individual tool calls:

1. **Script the batch.** One Python script per batch job. Keepers live
   under `tools/`; one-offs stay outside the repo (per the `tmp_*`
   scratch rule). This extends AGENTS.md's "Prefer Python over
   PowerShell" and "Write new helper scripts in Python under `tools/`"
   by making the scripted pass the default for batch work.
2. **Summary in, raw out.** A script's default output is a compact
   summary sized for a model's context; full logs and raw results go
   to a file on disk (`output/` or `docs/scratch/`), with the path
   named in the summary.
3. **Stable prefix.** AGENTS.md, the task files, and the model roster
   are amended in place or appended to — never reshuffled as a side
   effect of task work. Structural reorganizations are deliberate
   commits of their own, not drive-bys.

## Planner / executor split

Planning and execution are different seats (owner decision,
2026-10-25). The **planner** — Orion, or a Tier A model per
`tools/model-reliability/roster.md` — writes the item's **Plan**:
steps, files, and the decisions, made once, in writing. The
**executor** executes the plan as written.

- An item with an empty Plan is not executor-ready. If a plan is
  missing a decision the executor needs, mark the item `blocked`,
  name the missing decision in Last session, and stop there. That
  report is useful; an improvised substitute list is not.
- The executor does not run its own scan-and-list pass in place of
  the plan, and does not end a session by handing the owner a menu
  of suggested next steps. The session report is: items completed
  with their acceptance status, blockers, and the updated task
  file — nothing else.
- Ending a session on suggestions instead of completed work is a
  capability failure (under-execution). It gets logged to
  `tools/model-reliability/observed.jsonl` like any other failure —
  see the roster entry for GPT-6 Luna.

## Multi-agent claims

When more than one agent session is live, coordinate through
`tools/orchestration/board.py` — claim path globs before editing,
heartbeat during long work, release or `handoff` when done. Protocol:
`docs/plans/orchestration.md`. Claims are advisory and ephemeral; this
file remains the durable plan/handoff layer.

**Merge policy:** these ledgers and `tools/model-reliability/observed.jsonl`
carry `merge=union` in `.gitattributes`, so a `git pull --rebase` keeps
both agents' appended lines instead of conflict-marking them. If two
sessions flipped the *same* task's Status line, the union can leave both
values — re-read the block after pulling and keep the truthful one.

## Status discipline

- `done` means the acceptance check passed — for refactors, the
  area's behavior-ledger items were reported present/missing/degraded
  (focus map §2.1). "Code written" is not done.
- `blocked` requires the blocker named in Last session (owner action,
  missing decision, external dependency).
- When an area's work changes its state materially, update the area
  entry in the focus map in the same session (focus map §3.9 ledger).

## Provenance

A task, design, or verdict written by an agent is a proposal until
the owner adopts it in words. An entry may say "owner direction" or
"owner decision" only when the owner actually gave that direction;
an agent's follow-through on a general instruction is recorded as
the agent's. Status `done` records the executor's completion, not
the owner's acceptance, unless the entry records the owner's
verification.

## Enforcement layer changes

Changes to enforcement-layer files — `tools/check-*.py`,
`tools/validate-*.py`, and `tools/model-reliability/roster.md` — never
land folded into a work commit. They ship as dedicated commits whose
message states the rule change, and the owner reviews them. An agent
must not be able to quietly edit the thing that checks it. See
AGENTS.md push policy for the full rule.

## Instruction conflicts: declare first

Every executor session — and every executor packet driven from one —
opens by listing which instructions could conflict on the task and who
resolves them (the planner). This is the first section of every executor
report: "Instruction conflicts" (or "none found"). The governing docs
live in AGENTS.md and docs/plans/tasks/README.md; one names the rule, the
other references it.

## Picking the model for a session

Trust tiers live in `tools/model-reliability/roster.md` (A = delegate,
B = scoped, C = supervised only). An **Untested** model — new to the
catalog, or not observed in 30+ days — gets the smallest open item in
the area's file as its first job (roster.md, first-contact rule), and
its outcome is logged to `tools/model-reliability/observed.jsonl`
before the session ends.
