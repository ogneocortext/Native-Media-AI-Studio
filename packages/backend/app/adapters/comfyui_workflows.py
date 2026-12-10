"""
ComfyUI workflow builders (mixin for ComfyUIAdapter).

Extracted from adapters/comfyui.py (T-PLT-120): the _build_*_workflow
methods verbatim. They only use self-contained helpers (comfyui_models)
and other adapter methods, so a mixin preserves behaviour exactly -
ComfyUIAdapter(ComfyUIWorkflowMixin, BaseAdapter) exposes the same
method set.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ..core.comfyui_client import resolve_models_dir
from ..core.model_tiers import classify_model_variant
from .comfyui_models import (
    _GGUF_CLIP_CANDIDATES,
    _GGUF_VAE_CANDIDATES,
    _clamp_wan_resolution,
    _gguf_image_family,
    _map_scheduler,
    _resolve_model_file,
    _resolve_wan_assets,
    is_gguf_image_model,
    is_image_checkpoint,
)

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (T-PLT-121; precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


class ComfyUIWorkflowMixin:

    def _build_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        sampler: str,
        scheduler: str = "normal",
        ckpt_name: str = "",
    ) -> dict[str, Any]:
        """
        Build a minimal ComfyUI workflow for text-to-image.

        GGUF UNet models (flux*, sd3*) get a UNETLoader+multi-CLIP graph;
        safetensors checkpoints keep the CheckpointLoaderSimple graph.
        """
        if ckpt_name and is_gguf_image_model(ckpt_name):
            return self._build_gguf_image_workflow(
                prompt,
                negative_prompt,
                steps,
                cfg,
                width,
                height,
                seed,
                sampler,
                scheduler,
                ckpt_name,
            )
        checkpoint = ckpt_name or self._get_available_checkpoint()
        # Use ComfyUI's simpler prompt endpoint
        return {
            "prompt": {
                "3": {
                    "class_type": "KSampler",
                    "inputs": {
                        "seed": seed,
                        "steps": steps,
                        "cfg": cfg,
                        "sampler_name": sampler,
                        "scheduler": _map_scheduler(scheduler),
                        "denoise": 1.0,
                        "model": ["4", 0],
                        "positive": ["6", 0],
                        "negative": ["7", 0],
                        "latent_image": ["5", 0],
                    },
                },
                "4": {
                    "class_type": "CheckpointLoaderSimple",
                    "inputs": {"ckpt_name": checkpoint},
                },
                "5": {
                    "class_type": "EmptyLatentImage",
                    "inputs": {"batch_size": 1, "height": height, "width": width},
                },
                "6": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {"clip": ["4", 1], "text": prompt},
                },
                "7": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {"clip": ["4", 1], "text": negative_prompt},
                },
                "8": {
                    "class_type": "VAEDecode",
                    "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
                },
                "9": {
                    "class_type": "SaveImage",
                    "inputs": {"filename_prefix": "NativeMediaAI", "images": ["8", 0]},
                },
            }
        }

    def _build_gguf_image_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        sampler: str,
        scheduler: str,
        ckpt_name: str,
    ) -> dict[str, Any]:
        """Dispatch a GGUF UNet image model to its family workflow."""
        family = _gguf_image_family(ckpt_name)
        if family == "flux":
            return self._build_flux_gguf_workflow(
                prompt,
                negative_prompt,
                steps,
                cfg,
                width,
                height,
                seed,
                sampler,
                scheduler,
                ckpt_name,
            )
        return self._build_sd35_gguf_workflow(
            prompt,
            negative_prompt,
            steps,
            cfg,
            width,
            height,
            seed,
            sampler,
            scheduler,
            ckpt_name,
        )

    def _build_flux_gguf_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        sampler: str,
        scheduler: str,
        ckpt_name: str,
    ) -> dict[str, Any]:
        """FLUX.1 GGUF txt2img: UnetLoaderGGUF + DualCLIPLoaderGGUF(clip_l+t5)
        + ae.safetensors VAE.

        FLUX conditions through a guidance embedding, not classic CFG --
        schnell is guidance-distilled (no FluxGuidance node, cfg=1, ~4
        steps); dev gets FluxGuidance(3.5) and also runs cfg=1. The passed
        cfg is ignored for both.
        """
        clip_l = _resolve_model_file(
            _GGUF_CLIP_CANDIDATES["flux_clip_l"], ("text_encoders", "clip")
        )
        t5 = _resolve_model_file(_GGUF_CLIP_CANDIDATES["flux_t5"], ("text_encoders", "clip"))
        vae = _resolve_model_file(_GGUF_VAE_CANDIDATES["flux"], ("vae",))
        is_schnell = "schnell" in ckpt_name.lower()
        if is_schnell and steps > 8:
            # schnell is distilled for ~4 steps; extra steps just burn VRAM
            # time on this card (verified ~10 min/step at 512^2 GGUF).
            logger.info("flux-schnell: clamping steps %d -> 8 (distilled model)", steps)
            steps = 8
        logger.info(
            "Flux GGUF workflow model=%s clip_l=%s t5=%s vae=%s steps=%d",
            ckpt_name, clip_l, t5, vae, steps,
        )

        nodes: dict[str, Any] = {
            "1": {
                "class_type": "UnetLoaderGGUF",
                "inputs": {"unet_name": ckpt_name},
            },
            "2": {
                "class_type": "DualCLIPLoaderGGUF",
                "inputs": {
                    "clip_name1": clip_l,
                    "clip_name2": t5,
                    "type": "flux",
                },
            },
            "3": {
                "class_type": "VAELoader",
                "inputs": {"vae_name": vae},
            },
            "4": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["2", 0], "text": prompt},
            },
            "5": {
                "class_type": "CLIPTextEncode",
                "inputs": {"clip": ["2", 0], "text": negative_prompt},
            },
            "6": {
                "class_type": "EmptyLatentImage",
                "inputs": {"batch_size": 1, "height": height, "width": width},
            },
        }
        positive_ref = ["4", 0]
        if not is_schnell:
            # FLUX.1 dev: guidance embedding replaces CFG (official 3.5).
            nodes["10"] = {
                "class_type": "FluxGuidance",
                "inputs": {"conditioning": ["4", 0], "guidance": 3.5},
            }
            positive_ref = ["10", 0]
        nodes.update(
            {
                "7": {
                    "class_type": "KSampler",
                    "inputs": {
                        "seed": seed,
                        "steps": steps,
                        "cfg": 1.0,
                        "sampler_name": sampler,
                        "scheduler": _map_scheduler(scheduler),
                        "denoise": 1.0,
                        "model": ["1", 0],
                        "positive": positive_ref,
                        "negative": ["5", 0],
                        "latent_image": ["6", 0],
                    },
                },
                "8": {
                    "class_type": "VAEDecode",
                    "inputs": {"samples": ["7", 0], "vae": ["3", 0]},
                },
                "9": {
                    "class_type": "SaveImage",
                    "inputs": {"filename_prefix": "NativeMediaAI", "images": ["8", 0]},
                },
            }
        )
        return {"prompt": nodes}

    def _build_sd35_gguf_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        steps: int,
        cfg: float,
        width: int,
        height: int,
        seed: int,
        sampler: str,
        scheduler: str,
        ckpt_name: str,
    ) -> dict[str, Any]:
        """SD3.5 GGUF txt2img: UnetLoaderGGUF + TripleCLIPLoaderGGUF
        (clip_l + clip_g + t5) + sd3_vae.safetensors.

        TripleCLIPLoaderGGUF defaults to clip type "sd3" (its INPUT_TYPES
        declares no type input), so none is sent. cfg is honored -- SD3.5
        is not guidance-distilled the way FLUX is.
        """
        clip_l = _resolve_model_file(_GGUF_CLIP_CANDIDATES["sd3_clip_l"], ("text_encoders", "clip"))
        clip_g = _resolve_model_file(_GGUF_CLIP_CANDIDATES["sd3_clip_g"], ("text_encoders", "clip"))
        t5 = _resolve_model_file(_GGUF_CLIP_CANDIDATES["sd3_t5"], ("text_encoders", "clip"))
        vae = _resolve_model_file(_GGUF_VAE_CANDIDATES["sd3"], ("vae",))
        if "turbo" in ckpt_name.lower():
            # SD3.5 Turbo is distilled: official recipe is 4 steps at
            # cfg ~1.2. High CFG oversaturates; extra steps just waste time.
            if steps > 8:
                logger.info("sd3.5 turbo: clamping steps %d -> 8 (distilled)", steps)
                steps = 8
            if cfg > 2.0:
                logger.info("sd3.5 turbo: clamping cfg %.1f -> 2.0 (distilled)", cfg)
                cfg = 2.0
        logger.info(
            "SD3.5 GGUF workflow model=%s clip_l=%s clip_g=%s t5=%s vae=%s steps=%d cfg=%.1f",
            ckpt_name, clip_l, clip_g, t5, vae, steps, cfg,
        )

        return {
            "prompt": {
                # SD3/SD3.5 are flow-matching models; shift=3.0 is the value
                # the official SD3.5 templates ship with.
                "10": {
                    "class_type": "ModelSamplingSD3",
                    "inputs": {"model": ["1", 0], "shift": 3.0},
                },
                "1": {
                    "class_type": "UnetLoaderGGUF",
                    "inputs": {"unet_name": ckpt_name},
                },
                "2": {
                    "class_type": "TripleCLIPLoaderGGUF",
                    "inputs": {
                        "clip_name1": clip_l,
                        "clip_name2": clip_g,
                        "clip_name3": t5,
                    },
                },
                "3": {
                    "class_type": "VAELoader",
                    "inputs": {"vae_name": vae},
                },
                "4": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {"clip": ["2", 0], "text": prompt},
                },
                "5": {
                    "class_type": "CLIPTextEncode",
                    "inputs": {"clip": ["2", 0], "text": negative_prompt},
                },
                "6": {
                    "class_type": "EmptyLatentImage",
                    "inputs": {"batch_size": 1, "height": height, "width": width},
                },
                "7": {
                    "class_type": "KSampler",
                    "inputs": {
                        "seed": seed,
                        "steps": steps,
                        "cfg": cfg,
                        "sampler_name": sampler,
                        "scheduler": _map_scheduler(scheduler),
                        "denoise": 1.0,
                        "model": ["10", 0],
                        "positive": ["4", 0],
                        "negative": ["5", 0],
                        "latent_image": ["6", 0],
                    },
                },
                "8": {
                    "class_type": "VAEDecode",
                    "inputs": {"samples": ["7", 0], "vae": ["3", 0]},
                },
                "9": {
                    "class_type": "SaveImage",
                    "inputs": {"filename_prefix": "NativeMediaAI", "images": ["8", 0]},
                },
            }
        }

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

        8GB/Pascal notes (see knowledge-library/video-generation-vram-2026.md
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
        knowledge-library/hardware-verified-models.md section2: 8 camera LoRAs,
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
