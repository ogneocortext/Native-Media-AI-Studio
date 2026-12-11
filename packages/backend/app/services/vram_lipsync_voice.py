"""
VRAM manager: Lip-sync and voice-synthesis lifecycles (begin/end pairs).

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
    _unload_ollama_models,
)
from .vram_providers import (
    _resolve_atomic_chat_model,
    _resolve_last_model,
)
from .vram_types import GPUWorkload

logger = logging.getLogger(__name__)


class VramLipsyncVoiceMixin:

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
