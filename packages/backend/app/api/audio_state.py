"""
Audio API shared state: upload storage, analysis cache/index, request models.

Extracted from audio.py (T-PLT-120). audio.py re-exports these
names; modules that patch AUDIO_DIR/MAX_FILE_SIZE patch here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from pydantic import BaseModel

from ..core.config import PROJECT_ROOT
from ..services.analysis_resolver import (
    scan_analysis_dir_cached,
)
from ..services.video_import import (
    VIDEO_EXTENSIONS,
    ExtractionResult,
    extract_audio,
    target_stem,
)

# Analysis helpers (result builder, curve maths, visualization suggestions,
# section labelling) moved to app/api/audio_analysis.py. No routes moved - those
# stay here - so this module keeps the endpoints and imports the pure functions
# they call. The list is exactly what is referenced, verified by an AST pass.
from .audio_analysis import (  # noqa: E402
    ANALYSIS_SCHEMA_VERSION,
)

# Shared audio path/extension constants (single source of truth; also used by
# audio_stems.py and audio_edit.py under the same /api/audio prefix).
from .audio_common import (  # noqa: E402
    ALLOWED_EXTENSIONS,
    AUDIO_DIR,
    VIDEO_EXTRACTED_AUDIO_DIR,
)

logger = logging.getLogger(__name__)


# File size limit for uploads — audio.py-specific (not shared with stems/edit).
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500 MB

# Audio analysis directory is audio.py-specific (not shared with stems/edit).
ANALYSIS_DIR = PROJECT_ROOT / "output" / "audio_analysis"
ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
ANALYSIS_INDEX = ANALYSIS_DIR / "index.json"
# Disk cache for /spectral-timeline: the endpoint decodes the whole file and
# runs a full-track STFT per request, and the result is deterministic per
# (file content, fps, sr, hop_length, n_fft) — a perfect cache candidate.
SPECTRAL_CACHE_DIR = PROJECT_ROOT / "output" / "cache" / "spectral_timeline"
SPECTRAL_CACHE_DIR.mkdir(parents=True, exist_ok=True)


# Machine-generated prefixes that can already sit on an incoming filename:
# the `<sha256[:8]>_` content hash this module writes, and bare uuid4 names
# left by older paths. Stripping them before composing `<id>_<name>` keeps
# re-uploads of re-encoded files from stacking prefixes.
# Order matters: the uuid pattern must run before the bare 8-hex rule,
# which would otherwise eat just the first uuid segment (`796d0367-`).
_INCOMING_PREFIX_RES = (
    re.compile(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}[-_.]?",
        re.IGNORECASE,
    ),
    re.compile(r"^[0-9a-f]{8}[-_]", re.IGNORECASE),
)


def _clean_incoming_name(filename: str) -> str:
    """Return `filename` without leading machine-generated prefixes.

    Applied to the human-readable part only (stem), repeatedly, so stacked
    prefixes like `32129cfa_03c5fbfd_Song.mp3` collapse to `Song.mp3`.
    Falls back to `track` when nothing human-readable remains.
    """
    path = Path(filename)
    stem, suffix = path.stem, path.suffix
    changed = True
    while changed:
        changed = False
        for rx in _INCOMING_PREFIX_RES:
            new_stem = rx.sub("", stem, count=1)
            if new_stem != stem:
                stem, changed = new_stem, True
    stem = stem.lstrip("-_. ")
    if not stem:
        stem = "track"
    return stem + suffix


def _find_by_content_id(audio_dir: Path, content_id: str) -> Path | None:
    """Return an already-stored *audio* file whose name carries `content_id`, if any.

    Only audio extensions are considered so a `.json` analysis sidecar (which
    sorts before the `.m4a`/`.mp3` audio file) is never mistaken for the track
    and returned as the stored audio filename. Sorted so the answer does not
    depend on directory iteration order when a duplicate pair somehow exists.
    """
    if not audio_dir.exists():
        return None
    prefix = f"{content_id}_"
    matches = sorted(
        p
        for p in audio_dir.iterdir()
        if p.is_file()
        and p.name.startswith(prefix)
        and p.suffix.lower() in ALLOWED_EXTENSIONS
    )
    return matches[0] if matches else None


async def _store_upload(file: UploadFile) -> str:
    """Stream an upload to AUDIO_DIR and return the filename it is stored under.

    The id is sha256(content)[:8], not a random uuid. A random id meant every
    upload of the same track produced a different filename, a different
    database row and a different index entry - and because each request then
    arrived under a new name, the analysis cache could never hit. A content hash
    makes the identity stable, so the same audio always resolves to the same
    file and the same cached analysis.

    Writes to a temporary name first and renames on success, so a failed or
    oversized upload never leaves a half-written file under a real name.

    Returns the stored *filename*, not the bare id, because re-uploading a file
    that is already prefixed (`32129cfa_03c5fbfd_Song.mp3`) computes the same
    content id as `03c5fbfd_Song.mp3` and must reuse that existing name. Callers
    used to rebuild the name from `id + original filename`, which would have
    pointed at a file this function decided not to write.
    """

    digest = hashlib.sha256()
    size = 0
    # Write to the system temp dir, not inside AUDIO_DIR: a crashed upload
    # leaves an orphan .upload in output/audio/ otherwise, and system temp
    # is cleaned by the OS on reboot. audio_stems.py already uses this same
    # pattern for its uploads.
    tmp_path = Path(tempfile.gettempdir()) / (uuid.uuid4().hex + ".upload")
    try:
        with open(tmp_path, "wb") as buffer:
            while chunk := await file.read(8192):
                size += len(chunk)
                if size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size: {MAX_FILE_SIZE // (1024 * 1024)} MB",
                    )
                digest.update(chunk)
                buffer.write(chunk)
    except HTTPException:
        tmp_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}") from e

    unique_id = digest.hexdigest()[:8]

    # The audio is already on disk under some name. Writing `{unique_id}_` +
    # the incoming filename again would append a second content-hash prefix to
    # an already-prefixed name (`32129cfa_03c5fbfd_Song.mp3`), which is how one
    # track ended up with eleven filenames and a matching pile of analyses.
    # Reuse the existing file and drop the temp copy.
    existing = _find_by_content_id(AUDIO_DIR, unique_id)
    if existing is not None:
        tmp_path.unlink(missing_ok=True)
        logger.info(f"Upload of '{existing.name}' deduplicated by content id {unique_id}")
        return existing.name

    final_path = AUDIO_DIR / f"{unique_id}_{_clean_incoming_name(file.filename or 'track')}"
    try:
        tmp_path.replace(final_path)  # atomic within the same volume
    except OSError:
        # Cross-volume move (e.g. system temp on C:, repo on D:) -- fall back
        # to copy + delete. Not atomic, but the unique temp name means a crash
        # still leaves nothing under a real filename.
        shutil.move(str(tmp_path), str(final_path))
    return final_path.name


def _schema_of(path: Path) -> int | None:
    """Read just the `schema_version` out of an analysis file.

    Shared by every lookup in this module so the staleness rule is applied the
    same way everywhere. A file that cannot be read is treated as unstamped,
    which is the safe direction: it is rejected and re-analyzed rather than
    served.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            parsed = json.load(fh)
    except (OSError, ValueError):
        return None
    return parsed.get("schema_version") if isinstance(parsed, dict) else None


