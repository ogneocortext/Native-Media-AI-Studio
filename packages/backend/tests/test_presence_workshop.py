"""Tests for presence workshop check-ins (T-PLT-97).

Traffic presence only sees requests to the backend; direct work
through the Ollama door is invisible to it (measured 2026-11-29: an
hour of model testing read as idle). The workshop check-in is the
configured identity's own attestation for that work. These tests pin:

- only an IP owning a configured traffic identity can check in;
- a live check-in makes the person active with the workshop fields on
  the presence entry, and a refresh keeps the original start time;
- an expired or cleared check-in leaves no claim behind.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))

T0 = 1_700_000_000.0
IP = "10.0.0.9"


def _presence(monkeypatch):
    """Import lazily and pin a one-person presence config (house
    pattern: importing at module scope can hold the studio DB open)."""
    from app.core import presence

    cfg = {
        "version": "test",
        "session_gap_seconds": 900,
        "people": [
            {
                "name": "Maya",
                "role": "Manager",
                "client_ip": IP,
                "active_window_seconds": 300,
                "recent_window_seconds": 1800,
                "activity_labels": {"default": "working in the Studio"},
            }
        ],
    }
    monkeypatch.setattr(presence.logging_settings, "presence", lambda: cfg)
    presence._workshop.clear()
    return presence


def _maya(presence, now: float) -> dict:
    return presence.compute_presence(now=now)["people"][0]


def test_no_checkin_no_claim(monkeypatch):
    presence = _presence(monkeypatch)
    entry = _maya(presence, T0)
    assert entry["state"] == "away"
    assert entry["workshop"] is None


def test_unknown_ip_cannot_check_in(monkeypatch):
    presence = _presence(monkeypatch)
    assert presence.set_workshop_checkin("10.9.9.9", "x", "y", now=T0) is None
    assert _maya(presence, T0)["workshop"] is None


def test_checkin_activates_with_fields(monkeypatch):
    presence = _presence(monkeypatch)
    presence.set_workshop_checkin(IP, "testing models", "bonsai-2:9b", now=T0)
    entry = _maya(presence, T0 + 10)
    assert entry["state"] == "active"
    assert entry["activity"] == "testing models"
    assert entry["workshop"]["model"] == "bonsai-2:9b"
    assert entry["workshop"]["activity"] == "testing models"
    assert 580 < entry["workshop"]["expires_in_seconds"] <= 600


def test_refresh_keeps_start_and_updates_model(monkeypatch):
    presence = _presence(monkeypatch)
    presence.set_workshop_checkin(IP, "testing models", "bonsai-2:9b", now=T0)
    first = _maya(presence, T0 + 10)
    presence.set_workshop_checkin(IP, "testing models", "qwen3.5:4b", now=T0 + 100)
    second = _maya(presence, T0 + 110)
    assert second["workshop"]["model"] == "qwen3.5:4b"
    assert second["workshop"]["since_ts"] == first["workshop"]["since_ts"]


def test_expiry_and_clear_leave_no_claim(monkeypatch):
    presence = _presence(monkeypatch)
    presence.set_workshop_checkin(IP, None, None, now=T0)
    expired = _maya(presence, T0 + 601)
    assert expired["workshop"] is None
    assert expired["state"] == "away"

    presence.set_workshop_checkin(IP, None, None, now=T0)
    assert presence.clear_workshop_checkin(IP) is True
    assert _maya(presence, T0 + 5)["workshop"] is None
    assert presence.clear_workshop_checkin(IP) is False
