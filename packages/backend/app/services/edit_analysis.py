"""Scene-cut + silence analysis for video editing (rough-cut assistant).

Detects visual scene boundaries (ffmpeg ``scdet``) and dead air
(``silencedetect``) in one pass, then merges them into suggested keep
segments -- the "first cut" a human or agent reviews before assembling.

Detection runs on the go-media sidecar (``POST /process`` async job,
``scene_detect`` op) when available, with a local ffmpeg fallback so the
feature works with the sidecar down. See
``docs/knowledge-library/ai-video-editing-scene-detection-december-2026.md``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Any

from . import ffmpeg_tools, go_media_client

logger = logging.getLogger(__name__)

_SCD_RE = re.compile(r"lavfi\.scd\.score:\s*([0-9.]+),\s*lavfi\.scd\.time:\s*([0-9.]+)")
_SIL_START_RE = re.compile(r"silence_start:\s*(-?[0-9.]+)")
_SIL_END_RE = re.compile(r"silence_end:\s*(-?[0-9.]+)")

# A cut often fires twice, one frame apart; merge hits closer than this.
_SCENE_MERGE_S = 0.5
# Keep-segments shorter than this are dropped as unusable slivers.
_MIN_KEEP_S = 0.3


async def analyze_edit_points(
    media_path: str | Path,
    *,
    threshold: float = 10.0,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """Detect scene cuts and silences in a media file.

    Returns a normalized dict: ``scenes`` (consecutive shot segments with
    scores), ``silences``, ``keep_segments`` (suggested rough-cut keeps
    after removing dead air), and ``cut_points``.
    """
    path = Path(media_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))

    duration = await _probe_duration(path)

    if await go_media_client.media_available():
        try:
            raw = await _detect_via_go_media(path, threshold, timeout)
            source = "go-media"
        except Exception as exc:
            logger.info("go-media scene_detect failed, using local ffmpeg: %s", exc)
            raw = await _detect_via_local(path, threshold)
            source = "ffmpeg"
    else:
        raw = await _detect_via_local(path, threshold)
        source = "ffmpeg"

    return build_edit_analysis(
        raw, source=source, threshold=threshold, duration=duration
    )


async def _probe_duration(path: Path) -> float | None:
    """Container duration in seconds via ffprobe (go-media offload aware)."""
    try:
        probe = await ffmpeg_tools.probe_media(str(path))
    except Exception:
        return None
    try:
        dur = float((probe.get("format") or {}).get("duration") or 0)
        return dur if dur > 0 else None
    except (TypeError, ValueError):
        return None


async def _detect_via_go_media(
    path: Path, threshold: float, timeout: float
) -> dict[str, Any]:
    """Submit the scene_detect job and wait for its JSON result file."""
    with tempfile.NamedTemporaryFile(
        suffix=".json", prefix="edit-analysis-", delete=False
    ) as tmp:
        out_path = Path(tmp.name)
    try:
        resp = await go_media_client.scene_detect(str(path), str(out_path), threshold)
        job_id = resp.get("job_id")
        if not job_id:
            raise RuntimeError(f"scene_detect rejected: {resp}")

        deadline = asyncio.get_event_loop().time() + timeout
        gone_since: float | None = None
        while asyncio.get_event_loop().time() < deadline:
            if out_path.exists() and out_path.stat().st_size > 2:
                try:
                    return json.loads(out_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    pass  # partially written; retry next tick
            job = await go_media_client.job_status(job_id)
            now = asyncio.get_event_loop().time()
            if job is None:
                # Job left the store = finished or failed. Give the result
                # file a short grace period, then fail fast.
                if gone_since is None:
                    gone_since = now
                elif now - gone_since > 15:
                    raise RuntimeError("go-media scene_detect job ended without output")
            else:
                gone_since = None
            await asyncio.sleep(2)
        raise TimeoutError(f"scene_detect timed out after {timeout:.0f}s")
    finally:
        out_path.unlink(missing_ok=True)


def _detect_args(path: Path, threshold: float, *, with_audio: bool) -> list[str]:
    args = [
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-vf",
        f"scdet=threshold={threshold:g}",
    ]
    if with_audio:
        args += ["-af", "silencedetect=n=-50dB:d=0.5"]
    args += ["-f", "null", "-"]
    return args


async def _detect_via_local(path: Path, threshold: float) -> dict[str, Any]:
    """Local ffmpeg fallback producing the same JSON shape as go-media."""
    ffmpeg = ffmpeg_tools._find_binary("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found")

    proc = await asyncio.create_subprocess_exec(
        ffmpeg,
        *_detect_args(path, threshold, with_audio=True),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=900)
    except TimeoutError:
        proc.kill()
        raise
    text = stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0 and "silence" not in text:
        # No audio stream (or -af rejected): retry video-only.
        proc = await asyncio.create_subprocess_exec(
            ffmpeg,
            *_detect_args(path, threshold, with_audio=False),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=900)
        text = stderr.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg scene detection failed: {text[-400:]}")
    elif proc.returncode != 0:
        raise RuntimeError(f"ffmpeg scene detection failed: {text[-400:]}")

    scenes, silences = _parse_detect_log(text)
    return {
        "input": str(path),
        "threshold": threshold,
        "scenes": [{"time": t, "score": s} for t, s in scenes],
        "silences": [{"start": a, "end": b} for a, b in silences],
    }


def _parse_detect_log(log_text: str) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Parse scdet + silencedetect lines; merge scene hits < 0.5 s apart."""
    raw: list[tuple[float, float]] = []
    silences: list[tuple[float, float]] = []
    pending_start: float | None = None
    for line in log_text.splitlines():
        m = _SCD_RE.search(line)
        if m:
            raw.append((float(m.group(2)), float(m.group(1))))
            continue
        m = _SIL_START_RE.search(line)
        if m:
            pending_start = float(m.group(1))
            continue
        m = _SIL_END_RE.search(line)
        if m and pending_start is not None:
            end = float(m.group(1))
            if end > pending_start:
                silences.append((pending_start, end))
            pending_start = None

    raw.sort()
    scenes: list[tuple[float, float]] = []
    for t, score in raw:
        if scenes and t - scenes[-1][0] < _SCENE_MERGE_S:
            if score > scenes[-1][1]:
                scenes[-1] = (t, score)
            continue
        scenes.append((t, score))
    return scenes, silences