def _analysis_candidates() -> list:
    """Snapshot the analysis directory, with schema versions memoized."""
    return scan_analysis_dir_cached(ANALYSIS_DIR, _schema_of)


def _analysis_is_stale(data: dict | None) -> bool:
    """Return True when a cached analysis predates the current schema.

    A missing stamp counts as stale: those entries predate versioning entirely,
    so there is no version to compare and assuming they are current is what let
    incomplete results persist.
    """
    if not isinstance(data, dict):
        return True
    try:
        return int(data.get("schema_version", 0)) < ANALYSIS_SCHEMA_VERSION
    except (TypeError, ValueError):
        return True


def _stamp_analysis(data: dict) -> dict:
    """Record the current schema version on an analysis before it is stored."""
    if isinstance(data, dict):
        data["schema_version"] = ANALYSIS_SCHEMA_VERSION
    return data


# In-memory cache for analysis data (avoids DB hits on every frontend poll).
# Keys are ``filename:backend`` so different analysis backends do not clobber
# each other's results.
_analysis_cache: dict[str, dict] = {}
_cache_max_size = 200  # Max files to cache in memory


def _cache_set(filename: str, value: dict, backend: str = "") -> None:
    """Store value in cache, evicting oldest entry if over limit.

    Re-setting an existing key refreshes its position (true LRU) — plain
    dict assignment kept the original insertion slot, so hot entries could
    be evicted while colder ones survived.
    """
    key = f"{filename}:{backend}"
    if key in _analysis_cache:
        _analysis_cache.pop(key)
    elif len(_analysis_cache) >= _cache_max_size:
        _analysis_cache.pop(next(iter(_analysis_cache)), None)
    _analysis_cache[key] = value


