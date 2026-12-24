"""
Output files API route handlers.

Extracted from outputs.py. Contains all FastAPI route handlers for listing,
deleting, renaming, and thumbnailing output files.

Depends on outputs_scanner for directory scanning/caching and outputs_models
for Pydantic schemas.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from ..core.config import config
from ..core.media import _sidecar_candidates, _sidecar_rename_pairs
from ..core.nsfw import flagged_paths, gate_enabled, set_flagged
from ..core.paths import comfyui_output_dir, is_within, resolve_within, sanitize_filename
from ..sse.handler import sse_manager
from .outputs_models import (
    BulkDeleteRequest,
    NsfwFlagRequest,
    OutputFile,
    OutputsResponse,
    RenameRequest,
    WatchEventRequest,
    get_file_type,
)
from .outputs_scanner import (
    _invalidate_cache,
    _iter_media_files,
    _run_subprocess_thread,
    _scan_with_cache,
    extract_video_thumbnail,
    load_sidecar_metadata,
    visible_outputs,
)

logger = logging.getLogger(__name__)


async def _ensure_video_covers(outputs: list[OutputFile]) -> None:
    """Auto-generate thumbnail poster frames for videos missing cover images.

    Runs FFmpeg frame extraction on any video whose ``cover_image`` is still
    unset, mutating the ``OutputFile`` objects in place so the in-memory
    scan cache is also updated. Safe to call on every listing; videos that
    already have covers are skipped, and failures are logged at debug level
    without breaking the listing.
    """
    videos_needing_covers = [o for o in outputs if o.file_type == "video" and not o.cover_image]
    if not videos_needing_covers:
        return
    output_base = Path(config.output_dir)
    for o in videos_needing_covers:
        try:
            cover = await extract_video_thumbnail(Path(o.path), output_base)
            if cover:
                o.cover_image = cover
                o.has_cover = True
        except Exception:
            logger.debug("Thumbnail generation failed for %s", o.filename, exc_info=True)


router = APIRouter(prefix="/api/outputs", tags=["Outputs"])


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


@router.get("", response_model=OutputsResponse)
async def list_outputs(
    file_type: str | None = Query(None, description="Filter by file type (image, video, audio)"),
    search: str | None = Query(None, description="Search in filename and metadata"),
    model: str | None = Query(
        None, description="Filter by generation model (matches metadata.model)"
    ),
    date_from: str | None = Query(None, description="Filter by creation date from (ISO format)"),
    date_to: str | None = Query(None, description="Filter by creation date to (ISO format)"),
    limit: int = Query(200, ge=1, le=500, description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    *,
    refresh: bool = Query(default=False, description="Bypass the in-memory list cache"),
) -> OutputsResponse:
    """List all output files with their metadata.

    Uses in-memory caching with 30s TTL. Thumbnails are auto-generated for
    videos missing cover images on cache misses (first call after a directory
    change or TTL expiry); subsequent calls within the TTL reuse the cached
    OutputFile objects with cover_image already populated.
    """
    # Fast cached scan (no FFmpeg). visible_outputs() drops NSFW-flagged items
    # while the show_nsfw gate is off, so neither the row nor its cover path
    # is serialized into the response.
    if refresh:
        _invalidate_cache()
    all_outputs = visible_outputs()

    if file_type and file_type != "all":
        # Accept both singular ("image") and plural ("images") spellings.
        plural_map = {
            "images": "image",
            "videos": "video",
            "audios": "audio",
            "3d": "3d",
        }
        normalized = plural_map.get(file_type, file_type)
        all_outputs = [o for o in all_outputs if o.file_type == normalized]

    # Search filter
    if search:
        search_lower = search.lower()
        all_outputs = [
            o
            for o in all_outputs
            if search_lower in o.filename.lower()
            or (o.metadata and search_lower in str(o.metadata).lower())
        ]

    # Model filter — matches metadata.model from sidecar metadata
    if model:
        model_lower = model.lower()
        all_outputs = [
            o
            for o in all_outputs
            if o.metadata and model_lower in str(o.metadata.get("model", "")).lower()
        ]

    # Date filters
    if date_from:
        try:
            df = datetime.fromisoformat(date_from)
            all_outputs = [
                o
                for o in all_outputs
                if o.created_at and datetime.fromisoformat(o.created_at) >= df
            ]
        except (ValueError, TypeError):
            pass
    if date_to:
        try:
            dt = datetime.fromisoformat(date_to)
            all_outputs = [
                o
                for o in all_outputs
                if o.created_at and datetime.fromisoformat(o.created_at) <= dt
            ]
        except (ValueError, TypeError):
            pass

    total = len(all_outputs)
    images_count = sum(1 for o in all_outputs if o.file_type == "image")
    videos_count = sum(1 for o in all_outputs if o.file_type == "video")
    audio_count = sum(1 for o in all_outputs if o.file_type == "audio")
    models_3d_count = sum(1 for o in all_outputs if o.file_type == "3d")

    await _ensure_video_covers(all_outputs)

    page = all_outputs[offset : offset + limit]
    return OutputsResponse(
        outputs=page,
        total=total,
        images_count=images_count,
        videos_count=videos_count,
        audio_count=audio_count,
        models_3d_count=models_3d_count,
    )


@router.get("/recent", response_model=list[OutputFile])
async def list_recent_outputs(
    limit: int = Query(20, ge=1, le=200, description="Maximum number of results"),
) -> list[OutputFile]:
    """List the most recently created outputs.

    Must be declared before ``/{file_type}`` — otherwise ``recent`` is
    captured as a file_type and rejected with 400.

    This is the home page's "Your recent videos" feed. Filtering happens
    before the limit is applied, so a flagged item never occupies one of the
    few slots the dashboard shows.
    """
    # _scan_with_cache() returns results sorted by created_at descending.
    # Auto-generate thumbnails for videos missing covers so the dashboard's
    # "recent videos" feed renders poster frames instead of placeholder icons.
    recent = visible_outputs()
    await _ensure_video_covers(recent)
    return recent[:limit]


@router.get("/nsfw", response_model=list[OutputFile])
async def list_nsfw_outputs(
    limit: int = Query(200, ge=1, le=500, description="Maximum number of results"),
) -> list[OutputFile]:
    """List the items flagged NSFW -- the /nsfw section's only data source.

    Returns an empty list while ``show_nsfw`` is off, so the section is gated
    server-side: guessing the URL does not hand back the items or their
    thumbnails. Declared before ``/{file_type}`` for the same reason as
    ``/recent``.
    """
    if not gate_enabled():
        return []
    flagged = flagged_paths()
    if not flagged:
        return []
    nsfw = [item for item in _scan_with_cache() if item.relative_path in flagged]
    await _ensure_video_covers(nsfw)
    return nsfw[:limit]


@router.post("/nsfw")
async def set_nsfw_flag(body: NsfwFlagRequest) -> dict:
    """Flag (or unflag) one library item as NSFW.

    Per-item and manual by design: no classification, no scanning, no bulk
    flagging. The item stays exactly where it is on disk -- only its
    visibility changes.
    """
    relative_path = body.relative_path.strip()
    if not relative_path:
        raise HTTPException(status_code=400, detail="relative_path is required")
    state = set_flagged(relative_path, flagged=body.nsfw)
    return {
        "relative_path": relative_path,
        "nsfw": state,
        "show_nsfw": gate_enabled(),
    }


def _sha256_file(path: Path) -> str:
    """Streamed sha256 of a file (same pattern as the audio dedup scan)."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicate_groups(outputs: list[OutputFile]) -> list[dict]:
    """Group byte-identical outputs, hashing only same-size candidates.

    Size is the cheap first pass: a file whose size is unique in the
    library cannot have an exact duplicate, so it is never read. Only
    same-size candidates get a sha256. Members come back oldest first
    (index 0 is the keeper the panel's keep-oldest action preserves),
    and ``wasted_bytes`` is what trashing the rest would reclaim.
    """
    by_size: dict[int, list[OutputFile]] = defaultdict(list)
    for output in outputs:
        if output.size_bytes > 0:
            by_size[output.size_bytes].append(output)

    groups: list[dict] = []
    for size, candidates in by_size.items():
        if len(candidates) < 2:
            continue
        by_hash: dict[str, list[OutputFile]] = defaultdict(list)
        for candidate in candidates:
            try:
                digest = _sha256_file(Path(candidate.path))
            except OSError:
                continue
            by_hash[digest].append(candidate)
        for digest, members in by_hash.items():
            if len(members) < 2:
                continue
            members.sort(key=lambda o: (o.created_at, o.relative_path))
            groups.append(
                {
                    "hash": digest,
                    "files": [o.relative_path for o in members],
                    "wasted_bytes": size * (len(members) - 1),
                }
            )
    groups.sort(key=lambda g: (-g["wasted_bytes"], g["hash"]))
    return groups


