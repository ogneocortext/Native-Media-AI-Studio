"""
ComfyUI generation routes.

Image/video generation, model listing, result/progress/preview polling, and
input-file uploads for ComfyUI-backed services. Mounted under /api/integrations
by main.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, cast

import aiohttp
from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile

from ..adapters.registry import adapter_registry
from ..core import comfyui_client as _cu
from ..core.config import config
from ..core.model_tiers import VRAM_REQUIREMENTS, classify_model_variant
from ..models.generation import ImageGenerationRequest, VideoGenerationRequest  # noqa: TC001
from ..models.job import JobCreateRequest, JobType
from ..queue.manager import queue_manager
from ..services.comfyui_performance import (
    get_comfyui_performance_stats,
    get_comfyui_run_history,
    record_comfyui_run,
)
from ..services.cuda import prepare_image_for_comfyui

logger = logging.getLogger(__name__)
# Router without prefix - included by main.py with prefix "/api/integrations"
router = APIRouter(tags=["Integrations-ComfyUI"])

# Active 3D generation prompt_ids awaiting completion. The completion watcher
# (registered in main.py lifespan) polls ComfyUI history for these and calls
# end_3d_generation exactly once when each reaches a terminal state. Populated
# at submit, drained by the watcher.
# Guarded by _active_3d_prompts_lock because the set is accessed from both
# request handlers and the watcher background task (concurrent coroutines).
_active_3d_prompts: set[str] = set()
_active_3d_prompts_lock: asyncio.Lock = asyncio.Lock()


@router.get("/models/status")
async def get_models_status() -> dict:
    """Get status of model availability for all image generation services"""
    from ..core.comfyui_client import resolve_models_dir

    # Resolve against the real ComfyUI install (sibling dir), not legacy
    # in-repo paths that no longer hold models.
    models_base = resolve_models_dir()
    ckpt_dir = models_base / "checkpoints" if models_base else None
    comfyui_models_list = []
    if ckpt_dir is not None and ckpt_dir.exists():
        comfyui_models_list = [
            f.name for f in ckpt_dir.iterdir() if f.suffix in (".safetensors", ".ckpt")
        ]
    return {
        "comfyui": {
            "models_directory": str(ckpt_dir or ""),
            "builtin_directory": str(ckpt_dir or ""),
            "models_found": len(comfyui_models_list),
            "model_list": comfyui_models_list[:10],  # Limit to first 10
            "has_models": len(comfyui_models_list) > 0,
        },
    }


@router.get("/comfyui/checkpoints")
async def list_comfyui_checkpoints() -> dict:
    """List available checkpoint models from ComfyUI's checkpoints folder.

    Returns ALL checkpoint files (image, 3D, video) so each frontend can
    filter as needed:
    - ImageGeneration.tsx filters to image models only
    - 3D generation page needs triposr / hunyuan3d / stable-fast
    - VideoGenerationPage.tsx uses /video-models instead

    Scans both ``checkpoints/`` and ``diffusion_models/`` for
    ``.safetensors``/``.ckpt`` image checkpoints (the latter is where
    ComfyUI sometimes installs diffusion models that should still be
    usable via CheckpointLoaderSimple).

    ``unet_models`` lists GGUF UNet weights (models/unet*, diffusion_models)
    that load via UnetLoaderGGUF rather than CheckpointLoaderSimple --
    currently the flux*/sd3* still-image families; video GGUFs are excluded
    by the same is_image_checkpoint filter.
    """
    comfyui_models_dir = _cu.resolve_models_dir()
    ckpt_dir = comfyui_models_dir / "checkpoints" if comfyui_models_dir else None

    checkpoints: list[str] = []
    if ckpt_dir is not None and ckpt_dir.exists():
        checkpoints = sorted(
            f.name for f in ckpt_dir.iterdir() if f.suffix in (".safetensors", ".ckpt")
        )

    # Also scan diffusion_models/ for safetensors/ckpt checkpoints that live
    # outside checkpoints/ (e.g. flux3-image-klein-int8-convrot.safetensors).
    # Apply the same image-checkpoint filter so video/3D weights don't leak in.
    if comfyui_models_dir is not None:
        from ..adapters.comfyui import is_image_checkpoint

        diffusion_dir = comfyui_models_dir / "diffusion_models"
        if diffusion_dir.is_dir():
            for f in sorted(diffusion_dir.rglob("*")):
                if f.suffix.lower() not in (".safetensors", ".ckpt"):
                    continue
                if not is_image_checkpoint(f.name):
                    continue
                if f.name not in checkpoints:
                    checkpoints.append(f.name)
            checkpoints.sort()

    return {
        "checkpoints": checkpoints,
        "unet_models": _scan_gguf_image_models(comfyui_models_dir),
        "directory": str(ckpt_dir or ""),
    }


@router.get("/comfyui/loras")
async def list_comfyui_loras() -> dict:
    """List available LoRA files from ComfyUI's loras folder (T-PLT-153).

    Mirrors ``list_comfyui_checkpoints``: a plain folder scan, sorted, so
    the Image Generation page can offer the same files ComfyUI's own
    LoraLoader would accept.
    """
    comfyui_models_dir = _cu.resolve_models_dir()
    lora_dir = comfyui_models_dir / "loras" if comfyui_models_dir else None

    loras: list[str] = []
    if lora_dir is not None and lora_dir.exists():
        loras = sorted(f.name for f in lora_dir.iterdir() if f.suffix in (".safetensors", ".ckpt"))

    return {
        "loras": loras,
        "directory": str(lora_dir or ""),
    }


@router.post("/comfyui/loras/download")
async def download_comfyui_lora(request: Request) -> dict:
    """Download a LoRA from Civitai into ComfyUI's loras folder.

    Accepts either:
    - {"model_version_id": 12345} — Civitai model version ID
    - {"url": "https://civitai.com/api/download/models/12345"} — direct download URL

    Returns the saved filename and size. Civitai creators can require login;
    those LoRAs return a 401.
    """
    import re

    body = await request.json()
    model_version_id = body.get("model_version_id")
    url = body.get("url")

    if not model_version_id and not url:
        raise HTTPException(status_code=400, detail="Either model_version_id or url is required")

    if model_version_id:
        url = f"https://civitai.com/api/download/models/{model_version_id}"

    comfyui_models_dir = _cu.resolve_models_dir()
    lora_dir = comfyui_models_dir / "loras" if comfyui_models_dir else None

    if lora_dir is None:
        raise HTTPException(status_code=500, detail="ComfyUI models directory not found")

    lora_dir.mkdir(parents=True, exist_ok=True)

    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers={"User-Agent": "Mozilla/5.0"}) as resp:
            if resp.status == 401:
                raise HTTPException(
                    status_code=401,
                    detail="Civitai requires login for this LoRA (creator gated download)",
                )
            if resp.status != 200:
                raise HTTPException(
                    status_code=resp.status, detail=f"Download failed: HTTP {resp.status}"
                )

            # Get filename from Content-Disposition header
            filename = None
            cd = resp.headers.get("Content-Disposition", "")
            if cd:
                match = re.search(r'filename[^;=\n]*=(([\'"])(.*?)\2|[^\n;]*)', cd)
                if match:
                    filename = match.group(3) or match.group(1)

            if not filename:
                filename = url.split("/")[-1].split("?")[0]
                if not filename or not filename.endswith((".safetensors", ".ckpt")):
                    filename = f"lora_{model_version_id or 'unknown'}.safetensors"

            # Sanitize filename
            filename = "".join(c for c in filename if c.isalnum() or c in "._- ")

            out_path = lora_dir / filename

            # Avoid overwriting existing files
            counter = 1
            stem = out_path.stem
            suffix = out_path.suffix
            while out_path.exists():
                out_path = lora_dir / f"{stem}_{counter}{suffix}"
                counter += 1

            total = 0
            with open(out_path, "wb") as f:
                async for chunk in resp.content.read_chunked():
                    f.write(chunk)
                    total += len(chunk)

            return {
                "filename": out_path.name,
                "path": str(out_path),
                "size_mb": round(total / 1e6, 1),
                "url": url,
            }


def _scan_gguf_image_models(models_dir) -> list[str]:
    """GGUF UNet weights usable for still-image txt2img.

    Scans unet/, unet_gguf/ and diffusion_models/ for ``.gguf`` files that
    pass the shared ``is_image_checkpoint`` filter (drops wan/ltx/hunyuan
    video+3D weights). Dedupes by filename across the three dirs.
    """
    if models_dir is None:
        return []
    from ..adapters.comfyui import is_image_checkpoint

    found: list[str] = []
    seen: set[str] = set()
    for sub in ("unet", "unet_gguf", "diffusion_models"):
        directory = models_dir / sub
        if not directory.is_dir():
            continue
        for f in sorted(directory.rglob("*")):
            if f.suffix.lower() != ".gguf" or f.name in seen:
                continue
            if not is_image_checkpoint(f.name):
                continue
            seen.add(f.name)
            found.append(f.name)
    return sorted(found)


ANIMATEDIFF_DIRS = ("animatediff", "animatediff_models", "animatediff_motion_lora")
VIDEO_MODEL_SUFFIXES = (".safetensors", ".ckpt")
VIDEO_DIFFUSION_SUFFIXES = (".safetensors", ".ckpt", ".gguf")
VIDEO_DIFFUSION_KEYWORDS = ("wan", "video", "animate", "motion", "ti2v", "ltx", "i2v")
# LatentSync checkpoint lives outside ComfyUI's models/ dir (it's a sibling
# of the ComfyUI directory).  Name filter so we don't pick up unrelated .pt
# files (e.g. whisper/tiny.pt).
LATENT_SYNC_DIR_NAME = "LatentSync"
LATENT_SYNC_CHECKPOINT_NAME = "latentsync_unet.pt"
LATENT_SYNC_VRAM_MB = 8192  # fits at the 8 GB floor
# Wan variants that fit in 8 GB, and those that need CPU offload.
WAN_SMALL_VARIANTS = (
    "wan2_1_t2v_1_3b",
    "wan2_1_fun_inp_1_3b",
    "wan_ti2v_5b_gguf_q4",
    "wan_ti2v_5b_gguf_q5",
)
WAN_OFFLOAD_VARIANTS = (
    "wan_ti2v_5b_gguf_q4",
    "wan_ti2v_5b_gguf_q5",
    "wan2_1_fun_inp_1_3b",
)
WAN_VARIANT_LABELS = {
    "wan_ti2v_5b_gguf_q4": "gguf_q4",
    "wan_ti2v_5b_gguf_q5": "gguf_q5",
    "wan2_1_t2v_1_3b": "1.3B",
    "wan2_1_fun_inp_1_3b": "1.3B",
}


def _wan_variant_fields(name: str) -> dict[str, Any]:
    """VRAM badges for a Wan model, via the shared tier classifier.
    Extracted from `get_video_models`, where the if/elif chain sat four levels
    deep inside two nested loops. The classifier (core/model_tiers.py) is the
    single source of truth, so the frontend 8 GB badges and the adapter workflow
    routing cannot disagree.
    """
    tier = classify_model_variant(name)
    vram = VRAM_REQUIREMENTS.get(tier, {})
    return {
        "variant": WAN_VARIANT_LABELS.get(tier, "fp16"),
        "supports_8gb": tier in WAN_SMALL_VARIANTS,
        "requires_cpu_offload": tier in WAN_OFFLOAD_VARIANTS,
        "vram_mb": vram.get("recommended_mb", 20000),
    }


def _scan_model_dir(
    directory,
    root,
    suffixes: tuple[str, ...],
    min_size: int,
    entry_type: str,
    *,
    keyword_filter: bool = False,
) -> list[dict[str, Any]]:
    """Collect model files under `directory`, one level of logic instead of five."""
    found: list[dict[str, Any]] = []
    if not directory.exists():
        return found
    for f in sorted(directory.rglob("*")):
        if f.suffix not in suffixes or f.stat().st_size <= min_size:
            continue
        name_lower = f.name.lower()
        if keyword_filter and not any(kw in name_lower for kw in VIDEO_DIFFUSION_KEYWORDS):
            continue
        entry: dict[str, Any] = {
            "name": f.name,
            "path": str(f.relative_to(root)),
            "type": entry_type,
            "size_mb": round(f.stat().st_size / (1024 * 1024), 1),
        }
        if keyword_filter and "wan" in name_lower:
            entry.update(_wan_variant_fields(f.name))
        found.append(entry)
    return found


@router.get("/comfyui/video-models")
async def get_video_models() -> dict:
    """Get video generation models including motion modules and checkpoints."""
    comfyui_models_dir = _cu.resolve_models_dir()
    if not comfyui_models_dir:
        return {"video_models": []}
    video_models: list[dict[str, Any]] = []
    # AnimateDiff motion modules and LoRAs.
    for subdir in ANIMATEDIFF_DIRS:
        video_models.extend(
            _scan_model_dir(
                comfyui_models_dir / subdir,
                comfyui_models_dir,
                VIDEO_MODEL_SUFFIXES,
                1024,
                "motion_lora" if "lora" in subdir else "motion_module",
            )
        )
    # AnimateDiff-Evolved keeps its official camera-motion LoRA pack under
    # custom_nodes/, outside models/. Scan it too so all installed LoRAs are
    # selectable; paths are relative to the ComfyUI root for these entries.
    ade_lora_dir = (
        comfyui_models_dir.parent / "custom_nodes" / "ComfyUI-AnimateDiff-Evolved" / "motion_lora"
    )
    if ade_lora_dir.is_dir():
        video_models.extend(
            _scan_model_dir(
                ade_lora_dir,
                comfyui_models_dir.parent,
                VIDEO_MODEL_SUFFIXES,
                1024,
                "motion_lora",
            )
        )
    # Diffusion models that look video-related.
    video_models.extend(
        _scan_model_dir(
            comfyui_models_dir / "diffusion_models",
            comfyui_models_dir,
            VIDEO_DIFFUSION_SUFFIXES,
            1024 * 1024,
            "diffusion_model",
            keyword_filter=True,
        )
    )
    # Checkpoints that look video-related (kandinsky i2v, kandinsky checkpoints,
    # and other video checkpoints live here but are not SD-family image models).
    video_models.extend(
        _scan_model_dir(
            comfyui_models_dir / "checkpoints",
            comfyui_models_dir,
            VIDEO_DIFFUSION_SUFFIXES,
            1024 * 1024,
            "diffusion_model",
            keyword_filter=True,
        )
    )
    # LatentSync checkpoint lives outside ComfyUI's models/ directory
    # (it's a sibling of the ComfyUI directory).  Discover it explicitly so it
    # appears in the video model selector for Lip Sync mode.
    comfyui_root = comfyui_models_dir.parent
    latent_sync_dir = comfyui_root / LATENT_SYNC_DIR_NAME / "checkpoints"
    latent_sync_path = latent_sync_dir / LATENT_SYNC_CHECKPOINT_NAME
    if latent_sync_path.is_file():
        stat = latent_sync_path.stat()
        video_models.append(
            {
                "name": latent_sync_path.name,
                "path": str(latent_sync_path.relative_to(comfyui_root)),
                "type": "diffusion_model",
                "size_mb": round(stat.st_size / (1024 * 1024), 1),
                "variant": "latentsync",
                "supports_8gb": True,
                "requires_cpu_offload": False,
                "vram_mb": LATENT_SYNC_VRAM_MB,
            }
        )
    return {"video_models": video_models}


@router.post("/{service_name}/generate")
async def generate_image(service_name: str, request: ImageGenerationRequest) -> dict:
    """Generate an image using the specified backend"""
    logger.debug("generate_image called with service_name=%s", service_name)
    adapter = adapter_registry.get(service_name)
    logger.debug("adapter=%s", adapter)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown service: {service_name}")
    # Check health first
    if not await adapter.health_check():
        raise HTTPException(status_code=503, detail=f"Service {service_name} is not available")
    # Explicit LLM prompt enrichment -- only if user opts in via enrich_prompt=true
    if request.enrich_prompt and request.prompt and len(request.prompt.strip()) < 200:
        try:
            from ..core import ollama_client as _oc
            from ..core.text import strip_code_fences

            enrich_sys = (
                "You are a Stable Diffusion prompt engineer. Expand the user prompt into a "
                "detailed comma-separated style prompt under 180 characters and provide a negative_prompt. "
                "Use ONLY the input's visible subject and requested attributes. Do not invent brands, artists, "
                "logos, watermarks, or extra subjects. Return JSON with exactly two string fields: prompt and negative_prompt."
            )
            response_schema = {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string"},
                    "negative_prompt": {"type": "string"},
                },
                "required": ["prompt", "negative_prompt"],
                "additionalProperties": False,
            }
            c = await _oc.chat_content(
                [
                    {"role": "system", "content": enrich_sys},
                    {"role": "user", "content": request.prompt},
                ],
                model=config.default_model,
                timeout=15,
                think=False,
                extra={"format": response_schema, "options": {"temperature": 0.2, "num_ctx": 4096}},
            )
            if c:
                pj = json.loads(strip_code_fences(c))
                if pj.get("prompt"):
                    request.prompt = pj["prompt"][:300]
                if pj.get("negative_prompt"):
                    request.negative_prompt = pj["negative_prompt"][:500]
        except Exception:
            pass
    try:
        # Build params dict for adapter (single converter -- no drift)
        params = request.to_adapter_params()
        # Validate checkpoint - don't allow 3D/video models for image generation
        if request.ckpt_name:
            from ..adapters.comfyui import is_txt2img_checkpoint

            if not is_txt2img_checkpoint(request.ckpt_name):
                logger.warning(
                    f"Checkpoint '{request.ckpt_name}' is not suitable for image generation, ignoring"
                )
                params.pop("ckpt_name", None)

        # VRAM preflight: offload Ollama before ComfyUI generation to prevent OOM
        # on 8 GB cards where both models can't be resident simultaneously.
        from ..services.vram_manager import vram_manager

        vram_result = await vram_manager.begin_3d_generation()
        logger.debug("VRAM pre-ComfyUI generation: %s", vram_result)

        try:
            logger.debug("calling adapter.submit_only with params=%s", params)
            # Submit the prompt and get the prompt_id immediately
            prompt_id = await adapter.submit_only(params)
            logger.debug("prompt_id=%s", prompt_id)
            # Make sure the preview websocket listener is running so the
            # page's Live Preview receives decode frames for this prompt.
            _cu.ensure_preview_listener(config.comfyui_url)
            # Register the prompt with the completion watcher. The watcher
            # (not this request) calls end_3d_generation when ComfyUI history
            # shows a terminal state, so Ollama stays offloaded for the
            # render's whole duration instead of being reloaded seconds after
            # submit.
            async with _active_3d_prompts_lock:
                _active_3d_prompts.add(prompt_id)
            # Register with the job registry and mirror ComfyUI's own ws
            # progress into it, so /comfyui/progress/{prompt_id} has a step
            # source that does not depend on the preview-frame stream
            # (T-PLT-204).
            from ..services import comfy_jobs

            comfy_jobs.register("image", prompt_id)
            comfy_jobs.spawn_watcher("image", prompt_id, config.comfyui_url)
            return {
                "success": True,
                "prompt_id": prompt_id,
                "status": "started",
                "message": f"Generation started. Poll /api/integrations/comfyui/progress/{prompt_id} for progress.",
            }
        finally:
            # NOTE: end_3d_generation is NOT called here. It is called by the
            # completion watcher when ComfyUI history shows a terminal state.
            # Calling it here would reload Ollama seconds after submit, before
            # ComfyUI has even started sampling (T-PLT-168 defect).
            pass
    except Exception as e:
        logger.debug("exception in generate_image: %s", e)
        logger.error("Generate endpoint error: %s", e, exc_info=True)
        # Ensure Ollama is reloaded even on error when begin ran but submit
        # never returned a prompt_id (nothing to watch).
        try:
            await vram_manager.end_3d_generation()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e)) from e


def _registry_step_progress(prompt_id: str) -> tuple[int, int] | None:
    """Step counts for a prompt from the comfy_jobs registry watcher.

    The registry mirrors ComfyUI's own ws progress events for prompts the
    submit endpoints registered (T-PLT-204); it is the progress endpoint's
    fallback when the preview-stream cache has nothing.
    """
    from ..services import comfy_jobs

    reg = comfy_jobs.progress_for(prompt_id)
    if reg and reg.get("max"):
        return int(reg.get("value") or 0), int(reg["max"])
    return None


@router.get("/comfyui/progress/{prompt_id}")
async def get_progress(prompt_id: str) -> dict:
    """Get generation progress for a prompt."""
    base_url = config.comfyui_url
    try:
        queue_data = await _cu.fetch_queue(base_url)
        if not queue_data:
            return {
                "status": "error",
                "prompt_id": prompt_id,
                "error": "Queue endpoint unavailable",
            }
        # Check if prompt is in running queue (both queue shapes)
        running = queue_data.get("queue_running", queue_data.get("running", []))
        for item in running:
            item_id = (
                item[1]
                if isinstance(item, (list, tuple)) and len(item) > 1
                else (
                    item.get("task_id", item.get("id", item.get("prompt_id")))
                    if isinstance(item, dict)
                    else None
                )
            )
            if item_id == prompt_id:
                hist_data = await _cu.fetch_history(base_url, prompt_id, timeout=3)
                step, total_steps = 0, 0
                if prompt_id in hist_data:
                    exec_meta = hist_data[prompt_id].get("execution_metadata", {})
                    step = exec_meta.get("step", 0)
                    total_steps = exec_meta.get("steps", 0)
                # History metadata only exists after the run; the preview
                # stream carries the live step while sampling (T-PLT-160).
                live_progress = _cu.get_preview_progress(prompt_id)
                if live_progress is None:
                    # Fall back to the registry's ws watcher (T-PLT-204):
                    # the preview stream is a single fragile source, and
                    # when it had nothing this endpoint used to report
                    # step 0 of 0 for the whole run, leaving the page's
                    # progress bar flat while the render ran.
                    live_progress = _registry_step_progress(prompt_id)
                if live_progress is not None:
                    step, total_steps = live_progress
                return {
                    "status": "running",
                    "prompt_id": prompt_id,
                    "step": step,
                    "total_steps": total_steps,
                }
        # Check if prompt is in pending queue
        pending = queue_data.get("queue_pending", queue_data.get("queued", []))
        for item in pending:
            item_id = (
                item[1]
                if isinstance(item, (list, tuple)) and len(item) > 1
                else (
                    item.get("task_id", item.get("id", item.get("prompt_id")))
                    if isinstance(item, dict)
                    else None
                )
            )
            if item_id == prompt_id:
                return {
                    "status": "pending",
                    "prompt_id": prompt_id,
                    "queue_position": item[0]
                    if isinstance(item, (list, tuple)) and len(item) > 0
                    else 0,
                }
        # Check history for completed
        history = await _cu.fetch_history(base_url, prompt_id)
        if prompt_id in history:
            entry = history[prompt_id]
            status_info = entry.get("status", {})
            if status_info.get("status_str") == "error":
                return {
                    "status": "error",
                    "prompt_id": prompt_id,
                    "error": status_info.get("message", "Unknown error"),
                }
            return {
                "status": "completed",
                "prompt_id": prompt_id,
                "outputs": list(entry.get("outputs", {}).keys()),
            }
        return {
            "status": "unknown",
            "prompt_id": prompt_id,
        }
    except Exception as e:
        return {
            "status": "error",
            "prompt_id": prompt_id,
            "error": str(e),
        }


@router.get("/comfyui/active-progress")
async def get_active_progress(kind: str = "gen3d") -> dict:
    """Progress of in-flight ComfyUI prompts registered by blocking endpoints.

    Surfaces like 3D generation and upscale submit a workflow and block on a
    single POST, so the frontend cannot know the prompt_id up front. Those
    services register their prompt via app.services.comfy_jobs; this resolves
    the oldest still-active one (ComfyUI runs its queue FIFO) and reports the
    same status shape as /comfyui/progress/{prompt_id}.
    """
    from ..services import comfy_jobs

    candidates = comfy_jobs.entries(kind)
    if not candidates:
        return {"status": "idle", "kind": kind}
    last: dict = {"status": "unknown", "kind": kind}
    for job in candidates:
        result = await get_progress(job["prompt_id"])
        last = {**result, "kind": kind, "started_at": job["started_at"]}
        prog = job.get("progress") or {}
        if prog.get("max"):
            last["step"] = prog.get("value")
            last["total_steps"] = prog.get("max")
            last["percent"] = round(100 * (prog.get("value") or 0) / prog["max"])
        if result.get("status") in ("pending", "running"):
            return last
    return last


@router.get("/comfyui/preview/{prompt_id}")
async def get_preview(prompt_id: str) -> dict:
    """Get the latest intermediate preview image for a running prompt."""
    base_url = config.comfyui_url
    # Live frames from the preview websocket stream (T-PLT-160). History,
    # the fallback below, is only written after the prompt finishes, so it
    # can never answer mid-run.
    live = _cu.get_preview_frame(prompt_id)
    if live is not None:
        return {
            "filename": f"live-frame-{live['seq']}",
            "live": True,
            "seq": live["seq"],
            "step": live.get("step", 0),
            "total_steps": live.get("total_steps", 0),
            "content_type": live.get("content_type", "image/jpeg"),
        }
    try:
        history = await _cu.fetch_history(base_url, prompt_id)
        if not history:
            return {"error": "History not available"}
        if prompt_id not in history:
            return {"error": "Prompt not found in history"}
        entry = history[prompt_id]
        outputs = entry.get("outputs", {})
        # Find the latest preview image
        for node_id, output in outputs.items():
            if "images" in output:
                for img in output["images"]:
                    filename = img.get("filename")
                    if filename:
                        return {
                            "filename": filename,
                            "subfolder": img.get("subfolder", ""),
                            "type": img.get("type", "output"),
                            "node_id": node_id,
                        }
        return {"error": "No preview available"}
    except Exception as e:
        return {"error": str(e)}


@router.get("/comfyui/frame/{prompt_id}")
async def get_preview_frame(prompt_id: str) -> Response:
    """Serve the newest live preview frame captured for a running prompt."""
    frame = _cu.get_preview_frame(prompt_id)
    if frame is None:
        raise HTTPException(status_code=404, detail="No live preview frame yet")
    return Response(
        content=frame["image"],
        media_type=frame.get("content_type", "image/jpeg"),
    )


@router.get("/comfyui/result/{prompt_id}")
async def get_result(prompt_id: str) -> dict:
    """Get the final result for a completed prompt.

    Returns the output image filename, prompt_id, and seed so the frontend
    can display the generated image. Mirrors the shape the frontend's
    ``ResultPollPayload`` expects: { status, output_path, prompt_id, seed }.
    """
    base_url = config.comfyui_url
    try:
        history = await _cu.fetch_history(base_url, prompt_id)
        if not history:
            return {
                "status": "unknown",
                "prompt_id": prompt_id,
                "error": "History not available",
            }
        if prompt_id not in history:
            return {
                "status": "unknown",
                "prompt_id": prompt_id,
                "error": "Prompt not found in history",
            }
        entry = history[prompt_id]
        status_info = entry.get("status", {})
        if status_info.get("status_str") == "error":
            return {
                "status": "error",
                "prompt_id": prompt_id,
                "error": status_info.get("message", "Unknown error"),
            }
        # Extract output from history outputs. Image nodes report under
        # ``outputs[].images``; video nodes (AnimateDiff / Wan / LTX) report
        # under ``outputs[].videos``. Prefer images, fall back to videos.
        outputs = entry.get("outputs", {})
        output_path = None
        for _node_id, output in outputs.items():
            if isinstance(output, dict) and "images" in output:
                for img in output["images"]:
                    filename = img.get("filename") if isinstance(img, dict) else None
                    if filename:
                        output_path = filename
                        break
            if output_path:
                break
        if not output_path:
            for _node_id, output in outputs.items():
                if isinstance(output, dict) and "videos" in output:
                    for vid in output["videos"]:
                        filename = vid.get("filename") if isinstance(vid, dict) else None
                        if filename:
                            output_path = filename
                            break
                if output_path:
                    break
        # Extract seed from KSampler node inputs in the stored prompt
        seed = 0
        prompt_data = entry.get("prompt", {})
        if isinstance(prompt_data, dict):
            for _node_id, node in prompt_data.items():
                if isinstance(node, dict) and node.get("class_type") == "KSampler":
                    inputs = node.get("inputs", {})
                    if isinstance(inputs, dict):
                        seed = inputs.get("seed", 0)
                        break
        if output_path:
            return {
                "status": "completed",
                "output_path": output_path,
                "prompt_id": prompt_id,
                "seed": seed,
            }
        return {
            "status": "completed",
            "prompt_id": prompt_id,
            "error": "No output image found",
        }
    except Exception as e:
        return {
            "status": "error",
            "prompt_id": prompt_id,
            "error": str(e),
        }


@router.get("/comfyui/view/{prompt_id}/{filename}")
async def view_preview(
    request: Request,
    prompt_id: str,
    filename: str,
    subfolder: str = "",
    # ``type`` is ComfyUI's own query param name (output/temp/input); aliased
    # here so the Python parameter does not shadow the builtin.
    media_type: str = Query(default="output", alias="type"),
):
    """Proxy endpoint to serve preview images from ComfyUI.

    ``subfolder`` and ``type`` let the caller resolve previews that do not
    live in the output root - e.g. latent previews saved under ``temp``.
    """
    from urllib.parse import unquote

    from fastapi.responses import StreamingResponse

    base_url = config.comfyui_url
    try:
        decoded_filename = _cu.sanitize_filename(unquote(filename))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    try:
        session = await _cu.get_shared_session()
        async with session.get(
            f"{base_url.rstrip('/')}/view",
            params=_cu.view_params(decoded_filename, subfolder=subfolder, file_type=media_type),
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=resp.status, detail="Image not found")
            origin = request.headers.get("origin", "*")
            content_type = resp.content_type or "image/png"
            chunks = [chunk async for chunk in resp.content.iter_any()]

        async def stream_generator():
            for chunk in chunks:
                yield chunk

        return StreamingResponse(
            stream_generator(),
            media_type=content_type,
            headers={"Access-Control-Allow-Origin": origin},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch image: {e}") from e


@router.post("/{service_name}/generate-video")
async def generate_video(service_name: str, request: VideoGenerationRequest) -> dict:
    """Generate a video using AnimateDiff via ComfyUI"""
    # Video generation only supported by ComfyUI
    if service_name != "comfyui":
        raise HTTPException(status_code=400, detail="Video generation is only supported by ComfyUI")
    adapter = adapter_registry.get(service_name)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown service: {service_name}")
    # Check health first
    if not await adapter.health_check():
        raise HTTPException(status_code=503, detail=f"Service {service_name} is not available")
    # Explicit LLM prompt enrichment -- only if user opts in via enrich_prompt=true
    if request.enrich_prompt and request.prompt and len(request.prompt.strip()) < 200:
        try:
            from ..core import ollama_client as _oc
            from ..core.text import strip_code_fences

            enrich_sys = (
                "You are a video prompt engineer. Expand the user prompt into a "
                "detailed comma-separated style prompt under 180 characters and provide a negative_prompt. "
                "Use ONLY the input's visible subject and requested attributes. Do not invent brands, artists, "
                "logos, watermarks, or extra subjects. Return JSON with exactly two string fields: prompt and negative_prompt."
            )
            response_schema = {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string"},
                    "negative_prompt": {"type": "string"},
                },
                "required": ["prompt", "negative_prompt"],
                "additionalProperties": False,
            }
            c = await _oc.chat_content(
                [
                    {"role": "system", "content": enrich_sys},
                    {"role": "user", "content": request.prompt},
                ],
                model=config.default_model,
                timeout=15,
                think=False,
                extra={"format": response_schema, "options": {"temperature": 0.2, "num_ctx": 4096}},
            )
            if c:
                pj = json.loads(strip_code_fences(c))
                if pj.get("prompt"):
                    request.prompt = pj["prompt"][:300]
                if pj.get("negative_prompt"):
                    request.negative_prompt = pj["negative_prompt"][:500]
        except Exception:
            pass
    try:
        # VRAM preflight: offload Ollama before ComfyUI video generation
        from ..services.vram_manager import vram_manager

        vram_result = await vram_manager.begin_3d_generation()
        logger.debug("VRAM pre-ComfyUI video generation: %s", vram_result)

        try:
            result = await adapter.generate(request.to_adapter_params())
            return {
                "success": True,
                "output_path": result.get("video_path"),
                "seed": result.get("seed"),
                "prompt_id": result.get("prompt_id"),
                "message": result.get(
                    "info", f"Video generated: {request.num_frames} frames @ {request.fps}fps"
                ),
            }
        finally:
            # VRAM postflight: reload Ollama after ComfyUI video generation
            from ..services.vram_manager import vram_manager

            vram_cleanup = await vram_manager.end_3d_generation()
            logger.debug("VRAM post-ComfyUI video generation: %s", vram_cleanup)
    except Exception as e:
        # Ensure Ollama is reloaded even on error
        try:
            from ..services.vram_manager import vram_manager

            await vram_manager.end_3d_generation()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/{service_name}/submit-video")
async def submit_video(service_name: str, request: VideoGenerationRequest) -> dict:
    """Submit a video generation and return the prompt_id immediately.

    Splits the synchronous /generate-video render into submit + poll:
    this endpoint submits the workflow to ComfyUI, registers the prompt_id
    with the completion watcher, and returns without waiting for the render.
    The frontend polls /comfyui/progress/{prompt_id} and
    /comfyui/result/{prompt_id} for progress and artifacts.

    Unlike /generate-video, Ollama stays offloaded for the whole render because
    end_3d_generation is called only by the completion watcher (not here).
    """
    if service_name != "comfyui":
        raise HTTPException(status_code=400, detail="Video generation is only supported by ComfyUI")
    adapter = adapter_registry.get(service_name)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown service: {service_name}")
    if not await adapter.health_check():
        raise HTTPException(status_code=503, detail=f"Service {service_name} is not available")

    try:
        # VRAM preflight: offload Ollama before ComfyUI video generation
        from ..services.vram_manager import vram_manager

        vram_result = await vram_manager.begin_3d_generation()
        logger.debug("VRAM pre-ComfyUI video submit: %s", vram_result)

        try:
            params = request.to_adapter_params()
            prompt_id = await adapter.submit_only(params)
            logger.debug("Video submit prompt_id=%s", prompt_id)
            # Make sure the preview websocket listener is running so the
            # page's Live Preview receives decode frames for this prompt.
            _cu.ensure_preview_listener(config.comfyui_url)
            # Register the prompt with the completion watcher.
            async with _active_3d_prompts_lock:
                _active_3d_prompts.add(prompt_id)
            # Same registry + ws progress mirror as image submit (T-PLT-204).
            from ..services import comfy_jobs

            comfy_jobs.register("video", prompt_id)
            comfy_jobs.spawn_watcher("video", prompt_id, config.comfyui_url)
            return {
                "success": True,
                "prompt_id": prompt_id,
                "status": "started",
                "message": (
                    f"Video generation started. Poll /api/integrations/comfyui/progress/{prompt_id} "
                    f"and /api/integrations/comfyui/result/{prompt_id}."
                ),
            }
        finally:
            # NOTE: end_3d_generation is NOT called here. It is called by the
            # completion watcher when ComfyUI history shows a terminal state,
            # so Ollama stays offloaded for the render's whole duration.
            pass
    except Exception as e:
        logger.error("Submit-video endpoint error: %s", e, exc_info=True)
        try:
            await vram_manager.end_3d_generation()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/comfyui/cancel/{prompt_id}")
async def cancel_video(prompt_id: str) -> dict:
    """Cancel a specific submitted video generation by prompt_id.

    Tries ``cancel_prompt`` first (for prompts still queued in ComfyUI's
    FIFO), then falls back to ``interrupt_current`` (for prompts already
    executing). Returns whether the cancel was accepted and which method
    was used.
    """
    base_url = config.comfyui_url
    try:
        cancelled = await _cu.cancel_prompt(base_url, prompt_id)
        if cancelled:
            return {
                "cancelled": True,
                "prompt_id": prompt_id,
                "method": "queue_delete",
            }
        # Not in queue — it may be running. Try to interrupt it.
        interrupted = await _cu.interrupt_current(base_url)
        return {
            "cancelled": interrupted,
            "prompt_id": prompt_id,
            "method": "interrupt" if interrupted else "not_found",
        }
    except Exception as e:
        logger.error("Cancel-video endpoint error: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail=f"Cancel failed: {e}") from e


@router.post("/comfyui/upload-image")
async def upload_image_to_comfyui(request: Request) -> dict:
    """Upload an image to ComfyUI's ``input/`` directory for I2V workflows.

    Accepts multipart/form-data with an ``image`` field. Saves the file to
    ComfyUI's input/ directory via the /upload/image endpoint so that
    LoadImage nodes can reference it by filename.

    Optional ``width``/``height`` form fields declare the generation
    dimensions: when either is present the image is resized to them
    (GPU via CudaImageProcessor, CPU fallback) and uploaded as PNG;
    absent both, the uploaded bytes pass through unchanged (T-PLT-48).

    Returns the uploaded filename and ComfyUI's response.
    """
    form = await request.form()
    image_file = form.get("image")
    if image_file is None:
        raise HTTPException(status_code=400, detail="No image field in request")

    def _opt_dim(name: str) -> int | None:
        raw = form.get(name)
        if raw is None or raw == "":
            return None
        try:
            value = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=400, detail=f"{name} must be a positive integer"
            ) from None
        if value <= 0:
            raise HTTPException(status_code=400, detail=f"{name} must be a positive integer")
        return value

    width = _opt_dim("width")
    height = _opt_dim("height")

    # Read the uploaded bytes
    upload_file = cast("UploadFile", image_file)
    image_bytes = await upload_file.read()
    filename = upload_file.filename or "uploaded.png"

    if width is not None or height is not None:
        try:
            image_bytes = prepare_image_for_comfyui(image_bytes, width=width, height=height)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Image prep failed: {exc}") from exc
        filename = Path(filename).with_suffix(".png").name

    # Upload the (possibly prepped) bytes directly — they are already
    # in memory, so no temp-file round-trip (T-PLT-134).
    base_url = config.comfyui_url
    try:
        result = await _cu.upload_image_bytes(base_url, image_bytes, filename=filename)
    except Exception as exc:
        # ComfyUI offline or upload rejected — plain 503, no stack trace.
        raise HTTPException(
            status_code=503,
            detail=f"ComfyUI upload unavailable: {exc}",
        ) from exc
    return {
        "success": True,
        "filename": result.get("name", filename),
        "comfyui_response": result,
        "message": f"Image uploaded to ComfyUI input directory: {result.get('name', filename)}",
    }


@router.post("/comfyui/upload-audio")
async def upload_audio_to_comfyui(request: Request) -> dict:
    """Upload an audio file to ComfyUI's ``input/`` directory for LoadAudio nodes.

    Accepts multipart/form-data with an ``audio`` field.
    """
    form = await request.form()
    audio_file = form.get("audio")
    if audio_file is None:
        raise HTTPException(status_code=400, detail="No audio field in request")

    upload_file = cast("UploadFile", audio_file)
    audio_bytes = await upload_file.read()
    filename = upload_file.filename or "uploaded_audio.wav"

    import tempfile

    with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        base_url = config.comfyui_url
        try:
            result = await _cu.upload_audio(base_url, tmp_path)
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"ComfyUI upload unavailable: {exc}",
            ) from exc
        return {
            "success": True,
            "filename": result.get("name", filename),
            "comfyui_response": result,
            "message": f"Audio uploaded to ComfyUI input directory: {result.get('name', filename)}",
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@router.post("/comfyui/upload-video")
async def upload_video_to_comfyui(request: Request) -> dict:
    """Upload a video file to ComfyUI's ``input/`` directory for LoadVideo nodes.

    Accepts multipart/form-data with a ``video`` field.
    """
    form = await request.form()
    video_file = form.get("video")
    if video_file is None:
        raise HTTPException(status_code=400, detail="No video field in request")

    upload_file = cast("UploadFile", video_file)
    video_bytes = await upload_file.read()
    filename = upload_file.filename or "uploaded_video.mp4"

    import tempfile

    with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=False) as tmp:
        tmp.write(video_bytes)
        tmp_path = tmp.name

    try:
        base_url = config.comfyui_url
        try:
            result = await _cu.upload_video(base_url, tmp_path)
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"ComfyUI upload unavailable: {exc}",
            ) from exc
        return {
            "success": True,
            "filename": result.get("name", filename),
            "comfyui_response": result,
            "message": f"Video uploaded to ComfyUI input directory: {result.get('name', filename)}",
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@router.post("/{service_name}/job")
async def queue_image_job(service_name: str, request: ImageGenerationRequest) -> dict:
    """Queue an image generation job"""
    job = await queue_manager.enqueue(
        JobCreateRequest(
            job_type=JobType.IMAGE_GENERATION,
            params={
                "service": service_name,
                **request.to_adapter_params(),
            },
        )
    )
    return {"job_id": job.id, "status": job.status}


@router.post("/comfyui/run-times")
async def record_comfyui_run_time(
    prompt_id: str,
    workflow_type: str = "image",
    model_name: str = "",
    model_variant: str = "",
    seed: int = 0,
    steps: int = 0,
    cfg: float = 0.0,
    width: int = 0,
    height: int = 0,
    num_frames: int = 0,
    fps: int = 0,
    duration_seconds: float = 0.0,
    comfyui_execution_time: float = 0.0,
    status: str = "completed",
    error_message: str = "",
) -> dict:
    """Record a ComfyUI generation run's performance metrics.

    Called by the ComfyUI adapter after a generation completes so the studio
    can track how long different models, workflows, and settings take over time.
    """
    # Reject placeholder/invalid prompt_ids before they reach the service layer
    if not prompt_id or prompt_id in ("prompt-id", "unknown", "None"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid prompt_id: {prompt_id!r}. Must be a real ComfyUI prompt ID.",
        )

    run_id = record_comfyui_run(
        prompt_id=prompt_id,
        workflow_type=workflow_type,
        model_name=model_name,
        model_variant=model_variant,
        seed=seed,
        steps=steps,
        cfg=cfg,
        width=width,
        height=height,
        num_frames=num_frames,
        fps=fps,
        duration_seconds=duration_seconds,
        comfyui_execution_time=comfyui_execution_time,
        status=status,
        error_message=error_message,
    )
    return {"run_id": run_id, "status": "recorded"}


@router.get("/comfyui/run-times")
async def list_comfyui_run_times(
    limit: int = 50,
    offset: int = 0,
    workflow_type: str | None = None,
    model_name: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
) -> dict:
    """Query historical ComfyUI run records with optional filters.

    Returns runs ordered by created_at descending (newest first).
    """
    runs = get_comfyui_run_history(
        limit=limit,
        offset=offset,
        workflow_type=workflow_type,
        model_name=model_name,
        start_date=start_date,
        end_date=end_date,
        status=status,
    )
    return {"runs": runs, "count": len(runs), "limit": limit, "offset": offset}


@router.get("/comfyui/run-times/stats")
async def get_comfyui_run_stats(
    days: int = 30,
    workflow_type: str | None = None,
    model_name: str | None = None,
) -> dict:
    """Compute aggregate performance statistics for ComfyUI runs.

    Returns average, min, max, p95 duration, count, and per-model breakdown
    for completed runs within the given lookback window.
    """
    return get_comfyui_performance_stats(
        days=days, workflow_type=workflow_type, model_name=model_name
    )