def _cache_get(filename: str, backend: str = "") -> dict | None:
    """Get cached value by filename (+ optional backend)."""
    return _analysis_cache.get(f"{filename}:{backend}")


def _cache_delete(filename: str, backend: str = "") -> None:
    """Remove a cached value.

    Used to evict an entry that is stale by schema version, so it stops being
    served and does not get re-checked on every request.
    """
    _analysis_cache.pop(f"{filename}:{backend}", None)


def _cache_delete_by_content_id(content_id: str) -> None:
    """Remove every cached entry for the file stored under `content_id`.

    Stored filenames are ``{content_id}_{original name}`` and cache keys are
    ``{stored filename}:{backend}``, so no single ``_cache_delete`` call can
    evict a file's entries -- the cleanup path tried exactly that with the
    bare content id and popped a key that never exists, leaving deleted
    analyses servable until they aged out of the cache. Match the
    stored-name prefix across all backends instead; this also covers
    orphans, whose audio file (and exact stored name) is already gone.
    """
    prefix = f"{content_id}_"
    for key in list(_analysis_cache):
        filename = key.split(":", 1)[0]
        if filename == content_id or filename.startswith(prefix):
            _analysis_cache.pop(key, None)


# ---------------------------------------------------------------------------
# Analyze-all job store (in-memory, per-process).
# analyze-all is long-running (70+ files), so it returns a job_id immediately
# and processes in the background, broadcasting progress via SSE so the
# frontend can show real-time progress instead of staring at a hanging request.
# ---------------------------------------------------------------------------
_analyze_all_jobs: dict[str, dict[str, Any]] = {}
_analyze_all_jobs_lock = asyncio.Lock()


async def _analyze_all_job_set(job_id: str, **fields):
    async with _analyze_all_jobs_lock:
        job = _analyze_all_jobs.get(job_id)
        if job is None:
            job = {}
            _analyze_all_jobs[job_id] = job
        job.update(fields)


async def _analyze_all_job_get(job_id: str) -> dict[str, Any] | None:
    async with _analyze_all_jobs_lock:
        return dict(_analyze_all_jobs.get(job_id, {}))


class AudioUploadResponse(BaseModel):
    """Response model for audio upload"""

    success: bool
    filename: str
    stored_path: str
    size_bytes: int
    message: str
    # Set when the upload arrived as video and was converted to .m4a. The
    # frontend uses this to tell the user a conversion happened rather than
    # reporting a plain upload.
    converted: bool = False
    #: The video filename the user actually dropped, for the message.
    source_filename: str | None = None
    #: True when the audio was remuxed with `-c:a copy` (bit-identical).
    lossless: bool = False
    #: True when an existing library file with the same content was reused
    #: instead of writing a new copy.
    deduplicated: bool = False
    #: Output-relative path (e.g. "audio/video-extracted/x.m4a") for serving.
    relative_path: str = ""


class AudioAnalysisResponse(BaseModel):
    """Response model for audio analysis request"""

    job_id: str
    status: str
    message: str


