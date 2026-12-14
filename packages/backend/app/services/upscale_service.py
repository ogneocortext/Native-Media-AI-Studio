"""Image upscaling service -- 4x post-process pass for YouTube 4K export.

Implements the documented-but-missing upscaler from:
  - ai-video-trends-2026.md Trend 4: "add **4x upscaler pass**
    (ComfyUI 4x-ClearRealityV1) as optional post-process for YouTube 4K
    export without 4K render cost."
  - comfyui-workflows.md section5 Upscaling:
      comfyui_generate_image(action="upscale", image=..., model="4x-ClearRealityV1", scale=2|4)

Strategy:
  1. If ComfyUI is reachable -> LoadImage -> UpscaleModelLoader ->
     ImageUpscaleWithModel -> SaveImage workflow (AI super-resolution).
  2. Else -> FFmpeg lanczos fallback (pure resize, always available).

Outputs land in output/images/{stem}_upscaled_{scale}x.png so they appear
in the Media Library like any other generated image.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

from ..core import comfyui_client as _cu
from ..core.config import PROJECT_ROOT, config
from ..core.paths import comfyui_input_dir, comfyui_output_dir

logger = logging.getLogger(__name__)

OUTPUT_BASE = Path(config.output_dir)
IMAGE_DIR = OUTPUT_BASE / "images"

DEFAULT_MODEL = "4x-ClearRealityV1"
POLL_INTERVAL_S = 1.0


@dataclass
class UpscaleResult:
    """Normalized upscale result across engines."""

    engine: str  # "comfyui" | "ffmpeg"
    model: str
    scale: int
    source: str
    output_path: str
    relative_path: str | None = None
    elapsed_s: float = 0.0
    success: bool = True
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def _is_within(path: Path, *roots: Path) -> bool:
    """Return True if `path` is relative to any of `roots`."""
    for root in roots:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def _resolve_image(image: str) -> Path:
    """Resolve an image reference to an absolute path.

    Accepts absolute paths, project-relative paths, bare filenames found in
    output/images, or `comfyui/`-prefixed ComfyUI output references.

    For a non-absolute, non-"comfyui/" reference, candidates are tried in
    order keeping the subfolder: PROJECT_ROOT / image, IMAGE_DIR / image,
    OUTPUT_BASE / image. Only after all three miss does the basename fallback
    (IMAGE_DIR / Path(image).name) apply. Any candidate resolving outside
    PROJECT_ROOT and OUTPUT_BASE is rejected so "../" references cannot
    escape the project/output trees.
    """
    p = Path(image)
    comfy_out: Path | None = None
    if not p.is_absolute():
        if image.startswith("comfyui/"):
            comfy_out = comfyui_output_dir().resolve()
            p = comfy_out / image[len("comfyui/"):]
        else:
            p = PROJECT_ROOT / image
    p = p.resolve()

    # A comfyui/-prefixed ref is contained by the ComfyUI output dir, which is
    # a sibling checkout outside PROJECT_ROOT/OUTPUT_BASE -- checking it
    # against the project roots rejected every legitimate reference.
    if comfy_out is not None:
        allowed = _is_within(p, comfy_out)
    else:
        allowed = _is_within(p, PROJECT_ROOT, OUTPUT_BASE)
    if p.exists() and allowed:
        if p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError(f"Not a supported image: {p.name}")
        return p

    # Try additional candidates, keeping the subfolder.
    candidates: list[Path] = []
    if not image.startswith("comfyui/") and not Path(image).is_absolute():
        candidates.extend(
            [(IMAGE_DIR / image).resolve(), (OUTPUT_BASE / image).resolve()]
        )
    candidates.append((IMAGE_DIR / Path(image).name).resolve())

    for cand in candidates:
        if not _is_within(cand, PROJECT_ROOT, OUTPUT_BASE):
            continue
        if not cand.exists():
            continue
        if cand.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError(f"Not a supported image: {cand.name}")
        return cand

    raise FileNotFoundError(f"Image not found: {image}")


def _relative(path: Path) -> str | None:
    try:
        return path.relative_to(OUTPUT_BASE).as_posix()
    except ValueError:
        return None


async def _comfyui_reachable(timeout: float = 3.0) -> bool:
    return await _cu.is_reachable(config.comfyui_url, timeout=timeout)


async def _list_upscale_models() -> list[str]:
    """Query available UpscaleModelLoader models from ComfyUI object_info."""
    data = await _cu.fetch_object_info(config.comfyui_url, "UpscaleModelLoader")
    if not data:
        return []
    from ..core.comfyui_client import extract_combo_options

    return extract_combo_options(data.get("UpscaleModelLoader", {}), "model_name")


def _native_factor(model: str) -> float | None:
    """The model's built-in upscale factor, parsed from its name ("4x-...").

    Returns None when the name carries no factor prefix.
    """
    m = re.match(r"(\d+(?:\.\d+)?)x", Path(model).name, re.IGNORECASE)
    return float(m.group(1)) if m else None


def _source_size(src: Path) -> tuple[int, int] | None:
    """Pixel dimensions of the source image, or None when unreadable."""
    try:
        from PIL import Image

        with Image.open(src) as im:
            return im.size
    except Exception:
        return None


def _build_upscale_workflow(
    image_name: str,
    model: str,
    scale: int,
    filename_prefix: str,
    source_size: tuple[int, int] | None = None,
) -> dict:
    """ComfyUI API workflow: LoadImage -> UpscaleModelLoader ->
    ImageUpscaleWithModel -> [ImageScale] -> SaveImage.

    The model upscales at its native factor (e.g. 4x). When the requested
    scale differs from that factor and the source size is known, an
    ImageScale step resizes the model output to exactly source x scale, so
    the requested scale is the pixel truth and not just the output label
    (T-PLT-173). When the source size is unknown the model output is saved
    as-is and the caller reports that the scale was not applied.
    """
    prompt: dict = {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model}},
        "3": {
            "class_type": "ImageUpscaleWithModel",
            "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]},
        },
    }
    save_from: list = ["3", 0]
    native = _native_factor(model)
    if source_size is not None and native != scale:
        prompt["4"] = {
            "class_type": "ImageScale",
            "inputs": {
                "image": ["3", 0],
                "upscale_method": "lanczos",
                "width": round(source_size[0] * scale),
                "height": round(source_size[1] * scale),
                "crop": "disabled",
            },
        }
        save_from = ["4", 0]
    prompt["5"] = {
        "class_type": "SaveImage",
        "inputs": {"filename_prefix": filename_prefix, "images": save_from},
    }
    return {"prompt": prompt}


async def _upscale_via_comfyui(src: Path, model: str, scale: int) -> UpscaleResult:
    """Submit the upscale workflow and poll history until done."""
    t0 = time.perf_counter()
    warnings: list[str] = []

    models = await _list_upscale_models()
    chosen = (
        model
        if model in models
        else next((m for m in models if "clearreality" in m.lower()), models[0] if models else None)
    )
    if not chosen:
        raise RuntimeError("ComfyUI has no upscale models installed in models/upscalers")
    if chosen != model:
        warnings.append(f"model '{model}' not found; used '{chosen}'")

    # ComfyUI LoadImage needs the file in its input dir; copy if outside.
    # The copy is removed afterwards so ComfyUI's input dir does not fill
    # with stale nma_upscale_* files.
    comfy_in = comfyui_input_dir()
    copied_temp: Path | None = None
    try:
        if src.resolve().parent != comfy_in.resolve():
            comfy_in.mkdir(parents=True, exist_ok=True)
            load_name = f"nma_upscale_{uuid.uuid4().hex[:8]}{src.suffix}"
            await asyncio.to_thread(shutil.copy2, src, comfy_in / load_name)
            copied_temp = comfy_in / load_name
        else:
            load_name = src.name

        prefix = f"nma_upscale_{uuid.uuid4().hex[:8]}"
        source_size = await asyncio.to_thread(_source_size, src)
        if source_size is None and _native_factor(chosen) != scale:
            warnings.append(
                "source size unreadable; requested scale could not be applied to the output"
            )
        workflow = _build_upscale_workflow(load_name, chosen, scale, prefix, source_size)

        session = await _cu.get_shared_session()
        prompt_id = await _cu.submit_prompt(
            config.comfyui_url, workflow, session=session, timeout=15
        )

        from . import comfy_jobs

        comfy_jobs.register("upscale", prompt_id)
        comfy_jobs.spawn_watcher("upscale", prompt_id, config.comfyui_url)

        deadline = time.monotonic() + 600
        outputs: dict = {}
        try:
            while True:
                # Check before sleeping: sleeping first charged a full poll
                # interval to the common case where the upscale was already done.
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                hist = await _cu.fetch_history(
                    config.comfyui_url, prompt_id, session=session, timeout=5
                )
                entry = hist.get(prompt_id)
                if entry:
                    if entry.get("status", {}).get("status_str") == "error":
                        raise RuntimeError("ComfyUI reported workflow error during upscale")
                    outputs = entry.get("outputs", {}) or {}
                    if outputs:
                        break
                await asyncio.sleep(min(POLL_INTERVAL_S, remaining))
            if not outputs:
                raise RuntimeError("Timed out waiting for ComfyUI upscale (600s)")
        except BaseException:
            # Do not abandon the prompt. This is the same leak fixed in the
            # ComfyUI adapter: an upscale that times out would keep occupying
            # ComfyUI's queue for up to 10 minutes, delaying every later job.
            try:
                await _cu.cancel_prompt(config.comfyui_url, prompt_id, session=session)
            except Exception as e:  # never mask the real failure
                logger.warning("Could not cancel abandoned upscale prompt %s: %s", prompt_id, e)
            raise

        for _node, out in outputs.items():
            for img in out.get("images", []):
                params = _cu.view_params(
                    img["filename"], img.get("subfolder", ""), img.get("type", "output")
                )
                async with session.get(
                    f"{config.comfyui_url}/view",
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=60),
                ) as r:
                    if r.status != 200:
                        continue
                    data = await r.read()
                    dst = IMAGE_DIR / f"{src.stem}_upscaled_{scale}x.png"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    await asyncio.to_thread(dst.write_bytes, data)
                    return UpscaleResult(
                        engine="comfyui",
                        model=chosen,
                        scale=scale,
                        source=str(src),
                        output_path=str(dst),
                        relative_path=_relative(dst),
                        elapsed_s=round(time.perf_counter() - t0, 2),
                        warnings=warnings,
                    )
        raise RuntimeError("ComfyUI upscale completed but produced no image output")
    finally:
        if copied_temp is not None:
            try:
                copied_temp.unlink(missing_ok=True)
            except OSError as exc:
                logger.debug("Could not remove temp upscale input %s: %s", copied_temp, exc)


def _upscale_via_ffmpeg_sync(src: Path, dst: Path, scale: int) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-vf",
        f"scale=iw*{scale}:ih*{scale}:flags=lanczos",
        str(dst),
    ]
    proc = subprocess.run(
        cmd, encoding="utf-8", errors="replace", capture_output=True, text=True, timeout=300
    )
    if proc.returncode != 0 or not dst.exists():
        raise RuntimeError(f"FFmpeg upscale failed: {(proc.stderr or '')[-300:]}")


async def _upscale_via_ffmpeg(src: Path, scale: int) -> UpscaleResult:
    t0 = time.perf_counter()
    dst = IMAGE_DIR / f"{src.stem}_upscaled_{scale}x.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_upscale_via_ffmpeg_sync, src, dst, scale)
    return UpscaleResult(
        engine="ffmpeg",
        model="lanczos",
        scale=scale,
        source=str(src),
        output_path=str(dst),
        relative_path=_relative(dst),
        elapsed_s=round(time.perf_counter() - t0, 2),
        warnings=["ComfyUI unavailable -- pure lanczos resize (no AI super-resolution)"],
    )


async def upscale_image(
    image: str, model: str = DEFAULT_MODEL, scale: int = 4, *, prefer_comfyui: bool = True
) -> UpscaleResult:
    """Upscale one image by `scale`x via ComfyUI AI model or FFmpeg fallback."""
    if scale not in (2, 4):
        raise ValueError("scale must be 2 or 4")
    src = _resolve_image(image)

    if prefer_comfyui and await _comfyui_reachable():
        try:
            return await _upscale_via_comfyui(src, model, scale)
        except Exception as exc:
            logger.warning("ComfyUI upscale failed (%s); falling back to FFmpeg", exc)
            fb = await _upscale_via_ffmpeg(src, scale)
            fb.warnings.append(f"ComfyUI attempt failed: {exc}")
            return fb
    return await _upscale_via_ffmpeg(src, scale)
