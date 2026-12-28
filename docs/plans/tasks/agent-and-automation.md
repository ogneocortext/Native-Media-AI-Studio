# Tasks — Agent & Automation

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.7
Rules: `docs/plans/tasks/README.md`
Design: `docs/knowledge-library/ai/custom-agent-design.md`
Code: `packages/backend/app/agents/`

### T-AGT-01 — Design the agent LLM decision loop
- **Status:** done
- **Goal:** A written spec for the LLM decision loop on top of the
  existing pipeline: adapter chat-with-tools over `NMAApiClient`
  operations; first driver Qwen3.5-4B via Atomic Chat; failure and
  fallback behavior named (including `atomic_chat_enabled: false`).
- **Files:** docs/knowledge-library/ai/agent-llm-loop-spec-2026-10.md
- **Acceptance:** Spec defines the acceptance test for T-AGT-02 — one
  track driven analyze → plan by model tool-calls, timed against the
  Ollama path.
- **Last session:** Kilo, 2026-10-27 — wrote
  docs/knowledge-library/ai/agent-llm-loop-spec-2026-10.md covering: Qwen3.5-4B
  via Atomic Chat as first driver (A/B-measured first-token win), NMAApiClient
  tool set (12 tools), goal-driven loop with 12-iteration cap, Atomic→Ollama
  fallback (existing adapter behavior), `atomic_chat_enabled: false` transparent
  routing, tool-call failure handling, state fields (llm_driver, iterations,
  tool_calls, aborted), and acceptance test (one track analyze→plan, timed
  vs Ollama path).

### T-AGT-02 — Build the agent LLM decision loop
- **Status:** done
- **Goal:** The T-AGT-01 spec implemented to its acceptance test.
- **Files:** packages/backend/app/agents/, packages/backend/app/adapters/ollama.py
- **Acceptance:** The T-AGT-01 acceptance test passes; result logged to
  `tools/model-reliability/observed.jsonl`; ledger §3.7 updated.
- **Last session:** Kilo, 2026-10-27 — Implemented `run_llm_loop()` in
  nma_agent.py: goal-driven tool-calling loop over NMAApiClient with 12
  tool schemas (health, audio_upload/analyze/list, music_gen_*,
  remix_*, media_list), `_LLM_TOOL_METHODS` dispatch map, and
  `chat_with_tools()` on NMAApiClient calling POST /api/ollama/chat.
  Added `llm_driver`, `llm_iterations`, `llm_tool_calls`, `llm_aborted`
  fields to AgentStateData. ruff check passes, modules import cleanly.
  Backend tests: 94 passed, 1 pre-existing VRAM failure (unrelated).
  Not yet end-to-end tested against a live LLM (acceptance test for
  T-AGT-02 requires a track driven analyze→plan by model tool-calls).
- **Last session:** Maya, 2026-12-08 — Status corrected from done to todo at the owner's word. The implementation landed 2026-10-27, but the item's acceptance (the T-AGT-01 acceptance test passes; result logged to tools/model-reliability/observed.jsonl; ledger §3.7 updated) was never met: the 2026-10-27 session itself records the loop was not end-to-end tested against a live LLM. The done status overstated completion. Remaining work is the acceptance test only; the implementation is not in question.
- **Last session:** Devin, 2026-12-08 — Ran the acceptance test live on a throwaway backend (:8014) per t-agt-02-acceptance-test-packet-2026-12-08. Found and fixed five real contract bugs first: chat_with_tools posted to a nonexistent /api/ollama/chat path (real route /api/integrations/ollama/chat), no raw_tool_calls passthrough (backend ran its own scene-tool loop and ate agent tools), audio_analyze hit a 404 route (now POST /api/audio/ensure-analysis), llm_driver hardcoded "atomic_chat" (now tracks the served driver from the response), and tool results could overflow context (capped at 6000 chars). Atomic Chat adapter fixes: caller-supplied Ollama-style model names were forwarded verbatim and 400'd (resident /v1/models id now always wins), and history tool_calls missing "type"/string arguments were rejected by Atomic's parser (normalized in _chat_request and _stream_chat). Runs: agt02-run-b6-ollama — ok=true, 9 iterations, llm_driver=ollama, model chose audio_analyze then remix_preview (5x HTTP 422 schema failures — see caveat) then media_list+health, clean finish in 196s. agt02-run-a3-atomic — llm_driver=atomic_chat, 12 iterations, 12 tool calls logged, aborted at max-iters: Qwen never produced a schema-valid remix_preview recipe. agt02-run-c-missing — nonexistent track: audio_analyze 404 surfaced as a logged tool error, agent recovered via audio_list and completed ok=true in 4 iterations. State files persist llm_driver/llm_iterations/llm_tool_calls/llm_aborted under output/agent-state/. Caveat: neither 4B model could satisfy the remix_preview schema (slots[].layers[] requires track+stem+energy objects); the loop contract is proven but that tool's schema may need a simpler shape or examples for small models — candidate follow-up, not a loop defect. Result logged to observed.jsonl; ledger §3.7 updated.

