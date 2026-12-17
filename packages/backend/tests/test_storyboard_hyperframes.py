"""Tests for the storyboard-to-HyperFrames compiler."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.storyboard_hyperframes import build_hyperframes_audio_payload, compile_storyboard


def test_compile_storyboard_writes_html_and_manifest(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Demo",
            "duration": 5,
            "scenes": [
                {
                    "id": "intro",
                    "start": 0,
                    "end": 2,
                    "title": "Intro",
                    "palette": {"base": "#000", "primary": "#123"},
                },
                {
                    "id": "outro",
                    "start": 2,
                    "end": 5,
                    "title": "Outro",
                    "description": "Final image",
                },
            ],
        },
        tmp_path,
        name="Demo Track",
    )
    assert result.scene_count == 2
    assert result.composition_path.name == "demo-track.html"
    assert result.composition_path.exists()
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scene_count"] == 2
    assert "STORYBOARD" in result.composition_path.read_text(encoding="utf-8")


def test_compile_storyboard_accepts_ollama_duration_contract(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "duration": 7,
            "scenes": [
                {
                    "scene_number": 1,
                    "title": "Opening",
                    "description": "Setup",
                    "duration_seconds": 3,
                },
                {
                    "scene_number": 2,
                    "title": "Payoff",
                    "description": "Resolution",
                    "duration_seconds": 4,
                },
            ],
        },
        tmp_path,
    )
    assert result.duration_seconds == 7
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scenes"][1]["start"] == 3


def test_build_hyperframes_audio_payload_is_deterministic() -> None:
    payload = build_hyperframes_audio_payload(
        {
            "duration_seconds": 1.0,
            "energy_curve": [0.2, 0.8],
            "beat_times": [0.5],
            "downbeat_times": [0.5],
        },
        {"lines": [{"start": 0, "end": 1, "text": "Hello"}]},
        fps=10,
        bands=4,
    )
    assert payload["fps"] == 10
    assert payload["totalFrames"] == 11
    assert len(payload["frames"]) == 11
    assert len(payload["frames"][0]["bands"]) == 4
    assert payload["frames"][5]["isBeat"] is True
    assert payload["frames"][5]["isDownbeat"] is True


def test_build_hyperframes_audio_payload_derives_four_four_downbeats() -> None:
    payload = build_hyperframes_audio_payload(
        {"duration_seconds": 2, "beat_times": [0, 0.5, 1, 1.5, 2]}, fps=10
    )
    assert payload["frames"][0]["isDownbeat"] is True
    assert payload["frames"][5]["isDownbeat"] is False
    assert payload["frames"][10]["isDownbeat"] is True


def test_compile_storyboard_rejects_overlap(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="invalid or overlapping timing"):
        compile_storyboard(
            {"duration": 5, "scenes": [{"start": 0, "end": 3}, {"start": 2, "end": 4}]}, tmp_path
        )


def test_compile_storyboard_requires_scenes(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="non-empty scenes or beats"):
        compile_storyboard({"duration": 5, "scenes": []}, tmp_path)


# ---------------------------------------------------------------------------
# S3: scene schema + grid-absolute compiler times
# ---------------------------------------------------------------------------


def test_scene_schema_fields_round_trip_into_manifest(tmp_path: Path) -> None:
    character_ref = {
        "asset": "sol.png",
        "identity_checklist": ["freckles", "sunglasses", "hoop earring"],
        "off_axis": True,
    }
    result = compile_storyboard(
        {
            "track": "Enriched",
            "duration": 6,
            "beat_times": [0, 1, 2, 3, 4, 5, 6],
            "bpm": 120.0,
            "scenes": [
                {
                    "id": "verse-1",
                    "start_beat": 0,
                    "end_beat": 3,
                    "section": "Verse 1",
                    "lyric_lines": [
                        {"section": "Verse 1", "index": 0},
                        {"section": "Verse 1", "index": 1},
                    ],
                    "framing": "medium",
                    "source_aspect": "768x1152",
                    "character_ref": character_ref,
                    "accent": {"type": "beat_pulse", "amount": 0.025},
                },
                {
                    "id": "hook",
                    "start_beat": 3,
                    "end_beat": 6,
                    "section": "Hook",
                },
            ],
        },
        tmp_path,
        name="enriched",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    first = manifest["scenes"][0]
    assert first["section"] == "Verse 1"
    assert first["lyric_lines"] == [
        {"section": "Verse 1", "index": 0},
        {"section": "Verse 1", "index": 1},
    ]
    assert first["framing"] == "medium"
    assert first["source_aspect"] == "768x1152"
    assert first["character_ref"] == character_ref
    assert first["accent"] == {"type": "beat_pulse", "amount": 0.025}
    assert first["start"] == 0.0
    assert first["end"] == 3.0
    # Absent fields are not defaulted into existence on the other scene.
    assert "framing" not in manifest["scenes"][1]
    assert "character_ref" not in manifest["scenes"][1]
    assert "accent" not in manifest["scenes"][1]


def test_grid_times_override_conflicting_duration_seconds(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "duration": 6,
            "beat_times": [0, 1, 2, 3, 4, 5, 6],
            "scenes": [
                {"id": "a", "start_beat": 0, "end_beat": 3, "duration_seconds": 2},
                {"id": "b", "start_beat": 3, "end_beat": 6, "duration_seconds": 99},
            ],
        },
        tmp_path,
        name="grid-wins",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scenes"][0]["start"] == 0.0
    assert manifest["scenes"][0]["end"] == 3.0
    assert manifest["scenes"][1]["start"] == 3.0
    assert manifest["scenes"][1]["end"] == 6.0


def test_legacy_manifest_is_unchanged(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Demo",
            "duration": 5,
            "scenes": [
                {
                    "id": "intro",
                    "start": 0,
                    "end": 2,
                    "title": "Intro",
                    "palette": {"base": "#000", "primary": "#123"},
                },
                {
                    "id": "outro",
                    "start": 2,
                    "end": 5,
                    "title": "Outro",
                    "description": "Final image",
                },
            ],
        },
        tmp_path,
        name="legacy",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest == {
        "title": "Demo",
        "track": "Demo",
        "duration": 5.0,
        "scene_count": 2,
        "scenes": [
            {
                "id": "intro",
                "title": "Intro",
                "description": "",
                "start": 0.0,
                "end": 2.0,
                "palette": {"base": "#000", "primary": "#123"},
                "camera": {},
            },
            {
                "id": "outro",
                "title": "Outro",
                "description": "Final image",
                "start": 2.0,
                "end": 5.0,
                "palette": {},
                "camera": {},
            },
        ],
    }


def test_manifest_carries_board_grid_metadata(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Meta",
            "duration": 4,
            "bpm": 123.0,
            "bpm_conflict": True,
            "grid_source": "studio-tracker",
            "beat_times": [0, 2, 4],
            "downbeats": [0, 2],
            "scenes": [{"id": "a", "start_beat": 0, "end_beat": 2}],
        },
        tmp_path,
        name="meta",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["bpm"] == 123.0
    assert manifest["bpm_conflict"] is True
    assert manifest["grid_source"] == "studio-tracker"
    assert manifest["beat_times"] == [0, 2, 4]
    assert manifest["downbeats"] == [0, 2]


def test_grid_scene_keeps_its_boundaries_across_a_removed_section(tmp_path: Path) -> None:
    """A not_sung gap must not stretch the previous scene's grid end."""
    result = compile_storyboard(
        {
            "duration": 8,
            "beat_times": [0, 2, 4, 6, 8],
            "scenes": [
                {"id": "verse-2", "start_beat": 0, "end_beat": 1},
                {"id": "hook", "start_beat": 3, "end_beat": 4},
            ],
        },
        tmp_path,
        name="gap",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scenes"][0]["end"] == 2.0
    assert manifest["scenes"][1]["start"] == 6.0
    assert manifest["scenes"][1]["end"] == 8.0


# ---------------------------------------------------------------------------
# S4: panel lifecycle + compiler exclusion
# ---------------------------------------------------------------------------


def test_rejected_panel_is_excluded_and_grid_times_hold(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "duration": 6,
            "beat_times": [0, 1, 2, 3, 4, 5, 6],
            "scenes": [
                {"id": "a", "start_beat": 0, "end_beat": 2, "state": "accepted"},
                {
                    "id": "b",
                    "start_beat": 2,
                    "end_beat": 4,
                    "state": "rejected",
                    "reject_reason": "generic Chinatown streetscape, wrong place",
                },
                {
                    "id": "c",
                    "start_beat": 4,
                    "end_beat": 6,
                    "state": "generated",
                    "panel_image": "panels/c.png",
                },
            ],
        },
        tmp_path,
        name="rejected",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))

    assert [scene["id"] for scene in manifest["scenes"]] == ["a", "c"]
    assert manifest["scenes"][0]["start"] == 0.0
    assert manifest["scenes"][0]["end"] == 2.0
    assert manifest["scenes"][0]["state"] == "accepted"
    assert manifest["scenes"][1]["start"] == 4.0
    assert manifest["scenes"][1]["end"] == 6.0
    assert manifest["scenes"][1]["state"] == "generated"
    assert manifest["scenes"][1]["panel_image"] == "panels/c.png"
    # The rejected scene's reason is data on the board, not on a surviving scene.
    assert all("reject_reason" not in scene for scene in manifest["scenes"])


