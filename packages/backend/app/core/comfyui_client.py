"""
Shared ComfyUI HTTP + path helpers.

Consolidation point for logic previously copy-pasted across:
- ``app/adapters/comfyui.py`` (adapter session, sanitize, history/queue/view)
- ``app/api/integrations_generation.py`` (per-request sessions, inline _safe_name,
  history/queue/view blocks in get_result/get_progress/get_preview/view_preview)
- ``app/services/comfyui_manager.py`` (legacy generate_video session + sanitize)
- ``app/services/upscale_service.py`` (reachable/object_info/prompt/history/view)

Using this module gives every ComfyUI caller:
- one shared ``aiohttp`` session for stateless routes (no per-request
  ``ClientSession()`` churn — see knowledge-library/technical/backend-debugging-guide.md
  section Adapter Connection Reuse),
- one filename/subfolder sanitizer (path-traversal safe),
- one history/queue/view implementation handling both ComfyUI queue shapes,
- one model-dir resolver (no more duplicated search_paths lists).
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import struct
import time
import uuid
from pathlib import Path
from typing import Any

import aiohttp

from . import http as _http
from .paths import sanitize_filename, sanitize_subfolder

__all__ = [
    "get_shared_session",
    "close_shared_session",
    "sanitize_filename",
    "sanitize_subfolder",
    "safe_join",
    "view_params",
    "extract_combo_options",
    "WorkflowRejectedError",
    "parse_workflow_rejection",
    "fetch_history",
    "fetch_queue",
    "find_queue_entry",
    "fetch_view_bytes",
    "submit_prompt",
    "upload_image",
    "upload_audio",
    "upload_video",
    "is_reachable",
    "fetch_object_info",
    "resolve_comfyui_dir",
    "resolve_models_dir",
    "resolve_comfyui_log_path",
    "fetch_comfyui_log_tail",
    "parse_preview_binary",
    "PreviewStreamCache",
    "ensure_preview_listener",
    "get_preview_frame",
    "get_preview_progress",
]

logger = logging.getLogger(__name__)

_SESSION_KEY = "comfyui"


class WorkflowRejectedError(RuntimeError):
    """ComfyUI refused the graph at ``POST /prompt``.

    Always deterministic: the prompt failed ComfyUI's own ``validate_inputs``
    (unknown node, missing/extra input, or a value outside a combo list), so
    retrying the identical graph can never succeed.

    Subclasses ``RuntimeError`` so existing ``except RuntimeError`` handlers keep
    working. The offending node is carried separately because ComfyUI's JSON
    body puts it under ``error.details`` and a truncated body dump tends to cut
    exactly that part off.
    """

    def __init__(
        self,
        status: int,
        message: str,
        node_id: str | None = None,
        node_type: str | None = None,
    ) -> None:
        self.status = status
        self.node_id = node_id
        self.node_type = node_type
        where = ""
        if node_id is not None:
            where = f" at node {node_id}" + (f" ({node_type})" if node_type else "")
        super().__init__(f"ComfyUI rejected workflow{where} ({status}): {message}")


def parse_workflow_rejection(status: int, body: str) -> WorkflowRejectedError:
    """Build a :class:`WorkflowRejectedError` from a ``/prompt`` error body.

    ComfyUI answers ``{"error": {"type": ..., "message": ...,
    "details": {"node_id": "7", "node_type": "UNETLoader", ...}}}``; the
    ``details`` block is what identifies the broken node, so it is preferred
    over the raw body.
    """
    message = body.strip()[:300] or "no detail returned"
    try:
        payload = json.loads(body)
    except (ValueError, TypeError):
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or message)
            details = error.get("details")
            if isinstance(details, dict):
                node_id = details.get("node_id")
                node_type = details.get("node_type")
                return WorkflowRejectedError(
                    status,
                    message,
                    node_id=str(node_id) if node_id is not None else None,
                    node_type=str(node_type) if node_type is not None else None,
                )
    return WorkflowRejectedError(status, message)


async def get_shared_session() -> aiohttp.ClientSession:
    """Module-level shared session for stateless ComfyUI API routes.

    Backed by the ``core.http`` registry (per-service tuning lives there).
    Adapters with their own lifecycle (``ComfyUIAdapter._get_session``) keep
    their instance session; this is for free functions / API routes that
    previously did ``async with aiohttp.ClientSession()`` per request.
    """
    return await _http.get_shared_session(_SESSION_KEY, **_http.session_defaults(_SESSION_KEY))


async def close_shared_session() -> None:
    """Close the shared session (app shutdown)."""
    await _http.close_shared_session(_SESSION_KEY)


def safe_join(base_dir: Path, filename: str) -> Path:
    """Join a sanitized filename onto ``base_dir`` with containment check."""
    from .paths import resolve_within

    return resolve_within(base_dir, sanitize_filename(filename))


def view_params(
    filename: str, subfolder: str | None = "", file_type: str = "output"
) -> dict[str, Any]:
    """Build ``/view`` query params with sanitized values."""
    params: dict[str, Any] = {"filename": sanitize_filename(filename), "type": file_type}
    safe_sub = sanitize_subfolder(subfolder)
    if safe_sub:
        params["subfolder"] = safe_sub
    return params


def extract_combo_options(node_info: dict[str, Any], input_name: str) -> list[str]:
    """Extract the option list for a COMBO widget from ``/object_info`` data.

    ComfyUI uses two shapes depending on node/version:
    - ``{input_name: [[opt, ...], {...}]}`` (e.g. CheckpointLoaderSimple)
    - ``{input_name: ["COMBO", {"options": [opt, ...], ...}]}``
      (e.g. AnimateDiff loaders — naive ``[0]`` indexing returns the
      string ``"COMBO"`` here, which once produced ``['C','O','M','B','O']``)

    Searches ``input.required`` then ``input.optional``. Returns ``[]`` when
    absent or malformed.
    """
    if not isinstance(node_info, dict):
        return []
    section = node_info.get("input", {}) if isinstance(node_info.get("input"), dict) else node_info
    for part in ("required", "optional"):
        group = section.get(part, {})
        if not isinstance(group, dict) or input_name not in group:
            continue
        spec = group[input_name]
        if not isinstance(spec, (list, tuple)) or not spec:
            continue
        first = spec[0]
        if isinstance(first, (list, tuple)):
            return [o for o in first if isinstance(o, str)]
        if isinstance(first, str) and len(spec) > 1 and isinstance(spec[1], dict):
            opts = spec[1].get("options", [])
            if isinstance(opts, list):
                return [o for o in opts if isinstance(o, str)]
    return []


async def fetch_history(
    base_url: str,
    prompt_id: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 10,
) -> dict[str, Any]:
    """GET ``/history/{prompt_id}``; returns ``{}`` on non-200.

    Bounded by ``asyncio.timeout(timeout)`` so a slow ComfyUI cannot hang
    the caller.
    """
    sess = session or await get_shared_session()
    async with (
        asyncio.timeout(timeout),
        sess.get(
            f"{base_url.rstrip('/')}/history/{prompt_id}",
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp,
    ):
        if resp.status == 200:
            return await resp.json()
        # Callers treat an absent entry as "still running", so a proxy error
        # (502/504) would otherwise look like a healthy queue forever.
        logger.warning(
            "ComfyUI /history/%s returned %s (not treating as failure)",
            prompt_id,
            resp.status,
        )
        return {}


async def fetch_queue(
    base_url: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 5,
) -> dict[str, Any]:
    """GET ``/queue``; returns ``{}`` on non-200.

    Bounded by ``asyncio.timeout(timeout)``."""
    sess = session or await get_shared_session()
    async with (
        asyncio.timeout(timeout),
        sess.get(
            f"{base_url.rstrip('/')}/queue",
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp,
    ):
        if resp.status == 200:
            return await resp.json()
        # An empty queue and an unreachable queue look identical downstream.
        logger.warning("ComfyUI /queue returned %s (reporting empty queue)", resp.status)
        return {}


def find_queue_entry(queue_data: dict[str, Any], prompt_id: str) -> dict[str, Any] | None:
    """Find a prompt in ComfyUI queue data, handling both shapes.

    - Current: ``{"queue_running": [[num, id, ...]], "queue_pending": [...]}``
    - Legacy:  ``{"running": [{task_id|id|prompt_id}], "queued": [...]}``
    """
    running = queue_data.get("queue_running", queue_data.get("running", []))
    pending = queue_data.get("queue_pending", queue_data.get("queued", []))
    for item in list(running) + list(pending):
        if isinstance(item, (list, tuple)) and len(item) > 1:
            if item[1] == prompt_id:
                return {"prompt_id": prompt_id, "queue_item": item}
        elif isinstance(item, dict):
            if (
                item.get("task_id") == prompt_id
                or item.get("id") == prompt_id
                or item.get("prompt_id") == prompt_id
            ):
                return item
    return None


async def fetch_view_bytes(
    base_url: str,
    filename: str,
    subfolder: str | None = "",
    file_type: str = "output",
    session: aiohttp.ClientSession | None = None,
    timeout: float = 60,
) -> bytes:
    """Download raw bytes from ComfyUI ``/view`` with sanitized params.

    Bounded by ``asyncio.timeout(timeout)``."""
    sess = session or await get_shared_session()
    async with (
        asyncio.timeout(timeout),
        sess.get(
            f"{base_url.rstrip('/')}/view",
            params=view_params(filename, subfolder, file_type),
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp,
    ):
        if resp.status != 200:
            raise RuntimeError(f"ComfyUI /view returned {resp.status}")
        return await resp.read()


async def submit_prompt(
    base_url: str,
    workflow: dict[str, Any],
    session: aiohttp.ClientSession | None = None,
    timeout: float = 15,
) -> str:
    """POST a workflow to ``/prompt``; returns ``prompt_id`` or raises.

    The whole call (connection + server processing) is bounded by
    ``asyncio.timeout(timeout)`` so a wedged ComfyUI worker cannot hang
    the caller indefinitely.
    """
    sess = session or await get_shared_session()
    payload = workflow if "prompt" in workflow else {"prompt": workflow}
    async with (
        asyncio.timeout(timeout),
        sess.post(
            f"{base_url.rstrip('/')}/prompt",
            json=payload,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp,
    ):
        if resp.status != 200:
            body = await resp.text()
            raise parse_workflow_rejection(resp.status, body)
        data = await resp.json()
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            raise RuntimeError("ComfyUI returned no prompt_id")
        return prompt_id


_IMAGE_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".avif": "image/avif",
}


def _image_content_type(filename: str) -> str:
    """Multipart content type to declare for an uploaded image.

    Derived from the filename extension so JPEG/WebP uploads are not
    declared as image/png (the historical hardcode in
    :func:`upload_image_bytes`). Unknown or missing extensions keep
    the historical image/png claim.
    """
    return _IMAGE_CONTENT_TYPES.get(Path(filename).suffix.lower(), "image/png")


async def upload_image(
    base_url: str,
    image_path: str | Path,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 30,
) -> dict[str, Any]:
    """Upload an image file to ComfyUI's ``/upload/image`` endpoint.

    Saves the file into ComfyUI's ``input/`` directory so that ``LoadImage``
    nodes can reference it by filename in workflows. Returns the ComfyUI
    upload response (typically ``{"name": "filename.png", ...}``).

    Bounded by ``asyncio.timeout(timeout)``."""
    path = Path(image_path)
    return await upload_image_bytes(
        base_url, path.read_bytes(), filename=path.name, session=session, timeout=timeout
    )


async def upload_image_bytes(
    base_url: str,
    data: bytes,
    *,
    filename: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 30,
) -> dict[str, Any]:
    """Upload in-memory image bytes to ComfyUI's ``/upload/image`` endpoint.

    The bytes sibling of :func:`upload_image` for callers that already
    hold the image in memory (multipart request bodies, prep-helper
    output) — avoids a temp-file round-trip. ``filename`` is sent as
    the multipart filename, which is how the stored input file is
    named. Returns the ComfyUI upload response. Bounded by
    ``asyncio.timeout(timeout)``."""
    sess = session or await get_shared_session()
    form = aiohttp.FormData()
    form.add_field(
        "image",
        data,
        filename=filename,
        content_type=_image_content_type(filename),
    )
    async with (
        asyncio.timeout(timeout),
        sess.post(
            f"{base_url.rstrip('/')}/upload/image",
            data=form,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp,
    ):
        if resp.status != 200:
            body = await resp.text()
            raise RuntimeError(f"ComfyUI /upload/image returned {resp.status}: {body[:200]}")
        return await resp.json()


async def _upload_media(
    base_url: str,
    file_path: str | Path,
    media_type: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    """Upload a media file (audio/video) to ComfyUI's input directory.

    ComfyUI's native HTTP API only supports ``/upload/image`` in v0.43.0.
    For audio/video, we write directly to ComfyUI's ``input/`` directory so
    that ``LoadAudio`` / ``LoadVideo`` nodes can reference the file by name.

    Returns the ComfyUI-style upload response (``{"name": filename, ...}``).
    """
    path = Path(file_path)
    models_dir = resolve_models_dir()
    if not models_dir:
        raise RuntimeError("ComfyUI models directory not found")
    input_dir = models_dir.parent / "input"
    input_dir.mkdir(parents=True, exist_ok=True)

    dest = input_dir / path.name
    # copy2 of a multi-GB video/audio file blocks for seconds -- keep it off
    # the event loop (this function is async but previously had no await).
    await asyncio.to_thread(shutil.copy2, path, dest)

    return {"name": path.name, "path": str(dest), "type": media_type}


async def upload_audio(
    base_url: str,
    audio_path: str | Path,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    """Upload an audio file to ComfyUI's ``/upload/audio`` endpoint.

    Use ``LoadAudio`` nodes in ComfyUI workflows to reference the uploaded
    file by filename.
    """
    return await _upload_media(base_url, audio_path, "audio", session, timeout)


async def upload_video(
    base_url: str,
    video_path: str | Path,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 120,
) -> dict[str, Any]:
    """Upload a video file to ComfyUI's ``/upload/video`` endpoint.

    Use ``LoadVideo`` nodes in ComfyUI workflows to reference the uploaded
    file by filename.
    """
    return await _upload_media(base_url, video_path, "video", session, timeout)


async def cancel_prompt(
    base_url: str,
    prompt_id: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 10,
) -> bool:
    """Delete a queued or running prompt from ComfyUI.

    Without this, abandoning a prompt leaks it into ComfyUI's FIFO queue: it
    keeps executing long after the caller has given up, and every abandoned
    prompt makes the next one start later. A client that times out and walks
    away therefore poisons the queue for everyone, including itself on retry.

    Bounded by ``asyncio.timeout(timeout)``.

    Returns True when the prompt was found and deleted. A prompt that already
    finished (or was never queued) is not an error - ComfyUI has no record of it
    and there is nothing left to cancel.
    """
    sess = session or await get_shared_session()
    url = f"{base_url.rstrip('/')}/queue"

    async with asyncio.timeout(timeout):
        found = await _prompt_in_queue(sess, url, prompt_id, timeout)
        if not found:
            return False

        try:
            async with sess.post(
                url,
                json={"delete": [prompt_id]},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as del_resp:
                return del_resp.status in (200, 204)
        except Exception:
            return False


async def _prompt_in_queue(
    sess: aiohttp.ClientSession,
    url: str,
    prompt_id: str,
    timeout: float,
) -> bool | None:
    """True/False whether prompt_id is queued; None when the lookup fails.

    Look the prompt up with GET. Do NOT use DELETE /queue: on this ComfyUI
    build that method returns 405 Method Not Allowed, and treating it as fatal
    made cancellation a silent no-op - verified live, the prompt stayed queued.
    """
    try:
        async with sess.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status != 200:
                return None
            body = await resp.json()
    except Exception:
        return None

    for key in ("queue_running", "queue_pending"):
        for entry in body.get(key, []) or []:
            # Entries are [queue_number, prompt_id, prompt, extra, outputs].
            if isinstance(entry, (list, tuple)) and len(entry) > 1 and entry[1] == prompt_id:
                return True
    return False


async def queue_depth(
    base_url: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 10,
) -> tuple[int, int]:
    """``(running, pending)`` prompt counts. Returns ``(-1, -1)`` if unreachable.

    Bounded by ``asyncio.timeout(timeout)``."""
    sess = session or await get_shared_session()
    try:
        async with (
            asyncio.timeout(timeout),
            sess.get(
                f"{base_url.rstrip('/')}/queue",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                return (-1, -1)
            body = await resp.json()
    except Exception:
        return (-1, -1)
    return (
        len(body.get("queue_running", []) or []),
        len(body.get("queue_pending", []) or []),
    )


async def interrupt_current(base_url: str, session: aiohttp.ClientSession | None = None) -> bool:
    """Ask ComfyUI to abort whatever it is executing right now.

    This is heavier than :func:`cancel_prompt` - it stops the running prompt,
    not just a queued one - so it is a last resort for a wedged worker, never a
    response to a single slow job.

    Bounded by ``asyncio.timeout(10)``."""
    sess = session or await get_shared_session()
    try:
        async with (
            asyncio.timeout(10),
            sess.post(
                f"{base_url.rstrip('/')}/interrupt",
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp,
        ):
            return resp.status in (200, 204)
    except Exception:
        return False


async def is_reachable(base_url: str, timeout: float = 3.0) -> bool:
    """Lightweight ``/system_stats`` probe.

    Bounded by ``asyncio.timeout(timeout)``."""
    try:
        sess = await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            sess.get(
                f"{base_url.rstrip('/')}/system_stats",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            return resp.status == 200
    except Exception:
        return False


async def fetch_object_info(
    base_url: str,
    node_class: str,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 5,
) -> dict[str, Any]:
    """GET ``/object_info/{node_class}``; returns ``{}`` on failure.

    Bounded by ``asyncio.timeout(timeout)``."""
    try:
        sess = session or await get_shared_session()
        async with (
            asyncio.timeout(timeout),
            sess.get(
                f"{base_url.rstrip('/')}/object_info/{node_class}",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status != 200:
                return {}
            return await resp.json()
    except Exception as e:
        logger.debug("object_info/%s failed: %s", node_class, e)
        return {}


def resolve_comfyui_dir() -> Path | None:
    """Locate the ComfyUI install dir (sibling of repo root or configured)."""
    from .paths import comfyui_dir

    cand = comfyui_dir()
    if cand.exists() and (cand / "main.py").exists():
        return cand
    # Fall back to any existing candidate dir even without main.py
    if cand.exists():
        return cand
    return None


def resolve_models_dir() -> Path | None:
    """Locate ``ComfyUI/models`` using the install dir or known paths."""
    from .paths import comfyui_models_dir

    models = comfyui_models_dir()
    return models if models.exists() else None


def resolve_comfyui_log_path() -> Path | None:
    """Return the best candidate for ComfyUI's ``comfyui.log`` path.

    Checks the standard install-root location first, then falls back to
    common alternative names/locations. Returns ``None`` when the file
    is absent so callers can skip log capture gracefully.
    """
    root = resolve_comfyui_dir()
    if root is None:
        return None
    candidates = [
        root / "comfyui.log",
        root / "logs" / "comfyui.log",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


async def fetch_comfyui_log_tail(base_url: str, max_lines: int = 200) -> str | None:
    """Best-effort tail of ComfyUI logs.

    Prefers the on-disk ``comfyui.log``; falls back to ``/system_stats``
    only as a last resort because it does not contain execution errors.
    Returns ``None`` when no log source is reachable.
    """
    # On-disk log wins because it contains node-level stack traces that
    # the HTTP API never surfaces.
    log_path = resolve_comfyui_log_path()
    if log_path is not None:
        try:
            text = log_path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            return "\n".join(lines[-max_lines:])
        except Exception as e:
            logger.warning("Could not read ComfyUI log %s: %s", log_path, e)
    # Fallback: ComfyUI does not expose a /log endpoint in stock builds.
    return None


# ---------------------------------------------------------------------------
# Live preview stream (websocket)
#
# ComfyUI broadcasts sampling progress and preview frames on its /ws socket
# when it runs with a preview method (the Studio launcher passes
# --preview-method auto). History — the source the preview endpoint used
# before T-PLT-160 — is only written after a prompt finishes, so the Image
# Generation page's "Live Preview" could never show a frame mid-run. The
# listener below keeps one socket open and caches the newest frame + step
# per prompt for the preview/progress endpoints to serve.
# ---------------------------------------------------------------------------

_PREVIEW_FRAME_TTL_SECONDS = 600.0


def parse_preview_binary(data: bytes) -> tuple[str, bytes, str | None] | None:
    """Parse one ComfyUI binary websocket message.

    Returns ``(content_type, image_bytes, prompt_id)`` or ``None`` when the
    message is not a preview frame this client can serve. Classic frames
    (event 1) are ``>II`` (event, image format) followed by the image bytes
    and carry no prompt id (``None`` — the caller attributes them to the
    executing prompt). Metadata frames (event 4) insert a ``>I`` length +
    JSON block naming the prompt between the image format and the bytes.
    Image format 1 is JPEG, 2 is PNG.
    """
    if len(data) < 8:
        return None
    event_type, image_format = struct.unpack(">II", data[:8])
    content_type = {1: "image/jpeg", 2: "image/png"}.get(image_format)
    if content_type is None:
        return None
    if event_type == 1:
        return content_type, data[8:], None
    if event_type == 4:
        if len(data) < 12:
            return None
        (meta_len,) = struct.unpack(">I", data[8:12])
        meta_end = 12 + meta_len
        if len(data) < meta_end:
            return None
        prompt_id = None
        try:
            meta = json.loads(data[12:meta_end])
            if isinstance(meta, dict) and meta.get("prompt_id"):
                prompt_id = str(meta["prompt_id"])
        except (ValueError, UnicodeDecodeError):
            pass
        return content_type, data[meta_end:], prompt_id
    return None


class PreviewStreamCache:
    """Newest preview frame + sampling step per prompt, fed by ws messages.

    Classic binary frames carry no prompt id, so they are attributed to the
    prompt the text stream most recently reported progress for — sound
    because ComfyUI executes one prompt at a time. Metadata frames name
    their prompt directly and always win.
    """

    def __init__(self, ttl_seconds: float = _PREVIEW_FRAME_TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._frames: dict[str, dict[str, Any]] = {}
        self._current_prompt_id: str | None = None

    def handle_text(self, payload: dict[str, Any]) -> None:
        msg_type = payload.get("type")
        data = payload.get("data")
        if not isinstance(data, dict):
            return
        prompt_id = data.get("prompt_id") or self._current_prompt_id
        if not prompt_id:
            return
        prompt_id = str(prompt_id)
        if msg_type == "progress":
            self._current_prompt_id = prompt_id
            entry = self._entry(prompt_id)
            entry["step"] = int(data.get("value") or 0)
            entry["total_steps"] = int(data.get("max") or 0)
            entry["updated_at"] = time.monotonic()
        elif msg_type == "execution_start":
            self._current_prompt_id = prompt_id
        elif msg_type == "executing" and data.get("node") is None:
            entry = self._entry(prompt_id)
            entry["done"] = True
            entry["updated_at"] = time.monotonic()
        elif msg_type == "execution_success":
            entry = self._entry(prompt_id)
            entry["done"] = True
            entry["updated_at"] = time.monotonic()

    def handle_binary(self, data: bytes) -> None:
        parsed = parse_preview_binary(data)
        if parsed is None:
            return
        content_type, image, prompt_id = parsed
        target = prompt_id or self._current_prompt_id
        if not target:
            return
        entry = self._entry(target)
        entry["image"] = image
        entry["content_type"] = content_type
        entry["seq"] = int(entry.get("seq") or 0) + 1
        entry["updated_at"] = time.monotonic()
        self._evict_stale()

    def _fresh(self, entry: dict[str, Any]) -> bool:
        """Entries older than the TTL must not be served.

        ``_evict_stale`` only runs when a binary frame arrives, so without
        this check ``get_frame`` could return an arbitrarily old frame for a
        prompt that never produced new previews.
        """
        updated = entry.get("updated_at")
        return updated is None or (time.monotonic() - float(updated)) <= self._ttl

    def get_frame(self, prompt_id: str) -> dict[str, Any] | None:
        entry = self._frames.get(prompt_id)
        if not entry or "image" not in entry or not self._fresh(entry):
            return None
        return entry

    def get_progress(self, prompt_id: str) -> tuple[int, int] | None:
        entry = self._frames.get(prompt_id)
        if not entry or not entry.get("total_steps") or not self._fresh(entry):
            return None
        return int(entry.get("step") or 0), int(entry["total_steps"])

    def _entry(self, prompt_id: str) -> dict[str, Any]:
        return self._frames.setdefault(prompt_id, {"seq": 0, "done": False})

    def _evict_stale(self) -> None:
        now = time.monotonic()
        stale = [
            pid
            for pid, entry in self._frames.items()
            if now - float(entry.get("updated_at") or now) > self._ttl
        ]
        for pid in stale:
            del self._frames[pid]


_preview_cache = PreviewStreamCache()
_preview_listener_task: asyncio.Task[None] | None = None
_preview_listener_base: str | None = None


def get_preview_frame(prompt_id: str) -> dict[str, Any] | None:
    """Newest cached live preview frame for a prompt, if one has arrived."""
    return _preview_cache.get_frame(prompt_id)


def get_preview_progress(prompt_id: str) -> tuple[int, int] | None:
    """Live (step, total_steps) for a prompt from the preview stream."""
    return _preview_cache.get_progress(prompt_id)


def ensure_preview_listener(base_url: str) -> None:
    """Start the ComfyUI preview websocket listener if it is not running.

    Fire-and-forget: safe to call on every generation submit. One listener
    serves all prompts (ComfyUI broadcasts every frame on the socket) and
    the loop reconnects on its own for the life of the backend process.
    """
    global _preview_listener_task, _preview_listener_base
    if _preview_listener_task is not None and not _preview_listener_task.done():
        if _preview_listener_base == base_url:
            return
        # base_url changed: the old loop would keep reconnecting to the
        # previous ComfyUI forever -- cancel it before starting the new one.
        _preview_listener_task.cancel()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _preview_listener_base = base_url
    _preview_listener_task = loop.create_task(_preview_listener_loop(base_url))


async def _preview_listener_loop(base_url: str) -> None:
    ws_base = base_url.rstrip("/")
    if ws_base.startswith("http://"):
        ws_base = "ws://" + ws_base[len("http://") :]
    elif ws_base.startswith("https://"):
        ws_base = "wss://" + ws_base[len("https://") :]
    url = f"{ws_base}/ws?clientId=studio-preview-{uuid.uuid4().hex[:12]}"
    while True:
        try:
            session = await get_shared_session()
            async with session.ws_connect(url, heartbeat=30) as ws:
                logger.info("ComfyUI preview listener connected: %s", url)
                async for msg in ws:
                    if await _handle_preview_ws_message(msg):
                        return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.debug("ComfyUI preview listener dropped; reconnecting", exc_info=True)
        await asyncio.sleep(2)


async def _handle_preview_ws_message(msg) -> bool:
    """Handle a single ComfyUI preview websocket message.

    Returns True if the connection should close (CancelledError).
    """
    if msg.type == aiohttp.WSMsgType.BINARY:
        _preview_cache.handle_binary(msg.data)
        return False
    if msg.type == aiohttp.WSMsgType.TEXT:
        try:
            payload = json.loads(msg.data)
        except ValueError:
            return False
        if isinstance(payload, dict):
            _preview_cache.handle_text(payload)
        return False
    return False
