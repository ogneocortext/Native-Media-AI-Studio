# Python Environment Setup

> **Last Updated:** 2026-09-08 — added `studio-tools` (Python 3.14) for standalone tooling

## Python Version

- **Backend / CUDA:** Python 3.11.x
- **Standalone tools:** Python 3.14.x

## Environments

### Backend + GPU (`nma-studio-cuda`)
- **Path:** `D:\py-envs\nma-studio-cuda\Scripts\python.exe`
- **Python:** 3.11.9 (standalone venv, decoupled from `space-analyzer-cuda`)
- **PyTorch:** `2.14.0+cu126` (Pascal/sm_61-safe)
- **Use for:** Backend server, `tools/audio/analyze_and_sync.py`, CUDA processor, any script that imports `app.*`, `torch`, or `librosa`

### ComfyUI Runtime (`comfyui-cuda`)
- **Path:** `D:\py-envs\comfyui-cuda\Scripts\python.exe`
- **Python:** 3.11.9 (standalone venv, decoupled)
- **PyTorch:** `2.14.0+cu126`
- **Use for:** ComfyUI service runtime ONLY — do **not** use for backend work

### Standalone Tooling (`studio-tools`)
- **Path:** `D:\py-envs\studio-tools\Scripts\python.exe`
- **Python:** 3.14.x (pyvenv.cfg says 3.14.7 — it records the *creation*-time base; `C:\Python314` has been upgraded since, so the env actually runs 3.14.10. Cosmetic, not drift.)
- **Use for:** Pure-tooling scripts that do **not** import backend/CUDA/ComfyUI code:
  - `tools/lib/paths.py`
  - `tools/import/convert_blend_to_glb.py`
  - `tools/blender/builder.py`
  - `tools/blender/lyrics_sync.py`
  - `tools/comfyui/blender_mv_client.py`
  - `tools/design-feedback/design_feedback.py`
  - `scripts/utility/convert_lyrics_csv.py`
  - Various test/debug scripts
- **Dependencies:** see `tools/requirements-standalone.txt`

> [!note] Backend-dependent scripts (`tools/import/batch_process.py`, `tools/audio/analyze_and_sync.py`, `tools/demos/*.py`, `scripts/run-coding-benchmark.py`, etc.) must continue to use `nma-studio-cuda`.

### Fallback (CPU-only)
- **Path:** `D:\Backup of Important Data for Windows 11 Upgrade\Native Media AI Studio\venv\Scripts\python.exe`
- **Use for:** CPU-only experiments, quick tests that don't need CUDA

## CUDA Toolkit (system)

- **Path:** `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4`
- **Version:** 12.4 (`nvcc --version` confirms `V12.4.99`)
- **When needed:** native CUDA compilation (`nvcc`), Nsight profiling, or any tooling that links against the system toolkit.
- **Note:** PyTorch wheels bundle their own CUDA runtime, so the system toolkit is **not** required for inference/training inside `nma-studio-cuda`. It is still useful for profiling and native builds.

## Env topology

`nma-studio-cuda`, `comfyui-cuda` and `studio-tools` are standalone venvs — `studio-tools` built from `C:\Python314\python.exe` (3.14.x), the other two from `C:\Users\Aomega Imaging\AppData\Local\Programs\Python\Python311` (3.11.9). Canonical root: **`D:\py-envs\`**. `studio-tools` physically lives there; the two `-cuda` envs are junctions into `D:\conda-envs\` until a lock-free window allows the physical move (both spellings resolve — write `py-envs`). `D:\conda-envs\space-analyzer-cuda` is a **real conda env belonging to a different project** — never delete or modify it, and the `conda-envs` directory name is accurate only for it. There is **no conda installation** on this machine. The historical `runtime/venvs/.venvs/venv_*` 8-venv matrix was a draft plan and was never created.

> [!warning] Bare `python` is a trap
> `python` on PATH resolves to `C:\Python314\python.exe` (3.14) — it imports the backend packages and passes `ruff` but **fails pytest** and has none of the CUDA env's pinned deps. Never run repo tooling through bare `python`; use the paths above, `tools/python.cmd`, or `.python-env` (`PYTHON_ENV`). `py -V:3.11`/`py -V:3.14` select base interpreters only — still not the project envs.

## Quick Start

```powershell
# Backend — dedicated studio venv (preferred, GPU audio/3D work)
D:\py-envs\nma-studio-cuda\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8004
# or via pnpm:
pnpm dev:backend

# Fallback — local venv (CPU, no CUDA)
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8004

# Standalone tooling — Python 3.14 (no CUDA)
D:\py-envs\studio-tools\Scripts\python.exe tools\convert_blend_to_glb.py stage.blend
# or via launcher:
pwsh -NoProfile -ExecutionPolicy Bypass -File tools\run.ps1 scripts\utility\convert_lyrics_csv.py
```

## Studio Environment Details

```powershell
# Verify CUDA
D:\py-envs\nma-studio-cuda\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.version.cuda)"

# Install backend deps (requirements-torch.txt pins the Pascal-safe cu126 build)
D:\py-envs\nma-studio-cuda\Scripts\python.exe -m pip install -r packages/backend/requirements.txt
D:\py-envs\nma-studio-cuda\Scripts\python.exe -m pip install -r packages/backend/requirements-torch.txt

# Recreate from scratch (no conda needed)
py -V:3.11 -m venv D:\py-envs\nma-studio-cuda
D:\py-envs\nma-studio-cuda\Scripts\python.exe -m pip install -U pip
D:\py-envs\nma-studio-cuda\Scripts\python.exe -m pip install -r packages/backend/requirements.txt -r packages/backend/requirements-torch.txt
```

## ComfyUI

ComfyUI keeps its own runtime env (`comfyui-cuda`):

```powershell
pnpm dev:comfyui  # → scripts/manage-servers.ps1 -Action start -Services comfyui
```

## Environment Variables

| Variable | In `.python-env` / `config/settings.json` | Purpose |
|----------|-------------------------------------------|---------|
| `PYTHON_ENV` | `D:\py-envs\nma-studio-cuda\Scripts\python.exe` | Studio interpreter for backend + CUDA features |
| `COMFYUI_ENV` | `D:\py-envs\comfyui-cuda\Scripts\python.exe` | ComfyUI service interpreter |
| `TOOLS_ENV` | `D:\py-envs\studio-tools\Scripts\python.exe` | Standalone tooling interpreter (Python 3.14, no CUDA) |
| `CUDA_VERSION` | `12.6` | Torch CUDA build pin |
| `PYTORCH_VERSION` | `2.14.0+cu126` | Wheel pin |
| `COMFYUI_PATH` | `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI` | ComfyUI root |
| `OUTPUT_DIR` | `./output` | Generative outputs |
