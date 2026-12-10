"""
ComfyUI LTX workflow builders (ComfyUIAdapter mixin).

Split from comfyui_video_workflows.py (T-PLT-121): LTX text-to-video
and image-to-video builders verbatim.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .comfyui_models import (
    _clamp_wan_resolution,
    is_image_checkpoint,
)

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (Maya's T-PLT-121 fix, ported here by T-PLT-122;
# precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


class ComfyUILtxWorkflowMixin:

    def _build_ltx_workflow(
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
        variant: str = "ltxv-2b-0.9.8-distilled-fp8",
    ) -> dict[str, Any]:
        """
        Build an LTX Video 2.3 distilled video workflow for ComfyUI.

        LTX 2.3 distilled is ~4x faster than Wan 2.2 Q4 on the same hardware
        (measured 210s for 25f 768x512 on GTX 1070 Ti, ~4.46 GB peak VRAM,
        no OOM). Designed for 8GB Pascal GPUs: T5 text encoder stays CPU
        offloaded, VAE decode uses tiling, latents snap to 4n+1 frames
        (LTX VAE patch grid), resolution clamped to 768x512 max.

        Node graph (native comfy_extras LTXV nodes + VideoHelperSuite):
          UNETLoader -> KSampler
          CLIPLoader(ltxv) -> CLIPTextEncode x2 -> LTXVConditioning -> KSampler
          EmptyLTXVLatentVideo -> KSampler (latent)
          VAELoader -> VAEDecode -> VHS_VideoCombine -> output MP4
        """
        # Resolve checkpoint: explicit ckpt_name first, then fall back to any
        # LTX checkpoint discoverable on the connected ComfyUI.
        if not ckpt_name:
            ckpt_name = self._get_available_ltx_checkpoint()

        # Text encoder (T5-XXL fp8 -- already staged on disk per decision-log).
        t5_name = "t5-xxl-fp8.safetensors"
        vae_name = "LTX23_video_vae_bf16.safetensors"

        # LTX VAE requires 4n+1 frames; snap within [8, 121], default 25.
        lt_frames = max(8, min(num_frames, 121))
        lt_frames = lt_frames - ((lt_frames - 1) % 4)

        # Clamp resolution to 768x512 max for 8GB, 16-aligned.
        lt_width, lt_height = self._clamp_ltx_resolution(width, height)

        # CRITICAL: For LTX guidance-distilled variants, CFG must be 1.0
        # (best practice from HuggingFace docs: "For guidance-distilled
        # variants of LTX-Video, set guidance_scale to 1.0")
        # High CFG on distilled models causes over-sharpening and artifacts.
        if "distilled" in variant.lower():
            cfg = 1.0
            logger.info("LTX distilled variant detected: forcing cfg=1.0 for best quality")

        logger.info(
            "LTX workflow model=%s t5=%s vae=%s ckpt=%s frames=%dx%d cfg=%.1f",
            variant,
            t5_name,
            vae_name,
            ckpt_name,
            lt_width,
            lt_height,
            cfg,
        )

        return {
            "prompt": {
                # 1: Load LTX model (fp8 distilled, fits 8GB).
                "1": {
                    "class_type": "UNETLoader",
                    "inputs": {
                        "unet_name": ckpt_name,
                        "weight_dtype": "default",
                    },
                },
                # 2: Load T5-XXL text encoder (CPU offloaded on 8GB).
                "2": {
                    "class_type": "CLIPLoader",
                    "inputs": {
                        "clip_name": t5_name,
                        "type": "ltxv",
                    },
                },
                # 3+4: Encode positive + negative prompts to CONDITIONING.
                # LTXVConditioning does NOT take raw text -- it retimes
                # existing conditioning, so CLIPTextEncode nodes are required.
                "3": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "clip": ["2", 0],
                        "text": prompt,
                    },
                },
                "4": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "clip": ["2", 0],
                        "text": negative_prompt,
                    },
                },
                # 5: Apply frame-rate conditioning (native comfy_extras node).
                "5": {
                    "class_type": "LTXVConditioning",
                    "inputs": {
                        "positive": ["3", 0],
                        "negative": ["4", 0],
                        "frame_rate": float(fps),
                    },
                },
                # 6: Create correctly-shaped LTX latents.
                "6": {
                    "class_type": "EmptyLTXVLatentVideo",
                    "inputs": {
                        "width": lt_width,
                        "height": lt_height,
                        "length": lt_frames,
                        "batch_size": 1,
                    },
                },
                # 7: Sample.
                "7": {
                    "class_type": "KSampler",
                    "inputs": {
                        "model": ["1", 0],
                        "positive": ["5", 0],
                        "negative": ["5", 1],
                        "latent_image": ["6", 0],
                        "seed": seed,
                        "steps": steps,
                        "cfg": cfg,
                        "sampler_name": sampler,
                        "scheduler": "normal",
                        "denoise": 1.0,
                    },
                },
                # 8: Load VAE.
                "8": {
                    "class_type": "VAELoader",
                    "inputs": {
                        "vae_name": vae_name,
                    },
                },
                # 9: Decode latent to images. Plain (untiled) VAEDecode avoids
                # the tile-seam color bleeding / saturation artifacts reported by
                # Lightricks (see #470) and the community (white grid seams).
                # Resolution is clamped to 768x512, so untiled decode fits 8GB.
                "9": {
                    "class_type": "VAEDecode",
                    "inputs": {
                        "vae": ["8", 0],
                        "samples": ["7", 0],
                    },
                },
                # 10: Combine frames to MP4.
                "10": {
                    "class_type": "VHS_VideoCombine",
                    "inputs": {
                        "images": ["9", 0],
                        "frame_rate": fps,
                        "loop_count": 0,
                        "filename_prefix": "NativeMediaAI_LTX",
                        "format": "video/h264-mp4",
                        "pingpong": False,
                        "save_output": True,
                    },
                },
            }
        }

    def _validate_animate_checkpoint(self, ckpt_name: str) -> None:
        """Validate that an AnimateDiff checkpoint is SD1.5-family.

        Raises ValueError with an actionable message for known non-SD
        checkpoints (Kandinsky, Hunyuan3D, etc.) that would fail deep inside
        ComfyUI with an opaque loader error.
        """
        if ckpt_name and not is_image_checkpoint(ckpt_name):
            raise ValueError(
                f"Checkpoint '{ckpt_name}' is not an SD1.5-family model and "
                "cannot drive the AnimateDiff video path. Pick an SD1.5 "
                "checkpoint, or a Wan 2.x GGUF variant for the native "
                "video path."
            )

    def _build_ltx_i2v_workflow(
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
        image_role: str = "first_frame",
        camera_motion: str = "none",
        motion_strength: float = 5.0,
    ) -> dict[str, Any]:
        """
        Build an LTX Video 2.3 distilled image-to-video workflow for ComfyUI.

        Uses ``LoadImage`` → ``VAEEncode`` → KSampler with denoise < 1.0
        to preserve the input image's structure while adding motion.

        Args:
            image_role: "first_frame" (animate this image), "inspiration"
                (style reference), or "editing_target" (modify elements).
            camera_motion: camera move type for motion conditioning.
            motion_strength: 1-10 motion intensity (higher = more change from source).
        """
        if not ckpt_name:
            ckpt_name = self._get_available_ltx_checkpoint()

        t5_name = "t5-xxl-fp8.safetensors"
        vae_name = "LTX23_video_vae_bf16.safetensors"

        lt_frames = max(8, min(num_frames, 121))
        lt_frames = lt_frames - ((lt_frames - 1) % 4)
        lt_width, lt_height = self._clamp_ltx_resolution(width, height)

        # LTX I2V: denoise controls how much of the input image is preserved
        # (lower = more faithful to source, higher = more motion/change)
        # Adjust based on motion_strength and image_role
        base_denoise = 0.7
        if image_role == "inspiration":
            denoise = min(base_denoise + 0.2, 0.95)  # More change for inspiration
        elif image_role == "editing_target":
            denoise = max(base_denoise - 0.15, 0.4)  # More faithful for editing
        else:
            denoise = base_denoise

        # Motion strength adjusts denoise: higher strength = more change
        denoise = min(0.95, max(0.3, denoise + (motion_strength - 5) * 0.05))

        if "distilled" in str(ckpt_name).lower():
            cfg = 1.0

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

        image_filename = Path(image_path).name

        logger.info(
            "LTX I2V workflow model=%s t5=%s vae=%s image=%s frames=%d denoise=%.2f role=%s motion=%s strength=%.1f",
            ckpt_name,
            t5_name,
            vae_name,
            image_filename,
            lt_frames,
            denoise,
            image_role,
            camera_motion,
            motion_strength,
        )

        # Enhance prompt with camera motion
        enhanced_prompt = f"{prompt}{motion_suffix}" if motion_suffix else prompt

        return {
            "prompt": {
                # 1: Load LTX model (fp8 distilled, fits 8GB).
                "1": {
                    "class_type": "UNETLoader",
                    "inputs": {"unet_name": ckpt_name, "weight_dtype": "default"},
                },
                # 2: Load T5-XXL text encoder (CPU offloaded on 8GB).
                "2": {
                    "class_type": "CLIPLoader",
                    "inputs": {"clip_name": t5_name, "type": "ltxv"},
                },
                # 3+4: Encode prompts to CONDITIONING (see T2V builder --
                # LTXVConditioning retimes conditioning, it does not encode text).
                "3": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "clip": ["2", 0],
                        "text": enhanced_prompt,
                    },
                },
                "4": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {
                        "clip": ["2", 0],
                        "text": negative_prompt,
                    },
                },
                # 5: Apply frame-rate conditioning.
                "5": {
                    "class_type": "LTXVConditioning",
                    "inputs": {
                        "positive": ["3", 0],
                        "negative": ["4", 0],
                        "frame_rate": float(fps),
                    },
                },
                # 6: Load VAE (needed by both LTXVImgToVideo and VAEDecode).
                "6": {
                    "class_type": "VAELoader",
                    "inputs": {"vae_name": vae_name},
                },
                # 7: Load the start image.
                "7": {
                    "class_type": "LoadImage",
                    "inputs": {"image": image_filename},
                },
                # 8: Build the I2V latent + conditioned embeds from the image.
                # (Replaces the old VAEEncode+EmptyLTXVLatentVideo pair, whose
                # encoded image was never wired into the sampler.)
                "8": {
                    "class_type": "LTXVImgToVideo",
                    "inputs": {
                        "positive": ["5", 0],
                        "negative": ["5", 1],
                        "vae": ["6", 0],
                        "image": ["7", 0],
                        "width": lt_width,
                        "height": lt_height,
                        "length": lt_frames,
                        "batch_size": 1,
                        "strength": 1.0,
                    },
                },
                # 9: KSampler with denoise < 1.0 (image-to-video).
                "9": {
                    "class_type": "KSampler",
                    "inputs": {
                        "model": ["1", 0],
                        "positive": ["8", 0],
                        "negative": ["8", 1],
                        "latent_image": ["8", 2],
                        "seed": seed,
                        "steps": steps,
                        "cfg": cfg,
                        "sampler_name": "euler",
                        "scheduler": "normal",
                        "denoise": denoise,
                    },
                },
                # 10: Decode latent to images.
                "10": {
                    "class_type": "VAEDecode",
                    "inputs": {"vae": ["6", 0], "samples": ["9", 0]},
                },
                # 11: Combine frames to MP4.
                "11": {
                    "class_type": "VHS_VideoCombine",
                    "inputs": {
                        "images": ["10", 0],
                        "frame_rate": fps,
                        "loop_count": 0,
                        "filename_prefix": "NativeMediaAI_LTXI2V",
                        "format": "video/h264-mp4",
                        "pingpong": False,
                        "save_output": True,
                    },
                },
            }
        }

    def _build_i2v_workflow(
        self,
        *,
        is_ltx: bool,
        prompt_text: str,
        negative_text: str,
        steps: int,
        cfg_scale: float,
        width: int,
        height: int,
        seed: int,
        num_frames: int,
        fps: int,
        image_path: str,
        ckpt_name: str,
        model_variant: str,
        image_role: str = "first_frame",
        camera_motion: str = "none",
        motion_strength: float = 5.0,
    ) -> tuple[dict[str, Any], int, str]:
        """
        Build an image-to-video workflow (Wan TI2V or LTX I2V).

        Returns (workflow, eff_frames, model_label).
        """
        if is_ltx:
            width, height = self._clamp_ltx_resolution(width, height)
            lt_frames = num_frames if num_frames > 8 else 25
            lt_frames = min(lt_frames, 121)
            lt_frames = lt_frames - ((lt_frames - 1) % 4)
            workflow = self._build_ltx_i2v_workflow(
                prompt_text,
                negative_text,
                steps,
                cfg_scale,
                width,
                height,
                seed,
                lt_frames,
                fps,
                image_path,
                ckpt_name=ckpt_name,
                image_role=image_role,
                camera_motion=camera_motion,
                motion_strength=motion_strength,
            )
            return workflow, lt_frames, "LTX 2.3 distilled (I2V)"

        # Wan TI2V path (default for I2V when not LTX)
        width, height = _clamp_wan_resolution(width, height)
        wan_frames = num_frames if num_frames > 16 else 81
        wan_frames = min(wan_frames, 121)
        wan_frames = wan_frames - ((wan_frames - 1) % 4)
        workflow = self._build_wan_i2v_workflow(
            prompt_text,
            negative_text,
            steps,
            cfg_scale,
            width,
            height,
            seed,
            wan_frames,
            fps,
            image_path,
            ckpt_name=ckpt_name,
            variant=model_variant,
            image_role=image_role,
            camera_motion=camera_motion,
            motion_strength=motion_strength,
        )
        return workflow, wan_frames, "Wan 2.2 GGUF (I2V)"

    def _clamp_ltx_resolution(self, width: int, height: int) -> tuple[int, int]:
        """Clamp a resolution into the 896x512 8GB box, 16-aligned.

        Updated 2026-10-28: Increased from 768x512 to 896x512 for better quality.
        LTX 2.3 distilled supports up to 1280x720 on larger GPUs; 896x512 is
        a reasonable quality compromise for 8GB Pascal GPUs while staying safe.
        Preserves aspect ratio; never upscales.
        """
        try:
            w, h = int(width), int(height)
        except (TypeError, ValueError):
            return 896, 512
        if w <= 0 or h <= 0:
            return 896, 512
        scale = min(1.0, 896 / w, 512 / h)
        w = max(16, int(w * scale) // 16 * 16)
        h = max(16, int(h * scale) // 16 * 16)
        return w, h

    def _get_available_ltx_checkpoint(self) -> str:
        """Find the best available LTX checkpoint.

        Real on-disk names (verified via ComfyUI object_info / models dir):
        ``ltxv-2b-0.9.8-distilled-fp8.safetensors`` etc. in
        ``models/diffusion_models/``.
        """
        preferred = [
            "ltxv-2b-0.9.8-distilled-fp8.safetensors",
            "ltxv-2b-0.9.8-distilled-fp8.gguf",
            "ltxv-2b-0.9.8.safetensors",
        ]
        available = getattr(self, "_available_checkpoints", [])
        if available:
            for name in preferred:
                if name in available:
                    return name
            # Fallback: first ltx entry
            for name in available:
                if "ltx" in name.lower():
                    return name
        return preferred[0]
