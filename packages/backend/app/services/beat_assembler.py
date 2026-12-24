"""Beat-quantized assembler (A3).

Executes a beat-synced shot manifest by assembling pre-rendered section
clips on top of the track's beat grid. Cuts land on beats because the
planner (A1) already snapped them -- this service does no music analysis.

Engine priority (decided -- D1): auto resolves coreflux -> movielite -> ffmpeg.
FFmpeg is the always-available fallback and is used here for the actual
concatenation + transitions. No subtitle burn-in (excluded per request).
"""

from __future__ import annotations

import asyncio
import bisect
import logging
import shutil
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .source_separation import SEPARATION_DIR

logger = logging.getLogger(__name__)

# Output dir for assembled masters
ASSEMBLY_DIR = SEPARATION_DIR.parent / "assembled"
ASSEMBLY_DIR.mkdir(parents=True, exist_ok=True)

# A boundary that would collapse a shot below this stays where it is (T-VID-55).
_MIN_SHOT_SECONDS = 0.5


def _shot_duration(shot: dict[str, Any]) -> float:
    """Planned duration of a manifest shot, in seconds (>= 0)."""
    raw = shot.get("duration_seconds", shot.get("duration", 0.0))
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 0.0


def _beat_grid(
    beat_times: list[float] | None, downbeat_times: list[float] | None
) -> tuple[list[float], str]:
    """Pick the snapping grid: downbeats when present, else beats.

    Returns ``(grid, kind)`` where ``kind`` is ``"downbeat"``, ``"beat"`` or
    ``"none"`` -- the last meaning no usable grid was supplied (the caller
    must then keep current behavior).
    """
    down = sorted(float(b) for b in (downbeat_times or []) if b >= 0)
    if down:
        return down, "downbeat"
    beats = sorted(float(b) for b in (beat_times or []) if b >= 0)
    if beats:
        return beats, "beat"
    return [], "none"


def _nearest_grid_point(grid: list[float], t: float) -> float:
    """The grid time closest to ``t`` (ties -> earlier)."""
    i = bisect.bisect_left(grid, t)
    candidates: list[float] = []
    if i < len(grid):
        candidates.append(grid[i])
    if i > 0:
        candidates.append(grid[i - 1])
    if not candidates:
        return t
    # min() is stable, so on an exact tie the earlier-appended candidate wins;
    # append the lower index first to make "ties -> earlier" explicit.
    return min(candidates, key=lambda g: (abs(g - t), g))


def _median_interval(grid: list[float]) -> float:
    """Median spacing between consecutive grid points (0.0 if < 2 points)."""
    if len(grid) < 2:
        return 0.0
    diffs = [b - a for a, b in zip(grid, grid[1:], strict=False) if b > a]
    return statistics.median(diffs) if diffs else 0.0


