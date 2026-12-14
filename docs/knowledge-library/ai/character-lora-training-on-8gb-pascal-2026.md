---
tags:
  - ai
  - hardware-8gb
  - hardware-pascal
  - platform-comfyui
  - technical
aliases:
  - Character LoRA Training 8GB
  - kohya SDXL LoRA on Pascal
cssclasses:
  - technical-guide
date: 2026-12-03
type: synthesis
---

# Character LoRA training on 8 GB Pascal — the runbook

> [!info] Purpose
> Companion to [[character-adaptation-lora-best-practices-november-2026]]
> (which covers *using* LoRAs). This doc covers *training* a character
> LoRA locally on the GTX 1070 Ti 8 GB — trainer choice, verified
> low-VRAM settings, dataset spec, expected runtime, and the silent-
> slowdown failure mode that will eat a day if you hit it.

---

## Decision first: which model family

The character is an **original anime/stylized music-video protagonist**.
That points at an **SDXL-lineage LoRA**, not FLUX 3 Klein:

- **FLUX 3 Klein LoRA requires Klein Base (bf16, ~11+ GB)** — does not fit
  8 GB for training, and no local trainer path exists on Pascal.
  Cloud-only if ever needed.
- **SDXL-lineage LoRA trains fine on 8 GB** with kohya sd-scripts —
  verified on an RTX 5060 Ti 8 GB (same memory class, ~3-5× faster than
  our 1070 Ti).
- Our primary anime checkpoint is **`animagine-xl-4.0`** — train the LoRA
  on *that exact file*. LoRAs do not transfer across lineages or even
  across versions of the same family (Animagine XL v3 LoRA ≠ v4).

**Fallback with zero training:** Klein/FLUX multi-reference conditioning
(`<ref_image_N>` + `Set Reference Multi Latent`) anchored on a canonical
character sheet — see [[flux-3-klein-local-vs-muse-image-division-of-labor-2026]].
Good for series consistency; a trained LoRA is better for hundreds of
variations.

## Trainer: kohya sd-scripts — INSTALLED 2026-12-03, v0.13.1 available

