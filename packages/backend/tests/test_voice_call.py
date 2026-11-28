"""Tests for the /api/voice/call HTTP control endpoints.

The WebSocket signaling path is covered by docs/scratch/call-e2e.py against a
live backend; these tests pin the REST surface Maya's agent uses: place,
end, speak gating, transcripts, and state snapshots. The module-global
call_line is reset to idle around every test.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import pytest_asyncio

from app.api import voice_call

if TYPE_CHECKING:
    from httpx import AsyncClient


@pytest_asyncio.fixture(autouse=True)
async def _idle_line():
    async with voice_call.call_line._lock:
        voice_call.call_line._apply(voice_call.IDLE)
    yield
    async with voice_call.call_line._lock:
        voice_call.call_line._apply(voice_call.IDLE)


@pytest.mark.asyncio
async def test_place_maya_rings_nate(client: AsyncClient):
    resp = await client.post("/api/voice/call/place", json={"caller": "maya"})
    assert resp.status_code == 200
    snap = resp.json()
    assert snap["state"] == "ringing"
    assert snap["caller"] == "maya"
    assert snap["callee"] == "nate"
    assert snap["started_at"] is not None


@pytest.mark.asyncio
async def test_place_nate_rings_maya(client: AsyncClient):
    resp = await client.post("/api/voice/call/place", json={"caller": "nate"})
    assert resp.status_code == 200
    snap = resp.json()
    assert snap["caller"] == "nate"
    assert snap["callee"] == "maya"


@pytest.mark.asyncio
async def test_place_while_busy_is_409(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    resp = await client.post("/api/voice/call/place", json={"caller": "nate"})
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_place_invalid_caller_is_422(client: AsyncClient):
    resp = await client.post("/api/voice/call/place", json={"caller": "eve"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_end_returns_to_idle(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    resp = await client.post("/api/voice/call/end")
    assert resp.status_code == 200
    assert resp.json()["state"] == "idle"


@pytest.mark.asyncio
async def test_end_while_idle_is_409(client: AsyncClient):
    resp = await client.post("/api/voice/call/end")
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_answer_without_role_acts_as_callee(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "nate"})
    resp = await client.post("/api/voice/call/answer", json={})
    assert resp.status_code == 200
    assert resp.json()["state"] == "connected"


@pytest.mark.asyncio
async def test_answer_with_callee_role(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    resp = await client.post("/api/voice/call/answer", json={"role": "nate"})
    assert resp.status_code == 200
    assert resp.json()["state"] == "connected"


@pytest.mark.asyncio
async def test_answer_wrong_role_is_403(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    # maya is the caller here; only the callee (nate) may answer
    resp = await client.post("/api/voice/call/answer", json={"role": "maya"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_answer_while_idle_is_409(client: AsyncClient):
    resp = await client.post("/api/voice/call/answer", json={})
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_decline_without_role_acts_as_callee(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "nate"})
    resp = await client.post("/api/voice/call/decline", json={})
    assert resp.status_code == 200
    assert resp.json()["state"] == "idle"


@pytest.mark.asyncio
async def test_decline_with_callee_role(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    resp = await client.post("/api/voice/call/decline", json={"role": "nate"})
    assert resp.status_code == 200
    assert resp.json()["state"] == "idle"


@pytest.mark.asyncio
async def test_decline_wrong_role_is_403(client: AsyncClient):
    await client.post("/api/voice/call/place", json={"caller": "maya"})
    # maya is the caller here; only the callee (nate) may decline
    resp = await client.post("/api/voice/call/decline", json={"role": "maya"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_decline_while_idle_is_409(client: AsyncClient):
    resp = await client.post("/api/voice/call/decline", json={})
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_speak_requires_connected(client: AsyncClient):
    resp = await client.post(
        "/api/voice/call/speak", json={"text": "hello", "voice": "maya"}
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_speak_empty_text_is_422(client: AsyncClient):
    resp = await client.post("/api/voice/call/speak", json={"text": "   "})
    # whitespace-only passes Field(min_length=1) but is rejected after strip
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_transcripts_empty_and_state_shape(client: AsyncClient):
    resp = await client.get("/api/voice/call/transcripts")
    assert resp.status_code == 200
    assert resp.json() == {"entries": []}
    resp = await client.get("/api/voice/call/state")
    snap = resp.json()
    assert snap["state"] == "idle"
    for key in (
        "caller",
        "callee",
        "version",
        "started_at",
        "answered_at",
        "ended_at",
    ):
        assert key in snap
