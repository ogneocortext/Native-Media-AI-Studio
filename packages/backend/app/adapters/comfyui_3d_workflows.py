"""
ComfyUI 3D generation workflow builders (ComfyUIAdapter mixin).

Builds ComfyUI workflow graphs for NMA's local 3D generation custom nodes:

- ``Comfy3DLoadSF3DModel`` / ``Comfy3DStableFast3D`` — Stability AI Stable Fast 3D
  (image → 3D mesh), loaded from local checkpoints under
  ``models/checkpoints/stable-fast-3d/``.
- ``PointETextTo3D`` / ``PointECloudToMesh`` — OpenAI Point-E (text → point cloud → mesh).
- ``ShapETextTo3D`` / ``ShapEMeshExtract`` — OpenAI Shap-E (text → implicit → mesh).
- ``Save3DModel`` — writes mesh output as GLB/OBJ/PLY to ComfyUI output dir.
- ``ExportMeshGLB`` (nma-mesh-export) — exports any MESH output as GLB.

All weights live under ``ComfyUI/models/checkpoints/{stable-fast-3d,point-e,shap-e}``
and are loaded locally — no cloud API calls are made.

Workflow graphs follow ComfyUI's API prompt format:
    {"prompt": {"<node_id>": {"class_type": "...", "inputs": {...}}, ...}}
Node connections use ["<node_id>", <output_index>] references.
"""

from __future__ import annotations

from typing import Any