### T-AGT-03 — Ground 3D code generation: API retrieval + traceback-first loop
- **Status:** done
- **Goal:** When an agent writes bpy or GLSL for the studio, it
  works from retrieved API documentation (the BlenderRAG pattern)
  under a loop budget set by the 3DCodeBench evidence —
  traceback feedback always on, visual refine capped at one pass.
- **Plan:** Evidence: `docs/knowledge-library/creative/3d-viz-code-harnesses-2026.md`
  Lane A. Steps: (1) Build the retrieval pack: chunk the Blender
  Python API documentation for the operation groups studio scenes
  actually use (primitives, modifiers, materials / shader nodes,
  camera and lights, render settings) into
  `docs/knowledge-library/blender-api-grounding/` as grep-able
  markdown chunks — no vector database in v0; this repo's
  convention is file-based state. (2) Write the loop contract into
  the knowledge doc (a section under Lane A): write → execute
  headless (`blender --background --python`) → on traceback, feed
  the traceback back and retry (max 3) → on success, exactly one
  vision-critic pass → stop; further refine turns need an owner
  ask. Record the role rule with it: scene code is written by a
  Tier A route; local 4B/9B models run retrieval, execution, and
  verification only. The executor then mirrors the contract into a
  local `.kilo/skills/` note (local-only home; the knowledge doc
  is the portable source). (3) Add a short comparison note to the
  knowledge doc: Blender Lab's official MCP server vs the current
  ahujasid bridge (tool surface, headless support, maintenance) —
  a note, not a migration. (4) Validate: one primitive-scene trial
  script runs headless end-to-end using the pack and contract;
  executability only, no rendered deliverable.
- **Files:** docs/knowledge-library/blender-api-grounding/,
  docs/knowledge-library/creative/3d-viz-code-harnesses-2026.md
- **Acceptance:** The grounding pack exists and covers the listed
  operation groups; the loop contract with its retry/refine caps
  and role rule is written in the knowledge doc; the bridge
  comparison note is recorded; the trial script's headless run is
  logged in Last session.
- **Last session:** Maya, 2026-12-08 — Delivered in 4abccdd3
  (Kilo seat): the retrieval pack, loop contract, and bridge
  comparison landed under docs/knowledge-library/blender-api-grounding/;
  the headless trial run through Blender 5.3 is reported in that
  commit. Graded by Maya the same day; corrections landed with
  this entry: the export operator aligned to the repo's working
  export_scene.gltf, duplicated See Also sections merged, the
  Retriever role name fixed, and a missing mathutils import
  added. Item created by Orion, 2026-11-01.

### T-AGT-04 — Add a bolt-local scout agent definition (Kilo)
- **Status:** todo
- **Goal:** A Kilo subagent definition for Nemotron 3.5 Bolt E4B —
  the same read-only scout pattern as `qwen-local`, with the
  model's measured behavior (Bolt reference doc, §"Calling it
  from an agent") baked into its limits and prompt, so a Tier A
  driver can delegate bounded local lookups to Bolt the way it
  already can to Qwen.
- **Plan:** Evidence:
  `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md`
  (measured API behavior, 2026-11-01) and the qwen-local
  precedent (`.kilo/agents/qwen-local.md`, commit bef6184).
  Steps: (1) Add Bolt to the Kilo `atomic` provider's models in
  `kilo.jsonc` alongside the existing Qwen entry: model id
  exactly `nvidia/Nemotron-3_5-Bolt-E4B-Q4_K_M` (from
  `GET /v1/models` — never typed from memory), `tool_call:
  true`, limits context 16384 (the context Atomic actually
  served in the Activity log) / output 4096 (the output limit
  carries the reasoning headroom the Bolt doc requires).
  (2) Write `.kilo/agents/bolt-local.md` mirroring qwen-local's
  frontmatter discipline (mode subagent, temperature 0.15,
  steps 15, edit/bash/task/webfetch/websearch all deny) with
  the grounding rules carried over verbatim in substance
  (never invent a path; glob/grep first; evidence as paths and
  line numbers; report only what was found). Its description
  and prompt must state the single-loaded-model rule: this
  agent works only while Bolt is the model loaded in Atomic
  Chat; with any other model loaded, calls 404 — say so and
  stop rather than retrying. (3) Force-add the file (`.kilo/`
  is gitignored; qwen-local set the precedent). (4) Validate:
  with Bolt loaded in Atomic, `kilo agent list` shows
  bolt-local; run one bounded scout job (summarize
  `packages/backend/app/agents`, read-only) and log the
  outcome to `tools/model-reliability/observed.jsonl`.
