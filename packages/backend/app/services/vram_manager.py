"""
VRAM Manager - GPU Memory Orchestration Service

Manages GPU memory by coordinating between Ollama (LLM inference) and ComfyUI (3D generation).
Prevents OOM errors by offloading Ollama models when ComfyUI needs VRAM for rendering.

Strategy:
- Ollama models stay loaded for fast inference
- When 3D generation starts, Ollama models are offloaded to CPU
- When 3D generation completes, Ollama models are reloaded to GPU
- VRAM threshold checks prevent OOM by triggering early offload
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from .vram_adapters import (
    _comfyui_is_idle,
    _comfyui_is_idle_sync,
    _comfyui_queue_depth_sync,
    _load_model_for_backend,
    _reload_ollama_models,
    _reload_ollama_models_sync,
    _unload_atomic_chat_models,
    _unload_comfyui_models,
    _unload_comfyui_models_sync,
    _unload_ollama_models,
)
from .vram_config import (
    KV_CACHE_DEFAULT_QUANT,
    KV_CACHE_HEADROOM_MB,
    KV_CACHE_MODEL_SPECS,
    MAX_SYSTEM_RAM_PERCENT,
    MIN_SYSTEM_RAM_FOR_OFFLOAD,
    MIN_VRAM_FOR_3D,
    MIN_VRAM_FOR_AUDIO,
    MIN_VRAM_FOR_LIPSYNC,
    MIN_VRAM_FOR_MUSIC,
    MIN_VRAM_FOR_VOICE,
    VRAM_AVAILABLE,
    VRAM_CRITICAL,
    VRAM_POLL_INTERVAL,
    VRAM_WAIT_TIMEOUT,
    VRAM_WARNING,
)
from .vram_monitor import (
    _fetch_atomic_chat_resident_models,
    _fetch_resident_models,
)
from .vram_monitor import (
    get_vram_status as _monitor_get_vram_status,
)
from .vram_providers import (
    _resolve_atomic_chat_model,
    _resolve_last_model,
    _resolve_ollama_model,
    set_last_atomic_chat_model_provider,
    set_last_model_provider,
)
from .vram_types import GPUState, GPUWorkload

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

logger = logging.getLogger(__name__)


def _sanitize_model_name(model_name: str, default_model: str) -> str:
    """Sanitize a model name before loading.

    Never infinite-pin a non-default llama model as the resident model;
    fall back to ``default_model`` instead. Returns the sanitized name.
    """
    if "llama" in model_name.lower() and model_name != default_model:
        logger.info(
            "VRAM Manager: Substituting non-default llama model %s with default %s",
            model_name,
            default_model,
        )
        return default_model
    return model_name


class VRAMManager:
    """
    Manages GPU VRAM allocation between competing workloads.
    Coordinates Ollama and ComfyUI to prevent OOM errors by:
    1. Monitoring VRAM usage in real-time
    2. Offloading Ollama models when 3D rendering starts
    3. Reloading Ollama models when rendering completes
    """

    _atomic_chat_loaded: bool = False

    def __init__(self):
        self._current_workload: GPUWorkload = GPUWorkload.IDLE
        # Ollama is optional — start with _ollama_loaded=False. It will be set
        # to True only after sync_resident_state() confirms a model is actually
        # resident via /api/ps. The app works fine without Ollama running.
        self._ollama_loaded: bool = False
        self._ollama_model_name: str | None = None
        self._atomic_chat_loaded: bool = False
        self._atomic_chat_model_name: str | None = None
        self._comfyui_busy: bool = False
        # Whether ComfyUI is believed to hold loaded models on the GPU. Tracked
        # separately from `_comfyui_busy`, which means "a prompt is running" --
        # ComfyUI is idle-but-resident most of the time and still holds ~5 GB.
        self._comfyui_models_loaded: bool = True
        self._music_gen_running: bool = False
        self._audio_analysis_running: bool = False
        self._lipsync_running: bool = False
        self._voice_synthesis_running: bool = False
        self._lock = asyncio.Lock()
        self._nvml_available = False
        self._gpustat_available = False
        # Optional async callable returning queued jobs, injected at startup so
        # VRAM accounting does not import `queue` (which would re-create the
        # cycle documented in `_queued_reservation_mb`). None means "no queue
        # view available", which under-counts and warns early rather than
        # over-committing.
        self._queue_provider: Callable[[], Awaitable[list[Any]]] | None = None
        # GPU work lane: a single asyncio.Lock every VRAM-heavy entry point
        # must hold while it runs. The job queue is already serial, but
        # user-facing endpoints (stem separation, 3D gen, music gen,
        # transcription, vision) call services directly and would otherwise
        # overlap a running queue job and OOM the 8 GB card. Acquired at the
        # entry boundary only - never inside a service - so queued handlers
        # and inline endpoints share one exclusion domain. See D71.
        self._work_lane = asyncio.Lock()
        self._work_lane_holder: str | None = None
        self._work_lane_waiters: int = 0
        self._init_thresholds()

    async def sync_resident_state(self) -> None:
        """Reconcile _ollama_loaded / _atomic_chat_loaded with /api/ps reality.

        Call before any load/unload decision so the manager never assumes a
        model is resident when it isn't (or vice versa).  On an 8 GB card a
        wrong assumption means a ~10.8 GB OOM (gemma4 ~6 GB + qwen3.5 ~4.8 GB).
        """
        try:
            # Residents are per-backend: Ollama's /api/ps sees only Ollama
            # models, Atomic Chat's /v1/models sees only its own llama-server
            # session. Name-prefix classification cannot tell them apart --
            # both backends can serve a qwen3.5 family model.
            ollama_resident, atomic_resident = await asyncio.gather(
                _fetch_resident_models(),
                _fetch_atomic_chat_resident_models(),
            )
            self._ollama_loaded = bool(ollama_resident)
            self._ollama_model_name = ollama_resident[0] if ollama_resident else None
            self._atomic_chat_loaded = bool(atomic_resident)
            self._atomic_chat_model_name = (
                atomic_resident[0] if atomic_resident else None
            )
        except Exception as exc:
            logger.warning("VRAM resident state sync failed: %s", exc)
            # Leave flags unchanged on failure - safer than assuming wrong state

    def set_queue_provider(self, provider: Callable[[], Awaitable[list[Any]]] | None) -> None:
        """Register the source of queued jobs for VRAM reservation accounting.

        Wired once in `main.py`, the composition root. Tests can inject a stub
        without constructing a real queue.
        """
        self._queue_provider = provider

    async def _queued_jobs(self) -> list[Any]:
        if self._queue_provider is None:
            return []
        return await self._queue_provider()

    def _init_thresholds(self) -> None:
        # Thresholds and per-workload budgets for the GTX 1070 Ti (8GB VRAM).
        # Constants live in vram_config.py; instance attributes mirror them so
        # tests can override (test_timing_and_resource_protocols).
        self.thresholds = {
            "vram_warning": VRAM_WARNING,  # Start considering offload
            "vram_critical": VRAM_CRITICAL,  # Must offload immediately
            "vram_available": VRAM_AVAILABLE,  # Safe to reload Ollama
        }

        self.MIN_VRAM_FOR_3D = MIN_VRAM_FOR_3D  # 4GB for Hunyuan3D-2mini
        self.MIN_VRAM_FOR_MUSIC = MIN_VRAM_FOR_MUSIC  # ACE-Step needs 6 GB
        self.MIN_VRAM_FOR_AUDIO = MIN_VRAM_FOR_AUDIO  # CUDA audio spectral pass
        self.MIN_VRAM_FOR_LIPSYNC = MIN_VRAM_FOR_LIPSYNC  # MuseTalk v1.5 D42
        self.MIN_VRAM_FOR_VOICE = MIN_VRAM_FOR_VOICE  # F5-TTS v1 Base fp32

        # Safety margins for system stability
        self.MIN_SYSTEM_RAM_FOR_OFFLOAD = MIN_SYSTEM_RAM_FOR_OFFLOAD
        self.MAX_SYSTEM_RAM_PERCENT = MAX_SYSTEM_RAM_PERCENT
        # Wait up to this long for VRAM to free up naturally
        self.VRAM_WAIT_TIMEOUT = VRAM_WAIT_TIMEOUT  # 2 minutes
        # Poll interval when waiting
        self.VRAM_POLL_INTERVAL = VRAM_POLL_INTERVAL  # 5 seconds
        self._init_gpu_monitoring()

    def _init_gpu_monitoring(self):
        """Initialize GPU monitoring libraries."""
        try:
            import gpustat  # noqa: F401  # availability probe, not used directly

            self._gpustat_available = True
            logger.info("VRAM Manager: GPU monitoring enabled via gpustat")
        except ImportError:
            self._gpustat_available = False

        try:
            import pynvml

            pynvml.nvmlInit()
            self._nvml_available = True
            if not self._gpustat_available:
                logger.info("VRAM Manager: GPU monitoring enabled via pynvml")
        except Exception as e:
            self._nvml_available = False
            if not getattr(self, "_gpustat_available", False):
                logger.warning("VRAM Manager: GPU monitoring not available: %s", e)

    def estimate_kv_cache_mb(
        self,
        model_name: str,
        context_tokens: int,
        quant: str | None = None,
    ) -> int:
        """Estimate KV cache VRAM (MB) for a model at a given context length.

        Uses the model's KV cache spec from ``KV_CACHE_MODEL_SPECS``:
          bytes_per_token = 2 × cached_layers × kv_heads × head_dim × bytes_per_element
          total_bytes     = bytes_per_token × min(context_tokens, swa_window or context)

        Sliding-window models (gemma4) cap at ``swa_window``; full-attention models
        grow linearly with context.

        Args:
            model_name: Ollama model name (e.g. ``"qwen3.5:4b"``).
            context_tokens: Expected context length in tokens.
            quant: ``"q8_0"`` (default, halves size) or ``"fp16"`` (full precision).

        Returns:
            Estimated KV cache size in MB, or 0 if the model spec is unknown.
        """
        spec = KV_CACHE_MODEL_SPECS.get(model_name)
        if spec is None or context_tokens <= 0:
            return 0

        cached_layers, kv_heads, head_dim, swa_window = spec
        # For sliding-window models, the KV cache is capped at the window size.
        effective_context = (
            min(context_tokens, swa_window) if swa_window is not None else context_tokens
        )

        elements_per_token = 2 * cached_layers * kv_heads * head_dim  # K + V
        bytes_per_element = 1 if (quant or KV_CACHE_DEFAULT_QUANT) == "q8_0" else 2
        bytes_per_token = elements_per_token * bytes_per_element

        return int((bytes_per_token * effective_context) // (1024 * 1024))

    @property
    def current_workload(self) -> GPUWorkload:
        """Get current GPU workload type."""
        return self._current_workload

    @property
    def ollama_loaded(self) -> bool:
        """Check if Ollama models are currently loaded on GPU."""
        return self._ollama_loaded

    async def get_vram_status(self) -> dict[str, Any]:
        """Get current VRAM usage statistics.

        Delegates to :func:`vram_monitor.get_vram_status` (gpustat / NVML /
        torch.cuda fallback). Kept as a method so tests and callers can
        monkeypatch or replace it on the instance.
        """
        return await _monitor_get_vram_status(
            gpustat_available=self._gpustat_available,
            nvml_available=self._nvml_available,
        )

    async def preflight_check(
        self,
        required_mb: int = 4096,
        context_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Advisory, read-only VRAM availability check.

        Unlike :meth:`begin_3d_generation` this never marks ComfyUI busy and
        never sets the workload state, so request handlers that only want to
        warn the user before enqueuing work can call it without a matching
        :meth:`end_3d_generation` (or :meth:`end_music_generation`) cleanup call.

        When ``context_tokens`` is given, the estimate also reserves headroom
        for KV cache growth during generation (based on the resident model's
        KV cache spec from :data:`vram_config.KV_CACHE_MODEL_SPECS`), so a
        long-context request doesn't OOM mid-generation after starting fine.

        When free VRAM is below ``required_mb`` (+ estimated KV cache) the
        Ollama models are offloaded as a courtesy and ``_ollama_loaded`` is
        updated so a later :meth:`end_3d_generation` (or :meth:`end_music_generation`)
        restores them.

        Returns:
            Dict with ``available``, ``free_mb``, ``total_mb``, ``required_mb``,
            ``kv_cache_mb``, ``offloaded`` and ``message``.
        """
        status = await self.get_vram_status()
        if not status.get("available"):
            return {
                "available": True,
                "free_mb": 0,
                "total_mb": 0,
                "required_mb": required_mb,
                "kv_cache_mb": 0,
                "offloaded": False,
                "message": "VRAM monitoring unavailable -- proceeding",
            }

        free_mb = status.get("free_mb", status.get("memory_free_mb", 0))
        total_mb = status.get("total_mb", status.get("memory_total_mb", 0))

        # Estimate KV cache growth for the resident model if context is known.
        kv_cache_mb = 0
        resident_model = self._ollama_model_name or self._atomic_chat_model_name
        if context_tokens and resident_model:
            kv_cache_mb = self.estimate_kv_cache_mb(resident_model, context_tokens)

        # Total requirement = workload budget + KV cache headroom.
        total_required = required_mb + kv_cache_mb + KV_CACHE_HEADROOM_MB

        result: dict[str, Any] = {
            "available": True,
            "free_mb": free_mb,
            "total_mb": total_mb,
            "required_mb": required_mb,
            "kv_cache_mb": kv_cache_mb,
            "offloaded": False,
            "message": f"VRAM OK: {free_mb}MB free of {total_mb}MB",
        }

        if free_mb >= total_required:
            return result

        # Not enough VRAM -- offload backend models as a courtesy before reporting failure.
        try:
            ollama_unloaded = await _unload_ollama_models()
            ac_unloaded = await _unload_atomic_chat_models()
        except Exception as exc:
            logger.warning("VRAM Manager: preflight offload failed: %s", exc)
            ollama_unloaded = []
            ac_unloaded = []

        if ollama_unloaded or ac_unloaded:
            # Truthful flag: the models really are unloaded now, so a later
            # end_3d_generation() (or the next 3D render) restores them.
            self._ollama_loaded = False
            self._atomic_chat_loaded = False
            result["offloaded"] = True
            result["models"] = {
                "ollama": ollama_unloaded,
                "atomic_chat": ac_unloaded,
            }
            recheck = await self.get_vram_status()
            result["free_mb"] = recheck.get(
                "free_mb", recheck.get("memory_free_mb", result["free_mb"])
            )
            if result["free_mb"] >= total_required:
                result["message"] = "Offloaded backend models to free VRAM"
                return result

        result["available"] = False
        result["message"] = (
            f"Insufficient VRAM: {result['free_mb']}MB free, {total_required}MB required "
            f"(workload {required_mb}MB + KV cache {kv_cache_mb}MB + headroom {KV_CACHE_HEADROOM_MB}MB)"
        )
        return result

    async def begin_3d_generation(self) -> dict[str, Any]:
        """
        Signal that 3D generation is starting.
        Strategy (in order of preference):
        1. If enough VRAM free - proceed immediately
        2. Wait for VRAM to free up naturally (timeout)
        3. If system RAM is sufficient - offload Ollama to CPU
        4. If neither is safe - return error with guidance
        Returns:
            Dict with status and actions taken
        """
        # Reconcile resident flags with /api/ps before offload decisions.
        # Outside self._lock (D30): sync waits on HTTP fetches to Ollama /
        # Atomic Chat with 3-5s timeouts, and every other workload's
        # begin/end bookkeeping needs that same lock. Holding it here blocked
        # e.g. begin_audio_analysis() for ~4s measured (a down Atomic Chat
        # alone costs its 3s timeout) on a condition unrelated to it. The
        # flags sync writes are reconciled from live reality, so concurrent
        # syncs writing the same values are benign.
        await self.sync_resident_state()

        async with self._lock:
            logger.info("VRAM Manager: 3D generation starting")
            self._current_workload = GPUWorkload.RENDER_3D
            self._comfyui_busy = True

            vram = await self.get_vram_status()
            actions = []

            # Check if we have enough VRAM
            free_mb = vram.get("free_mb", 0)
            if free_mb >= self.MIN_VRAM_FOR_3D:
                logger.info("VRAM Manager: Sufficient VRAM available (%dMB free)", free_mb)
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

        # Not enough VRAM - wait for natural cleanup.
        #
        # Deliberately OUTSIDE self._lock. This wait can run for up to
        # VRAM_WAIT_TIMEOUT (120s), and the same lock guards the begin/end of
        # every other workload (audio analysis, music generation, and each of
        # their completion handlers). Waiting while holding it blocked all of
        # them for the full timeout on nothing but a GPU-memory condition - a
        # bookkeeping call like begin_audio_analysis() sat blocked behind a
        # 3D request's patience. The lock protects the bookkeeping fields above;
        # a poll loop that only reads VRAM does not need it.
        logger.info("VRAM Manager: Low VRAM (%dMB free), waiting for cleanup...", free_mb)
        waited = await self._wait_for_vram()

        async with self._lock:
            if waited:
                vram = await self.get_vram_status()
                actions.append({"action": "wait_for_vram", "success": True})
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            # Still not enough VRAM - check if we can safely offload to CPU
            if (
                self._ollama_loaded or getattr(self, "_atomic_chat_loaded", False)
            ) and self._can_safely_offload():
                logger.info(
                    "VRAM Manager: Offloading backend models to CPU (system RAM sufficient)"
                )
                ollama_unloaded = await _unload_ollama_models()
                ac_unloaded = await _unload_atomic_chat_models()
                self._ollama_loaded = False
                self._atomic_chat_loaded = False
                offload_result = {
                    "action": "offload_backend_models",
                    "success": True,
                    "models": {
                        "ollama": ollama_unloaded,
                        "atomic_chat": ac_unloaded,
                    },
                }
                actions.append(offload_result)
                vram = await self.get_vram_status()
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            # Cannot safely proceed
            logger.warning("VRAM Manager: Cannot safely start 3D generation")
            self._comfyui_busy = False
            self._current_workload = GPUWorkload.IDLE
            return {
                "success": False,
                "error": "Insufficient VRAM and cannot safely offload backend models",
                "vram": vram,
                "guidance": "Close other GPU applications or wait for current tasks to complete",
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def _wait_for_vram(self, required_mb: int | None = None) -> bool:
        """
        Wait for VRAM to free up naturally.
        Returns True if enough VRAM became available, False if timeout.

        ``required_mb`` defaults to the 3D budget; callers with a larger
        budget (music gen) must pass it or the wait exits at the wrong
        threshold and forces an unnecessary offload.
        """
        import asyncio

        needed = required_mb if required_mb is not None else self.MIN_VRAM_FOR_3D
        start = time.monotonic()
        while True:
            # Check before sleeping, not after. Sleeping first charged the full
            # poll interval to every outcome - including the common one where
            # VRAM is already free and the loop should return immediately, and
            # including the timeout, which overshot its own budget by up to
            # VRAM_POLL_INTERVAL.
            vram = await self.get_vram_status()
            if vram.get("free_mb", 0) >= needed:
                logger.info(
                    "VRAM Manager: VRAM freed up naturally (%dMB free)", vram.get("free_mb", 0)
                )
                return True
            remaining = self.VRAM_WAIT_TIMEOUT - (time.monotonic() - start)
            if remaining <= 0:
                break
            # Do not sleep past the deadline.
            await asyncio.sleep(min(self.VRAM_POLL_INTERVAL, remaining))
        logger.info("VRAM Manager: Timeout waiting for VRAM cleanup")
        return False

    def _can_safely_offload(self) -> bool:
        """
        Check if it's safe to offload Ollama models to CPU.
        Considers system RAM availability to prevent system instability.
        """
        try:
            import psutil

            mem = psutil.virtual_memory()
            free_mb = mem.available / (1024 * 1024)
            used_percent = mem.percent

            # Need enough free RAM for Ollama model (typically 3-7GB)
            if free_mb < self.MIN_SYSTEM_RAM_FOR_OFFLOAD:
                logger.info(
                    "VRAM Manager: Cannot offload - insufficient system RAM (free=%dMB, need=%dMB)",
                    int(free_mb),
                    self.MIN_SYSTEM_RAM_FOR_OFFLOAD,
                )
                return False

            # Don't offload if system RAM is already heavily used
            if used_percent > self.MAX_SYSTEM_RAM_PERCENT:
                logger.info(
                    "VRAM Manager: Cannot offload - system RAM too high (%.1f%%)", used_percent
                )
                return False

            logger.info(
                "VRAM Manager: Safe to offload (RAM free=%dMB, usage=%.1f%%)",
                int(free_mb),
                used_percent,
            )
            return True

        except Exception as e:
            logger.warning("VRAM Manager: Error checking system RAM: %s", e)
            return False

    async def end_3d_generation(self) -> dict[str, Any]:
        """
        Signal that 3D generation is complete.
        Reloads Ollama models if they were offloaded.
        Returns:
            Dict with status and actions taken
        """
        async with self._lock:
            logger.info("VRAM Manager: 3D generation complete")
            self._current_workload = GPUWorkload.IDLE
            self._comfyui_busy = False
            # ComfyUI reloaded its models during the render (lazy load on prompt),
            # so they are resident again.
            self._comfyui_models_loaded = True

            vram = await self.get_vram_status()
            actions = []

            # Reload Ollama if it was offloaded
            if not self._ollama_loaded:
                free_mb = vram.get("free_mb", 0)
                if free_mb > self.MIN_VRAM_FOR_3D:
                    logger.info("VRAM Manager: Reloading Ollama models (free=%dMB)", free_mb)
                    from ..core.config import config as _cfg2

                    last_model = _sanitize_model_name(
                        _resolve_last_model(_cfg2.default_model), _cfg2.default_model
                    )
                    reload_ok = await _reload_ollama_models(last_model)
                    self._ollama_loaded = reload_ok
                    reload_result = {
                        "action": "reload_ollama",
                        "success": reload_ok,
                        "model": last_model,
                    }
                    actions.append(reload_result)
                else:
                    logger.warning(
                        "VRAM Manager: Not enough VRAM to reload Ollama (free=%dMB, need=%dMB)",
                        free_mb,
                        self.MIN_VRAM_FOR_3D,
                    )

            # Reload Atomic Chat model if it was offloaded
            if not self._atomic_chat_loaded:
                last_ac_model = _resolve_atomic_chat_model(None)
                if last_ac_model:
                    free_mb = vram.get("free_mb", 0)
                    if free_mb > self.MIN_VRAM_FOR_3D:
                        logger.info(
                            "VRAM Manager: Reloading Atomic Chat model %s (free=%dMB)",
                            last_ac_model,
                            free_mb,
                        )
                        reload_ok = await _load_model_for_backend("atomic_chat", last_ac_model)
                        self._atomic_chat_loaded = reload_ok
                        actions.append(
                            {
                                "action": "reload_atomic_chat",
                                "success": reload_ok,
                                "model": last_ac_model,
                            }
                        )

            return {
                "success": True,
                "vram_after": vram,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def _offload_comfyui_models(
        self, reason: str, actions: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Unload ComfyUI models to free VRAM for ``reason``.

        The resident flag is cleared only when the unload actually
        succeeded: ``_unload_comfyui_models`` returns success=False on a
        busy queue or a failed /free call, and clearing the flag on an
        attempt would skip every later offload while the models are still
        resident. Returns the comfy result dict (also appended to
        ``actions`` as an ``offload_comfyui`` entry).
        """
        logger.info("VRAM Manager: Offloading ComfyUI models for %s", reason)
        comfy = await _unload_comfyui_models()
        if comfy.get("success"):
            self._comfyui_models_loaded = False
        actions.append({"action": "offload_comfyui", **comfy})
        return comfy

    async def begin_music_generation(
        self, engine: str = "ace", vram_budget_mb: int = 6144
    ) -> dict[str, Any]:
        """
        Signal that music generation is starting.
        Offloads Ollama and ComfyUI (if idle) if VRAM is tight.

        Args:
            engine: Engine name ("ace") for logging
            vram_budget_mb: Required VRAM in MB for this engine

        Returns:
            Dict with status and actions taken
        """
        # Reconcile resident flags before offload decisions. Outside
        # self._lock (D30) - see begin_3d_generation.
        await self.sync_resident_state()

        async with self._lock:
            logger.info(
                "VRAM Manager: Music generation starting (engine=%s, need=%dMB)",
                engine,
                vram_budget_mb,
            )
            self._current_workload = GPUWorkload.MUSIC_GENERATION
            self._music_gen_running = True

            vram = await self.get_vram_status()
            actions = []

            # Check if we have enough VRAM
            free_mb = vram.get("free_mb", 0)
            if free_mb >= vram_budget_mb:
                logger.info("VRAM Manager: Sufficient VRAM for music gen (%dMB free)", free_mb)
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

        # Not enough VRAM - wait for natural cleanup.
        #
        # Deliberately OUTSIDE self._lock. This wait can run for up to
        # VRAM_WAIT_TIMEOUT (120s), and the same lock guards the begin/end of
        # every other workload (3D generation, audio analysis, lipsync, and
        # their completion handlers). Waiting while holding it blocked all of
        # them for the full timeout on nothing but a GPU-memory condition.
        logger.info("VRAM Manager: Low VRAM (%dMB free), waiting for cleanup...", free_mb)
        waited = await self._wait_for_vram(vram_budget_mb)

        async with self._lock:
            if waited:
                vram = await self.get_vram_status()
                actions.append({"action": "wait_for_vram", "success": True})
                free_mb = vram.get("free_mb", 0)
                if free_mb >= vram_budget_mb:
                    logger.info("VRAM Manager: VRAM freed up naturally (%dMB free)", free_mb)
                    return {
                        "success": True,
                        "vram_before": vram,
                        "actions": actions,
                        "ollama_loaded": self._ollama_loaded,
                        "atomic_chat_loaded": self._atomic_chat_loaded,
                    }

            # Still not enough VRAM - offload both backend models
            if (
                self._ollama_loaded or getattr(self, "_atomic_chat_loaded", False)
            ) and self._can_safely_offload():
                logger.info("VRAM Manager: Offloading backend models for music generation")
                ollama_unloaded = await _unload_ollama_models()
                ac_unloaded = await _unload_atomic_chat_models()
                self._ollama_loaded = False
                self._atomic_chat_loaded = False
                actions.append(
                    {
                        "action": "offload_backend_models",
                        "success": True,
                        "models": {
                            "ollama": ollama_unloaded,
                            "atomic_chat": ac_unloaded,
                        },
                    }
                )
                vram = await self.get_vram_status()
                free_mb = vram.get("free_mb", 0)
                if free_mb >= vram_budget_mb:
                    return {
                        "success": True,
                        "vram_before": vram,
                        "actions": actions,
                        "ollama_loaded": False,
                        "atomic_chat_loaded": False,
                    }

            # Still short after offloading Ollama + Atomic Chat. ComfyUI holds
            # far more (~5.3 GB measured) and ACE-Step needs 6 GB, so this is
            # usually the tier that actually unblocks the GPU. Never touch it
            # while it is running a prompt: unloading mid-render would strand a
            # running prompt.
            if free_mb < vram_budget_mb and self._comfyui_models_loaded:
                if self._comfyui_busy or not await _comfyui_is_idle():
                    logger.warning(
                        "VRAM Manager: %dMB free is below the %dMB music budget "
                        "and ComfyUI is busy; leaving its models loaded",
                        free_mb,
                        vram_budget_mb,
                    )
                else:
                    await self._offload_comfyui_models("music generation", actions)
                    vram = await self.get_vram_status()
                    free_mb = vram.get("free_mb", 0)

            # Still not enough
            self._current_workload = GPUWorkload.IDLE
            self._music_gen_running = False
            return {
                "success": False,
                "error": f"Insufficient VRAM for music generation ({free_mb}MB free, {vram_budget_mb}MB required)",
                "vram": vram,
                "actions": actions,
                "guidance": "Close other GPU applications or reduce VRAM budget",
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def end_music_generation(self) -> dict[str, Any]:
        """
        Signal that music generation is complete.
        Stops the ACE-Step subprocess and reloads Ollama models if they were offloaded.

        Returns:
            Dict with status and actions taken
        """
        async with self._lock:
            logger.info("VRAM Manager: Music generation complete")
            self._current_workload = GPUWorkload.IDLE
            self._music_gen_running = False
            # ComfyUI reloads models lazily on the next prompt.
            self._comfyui_models_loaded = True

            vram = await self.get_vram_status()
            actions = []

        # Stop the music-gen subprocess OUTSIDE the lock to avoid deadlock
        # (stop_service may take several seconds and holds HTTP connections).
        try:
            from ..adapters.music_gen import shutdown_music_gen_services

            await shutdown_music_gen_services()
            actions.append({"action": "stop_music_gen_service", "success": True})
        except Exception as e:
            logger.warning("Failed to stop music-gen service on end: %s", e)
            actions.append({"action": "stop_music_gen_service", "success": False, "error": str(e)})

        # Reload Ollama if it was offloaded
        async with self._lock:
            if not self._ollama_loaded:
                free_mb = vram.get("free_mb", 0)
                if free_mb > self.MIN_VRAM_FOR_AUDIO:
                    try:
                        logger.info(
                            "VRAM Manager: Reloading Ollama after music gen (free=%dMB)", free_mb
                        )
                        from ..core.config import config as _cfg2

                        last_model = _resolve_ollama_model(_cfg2.default_model)
                        reload_ok = await _reload_ollama_models(last_model)
                        self._ollama_loaded = reload_ok
                        actions.append(
                            {"action": "reload_ollama", "success": reload_ok, "model": last_model}
                        )
                    except Exception as e:
                        logger.warning("Failed to reload Ollama after music gen: %s", e)
                        actions.append(
                            {"action": "reload_ollama", "success": False, "error": str(e)}
                        )
                else:
                    logger.info(
                        "VRAM Manager: Leaving Ollama offloaded after music gen "
                        "(free=%dMB, need >%dMB to reload)",
                        free_mb,
                        self.MIN_VRAM_FOR_AUDIO,
                    )

            # Reload Atomic Chat model if it was offloaded
            if not self._atomic_chat_loaded:
                await self._reload_atomic_chat_model(
                    actions, vram, self.MIN_VRAM_FOR_AUDIO, "music gen"
                )

            return {
                "success": True,
                "vram_after": vram,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def _reload_atomic_chat_model(
        self,
        actions: list[dict[str, Any]],
        vram: dict[str, Any],
        min_free_mb: int,
        context: str,
    ) -> None:
        """Reload the Atomic Chat model after a workload when VRAM allows.

        Appends a ``reload_atomic_chat`` action entry either way so callers
        get an honest record. Shared by the end_* handlers - the music-gen
        copy used to run the reload unconditionally and log the opposite of
        what happened.
        """
        last_ac_model = _resolve_atomic_chat_model(None)
        if not last_ac_model:
            return
        free_mb = vram.get("free_mb", 0)
        if free_mb <= min_free_mb:
            logger.info(
                "VRAM Manager: Leaving Atomic Chat offloaded after %s "
                "(free=%dMB, need >%dMB to reload)",
                context,
                free_mb,
                min_free_mb,
            )
            return
        logger.info(
            "VRAM Manager: Reloading Atomic Chat model %s after %s (free=%dMB)",
            last_ac_model,
            context,
            free_mb,
        )
        try:
            reload_ok = await _load_model_for_backend("atomic_chat", last_ac_model)
            self._atomic_chat_loaded = reload_ok
            actions.append(
                {
                    "action": "reload_atomic_chat",
                    "success": reload_ok,
                    "model": last_ac_model,
                }
            )
        except Exception as e:
            logger.warning("Failed to reload Atomic Chat after %s: %s", context, e)
            actions.append(
                {
                    "action": "reload_atomic_chat",
                    "success": False,
                    "error": str(e),
                }
            )

    async def begin_lipsync_generation(self, vram_budget_mb: int = 4096) -> dict[str, Any]:
        """
        Signal that local lip-sync (MuseTalk, D42) is starting.
        Offloads Ollama if VRAM is tight, mirroring begin_music_generation.

        Args:
            vram_budget_mb: Required VRAM in MB (default 4096, MuseTalk v1.5)

        Returns:
            Dict with status and actions taken
        """
        # Reconcile resident flags before offload decisions. Outside
        # self._lock (D30) - see begin_3d_generation.
        await self.sync_resident_state()

        async with self._lock:
            logger.info("VRAM Manager: Lip-sync starting (need=%dMB)", vram_budget_mb)
            self._current_workload = GPUWorkload.LIPSYNC
            self._lipsync_running = True

            vram = await self.get_vram_status()
            actions = []

            free_mb = vram.get("free_mb", 0)
            if free_mb >= vram_budget_mb:
                logger.info("VRAM Manager: Sufficient VRAM for lip-sync (%dMB free)", free_mb)
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            if (
                self._ollama_loaded or getattr(self, "_atomic_chat_loaded", False)
            ) and self._can_safely_offload():
                logger.info("VRAM Manager: Offloading backend models for lip-sync")
                ollama_unloaded = await _unload_ollama_models()
                ac_unloaded = await _unload_atomic_chat_models()
                self._ollama_loaded = False
                self._atomic_chat_loaded = False
                actions.append(
                    {
                        "action": "offload_backend_models",
                        "success": True,
                        "models": {
                            "ollama": ollama_unloaded,
                            "atomic_chat": ac_unloaded,
                        },
                    }
                )
                vram = await self.get_vram_status()
                free_mb = vram.get("free_mb", 0)
                if free_mb >= vram_budget_mb:
                    return {
                        "success": True,
                        "vram_before": vram,
                        "actions": actions,
                        "ollama_loaded": False,
                        "atomic_chat_loaded": False,
                    }

            self._current_workload = GPUWorkload.IDLE
            self._lipsync_running = False
            return {
                "success": False,
                "error": f"Insufficient VRAM for lip-sync ({free_mb}MB free, {vram_budget_mb}MB required)",
                "vram": vram,
                "actions": actions,
                "guidance": "Close other GPU applications or reduce VRAM budget",
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def end_lipsync_generation(self) -> dict[str, Any]:
        """
        Signal that lip-sync is complete. Reloads Ollama if it was offloaded.

        Returns:
            Dict with status and actions taken
        """
        async with self._lock:
            logger.info("VRAM Manager: Lip-sync complete")
            self._current_workload = GPUWorkload.IDLE
            self._lipsync_running = False
            # ComfyUI reloads models lazily on the next prompt.
            self._comfyui_models_loaded = True

            vram = await self.get_vram_status()
            actions = []

            if not self._ollama_loaded:
                free_mb = vram.get("free_mb", 0)
                if free_mb > self.MIN_VRAM_FOR_LIPSYNC:
                    logger.info(
                        "VRAM Manager: Reloading Ollama after lip-sync (free=%dMB)", free_mb
                    )
                    from ..core.config import config as _cfg2

                    last_model = _sanitize_model_name(
                        _resolve_last_model(_cfg2.default_model), _cfg2.default_model
                    )
                    reload_ok = await _reload_ollama_models(last_model)
                    self._ollama_loaded = reload_ok
                    actions.append(
                        {"action": "reload_ollama", "success": reload_ok, "model": last_model}
                    )

            # Reload Atomic Chat model if it was offloaded
            if not self._atomic_chat_loaded:
                last_ac_model = _resolve_atomic_chat_model(None)
                if last_ac_model:
                    free_mb = vram.get("free_mb", 0)
                    if free_mb > self.MIN_VRAM_FOR_LIPSYNC:
                        logger.info(
                            "VRAM Manager: Reloading Atomic Chat model %s (free=%dMB)",
                            last_ac_model,
                            free_mb,
                        )
                        reload_ok = await _load_model_for_backend("atomic_chat", last_ac_model)
                        self._atomic_chat_loaded = reload_ok
                        actions.append(
                            {
                                "action": "reload_atomic_chat",
                                "success": reload_ok,
                                "model": last_ac_model,
                            }
                        )

            return {
                "success": True,
                "vram_after": vram,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def begin_voice_synthesis(self, vram_budget_mb: int = 2560) -> dict[str, Any]:
        """
        Signal that local voice synthesis (F5-TTS) is starting.
        Mirrors begin_lipsync_generation: offloads Ollama/Atomic Chat when
        VRAM is tight, restores them in end_voice_synthesis.

        Args:
            vram_budget_mb: Required VRAM in MB (default 2560, F5-TTS fp32)

        Returns:
            Dict with status and actions taken
        """
        # Reconcile resident flags before offload decisions. Outside
        # self._lock (D30) - see begin_3d_generation.
        await self.sync_resident_state()

        async with self._lock:
            logger.info("VRAM Manager: Voice synthesis starting (need=%dMB)", vram_budget_mb)
            self._current_workload = GPUWorkload.VOICE_SYNTHESIS
            self._voice_synthesis_running = True

            vram = await self.get_vram_status()
            actions = []

            free_mb = vram.get("free_mb", 0)
            if free_mb >= vram_budget_mb:
                logger.info("VRAM Manager: Sufficient VRAM for voice (%dMB free)", free_mb)
                return {
                    "success": True,
                    "vram_before": vram,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            if (
                self._ollama_loaded or getattr(self, "_atomic_chat_loaded", False)
            ) and self._can_safely_offload():
                logger.info("VRAM Manager: Offloading backend models for voice synthesis")
                ollama_unloaded = await _unload_ollama_models()
                ac_unloaded = await _unload_atomic_chat_models()
                self._ollama_loaded = False
                self._atomic_chat_loaded = False
                actions.append(
                    {
                        "action": "offload_backend_models",
                        "success": True,
                        "models": {
                            "ollama": ollama_unloaded,
                            "atomic_chat": ac_unloaded,
                        },
                    }
                )
                vram = await self.get_vram_status()
                free_mb = vram.get("free_mb", 0)
                if free_mb >= vram_budget_mb:
                    return {
                        "success": True,
                        "vram_before": vram,
                        "actions": actions,
                        "ollama_loaded": False,
                        "atomic_chat_loaded": False,
                    }

            self._current_workload = GPUWorkload.IDLE
            self._voice_synthesis_running = False
            return {
                "success": False,
                "error": f"Insufficient VRAM for voice synthesis ({free_mb}MB free, {vram_budget_mb}MB required)",
                "vram": vram,
                "actions": actions,
                "guidance": "Close other GPU applications or reduce VRAM budget",
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def end_voice_synthesis(self) -> dict[str, Any]:
        """
        Signal that voice synthesis is complete. Reloads Ollama if it was offloaded.

        Returns:
            Dict with status and actions taken
        """
        async with self._lock:
            logger.info("VRAM Manager: Voice synthesis complete")
            self._current_workload = GPUWorkload.IDLE
            self._voice_synthesis_running = False
            # ComfyUI reloads models lazily on the next prompt.
            self._comfyui_models_loaded = True

            vram = await self.get_vram_status()
            actions = []

            if not self._ollama_loaded:
                free_mb = vram.get("free_mb", 0)
                if free_mb > self.MIN_VRAM_FOR_VOICE:
                    logger.info(
                        "VRAM Manager: Reloading Ollama after voice synthesis (free=%dMB)", free_mb
                    )
                    from ..core.config import config as _cfg2

                    last_model = _sanitize_model_name(
                        _resolve_last_model(_cfg2.default_model), _cfg2.default_model
                    )
                    reload_ok = await _reload_ollama_models(last_model)
                    self._ollama_loaded = reload_ok
                    actions.append(
                        {"action": "reload_ollama", "success": reload_ok, "model": last_model}
                    )

            if not self._atomic_chat_loaded:
                last_ac_model = _resolve_atomic_chat_model(None)
                if last_ac_model:
                    free_mb = vram.get("free_mb", 0)
                    if free_mb > self.MIN_VRAM_FOR_VOICE:
                        logger.info(
                            "VRAM Manager: Reloading Atomic Chat model %s (free=%dMB)",
                            last_ac_model,
                            free_mb,
                        )
                        reload_ok = await _load_model_for_backend("atomic_chat", last_ac_model)
                        self._atomic_chat_loaded = reload_ok
                        actions.append(
                            {
                                "action": "reload_atomic_chat",
                                "success": reload_ok,
                                "model": last_ac_model,
                            }
                        )

            return {
                "success": True,
                "vram_after": vram,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def begin_audio_analysis(self, vram_budget_mb: int | None = None) -> dict[str, Any]:
        """
        Signal that GPU audio analysis is starting.

        Offloads Ollama if VRAM is short, then ComfyUI if it is still short.
        On a GTX 1070 Ti this pass measures 0.3s against ~92s CPU-bound, so
        freeing VRAM is worth far more here than the cost of a later reload.

        ComfyUI is the bigger win and was previously unmanaged: on this machine
        POST /free returns ~5.3 GB against ~1.7 GB from offloading Ollama. It is
        only touched when ComfyUI's queue is empty - unloading its models
        mid-render would strand a running prompt, so a busy ComfyUI is left
        alone even when that leaves the budget unmet.

        Never fails: audio analysis can always run on the CPU, so a failed
        offload downgrades speed rather than blocking the request.

        Args:
            vram_budget_mb: Required VRAM. Defaults to MIN_VRAM_FOR_AUDIO.

        Returns:
            Dict with status and actions taken.
        """
        budget = vram_budget_mb or self.MIN_VRAM_FOR_AUDIO
        # Reconcile resident flags before offload decisions. Outside
        # self._lock (D30) - see begin_3d_generation.
        await self.sync_resident_state()

        async with self._lock:
            logger.info("VRAM Manager: Audio analysis starting (need=%dMB)", budget)
            self._current_workload = GPUWorkload.AUDIO_ANALYSIS
            self._audio_analysis_running = True

            vram = await self.get_vram_status()
            actions: list[dict[str, Any]] = []
            free_mb = vram.get("free_mb", 0)

            if free_mb >= budget:
                return {
                    "success": True,
                    "offloaded": False,
                    "free_mb": free_mb,
                    # Present on both exit paths: a caller reading
                    # result["meets_budget"] must not KeyError just because the
                    # budget happened to be met on the first check.
                    "meets_budget": True,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                    "comfyui_models_loaded": self._comfyui_models_loaded,
                }

            # Offload both backend models as a courtesy. Failure is non-fatal:
            # the caller still gets a result, just on the CPU.
            if self._ollama_loaded or getattr(self, "_atomic_chat_loaded", False):
                if not self._can_safely_offload():
                    logger.warning(
                        "VRAM Manager: %dMB free is below the %dMB audio "
                        "budget but system RAM is too low to offload models "
                        "safely; proceeding (analysis may fall back to CPU)",
                        free_mb,
                        budget,
                    )
                else:
                    logger.info("VRAM Manager: Offloading backend models for audio analysis")
                    ollama_unloaded = await _unload_ollama_models()
                    ac_unloaded = await _unload_atomic_chat_models()
                    self._ollama_loaded = False
                    self._atomic_chat_loaded = False
                    actions.append(
                        {
                            "action": "offload_backend_models",
                            "success": True,
                            "models": {
                                "ollama": ollama_unloaded,
                                "atomic_chat": ac_unloaded,
                            },
                        }
                    )
                    vram = await self.get_vram_status()
                    free_mb = vram.get("free_mb", 0)

            # Still short after Ollama. ComfyUI holds far more than Ollama does
            # (~5.3 GB vs ~1.7 GB measured), so this is usually the tier that
            # actually unblocks the GPU. Never touch it while it is running a
            # prompt: unloading mid-render would fail the user's job.
            if free_mb < budget and self._comfyui_models_loaded:
                if self._comfyui_busy or not await _comfyui_is_idle():
                    logger.warning(
                        "VRAM Manager: %dMB free is below the %dMB audio budget "
                        "and ComfyUI is busy; leaving its models loaded (the "
                        "CUDA pass may fall back to CPU)",
                        free_mb,
                        budget,
                    )
                else:
                    await self._offload_comfyui_models("audio analysis", actions)
                    vram = await self.get_vram_status()
                    free_mb = vram.get("free_mb", 0)

            return {
                "success": True,
                "offloaded": bool(actions),
                "free_mb": free_mb,
                "meets_budget": free_mb >= budget,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "comfyui_models_loaded": self._comfyui_models_loaded,
            }

    async def end_audio_analysis(self) -> dict[str, Any]:
        """
        Signal that GPU audio analysis is complete.

        Reloads Ollama if it was offloaded and there is room for it.

        Returns:
            Dict with status and actions taken.
        """
        async with self._lock:
            logger.info("VRAM Manager: Audio analysis complete")
            self._current_workload = GPUWorkload.IDLE
            self._audio_analysis_running = False
            # ComfyUI reloads models lazily on the next prompt; assume resident
            # so future offload attempts are not skipped.
            self._comfyui_models_loaded = True

            vram = await self.get_vram_status()
            free_mb = vram.get("free_mb", 0)
            actions: list[dict[str, Any]] = []

            # ComfyUI reloads its models lazily on the next prompt, so there is
            # nothing to call here - but flip the flag back so a later workload
            # knows it is free to offload ComfyUI again.
            self._comfyui_models_loaded = True

            if not self._ollama_loaded:
                # Reload only when there is room. The audio pass is done by
                # now, so the budget is the music one: Ollama needs room to be
                # useful afterwards.
                if free_mb > self.MIN_VRAM_FOR_MUSIC:
                    logger.info(
                        "VRAM Manager: Reloading Ollama after audio analysis (free=%dMB)", free_mb
                    )
                    from ..core.config import config as _cfg3

                    last_model = _sanitize_model_name(
                        _resolve_last_model(_cfg3.default_model), _cfg3.default_model
                    )
                    reload_ok = await _reload_ollama_models(last_model)
                    self._ollama_loaded = reload_ok
                    actions.append(
                        {
                            "action": "reload_ollama",
                            "success": reload_ok,
                            "model": last_model,
                        }
                    )
                else:
                    # Leave it offloaded; the next workload to need VRAM will
                    # find it already unloaded rather than thrashing.
                    logger.info(
                        "VRAM Manager: Leaving Ollama offloaded (free=%dMB, need >%dMB to reload)",
                        free_mb,
                        self.MIN_VRAM_FOR_MUSIC,
                    )

            # Reload Atomic Chat model if it was offloaded
            if not self._atomic_chat_loaded:
                last_ac_model = _resolve_atomic_chat_model(None)
                if last_ac_model:
                    free_mb = vram.get("free_mb", 0)
                    if free_mb > self.MIN_VRAM_FOR_MUSIC:
                        logger.info(
                            "VRAM Manager: Reloading Atomic Chat model %s "
                            "after audio analysis (free=%dMB)",
                            last_ac_model,
                            free_mb,
                        )
                        reload_ok = await _load_model_for_backend("atomic_chat", last_ac_model)
                        self._atomic_chat_loaded = reload_ok
                        actions.append(
                            {
                                "action": "reload_atomic_chat",
                                "success": reload_ok,
                                "model": last_ac_model,
                            }
                        )
                    else:
                        logger.info(
                            "VRAM Manager: Leaving Atomic Chat offloaded "
                            "(free=%dMB, need >%dMB to reload)",
                            free_mb,
                            self.MIN_VRAM_FOR_MUSIC,
                        )

            return {
                "success": True,
                "free_mb": free_mb,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
            }

    async def check_and_prevent_oom(self) -> dict[str, Any] | None:
        """
        Check VRAM and take action if OOM is imminent.
        Called periodically by resource monitor.

        Returns:
            Action dict if intervention needed, None if OK
        """
        # The resident flags are only refreshed at workload entry points;
        # without a sync here a model loaded externally (Atomic Chat UI,
        # manual ollama run, another agent) leaves them False and the
        # emergency offload below never fires -- exactly what happened on
        # 2026-12-08 when VRAM sat at 94%+ with two resident models.
        await self.sync_resident_state()
        vram = await self.get_vram_status()
        if not vram.get("available"):
            return None

        percent = vram.get("percent", 0)
        state = vram.get("state", GPUState.AVAILABLE.value)

        if state == GPUState.CRITICAL.value and (self._ollama_loaded or self._atomic_chat_loaded):
            # Critical VRAM - only offload if system can handle it
            if self._can_safely_offload():
                logger.warning("VRAM Manager: CRITICAL VRAM (%.1f%%) - emergency offload", percent)
                ollama_unloaded = await _unload_ollama_models()
                ac_unloaded = await _unload_atomic_chat_models()
                self._ollama_loaded = False
                self._atomic_chat_loaded = False
                result = {
                    "action": "emergency_offload",
                    "success": True,
                    "models": {
                        "ollama": ollama_unloaded,
                        "atomic_chat": ac_unloaded,
                    },
                }
                return {
                    "action": "emergency_offload",
                    "vram_percent": percent,
                    "result": result,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }
            else:
                logger.warning(
                    "VRAM Manager: CRITICAL VRAM (%.1f%%) but cannot safely offload "
                    "(system RAM insufficient)",
                    percent,
                )
                return {
                    "action": "critical_vram_no_offload",
                    "vram_percent": percent,
                    "warning": "System RAM too low for safe offload. Close GPU apps manually.",
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

        return None

    async def preflight_lookahead(
        self, required_mb: int = 4096, context_tokens: int | None = None
    ) -> dict[str, Any]:
        """Look-ahead VRAM reservation: sum queued job requirements + requested.

        When ``context_tokens`` is given, the estimate also reserves headroom
        for KV cache growth during generation (based on the resident model's
        KV cache spec from :data:`vram_config.KV_CACHE_MODEL_SPECS`), so a
        long-context request doesn't OOM mid-generation after starting fine.

        Returns a dict with ``available``, ``free_mb``, ``required_mb``,
        ``queued_reservation_mb``, ``total_required_mb``, ``kv_cache_mb``,
        and ``message``.
        """
        status = await self.get_vram_status()
        if not status.get("available"):
            return {
                "available": True,
                "free_mb": 0,
                "total_mb": 0,
                "required_mb": required_mb,
                "queued_reservation_mb": 0,
                "total_required_mb": required_mb,
                "kv_cache_mb": 0,
                "message": "VRAM monitoring unavailable -- proceeding",
            }

        free_mb = status.get("free_mb", status.get("memory_free_mb", 0))
        total_mb = status.get("total_mb", status.get("memory_total_mb", 0))

        # Estimate KV cache growth for the resident model if context is known.
        kv_cache_mb = 0
        resident_model = self._ollama_model_name or self._atomic_chat_model_name
        if context_tokens and resident_model:
            kv_cache_mb = self.estimate_kv_cache_mb(resident_model, context_tokens)

        # Sum VRAM requirements of queued jobs (lightweight heuristic by job type).
        #
        # This used to `from ..queue.manager import queue_manager` inline, which
        # closed a cycle: queue.manager -> diagnostics.resources ->
        # services.vram_manager -> queue.manager. The deferred import hid it from
        # the module graph but not from anyone reading the file, and it made the
        # reservation silently zero whenever the import failed.
        #
        # The queue state now arrives through an explicitly registered provider,
        # wired once at the composition root (see `set_queue_provider`), so this
        # module depends on nothing in `queue`.
        queued_reservation = 0
        try:
            queued_jobs = await self._queued_jobs()
            for job in queued_jobs:
                jt = job.job_type.value if hasattr(job.job_type, "value") else str(job.job_type)
                if jt == "comfyui_workflow":
                    # Flat baseline per job: the per-image cost is dominated by
                    # the loaded diffusion model, not by width/height.
                    queued_reservation += 8192  # ~8GB baseline for image gen
                elif jt == "music_video":
                    queued_reservation += 6144
                elif jt == "audio_feature_extraction":
                    queued_reservation += 512  # CPU-bound mostly
                else:
                    queued_reservation += 2048  # generic
        except Exception as exc:
            # Under-counting VRAM here is the safe direction to fail: we would
            # warn a little early rather than over-commit. Log it so a broken
            # provider is visible instead of silent.
            logger.warning("VRAM reservation from queue unavailable: %s", exc)

        # Total = workload + queued jobs + KV cache + headroom.
        total_required = required_mb + queued_reservation + kv_cache_mb + KV_CACHE_HEADROOM_MB
        result: dict[str, Any] = {
            "available": True,
            "free_mb": free_mb,
            "total_mb": total_mb,
            "required_mb": required_mb,
            "queued_reservation_mb": queued_reservation,
            "total_required_mb": total_required,
            "kv_cache_mb": kv_cache_mb,
            "message": (
                f"VRAM OK: {free_mb}MB free of {total_mb}MB "
                f"(queued reservations: {queued_reservation}MB, KV cache: {kv_cache_mb}MB)"
            ),
        }

        if free_mb >= total_required:
            return result

        # Not enough VRAM -- offload backend models as a courtesy before reporting failure.
        try:
            ollama_unloaded = await _unload_ollama_models()
            ac_unloaded = await _unload_atomic_chat_models()
        except Exception as exc:
            logger.warning("VRAM Manager: lookahead offload failed: %s", exc)
            ollama_unloaded = []
            ac_unloaded = []

        if ollama_unloaded or ac_unloaded:
            self._ollama_loaded = False
            self._atomic_chat_loaded = False
            result["offloaded"] = True
            result["models"] = {
                "ollama": ollama_unloaded,
                "atomic_chat": ac_unloaded,
            }
            recheck = await self.get_vram_status()
            result["free_mb"] = recheck.get(
                "free_mb", recheck.get("memory_free_mb", result["free_mb"])
            )
            if result["free_mb"] >= total_required:
                result["message"] = "Offloaded backend models to free VRAM for queued jobs"
                return result

        result["available"] = False
        result["message"] = (
            f"Insufficient VRAM: {result['free_mb']}MB free, {total_required}MB required "
            f"(workload {required_mb}MB + queued {queued_reservation}MB + KV cache {kv_cache_mb}MB + headroom {KV_CACHE_HEADROOM_MB}MB)"
        )
        return result

    @asynccontextmanager
    async def work_lane(self, label: str) -> AsyncGenerator[None, None]:
        """Hold the single GPU work lane for the duration of a heavy operation.

        ``label`` identifies the holder in status output (e.g.
        ``"job:music_video:<id>"`` or ``"endpoint:/api/3d/generate"``).
        Only one holder runs at a time; everyone else waits. Waiters are
        counted before blocking so status can show queue pressure.
        """
        self._work_lane_waiters += 1
        try:
            async with self._work_lane:
                self._work_lane_holder = label
                try:
                    yield
                finally:
                    self._work_lane_holder = None
        finally:
            self._work_lane_waiters -= 1

    @property
    def work_lane_status(self) -> dict[str, Any]:
        return {
            "held": self._work_lane.locked(),
            "holder": self._work_lane_holder,
            "waiters": self._work_lane_waiters,
        }

    def get_status(self) -> dict[str, Any]:
        """Get VRAM manager status."""
        resident_model = self._ollama_model_name or self._atomic_chat_model_name
        kv_cache_info = {
            "model_specs": KV_CACHE_MODEL_SPECS,
            "default_quant": KV_CACHE_DEFAULT_QUANT,
            "headroom_mb": KV_CACHE_HEADROOM_MB,
        }
        if resident_model:
            kv_cache_info["resident_model"] = resident_model
            kv_cache_info["kv_cache_per_1k_tokens_mb"] = {
                "q8_0": self.estimate_kv_cache_mb(resident_model, 1024, "q8_0"),
                "fp16": self.estimate_kv_cache_mb(resident_model, 1024, "fp16"),
            }

        return {
            "current_workload": self._current_workload.value,
            "work_lane": self.work_lane_status,
            "ollama_loaded": self._ollama_loaded,
            "atomic_chat_loaded": self._atomic_chat_loaded,
            "comfyui_busy": self._comfyui_busy,
            "comfyui_models_loaded": self._comfyui_models_loaded,
            "music_gen_running": self._music_gen_running,
            "nvml_available": self._nvml_available,
            "gpustat_available": self._gpustat_available,
            "thresholds": self.thresholds,
            "min_vram_for_3d_mb": self.MIN_VRAM_FOR_3D,
            "min_vram_for_music_mb": self.MIN_VRAM_FOR_MUSIC,
            "kv_cache": kv_cache_info,
            "safety_thresholds": {
                "min_system_ram_for_offload_mb": self.MIN_SYSTEM_RAM_FOR_OFFLOAD,
            },
        }

    async def switch_backend_model(
        self, backend: str, model: str, context_tokens: int | None = None
    ) -> dict[str, Any]:
        """Coordinated model switch across Ollama and Atomic Chat backends.

        On an 8 GB card, only one model can be resident at a time. When the
        user switches from Atomic Chat (qwen3.5) to Ollama (gemma4) or vice
        versa, this method:

        1. Unloads whatever model is currently resident (from either backend)
        2. Loads the target model for the target backend
        3. Updates ``_ollama_loaded`` / ``_atomic_chat_loaded`` accordingly

        This prevents both models being resident simultaneously, which would
        OOM an 8 GB GTX 1070 Ti (gemma4 ~6 GB + qwen3.5 ~4.8 GB = ~10.8 GB).

        When ``context_tokens`` is given, the estimate also reserves headroom
        for KV cache growth during generation (based on the target model's KV
        cache spec from :data:`vram_config.KV_CACHE_MODEL_SPECS`), so switching
        to a model that will be used with a long context doesn't OOM
        mid-generation.

        Args:
            backend: "ollama" or "atomic_chat"
            model: model name to load for the given backend
            context_tokens: expected context length for KV cache headroom

        Returns:
            Dict with status, actions taken, and the newly resident model.
        """
        # Reconcile flags with /api/ps reality before trusting them -- a
        # stale flag can skip a needed unload and OOM the 8 GB card.
        # Outside self._lock (D30) - see begin_3d_generation.
        await self.sync_resident_state()

        async with self._lock:
            logger.info("VRAM Manager: switching backend=%s model=%s", backend, model)
            actions: list[dict[str, Any]] = []

            # Validate backend
            if backend not in ("ollama", "atomic_chat"):
                return {
                    "success": False,
                    "backend": backend,
                    "model": model,
                    "error": f"Unknown backend: {backend!r}. Use 'ollama' or 'atomic_chat'.",
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            # Idempotency: if the same backend already has this model loaded, nothing to do
            if backend == "ollama" and self._ollama_loaded and self._ollama_model_name == model:
                return {
                    "success": True,
                    "backend": backend,
                    "model": model,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                    "message": f"Model {model} already loaded for Ollama",
                }
            if (
                backend == "atomic_chat"
                and self._atomic_chat_loaded
                and self._atomic_chat_model_name == model
            ):
                return {
                    "success": True,
                    "backend": backend,
                    "model": model,
                    "actions": actions,
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                    "message": f"Model {model} already loaded for Atomic Chat",
                }

            # Step 1: unload whatever is currently resident
            if self._ollama_loaded:
                unloaded = await _unload_ollama_models()
                self._ollama_loaded = False
                self._ollama_model_name = None
                actions.append(
                    {
                        "action": "unload_ollama",
                        "success": True,
                        "models": unloaded,
                    }
                )

            if self._atomic_chat_loaded:
                unloaded = await _unload_atomic_chat_models()
                self._atomic_chat_loaded = False
                self._atomic_chat_model_name = None
                actions.append(
                    {
                        "action": "unload_atomic_chat",
                        "success": True,
                        "models": unloaded,
                    }
                )

            # Step 1b: if ComfyUI is holding VRAM (~5.3 GB measured), offload it
            # first so Ollama has room to load the target model. Only when idle -
            # unloading mid-render would strand a running prompt.
            comfyui_blocked = self._comfyui_models_loaded and (
                self._comfyui_busy or not await _comfyui_is_idle()
            )
            if comfyui_blocked:
                logger.warning(
                    "VRAM Manager: ComfyUI is busy; cannot offload for Ollama "
                    "model load (target=%s). Load may OOM.",
                    model,
                )
            if self._comfyui_models_loaded and not comfyui_blocked:
                await self._offload_comfyui_models("Ollama model load", actions)

            # Step 1c: estimate KV cache headroom for the target model and warn
            # if loading it with the expected context would leave little room.
            kv_cache_mb = await self._estimate_and_log_kv_cache_headroom(
                model, context_tokens, actions
            )

            # Step 2: load the target model
            load_ok = await _load_model_for_backend(backend, model)
            if backend == "ollama":
                self._ollama_loaded = load_ok
                self._ollama_model_name = model if load_ok else None
            else:
                self._atomic_chat_loaded = load_ok
                self._atomic_chat_model_name = model if load_ok else None

            return {
                "success": load_ok,
                "backend": backend,
                "model": model,
                "actions": actions,
                "ollama_loaded": self._ollama_loaded,
                "atomic_chat_loaded": self._atomic_chat_loaded,
                "kv_cache_mb": kv_cache_mb,
            }

    async def _estimate_and_log_kv_cache_headroom(
        self, model: str, context_tokens: int | None, actions: list[dict[str, Any]]
    ) -> int:
        """Estimate KV cache VRAM for ``model`` at ``context_tokens`` and warn if tight.

        Appends a ``kv_cache_estimate`` action entry to ``actions``.
        Returns the estimated KV cache size in MB (0 if ``context_tokens`` is
        None or the model spec is unknown).
        """
        kv_cache_mb = 0
        if not context_tokens:
            return kv_cache_mb

        kv_cache_mb = self.estimate_kv_cache_mb(model, context_tokens)
        vram = await self.get_vram_status()
        free_mb = vram.get("free_mb", 0)
        needed = kv_cache_mb + KV_CACHE_HEADROOM_MB
        if free_mb < needed:
            logger.warning(
                "VRAM Manager: Target model %s needs ~%dMB KV cache at %d tokens "
                "but only %dMB free after offload; may OOM mid-generation.",
                model,
                kv_cache_mb,
                context_tokens,
                free_mb,
            )
        actions.append(
            {
                "action": "kv_cache_estimate",
                "model": model,
                "context_tokens": context_tokens,
                "kv_cache_mb": kv_cache_mb,
            }
        )
        return kv_cache_mb

    async def shutdown(self) -> None:
        """Shut down NVML and release GPU handles.

        Called on app shutdown to avoid leaking the NVML handle across
        process restarts.
        """
        if self._nvml_available:
            try:
                import pynvml

                pynvml.nvmlShutdown()
                self._nvml_available = False
                logger.debug("VRAM Manager: NVML shutdown complete")
            except Exception as exc:
                logger.debug("VRAM Manager: NVML shutdown failed: %s", exc)


vram_manager = VRAMManager()


__all__ = [
    "GPUWorkload",
    "GPUState",
    "VRAMManager",
    "vram_manager",
    "set_last_model_provider",
    "set_last_atomic_chat_model_provider",
    "_reload_ollama_models_sync",
    "_unload_ollama_models",
    "_reload_ollama_models",
    "_comfyui_queue_depth_sync",
    "_comfyui_is_idle_sync",
    "_unload_comfyui_models_sync",
]