**Install (done):** `D:\Backup of Important Data for Windows 11 Upgrade\sd-scripts`
— git clone of `kohya-ss/sd-scripts` (main @ 2026-12-03) with its own
uv-managed venv at `sd-scripts\venv\` (Python 3.11.9, torch
2.14.1+cu126, bitsandbytes 0.50.2 — verified `torch.cuda.is_available()`
on the 1070 Ti and `sdxl_train_network.py --help` runs clean).

**Upgrade available:** sd-scripts **v0.13.1** (released 2026-11-23) is the
latest tagged release, 204 commits after the installed checkout. Notable
additions since v0.12.0: `--run_control` (observe/pause/resume a running
training from outside — see below), post-hoc LoRA EMA merging, and
`--svd_method qr` for faster rank-resize. Upgrade with:

```powershell
cd "D:\Backup of Important Data for Windows 11 Upgrade\sd-scripts"
git pull
.\venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt
```

sd-scripts now requires **PyTorch 2.6.0+** (diffusers 0.40+ pins it).
Your torch 2.14.1+cu126 still satisfies this; no change needed unless you
upgrade.

Invoke everything through the venv interpreter:

```powershell
cd "D:\Backup of Important Data for Windows 11 Upgrade\sd-scripts"
.\venv\Scripts\python.exe sdxl_train_network.py <args>
```

Base checkpoint for the protagonist LoRA:
`D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\models\checkpoints\animagine-xl-4.0.safetensors` (6.46 GB).

Entry point for SDXL: **`sdxl_train_network.py`** (not `train_network.py`).

### Verified low-VRAM settings (8 GB class)

From kohya's own SDXL guide + a measured 8 GB training run
(RTX 5060 Ti, sd-scripts v0.12.0, 2026-10):

| Setting | Value | Why |
|---------|-------|-----|
| `--network_train_unet_only` | ON | SDXL has two text encoders; training both gives "unexpected" results per kohya. Also the biggest VRAM save. |
| `--gradient_checkpointing` | ON | Required at 8 GB. |
| `--cache_latents` / `--cache_latents_to_disk` | ON | Latents cached once; huge speed+VRAM win on repeated epochs. |
| `--cache_text_encoder_outputs` (+ `_to_disk`) | ON | Same for TE outputs. |
| Optimizer | `AdamW8bit` or `Adafactor` | 8-bit optimizers are the standard 8 GB choice. Prodigy also works and removes LR tuning. |
| `--mixed_precision` | `fp16` (or `no`+`full_fp16`) | **Pascal has no bf16** — do not use bf16 flags. fp16 mixed is the path. `fp8_base` is experimental and untested on sm_61 — skip it. **Always pair `--mixed_precision fp16` with `--no_half_vae`**: SDXL's VAE can produce NaNs in fp16 without it (kohya maintainer recommendation). |
| `--no_half_vae` | ON when using fp16 | Keeps the VAE in float32 even during fp16 training; prevents NaN latents. |
| Network dim/alpha | dim **8–16**, alpha = dim/2 | kohya recommends dim 4–8 at 8 GB; the measured run used the recommended preset. Start 8, raise to 16 only if likeness under-trains. |
| Resolution | 1024 (SDXL native) with `--bucket_reso_steps 32` | 768 works if VRAM is tight; 1024 is the quality target. |
| Batch size | **1** | Non-negotiable at 8 GB. |
| LR | unet ≈ 1e-4, TE ≈ 5e-5 (if TE trained) — or let Prodigy/Adafactor handle it | |
| Steps | ~1500–3000 total | 20 imgs × 10 repeats × ~7–10 epochs ≈ 1400–2000 steps |

### Optimizer choice on 8 GB

`AdamW8bit` (default in the draft command) is the safe, well-understood
choice — explicit LR, constant or cosine scheduler, no surprises.

`Prodigy` is available and adapts its internal scale, which removes most
LR tuning. **But it uses a different learning-rate convention:** configure
`--learning_rate 1` (around 1.0), `--lr_scheduler constant`, and do **not**
combine it with LoRA+. When separate U-Net/text-encoder rates are supplied,
only the first takes effect. If you're happy tuning an explicit LR, stick
with `AdamW8bit`; if you'd rather not tune, try `Prodigy` on a smoke run
first and compare checkpoints at a fixed seed/prompt before committing to
an overnight run.

`Adafactor` is the third 8 GB option — most memory-efficient, but more
complex to configure (use `relative_step=True`, `adafactor` scheduler).

### ⚠️ The silent 69–203× slowdown

Measured on 8 GB: if `gradient_checkpointing` is OFF, or TE training /
batch>1 creeps in, kohya does **not** error — it silently spills to
shared system memory and each step goes from ~1.3 s to 88–258 s
(69–203× slower; a 1200-step run becomes 29–86 hours). Telltale signs:

- Step time jumps to tens of seconds
- GPU utilization stays ~95% but **power draw drops to ~35 W**
  (healthy training pulls ~100 W+ on that card)

Check step-time after the first ~30 steps before walking away. If it's
minutes-per-step, kill and fix flags — do not let it run overnight.

### Monitoring a long run: `--run_control` (sd-scripts v0.13.0+)

If you upgraded to v0.13.1, pass `--run_control` on the launch command.
kohya writes a `<output_name>_run/` directory next to your output with:

- `status.json` — current step, loss, LR, speed, ETA, VRAM, last outputs
- `events.jsonl` — checkpoints, sample images, anomalies, end-of-run
- `loss.jsonl` — per-sample loss (helpful to spot a mismatched caption)

You can also send commands without waiting: `pause`/`resume` (frees VRAM
temporarily), `save`/`save_state`, `stop`. Control via
`tools/run_control_cli.py` or by writing a JSON file into the run dir.

This is the practical safety net for an overnight 1070 Ti run: check
`status.json` from another terminal instead of guessing from GPU power
draw. See `docs/run_control.md` in the sd-scripts repo.

## Dataset spec (recap from the usage doc, training-side)

- **15–30 images** (20 is the sweet spot), 1024 px, character-only or
  cropped tight — no other faces.
- Variety: pose, lighting, background, expression, outfit.
- Constant identity features (face, hair color, signature accessory)
  stay **out of captions** — they bind to the trigger word.
- Captions: `trigger_word, 1girl, <varying traits>` — unique invented
  token, identical spelling everywhere, ASCII only.
- Tag captions with WD14 tagger (kohya GUI has it built in) then hand-
  edit per the captioning rules.

## Expected runtime on the 1070 Ti

RTX 5060 Ti 8 GB reference: **~1.27 s/step** → 1200 steps ≈ 25 min.
GTX 1070 Ti is roughly 3–5× slower on this workload (Pascal, no bf16,
older arch): **expect ~4–8 s/step → 1400–2000 steps ≈ 2.5–4.5 hours**.
Overnight-able, not lunch-break-able. Cache latents+TE outputs first so
epoch 2+ doesn't recompute them.

## Draft launch command (fill in dataset dir + trigger)

```powershell
cd "D:\Backup of Important Data for Windows 11 Upgrade\sd-scripts"
.\venv\Scripts\python.exe sdxl_train_network.py `
  --pretrained_model_name_or_path "D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\models\checkpoints\animagine-xl-4.0.safetensors" `
  --dataset_config dataset.toml `
  --output_dir "D:\Backup of Important Data for Windows 11 Upgrade\Native Media AI Studio\stable-diffusion\models\loras\_training_out" `
  --network_module networks.lora `
  --network_dim 8 --network_alpha 4 `
  --network_train_unet_only `
  --gradient_checkpointing `
  --cache_latents --cache_latents_to_disk `
  --cache_text_encoder_outputs --cache_text_encoder_outputs_to_disk `
  --optimizer_type AdamW8bit `
  --mixed_precision fp16 `
  --no_half_vae `
  --learning_rate 1e-4 `
  --lr_scheduler cosine `
  --max_train_steps 1600 `
  --save_every_n_steps 400 `
  --bucket_reso_steps 32 `
  --logging_dir logs `
  --log_with tensorboard `
  --xformers   # only if sdpa proves slow; sdpa is the default and fine
