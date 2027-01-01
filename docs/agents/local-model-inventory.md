# Local model inventory and management rules

Moved out of `AGENTS.md` on 2026-11-21. This table changes whenever a model is
pulled or pruned, so it is checked against `ollama list` by
`tools/validation/check-doc-facts.py` and kept here rather than in the file every agent
loads. Trust tiers - which model may be given which work - live separately in
`tools/model-reliability/roster.md`.

**Last verified: 2026-12-20** — Run `ollama list` before any model operation. Re-verified 2026-12-20 against Ollama 0.40.25: the table below matches the live server list exactly (12 local entries including `:latest` aliases, ~30 GB; plus three `:cloud` stubs — glm-5.3, glm-5.4, minimax-m3 — which are not local weights). 0.40.25 smoke-verified on this rig: embed dims (768 for both embedders), `/api/show` licenses/capabilities, `/api/embed` `dimensions` server-side truncation, and Pascal (sm_61) chat all intact; see the 0.40.23-0.40.25 notes in `packages/backend/app/core/ollama_client.py` and `packages/backend/app/adapters/ollama_adapter.py`.

### Currently Installed Local Models (Ollama)

| Model | Size | Purpose | Status | Verified |
|-------|------|---------|--------|----------|
| `gemma4:e2b-it-qat` | 4.3 GB | Vision (primary) | ✅ Installed | 2026-12-15 |
| `qwen3-vl:4b-instruct` | 3.3 GB | Vision (heavyweight QA) | ✅ Installed | 2026-12-15 |
| `moondream:latest` | 1.7 GB | Vision (weak; opt-in only) | ✅ Installed — weak; JPG smoke checks only; do not re-pull | 2026-12-15 |
| `nomic-embed-text:v1.5` | 274 MB | Embedding (primary) | ✅ Installed | 2026-11-08 |
| `nomic-embed-text:latest` | 274 MB | Embedding (latest) | ✅ Installed | 2026-11-08 |
| `embeddinggemma-2:270m` | 303 MB | Embedding (fallback) | ✅ Installed | 2026-11-08 |
| `llama3.1:8b` | 4.9 GB | Chat/Reasoning | ✅ Installed | 2026-11-08 |
| `qwen3.5:4b` | 3.4 GB | Chat/Reasoning | ✅ Installed | 2026-11-08 |
| `llama3.2:3b` | 2.0 GB | Chat (lightweight) | ✅ Installed | 2026-11-08 |
| `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0` | 4.7 GB | Chat/Reasoning (27B at Q1_0, extreme-quant GGUF; ~7.6 GB resident at 8K ctx) | ✅ Installed | 2026-11-21 |
| `bonsai-2:9b` | 3.2 GB | Chat/Reasoning/Vision (Prism ML ternary ~9B, arch qwen35; tools+thinking+vision, 256K ctx). Released Oct 15 2026 by PrismML under Apache 2.0; GGUF files 2.00 GB (PTQ1_0) / 2.42 GB (PQ2_0) / 2.56 GB (Q2_0), vision tower separate mmproj (0.62 GB Q8_0). Needs PrismML llama.cpp fork or upstream llama.cpp b11556+. Benchmark retention vs Qwen3.5-9B: 97.3% agentic/tools, 99.6% math, 99.6% instr-following, 100.1% coding, ~89-92.5% vision. | ✅ Installed | 2026-12-15 |
| `bonsai-2:4b` | 1.6 GB | Chat/Reasoning/Vision (Prism ML ternary ~4B; tools+thinking+vision, 256K ctx). Released Oct 15 2026 by PrismML under Apache 2.0; GGUF files 0.95 GB (PTQ1_0) / 1.15 GB (PQ2_0) / 1.21 GB (Q2_0), vision tower separate mmproj (0.37 GB Q8_0). Needs PrismML llama.cpp fork or upstream llama.cpp b11556+. Benchmark retention vs Qwen3.5-4B: 98.1% agentic/tools, 99.3% math, 100.0% instr-following, 100.1% coding, ~89-92.5% vision. | ✅ Installed | 2026-12-15 |

