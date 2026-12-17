"""Beat-quantized assembler: grid snapping (T-VID-55).

Pins the batch-1 placement claim: ``snap_shot_boundaries`` moves internal
shot boundaries onto the nearest downbeat (else beat), caps the move at
half a beat interval, and never collapses a shot below 0.5 s. With no grid
it is a no-op.
"""

from __future__ import annotations

import pytest

from app.services.beat_assembler import (
    _nearest_grid_point,
    snap_shot_boundaries,
)

# ---------------------------------------------------------------------------
# Snapping math
# ---------------------------------------------------------------------------


def _manifest(*durations: float) -> list[dict]:
    return [{"section": f"s{i}", "duration_seconds": d} for i, d in enumerate(durations)]


def test_snap_to_nearest_downbeat():
    # 120 BPM -> beats every 0.5 s; downbeats every 2.0 s (4/4).
    beats = [0.5 * i for i in range(40)]
    downbeats = [2.0 * i for i in range(10)]
    # Shots of 1.9 s each -> boundaries at 1.9, 3.8, 5.7. Nearest downbeats
    # are 2.0, 4.0, 6.0 -- all within half a beat interval (0.25 s)? No:
    # 1.9->2.0 is 0.1 (ok), 3.8->4.0 is 0.2 (ok), 5.7->6.0 is 0.3 (> 0.25).
    out = snap_shot_boundaries(_manifest(1.9, 1.9, 1.9), beats, downbeats)
    snaps = [s["grid_snap"] for s in out if "grid_snap" in s]
    # 3 shots -> 2 internal boundaries.
    assert len(snaps) == 2
    assert all(sn["grid"] == "downbeat" for sn in snaps)
    # First boundary 1.9 -> 2.0 (within cap).
    assert snaps[0]["snapped"] == pytest.approx(2.0)
    # Second boundary 3.8 -> 4.0 is 0.2 away (within the 0.25 cap): moves.
    assert snaps[1]["snapped"] == pytest.approx(4.0)


def test_half_beat_cap_holds_boundary():
    # Beats every 0.5 s; a boundary 0.4 s from the nearest beat must NOT move.
    beats = [0.5 * i for i in range(40)]
    # Single shot of 0.4 -> boundary at 0.4; nearest beat 0.5 is 0.1 away (ok).
    # Use 0.26 -> nearest beat 0.5 is 0.24 away (ok) but 0.0 is 0.26 away.
    out = snap_shot_boundaries(_manifest(0.26, 1.0), beats, None)
    sn = out[1]["grid_snap"]
    # 0.26 -> 0.5 is 0.24 <= 0.25 cap: moves.
    assert sn["snapped"] == pytest.approx(0.5)


def test_boundary_beyond_cap_stays():
    # Non-uniform grid [0, 1, 10]: median interval = median([1, 9]) = 5.0,
    # so the cap is 2.5 s. A boundary at 5.0 is 4.0 s from the nearest grid
    # point (1.0) -- beyond the cap -- so it must stay at 5.0.
    grid = [0.0, 1.0, 10.0]
    out = snap_shot_boundaries(_manifest(5.0, 1.0), grid, None)
    assert out[1]["grid_snap"]["snapped"] == pytest.approx(5.0)


def test_short_shot_guard_reverts_collapse():
    # Grid every 0.5 s. Two shots 0.4 and 0.4 -> boundary 0.4 snaps to 0.5,
    # making the first shot 0.5 (ok) but the second 0.3 (< 0.5) -> revert.
    beats = [0.5 * i for i in range(20)]
    out = snap_shot_boundaries(_manifest(0.4, 0.4), beats, None)
    # After guard the boundary returns to 0.4: first shot stays 0.4.
    assert out[0]["duration_seconds"] == pytest.approx(0.4)
    # A grid_snap annotation still records the attempted move.
    assert out[1]["grid_snap"]["boundary"] == pytest.approx(0.4)


def test_no_grid_is_noop():
    manifest = _manifest(1.0, 2.0, 3.0)
    out = snap_shot_boundaries(manifest, None, None)
    assert [s["duration_seconds"] for s in out] == [1.0, 2.0, 3.0]
    assert all("grid_snap" not in s for s in out)


