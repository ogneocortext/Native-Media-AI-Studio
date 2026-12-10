"""
Regression tests for the ACE-bridge startup verification (T-PLT-120 grade, Fix 1).

The T-PLT-120 split moved _verify_ace_bridge_startup() into
app/core/single_instance.py with a wrong relative import
(``from .services.ace_bridge import ace_bridge`` -- from app/core/ the
services package is one level up, not a child). The import failed on
every startup and the except branch logged bridge_verification_skipped,
so the bridge was never verified and a broken bridge went unnoticed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.services.ace_bridge as ace_bridge_mod  # noqa: E402
from app.core import single_instance  # noqa: E402

HEALTHY = {
    "valid": True,
    "issues": [],
    "warnings": [],
    "provider_update_detected": False,
    "tracked_version": "test",
    "tracked_model_id": "test-model",
    "api_compatibility": "ok",
}


class _RecordingStructuredLogger:
    """Stand-in for StructuredLogger capturing warning/info events."""

    def __init__(self):
        self.events: list[tuple[str, str]] = []

    def debug(self, event, message=None, **fields):
        self.events.append(("debug", event))

    def info(self, event, message=None, **fields):
        self.events.append(("info", event))

    def warning(self, event, message=None, **fields):
        self.events.append(("warning", event))

    def error(self, event, message=None, **fields):
        self.events.append(("error", event))


def test_verify_ace_bridge_startup_reaches_bridge(monkeypatch):
    """A healthy bridge is verified, not skipped.

    Fails on the broken import: the deferred import raises before
    verify_bridge_integrity() is reached, so the stub is never called
    and bridge_verification_skipped is emitted instead.
    """
    calls: list[bool] = []

    def fake_verify():
        calls.append(True)
        return dict(HEALTHY)

    monkeypatch.setattr(
        ace_bridge_mod.ace_bridge, "verify_bridge_integrity", fake_verify
    )
    recorder = _RecordingStructuredLogger()
    monkeypatch.setattr(single_instance, "structured_logger", recorder)

    single_instance._verify_ace_bridge_startup()

    assert calls, "verify_bridge_integrity() was never reached"
    assert ("warning", "ace_step.bridge_verification_skipped") not in recorder.events


def test_verify_ace_bridge_startup_reports_broken_bridge(monkeypatch):
    """An unhealthy bridge is reported as issues, still not as skipped."""
    calls: list[bool] = []

    def fake_verify():
        calls.append(True)
        return {**HEALTHY, "valid": False, "issues": ["bridge config missing"]}

    monkeypatch.setattr(
        ace_bridge_mod.ace_bridge, "verify_bridge_integrity", fake_verify
    )
    recorder = _RecordingStructuredLogger()
    monkeypatch.setattr(single_instance, "structured_logger", recorder)

    single_instance._verify_ace_bridge_startup()

    assert calls, "verify_bridge_integrity() was never reached"
    assert ("warning", "ace_step.bridge_issue") in recorder.events
    assert ("warning", "ace_step.bridge_verification_skipped") not in recorder.events
