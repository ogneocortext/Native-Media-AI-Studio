"""
VRAM configuration constants.

Extracted from vram_manager.py. Contains thresholds, minimums and safety
margins for VRAM orchestration on an 8 GB GTX 1070 Ti.
"""

from __future__ import annotations

# Thresholds for GTX 1070 Ti (8GB VRAM)
VRAM_WARNING = 85.0  # Start considering offload
VRAM_CRITICAL = 92.0  # Must offload immediately
VRAM_AVAILABLE = 50.0  # Safe to reload Ollama

# Minimum free VRAM needed for each workload (in MB)
MIN_VRAM_FOR_3D = 4000  # 4GB for Hunyuan3D-2mini
MIN_VRAM_FOR_MUSIC = 6144  # ACE-Step 1.5 Tier 3 on GTX 1070 Ti
MIN_VRAM_FOR_AUDIO = 1200  # CUDA audio spectral pass STFT peak + headroom
MIN_VRAM_FOR_LIPSYNC = 4096  # MuseTalk v1.5 D42 official minimum
MIN_VRAM_FOR_VOICE = 2560  # F5-TTS v1 Base fp32 on Pascal + headroom

# Safety margins for system stability
MIN_SYSTEM_RAM_FOR_OFFLOAD = 4096  # 4GB free RAM required before offload
MAX_SYSTEM_RAM_PERCENT = 75.0  # Max system RAM usage % for safe offload

# VRAM wait/poll timing
VRAM_WAIT_TIMEOUT = 120  # seconds
VRAM_POLL_INTERVAL = 5  # seconds

# KV cache model specifications for models installed on this machine.
# Each entry: (cached_layers, kv_heads, head_dim, swa_window)
#   cached_layers  : transformer layers that keep a per-token KV cache
#   kv_heads       : number of key/value heads (GQA/MQA may be < query heads)
#   head_dim       : dimension per head
#   swa_window     : sliding-window attention cap (None = full attention, cache grows with context)
#
# Per-token FP16 bytes = 2 (K+V) × cached_layers × kv_heads × head_dim × 2 bytes
# Per-token q8_0 bytes = half of FP16
# Source: model config.jsons (num_hidden_layers, num_key_value_heads, head_dim)
# gemma4:e2b-it-qat uses sliding-window attention with shared KV on most layers;
# only 15 global layers keep a KV cache, and it's capped at the 512-token SWA window.
KV_CACHE_MODEL_SPECS: dict[str, tuple[int, int, int, int | None]] = {
    "gemma4:e2b-it-qat": (15, 1, 256, 512),
    "qwen3.5:4b": (8, 4, 256, None),
    "bonsai-2:4b": (8, 4, 256, None),
    "bonsai-2:9b": (8, 4, 256, None),
    "llama3.1:8b": (32, 8, 128, None),
    "llama3.2:3b": (28, 8, 128, None),
    "qwen3-vl:4b-instruct": (8, 4, 256, None),
    "moondream:latest": (4, 1, 128, None),
}

# Default KV cache quantization to assume when estimating.
# q8_0 halves cache size with minimal quality loss (see KB article).
KV_CACHE_DEFAULT_QUANT = "q8_0"

# Headroom to reserve for KV cache growth on top of static weight+budget.
# On an 8 GB card this is the margin between "fits now" and "OOMs mid-generation".
KV_CACHE_HEADROOM_MB = 512

# Headroom reserved when ComfyUI models are loaded, to account for addon
# models (IP-Adapter ~200MB-1GB, RIFE ~23-87MB, CodeFormer ~376MB,
# AnimateDiff motion module ~1.7GB) that load into ComfyUI's VRAM space.
# When ComfyUI is resident, this headroom is added on top of KV_CACHE_HEADROOM_MB
# so a workload doesn't start "just fitting" and then OOM when ComfyUI loads
# an addon model mid-generation.
COMFYUI_ADDON_HEADROOM_MB = 1024


__all__ = [
    "VRAM_WARNING",
    "VRAM_CRITICAL",
    "VRAM_AVAILABLE",
    "MIN_VRAM_FOR_3D",
    "MIN_VRAM_FOR_MUSIC",
    "MIN_VRAM_FOR_AUDIO",
    "MIN_VRAM_FOR_LIPSYNC",
    "MIN_VRAM_FOR_VOICE",
    "MIN_SYSTEM_RAM_FOR_OFFLOAD",
    "MAX_SYSTEM_RAM_PERCENT",
    "VRAM_WAIT_TIMEOUT",
    "VRAM_POLL_INTERVAL",
    "KV_CACHE_MODEL_SPECS",
    "KV_CACHE_DEFAULT_QUANT",
    "KV_CACHE_HEADROOM_MB",
]
