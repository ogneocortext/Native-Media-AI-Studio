"""
Local de-reverb service for vocal stems.

Invokes the dedicated ``dereverb-venv`` (Python 3.11.9, never an existing env)
running ``audio-separator`` 0.49.1 with the UVR MDX-Net model
``Reverb_HQ_By_FoxJoy.onnx``. Runs on CPU (onnxruntime CPU package), so it does
not compete for CUDA VRAM with stem separation / ComfyUI / music gen.

The model hash was verified at install time:
  MD5 a48e68edec810ee3f5b66a5fe3181e26  Reverb_HQ_By_FoxJoy.onnx  (66,780,123 bytes)

Outputs two stems beside the source:
  <stem>_(No Reverb)_Reverb_HQ_By_FoxJoy.wav   -> the dry vocal to keep
  <stem>_(Reverb)_Reverb_HQ_By_FoxJoy.wav       -> what was removed (keep for blending)
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

from ..core.config import PROJECT_ROOT
from .source_separation import find_stem_dir

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths — dedicated dereverb venv, never an existing environment
# ---------------------------------------------------------------------------

DEREVERB_PYTHON = r"D:\py-envs\dereverb-venv\Scripts\audio-separator.exe"
DEREVERB_MODEL = r"D:\py-envs\dereverb-venv\models\Reverb_HQ_By_FoxJoy.onnx"
DEREVERB_MODEL_MD5 = "a48e68edec810ee3f5b66a5fe3181e26"
DEREVERB_OUTPUT_DIR = PROJECT_ROOT / "output" / "audio" / "dereverb"
DEREVERB_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


class DereverbError(RuntimeError):
    """Raised when de-reverb fails."""


def _expected_output_names(input_path: Path) -> tuple[Path, Path]:
    """Return the (dry, reverb) output paths audio-separator writes.

    Naming: <input_stem>_(No Reverb)_<model_stem>.wav
            <input_stem>_(Reverb)_<model_stem>.wav
    """
    input_stem = input_path.stem
    model_stem = Path(DEREVERB_MODEL).stem  # Reverb_HQ_By_FoxJoy
    dry = DEREVERB_OUTPUT_DIR / f"{input_stem}_(No Reverb)_{model_stem}.wav"
    rev = DEREVERB_OUTPUT_DIR / f"{input_stem}_(Reverb)_{model_stem}.wav"
    return dry, rev


async def _run_dereverb(input_path: Path) -> dict[str, Any]:
    """Run the audio-separator CLI on *input_path* and return output info."""
    if not input_path.is_absolute():
        raise DereverbError(f"Input path must be absolute: {input_path}")
    if not input_path.exists() or not input_path.is_file():
        raise DereverbError(f"Input file not found: {input_path}")

    dry_path, reverb_path = _expected_output_names(input_path)

    # Remove stale outputs from a previous run so globbing isn't needed.
    dry_path.unlink(missing_ok=True)
    reverb_path.unlink(missing_ok=True)

    cmd = [
        DEREVERB_PYTHON,
        str(input_path),
        "-m",
        DEREVERB_MODEL,
        "--model_file_dir",
        str(Path(DEREVERB_MODEL).parent),
        "--output_dir",
        str(DEREVERB_OUTPUT_DIR),
        "--output_format",
        "WAV",
    ]

    logger.info("De-reverb starting: %s", input_path.name)
    start = time.time()

    try:
        proc = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            timeout=900,  # 15 min hard cap (measured 4.7 min for 165 s)
        )
    except subprocess.TimeoutExpired as exc:
        raise DereverbError(f"De-reverb timed out after {exc.timeout}s") from exc

    elapsed = time.time() - start

    if proc.returncode != 0:
        tail = proc.stderr[-1500:] if proc.stderr else "(no stderr)"
        logger.error("De-reverb failed (rc=%d): %s", proc.returncode, tail)
        raise DereverbError(f"De-reverb failed: {tail}")

    # Verify both outputs exist; fall back to glob if naming shifted.
    if not dry_path.exists():
        matches = sorted(DEREVERB_OUTPUT_DIR.glob(f"*{input_path.stem}*No Reverb*.wav"))
        if matches:
            dry_path = matches[-1]
        else:
            raise DereverbError(f"Dry stem not produced: expected {dry_path.name}")

    if not reverb_path.exists():
        matches = sorted(DEREVERB_OUTPUT_DIR.glob(f"*{input_path.stem}*Reverb*.wav"))
        if matches:
            reverb_path = matches[-1]
        else:
            raise DereverbError(f"Reverb stem not produced: expected {reverb_path.name}")

    logger.info(
        "De-reverb done in %.1fs: dry=%s reverb=%s",
        elapsed,
        dry_path.name,
        reverb_path.name,
    )

    return {
        "dry_path": str(dry_path),
        "reverb_path": str(reverb_path),
        "duration_seconds": round(elapsed, 1),
        "model": Path(DEREVERB_MODEL).name,
    }


async def dereverb_vocal(input_path: str | Path) -> dict[str, Any]:
    """Run de-reverb on a vocal stem given an absolute file path.

    Returns ``{ dry_path, reverb_path, duration_seconds, model }``.
    Raises :class:`DereverbError` on failure.
    """
    return await _run_dereverb(Path(input_path))


async def dereverb_library_stem(filename: str, stem: str = "vocals") -> dict[str, Any]:
    """Run de-reverb on a separated stem from the audio library.

    ``filename`` is an AUDIO_DIR-relative path to the original track. The
    separated stem is located via :func:`find_stem_dir` (tolerates hash
    prefixes, renames, model changes).

    Returns ``{ dry_path, reverb_path, duration_seconds, model }``.
    Raises :class:`DereverbError` on failure.
    """
    stem_dir = find_stem_dir(filename)
    if stem_dir is None:
        raise DereverbError(
            f"No separated stems found for {filename} -- run POST /api/audio/separate-file first"
        )

    stem_path = stem_dir / f"{stem}.wav"
    if not stem_path.exists():
        raise DereverbError(
            f"Stem '{stem}' not found in {stem_dir} -- available: "
            + ", ".join(p.stem for p in stem_dir.glob("*.wav"))
        )

    return await _run_dereverb(stem_path)
