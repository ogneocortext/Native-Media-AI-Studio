"""
Audio analysis endpoints: analyze, beat-map, CUDA, spectral,
ensure-analysis, analyze-all, agent profile.

Extracted from audio.py (T-PLT-120); included by audio.router, so
paths are unchanged. (audio_analysis.py holds the no-route result
builder per D15; these are the HTTP layer.)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from ..services.analysis_resolver import (
    hash_prefix,
    resolve_analysis,
    resolve_by_job_id,
)

# Analysis helpers (result builder, curve maths, visualization suggestions,
# section labelling) moved to app/api/audio_analysis.py. No routes moved - those
# stay here - so this module keeps the endpoints and imports the pure functions
# they call. The list is exactly what is referenced, verified by an AST pass.
from .audio_analysis import (  # noqa: E402
    _ENERGY_CURVE_POINTS,
    _ENVELOPE_POINTS,
    ANALYSIS_SCHEMA_VERSION,
    _apply_llm_sections,
    _build_analysis_result,
    _check_backend_available,
    _downsample_curve,
)

# Shared audio path/extension constants (single source of truth; also used by
# audio_stems.py and audio_edit.py under the same /api/audio prefix).
from .audio_common import (  # noqa: E402
    AUDIO_DIR,
)
from .audio_state import (
    ANALYSIS_DIR,
    SPECTRAL_CACHE_DIR,
    AudioAnalysisResult,
    EnsureAnalysisRequest,
    _analysis_candidates,
    _analysis_is_stale,
    _cache_delete,
    _cache_get,
    _cache_set,
    _store_track,
)

router = APIRouter(tags=["Audio"])

logger = logging.getLogger(__name__)
from .audio_analyze_all import router as _analyze_all_router  # noqa: E402

router.include_router(_analyze_all_router)


@router.post("/analyze", response_model=AudioAnalysisResult)
async def analyze_audio(
    file: UploadFile = File(...),
    backend: str = "sonara",
) -> AudioAnalysisResult:
    """Analyze audio file for tempo, beats, and sections.

    backend: one of librosa, madmom, sonara. Falls back to librosa if unavailable.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Accepts audio and video alike: a dropped .mp4 is converted to .m4a
    # here, so the analysis routes work on video without a separate step.
    safe_name, _converted, _extraction, _deduped = await _store_track(file)
    file_path = AUDIO_DIR / safe_name
    normalized = safe_name.replace("\\", "/")
    # The stored name always begins with the content hash, so the job id is
    # read back from it. These endpoints used to bind `unique_id` from the
    # upload call itself; now that the call returns the chosen filename, the
    # id has to come from there or it is undefined at analysis time.
    unique_id = hash_prefix(safe_name) or str(uuid.uuid4())[:8]

    try:
        _check_backend_available(backend)

        from ..services.audio_analyzer import AudioAnalyzer

        analyzer = AudioAnalyzer()
        # analyze_file decodes + runs the full DSP chain (tens of seconds on
        # CPU); keep it off the event loop like the spectral-timeline route.
        result = await asyncio.to_thread(
            analyzer.analyze_file, str(file_path), job_id=unique_id, backend=backend
        )
        analysis_result = _build_analysis_result(result, unique_id, file_path, analyzer)

        # Save full analysis. `index.json` is deliberately not updated: it had
        # grown to 62 keys pointing at 17 files (49 dangling), every lookup now
        # resolves against the directory directly, and writing to it only kept
        # manufacturing entries nobody reads.
        analysis_file = ANALYSIS_DIR / f"{unique_id}_analysis.json"
        with open(analysis_file, "w", encoding="utf-8") as f:
            json.dump(analysis_result, f, indent=2, ensure_ascii=False)

        # Persist to the database so analyze-all / ensure-analysis / by-filename
        # can serve this result from a persistent store instead of re-analyzing.
        # analyze_audio previously wrote only to JSON, so any file analyzed via
        # this route was re-analyzed by analyze-all (which keys on the DB).
        from ..core import database

        database.update_audio_analysis(normalized, analysis_result)
        _cache_set(normalized, analysis_result, "")
        _cache_set(normalized, analysis_result, backend)

        return AudioAnalysisResult(**analysis_result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}") from e


