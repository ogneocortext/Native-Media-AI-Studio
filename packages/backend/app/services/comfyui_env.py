"""
ComfyUI environment helpers.

Pure functions and constants for locating the ComfyUI installation, resolving
the git executable, parsing pinned requirements, and enforcing the Pascal-safe
torch build.  Kept separate from ``comfyui_manager.py`` so the process
lifecycle class stays focused on start/stop/version/update orchestration.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
from pathlib import Path

from ..core.config import PROJECT_ROOT, config
from ..core.logging_config import LOG_DIR
from ..core.paths import comfyui_dir

logger = logging.getLogger(__name__)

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
    r"C:\Program Files (x86)\Git\mingw64\bin\git.exe",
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


async def _run_subprocess(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run subprocess in a thread to avoid Windows asyncio subprocess limitations."""
    kwargs.setdefault("timeout", 300)
    return await asyncio.to_thread(subprocess.run, args, **kwargs)


__all__ = [
    "COMFYUI_DIR",
    "COMFYUI_MAIN",
    "DEFAULT_PORT",
    "EXTRA_ARGS",
    "PATCHES_DIR",
    "_VENV_PATCHES",
    "_VERSION_CACHE_FILE",
    "_ROLLBACK_STATE_FILE",
    "GIT_EXECUTABLE",
    "_GIT_PATHS",
    "_find_git",
    "_parse_requirement_pins",
    "_check_installed_versions",
    "_TORCH_PIN_FILE",
    "_TORCH_FAMILY",
    "_TORCH_CU126_INDEX",
    "_torch_family_pins",
    "_ensure_cuda_torch",
    "_get_venv_python",
    "_run_subprocess",
    "logger",
]
