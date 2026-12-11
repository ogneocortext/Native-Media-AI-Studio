"""
VRAM manager: Music generation lifecycle (begin/end music, Atomic Chat reload).

Extracted from vram_manager.py (T-PLT-120), verbatim. Helpers
import from their home modules (vram_adapters etc.); tests patch
them on the module that looks them up (see _patch_vram_helpers in
the vram test files).
"""

from __future__ import annotations

import logging
from typing import Any

from .vram_adapters import (
    _comfyui_is_idle,
    _load_model_for_backend,
    _reload_ollama_models,
    _unload_atomic_chat_models,
    _unload_ollama_models,
)
from .vram_providers import (
    _resolve_atomic_chat_model,
    _resolve_ollama_model,
)
from .vram_types import GPUWorkload

logger = logging.getLogger(__name__)


class VramMusicLifecycleMixin:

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
                # Only clear flags for backends whose models were actually
                # unloaded (Atomic Chat on native llama-server has no unload API).
                if ollama_unloaded:
                    self._ollama_loaded = False
                if ac_unloaded:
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
