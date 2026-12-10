"""Regression tests for the T-PLT-119 VRAM lock-scope fix.

Defect (measured before the fix): ``sync_resident_state()`` performs live
HTTP fetches to Ollama / Atomic Chat with 3-5s timeouts, and all six
workload-entry operations ran it while holding ``self._lock`` -- the same
lock every other workload's begin/end bookkeeping needs. One slow sync
therefore blocked unrelated bookkeeping for seconds (begin_audio_analysis
measured blocked 4.09s behind begin_3d_generation). The fix (cbef334d)
moved the sync to before lock acquisition at all six sites; the same shape
had already been removed for ``_wait_for_vram`` under decision D30.

These tests pin that property. Each operation's ``sync_resident_state``
is replaced with a recorder that notes ``self._lock.locked()`` at call
time; the operation is then driven down its "plenty of VRAM free" path
and the test asserts the sync ran exactly once and the lock was not held
when it ran. A control test at the bottom proves the recorder really does
observe the held state, so the ``[False]`` assertions have teeth: if any
operation regresses to syncing inside the lock, its test fails.

Note on method: ``_lock`` is an ``asyncio.Lock``. ``locked()`` reports
whether any task holds it; in these tests only the operation's own task
runs, so a True reading can only mean the operation itself held the lock
while syncing -- which is precisely the arrangement the fix removed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.vram_manager import VRAMManager  # noqa: E402


def _instrumented_manager(monkeypatch) -> tuple[VRAMManager, list[bool]]:
    """Fresh manager whose sync records the lock state instead of fetching.

    Also stubs ``get_vram_status`` to report ample free VRAM so every
    begin_* operation takes its early "sufficient VRAM" return after the
    sync, without touching unload/reload helpers or the network.
    Returns (manager, lock_states) where lock_states holds one entry per
    sync call: True if ``_lock`` was held at that moment, else False.
    """
    manager = VRAMManager()
    lock_states: list[bool] = []

    async def recording_sync() -> None:
        lock_states.append(manager._lock.locked())

    async def fake_vram_status() -> dict:
        return {"available": True, "free_mb": 8000, "total_mb": 8192}

    monkeypatch.setattr(manager, "sync_resident_state", recording_sync)
    monkeypatch.setattr(manager, "get_vram_status", fake_vram_status)
    return manager, lock_states


@pytest.mark.asyncio
async def test_begin_3d_generation_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)

    result = await manager.begin_3d_generation()

    assert result["success"] is True
    assert lock_states == [False], (
        "begin_3d_generation called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_begin_music_generation_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)

    result = await manager.begin_music_generation(engine="ace", vram_budget_mb=6144)

    assert result["success"] is True
    assert lock_states == [False], (
        "begin_music_generation called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_begin_lipsync_generation_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)

    result = await manager.begin_lipsync_generation(vram_budget_mb=4096)

    assert result["success"] is True
    assert lock_states == [False], (
        "begin_lipsync_generation called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_begin_voice_synthesis_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)

    result = await manager.begin_voice_synthesis(vram_budget_mb=2560)

    assert result["success"] is True
    assert lock_states == [False], (
        "begin_voice_synthesis called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_begin_audio_analysis_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)

    result = await manager.begin_audio_analysis()

    assert result["success"] is True
    assert lock_states == [False], (
        "begin_audio_analysis called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_switch_backend_model_syncs_outside_lock(monkeypatch):
    manager, lock_states = _instrumented_manager(monkeypatch)
    # Idempotency path: the requested model is already resident, so the
    # switch returns from inside its lock block without touching the
    # unload/load helpers. The sync under test runs before that.
    monkeypatch.setattr(manager, "_ollama_loaded", True)
    monkeypatch.setattr(manager, "_ollama_model_name", "test-model")

    result = await manager.switch_backend_model("ollama", "test-model")

    assert result["success"] is True
    assert lock_states == [False], (
        "switch_backend_model called sync_resident_state() while holding "
        "_lock (T-PLT-119 regression)"
    )


@pytest.mark.asyncio
async def test_recorder_observes_sync_under_lock(monkeypatch):
    """Control: the recorder must report True when sync runs under the lock.

    Reproduces the pre-fix arrangement directly -- acquire ``_lock``, then
    call the sync path. If this test ever passed with [False], the six
    assertions above would be vacuous.
    """
    manager, lock_states = _instrumented_manager(monkeypatch)

    async with manager._lock:
        await manager.sync_resident_state()

    assert lock_states == [True]
