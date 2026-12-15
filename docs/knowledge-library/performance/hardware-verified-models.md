---
tags:
  - performance
  - hardware-8gb
aliases:
  - Hardware Verified Models
  - Model Inventory
  - 8GB VRAM Models
cssclasses:
  - performance-guide
date: 2026-12-15
type: entity
---

# Hardware-Vetted Model Inventory & Expansion Guide

> **Last Updated:** 2026-11-12
> **Status:** Active reference for model selection, quantization, and AnimateDiff expansion on the local workstation
> **Hardware baseline:** GTX 1070 Ti 8 GB VRAM / Ryzen 5 5500 / 32 GB RAM / Windows 11
> **Repo-local model inventories:** [[stable-diffusion-local-models-2026]]:see-also (4.75 GB), [[tools-checkpoints-models-2026]]:see-also (13.8 GB), [[runtime-models-2026]]:see-also (0.09 GB)
>
> [!warning] Model-roster correction (2026-11-29)
> Several Ollama models audited below were since pruned or removed:
> `qwen3.5:9b`, `ornith-1.5:9b`, `deepseek-r1:7b`, the `qwen3-vl`
> family (except `qwen3-vl:4b-instruct`, re-pulled 2026-11-23), and
> `minicpm-v:*` (2026-10-22, D46/D47); `ibm/granite4.2:3b` removed
> 2026-11-29. Added since: `bonsai-2:9b`/`:4b` (Prism ML ternary —
> a ~9B in 3.2 GB, 97.5% routing eval), `llama3.1:8b`, `moondream`.
> The quantization findings still apply to the blobs that existed;
> for what is installed NOW see `docs/agents/local-model-inventory.md`.

---

## 1. Ollama Model Quantization Audit

### 1.1 Finding: Local 9B models are NOT quantized

| Model               | Size   | Format                                              | Quantized? |
| ------------------- | ------ | --------------------------------------------------- | ---------- |
| `qwen3.5:9b`        | 6.6 GB | Full precision (fp16/bf16 blobs)                    | ❌ No      |
| `ornith-1.5:9b`     | 6.6 GB | Full precision (fp16/bf16 blobs)                    | ❌ No      |
| `deepseek-r1:7b`    | 4.7 GB | Full precision                                      | ❌ No      |
| `qwen3.5:4b`        | 3.4 GB | Full precision                                      | ❌ No      |
| `gemma4:e2b-it-qat` | 4.3 GB | QAT-trained, but stored as full precision in Ollama | Partial    |
| `qwen3-vl:4b`       | 3.3 GB | Full precision                                      | ❌ No      |
| `qwen3-vl:2b`       | 1.9 GB | Full precision                                      | ❌ No      |
| `llama3.2:3b`       | 2.0 GB | Full precision                                      | ❌ No      |

