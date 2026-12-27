"""Native Media AI Studio - Main FastAPI Application"""

import asyncio
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from .adapters.registry import adapter_registry
from .api import ascii as ascii_router
from .api.image_processing import router as image_processing_router
from .api.integrations_audio import router as integrations_audio_router
from .api.integrations_comfyui import router as integrations_comfyui_router
from .api.integrations_config import router as integrations_config_router
from .api.integrations_generation import router as integrations_generation_router
from .api.integrations_misc import router as integrations_misc_router
from .api.integrations_music_video import router as integrations_music_video_router
from .api.integrations_ollama import router as integrations_ollama_router
from .api.integrations_upscale import router as integrations_upscale_router
from .api.integrations_visualizer import router as integrations_visualizer_router
from .api.integrations_vram import router as integrations_vram_router
from .api.local_models import router as local_models_router
from .api.sub_agent import router as sub_agent_router
from .api.test_analytics import router as test_analytics_router
from .api.vst import router as vst_router
from .core import logging_settings as _logging_settings
from .core import traffic_log
from .core.background_tasks import (
    _cancel_background_tasks,
    _on_job_update,
    _task_manager,
    adapter_health_loop,
    comfyui_completion_watcher,
    comfyui_output_sync_loop,
    health_broadcast_loop,
    vram_watchdog,
)
from .core.config import PROJECT_ROOT, config, tailnet_config
from .core.cors import get_all_origins, get_public_origin_regex
from .core.database import get_db, init_db
from .core.error_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
    unhandled_exception_handler,
)
from .core.event_bus import event_bus
from .core.idle_monitor import idle_monitor
from .core.log_ingest import log_analytics_ingest_loop
from .core.logging_config import setup_logging, structured_logger
from .core.metrics import MetricsMiddleware, metrics_endpoint
from .core.openapi_custom import custom_openapi
from .core.port_manager import port_manager
from .core.rate_limit import RateLimitMiddleware
from .core.request_middleware import (
    _MAX_REQUEST_SIZE_BYTES,  # noqa: F401  (re-exported for tests)
    RequestIDMiddleware,
    _content_length,  # noqa: F401  (re-exported for tests)
    request_size_limit,
)
from .core.security_headers import SecurityHeadersMiddleware
from .core.single_instance import (
    _enforce_single_instance,
    _ensure_backend_port_free,
    _get_atomic_chat_model,
    _get_ollama_last_model,
    _verify_ace_bridge_startup,
)
from .core.tracing import setup_tracing
from .diagnostics.health import health_monitor
from .diagnostics.resources import resource_monitor, resource_monitoring_loop
from .queue.manager import queue_manager
from .queue.processor import processor
from .sse.handler import sse_manager
from .websocket.endpoints import router as _websocket_router
from .websocket.endpoints import websocket_endpoint  # noqa: F401  (re-exported for tests)
from .websocket.handler import connection_manager

# Initialize logging before anything else. Logging INFRASTRUCTURE (JSON output,
# PII redaction, Sentry) comes from config/logging.json (core.logging_settings);
# the console LEVEL stays a live setting on config.log_level (settings.json).
setup_logging(
    config.log_level,
    json_logs=_logging_settings.json_logs(),
    pii_redaction=_logging_settings.pii_redaction(),
    sentry_dsn=(_logging_settings.sentry().get("dsn") or None),
    sentry_env=(_logging_settings.sentry().get("environment") or None),
)
# Apply traffic buffer size from logging.json (configure() also handles
# runtime reconfiguration if the config is edited later).
traffic_log.configure()
logger = logging.getLogger(__name__)


# Held for the process lifetime so the OS releases it on exit/crash.


# NOTE: Port cleanup is intentionally deferred to `main()` / `lifespan()`
# so importing this module does not perform network I/O or mutate system state.
# This keeps test imports and `python -c "import app.main"` side-effect free.


