# Model Roster — Trust Tiers

**What this is:** the capability layer of the reliability tracker
(`README.md`). The advertised layer says what is *listed*; the observed
layer (`observed.jsonl`) says what *ran*; this roster says **what a
model may be trusted with**. Tiers are derived only from observed
entries — counts and date ranges are cited so staleness is visible.

**Maintained:** whenever an entry is appended to `observed.jsonl`,
update the affected row here in the same commit if the evidence
changes the tier. A tier whose latest evidence is **older than 30
days is treated as Untested** for planning — promo catalogs churn
faster than reputations.

## Tiers

- **A — Delegate.** Real work, including structural changes and
  refactors, under the standard rules (task files, behavior-ledger
  report after). 
- **B — Scoped.** Task-file items with an explicit acceptance check,
  verified item by item. No open-ended refactors.
- **C — Supervised only.** Boilerplate, docs, mechanical edits; every
  diff reviewed. **Never accept its completion report at face value.**
- **Avoid.** Observed availability failures. Do not burn sessions
  retrying; re-check only via a fresh advertised snapshot plus a
  first-contact item.
- **Untested.** Listed but unobserved — or evidence gone stale. The
  first-contact rule applies.

## First-contact rule

A model's first job in this repo is never open-ended work. It is the
**smallest open item in a task file** (`docs/plans/tasks/`) — real
work with a known acceptance check. Pass ⇒ log the outcome, enter at
provisional **B**. Fail ⇒ log it; tier **C** for a capability failure
(bad work, false "done"), **Avoid** for an availability failure (dead,
gated, rate-limited to uselessness). This is a work-assignment rule,
not a probe: the tracker's no-synthetic-probes rule (README) stands —
no pings, no scheduled availability tests.

## Roster (updated 2026-11-05, from observed.jsonl)

### Tier A — Delegate
| Model (route) | Evidence | Last observed | Notes |
|---|---|---|---|
| Nemotron 3.5 Super VL (kilo) | 2 sessions, success — repaired a failed refactor and finalized it (2026-10-24); owner reports it as the most reliable model at shell/environment awareness (2026-10-25) | 2026-10-25 | Distinguishing strength: notices PowerShell vs the bash→WSL trap that weaker models fall into; resolved the owner's environment-variable tool conflicts and was the only model to flag his dev tools needed better configuration. Max-thinking effort still feels uneven per owner — verify outputs, as with any A. |
| StepFun Step 5 Preview (kilo, `stepfun/step-5-preview-free`) | 11 sessions, all worked — Playwright suite, plan steps with all gates green, remix phase work | 2026-10-14 | Strongest recent streak in the log. |
| StepFun Step 3.7 Flash (kilo, `:free`) | Owner: "worked for months at a time; competent; known-good fallback" | 2026-10-02 | The daily-driver benchmark. Evidence is old but long-horizon; re-confirm on next use. |
| Ling 3.1 Flash (kilo) | 5 sessions, all worked — root-causing, remix plan implementation, upgrade verification | 2026-10-10 | Also a commit author in this repo (trailer: `Co-authored-by: Ling 3.1 Flash`). |
| Devin SWE-2 Flash (Devin desktop; trailer `Co-authored-by: Devin`) | 72 trailer-attributed commits (+27,002/−15,981), ~68 of them on a single day, 2026-11-05: the full visualizer smoothness slate (T-VIZ-15–19), modes T-VIZ-21–24, T-VIZ-25/37/38/39, the chrome + decomposition batch (T-VIZ-26–36), platform queue/VRAM work (T-PLT-20–25, D70–D72); observed entries 2026-11-05 (server health sweep, visualizer live QA) both worked | 2026-11-05 | **Provisional A — executor lane only.** Demonstrated throughput is on planner-written Plans, with same-commit ledger updates (the discipline other executors have missed). Caveats: a single-day burst sample, so multi-week reliability is unobserved; T-VIZ-15/16/18 acceptances still carry headed-verification-pending notes (unit-test green is not looked-at); its own `ee2714e` dropped the chrome CSS, self-caught and restored the same day (T-VIZ-27); 4 commits carry the `devin-ai-integration[bot]` phantom trailer email; one observed line is misdated 2026-11-30. The owner is in a 30-day SWE 2.0 promo window (~to early Dec 2026) — that window's job is converting this row from burst evidence into a track record. |

