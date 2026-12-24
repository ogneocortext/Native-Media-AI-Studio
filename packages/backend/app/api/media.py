"""Media inspection API routes.

Exposes previously internal-only FFmpeg capabilities to the frontend:
- GET /api/media/probe       -> FFprobe metadata
- GET /api/media/loudness    -> EBU R128 loudness (LUFS)
- GET /api/media/waveform    -> downsampled waveform peaks
- POST /api/media/thumbnail  -> timestamp-specific frame extraction
- POST /api/media/cover      -> manual cover regeneration
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ..core.config import PROJECT_ROOT, config
from ..services import ffmpeg_tools
from ..services.ffmpeg_tools import (
    compute_loudness,
    extract_thumbnail_at_time,
    extract_waveform,
    probe_media,
    regenerate_cover,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/media", tags=["Media"])

# Resolve media roots the same way outputs.py does.
OUTPUT_BASE = Path(config.output_dir)
AUDIO_DIR = PROJECT_ROOT / "output" / "audio"
VIDEO_DIR = PROJECT_ROOT / "output" / "video"


def _resolve_safe_path(path: str) -> tuple[Path | None, str | None]:
    """Resolve a frontend-provided path safely inside the output directory.

    Returns ``(resolved_path, error)``.  On success ``error`` is ``None``.
    On failure ``resolved_path`` is ``None`` and ``error`` describes the problem.
    """
    target = Path(path)
    if not target.is_absolute():
        target = OUTPUT_BASE / path
    try:
        target = target.resolve()
        target.relative_to(OUTPUT_BASE.resolve())
    except ValueError:
        return None, "path must point to a file inside the output directory"
    if not target.exists() or not target.is_file():
        return None, "file not found"
    return target, None


# =============================================================================
# Probe
# =============================================================================


class ProbeResponse(BaseModel):
    path: str
    relative_path: str | None = None
    probe: dict | None = None
    error: str | None = None


@router.get("/probe", response_model=ProbeResponse)
async def probe(
    request: Request,
    path: str = Query(..., description="Absolute or relative path under output/"),
) -> ProbeResponse:
    """Return FFprobe metadata for a media file.

    Accepts either an absolute path inside the project's output directory or a
    path relative to ``output/``.  Paths outside ``output/`` are rejected.
    """
    target, err = _resolve_safe_path(path)
    if err:
        raise HTTPException(status_code=400, detail=err)

    data = await probe_media(target)
    rel = None
    try:
        rel = target.relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        pass
    return ProbeResponse(path=str(target), relative_path=rel, probe=data or None)


# =============================================================================
# Loudness
# =============================================================================


class LoudnessResponse(BaseModel):
    path: str
    relative_path: str | None = None
    integrated_lufs: float | None = None
    loudness_range: float | None = None
    true_peak: float | None = None
    error: str | None = None


@router.get("/loudness", response_model=LoudnessResponse)
async def loudness(
    request: Request,
    path: str = Query(..., description="Absolute or relative path under output/"),
) -> LoudnessResponse:
    """Compute EBU R128 loudness metrics for a media file."""
    target, err = _resolve_safe_path(path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    result = await compute_loudness(target)
    rel = None
    try:
        rel = target.relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        pass
    return LoudnessResponse(
        path=str(target),
        relative_path=rel,
        integrated_lufs=result.get("integrated_lufs"),
        loudness_range=result.get("loudness_range"),
        true_peak=result.get("true_peak"),
        error=result.get("error"),
    )


# =============================================================================
# Waveform
# =============================================================================


class WaveformResponse(BaseModel):
    path: str
    relative_path: str | None = None
    peaks: list[float] = []
    rms: list[float] = []
    db_peaks: list[float] = []
    count: int = 0
    sample_rate: int | None = None
    channels: int | None = None
    duration: float | None = None
    error: str | None = None


@router.get("/waveform", response_model=WaveformResponse)
async def waveform(
    request: Request,
    path: str = Query(..., description="Absolute or relative path under output/"),
    max_points: int = Query(240, ge=16, le=1200),
) -> WaveformResponse:
    """Return a downsampled amplitude envelope for waveform visualization."""
    target, err = _resolve_safe_path(path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    result = await extract_waveform(target, max_points=max_points)
    rel = None
    try:
        rel = target.relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        pass
    return WaveformResponse(
        path=str(target),
        relative_path=rel,
        peaks=result.get("peaks", []),
        rms=result.get("rms", []),
        db_peaks=result.get("db_peaks", []),
        count=int(result.get("count", 0)),
        sample_rate=result.get("sample_rate"),
        channels=result.get("channels"),
        duration=result.get("duration"),
        error=result.get("error"),
    )


# =============================================================================
# Thumbnail at timestamp
# =============================================================================


class ThumbnailRequest(BaseModel):
    path: str = Field(..., description="Absolute or relative path under output/")
    time_sec: float = Field(default=1.0, ge=0.0, le=3600.0)
    width: int = Field(default=480, ge=64, le=7680)


class ThumbnailResponse(BaseModel):
    path: str
    relative_path: str | None = None
    thumbnail_path: str | None = None
    error: str | None = None


@router.post("/thumbnail", response_model=ThumbnailResponse)
async def thumbnail(body: ThumbnailRequest, request: Request) -> ThumbnailResponse:
    """Extract a frame at an arbitrary timestamp from a video file."""
    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    thumb = await extract_thumbnail_at_time(
        target,
        time_sec=body.time_sec,
        width=body.width,
    )
    rel = None
    if thumb:
        try:
            rel = Path(thumb).relative_to(OUTPUT_BASE.resolve()).as_posix()
        except ValueError:
            rel = thumb
    return ThumbnailResponse(
        path=str(target),
        relative_path=rel,
        thumbnail_path=thumb,
    )


# =============================================================================
# Cover regeneration
# =============================================================================


class CoverRegenerateResponse(BaseModel):
    path: str
    relative_path: str | None = None
    cover_image: str | None = None
    error: str | None = None


@router.post("/cover", response_model=CoverRegenerateResponse)
async def cover_regenerate(
    request: Request,
    path: str = Query(..., description="Absolute or relative path under output/"),
) -> CoverRegenerateResponse:
    """Force re-extraction of embedded cover art for an audio file."""
    target, err = _resolve_safe_path(path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    cover = await regenerate_cover(target)
    rel = None
    if cover:
        cover_path = Path(cover)
        if cover_path.is_absolute():
            try:
                rel = cover_path.relative_to(OUTPUT_BASE.resolve()).as_posix()
            except ValueError:
                rel = None
        else:
            rel = cover_path.as_posix()
    return CoverRegenerateResponse(
        path=str(target),
        relative_path=rel,
        cover_image=rel,
    )


# =============================================================================
# Edit analysis (scene cuts + silence detection -> rough-cut suggestions)
# =============================================================================


class EditAnalysisRequest(BaseModel):
    path: str = Field(description="Absolute or relative path under output/")
    threshold: float = Field(
        default=10.0,
        ge=1.0,
        le=100.0,
        description="scdet sensitivity (higher = fewer, stronger cuts only)",
    )
    refresh: bool = Field(
        default=False,
        description="Re-run detection even when a cached analysis exists",
    )
    beat_times: list[float] | None = Field(
        default=None,
        description="Optional beat grid (seconds) from audio analysis; scene "
        "cut points are snapped to the nearest beat for the response",
    )


class EditAnalysisResponse(BaseModel):
    path: str
    relative_path: str | None = None
    cached: bool = False
    analysis: dict | None = None
    error: str | None = None


def _edit_analysis_cache_key(threshold: float) -> str:
    return f"edit_analysis_t{threshold:g}"


def _read_cached_edit_analysis(target: Path, threshold: float) -> dict | None:
    """Return the cached analysis for this file+threshold, or None."""
    from .outputs_scanner import load_sidecar_metadata

    sidecar = load_sidecar_metadata(target) or {}
    entry = sidecar.get(_edit_analysis_cache_key(threshold))
    if not isinstance(entry, dict):
        return None
    mtime = target.stat().st_mtime
    if entry.get("mtime") != mtime:
        return None
    return entry.get("analysis")


def _write_cached_edit_analysis(target: Path, threshold: float, analysis: dict) -> None:
    """Merge-write the analysis into the media sidecar JSON."""
    import json as _json

    from ..core.media import _sidecar_candidates
    from .outputs_scanner import load_sidecar_metadata

    sidecar_path = next(
        (c for c in _sidecar_candidates(target) if c.exists()),
        target.with_suffix(".json"),
    )
    existing: dict = {}
    if sidecar_path.exists():
        try:
            existing = _json.loads(sidecar_path.read_text(encoding="utf-8"))
        except Exception:
            existing = load_sidecar_metadata(target) or {}
    existing[_edit_analysis_cache_key(threshold)] = {
        "mtime": target.stat().st_mtime,
        "analyzed_at": datetime.now().isoformat(),
        "analysis": analysis,
    }
    tmp = sidecar_path.with_name(sidecar_path.name + ".tmp")
    tmp.write_text(_json.dumps(existing, indent=2), encoding="utf-8")
    tmp.replace(sidecar_path)


@router.post("/edit-analysis", response_model=EditAnalysisResponse)
async def edit_analysis(body: EditAnalysisRequest) -> EditAnalysisResponse:
    """Detect scene cuts and silences; suggest rough-cut keep segments.

    Runs the go-media ``scene_detect`` job (local ffmpeg fallback) and
    caches the result in the media sidecar keyed by file mtime + threshold.
    """
    from ..services import edit_analysis as ea

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    if not body.refresh:
        cached = _read_cached_edit_analysis(target, body.threshold)
        if cached is not None:
            return EditAnalysisResponse(path=str(target), cached=True, analysis=cached)

    try:
        analysis = await ea.analyze_edit_points(target, threshold=body.threshold)
    except Exception as exc:
        logger.exception("edit analysis failed for %s", target)
        return EditAnalysisResponse(path=str(target), error=str(exc))

    await asyncio.to_thread(_write_cached_edit_analysis, target, body.threshold, analysis)
    return EditAnalysisResponse(path=str(target), cached=False, analysis=analysis)


@router.get("/edit-analysis", response_model=EditAnalysisResponse)
async def get_edit_analysis(
    request: Request,
    path: str = Query(..., description="Absolute or relative path under output/"),
    threshold: float = Query(default=10.0, ge=1.0, le=100.0),
) -> EditAnalysisResponse:
    """Return the cached edit analysis for a media file (no re-run)."""
    target, err = _resolve_safe_path(path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)
    cached = _read_cached_edit_analysis(target, threshold)
    return EditAnalysisResponse(path=str(target), cached=cached is not None, analysis=cached)


class RoughCutRequest(BaseModel):
    path: str = Field(description="Absolute or relative path under output/")
    keep_segments: list[list[float]] | None = Field(
        default=None,
        description="Explicit [start,end] ranges; defaults to the cached "
        "analysis keep_segments (silence-removed)",
    )
    threshold: float = Field(default=10.0, ge=1.0, le=100.0)


class RoughCutResponse(BaseModel):
    success: bool
    output_path: str | None = None
    relative_path: str | None = None
    segments: int | None = None
    kept_seconds: float | None = None
    error: str | None = None


@router.post("/rough-cut", response_model=RoughCutResponse)
async def rough_cut(body: RoughCutRequest) -> RoughCutResponse:
    """Render a rough cut: re-encode approved keep-segments to MP4.

    Without explicit ``keep_segments`` this uses the cached edit analysis
    (scene cuts + silence removal). Output lands in ``output/video/``.
    """
    from ..services import edit_analysis as ea

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    segments = body.keep_segments
    if segments is None:
        cached = _read_cached_edit_analysis(target, body.threshold)
        if cached:
            segments = cached.get("keep_segments")
    if not segments:
        return RoughCutResponse(
            success=False,
            error="no keep segments -- run edit-analysis first or pass keep_segments",
        )

    out_dir = OUTPUT_BASE / "video"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"rough_cut_{target.stem}_{int(datetime.now().timestamp())}.mp4"

    try:
        result = await ea.render_rough_cut(target, segments, out_path)
    except Exception as exc:
        logger.exception("rough cut failed for %s", target)
        return RoughCutResponse(success=False, error=str(exc))

    try:
        rel = Path(result["output_path"]).relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        rel = None
    return RoughCutResponse(
        success=True,
        output_path=result["output_path"],
        relative_path=rel,
        segments=result["segments"],
        kept_seconds=result["kept_seconds"],
    )


# =============================================================================
# Platform delivery specs + loudness normalization
# =============================================================================


@router.get("/platform-specs")
async def platform_specs() -> dict:
    """Return the platform delivery-spec table (loudness, resolution, notes)."""
    from ..services import platform_specs as ps

    return {"platforms": ps.list_specs(), "default": ps.DEFAULT_PLATFORM}


class LoudnessCheckRequest(BaseModel):
    path: str = Field(description="Absolute or relative path under output/")
    platform: str = Field(
        default="youtube",
        description="Platform key from /platform-specs (youtube, tiktok, "
        "instagram_reels, broadcast_us, ...)",
    )


class LoudnessCheckResponse(BaseModel):
    path: str
    platform: str
    target_lufs: float | None = None
    target_tp: float | None = None
    measured_lufs: float | None = None
    measured_tp: float | None = None
    delta_lu: float | None = None
    passed: bool | None = None
    notes: str | None = None
    error: str | None = None


@router.post("/loudness-check", response_model=LoudnessCheckResponse)
async def loudness_check(body: LoudnessCheckRequest) -> LoudnessCheckResponse:
    """Measure a file's loudness and grade it against a platform spec.

    Streaming platforms normalize toward -14 LUFS and only attenuate, so a
    file already hotter than target loses punch; broadcast targets (-23/-24)
    are a different master entirely. ``passed`` is True when integrated
    loudness is within 1 LU of target and true peak is under the ceiling.
    """
    from ..services import platform_specs as ps

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    spec = ps.get_spec(body.platform)
    if spec is None:
        raise HTTPException(
            status_code=400,
            detail=f"unknown platform '{body.platform}' -- see /platform-specs",
        )

    loud = await compute_loudness(target)
    lufs = loud.get("integrated_lufs")
    tp = loud.get("true_peak")
    target_lufs = spec.get("lufs")
    target_tp = spec.get("tp")

    passed = None
    delta = None
    if lufs is not None and target_lufs is not None:
        delta = round(lufs - target_lufs, 2)
        peak_ok = tp is None or target_tp is None or tp <= target_tp + 0.3
        passed = abs(delta) <= 1.0 and peak_ok

    return LoudnessCheckResponse(
        path=str(target),
        platform=body.platform,
        target_lufs=target_lufs,
        target_tp=target_tp,
        measured_lufs=lufs,
        measured_tp=tp,
        delta_lu=delta,
        passed=passed,
        notes=spec.get("notes"),
    )


class NormalizeRequest(BaseModel):
    path: str = Field(description="Absolute or relative path under output/")
    platform: str = Field(
        default="youtube",
        description="Platform key; its lufs/tp become the loudnorm target",
    )
    lufs: float | None = Field(default=None, description="Override integrated LUFS target")
    tp: float | None = Field(default=None, description="Override true-peak dBTP")


class NormalizeResponse(BaseModel):
    success: bool
    output_path: str | None = None
    relative_path: str | None = None
    target_lufs: float | None = None
    error: str | None = None


async def _normalize_local(
    src: Path, dst: Path, lufs: float, tp: float, timeout: float = 900.0
) -> None:
    """Local ffmpeg loudnorm fallback (video stream copied, audio filtered)."""
    ffmpeg = ffmpeg_tools._find_binary("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found")
    proc = await asyncio.create_subprocess_exec(
        ffmpeg,
        "-y",
        "-hide_banner",
        "-nostats",
        "-i",
        str(src),
        "-af",
        f"loudnorm=I={lufs}:TP={tp}:LRA=11",
        "-ar",
        "48000",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(dst),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        raise
    if proc.returncode != 0 or not dst.exists():
        tail = (stderr or b"").decode("utf-8", errors="replace")[-400:]
        raise RuntimeError(f"normalize failed: {tail}")


@router.post("/normalize", response_model=NormalizeResponse)
async def normalize(body: NormalizeRequest) -> NormalizeResponse:
    """Render a platform-targeted loudness-normalized copy of a media file.

    Uses the go-media ``normalize`` job when the sidecar is up (async,
    output appears at completion), else a local ffmpeg loudnorm pass.
    Output lands beside the source as ``<stem>_<platform>_norm.<ext>``.
    """
    from ..services import go_media_client
    from ..services import platform_specs as ps

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)

    spec = ps.get_spec(body.platform)
    if spec is None:
        raise HTTPException(
            status_code=400,
            detail=f"unknown platform '{body.platform}' -- see /platform-specs",
        )
    lufs = body.lufs if body.lufs is not None else spec.get("lufs")
    tp = body.tp if body.tp is not None else spec.get("tp")
    if lufs is None:
        return NormalizeResponse(
            success=False,
            error=f"platform '{body.platform}' has no loudness target "
            "(visual-only spec) -- pass explicit lufs/tp",
        )
    tp = tp if tp is not None else -1.0

    out_path = target.with_name(f"{target.stem}_{body.platform}_norm{target.suffix}")

    done = False
    if await go_media_client.media_available():
        try:
            resp = await go_media_client.normalize_audio(
                str(target), str(out_path), lufs=float(lufs), tp=float(tp)
            )
            job_id = resp.get("job_id")
            if job_id:
                deadline = asyncio.get_event_loop().time() + 900
                while asyncio.get_event_loop().time() < deadline:
                    if out_path.exists() and out_path.stat().st_size > 1024:
                        done = True
                        break
                    await asyncio.sleep(2)
        except Exception as exc:
            logger.info("go-media normalize failed, using local ffmpeg: %s", exc)

    if not done:
        await _normalize_local(target, out_path, float(lufs), float(tp))

    try:
        rel = out_path.relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        rel = None
    return NormalizeResponse(
        success=True,
        output_path=str(out_path),
        relative_path=rel,
        target_lufs=float(lufs),
    )


# =============================================================================
# Video chapters
# =============================================================================


class VideoChaptersRequest(BaseModel):
    path: str = Field(..., description="Video path under output/")


class VideoChaptersResponse(BaseModel):
    success: bool
    filename: str | None = None
    chapters: list[dict] = []
    chapters_count: int = 0
    meets_youtube_rules: bool = False
    raw_sections: int = 0
    error: str | None = None


@router.post("/video-chapters", response_model=VideoChaptersResponse)
async def video_chapters(body: VideoChaptersRequest) -> VideoChaptersResponse:
    """Extract a video's audio track, run the full DSP analysis, and fold the
    sections into YouTube-rule chapters.

    This is the video counterpart of ``GET /api/audio/chapters/{filename}``:
    it works on any video under ``output/`` without requiring the track to be
    uploaded to the audio library first. Analysis runs on the extracted .m4a
    in a temp dir -- nothing is written back to the library.
    """
    import tempfile
    import uuid

    from ..services.audio_analyzer import LIBROSA_AVAILABLE, AudioAnalyzer
    from ..services.video_import import extract_audio
    from .audio_analysis import _build_analysis_result, _sections_to_chapters

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)
    if target.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"):
        return VideoChaptersResponse(success=False, error=f"not a video file: {target.name}")
    if not LIBROSA_AVAILABLE:
        return VideoChaptersResponse(success=False, error="librosa not installed")

    try:
        with tempfile.TemporaryDirectory(prefix="vidchap_") as td:
            audio_path = Path(td) / "track.m4a"
            extraction = await asyncio.to_thread(extract_audio, target, audio_path)
            if not extraction.ok:
                return VideoChaptersResponse(
                    success=False, error=f"audio extraction failed: {extraction.detail}"
                )

            analyzer = AudioAnalyzer()
            unique_id = str(uuid.uuid4())[:8]
            result = await asyncio.to_thread(
                analyzer.analyze_file, str(audio_path), job_id=unique_id, backend="librosa"
            )
            analysis_result = _build_analysis_result(result, unique_id, audio_path, analyzer)
    except Exception as exc:
        logger.error("video-chapters failed for %s: %s", target.name, exc)
        return VideoChaptersResponse(success=False, error=str(exc))

    duration = float(analysis_result.get("duration_seconds") or 0)
    chapters, raw_count = _sections_to_chapters(analysis_result.get("sections") or [], duration)
    return VideoChaptersResponse(
        success=True,
        filename=target.name,
        chapters=chapters,
        chapters_count=len(chapters),
        meets_youtube_rules=len(chapters) >= 3,
        raw_sections=raw_count,
    )


class ReframeRequest(BaseModel):
    path: str = Field(..., description="Video path under output/")
    aspect: str = Field(default="vertical", description="vertical|square|widescreen|portrait4x5")
    dry_run: bool = Field(default=False, description="Return the crop plan without rendering")


class ReframeResponse(BaseModel):
    success: bool
    output_path: str | None = None
    relative_path: str | None = None
    aspect: str | None = None
    out_w: int | None = None
    out_h: int | None = None
    segments: int | None = None
    faces_found: int | None = None
    cuts_source: str | None = None
    plan: dict | None = None
    error: str | None = None


@router.get("/reframe/aspects")
async def reframe_aspects() -> dict:
    """Supported reframe target aspects."""
    from ..services.face_reframe import ASPECTS

    return {"aspects": {k: f"{w}:{h}" for k, (w, h) in ASPECTS.items()}}


@router.post("/reframe", response_model=ReframeResponse)
async def reframe(body: ReframeRequest) -> ReframeResponse:
    """Subject-tracked reframe: detect faces on scene midpoints, then render a
    per-segment crop+scale pass to the target aspect (default 9:16 vertical).

    ``dry_run=true`` returns the crop plan (segment count, face coverage,
    output dimensions) without encoding. The render lands beside the source
    as ``<stem>_reframe_<aspect>.mp4``.
    """
    from ..services import face_reframe

    target, err = _resolve_safe_path(body.path)
    if err:
        raise HTTPException(status_code=404 if "not found" in err else 400, detail=err)
    if target.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"):
        return ReframeResponse(success=False, error=f"not a video file: {target.name}")

    try:
        plan = await face_reframe.plan_reframe(target, aspect=body.aspect)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("reframe plan failed for %s: %s", target.name, exc)
        return ReframeResponse(success=False, error=str(exc))

    base = {
        "success": True,
        "aspect": plan["aspect"],
        "out_w": plan["out_w"],
        "out_h": plan["out_h"],
        "segments": len(plan["segments"]),
        "faces_found": plan["faces_found"],
        "cuts_source": plan["cuts_source"],
    }
    if body.dry_run:
        return ReframeResponse(**base, plan=plan)

    out_path = target.with_name(f"{target.stem}_reframe_{body.aspect}{target.suffix}")
    try:
        await face_reframe.render_reframe(target, plan, out_path)
    except Exception as exc:
        logger.error("reframe render failed for %s: %s", target.name, exc)
        return ReframeResponse(**base, error=f"render failed: {exc}")

    try:
        rel = out_path.relative_to(OUTPUT_BASE.resolve()).as_posix()
    except ValueError:
        rel = None
    return ReframeResponse(**base, output_path=str(out_path), relative_path=rel)
