---
tags:
  - technical
  - documentation
aliases:
  - Agent Troubleshooting
  - Troubleshooting for Agents
  - Common Agent Issues
cssclasses:
  - technical-guide
date: 2026-12-01
type: concept
---

# Troubleshooting for AI Agents

> **Purpose:** Common issues AI agents encounter when working in this repo, with measured causes and quick fixes. Read this before assuming something is broken — three "confirmed bug" claims in the 2026-10 quality pass were overturned by measurement.

---

## 1. Ollama Not Running

### Symptom
`test_ollama_live.py` fails or embedding/search degrades to BM25-only.

### Cause
Ollama (`http://127.0.0.1:11434`) is not running.

### Fix
```powershell
# Check if Ollama is running
curl -s http://127.0.0.1:11434/api/version

# If not running, start it (Ollama service should auto-start; if not):
ollama serve
```

> **Note:** `test_ollama_live.py` skips automatically when Ollama is unreachable. Set `NMA_OLLAMA_TESTS=1` to force it (requires a running server).

---

## 2. Backend Won't Start / Port Occupied

### Symptom
`manage-servers.ps1` reports `Backend: STOPPED` yet port 8004 is occupied; starting fails forever.

### Cause
Stale uvicorn `--reload` children or orphaned listener processes.

### Fix
```powershell
# 1. Map listeners to processes
scripts\check-ports.ps1

# 2. Kill stale processes on the port
# Then restart: scripts\start-services.ps1 -Services backend
```

> **Rule:** Do not force-kill a responding server. The backend detects a healthy instance on the resolved port and exits instead of spawning a duplicate.

---

## 2.5. ComfyUI Port Conflict (8188)

### Symptom
Backend health check reports ComfyUI as offline, but port 8188 is occupied by a process that isn't ComfyUI — or ComfyUI responds slowly/incorrectly.

### Cause
A stale or orphaned Python process (not the legitimate ComfyUI instance) is listening on port 8188, or the backend's ComfyUI adapter URL doesn't match the running ComfyUI port.

### Fix
```powershell
# 1. Map listeners to processes on port 8188
scripts\check-ports.ps1

# 2. Check ComfyUI health directly
curl -s http://127.0.0.1:8188/system_stats

# 3. Check backend's ComfyUI adapter status
curl -s http://127.0.0.1:8004/api/health

# 4. If an orphaned python process owns 8188, stop that specific PID only
# Do NOT kill the legitimate ComfyUI process (python.exe main.py --port 8188 ...)
```

> **Expected healthy state:** Port 8188 is owned by `Python311\python.exe main.py --port 8188 --vram-headroom 2 ...` and `GET /system_stats` returns valid ComfyUI data. The backend `/api/health` should report the ComfyUI adapter as `online` with a response time under ~2 s.

---

## 3. Python Interpreter: `C:\Python314` Fails Tests

### Symptom
`python` resolves to `C:\Python314\python.exe` (3.14.10). It passes `ruff` and `pytest --version` but **fails the backend test suite** with `PermissionError [WinError 5]` on temp cleanup.

### Cause
Python 3.14's temp cleanup cannot remove `pytest-current`.

### Fix
Use `D:\py-envs\nma-studio-cuda\Scripts\python.exe` (3.11.9, `nma-studio-cuda` venv).

```powershell
# Check which Python you're using
where python

# Run gates through the runner (it probes and caches the correct interpreter)
python tools/run-gates.py --only pytest
```

> `tools/run-gates.py` resolves its own tools — nothing is hardcoded to one machine's layout.

---

## 4. Node Version: fnm Default

### Symptom
`node` resolves to an fnm alias (e.g., v24.20.0) instead of the project-pinned v26.14.0.

### Fix
```powershell
fnm list
fnm default v26.14.0
node --version  # should report v26.14.0
```

> The project pins v26.14.0. Do not hardcode a Node version — check `fnm list` if unsure.

---

## 5. PowerShell 5.1 vs 7

### Symptom
Scripts fail with parser errors, or `python` resolves to the wrong interpreter.

### Cause
`powershell.exe` (5.1) is retired. The agent shell is `pwsh` 7.6.6. A session that predates the config change may still be 5.1.

### Fix
```powershell
$PSVersionTable.PSVersion.Major  # must be 7+
```

- Use `pwsh`, not `powershell`
- For scripts with newlines, backticks, `$`, or mixed quotes: write to a file and execute — never inline (enforced by `tools/hooks/check-exec-command.py`)
- Project scripts need PowerShell 7.6+

---

## 6. Pre-Commit Hook Failures

### Nesting Violation (`report-nesting.py`)
**Symptom:** Indentation violation (e.g., 3→4 space) in a function body.
**Fix:** Fix the indentation. Do not bypass with `--no-verify` unless the violation is pre-existing and unrelated to your change.
**Example:** `diagnostics/resources.py::get_gpu_snapshot` had a pre-existing nesting violation — not touched by recent changes.

