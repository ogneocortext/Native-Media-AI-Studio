"""
CUDA-accelerated processing module.

Provides GPU-accelerated audio analysis, image preprocessing, and
visualization FFT via PyTorch CUDA. Falls back to CPU (librosa/numpy)
when CUDA is unavailable.

Target hardware: GTX 1070 Ti (8GB VRAM, sm_61, 19 SMs) with PyTorch 2.14.0+cu126.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CUDA availability check
# ---------------------------------------------------------------------------
_CUDA_AVAILABLE = False
_DEVICE = None

try:
    import torch

    if torch.cuda.is_available():
        _CUDA_AVAILABLE = True
        _DEVICE = torch.device("cuda:0")
        logger.info(
            "CUDA enabled: %s (CC %d.%d, %d MB VRAM)",
            torch.cuda.get_device_name(0),
            *torch.cuda.get_device_capability(0),
            torch.cuda.get_device_properties(0).total_memory // (1024**2),
        )
    else:
        logger.info("CUDA not available -- using CPU fallback")
except ImportError:
    logger.info("PyTorch not installed -- CUDA processing disabled")


def cuda_available() -> bool:
    """Return True if PyTorch CUDA is available and initialized."""
    return _CUDA_AVAILABLE


def device():
    """Return the CUDA device, or None if unavailable."""
    return _DEVICE


def resample_audio_gpu(y, orig_sr: int, target_sr: int):
    """Resample 1-D mono audio, preferring GPU via torchaudio.

    The single GPU-resample implementation for the backend (moved
    here from `audio_analyzer` 2026-11-07 so the CUDA package owns
    all GPU audio plumbing). Uses ``torchaudio.functional.resample``
    on CUDA when torch + CUDA are available; otherwise falls back
    to ``librosa.resample`` on CPU.

    Args:
        y: 1-D mono waveform samples.
        orig_sr: Original sample rate.
        target_sr: Target sample rate.

    Returns:
        Resampled audio as a numpy array (float32).
    """
    audio = np.asarray(y, dtype=np.float32)
    if orig_sr == target_sr:
        return audio
    try:
        import torch

        if torch.cuda.is_available():
            import torchaudio.functional as _taf

            tensor = torch.as_tensor(audio, device="cuda:0")
            out = _taf.resample(tensor, orig_freq=orig_sr, new_freq=target_sr)
            return out.cpu().numpy().astype(np.float32)
    except Exception:
        logger.debug("GPU resample unavailable -- falling back to librosa", exc_info=True)
    import librosa

    return librosa.resample(audio, orig_sr=orig_sr, target_sr=target_sr).astype(np.float32)


# ---------------------------------------------------------------------------
# Audio analysis (GPU STFT + spectral features)
# ---------------------------------------------------------------------------
class CudaAudioAnalyzer:
    """GPU-accelerated audio analysis using torch.stft and torch.fft.

    Mirrors the feature set of the CPU-based `audio_analyzer.AudioAnalyzer`
    but runs STFT and spectral-feature ops on the GPU for throughput on
    large files or batch processing.
    """

    def __init__(
        self,
        sample_rate: int = 22050,
        n_fft: int = 2048,
        hop_length: int = 512,
        win_length: int | None = None,
    ):
        self.sample_rate = sample_rate
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.win_length = win_length or n_fft
        # Cache Hann window + freqs per Guide 2.6 -- avoid alloc every analyze()
        self._window: torch.Tensor | None = None
        self._freqs: torch.Tensor | None = None
        if _CUDA_AVAILABLE:
            import torch as _t

            self._window = _t.hann_window(self.win_length, device=_DEVICE)
            self._freqs = _t.fft.rfftfreq(self.n_fft, d=1.0 / self.sample_rate).to(_DEVICE)

    def analyze(self, audio: np.ndarray | list[float]) -> dict[str, Any]:
        """Analyze an audio buffer and return GPU-computed features.

        Args:
            audio: 1-D mono waveform samples (any length).

        Returns:
            Dict with amplitude_envelope, rms_energy, spectral_centroid,
            spectral_rolloff, spectral_bandwidth, onset_envelope
            (all as lists of floats).
        """
        if _CUDA_AVAILABLE:
            return self._analyze_cuda(audio)
        return self._analyze_cpu(audio)

    def _analyze_cuda(self, audio: np.ndarray | list[float]) -> dict[str, Any]:
        import torch

        try:
            import torchaudio
        except ImportError:
            return self._analyze_cuda_legacy(audio)

        try:
            waveform = torch.as_tensor(np.asarray(audio, dtype=np.float32), device=_DEVICE)

            # Cache frequency bins (window is created by torchaudio internally)
            if self._freqs is None:
                self._freqs = torch.fft.rfftfreq(self.n_fft, d=1.0 / self.sample_rate).to(_DEVICE)
            freqs = self._freqs

            # Use torchaudio Spectrogram -- tested CUDA path, replaces manual torch.stft.
            # torchaudio 2.x builds the window via window_fn(win_length) with no
            # device argument, which puts the Hann window on CPU and makes every
            # call raise "input and window must be on the same device" -- silently
            # falling back to the manual-STFT path. Bind the device explicitly.
            spectrogram = torchaudio.transforms.Spectrogram(
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                win_length=self.win_length,
                window_fn=lambda win_length: torch.hann_window(win_length, device=_DEVICE),
                power=2.0,
                center=True,
                pad_mode="reflect",
            )(waveform)
            magnitude = torch.sqrt(spectrogram.clamp(min=1e-10))

            # RMS energy per frame (amplitude envelope)
            rms = torch.sqrt(torch.mean(spectrogram, dim=0))
            rms_np = rms.cpu().numpy()
            if rms_np.max() > 0:
                rms_normalized = (rms_np - rms_np.min()) / (rms_np.max() - rms_np.min() + 1e-10)
            else:
                rms_normalized = np.zeros_like(rms_np)

            # Spectral centroid: sum(f * mag) / sum(mag)
            mag_sum = magnitude.sum(dim=0).clamp(min=1e-10)
            centroid = (freqs.unsqueeze(1) * magnitude).sum(dim=0) / mag_sum
            centroid_np = centroid.cpu().numpy()

            # Spectral rolloff: frequency below which 85% of energy lies
            cum_energy = torch.cumsum(magnitude, dim=0)
            total_energy = cum_energy[-1, :].clamp(min=1e-10)
            rolloff_threshold = 0.85 * total_energy
            rolloff_idx = torch.argmax((cum_energy >= rolloff_threshold).float(), dim=0)
            rolloff = freqs[rolloff_idx]
            rolloff_np = rolloff.cpu().numpy()

            # Spectral bandwidth: weighted std-dev of frequencies around centroid
            deviation = freqs.unsqueeze(1) - centroid.unsqueeze(0)
            bandwidth = torch.sqrt((deviation**2 * magnitude).sum(dim=0) / mag_sum)
            bandwidth_np = bandwidth.cpu().numpy()

            # Onset envelope: frame-to-frame difference of log-magnitude
            log_mag = torch.log(magnitude + 1e-10)
            onset = torch.zeros_like(log_mag[0])
            onset[1:] = torch.clamp(log_mag[:, 1:] - log_mag[:, :-1], min=0).sum(dim=0)
            onset_np = onset.cpu().numpy()

            # Clean up GPU tensors to free memory
            del (
                waveform,
                spectrogram,
                magnitude,
                rms,
                mag_sum,
                centroid,
                cum_energy,
                total_energy,
                rolloff,
                deviation,
                bandwidth,
                log_mag,
                onset,
            )
            torch.cuda.empty_cache()

            return {
                "amplitude_envelope": rms_normalized.tolist(),
                "rms_energy": rms_np.tolist(),
                "spectral_centroid": centroid_np.tolist(),
                "spectral_rolloff": rolloff_np.tolist(),
                "spectral_bandwidth": bandwidth_np.tolist(),
                "onset_envelope": onset_np.tolist(),
                "n_frames": len(rms_np),
                "duration_seconds": len(audio) / self.sample_rate,
                "computed_on": "cuda",
            }
        except Exception as e:
            logger.warning(f"torchaudio CUDA analysis failed ({e}), falling back to manual STFT")
            return self._analyze_cuda_legacy(audio)

    def _analyze_cuda_legacy(self, audio: np.ndarray | list[float]) -> dict[str, Any]:
        """Manual torch.stft CUDA fallback for when torchaudio is unavailable."""
        import torch

        try:
            waveform = torch.as_tensor(np.asarray(audio, dtype=np.float32), device=_DEVICE)

            # STFT on GPU -- reuse cached window (Guide 2.6)
            if self._window is None or self._window.shape[0] != self.win_length:
                self._window = torch.hann_window(self.win_length, device=_DEVICE)
            if self._freqs is None:
                self._freqs = torch.fft.rfftfreq(self.n_fft, d=1.0 / self.sample_rate).to(_DEVICE)

            stft = torch.stft(
                waveform,
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                win_length=self.win_length,
                window=self._window,
                return_complex=True,
                center=True,
                pad_mode="reflect",
            )
            # Fuse abs+pow: one fewer kernel launch vs magnitude ** 2 (Guide 1 occupancy)
            magnitude = stft.abs()
            power = magnitude.square()

            # RMS energy per frame (amplitude envelope)
            rms = torch.sqrt(torch.mean(power, dim=0))
            rms_np = rms.cpu().numpy()
            if rms_np.max() > 0:
                rms_normalized = (rms_np - rms_np.min()) / (rms_np.max() - rms_np.min() + 1e-10)
            else:
                rms_normalized = np.zeros_like(rms_np)

            # Frequency bins for spectral features (cached)
            freqs = self._freqs

            # Spectral centroid: sum(f * mag) / sum(mag)
            mag_sum = magnitude.sum(dim=0).clamp(min=1e-10)
            centroid = (freqs.unsqueeze(1) * magnitude).sum(dim=0) / mag_sum
            centroid_np = centroid.cpu().numpy()

            # Spectral rolloff: frequency below which 85% of energy lies
            cum_energy = torch.cumsum(magnitude, dim=0)
            total_energy = cum_energy[-1, :].clamp(min=1e-10)
            rolloff_threshold = 0.85 * total_energy
            # Convert bool to float for CUDA argmax compatibility
            rolloff_idx = torch.argmax((cum_energy >= rolloff_threshold).float(), dim=0)
            rolloff = freqs[rolloff_idx]
            rolloff_np = rolloff.cpu().numpy()

            # Spectral bandwidth: weighted std-dev of frequencies around centroid
            deviation = freqs.unsqueeze(1) - centroid.unsqueeze(0)
            bandwidth = torch.sqrt((deviation**2 * magnitude).sum(dim=0) / mag_sum)
            bandwidth_np = bandwidth.cpu().numpy()

            # Onset envelope: frame-to-frame difference of log-magnitude
            log_mag = torch.log(magnitude + 1e-10)
            onset = torch.zeros_like(log_mag[0])
            onset[1:] = torch.clamp(log_mag[:, 1:] - log_mag[:, :-1], min=0).sum(dim=0)
            onset_np = onset.cpu().numpy()

            # Clean up GPU tensors to free memory
            del (
                waveform,
                stft,
                magnitude,
                power,
                rms,
                mag_sum,
                centroid,
                cum_energy,
                total_energy,
                rolloff,
                deviation,
                bandwidth,
                log_mag,
                onset,
            )
            torch.cuda.empty_cache()

            return {
                "amplitude_envelope": rms_normalized.tolist(),
                "rms_energy": rms_np.tolist(),
                "spectral_centroid": centroid_np.tolist(),
                "spectral_rolloff": rolloff_np.tolist(),
                "spectral_bandwidth": bandwidth_np.tolist(),
                "onset_envelope": onset_np.tolist(),
                "n_frames": len(rms_np),
                "duration_seconds": len(audio) / self.sample_rate,
                "computed_on": "cuda",
            }
        except Exception as e:
            logger.error(f"CUDA analysis failed: {e}")
            raise

    def _analyze_cpu(self, audio: np.ndarray | list[float]) -> dict[str, Any]:
        """CPU fallback using librosa-style numpy ops."""
        y = np.asarray(audio, dtype=np.float32)

        # RMS energy
        frame_length = self.win_length
        hop = self.hop_length
        frames = np.lib.stride_tricks.sliding_window_view(
            np.pad(y, (frame_length // 2, frame_length // 2), mode="reflect"),
            frame_length,
        )[::hop]
        if len(frames) == 0:
            frames = y[np.newaxis, :]
        rms = np.sqrt(np.mean(frames**2, axis=1))
        if rms.max() > 0:
            rms_normalized = (rms - rms.min()) / (rms.max() - rms.min() + 1e-10)
        else:
            rms_normalized = np.zeros_like(rms)

        # FFT-based spectral features
        stft = (
            np.abs(np.fft.rfft(frames, n=self.n_fft)) if frames.shape[-1] > 0 else np.array([[0.0]])
        )
        freqs = np.fft.rfftfreq(self.n_fft, d=1.0 / self.sample_rate)

        mag_sum = stft.sum(axis=1, keepdims=True).clip(min=1e-10)
        centroid = (stft * freqs).sum(axis=1) / mag_sum.squeeze(1)

        # Spectral rolloff: per-frame frequency below which 85% of energy lies.
        cum = stft.cumsum(axis=1)
        total = cum[:, -1].clip(min=1e-10)
        threshold = 0.85 * total
        rolloff_idx = np.argmax(cum >= threshold[:, np.newaxis], axis=1)
        rolloff = freqs[rolloff_idx]

        # Spectral bandwidth: weighted std-dev around centroid per frame.
        deviation = freqs[np.newaxis, :] - centroid[:, np.newaxis]
        bandwidth = np.sqrt(((deviation**2 * stft).sum(axis=1) / mag_sum.squeeze(1)).clip(min=0.0))

        # Onset envelope: frame-to-frame positive log-magnitude difference.
        log_mag = np.log(stft + 1e-10)
        onset = np.zeros(len(centroid), dtype=np.float64)
        if len(centroid) > 1:
            onset[1:] = np.clip(np.diff(log_mag, axis=0), a_min=0, a_max=None).sum(axis=1)

        return {
            "amplitude_envelope": rms_normalized.tolist(),
            "rms_energy": rms.tolist(),
            "spectral_centroid": centroid.tolist(),
            "spectral_rolloff": rolloff.tolist(),
            "spectral_bandwidth": bandwidth.tolist(),
            "onset_envelope": onset.tolist(),
            "n_frames": len(rms),
            "duration_seconds": len(y) / self.sample_rate,
            "computed_on": "cpu",
        }


# ---------------------------------------------------------------------------
# Image preprocessing (GPU resize / normalize / tensor conversion)
# ---------------------------------------------------------------------------
class CudaImageProcessor:
    """GPU-accelerated image preprocessing for the ComfyUI pipeline.

    Handles:
    - Resize with bilinear interpolation on GPU
    - Normalize to [-1, 1] or [0, 1] range
    - HWC <-> CHW format conversion
    - Batch processing
    """

    def __init__(self, target_size: tuple[int, int] | None = None):
        self.target_size = target_size  # (height, width)

    def preprocess(
        self,
        image: np.ndarray,
        *,
        normalize: str = "zero_one",
        channel_first: bool = True,
        target_size: tuple[int, int] | None = None,
    ) -> np.ndarray:
        """Preprocess an image on GPU.

        Args:
            image: HWC numpy array (uint8 0-255 or float).
            normalize: "zero_one" maps to [0, 1]; "neg_one" to [-1, 1].
            channel_first: If True, output CHW; otherwise HWC.
            target_size: (H, W) to resize to. Overrides instance default.

        Returns:
            Processed numpy array (float32).
        """
        size = target_size or self.target_size

        if _CUDA_AVAILABLE:
            import torch

            tensor = torch.as_tensor(image, device=_DEVICE, dtype=torch.float32)
            # HWC -> CHW
            if tensor.ndim == 3 and tensor.shape[2] in (1, 3, 4):
                tensor = tensor.permute(2, 0, 1)
            tensor = tensor.unsqueeze(0)  # add batch dim: (1, C, H, W)

            if size is not None:
                tensor = torch.nn.functional.interpolate(
                    tensor, size=size, mode="bilinear", align_corners=False, antialias=True
                )

            # Normalize from [0, 255] to target range
            if tensor.max() > 1.0:
                tensor = tensor / 255.0
            if normalize == "neg_one":
                tensor = tensor * 2.0 - 1.0

            if not channel_first:
                tensor = tensor.squeeze(0).permute(1, 2, 0)
            else:
                tensor = tensor.squeeze(0)

            return tensor.cpu().numpy()

        # CPU fallback. Contract mirrors the GPU path above: resize in
        # [0, 1] space, normalize once at the end, honor channel_first.
        # (Previously neg_one was applied before AND after the PIL
        # resize — the resize's clip destroyed negative values — and
        # channel_first was ignored entirely.)
        img = image.astype(np.float32)
        if img.max() > 1.0:
            img = img / 255.0
        if size is not None:
            from PIL import Image

            pil = Image.fromarray((img * 255).clip(0, 255).astype(np.uint8))
            pil = pil.resize((size[1], size[0]), Image.BILINEAR)
            img = np.array(pil, dtype=np.float32) / 255.0
        if normalize == "neg_one":
            img = img * 2.0 - 1.0
        if channel_first and img.ndim == 3:
            img = np.transpose(img, (2, 0, 1))
        return img

    def preprocess_batch(
        self,
        images: list[np.ndarray],
        *,
        normalize: str = "zero_one",
        target_size: tuple[int, int] | None = None,
    ) -> list[np.ndarray]:
        """Preprocess a batch of images on GPU."""
        return [
            self.preprocess(img, normalize=normalize, target_size=target_size) for img in images
        ]


def prepare_image_for_comfyui(
    data: bytes,
    *,
    width: int | None = None,
    height: int | None = None,
) -> bytes:
    """Resize an uploaded image to declared generation dimensions for ComfyUI.

    The prep step for the backend's ComfyUI image-input seams (T-PLT-48):
    decode with PIL, resize via :class:`CudaImageProcessor` (GPU
    ``interpolate`` when CUDA is present, PIL CPU fallback otherwise),
    and re-encode as PNG bytes ready for ``comfyui_client.upload_image``.

    Pass-through is the default: with neither dimension declared the
    input bytes are returned unchanged (the identical object), so
    callers that never declare dims see byte-identical behavior to the
    historical raw pass-through. With exactly one dimension declared,
    the other is derived from the source aspect ratio — prep only ever
    resizes, it never crops; the caller owns the declared frame.

    Alpha is dropped (converted to RGB): ComfyUI image inputs are
    consumed as RGB, and PNG-with-alpha inputs previously reached
    workflows with whatever compositing the source carried.

    Raises:
        ValueError: a declared dimension is not a positive integer, or
            the bytes do not decode as an image.
    """
    if width is None and height is None:
        return data
    for label, value in (("width", width), ("height", height)):
        if value is not None and (
            not isinstance(value, int) or isinstance(value, bool) or value <= 0
        ):
            raise ValueError(f"{label} must be a positive integer, got {value!r}")

    import io

    from PIL import Image

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise ValueError(f"input bytes do not decode as an image: {exc}") from exc

    src_w, src_h = img.size
    if width is not None and height is not None:
        target_w, target_h = width, height
    elif width is not None:
        target_w, target_h = width, max(1, round(src_h * width / src_w))
    else:
        assert height is not None  # narrowed by the pass-through return above
        target_w, target_h = max(1, round(src_w * height / src_h)), height

    arr = np.asarray(img.convert("RGB"))
    out = cuda_image.preprocess(
        arr,
        normalize="zero_one",
        channel_first=False,
        target_size=(target_h, target_w),
    )
    out_u8 = np.clip(np.rint(out * 255.0), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(out_u8, mode="RGB").save(buf, format="PNG")
    logger.info(
        "ComfyUI image prep: resized %dx%d -> %dx%d (PNG, %d bytes, via %s)",
        src_w,
        src_h,
        target_w,
        target_h,
        buf.tell(),
        "cuda" if _CUDA_AVAILABLE else "cpu fallback",
    )
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Visualization FFT (GPU-accelerated spectrum for real-time rendering)
# ---------------------------------------------------------------------------
class CudaVisualizationFFT:
    """GPU-accelerated FFT for audio visualization.

    Provides smoothed spectrum frames suitable for real-time waveform
    and spectrum display in the music video pipeline.
    """

    def __init__(
        self,
        fft_size: int = 2048,
        smoothing: float = 0.8,
        num_bands: int = 64,
    ):
        self.fft_size = fft_size
        self.smoothing = smoothing
        self.num_bands = num_bands
        self._prev_spectrum: torch.Tensor | None = None
        self._window: torch.Tensor | None = None
        if _CUDA_AVAILABLE:
            import torch as _t

            self._window = _t.hann_window(self.fft_size, device=_DEVICE)

    def get_spectrum(self, audio_chunk: np.ndarray | list[float]) -> list[float]:
        """Compute a smoothed magnitude spectrum for visualization.

        Args:
            audio_chunk: Audio samples (should be ~fft_size in length).

        Returns:
            List of `num_bands` float values (0-1 normalized).
        """
        if _CUDA_AVAILABLE:
            return self._spectrum_cuda(audio_chunk)
        return self._spectrum_cpu(audio_chunk)

    def _spectrum_cuda(self, audio_chunk: np.ndarray | list[float]) -> list[float]:
        import torch

        samples = np.asarray(audio_chunk, dtype=np.float32)
        if len(samples) < self.fft_size:
            samples = np.pad(samples, (0, self.fft_size - len(samples)))
        else:
            samples = samples[: self.fft_size]

        if self._window is None or self._window.shape[0] != self.fft_size:
            self._window = torch.hann_window(self.fft_size, device=_DEVICE)
        tensor = torch.as_tensor(samples, device=_DEVICE) * self._window
        fft = torch.fft.rfft(tensor)
        magnitude = torch.abs(fft[: self.fft_size // 2])

        # Log scale for perceptual magnitude
        log_mag = torch.log(magnitude + 1e-10)

        # Smooth with previous frame
        if self._prev_spectrum is not None:
            log_mag = self.smoothing * self._prev_spectrum + (1 - self.smoothing) * log_mag
        self._prev_spectrum = log_mag.clone()

        # Downsample to num_bands via averaging
        band_size = max(1, log_mag.shape[0] // self.num_bands)
        bands = log_mag[: self.num_bands * band_size].reshape(self.num_bands, band_size)
        spectrum = bands.mean(dim=1)

        # Normalize to 0-1
        s_min = spectrum.min()
        s_max = spectrum.max()
        if (s_max - s_min) > 1e-10:
            spectrum = (spectrum - s_min) / (s_max - s_min)

        return spectrum.cpu().numpy().tolist()

    def _spectrum_cpu(self, audio_chunk: np.ndarray | list[float]) -> list[float]:
        samples = np.asarray(audio_chunk, dtype=np.float32)
        if len(samples) < self.fft_size:
            samples = np.pad(samples, (0, self.fft_size - len(samples)))
        else:
            samples = samples[: self.fft_size]

        window = np.hanning(self.fft_size)
        fft = np.abs(np.fft.rfft(samples * window)[: self.fft_size // 2])
        log_mag = np.log(fft + 1e-10)

        if self._prev_spectrum is not None:
            prev = np.asarray(self._prev_spectrum)
            if len(prev) == len(log_mag):
                log_mag = self.smoothing * prev + (1 - self.smoothing) * log_mag
        self._prev_spectrum = log_mag.copy()

        band_size = max(1, len(log_mag) // self.num_bands)
        spectrum = np.array(
            [log_mag[i * band_size : (i + 1) * band_size].mean() for i in range(self.num_bands)]
        )

        s_min, s_max = spectrum.min(), spectrum.max()
        if (s_max - s_min) > 1e-10:
            spectrum = (spectrum - s_min) / (s_max - s_min)

        return spectrum.tolist()

    def reset_smoothing(self):
        """Reset temporal smoothing state (e.g., on new track)."""
        self._prev_spectrum = None


def track_band_frames(
    y, sr: int, *, fps: int = 30, num_bands: int = 16, fft_size: int = 2048
) -> list[list[float]]:
    """Per-frame band spectra for a whole track, via CudaVisualizationFFT.

    Drives a fresh FFT instance across the track at `fps` frame times
    (centered chunks), so a deterministic render payload (HyperFrames)
    gets measured band data instead of a synthetic ramp. The instance
    self-dispatches: GPU when CUDA is available, numpy otherwise; its
    temporal smoothing runs across consecutive frames, as designed.
    A fresh instance per call keeps smoothing state from leaking
    between tracks.

    Returns one list of `num_bands` floats (0-1) per output frame.
    """
    samples = np.asarray(y, dtype=np.float32)
    if samples.size == 0 or sr <= 0:
        return []
    fft = CudaVisualizationFFT(fft_size=fft_size, num_bands=num_bands)
    total_frames = max(1, int(len(samples) / sr * fps) + 1)
    hop = sr / float(fps)
    half = fft_size // 2
    frames: list[list[float]] = []
    for i in range(total_frames):
        center = int(i * hop)
        start = center - half
        if start < 0:
            chunk = np.pad(samples[0 : center + half], (-start, 0))
        else:
            chunk = samples[start : start + fft_size]
            if len(chunk) < fft_size:
                chunk = np.pad(chunk, (0, fft_size - len(chunk)))
        frames.append(fft.get_spectrum(chunk))
    return frames


# ---------------------------------------------------------------------------
# Module-level singletons
# ---------------------------------------------------------------------------
cuda_audio = CudaAudioAnalyzer()
cuda_image = CudaImageProcessor()
cuda_viz = CudaVisualizationFFT()