**Evidence:** `ollama show <model> --modelfile` reveals single `FROM` blob paths under `D:\AI\Models\Ollama\.ollama\models\blobs\` with no GGUF quantization suffix. The 9B models each occupy ~6.6 GB, confirming they are unquantized fp16 weights.

### 1.2 VRAM impact on 8 GB GPU

| Model class | Typical VRAM usage | Verdict                                            |
| ----------- | ------------------ | -------------------------------------------------- |
| 2B–3B       | ~1.9–2.5 GB        | ✅ Safe                                            |
| 4B          | ~3.3–3.4 GB        | ✅ Good                                            |
| 7B          | ~4.7 GB            | ⚠️ Tight but runnable                              |
| 9B          | ~6.6 GB            | ❌ Poor fit; will OOM under moderate KV-cache load |

### 1.3 Recommendations

- **Primary coding model:** `qwen3.5:4b` — best speed/quality balance, fits with headroom.
- **Vision tasks:** `qwen3-vl:2b` or `qwen3-vl:4b` — both fit comfortably.
- **Avoid for routine use:** 9B models in current Ollama format. If 9B quality is needed, convert to **GGUF Q4_K_S / Q5_K_S** via llama.cpp; this reduces size to ~3.5–4.5 GB and makes them 8 GB VRAM–friendly.
- **QAT models:** `gemma4:e2b-it-qat` is quantized-aware trained but still served as full precision by Ollama; no runtime quantization benefit until converted to GGUF.

---

## 2. AnimateDiff Expansion — Motion LoRAs

### 2.1 What was installed

**Location:** `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\custom_nodes\ComfyUI-AnimateDiff-Evolved\motion_lora\`

**8 official camera-motion LoRAs** from the AnimateDiff team (guoyww), each ~73.9 MB:

| File                                | Camera Motion                 | Typical Use                |
| ----------------------------------- | ----------------------------- | -------------------------- |
| `v2_lora_ZoomIn.ckpt`               | Gradual zoom into center      | Focus pull, detail reveal  |
| `v2_lora_ZoomOut.ckpt`              | Gradual zoom away             | Establishing shot, context |
| `v2_lora_PanLeft.ckpt`              | Horizontal pan left           | Scene reveal left-to-right |
| `v2_lora_PanRight.ckpt`             | Horizontal pan right          | Scene reveal right-to-left |
| `v2_lora_TiltUp.ckpt`               | Vertical tilt up              | Reveal height, sky         |
| `v2_lora_TiltDown.ckpt`             | Vertical tilt down            | Reveal ground, subject     |
| `v2_lora_RollingClockwise.ckpt`     | Barrel roll clockwise         | Dynamic action, spiral     |
| `v2_lora_RollingAnticlockwise.ckpt` | Barrel roll counter-clockwise | Dynamic action, spiral     |

**Source:** HuggingFace `guoyww/animatediff` + CivitAI mirror  
**Compatibility:** Designed for **AnimateDiff v2 motion module** (`mm_sd_v15_v2.ckpt`). They may have reduced effect on v3 but are still usable.  
**Weight recommendation:** 0.7–1.0 in the AnimateDiff motion-LoRA slot.

### 2.2 How to use in ComfyUI

1. Ensure motion LoRAs are in one of:
   - `ComfyUI/custom_nodes/ComfyUI-AnimateDiff-Evolved/motion_lora/`
   - `ComfyUI/models/animatediff_motion_lora/`
2. In the **AnimateDiff Loader** node, set `motion_lora` to the desired LoRA filename.
3. Adjust `motion_lora_strength` (0.7–1.0 is a good starting range).
4. Use **mm_sd_v15_v2.ckpt** as the motion model for best LoRA compatibility, or experiment with v3.

### 2.3 VRAM impact

Motion LoRAs are tiny (~74 MB each) and load into the motion-module parameter space. They add **negligible VRAM overhead** on top of SD 1.5 + AnimateDiff.

---

## 3. ControlNet Options for AnimateDiff

### 3.1 Available ControlNet families

| ControlNet variant                                        | Size (fp32)  | Size (fp16) | Size (LoRA) | 8 GB VRAM fit with AnimateDiff?                |
| --------------------------------------------------------- | ------------ | ----------- | ----------- | ---------------------------------------------- |
| Official SD1.5 ControlNet 1.1 (canny/depth/openpose/etc.) | 1.45 GB each | 723 MB each | 136 MB each | ❌ fp32 too heavy; ⚠️ fp16 tight; ✅ LoRA safe |
| ControlNet++ (better alignment)                           | ~1.5 GB      | ~750 MB     | N/A         | ❌ Too heavy                                   |
| T2I-Adapters (lightweight conditioning)                   | Varies       | Varies      | Small       | ✅ Usually safe                                |

### 3.2 Recommended ControlNet strategy for 8 GB VRAM

**Current AnimateDiff base load:** SD 1.5 (~2 GB) + motion module (~1 GB) + VAE + UNet cache ≈ **4–5 GB**.

**Headroom remaining:** ~3–4 GB.

**Safe choices:**

- **ControlNet LoRA variants** (~136 MB each) — can fit one or two alongside AnimateDiff.
- **T2I-Adapters** — lightweight conditioning layers; some are <200 MB.

**Risky choices:**

- Full fp16 ControlNet models (~723 MB each) — may OOM when combined with AnimateDiff + SD 1.5.
- Full fp32 ControlNet models (~1.45 GB each) — will OOM.

### 3.3 Recommended ControlNet models to install (if needed)

For structure/pose guidance on AnimateDiff clips:

- **ControlNet LoRA - Canny** (`comfyanonymous/ControlNet-v1-1_fp16_safetensors` LoRA subset, ~136 MB)
- **ControlNet LoRA - OpenPose** (~136 MB)
- **ControlNet LoRA - Depth** (~136 MB)

**Installation path:** `ComfyUI/models/ControlNet/`

**Usage note:** ControlNet in AnimateDiff is typically applied per-frame or via the adapter nodes in AnimateDiff-Evolved (`nodes_conditioning.py`). Stacking multiple ControlNets is possible but increases VRAM usage linearly.

---

## 4. Hardware-Fit Summary

### 4.1 Confirmed specs

| Component | Spec               | Notes                     |
| --------- | ------------------ | ------------------------- |
| GPU       | NVIDIA GTX 1070 Ti | 8 GB GDDR5, driver 582.66 |
| VRAM free | ~6.34 GB           | At time of measurement    |
| CPU       | AMD Ryzen 5 5500   | 6C/12T                    |
| RAM       | 32 GB              | Ample for CPU-bound tasks |
| ComfyUI   | Not running        | `localhost:8188` refused  |

### 4.2 Safe-to-run model tiers

| Tier                           | Model examples                                               | VRAM estimate | Status                 |
| ------------------------------ | ------------------------------------------------------------ | ------------- | ---------------------- |
| **Tier 1 — Safe**              | 2B–3B LLMs, 4B VL, AnimateDiff SD1.5 + motion LoRA           | <4 GB         | ✅ Run now             |
| **Tier 2 — Workable**          | 4B LLMs, SD1.5 + AnimateDiff + 1× ControlNet LoRA            | 4–6 GB        | ✅ Run now             |
| **Tier 3 — Tight**             | 7B LLMs, SD1.5 + AnimateDiff + fp16 ControlNet               | 6–8 GB        | ⚠️ May OOM under load  |
| **Tier 4 — Infeasible (FP16)** | 9B LLMs unquantized, WAN 14B FP16, LTX 2.3 22B FP16, SDXL AnimateDiff | >8 GB         | ❌ Skip or quantize    |
| **Tier 4 — GGUF path**         | Wan 2.2 TI2V-5B GGUF Q4/Q5 + CPU T5 offload                  | ~6-8 GB       | ✅ Now feasible on 8GB |
| **Tier 3 — Extreme-quant GGUF** | 27B-class LLM at ~1-bit GGUF (Bonsai 27B Q1_0)             | ~7.6 GB resident at 8K ctx | ✅ Verified 2026-11-12 — see §8 |
| **Tier 2 — Workable**          | 4B LLMs, SD1.5 + AnimateDiff + 1× ControlNet LoRA, LTX-2B distilled (768×512, 9f) | 4–6 GB        | ✅ Run now             |

### 4.3 Recommended daily-driver stack

1. **LLM:** `qwen3.5:4b` for coding/reasoning; `qwen3-vl:2b` for vision.
2. **Video:** SD 1.5 + AnimateDiff v3 (`mm_sd15_v3.safetensors`) + motion LoRAs as needed; **LTX-2B distilled** (`ltxv-2b-0.9.8-distilled-fp8.safetensors`) for faster 768×512 video at ~4× Wan speed on 8GB.
3. **Control:** Start with **no ControlNet**; add one ControlNet LoRA only when specific structure guidance is required.
4. **Audio:** Demucs for stem separation (CPU-bound, 32 GB RAM is plenty).

---

## 5. What Was Installed This Session

| Asset                                | Location                                                        | Count   | Size         |
| ------------------------------------ | --------------------------------------------------------------- | ------- | ------------ |
| AnimateDiff motion LoRAs             | `ComfyUI\custom_nodes\ComfyUI-AnimateDiff-Evolved\motion_lora\` | 8 files | ~591 MB      |
| SD 1.5 checkpoint                    | `ComfyUI\models\checkpoints\`                                   | 1       | Pre-existing |
| AnimateDiff v2 motion module         | `ComfyUI\models\animatediff_models\mm_sd_v15_v2.ckpt`           | 1       | 1.7 GB       |
| AnimateDiff v3 motion module         | `ComfyUI\models\animatediff_models\mm_sd15_v3.safetensors`      | 1       | 798 MB       |
| ~~AnimateDiff stabilized motion module~~ | — not present on disk (`models\animatediff\` is empty)      | 0       | Removed 2026-11 |
| Wan 2.2 TI2V-5B GGUF (Q4_K_M)         | `ComfyUI\models\diffusion_models\Wan2.2-TI2V-5B-Q4_K_M.gguf`    | 1       | 3.2 GB       |
| Wan 2.2 VAE + umt5-xxl-fp8 encoder    | `ComfyUI\models\vae\`, `models\text_encoders\`                  | 2       | Pre-existing |
| ComfyUI-GGUF + WanVideoWrapper nodes | `ComfyUI\custom_nodes\`                                         | 2       | Installed    |
| LTX-2B distilled checkpoint          | `ComfyUI\models\diffusion_models\`                              | 1       | 4.46 GB      |
| LTX-2.3 video VAE (bf16)             | `ComfyUI\models\vae\`                                           | 1       | Pre-existing |
| LTX-2.3 text projection              | `ComfyUI\models\text_encoders\`                                 | 1       | Pre-existing |
| ComfyUI-LTX-Video custom node        | `ComfyUI\custom_nodes\ComfyUI-LTX-Video\`                       | 1       | Installed    |

---

## 6. Ornith 1.5 — Local Status & Tool-Calling Setup

**Local install:** `ornith-1.5:9b` is already present in Ollama (`6.6 GB`, unquantized fp16).  
**Benchmark result:** Failed with timeout/empty output after ~300 s on this hardware (`ollama-benchmarks.md`).  
**Verdict:** Not practical for interactive coding assistance on the current 8 GB GPU. Use only when converted to GGUF Q4_K_S/Q5_K_S via llama.cpp, or run on a 16+ GB GPU.

**If you want to wire it up later:**

1. **Local OpenAI-compatible endpoint** (Ollama already exposes this by default):
   - Base URL: `http://localhost:11434/v1`
   - Model id: `ornith-1.5:9b`
   - No API key required

