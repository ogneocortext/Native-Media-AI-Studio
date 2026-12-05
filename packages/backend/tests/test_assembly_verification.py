"""Assembly verification pass — per-join placement in ms (T-VID-58).

Pins the midpoint scoring rule (Maya's correction): a cut is scored at its
frame boundary, an xfade at the MIDPOINT of its transition window, never at
first-mixed-frame. A test here would fail if an xfade were scored at
first-mixed-frame (which reads ~+83 ms of ramp-in). Off-grid joins are
flagged.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def _verify():
    from app.services.beat_assembler import verify_join_placement

    return verify_join_placement


def test_cut_scored_at_boundary_on_grid():
    verify = _verify()
    # 120 BPM -> 0.5 s beats. Two 2.0 s shots -> boundary at 2.0 (on a beat).
    beats = [0.5 * i for i in range(40)]
    manifest = [
        {"section": "a", "duration_seconds": 2.0, "transition": "cut"},
        {"section": "b", "duration_seconds": 2.0},
    ]
    report = verify(manifest, ["cut"], [1.0 / 24.0], beat_times=beats)
    assert report[0]["type"] == "cut"
    # Cut at 2.0, anchor 2.0 -> 0 ms.
    assert report[0]["offset_ms"] == 0.0
    assert report[0]["flagged"] is False


def test_xfade_scored_at_midpoint_not_first_mixed_frame():
    verify = _verify()
    # 240 BPM-ish grid (0.25 s) so a beat sits exactly at the xfade midpoint.
    beats = [0.25 * i for i in range(80)]
    # Two 2.0 s shots, xfade 0.5 s. Boundary at 2.0; offset = 2.0 - 0.5 = 1.5;
    # midpoint = 1.5 + 0.25 = 1.75, which is ON a 0.25 s grid beat.
    manifest = [
        {"section": "a", "duration_seconds": 2.0, "transition": "xfade"},
        {"section": "b", "duration_seconds": 2.0},
    ]
    report = verify(manifest, ["xfade"], [0.5], beat_times=beats)
    # Midpoint measured at 1.75 (NOT first-mixed-frame ~1.583).
    assert report[0]["measured"] == 1.75
    # Scored at the midpoint on a grid beat -> ~0 ms. If scored at
    # first-mixed-frame (1.583) the offset would be ~-167 ms and flagged.
    assert abs(report[0]["offset_ms"]) <= 40.0
    assert report[0]["flagged"] is False


def test_off_grid_join_flagged():
    verify = _verify()
    # Grid every 0.5 s; a cut at 2.2 is 0.2 s (200 ms) off the nearest beat 2.0.
    beats = [0.5 * i for i in range(40)]
    manifest = [
        {"section": "a", "duration_seconds": 2.2, "transition": "cut"},
        {"section": "b", "duration_seconds": 2.0},
    ]
    report = verify(manifest, ["cut"], [1.0 / 24.0], beat_times=beats)
    assert report[0]["flagged"] is True
    assert abs(report[0]["offset_ms"]) > 40.0


def test_phrase_anchor_scores_against_phrase():
    verify = _verify()
    beats = [0.5 * i for i in range(80)]
    phrases = [19.2 * i for i in range(6)]
    # Boundary at 18.0 requests a phrase anchor -> nearest phrase 19.2.
    manifest = [
        {"section": "a", "duration_seconds": 18.0, "transition": "cut"},
        {"section": "b", "duration_seconds": 10.0, "anchor": "phrase"},
    ]
    report = verify(manifest, ["cut"], [1.0 / 24.0], beat_times=beats, phrase_times=phrases)
    # Anchor is the phrase start 19.2, cut measured at 18.0 -> -1200 ms, flagged.
    assert report[0]["anchor"] == 19.2
    assert report[0]["flagged"] is True


def test_no_grid_anchor_is_boundary():
    verify = _verify()
    manifest = [
        {"section": "a", "duration_seconds": 2.0, "transition": "cut"},
        {"section": "b", "duration_seconds": 2.0},
    ]
    report = verify(manifest, ["cut"], [1.0 / 24.0])
    # No grid -> anchor = boundary, offset 0.
    assert report[0]["offset_ms"] == 0.0
