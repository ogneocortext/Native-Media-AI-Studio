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

import asyncio
import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from ..core.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Directory for storing transcriptions (output/transcriptions/, CWD-independent)
TRANSCRIPT_DIR = PROJECT_ROOT / "output" / "transcriptions"
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

# One-time migration for the 2026-12-25 relocation (08de279a moved
# TRANSCRIPT_DIR here from the project root): transcripts written
# before the move sit in the legacy dir, and the only reader
# (get_transcript_path) points at TRANSCRIPT_DIR, so without this
# they are orphaned. Move any legacy file that does not already exist
# at the new location -- never overwrite a newer transcript with a
# legacy one -- then drop the legacy dir once it is empty, which also
# retires the startup guard's misplaced-directory warning for it.
_LEGACY_TRANSCRIPT_DIR = PROJECT_ROOT / "transcriptions"
if _LEGACY_TRANSCRIPT_DIR.is_dir():
    try:
        for _legacy_file in _LEGACY_TRANSCRIPT_DIR.iterdir():
            if _legacy_file.is_file() and not (TRANSCRIPT_DIR / _legacy_file.name).exists():
                _legacy_file.rename(TRANSCRIPT_DIR / _legacy_file.name)
    except OSError as exc:
        logger.warning("legacy transcript migration incomplete: %s", exc)
    try:
        _LEGACY_TRANSCRIPT_DIR.rmdir()
    except OSError:
        pass  # still holds files (e.g. names already present at the new dir)

# Model size: "tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"
# "large-v3" is most accurate but needs ~6GB VRAM (fp16)
# "large-v3-turbo" is near-large quality with 4 decoder layers -- fast (~3GB fp32)
# "medium" is a good balance (~3GB VRAM)
# "small" works on most GPUs (~2GB VRAM)
DEFAULT_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "large-v3-turbo")

# Maximum time (seconds) a single transcription job may run before being
# cancelled. Whisper on a 1070 Ti takes ~30-90s for a 3-minute track.
TRANSCRIPTION_TIMEOUT_S = float(os.getenv("TRANSCRIPTION_TIMEOUT_S", "300"))

# Idle timeout (seconds) after which the Whisper model is unloaded from VRAM
# to free memory for other workloads (ComfyUI, Ollama, etc.).
MODEL_IDLE_TIMEOUT_S = float(os.getenv("MODEL_IDLE_TIMEOUT_S", "300"))

# Transcription policy version, stamped into every stored transcript
# (see transcribe_audio_async). The cache only honors a transcript
# whose stamp matches, so a pipeline change that makes earlier
# transcripts wrong invalidates them instead of serving them silently.
#   v1 (unstamped): Silero VAD filter on -- it truncated songs.
#   v2: VAD filter off (T-PLT-131).
TRANSCRIPT_POLICY_VERSION = 2

# ---------------------------------------------------------------------------
# Lazy-initialized model (loads on first use to avoid startup delay)
# ---------------------------------------------------------------------------

_model: Any = None
_model_size: str | None = None
_model_lock = threading.Lock()
_model_last_used: float | None = None  # monotonic time of last use


# ---------------------------------------------------------------------------
# In-flight transcription deduplication
# ---------------------------------------------------------------------------
#
# Multiple concurrent requests for the same filename must not launch
# duplicate GPU jobs. _inflight maps filename -> asyncio.Task so every
# caller awaits the same running transcription. Completed tasks are
# removed from the map so a later request re-runs (the stored JSON is
# the cache for already-done work).
_inflight: dict[str, asyncio.Task] = {}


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
    """Lazy-load the Whisper model.

    Thread-safe: ``transcribe_audio`` runs via ``asyncio.to_thread``, so
    multiple coroutines can call this from different threads simultaneously.
    The lock prevents duplicate model loads.
    """
    global _model, _model_size, _model_last_used
    if _model is None or _model_size != model_size:
        with _model_lock:
            _load_if_needed(model_size)
    _model_last_used = time.monotonic()
    return _model


def _load_if_needed(model_size: str) -> None:
    """Load the model if it isn't already the requested version.

    Caller must hold ``_model_lock``. Extracted into its own function to keep
    ``get_model``'s nesting depth shallow for the nesting-depth gate.
    """
    global _model, _model_size
    if _model is None or _model_size != model_size:
        _model = _load_model(model_size)
        _model_size = model_size


def _load_model(model_size: str):
    """Load the Whisper model (caller must hold _model_lock).

    Extracted into its own function to keep ``get_model``'s nesting shallow
    for the nesting-depth gate.
    """
    from faster_whisper import WhisperModel

    _register_nvidia_dll_dirs()
    device, compute_type = _whisper_device_config()

    logger.info(
        "Loading Whisper model '%s' on %s (%s)",
        model_size,
        device,
        compute_type,
    )
    return WhisperModel(model_size, device=device, compute_type=compute_type)


def unload_model() -> None:
    """Unload the Whisper model to free VRAM.

    Safe to call from any thread. After unloading, the next call to
    ``get_model`` will reload the model (paying the load cost again).
    Callers that need guaranteed GPU availability (e.g. ComfyUI renders)
    should call this when they no longer need transcription.
    """
    global _model, _model_size, _model_last_used
    with _model_lock:
        if _model is not None:
            logger.info("Unloading Whisper model to free VRAM")
            _model = None
            _model_size = None
            _model_last_used = None