@router.get("/duplicates/groups")
async def list_duplicate_groups(
    quick: bool = Query(  # noqa: FBT001 — legacy call shape for duplicate panel
        default=True,
        description="Accepted for the panel's call shape; grouping is always size-first",
    ),
) -> list[dict]:
    """Exact-duplicate groups across the visible library.

    Declared before ``/{file_type}``: this two-segment path previously
    matched only the ``DELETE /{file_path:path}`` route shape, so the
    panel's GET answered 405 and the finder could never work (T-PLT-176).
    Runs over ``visible_outputs()`` so NSFW-gated items never leak into
    a group, and in a thread because hashing can read large files.
    """
    del quick  # size-first grouping is the only mode; see find_duplicate_groups
    return await asyncio.to_thread(find_duplicate_groups, visible_outputs())


@router.get("/{file_type}", response_model=list[OutputFile])
async def list_outputs_by_type(
    file_type: str, limit: int = Query(50, ge=1, le=200)
) -> list[OutputFile]:
    """List outputs filtered by type (images, video, audio, 3d)."""
    valid_types = {"images": "image", "video": "video", "audio": "audio", "3d": "3d"}

    if file_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Must be one of: {list(valid_types.keys())}",
        )

    # Use cached scan, minus anything the NSFW gate hides.
    all_outputs = visible_outputs()
    filtered = [o for o in all_outputs if o.file_type == valid_types[file_type]]
    return filtered[:limit]


