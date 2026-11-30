"""Studio call service -- ``/api/voice/call``.

Shared line-state model (single source of truth, one backend process):

    idle -> ringing -> connected -> ended -> idle

Either side can place the call (the audio directions stay fixed: "maya"
always speaks through Pocket TTS to Nate's rig, "nate" always sends mic
audio for STT); the callee answers or declines; two-way communication:

  - Maya's voice -> Pocket TTS -> PCM16 mono 24 kHz streamed to Nate's speakers
  - Nate's mic   -> PCM16 mono 16 kHz  -> faster-whisper STT -> transcript text to Maya

Either side can end; the line returns to idle. A frontend reload mid-call returns
the line to idle within a few seconds (disconnect grace) instead of ringing
forever.

Transport is a single WebSocket on the existing backend (no new server or port
beyond Pocket's 8811), following the ``/api/voice/live`` pattern. Agents that
cannot hold a WebSocket (Maya's agent on the tailnet) drive the same line
through the HTTP control endpoints: ``POST /api/voice/call/place``,
``/end``, ``/speak``, and ``GET /api/voice/call/transcripts``.

The Pocket Bearer token is server-side only (config/tts.json
``pocket.token_file`` or the ``POCKET_TTS_TOKEN`` env var); it is never logged
and never reaches the browser.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import httpx
import numpy as np
import torch
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..core import tts_settings
from ..core.cors import is_origin_allowed
from . import voice_pocket as _vp

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Voice Call"])

IDLE = "idle"
RINGING = "ringing"
CONNECTED = "connected"
ENDED = "ended"

ALL_STATES = (IDLE, RINGING, CONNECTED, ENDED)

# How long the line stays ringing/connected after a client disconnects before
# the server forces it back to idle. Covers a frontend reload mid-call.
DISCONNECT_GRACE_SECONDS = 4.0

# VAD / STT: Nate's mic arrives at 16 kHz (same as the live-duplex cascade).
VAD_CHUNK = 512  # silero expects 512 samples @ 16 kHz (32 ms per chunk)
VAD_SR = 16000
SPEECH_THRESHOLD = 0.5
ENDPOINT_SILENCE_MS = 800.0
MIN_UTTERANCE_MS = 250.0
CHUNK_MS = VAD_CHUNK / VAD_SR * 1000.0

# TTS voice used for Maya's line unless the caller overrides it.
_DEFAULT_VOICE = "maya-blend65"

_whisper_model: Any = None
_whisper_lock = asyncio.Lock()
_vad: Any = None


async def _load_whisper(cfg: dict[str, Any]):
    """Lazy-load faster-whisper once per process (model load is seconds)."""
    global _whisper_model
    async with _whisper_lock:
        if _whisper_model is not None:
            return _whisper_model
        from faster_whisper import WhisperModel  # noqa: PLC0415 - heavy import

        name = str(cfg.get("stt_model") or "base")
        device = str(cfg.get("stt_device") or "cuda")
        compute = str(cfg.get("stt_compute_type") or "int8")
        logger.info(
            "Loading faster-whisper %s on %s/%s for call STT", name, device, compute
        )
        _whisper_model = await asyncio.to_thread(
            WhisperModel, name, device=device, compute_type=compute
        )
        return _whisper_model


def _load_vad():
    from silero_vad import load_silero_vad  # noqa: PLC0415 - lazy, tiny onnx

    return load_silero_vad(onnx=True)


def _is_private_origin(origin: str) -> bool:
    """True when *origin* is a loopback/Tailscale/private LAN origin.

    The Studio is tailnet-only, so a call WebSocket may arrive from a
    Tailscale magic-DNS name (``*.ts.net``) or a Tailscale/CGNAT/LAN address
    (e.g. ``${TAILSCALE_IPV4}``) rather than 127.0.0.1. Those are private networks,
    not the public internet, so they are in scope for this packet.
    """
    try:
        parsed = urlparse(origin)
        host = (parsed.hostname or "").lower()
    except Exception:
        return False
    if not host:
        return False
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    if host.endswith(".ts.net"):
        return True
    parts = host.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        try:
            a, b = int(parts[0]), int(parts[1])
        except ValueError:
            return False
        if a == 10:
            return True
        if a == 172 and 16 <= b <= 31:
            return True
        if a == 192 and b == 168:
            return True
        # Tailscale CGNAT range 100.64.0.0/10.
        if a == 100 and 64 <= b <= 127:
            return True
    return False


def _origin_allowed(origin: str) -> bool:
    if not origin:
        return True  # same-origin / non-browser clients
    return is_origin_allowed(origin) or _is_private_origin(origin)


class CallControlError(Exception):
    """A call-control request the line state rejected."""

    def __init__(self, message: str, *, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


class NateStt:
    """Buffers Nate's mic PCM and emits completed utterances as transcripts."""

    def __init__(
        self,
        on_transcript: Callable[[str], Any],
        on_speech: Callable[..., Any] | None = None,
    ):
        self._on_transcript = on_transcript
        self._on_speech = on_speech
        self._vad: Any = None
        self._pcm = bytearray()
        self._in_speech = False
        self._silence_ms = 0.0
        self._speech_total_ms = 0.0
        self._utterance = bytearray()

    async def feed(self, data: bytes) -> None:
        if self._vad is None:
            self._vad = await asyncio.to_thread(_load_vad)
        self._pcm += data
        chunk_bytes = VAD_CHUNK * 2
        while len(self._pcm) >= chunk_bytes:
            raw = bytes(self._pcm[:chunk_bytes])
            del self._pcm[:chunk_bytes]
            await self._vad_chunk(raw)

    async def _vad_chunk(self, raw: bytes) -> None:
        if self._vad is None:
            return
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        x = torch.from_numpy(samples).unsqueeze(0)
        with torch.no_grad():
            prob = float(self._vad(x, VAD_SR).reshape(-1)[0].item())
        speech = prob >= SPEECH_THRESHOLD
        if speech:
            if not self._in_speech:
                self._in_speech = True
                self._silence_ms = 0.0
                self._speech_total_ms = 0.0
                self._utterance.clear()
                await self._emit_speech(speaking=True)
            self._speech_total_ms += CHUNK_MS
            self._utterance += raw
            self._silence_ms = 0.0
        elif self._in_speech:
            self._silence_ms += CHUNK_MS
            if self._silence_ms >= ENDPOINT_SILENCE_MS:
                await self._finish()

    async def _emit_speech(self, *, speaking: bool) -> None:
        if self._on_speech is None:
            return
        try:
            if asyncio.iscoroutinefunction(self._on_speech):
                await self._on_speech(speaking=speaking)
            else:
                self._on_speech(speaking=speaking)
        except Exception as exc:  # noqa: BLE001 - never kill the STT pump
            logger.warning("Call speech-event delivery failed: %s", exc)

    async def _finish(self) -> None:
        self._in_speech = False
        self._silence_ms = 0.0
        await self._emit_speech(speaking=False)
        pcm = bytes(self._utterance)
        self._utterance.clear()
        total_ms = self._speech_total_ms
        self._speech_total_ms = 0.0
        if total_ms < MIN_UTTERANCE_MS:
            return
        text = await self._transcribe(pcm)
        if text:
            try:
                if asyncio.iscoroutinefunction(self._on_transcript):
                    await self._on_transcript(text)
                else:
                    self._on_transcript(text)
            except Exception as exc:  # noqa: BLE001 - never kill the STT pump
                logger.warning("Call STT transcript delivery failed: %s", exc)

    async def _transcribe(self, pcm_i16: bytes) -> str:
        cfg = tts_settings.live()
        model = await _load_whisper(cfg)
        audio = np.frombuffer(pcm_i16, dtype=np.int16).astype(np.float32) / 32768.0
        try:
            segments, _info = await asyncio.to_thread(
                model.transcribe, audio, beam_size=1, vad_filter=False
            )
            return " ".join(seg.text for seg in segments).strip()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Call STT failed: %s", exc)
            return ""