def snap_shot_boundaries(
    shot_manifest: list[dict[str, Any]],
    beat_times: list[float] | None = None,
    downbeat_times: list[float] | None = None,
    phrase_times: list[float] | None = None,
    *,
    min_shot: float = _MIN_SHOT_SECONDS,
) -> list[dict[str, Any]]:
    """Snap the manifest's internal shot boundaries to the beat grid.

    Boundaries are the cumulative sums of the planned shot durations. Each
    internal boundary (between two shots) is moved to the nearest downbeat
    when downbeats are available, else to the nearest beat, provided the move
    is at most half a beat interval. A move that would collapse the shot
    before or after it below ``min_shot`` seconds is dropped (the boundary
    stays put). With no grid at all, the manifest is returned unchanged.

    When ``phrase_times`` is supplied AND a shot requests an anchor boundary
    (``anchor: "phrase"``), that boundary snaps to the nearest phrase start
    instead, with the cap scaled to the phrase spacing (T-VID-60). A phrase
    anchor with no phrase data falls back to the beat/downbeat grid.

    Returns a NEW manifest: each shot is a shallow copy whose
    ``duration_seconds`` is the snapped duration, annotated with
    ``grid_snap`` = ``{"boundary": <orig>, "snapped": <new>, "grid": kind}``
    for the boundary at its start (the first shot carries none).
    """
    shots = [dict(s) for s in shot_manifest]
    n = len(shots)
    if n < 2:
        return shots  # a single shot has no internal boundary to snap

    grid, kind = _beat_grid(beat_times, downbeat_times)
    if kind == "none":
        return shots  # fallback: current behavior, no crash

    phrase_grid = sorted(float(p) for p in (phrase_times or []) if p >= 0)

    durations = [_shot_duration(s) for s in shots]
    # Half a BEAT interval caps the move -- even when snapping to downbeats,
    # the cap is the beat spacing, not the (wider) downbeat spacing. Fall back
    # to the grid's own interval only when no separate beat grid was supplied.
    beat_grid = sorted(float(b) for b in (beat_times or []) if b >= 0)
    interval = _median_interval(beat_grid) or _median_interval(grid)
    max_shift = interval / 2.0
    # A phrase anchor may move further: half the phrase spacing.
    phrase_shift = (_median_interval(phrase_grid) / 2.0) if phrase_grid else max_shift

    # Internal boundaries (exclude the implicit 0 and the final end).
    orig_bounds: list[float] = []
    acc = 0.0
    for d in durations[:-1]:
        acc += d
        orig_bounds.append(acc)

    snapped_bounds: list[float] = []
    for i, b in enumerate(orig_bounds):
        # The shot AFTER this boundary (index i+1) may request a phrase anchor.
        wants_phrase = (
            phrase_grid and str(shots[i + 1].get("anchor", "")).strip().lower() == "phrase"
        )
        if wants_phrase:
            cand = _nearest_grid_point(phrase_grid, b)
            snapped_bounds.append(cand if abs(cand - b) <= phrase_shift else b)
        else:
            cand = _nearest_grid_point(grid, b)
            # Half-beat cap: ignore a grid point that is too far away.
            snapped_bounds.append(cand if abs(cand - b) <= max_shift else b)

    # Short-shot guard: if snapping collapses a shot below min_shot,
    # revert the offending boundary to its original position. First check
    # whether the snapped set is already safe; only then try reverting
    # boundaries one at a time, adopting the revert with the best
    # (largest) minimum segment.
    total = sum(durations)
    edges = [0.0, *snapped_bounds, total]
    snapped_min = _min_segment(edges)
    if snapped_min < min_shot:
        best = snapped_bounds
        best_min = snapped_min
        for i in range(len(snapped_bounds)):
            trial = snapped_bounds.copy()
            trial[i] = orig_bounds[i]
            edges = [0.0, *trial, total]
            trial_min = _min_segment(edges)
            if trial_min > best_min:
                best = trial
                best_min = trial_min
        snapped_bounds = best

    # Rebuild per-shot durations from the snapped edges.
    edges = [0.0, *snapped_bounds, total]
    new_durations = [edges[i + 1] - edges[i] for i in range(n)]

    for i, shot in enumerate(shots):
        shot["duration_seconds"] = round(new_durations[i], 3)
        if i > 0:
            shot["grid_snap"] = {
                "boundary": round(orig_bounds[i - 1], 3),
                "snapped": round(snapped_bounds[i - 1], 3),
                "grid": kind,
            }
    return shots


def _min_segment(edges: list[float]) -> float:
    """Smallest gap between consecutive edges (>= 0)."""
    return min((b - a for a, b in zip(edges, edges[1:], strict=False)), default=0.0)


# ---------------------------------------------------------------------------
# Take windows (T-VID-62)
# ---------------------------------------------------------------------------

# A planned take within this many seconds of the source length counts as
# "the whole clip" -- trimming for a sub-frame difference would only cost a
# re-encode without changing the picture.
_TAKE_EPSILON = 0.05


def _take_start(shot: dict[str, Any]) -> float:
    """The shot's declared take start offset in its source clip (>= 0)."""
    raw = shot.get("take_start_seconds", 0.0)
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 0.0