2. **OpenCode provider registration** (`~/.config/opencode/opencode.json`):

   ```json
   {
     "provider": {
       "ornith": {
         "npm": "@ai-sdk/openai-compatible",
         "name": "Ornith (local)",
         "options": {
           "baseURL": "http://localhost:11434/v1",
           "apiKey": "EMPTY"
         },
         "models": { "ornith-ai/Ornith-1.5-9B": { "name": "Ornith-1.5-9B" } }
       }
     }
   }
   ```

3. **Proper tool-calling / reasoning parser** — requires vLLM or SGLang, not raw Ollama:

   ```bash
   vllm serve ornith-ai/Ornith-1.5-9B \
     --served-model-name Ornith-1.5-9B \
     --host 0.0.0.0 --port 8000 \
     --max-model-len 262144 \
     --gpu-memory-utilization 0.90 \
     --enable-auto-tool-choice \
     --tool-call-parser qwen3_xml \
     --reasoning-parser qwen3 \
     --trust-remote-code
   ```

   Then point OpenCode at `http://localhost:8000/v1` instead of Ollama.

4. **Quantized path for 8 GB VRAM** — use AtomicChat GGUF builds:
   - Repo: `AtomicChat/Ornith-1.5-9B-GGUF`
   - Pick `AD-Q5_K-Q4_K` (~6.4 GB on disk; fits 8 GB GPU with 8K context)
   - Run via `llama-server` with `--jinja -fa on -ngl 99 -c 8192`
   - Exposes OpenAI-compatible API on chosen port for OpenCode / Cline

