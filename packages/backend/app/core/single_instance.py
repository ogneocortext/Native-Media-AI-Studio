"""
Single-instance guard + backend port management.

Extracted from main.py (T-PLT-120): zombie-port reaping, backend
port-freedom check, ACE-bridge startup verification and the named-
mutex single-instance enforcement. main.py's lifespan calls
_enforce_single_instance from here.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import sys
import time

from ..adapters.registry import adapter_registry
from ..core.config import config
from ..core.logging_config import structured_logger
from ..core.port_manager import port_manager
from ..core.urls import atomic_chat_url

logger = logging.getLogger(__name__)


def _is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Quick pre-flight check to warn if the target port is already occupied."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            return sock.connect_ex((host, port)) == 0
    except Exception:
        return False


async def _wait_for_port_free(port: int, host: str = "127.0.0.1", timeout: float = 5.0) -> bool:
    """Poll until the port is no longer accepting connections."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _is_port_in_use(port, host):
            return True
        await asyncio.sleep(0.25)
    return not _is_port_in_use(port, host)


def _release_zombie_port(port: int, host: str = "127.0.0.1") -> bool:
    """Last-resort attempt to clear a kernel zombie listener on Windows.

    Tries a temporary SO_REUSEADDR bind/close cycle. This does NOT move the
    backend to a different port; it only attempts to nudge the TCP stack to
    release the orphaned listener.
    """
    try:
        temp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        temp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        temp_sock.bind((host, port))
        temp_sock.listen(1)
        temp_sock.close()
        return True
    except Exception as exc:
        logger.warning("Zombie port release failed on %s:%d - %s", host, port, exc)
        return False


def _get_atomic_chat_model() -> str | None:
    """Query Atomic Chat's /v1/models to learn which model it has resident.

    Atomic Chat wraps Ollama on port 1337 and loads its own model into the
    same 8 GB VRAM. This function is a module-level helper so it can be
    called from lifespan() without adding nesting depth inside the try block.
    Returns None if Atomic Chat is unreachable or has no models registered.
    """
    import urllib.request

    try:
        headers = {}
        api_key = os.getenv("ATOMIC_CHAT_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(atomic_chat_url("/v1/models"), headers=headers)
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read())
        models = data.get("data", [])
        if models:
            return models[0].get("id")
    except Exception:
        pass
    return None


def _get_ollama_last_model() -> str | None:
    """Return the last Ollama model loaded by the Ollama adapter.

    Module-level helper so lifespan() stays flat (no nested function with an
    inner try/if inside the database init try block). Returns None if the
    Ollama adapter is not registered or has no last model recorded.
    """
    try:
        adapter = adapter_registry.get_adapter("ollama")
        if adapter is None:
            return None
        return getattr(adapter, "_last_model", None)
    except Exception:
        return None


def _verify_ace_bridge_startup() -> None:
    """Verify ACE-Step bridge integrity on startup.

    Module-level helper so lifespan() stays flat (no extra nesting).
    A bridge issue is logged but never blocks startup -- the app keeps
    running with whatever ACE-Step is currently installed.
    """
    try:
        from ..services.ace_bridge import ace_bridge

        integrity = ace_bridge.verify_bridge_integrity()
        if integrity["valid"]:
            logger.info(
                "ACE-Step bridge verified: v%s model=%s api=%s",
                integrity["tracked_version"],
                integrity["tracked_model_id"],
                integrity["api_compatibility"],
            )
        else:
            for issue in integrity["issues"]:
                structured_logger.warning("ace_step.bridge_issue", issue=issue)
        if integrity["warnings"]:
            for warning in integrity["warnings"]:
                structured_logger.info("ace_step.bridge_warning", warning=warning)
        if integrity["provider_update_detected"]:
            logger.warning(
                "ACE-Step provider update detected -- review config/ace-step/bridge.json"
            )
    except Exception as e:
        structured_logger.warning("ace_step.bridge_verification_skipped", error=str(e))


