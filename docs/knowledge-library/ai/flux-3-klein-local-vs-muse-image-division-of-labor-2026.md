---
tags:
  - ai
  - platform-comfyui
  - research
aliases:
  - FLUX 3 Klein Local Guide
  - Klein vs Muse Image
cssclasses:
  - technical-guide
date: 2026-12-03
type: comparison
---

# FLUX 3 Image Klein (local) vs Muse Image (Meta API) — division of labor

> [!info] Purpose
> Research notes on the FLUX 3 Image Klein install that landed 2026-12-03,
> what the docs say about driving it well, and how it pairs with Meta's
> Muse Image for the studio's image work. Verified locally on the GTX
> 1070 Ti 8 GB; vendor facts cited at the bottom.

---

## 1. What is installed locally

| Piece | File | Location | Size |
|-------|------|----------|------|
| DiT (distilled) | `flux3-image-klein-int8-convrot.safetensors` | `ComfyUI/models/diffusion_models/` | 5.83 GB |
| Text encoder | `qwen3vl_4b_int8_convrot.safetensors` | `models/text_encoders/` | 4.86 GB |
| Prompt upsampler | `qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors` | `models/text_encoders/` | 6.72 GB |
| VAE | `flux2-vae.safetensors` | `models/vae/` | 0.34 GB |
| Workflows | `flux3_klein_int8_{t2i,i2i,mi2i}.json` | `ComfyUI/user/default/workflows/` | — |

All four weights are **NTFS hardlinks into `huggingface_cache/hub/`** —
zero duplicated disk. Source repo: `black-forest-labs/flux-3-image-klein-comfy`
(gated; terms accepted 2026-12-03). Weights also live in the HF cache, so a
cache wipe does not break ComfyUI (hardlink semantics keep the data alive
until both links are removed).

ComfyUI **0.47.0** — templates require ≥ 0.41.0. All nodes used are core
nodes (`UNETLoader`, `CLIPLoader` type `flux3`, `ModelSamplingFlux`,
`EmptyFlux2LatentImage`, `KSampler`, `VAEDecode`, `Flux3LayoutPrompt`,
`Set Reference Multi Latent`, `TextGenerate` for the upsampler). No custom
nodes needed.

## 2. Verified on this machine (GTX 1070 Ti, 8 GB)

- **768×768 t2i: WORKS** — 16 steps, euler/simple, cfg 1, ~3 min including
  cold model load. Output: `flux3_klein_test_768_00001_.png`.
- **1024×1024 t2i: OOM under GPU contention** — failed at KSampler with
  "need 0.1 GB, have 0.1 GB" while ~4.5 GB of VRAM was held by other
  processes (Ollama/desktop). int8 is BFL's ≤24 GB build, but the stack
  (DiT + Qwen3-VL encoder) wants nearly the whole card. Practical rule:
  **768×768 always; 1024 only when the GPU is otherwise idle** (or after
  closing GPU-heavy apps). If 1024 matters, restart ComfyUI with a lower
  `--vram-headroom` (currently 2) when nothing else is on the card.
- **Prompt upsampler doubles encoder cost.** The w4a8 upsampler is a second
  9B text model loaded on demand; the t2i template runs it by default.
  Turning `enable upsampler` off halves text-encoder VRAM pressure —
  relevant on 8 GB. It is ON in the shipped workflows.

## 3. Prompting — what the research says

The single most important finding, repeated across BFL docs, the HF README,
and the ComfyUI tutorial:

> **Always run a prompt upsampler.** Klein is trained on full scene
> captions (framing, subject, background, lighting). A short prompt sent
> as typed produces noticeably weaker, generic output. The bundled
> `qwen3.5_9b_flux3_prompt_upsampler_w4a8` exists precisely for this; its
> system prompts are published at `black-forest-labs/flux-3-image-klein-pup`.
> Turn it off only when your prompt already IS a full caption.

Practical prompting rules:

- **Write prompts as scene captions**, not keyword lists — composition
  first, then subject, then light/style. The upsampler does this for you
  from a one-liner, so short instructions are fine *with* it on.
- **Distilled checkpoint (what we run):** 16 steps, **cfg 1 — raising cfg
  does nothing** (guidance-free). Valid range 4–16 steps. euler + simple
  scheduler, as shipped.
- **Base checkpoint** (not installed): 50 steps, cfg 3.5 — the
  fine-tuning/LoRA/research variant.
- **Timestep shift:** `ModelSamplingFlux` gets `mu = ln(alpha)`; the
  template ships alpha **16** (mu ≈ 2.7726). BFL's reference alpha is
  **6.93** — the template default spends more steps at high noise. Worth
  A/B testing 6.93 vs 16 on real prompts.
- **Editing / multi-reference:** up to **10 reference images** via
  `Set Reference Multi Latent`; prompt refers to them as `<ref_image_0>`,
  `<ref_image_1>`, … and objects as `<obj_N>`. Edit output defaults to the
  first reference's size. The upsampler sees the same references and
  writes the edit caption — keep it on for edits too.
