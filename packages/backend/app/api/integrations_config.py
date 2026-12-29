"""
Integrations API - for external service integration.
"""

import asyncio
import json
import logging
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..adapters.registry import adapter_registry
from ..core.config import PROJECT_ROOT, config
from ..core.urls import backend_events_url, backend_ws_url, go_dashboard_url, port_from_url
from ..services.vram_config import get_all_vram_config, set_vram_config

logger = logging.getLogger(__name__)

# Router without prefix - included by main integrations.py with prefix "/api/integrations"
router = APIRouter(tags=["Integrations-Config"])

CONFIG_PORTS_PATH = PROJECT_ROOT / "config" / "ports.json"


@router.get("/")
async def list_integrations() -> dict:
    """List available integrations"""
    return {
        "integrations": [
            {"name": "comfyui", "type": "workflow", "display": "ComfyUI"},
            {"name": "ollama", "type": "llm", "display": "Ollama"},
        ]
    }


# Models reserved for specific tasks. These should NOT appear in the general
# chat dropdown unless explicitly allowed. Each entry maps a task to the
# preferred model name and the engine that serves it.
TASK_MODEL_ROUTES: dict[str, dict[str, str]] = {
    "embeddings": {
        "engine": "ollama",
        "model": config.embedding_model
        if hasattr(config, "embedding_model")
        else "nomic-embed-text",
        "reason": "Dedicated embedding model for retrieval-augmented generation",
    },
    "reranker": {
        "engine": "ollama",
        "model": "qllama/bge-reranker-v2-m3",
        "reason": "Cross-encoder reranker for retrieval precision",
    },
    "chat": {
        "engine": "ollama",
        "model": config.default_model if hasattr(config, "default_model") else "gemma4:e2b-it-qat",
        "reason": "General-purpose chat model",
    },
    "visualizer": {
        "engine": "ollama",
        "model": "gemma4:e2b-it-qat",
        "reason": "Visualizer preset generation",
    },
}

# Model capabilities that should NOT appear in the chat dropdown (task-only models)
EXCLUDED_FROM_CHAT = {"embed", "rerank", "embedding", "reranker"}


