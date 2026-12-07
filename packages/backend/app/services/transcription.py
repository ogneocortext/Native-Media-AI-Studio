"""
Audio Transcription Service using faster-whisper.

Provides word-level timestamped transcription for lyric synchronization.
Runs locally on CUDA GPU - no cloud dependencies.

This module is the single implementation shared by the API layer
(`app/api/transcription.py`, which owns the HTTP routes).

Usage:
    # Single file transcription
    POST /api/audio/transcribe
    { "filename": "track.mp3", "language": "en" }

    # Get stored transcription
    GET /api/audio/transcript/{filename}

    # Get LRC format
    GET /api/audio/transcript/lrc/{filename}
"""

import logging
import os
import re
from pathlib import Path

from ..core.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Directory for storing transcriptions (project root level, CWD-independent)
TRANSCRIPT_DIR = PROJECT_ROOT / "transcriptions"
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

# Model size: "tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"
# "large-v3" is most accurate but needs ~6GB VRAM (fp16)
# "large-v3-turbo" is near-large quality with 4 decoder layers -- fast (~3GB fp32)
# "medium" is a good balance (~3GB VRAM)
# "small" works on most GPUs (~2GB VRAM)
DEFAULT_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "large-v3-turbo")

# ---------------------------------------------------------------------------
# Lazy-initialized model (loads on first use to avoid startup delay)
# ---------------------------------------------------------------------------

_model = None
_model_size: str | None = None


def _register_nvidia_dll_dirs() -> None:
    """Expose pip-installed cuBLAS/cuDNN DLLs to CTranslate2 on Windows.

    The nvidia-*-cu12 pip wheels install DLLs under site-packages/nvidia/*/bin,
    which is not on the default DLL search path -- without this, WhisperModel
    fails to initialize on CUDA.
    """
    if os.name != "nt":
        return
    import sys

    nvidia = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for sub in ("cublas", "cudnn", "cuda_nvrtc"):
        bin_dir = nvidia / sub / "bin"
        if bin_dir.exists():
            try:
                os.add_dll_directory(str(bin_dir))
            except OSError:
                pass


def _whisper_device_config() -> tuple[str, str]:
    """Pick device/compute_type CTranslate2 can actually run on this machine.

    GPU int8 needs sm_75+ (Turing) and GPU float16 needs sm_70+ (Volta);
    Pascal cards (sm_61, e.g. GTX 1070 Ti) only support float32 on CUDA.
    """
    try:
        import torch

        if not torch.cuda.is_available():
            return "cpu", "int8"
        major, _minor = torch.cuda.get_device_capability()
        if major >= 7:
            return "cuda", "float16"
        return "cuda", "float32"
    except ImportError:
        return "cpu", "int8"


def get_model(model_size: str = DEFAULT_MODEL_SIZE):
    """Lazy-load the Whisper model."""
    global _model, _model_size
    if _model is None or _model_size != model_size:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper not installed. Run: pip install faster-whisper"
            ) from exc

        _register_nvidia_dll_dirs()
        device, compute_type = _whisper_device_config()

        logger.info(f"Loading Whisper model '{model_size}' on {device} ({compute_type})")
        _model = WhisperModel(model_size, device=device, compute_type=compute_type)
        _model_size = model_size
    return _model


# ---------------------------------------------------------------------------
# Transcription logic
# ---------------------------------------------------------------------------


def transcribe_audio(
    audio_path: str,
    language: str | None = None,
    model_size: str = DEFAULT_MODEL_SIZE,
) -> dict:
    """
    Transcribe audio file with word-level timestamps.

    Returns dict with:
        - language: detected language
        - duration: audio duration in seconds
        - segments: list of {text, start, end, words: [{word, start, end, probability}]}
    """
    model = get_model(model_size)

    segments_gen, info = model.transcribe(
        audio_path,
        language=language,
        vad_filter=True,  # Voice Activity Detection - skips silence
        beam_size=5,
        # Word-level timestamps are what the frontend's word-highlight
        # (WordHighlight) and result_to_word_level_lrc consume; without this
        # flag segment.words is always empty and no karaoke timing exists.
        word_timestamps=True,
    )

    result = {
        "language": info.language,
        "language_probability": info.language_probability,
        "duration": info.duration,
        "segments": [],
    }

    for segment in segments_gen:
        seg_data = {
            "text": segment.text.strip(),
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "words": [],
        }
        if segment.words:
            for word in segment.words:
                seg_data["words"].append(
                    {
                        "word": word.word.strip(),
                        "start": round(word.start, 3),
                        "end": round(word.end, 3),
                        "probability": round(word.probability, 3),
                    }
                )
        result["segments"].append(seg_data)

    return result


