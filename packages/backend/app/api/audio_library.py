"""
Audio library endpoints: listing, search, dedup, durations, cleanup.

Extracted from audio.py (T-PLT-120); included by audio.router, so
paths are unchanged.
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core.nsfw import hidden_paths, path_is_flagged

# Analysis helpers (result builder, curve maths, visualization suggestions,
# section labelling) moved to app/api/audio_analysis.py. No routes moved - those
# stay here - so this module keeps the endpoints and imports the pure functions
# they call. The list is exactly what is referenced, verified by an AST pass.
from .audio_analysis import (  # noqa: E402
    ANALYSIS_SCHEMA_VERSION,
    _sections_to_chapters,
)

# Shared audio path/extension constants (single source of truth; also used by
# audio_stems.py and audio_edit.py under the same /api/audio prefix).
from .audio_common import (  # noqa: E402
    ALLOWED_EXTENSIONS,
    AUDIO_DIR,
    confined_audio_path,
)
from .audio_state import (
    ANALYSIS_DIR,
    AudioSearchRequest,
    DedupScanRequest,
    _cache_delete_by_content_id,
    _find_by_content_id,
    _resolve_stored_audio_path,
    _sha256_file,
)

# No tags here: the "Audio" tag is applied once by the composition root
# (app/api/audio.py). Tagging here too duplicated it on every operation.
router = APIRouter()

# Deferred: sibling endpoint called directly; module-object import
# is circular-safe (attribute resolved at call time).
from . import audio_analysis_routes as _analysis_routes  # noqa: E402

logger = logging.getLogger(__name__)


@router.get("/backends")
async def list_audio_backends():
    """List available audio analysis backends."""
    from ..services.audio_analyzer import (
        LIBROSA_AVAILABLE,
        MADMOM_AVAILABLE,
        SONARA_AVAILABLE,
    )

    return {
        "available": [
            b
            for b, avail in [
                ("sonara", SONARA_AVAILABLE),
                ("madmom", MADMOM_AVAILABLE),
                ("librosa", LIBROSA_AVAILABLE),
            ]
            if avail
        ],
        "default": "sonara" if SONARA_AVAILABLE else "librosa",
    }


@router.get("/analysis/summary/{filename:path}")
async def get_analysis_summary(filename: str):
    """Agent-friendly summary of cached analysis for a file.
    Returns a compact view optimized for AI consumption:
    - tempo, duration, beat count, confidence
    - section labels with start/end/energy
    - whether spectral/onset data is present
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)
    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")
    try:
        data = await _analysis_routes.get_analysis_by_filename(filename)
    except HTTPException:
        raise
    return {
        "filename": filename,
        "tempo_bpm": data.get("tempo_bpm"),
        "duration_seconds": data.get("duration_seconds"),
        "beat_count": data.get("beat_count"),
        "beats_truncated": data.get("beats_truncated", False),
        "confidence": data.get("confidence"),
        "sections": data.get("sections", []),
        "spectral": data.get("spectral", {}),
        "has_beat_times": bool(data.get("beat_times")),
        "has_downbeats": bool(data.get("downbeat_times")),
        "has_onset_times": bool(data.get("onset_times")),
        "has_energy_curve": bool(data.get("energy_curve")),
        # Legacy key: older summaries advertised raw spectral curve arrays that
        # this payload never carried, so it always reported false.
        "has_spectral": bool(
            data.get("spectral") or data.get("spectral_centroid") or data.get("spectral_rolloff")
        ),
        "job_id": data.get("job_id"),
        "stored_path": data.get("stored_path"),
    }