def _subtract_ranges(
    keep: list[tuple[float, float]], cuts: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    """Subtract ``cuts`` intervals from ``keep`` intervals."""
    out: list[tuple[float, float]] = []
    for ks, ke in keep:
        pieces = [(ks, ke)]
        for cs, ce in cuts:
            nxt: list[tuple[float, float]] = []
            for ps, pe in pieces:
                if ce <= ps or cs >= pe:
                    nxt.append((ps, pe))
                else:
                    if cs > ps:
                        nxt.append((ps, min(cs, pe)))
                    if ce < pe:
                        nxt.append((max(ce, ps), pe))
            pieces = nxt
        out.extend(p for p in pieces if p[1] - p[0] > 0)
    return out


def build_edit_analysis(
    raw: dict[str, Any],
    *,
    source: str,
    threshold: float,
    duration: float | None = None,
) -> dict[str, Any]:
    """Normalize raw detector output into scenes/silences/keep_segments."""
    cut_times = sorted(
        {float(s["time"]) for s in raw.get("scenes") or [] if s.get("time") is not None}
    )
    scores = {float(s["time"]): float(s.get("score") or 0) for s in raw.get("scenes") or []}
    silences = sorted(
        (float(s["start"]), float(s["end"]))
        for s in raw.get("silences") or []
        if s.get("end") is not None and float(s["end"]) > float(s.get("start") or 0)
    )

    boundaries = [0.0, *cut_times]
    if duration:
        boundaries.append(float(duration))
    boundaries = sorted({round(b, 3) for b in boundaries if b >= 0})

    scenes = [
        {
            "start": boundaries[i],
            "end": boundaries[i + 1] if i + 1 < len(boundaries) else None,
            "score": round(scores.get(boundaries[i], 0.0), 2),
        }
        for i in range(len(boundaries) - 1)
    ]

    silence_dicts = [
        {"start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3)}
        for a, b in silences
    ]

    keep = [(0.0, float(duration))] if duration else [(boundaries[0], boundaries[-1])]
    keep = _subtract_ranges(keep, silences)
    keep_segments = [
        [round(a, 3), round(b, 3)]
        for a, b in keep
        if b - a >= _MIN_KEEP_S
    ]

    return {
        "source": source,
        "threshold": threshold,
        "duration": round(duration, 3) if duration else None,
        "scene_count": len(scenes),
        "scenes": scenes,
        "silences": silence_dicts,
        "cut_points": [round(t, 3) for t in cut_times],
        "keep_segments": keep_segments,
    }


# ---------------------------------------------------------------------------
# Beat-grid snapping
# ---------------------------------------------------------------------------


def snap_cut_points(
    analysis: dict[str, Any],
    beat_times: list[float],
    *,
    max_shift: float = 0.75,
) -> dict[str, Any]:
    """Snap scene cut points to the nearest beat within ``max_shift`` seconds.

    Music-video editing cuts on musical reasons (downbeats, phrase starts),
    not on the exact frame the visual changes. Scene detection finds *where*
    the shot changes; the beat grid decides *when* the cut should land.
    Returns a copy of ``analysis`` with ``snapped_cut_points`` added --
    points with no beat within ``max_shift`` keep their detected time.
    """
    grid = sorted(float(b) for b in beat_times if b >= 0)
    if not grid:
        return analysis
    import bisect

    snapped: list[float] = []
    for t in analysis.get("cut_points") or []:
        i = bisect.bisect_left(grid, t)
        candidates = []
        if i < len(grid):
            candidates.append(grid[i])
        if i > 0:
            candidates.append(grid[i - 1])
        best = min(candidates, key=lambda g: abs(g - t)) if candidates else t
        snapped.append(round(best if abs(best - t) <= max_shift else t, 3))

    out = dict(analysis)
    out["snapped_cut_points"] = snapped
    out["beat_grid_points"] = len(grid)
    return out


# ---------------------------------------------------------------------------
# Rough-cut export
# ---------------------------------------------------------------------------


def _select_expr(segments: list[list[float]]) -> str:
    """ffmpeg select/aselect expression keeping the given [start, end] ranges."""
    return "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in segments)


async def render_rough_cut(
    media_path: str | Path,
    keep_segments: list[list[float]],
    output_path: str | Path,
    *,
    timeout: float = 900.0,
) -> dict[str, Any]:
    """Re-encode the kept segments into a rough-cut MP4.

    Uses ``select``/``aselect`` + ``setpts``/``asetpts`` so frame-accurate
    boundaries survive the concat. Audio is included when the source has
    an audio stream.
    """
    src = Path(media_path)
    out = Path(output_path)
    segments = [(float(s), float(e)) for s, e in keep_segments if e > s]
    if not segments:
        raise ValueError("no keep segments to render")
    if not src.is_file():
        raise FileNotFoundError(str(src))

    ffmpeg = ffmpeg_tools._find_binary("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found")

    probe = await ffmpeg_tools.probe_media(str(src))
    has_audio = any(
        s.get("codec_type") == "audio" for s in (probe or {}).get("streams") or []
    )

    expr = _select_expr(segments)
    filters = [f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v]"]
    maps = ["[v]"]
    if has_audio:
        filters.append(f"[0:a]aselect='{expr}',asetpts=N/SR/TB[a]")
        maps.append("[a]")

    cmd = [
        ffmpeg, "-y", "-hide_banner", "-nostats",
        "-i", str(src),
        "-filter_complex", ";".join(filters),
        "-map", maps[0],
    ]
    if has_audio:
        cmd += ["-map", maps[1]]
    cmd += [
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-pix_fmt", "yuv420p",
        str(out),
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        raise
    if proc.returncode != 0 or not out.exists():
        tail = (stderr or b"").decode("utf-8", errors="replace")[-400:]
        raise RuntimeError(f"rough-cut render failed: {tail}")

    kept = sum(e - s for s, e in segments)
    return {
        "output_path": str(out),
        "segments": len(segments),
        "kept_seconds": round(kept, 2),
        "size_bytes": out.stat().st_size,
    }
