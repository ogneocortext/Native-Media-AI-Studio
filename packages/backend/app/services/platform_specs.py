"""Platform delivery specs for music-video / social exports.

Single source of truth for the loudness, true-peak, resolution, and
container targets each destination expects. Values compiled from
platform documentation and measured normalization behavior (see
``docs/knowledge-library/technical/music-video-platform-workflows-december-2026.md``).

LUFS targets are *integrated* loudness; true peak is the ceiling that
keeps platform limiters from ducking transients.
"""

from __future__ import annotations

from typing import Any

# Platform presets. ``lufs``/``tp`` drive loudnorm; ``width``/``height``
# describe the canonical delivery frame; ``notes`` carries the caveats
# that actually cause rejections (routing rules, QC gates).
PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube (long-form)",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "lufs": -14.0,
        "tp": -1.0,
        "audio": "AAC-LC 48 kHz stereo ~384 kbps",
        "container": "MP4 (moov faststart), H.264 High",
        "notes": (
            "YouTube only turns audio DOWN toward -14 LUFS; deliver at "
            "-14 to avoid gain reduction. Square/vertical uploads under "
            "3 min are routed to Shorts instead."
        ),
    },
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "aspect": "9:16",
        "width": 1080,
        "height": 1920,
        "lufs": -14.0,
        "tp": -1.0,
        "audio": "AAC-LC 48 kHz stereo",
        "container": "MP4, H.264",
        "notes": "Max 3 minutes; vertical or square under 3 min routes here.",
    },
    "tiktok": {
        "label": "TikTok",
        "aspect": "9:16",
        "width": 1080,
        "height": 1920,
        "lufs": -14.0,
        "tp": -1.0,
        "audio": "AAC 48 kHz stereo 256 kbps",
        "container": "MP4 (H.264) or WebM",
        "notes": (
            "No published loudness target; -14 LUFS/-1 dBTP is the working "
            "standard. Phone speakers are the venue -- headroom beats peak "
            "loudness."
        ),
    },
    "instagram_reels": {
        "label": "Instagram Reels",
        "aspect": "9:16",
        "width": 1080,
        "height": 1920,
        "lufs": -14.0,
        "tp": -1.0,
        "audio": "AAC 48 kHz stereo",
        "container": "MP4/MOV, H.264 or HEVC",
        "notes": (
            "Reels over 3 min post but lose recommendations. Keep key "
            "content clear of top/bottom UI safe areas."
        ),
    },
    "instagram_feed": {
        "label": "Instagram feed",
        "aspect": "1:1 or 4:5",
        "width": 1080,
        "height": 1080,
        "lufs": -14.0,
        "tp": -1.0,
        "audio": "AAC 48 kHz stereo",
        "container": "MP4, H.264",
        "notes": "60 s teaser is the standard feed unit.",
    },
    "spotify_canvas": {
        "label": "Spotify Canvas",
        "aspect": "9:16 or 1:1",
        "width": 720,
        "height": 1280,
        "lufs": None,
        "tp": None,
        "audio": "n/a (visual loop)",
        "container": "MP4/H.264 or GIF, 3-8 s loop",
        "notes": "Canvas is a visual loop, not a video export -- no loudness target.",
    },
    "broadcast_us": {
        "label": "Broadcast US (ATSC A/85)",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "lufs": -24.0,
        "tp": -2.0,
        "audio": "PCM or AAC per deliverable spec",
        "container": "ProRes 422 HQ / MXF",
        "notes": (
            "Streaming-loudness masters FAIL broadcast QC -- a -14 LUFS "
            "music video must be re-mastered, not re-exported."
        ),
    },
    "broadcast_eu": {
        "label": "Broadcast EU (EBU R128)",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "lufs": -23.0,
        "tp": -1.0,
        "audio": "PCM or AAC per deliverable spec",
        "container": "ProRes 422 HQ / MXF",
        "notes": "Same re-master requirement as US broadcast.",
    },
}

# Streaming-family default used when the caller names no platform.
DEFAULT_PLATFORM = "youtube"


def get_spec(platform: str) -> dict[str, Any] | None:
    """Return the spec dict for a platform key, or None if unknown."""
    return PLATFORM_SPECS.get(platform.strip().lower())


def list_specs() -> list[dict[str, Any]]:
    """All presets with their key, for GET /platform-specs."""
    return [
        {"platform": key, **spec} for key, spec in PLATFORM_SPECS.items()
    ]