class AudioAnalysisResult(BaseModel):
    """Response model for completed audio analysis -- now energy-aware (2026)"""

    tempo_bpm: float
    duration_seconds: float
    beat_count: int
    sections: list[dict]
    beat_times: list[float] = []
    onset_times: list[float] = []
    energy_curve: list[float] = []  # normalized 0-1, 60-100 points for viz
    confidence: float = 0.0
    amplitude_envelope: list[float] = []
    # Key detection. These were missing from the model, so a fresh analysis
    # dropped them on the way out and every stored result predated the
    # chroma->hue work. The frontend mapper reads key_confidence_r (raw r) to
    # decide between a direct hue, a runner-up blend, and the neutral fallback;
    # key_confidence is the clamped display value.
    # See docs/architecture/chroma-hue-mapping.md.
    estimated_key: str | None = None
    key_confidence: float | None = None
    key_confidence_r: float | None = None
    key_runner_up: str | None = None
    key_runner_up_r: float | None = None
    # Tier 2 chroma (chroma-hue-mapping.md): per-0.5s dominant pitch class +
    # confidence, emitted by analyze.py / audio_agent_profile.py. Optional —
    # analyses stored before it existed simply lack the key.
    chroma_frames: dict | None = None
    stored_path: str | None = None
    # Output-relative path (e.g. "audio/track.wav") — the only safe input for
    # /api/audio/file/*. Undeclared until now, so fresh /analyze responses
    # dropped it under extra="ignore" and the frontend fell back to the
    # absolute stored_path, which that route cannot serve.
    relative_path: str | None = None
    job_id: str | None = None
    beats_truncated: bool = False  # True when beat_times hit the response cap
    downbeat_times: list[float] = []
    # Aggregate spectral summary + per-frame spectral curves emitted by the
    # analyzer. Same extra="ignore" trap as relative_path: undeclared fields
    # were stripped from fresh /analyze responses but present on cached
    # by-filename reads, so the UI showed different data depending on path.
    spectral: dict | None = None
    spectral_centroid: list[float] = []
    spectral_rolloff: list[float] = []
    spectral_bandwidth: list[float] = []
    zero_crossing_rate: list[float] = []
    # Analyzer provenance block (backend name, sonara loudness/dynamics, etc.)
    metadata: dict | None = None
    # Timing contract (shared with frontend + Remotion + AI agents)
    timing_contract: dict | None = None
    # Suggested visualization parameters for AI/agent-driven presets
    suggested_visualization: str | None = None
    suggested_visualization_confidence: float | None = None
    suggested_visualization_candidates: list[dict] | None = None
    suggested_kinetic_preset: str | None = None
    suggested_kinetic_preset_confidence: float | None = None
    suggested_theme_seed: str | None = None
    suggested_theme_seed_confidence: float | None = None
    # Schema version of this payload. Absent on results stored before stamping
    # existed, which is what makes them detectable as stale.
    schema_version: int = 0
    # "GPU" when the spectral pass ran on CUDA, "CPU" otherwise. Declared here
    # because the model sets extra="ignore": with it undeclared the field was
    # silently dropped on the way out, so a successful GPU run reported no
    # computed_on at all and looked exactly like a CPU fallback.
    computed_on: str | None = None

    model_config = {"extra": "ignore"}


class EnsureAnalysisRequest(BaseModel):
    """Request model for ensuring cached analysis exists for an audio file."""

    filename: str
    backend: str = "sonara"


class AudioSearchRequest(BaseModel):
    """Filters for searching the audio library by analysis fields.

    All filters are optional and combined with AND. Tempo/energy/sections
    read from the stored analysis JSON; `key` matches the detected key
    (e.g. "E major", "A minor") case-insensitively.
    """

    min_tempo: float | None = None
    max_tempo: float | None = None
    min_energy: float | None = None
    max_energy: float | None = None
    min_sections: int | None = None
    max_sections: int | None = None
    key: str | None = None
    limit: int = 100


class DedupScanRequest(BaseModel):
    """Options for the library duplicate scan.

    ``apply`` persists ``duplicate_of`` marks; without it the endpoint is a
    read-only report so agents can review groups before changing rows.
    """

    apply: bool = False


