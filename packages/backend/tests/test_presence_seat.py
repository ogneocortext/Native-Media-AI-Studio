"""Tests for presence seat model attestations (T-PLT-108).

The Kilo seat's pill label used to be a hand-edited config string
naming whichever model was loaded in Kilo; every model rotation made
it a lie until someone edited the file. Commit trailers name the
seat, never the model, so the label cannot be derived from git. The
seat attests instead (file-backed, so it survives backend restarts),
and these tests pin:

- with no attestation, the pill falls back to the seat name and role
  (never a stale model name);
- a fresh attestation labels the pill with the model;
- an expired or cleared attestation falls back again;
- only configured seats can be attested, and non-seat people are
  untouched.
"""
import os
import sys
import time

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))


def _presence(monkeypatch, tmp_path):
    """Import lazily and pin a seat + non-seat presence config (house
    pattern: importing at module scope can hold the studio DB open)."""
    from app.core import presence

    cfg = {
        "version": "test",
        "session_gap_seconds": 900,
        "people": [
            {
                "id": "kilo",
                "name": "Kilo",
                "role": "Engineer",
                "label": "Kilo",
                "sublabel": "via Kilo",
                "commit_match": "Kilo",
                "seat": True,
                "seat_window_seconds": 100,
                "active_window_seconds": 300,
                "recent_window_seconds": 7200,
            },
            {
                "id": "devin",
                "name": "Devin",
                "role": "Builder",
                "label": "Devin",
                "sublabel": "Cloud agent",
                "commit_match": "Devin",
                "active_window_seconds": 300,
                "recent_window_seconds": 7200,
            },
        ],
    }
    monkeypatch.setattr(presence.logging_settings, "presence", lambda: cfg)
    monkeypatch.setattr(presence, "LOG_DIR", tmp_path)
    presence._seat_cache["key"] = None
    presence._seat_cache["data"] = {}
    presence._git_cache["data"] = None
    presence._git_cache["ts"] = 0.0
    return presence


def _people(presence, now: float) -> list:
    return presence.compute_presence(now=now)["people"]


def test_no_attestation_falls_back_to_seat_name(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    kilo, devin = _people(presence, time.time())
    assert kilo["label"] == "Kilo"
    assert kilo["sublabel"] == "Engineer"
    assert kilo["seat_model"] is None
    # Non-seat people are untouched by the seat machinery.
    assert devin["label"] == "Devin"
    assert devin["sublabel"] == "Cloud agent"
    assert "seat_model" not in devin


def test_fresh_attestation_labels_the_model(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    now = time.time()
    record = presence.set_seat_model("kilo", "ERNIE 5.5 Flash", now=now)
    assert record is not None
    assert record["model"] == "ERNIE 5.5 Flash"
    kilo, _ = _people(presence, now + 10)
    assert kilo["label"] == "ERNIE 5.5 Flash"
    assert kilo["sublabel"] == "via Kilo"
    assert kilo["seat_model"] == "ERNIE 5.5 Flash"


def test_expired_attestation_falls_back(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    now = time.time()
    presence.set_seat_model("kilo", "ERNIE 5.5 Flash", now=now - 1000)
    kilo, _ = _people(presence, now)
    assert kilo["label"] == "Kilo"
    assert kilo["seat_model"] is None


def test_cleared_attestation_falls_back(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    now = time.time()
    presence.set_seat_model("kilo", "ERNIE 5.5 Flash", now=now)
    assert presence.clear_seat_model("kilo") is True
    assert presence.clear_seat_model("kilo") is False
    kilo, _ = _people(presence, now + 5)
    assert kilo["label"] == "Kilo"
    assert kilo["seat_model"] is None


def test_only_configured_seats_can_be_attested(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    now = time.time()
    assert presence.set_seat_model("devin", "swe-2-flash", now=now) is None
    assert presence.set_seat_model("ghost", "nobody", now=now) is None
    assert presence.set_seat_model("kilo", "   ", now=now) is None
    assert presence.clear_seat_model("devin") is False


def test_attestation_is_file_backed(monkeypatch, tmp_path):
    presence = _presence(monkeypatch, tmp_path)
    now = time.time()
    presence.set_seat_model("kilo", "Nemotron 3.5 Super VL", now=now)
    assert (tmp_path / "presence-seat.json").exists()
    # Simulate a backend restart: drop the in-memory cache entirely.
    presence._seat_cache["key"] = None
    presence._seat_cache["data"] = {}
    kilo, _ = _people(presence, now + 10)
    assert kilo["label"] == "Nemotron 3.5 Super VL"
