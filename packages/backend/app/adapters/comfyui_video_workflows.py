"""
ComfyUI video workflow builders (ComfyUIAdapter mixin).

Split from comfyui_workflows.py (T-PLT-121; originally T-PLT-120):
the WAN/LTX/i2v _build_* methods verbatim. Mixin inheritance keeps
the exposed method set identical.
"""

from __future__ import annotations

import logging
from typing import Any

from .comfyui_models import (
    _map_scheduler,
)

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (Maya's T-PLT-121 fix, ported here by T-PLT-122;
# precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


class ComfyUIVideoWorkflowMixin:

    def _build_video_workflow(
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
        motion_module: str = "",
        motion_lora: str = "",
        motion_lora_strength: float = 0.8,
        scheduler: str = "normal",
        ckpt_name: str = "",
    ) -> dict[str, Any]:
        """
        Build an AnimateDiff video workflow for ComfyUI.

        Uses the mm_sd15_v3 motion module and SD 1.5 checkpoint.
        Outputs as GIF via VideoHelperSuite or native GIF node.
        Honors an explicit motion_module/motion_lora when provided (see
        knowledge-library/performance/hardware-verified-models.md section2: 8 camera LoRAs,
        weight 0.7-1.0, best with mm_sd_v15_v2).
        """
        # Select checkpoint - prefer SD 1.5 for AnimateDiff. Honor an
        # explicit caller-provided SD-family checkpoint (already validated
        # upstream in _generate_video).
        checkpoint = ckpt_name or self._get_available_checkpoint()
        # Respect an explicit motion module (e.g. mm_sd_v15_v2 for LoRA
        # compatibility); fall back to auto-detect only when empty.
        if not motion_module:
            motion_module = self._get_available_motion_module()

        loader_inputs: dict[str, Any] = {
            "model_name": motion_module,
            "context_length": min(num_frames, 16),
            "context_stride": 1,
            "context_overlap": 4,
            "context_schedule": "uniform",
            "closed_loop": False,
            "beta_schedule": "sqrt_linear (AnimateDiff)",
            "model": ["1", 0],
        }
        # Camera-motion LoRA slot (AnimateDiff-Evolved). Tiny (~74MB),
        # negligible VRAM overhead on 8GB.
        if motion_lora:
            loader_inputs["motion_lora"] = motion_lora
            loader_inputs["motion_lora_strength"] = max(0.0, min(1.0, motion_lora_strength))

        # AnimateDiff workflow with context options for better quality
        return {
            "prompt": {
                # Load checkpoint
                "1": {
                    "class_type": "CheckpointLoaderSimple",
                    "inputs": {"ckpt_name": checkpoint},
                },
                # Load motion module (AnimateDiff)
                "2": {
                    "class_type": "ADE_AnimateDiffLoaderWithContext",
                    "inputs": loader_inputs,
                },
                # Positive prompt
                "3": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "text": prompt,
                        "clip": ["1", 1],
                    },
                },
                # Negative prompt
                "4": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "text": negative_prompt,
                        "clip": ["1", 1],
                    },
                },
                # Empty latent video (batch_size = num_frames)
                "5": {
                    "class_type": "EmptyLatentImage",
                    "inputs": {
                        "width": width,
                        "height": height,
                        "batch_size": num_frames,
                    },
                },
                # KSampler
                "7": {
                    "class_type": "KSampler",
                    "inputs": {
                        "seed": seed,
                        "steps": steps,
                        "cfg": cfg,
                        "sampler_name": sampler,
                        "scheduler": _map_scheduler(scheduler),
                        "denoise": 1.0,
                        "model": ["2", 0],
                        "positive": ["3", 0],
                        "negative": ["4", 0],
                        "latent_image": ["5", 0],
                    },
                },
                # VAE Decode
                "8": {
                    "class_type": "VAEDecode",
                    "inputs": {
                        "samples": ["7", 0],
                        "vae": ["1", 2],
                    },
                },
                # Save as GIF (VideoHelperSuite or native)
                "9": {
                    "class_type": "VHS_VideoCombine",
                    "inputs": {
                        "images": ["8", 0],
                        "frame_rate": fps,
                        "loop_count": 0,
                        "filename_prefix": "NativeMediaAI_Video",
                        "format": "image/gif",
                        "pingpong": False,
                        "save_output": True,
                    },
                },
            }
        }
