"""Subject-tracked reframing for vertical / square crops.

Pipeline: scene boundaries from ``edit_analysis`` (falling back to uniform
windows) -> one midpoint frame per segment -> insightface ``buffalo_l`` face
detection -> a fixed-aspect crop window per segment -> a single ffmpeg pass
that trims, crops, scales and concats every segment and maps the source audio.

Framing is scene-level, not per-frame: each segment gets one crop position
(smoothed across segments), so faces that enter mid-scene are not followed.
That is the honest v1 -- dense per-frame tracking belongs in a dedicated CV
pass, not an ffmpeg filter graph.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Any

import cv2

from . import edit_analysis, ffmpeg_tools
from .video_import import ffmpeg_path

logger = logging.getLogger(__name__)

#: aspect label -> (target_w, target_h) crop ratio
ASPECTS: dict[str, tuple[int, int]] = {
    "vertical": (9, 16),
    "square": (1, 1),
    "widescreen": (16, 9),
    "portrait4x5": (4, 5),
}

#: Output long side in pixels; the crop window is scaled to this.
OUT_LONG_SIDE = 1920

#: Segments shorter than this are merged into the previous one (same dedup
#: rule the scene detector uses).
_MIN_SEGMENT_S = 0.5

#: Above this many segments the filter graph gets unwieldy; fall back to
#: uniform windows instead of per-scene cuts.
_MAX_SEGMENTS = 120

#: buffalo_l lives wherever insightface last downloaded it. The root we pass
#: must contain ``models/buffalo_l`` -- the LatentSync auxiliary dir on this
#: workstation satisfies that, as does a stock ``~/.insightface``.
_MODEL_ROOT_CANDIDATES = (
    Path.home() / ".insightface",
    Path(
        r"D:\Backup of Important Data for Windows 11 Upgrade"
        r"\LatentSync\checkpoints\auxiliary"
    ),
)

_face_app = None


def _get_face_app():
    """Lazily build the insightface app on CPU (ONNX CPUExecutionProvider)."""
    global _face_app
    if _face_app is not None:
        return _face_app
    try:
        from insightface.app import FaceAnalysis
    except ImportError:
        raise RuntimeError("insightface is not installed") from None

    root = None
    for candidate in _MODEL_ROOT_CANDIDATES:
        if (candidate / "models" / "buffalo_l").is_dir():
            root = str(candidate)
            break
    if root is None:
        root = str(_MODEL_ROOT_CANDIDATES[0])  # let insightface download there

    app = FaceAnalysis(name="buffalo_l", root=root, providers=["CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(320, 320))
    _face_app = app
    return app


def _probe_dimensions(path: Path) -> tuple[int, int]:
    """Source (width, height) via cv2 -- one open, no decode."""
    cap = cv2.VideoCapture(str(path))
    try:
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        cap.release()
    if w <= 0 or h <= 0:
        raise RuntimeError(f"cannot read video dimensions: {path.name}")
    return w, h


def _frame_at(cap: cv2.VideoCapture, t: float):
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000.0)
    ok, frame = cap.read()
    return frame if ok else None


def _face_center_x(app, frame) -> float | None:
    """X-center of the largest detected face, or None."""
    faces = app.get(frame)
    if not faces:
        return None
    best = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    x1, _, x2, _ = (float(v) for v in best.bbox)
    return (x1 + x2) / 2.0


def _crop_window(src_w: int, src_h: int, ratio: tuple[int, int]) -> tuple[int, int, int]:
    """Largest centered crop window matching ``ratio`` inside the source.

    Returns ``(crop_w, crop_h, max_x)`` -- height always spans the full frame.
    """
    tw, th = ratio
    crop_h = src_h
    crop_w = int(round(src_h * tw / th))
    if crop_w > src_w:
        crop_w = src_w
        crop_h = int(round(src_w * th / tw))
    return crop_w, crop_h, src_w - crop_w


def _uniform_segments(duration: float, step: float = 5.0) -> list[dict[str, float]]:
    segs = []
    t = 0.0
    while t < duration - _MIN_SEGMENT_S:
        end = min(t + step, duration)
        segs.append({"start": round(t, 3), "end": round(end, 3)})
        t = end
    return segs


async def plan_reframe(
    media_path: str | Path,
    *,
    aspect: str = "vertical",
    segment_step: float = 5.0,
) -> dict[str, Any]:
    """Compute per-segment crop windows for a subject-tracked reframe.

    Returns ``{src_w, src_h, out_w, out_h, segments, faces_found, cuts_source}``
    where each segment carries ``start``, ``end``, ``crop_x`` and ``faces``.
    Raises ``ValueError`` on a bad aspect or unreadable video.
    """
    if aspect not in ASPECTS:
        raise ValueError(f"unknown aspect '{aspect}' -- choose from {sorted(ASPECTS)}")
    path = Path(media_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))

    src_w, src_h = await asyncio.to_thread(_probe_dimensions, path)
    crop_w, crop_h, max_x = _crop_window(src_w, src_h, ASPECTS[aspect])
    scale = OUT_LONG_SIDE / max(crop_w, crop_h)
    out_w, out_h = round(crop_w * scale), round(crop_h * scale)

    probe = await ffmpeg_tools.probe_media(str(path))
    try:
        duration = float((probe or {}).get("format", {}).get("duration") or 0) or None
    except (TypeError, ValueError):
        duration = None
    if not duration:
        raise RuntimeError(f"cannot determine duration: {path.name}")

    # Scene boundaries give the natural cut points; uniform windows are the
    # fallback when detection is unavailable or produces too many segments.
    cuts_source = "uniform"
    analysis: dict[str, Any] | None = None
    segments: list[dict[str, float]] = []
    try:
        analysis = await edit_analysis.analyze_edit_points(path)
        scenes = [
            {
                "start": float(s["start"]),
                "end": float(s["end"] if s.get("end") is not None else duration),
            }
            for s in analysis.get("scenes") or []
        ]
        merged: list[dict[str, float]] = []
        for s in scenes:
            if merged and s["end"] - s["start"] < _MIN_SEGMENT_S:
                merged[-1]["end"] = s["end"]
            elif s["end"] - s["start"] >= _MIN_SEGMENT_S:
                merged.append(s)
        if merged and len(merged) <= _MAX_SEGMENTS:
            segments = merged
            cuts_source = analysis.get("source", "scenes")
    except Exception as exc:
        logger.info("scene analysis unavailable for reframe, using uniform windows: %s", exc)
    if not segments:
        segments = _uniform_segments(duration, segment_step)
    if not segments:
        raise RuntimeError(f"no usable segments for reframe: {path.name}")

    # One midpoint frame per segment -> face x -> smoothed crop position.
    app = await asyncio.to_thread(_get_face_app)
    cap = cv2.VideoCapture(str(path))
    prev_x = max_x / 2.0
    faces_found = 0
    try:
        for seg in segments:
            mid = (seg["start"] + seg["end"]) / 2.0
            frame = await asyncio.to_thread(_frame_at, cap, mid)
            cx = await asyncio.to_thread(_face_center_x, app, frame) if frame is not None else None
            if cx is not None:
                faces_found += 1
                target = min(max(cx - crop_w / 2.0, 0.0), float(max_x))
                prev_x = prev_x * 0.4 + target * 0.6
            seg["crop_x"] = int(round(prev_x))
            seg["faces"] = 1 if cx is not None else 0
    finally:
        cap.release()

    return {
        "src_w": src_w,
        "src_h": src_h,
        "crop_w": crop_w,
        "crop_h": crop_h,
        "out_w": out_w,
        "out_h": out_h,
        "aspect": aspect,
        "cuts_source": cuts_source,
        "segments": segments,
        "faces_found": faces_found,
        "segments_with_faces": sum(1 for s in segments if s.get("faces")),
    }


def _build_filter(plan: dict[str, Any]) -> str:
    """filter_complex: per-segment trim+crop+scale, then concat."""
    parts = []
    labels = []
    for i, seg in enumerate(plan["segments"]):
        parts.append(
            f"[0:v]trim=start={seg['start']}:end={seg['end']},"
            f"setpts=PTS-STARTPTS,"
            f"crop={plan['crop_w']}:{plan['crop_h']}:{seg['crop_x']}:0,"
            f"scale={plan['out_w']}:{plan['out_h']},setsar=1[v{i}]"
        )
        labels.append(f"[v{i}]")
    parts.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[cv]")
    return ";".join(parts) + ";[cv]format=yuv420p[vout]"


async def render_reframe(
    media_path: str | Path,
    plan: dict[str, Any],
    out_path: str | Path,
    *,
    crf: int = 20,
) -> Path:
    """Render the planned reframe to ``out_path`` in one ffmpeg pass."""
    src = Path(media_path)
    out = Path(out_path)
    binary = ffmpeg_path()
    if not binary:
        raise RuntimeError("ffmpeg is not on PATH")

    cmd = [
        binary,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-filter_complex",
        _build_filter(plan),
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-shortest",
        str(out),
    ]
    proc = await asyncio.to_thread(
        subprocess.run, cmd, capture_output=True, text=True, timeout=3600
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg reframe failed: {proc.stderr.strip()[:400]}")
    if not out.exists() or out.stat().st_size < 1024:
        raise RuntimeError("ffmpeg produced no output")
    return out