@router.get("/models/unified")
async def get_unified_models(*, verified_only: bool = False) -> dict:
    """
    Unified model listing across all inference engines (Ollama + Atomic Chat).

    Returns models from both engines with a ``source`` field indicating
    which engine serves each model. Ollama models include capability
    flags (tools, vision, thinking) and VRAM estimates. Atomic Chat
    reports its single resident model discovered via /v1/models.

    Task-only models (embeddings, reranker) are included with
    ``chat_eligible=false`` so the frontend can filter them from the
    general chat dropdown while still exposing them for task-specific
    routing.
    """
    result: dict[str, list[dict]] = {
        "ollama": [],
        "atomic_chat": [],
    }

    # ---- Ollama models ----
    try:
        from ..core import ollama_client as _oc

        entries = await _oc.list_models(timeout=10)
        if entries:
            # Deduplicate by model name
            seen = set()
            unique_entries = []
            for m in entries:
                name = m.get("name", "")
                if name and name not in seen:
                    seen.add(name)
                    unique_entries.append(m)

            resolved = await _oc.resolve_capabilities_for_entries(unique_entries, timeout=10)
            for m in unique_entries:
                name = m.get("name", "")
                if not name:
                    continue
                caps = resolved.get(name) or []
                capability_set = set(caps)
                tool_capable = "tools" in capability_set

                verified, verify_info = is_model_verified(name)

                # Determine task eligibility: exclude embedding/reranker models
                # from the general chat dropdown
                name_lower = name.lower()
                chat_eligible = (
                    not any(kw in name_lower for kw in EXCLUDED_FROM_CHAT)
                    if not verified_only
                    else verified
                )

                result["ollama"].append(
                    {
                        "source": "ollama",
                        "id": name,
                        "name": name,
                        "size": m.get("size", 0),
                        "digest": m.get("digest", ""),
                        "capabilities": caps,
                        "supports_tools": tool_capable,
                        "supports_vision": "vision" in capability_set,
                        "supports_thinking": "thinking" in capability_set,
                        "supports_embedding": "embed" in capability_set,
                        "supports_rerank": "rerank" in capability_set,
                        "vram_required": _oc.estimate_model_vram_mb(name, m.get("size", 0)),
                        "is_available": True,
                        "verified": verified,
                        "verified_features": verify_info.get("verified_features", []),
                        "performance": verify_info.get("performance", {}),
                        "verification_notes": verify_info.get("notes", ""),
                        "broken_reason": verify_info.get("broken_reason", ""),
                        "chat_eligible": chat_eligible,
                        "task_routes": [
                            task
                            for task, route in TASK_MODEL_ROUTES.items()
                            if route["model"] == name
                        ],
                    }
                )
    except Exception as e:
        logger.warning("Unified models: Ollama listing failed: %s", e)

    # ---- Atomic Chat model ----
    try:
        adapter = adapter_registry.get_adapter("atomic-chat")
        if adapter is None:
            from .atomic_chat import AtomicChatAdapter

            adapter = AtomicChatAdapter(config.atomic_chat_url, mock_mode=False)
        ac_models = await adapter._discover_model()
        if ac_models:
            result["atomic_chat"].append(
                {
                    "source": "atomic-chat",
                    "id": ac_models,
                    "name": ac_models,
                    "size": 0,
                    "digest": "",
                    "capabilities": ["chat", "tools"],
                    "supports_tools": True,
                    "supports_vision": False,
                    "supports_thinking": False,
                    "supports_embedding": False,
                    "supports_rerank": False,
                    "vram_required": 0,
                    "is_available": True,
                    "verified": True,
                    "verified_features": ["chat", "tools"],
                    "performance": {},
                    "verification_notes": "Atomic Chat resident model",
                    "broken_reason": "",
                    "chat_eligible": True,
                    "task_routes": [],
                }
            )
    except Exception as e:
        logger.warning("Unified models: Atomic Chat discovery failed: %s", e)

    total = len(result["ollama"]) + len(result["atomic_chat"])
    return {
        "models": result["ollama"] + result["atomic_chat"],
        "by_source": result,
        "count": total,
    }


@router.get("/models/task-routes")
async def get_task_model_routes() -> dict:
    """
    Get task-specific model routing configuration.

    Returns which model serves each task (embeddings, reranker, chat,
    visualizer) and which engine serves it. Frontend can use this to
    display task-specific model selectors or to understand routing.
    """
    return {"routes": TASK_MODEL_ROUTES, "excluded_from_chat": sorted(EXCLUDED_FROM_CHAT)}


async def ensure_vram_available(required_mb: int = 4096) -> dict:
    """Advisory VRAM preflight for request handlers.

    Delegates to ``vram_manager.preflight_check``, which is read-only with
    respect to workload state. Using ``begin_3d_generation`` here would mark
    ComfyUI busy / set workload=RENDER_3D with no matching
    ``end_3d_generation`` cleanup (these call sites only enqueue work), leaving
    the VRAM manager permanently reporting a 3D render in flight.
    """
    try:
        from ..services.vram_manager import vram_manager

        return await vram_manager.preflight_check(required_mb)
    except Exception as exc:
        logger.warning("VRAM check failed: %s", exc)
        return {
            "available": True,
            "free_mb": 0,
            "total_mb": 0,
            "required_mb": required_mb,
            "offloaded": False,
            "message": "VRAM check unavailable -- proceeding",
        }