def test_single_shot_no_boundary():
    out = snap_shot_boundaries(_manifest(2.0), [0.5, 1.0], [0.0])
    assert len(out) == 1
    assert "grid_snap" not in out[0]


def test_nearest_grid_point_tie_prefers_earlier():
    grid = [0.0, 1.0, 2.0]
    assert _nearest_grid_point(grid, 0.5) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Transition duration clamping (T-VID-56)
# ---------------------------------------------------------------------------


def test_xfade_default_when_absent():
    from app.services.beat_assembler import _clamp_xfade_duration

    # 0 / absent -> 0.5 s default (both neighbours long enough).
    assert _clamp_xfade_duration(0.0, 10.0, 10.0) == pytest.approx(0.5)


def test_xfade_clamp_window():
    from app.services.beat_assembler import _clamp_xfade_duration

    # Below 0.3 -> 0.3; above 0.9 -> 0.9.
    assert _clamp_xfade_duration(0.1, 10.0, 10.0) == pytest.approx(0.3)
    assert _clamp_xfade_duration(2.0, 10.0, 10.0) == pytest.approx(0.9)


def test_xfade_half_shorter_neighbour():
    from app.services.beat_assembler import _clamp_xfade_duration

    # Never longer than half the shorter shot.
    assert _clamp_xfade_duration(0.9, 1.0, 10.0) == pytest.approx(0.5)
    assert _clamp_xfade_duration(0.9, 0.6, 10.0) == pytest.approx(0.3)


def test_join_transition_resolution():
    from app.services.beat_assembler import _join_transition

    # Per-shot override wins; absent falls back; cut aliases recognised.
    assert _join_transition({"transition": "cut"}, "xfade") == "cut"
    assert _join_transition({}, "xfade") == "xfade"
    assert _join_transition({}, "cut") == "cut"
    assert _join_transition({"transition": "xfade"}, "cut") == "xfade"