def test_all_rejected_board_raises_the_named_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="all panels rejected"):
        compile_storyboard(
            {
                "duration": 4,
                "scenes": [
                    {
                        "id": "a",
                        "start": 0,
                        "end": 4,
                        "state": "rejected",
                        "reject_reason": "wrong place",
                    }
                ],
            },
            tmp_path,
            name="all-rejected",
        )


def test_camera_treatment_parses_authored_directives() -> None:
    from app.services.storyboard_hyperframes import _camera_treatment

    push = _camera_treatment("Slow push 0.99\u21921.01, letterbox 18px", None)
    assert push is not None
    assert push["move"] == "push_in"
    assert push["scale_from"] == 0.99
    assert push["scale_to"] == 1.01
    assert push["noise_px"] == 0.0

    handheld = _camera_treatment("Handheld 8px sin(t*0.14)", None)
    assert handheld is not None
    assert handheld["move"] == "handheld"
    assert handheld["noise_px"] == 8.0

    tilt_pan = _camera_treatment("Tilt up 2\u00b0, pan right", None)
    assert tilt_pan is not None
    assert tilt_pan["x_to_px"] == 20.0
    assert tilt_pan["y_to_px"] == -14.0

    reactive = _camera_treatment("Scale 1.02+bass*0.03, 10px pan", None)
    assert reactive is not None
    assert reactive["move"] == "static_scale"
    assert reactive["scale_from"] == reactive["scale_to"] == 1.02
    assert reactive["x_to_px"] == 10.0

    locked = _camera_treatment("Locked-off, no movement", None)
    assert locked is not None
    assert locked["move"] == "locked_off"
    assert locked["scale_from"] == locked["scale_to"] == 1.0
    assert locked["noise_px"] == 0.0

    assert _camera_treatment("", None) is None
    assert _camera_treatment(None, None) is None
    assert _camera_treatment(None, {}) is None


