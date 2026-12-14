"""
VRAM manager: 3D generation lifecycle (begin/end 3D, ComfyUI offload).

Extracted from vram_manager.py (T-PLT-120), verbatim. Helpers
import from their home modules (vram_adapters etc.); tests patch
them on the module that looks them up (see _patch_vram_helpers in
the vram test files).
"""

from __future__ import annotations

import logging
from typing import Any

from .vram_adapters import (
    _load_model_for_backend,
    _reload_ollama_models,
    _sanitize_model_name,
    _unload_comfyui_models,
)
from .vram_providers import (
    _resolve_atomic_chat_model,
    _resolve_last_model,
)
from .vram_types import GPUWorkload

logger = logging.getLogger(__name__)


class Vram3DLifecycleMixin:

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
            self._ended_3d = False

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
                await self._offload_resident_backends(actions)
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

    async def end_3d_generation(self) -> dict[str, Any]:
        """
        Signal that 3D generation is complete.
        Reloads Ollama models if they were offloaded.
        Idempotent: a second call for the same workload is a no-op,
        so T-PLT-169's cancel path and the completion watcher can both
        call it safely without double-reloading.
        Returns:
            Dict with status and actions taken
        """
        async with self._lock:
            # Idempotency guard: if _ended_3d is True, this workload was
            # already ended by the watcher or a cancel path. Return early
            # to avoid double-reloading Ollama. Reset the flag when called
            # without a preceding begin_3d_generation (e.g. in error paths
            # or tests) so the full lifecycle runs.
            if not self._comfyui_busy:
                self._ended_3d = False
            if self._ended_3d:
                return {
                    "success": True,
                    "already_ended": True,
                    "actions": [],
                    "vram_after": await self.get_vram_status(),
                    "ollama_loaded": self._ollama_loaded,
                    "atomic_chat_loaded": self._atomic_chat_loaded,
                }

            logger.info("VRAM Manager: 3D generation complete")
            self._current_workload = GPUWorkload.IDLE
            self._comfyui_busy = False
            # Do NOT unconditionally set _comfyui_models_loaded = True here.
            # If ComfyUI was offloaded during this workload, its models are
            # still not resident (ComfyUI loads them lazily on the next
            # prompt). Setting the flag True would cause a later workload to
            # skip offloading ComfyUI even though its models are not resident.
            # The flag is corrected at the start of each workload by
            # sync_resident_state(), which queries ComfyUI's actual state.
            self._ended_3d = True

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
