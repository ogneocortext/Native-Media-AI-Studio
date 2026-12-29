"""
ComfyUI adapter.
Provides integration with ComfyUI for image generation.
Implements BaseAdapter interface for text-to-image generation.
"""

import asyncio
import base64
import json
import logging
import time
from pathlib import Path
from typing import Any

import aiohttp

from ..core import comfyui_client as _cu
from ..core.model_tiers import classify_model_variant, is_wan_8gb_model
from .base import AdapterStatus, BaseAdapter
from .comfyui_3d_workflows import ComfyUI3DWorkflowMixin
from .comfyui_image_workflows import ComfyUIImageWorkflowMixin
from .comfyui_ltx_workflows import ComfyUILtxWorkflowMixin
from .comfyui_models import (  # re-exported for compatibility (see __all__)
    _GGUF_CLIP_CANDIDATES,
    _GGUF_VAE_CANDIDATES,
    _QUEUE_BACKLOG_TIMEOUT,
    GGUF_IMAGE_FAMILIES,
    MAX_SEED,
    NON_IMAGE_CHECKPOINT_KEYWORDS,
    SAMPLER_MAP,
    TXT2IMG_EXCLUDED_CHECKPOINT_KEYWORDS,
    VALID_SCHEDULERS,
    _clamp_wan_resolution,
    _gguf_image_family,
    _map_sampler,
    _map_scheduler,
    _patch_comfy_aimdo_model_vbar,
    _resolve_model_file,
    _resolve_scheduler,
    _resolve_seed,
    _resolve_wan_assets,
    _sanitize_filename,
    is_gguf_image_model,
    is_image_checkpoint,
    is_txt2img_checkpoint,
)
from .comfyui_video_workflows import ComfyUIVideoWorkflowMixin
from .comfyui_wan_workflows import ComfyUIWanWorkflowMixin

logger = logging.getLogger(__name__)

# Names originally defined in this module, now living in comfyui_models;
# listed here so the re-export imports above are (a) intentional and
# (b) visible as the module's compatibility surface.
__all__ = [
    "ComfyUIAdapter",
    "ComfyUIImageWorkflowMixin",
    "ComfyUILtxWorkflowMixin",
    "ComfyUIVideoWorkflowMixin",
    "ComfyUIWanWorkflowMixin",
    "GGUF_IMAGE_FAMILIES",
    "MAX_SEED",
    "NON_IMAGE_CHECKPOINT_KEYWORDS",
    "SAMPLER_MAP",
    "TXT2IMG_EXCLUDED_CHECKPOINT_KEYWORDS",
    "VALID_SCHEDULERS",
    "_GGUF_CLIP_CANDIDATES",
    "_GGUF_VAE_CANDIDATES",
    "_QUEUE_BACKLOG_TIMEOUT",
    "_clamp_wan_resolution",
    "_gguf_image_family",
    "_map_sampler",
    "_map_scheduler",
    "_patch_comfy_aimdo_model_vbar",
    "_resolve_model_file",
    "_resolve_scheduler",
    "_resolve_seed",
    "_resolve_wan_assets",
    "_sanitize_filename",
    "is_gguf_image_model",
    "is_image_checkpoint",
    "is_txt2img_checkpoint",
]


