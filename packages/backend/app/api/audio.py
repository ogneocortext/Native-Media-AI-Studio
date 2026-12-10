"""
Audio upload and analysis API routes.

Handles file uploads for music video creation and audio analysis.

T-PLT-120 split: this module is now the composition root. Shared state
(cache, JSON index, upload storage) lives in audio_state.py; endpoints
live in audio_library.py (list/search/dedup/cleanup), audio_upload.py
(upload), audio_analysis_routes.py (analyze/beat-map/CUDA/spectral/
ensure) and audio_analyze_all.py (batch analyze-all + agent profile).
This module builds the /api/audio router, includes the sub-routers in
the original groups, and re-exports the names other code (and tests)
import from app.api.audio. Per D15 the sibling modules audio_stems.py,
audio_edit.py, audio_mastering.py, audio_remix.py and the no-route
audio_analysis.py keep their own responsibilities.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from ..core.nsfw import hidden_paths, path_is_flagged
from ..services.analysis_resolver import (
    hash_prefix,
    resolve_analysis,
    resolve_by_job_id,
    scan_analysis_dir_cached,
)
from .audio_analysis import ANALYSIS_SCHEMA_VERSION
from .audio_analysis_routes import router as _analysis_router
from .audio_common import AUDIO_DIR
from .audio_library import CleanupRequest, cleanup_audio_files, list_uploaded_audio
from .audio_library import router as _library_router
from .audio_state import (
    _INCOMING_PREFIX_RES,
    ANALYSIS_DIR,
    ANALYSIS_INDEX,
    MAX_FILE_SIZE,
    SPECTRAL_CACHE_DIR,
    AudioAnalysisResponse,
    AudioAnalysisResult,
    AudioSearchRequest,
    AudioUploadResponse,
    DedupScanRequest,
    EnsureAnalysisRequest,
    _analysis_cache,
    _analysis_candidates,
    _analysis_is_stale,
    _analyze_all_job_get,
    _analyze_all_job_set,
    _analyze_all_jobs,
    _analyze_all_jobs_lock,
    _cache_delete,
    _cache_delete_by_content_id,
    _cache_get,
    _cache_max_size,
    _cache_set,
    _clean_incoming_name,
    _find_by_content_id,
    _resolve_stored_audio_path,
    _schema_of,
    _sha256_file,
    _stamp_analysis,
    _store_track,
    _store_upload,
    _store_video_as_audio,
    _validate_upload_extension,
)
from .audio_upload import router as _upload_router

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audio", tags=["Audio"])
router.include_router(_library_router)
router.include_router(_upload_router)
router.include_router(_analysis_router)

__all__ = [
    "ANALYSIS_DIR",
    "ANALYSIS_INDEX",
    "AUDIO_DIR",
    "MAX_FILE_SIZE",
    "SPECTRAL_CACHE_DIR",
    "AudioAnalysisResponse",
    "AudioAnalysisResult",
    "AudioSearchRequest",
    "AudioUploadResponse",
    "ANALYSIS_SCHEMA_VERSION",
    "CleanupRequest",
    "cleanup_audio_files",
    "DedupScanRequest",
    "EnsureAnalysisRequest",
    "hash_prefix",
    "hidden_paths",
    "list_uploaded_audio",
    "path_is_flagged",
    "resolve_analysis",
    "resolve_by_job_id",
    "router",
    "scan_analysis_dir_cached",
    "_INCOMING_PREFIX_RES",
    "_analysis_cache",
    "_analysis_candidates",
    "_analysis_is_stale",
    "_analyze_all_job_get",
    "_analyze_all_job_set",
    "_analyze_all_jobs",
    "_analyze_all_jobs_lock",
    "_cache_delete",
    "_cache_delete_by_content_id",
    "_cache_get",
    "_cache_max_size",
    "_cache_set",
    "_clean_incoming_name",
    "_find_by_content_id",
    "_resolve_stored_audio_path",
    "_schema_of",
    "_sha256_file",
    "_stamp_analysis",
    "_store_track",
    "_store_upload",
    "_store_video_as_audio",
    "_validate_upload_extension",
]
