"""Regression tests for the VRAM manager's Ollama offload/reload cycle.

Guards a previously-shipped bug: ``end_3d_generation`` referenced ``_cfg2``
after the config import was removed during a refactor, so reloading Ollama
after a 3D render raised ``NameError`` instead of reloading the model.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import vram_manager as vram_module  # noqa: E402


@pytest.fixture(autouse=True)
def _restore_manager_state():
    """begin_*/end_* mutate the module-level manager singleton in place.

    monkeypatch only undoes attributes the test patched itself; flags the
    code under test flips internally (_current_workload, _comfyui_busy,
    _music_gen_running, ...) would otherwise leak into the next test.
    Snapshot and restore them around every test in this module.
    """
    manager = vram_module.vram_manager
    attrs = (
        "_current_workload",
        "_comfyui_busy",
        "_ollama_loaded",
        "_atomic_chat_loaded",
        "_music_gen_running",
        "_ollama_model_name",
        "_atomic_chat_model_name",
        "_comfyui_models_loaded",
    )
    missing = object()
    saved = {a: getattr(manager, a, missing) for a in attrs}
    yield
    for attr, value in saved.items():
        if value is missing:
            if hasattr(manager, attr):
                delattr(manager, attr)
        else:
            setattr(manager, attr, value)


def _patch_vram_helpers(monkeypatch, name, fake):
    """Patch a vram_adapters helper wherever the code under test looks it up.

    Since the T-PLT-120 split, lifecycle methods live in per-workload
    mixin modules that import helpers from vram_adapters under their own
    module globals, while core methods read vram_manager's globals.
    Patching only one module would silently miss the other lookup site.
    """
    from app.services import (
        vram_3d_lifecycle,
        vram_audio_lifecycle,
        vram_lipsync_voice,
        vram_manager,
        vram_model_switch,
        vram_music_lifecycle,
    )

    for mod in (
        vram_manager,
        vram_3d_lifecycle,
        vram_music_lifecycle,
        vram_lipsync_voice,
        vram_audio_lifecycle,
        vram_model_switch,
    ):
        monkeypatch.setattr(mod, name, fake, raising=False)


@pytest.mark.asyncio
async def test_end_3d_generation_reloads_ollama_without_name_error(monkeypatch):
    manager = vram_module.vram_manager
    reloaded: list[str] = []

    async def fake_vram_status() -> dict:
        # Above MIN_VRAM_FOR_3D (4000MB) so the reload branch is taken.
        return {"available": True, "free_mb": 6000, "total_mb": 8192}

    async def fake_reload(model_name: str) -> bool:
        reloaded.append(model_name)
        return True

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    _patch_vram_helpers(monkeypatch, "_reload_ollama_models", fake_reload)
    monkeypatch.setattr(manager, "_ollama_loaded", False)

    result = await manager.end_3d_generation()

    assert result["success"] is True
    actions = [a["action"] for a in result["actions"]]
    assert "reload_ollama" in actions
    assert len(reloaded) == 1
    assert result["ollama_loaded"] is True


def test_reload_sync_skips_non_default_llama_models():
    """Non-default llama models must be skipped before any network call."""
    assert vram_module._reload_ollama_models_sync("llama3-legacy") is False


# ---------------------------------------------------------------------------
# preflight_check — advisory path used by ensure_vram_available()
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preflight_check_reports_free_vram_without_mutating_state(monkeypatch):
    manager = vram_module.vram_manager

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": 8000, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_comfyui_busy", False)
    monkeypatch.setattr(manager, "_current_workload", vram_module.GPUWorkload.IDLE)

    result = await manager.preflight_check(required_mb=4096)

    assert result["available"] is True
    assert result["offloaded"] is False
    assert result["free_mb"] == 8000
    # The whole point: preflight must not impersonate a 3D render.
    assert manager._comfyui_busy is False
    assert manager._current_workload is vram_module.GPUWorkload.IDLE


@pytest.mark.asyncio
async def test_preflight_check_offloads_ollama_when_vram_is_low(monkeypatch):
    """Offloading returns a list[str]; the old code called .get() on it and threw."""
    manager = vram_module.vram_manager
    readings = {"count": 0}

    async def fake_vram_status() -> dict:
        readings["count"] += 1
        free = 1000 if readings["count"] == 1 else 9000
        return {"available": True, "free_mb": free, "total_mb": 8192}

    async def fake_unload() -> list[str]:
        return ["gemma4:e2b-it-qat"]

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload)
    monkeypatch.setattr(manager, "_ollama_loaded", True)

    result = await manager.preflight_check(required_mb=4096)

    assert result["offloaded"] is True
    assert result["available"] is True
    assert result["free_mb"] == 9000
    assert manager._ollama_loaded is False


@pytest.mark.asyncio
async def test_preflight_check_reports_unavailable_when_offload_is_not_enough(monkeypatch):
    manager = vram_module.vram_manager

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": 512, "total_mb": 8192}

    async def fake_unload() -> list[str]:
        return ["gemma4:e2b-it-qat"]

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    # The real poll waits ~8 x VRAM_POLL_INTERVAL for an eviction that the
    # fake status (always 512MB free) can never show; skip straight to the
    # insufficient-VRAM verdict this test is about.

    async def _no_poll(required_mb, fallback_free_mb):
        return fallback_free_mb

    monkeypatch.setattr(manager, "_poll_vram_after_offload", _no_poll)

    result = await manager.preflight_check(required_mb=4096)

    assert result["available"] is False
    assert "Insufficient VRAM" in result["message"]


@pytest.mark.asyncio
async def test_ensure_vram_available_uses_read_only_preflight(monkeypatch):
    """The music-video preflight must not flip the VRAM manager into RENDER_3D."""
    from app.api.integrations_config import ensure_vram_available

    manager = vram_module.vram_manager
    monkeypatch.setattr(manager, "_comfyui_busy", False)
    monkeypatch.setattr(manager, "_current_workload", vram_module.GPUWorkload.IDLE)

    async def fake_preflight(required_mb: int) -> dict:
        return {
            "available": True,
            "free_mb": 6000,
            "total_mb": 8192,
            "required_mb": required_mb,
            "offloaded": False,
            "message": "VRAM OK",
        }

    monkeypatch.setattr(manager, "preflight_check", fake_preflight)

    result = await ensure_vram_available(required_mb=2048)

    assert result["required_mb"] == 2048
    assert manager._comfyui_busy is False
    assert manager._current_workload is vram_module.GPUWorkload.IDLE


# ---------------------------------------------------------------------------
# VRAM baseline / leak tests — full job-cycle regression guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_3d_generation_cycle_returns_vram_to_baseline(monkeypatch):
    """After begin_3d_generation -> end_3d_generation, VRAM must return to
    within 512MB of the pre-job baseline. This guards against model-reload
    leaks where Ollama stays resident on GPU after a 3D render."""
    manager = vram_module.vram_manager
    baseline_mb = 7000
    readings = {
        "before": baseline_mb,
        "during": 3500,
        "after": baseline_mb,
    }
    read_count = {"n": 0}

    async def fake_vram_status() -> dict:
        read_count["n"] += 1
        if read_count["n"] == 1:
            mb = readings["before"]
        elif read_count["n"] == 2:
            mb = readings["during"]
        else:
            mb = readings["after"]
        return {"available": True, "free_mb": mb, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", list)

    async def _fake_reload_ollama_models(model):
        return True

    _patch_vram_helpers(monkeypatch, "_reload_ollama_models", _fake_reload_ollama_models)

    before = await manager.get_vram_status()
    assert before["free_mb"] == baseline_mb

    begin = await manager.begin_3d_generation()
    assert begin["success"] is True
    assert manager._current_workload is vram_module.GPUWorkload.RENDER_3D
    assert manager._comfyui_busy is True

    end = await manager.end_3d_generation()
    assert end["success"] is True

    after = await manager.get_vram_status()
    assert after["free_mb"] == readings["after"]
    drift_mb = abs(after["free_mb"] - before["free_mb"])
    assert drift_mb <= 512, (
        f"VRAM did not return to baseline: before={before['free_mb']}MB, "
        f"after={after['free_mb']}MB, drift={drift_mb}MB"
    )
    assert manager._current_workload is vram_module.GPUWorkload.IDLE
    assert manager._comfyui_busy is False
    assert manager._ollama_loaded is True


@pytest.mark.asyncio
async def test_music_generation_cycle_returns_vram_to_baseline(monkeypatch):
    """After begin_music_generation -> end_music_generation, VRAM must return
    to within 512MB of the pre-job baseline."""
    manager = vram_module.vram_manager
    baseline_mb = 6500
    readings = {
        "before": baseline_mb,
        "during": 1800,
        "after": baseline_mb,
    }
    read_count = {"n": 0}

    async def fake_vram_status() -> dict:
        read_count["n"] += 1
        if read_count["n"] == 1:
            mb = readings["before"]
        elif read_count["n"] == 2:
            mb = readings["during"]
        else:
            mb = readings["after"]
        return {"available": True, "free_mb": mb, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    # begin_music_generation calls _can_safely_offload() when VRAM is short (the
    # "during" reading below). The real method reads psutil.virtual_memory(), so
    # without this the outcome depends on the host's live RAM: on a machine
    # above MAX_SYSTEM_RAM_PERCENT it returns False, the offload is skipped, and
    # begin_music_generation reports success=False. Stub it so the test asserts
    # the VRAM bookkeeping it is actually about.
    monkeypatch.setattr(manager, "_can_safely_offload", lambda: True)

    async def fake_unload() -> list[str]:
        return []

    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload)

    async def fake_reload(model: str) -> bool:
        return True

    _patch_vram_helpers(monkeypatch, "_reload_ollama_models", fake_reload)

    before = await manager.get_vram_status()
    assert before["free_mb"] == baseline_mb

    begin = await manager.begin_music_generation(engine="ace", vram_budget_mb=6144)
    assert begin["success"] is True
    assert manager._current_workload is vram_module.GPUWorkload.MUSIC_GENERATION
    assert manager._music_gen_running is True

    end = await manager.end_music_generation()
    assert end["success"] is True

    after = await manager.get_vram_status()
    assert after["free_mb"] == readings["after"]
    drift_mb = abs(after["free_mb"] - before["free_mb"])
    assert drift_mb <= 512, (
        f"VRAM did not return to baseline after music generation: "
        f"before={before['free_mb']}MB, after={after['free_mb']}MB, drift={drift_mb}MB"
    )
    assert manager._current_workload is vram_module.GPUWorkload.IDLE
    assert manager._music_gen_running is False
    assert manager._ollama_loaded is True


@pytest.mark.asyncio
async def test_vram_manager_detects_leak_when_reload_fails(monkeypatch):
    """If Ollama reload fails after a job, the manager should expose the
    degraded state instead of silently claiming success."""
    manager = vram_module.vram_manager
    baseline_mb = 7000

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": baseline_mb, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_ollama_loaded", False)

    async def fake_reload_fail(model: str) -> bool:
        return False

    _patch_vram_helpers(monkeypatch, "_reload_ollama_models", fake_reload_fail)

    result = await manager.end_3d_generation()

    assert result["success"] is True
    assert result["ollama_loaded"] is False
    actions = [a["action"] for a in result["actions"]]
    assert "reload_ollama" in actions
    reload_action = next(a for a in result["actions"] if a["action"] == "reload_ollama")
    assert reload_action["success"] is False


# ---------------------------------------------------------------------------
# Resident-state fetch negative caching (vram_monitor)
# ---------------------------------------------------------------------------


def test_atomic_resident_failure_is_negative_cached(monkeypatch, caplog):
    """A down Atomic Chat must not cost a fetch timeout on every sync.

    Measured before the fix: _fetch_atomic_chat_resident_models took
    ~2.0s on every call with Atomic Chat unreachable, because failures
    returned [] without updating the cache timestamp. Every begin_*
    handler syncs resident state, so each paid it.
    """
    import urllib.error

    from app.services import vram_monitor as vm

    calls = {"n": 0}

    def boom(*args, **kwargs):
        calls["n"] += 1
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(vm.urllib.request, "urlopen", boom)
    monkeypatch.setattr(vm, "_atomic_resident_cache", ["stale-model"])
    monkeypatch.setattr(vm, "_atomic_resident_cache_ts", 0.0)
    monkeypatch.setattr(vm, "_atomic_chat_fetch_failure_logged", False)

    assert vm._fetch_atomic_chat_resident_models_sync() == []
    assert vm._fetch_atomic_chat_resident_models_sync() == []
    assert calls["n"] == 1, "second call within TTL must hit the negative cache"
    # The failure must be visible in the logs (it was silent before
    # T-PLT-131: the only symptom was every begin_* paying ~2s).
    assert "resident-model fetch failed (Atomic Chat" in caplog.text


def test_resident_empty_success_is_cached(monkeypatch):
    """An empty-but-successful /api/ps must be cached too.

    The old hit guard required a non-empty cache, so 'no models resident'
    re-fetched on every call.
    """
    import json as _json

    from app.services import vram_monitor as vm

    calls = {"n": 0}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return _json.dumps({"models": []}).encode()

    def ok(*args, **kwargs):
        calls["n"] += 1
        return _Resp()

    monkeypatch.setattr(vm.urllib.request, "urlopen", ok)
    monkeypatch.setattr(vm, "_resident_cache", [])
    monkeypatch.setattr(vm, "_resident_cache_ts", 0.0)

    assert vm._fetch_resident_models_sync() == []
    assert vm._fetch_resident_models_sync() == []
    assert calls["n"] == 1, "empty success within TTL must hit the cache"


# ---------------------------------------------------------------------------
# Atomic Chat native llama-server (2.6.10+) — no unload API
# ---------------------------------------------------------------------------
#
# Atomic Chat 2.6.10 runs its own llama-server (llama.cpp turboquant), which
# exposes no model unload API. _unload_atomic_chat_models_sync() therefore
# returns [] and the manager must NOT clear _atomic_chat_loaded — otherwise
# it would lose track of a resident model and could reload Ollama on top of
# it, OOMing the 8 GB card. Ollama (keep_alive=0) CAN be unloaded.
#
# These tests pin that contract across every workload entry point.


def _low_vram_status() -> dict:
    return {"available": True, "free_mb": 1000, "total_mb": 8192}


def _high_vram_status() -> dict:
    return {"available": True, "free_mb": 9000, "total_mb": 8192}


def _setup_atomic_chat_resident(monkeypatch, manager):
    """Both backends resident; Ollama unloads, Atomic Chat cannot."""
    readings = {"count": 0}

    async def fake_vram_status() -> dict:
        readings["count"] += 1
        if readings["count"] == 1:
            return _low_vram_status()
        return _high_vram_status()

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    monkeypatch.setattr(manager, "_atomic_chat_loaded", True)
    monkeypatch.setattr(manager, "_can_safely_offload", lambda: True)
    # Skip the natural-cleanup wait (would poll for up to VRAM_WAIT_TIMEOUT);
    # go straight to the offload tier.

    async def _fake_wait(*a, **k):
        return False

    monkeypatch.setattr(manager, "_wait_for_vram", _fake_wait)
    # Mock sync_resident_state so it doesn't overwrite our flags with live API results

    async def _fake_sync(*a, **k):
        pass

    monkeypatch.setattr(manager, "sync_resident_state", _fake_sync)

    async def fake_unload_ollama() -> list[str]:
        return ["gemma4:e2b-it-qat"]

    async def fake_unload_atomic() -> list[str]:
        return []  # native llama-server: no unload API

    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload_ollama)
    _patch_vram_helpers(monkeypatch, "_unload_atomic_chat_models", fake_unload_atomic)


@pytest.mark.asyncio
async def test_begin_3d_generation_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.begin_3d_generation()

    assert result["success"] is True
    assert manager._ollama_loaded is False, "Ollama should be marked unloaded"
    assert manager._atomic_chat_loaded is True, (
        "Atomic Chat should stay loaded (no unload API on native llama-server)"
    )
    actions = [a["action"] for a in result["actions"]]
    assert "offload_backend_models" in actions
    offload = next(a for a in result["actions"] if a["action"] == "offload_backend_models")
    assert offload["models"]["ollama"] == ["gemma4:e2b-it-qat"]
    assert offload["models"]["atomic_chat"] == []


@pytest.mark.asyncio
async def test_begin_music_generation_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.begin_music_generation(engine="ace", vram_budget_mb=6144)

    assert result["success"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True
    actions = [a["action"] for a in result["actions"]]
    assert "offload_backend_models" in actions
    offload = next(a for a in result["actions"] if a["action"] == "offload_backend_models")
    assert offload["models"]["ollama"] == ["gemma4:e2b-it-qat"]
    assert offload["models"]["atomic_chat"] == []


@pytest.mark.asyncio
async def test_begin_audio_analysis_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager

    # Set both backends as resident
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    monkeypatch.setattr(manager, "_atomic_chat_loaded", True)

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": 1000, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_can_safely_offload", lambda: True)

    # Stub sync_resident_state so it doesn't overwrite our flags
    async def _fake_sync(*a, **k):
        pass

    monkeypatch.setattr(manager, "sync_resident_state", _fake_sync)

    async def _fake_wait(*a, **k):
        return False

    monkeypatch.setattr(manager, "_wait_for_vram", _fake_wait)

    async def fake_unload_ollama() -> list[str]:
        return ["gemma4:e2b-it-qat"]

    async def fake_unload_atomic() -> list[str]:
        return []  # native llama-server: no unload API

    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload_ollama)
    _patch_vram_helpers(monkeypatch, "_unload_atomic_chat_models", fake_unload_atomic)

    async def _fake_offload_comfyui(reason, actions):
        actions.append({"action": "offload_comfyui", "success": True})
        return {"success": True}

    monkeypatch.setattr(manager, "_offload_comfyui_models", _fake_offload_comfyui)

    result = await manager.begin_audio_analysis()

    assert result["success"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True
    actions = [a["action"] for a in result["actions"]]
    assert "offload_backend_models" in actions


@pytest.mark.asyncio
async def test_begin_lipsync_generation_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.begin_lipsync_generation()

    assert result["success"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True


@pytest.mark.asyncio
async def test_begin_voice_synthesis_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.begin_voice_synthesis()

    assert result["success"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True


@pytest.mark.asyncio
async def test_preflight_check_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.preflight_check(required_mb=4096)

    assert result["available"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True
    assert result["offloaded"] is True


@pytest.mark.asyncio
async def test_preflight_lookahead_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    result = await manager.preflight_lookahead(required_mb=4096)

    assert result["available"] is True
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True
    assert result["offloaded"] is True


@pytest.mark.asyncio
async def test_check_and_prevent_oom_unloads_ollama_keeps_atomic_chat(monkeypatch):
    manager = vram_module.vram_manager
    _setup_atomic_chat_resident(monkeypatch, manager)

    async def fake_vram_status() -> dict:
        return {
            "available": True,
            "free_mb": 500,
            "total_mb": 8192,
            "percent": 94.0,
            "state": "critical",
        }

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)

    result = await manager.check_and_prevent_oom()

    assert result is not None
    assert result["action"] == "emergency_offload"
    assert manager._ollama_loaded is False
    assert manager._atomic_chat_loaded is True


@pytest.mark.asyncio
async def test_begin_3d_generation_when_both_cannot_unload(monkeypatch):
    """Neither backend can be unloaded (Ollama down + Atomic Chat native
    llama-server): flags stay as-is and the workload fails."""
    manager = vram_module.vram_manager

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": 1000, "total_mb": 8192}

    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    monkeypatch.setattr(manager, "_atomic_chat_loaded", True)
    monkeypatch.setattr(manager, "_can_safely_offload", lambda: True)
    # Skip the natural-cleanup wait.

    async def _fake_wait(*a, **k):
        return False

    monkeypatch.setattr(manager, "_wait_for_vram", _fake_wait)
    # Keep the flags we set (real sync would clear _ollama_loaded: Ollama
    # has no models loaded right now, which is not the scenario under test).

    async def _fake_sync(*a, **k):
        pass

    monkeypatch.setattr(manager, "sync_resident_state", _fake_sync)

    async def fake_unload_ollama() -> list[str]:
        return []  # Ollama down, nothing to unload

    async def fake_unload_atomic() -> list[str]:
        return []  # native llama-server: no unload API

    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload_ollama)
    _patch_vram_helpers(monkeypatch, "_unload_atomic_chat_models", fake_unload_atomic)

    result = await manager.begin_3d_generation()

    # begin_3d_generation proceeds after the offload tier regardless of
    # whether anything actually unloaded (existing contract); what matters
    # here is that neither flag was falsely cleared.
    assert result["success"] is True
    assert manager._ollama_loaded is True
    assert manager._atomic_chat_loaded is True
    offload = next(a for a in result["actions"] if a["action"] == "offload_backend_models")
    assert offload["models"] == {"ollama": [], "atomic_chat": []}


# ---------------------------------------------------------------------------
# switch_backend_model -- same truthful-clear contract (T-PLT-137)
# ---------------------------------------------------------------------------
#
# T-PLT-136 fixed the eight offload sites, but switch_backend_model still
# cleared both flags unconditionally in its Step 1 and recorded the unload
# actions as successful regardless of what came back. On native llama-server
# an Atomic Chat -> Ollama switch therefore "unloaded" a Bolt that never
# left, then loaded Ollama on top of it.


def _setup_switch(monkeypatch, manager, *, ollama_unloads, atomic_unloads):
    """Both backends flagged resident; unload fakes return the given lists."""

    async def _fake_sync(*a, **k):
        pass

    monkeypatch.setattr(manager, "sync_resident_state", _fake_sync)
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    monkeypatch.setattr(manager, "_ollama_model_name", "gemma4:e2b-it-qat")
    monkeypatch.setattr(manager, "_atomic_chat_loaded", True)
    monkeypatch.setattr(manager, "_atomic_chat_model_name", "bolt")
    monkeypatch.setattr(manager, "_comfyui_models_loaded", False)

    async def fake_unload_ollama() -> list[str]:
        return ollama_unloads

    async def fake_unload_atomic() -> list[str]:
        return atomic_unloads

    async def fake_load(backend: str, model: str) -> bool:
        return True

    _patch_vram_helpers(monkeypatch, "_unload_ollama_models", fake_unload_ollama)
    _patch_vram_helpers(monkeypatch, "_unload_atomic_chat_models", fake_unload_atomic)
    _patch_vram_helpers(monkeypatch, "_load_model_for_backend", fake_load)


@pytest.mark.asyncio
async def test_switch_to_ollama_keeps_atomic_chat_when_unload_returns_empty(monkeypatch):
    manager = vram_module.vram_manager
    _setup_switch(monkeypatch, manager, ollama_unloads=["gemma4:e2b-it-qat"], atomic_unloads=[])

    result = await manager.switch_backend_model("ollama", "llama3.1:8b")

    assert result["success"] is True
    assert result["ollama_loaded"] is True
    # Bolt could not be unloaded (native llama-server), so the manager
    # must keep tracking it instead of reporting it gone.
    assert manager._atomic_chat_loaded is True
    assert manager._atomic_chat_model_name == "bolt"
    assert result["atomic_chat_loaded"] is True
    unload_ac = next(a for a in result["actions"] if a["action"] == "unload_atomic_chat")
    assert unload_ac["success"] is False
    assert unload_ac["models"] == []


@pytest.mark.asyncio
async def test_switch_clears_atomic_chat_when_unload_returns_models(monkeypatch):
    manager = vram_module.vram_manager
    _setup_switch(
        monkeypatch, manager, ollama_unloads=["gemma4:e2b-it-qat"], atomic_unloads=["bolt"]
    )

    result = await manager.switch_backend_model("ollama", "llama3.1:8b")

    assert result["success"] is True
    assert manager._atomic_chat_loaded is False
    assert manager._atomic_chat_model_name is None
    assert result["atomic_chat_loaded"] is False
    unload_ac = next(a for a in result["actions"] if a["action"] == "unload_atomic_chat")
    assert unload_ac["success"] is True
    assert unload_ac["models"] == ["bolt"]
