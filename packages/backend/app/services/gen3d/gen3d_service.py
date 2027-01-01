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

import asyncio
import json
import logging
import operator
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .gen3d_backends import (  # re-exported for compatibility (see __all__)
    _BUDGETS_PATH,
    _REPO_ROOT,
    _VALID_ROLES,
    COMFYUI_DIR,
    COMFYUI_OUTPUT_DIR,
    COMFYUI_URL,
    DEFAULT_BACKEND,
    HY3D_BACKENDS,
    MODEL_BACKENDS,
    OUTPUT_DIR,
    REQUIRED_NODES,
    SD_CHECKPOINT,
    _extract_marker_json,
    _role_budget,
    _run_tool,
)
from .gen3d_postprocess import Gen3DPostprocessMixin
from .gen3d_workflows import Gen3DWorkflowMixin

__all__ = [
    "COMFYUI_DIR",
    "COMFYUI_OUTPUT_DIR",
    "COMFYUI_URL",
    "DEFAULT_BACKEND",
    "Gen3DPostprocessMixin",
    "Gen3DService",
    "Gen3DWorkflowMixin",
    "HY3D_BACKENDS",
    "MODEL_BACKENDS",
    "OUTPUT_DIR",
    "REQUIRED_NODES",
    "SD_CHECKPOINT",
    "_BUDGETS_PATH",
    "_REPO_ROOT",
    "_VALID_ROLES",
    "_extract_marker_json",
    "_role_budget",
    "_run_tool",
    "gen3d_service",
]

logger = logging.getLogger(__name__)


def _comfyui_http_json(url: str, timeout: float, payload: bytes | None = None) -> dict[str, Any]:
    """Synchronous ComfyUI REST GET/POST helper.

    Async callers must run this via ``asyncio.to_thread`` - urllib's
    blocking I/O would otherwise freeze the backend event loop for the
    full socket timeout on every poll cycle.
    """
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"} if payload else {},
        method="POST" if payload else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


