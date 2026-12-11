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
    _unload_atomic_chat_models,
    _unload_comfyui_models,
    _unload_ollama_models,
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
                # Only clear flags for backends whose models were actually
                # unloaded. Atomic Chat on native llama-server (2.6.10+) has no
                # unload API, so _unload_atomic_chat_models returns [] and its
                # model stays resident -- clearing the flag here would lose
                # track of it and let Ollama be reloaded on top, OOMing the
                # 8 GB card.
                if ollama_unloaded:
                    self._ollama_loaded = False
                if ac_unloaded:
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
