"""Shared FFmpeg / FFprobe utilities used by new media API endpoints.

Covers:
- media probe (FFprobe JSON metadata)
- EBU R128 loudness (LUFS / integrated loudness)
- waveform extraction (astats -> downsampled peaks)
- timestamp-specific thumbnail extraction
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any

import app.services.go_media_client as go_media_client

from .cuda_kernels import waveform_peaks_cuda

logger = logging.getLogger(__name__)


async def _run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
    """Run a subprocess in a thread to avoid blocking the event loop."""
    return await asyncio.to_thread(subprocess.run, args, **kwargs)


async def _go_media_ready() -> bool:
    """True when the go-media sidecar can take synchronous ops.

    Any failure inside the check is treated as unavailable so callers always
    fall through to the in-process ffmpeg path.
    """
    try:
        return await go_media_client.media_available()
    except Exception:
        return False


def _find_binary(name: str) -> str | None:
    return shutil.which(name)


# =============================================================================
# Probe
# =============================================================================


async def probe_media(file_path: str | Path) -> dict[str, Any]:
    """Return FFprobe metadata for *file_path* as a JSON-serializable dict.

    Falls back to an empty dict when FFprobe is missing or the file cannot be
    read. Never raises.
    """
    ffprobe = _find_binary("ffprobe")
    if not ffprobe:
        return {"error": "ffprobe not found on PATH"}
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return {}

    if await _go_media_ready():
        try:
            res = await go_media_client.run("probe", input=str(path))
            data = json.loads(res.get("stdout") or "{}")
            _sanitize_probe(data)
            return data
        except Exception as exc:
            logger.debug("go-media probe failed for %s, falling back: %s", path, exc)

    try:
        proc = await _run(
            [
                ffprobe,
                "-hide_banner",
                "-loglevel",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return {}
        data = json.loads(proc.stdout or "{}")
        # Keep payload small: prune ugly binary blobs from codec extradata.
        _sanitize_probe(data)
        return data
    except Exception as exc:
        logger.debug("probe_media failed for %s: %s", path, exc)
        return {}


def _sanitize_probe(data: dict[str, Any]) -> None:
    """Drop heavy binary fields from probe JSON in-place."""
    for stream in data.get("streams", []):
        for key in ("extradata", "extradata_url", "side_data_list"):
            if key in stream:
                stream[key] = None
    for fmt_key in ("tags",):
        fmt = data.get("format")
        if isinstance(fmt, dict) and fmt_key in fmt:
            tags = fmt[fmt_key]
            if isinstance(tags, dict):
                for drop in ("encoder", "encoding_time", "date", "creation_time"):
                    tags.pop(drop, None)


# =============================================================================
# Loudness (EBU R128)
# =============================================================================


async def compute_loudness(file_path: str | Path) -> dict[str, Any]:
    """Compute integrated loudness (LUFS) using FFmpeg's ebur128 filter.

    Returns a dict with:
      - integrated_lufs: float | None
      - loudness_range: float | None
      - true_peak: float | None
      - error: str | None

    Never raises.
    """
    ffmpeg = _find_binary("ffmpeg")
    if not ffmpeg:
        return {"error": "ffmpeg not found on PATH"}
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return {"error": "file not found"}

    if await _go_media_ready():
        try:
            res = await go_media_client.run("loudness", input=str(path))
            return _parse_ebur128(res.get("stderr") or "")
        except Exception as exc:
            logger.debug("go-media loudness failed for %s, falling back: %s", path, exc)

    try:
        proc = await _run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "info",
                "-i",
                str(path),
                "-af",
                "ebur128=framelog=verbose:peak=true",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        stderr = proc.stderr or ""
        return _parse_ebur128(stderr)
    except subprocess.TimeoutExpired:
        return {"error": "loudness analysis timed out (120s)"}
    except Exception as exc:
        logger.debug("compute_loudness failed for %s: %s", path, exc)
        return {"error": str(exc)}


_EBU_RE = {
    "integrated_lufs": r"Integrated loudness:\s*\n\s*I:\s*([+-]?\d+(?:\.\d+)?)\s*LUFS",
    "loudness_range": r"Loudness range:\s*\n\s*LRA:\s*([+-]?\d+(?:\.\d+)?)\s*LU",
    "true_peak": r"True peak:\s*\n\s*Peak:\s*([+-]?\d+(?:\.\d+)?)\s*dBFS",
}


def _parse_ebur128(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "integrated_lufs": None,
        "loudness_range": None,
        "true_peak": None,
        "error": None,
    }

    for key, pattern in _EBU_RE.items():
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result[key] = float(m.group(1))
    if result["integrated_lufs"] is None and "Invalid argument" not in text:
        result["error"] = "could not parse ebur128 output"
    return result


# =============================================================================
# Waveform (raw PCM -> peak + RMS bucketing)
# =============================================================================


def _linear_to_db(linear: float) -> float:
    """Convert linear amplitude (0..1) to dBFS."""
    if linear <= 0:
        return -120.0
    return 20.0 * math.log10(linear)


def _db_to_normalized(db: float, floor_db: float = -60.0) -> float:
    """Map dBFS to a 0..1 normalized value (floor_db -> 0, 0 dBFS -> 1)."""
    return max(0.0, min(1.0, (db - floor_db) / (0.0 - floor_db)))


def _waveform_empty_result(
    error: str | None,
    sample_rate: int,
    channels: int,
    count: int = 0,
) -> dict[str, Any]:
    """Build a standard empty waveform result dict."""
    return {
        "error": error,
        "peaks": [],
        "rms": [],
        "db_peaks": [],
        "count": count,
        "sample_rate": sample_rate,
        "channels": channels,
        "duration": None,
    }


def _process_waveform_gpu(
    raw: bytes,
    channels: int,
    max_points: int,
    sample_rate: int,
    silence_threshold_db: float,
    sample_size: int,
    total_samples: int,
) -> dict[str, Any]:
    """GPU-accelerated waveform processing via PyTorch CUDA.

    Computes peaks on the GPU, then derives true RMS per bucket from raw
    bytes on the CPU (data is already in memory). Returns a result dict
    or None when GPU is unavailable / fails, so the caller falls back to CPU.
    """
    cuda_result = waveform_peaks_cuda(raw, channels, max_points)
    if cuda_result is None:
        return None

    peaks_gpu, count_gpu = cuda_result
    # Silence threshold on GPU peaks
    threshold_linear = 10 ** (silence_threshold_db / 20.0)
    peaks_gpu = [p if p >= threshold_linear else 0.0 for p in peaks_gpu]
    global_peak = max(peaks_gpu)
    # When everything is below the silence threshold, return flat zeros
    # instead of -1.0 (which reads as full-scale negative).
    if global_peak <= 0.0:
        return {
            "peaks": [0.0] * count_gpu,
            "rms": [0.0] * count_gpu,
            "db_peaks": [0.0] * count_gpu,
            "count": count_gpu,
            "sample_rate": sample_rate,
            "channels": channels,
            "duration": None,
            "error": None,
        }
    # Normalise peaks to -1..1 (backwards-compatible shape)
    peaks = [max(-1.0, min(1.0, (p / global_peak) * 2 - 1)) for p in peaks_gpu]

    # Compute true RMS per bucket from raw bytes (data already in memory).
    chunk = max(1, total_samples // max_points)
    rms_env: list[float] = []
    offset = 0
    while offset < len(raw) and len(rms_env) < count_gpu:
        end = min(offset + chunk * sample_size * channels, len(raw))
        chunk_bytes = raw[offset:end]
        count = len(chunk_bytes) // (sample_size * channels)
        if count == 0:
            break
        samples = struct.unpack_from(f"{count * channels}f", chunk_bytes)
        if samples:
            sum_sq = sum(s * s for s in samples)
            rms_env.append(math.sqrt(sum_sq / len(samples)))
        else:
            rms_env.append(0.0)
        offset = end

    # Normalise RMS to 0..1 (linear).
    global_rms = max(rms_env) if rms_env else 0.0
    if global_rms <= 0.0:
        rms_env = [0.0] * len(rms_env)
    else:
        rms_env = [max(0.0, min(1.0, r / global_rms)) for r in rms_env]

    # dBFS peaks normalised to 0..1 (-60 dBFS floor).
    db_peaks = [_db_to_normalized(_linear_to_db(abs(p) / global_peak)) for p in peaks_gpu]

    return {
        "peaks": peaks,
        "rms": rms_env,
        "db_peaks": db_peaks,
        "count": count_gpu,
        "sample_rate": sample_rate,
        "channels": channels,
        "duration": None,
        "error": None,
    }


def _process_waveform_cpu(
    raw: bytes,
    channels: int,
    max_points: int,
    sample_rate: int,
    silence_threshold_db: float,
    sample_size: int,
    total_samples: int,
) -> dict[str, Any]:
    """CPU waveform processing via struct.unpack per bucket.

    Computes peak and RMS per bucket in a single pass over the raw PCM.
    Returns a result dict.
    """
    chunk = max(1, total_samples // max_points)
    raw_peaks: list[float] = []
    raw_rms: list[float] = []
    offset = 0
    while offset < len(raw) and len(raw_peaks) < max_points:
        end = min(offset + chunk * sample_size * channels, len(raw))
        chunk_bytes = raw[offset:end]
        count = len(chunk_bytes) // (sample_size * channels)
        if count == 0:
            break
        samples = struct.unpack_from(f"{count * channels}f", chunk_bytes)
        if samples:
            peak = max(abs(s) for s in samples)
            sum_sq = sum(s * s for s in samples)
            rms = math.sqrt(sum_sq / len(samples))
        else:
            peak = 0.0
            rms = 0.0
        raw_peaks.append(peak)
        raw_rms.append(rms)
        offset = end

    if not raw_peaks:
        return {
            "peaks": [],
            "rms": [],
            "db_peaks": [],
            "count": 0,
            "sample_rate": sample_rate,
            "channels": channels,
            "duration": None,
            "error": None,
        }

    # Apply silence threshold to raw values before normalisation.
    threshold_linear = 10 ** (silence_threshold_db / 20.0)
    raw_peaks = [p if p >= threshold_linear else 0.0 for p in raw_peaks]
    raw_rms = [r if r >= threshold_linear else 0.0 for r in raw_rms]

    # Normalise peaks to -1..1 (backwards-compatible behaviour).
    # When everything is below the silence threshold, all values are 0
    # and global_peak would be 0 -> return flat zeros instead of -1.0
    # (which reads as full-scale negative).
    global_peak = max(raw_peaks)
    if global_peak <= 0.0:
        return {
            "peaks": [0.0] * len(raw_peaks),
            "rms": [0.0] * len(raw_rms),
            "db_peaks": [0.0] * len(raw_peaks),
            "count": len(raw_peaks),
            "sample_rate": sample_rate,
            "channels": channels,
            "duration": None,
            "error": None,
        }
    peaks = [max(-1.0, min(1.0, (p / global_peak) * 2 - 1)) for p in raw_peaks]

    # Normalise RMS to 0..1 (linear).
    global_rms = max(raw_rms)
    rms_env = [max(0.0, min(1.0, r / global_rms)) for r in raw_rms]

    # dBFS peaks normalised to 0..1 (-60 dBFS floor).
    db_peaks = [_db_to_normalized(_linear_to_db(p / global_peak)) for p in raw_peaks]

    return {
        "peaks": peaks,
        "rms": rms_env,
        "db_peaks": db_peaks,
        "count": len(peaks),
        "sample_rate": sample_rate,
        "channels": channels,
        "duration": None,
        "error": None,
    }


async def extract_waveform(
    file_path: str | Path,
    max_points: int = 240,
    sample_rate: int = 8000,
    channels: int = 1,
    silence_threshold_db: float = -50.0,
) -> dict[str, Any]:
    """Return a downsampled amplitude envelope for waveform visualization.

    Decodes audio to raw float32 PCM and computes per-bucket peak and RMS
    envelopes. Returns multiple envelope representations so the frontend can
    choose the best one for its visualization:

    - ``peaks``: linear peak envelope (-1..1), backwards-compatible with the
      original behaviour.
    - ``rms``: linear RMS envelope (0..1), matches perceived loudness better
      than peak alone.
    - ``db_peaks``: dBFS peaks normalized to 0..1 (-60 dBFS floor), good for
      logarithmic-displays where quiet passages should remain visible.

    Parameters
    ----------
    file_path : str | Path
        Path to the media file.
    max_points : int
        Target number of output buckets (default 240).
    sample_rate : int
        Decode sample rate in Hz (default 8000). Lower rates decode faster
        on long files while preserving envelope accuracy.
    channels : int
        Channel count for decode (default 1 = mono downmix).
    silence_threshold_db : float
        Buckets below this dBFS level are snapped to zero before
        normalisation (default -50.0).

    Never raises.
    """
    ffmpeg = _find_binary("ffmpeg")
    if not ffmpeg:
        return _waveform_empty_result("ffmpeg not found on PATH", sample_rate, channels)

    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return _waveform_empty_result("file not found", sample_rate, channels)

    if await _go_media_ready():
        try:
            res = await go_media_client.run(
                "waveform",
                input=str(path),
                max_points=max_points,
                sample_rate=sample_rate,
                channels=channels,
            )
            peaks = res.get("peaks") or []
            return {
                "peaks": [float(p) for p in peaks],
                "rms": [float(p) for p in (res.get("rms") or [])],
                "db_peaks": [float(p) for p in (res.get("db_peaks") or [])],
                "count": int(res.get("count") or len(peaks)),
                "sample_rate": res.get("sample_rate", sample_rate),
                "channels": res.get("channels", channels),
                "duration": res.get("duration"),
                "error": None,
            }
        except Exception as exc:
            logger.debug("go-media waveform failed for %s, falling back: %s", path, exc)

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-ac",
                str(channels),
                "-ar",
                str(sample_rate),
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            timeout=180,
        )
        if proc.returncode != 0:
            return _waveform_empty_result("ffmpeg failed to decode audio", sample_rate, channels)

        raw = proc.stdout
        if not raw:
            return _waveform_empty_result(None, sample_rate, channels)

        sample_size = 4  # float32 = 4 bytes
        total_samples = len(raw) // (sample_size * channels)
        if total_samples == 0:
            return _waveform_empty_result(None, sample_rate, channels)

        # GPU-accelerated path when CUDA is available and enabled;
        # falls through to the CPU struct.unpack loop otherwise.
        if config.cuda_enabled and channels == 1:
            result = _process_waveform_gpu(
                raw,
                channels,
                max_points,
                sample_rate,
                silence_threshold_db,
                sample_size,
                total_samples,
            )
            if result is not None:
                return result

        # CPU path: compute peak and RMS per bucket in a single pass.
        return _process_waveform_cpu(
            raw,
            channels,
            max_points,
            sample_rate,
            silence_threshold_db,
            sample_size,
            total_samples,
        )
    except subprocess.TimeoutExpired:
        return _waveform_empty_result("waveform analysis timed out (180s)", sample_rate, channels)
    except Exception as exc:
        logger.debug("extract_waveform failed for %s: %s", path, exc)
        return _waveform_empty_result(str(exc), sample_rate, channels)


# =============================================================================
# Thumbnail at timestamp
# =============================================================================


async def _go_thumbnail(path: Path, output_path: Path, time_sec: float, width: int) -> bool:
    """Try the go-media thumbnail op; True when a usable file was written."""
    if not await _go_media_ready():
        return False
    try:
        await go_media_client.run(
            "thumbnail",
            input=str(path),
            output=str(output_path),
            start=f"{max(0.0, float(time_sec)):.3f}",
            width=width,
        )
    except Exception as exc:
        logger.debug(
            "go-media thumbnail failed for %s @ %ss, falling back: %s",
            path,
            time_sec,
            exc,
        )
        return False
    if output_path.exists() and output_path.stat().st_size > 1024:
        return True
    if output_path.exists():
        try:
            output_path.unlink(missing_ok=True)
        except Exception:
            pass
    return False


async def extract_thumbnail_at_time(
    file_path: str | Path,
    time_sec: float = 1.0,
    width: int = 480,
    output_path: str | Path | None = None,
) -> str | None:
    """Extract a single frame at *time_sec* and write it to *output_path*.

    Returns the output path on success, or None when ffmpeg is missing / the
    extraction fails. The caller is responsible for cleaning up the file when
    it is a temporary artifact.
    """
    ffmpeg = _find_binary("ffmpeg")
    if not ffmpeg:
        logger.debug("extract_thumbnail_at_time: ffmpeg not found on PATH")
        return None
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        return None

    if output_path is None:
        output_path = Path(config.output_dir) / "thumbnails" / f"{path.stem}_{time_sec:.2f}s.jpg"
    else:
        output_path = Path(output_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    if await _go_thumbnail(path, output_path, time_sec, width):
        return str(output_path)

    try:
        proc = await _run(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{max(0.0, float(time_sec)):.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                "-vf",
                f"scale={width}:-2",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 1024:
            return str(output_path)
        if output_path.exists() and output_path.stat().st_size <= 1024:
            try:
                output_path.unlink(missing_ok=True)
            except Exception:
                pass
    except Exception as exc:
        logger.debug("extract_thumbnail_at_time failed for %s @ %ss: %s", path, time_sec, exc)
    return None


# =============================================================================
# Cover re-extraction (exposed as manual regeneration)
# =============================================================================


async def regenerate_cover(file_path: str | Path) -> str | None:
    """Force-re-extract embedded cover art, overwriting any existing sidecar.

    Returns the relative cover path, or None on failure.
    """
    from .media_covers import extract_audio_cover

    path = Path(file_path)
    if not path.exists():
        return None
    # Remove existing sidecars so extract_audio_cover regenerates.
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        for cand in (path.with_suffix(ext), path.with_name(path.stem + ext)):
            if cand.exists():
                try:
                    cand.unlink(missing_ok=True)
                except Exception:
                    pass
    return await extract_audio_cover(path, Path(config.output_dir))


# Late import to avoid circulars at module load time.
from ..core.config import config  # noqa: E402