def test_camera_dict_numbers_win_over_text() -> None:
    from app.services.storyboard_hyperframes import _camera_treatment

    treatment = _camera_treatment("push", {"scale_to": 1.2, "noise_px": 3})
    assert treatment is not None
    assert treatment["move"] == "push_in"
    assert treatment["scale_from"] == 1.0
    assert treatment["scale_to"] == 1.2
    assert treatment["noise_px"] == 3.0


def _board_with_camera(camera_text: str) -> dict:
    return {
        "track": "Camera Demo",
        "duration": 4,
        "scenes": [
            {
                "id": "only",
                "start": 0,
                "end": 4,
                "title": "Only scene",
                "camera_text": camera_text,
            }
        ],
    }


def test_camera_acceptance_push_vs_locked_off(tmp_path: Path) -> None:
    # Item E acceptance, per the stage 2 skeleton: compile the same board
    # with a stated slow push and with locked-off, and the composition's
    # camera parameters must differ. Push board: {"move": "push_in",
    # "scale_from": 0.99, "scale_to": 1.01}. Locked board: {"move":
    # "locked_off", "scale_from": 1.0, "scale_to": 1.0}.
    push_dir = tmp_path / "push"
    locked_dir = tmp_path / "locked"
    push_result = compile_storyboard(
        _board_with_camera("Slow push 0.99\u21921.01"), push_dir, name="push"
    )
    locked_result = compile_storyboard(_board_with_camera("Locked-off"), locked_dir, name="locked")
    push_manifest = json.loads(push_result.manifest_path.read_text(encoding="utf-8"))
    locked_manifest = json.loads(locked_result.manifest_path.read_text(encoding="utf-8"))
    push_cam = push_manifest["scenes"][0]["camera_treatment"]
    locked_cam = locked_manifest["scenes"][0]["camera_treatment"]
    assert push_cam["move"] == "push_in"
    assert (push_cam["scale_from"], push_cam["scale_to"]) == (0.99, 1.01)
    assert locked_cam["move"] == "locked_off"
    assert (locked_cam["scale_from"], locked_cam["scale_to"]) == (1.0, 1.0)
    assert push_cam != locked_cam
    # The authored string itself rides into the manifest now.
    assert push_manifest["scenes"][0]["camera_text"] == "Slow push 0.99\u21921.01"
    # And the composition script consumes the treatment.
    html_text = push_result.composition_path.read_text(encoding="utf-8")
    assert "camera_treatment" in html_text
    assert "noise_px" in html_text