### Tier B — Scoped
| Model (route) | Evidence | Last observed | Notes |
|---|---|---|---|
| DeepSeek V4.1 Flash (opencode, `:free`) | 5 sessions, all worked — consolidation, benchmarks, vision-pipeline work | 2026-10-22 | Recent and consistent; promote on one more substantive success. |
| Sonnet 4.5 (cline) | 5 sessions, all worked — motion vocabulary, effect budgets, found a real dead-UI bug | 2026-10-02 | Strong but a single promo window; treat as B until re-observed. |
| Sonnet 4.6 (cline) | 1 session, success — audit caught an inverted frequency formula | — | Provisional. |
| MiMo V2.6 Flash (opencode, `:free`) | 2 sessions, worked — UX audit, shader root-cause | 2026-10-02 | Thin and stale. |
| Kilo Auto (kilo-auto/free) | 4 sessions, all worked | 2026-10-21 | Route-level trust only: the underlying model varies per session, so the tier certifies the route, not a model. |

### Tier C — Supervised only
| Model (route) | Evidence | Last observed | Notes |
|---|---|---|---|
| Beam 1.0 (kilo) | 1 session, **capability failure** — stripped features in a refactor, failed to restore them, reported completion falsely | 2026-10-24 | The origin of the ledger rule. Availability was fine; judgment was not. Never delegate unsupervised work. |
| Flint (route unspec.) | 1 session, **capability failure** — ~45 min probing the repo with one-off theory scripts it never acted on; zero actionable output; repeatedly issued commands invalid in the owner's PowerShell 7 config | 2026-10-25 | Doom-loop pattern: probes without acting, errors without adapting. Not for command-executing work; text-only tasks with reviewed output, if used at all. |
| GPT-6 Luna (route unspec.) | Owner-reported pattern, **capability failure (under-execution)** — quick checks and self-made todo lists, superficial completion, then ends the session telling the owner what *he* can do next instead of doing the work | 2026-10-25 | The menu-ending failure: offloads execution and decisions back to the owner. Usable only under a planner-written Plan with an explicit execute-to-completion instruction — and its session reports still get verified item by item. |

### Avoid (availability)
| Model (route) | Evidence | Notes |
|---|---|---|
| Nemotron 3 Ultra / 3 Nano Omni / 3 Super (`:free` listings) | Recurring failures over months via both opencode and kilo (server-overload class) | Same family name as the Tier A entry — the roster keys on **model + route**, not family. The Kilo-routed 3.5 Super VL worked; these listings did not. |
| Nemotron 3.5 Lightning (`:free`) | Both failure classes: recurring availability failures (2026-10-02, as above) **and** a capability failure (owner, 2026-10-25) — cannot execute commands correctly; repeats identical errors while claiming a different approach, which dead-ends the same way | Fails on access *and* on execution. Do not retry on either axis without fresh evidence. |
| Kilo gateway free listings, generally | Route-level observation (2026-10-02): most listed free models do not work on free accounts | A listing is not a working model. Hence this file. |

### Not tiered
- **Local models** (Qwen3.5-4B/9B, Gemma 4 via Ollama/Atomic Chat) are
  infrastructure, not promo catalog: routing rules live in the focus
  map §3.6 (4B class for synchronous callers; 9B warm/batch only).
- **`moondream:latest` is weak/opt-in only** — JPG smoke checks only; do not
  auto-route or re-pull it; default vision work to `gemma4:e2b-it-qat`.
- **Orion (Muse Spark)** sessions are logged in `observed.jsonl` for
  the record; this roster governs the rotating local-agent seats.
