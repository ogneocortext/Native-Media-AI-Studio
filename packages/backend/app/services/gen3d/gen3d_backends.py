"""
3D-generation backend catalogue and budget helpers.

Extracted from gen3d_service.py (T-PLT-120): the backend registry
constants and role-budget/tool helpers, verbatim. Same package depth,
so _REPO_ROOT resolution is unchanged. gen3d_service re-exports these
names for compatibility.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from ...core.config import config as app_config
from ...core.paths import comfyui_dir as _comfyui_dir

logger = logging.getLogger(__name__)

# Paths derived from app config (not hardcoded)
COMFYUI_DIR = _comfyui_dir()
COMFYUI_URL = app_config.comfyui_url
# ComfyUI writes exported meshes to its own output directory.
COMFYUI_OUTPUT_DIR = COMFYUI_DIR / "output"
OUTPUT_DIR = app_config.output_dir / "generated_3d"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# SD1.5 checkpoint used to generate an image that Hunyuan3D-2mini conditions on
# (Hunyuan3D is image-to-3D; the model node REQUIRES an IMAGE input).
SD_CHECKPOINT = "v1-5-pruned-emaonly.safetensors"

# Model backends available for 8GB VRAM.
# Each backend specifies the model path, expected node names, and VRAM budget.
MODEL_BACKENDS = {
    "hunyuan3d_2mini": {
        "name": "Hunyuan3D-2mini",
        "vram_gb": 5,
        "speed_s": "30-60",
        "quality": "Very good",
        "description": "0.6B parameter image-to-shape. Geometry only. Fastest Hunyuan variant.",
        "checkpoint_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini/model.fp16.safetensors",
        "diffusion_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini/model.fp16.safetensors",
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": True,
        "supports_kijai": True,
        "octree_resolution": 256,
        "num_chunks": 8000,
        "target_faces": 30000,
    },
    "hunyuan3d_2mini_fast": {
        "name": "Hunyuan3D-2mini Fast",
        "vram_gb": 5,
        "speed_s": "20-40",
        "quality": "Very good (distilled)",
        "description": "0.6B distilled variant — fewer steps for faster iteration. Geometry only.",
        "checkpoint_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini-fast/model.fp16.safetensors",
        "diffusion_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini-fast/model.fp16.safetensors",
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": True,
        "supports_kijai": True,
        "octree_resolution": 256,
        "num_chunks": 8000,
        "target_faces": 30000,
    },
    "hunyuan3d_2mini_turbo": {
        "name": "Hunyuan3D-2mini Turbo",
        "vram_gb": 5,
        "speed_s": "10-25",
        "quality": "Good (heavily distilled)",
        "description": "0.6B turbo-distilled variant — fewest steps, fastest drafts. Geometry only.",
        "checkpoint_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini-turbo/model.fp16.safetensors",
        "diffusion_subpath": "hunyuan3d-2mini/hunyuan3d-dit-v2-mini-turbo/model.fp16.safetensors",
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": True,
        "supports_kijai": True,
        "octree_resolution": 256,
        "num_chunks": 8000,
        "target_faces": 30000,
    },
    "hunyuan3d_2mv": {
        "name": "Hunyuan3D-2mv",
        "vram_gb": 6,
        "speed_s": "60-120",
        "quality": "Excellent (multi-view)",
        "description": "1.1B parameter multi-view image-to-shape. Geometry only. Better unseen-side accuracy.",
        "checkpoint_subpath": "hunyuan3d-2mv/hunyuan3d-dit-v2-mv/model.fp16.safetensors",
        "diffusion_subpath": "hunyuan3d-2mv/hunyuan3d-dit-v2-mv/model.fp16.safetensors",
        "supports_texture": False,
        "supports_multiview": True,
        "supports_native": True,
        "supports_kijai": True,
        "octree_resolution": 256,
        "num_chunks": 10000,
        "target_faces": 30000,
    },
    "triposr": {
        "name": "TripoSR",
        "vram_gb": 6,
        "speed_s": "5-30",
        "quality": "Good",
        "description": "Single-pass feedforward 3D reconstruction. Fastest option. Vertex-colored mesh.",
        "checkpoint_subpath": "triposr.ckpt",
        "diffusion_subpath": None,
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": False,
        "supports_kijai": False,
        "octree_resolution": None,
        "num_chunks": None,
        "target_faces": 50000,
    },
    "stable_fast_3d": {
        "name": "Stable Fast 3D",
        "vram_gb": 6,
        "speed_s": "2-5",
        "quality": "Good+ (UV unwrapped)",
        "description": "Fast textured mesh with UV unwrapping. Based on TripoSR with explicit UV optimization.",
        "checkpoint_subpath": "stable-fast-3d/model.safetensors",
        "diffusion_subpath": None,
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": False,
        "supports_kijai": False,
        "octree_resolution": None,
        "num_chunks": None,
        "target_faces": 50000,
    },
    "point_e": {
        "name": "Point-E",
        "vram_gb": 5,
        "speed_s": "30-60",
        "quality": "Prototype (point cloud)",
        "description": "OpenAI point-cloud diffusion model. MIT license. Lightweight educational/prototyping tool.",
        "checkpoint_subpath": "point-e/base-40M/model.safetensors",
        "diffusion_subpath": None,
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": False,
        "supports_kijai": False,
        "octree_resolution": None,
        "num_chunks": None,
        "target_faces": 10000,
    },
    "shap_e": {
        "name": "Shap-E",
        "vram_gb": 6,
        "speed_s": "60-120",
        "quality": "Prototype (implicit mesh)",
        "description": "OpenAI implicit-function generator. MIT license. Textured mesh extraction.",
        "checkpoint_subpath": "shap-e/model.safetensors",
        "diffusion_subpath": None,
        "supports_texture": False,
        "supports_multiview": False,
        "supports_native": False,
        "supports_kijai": False,
        "octree_resolution": None,
        "num_chunks": None,
        "target_faces": 15000,
    },
}

# Default backend for new requests
DEFAULT_BACKEND = "hunyuan3d_2mini"

# Asset-budget roles (T-VID-12): hero/mid/background/far caps from
# config/asset-budgets.json. A request may pass role=...; the role's
# max_triangles becomes the decimation ceiling and max_texture_px the
# ingest resize cap. No role -> legacy per-backend target_faces.
_REPO_ROOT = Path(__file__).resolve().parents[5]
_BUDGETS_PATH = _REPO_ROOT / "config" / "asset-budgets.json"
_VALID_ROLES = ("hero", "mid", "background", "far")


def _role_budget(role: str | None) -> dict[str, Any] | None:
    if not role:
        return None
    try:
        budgets = json.loads(_BUDGETS_PATH.read_text(encoding="utf-8"))
        entry = budgets["roles"][role]
    except (OSError, json.JSONDecodeError, KeyError):
        return None
    return entry


def _extract_marker_json(stdout: str, marker: str) -> dict[str, Any] | None:
    """Pull a ``<marker> {json}`` line out of a tool's noisy stdout."""
    for line in reversed((stdout or "").splitlines()):
        idx = line.find(marker + " ")
        if idx < 0:
            continue
        try:
            return json.loads(line[idx + len(marker) + 1 :])
        except json.JSONDecodeError:
            continue
    return None


