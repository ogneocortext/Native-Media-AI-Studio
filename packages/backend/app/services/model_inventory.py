"""Local model inventory service for ComfyUI model directories.

Scans ComfyUI model directories (checkpoints, LoRAs, VAEs, embeddings,
unet_gguf, etc.) and persists per-file metadata to the ``local_models``
table so the frontend can display per-category size totals and the backend
can reason about VRAM budget before loading a model.

All paths are stored repo-relative so they survive moves of the checkout.

Startup caching:
  The model directory tree is scanned on every backend startup.  To avoid
  re-scanning thousands of model files when nothing has changed, the max
  mtime of the models root directory is persisted to
  ``output/logs/model_scan_cache.json``.  On subsequent startups the cached
  mtime is compared against the current max mtime; if unchanged, the full
  rglob/stat/upsert scan is skipped entirely.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import TYPE_CHECKING, Any

from ..core.connection import get_db
from ..core.logging_config import LOG_DIR
from .cuda_kernels import waveform_peaks_cuda  # noqa: F401  (keeps CUDA import path warm)

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

# ComfyUI model subdirectories we scan, mapped to our category names.
# Order matters: more specific categories first.
MODEL_DIRS: dict[str, str] = {
    "checkpoints": "checkpoint",
    "unet_gguf": "unet_gguf",
    "unet": "unet",
    "loras": "lora",
    "animatediff_models": "animatediff",
    "animatediff_motion_lora": "motion_lora",
    "vae": "vae",
    "embeddings": "embedding",
    "clip": "clip",
    "clip_vision": "clip_vision",
    "controlnet": "controlnet",
    "upscale_models": "upscale",
    "faceid": "faceid",
    "gligen": "gligen",
    "ipadapter": "ipadapter",
    "style_models": "style_model",
    "photomakeup": "photomakeup",
    "text_encoders": "text_encoder",
}

# Known model file extensions we care about.
_MODEL_EXTENSIONS = {".safetensors", ".ckpt", ".pt", ".pth", ".gguf", ".bin"}

# Common trigger word sidecar extensions.
_TRIGGER_EXTENSIONS = {".txt"}

# Cache file for model scan mtime, persisted across backend restarts.
_MODEL_SCAN_CACHE_FILE = LOG_DIR / "model_scan_cache.json"

# Cache entry TTL — if the cache file is older than this, force a rescan.
_MODEL_SCAN_CACHE_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days


def _read_model_scan_cache() -> dict[str, Any] | None:
    """Read the persisted model scan cache from disk.

    Returns None if the cache file is missing, unreadable, or stale.
    """
    try:
        if not _MODEL_SCAN_CACHE_FILE.exists():
            return None
        data = json.loads(_MODEL_SCAN_CACHE_FILE.read_text(encoding="utf-8"))
        cache_time = data.get("cache_time", 0)
        if time.time() - cache_time > _MODEL_SCAN_CACHE_TTL_SECONDS:
            return None
        return data
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def _write_model_scan_cache(max_mtime: float) -> None:
    """Persist the current models-root max mtime to the cache file."""
    try:
        _MODEL_SCAN_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _MODEL_SCAN_CACHE_FILE.write_text(
            json.dumps(
                {"cache_time": time.time(), "max_mtime": max_mtime},
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError as e:
        logger.warning("Failed to write model scan cache: %s", e)


def _compute_models_root_max_mtime(models_root: Path) -> float:
    """Return the max mtime of any file under ``models_root``.

    Only walks directories (not individual model files) so this is fast
    even with thousands of model files.  Returns 0 if the directory
    doesn't exist.
    """
    max_mtime = 0.0
    try:
        for dirpath, _dirnames, _filenames in os.walk(models_root):
            try:
                mtime = (
                    dirpath.stat().st_mtime
                    if hasattr(dirpath, "stat")
                    else os.path.getmtime(dirpath)
                )
            except OSError:
                continue
            if mtime > max_mtime:
                max_mtime = mtime
    except OSError:
        pass
    return max_mtime


def _read_trigger_words(path: Path) -> list[str]:
    """Read trigger words from a sidecar .txt file next to a model file."""
    for ext in _TRIGGER_EXTENSIONS:
        sidecar = path.with_suffix(ext)
        if sidecar.exists():
            try:
                text = sidecar.read_text(encoding="utf-8", errors="ignore").strip()
                if text:
                    return [w.strip() for w in text.split(",") if w.strip()]
            except OSError:
                pass
    return []


def _guess_base_model(filename: str, category: str) -> str:
    """Heuristically guess the base model family from filename."""
    name_lower = filename.lower()
    if "flux" in name_lower:
        return "flux"
    if "sdxl" in name_lower or "illustrious" in name_lower or "pony" in name_lower:
        return "sdxl"
    if "sd 1.5" in name_lower or "v1-5" in name_lower or "v15" in name_lower:
        return "sd15"
    if "wan" in name_lower:
        return "wan"
    if "ltx" in name_lower:
        return "ltx"
    if "triposr" in name_lower:
        return "triposr"
    if "hunyuan3d" in name_lower:
        return "hunyuan3d"
    if "stable-diffusion" in name_lower or "stable_diffusion" in name_lower:
        return "sdxl"
    return "unknown"


def _guess_lora_type(filename: str, category: str) -> str:
    """Heuristically classify a LoRA by its purpose.

    Classification follows the common LoRA taxonomy:
    * character — teaches a specific person/face (trigger word = character name)
    * style     — teaches an aesthetic/palette/rendering (trigger word = style name)
    * concept   — teaches a specific object/outfit/prop
    * pose      — teaches a specific pose/action
    * base_model — not a LoRA at all (checkpoint, VAE, etc.)
    """
    if category != "lora":
        return "base_model"

    name_lower = filename.lower()

    # Character/person indicators
    if any(
        tok in name_lower
        for tok in (
            "character",
            "char",
            "person",
            "girl",
            "boy",
            "woman",
            "man",
            "face",
            "portrait",
        )
    ):
        return "character"
    # Style/aesthetic indicators
    if any(
        tok in name_lower
        for tok in (
            "style",
            "aesthetic",
            "render",
            "look",
            "color",
            "palette",
            "film",
            "anime",
            "manga",
        )
    ):
        return "style"
    # Concept/outfit/prop indicators
    if any(
        tok in name_lower
        for tok in ("outfit", "clothing", "dress", "costume", "prop", "object", "item", "accessory")
    ):
        return "concept"
    # Pose/action indicators
    if any(
        tok in name_lower
        for tok in ("pose", "action", "pose", "dancing", "sitting", "standing", "walking")
    ):
        return "pose"
    return "unknown"


def _guess_trigger_category(filename: str, category: str) -> str:
    """Heuristically classify the trigger word category for a LoRA.

    The trigger category tells the frontend how to present the trigger word
    and what weight range to suggest:
    * character — trigger activates a person/face (weight 0.7–1.0)
    * style     — trigger activates an aesthetic (weight 0.4–0.7)
    * concept   — trigger activates an object/outfit (weight 0.4–0.6)
    * pose      — trigger activates a pose/action (weight 0.4–0.6)
    """
    lora_type = _guess_lora_type(filename, category)
    return lora_type if lora_type != "base_model" else "unknown"


def _guess_purpose(filename: str, category: str) -> str:
    """Heuristically guess the purpose of a model from filename and category."""
    name_lower = filename.lower()
    cat_lower = category.lower()

    if cat_lower == "checkpoint":
        if "wan" in name_lower:
            return "video generation"
        if "sd15" in name_lower or "v1-5" in name_lower:
            return "image generation (SD 1.5)"
        if "flux" in name_lower:
            return "image generation (FLUX)"
        return "image generation"
    if cat_lower == "lora":
        lora_type = _guess_lora_type(filename, category)
        if lora_type == "character":
            return "character adaptation"
        if lora_type == "style":
            return "style adaptation"
        if lora_type == "concept":
            return "concept / outfit adaptation"
        if lora_type == "pose":
            return "pose adaptation"
        return "LoRA adaptation"
    if cat_lower == "vae":
        return "image decoding"
    if cat_lower == "controlnet":
        return "conditional control"
    if cat_lower == "text_encoder":
        return "text encoding"
    if cat_lower == "unet":
        return "diffusion model"
    if cat_lower == "unet_gguf":
        return "diffusion model (GGUF)"
    if cat_lower == "motion_lora":
        return "motion adaptation"
    if cat_lower == "upscale":
        return "image upscaling"
    if cat_lower == "text_encoder":
        return "text encoding"
    if cat_lower == "embedding":
        return "textual embedding"
    if cat_lower == "animatediff":
        return "animatediff"
    return "generation"


def _guess_tags(filename: str, category: str) -> list[str]:
    """Heuristically guess tags from filename and category."""
    name_lower = filename.lower()
    cat_lower = category.lower()

    tags = [cat_lower]

    # Add purpose-based tags
    if "portrait" in name_lower:
        tags.append("portrait")
    if "anime" in name_lower:
        tags.append("anime")
    if "realistic" in name_lower or "photo" in name_lower:
        tags.append("realistic")
    if "video" in name_lower or "wan" in name_lower or "ltx" in name_lower:
        tags.append("video")
    if "character" in name_lower:
        tags.append("character")
    if "style" in name_lower:
        tags.append("style")
    if "upscale" in name_lower:
        tags.append("upscale")
    if "controlnet" in cat_lower or "controlnet" in name_lower:
        tags.append("controlnet")
    if "vae" in cat_lower:
        tags.append("vae")

    return tags


def scan_comfyui_models(comfyui_dir: Path | None = None) -> dict[str, int]:
    """Scan ComfyUI model directories and upsert records into local_models.

    Args:
        comfyui_dir: ComfyUI install root. Defaults to ``comfyui_dir()``.

    Returns:
        Dict mapping category -> number of models upserted.
    """
    from ..core.paths import comfyui_dir as _default_comfyui_dir

    if comfyui_dir is None:
        comfyui_dir = _default_comfyui_dir()

    models_root = comfyui_dir / "models"
    if not models_root.exists():
        logger.warning("ComfyUI models dir does not exist: %s", models_root)
        return {}

    # --- Startup cache check ---
    # If the max mtime of the models root hasn't changed since the last
    # successful scan, skip the full rglob/stat/upsert scan entirely.
    current_max_mtime = _compute_models_root_max_mtime(models_root)
    cache = _read_model_scan_cache()
    if cache is not None and cache.get("max_mtime") == current_max_mtime:
        logger.info(
            "Model scan cache hit (max_mtime=%s) — skipping rescan",
            current_max_mtime,
        )
        return {}

    counts: dict[str, int] = {}

    with get_db() as conn:
        for subdir, category in MODEL_DIRS.items():
            scan_dir = models_root / subdir
            if not scan_dir.exists():
                continue

            count = 0
            for model_file in scan_dir.rglob("*"):
                if not model_file.is_file():
                    continue
                if model_file.suffix.lower() not in _MODEL_EXTENSIONS:
                    continue

                rel_path = model_file.relative_to(models_root).as_posix()
                size_bytes = model_file.stat().st_size
                trigger_words = _read_trigger_words(model_file)
                base_model = _guess_base_model(model_file.name, category)
                lora_type = _guess_lora_type(model_file.name, category)
                trigger_category = _guess_trigger_category(model_file.name, category)
                purpose = _guess_purpose(model_file.name, category)
                tags = _guess_tags(model_file.name, category)

                model_id = f"{category}:{rel_path}"

                conn.execute(
                    """
                    INSERT OR REPLACE INTO local_models
                        (id, category, name, filename, relative_path,
                         size_bytes, format, base_model, trigger_words,
                         purpose, tags, lora_type, trigger_category,
                         is_active, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'))
                    """,
                    (
                        model_id,
                        category,
                        model_file.stem,
                        model_file.name,
                        rel_path,
                        size_bytes,
                        model_file.suffix.lower().lstrip("."),
                        base_model,
                        ",".join(trigger_words),
                        purpose,
                        ",".join(tags),
                        lora_type,
                        trigger_category,
                    ),
                )
                count += 1

            counts[category] = count

        conn.commit()

    # Persist the max mtime so the next startup can skip the rescan.
    _write_model_scan_cache(current_max_mtime)

    logger.info("Local model scan complete: %s", counts)
    return counts


def list_local_models(category: str | None = None) -> list[dict[str, Any]]:
    """Return all local models, optionally filtered by category."""
    with get_db() as conn:
        if category:
            rows = conn.execute(
                """
                SELECT id, category, name, filename, relative_path,
                       size_bytes, format, base_model, trigger_words,
                       purpose, tags, lora_type, trigger_category,
                       is_active, created_at, updated_at
                FROM local_models
                WHERE category = ? AND is_active = 1
                ORDER BY category, name
                """,
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, category, name, filename, relative_path,
                       size_bytes, format, base_model, trigger_words,
                       purpose, tags, lora_type, trigger_category,
                       is_active, created_at, updated_at
                FROM local_models
                WHERE is_active = 1
                ORDER BY category, name
                """
            ).fetchall()

    return [
        {
            "id": row[0],
            "category": row[1],
            "name": row[2],
            "filename": row[3],
            "relative_path": row[4],
            "size_bytes": row[5],
            "format": row[6],
            "base_model": row[7],
            "trigger_words": row[8].split(",") if row[8] else [],
            "purpose": row[9] or "",
            "tags": row[10].split(",") if row[10] else [],
            "lora_type": row[11] or "",
            "trigger_category": row[12] or "",
            "is_active": bool(row[13]),
            "created_at": row[14],
            "updated_at": row[15],
        }
        for row in rows
    ]


def get_model_size_summary() -> list[dict[str, Any]]:
    """Return per-category size totals for all active local models."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT category,
                   COUNT(*) AS count,
                   COALESCE(SUM(size_bytes), 0) AS total_bytes
            FROM local_models
            WHERE is_active = 1
            GROUP BY category
            ORDER BY total_bytes DESC
            """
        ).fetchall()

    return [
        {
            "category": row[0],
            "count": row[1],
            "size_bytes": row[2],
            "size_mb": round(row[2] / (1024 * 1024), 2),
        }
        for row in rows
    ]


def get_total_model_size_bytes() -> int:
    """Return total size in bytes of all active local models."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(size_bytes), 0) FROM local_models WHERE is_active = 1"
        ).fetchone()
    return row[0]


def delete_local_model(model_id: str) -> bool:
    """Soft-delete a local model (mark inactive)."""
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE local_models SET is_active = 0, updated_at = datetime('now') WHERE id = ?",
            (model_id,),
        )
        conn.commit()
        return cur.rowcount > 0
