"""
3D asset generation service.

Provides text-to-3D and image-to-3D generation using multiple backends
appropriate for the GTX 1070 Ti (8GB VRAM, sm_61):

Image-to-3D backends (require reference image):
- **Hunyuan3D-2mini** (geometry, ~5GB) -- native ComfyUI or Kijai wrapper
- **Hunyuan3D-2mv** (geometry, ~6GB) -- native ComfyUI multi-view
- **TripoSR** (geometry, ~4GB) -- fastest, ComfyUI-3D-Pack
- **Stable Fast 3D** (geometry+UV, ~6GB) -- ComfyUI-3D-Pack

Text-to-3D backends (no reference image needed):
- **Point-E** (point cloud, ~4-6GB) -- OpenAI, MIT license
- **Shap-E** (implicit mesh, ~6-8GB) -- OpenAI, MIT license
- **Hunyuan3D-2mini via 2-stage** (text->SDXL->3D, ~9-10GB total) -- tight on 8GB
- **Hunyuan3D-2GP** (text->3D, <6GB) -- DeepBeepMeep standalone app, NOT a ComfyUI node

PyTorch 2.14.0+cu126 is the LAST prebuilt wheel supporting Pascal (sm_61).
From 2.15 onward, must build from source or stay on 2.14.
"""

from __future__ import annotations

import json
import logging
import operator
import shutil
import time
import urllib.request
from pathlib import Path
from typing import Any

from ...core.config import (
    config as app_config,  # noqa: E402 - must be after logger for import order
)
from ...core.paths import comfyui_dir as _comfyui_dir  # noqa: E402 - path helper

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
        return {"ok": proc.returncode == 0, "stdout": proc.stdout or "", "stderr": proc.stderr or ""}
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


