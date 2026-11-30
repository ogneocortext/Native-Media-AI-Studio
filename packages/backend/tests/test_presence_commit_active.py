"""Tests for commit-source presence states (T-PLT-99).

The v1.4 design capped commit-source builders at recent/away, which
the frontend renders as the same amber idle as a builder who vanished
-- so Devin and the Kilo-slot builder read "stuck on yellow" while
actively shipping (measured 2026-11-29: commits 15 minutes old still
showed idle). These tests pin the widened semantics: a matching commit
inside the active window reads active, then recent, then away, and
authorship matching still ignores commit-message prose.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))

T0 = 1_700_000_000.0


def _presence(monkeypatch, commits):
    """Import lazily and pin a one-builder config plus a fake git log
    (house pattern: importing at module scope can hold the studio DB
    open)."""
    from app.core import presence

    cfg = {
        "version": "test",
        "session_gap_seconds": 900,
        "people": [
            {
                "name": "Devin",
                "role": "Builder",
                "commit_match": "Devin",
                "active_window_seconds": 900,
                "recent_window_seconds": 7200,
            }
        ],
    }
    monkeypatch.setattr(presence.logging_settings, "presence", lambda: cfg)
    monkeypatch.setattr(presence, "_git_commits_cached", lambda: commits)
    return presence


def _commit(ts, trailers):
    return {
        "hash": "abc123",
        "ts": ts,
        "author": "ogneocortext",
        "email": "ogneocortext@users.noreply.github.com",
        "trailers": trailers,
    }


def test_fresh_commit_reads_active(monkeypatch):
    presence = _presence(monkeypatch, [_commit(T0, ["Devin"])])
    entry = presence.compute_presence(now=T0 + 600)["people"][0]
    assert entry["state"] == "active"


def test_older_commit_reads_recent_then_away(monkeypatch):
    presence = _presence(monkeypatch, [_commit(T0, ["Devin"])])
    assert presence.compute_presence(now=T0 + 3600)["people"][0]["state"] == "recent"
    assert presence.compute_presence(now=T0 + 8000)["people"][0]["state"] == "away"


def test_no_matching_commit_reads_away(monkeypatch):
    presence = _presence(monkeypatch, [_commit(T0, ["Kilo <kilo@x>"])])
    entry = presence.compute_presence(now=T0 + 60)["people"][0]
    assert entry["state"] == "away"
    assert entry["last_seen_ts"] is None