async def _ensure_backend_port_free(port: int) -> None:
    """If ``port`` is occupied but our backend is not responding there,
    attempt to free it before uvicorn tries to bind.

    This avoids silently drifting to another port and prevents the
    classic Windows stale-socket bind failure.
    """
    if not _is_port_in_use(port):
        return

    # Check if our backend is already serving on this port.
    if await port_manager.is_service_running("backend", port):
        logger.info("Backend already running on port %d; no cleanup needed", port)
        return

    logger.warning(
        "Port %d is occupied but backend is not responding; attempting cleanup before bind", port
    )
    port_manager.cleanup_orphaned_processes(port)
    freed = await _wait_for_port_free(port, timeout=5.0)
    if not freed:
        logger.warning(
            "Normal cleanup did not free backend port %d; attempting zombie release", port
        )
        if _release_zombie_port(port):
            freed = await _wait_for_port_free(port, timeout=5.0)

    if not freed:
        logger.error(
            "Failed to free backend port %d after cleanup. Falling back to alternate port.", port
        )
    else:
        logger.info("Backend port %d is now free", port)


_single_instance_mutex = None


def _acquire_single_instance_mutex(port: int) -> bool:
    """Take the per-port named mutex that serializes backend instances.

    ``main()``'s sticky-port guard only runs on the ``python -m app.main``
    path; ``python -m uvicorn app.main:app`` (what the watchfiles
    launchers run) bypasses it, and Windows ``SO_REUSEADDR`` lets two
    processes bind :8004 at once — requests then split across instances
    with divergent adapter state (observed 2026-11-25: duplicate backend
    stacks -> music-gen 503s). A named mutex is atomic, so it also catches
    two instances launched at the same instant, which a port probe cannot.

    Returns True when this process owns the mutex, False when another
    live backend already does. Non-Windows falls through to the HTTP
    probe in ``_enforce_single_instance``.
    """
    global _single_instance_mutex
    if sys.platform != "win32":
        return True
    import ctypes

    kernel32 = ctypes.windll.kernel32
    # Keep the handle referenced for the process lifetime; the OS releases
    # it automatically on exit or crash, so there is no stale-lock state.
    initial_owner = False  # we only need the named token, not ownership
    handle = kernel32.CreateMutexW(None, initial_owner, f"Global\\NMA-Backend-{port}")
    if not handle:
        return True  # cannot determine -- do not block startup
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _single_instance_mutex = handle
    return True


async def _enforce_single_instance() -> None:
    """Refuse to serve when another backend already owns our port.

    Uvicorn runs ``lifespan`` before binding sockets, so a positive
    ``is_service_running`` probe here can only mean *another* instance is
    already serving. The named mutex catches simultaneous launches; the
    probe additionally catches legacy instances started before the mutex
    existed. A short grace period covers the watchfiles restart race
    (old worker still draining while its replacement starts).

    Skipped under pytest (TestClient enters this lifespan in-process while
    a dev backend may legitimately hold the port) and via
    ``NMA_SINGLE_INSTANCE=0``.
    """
    if os.environ.get("NMA_SINGLE_INSTANCE") == "0" or "pytest" in sys.modules:
        return

    port_config = port_manager.get_resolved_config()
    port = (port_config or {}).get("backend_port") or config.backend_port

    if not _acquire_single_instance_mutex(port):
        logger.critical(
            "Another backend instance already holds the single-instance "
            "lock for port %d; refusing to start a duplicate "
            "(override with NMA_SINGLE_INSTANCE=0).",
            port,
        )
        raise SystemExit(1)

    # Wait out the restart race: if the incumbent disappears within the
    # grace window this process is the legitimate replacement.
    import time as _time

    deadline = _time.monotonic() + 10.0
    while await port_manager.is_service_running("backend", port):
        if _time.monotonic() >= deadline:
            logger.critical(
                "A backend is already serving port %d and did not release "
                "within the grace period; refusing to start a duplicate "
                "(override with NMA_SINGLE_INSTANCE=0).",
                port,
            )
            raise SystemExit(1)
        await asyncio.sleep(0.5)