### ComfyUI Image Generation Models (on disk)

| Checkpoint | Size | Purpose | Verified |
|------------|------|---------|----------|
| `animagine-xl-4.0.safetensors` | 6.46 GB | SDXL anime image generation | 2026-12-15 |
| `Illustrious-XL-v2.0.safetensors` | 6.46 GB | SDXL anime image generation | 2026-12-15 |
| `v1-5-pruned-emaonly.safetensors` | 4.07 GB | SD1.5 AnimateDiff base only — prompt-drifts on general txt2img but generates | 2026-12-15 |
| `flux1-dev-Q4_0.gguf` | 6.79 GB | FLUX.1 Dev GGUF (UnetLoaderGGUF + DualCLIPLoaderGGUF + ae.safetensors) | 2026-12-15 |
| `flux1-schnell-Q4_0.gguf` | 6.77 GB | FLUX.1 Schnell GGUF (guidance-distilled, ~4 steps) | 2026-12-15 |
| `flux-2-klein-4b-Q4_K_M.gguf` | 2.60 GB | FLUX.2 Klein GGUF (UnetLoaderGGUF + CLIPLoader type=flux2 + EmptyFlux2LatentImage) | 2026-12-15 |
| `sd3.5_large_turbo-Q4_0.gguf` | 4.77 GB | SD3.5 Turbo GGUF (UnetLoaderGGUF + TripleCLIPLoaderGGUF + ModelSamplingSD3) | 2026-12-15 |
| `flux3-image-klein-intand-convrot.safetensors` | 5.83 GB | Flux3 Klein diffusion model (UNETLoader + CLIPLoader type=flux3 + flux2-vae) | 2026-12-15 |

All 8 image models verified live via `packages/backend/tests/test_comfyui_image_live.py`
(`@pytest.mark.integration`, excluded from the default gate). Each submitted a
minimal txt2img workflow through `ComfyUIAdapter._generate_image` and returned
a completed image. GGUF models use `UnetLoaderGGUF` with family-specific text
encoders and VAEs; Flux3 uses `UNETLoader` with `qwen3vl_4b_int8_convrot.safetensors`
(type "flux3") and `flux2-vae.safetensors`.

**Weak / opt-in only — do not re-pull or auto-route:**

- `moondream:latest` — weak vision model. It is retained only for low-VRAM JPG smoke checks. It returns empty `content` on PNG/WebP, is unfit for graded UI/layout/music-video QA, and must not be auto-routed or re-pulled. Default vision work to `gemma4:e2b-it-qat`.

**Evaluated and rejected — do NOT re-pull:**

- `ibm/granite4.2:3b` — removed 2026-11-29. Ran the skill-routing eval
  (`tools/evals/run-skill-routing-evals.py`, 40 cases): 80.0% vs
  llama3.1:8b's 87.5%. Signature: perfect negatives (8/8 NONE) but
  under-triggers on legitimate requests (8 misses). No pipeline, config,
  or skill references it; its only edge (tool calling) is unused. Cloud
  agents have re-pulled experimental models before — treat this row as a
  do-not-install flag.

**Cloud/Atomic Chat Models (not local):**
- `glm-5.3:cloud`, `muse-spark-open:cloud`, `minimax-m3.1-flash:cloud`, `beam:cloud`, `deepseek-v4.1-flash:cloud` — Atomic Chat cloud (remote, no local VRAM)
- `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` — Atomic Chat local GGUF (port 1337)

### ⛔ MANDATORY: Check Before Download Rules

**NEVER download a model without verifying first.** This is non-negotiable.

1. **Run `ollama list`** — Confirm the model isn't already installed
2. **Check `config/settings.json`** — Verify `embedding_model` and other configured models
3. **Check `tools/model-reliability/roster.md`** — Verify tier and route compatibility
4. **Check `tools/model-reliability/observed.jsonl`** — Recent evidence for the model/route
5. **Only if absent** — Proceed with download using verified URLs from this doc