class ComfyUIAdapter(
    ComfyUIImageWorkflowMixin,
    ComfyUIVideoWorkflowMixin,
    ComfyUIWanWorkflowMixin,
    ComfyUILtxWorkflowMixin,
    ComfyUI3DWorkflowMixin,
    BaseAdapter,
):
    """
    Adapter for ComfyUI API.

    Supports:
    - Text-to-image generation via ComfyUI workflow
    - Image-to-video and text-to-video via ComfyUI workflow
    - Local 3D generation via ComfyUI custom nodes (Stable Fast 3D, Point-E,
      Shap-E, TripoSR) — all models run locally, no cloud API calls
    - Queue-based prompt execution
    - Image retrieval from ComfyUI history
    """

    def __init__(
        self,
        base_url: str | None = None,
        *,
        mock_mode: bool = False,
    ):
        from ..core.config import config as _cfg

        _base = base_url or _cfg.comfyui_url
        super().__init__(_base, "ComfyUI", mock_mode=mock_mode)
        self._current_prompt_id: str | None = None
        self._last_health_log: str | None = None
        self._available_checkpoints: list[str] = []
        self._available_motion_modules: list[str] = []
        _patch_comfy_aimdo_model_vbar()

    async def _fetch_available_checkpoints(self) -> list[str]:
        """Fetch available checkpoints from ComfyUI"""
        try:
            session = await self._get_session()
            async with session.get(
                f"{self.base_url}/object_info/CheckpointLoaderSimple",
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return _cu.extract_combo_options(
                        data.get("CheckpointLoaderSimple", {}), "ckpt_name"
                    )
        except Exception as e:
            logger.warning(f"Failed to fetch available checkpoints: {e}")
        return []

    def _get_available_checkpoint(self) -> str:
        """Get the best available checkpoint for image generation."""
        # Prefer modern image checkpoints for txt2img; SD1.5 checkpoints are
        # excluded (AnimateDiff base only -- see TXT2IMG_EXCLUDED keywords).
        preferred_checkpoints = [
            "animagine-xl-4.0.safetensors",
        ]

        # Check if any preferred checkpoint is available
        if self._available_checkpoints:
            for preferred in preferred_checkpoints:
                if preferred in self._available_checkpoints:
                    return preferred
            # Return first available that's usable for txt2img
            # (kandinsky/triposr/stable-fast are not SD-family either --
            # never auto-select them for txt2img)
            for cp in self._available_checkpoints:
                if is_txt2img_checkpoint(cp):
                    return cp

        # Fallback to default
        return preferred_checkpoints[0]

    async def _fetch_available_motion_modules(self) -> list[str]:
        """Fetch motion modules from the AnimateDiff loader's option list."""
        try:
            session = await self._get_session()
            async with session.get(
                f"{self.base_url}/object_info/ADE_AnimateDiffLoaderWithContext",
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return _cu.extract_combo_options(
                        data.get("ADE_AnimateDiffLoaderWithContext", {}), "model_name"
                    )
        except Exception as e:
            logger.warning(f"Failed to fetch available motion modules: {e}")
        return []

    def _get_available_motion_module(self) -> str:
        """Get the best available AnimateDiff motion module.

        Reads the live ``ADE_AnimateDiffLoaderWithContext`` option list
        (fetched on connect) -- never the checkpoint list. Prefers
        ``mm_sd_v15_v2.ckpt``: it is the only module both present on disk
        (1.7GB) AND listed by ComfyUI, and the motion LoRAs were designed
        for v2 (see knowledge-library/performance/hardware-verified-models.md section2).
        """
        preferred_motion_modules = [
            "mm_sd_v15_v2.ckpt",
            "mm_sd15_v3.safetensors",
            "mm-Stabilized_high.ckpt",
        ]
        available = getattr(self, "_available_motion_modules", [])
        if available:
            for preferred in preferred_motion_modules:
                if preferred in available:
                    return preferred
            return available[0]
        return preferred_motion_modules[0]

    async def health_check(self) -> bool:
        """Check if ComfyUI is available

        Retries on transient failures (network errors, timeouts) for up to
        6 seconds total. ComfyUI may be temporarily busy processing a
        large queue, during which /system_stats can time out. Retrying
        avoids flaky health results under load.
        """
        deadline = time.monotonic() + 6.0
        while True:
            try:
                result = await self._health_check_attempt()
                if result is True:
                    return True
                if result is False:
                    return False  # non-200: don't retry
                # result is None: transient failure, retry below
            except Exception:
                pass  # network error or timeout, retry below
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            await asyncio.sleep(min(2.0, remaining))

        self.set_status(AdapterStatus.ERROR)
        return False

    async def _health_check_attempt(self) -> bool | None:
        """Single /system_stats attempt.

        Returns True on success, False on non-200 (don't retry), None on
        transient failure (network error, timeout) to trigger retry.
        """
        session = await self._get_session()
        async with session.get(
            f"{self.base_url}/system_stats",
            timeout=aiohttp.ClientTimeout(total=5),
        ) as resp:
            if resp.status == 200:
                if self._status != AdapterStatus.CONNECTED:
                    logger.info("ComfyUI is now online")
                    # Fetch available checkpoints + motion modules when connecting
                    self._available_checkpoints = await self._fetch_available_checkpoints()
                    if self._available_checkpoints:
                        logger.info(f"Available checkpoints: {self._available_checkpoints[:3]}")
                    self._available_motion_modules = await self._fetch_available_motion_modules()
                    if self._available_motion_modules:
                        logger.info(f"Available motion modules: {self._available_motion_modules}")
                    self._last_health_log = None
                self.set_status(AdapterStatus.CONNECTED)
                return True
            # Non-200 response, not retryable
            if self._last_health_log != f"HTTP {resp.status}":
                self._last_health_log = f"HTTP {resp.status}"
                logger.warning("ComfyUI health check returned HTTP %s", resp.status)
            self.set_status(AdapterStatus.ERROR)
            return False

    async def generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """
        Generate an image or video using ComfyUI.

        Builds a text-to-image or AnimateDiff video workflow based on params.
        """
        is_video = params.get("video", False) or params.get("num_frames", 1) > 1

        if is_video:
            return await self._generate_video(params)
        return await self._generate_image(params)

    async def submit_only(self, params: dict[str, Any]) -> str:
        """Submit a prompt to ComfyUI and return the prompt_id immediately."""
        logger.debug("submit_only called with params=%s", params)
        prompt_text = params.get("prompt", "")
        negative_text = params.get("negative_prompt", "")
        steps = params.get("steps", 30)
        cfg_scale = params.get("cfg_scale", 6.0)
        width = params.get("width", 768)
        height = params.get("height", 512)
        # Accept both "sampler_name" (adapter convention) and "sampler"
        # (queue job convention) so queued jobs don't silently fall back.
        comfy_sampler = _map_sampler(
            params.get("sampler_name", params.get("sampler", "euler_ancestral"))
        )
        scheduler = _resolve_scheduler(
            params.get("sampler_name", params.get("sampler", "euler_ancestral")),
            params.get("scheduler"),
        )
        actual_seed = _resolve_seed(params.get("seed", -1))

        # Build workflow
        workflow = self._build_workflow(
            prompt_text,
            negative_text,
            steps,
            cfg_scale,
            width,
            height,
            actual_seed,
            comfy_sampler,
            scheduler=scheduler,
            ckpt_name=params.get("ckpt_name", ""),
            lora_name=params.get("lora_name", ""),
            lora_strength=float(params.get("lora_strength", 1.0)),
            clip_skip=int(params.get("clip_skip", 1) or 1),
        )

        logger.debug("workflow built: %s", json.dumps(workflow)[:200])

        # Submit workflow and return prompt_id
        try:
            prompt_id = await self._submit_prompt(workflow)
            self._current_prompt_id = prompt_id
            logger.debug("prompt submitted: %s", prompt_id)
            return prompt_id
        except Exception as e:
            logger.debug("submit failed: %s", e)
            raise

    async def _generate_image(self, params: dict[str, Any]) -> dict[str, Any]:
        """Generate a still image using ComfyUI."""
        prompt_text = params.get("prompt", "")
        negative_text = params.get("negative_prompt", "")
        steps = params.get("steps", 30)
        cfg_scale = params.get("cfg_scale", 6.0)
        width = params.get("width", 768)
        height = params.get("height", 512)
        sampler_name = params.get("sampler_name", params.get("sampler", "euler_ancestral"))

        comfy_sampler = _map_sampler(sampler_name)
        scheduler = _resolve_scheduler(sampler_name, params.get("scheduler"))
        actual_seed = _resolve_seed(params.get("seed", -1))

        # Build a minimal workflow: checkpoint -> clip text encode -> ksampler -> save
        # This uses ComfyUI's API workflow format
        workflow = self._build_workflow(
            prompt_text,
            negative_text,
            steps,
            cfg_scale,
            width,
            height,
            actual_seed,
            comfy_sampler,
            scheduler=scheduler,
            ckpt_name=params.get("ckpt_name", ""),
            lora_name=params.get("lora_name", ""),
            lora_strength=float(params.get("lora_strength", 1.0)),
            clip_skip=int(params.get("clip_skip", 1) or 1),
        )

        # Submit workflow to ComfyUI
        prompt_id = await self._submit_prompt(workflow)
        self._current_prompt_id = prompt_id

        # Wait for completion and record performance metrics
        start_time = time.monotonic()
        image_data = await self._wait_for_result(prompt_id)
        duration_seconds = time.monotonic() - start_time

        # Read ComfyUI's own execution_time from history for comparison
        comfyui_exec_time = 0.0
        try:
            history = await _cu.fetch_history(self.base_url, prompt_id, timeout=5)
            entry = history.get(prompt_id, {})
            status_info = entry.get("status", {})
            comfyui_exec_time = float(status_info.get("execution_time", 0.0) or 0.0)
        except Exception:
            pass

        from ..services.comfyui_performance import record_comfyui_run

        record_comfyui_run(
            prompt_id=prompt_id,
            workflow_type="image",
            model_name=params.get("ckpt_name", ""),
            seed=actual_seed,
            steps=steps,
            cfg=cfg_scale,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            comfyui_execution_time=comfyui_exec_time,
            status="completed",
        )

        return {
            "image": image_data,
            "seed": actual_seed,
            "prompt_id": prompt_id,
            "info": f"Steps: {steps}, CFG: {cfg_scale}, Size: {width}x{height}, Sampler: {sampler_name}",
        }

    async def _upload_input_image(self, image_path: str, params: dict[str, Any]) -> str:
        """Upload an I2V input image to ComfyUI ``input/``; return its stored name.

        When the job declares width/height, the image is first resized
        to those generation dimensions via the CUDA image prep helper
        (T-PLT-48); undeclared -> historical raw pass-through. Prep
        failure falls back to the original file with a warning, and an
        upload failure falls back to the bare filename (LoadImage may
        still resolve it if the file is already in ``input/``).
        """
        upload_source: str | Path = image_path
        prepped_bytes: bytes | None = None
        if params.get("width") is not None or params.get("height") is not None:
            try:
                from ..services.cuda import prepare_image_for_comfyui

                raw = Path(image_path).read_bytes()
                candidate = prepare_image_for_comfyui(
                    raw,
                    width=params.get("width"),
                    height=params.get("height"),
                )
                if candidate is not raw:
                    prepped_bytes = candidate
            except Exception as e:
                logger.warning(
                    "I2V: image prep failed for %s (%s); uploading original",
                    image_path,
                    e,
                )
        try:
            if prepped_bytes is not None:
                png_name = Path(image_path).with_suffix(".png").name
                upload_result = await _cu.upload_image_bytes(
                    self.base_url, prepped_bytes, filename=png_name
                )
            else:
                upload_result = await _cu.upload_image(self.base_url, upload_source)
            stored = upload_result.get("name", Path(image_path).name)
            logger.info("I2V: uploaded %s to ComfyUI input as %s", image_path, stored)
            return stored
        except Exception as e:
            logger.warning("I2V: failed to upload image %s: %s", image_path, e)
            return Path(image_path).name

    async def _generate_video(self, params: dict[str, Any]) -> dict[str, Any]:
        """Generate a video using AnimateDiff, Wan 2.2 GGUF, or LTX via ComfyUI.

        Supports both text-to-video (no image_path) and image-to-video
        (image_path set -- image uploaded to ComfyUI input/ then routed to
        an I2V workflow: WanVideoStartEndImage for Wan, LoadImage+VAEEncode
        for LTX).
        """
        prompt_text = params.get("prompt", "")
        negative_text = params.get("negative_prompt", "blurry, bad quality, distorted, static")
        steps = params.get("steps", 25)
        cfg_scale = params.get("cfg_scale", 5.0)
        width = params.get("width", 768)
        height = params.get("height", 512)
        seed = params.get("seed", -1)
        sampler_name = params.get("sampler_name", params.get("sampler", "euler_ancestral"))
        num_frames = params.get("num_frames", 24)
        fps = params.get("fps", 12)
        ckpt_name = params.get("ckpt_name", "")
        model_variant = params.get("model_variant", "standard")
        image_path = params.get("image_path")  # None for T2V, set for I2V
        image_role = params.get("image_role", "first_frame")  # I2V role
        camera_motion = params.get("camera_motion", "none")  # camera move
        motion_strength = params.get("motion_strength", 5.0)  # 1-10 intensity
        enrich_prompt = params.get("enrich_prompt", False)  # LLM enhancement

        # Apply prompt enhancement if requested
        if enrich_prompt and prompt_text:
            prompt_text = f"High-quality, detailed, cinematic: {prompt_text}. Professional video production, smooth motion, coherent composition."

        comfy_sampler = _map_sampler(sampler_name)
        scheduler = _resolve_scheduler(sampler_name, params.get("scheduler"))
        actual_seed = _resolve_seed(seed)

        # If image-to-video, upload the image to ComfyUI's input/ directory
        # so LoadImage / WanVideoStartEndImage can reference it by filename.
        if image_path:
            image_path = await self._upload_input_image(image_path, params)

        # AnimateDiff v2 motion modules cap a single batch at 32 frames
        # (verified live: "upper limit of 32 frames" without a context
        # window). Longer clips need multi-segment generation + FFmpeg
        # concat/loop -- warn instead of letting ComfyUI fail opaquely.
        # Wan models (2.1 1.3B or 2.2 5B GGUF) handle 81-121 frames natively.
        if num_frames > 32 and not (
            str(model_variant).lower() in ("gguf_q4", "gguf_q5")
            or (ckpt_name and is_wan_8gb_model(ckpt_name))
        ):
            logger.warning(
                "AnimateDiff batch of %d frames exceeds the v2 32-frame single-pass "
                "limit -- ComfyUI will reject it. Generate <=32-frame segments and "
                "concat/loop with FFmpeg, or use the Wan path.",
                num_frames,
            )

        # Route to the appropriate workflow based on model variant and
        # whether an input image was provided (I2V vs T2V).
        variant_lower = str(model_variant).lower()
        is_ltx = "ltx" in variant_lower or (
            bool(ckpt_name) and classify_model_variant(ckpt_name) == "ltx_2_3"
        )
        is_wan_gguf = variant_lower in ("gguf_q4", "gguf_q5") or (
            bool(ckpt_name) and is_wan_8gb_model(ckpt_name)
        )
        eff_frames = num_frames
        t5_name: str | None = None
        vae_name: str | None = None

        if image_path:
            # ---- IMAGE-TO-VIDEO ----
            workflow, eff_frames, model_label = self._build_i2v_workflow(
                is_ltx,
                prompt_text,
                negative_text,
                steps,
                cfg_scale,
                width,
                height,
                actual_seed,
                num_frames,
                fps,
                image_path,
                ckpt_name,
                model_variant,
                image_role=image_role,
                camera_motion=camera_motion,
                motion_strength=motion_strength,
            )
        elif is_ltx:
            # ---- TEXT-TO-VIDEO (LTX) ----
            width, height = self._clamp_ltx_resolution(width, height)
            lt_frames = num_frames if num_frames > 8 else 25
            lt_frames = min(lt_frames, 121)
            lt_frames = lt_frames - ((lt_frames - 1) % 4)
            if not ckpt_name:
                ckpt_name = self._get_available_ltx_checkpoint()
            t5_name, vae_name = "t5-xxl-fp8.safetensors", "LTX23_video_vae_bf16.safetensors"

            workflow = self._build_ltx_workflow(
                prompt_text,
                negative_text,
                steps,
                cfg_scale,
                width,
                height,
                actual_seed,
                comfy_sampler,
                lt_frames,
                fps,
                ckpt_name=ckpt_name,
                variant=model_variant,
            )
            eff_frames = lt_frames
            model_label = "LTX 2.3 distilled"
        elif is_wan_gguf:
            # ---- TEXT-TO-VIDEO (Wan GGUF) ----
            width, height = _clamp_wan_resolution(width, height)
            wan_frames = num_frames if num_frames > 16 else 81
            wan_frames = min(wan_frames, 121)
            wan_frames = wan_frames - ((wan_frames - 1) % 4)
            if not ckpt_name:
                ckpt_name = self._get_available_wan_gguf_checkpoint()
            vae_name, t5_name = _resolve_wan_assets(ckpt_name)

            workflow = self._build_wan_gguf_workflow(
                prompt_text,
                negative_text,
                steps,
                cfg_scale,
                width,
                height,
                actual_seed,
                comfy_sampler,
                wan_frames,
                fps,
                ckpt_name=ckpt_name,
                variant=model_variant,
            )
            eff_frames = wan_frames
            model_label = "Wan 2.2 GGUF"
        else:
            # ---- TEXT-TO-VIDEO (AnimateDiff) ----
            self._validate_animate_checkpoint(ckpt_name)
            workflow = self._build_video_workflow(
                prompt_text,
                negative_text,
                steps,
                cfg_scale,
                width,
                height,
                actual_seed,
                comfy_sampler,
                num_frames,
                fps,
                motion_module=params.get("motion_module", ""),
                motion_lora=params.get("motion_lora", ""),
                motion_lora_strength=float(params.get("motion_lora_strength", 0.8)),
                scheduler=scheduler,
                ckpt_name=ckpt_name,
            )
            model_label = "AnimateDiff"

        # Submit workflow to ComfyUI
        prompt_id = await self._submit_prompt(workflow)
        self._current_prompt_id = prompt_id

        # Wait for video completion and record performance metrics.
        # AnimateDiff can take several minutes even for short clips, so never
        # use the clip duration as the timeout.
        start_time = time.monotonic()
        video_timeout = max(900, eff_frames * fps * 2)
        video_path = await self._wait_for_video_result(prompt_id, timeout=video_timeout)
        duration_seconds = time.monotonic() - start_time

        # Read ComfyUI's own execution_time from history for comparison
        comfyui_exec_time = 0.0
        try:
            history = await _cu.fetch_history(self.base_url, prompt_id, timeout=5)
            entry = history.get(prompt_id, {})
            status_info = entry.get("status", {})
            comfyui_exec_time = float(status_info.get("execution_time", 0.0) or 0.0)
        except Exception:
            pass

        from ..services.comfyui_performance import record_comfyui_run

        record_comfyui_run(
            prompt_id=prompt_id,
            workflow_type="video",
            model_name=ckpt_name,
            model_variant=model_variant,
            seed=actual_seed,
            steps=steps,
            cfg=cfg_scale,
            width=width,
            height=height,
            num_frames=eff_frames,
            fps=fps,
            duration_seconds=duration_seconds,
            comfyui_execution_time=comfyui_exec_time,
            status="completed",
        )

        return {
            "video_path": video_path,
            "seed": actual_seed,
            "model_label": model_label,
            "info": f"{model_label}: {steps} steps, {eff_frames} frames @ {fps}fps, {width}x{height}",
            "workflow": workflow,
            "t5_name": t5_name if (is_wan_gguf or is_ltx) else None,
            "vae_name": vae_name if (is_wan_gguf or is_ltx) else None,
            "ckpt_name": ckpt_name,
            "model_variant": model_variant,
            "image_path": image_path or None,
        }

    async def _mock_generate(self, params: dict[str, Any]) -> dict[str, Any]:
        """Mock generation for testing without ComfyUI"""
        actual_seed = _resolve_seed(params.get("seed", -1))

        # Create a simple 1x1 pixel PNG as mock image
        # This is a minimal valid PNG (1x1 red pixel)
        mock_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
            "2mP8z8BQDwADhQGAWjR9awAAAABJRU5ErkJggg=="
        )

        return {
            "image": base64.b64encode(mock_png).decode("utf-8"),
            "seed": actual_seed,
            "info": f"MOCK: Steps: {params.get('steps', 20)}, CFG: {params.get('cfg_scale', 7.0)}",
        }

    async def _submit_prompt(self, workflow: dict[str, Any]) -> str:
        """Submit a workflow to ComfyUI and return the prompt ID.

        Rejections are raised as :class:`WorkflowRejectedError` so the caller can
        see *which node* failed ComfyUI's validation (previously a bare
        ``Exception`` carrying a 500-character body dump, from which the node id
        was usually truncated away).
        """
        session = await self._get_session()
        # Shared helper wraps the inner prompt graph as {"prompt": ...} and
        # parses rejections into WorkflowRejectedError identically.
        return await _cu.submit_prompt(
            self.base_url, workflow["prompt"], session=session, timeout=10
        )

    async def get_result(self, prompt_id: str) -> dict[str, Any]:
        """Get the result of a completed prompt."""
        # Check history
        history = await self._get_history(prompt_id)
        if prompt_id in history:
            entry = history[prompt_id]
            if "outputs" in entry:
                for _node_id, output in entry["outputs"].items():
                    if "images" in output:
                        for img in output["images"]:
                            image_data = await self._fetch_image(
                                img["filename"], img.get("subfolder", "")
                            )
                            return {
                                "status": "completed",
                                "image": image_data,
                                "seed": 0,  # Seed is not stored in history
                                "info": "Generation completed",
                            }
        return {"status": "pending"}

    # ------------------------------------------------------------------
    # Local 3D generation (ComfyUI custom nodes, all models run locally)
    # ------------------------------------------------------------------

    async def generate_3d_stable_fast_3d(
        self,
        image_path: str,
        *,
        model_name: str = "stable-fast-3d",
        resolution: int = 512,
        mesh_format: str = "glb",
        filename_prefix: str = "3d/stable_fast_3d",
    ) -> str:
        """Generate a 3D mesh from an image using Stable Fast 3D (local).

        Args:
            image_path: Path to the input image (relative to ComfyUI input dir).
            model_name: SF3D model checkpoint name under checkpoints/.
            resolution: Output mesh resolution.
            mesh_format: Output format ("glb" or "obj").
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI prompt ID.
        """
        vram_started = False
        try:
            from ..vram_manager import vram_manager

            await vram_manager.begin_3d_generation()
            vram_started = True
            workflow = self.build_stable_fast_3d_workflow(
                image_path,
                model_name=model_name,
                resolution=resolution,
                mesh_format=mesh_format,
                filename_prefix=filename_prefix,
            )
            return await self._submit_prompt(workflow)
        except Exception:
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            raise
        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def generate_3d_point_e(
        self,
        prompt: str,
        *,
        seed: int = 0,
        guidance_scale: float = 3.0,
        num_inference_steps: int = 64,
        smoothing: bool = True,
        filename_prefix: str = "3d/point_e",
    ) -> str:
        """Generate a 3D mesh from text using Point-E (local).

        Args:
            prompt: Text description of the 3D model.
            seed: Random seed.
            guidance_scale: Classifier-free guidance scale.
            num_inference_steps: Diffusion steps.
            smoothing: Apply marching cubes smoothing.
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI prompt ID.
        """
        vram_started = False
        try:
            from ..vram_manager import vram_manager

            await vram_manager.begin_3d_generation()
            vram_started = True
            workflow = self.build_point_e_workflow(
                prompt,
                seed=seed,
                guidance_scale=guidance_scale,
                num_inference_steps=num_inference_steps,
                smoothing=smoothing,
                filename_prefix=filename_prefix,
            )
            return await self._submit_prompt(workflow)
        except Exception:
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            raise
        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def generate_3d_shap_e(
        self,
        prompt: str,
        *,
        seed: int = 0,
        guidance_scale: float = 15.0,
        num_inference_steps: int = 64,
        resolution: int = 256,
        threshold: float = 0.0,
        filename_prefix: str = "3d/shap_e",
    ) -> str:
        """Generate a 3D mesh from text using Shap-E (local).

        Args:
            prompt: Text description of the 3D model.
            seed: Random seed.
            guidance_scale: Classifier-free guidance scale.
            num_inference_steps: Diffusion steps.
            resolution: Mesh extraction resolution.
            threshold: Marching cubes threshold.
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI prompt ID.
        """
        vram_started = False
        try:
            from ..vram_manager import vram_manager

            await vram_manager.begin_3d_generation()
            vram_started = True
            workflow = self.build_shap_e_workflow(
                prompt,
                seed=seed,
                guidance_scale=guidance_scale,
                num_inference_steps=num_inference_steps,
                resolution=resolution,
                threshold=threshold,
                filename_prefix=filename_prefix,
            )
            return await self._submit_prompt(workflow)
        except Exception:
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            raise
        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def generate_3d_triposr(
        self,
        image_path: str,
        *,
        filename_prefix: str = "3d/triposr",
    ) -> str:
        """Generate a 3D mesh from an image using TripoSR (local).

        Args:
            image_path: Path to the input image (relative to ComfyUI input dir).
            filename_prefix: Output filename prefix.

        Returns:
            ComfyUI prompt ID.

        Note: TripoSR node class names vary by ComfyUI-Flowty-TripoSR pack
        version. The workflow builder uses typical names (TSRLoader, TSRGenerate,
        ExportMeshGLB); if the pack exposes different class types, the workflow
        will be rejected by ComfyUI and should be adjusted.
        """
        vram_started = False
        try:
            from ..vram_manager import vram_manager

            await vram_manager.begin_3d_generation()
            vram_started = True
            workflow = self.build_triposr_workflow(
                image_path,
                filename_prefix=filename_prefix,
            )
            return await self._submit_prompt(workflow)
        except Exception:
            from ..vram_manager import vram_manager

            if vram_started:
                await vram_manager.end_3d_generation()
                vram_started = False
            raise
        finally:
            if vram_started:
                await vram_manager.end_3d_generation()

    async def _get_history(self, prompt_id: str) -> dict[str, Any]:
        """Get ComfyUI history for a prompt (shared client helper)."""
        session = await self._get_session()
        return await _cu.fetch_history(self.base_url, prompt_id, session=session)

    async def _get_queue_status(self, prompt_id: str) -> dict[str, Any] | None:
        """Check if a prompt is in the ComfyUI queue. Returns the queue entry or None."""
        session = await self._get_session()
        queue_data = await _cu.fetch_queue(self.base_url, session=session)
        return _cu.find_queue_entry(queue_data, prompt_id)

    async def _wait_for_result(self, prompt_id: str, timeout: int = 300) -> str:
        """Wait for an image prompt to complete; return base64 image data.

        Was missing (``_generate_image`` raised ``AttributeError``). Polls
        history until an ``images`` output appears, raises ``TimeoutError``
        on timeout or ``RuntimeError`` if ComfyUI reports execution failure.

        The timeout is measured against *our own* prompt only, and the prompt is
        cancelled on any exit that is not success. Abandoning it instead was the
        root cause of ComfyUI appearing unreliable: the prompt kept running after
        we gave up, so each timeout permanently lengthened the queue for every
        later job - including the retry of the job that timed out. Measured on
        this machine, ComfyUI completes images in ~11s median while the client
        waited 300s and then left the work behind.
        """
        start = time.monotonic()
        try:
            return await self._poll_image_result(prompt_id, timeout, start)
        except BaseException:
            # Covers timeout, error, and cancellation of our own task. Leaving
            # the prompt behind is what wedged the queue, so always clean up.
            # Best-effort: a failure to cancel must not replace the real error,
            # which is the one that explains why the job failed.
            try:
                cancelled = await _cu.cancel_prompt(self.base_url, prompt_id)
            except Exception as e:
                logger.warning(
                    "Could not cancel abandoned ComfyUI prompt %s: %s",
                    prompt_id,
                    e,
                )
            else:
                if cancelled:
                    logger.warning(
                        "Cancelled abandoned ComfyUI prompt %s so it does not keep "
                        "occupying the queue",
                        prompt_id,
                    )
            raise

    async def _poll_image_result(self, prompt_id: str, timeout: int, start: float) -> str:
        """Polling body for :meth:`_wait_for_result` (see it for the why).

        Split out so the waiter's cleanup wrapper does not deepen this loop
        (report-nesting regression).
        """
        # The deadline our own prompt must meet, measured against EXECUTION
        # time only: while the prompt sits in ComfyUI's queue behind other
        # work, each queued poll pushes the deadline out by the poll interval
        # (up to _QUEUE_BACKLOG_TIMEOUT of accumulated queue wait). The old
        # code extended once on the first queue sighting -- which is every
        # submission -- so a genuinely stuck prompt held for the full 30 min
        # regardless of the requested timeout.
        deadline = start + timeout
        queue_wait = 0.0
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"ComfyUI image generation timed out after {int(deadline - start)}s"
                )
            history = await self._get_history(prompt_id)
            if prompt_id in history:
                entry = history[prompt_id]
                status = entry.get("status", {})
                status_str = entry.get("status_str", "") or (
                    status.get("status_str", "") if isinstance(status, dict) else ""
                )
                if status_str == "error" or entry.get("status") == "error":
                    error_msg = entry.get("error") or status_str or "ComfyUI execution error"
                    if isinstance(status, dict) and status.get("messages"):
                        error_msg = f"{error_msg}: {status['messages']}"
                    logger.error("ComfyUI prompt %s failed: %s", prompt_id, error_msg)
                    raise RuntimeError(f"ComfyUI generation failed: {error_msg}")
                for _node_id, output in entry.get("outputs", {}).items():
                    if "images" in output:
                        for img in output["images"]:
                            filename = img.get("filename")
                            if not filename:
                                continue
                            # Skip video containers that occasionally surface
                            # under "images" -- the video waiter handles those.
                            if str(filename).lower().endswith((".mp4", ".webm", ".gif")):
                                continue
                            return await self._fetch_image(filename, img.get("subfolder", ""))
            # Not finished yet. Probe the queue every pass: only the queue
            # can tell a slow job apart from a lost one. While the prompt is
            # queued, the wait is other people's work -- exclude it from our
            # budget (bounded by _QUEUE_BACKLOG_TIMEOUT). A transient
            # queue-fetch failure must not decide the matter -- treat it as
            # "still here" so a dead /queue endpoint cannot cancel a healthy
            # job.
            try:
                entry_now = await self._get_queue_status(prompt_id)
            except Exception:
                entry_now = {"prompt_id": prompt_id}  # don't abort on probe error
            if entry_now is not None:
                queue_wait += 2.0  # matches asyncio.sleep(2) below
                if queue_wait <= _QUEUE_BACKLOG_TIMEOUT:
                    deadline += 2.0
            await asyncio.sleep(2)

    async def _fetch_image(self, filename: str, subfolder: str = "") -> str:
        """Fetch an image from ComfyUI and return as base64 (shared client helper)."""
        session = await self._get_session()
        try:
            data = await _cu.fetch_view_bytes(
                self.base_url, filename, subfolder, session=session, timeout=30
            )
        except RuntimeError as e:
            raise Exception(str(e)) from e
        return base64.b64encode(data).decode("utf-8")

    def get_current_prompt_id(self) -> str | None:
        return self._current_prompt_id

    # ------------------------------------------------------------------
    # Image-to-Video workflow builders
    # ------------------------------------------------------------------

    async def _wait_for_video_result(self, prompt_id: str, timeout: int = 300) -> str | None:
        """
        Wait for a video prompt to complete and return the video path.

        Polls ComfyUI history until the prompt appears with video/gif output.
        Raises TimeoutError on timeout, or RuntimeError if ComfyUI reports
        the prompt failed or was cancelled.

        Like the image waiter, any exit that is not success cancels the prompt.
        Video prompts are the most expensive kind here (minutes of GPU on an 8 GB
        card), so leaking one on timeout is what turns a single failure into a
        queue nobody can get through.

        The timeout is measured against *our own* prompt only, and the prompt is
        cancelled on any exit that is not success. If the prompt is merely queued
        behind other work, queue wait is excluded from the deadline (bounded by
        _QUEUE_BACKLOG_TIMEOUT) so a queued job is not cancelled before it runs.
        """
        start = time.monotonic()
        try:
            return await self._poll_video_result(prompt_id, timeout, start)
        except BaseException:
            # Best-effort, for the same reason as the image waiter: a failure to
            # cancel must not replace the error that explains the failure.
            try:
                cancelled = await _cu.cancel_prompt(self.base_url, prompt_id)
            except Exception as e:
                logger.warning(
                    "Could not cancel abandoned ComfyUI video prompt %s: %s",
                    prompt_id,
                    e,
                )
            else:
                if cancelled:
                    logger.warning(
                        "Cancelled abandoned ComfyUI video prompt %s so it does not "
                        "keep occupying the queue",
                        prompt_id,
                    )
            raise

    async def _poll_video_result(self, prompt_id: str, timeout: int, start: float) -> str | None:
        """Polling body for :meth:`_wait_for_video_result` (see it for the why)."""

        # Same queue-wait exclusion as the image poller: time spent queued
        # behind other work does not burn the execution budget, bounded by
        # _QUEUE_BACKLOG_TIMEOUT of accumulated queue wait.
        deadline = start + timeout
        queue_wait = 0.0
        while True:
            elapsed = time.monotonic() - start
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"ComfyUI video generation timed out after {int(deadline - start)}s"
                )

            # Check history
            history = await self._get_history(prompt_id)
            if prompt_id in history:
                entry = history[prompt_id]
                # Check for execution failure. ComfyUI nests status_str inside
                # the "status" dict; some builds/fixtures expose it top-level,
                # so check both (same extraction as the image poller).
                status = entry.get("status", {})
                status_str = entry.get("status_str", "") or (
                    status.get("status_str", "") if isinstance(status, dict) else ""
                )
                if status_str == "error" or entry.get("status") == "error":
                    error_msg = entry.get("error") or status_str or "ComfyUI execution error"
                    if isinstance(status, dict) and status.get("messages"):
                        error_msg = f"{error_msg}: {status['messages']}"
                    logger.error("ComfyUI prompt %s failed: %s", prompt_id, error_msg)
                    raise RuntimeError(f"ComfyUI generation failed: {error_msg}")

                if "outputs" in entry:
                    video = self._find_video_output(entry["outputs"])
                    if video:
                        return await self._fetch_video(*video)

            # Not finished yet. Probe the queue on every pass: only the queue
            # can tell a slow job apart from a lost one. Two outcomes:
            # - still queued: exclude the wait from our budget (bounded by
            #   _QUEUE_BACKLOG_TIMEOUT of accumulated queue time) rather than
            #   timing out and cancelling a job that never ran;
            # - gone from BOTH queue and history past the 60s pickup
            #   grace period: cancelled or rejected -- fail fast instead
            #   of polling to the full timeout.
            # Transient queue-fetch failures are tolerated (treated as
            # "still here") -- a dead /queue endpoint must not cancel a
            # healthy job.
            try:
                entry_now = await self._get_queue_status(prompt_id)
            except Exception:
                entry_now = {"prompt_id": prompt_id}  # don't abort on probe error
            if entry_now is not None:
                queue_wait += 2.0  # matches asyncio.sleep(2) below
                if queue_wait <= _QUEUE_BACKLOG_TIMEOUT:
                    deadline += 2.0
            elif elapsed > 60:
                logger.warning(
                    "Prompt %s not in queue or history after %ds -- may have been cancelled",
                    prompt_id,
                    int(elapsed),
                )
                raise RuntimeError(
                    f"ComfyUI prompt {prompt_id} not found in queue or "
                    "history -- it may have been cancelled or rejected"
                )
            await asyncio.sleep(2)

    def _find_video_output(self, outputs: dict) -> tuple[str, str] | None:
        """Find video/gif output in a ComfyUI history entry's outputs dict.

        Returns (filename, subfolder) for the first video-like output found,
        or None if none exists.
        """
        for _node_id, output in outputs.items():
            # Check for video/gif output (VideoHelperSuite)
            if "gifs" in output:
                for gif in output["gifs"]:
                    filename = gif.get("filename")
                    subfolder = gif.get("subfolder", "")
                    if filename:
                        return filename, subfolder
            # Some video nodes report their output under "videos"
            if "videos" in output:
                for vid in output["videos"]:
                    filename = vid.get("filename")
                    subfolder = vid.get("subfolder", "")
                    if filename:
                        return filename, subfolder
            # Check for images (fallback - might be frame sequence)
            if "images" in output:
                for img in output["images"]:
                    filename = img.get("filename")
                    if filename and filename.endswith((".gif", ".mp4", ".webm")):
                        subfolder = img.get("subfolder", "")
                        return filename, subfolder
        return None

    async def _fetch_video(self, filename: str, subfolder: str = "") -> str:
        """Fetch a video/gif from ComfyUI and return the local path."""
        from ..core.config import PROJECT_ROOT

        session = await self._get_session()
        try:
            data = await _cu.fetch_view_bytes(
                self.base_url, filename, subfolder, session=session, timeout=60
            )
        except RuntimeError as e:
            raise Exception(str(e)) from e
        # Save to output directory
        output_dir = PROJECT_ROOT / "output" / "video"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = _cu.safe_join(output_dir, filename)
        output_path.write_bytes(data)
        return str(output_path)
