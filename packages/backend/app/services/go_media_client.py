"""HTTP client for the go-media sidecar (:3848).

Two surfaces:

- ``process()`` -- the async job API (thumbnail/normalize/concat/
  extract_audio) with SSE progress. Currently unused by backend callers.
- ``run()`` -- the synchronous op API (probe/loudness/waveform/thumbnail)
  that ``ffmpeg_tools.py`` prefers over its own subprocess path. Every
  caller must keep a local fallback: this listener is optional infra.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..core.config import config

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient | None:
    global _client
    if _client is None:
        base = getattr(config, "go_media_url", "")
        if not base:
            return None
        _client = httpx.AsyncClient(
            base_url=base,
            timeout=httpx.Timeout(300.0, connect=3.0),
        )
    return _client


async def close() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def health() -> dict[str, Any] | None:
    client = _get_client()
    if client is None:
        return None
    try:
        resp = await client.get("/api/health")
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.debug("go-media health check failed: %s", exc)
        return None


async def process(
    *,
    input: str,
    output: str,
    operation: str = "thumbnail",
    start: str = "00:00:01.000",
    duration: str = "00:00:05.000",
    threshold: float | None = None,
    lufs: float | None = None,
    tp: float | None = None,
) -> dict[str, Any]:
    """Submit a media job to go-media.

    Args:
        input: Absolute input path.
        output: Absolute output path.
        operation: One of `thumbnail`, `concat`, `normalize`, `extract_audio`,
            `scene_detect`.
        start: Start timestamp for thumbnail/concat.
        duration: Duration for concat/normalize.
        threshold: scene_detect scdet threshold (0-100, default 10).
        lufs: normalize integrated-loudness target (default -16).
        tp: normalize true-peak ceiling dBTP (default -1.5).

    Returns:
        JSON response with `status` and `job_id`.
    """
    client = _get_client()
    if client is None:
        raise RuntimeError("go-media URL not configured")
    payload = {
        "input": input,
        "output": output,
        "operation": operation,
        "start": start,
        "duration": duration,
    }
    if threshold is not None:
        payload["threshold"] = threshold
    if lufs is not None:
        payload["lufs"] = lufs
    if tp is not None:
        payload["tp"] = tp
    resp = await client.post("/process", json=payload)
    resp.raise_for_status()
    return resp.json()


async def job_status(job_id: str) -> dict[str, Any] | None:
    """Poll a media job. Returns the job dict, or None when it is gone.

    go-media removes completed/failed jobs from its in-memory store, so a
    404 means the job finished (success or failure) -- callers confirm via
    the operation's output artifact.
    """
    client = _get_client()
    if client is None:
        raise RuntimeError("go-media URL not configured")
    try:
        resp = await client.get(f"/jobs/{job_id}")
    except Exception:
        return None
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        return None
    return resp.json()


async def scene_detect(
    input: str, output: str, threshold: float = 10.0
) -> dict[str, Any]:
    """Submit a scene-cut + silence detection job (writes JSON to output)."""
    return await process(
        input=input,
        output=output,
        operation="scene_detect",
        threshold=threshold,
    )


async def extract_audio(input: str, output: str) -> dict[str, Any]:
    """Extract WAV audio from a media file."""
    return await process(
        input=input,
        output=output,
        operation="extract_audio",
    )


async def generate_thumbnail(
    input: str, output: str, start: str = "00:00:01.000"
) -> dict[str, Any]:
    """Extract a JPEG thumbnail from a video file."""
    return await process(
        input=input,
        output=output,
        operation="thumbnail",
        start=start,
    )


async def concat_clip(
    input: str, output: str, start: str = "00:00:01.000", duration: str = "00:00:05.000"
) -> dict[str, Any]:
    """Cut a segment from a video file."""
    return await process(
        input=input,
        output=output,
        operation="concat",
        start=start,
        duration=duration,
    )


async def normalize_audio(
    input: str,
    output: str,
    duration: str = "00:00:05.000",
    lufs: float | None = None,
    tp: float | None = None,
) -> dict[str, Any]:
    """Normalize loudness of a media file (loudnorm I=<lufs>:TP=<tp>)."""
    return await process(
        input=input,
        output=output,
        operation="normalize",
        duration=duration,
        lufs=lufs,
        tp=tp,
    )


# ---------------------------------------------------------------------------
# Synchronous ops (POST /run) -- used by ffmpeg_tools.py
# ---------------------------------------------------------------------------

# Availability is probed lazily and cached briefly: a down sidecar must not
# add a connect-timeout to every ffmpeg call, and a recovered one must be
# picked up without a restart.
_AVAILABILITY_TTL = 30.0
_availability: dict[str, Any] = {"ok": False, "checked_at": 0.0}


async def media_available() -> bool:
    """True when go-media answers /api/health. Cached for _AVAILABILITY_TTL."""
    import time

    now = time.monotonic()
    if now - _availability["checked_at"] < _AVAILABILITY_TTL:
        return bool(_availability["ok"])
    ok = await health() is not None
    _availability["ok"] = ok
    _availability["checked_at"] = now
    return ok


async def run(
    operation: str,
    *,
    input: str,
    output: str | None = None,
    start: str | None = None,
    width: int | None = None,
    max_points: int | None = None,
) -> dict[str, Any]:
    """Run one synchronous media op on go-media.

    Operations: ``probe`` (ffprobe JSON on ``stdout``), ``loudness``
    (ebur128 stderr tail), ``waveform`` (``peaks``/``count``),
    ``thumbnail`` (writes ``output``).

    Raises on transport errors or a non-2xx response -- callers fall back to
    the in-process ffmpeg path.
    """
    client = _get_client()
    if client is None:
        raise RuntimeError("go-media URL not configured")
    payload: dict[str, Any] = {"operation": operation, "input": input}
    if output is not None:
        payload["output"] = output
    if start is not None:
        payload["start"] = start
    if width is not None:
        payload["width"] = width
    if max_points is not None:
        payload["max_points"] = max_points
    resp = await client.post("/run", json=payload)
    resp.raise_for_status()
    return resp.json()