@router.get("/beat-map/{filename:path}")
async def get_beat_map(
    filename: str,
    backend: str = "sonara",
) -> dict:
    """Get beat-synced data for a previously analyzed audio file.

    Returns tempo, beat times, downbeats, onsets, and energy curve optimized
    for beat-synced visualizations in Remotion and similar tools.

    Args:
        filename: Name of the audio file (as returned by upload or list endpoints).
        backend: Analysis backend to use if analysis needs to be run
                 (librosa, madmom, sonara). Falls back to librosa if unavailable.

    Returns:
        Dict with tempo_bpm, beat_times, downbeat_times, onset_times,
        duration_seconds, confidence, energy_curve, estimated_key,
        key_confidence.
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)
    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Normalize path separators
    normalized = filename.replace("\\", "/")
    if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
        normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())

    # Try to get cached analysis
    cached = _cache_get(normalized, backend)
    if cached is not None and not _analysis_is_stale(cached):
        return _build_beat_map_response(cached)

    # Analyze if not cached or stale
    try:
        _check_backend_available(backend)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail=f"Backend {backend} not available: {exc}"
        ) from exc

    from ..services.audio_analyzer import AudioAnalyzer

    analyzer = AudioAnalyzer()
    unique_id = hash_prefix(normalized) or str(uuid.uuid4())[:8]
    result = await asyncio.to_thread(
        analyzer.analyze_file,
        str(AUDIO_DIR / normalized),
        job_id=unique_id,
        backend=backend,
    )
    analysis_result = _build_analysis_result(result, unique_id, AUDIO_DIR / normalized, analyzer)

    return _build_beat_map_response(analysis_result)


def _build_beat_map_response(data: dict) -> dict:
    """Build beat-synced response from analysis result dict."""
    return {
        "tempo_bpm": data.get("tempo_bpm"),
        "duration_seconds": data.get("duration_seconds"),
        "beat_times": data.get("beat_times", []),
        "downbeat_times": data.get("downbeat_times", []),
        "onset_times": data.get("onset_times", []),
        "confidence": data.get("confidence", 0.0),
        "energy_curve": data.get("energy_curve", []),
        "estimated_key": data.get("estimated_key"),
        "key_confidence": data.get("key_confidence"),
        "key_confidence_r": data.get("key_confidence_r"),
        "key_runner_up": data.get("key_runner_up"),
        "key_runner_up_r": data.get("key_runner_up_r"),
        "chroma_frames": data.get("chroma_frames"),
    }


@router.post("/analyze-cuda", response_model=AudioAnalysisResult)
async def analyze_audio_cuda(file: UploadFile = File(...)) -> AudioAnalysisResult:
    """Analyze audio file using GPU-accelerated CUDA when available, with CPU fallback."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Accepts audio and video alike: a dropped .mp4 is converted to .m4a
    # here, so the analysis routes work on video without a separate step.
    safe_name, _converted, _extraction, _deduped = await _store_track(file)
    file_path = AUDIO_DIR / safe_name
    # The stored name always begins with the content hash, so the job id is
    # read back from it. These endpoints used to bind `unique_id` from the
    # upload call itself; now that the call returns the chosen filename, the
    # id has to come from there or it is undefined at analysis time.
    unique_id = hash_prefix(safe_name) or str(uuid.uuid4())[:8]

    try:
        from ..services.audio_analyzer import (
            LIBROSA_AVAILABLE,
            SONARA_AVAILABLE,
            AudioAnalyzer,
        )

        if not LIBROSA_AVAILABLE:
            raise HTTPException(status_code=503, detail="librosa not installed")

        analyzer = AudioAnalyzer()

        # Load the audio once and run the librosa/GPU passes on that buffer --
        # this used to decode + beat-track the whole file twice per request.
        try:
            from tools.lib.audio import load_audio as _load_audio

            y, sr = _load_audio(str(file_path), sr=None)
        except Exception:
            y, sr = None, None

        # Try CUDA first, fall back to CPU.
        #
        # Ollama holds ~1.5 GB on this 8 GB card, which is enough to push the
        # spectral pass into a failure that silently drops to CPU at ~300x the
        # cost. Free VRAM first, then restore it in the finally block below so
        # a failed analysis still hands the GPU back.
        from ..services.vram_manager import vram_manager

        try:
            await vram_manager.begin_audio_analysis()
        except Exception as vram_exc:
            # Never fail the request over VRAM bookkeeping: CPU analysis still
            # produces a correct result, just slowly.
            logger.warning("VRAM preflight for audio analysis failed: %s", vram_exc)

        cuda_result = None
        cuda_error = None
        try:
            from ..services.audio_analyzer import analyze_with_cuda

            if y is not None:
                # CUDA spectral pass on the already-decoded audio; skip its beat
                # tracking since analyze_from_audio does that below.
                cuda_result = await asyncio.to_thread(
                    analyze_with_cuda, str(file_path), y=y, sr=sr, include_beats=False
                )
            else:
                cuda_result = await asyncio.to_thread(analyze_with_cuda, str(file_path))
        except Exception as e:
            cuda_error = e
            cuda_result = None

        # A GPU->CPU drop costs roughly 300x on this track (0.3s vs ~92s
        # measured on a GTX 1070 Ti), so it must not be silent. Log at WARNING
        # so the error is visible at the default logging level, not hidden at DEBUG.
        if cuda_error is not None:
            logger.warning("CUDA error detected: %s", cuda_error)
            logger.warning(
                "CUDA analysis failed, falling back to CPU (~300x slower on this hardware): %s: %s",
                type(cuda_error).__name__,
                cuda_error,
            )
        elif cuda_result is None:
            logger.warning(
                "CUDA analysis returned no result, falling back to CPU "
                "(~300x slower on this hardware)"
            )

        if y is not None:
            # Beat tracking is the dominant cost, not the spectral pass: on a
            # 157 s track the CUDA spectral pass costs ~2.6 s but librosa's beat
            # tracker costs ~80 s. `analyze_from_audio` ignored the backend
            # argument entirely (it only recorded it as metadata), so this route
            # silently ran the slow tracker while reporting a GPU analysis.
            # sonara is a Rust extension and does the same job in well under a
            # second on the buffer already decoded here.
            result = await asyncio.to_thread(
                analyzer.analyze_from_audio,
                y,
                sr,
                job_id=unique_id,
                audio_file=str(file_path),
                backend="cuda"
                if cuda_result and cuda_result.get("computed_on") == "GPU"
                else "librosa",
                beat_backend="sonara" if SONARA_AVAILABLE else None,
            )
        else:
            result = await asyncio.to_thread(
                analyzer.analyze_file,
                str(file_path),
                job_id=unique_id,
                backend="sonara",
            )

        analysis_result = _build_analysis_result(result, unique_id, file_path, analyzer)

        if cuda_result and cuda_result.get("computed_on") == "GPU":
            analysis_result["computed_on"] = "GPU"
            # Override the energy curve with CUDA spectral data when available
            # (downsampled to the same contract length -- it used to inject the
            # full-resolution array here).
            if cuda_result.get("amplitude_envelope"):
                analysis_result["energy_curve"] = [
                    round(float(v), 4)
                    for v in _downsample_curve(
                        cuda_result["amplitude_envelope"], _ENERGY_CURVE_POINTS
                    )
                ]
                analysis_result["amplitude_envelope"] = [
                    round(float(v), 4)
                    for v in _downsample_curve(cuda_result["amplitude_envelope"], _ENVELOPE_POINTS)
                ]
                analysis_result["timing_contract"]["energyCurve"] = [
                    {
                        "time": round(
                            float(i)
                            * analysis_result["duration_seconds"]
                            / max(len(analysis_result["energy_curve"]) - 1, 1),
                            3,
                        ),
                        "value": v,
                    }
                    for i, v in enumerate(analysis_result["energy_curve"])
                ]
                analysis_result["timing_contract"]["amplitudeEnvelope"] = analysis_result[
                    "amplitude_envelope"
                ]
        else:
            analysis_result["computed_on"] = "CPU"

        await _apply_llm_sections(
            analysis_result,
            result,
            (cuda_result or {}).get("rms_energy")
            or (
                result.waveform.rms_energy if result.waveform and result.waveform.rms_energy else []
            ),
        )

        # Save full analysis (see the note in analyze_audio: index.json is not written)
        analysis_file = ANALYSIS_DIR / f"{unique_id}_analysis.json"
        with open(analysis_file, "w", encoding="utf-8") as f:
            json.dump(analysis_result, f, indent=2, ensure_ascii=False)

        return AudioAnalysisResult(**analysis_result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}") from e
    finally:
        # Hand VRAM back. In the finally so a failed analysis still restores
        # Ollama - otherwise one bad request leaves it offloaded until the next
        # process restart. Guarded because this runs on the error path too, and
        # a bookkeeping failure must not mask the real error above.
        try:
            vram_end = await vram_manager.end_audio_analysis()
            if vram_end.get("actions"):
                logger.info("Audio analysis VRAM handover: %s", vram_end["actions"])
        except Exception as vram_exc:
            logger.warning("VRAM restore after audio analysis failed: %s", vram_exc)