5. **Vision:** Ornith 1.5 9B ships a vision encoder; download `mmproj-Ornith-1.5-9B-F16.gguf` and pass it alongside the model weights if you want multimodal input.

---

## 7. Next Steps

1. **Test motion LoRAs** end-to-end in the AnimateDiff-Evolved UI with `mm_sd_v15_v2.ckpt` for best compatibility.
2. **If ControlNet is needed**, download the LoRA variants (~136 MB each) rather than full models.
3. **If 9B-class LLM quality is required**, `bonsai-2:9b` (Prism ML ternary, 3.2 GB, installed 2026-11-29, 97.5% routing eval) already fills this slot — no GGUF conversion needed. `qwen3.5:9b`/`ornith-1.5:9b` were pruned 2026-10-22.
4. **Avoid FP16 video packs** — WAN 2.2 14B, LTX 2.3 22B, SDXL AnimateDiff require 12–24 GB VRAM and will not run on this hardware in FP16. **Wan 2.2 TI2V-5B GGUF** (Q4/Q5 + CPU T5 offload) is the exception: it fits 8GB and is the recommended quality upgrade path when you need realistic motion beyond AnimateDiff.

---

## 8. Bonsai 27B (Q1_0 GGUF) — Verified on the GTX 1070 Ti (2026-11-12)

**What it is:** PrismML's Bonsai 27B — a Qwen 3.6 27B compressed to ~1 bit/weight. Apache 2.0. Thinking + vision. Pulled via Ollama: `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0` (3.80 GB weights + ~931 MB vision projector). Ollama 0.40.16, context pinned at `num_ctx 8192` for all measurements.

