"""
3D generation API routes.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, field_validator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/3d", tags=["3D Generation"])


class Gen3DGenerateRequest(BaseModel):
    """Request for generating a 3D model from text."""

    prompt: str
    output_name: str | None = None
    steps: int = 15
    seed: int = 42
    cfg: float = 7.0
    model: str | None = None
    role: str | None = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str | None) -> str | None:
        if v is not None and v not in ("hero", "mid", "background", "far"):
            raise ValueError("role must be one of: hero, mid, background, far")
        return v

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("prompt must not be empty")
        if len(v) > 2000:
            raise ValueError("prompt must be at most 2000 characters")
        return v

    @field_validator("output_name")
    @classmethod
    def validate_output_name(cls, v: str | None) -> str | None:
        if v is not None and len(v) > 200:
            raise ValueError("output_name must be at most 200 characters")
        return v

    @field_validator("steps")
    @classmethod
    def validate_steps(cls, v: int) -> int:
        # Matches the 5-50 slider on the 3D page; distilled variants want low values.
        if v < 1 or v > 50:
            raise ValueError("steps must be between 1 and 50")
        return v

    @field_validator("seed")
    @classmethod
    def validate_seed(cls, v: int) -> int:
        if v < 0:
            raise ValueError("seed must be >= 0")
        return v

    @field_validator("cfg")
    @classmethod
    def validate_cfg(cls, v: float) -> float:
        if v < 0.0 or v > 30.0:
            raise ValueError("cfg must be between 0.0 and 30.0")
        return v


def _resolve_backend(model: str | None) -> str:
    """Map a frontend model id (e.g. 'hunyuan3d-2mini-fast') to a backend key.

    Returns DEFAULT_BACKEND for empty input; raises HTTPException for names
    that are not real backends so a typo can't silently run the default.
    """
    from ..services.gen3d.gen3d_service import DEFAULT_BACKEND, MODEL_BACKENDS

    key = (model or "").strip().lower().replace("-", "_")
    if not key:
        return DEFAULT_BACKEND
    if key not in MODEL_BACKENDS:
        raise HTTPException(status_code=400, detail=f"Unknown 3D backend '{model}'")
    return key


@router.get("/status")
async def gen3d_status() -> dict:
    """3D generation service status."""
    import asyncio

    from ..services.gen3d.gen3d_service import gen3d_service
    from ..services.vram_manager import vram_manager

    # get_status makes blocking ComfyUI HTTP calls (system_stats,
    # object_info) — keep them off the event loop.
    status = await asyncio.to_thread(gen3d_service.get_status)

    # Add VRAM context so the frontend can show Ollama offload status
    # during 3D generation.
    try:
        vram = await vram_manager.get_vram_status()
        status["vram"] = {
            "available": vram.get("available", False),
            "free_mb": vram.get("free_mb", vram.get("memory_free_mb", 0)),
            "total_mb": vram.get("total_mb", vram.get("memory_total_mb", 0)),
            "memory_percent": vram.get("percent", vram.get("memory_percent", 0)),
        }
    except Exception as exc:
        logger.debug("gen3d status: VRAM fetch failed: %s", exc)
        status["vram"] = {"available": False}

    return status


@router.get("/models")
async def gen3d_models() -> list[dict]:
    """List generated 3D models (newest first) for the sidebar 'Recent Models' panel."""
    import asyncio

    from ..services.gen3d.gen3d_service import gen3d_service

    # list_models repatriates orphaned ComfyUI exports (file copies) and
    # scans the output tree — blocking work that must not stall the loop.
    return await asyncio.to_thread(gen3d_service.list_models)


@router.post("/generate")
async def gen3d_generate(body: Gen3DGenerateRequest) -> dict:
    """Generate a 3D model from text prompt."""
    from ..services.gen3d.gen3d_service import gen3d_service
    from ..services.vram_manager import vram_manager

    async with vram_manager.work_lane("endpoint:/api/3d/generate"):
        return await gen3d_service.generate_from_text(
            prompt=body.prompt,
            output_name=body.output_name,
            steps=body.steps,
            seed=body.seed,
            cfg=body.cfg,
            backend=_resolve_backend(body.model),
            role=body.role,
        )


ALLOWED_REF_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_REF_IMAGE_BYTES = 15 * 1024 * 1024


class Gen3DIngestRequest(BaseModel):
    """Request to clean up an existing GLB/GLTF through the 3D pipeline."""

    path: str
    role: str | None = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str | None) -> str | None:
        if v is not None and v not in ("hero", "mid", "background", "far"):
            raise ValueError("role must be one of: hero, mid, background, far")
        return v

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("path must not be empty")
        if len(v) > 1000:
            raise ValueError("path must be at most 1000 characters")
        return v


@router.post("/ingest")
async def gen3d_ingest(body: Gen3DIngestRequest) -> dict:
    """Clean up an existing GLB/GLTF: decimate to the role's triangle cap,
    KTX2-compress textures, and validate against the asset budget.

    The source file is copied into the generated_3d output dir first, so
    the original is never modified. Texture generation runs under VRAM
    management (Ollama offloaded during Blender + toktx work). Runs in a
    thread to avoid blocking the loop.
    """
    from ..services.gen3d.gen3d_service import gen3d_service

    return await gen3d_service.ingest_existing_glb(body.path, body.role)


class SceneValidationRequest(BaseModel):
    """Request to validate a scene-spec/v0 document before engine startup."""

    spec: dict[str, Any]
    registries: dict[str, Any] | None = None
    analysis_features: list[str] | None = None


@router.post("/validate-scene")
async def gen3d_validate_scene(body: SceneValidationRequest) -> dict:
    """Validate a scene-spec/v0 document against budgets, references, and rules."""
    from ..services.scene_validation import load_budget_config, validate_scene_spec

    report = validate_scene_spec(
        body.spec,
        budgets=load_budget_config(),
        registries=body.registries,
        analysis_features=set(body.analysis_features) if body.analysis_features else None,
    )
    return report.to_dict()


def _sniff_image_type(head: bytes) -> str | None:
    """Return the real image MIME type from magic bytes, or None."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