def test_camera_legacy_board_gains_no_treatment(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Legacy",
            "duration": 2,
            "scenes": [{"id": "a", "start": 0, "end": 2, "title": "A"}],
        },
        tmp_path,
        name="legacy",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert "camera_treatment" not in manifest["scenes"][0]
    assert "camera_text" not in manifest["scenes"][0]


def test_camera_treatment_seed_board_vocabulary() -> None:
    from app.services.storyboard_hyperframes import _camera_treatment

    wider = _camera_treatment("Wider 1.04", None)
    assert wider is not None
    assert wider["move"] == "static_scale"
    assert wider["scale_from"] == wider["scale_to"] == 1.04

    letterbox = _camera_treatment("Letterbox 18px static", None)
    assert letterbox is not None
    assert letterbox["move"] == "locked_off"

    hold = _camera_treatment("Hold then fade", None)
    assert hold is not None
    assert hold["move"] == "locked_off"

    named = _camera_treatment("Mirror Bridge 01", None)
    assert named is not None
    assert named["move"] == "default"


def test_locks_and_end_state_ride_the_manifest(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Locks Compile",
            "duration": 4,
            "locks": {"camera_policy": "locked-off and slow pushes only"},
            "scenes": [
                {
                    "id": "a",
                    "start": 0,
                    "end": 4,
                    "title": "A",
                    "end_state": "Subject seated, facing camera",
                }
            ],
        },
        tmp_path,
        name="locks-compile",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["locks"] == {"camera_policy": "locked-off and slow pushes only"}
    assert manifest["scenes"][0]["end_state"] == "Subject seated, facing camera"


def test_prompt_preview_fields_ride_the_manifest(tmp_path: Path) -> None:
    result = compile_storyboard(
        {
            "track": "Preview Demo",
            "duration": 4,
            "scenes": [
                {
                    "id": "a",
                    "start": 0,
                    "end": 4,
                    "title": "A",
                    "prompt_text": "singer at a window, violet light, 35mm",
                    "prompt_locked": True,
                }
            ],
        },
        tmp_path,
        name="preview-demo",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    scene = manifest["scenes"][0]
    assert scene["prompt_text"] == "singer at a window, violet light, 35mm"
    assert scene["prompt_locked"] is True


def test_motion_record_rides_the_manifest(tmp_path: Path) -> None:
    motion = {
        "keyframes": [
            {"t": 0.0, "x": 0.0, "z": 0.0, "facing_deg": 0, "pose": "stand"},
            {"t": 2.0, "x": 1.5, "z": -0.5, "facing_deg": 90, "pose": "step"},
        ]
    }
    result = compile_storyboard(
        {
            "track": "Motion Demo",
            "duration": 4,
            "scenes": [
                {
                    "id": "a",
                    "start": 0,
                    "end": 4,
                    "title": "A",
                    "motion": motion,
                }
            ],
        },
        tmp_path,
        name="motion-demo",
    )
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["scenes"][0]["motion"] == motion
