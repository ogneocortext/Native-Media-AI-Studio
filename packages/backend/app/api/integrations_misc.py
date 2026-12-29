"""
Integrations API - Miscellaneous routes (CUDA, Track Analysis, System Resources).
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import shutil
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

import aiohttp
import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..core import ollama_client as _oc
from ..core.text import strip_code_fences
from ..core.urls import ollama_url

logger = logging.getLogger(__name__)

# Router without prefix - included by main integrations.py with prefix "/api/integrations"
router = APIRouter(tags=["Integrations-Misc"])

# Module-level cache for nvcc version. CUDA toolkit version never changes
# during a server lifetime, so resolve once and reuse.
_NVCC_PATH: str | None = None
_NVCC_VERSION: str | None = None


def _resolve_nvcc() -> str | None:
    """Resolve the nvcc executable, preferring CUDA_PATH then PATH."""
    global _NVCC_PATH
    if _NVCC_PATH is not None:
        return _NVCC_PATH
    cuda_path = os.environ.get("CUDA_PATH")
    if cuda_path:
        nvcc = Path(cuda_path) / "bin" / "nvcc.exe"
        if nvcc.exists():
            _NVCC_PATH = str(nvcc)
            return _NVCC_PATH
    _NVCC_PATH = shutil.which("nvcc")
    return _NVCC_PATH


async def _get_cuda_version() -> str:
    """Return the CUDA toolkit version string from nvcc, cached per process.

    Runs ``nvcc --version`` off the event loop via ``run_subprocess_thread``
    so a single slow probe cannot freeze the SSE health stream.
    """
    global _NVCC_VERSION
    if _NVCC_VERSION is not None:
        return _NVCC_VERSION
    nvcc = _resolve_nvcc()
    if not nvcc:
        return ""
    from ..services.subprocess_runner import run_subprocess_thread

    try:
        result = await run_subprocess_thread(
            [nvcc, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if result.returncode == 0:
            for line in result.stdout.split("\n"):
                if "release" in line.lower():
                    _NVCC_VERSION = line.strip()
                    return _NVCC_VERSION
    except Exception as exc:  # pragma: no cover - runtime environment issue
        logger.debug("nvcc version probe failed: %s", exc)
    return ""


def _get_latest_system_resources() -> dict | None:
    """Best-effort fetch of latest system resource telemetry.

    ``get_latest_system_resources`` is not exported from ``app.core.database``,
    so call it defensively and return ``None`` on any failure rather than
    raising ``ImportError`` mid-request.
    """
    try:
        from ..core.database import get_latest_system_resources

        return get_latest_system_resources()
    except Exception as exc:  # pragma: no cover - runtime environment issue
        logger.debug("get_latest_system_resources unavailable: %s", exc)
        return None


def _host_addresses(host: str, port: int) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resolve a host to IP addresses, or [] when it does not resolve.

    getaddrinfo also normalizes the non-canonical IPv4 spellings the
    resolver accepts (127.1, 2130706433, 0x7f.0.0.1), so checking the
    resolved addresses covers literal IPs in any spelling as well as
    DNS names, including names that resolve to private addresses.
    An unparseable resolver result fails closed (returns []).
    """
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return []
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError:
            return []
    return addresses