@router.post("/generate-image")
async def gen3d_generate_image(
    file: UploadFile = File(...),
    steps: int = Query(15, ge=1, le=50),
    seed: int = Query(42, ge=0),
    output_name: str | None = Query(None, max_length=200),
    model: str | None = Query(None, max_length=100),
    role: str | None = Query(None, max_length=16),
) -> dict:
    """Generate a 3D model from a reference image (face/body lock source).

    Uploads the image to a temp file, runs the Hunyuan3D image-to-3D chain,
    then removes the temp file. Use this with a single anchor reference to
    keep AI-generated characters consistent (see knowledge library:
    character consistency method).
    """
    if file.content_type not in ALLOWED_REF_IMAGE_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported image type {file.content_type}; use PNG, JPEG, or WebP",
        )
    if role is not None and role not in ("hero", "mid", "background", "far"):
        raise HTTPException(
            status_code=400, detail="role must be one of: hero, mid, background, far"
        )
    # Early reject when the client declared a size (not authoritative, but free).
    if file.size is not None and file.size > MAX_REF_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Reference image exceeds 15 MB")
    suffix = Path(file.filename or "reference.png").suffix.lower() or ".png"
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        suffix = ".png"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = Path(tmp.name)
            head = b""
            size = 0
            while chunk := await file.read(1024 * 1024):
                if not head:
                    head = chunk[:16]
                size += len(chunk)
                if size > MAX_REF_IMAGE_BYTES:
                    raise HTTPException(status_code=413, detail="Reference image exceeds 15 MB")
                tmp.write(chunk)
        # content_type is client-supplied; the payload's magic bytes are authoritative.
        if _sniff_image_type(head) not in ALLOWED_REF_IMAGE_TYPES:
            raise HTTPException(
                status_code=415,
                detail="File content is not a valid PNG, JPEG, or WebP image",
            )
        from ..services.gen3d.gen3d_service import gen3d_service
        from ..services.vram_manager import vram_manager

        async with vram_manager.work_lane("endpoint:/api/3d/generate-image"):
            return await gen3d_service.generate_from_image(
                image_path=str(tmp_path),
                output_name=output_name,
                steps=steps,
                seed=seed,
                backend=_resolve_backend(model),
                role=role,
            )
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