```

Notes on the draft:
- `dataset.toml` needs writing once images exist — see kohya docs
  (`docs/train_config.md`); one `[[datasets]]` entry per resolution
  bucket, `num_repeats` ~10.
- `--max_train_steps 1600` ≈ 20 imgs × 10 repeats × 8 epochs.
- `--no_half_vae` is included because fp16 + Pascal can produce VAE NaNs
  without it.
- Optional: add `--run_control` if you upgraded to sd-scripts v0.13.1 —
  it lets you monitor step-time/loss/ETA from `status.json` and pause or
  stop the run without killing the process.
- First run is a **smoke test**: ~300 steps on ~10 images to validate
  the pipeline before the full overnight run.
- Watch step time + GPU power draw for the first 30 steps (see the
  slowdown trap above).

## After training

- Output: `.safetensors` LoRA (~100–250 MB for dim 8–16) → drop into
  `ComfyUI/models/loras/` (or `stable-diffusion/models/loras/` — the
  extra_model_paths yaml shares it).
- Load via `LoraLoader` at **0.8–1.0** for a small dataset (per the
  usage doc's weight table); calibrate 0.4→1.2 on a fixed seed/prompt.
- Trigger word goes first in every prompt.
- One LoRA at a time on 8 GB at inference — the usage doc's stacking
  rules apply.

## Open questions before we start

1. **Character source images** — do you have 15–30 images of the
   protagonist (generated turnsheets from `/create/character-sheet`,
   Blender renders, hand art)? Training needs a real dataset; the
   character-sheet page that just landed is the natural producer.
2. ~~kohya install~~ — **done 2026-12-03**, see Trainer section.
3. **First run target** — I'd suggest a quick 300-step smoke train on
   ~10 images to validate the pipeline end-to-end before the full run.
4. **Trigger word** — pick an invented token (e.g. `kilo_x9`-style);
   it goes first in every prompt and stays out of captions' descriptive
   tags.

## Sources

- kohya sd-scripts SDXL guide: https://github.com/kohya-ss/sd-scripts/blob/main/docs/train_SDXL-en.md
- kohya advanced training params: https://github.com/kohya-ss/sd-scripts/blob/main/docs/train_network_advanced.md
- kohya run_control (observe/pause/resume training): https://github.com/kohya-ss/sd-scripts/blob/main/docs/run_control.md
- Measured 8 GB run + slowdown postmortem (Japanese, RTX 5060 Ti):
  https://hackde-ai.gameagelayer.com/articles/lora-training-8gb-gpu
- SDXL character LoRA guide (12 GB reference, settings transferable):
  https://github.com/mikeabakumoff/sdxl-character-lora-guide
- kohya sd-scripts releases (v0.13.1 latest, Nov 2026):
  https://github.com/kohya-ss/sd-scripts/releases
- Prodigy optimizer convention (lr≈1.0, constant scheduler): https://offlinecreator.com/guide/lora-optimizer-comparison
- Usage-side rules: [[character-adaptation-lora-best-practices-november-2026]]
