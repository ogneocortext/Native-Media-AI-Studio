"""
ComfyUI WAN workflow builders (ComfyUIAdapter mixin).

Split from comfyui_video_workflows.py (T-PLT-121): WAN text-to-video
and image-to-video builders verbatim.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ..core.comfyui_client import resolve_models_dir
from ..core.model_tiers import classify_model_variant
from .comfyui_models import (
    _resolve_wan_assets,
)

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (Maya's T-PLT-121 fix, ported here by T-PLT-122;
# precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


class ComfyUIWanWorkflowMixin:

    def _build_wan_gguf_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        sampler: str,
        num_frames: int,
        fps: int,
        ckpt_name: str = "",
        variant: str = "gguf_q4",
    ) -> dict[str, Any]:
        """
        Build a Wan 2.2 TI2V-5B GGUF video workflow for ComfyUI.

        8GB/Pascal notes (see knowledge-library/ai/video-generation-vram-2026.md
        + pascal-gpu-optimization-2026.md): Pascal (sm_61) has no BF16/Tensor
        cores, so precision is fp16 (never bf16). T5 stays CPU-offloaded and
        VAE decode uses tiling to stay under 8GB.
        """
        # Resolve checkpoint: prefer explicit ckpt_name, fall back to any
        # Wan GGUF checkpoint discoverable on the connected ComfyUI.
        if not ckpt_name:
            ckpt_name = self._get_available_wan_gguf_checkpoint()

        # Map our variant label to the ComfyUI quantization option.
        # Pascal (sm_61) CANNOT use fp8_e4m3fn_fast -- _fast matmul modes
        # require sm>=8.9 (comfy.icu WanVideoModelLoader docs). Both GGUF
        # quants use "disabled" (autoselect by weights = GGUF path).
        quant_map = {
            "gguf_q5": "disabled",
            "gguf_q4": "disabled",
        }
        quantization = quant_map.get(str(variant).lower(), "disabled")

        # VAE + text-encoder names come from the shared resolver so the result
        # metadata reports exactly the files this workflow loads.
        vae_name, t5_name = _resolve_wan_assets(ckpt_name)
        tier = classify_model_variant(ckpt_name) if ckpt_name else "unknown"
        models_dir = resolve_models_dir()

        # CRITICAL: For WAN quality, enforce minimum steps and optimal CFG
        # Best practice from WorldFoundry: 50 UniPC steps, guidance 5.0, flow-shift 5.0
        # Lower steps (e.g., 15) cause under-sampled, ugly output.
        wan_steps = max(steps, 40)  # Enforce minimum 40 steps for quality
        wan_cfg = 5.0  # Override to best practice (WAN official recommendation)

        # Validate T5 encoder and VAE availability before submitting.
        # Missing files cause silent conditioning failures that manifest as
        # abstract/red-noise output rather than a clean ComfyUI error.
        models_dir = resolve_models_dir()
        if models_dir is not None:
            t5_path = models_dir / "text_encoders" / t5_name
            vae_path = models_dir / "vae" / vae_name
            if not t5_path.exists():
                logger.warning(
                    "Wan T5 text encoder missing: %s -- text conditioning will fail",
                    t5_path,
                )
            if not vae_path.exists():
                logger.warning(
                    "Wan VAE missing: %s -- decode will produce corrupt output",
                    vae_path,
                )
        logger.info(
            "Wan workflow tier=%s t5=%s vae=%s ckpt=%s steps=%d cfg=%.1f",
            tier,
            t5_name,
            vae_name,
            ckpt_name,
            wan_steps,
            wan_cfg,
        )

        return {
            "prompt": {
                # 1: Load UMT5-XXL text encoder (CPU offload by default on 8GB).
                # precision MUST be bf16: this node only accepts fp32/bf16
                # (verified live via /object_info). MUST be a plain (non-
                # scaled) umt5 file: scaled_fp8 checkpoints are rejected, and
                # standard T5-XXL makes the wrapper fall back to downloading
                # the google/t5-xxl tokenizer from HF at render time.
                # Prefer umt5_xxl_fp16 when present (no fp8 format issues);
                # fall back to umt5-xxl-plain-fp8 only when fp16 is absent.
                "1": {
                    "class_type": "LoadWanVideoT5TextEncoder",
                    "inputs": {
                        "model_name": t5_name,
                        "precision": "bf16",
                    },
                },
                # 2: Encode positive + negative prompts
                "2": {
                    "class_type": "WanVideoTextEncode",
                    "inputs": {
                        "positive_prompt": prompt,
                        "negative_prompt": negative_prompt,
                        "t5": ["1", 0],
                        "force_offload": True,
                    },
                },
                # 3: Load Wan 2.2 model (GGUF)
                "3": {
                    "class_type": "WanVideoModelLoader",
                    "inputs": {
                        "model": ckpt_name,
                        "base_precision": "fp16",
                        "quantization": quantization,
                        "load_device": "offload_device",
                    },
                },
                # NOTE: no EmptyLatentImage -- the official Kijai T2V example
                # leaves sampler `samples` UNCONNECTED; the sampler creates
                # correctly-shaped Wan latents from the embeds. Wiring an SD
                # 4ch latent crashes with a channel mismatch (verified live).
                # Shape comes from node 9 (WanVideoEmptyEmbeds).
                # 9: Empty image embeds (pure text-to-video path -- no
                # start/end image). Required input of WanVideoSampler.
                "9": {
                    "class_type": "WanVideoEmptyEmbeds",
                    "inputs": {
                        "width": width,
                        "height": height,
                        "num_frames": num_frames,
                    },
                },
                # 5: Sample (requires `image_embeds` + `riflex_freq_index`;
                # `samples` left unconnected per the official example --
                # verified live via /object_info + example workflows).
                # riflex_freq_index=6 is the Kijai-recommended default for
                # standard 832x480 T2V; it controls the RIFLEx attention
                # recurrence interval and should not be raised above the
                # frame-count/4 without benchmarking.
                "5": {
                    "class_type": "WanVideoSampler",
                    "inputs": {
                        "model": ["3", 0],
                        "image_embeds": ["9", 0],
                        "text_embeds": ["2", 0],
                        "steps": wan_steps,
                        "cfg": wan_cfg,
                        "shift": 5.0,
                        "seed": seed,
                        "force_offload": True,
                        "scheduler": "unipc",
                        "riflex_freq_index": 6,
                    },
                },
                # 6: Load VAE (dynamic per Wan generation)
                "6": {
                    "class_type": "WanVideoVAELoader",
                    "inputs": {
                        "model_name": vae_name,
                        "precision": "fp16",
                        "use_cpu_cache": True,
                    },
                },
                # 7: Decode latent to images
                "7": {
                    "class_type": "WanVideoDecode",
                    "inputs": {
                        "vae": ["6", 0],
                        "samples": ["5", 0],
                        "enable_vae_tiling": True,
                        "tile_x": 272,
                        "tile_y": 272,
                        "tile_stride_x": 144,
                        "tile_stride_y": 128,
                    },
                },
                # 8: Combine images to video
                "8": {
                    "class_type": "VHS_VideoCombine",
                    "inputs": {
                        "images": ["7", 0],
                        "frame_rate": fps,
                        "loop_count": 0,
                        "filename_prefix": "NativeMediaAI_WanGGUF",
                        "format": "image/gif",
                        "pingpong": False,
                        "save_output": True,
                    },
                },
            }
        }

    def _build_wan_i2v_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        num_frames: int,
        fps: int,
        image_path: str,
        ckpt_name: str = "",
        variant: str = "gguf_q4",
        image_role: str = "first_frame",
        camera_motion: str = "none",
        motion_strength: float = 5.0,
    ) -> dict[str, Any]:
        """
        Build a Wan 2.2 TI2V-5B GGUF image-to-video workflow for ComfyUI.

        Uses ``WanVideoStartEndImage`` to condition on the start image.
        The image file must already be in ComfyUI's input/ directory
        (uploaded via POST /api/integrations/comfyui/upload-image).

        Args:
            image_role: "first_frame" (animate this image), "inspiration"
                (style reference), or "editing_target" (modify elements).
            camera_motion: camera move type for motion conditioning.
            motion_strength: 1-10 motion intensity (higher = more change from source).
        """
        if not ckpt_name:
            ckpt_name = self._get_available_wan_gguf_checkpoint()

        quant_map = {
            "gguf_q5": "disabled",
            "gguf_q4": "disabled",
        }
        quantization = quant_map.get(str(variant).lower(), "disabled")
        vae_name, t5_name = _resolve_wan_assets(ckpt_name)

        # Enforce quality minimums (same as T2V Wan path)
        wan_steps = max(steps, 40)
        # Adjust cfg based on motion_strength and image_role
        # Higher motion_strength = more change from source = higher cfg
        wan_cfg = cfg if cfg > 0 else 5.0
        if image_role == "inspiration":
            wan_cfg = max(wan_cfg * 0.7, 3.0)  # Lighter conditioning for inspiration
        elif image_role == "editing_target":
            wan_cfg = min(wan_cfg * 1.3, 8.0)  # Stronger conditioning for editing

        # Camera motion adjustment: add camera direction to prompt
        motion_suffix = ""
        if camera_motion != "none":
            motion_descriptions = {
                "push_in": "slow camera push-in toward subject",
                "pull_out": "slow camera pull-out away from subject",
                "pan_left": "camera pans left",
                "pan_right": "camera pans right",
                "tilt_up": "camera tilts upward",
                "tilt_down": "camera tilts downward",
                "zoom_in": "optical zoom toward subject",
                "orbit": "camera orbits around subject",
            }
            motion_suffix = f", {motion_descriptions.get(camera_motion, '')}"

        models_dir = resolve_models_dir()
        if models_dir is not None:
            t5_path = models_dir / "text_encoders" / t5_name
            vae_path = models_dir / "vae" / vae_name
            if not t5_path.exists():
                logger.warning("Wan T5 text encoder missing: %s", t5_path)
            if not vae_path.exists():
                logger.warning("Wan VAE missing: %s", vae_path)

        # Image filename (basename only -- ComfyUI LoadImage looks in input/)
        image_filename = Path(image_path).name

        logger.info(
            "Wan I2V workflow t5=%s vae=%s ckpt=%s image=%s steps=%d cfg=%.1f role=%s motion=%s strength=%.1f",
            t5_name,
            vae_name,
            ckpt_name,
            image_filename,
            wan_steps,
            wan_cfg,
            image_role,
            camera_motion,
            motion_strength,
        )

        # Enhance prompt with camera motion
        enhanced_prompt = f"{prompt}{motion_suffix}" if motion_suffix else prompt

        return {
            "prompt": {
                # 1: Load UMT5-XXL text encoder (CPU offload on 8GB).
                "1": {
                    "class_type": "LoadWanVideoT5TextEncoder",
                    "inputs": {"model_name": t5_name, "precision": "bf16"},
                },
                # 2: Encode positive + negative prompts.
                "2": {
                    "class_type": "WanVideoTextEncode",
                    "inputs": {
                        "positive_prompt": enhanced_prompt,
                        "negative_prompt": negative_prompt,
                        "t5": ["1", 0],
                        "force_offload": True,
                    },
                },
                # 3: Load Wan 2.2 TI2V model (GGUF).
                "3": {
                    "class_type": "WanVideoModelLoader",
                    "inputs": {
                        "model": ckpt_name,
                        "base_precision": "fp16",
                        "quantization": quantization,
                        "load_device": "offload_device",
                    },
                },
                # 4: Load the start image (from ComfyUI input/ dir).
                "4": {
                    "class_type": "LoadImage",
                    "inputs": {"image": image_filename},
                },
                # 5: Encode image to latents for conditioning.
                "5": {
                    "class_type": "WanVideoImageEncode",
                    "inputs": {
                        "vae": ["6", 0],
                        "image": ["4", 0],
                        "force_offload": True,
                    },
                },
                # 6: Load VAE.
                "6": {
                    "class_type": "WanVideoVAELoader",
                    "inputs": {
                        "model_name": vae_name,
                        "precision": "fp16",
                        "use_cpu_cache": True,
                    },
                },
                # 7: Image-conditioned empty embeds (start image + duration).
                "7": {
                    "class_type": "WanVideoStartEndImage",
                    "inputs": {
                        "image_embeds": ["5", 0],
                        "width": width,
                        "height": height,
                        "num_frames": num_frames,
                    },
                },
                # 8: Sample with image conditioning.
                "8": {
                    "class_type": "WanVideoSampler",
                    "inputs": {
                        "model": ["3", 0],
                        "image_embeds": ["7", 0],
                        "text_embeds": ["2", 0],
                        "steps": wan_steps,
                        "cfg": wan_cfg,
                        "shift": 5.0,
                        "seed": seed,
                        "force_offload": True,
                        "scheduler": "unipc",
                        "riflex_freq_index": 6,
                    },
                },
                # 9: Decode latent to images.
                "9": {
                    "class_type": "WanVideoDecode",
                    "inputs": {
                        "vae": ["6", 0],
                        "samples": ["8", 0],
                        "enable_vae_tiling": True,
                        "tile_x": 272,
                        "tile_y": 272,
                        "tile_stride_x": 144,
                        "tile_stride_y": 128,
                    },
                },
                # 10: Combine frames to video.
                "10": {
                    "class_type": "VHS_VideoCombine",
                    "inputs": {
                        "images": ["9", 0],
                        "frame_rate": fps,
                        "loop_count": 0,
                        "filename_prefix": "NativeMediaAI_WanI2V",
                        "format": "video/h264-mp4",
                        "pingpong": False,
                        "save_output": True,
                    },
                },
            }
        }

    def _get_available_wan_gguf_checkpoint(self) -> str:
        """Find the best available Wan 2.2 TI2V-5B GGUF checkpoint.

        Real on-disk names (QuantStack layout, verified 2026-09-20):
        ``Wan2.2-TI2V-5B-Q4_K_M.gguf`` etc. in ``models/diffusion_models/``.
        """
        preferred = [
            "Wan2.2-TI2V-5B-Q4_K_M.gguf",
            "Wan2.2-TI2V-5B-Q4_K_S.gguf",
            "Wan2.2-TI2V-5B-Q5_K_M.gguf",
            "Wan2.2-TI2V-5B-Q5_K_S.gguf",
        ]
        available = getattr(self, "_available_checkpoints", [])
        if available:
            for name in preferred:
                if name in available:
                    return name
            # Fallback: first wan+gguf entry
            for name in available:
                n = name.lower()
                if "wan" in n and ("gguf" in n or "q4" in n or "q5" in n):
                    return name
        return preferred[0]
