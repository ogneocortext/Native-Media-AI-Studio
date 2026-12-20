r"""
ZONOS3-Mini TTS process manager.

Handles starting, stopping, and status-checking the zonos3-speak sidecar
(D:\Tools\zonos3-mini) on behalf of the backend API, mirroring the Pocket
TTS management surface (services/pocket_manager.py) so the Health page can
start the ZONOS voice from the frontend.

Unlike Pocket, the sidecar's lifecycle is delegated to the canonical
service manager (scripts/manage-servers.ps1, service name "zonos3"):
manage-servers owns the interpreter resolution, the ZONOS_* environment,
the working directory, and the Job Object that reaps the sidecar together
with the zonos3-server.exe engine it spawns. A bare Popen here would
duplicate that knowledge and could orphan the engine on stop. Status is a
plain /health probe on loopback, the same shape api/health.py already
uses for the "zonos3-speak" sidecar entry.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ..core.config import PROJECT_ROOT, config

logger = logging.getLogger(__name__)

ZONOS_DIR = Path(r"D:\Tools\zonos3-mini")
ZONOS_SCRIPT = ZONOS_DIR / "zonos3_speak.py"
ZONOS_BASE_URL = getattr(config, "zonos3_url", "") or "http://127.0.0.1:8820"
_parsed = urlparse(ZONOS_BASE_URL)
ZONOS_HOST = _parsed.hostname or "127.0.0.1"
ZONOS_PORT = _parsed.port or 8820
MANAGE_SERVERS = PROJECT_ROOT / "scripts" / "manage-servers.ps1"
ZONOS_LOG = PROJECT_ROOT / "output" / "logs" / "zonos3.log"


class ZonosManager:
    """Manages the ZONOS3 sidecar via manage-servers.ps1."""

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def is_installed(self) -> bool:
        """Check if ZONOS3 is installed (sidecar dir + script exist)."""
        return ZONOS_DIR.is_dir() and ZONOS_SCRIPT.exists()

    def is_running(self) -> bool:
        """Check if the sidecar answers on its loopback /health."""
        return self._probe_health() is not None

    def _probe_health(self, *, timeout: float = 3.0) -> dict | None:
        """Probe the sidecar /health. Returns JSON or None.

        The sidecar answers as soon as its uvicorn binds; the payload's
        engine field reports "starting" until the weights finish loading,
        so any JSON answer means the service is up.
        """
        req = urllib.request.Request(f"{ZONOS_BASE_URL}/health")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, OSError, ValueError):
            pass
        return None

    def get_status(self) -> dict:
        """Return ZONOS3 status dict for the API."""
        health = self._probe_health()
        return {
            "installed": self.is_installed(),
            "running": health is not None,
            "host": ZONOS_HOST,
            "port": ZONOS_PORT,
            "base_url": ZONOS_BASE_URL,
            "health": health,
        }

    # ------------------------------------------------------------------
    # Start / Stop (delegated to manage-servers.ps1)
    # ------------------------------------------------------------------

    async def _run_manage_servers(self, action: str, *, timeout: float) -> tuple[bool, str]:
        """Run manage-servers.ps1 -Action <action> -Services zonos3.

        Returns (ok, output tail). Output is captured as bytes and decoded
        explicitly; pwsh writes UTF-8 but a stray legacy-codepage byte must
        not break the decode.
        """
        pwsh = shutil.which("pwsh")
        if pwsh is None:
            return False, "pwsh not found on PATH; cannot run manage-servers.ps1"
        if not MANAGE_SERVERS.exists():
            return False, f"manage-servers.ps1 not found at {MANAGE_SERVERS}"
        try:
            proc = await asyncio.create_subprocess_exec(
                pwsh,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(MANAGE_SERVERS),
                "-Action",
                action,
                "-Services",
                "zonos3",
                cwd=str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
        except OSError as e:
            return False, f"Failed to launch manage-servers.ps1: {e}"
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return False, f"manage-servers.ps1 {action} timed out after {timeout:.0f}s"
        text = out.decode("utf-8", errors="replace").strip()
        tail = "\n".join(text.splitlines()[-5:])
        return proc.returncode == 0, tail

    async def start(self) -> dict:
        """Start the ZONOS3 sidecar via manage-servers.ps1."""
        if not self.is_installed():
            return {
                "success": False,
                "message": f"ZONOS3 not installed at {ZONOS_DIR}",
            }
        if self.is_running():
            return {
                "success": False,
                "message": "ZONOS3 is already running",
            }

        ok, tail = await self._run_manage_servers("start", timeout=180.0)
        # manage-servers waits on port readiness itself; still confirm with
        # a short probe window in case its report and the sidecar disagree.
        deadline = time.time() + 30.0
        health = self._probe_health()
        while health is None and time.time() < deadline:
            await asyncio.sleep(1.0)
            health = self._probe_health()
        if health is not None:
            engine = health.get("engine")
            detail = f" (engine: {engine})" if isinstance(engine, str) else ""
            return {
                "success": True,
                "message": f"ZONOS3 started on {ZONOS_BASE_URL}{detail}",
                "url": ZONOS_BASE_URL,
            }
        return {
            "success": False,
            "message": (
                f"ZONOS3 did not become reachable on {ZONOS_BASE_URL} "
                f"(manage-servers ok={ok}): {tail}"
            ),
            "hint": f"Check {ZONOS_LOG} for startup errors",
        }

    async def stop(self) -> dict:
        """Stop the ZONOS3 sidecar via manage-servers.ps1."""
        if not self.is_running():
            return {
                "success": False,
                "message": "ZONOS3 is not running",
            }

        ok, tail = await self._run_manage_servers("stop", timeout=60.0)
        deadline = time.time() + 15.0
        while time.time() < deadline:
            if self._probe_health(timeout=1.0) is None:
                return {
                    "success": True,
                    "message": "ZONOS3 stopped",
                }
            await asyncio.sleep(1.0)
        return {
            "success": False,
            "message": f"ZONOS3 is still reachable after stop (manage-servers ok={ok}): {tail}",
            "hint": f"Check {ZONOS_LOG} and manage-servers status",
        }


# Module-level singleton
zonos_manager = ZonosManager()