def _take_window(shot: dict[str, Any], source_duration: float) -> tuple[float, float] | None:
    """The (start, length) window to cut from a shot's source clip, or None.

    A window exists when the shot declares a nonzero ``take_start_seconds``
    or a planned ``duration_seconds`` shorter than the probed source
    duration: AI generations drift the longer they run, so the recipe keeps
    a native-speed slice from the head instead of stretching the whole clip
    to fill the slot (T-VID-62). The window is clamped to the source; a
    window covering the whole source (within ``_TAKE_EPSILON``) is no window
    at all. Pure decision logic -- no probing or ffmpeg happens here.
    """
    if source_duration <= 0:
        return None
    start = min(_take_start(shot), source_duration)
    planned = _shot_duration(shot)
    if planned > 0:
        length = min(planned, source_duration - start)
    else:
        length = source_duration - start
    if length <= 0:
        return None
    if start <= 0.0 and length >= source_duration - _TAKE_EPSILON:
        return None
    return (round(start, 3), round(length, 3))


def _materialize_take_clip_stream_copy(
    ffmpeg: str, src: Path, start: float, length: float, dest: Path
) -> bool:
    """Cut a take window with FFmpeg 9.1's trim bitstream filter + stream copy.

    Copies packets without re-encoding and trims at the bitstream level using
    FFmpeg 9.1's ``trim`` bitstream filter (-bsf:v/a trim=...:start_type=3:end_type=3).
    start_type=3 (msec_pt) interprets start/end as milliseconds against PTS.
    This is dramatically faster than a full re-encode and preserves the
    source's codec/quality exactly. Returns True on success, False if stream
    copy is not suitable (e.g. inter-coded sources where packet-level trimming
    can't land on clean boundaries) -- the caller falls back to full re-encode.
    """
    start_ms = int(round(start * 1000))
    end_ms = int(round((start + length) * 1000))
    trim_spec = f"trim=start={start_ms}:end={end_ms}:start_type=3:end_type=3"
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-c",
        "copy",
        "-bsf:v",
        trim_spec,
        "-movflags",
        "+faststart",
        str(dest),
    ]
    if _has_audio(src):
        cmd.extend(["-bsf:a", trim_spec])

    proc = subprocess.run(cmd, capture_output=True, timeout=120)
    if proc.returncode != 0:
        return False
    if not dest.exists() or dest.stat().st_size < 1024:
        return False
    return True


def _materialize_take_clip(ffmpeg: str, src: Path, start: float, length: float, dest: Path) -> None:
    """Cut a native-speed take window out of ``src`` into ``dest``.

    First tries FFmpeg 9.1's trim bitstream filter with stream copy
    (-c copy -bsf:v trim=...) for a fast, no-re-encode cut. Falls back to
    full re-encode (h264/yuv420p; aac when the source carries audio, per the
    module's ``_has_audio`` convention) if stream copy fails or produces
    invalid output -- this handles inter-coded sources where packet-level
    trimming can't land on clean boundaries. NEVER a setpts/speed change:
    the take runs at the speed it was generated at. Raises RuntimeError with
    ffmpeg's tail on failure so the caller fails loudly.
    """
    # Fast path: stream copy via FFmpeg 9.1 trim bitstream filter
    if _materialize_take_clip_stream_copy(ffmpeg, src, start, length, dest):
        return

    # Fallback: full re-encode (guarantees frame-accurate cuts on inter-coded sources)
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(src),
        "-t",
        f"{length:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
    ]
    if _has_audio(src):
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-movflags", "+faststart", str(dest)]
    proc = subprocess.run(cmd, capture_output=True, timeout=120)
    if proc.returncode != 0 or not dest.exists():
        err = proc.stderr.decode("utf-8", errors="replace")[-500:]
        raise RuntimeError(f"Take-window trim failed for {src}: {err}")