# ---------------------------------------------------------------------------
# Bulk delete
# ---------------------------------------------------------------------------


@router.post("/bulk-delete")
async def bulk_delete(body: BulkDeleteRequest) -> dict:
    """Delete multiple files at once (for duplicates cleanup)."""
    output_base = Path(config.output_dir).resolve()
    deleted: list[str] = []
    failed: list[dict] = []
    for file_path in body.paths:
        fp = file_path.strip("/").strip()
        if not fp:
            continue
        try:
            full_path = resolve_within(output_base, fp)
        except ValueError:
            failed.append({"path": fp, "error": "not found or escapes"})
            continue
        if not full_path.exists() or not full_path.is_file():
            failed.append({"path": fp, "error": "not found or escapes"})
            continue
        try:
            full_path.unlink()
            for cand in _sidecar_candidates(full_path):
                if cand.exists() and is_within(output_base, cand):
                    try:
                        cand.unlink()
                    except Exception:
                        pass
            deleted.append(fp)
        except Exception as e:
            failed.append({"path": fp, "error": str(e)})
    _invalidate_cache()
    return {"success": True, "deleted": deleted, "failed": failed, "deleted_count": len(deleted)}


# ---------------------------------------------------------------------------
# Delete single file
# ---------------------------------------------------------------------------


