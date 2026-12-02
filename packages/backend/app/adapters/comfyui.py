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
import uuid
from pathlib import Path
from typing import Any

import aiohttp

from ..core import comfyui_client as _cu
from ..core.comfyui_client import resolve_models_dir
from ..core.model_tiers import classify_model_variant, is_wan_8gb_model
from .base import AdapterStatus, BaseAdapter

logger = logging.getLogger(__name__)


def _patch_comfy_aimdo_model_vbar() -> None:
    """
    Patch comfy-aimdo's ModelVBAR.__init__ to accept and ignore
    ``pageout_callback`` keyword argument.

    ComfyUI >= some-version calls ``ModelVBAR(size, device, pageout_callback=...)``
    but the installed comfy-aimdo package's ModelVBAR.__init__ only accepts
    ``(self, size, device)``. Rather than modifying ComfyUI core, we monkeypatch
    the aimdo module here so generation works with the updated ComfyUI.
    """
    try:
        from comfy_aimdo.model_vbar import ModelVBAR

        _orig_init = ModelVBAR.__init__

        def _patched_init(self, size, device, pageout_callback=None, **kwargs):
            # pageout_callback is a newer ComfyUI feature; older comfy-aimdo
            # doesn't support it. Accept and ignore.
            return _orig_init(self, size, device)

        # Only patch if not already patched
        if ModelVBAR.__init__ is _orig_init:
            ModelVBAR.__init__ = _patched_init
            logger.debug(
                "Patched comfy_aimdo.model_vbar.ModelVBAR.__init__ to accept pageout_callback kwarg"
            )
    except Exception as e:
        logger.debug(f"Could not patch comfy_aimdo ModelVBAR: {e}")


#: How long to keep waiting when our prompt is still sitting in ComfyUI's queue
#: rather than executing. The normal image timeout (300s) is generous for the
#: ~11s median render measured on this machine, but a prompt queued behind a
#: multi-minute video job spends that budget waiting on someone else's work.
#: Timing out there would cancel a job that never got a chance to run - and,
#: before prompts were cancelled on abandonment, would leave it running anyway.
_QUEUE_BACKLOG_TIMEOUT = 1800

# Map UI sampler names to ComfyUI sampler names
# Per knowledge-library/comfyui-workflows.md section Sampler Guide -- cover all
# documented samplers so "DPM++ 3M SDE" etc. don't fall through to a
# lowercased guess that ComfyUI rejects.
SAMPLER_MAP = {
    "Euler a": "euler_ancestral",
    "Euler": "euler",
    "Euler Ancestral": "euler_ancestral",
    "DPM++ 2M": "dpmpp_2m",
    "DPM++ 2M Karras": "dpmpp_2m_karras",
    "DPM++ SDE": "dpmpp_sde",
    "DPM++ SDE Karras": "dpmpp_sde_karras",
    "DPM++ 3M SDE": "dpmpp_3m_sde",
    "DPM++ 3M SDE Karras": "dpmpp_3m_sde_karras",
    "DPM++ 2M SDE Karras": "dpmpp_2m_sde_karras",
    "DDIM": "ddim",
    "UniPC": "uni_pc",
    "UniPC BH2": "uni_pc_bh2",
    "DPM Fast": "dpm_fast",
    "DPM Adaptive": "dpm_adaptive",
    "LMS": "lms",
    "LMS Karras": "lms_karras",
    "Heun": "heun",
}

# Schedulers documented in comfyui-workflows.md -- validated before submit so
# a typo doesn't become a silent ComfyUI node error.
VALID_SCHEDULERS = {
    "normal",
    "karras",
    "exponential",
    "sgm_uniform",
    "simple",
    "ddim_uniform",
}


def _map_scheduler(scheduler_name: str) -> str:
    """Normalize a scheduler name; fall back to 'normal' on unknown values.
    Updated 2026-10-28: Added support for 'karras' scheduler (better convergence with DPM++).
    """
    name = str(scheduler_name or "normal").strip().lower()
    return name if name in VALID_SCHEDULERS else "normal"


# Checkpoints that must never be offered/auto-selected for SD txt2img:
# 3D diffusion models (hunyuan3d DiT, triposr, stable-fast-3d), video models
# (wan, kandinsky i2v), and motion modules all live in / are routed through
# the checkpoints folder but are not SD-family image checkpoints.
NON_IMAGE_CHECKPOINT_KEYWORDS = (
    "hunyuan",
    "wan",
    "animate",
    "motion",
    "3d",
    "kandinsky",
    "triposr",
    "stable-fast",
    "ltx",
)

# SD1.5-era checkpoints kept on disk solely as the AnimateDiff base. They
# satisfy is_image_checkpoint() but prompt-drift heavily on modern txt2img
# work (verified 2026-12 smoke test), so they are never auto-selected or
# accepted for general image generation.
TXT2IMG_EXCLUDED_CHECKPOINT_KEYWORDS = ("v1-5-pruned", "sd_v1-5", "sd1.5")


def is_image_checkpoint(name: str) -> bool:
    """True if a checkpoint filename is usable for SD txt2img generation."""
    name_lower = str(name).lower()
    return not any(kw in name_lower for kw in NON_IMAGE_CHECKPOINT_KEYWORDS)


def is_txt2img_checkpoint(name: str) -> bool:
    """True if a checkpoint may drive general text-to-image generation.

    Stricter than is_image_checkpoint(): also rejects SD1.5 checkpoints
    that are retained only as the AnimateDiff base model.
    """
    name_lower = str(name).lower()
    return is_image_checkpoint(name) and not any(
        kw in name_lower for kw in TXT2IMG_EXCLUDED_CHECKPOINT_KEYWORDS
    )


# GGUF UNet image models live in models/unet/ (and unet_gguf/, diffusion_models/)
# and load through ComfyUI-GGUF's UnetLoaderGGUF -- not CheckpointLoaderSimple.
# Only image families are routed here; video GGUFs (wan, ltxv) go through the
# video workflows and are rejected by is_image_checkpoint upstream anyway.
GGUF_IMAGE_FAMILIES = ("flux", "sd3")


def is_gguf_image_model(name: str) -> bool:
    """True if a model name is a GGUF UNet for still-image generation."""
    n = str(name).lower()
    return (
        n.endswith(".gguf")
        and is_image_checkpoint(n)
        and any(fam in n for fam in GGUF_IMAGE_FAMILIES)
    )


def _gguf_image_family(name: str) -> str:
    """Return 'flux' or 'sd3' for a GGUF image model name."""
    n = str(name).lower()
    if "flux" in n:
        return "flux"
    if "sd3" in n:
        return "sd3"
    raise ValueError(f"Unsupported GGUF image model '{name}' (expected flux* or sd3*)")


# Text-encoder / VAE assets each GGUF family needs, in preference order.
# Resolved against models/text_encoders, models/clip, and models/vae on disk;
# the first existing candidate wins so a missing fp8 T5 falls back to the
# Q4_K_M GGUF already in models/clip/.
_GGUF_CLIP_CANDIDATES = {
    "flux_clip_l": ["clip_l.safetensors"],
    "flux_t5": [
        "t5-v1_1-xxl-encoder-Q4_K_M.gguf",
        "t5-xxl-fp8.safetensors",
        "t5xxl_fp8_e4m3fn.safetensors",
    ],
    "sd3_clip_l": ["clip_l.safetensors"],
    "sd3_clip_g": ["clip_g.safetensors"],
    "sd3_t5": [
        "t5-v1_1-xxl-encoder-Q4_K_M.gguf",
        "t5-xxl-fp8.safetensors",
        "t5xxl_fp8_e4m3fn.safetensors",
    ],
}
_GGUF_VAE_CANDIDATES = {
    "flux": ["ae.safetensors"],
    "sd3": ["sd3_vae.safetensors"],
}


def _resolve_model_file(candidates: list[str], subdirs: tuple[str, ...]) -> str:
    """Pick the first candidate that exists under ComfyUI's models dir.

    Candidates are preferred over subdirs: the first *candidate* found in
    any subdir wins, so a GGUF T5 in models/clip beats an fp8 safetensors
    in models/text_encoders. Returns the bare filename (ComfyUI resolves
    it across its registered folder paths); falls back to the first
    candidate so a genuinely missing asset surfaces as a ComfyUI
    validation error naming the file.
    """
    models_dir = resolve_models_dir()
    if models_dir is not None:
        for cand in candidates:
            for sub in subdirs:
                if (models_dir / sub / cand).exists():
                    return cand
    return candidates[0]


MAX_SEED = 2**32 - 1


def _map_sampler(sampler_name: str) -> str:
    """Map a UI sampler name to its ComfyUI equivalent."""
    return SAMPLER_MAP.get(sampler_name, sampler_name.lower().replace(" ", "_"))


def _resolve_seed(seed: Any) -> int:
    """Return a valid seed; pick a random one when out of range (e.g. -1)."""
    try:
        seed_int = int(seed)
    except (TypeError, ValueError):
        seed_int = -1
    if 0 <= seed_int <= MAX_SEED:
        return seed_int
    return int(uuid.uuid4().int % (2**32))


def _sanitize_filename(filename: str) -> str:
    """Back-compat alias -- canonical impl lives in ``core.comfyui_client``."""
    return _cu.sanitize_filename(filename)


def _clamp_wan_resolution(width: int, height: int) -> tuple[int, int]:
    """Clamp a resolution into the 960x540 (540p) 8GB box, 32-aligned.

    Updated 2026-10-28: Increased from 832x480 to 960x540 for better quality.
    Best practice for wan2.2-ti2v-5B is 1280×704, but that requires 24GB VRAM.
    960x540 is a reasonable quality compromise for 8GB Pascal GPUs.
    Peak VRAM scales with frame pixels; Pascal pays extra (SDPA-math, no flash-attn).
    Preserves aspect ratio; never upscales.

    32-alignment is required, not 16: WanVideoWrapper builds the 5B latent at
    pixel//16 and the DiT patchifies 2x2, so pixel dims not divisible by 32
    yield an odd latent dim and WanVideoSampler dies with
    "size of tensor a (33) must match the size of tensor b (32)" (verified
    live 2026-11-29: 960x528 -> latent H 33 -> RuntimeError).
    """
    try:
        w, h = int(width), int(height)
    except (TypeError, ValueError):
        return 960, 512
    if w <= 0 or h <= 0:
        return 960, 512
    scale = min(1.0, 960 / w, 540 / h)
    w = max(32, int(w * scale) // 32 * 32)
    h = max(32, int(h * scale) // 32 * 32)
    return w, h


def _resolve_wan_assets(ckpt_name: str) -> tuple[str, str]:
    """Return ``(vae_name, t5_name)`` for a Wan checkpoint.

    Single source of truth shared by ``_build_wan_gguf_workflow`` and the result
    metadata in ``_generate_video`` so the names reported back to callers always
    match the files the submitted workflow actually loads.

    Wan 2.1 1.3B uses ``wan_2.1_vae``, 2.2 uses ``wan2.2_vae`` (verified via
    Comfy-Org repackaged). For the text encoder, prefer ``umt5_xxl_fp16`` when
    present (11GB, CPU offload, no fp8 format issues) -- the locally "de-scaled"
    ``umt5-xxl-plain-fp8`` often still carries fp8 tensor data that
    ``LoadWanVideoT5TextEncoder`` rejects ("fp8 scaled is not supported").
    """
    tier = classify_model_variant(ckpt_name) if ckpt_name else "unknown"
    vae_name = (
        "wan_2.1_vae.safetensors"
        if tier in ("wan2_1_t2v_1_3b", "wan2_1_fun_inp_1_3b")
        else "wan2.2_vae.safetensors"
    )
    t5_name = "umt5-xxl-plain-fp8.safetensors"
    models_dir = resolve_models_dir()
    if models_dir is not None:
        fp16_path = models_dir / "text_encoders" / "umt5_xxl_fp16.safetensors"
        if fp16_path.exists():
            t5_name = "umt5_xxl_fp16.safetensors"
    return vae_name, t5_name


class ComfyUIAdapter(BaseAdapter):
    """
    Adapter for ComfyUI API.

    Supports:
    - Text-to-image generation via ComfyUI workflow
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
        for v2 (see knowledge-library/hardware-verified-models.md section2).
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
        10 seconds total. ComfyUI may be temporarily busy processing a
        large queue, during which /system_stats can time out. Retrying
        avoids flaky health results under load.
        """
        deadline = time.monotonic() + 10.0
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
                    self._available_motion_modules = (
                        await self._fetch_available_motion_modules()
                    )
                    if self._available_motion_modules:
                        logger.info(
                            f"Available motion modules: {self._available_motion_modules}"
                        )
                    self._last_health_log = None
                self.set_status(AdapterStatus.CONNECTED)
                return True
            # Non-200 response, not retryable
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
        scheduler = _map_scheduler(params.get("scheduler", "normal"))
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
        scheduler = _map_scheduler(params.get("scheduler", "normal"))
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
        scheduler = _map_scheduler(params.get("scheduler", "normal"))
        actual_seed = _resolve_seed(seed)

        # If image-to-video, upload the image to ComfyUI's input/ directory
        # so LoadImage / WanVideoStartEndImage can reference it by filename.
        if image_path:
            try:
                upload_result = await _cu.upload_image(self.base_url, image_path)
                image_path = upload_result.get("name", Path(image_path).name)
                logger.info(
                    "I2V: uploaded %s to ComfyUI input as %s", params.get("image_path"), image_path
                )
            except Exception as e:
                logger.warning("I2V: failed to upload image %s: %s", image_path, e)
                # Fall back to the original path; LoadImage may still resolve
                # it if the file is already in ComfyUI's input directory.
                image_path = Path(params.get("image_path", "")).name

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

    async def _submit_prompt(self, workflow: dict[str, Any]) -> str:
        """Submit a workflow to ComfyUI and return the prompt ID.

        Rejections are raised as :class:`WorkflowRejectedError` so the caller can
        see *which node* failed ComfyUI's validation (previously a bare
        ``Exception`` carrying a 500-character body dump, from which the node id
        was usually truncated away).
        """
        session = await self._get_session()
        payload = {"prompt": workflow["prompt"]}
        async with session.post(
            f"{self.base_url}/prompt",
            json=payload,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status != 200:
                body = await resp.text()
                raise _cu.parse_workflow_rejection(resp.status, body)
            data = await resp.json()
            return data["prompt_id"]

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
        # The deadline our own prompt must meet. It is extended once, if the
        # prompt turns out to be sitting in the queue rather than executing,
        # because then the elapsed time is waiting on other people's work and
        # timing out would cancel a job that was never given a chance to run.
        deadline = start + timeout
        extended = False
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
            # Not finished yet. If the prompt is still sitting in the queue
            # behind other work, the budget is being spent waiting on someone
            # else's job, so extend once rather than time out and cancel.
            # A transient queue-fetch failure must not decide the matter --
            # treat it as "still here" so a dead /queue endpoint cannot
            # cancel a healthy job.
            if not extended:
                try:
                    entry_now = await self._get_queue_status(prompt_id)
                except Exception:
                    entry_now = {"prompt_id": prompt_id}  # don't abort on probe error
                if entry_now is not None:
                    extended = True
                    if timeout < _QUEUE_BACKLOG_TIMEOUT:
                        deadline = start + _QUEUE_BACKLOG_TIMEOUT
                        logger.warning(
                            "ComfyUI prompt %s is queued behind other work; "
                            "extending the wait to %ds so a queued job is not "
                            "cancelled before it ever runs",
                            prompt_id,
                            _QUEUE_BACKLOG_TIMEOUT,
                        )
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

    # ------------------------------------------------------------------
    # Image-to-Video workflow builders
    # ------------------------------------------------------------------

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
        behind other work, the deadline is extended once so a queued job is not
        cancelled before it ever runs.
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

        # The deadline our own prompt must meet. It is extended once, if the
        # prompt turns out to be sitting in the queue rather than executing,
        # because then the elapsed time is waiting on other people's work and
        # timing out would cancel a job that was never given a chance to run.
        deadline = start + timeout
        extended = False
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
                # Check for execution failure (ComfyUI sets status_str / error on failed prompts)
                status_str = entry.get("status_str", "")
                if status_str == "error" or entry.get("status", "") == "error":
                    error_msg = entry.get("error", status_str) or "ComfyUI execution error"
                    logger.error("ComfyUI prompt %s failed: %s", prompt_id, error_msg)
                    raise RuntimeError(f"ComfyUI generation failed: {error_msg}")

                if "outputs" in entry:
                    for _node_id, output in entry["outputs"].items():
                        # Check for video/gif output (VideoHelperSuite)
                        if "gifs" in output:
                            for gif in output["gifs"]:
                                filename = gif.get("filename")
                                subfolder = gif.get("subfolder", "")
                                if filename:
                                    return await self._fetch_video(filename, subfolder)
                        # Some video nodes report their output under "videos"
                        if "videos" in output:
                            for vid in output["videos"]:
                                filename = vid.get("filename")
                                subfolder = vid.get("subfolder", "")
                                if filename:
                                    return await self._fetch_video(filename, subfolder)
                        # Check for images (fallback - might be frame sequence)
                        if "images" in output:
                            for img in output["images"]:
                                filename = img.get("filename")
                                if filename and filename.endswith((".gif", ".mp4", ".webm")):
                                    subfolder = img.get("subfolder", "")
                                    return await self._fetch_video(filename, subfolder)

            # Not finished yet. Probe the queue on every pass (not just
            # until the deadline is extended): only the queue can tell a
            # slow job apart from a lost one. Two outcomes:
            # - still queued: the budget is being spent waiting on someone
            #   else's work, so extend the deadline once rather than time
            #   out and cancel a job that never ran;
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
                if not extended:
                    extended = True
                    if timeout < _QUEUE_BACKLOG_TIMEOUT:
                        deadline = start + _QUEUE_BACKLOG_TIMEOUT
                        logger.warning(
                            "ComfyUI video prompt %s is queued behind other work; "
                            "extending the wait to %ds so a queued job is not "
                            "cancelled before it ever runs",
                            prompt_id,
                            _QUEUE_BACKLOG_TIMEOUT,
                        )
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