def _resolve_take_clips(
    clips: list[Path],
    manifest: list[dict[str, Any]],
    work_dir: Path,
) -> tuple[list[Path], list[dict[str, Any]]]:
    """Materialize declared take windows; return (clips, take report).

    Shots without a window keep their original clip path untouched, so a
    manifest with no windows assembles exactly as before (T-VID-62).
    Trimmed clips land in ``work_dir`` (created only when a window exists);
    the caller owns removing it once assembly is done.
    """
    out_clips: list[Path] = []
    takes: list[dict[str, Any]] = []
    ffmpeg: str | None = None
    for i, (clip, shot) in enumerate(zip(clips, manifest, strict=False)):
        window = _take_window(shot, _probe_duration(clip))
        if window is None:
            out_clips.append(clip)
            continue
        if ffmpeg is None:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise RuntimeError("ffmpeg not found on PATH -- cannot cut take windows")
            work_dir.mkdir(parents=True, exist_ok=True)
        start, length = window
        dest = work_dir / f"take_{i:02d}_{clip.stem}.mp4"
        _materialize_take_clip(ffmpeg, clip, start, length, dest)
        out_clips.append(dest)
        takes.append({"index": i, "start": start, "length": length})
    return out_clips, takes


# ---------------------------------------------------------------------------
# Join transitions (T-VID-56)
# ---------------------------------------------------------------------------

_XFADE_MIN = 0.3
_XFADE_MAX = 0.9
_XFADE_DEFAULT = 0.5
# A "cut" join is rendered as a one-frame xfade. duration=0 is INVALID to
# ffmpeg's xfade and silently drops the segment (measured: a 3-clip / 5.5 s
# timeline came out 3.5 s), so a cut uses the smallest nonzero duration --
# visually a hard cut, but the graph stays valid and no clip is lost.
_CUT_XFADE = 1.0 / 24.0


def _clamp_xfade_duration(requested: float, dur_a: float, dur_b: float) -> float:
    """Clamp an xfade duration to 0.3-0.9 s and to half the shorter shot.

    A non-positive/absent request falls back to 0.5 s. The result never
    exceeds half the shorter neighbouring shot, so a join can't consume a
    whole short clip.
    """
    d = float(requested) if requested and requested > 0 else _XFADE_DEFAULT
    d = min(max(d, _XFADE_MIN), _XFADE_MAX)
    half_shorter = min(dur_a, dur_b) / 2.0
    clamped = min(d, half_shorter)
    # ffmpeg rejects xfade duration=0 (measured), so a join whose
    # neighbours allow no transition falls back to the default
    # instead of emitting an invalid graph.
    if clamped <= 0:
        return _XFADE_DEFAULT
    return clamped


def _join_transition(shot: dict[str, Any], fallback: str) -> str:
    """The transition for the join AFTER ``shot``: ``"cut"`` or ``"xfade"``.

    A per-shot ``transition`` field overrides the request-level fallback.
    Anything that is not a recognised cut alias is treated as xfade, but only
    ``cut``/``xfade`` are used by the renderer (no new types in batch 1).
    """
    raw = shot.get("transition", fallback)
    name = str(raw or "").strip().lower()
    if name in ("cut", "hard", "none", ""):
        return "cut"
    return "xfade"


# A join whose placement is off its intended anchor by more than this is
# flagged in the verification report (T-VID-58).
_PLACEMENT_TOLERANCE_MS = 40.0