@router.delete("/{file_path:path}")
async def delete_output(file_path: str) -> dict:
    """Delete an output file by its path (relative to the output directory)."""
    file_path = file_path.strip("/")
    output_base = Path(config.output_dir).resolve()
    try:
        full_path = resolve_within(output_base, file_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Path escapes the output directory") from None

    if not full_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    if not full_path.is_file():
        raise HTTPException(status_code=400, detail="Path is not a file")

    try:
        full_path.unlink()

        # Remove JSON + cover sidecars (shared candidate list)
        for cand in _sidecar_candidates(full_path):
            if cand.exists() and is_within(output_base, cand):
                try:
                    cand.unlink()
                except Exception:
                    pass

        return {"success": True, "message": f"Deleted {full_path.name} (+ sidecars)"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}") from e
    finally:
        _invalidate_cache()


# ---------------------------------------------------------------------------
# Rename
# ---------------------------------------------------------------------------


@router.post("/{file_path:path}/rename")
async def rename_output(file_path: str, body: RenameRequest) -> dict:
    """Rename an output file (and its sidecars: .json, cover .jpg)."""
    file_path = file_path.strip("/")
    try:
        new_name = sanitize_filename(body.new_name.strip())
    except ValueError:
        raise HTTPException(
            status_code=400, detail="new_name must be a plain filename, no path separators"
        ) from None
    if len(new_name) > 200:
        raise HTTPException(status_code=400, detail="Filename too long")
    output_base = Path(config.output_dir).resolve()
    try:
        full_path = resolve_within(output_base, file_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Path escapes output directory") from None
    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    # Prevent overwriting
    new_path = full_path.with_name(new_name)
    if not is_within(output_base, new_path):
        raise HTTPException(status_code=400, detail="New path escapes output directory")
    if new_path.exists():
        raise HTTPException(status_code=409, detail=f"Target already exists: {new_name}")

    try:
        full_path.rename(new_path)

        # Rename sidecars if they exist (same candidate list as delete).
        for old_cand, new_cand in _sidecar_rename_pairs(full_path, new_path):
            if old_cand.exists() and is_within(output_base, old_cand):
                if not new_cand.exists():
                    try:
                        old_cand.rename(new_cand)
                    except Exception:
                        pass

        new_rel = new_path.relative_to(output_base).as_posix()
        return {
            "success": True,
            "message": f"Renamed to {new_name}",
            "new_path": new_rel,
            "new_name": new_name,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Rename failed: {str(e)}") from e
    finally:
        _invalidate_cache()


# ---------------------------------------------------------------------------
# Thumbnails
# ---------------------------------------------------------------------------


@router.post("/regenerate-thumbnails")
async def regenerate_thumbnails() -> dict:
    """Regenerate video thumbnails for all video files missing covers.

    Scans output/video/ and runs FFmpeg frame extraction on any .mp4/.webm
    that lacks a .jpg sidecar. Returns count of successful extractions.
    """
    output_base = Path(config.output_dir)
    video_dir = output_base / "video"

    if not video_dir.exists():
        return {"success": True, "message": "No video directory", "generated": 0, "total": 0}

    generated = 0
    total = 0

    for video_path in _iter_media_files(video_dir):
        if video_path.suffix.lower() not in {".mp4", ".webm", ".mov", ".mkv", ".m4v", ".avi"}:
            continue

        total += 1
        cover = await extract_video_thumbnail(video_path, output_base)
        if cover:
            generated += 1

    return {
        "success": True,
        "message": f"Generated {generated} thumbnail(s) from {total} video(s)",
        "generated": generated,
        "total": total,
    }


@router.get("/comfyui/{file_path:path}")
async def get_comfyui_output_file(file_path: str):
    """Serve a file from ComfyUI's output dir (GLB 3D assets scanned into the library)."""
    try:
        candidate = resolve_within(comfyui_output_dir(), file_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid path") from None
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(candidate))


@router.get("/3d/thumbnail/{filename:path}")
async def get_3d_thumbnail(filename: str):
    """Generate and return a thumbnail for a 3D model."""
    # Find the GLB file
    output_base = Path(config.output_dir)
    glb_path = None

    # Search in generated_3d directory. ``filename`` is a {path} param, so a
    # crafted value ("../../x.glb") could otherwise escape the directory and
    # hand an arbitrary .glb on disk to Blender -- keep it contained.
    gen3d_dir = output_base / "generated_3d"
    candidate = gen3d_dir / filename
    if (
        candidate.exists()
        and candidate.suffix.lower() == ".glb"
        and is_within(gen3d_dir, candidate)
    ):
        glb_path = candidate

    # Search in ComfyUI output directory
    if not glb_path:
        comfyui_output = comfyui_output_dir()
        if comfyui_output.exists():
            for glb_file in comfyui_output.rglob("*.glb"):
                if glb_file.name == filename:
                    glb_path = glb_file
                    break

    if not glb_path or not glb_path.exists():
        raise HTTPException(status_code=404, detail="3D model not found")

    # Generate thumbnail path
    thumb_dir = output_base / "thumbnails" / "3d"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    thumb_path = thumb_dir / f"{glb_path.stem}.png"

    # Return cached thumbnail if it exists and is newer than the GLB
    if thumb_path.exists():
        glb_mtime = glb_path.stat().st_mtime
        thumb_mtime = thumb_path.stat().st_mtime
        if thumb_mtime > glb_mtime:
            return FileResponse(str(thumb_path), media_type="image/png")

    # Generate thumbnail using Blender
    import subprocess

    blender_exe = config.blender_exe
    if not blender_exe:
        logger.error("Blender executable not found (set blender_exe in config/settings.json)")
        raise HTTPException(status_code=500, detail="Blender not configured")
    script_path = Path(__file__).parent.parent / "services" / "generate_thumbnail.py"
    try:
        result = await _run_subprocess_thread(
            [
                blender_exe,
                "--background",
                "--python",
                str(script_path),
                "--",
                str(glb_path),
                str(thumb_path),
                "256",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode == 0 and thumb_path.exists():
            return FileResponse(str(thumb_path), media_type="image/png")
        else:
            logger.error(f"Thumbnail generation failed: {result.stderr}")
            raise HTTPException(status_code=500, detail="Failed to generate thumbnail")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Thumbnail generation timed out") from None
    except Exception as e:
        logger.error(f"Thumbnail generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Filesystem watch events (go-watcher sidecar, :3852)
# ---------------------------------------------------------------------------


@router.post("/watch-event")
async def watch_event(payload: WatchEventRequest) -> dict:
    """Receive a filesystem event from the go-watcher sidecar.

    Invalidates the listing cache immediately (the mtime walk would catch
    the change within ~5 s anyway, but deletes of the newest file can hide
    behind the TTL) and broadcasts ``outputs_changed`` so connected clients
    refetch instead of waiting for their next poll or mount.
    """
    event = payload.event if payload.event in {"created", "modified", "deleted"} else "modified"
    try:
        resolved = Path(payload.path).resolve()
        resolved.relative_to(Path(config.output_dir).resolve())
    except (OSError, ValueError):
        raise HTTPException(status_code=400, detail="path outside output dir") from None

    _invalidate_cache()
    await sse_manager.broadcast(
        "outputs_changed",
        {"path": payload.path, "event": event},
        priority="low",
    )

    # Eager media warm: settled video/audio writes get their poster frame
    # and probe/loudness/waveform sidecar fields generated up front
    # (go-media ops inside the helpers) instead of waiting for the first
    # listing scan or card render to need them. ``resolved`` is already
    # verified inside output_dir above.
    file_kind = get_file_type(payload.path)
    if event == "created" and file_kind in ("video", "audio") and resolved.is_file():
        asyncio.create_task(_warm_media_assets(resolved, file_kind))
    return {"ok": True}


async def _warm_media_assets(media_path: Path, file_kind: str) -> None:
    """Background thumbnail + metadata warm for watcher-reported media."""
    tasks = [_warm_media_metadata(media_path)]
    if file_kind == "video":
        tasks.append(_warm_video_thumbnail(media_path, Path(config.output_dir).resolve()))
    await asyncio.gather(*tasks, return_exceptions=True)


async def _warm_video_thumbnail(video_path: Path, base: Path) -> None:
    """Background poster-frame generation for watcher-reported videos."""
    try:
        await extract_video_thumbnail(video_path, base)
    except Exception:
        logger.debug("watch-event thumbnail warm failed for %s", video_path, exc_info=True)


def _probe_duration(probe: dict) -> float | None:
    """Container duration in seconds from an ffprobe JSON dict."""
    try:
        duration = float((probe.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        return None
    return round(duration, 2) if duration > 0 else None


def _analysis_sidecar_path(media_path: Path) -> Path:
    """Existing sidecar candidate if any, else the conventional <stem>.json."""
    for cand in (
        media_path.with_suffix(".json"),
        media_path.with_suffix(media_path.suffix + ".json"),
    ):
        if cand.exists():
            return cand
    return media_path.with_suffix(".json")


def _write_analysis_sidecar(media_path: Path, data: dict) -> None:
    """Atomically merge-write the analysis fields next to the media file."""
    path = _analysis_sidecar_path(media_path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


async def _warm_media_metadata(media_path: Path) -> None:
    """Probe duration + loudness + waveform into the file's JSON sidecar.

    Merges into any existing sidecar (ComfyUI prompt/seed data must
    survive) and stamps ``analyzed_mtime`` so a rewrite re-triggers the
    analysis while repeat watcher events for an unchanged file are free.
    The scanner's ``_extract_audio_fields`` picks these keys up on the
    next listing; video files get them too so cards can show duration.
    """
    from ..services import ffmpeg_tools

    try:
        existing = load_sidecar_metadata(media_path) or {}
        mtime = media_path.stat().st_mtime
        if existing.get("analyzed_mtime") == mtime and existing.get("duration_seconds"):
            return
        probe = await ffmpeg_tools.probe_media(str(media_path))
        merged = dict(existing)
        duration = _probe_duration(probe)
        if duration:
            merged["duration_seconds"] = duration
        has_audio = any(s.get("codec_type") == "audio" for s in probe.get("streams") or [])
        if has_audio:
            loudness = await ffmpeg_tools.compute_loudness(str(media_path))
            lufs = loudness.get("integrated_lufs")
            if lufs is not None:
                merged["loudness_lufs"] = lufs
            waveform = await ffmpeg_tools.extract_waveform(str(media_path))
            peaks = waveform.get("peaks") or []
            if peaks:
                merged["waveform"] = {
                    "amplitude_envelope": peaks,
                    "rms": waveform.get("rms", []),
                    "db_peaks": waveform.get("db_peaks", []),
                    "sample_rate": waveform.get("sample_rate"),
                    "channels": waveform.get("channels"),
                }
        merged["analyzed_mtime"] = mtime
        await asyncio.to_thread(_write_analysis_sidecar, media_path, merged)
        _invalidate_cache()
    except Exception:
        logger.debug("watch-event metadata warm failed for %s", media_path, exc_info=True)
