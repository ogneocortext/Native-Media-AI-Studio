"""Unit tests for services.transcription language normalization.

The Kinetic Typography frontend sends language="auto" for auto-detect,
but faster-whisper's contract is language=None -- it raises
``ValueError: 'auto' is not a valid language code`` for the string,
which surfaced as a 500 on every POST /api/audio/transcribe from the
KT page (rig error log, 2026-12-10). transcribe_audio must normalize
"auto" (any case, whitespace-tolerant) and "" to None before calling
model.transcribe, and pass real codes and None through untouched.
"""

from types import SimpleNamespace

import pytest

from app.services import transcription


class _FakeModel:
    """Records the kwargs model.transcribe receives."""

    def __init__(self):
        self.calls = []

    def transcribe(self, audio_path, **kwargs):
        self.calls.append((audio_path, kwargs))
        info = SimpleNamespace(
            language="en", language_probability=0.99, duration=1.25
        )
        segment = SimpleNamespace(text=" hello ", start=0.0, end=1.0, words=[])
        return [segment], info


@pytest.fixture()
def fake_model(monkeypatch):
    model = _FakeModel()
    monkeypatch.setattr(
        transcription, "get_model", lambda model_size="unused": model
    )
    return model


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("auto", None),
        ("Auto", None),
        (" AUTO ", None),
        ("", None),
        ("en", "en"),
        ("es", "es"),
        (None, None),
    ],
)
def test_transcribe_audio_normalizes_language(fake_model, sent, expected):
    result = transcription.transcribe_audio("track.wav", language=sent)

    assert len(fake_model.calls) == 1
    _path, kwargs = fake_model.calls[0]
    assert kwargs["language"] == expected
    # The result still reports the detected language from the model info.
    assert result["language"] == "en"
    assert result["segments"][0]["text"] == "hello"
