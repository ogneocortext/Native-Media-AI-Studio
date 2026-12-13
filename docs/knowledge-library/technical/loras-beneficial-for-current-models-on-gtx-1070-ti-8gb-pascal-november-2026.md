---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - LoRAs for current models 8GB Pascal
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> LoRAs (Low-Rank Adaptations) that are beneficial for your current model stack on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system, dated November 2026. Covers image (FLUX.2 Klein, FLUX.1 dev GGUF, SDXL, Krea 2 Turbo), video (Wan 2.2 TI2V-5B, LTX-Video), and 3D models, plus how to load LoRAs without OOMing on 8 GB. Figures from Civitai, ComfyUI docs, model cards, and measured community reports; re-check repositories before downloading.

---

## Your current model stack and LoRA fit

| Model | Format | Size (VRAM) | LoRA ecosystem | Verdict on 8 GB Pascal |
|-------|--------|-------------|----------------|------------------------|
| FLUX.2 Klein 4B | GGUF Q4_K_M / Q8_0 | ~2.6 / ~4.3 GB | Growing, newer | ✅ Best low-VRAM pick; LoRAs stack cleanly |
| FLUX.1 dev | GGUF Q4_K_S | ~6.8 GB | Largest (thousands on Civitai) | ⚠️ Fits under DynamicVRAM; LoRAs push VRAM tight |
| FLUX.1 schnell | GGUF Q4_K_S | ~6.8 GB | Large | ✅ Fits; 4-step drafts, Apache 2.0 |
| SDXL base 1.0 | FP16 | ~7 GB | Huge (finetunes + thousands of LoRAs) | ✅ Fits natively; no quantization needed |
| Krea 2 Turbo | GGUF Q2_K | ~4.8 GB | Small / unknown | ⚠️ Fits; LoRA compatibility unconfirmed |
| Wan 2.2 TI2V-5B | GGUF Q8_0 | ~5.4 GB | Small but growing | ✅ Fits; LightX2V 4-step LoRA available |
| LTX-Video 2B | GGUF Q4 | ~8 GB | Very small | ⚠️ Fits at floor; LoRA support limited |
| Hunyuan3D-2mini/3.0 | — | ~4–5 GB | None typical for 3D | ✅ Fits; LoRAs not applicable to mesh output |

> [!note] Stack table vs. installed models
> The table above is the *candidate* research stack. Actually installed on this
> machine (2026-12-13): `flux1-schnell-Q4_0.gguf`, `flux1-dev-Q4_0.gguf`,
> `flux-2-klein-4b-Q4_K_M.gguf`, `sd3.5_large_turbo-Q4_0.gguf` (all in
> `models/unet*/`), `animagine-xl-4.0`, `Illustrious-XL-v2.0`,
> `Wan2.2-TI2V-5B-Q4_K_M`, `ltxv-2b`, `hunyuan3d-2mv`, `triposr`.
> Krea 2, SDXL base, Pony are **not installed** — treat their rows as
> "if you download it" guidance, not current capability.

**Key LoRA memory rule on 8 GB:** A single LoRA adds roughly 0.3–1.2 GB on top of the base model depending on rank. Stacking multiple LoRAs compounds quickly. On 8 GB Pascal, **load one LoRA at a time** and unload between generations; never assume several LoRAs plus a full model will coexist.

## Loading LoRAs on 8 GB Pascal — practical playbook

1. **Use NdSuperLoraLoader** (from `nd-super-nodes`, part of the FLUX-GGUF-Multi-LoRA-dAIver-v1.5 workflow) — supports tags, trigger words, and multi-LoRA stacking with a clean UI. Install via ComfyUI Manager.
2. **Load one LoRA at a time.** Do not stack several LoRAs with a FLUX dev Q4_K_S base at Q4; peak VRAM will exceed ~6.8 GB plus LoRA headroom.
3. **Rely on `--vram-headroom 2`** in the verified launch line to hold back ~2 GB for the OS/WDDM. Do not add `--reserve-vram`: it predates DynamicVRAM and conflicts with it.
4. **Unload models between generations.** Measured A/B on this stack (2026-11-29, animagine-xl 512²/20 steps, 4 back-to-back jobs): `--disable-smart-memory` (current launch flag) vs. smart-memory ON was a **wash on speed** (~36–46 s/gen both) but smart-memory held **~4.5 GB resident between gens** (idle 5991 MB vs 1464 MB) and peaked at **7173 MB vs 5684 MB**. Reason: a 6.46 GB checkpoint can't stay resident in ~6.6 GB effective VRAM anyway, so "keep in VRAM" just hoards headroom. `--disable-smart-memory` is correct here — revisit only if a model ever fits entirely in VRAM.
5. **Keep the text encoder in FP8/GGUF.** The fp16 T5 alone is ~9 GB and won't fit alongside any LoRA on 8 GB.
6. **Trigger words matter.** Every LoRA has a specific trigger word (e.g. `score_9` for Pony, `masterpiece` for Illustrious, model-specific tags for character LoRAs). Check the Civitai model page before generating.