class CallLine:
    """One shared call line. All mutations go through :meth:`_apply`."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.state = IDLE
        self.caller: str | None = None
        self.callee: str | None = None
        self.version = 0
        self.started_at: float | None = None
        self.answered_at: float | None = None
        self.ended_at: float | None = None
        self._clients: dict[str, WebSocket] = {}
        self._teardown_task: asyncio.Task[None] | None = None
        # Nate's STT transcripts, kept so HTTP-only callers (Maya's agent)
        # can poll what was said without holding the call WebSocket.
        self._transcripts: list[dict[str, Any]] = []

    # -- snapshot -----------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "caller": self.caller,
            "callee": self.callee,
            "version": self.version,
            "started_at": self.started_at,
            "answered_at": self.answered_at,
            "ended_at": self.ended_at,
        }

    # -- broadcasting -------------------------------------------------------

    async def _broadcast(self, event: dict[str, Any]) -> None:
        text = json.dumps(event)
        dead: list[str] = []
        for role, ws in list(self._clients.items()):
            try:
                await ws.send_text(text)
            except Exception:  # noqa: BLE001 - drop dead sockets
                dead.append(role)
        for role in dead:
            self._clients.pop(role, None)

    async def _send_text(self, role: str, event: dict[str, Any]) -> None:
        ws = self._clients.get(role)
        if ws is None:
            return
        try:
            await ws.send_text(json.dumps(event))
        except Exception:  # noqa: BLE001
            self._clients.pop(role, None)

    async def _send_audio(self, role: str, chunk: bytes) -> None:
        ws = self._clients.get(role)
        if ws is None:
            return
        try:
            await ws.send_bytes(chunk)
        except Exception:  # noqa: BLE001
            self._clients.pop(role, None)

    # -- teardown / reconnect ----------------------------------------------

    def _cancel_teardown(self) -> None:
        if self._teardown_task is not None and not self._teardown_task.done():
            self._teardown_task.cancel()
            self._teardown_task = None

    async def _teardown_after_grace(self, role: str) -> None:
        """If the disconnected role does not reconnect within grace, go idle."""
        try:
            await asyncio.sleep(DISCONNECT_GRACE_SECONDS)
        except asyncio.CancelledError:
            return
        async with self._lock:
            if self.state == IDLE or role in self._clients:
                return
        await self._apply_and_broadcast(ENDED)
        await asyncio.sleep(0.3)
        await self._apply_and_broadcast(IDLE)

    def _note_disconnect(self, role: str | None) -> None:
        if role is None:
            return
        if self.state not in (RINGING, CONNECTED):
            return
        self._cancel_teardown()
        self._teardown_task = asyncio.create_task(self._teardown_after_grace(role))

    # -- state mutations ----------------------------------------------------

    def _apply(self, new_state: str, *, caller: str | None = None, callee: str | None = None) -> dict[str, Any]:
        """Assumes the lock is held. Mutates state and returns the snapshot."""
        self.state = new_state
        self.version += 1
        now = time.time()
        if new_state == RINGING:
            self.started_at = now
            if caller:
                self.caller = caller
            if callee:
                self.callee = callee
        elif new_state == CONNECTED:
            self.answered_at = now
        elif new_state == ENDED:
            self.ended_at = now
        elif new_state == IDLE:
            self.started_at = None
            self.answered_at = None
            self.ended_at = None
            self.caller = None
            self.callee = None
        return self.snapshot()

    async def _apply_and_broadcast(
        self, new_state: str, *, caller: str | None = None, callee: str | None = None
    ) -> dict[str, Any]:
        async with self._lock:
            snap = self._apply(new_state, caller=caller, callee=callee)
        await self._broadcast({"type": "state", **snap})
        logger.info(
            "call state %s (v%s) caller=%s callee=%s",
            new_state,
            self.version,
            self.caller,
            self.callee,
        )
        return snap

    async def register(self, role: str, ws: WebSocket) -> dict[str, Any]:
        """A client identifies as maya or nate; cancels any pending teardown."""
        if role not in ("maya", "nate"):
            raise ValueError(f"unknown call role: {role!r}")
        async with self._lock:
            self._clients[role] = ws
        self._cancel_teardown()
        snap = self.snapshot()
        await ws.send_text(json.dumps({"type": "state", **snap}))
        return snap

    async def handle_disconnect(self, role: str | None, ws: WebSocket) -> None:
        async with self._lock:
            if self._clients.get(role) is not ws:
                return
            del self._clients[role]
            active = self.state in (RINGING, CONNECTED)
        if not active:
            return
        self._note_disconnect(role)

    async def _error(self, ws: WebSocket, message: str) -> None:
        for _role, client_ws in list(self._clients.items()):
            if client_ws is ws:
                await self._send_text(_role, {"type": "error", "message": message})
                break

    # -- call control -------------------------------------------------------
    # The *_call methods are transport-free: the WebSocket route and the
    # HTTP endpoints share them. CallControlError carries the HTTP status a
    # REST caller should see; WS callers turn it into an error frame.

    async def place_call(self, caller: str) -> dict[str, Any]:
        """Either side may ring the other; audio directions stay fixed
        ("maya" always speaks through TTS to Nate's rig, "nate" always
        sends mic audio for STT)."""
        if caller not in ("maya", "nate"):
            raise CallControlError(f"unknown caller role: {caller!r}", status=422)
        callee = "nate" if caller == "maya" else "maya"
        async with self._lock:
            if self.state != IDLE:
                raise CallControlError(f"cannot place a call while {self.state}")
            self._transcripts.clear()
            snap = self._apply(RINGING, caller=caller, callee=callee)
        await self._broadcast({"type": "state", **snap})
        logger.info(
            "call placed by %s -> %s (v%s)", caller, callee, self.version
        )
        return snap

    async def answer_call(self, role: str | None = None) -> dict[str, Any]:
        """The callee picks up a ringing call. ``role=None`` (the HTTP
        control plane) acts as the callee."""
        async with self._lock:
            if self.state != RINGING:
                raise CallControlError(f"cannot answer while {self.state}")
            actor = self.callee if role is None else role
            if actor != self.callee:
                raise CallControlError("only the callee can answer the call", status=403)
            snap = self._apply(CONNECTED)
        await self._broadcast({"type": "state", **snap})
        return snap

    async def decline_call(self, role: str | None = None) -> dict[str, Any]:
        """The callee rejects a ringing call; the line returns to idle.
        ``role=None`` (the HTTP control plane) acts as the callee."""
        async with self._lock:
            if self.state != RINGING:
                raise CallControlError("cannot decline while not ringing")
            actor = self.callee if role is None else role
            if actor != self.callee:
                raise CallControlError("only the callee can decline the call", status=403)
        return await self._finish_call()

    async def end_call(self) -> dict[str, Any]:
        async with self._lock:
            if self.state not in (RINGING, CONNECTED):
                raise CallControlError(f"cannot end a call while {self.state}")
        return await self._finish_call()

    async def _finish_call(self) -> dict[str, Any]:
        async with self._lock:
            snap = self._apply(ENDED)
        await self._broadcast({"type": "state", **snap})
        await asyncio.sleep(0.3)
        return await self._apply_and_broadcast(IDLE)

    async def speak_call(self, text: str, voice: str) -> None:
        """Maya's line: Pocket TTS -> streamed to Nate's speakers."""
        async with self._lock:
            if self.state != CONNECTED:
                raise CallControlError("cannot speak while not connected")
        asyncio.create_task(self._stream_tts(text, voice))

    async def push_transcript(self, text: str) -> None:
        """Record Nate's utterance and deliver it to the Maya side."""
        entry = {"who": "nate", "text": text, "at": time.time()}
        async with self._lock:
            self._transcripts.append(entry)
            del self._transcripts[:-50]
        await self._send_text(
            "maya", {"type": "transcript", "text": text, "at": entry["at"]}
        )

    async def speech_event(self, *, speaking: bool) -> None:
        """Nate's VAD speech transitions -> Maya side ("Nate is speaking...")."""
        await self._send_text("maya", {"type": "speech", "speaking": speaking})

    def recent_transcripts(self) -> list[dict[str, Any]]:
        return list(self._transcripts)

    async def _stream_tts(self, text: str, voice: str) -> None:
        voice_name = voice or _DEFAULT_VOICE
        try:
            url, headers, timeout = _vp.speech_target(voice_name)
        except _vp.VoiceEngineError as exc:
            await self._broadcast({"type": "error", "message": str(exc)})
            return
        is_zonos = _vp.is_zonos_voice(voice_name)
        engine_label = "ZONOS3-Mini TTS" if is_zonos else "Pocket TTS"
        client = httpx.AsyncClient(timeout=timeout)
        try:
            req = client.build_request(
                "POST",
                url,
                json={"text": text, "voice": voice_name},
                headers=headers,
            )
            resp = await client.send(req, stream=True)
            if resp.status_code != 200:
                await self._broadcast(
                    {
                        "type": "error",
                        "message": f"{engine_label} speak failed (upstream {resp.status_code})",
                    }
                )
                await resp.aclose()
                return
            await self._forward_tts_audio(resp)
        except httpx.HTTPError as exc:  # noqa: BLE001
            logger.warning("Call TTS to Nate failed: %s", exc)
            await self._broadcast(
                {"type": "error", "message": f"{engine_label} is unreachable."}
            )
        finally:
            await client.aclose()

    async def _forward_tts_audio(self, resp: httpx.Response) -> None:
        async for chunk in resp.aiter_bytes():
            # Stop streaming the moment the line drops -- otherwise a
            # speak that outlives the call keeps playing on Nate's rig.
            if self.state != CONNECTED:
                break
            await self._send_audio("nate", chunk)