output_dir = Path(config.output_dir)
output_dir.mkdir(parents=True, exist_ok=True)
for subdir in ["images", "video", "audio", "previews", "logs"]:
    (output_dir / subdir).mkdir(parents=True, exist_ok=True)

storage_dir = PROJECT_ROOT / "storage"
storage_dir.mkdir(parents=True, exist_ok=True)

# Validate directory structure to prevent drift: logs, backups, transcriptions
# and scratch artifacts each have one canonical location. Warn loudly if they
# appear elsewhere so they can be consolidated before they accumulate.
_misplaced: list[str] = []
for misplaced_dir in [
    PROJECT_ROOT / "logs",
    PROJECT_ROOT / ".comfyui-backups",
    PROJECT_ROOT / "transcriptions",
    PROJECT_ROOT / "output" / "scratch",
]:
    if misplaced_dir.exists() and misplaced_dir.is_dir():
        _misplaced.append(str(misplaced_dir.relative_to(PROJECT_ROOT)))

if _misplaced:
    structured_logger.warning(
        "startup.misplaced_directories",
        message="Misplaced directories found — consolidate to canonical paths to avoid drift",
        dirs=_misplaced,
        expected={
            "logs": "output/logs/",
            ".comfyui-backups": "storage/backups/comfyui/",
            "transcriptions": "output/transcriptions/",
            "output/scratch": "docs/scratch/",
        },
    )

# Track when heavy jobs are running for adaptive health monitoring