class ComfyUI3DWorkflowMixin:
    """Mixin that adds local 3D generation workflow builders to ComfyUIAdapter."""

    # ------------------------------------------------------------------
    # Stable Fast 3D (image → 3D mesh)
    # ------------------------------------------------------------------

    def build_stable_fast_3d_workflow(
        self,
        image_path: str,
        *,
        model_name: str = "stable-fast-3d",
        resolution: int = 512,
        mesh_format: str = "glb",
        filename_prefix: str = "3d/stable_fast_3d",
    ) -> dict[str, Any]:
        """Build a Stable Fast 3D image-to-3D workflow.

        Args:
            image_path: Path to the input image (relative to ComfyUI input dir).
            model_name: SF3D model checkpoint name under checkpoints/.
            resolution: Output mesh resolution (128-2048, step 256).
            mesh_format: Output format ("glb" or "obj").
            filename_prefix: Output filename prefix (subfolder/name supported).

        Returns:
            ComfyUI workflow dict with "prompt" key.
        """
        nodes: dict[str, Any] = {}
        nodes["1"] = {
            "class_type": "LoadImage",
            "inputs": {"image": image_path},
        }
        nodes["2"] = {
            "class_type": "Comfy3DLoadSF3DModel",
            "inputs": {"model_name": model_name},
        }
        nodes["3"] = {
            "class_type": "Comfy3DStableFast3D",
            "inputs": {
                "sf3d_model": ["2", 0],
                "image": ["1", 0],
                "resolution": resolution,
                "mesh_format": mesh_format,
            },
        }
        nodes["4"] = {
            "class_type": "Save3DModel",
            "inputs": {
                "mesh": ["3", 0],
                "filename_prefix": filename_prefix,
                "format": mesh_format,
            },
        }
        return {"prompt": nodes}

    # ------------------------------------------------------------------
    # Point-E (text → 3D point cloud → mesh)
    # ------------------------------------------------------------------

    def build_point_e_workflow(
        self,
        prompt: str,
        *,
        seed: int = 0,
        guidance_scale: float = 3.0,
        num_inference_steps: int = 64,
        smoothing: bool = True,
        filename_prefix: str = "3d/point_e",
    ) -> dict[str, Any]:
        """Build a Point-E text-to-3D workflow.

        Args:
            prompt: Text description of the 3D model.
            seed: Random seed.
            guidance_scale: Classifier-free guidance scale.
            num_inference_steps: Diffusion steps.
            smoothing: Apply marching cubes smoothing.
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI workflow dict with "prompt" key.
        """
        nodes: dict[str, Any] = {}
        nodes["1"] = {
            "class_type": "PointETextTo3D",
            "inputs": {
                "text": prompt,
                "seed": seed,
                "guidance_scale": guidance_scale,
                "num_inference_steps": num_inference_steps,
            },
        }
        nodes["2"] = {
            "class_type": "PointECloudToMesh",
            "inputs": {
                "point_cloud": ["1", 0],
                "smoothing": smoothing,
            },
        }
        nodes["3"] = {
            "class_type": "Save3DModel",
            "inputs": {
                "mesh": ["2", 0],
                "filename_prefix": filename_prefix,
                "format": "glb",
            },
        }
        return {"prompt": nodes}

    # ------------------------------------------------------------------
    # Shap-E (text → 3D implicit → mesh)
    # ------------------------------------------------------------------

    def build_shap_e_workflow(
        self,
        prompt: str,
        *,
        seed: int = 0,
        guidance_scale: float = 15.0,
        num_inference_steps: int = 64,
        resolution: int = 256,
        threshold: float = 0.0,
        filename_prefix: str = "3d/shap_e",
    ) -> dict[str, Any]:
        """Build a Shap-E text-to-3D workflow.

        Args:
            prompt: Text description of the 3D model.
            seed: Random seed.
            guidance_scale: Classifier-free guidance scale.
            num_inference_steps: Diffusion steps.
            resolution: Mesh extraction resolution (64-512).
            threshold: Marching cubes threshold.
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI workflow dict with "prompt" key.
        """
        nodes: dict[str, Any] = {}
        nodes["1"] = {
            "class_type": "ShapETextTo3D",
            "inputs": {
                "text": prompt,
                "seed": seed,
                "guidance_scale": guidance_scale,
                "num_inference_steps": num_inference_steps,
            },
        }
        nodes["2"] = {
            "class_type": "ShapEMeshExtract",
            "inputs": {
                "implicit": ["1", 0],
                "resolution": resolution,
                "threshold": threshold,
            },
        }
        nodes["3"] = {
            "class_type": "Save3DModel",
            "inputs": {
                "mesh": ["2", 0],
                "filename_prefix": filename_prefix,
                "format": "glb",
            },
        }
        return {"prompt": nodes}

    # ------------------------------------------------------------------
    # TripoSR (image → 3D mesh via ComfyUI-Flowty-TripoSR)
    # ------------------------------------------------------------------

    def build_triposr_workflow(
        self,
        image_path: str,
        *,
        filename_prefix: str = "3d/triposr",
    ) -> dict[str, Any]:
        """Build a TripoSR image-to-3D workflow.

        Uses ComfyUI-Flowty-TripoSR custom nodes (loaded locally with the
        transformers V5 compat shim from nma-mesh-export).

        Args:
            image_path: Path to the input image (relative to ComfyUI input dir).
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI workflow dict with "prompt" key.

        Note: Exact node class names depend on the Flowty TripoSR pack version.
        The workflow below uses the typical node names; adjust if the pack
        exposes different class types.
        """
        nodes: dict[str, Any] = {}
        nodes["1"] = {
            "class_type": "LoadImage",
            "inputs": {"image": image_path},
        }
        # TripoSR node class names vary by pack version; the Flowty pack
        # typically exposes a TSRLoader + TSRGenerate pair. Placeholders below
        # should be matched against ComfyUI's object_info at runtime.
        nodes["2"] = {
            "class_type": "TSRLoader",
            "inputs": {},
        }
        nodes["3"] = {
            "class_type": "TSRGenerate",
            "inputs": {
                "model": ["2", 0],
                "image": ["1", 0],
            },
        }
        nodes["4"] = {
            "class_type": "ExportMeshGLB",
            "inputs": {
                "mesh": ["3", 0],
                "filename_prefix": filename_prefix,
            },
        }
        return {"prompt": nodes}