ANALYSIS_FIELDS: dict[str, str] = {
    # Identity / timing
    "tempo_bpm": "Detected tempo in BPM",
    "duration_seconds": "Track duration in seconds",
    "beat_count": "Number of detected beats",
    "beat_times": "List of beat timestamps (seconds), capped for response size",
    "downbeat_times": "List of downbeat timestamps (seconds)",
    "onset_times": "List of onset timestamps (seconds)",
    "beats_truncated": "True when beat_times hit the response cap",
    # Energy / dynamics
    "energy_curve": "Normalized 0-1 energy curve for visualization",
    "amplitude_envelope": "Normalized amplitude envelope",
    "avg_energy": "Mean energy value (used by library search)",
    "spectral": "Aggregate spectral summary (centroid, rolloff, bandwidth, zcr)",
    "spectral_centroid": "Per-frame spectral centroid curve (Hz)",
    "spectral_rolloff": "Per-frame spectral rolloff curve (Hz)",
    "spectral_bandwidth": "Per-frame spectral bandwidth curve (Hz)",
    "zero_crossing_rate": "Per-frame zero-crossing rate curve",
    # Key / chroma
    "estimated_key": "Detected key, e.g. 'E major'",
    "key_confidence": "Clamped 0-1 display confidence",
    "key_confidence_r": "Raw key-profile correlation (-1..1); hue mapping uses this",
    "key_runner_up": "Second-best key candidate",
    "key_runner_up_r": "Raw correlation for the runner-up key",
    "chroma_frames": "Per-0.5s chroma: {fps, t0, pc (pitch class 0-11, -1 none), conf}",
    # Structure
    "sections": "List of {type, start, end, energy} song sections",
    "confidence": "Overall beat-tracking confidence 0-1",
    # Provenance / suggestions
    "metadata": "Analyzer provenance: backend name; sonara adds loudness_lufs, dynamic_range_db, rms_mean/max, onset_density, bpm_candidates",
    "suggested_visualization": "Suggested visualizer preset",
    "suggested_kinetic_preset": "Suggested kinetic preset",
    "suggested_theme_seed": "Suggested theme seed",
    "timing_contract": "Timing metadata shared with frontend/Remotion/agents",
    "schema_version": "Analysis schema version; stale versions trigger re-analysis",
    "computed_on": "Device that ran the spectral pass ('GPU'/'CPU')",
    "stored_path": "Absolute path of the analyzed file",
    "relative_path": "Output-relative path safe for /api/audio/file/*",
    "job_id": "Analysis job id when produced via the job queue",
}


@router.get("/analysis-fields")
async def get_analysis_fields():
    """List the documented fields inside analysis_result JSON.

    Agent-facing: call this before constructing json_extract paths or
    expecting fields, so queries use real keys instead of guesses.
    """
    return {
        "schema_version_current": ANALYSIS_SCHEMA_VERSION,
        "fields": ANALYSIS_FIELDS,
        "search_endpoint": "POST /api/audio/search",
        "summary_endpoint": "GET /api/audio/analysis/summary/{filename}",
        "full_endpoint": "GET /api/audio/analysis/by-filename/{filename}",
    }


@router.post("/search")
async def search_audio_library(body: AudioSearchRequest):
    """Search the audio library by cached analysis fields.

    Agent-facing discovery endpoint: find tracks by tempo range, key,
    energy, or section count without fetching every analysis blob.
    Returns compact rows (no full analysis payload).
    """
    from ..core import database

    rows = database.search_audio_by_analysis(
        min_tempo=body.min_tempo,
        max_tempo=body.max_tempo,
        min_energy=body.min_energy,
        max_energy=body.max_energy,
        min_sections=body.min_sections,
        max_sections=body.max_sections,
        key=body.key,
        limit=body.limit,
    )
    hidden = hidden_paths()
    results = []
    for row in rows:
        stored = row.get("stored_path")
        if stored and path_is_flagged(stored, hidden=hidden):
            continue
        analysis = row.get("analysis_result") or {}
        results.append(
            {
                "filename": row.get("filename"),
                "original_name": row.get("original_name"),
                "duration": row.get("duration"),
                "bpm": row.get("bpm"),
                "key": row.get("key") or analysis.get("estimated_key"),
                "file_size": row.get("file_size"),
                "created_at": row.get("created_at"),
                "schema_version": analysis.get("schema_version"),
                "section_count": len(analysis.get("sections") or []),
                "has_analysis": bool(analysis),
                "duplicate_of": row.get("duplicate_of"),
            }
        )
    return {"count": len(results), "results": results}