def is_model_loaded() -> bool:
    """Return True if a Whisper model is currently loaded in VRAM."""
    with _model_lock:
        return _model is not None


def get_loaded_model_name() -> str | None:
    """Return the currently loaded Whisper model name, or None if none loaded.

    Used by the VRAM manager to account for Whisper's VRAM footprint when
    deciding whether to offload Ollama models.
    """
    with _model_lock:
        return _model_size


def unload_idle_model() -> None:
    """Unload the Whisper model if it has been idle longer than
    ``MODEL_IDLE_TIMEOUT_S``. Safe to call periodically (e.g. from a
    background task) without blocking.
    """
    global _model, _model_size, _model_last_used
    with _model_lock:
        if _model is None or _model_last_used is None:
            return
        if time.monotonic() - _model_last_used > MODEL_IDLE_TIMEOUT_S:
            logger.info(
                "Unloading idle Whisper model (idle %.0fs)",
                time.monotonic() - _model_last_used,
            )
            _model = None
            _model_size = None
            _model_last_used = None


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
    # faster-whisper's contract is language=None for auto-detection; it
    # raises ValueError for the string "auto" the frontend sends (and for
    # an empty string). Normalize here, in the shared implementation, so
    # every caller is fixed. Real language codes pass through untouched.
    if language is not None and language.strip().lower() in ("", "auto"):
        language = None

    model = get_model(model_size)

    segments_gen, info = model.transcribe(
        audio_path,
        language=language,
        # No VAD filter: Silero VAD is a speech detector, and on sung
        # vocals over a full mix it discards nearly the whole song
        # (measured on Outrun the Dawn, 2026-12-10: 200.2s of 209.3s
        # removed, kept audio all inside the first 24s; threshold
        # tuning recovered at most 14.6s). Whisper's own segmentation
        # transcribes the same file end to end. T-PLT-131.
        vad_filter=False,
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
            "end": round(max(end, start), 3),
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
    lines.extend(
        (f"[ti:{result.get('filename', '')}]", f"[lang:{result.get('language', 'unknown')}]", "")
    )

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


# ---------------------------------------------------------------------------
# In-flight transcription deduplication
# ---------------------------------------------------------------------------
#
# Multiple concurrent POST /transcribe requests for the same filename must
# not launch duplicate GPU jobs. _inflight maps filename -> asyncio.Task so
# every caller awaits the same running transcription. Completed tasks are
# removed from the map so a later request re-runs (the stored JSON is the
# cache for already-done work).
_inflight: dict[str, asyncio.Task] = {}


async def transcribe_audio_async(
    filename: str,
    audio_path: str,
    language: str | None = None,
    model_size: str = DEFAULT_MODEL_SIZE,
) -> dict:
    """Transcribe audio with in-flight deduplication and cache validation.

    Concurrent calls for the same filename share the same running task, so
    the GPU is never asked to transcribe the same file twice at once.

    If a valid cached transcript exists (audio mtime unchanged, policy stamp current), it is
    returned immediately without launching a new GPU job. The audio file's
    mtime is stored in the result under ``audio_mtime_ns`` so that a later
    request can detect when the source audio has changed and re-transcribe.

    Returns the transcript dict (with ``filename`` and ``audio_mtime_ns``
    keys added).
    """
    # 1. Check in-flight first - another request may already be transcribing
    if filename in _inflight:
        return await _inflight[filename]

    # 2. Check cache - if transcript exists and audio mtime matches, return it
    transcript_path = get_transcript_path(filename)
    if transcript_path.exists():
        try:
            audio_stat = Path(audio_path).stat()
            cached = json.loads(transcript_path.read_text())
            if (
                cached.get("audio_mtime_ns") == audio_stat.st_mtime_ns
                and cached.get("transcription_version") == TRANSCRIPT_POLICY_VERSION
            ):
                return cached
        except (OSError, json.JSONDecodeError, KeyError):
            pass

    # 3. Launch new transcription task
    async def _run() -> dict:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                transcribe_audio,
                audio_path,
                language,
                model_size,
            ),
            timeout=TRANSCRIPTION_TIMEOUT_S,
        )
        result["filename"] = filename
        result["transcription_version"] = TRANSCRIPT_POLICY_VERSION
        # Store audio mtime for cache invalidation on next request
        try:
            result["audio_mtime_ns"] = Path(audio_path).stat().st_mtime_ns
        except OSError:
            pass
        # Persist to disk
        try:
            transcript_path.write_text(json.dumps(result, indent=2))
        except OSError as exc:
            logger.warning(f"Failed to persist transcript for {filename}: {exc}")
        return result

    task = asyncio.create_task(_run())
    _inflight[filename] = task
    try:
        return await task
    except asyncio.CancelledError:
        # Caller cancelled (e.g. navigated away). Stop waiting but the
        # underlying Whisper thread continues until it finishes; we just
        # don't wait for the result.
        task.cancel()
        raise
    finally:
        _inflight.pop(filename, None)