def _verify_torch_cuda_stack() -> None:
    """Verify the PyTorch CUDA stack is Pascal-compatible before GPU work starts.

    On this workstation (GTX 1070 Ti, sm_61), only torch wheels built against
    CUDA 12.x carry sm_61 kernels. The default PyPI wheel dropped sm_61 at
    torch 2.8.0, so a bare `pip install torch` silently installs a CUDA 13.x
    build that imports fine but fails at the first GPU op with:
      "CUDA error: no kernel image is available for execution on the device"

    This check is informational: a CPU-only backend is still functional, so
    we log warnings but never raise. GPU lanes each do their own
    torch.cuda.is_available() gating and CPU fallback.
    """
    try:
        import torch

        cuda_version = None
        if hasattr(torch, "version") and hasattr(torch.version, "cuda"):
            cuda_version = torch.version.cuda

        if not torch.cuda.is_available():
            logger.warning(
                "torch CUDA not available -- GPU lanes will use CPU fallback"
            )
            return

        major, minor = torch.cuda.get_device_capability()
        if major < 6 or (major == 6 and minor < 1):
            logger.warning(
                "torch CUDA device CC %d.%d is below Pascal sm_61 -- "
                "GPU acceleration may be degraded or unavailable",
                major,
                minor,
            )

        if cuda_version and not cuda_version.startswith("12"):
            logger.warning(
                "torch CUDA runtime %s is not Pascal-safe -- "
                "expect 'no kernel image' errors on GPU ops. "
                "Pin torch==2.14.1+cu126 from the cu126 index.",
                cuda_version,
            )

        logger.info(
            "torch CUDA stack: torch=%s cuda=%s device=CC%d.%d",
            torch.__version__,
            cuda_version,
            major,
            minor,
        )
    except ImportError:
        logger.warning("PyTorch not installed -- GPU lanes will use CPU fallback")
    except Exception as e:
        logger.warning("torch CUDA stack check skipped: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Native Media AI Studio...")
    _startup_start = time.monotonic()

    def _step_done(step: str, start: float) -> None:
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        structured_logger.info(
            "startup.step.completed",
            message=f"startup step '{step}' completed in {duration_ms}ms",
            step=step,
            duration_ms=duration_ms,
        )

    # Verify the PyTorch CUDA stack is Pascal-compatible before any GPU lane
    # starts. On this workstation (GTX 1070 Ti, sm_61), only torch wheels
    # built against CUDA 12.x carry sm_61 kernels; the default PyPI wheel
    # dropped sm_61 at torch 2.8.0, so a bare `pip install torch` silently
    # installs a CUDA 13.x build that imports fine but fails at the first GPU
    # op with "CUDA error: no kernel image is available for execution on the
    # device". This check is informational: a CPU-only backend is still
    # functional, so we log warnings but never raise.
    _verify_torch_cuda_stack()

    # Single-instance guard: runs before any bind or side effects so a
    # duplicate launch (e.g. `uvicorn app.main:app` bypassing main()'s
    # sticky-port check) exits instead of serving alongside the real one.
    _step_start = time.monotonic()
    await _enforce_single_instance()
    _step_done("single_instance_guard", _step_start)

    # Initialize SQLite database
    _step_start = time.monotonic()
    try:
        init_db()
        await queue_manager.reload_from_db()
        # Composition-root wiring: VRAM accounting needs queued jobs to
        # reserve memory, but `services.vram_manager` must not import
        # `queue.manager` (that cycle is queue.manager ->
        # diagnostics.resources -> services.vram_manager -> queue.manager).
        # Injecting the provider here breaks it and keeps the wiring visible.
        from .models.job import JobStatus
        from .services.vram_manager import vram_manager

        async def _queued_jobs_for_vram():
            return await queue_manager.get_jobs_by_status(JobStatus.QUEUED)

        vram_manager.set_queue_provider(_queued_jobs_for_vram)

        # Same pattern, same reason: queue.manager used to import
        # diagnostics.resources (deferred) for the low-RAM cleanup callback,
        # closing queue.manager -> diagnostics.resources -> queue.manager.
        # Inject the provider here instead.
        queue_manager.set_ram_cleanup_provider(resource_monitor.cleanup_system_memory)

        # Same pattern, same reason: vram_manager used to import
        # `adapters.ollama` (four times, deferred) to read that adapter's
        # private `_last_model`. That closed the final import cycle:
        #   services.vram_manager -> adapters.ollama -> queue.manager
        #   -> diagnostics.resources -> services.vram_manager
        # Wiring it here keeps the adapter import at the composition root.
        from .services.vram_manager import (
            set_last_atomic_chat_model_provider,
            set_last_model_provider,
        )

        set_last_model_provider(_get_ollama_last_model)

        # Same pattern for Atomic Chat: it wraps Ollama on port 1337 and loads
        # its own model (e.g. qwen3.5) into the same 8 GB VRAM. The VRAM
        # manager needs to know which model Atomic Chat has resident so it can
        # coordinate unloading/reloading when switching backends.
        set_last_atomic_chat_model_provider(_get_atomic_chat_model)

        logger.info("Database initialized")

        # Scan ComfyUI model directories and populate local_models table
        try:
            from ..services.model_inventory import scan_comfyui_models

            scan_counts = scan_comfyui_models()
            total = sum(scan_counts.values())
            logger.info(
                "Local model scan complete: %d models across %d categories",
                total,
                len(scan_counts),
            )
        except Exception as e:
            structured_logger.warning("local_model_scan_failed", error=str(e))
    except Exception as e:
        structured_logger.error("database.initialization_failed", error=str(e))
        raise
    _step_done("database_init", _step_start)

    # Record the port layout in config/ports.json.
    # If `run()` already pre-resolved ports before uvicorn bound the socket,
    # the resolved config is already accurate. Otherwise (server started via
    # `uvicorn app.main:app`) uvicorn has already bound config.backend_port, so
    # re-running the dynamic resolution here would see the port "occupied" by
    # ourselves and could pick a different port than the one we are on.
    _step_start = time.monotonic()
    try:
        if not port_manager.get_resolved_config():
            port_config = port_manager.set_default_config()
        else:
            port_config = port_manager.get_resolved_config()
        structured_logger.info(
            "config.port_resolved",
            backend_port=port_config["backend_port"],
            sse_url=port_config.get("events_url") or port_config.get("sse_url"),
            frontend_port=port_config["frontend_port"],
        )
    except Exception as e:
        structured_logger.error("config.port_resolution_failed", error=str(e))
        raise
    _step_done("port_resolution", _step_start)

    # Subscribe to job updates -- fan-out via event bus
    async def _fanout_job_update(job):
        await event_bus.send_job_update(job)

    await queue_manager.subscribe(_fanout_job_update)
    # Tracks heavy-job status so health broadcasts speed up during renders.
    await queue_manager.subscribe(_on_job_update)

    # Start the processor
    _step_start = time.monotonic()
    try:
        await processor.start()
        logger.info("Queue processor started")
    except Exception as e:
        structured_logger.error("queue.processor_start_failed", error=str(e))
    _step_done("queue_processor", _step_start)

    # Start the stem separation worker (UVR5 hierarchical + Demucs queue)
    _step_start = time.monotonic()
    try:
        from .services.source_separation import source_separator

        await source_separator.start_worker()
        logger.info("Stem separation worker started")
    except Exception as e:
        structured_logger.warning("stem_separation.worker_start_skipped", error=str(e))
    _step_done("stem_separation_worker", _step_start)

    structured_logger.info(
        "startup.completed",
        total_duration_ms=round((time.monotonic() - _startup_start) * 1000, 2),
    )

    # Note: adapter health checks (ComfyUI, Ollama, etc.) are NOT performed
    # during lifespan. They run in a background task (adapter_health_loop)
    # started below so backend startup is not blocked when a service is
    # offline. The frontend can start services on demand via
    # POST /api/services/comfyui/start etc.
    # Verify ACE-Step bridge integrity on startup.
    _verify_ace_bridge_startup()

    # Start background tasks via supervised manager
    _task_manager.add_task(
        name="health_broadcast",
        coro_factory=health_broadcast_loop,
        restart_on_failure=True,
        restart_delay=5.0,
    )
    _task_manager.add_task(
        name="resource_monitoring",
        coro_factory=resource_monitoring_loop,
        restart_on_failure=True,
        restart_delay=5.0,
    )
    _task_manager.add_task(
        name="log_analytics_ingest",
        coro_factory=log_analytics_ingest_loop,
        restart_on_failure=True,
        restart_delay=5.0,
    )
    _task_manager.add_task(
        name="adapter_health_loop",
        coro_factory=adapter_health_loop,
        restart_on_failure=True,
        restart_delay=30.0,
    )
    _task_manager.add_task(
        name="comfyui_output_sync",
        coro_factory=comfyui_output_sync_loop,
        restart_on_failure=True,
        restart_delay=30.0,
    )
    _task_manager.add_task(
        name="comfyui_completion_watcher",
        coro_factory=comfyui_completion_watcher,
        restart_on_failure=True,
        restart_delay=5.0,
    )
    _task_manager.add_task(
        name="vram_watchdog",
        coro_factory=vram_watchdog,
        restart_on_failure=True,
        restart_delay=10.0,
    )
    await _task_manager.start_all()
    logger.info("Health broadcast background task started")
    logger.info("Resource monitoring task started (30s interval)")
    logger.info("Log analytics auto-ingest task started")

    # Start the idle monitor that auto-unloads services after 15 minutes of inactivity
    await idle_monitor.start()
    logger.info("Idle monitor started (15-minute timeout)")

    # Wire up event bus with delivery managers
    event_bus.set_managers(sse_manager=sse_manager, ws_manager=connection_manager)
    logger.info("Event bus wired with SSE and WebSocket managers")

    yield

    logger.info("Shutting down Native Media AI Studio...")

    # Cancel all background tasks
    await _cancel_background_tasks()
    logger.info("Background tasks stopped")

    # Stop the idle monitor
    await idle_monitor.stop()
    logger.info("Idle monitor stopped")

    # Release NVML handles held by the resource monitor and VRAM manager;
    # both expose shutdown() for exactly this and it was never called, so
    # repeated lifespan entries (tests, reloads) leaked the handle.
    try:
        from .services.vram_manager import vram_manager

        resource_monitor.shutdown()
        vram_manager.shutdown()
    except Exception as e:
        structured_logger.warning("gpu.nvml_shutdown_failed", error=str(e))

    # Remove the job-update fan-out subscription so a re-imported app
    # (e.g. tests that enter lifespan repeatedly) does not accumulate
    # duplicate subscribers on the queue manager.
    try:
        await queue_manager.unsubscribe(_fanout_job_update)
        await queue_manager.unsubscribe(_on_job_update)
    except Exception as e:
        structured_logger.warning("queue.fanout_unsubscribe_failed", error=str(e))

    try:
        await processor.stop()
        logger.info("Queue processor stopped")
    except Exception as e:
        structured_logger.warning("queue.processor_stop_failed", error=str(e))

    # Release the shared httpx async client
    try:
        from .core.http_client import close_async_client

        await close_async_client()
    except Exception as e:
        structured_logger.warning("http.client_close_failed", error=str(e))

    # Release the shared aiohttp sessions (ComfyUI route client)
    try:
        from .core import comfyui_client

        await comfyui_client.close_shared_session()
    except Exception as e:
        structured_logger.warning("http.aiohttp_close_failed", error=str(e))

    # Close Ollama shared session
    try:
        from .core import ollama_client

        await ollama_client.close_shared_session()
    except Exception as e:
        structured_logger.warning("ollama.client_close_failed", error=str(e))

    # Close the traffic journal file handle; traffic_log.shutdown() existed
    # for exactly this and was never called, so the handle leaked on every
    # lifespan exit (tests, reloads) and the last records could stay buffered.
    try:
        traffic_log.shutdown()
    except Exception as e:
        structured_logger.warning("traffic_log.shutdown_failed", error=str(e))

    # Close all adapter sessions (HTTP + bridge — one registry now).
    try:
        await adapter_registry.close_all()
        logger.info("Adapter sessions closed")
    except Exception as e:
        structured_logger.warning("adapter.sessions_close_failed", error=str(e))

    # Shutdown music generation services
    try:
        from .adapters.music_gen import close_shared_session, shutdown_music_gen_services

        await shutdown_music_gen_services()
        await close_shared_session()
        logger.info("Music generation services stopped")
    except Exception as e:
        structured_logger.warning("music_gen.services_stop_failed", error=str(e))

    # Checkpoint the WAL file before releasing connections so the -wal file does
    # not keep growing between restarts on a long-running home server.
    try:
        from .core.database import checkpoint_wal

        checkpointed = checkpoint_wal()
        if checkpointed is not None:
            logger.info("Checkpointed %d WAL frame(s) on shutdown", checkpointed)
    except Exception as e:
        structured_logger.warning("database.wal_checkpoint_failed", error=str(e))

    # Release pooled SQLite connections so the process does not exit holding file
    # handles. On Windows an open handle blocks the database file from being
    # replaced, which would break a later compaction or restore.
    try:
        from .core.database import close_pooled_connections

        closed = close_pooled_connections()
        if closed:
            logger.info("Closed %d pooled database connection(s)", closed)
    except Exception as e:
        structured_logger.warning("database.pooled_connections_close_failed", error=str(e))

    logger.info("Shutdown complete")


