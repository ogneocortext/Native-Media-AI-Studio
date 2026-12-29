"""
VRAM manager: Coordinated backend model switch + KV-cache headroom estimate.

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
    _unload_atomic_chat_models,
    _unload_ollama_models,
)
from .vram_config import get_vram_config

logger = logging.getLogger(__name__)


class VramModelSwitchMixin:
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
                # Clear only when the unload actually returned models
                # (T-PLT-136 contract): an empty return means the model
                # is still resident and the flag must keep tracking it.
                if unloaded:
                    self._ollama_loaded = False
                    self._ollama_model_name = None
                actions.append(
                    {
                        "action": "unload_ollama",
                        "success": bool(unloaded),
                        "models": unloaded,
                    }
                )

            if self._atomic_chat_loaded:
                unloaded = await _unload_atomic_chat_models()
                # Same contract as the Ollama branch above: on native
                # llama-server the unload returns [] and Bolt stays
                # resident, so the flag and name must keep tracking it.
                if unloaded:
                    self._atomic_chat_loaded = False
                    self._atomic_chat_model_name = None
                actions.append(
                    {
                        "action": "unload_atomic_chat",
                        "success": bool(unloaded),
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
        needed = kv_cache_mb + get_vram_config("KV_CACHE_HEADROOM_MB")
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