- **Layout/bounding boxes:** the `Flux3LayoutPrompt` node + drawn boxes
  constrain composition (Requires Nodes 2.0 in the UI). mi2i workflow
  covers this.
- **i2i**: same weights do instruction edits — "make it winter" style
  prompts, not denoise-strength img2img.

## 4. Klein vs Muse Image — division of labor

Muse Image (Meta Superintelligence Labs, launched 2026-07-07; developer
API `dev.meta.ai`, $0.01/image) is an **agentic** image model: it plans,
runs web search for visual references and facts, writes/runs code for
precision (plots, QR codes), self-refines drafts, and does multi-turn
conversational editing through the Responses API. Single-shot
`/v1/images/generations` + `/v1/images/edits` are OpenAI-Images-API
compatible.

| Axis | FLUX 3 Klein (local) | Muse Image (API) |
|------|----------------------|------------------|
| Cost | Free, unlimited | $0.01/image |
| Privacy | Fully local — nothing leaves the machine | Cloud; prompts + refs go to Meta |
| Throughput | ~3 min/img warm on 1070 Ti; batch overnight | Seconds; parallel API calls |
| Agentic grounding | None — no web/tools | Search + code + self-refine built in |
| Editing | Instruction + ≤10 refs, one shot per run | Multi-turn conversational refine |
| Consistency | Seed + same weights; **LoRA trainable** (Base) | Anchored composition across a series |
| Max res | Up to 4K (we run 768 practical) | API-managed |
| License | FLUX Kommunity License (accepted) | Meta API terms |

**Suggested split for the studio:**

- **Klein for volume/local/private work** — storyboard frames, texture
  refs, lyric-video stills, anything iterative or sensitive. Free
  marginal cost means prompt-sweep and seed-sweep are viable.
- Muse for **grounded/agentic jobs** — images needing real-world facts,
  logos, current events, or multi-turn refinement where each turn builds
  on the last.
- **Klein → Muse:** generate a base composition locally, send it to Muse
  for a grounded polish pass (or vice versa: Muse for the hero shot,
  Klein for cheap variations/seeds of it).
- **Consistency across a series:** Muse's anchored composition vs a Klein
  **LoRA** — Klein LoRAs train on the *Base* checkpoint (rank 32, ~4.5 h
  on 1 GPU for a style LoRA per BFL's guide) and the trained LoRA also
  runs on the distilled checkpoint we have. For recurring characters
  (music-video protagonist), a Klein character LoRA may beat per-image
  prompting — worth a spike if character consistency becomes a pain
  point.

## 5. Operational notes for this repo

> [!warning] FLUX.2 [klein] ≠ FLUX.3 Klein
> `flux-2-klein-4b-Q4_K_M.gguf` (added + app-wired 2026-12-13, T-PLT-163)
> is a **different, smaller model** — FLUX.2 Klein 4B, not this FLUX.3
> 5.6B. It routes through its own graph (`CLIPLoader type "flux2"`,
> `flux2-vae`, `EmptyFlux2LatentImage`, `Flux2Scheduler` +
> `CFGGuider` + `SamplerCustomAdvanced`), shares the
> `qwen3vl_4b_int8_convrot` text encoder and `flux2-vae`, and needed a
> ComfyUI patch (`scripts/comfyui-patches/patch_003`) for the TE
> prefix strip. See [[flux-1-dev-and-flux-2-klein-4b-local-gguf-2026]]
> for the FLUX.2 model's own specs/prompting. Everything below describes
> **FLUX.3** Klein only.

- Workflows are in ComfyUI's workflow sidebar; they are **UI-format with
  subgraphs** — for API/`/prompt` use, expand the "Diffusion (FLUX 3
  Klein)" subgraph: UNETLoader → ModelSamplingFlux(shift) → KSampler →
  VAEDecode, plus CLIPLoader `type: "flux3"`.
- Media Library doesn't scan ComfyUI's output — copy finished images to
  `output/images/` (or the workflow handler does it) to see them in the
  studio UI.
- The upsampler's system prompts live in `flux-3-image-klein-pup` if we
  ever want to drive upsampling through a local LLM instead (e.g. an
  Ollama model) to save the 6.7 GB encoder — the template supports
  `enable upsampler` off + own caption.

## Sources

- BFL docs: https://docs.bfl.ai/flux_3/flux3_image_klein (specs, LoRA
  guide, upsampler requirement)
- HF model card + README: https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy
- ComfyUI tutorial: https://docs.comfy.org/tutorials/flux/flux-3-klein
- Meta: https://ai.meta.com/blog/introducing-muse-image-muse-video-msl/,
  https://dev.meta.ai/models/muse-image,
  https://dev.meta.ai/resources/blog/build-with-muse-image
- Local verification: 2026-12-03, `flux3_klein_test_768_00001_.png`
