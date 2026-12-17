"""Music Generation Subprocess Service

FastAPI server wrapping ACE-Step as an isolated GPU workload.
Each engine runs in its own subprocess with pinned dependencies,
communicating via HTTP. The main backend controls GPU allocation
through VRAM manager coordination.

Engines:
- ace:   ACE-Step 1.5 (Apache-2.0) — commercial-safe, good quality

Pascal (sm_61) optimizations:
- TORCH_CUDA_ARCH_LIST=6.1 for JIT kernel targeting
- PYTORCH_CUDA_ALLOC_CONF=max_split_size_mb:128 to reduce fragmentation
- compile_model=False (Triton requires sm_70+)
- use_flash_attention=False (auto-falls back to SDPA math on Pascal)

Startup:
    python server.py --port 8201 --engine ace
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Pascal (sm_61) environment hardening — must run before torch import
# ---------------------------------------------------------------------------
if "TORCH_CUDA_ARCH_LIST" not in os.environ:
    os.environ["TORCH_CUDA_ARCH_LIST"] = "6.1"
if "PYTORCH_CUDA_ALLOC_CONF" not in os.environ:
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "max_split_size_mb:128"
# Triton (used by torch.compile inductor backend) requires sm >= 7.0.
# On Pascal this would raise GPUTooOldForTriton; disable it defensively.
os.environ.setdefault("TORCHINDUCTOR_USE_TRITON", "0")
# Pre-Ampere GPUs (Pascal sm_61) can overflow in float16 during diffusion.
# Force float32 compute to avoid NaN/Inf latents.
os.environ.setdefault("ACESTEP_DTYPE", "float32")

import asyncio
import datetime
import logging
import random
from contextlib import asynccontextmanager
from typing import Any

import soundfile as sf
from acestep.handler import AceStepHandler
from acestep.inference import create_sample, format_sample
from acestep.llm_inference import LLMHandler
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("music-gen")

# ---------------------------------------------------------------------------
# Engine abstraction
# ---------------------------------------------------------------------------

# PROJECT_ROOT here is tools/, not the repo root: server.py lives in
# tools/music-gen/, so parent = tools/music-gen, parent.parent = tools/.
# The repo root (where output/ lives) is parent.parent.parent.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parent

# Output names become on-disk directory/file names and URL path segments.
# Restrict to a safe charset to prevent path traversal (e.g. "..%2F..%2F").
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def _validate_output_name(name: str) -> str:
    """Validate a user-supplied output name against a strict safe charset."""
    if not _SAFE_NAME_RE.match(name):
        raise HTTPException(
            400,
            "Invalid output_name. Use 1-100 chars: letters, digits, "
            "'-', '_', '.', starting with a letter or digit.",
        )
    return name


class SongRequest(BaseModel):
    style: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Genre, instruments, mood, tempo, vocal type",
    )
    lyrics: str = Field(
        "",
        max_length=10000,
        description="Full lyrics with [Verse]/[Chorus]/[Bridge] tags; "
        "empty allowed only when instrumental=true",
    )
    instrumental: bool = Field(default=False, description="Generate instrumental (no vocals)")
    seed: int | None = Field(None, description="Deterministic seed")
    cfg_scale: float = Field(7.0, ge=0.5, le=20.0, description="Classifier-free guidance")
    inference_steps: int = Field(8, ge=1, le=200, description="Diffusion steps")
    audio_duration: float | None = Field(
        None, ge=10, le=600, description="Target audio length in seconds"
    )
    bpm: int | None = Field(None, ge=30, le=300, description="Beats per minute")
    key_scale: str = Field("", max_length=64, description="Musical key, e.g. 'C Major', 'Am'")
    time_signature: str = Field(
        "", max_length=16, description="Time signature, e.g. '4/4', '3/4', '6/8'"
    )
    vocal_language: str = Field("en", max_length=16, description="ISO 639-1 vocal language code")
    output_name: str | None = Field(None, description="Custom output filename")

    @field_validator("output_name")
    @classmethod
    def _check_output_name(cls, v: str | None) -> str | None:
        if v is not None and not _SAFE_NAME_RE.match(v):
            raise ValueError(
                "output_name must be 1-100 chars: letters, digits, '-', '_', '.', "
                "starting with a letter or digit"
            )
        return v

    @model_validator(mode="after")
    def _check_lyrics_or_instrumental(self):
        if not self.instrumental and not self.lyrics.strip():
            raise ValueError("lyrics is required unless instrumental=true")
        return self


# ---------------------------------------------------------------------------
# Planner request models
# ---------------------------------------------------------------------------


class PlanningStyleRequest(BaseModel):
    step: str = Field("init", description="Planning step: init, develop, finalize")
    description: str = Field("", description="Music style description")
    cot_prompt: str | None = Field(None, description="Chain-of-thought prompt")


class PlanningLyricsRequest(BaseModel):
    step: str = Field(
        "init", description="Planning step: init, add_verse, add_chorus, add_bridge, finalize"
    )
    context: str = Field("", description="Additional context (theme, story, etc.)")
    partial_lyrics: str = Field("", description="Current partial lyrics")
    cot_prompt: str | None = Field(None, description="Chain-of-thought prompt")


# ---------------------------------------------------------------------------
# Engine abstraction
# ---------------------------------------------------------------------------


class ACEngine:
    """ACE-Step 1.5 engine wrapper."""

    def __init__(self, model_id: str = "acestep-v15-sft", output_dir: str | None = None):
        self.model_id = model_id
        self.output_dir = Path(output_dir or REPO_ROOT / "output" / "music")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.handler = AceStepHandler()
        self._loaded = False
        self._llm_handler: LLMHandler | None = None

    @property
    def llm_handler(self) -> LLMHandler | None:
        """Lazy-initialized LLM handler for planning endpoints."""
        if self._llm_handler is None:
            try:
                self._llm_handler = LLMHandler()
            except Exception as exc:  # noqa: BLE001
                logger.warning("ACE-Step: LLM handler unavailable: %s", exc)
                self._llm_handler = False  # type: ignore[assignment]
        return self._llm_handler if self._llm_handler is not False else None

    async def load(self):
        """Load ACE-Step pipeline."""
        if self._loaded:
            return
        logger.info("ACE-Step: Loading pipeline (model=%s)...", self.model_id)

        def _init():
            msg, ok = self.handler.initialize_service(
                project_root=str(PROJECT_ROOT),
                config_path=self.model_id,
                device="auto",
                use_flash_attention=False,
                compile_model=False,
                offload_to_cpu=True,
                # int8_weight_only produces AffineQuantizedTensors whose
                # param-by-param CPU offload hard-crashes c10.dll on Pascal
                # (sm_61) -- keep the DiT resident on GPU instead.
                offload_dit_to_cpu=os.environ.get("ACESTEP_OFFLOAD_DIT_TO_CPU", "0").lower()
                in ("1", "true", "yes"),
                quantization="int8_weight_only",
            )
            # Pre-Ampere GPUs (Pascal sm_61) default to float16 inside ACE-Step,
            # which can overflow during diffusion and produce NaN/Inf latents.
            # Force float32 compute after init to keep generation numerically stable.
            try:
                import torch

                if ok and hasattr(self.handler, "dtype"):
                    self.handler.dtype = torch.float32
                    logger.info("ACE-Step: Override dtype -> float32 for Pascal stability")
                    # With offload_dit_to_cpu=False the DiT stays resident, so the
                    # per-generation _load_model_context dtype cast never runs.
                    # Cast the resident model once here (handles AffineQuantized
                    # tensors) or prepare_condition feeds fp32 inputs into fp16
                    # weights -> "expected mat1 and mat2 to have the same dtype".
                    model = getattr(self.handler, "model", None)
                    if model is not None:
                        dev = getattr(self.handler, "device", None) or "cuda"
                        self.handler._recursive_to_device(model, dev, torch.float32)
                        if hasattr(self.handler, "silence_latent"):
                            self.handler.silence_latent = self.handler.silence_latent.to(dev).to(
                                torch.float32
                            )
                        logger.info("ACE-Step: Cast resident DiT to float32")
                # Workaround: some model configs may expose tensor flags where bool is expected.
                if ok and hasattr(self.handler, "config"):
                    cfg = self.handler.config
                    if hasattr(cfg, "is_turbo"):
                        turbo_val = cfg.is_turbo
                        if hasattr(turbo_val, "item"):
                            cfg.is_turbo = bool(turbo_val.item())
                        elif not isinstance(turbo_val, bool):
                            cfg.is_turbo = bool(turbo_val)
                    # Patch is_turbo_model to always return a plain bool.
                    orig = getattr(self.handler, "is_turbo_model", None)
                    if callable(orig):

                        def _safe_turbo(*args, **kwargs):
                            try:
                                val = orig(*args, **kwargs)
                                if hasattr(val, "item"):
                                    return bool(val.item())
                                return bool(val)
                            except Exception:
                                return False

                        self.handler.is_turbo_model = _safe_turbo
            except Exception as exc:
                logger.warning("ACE-Step: post-init override failed: %s", exc)
            return msg, ok

        msg, ok = await asyncio.to_thread(_init)
        if not ok:
            raise RuntimeError(f"ACE-Step initialization failed: {msg}")
        self._loaded = True
        logger.info("ACE-Step: Pipeline loaded successfully")

    async def unload(self):
        """Unload pipeline to free VRAM."""
        if not self._loaded:
            return
        try:
            self.handler.model = None
            self.handler.vae = None
            self.handler.text_encoder = None
            self.handler.text_tokenizer = None
        except Exception:
            pass
        self._loaded = False
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
        except ImportError:
            pass
        logger.info("ACE-Step: Pipeline unloaded, VRAM freed")

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    async def generate(self, req: SongRequest) -> dict:
        """Generate a complete song."""
        await self.load()
        seed = req.seed if req.seed is not None else random.randint(0, 2**31 - 1)
        if req.output_name is not None:
            output_name = _validate_output_name(req.output_name)
        else:
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
            output_name = f"ace-step-{stamp}"
        out_path = (self.output_dir / output_name).resolve()
        # Defense-in-depth: even with the charset check above, never let an
        # output directory escape the configured output root.
        if self.output_dir.resolve() not in out_path.parents:
            raise HTTPException(400, "output_name escapes the output directory")
        out_path.mkdir(parents=True, exist_ok=True)

        # ACE-Step convention: instrumental tracks carry the "[Instrumental]"
        # lyrics tag (the generate_music API has no separate vocal flag).
        lyrics = "[Instrumental]" if req.instrumental else req.lyrics

        def _report_progress(ratio: float, desc: str = "") -> None:
            _GENERATION_PROGRESS.update({"ratio": float(ratio), "desc": str(desc), "active": True})

        def _gen():
            result = self.handler.generate_music(
                captions=req.style,
                lyrics=lyrics,
                bpm=req.bpm,
                key_scale=req.key_scale or "",
                time_signature=req.time_signature or "",
                vocal_language=req.vocal_language or "en",
                audio_duration=req.audio_duration,
                inference_steps=req.inference_steps,
                guidance_scale=req.cfg_scale,
                seed=seed,
                task_type="text2music",
                use_tiled_decode=True,
                progress=_report_progress,
            )
            # Extract audio tensor
            audio = result.get("audio") or result.get("pred_wavs") or result.get("audios")
            sample_rate = result.get("sample_rate", 48000)

            if audio is None:
                raise RuntimeError(f"No audio in generation result: {list(result.keys())}")

            import torch

            if isinstance(audio, dict):
                audio = (
                    audio.get("tensor")
                    or audio.get("wav")
                    or audio.get("audio")
                    or next(iter(audio.values()))
                )
                if isinstance(audio, dict):
                    audio = (
                        audio.get("tensor")
                        or audio.get("wav")
                        or audio.get("audio")
                        or next(iter(audio.values()))
                    )
            if isinstance(audio, list):
                if not audio:
                    raise RuntimeError(f"Empty audios list in result: {result}")
                first = audio[0]
                if isinstance(first, dict):
                    audio = first.get("tensor")
                    if audio is None:
                        audio = first.get("wav")
                    if audio is None:
                        audio = first.get("audio")
                    if audio is None:
                        audio = next(iter(first.values()))
                else:
                    audio = first
            if isinstance(audio, dict):
                raise RuntimeError(f"Unexpected dict audio after unwrap: {audio}")

            import numpy as np

            # Convert to a NumPy array (handles torch.Tensor transparently)
            if isinstance(audio, torch.Tensor):
                audio = audio.detach().cpu().numpy()
            elif not isinstance(audio, np.ndarray):
                audio = np.asarray(audio)

            # Normalize dtype to float32 for soundfile
            if audio.dtype != np.float32:
                audio = audio.astype(np.float32)

            # Normalize to a single (channels, samples) array:
            #   (samples,)          -> (1, samples)
            #   (batch, ch, samples)-> (ch, samples)
            #   (samples, ch)      -> (ch, samples)   [soundfile native layout]
            #   (ch, samples)      -> (ch, samples)   [already correct]
            if audio.ndim == 1:
                audio = audio.reshape(1, -1)
            elif audio.ndim == 3:
                audio = audio[0]
            if audio.ndim == 2 and audio.shape[0] > 2 and audio.shape[1] <= 2:
                # (samples, channels) -> (channels, samples)
                audio = audio.T
            if audio.ndim != 2:
                audio = audio.reshape(1, -1)

            if not np.isfinite(audio).all():
                raise RuntimeError("Audio contains NaN or Inf values")
            if not audio.flags["C_CONTIGUOUS"]:
                audio = np.ascontiguousarray(audio)

            # soundfile wants (samples, channels); mono stays 1-D.
            if audio.shape[0] <= 2 and audio.shape[1] > 2:
                write_audio = audio.T
            else:
                write_audio = audio[0] if audio.shape[0] == 1 else audio

            audio_path = out_path / "audio.wav"
            sf.write(str(audio_path), write_audio, sample_rate)
            return {
                "audio_path": str(audio_path),
                "seed": seed,
                "sample_rate": sample_rate,
            }

        _GENERATION_PROGRESS.update(
            {"active": True, "ratio": 0.0, "desc": "Starting...", "output_name": output_name}
        )
        try:
            result = await asyncio.to_thread(_gen)
        finally:
            _GENERATION_PROGRESS["active"] = False
        result["output_name"] = output_name
        result["engine"] = "ace"
        _GENERATION_PROGRESS["ratio"] = 1.0
        _GENERATION_PROGRESS["desc"] = "Done"
        return result


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

_engines: dict[str, Any] = {}
_active_engine: str = ""

# Latest diffusion progress reported by generate_music's progress callback.
# Written from the worker thread inside _gen(); read by GET /progress.
_GENERATION_PROGRESS: dict[str, Any] = {
    "active": False,
    "ratio": 0.0,
    "desc": "",
    "output_name": None,
    "seed": None,
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _active_engine
    engine_type = app.state.engine_type
    output_dir = app.state.output_dir

    if engine_type == "ace":
        model_id = os.environ.get("ACESTEP_MODEL_ID", "acestep-v15-sft")
        engine = ACEngine(model_id=model_id, output_dir=output_dir)
    else:
        raise ValueError(f"Unknown engine: {engine_type}")

    _engines[engine_type] = engine
    _active_engine = engine_type
    logger.info(
        "Starting music-gen service: engine=%s, model=%s, output=%s",
        engine_type,
        model_id,
        output_dir,
    )

    yield

    for eng in _engines.values():
        try:
            await eng.unload()
        except Exception:
            pass
    logger.info("Music-gen service stopped")


def create_app(engine_type: str = "ace", output_dir: str | None = None) -> FastAPI:
    app = FastAPI(
        title="Music Generation Service",
        description="Isolated GPU workload for ACE-Step music generation",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.engine_type = engine_type
    app.state.output_dir = output_dir or str(REPO_ROOT / "output" / "music")

    @app.get("/health")
    async def health():
        engine = _engines.get(_active_engine)
        return {
            "status": "ok",
            "engine": _active_engine,
            "loaded": engine.is_loaded if engine else False,
            "model": getattr(engine, "model_id", ""),
        }

    @app.get("/vram")
    async def vram_status():
        try:
            import torch

            if torch.cuda.is_available():
                free, total = torch.cuda.mem_get_info(0)
                return {
                    "total_mb": int(total // (1024 * 1024)),
                    "free_mb": int(free // (1024 * 1024)),
                    "used_mb": int((total - free) // (1024 * 1024)),
                    "percent": round(((total - free) / total) * 100, 1),
                }
        except Exception:
            pass
        return {"available": False}

    @app.post("/generate")
    async def generate(req: SongRequest):
        engine = _engines.get(_active_engine)
        if not engine:
            raise HTTPException(503, "Engine not loaded")
        try:
            result = await engine.generate(req)
            return result
        except Exception as e:
            logger.error("Generation failed: %s", e, exc_info=True)
            raise HTTPException(500, str(e)) from e

    # ---------------------------------------------------------------------------
    # LM planner endpoints (for /api/music-gen/plan-style and /plan-lyrics)
    # ---------------------------------------------------------------------------

    @app.post("/planning/style")
    async def planning_style(req: PlanningStyleRequest):
        """Draft style text incrementally using the 5Hz LM.

        Accepts a music style description and returns structured style metadata
        (tags, mood, tempo, instrumentation, vocal style) suitable for feeding
        into /generate.
        """
        engine = _engines.get(_active_engine)
        if not engine:
            raise HTTPException(503, "Engine not loaded")
        llm = engine.llm_handler
        if llm is None or not getattr(llm, "llm_initialized", False):
            # Fallback when LM is unavailable
            desc = req.description or "pop"
            return {
                "step": req.step,
                "result": {
                    "style_tags": desc[:50],
                    "mood": "neutral",
                    "tempo_bpm": 120,
                    "instrumentation": "synth, drums, bass",
                    "vocal_style": "clean",
                },
                "fallback": True,
                "error": "LM handler not initialized",
            }
        try:
            result = await asyncio.to_thread(
                format_sample,
                llm,
                caption=req.description,
                lyrics="",
                use_constrained_decoding=True,
            )
            data = result.to_dict() if hasattr(result, "to_dict") else result
            return {
                "step": req.step,
                "result": {
                    "style_tags": data.get("caption", req.description)[:50],
                    "mood": data.get("language", "neutral"),
                    "tempo_bpm": data.get("bpm") or 120,
                    "instrumentation": data.get("keyscale", "synth, drums, bass"),
                    "vocal_style": data.get("timesignature", "clean"),
                },
                "fallback": not getattr(result, "success", True),
                "error": getattr(result, "error", None),
            }
        except Exception as e:
            logger.error("Planning style failed: %s", e, exc_info=True)
            desc = req.description or "pop"
            return {
                "step": req.step,
                "result": {
                    "style_tags": desc[:50],
                    "mood": "neutral",
                    "tempo_bpm": 120,
                    "instrumentation": "synth, drums, bass",
                    "vocal_style": "clean",
                },
                "fallback": True,
                "error": str(e),
            }

    @app.post("/planning/lyrics")
    async def planning_lyrics(req: PlanningLyricsRequest):
        """Draft lyrics incrementally via the 5Hz LM.

        Accepts partial lyrics plus context and returns enhanced lyrics with
        confidence and section information.
        """
        engine = _engines.get(_active_engine)
        if not engine:
            raise HTTPException(503, "Engine not loaded")
        llm = engine.llm_handler
        if llm is None or not getattr(llm, "llm_initialized", False):
            lyrics = (
                req.partial_lyrics or req.context[:200]
                if req.partial_lyrics or req.context
                else "[Verse]\n"
            )
            return {
                "step": req.step,
                "lyrics": lyrics,
                "confidence": 0.5,
                "needs_more": True,
                "section_name": req.step,
                "fallback": True,
                "error": "LM handler not initialized",
            }
        try:
            # Use format_sample to enhance existing lyrics, or create_sample
            # to generate from context when no partial lyrics exist.
            if req.partial_lyrics.strip():
                result = await asyncio.to_thread(
                    format_sample,
                    llm,
                    caption="",
                    lyrics=req.partial_lyrics,
                    use_constrained_decoding=True,
                )
                data = result.to_dict() if hasattr(result, "to_dict") else result
                return {
                    "step": req.step,
                    "lyrics": data.get("lyrics", req.partial_lyrics),
                    "confidence": 0.8,
                    "needs_more": False,
                    "section_name": req.step,
                    "fallback": not getattr(result, "success", True),
                    "error": getattr(result, "error", None),
                }
            else:
                result = await asyncio.to_thread(
                    create_sample,
                    llm,
                    query=req.context or "a song",
                    instrumental=False,
                    use_constrained_decoding=True,
                )
                data = result.to_dict() if hasattr(result, "to_dict") else result
                return {
                    "step": req.step,
                    "lyrics": data.get("lyrics", ""),
                    "confidence": 0.8,
                    "needs_more": False,
                    "section_name": req.step,
                    "fallback": not getattr(result, "success", True),
                    "error": getattr(result, "error", None),
                }
        except Exception as e:
            logger.error("Planning lyrics failed: %s", e, exc_info=True)
            lyrics = (
                req.partial_lyrics or req.context[:200]
                if req.partial_lyrics or req.context
                else "[Verse]\n"
            )
            return {
                "step": req.step,
                "lyrics": lyrics,
                "confidence": 0.5,
                "needs_more": True,
                "section_name": req.step,
                "fallback": True,
                "error": str(e),
            }

    @app.get("/progress")
    async def generation_progress():
        """Latest diffusion progress for the in-flight (or last) generation."""
        return dict(_GENERATION_PROGRESS)

    @app.post("/unload")
    async def unload():
        engine = _engines.get(_active_engine)
        if engine:
            await engine.unload()
            return {"status": "unloaded", "engine": _active_engine}
        return {"status": "already_unloaded"}

    @app.post("/reload")
    async def reload():
        engine = _engines.get(_active_engine)
        if engine:
            await engine.load()
            return {"status": "loaded", "engine": _active_engine}
        return {"status": "no_engine"}

    @app.get("/audio/{output_name}")
    async def get_audio(output_name: str):
        output_name = _validate_output_name(output_name)
        base = Path(app.state.output_dir) / output_name
        # Try formats in preference order; use the correct media type for each.
        candidates = [
            (base / "audio.flac", "audio/flac"),
            (base / "audio.wav", "audio/wav"),
            (base / "audio.mp3", "audio/mpeg"),
        ]
        for audio_path, media_type in candidates:
            if audio_path.exists():
                return FileResponse(
                    str(audio_path),
                    media_type=media_type,
                    filename=f"{output_name}.{audio_path.suffix.lstrip('.')}",
                )
        raise HTTPException(404, "Audio file not found")

    return app


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main():
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Music Generation Service")
    parser.add_argument("--port", type=int, default=8201, help="Server port")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Bind host")
    parser.add_argument("--engine", choices=["ace"], default="ace", help="Music generation engine")
    parser.add_argument(
        "--output-dir", type=str, default=None, help="Output directory for generated files"
    )
    args = parser.parse_args()

    output_dir = args.output_dir
    if output_dir is None:
        output_dir = str(REPO_ROOT / "output" / "music")

    app = create_app(engine_type=args.engine, output_dir=output_dir)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
