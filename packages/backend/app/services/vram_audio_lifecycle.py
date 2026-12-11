"""
VRAM manager: Audio-analysis lifecycle (begin/end).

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


class VramAudioLifecycleMixin:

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
