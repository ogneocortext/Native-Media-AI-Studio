"""
ComfyUI image workflow builders (ComfyUIAdapter mixin).

Split from comfyui_workflows.py (T-PLT-121; originally T-PLT-120):
the text-to-image _build_* methods verbatim. Mixin inheritance keeps
the exposed method set identical.
"""

from __future__ import annotations

import logging
from typing import Any

from .comfyui_models import (
    _GGUF_CLIP_CANDIDATES,
    _GGUF_VAE_CANDIDATES,
    _gguf_image_family,
    _is_flux3_model,
    _map_scheduler,
    _resolve_model_file,
    is_gguf_image_model,
)

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (Maya's T-PLT-121 fix, ported here by T-PLT-122;
# precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


class ComfyUIImageWorkflowMixin:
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
        lora_name: str = "",
        lora_strength: float = 1.0,
        *,
        hires_fix: bool = False,
        hires_upscale: float = 1.5,
        hires_denoise: float = 0.45,
        hires_steps: int = 15,
        clip_skip: int = 1,
    ) -> dict[str, Any]:
        """
        Build a minimal ComfyUI workflow for text-to-image.

        GGUF UNet models (flux*, sd3*) get a UNETLoader+multi-CLIP graph;
        safetensors checkpoints keep the CheckpointLoaderSimple graph.

        With ``lora_name`` set (T-PLT-153), a LoraLoader node ("10") is
        inserted between the checkpoint loader and its consumers: the
        sampler reads the patched model, both text encodes read the
        patched clip, and the VAE keeps reading the loader directly.
        An empty ``lora_name`` returns the graph exactly as before.

        With ``hires_fix`` set (T-PLT-164), a two-pass hires fix workflow is
        built: pass 1 renders at native resolution (denoise 1.0), the latent
        is upscaled by ``hires_upscale``, and pass 2 refines at
        ``hires_denoise`` over fewer ``hires_steps``. Only the final decoded
        image is saved. This adds real detail beyond SDXL's native ~1MP
        limit where a single-pass generation saturates.

        With ``clip_skip`` >= 2 (T-PLT-202), a CLIPSetLastLayer node ("11")
        is inserted on the CLIP chain: the text encodes (and the LoRA, when
        present) read the skipped CLIP instead of the loader's raw output.
        Pony Diffusion V6 XL requires skip 2 -- its model card warns the
        output degrades without it. ``clip_skip`` 1 (the default) returns
        the graph exactly as before. The GGUF and Flux3 builders have their
        own CLIP wiring and do not take this node.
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
                lora_name,
                lora_strength,
                hires_fix=hires_fix,
                hires_upscale=hires_upscale,
                hires_denoise=hires_denoise,
                hires_steps=hires_steps,
            )
        if ckpt_name and _is_flux3_model(ckpt_name):
            return self._build_flux3_workflow(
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
                lora_name,
                lora_strength,
            )
        checkpoint = ckpt_name or self._get_available_checkpoint()
        # Use ComfyUI's simpler prompt endpoint
        workflow: dict[str, Any] = {"prompt": {}}
        nodes = workflow["prompt"]

        # --- Pass 1: native resolution ---
        nodes["3"] = {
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
        }
        nodes["4"] = {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": checkpoint},
        }
        nodes["5"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"batch_size": 1, "height": height, "width": width},
        }
        nodes["6"] = {
            "class_type": "CLIPTextEncode",
            "inputs": {"clip": ["4", 1], "text": prompt},
        }
        nodes["7"] = {
            "class_type": "CLIPTextEncode",
            "inputs": {"clip": ["4", 1], "text": negative_prompt},
        }
        # CLIP chain source for the text encodes (and for the LoRA, when
        # one is set): the loader's CLIP output, or the CLIPSetLastLayer
        # node's output when a clip skip is requested (T-PLT-202).
        clip_source: list[Any] = ["4", 1]
        if clip_skip >= 2:
            nodes["11"] = {
                "class_type": "CLIPSetLastLayer",
                "inputs": {
                    "clip": ["4", 1],
                    "stop_at_clip_layer": -clip_skip,
                },
            }
            clip_source = ["11", 0]
            nodes["6"]["inputs"]["clip"] = clip_source
            nodes["7"]["inputs"]["clip"] = clip_source
        if lora_name:
            nodes["10"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["4", 0],
                    "clip": clip_source,
                    "lora_name": lora_name,
                    "strength_model": lora_strength,
                    "strength_clip": lora_strength,
                },
            }
            nodes["3"]["inputs"]["model"] = ["10", 0]
            nodes["6"]["inputs"]["clip"] = ["10", 1]
            nodes["7"]["inputs"]["clip"] = ["10", 1]

        if hires_fix:
            # --- Pass 1: VAE decode (skip; we refine in pass 2) ---
            # Upscale the latent from pass 1
            upscale_node = str(len(nodes) + 1)
            nodes[upscale_node] = {
                "class_type": "UpscaleLatent",
                "inputs": {
                    "samples": ["3", 0],
                    "upscale_method": "bislerp",
                    "scale_by": hires_upscale,
                },
            }
            # Pass 2 KSampler over upscaled latent
            ksampler2_node = str(len(nodes) + 1)
            nodes[ksampler2_node] = {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed + 1,
                    "steps": hires_steps,
                    "cfg": cfg,
                    "sampler_name": sampler,
                    "scheduler": _map_scheduler(scheduler),
                    "denoise": hires_denoise,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": [upscale_node, 0],
                },
            }
            # Decode + save the refined latent
            vae2_node = str(len(nodes) + 1)
            nodes[vae2_node] = {
                "class_type": "VAEDecode",
                "inputs": {"samples": [ksampler2_node, 0], "vae": ["4", 2]},
            }
            save2_node = str(len(nodes) + 1)
            nodes[save2_node] = {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "NativeMediaAI", "images": [vae2_node, 0]},
            }
        else:
            # Single-pass: decode + save directly
            nodes["8"] = {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
            }
            nodes["9"] = {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "NativeMediaAI", "images": ["8", 0]},
            }

        return workflow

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
        lora_name: str = "",
        lora_strength: float = 1.0,
        *,
        hires_fix: bool = False,
        hires_upscale: float = 1.5,
        hires_denoise: float = 0.45,
        hires_steps: int = 15,
    ) -> dict[str, Any]:
        """Dispatch a GGUF UNet image model to its family workflow."""
        family = _gguf_image_family(ckpt_name)
        if family == "flux2_klein":
            return self._build_flux2_klein_workflow(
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
                lora_name,
                lora_strength,
            )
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
                lora_name,
                lora_strength,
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
            lora_name,
            lora_strength,
            hires_fix=hires_fix,
            hires_upscale=hires_upscale,
            hires_denoise=hires_denoise,
            hires_steps=hires_steps,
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
        lora_name: str = "",
        lora_strength: float = 1.0,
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
            ckpt_name,
            clip_l,
            t5,
            vae,
            steps,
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
        # Optional LoRA (T-PLT-153): patch the GGUF UNet and the dual CLIP
        # before conditioning/sampling. Node "11" is free in this graph
        # ("10" is FluxGuidance on dev). No LoRA = graph unchanged.
        model_ref: list[Any] = ["1", 0]
        if lora_name:
            nodes["11"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["1", 0],
                    "clip": ["2", 0],
                    "lora_name": lora_name,
                    "strength_model": lora_strength,
                    "strength_clip": lora_strength,
                },
            }
            nodes["4"]["inputs"]["clip"] = ["11", 1]
            nodes["5"]["inputs"]["clip"] = ["11", 1]
            model_ref = ["11", 0]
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
                        "model": model_ref,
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

    def _build_flux2_klein_workflow(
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
        lora_name: str = "",
        lora_strength: float = 1.0,
    ) -> dict[str, Any]:
        """FLUX.2 Klein GGUF txt2img: UnetLoaderGGUF + CLIPLoader(type=flux2,
        Qwen3-VL 4B TE) + flux2-vae + EmptyFlux2LatentImage, sampled via
        KSamplerSelect + Flux2Scheduler + CFGGuider + SamplerCustomAdvanced —
        the official template's node set. Flux2Scheduler derives sigmas from
        steps/width/height itself, so the caller's ``scheduler`` is unused.

        The distilled klein (any name without "base") is guidance-distilled
        for ~4 steps: steps clamp like schnell, and the graph hardwires
        cfg=1.0 with the negative conditioning zeroed out, matching the
        official distilled template. A future "base" GGUF takes the same
        graph but keeps the caller's cfg and negative prompt.
        """
        is_base = "base" in ckpt_name.lower()
        if not is_base and steps > 8:
            logger.info("flux2-klein distilled: clamping steps %d -> 8", steps)
            steps = 8
        # EmptyFlux2LatentImage floors to a 16px latent grid; snap the
        # request dims so Flux2Scheduler's seq_len matches the real latent.
        width -= width % 16
        height -= height % 16
        clip = _resolve_model_file(_GGUF_CLIP_CANDIDATES["flux2_klein"], ("text_encoders", "clip"))
        vae = _resolve_model_file(_GGUF_VAE_CANDIDATES["flux2_klein"], ("vae",))
        logger.info(
            "Flux2 Klein GGUF workflow model=%s clip=%s vae=%s steps=%d cfg=%.1f base=%s",
            ckpt_name,
            clip,
            vae,
            steps,
            cfg,
            is_base,
        )

        nodes: dict[str, Any] = {
            "1": {
                "class_type": "UnetLoaderGGUF",
                "inputs": {"unet_name": ckpt_name},
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {
                    "clip_name": clip,
                    "type": "flux2",
                    "device": "default",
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
                "class_type": "EmptyFlux2LatentImage",
                "inputs": {"width": width, "height": height, "batch_size": 1},
            },
            "7": {
                "class_type": "KSamplerSelect",
                "inputs": {"sampler_name": sampler},
            },
            "8": {
                "class_type": "Flux2Scheduler",
                "inputs": {"steps": steps, "width": width, "height": height},
            },
            "11": {
                "class_type": "RandomNoise",
                "inputs": {"noise_seed": seed},
            },
            "12": {
                "class_type": "SamplerCustomAdvanced",
                "inputs": {
                    "noise": ["11", 0],
                    "guider": ["9", 0],
                    "sampler": ["7", 0],
                    "sigmas": ["8", 0],
                    "latent_image": ["6", 0],
                },
            },
            "13": {
                "class_type": "VAEDecode",
                "inputs": {"samples": ["12", 0], "vae": ["3", 0]},
            },
            "14": {
                "class_type": "SaveImage",
                "inputs": {"filename_prefix": "NativeMediaAI", "images": ["13", 0]},
            },
        }
        if is_base:
            nodes["9"] = {
                "class_type": "CFGGuider",
                "inputs": {
                    "model": ["1", 0],
                    "positive": ["4", 0],
                    "negative": ["5", 0],
                    "cfg": cfg,
                },
            }
        else:
            # Distilled: guidance is baked in, so cfg=1 and the negative
            # conditioning is zeroed (official distilled template).
            nodes["10"] = {
                "class_type": "ConditioningZeroOut",
                "inputs": {"conditioning": ["5", 0]},
            }
            nodes["9"] = {
                "class_type": "CFGGuider",
                "inputs": {
                    "model": ["1", 0],
                    "positive": ["4", 0],
                    "negative": ["10", 0],
                    "cfg": 1.0,
                },
            }
        if lora_name:
            # Same contract as the other GGUF builders: patch UNet + CLIP
            # before conditioning/sampling. Node "15" is free in this graph.
            nodes["15"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["1", 0],
                    "clip": ["2", 0],
                    "lora_name": lora_name,
                    "strength_model": lora_strength,
                    "strength_clip": lora_strength,
                },
            }
            lora_id = "15"
            nodes["4"]["inputs"]["clip"] = [lora_id, 1]
            nodes["5"]["inputs"]["clip"] = [lora_id, 1]
            nodes["9"]["inputs"]["model"] = [lora_id, 0]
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
        lora_name: str = "",
        lora_strength: float = 1.0,
        *,
        hires_fix: bool = False,
        hires_upscale: float = 1.5,
        hires_denoise: float = 0.45,
        hires_steps: int = 15,
    ) -> dict[str, Any]:
        """SD3.5 GGUF txt2img: UnetLoaderGGUF + TripleCLIPLoaderGGUF
        (clip_l + clip_g + t5) + sd3_vae.safetensors.

        TripleCLIPLoaderGGUF defaults to clip type "sd3" (its INPUT_TYPES
        declares no type input), so none is sent. cfg is honored -- SD3.5
        is not guidance-distilled the way FLUX is.

        hires_fix is accepted for signature compatibility but not yet
        implemented for GGUF SD3.5; single-pass is used regardless.
        """
        del hires_fix, hires_upscale, hires_denoise, hires_steps  # unused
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
            ckpt_name,
            clip_l,
            clip_g,
            t5,
            vae,
            steps,
            cfg,
        )

        workflow: dict[str, Any] = {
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
        if lora_name:
            # Optional LoRA (T-PLT-153): patch UNet + triple CLIP first;
            # ModelSamplingSD3 then wraps the patched model, so the sampler
            # keeps reading node "10". No LoRA = graph unchanged.
            nodes = workflow["prompt"]
            nodes["11"] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": ["1", 0],
                    "clip": ["2", 0],
                    "lora_name": lora_name,
                    "strength_model": lora_strength,
                    "strength_clip": lora_strength,
                },
            }
            nodes["10"]["inputs"]["model"] = ["11", 0]
            nodes["4"]["inputs"]["clip"] = ["11", 1]
            nodes["5"]["inputs"]["clip"] = ["11", 1]
        return workflow

    def _build_flux3_workflow(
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
        lora_name: str = "",
        lora_strength: float = 1.0,
    ) -> dict[str, Any]:
        """Flux3 Klein txt2img: UNETLoader + CLIPLoader(type=flux3)
        + VAELoader(flux2-vae) + KSampler + VAEDecode.

        Flux3 loads through ComfyUI's UNETLoader from models/diffusion_models/,
        conditions through a Qwen3-VL 4B CLIP with type "flux3", and decodes
        through flux2-vae.safetensors. Steps are clamped to 8 like other
        distilled Flux models.
        """
        if steps > 8:
            logger.info("Flux3: clamping steps %d -> 8 (distilled model)", steps)
            steps = 8
        clip = _resolve_model_file(
            ["qwen3vl_4b_int8_convrot.safetensors"],
            ("text_encoders", "clip"),
        )
        vae = _resolve_model_file(
            ["flux2-vae.safetensors"],
            ("vae",),
        )
        logger.info(
            "Flux3 workflow model=%s clip=%s vae=%s steps=%d",
            ckpt_name,
            clip,
            vae,
            steps,
        )

        nodes: dict[str, Any] = {
            "1": {
                "class_type": "UNETLoader",
                "inputs": {"unet_name": ckpt_name, "weight_dtype": "default"},
            },
            "2": {
                "class_type": "CLIPLoader",
                "inputs": {
                    "clip_name": clip,
                    "type": "flux3",
                    "device": "default",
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
                    "cfg": 1.0,
                    "sampler_name": sampler,
                    "scheduler": _map_scheduler(scheduler),
                    "denoise": 1.0,
                    "model": ["1", 0],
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
        return {"prompt": nodes}
