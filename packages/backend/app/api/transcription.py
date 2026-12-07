"""
Audio Transcription API routes.

Thin HTTP layer over `app.services.transcription` (the single shared
implementation). Provides endpoints for transcribing audio files with
word-level timestamps using faster-whisper running locally on CUDA.
"""

import json
import logging

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ..services.transcription import (
    DEFAULT_MODEL_SIZE,
    get_audio_path,
    get_transcript_path,
    result_to_lrc,
    result_to_word_level_lrc,
    transcribe_audio_async,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audio", tags=["Transcription"])


class TranscriptionRequest(BaseModel):
    filename: str
    language: str | None = None  # Auto-detect if None
    model_size: str | None = DEFAULT_MODEL_SIZE


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------


@router.post("/transcribe")
async def transcribe_track(request: TranscriptionRequest):
    """
    Transcribe an audio file with word-level timestamps.

    Returns segments with text, start/end times, and per-word timing.
    The result is stored as JSON for later retrieval.

    Concurrent requests for the same filename share the same running GPU
    job (in-flight deduplication in the service layer). If a valid cached
    transcript exists (audio mtime unchanged), it is returned immediately.
    """
    # Find the audio file
    audio_path = get_audio_path(request.filename)
    if not audio_path:
        raise HTTPException(404, f"Audio file not found: {request.filename}")

    try:
        # faster-whisper is synchronous and CUDA-resident: run it off the
        # event loop and inside the shared GPU work lane (D71) so it cannot
        # overlap a queue job or another VRAM-heavy endpoint.
        from ..services.vram_manager import vram_manager

        async with vram_manager.work_lane("endpoint:/api/audio/transcribe"):
            result = await transcribe_audio_async(
                request.filename,
                str(audio_path),
                language=request.language,
                model_size=request.model_size or DEFAULT_MODEL_SIZE,
            )

        return result
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise HTTPException(500, f"Transcription failed: {str(e)}") from e


def _transcript_etag(transcript_path) -> str | None:
    """Build an ETag from the transcript file's mtime + size."""
    try:
        st = transcript_path.stat()
        return f'"{st.st_mtime_ns}-{st.st_size}"'
    except OSError:
        return None


def _parse_etag(etag: str | None) -> str | None:
    """Strip quotes from a client-supplied ETag for comparison."""
    if not etag:
        return None
    return etag.strip('"')


@router.get("/transcript/lyrics/{filename:path}")
async def get_lyrics_for_sync(request: Request, filename: str):
    """Get lyrics formatted for frontend sync display."""
    transcript_path = get_transcript_path(filename)
    if not transcript_path.exists():
        raise HTTPException(404, "No transcription found. POST /transcribe first.")

    etag = _transcript_etag(transcript_path)
    if etag and request.headers.get("if-none-match") == etag:
        return Response(status_code=304)

    result = json.loads(transcript_path.read_text())

    lines = []
    for seg in result["segments"]:
        lines.append(
            {
                "start": seg["start"],
                "end": seg["end"],
                "text": seg["text"],
                "words": seg.get("words", []),
            }
        )

    response = Response(
        content=json.dumps(
            {
                "filename": filename,
                "language": result["language"],
                "duration": result["duration"],
                "lines": lines,
            }
        ),
        media_type="application/json",
    )
    if etag:
        response.headers["ETag"] = etag
    return response


@router.get("/transcript/lrc/{filename:path}")
async def get_lrc_format(request: Request, filename: str):
    """Get transcription in standard LRC format."""
    transcript_path = get_transcript_path(filename)
    if not transcript_path.exists():
        raise HTTPException(404, "No transcription found. POST /transcribe first.")

    etag = _transcript_etag(transcript_path)
    if etag and request.headers.get("if-none-match") == etag:
        return Response(status_code=304)

    result = json.loads(transcript_path.read_text())
    lrc = result_to_lrc(result)

    response = Response(content={"lrc": lrc, "format": "lrc"}, media_type="application/json")
    if etag:
        response.headers["ETag"] = etag
    return response


@router.get("/transcript/lrc-word/{filename:path}")
async def get_word_level_lrc(request: Request, filename: str):
    """Get transcription in word-level LRC format for karaoke display."""
    transcript_path = get_transcript_path(filename)
    if not transcript_path.exists():
        raise HTTPException(404, "No transcription found. POST /transcribe first.")

    etag = _transcript_etag(transcript_path)
    if etag and request.headers.get("if-none-match") == etag:
        return Response(status_code=304)

    result = json.loads(transcript_path.read_text())
    lrc = result_to_word_level_lrc(result)

    response = Response(content={"lrc": lrc, "format": "lrc-word"}, media_type="application/json")
    if etag:
        response.headers["ETag"] = etag
    return response


@router.get("/transcript/{filename:path}")
async def get_transcription(request: Request, filename: str):
    """Get stored transcription result."""
    transcript_path = get_transcript_path(filename)
    if not transcript_path.exists():
        raise HTTPException(404, "No transcription found. POST /transcribe first.")

    etag = _transcript_etag(transcript_path)
    if etag and request.headers.get("if-none-match") == etag:
        return Response(status_code=304)

    result = json.loads(transcript_path.read_text())

    response = Response(content=json.dumps(result), media_type="application/json")
    if etag:
        response.headers["ETag"] = etag
    return response
