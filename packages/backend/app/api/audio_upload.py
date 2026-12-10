"""
Audio upload endpoint.

Extracted from audio.py (T-PLT-120); included by audio.router, so
paths are unchanged.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..core.config import PROJECT_ROOT

# Analysis helpers (result builder, curve maths, visualization suggestions,
# section labelling) moved to app/api/audio_analysis.py. No routes moved - those
# stay here - so this module keeps the endpoints and imports the pure functions
# they call. The list is exactly what is referenced, verified by an AST pass.
# Shared audio path/extension constants (single source of truth; also used by
# audio_stems.py and audio_edit.py under the same /api/audio prefix).
from .audio_common import (  # noqa: E402
    AUDIO_DIR,
    VIDEO_EXTRACTED_AUDIO_DIR,
)
from .audio_state import (
    AudioUploadResponse,
    _store_track,
)

# No tags here: the "Audio" tag is applied once by the composition root
# (app/api/audio.py). Tagging here too duplicated it on every operation.
router = APIRouter()

logger = logging.getLogger(__name__)


@router.post("/upload", response_model=AudioUploadResponse)
async def upload_audio(file: UploadFile = File(...)) -> AudioUploadResponse:
    """Upload a track -- audio is stored as-is; video is converted to .m4a.

    A dropped `.mp4` used to be rejected outright, which made Suno drafts
    invisible: the library listing and `analyze-all` both filter on
    ALLOWED_EXTENSIONS, so a video in `output/audio/` was never listed, never
    analyzed and never playable. Video is now converted to .m4a here so dropping
    a file into the app is all it takes to add a track.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    safe_name, was_converted, extraction, deduped = await _store_track(file)
    # Video conversions land in the video-extracted subfolder, not AUDIO_DIR.
    file_dir = VIDEO_EXTRACTED_AUDIO_DIR if was_converted else AUDIO_DIR
    file_path = file_dir / safe_name
    size = file_path.stat().st_size
    root = PROJECT_ROOT.resolve()
    rel = file_path.resolve().relative_to(root).as_posix().removeprefix("output/")

    if not was_converted:
        return AudioUploadResponse(
            success=True,
            filename=file.filename,
            stored_path=str(file_path),
            size_bytes=size,
            message=f"Audio file uploaded successfully ({size // 1024} KB)",
            deduplicated=deduped,
            relative_path=rel,
        )

    how = "stream copy" if extraction and extraction.lossless else "re-encoded to AAC"
    verb = "Added (already in library)" if deduped else "Converted"
    return AudioUploadResponse(
        success=True,
        filename=file_path.name,
        stored_path=str(file_path),
        size_bytes=size,
        message=(f"{verb}: {file.filename} -> {file_path.name} ({how}, {size // 1024} KB)"),
        converted=True,
        source_filename=file.filename,
        lossless=bool(extraction and extraction.lossless),
        deduplicated=deduped,
        relative_path=rel,
    )