**Violations observed:** Multiple agents downloaded `gemma4:e2b-it-qat`, `nomic-embed-text`, `dexed`, `surge-xt` despite being pre-installed. This wastes bandwidth, corrupts configs, and wastes tokens.

### Model Selection Criteria (Task-Based)

| Task Category | Primary Model | Fallback | Route | VRAM Budget |
|---------------|---------------|----------|-------|-------------|
| **Vision (primary)** | `gemma4:e2b-it-qat` (4.3 GB) | `qwen3.5:4b` (3.4 GB) | Local/Ollama | ~4.5 GB |
| **Vision (lightweight/opt-in)** | `moondream:latest` (1.7 GB) — weak; JPG smoke checks only; never auto-routed | — | Local/Ollama | ~2 GB |
| **Embedding (primary)** | `nomic-embed-text:v1.5` (274 MB) | `embeddinggemma-2:270m` | Local/Ollama | ~0.5 GB |
| **Chat/Reasoning (heavy)** | `llama3.1:8b` (4.9 GB) | `qwen3.5:4b` (3.4 GB) | Local/Ollama | ~5 GB |
| **Chat/Reasoning (light)** | `qwen3.5:4b` (3.4 GB) | `llama3.2:3b` (2.0 GB) | Local/Ollama | ~3.5 GB |
| **Chat/Reasoning (router/best local)** | `bonsai-2:9b` (3.2 GB) | `llama3.1:8b` (4.9 GB) | Local/Ollama | ~4 GB |
| **Embedding (fallback)** | `embeddinggemma-2:270m` (303 MB) | `nomic-embed-text:latest` | Local/Ollama | ~0.5 GB |
| **Vision (lightweight/alt)** | `moondream:latest` (1.7 GB) — weak; opt-in only, never auto-routed; do not re-pull | — | Local/Ollama | ~2 GB |
| **Image generation (ComfyUI)** | `animagine-xl-4.0.safetensors` / `Illustrious-XL-v2.0.safetensors` | — | Local/ComfyUI | ~6.5 GB per checkpoint |
| **Chat (Atomic Chat)** | `unsloth/Qwen3_5-4B-GGUF` | — | Atomic Chat (port 1337) | CPU/GPU |

**Route Selection Rules:**
- **Local/Ollama** — Default for all local models (ports 11434)
- **Atomic Chat (port 1337)** — Only for `unsloth/Qwen3_5-4B-GGUF` GGUF
- **Cloud routes** — Only for cloud models explicitly listed (`glm-5.3:cloud`, etc.)

### Resource Management Rules (Critical for 8GB VRAM / System RAM)

**Hardware Constraints:**
- **GPU:** GTX 1070 Ti (8 GB VRAM, Pascal sm_61)
- **System RAM:** Monitor closely — **98% = crash threshold**
- **CPU:** 80% sustained = thermal throttle risk

**Process Management Rules:**
1. **One heavy model at a time** — Unload before loading another >2 GB model
2. **Ollama keep-alive** — Set `OLLAMA_KEEP_ALIVE=5m` to avoid repeated loads
3. **Monitor before load** — Run `nvidia-smi` and check system RAM before loading >2 GB models
4. **Unload explicitly** — `ollama stop <model>` when done with heavy models
5. **Sequential processing** — Never run multiple heavy models simultaneously

**VRAM Budget per Operation:**
| Operation | Max VRAM | Action if Exceeded |
|-----------|----------|-------------------|
| Vision (gemma4:e2b) | ~4.5 GB | Stop, unload others |
| Chat 8B (llama3.1:8b) | ~5 GB | Use qwen3.5:4b instead |
| Embedding | <1 GB | Safe to run with others |
| Embedding + Vision | ~5.5 GB | Sequential only |

**Process Loading/Unloading Protocol:**
```powershell
# Before loading heavy model
nvidia-smi  # Check VRAM
ollama stop <other_heavy_model>  # Free VRAM
ollama run gemma4:e2b-it-qat  # Load

# After done
ollama stop gemma4:e2b-it-qat  # Explicit unload
```

**Ollama Config for Stability:**
```yaml
# In Ollama config or env vars
OLLAMA_KEEP_ALIVE=5m
OLLAMA_MAX_LOADED_MODELS=1
OLLAMA_FLASH_ATTENTION=1
```

