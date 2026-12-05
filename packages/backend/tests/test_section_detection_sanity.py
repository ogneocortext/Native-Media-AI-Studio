"""Section-detection sanity (T-VID-57).

Unit-tests ``_generate_sections_from_analysis`` directly with synthetic
inputs (no real audio file). Pins the four guarantees the live Outrun the
Dawn failure violated:

1. Sections tile ``[0, duration]`` exactly -- no gaps, overlaps, or
   zero-length entries.
2. No single section spans more than ~60% of the track (the old flat
   89% "chorus").
3. Section energy is relative to the track's own envelope, never a flat
   100% plateau.
4. A flat envelope / short track does not crash and still tiles.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def _gen():
    from app.api.audio_analysis import _generate_sections_from_analysis

    return _generate_sections_from_analysis


def _assert_tiling(sections, duration, max_frac=0.60):
    assert sections, "no sections produced"
    # Contiguous from 0, no gaps/overlaps.
    assert sections[0]["start"] == 0.0, sections[0]
    for i, sec in enumerate(sections):
        assert sec["end"] > sec["start"], f"zero-length section {sec}"
        if i > 0:
            assert sec["start"] == sections[i - 1]["end"], f"gap/overlap at {sec}"
    # Exact end.
    assert sections[-1]["end"] == round(float(duration), 2), sections[-1]
    # No section over the cap.
    for sec in sections:
        span = sec["end"] - sec["start"]
        assert span <= duration * max_frac + 0.05, f"section too long: {sec}"


def _outrun_envelope(n, duration):
    """Low head, mid verses, high choruses, dip ~140-160 s (Outrun-shaped)."""
    env = []
    for i in range(n):
        t = (i / n) * duration
        if t < 16.6:
            v = 0.15  # intro
        elif t < 60:
            v = 0.45  # verse
        elif t < 140:
            v = 0.85  # chorus
        elif t < 160:
            v = 0.30  # sax break / dip
        elif t < 195:
            v = 0.80  # final chorus
        else:
            v = 0.20  # outro
        env.append(v)
    return env


def test_outrun_shaped_tiling_and_split():
    gen = _gen()
    duration = 209.3
    tempo = 100.0
    beat_times = [60.0 / tempo * i for i in range(int(duration / (60.0 / tempo)) + 1)]
    onset_times = list(beat_times)
    rms = _outrun_envelope(400, duration)

    sections = gen(duration, tempo, beat_times, onset_times, rms, hop_length=512, sample_rate=22050)
    _assert_tiling(sections, duration)

    # Chorus energy is the hottest class, but nothing is a flat 100% plateau.
    energies = [s["energy"] for s in sections]
    assert max(energies) < 1.0, f"flat 100% plateau: {energies}"
    chorus_e = [s["energy"] for s in sections if s["type"] == "chorus"]
    assert chorus_e, "expected at least one chorus"
    assert max(chorus_e) >= max(energies) - 0.2, "chorus should be among the hottest"


def test_flat_envelope_no_crash_low_confidence():
    gen = _gen()
    duration = 120.0
    tempo = 120.0
    beat_times = [0.5 * i for i in range(int(duration / 0.5) + 1)]
    rms = [0.5] * 300  # perfectly flat

    sections = gen(duration, tempo, beat_times, list(beat_times), rms, 512, 22050)
    _assert_tiling(sections, duration)
    # Flat envelope -> confidences are low (positional, not evidence).
    assert all(s["confidence"] <= 0.6 for s in sections), [s["confidence"] for s in sections]


def test_short_track_tiles():
    gen = _gen()
    duration = 20.0
    tempo = 140.0
    beat_times = [60.0 / tempo * i for i in range(int(duration / (60.0 / tempo)) + 1)]
    rms = [0.3, 0.6, 0.9, 0.4, 0.7, 0.2] * 3

    sections = gen(duration, tempo, beat_times, list(beat_times), rms, 512, 22050)
    _assert_tiling(sections, duration)


def test_zero_duration_returns_full():
    gen = _gen()
    sections = gen(0.0, 120.0, [], [], [], 512, 22050)
    assert len(sections) == 1
    assert sections[0]["type"] == "full"