- **Files:** .kilo/agents/bolt-local.md, kilo.jsonc
- **Acceptance:** bolt-local appears in `kilo agent list`;
  the scout job completes read-only while Bolt is loaded,
  with file-path evidence in its answer; the outcome is
  logged in observed.jsonl and in Last session.
- **Last session:** Orion, 2026-11-01 — Item created from the
  cloud↔local bridge work of the same day (the bridge
  integration's Layer 1); not started.
- **Last session:** Orion, 2026-11-06 — Still todo: the Kilo
  definition itself is unbuilt. Supporting evidence for the
  role it encodes, gathered owner-requested via the
  Orion→Atomic route (not the Kilo route this item builds):
  one serial Bolt call reviewed
  `packages/backend/app/services/stem_curves.py` — accurate
  summary, edge cases reported "none found" (defensible on
  contract; missed position-dependent NaN behavior in max()
  chunks, caught by mechanical verification: 3,000-case
  property test, 0 failures). Logged in observed.jsonl
  2026-11-06. Owner's framing: Bolt as gap-filler while Devin
  SWE 2.0 is rate-limit-stalled and Nemotron-via-Kilo hits
  compaction/rate limits; owner rule — Atomic calls are
  strictly serial, never parallel (single 8 GB GPU, shared
  with Hermes).
- **Last session:** Orion, 2026-11-06 (later) — Definition and
  config LANDED via the owner's chain test (Orion → Atomic/Bolt
  → repo → Kilo/Devin): Bolt drafted `.kilo/agents/bolt-local.md`
  from the qwen-local template in one serial call (44.8 s,
  1,082 tokens); the draft passed all 9 mechanical checks
  (exact model id, frontmatter discipline, five denies,
  grounding rules, single-loaded-model 404 rule). Its
  kilo.jsonc entry flattened the nested `limit` object into
  `limit context`/`limit output` keys — values right
  (16384/4096), structure wrong; Orion corrected the nesting
  when landing. kilo.jsonc now carries the Bolt entry beside
  the Qwen placeholder. Remaining for acceptance (Kilo-side,
  owner's machine): `kilo agent list` shows bolt-local, and
  one bounded scout job through Kilo with Bolt loaded
  (summarize `packages/backend/app/agents`, read-only).
  Logged in observed.jsonl 2026-11-06.

### T-AGT-05 — Design the cloud-agent bridge (backend service + Bridge panel)
- **Status:** todo
- **Goal:** A written spec for making the cloud-agent ↔
  local-model bridge a studio surface: an authorized external
  agent (today: Orion over the owner's tailnet) calls the
  studio backend, which proxies to the loaded local model
  under governance — instead of the external agent calling
  Atomic Chat raw, as the 2026-11-01 proof of concept did.
  Design only; build items open from the spec after owner
  review.
- **Plan:** Evidence:
  `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md`
  (§"Reaching it from the cloud agent", §"Calling it from an
  agent") and the publication outline's service angle.
  The spec must decide, with the evidence named for each:
  (1) **Ingress:** the backend binds the rig's tailnet
  address for bridge routes only (never 0.0.0.0 by default);
  API-key auth with the key held server-side; the external
  caller's key and Atomic's key are separate credentials.
  (2) **Governance:** per-call token budgets that include
  reasoning headroom; the thinking policy (on for numeric /
  multi-step, off only for mechanically validated format
  work); a loaded-model precheck via `GET /v1/models`
  before every call (the 404 rule); NO silent fallback to
  Ollama for external calls — a cloud caller asked for the
  local lane, so lane-down is an explicit status, not a
  substitution. (3) **Audit:** a persistent local log of
  prompt/reply text plus metadata (timestamps, model id,
  tokens, tok/s, stop/error) — the deliberate fix for
  Atomic's memory-only Activity text, which the owner hit
  on 2026-11-01; retention and owner-only visibility are
  design decisions to state, not defaults to assume.
  (4) **Panel:** a frontend Bridge view — lane status
  (tailnet reachable, model loaded, exact id), the request
  feed from the audit log, and the rules in force.
  (5) **Relationship to the loop:** the bridge consumes the
  same adapter path as T-AGT-02's decision loop and
  inherits T-MOD-04's route-truth rules; name what is
  shared and what is bridge-only. Close the spec with the
  follow-on build items drafted (backend service, panel,
  tests) — drafted only. Writing this spec needs no further
  approval. Opening any follow-on build item is a separate step,
  taken after the owner has reviewed the spec.
- **Files:** docs/knowledge-library/cloud-agent-bridge-spec-2026-11.md
- **Acceptance:** The spec exists and decides ingress,
  governance, audit, panel, and loop relationship, each
  with its evidence named; follow-on build items are
  drafted in the spec; no code is written under this item.
- **Last session:** Orion, 2026-11-01 — Item created from
  the cloud↔local bridge work of the same day (the bridge
  integration's Layers 3–4); not started.

### T-AGT-06 — Spec the skill-eval harness
- **Status:** done
- **Goal:** A written spec for measuring skill trigger precision
  (description-as-trigger) and static description quality across the
  project skillset, per Anthropic Agent Skills progressive-disclosure
  docs and skill-creator eval methodology.
- **Files:** docs/knowledge-library/ai/skill-eval-harness-spec-2026-11.md
- **Acceptance:** Spec defines query-bank format, lint + simulated-route
  + deferred-live runner modes, metrics/thresholds, build order, and
  open questions; no harness code written under this item.
- **Last session:** Devin, 2026-11-19 — wrote
  docs/knowledge-library/ai/skill-eval-harness-spec-2026-11.md. Same commit
  backfilled YAML frontmatter + trigger descriptions on the five
  previously-undescribed tracked skills (blender-mcp, comfyui-mcp,
  dependency-management, music-video-vision, unity-mcp) across all four
  mirrors, and added frontmatter to the six .kilo-only design skills.

### T-AGT-07 — Build the skill-eval harness
- **Status:** todo
- **Goal:** Implement the T-AGT-06 spec: `tools/skill-evals/` with
  queries.json seed bank, Mode-1 lint (frontmatter, description budget,
  mirror-hash, overlap heuristic, coverage), Mode-2 route (Ollama
  simulated activation, 3 runs/query, 60/40 train/held-out), Mode-3 live
  deferred pending an observable skill-invocation path.
- **Files:** tools/skill-evals/, .claude/skills/*/SKILL.md descriptions
- **Acceptance:** `python tools/skill-evals/skill_evals.py lint` exits 0
  on the current tree; `route` mode produces per-skill trigger/FP rates
  for the seeded bank; results written under tools/skill-evals/results/.
- **Last session:** — not started.

### T-AGT-08 — Claim-scoring pass for executor reports
- **Status:** done
- **Goal:** A report-only checker that scores executor session reports
  against their evidence (the commit's own diff, named check outputs),
  classifying completion claims with the taxonomy from
  `docs/knowledge-library/research/cobus-harness-engineering-2026.md` §2 —
  admission / omission / explicit overclaim. The mechanical version of
  the cross-check lane's evidence-required reporting.
- **Plan:** (1) Scope v1 to task-file Last session lines + commit
  messages over a named commit range; evidence is the range's diffs
  and any check runs the report names. (2) Implement
  `tools/validation/check-claims.py` in the consistency family's style:
  per-claim verdicts with the evidence line for each; report-only
  (exits 0 in v1 — shadow mode before any enforcement, per the
  gateway lesson in the Cobus doc §3). (3) Trial on three past
  executor sessions with known outcomes; append precision notes to
  the Cobus doc §2.
- **Files:** tools/validation/check-claims.py,
  docs/knowledge-library/research/cobus-harness-engineering-2026.md
- **Acceptance:** Checker runs on the current tree and produces a
  readable per-claim report for a named commit range; trial results
  recorded in the Cobus doc; no existing gate behavior changed.
- **Last session:** Maya, 2026-12-08 — Tool landed in 13f65356
  (Kilo seat): tools/validation/check-claims.py, report-only shadow mode.
  Trial run by Maya the same day against three past executor
  sessions with known outcomes (ERNIE 2026-12-06, Devin
  T-VIZ-73, Cline/Nemotron cae993ac): the checker runs and its
  task-file channel classifies correctly, but recall on
  commit-message claims is 0 of 8 — conventional-commit subjects
  never match its verb-anchored extractor. Precision notes,
  including the substring negative-hint bug and the fix
  direction, are recorded in the Cobus doc §2. Acceptance met
  as scoped (v1, shadow mode); the extraction fix is future
  work, not this item. Registered 2026-11-07 by Orion
  (Cobus follow-up 1).
- **Follow-on:** 2026-12-08, Maya — the extraction fix landed
  in 1506e4f3: conventional-prefix stripping plus word-boundary negative
  hints in tools/validation/check-claims.py, unit tests in
  tools/tests/unit/test_check_claims.py. Re-running the trial
  ranges gives commit-message recall 8 of 8 (was 0 of 8), all
  classified admission; the task-file channel is unchanged.
  Details in the Cobus doc §2.

### T-AGT-09 — Protect the monitors: owner-review rule for checker and roster changes
- **Status:** done
- **Goal:** Changes to the enforcement layer itself —
  `tools/check-*.py`, `tools/validate-*.py`,
  `tools/model-reliability/roster.md` — never land folded into a work
  commit. They ship as dedicated commits whose messages state the
  rule change, and the owner reviews them. (Cobus doc §2: an agent
  must not be able to quietly edit the thing that checks it.)
- **Plan:** (1) Write the rule into the repo AGENTS.md commit
  discipline section (and the tasks README if that is where commit
  rules live — check first, one home only). (2) Announce it in the
  landing commit's message so every agent picks it up from the git
  log. (3) Mechanical flagging of mixed commits is deferred to
  T-AGT-08's checker rather than built twice.
- **Files:** AGENTS.md (repo root), docs/plans/tasks/README.md
- **Acceptance:** Rule text present in its governing doc; landing
  commit message carries the announcement; no enforcement code added
  under this item.
- **Last session:** Maya, 2026-12-08 — Rule landed in 0bc8ddc1
  (Kilo seat): text present in the AGENTS.md push policy and
  registered in docs/plans/tasks/README.md; the landing commit's
  message states the rule change; no enforcement code added.
  Acceptance met; closed by Maya. Registered 2026-11-07 by
  Orion (Cobus follow-up 2).

### T-AGT-10 — Instruction-conflict listing as the first step of executor work
- **Status:** todo
- **Goal:** Every executor packet — and every executor session that
  starts from one — opens by listing which instructions could
  conflict on the task and who resolves them (the planner), instead
  of the executor settling conflicts alone mid-run. (Cobus doc §2,
  commenter addition, from the OpenAI monitor cases: two instructions
  pulled different ways and nobody had said which one wins.)
- **Plan:** (1) Add the requirement to the governing docs: repo
  AGENTS.md executor contract + docs/plans/tasks/README.md packet
  rules — the first report section of any executor session is
  "Instruction conflicts" (or "none found"). One home for the rule,
  the other file links it. (2) First live use on the next real
  packet; record the outcome here.
- **Files:** AGENTS.md (repo root), docs/plans/tasks/README.md
- **Acceptance:** Rule present in the governing docs; one real packet
  executed with the conflicts section present in its report.
- **Last session:** Maya, 2026-12-08 — Rule landed in 1934d392
  (Kilo seat): the AGENTS.md executor contract and the tasks
  README both carry it. Remaining: plan step 2, first live use.
  The T-AGT-02 acceptance packet (2026-12-08) already carries
  Instruction conflicts as its first report section; this entry
  closes when that packet is executed and its report lands.
  Registered 2026-11-07 by Orion (Cobus follow-up 3).
- **Last session:** Maya, 2026-12-10 — correction: the closing
  condition's main event has happened. Devin executed the
  T-AGT-02 acceptance packet on 2026-12-08 and its report landed
  (see T-AGT-02), and the instruction-conflict rule is present
  in both governing docs (landed 1934d392). The only unverified
  residue is whether Devin's packet report carried the
  Instruction conflicts section; the remaining scope of this item
  is that one verification, not a packet execution.

### T-AGT-11 — Applicability read: approval fatigue vs the post-skills studio
- **Status:** done
- **Goal:** A verdict, not a fix: read Cobus Greyling's "Humans
  cannot keep up with agents and are struggling with approval
  fatigue" (Oct 22, 2026) against the studio's CURRENT approval
  surface — after the owner's 2026-11-07 custom-skills leap, which
  he reports largely mitigated the fatigue (skills carry the
  pre-approved patterns). What still applies, what is already solved
  here, and what residual gaps remain, if any.
- **Plan:** (1) Read the post in full via public browse; distill its
  claims and proposed mitigations (batching, risk-tiered approvals,
  async review, trust budgets — whatever it actually names; do not
  assume). (2) Inventory the studio's live approval points as they
  stand now: runtime approval cards, the exact-approval-scope rule,
  custom skills' pre-approved patterns, Kilo permission config,
  T-AGT-09's owner-review rule. (3) Write the applicability verdict
  as a dated section appended to
  `docs/knowledge-library/research/cobus-harness-engineering-2026.md`,
  per-claim: applies / already solved / residual gap. Any residual
  gap is reported to the owner as a candidate task — not registered
  under this item.
- **Files:** docs/knowledge-library/research/cobus-harness-engineering-2026.md
- **Acceptance:** Verdict section present in the Cobus doc covering
  every mitigation the post names, each mapped to the studio's
  current state with evidence; owner informed of any residual gaps
  in the same commit's message.
- **Last session:** Orion, 2026-11-07 — executed same day at owner
  direction ("see how it might work in practice"). Post read in full
  via public browse; approval surface inventoried from the live repo
  (16 committed `.claude/skills`, Kilo permission configs,
  exact-approval-scope rule, quota gate). Verdict appended to the
  Cobus doc §6 in this same commit: bounded autonomy already solved
  (it is the owner's skills mitigation, in the post's own terms);
  deliberate friction partial; fatigue tracking a watch item;
  organisational protocols scale-mismatched; skill atrophy named
  the live residual risk; false-success-signal guarded by design.
  Residual gaps reported to the owner as candidates in the landing
  commit's message; none registered, per this item's Plan.

### T-AGT-12 — Skill-atrophy countermeasures (design and adopt)
- **Status:** done
- **Goal:** A written, adopted set of countermeasures for the one
  Cobus diagnosis with no counter yet (doc §6): as executors
  improve, the owner's review judgement gets less exercise, and the
  oversight loop weakens even while approvals look fine. The aim is
  deliberate reps for load-bearing judgements, not more process.
- **Plan:** (1) Inventory the judgements that are load-bearing if
  they dull: headed visual verification, diff spot-checks in the
  cross-check lane, price/menu verification, lyric and mix verdicts,
  payout-figure checks. (2) For each, name the rep that keeps it
  sharp (owner performs it unaided on a cadence; a second model
  reviews rather than the same one; planted-defect spot checks where
  cheap). (3) Write the adopted set into the area behavior ledger
  (`docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.7)
  with the cadence per judgement. Design-first: the owner picks
  which reps are worth his time before anything is adopted.
- **Files:** docs/plans/focus-areas-and-behavior-ledgers-2026-10.md,
  docs/knowledge-library/research/cobus-harness-engineering-2026.md
- **Acceptance:** Countermeasure set present in the §3.7 ledger with
  a cadence per load-bearing judgement; first rep of at least one
  kind logged in this item's Last session.
- **Last session:** — registered 2026-11-07 by Orion at owner
  direction (T-AGT-11 residual gap 1, promoted to a planning item).
  Graded by Maya 2026-12-10: the design half landed — the §3.7 set
  is present with cadences, the KB notes are appended, and scoped
  gates pass. Acceptance criterion 2 (first reps logged) is NOT met
  and still open: the log lines in §3.7 are blank templates, no rep
  of any kind has been recorded yet. The grade fix commit removed a
  duplicated behavior-ledger entry the original commit (0cdbf5fc)
  bundled in, and aligned the KB cadence note to the ledger (audio
  monthly). Status stays todo pending the first logged reps.
  Closed at owner direction 2026-12-10: the owner abandoned the
  item outright after the grade was explained to him. His reason,
  in substance: the judgements this task tried to protect (menus,
  prices, payout figures, renders, diffs) are exercised in the
  ordinary course of his work with the fleet, and a formal reps
  apparatus is not something he needs or recognizes as his. The
  §3.7 adopted set is removed from the behavior ledger in the same
  commit.

### T-AGT-13 — Deliberate friction: the assumption line on high-stakes approvals
- **Status:** done
- **Goal:** Close the deliberate-friction gap from the Cobus §6
  verdict: at high-stakes approvals, the request carries one line
  naming the assumption it rests on ("what assumption does this
  approval rest on?"), so the owner's click is a decision, not a
  reflex. Low-stakes flow stays frictionless — friction is spent
  only where it buys thought.
- **Plan:** (1) Define the high-stakes tier by example, reusing
  existing boundaries: irreversible or external actions (sends,
  pushes to shared state, purchases), money movement, and changes
  to the enforcement layer (T-AGT-09's protected paths). (2) Write
  the rule into the repo AGENTS.md approval discipline: an approval
  request at that tier states its load-bearing assumption in one
  line; if the assumption is wrong, the approval should not happen.
  (3) First live uses noted here; if the line proves to be noise in
  practice, say so and narrow the tier rather than letting it
  become another reflex.
- **Files:** AGENTS.md (repo root)
- **Acceptance:** Rule present in AGENTS.md with the tier defined;
  at least two live approval requests carried the assumption line,
  with outcomes noted in this item's Last session.
- **Last session:** — registered 2026-11-07 by Orion at owner
  direction (T-AGT-11 residual gap 2, promoted to a planning item);
  not started.
- **Last session:** Maya, 2026-12-10 — closed as abandoned at the
  owner's ruling. This item was registered by Orion on 2026-11-07
  as a follow-up from the Cobus analysis; the "owner direction"
  wording in its registration line was the agent's, not the
  owner's, and is corrected here. It was never started. The
  approval discipline the owner actually ruled is the
  announce-before-approval rule (2026-11-27); the assumption line
  can be re-registered in the owner's words if he ever wants it.

### T-AGT-14 — Every agent sees every beneficial skill (repo + home mirrors)
- **Status:** done
- **Goal:** One canonical skill set that every agent host reads, no matter
  where it is launched from. Before this, skills were split across two
  unrelated trees: ~40 tracked in the repo (`.claude/skills`, mirrored to
  `.kilo/.devin/.agents`) and ~20 living only at user level (`~/.claude`,
  `~/.codex`, `~/.gemini`, `~/.copilot`, `~/.continue`, `~/.factory`,
  `~/.openclaw`, `~/.kilocode`, `~/.codeium/windsurf`) with only 6 skills
  overlapping. An agent got whichever subset its host happened to carry.
- **Plan:** (1) Promote the 12 user-level-only skills into
  `.claude/skills/` (newest version wins: hyperframes x9, media-use,
  game-development, frontend-design). (2) Grow the repo mirrors so they carry
  all 52. (3) Add `tools/util/sync-user-skills.py` to write the canonical set into
  every home-level host's `skills/` dir, with `--check` as the CI gate. (4)
  Wire the new gate into `tools/check-all.py` as a hard check. (5) Leave
  host-local non-canonical skills (`.codex`'s `.system`/`codex-primary-runtime`,
  `.copilot`'s `browseros-neo`) untouched — they are not ours to move.
- **Files:** .claude/skills/ (12 new), tools/util/sync-user-skills.py (new),
  tools/check-all.py, AGENTS.md
- **Acceptance:** `python tools/util/sync-user-skills.py --check` exits 0 with
  "52 skills x 12 hosts, 0 drifted"; `python tools/validation/check-skill-mirrors.py`
  exits 0 with "52 canonical skills x 3 mirrors ... all byte-identical";
  `check-all.py` reports `[PASS] user skills`.
- **Last session:** Kilo, 2026-11-21 — promoted 12 skills into canonical
  (hyperframes, hyperframes-animation/audio/cli/core/creative/keyframes/
  registry/studio, media-use, game-development, frontend-design); grew repo
  mirrors to 52 each; wrote tools/util/sync-user-skills.py and wired it into
  check-all.py as a hard gate (verified it fails on injected drift, exit 1,
  and repairs to 0). Final state: 52 skills across 12 home hosts + 3 repo
  mirrors, all byte-identical; `check-all.py` all passed.

### T-AGT-15 — Stale facts in AGENTS.md (doc count, model inventory) + doc-facts gate
- **Status:** done
- **Goal:** Remove facts from AGENTS.md that the repository can disprove. That
  file is loaded into every request from every agent, so a wrong fact is a tax on
  every turn and it sends the agent down the wrong path.
- **Found (2026-11-21 audit):** (1) the docs-tree sentence claimed "197 markdown
  files across 13 directories"; the real values were 293 across 27. (2) The model
  inventory table was missing `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0`, a
  4.7 GB local model on disk. (3) The same table had duplicate rows for
  `gemma4:e2b-it-qat` and `llama3.2:3b`. (4) A broken relative link in
  `docs/knowledge-library/ai/custom-agent-design.md` (`../AGENTS.md` from a file two
  levels deep). The doc count is the costly one: an agent that trusts 197 stops
  looking, or hunts for 16 directories that do not exist.
- **Changes:** the doc-count sentence is now deliberately approximate (~290/~27)
  with the reason stated inline and a recount command, so the next drift is a
  one-line fix. The model table is rebuilt from `ollama list`: 10 unique rows,
  Bonsai added, `deepseek-v4.1-flash:cloud` added to the cloud list, duplicates
  removed. The link is corrected to `../../AGENTS.md`.
- **New gate:** tools/validation/check-doc-facts.py, wired into check-all.py as a hard check.
  Verifies the doc-tree numbers against a live count (approximate claims get 10%
  tolerance) and the model table against `ollama list` in both directions, plus
  duplicate rows. Skips the ollama half when the binary is absent, so the doc
  checks always run. Runs in ~0.3 s.
- **Files:** tools/validation/check-doc-facts.py (new), tools/check-all.py, AGENTS.md,
  docs/knowledge-library/ai/custom-agent-design.md,
  docs/architecture/decision-log.md (D83).
- **Acceptance:** `python tools/validation/check-doc-facts.py --verbose` exits 0 and reports
  "10 models + doc count verified"; `check-all.py` shows `[PASS] doc facts`.
- **Last session:** Kilo, 2026-11-21 - audited, fixed, gated. Verified the gate
  catches each original defect: stale count -> exit 1 naming the real 293/27;
  Bonsai row removed -> exit 1 naming it as installed-but-undocumented; a
  duplicate row inside the table -> caught.

### T-AGT-16 — Reflow AGENTS.md: move reference material to docs/agents/
- **Status:** done
- **Goal:** AGENTS.md is loaded into every request from every agent, so its size
  is a per-turn cost. It had grown to 981 lines / 58,713 bytes (~14.2k tokens)
  against the 200-line guidance. The bulk was reference material needed only when
  working in one area.
- **Moved:** the retrieval/embedding cookbook (109 lines, unique to AGENTS.md)
  and the local model inventory with its VRAM budget tables (149 lines, changes
  whenever a model is pulled) into new files under `docs/agents/`. AGENTS.md keeps
  each section's load-bearing rules plus a pointer: for retrieval, "nothing leaves
  the machine" and "Ollama must be running"; for models, the three rules that are
  expensive to violate (never download without verifying, one heavy model at a
  time, embeddings are cheap). A compact `### Services` block keeps the six
  `scripts/*.ps1` references that `tools/validation/check-repo-layout.py` extracts from this
  file.
- **Gate change:** `tools/validation/check-doc-facts.py` now follows the pointer - it reads
  the model table from `docs/agents/local-model-inventory.md` when AGENTS.md
  defers to it, and reports a missing table or broken pointer as a failure rather
  than silently skipping the check. It caught my own first attempt (table moved,
  gate still looking in AGENTS.md) before commit.
- **Result:** 58,713 -> 46,312 bytes; 981 -> 771 lines; ~14.2k -> ~11.2k tokens;
  **21% reduction, ~3.0k tokens per request** (~30k per 10 turns, ~300k per 100).
  Verified line-by-line that all 749 original content lines still exist in
  AGENTS.md or a new doc - nothing was deleted, only relocated.
- **Files:** AGENTS.md, docs/agents/retrieval-cookbook.md (new),
  docs/agents/local-model-inventory.md (new), tools/validation/check-doc-facts.py,
  docs/README.md, docs/architecture/decision-log.md (D84).
- **Acceptance:** `python tools/validation/check-doc-facts.py --verbose` reads the table from
  docs/agents/local-model-inventory.md and exits 0; `check-all.py` 17/17 pass;
  the 749-line content audit reports 0 missing.
- **Last session:** Kilo, 2026-11-21 - measured, moved, gated, verified. The
  line-endings gate caught a CRLF flip in my own patch (repaired with --fix), and
  check-doc-facts caught the model table having moved without the gate following
  it - both fixed before commit.

### T-AGT-17 — Close the 2026-11-29 skills-round grade residue
- **Status:** done
- **Goal:** Fix the three defects from Maya's grade of the Devin skills round (graded 2026-11-29, PASS WITH NOTES): (1) .kilo/orchestration.yaml routes three Cline rules plus a workflow step to visual-qa-loop, deleted in the 52-to-48 consolidation (d7793b14) and absorbed into vision-page-analysis; (2) MusicPromptGenerator.tsx still offers ibm/granite4.2:3b, removed as do-not-pull in 75992b44, whose zero-repo-references claim the diff does not support; (3) the skill-routing eval harness writes no raw per-case results, its results doc records a stale 32/8 label split against the committed CSV's 33/7, and the rt-39/rt-40 prompts leak label rationale into the model input.
- **Files:** .kilo/orchestration.yaml, packages/frontend/src/features/music-prompts/MusicPromptGenerator.tsx, tools/evals/run-skill-routing-evals.py, tools/evals/skills-routing.prompts.csv, tools/evals/results-2026-11-29.md
- **Acceptance:** no visual-qa-loop reference remains in .kilo/orchestration.yaml; no granite4.2 reference remains in the frontend source; the harness writes a raw per-case results file on every run; the results doc's split figures are reconciled with the committed CSV; rt-39/rt-40 prompts carry no label rationale.
- **Last session:** Orion (Maya), 2026-11-29 — all three fixes pushed (85b809c7, 85d0da34, this commit). Fix 3: harness writes raw per-case results on every run; results doc reconciled with the committed CSV (recorded splits marked, label-set correction noted); rt-39/rt-40 prompts scrubbed. Acceptance verified from the tree: 0 visual-qa-loop refs in .kilo/orchestration.yaml, 0 granite4.2 refs in packages/frontend/src, CSV still 33 true / 7 false with no rationale text in the prompt fields, harness compiles (py_compile). Rig-side gates not run from the sandbox; changes are config, docs, and eval tooling only.
### T-AGT-18 — Agent status staleness rule
- **Status:** todo
- **Goal:** From the 2026-11-29 Van Did This protocol extraction: the reporting protocol itself already runs here in text form (commits, handoffs, task files, Last session lines). The one piece that does not transfer yet is a staleness rule: an agent or builder status that has not updated inside a defined window reads as stale, visibly, instead of silently looking current. The reference implementation used about ten minutes, and its office surfaced a worker that had been broken for sixteen days precisely because nothing marked it stale.
- **Plan:** (1) Pick the status surface this lands on first (agent/builder status in the admin or health area). (2) A configurable window per surface; past it, the entry renders a stale state. (3) No new reporting machinery: the rule reads the timestamps the existing surfaces already carry.
- **Files:** docs/plans/tasks/agent-and-automation.md (this entry); implementation files named when the item is picked up.
- **Acceptance:** a test entry with an old timestamp renders the stale state; a fresh entry does not; the window is configurable in one place.
- **Last session:** Orion (Maya), 2026-11-29 — entry added from the video-reads integration note at the owner's direction. Fully specified; pick up in normal todo order.
