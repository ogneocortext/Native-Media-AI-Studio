"""Bar/phrase grouping in the video contract (T-VID-60).

Pins:
- ``derive_bars_and_phrases`` yields bar starts every N beats and phrase
  starts every 8 bars, from downbeats when present else the beat list.
- For an Outrun-the-Dawn-shaped 100 BPM grid the contract yields 11 phrase
  starts matching the measured grid in the process article (first ~4.41 s,
  then every ~19.2 s), each within one beat.
- The assembler snaps an ``anchor: "phrase"`` boundary to a phrase start.
- No-grid / no-phrase payloads reproduce batch-1 behavior exactly.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def _derive():
    from app.api.audio_analysis import derive_bars_and_phrases

    return derive_bars_and_phrases


def test_bar_and_phrase_from_beats():
    derive = _derive()
    # 100 BPM -> 0.6 s beats; 8 bars of 4 beats = 32 beats = 19.2 s.
    beats = [round(4.41 + 0.6 * i, 3) for i in range(336)]
    bars, phrases = derive(beats, None, beats_per_bar=4)
    # Bars every 4 beats.
    assert bars[0] == 4.41
    assert abs(bars[1] - (4.41 + 4 * 0.6)) < 0.01
    # Phrases every 8 bars = 32 beats.
    assert len(phrases) == 11
    assert abs(phrases[0] - 4.41) < 0.01


def test_outrun_phrase_starts_match_article():
    derive = _derive()
    beats = [round(4.41 + 0.6 * i, 3) for i in range(336)]
    _, phrases = derive(beats, None, beats_per_bar=4)
    article = [4.41, 24.01, 43.21, 62.39, 81.62, 100.82, 120.0, 139.23, 158.43, 177.61, 196.84]
    assert len(phrases) == len(article) == 11
    for got, want in zip(phrases, article, strict=True):
        # Each derived phrase start is within one beat (~0.6 s) of the article.
        assert abs(got - want) <= 0.6, (got, want)


def test_phrases_from_downbeats_preferred():
    derive = _derive()
    beats = [round(0.6 * i, 3) for i in range(320)]
    # Downbeats already bar-aligned; phrases = every 8th downbeat.
    downbeats = [round(0.6 * (4 * i), 3) for i in range(80)]
    bars, phrases = derive(beats, downbeats, beats_per_bar=4)
    assert bars == downbeats
    assert phrases == downbeats[::8]


def test_empty_inputs():
    derive = _derive()
    assert derive([], None, 4) == ([], [])
    assert derive([], [], 4) == ([], [])


def test_assembler_snaps_anchor_to_phrase():
    from app.services.beat_assembler import snap_shot_boundaries

    beats = [round(0.6 * i, 3) for i in range(200)]
    phrases = [round(19.2 * i, 3) for i in range(10)]
    # Shot 0 is 18.0 s -> boundary at 18.0; nearest phrase is 19.2 (1.2 s away,
    # within half a phrase spacing of 9.6 s). Shot 1 requests the phrase anchor.
    manifest = [
        {"section": "a", "duration_seconds": 18.0},
        {"section": "b", "duration_seconds": 10.0, "anchor": "phrase"},
        {"section": "c", "duration_seconds": 10.0},
    ]
    out = snap_shot_boundaries(manifest, beat_times=beats, phrase_times=phrases)
    # The boundary at the start of shot b snapped to the phrase start 19.2.
    assert out[1]["grid_snap"]["snapped"] == 19.2
    assert out[1]["grid_snap"]["grid"] == "beat"  # beat grid kind (no downbeats)


def test_no_phrase_data_is_batch1_behavior():
    from app.services.beat_assembler import snap_shot_boundaries

    beats = [round(0.6 * i, 3) for i in range(200)]
    manifest = [
        {"section": "a", "duration_seconds": 18.0},
        {"section": "b", "duration_seconds": 10.0, "anchor": "phrase"},
        {"section": "c", "duration_seconds": 10.0},
    ]
    with_phrase = snap_shot_boundaries(manifest, beat_times=beats, phrase_times=None)
    # No phrase data -> the anchor request is ignored, beat snapping applies.
    assert "grid_snap" in with_phrase[1]
    # And a no-grid payload is a pure no-op.
    noop = snap_shot_boundaries(manifest, beat_times=None, phrase_times=None)
    assert [s["duration_seconds"] for s in noop] == [18.0, 10.0, 10.0]