app = FastAPI(
    title="Native Media AI Studio",
    description="Local AI media generation platform for music, image, and video",
    version="1.8.0",
    lifespan=lifespan,
)

app.include_router(_websocket_router)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, request_validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)


# Opt-in tracing: set NMA_TRACING=1 to enable OpenTelemetry console exporter
setup_tracing(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(get_all_origins()),
    # Tunnel hostnames are randomized per start, so they cannot be listed in
    # allow_origins; without this regex every preflight from a sandbox VM agent
    # is rejected with 400 and no Access-Control-Allow-Origin header.
    allow_origin_regex=get_public_origin_regex(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # localtunnel/ngrok sit in front of the app, so responses pass through an
    # extra proxy. Reflect the real scheme/IP or the browser blocks them.
    expose_headers=[
        "X-Request-ID",
        "X-Response-Time",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        # Content-Disposition is required so cross-origin clients can read the
        # suggested filename on file downloads (e.g. mastered audio files).
        "Content-Disposition",
    ],
)

# Tailnet identity comes from config/local.json (machine-local, gitignored)
# so no tailnet IP/hostname is ever committed; on a fresh clone these are
# empty and only the loopback/tunnel hosts below are trusted.
_tailnet = tailnet_config()
_tailnet_ipv4 = _tailnet.get("ipv4", "")
_tailnet_hostname = _tailnet.get("hostname", "")

# TrustedHost middleware - validates the Host header to prevent HTTP Host header attacks.
# In local dev, allow localhost and 127.0.0.1.  In production, restrict to known hosts.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        "localhost",
        "127.0.0.1",
        "testserver",
        "test",
        "*.local",
        "*.loca.lt",
        "*.ngrok-free.app",
        "*.ngrok.app",
        "*.trycloudflare.com",
        # Tailnet (Tailscale serve TCP forward -> localhost) so remote
        # agents like Maya can reach the API over the private tailnet.
        *([_tailnet_ipv4] if _tailnet_ipv4 else []),
        *([_tailnet_hostname] if _tailnet_hostname else []),
    ],
)

