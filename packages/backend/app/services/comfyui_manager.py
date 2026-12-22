"""
ComfyUI process manager.
Handles starting, stopping, and updating ComfyUI headlessly.
"""

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from ..core.config import PROJECT_ROOT, config
from ..core.logging_config import LOG_DIR, structured_logger
from ..core.paths import comfyui_dir
from .comfyui_bridge import comfyui_bridge

logger = logging.getLogger(__name__)


async def _run_subprocess(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run subprocess in a thread to avoid Windows asyncio subprocess limitations."""
    kwargs.setdefault("timeout", 300)
    return await asyncio.to_thread(subprocess.run, args, **kwargs)


# ComfyUI lives beside the repo root (sibling directory), e.g.
# "D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI".
# Resolved via core.paths so config.comfyui_output_dir is honored.
COMFYUI_DIR = comfyui_dir()
COMFYUI_MAIN = COMFYUI_DIR / "main.py"
DEFAULT_PORT = getattr(config, "comfyui_port", 8188)

# ComfyUI MUST run in its own dedicated environment. Using the project venv or
# sys.executable risks inheriting a parent bootstrapped from another project
# (e.g. space-analyzer-cuda) -- that breaks adapter isolation and can leak
# incompatible packages into ComfyUI.
# NOTE: These checks are validated lazily (at start/update time), NOT at import
# time, so the backend can boot even when ComfyUI is not installed.
_COMFYUI_PYTHON = Path(r"D:\py-envs\comfyui-cuda\Scripts\python.exe")


def _get_venv_python() -> Path:
    """Return the ComfyUI venv Python, validating it exists and is not leaked.

    Raises RuntimeError with a clear message when the venv is missing or
    parented to space-analyzer-cuda.
    """
    if not _COMFYUI_PYTHON.exists():
        raise RuntimeError(
            f"ComfyUI Python not found at {_COMFYUI_PYTHON}. "
            "ComfyUI requires its own environment (comfyui-cuda). "
            "See AGENTS.md 'Python Environments' section."
        )
    _cfg = _COMFYUI_PYTHON.parent / "pyvenv.cfg"
    if _cfg.exists():
        _home = _cfg.read_text(errors="ignore")
        if "space-analyzer" in _home:
            raise RuntimeError(
                "ComfyUI environment is parented to space-analyzer-cuda. "
                "Recreate comfyui-cuda as a standalone venv to prevent cross-project leakage."
            )
    return _COMFYUI_PYTHON


# Extra args for compatibility with GTX 10-series GPUs
# --disable-pinned-memory: required on 8GB Pascal (see comfyui-workflows.md).
# --disable-smart-memory: A/B-verified 2026-11-29 on Pascal — same speed,
#   ~1.5 GB lower peak VRAM (see AGENTS.md).
# --force-fp32: Pascal (sm_61, GTX 1070 Ti) has no BF16/Tensor cores, and FP16
#   matmul on Pascal runs through FP32 accumulators with no Tensor Core
#   speedup — measured ~14x slower on ComfyUI denoise steps vs fp32, and risks
#   fp16 VAE overflow -> black images. Force fp32 globally so auto-detection
#   can't accidentally pick fp16 (Windows should_use_fp16() returns True on Pascal)
#   or bf16 (unsupported on sm_61, "no kernel image available").
EXTRA_ARGS = [
    "--disable-pinned-memory",
    "--disable-smart-memory",
    "--force-fp32",
    # The frontend calls ComfyUI's REST API straight from the browser
    # (services/comfyui.ts -> /system_stats, /object_info, /history/...).
    # Without this flag aiohttp answers cross-origin requests with 403 and
    # every one of those calls fails CORS; the WebSocket path was never
    # affected, which is why generation appeared to work while stats pages
    # showed nothing.
    "--enable-cors-header",
]

# Patches that must survive ComfyUI updates / venv rebuilds. Each entry is
# (patch_source_path, venv_target_path). Applied after pip install so that
# custom fixes (e.g. comfy-aimdo model_vbar.py lazy lib proxy) are not lost
# when ComfyUI's requirements pull in a newer package version.
PATCHES_DIR = Path(__file__).resolve().parents[4] / "tools" / "patches"
_VENV_PATCHES = [
    (
        PATCHES_DIR / "comfy-aimdo-model_vbar.py",
        _COMFYUI_PYTHON.parent.parent / "Lib" / "site-packages" / "comfy_aimdo" / "model_vbar.py",
    ),
]

# Persisted version cache file (survives backend restarts so git subprocesses
# are not re-spawned on every startup / status poll).
_VERSION_CACHE_FILE = LOG_DIR / "comfyui_version_cache.json"

# Rollback state file (persists previous commit hash so users can roll back
# after a bad update without re-running git fetch).
_ROLLBACK_STATE_FILE = LOG_DIR / "comfyui_rollback_state.json"

# Git executable path (Windows typically installs to C:\Program Files\Git\cmd\git.exe)
GIT_EXECUTABLE = "git"
# Common git locations on Windows
_GIT_PATHS = [
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files (x86)\Git\cmd\git.exe",
    r"C:\Git\cmd\git.exe",
]


_GIT_EXECUTABLE: str | None = None
_GIT_RESOLVED = False


def _find_git() -> str | None:
    """Find the git executable on the system. Returns None if not found.

    Result is cached; git never moves mid-session so one lookup is enough.
    """
    global _GIT_EXECUTABLE, _GIT_RESOLVED
    if _GIT_RESOLVED:
        return _GIT_EXECUTABLE

    # First try the PATH
    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            timeout=5,
        )
        if result.returncode == 0:
            _GIT_EXECUTABLE = "git"
            _GIT_RESOLVED = True
            return _GIT_EXECUTABLE
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Try common locations
    for path in _GIT_PATHS:
        if Path(path).is_file():
            _GIT_EXECUTABLE = path
            _GIT_RESOLVED = True
            return _GIT_EXECUTABLE

    _GIT_RESOLVED = True
    return None  # Git not found


_PIN_RE = re.compile(r"^([A-Za-z0-9_.\-]+)\s*==\s*([^\s#]+)")


def _parse_requirement_pins(requirements_file: Path) -> dict[str, str]:
    """Parse `package==version` pins from a requirements.txt file.

    Returns a dict mapping lowercase package name -> pinned version string.
    Lines with version specifiers other than `==` (>=, ~=, bare) are skipped
    since they cannot be checked for exact-match satisfaction.
    """
    pins: dict[str, str] = {}
    for line in requirements_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        m = _PIN_RE.match(line)
        if m:
            pins[m.group(1).lower()] = m.group(2)
    return pins


def _check_installed_versions(venv_python: Path, pins: dict[str, str]) -> list[str]:
    """Check which pinned packages are NOT at their pinned version.

    Runs a single Python probe inside the target venv that reports the
    installed version of every pinned package via importlib.metadata.
    Returns a list of human-readable mismatch descriptions (empty when all
    packages match their pins).
    """
    code = (
        "import importlib.metadata as m, json\n"
        f"pkgs = {list(pins.keys())!r}\n"
        "out = {}\n"
        "for p in pkgs:\n"
        "    try:\n"
        "        out[p] = m.version(p)\n"
        "    except Exception:\n"
        "        out[p] = None\n"
        "print(json.dumps(out))"
    )
    proc = subprocess.run(
        [str(venv_python), "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if proc.returncode != 0:
        # Probe failed — cannot verify, treat everything as mismatched so
        # the pip install still runs.
        return [f"{name}: cannot verify installed version" for name in pins]

    installed: dict[str, str | None] = {}
    try:
        installed = json.loads(proc.stdout.strip())
    except (json.JSONDecodeError, ValueError):
        return [f"{name}: could not parse version probe output" for name in pins]

    mismatches: list[str] = []
    for name, pinned in pins.items():
        actual = installed.get(name)
        if actual is None:
            mismatches.append(f"{name}: not installed (pinned {pinned})")
        elif actual != pinned:
            mismatches.append(f"{name}: installed {actual}, pinned {pinned}")
    return mismatches


# ComfyUI's requirements.txt lists torch/torchvision unpinned, so a plain
# `pip install -r` resolves them from PyPI — which ships CPU-only builds on
# Windows (this is how comfyui-cuda ended up on torch 2.8.0+cpu). The
# Pascal-safe pins live in packages/backend/requirements-torch.txt; re-assert
# them after any pip install into the ComfyUI venv.
_TORCH_PIN_FILE = PROJECT_ROOT / "packages" / "backend" / "requirements-torch.txt"
_TORCH_FAMILY = ("torch", "torchvision", "torchaudio")
_TORCH_CU126_INDEX = "https://download.pytorch.org/whl/cu126"


def _torch_family_pins() -> dict[str, str]:
    """Pascal-safe torch pins sourced from requirements-torch.txt."""
    if not _TORCH_PIN_FILE.exists():
        return {}
    pins = _parse_requirement_pins(_TORCH_PIN_FILE)
    return {k: v for k, v in pins.items() if k in _TORCH_FAMILY}


async def _ensure_cuda_torch(venv_python: Path) -> str | None:
    """Re-assert the Pascal-safe torch build after a pip install.

    No-op when the env already matches the pins (the version string carries
    the +cu126/+cpu suffix, so a CPU build always mismatches). Returns an
    error string when enforcement fails, else None.
    """
    pins = _torch_family_pins()
    if not pins or not _check_installed_versions(venv_python, pins):
        return None
    reqs = [f"{name}=={version}" for name, version in sorted(pins.items())]
    try:
        proc = await _run_subprocess(
            [
                str(venv_python),
                "-m",
                "pip",
                "install",
                "--index-url",
                _TORCH_CU126_INDEX,
                *reqs,
            ],
            capture_output=True,
            timeout=900,
        )
    except Exception as e:
        return f"torch pin enforcement failed to run: {e}"
    if proc.returncode != 0:
        stderr = (
            proc.stderr.decode("utf-8", errors="replace")
            if isinstance(proc.stderr, bytes)
            else (proc.stderr or "")
        )
        return f"torch pin enforcement failed: {stderr.strip()[-300:]}"
    return None


class ComfyUIManager:
    """Manages the ComfyUI process lifecycle."""

    # Version info is cached because the UI polls /status frequently and each
    # cache miss spawns ~5 git subprocesses including a network `git fetch`.
    # 60s keeps the fetch rate at ~1/min even with several status consumers.
    VERSION_CACHE_TTL = 60.0  # seconds

    def __init__(self):
        self._process: subprocess.Popen | None = None
        self._port = DEFAULT_PORT
        self._start_time: float | None = None
        self._stderr_task: asyncio.Task | None = None
        self._startup_task: asyncio.Task | None = None
        self._startup_state: str = "stopped"  # stopped | starting | ready | error
        self._startup_start_time: float | None = None
        self._startup_logs: list[str] = []
        self._version_cache: dict | None = None
        self._version_cache_time: float = 0.0

    def is_installed(self) -> bool:
        """Check if ComfyUI is installed."""
        return COMFYUI_DIR.exists() and COMFYUI_MAIN.exists()

    def is_running(self) -> bool:
        """Check if ComfyUI is running (either managed or external)."""
        # Check if we started the process
        if self._process is not None:
            if self._process.poll() is None:
                return True
            # Our process exited -- forget it and fall through to the port
            # check so an externally-started ComfyUI is still detected.
            self._process = None
            self._start_time = None
            self._stderr_task = None

        # Also check if a ComfyUI port is open (external process). Probe both
        # the manager's port and the port in config.comfyui_url - an
        # externally-started ComfyUI may listen somewhere else entirely.
        ports = {self._port}
        try:
            from urllib.parse import urlparse

            url_port = urlparse(config.comfyui_url).port
            if url_port:
                ports.add(url_port)
        except Exception:
            pass
        return any(self._port_open(port) for port in ports)

    @staticmethod
    def _port_open(port: int) -> bool:
        """TCP connect probe for 127.0.0.1:port (2s timeout)."""
        import socket

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            try:
                return sock.connect_ex(("127.0.0.1", port)) == 0
            finally:
                sock.close()
        except Exception:
            return False

    def _read_version_cache(self) -> dict | None:
        """Read the persisted ComfyUI version cache from disk.

        Returns None if missing, unreadable, or stale (older than TTL).
        """
        try:
            if not _VERSION_CACHE_FILE.exists():
                return None
            data = json.loads(_VERSION_CACHE_FILE.read_text(encoding="utf-8"))
            cache_time = data.get("_cache_time", 0)
            if time.time() - cache_time > self.VERSION_CACHE_TTL:
                return None
            return data
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def _write_version_cache(self, result: dict) -> None:
        """Persist the ComfyUI version cache to disk."""
        try:
            _VERSION_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            payload = dict(result)
            payload["_cache_time"] = time.time()
            _VERSION_CACHE_FILE.write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
        except OSError as e:
            logger.warning("Failed to write ComfyUI version cache: %s", e)

    def _write_rollback_state(self, old_commit: str, new_commit: str) -> None:
        """Persist rollback state so users can recover after a bad update.

        Stores the previous commit hash and timestamp to disk.  The rollback
        endpoint reads this file to perform ``git checkout <old_commit>``.
        """
        try:
            _ROLLBACK_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "old_commit": old_commit,
                "new_commit": new_commit,
                "timestamp": time.time(),
            }
            _ROLLBACK_STATE_FILE.write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )
        except OSError as e:
            logger.warning("Failed to write ComfyUI rollback state: %s", e)

    def _read_rollback_state(self) -> dict | None:
        """Read the persisted rollback state from disk.

        Returns None if missing or unreadable.
        """
        try:
            if not _ROLLBACK_STATE_FILE.exists():
                return None
            return json.loads(_ROLLBACK_STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def _clear_rollback_state(self) -> None:
        """Remove the rollback state file after a successful rollback."""
        try:
            if _ROLLBACK_STATE_FILE.exists():
                _ROLLBACK_STATE_FILE.unlink()
        except OSError as e:
            logger.warning("Failed to clear ComfyUI rollback state: %s", e)

    async def rollback(self) -> dict:
        """Roll back ComfyUI to the previous commit.

        Reads the persisted rollback state (written during the last
        successful update) and runs ``git checkout <old_commit>`` to
        restore ComfyUI to its pre-update state.  If ComfyUI was running,
        restarts it after checkout.

        Returns:
            Status dict with rollback details
        """
        state = self._read_rollback_state()
        if state is None:
            return {
                "success": False,
                "message": "No rollback state available",
                "hint": "No previous update has been recorded, or the rollback state file is missing",
            }

        old_commit = state.get("old_commit")
        new_commit = state.get("new_commit")
        if not old_commit or old_commit == "unknown":
            return {
                "success": False,
                "message": "Rollback state missing commit hash",
                "hint": "Cannot roll back without a valid previous commit",
            }

        logger.info("Rolling back ComfyUI from %s to %s", new_commit, old_commit)
        was_running = self.is_running()

        # Stop if running
        if was_running:
            logger.info("Stopping ComfyUI before rollback")
            self.stop()

        try:
            git_exe = _find_git()
            if git_exe is None:
                return {
                    "success": False,
                    "message": "Git is not available on this system",
                    "hint": "Install Git to enable rollback",
                }

            # Build PATH with common git locations for Windows
            git_path_extra = r";C:\Program Files\Git\cmd;C:\Program Files\Git\mingw64\bin;C:\Program Files (x86)\Git\cmd"
            env = {**os.environ, "PATH": os.environ.get("PATH", "") + git_path_extra}

            # Checkout the old commit
            checkout_result = await _run_subprocess(
                [git_exe, "checkout", old_commit],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            if checkout_result.returncode != 0:
                checkout_err = checkout_result.stderr.decode("utf-8", errors="replace").strip()[
                    :500
                ]
                structured_logger.error(
                    "comfyui.rollback.failed",
                    old_commit=old_commit,
                    error="git_checkout_failed",
                    detail=checkout_err,
                )
                return {
                    "success": False,
                    "message": f"Git checkout of {old_commit} failed",
                    "errors": checkout_err,
                    "hint": "Try resolving conflicts manually in the ComfyUI directory",
                }

            # Restart if it was running
            restart_result = None
            if was_running:
                restart_result = await self.start(port=self._port)

            # Clear the rollback state since we've consumed it
            self._clear_rollback_state()

            structured_logger.info(
                "comfyui.rollback.completed",
                old_commit=new_commit,
                new_commit=old_commit,
                was_running=was_running,
                restarted=restart_result is not None,
            )

            return {
                "success": True,
                "message": f"ComfyUI rolled back from {new_commit} to {old_commit}",
                "previous_commit": new_commit,
                "current_commit": old_commit,
                "was_running": was_running,
                "restarted": restart_result,
            }
        except Exception as e:
            logger.error("Error rolling back ComfyUI: %s", e, exc_info=True)
            return {
                "success": False,
                "message": f"Rollback failed: {e}",
                "hint": "Try rolling back manually: git checkout <old-commit> in the ComfyUI directory",
            }

    def get_version(self, *, refresh: bool = False) -> dict:
        """Get ComfyUI version info from git.

        Results are cached for VERSION_CACHE_TTL because this is called on
        every /status poll and each check spawns git subprocesses (including
        a network ``git fetch``).  The cache is also persisted to disk so it
        survives backend restarts — on a cold start the persisted cache is
        used instead of re-spawning git subprocesses.

        Version checking is opt-in: set the ``ENABLE_COMFYUI_VERSION_CHECK``
        environment variable to ``1``/``true``/``yes``/``on`` to allow git
        subprocesses.  Otherwise only minimal static info is returned, which
        avoids any external network calls (e.g. ``git fetch`` to the remote)
        entirely.

        Args:
            refresh: Skip the cache and re-run the git checks.
        """
        if not self.is_installed():
            return {"installed": False}

        # Version checking is opt-in: only spawn git subprocesses (including
        # network git fetch) when explicitly enabled via env var.  This keeps
        # custom/comfyui forks from being touched by automatic updates.
        if os.getenv("ENABLE_COMFYUI_VERSION_CHECK", "").strip().lower() not in (
            "1",
            "true",
            "yes",
            "on",
        ):
            return {
                "installed": True,
                "path": str(COMFYUI_DIR),
                "version_check_disabled": True,
            }

        now = time.time()
        if (
            not refresh
            and self._version_cache is not None
            and now - self._version_cache_time < self.VERSION_CACHE_TTL
        ):
            return dict(self._version_cache)

        # Check persisted on-disk cache before spawning git subprocesses.
        if not refresh:
            disk_cache = self._read_version_cache()
            if disk_cache is not None:
                self._version_cache = dict(disk_cache)
                self._version_cache_time = disk_cache.get("_cache_time", now)
                return dict(self._version_cache)

        result = {"installed": True, "path": str(COMFYUI_DIR)}

        git_exe = _find_git()
        if git_exe is None:
            result["error"] = "git executable not found"
            self._version_cache = dict(result)
            self._version_cache_time = time.time()
            self._write_version_cache(result)
            return result

        try:
            # Get current commit
            commit = subprocess.run(
                [git_exe, "log", "--oneline", "-1"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                cwd=str(COMFYUI_DIR),
                timeout=15,
            )
            if commit.returncode == 0:
                result["commit"] = commit.stdout.strip()

            # Get tag/describe
            describe = subprocess.run(
                [git_exe, "describe", "--tags", "--always"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                cwd=str(COMFYUI_DIR),
                timeout=15,
            )
            if describe.returncode == 0:
                result["version"] = describe.stdout.strip()

            # Get branch
            branch = subprocess.run(
                [git_exe, "branch", "--show-current"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                cwd=str(COMFYUI_DIR),
                timeout=15,
            )
            if branch.returncode == 0:
                result["branch"] = branch.stdout.strip()

            # Check if behind remote
            subprocess.run(
                [git_exe, "fetch", "--quiet"],
                capture_output=True,
                cwd=str(COMFYUI_DIR),
                timeout=60,
            )
            ahead_behind = subprocess.run(
                [git_exe, "rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                cwd=str(COMFYUI_DIR),
                timeout=15,
            )
            if ahead_behind.returncode != 0:
                # Fall back for repos without an upstream branch configured
                ahead_behind = subprocess.run(
                    [git_exe, "rev-list", "--left-right", "--count", "HEAD...origin/master"],
                    encoding="utf-8",
                    errors="replace",
                    capture_output=True,
                    text=True,
                    cwd=str(COMFYUI_DIR),
                    timeout=15,
                )
            if ahead_behind.returncode == 0:
                parts = ahead_behind.stdout.strip().split("\t")
                if len(parts) == 2:
                    # With HEAD on the left: parts[0] = ahead, parts[1] = behind
                    result["ahead_of_remote"] = int(parts[0]) if parts[0].isdigit() else 0
                    result["behind_remote"] = int(parts[1]) if parts[1].isdigit() else 0
                    result["up_to_date"] = result["behind_remote"] == 0

        except Exception as e:
            result["error"] = str(e)

        self._version_cache = dict(result)
        self._version_cache_time = time.time()
        self._write_version_cache(result)
        return result

    async def _check_cuda(self) -> dict:
        """Check if CUDA is available for ComfyUI.

        Returns:
            Dict with 'available' boolean and 'error' message if not available
        """
        try:
            try:
                python_exe = str(_get_venv_python())
            except RuntimeError as e:
                return {
                    "available": False,
                    "error": str(e),
                }
            result = await _run_subprocess(
                [
                    python_exe,
                    "-c",
                    "import torch; print('cuda_available:', torch.cuda.is_available()); print('device_count:', torch.cuda.device_count())",
                ],
                capture_output=True,
            )
            stdout = (
                result.stdout.decode("utf-8", errors="replace").strip()
                if isinstance(result.stdout, bytes)
                else (result.stdout or "").strip()
            )
            output = stdout

            if "cuda_available: True" in output:
                return {"available": True}
            else:
                # stderr not captured separately by _run_subprocess; use
                # returncode + stdout for diagnostics instead.
                detail = f"torch={output or '<no stdout>'} rc={result.returncode} exe={python_exe}"
                logger.warning("ComfyUI CUDA check failed: %s", detail)
                return {
                    "available": False,
                    "error": "PyTorch CUDA not available",
                    "detail": detail,
                }
        except Exception as e:
            return {
                "available": False,
                "error": str(e),
            }

    async def start(self, port: int = DEFAULT_PORT, extra_args: list[str] | None = None) -> dict:
        """Start ComfyUI headlessly in the background.

        Args:
            port: Port to run ComfyUI on
            extra_args: Additional command-line arguments for ComfyUI

        Returns:
            Dict with status and message
        """
        if not self.is_installed():
            return {
                "success": False,
                "message": f"ComfyUI not installed at {COMFYUI_DIR}",
            }

        if self.is_running():
            pid = self._process.pid if self._process else "unknown"
            return {
                "success": False,
                "message": f"ComfyUI is already running (PID {pid})",
            }

        # Check for CUDA availability first
        cuda_check = await self._check_cuda()
        if not cuda_check["available"]:
            return {
                "success": False,
                "message": "CUDA not available -- ComfyUI requires an NVIDIA GPU with CUDA support",
                "detail": cuda_check.get("detail") or cuda_check["error"],
                "suggestion": "ComfyUI requires an NVIDIA GPU. Without CUDA, image generation will not work. You can still use other features like Music Video (FFmpeg), Audio Analysis, and Ollama.",
            }

        self._port = port

        # Mark startup as in progress so the frontend can poll /status and
        # show progress instead of a fire-and-forget "started" that isn't
        # actually ready yet (ComfyUI cold start takes several minutes).
        self._startup_state = "starting"
        self._startup_start_time = time.time()
        self._startup_logs = []

        # Build command
        try:
            python_exe = str(_get_venv_python())
        except RuntimeError as e:
            return {
                "success": False,
                "message": str(e),
            }
        cmd = [
            python_exe,
            str(COMFYUI_MAIN),
            "--port",
            str(port),
            "--preview-method",
            "auto",
            "--lowvram",
        ]
        cmd.extend(EXTRA_ARGS)
        if extra_args:
            cmd.extend(extra_args)

        # Link custom nodes from the bridge into ComfyUI's custom_nodes/ BEFORE
        # spawning: ComfyUI scans custom_nodes/ once at startup, so links
        # created after Popen would only register on the next restart.
        # This keeps ComfyUI core standalone while allowing custom modifications.
        bridge_link_result = None
        try:
            if comfyui_bridge.should_link_custom_nodes():
                bridge_link_result = comfyui_bridge.link_all_configured_nodes()
                if bridge_link_result.get("linked"):
                    logger.info(
                        "Linked %d custom node(s) into ComfyUI: %s",
                        len(bridge_link_result["linked"]),
                        ", ".join(bridge_link_result["linked"]),
                    )
                if bridge_link_result.get("failed"):
                    logger.warning(
                        "Failed to link %d custom node(s): %s",
                        len(bridge_link_result["failed"]),
                        bridge_link_result["failed"],
                    )
        except Exception as e:
            logger.warning("Failed to link custom nodes: %s", e)
            # Don't fail the start if bridge linking fails - ComfyUI can still run
            bridge_link_result = {"error": str(e)}

        try:
            # Start headlessly (no window on Windows)
            startupinfo = None
            creation_flags = 0
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0  # SW_HIDE
                # CREATE_NEW_PROCESS_GROUP makes the child independent of parent
                creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP

            # Capture stderr so startup failures are visible in logs.
            # stdout is still discarded to avoid log spam from normal ComfyUI output.
            self._process = subprocess.Popen(
                cmd,
                encoding="utf-8",
                errors="replace",
                cwd=str(COMFYUI_DIR),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                startupinfo=startupinfo,
                creationflags=creation_flags,
                text=True,
                bufsize=1,  # Line-buffered
            )
            self._start_time = time.time()

            # Start a background task to read stderr and log it.
            # NOTE: iterating a subprocess PIPE is blocking I/O, so it must run
            # in a worker thread -- otherwise the backend event loop would freeze
            # while ComfyUI holds the pipe open (blocking any other request).
            def _drain_stderr():
                if self._process is None or self._process.stderr is None:
                    return
                try:
                    for line in self._process.stderr:
                        line = line.strip()
                        if line:
                            logger.warning("ComfyUI stderr: %s", line)
                            self._add_startup_log(line)
                except (ValueError, OSError):
                    pass  # Process may have exited

            async def _read_stderr():
                await asyncio.to_thread(_drain_stderr)

            # Keep a reference to the task -- unreferenced tasks can be
            # garbage-collected mid-flight (see asyncio.create_task docs).
            self._stderr_task = asyncio.create_task(_read_stderr())

            # Start a background task that waits for ComfyUI to actually be
            # ready (responds to /system_stats), not just for the port to
            # bind. Cold start takes several minutes on this hardware.
            self._startup_task = asyncio.create_task(self._wait_for_ready(port))

            # Return immediately: the process is spawning but ComfyUI is not
            # yet ready. The frontend should poll /status until startup_state
            # becomes "ready".
            return {
                "success": True,
                "message": f"ComfyUI starting on port {port} (PID {self._process.pid})",
                "pid": self._process.pid,
                "port": port,
                "url": f"http://127.0.0.1:{port}",
                "bridge": bridge_link_result,
                "startup_state": "starting",
            }

        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to start ComfyUI: {str(e)}",
            }

    def _add_startup_log(self, line: str) -> None:
        """Collect recent ComfyUI startup stderr lines for frontend display."""
        self._startup_logs.append(line)
        if len(self._startup_logs) > 200:
            self._startup_logs = self._startup_logs[-200:]

    async def _wait_for_ready(self, port: int) -> None:
        """Poll ComfyUI's /system_stats until it responds, then mark startup ready.

        Runs in the background after the process is spawned. ComfyUI cold start
        takes several minutes (torch import + CUDA init + custom node scans).
        This task updates _startup_state to "ready" when the API responds, or
        "error" after a 10-minute timeout.
        """
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.time() + 600  # 10 minute hard timeout
        interval = 2.0

        while time.time() < deadline:
            # If the process died, bail out
            if self._process is not None and self._process.poll() is not None:
                self._startup_state = "error"
                self._add_startup_log(
                    f"ComfyUI process exited with code {self._process.returncode}"
                )
                return
            try:
                # urlopen is blocking — run it in a thread so a slow/hung
                # connect can't freeze the backend event loop for up to 5s.
                def _probe() -> int:
                    req = urllib.request.Request(f"{base_url}/system_stats", method="GET")
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status

                if await asyncio.to_thread(_probe) == 200:
                    self._startup_state = "ready"
                    self._start_time = time.time()
                    self._add_startup_log("ComfyUI is ready and accepting requests")
                    return
            except (urllib.error.URLError, OSError, ConnectionError):
                pass  # Not ready yet, keep polling
            except Exception as e:
                self._add_startup_log(f"Readiness probe error: {e}")
            await asyncio.sleep(interval)

        self._startup_state = "error"
        self._add_startup_log("ComfyUI readiness timeout after 10 minutes")

    def stop(self) -> dict:
        """Stop the running ComfyUI process.

        Returns:
            Dict with status and message
        """
        if not self.is_running():
            return {
                "success": False,
                "message": "ComfyUI is not running",
            }

        # If we didn't start the process, we can't stop it
        if self._process is None:
            return {
                "success": False,
                "message": "ComfyUI is running but was not started by this manager -- stop it manually",
            }

        try:
            pid = self._process.pid
            # Terminate the process
            self._process.terminate()

            # Wait up to 10 seconds for graceful shutdown
            try:
                self._process.wait(timeout=10)
                return {
                    "success": True,
                    "message": f"ComfyUI stopped (PID {pid})",
                    "pid": pid,
                }
            except subprocess.TimeoutExpired:
                # Force kill
                self._process.kill()
                self._process.wait(timeout=5)
                return {
                    "success": True,
                    "message": f"ComfyUI force-killed (PID {pid})",
                    "pid": pid,
                }

        except Exception as e:
            return {
                "success": False,
                "message": f"Error stopping ComfyUI: {str(e)}",
            }
        finally:
            if self._stderr_task is not None and not self._stderr_task.done():
                self._stderr_task.cancel()
            if self._startup_task is not None and not self._startup_task.done():
                self._startup_task.cancel()
            self._stderr_task = None
            self._startup_task = None
            self._process = None
            self._start_time = None
            self._startup_state = "stopped"
            self._startup_start_time = None
            self._startup_logs = []

    async def _stash_pull_verify(
        self,
        git_exe: str,
        env: dict,
        old_commit: str,
        was_running: bool,  # noqa
        add_msg: str,
    ) -> dict:
        """Stash local changes, git pull, apply patches, restart, verify.

        Returns a dict with all update results. On any failure, rolls back
        (pops stash, checks out old commit) before returning so the caller
        can just return the failure dict directly.
        """
        _stashed = False

        # Check for uncommitted local changes before pulling
        status_result = await _run_subprocess(
            [git_exe, "status", "--porcelain", "--untracked-files=no"],
            cwd=str(COMFYUI_DIR),
            capture_output=True,
            env=env,
        )
        status_out, status_err = status_result.stdout, status_result.stderr
        if status_result.returncode != 0:
            structured_logger.error(
                "comfyui.update.failed",
                old_commit=old_commit,
                error="git_status_failed",
                detail=status_err.decode("utf-8", errors="replace").strip(),
            )
            return {
                "success": False,
                "message": "Git status check failed",
                "output": status_out.decode("utf-8", errors="replace").strip(),
                "errors": status_err.decode("utf-8", errors="replace").strip(),
            }

        # Auto-stash local changes instead of blocking: stash, pull,
        # then pop to re-apply. If pull or verification fails, pop
        # again to roll back to the pre-update state.
        if status_out.decode("utf-8", errors="replace").strip():
            stash_msg = f"comfyui-pre-update-backup-{int(time.time())}"
            stash_result = await _run_subprocess(
                [git_exe, "stash", "push", "-m", stash_msg],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            if stash_result.returncode != 0:
                structured_logger.warning(
                    "comfyui.update.stash_failed",
                    old_commit=old_commit,
                    detail=stash_result.stderr.decode("utf-8", errors="replace").strip()[:500],
                )
                return {
                    "success": False,
                    "message": "ComfyUI has uncommitted local changes and stash failed",
                    "errors": stash_result.stderr.decode("utf-8", errors="replace").strip()[:500],
                    "hint": "Commit or stash your changes manually, then retry the update",
                }
            _stashed = True

        try:
            # Git pull — use --no-rebase because ComfyUI's default pull.rebase
            # config can fail with "Cannot rebase onto multiple branches" on
            # some setups (observed in production).
            # Fetch then merge --no-ff (plain git pull --no-rebase can fail when
            # local and remote branches have diverged and can't fast-forward).
            logger.info("Running git fetch origin in %s", COMFYUI_DIR)
            fetch_result = await _run_subprocess(
                [git_exe, "fetch", "origin"],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            if fetch_result.returncode != 0:
                fetch_err = fetch_result.stderr.decode("utf-8", errors="replace").strip()[:500]
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="git_fetch_failed",
                    detail=fetch_err,
                )
                return {
                    "success": False,
                    "message": "Git fetch failed",
                    "errors": fetch_err,
                    "hint": "Check network connectivity and remote configuration",
                }

            logger.info("Running git merge --no-ff -X theirs origin/master in %s", COMFYUI_DIR)
            merge_result = await _run_subprocess(
                [git_exe, "merge", "--no-ff", "-X", "theirs", "origin/master"],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            stdout, stderr = merge_result.stdout, merge_result.stderr

            output = stdout.decode("utf-8", errors="replace").strip()
            errors = stderr.decode("utf-8", errors="replace").strip()

            logger.info(
                "Git merge result: returncode=%d, output=%s",
                merge_result.returncode,
                output[:200],
            )

            if merge_result.returncode != 0:
                # Rollback: abort the merge (clears conflict markers),
                # then pop the stash to restore pre-update state
                await _run_subprocess(
                    [git_exe, "merge", "--abort"],
                    cwd=str(COMFYUI_DIR),
                    capture_output=True,
                    env=env,
                )
                if _stashed:
                    await _run_subprocess(
                        [git_exe, "stash", "pop"],
                        cwd=str(COMFYUI_DIR),
                        capture_output=True,
                        env=env,
                    )
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="git_merge_failed",
                    detail=errors[:500] if errors else "unknown error",
                    output=output[:500] if output else None,
                )
                return {
                    "success": False,
                    "message": "Git merge failed (local changes restored)",
                    "output": output,
                    "errors": errors,
                    "hint": "Try resolving merge conflicts manually in the ComfyUI directory",
                }

            # Get new version info (bypass cache -- we just pulled new commits)
            version = self.get_version(refresh=True)

            # Update Python requirements
            pip_result = await self._update_requirements(COMFYUI_DIR)

            # Re-apply persisted venv patches after pip install (survives
            # venv rebuilds / package reinstalls)
            patches_result = await self._apply_venv_patches()

            # Update custom nodes via ComfyUI-Manager if available
            custom_nodes_result = await self._update_custom_nodes(COMFYUI_DIR)

            # Restart if it was running
            restart_result = None
            if was_running:
                restart = await self.start(port=self._port)
                restart_result = restart

            # Post-update verification: ComfyUI must respond to /system_stats.
            # Only verify if ComfyUI was restarted (was running before update).
            verify_result = {"success": True, "step": "post_update_verification", "skipped": True}
            if was_running:
                verify_result = await self._verify_comfyui_started()
                if not verify_result["success"]:
                    # Rollback: abort any in-progress merge, checkout old commit, pop stash
                    await _run_subprocess(
                        [git_exe, "merge", "--abort"],
                        cwd=str(COMFYUI_DIR),
                        capture_output=True,
                        env=env,
                    )
                    await _run_subprocess(
                        [git_exe, "checkout", old_commit],
                        cwd=str(COMFYUI_DIR),
                        capture_output=True,
                        env=env,
                    )
                    if _stashed:
                        await _run_subprocess(
                            [git_exe, "stash", "pop"],
                            cwd=str(COMFYUI_DIR),
                            capture_output=True,
                            env=env,
                        )
                    structured_logger.error(
                        "comfyui.update.failed",
                        old_commit=old_commit,
                        error="post_update_verification_failed",
                        detail=verify_result.get("error", "unknown error"),
                    )
                    return {
                        "success": False,
                        "message": "Post-update verification failed (rolled back)",
                        "errors": verify_result.get("error", "unknown error"),
                        "hint": "ComfyUI was rolled back to the pre-update commit",
                    }

            # Pop the stash now that verification passed
            if _stashed:
                pop_result = await _run_subprocess(
                    [git_exe, "stash", "pop"],
                    cwd=str(COMFYUI_DIR),
                    capture_output=True,
                    env=env,
                )
                if pop_result.returncode != 0:
                    structured_logger.warning(
                        "comfyui.update.stash_pop_conflict",
                        old_commit=old_commit,
                        detail=pop_result.stderr.decode("utf-8", errors="replace").strip()[:500],
                    )

            new_version = self.get_version()
            new_commit = new_version.get("commit", "unknown")
            # Persist rollback state so users can recover after a bad update
            self._write_rollback_state(old_commit, new_commit)
            return {
                "success": True,
                "version": version,
                "new_version": new_version,
                "pip": pip_result,
                "patches": patches_result,
                "custom_nodes": custom_nodes_result,
                "restart": restart_result,
                "verification": verify_result,
                "was_running": was_running,
                "output": output,
            }
        except Exception:
            # Rollback on any unexpected exception during update steps
            await _run_subprocess(
                [git_exe, "merge", "--abort"],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            if _stashed:
                await _run_subprocess(
                    [git_exe, "stash", "pop"],
                    cwd=str(COMFYUI_DIR),
                    capture_output=True,
                    env=env,
                )
            raise

    async def _apply_venv_patches(self) -> dict:
        """Re-apply persisted venv patches after pip install / venv rebuild.

        Custom patches (e.g. comfy-aimdo model_vbar.py lazy lib proxy) live
        outside the ComfyUI git repo in tools/patches/ and would be lost when
        pip reinstall overwrites them. Copy them back into the venv after
        every requirements update so they survive venv recreation.
        """
        result = {"success": True, "step": "venv_patches", "applied": [], "failed": []}

        try:
            venv_python = _get_venv_python()
        except RuntimeError as e:
            result["success"] = False
            result["message"] = str(e)
            return result

        venv_site_packages = venv_python.parent.parent / "Lib" / "site-packages"

        for patch_src, patch_target in _VENV_PATCHES:
            if not patch_src.exists():
                result["failed"].append(f"{patch_src.name}: source not found")
                continue

            # Resolve target relative to venv site-packages if it's not absolute
            if not patch_target.is_absolute():
                patch_target = venv_site_packages / patch_target

            target_dir = patch_target.parent
            if not target_dir.exists():
                result["failed"].append(f"{patch_src.name}: target dir {target_dir} not found")
                continue

            try:
                shutil.copy2(str(patch_src), str(patch_target))
                result["applied"].append(patch_src.name)
                logger.info("Applied venv patch %s -> %s", patch_src.name, patch_target)
            except Exception as e:
                result["failed"].append(f"{patch_src.name}: {e}")
                logger.warning("Failed to apply venv patch %s: %s", patch_src.name, e)

        result["success"] = len(result["failed"]) == 0
        return result

    async def _verify_comfyui_started(self) -> dict:
        """Post-update verification that ComfyUI is actually responding.

        Polls /system_stats (the same endpoint the frontend uses) with a short
        timeout. Returns success when ComfyUI answers with valid JSON, meaning
        the process started and the launch flags (including --force-fp32) are
        active. Used after an update+restart to confirm the new commit works.
        """
        result = {"success": False, "step": "post_update_verification"}

        import asyncio as _asyncio

        base_url = f"http://127.0.0.1:{self._port}"
        deadline = time.time() + 60  # up to 60s for cold start
        last_error = None

        while time.time() < deadline:
            try:
                # urlopen is blocking — keep it off the event loop.
                def _probe():
                    req = urllib.request.Request(f"{base_url}/system_stats")
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, resp.read().decode("utf-8", errors="replace")

                status, body = await _asyncio.to_thread(_probe)
                if status == 200:
                    import json as _json

                    data = _json.loads(body)
                    result["success"] = True
                    result["system_stats"] = {
                        k: data.get(k) for k in ("comfyui_version", "python_version") if k in data
                    }
                    logger.info(
                        "Post-update verification passed: ComfyUI responding on %s",
                        base_url,
                    )
                    return result
            except Exception as e:
                last_error = str(e)
                await _asyncio.sleep(2)

        result["error"] = (
            f"ComfyUI did not respond to /system_stats within 60s (last error: {last_error})"
        )
        logger.error(result["error"])
        return result

    async def _update_requirements(self, comfyui_dir: Path) -> dict:
        """Update Python requirements for ComfyUI.

        Skips the pip install entirely when every pinned package in
        requirements.txt is already at its pinned version in the target
        venv — this avoids re-downloading packages that are already
        installed and prevents surprise upgrades to breaking versions.
        """
        result = {"success": False, "step": "requirements"}

        requirements_file = comfyui_dir / "requirements.txt"
        if not requirements_file.exists():
            result["message"] = "requirements.txt not found"
            return result

        # ComfyUI updates must use the comfyui-cuda venv.
        try:
            venv_python = _get_venv_python()
        except RuntimeError as e:
            result["message"] = str(e)
            return result

        # Pre-flight: check if all pinned packages are already at their
        # pinned versions. If so, skip the pip install to avoid
        # re-downloading already-installed packages.
        pins = _parse_requirement_pins(requirements_file)
        if pins:
            mismatches = _check_installed_versions(venv_python, pins)
            if not mismatches:
                return await self._requirements_already_satisfied(venv_python, pins, result)
            logger.info(
                "ComfyUI requirements out of sync (%d mismatches) — running pip install",
                len(mismatches),
            )
            result["mismatches"] = mismatches

        try:
            proc = await _run_subprocess(
                [
                    str(venv_python),
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    str(requirements_file),
                    "--upgrade",
                ],
                capture_output=True,
                timeout=900,
            )

            result["success"] = proc.returncode == 0
            result["output"] = (
                proc.stdout.decode("utf-8", errors="replace").strip()[-500:]
                if isinstance(proc.stdout, bytes)
                else proc.stdout.strip()[-500:]
            )
            result["errors"] = (
                proc.stderr.decode("utf-8", errors="replace").strip()[-500:]
                if isinstance(proc.stderr, bytes)
                else proc.stderr.strip()[-500:]
            )
            result["python"] = str(venv_python)
        except Exception as e:
            result["message"] = str(e)

        if result["success"]:
            torch_err = await _ensure_cuda_torch(venv_python)
            if torch_err:
                result["errors"] = (result.get("errors") or "") + f" | {torch_err}"
                logger.warning("ComfyUI requirements left non-CUDA torch: %s", torch_err)

        return result

    async def _requirements_already_satisfied(
        self, venv_python: Path, pins: list, result: dict
    ) -> dict:
        """Handle the case where all pinned requirements are already installed.

        Checks that torch is the CUDA build (bare `torch` in requirements.txt
        is not a == pin), then marks the result as satisfied.
        """
        # Bare `torch` in requirements.txt is not a == pin, so the check
        # above cannot see a CPU-only torch — enforce it here.
        torch_err = await _ensure_cuda_torch(venv_python)
        if torch_err:
            logger.warning(
                "ComfyUI requirements satisfied but torch is not the CUDA build: %s",
                torch_err,
            )
        result["success"] = True
        result["message"] = "All pinned requirements already satisfied — skipping pip install"
        result["skipped"] = True
        result["python"] = str(venv_python)
        result["checked_packages"] = len(pins)
        logger.info("ComfyUI requirements already satisfied — skipping pip install")
        return result

    async def _pip_install_node_requirements(
        self, venv_python: Path, requirements_file: Path, node_name: str
    ) -> tuple[str, str]:
        """Check and install a custom node's pip requirements.

        Returns ("skipped", message) when all pins already match (no install
        needed), ("installed", "") when pip ran successfully, or
        ("failed", error_message) on pip error.
        """
        node_pins = _parse_requirement_pins(requirements_file)
        if node_pins:
            node_mismatches = _check_installed_versions(venv_python, node_pins)
            if not node_mismatches:
                return await self._node_requirements_already_satisfied(
                    venv_python, node_pins, node_name
                )
            logger.info(
                "Custom node %s requirements out of sync (%d mismatches) — running pip install",
                node_name,
                len(node_mismatches),
            )

        try:
            pip = await _run_subprocess(
                [
                    str(venv_python),
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    str(requirements_file),
                    "--upgrade",
                ],
                capture_output=True,
                timeout=900,
            )
        except subprocess.TimeoutExpired:
            return "failed", f"{node_name}: pip install timed out after 900s"
        pip_stdout = (
            pip.stdout.decode("utf-8", errors="replace").strip()
            if isinstance(pip.stdout, bytes)
            else (pip.stdout or "").strip()
        )
        pip_stderr = (
            pip.stderr.decode("utf-8", errors="replace").strip()
            if isinstance(pip.stderr, bytes)
            else (pip.stderr or "").strip()
        )

        if pip.returncode != 0:
            return "failed", (f"{node_name}: pip upgrade failed ({pip_stderr or pip_stdout})")

        torch_err = await _ensure_cuda_torch(venv_python)
        if torch_err:
            return "failed", f"{node_name}: {torch_err}"

        return "installed", ""

    async def _node_requirements_already_satisfied(
        self, venv_python: Path, node_pins: list, node_name: str
    ) -> tuple[str, str]:
        """Handle the case where all pinned node requirements are already installed.

        Checks that torch is the CUDA build, then returns "skipped".
        """
        torch_err = await _ensure_cuda_torch(venv_python)
        if torch_err:
            return "failed", f"{node_name}: {torch_err}"
        return "skipped", (
            f"Custom node {node_name} requirements already satisfied — skipping pip install"
        )

    async def _update_custom_nodes(self, comfyui_dir: Path) -> dict:
        """Update ComfyUI custom nodes directly by iterating git repos."""
        result = {"success": False, "step": "custom_nodes"}

        custom_nodes_dir = comfyui_dir / "custom_nodes"
        if not custom_nodes_dir.exists():
            result["message"] = "custom_nodes directory not found"
            return result

        git_exe = _find_git()
        if git_exe is None:
            result["message"] = "Git executable not found -- cannot update custom nodes"
            return result

        # Prefer the comfyui-cuda venv for pip operations
        try:
            venv_python = _get_venv_python()
        except RuntimeError as e:
            result["message"] = str(e)
            return result

        updated = []
        skipped = []
        failed = []

        for node_dir in custom_nodes_dir.iterdir():
            if not node_dir.is_dir():
                continue

            git_dir = node_dir / ".git"
            if not git_dir.exists():
                skipped.append(node_dir.name)
                continue

            requirements_file = node_dir / "requirements.txt"

            # git pull — use --no-rebase for the same reason as core updates
            pull = await _run_subprocess(
                [git_exe, "pull", "--no-rebase"],
                cwd=str(node_dir),
                capture_output=True,
            )
            stdout = (
                pull.stdout.decode("utf-8", errors="replace").strip()
                if isinstance(pull.stdout, bytes)
                else (pull.stdout or "").strip()
            )
            stderr = (
                pull.stderr.decode("utf-8", errors="replace").strip()
                if isinstance(pull.stderr, bytes)
                else (pull.stderr or "").strip()
            )

            if pull.returncode != 0:
                failed.append(f"{node_dir.name}: git pull failed ({stderr or stdout})")
                continue

            # pip upgrade if requirements.txt exists — skip when all pins
            # are already satisfied to avoid re-downloading installed packages
            if requirements_file.exists():
                pip_result, pip_error = await self._pip_install_node_requirements(
                    venv_python, requirements_file, node_dir.name
                )
                if pip_result == "skipped":
                    logger.info(pip_error)
                    updated.append(node_dir.name)
                    continue
                if pip_result == "failed":
                    failed.append(pip_error)
                    continue

            updated.append(node_dir.name)

        result["success"] = len(failed) == 0
        result["updated"] = updated
        result["skipped"] = skipped
        result["failed"] = failed
        result["message"] = f"Updated {len(updated)} custom nodes" + (
            f", {len(failed)} failed" if failed else ""
        )
        return result

    async def update(self) -> dict:
        """Update ComfyUI via git pull.
        Uses ComfyUI's own git repository for updates.

        Returns:
            Dict with status and update details
        """
        logger.info("ComfyUI update requested")

        if not self.is_installed():
            logger.warning("ComfyUI not installed at %s", COMFYUI_DIR)
            structured_logger.error(
                "comfyui.update.failed",
                old_commit="unknown",
                error="not_installed",
                detail=f"ComfyUI not installed at {COMFYUI_DIR}",
            )
            return {
                "success": False,
                "message": f"ComfyUI not installed at {COMFYUI_DIR}",
            }

        was_running = self.is_running()
        logger.info("ComfyUI was_running=%s", was_running)

        # Capture current version before updating for audit logging
        old_version = self.get_version()
        old_commit = old_version.get("commit", "unknown")

        structured_logger.info(
            "comfyui.update.started",
            old_commit=old_commit,
            was_running=was_running,
            comfyui_dir=str(COMFYUI_DIR),
        )

        # Stop if running
        if was_running:
            add_msg = " (was running, will restart)"
        else:
            add_msg = ""

        try:
            # Find git executable
            git_exe = _find_git()
            if git_exe is None:
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="git_not_found",
                    detail="Git executable not found on system",
                )
                return {
                    "success": False,
                    "message": "Git is not available on this system",
                    "hint": "Install Git to enable ComfyUI updates",
                }
            logger.info("Using git executable: %s", git_exe)

            # Check if git is available
            git_check = await _run_subprocess(
                [git_exe, "--version"],
                capture_output=True,
            )
            _stdout, stderr = git_check.stdout, git_check.stderr
            if git_check.returncode != 0:
                error_msg = stderr.decode("utf-8", errors="replace").strip()
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="git_check_failed",
                    detail=error_msg,
                )
                return {
                    "success": False,
                    "message": "Git is not available on this system",
                    "errors": error_msg,
                    "hint": "Install Git to enable ComfyUI updates",
                }

            # Check if this is a git repo
            git_dir = COMFYUI_DIR / ".git"
            if not git_dir.exists():
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="not_git_repo",
                    detail=f"ComfyUI is not a git repository at {COMFYUI_DIR}",
                )
                return {
                    "success": False,
                    "message": "ComfyUI is not a git repository",
                    "hint": "Manual reinstallation required for updates",
                }

            # Build PATH with common git locations for Windows
            git_path_extra = r";C:\Program Files\Git\cmd;C:\Program Files\Git\mingw64\bin;C:\Program Files (x86)\Git\cmd"
            env = {**os.environ, "PATH": os.environ.get("PATH", "") + git_path_extra}

            # Check for uncommitted local changes before pulling
            status_result = await _run_subprocess(
                [git_exe, "status", "--porcelain", "--untracked-files=no"],
                cwd=str(COMFYUI_DIR),
                capture_output=True,
                env=env,
            )
            status_out, status_err = status_result.stdout, status_result.stderr
            if status_result.returncode != 0:
                structured_logger.error(
                    "comfyui.update.failed",
                    old_commit=old_commit,
                    error="git_status_failed",
                    detail=status_err.decode("utf-8", errors="replace").strip(),
                )
                return {
                    "success": False,
                    "message": "Git status check failed",
                    "output": status_out.decode("utf-8", errors="replace").strip(),
                    "errors": status_err.decode("utf-8", errors="replace").strip(),
                }
            # Stash local changes, git pull, apply patches, restart, verify.
            # On any failure, rolls back (pops stash, checks out old commit).
            update_result = await self._stash_pull_verify(
                git_exe, env, old_commit, was_running, add_msg
            )
            if not update_result["success"]:
                return update_result

            version = update_result["version"]
            new_version = update_result["new_version"]
            pip_result = update_result["pip"]
            patches_result = update_result["patches"]
            custom_nodes_result = update_result["custom_nodes"]
            restart_result = update_result["restart"]
            verify_result = update_result["verification"]
            output = update_result["output"]

            structured_logger.info(
                "comfyui.update.completed",
                old_commit=old_commit,
                new_commit=new_version.get("commit", "unknown"),
                was_running=was_running,
                restarted=restart_result is not None,
                pip_success=pip_result.get("success", False),
                custom_nodes_success=custom_nodes_result.get("success", False),
                patches_success=patches_result.get("success", False),
                patches_applied=patches_result.get("applied", []),
                output=output[:500] if output else None,
            )

            return {
                "success": True,
                "message": f"ComfyUI updated successfully{add_msg}",
                "output": output,
                "version": version,
                "was_running": was_running,
                "restarted": restart_result,
                "pip": pip_result,
                "patches": patches_result,
                "custom_nodes": custom_nodes_result,
                "verification": verify_result,
            }

        except FileNotFoundError as e:
            logger.error("Git not found: %s", e, exc_info=True)
            structured_logger.error(
                "comfyui.update.failed",
                old_commit=old_commit,
                error="git_not_found",
                detail=str(e),
            )
            return {
                "success": False,
                "message": "Git executable not found",
                "errors": str(e),
                "hint": "Install Git and ensure it's in your system PATH",
            }
        except Exception as e:
            logger.error("Error updating ComfyUI: %s", e, exc_info=True)
            import traceback

            tb = traceback.format_exc()
            structured_logger.error(
                "comfyui.update.failed",
                old_commit=old_commit,
                error=type(e).__name__,
                detail=str(e),
                traceback=tb,
            )
            return {
                "success": False,
                "message": f"Error updating ComfyUI: {str(e)}",
                "errors": str(e),
                "traceback": tb,
                "hint": "Check the logs for more details",
            }

    def get_status(self) -> dict:
        """Get current ComfyUI status.

        Returns:
            Dict with status information
        """
        running = self.is_running()
        version = self.get_version()

        status = {
            "installed": self.is_installed(),
            "running": running,
            "port": self._port,
            "url": f"http://127.0.0.1:{self._port}",
            "startup_state": self._startup_state,
            "version": version,
            "bridge": comfyui_bridge.get_bridge_status(),
        }

        if running:
            if self._process:
                status["pid"] = self._process.pid
            if self._start_time:
                status["uptime_seconds"] = round(time.time() - self._start_time, 1)

        if self._startup_state == "starting" and self._startup_start_time:
            status["startup_elapsed_seconds"] = round(time.time() - self._startup_start_time, 1)
        if self._startup_logs:
            status["startup_logs"] = self._startup_logs[-20:]

        return status

    async def _download_video_output(
        self,
        base_url: str,
        outputs: dict,
        session,
        safe_section: str,
        prompt_id: str,
    ) -> str | None:
        """Fetch and save the first usable gif output. Returns path or None."""
        from ..core import comfyui_client as _cu

        for output in outputs.values():
            for gif in output.get("gifs", []):
                try:
                    video_path = _cu.sanitize_filename(gif.get("filename", ""))
                except ValueError:
                    continue
                if not video_path:
                    continue
                video_subfolder = _cu.sanitize_subfolder(gif.get("subfolder", ""))
                try:
                    data = await _cu.fetch_view_bytes(
                        base_url,
                        video_path,
                        video_subfolder,
                        session=session,
                        timeout=60,
                    )
                except RuntimeError:
                    continue
                return self._write_video_output(video_path, data, safe_section, prompt_id)
        return None

    def _write_video_output(
        self, video_path: str, data: bytes, safe_section: str, prompt_id: str
    ) -> str | None:
        ext = Path(video_path).suffix or ".mp4"
        output_path = PROJECT_ROOT / "output" / "video" / f"{safe_section}_{prompt_id[:8]}{ext}"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if not output_path.resolve().is_relative_to((PROJECT_ROOT / "output" / "video").resolve()):
            logger.error("Refusing to write outside output/video")
            return None
        Path(output_path).write_bytes(data)
        return str(output_path)

    async def generate_video(
        self,
        prompt: str,
        width: int,
        height: int,
        duration: int,
        section: str,
        audio_path: str,
        checkpoint_name: str = "model.safetensors",
    ) -> str | None:
        """Generate video via ComfyUI HTTP API. Returns path to output video or None.

        .. deprecated::
            Prefer the ``ComfyUIAdapter`` video path (AnimateDiff / Wan GGUF)
            via ``POST /api/integrations/comfyui/generate-video``. This legacy
            helper builds a bare KSampler workflow with no VAE-decode/save
            nodes and defaults to ``model.safetensors`` (a deleted FP16 weight
            per knowledge-library/technical/comfyui-workflows.md), so it is kept only
            for backward compatibility and sanitizes all ComfyUI filenames.
        """
        import re

        from ..core import comfyui_client as _cu
        from ..core.config import config

        base_url = config.comfyui_url

        # Legacy helper only -- sanitize the section label used in the output
        # filename so it can't inject path separators.
        safe_section = re.sub(r"[^A-Za-z0-9_-]+", "_", section)[:64] or "section"

        # Shared session (no per-call ClientSession churn).
        session = await _cu.get_shared_session()
        # Check if ComfyUI is reachable
        if not await _cu.is_reachable(base_url):
            logger.warning("ComfyUI not reachable")
            return None

        # Build a simple text-to-video workflow using the /prompt endpoint
        # Uses a basic KSampler with a text prompt
        workflow = {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": 42,
                    "steps": 20,
                    "cfg": 7.0,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["5", 0],
                },
            },
            "4": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": checkpoint_name},
            },
            "5": {
                "class_type": "EmptyLatentImage",
                "inputs": {
                    "width": width,
                    "height": height,
                    "batch_size": 1,
                    "length": duration * 24,
                },
            },
            "6": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": prompt, "clip": ["4", 1]},
            },
            "7": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": "blurry, bad quality, distorted", "clip": ["4", 1]},
            },
        }

        try:
            # Enqueue prompt (shared client helper)
            try:
                prompt_id = await _cu.submit_prompt(
                    base_url, {"prompt": workflow, "extra_data": {}}, session=session, timeout=30
                )
            except RuntimeError as e:
                logger.error("Failed to enqueue prompt: %s", e)
                return None

            # Poll for completion (max 10 minutes)
            max_polls = 120  # 120 * 5s = 10 minutes
            for _ in range(max_polls):
                await asyncio.sleep(5)
                history = await _cu.fetch_history(base_url, prompt_id, session=session, timeout=10)
                entry = history.get(prompt_id)
                if entry is None:
                    continue
                result = await self._download_video_output(
                    base_url, entry.get("outputs", {}), session, safe_section, prompt_id
                )
                if result is not None:
                    return result
            logger.error("ComfyUI generation timed out")
            return None
        except Exception as e:
            logger.error(f"ComfyUI generation failed: {e}")
            return None


# Global instance
comfyui_manager = ComfyUIManager()