@router.post("/dedup-scan")
async def dedup_scan(body: DedupScanRequest):
    """Group byte-identical audio files by content hash.

    Agent-facing duplicate detection: hashes every library file missing a
    ``content_hash`` (sha256, streamed), groups rows by hash, and picks a
    canonical per group (root-level file preferred over subdirectory copies,
    then earliest created_at). With ``apply=true`` it persists
    ``duplicate_of`` on non-canonical rows and clears stale marks; without it
    the response is a report only.

    Only exact byte duplicates are grouped — same-song different-mix files
    have different hashes and are intentionally left for human review.
    """
    from ..core import database

    rows = await asyncio.to_thread(database.get_audio_files_for_dedup)

    hashed = 0
    missing_files = []
    for row in rows:
        if row.get("content_hash"):
            continue
        path = _resolve_stored_audio_path(row.get("stored_path") or "", row["filename"])
        if path is None:
            missing_files.append(row["filename"])
            continue
        try:
            hexdigest = await asyncio.to_thread(_sha256_file, path)
        except OSError:
            missing_files.append(row["filename"])
            continue
        await asyncio.to_thread(database.set_audio_content_hash, row["filename"], hexdigest)
        row["content_hash"] = hexdigest
        hashed += 1

    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("content_hash"):
            groups.setdefault(row["content_hash"], []).append(row)

    duplicate_groups = []
    desired_marks: dict[str, str | None] = {}
    for content_hash, members in groups.items():
        if len(members) < 2:
            for m in members:
                desired_marks[m["filename"]] = None
            continue
        # Canonical: prefer a root-level file over subdirectory copies, then
        # the earliest-created row (rows arrive sorted by created_at ASC).
        canonical = min(
            members,
            key=lambda m: (
                "/" in m["filename"] or "\\" in m["filename"],
                m.get("created_at") or "",
                m["filename"],
            ),
        )
        filenames = sorted(m["filename"] for m in members)
        duplicate_groups.append(
            {
                "content_hash": content_hash,
                "canonical": canonical["filename"],
                "files": filenames,
            }
        )
        for m in members:
            desired_marks[m["filename"]] = (
                None if m["filename"] == canonical["filename"] else canonical["filename"]
            )

    marked = 0
    if body.apply:
        for filename, canonical in desired_marks.items():
            if any(r["filename"] == filename and r.get("duplicate_of") == canonical for r in rows):
                continue
            await asyncio.to_thread(database.set_audio_duplicate_of, filename, canonical)
            marked += 1

    return {
        "hashed_now": hashed,
        "missing_files": missing_files,
        "duplicate_groups": duplicate_groups,
        "duplicate_file_count": sum(len(g["files"]) for g in duplicate_groups),
        "applied": body.apply,
        "marks_changed": marked,
    }