# GZip compression for responses > 1KB (4-13% throughput improvement).
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Rate limiting - protects against DoS and abusive clients.
app.add_middleware(RateLimitMiddleware)

# Security headers - HSTS, CSP, X-Frame-Options, etc.
app.add_middleware(SecurityHeadersMiddleware)

# Prometheus RED metrics - Rate, Errors, Duration for observability.
app.add_middleware(MetricsMiddleware)
app.middleware("http")(request_size_limit)


app.add_middleware(RequestIDMiddleware)


# ---------------------------------------------------------------------------
# Uniform error envelope
# ---------------------------------------------------------------------------


from .api import (  # noqa: E402
    ai,
    animationstudio,
    assets,
    audio,
    audio_dereverb,
    audio_edit,
    audio_mastering,
    audio_remix,
    audio_stems,
    audio_vocal,
    chiptune,
    comfyui,
    data,
    database_admin,
    docs,
    gen3d,
    hardware,
    health,
    hyperframes,
    jobs,
    log_analytics,
    logs,
    lyrics,
    mcp_skills,
    mcp_validate,
    media,
    media_library,
    music_gen,
    music_prompts,
    native_open,
    notifications,
    office,
    outputs,
    pocket,
    retrieval,
    room,
    storyboards,
    threestudio,
    transcription,
    treblo_tags,
    unity_control,
    video,
    vision,
    visualizer,
    voice,
    voice_call,
    voice_live,
    voice_pocket,
    zonos,
)

