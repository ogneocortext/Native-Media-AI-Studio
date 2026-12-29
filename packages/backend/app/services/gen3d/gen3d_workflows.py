"""
Text/image-to-3D ComfyUI workflow builders (Gen3DService mixin).

Extracted from gen3d_service.py (T-PLT-120), verbatim. Builders only
read the backend catalogue (gen3d_backends) and call sibling service
methods, so a mixin preserves behaviour exactly.
"""

from __future__ import annotations

import logging
from typing import Any

from .gen3d_backends import HY3D_BACKENDS, MODEL_BACKENDS, SD_CHECKPOINT

logger = logging.getLogger(__name__)


class Gen3DWorkflowMixin:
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
        seed: int = 42,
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
                            "seed": seed,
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
                            "seed": seed,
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
