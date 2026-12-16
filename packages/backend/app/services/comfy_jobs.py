"""Registry of in-flight ComfyUI prompts owned by blocking Studio endpoints.

Endpoints like /api/3d/generate and /api/integrations/upscale submit a
workflow and then block until it finishes, so they cannot return a prompt_id
up front for the frontend to poll. Services register the id here; the
frontend polls GET /api/integrations/comfyui/active-progress?kind=... which
resolves the oldest still-active registered prompt through the same queue /
history checks as the per-prompt progress endpoint.

A websocket watcher per prompt mirrors ComfyUI's per-node progress events
into the registry entry, so active-progress can report real step counts and
percentages, not just queue phases.

Entries are pruned by age and capped per kind, so services do not need to
unregister on every exit path.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

_MAX_AGE_S = 7200.0
_MAX_PER_KIND = 8

_jobs: dict[str, list[dict[str, Any]]] = {}
_tasks: set[asyncio.Task[None]] = set()


def register(kind: str, prompt_id: str) -> None:
    """Record a newly submitted ComfyUI prompt for `kind`."""
    cutoff = time.time() - _MAX_AGE_S
    bucket = [j for j in _jobs.get(kind, []) if j["started_at"] >= cutoff]
    bucket.append({"prompt_id": prompt_id, "started_at": time.time(), "progress": {}})
    _jobs[kind] = bucket[-_MAX_PER_KIND:]


def entries(kind: str) -> list[dict[str, Any]]:
    """Return live (non-expired) registrations for `kind`, oldest first."""
    cutoff = time.time() - _MAX_AGE_S
    bucket = [j for j in _jobs.get(kind, []) if j["started_at"] >= cutoff]
    _jobs[kind] = bucket
    return list(bucket)


def update(kind: str, prompt_id: str, **fields: Any) -> None:
    """Merge fields (e.g. progress) into a registered job entry."""
    for job in _jobs.get(kind, []):
        if job["prompt_id"] == prompt_id:
            job.update(fields)
            return


def progress_for(prompt_id: str) -> dict[str, Any] | None:
    """Return the mirrored ws progress for a prompt, whichever kind holds it.

    Per-prompt endpoints (image/video progress) know their prompt_id but not
    which registry kind it was filed under; the watcher mirrors real step
    counts into the entry, so this is the fallback when a caller's primary
    progress source has nothing.
    """
    for bucket in _jobs.values():
        for job in bucket:
            if job["prompt_id"] == prompt_id:
                prog = job.get("progress") or {}
                return dict(prog) if prog else None
    return None


def spawn_watcher(kind: str, prompt_id: str, comfyui_url: str) -> None:
    """Start a background task mirroring ComfyUI ws progress into the registry."""
    try:
        task = asyncio.get_running_loop().create_task(
            watch_prompt(kind, prompt_id, comfyui_url)
        )
    except RuntimeError:
        return  # no running loop; progress stays phase-level
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def watch_prompt(kind: str, prompt_id: str, comfyui_url: str) -> None:
    """Mirror ComfyUI's per-node progress events into the registry entry.

    Connects to ComfyUI's native /ws endpoint filtered by prompt_id and stores
    the latest {value, max, node} under the job's "progress" field. Exits when
    ComfyUI reports the prompt finished executing (node=None) or errored.
    """
    import aiohttp

    ws_base = comfyui_url.replace("https://", "wss://").replace("http://", "ws://")
    try:
        timeout = aiohttp.ClientTimeout(total=None, sock_read=120)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.ws_connect(
                f"{ws_base}/ws?prompt_id={prompt_id}", heartbeat=30
            ) as ws:
                async for msg in ws:
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    mtype = data.get("type")
                    payload = data.get("data") or {}
                    if mtype == "progress":
                        # Older ComfyUI builds omit prompt_id on progress msgs;
                        # the ws connection is already filtered by prompt_id.
                        if payload.get("prompt_id") in (None, prompt_id):
                            update(
                                kind,
                                prompt_id,
                                progress={
                                    "value": payload.get("value"),
                                    "max": payload.get("max"),
                                    "node": payload.get("node"),
                                },
                            )
                    elif mtype == "executing":
                        if (
                            payload.get("prompt_id") == prompt_id
                            and payload.get("node") is None
                        ):
                            return
                    elif mtype == "execution_error":
                        if payload.get("prompt_id") == prompt_id:
                            return
    except Exception as exc:  # ws drop, ComfyUI restart — phase polling still works
        logger.debug("comfy progress watcher for %s ended: %s", prompt_id, exc)
