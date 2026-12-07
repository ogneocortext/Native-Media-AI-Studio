"""Unit tests for services.transcription.pair_lyrics_to_beats.

Mirrors the frontend shared/timingPairing.test.ts so the backend contract and
the live UI agree on phrase starts and beat snapping.
"""

from app.services.transcription import pair_lyrics_to_beats


def test_empty_segments_returns_empty():
    assert pair_lyrics_to_beats([], [1.0], []) == []


def test_first_segment_is_phrase_start():
    out = pair_lyrics_to_beats([{"start": 0.0, "end": 2.0, "text": "a"}])
    assert out[0]["phraseStart"] is True


def test_does_not_mutate_input():
    segs = [{"start": 1.04, "end": 2.0, "text": "a"}]
    snapshot = [dict(s) for s in segs]
    pair_lyrics_to_beats(segs, [1.0], [])
    assert segs == snapshot


def test_snaps_to_nearby_beat_within_tolerance():
    out = pair_lyrics_to_beats([{"start": 1.04, "end": 2.0, "text": "a"}], [1.0])
    assert out[0]["start"] == 1.0
    assert out[0]["snapped"] is True


def test_leaves_start_when_beat_outside_tolerance():
    out = pair_lyrics_to_beats([{"start": 1.5, "end": 2.0, "text": "a"}], [1.0])
    assert out[0]["start"] == 1.5
    assert out[0]["snapped"] is False


def test_custom_tolerance():
    out = pair_lyrics_to_beats(
        [{"start": 1.5, "end": 2.0, "text": "a"}], [1.0], tolerance=0.6
    )
    assert out[0]["start"] == 1.0
    assert out[0]["snapped"] is True


def test_snaps_to_section_boundary():
    out = pair_lyrics_to_beats(
        [{"start": 4.03, "end": 6.0, "text": "a"}],
        [1.0],
        [{"start": 4.0, "end": 8.0}],
    )
    assert out[0]["start"] == 4.0
    assert out[0]["snapped"] is True


def test_new_phrase_after_long_gap():
    out = pair_lyrics_to_beats(
        [
            {"start": 0.0, "end": 2.0, "text": "a"},
            {"start": 5.0, "end": 7.0, "text": "b"},
        ]
    )
    assert out[0]["phraseStart"] is True
    assert out[1]["phraseStart"] is True


def test_no_new_phrase_when_contiguous():
    out = pair_lyrics_to_beats(
        [
            {"start": 0.0, "end": 2.0, "text": "a"},
            {"start": 2.2, "end": 4.0, "text": "b"},
        ]
    )
    assert out[1]["phraseStart"] is False


def test_new_phrase_on_section_change():
    out = pair_lyrics_to_beats(
        [
            {"start": 0.0, "end": 2.0, "text": "a", "section": "VERSE"},
            {"start": 2.1, "end": 4.0, "text": "b", "section": "CHORUS"},
        ]
    )
    assert out[1]["phraseStart"] is True


def test_preserves_text_end_and_words():
    words = [{"word": "hi", "start": 1.04, "end": 1.5}]
    out = pair_lyrics_to_beats(
        [{"start": 1.04, "end": 2.0, "text": "hi", "section": "VERSE", "words": words}],
        [1.0],
    )
    assert out[0]["text"] == "hi"
    assert out[0]["end"] == 2.0
    assert out[0]["section"] == "VERSE"
    assert out[0]["words"] == words
