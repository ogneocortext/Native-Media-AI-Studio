r"""
Pocket TTS process manager.

Handles starting, stopping, and status-checking the Pocket TTS server
(D:\Tools\streaming-tts\pocket) on behalf of the backend API so Maya can call
from her VM via the frontend.

Pocket binds to the rig's Tailscale IP (config/local.json, gitignored), not loopback, and
requires a per-launch Bearer token. This manager:
  1. Generates a per-launch token and writes it to pocket-token.txt
  2. Launches the Pocket Python server with TTS_TOKEN in its environment
  3. Tracks the process for clean shutdown
  4. Reports status by probing the Tailscale address with the Bearer token
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from ..core.config import tailnet_ipv4
from ..core.logging_config import LOG_DIR

logger = logging.getLogger(__name__)

POCKET_DIR = Path(r"D:\Tools\streaming-tts\pocket")
POCKET_VENV_PYTHON = POCKET_DIR / "venv" / "Scripts" / "python.exe"
POCKET_SERVER_DIR = POCKET_DIR / "server"
POCKET_SERVER_MAIN = POCKET_SERVER_DIR / "server.py"
POCKET_TOKEN_FILE = POCKET_DIR / "pocket-token.txt"
# Tailnet IP from config/local.json (gitignored); 127.0.0.1 on a fresh clone.
POCKET_HOST = tailnet_ipv4()
POCKET_PORT = 8811
POCKET_BASE_URL = f"http://{POCKET_HOST}:{POCKET_PORT}"

# Pocket's /health requires the Bearer token; read it from the token file
# that start-pocket.ps1 (or this manager) writes on each launch.
_TOKEN_CACHE: str | None = None
_TOKEN_CACHE_MTIME: float | None = None


class PocketManager:
    """Manages the Pocket TTS server process lifecycle."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._start_time: float | None = None

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def is_installed(self) -> bool:
        """Check if Pocket TTS is installed (python + server.py exist)."""
        return POCKET_VENV_PYTHON.exists() and POCKET_SERVER_MAIN.exists()

    def is_running(self) -> bool:
        """Check if Pocket TTS is reachable on the Tailscale address."""
        # Check our managed process first
        if self._process is not None:
            if self._process.poll() is None:
                return True
            # Our process exited -- forget it
            self._process = None
            self._start_time = None

        # Fall back to a socket/probe check so an externally-started Pocket
        # is still detected
        return self._probe_health() is not None

    def _read_token(self) -> str | None:
        """Read the current Bearer token from pocket-token.txt."""
        global _TOKEN_CACHE, _TOKEN_CACHE_MTIME
        try:
            mtime = POCKET_TOKEN_FILE.stat().st_mtime
        except OSError:
            return None
        if _TOKEN_CACHE is not None and _TOKEN_CACHE_MTIME == mtime:
            return _TOKEN_CACHE
        try:
            token = POCKET_TOKEN_FILE.read_text(encoding="ascii").strip()
        except OSError:
            return None
        if not token:
            return None
        _TOKEN_CACHE = token
        _TOKEN_CACHE_MTIME = mtime
        return token

    def _probe_health(self, *, timeout: float = 3.0) -> dict | None:
        """Probe Pocket /health with the Bearer token. Returns JSON or None."""
        import urllib.error
        import urllib.request

        token = self._read_token()
        if token is None:
            return None
        req = urllib.request.Request(
            f"{POCKET_BASE_URL}/health",
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    import json

                    return json.loads(resp.read().decode())
        except (urllib.error.URLError, OSError, ValueError):
            pass
        return None

    def get_status(self) -> dict:
        """Return Pocket TTS status dict for the API."""
        installed = self.is_installed()
        running = self.is_running()
        health = self._probe_health() if running else None
        return {
            "installed": installed,
            "running": running,
            "host": POCKET_HOST,
            "port": POCKET_PORT,
            "base_url": POCKET_BASE_URL,
            "pid": self._process.pid if self._process else None,
            "started_at": self._start_time,
            "health": health,
        }

    # ------------------------------------------------------------------
    # Start / Stop
    # ------------------------------------------------------------------

    async def start(self) -> dict:
        """Start Pocket TTS headlessly in the background.

        Generates a per-launch Bearer token, writes it to pocket-token.txt,
        and launches the Pocket Python server with TTS_TOKEN in its
        environment.
        """
        if not self.is_installed():
            return {
                "success": False,
                "message": f"Pocket TTS not installed at {POCKET_DIR}",
            }

        if self.is_running():
            pid = self._process.pid if self._process else "unknown"
            return {
                "success": False,
                "message": f"Pocket TTS is already running (PID {pid})",
            }

        # Generate a per-launch Bearer token and write it to the token file.
        token = secrets.token_urlsafe(24)
        try:
            POCKET_TOKEN_FILE.write_text(token, encoding="ascii")
        except OSError as e:
            return {
                "success": False,
                "message": f"Failed to write Pocket token file: {e}",
            }

        # Launch the Pocket server with TTS_TOKEN in its environment.
        env = os.environ.copy()
        env["TTS_TOKEN"] = token

        startupinfo = None
        creation_flags = 0
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP

        log_path = LOG_DIR / "pocket.log"

        try:
            self._process = subprocess.Popen(
                [str(POCKET_VENV_PYTHON), str(POCKET_SERVER_MAIN)],
                env=env,
                cwd=str(POCKET_SERVER_DIR),
                stdout=open(log_path, "ab", buffering=0),
                stderr=subprocess.STDOUT,
                startupinfo=startupinfo,
                creationflags=creation_flags,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            self._start_time = time.time()
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to start Pocket TTS: {e}",
            }

        # Wait for Pocket to become reachable (up to ~30s)
        deadline = time.time() + 30.0
        while time.time() < deadline:
            await asyncio.sleep(1.0)
            if self._process.poll() is not None:
                return {
                    "success": False,
                    "message": f"Pocket TTS exited immediately (code {self._process.returncode})",
                    "hint": f"Check {log_path} for startup errors",
                }
            if self._probe_health(timeout=2.0) is not None:
                return {
                    "success": True,
                    "message": f"Pocket TTS started on {POCKET_BASE_URL} (PID {self._process.pid})",
                    "pid": self._process.pid,
                    "port": POCKET_PORT,
                    "url": POCKET_BASE_URL,
                }

        return {
            "success": False,
            "message": f"Pocket TTS did not become reachable within 30s on {POCKET_BASE_URL}",
            "hint": f"Check {log_path} for startup errors",
        }

    def stop(self) -> dict:
        """Stop the running Pocket TTS process.

        Returns:
            Dict with status and message
        """
        if self._process is None:
            # No managed process; check if an external Pocket is running
            if self.is_running():
                return {
                    "success": False,
                    "message": "Pocket TTS is running but was not started by this backend; cannot stop it",
                }
            return {
                "success": False,
                "message": "Pocket TTS is not running",
            }

        pid = self._process.pid
        try:
            # Graceful termination first
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=10)
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to stop Pocket TTS (PID {pid}): {e}",
            }
        finally:
            self._process = None
            self._start_time = None

        return {
            "success": True,
            "message": f"Pocket TTS stopped (PID {pid})",
        }


# Module-level singleton
pocket_manager = PocketManager()