@router.get("/timing-metadata/{filename:path}")
async def get_timing_metadata(filename: str):
    """Get Remotion-ready timing metadata for a file.

    Returns a TimingContract with beat events, section boundaries, energy
    curve, amplitude envelope, and visualization hints. Optimized for AI
    agents and Remotion renderers.
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    data = await get_analysis_by_filename(filename)
    tc = data.get("timing_contract")
    if not tc:
        raise HTTPException(
            status_code=404, detail="No timing metadata found -- run audio analysis first"
        )
    # Fold the transcript into the contract as paired lyrics, so one document
    # is the single source for beats + sections + words (phrase starts snapped
    # to the beat grid / section boundaries). Absent transcript -> no lyrics.
    try:
        from ..services.transcription import get_transcript_path, pair_lyrics_to_beats

        transcript_path = get_transcript_path(filename)
        if transcript_path.exists():
            transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
            beats = [b.get("time") for b in tc.get("beats", []) if "time" in b]
            tc = {
                **tc,
                "lyrics": pair_lyrics_to_beats(
                    transcript.get("segments", []),
                    beats,
                    tc.get("sections", []),
                ),
            }
    except Exception:  # noqa: BLE001 - contract must not fail on a bad transcript
        pass
    return tc


@router.get("/hyperframes-payload/{filename:path}")
async def get_hyperframes_payload(filename: str, fps: int = 30, bands: int = 16):
    """Return deterministic embedded audio data for HyperFrames compositions."""
    import urllib.parse

    filename = urllib.parse.unquote(filename)
    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")
    from ..services.storyboard_hyperframes import build_hyperframes_audio_payload
    from ..services.transcription import get_transcript_path

    analysis = await get_analysis_by_filename(filename)
    transcript = None
    transcript_path = get_transcript_path(filename)
    if transcript_path.exists():
        transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
    # Real per-frame band spectra for the payload, computed from the audio
    # itself via the CUDA-package FFT (GPU when available, CPU otherwise).
    # Without this the builder fabricates bands as a decay ramp off the
    # energy scalar. Any failure here falls back to that ramp -- the
    # payload must not get more fragile than it was.
    band_frames = None
    try:
        from tools.lib.audio import load_audio as _load_audio

        from ..services.cuda import track_band_frames

        normalized = filename.replace("\\", "/")
        if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
            normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())
        audio_path = AUDIO_DIR / normalized
        if audio_path.exists():
            y, sr_loaded = await asyncio.to_thread(_load_audio, str(audio_path), None)
            if y is not None and len(y):
                band_frames = await asyncio.to_thread(
                    track_band_frames, y, sr_loaded, fps=fps, num_bands=bands
                )
    except Exception:
        band_frames = None
    try:
        return build_hyperframes_audio_payload(
            analysis, transcript, fps=fps, bands=bands, band_frames=band_frames
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/spectral-timeline/{filename:path}")
async def get_spectral_timeline(
    filename: str,
    fps: int = 24,
    sr: int = 22050,
    hop_length: int = 512,
    n_fft: int = 2048,
):
    """Get dense frame-accurate spectral timeline for visualization binding.

    Returns per-frame sub/mid/high band energies, transient flags, spectral
    centroid, and RMS -- the "data bridge" for Remotion/WebGL uniform binding.
    Deterministic per-frame, no real-time analysis bottleneck.
    """
    import urllib.parse

    filename = urllib.parse.unquote(filename)

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    normalized = filename.replace("\\", "/")
    if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
        normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())

    audio_path = AUDIO_DIR / normalized
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {filename}")

    # Disk cache keyed by (path, params); the stored fingerprint (mtime+size)
    # invalidates automatically if the file is replaced in place.
    cache_key = hashlib.sha1(f"{normalized}|{fps}|{sr}|{hop_length}|{n_fft}".encode()).hexdigest()
    cache_path = SPECTRAL_CACHE_DIR / f"{cache_key}.json"
    try:
        st = audio_path.stat()
        fingerprint = {"mtime_ns": st.st_mtime_ns, "size": st.st_size}
        if cache_path.exists():
            cached_doc = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached_doc.get("fingerprint") == fingerprint:
                return cached_doc["payload"]
    except (OSError, ValueError, KeyError):
        pass

    from tools.lib.audio import load_audio

    from ..services.spectral_bands import analyze_audio_bands

    # Decode + full-track STFT are CPU-bound and used to run inline in the
    # event loop, freezing every other request for seconds.
    y, sr_loaded = await asyncio.to_thread(load_audio, str(audio_path), sr)
    raw_frames = await asyncio.to_thread(analyze_audio_bands, y, sr_loaded, hop_length, n_fft)

    from tools.export_spectral_timeline import resample_timeline_to_fps

    timeline = await asyncio.to_thread(
        resample_timeline_to_fps, raw_frames, sr_loaded, hop_length, fps
    )

    payload = {
        "audio_file": str(audio_path.resolve()),
        "duration_seconds": round(len(y) / sr_loaded, 3),
        "sample_rate": sr_loaded,
        "fps": fps,
        "hop_length": hop_length,
        "n_fft": n_fft,
        "frame_count": len(timeline),
        "bands": {"sub": [20, 120], "mid": [500, 2000], "high": [4000, 16000]},
        "timeline": timeline,
    }
    try:
        cache_path.write_text(
            json.dumps({"fingerprint": fingerprint, "payload": payload}),
            encoding="utf-8",
        )
    except OSError:
        pass  # cache is best-effort
    return payload


@router.get("/analysis/by-filename/{filename:path}")
async def get_analysis_by_filename(filename: str):
    """Get cached analysis for an audio file by filename."""
    import urllib.parse

    filename = urllib.parse.unquote(filename)

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Normalize to relative POSIX path from AUDIO_DIR for subdirectory support
    normalized = filename.replace("\\", "/")
    if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
        normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())

    # Check in-memory cache first (fastest)
    cached = _cache_get(normalized, "")
    if cached is not None:
        if not _analysis_is_stale(cached):
            return cached
        # Drop the stale entry rather than serving it; the caller is expected to
        # re-analyze, and leaving it in place would make every poll re-check.
        logger.info(
            f"Cached analysis for '{normalized}' is stale "
            f"(schema < {ANALYSIS_SCHEMA_VERSION}); treating as missing."
        )
        _cache_delete(normalized, "")

    # Check database second
    from ..core import database

    db_analysis = database.get_audio_analysis(normalized)
    if db_analysis and not _analysis_is_stale(db_analysis):
        # Populate cache
        _cache_set(normalized, db_analysis, "")
        return db_analysis
    if db_analysis:
        logger.info(
            f"Stored analysis for '{normalized}' is stale "
            f"(schema < {ANALYSIS_SCHEMA_VERSION}); treating as missing."
        )

    # Fallback: try basename for backward compatibility with old entries
    if "/" in normalized:
        basename = Path(normalized).name
        if basename != normalized:
            db_analysis = database.get_audio_analysis(basename)
            if db_analysis and not _analysis_is_stale(db_analysis):
                _cache_set(normalized, db_analysis, "")
                return db_analysis

    # Fallback: resolve directly against the files on disk. The JSON index is
    # deliberately NOT consulted. It grew to ~62 keys pointing at only 17 files,
    # so most of its entries were dangling, and every lookup still needed three
    # regex passes plus a glob to work around it. Scanning the directory and
    # applying the explicit policy in `analysis_resolver` is deterministic, has
    # a single defined order, and can explain a miss instead of guessing.
    resolution = resolve_analysis(normalized, _analysis_candidates(), ANALYSIS_SCHEMA_VERSION)
    if resolution.match is None:
        logger.warning(f"No cached analysis for '{normalized}': {resolution.reason}")
        raise HTTPException(status_code=404, detail="No cached analysis found for this file")

    with open(resolution.match.path, encoding="utf-8") as f:
        data = json.load(f)

    _cache_set(normalized, data, "")
    return data


@router.get("/analysis/{job_id}")
async def get_analysis_result(request: Request, job_id: str):
    """Get the result of an audio analysis job by job ID."""
    if not ANALYSIS_DIR.exists():
        raise HTTPException(status_code=404, detail="No analysis results found")

    # Resolve by job id instead of globbing. `glob(...)[0]` depended on
    # directory iteration order and returned a pre-v2 file when one matched,
    # which is exactly the stale result the by-filename route refuses to serve.
    resolution = resolve_by_job_id(job_id, _analysis_candidates(), ANALYSIS_SCHEMA_VERSION)
    if resolution.match is None:
        logger.info(f"No analysis for job '{job_id}': {resolution.reason}")
        raise HTTPException(status_code=404, detail="Analysis result not found")

    # CORS is handled by the app-wide allowlist middleware; echoing the
    # request Origin here would bypass that policy.
    return FileResponse(str(resolution.match.path), media_type="application/json")


@router.post("/ensure-analysis")
async def ensure_analysis(body: EnsureAnalysisRequest):
    """Ensure analysis exists for a file -- run analysis if not cached.
    Used by frontend features that depend on analysis data."""
    filename = body.filename
    backend = body.backend
    if not filename:
        raise HTTPException(status_code=400, detail="filename required")

    if ".." in filename or filename.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Normalize to relative POSIX path from AUDIO_DIR (supports subdirectory files)
    normalized = filename.replace("\\", "/")
    if normalized.startswith(str(AUDIO_DIR).replace("\\", "/")):
        normalized = str(Path(normalized).relative_to(AUDIO_DIR).as_posix())

    # Check database first (persistent across restarts).
    # Only accept a cached entry if it was computed with the same backend,
    # otherwise silently re-analyze so backend choice is respected.
    from ..core import database

    db_analysis = database.get_audio_analysis(normalized)
    if db_analysis and not _analysis_is_stale(db_analysis):
        cached_backend = (
            db_analysis.get("timing_contract", {}).get("backend")
            or (db_analysis.get("metadata") or {}).get("backend")
            or ""
        )
        if cached_backend == backend:
            _cache_set(normalized, db_analysis, backend)
            _cache_set(normalized, db_analysis, "")
            return {"status": "cached", "analysis": db_analysis}
    elif db_analysis:
        logger.info(
            f"Stored analysis for '{normalized}' is stale "
            f"(schema < {ANALYSIS_SCHEMA_VERSION}); treating as missing."
        )

    # Backward compatibility: try basename for old entries
    if "/" in normalized:
        basename = Path(normalized).name
        if basename != normalized:
            db_analysis = database.get_audio_analysis(basename)
            if db_analysis and not _analysis_is_stale(db_analysis):
                cached_backend = (
                    db_analysis.get("timing_contract", {}).get("backend")
                    or (db_analysis.get("metadata") or {}).get("backend")
                    or ""
                )
                if cached_backend == backend:
                    _cache_set(normalized, db_analysis, backend)
                    _cache_set(normalized, db_analysis, "")
                    return {"status": "cached", "analysis": db_analysis}

    # Check if already cached on disk. This used to read `index.json` and serve
    # whatever it pointed at with no schema check, then `update_audio_analysis`
    # wrote that result into the database -- so a pre-v2 file was not merely
    # served, it was persisted and became the sticky answer for every later
    # request, including the by-filename route. The resolver refuses unstamped
    # files, so a stale entry now falls through to a real analysis.
    resolution = resolve_analysis(normalized, _analysis_candidates(), ANALYSIS_SCHEMA_VERSION)
    if resolution.match is not None:
        with open(resolution.match.path, encoding="utf-8") as f:
            data = json.load(f)
            # Also save to database for future requests
            database.update_audio_analysis(normalized, data)
            # Populate in-memory cache so subsequent GET requests hit memory
            _cache_set(normalized, data, backend)
            _cache_set(normalized, data, "")
            return {"status": "cached", "analysis": data}
    logger.info(f"Re-analyzing '{normalized}': {resolution.reason}")

    # Find the audio file
    file_path = AUDIO_DIR / normalized
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {filename}")

    # Run analysis
    _check_backend_available(backend)

    try:
        unique_id = str(uuid.uuid4())[:8]
        from ..services.audio_analyzer import AudioAnalyzer

        analyzer = AudioAnalyzer()
        result = await asyncio.to_thread(
            analyzer.analyze_file, str(file_path), job_id=unique_id, backend=backend
        )
        analysis_result = _build_analysis_result(result, unique_id, file_path, analyzer)

        # Best-effort LLM section refinement
        try:
            rms_for_llm = (
                result.waveform.rms_energy if result.waveform and result.waveform.rms_energy else []
            )
            await _apply_llm_sections(analysis_result, result, rms_for_llm)
        except Exception as e:
            logger.warning(
                "LLM section refinement failed for ensure-analysis: %s", e, exc_info=True
            )

        # Save the analysis file (index.json is not written; see analyze_audio).
        analysis_file = ANALYSIS_DIR / f"{unique_id}_analysis.json"
        with open(analysis_file, "w", encoding="utf-8") as f:
            json.dump(analysis_result, f, indent=2, ensure_ascii=False)

        logger.info(
            f"Analysis completed for '{normalized}': {analysis_result['tempo_bpm']} BPM, {analysis_result['beat_count']} beats"
        )

        # Save to database for persistence between server restarts
        from ..core import database

        database.update_audio_analysis(normalized, analysis_result)
        # Populate in-memory cache
        _cache_set(normalized, analysis_result, backend)
        _cache_set(normalized, analysis_result, "")

        return {"status": "analyzed", "analysis": analysis_result}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Analysis failed for '{normalized}': {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}") from e