app.include_router(jobs.router)
app.include_router(health.router)
app.include_router(hardware.router)
app.include_router(gen3d.router)
app.include_router(integrations_config_router, prefix="/api/integrations")
app.include_router(integrations_music_video_router, prefix="/api/integrations")
app.include_router(integrations_generation_router, prefix="/api/integrations")
app.include_router(integrations_comfyui_router, prefix="/api/integrations")
app.include_router(integrations_ollama_router, prefix="/api/integrations")
app.include_router(integrations_vram_router, prefix="/api/integrations")
app.include_router(integrations_visualizer_router, prefix="/api/integrations")
app.include_router(integrations_audio_router, prefix="/api/integrations")
app.include_router(integrations_upscale_router, prefix="/api/integrations")
app.include_router(integrations_misc_router, prefix="/api/integrations")
app.include_router(outputs.router)
app.include_router(assets.router)
app.include_router(treblo_tags.router)
app.include_router(audio.router)
# Stem routes live in their own module but share the /api/audio prefix, so the
# public paths are unchanged. Keep this next to the audio include - splitting
# audio.py only works while both routers are registered here.
app.include_router(audio_stems.router)
app.include_router(chiptune.router)
# VST plugin hosting for AI music creation
app.include_router(vst_router)
# File editing (/extract, /rename, /trim, /file) lives in its own module but
# shares the /api/audio prefix, so the public paths are unchanged. All three
# audio routers must stay registered here or the split silently drops routes.
app.include_router(audio_edit.router)
# Remixing (/api/audio/remix/*) is its own module for the same reason: a new
# audio responsibility goes in the module that matches it, not in audio.py.
# Same trap - an unregistered router loses every route silently, because
# OpenAPI is built from decorators and never runs a handler body.
app.include_router(audio_remix.router)
app.include_router(audio_remix.health_router)
# Mastering (/api/audio/master, /api/audio/master/measure/{filename}) is its
# own module for the same reason as audio_stems/audio_edit: same /api/audio
# prefix, unregistered router = silently dropped routes.
app.include_router(audio_mastering.router)
# Vocal treatment (/api/audio/vocal/treat, /api/audio/vocal/measure/{filename})
# is its own module for the same reason as audio_mastering: same /api/audio
# prefix, unregistered router = silently dropped routes.
app.include_router(audio_vocal.router)
# De-reverb (/api/audio/dereverb) is its own module for the same reason:
# same /api/audio prefix, unregistered router = silently dropped routes.
app.include_router(audio_dereverb.router)
app.include_router(transcription.router)
app.include_router(lyrics.router)
app.include_router(comfyui.router)
app.include_router(logs.router)
app.include_router(log_analytics.router)
app.include_router(data.router)
app.include_router(database_admin.router)
app.include_router(video.router)
app.include_router(voice.router)
app.include_router(voice_call.router)
app.include_router(voice_pocket.router)
app.include_router(pocket.router)
app.include_router(zonos.router)
app.include_router(voice_live.router)
app.include_router(vision.router)
app.include_router(native_open.router)
app.include_router(unity_control.router)
app.include_router(docs.router)
app.include_router(office.router)
app.include_router(room.router)
app.include_router(storyboards.router)
app.include_router(hyperframes.router)
app.include_router(media.router)
app.include_router(media_library.router)
app.include_router(music_gen.router)
app.include_router(music_prompts.router)
app.include_router(notifications.router)
app.include_router(mcp_validate.router)
app.include_router(mcp_skills.router)
app.include_router(image_processing_router)
app.include_router(sub_agent_router)
app.include_router(retrieval.router)
app.include_router(visualizer.router)
app.include_router(threestudio.router)
app.include_router(animationstudio.router)
app.include_router(ai.router)
app.include_router(ascii_router.router)
app.include_router(test_analytics_router)
app.include_router(local_models_router)