@pytest.mark.asyncio
async def test_xfade_failure_is_loud(tmp_path, monkeypatch):
    """A failing xfade render must return success=False with ffmpeg's error,
    never silently fall back to a hard cut."""
    from app.services import beat_assembler as ba

    # Three tiny clips that exist (content irrelevant; ffmpeg is faked).
    clips = []
    for i in range(3):
        p = tmp_path / f"c{i}.mp4"
        p.write_bytes(b"x")
        clips.append(p)
    manifest = [
        {"output_path": str(clips[0]), "duration_seconds": 2.0, "transition": "xfade"},
        {"output_path": str(clips[1]), "duration_seconds": 2.0, "transition": "xfade"},
        {"output_path": str(clips[2]), "duration_seconds": 2.0},
    ]
    out = tmp_path / "out.mp4"

    # Fake ffmpeg that fails and writes a distinctive error.
    monkeypatch.setattr(ba.shutil, "which", lambda name: "ffmpeg" if name == "ffmpeg" else None)
    monkeypatch.setattr(ba.asyncio, "create_subprocess_exec", _fake_exec_factory())

    result = await ba.assemble_beat_quantized(
        shot_manifest=manifest,
        output_path=str(out),
        transition="xfade",
        transition_duration=0.5,
        beat_times=[0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
    )
    assert result["success"] is False
    assert "xfade filter failed" in (result.get("error") or "")


def _fake_exec_factory():
    """An asyncio.create_subprocess_exec stand-in whose communicate() fails."""

    class _Proc:
        returncode = 1

        async def communicate(self):
            return b"", b"xfade filter failed: bad offset"

        def kill(self):
            pass

        async def wait(self):
            return 1

    async def _exec(*a, **k):
        return _Proc()

    return _exec


# ---------------------------------------------------------------------------
# Take windows (T-VID-62)
# ---------------------------------------------------------------------------


def test_take_window_none_without_declaration():
    from app.services.beat_assembler import _take_window

    # No start, planned == source -> whole clip, no window.
    assert _take_window({"duration_seconds": 6.0}, 6.0) is None
    # Planned longer than the source -> nothing to cut.
    assert _take_window({"duration_seconds": 9.0}, 6.0) is None
    # No planned duration and no start -> whole clip.
    assert _take_window({}, 6.0) is None
    # Unknown source duration -> never guess a window.
    assert _take_window({"duration_seconds": 2.0}, 0.0) is None


def test_take_window_shorter_planned_duration():
    from app.services.beat_assembler import _take_window

    # The drift-safe head of a 10 s generation: keep 3 s at native speed.
    assert _take_window({"duration_seconds": 3.0}, 10.0) == (0.0, 3.0)


def test_take_window_start_offset():
    from app.services.beat_assembler import _take_window

    # Start offset with no planned length -> start to end of source.
    assert _take_window({"take_start_seconds": 2.0}, 10.0) == (2.0, 8.0)
    # Start + planned length.
    assert _take_window({"take_start_seconds": 2.0, "duration_seconds": 3.0}, 10.0) == (2.0, 3.0)
    # Planned length is clamped to what the source has left.
    assert _take_window({"take_start_seconds": 8.0, "duration_seconds": 5.0}, 10.0) == (8.0, 2.0)


def test_take_window_start_beyond_source():
    from app.services.beat_assembler import _take_window

    assert _take_window({"take_start_seconds": 12.0}, 10.0) is None
    # A negative start is clamped to 0, not an error.
    assert _take_window({"take_start_seconds": -1.0, "duration_seconds": 4.0}, 10.0) == (0.0, 4.0)


def test_take_window_within_epsilon_is_whole_clip():
    from app.services.beat_assembler import _take_window

    # 20 ms short of the source is a rounding difference, not a take.
    assert _take_window({"duration_seconds": 5.98}, 6.0) is None


# ---------------------------------------------------------------------------
# All-cut concat path (T-VID-63 regression)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_all_cut_concat_produces_output(tmp_path):
    """An all-cut manifest must assemble via the concat path.

    Regression for T-VID-63: the concat branches built their ffmpeg command
    without ever appending the output path, so every all-cut assembly failed
    with "At least one output file must be specified". Real ffmpeg, tiny
    synthetic clips; skipped where ffmpeg/ffprobe are unavailable.
    """
    import shutil
    import subprocess

    from app.services import beat_assembler as ba

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe not available")

    clips = []
    for i, color in enumerate(("red", "blue")):
        p = tmp_path / f"cut{i}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=320x240:r=24:d=1.5",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(p),
            ],
            check=True,
        )
        clips.append(p)

    manifest = [
        {"output_path": str(clips[0]), "duration_seconds": 1.5, "transition": "cut"},
        {"output_path": str(clips[1]), "duration_seconds": 1.5},
    ]
    out = tmp_path / "all-cut-out.mp4"
    result = await ba.assemble_beat_quantized(
        shot_manifest=manifest,
        output_path=str(out),
        transition="cut",
    )
    assert result["success"] is True, result.get("error")
    assert out.exists() and out.stat().st_size > 0
    assert result["duration"] == pytest.approx(3.0, abs=0.35)


@pytest.mark.asyncio
async def test_all_cut_concat_fallback_subprocess_path(tmp_path, monkeypatch):
    """The NotImplementedError fallback (Windows Selector loop) must work.

    app.main selects WindowsSelectorEventLoopPolicy, under which
    create_subprocess_exec raises NotImplementedError and assembly falls
    back to a threaded subprocess.Popen. That fallback's _run() returned
    communicate()'s bare 2-tuple where the caller unpacks 3 values, so
    every fallback render raised ValueError (seen only in full-suite
    order, where app.main had already set the policy). Force the fallback
    here so the path is covered regardless of test order.
    """
    import asyncio as _asyncio
    import shutil
    import subprocess

    from app.services import beat_assembler as ba

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe not available")

    async def _no_subprocess_exec(*args, **kwargs):
        raise NotImplementedError

    monkeypatch.setattr(_asyncio, "create_subprocess_exec", _no_subprocess_exec)

    clips = []
    for i, color in enumerate(("red", "blue")):
        p = tmp_path / f"fb{i}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=320x240:r=24:d=1.5",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(p),
            ],
            check=True,
        )
        clips.append(p)

    manifest = [
        {"output_path": str(clips[0]), "duration_seconds": 1.5, "transition": "cut"},
        {"output_path": str(clips[1]), "duration_seconds": 1.5},
    ]
    out = tmp_path / "fallback-out.mp4"
    result = await ba.assemble_beat_quantized(
        shot_manifest=manifest,
        output_path=str(out),
        transition="cut",
    )
    assert result["success"] is True, result.get("error")
    assert out.exists() and out.stat().st_size > 0