def pair_lyrics_to_beats(
    segments: list[dict],
    beats: list[float] | None = None,
    sections: list[dict] | None = None,
    tolerance: float = 0.15,
    phrase_gap: float = 1.0,
) -> list[dict]:
    """Pair transcript segments with the beat grid and section boundaries.

    Mirrors the frontend ``packages/frontend/src/shared/timingPairing.ts`` so
    the backend TimingContract and the live UI agree on where phrases start
    and which line entrances are beat-snapped. Returns new dicts; inputs are
    untouched.

    Each output row: ``{text, start, end, phraseStart, snapped[, section]
    [, words]}``.
    """
    if not segments:
        return []
    section_starts = [float(s["start"]) for s in (sections or []) if "start" in s]
    targets = [float(b) for b in (beats or [])] + section_starts
    out: list[dict] = []
    prev_end = float("-inf")
    prev_section: str | None = None
    for i, seg in enumerate(segments):
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", start))
        section = seg.get("section")
        section_changed = i > 0 and (section or "") != (prev_section or "")
        phrase_start = i == 0 or (start - prev_end > phrase_gap) or section_changed
        snapped = False
        if targets:
            best: float | None = None
            best_d = tolerance
            for t in targets:
                d = abs(t - start)
                if d <= best_d:
                    best_d = d
                    best = t
            if best is not None and best != start:
                start = best
                snapped = True
        row: dict = {
            "text": seg.get("text", ""),
            "start": round(start, 3),
            "end": round(end, 3),
            "phraseStart": phrase_start,
            "snapped": snapped,
        }
        if section:
            row["section"] = section
        if seg.get("words"):
            row["words"] = seg["words"]
        out.append(row)
        prev_end = end
        prev_section = section
    return out


def result_to_lrc(result: dict) -> str:
    """Convert transcription result to LRC (lyric) format.

    LRC format:
        [mm:ss.xx] lyric text
        [mm:ss.xx] next line

    Word-level highlighting (optional):
        [mm:ss.xx]<mm:ss.xx> word <mm:ss.xx> word ...
    """
    lines = []
    lines.extend(
        (f"[ti:{result.get('filename', '')}]", f"[lang:{result.get('language', 'unknown')}]", "")
    )

    for seg in result["segments"]:
        # Convert seconds to mm:ss.xx
        mins = int(seg["start"] // 60)
        secs = seg["start"] % 60
        timestamp = f"[{mins:02d}:{secs:05.2f}]"
        lines.append(f"{timestamp} {seg['text']}")

    return "\n".join(lines)


def result_to_word_level_lrc(result: dict) -> str:
    """Convert to LRC with word-level timestamps for karaoke-style display.

    Format:
        [mm:ss.xx] line text
        [mm:ss.xx]<mm:ss.xx> word1 <mm:ss.xx> word2 ...
    """
    lines = []
    lines.extend((f"[ti:{result.get('filename', '')}]", ""))

    for seg in result["segments"]:
        if not seg["words"]:
            mins = int(seg["start"] // 60)
            secs = seg["start"] % 60
            lines.append(f"[{mins:02d}:{secs:05.2f}] {seg['text']}")
            continue

        # Line-level timestamp
        line_start = seg["words"][0]["start"]
        mins = int(line_start // 60)
        secs = line_start % 60
        line_ts = f"[{mins:02d}:{secs:05.2f}]"

        # Word-level timestamps for highlighting
        word_parts = []
        for w in seg["words"]:
            w_mins = int(w["start"] // 60)
            w_secs = w["start"] % 60
            word_parts.append(f"<{w_mins:02d}:{w_secs:05.2f}>{w['word']}")

        lines.append(f"{line_ts} {' '.join(word_parts)}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------


def get_audio_path(filename: str) -> Path | None:
    """Resolve audio file path from filename.

    Searches the known audio locations first, then falls back to treating
    the filename as a project-relative or absolute path (used when the
    frontend passes a stored_path from the Media Library). Absolute paths
    and ``..`` components are confined to PROJECT_ROOT — whisper must not
    read arbitrary files off disk.
    """
    from ..core.paths import is_within

    name = Path(filename)
    if name.is_absolute() or ".." in name.parts:
        if name.is_absolute() and is_within(PROJECT_ROOT, name) and name.is_file():
            return name
        return None
    search_paths = [
        PROJECT_ROOT / "output" / "audio" / name,
        PROJECT_ROOT / "uploads" / "audio" / name,
        PROJECT_ROOT / "audio" / name,
        PROJECT_ROOT / name,
    ]
    for p in search_paths:
        if p.is_file():
            return p
    # Recursive fallback: the audio library lists tracks that live in
    # subdirectories (e.g. output/audio/video-extracted/), and the file
    # server resolves a bare basename there. Without this, such a track can
    # be played but not transcribed (404). Require a unique match so an
    # ambiguous basename is never guessed.
    audio_root = PROJECT_ROOT / "output" / "audio"
    if audio_root.is_dir():
        matches = [p for p in audio_root.rglob(name.name) if p.is_file()]
        if len(matches) == 1:
            return matches[0]
    return None


def get_transcript_path(filename: str) -> Path:
    """Get path for stored transcription JSON (sanitized, no traversal)."""
    safe_name = re.sub(r"[^\w\-.]", "_", filename)
    return TRANSCRIPT_DIR / f"{safe_name}.json"
