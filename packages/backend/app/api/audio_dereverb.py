"""
De-reverb endpoint for vocal stems.

Owns: POST /api/audio/dereverb

Split for responsibility: de-reverb is an optional post-separation vocal
treatment, so per D15 it lives in this module (audio_dereverb.py), registered
in main.py alongside audio_vocal and audio_mastering. All /api/audio routers
must stay registered here or the split silently drops routes -- OpenAPI is
built from decorators and never runs a handler body; tools/snapshot-audio-routes.py
--check is the guard, but it cannot catch a missing import.

Like audio_vocal.py, this module does NOT import audio.py (circular risk).
It calls services/dereverb.py directly -- the dependency direction is
api -> services, never upward.

The de-reverb runs on CPU (onnxruntime CPU package in dereverb-venv), so it does
not compete for CUDA VRAM with stem separation, ComfyUI, or music gen. It is
still wrapped in the VRAM work lane (D71) so it cannot overlap a running queue
job and starve the 8 GB card.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core.config import PROJECT_ROOT
from ..services.dereverb import DereverbError, dereverb_library_stem

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audio", tags=["Audio"])

AUDIO_ROOT = (PROJECT_ROOT / "output" / "audio").resolve()


class DereverbStemRequest(BaseModel):
    """Request model for POST /api/audio/dereverb.

    ``filename`` is an AUDIO_DIR-relative path to the original track whose
    separated vocal stem should be de-reverbed (e.g. "vocals/Suno-x.wav" or a
    bare filename "song.mp3"). ``stem`` selects which separated stem to treat;
    only "vocals" is meaningful for the reverb-removal model.
    """

    filename: str = Field(
        description="AUDIO_DIR-relative path to the original track (stems are looked up via find_stem_dir)."
    )
    stem: str = Field(
        default="vocals",
        description="Which separated stem to de-reverb (default: vocals).",
    )


class DereverbStemResponse(BaseModel):
    """Response model for POST /api/audio/dereverb.

    ``dry_path`` / ``reverb_path`` are absolute filesystem paths. ``dry_url`` /
    ``reverb_url`` are HTTP URLs playable via GET /api/audio/file/*.
    """

    success: bool
    filename: str
    stem: str
    dry_path: str | None = None
    reverb_path: str | None = None
    dry_url: str | None = None
    reverb_url: str | None = None
    duration_seconds: float | None = None
    error: str | None = None


@router.post("/dereverb", response_model=DereverbStemResponse)
async def dereverb_stem(body: DereverbStemRequest) -> DereverbStemResponse:
    """De-reverb a separated vocal stem and write (No Reverb) + (Reverb) WAVs
    under output/audio/dereverb/.

    The dry stem is the vocal with reverb removed; the reverb stem is what was
    extracted (keep it, so the dry result can be blended back to taste).

    Runs under the VRAM work lane (D71) so it cannot overlap a running queue
    job and starve the 8 GB card. The model itself runs on CPU, so it does not
    consume CUDA VRAM.
    """
    from ..services.vram_manager import vram_manager

    # Validate the source file exists in AUDIO_DIR (needed for find_stem_dir lookup).
    root = AUDIO_ROOT
    candidate = Path(body.filename)
    src = candidate if candidate.is_absolute() else (root / body.filename)
    if not src.resolve().is_relative_to(root):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not src.exists() or not src.is_file():
        raise HTTPException(status_code=404, detail=f"Source file not found: {body.filename}")

    # Only "vocals" is meaningful for the reverb-removal model.
    if body.stem != "vocals":
        raise HTTPException(
            status_code=400,
            detail=f"De-reverb only supports the 'vocals' stem, got '{body.stem}'",
        )

    try:
        async with vram_manager.work_lane("endpoint:/api/audio/dereverb"):
            result = await dereverb_library_stem(body.filename, body.stem)
    except DereverbError as exc:
        logger.error("De-reverb failed for %s: %s", body.filename, exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("De-reverb unexpected failure for %s", body.filename)
        raise HTTPException(status_code=500, detail=f"De-reverb failed: {exc}") from exc

    # Build HTTP URLs for playback: /api/audio/file/<relative-from-AUDIO_DIR>
    def _file_url(abs_path: str) -> str:
        rel = Path(abs_path).resolve().relative_to(root)
        return f"/api/audio/file/{rel.as_posix()}"

    return DereverbStemResponse(
        success=True,
        filename=body.filename,
        stem=body.stem,
        dry_path=result["dry_path"],
        reverb_path=result["reverb_path"],
        dry_url=_file_url(result["dry_path"]),
        reverb_url=_file_url(result["reverb_path"]),
        duration_seconds=result["duration_seconds"],
    )
