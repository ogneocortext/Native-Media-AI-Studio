"""Unit tests for services.transcription VAD policy (T-PLT-131).

transcribe_audio must call model.transcribe with vad_filter=False.
faster-whisper's VAD is the Silero speech detector; on sung vocals over
a full mix it discards nearly the whole song before Whisper hears it.
Measured on the owner's Outrun the Dawn (209.3s) against the live rig
log, 2026-12-10: the VAD removed 200.2s, kept audio all inside the
first 24s, and the stored transcript held a single segment ending at
22.58s -- the KT page showed lyrics for the first phrase, then nothing
for the remaining three minutes. Threshold tuning recovered at most
14.6s in local probes, so the filter is off, not tuned. These tests pin
the call contract and that every segment the model yields is returned.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.services import transcription


class _FakeModel:
    """Records the kwargs model.transcribe receives; yields 3 segments."""

    def __init__(self):
        self.calls = []

    def transcribe(self, audio_path, **kwargs):
        self.calls.append((audio_path, kwargs))
        info = SimpleNamespace(
            language="en", language_probability=0.99, duration=209.3
        )
        segments = [
            SimpleNamespace(text=" first ", start=7.5, end=22.6, words=[]),
            SimpleNamespace(text=" second ", start=24.0, end=43.2, words=[]),
            SimpleNamespace(text=" last ", start=196.8, end=209.3, words=[]),
        ]
        return segments, info


@pytest.fixture()
def fake_model(monkeypatch):
    model = _FakeModel()
    monkeypatch.setattr(
        transcription, "get_model", lambda model_size="unused": model
    )
    return model


def test_transcribe_audio_disables_vad_filter(fake_model):
    transcription.transcribe_audio("track.wav", language="en")

    assert len(fake_model.calls) == 1
    _path, kwargs = fake_model.calls[0]
    assert kwargs["vad_filter"] is False


def test_transcribe_audio_returns_every_segment(fake_model):
    result = transcription.transcribe_audio("track.wav", language="en")

    assert [s["text"] for s in result["segments"]] == [
        "first",
        "second",
        "last",
    ]
    assert result["segments"][-1]["end"] == 209.3


# ---------------------------------------------------------------------------
# Cache policy (transcribe_audio_async)
#
# A stored transcript is honored only when the audio mtime matches AND
# the transcript carries the current policy stamp. Pre-v2 transcripts
# (written by the VAD-filtered pipeline) are silently wrong for songs,
# so they must be re-transcribed, never served.
# ---------------------------------------------------------------------------


@pytest.fixture()
def cache_env(tmp_path, monkeypatch):
    """Point the transcript store at a tmp dir and stub the GPU work."""
    monkeypatch.setattr(transcription, "TRANSCRIPT_DIR", tmp_path)
    audio = tmp_path / "track.wav"
    audio.write_bytes(b"fake audio")
    calls = []

    def fake_transcribe(audio_path, language=None, model_size="unused"):
        calls.append(audio_path)
        return {
            "language": "en",
            "segments": [{"text": "fresh", "start": 0.0, "end": 1.0, "words": []}],
        }

    monkeypatch.setattr(transcription, "transcribe_audio", fake_transcribe)
    transcription._inflight.pop("track.wav", None)
    yield audio, calls
    transcription._inflight.pop("track.wav", None)


def _write_cache(audio, payload):
    payload.setdefault("audio_mtime_ns", audio.stat().st_mtime_ns)
    transcription.get_transcript_path("track.wav").write_text(
        json.dumps(payload)
    )


def test_cache_without_policy_stamp_is_retranscribed(cache_env):
    audio, calls = cache_env
    _write_cache(
        audio,
        {
            "language": "en",
            "segments": [{"text": "stale", "start": 0.0, "end": 22.6, "words": []}],
        },
    )

    result = asyncio.run(
        transcription.transcribe_audio_async("track.wav", str(audio))
    )

    assert calls == [str(audio)]
    assert result["segments"][0]["text"] == "fresh"
    assert (
        result["transcription_version"]
        == transcription.TRANSCRIPT_POLICY_VERSION
    )


def test_cache_with_current_stamp_is_served(cache_env):
    audio, calls = cache_env
    _write_cache(
        audio,
        {
            "language": "en",
            "segments": [{"text": "cached", "start": 0.0, "end": 1.0, "words": []}],
            "transcription_version": transcription.TRANSCRIPT_POLICY_VERSION,
        },
    )

    result = asyncio.run(
        transcription.transcribe_audio_async("track.wav", str(audio))
    )

    assert calls == []
    assert result["segments"][0]["text"] == "cached"