class Gen3DService(Gen3DWorkflowMixin, Gen3DPostprocessMixin):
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
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    missing.append(node)
                else:
                    # Non-404 HTTP error: can't determine registration —
                    # don't block an otherwise-working backend on it.
                    logger.debug("object_info check inconclusive for %s: %s", node, e)
                    return []
            except Exception as e:
                logger.debug("object_info check failed for %s: %s", node, e)
                return []
        return missing

    def _refresh_if_unavailable(self) -> None:
        """Re-probe availability when the singleton was built while ComfyUI
        or the model was not yet up. The service is instantiated once at
        import; without this, a late-starting ComfyUI stays "unavailable"
        until the backend process restarts."""
        if self.available or not self._check_comfyui():
            return
        if self.model_dir and not self.model_dir.exists():
            return
        if self._missing_required_nodes():
            return
        self.available = True
        logger.info("3D backend '%s' became available", self.backend)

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

        self._refresh_if_unavailable()
        if not self.available:
            return {"success": False, "error": "3D generation service not available"}

        # ensure unique, filesystem-safe name -- previous truncated to 30 chars caused 4 identical prefixes
        base = self._sanitize_name(output_name or prompt[:40]) or "gen3d"
        # add seed + timestamp nonce to avoid Collisions when same prompt reused with same seed
        nonce = f"{seed}_{int(time.time()) % 10000}_{random.randint(100, 999)}"
        output_name = f"{base}_{nonce}"
        vram_started = False
        try:
            # VRAM Management: Offload Ollama before 3D generation
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            vram_started = True
            logger.info("VRAM pre-3d generation: %s", vram_result)

            # Build workflow for text-to-3D via Kijai Wrapper
            workflow = self._build_text23d_workflow(prompt, output_name, steps, seed, cfg)
            result = await self._submit_workflow(workflow, role=role)
            return result

        except Exception as e:
            logger.error("3D generation failed: %s", e, exc_info=True)
            # Ensure Ollama is reloaded even on error
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            return {"success": False, "error": str(e)}

        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def generate_from_image(
        self,
        image_path: str,
        output_name: str | None = None,
        steps: int = 15,
        seed: int = 42,
        backend: str = DEFAULT_BACKEND,
        role: str | None = None,
    ) -> dict[str, Any]:
        """Generate a 3D model from an input image.

        Args:
            image_path: Path to the input image.
            output_name: Optional filename (without extension).
            steps: Diffusion steps.
            seed: Random seed for the geometry stage.
            backend: Model backend override.

        Returns:
            Dict with 'success', 'model_path', 'preview_path', 'metadata'.
        """
        if backend != self.backend:
            svc = Gen3DService(backend=backend)
            if not svc.available:
                return {"success": False, "error": f"Backend '{backend}' not available"}
            return await svc.generate_from_image(
                image_path, output_name, steps, seed, backend=svc.backend, role=role
            )

        self._refresh_if_unavailable()
        if not self.available:
            return {"success": False, "error": "3D generation service not available"}

        output_name = output_name or f"img3d_{Path(image_path).stem}"

        vram_started = False
        try:
            # VRAM Management: Offload Ollama before 3D generation
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            vram_started = True
            logger.info("VRAM pre-3d generation: %s", vram_result)

            # _build_image23d_workflow stages the upload via blocking
            # urllib — keep it off the event loop.
            import asyncio as _aio

            workflow = await _aio.to_thread(
                self._build_image23d_workflow, image_path, output_name, steps, seed
            )
            # The reference image doubles as the T1 concept image for the
            # texture stage (docs/knowledge-library/texture-generation-stage-...).
            result = await self._submit_workflow(
                workflow,
                role=role,
                concept_path=str(Path(image_path).resolve()),
            )
            return result

        except Exception as e:
            logger.error("Image-to-3D generation failed: %s", e, exc_info=True)
            # Ensure Ollama is reloaded even on error
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            return {"success": False, "error": str(e)}

        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def generate_image_pipeline(
        self,
        image_path: str,
        output_name: str | None = None,
        steps: int = 15,
        seed: int = 42,
        backend: str = DEFAULT_BACKEND,
        role: str | None = None,
        timeout: int = 1200,
    ) -> dict[str, Any]:
        """Generate via the CLI chain and run the same postprocess as the API.

        This is the app-facing entry for ``tools/characters/pipeline.py``:
        Hunyuan3D shape -> optimize -> decimate, then T0/T1 texture and KTX2
        ingest through ``_postprocess_glb``. It exists so the frontend can use
        the tuned local CLI chain instead of the ComfyUI workflow route.

        Hunyuan3D-2mini / Turbo only. ``far`` is rejected because the pipeline
        builds a mesh, not an impostor card.
        """
        if backend != self.backend:
            svc = Gen3DService(backend=backend)
            if not svc.available:
                return {"success": False, "error": f"Backend '{backend}' not available"}
            return await svc.generate_image_pipeline(
                image_path,
                output_name,
                steps,
                seed,
                backend=svc.backend,
                role=role,
                timeout=timeout,
            )

        self._refresh_if_unavailable()
        if not self.available:
            return {"success": False, "error": "3D generation service not available"}

        cli_model = {
            "hunyuan3d_2mini": "2mini",
            "hunyuan3d_2mini_turbo": "2mini-turbo",
        }.get(self.backend)
        if cli_model is None:
            return {
                "success": False,
                "error": "Pipeline mode supports Hunyuan3D-2mini / Turbo only; "
                "choose a Hunyuan3D-2mini variant for the CLI chain.",
            }
        if role is not None and role not in ("hero", "mid", "background", "far"):
            return {
                "success": False,
                "error": "role must be one of: hero, mid, background, far",
            }
        if role == "far":
            return {
                "success": False,
                "error": "far is an impostor-only role; use hero, mid, or background "
                "for the mesh pipeline.",
            }

        image = Path(image_path).resolve()
        if not image.is_file():
            return {"success": False, "error": f"input image not found: {image}"}

        budget = _role_budget(role)
        target_faces = (
            int(budget["max_triangles"])
            if budget and budget.get("max_triangles")
            else self.target_faces
        )
        if target_faces < 4:
            return {"success": False, "error": f"role budget leaves no mesh budget: {target_faces}"}

        stem = self._sanitize_name(output_name or f"img3d_{image.stem}")
        if not stem:
            stem = "img3d"
        final_path = OUTPUT_DIR / f"{stem}.glb"
        if final_path.exists():
            final_path = OUTPUT_DIR / f"{stem}_{int(time.time_ns())}.glb"

        prompt_id = f"pipeline-{int(time.time_ns())}"
        work = Path(tempfile.mkdtemp(prefix="nma-pipeline-"))
        temp_final = work / "final.glb"
        vram_started = False
        pipeline_ms = 0
        post_ms = 0
        t0 = time.time()
        try:
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            vram_started = bool(vram_result.get("success"))
            logger.info("CLI 3D pipeline VRAM: %s", vram_result)

            def _run_pipeline() -> tuple[bool, str]:
                cmd = [
                    sys.executable,
                    str(_REPO_ROOT / "tools" / "characters" / "pipeline.py"),
                    str(image),
                    "-o",
                    str(temp_final),
                    "--faces",
                    str(target_faces),
                    "--model",
                    cli_model,
                    "--steps",
                    str(steps),
                    "--seed",
                    str(seed),
                    "--timeout",
                    str(timeout),
                    "--backend",
                    "auto",
                ]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout + 300,
                )
                output = (proc.stdout or "") + (proc.stderr or "")
                if proc.returncode != 0:
                    return False, output[-2000:]
                return True, output

            pipeline_ok, pipeline_output = await asyncio.to_thread(_run_pipeline)
            if not pipeline_ok:
                logger.error("CLI 3D pipeline failed: %s", pipeline_output[-1000:])
                return {
                    "success": False,
                    "error": f"CLI pipeline failed: {pipeline_output[-1000:]}",
                }
            pipeline_ms = int((time.time() - t0) * 1000)
            if not temp_final.is_file():
                return {
                    "success": False,
                    "error": "CLI pipeline reported success but wrote no final GLB",
                }

            shutil.copy2(temp_final, final_path)
            t_post = time.time()
            result = await asyncio.to_thread(
                self._postprocess_glb,
                final_path,
                role=role,
                prompt_id=prompt_id,
                apply_chrome=True,
                concept_path=str(image),
            )
            post_ms = int((time.time() - t_post) * 1000)
            result["pipeline"] = {
                "tool": "tools/characters/pipeline.py",
                "faces_requested": target_faces,
                "model": cli_model,
                "steps": steps,
                "seed": seed,
                "timeout": timeout,
                "output_name": final_path.name,
                "pipeline_ms": pipeline_ms,
            }
            result["timing"] = {
                "queue_wait_ms": None,
                "inference_ms": pipeline_ms,
                "post_process_ms": post_ms,
                "total_ms": int((time.time() - t0) * 1000),
                "vram_peak_mb": None,
            }
            if not result.get("success") or result.get("budget_ok") is False:
                final_path.unlink(missing_ok=True)
                if not result.get("error"):
                    result["error"] = (
                        f"asset budget failed: {result.get('budget', {}).get('verdict', 'unknown')}"
                    )
                result["success"] = False
            return result
        except Exception as e:
            logger.error("CLI 3D pipeline failed: %s", e, exc_info=True)
            return {"success": False, "error": str(e)}
        finally:
            if vram_started:
                await vram_manager.end_3d_generation()
            shutil.rmtree(work, ignore_errors=True)

    async def build_character_3d(
        self,
        name: str = "Character",
        height: float = 1.7,
        gender: str | None = None,
        character_type: str | None = None,
        style: str | None = None,
    ) -> dict[str, Any]:
        """Build a 3D character mesh using Blender and the character_builder.py script.

        This runs Blender in headless mode with tools/blender-rig/character_builder.py
        to generate a poseable character mesh. Returns a dict with success flag,
        output file path, and manifest.

        Args:
            name: Character name prefix.
            height: Character height in Blender units (meters).
            gender: Gender hint for body proportions.
            character_type: Character type (humanoid, avatar_bust, creature, robot).
            style: Visual style (stylized, realistic, cartoon, low_poly, cyberpunk).

        Returns:
            Dict with name, stems, duration, manifest, warnings.
        """
        script_path = (
            Path(__file__).resolve().parent.parent.parent.parent.parent
            / "tools"
            / "blender-rig"
            / "character_builder.py"
        )
        blender_exe = self._get_blender_exe()
        if not blender_exe or not Path(blender_exe).exists():
            return {
                "success": False,
                "error": "Blender executable not found. Set blender_exe in config/settings.json.",
            }

        output_name = self._sanitize_name(name or "character") or "character"
        output_name = f"{output_name}_{int(time.time()) % 10000}"

        out_blend = self.output_dir / f"{output_name}.blend"

        vram_started = False
        try:
            from ..vram_manager import vram_manager

            vram_result = await vram_manager.begin_3d_generation()
            vram_started = True
            logger.info("VRAM pre-3d generation: %s", vram_result)

            import asyncio as _aio

            result = await _aio.to_thread(
                self._run_blender_character_build,
                blender_exe,
                script_path,
                name,
                height,
                gender,
                character_type,
                style,
                output_name,
                out_blend,
            )
            return result

        except Exception as e:
            logger.error("Character build failed: %s", e, exc_info=True)
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            return {"success": False, "error": str(e)}

        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    def _run_blender_character_build(
        self,
        blender_exe: str,
        script_path: Path,
        name: str,
        height: float,
        gender: str | None,
        character_type: str | None,
        style: str | None,
        output_name: str,
        out_blend: Path,
    ) -> dict[str, Any]:
        """Run Blender in background with character_builder.py to build the character."""
        cmd = [
            str(blender_exe),
            "--background",
            "--python",
            str(script_path),
            "--",
            "--name",
            name,
            "--height",
            str(height),
            "--output",
            str(out_blend),
        ]
        if gender:
            cmd.extend(["--gender", gender])
        if character_type:
            cmd.extend(["--character-type", character_type])
        if style:
            cmd.extend(["--style", style])

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
        except FileNotFoundError:
            return {
                "success": False,
                "error": "Blender executable not found or not executable.",
            }
        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": "Blender character build timed out (5 minutes).",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

        if result.returncode != 0:
            return {
                "success": False,
                "error": result.stderr.strip() or "Blender character build failed.",
            }

        if not out_blend.exists():
            return {
                "success": False,
                "error": f"Blender ran but did not produce output at {out_blend}",
            }

        manifest = {
            "name": name,
            "character_type": character_type,
            "style": style,
            "gender": gender,
            "height": height,
            "blend_file": str(out_blend),
            "blend_file_name": out_blend.name,
        }

        return {
            "success": True,
            "name": name,
            "output_name": output_name,
            "blend_file": str(out_blend),
            "manifest": manifest,
        }

    def _get_blender_exe(self) -> str | None:
        """Get the Blender executable path from config, or auto-detect."""
        from ..core.config import config as app_config

        exe = app_config.blender_exe
        if exe:
            return exe
        # Auto-detect common Blender locations on Windows
        import glob as glob_mod

        if sys.platform == "win32":
            candidates = [
                r"C:\Program Files\Blender Foundation\Blender\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 4.*\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 3.*\blender.exe",
            ]
            for pattern in candidates:
                matches = glob_mod.glob(pattern)
                if matches:
                    return matches[0]
        return None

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
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="image"; filename="{src.name}"\r\n'
                f"Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
            + src.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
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

    async def _submit_workflow(
        self,
        workflow: dict[str, Any],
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

        # Submit workflow (blocking urllib runs in a worker thread so the
        # event loop stays responsive during the 30s submit timeout).
        t_submit = time.time()
        prompt_data = {"prompt": workflow}
        result = await asyncio.to_thread(
            _comfyui_http_json,
            f"{COMFYUI_URL}/prompt",
            30,
            json.dumps(prompt_data).encode(),
        )

        if "prompt_id" not in result:
            return {"success": False, "error": f"Failed to submit workflow: {result}"}

        # ComfyUI can return a prompt_id alongside node_errors when workflow
        # validation fails — the prompt never executes, so polling history
        # would burn the full 15-minute timeout.
        node_errors = result.get("node_errors")
        if node_errors:
            return {
                "success": False,
                "error": f"Workflow validation failed: {node_errors}",
            }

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
                    qdata = await asyncio.to_thread(_comfyui_http_json, f"{COMFYUI_URL}/queue", 5)
                    for item in qdata.get("queue_running", []):
                        if (
                            isinstance(item, (list, tuple))
                            and len(item) > 1
                            and item[1] == prompt_id
                        ):
                            exec_start = time.time()
                            break

                # Check ComfyUI history for completion
                history = await asyncio.to_thread(
                    _comfyui_http_json, f"{COMFYUI_URL}/history/{prompt_id}", 10
                )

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
                        # _finish_with_timing runs the postprocess chain
                        # (Blender decimate + texture + KTX2 ingest, up to
                        # ~20 min of blocking subprocess work) — keep it off
                        # the event loop.
                        return await asyncio.to_thread(
                            self._finish_with_timing,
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
                                return await asyncio.to_thread(
                                    self._finish_with_timing,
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
                                return await asyncio.to_thread(
                                    self._finish_with_timing,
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

        # Timed out: do not leave a 15-minute 3D job occupying ComfyUI's
        # queue - same abandonment leak fixed in the ComfyUI adapter.
        try:
            from ..core import comfyui_client as _cu

            await _cu.cancel_prompt(COMFYUI_URL, prompt_id)
        except Exception as e:
            logger.warning("Could not cancel timed-out 3D prompt %s: %s", prompt_id, e)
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

        post_t0 = time.time()
        res = self._upload_image(glb_ref, prompt_id, role=role, concept_path=concept_path)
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
            "knowledge_library": "docs/knowledge-library/ai/text-to-3d-options-2026.md",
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
                        "servable_url": (
                            "/output/generated_3d/" + p.relative_to(OUTPUT_DIR).as_posix()
                        ),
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
                    copied += 1
                except Exception as e:
                    logger.warning("Could not repatriate 3D model %s: %s", src, e)
        except Exception as e:
            logger.warning("Orphan 3D model scan failed for %s: %s", COMFYUI_OUTPUT_DIR, e)
        return copied


# Singleton
gen3d_service = Gen3DService()