@router.get("/duration")
async def get_audio_duration(filename: str) -> dict:
    """Get the duration of an audio file in seconds using ffprobe.

    Query parameter:
        filename: Audio filename (relative to output/audio/ or absolute path within project)

    Returns:
        {"filename": str, "duration_seconds": float}

    Uses ffprobe to read the format duration from the file metadata.
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Normalize to relative POSIX path from AUDIO_DIR for subdirectory support
    normalized = filename.replace("\\", "/")
    if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
        normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())

    audio_path = confined_audio_path(normalized)
    if audio_path is None:
        raise HTTPException(status_code=400, detail=f"Invalid filename: {filename}")
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {filename}")

    from ..services.ffmpeg_tools import probe_media

    probe = await probe_media(audio_path)
    format_info = probe.get("format") or {}
    duration = format_info.get("duration")

    if duration is None:
        raise HTTPException(status_code=400, detail="Could not determine duration from file")

    return {"filename": filename, "duration_seconds": float(duration)}


@router.get("/chapters/{filename:path}")
async def get_chapters(filename: str) -> dict:
    """YouTube-ready chapter list derived from a cached audio analysis.

    Sections become chapters only when they satisfy YouTube's rules: the
    first chapter starts at 0:00, at least 3 chapters, each >= 10 s. Short
    sections are merged forward into the previous chapter. Requires a prior
    ``/analysis`` run -- this endpoint never triggers analysis itself.
    """
    analysis = await _analysis_routes.get_analysis_by_filename(filename)
    sections = analysis.get("sections") or []
    duration = float(analysis.get("duration_seconds") or 0)

    chapters, raw_count = _sections_to_chapters(sections, duration)
    return {
        "filename": Path(filename).name,
        "chapts_count": len(chapters),
        "meets_youtube_rules": len(chapters) >= 3,
        "chapters": chapters,
        "raw_sections": raw_count,
    }


@router.get("/files")
async def list_uploaded_audio():
    """List all uploaded audio files, deduplicated by display name."""
    files = []
    if AUDIO_DIR.exists():
        hidden = hidden_paths()
        seen_names = set()
        for f in sorted(AUDIO_DIR.rglob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
            if (
                f.is_file()
                and f.suffix.lower() in ALLOWED_EXTENSIONS
                and not f.name.startswith(".")
            ):
                stat = f.stat()
                relative = f.relative_to(AUDIO_DIR).as_posix()
                if f"audio/{relative}" in hidden:
                    continue
                # Deduplicate by display name -- strip ALL 8-hex hash prefixes (files may have 2-3)
                import re

                display_name = re.sub(r"^([0-9a-f]{8}_)+", "", f.name, flags=re.IGNORECASE)
                if display_name in seen_names:
                    continue
                seen_names.add(display_name)
                parent = str(Path(relative).parent) if Path(relative).parent != Path(".") else ""
                files.append(
                    {
                        "filename": f.name,
                        "relative_path": relative,
                        "size_bytes": stat.st_size,
                        "modified": stat.st_mtime,
                        "folder": parent,
                    }
                )
    return {"files": files}


class CleanupRequest(BaseModel):
    """Request for cleaning up orphaned analysis files."""

    keep_days: int = 30
    remove_orphans: bool = True


@router.post("/cleanup")
async def cleanup_audio_files(body: CleanupRequest | None = None) -> dict:
    """Remove orphaned and aged analysis cache files.

    Analysis JSONs in ``output/audio_analysis/`` accumulate with no expiry:
    every /analyze, /analyze-cuda and /ensure-analysis writes a new
    ``{id}_analysis.json`` and nothing ever removes it. This endpoint removes:

    1. Analysis files whose source audio no longer exists in ``output/audio/``
       (orphans from deleted or renamed tracks).
    2. Analysis files older than ``keep_days``.

    Returns the count and names of removed files plus any errors.
    """
    opts = body or CleanupRequest()
    removed: list[dict] = []
    errors: list[dict] = []

    if not ANALYSIS_DIR.exists():
        return {"removed": 0, "files": [], "errors": []}

    cutoff = time.time() - (opts.keep_days * 86400)

    for analysis_file in sorted(ANALYSIS_DIR.glob("*_analysis.json")):
        try:
            should_remove = False
            reason = ""
            unique_id = analysis_file.stem.removesuffix("_analysis")

            if opts.remove_orphans:
                matching_audio = _find_by_content_id(AUDIO_DIR, unique_id)
                if matching_audio is None:
                    should_remove = True
                    reason = "orphaned (source audio missing)"

            if not should_remove and analysis_file.stat().st_mtime < cutoff:
                should_remove = True
                reason = f"older than {opts.keep_days} days"

            if should_remove:
                analysis_file.unlink()
                removed.append({"filename": analysis_file.name, "reason": reason})
                # Evict from the in-memory cache so stale entries stop being served
                _cache_delete_by_content_id(unique_id)
        except Exception as e:
            errors.append({"filename": analysis_file.name, "error": str(e)})

    return {
        "removed": len(removed),
        "files": removed,
        "errors": errors,
    }
