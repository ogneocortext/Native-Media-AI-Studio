---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - Model inventory system
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Document the model inventory system for GTX 1070 Ti / 8 GB VRAM / Pascal sm_61,
> dated November 2026. Covers the database schema (local_models table), API
> endpoints, frontend display, and how model purpose/tags are auto-detected.

---

# Model Inventory System (GTX 1070 Ti / 8 GB Pascal)

## Overview

The model inventory system tracks every model file on disk under ComfyUI's
model directories (checkpoints, LoRAs, VAEs, embeddings, unet_gguf,
controlnet, etc.) and persists per-file metadata to the `local_models`
database table. The frontend displays per-category size totals and per-model
details so you can see at a glance what models are taking up VRAM-relevant
disk space.

## Database Schema (table: `local_models`)

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT | Primary key: `category:relative_path` |
| `category` | TEXT | ComfyUI subdirectory category |
| `name` | TEXT | Model file stem |
| `filename` | TEXT | Full filename |
| `relative_path` | TEXT | Path relative to ComfyUI models dir |
| `size_bytes` | INTEGER | File size in bytes |
| `format` | TEXT | File extension (safetensors, ckpt, gguf, etc.) |
| `base_model` | TEXT | Heuristically detected base model (flux, sdxl, sd15, wan, ltx, etc.) |
| `trigger_words` | TEXT | Comma-separated trigger words from sidecar `.txt` |
| `purpose` | TEXT | Heuristic purpose (e.g. "image generation", "video generation", "style adaptation") |
| `tags` | TEXT | Comma-separated tags (e.g. "portrait", "anime", "video", "upscale") |
| `is_active` | BOOLEAN | Soft-delete flag |
| `created_at` | TEXT | Creation timestamp |
| `updated_at` | TEXT | Last update timestamp |

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/models/local` | GET | List all models, optionally `?category=<cat>` |
| `/api/models/local/summary` | GET | Per-category size totals + grand total |
| `/api/models/local/scan` | POST | Rescan ComfyUI model directories |
| `/api/models/local/{id}/delete` | POST | Soft-delete a model |

## Auto-Detected Fields

### Purpose
Derived from filename and category:
- `checkpoint` → "image generation" or "video generation" (if Wan/LTX in name)
- `lora` → "style / character adaptation"
- `vae` → "image decoding"
- `controlnet` → "conditional control"
- `text_encoder` → "text encoding"
- `unet` / `unet_gguf` → "diffusion model"
- `motion_lora` → "motion adaptation"
- `upscale` → "image upscaling"
- `text_encoder` → "text encoding"

### Tags
Derived from filename keywords:
- `portrait`, `anime`, `realistic`, `video`, `character`, `style`, `upscale`, `controlnet`, `vae`
- Plus the category name itself

### Base Model
Derived from filename:
- `flux`, `sdxl`, `sd15`, `wan`, `ltx`, `triposr`, `hunyuan3d`

## Frontend Display

The Admin Dashboard → Model Sizes tab shows:

1. **Category summary cards** — per-category model count and total size
2. **Total card** — overall model count and total size
3. **Per-model table** — category, name, filename, purpose, tags, size, format, base model
4. **Scan button** — triggers a rescan of ComfyUI model directories
5. **Category filter** — filter by category

## Model Dedupe Script

`tools/model/model-dedupe-scan.py` scans ComfyUI model directories and reports:

- **Exact duplicates** (same SHA-256 hash)
- **Same size, different content** (possible different models)
- **Same filename, different size** (different variants)

Run with:
```bash
python tools/model/model-dedupe-scan.py "D:/path/to/ComfyUI/models"
```

## Migration

- `v28`: Created `local_models` table
- `v29`: GPU power telemetry (unrelated, pre-existing)
- `v30`: Added `purpose`, `description`, `tags` columns to `local_models`

SCHEMA_VERSION is now 30.
