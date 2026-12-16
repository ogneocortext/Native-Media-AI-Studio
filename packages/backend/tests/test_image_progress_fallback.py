"""T-PLT-204: image progress must not depend on the preview stream alone.

The /comfyui/progress/{prompt_id} endpoint took its live step count only
from the preview-frame websocket cache; when that stream had nothing, a
running render reported step 0 of 0 and the page's progress bar sat flat
for the whole run. Image (and video) submits now register with
app.services.comfy_jobs and spawn its ws watcher, and the endpoint falls
back to the registry's mirrored step counts.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import integrations_comfyui as ic  # noqa: E402
from app.core import comfyui_client as cu  # noqa: E402
from app.services import comfy_jobs  # noqa: E402

PID = "prompt-204"


@pytest.fixture(autouse=True)
def _clean_registry():
    comfy_jobs._jobs.clear()
    yield
    comfy_jobs._jobs.clear()


def test_progress_for_returns_mirrored_progress():
    comfy_jobs.register("image", PID)
    assert comfy_jobs.progress_for(PID) is None  # registered, no progress yet
    comfy_jobs.update("image", PID, progress={"value": 7, "max": 35, "node": "5"})
    assert comfy_jobs.progress_for(PID) == {"value": 7, "max": 35, "node": "5"}


def test_progress_for_unknown_prompt_is_none():
    assert comfy_jobs.progress_for("nope") is None


def _stub_comfyui(monkeypatch: pytest.MonkeyPatch, preview) -> None:
    async def fake_queue(base_url):
        return {"queue_running": [[1, PID, {}, {}, []]], "queue_pending": []}

    async def fake_history(base_url, prompt_id, timeout=10):
        return {}

    monkeypatch.setattr(cu, "fetch_queue", fake_queue)
    monkeypatch.setattr(cu, "fetch_history", fake_history)
    monkeypatch.setattr(cu, "get_preview_progress", lambda pid: preview)


def test_progress_falls_back_to_registry_when_preview_empty(
    monkeypatch: pytest.MonkeyPatch,
):
    _stub_comfyui(monkeypatch, preview=None)
    comfy_jobs.register("image", PID)
    comfy_jobs.update("image", PID, progress={"value": 11, "max": 35, "node": "5"})
    result = asyncio.run(ic.get_progress(PID))
    assert result["status"] == "running"
    assert result["step"] == 11
    assert result["total_steps"] == 35


def test_preview_progress_still_wins_over_registry(
    monkeypatch: pytest.MonkeyPatch,
):
    _stub_comfyui(monkeypatch, preview=(20, 35))
    comfy_jobs.register("image", PID)
    comfy_jobs.update("image", PID, progress={"value": 11, "max": 35, "node": "5"})
    result = asyncio.run(ic.get_progress(PID))
    assert result["status"] == "running"
    assert result["step"] == 20
    assert result["total_steps"] == 35


def test_progress_without_any_live_source_stays_zero(
    monkeypatch: pytest.MonkeyPatch,
):
    _stub_comfyui(monkeypatch, preview=None)
    result = asyncio.run(ic.get_progress(PID))
    assert result["status"] == "running"
    assert result["step"] == 0
    assert result["total_steps"] == 0