**Measured on this hardware (GTX 1070 Ti 8 GB, Pascal):**

| Metric | Result |
| --- | --- |
| Eval rate | ~23 tok/s, stable across repeated runs (22.5–23.1) at 8K context |
| Prompt processing | 80–147 tok/s |
| Peak VRAM | 7,646 MiB of 8,192 — fits, but only ~550 MiB headroom; nothing else can share the card while the model is resident |
| Arithmetic verification | Exact against hand-computed expected values, including multi-step average computations with correct rounding (thinking trace self-corrected a 5th-decimal rounding mid-derivation) |
| Document summarization | Faithful — no invented facts on a structured payout-style document |

**Operating notes:**

- **Thinking-token tax:** the model reasons inline before answering; measured answers carried 1,100–3,300 eval tokens of reasoning for short final answers (5–10× answer length). At ~23 tok/s that is 1–2.5 minutes of wall time per question with thinking on. **Follow-up measured the same day (2026-11-12):** with `"think": false`, the same test set ran 2.1 s / 26.0 s / 3.5 s wall (37 / 590 / 58 eval tokens), at unchanged ~23–24 tok/s and zero correctness cost — both arithmetic tests exact, the document summary faithful. Recommendation: `think: false` is the default for Q&A and document work on this model; reserve thinking-on for genuinely hard multi-step problems.
- **Envelope update:** this result revises the working assumption behind §1/§4 — the practical ceiling on this card is not native 9B-class. An extremely-quantized 27B runs fully on-GPU at usable speed. The compression cost lands on general-knowledge depth (vendor's own figures), which this test did not measure; arithmetic and document fidelity are what is verified here.
- **Do not confuse with Bonsai 2** (ternary Qwen3.8-27B): its PQ2_0/PTQ1_0 files require PrismML's llama.cpp fork or xOllama; stock builds reject them or return gibberish on Q2_0.
- **Lane status:** capability verified; assignment is a separate decision. Speed and the thinking tax suit batch/offline reasoning (e.g., verification passes where arithmetic is the thing being checked), not interactive use. Ollama is localhost-bound, so any integration is rig-side only.

---

## 9. Bonsai 2 (9B / 4B) — Verified on the GTX 1070 Ti (2026-12-15)

**What it is:** PrismML's Ternary Bonsai 2 — ternary rebuilds of Qwen3.5-9B and
Qwen3.5-4B, Apache 2.0, installed via Ollama (`bonsai-2:9b`, `bonsai-2:4b`).
Ollama bundles language model + vision projector, so reported Ollama size
(3.2 GB / 1.6 GB) exceeds the language-only GGUF file size. Thinking capable.

**Measured on this hardware (GTX 1070 Ti 8 GB, Pascal):**
`/api/generate`, `think: false`, `num_ctx 8192`, 512-token generation cap,
peak VRAM via `nvidia-smi`, benchmark script at
`packages/backend/tests/bench_bonsai_perf.py`.

| Metric | bonsai-2:9b | bonsai-2:4b |
|--------|-------------|-------------|
| Peak VRAM | 5,056 MiB | 3,434 MiB |
| VRAM delta (cold load) | +3,924 MiB | +2,324 MiB |
| Short prompt (24 tok) processing | 82.4 tok/s | 181.3 tok/s |
| Short prompt eval | 31.6 tok/s | 49.5 tok/s |
| Short prompt wall (incl. cold load) | 18.8 s | 9.7 s |
| Long prompt (512 tok gen) eval | 32.2 tok/s | 50.2 tok/s |
| Long prompt overall | 31.7 tok/s | 49.4 tok/s |
| Long prompt wall | 16.2 s | 10.4 s |

**Interpretation:** Short-prompt wall time includes cold-load (model not
resident); long-prompt numbers better represent steady-state performance.
bonsai-2:4b is ~1.6x faster than bonsai-2:9b on generation and uses ~32% less
VRAM. Both fit comfortably on the 8 GB card with headroom for concurrent
workloads (e.g., ComfyUI offloaded first). bonsai-2:9b at ~5 GB peak VRAM
leaves ~3 GB headroom — consistent with the ~4 GB budget documented in
`docs/knowledge-library/technical/bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026.md`.

**Skill-routing eval** (2026-11-29, 40 cases): bonsai-2:9b 97.5%, bonsai-2:4b
87.5%. Vision test (2026-12-15): both 3/3 on PNG, WebP, JPG via
`test_ollama_vision_live.py`.

---

_Last updated: 2026-12-15_