@router.get("/system-resources")
async def get_system_resources() -> dict:
    """Get current system resources including GPU, CPU, RAM, and Ollama status."""
    import psutil

    from ..services.subprocess_runner import run_subprocess_thread

    resources = {
        "gpu_name": "",
        "gpu_memory_total": 0,
        "gpu_memory_used": 0,
        "gpu_memory_free": 0,
        "gpu_utilization": 0,
        "cpu_percent": 0,
        "ram_total": 0,
        "ram_used": 0,
        "ram_free": 0,
        "ollama_available": False,
        "ollama_models": [],
    }

    try:
        # nvidia-smi is a blocking external call and this endpoint is polled
        # by the dashboard -- run it in a thread so the event loop (and the
        # SSE health stream) stays responsive.
        result = await run_subprocess_thread(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0 and result.stdout.strip():
            parts = result.stdout.strip().split(", ")
            resources["gpu_name"] = parts[0] if len(parts) > 0 else ""
            resources["gpu_memory_total"] = int(parts[1]) if len(parts) > 1 else 0
            resources["gpu_memory_used"] = int(parts[2]) if len(parts) > 2 else 0
            resources["gpu_memory_free"] = int(parts[3]) if len(parts) > 3 else 0
            resources["gpu_utilization"] = int(parts[4]) if len(parts) > 4 else 0
    except Exception:
        pass

    try:
        # psutil.cpu_percent(interval=...) blocks for the interval -- this
        # endpoint is polled, so keep it off the loop too.
        resources["cpu_percent"] = int(await asyncio.to_thread(psutil.cpu_percent, 0.1))
        ram = psutil.virtual_memory()
        resources["ram_total"] = ram.total // (1024 * 1024)
        resources["ram_used"] = ram.used // (1024 * 1024)
        resources["ram_free"] = ram.available // (1024 * 1024)
    except Exception:
        pass

    try:
        from ..core import ollama_client as _oc

        models = await _oc.list_models(timeout=5)
        if models is not None:
            resources["ollama_available"] = True
            resources["ollama_models"] = [
                {"name": m.get("name", ""), "size": m.get("size", 0)} for m in models
            ]
    except Exception:
        pass

    return resources


@router.get("/visualization-presets")
async def get_visualization_presets() -> dict:
    """Get all saved visualization presets."""
    from ..core.database import get_all_visualization_presets

    presets = get_all_visualization_presets()
    return {"presets": presets, "count": len(presets)}


# ------------------------------------------------------------------------------
# Model Verification -- Known working models from empirical testing (2026-10-07)
# ------------------------------------------------------------------------------

# Models verified to work correctly with all features (chat, tools, vision, blender)
VERIFIED_WORKING_MODELS = {
    # Text/Chat - fastest and most reliable
    "gemma4:e2b-it-qat": {
        "verified": True,
        "verified_features": ["chat", "tools", "vision", "blender", "visualizer"],
        "performance": {"tokens_per_sec": 104, "vision_latency_sec": 27},
        "notes": "Fastest overall; works for all features",
    },
    # Vision: gemma4:e2b-it-qat (above) is the verified vision model.
    # qwen3-vl-optimized and gemma4-vision-optimized were deleted -
    # qwen3-vl hits the Ollama #17978 reasoning-loop bug (empty content)
    # and gemma4-vision-optimized ran 95 s per audit. See BROKEN_MODELS.
    "bonsai-2:9b": {
        "verified": True,
        "verified_features": ["chat", "vision"],
        "performance": {"tokens_per_sec": 0},
        "notes": (
            "Prism ML ternary ~9B (3.2 GB, arch qwen35). Verified 2026-11-29: "
            "backend /ollama/chat PONG, skill-routing eval 39/40 (97.5%, best "
            "local), vision probe on Room screenshot, bounded scout summary "
            "accurate. Tools advertised by Ollama but the tool-call loop is "
            "unverified — treat tool use as best-effort. See "
            "tools/evals/results-2026-11-29.md."
        ),
    },
    "bonsai-2:4b": {
        "verified": True,
        "verified_features": ["chat", "vision"],
        "performance": {"tokens_per_sec": 0},
        "notes": (
            "Prism ML ternary ~4B (1.6 GB, arch qwen35). Verified 2026-11-29: "
            "backend /ollama/chat PONG, skill-routing eval 35/40 (87.5%, ties "
            "llama3.1:8b at a third the size). Cheaper/faster sibling of "
            "bonsai-2:9b; over-triggers on negative prompts. Tools advertised "
            "but the tool-call loop is unverified. See "
            "tools/evals/results-2026-11-29.md."
        ),
    },
    "llama3.1:8b": {
        "verified": True,
        "verified_features": ["chat"],
        "notes": (
            "Chat verified 2026-11-29 via backend /ollama/chat PONG. "
            "Best general reasoner of the standard quants; skill-routing "
            "eval 87.5%. No vision."
        ),
    },
    "qwen3.5:4b": {
        "verified": True,
        "verified_features": ["chat", "vision"],
        "notes": (
            "Chat verified 2026-11-29 via backend /ollama/chat PONG. "
            "Core pipeline model (storyboard JSON, vision fallback, "
            "ComfyUI preferred). Routing eval 82.5%."
        ),
    },
    "llama3.2:3b": {
        "verified": True,
        "verified_features": ["chat"],
        "notes": (
            "Chat verified 2026-11-29 via backend /ollama/chat PONG. "
            "Pipeline fallback only — routing eval 65%, never a router."
        ),
    },
    "qwen3-vl:4b-instruct": {
        "verified": True,
        "verified_features": ["chat", "vision"],
        "notes": (
            "Chat verified 2026-11-29 via backend /ollama/chat PONG. "
            "Heavyweight vision QA model (owner pull for character review); "
            "independently confirmed full-body reads where gemma4 softened."
        ),
    },
    "hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0": {
        "verified": True,
        "verified_features": ["chat"],
        "notes": (
            "Chat verified 2026-11-29 via backend /ollama/chat PONG "
            "(99 s cold). Extreme-quant 27B: ~23 tok/s, ~7.6 GB resident — "
            "batch/offline reasoning only, nothing else shares the card. "
            "Routing eval 87.5%. See hardware-verified-models.md §8."
        ),
    },
    "llamacpp:94c2d4e5": {  # partial match for llama.cpp vision models
        "verified": True,
        "verified_features": ["chat", "vision"],
        "performance": {"tokens_per_sec": 0, "vision_latency_sec": 11},
        "notes": "Good llama.cpp vision variant",
    },
}

# Models with known issues - should be hidden or warned
BROKEN_MODELS = {
    "qwen3-vl:2b": {"reason": "timeout, thinking-only output"},
    "qwen3-vl:4b": {"reason": "timeout >120s"},
    # minicpm-v is NOT broken for vision anymore: the /api/vision and
    # Ollama generate/chat timeouts were raised 120s -> 300s
    # (2026-10-11) after measuring a 183-254 s cold load on 8 GB
    # VRAM. It stays out of chat selectors because it is
    # vision-only (no tools/thinking) and slow to cold-load.
    # Deleted 2026-10-22: too big for GTX 1070 Ti 8 GB VRAM (6.5 GB safe budget)
    # Do not re-download until GPU upgrade.
    "glm-4.7-flash:latest": {"reason": "18 GB model -- far exceeds 8 GB VRAM; OOM on load"},
    "qwen3.5:9b": {
        "reason": "9B model, ~9-10 GB VRAM est. -- exceeds 6.5 GB safe budget; OOM risk"
    },
    "minicpm-v:8b": {
        "reason": "8B model, ~7.7 GB VRAM est. -- exceeds 6.5 GB safe budget; was vision-only fallback"
    },
    "minicpm-v:latest": {"reason": "alias tag for minicpm-v:8b; deleted with it"},
    "openbmb/minicpm-v4.6:q4_K_M": {"reason": "invalid Blender API output"},
}


def is_model_verified(name: str) -> tuple[bool, dict]:
    """Check if a model is verified working and return verification info."""
    # Exact match
    if name in VERIFIED_WORKING_MODELS:
        return True, VERIFIED_WORKING_MODELS[name]
    # Partial match for llama.cpp models with hash suffixes — scoped to
    # the llamacpp key only: an unscoped prefix match let "bonsai-2:4b"
    # inherit "bonsai-2:9b"'s verification (and would do the same for
    # bonsai-2:27b, which does not fit this card).
    for key, info in VERIFIED_WORKING_MODELS.items():
        if key.startswith("llamacpp:") and name.startswith("llamacpp"):
            return True, info
    # Check if known broken
    if name in BROKEN_MODELS:
        return False, {"verified": False, "broken_reason": BROKEN_MODELS[name]["reason"]}
    # Unknown model - not verified
    return False, {"verified": False, "broken_reason": "not_tested"}


def _describe_model(m: dict, resolved: dict[str, list[str] | None], oc) -> dict:
    """One model row for /ollama/models.

    Reports what the model can actually do. This used to collapse to
    ["chat","tools"] or ["chat"], which threw away vision, thinking and audio - so a
    vision model was indistinguishable from a text one and callers could not filter
    a picker correctly. On Ollama 0.35.x both /api/tags and /api/show carry
    authoritative capabilities, with /api/show as the fallback for servers that omit
    the field.
    """
    name = m.get("name", "")
    caps = resolved.get(name) or oc.normalize_capabilities(m.get("capabilities")) or ["chat"]
    capability_set = set(caps)
    tool_capable = "tools" in capability_set

    # Get verification status
    verified, verify_info = is_model_verified(name)

    return {
        "id": name,
        "model_name": name,
        "model_size": m.get("size", 0),
        "model_digest": m.get("digest", ""),
        "is_tool_capable": tool_capable,
        "vram_required": oc.estimate_model_vram_mb(name, m.get("size", 0)),
        "is_available": True,
        "capabilities": caps,
        "supports_tools": tool_capable,
        "supports_vision": "vision" in capability_set,
        "supports_thinking": "thinking" in capability_set,
        # Verification fields
        "verified": verified,
        "verified_features": verify_info.get("verified_features", []),
        "performance": verify_info.get("performance", {}),
        "verification_notes": verify_info.get("notes", ""),
        "broken_reason": verify_info.get("broken_reason", ""),
    }


@router.get("/ollama/models", operation_id="get_ollama_models_alias")
@router.get("/ollama-models", operation_id="get_config_ollama_models")
async def get_ollama_models(*, verified_only: bool = False) -> dict:
    """Get available Ollama models with capability info and VRAM requirements.

    Args:
        verified_only: If true, only return models verified to work correctly
    """
    try:
        from ..core import ollama_client as _oc

        entries = await _oc.list_models(timeout=10)
        if entries is None:
            return {"models": [], "count": 0}

        # Deduplicate by model name (Ollama sometimes returns duplicates)
        seen = set()
        unique_entries = []
        for m in entries:
            name = m.get("name", "")
            if name and name not in seen:
                seen.add(name)
                unique_entries.append(m)

        resolved = await _oc.resolve_capabilities_for_entries(unique_entries, timeout=10)
        models = [_describe_model(m, resolved, _oc) for m in unique_entries]

        # Persist discovered models to the ollama_models table so that
        # get_available_ollama_models() (used for VRAM-aware model selection)
        # has data even when the /ollama-models endpoint path isn't hit.
        from ..core.ollama import save_ollama_model

        for m in models:
            try:
                save_ollama_model(m)
            except Exception:
                pass

        if verified_only:
            models = [m for m in models if m.get("verified", False)]

        return {
            "models": models,
            "count": len(models),
        }
    except Exception as e:
        return {"models": [], "count": 0, "error": str(e)}


@router.get("/{service_name}")
async def get_integration(service_name: str) -> dict:
    """Get integration details"""
    adapter = adapter_registry.get(service_name)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown service: {service_name}")

    return {
        "name": adapter.name,
        "status": adapter.get_status().value,
        "url": adapter.base_url,
        "mock_mode": adapter.is_mock_mode(),
    }


@router.get("/atomic-chat/status")
async def get_atomic_chat_status() -> dict:
    """Health-check the Atomic Chat OpenAI-compatible endpoint."""
    # Try the dedicated atomic-chat adapter first
    adapter = adapter_registry.get_adapter("atomic-chat")
    if adapter is not None:
        healthy = await adapter.health_check()
        return {
            "reachable": healthy,
            "model": getattr(adapter, "get_last_model", lambda: None)(),
            "reason": None if healthy else "Health check failed",
        }

    # Fallback: probe via Ollama adapter's base_url if Atomic Chat shares it
    adapter = adapter_registry.get_adapter("ollama")
    if adapter is None:
        raise HTTPException(status_code=503, detail="No inference adapter available")
    # Check if base_url points to Atomic Chat (port 1337 typically)
    base_url = getattr(adapter, "base_url", None) or ""
    if "1337" in base_url or "atomic" in base_url.lower():
        healthy = await adapter.health_check()
        return {
            "reachable": healthy,
            "model": getattr(adapter, "get_last_model", lambda: None)(),
            "reason": None if healthy else "Health check failed",
        }

    raise HTTPException(status_code=501, detail="Atomic Chat probe not supported")


@router.get("/config/mock-mode")
async def get_mock_mode() -> dict:
    """Get current mock mode status"""
    return {
        "mock_mode": adapter_registry.is_mock_mode(),
        "env_override": os.getenv("MOCK_GENERATION", "false").lower() == "true",
    }


@router.post("/config/mock-mode")
async def set_mock_mode(*, enabled: bool) -> dict:
    """Enable or disable mock mode for all adapters"""
    adapter_registry.set_mock_mode(enabled=enabled)
    return {
        "mock_mode": enabled,
        "message": f"Mock mode {'enabled' if enabled else 'disabled'}. Changes take effect on next health check.",
    }


class SettingsUpdateRequest(BaseModel):
    """Request to update application settings"""

    comfyui_url: str | None = None
    ollama_url: str | None = None
    atomic_chat_url: str | None = None
    atomic_chat_enabled: bool | None = None
    log_level: str | None = None
    max_queue_workers: int | None = None
    default_workflow: str | None = None
    output_node_id: str | None = None
    default_model: str | None = None
    show_nsfw: bool | None = None
    blender_exe: str | None = None
    comfyui_output_dir: str | None = None


@router.get("/config/settings")
async def get_settings() -> dict:
    """Get current application settings"""
    from ..core.config import config

    return {
        "comfyui_url": config.comfyui_url,
        "ollama_url": config.ollama_url,
        "atomic_chat_url": config.atomic_chat_url,
        "atomic_chat_enabled": config.atomic_chat_enabled,
        "log_level": config.log_level,
        "max_queue_workers": config.max_queue_workers,
        "backend_port": config.backend_port,
        "frontend_port": config.frontend_port,
        "default_model": config.default_model,
        "default_workflow": config.default_workflow,
        "output_node_id": config.output_node_id,
        # Visibility gate for NSFW-flagged media. False (the default) keeps
        # flagged items out of every list response.
        "show_nsfw": config.show_nsfw,
        # Read-only display value for the Settings page (repo-relative when
        # possible, matching how save_config persists it).
        "output_dir": _display_output_dir(),
        # Empty string means "unset" — the UI shows a blank field and the
        # backend falls back to auto-discovery (Blender) or <ComfyUI>/output.
        "blender_exe": str(config.blender_exe) if config.blender_exe else "",
        "comfyui_output_dir": (str(config.comfyui_output_dir) if config.comfyui_output_dir else ""),
    }


class VRAMSettingsUpdateRequest(BaseModel):
    """Request to update VRAM configuration values at runtime."""

    VRAM_WARNING: float | None = None
    VRAM_CRITICAL: float | None = None
    VRAM_AVAILABLE: float | None = None
    MIN_VRAM_FOR_3D: float | None = None
    MIN_VRAM_FOR_MUSIC: float | None = None
    MIN_VRAM_FOR_AUDIO: float | None = None
    MIN_VRAM_FOR_LIPSYNC: float | None = None
    MIN_VRAM_FOR_VOICE: float | None = None
    MIN_SYSTEM_RAM_FOR_OFFLOAD: float | None = None
    MAX_SYSTEM_RAM_PERCENT: float | None = None
    VRAM_WAIT_TIMEOUT: float | None = None
    VRAM_POLL_INTERVAL: float | None = None
    KV_CACHE_HEADROOM_MB: float | None = None
    COMFYUI_ADDON_HEADROOM_MB: float | None = None
    KV_CACHE_DEFAULT_QUANT: str | None = None


@router.get("/config/vram-settings")
async def get_vram_settings() -> dict:
    """Get current VRAM configuration values.

    Returns both the effective value (runtime override or default) for each
    configurable VRAM key. Changes made via POST take effect immediately
    without restart.
    """
    return {"vram_settings": get_all_vram_config()}


@router.post("/config/vram-settings")
async def update_vram_settings(req: VRAMSettingsUpdateRequest) -> dict:
    """Update VRAM configuration values at runtime.

    Only the provided fields are updated. Changes take effect immediately
    for code that reads via get_vram_config() (vram_manager, vram_monitor,
    etc.). Values are type-checked against each key's expected type.
    """
    updates: dict[str, float | str] = {}
    for field_name in req.model_fields:
        value = getattr(req, field_name)
        if value is None:
            continue
        set_vram_config(field_name, value)
        updates[field_name] = value
    return {"updated": updates, "vram_settings": get_all_vram_config()}


def _display_output_dir() -> str:
    try:
        return str(config.output_dir.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(config.output_dir)


def _set_blender_exe(raw: str) -> None:
    """Apply a blender_exe override. Empty clears it (auto-discovery resumes)."""
    candidate = raw.strip()
    if not candidate:
        config.blender_exe = None
        return
    exe = Path(candidate)
    if not exe.is_absolute():
        exe = PROJECT_ROOT / exe
    if not exe.exists():
        raise HTTPException(
            status_code=422,
            detail=f"Blender executable not found: {candidate}",
        )
    config.blender_exe = exe


def _set_comfyui_output_dir(raw: str) -> None:
    """Apply a comfyui_output_dir override. Empty clears it.

    Unlike blender_exe the directory may not exist until ComfyUI runs, so only
    the shape is validated, not existence. Relative paths resolve against the
    repo root, matching how save_config persists output_dir.
    """
    candidate = raw.strip()
    if not candidate:
        config.comfyui_output_dir = None
        return
    out_dir = Path(candidate)
    config.comfyui_output_dir = out_dir if out_dir.is_absolute() else PROJECT_ROOT / out_dir


def _propagate_runtime_settings(req: "SettingsUpdateRequest") -> None:
    """Push live-applicable settings into already-constructed adapters.

    Adapters capture ``base_url``/``_default_model`` at construction and are
    cached in the registry, so without this a Settings change would only take
    effect on restart. ``config.*`` reads (``urls.*`` helpers, API handlers)
    already see the new values immediately.
    """
    try:
        if req.default_model is not None:
            for name in ("ollama", "atomic-chat"):
                adapter = adapter_registry.get_adapter(name)
                set_default = getattr(adapter, "set_default_model", None)
                if adapter is not None and callable(set_default):
                    set_default(req.default_model)
        for field, adapter_name in (
            ("comfyui_url", "comfyui"),
            ("ollama_url", "ollama"),
            ("atomic_chat_url", "atomic-chat"),
        ):
            value = getattr(req, field)
            if value is None:
                continue
            adapter = adapter_registry.get_adapter(adapter_name)
            # mock://internal adapters have no real endpoint to re-point.
            if adapter is not None and getattr(adapter, "base_url", None) not in (
                None,
                "mock://internal",
            ):
                adapter.base_url = value.rstrip("/")
    except Exception as exc:
        logger.warning("Runtime settings propagation failed: %s", exc)


@router.post("/config/settings")
async def update_settings(req: SettingsUpdateRequest) -> dict:
    """Update application settings and persist to config/settings.json"""
    from ..core.config import config, save_config

    updates = {}
    if req.comfyui_url is not None:
        config.comfyui_url = req.comfyui_url
        updates["comfyui_url"] = req.comfyui_url
    if req.ollama_url is not None:
        config.ollama_url = req.ollama_url
        updates["ollama_url"] = req.ollama_url
    if req.atomic_chat_url is not None:
        config.atomic_chat_url = req.atomic_chat_url
        updates["atomic_chat_url"] = req.atomic_chat_url
    if req.atomic_chat_enabled is not None:
        config.atomic_chat_enabled = req.atomic_chat_enabled
        updates["atomic_chat_enabled"] = req.atomic_chat_enabled
    if req.log_level is not None:
        try:
            from ..core.logging_config import apply_log_level

            config.log_level = apply_log_level(req.log_level)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid log_level '{req.log_level}'. Use one of DEBUG, INFO, WARNING, ERROR, CRITICAL.",
            ) from exc
        updates["log_level"] = config.log_level
    if req.max_queue_workers is not None:
        config.max_queue_workers = req.max_queue_workers
        updates["max_queue_workers"] = req.max_queue_workers
    if req.default_model is not None:
        config.default_model = req.default_model
        updates["default_model"] = req.default_model
    if req.default_workflow is not None:
        config.default_workflow = req.default_workflow
        updates["default_workflow"] = req.default_workflow
    if req.output_node_id is not None:
        config.output_node_id = req.output_node_id
        updates["output_node_id"] = req.output_node_id
    if req.show_nsfw is not None:
        # Visibility only: the next list request re-reads this, so the change
        # takes effect without a restart and without touching any file.
        config.show_nsfw = req.show_nsfw
        updates["show_nsfw"] = req.show_nsfw
    if req.blender_exe is not None:
        _set_blender_exe(req.blender_exe)
        updates["blender_exe"] = str(config.blender_exe) if config.blender_exe else None
    if req.comfyui_output_dir is not None:
        _set_comfyui_output_dir(req.comfyui_output_dir)
        updates["comfyui_output_dir"] = (
            str(config.comfyui_output_dir) if config.comfyui_output_dir else None
        )

    _propagate_runtime_settings(req)
    save_config(config)
    return {
        "updated": updates,
        "message": "Settings saved. Restart may be required for some changes.",
    }


class TestConnectionRequest(BaseModel):
    """Probe a user-entered service URL directly.

    Unlike ``GET /{service}`` (which reports the configured adapter's
    status), this tests the URL typed into the Settings page before it is
    saved, so "Test Connection" means what it says.
    """

    service: str  # comfyui | ollama | atomic_chat
    url: str


# Cheap read-only endpoints that prove "a service answered", per adapter.
_PROBE_PATHS = {
    "comfyui": "/system_stats",
    "ollama": "/api/tags",
    "atomic_chat": "/v1/models",
}


@router.post("/config/test-connection")
async def test_connection(req: TestConnectionRequest) -> dict:
    """HTTP-probe a service URL with a short timeout.

    Any HTTP response counts as reachable — a 401 from Atomic Chat still
    proves the endpoint is up (it just wants an API key). Network-level
    failures (refused, DNS, timeout) report unreachable.
    """
    import urllib.error
    import urllib.request

    path = _PROBE_PATHS.get(req.service)
    if path is None:
        raise HTTPException(status_code=422, detail=f"Unknown service: {req.service}")
    url = req.url.strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail="url must start with http:// or https://")
    target = f"{url}{path}"

    def _probe() -> int | None:
        try:
            with urllib.request.urlopen(target, timeout=5) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            # The server answered — reachable, even if the status is an error.
            return exc.code
        except Exception:
            return None

    status = await asyncio.to_thread(_probe)
    return {
        "service": req.service,
        "url": url,
        "reachable": status is not None,
        "status_code": status,
    }


@router.get("/config/ports")
async def get_ports_config() -> dict:
    """Serve the resolved port configuration written by the port manager.

    Frontend consumers should call this endpoint first; it always reflects
    the backend's actual bound ports.  Falls back to the static
    ``config/ports.json`` file when the port manager has not yet run.
    """
    if CONFIG_PORTS_PATH.exists():
        try:
            with open(CONFIG_PORTS_PATH) as f:
                return json.load(f)
        except Exception as exc:
            logger.warning("Failed to read ports config: %s", exc)

    # Minimal fallback derived from the central config so values never drift.
    from ..core.config import config

    return {
        "backend_port": config.backend_port,
        "frontend_port": config.frontend_port,
        "ws_port": config.ws_port,
        "ws_url": backend_ws_url(),
        "events_url": backend_events_url(),
        "sse_url": backend_events_url(),
        "dashboard_port": port_from_url(go_dashboard_url(), 3847),
        "dashboard_url": go_dashboard_url(),
    }