### Model Tier Enforcement (from tools/model-reliability/roster.md)

| Tier | Models | Usage Rule |
|------|--------|------------|
| **A — Delegate** | Nemotron 3.5 Super VL (kilo), StepFun Step 5, Ling 3.1 Flash, Devin | Real work, structural changes, refactors |
| **B — Scoped** | DeepSeek V4.1 Flash, Sonnet 4.5/4.6, MiMo V2.6, Kilo Auto | Task-file items with explicit acceptance check |
| **C — Supervised** | Beam 1.0, Flint, GPT-6 Luna | Boilerplate/docs only, every diff reviewed |
| **Avoid** | Nemotron 3 Ultra/Nano/Super, Nemotron 3.5 Lightning, Kilo free listings | Do not use |

**Route-specific trust** (from roster): Same model on different routes = different tier. Kilo-routed Nemotron 3.5 Super VL = Tier A; free listings = Avoid.

### First-Contact Rule (from roster.md)

**Every new model's first job = smallest open task file item with known acceptance check.**
- Pass → Log outcome, provisional Tier B
- Fail (capability) → Tier C
- Fail (availability) → Tier Avoid

### Agent Onboarding Protocol (for model rotation)

When a new agent/model joins:
1. **Run `ollama list`** — Verify local inventory
2. **Check roster.md** — Confirm tier for assigned route
3. **Run first-contact task** — Smallest open task file item
4. **Log outcome** in `tools/model-reliability/observed.jsonl`
5. **Update roster.md** if tier changes

### Quick Reference: Which Model for What

| Need | Command |
|------|---------|
| Vision analysis (primary) | `ollama run gemma4:e2b-it-qat` |
| Quick vision (low VRAM) | `ollama run moondream:latest` |
| Embeddings (primary) | `ollama run nomic-embed-text:v1.5` |
| Chat/Reasoning (complex) | `ollama run llama3.1:8b` |
| Chat/Reasoning (fast) | `ollama run qwen3.5:4b` |
| Embeddings (fallback) | `ollama run embeddinggemma-2:270m` |
| Quick chat (low VRAM) | `ollama run llama3.2:3b` |
| Best local router/reasoner | `ollama run bonsai-2:9b` |
| Atomic Chat | `atomic-chat` (port 1337) |

### Services

- Start: `scripts\start-services.ps1` (backend + frontend, dynamic ports → `config/ports.json`).
- Status: `scripts\manage-servers.ps1 -Action status`
- Interactive: `scripts\start-studio.ps1`
- Ports: `scripts\check-ports.ps1`

Atomic Chat starts automatically with `start-services -Services all` (it's in the default service list). It runs on port 1337 (`atomic_chat_url` in `config/ports.json`) and serves your unsloth Qwen GGUF model (`unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M`). Ollama runs separately on port 11434. The backend chat endpoint routes through Atomic Chat when `atomic_chat_enabled` is true, falling back to Ollama on error.

### Critical Notes

- **moondream:latest vision limitation** — returns empty `content` (done=True,
  done_reason="stop") on PNG and WebP image inputs via `/api/chat`; JPG works.
  Confirmed 2026-12-15 via `test_ollama_vision_live.py`. Do not auto-route
  moondream for general vision work; opt-in smoke checks only on JPG inputs.
  See `docs/knowledge-library/ai/vision-model-reliability-2026.md` §7.

- **Never commit/hand-edit** compiled `vite.config.js` / `vite.config.d.ts` in `packages/frontend/` — it shadows `vite.config.ts`.

- **Installation policy:** AI models must only install applications the user has explicitly requested. Before any download or install, first check what is already installed on this machine (e.g. Atomic Chat, Ollama, Unity, ComfyUI, Blender, Remotion). Do not re-download, re-install, or suggest alternatives to software the user maintains themselves. Atomic Chat is already installed and self-maintained — do not download `Atomic.Chat_2.1.2_x64-setup.exe` or any other installer without an explicit user request.