def _is_ssrf_safe(url: str) -> bool:
    """Reject URLs that do not resolve entirely to public addresses.

    Prevents Server-Side Request Forgery when fetching user-supplied
    audio URLs: the scheme must be http/https and every address the
    host resolves to must be globally routable, so loopback, private,
    link-local and reserved targets are refused whether the URL spells
    them as a literal IP (in any resolver-accepted spelling) or hides
    them behind a DNS name. Resolution failure also refuses.
    """
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        return False
    # Reject localhost / mDNS names outright, before resolution.
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False
    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError:
        return False
    addresses = _host_addresses(host, port)
    if not addresses:
        return False
    return all(ip.is_global for ip in addresses)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse automatic redirects so each hop can be re-validated."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch_public_url_bytes(url: str, *, timeout: int = 30, max_redirects: int = 5) -> bytes:
    """Fetch a user-supplied URL, re-validating every redirect hop.

    urllib's default opener follows redirects without re-checking the
    target, so a public URL could bounce the fetch onto a private
    address. Redirects are followed manually here and each Location
    goes through _is_ssrf_safe again before it is fetched. Raises on
    failure, like urlopen.
    """
    opener = urllib.request.build_opener(_NoRedirectHandler)
    current = url
    for _ in range(max_redirects + 1):
        if not _is_ssrf_safe(current):
            raise ValueError(f"URL failed SSRF validation: {current}")
        try:
            with opener.open(current, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            location = exc.headers.get("Location") if exc.headers else None
            if exc.code not in (301, 302, 303, 307, 308) or not location:
                raise
            current = urllib.parse.urljoin(current, location)
    raise ValueError(f"too many redirects fetching {url}")


class TrackAnalysisRequest(BaseModel):
    """Request for Ollama-powered track analysis."""

    track_name: str
    prompt: str
    lyrics: str
    bpm: int = 120


class CudaAnalyzeAudioRequest(BaseModel):
    """Request for CUDA-accelerated audio frequency analysis."""

    audio_url: str
    sample_rate: int = Field(default=44100, ge=8000, le=192000)


class CudaAudioAnalysisResponse(BaseModel):
    """Response for POST /api/integrations/cuda/analyze-audio."""

    source: str
    bass: float
    mid: float
    treble: float
    overall: float
    gpu_used: bool
    note: str | None = None


class TrackAnalysisResponse(BaseModel):
    """Response for POST /api/integrations/analyze-track."""

    success: bool
    source: str
    params: dict[str, Any] | None = None
    cached: bool = False
    model_used: str | None = None
    error: str | None = None
    vram_free: int | None = None


class TrackStreamChunk(BaseModel):
    """Single SSE chunk for POST /api/integrations/analyze-track-stream."""

    type: str
    chunk: str | None = None
    done: bool | None = None
    params: dict[str, Any] | None = None
    html: str | None = None
    error: str | None = None
    message: str | None = None


@router.get("/cuda/status")
async def get_cuda_status() -> dict:
    """Get CUDA toolkit status and capabilities."""
    from ..services.subprocess_runner import run_subprocess_thread

    cuda_available = False
    cuda_version = ""
    gpu_name = ""
    error: str | None = None

    try:
        # nvidia-smi runs in a thread because this handler is `async def` and
        # the frontend polls it; a blocking subprocess.run would freeze the
        # event loop (and the SSE health stream with it) for up to the timeout.
        result = await run_subprocess_thread(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total",
                "--format=csv,noheader",
            ],
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0 and result.stdout.strip():
            parts = result.stdout.strip().split(", ")
            gpu_name = parts[0] if len(parts) > 0 else ""
            cuda_available = True

        cuda_version = await _get_cuda_version()
        if not cuda_version and not cuda_available:
            # Only report the missing toolkit when no GPU answered either:
            # when nvidia-smi succeeded the driver/GPU are present, and an
            # absent nvcc is not an error in the CUDA status.
            error = (
                "nvcc not found. Set CUDA_PATH or add CUDA bin dir to PATH. "
                "Install from https://developer.nvidia.com/cuda-downloads"
            )
    except FileNotFoundError:
        error = "CUDA toolkit not found. Install from https://developer.nvidia.com/cuda-downloads"
    except Exception as e:
        error = str(e)

    return {
        "available": cuda_available,
        "gpu_name": gpu_name,
        "cuda_version": cuda_version,
        "error": error,
    }


@router.post("/analyze-track-stream", response_model=None)
async def analyze_track_stream(
    request: TrackAnalysisRequest,
) -> AsyncGenerator[TrackStreamChunk, None]:
    """Stream Ollama analysis in real-time with progress updates.

    Generates visualization code that can be previewed.
    """
    # Generate track hash for caching
    track_hash = hashlib.md5(f"{request.track_name}{request.prompt}".encode()).hexdigest()

    # Check for existing preset
    from ..core.database import (
        get_available_ollama_models,
        get_visualization_preset,
        save_visualization_preset,
    )

    existing = get_visualization_preset(track_hash)
    if existing:
        yield TrackStreamChunk(
            type="cached",
            params=existing["params"],
            html=existing.get("html", ""),
        )
        return

    # Get available models
    resources = _get_latest_system_resources()
    vram_free = resources.get("gpu_memory_free", 4000) if resources else 4000
    available_models = get_available_ollama_models(vram_free)

    if not available_models:
        yield TrackStreamChunk(
            type="error",
            message="No Ollama models available with sufficient VRAM",
        )
        return

    model_name = available_models[0].get("model_name", "llama3.2:latest")

    # Build prompt that generates HTML visualization code
    analysis_prompt = f"""Create a complete standalone HTML visualization for this music track.
Track: {request.track_name}
BPM: {request.bpm}
Prompt: {request.prompt}
Lyrics theme: {request.lyrics}

Generate a complete HTML file with embedded CSS and JavaScript that creates an audio-reactive visualization.
Use Canvas API or Three.js from CDN. The visualization should:
- React to audio frequencies (bass, mid, treble)
- Match the mood and energy of the track
- Be visually stunning and unique
- Include animation loops and smooth transitions

Respond with ONLY the complete HTML code, no explanation."""

    try:
        session = await _oc.get_shared_session()
        async with session.post(
            ollama_url("/api/generate"),
            json={
                "model": model_name,
                "prompt": analysis_prompt,
                "stream": True,
                "options": {"temperature": 0.7},
            },
            timeout=aiohttp.ClientTimeout(total=120),
        ) as resp:
            if resp.status == 200:
                full_response = ""
                async for line in resp.content:
                    line_str = line.decode("utf-8").strip()
                    if line_str:
                        try:
                            data = json.loads(line_str)
                            chunk = data.get("response", "")
                            full_response += chunk
                            yield TrackStreamChunk(
                                type="streaming",
                                chunk=chunk,
                                done=data.get("done", False),
                            )
                        except json.JSONDecodeError:
                            pass

                # Extract HTML from response
                html_code = strip_code_fences(full_response)

                # Save to database
                save_visualization_preset(
                    {
                        "track_name": request.track_name,
                        "track_hash": track_hash,
                        "preset_name": f"{request.track_name} (AI)",
                        "visualization_style": "custom",
                        "params": {},
                        "ollama_model": model_name,
                        "prompt": request.prompt,
                        "lyrics": request.lyrics,
                        "bpm": request.bpm,
                        "html": html_code,
                    }
                )

                yield TrackStreamChunk(type="complete", html=html_code)
            else:
                yield TrackStreamChunk(
                    type="error",
                    message=f"Ollama returned status {resp.status}",
                )
    except Exception as e:
        yield TrackStreamChunk(type="error", message=str(e))


async def analyze_track_with_ollama(request: TrackAnalysisRequest) -> TrackAnalysisResponse:
    """Use Ollama to analyze track data and generate visualization parameters.

    Creates dynamic visuals synced with CSV track details for improved pattern matching.
    Includes caching and VRAM-aware model selection.
    """
    # Generate track hash for caching
    track_hash = hashlib.md5(f"{request.track_name}{request.prompt}".encode()).hexdigest()

    # Check for existing preset in database
    from ..core.database import (
        find_similar_preset,
        get_available_ollama_models,
        get_visualization_preset,
        save_visualization_preset,
    )

    existing = get_visualization_preset(track_hash)
    if existing:
        return TrackAnalysisResponse(
            success=True,
            source="cache",
            params=existing["params"],
            cached=True,
        )

    # Find similar preset to recycle
    similar = find_similar_preset(request.track_name, [], [])
    if similar and similar.get("usage_count", 0) > 2:
        return TrackAnalysisResponse(
            success=True,
            source="similar",
            params=similar["params"],
            cached=True,
        )

    # Build analysis prompt for Ollama
    analysis_prompt = f"""Analyze this music track and generate visualization parameters.
Track: {request.track_name}
BPM: {request.bpm}
Prompt: {request.prompt}
Lyrics theme: {request.lyrics}

Based on the mood, genre, energy, and themes, provide visualization parameters as JSON:
{{
  "visualization_style": "geometric|waveform|particles|neural|cosmic|fractal|pulse|storm",
  "scale": 0.5-3.0,
  "scale_boost": 0.5-3.0,
  "rotation_speed": 0.1-5.0,
  "color_shift": 0.0-2.0,
  "glow_intensity": 0.0-1.0,
  "lerp_speed": 0.1-1.0,
  "material_type": "standard|metallic|glass|neon|matte",
  "wireframe": true|false,
  "opacity": 0.1-1.0,
  "shadow_enabled": true|false,
  "reflection_enabled": true|false,
  "particle_count": 0-1000,
  "particle_size": 0.01-0.2,
  "light_intensity": 0.2-3.0,
  "fog_enabled": true|false,
  "fog_density": 0.01-0.1,
  "show_ground": true|false,
  "show_floating_shapes": true|false,
  "show_light_rays": true|false,
  "mood_description": "brief description of detected mood",
  "visual_concept": "description of the visual concept"
}}

Respond with ONLY the JSON object, no explanation."""

    try:
        # Get available models with sufficient VRAM
        resources = _get_latest_system_resources()
        vram_free = resources.get("gpu_memory_free", 4000) if resources else 4000

        available_models = get_available_ollama_models(vram_free)

        if not available_models:
            return TrackAnalysisResponse(
                success=False,
                error="No Ollama models available with sufficient VRAM",
                source="fallback",
                vram_free=vram_free,
            )

        # Prefer tool-capable models
        model_name = available_models[0].get("model_name", "llama3.2:latest")

        # Call Ollama API (shared client helper)
        response_text = await _oc.generate_content(
            analysis_prompt,
            model_name,
            timeout=30,
            extra={"options": {"temperature": 0.7}},
        )
        if response_text:
            # Parse JSON from response
            params = json.loads(strip_code_fences(response_text))

            # Save to database for future reuse
            save_visualization_preset(
                {
                    "track_name": request.track_name,
                    "track_hash": track_hash,
                    "preset_name": f"{request.track_name} (AI)",
                    "visualization_style": params.get("visualization_style", "geometric"),
                    "params": params,
                    "ollama_model": model_name,
                    "prompt": request.prompt,
                    "lyrics": request.lyrics,
                    "bpm": request.bpm,
                }
            )

            return TrackAnalysisResponse(
                success=True,
                source="ollama",
                params=params,
                model_used=model_name,
                cached=False,
            )
        return TrackAnalysisResponse(
            success=False,
            error="Ollama returned no response",
            source="fallback",
        )
    except Exception as e:
        return TrackAnalysisResponse(
            success=False,
            error=str(e),
            source="fallback",
        )


@router.post("/cuda/analyze-audio", response_model=CudaAudioAnalysisResponse)
async def cuda_analyze_audio(body: CudaAnalyzeAudioRequest) -> CudaAudioAnalysisResponse:
    """Perform CUDA-accelerated audio frequency analysis.

    Returns enhanced frequency data for visualization.
    """
    audio_url = body.audio_url
    sample_rate = body.sample_rate

    # SSRF guard: refuse localhost / private / file:// URLs. Host
    # resolution is blocking, so the check runs off the event loop.
    if not await asyncio.to_thread(_is_ssrf_safe, audio_url):
        raise HTTPException(
            status_code=400,
            detail="audio_url must be a public http/https URL (localhost/private IPs rejected)",
        )

    try:
        import cupy as cp

        # The fetch is blocking -- run it off the event loop. It goes
        # through _fetch_public_url_bytes so redirect hops are
        # re-validated against the SSRF guard instead of followed blind.
        audio_data = await asyncio.to_thread(_fetch_public_url_bytes, audio_url)

        if not audio_data:
            return CudaAudioAnalysisResponse(
                source="cpu_fallback",
                bass=0.0,
                mid=0.0,
                treble=0.0,
                overall=0.0,
                gpu_used=False,
                note="Empty audio data received",
            )

        # Convert to numpy array (simplified - real implementation would decode audio)
        samples = np.frombuffer(audio_data, dtype=np.float32)

        if samples.size == 0:
            return CudaAudioAnalysisResponse(
                source="cpu_fallback",
                bass=0.0,
                mid=0.0,
                treble=0.0,
                overall=0.0,
                gpu_used=False,
                note="No audio samples in data",
            )

        # Use CUDA for FFT
        samples_gpu = cp.asarray(samples)
        fft_result = cp.fft.rfft(samples_gpu)
        magnitudes = cp.abs(fft_result)

        # Convert back to CPU for response
        magnitudes_cpu = cp.asnumpy(magnitudes)

        # Calculate frequency bands
        freqs = np.fft.rfftfreq(len(samples), 1.0 / sample_rate)

        bass_mask = freqs < 250
        mid_mask = (freqs >= 250) & (freqs < 2000)
        treble_mask = freqs >= 2000

        bass = float(np.mean(magnitudes_cpu[bass_mask])) if bass_mask.any() else 0.0
        mid = float(np.mean(magnitudes_cpu[mid_mask])) if mid_mask.any() else 0.0
        treble = float(np.mean(magnitudes_cpu[treble_mask])) if treble_mask.any() else 0.0

        # Normalize
        max_val = max(bass, mid, treble, 1e-10)
        bass /= max_val
        mid /= max_val
        treble /= max_val

        return CudaAudioAnalysisResponse(
            source="cuda",
            bass=bass,
            mid=mid,
            treble=treble,
            overall=(bass * 0.4 + mid * 0.35 + treble * 0.25),
            gpu_used=True,
        )
    except ImportError:
        # Fallback to CPU-based analysis
        return CudaAudioAnalysisResponse(
            source="cpu_fallback",
            bass=0.0,
            mid=0.0,
            treble=0.0,
            overall=0.0,
            gpu_used=False,
            note="CUDA not available. Install cupy for GPU acceleration.",
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CUDA analysis failed: {str(e)}") from e