def _run_tool(script: str, argv: list[str], timeout: int) -> dict[str, Any]:
    """Run a repo tool script; never raises — returns {ok, stdout, stderr}."""
    import subprocess
    import sys

    try:
        proc = subprocess.run(
            [sys.executable, str(_REPO_ROOT / "tools" / script), *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return {
            "ok": proc.returncode == 0,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
        }
    except Exception as e:  # noqa: BLE001 - tool failure must not fail generation
        return {"ok": False, "stdout": "", "stderr": str(e)}


# ComfyUI node classes each backend's workflows depend on. Startup checks
# verify these are actually registered (custom node pack installed AND
# importing cleanly) so a broken pack surfaces as "backend unavailable"
# with a clear log line instead of failing mid-job with a node-not-found
# error from ComfyUI.
# Backends that run the Hy3D wrapper node chain (DiT + bundled VAE in one
# safetensors). The 2mini fast/turbo distilled variants share the same nodes.
HY3D_BACKENDS = frozenset(
    {
        "hunyuan3d_2mini",
        "hunyuan3d_2mini_fast",
        "hunyuan3d_2mini_turbo",
        "hunyuan3d_2mv",
    }
)

REQUIRED_NODES = {
    "hunyuan3d_2mini": ("Hy3DModelLoader", "Hy3DGenerateMesh", "Hy3DVAEDecode", "Hy3DExportMesh"),
    "hunyuan3d_2mini_fast": (
        "Hy3DModelLoader",
        "Hy3DGenerateMesh",
        "Hy3DVAEDecode",
        "Hy3DExportMesh",
    ),
    "hunyuan3d_2mini_turbo": (
        "Hy3DModelLoader",
        "Hy3DGenerateMesh",
        "Hy3DVAEDecode",
        "Hy3DExportMesh",
    ),
    "hunyuan3d_2mv": (
        "Hy3DModelLoader",
        "Hy3DGenerateMeshMultiView",
        "Hy3DVAEDecode",
        "Hy3DExportMesh",
    ),
    "triposr": ("TripoSRModelLoader", "TripoSRSampler", "ExportMeshGLB"),
    "stable_fast_3d": ("Comfy3DLoadSF3DModel", "Comfy3DStableFast3D"),
    "point_e": ("PointETextTo3D", "PointECloudToMesh"),
    "shap_e": ("ShapETextTo3D", "ShapEMeshExtract"),
}