call_line = CallLine()


# -- routes -----------------------------------------------------------------


@router.get("/api/voice/call/state")
async def call_state() -> dict[str, Any]:
    """Current shared line state (single source of truth for both sides)."""
    return call_line.snapshot()


class CallPlaceRequest(BaseModel):
    """HTTP call control for agents that cannot hold the call WebSocket
    (Maya's agent on the tailnet drives the line through these)."""

    caller: str = Field(default="maya", pattern="^(maya|nate)$")


class CallSpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: str = _DEFAULT_VOICE


class CallRoleRequest(BaseModel):
    """Optional actor for callee-only controls; omitted means "act as
    whoever was called" (the callee)."""

    role: str | None = Field(default=None, pattern="^(maya|nate)$")


@router.post("/api/voice/call/place")
async def place_call_http(req: CallPlaceRequest) -> dict[str, Any]:
    """Ring the other side. Returns the new line snapshot; 409 while busy."""
    try:
        return await call_line.place_call(req.caller)
    except CallControlError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/voice/call/end")
async def end_call_http() -> dict[str, Any]:
    """End or cancel the current call; 409 when the line is idle."""
    try:
        return await call_line.end_call()
    except CallControlError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/voice/call/answer")
async def answer_call_http(req: CallRoleRequest) -> dict[str, Any]:
    """Answer the ringing call as its callee (or ``role`` if given).
    409 when not ringing, 403 when ``role`` is not the callee."""
    try:
        return await call_line.answer_call(req.role)
    except CallControlError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/voice/call/decline")
