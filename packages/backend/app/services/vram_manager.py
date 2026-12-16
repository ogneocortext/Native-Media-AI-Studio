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
    _comfyui_models_loaded,
    _comfyui_queue_depth_sync,
    _reload_ollama_models,
    _reload_ollama_models_sync,
    _sanitize_model_name,
    _unload_atomic_chat_models,
    _unload_comfyui_models,
    _unload_comfyui_models_sync,
    _unload_ollama_models,
)
from .vram_config import (
    COMFYUI_ADDON_HEADROOM_MB,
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
    set_last_atomic_chat_model_provider,
    set_last_model_provider,
)
from .vram_types import GPUState, GPUWorkload

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable
from .vram_3d_lifecycle import Vram3DLifecycleMixin
from .vram_audio_lifecycle import VramAudioLifecycleMixin
from .vram_lipsync_voice import VramLipsyncVoiceMixin
from .vram_model_switch import VramModelSwitchMixin
from .vram_music_lifecycle import VramMusicLifecycleMixin

logger = logging.getLogger(__name__)


# _sanitize_model_name lives in vram_adapters (imported above; the T-PLT-120
# split moved it so the lifecycle mixins can import it without a cycle).


class VRAMManager(
    Vram3DLifecycleMixin,
    VramMusicLifecycleMixin,
    VramLipsyncVoiceMixin,
    VramAudioLifecycleMixin,
    VramModelSwitchMixin,
):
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
        # Whether end_3d_generation has already run for the current workload.
        # Prevents double-reload when both the watcher and a cancel path
        # (T-PLT-169) call end for the same prompt.
        self._ended_3d: bool = False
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
        """Reconcile _ollama_loaded / _atomic_chat_loaded / _comfyui_models_loaded
        with backend reality.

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
            self._atomic_chat_model_name = atomic_resident[0] if atomic_resident else None

            # ComfyUI state: probe /system_stats to estimate whether its
            # models are resident. Only update the flag when the reading is
            # unambiguous (<10% used = not loaded, >30% used = likely loaded).
            # Leave the flag unchanged on ambiguous/unreachable readings so
            # a stale but directionally-correct flag is better than a wrong one.
            comfyui_state = await _comfyui_models_loaded()
            if comfyui_state is not None:
                self._comfyui_models_loaded = comfyui_state
                logger.debug(
                    "VRAM Manager: ComfyUI models_loaded synced to %s",
                    comfyui_state,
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
        # When ComfyUI models are resident, reserve headroom for addon models
        # (IP-Adapter, RIFE, CodeFormer, AnimateDiff motion module) that load
        # into ComfyUI's VRAM space.
        if self._comfyui_models_loaded:
            total_required += COMFYUI_ADDON_HEADROOM_MB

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
            self._mark_backends_unloaded(ollama_unloaded, ac_unloaded)
            result["offloaded"] = True
            result["models"] = {
                "ollama": ollama_unloaded,
                "atomic_chat": ac_unloaded,
            }
            result["free_mb"] = await self._poll_vram_after_offload(
                total_required, result["free_mb"]
            )
            if result["free_mb"] >= total_required:
                result["message"] = "Offloaded backend models to free VRAM"
                return result

        # ComfyUI holds ~5.3 GB measured on this 8 GB card. If Ollama/Atomic
        # Chat offloading wasn't enough, try offloading ComfyUI models (only
        # when ComfyUI is idle so we don't strand a running prompt).
        if await self._try_comfyui_offload(total_required, result):
            return result

        result["available"] = False
        result["message"] = (
            f"Insufficient VRAM: {result['free_mb']}MB free, {total_required}MB required "
            f"(workload {required_mb}MB + KV cache {kv_cache_mb}MB + headroom {KV_CACHE_HEADROOM_MB}MB)"
        )
        return result

        result["available"] = False

    async def _poll_vram_after_offload(self, required_mb: int, fallback_free_mb: int) -> int:
        """Poll VRAM briefly after an offload until the eviction lands.

        Ollama eviction is async: ``keep_alive=0`` returns before the
        memory is actually freed (measured 2026-12-11: an immediate
        recheck read 765MB free, seconds later 6474MB). A single
        immediate recheck therefore reports a successful offload as
        insufficient. Poll at ``VRAM_POLL_INTERVAL`` for up to ~8s,
        returning the latest free reading.
        """
        free_mb = fallback_free_mb
        for _ in range(8):
            recheck = await self.get_vram_status()
            free_mb = recheck.get("free_mb", recheck.get("memory_free_mb", free_mb))
            if free_mb >= required_mb:
                break
            await asyncio.sleep(self.VRAM_POLL_INTERVAL)
        return free_mb

    async def _offload_comfyui_if_idle(self, reason: str) -> dict[str, Any]:
        """Offload ComfyUI models if ComfyUI is idle (no running/queued prompts).

        ComfyUI holds ~5.3 GB measured on this 8 GB card when models are
        resident, so offloading it is usually the tier that actually
        unblocks a GPU workload. Never unload while ComfyUI is running a
        prompt -- that would strand the job.

        Returns the ComfyUI /free response dict, or a ``skipped`` entry
        when ComfyUI is busy or unreachable.
        """
        if self._comfyui_busy or not await _comfyui_is_idle():
            return {
                "success": False,
                "skipped": "busy_or_not_idle",
                "reason": reason,
            }
        return await _unload_comfyui_models()

    async def _try_comfyui_offload(self, total_required: int, result: dict[str, Any]) -> bool:
        """Try offloading ComfyUI models to free VRAM.

        ComfyUI holds ~5.3 GB measured on this 8 GB card. Only attempts when
        ComfyUI models are resident and ComfyUI is idle (no running/queued
        prompts), so we never strand a running prompt.

        Returns True if offloading freed enough VRAM (result is updated in
        place and caller should return early), False otherwise.
        """
        if not self._comfyui_models_loaded:
            return False
        comfy_result = await self._offload_comfyui_if_idle("preflight_check")
        if not comfy_result.get("success"):
            return False
        result["offloaded_comfyui"] = True
        result.setdefault("models", {})["comfyui"] = comfy_result
        result["free_mb"] = await self._poll_vram_after_offload(total_required, result["free_mb"])
        if result["free_mb"] >= total_required:
            result["message"] = "Offloaded backend models + ComfyUI to free VRAM"
            return True
        return False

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

    def _mark_backends_unloaded(self, ollama_unloaded: list[str], ac_unloaded: list[str]) -> None:
        """Clear residency flags only for backends actually unloaded.

        Atomic Chat on native llama-server (2.6.10+) has no unload API and
        returns ``[]``; clearing its flag anyway would lose track of the
        resident Bolt model (T-PLT-136).
        """
        if ollama_unloaded:
            self._ollama_loaded = False
        if ac_unloaded:
            self._atomic_chat_loaded = False

    async def _offload_resident_backends(self, actions: list[dict[str, Any]]) -> None:
        """Unload Ollama + Atomic Chat models; append the action record.

        The shared offload tier of every ``begin_*`` workload (T-PLT-138):
        flags are cleared only for backends that actually unloaded, via
        :meth:`_mark_backends_unloaded`.
        """
        ollama_unloaded = await _unload_ollama_models()
        ac_unloaded = await _unload_atomic_chat_models()
        self._mark_backends_unloaded(ollama_unloaded, ac_unloaded)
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
                self._mark_backends_unloaded(ollama_unloaded, ac_unloaded)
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
        # When ComfyUI models are resident, reserve headroom for addon models
        # (IP-Adapter, RIFE, CodeFormer, AnimateDiff motion module) that load
        # into ComfyUI's VRAM space.
        if self._comfyui_models_loaded:
            total_required += COMFYUI_ADDON_HEADROOM_MB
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
            self._mark_backends_unloaded(ollama_unloaded, ac_unloaded)
            result["offloaded"] = True
            result["models"] = {
                "ollama": ollama_unloaded,
                "atomic_chat": ac_unloaded,
            }
            result["free_mb"] = await self._poll_vram_after_offload(
                total_required, result["free_mb"]
            )
            if result["free_mb"] >= total_required:
                result["message"] = "Offloaded backend models to free VRAM for queued jobs"
                return result

        # ComfyUI holds ~5.3 GB measured on this 8 GB card. If Ollama/Atomic
        # Chat offloading wasn't enough, try offloading ComfyUI models (only
        # when ComfyUI is idle so we don't strand a running prompt).
        if await self._try_comfyui_offload(total_required, result):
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
    # Kept bound here (core methods look these up in this module's
    # globals; lifecycle mixins import them from vram_adapters under
    # their own globals - tests patch both lookup sites, see
    # _patch_vram_helpers in the vram test files).
    "_comfyui_is_idle",
    "_unload_comfyui_models",
    "_sanitize_model_name",
    "Vram3DLifecycleMixin",
    "VramMusicLifecycleMixin",
    "VramLipsyncVoiceMixin",
    "VramAudioLifecycleMixin",
    "VramModelSwitchMixin",
]
