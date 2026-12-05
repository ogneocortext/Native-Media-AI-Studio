"""
Dynamic port manager - handles port discovery and assignment.
Avoids conflicts with other running services.
Implements the dynamic port resolution system per Guidelines.md section 4.1.
"""

import asyncio
import json
import logging
import os
import socket
import subprocess
import sys
import urllib.request
from typing import TYPE_CHECKING, Any

import httpx

from .config import PROJECT_ROOT, config
from .urls import (
    backend_events_url,
    backend_url,
    backend_ws_url,
    go_dashboard_url,
    go_gateway_url,
    go_gpu_url,
    go_mcp_url,
    go_media_url,
    go_ports_url,
    go_watcher_url,
    go_worker_url,
    port_from_url,
)

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

CONFIG_DIR = PROJECT_ROOT / "config"


class PortManager:
    """
    Manages dynamic port assignment for the application.
    Detects conflicts and reassigns ports when needed.
    """

    def __init__(self):
        self._config_file: Path = CONFIG_DIR / "ports.json"
        self._state_file: Path = PROJECT_ROOT / "storage" / "ports.json"
        self._ports: dict[str, int] = {}
        self._resolved_config: dict[str, Any] = {}

        # Ensure directories exist
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        self._state_file.parent.mkdir(parents=True, exist_ok=True)

        self._load_state()

    def _load_state(self):
        """Load saved port state from storage"""
        if self._state_file.exists():
            try:
                with open(self._state_file) as f:
                    self._ports = json.load(f)
            except Exception:
                self._ports = {}

    def _save_state(self):
        """Save port state to storage"""
        with open(self._state_file, "w") as f:
            json.dump(self._ports, f, indent=2)

    def _check_port_via_go_ports_sync(self, port: int) -> bool | None:
        """Synchronously query go-ports (:3851) for port availability.

        Returns True (port is available) / False (port is in use), or None
        if go-ports is unreachable so the caller can fall back to a direct
        Python socket probe.
        """
        go_ports_url = getattr(config, "go_ports_url", "")
        if not go_ports_url:
            return None
        try:
            req = urllib.request.Request(f"{go_ports_url}/check/{port}")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode())
                    # go-ports reports "in_use"; is_port_available reports
                    # availability — invert.
                    return not bool(data.get("in_use", True))
        except Exception:
            pass
        return None

    def is_port_available(self, port: int, host: str = "127.0.0.1") -> bool:
        """Check if a port is available"""
        # Prefer go-ports (:3851) — Go TCP connect, off the Python event loop.
        # Falls back to a direct Python socket probe when go-ports is down.
        go_ports_result = self._check_port_via_go_ports_sync(port)
        if go_ports_result is not None:
            return go_ports_result
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(1)
                result = sock.connect_ex((host, port))
                return result != 0  # Non-zero means port is available
        except Exception:
            return False

    async def _check_port_via_go_ports(self, port: int) -> bool | None:
        """Query go-ports for port availability. Returns True/False, or None if go-ports is unreachable."""
        go_ports_url = getattr(config, "go_ports_url", "")
        if not go_ports_url:
            return None
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{go_ports_url}/check/{port}")
                if resp.status_code == 200:
                    data = resp.json()
                    return not bool(data.get("in_use", True))
        except Exception:
            pass
        return None

    def find_available_port(self, start_port: int, max_attempts: int = 10) -> int:
        """Find an available port starting from start_port"""
        for offset in range(max_attempts):
            port = start_port + offset
            if self.is_port_available(port):
                return port
        raise RuntimeError(f"No available ports found from {start_port}")

    async def find_available_port_async(self, start_port: int, max_attempts: int = 10) -> int:
        """Find an available port starting from start_port, preferring go-ports if available."""
        for offset in range(max_attempts):
            port = start_port + offset
            go_ports_result = await self._check_port_via_go_ports(port)
            available = (
                go_ports_result if go_ports_result is not None else self.is_port_available(port)
            )
            if available:
                return port
        raise RuntimeError(f"No available ports found from {start_port}")

    async def _is_service_running(self, service: str, port: int) -> bool:
        """Return True when the *expected* service is already responding on ``port``.

        This is the key sticky-port guard: when a port is occupied we first check
        whether it is already serving *our* backend. If it is, we reuse that
        instance instead of spawning a duplicate on a different port.
        """
        if service != "backend":
            return False

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", port),
                timeout=2.0,
            )
        except Exception:
            return False

        try:
            # Minimal HTTP/1.1 GET to the health endpoint.
            request = "GET /api/health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
            writer.write(request.encode())
            await writer.drain()

            response = await asyncio.wait_for(reader.read(1024), timeout=2.0)
            return b"200" in response or b"healthy" in response.lower()
        except Exception:
            return False
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def is_service_running(self, service: str, port: int) -> bool:
        """Public entry point for the sticky-port guard.

        Wraps ``_is_service_running`` so callers outside this module do not
        reach into a private method.
        """
        return await self._is_service_running(service, port)

    def cleanup_orphaned_processes(self, port: int) -> bool:
        """
        Kill orphaned Python processes from previous crashes that are
        holding the specified port.

        Never kills the current process (the running server owns the port
        once uvicorn has bound it - killing it would terminate the backend).

        Returns True if any process was killed, False otherwise.
        """
        killed = False
        own_pid = os.getpid()
        try:
            # Use netstat to find processes on the port
            result = subprocess.run(
                ["netstat", "-ano"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

            for line in result.stdout.split("\n"):
                parts = line.split()
                if len(parts) < 5 or "LISTENING" not in line:
                    continue
                # Match the local-address column exactly: a bare substring
                # check would let port 800 match a listener on :8000.
                if not parts[1].endswith(f":{port}"):
                    continue
                try:
                    pid = int(parts[-1])
                    if pid == own_pid:
                        continue  # never kill ourselves
                    # Check if it's a Python process
                    if self._is_python_process(pid):
                        logger.warning(
                            "Killing orphaned Python process (PID: %d) on port %d",
                            pid,
                            port,
                        )
                        self._kill_process(pid)
                        killed = True
                except (ValueError, IndexError):
                    pass

        except subprocess.TimeoutExpired:
            logger.warning(f"Timeout while checking port {port}")
        except Exception as e:
            logger.error(f"Error cleaning up port {port}: {e}")

        return killed

    def _is_python_process(self, pid: int) -> bool:
        """Check if the process is a Python process"""
        try:
            # Get process name on Windows
            result = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

            if result.returncode == 0:
                process_info = result.stdout.strip().lower()
                # Check for python.exe or pythonw.exe
                return "python" in process_info

            # Fallback: try wmic
            result = subprocess.run(
                ["wmic", "process", "where", f"ProcessId={pid}", "get", "name"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

            if result.returncode == 0:
                return "python" in result.stdout.lower()

        except Exception:
            pass

        return True  # Be conservative and assume it might be Python

    def _kill_process(self, pid: int):
        """Kill a process by PID"""
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
        except Exception as e:
            logger.warning(f"Failed to kill process {pid}: {e}")

    async def resolve_port(self, service: str, default_port: int) -> int:
        """
        Resolve the port for a service following sticky-port logic:
        1. Try default port first.
        2. If occupied, check whether *our* service is already running there.
           If so, reuse it instead of spawning a duplicate instance.
        3. If occupied by a stale/non-responding process, attempt cleanup and
           retry the default port. For the backend service, do NOT fall back
           to a different port.
        4. If the default port is still unavailable after cleanup, raise instead
           of silently reassigning. Non-backend services may still fall back.
        """
        # Step 1: Try default port first -- prefer go-ports if available
        go_ports_result = await self._check_port_via_go_ports(default_port)
        port_available = (
            go_ports_result if go_ports_result is not None else self.is_port_available(default_port)
        )
        if port_available:
            self._ports[service] = default_port
            self._save_state()
            return default_port

        # Step 2: Port is occupied -- check if our service is already there.
        if await self._is_service_running(service, default_port):
            logger.info(
                "%s already running on port %d; reusing existing instance",
                service,
                default_port,
            )
            self._ports[service] = default_port
            self._save_state()
            return default_port

        # Step 3: Port is occupied by something else -- try to cleanup orphaned processes
        logger.info(
            "Port %d is occupied by another service, attempting to clean up orphaned processes...",
            default_port,
        )
        if self.cleanup_orphaned_processes(default_port):
            # Give the system a moment to release the port
            await asyncio.sleep(0.5)

            # Check again after cleanup
            go_ports_result = await self._check_port_via_go_ports(default_port)
            port_available = (
                go_ports_result
                if go_ports_result is not None
                else self.is_port_available(default_port)
            )
            if port_available:
                self._ports[service] = default_port
                self._save_state()
                return default_port

        # Step 4: Port still occupied -- fall back to an alternate port so the
        # user does not have to reboot or manually free the port. This is the
        # only viable no-reboot path on Windows when a zombie listener has
        # active client connections that prevent force-release.
        logger.warning(
            "Port %d still occupied after cleanup; finding alternate port for %s",
            default_port,
            service,
        )
        new_port = await self.find_available_port_async(default_port)
        self._ports[service] = new_port
        self._save_state()

        if new_port != default_port:
            logger.warning(
                "Assigned %s to port %d (default %d was unavailable)",
                service,
                new_port,
                default_port,
            )

        return new_port

    async def check_and_reserve(self, service: str, default_port: int) -> int:
        """Check if port is available, reassign if needed (legacy method)"""
        return await self.resolve_port(service, default_port)

    def get_port(self, service: str) -> int | None:
        """Get the assigned port for a service"""
        return self._ports.get(service)

    def set_port(self, service: str, port: int):
        """Manually set a port for a service"""
        self._ports[service] = port
        self._save_state()

    def _build_resolved_config(self, backend_port: int) -> dict[str, Any]:
        """Build the resolved port configuration dict for a given backend port.

        This is the single source of truth for URL construction -- used by both
        :meth:`resolve_all_ports` (dynamic resolution) and :meth:`set_default_config`
        (static config at startup) so the two paths cannot drift.
        """
        # Every backend-derived URL must use the *resolved* port, not
        # config.backend_port -- resolve_port() may have fallen back (8000 -> 8001)
        # when the configured port was already occupied.
        return {
            "backend_url": backend_url(port=backend_port),
            "frontend_port": config.frontend_port,
            "backend_port": backend_port,
            "ws_port": backend_port,
            "ws_url": backend_ws_url(port=backend_port),
            "events_url": go_dashboard_url("/events"),
            "sse_url": go_dashboard_url("/events"),
            "backend_events_url": backend_events_url(port=backend_port),
            "dashboard_port": port_from_url(go_dashboard_url(), 3847),
            "dashboard_url": go_dashboard_url(),
            "go_dashboard_url": go_dashboard_url(),
            "go_media_url": go_media_url(),
            "go_worker_url": go_worker_url(),
            "go_gateway_url": go_gateway_url(),
            "go_ports_url": go_ports_url(),
            "go_watcher_url": go_watcher_url(),
            "go_mcp_url": go_mcp_url(),
            "go_gpu_url": go_gpu_url(),
        }

    async def resolve_all_ports(self) -> dict[str, Any]:
        """
        Resolve all required ports and write the configuration to config/ports.json.
        Returns the full resolved port configuration.
        """
        backend_port = await self.resolve_port("backend", config.backend_port)
        self._resolved_config = self._build_resolved_config(backend_port)
        self.write_ports_config()
        return self._resolved_config

    def write_ports_config(self) -> None:
        """Write the resolved port configuration to config/ports.json.

        Preserves any extra keys already present in the file (e.g.
        ``comfyui_url``, ``comfyui_port``, ``video_editor_port``) so that
        frontend consumers don't lose them when the backend refreshes the file.
        """
        if not self._resolved_config:
            raise RuntimeError("No resolved configuration. Call resolve_all_ports() first.")

        CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        # Start with whatever the file currently has so unrelated fields survive.
        merged: dict[str, Any] = {}
        if self._config_file.exists():
            try:
                with open(self._config_file) as f:
                    existing = json.load(f)
                    if isinstance(existing, dict):
                        merged.update(existing)
            except Exception:
                pass

        merged.update(self._resolved_config)

        # newline="\n" keeps the file LF-only so we don't churn a tracked,
        # LF-committed file with CRLF byte changes on every backend boot.
        with open(self._config_file, "w", newline="\n") as f:
            json.dump(merged, f, indent=2)
            f.write("\n")

        logger.info(f"Port configuration written to {self._config_file}")

    def set_default_config(self) -> dict[str, Any]:
        """Record the currently-bound default ports and build a resolved config.

        Used by `app.main.lifespan` when the server was started directly via
        `uvicorn app.main:app` (no pre-resolution in ``run()``). At that point
        uvicorn has already bound ``config.backend_port``, so re-running the
        dynamic resolution would see the port "occupied" by ourselves.
        """
        backend_port = config.backend_port
        self._resolved_config = self._build_resolved_config(backend_port)
        self.write_ports_config()
        return self._resolved_config

    def get_resolved_config(self) -> dict[str, Any]:
        """Get the resolved port configuration"""
        return self._resolved_config

    async def cleanup_processes(self, port: int) -> bool:
        """
        Attempt to clean up processes on a port.
        Returns True if successful.
        NOTE: This is a legacy method - use cleanup_orphaned_processes() instead.
        """
        return self.cleanup_orphaned_processes(port)


# Global port manager instance
port_manager = PortManager()
