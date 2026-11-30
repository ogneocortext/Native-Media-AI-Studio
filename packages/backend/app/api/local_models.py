"""
Local model inventory API routes.

Endpoints for listing, scanning, and summarizing ComfyUI model files
(checkpoints, LoRAs, VAEs, embeddings, etc.) tracked in the local_models
database table. Mounted at /api/models.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..services.model_inventory import (
    delete_local_model,
    get_model_size_summary,
    get_total_model_size_bytes,
    list_local_models,
    scan_comfyui_models,
)

router = APIRouter(tags=["Models-Local"])


@router.get("/models/local", response_model=dict)
async def list_local_models_endpoint(
    category: str | None = None,
) -> dict:
    """List all local ComfyUI models, optionally filtered by category.

    Query params:
        category: Optional category filter (checkpoint, lora, vae, embedding,
                  clip, unet_gguf, controlnet, upscale, etc.)
    """
    models = list_local_models(category=category)
    return {
        "models": models,
        "count": len(models),
        "category": category,
    }


@router.get("/models/local/summary", response_model=dict)
async def get_model_size_summary_endpoint() -> dict:
    """Return per-category size totals for all active local models.

    Returns a list of {category, count, size_bytes, size_mb} sorted by
    size descending, plus a grand total.
    """
    summary = get_model_size_summary()
    total_bytes = get_total_model_size_bytes()
    return {
        "categories": summary,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "total_gb": round(total_bytes / (1024 * 1024 * 1024), 3),
    }


@router.post("/models/local/scan", response_model=dict)
async def scan_local_models_endpoint() -> dict:
    """Scan ComfyUI model directories and upsert records into local_models.

    Triggers a full rescan of all ComfyUI model subdirectories
    (checkpoints, loras, vae, embeddings, unet_gguf, etc.). Returns the
    count of models upserted per category.
    """
    counts = scan_comfyui_models()
    total = sum(counts.values())
    return {
        "categories": counts,
        "total_upserted": total,
        "message": f"Scanned {total} models across {len(counts)} categories",
    }


@router.post("/models/local/{model_id}/delete", response_model=dict)
async def delete_local_model_endpoint(model_id: str) -> dict:
    """Soft-delete a local model (mark inactive)."""
    success = delete_local_model(model_id)  # type: ignore[arg-type]
    return {"success": success, "model_id": model_id}
