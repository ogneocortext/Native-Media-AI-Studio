---
tags:
  - performance
  - hardware-8gb
  - cuda
aliases:
  - React Vite 8 performance
  - FastAPI SQLite performance
  - React Compiler
cssclasses:
  - performance-guide
date: 2026-11-28
type: concept
---

> [!info] Purpose
> Performance Optimization Guide, November 2026: the record of this stack's performance pass, what was tuned, where the values live, and why they are what they are. Two changes shipped 2026-11-28 in commit 4486e758: SQLite PRAGMA tuning in the backend and React Compiler enablement in the frontend. Both are configuration-level; neither required a schema change or a component rewrite. The code owns the values; this guide owns the reasoning, so the values are not re-litigated from scratch.

---

## 1. SQLite: the connection PRAGMA set

Every backend connection is created in one place, `packages/backend/app/core/connection.py`, and applies the `_PRAGMAS` tuple on open. `journal_mode=WAL` is deliberately *not* in the tuple: it is persistent and database-wide, so `init_db` establishes it once before any other connection exists (re-issuing it per connection can itself fail with "database is locked" while readers are active).

| PRAGMA | Value | Why |
|--------|-------|-----|
| `foreign_keys` | ON | Referential integrity is not optional |
| `busy_timeout` | 5000 | A writer waits 5 s for a lock instead of failing the request |
| `synchronous` | NORMAL | The standard WAL companion: crash-safe for the process without an fsync on every commit. This process commits a telemetry row every 30 s, so FULL's fsync cost buys nothing |
| `wal_autocheckpoint` | 1000 | Bounds the `-wal` file during runtime (~4 MB); the server runs for days between restarts |
| `temp_store` | MEMORY | Temporary tables and indices stay in RAM instead of a `-temp` file; pure win on a local server |
| `cache_size` | -64000 (~64 MB) | **Raised 2026-11-28 from -20000 (~20 MB).** Negative means KiB. 64 MB keeps the working set in memory and avoids disk reads for repeated queries on the same tables |
| `mmap_size` | 536870912 (512 MB) | **Raised 2026-11-28 from 256 MB.** Memory-mapped reads remove syscall overhead on sequential scans of the large tables (`log_events`, `gpu_telemetry`); on Windows with NVMe this is the cheap scan accelerator |
| `journal_size_limit` | 67108864 (64 MB) | Caps journal file growth to match the cache scale |

Short-lived connections also run `PRAGMA optimize` before close, per SQLite's own guidance, so the query planner's statistics stay current without a maintenance job.

**Tuning rule that produced these numbers:** the two raised values follow the November 2026 desktop guidance for machines with 8 GB+ RAM, and this machine has 32 GB of system RAM; the cost is a few hundred MB of address space and page cache, the benefit lands on the log-analytics and telemetry scans that read the biggest tables in the database. If the working set outgrows the cache, raise `cache_size` again rather than reaching for a different database; the store is single-machine by design.

## 2. Frontend: React Compiler on Vite 8 / Rolldown

React Compiler 1.0 is enabled in `packages/frontend/vite.config.ts` through the Rolldown babel bridge, in three moving parts:

```ts
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import rolldownBabel from "@rolldown/plugin-babel";

// in the plugin chain, before react():
rolldownBabel({
  include: /\.[jt]sx?$/,
  presets: [reactCompilerPreset()],
}),
```

Dependencies (`@rolldown/plugin-babel`, `babel-plugin-react-compiler`) are pinned through the pnpm catalog in `packages/frontend/package.json`.

**What it does:** the compiler analyzes components and hooks at build time and inserts fine-grained memoization automatically, so re-renders skip work whose inputs have not changed. Code that follows the Rules of React gets the optimization without hand-written `useMemo` / `useCallback` / `React.memo` wrappers; code that violates the rules is bailed out on (left uncompiled) rather than broken.

**Working rules that follow from it:**

- Do not hand-memoize new components by default. Write plain components, let the compiler cache, and reach for a manual wrapper only with a measured reason.
- A component that mysteriously does not optimize is usually a rules violation the compiler refused to touch; fix the violation instead of wrapping it.
- The babel pass runs over every `.ts` / `.tsx` file, so build time is the cost; render time is where it pays back. Judge it on the app, not on the build clock.

## 3. Standing rules for the next performance pass

1. **Measure before naming a defect** (the repo rule, AGENTS.md): a slow path is a hypothesis until a profile, a query plan, or a timing names the cost. Two of this guide's three sections exist because someone measured first.
2. **One change at a time, with before/after numbers.** The PRAGMA raise and the compiler landed in one commit but are independently reversible; keep that property.
3. **Values live in code, with their reasoning in the comments beside them.** This guide points at the code; if the two ever disagree, the code is what runs, and the guide gets corrected.
4. **Configuration before architecture.** Both November changes were settings, not rewrites, and both were the right size for the measured problem. Exhaust the settings layer before proposing a structural one.

## Related

- [[comfyui-pascal-gpu-performance-guide-november-2026|comfyui-pascal-gpu-performance-guide-november-2026]] :see-also
- [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] :see-also
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] :see-also
- [[cuda-pytorch-directx-upgrades-2026|cuda-pytorch-directx-upgrades-2026]] :see-also
- [[hardware-benchmark-harness|hardware-benchmark-harness]] :implements