# Additional root-level routes
@app.get("/api/services/status", response_model=dict)
async def get_service_status() -> dict:
    """Get status of all adapters with error details"""
    return {
        "adapters": adapter_registry.get_status_all(),
        "adapter_details": adapter_registry.get_status_with_errors(),
        "connections": await sse_manager.connection_count(),
    }


@app.get("/api/render/health", response_model=dict)
async def get_render_health() -> dict:
    """Get system health for rendering"""
    return await health_monitor.get_system_health()


@app.get("/api/healthz", response_model=dict, tags=["Health"])
async def healthz():
    """Liveness probe - returns 200 if the process is alive.
    Does NOT check dependencies (database, adapters, etc.) so that
    load balancers can distinguish between "process is up" and "process
    is ready to serve traffic".
    """
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.get("/api/readyz", response_model=dict, tags=["Health"])
async def readyz():
    """Readiness probe - returns 200 only when all dependencies are healthy.
    Checks database connectivity and adapter health. Load balancers should
    route traffic only to instances passing this check.
    """
    checks = {}
    overall = "ok"

    # Check database connectivity
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
        overall = "degraded"

    # Check adapter health
    try:
        service_health = await adapter_registry.check_all_health()
        for name, status in service_health.items():
            checks[name] = "ok" if status else "offline"
            if not status:
                overall = "degraded"
    except Exception as e:
        checks["adapters"] = f"error: {e}"
        overall = "degraded"

    return {"status": overall, "checks": checks, "timestamp": datetime.now().isoformat()}


