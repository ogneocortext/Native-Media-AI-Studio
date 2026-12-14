"""
Shared audio path/extension constants for the /api/audio route modules.

Extracted from ``app/api/audio.py``, ``app/api/audio_stems.py`` and
``app/api/audio_edit.py`` which previously mirrored these values by hand to
avoid circular imports (all three routers are registered under the same
``/api/audio`` prefix in ``main.py``, so no one module can import another).

Single source of truth: change here and all three route modules stay in sync.
"""

from __future__ import annotations

from pathlib import Path

from ..core.config import PROJECT_ROOT

# Root directory for all audio library files.
AUDIO_DIR = PROJECT_ROOT / "output" / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

# Audio extracted/converted from video lives in its own subfolder so it is not
# mixed with native audio library files.
VIDEO_EXTRACTED_AUDIO_DIR = AUDIO_DIR / "video-extracted"
VIDEO_EXTRACTED_AUDIO_DIR.mkdir(parents=True, exist_ok=True)

# File extensions accepted for audio uploads / edits.
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a", ".wma", ".aac"}

_AUDIO_ROOT = AUDIO_DIR.resolve()


def confined_audio_path(normalized: str) -> Path | None:
    """Resolve a library-relative name to a path confined under AUDIO_DIR.

    ``..`` and a leading ``/`` are rejected by callers before this runs, but
    an absolute path (``C:/x.wav``) survives those checks and
    ``AUDIO_DIR / absolute`` lets pathlib substitute the absolute operand
    wholesale -- which would read or analyze arbitrary files outside the
    audio library. Returns None for anything that escapes the root.
    """
    candidate = Path(normalized)
    if candidate.is_absolute() or candidate.drive:
        return None
    resolved = (AUDIO_DIR / candidate).resolve()
    if not resolved.is_relative_to(_AUDIO_ROOT):
        return None
    return resolved


__all__ = [
    "AUDIO_DIR",
    "VIDEO_EXTRACTED_AUDIO_DIR",
    "ALLOWED_EXTENSIONS",
    "confined_audio_path",
]