def _sha256_file(path: Path) -> str:
    """Streamed sha256 of a file; run via asyncio.to_thread (can be GBs)."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_stored_audio_path(stored_path: str, filename: str) -> Path | None:
    """Resolve a row's stored_path to an existing file.

    stored_path is usually absolute; fall back to the audio dir for rows
    written with relative or stale paths.
    """
    candidates = []
    if stored_path:
        p = Path(stored_path)
        candidates.append(p if p.is_absolute() else AUDIO_DIR / p)
    candidates.extend([AUDIO_DIR / filename, AUDIO_DIR / stored_path])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


async def _store_video_as_audio(file: UploadFile) -> tuple[str, ExtractionResult, bool]:
    """Convert an uploaded video to .m4a and store it in the library.

    Returns `(stored_filename, extraction_result, deduplicated)`.

    The video is streamed to a temp file outside the library so a failed
    conversion can never leave a `.mp4` (which the library ignores) or a
    truncated `.m4a` behind. The result is then content-addressed like any other
    upload, so re-dropping the same video reuses the existing track.
    """
    tmp_dir = AUDIO_DIR.parent / "_import_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    src = tmp_dir / f"{uuid.uuid4().hex}{Path(file.filename).suffix.lower()}"
    # Declared before the try: the finally block references it, and an early
    # raise (413/400) would otherwise leave the name unbound.
    converted: Path | None = None

    try:
        digest = hashlib.sha256()
        total = 0
        with open(src, "wb") as out:
            while chunk := await file.read(1 << 20):
                total += len(chunk)
                if total > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size: {MAX_FILE_SIZE // (1024 * 1024)} MB",
                    )
                digest.update(chunk)
                out.write(chunk)

        if total == 0:
            raise HTTPException(status_code=400, detail="File is empty")

        stem = target_stem(_clean_incoming_name(file.filename or "track"))
        converted = tmp_dir / f"{digest.hexdigest()[:8]}_{stem}.m4a"
        result = extract_audio(src, converted)

        if not result.ok:
            raise HTTPException(
                status_code=503,
                detail=f"Could not extract audio from '{file.filename}': {result.detail}",
            )

        # Content-address the result, then reuse an identical existing track
        # rather than writing a second copy of the same audio.
        audio_id = hashlib.sha256(converted.read_bytes()).hexdigest()[:8]
        existing = _find_by_content_id(VIDEO_EXTRACTED_AUDIO_DIR, audio_id)
        if existing is not None:
            deduped = True
        else:
            final_path = VIDEO_EXTRACTED_AUDIO_DIR / f"{audio_id}_{stem}.m4a"
            converted.replace(final_path)
            deduped = False

        return existing.name if existing is not None else final_path.name, result, deduped
    finally:
        src.unlink(missing_ok=True)
        if converted is not None:
            converted.unlink(missing_ok=True)
        # Remove the temp directory itself so a conversion leaves no empty
        # _import_tmp dir behind in output/. The directory may still hold
        # files if something went wrong mid-conversion; ignore errors on
        # removal so a leftover file never masks the real result.
        try:
            tmp_dir.rmdir()
        except OSError:
            pass


async def _store_track(file: UploadFile) -> tuple[str, bool, ExtractionResult | None, bool]:
    """Store an audio *or* video upload in the library.

    Returns `(stored_filename, converted, extraction_result, deduplicated)`.
    Shared by /upload, /analyze and /analyze-cuda so a dropped .mp4 works on
    every path -- previously only /upload learned about video, so the analysis
    routes still answered 400 for the same file.
    """
    ext = Path(file.filename or "").suffix.lower()
    _validate_upload_extension(ext)
    if ext in VIDEO_EXTENSIONS:
        name, result, deduped = await _store_video_as_audio(file)
        return name, True, result, deduped
    return await _store_upload(file), False, None, False


def _validate_upload_extension(ext: str) -> None:
    if ext in VIDEO_EXTENSIONS or ext in ALLOWED_EXTENSIONS:
        return
    raise HTTPException(
        status_code=400,
        detail=(
            f"Invalid file type. Allowed audio: "
            f"{', '.join(sorted(ALLOWED_EXTENSIONS))}; "
            f"video (converted to M4A): {', '.join(sorted(VIDEO_EXTENSIONS))}"
        ),
    )