@app.get("/metrics", tags=["Health"])
async def metrics():
    """Prometheus metrics endpoint (Rate, Errors, Duration)."""
    return await metrics_endpoint()


app.openapi = lambda: custom_openapi(app)

# Serve render outputs unconditionally: on a clean checkout the dir may
# not exist yet at boot, and a missing mount 404s every roll/WAV the UI
# links to (the chiptune page's previews were the visible symptom).
config.output_dir.mkdir(parents=True, exist_ok=True)
# follow_symlink: producer dirs under output/ may be junctions to
# elsewhere on disk (measured 2026-12-14, T-PLT-177: every
# output/video-editor/* item the scanner lists answered 404 here,
# because StaticFiles refuses paths whose real location escapes the
# served directory). The scanner already lists those files as library
# items, so serving them is the consistent half; a junction the owner
# placed inside output/ is library content by construction.
app.mount(
    "/output",
    StaticFiles(directory=str(config.output_dir), follow_symlink=True),
    name="output",
)


@app.get("/", response_model=dict)
async def root():
    return {
        "name": "Native Media AI Studio",
        "version": app.version,
        "description": "Local AI media generation platform",
        "endpoints": {
            "docs": "/docs",
            "health": "/api/health",
            "hardware": "/api/hardware",
            "jobs": "/api/jobs",
            "integrations": "/api/integrations",
        },
    }


async def main():
    """Run the FastAPI application with resolved ports"""
    # Resolve ports BEFORE uvicorn binds so that:
    #   1. ports.json is accurate before the frontend starts, and
    #   2. the dynamic port resolution never sees the port we are about to bind
    #      as "occupied by a stale process".
    try:
        resolved_config = await port_manager.resolve_all_ports()
        port = resolved_config["backend_port"]
        structured_logger.info("backend.port_resolved", port=port)
    except Exception as e:
        structured_logger.warning(
            "backend.port_pre_resolution_failed",
            default_port=config.backend_port,
            error=str(e),
        )
        port = config.backend_port

    # If our resolved port is already occupied by our own service, exit
    # instead of binding a second instance. This is the "sticky port"
    # guard that prevents duplicate backends when an agent re-invokes the
    # server while it is already running.
    if await port_manager.is_service_running("backend", port):
        logger.info("Backend already running on port %d; skipping duplicate bind.", port)
        return

    # If we fell back to an alternate port (e.g. 8000 -> 8001) while the
    # canonical backend is healthy, exit too. Without this, two launchers
    # racing at boot each bind their own port and both stay up (observed
    # 2026-09-20: healthy instances on :8000 AND :8001). A zombie on the
    # canonical port still allows fallback: is_service_running only
    # returns True for a *responding* backend.
    canonical_port = config.backend_port
    if port != canonical_port and await port_manager.is_service_running("backend", canonical_port):
        logger.info(
            "Healthy backend already serving canonical port %d; "
            "refusing fallback duplicate on port %d.",
            canonical_port,
            port,
        )
        return

    # If the port is occupied by a stale/non-responding process, try to
    # free it before uvicorn attempts the bind. If cleanup fails, the port
    # manager will fall back to an alternate port instead of raising.
    await _ensure_backend_port_free(port)

    uvicorn_config = uvicorn.Config(
        app,
        host=config.backend_host,
        port=port,
        log_level=config.log_level.lower(),
        ws="websockets",
        timeout_keep_alive=30,
    )
    server = uvicorn.Server(uvicorn_config)
    await server.serve()


def run():
    asyncio.run(main())


if __name__ == "__main__":
    run()
