---
tags:
  - technical
  - platform-voice
aliases:
  - Pocket TTS and ZONOS
  - Voice Live Stack
cssclasses:
  - technical-guide
date: 2026-12-05
type: entity
---

> [!info] Purpose
> The Studio's local voice stack in one page: the two speech engines,
> the speech-to-text leg, how a live call flows through them, and the
> one config file that rules all of it.

---

## The short version

All speech runs on the rig; nothing is sent to a cloud voice API.
**Pocket TTS** does fast streaming speech and carries live calls.
The **ZONOS sidecar** speaks in the cloned "Maya (ZONOS)" voice and
runs on CPU, so it costs no VRAM. **faster-whisper** hears the user.
`config/tts.json` is the single source of truth for endpoints, voices
and timeouts, and the backend proxies every call, so server addresses
and tokens never reach the browser.

## Pocket TTS (streaming speech)

- Rig-local server, tailnet-only bind; its address lives in
  `config/tts.json` (`pocket.base_url`), never in code or the browser.
- Auth is a per-launch Bearer token held server-side in the
  `POCKET_TTS_TOKEN` environment variable. The token value is never
  stored in config and never sent to the frontend.
- The backend proxies it at `/api/voice/pocket/*`
  (`app/api/voice_pocket.py`). Speak path: `POST /speech` with
  `{text, voice}` returns audio bytes. `GET /health` reports the model,
  sample rate, cached voices and busy state.
- Default voice: `maya-blend65`. Request timeout: 30 s.
- The Health page carries Pocket status and management controls.
- Degraded mode: when Pocket `/health` is unreachable, the backend
  serves fallback voice lists so the Voice Live page can still render
  its selector.

## ZONOS sidecar (the cloned voice)

- A small local server (`zonos3-speak`) on loopback port 8820.
  Loopback-only, no auth: anything that can reach it is already on
  the machine.
- Serves one registered voice, `Maya (ZONOS)`, cloned from Maya's
  reference render.
- Runs on CPU at zero VRAM, which is why it can speak while the GPU
  is busy rendering. CPU synthesis is slower than Pocket, so its
  timeout is 120 s.
- Started as the `zonos3` service by `scripts/start-services.ps1`.

## The live call cascade

One spoken turn on the Voice Live page flows like this:

1. The browser streams mic audio as 16 kHz PCM.
2. faster-whisper (model `base`, CUDA, int8) transcribes it.
3. An Ollama model writes the reply (`live.llm_model` in
   `config/tts.json`; empty means the app default model).
4. Pocket speaks the reply in the `maya-blend65` voice.

Timing knobs, all in `config/tts.json`: 800 ms of silence ends an
utterance, 400 ms of continuous speech during playback triggers
barge-in, and one utterance is capped at 30 s. Backend routes:
`/api/voice/live` and `/api/voice/call/*`.

## Config discipline

Edit `config/tts.json`, not code. It is consumed by
`app/core/tts_settings.py` (an mtime-cached loader) and
`app/api/voice_pocket.py`. Ports for both engines also appear in
`config/ports.json`; when the two disagree, `tts.json` is the file
the voice code actually reads.

## Related

- [[voice-synthesis-api-2026|voice-synthesis-api-2026]] :see-also
- [[real-time-duplex-voice-open-source-landscape-and-local-cascade-plan-2026|real-time-duplex-voice-open-source-landscape-and-local-cascade-plan-2026]] :see-also