### Banned Characters (`check-banned-chars.py`)
**Symptom:** Control characters, smart quotes, mojibake, or invisible format characters in tracked text.
**Root cause:** PowerShell expandable strings (`"..."` or `@"..."@`) eat backtick escapes — `` `a ``→BEL, `` `b ``→BS, `` `t ``→TAB, etc.
**Fix:** Write file content through the write/edit tools, Python, or single-quoted here-strings (`@'...'@`) — never `"..."` or `@"..."@`.

### Line Endings (`check-line-endings.py`)
**Symptom:** A tracked text file's dominant line-ending style differs from HEAD (LF→CRLF or CRLF→LF).
**Fix:** Use `tools/_ioutil.write_text_like(path, text)` — it detects the file's dominant style and writes bytes directly. Never call `Path.write_text()` on a tracked file on Windows.

### Knowledge Tags (`validate-knowledge-tags.py`)
**Symptom:** KB frontmatter wrong (primary tag not first, missing fields), or tracker/index count sync broken.
**Fix:** Use `kb-add.py` to create articles — never hand-roll frontmatter. Run `validate-knowledge-tags.py --fix` for CRLF→LF fixes.

---

## 7. ComfyUI Queue Backlog

### Symptom
`timed out after 300s` in ComfyUI logs, deep queue.

### Cause
Waiters raising on timeout and **leaving the prompt running inside ComfyUI** — every failure lengthens the queue for the next job, including its own retry.

### Fix
```bash
python tools/comfyui-queue-report.py
```
- Reports duration min/median/max from `/history`, live queue depth, and whether pending ids appear in our logs
- Any exit that is not success must call `_cu.cancel_prompt`
- `DELETE /queue` returns 405 on this build; cancel is `GET /queue` then `POST /queue {"delete":[id]}`

> **Measured:** A deep ComfyUI queue plus timeout looks exactly like "ComfyUI is broken" — it was not. Measure before concluding.

---

## 8. VRAM / OOM on GTX 1070 Ti (8GB Pascal)

### Symptom
CUDA out of memory, model load fails.

### Key Limits
- `gemma4:e2b` + `qwen3.5:4b` = 10.8 GB → OOM
- 7B Q4_K_M ≈ 4.5 GB, 9B Q4_K_M ≈ 5.7 GB (tight)
- 4B Q8 ≈ near-lossless, safe
- FP16 at 1/64th FP32 throughput on Pascal; no BF16/FP8

### Fix
- `ollama stop <model>` when done with heavy models
- Set `OLLAMA_KEEP_ALIVE=5m`
- Watch `nvidia-smi` before loading anything over ~2 GB
- One heavy model at a time

---

## 9. Flaky Test: Ollama Health Check Under Load

### Symptom
`test_ollama_live.py::test_health_check_true_against_live_server` fails when run in the full suite but passes individually.

### Cause
Ollama temporarily busy under concurrent load (model loading takes ~52 s cold, 0.7 s warm).

### Fix
Not a code bug. Re-run the test individually. If it fails in CI, retry — Ollama needs time to warm up between model loads.

---

## 10. Empty Frontend Public Directories

### Symptom
`public/fonts`, `public/styles`, `public/scripts`, `public/output` exist on disk but are untracked.

### Fix
Add `.gitkeep` files so the directory structure is versioned even when empty at rest.

---

## 11. Playwright Browsers Re-Downloading

### Symptom
`pnpm exec playwright test` (or any agent/session) re-downloads Chromium (~120 MB) on every run, or `playwright install` keeps pulling old revisions.

### Cause
`@playwright/test` and `playwright` are on **different versions**, so each expects a different Chromium revision. Playwright downloads one revision per version, and old revisions accumulate under `%LOCALAPPDATA%\ms-playwright\`. Every agent/session that resolves a different version re-downloads its own revision.

This repo had `@playwright/test` pinned to `1.64.0` and `playwright` to `1.65.0-alpha-2026-10-28` — neither matching the workspace catalog's `^1.65.1`. Four Chromium revisions (1234, 1248, 1254, 1255) were installed simultaneously.

### Fix
1. **Align both packages to the catalog.** In `packages/frontend/package.json`, both devDependencies must be `"catalog:"` (not different exact pins):
   ```json
   "@playwright/test": "catalog:",
   "playwright": "catalog:",
   ```
   This resolves both to `^1.65.1` (the workspace catalog).

2. **Regenerate the lockfile:**
   ```powershell
   pnpm install --lockfile-only
   pnpm install --frozen-lockfile
   ```

3. **Verify alignment:**
   ```powershell
   pnpm exec playwright --version   # should report 1.65.1
   ```

4. **Delete stale revisions** (keep only the one your Playwright version needs — 1.65.x uses Chromium revision 1255):
   ```powershell
   Get-ChildItem "$env:LOCALAPPDATA\ms-playwright" -Directory | Select-Object Name
   # Remove old revisions, e.g.:
   Remove-Item -Recurse -Force "$env:LOCALAPPDATA\ms-playwright\chromium-1234"
   ```
   If deletion fails with "access denied" or "used by another process", close Chrome/Chromium (including headless instances) and retry.

### Prevention
Never pin `@playwright/test` and `playwright` to different exact versions. Both should use `"catalog:"`. See [[playwright-e2e-2026]] §8.5 for the full version-alignment rule.

---

## Related

- [[agent-code-authoring-quick-reference-2026]] — Code-level patterns for writing backend/frontend code
- [[technical-reference]] — System architecture, API reference, service management
- [[backend-debugging-guide]] — Backend debugging patterns (port issues, ComfyUI, SSE)
- `gates-commit-push` — Commit/push protocol with Co-authored-by trailer (Kilo Code skill)

Co-authored-by: Kilo <kilo@native-media-ai.studio>
