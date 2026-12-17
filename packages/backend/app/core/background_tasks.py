"""
Background loops + supervised task manager.

Extracted from main.py (T-PLT-120): health broadcast, adapter health,
heavy-job tracking and SupervisedTaskManager. main.py's lifespan
registers these via _task_manager.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import time
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

from ..adapters.registry import adapter_registry
from ..core import comfyui_client as _cu
from ..core.event_bus import HealthEventData, event_bus
from ..core.logging_config import structured_logger
from ..core.paths import comfyui_output_dir
from ..diagnostics.health import health_monitor
from ..queue.manager import queue_manager

logger = logging.getLogger(__name__)

_heavy_job_running: bool = False
_health_broadcast_interval: float = 60.0  # Start with idle interval (60s)
_IDLE_HEALTH_INTERVAL: float = 60.0  # 60s during idle
_HEAVY_HEALTH_INTERVAL: float = 5.0  # 5s during heavy jobs

# VRAM watchdog intervals: frequent during active GPU workloads, sparse when idle.
_VRAM_WATCHDOG_IDLE_INTERVAL: float = 60.0  # 60s when no heavy job is running
_VRAM_WATCHDOG_HEAVY_INTERVAL: float = 10.0  # 10s during heavy GPU workloads

# Adapter health check intervals: sparse when idle, frequent during workloads.
_ADAPTER_HEALTH_IDLE_INTERVAL: float = 60.0  # 60s when no heavy job is running
_ADAPTER_HEALTH_HEAVY_INTERVAL: float = 5.0  # 5s during heavy GPU workloads

# Job types considered "heavy" (resource-intensive)
_HEAVY_JOB_TYPES: set = {
    "music_video",
    "music_video_preview",
    "narrative_video",
    "scene_render",
    "comfyui_workflow",
    "remotion_render",
    "visualizer",
    "storyboard_generation",
}


async def _check_heavy_job_running() -> bool:
    """Check if a heavy job is currently running."""
    running_job = queue_manager._running_job
    if running_job is None:
        return False
    job_type = running_job.job_type
    job_type_value = job_type.value if hasattr(job_type, "value") else str(job_type)
    return job_type_value in _HEAVY_JOB_TYPES


async def _on_job_update(job):
    """Callback for job updates to track heavy job status."""
    global _heavy_job_running, _health_broadcast_interval

    was_heavy = _heavy_job_running
    _heavy_job_running = await _check_heavy_job_running()

    # Adjust health broadcast interval based on heavy job status
    if _heavy_job_running:
        _health_broadcast_interval = _HEAVY_HEALTH_INTERVAL
    else:
        _health_broadcast_interval = _IDLE_HEALTH_INTERVAL

    if was_heavy != _heavy_job_running:
        logger.info(
            "Health broadcast interval changed",
            heavy_job_running=_heavy_job_running,
            interval=_health_broadcast_interval,
        )
        logger.info(
            "VRAM watchdog interval changed",
            heavy_job_running=_heavy_job_running,
            interval=_VRAM_WATCHDOG_HEAVY_INTERVAL
            if _heavy_job_running
            else _VRAM_WATCHDOG_IDLE_INTERVAL,
        )


async def health_broadcast_loop():
    """Background loop that broadcasts health status.
    Runs every 5s during heavy jobs, every 60s during idle.
    """
    consecutive_errors = 0
    max_backoff = 30  # Max seconds to wait between retries
    last_health_status: dict | None = None

    while True:
        try:
            # Get current interval (may change based on heavy job status)
            current_interval = _health_broadcast_interval

            health_status = await health_monitor.get_aggregate_health()
            # Guard against None return
            if health_status is None:
                logger.warning(
                    "health_monitor.get_aggregate_health() returned None, skipping broadcast"
                )
                await asyncio.sleep(current_interval)
                continue

            # Map internal adapter statuses to the API contract (healthy -> online)
            # on a COPY. get_aggregate_health returns the shared cached dict, so
            # mutating it in place would corrupt the cache: the /api/health endpoint
            # then reads the already-mapped "online" and re-maps it to "offline",
            # making healthy adapters flap to offline between broadcasts.
            broadcast_status = {
                **health_status,
                "adapters": {
                    name: {
                        **adapter,
                        "status": "online" if adapter.get("status") == "healthy" else "offline",
                    }
                    for name, adapter in health_status.get("adapters", {}).items()
                },
            }

            # During idle, only broadcast if health actually changed
            unchanged = (
                not _heavy_job_running
                and last_health_status is not None
                and {k: v for k, v in broadcast_status.items() if k != "timestamp"}
                == {k: v for k, v in last_health_status.items() if k != "timestamp"}
            )
            if unchanged:
                # Health unchanged during idle - skip broadcast
                await asyncio.sleep(current_interval)
                continue
            if not _heavy_job_running:
                last_health_status = broadcast_status

            # Broadcast via event bus (reaches SSE + WS + any other subscribers)
            await event_bus.emit_health_change(
                HealthEventData(
                    status=broadcast_status.get("status", "unknown"),
                    overall=broadcast_status.get("overall", "unknown"),
                    backend=broadcast_status.get("backend", "offline"),
                    adapters=broadcast_status.get("adapters", {}),
                )
            )

            consecutive_errors = 0  # Reset on success
            await asyncio.sleep(current_interval)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            consecutive_errors += 1
            backoff = min(2**consecutive_errors, max_backoff)
            structured_logger.error(
                "health.broadcast_error",
                consecutive_errors=consecutive_errors,
                error=str(e),
            )
            await asyncio.sleep(backoff)


async def adapter_health_loop():
    """Background loop that checks adapter health without blocking startup.

    Runs on a dynamic interval: every 5s during heavy GPU workloads, every
    60s when idle. Adapter health rarely changes when nothing is running, so
    polling every 30s while idle just generates repeated HTTP probes and log
    noise for offline services (e.g. Atomic Chat, Ollama).
    """
    while True:
        try:
            service_health = await adapter_registry.check_all_health()
            for name, status in service_health.items():
                structured_logger.info(
                    "adapter.health",
                    adapter=name,
                    healthy=status,
                )
        except Exception as e:
            structured_logger.warning("adapter.health_check_failed", error=str(e))
        current_interval = (
            _ADAPTER_HEALTH_HEAVY_INTERVAL if _heavy_job_running else _ADAPTER_HEALTH_IDLE_INTERVAL
        )
        await asyncio.sleep(current_interval)


_COMFYUI_IMAGE_SYNC_INTERVAL = 30.0
_COMFYUI_IMAGE_SYNC_SETTLE_SECONDS = 3.0
_COMFYUI_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
_COMFYUI_IMAGE_PREFIX = "NativeMediaAI_"

# ComfyUI output sync intervals: frequent when ComfyUI is online/active,
# sparse when offline or idle.
_COMFYUI_OUTPUT_ONLINE_INTERVAL: float = 10.0  # 10s when ComfyUI is healthy
_COMFYUI_OUTPUT_OFFLINE_INTERVAL: float = 60.0  # 60s when ComfyUI is offline


def _copy_sidecar_for_image(src: Path, dest_dir: Path) -> bool:
    """Copy a generated image's JSON sidecar next to its library copy.

    The completion watcher writes ``<image>.json`` (carrying the generation
    model) next to the image in ComfyUI's output dir, and the Media Library
    reads model attribution from the sidecar beside the file in
    ``output/images``. Copying the image without its sidecar loses the
    attribution (T-PLT-202). Returns True when a sidecar was copied.
    """
    sidecar = src.with_suffix(".json")
    if not sidecar.is_file():
        return False
    dest = dest_dir / sidecar.name
    try:
        if dest.exists() and dest.stat().st_size == sidecar.stat().st_size:
            return False
        shutil.copy2(sidecar, dest)
        return True
    except OSError:
        return False


async def comfyui_output_sync_loop():
    """Copy ``NativeMediaAI_*`` images written directly into ComfyUI's output
    dir into ``output/images`` so they appear in the Media Library.

    The app's own generation path already persists results there; this covers
    prompts submitted straight to ComfyUI (its web UI or ``/prompt`` API),
    which otherwise stay invisible to the outputs scanner by design.
    """
    from .config import PROJECT_ROOT
    from .media import trashed_paths
    from .paths import comfyui_output_dir

    dest_dir = PROJECT_ROOT / "output" / "images"
    while True:
        try:
            src_dir = comfyui_output_dir()
            if src_dir.exists():
                # Trashed items stay trashed (T-PLT-175): without this skip
                # the sync would copy a deleted generated image straight
                # back into the library on the next pass.
                try:
                    trashed = trashed_paths()
                except Exception:
                    trashed = set()
                dest_dir.mkdir(parents=True, exist_ok=True)
                now = time.time()
                for src in src_dir.rglob("*"):
                    if not src.is_file() or src.suffix.lower() not in _COMFYUI_IMAGE_EXTENSIONS:
                        continue
                    if not src.name.startswith(_COMFYUI_IMAGE_PREFIX):
                        continue
                    if f"images/{src.name}" in trashed:
                        continue
                    # Skip files still being written.
                    if now - src.stat().st_mtime < _COMFYUI_IMAGE_SYNC_SETTLE_SECONDS:
                        continue
                    dest = dest_dir / src.name
                    try:
                        if dest.exists() and dest.stat().st_size == src.stat().st_size:
                            # The image is already synced, but its sidecar
                            # is written by the completion watcher and can
                            # land after this copy -- keep offering it so
                            # the attribution is not lost (T-PLT-202).
                            _copy_sidecar_for_image(src, dest_dir)
                            continue
                        await asyncio.to_thread(shutil.copy2, src, dest)
                        _copy_sidecar_for_image(src, dest_dir)
                        structured_logger.info("comfyui.output_synced", file=src.name)
                    except OSError as e:
                        structured_logger.warning(
                            "comfyui.output_sync_failed", file=src.name, error=str(e)
                        )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            structured_logger.error("comfyui.output_sync_error", error=str(e))
        # Dynamic interval: poll frequently when ComfyUI is online (images
        # may be landing at any time), sparsely when offline (nothing new
        # will appear until it comes back).
        comfyui_adapter = adapter_registry.get_adapter("comfyui")
        comfyui_online = (
            comfyui_adapter is not None and comfyui_adapter.get_status().value == "healthy"
        )
        current_interval = (
            _COMFYUI_OUTPUT_ONLINE_INTERVAL if comfyui_online else _COMFYUI_OUTPUT_OFFLINE_INTERVAL
        )
        await asyncio.sleep(current_interval)


# Supervised background task manager
class SupervisedTaskManager:
    """Manages background tasks with automatic restart on failure."""

    def __init__(self):
        self._tasks: dict[str, asyncio.Task] = {}
        self._task_configs: dict[str, dict] = {}
        self._supervisor_task: asyncio.Task | None = None
        self._running = False

    def add_task(
        self,
        name: str,
        coro_factory: callable,
        *,
        restart_on_failure: bool = True,
        restart_delay: float = 5.0,
        max_restarts: int | None = None,
    ):
        """Register a task for supervised execution.

        Args:
            name: Unique task name
            coro_factory: Factory function that returns a new coroutine
            restart_on_failure: Whether to restart on failure
            restart_delay: Delay before restart (seconds)
            max_restarts: Max restarts (None or -1 = infinite, 0 = no restarts)
        """
        self._task_configs[name] = {
            "coro_factory": coro_factory,
            "restart_on_failure": restart_on_failure,
            "restart_delay": restart_delay,
            "max_restarts": max_restarts,
            "restart_count": 0,
        }

    async def start_all(self):
        """Start all registered tasks and the supervisor."""
        self._running = True

        for _name, _config in self._task_configs.items():
            self._tasks[_name] = asyncio.create_task(self._run_supervised(_name, _config))
            logger.info(f"Supervised task started: {_name}")

        # Start supervisor
        self._supervisor_task = asyncio.create_task(self._supervisor_loop())
        logger.info("Task supervisor started")

    async def _run_supervised(self, name: str, config: dict):
        """Run a task with supervision."""
        coro_factory = config["coro_factory"]
        restart_on_failure = config["restart_on_failure"]
        restart_delay = config["restart_delay"]
        max_restarts = config["max_restarts"]
        restart_count = config["restart_count"]

        # Treat -1 as infinite (same as None) for backwards compatibility
        infinite_restarts = max_restarts is None or max_restarts == -1

        while self._running:
            try:
                coro = coro_factory()
                await coro
                # Task completed normally - don't restart
                logger.info(f"Task {name} completed normally")
                break

            except asyncio.CancelledError:
                logger.info(f"Task {name} cancelled")
                break
            except Exception as e:
                structured_logger.error(
                    "task.crashed", task=name, error=str(e), restart_count=restart_count
                )

                if not restart_on_failure:
                    logger.error(f"Task {name} not configured for restart, stopping")
                    break

                if not infinite_restarts and restart_count >= max_restarts:
                    logger.error(f"Task {name} exceeded max restarts ({max_restarts})")
                    break

                restart_count += 1
                config["restart_count"] = restart_count
                logger.info(f"Restarting task {name} in {restart_delay}s (attempt {restart_count})")
                await asyncio.sleep(restart_delay)

    async def _supervisor_loop(self):
        """Monitor all tasks and log their status."""
        while self._running:
            try:
                for name, task in list(self._tasks.items()):
                    if task.done():
                        if not self._running:
                            continue
                        try:
                            exc = task.exception()
                            if exc and not isinstance(exc, asyncio.CancelledError):
                                config = self._task_configs.get(name, {})
                                if config.get("restart_on_failure", True):
                                    logger.warning(
                                        f"Task {name} finished unexpectedly, will be restarted by supervisor"
                                    )
                                    # Task will be restarted by its own loop
                        except asyncio.CancelledError:
                            pass
                await asyncio.sleep(10)  # Check every 10 seconds
            except asyncio.CancelledError:
                break
            except Exception as e:
                structured_logger.error("supervisor.error", error=str(e))
                await asyncio.sleep(10)

    async def stop_all(self):
        """Stop all tasks and the supervisor."""
        self._running = False

        # Cancel supervisor
        if self._supervisor_task:
            self._supervisor_task.cancel()
            try:
                await self._supervisor_task
            except asyncio.CancelledError:
                pass

        # Cancel all tasks
        for _name, task in self._tasks.items():
            if not task.done():
                task.cancel()

        # Wait for all tasks to finish
        for _name, task in self._tasks.items():
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                structured_logger.warning("task.shutdown_error", task=_name, error=str(e))

        self._tasks.clear()
        logger.info("All supervised tasks stopped")


# Global supervised task manager
_task_manager = SupervisedTaskManager()


# ---------------------------------------------------------------------------
# ComfyUI image sidecar writing
# ---------------------------------------------------------------------------

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _extract_model_from_workflow(prompt_data: dict) -> str | None:
    """Extract the generation model name from a ComfyUI workflow's stored prompt.

    Looks at ``CheckpointLoaderSimple`` (``ckpt_name``), ``UNETLoader`` and
    ``UnetLoaderGGUF`` (``unet_name``) node inputs, in that order. Returns the
    first match or ``None``.
    """
    if not isinstance(prompt_data, dict):
        return None
    for _node_id, node in prompt_data.items():
        if not isinstance(node, dict):
            continue
        class_type = node.get("class_type", "")
        inputs = node.get("inputs", {})
        if not isinstance(inputs, dict):
            continue
        if class_type == "CheckpointLoaderSimple":
            ckpt = inputs.get("ckpt_name")
            if ckpt:
                return str(ckpt)
        if class_type in ("UNETLoader", "UnetLoaderGGUF"):
            unet = inputs.get("unet_name")
            if unet:
                return str(unet)
    return None


def _is_image_output(output: dict) -> bool:
    """True if a ComfyUI history output entry carries image data."""
    return isinstance(output, dict) and "images" in output


def _write_comfyui_image_sidecars(prompt_id: str, base_url: str) -> list[str]:
    """Write sidecar JSON files for a completed ComfyUI image generation.

    Fetches ComfyUI history for ``prompt_id``, extracts the generation model
    name from the stored workflow and the output image filenames from history
    outputs, then writes a ``<image>.json`` sidecar next to each output image
    in ComfyUI's output directory.

    Returns the list of sidecar paths that were written.
    """
    import urllib.error
    import urllib.request

    written: list[str] = []
    comfy_out = comfyui_output_dir()
    if not comfy_out or not comfy_out.exists():
        return written

    try:
        with urllib.request.urlopen(f"{base_url}/history/{prompt_id}", timeout=10) as resp:
            history = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
        return written

    entry = history.get(prompt_id) if isinstance(history, dict) else None
    if not isinstance(entry, dict):
        return written

    prompt_data = entry.get("prompt", {})
    model_name = _extract_model_from_workflow(prompt_data)

    outputs = entry.get("outputs", {}) or {}
    for _node_id, output in outputs.items():
        if not _is_image_output(output):
            continue
        images = output.get("images", [])
        if not isinstance(images, list):
            continue
        for img in images:
            if not isinstance(img, dict):
                continue
            filename = img.get("filename")
            if not filename:
                continue
            # ComfyUI output images live in comfyui_output_dir/ (or subdirs).
            # Search for the file there.
            image_path = None
            for candidate in comfy_out.rglob(filename):
                if candidate.is_file() and candidate.suffix.lower() in _IMAGE_EXTS:
                    image_path = candidate
                    break
            if image_path is None:
                continue
            sidecar_path = image_path.with_suffix(".json")
            if sidecar_path.exists():
                continue  # Don't clobber an existing sidecar
            sidecar_data = {
                "prompt_id": prompt_id,
                "model": model_name or "default",
                "source": "comfyui",
                "generation_time": datetime.now().isoformat(),
                "seed": img.get("seed"),
                "subfolder": img.get("subfolder", ""),
                "type": img.get("type", "output"),
            }
            try:
                with open(sidecar_path, "w", encoding="utf-8") as f:
                    json.dump(sidecar_data, f, indent=2)
                written.append(str(sidecar_path))
                logger.info(
                    "ComfyUI image sidecar written",
                    prompt_id=prompt_id,
                    image=filename,
                    model=model_name,
                )
            except OSError as exc:
                logger.warning(
                    "Failed to write ComfyUI sidecar for %s: %s",
                    image_path,
                    exc,
                )
    return written


async def comfyui_completion_watcher() -> None:
    """Periodically scan active 3D prompt_ids for terminal state.

    When ComfyUI history shows a prompt as finished (or the prompt has
    vanished from both queue and history), calls ``vram_manager.end_3d_generation``
    exactly once so Ollama stays offloaded for the render's whole duration
    and is reloaded only after the terminal state.

    Idempotent: ``end_3d_generation`` guards against double calls, so the
    watcher and T-PLT-169's cancel path can safely share it.

    Thread-safe: ``_active_3d_prompts`` is guarded by its lock because it is
    accessed from both request handlers and this watcher coroutine.
    """
    from ..api.integrations_comfyui import (
        _active_3d_prompts,
        _active_3d_prompts_lock,
    )
    from ..core.comfyui_client import fetch_history, fetch_queue
    from ..services.vram_manager import vram_manager

    logger.info("ComfyUI completion watcher started")
    _recovered = False
    while True:
        try:
            await asyncio.sleep(5)

            base_url = None
            try:
                from ..core.config import config as _cfg

                base_url = _cfg.comfyui_url
            except Exception:
                pass
            if not base_url:
                continue

            if not _recovered:
                # Startup recovery: re-register any prompts still running in
                # ComfyUI's queue after a backend restart, so the watcher can
                # track them to completion. If none are running, residents
                # stay offloaded until the next submission cycle.
                try:
                    queue_data = await fetch_queue(base_url, timeout=5)
                    running = queue_data.get("queue_running", queue_data.get("running", []))
                    recovered_ids: list[str] = []
                    for item in running:
                        item_id = None
                        if isinstance(item, list) and len(item) > 1:
                            item_id = item[1]
                        elif isinstance(item, dict):
                            item_id = item.get("id") or item.get("prompt_id") or item.get("task_id")
                        if item_id:
                            recovered_ids.append(item_id)
                    if recovered_ids:
                        async with _active_3d_prompts_lock:
                            for item_id in recovered_ids:
                                if item_id not in _active_3d_prompts:
                                    _active_3d_prompts.add(item_id)
                                    logger.info(
                                        "Startup recovery: re-registered running prompt",
                                        prompt_id=item_id,
                                    )
                    async with _active_3d_prompts_lock:
                        if not _active_3d_prompts:
                            logger.info(
                                "Startup recovery: no running 3D prompts; "
                                "residents stay offloaded until next submission"
                            )
                except Exception as exc:
                    logger.warning("Startup recovery queue check failed: %s", exc)
                _recovered = True
                continue

            async with _active_3d_prompts_lock:
                active_ids = list(_active_3d_prompts)
            if not active_ids:
                continue

            for prompt_id in active_ids:
                try:
                    # Check queue first - if still running or pending, keep watching
                    queue_data = await fetch_queue(base_url, timeout=5)
                    in_queue = _cu.find_queue_entry(queue_data, prompt_id) is not None

                    # Check history - if present, terminal
                    history = await fetch_history(base_url, prompt_id, timeout=5)
                    in_history = bool(history)

                    if in_queue:
                        continue  # Still running or queued

                    if in_history:
                        # Terminal state in history
                        await vram_manager.end_3d_generation()
                        # Write sidecar metadata for image outputs so they
                        # are model-attributed in the media library.
                        if base_url:
                            try:
                                await asyncio.to_thread(
                                    _write_comfyui_image_sidecars, prompt_id, base_url
                                )
                            except Exception as exc:  # noqa: BLE001
                                logger.warning(
                                    "ComfyUI sidecar write failed for %s: %s",
                                    prompt_id,
                                    exc,
                                )
                        async with _active_3d_prompts_lock:
                            _active_3d_prompts.discard(prompt_id)
                        logger.info(
                            "3D generation complete via watcher",
                            prompt_id=prompt_id,
                        )
                        continue

                    # Not in queue and not in history - vanished, treat as terminal
                    await vram_manager.end_3d_generation()
                    async with _active_3d_prompts_lock:
                        _active_3d_prompts.discard(prompt_id)
                    logger.warning(
                        "3D prompt vanished from queue and history, treating as terminal",
                        prompt_id=prompt_id,
                    )
                except Exception as exc:
                    logger.warning("Watcher error for prompt %s: %s", prompt_id, exc)
        except asyncio.CancelledError:
            logger.info("ComfyUI completion watcher cancelled")
            break
        except Exception as exc:
            structured_logger.error("watcher.crashed", error=str(exc))
            await asyncio.sleep(5)


async def vram_watchdog() -> None:
    """Periodically scan VRAM pressure and take preventive action.

    Runs ``vram_manager.check_and_prevent_oom()`` on a dynamic interval:
    every 10 seconds while a heavy GPU workload is running, every 60 seconds
    when idle. This avoids hammering Ollama / Atomic Chat with resident-model
    fetches (and logging repeated failures) when nothing is using the GPU.

    This is the between-workloads safety net that check_and_prevent_oom()
    provides when no begin_*/end_* cycle is running to call it.
    """
    from ..services.vram_manager import vram_manager

    logger.info("VRAM watchdog started")
    while True:
        try:
            # Dynamic interval: frequent during GPU workloads, sparse when idle
            current_interval = (
                _VRAM_WATCHDOG_HEAVY_INTERVAL
                if _heavy_job_running
                else _VRAM_WATCHDOG_IDLE_INTERVAL
            )
            await asyncio.sleep(current_interval)
            result = await vram_manager.check_and_prevent_oom()
            if result is not None:
                action = result.get("action", "unknown")
                percent = result.get("vram_percent", 0)
                logger.warning(
                    "VRAM watchdog: %s at %.1f%% VRAM",
                    action,
                    percent,
                )
        except asyncio.CancelledError:
            logger.info("VRAM watchdog cancelled")
            break
        except Exception as exc:
            structured_logger.error("watchdog.crashed", error=str(exc))
            await asyncio.sleep(5)


async def _cancel_background_tasks():
    """Cancel all background tasks and wait for completion."""
    await _task_manager.stop_all()