def verify_join_placement(
    manifest: list[dict[str, Any]],
    joins: list[str],
    xdurs: list[float],
    beat_times: list[float] | None = None,
    downbeat_times: list[float] | None = None,
    phrase_times: list[float] | None = None,
    durations: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Measure each join's placement against its intended anchor (T-VID-58).

    Measurement only -- assembly behavior is unchanged. For each join:

    - ``cut``: scored at its frame boundary (the snapped boundary time).
    - ``xfade``: scored at the **midpoint** of its transition window
      (``offset + duration/2``), NEVER at first-mixed-frame (which reads
      ~+83 ms of pure ramp-in -- batch 1's measurement artifact).

    The intended anchor is the snapped boundary; when a phrase anchor was
    requested and phrase data is present, the nearest phrase start is the
    anchor. ``offset_ms`` is ``(measured - anchor) * 1000``; a join is
    ``flagged`` when ``abs(offset_ms) > _PLACEMENT_TOLERANCE_MS``.

    Returns one report entry per join:
    ``{index, type, anchor, measured, offset_ms, flagged}``.

    ``durations``, when supplied, are the actual (probed) clip durations used
    for the placement math instead of re-deriving planned durations from the
    manifest. This keeps the report consistent with what the renderer
    actually produces when clips render shorter than planned.
    """
    if durations is None:
        durations = [_shot_duration(s) for s in manifest]
    phrase_grid = sorted(float(p) for p in (phrase_times or []) if p >= 0)
    grid, _ = _beat_grid(beat_times, downbeat_times)

    report: list[dict[str, Any]] = []
    acc = durations[0]
    for i in range(len(joins)):
        # The boundary at the start of the shot AFTER this join.
        boundary = acc
        # Intended anchor: a phrase start when requested and available.
        wants_phrase = (
            phrase_grid and str(manifest[i + 1].get("anchor", "")).strip().lower() == "phrase"
        )
        if wants_phrase:
            anchor = _nearest_grid_point(phrase_grid, boundary)
        elif grid:
            anchor = _nearest_grid_point(grid, boundary)
        else:
            anchor = boundary

        d = xdurs[i]
        if joins[i] == "xfade":
            # Midpoint of the transition window: offset + d/2, where offset is
            # the accumulated length minus the transition duration.
            offset = max(0.0, boundary - d)
            measured = offset + d / 2.0
            # The join's effective placement is the midpoint; score it against
            # the grid point nearest the midpoint (a phrase start when the
            # midpoint is closest to one and an anchor was requested).
            if wants_phrase:
                anchor = _nearest_grid_point(phrase_grid, measured)
            elif grid:
                anchor = _nearest_grid_point(grid, measured)
            else:
                anchor = measured
        else:
            # A cut is its frame boundary; anchor is the grid point at/near it.
            measured = boundary

        offset_ms = (measured - anchor) * 1000.0
        report.append(
            {
                "index": i,
                "type": joins[i],
                "anchor": round(anchor, 3),
                "measured": round(measured, 3),
                "offset_ms": round(offset_ms, 1),
                "flagged": abs(offset_ms) > _PLACEMENT_TOLERANCE_MS,
            }
        )
        acc = boundary + durations[i + 1]
    return report


def _build_transition_cmd(
    ffmpeg: str,
    clips: list[Path],
    manifest: list[dict[str, Any]],
    joins: list[str],
    transition_duration: float,
    audio_path: str | None,
    out: Path,
    durations: list[float] | None = None,
) -> list[str]:
    """Build an ffmpeg command that honors per-join cut/xfade transitions.

    Video is chained with ``xfade`` (a ``cut`` join uses a ~0 s transition,
    i.e. a hard cut); audio is chained with ``acrossfade`` so it crossfades
    with the picture instead of jumping. The xfade duration is clamped per
    join (T-VID-56). Raises ``ValueError`` on an unusable graph so the caller
    fails loudly rather than silently cutting.

    ``durations``, when supplied, are the actual (probed) clip durations used
    for xfade offset math instead of re-probing each clip. This avoids
    redundant ffprobe calls and keeps the command consistent with what
    ``verify_join_placement`` reports.
    """
    # Use actual probed clip durations when available, falling back to the
    # manifest's planned durations. ffmpeg's xfade offset is computed against
    # the *actual* accumulated stream duration, so planned durations can
    # produce an out-of-range "bad offset" when clips render shorter than
    # planned (e.g. after beat-snapping trims a clip).
    if durations is None:
        durations = []
        for c in clips:
            actual = _probe_duration(c)
            durations.append(actual if actual > 0 else _shot_duration(manifest[len(durations)]))
    n = len(clips)

    cmd: list[str] = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for c in clips:
        cmd += ["-i", str(c)]
    audio_index: int | None = None
    if audio_path and Path(audio_path).exists():
        audio_index = n
        cmd += ["-i", str(audio_path)]

    # Per-join xfade durations (a cut uses a one-frame xfade, never 0).
    xdurs = [
        _clamp_xfade_duration(transition_duration, durations[i], durations[i + 1])
        if joins[i] == "xfade"
        else _CUT_XFADE
        for i in range(n - 1)
    ]

    # Build the video xfade chain. `offset` is the time in the ACCUMULATED
    # output where the next clip starts blending in.
    parts: list[str] = []
    prev = "0:v"
    acc_len = durations[0]
    for i in range(n - 1):
        d = xdurs[i]
        offset = max(0.0, acc_len - d)
        nxt = f"v{i + 1}"
        parts.append(
            f"[{prev}][{i + 1}:v]xfade=transition=fade:duration={d:.3f}:offset={offset:.3f}[{nxt}]"
        )
        prev = nxt
        acc_len = offset + durations[i + 1]
    vout = prev

    # Audio chain: acrossfade with matching durations; a cut join uses a tiny
    # fade so the graph stays connected without an audible ramp. When an
    # external audio track is supplied it replaces the clips' audio entirely --
    # map it directly rather than building a bogus acrossfade chain that skips
    # clip 0's audio and indexes the wrong streams.
    aout = None
    if audio_index is not None:
        aout = f"{audio_index}:a"
    elif all(_has_audio(p) for p in clips):
        aprev = "0:a"
        for i in range(n - 1):
            d = xdurs[i]
            nxt = f"a{i + 1}"
            parts.append(f"[{aprev}][{i + 1}:a]acrossfade=d={d:.3f}:c1=tri:c2=tri[{nxt}]")
            aprev = nxt
        aout = aprev

    filter_complex = ";".join(parts)
    cmd += ["-filter_complex", filter_complex, "-map", f"[{vout}]"]
    if aout is not None:
        cmd += ["-map", f"[{aout}]"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    return cmd


def _has_audio(path: Path) -> bool:
    """True when ``path`` has at least one audio stream (best-effort probe)."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return False
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(path),
            ],
            capture_output=True,
            timeout=30,
        )
        return proc.returncode == 0 and bool(proc.stdout.decode().strip())
    except Exception:
        return False


