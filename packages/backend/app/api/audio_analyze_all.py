"""
Analyze-all batch endpoint + agent profile endpoint.

Extracted from audio_analysis_routes.py (T-PLT-120); included by
audio.router via audio_analysis_routes, so paths are unchanged.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from ..core.nsfw import hidden_paths
from ..services.analysis_resolver import (
    resolve_analysis,
)
from ..sse.handler import sse_manager

# Analysis helpers (result builder, curve maths, visualization suggestions,
# section labelling) moved to app/api/audio_analysis.py. No routes moved - those
# stay here - so this module keeps the endpoints and imports the pure functions
# they call. The list is exactly what is referenced, verified by an AST pass.
from .audio_analysis import (  # noqa: E402
    ANALYSIS_SCHEMA_VERSION,
    _apply_llm_sections,
    _build_analysis_result,
    _relative_audio_path,
)

# Shared audio path/extension constants (single source of truth; also used by
# audio_stems.py and audio_edit.py under the same /api/audio prefix).
from .audio_common import (  # noqa: E402
    ALLOWED_EXTENSIONS,
    AUDIO_DIR,
)
from .audio_state import (
    ANALYSIS_DIR,
    _analysis_candidates,
    _analysis_is_stale,
    _analyze_all_job_get,
    _analyze_all_job_set,
    _cache_set,
)

router = APIRouter(tags=["Audio"])

# Deferred: sibling endpoint called directly; module-object import
# is circular-safe (attribute resolved at call time).
from . import audio_analysis_routes as _analysis_routes  # noqa: E402

logger = logging.getLogger(__name__)


@router.post("/analyze-all")
async def analyze_all_pending(backend: str = "sonara"):
    """Analyze all audio files in the media library that don't have analysis data.

    Returns a job_id immediately and processes in the background. Progress is
    broadcast via SSE on /api/events (event type ``audio_analysis_progress``)
    so the frontend can show real-time progress instead of hanging on a long
    request. Poll ``/api/audio/analyze-all/status/{job_id}`` for final status.
    """
    from ..core import database
    from ..services.audio_analyzer import LIBROSA_AVAILABLE, AudioAnalyzer

    if not LIBROSA_AVAILABLE:
        raise HTTPException(status_code=503, detail="librosa not installed")

    if not AUDIO_DIR.exists():
        return {"status": "ok", "analyzed": 0, "total": 0, "files": [], "job_id": None}

    # Get all audio files recursively (matches list_uploaded_audio behavior),
    # skipping NSFW-flagged files the library lists already hide.
    hidden = hidden_paths()
    audio_files = [
        f
        for f in AUDIO_DIR.rglob("*")
        if f.is_file()
        and f.suffix.lower() in ALLOWED_EXTENSIONS
        and not f.name.startswith(".")
        and f"audio/{_relative_audio_path(f)}" not in hidden
    ]

    # Determine which files actually need analysis (skip cached ones)
    pending_files = []
    for file_path in audio_files:
        filename = _relative_audio_path(file_path)
        existing = database.get_audio_analysis(filename)
        # Stale-schema blobs count as pending: they predate key/chroma fields
        # and would otherwise be skipped forever because they still carry
        # beat_times from the older schema.
        if existing and existing.get("beat_times") and not _analysis_is_stale(existing):
            continue
        resolution = resolve_analysis(filename, _analysis_candidates(), ANALYSIS_SCHEMA_VERSION)
        if resolution.match is not None:
            continue
        pending_files.append(file_path)

    job_id = str(uuid.uuid4())

    async def _run():
        analyzer = AudioAnalyzer()
        analyzed_files = []
        errors = []
        total = len(pending_files)

        for i, file_path in enumerate(pending_files, 1):
            filename = _relative_audio_path(file_path)

            # Broadcast progress before starting this file
            await sse_manager.broadcast(
                "audio_analysis_progress",
                {
                    "job_id": job_id,
                    "file": filename,
                    "index": i,
                    "total": total,
                    "percent": round((i - 1) / max(total, 1) * 100, 1),
                    "status": "processing",
                    "analyzed": len(analyzed_files),
                    "errors": len(errors),
                },
            )

            await _analyze_all_job_set(
                job_id,
                status="running",
                progress=round((i - 1) / max(total, 1) * 100, 1),
                message=f"Analyzing {filename} ({i}/{total})",
                current_file=filename,
                analyzed=len(analyzed_files),
                errors=len(errors),
                total=total,
            )

            try:
                unique_id = str(uuid.uuid4())[:8]
                result = await asyncio.to_thread(
                    analyzer.analyze_file,
                    str(file_path),
                    job_id=unique_id,
                    backend=backend,
                )
                analysis_result = _build_analysis_result(result, unique_id, file_path, analyzer)

                # Best-effort LLM section refinement
                try:
                    rms_for_llm = (
                        result.waveform.rms_energy
                        if result.waveform and result.waveform.rms_energy
                        else []
                    )
                    await _apply_llm_sections(analysis_result, result, rms_for_llm)
                except Exception as e:
                    logger.warning(
                        "LLM section refinement failed for analyze-all: %s", e, exc_info=True
                    )

                # Save to database
                database.update_audio_analysis(filename, analysis_result)

                # Also save to JSON file for backward compatibility
                analysis_file = ANALYSIS_DIR / f"{unique_id}_analysis.json"
                with open(analysis_file, "w", encoding="utf-8") as f:
                    json.dump(analysis_result, f, indent=2, ensure_ascii=False)

                # Populate caches
                _cache_set(filename, analysis_result, "")
                _cache_set(filename, analysis_result, backend)

                analyzed_files.append(
                    {
                        "filename": filename,
                        "bpm": analysis_result["tempo_bpm"],
                        "beats": analysis_result["beat_count"],
                        "confidence": analysis_result["confidence"],
                    }
                )
            except Exception as e:
                errors.append({"filename": filename, "error": str(e)})
                logger.warning(f"Failed to analyze '{filename}': {e}")

            # Broadcast progress after completing this file
            await sse_manager.broadcast(
                "audio_analysis_progress",
                {
                    "job_id": job_id,
                    "file": filename,
                    "index": i,
                    "total": total,
                    "percent": round(i / max(total, 1) * 100, 1),
                    "status": "completed",
                    "analyzed": len(analyzed_files),
                    "errors": len(errors),
                },
            )

        # Final state
        await _analyze_all_job_set(
            job_id,
            status="completed" if not errors else "completed_with_errors",
            progress=100.0,
            message=(
                f"Analyzed {len(analyzed_files)}/{total} files"
                + (f", {len(errors)} errors" if errors else "")
            ),
            analyzed_files=analyzed_files,
            errors=errors,
            analyzed=len(analyzed_files),
            total=total,
        )

        await sse_manager.broadcast(
            "audio_analysis_complete",
            {
                "job_id": job_id,
                "analyzed": len(analyzed_files),
                "total": total,
                "errors": len(errors),
                "files": analyzed_files,
            },
        )

    asyncio.create_task(_run())

    await _analyze_all_job_set(
        job_id,
        status="pending",
        progress=0.0,
        message=f"Queued {len(pending_files)} files for analysis",
        current_file=None,
        analyzed=0,
        errors=0,
        total=len(pending_files),
    )

    return {
        "status": "queued",
        "job_id": job_id,
        "total": len(pending_files),
        "message": f"Analysis queued for {len(pending_files)} files",
    }


@router.get("/analyze-all/status/{job_id}")
async def analyze_all_status(job_id: str):
    """Get the status of an analyze-all job."""
    job = await _analyze_all_job_get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return job


@router.get("/analyze-all/stream/{job_id}")
async def analyze_all_stream(job_id: str) -> EventSourceResponse:
    """SSE stream for real-time analyze-all progress.

    Connect with EventSource to receive per-file progress events
    (``audio_analysis_progress``) and a final completion event
    (``audio_analysis_complete``).
    """

    async def event_generator():
        # Send current job state immediately
        job = await _analyze_all_job_get(job_id)
        if job is None:
            yield {
                "event": "error",
                "data": json.dumps({"message": f"Job {job_id} not found"}),
            }
            return

        yield {
            "event": "job_state",
            "data": json.dumps(job),
        }

        # Connect to SSE manager for live updates
        queue = await sse_manager.connect()
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield event
                except TimeoutError:
                    yield ":keep-alive\n\n"
        finally:
            await sse_manager.disconnect(queue)

    return EventSourceResponse(event_generator())


def _agent_profile_from_cached(data: dict) -> dict:
    """Build a lightweight agent profile from cached analysis JSON.

    Used when the original audio file is no longer on disk and we cannot
    re-run librosa. Returns the same schema as ``profile_for_file`` but
    with ``None`` for fields that require raw audio.
    """
    spectral = data.get("spectral", {}) or {}
    sections = data.get("sections", []) or []
    beat_times = data.get("beat_times", []) or []
    duration = float(data.get("duration_seconds") or 0.0)
    tempo = float(data.get("tempo_bpm") or 0.0)
    tc = data.get("timing_contract", {}) or {}
    timing_sections = tc.get("sections", []) or sections

    band_energy = {}
    raw_bands = data.get("band_energy_pct")
    if isinstance(raw_bands, dict):
        band_energy = {k: float(v) for k, v in raw_bands.items() if isinstance(v, (int, float))}

    centroid = spectral.get("centroid_mean")
    rolloff = spectral.get("rolloff_mean")
    zcr = spectral.get("zcr_mean")

    # Infer some fields from cached data
    high_energy = any(s.get("energy", 0) > 0.65 for s in timing_sections)
    has_chorus = any(s.get("type") == "chorus" for s in timing_sections)

    energy_level = "medium"
    if tempo > 135 and high_energy:
        energy_level = "very high"
    elif high_energy or tempo > 120:
        energy_level = "high"
    elif tempo > 100:
        energy_level = "medium"
    else:
        energy_level = "low"

    mood: list[str] = []
    if band_energy.get("sub_20_120", 0) > 28 and energy_level in ("high", "very high"):
        mood.append("driving")
    if (centroid or 0) > 3000 and energy_level in ("high", "very high"):
        mood.append("aggressive")
    if has_chorus and energy_level == "medium":
        mood.append("balanced")
    if not mood:
        mood.append("neutral")

    scene_fit: list[str] = []
    if energy_level == "very high":
        scene_fit.extend(["action", "chase", "sports", "title_sequence"])
    elif energy_level == "high":
        scene_fit.extend(["promo", "trailer", "montage"])
    elif has_chorus:
        scene_fit.extend(["narrative", "emotional_peak"])
    elif energy_level == "low":
        scene_fit.extend(["ambient", "credits", "slow_pan"])
    else:
        scene_fit.append("general")

    eq_preset = "flat"
    if band_energy.get("sub_20_120", 0) > 28 and (centroid or 0) > 3000:
        eq_preset = "warm"
    elif band_energy.get("sub_20_120", 0) > 28:
        eq_preset = "vocalPresence"
    elif (centroid or 0) > 3000:
        eq_preset = "bassBoost"
    elif energy_level == "low":
        eq_preset = "bright"

    cut_points = [
        s["end"] for s in timing_sections if s.get("type") in ("verse", "pre-chorus", "chorus")
    ]
    loop_candidates = [s["start"] for s in timing_sections if s.get("type") == "chorus"]
    best_loop = loop_candidates[0] if loop_candidates else beat_times[0] if beat_times else 0.0

    return {
        "file": data.get("relative_path") or data.get("stored_path", "unknown"),
        "path": data.get("stored_path"),
        "duration_seconds": duration,
        "tempo_bpm": tempo,
        "beat_count": data.get("beat_count", 0),
        "estimated_key": data.get("estimated_key"),
        "key_confidence": data.get("key_confidence"),
        # Raw correlation and runner-up: consumed by the chroma->hue palette
        # mapper (docs/architecture/chroma-hue-mapping.md). key_confidence alone
        # is the clamped display value and loses the sub-0.4 signal that drives
        # the neutral fallback.
        "key_confidence_r": data.get("key_confidence_r"),
        "key_runner_up": data.get("key_runner_up"),
        "key_runner_up_r": data.get("key_runner_up_r"),
        # Tier 2 chroma frames for per-frame palette shifts; absent on
        # pre-Tier-2 analyses, which the frontend treats as "no chroma".
        "chroma_frames": data.get("chroma_frames"),
        "dynamic_range_db": data.get("dynamic_range_db"),
        "band_energy_pct": band_energy,
        "spectral": {
            "centroid_mean": round(centroid) if centroid is not None else None,
            "rolloff_mean": round(rolloff) if rolloff is not None else None,
            "zcr_mean": round(zcr, 4) if zcr is not None else None,
        },
        "stereo_correlation": data.get("stereo_correlation"),
        "sections": timing_sections,
        "agent_profile": {
            "energy_level": energy_level,
            "moods": mood[:4],
            "scene_fit": scene_fit[:5],
            "suggested_eq_preset": eq_preset,
            "editing": {
                "cut_points_s": cut_points[:10],
                "best_loop_start_s": round(best_loop, 2),
                "estimated_best_intro_s": round(timing_sections[0]["end"], 2)
                if timing_sections
                else 0.0,
            },
            "description": (
                f"{tempo:.1f} BPM track, {duration:.1f}s, {energy_level} energy, "
                f"{', '.join(mood)}. "
                f"Scene fit: {', '.join(scene_fit[:3])}. "
                f"Suggested EQ preset: {eq_preset}."
            ),
        },
    }


@router.get("/agent-profile/{filename:path}")
async def get_agent_profile(filename: str):
    """Return an agent-facing audio profile for *filename*.

    Compact, plain-language-friendly view of tempo, key, energy, spectral
    balance, section labels, scene fit, and EQ suggestions -- optimized for
    AI agents that cannot process raw audio themselves.
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    data = await _analysis_routes.get_analysis_by_filename(filename)
    stored = data.get("stored_path") or data.get("relative_path")
    if stored:
        # Resolve relative paths against AUDIO_DIR, not the process CWD.
        stored_path = Path(stored)
        if not stored_path.is_absolute():
            stored_path = AUDIO_DIR / stored_path
        if stored_path.exists():
            try:
                from tools.audio_agent_profile import profile_for_file

                return profile_for_file(str(stored_path))
            except Exception as exc:
                logger.warning("agent-profile re-analysis failed for %s: %s", stored, exc)
    return _agent_profile_from_cached(data)