## Image LoRAs — what fits and what to pick

### FLUX.2 Klein 4B — recommended base for LoRA work on 8 GB

Klein 4B at Q4_K_M (~2.6 GB) leaves ~4 GB headroom, which is enough for one LoRA plus VAE decode. Its LoRA ecosystem is newer and smaller than FLUX.1's but growing in 2026.

| Use case | LoRA family / example | Notes |
|----------|----------------------|-------|
| Style / aesthetic | Civitai FLUX-compatible style LoRAs | Filter by "FLUX.2 Klein" or "FLUX GGUF" base compatibility |
| Character | Civitai character LoRAs tagged FLUX | Check trigger word; verify on Klein vs dev |
| Lighting / render | General FLUX style LoRAs | Work across base variants usually |

**Workflow:** FLUX-GGUF-Multi-LoRA-dAIver-v1.5 (Civitai, Jun 5 2026, updated Nov 18 2026) — optimized low-VRAM multi-LoRA workflow for FLUX GGUF. Uses `NdSuperLoraLoader`, `CacheDiT_Model_Optimizer`, optional `PatchSageAttentionKJ`. Download: `FLUX-GGUF-Multi-LoRA v1.5.json` from Civitai model 2677646.

### FLUX.1 dev GGUF Q4_K_S — largest LoRA ecosystem