async def decline_call_http(req: CallRoleRequest) -> dict[str, Any]:
    """Decline the ringing call as its callee (or ``role`` if given).
    409 when not ringing, 403 when ``role`` is not the callee."""
    try:
        return await call_line.decline_call(req.role)
    except CallControlError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/api/voice/call/speak")
async def speak_call_http(req: CallSpeakRequest) -> dict[str, bool]:
    """Speak a line to Nate through Pocket TTS (call must be connected)."""
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text must not be empty")
    try:
        await call_line.speak_call(text, req.voice or _DEFAULT_VOICE)
    except CallControlError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/api/voice/call/transcripts")
async def call_transcripts() -> dict[str, Any]:
    """Recent Nate utterances (newest last), for HTTP-only callers."""
    return {"entries": call_line.recent_transcripts()}


async def _feed_mic_frame(
    role: str | None, stt: NateStt | None, data: bytes
) -> NateStt | None:
    """Forward one PCM16 frame to Nate's STT; returns the (possibly new) STT."""
    if role != "nate" or call_line.state != CONNECTED:
        return stt
    if stt is None:
        stt = NateStt(call_line.push_transcript, call_line.speech_event)
    await stt.feed(data)
    return stt


async def _dispatch_call_control(
    websocket: WebSocket, role: str | None, ctrl: dict[str, Any]
) -> str | None:
    """Handle one control frame; returns the role after a 'hello'."""
    kind = ctrl.get("type")
    if kind == "hello":
        new_role = ctrl.get("role")
        if new_role in ("maya", "nate"):
            await call_line.register(new_role, websocket)
        return new_role
    try:
        if kind == "place":
            await call_line.place_call(role)
        elif kind == "answer":
            await call_line.answer_call(role)
        elif kind == "decline":
            await call_line.decline_call(role)
        elif kind == "end":
            await call_line.end_call()
        elif kind == "speak":
            await call_line.speak_call(
                str(ctrl.get("text") or ""),
                str(ctrl.get("voice") or _DEFAULT_VOICE),
            )
        else:
            logger.warning("Unknown call control: %r", kind)
    except CallControlError as exc:
        await call_line._error(websocket, str(exc))
    return role


@router.websocket("/api/voice/call")
async def call_ws(websocket: WebSocket) -> None:
    """Call signaling + audio: control JSON frames, PCM16 binary both ways."""

    origin = websocket.headers.get("origin", "")
    if origin and not _origin_allowed(origin):
        await websocket.close(code=4001, reason="Origin not allowed")
        return

    await websocket.accept()

    role: str | None = None
    stt: NateStt | None = None

    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            data = msg.get("bytes")
            if data:
                stt = await _feed_mic_frame(role, stt, data)
                continue
            text = msg.get("text")
            if not text:
                continue
            try:
                ctrl = json.loads(text)
            except json.JSONDecodeError:
                continue
            role = await _dispatch_call_control(websocket, role, ctrl)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.warning("Call receiver ended: %s", exc)
    finally:
        await call_line.handle_disconnect(role, websocket)
