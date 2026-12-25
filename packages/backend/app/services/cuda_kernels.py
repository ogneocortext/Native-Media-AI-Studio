"""Optional GPU-accelerated audio DSP using PyTorch CUDA tensors.

Uses PyTorch (already a dependency of ``nma-studio-cuda`` with CUDA 12.6)
to run waveform peak extraction on the GPU. Falls back to CPU when torch
CUDA is unavailable. No custom ``.cu`` files or nvcc build toolchain needed
-- PyTorch's built-in CUDA kernels do the heavy lifting.

Every public function returns ``None`` when GPU is unavailable, so callers
can use ``if result is None: <cpu fallback>``.

GPU vs CPU trade-off:
- GPU wins for large audio files (many seconds/minutes) where the
  transfer overhead is amortised over millions of samples.
- CPU wins for short clips where PCIe transfer + kernel launch dominates.
  The caller decides via :data:`GPU_SAMPLE_THRESHOLD`.
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)

# Only use GPU for files with at least this many float32 samples.
# At 22050 Hz stereo that's ~23 seconds of audio; below that the CPU
# struct.unpack loop is faster than PCIe transfer + kernel launch.
GPU_SAMPLE_THRESHOLD = 1_000_000

# Module-level state, populated lazily on first use.
_torch_cuda_ready = False


def _init_torch_cuda() -> None:
    """Lazy-initialise PyTorch CUDA.

    Safe to call repeatedly; the body runs once. Any failure (missing torch,
    no CUDA device, init error) leaves ``_torch_cuda_ready = False`` and
    callers fall back to CPU.
    """
    global _torch_cuda_ready
    if _torch_cuda_ready:
        return
    try:
        import torch

        if not torch.cuda.is_available():
            logger.debug("torch: CUDA device not available")
            return
        # Touch the GPU to force context initialisation.
        _ = torch.zeros(1, device="cuda")
        _torch_cuda_ready = True
        logger.info(
            "PyTorch CUDA initialised (%s, sm_%d.%d)",
            torch.cuda.get_device_name(0),
            *torch.cuda.get_device_capability(),
        )
    except Exception as exc:  # torch missing, no GPU, init error, etc.
        logger.debug("PyTorch CUDA init failed, CPU fallback: %s", exc)


def waveform_peaks_cuda(
    raw_bytes: bytes,
    num_channels: int,
    max_points: int,
) -> tuple[list[float], int] | None:
    """Compute a max-abs peak envelope from raw float32 PCM on the GPU.

    Uses PyTorch CUDA tensor operations (abs + max reduction per chunk).
    Results are linear max-abs amplitudes; the caller applies the
    silence threshold and ``-1..1`` normalisation, matching the CPU
    path in :mod:`app.services.ffmpeg_tools`.

    Parameters
    ----------
    raw_bytes : bytes
        ffmpeg ``-f f32le`` output (interleaved float32 PCM).
    num_channels : int
        Channel count of the PCM stream.
    max_points : int
        Target number of output peaks (one per time bucket).

    Returns
    -------
    tuple[list[float], int] | None
        ``(peaks, count)`` where peaks are linear max-abs amplitudes
        (same domain as the CPU path's raw peaks in
        :mod:`app.services.ffmpeg_tools` -- the caller applies the
        silence threshold and ``-1..1`` normalisation), or ``None``
        when GPU is unavailable or the file is too small to benefit,
        and the caller should use CPU.
    """
    _init_torch_cuda()
    if not _torch_cuda_ready:
        return None

    try:
        import torch

        samples = np.frombuffer(raw_bytes, dtype=np.float32)
        total_samples = int(samples.size)
        if total_samples == 0:
            return [], 0

        # Skip GPU for small files: PCIe transfer + kernel launch overhead
        # exceeds the CPU struct.unpack loop cost.
        if total_samples < GPU_SAMPLE_THRESHOLD:
            return None

        samples_per_chunk = max(1, total_samples // max_points)
        num_chunks = min(
            max_points,
            (total_samples + samples_per_chunk - 1) // samples_per_chunk,
        )

        # Move to GPU. np.frombuffer returns a read-only array backed by
        # the bytes object; np.array(...) makes a writable copy so
        # torch.from_numpy accepts it without warnings.
        usable = num_chunks * samples_per_chunk
        trimmed = np.array(samples[:usable], dtype=np.float32)
        tensor = torch.from_numpy(trimmed).to("cuda").view(num_chunks, samples_per_chunk)

        # Max absolute value per chunk on GPU.
        peaks = tensor.abs().max(dim=1).values

        # Handle any remainder samples beyond the trimmed region.
        if usable < total_samples:
            remainder = np.array(samples[usable:], dtype=np.float32)
            rem_tensor = torch.from_numpy(remainder).to("cuda")
            if rem_tensor.numel() > 0:
                rem_peak = rem_tensor.abs().max()
                peaks = torch.cat([peaks, rem_peak.unsqueeze(0)])

        # Cap at max_points to match CPU behaviour.
        if peaks.numel() > max_points:
            peaks = peaks[:max_points]

        # Return linear peaks. The caller thresholds and normalises to
        # [-1, 1] exactly like the CPU path; normalising here would put
        # the values in the wrong domain for that threshold.
        return peaks.cpu().tolist(), int(peaks.numel())
    except Exception as exc:  # pragma: no cover - runtime GPU failure
        logger.debug("PyTorch CUDA waveform peaks failed, CPU fallback: %s", exc)
        return None