FLUX.1 dev has the biggest LoRA library of any image model (thousands on Civitai), but at ~6.8 GB Q4_K_S it leaves almost no room on 8 GB. Expect slow generations (~90–150 s per 1024×1024 image in RTX 3060 Ti 8 GB reports, which used `--lowvram`; under this stack's DynamicVRAM the flag is a no-op).

| Use case | Recommended | Notes |
|----------|-------------|-------|
| Photorealistic | RealVisXL, JuggernautXL LoRAs | Trained on SDXL-derived checkpoints; verify they work on FLUX |
| Anime / stylized | Pony-derived FLUX LoRAs | Tag-based prompting; check trigger words |
| General style | Civitai "FLUX.1 dev" filtered LoRAs | Largest selection; download one at a time |

**Caveat:** FLUX.1 dev is Non-Commercial license. If you need commercial output, use FLUX.1 schnell (Apache 2.0) or FLUX.2 Klein (Apache 2.0).

### SDXL base 1.0 — best value on 8 GB

SDXL fits 8 GB natively at ~7 GB with no quantization, leaving ~1 GB headroom — enough for one LoRA plus light VAE decode. Its LoRA ecosystem is enormous, spanning photorealistic, anime, and stylized fine-tunes.

| Base checkpoint | Best for | LoRA ecosystem | Trigger style |
|-----------------|----------|----------------|---------------|
| SDXL 1.0 base | General, photorealistic | Very large | Natural language |
| Pony Diffusion V6 XL | Anime, stylized, characters | Large (Pony-specific) | Danbooru tags (`score_9`, `1girl`, `solo`) |
| Illustrious XL v0.1 | High-fidelity anime | Growing | Danbooru tags (`masterpiece`, `best quality`) |
| WAI-Illustrious-SDXL v15.0 | Polished anime | Growing | Danbooru tags |
| Juggernaut XI v11 | Photorealistic | Large | Natural language (CFG 5) |
| RealVisXL V5.0 | Photorealistic | Large | Natural language (CFG 5) |
| NoobAI-XL 1.1 | Anime | Growing | Danbooru tags |

**Measured on 8 GB (RTX 4060 Laptop / RTX 3070):** SDXL alone peaks ~5.6 GB at 1024×1024; adding one LoRA adds small overhead (~LoRA file size in VRAM, typically <1 GB). LoRA first-load is slowest (~10 s at 512×512), cached loads are near-instant. LoRA strength scale 1.0 can be over-strong; recommended 0.7–0.85 for character LoRAs.

**Cross-compatibility:** A LoRA trained on Illustrious XL transfers to WAI-Illustrious, Plant Milk Vanilla, and Diving-Illustrious, but collapses on NoobAI-XL (different family). Test at scale 0.7 first on a new base.

**Measured benchmark (RTX 4060 Laptop 8 GB, SDXL, 20 steps, 1024×1024):** ~16 s total with one LoRA vs ~15.8 s without — LoRA overhead is minimal. ~4.9 GB VRAM peak (UNet), ~3 GB freed after each generation.

### Krea 2 Turbo — LoRA compatibility unconfirmed

Krea 2 Turbo Q2_K GGUF (~4.8 GB) fits easily, but its LoRA ecosystem is small and compatibility with GGUF Q2_K builds is not well documented as of November 2026. Treat as experimental for LoRA work.

## Video LoRAs — Wan 2.2 TI2V-5B

Wan 2.2 TI2V-5B Q8_0 (~5.4 GB) fits with headroom for one LoRA. The clearest current option:

| LoRA | File | Size | Use case | Notes |
|------|------|------|----------|-------|
| Wan 2.2 I2V LightX2V 4-step LoRA v1 Low Noise | `wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors` | ~1.23 GB | Faster Wan 2.2 I2V (4 steps), lower noise | Official Comfy-Org repackaged; 8 workflows use it; from Comfy-Org/Wan-2.2 on HF |
| Wan 2.2 Lightning LoRA (A14B) | — | — | 4-step on A14B only | A14B won't fit on 8 GB; not applicable |

**Settings that work on 8 GB** (measured, RTX 2080 SUPER 8 GB): Q8_0 model, 14 KSampler steps, cfg 5, sampler `uni_pc`, scheduler `simple`, ModelSamplingSD3 shift 8, VAE Decode (Tiled) tile_size 512 / overlap 32, temporal_size 64 / temporal_overlap 8, latent 1280×704×121. ~10 min 20 s per 5-second clip without LoRA; add the LightX2V 4-step LoRA to cut steps if your workflow supports it.

## LTX-Video — very limited LoRA support

LTX-Video 2B Q4 GGUF fits 8 GB at the floor, but its LoRA ecosystem is minimal as of November 2026. There is an unverified community claim of a "13B distilled LoRA128 requiring only 1 GB VRAM" — treat as unconfirmed. Do not plan video LoRA work on LTX until more community options emerge.

## 3D models — LoRAs not applicable

Hunyuan3D-2mini/3.0, TripoSR, TripoSG, SPAR3D, TRELLIS.2 produce GLB mesh output. LoRA adaptation is not a standard technique for these 3D generation models. Skip LoRAs for the 3D domain on this stack.

## Multi-LoRA stacking on 8 GB — hard limits

The FLUX-GGUF-Multi-LoRA-dAIver-v1.5 workflow demonstrates multi-LoRA via `NdSuperLoraLoader`, but on 8 GB Pascal:

- **Base model + 1 LoRA:** Fits comfortably for Klein 4B, SDXL, Wan 2.2 TI2V-5B.
- **Base model + 2+ LoRAs:** Only viable for Klein 4B (~2.6 GB base leaves headroom) or SDXL (~7 GB base, tight).
- **FLUX.1 dev Q4_K_S + any LoRA:** Tight; expect slow generation, load one LoRA only.
- **ControlNet + LoRA:** ControlNet models are several GB each; on 8 GB, do not combine with a LoRA. Pick one.

## Recommended starter LoRAs for your stack

If you want to download a small, useful set today:

| Domain | Base model | Starter LoRA | Why |
|--------|------------|--------------|-----|
| Image | FLUX.2 Klein 4B | One Civitai FLUX-compatible style LoRA | Small base, room for LoRA, Apache 2.0 |
| Image | SDXL base | Pony Diffusion V6 XL style LoRA or Illustrious XL LoRA | Largest ecosystem, fits natively |
| Image | FLUX.1 dev | One character LoRA (trigger-word based) | Only if you need the classic FLUX look |
| Video | Wan 2.2 TI2V-5B | LightX2V 4-step LoRA | Official Comfy-Org, reduces steps |
| 3D | Any | None | Not applicable |

**Download locations:** Civitai (civitai.com/models) for image LoRAs; Comfy-Org/Wan-2.2 on Hugging Face for the Wan video LoRA; ComfyUI Manager (search "LoRA") for node discovery.

## Related
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] :see-also — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)

- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also
- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN on Pascal]] :part-of
- [[3d-generation-options-2026|3D Generation Options 2026]] :see-also
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends
