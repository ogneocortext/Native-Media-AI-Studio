"""
ComfyUI model/checkpoint classification and resolution helpers.

Extracted from adapters/comfyui.py (T-PLT-120): pure functions and
constants with no adapter state. comfyui.py re-exports these names, so
existing imports (`from .comfyui import is_image_checkpoint`, tests
importing helpers) keep working.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from ..core import comfyui_client as _cu
from ..core.comfyui_client import resolve_models_dir
from ..core.model_tiers import classify_model_variant

# The comfyui.log handler and the "comfyui" analytics label are registered
# under the adapter's logger name (core/logging_config.py, core/logs.py);
# the split modules keep that name so their records route with the rest of
# the adapter's (T-PLT-121; precedent: core/ollama_client.py).
logger = logging.getLogger("app.adapters.comfyui")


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

        # Only patch once: each adapter instantiation would otherwise wrap
        # the previous wrapper, stacking indirection on every ModelVBAR init.
        if getattr(ModelVBAR.__init__, "_nma_patched", False):
            return

        def _patched_init(self, size, device, pageout_callback=None, **kwargs):
            # pageout_callback is a newer ComfyUI feature; older comfy-aimdo
            # doesn't support it. Accept and ignore.
            return _orig_init(self, size, device)

        _patched_init._nma_patched = True  # type: ignore[attr-defined]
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
# Per knowledge-library/technical/comfyui-workflows.md section Sampler Guide -- cover all
# documented samplers so "DPM++ 3M SDE" etc. don't fall through to a
# lowercased guess that ComfyUI rejects.
# UI sampler names map to ComfyUI KSampler sampler_name values. Fused
# "... Karras" UI names map to the BASE sampler here: ComfyUI has no
# sampler named e.g. "dpmpp_2m_karras" and rejects it at submit. The
# karras half of a fused name is carried by the scheduler field instead
# (see _resolve_scheduler, T-PLT-158).
SAMPLER_MAP = {
    "Euler a": "euler_ancestral",
    "Euler": "euler",
    "Euler Ancestral": "euler_ancestral",
    "DPM++ 2M": "dpmpp_2m",
    "DPM++ 2M Karras": "dpmpp_2m",
    "DPM++ SDE": "dpmpp_sde",
    "DPM++ SDE Karras": "dpmpp_sde",
    "DPM++ 3M SDE": "dpmpp_3m_sde",
    "DPM++ 3M SDE Karras": "dpmpp_3m_sde",
    "DPM++ 2M SDE Karras": "dpmpp_2m_sde",
    "DDIM": "ddim",
    "UniPC": "uni_pc",
    "UniPC BH2": "uni_pc_bh2",
    "DPM Fast": "dpm_fast",
    "DPM Adaptive": "dpm_adaptive",
    "LMS": "lms",
    "LMS Karras": "lms",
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


def _is_flux3_model(name: str) -> bool:
    """True if a model name is the Flux3 Klein safetensors diffusion model.

    Flux3 loads through ComfyUI's UNETLoader (from models/diffusion_models/),
    not CheckpointLoaderSimple and not UnetLoaderGGUF. It needs a dedicated
    workflow graph.
    """
    n = str(name).lower()
    return (
        n.endswith(".safetensors")
        and "flux3" in n
        and is_image_checkpoint(n)
    )


def _gguf_image_family(name: str) -> str:
    """Return 'flux2_klein', 'flux' or 'sd3' for a GGUF image model name.

    FLUX.2 Klein is its own family: it shares the "flux" substring but
    needs the Flux2 latent/VAE/TE graph, not the FLUX.1 one. Non-klein
    FLUX.2 names (e.g. a future flux2-dev GGUF, which uses a Mistral TE)
    are rejected rather than silently misrouted.
    """
    n = str(name).lower()
    if "klein" in n:
        return "flux2_klein"
    if "flux-2" in n or "flux2" in n or "flux_2" in n:
        raise ValueError(
            f"Unsupported GGUF image model '{name}' (only FLUX.2 Klein is wired)"
        )
    if "flux" in n:
        return "flux"
    if "sd3" in n:
        return "sd3"
    raise ValueError(f"Unsupported GGUF image model '{name}' (expected flux*, sd3* or klein)")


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
    # FLUX.2 Klein conditions through a single Qwen3-VL 4B text encoder
    # (CLIPLoader type "flux2" maps QWEN3VL_4B to klein_te); the
    # qwen_3_4b.safetensors name is the upstream Comfy-Org split file.
    "flux2_klein": [
        "qwen3vl_4b_int8_convrot.safetensors",
        "qwen_3_4b.safetensors",
    ],
}
_GGUF_VAE_CANDIDATES = {
    "flux": ["ae.safetensors"],
    "sd3": ["sd3_vae.safetensors"],
    "flux2_klein": ["flux2-vae.safetensors"],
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


def _resolve_sampler_name(sampler_name: str) -> str:
    """Resolve a UI sampler name through SAMPLER_MAP (or the fallback
    normalization) WITHOUT splitting a fused scheduler suffix."""
    return SAMPLER_MAP.get(sampler_name, sampler_name.lower().replace(" ", "_"))


def _map_sampler(sampler_name: str) -> str:
    """Map a UI sampler name to its ComfyUI KSampler sampler_name.

    ComfyUI has no fused sampler+scheduler names: a UI name like
    "DPM++ 2M Karras" must reach the KSampler as sampler "dpmpp_2m" with
    the scheduler field carrying "karras" (see _resolve_scheduler).
    Sending the fused form ("dpmpp_2m_karras") is rejected by ComfyUI
    at submit (T-PLT-158).
    """
    resolved = _resolve_sampler_name(sampler_name)
    if resolved.endswith("_karras"):
        resolved = resolved.removesuffix("_karras")
    return resolved


def _sampler_implies_karras(sampler_name: str) -> bool:
    """True when the sampler name is a fused '... Karras' variant.

    Judged on the incoming name, not the mapped value: SAMPLER_MAP maps
    fused names to their base sampler, so the resolved value no longer
    carries the suffix this checks for.
    """
    normalized = str(sampler_name).strip().lower().replace(" ", "_")
    return normalized.endswith("_karras") or _resolve_sampler_name(
        sampler_name
    ).endswith("_karras")


def _resolve_scheduler(sampler_name: str, scheduler: Any) -> str:
    """Pick the scheduler for a generation.

    An explicit scheduler always wins. When the caller did not specify
    one, a fused '... Karras' sampler name implies the karras scheduler;
    anything else defaults to 'normal'.
    """
    if scheduler:
        return _map_scheduler(scheduler)
    if _sampler_implies_karras(sampler_name):
        return "karras"
    return "normal"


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