class Gen3DService:
    """Generate 3D assets from text or image prompts using ComfyUI + multiple backends.

    Supports backends appropriate for 8GB VRAM (GTX 1070 Ti, sm_61):
    - hunyuan3d_2mini: geometry via native ComfyUI or Kijai wrapper (~5 GB)
    - hunyuan3d_2mv: multi-view geometry via native ComfyUI (~6 GB)
    - triposr: ultra-fast feedforward mesh (~4 GB)
    - stable_fast_3d: fast mesh with UVs (~6 GB)
    - point_e: lightweight point-cloud diffusion (~5 GB, MIT)
    - shap_e: implicit-function mesh generator (~6 GB, MIT)
    - hunyuan3d_2gp: external standalone text-to-3D app (<6 GB, DeepBeepMeep fork)

    PyTorch 2.14.0+cu126 is the LAST prebuilt wheel supporting Pascal (sm_61).
    From 2.15 onward, must build from source or stay on 2.14.
    """

    def __init__(self, backend: str = DEFAULT_BACKEND):
        self.backend = backend if backend in MODEL_BACKENDS else DEFAULT_BACKEND
        backend_info = MODEL_BACKENDS[self.backend]
        self.backend_name = backend_info["name"]
        self.octree_resolution = backend_info.get("octree_resolution") or 256
        self.num_chunks = backend_info.get("num_chunks") or 8000
        self.target_faces = backend_info.get("target_faces") or 30000

        # Resolve model path for availability check
        if self.backend in HY3D_BACKENDS:
            subpath = backend_info["diffusion_subpath"] or backend_info["checkpoint_subpath"]
            self.model_dir = COMFYUI_DIR / "models" / "diffusion_models" / subpath
        elif self.backend == "triposr":
            # The real TripoSR download is a single checkpoint file
            # (checkpoints/triposr.ckpt); older docs used a triposr/ dir.
            ckpt_file = COMFYUI_DIR / "models" / "checkpoints" / "triposr.ckpt"
            self.model_dir = (
                ckpt_file
                if ckpt_file.exists()
                else COMFYUI_DIR / "models" / "checkpoints" / "triposr"
            )
        elif self.backend == "stable_fast_3d":
            self.model_dir = COMFYUI_DIR / "models" / "checkpoints" / "stable-fast-3d"
        elif self.backend == "point_e":
            self.model_dir = COMFYUI_DIR / "models" / "checkpoints" / "point-e"
        elif self.backend == "shap_e":
            self.model_dir = COMFYUI_DIR / "models" / "checkpoints" / "shap-e"
        else:
            self.model_dir = None

        self.available = self._check_comfyui()
        if self.available and self.model_dir and not self.model_dir.exists():
            logger.warning("3D model missing for backend '%s': %s", self.backend, self.model_dir)
            self.available = False
        if self.available:
            missing_nodes = self._missing_required_nodes()
            if missing_nodes:
                logger.warning(
                    "3D backend '%s' unavailable: ComfyUI node classes not registered "
                    "(custom node pack missing or import failed): %s",
                    self.backend,
                    ", ".join(missing_nodes),
                )
                self.available = False
        if self.available:
            logger.info("3D generation service ready: %s via ComfyUI", self.backend_name)
        else:
            logger.warning(
                "3D generation unavailable: backend=%s comfyui=%s model_exists=%s",
                self.backend,
                self.available,
                self.model_dir.exists() if self.model_dir else "n/a",
            )

    def _check_comfyui(self) -> bool:
        """Check if ComfyUI is running and accessible."""
        try:
            req = urllib.request.Request(f"{COMFYUI_URL}/system_stats")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _missing_required_nodes(self) -> list[str]:
        """Return REQUIRED_NODES classes that ComfyUI has not registered.

        Queries the lightweight per-node ``/object_info/<name>`` endpoint
        (404/connection error = not registered). Returns [] when the check
        cannot be performed so a transient ComfyUI hiccup does not block
        an otherwise-working backend.
        """
        required = REQUIRED_NODES.get(self.backend)
        if not required:
            return []
        missing: list[str] = []
        for node in required:
            try:
                req = urllib.request.Request(f"{COMFYUI_URL}/object_info/{node}")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status != 200:
                        missing.append(node)
            except Exception:
                missing.append(node)
        return missing

    async def generate_from_text(
        self,
        prompt: str,
        output_name: str | None = None,
        steps: int = 15,
        seed: int = 42,
        cfg: float = 7.0,
        backend: str = DEFAULT_BACKEND,
        role: str | None = None,
    ) -> dict[str, Any]:
        """Generate a 3D model from a text prompt.

        Args:
            prompt: Text description of the 3D object.
            output_name: Optional filename (without extension).
            steps: Diffusion steps (lower = faster, 10-20 typical).
            seed: Random seed for reproducibility.
            backend: Model backend override (hunyuan3d_2mini, hunyuan3d_2mv, triposr, stable_fast_3d).
            role: Asset-budget role (hero|mid|background|far) — selects the
                decimation ceiling, texture cap, and budget report (T-VID-12).

        Returns:
            Dict with 'success', 'model_path', 'preview_path', 'metadata'.
        """
        if backend != self.backend:
            # Spin up a fresh service instance for the requested backend
            svc = Gen3DService(backend=backend)
            if not svc.available:
                return {"success": False, "error": f"Backend '{backend}' not available"}
            # Pass the child's normalized backend — omitting it defaults to
            # DEFAULT_BACKEND, which != svc.backend and recurses into another
            # wrapper that silently builds the default backend's workflow.
            return await svc.generate_from_text(
                prompt, output_name, steps, seed, cfg, backend=svc.backend, role=role
            )

        if not self.available:
            return {"success": False, "error": "3D generation service not available"}

        import random as _rand
        import time as _time

        # ensure unique, filesystem-safe name -- previous truncated to 30 chars caused 4 identical prefixes
        base = self._sanitize_name(output_name or prompt[:40]) or "gen3d"
        # add seed + timestamp nonce to avoid Collisions when same prompt reused with same seed
        nonce = f"{seed}_{int(_time.time()) % 10000}_{_rand.randint(100, 999)}"
        output_name = f"{base}_{nonce}"
        output_path = OUTPUT_DIR / f"{output_name}.glb"

        try:
            # VRAM Management: Offload Ollama before 3D generation
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            logger.info("VRAM pre-3d generation: %s", vram_result)

            try:
                # Build workflow for text-to-3D via Kijai Wrapper
                workflow = self._build_text23d_workflow(prompt, output_name, steps, seed, cfg)
                result = await self._submit_workflow(workflow, output_path, role=role)
                return result
            finally:
                # VRAM Management: Reload Ollama after 3D generation
                vram_cleanup = await vram_manager.end_3d_generation()
                logger.info("VRAM post-3d generation: %s", vram_cleanup)

        except Exception as e:
            logger.error("3D generation failed: %s", e, exc_info=True)
            # Ensure Ollama is reloaded even on error
            from ..vram_manager import vram_manager

            await vram_manager.end_3d_generation()
            return {"success": False, "error": str(e)}

    async def generate_from_image(
        self,
        image_path: str,
        output_name: str | None = None,
        steps: int = 15,
        backend: str = DEFAULT_BACKEND,
        role: str | None = None,
    ) -> dict[str, Any]:
        """Generate a 3D model from an input image.

        Args:
            image_path: Path to the input image.
            output_name: Optional filename (without extension).
            steps: Diffusion steps.
            backend: Model backend override.

        Returns:
            Dict with 'success', 'model_path', 'preview_path', 'metadata'.
        """
        if backend != self.backend:
            svc = Gen3DService(backend=backend)
            if not svc.available:
                return {"success": False, "error": f"Backend '{backend}' not available"}
            return await svc.generate_from_image(
                image_path, output_name, steps, backend=svc.backend, role=role
            )

        if not self.available:
            return {"success": False, "error": "3D generation service not available"}

        output_name = output_name or f"img3d_{Path(image_path).stem}"
        output_path = OUTPUT_DIR / f"{output_name}.glb"

        try:
            # VRAM Management: Offload Ollama before 3D generation
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            logger.info("VRAM pre-3d generation: %s", vram_result)

            try:
                workflow = self._build_image23d_workflow(image_path, output_name, steps)
                # The reference image doubles as the T1 concept image for the
                # texture stage (docs/knowledge-library/texture-generation-stage-...).
                result = await self._submit_workflow(
                    workflow,
                    output_path,
                    role=role,
                    concept_path=str(Path(image_path).resolve()),
                )
                return result
            finally:
                # VRAM Management: Reload Ollama after 3D generation
                vram_cleanup = await vram_manager.end_3d_generation()
                logger.info("VRAM post-3d generation: %s", vram_cleanup)

        except Exception as e:
            logger.error("Image-to-3D generation failed: %s", e, exc_info=True)
            # Ensure Ollama is reloaded even on error
            from ..vram_manager import vram_manager

            await vram_manager.end_3d_generation()
            return {"success": False, "error": str(e)}

    def _sanitize_name(self, name: str) -> str:
        """Return a filesystem/prefix-safe token (alphanumeric, '-', '_')."""
        import re

        return re.sub(r"[^A-Za-z0-9\-_]", "_", name)[:64] or "gen3d"

    # Quality knobs for the 8GB GTX 1070 Ti. These are tuned for the fast variant:
    # lower octree resolution + fewer chunks + reduced SD steps keep decode under ~6.5GB.
    OCTREE_RESOLUTION = 256
    NUM_CHUNKS = 8_000
    # Target face count for the post-process decimate pass.
    TARGET_FACES = 30_000

    def _build_text23d_workflow(
        self,
        prompt: str,
        output_name: str,
        steps: int,
        seed: int,
        cfg: float = 7.0,
    ) -> dict[str, Any]:
        """Build a ComfyUI workflow for text-to-3D.

        Dispatches to the appropriate workflow builder based on the selected backend.
        """
        proc_output_name = self._sanitize_name(output_name)

        if self.backend in HY3D_BACKENDS:
            return self._build_hunyuan_text23d_workflow(prompt, proc_output_name, steps, seed, cfg)
        elif self.backend == "triposr":
            # TripoSR is image-only; first render a concept image, then generate 3D
            return self._build_triposr_text23d_workflow(prompt, proc_output_name, seed)
        elif self.backend == "stable_fast_3d":
            return self._build_sf3d_text23d_workflow(prompt, proc_output_name, seed)
        elif self.backend == "point_e":
            return self._build_point_e_workflow(prompt, proc_output_name, seed)
        elif self.backend == "shap_e":
            return self._build_shap_e_workflow(prompt, proc_output_name, seed)
        else:
            raise ValueError(f"Unsupported backend for text-to-3D: {self.backend}")

    def _build_hunyuan_text23d_workflow(
        self,
        prompt: str,
        output_name: str,
        steps: int,
        seed: int,
        cfg: float = 7.0,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow: SD1.5 text-to-image, then Hunyuan3D image-to-mesh.

        Hunyuan3D-2mini is an image-to-3D model -- its Hy3DGenerateMesh node requires an
        IMAGE input (verified against the live node schema). So for a text prompt we first
        render a 512x512 concept image with the local SD1.5 checkpoint, then feed that
        image into the Hunyuan3D wrapper chain.

        After the VAE decode we run the documented post-process chain
        (Hy3DPostprocessMesh -> Hy3DMeshUVWrap) so the exported GLB carries smooth
        normals and UVs instead of being a raw, untextured octree voxel mesh.
        """
        backend_info = MODEL_BACKENDS[self.backend]
        model_path = backend_info["diffusion_subpath"] or backend_info["checkpoint_subpath"]

        # Hunyuan expects isolated object on white background -- add hint if missing (helps avoid alien blob)
        enhanced_prompt = prompt
        if "white background" not in prompt.lower() and "isolated" not in prompt.lower():
            enhanced_prompt = f"{prompt}, white background, isolated object, centered, product photo, studio lighting"

        return {
            "1": {
                "class_type": "Hy3DModelLoader",
                # Hy3DModelLoader's dropdown lists OS-native paths (backslashes
                # on Windows); forward slashes fail prompt validation.
                "inputs": {"model": model_path.replace("/", "\\")},
            },
            # --- Stage 1: text -> image (SD1.5, 512x512) ---
            "2": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": SD_CHECKPOINT},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": enhanced_prompt, "clip": ["2", 1]},
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "blurry, lowres, jpeg artifacts, cartoon, illustration, text, watermark",
                    "clip": ["2", 1],
                },
            },
            "5": {
                "class_type": "EmptyLatentImage",
                "inputs": {"width": 512, "height": 512, "batch_size": 1},
            },
            "6": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 16,
                    "cfg": cfg,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["2", 0],
                    "positive": ["3", 0],
                    "negative": ["4", 0],
                    "latent_image": ["5", 0],
                },
            },
            "7": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["6", 0], "vae": ["2", 2]},
            },
            # --- Stage 2: image -> 3D mesh (Hunyuan3D) ---
            "8": (
                {
                    "class_type": "Hy3DGenerateMeshMultiView",
                    "inputs": {
                        "pipeline": ["1", 0],
                        "front": ["7", 0],
                        "guidance_scale": 5.5,
                        "steps": steps,
                        "seed": seed,
                    },
                }
                if self.backend == "hunyuan3d_2mv"
                else {
                    "class_type": "Hy3DGenerateMesh",
                    "inputs": {
                        "pipeline": ["1", 0],
                        "image": ["7", 0],
                        "guidance_scale": 5.5,
                        "steps": steps,
                        "seed": seed,
                    },
                }
            ),
            "9": {
                "class_type": "Hy3DVAEDecode",
                "inputs": {
                    "latents": ["8", 0],
                    "vae": ["1", 1],
                    "box_v": 1.01,
                    "octree_resolution": self.octree_resolution,
                    "num_chunks": self.num_chunks,
                    "mc_level": 0,
                    "mc_algo": "mc",
                },
            },
            # --- Stage 3: post-process the raw octree mesh ---
            "11": {
                "class_type": "Hy3DPostprocessMesh",
                "inputs": {
                    "trimesh": ["9", 0],
                    "remove_floaters": True,
                    "remove_degenerate_faces": True,
                    "reduce_faces": True,
                    "max_facenum": self.target_faces,
                    "smooth_normals": True,
                },
            },
            "12": {
                "class_type": "Hy3DMeshUVWrap",
                "inputs": {"trimesh": ["11", 0]},
            },
            "13": {
                "class_type": "Hy3DExportMesh",
                "inputs": {
                    "trimesh": ["12", 0],
                    "filename_prefix": f"3d/{output_name}",
                    "file_format": "glb",
                },
            },
            # Save the stage-1 concept image so the texture stage (T1) can
            # project it onto the mesh. Captured from history outputs.
            "14": {
                "class_type": "SaveImage",
                "inputs": {
                    "images": ["7", 0],
                    "filename_prefix": f"concept/{output_name}",
                },
            },
        }

    def _build_triposr_text23d_workflow(
        self,
        prompt: str,
        output_name: str,
        seed: int,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow: SD1.5 text-to-image, then TripoSR image-to-mesh."""
        enhanced_prompt = prompt
        if "white background" not in prompt.lower():
            enhanced_prompt = (
                f"{prompt}, white background, isolated object, centered, product photo"
            )

        return {
            # Stage 1: text -> image (SD1.5)
            "1": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": SD_CHECKPOINT},
            },
            "2": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": enhanced_prompt, "clip": ["1", 1]},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "blurry, lowres, jpeg artifacts, cartoon, illustration, text, watermark",
                    "clip": ["1", 1],
                },
            },
            "4": {
                "class_type": "EmptyLatentImage",
                "inputs": {"width": 512, "height": 512, "batch_size": 1},
            },
            "5": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 16,
                    "cfg": 7.0,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "latent_image": ["4", 0],
                },
            },
            "6": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["5", 0], "vae": ["1", 2]},
            },
            # Stage 2: TripoSR image -> mesh (Flowty-TripoSR node pack)
            "7": {
                "class_type": "TripoSRModelLoader",
                "inputs": {"model": "triposr.ckpt", "chunk_size": 8192},
            },
            "8": {
                "class_type": "TripoSRSampler",
                "inputs": {
                    "model": ["7", 0],
                    "reference_image": ["6", 0],
                    "geometry_resolution": 256,
                    "threshold": 25.0,
                },
            },
            "9": {
                "class_type": "ExportMeshGLB",
                "inputs": {
                    "mesh": ["8", 0],
                    "filename_prefix": f"3d/{output_name}",
                },
            },
            # Save the stage-1 concept image for the T1 texture stage.
            "10": {
                "class_type": "SaveImage",
                "inputs": {
                    "images": ["6", 0],
                    "filename_prefix": f"concept/{output_name}",
                },
            },
        }

    def _build_sf3d_text23d_workflow(
        self,
        prompt: str,
        output_name: str,
        seed: int,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow: SD1.5 text-to-image, then StableFast3D image-to-mesh."""
        enhanced_prompt = prompt
        if "white background" not in prompt.lower():
            enhanced_prompt = (
                f"{prompt}, white background, isolated object, centered, product photo"
            )

        return {
            # Stage 1: text -> image (SD1.5)
            "1": {
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": SD_CHECKPOINT},
            },
            "2": {
                "class_type": "CLIPTextEncode",
                "inputs": {"text": enhanced_prompt, "clip": ["1", 1]},
            },
            "3": {
                "class_type": "CLIPTextEncode",
                "inputs": {
                    "text": "blurry, lowres, jpeg artifacts, cartoon, illustration, text, watermark",
                    "clip": ["1", 1],
                },
            },
            "4": {
                "class_type": "EmptyLatentImage",
                "inputs": {"width": 512, "height": 512, "batch_size": 1},
            },
            "5": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": 16,
                    "cfg": 7.0,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "latent_image": ["4", 0],
                },
            },
            "6": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["5", 0], "vae": ["1", 2]},
            },
            # Stage 2: StableFast3D image -> mesh
            "7": {
                "class_type": "Comfy3DLoadSF3DModel",
                "inputs": {"model_name": "stable-fast-3d"},
            },
            "8": {
                "class_type": "Comfy3DStableFast3D",
                "inputs": {
                    "sf3d_model": ["7", 0],
                    "image": ["6", 0],
                    "resolution": 512,
                    "mesh_format": "glb",
                },
            },
            "9": {
                "class_type": "Save3DModel",
                "inputs": {
                    "mesh": ["8", 0],
                    "filename_prefix": f"3d/{output_name}",
                    "format": "glb",
                },
            },
            # Save the stage-1 concept image for the T1 texture stage.
            "10": {
                "class_type": "SaveImage",
                "inputs": {
                    "images": ["6", 0],
                    "filename_prefix": f"concept/{output_name}",
                },
            },
        }

    def _build_point_e_workflow(
        self,
        prompt: str,
        output_name: str,
        seed: int,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow for Point-E text-to-3D.

        Point-E generates point clouds from text prompts directly (no image stage).
        Requires the openai/point-e ComfyUI custom node.
        """
        return {
            "1": {
                "class_type": "PointETextTo3D",
                "inputs": {
                    "text": prompt,
                    "seed": seed,
                    "guidance_scale": 1.5,
                    "num_inference_steps": 64,
                },
            },
            "2": {
                "class_type": "PointECloudToMesh",
                "inputs": {
                    "point_cloud": ["1", 0],
                    "smoothing": True,
                },
            },
            "3": {
                "class_type": "Save3DModel",
                "inputs": {
                    "mesh": ["2", 0],
                    "filename_prefix": f"3d/{output_name}",
                    "format": "glb",
                },
            },
        }

    def _build_shap_e_workflow(
        self,
        prompt: str,
        output_name: str,
        seed: int,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow for Shap-E text-to-3D.

        Shap-E generates implicit functions from text prompts directly.
        Requires the openai/shap-e ComfyUI custom node.
        """
        return {
            "1": {
                "class_type": "ShapETextTo3D",
                "inputs": {
                    "text": prompt,
                    "seed": seed,
                    "guidance_scale": 15.0,
                    "num_inference_steps": 50,
                },
            },
            "2": {
                "class_type": "ShapEMeshExtract",
                "inputs": {
                    "implicit": ["1", 0],
                    "resolution": 256,
                    "threshold": 0.0,
                },
            },
            "3": {
                "class_type": "Save3DModel",
                "inputs": {
                    "mesh": ["2", 0],
                    "filename_prefix": f"3d/{output_name}",
                    "format": "glb",
                },
            },
        }

    def _build_image23d_workflow(
        self,
        image_path: str,
        output_name: str,
        steps: int,
    ) -> dict[str, Any]:
        """Build ComfyUI workflow JSON for image-to-3D based on the selected backend."""
        # The workflow only needs the image's basename -- ComfyUI resolves it
        # against its own input directory, so stage the file there first.
        image_name = self._stage_input_image(image_path)
        proc_output_name = self._sanitize_name(output_name)

        if self.backend in HY3D_BACKENDS:
            backend_info = MODEL_BACKENDS[self.backend]
            model_path = backend_info["diffusion_subpath"] or backend_info["checkpoint_subpath"]

            return {
                "1": {
                    "class_type": "Hy3DModelLoader",
                    # Hy3DModelLoader's dropdown lists OS-native paths (backslashes
                    # on Windows); forward slashes fail prompt validation.
                    "inputs": {"model": model_path.replace("/", "\\")},
                },
                "2": {
                    "class_type": "LoadImage",
                    "inputs": {"image": image_name},
                },
                "3": (
                    {
                        "class_type": "Hy3DGenerateMeshMultiView",
                        "inputs": {
                            "pipeline": ["1", 0],
                            "front": ["2", 0],
                            "guidance_scale": 5.5,
                            "steps": steps,
                            "seed": 42,
                        },
                    }
                    if self.backend == "hunyuan3d_2mv"
                    else {
                        "class_type": "Hy3DGenerateMesh",
                        "inputs": {
                            "pipeline": ["1", 0],
                            "image": ["2", 0],
                            "guidance_scale": 5.5,
                            "steps": steps,
                            "seed": 42,
                        },
                    }
                ),
                "4": {
                    "class_type": "Hy3DVAEDecode",
                    "inputs": {
                        "latents": ["3", 0],
                        "vae": ["1", 1],
                        "box_v": 1.01,
                        "octree_resolution": self.octree_resolution,
                        "num_chunks": self.num_chunks,
                        "mc_level": 0,
                        "mc_algo": "mc",
                    },
                },
                "5": {
                    "class_type": "Hy3DPostprocessMesh",
                    "inputs": {
                        "trimesh": ["4", 0],
                        "remove_floaters": True,
                        "remove_degenerate_faces": True,
                        "reduce_faces": True,
                        "max_facenum": self.target_faces,
                        "smooth_normals": True,
                    },
                },
                "6": {
                    "class_type": "Hy3DMeshUVWrap",
                    "inputs": {"trimesh": ["5", 0]},
                },
                "7": {
                    "class_type": "Hy3DExportMesh",
                    "inputs": {
                        "trimesh": ["6", 0],
                        "filename_prefix": f"3d/{proc_output_name}",
                        "file_format": "glb",
                    },
                },
            }
        elif self.backend == "triposr":
            return {
                "1": {
                    "class_type": "LoadImage",
                    "inputs": {"image": image_name},
                },
                "2": {
                    "class_type": "TripoSRModelLoader",
                    "inputs": {"model": "triposr.ckpt", "chunk_size": 8192},
                },
                "3": {
                    "class_type": "TripoSRSampler",
                    "inputs": {
                        "model": ["2", 0],
                        "reference_image": ["1", 0],
                        "geometry_resolution": 256,
                        "threshold": 25.0,
                    },
                },
                "4": {
                    "class_type": "ExportMeshGLB",
                    "inputs": {
                        "mesh": ["3", 0],
                        "filename_prefix": f"3d/{proc_output_name}",
                    },
                },
            }
        elif self.backend == "stable_fast_3d":
            return {
                "1": {
                    "class_type": "LoadImage",
                    "inputs": {"image": image_name},
                },
                "2": {
                    "class_type": "Comfy3DLoadSF3DModel",
                    "inputs": {"model_name": "stable-fast-3d"},
                },
                "3": {
                    "class_type": "Comfy3DStableFast3D",
                    "inputs": {
                        "sf3d_model": ["2", 0],
                        "image": ["1", 0],
                        "resolution": 512,
                        "mesh_format": "glb",
                    },
                },
                "4": {
                    "class_type": "Save3DModel",
                    "inputs": {
                        "mesh": ["3", 0],
                        "filename_prefix": f"3d/{proc_output_name}",
                        "format": "glb",
                    },
                },
            }
        else:
            raise ValueError(f"Unsupported backend for image-to-3D: {self.backend}")

    def _stage_input_image(self, image_path: str) -> str:
        """Make an image file visible to ComfyUI's LoadImage node.

        Prefers the /upload/image API; falls back to copying into ComfyUI's
        input dir. Returns the filename LoadImage should reference.
        """
        src = Path(image_path)
        if not src.exists():
            raise FileNotFoundError(f"Reference image not found: {image_path}")

        boundary = "----nma3duploadboundary"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{src.name}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + src.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        try:
            req = urllib.request.Request(
                f"{COMFYUI_URL}/upload/image",
                data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode())
            name = payload.get("name")
            if name:
                sub = payload.get("subfolder") or ""
                return f"{sub}/{name}" if sub else name
        except Exception as e:
            logger.warning("ComfyUI /upload/image failed (%s); copying into input dir", e)

        dst = COMFYUI_DIR / "input" / src.name
        shutil.copy2(src, dst)
        return src.name

    def _upload_image(
        self,
        image_path: str,
        prompt_id: str,
        role: str | None = None,
        concept_path: str | None = None,
    ) -> dict[str, Any]:
        """Copy the ComfyUI-exported .glb into the backend output dir, decimate if needed, and return its path."""
        logger.info("Finalizing output: %s", image_path)
        cand = Path(image_path)
        src = cand if cand.is_absolute() and cand.exists() else COMFYUI_OUTPUT_DIR / cand
        if not src.exists():
            # Fallback: search the ComfyUI output tree for the basename
            fallback = next(COMFYUI_OUTPUT_DIR.rglob(cand.name), None)
            src = fallback or src

        if src.is_file():
            dst = OUTPUT_DIR / src.name
            try:
                shutil.copy2(src, dst)
                logger.info("Copied .glb to: %s", dst)
            except Exception as e:
                logger.warning("Could not copy .glb into outputs: %s", e)
                return {
                    "success": True,
                    "prompt_id": prompt_id,
                    "model_path": str(src),
                    "warning": f"Mesh exported but could not be copied to backend outputs: {e}",
                }

            return self._postprocess_glb(
                dst,
                role=role,
                prompt_id=prompt_id,
                apply_chrome=True,
                concept_path=concept_path,
            )
        # Source file not found -- surface what ComfyUI reported.
        logger.warning("Exported .glb not found at %s (source %s)", image_path, src)
        return {
            "success": True,
            "prompt_id": prompt_id,
            "model_path": str(OUTPUT_DIR / Path(image_path).name),
            "warning": "Mesh exported but file could not be located in backend outputs.",
        }

    def _postprocess_glb(
        self,
        dst: Path,
        role: str | None,
        prompt_id: str,
        *,
        apply_chrome: bool,
        concept_path: str | None = None,
    ) -> dict[str, Any]:
        """Decimate + texture-ingest + budget-check a finished GLB in place.

        Shared by the generation path (_upload_image) and the ingest path
        (ingest_existing_glb) so every GLB that reaches the preview canvas
        has passed the same cleanup stages.
        """
        if not self._is_valid_glb(dst):
            return {
                "success": False,
                "error": f"source asset missing or not a GLB: {dst}",
                "model_path": str(dst),
            }
        # Post-process: decimate if mesh is too large. When the request
        # carries an asset-budget role, the role's max_triangles cap is
        # the ceiling instead of the flat per-backend target (T-VID-12).
        budget = _role_budget(role)
        target_faces = (
            int(budget["max_triangles"]) if budget and budget.get("max_triangles") else self.target_faces
        )
        decimate_result = self._decimate_if_needed(dst, target_faces)
        # Apply chrome PBR if prompt looks metallic. Only for Hy3D backends —
        # their meshes are untextured gray, while TripoSR already carries
        # vertex colors that a chrome override would destroy.
        if apply_chrome:
            try:
                if self.backend in HY3D_BACKENDS and (
                    any(k in dst.name.lower() for k in ("chrome", "robot", "metal"))
                    or decimate_result.get("decimated") is not None
                ):
                    chrome_res = self._apply_chrome_material(dst)
                    if chrome_res.get("success"):
                        logger.info("Applied chrome material to %s", dst.name)
            except Exception as e:
                logger.debug("Chrome apply skipped: %s", e)

        # T0/T1 texture stage (spec: docs/knowledge-library/
        # texture-generation-stage-for-ai-generated-3d-assets-2026.md).
        # Runs AFTER decimate (UV/bake work on final polycount) and BEFORE
        # KTX2 ingest (which compresses whatever textures this stage emits).
        # Non-fatal by contract — failures are reported, never raised.
        ingest_role = role if role in _VALID_ROLES else "mid"
        texture_argv = ["glb", str(dst), "--role", ingest_role]
        if concept_path:
            texture_argv += ["--concept", str(concept_path)]
        tex = _run_tool("gen3d-texture.py", texture_argv, timeout=360)
        texture_stage: dict[str, Any] = {"ran": True, "ok": tex["ok"]}
        tex_payload = _extract_marker_json(tex["stdout"], "TEXTURE_RESULT")
        if tex_payload:
            texture_stage.update(tex_payload)
        if not tex["ok"] and "error" not in texture_stage:
            texture_stage["error"] = (tex["stderr"] or tex["stdout"])[-400:]
            logger.warning("Texture stage failed for %s: %s", dst.name, texture_stage["error"])

        # T-VID-12 ingest post-step: downscale textures to the role cap
        # and convert to KTX2 in place. Failures are reported, never fatal
        # — the mesh is still usable uncompressed.
        ingest = _run_tool(
            "ingest-texture.py",
            ["glb", str(dst), "--role", ingest_role, "--codec", "etc1s", "--out", str(dst)],
            timeout=900,
        )
        ingest_result: dict[str, Any] = {"ran": True, "ok": ingest["ok"]}
        if not ingest["ok"]:
            ingest_result["error"] = (ingest["stderr"] or ingest["stdout"])[-400:]
            logger.warning("Texture ingest failed for %s: %s", dst.name, ingest_result["error"])

        # Budget report: re-validate the final asset so generation results
        # carry PASS/FAIL evidence instead of a silent hard-coded target.
        check = _run_tool(
            "check-asset-budget.py",
            [str(dst), "--role", ingest_role, "--json"],
            timeout=120,
        )
        budget_report: dict[str, Any]
        try:
            budget_report = json.loads(check["stdout"])
        except json.JSONDecodeError:
            budget_report = {
                "verdict": "error" if not check["ok"] else "unknown",
                "detail": (check["stderr"] or check["stdout"])[-400:],
            }

        # Final integrity gate: every stage above is allowed to fail
        # non-fatally, but the returned model_path must point at a real GLB.
        # If an external process ate the file mid-pipeline (observed once on
        # the generated_3d share), recover from the decimate leftovers rather
        # than reporting a phantom success.
        recovered_from: str | None = None
        if not self._is_valid_glb(dst):
            for candidate in (
                dst.with_suffix(".decimated.glb"),
                dst.with_suffix(".original.glb"),
            ):
                if self._is_valid_glb(candidate):
                    shutil.copy2(candidate, dst)
                    recovered_from = candidate.name
                    logger.warning(
                        "Recovered %s from leftover %s after postprocess", dst.name, candidate.name
                    )
                    break
        if not self._is_valid_glb(dst):
            return {
                "success": False,
                "error": "postprocess produced no valid GLB "
                f"(decimate={decimate_result}, texture={texture_stage.get('method', 'n/a')})",
                "model_path": str(dst),
                "decimate": decimate_result,
                "texture_stage": texture_stage,
                "texture_ingest": ingest_result,
                "budget": budget_report,
                "role": role,
            }

        result: dict[str, Any] = {
            "success": True,
            "model_path": str(dst),
            "prompt_id": prompt_id,
            "decimate": decimate_result,
            "budget": budget_report,
            "texture_stage": texture_stage,
            "texture_ingest": ingest_result,
            "role": role,
        }
        if recovered_from:
            result["recovered_from"] = recovered_from
            result["warning"] = (
                f"final GLB was missing after postprocess; restored from {recovered_from}"
            )

        # Asset registry (schema v25): record the finished GLB so track↔asset
        # queries can find it. Best-effort — register_asset never raises.
        try:
            from ..asset_registry import register_asset

            register_asset(
                "model_3d",
                str(dst),
                name=dst.name,
                source="gen3d",
                meta={
                    "prompt_id": prompt_id,
                    "role": role,
                    "budget_verdict": budget_report.get("verdict"),
                    "texture_stage": texture_stage.get("method"),
                    "recovered_from": recovered_from,
                },
            )
        except Exception as e:  # noqa: BLE001 - bookkeeping must not fail generation
            logger.debug("asset registry skipped for %s: %s", dst.name, e)
        return result

    @staticmethod
    def _is_valid_glb(path: Path) -> bool:
        """True when path exists, is non-trivial, and carries the glTF magic."""
        try:
            if not path.is_file() or path.stat().st_size < 20:
                return False
            with path.open("rb") as fh:
                return fh.read(4) == b"glTF"
        except OSError:
            return False

    # Roots an ingest source path may resolve under. Anything else is rejected
    # so the endpoint can't be used to decimate arbitrary files on disk.
    _INGEST_ROOTS = (
        "packages/frontend/public",
    )

    def ingest_existing_glb(self, src: str, role: str | None = None) -> dict[str, Any]:
        """Run the generation cleanup pipeline on an existing GLB/GLTF.

        Covers assets produced outside the generate flow (experiments,
        downloads, hand-built meshes). The source is copied into
        OUTPUT_DIR under a sanitized ``ingest_`` name so the original is
        never modified; the copy then goes through decimate -> KTX2 texture
        ingest -> asset-budget validation, same as a fresh generation.
        """
        src_path = Path(src)
        if not src_path.is_absolute():
            src_path = _REPO_ROOT / src_path
        try:
            resolved = src_path.resolve()
        except OSError:
            return {"success": False, "error": "path could not be resolved"}

        allowed_roots = [
            (_REPO_ROOT / rel).resolve() for rel in self._INGEST_ROOTS
        ] + [app_config.output_dir.resolve(), COMFYUI_OUTPUT_DIR.resolve()]
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            return {
                "success": False,
                "error": "path is outside the allowed asset roots "
                f"({', '.join(str(r) for r in allowed_roots)})",
            }
        if resolved.suffix.lower() not in {".glb", ".gltf"} or not resolved.is_file():
            return {"success": False, "error": "source is not a .glb/.gltf file"}

        import subprocess

        # Sketchfab-style imports all share the stem "scene" — disambiguate
        # with the parent directory so ingested assets stay identifiable.
        stem = resolved.stem
        if stem.lower() in {"scene", "asset", "model", "mesh"}:
            stem = f"{resolved.parent.name}_{stem}"
        dst = OUTPUT_DIR / f"ingest_{self._sanitize_name(stem)}_{int(time.time())}.glb"
        if resolved.suffix.lower() == ".gltf":
            # A .gltf is JSON referencing external .bin/texture files — copying
            # just it produces a broken GLB. gltf-transform `copy` resolves
            # the external resources and writes a self-contained .glb.
            pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
            if not pnpm:
                return {"success": False, "error": "pnpm not found; cannot convert .gltf to .glb"}
            conv = subprocess.run(
                [pnpm, "dlx", "@gltf-transform/cli@4.5.1", "copy", str(resolved), str(dst)],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
            if conv.returncode != 0 or not dst.is_file():
                return {
                    "success": False,
                    "error": "gltf->glb conversion failed: "
                    + (conv.stderr or conv.stdout or "unknown")[-300:],
                }
        else:
            try:
                shutil.copy2(resolved, dst)
            except OSError as e:
                return {"success": False, "error": f"could not stage source: {e}"}

        # Chrome auto-apply is name-triggered only for ingested assets — the
        # generation path's blanket 'any decimated mesh' rule would repaint
        # vertex-colored imports.
        apply_chrome = any(k in dst.name.lower() for k in ("chrome", "robot", "metal"))
        result = self._postprocess_glb(
            dst, role=role, prompt_id="ingest", apply_chrome=apply_chrome
        )
        result["source"] = str(resolved)
        return result

    def _decimate_if_needed(self, glb_path: Path, target_faces: int = 50000) -> dict:
        """Decimate a GLB mesh if it exceeds the target face count.
        Uses Blender's Python API to reduce polygon count for manageable file sizes.
        """
        try:
            import subprocess

            blender_exe = app_config.blender_exe
            script_path = Path(__file__).parent / "decimate_glb.py"

            if not blender_exe:
                return {"decimated": False, "reason": "blender_not_found"}
            if not script_path.exists():
                logger.warning("Decimation script not found: %s", script_path)
                return {"decimated": False, "reason": "script_not_found"}

            # Create temp output path
            temp_output = glb_path.with_suffix(".decimated.glb")

            result = subprocess.run(
                [
                    blender_exe,
                    "--background",
                    "--python",
                    str(script_path),
                    "--",
                    str(glb_path),
                    str(temp_output),
                    str(target_faces),
                ],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=180,  # 3 minutes max for large meshes
            )

            if result.returncode == 0 and temp_output.exists():
                # Replace original with decimated version
                original_size = glb_path.stat().st_size
                temp_size = temp_output.stat().st_size

                if temp_size < original_size:
                    # Backup original and replace
                    backup_path = glb_path.with_suffix(".original.glb")
                    if not backup_path.exists():
                        glb_path.rename(backup_path)
                    temp_output.rename(glb_path)

                    logger.info(
                        "Decimated %s: %.1fMB -> %.1fMB",
                        glb_path.name,
                        original_size / 1024 / 1024,
                        glb_path.stat().st_size / 1024 / 1024,
                    )
                    return {
                        "decimated": True,
                        "original_size_mb": round(original_size / 1024 / 1024, 1),
                        "final_size_mb": round(glb_path.stat().st_size / 1024 / 1024, 1),
                    }
                else:
                    # Decimated version is larger (shouldn't happen often)
                    temp_output.unlink(missing_ok=True)
                    return {"decimated": False, "reason": "decimated_larger"}
            else:
                logger.warning(
                    "Decimation failed: %s", result.stderr[:500] if result.stderr else "unknown"
                )
                return {"decimated": False, "reason": "blender_error"}

        except subprocess.TimeoutExpired:
            logger.warning("Decimation timed out for %s", glb_path.name)
            return {"decimated": False, "reason": "timeout"}
        except Exception as e:
            logger.warning("Decimation error for %s: %s", glb_path.name, e)
            return {"decimated": False, "reason": str(e)}

    def _apply_chrome_material(self, glb_path: Path) -> dict:
        """Apply chrome PBR material to an untextured GLB (fast variant is always gray)."""
        try:
            import subprocess

            blender_exe = app_config.blender_exe
            script_path = Path(__file__).parent / "apply_chrome.py"
            if not blender_exe or not script_path.exists():
                return {"success": False, "reason": "blender_or_script_not_found"}
            tmp = glb_path.with_suffix(".chrome.glb")
            result = subprocess.run(
                [
                    blender_exe,
                    "--background",
                    "--python",
                    str(script_path),
                    "--",
                    str(glb_path),
                    str(tmp),
                ],
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0 and tmp.exists():
                # replace original with chromed version
                tmp.replace(glb_path)
                return {"success": True}
            return {"success": False, "reason": result.stderr[:500] if result.stderr else "unknown"}
        except Exception as e:
            return {"success": False, "reason": str(e)}

    async def _submit_workflow(
        self,
        workflow: dict[str, Any],
        output_path: Path,
        role: str | None = None,
        concept_path: str | None = None,
    ) -> dict[str, Any]:
        """Submit a workflow to ComfyUI and wait for completion.

        Uses async polling so the event loop stays responsive. The Hy3DExportMesh
        node writes the GLB to disk but returns empty outputs in the history, so we
        also poll the ComfyUI output directory for new .glb files matching the
        expected filename prefix.
        """
        import asyncio
        import time
        import urllib.request

        # Submit workflow
        prompt_data = {"prompt": workflow}
        req = urllib.request.Request(
            f"{COMFYUI_URL}/prompt",
            data=json.dumps(prompt_data).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        t_submit = time.time()
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode())

        if "prompt_id" not in result:
            return {"success": False, "error": f"Failed to submit workflow: {result}"}

        prompt_id = result["prompt_id"]
        submit_done = time.time()

        from .. import comfy_jobs

        comfy_jobs.register("gen3d", prompt_id)
        comfy_jobs.spawn_watcher("gen3d", prompt_id, COMFYUI_URL)
        # First poll that sees the prompt in queue_running marks execution start;
        # history presence marks execution end. Both drive the timing breakdown.
        exec_start: float | None = None
        exec_end: float | None = None
        logger.info("3D generation workflow submitted: %s", prompt_id)

        # Determine the expected filename prefix from the workflow. Any export
        # node (Hy3DExportMesh, ExportMeshGLB, ...) carries it as an input.
        expected_prefix = None
        for node in workflow.values():
            # SaveImage nodes also carry filename_prefix (concept/...) —
            # only mesh-export nodes count for GLB polling.
            if node.get("class_type") == "SaveImage":
                continue
            prefix = node.get("inputs", {}).get("filename_prefix")
            if isinstance(prefix, str) and prefix:
                expected_prefix = prefix
                break

        max_wait = 900  # 15 minutes (SD image stage + Hunyuan mesh + export)
        start = time.time()
        last_log = 0
        while time.time() - start < max_wait:
            elapsed = time.time() - start
            try:
                # Detect execution start: prompt leaves queue_pending for
                # queue_running. One extra lightweight call per poll cycle.
                if exec_start is None:
                    qreq = urllib.request.Request(f"{COMFYUI_URL}/queue")
                    with urllib.request.urlopen(qreq, timeout=5) as qresp:
                        qdata = json.loads(qresp.read().decode())
                    for item in qdata.get("queue_running", []):
                        if (
                            isinstance(item, (list, tuple))
                            and len(item) > 1
                            and item[1] == prompt_id
                        ):
                            exec_start = time.time()
                            break

                # Check ComfyUI history for completion
                req = urllib.request.Request(f"{COMFYUI_URL}/history/{prompt_id}")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    history = json.loads(resp.read().decode())

                if prompt_id in history:
                    exec_end = exec_end or time.time()
                    node_history = history[prompt_id]
                    outputs = node_history.get("outputs", {})

                    # Concept image for the T1 texture stage: an explicit
                    # path (image-to-3D reference) wins; otherwise take the
                    # first SaveImage output the workflow wrote (text-to-3D
                    # stage-1 SD1.5 concept render).
                    if concept_path is None:
                        concept_path = self._concept_from_outputs(outputs)

                    glb_rel: str | None = None
                    for node_output in outputs.values():
                        if not isinstance(node_output, dict):
                            continue
                        for value in node_output.values():
                            if isinstance(value, str) and value.lower().endswith(".glb"):
                                glb_rel = value
                                break
                        if glb_rel:
                            break

                    if glb_rel:
                        logger.info("3D generation complete: %s", glb_rel)
                        return self._finish_with_timing(
                            glb_rel,
                            prompt_id,
                            t_submit,
                            submit_done,
                            exec_start,
                            exec_end,
                            role,
                            concept_path=concept_path,
                        )

                    # Check for errors
                    messages = node_history.get("status", {})
                    if messages.get("status_str") == "error":
                        return {"success": False, "error": str(messages.get("status") or messages)}

                    # Check if execution completed (success but empty outputs)
                    status = node_history.get("status", {})
                    if status.get("completed"):
                        # Hy3DExportMesh writes to disk but returns empty outputs
                        # Poll the output directory for the GLB
                        if expected_prefix:
                            glb_name = f"{expected_prefix}_00001_.glb"
                            glb_path = COMFYUI_OUTPUT_DIR / glb_name
                            if glb_path.exists():
                                logger.info("3D generation complete (file found): %s", glb_path)
                                return self._finish_with_timing(
                                    str(glb_path),
                                    prompt_id,
                                    t_submit,
                                    submit_done,
                                    exec_start,
                                    exec_end,
                                    role,
                                    concept_path=concept_path,
                                )

                        # Fallback: search for any new GLB in the output directory
                        glb_files = sorted(
                            COMFYUI_OUTPUT_DIR.rglob("*.glb"),
                            key=lambda p: p.stat().st_mtime,
                            reverse=True,
                        )
                        for glb_file in glb_files:
                            if glb_file.stat().st_mtime > start:
                                logger.info("3D generation complete (new file): %s", glb_file)
                                return self._finish_with_timing(
                                    str(glb_file),
                                    prompt_id,
                                    t_submit,
                                    submit_done,
                                    exec_start,
                                    exec_end,
                                    role,
                                    concept_path=concept_path,
                                )

            except Exception as e:
                logger.debug("Polling for completion: %s", e)

            # Log progress every 30 seconds
            if elapsed - last_log >= 30:
                logger.info("3D generation in progress: %.0fs elapsed", elapsed)
                last_log = elapsed

            await asyncio.sleep(2)

        return {"success": False, "error": "Timeout waiting for 3D generation"}

    @staticmethod
    def _concept_from_outputs(outputs: dict[str, Any]) -> str | None:
        """Find the concept image a SaveImage node wrote, from history outputs.

        SaveImage reports ``images: [{filename, subfolder, type}]``; resolve
        to an absolute path under ComfyUI's output dir. Returns None when no
        image output exists (e.g. Point-E/Shap-E have no image stage).
        """
        for node_output in outputs.values():
            if not isinstance(node_output, dict):
                continue
            images = node_output.get("images")
            if not isinstance(images, list):
                continue
            for entry in images:
                if not isinstance(entry, dict):
                    continue
                filename = entry.get("filename")
                if not filename or not str(filename).lower().endswith(
                    (".png", ".jpg", ".jpeg", ".webp")
                ):
                    continue
                sub = entry.get("subfolder") or ""
                cand = Path(filename)
                if not cand.is_absolute():
                    cand = COMFYUI_OUTPUT_DIR / sub / cand if sub else COMFYUI_OUTPUT_DIR / cand
                if cand.is_file():
                    return str(cand)
        return None

    def _finish_with_timing(
        self,
        glb_ref: str,
        prompt_id: str,
        t_submit: float,
        submit_done: float,
        exec_start: float | None,
        exec_end: float | None,
        role: str | None = None,
        concept_path: str | None = None,
    ) -> dict[str, Any]:
        """Run the output finalize step and attach real phase timings.

        queue_wait = submit -> first seen in ComfyUI queue_running (None when
        the prompt finished between polls); inference = exec start -> history
        entry; post_process = the _upload_image copy/decimate/chrome step.
        ComfyUI exposes no per-phase model-load or VRAM telemetry over REST,
        so those stay null rather than fabricated.
        """
        import time

        post_t0 = time.time()
        res = self._upload_image(
            glb_ref, prompt_id, role=role, concept_path=concept_path
        )
        post_ms = (time.time() - post_t0) * 1000
        exec_done = exec_end or time.time()
        res["timing"] = {
            "queue_wait_ms": (
                max(0, int((exec_start - submit_done) * 1000)) if exec_start else None
            ),
            "inference_ms": max(0, int((exec_done - (exec_start or submit_done)) * 1000)),
            "post_process_ms": int(post_ms),
            "total_ms": int((time.time() - t_submit) * 1000),
            "vram_peak_mb": None,
        }
        return res

    def _backend_health(self) -> dict[str, Any]:
        """Live per-backend health: model presence + required node registration.

        Fetches ``/object_info`` once and reuses the node set for every
        backend, so this adds a single HTTP round-trip to the status call.
        """
        nodes: set[str] = set()
        try:
            req = urllib.request.Request(f"{COMFYUI_URL}/object_info")
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    nodes = set(json.loads(resp.read().decode("utf-8")).keys())
        except Exception as e:
            logger.debug("backend health: object_info fetch failed: %s", e)

        health: dict[str, Any] = {}
        for name, info in MODEL_BACKENDS.items():
            subpath = info.get("diffusion_subpath") or info.get("checkpoint_subpath")
            candidates: list[Path] = []
            if subpath:
                base = "diffusion_models" if name.startswith("hunyuan3d") else "checkpoints"
                candidates.append(COMFYUI_DIR / "models" / base / subpath)
            if name == "triposr":
                candidates.append(COMFYUI_DIR / "models" / "checkpoints" / "triposr.ckpt")
            model_exists = any(c.exists() for c in candidates) if candidates else False
            required = REQUIRED_NODES.get(name, ())
            missing = [n for n in required if n not in nodes] if nodes else list(required)
            health[name] = {
                "available": bool(nodes) and model_exists and not missing,
                "model_exists": model_exists,
                "missing_nodes": missing,
            }
        return health

    def get_status(self) -> dict[str, Any]:
        """Get service status."""
        comfyui_ok = self._check_comfyui()
        return {
            "available": self.available,
            "backend": self.backend,
            "backend_name": self.backend_name,
            "comfyui_running": comfyui_ok,
            "model_path": str(self.model_dir) if self.model_dir else "n/a",
            "model_exists": self.model_dir.exists() if self.model_dir else False,
            "output_dir": str(OUTPUT_DIR),
            "generated_count": len(list(OUTPUT_DIR.glob("*.glb")))
            + len(list(OUTPUT_DIR.glob("*.obj"))),
            "backend_health": self._backend_health(),
            "available_backends": list(MODEL_BACKENDS.keys()),
            "text_to_3d_backends": [
                "point_e",
                "shap_e",
                "triposr",
                "hunyuan3d_2mini",
                "hunyuan3d_2mini_fast",
                "hunyuan3d_2mini_turbo",
                "hunyuan3d_2mv",
                "hunyuan3d_2gp_external",
            ],
            "image_to_3d_backends": [
                "hunyuan3d_2mini",
                "hunyuan3d_2mini_fast",
                "hunyuan3d_2mini_turbo",
                "hunyuan3d_2mv",
                "triposr",
                "stable_fast_3d",
            ],
            "knowledge_library": "docs/knowledge-library/text-to-3d-options-2026.md",
        }

    def list_models(self) -> list[dict[str, Any]]:
        """List generated 3D models, newest first.

        Models are served from the backend OUTPUT_DIR (generated_3d), which is the
        only dir the web server actually mounts at /output. ComfyUI exports into its
        own output/3d folder and the export->backend copy step can fail, leaving the
        .glb orphaned there. We repatriate any orphaned .glb/.gltf into OUTPUT_DIR
        (copy-if-missing) so they become servable, then list from OUTPUT_DIR.
        """
        models: list[dict[str, Any]] = []
        seen: set[Path] = set()

        # Repatriate orphaned exports from ComfyUI's output tree into the servable
        # backend dir. Done before listing so the sidebar both shows AND loads them.
        repatriated = self._repatriate_orphans()
        if repatriated:
            logger.info(
                "Repatriated %d orphaned 3D model(s) from ComfyUI output into %s",
                repatriated,
                OUTPUT_DIR,
            )

        try:
            for p in sorted(
                OUTPUT_DIR.rglob("*"),
                key=lambda x: x.stat().st_mtime if x.exists() else 0,
                reverse=True,
            ):
                if not p.is_file():
                    continue
                if p.suffix.lower() not in {".glb", ".gltf"}:
                    continue
                seen.add(p)
                models.append(
                    {
                        "filename": p.name,
                        "path": str(p),
                        "relative_path": p.relative_to(OUTPUT_DIR).as_posix(),
                        "servable_url": f"/output/generated_3d/{p.name}",
                        "size_bytes": p.stat().st_size,
                        "modified": p.stat().st_mtime,
                    }
                )
        except Exception as e:
            logger.warning("3D model scan failed for %s: %s", OUTPUT_DIR, e)

        models.sort(key=operator.itemgetter("modified"), reverse=True)
        logger.debug("3D model list returned %d model(s)", len(models))
        return models

    def _repatriate_orphans(self) -> int:
        """Copy .glb/.gltf files found in ComfyUI's output tree into OUTPUT_DIR.

        Returns the number of files copied or refreshed. Existing files are overwritten
        when the ComfyUI source is newer so the backend output stays in sync with the
        latest generation.
        """
        if not COMFYUI_OUTPUT_DIR.exists():
            return 0
        existing = {f.name: f for f in OUTPUT_DIR.glob("*") if f.is_file()}
        copied = 0
        try:
            for src in COMFYUI_OUTPUT_DIR.rglob("*"):
                if not src.is_file() or src.suffix.lower() not in {".glb", ".gltf"}:
                    continue
                dst = OUTPUT_DIR / src.name
                try:
                    if dst.exists():
                        if src.stat().st_mtime <= dst.stat().st_mtime:
                            continue
                    shutil.copy2(src, dst)
                    existing.pop(src.name, None)
                    copied += 1
                except Exception as e:
                    logger.warning("Could not repatriate 3D model %s: %s", src, e)
        except Exception as e:
            logger.warning("Orphan 3D model scan failed for %s: %s", COMFYUI_OUTPUT_DIR, e)
        return copied


# Singleton
gen3d_service = Gen3DService()