@router.post("/generate-image-pipeline")
async def gen3d_generate_image_pipeline(
    file: UploadFile = File(...),
    steps: int = Query(15, ge=1, le=50),
    seed: int = Query(42, ge=0),
    output_name: str | None = Query(None, max_length=200),
    model: str | None = Query(None, max_length=100),
    role: str | None = Query(None, max_length=16),
    timeout: int = Query(1200, ge=60, le=1800),
) -> dict:
    """Generate a 3D model from a reference image using the local CLI pipeline.

    Runs ``tools/characters/pipeline.py`` (Hunyuan3D -> optimize -> decimate)
    and then the shared T0/T1 texture + KTX2 + budget postprocess. This is
    the app-facing path for the tuned local CLI chain; Hunyuan3D-2mini/Turbo
    only.
    """
    if file.content_type not in ALLOWED_REF_IMAGE_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported image type {file.content_type}; use PNG, JPEG, or WebP",
        )
    if role is not None and role not in ("hero", "mid", "background", "far"):
        raise HTTPException(
            status_code=400, detail="role must be one of: hero, mid, background, far"
        )
    if file.size is not None and file.size > MAX_REF_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Reference image exceeds 15 MB")
    suffix = Path(file.filename or "reference.png").suffix.lower() or ".png"
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        suffix = ".png"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = Path(tmp.name)
            head = b""
            size = 0
            while chunk := await file.read(1024 * 1024):
                if not head:
                    head = chunk[:16]
                size += len(chunk)
                if size > MAX_REF_IMAGE_BYTES:
                    raise HTTPException(status_code=413, detail="Reference image exceeds 15 MB")
                tmp.write(chunk)
        if _sniff_image_type(head) not in ALLOWED_REF_IMAGE_TYPES:
            raise HTTPException(
                status_code=415,
                detail="File content is not a valid PNG, JPEG, or WebP image",
            )
        from ..services.gen3d.gen3d_service import gen3d_service
        from ..services.vram_manager import vram_manager

        async with vram_manager.work_lane("endpoint:/api/3d/generate-image-pipeline"):
            return await gen3d_service.generate_image_pipeline(
                image_path=str(tmp_path),
                output_name=output_name,
                steps=steps,
                seed=seed,
                backend=_resolve_backend(model),
                role=role,
                timeout=timeout,
            )
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


class CharacterBuildRequest(BaseModel):
    """Request to build a character using Blender."""

    name: str = "Character"
    height: float = 1.7
    gender: str | None = "neutral"
    character_type: str | None = None
    style: str | None = None

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, v: str | None) -> str | None:
        if v is not None and v not in ("male", "female", "neutral", "nonbinary"):
            raise ValueError("gender must be one of: male, female, neutral, nonbinary")
        return v

    @field_validator("character_type")
    @classmethod
    def validate_character_type(cls, v: str | None) -> str | None:
        if v is not None and v not in (
            "humanoid",
            "avatar_bust",
            "creature",
            "robot",
        ):
            raise ValueError(
                "character_type must be one of: humanoid, avatar_bust, creature, robot"
            )
        return v

    @field_validator("style")
    @classmethod
    def validate_style(cls, v: str | None) -> str | None:
        if v is not None and v not in (
            "stylized",
            "realistic",
            "cartoon",
            "low_poly",
            "cyberpunk",
        ):
            raise ValueError(
                "style must be one of: stylized, realistic, cartoon, low_poly, cyberpunk"
            )
        return v

    @field_validator("height")
    @classmethod
    def validate_height(cls, v: float) -> float:
        if v <= 0 or v > 3.0:
            raise ValueError("height must be between 0.1 and 3.0 meters")
        return v


@router.post("/generate-character")
async def gen3d_generate_character(
    request: CharacterBuildRequest,
) -> dict:
    """Build a 3D character from parameters using Blender.

    Creates a complete 3D character mesh with head, torso, arms, legs using
    Blender's Python API (no external model download). The result is a
    .blend file that can be further edited or exported to GLB for use in
    the 3D studio / visualizer.
    """
    from ..services.gen3d.gen3d_service import gen3d_service

    # VRAM begin/end is owned by gen3d_service.build_character_3d; the
    # endpoint must not begin/end it a second time.
    try:
        return await gen3d_service.build_character_3d(
            name=request.name,
            height=request.height,
            gender=request.gender,
            character_type=request.character_type,
            style=request.style,
        )
    except Exception as e:
        logger.error("Character build failed: %s", e, exc_info=True)
        return {"success": False, "error": str(e)}