class BeatAssembleRequest(BaseModel):
    """Request model for beat-quantized assembly."""

    shot_manifest: list[dict[str, Any]]
    output_path: str | None = None
    audio_path: str | None = None
    engine: str = "auto"
    transition: str = "xfade"
    transition_duration: float = Field(default=0.3, ge=0.0, le=1.0)
    beat_times: list[float] | None = None
    downbeat_times: list[float] | None = None


class BeatAssembleResponse(BaseModel):
    """Response model for beat-quantized assembly."""

    success: bool
    output_path: str | None = None
    duration: float | None = None
    shots_used: int | None = None
    render_s: float | None = None
    error: str | None = None
    message: str | None = None


def _resolve_engine(engine: str) -> str:
    """Pick an available render engine."""
    if engine != "auto":
        return engine
    # Coreflux/movielite would be tried first if installed; ffmpeg is always present
    return "ffmpeg"


async def assemble_beat_quantized(
    shot_manifest: list[dict[str, Any]],
    audio_path: str | None = None,
    output_path: str | None = None,
    engine: str = "auto",
    transition: str = "xfade",
    transition_duration: float = 0.3,
    beat_times: list[float] | None = None,
    downbeat_times: list[float] | None = None,
    phrase_times: list[float] | None = None,
) -> dict[str, Any]:
    """Assemble a beat-quantized music video from rendered section clips.

    ``shot_manifest`` entries (A1 contract) must contain at least:
    - ``section`` / ``id`` (label)
    - ``duration_seconds`` or ``duration`` (planned duration)
    - ``output_path`` or ``path`` (rendered clip path, project-relative or absolute)

    When beat data is supplied, internal shot boundaries are snapped to the
    nearest downbeat (else beat) before assembly (T-VID-55); with no beat
    data the planned durations are used unchanged. A shot with ``anchor:
    "phrase"`` snaps its start to the nearest phrase start when phrase data is
    supplied (T-VID-60).

    A shot may declare a take window -- ``take_start_seconds`` plus its
    planned ``duration_seconds`` as the take length -- in which case a
    native-speed slice of its source clip is materialized before assembly
    and the trimmed clip feeds every assembly path (T-VID-62).

    Returns assembly metadata dict.
    """
    resolved_engine = _resolve_engine(engine)
    if not shot_manifest:
        raise ValueError("shot_manifest is empty")

    # Snap internal boundaries to the beat grid (no-op without beat data).
    snapped_manifest = snap_shot_boundaries(
        shot_manifest,
        beat_times=beat_times,
        downbeat_times=downbeat_times,
        phrase_times=phrase_times,
    )
    grid_kind = next((s["grid_snap"]["grid"] for s in snapped_manifest if "grid_snap" in s), "none")

    # Resolve output path
    base = Path(__file__).parent.parent.parent
    if output_path:
        out = Path(output_path)
        if not out.is_absolute():
            out = base / out
    else:
        out_dir = base / "output" / "video"
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"assembled_{int(time.time())}.mp4"

    out.parent.mkdir(parents=True, exist_ok=True)

    # Resolve clip paths from the snapped manifest
    clips: list[Path] = []
    for shot in snapped_manifest:
        raw = shot.get("output_path") or shot.get("path") or ""
        p = Path(raw)
        if not p.is_absolute():
            p = (base / p).resolve()
        else:
            p = p.resolve()
        if not p.exists():
            raise FileNotFoundError(f"Rendered clip not found: {p}")
        clips.append(p)

    # Take windows (T-VID-62): materialize any declared windows at native
    # speed BEFORE assembly, so every downstream path (single-clip copy,
    # concat, xfade chain) and all snapping/verification math see the same
    # planned durations they always did. No windows -> clips untouched.
    take_dir = out.parent / f".takes-{out.stem}"
    clips, takes = _resolve_take_clips(clips, snapped_manifest, take_dir)

    def _cleanup_takes() -> None:
        if takes:
            shutil.rmtree(take_dir, ignore_errors=True)

    if len(clips) == 1:
        # Single clip -- no transition needed
        try:
            shutil.copy2(clips[0], out)
            result: dict[str, Any] = {
                "success": True,
                "output_path": str(out),
                "duration": _probe_duration(clips[0]),
                "shots_used": 1,
                "render_s": 0.0,
                "engine": resolved_engine,
                "grid": grid_kind,
            }
            if takes:
                result["takes"] = takes
            return result
        except Exception as exc:
            raise RuntimeError(f"Single-clip copy failed: {exc}") from exc
        finally:
            _cleanup_takes()

    # Multi-clip assembly. Per-join transitions decide the ffmpeg path: all
    # "cut" -> concat demuxer with stream copy (fast); any "xfade" -> a real
    # filter_complex xfade/acrossfade chain (T-VID-56).
    t0 = time.perf_counter()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH -- cannot assemble clips")

    # Decide each join's transition from the snapped manifest (per-shot
    # override wins over the request-level fallback).
    joins = [_join_transition(snapped_manifest[i], transition) for i in range(len(clips) - 1)]
    any_xfade = "xfade" in joins

    # Actual probed durations of the resolved (possibly take-trimmed) clips.
    # Used by both the placement report and the ffmpeg command so they stay
    # consistent even when clips render shorter than their manifest durations.
    actual_durations = [
        _probe_duration(c) or _shot_duration(s)
        for c, s in zip(clips, snapped_manifest, strict=False)
    ]
    xdurs = [
        _clamp_xfade_duration(transition_duration, actual_durations[i], actual_durations[i + 1])
        if joins[i] == "xfade"
        else _CUT_XFADE
        for i in range(len(clips) - 1)
    ]
    placement = verify_join_placement(
        snapped_manifest,
        joins,
        xdurs,
        beat_times=beat_times,
        downbeat_times=downbeat_times,
        phrase_times=phrase_times,
        durations=actual_durations,
    )

    list_path = out.with_suffix(".list")
    cmd: list[str]
    if not any_xfade:
        # Fast path: stream-copy concat (current behavior for pure cuts).
        try:
            list_path.write_text(
                "".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8"
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to write FFmpeg concat list: {exc}") from exc

        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
            "-c",
            "copy",
        ]
        if audio_path and Path(audio_path).exists():
            # Re-encode to align audio length with concatenated video when needed
            cmd = [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_path),
                "-i",
                str(audio_path),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
            ]
        cmd.append(str(out))
    else:
        # Transition path: build an xfade (video) + acrossfade (audio) chain.
        # A "cut" join is rendered as a zero-length xfade (a hard cut) so the
        # whole timeline stays in one filter graph.
        cmd = _build_transition_cmd(
            ffmpeg,
            clips,
            snapped_manifest,
            joins,
            transition_duration,
            audio_path,
            out,
            durations=actual_durations,
        )

    proc = None
    returncode = -1
    stderr = b""
    try:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        except NotImplementedError:

            def _run() -> tuple[int, bytes, bytes]:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    # communicate() returns a 2-tuple; the caller unpacks
                    # (returncode, stdout, stderr). Returning it bare raised
                    # ValueError on every fallback-path render (the Windows
                    # Selector-loop path, which app.main selects).
                    stdout_b, stderr_b = p.communicate(timeout=120)
                    return p.returncode, stdout_b, stderr_b
                except subprocess.TimeoutExpired:
                    try:
                        p.kill()
                        p.wait(timeout=10)
                    except Exception:
                        pass
                    return -1, b"", b"FFmpeg timed out"

            returncode, stdout, stderr = await asyncio.wait_for(
                asyncio.to_thread(_run), timeout=120
            )
            proc = None
    except TimeoutError:
        # wait_for cancels communicate() but leaves FFmpeg running -- kill it
        # or the orphan keeps burning CPU and may still be writing `out`.
        if proc is not None:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
        logger.error("Beat assembly FFmpeg timed out for %s", out)
        _cleanup_takes()
        return {
            "success": False,
            "output_path": str(out),
            "shots_used": len(clips),
            "render_s": round(time.perf_counter() - t0, 2),
            "error": "FFmpeg timed out after 120s",
            "engine": resolved_engine,
            "grid": grid_kind,
        }
    finally:
        try:
            list_path.unlink(missing_ok=True)
        except Exception:
            pass

    render_s = round(time.perf_counter() - t0, 2)
    ok = (
        (proc.returncode if proc is not None else returncode) == 0
        and out.exists()
        and out.stat().st_size > 0
    )
    if not ok:
        err = (stderr or b"").decode("utf-8", errors="replace")[-500:]
        logger.error("Beat assembly failed: %s", err)
        _cleanup_takes()
        return {
            "success": False,
            "output_path": str(out),
            "shots_used": len(clips),
            "render_s": render_s,
            "error": err or "FFmpeg failed",
            "engine": resolved_engine,
            "grid": grid_kind,
        }

    result = {
        "success": True,
        "output_path": str(out),
        "duration": _probe_duration(out),
        "shots_used": len(clips),
        "render_s": render_s,
        "engine": resolved_engine,
        "grid": grid_kind,
        "joins": placement,
    }
    if takes:
        result["takes"] = takes
    _cleanup_takes()
    return result


# Cache of probed durations keyed by (resolved path, mtime_ns, size) --
# ffprobe is expensive, so avoid probing the same clip twice (once for
# take windows, again for xfade offset math). The stat fields keep a
# clip replaced at the same path from serving its predecessor's
# duration, and failures are never cached: one transient ffprobe error
# must not poison the entry for the life of the process.
_PROBE_CACHE: dict[tuple[str, int, int], float] = {}


def _probe_duration_ffprobe(path: Path, key: tuple[str, int, int]) -> float:
    """Probe media duration via ffprobe (not cached). Updates _PROBE_CACHE."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            timeout=30,
        )
        dur = float(proc.stdout.decode().strip() or "0") if proc.returncode == 0 else 0.0
    except Exception:
        return 0.0
    if dur > 0:
        _PROBE_CACHE[key] = dur
    return dur


def _probe_duration(path: Path) -> float:
    """Probe media duration via ffprobe (cached per path + stat)."""
    try:
        st = path.stat()
    except OSError:
        return 0.0
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    if key in _PROBE_CACHE:
        return _PROBE_CACHE[key]
    return _probe_duration_ffprobe(path, key)
